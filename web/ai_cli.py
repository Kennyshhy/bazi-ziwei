#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三命合参 · AI 解读命令行（纯 Python 标准库；任何 harness / 终端都能直接调用）。

用法（在技能根目录）:
    python web/ai_cli.py --status
    python web/ai_cli.py --test
    python web/ai_cli.py --kind bazi  --solar 1990-05-15 --hour 12:00 --sex 男 --now 2026-12-21
    python web/ai_cli.py --kind ziwei --solar 1990-05-15 --hour 12:00 --sex 男 --out ziwei.md
    python web/ai_cli.py --kind zonghe --solar ... --bazi-report-file bazi.md --ziwei-report-file ziwei.md
    python web/ai_cli.py --kind poster --solar ... --poster-out poster.html
    python web/ai_cli.py --kind bazi  --solar ... --prompt-only      # 不出网，只打印提示词包

API Key 解析顺序（与网页版 /api/interpret 完全一致，见 web/ai.py normalize_ai_config）:
    1) --api-key 参数 > 环境变量 SANMING_AI_API_KEY
    2) 自动复用当前 harness 环境变量里的 Key：ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN /
       OPENAI_API_KEY / DEEPSEEK_API_KEY / MOONSHOT_API_KEY / ZHIPUAI_API_KEY /
       DASHSCOPE_API_KEY / OPENROUTER_API_KEY / SILICONFLOW_API_KEY / GROQ_API_KEY /
       MISTRAL_API_KEY / XAI_API_KEY / GEMINI_API_KEY / GOOGLE_API_KEY
       （ANTHROPIC_* 另尊重 ANTHROPIC_BASE_URL / ANTHROPIC_MODEL；OPENAI_* 尊重 OPENAI_BASE_URL / OPENAI_MODEL）
    3) 都没有 → 报错并提示：--api-key、SANMING_AI_API_KEY，或用 --prompt-only 把提示词包交给 AI 本体。

安全约束：自动检测到的 Key 只发往它所属服务的主机（或本机回环地址），不会发往任意 Base URL；
Key 不写盘、不写日志、不在任何输出里回显。注意 --api-key 会出现在进程命令行中，能设环境变量时优先用环境变量。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent
if str(WEB_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_DIR))

import ai as ai_mod  # noqa: E402
import server  # noqa: E402


