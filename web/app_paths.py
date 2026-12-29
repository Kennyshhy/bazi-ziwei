# -*- coding: utf-8 -*-
"""三命合参 · 运行形态路径解析（源码 / PyInstaller 冻结共用的唯一一处判断）。

仓库把「Agent 技能」与「软件」分开存放：

    <repo>/skills/sanming-hecan/SKILL.md   # 技能包（scripts/ references/ assets/ examples/）
    <repo>/web/                            # 软件（网页服务 + 桌面应用打包）

冻结（打包）后，技能文件仍按原布局放进 PyInstaller 的资源目录（onedir 的
`_internal/`，即 `sys._MEIPASS`）：

    <root>/web/static  <root>/web/templates
    <root>/scripts/sanming.py  <root>/scripts/lib/*.py
    <root>/assets/classics  <root>/assets/calendar

源码运行时 `<root>` 是技能目录：优先 `<repo>/skills/sanming-hecan`，兼容旧布局
（`web/` 直接位于技能目录内）与并列部署（`<repo>/repo/bazi-ziwei`）。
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


SKILLS_DIR_NAME = "skills"
SKILL_DIR_NAME = "sanming-hecan"


def repo_root() -> Path:
    """技能目录（含 scripts/sanming.py 与 assets/）。"""
    if BUNDLE_DIR is not None:
        return BUNDLE_DIR
    env = os.environ.get("SANMING_DIR")
    if env:
        return Path(env).resolve()
    parent = WEB_DIR.parent
    candidates = (
        parent / SKILLS_DIR_NAME / SKILL_DIR_NAME,  # 仓库布局：<repo>/skills/sanming-hecan
        parent,                                     # 旧布局：web/ 直接位于技能目录内
        parent / "repo" / "bazi-ziwei",             # 独立部署：web/ 与技能仓库并列
    )
    for cand in candidates:
        if (cand / "scripts" / "sanming.py").is_file():
            return cand.resolve()
    return candidates[0].resolve()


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
