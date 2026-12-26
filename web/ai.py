#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三命合参 · 网页端 AI 解读（纯 Python 标准库，无第三方依赖）。

提供三类能力：
1. 拼装「全局命理解读」与「《大明王朝1566》角色匹配」两类提示词（含反幻觉、反迎合规则）；
2. 生成可复制的「提示词包」——未配置 API Key 时，可粘贴给 Cherry Studio、Claude、ChatGPT 等 AI 本体；
3. 直接调用 OpenAI 兼容接口（/chat/completions）或 Anthropic 接口（/v1/messages）。

配置优先级：请求体 ai 字段 > 环境变量 > 内置默认值。
环境变量：SANMING_AI_PROVIDER / SANMING_AI_BASE_URL / SANMING_AI_API_KEY /
SANMING_AI_MODEL / SANMING_AI_MAX_TOKENS（openai 兼容默认 4096，anthropic 默认 16000）/
SANMING_AI_TIMEOUT（秒，openai 兼容默认 180，anthropic 默认 300）。
接口类型：openai = OpenAI 兼容 /chat/completions（DeepSeek、Kimi、通义、Ollama 等），
anthropic = Anthropic /v1/messages（默认模型 claude-opus-5-5，anthropic-version 2026-10-21）。

安全约束：本模块不读写磁盘、不打印日志，任何返回值与错误信息中都不回显 API Key。
"""
from __future__ import annotations

import json
import os
import re
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request

import daming1566

USER_AGENT = "sanming-hecan-web/1.5"

DEFAULT_PROVIDERS = ("openai", "anthropic")
DEFAULT_BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com",
}
DEFAULT_MODELS = {
    "openai": "gpt-4o-mini",
    "anthropic": "claude-opus-5-5",
}
# 非流式请求默认输出上限：Anthropic 的 claude-opus-5-5 默认启用自适应思考，
# 思考 token 也计入 max_tokens，因此留足空间；OpenAI 兼容服务统一用 4096。
DEFAULT_MAX_TOKENS_BY_PROVIDER = {"openai": 4096, "anthropic": 16000}
DEFAULT_TIMEOUTS_BY_PROVIDER = {"openai": 180, "anthropic": 300}
# Anthropic Messages API（原始 HTTP）：https://api.anthropic.com/v1/messages
ANTHROPIC_VERSION = "2026-10-21"
ANTHROPIC_FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_RESPONSE_BYTES = 6 * 1024 * 1024

KINDS = ("global", "character")
KIND_TITLES = {
    "global": "AI 全局命理解读",
    "character": "《大明王朝1566》角色匹配",
}
KIND_LABELS = {
    "global": "全局命理解读",
    "character": "角色匹配",
}
DISCLAIMERS = {
    "global": (
        "本解读由 AI 依据本页排盘事实生成，仅供传统文化研究与自我反思，"
        "不构成医疗、法律、投资、婚恋等决策依据；命理不是科学预测，请理性看待、自行判断。"
    ),
    "character": (
        "本环节是《大明王朝1566》角色性格意象的趣味投射，纯属娱乐，"
        "不是对命主或剧中、历史人物的评价，也不构成任何决策依据。"
    ),
}

# 页面「服务预设」：只含公开的接口地址与示例模型名，不含任何密钥
PRESETS = [
    {
        "id": "deepseek", "label": "DeepSeek", "provider": "openai",
        "baseUrl": "https://api.deepseek.com/v1", "model": "deepseek-chat",
    },
    {
        "id": "openai", "label": "OpenAI", "provider": "openai",
        "baseUrl": "https://api.openai.com/v1", "model": "gpt-4o-mini",
    },
    {
        "id": "kimi", "label": "Moonshot Kimi", "provider": "openai",
        "baseUrl": "https://api.moonshot.cn/v1", "model": "moonshot-v1-8k",
    },
    {
        "id": "zhipu", "label": "智谱 GLM", "provider": "openai",
        "baseUrl": "https://open.bigmodel.cn/api/paas/v4", "model": "glm-4-flash",
    },
    {
        "id": "dashscope", "label": "通义千问（阿里云百炼）", "provider": "openai",
        "baseUrl": "https://dashscope.aliyuncs.com/compatible-mode/v1", "model": "qwen-plus",
    },
    {
        "id": "openrouter", "label": "OpenRouter", "provider": "openai",
        "baseUrl": "https://openrouter.ai/api/v1", "model": "openai/gpt-4o-mini",
    },
    {
        "id": "ollama", "label": "Ollama（本机模型）", "provider": "openai",
        "baseUrl": "http://127.0.0.1:11434/v1", "model": "qwen2.5:7b",
    },
    {
        "id": "anthropic", "label": "Anthropic Claude", "provider": "anthropic",
        "baseUrl": "https://api.anthropic.com", "model": "claude-opus-5-5",
    },
    {
        "id": "custom", "label": "自定义", "provider": "openai",
        "baseUrl": "", "model": "",
    },
]


# ---------------------------------------------------------------------------
# 错误类型
# ---------------------------------------------------------------------------

class AiConfigError(Exception):
    """AI 配置不完整或不合法 → HTTP 400。"""


class AiProviderError(Exception):
    """AI 接口调用失败 → HTTP 502。"""


# ---------------------------------------------------------------------------
# 配置解析
# ---------------------------------------------------------------------------

def _is_loopback(host: str) -> bool:
    h = (host or "").strip().lower()
    if h in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        return True
    if h.startswith("127."):
        return True
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    return h in ("localhost", "::1")


def _host_of(url: str) -> str:
    try:
        return urllib.parse.urlparse(url).hostname or ""
    except ValueError:
        return ""


def _as_int(value, label: str, default: int, lo: int, hi: int) -> int:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise AiConfigError(f"{label} 应为整数")
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError):
        raise AiConfigError(f"{label} 应为整数") from None
    if n < lo or n > hi:
        raise AiConfigError(f"{label} 应在 {lo}–{hi} 之间")
    return n


def _clean_text(value, label: str, max_len: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise AiConfigError(f"{label} 格式不正确")
    s = value.strip()
    if len(s) > max_len:
        raise AiConfigError(f"{label} 过长（最多 {max_len} 字符）")
    if "\x00" in s or "\r" in s or "\n" in s:
        raise AiConfigError(f"{label} 不能包含换行或控制字符")
    return s


def _check_base_url(url: str) -> str:
    if not url:
        raise AiConfigError("Base URL 不能为空")
    if len(url) > 500:
        raise AiConfigError("Base URL 过长（最多 500 字符）")
    if any(ch.isspace() for ch in url):
        raise AiConfigError("Base URL 不能包含空白字符")
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        raise AiConfigError("Base URL 格式不正确") from None
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise AiConfigError("Base URL 需以 http:// 或 https:// 开头，并包含主机名")
    if parsed.username or parsed.password:
        raise AiConfigError("Base URL 不应包含用户名或密码，请把密钥填在 API Key 栏")
    return url.rstrip("/")


def _default_model_for(base_url: str, provider: str) -> str:
    """未填模型名时：按 Base URL 主机名匹配预设服务的常用模型，否则用通用默认值。"""
    host = _host_of(base_url)
    if host:
        for p in PRESETS:
            if p["provider"] == provider and p["baseUrl"] and _host_of(p["baseUrl"]) == host:
                return p["model"]
    return DEFAULT_MODELS[provider]


def normalize_ai_config(ai=None) -> dict:
    """合并请求体 ai 字段与环境变量，返回规范化配置（不写入任何地方）。"""
    if ai is None:
        ai = {}
    if not isinstance(ai, dict):
        raise AiConfigError("ai 配置应为 JSON 对象")

    provider = _clean_text(
        ai.get("provider") or os.environ.get("SANMING_AI_PROVIDER") or "openai",
        "接口类型", 40,
    ).lower()
    if provider in ("openai-compatible", "openai_compatible", "compatible"):
        provider = "openai"
    if provider not in DEFAULT_PROVIDERS:
        raise AiConfigError("不支持的 AI 接口类型（provider 仅支持 openai / anthropic）")

    base_url = _clean_text(ai.get("baseUrl"), "Base URL", 500) \
        or _clean_text(os.environ.get("SANMING_AI_BASE_URL"), "Base URL", 500) \
        or DEFAULT_BASE_URLS[provider]
    base_url = _check_base_url(base_url)

    model = _clean_text(ai.get("model"), "模型名", 120) \
        or _clean_text(os.environ.get("SANMING_AI_MODEL"), "模型名", 120) \
        or _default_model_for(base_url, provider)

    api_key = _clean_text(ai.get("apiKey"), "API Key", 500) \
        or _clean_text(os.environ.get("SANMING_AI_API_KEY"), "API Key", 500)
    if api_key and re.search(r"\s", api_key):
        raise AiConfigError("API Key 不应包含空白字符")

    max_tokens = _as_int(
        ai.get("maxTokens") if ai.get("maxTokens") not in (None, "") else os.environ.get("SANMING_AI_MAX_TOKENS"),
        "maxTokens", DEFAULT_MAX_TOKENS_BY_PROVIDER[provider], 64, 16384,
    )
    timeout = _as_int(
        ai.get("timeout") if ai.get("timeout") not in (None, "") else os.environ.get("SANMING_AI_TIMEOUT"),
        "timeout", DEFAULT_TIMEOUTS_BY_PROVIDER[provider], 10, 600,
    )

    host = _host_of(base_url)
    if provider == "anthropic" and not api_key:
        raise AiConfigError("Anthropic 接口需要 API Key：请在页面「接口设置」填写，或设置环境变量 SANMING_AI_API_KEY")
    if not api_key and not _is_loopback(host):
        raise AiConfigError(
            "尚未配置 API Key：请在页面「接口设置」填写，或设置环境变量 SANMING_AI_API_KEY；"
            "本机 Ollama 等无需 Key 的接口可留空，也可以改用「提示词包」复制给 AI 本体"
        )

    return {
        "provider": provider,
        "base_url": base_url,
        "model": model,
        "api_key": api_key,
        "max_tokens": max_tokens,
        "timeout": timeout,
    }


def env_status() -> dict:
    """供 GET /api/ai/status 使用：只暴露环境变量中的非敏感项。"""
    provider = (os.environ.get("SANMING_AI_PROVIDER") or "openai").strip().lower()
    if provider not in DEFAULT_PROVIDERS:
        provider = "openai"
    base_url = (os.environ.get("SANMING_AI_BASE_URL") or "").strip() or DEFAULT_BASE_URLS[provider]
    model = (os.environ.get("SANMING_AI_MODEL") or "").strip() or _default_model_for(base_url, provider)
    has_key = bool((os.environ.get("SANMING_AI_API_KEY") or "").strip())
    try:
        max_tokens = _as_int(
            os.environ.get("SANMING_AI_MAX_TOKENS"), "maxTokens",
            DEFAULT_MAX_TOKENS_BY_PROVIDER[provider], 64, 16384,
        )
    except AiConfigError:
        max_tokens = DEFAULT_MAX_TOKENS_BY_PROVIDER[provider]
    try:
        timeout = _as_int(
            os.environ.get("SANMING_AI_TIMEOUT"), "timeout",
            DEFAULT_TIMEOUTS_BY_PROVIDER[provider], 10, 600,
        )
    except AiConfigError:
        timeout = DEFAULT_TIMEOUTS_BY_PROVIDER[provider]
    return {
        "service": "sanming-ai",
        "provider": provider,
        "baseUrl": base_url,
        "model": model,
        "hasKey": has_key,
        "configured": has_key or _is_loopback(_host_of(base_url)),
        "maxTokens": max_tokens,
        "timeout": timeout,
        "providers": list(DEFAULT_PROVIDERS),
        "presets": [dict(p) for p in PRESETS],
        "kinds": [
            {"id": k, "title": KIND_TITLES[k], "label": KIND_LABELS[k]} for k in KINDS
        ],
        "hint": (
            "配置来自环境变量 SANMING_AI_API_KEY / SANMING_AI_BASE_URL / SANMING_AI_MODEL / "
            "SANMING_AI_PROVIDER；也可在页面中填写，API Key 只在点击生成时发往你填写的接口。"
        ),
    }


# ---------------------------------------------------------------------------
# HTTP 调用（OpenAI 兼容 / Anthropic）
# ---------------------------------------------------------------------------

def _openai_endpoint(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def _anthropic_endpoint(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/messages"):
        return base
    if base.endswith("/v1"):
        return base + "/messages"
    return base + "/v1/messages"


def _http_error_detail(exc: urllib.error.HTTPError) -> str:
    """读取接口错误响应里的说明文字（未脱敏；仅用于拼错误消息与判断是否重试）。"""
    try:
        raw = exc.read(8192)
    except Exception:  # noqa: BLE001
        raw = b""
    detail = ""
    try:
        js = json.loads(raw.decode("utf-8", "replace"))
        if isinstance(js, dict):
            err = js.get("error")
            if isinstance(err, dict):
                detail = str(err.get("message") or err.get("msg") or "")
            elif isinstance(err, str):
                detail = err
            if not detail:
                detail = str(js.get("message") or js.get("detail") or js.get("msg") or "")
    except Exception:  # noqa: BLE001
        detail = raw.decode("utf-8", "replace") if raw else ""
    return " ".join(str(detail).split())[:180]


def _http_error_message(exc: urllib.error.HTTPError, api_key: str, timeout: int,
                        detail: str | None = None) -> str:
    if detail is None:
        detail = _http_error_detail(exc)
    if api_key:
        detail = detail.replace(api_key, "***")
    status = exc.code
    if status == 401:
        base = "接口认证失败（401）：请检查 API Key 是否正确、是否过期或额度是否充足"
    elif status == 403:
        base = "接口拒绝访问（403）：请检查 API Key 权限、模型是否已开通或网络区域限制"
    elif status == 404:
        base = "接口地址或模型不存在（404）：请检查 Base URL 与模型名是否正确"
    elif status == 429:
        base = "接口限流或额度不足（429）：请稍后再试，或检查账户余额"
    elif 400 <= status < 500:
        base = f"接口拒绝了请求（HTTP {status}）"
    elif status == 529:
        base = "AI 服务繁忙（529）：请稍后重试"
    else:
        base = f"AI 接口暂时不可用（HTTP {status}）"
    if detail:
        base += f"：{detail}"
    return base


def _url_error_message(exc: urllib.error.URLError, base_url: str, timeout: int) -> str:
    reason = getattr(exc, "reason", None)
    text = str(reason or "").lower()
    host = _host_of(base_url) or base_url
    if isinstance(reason, (TimeoutError, socket.timeout)) or "timed out" in text:
        return (
            f"调用 AI 接口超时（{timeout} 秒）：模型生成较慢或网络不通。"
            "可稍后重试，或设置环境变量 SANMING_AI_TIMEOUT 调大超时。"
        )
    if isinstance(reason, socket.gaierror) or "name or service not known" in text or "getaddrinfo" in text:
        return f"无法解析 AI 接口域名：{host}。请检查 Base URL 是否正确、网络是否可用。"
    if isinstance(reason, ConnectionRefusedError) or "refused" in text:
        return f"无法连接 AI 接口：{base_url}（本地 Ollama / LM Studio 等服务请确认已启动）。"
    if isinstance(reason, ssl.SSLError) or "certificate" in text or "ssl" in text:
        return "AI 接口 TLS 证书校验失败：请检查 Base URL 是否正确，或该接口是否支持 HTTPS。"
    return f"无法连接 AI 接口：{host}（{type(reason).__name__ if reason else '网络错误'}）。请检查 Base URL 与网络。"


def _request_json(url: str, payload: dict, headers: dict, timeout: int,
                  api_key: str = "", base_url: str = "") -> dict:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
        **headers,
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            raw = resp.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        detail = _http_error_detail(exc)
        err = AiProviderError(_http_error_message(exc, api_key, timeout, detail=detail))
        # 结构化信息只供调用方决定是否换字段重试；对外消息 str(err) 已做密钥脱敏。
        # 注意不能拿 str(err) 做重试判断：短 API Key 脱敏时可能误伤 "max_tokens" 等字样。
        err.status = exc.code
        err.detail = detail
        raise err from None
    except urllib.error.URLError as exc:
        raise AiProviderError(_url_error_message(exc, base_url or url, timeout)) from None
    except (TimeoutError, socket.timeout):
        raise AiProviderError(
            f"调用 AI 接口超时（{timeout} 秒）：模型生成较慢或网络不通。可稍后重试。"
        ) from None
    except OSError as exc:
        raise AiProviderError(f"无法连接 AI 接口：{base_url or url}（{exc}）") from None
    if len(raw) > MAX_RESPONSE_BYTES:
        raise AiProviderError("AI 接口响应过大（超过 6 MB），已中止读取")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise AiProviderError(
            "AI 接口返回了非 JSON 响应：请检查 Base URL 是否填写正确，或该服务是否为 OpenAI 兼容接口"
        ) from None


def _as_tokens(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _flatten_content(content) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = []
    for item in content:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, dict):
            if item.get("type") in ("text", "output_text", "input_text", None):
                txt = item.get("text")
                if isinstance(txt, str):
                    parts.append(txt)
    return "\n".join(p for p in parts if p)


def _extract_openai(data: dict) -> dict:
    if not isinstance(data, dict):
        raise AiProviderError("AI 接口返回格式异常（顶层不是 JSON 对象）")
    choices = data.get("choices")
    text = ""
    finish = ""
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        c0 = choices[0]
        msg = c0.get("message") if isinstance(c0.get("message"), dict) else {}
        text = _flatten_content(msg.get("content"))
        if not text.strip():
            text = _flatten_content(c0.get("text"))
        finish = str(c0.get("finish_reason") or "")
    text = text.strip()
    if not text:
        err = data.get("error")
        if err:
            raise AiProviderError(f"AI 接口返回错误：{str(err)[:180]}")
        raise AiProviderError(
            "AI 接口返回成功但没有正文内容：可能是模型名不匹配、模型只返回了推理过程，或输出被截断"
        )
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    return {
        "text": text,
        "model": str(data.get("model") or ""),
        "finish_reason": finish,
        "truncated": finish == "length",
        "usage": {
            "input_tokens": _as_tokens(usage.get("prompt_tokens", usage.get("input_tokens"))),
            "output_tokens": _as_tokens(usage.get("completion_tokens", usage.get("output_tokens"))),
        },
    }


def _extract_anthropic(data: dict) -> dict:
    if not isinstance(data, dict):
        raise AiProviderError("AI 接口返回格式异常（顶层不是 JSON 对象）")
    finish = str(data.get("stop_reason") or "")
    if finish == "refusal":
        raise AiProviderError(
            "模型基于安全策略拒绝了本次请求（refusal）：请减少敏感表述后重试，或在设置中换一个模型"
        )
    parts = []
    content = data.get("content")
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str):
                parts.append(block["text"])
    text = "\n".join(parts).strip()
    if not text:
        err = data.get("error")
        if err:
            raise AiProviderError(f"AI 接口返回错误：{str(err)[:180]}")
        raise AiProviderError("AI 接口返回成功但没有文本内容：请检查模型名与输出上限（max_tokens）")
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    return {
        "text": text,
        "model": str(data.get("model") or ""),
        "finish_reason": finish,
        "truncated": finish == "max_tokens",
        "usage": {
            "input_tokens": _as_tokens(usage.get("input_tokens")),
            "output_tokens": _as_tokens(usage.get("output_tokens")),
        },
    }


def _call_openai(system: str, user: str, cfg: dict, max_tokens: int) -> dict:
    url = _openai_endpoint(cfg["base_url"])
    headers = {}
    if cfg["api_key"]:
        headers["Authorization"] = "Bearer " + cfg["api_key"]
    payload = {
        "model": cfg["model"],
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": max_tokens,
        "stream": False,
    }
    try:
        data = _request_json(url, payload, headers, cfg["timeout"],
                             api_key=cfg["api_key"], base_url=cfg["base_url"])
    except AiProviderError as exc:
        # 部分推理模型（如 OpenAI o 系列）不接受 max_tokens，改用 max_completion_tokens 重试一次
        detail = getattr(exc, "detail", None)
        probe = detail if detail is not None else str(exc)
        if "max_tokens" in probe and "max_completion_tokens" in probe:
            payload.pop("max_tokens", None)
            payload["max_completion_tokens"] = max_tokens
            data = _request_json(url, payload, headers, cfg["timeout"],
                                 api_key=cfg["api_key"], base_url=cfg["base_url"])
        else:
            raise
    return _extract_openai(data)


def _call_anthropic(system: str, user: str, cfg: dict, max_tokens: int) -> dict:
    url = _anthropic_endpoint(cfg["base_url"])
    headers = {
        "x-api-key": cfg["api_key"],
        "anthropic-version": ANTHROPIC_VERSION,
        # 服务端安全兜底：策略拒答时由接口自动改用默认回退模型（不需要客户端维护模型列表）
        "anthropic-beta": ANTHROPIC_FALLBACK_BETA,
    }
    payload = {
        "model": cfg["model"],
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
        "fallbacks": "default",
    }
    try:
        data = _request_json(url, payload, headers, cfg["timeout"],
                             api_key=cfg["api_key"], base_url=cfg["base_url"])
    except AiProviderError as exc:
        # 兼容不支持服务端 fallback 的 Anthropic 兼容代理：去掉 fallback 字段后重试一次
        detail = getattr(exc, "detail", None)
        msg = (detail if detail is not None else str(exc)).lower()
        if "fallback" in msg or "anthropic-beta" in msg:
            payload.pop("fallbacks", None)
            headers.pop("anthropic-beta", None)
            data = _request_json(url, payload, headers, cfg["timeout"],
                                 api_key=cfg["api_key"], base_url=cfg["base_url"])
        else:
            raise
    return _extract_anthropic(data)


def call_llm(system: str, user: str, cfg: dict, max_tokens: int | None = None) -> dict:
    """调用已配置的 AI 接口，返回 {text, model, finish_reason, truncated, usage}。"""
    mt = int(max_tokens or cfg["max_tokens"])
    if cfg["provider"] == "anthropic":
        return _call_anthropic(system, user, cfg, mt)
    return _call_openai(system, user, cfg, mt)


# ---------------------------------------------------------------------------
# 提示词拼装
# ---------------------------------------------------------------------------

SYSTEM_GLOBAL = """你是「三命合参」的命理全局解读助手：熟悉子平八字、紫微斗数（三合派为主、飞星派参看）、八宅命卦、二十七宿与传统星宿，以及西方太阳星座的通行说法；同时以现代、克制、非宿命的方式表达。

