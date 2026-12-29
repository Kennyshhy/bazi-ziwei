# -*- coding: utf-8 -*-
"""网页端 AI 解读 / 角色匹配 / 页面补算的回归测试（纯标准库 unittest）。

覆盖：
- ai.normalize_ai_config：请求 > 环境变量 > 默认值；校验与密钥不回显；
- 提示词拼装（bazi / ziwei / zonghe / poster / global / character）与可复制「提示词包」；
- 三张单文件海报（八字四柱盘 / 紫微十二宫盘 / 综合印证本地事实版与 AI JSON 版）；
- /api/poster、/api/tree 与 /api/interpret(kind=poster) 的海报渲染联动；
- OpenAI 兼容 / Anthropic 接口的本地模拟 HTTP 调用（不访问外网）；
- server.api_ai_status / api_ai_prompt / api_interpret / api_ai_test 的端到端联动；
- supplement 星宿：出生农历优先、紫微安星日回退与晚子时说明。

Run:  python -m unittest discover -s tests -v   (from repo root)
"""
import contextlib
import io
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
SKILL = ROOT / "skills" / "sanming-hecan"
LIB = SKILL / "scripts" / "lib"
SCRIPTS = SKILL / "scripts"
for _p in (str(WEB), str(LIB), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ai  # noqa: E402
import ai_cli  # noqa: E402
import daming1566  # noqa: E402
import posters  # noqa: E402
import supplement  # noqa: E402
import server  # noqa: E402

AI_ENV_KEYS = (
    "SANMING_AI_PROVIDER", "SANMING_AI_BASE_URL", "SANMING_AI_API_KEY",
    "SANMING_AI_MODEL", "SANMING_AI_MAX_TOKENS", "SANMING_AI_TIMEOUT",
) + tuple(src[0] for src in ai.HARNESS_KEY_SOURCES) + (
    # 自动复用 harness 环境变量时可能读取的配套覆盖变量
    "ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL", "OPENAI_BASE_URL", "OPENAI_MODEL",
)

CHART_BODY = {
    "calendar": "solar", "date": "1990-05-15", "leap": False, "timeMode": "hour", "hour": "12:00",
    "shichen": "午", "sex": "男", "now": "2026-12-23", "place": "北京", "trueSolar": False,
    "longitude": "", "dstPolicy": "auto", "ziweiYear": "lunar", "leapRule": "fix",
    "sihuaVariant": "standard", "deceasedYear": "",
}


class MockApi:
    """本机模拟 AI 接口：记录请求，按 responder(rec) -> (status, payload) 返回 JSON。"""

    def __init__(self, responder):
        self.requests = []
        self._responder = responder
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def do_POST(self):  # noqa: N802
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b""
                try:
                    body = json.loads(raw.decode("utf-8"))
                except Exception:  # noqa: BLE001
                    body = None
                rec = {
                    "path": self.path,
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "body": body,
                }
                outer.requests.append(rec)
                status, payload = outer._responder(rec)
                data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):  # noqa: D401
                pass

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    @property
    def base(self):
        return "http://127.0.0.1:%d" % self.port

    def close(self):
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=5)


def _openai_reply(text="## 一、全局总览\n测试正文", finish="stop", model="mock-model"):
    return {
        "id": "chatcmpl-test",
        "model": model,
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": text},
            "finish_reason": finish,
        }],
        "usage": {"prompt_tokens": 12, "completion_tokens": 34},
    }


def _anthropic_reply(text="## 一、全局总览\nAnthropic 测试正文", stop="end_turn", model="claude-opus-5-5"):
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": [
            {"type": "thinking", "thinking": "先看命盘事实单……"},
            {"type": "text", "text": text},
        ],
        "stop_reason": stop,
        "usage": {"input_tokens": 20, "output_tokens": 30},
    }


class _EnvIsolated(unittest.TestCase):
    def setUp(self):
        self._saved_env = {k: os.environ.get(k) for k in AI_ENV_KEYS}
        for k in AI_ENV_KEYS:
            os.environ.pop(k, None)

    def tearDown(self):
        for k, v in self._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


# ---------------------------------------------------------------------------
# 配置合并与校验
# ---------------------------------------------------------------------------

