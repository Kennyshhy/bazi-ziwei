# -*- coding: utf-8 -*-
"""进程内排盘引擎 / 桌面外壳 / 路径解析 的回归测试（纯标准库 unittest）。"""
import contextlib
import io
import json
import os
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
SKILL = ROOT / "skills" / "sanming-hecan"
for _p in (str(WEB), str(SKILL / "scripts" / "lib"), str(SKILL / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import app_paths  # noqa: E402
import desktop  # noqa: E402
import engine  # noqa: E402
import server  # noqa: E402

for _tools in (str(ROOT / "web" / "tools"),):
    if _tools not in sys.path:
        sys.path.insert(0, _tools)

CHART_ARGS = ["all", "--solar", "1990-05-15", "--hour", "12:00", "--sex", "男",
              "--now", "2026-12-23", "--format", "json"]


class EngineTest(unittest.TestCase):
    def test_version(self):
        ok, out, err = engine.run(server.SANMING, ["--version"])
        self.assertTrue(ok, err)
        self.assertIn("sanming-hecan " + server.skill_version(), out)

    def test_chart_json(self):
        ok, out, err = engine.run(server.SANMING, CHART_ARGS)
        self.assertTrue(ok, err)
        data = json.loads(out)
        self.assertIn("bazi", data)
        self.assertIn("ziwei", data)

    def test_error_semantics_match_subprocess(self):
        """参数错误 → ok=False，stderr 带 argparse 的报错原文，_friendly_error 能取出可读信息。"""
        ok, out, err = engine.run(server.SANMING, ["bazi", "--solar", "1990-13-40", "--hour", "12:00",
                                                   "--sex", "男", "--format", "json"])
        self.assertFalse(ok)
        self.assertEqual(out, "")
        self.assertTrue(err.strip())
        msg = server._friendly_error(err, out)
        self.assertNotEqual(msg, "未知错误")
        self.assertIn("日期", msg)

    def test_missing_script(self):
        ok, out, err = engine.run(ROOT / "no-such-dir" / "sanming.py", ["--version"])
        self.assertFalse(ok)
        self.assertIn("找不到技能脚本", err)

    def test_concurrent_calls_do_not_interleave_output(self):
        """engine 用锁串行化 stdout 捕获：并发调用各自拿到完整、可解析的输出。"""
        results = []
        errors = []

        def worker(i):
            try:
                args = ["bazi", "--solar", f"199{i}-05-15", "--hour", "12:00", "--sex", "男",
                        "--now", "2026-12-23", "--format", "json"]
                ok, out, err = engine.run(server.SANMING, args)
                results.append((i, ok, out, err))
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 6)
        for i, ok, out, err in results:
            self.assertTrue(ok, f"{i}: {err}")
            data = json.loads(out)
            self.assertIn("bazi", data)


class ServerWiringTest(unittest.TestCase):
    def test_run_sanming_uses_in_process_engine(self):
        ok, out, err = server.run_sanming(["--version"])
        self.assertTrue(ok, err)
        self.assertIn("sanming-hecan", out)

    def test_bad_port_exits_without_blocking(self):
        """源码模式下 --gui + 非法端口必须立即返回 1 并打印原因（不能弹模态框挂住脚本/CI）。"""
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = server.main(["--gui", "--port", "70000"])
        self.assertEqual(rc, 1)
        self.assertIn("端口", buf.getvalue())

    def test_paths(self):
        self.assertEqual(app_paths.repo_root(), SKILL.resolve())
        self.assertTrue((app_paths.static_dir() / "index.html").is_file())
        self.assertTrue((app_paths.WEB_DIR / "templates").is_dir())
        self.assertFalse(app_paths.FROZEN)

    def test_desktop_shell_is_importable_without_opening_window(self):
        self.assertTrue(callable(desktop.run_app))
        self.assertTrue(callable(desktop.show_error))
        self.assertIn("sanming-hecan", str(desktop._storage_dir()))

    def test_linux_install_script_uses_absolute_desktop_paths(self):
        """Linux 安装脚本生成的 .desktop 必须用绝对路径（Exec / Icon 相对路径在应用菜单里无效）。"""
        import build_exe

        sh = build_exe.LINUX_INSTALL_SH
        self.assertIn("Exec=$DEST/sanming-hecan", sh)
        self.assertIn("Icon=$DEST/_internal/web/static/icon.png", sh)
        self.assertIn("StartupWMClass=Sanming-hecan", sh)
        self.assertNotIn("Exec=sanming-hecan/sanming-hecan", sh)

    def test_gui_failure_hint_per_platform(self):
        hint = server._gui_failure_hint()
        if sys.platform == "win32":
            self.assertIn("WebView2", hint)
        elif sys.platform == "darwin":
            self.assertIn("PyObjC", hint)
        else:
            self.assertIn("WebKit2GTK", hint)

    def test_single_instance_mutex(self):
        """同一进程内第二次获取同名互斥体应判定为“已有实例”（用独立互斥体名，不受本机正在运行的应用影响）。"""
        if sys.platform != "win32":
            self.skipTest("Windows only")
        orig = desktop._MUTEX_NAME
        desktop._MUTEX_NAME = f"Local\\sanming-hecan-test-{os.getpid()}"
        try:
            self.assertTrue(desktop.acquire_single_instance())
            self.assertFalse(desktop.acquire_single_instance())
        finally:
            desktop._MUTEX_NAME = orig


if __name__ == "__main__":
    unittest.main()