【硬性规则】
1. 命盘事实一律以用户给出的《排盘事实单》《页面补算》为准。不得自行重算、改动或补充四柱、十神、藏干、大运流年、十二宫、星曜、四化、宫位、命卦、星宿等任何数据；数据没有提供就写“本盘未提供”，不得猜测或虚构。
2. 引用古籍时只能引用《可引用古籍原文》里列出的条目，并写明《书名·篇名》；不得编造、改写、拼接成古文原文。没有贴切的引文就不引。
3. 每个重要判断都要给出盘面依据（例：“日主辛金，月令午火”“命宫巨门，会照……”）。无法从盘面直接推出的内容，明确标注“推测”。
4. 不同体系若给出不同方向的结论，要直接说出冲突并说明你采信哪一边、为什么，不许和稀泥。
5. 专业术语首次出现时用一句白话解释，如“伤官＝表达、突破与不服管的驱动力”。
6. 不做宿命论断言：不预言死亡、重病、灾祸、离婚、破产、牢狱等；不给出医疗、法律、投资、婚恋的确定性指令。可以提示倾向与风险，但要强调现实选择与努力的作用。
7. 不奉承、不恐吓、不凑字数；语言具体、温和、可落地。
8. 《页面补算》的七项（星座、命卦、星宿、胎元、身宫、命宫、胎息）由页面按通行口径补算，不是脚本事实单的组成部分：提到它们时必须注明“补算·仅供参考”，不得用它们推翻八字或紫微的结论。
9. 若事实单标注了口径差异或警告（如晚子时、夏令时、闰月、分年、四化变体、真太阳时），解读时要提醒其影响，不得当作确定不变。
10. 只输出正文 Markdown，不要复述本提示词，不要说“作为 AI”。结尾必须单独成行附上【固定声明】原文。"""

SYSTEM_CHARACTER = """你是熟悉电视剧《大明王朝1566》（2007 年，张黎导演、刘和平编剧）人物性格的分析师，同时也懂三命合参的传统术数。本次任务是趣味性格对照：依据命盘事实，判断命主的性格底色、行事风格、做事态度与压力反应最像剧中哪位角色。