class AiConfigTests(_EnvIsolated):
    def test_default_openai_requires_key(self):
        with self.assertRaises(ai.AiConfigError):
            ai.normalize_ai_config({})
        cfg = ai.normalize_ai_config({"apiKey": "sk-test-123"})
        self.assertEqual(cfg["provider"], "openai")
        self.assertEqual(cfg["base_url"], "https://api.openai.com/v1")
        self.assertEqual(cfg["model"], "gpt-4o-mini")
        self.assertEqual((cfg["max_tokens"], cfg["timeout"]), (4096, 180))
        self.assertEqual(cfg["api_key"], "sk-test-123")

    def test_anthropic_defaults(self):
        with self.assertRaises(ai.AiConfigError):
            ai.normalize_ai_config({"provider": "anthropic"})
        cfg = ai.normalize_ai_config({"provider": "anthropic", "apiKey": "sk-ant-x"})
        self.assertEqual(cfg["base_url"], "https://api.anthropic.com")
        self.assertEqual(cfg["model"], "claude-opus-5-5")
        self.assertEqual((cfg["max_tokens"], cfg["timeout"]), (16000, 300))

    def test_loopback_openai_allows_empty_key(self):
        cfg = ai.normalize_ai_config({
            "provider": "openai-compatible",
            "baseUrl": "http://127.0.0.1:11434/v1/",
            "model": "qwen2.5:7b",
        })
        self.assertEqual(cfg["provider"], "openai")
        self.assertEqual(cfg["api_key"], "")
        self.assertEqual(cfg["base_url"], "http://127.0.0.1:11434/v1")

    def test_env_and_request_precedence(self):
        os.environ.update({
            "SANMING_AI_PROVIDER": "openai",
            "SANMING_AI_BASE_URL": "https://env.example.com/v1",
            "SANMING_AI_API_KEY": "sk-env",
            "SANMING_AI_MODEL": "env-model",
            "SANMING_AI_MAX_TOKENS": "1234",
            "SANMING_AI_TIMEOUT": "99",
        })
        cfg = ai.normalize_ai_config({})
        self.assertEqual(
            (cfg["provider"], cfg["base_url"], cfg["model"], cfg["api_key"],
             cfg["max_tokens"], cfg["timeout"]),
            ("openai", "https://env.example.com/v1", "env-model", "sk-env", 1234, 99),
        )
        cfg = ai.normalize_ai_config({
            "provider": "anthropic", "baseUrl": "https://req.example.com", "apiKey": "sk-req",
            "model": "req-model", "maxTokens": 500, "timeout": 30,
        })
        self.assertEqual(
            (cfg["provider"], cfg["base_url"], cfg["model"], cfg["api_key"],
             cfg["max_tokens"], cfg["timeout"]),
            ("anthropic", "https://req.example.com", "req-model", "sk-req", 500, 30),
        )

    def test_model_default_follows_known_host(self):
        cfg = ai.normalize_ai_config({"apiKey": "sk-x", "baseUrl": "https://api.deepseek.com/v1"})
        self.assertEqual(cfg["model"], "deepseek-chat")
        cfg2 = ai.normalize_ai_config({"apiKey": "sk-x", "baseUrl": "https://api.moonshot.cn/v1"})
        self.assertEqual(cfg2["model"], "moonshot-v1-8k")

    def test_invalid_inputs(self):
        bad = [
            "not-a-dict",
            {"provider": "bogus", "apiKey": "k"},
            {"provider": "openai", "apiKey": "k", "baseUrl": "ftp://example.com"},
            {"provider": "openai", "apiKey": "k", "baseUrl": "https://user:pass@example.com/v1"},
            {"provider": "openai", "apiKey": "k", "baseUrl": "https://exa mple.com/v1"},
            {"provider": "openai", "apiKey": "k", "baseUrl": "https://exa\nmple.com/v1"},
            {"provider": "openai", "apiKey": "sk bad"},
            {"provider": "openai", "apiKey": "k", "maxTokens": 1},
            {"provider": "openai", "apiKey": "k", "maxTokens": 99999},
            {"provider": "openai", "apiKey": "k", "maxTokens": "abc"},
            {"provider": "openai", "apiKey": "k", "timeout": 5},
            {"provider": "openai", "apiKey": 123},
        ]
        for item in bad:
            with self.subTest(item=item):
                with self.assertRaises(ai.AiConfigError):
                    ai.normalize_ai_config(item)

    def test_max_tokens_ceiling_allows_long_reports(self):
        cfg = ai.normalize_ai_config({"provider": "anthropic", "apiKey": "k", "maxTokens": 40000})
        self.assertEqual(cfg["max_tokens"], 40000)
        cfg2 = ai.normalize_ai_config({"provider": "anthropic", "apiKey": "k", "maxTokens": 64000})
        self.assertEqual(cfg2["max_tokens"], 64000)
        with self.assertRaises(ai.AiConfigError):
            ai.normalize_ai_config({"provider": "anthropic", "apiKey": "k", "maxTokens": 64001})

    def test_env_status_does_not_leak_key(self):
        os.environ["SANMING_AI_PROVIDER"] = "anthropic"
        os.environ["SANMING_AI_API_KEY"] = "sk-ant-very-secret"
        st = ai.env_status()
        self.assertEqual(st["service"], "sanming-ai")
        self.assertEqual(st["provider"], "anthropic")
        self.assertTrue(st["hasKey"])
        self.assertTrue(st["configured"])
        self.assertEqual([k["id"] for k in st["kinds"]],
                         ["bazi", "ziwei", "zonghe", "poster", "global", "character"])
        self.assertEqual(len(st["presets"]), 9)
        dumped = json.dumps(st, ensure_ascii=False)
        self.assertNotIn("sk-ant-very-secret", dumped)
        self.assertNotIn("apiKey", st)
        self.assertNotIn("api_key", st)
        # 未配置（默认 openai 公网地址）时 configured=False
        for k in AI_ENV_KEYS:
            os.environ.pop(k, None)
        st2 = ai.env_status()
        self.assertFalse(st2["hasKey"])
        self.assertFalse(st2["configured"])
        self.assertEqual(st2["keySource"], "")
        self.assertEqual(st2["keyLabel"], "")

    # ---- 自动复用 harness 环境变量里的 API Key --------------------------------

    def test_harness_anthropic_auth_token_detected(self):
        # 典型场景：Claude Code / Cherry Studio Agent 注入 ANTHROPIC_AUTH_TOKEN + ANTHROPIC_BASE_URL + ANTHROPIC_MODEL
        os.environ.update({
            "ANTHROPIC_AUTH_TOKEN": "sk-harness-token",
            "ANTHROPIC_BASE_URL": "http://127.0.0.1:49832",
            "ANTHROPIC_MODEL": "cherryai-subscription:deepseek-v4.1-flash-1214",
        })
        cfg = ai.normalize_ai_config({})
        self.assertEqual(cfg["provider"], "anthropic")
        self.assertEqual(cfg["base_url"], "http://127.0.0.1:49832")
        self.assertEqual(cfg["model"], "cherryai-subscription:deepseek-v4.1-flash-1214")
        self.assertEqual(cfg["api_key"], "sk-harness-token")
        self.assertEqual(cfg["key_source"], "ANTHROPIC_AUTH_TOKEN")
        self.assertEqual((cfg["max_tokens"], cfg["timeout"]), (16000, 300))

    def test_harness_deepseek_and_openai_detected(self):
        os.environ["DEEPSEEK_API_KEY"] = "sk-ds"
        cfg = ai.normalize_ai_config({})
        self.assertEqual(cfg["provider"], "openai")
        self.assertEqual(cfg["base_url"], "https://api.deepseek.com/v1")
        self.assertEqual(cfg["model"], "deepseek-chat")
        self.assertEqual(cfg["api_key"], "sk-ds")
        self.assertEqual(cfg["key_source"], "DEEPSEEK_API_KEY")

        for k in AI_ENV_KEYS:
            os.environ.pop(k, None)
        os.environ.update({
            "OPENAI_API_KEY": "sk-oai",
            "OPENAI_BASE_URL": "https://gateway.example.com/v1/",
            "OPENAI_MODEL": "gpt-test",
        })
        cfg2 = ai.normalize_ai_config({})
        self.assertEqual(cfg2["provider"], "openai")
        self.assertEqual(cfg2["base_url"], "https://gateway.example.com/v1")
        self.assertEqual(cfg2["model"], "gpt-test")
        self.assertEqual(cfg2["api_key"], "sk-oai")
        self.assertEqual(cfg2["key_source"], "OPENAI_API_KEY")

    def test_request_and_sanming_key_beat_harness(self):
        os.environ["ANTHROPIC_AUTH_TOKEN"] = "sk-harness-token"
        cfg = ai.normalize_ai_config({"provider": "anthropic", "apiKey": "sk-req"})
        self.assertEqual(cfg["api_key"], "sk-req")
        self.assertEqual(cfg["key_source"], "request")
        os.environ["SANMING_AI_API_KEY"] = "sk-sanming"
        cfg2 = ai.normalize_ai_config({})
        self.assertEqual(cfg2["api_key"], "sk-sanming")
        self.assertEqual(cfg2["key_source"], "SANMING_AI_API_KEY")

    def test_harness_key_only_sent_to_matching_host_or_loopback(self):
        os.environ["ANTHROPIC_AUTH_TOKEN"] = "sk-harness-token"
        # 显式换到别的服务（OpenAI）：不能把 Anthropic 的 Key 发过去，报错里点明未自动使用
        with self.assertRaises(ai.AiConfigError) as ctx:
            ai.normalize_ai_config({"provider": "openai", "baseUrl": "https://api.openai.com/v1"})
        self.assertIn("ANTHROPIC_AUTH_TOKEN", str(ctx.exception))
        # 显式换成别的 Anthropic 主机：同样拒绝
        with self.assertRaises(ai.AiConfigError) as ctx2:
            ai.normalize_ai_config({"provider": "anthropic", "baseUrl": "https://evil.example.com"})
        self.assertIn("ANTHROPIC_AUTH_TOKEN", str(ctx2.exception))
        # 同主机（默认官方地址）或本机回环代理：允许复用
        cfg = ai.normalize_ai_config({"provider": "anthropic", "baseUrl": "https://api.anthropic.com"})
        self.assertEqual(cfg["api_key"], "sk-harness-token")
        self.assertEqual(cfg["key_source"], "ANTHROPIC_AUTH_TOKEN")
        cfg2 = ai.normalize_ai_config({"provider": "anthropic", "baseUrl": "http://127.0.0.1:9999"})
        self.assertEqual(cfg2["api_key"], "sk-harness-token")
        # 只填 Base URL 不选接口类型：按默认 openai 处理，不会把 Anthropic Key 配过去；回环可无 Key
        cfg3 = ai.normalize_ai_config({"baseUrl": "http://127.0.0.1:11434/v1", "model": "qwen2.5:7b"})
        self.assertEqual(cfg3["provider"], "openai")
        self.assertEqual(cfg3["api_key"], "")

    def test_env_status_reports_harness_source_without_leaking(self):
        os.environ.update({
            "ANTHROPIC_AUTH_TOKEN": "sk-harness-token",
            "ANTHROPIC_BASE_URL": "http://127.0.0.1:49832",
            "ANTHROPIC_MODEL": "harness-model",
        })
        st = ai.env_status()
        self.assertTrue(st["hasKey"])
        self.assertTrue(st["configured"])
        self.assertEqual(st["provider"], "anthropic")
        self.assertEqual(st["baseUrl"], "http://127.0.0.1:49832")
        self.assertEqual(st["model"], "harness-model")
        self.assertEqual(st["keySource"], "ANTHROPIC_AUTH_TOKEN")
        self.assertIn("ANTHROPIC_AUTH_TOKEN", st["keyLabel"])
        self.assertIn("Anthropic", st["keyLabel"])
        dumped = json.dumps(st, ensure_ascii=False)
        self.assertNotIn("sk-harness-token", dumped)
        self.assertNotIn("apiKey", st)
        self.assertNotIn("api_key", st)
        # SANMING_AI_BASE_URL 指向别家时：不报告 harness Key 已配置
        os.environ["SANMING_AI_BASE_URL"] = "https://api.openai.com/v1"
        st2 = ai.env_status()
        self.assertFalse(st2["hasKey"])
        self.assertFalse(st2["configured"])
        self.assertEqual(st2["keySource"], "")


