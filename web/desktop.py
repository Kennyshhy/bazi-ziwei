# -*- coding: utf-8 -*-
"""三命合参 · 桌面应用外壳（pywebview + Microsoft Edge WebView2）。

双击 exe（或 `python web/server.py --gui`）时：

- 在后台线程运行本地 HTTP 服务（只监听 127.0.0.1，端口被占自动顺延）；
- 用系统 WebView2 打开一个**独立应用窗口**（自己的标题栏、任务栏图标、Alt-Tab 条目，
  没有地址栏和浏览器标签页）；
- 关窗即结束整个进程——排盘引擎在进程内运行（见 engine.py），不会留下孤儿进程或临时文件；
- 单实例：已有实例在运行时把它的窗口提到前台，然后本进程退出；
- 下载（导出 JSON / Markdown / HTML 海报）走系统「另存为」对话框；站外链接用系统浏览器打开；
- 主题、界面锁等 localStorage 持久化到 `%LOCALAPPDATA%\\sanming-hecan\\webview`。

仅 Windows 桌面构建使用；源码命令行模式（`python web/server.py`）不依赖本模块。
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

from app_paths import icon_path

APP_TITLE = "三命合参 · 可交互排盘台"
_WINDOW_TITLE = APP_TITLE  # 实际窗口标题（含版本号），供 FindWindowW 定位窗口
_MUTEX_NAME = "Local\\sanming-hecan-single-instance"
_ERROR_ALREADY_EXISTS = 183

# 进程生命周期内持有单实例互斥体句柄（不能提前释放）
_MUTEX_HANDLE = None


def _ensure_stdio() -> None:
    """windowed（无控制台）构建下 sys.stdout / sys.stderr 为 None，兜底到 devnull。"""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            try:
                setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
            except OSError:
                pass


def show_error(title: str, message: str) -> None:
    """无控制台时用 Windows 原生消息框报错；其它情况打印到 stderr。"""
    if os.name == "nt" and (sys.stdout is None or sys.stderr is None or getattr(sys, "frozen", False)):
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, str(message), str(title), 0x10)
            return
        except Exception:
            pass
    _ensure_stdio()
    print(f"{title}：{message}", file=sys.stderr)


def _storage_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "sanming-hecan" / "webview"


def _focus_existing_window() -> bool:
    """把已在运行的实例窗口提到前台。"""
    if os.name != "nt":
        return False
    try:
        import ctypes

        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, _WINDOW_TITLE)
        if not hwnd:
            return False
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def acquire_single_instance() -> bool:
    """获取单实例互斥体。返回 True 表示本进程是唯一实例；False 表示已有实例在运行。"""
    global _MUTEX_HANDLE
    if os.name != "nt":
        return True
    try:
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
        handle = kernel32.CreateMutexW(None, False, _MUTEX_NAME)
        if not handle:
            return True  # 创建失败时不阻止启动
        if ctypes.get_last_error() == _ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(ctypes.c_void_p(handle))
            return False
        _MUTEX_HANDLE = handle
        return True
    except Exception:
        return True


def _apply_window_icon() -> None:
    """把 favicon.ico 设为任务栏 / 标题栏图标（pywebview 的 icon 参数只支持 GTK/QT）。"""
    ico = icon_path()
    if ico is None or os.name != "nt":
        return
    try:
        import ctypes

        user32 = ctypes.windll.user32
        user32.FindWindowW.restype = ctypes.c_void_p
        user32.LoadImageW.restype = ctypes.c_void_p
        hwnd = None
        for _ in range(30):  # 窗口创建比回调稍晚，最多等 ~4.5 秒
            hwnd = user32.FindWindowW(None, _WINDOW_TITLE)
            if hwnd:
                break
            time.sleep(0.15)
        if not hwnd:
            return
        IMAGE_ICON, LR_LOADFROMFILE, LR_DEFAULTSIZE = 1, 0x10, 0x40
        WM_SETICON = 0x0080
        for wparam, flag in ((1, 0x100), (0, LR_DEFAULTSIZE)):  # ICON_BIG / ICON_SMALL
            hicon = user32.LoadImageW(None, str(ico), IMAGE_ICON, 0, 0, LR_LOADFROMFILE | flag)
            if hicon:
                user32.SendMessageW(ctypes.c_void_p(hwnd), WM_SETICON, wparam, ctypes.c_void_p(hicon))
    except Exception:
        pass


def _set_dpi_aware() -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def run_app(httpd, url: str, version: str = "", debug: bool = False) -> int:
    """以桌面应用窗口托管已绑定好的 httpd；窗口关闭后停服并返回 0。"""
    _ensure_stdio()
    _set_dpi_aware()

    if not acquire_single_instance():
        _focus_existing_window()
        try:
            httpd.server_close()
        except Exception:
            pass
        return 0

    import webview  # 延迟导入：源码命令行模式与测试不需要安装 pywebview

    webview.settings["ALLOW_DOWNLOADS"] = True  # 导出文件走系统「另存为」对话框
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True  # 站外链接交给系统浏览器

    def serve() -> None:
        try:
            httpd.serve_forever(poll_interval=0.25)
        except Exception as exc:  # noqa: BLE001
            if debug:
                print(f"本地服务异常退出：{exc}", file=sys.stderr)

    threading.Thread(target=serve, name="sanming-http", daemon=True).start()

    storage = _storage_dir()
    try:
        storage.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass

    global _WINDOW_TITLE
    _WINDOW_TITLE = f"{APP_TITLE} v{version}" if version else APP_TITLE
    webview.create_window(
        _WINDOW_TITLE,
        url,
        width=1280,
        height=860,
        min_size=(980, 660),
        text_select=True,
        zoomable=True,
    )
    try:
        webview.start(
            func=_apply_window_icon,
            gui="edgechromium",
            debug=debug,
            private_mode=False,
            storage_path=str(storage),
        )
    finally:
        try:
            httpd.shutdown()
        except Exception:
            pass
        try:
            httpd.server_close()
        except Exception:
            pass
    return 0
