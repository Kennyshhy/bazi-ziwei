# -*- coding: utf-8 -*-
"""更新检查 / 下载校验 / 安装路径保护 / 服务端更新接口 的回归测试（不访问真实网络）。"""
import hashlib
import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
SKILL = ROOT / "skills" / "sanming-hecan"
for _p in (str(WEB), str(SKILL / "scripts" / "lib"), str(SKILL / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import server  # noqa: E402
import updater  # noqa: E402

PAYLOAD = b"fake-installer-bytes-" * 64
PAYLOAD_SHA = hashlib.sha256(PAYLOAD).hexdigest()


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


class FakeOpener:
    """按 URL 返回预置内容，记录请求过的地址。"""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        self.calls.append(url)
        for key, body in self.routes.items():
            if key in url:
                return FakeResponse(body if isinstance(body, bytes) else json.dumps(body).encode("utf-8"))
        raise AssertionError(f"未预置的 URL：{url}")


def make_release(tag="v2.1.0", assets=None, prerelease=False, draft=False, body="更新说明"):
    return {
        "tag_name": tag,
        "name": f"三命合参 {tag}",
        "body": body,
        "draft": draft,
        "prerelease": prerelease,
        "published_at": "2027-01-01T00:00:00Z",
        "html_url": f"https://github.com/Kennyshhy/bazi-ziwei/releases/tag/{tag}",
        "assets": assets if assets is not None else [
            {"name": f"sanming-hecan-setup-{tag.lstrip('v')}.exe", "size": len(PAYLOAD),
             "digest": f"sha256:{PAYLOAD_SHA}",
             "browser_download_url": f"https://github.com/Kennyshhy/bazi-ziwei/releases/download/{tag}/sanming-hecan-setup-{tag.lstrip('v')}.exe"},
            {"name": f"sanming-hecan-{tag.lstrip('v')}-macos.zip", "size": 123, "digest": None,
             "browser_download_url": f"https://github.com/Kennyshhy/bazi-ziwei/releases/download/{tag}/sanming-hecan-{tag.lstrip('v')}-macos.zip"},
            {"name": f"sanming-hecan-{tag.lstrip('v')}-linux-x64.tar.gz", "size": 456, "digest": None,
             "browser_download_url": f"https://github.com/Kennyshhy/bazi-ziwei/releases/download/{tag}/sanming-hecan-{tag.lstrip('v')}-linux-x64.tar.gz"},
        ],
    }


class VersionTest(unittest.TestCase):
    def test_parse_version(self):
        self.assertEqual(updater.parse_version("v2.1.0"), (2, 1, 0))
        self.assertEqual(updater.parse_version("2.0.0-beta.1"), (2, 0, 0))
        self.assertEqual(updater.parse_version(""), ())
        self.assertEqual(updater.parse_version("abc"), ())

    def test_is_newer(self):
        self.assertTrue(updater.is_newer("v2.1.0", "2.0.0"))
        self.assertTrue(updater.is_newer("v2.0.1", "2.0.0"))
        self.assertTrue(updater.is_newer("v2.0.0.1", "2.0.0"))
        self.assertFalse(updater.is_newer("v2.0.0", "2.0.0"))
        self.assertFalse(updater.is_newer("v1.9.9", "2.0.0"))
        self.assertFalse(updater.is_newer("", "2.0.0"))


class ReleaseSelectionTest(unittest.TestCase):
    def test_pick_asset_per_platform(self):
        rel = make_release()
        self.assertEqual(updater.pick_asset(rel, "windows")["name"], "sanming-hecan-setup-2.1.0.exe")
        self.assertEqual(updater.pick_asset(rel, "macos")["name"], "sanming-hecan-2.1.0-macos.zip")
        self.assertEqual(updater.pick_asset(rel, "linux")["name"], "sanming-hecan-2.1.0-linux-x64.tar.gz")
        self.assertIsNone(updater.pick_asset({"assets": []}, "windows"))

    def test_check_finds_newer_release_and_skips_prerelease(self):
        routes = {"/releases": [
            make_release("v2.2.0", prerelease=True),
            make_release("v2.1.0"),
            make_release("v2.0.0"),
        ]}
        info = updater.check("2.0.0", repo="o/r", opener=FakeOpener(routes), platform="windows")
        self.assertTrue(info["hasUpdate"])
        self.assertEqual(info["latest"], "2.1.0")
        self.assertEqual(info["tag"], "v2.1.0")
        self.assertEqual(info["asset"]["name"], "sanming-hecan-setup-2.1.0.exe")
        self.assertIn("更新说明", info["notes"])
        self.assertEqual(info["platform"], "windows")

    def test_check_up_to_date(self):
        routes = {"/releases": [make_release("v2.0.0")]}
        info = updater.check("2.0.0", repo="o/r", opener=FakeOpener(routes), platform="windows")
        self.assertFalse(info["hasUpdate"])
        self.assertEqual(info["latest"], "2.0.0")

    def test_check_rejects_non_github_url(self):
        with self.assertRaises(updater.UpdateError):
            updater._check_url("http://example.com/x")
        with self.assertRaises(updater.UpdateError):
            updater._check_url("https://evil.example.com/x")

    def test_check_network_error_is_readable(self):
        def boom(req, timeout=None):
            raise urllib.error.URLError("getaddrinfo failed")

        with self.assertRaises(updater.UpdateError) as ctx:
            updater.check("2.0.0", repo="o/r", opener=boom)
        self.assertIn("无法连接 GitHub", str(ctx.exception))

    def test_rate_limit_403_is_readable(self):
        def limited(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {"X-RateLimit-Remaining": "0"}, None)

        with self.assertRaises(updater.UpdateError) as ctx:
            updater.check("2.0.0", repo="o/r", opener=limited)
        self.assertIn("过于频繁", str(ctx.exception))

    def test_plain_403_is_readable(self):
        def forbidden(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

        with self.assertRaises(updater.UpdateError) as ctx:
            updater.check("2.0.0", repo="o/r", opener=forbidden)
        self.assertIn("拒绝访问", str(ctx.exception))


class ChecksumTest(unittest.TestCase):
    def test_expected_sha256_from_digest(self):
        rel = make_release()
        self.assertEqual(updater.expected_sha256(rel, "sanming-hecan-setup-2.1.0.exe"), PAYLOAD_SHA)

    def test_expected_sha256_from_sums_file(self):
        rel = make_release(assets=[
            {"name": "sanming-hecan-2.1.0-macos.zip", "size": 1, "digest": None,
             "browser_download_url": "https://github.com/o/r/releases/download/v2.1.0/sanming-hecan-2.1.0-macos.zip"},
            {"name": "SHA256SUMS.txt", "size": 10, "digest": None,
             "browser_download_url": "https://github.com/o/r/releases/download/v2.1.0/SHA256SUMS.txt"},
        ])
        sums = f"{'a' * 64}  other.zip\n{PAYLOAD_SHA}  sanming-hecan-2.1.0-macos.zip\n".encode()
        opener = FakeOpener({"SHA256SUMS.txt": sums})
        self.assertEqual(updater.expected_sha256(rel, "sanming-hecan-2.1.0-macos.zip", opener=opener), PAYLOAD_SHA)

    def test_expected_sha256_missing_raises(self):
        rel = make_release(assets=[{"name": "sanming-hecan-setup-2.1.0.exe", "size": 1, "digest": None,
                                    "browser_download_url": "https://github.com/o/r/x.exe"}])
        with self.assertRaises(updater.UpdateError):
            updater.expected_sha256(rel, "sanming-hecan-setup-2.1.0.exe", opener=FakeOpener({}))


class DownloadTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.updates = Path(self._tmp.name) / "updates"
        self._orig_updates_dir = updater.updates_dir
        updater.updates_dir = lambda: self.updates

    def tearDown(self):
        updater.updates_dir = self._orig_updates_dir
        self._tmp.cleanup()

    def test_download_and_verify(self):
        rel = make_release()
        opener = FakeOpener({"sanming-hecan-setup-2.1.0.exe": PAYLOAD})
        res = updater.download(rel, opener=opener, platform="windows")
        self.assertTrue(res["verified"])
        self.assertEqual(res["sha256"], PAYLOAD_SHA)
        self.assertEqual(res["filename"], "sanming-hecan-setup-2.1.0.exe")
        saved = self.updates / res["filename"]
        self.assertEqual(saved.read_bytes(), PAYLOAD)
        self.assertFalse((self.updates / (res["filename"] + ".part")).exists())

    def test_download_rejects_bad_checksum_and_cleans_up(self):
        rel = make_release()
        opener = FakeOpener({"sanming-hecan-setup-2.1.0.exe": b"tampered"})
        with self.assertRaises(updater.UpdateError) as ctx:
            updater.download(rel, opener=opener, platform="windows")
        self.assertIn("校验失败", str(ctx.exception))
        self.assertEqual(list(self.updates.iterdir()), [])

    def test_install_rejects_path_outside_updates_dir(self):
        outside = Path(self._tmp.name) / "evil.exe"
        outside.write_bytes(b"x")
        with self.assertRaises(updater.UpdateError):
            updater.install(outside)
        # 目录穿越也不行
        self.updates.mkdir(parents=True, exist_ok=True)
        with self.assertRaises(updater.UpdateError):
            updater.install(self.updates / ".." / "evil.exe")

    def test_install_rejects_missing_file(self):
        self.updates.mkdir(parents=True, exist_ok=True)
        with self.assertRaises(updater.UpdateError):
            updater.install(self.updates / "sanming-hecan-setup-9.9.9.exe")

    def test_win_update_helper_waits_for_old_process(self):
        """Windows 自动更新助手（PowerShell）：轮询旧 PID 退出后才静默运行安装程序（避免 AppMutex 弹框卡住）。"""
        helper = updater._win_update_helper(Path("C:/x/sanming-hecan-setup-2.1.0.exe"), 4321)
        text = helper.read_text(encoding="utf-8-sig")
        self.assertEqual(helper.parent, self.updates)
        self.assertEqual(helper.suffix, ".ps1")
        self.assertIn("Get-Process -Id $oldPid", text)
        self.assertIn("Start-Sleep", text)
        self.assertIn("$env:SANMING_UPDATE_PID", text)
        self.assertIn("$env:SANMING_UPDATE_INSTALLER", text)
        self.assertIn("'/SILENT', '/NORESTART'", text)
        self.assertIn("exit 1", text)  # 旧进程未退出时不得启动安装程序

    def test_download_removes_previous_setup_files(self):
        self.updates.mkdir(parents=True, exist_ok=True)
        old_setup = self.updates / "sanming-hecan-setup-2.0.0.exe"
        old_setup.write_bytes(b"old")
        leftover_part = self.updates / "sanming-hecan-setup-2.1.0.exe.part"
        leftover_part.write_bytes(b"partial")
        other = self.updates / "apply-update.cmd"
        other.write_text("@echo off", encoding="ascii")
        opener = FakeOpener({"sanming-hecan-setup-2.1.0.exe": PAYLOAD})
        res = updater.download(make_release(), opener=opener, platform="windows")
        self.assertEqual(res["filename"], "sanming-hecan-setup-2.1.0.exe")
        self.assertFalse(old_setup.exists())
        self.assertFalse(leftover_part.exists())
        self.assertTrue(other.exists())  # 其它文件不受影响


class UpdateApiTest(unittest.TestCase):
    """走真实 HTTP 路由，但把联网函数替换为桩。"""

    @classmethod
    def setUpClass(cls):
        cls.httpd = server._LocalHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _get(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def _post(self, path, body):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_check_route(self):
        orig = updater.check
        updater.check = lambda current, *a, **k: {"current": current, "latest": "2.1.0", "hasUpdate": True,
                                                  "tag": "v2.1.0", "platform": "windows", "asset": {"name": "x.exe"}}
        try:
            status, data = self._get("/api/update/check")
        finally:
            updater.check = orig
        self.assertEqual(status, 200)
        self.assertTrue(data["hasUpdate"])
        self.assertEqual(data["current"], server.skill_version())

    def test_check_route_maps_update_error_to_502(self):
        orig = updater.check

        def boom(current, *a, **k):
            raise updater.UpdateError("无法连接 GitHub：offline")

        updater.check = boom
        try:
            status, data = self._get("/api/update/check")
        finally:
            updater.check = orig
        self.assertEqual(status, 502)
        self.assertIn("无法连接 GitHub", data["error"])

    def test_download_route_rejects_when_up_to_date(self):
        orig = updater.fetch_release
        updater.fetch_release = lambda current, *a, **k: make_release("v" + current)
        try:
            status, data = self._post("/api/update/download", {"tag": "v" + server.skill_version()})
        finally:
            updater.fetch_release = orig
        self.assertEqual(status, 400)
        self.assertIn("最新版本", data["error"])

    def test_download_route_downloads_and_install_rejects_bad_name(self):
        tmp = tempfile.TemporaryDirectory()
        orig_fetch, orig_download, orig_dir = updater.fetch_release, updater.download, updater.updates_dir
        updater.fetch_release = lambda current, *a, **k: make_release("v99.0.0")
        updater.updates_dir = lambda: Path(tmp.name)
        updater.download = lambda rel, *a, **k: {"path": str(Path(tmp.name) / "sanming-hecan-setup-99.0.0.exe"),
                                                 "filename": "sanming-hecan-setup-99.0.0.exe", "sha256": "0" * 64,
                                                 "size": 10, "verified": True}
        try:
            status, data = self._post("/api/update/download", {"tag": "v99.0.0"})
            self.assertEqual(status, 200)
            self.assertEqual(data["filename"], "sanming-hecan-setup-99.0.0.exe")
            self.assertNotIn("path", data)  # 不暴露本机绝对路径
            status, data = self._post("/api/update/install", {"filename": "..\\..\\evil.exe"})
            self.assertEqual(status, 400)
            self.assertIn("不合法", data["error"])
        finally:
            updater.fetch_release, updater.download, updater.updates_dir = orig_fetch, orig_download, orig_dir
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
