# -*- coding: utf-8 -*-
"""三命合参 · 运行形态路径解析（源码 / PyInstaller 冻结共用的唯一一处判断）。

冻结（打包）后，仓库布局原样保留在 PyInstaller 的资源目录里（onedir 的 `_internal/`，
即 `sys._MEIPASS`）：

    <root>/web/static  <root>/web/templates
    <root>/scripts/sanming.py  <root>/scripts/lib/*.py
    <root>/assets/classics  <root>/assets/calendar

源码运行时 `<root>` 就是技能仓库根目录（`web/` 的上一级）。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
_MEIPASS = getattr(sys, "_MEIPASS", None) if FROZEN else None
BUNDLE_DIR: Path | None = Path(_MEIPASS).resolve() if _MEIPASS else None

#: 含 static/ templates/ 的 web 目录
WEB_DIR: Path = (BUNDLE_DIR / "web") if BUNDLE_DIR is not None else Path(__file__).resolve().parent


def repo_root() -> Path:
    """技能仓库根目录（含 scripts/sanming.py 与 assets/）。"""
    if BUNDLE_DIR is not None:
        return BUNDLE_DIR
    env = os.environ.get("SANMING_DIR")
    if env:
        return Path(env).resolve()
    parent = WEB_DIR.parent
    if (parent / "scripts" / "sanming.py").exists():
        return parent.resolve()  # web/ 位于技能仓库内
    return (parent / "repo" / "bazi-ziwei").resolve()  # web/ 与仓库并列的独立部署布局


def static_dir() -> Path:
    return (WEB_DIR / "static").resolve()


def icon_path() -> Path | None:
    """Windows 用 .ico（exe / 窗口图标）。"""
    p = WEB_DIR / "static" / "favicon.ico"
    return p if p.is_file() else None


def icon_png_path() -> Path | None:
    """macOS / Linux 用 PNG（pywebview 在 GTK / Qt 下只收 PNG）。"""
    p = WEB_DIR / "static" / "icon.png"
    return p if p.is_file() else None


def user_data_dir() -> Path:
    """每用户数据目录（WebView 缓存、单实例锁、更新下载）：

    - Windows: %LOCALAPPDATA%\\sanming-hecan
    - macOS:   ~/Library/Application Support/sanming-hecan
    - Linux:   $XDG_DATA_HOME/sanming-hecan 或 ~/.local/share/sanming-hecan
    """
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = str(Path.home() / "Library" / "Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "sanming-hecan"


def platform_tag() -> str:
    """发布产物名里用的平台标记（与 updater.ASSET_PATTERNS 对应）。"""
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"
