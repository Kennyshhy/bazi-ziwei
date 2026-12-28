# -*- coding: utf-8 -*-
"""三命合参 · 更新检查与下载（纯标准库，仅在用户主动点击「检查更新」时联网）。

流程（全部由用户显式触发，应用启动与排盘过程不发起任何网络请求）：

1. `check(current)`：读 GitHub Releases 列表，挑出比当前版本新的最新正式版，
   并按当前平台挑选对应安装包资产（Windows: setup exe；macOS: macos.zip；Linux: linux-x64.tar.gz）。
2. `download(release, ...)`：把资产下载到 `user_data_dir()/updates/`，先写临时文件再原子改名；
   用 GitHub 资产自带的 `digest`（sha256:…）或发布附件里的 `SHA256SUMS.txt` 校验 SHA-256，
   校验不过直接删除并报错。
3. `install(path)`：
   - Windows：生成一个 PowerShell 助手（不隶属于应用进程树）——等旧进程退出、单实例互斥体释放后，再以 `/SILENT /NORESTART`
     静默运行 Inno Setup 安装包（装完由安装程序自动重启应用）；调用方随后退出本进程；
   - macOS / Linux：在文件管理器里定位已校验的安装包，并返回覆盖安装说明（不做静默替换，避免破坏用户安装）。

安全边界：
- 只接受 https 且主机属于 GitHub 域名（api.github.com / github.com / objects.githubusercontent.com）的地址；
- 只允许安装 `user_data_dir()/updates/` 目录内的文件，拒绝任意路径；
- 未做代码签名的发行版：SHA-256 只能防传输损坏，不能防发布端被篡改——发布凭据安全由 GitHub 账号与
  CI Secret 负责；后续拿到代码签名证书后应在 `install()` 前追加 Authenticode 校验。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from app_paths import platform_tag, user_data_dir

DEFAULT_REPO = "Kennyshhy/bazi-ziwei"
RELEASES_URL = "https://api.github.com/repos/{repo}/releases?per_page=20"
SUMS_ASSET_NAME = "SHA256SUMS.txt"
ALLOWED_HOSTS = ("api.github.com", "github.com", "objects.githubusercontent.com")

# 发布产物命名约定（见 web/tools/build_exe.py 与 .github/workflows/release.yml）
ASSET_PATTERNS = {
    "windows": re.compile(r"^sanming-hecan-setup-(?P<ver>.+)\.exe$"),
    "macos": re.compile(r"^sanming-hecan-(?P<ver>.+)-macos\.zip$"),
    "linux": re.compile(r"^sanming-hecan-(?P<ver>.+)-linux-x64\.tar\.gz$"),
}


class UpdateError(Exception):
    """更新流程中的可读错误（网络不可达、发布缺少资产、校验失败等）。"""


def repo_slug() -> str:
    return os.environ.get("SANMING_UPDATE_REPO") or DEFAULT_REPO


def parse_version(text: str) -> tuple:
    """'v2.1.0' / '2.1.0-beta.1' → (2, 1, 0[, 1])；无法解析返回 ()。"""
    if not text:
        return ()
    m = re.search(r"(\d+(?:\.\d+)*)", str(text))
    if not m:
        return ()
    return tuple(int(x) for x in m.group(1).split("."))


def is_newer(candidate: str, current: str) -> bool:
    c, cur = parse_version(candidate), parse_version(current)
    if not c or not cur:
        return False
    n = max(len(c), len(cur))
    return c + (0,) * (n - len(c)) > cur + (0,) * (n - len(cur))


def _check_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        raise UpdateError(f"拒绝访问非 GitHub 地址：{url}")
    return url


def _fetch(url: str, timeout: int, opener=None, accept: str | None = None) -> bytes:
    _check_url(url)
    req = urllib.request.Request(url, headers={
        "User-Agent": "sanming-hecan-updater",
        "Accept": accept or "application/vnd.github+json",
    })
    opener = opener or urllib.request.urlopen
    try:
        with opener(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            headers = getattr(exc, "headers", None)
            remaining = headers.get("X-RateLimit-Remaining") if headers is not None else None
            if exc.code == 429 or remaining == "0":
                raise UpdateError("GitHub API 请求过于频繁（未登录限流 60 次/小时），请稍后再试") from None
            raise UpdateError(f"GitHub 拒绝访问（HTTP {exc.code}）") from None
        raise UpdateError(f"GitHub 返回 HTTP {exc.code}（{url}）") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise UpdateError(f"无法连接 GitHub：{reason}") from None


def _fetch_json(url: str, timeout: int, opener=None):
    raw = _fetch(url, timeout, opener=opener)
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise UpdateError("GitHub 返回了无法解析的数据") from None


def pick_asset(release: dict, platform: str | None = None) -> dict | None:
    """从 release 的 assets 里挑出当前平台的安装包资产；多个匹配时取版本号最大的。"""
    platform = platform or platform_tag()
    pattern = ASSET_PATTERNS.get(platform)
    if pattern is None:
        return None
    best = None
    for asset in release.get("assets") or []:
        name = str(asset.get("name") or "")
        m = pattern.match(name)
        if not m:
            continue
        ver = parse_version(m.group("ver"))
        if best is None or ver > best[0]:
            best = (ver, asset)
    return best[1] if best else None


def _select_release(releases, current: str, include_prerelease: bool = False) -> dict | None:
    candidates = []
    for rel in releases or []:
        if not isinstance(rel, dict) or rel.get("draft"):
            continue
        if rel.get("prerelease") and not include_prerelease:
            continue
        tag = rel.get("tag_name") or ""
        if parse_version(tag):
            candidates.append(rel)
    candidates.sort(key=lambda r: parse_version(r.get("tag_name") or ""), reverse=True)
    for rel in candidates:
        if is_newer(rel.get("tag_name") or "", current):
            return rel
    return candidates[0] if candidates else None


def summarize(rel: dict | None, current: str, platform: str) -> dict:
    if rel is None:
        return {"current": current, "latest": current, "hasUpdate": False, "platform": platform,
                "tag": "", "name": "", "notes": "", "publishedAt": "", "htmlUrl": "", "asset": None}
    tag = rel.get("tag_name") or ""
    asset = pick_asset(rel, platform)
    has_update = is_newer(tag, current)
    return {
        "current": current,
        "latest": (tag.lstrip("v") or tag) if has_update else current,
        "hasUpdate": has_update,
        "platform": platform,
        "tag": tag,
        "releaseTag": tag,
        "name": rel.get("name") or tag,
        "notes": rel.get("body") or "",
        "publishedAt": rel.get("published_at") or "",
        "htmlUrl": rel.get("html_url") or "",
        "prerelease": bool(rel.get("prerelease")),
        "asset": None if asset is None else {
            "name": asset.get("name"),
            "size": asset.get("size"),
            "digest": asset.get("digest"),
            "url": asset.get("browser_download_url") or asset.get("url"),
        },
    }


def check(current: str, repo: str | None = None, timeout: int = 15, opener=None,
          include_prerelease: bool = False, platform: str | None = None) -> dict:
    """查询最新发布并与当前版本比较；任何网络/格式问题都抛 UpdateError。"""
    rel = fetch_release(current, repo=repo, timeout=timeout, opener=opener,
                        include_prerelease=include_prerelease)
    return summarize(rel, current, platform or platform_tag())


def fetch_release(current: str, repo: str | None = None, timeout: int = 15, opener=None,
                  include_prerelease: bool = False) -> dict | None:
    """返回原始 release 对象（含全部 assets，供下载与校验使用）；没有发布时返回 None。"""
    repo = repo or repo_slug()
    releases = _fetch_json(RELEASES_URL.format(repo=repo), timeout, opener=opener)
    if not isinstance(releases, list):
        raise UpdateError("GitHub 返回的发布列表格式异常")
    return _select_release(releases, current, include_prerelease=include_prerelease)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def expected_sha256(release: dict, asset_name: str, timeout: int = 15, opener=None) -> str:
    """取期望的 SHA-256：优先 GitHub 资产 digest，其次发布附件 SHA256SUMS.txt。"""
    for asset in release.get("assets") or []:
        if asset.get("name") == asset_name:
            digest = str(asset.get("digest") or "")
            if digest.lower().startswith("sha256:"):
                return digest.split(":", 1)[1].strip().lower()
            break
    sums_asset = next((a for a in release.get("assets") or [] if a.get("name") == SUMS_ASSET_NAME), None)
    if sums_asset is None:
        raise UpdateError("发布未提供校验值（缺少 digest 与 SHA256SUMS.txt）")
    url = sums_asset.get("browser_download_url") or sums_asset.get("url")
    text = _fetch(url, timeout, opener=opener, accept="application/octet-stream").decode("utf-8", "replace")
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].lstrip("*") == asset_name:
            value = parts[0].strip().lower()
            if re.fullmatch(r"[0-9a-f]{64}", value):
                return value
    raise UpdateError(f"校验文件里没有 {asset_name} 的记录")


def updates_dir() -> Path:
    return user_data_dir() / "updates"


def download(release: dict, timeout: int = 120, opener=None, platform: str | None = None) -> dict:
    """下载并校验当前平台安装包，返回 {path, filename, sha256, size, verified}。"""
    platform = platform or platform_tag()
    asset = pick_asset(release, platform)
    if asset is None:
        raise UpdateError(f"该发布没有 {platform} 平台的安装包")
    name = str(asset.get("name") or "")
    url = asset.get("browser_download_url") or asset.get("url")
    if not name or not url or not re.fullmatch(r"[A-Za-z0-9._+-]+", name):
        raise UpdateError("发布资产名称或地址不合法")
    expect = expected_sha256(release, name, opener=opener)

    dest_dir = updates_dir()
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / name
    tmp = dest_dir / (name + ".part")
    req = urllib.request.Request(_check_url(url), headers={
        "User-Agent": "sanming-hecan-updater",
        "Accept": "application/octet-stream",
    })
    opener = opener or urllib.request.urlopen
    try:
        with opener(req, timeout=timeout) as resp, open(tmp, "wb") as out:
            shutil.copyfileobj(resp, out, length=1024 * 256)
    except urllib.error.HTTPError as exc:
        tmp.unlink(missing_ok=True)
        raise UpdateError(f"下载失败：GitHub 返回 HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        tmp.unlink(missing_ok=True)
        raise UpdateError(f"下载失败：{getattr(exc, 'reason', exc)}") from None

    actual = sha256_file(tmp)
    if actual != expect:
        tmp.unlink(missing_ok=True)
        raise UpdateError("安装包校验失败（SHA-256 不一致），已删除下载文件")
    os.replace(tmp, target)
    # 只保留本次下载的安装包，清掉之前版本的安装包与未完成的 .part，避免 updates/ 目录越积越大
    for old in dest_dir.iterdir():
        if old == target or not old.is_file():
            continue
        if old.name.endswith(".part") or (old.name.startswith("sanming-hecan-setup-") and old.suffix == ".exe"):
            try:
                old.unlink()
            except OSError:
                pass
    return {"path": str(target), "filename": name, "sha256": actual,
            "size": target.stat().st_size, "verified": True}


def is_inside_updates(path: Path) -> bool:
    try:
        path.resolve().relative_to(updates_dir().resolve())
        return True
    except (ValueError, OSError):
        return False


def _win_update_helper(installer: Path, pid: int) -> Path:
    """生成一个 PowerShell 助手：等旧进程（pid）退出后再静默运行安装程序。

    为什么需要：安装程序设置了 AppMutex，若应用还在运行，即使 /SILENT 也会弹
    “安装程序检测到应用正在运行”的确认框而卡住。所以由不隶属于应用进程树的
    PowerShell 助手轮询等待旧进程退出（互斥体随之释放），再启动安装程序。

    用 PowerShell 而不是批处理：无控制台的分离进程里 `ping` / `timeout` 都可能立即失败，
    导致等待循环空转；PowerShell 的 Start-Sleep / Get-Process 不依赖控制台，行为可靠。
    路径与 PID 经环境变量传入，避免路径中的空格 / 特殊字符破坏脚本。
    """
    helper = updates_dir() / "apply-update.ps1"
    helper.parent.mkdir(parents=True, exist_ok=True)
    # 清掉旧版本（批处理助手时代）遗留的 apply-update.cmd
    stale = helper.with_suffix(".cmd")
    if stale.exists():
        try:
            stale.unlink()
        except OSError:
            pass
    lines = [
        "# 三命合参 · 自动更新助手：等旧进程退出（单实例互斥体随之释放）后静默运行安装程序",
        "$oldPid = [int]$env:SANMING_UPDATE_PID",
        "$installer = $env:SANMING_UPDATE_INSTALLER",
        "for ($i = 0; $i -lt 120; $i++) {",
        "  if (-not (Get-Process -Id $oldPid -ErrorAction SilentlyContinue)) { break }",
        "  Start-Sleep -Milliseconds 1000",
        "}",
        "if (Get-Process -Id $oldPid -ErrorAction SilentlyContinue) { exit 1 }  # 旧进程 120 秒内未退出：不启动安装（否则会撞上互斥体卡住）",
        "if (-not (Test-Path -LiteralPath $installer)) { exit 2 }",
        "Start-Process -FilePath $installer -ArgumentList '/SILENT', '/NORESTART'",
        "exit 0",
    ]
    helper.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    return helper


def _powershell_exe() -> str:
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    candidate = Path(root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(candidate) if candidate.is_file() else "powershell.exe"


def install(path: Path | str) -> dict:
    """启动安装或定位已校验的安装包。返回 {action, message, exiting}。"""
    path = Path(path)
    if not is_inside_updates(path) or not path.is_file():
        raise UpdateError("安装包路径不合法")
    if sys.platform == "win32":
        if path.suffix.lower() != ".exe":
            raise UpdateError("Windows 安装包应为 .exe")
        try:
            helper = _win_update_helper(path, os.getpid())
            env = dict(os.environ)
            env["SANMING_UPDATE_INSTALLER"] = str(path)
            env["SANMING_UPDATE_PID"] = str(os.getpid())
            # 注意：不能用 DETACHED_PROCESS——无控制台的 PowerShell 里 Start-Process 会静默失败（实测）；
            # CREATE_NO_WINDOW + CREATE_NEW_PROCESS_GROUP 即可脱离应用进程组并隐藏窗口。
            subprocess.Popen(
                [_powershell_exe(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-WindowStyle", "Hidden", "-File", str(helper)],
                env=env,
                close_fds=True,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=(getattr(subprocess, "CREATE_NO_WINDOW", 0)
                               | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)),
            )
        except OSError as exc:
            raise UpdateError(f"无法启动安装程序：{exc}") from None
        return {"action": "installer-started", "exiting": True,
                "message": "安装程序将在应用退出后自动运行：安装完成后会自动打开新版本。"}
    # macOS / Linux：不静默替换，只在文件管理器里定位已校验的安装包
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
            msg = (f"已下载并校验 {path.name}。在 Finder 中解压后，把 sanming-hecan.app 拖到「应用程序」覆盖旧版即可；"
                   "首次打开未公证的应用需右键（或 Control-点击）→ 打开。")
        else:
            subprocess.Popen(["xdg-open", str(path.parent)])
            msg = f"已下载并校验 {path.name}。解压后覆盖原安装目录（或重新运行 install.sh）即可完成升级。"
    except OSError as exc:
        msg = f"已下载并校验：{path}（无法自动打开文件管理器：{exc}）"
    return {"action": "revealed", "exiting": False, "message": msg}