# ---------------------------------------------------------------------------
# 提示词拼装
# ---------------------------------------------------------------------------

FACTSHEET_SAMPLE = "【排盘事实单】\n四柱：庚午 辛巳 庚辰 壬午\n日主：庚金\n"


def _supp_sample():
    return {
        "available": True,
        "order": ["xingzuo", "minggua", "xingxiu"],
        "items": {
            "xingzuo": {"label": "星座", "value": "金牛座", "sub": "4月20日–5月20日", "basis": "按公历日期段"},
            "minggua": {"label": "命卦", "value": "乾卦", "sub": "西四命 · 立春年 1990", "basis": "三元命卦"},
            "xingxiu": {"label": "星宿", "value": "房宿", "sub": "东方青龙 · 农历九月廿九", "basis": "二十七宿"},
        },
    }


class PromptTests(unittest.TestCase):
    def test_global_messages(self):
        groups = {
            "bazi": [{"book": "滴天髓", "chapter": "天干", "quote": "甲木参天，脱胎要火", "use": "论日主"}],
            "ziwei": [{"book": "紫微斗数全书", "chapter": "", "quote": "紫微为帝座", "use": ""}],
        }
        system, user = ai.build_messages("global", FACTSHEET_SAMPLE, _supp_sample(), groups)
        self.assertIn("硬性规则", system)
        self.assertIn("不得自行重算", system)
        self.assertIn("页面补算", system)
        for sec in ("## 一、全局总览", "## 二、八字全局", "## 三、紫微斗数", "## 四、命卦与星宿",
                    "## 五、三系统合参", "## 六、性格", "## 七、当前阶段", "## 八、反证与校准"):
            self.assertIn(sec, user)
        self.assertIn("【排盘事实单】", user)
        self.assertIn("- 星座：金牛座", user)
        self.assertIn("《滴天髓·天干》：「甲木参天，脱胎要火」", user)
        self.assertIn("《紫微斗数全书》：「紫微为帝座」", user)
        self.assertIn(ai.DISCLAIMERS["global"], user)

    def test_character_messages(self):
        system, user = ai.build_messages("character", FACTSHEET_SAMPLE, _supp_sample())
        self.assertIn("大明王朝1566", system)
        self.assertIn("【大明王朝1566 角色名单】", user)
        self.assertIn("主推", user)
        self.assertIn("备选", user)
        for name in ("海瑞", "严嵩", "张居正", "吕芳"):
            self.assertIn(name, user)
        self.assertIn("## 最像的角色", user)
        self.assertIn(ai.DISCLAIMERS["character"], user)
        self.assertNotIn("可引用古籍原文", user)
        self.assertNotIn("古籍原文", system)

    def test_unknown_kind_and_empty_factsheet(self):
        with self.assertRaises(ai.AiConfigError):
            ai.build_messages("nope", FACTSHEET_SAMPLE, _supp_sample())
        with self.assertRaises(ai.AiConfigError):
            ai.build_messages("global", "   ", _supp_sample())

    def test_prompt_bundle(self):
        g = ai.build_prompt_bundle("global", FACTSHEET_SAMPLE, _supp_sample(), {})
        self.assertTrue(g["ok"])
        self.assertEqual(g["kind"], "global")
        self.assertEqual(g["title"], "AI 全局命理解读")
        self.assertIn("# 三命合参 · AI 全局命理解读 · 提示词包", g["combined"])
        self.assertIn("## 系统指令", g["combined"])
        self.assertIn("## 用户消息", g["combined"])
        self.assertIn("可引用古籍原文", g["combined"])
        self.assertIn("（本盘未提供可引用古籍原文，请不要引用古籍）", g["combined"])
        self.assertEqual(g["suggestedMaxTokens"], 4096)
        self.assertEqual(g["characterNote"], "")
        self.assertEqual(g["disclaimer"], ai.DISCLAIMERS["global"])
        c = ai.build_prompt_bundle("character", FACTSHEET_SAMPLE, _supp_sample())
        self.assertEqual(c["title"], "《大明王朝1566》角色匹配")
        self.assertEqual(c["suggestedMaxTokens"], 2048)
        self.assertEqual(c["characterNote"], daming1566.CHARACTER_NOTE)
        self.assertNotIn("可引用古籍原文", c["combined"])
        self.assertIn(ai.DISCLAIMERS["character"], c["combined"])