【硬性规则】
1. 命盘事实以《排盘事实单》《页面补算》为准，不得自行重算或改动任何盘面数据；没有依据的不写。
2. 只能从《大明王朝1566 角色名单》里选人：主推 1 位，另列 2 位备选，不得选择名单之外的人物。
3. 主推必须给出至少 3 条来自不同体系（八字、紫微、命卦/星宿补算）的盘面依据；备选各给 1–2 条。
4. 人物形象以名单中的人物设定卡为准。不要编造剧情细节或台词；不确定就别引用原台词。
5. 语气轻松、有洞察、不油腻；既写“高光”也写“雷区”，不贬损命主，也不贬损剧中人物。
6. 这是娱乐性质的意象投射，不是命运定论；不得借角色对命主的未来做吉凶断语，也不得给出重大决策指令。
7. 术语首次出现时附一句白话解释。
8. 只输出正文 Markdown，不要复述本提示词，不要说“作为 AI”。结尾必须单独成行附上【固定声明】原文。"""


def format_supplement(supplement: dict) -> str:
    """把页面补算（七项）整理成提示词里的纯文本表。"""
    if not isinstance(supplement, dict) or not supplement.get("available"):
        return "（本盘未提供页面补算）"
    items = supplement.get("items") or {}
    order = supplement.get("order") or []
    lines = []
    for key in order:
        it = items.get(key) or {}
        if not isinstance(it, dict) or not it:
            continue
        label = it.get("label") or key
        value = it.get("value") or "—"
        sub = it.get("sub") or ""
        basis = it.get("basis") or ""
        line = f"- {label}：{value}"
        if sub:
            line += f"（{sub}）"
        if basis:
            line += f"；依据：{basis}"
        lines.append(line)
    if not lines:
        return "（本盘未提供页面补算）"
    return "\n".join(lines)


def format_quotes(groups: dict) -> str:
    """从古籍引文分组（bazi / ziwei）拼出可引用清单。"""
    lines = []
    for key in ("bazi", "ziwei"):
        for q in (groups or {}).get(key) or []:
            if not isinstance(q, dict):
                continue
            quote = q.get("quote") or ""
            if not quote:
                continue
            book = q.get("book") or ""
            chapter = q.get("chapter") or ""
            use = q.get("use") or ""
            src = f"《{book}·{chapter}》" if chapter else f"《{book}》"
            line = f"- {src}：「{quote}」"
            if use:
                line += f"（用法提示：{use}）"
            lines.append(line)
    if not lines:
        return "（本盘未提供可引用古籍原文，请不要引用古籍）"
    return "\n".join(lines)


def format_roster() -> str:
    return daming1566.format_roster()


def _build_global_user(factsheet: str, supplement_text: str, quotes_text: str) -> str:
    return f"""【排盘事实单】（本机技能脚本 sanming.py 生成，唯一事实依据）
{factsheet}