def _force_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError, OSError):
            pass


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ai_cli.py",
        description="三命合参 · AI 解读命令行：排盘 → 事实单 → 调用 AI（自动复用 harness 环境变量里的 API Key）。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  python web/ai_cli.py --status\n"
            "  python web/ai_cli.py --test\n"
            "  python web/ai_cli.py --kind bazi --solar 1990-05-15 --hour 12:00 --sex 男\n"
            "  python web/ai_cli.py --kind ziwei --lunar 1990-04-21 --shichen 午 --sex 男 --out ziwei.md\n"
            "  python web/ai_cli.py --kind bazi --solar 1990-05-15 --hour 12:00 --sex 男 --prompt-only\n"
        ),
    )
    p.add_argument("--status", action="store_true", help="只查看当前 Key 来源与接口配置（不含 Key 本身），不出网")
    p.add_argument("--test", action="store_true", help="连通性测试：只发一句「请只回复：OK」，不带出生信息")
    p.add_argument("--prompt-only", action="store_true", help="只打印提示词包，不调用 AI（不需要 Key）")
    p.add_argument("--json", action="store_true", help="输出 JSON（默认输出纯文本）")

    g = p.add_argument_group("解读")
    g.add_argument("--kind", default="global", choices=list(ai_mod.KINDS),
                   help="bazi=八字独立 / ziwei=紫微独立 / zonghe=综合印证 / poster=印证海报 JSON / "
                        "global=全局解读 / character=大明王朝1566角色匹配（默认 global）")
    g.add_argument("--bazi-report-file", default="", help="综合印证 / 海报用：八字独立报告文本文件（UTF-8）")
    g.add_argument("--ziwei-report-file", default="", help="综合印证 / 海报用：紫微独立报告文本文件（UTF-8）")
    g.add_argument("--out", default="", help="把结果写入该文件（UTF-8）；默认打印到标准输出")
    g.add_argument("--poster-out", default="", help="kind=poster 时把渲染出的单文件海报 HTML 写到该路径")

    c = p.add_argument_group("排盘参数（与网页版一致）")
    cal = c.add_mutually_exclusive_group()
    cal.add_argument("--solar", default="", metavar="YYYY-MM-DD", help="阳历出生日期")
    cal.add_argument("--lunar", default="", metavar="YYYY-MM-DD", help="农历出生日期（闰月加 --leap）")
    c.add_argument("--leap", action="store_true", help="农历闰月")
    c.add_argument("--hour", default="", metavar="HH:MM", help="出生钟点（默认北京时间）")
    c.add_argument("--shichen", default="", help="出生时辰（子丑寅…亥），与 --hour 二选一")
    c.add_argument("--sex", default="", choices=["男", "女"], help="性别（大运/大限顺逆必需）")
    c.add_argument("--place", default="", help="出生地")
    c.add_argument("--now", default="", metavar="YYYY-MM-DD", help="分析日期（默认今天）")
    c.add_argument("--true-solar", action="store_true", help="启用真太阳时校正")
    c.add_argument("--longitude", default="", help="出生地经度（东经为正，如 116.4；--true-solar 时必填）")
    c.add_argument("--dst-policy", default="auto", choices=["auto", "standard"], help="夏令时口径（默认 auto）")
    c.add_argument("--ziwei-year", default="lunar", choices=["lunar", "lichun"], help="紫微分年（默认 lunar）")
    c.add_argument("--leap-rule", default="fix", choices=["fix", "same"], help="紫微闰月规则（默认 fix）")
    c.add_argument("--sihua-variant", default="standard", choices=["standard", "geng-tong-ke"],
                   help="庚干四化表（默认 standard）")
    c.add_argument("--deceased-year", default="", metavar="YYYY", help="已故者流年只推到该年")

    a = p.add_argument_group("AI 接口（留空 = 自动：SANMING_AI_* > harness 环境变量 > 报错提示你提供）")
    a.add_argument("--ai-provider", default="", choices=["", "openai", "anthropic"], help="接口类型")
    a.add_argument("--ai-base-url", default="", help="Base URL（如 https://api.deepseek.com/v1）")
    a.add_argument("--ai-model", default="", help="模型名")
    a.add_argument("--api-key", default="", help="API Key（不建议：会出现在进程命令行；优先设环境变量）")
    a.add_argument("--max-tokens", default="", help="最大输出 tokens（64–64000；anthropic 默认 16000，openai 兼容默认 4096）")
    a.add_argument("--timeout", default="", help="超时秒数（10–600）")
    return p


def _chart_body(args) -> dict:
    if args.solar:
        calendar, date_s = "solar", args.solar
    elif args.lunar:
        calendar, date_s = "lunar", args.lunar
    else:
        raise server.BadRequest("缺少出生日期：请用 --solar YYYY-MM-DD 或 --lunar YYYY-MM-DD")
    if args.hour and args.shichen:
        raise server.BadRequest("--hour 与 --shichen 只能二选一")
    if not args.hour and not args.shichen:
        raise server.BadRequest("缺少出生时间：请用 --hour HH:MM 或 --shichen 子丑寅…亥")
    if not args.sex:
        raise server.BadRequest("缺少性别：请用 --sex 男 或 --sex 女")
    return {
        "calendar": calendar, "date": date_s, "leap": bool(args.leap),
        "timeMode": "shichen" if args.shichen else "hour",
        "hour": args.hour, "shichen": args.shichen, "sex": args.sex, "place": args.place,
        "trueSolar": bool(args.true_solar), "longitude": args.longitude,
        "dstPolicy": args.dst_policy, "now": args.now, "ziweiYear": args.ziwei_year,
        "leapRule": args.leap_rule, "sihuaVariant": args.sihua_variant,
        "deceasedYear": args.deceased_year,
    }


