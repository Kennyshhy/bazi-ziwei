# -*- coding: utf-8 -*-
"""PyInstaller hook：收集 WebKit2（4.1 优先，回退 4.0）的 typelib 与共享库。

PyInstaller 6.x 自带 Gtk / Gdk / Gio / GLib 等 gi hook，但没有 WebKit2：
只写 --hidden-import gi.repository.WebKit2 不会把 WebKit2-4.1.typelib 收进包，
冻结后 pywebview 的 GTK 后端在 gi.require_version('WebKit2', '4.1') 处失败。
"""
from PyInstaller.utils.hooks.gi import GiModuleInfo


def hook(hook_api):
    for version in ("4.1", "4.0"):
        module_info = GiModuleInfo("WebKit2", version, hook_api=hook_api)
        if not module_info.available:
            continue
        binaries, datas, hiddenimports = module_info.collect_typelib_data()
        hook_api.add_datas(datas)
        hook_api.add_binaries(binaries)
        hook_api.add_imports(*hiddenimports)
        return