# ---------------------------------------------------------------------------
# 接口调用（本机 mock，不访问外网）
# ---------------------------------------------------------------------------

class ProviderMockTests(_EnvIsolated):
    def test_openai_compatible_call(self):
        srv = MockApi(lambda rec: (200, _openai_reply()))
        self.addCleanup(srv.close)
        cfg = ai.normalize_ai_config({
            "provider": "openai", "baseUrl": srv.base + "/v1",
            "model": "mock-model", "apiKey": "sk-test-key",
        })
        res = ai.call_llm("SYS 系统", "USER 用户", cfg, max_tokens=321)
        self.assertEqual(res["text"], "## 一、全局总览\n测试正文")
        self.assertEqual(res["model"], "mock-model")
        self.assertEqual(res["finish_reason"], "stop")
        self.assertFalse(res["truncated"])
        self.assertEqual(res["usage"], {"input_tokens": 12, "output_tokens": 34})
        req = srv.requests[0]
        self.assertEqual(req["path"], "/v1/chat/completions")
        self.assertEqual(req["headers"]["authorization"], "Bearer sk-test-key")
        self.assertEqual(req["body"]["model"], "mock-model")
        self.assertEqual(req["body"]["max_tokens"], 321)
        self.assertFalse(req["body"]["stream"])
        self.assertEqual([m["role"] for m in req["body"]["messages"]], ["system", "user"])
        self.assertEqual(req["body"]["messages"][0]["content"], "SYS 系统")
        self.assertEqual(req["body"]["messages"][1]["content"], "USER 用户")

    def test_openai_truncated_and_list_content(self):
        def responder(rec):
            return 200, {
                "model": "m",
                "choices": [{
                    "message": {"content": [
                        {"type": "text", "text": "第一段"},
                        {"type": "output_text", "text": "第二段"},
                    ]},
                    "finish_reason": "length",
                }],
            }
        srv = MockApi(responder)
        self.addCleanup(srv.close)
        cfg = ai.normalize_ai_config({"baseUrl": srv.base + "/v1", "apiKey": "k"})
        res = ai.call_llm("s", "u", cfg)
        self.assertEqual(res["text"], "第一段\n第二段")
        self.assertTrue(res["truncated"])

    def test_openai_max_completion_tokens_retry(self):
        def responder(rec):
            if "max_tokens" in (rec["body"] or {}):
                return 400, {"error": {"message": (
                    "Unsupported parameter: 'max_tokens' is not supported with this model. "
                    "Use 'max_completion_tokens' instead."
                )}}
            return 200, _openai_reply("ok")

        srv = MockApi(responder)
        self.addCleanup(srv.close)
        cfg = ai.normalize_ai_config({"baseUrl": srv.base + "/v1", "apiKey": "k", "model": "o-test"})
        res = ai.call_llm("s", "u", cfg, max_tokens=777)
        self.assertEqual(res["text"], "ok")
        self.assertEqual(len(srv.requests), 2)
        self.assertIn("max_tokens", srv.requests[0]["body"])
        self.assertNotIn("max_tokens", srv.requests[1]["body"])
        self.assertEqual(srv.requests[1]["body"]["max_completion_tokens"], 777)

    def test_http_error_maps_and_hides_key(self):
        secret = "sk-secret-abc123"

        def responder(rec):
            return 401, {"error": {"message": "Incorrect API key provided: " + secret}}

        srv = MockApi(responder)
        self.addCleanup(srv.close)
        cfg = ai.normalize_ai_config({"baseUrl": srv.base + "/v1", "apiKey": secret})
        with self.assertRaises(ai.AiProviderError) as cm:
            ai.call_llm("s", "u", cfg)
        msg = str(cm.exception)
        self.assertIn("401", msg)
        self.assertIn("认证失败", msg)
        self.assertNotIn(secret, msg)
        self.assertIn("***", msg)

    def test_anthropic_call_headers_and_fallbacks(self):
        srv = MockApi(lambda rec: (200, _anthropic_reply()))
        self.addCleanup(srv.close)
        cfg = ai.normalize_ai_config({"provider": "anthropic", "baseUrl": srv.base, "apiKey": "sk-ant-test"})
        res = ai.call_llm("SYS 系统", "USER 用户", cfg)
        # 只取 text 块，不把 thinking 块拼进正文
        self.assertEqual(res["text"], "## 一、全局总览\nAnthropic 测试正文")
        self.assertEqual(res["finish_reason"], "end_turn")
        self.assertFalse(res["truncated"])
        self.assertEqual(res["usage"], {"input_tokens": 20, "output_tokens": 30})
        req = srv.requests[0]
        self.assertEqual(req["path"], "/v1/messages")
        self.assertEqual(req["headers"]["x-api-key"], "sk-ant-test")
        self.assertEqual(req["headers"]["anthropic-version"], "2026-10-21")
        self.assertEqual(ai.ANTHROPIC_VERSION, "2026-10-21")
        self.assertEqual(req["headers"]["anthropic-beta"], "server-side-fallback-2026-07-01")
        self.assertEqual(ai.ANTHROPIC_FALLBACK_BETA, "server-side-fallback-2026-07-01")
        body = req["body"]
        self.assertEqual(body["model"], "claude-opus-5-5")
        self.assertEqual(body["max_tokens"], 16000)
        self.assertEqual(body["system"], "SYS 系统")
        self.assertEqual(body["messages"], [{"role": "user", "content": "USER 用户"}])
        self.assertEqual(body["fallbacks"], "default")

    def test_anthropic_refusal_and_truncation(self):
        srv = MockApi(lambda rec: (200, {
            "model": "claude-opus-5-5", "content": [], "stop_reason": "refusal",
            "usage": {"input_tokens": 5, "output_tokens": 0},
        }))
        self.addCleanup(srv.close)
        cfg = ai.normalize_ai_config({"provider": "anthropic", "baseUrl": srv.base, "apiKey": "k"})
        with self.assertRaises(ai.AiProviderError) as cm:
            ai.call_llm("s", "u", cfg)
        self.assertIn("refusal", str(cm.exception))
        srv2 = MockApi(lambda rec: (200, _anthropic_reply(stop="max_tokens")))
        self.addCleanup(srv2.close)
        cfg2 = ai.normalize_ai_config({"provider": "anthropic", "baseUrl": srv2.base, "apiKey": "k"})
        res = ai.call_llm("s", "u", cfg2)
        self.assertTrue(res["truncated"])

    def test_anthropic_fallback_retry_on_unsupported_beta(self):
        def responder(rec):
            if rec["body"] and "fallbacks" in rec["body"]:
                return 400, {"type": "error", "error": {
                    "type": "invalid_request_error",
                    "message": "fallbacks: Extra inputs are not permitted",
                }}
            return 200, _anthropic_reply()

        srv = MockApi(responder)
        self.addCleanup(srv.close)
        cfg = ai.normalize_ai_config({"provider": "anthropic", "baseUrl": srv.base, "apiKey": "k"})
        res = ai.call_llm("s", "u", cfg)
        self.assertTrue(res["text"])
        self.assertEqual(len(srv.requests), 2)
        self.assertIn("fallbacks", srv.requests[0]["body"])
        self.assertNotIn("fallbacks", srv.requests[1]["body"])
        self.assertIn("anthropic-beta", srv.requests[0]["headers"])
        self.assertNotIn("anthropic-beta", srv.requests[1]["headers"])