def _ai_payload(args) -> dict:
    out: dict = {}
    if args.ai_provider:
        out["provider"] = args.ai_provider
    if args.ai_base_url:
        out["baseUrl"] = args.ai_base_url
    if args.ai_model:
        out["model"] = args.ai_model
    if args.api_key:
        out["apiKey"] = args.api_key
    if args.max_tokens:
        out["maxTokens"] = args.max_tokens
    if args.timeout:
        out["timeout"] = args.timeout
    return out


def _read_report(path: str) -> str:
    if not path:
        return ""
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise server.BadRequest("读取报告文件失败：%s（%s）" % (path, exc)) from None


def _write_text(path: str, text: str) -> None:
    Path(path).write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    _force_utf8_stdio()
    args = build_parser().parse_args(argv)

    try:
        if args.status:
            st = server.api_ai_status()
            if args.json:
                print(json.dumps(st, ensure_ascii=False, indent=2))
            else:
                print("接口类型: %s" % st["provider"])
                print("Base URL: %s" % st["baseUrl"])
                print("模型: %s" % st["model"])
                print("已配置: %s" % ("是" if st["configured"] else "否"))
                print("Key 来源: %s" % (st.get("keyLabel") or "无（请用 --api-key / SANMING_AI_API_KEY，或用 --prompt-only）"))
                print("提示: %s" % st["hint"])
            return 0

        if args.test:
            res = server.api_ai_test({"ai": _ai_payload(args)})
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print("连接成功：%s · %s · 回复：%s" % (res["provider"], res["model"], res["reply"]))
            return 0

        body = _chart_body(args)
        body["kind"] = args.kind
        if args.bazi_report_file or args.ziwei_report_file:
            body["reports"] = {
                "bazi": _read_report(args.bazi_report_file),
                "ziwei": _read_report(args.ziwei_report_file),
            }

        if args.prompt_only:
            bundle = server.api_ai_prompt(body)
            if args.json:
                text = json.dumps(bundle, ensure_ascii=False, indent=2)
            else:
                text = bundle["combined"]
            if args.out:
                _write_text(args.out, text + "\n")
                print("已写入提示词包：%s" % args.out, file=sys.stderr)
            else:
                print(text)
            return 0

        body["ai"] = _ai_payload(args)
        res = server.api_interpret(body)
        poster = res.get("poster") or {}
        poster_html = poster.get("html") or ""
        poster_file = ""
        if args.kind == "poster" and poster_html:
            poster_file = args.poster_out or "sanming-ai-poster.html"
            _write_text(poster_file, poster_html)

        if args.json:
            slim = {k: v for k, v in res.items() if k != "poster"}
            if poster:
                slim["poster"] = {k: v for k, v in poster.items() if k != "html"}
                if poster_file:
                    slim["poster"]["posterFile"] = poster_file
            text = json.dumps(slim, ensure_ascii=False, indent=2)
        else:
            text = res["text"].rstrip()
            if res.get("truncated"):
                text += "\n\n[提示] 输出达到 max_tokens 上限被截断，可加大 --max-tokens（上限 64000，如 40000）后重试。"
            if poster.get("parseError"):
                text += "\n\n[提示] 海报 JSON 解析失败：%s" % poster["parseError"]
            if poster_file:
                text += "\n\n[海报已生成] %s" % poster_file
            text += "\n\n---\n%s" % res["disclaimer"]
            if res.get("characterNote"):
                text += "\n%s" % res["characterNote"]

        if args.out:
            _write_text(args.out, text + "\n")
            print("已写入：%s（%s · %s）" % (args.out, res["provider"], res["model"]), file=sys.stderr)
        else:
            print(text)
        return 0
    except server.BadRequest as exc:
        print("参数错误：%s" % exc, file=sys.stderr)
        return 2
    except ai_mod.AiConfigError as exc:
        print("AI 配置错误：%s" % exc, file=sys.stderr)
        return 2
    except ai_mod.AiProviderError as exc:
        print("AI 接口调用失败：%s" % exc, file=sys.stderr)
        return 1
    except server.UpstreamError as exc:
        print("排盘脚本失败：%s" % exc, file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
