# -*- coding: utf-8 -*-
"""三命合参 · 桌面小窗口（exe 双击启动时的图形外壳，纯标准库 tkinter）。

在后台线程运行 web/server.py 的 ThreadingHTTPServer，主线程显示一个小控制窗口：
- 显示访问地址与技能版本，可一键用默认浏览器打开界面（启动后默认自动打开一次）；
- 「复制地址」把地址写入剪贴板；
- 点「退出」或关闭窗口即停止本地服务并结束进程。

仅在冻结 exe（或 `python web/server.py --gui`）时使用；不参与排盘逻辑，
不影响源码方式 `python web/server.py` 的命令行用法（无 tkinter 环境下也可正常用）。
"""
from __future__ import annotations

import os
import sys
import threading
import webbrowser
from pathlib import Path

APP_TITLE = "三命合参 · 可交互排盘台"


def _ensure_stdio() -> None:
    """windowed（无控制台）构建下 sys.stdout / sys.stderr 可能为 None，兜底到 devnull。"""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            try:
                setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
            except OSError:
                pass


def _icon_path() -> Path | None:
    """窗口图标：优先用冻结包内 / 源码目录下的 favicon.ico（没有则 None）。"""
    if getattr(sys, "frozen", False) and getattr(sys, "_MEIPASS", None):
        p = Path(sys._MEIPASS) / "web" / "static" / "favicon.ico"
    else:
        p = Path(__file__).resolve().parent / "static" / "favicon.ico"
    return p if p.is_file() else None


def show_error(title: str, message: str) -> None:
    """无控制台时用消息框报错（tkinter 不可用则用 Windows 原生 MessageBoxW，再不行才 print）。"""
    _ensure_stdio()
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(title, message, parent=root)
        root.destroy()
        return
    except Exception:
        pass
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, str(message), str(title), 0x10)
            return
        except Exception:
            pass
    print(message)


def run_gui(httpd, url: str, version: str = "", open_browser: bool = True) -> int:
    """以桌面小窗口托管已绑定好的 httpd；退出窗口时停服并返回 0。"""
    _ensure_stdio()
    if os.name == "nt":
        try:  # 高分屏清晰渲染
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    import tkinter as tk

    def serve() -> None:
        try:
            httpd.serve_forever(poll_interval=0.25)
        except Exception as exc:  # noqa: BLE001
            print(f"本地服务异常退出：{exc}")

    root = tk.Tk()
    root.title(APP_TITLE)
    root.resizable(False, False)
    ico = _icon_path()
    if ico is not None:
        try:
            root.iconbitmap(default=str(ico))
        except Exception:
            pass

    frame = tk.Frame(root, padx=24, pady=18)
    frame.pack(fill="both", expand=True)

    tk.Label(frame, text=APP_TITLE, font=("Microsoft YaHei UI", 15, "bold")).pack(anchor="w")
    sub = f"sanming-hecan v{version} · 本地服务运行中" if version else "本地服务运行中"
    tk.Label(frame, text=sub, fg="#6b6b6b").pack(anchor="w", pady=(2, 12))

    url_var = tk.StringVar(value=url)
    entry = tk.Entry(
        frame,
        textvariable=url_var,
        width=42,
        state="readonly",
        readonlybackground="white",
        font=("Consolas", 10),
    )
    entry.pack(fill="x")
    entry.bind("<FocusIn>", lambda _e: entry.select_range(0, "end"))

    def open_page() -> None:
        try:
            webbrowser.open(url)
        except Exception:
            pass

    def copy_url() -> None:
        try:
            root.clipboard_clear()
            root.clipboard_append(url)
            root.update_idletasks()
        except Exception:
            pass

    def quit_app() -> None:
        try:
            httpd.shutdown()
        except Exception:
            pass
        try:
            root.destroy()
        except Exception:
            pass

    btns = tk.Frame(frame)
    btns.pack(fill="x", pady=(14, 0))
    open_btn = tk.Button(btns, text="打开界面", width=12, command=open_page, default="active")
    open_btn.pack(side="left")
    tk.Button(btns, text="复制地址", width=12, command=copy_url).pack(side="left", padx=(8, 0))
    tk.Button(btns, text="退出", width=10, command=quit_app).pack(side="right")

    tk.Label(frame, text="关闭此窗口即停止本地服务；排盘数据只在本机处理。", fg="#8a8a8a").pack(
        anchor="w", pady=(12, 0)
    )

    root.protocol("WM_DELETE_WINDOW", quit_app)
    root.update_idletasks()
    w, h = root.winfo_reqwidth(), root.winfo_reqheight()
    x = max(0, (root.winfo_screenwidth() - w) // 2)
    y = max(0, (root.winfo_screenheight() - h) // 3)
    root.geometry(f"+{x}+{y}")
    root.lift()
    root.focus_force()

    # 窗口初始化成功后才开始对外提供 HTTP 服务：Tk 初始化失败时不会留下半启动的服务
    worker = threading.Thread(target=serve, name="sanming-http", daemon=True)
    worker.start()

    if open_browser:
        root.after(350, open_page)
    root.mainloop()

    try:
        httpd.shutdown()
    except Exception:
        pass
    try:
        httpd.server_close()
    except Exception:
        pass
    return 0
