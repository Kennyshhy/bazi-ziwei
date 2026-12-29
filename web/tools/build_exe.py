# -*- coding: utf-8 -*-
"""把网页版打包成桌面应用（PyInstaller onedir + pywebview），支持 Windows / macOS / Linux。

用法：python web/tools/build_exe.py [--console] [--no-icon]

产物（dist/ 下）：
- Windows：dist/sanming-hecan/sanming-hecan.exe（绿色目录版；安装包由 build_release.py 生成）
- macOS  ：dist/sanming-hecan.app 与 dist/sanming-hecan-<版本>-macos.zip
- Linux  ：dist/sanming-hecan/（含 install.sh 与 sanming-hecan.desktop）与 dist/sanming-hecan-<版本>-linux-x64.tar.gz

为什么用 onedir 而不是 onefile：
- onefile 每次启动都要把整包解压到临时目录（慢且会残留）；
- onedir 就地运行，启动快，排盘引擎（web/engine.py）也在进程内运行，不再派生第二个进程。

构建依赖（仅打包机需要；运行机器不需要 Python）：
    python -m pip install "pyinstaller>=6.11" "pywebview>=6"
- Windows 运行机器：Microsoft Edge WebView2 运行时（Windows 11 自带）
- macOS：系统自带 WKWebView；产物未签名/未公证，首次打开需右键 → 打开
- Linux：需系统已装 GTK3 + WebKit2GTK（python3-gi / gir1.2-webkit2-4.1）；见 web/README.md
"""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]      # 仓库根（含 web/ 与 skills/）
SKILL_ROOT = ROOT / "skills" / "sanming-hecan"    # 技能包（scripts/ assets/）
APP_NAME = "sanming-hecan"
BUILD_DIR = ROOT / "build" / "pyinstaller"
DIST_DIR = ROOT / "dist"

if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def read_version() -> str:
    text = (SKILL_ROOT / "scripts" / "sanming.py").read_text(encoding="utf-8")
    m = re.search(r'^VERSION\s*=\s*["\']([^"\']+)', text, re.M)
    return m.group(1) if m else "0.0.0"


def version_tuple(version: str) -> tuple:
    parts = [int(x) for x in re.findall(r"\d+", version)][:4]
    while len(parts) < 4:
        parts.append(0)
    return tuple(parts)


