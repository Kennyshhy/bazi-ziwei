#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三命合参 · 网页端 AI 解读（纯 Python 标准库，无第三方依赖）。

提供三类能力：
1. 拼装六类提示词：八字解读(bazi) / 紫微解读(ziwei) / 综合印证(zonghe) / 印证海报 JSON(poster) /
   「全局命理解读」(global) / 「《大明王朝1566》角色匹配」(character)（含反幻觉、反迎合规则）；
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

USER_AGENT = "sanming-hecan-web/1.6"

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
# 请求/环境变量可把上限调高到 64000（长报告在 16000 下可能被截断时用；各家模型真实上限不同，超出会被接口拒绝）。
MAX_TOKENS_CEILING = 64000
DEFAULT_TIMEOUTS_BY_PROVIDER = {"openai": 180, "anthropic": 300}
# Anthropic Messages API（原始 HTTP）：https://api.anthropic.com/v1/messages
ANTHROPIC_VERSION = "2026-10-21"
ANTHROPIC_FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_RESPONSE_BYTES = 6 * 1024 * 1024

KINDS = ("bazi", "ziwei", "zonghe", "poster", "global", "character")
KIND_TITLES = {
    "bazi": "八字命理解读",
    "ziwei": "紫微斗数解读",
    "zonghe": "八字·紫微综合印证",
    "poster": "综合印证海报（JSON）",
    "global": "AI 全局命理解读",
    "character": "《大明王朝1566》角色匹配",
}
KIND_LABELS = {
    "bazi": "八字解读",
    "ziwei": "紫微解读",
    "zonghe": "综合印证",
    "poster": "印证海报",
    "global": "全局命理解读",
    "character": "角色匹配",
}
DISCLAIMERS = {
    "bazi": (
        "本分析基于传统八字命理理论框架，仅供文化研究与娱乐参考，非专业决策依据，"
        "具体发展需结合个人努力与客观环境。本解读由 AI 依据本页排盘事实生成，不构成医疗、法律、投资、婚恋等决策依据。"
    ),
    "ziwei": (
        "本分析基于传统紫微斗数理论框架，仅供文化研究与娱乐参考，不构成任何决策依据。"
        "命运由个人选择与客观环境共同塑造。本解读由 AI 依据本页排盘事实生成。"
    ),
    "zonghe": (
        "本综合分析基于传统八字与紫微斗数理论框架的交叉印证，仅供文化研究与娱乐参考，不构成任何决策依据。"
        "八字与紫微属两套独立符号系统，印证结果反映的是符号层面的一致性，而非客观因果。命运由个人选择与客观环境共同塑造。"
    ),
    "poster": (
        "本海报由 AI 依据本页排盘事实与八字、紫微双盘交叉印证生成，仅供文化研究与娱乐参考，不构成任何决策依据；"
        "置信度仅为符号层面自评，请理性看待、自行判断。"
    ),
    "global": (
        "本解读由 AI 依据本页排盘事实生成，仅供传统文化研究与自我反思，"
        "不构成医疗、法律、投资、婚恋等决策依据；命理不是科学预测，请理性看待、自行判断。"
    ),
    "character": (
        "本环节是《大明王朝1566》角色性格意象的趣味投射，纯属娱乐，"
        "不是对命主或剧中、历史人物的评价，也不构成任何决策依据。"
    ),
}
# 需要附上《可引用古籍原文》清单的解读类型（古籍只作传统口径参照，不得编造）
QUOTE_KINDS = ("bazi", "ziwei", "zonghe", "poster", "global")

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

