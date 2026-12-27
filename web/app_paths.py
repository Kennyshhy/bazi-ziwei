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
    p = WEB_DIR / "static" / "favicon.ico"
    return p if p.is_file() else None
