# -*- coding: utf-8 -*-
"""网页端 AI 解读 / 角色匹配 / 页面补算的回归测试（纯标准库 unittest）。

覆盖：
- ai.normalize_ai_config：请求 > 环境变量 > 默认值；校验与密钥不回显；
- 提示词拼装（global / character）与可复制「提示词包」；
- OpenAI 兼容 / Anthropic 接口的本地模拟 HTTP 调用（不访问外网）；
- server.api_ai_status / api_ai_prompt / api_interpret / api_ai_test 的端到端联动；
- supplement 星宿：出生农历优先、紫微安星日回退与晚子时说明。

Run:  python -m unittest discover -s tests -v   (from skill root)
"""
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
LIB = ROOT / "scripts" / "lib"
SCRIPTS = ROOT / "scripts"
for _p in (str(WEB), str(LIB), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ai  # noqa: E402
import daming1566  # noqa: E402
import supplement  # noqa: E402
import server  # noqa: E402

AI_ENV_KEYS = (
    "SANMING_AI_PROVIDER", "SANMING_AI_BASE_URL", "SANMING_AI_API_KEY",
    "SANMING_AI_MODEL", "SANMING_AI_MAX_TOKENS", "SANMING_AI_TIMEOUT",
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

    def test_env_status_does_not_leak_key(self):
        os.environ["SANMING_AI_PROVIDER"] = "anthropic"
        os.environ["SANMING_AI_API_KEY"] = "sk-ant-very-secret"
        st = ai.env_status()
        self.assertEqual(st["service"], "sanming-ai")
        self.assertEqual(st["provider"], "anthropic")
        self.assertTrue(st["hasKey"])
        self.assertTrue(st["configured"])
        self.assertEqual([k["id"] for k in st["kinds"]], ["global", "character"])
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
        self.assertEqual([k["id"] for k in st["kinds"]], ["global", "character"])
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