# ---------------------------------------------------------------------------
# server 层端到端（排盘子进程 + 本机 mock 接口）
# ---------------------------------------------------------------------------

class ServerAiTests(_EnvIsolated):
    def test_api_ai_status(self):
        st = server.api_ai_status()
        self.assertEqual(st["service"], "sanming-ai")
        self.assertEqual([k["id"] for k in st["kinds"]],
                         ["bazi", "ziwei", "zonghe", "poster", "global", "character"])
        self.assertTrue(all(k["title"] for k in st["kinds"]))

    def test_api_ai_prompt_global_and_character(self):
        g = server.api_ai_prompt(dict(CHART_BODY, kind="global"))
        self.assertEqual(g["kind"], "global")
        self.assertEqual(g["suggestedMaxTokens"], 4096)
        self.assertIn("## 二、八字全局", g["combined"])
        self.assertIn("可引用古籍原文", g["combined"])
        self.assertIn("排盘事实单", g["combined"])
        self.assertIn("页面补算", g["combined"])
        self.assertTrue(g["factsheet"])
        # 星宿按出生农历（1990-05-15 → 农历四月廿一）起算，而不是紫微晚子时安星日
        self.assertIn("农历四月廿一", g["combined"])
        c = server.api_ai_prompt(dict(CHART_BODY, kind="character"))
        self.assertEqual(c["kind"], "character")
        self.assertEqual(c["suggestedMaxTokens"], 2048)
        self.assertIn("大明王朝1566", c["combined"])
        self.assertTrue(c["characterNote"])
        self.assertNotIn("可引用古籍原文", c["combined"])
        with self.assertRaises(server.BadRequest):
            server.api_ai_prompt(dict(CHART_BODY, kind="nope"))

    def test_api_ai_prompt_separate_bazi_ziwei_zonghe_poster(self):
        # 八字独立解读
        b = server.api_ai_prompt(dict(CHART_BODY, kind="bazi"))
        self.assertEqual(b["title"], "八字命理解读")
        self.assertIn("子平派", b["system"])
        self.assertIn("只解读「八字」", b["system"])
        self.assertIn("六大维度", b["user"])
        self.assertIn("## 0. 前置声明", b["user"])
        self.assertIn("【前置声明】", b["system"])
        self.assertIn("【固定声明】", b["system"])
        self.assertIn("排盘事实单", b["user"])
        self.assertEqual(b["suggestedMaxTokens"], 4096)
        # 紫微独立解读
        z = server.api_ai_prompt(dict(CHART_BODY, kind="ziwei"))
        self.assertEqual(z["title"], "紫微斗数解读")
        self.assertIn("三合派", z["system"])
        self.assertIn("只解读「紫微斗数」", z["system"])
        self.assertIn("🔴", z["user"])
        self.assertIn("命格主轴速览", z["user"])
        self.assertIn("排盘事实单", z["user"])
        # 综合印证：未提供独立报告时给出明确占位提示
        g = server.api_ai_prompt(dict(CHART_BODY, kind="zonghe"))
        self.assertEqual(g["title"], "八字·紫微综合印证")
        self.assertIn("【八字独立分析】", g["user"])
        self.assertIn("【紫微独立分析】", g["user"])
        self.assertIn("未提供——请直接从《排盘事实单》", g["user"])
        self.assertIn("冲突判定规则", g["user"])
        self.assertIn("🟢 印证", g["system"])
        # 带独立报告时原样嵌入
        g2 = server.api_ai_prompt(dict(CHART_BODY, kind="zonghe",
                                       reports={"bazi": "八字独立报告占位内容AAA", "ziwei": "紫微独立报告占位内容BBB"}))
        self.assertIn("八字独立报告占位内容AAA", g2["user"])
        self.assertIn("紫微独立报告占位内容BBB", g2["user"])
        self.assertNotIn("未提供——请直接从", g2["user"])
        # 印证海报 JSON
        p = server.api_ai_prompt(dict(CHART_BODY, kind="poster"))
        self.assertEqual(p["title"], "综合印证海报（JSON）")
        self.assertIn("JSON Schema", p["user"])
        self.assertIn("verdict-yes", p["user"])
        self.assertIn("绝对只输出 JSON", p["user"])
        self.assertIn("海报", p["disclaimer"])
        self.assertNotIn("可引用古籍原文", p["user"])
        # 非法的 reports 形态被忽略而不是报错
        g3 = server.api_ai_prompt(dict(CHART_BODY, kind="zonghe", reports=["bad"]))
        self.assertIn("未提供——请直接从", g3["user"])

    def test_api_interpret_openai_mock(self):
        srv = MockApi(lambda rec: (200, _openai_reply("## 一、全局总览\n这是 mock 解读正文。")))
        self.addCleanup(srv.close)
        body = dict(CHART_BODY, kind="global", ai={
            "provider": "openai", "baseUrl": srv.base + "/v1",
            "model": "mock-model", "apiKey": "sk-mock-key",
        })
        res = server.api_interpret(body)
        self.assertTrue(res["ok"])
        self.assertEqual(res["kind"], "global")
        self.assertEqual(res["title"], "AI 全局命理解读")
        self.assertIn("mock 解读正文", res["text"])
        self.assertEqual(res["provider"], "openai")
        self.assertEqual(res["model"], "mock-model")
        self.assertEqual(res["finishReason"], "stop")
        self.assertFalse(res["truncated"])
        self.assertEqual(res["disclaimer"], ai.DISCLAIMERS["global"])
        self.assertEqual(res["characterNote"], "")
        sent = json.dumps(srv.requests[0]["body"], ensure_ascii=False)
        self.assertIn("庚午", sent)
        self.assertIn("农历四月廿一", sent)
        self.assertNotIn("sk-mock-key", sent)
        self.assertEqual(srv.requests[0]["headers"]["authorization"], "Bearer sk-mock-key")

    def test_api_interpret_character_anthropic_mock(self):
        srv = MockApi(lambda rec: (200, _anthropic_reply("## 最像的角色\n**主推：海瑞（户部主事）**")))
        self.addCleanup(srv.close)
        body = dict(CHART_BODY, kind="character", ai={
            "provider": "anthropic", "baseUrl": srv.base,
            "apiKey": "sk-ant-mock", "maxTokens": 512,
        })
        res = server.api_interpret(body)
        self.assertEqual(res["kind"], "character")
        self.assertEqual(res["title"], "《大明王朝1566》角色匹配")
        self.assertEqual(res["provider"], "anthropic")
        self.assertEqual(res["characterNote"], daming1566.CHARACTER_NOTE)
        self.assertEqual(res["disclaimer"], ai.DISCLAIMERS["character"])
        req = srv.requests[0]
        self.assertEqual(req["path"], "/v1/messages")
        self.assertEqual(req["body"]["max_tokens"], 512)
        self.assertEqual(req["headers"]["anthropic-beta"], ai.ANTHROPIC_FALLBACK_BETA)
        sent = json.dumps(req["body"], ensure_ascii=False)
        self.assertIn("大明王朝1566 角色名单", sent)
        self.assertIn("海瑞", sent)
        self.assertNotIn("sk-ant-mock", sent)

    def test_api_ai_test_mock(self):
        srv = MockApi(lambda rec: (200, _openai_reply("OK")))
        self.addCleanup(srv.close)
        res = server.api_ai_test({"ai": {
            "provider": "openai", "baseUrl": srv.base + "/v1", "apiKey": "k",
        }})
        self.assertTrue(res["ok"])
        self.assertEqual(res["reply"], "OK")
        self.assertEqual(srv.requests[0]["body"]["max_tokens"], 64)
        sent = json.dumps(srv.requests[0]["body"], ensure_ascii=False)
        # 连通性测试只发一句最小请求，不带出生信息
        self.assertNotIn("排盘事实单", sent)
        self.assertNotIn("1990", sent)

    def test_api_poster_local_three_types(self):
        bz = server.api_poster(dict(CHART_BODY, type="bazi"))
        self.assertTrue(bz["ok"])
        self.assertEqual((bz["type"], bz["mode"]), ("bazi", "local"))
        self.assertTrue(bz["filename"].endswith(".html"))
        for kw in ("八字命盘", "四柱排盘", "算法补层", "大运", "流年", "神煞"):
            self.assertIn(kw, bz["html"])
        zw = server.api_poster(dict(CHART_BODY, type="ziwei"))
        self.assertEqual((zw["type"], zw["mode"]), ("ziwei", "local"))
        for kw in ("紫微斗数命盘", "pan-grid", "zw-center", "生年四化", "当前大限", "结构提示"):
            self.assertIn(kw, zw["html"])
        self.assertEqual(zw["html"].count('<div class="palace'), 12)
        zh = server.api_poster(dict(CHART_BODY, type="zonghe"))
        self.assertEqual(zh["mode"], "local")
        for kw in ("本地事实版", "两盘原局", "六维度盘面事实对照", "待印证"):
            self.assertIn(kw, zh["html"])
        # 默认类型为 zonghe；非法类型 400
        self.assertEqual(server.api_poster(dict(CHART_BODY))["type"], "zonghe")
        with self.assertRaises(server.BadRequest):
            server.api_poster(dict(CHART_BODY, type="nope"))

    def test_api_poster_zonghe_ai_json(self):
        poster = {
            "meta": {"archetype_name": "测试原型"},
            "consistency": "同向印证",
            "dim": {"career": {"bazi": "B", "ziwei": "Z", "verdict": "🟢 同向",
                               "verdict_class": "verdict-yes", "fused": "F"}},
            "final": {"life_axis": "测试主轴", "advice": ["建议一"]},
            "confidence": {"bazi_level": "中", "bazi_score": 0.6},
        }
        res = server.api_poster(dict(CHART_BODY, type="zonghe", poster=poster))
        self.assertEqual(res["mode"], "ai")
        for kw in ("测试原型", "同向印证", "测试主轴", "建议一", "verdict-yes", "综合印证"):
            self.assertIn(kw, res["html"])
        # 样式表注释里也有“本地事实版”字样，这里只看正文
        body_html = res["html"].split("</style>", 1)[-1]
        self.assertNotIn("本地事实版", body_html)
        with self.assertRaises(server.BadRequest):
            server.api_poster(dict(CHART_BODY, type="zonghe", poster="not-a-dict"))

    def test_api_tree_text(self):
        res = server.api_tree(dict(CHART_BODY))
        self.assertTrue(res["ok"])
        t = res["text"]
        for kw in ("紫微斗数命盘", "命盘十二宫", "四柱", "算法补层", "大运", "命宫"):
            self.assertIn(kw, t)
        self.assertIn("├", t)

    def test_api_interpret_poster_mock(self):
        fake = {"meta": {"archetype_name": "外柔内刚"}, "consistency": "同向印证",
                "final": {"life_axis": "以专业立身"}}
        srv = MockApi(lambda rec: (200, _openai_reply("```json\n" + json.dumps(fake, ensure_ascii=False) + "\n```")))
        self.addCleanup(srv.close)
        body = dict(CHART_BODY, kind="poster", ai={
            "provider": "openai", "baseUrl": srv.base + "/v1",
            "model": "mock-model", "apiKey": "sk-mock-key",
        })
        res = server.api_interpret(body)
        self.assertEqual(res["kind"], "poster")
        self.assertEqual(res["title"], "综合印证海报（JSON）")
        poster = res["poster"]
        self.assertIsNotNone(poster["json"])
        self.assertEqual(poster["parseError"], "")
        self.assertIn("外柔内刚", poster["html"])
        self.assertIn("综合印证", poster["html"])
        self.assertTrue(poster["filename"].endswith(".html"))
        # 非 JSON 回复：保留原文，解析错误可见，不抛异常
        srv2 = MockApi(lambda rec: (200, _openai_reply("抱歉，我无法输出 JSON。")))
        self.addCleanup(srv2.close)
        body2 = dict(body, ai={"provider": "openai", "baseUrl": srv2.base + "/v1", "model": "m", "apiKey": "k"})
        res2 = server.api_interpret(body2)
        self.assertIsNone(res2["poster"]["json"])
        self.assertIsNone(res2["poster"]["html"])
        self.assertTrue(res2["poster"]["parseError"])


