# -*- coding: utf-8 -*-
"""三命合参 · 桌面应用外壳（pywebview；Windows 用 Edge WebView2，macOS 用 WKWebView，Linux 用 WebKit2GTK/Qt）。

双击应用（或 `python web/server.py --gui`）时：

- 在后台线程运行本地 HTTP 服务（只监听 127.0.0.1，端口被占自动顺延）；
- 用系统 WebView 打开一个**独立应用窗口**（自己的标题栏、任务栏 / Dock 图标，没有地址栏和浏览器标签页）；
- 关窗即结束整个进程——排盘引擎在进程内运行（见 engine.py），不会留下孤儿进程或临时文件；
- 单实例：Windows 用命名互斥体（并把已有窗口提到前台），macOS / Linux 用文件锁（已有实例时直接退出）；
- 下载（导出 JSON / Markdown / HTML 海报）走系统「另存为」对话框；站外链接用系统浏览器打开；
- 主题、界面锁等 localStorage 持久化在用户数据目录（见 app_paths.user_data_dir）。

源码命令行模式（`python web/server.py`）不依赖本模块，也不需要安装 pywebview。
"""
from __future__ import annotations

import os
import sys
import threading
import time

from app_paths import icon_path, icon_png_path, user_data_dir

APP_TITLE = "三命合参 · 可交互排盘台"
_WINDOW_TITLE = APP_TITLE  # 实际窗口标题（含版本号），供 FindWindowW 定位窗口
_MUTEX_NAME = "Local\\sanming-hecan-single-instance"
_ERROR_ALREADY_EXISTS = 183

# 进程生命周期内持有单实例句柄（Windows 互斥体 / POSIX 文件锁），不能提前释放
_INSTANCE_HANDLE = None
_LOCK_FILE = None


def _ensure_stdio() -> None:
    """windowed（无控制台）构建下 sys.stdout / sys.stderr 为 None，兜底到 devnull。"""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            try:
                setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
            except OSError:
                pass


def show_error(title: str, message: str) -> None:
    """无控制台时用系统原生消息框报错；其它情况打印到 stderr。"""
    windowed = sys.stdout is None or sys.stderr is None
    if windowed and sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, str(message), str(title), 0x10)
            return
        except Exception:
            pass
    if windowed and sys.platform == "darwin":
        try:
            import subprocess

            script = (
                f'display dialog {_applescript_quote(message)} with title {_applescript_quote(title)} '
                'buttons {"好"} default button 1 with icon stop'
            )
            subprocess.run(["osascript", "-e", script], capture_output=True, timeout=600)
            return
        except Exception:
            pass
    if windowed and sys.platform.startswith("linux"):
        for cmd in (["zenity", "--error", f"--title={title}", f"--text={message}"],
                    ["kdialog", "--error", str(message), "--title", str(title)]):
            try:
                import subprocess

                if subprocess.run(cmd, timeout=600).returncode == 0:
                    return
            except Exception:
                continue
    _ensure_stdio()
    print(f"{title}：{message}", file=sys.stderr)


def _applescript_quote(text: str) -> str:
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _storage_dir():
    return user_data_dir() / "webview"


def _focus_existing_window() -> bool:
    """把已在运行的实例窗口提到前台（仅 Windows 能可靠做到）。"""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        user32 = ctypes.windll.user32
        user32.FindWindowW.restype = ctypes.c_void_p
        hwnd = user32.FindWindowW(None, _WINDOW_TITLE)
        if not hwnd:
            return False
        user32.ShowWindow(ctypes.c_void_p(hwnd), 9)  # SW_RESTORE
        user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
        return True
    except Exception:
        return False


def acquire_single_instance() -> bool:
    """获取单实例锁。返回 True 表示本进程是唯一实例；False 表示已有实例在运行。"""
    global _INSTANCE_HANDLE, _LOCK_FILE
    if sys.platform == "win32":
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
            _INSTANCE_HANDLE = handle
            return True
        except Exception:
            return True
    # macOS / Linux：对用户数据目录里的锁文件加非阻塞排他锁（进程退出即自动释放）
    try:
        import fcntl

        lock_dir = user_data_dir()
        lock_dir.mkdir(parents=True, exist_ok=True)
        fh = open(lock_dir / "instance.lock", "w")
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        _LOCK_FILE = fh
        return True
    except Exception:
        return True


def _apply_window_icon() -> None:
    """Windows：把 favicon.ico 设为任务栏 / 标题栏图标（pywebview 的 icon 参数只支持 GTK/QT）。"""
    ico = icon_path()
    if ico is None or sys.platform != "win32":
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
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def quit_app() -> None:
    """以编程方式关闭所有应用窗口（更新安装前由 server 的退出钩子调用）。"""
    try:
        import webview

        for win in list(getattr(webview, "windows", [])):
            try:
                win.destroy()
            except Exception:
                pass
    except Exception:
        pass


def run_app(httpd, url: str, version: str = "", debug: bool = False) -> int:
    """以桌面应用窗口托管已绑定好的 httpd；窗口关闭后停服并返回 0。"""
    _ensure_stdio()
    _set_dpi_aware()

    # 先确定窗口标题（含版本号），否则第二实例的“把已有窗口提到前台”按旧标题找不到窗口
    global _WINDOW_TITLE
    _WINDOW_TITLE = f"{APP_TITLE} v{version}" if version else APP_TITLE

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

    webview.create_window(
        _WINDOW_TITLE,
        url,
        width=1280,
        height=860,
        min_size=(980, 660),
        text_select=True,
        zoomable=True,
    )

    start_kwargs: dict = dict(
        func=_apply_window_icon,
        debug=debug,
        private_mode=False,
        storage_path=str(storage),
    )
    if sys.platform == "win32":
        start_kwargs["gui"] = "edgechromium"
    else:
        # macOS: cocoa（WKWebView）；Linux: 由 pywebview 自动选择 gtk / qt
        start_kwargs["gui"] = "cocoa" if sys.platform == "darwin" else None
        if sys.platform.startswith("linux"):
            # pywebview 的 icon 参数只在 GTK/QT 生效；macOS 的 Dock 图标由 .app 包的 .icns 提供
            png = icon_png_path()
            if png is not None:
                start_kwargs["icon"] = str(png)
    try:
        try:
            webview.start(**start_kwargs)
        except Exception:
            # Linux 上 WebKitGTK < 2.40 不支持 WebsiteDataManager 的 base-data-directory 等属性，
            # 导致 private_mode=False + storage_path 时窗口创建失败：回退为不持久化存储再试一次
            if sys.platform.startswith("linux") and not start_kwargs.get("private_mode", True):
                start_kwargs["private_mode"] = True
                start_kwargs.pop("storage_path", None)
                webview.start(**start_kwargs)
            else:
                raise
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