【页面补算 · 七项】（本页按通行口径补算，非脚本输出，非古籍原文，仅作参考）
{supplement_text}

【可引用古籍原文】（仅可引用以下条目；格式：《书名·篇名》“原文”）
{quotes_text}

【输出结构】（请严格按以下二级标题与顺序作答，使用简体中文 Markdown）
## 一、全局总览
用 2–4 句话定调，并给出一枚“命理关键词”（不超过 8 个字）。
## 二、八字全局
- 日主气质与旺衰要点（以事实单口径为准）
- 十神组合反映的性格与行事方式
- 当前大运与分析流年的主题
## 三、紫微斗数
- 命宫、身宫的主星与关键辅煞（提及三方四正时只依据事实单列出的十二宫）
- 生年四化落宫的含义
- 当前大限与流年命宫带来的提示
## 四、命卦与星宿（页面补算 · 仅供参考）
- 命卦的八宅方位与生活化提示（注明属通行口径）
- 本命星宿的意象（注明流派差异、仅作参考）
- 星座一句带过即可，并标明属西占
## 五、三系统合参
用表格呈现：| 维度 | 八字依据 | 紫微依据 | 命卦/星宿（补算） | 综合判断 | 置信度 |
至少 5 行：性格底色、行事风格、做事态度、优势资源、风险盲区。置信度用 高/中/低。
## 六、性格 · 行事风格 · 做事态度
分四小节：性格底色、行事风格、做事态度、压力与低谷时的反应；每节先给一句判断，再给盘面依据（注明体系），最后给一句白话建议。
## 七、当前阶段与行动建议
说明当前大运、大限与流年叠在一起的主旋律；给出 3 条具体、日常、可执行的建议（不要空话）。
## 八、反证与校准
- 如果现实体验与解读不符，最可能的口径原因（如出生时辰、真太阳时、分年/四化流派）是什么？如何核对？
- 给出 2–3 个可以在生活中自行验证的小观察题。