# ---------------------------------------------------------------------------
# 命令行 ai_cli.py（任意 harness 直接调用；自动复用 harness 环境变量里的 Key）
# ---------------------------------------------------------------------------

class AiCliTests(_EnvIsolated):
    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ai_cli.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_status_reports_harness_source_without_leak(self):
        os.environ.update({
            "ANTHROPIC_AUTH_TOKEN": "sk-cli-harness-secret",
            "ANTHROPIC_BASE_URL": "http://127.0.0.1:49832",
            "ANTHROPIC_MODEL": "cli-harness-model",
        })
        code, out, _ = self._run(["--status", "--json"])
        self.assertEqual(code, 0)
        self.assertNotIn("sk-cli-harness-secret", out)
        st = json.loads(out)
        self.assertEqual((st["provider"], st["baseUrl"], st["model"]),
                         ("anthropic", "http://127.0.0.1:49832", "cli-harness-model"))
        self.assertEqual(st["keySource"], "ANTHROPIC_AUTH_TOKEN")
        code2, out2, _ = self._run(["--status"])
        self.assertEqual(code2, 0)
        self.assertIn("ANTHROPIC_AUTH_TOKEN", out2)
        self.assertNotIn("sk-cli-harness-secret", out2)

    def test_prompt_only_needs_no_key(self):
        code, out, _ = self._run([
            "--prompt-only", "--kind", "ziwei",
            "--solar", "1990-05-15", "--hour", "12:00", "--sex", "男", "--now", "2026-12-21",
        ])
        self.assertEqual(code, 0)
        self.assertIn("排盘事实单", out)
        self.assertIn("三合派", out)
        self.assertIn("命格主轴速览", out)

    def test_missing_args_exit_code(self):
        code, _, err = self._run(["--kind", "bazi"])
        self.assertEqual(code, 2)
        self.assertIn("出生日期", err)
        code2, _, err2 = self._run(["--kind", "bazi", "--solar", "1990-05-15", "--hour", "12:00"])
        self.assertEqual(code2, 2)
        self.assertIn("性别", err2)

    def test_interpret_reuses_harness_key_against_matching_loopback(self):
        srv = MockApi(lambda rec: (200, _anthropic_reply("## 最像的角色\n**主推：海瑞**")))
        self.addCleanup(srv.close)
        os.environ["ANTHROPIC_AUTH_TOKEN"] = "sk-cli-harness-secret"
        code, out, err = self._run([
            "--kind", "character", "--solar", "1990-05-15", "--hour", "12:00", "--sex", "男",
            "--now", "2026-12-21", "--ai-provider", "anthropic", "--ai-base-url", srv.base,
        ])
        self.assertEqual(code, 0, err)
        self.assertIn("海瑞", out)
        self.assertIn("大明王朝1566", out)
        req = srv.requests[0]
        self.assertEqual(req["path"], "/v1/messages")
        self.assertEqual(req["headers"]["x-api-key"], "sk-cli-harness-secret")
        self.assertNotIn("sk-cli-harness-secret", out)
        self.assertNotIn("sk-cli-harness-secret", err)


