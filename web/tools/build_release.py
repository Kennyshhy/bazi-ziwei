# -*- coding: utf-8 -*-
"""三命合参 · 发布构建（一键产出可上传 GitHub Releases 的资产 + SHA256SUMS.txt）。

用法：
    python web/tools/build_release.py            # 跑测试 → 打包应用 → 生成安装包 → 汇总 dist/release/
    python web/tools/build_release.py --skip-tests

产物（dist/release/）：
- Windows：sanming-hecan-setup-<版本>.exe（Inno Setup 安装程序，自动更新下载的就是它）
           sanming-hecan-<版本>-windows-portable.zip（绿色版）
- macOS  ：sanming-hecan-<版本>-macos.zip（含 sanming-hecan.app）
- Linux  ：sanming-hecan-<版本>-linux-x64.tar.gz（含 sanming-hecan/、install.sh、.desktop）
- 全部平台：SHA256SUMS.txt（`<sha256>  <文件名>`，与 updater.py 的校验格式一致）

Windows 安装包需要 Inno Setup 6 的 ISCC.exe：放在 PATH、或环境变量 ISCC、或默认安装位置
（%LOCALAPPDATA%\\Programs\\Inno Setup 6、C:\\Program Files (x86)\\Inno Setup 6）。
本脚本只负责本机平台；三平台发布由 .github/workflows/release.yml 在各平台 runner 上分别执行。
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "web" / "tools"
DIST = ROOT / "dist"
RELEASE_DIR = DIST / "release"
APP_NAME = "sanming-hecan"

if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

sys.path.insert(0, str(TOOLS))
import build_exe  # noqa: E402


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def find_iscc() -> str | None:
    env = os.environ.get("ISCC")
    if env and Path(env).is_file():
        return env
    found = shutil.which("ISCC.exe") or shutil.which("iscc")
    if found:
        return found
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Inno Setup 6" / "ISCC.exe",
    ]
    return str(next((c for c in candidates if c.is_file()), "")) or None


def build_installer(version: str) -> Path:
    iscc = find_iscc()
    if not iscc:
        raise SystemExit(
            "找不到 Inno Setup 6 的 ISCC.exe。请安装 Inno Setup 6"
            "（https://jrsoftware.org/isdl.php），或设置环境变量 ISCC 指向 ISCC.exe。"
        )
    out_dir = DIST / "installer"
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob(f"{APP_NAME}-setup-*.exe"):
        try:
            old.unlink()
        except OSError:
            pass
    cmd = [
        iscc,
        f"/DMyAppVersion={version}",
        f"/DSourceDir={DIST / APP_NAME}",
        f"/DOutputDir={out_dir}",
        str(TOOLS / "installer.iss"),
    ]
    print("执行：", " ".join(cmd))
    rc = subprocess.run(cmd, cwd=str(TOOLS)).returncode
    if rc != 0:
        raise SystemExit(f"Inno Setup 编译失败，返回码 {rc}")
    setup = out_dir / f"{APP_NAME}-setup-{version}.exe"
    if not setup.is_file():
        raise SystemExit(f"未找到安装包：{setup}")
    return setup


def zip_portable(version: str) -> Path:
    src = DIST / APP_NAME
    target = RELEASE_DIR / f"{APP_NAME}-{version}-windows-portable.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for f in sorted(src.rglob("*")):
            if f.is_file():
                zf.write(f, Path(APP_NAME) / f.relative_to(src))
    return target


def main(argv: list) -> int:
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    unknown = [a for a in argv if a != "--skip-tests"]
    if unknown:
        print("未知参数：", " ".join(unknown))
        return 2

    version = build_exe.read_version()
    print(f"发布版本：{version}（平台 {sys.platform}）")

    if "--skip-tests" not in argv:
        print("运行测试套件…")
        rc = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=str(ROOT)).returncode
        if rc != 0:
            print("测试未通过，终止发布构建。")
            return 1

    rc = build_exe.main([])
    if rc != 0:
        return rc

    if RELEASE_DIR.exists():
        shutil.rmtree(RELEASE_DIR)
    RELEASE_DIR.mkdir(parents=True)

    assets: list[Path] = []
    if sys.platform == "win32":
        setup = build_installer(version)
        assets.append(Path(shutil.copy2(setup, RELEASE_DIR / setup.name)))
        assets.append(zip_portable(version))
    elif sys.platform == "darwin":
        src = DIST / f"{APP_NAME}-{version}-macos.zip"
        if not src.is_file():
            raise SystemExit(f"未找到 macOS 产物：{src}")
        assets.append(Path(shutil.copy2(src, RELEASE_DIR / src.name)))
    else:
        src = DIST / f"{APP_NAME}-{version}-linux-x64.tar.gz"
        if not src.is_file():
            raise SystemExit(f"未找到 Linux 产物：{src}")
        assets.append(Path(shutil.copy2(src, RELEASE_DIR / src.name)))

    lines = [f"{sha256_file(a)}  {a.name}" for a in assets]
    (RELEASE_DIR / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n发布资产已生成：", RELEASE_DIR)
    for a in assets:
        print(f"  {a.name}  {a.stat().st_size / (1024 * 1024):.1f} MB  sha256={sha256_file(a)[:16]}…")
    print("  SHA256SUMS.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