【固定声明】（全文最后单独成行原样输出）
> {DISCLAIMERS["global"]}
"""


def _build_character_user(factsheet: str, supplement_text: str, roster_text: str) -> str:
    return f"""【排盘事实单】（唯一事实依据）
{factsheet}

【页面补算 · 七项】（本页按通行口径补算，非脚本输出，非古籍原文；仅作参考）
{supplement_text}

【大明王朝1566 角色名单】（人物设定卡，仅作趣味对照；不得选名单外人物）
{roster_text}

【输出结构】（请严格按以下二级标题与顺序作答，使用简体中文 Markdown）
## 最像的角色
**主推：角色名（身份）**
> 一句话理由（不超过 40 字）
## 角色画像 × 你的命盘
用表格呈现：| 维度 | 你的命盘依据（注明体系） | 角色在剧中的表现 | 契合度 |
至少 4 行：性格底色、行事风格、做事态度、压力反应。契合度用 ★★★★☆ 形式。
## 备选角色
列出 2 位：**角色名（身份）** —— 像在哪里、哪里不像（各 1–2 句），并各给一条盘面依据。
## 高光与雷区
- 你的“高光”时刻：结合命盘优势，写 2–3 条
- 要留意的“雷区”：结合命盘盲区，写 2–3 条
## 你正演到第几集
用剧中处境做一个轻松比喻，结合当前大运/大限/流年说明你正处在什么阶段（不超过 150 字）。
## 给你的趣味建议
2–3 条轻松、正向、可执行的小建议。

