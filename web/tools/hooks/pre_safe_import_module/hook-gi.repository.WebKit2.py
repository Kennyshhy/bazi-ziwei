# -*- coding: utf-8 -*-
"""PyInstaller pre-safe-import hook：把 gi.repository.WebKit2 标记为运行时模块。

PyGObject 的 gi.repository.* 由 gi 的导入钩子在运行时按 typelib 动态生成，
PyInstaller 的 modulegraph 会把它们判为 MissingModule，从而不会加载常规 hook
（hook-gi.repository.WebKit2.py），WebKit2 的 typelib 与共享库也就不会被收集。

PyInstaller 自带的 Gtk / Gdk / Soup 等 gi 模块都配有同名的 pre_safe_import_module
hook 调用 add_runtime_module；WebKit2 不在自带列表中，必须在这里补齐。
"""
from __future__ import annotations


def pre_safe_import_module(api):
    api.add_runtime_module(api.module_name)