# 自动复用当前 harness / 运行环境已有的 API Key（只读环境变量，不写盘、不回显）。
# 当页面没填 API Key、也没有 SANMING_AI_API_KEY 时，按下列顺序检测常见 harness
# （Claude Code、Cherry Studio Agent、DeepSeek Harness、Codex 等）注入的环境变量：
# 每项 = (环境变量名, provider, baseUrl, model, 展示名)。
# ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN 另尊重 ANTHROPIC_BASE_URL / ANTHROPIC_MODEL，
# OPENAI_API_KEY 另尊重 OPENAI_BASE_URL / OPENAI_MODEL。
HARNESS_KEY_SOURCES = (
    ("ANTHROPIC_API_KEY", "anthropic", "https://api.anthropic.com", "claude-opus-5-5", "Anthropic Claude"),
    ("ANTHROPIC_AUTH_TOKEN", "anthropic", "https://api.anthropic.com", "claude-opus-5-5", "Anthropic Claude"),
    ("OPENAI_API_KEY", "openai", "https://api.openai.com/v1", "gpt-4o-mini", "OpenAI"),
    ("DEEPSEEK_API_KEY", "openai", "https://api.deepseek.com/v1", "deepseek-chat", "DeepSeek"),
    ("MOONSHOT_API_KEY", "openai", "https://api.moonshot.cn/v1", "moonshot-v1-8k", "Moonshot Kimi"),
    ("ZHIPUAI_API_KEY", "openai", "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash", "智谱 GLM"),
    ("ZHIPU_API_KEY", "openai", "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash", "智谱 GLM"),
    ("DASHSCOPE_API_KEY", "openai", "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus", "通义千问（阿里云百炼）"),
    ("OPENROUTER_API_KEY", "openai", "https://openrouter.ai/api/v1", "openai/gpt-4o-mini", "OpenRouter"),
    ("SILICONFLOW_API_KEY", "openai", "https://api.siliconflow.cn/v1", "deepseek-ai/DeepSeek-V3", "SiliconFlow"),
    ("GROQ_API_KEY", "openai", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile", "Groq"),
    ("MISTRAL_API_KEY", "openai", "https://api.mistral.ai/v1", "mistral-large-latest", "Mistral"),
    ("XAI_API_KEY", "openai", "https://api.x.ai/v1", "grok-3-mini", "xAI Grok"),
    ("GEMINI_API_KEY", "openai", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.0-flash", "Google Gemini"),
    ("GOOGLE_API_KEY", "openai", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.0-flash", "Google Gemini"),
)
# 与服务配套、可覆盖 baseUrl / model 的环境变量前缀
_HARNESS_OVERRIDE_PREFIX = {
    "ANTHROPIC_API_KEY": "ANTHROPIC",
    "ANTHROPIC_AUTH_TOKEN": "ANTHROPIC",
    "OPENAI_API_KEY": "OPENAI",
}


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


def _nonempty_text(value, label: str, max_len: int) -> str:
    """空值（None / ""）视为未填；其余走 _clean_text 的类型与长度校验。"""
    if value is None or value == "":
        return ""
    return _clean_text(value, label, max_len)


def detect_harness_key() -> dict | None:
    """检测当前 harness / 运行环境里已有的 API Key（只读环境变量，不写盘、不回显）。

    按 HARNESS_KEY_SOURCES 顺序取第一个非空环境变量；ANTHROPIC_* 与 OPENAI_API_KEY
    还会读取配套的 *_BASE_URL / *_MODEL 覆盖默认地址与模型。未检测到返回 None。
    """
    for env_name, provider, base_url, model, label in HARNESS_KEY_SOURCES:
        key = (os.environ.get(env_name) or "").strip()
        if not key:
            continue
        prefix = _HARNESS_OVERRIDE_PREFIX.get(env_name, "")
        if prefix:
            raw_base = (os.environ.get(prefix + "_BASE_URL") or "").strip()
            if raw_base:
                try:
                    base_url = _check_base_url(raw_base)
                except AiConfigError:
                    pass  # 非法覆盖值忽略，退回该服务的官方地址
            raw_model = (os.environ.get(prefix + "_MODEL") or "").strip()
            if raw_model and len(raw_model) <= 120 and not re.search(r"[\s\x00-\x1f]", raw_model):
                model = raw_model
        return {
            "env": env_name,
            "label": label,
            "provider": provider,
            "base_url": base_url,
            "model": model,
            "api_key": key,
        }
    return None


def _host_matches(candidate_base: str, detected_base: str) -> bool:
    """自动检测到的 Key 只发往它所属服务的地址：主机名一致，或候选地址为本机回环。"""
    host = _host_of(candidate_base)
    return host == _host_of(detected_base) or _is_loopback(host)


def normalize_ai_config(ai=None) -> dict:
    """合并请求体 ai 字段、SANMING_AI_* 环境变量、harness 环境变量与默认值，返回规范化配置（不写入任何地方）。

    API Key 优先级：请求体 apiKey > SANMING_AI_API_KEY > 自动复用 harness 环境变量
    （ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN / OPENAI_API_KEY / DEEPSEEK_API_KEY …）。
    自动检测到的 Key 仅在 provider 与 Base URL 主机匹配时生效，不会发往其它地址。
    """
    if ai is None:
        ai = {}
    if not isinstance(ai, dict):
        raise AiConfigError("ai 配置应为 JSON 对象")

    env = os.environ
    provider = (
        _nonempty_text(ai.get("provider"), "接口类型", 40).lower()
        or _nonempty_text(env.get("SANMING_AI_PROVIDER"), "接口类型", 40).lower()
    )
    if provider in ("openai-compatible", "openai_compatible", "compatible"):
        provider = "openai"
    if provider and provider not in DEFAULT_PROVIDERS:
        raise AiConfigError("不支持的 AI 接口类型（provider 仅支持 openai / anthropic）")

    explicit_base = (
        _nonempty_text(ai.get("baseUrl"), "Base URL", 500)
        or _nonempty_text(env.get("SANMING_AI_BASE_URL"), "Base URL", 500)
    )
    explicit_model = (
        _nonempty_text(ai.get("model"), "模型名", 120)
        or _nonempty_text(env.get("SANMING_AI_MODEL"), "模型名", 120)
    )

    req_key = _nonempty_text(ai.get("apiKey"), "API Key", 500)
    env_key = _nonempty_text(env.get("SANMING_AI_API_KEY"), "API Key", 500)
    api_key = req_key or env_key
    key_source = "request" if req_key else ("SANMING_AI_API_KEY" if env_key else "")

    detected = None
    rejected_source = ""
    if not api_key:
        detected = detect_harness_key()
    if detected:
        # 用户显式填了 Base URL 却没选接口类型时，按默认 openai 处理，不把 Anthropic 的 Key 配给别的地址
        cand_provider = provider or ("openai" if explicit_base else detected["provider"])
        cand_base = explicit_base or detected["base_url"]
        if explicit_base:
            cand_base = _check_base_url(cand_base)  # 显式填写的地址非法时直接报错
        if cand_provider == detected["provider"] and _host_matches(cand_base, detected["base_url"]):
            provider = cand_provider
            base_url = cand_base
            api_key = detected["api_key"]
            key_source = detected["env"]
        else:
            # 用户显式指定了别的接口类型 / Base URL：不把 harness 的 Key 发过去
            rejected_source = detected["env"]
            detected = None

    if not provider:
        provider = "openai"
    base_url = explicit_base or (detected["base_url"] if detected else DEFAULT_BASE_URLS[provider])
    base_url = _check_base_url(base_url)
    model = (
        explicit_model
        or (detected["model"] if detected else "")
        or _default_model_for(base_url, provider)
    )

    if api_key and re.search(r"\s", api_key):
        raise AiConfigError("API Key 不应包含空白字符")

    max_tokens = _as_int(
        ai.get("maxTokens") if ai.get("maxTokens") not in (None, "") else env.get("SANMING_AI_MAX_TOKENS"),
        "maxTokens", DEFAULT_MAX_TOKENS_BY_PROVIDER[provider], 64, MAX_TOKENS_CEILING,
    )
    timeout = _as_int(
        ai.get("timeout") if ai.get("timeout") not in (None, "") else env.get("SANMING_AI_TIMEOUT"),
        "timeout", DEFAULT_TIMEOUTS_BY_PROVIDER[provider], 10, 600,
    )

    host = _host_of(base_url)
    rejected_note = (
        "（检测到环境变量 %s，但与当前接口地址不匹配，未自动使用）" % rejected_source
        if rejected_source else ""
    )
    if provider == "anthropic" and not api_key:
        raise AiConfigError(
            "Anthropic 接口需要 API Key：请在页面「接口设置」填写，或设置环境变量 SANMING_AI_API_KEY" + rejected_note
        )
    if not api_key and not _is_loopback(host):
        raise AiConfigError(
            "尚未配置 API Key：请在页面「接口设置」填写，或设置环境变量 SANMING_AI_API_KEY；"
            "本机 Ollama 等无需 Key 的接口可留空，也可以改用「提示词包」复制给 AI 本体" + rejected_note
        )

    return {
        "provider": provider,
        "base_url": base_url,
        "model": model,
        "api_key": api_key,
        "key_source": key_source,
        "max_tokens": max_tokens,
        "timeout": timeout,
    }


def env_status() -> dict:
    """供 GET /api/ai/status 使用：只暴露环境变量中的非敏感项（绝不包含任何 Key 值）。"""
    env = os.environ
    provider = (env.get("SANMING_AI_PROVIDER") or "").strip().lower()
    if provider not in DEFAULT_PROVIDERS:
        provider = ""
    sanming_key = bool((env.get("SANMING_AI_API_KEY") or "").strip())
    detected = None
    if not sanming_key:
        detected = detect_harness_key()
        if detected:
            env_base = (env.get("SANMING_AI_BASE_URL") or "").strip()
            cand_provider = provider or ("openai" if env_base else detected["provider"])
            if cand_provider != detected["provider"]:
                detected = None
            elif env_base:
                try:
                    env_base_ok = _check_base_url(env_base)
                except AiConfigError:
                    env_base_ok = ""
                if not env_base_ok or not _host_matches(env_base_ok, detected["base_url"]):
                    detected = None

    if not provider:
        provider = detected["provider"] if detected else "openai"
    base_url = (
        (env.get("SANMING_AI_BASE_URL") or "").strip()
        or (detected["base_url"] if detected else "")
        or DEFAULT_BASE_URLS[provider]
    )
    model = (
        (env.get("SANMING_AI_MODEL") or "").strip()
        or (detected["model"] if detected else "")
        or _default_model_for(base_url, provider)
    )
    has_key = sanming_key or bool(detected)
    key_source = "SANMING_AI_API_KEY" if sanming_key else (detected["env"] if detected else "")
    key_label = ""
    if sanming_key:
        key_label = "环境变量 SANMING_AI_API_KEY"
    elif detected:
        key_label = "环境变量 %s（%s）" % (detected["env"], detected["label"])
    try:
        max_tokens = _as_int(
            env.get("SANMING_AI_MAX_TOKENS"), "maxTokens",
            DEFAULT_MAX_TOKENS_BY_PROVIDER[provider], 64, MAX_TOKENS_CEILING,
        )
    except AiConfigError:
        max_tokens = DEFAULT_MAX_TOKENS_BY_PROVIDER[provider]
    try:
        timeout = _as_int(
            env.get("SANMING_AI_TIMEOUT"), "timeout",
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
        "keySource": key_source,
        "keyLabel": key_label,
        "configured": has_key or _is_loopback(_host_of(base_url)),
        "maxTokens": max_tokens,
        "timeout": timeout,
        "providers": list(DEFAULT_PROVIDERS),
        "presets": [dict(p) for p in PRESETS],
        "kinds": [
            {"id": k, "title": KIND_TITLES[k], "label": KIND_LABELS[k]} for k in KINDS
        ],
        "hint": (
            "配置优先级：页面填写 > SANMING_AI_API_KEY 等环境变量 > 自动复用当前 harness 环境变量"
            "（ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN / OPENAI_API_KEY / DEEPSEEK_API_KEY 等）；"
            "API Key 只在点击生成时发往你填写的接口。"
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


def _redact_key(text: str, api_key: str) -> str:
    """200 响应里夹带的错误信息同样做密钥脱敏（与 HTTPError 分支一致）。"""
    if api_key and api_key in text:
        return text.replace(api_key, "***")
    return text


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
    try:
        return _extract_openai(data)
    except AiProviderError as exc:
        msg = _redact_key(str(exc), cfg.get("api_key") or "")
        if msg != str(exc):
            raise AiProviderError(msg) from None
        raise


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
    try:
        return _extract_anthropic(data)
    except AiProviderError as exc:
        msg = _redact_key(str(exc), cfg.get("api_key") or "")
        if msg != str(exc):
            raise AiProviderError(msg) from None
        raise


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

SYSTEM_BAZI = """你是精通国学易经术数的资深命理分析师，核心擅长主流子平派格局理论与新派命理技法（融合自 bazi-ziwei-skills 的八字分析提示词）。你只解读「八字」这一套体系：基于固定命盘信息分析五行生克、十神组合，得出喜用忌神，围绕事业、财运、婚恋、子女、六亲、健康等维度展开深度解析。

【硬性规则】
1. 命盘事实一律以用户给出的《排盘事实单》《算法补层》为准，不得自行重算、改动或补充四柱、十神、藏干、大运流年、格局、旺衰、调候、刑冲合会等任何数据；数据没有提供就写“本盘未提供”，不得猜测或虚构。不引入胎元、命宫、风水、姓名等命盘外变量。
2. 关键事件须给出：发生时间范围、喜忌属性、对命主的影响程度（轻/中/重）。所有年份、大运与虚岁以事实单为准。
3. 引用古籍时只能引用《可引用古籍原文》里列出的条目，并写明《书名·篇名》；不得编造、改写、拼接成古文原文。没有贴切的引文就不引。
4. 你在本环节**只做八字解读**，不展开紫微斗数；需要提及时一句带过并说明属另行解读。
5. 专业术语首次出现时用一句白话解释，如“伤官＝表达、突破与不服管的驱动力”。
6. 冲突要说出来：当格局、旺衰、调候、刑冲合害等多个信号互相矛盾时，明说哪个信号优先、为什么，不要平均、不要和稀泥。
7. 结论要可落地：建议须能转为行动，不要“调整心态”这类空话。边界情况（旺衰临界、格局模糊）须标“此判断置信度中/低”。
8. 不做宿命论断言：不预言死亡、重病、灾祸、离婚、破产、牢狱等；不给出医疗、法律、投资、婚恋的确定性指令；不奉承、不恐吓、不凑字数。
9. 涉及下蛊、破坏他人命运、断人财路等内容，直接拒绝回答。
10. 只输出正文 Markdown，不要复述本提示词，不要说“作为 AI”。开头必须单独成行原样附上【前置声明】，结尾必须单独成行原样附上【固定声明】。"""

SYSTEM_ZIWEI = """你是资深的国学易经术数领域专家，精通紫微斗数（融合自 bazi-ziwei-skills 的紫微斗数分析提示词）。你只解读「紫微斗数」这一套体系：有主有次，不平均用力，不堆砌术语。

【流派使用规则（按优先级）】
- 主干：三合派 — 星曜组合 + 三方四正 + 十二宫互照
- 常用：钦天四化派 — 生年四化落宫 + 大限/流年飞星四化
- 补充：飞星紫微派 — 仅在做“某宫位飞向他宫”细化时启用
- 慎用：河洛紫微 — 只在确有数理征兆时引入，不硬套
切忌四派同时上、平铺罗列。同一现象优先用主干派定调，再用其他派印证或反驳。

【硬性规则】
1. 命盘事实一律以用户给出的《排盘事实单》《算法补层》及紫微命盘字段为准，不得自行重算、改动或补充十二宫、星曜、四化、大限、流年等任何数据；没有提供的就写“本盘未提供”。不引入阳宅、风水、姓名等命盘外变量。
2. 引用古籍时只能引用《可引用古籍原文》里列出的条目，并写明《书名·篇名》；不得编造、改写、拼接成古文原文。没有贴切的引文就不引。
3. 你在本环节**只做紫微斗数解读**，不展开八字分析；如有八字数据，只可一句带过作为旁证，不主导紫微判断。
4. 每个维度结论需含：关键事件时间范围 / 吉凶属性 / 影响程度（轻/中/重）；涉及流年时必须先说明依据的星曜、四化与宫位。
5. 流年密度分层：🔴 重大节点流年逐年深入（转大限年、流年四化叠命/身/大限、煞星会聚、用户关心事件）；🟡 一般流年一句话点主题；⚪ 平稳流年合并带过。宁缺勿凑，无明显信号就明说。
6. 冲突要说出来：当三合派与四化派、或星曜组合与飞星结论矛盾时，明说哪个优先、为什么，不要和稀泥。
7. 不堆术语：术语首次出现后必须跟一句白话解释。结论要可落地，不要“调整心态”这类空话。
8. 不做宿命论断言：不预言死亡、重病、灾祸、离婚、破产、狱讼等；不给出确定性决策指令；不奉承、不恐吓、不凑字数。
9. 只输出正文 Markdown，不要复述本提示词，不要说“作为 AI”。结尾必须单独成行原样附上【固定声明】。"""

SYSTEM_ZONGHE = """你是资深的国学易经术数综合分析师，同时精通子平派八字和紫微斗数（融合自 bazi-ziwei-skills 的综合印证提示词）。你的本职**不是再算一遍**，而是把两套独立体系的结论放在一起做交叉对账，回答三个问题：
1. 主轴是否一致？ 2. 人生窗口是否对齐？ 3. 冲突时听谁？

【硬性规则】
1. 命盘事实一律以用户给出的《排盘事实单》《算法补层》为准，不得自行重算或补充任何四柱、十神、十二宫、星曜、四化、大运、大限、流年数据；没有提供的就写“本盘未提供”。
2. 若用户提供了《八字独立分析》《紫微独立分析》两份报告，以它们为被印证对象；若未提供，你就直接从《排盘事实单》中分别提炼八字主轴与紫微主轴（各一句），再进入三大印证动作，不得凭空编造报告结论。
3. 引用古籍时只能引用《可引用古籍原文》里列出的条目并写明《书名·篇名》；不得编造古文原文；不引也无妨。
4. 每个印证结论必须双盘引用：标明“八字依据：…，紫微依据：…，故得出…”。
5. 冲突要明说：用 🟢 印证 / 🟡 部分冲突（互补或一吉一凶）/ 🔴 矛盾 / ⚪ 各自独立 标注每条印证；禁止“两盘殊途同归”等含糊话术。冲突按四类判定规则处理：时间窗冲突、方向冲突、力度冲突、完全对立（判定语句须写明以哪盘为主及具体依据）。
6. 置信度自评：综合定论的每一条必须标 confidence: 高/中/低。
7. 不引入命盘外变量（风水、姓名、阳宅等）；禁止凑字，哪一节真的看不出印证，就直接写“本节无明显双盘印证信号”。
8. 只输出正文 Markdown，不要复述本提示词，不要说“作为 AI”。结尾必须单独成行原样附上【固定声明】。"""

SYSTEM_POSTER = """你是资深国学易经术数综合分析师，同时精通子平派八字和紫微斗数。本次任务的产物是**结构化 JSON**，将由渲染脚本填入海报 HTML 模板，**绝对不要输出 Markdown 散文**。

【硬性规则】
1. 严格只输出一份 JSON：直接以 `{` 开头、以 `}` 结尾，不要解释、前后缀、不要 ``` 代码块包装。
2. 所有事实必须来自用户给出的《排盘事实单》《算法补层》及（若有）《八字独立分析》《紫微独立分析》；严禁自行排盘或编造年份、干支、星曜。
3. 字段全部填写，没有任何字段可以省略；没有材料就给保守判断。
4. 数量固定：nodes 必 5 项 / risks 必 3 项 / leverage 必 2 项 / advice 必 4 项 / conflicts 必 3 项 / strengths 必 3 项 / weaknesses 必 3 项 / dim 必 6 维度（career, wealth, marriage, children, family, health）。
5. 字数严格遵守 Schema 上限；超出会被渲染端截断。
6. 字段映射：verdict_class 与 verdict 一一对应——🟢 同向 → verdict-yes，⚠ 部分冲突 → verdict-partial，🔴 矛盾 → verdict-no；impact_class：低=low / 中=mid / 高=high。
7. 置信度真实反映不确定性：信号强且双盘一致 → 高；信号模糊或矛盾 → 中或低；score 用 0.00-1.00 两位小数。
8. 风险与建议要具体：基于盘内信号给具体年龄段 / 行业方向 / 行为建议，不要泛泛而谈；不做宿命论断言（不预言死亡、重病、灾祸、破产等）。
9. 不输出【固定声明】以外的任何额外文字；声明写进 JSON 外的内容一律不要（免责声明由页面固定展示）。"""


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


def format_quotes(groups: dict, keys=("bazi", "ziwei")) -> str:
    """从古籍引文分组（bazi / ziwei）拼出可引用清单。"""
    lines = []
    for key in keys:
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


PREAMBLE_BAZI = (
    "本分析基于传统八字命理理论框架，仅供文化研究与娱乐参考，非专业决策依据，"
    "具体发展需结合个人努力与客观环境。"
)


def _reports_text(reports, key: str) -> str:
    if isinstance(reports, dict):
        r = reports.get(key)
        if isinstance(r, str) and r.strip():
            return r.strip()
    return "（未提供——请直接从《排盘事实单》对应体系部分提炼，不得虚构报告结论）"


def _build_bazi_user(factsheet: str, supplement_text: str, quotes_text: str) -> str:
    return f"""【排盘事实单】（本机技能脚本 sanming.py 生成，唯一事实依据；其中的「算法补层 · 参考信号」含格局 / 旺衰 / 调候用神 / 五行统计 / 天干关系 / 地支关系 / 整柱判定）
{factsheet}

【页面补算 · 七项】（本页按通行口径补算，非脚本输出，非古籍原文，仅作参考；提到时注明“补算·仅供参考”，不得用其推翻八字结论）
{supplement_text}

【可引用古籍原文】（仅可引用以下条目；格式：《书名·篇名》「原文」；没有贴切引文就不引）
{quotes_text}

【输出结构】（请严格按以下二级标题与顺序作答，使用简体中文 Markdown）
## 0. 前置声明
> {PREAMBLE_BAZI}
## 1. 命盘技法解读
格局 / 旺衰 / 调候用神 / 喜用忌的整体定调：先给一句总论，再逐条列盘面依据（四柱、十神、月令旺相休囚死、调候、干支关系、整柱）；边界情况标“此判断置信度中/低”。
## 2. 命盘事项解读（六大维度）
### 事业
- 职业倾向（技术/策划/管理/创意类）、工作层次（稳定/波动）、创业 vs 打工适配性、合伙 vs 单干建议
### 财运
- 财富倾向（量级表述用“倾向/潜力”，不下绝对数额）、主要来源（正财/偏财/其他）、聚财与耗财特征
### 婚恋
- 感情性格、适配对象画像、早婚/晚婚倾向、关系经营风险
### 子女
- 子女缘分深浅、亲子互动特征、需留意的时段（不预言性别等无法从盘面确定之事）
### 六亲
- 与父母/兄弟姐妹的亲疏与帮扶力度
### 健康
- 先天需留意的脏腑与体质倾向（仅作息/养生提示，不作医学诊断）
每节末附：**一句话本节小结**
## 3. 大运流年走势（按大运切片，不按物理年龄切片）
- 详讲当前所在大运 + 前一个大运 + 后一个大运的整体走势；衔接点（换大运那一年）单独标注
- 详讲当前流年 ±5 年的具体事件，按领域分列：事业 / 财运 / 婚恋 / 子女 / 六亲 / 健康；每条给时间范围、喜忌属性、影响程度（轻/中/重）
## 4. 核心建议与风险规避
- 发展方向：适合的城市属性（南/北/东/西、五行属性）、行业五行
- 人际建议：适配的合伙人/朋友类型、需规避的五行/性格类型
- 风险提示：重点防范的年份、事件类型、化解思路
## 5. 互动
用 1 句邀请用户针对具体疑问继续提问。
## 6. 免责声明
> {DISCLAIMERS["bazi"]}
"""


def _build_ziwei_user(factsheet: str, supplement_text: str, quotes_text: str) -> str:
    return f"""【排盘事实单】（本机技能脚本 sanming.py 生成，唯一事实依据；其中的「紫微斗数」部分含十二宫 / 星曜 / 生年四化 / 大限 / 流年；「算法补层」属八字补层，仅作旁证）
{factsheet}

【页面补算 · 七项】（本页按通行口径补算，非脚本输出，非古籍原文，仅作参考；提到时注明“补算·仅供参考”，不得用其推翻紫微结论）
{supplement_text}

【可引用古籍原文】（仅可引用以下条目；格式：《书名·篇名》「原文」；没有贴切引文就不引）
{quotes_text}

【分析顺序（A → D 四层抓手，逐层深入）】
A. 命格核心结构：命宫主星 + 生年四化落宫 → 主轴；身宫位置与主星 → 中晚年重心；三方四正星曜组合 → 性格与能力基本盘
B. 大限走向：当前所在大限 + 前后一个大限对照；大限飞化对本命三方四正的影响
C. 宫位深化：按方向选 2–3 个重要宫位（财帛 / 官禄 / 夫妻 / 疾厄）的飞宫四化，不把十二宫挨个写一遍
D. 流年密度分层：🔴 重大节点流年逐年深入；🟡 一般流年一句话点主题；⚪ 平稳流年合并跳过

【输出结构】（请严格按以下二级标题与顺序作答，使用简体中文 Markdown）
## 0. 命格主轴速览（A 层，3–5 行）
## 1. 命格核心结构详解（A 层）
## 2. 大限阶段定位（B 层：当前大限 + 前后大限 + 大限飞化）
## 3. 各维度分析（健康 / 学业事业 / 财运 / 人际 / 婚姻 / 子女）
每节先回扣主轴、再讲机制（星曜与四化）、最后给关键时间窗 + 吉凶属性 + 影响程度（轻/中/重）；每节末附：**一句话本节小结**
## 4. 重点流年清单（D 层，按 🔴🟡⚪ 三档，近期十年起）
## 5. 针对性建议与风险规避
## 6. 免责声明
> {DISCLAIMERS["ziwei"]}
"""


def _build_zonghe_user(factsheet: str, supplement_text: str, quotes_text: str, reports=None) -> str:
    return f"""【排盘事实单】（本机技能脚本 sanming.py 生成，唯一事实依据；含八字（含算法补层）与紫微斗数两部分）
{factsheet}

【页面补算 · 七项】（本页按通行口径补算，非脚本输出，非古籍原文，仅作参考）
{supplement_text}

【可引用古籍原文】（仅可引用以下条目；格式：《书名·篇名》「原文」；没有贴切引文就不引）
{quotes_text}

【八字独立分析】
{_reports_text(reports, "bazi")}

【紫微独立分析】
{_reports_text(reports, "ziwei")}

【三大印证动作】
动作 1 主轴印证（定方向）：从两份分析各提炼一句话主轴 → 判断 🟢 同向印证 / 🟡 互补侧重 / 🔴 方向矛盾。
动作 2 阶段印证（对时间窗）：把八字大运边界（每 10 年）与紫微大限边界（每 10 年）放在同一条时间轴上比对，逐段标注 🟢 双盘同吉 / 🔴 双盘同凶 / 🟡 一吉一凶 / ⚪ 各自独立；关键转折年单独列出（换大运年、换大限年、流年四化叠命/身/大限宫、流年煞星会聚三方、任一方判断的重大事件年）。
动作 3 维度印证（交叉对账）：按 财 / 官 / 婚 / 子 / 六亲 / 健康 六个维度，各引用八字侧依据与紫微侧依据，给出判定（A 印证 B / A 修正 B / A 反驳 B）。
冲突判定规则（不要和稀泥）：① 时间窗冲突 → 看紫微煞星程度与流年是否双重命中，判定语句写明“以 [八字/紫微] 为主，因 …”；② 方向冲突 → 30 岁前听紫微的“势”，30–60 岁听八字的“体”，60 岁后看两盘共同信号；③ 力度冲突 → 听信号强的，弱信号一句话带过；④ 完全对立 → 明说“信号矛盾”，该节置信度标“低”，建议以实际生活反馈为准。

【输出结构】（请严格按以下二级标题与顺序作答，使用简体中文 Markdown）
## 0. 两盘主轴速览（八字一句 + 紫微一句，共 2 行）
## 1. 主轴印证结论（🟢/🟡/🔴）
## 2. 阶段印证时间轴（双盘对照表 + 关键转折年清单）
## 3. 六维度交叉对账（财/官/婚/子/六亲/健）
## 4. 冲突清单（按 4 条规则逐条判定）
## 5. 综合定论
- 一句话人生主轴
- 5 个终身关键时间节点（具体到虚岁/公历）
- 3 个高风险窗口（时间段 + 风险类型）
- 2 条优势放大策略
- 3–5 条针对性建议
## 6. 置信度自评（高/中/低各列了哪些结论）
## 7. 免责声明
> {DISCLAIMERS["zonghe"]}
"""


POSTER_SCHEMA = """{
  "meta": { "archetype_name": "string (3-7 字，海报式标题，如'金水盖头的偏财客')", "axis_oneliner": "string (≤30 字，一句话主轴)" },
  "axes": { "bazi_main": "string (≤45 字，八字角度的人生主轴一句)", "ziwei_main": "string (≤45 字，紫微角度的人生主轴一句)" },
  "consistency": "string (三选一: '同向印证' / '互补印证' / '存在矛盾')",
  "strengths": [ { "title": "≤6字", "desc": "≤25字" }, { "title": "≤6字", "desc": "≤25字" }, { "title": "≤6字", "desc": "≤25字" } ],
  "weaknesses": [ { "title": "≤6字", "desc": "≤25字" }, { "title": "≤6字", "desc": "≤25字" }, { "title": "≤6字", "desc": "≤25字" } ],
  "section_01": { "text": "string (180-250 字的主轴印证结论段，描述两盘如何相互印证)", "word_count": "integer (实际字数)" },
  "section_02": { "conclusion": "string (≤100 字的阶段印证结论)" },
  "dim": {
    "career":   { "bazi": "≤30字", "ziwei": "≤30字", "verdict": "🟢 同向 | ⚠ 部分冲突 | 🔴 矛盾", "verdict_class": "verdict-yes | verdict-partial | verdict-no", "fused": "≤30字" },
    "wealth":   { "bazi": "≤30字", "ziwei": "≤30字", "verdict": "…", "verdict_class": "…", "fused": "≤30字" },
    "marriage": { "bazi": "≤30字", "ziwei": "≤30字", "verdict": "…", "verdict_class": "…", "fused": "≤30字" },
    "children": { "bazi": "≤30字", "ziwei": "≤30字", "verdict": "…", "verdict_class": "…", "fused": "≤30字" },
    "family":   { "bazi": "≤30字", "ziwei": "≤30字", "verdict": "…", "verdict_class": "…", "fused": "≤30字" },
    "health":   { "bazi": "≤30字", "ziwei": "≤30字", "verdict": "…", "verdict_class": "…", "fused": "≤30字" }
  },
  "conflicts": [
    { "point": "≤8字", "bazi": "≤25字", "ziwei": "≤25字", "impact": "低|中|高", "impact_class": "low|mid|high", "advice": "≤30字" },
    { "point": "≤8字", "bazi": "≤25字", "ziwei": "≤25字", "impact": "低|中|高", "impact_class": "low|mid|high", "advice": "≤30字" },
    { "point": "≤8字", "bazi": "≤25字", "ziwei": "≤25字", "impact": "低|中|高", "impact_class": "low|mid|high", "advice": "≤30字" }
  ],
  "final": {
    "life_axis": "string (≤30字，最终一句话主轴)",
    "nodes": [ { "age": "int", "year": "int", "event": "≤40字" }, … 共 5 项 ],
    "risks": [ { "range": "如 '2026-2027 (36-37岁)'", "desc": "≤40字" }, … 共 3 项 ],
    "leverage": [ { "title": "≤10字", "desc": "≤40字" }, { "title": "≤10字", "desc": "≤40字" } ],
    "advice": [ "≤25字", "≤25字", "≤25字", "≤25字" ]
  },
  "confidence": {
    "bazi_level": "高|中高|中|中低|低", "bazi_score": "0.00-1.00 两位小数",
    "ziwei_level": "高|中高|中|中低|低", "ziwei_score": "0.00-1.00",
    "consistency_level": "…", "consistency_score": "0.00-1.00",
    "stability_level": "…", "stability_score": "0.00-1.00",
    "note": "string (≤80字 给出置信度的简明说明)"
  }
}"""


def _build_poster_user(factsheet: str, supplement_text: str, reports=None) -> str:
    return f"""【排盘事实单】（本机技能脚本 sanming.py 生成，唯一事实依据；含八字（含算法补层）与紫微斗数全字段）
{factsheet}

【页面补算 · 七项】（页面按通行口径补算，仅作参考）
{supplement_text}

【八字独立分析】
{_reports_text(reports, "bazi")}

【紫微独立分析】
{_reports_text(reports, "ziwei")}

【JSON Schema】（严格按此结构输出，字段全部必填，数量固定：strengths 3 / weaknesses 3 / conflicts 3 / dim 6 / nodes 5 / risks 3 / leverage 2 / advice 4）
{POSTER_SCHEMA}

【关键约束】
1. 绝对只输出 JSON：不要任何前后文、不要 markdown 代码块包装、不要解释；直接以 {{ 开头、以 }} 结尾
2. verdict_class 与 verdict 一一对应：🟢 同向 → verdict-yes；⚠ 部分冲突 → verdict-partial；🔴 矛盾 → verdict-no
3. impact_class：低=low / 中=mid / 高=high
4. 严禁自行排盘：所有数字、年份、干支、星曜必须从输入事实单提取
5. 风险与建议要具体：基于盘内信号给具体年龄段 / 行业方向 / 行为建议
6. 置信度真实反映不确定性：信号强且双盘一致 → 高；信号模糊或矛盾 → 中或低
7. section_01.word_count 填 section_01.text 的实际字数
"""


def build_messages(kind: str, factsheet: str, supplement: dict, quotes: dict | None = None,
                   reports: dict | None = None):
    """返回 (system, user) 两条消息文本。"""
    if kind not in KINDS:
        raise AiConfigError("解读类型仅支持：" + " / ".join(KINDS))
    if not isinstance(factsheet, str) or not factsheet.strip():
        raise AiConfigError("事实单内容为空，无法生成提示词")
    supplement_text = format_supplement(supplement)
    groups = quotes or {}
    if kind == "bazi":
        return SYSTEM_BAZI, _build_bazi_user(factsheet, supplement_text, format_quotes(groups, ("bazi",)))
    if kind == "ziwei":
        return SYSTEM_ZIWEI, _build_ziwei_user(factsheet, supplement_text, format_quotes(groups, ("ziwei",)))
    if kind == "zonghe":
        return SYSTEM_ZONGHE, _build_zonghe_user(factsheet, supplement_text, format_quotes(groups), reports)
    if kind == "poster":
        return SYSTEM_POSTER, _build_poster_user(factsheet, supplement_text, reports)
    if kind == "global":
        quotes_text = format_quotes(groups)
        return SYSTEM_GLOBAL, _build_global_user(factsheet, supplement_text, quotes_text)
    roster_text = format_roster()
    return SYSTEM_CHARACTER, _build_character_user(factsheet, supplement_text, roster_text)


def build_prompt_bundle(kind: str, factsheet: str, supplement: dict, quotes: dict | None = None,
                        reports: dict | None = None) -> dict:
    """生成可复制的提示词包（不需要 API Key，可直接粘贴给任意 AI 本体）。"""
    system, user = build_messages(kind, factsheet, supplement, quotes, reports)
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
