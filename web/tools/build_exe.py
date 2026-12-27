# -*- coding: utf-8 -*-
"""把网页版打包成 Windows 桌面应用（PyInstaller onedir + pywebview / Edge WebView2）。

用法：python web/tools/build_exe.py [--console] [--no-icon] [--clean-only]

默认产物：dist/sanming-hecan/  （整个文件夹就是绿色版软件，拷走即可用）
    dist/sanming-hecan/sanming-hecan.exe   双击打开应用窗口（无控制台）
    dist/sanming-hecan/_internal/          运行所需的 Python 运行时与资源

为什么用 onedir 而不是 onefile：
- onefile 每次启动都要把整包解压到 %TEMP%\\_MEIxxxx，慢且会残留临时目录；
- onedir 直接就地运行，启动快，排盘引擎（web/engine.py）也在进程内运行，不再派生第二个进程。

构建依赖（仅打包机需要；运行机器不需要 Python，也不需要安装本脚本的依赖）：
    python -m pip install "pyinstaller>=6.11" "pywebview>=6"
打包机需 Python 3.10+（脚本用了 sys.stdlib_module_names）。
运行机器需要 Microsoft Edge WebView2 运行时（Windows 11 自带；Windows 10 可装 Evergreen 运行时）。
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP_NAME = "sanming-hecan"
BUILD_DIR = ROOT / "build" / "pyinstaller"
DIST_DIR = ROOT / "dist"

if sys.stdout is not None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def read_version() -> str:
    text = (ROOT / "scripts" / "sanming.py").read_text(encoding="utf-8")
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
    names = set()
    files = [ROOT / "scripts" / "sanming.py", *sorted((ROOT / "scripts" / "lib").glob("*.py"))]
    for f in files:
        for m in pat.finditer(f.read_text(encoding="utf-8")):
            name = m.group(1)
            if name in own or name == "__future__":
                continue
            if name in sys.stdlib_module_names:
                names.add(name)
    return sorted(names)


def data_args() -> list:
    """--add-data 列表：按仓库布局把运行所需的静态资源放进解包目录（onedir 的 _internal/）。"""
    pairs = [
        (ROOT / "web" / "static", "web/static"),
        (ROOT / "web" / "templates", "web/templates"),
        (ROOT / "scripts" / "sanming.py", "scripts"),
        (ROOT / "assets" / "classics", "assets/classics"),
        (ROOT / "assets" / "calendar", "assets/calendar"),
    ]
    args = []
    for src, dest in pairs:
        args += ["--add-data", f"{src}{os.pathsep}{dest}"]
    # scripts/lib 的 .py 必须作为源码文件放在 _internal/scripts/lib 下由 engine.py 加载
    # （它们靠 __file__ 上溯三级找 assets/，不能编译进 PYZ）。
    for py in sorted((ROOT / "scripts" / "lib").glob("*.py")):
        args += ["--add-data", f"{py}{os.pathsep}scripts/lib"]
    return args


def main(argv: list) -> int:
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    unknown = [a for a in argv if a not in ("--console", "--no-icon")]
    if unknown:
        print("未知参数：", " ".join(unknown))
        print("用法：python web/tools/build_exe.py [--console] [--no-icon]")
        return 2
    if sys.platform != "win32":
        print("build_exe.py 只能在 Windows 上运行（PyInstaller 不能跨平台构建）。")
        return 1
    missing = [name for name in ("PyInstaller", "webview") if importlib.util.find_spec(name) is None]
    if missing:
        print("缺少构建依赖：" + "、".join(missing) + "。请先执行：")
        print('    python -m pip install "pyinstaller>=6.11" "pywebview>=6"')
        print("（PyPI 访问不畅时可加 -i https://mirrors.aliyun.com/pypi/simple/）")
        return 1

    console = "--console" in argv
    no_icon = "--no-icon" in argv

    version = read_version()
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    version_file = BUILD_DIR / "version_info.txt"
    version_file.write_text(version_info_text(version), encoding="utf-8")

    icon = ROOT / "web" / "static" / "favicon.ico"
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
        "--hidden-import", "webview.platforms.edgechromium",
        "--hidden-import", "webview.platforms.winforms",
        "--hidden-import", "webview.platforms.win32",
        "--hidden-import", "clr",
        "--version-file", str(version_file),
        "--distpath", str(DIST_DIR),
        "--workpath", str(BUILD_DIR / "work"),
        "--specpath", str(BUILD_DIR),
        "--exclude-module", "tkinter",
        "--exclude-module", "unittest",
        "--exclude-module", "pydoc",
        "--exclude-module", "doctest",
        "--exclude-module", "test",
    ]
    if icon.is_file() and not no_icon:
        cmd += ["--icon", str(icon)]
    for name in script_hidden_imports():
        cmd += ["--hidden-import", name]
    cmd += data_args()
    cmd.append(str(ROOT / "web" / "server.py"))

    print("PyInstaller 版本文件：", version_file)
    print("执行：", " ".join(cmd[:6]), "...")
    proc = subprocess.run(cmd, cwd=str(ROOT))
    if proc.returncode != 0:
        print("构建失败，返回码：", proc.returncode)
        return proc.returncode

    out_dir = DIST_DIR / APP_NAME
    target = out_dir / f"{APP_NAME}.exe"
    if target.is_file():
        total = sum(f.stat().st_size for f in out_dir.rglob("*") if f.is_file())
        print(f"构建完成：{target}")
        print(f"目录体积：{total / (1024 * 1024):.1f} MB（整个 {out_dir} 文件夹即绿色版软件，可整体拷贝）")
        return 0
    print("构建命令成功，但未找到预期的 exe：", target)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