def version_info_text(version: str) -> str:
    vt = version_tuple(version)
    return f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={vt},
    prodvers={vt},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '080404b0',
        [StringStruct('CompanyName', 'Kennyshhy'),
         StringStruct('FileDescription', '三命合参 · 可交互排盘台'),
         StringStruct('FileVersion', '{version}'),
         StringStruct('InternalName', '{APP_NAME}'),
         StringStruct('LegalCopyright', 'MIT License'),
         StringStruct('OriginalFilename', '{APP_NAME}.exe'),
         StringStruct('ProductName', '三命合参 (sanming-hecan)'),
         StringStruct('ProductVersion', '{version}')])
    ]),
    VarFileInfo([VarStruct('Translation', [0x0804, 1200])])
  ]
)
"""


def script_hidden_imports() -> list:
    """scripts/ 与 scripts/lib/ 用到的标准库顶层模块名。

    scripts/sanming.py 由 web/engine.py 在运行时按文件路径动态加载（importlib），
    PyInstaller 的静态分析看不到它的 import 语句，必须显式 --hidden-import
    （如 liuyao_core 的 secrets、calendar_core 的 bisect），否则冻结后 ModuleNotFoundError。
    """
    own = {"bazi_core", "bazi_view", "bazi_enrich", "ziwei_core", "meihua_core",
           "liuyao_core", "tree_text", "calendar_core"}
    pat = re.compile(r"^\s*(?:import|from)\s+([A-Za-z_][A-Za-z0-9_]*)", re.M)
    stdlib = getattr(sys, "stdlib_module_names", None)  # Python 3.10+
    names = set()
    files = [SKILL_ROOT / "scripts" / "sanming.py", *sorted((SKILL_ROOT / "scripts" / "lib").glob("*.py"))]
    for f in files:
        for m in pat.finditer(f.read_text(encoding="utf-8")):
            name = m.group(1)
            if name in own or name == "__future__":
                continue
            if stdlib is None or name in stdlib:  # 3.9：scripts 只允许标准库，全部收进来即可
                names.add(name)
    return sorted(names)


def data_args() -> list:
    """--add-data 列表：按仓库布局把运行所需的静态资源放进解包目录。"""
    pairs = [
        (ROOT / "web" / "static", "web/static"),
        (ROOT / "web" / "templates", "web/templates"),
        (SKILL_ROOT / "scripts" / "sanming.py", "scripts"),
        (SKILL_ROOT / "assets" / "classics", "assets/classics"),
        (SKILL_ROOT / "assets" / "calendar", "assets/calendar"),
    ]
    args = []
    for src, dest in pairs:
        args += ["--add-data", f"{src}{os.pathsep}{dest}"]
    # scripts/lib 的 .py 必须作为源码文件放在解包目录的 scripts/lib 下由 engine.py 加载
    # （它们靠 __file__ 上溯三级找 assets/，不能编译进 PYZ）。
    for py in sorted((SKILL_ROOT / "scripts" / "lib").glob("*.py")):
        args += ["--add-data", f"{py}{os.pathsep}scripts/lib"]
    return args


def _platform_hidden_imports() -> list:
    if sys.platform == "win32":
        return ["webview.platforms.edgechromium", "webview.platforms.winforms",
                "webview.platforms.win32", "clr"]
    if sys.platform == "darwin":
        return ["webview.platforms.cocoa"]
    return ["webview.platforms.gtk", "gi", "gi.repository.Gtk", "gi.repository.WebKit2"]


def _run(cmd: list, cwd: Path | None = None) -> int:
    print("执行：", " ".join(str(c) for c in cmd[:8]), "...")
    return subprocess.run([str(c) for c in cmd], cwd=str(cwd or ROOT)).returncode


def _make_icns() -> Path | None:
    """macOS：用 icon.png 生成 .icns（sips + iconutil 是系统自带工具）。失败返回 None。"""
    png = ROOT / "web" / "static" / "icon.png"
    if not png.is_file() or sys.platform != "darwin":
        return None
    iconset = BUILD_DIR / "sanming-hecan.iconset"
    out = BUILD_DIR / "sanming-hecan.icns"
    try:
        if iconset.exists():
            shutil.rmtree(iconset)
        iconset.mkdir(parents=True, exist_ok=True)
        for size in (16, 32, 128, 256, 512):
            for scale, suffix in ((1, ""), (2, "@2x")):
                px = size * scale
                dst = iconset / f"icon_{size}x{size}{suffix}.png"
                r = subprocess.run(["sips", "-z", str(px), str(px), str(png), "--out", str(dst)],
                                   capture_output=True)
                if r.returncode != 0:
                    return None
        r = subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(out)], capture_output=True)
        return out if r.returncode == 0 and out.is_file() else None
    except OSError:
        return None


def _package_macos(version: str) -> Path | None:
    app = DIST_DIR / f"{APP_NAME}.app"
    if not app.is_dir():
        print("未找到 .app 产物：", app)
        return None
    zip_path = DIST_DIR / f"{APP_NAME}-{version}-macos.zip"
    if zip_path.exists():
        zip_path.unlink()
    rc = _run(["ditto", "-c", "-k", "--keepParent", str(app), str(zip_path)])
    if rc != 0 or not zip_path.is_file():
        print("ditto 打包失败")
        return None
    return zip_path


LINUX_INSTALL_SH = """#!/bin/sh
# 三命合参 · Linux 安装 / 升级脚本（把应用装到 ~/.local/opt/sanming-hecan 并创建桌面入口）
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/opt/sanming-hecan"
BIN="$HOME/.local/bin"
DESKTOP="$HOME/.local/share/applications"
mkdir -p "$DEST" "$BIN" "$DESKTOP"
rm -rf "$DEST.new"
cp -a "$HERE/sanming-hecan" "$DEST.new"
rm -rf "$DEST"
mv "$DEST.new" "$DEST"
ln -sf "$DEST/sanming-hecan" "$BIN/sanming-hecan"
# 桌面入口写绝对路径（Exec / Icon 用相对路径在应用菜单里无法解析）
cat > "$DESKTOP/sanming-hecan.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=三命合参
Comment=八字 · 紫微 · 梅花 · 六爻 本地排盘台
Exec=$DEST/sanming-hecan
Icon=$DEST/_internal/web/static/icon.png
Terminal=false
Categories=Utility;
StartupWMClass=Sanming-hecan
EOF
update-desktop-database "$DESKTOP" >/dev/null 2>&1 || true
echo "已安装到 $DEST；可从应用菜单或终端运行 sanming-hecan 启动。"
"""


def _package_linux(version: str) -> Path | None:
    app_dir = DIST_DIR / APP_NAME
    if not (app_dir / APP_NAME).is_file():
        print("未找到 Linux 产物：", app_dir / APP_NAME)
        return None
    stage = DIST_DIR / "linux-stage"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    shutil.copytree(app_dir, stage / APP_NAME)
    (stage / "install.sh").write_text(LINUX_INSTALL_SH, encoding="utf-8")
    os.chmod(stage / "install.sh", 0o755)
    tar_path = DIST_DIR / f"{APP_NAME}-{version}-linux-x64.tar.gz"
    rc = _run(["tar", "-czf", str(tar_path), "-C", str(stage), "."])
    shutil.rmtree(stage, ignore_errors=True)
    if rc != 0 or not tar_path.is_file():
        print("tar 打包失败")
        return None
    return tar_path


def _linux_preflight() -> int:
    """Linux 打包前检查 PyGObject + WebKit2GTK typelib（缺了构建出的包打不开窗口）。"""
    if importlib.util.find_spec("gi") is None:
        print("缺少 PyGObject（gi）。请安装系统包后用系统 python3 运行本脚本：")
        print("    sudo apt install python3-gi python3-gi-cairo gir1.2-webkit2-4.1 gir1.2-gtk-3.0")
        return 1
    try:
        import gi
        for ver in ("4.1", "4.0"):
            try:
                gi.require_version("WebKit2", ver)
                return 0
            except ValueError:
                continue
    except Exception as exc:  # noqa: BLE001
        print("无法导入 gi：", exc)
        return 1
    print("缺少 WebKit2GTK typelib。请安装：sudo apt install gir1.2-webkit2-4.1")
    return 1


def main(argv: list) -> int:
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    unknown = [a for a in argv if a not in ("--console", "--no-icon")]
    if unknown:
        print("未知参数：", " ".join(unknown))
        print("用法：python web/tools/build_exe.py [--console] [--no-icon]")
        return 2
    if sys.platform not in ("win32", "darwin") and not sys.platform.startswith("linux"):
        print("不支持的平台：", sys.platform)
        return 1
    missing = [name for name in ("PyInstaller", "webview") if importlib.util.find_spec(name) is None]
    if missing:
        print("缺少构建依赖：" + "、".join(missing) + "。请先执行：")
        print('    python -m pip install "pyinstaller>=6.11" "pywebview>=6"')
        print("（PyPI 访问不畅时可加 -i https://mirrors.aliyun.com/pypi/simple/）")
        return 1

    console = "--console" in argv
    no_icon = "--no-icon" in argv
    if sys.platform.startswith("linux"):
        rc = _linux_preflight()
        if rc != 0:
            return rc
    version = read_version()
    BUILD_DIR.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--noupx",
        "--onedir",
        "--console" if console else "--windowed",
        "--name", APP_NAME,
        "--paths", str(ROOT / "web"),
        "--hidden-import", "desktop",
        "--hidden-import", "engine",
        "--hidden-import", "app_paths",
        "--hidden-import", "updater",
        "--distpath", str(DIST_DIR),
        "--workpath", str(BUILD_DIR / "work"),
        "--specpath", str(BUILD_DIR),
        # 自定义 hook：补齐 PyInstaller 未自带的 gi.repository.WebKit2（收集 WebKit2 typelib）
        "--additional-hooks-dir", str(ROOT / "web" / "tools" / "hooks"),
        "--exclude-module", "tkinter",
        "--exclude-module", "unittest",
        "--exclude-module", "pydoc",
        "--exclude-module", "doctest",
        "--exclude-module", "test",
    ]
    for name in _platform_hidden_imports():
        cmd += ["--hidden-import", name]
    for name in script_hidden_imports():
        cmd += ["--hidden-import", name]

    if sys.platform == "win32":
        version_file = BUILD_DIR / "version_info.txt"
        version_file.write_text(version_info_text(version), encoding="utf-8")
        cmd += ["--version-file", str(version_file)]
        icon = ROOT / "web" / "static" / "favicon.ico"
        if icon.is_file() and not no_icon:
            cmd += ["--icon", str(icon)]
    elif sys.platform == "darwin":
        cmd += ["--osx-bundle-identifier", "com.kennyshhy.sanming-hecan"]
        icns = None if no_icon else _make_icns()
        if icns is not None:
            cmd += ["--icon", str(icns)]
    cmd += data_args()
    cmd.append(str(ROOT / "web" / "server.py"))

    rc = _run(cmd)
    if rc != 0:
        print("构建失败，返回码：", rc)
        return rc

    if sys.platform == "win32":
        out_dir = DIST_DIR / APP_NAME
        target = out_dir / f"{APP_NAME}.exe"
        if not target.is_file():
            print("构建命令成功，但未找到预期的 exe：", target)
            return 1
        total = sum(f.stat().st_size for f in out_dir.rglob("*") if f.is_file())
        print(f"构建完成：{target}")
        print(f"目录体积：{total / (1024 * 1024):.1f} MB（安装包 / 绿色压缩包由 web/tools/build_release.py 生成）")
        return 0

    if sys.platform == "darwin":
        pkg = _package_macos(version)
    else:
        pkg = _package_linux(version)
    if pkg is None:
        return 1
    size = pkg.stat().st_size / (1024 * 1024)
    print(f"构建完成：{pkg}（{size:.1f} MB）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