【固定声明】（全文最后单独成行原样输出）
> {DISCLAIMERS["character"]}
"""


def build_messages(kind: str, factsheet: str, supplement: dict, quotes: dict | None = None):
    """返回 (system, user) 两条消息文本。"""
    if kind not in KINDS:
        raise AiConfigError("解读类型仅支持 global 或 character")
    if not isinstance(factsheet, str) or not factsheet.strip():
        raise AiConfigError("事实单内容为空，无法生成提示词")
    supplement_text = format_supplement(supplement)
    if kind == "global":
        quotes_text = format_quotes(quotes or {})
        return SYSTEM_GLOBAL, _build_global_user(factsheet, supplement_text, quotes_text)
    roster_text = format_roster()
    return SYSTEM_CHARACTER, _build_character_user(factsheet, supplement_text, roster_text)


def build_prompt_bundle(kind: str, factsheet: str, supplement: dict, quotes: dict | None = None) -> dict:
    """生成可复制的提示词包（不需要 API Key，可直接粘贴给任意 AI 本体）。"""
    system, user = build_messages(kind, factsheet, supplement, quotes)
    title = KIND_TITLES[kind]
    combined = (
        f"# 三命合参 · {title} · 提示词包\n\n"
        "> 用法：把下面整段内容复制给任意 AI（Cherry Studio、Claude、ChatGPT 等）。"
        "如果该 AI 支持单独填写「系统提示词」，请把【系统指令】部分放进系统提示词，其余放进用户消息。\n\n"
        f"## 系统指令\n\n{system}\n\n## 用户消息\n\n{user}\n"
    )
    return {
        "ok": True,
        "kind": kind,
        "title": title,
        "system": system,
        "user": user,
        "combined": combined,
        "suggestedMaxTokens": 2048 if kind == "character" else 4096,
        "disclaimer": DISCLAIMERS[kind],
        "characterNote": daming1566.CHARACTER_NOTE if kind == "character" else "",
    }