class PosterModuleTests(unittest.TestCase):
    def test_parse_ai_json_variants(self):
        obj, err = posters.parse_ai_json('{"meta": {"archetype_name": "甲"}, "consistency": "同向印证"}')
        self.assertEqual(err, "")
        self.assertEqual(obj["meta"]["archetype_name"], "甲")
        self.assertEqual(obj["consistency"], "同向印证")
        # 带 ```json 围栏与前后杂文
        wrapped = "以下是结果：\n```json\n{\"meta\": {\"archetype_name\": \"乙\"}}\n```\n完成"
        obj2, err2 = posters.parse_ai_json(wrapped)
        self.assertEqual(err2, "")
        self.assertEqual(obj2["meta"]["archetype_name"], "乙")
        # 非 JSON
        obj3, err3 = posters.parse_ai_json("完全不是 JSON")
        self.assertIsNone(obj3)
        self.assertTrue(err3)
        obj4, err4 = posters.parse_ai_json("")
        self.assertIsNone(obj4)
        self.assertTrue(err4)

    def test_normalize_poster_fills_defaults(self):
        n = posters.normalize_poster({"meta": {"archetype_name": "测试"}})
        self.assertEqual(n["meta"]["archetype_name"], "测试")
        self.assertEqual(len(n["strengths"]), 3)
        self.assertEqual(len(n["weaknesses"]), 3)
        self.assertEqual(len(n["conflicts"]), 3)
        self.assertEqual(len(n["final"]["nodes"]), 5)
        self.assertEqual(len(n["final"]["risks"]), 3)
        self.assertEqual(len(n["final"]["leverage"]), 2)
        self.assertEqual(len(n["final"]["advice"]), 4)
        self.assertEqual(sorted(n["dim"].keys()),
                         sorted(["career", "wealth", "marriage", "children", "family", "health"]))
        # verdict / impact 文本反推 class
        n2 = posters.normalize_poster({
            "dim": {"career": {"verdict": "🔴 矛盾", "verdict_class": "bogus"}},
            "conflicts": [{"point": "P", "impact": "高", "impact_class": "bogus"}],
            "confidence": {"bazi_score": 85, "ziwei_score": -1},
        })
        self.assertEqual(n2["dim"]["career"]["verdict_class"], "verdict-no")
        self.assertEqual(n2["conflicts"][0]["impact_class"], "high")
        self.assertEqual(n2["confidence"]["bazi_score"], 0.85)
        self.assertEqual(n2["confidence"]["ziwei_score"], 0.0)
        # section_01 字数缺失时自动统计
        n3 = posters.normalize_poster({"section_01": {"text": "甲乙丙丁"}})
        self.assertEqual(n3["section_01"]["word_count"], 4)

    def test_normalize_poster_bad_word_count_falls_back(self):
        # AI 返回「约220字」或列表时不能 500，应回退为统计字数
        for bad in ("约220字", ["220"], {"n": 220}, True):
            n = posters.normalize_poster({"section_01": {"text": "甲乙丙丁", "word_count": bad}})
            self.assertEqual(n["section_01"]["word_count"], 4)

    def test_ziwei_poster_lunar_date_keeps_day(self):
        chart = {
            "bazi": {"input": {"solar": "1991-11-14 09:30", "sex": "男", "shichen": "巳 / 09:30"}},
            "ziwei": {
                "lunar": {"lunar_year": 1991, "lunar_month": 10, "lunar_day": 9, "is_leap": False},
                "year_boundary": {"year_ganzhi": "辛未"},
                "wuxing_ju": {"name": "金四局"}, "ming_zhu": "破军", "shen_zhu": "天相",
            },
        }
        html = posters.render_poster(chart, "ziwei")["html"]
        self.assertIn("1991年十月初九", html)
        self.assertIn("农历 1991年十月初九", html)
        self.assertIn("阴男", html)
        # 缺 year_boundary 时不臆断阴阳
        chart2 = {"bazi": {"input": {"sex": "男"}}, "ziwei": {"lunar": {"lunar_year": 1991, "lunar_month": 10, "lunar_day": 9}}}
        html2 = posters.render_poster(chart2, "ziwei")["html"]
        self.assertNotIn("阳男", html2)
        self.assertNotIn("阴男", html2)
        # 完全空盘也不崩
        res = posters.render_poster({}, "ziwei")
        self.assertTrue(res["ok"])
        self.assertIn("紫微斗数命盘", res["html"])


