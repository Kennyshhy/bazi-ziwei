"""把网页版打包成 Windows 单文件 exe（PyInstaller；赠 3 秒启动、双击即用）。

用法：python web/tools/build_exe.py [--onedir] [--console] [--no-icon]

  --onedir     打成目录版（dist/sanming-hecan/ 整个文件夹），启动更快、便于排查
  --console    保留控制台窗口（默认 windowed：双击不弹黑框，由桌面小窗口托管）
  --no-icon    不使用 web/static/favicon.ico 作为 exe 图标

默认产物：dist/sanming-hecan.exe（取消控制台窗口，双击后弹出小窗口并自动打开浏览器）。
需要先安装打包工具（仅打包时需要，运行 exe 的机器不需要 Python）：
    python -m pip install "pyinstaller>=6.11"
"""
import importlib.util
import os
import re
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

    这些脚本由 exe 的 --sanming-child 子进程用 runpy 在运行时加载，PyInstaller
    静态分析看不到它们的 import 语句，必须显式 --hidden-import（如 liuyao_core 的
    secrets、calendar_core 的 bisect），否则子进程会 ModuleNotFoundError。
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
    """--add-data 列表：按仓库布局把运行所需的静态资源打进解包目录 _MEIPASS。"""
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
    # scripts/lib 的 .py 必须作为源码文件放在 _MEIPASS/scripts/lib 下运行
    # （它们靠 __file__ 上溯三级找 assets/，不能编译进 PYZ）。
    for py in sorted((ROOT / "scripts" / "lib").glob("*.py")):
        args += ["--add-data", f"{py}{os.pathsep}scripts/lib"]
    return args


def main(argv: list) -> int:
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    unknown = [a for a in argv if a not in ("--onedir", "--console", "--no-icon")]
    if unknown:
        print("未知参数：", " ".join(unknown))
        print("用法：python web/tools/build_exe.py [--onedir] [--console] [--no-icon]")
        return 2
    if sys.platform != "win32":
        print("build_exe.py 只能在 Windows 上运行（PyInstaller 不能跨平台构建）。")
        return 1
    if importlib.util.find_spec("PyInstaller") is None:
        print("未安装 PyInstaller。请先执行：")
        print('    python -m pip install "pyinstaller>=6.11"')
        print("（PyPI 访问不畅时可加 -i https://mirrors.aliyun.com/pypi/simple/）")
        return 1

    onedir = "--onedir" in argv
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
        "--onedir" if onedir else "--onefile",
        "--console" if console else "--windowed",
        "--name", APP_NAME,
        "--paths", str(ROOT / "web"),
        "--hidden-import", "desktop",
        "--version-file", str(version_file),
        "--distpath", str(DIST_DIR),
        "--workpath", str(BUILD_DIR / "work"),
        "--specpath", str(BUILD_DIR),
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

    target = DIST_DIR / (f"{APP_NAME}/{APP_NAME}.exe" if onedir else f"{APP_NAME}.exe")
    if target.is_file():
        size_mb = target.stat().st_size / (1024 * 1024)
        print(f"构建完成：{target}（{size_mb:.1f} MB）")
        return 0
    print("构建命令成功，但未找到预期的 exe：", target)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