# ---------------------------------------------------------------------------
# 页面补算：星宿取出生农历
# ---------------------------------------------------------------------------

class SupplementXingxiuTests(unittest.TestCase):
    @staticmethod
    def _chart(bazi_lunar, ziwei_lunar):
        return {
            "meta": {"birth_input": {"effective_datetime": "1990-11-15 23:30", "solar_input": "1990-11-15"}},
            "bazi": {"input": {"lunar": bazi_lunar, "solar": "1990-11-15", "sex": "男"}, "pillars": {}},
            "ziwei": {"lunar": ziwei_lunar},
        }

    def test_birth_lunar_takes_priority_over_ziwei_anxing_day(self):
        # 1990-11-15 23:30：八字输入农历 九月廿九；紫微晚子时换日安星为 九月三十
        chart = self._chart("1990年九月廿九", {"lunar_month": 9, "lunar_day": 30, "is_leap": False})
        item = supplement.compute_supplement(chart)["items"]["xingxiu"]
        self.assertEqual(item["value"], "房宿")
        self.assertIn("农历九月廿九", item["sub"])
        self.assertIn("1990年九月廿九", item["basis"])
        self.assertIn("九月三十", item["note"])
        self.assertIn("晚子时", item["note"])
        self.assertIn("相差约 1 日", item["note"])

    def test_fallback_to_ziwei_lunar_when_bazi_missing(self):
        chart = self._chart("", {"lunar_month": 9, "lunar_day": 30, "is_leap": False})
        item = supplement.compute_supplement(chart)["items"]["xingxiu"]
        self.assertEqual(item["value"], "心宿")
        self.assertIn("紫微盘安星农历", item["basis"])
        self.assertNotIn("晚子时", item["note"])

    def test_leap_month_parsing(self):
        # 2020-05-23 闰四月初一：八字输入农历带「闰」
        chart = self._chart("2020年闰四月初一", {"lunar_month": 4, "lunar_day": 1, "is_leap": True})
        item = supplement.compute_supplement(chart)["items"]["xingxiu"]
        self.assertEqual(item["value"], "毕宿")
        self.assertIn("农历闰四月初一", item["sub"])
        self.assertIn("闰四月", item["note"])
        self.assertIn("按本月计", item["note"])

    def test_unparseable_lunar(self):
        chart = self._chart("乱七八糟", {"lunar_month": "x"})
        item = supplement.compute_supplement(chart)["items"]["xingxiu"]
        self.assertEqual(item["value"], "—")


if __name__ == "__main__":
    unittest.main()
