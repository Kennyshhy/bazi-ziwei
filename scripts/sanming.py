#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三命合参 · 统一排盘/起卦事实单 CLI（纯标准库）。

用法示例：
  python scripts/sanming.py all --solar 1990-05-15 --hour 12:00 --sex 男 --now 2026-12-21
  python scripts/sanming.py all --solar 1990-05-15 --hour 12:00 --sex 男 --mode developer
  python scripts/sanming.py all --solar 1990-05-15 --hour 12:00 --sex 男 --mode querent
  python scripts/sanming.py bazi --solar 1990-05-15 --shichen 午 --sex 男
  python scripts/sanming.py ziwei --solar 1990-05-15 --hour 12:00 --sex 男
  python scripts/sanming.py meihua --time "2026-12-21 10:30" --category 求财 --question "..."
  python scripts/sanming.py meihua --numbers 27,43 --question "..."
  python scripts/sanming.py liuyao --lines "6,7,8,9,7,8" --category 事业 --question "..."

本工具只输出排盘与卦象“事实单”，不做最终吉凶断语。解读须按 SKILL.md
与 references/ 的规则进行；支持 --mode 标记双模式输出协议（developer / querent / auto）。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR / "lib"))

import bazi_core as bc  # noqa: E402
import bazi_view as bv  # noqa: E402
import ziwei_core as zw  # noqa: E402
import meihua_core as mh  # noqa: E402
import liuyao_core as ly  # noqa: E402

VERSION = "1.1.0"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
SHICHEN_MID = {"子": 0, "丑": 2, "寅": 4, "卯": 6, "辰": 8, "巳": 10,
               "午": 12, "未": 14, "申": 16, "酉": 18, "戌": 20, "亥": 22}

MODE_ALIASES = {
    "auto": "auto",
    "developer": "developer",
    "dev": "developer",
    "full": "developer",
    "querent": "querent",
    "plain": "querent",
    "user": "querent",
}

MODE_LABELS = {
    "auto": "auto（自动路由：普通提问默认询问者纯文字版；术语/核对/调试自动切开发者完整版）",
    "developer": "developer（开发者完整解读模式：结构化 Markdown、全量证据、古籍原文与合参矩阵）",
    "querent": "querent（询问者纯文字模式：内部完整取证，对外严格零 Markdown 全白话纯文字输出）",
}

MODE_GUIDANCE = {
    "auto": (
        "以上只是排盘/卦象事实单，不是最终断语。请先在内部按 SKILL.md 与《合参解读协议》完成取证、"
        "合参与反迎合核对，再按双模式路由输出：普通提问默认使用【询问者纯文字模式】（严格零 Markdown、"
        "全白话、不贴事实单与古籍原文）；涉及术语/排盘核对/古籍考据/调试或用户明确要求时，使用"
        "【开发者完整模式】。"
    ),
    "developer": (
        "以上只是排盘/卦象事实单，不是最终断语。当前指定【开发者完整模式】：请按 SKILL.md 与 "
        "references/interpretation-protocol.md 输出完整结构化 Markdown 解读（含口径与复现信息、"
        "逐体系盘面证据与可核验古籍原文、合参矩阵、置信度、反证、条件化建议与可证伪点）；"
        "不迎合、不恐吓、不编造引文。"
    ),
    "querent": (
        "以上只是仅供内部取证的排盘/卦象事实单，不得直接展示给询问者。当前指定【询问者纯文字模式】："
        "请先在内部完成完整取证、冲突核对与反迎合检查，最终只向用户输出看得懂的严格零 Markdown "
        "纯文字白话（禁用 #/**/`/表格/列表符号，不甩术语、古籍原文、脚本字段或系统切换提示），"
        "同时保持诚实、条件化与现实边界。"
    ),
}


def parse_mode(s):
    key = (s or "").strip().lower()
    if key in MODE_ALIASES:
        return MODE_ALIASES[key]
    raise argparse.ArgumentTypeError(
        "--mode 仅支持 auto / developer（别名 dev, full）/ querent（别名 plain, user）"
    )


# ---------------------------------------------------------------------------
# 通用时间处理
# ---------------------------------------------------------------------------

def parse_date(s):
    try:
        y, m, d = [int(x) for x in s.split("-")]
        return date(y, m, d)
    except Exception as exc:  # noqa: BLE001
        raise argparse.ArgumentTypeError("日期格式须为 YYYY-MM-DD") from exc


def parse_datetime(s):
    s = s.strip().replace("T", " ").replace("/", "-")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    raise argparse.ArgumentTypeError("时间格式须为 'YYYY-MM-DD HH:MM' 或 'YYYY-MM-DD'")


def parse_hhmm(s):
    try:
        hh, mm = [int(x) for x in s.split(":")]
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            raise ValueError
        return hh, mm
    except Exception as exc:  # noqa: BLE001
        raise argparse.ArgumentTypeError("--hour 须为 HH:MM") from exc


def default_now():
    return datetime.now(bc.BJ).replace(tzinfo=None)


def equation_of_time_minutes(d):
    n = d.timetuple().tm_yday
    b = 2 * math.pi * (n - 81) / 364.0
    return 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)


def true_solar_datetime(dt, longitude):
    """北京时间 + 经度差 + 均时差（近似 NOAA 公式，误差约半分钟）。"""
    offset = (longitude - 120.0) * 4.0 + equation_of_time_minutes(dt)
    adj = dt + timedelta(minutes=round(offset))
    return adj, {"longitude": longitude, "offset_minutes": round(offset, 1),
                 "equation_of_time_minutes": round(equation_of_time_minutes(dt), 1),
                 "clock_time": dt.strftime("%Y-%m-%d %H:%M"),
                 "true_solar_time": adj.strftime("%Y-%m-%d %H:%M")}


CHINA_DST_RANGES = {
    1986: ((5, 4), (9, 14)), 1987: ((4, 12), (9, 13)), 1988: ((4, 10), (9, 11)),
    1989: ((4, 16), (9, 17)), 1990: ((4, 15), (9, 16)), 1991: ((4, 14), (9, 15)),
}


def in_china_dst(d):
    rng = CHINA_DST_RANGES.get(d.year)
    if not rng:
        return False
    return (d.month, d.day) >= rng[0] and (d.month, d.day) <= rng[1]


def resolve_birth(args, parser):
    """返回 dict(date, hour, minute_or_None, hour_known, shichen_only, ...)."""
    if not args.solar and not args.lunar:
        parser.error("须提供 --solar 或 --lunar 之一")
    if args.hour and args.shichen:
        parser.error("--hour 与 --shichen 互斥")
    if args.leap and not args.lunar:
        parser.error("--leap 只能与 --lunar 连用")
    if args.true_solar and args.longitude is None:
        parser.error("--true-solar 须同时提供 --longitude")
    if args.longitude is not None and not (-180 <= args.longitude <= 180):
        parser.error("--longitude 须在 -180 至 180 之间")

    if args.solar:
        sd = parse_date(args.solar)
    else:
        ld = parse_date(args.lunar)
        try:
            sd = bc.lunar_to_solar(ld.year, ld.month, ld.day, leap=args.leap)
        except ValueError as exc:
            parser.error(str(exc))
    lunar_input_text = None
    if args.lunar:
        ld = parse_date(args.lunar)
        lunar_input_text = bc.format_lunar(ld.year, ld.month, ld.day, args.leap)

    hour_known = False
    minute = 0
    hour = None
    shichen_only = False
    notes = []
    if args.hour:
        hour, minute = parse_hhmm(args.hour)
        hour_known = True
    elif args.shichen:
        hour = SHICHEN_MID[args.shichen]
        minute = 0
        hour_known = True
        shichen_only = True
        if args.shichen == "子":
            notes.append("仅提供子时：按早子时（约 00:00，用当日日柱）处理；若为 23:00-24:00 晚子时，请提供具体 --hour。")
        else:
            notes.append("仅提供时辰「%s」：按该时辰中点 %02d:00 计；跨节气边界时可能有误差。" % (args.shichen, hour))
    else:
        notes.append("时辰未知：八字只排年月日六字，不推时柱、不排紫微斗数。")

    dt = datetime(sd.year, sd.month, sd.day, hour if hour is not None else 12, minute)
    if in_china_dst(sd):
        if getattr(args, "dst_clock", False):
            dt = dt - timedelta(hours=1)
            notes.append("出生日期处于中国 1986–1991 年夏令时期间，已按 --dst-clock 将钟表时间减去 1 小时；换算后为 %s。" % dt.strftime("%Y-%m-%d %H:%M"))
        else:
            notes.append("出生日期处于中国 1986–1991 年夏令时期间。若出生证/家人所报为当时夏令时钟表时间，请加 --dst-clock 先减 1 小时（否则时辰可能偏差一小时）；若已换算为标准时间则忽略此提示。")
    true_solar_info = None
    if args.true_solar:
        dt, true_solar_info = true_solar_datetime(dt, args.longitude)
        notes.append("已按真太阳时校正：%s（经度 %s°，均时差近似公式，误差约半分钟）；校正后日期为 %s。" % (
            true_solar_info["true_solar_time"], args.longitude, dt.date().isoformat()))
    return {
        "solar_date_input": sd, "lunar_input_text": lunar_input_text,
        "adjusted_dt": dt, "hour_known": hour_known, "shichen_only": shichen_only,
        "true_solar": true_solar_info, "notes": notes,
    }


def analysis_datetime(args):
    if getattr(args, "now", None):
        d = parse_date(args.now)
        return datetime(d.year, d.month, d.day, 12, 0)
    return default_now()


# ---------------------------------------------------------------------------
# 子命令：bazi / ziwei / all
# ---------------------------------------------------------------------------

def cmd_bazi(args, parser):
    binfo = resolve_birth(args, parser)
    now = analysis_datetime(args)
    dt = binfo["adjusted_dt"]
    if not binfo["hour_known"]:
        # 时辰未知：不能把 12:00 伪装成午时参与时柱，传 None。
        try:
            result = bc.compute(solar_date=dt.date(), hour=None, minute=None, shichen=None,
                                sex=args.sex, place=args.place, deceased_year=args.deceased_year,
                                lunar_display=binfo["lunar_input_text"], now=now)
        except ValueError as exc:
            parser.error(str(exc))
    else:
        try:
            result = bc.compute(solar_date=dt.date(), hour=dt.hour, minute=dt.minute,
                                sex=args.sex, place=args.place, deceased_year=args.deceased_year,
                                lunar_display=None, now=now)
        except ValueError as exc:
            parser.error(str(exc))
    view = bv.build_bazi_view(result, now.year, now.month)
    view["warnings"] = list(dict.fromkeys(list(view.get("warnings", [])) + binfo["notes"]))
    if binfo["true_solar"]:
        view["true_solar"] = binfo["true_solar"]
    return {
        "bazi": view,
        "meta": {
            "conventions": {
                "bazi": "北京时间；立春换年、十二节换月；日界 23:00 换日（晚子时用次日日柱）；农历用定气定朔",
            },
        },
    }


def make_ziwei(args, parser, binfo, now, require_hour=True):
    dt = binfo["adjusted_dt"]
    if not binfo["hour_known"]:
        if require_hour:
            parser.error("紫微斗数必须知道出生时辰；请补充 --hour HH:MM 或 --shichen")
        return None
    year_pillar = None
    if args.ziwei_year == "lichun":
        # 立春分年：按实际出生时刻（未作真太阳时校正前不保留，此处使用校正后时间）取年柱
        aware = bc.beijing(dt.year, dt.month, dt.day, dt.hour, dt.minute)
        year_num, y_gan, y_zhi, _ = bc.resolve_year_pillar(aware)
        year_pillar = (y_gan, y_zhi)
    try:
        chart = zw.build_chart(dt.date(), dt.hour, dt.minute, "male" if args.sex == "男" else "female",
                               year_boundary=args.ziwei_year, fix_leap=(args.leap_rule == "fix"),
                               late_zi_forward=True, year_pillar=year_pillar, now_year=now.year)
    except ValueError as exc:
        parser.error(str(exc))
    if binfo["true_solar"]:
        chart["true_solar"] = binfo["true_solar"]
    chart["warnings"] = list(binfo["notes"])
    return chart


def cmd_ziwei(args, parser):
    binfo = resolve_birth(args, parser)
    now = analysis_datetime(args)
    chart = make_ziwei(args, parser, binfo, now, require_hour=True)
    return {"ziwei": chart, "meta": {"conventions": ziwei_conventions(args)}}


def ziwei_conventions(args):
    return {
        "ziwei_year_boundary": "农历正月初一分年（通行三合派）" if args.ziwei_year == "lunar" else "立春分年",
        "leap_month_rule": "闰月前十五日作本月、十六日起作下月（fix）" if args.leap_rule == "fix" else "闰月通作本月（same）",
        "late_zi": "23:00-24:00 晚子时换日安星（通行）",
        "school": "三合派通行口径；十四主星、十四辅星、三十八杂曜；四化用通行表",
    }


def _parse_meihua_for_all(args, parser, now):
    has_any = any([args.meihua_time, args.meihua_numbers, args.meihua_hex, args.meihua_number is not None])
    if not has_any:
        return None
    try:
        if args.meihua_hex:
            parts = [x.strip() for x in args.meihua_hex.replace("，", ",").split(",")]
            if len(parts) == 2:
                # 上卦,下卦 无动爻 -> error
                parser.error("--meihua-hex 须为 '上卦,下卦,动爻(1-6)'")
            upper, lower, moving = parts[0], parts[1], int(parts[2])
            t = parse_datetime(args.meihua_time) if args.meihua_time else now
            ci = mh.explicit_cast(upper, lower, moving, t)
        elif args.meihua_numbers:
            a, b = [int(x.strip()) for x in args.meihua_numbers.replace("，", ",").split(",")]
            ci = mh.cast_by_two_numbers(a, b)
            t = parse_datetime(args.meihua_time) if args.meihua_time else now
            attach_month_info(ci, t)
        elif args.meihua_number is not None:
            t = parse_datetime(args.meihua_time) if args.meihua_time else now
            ci = cast_by_one_number_with_time(args.meihua_number, t)
        else:
            t = parse_datetime(args.meihua_time) if args.meihua_time else now
            ci = mh.cast_by_time(t)
        kw = {}
        if args.question:
            kw["question"] = args.question
        if args.meihua_category:
            kw["category"] = args.meihua_category
        return mh.build_reading(ci["upper"], ci["lower"], ci["moving"], cast_info=ci, **kw)
    except (ValueError, IndexError) as exc:
        parser.error("梅花易数参数有误：%s" % exc)


def attach_month_info(cast_info, dt):
    aware = dt if dt.tzinfo else bc.beijing(dt.year, dt.month, dt.day, dt.hour, dt.minute)
    mb, jie = mh.month_branch_of(aware)
    cast_info["cast_datetime"] = aware.strftime("%Y-%m-%d %H:%M")
    cast_info["month_command_for_wangshuai"] = {"branch": mb, "jie": jie}
    return cast_info


def cast_by_one_number_with_time(n, dt):
    aware = dt if dt.tzinfo else bc.beijing(dt.year, dt.month, dt.day, dt.hour, dt.minute)
    if aware.hour == 23 or aware.hour == 0:
        h_idx = 0
    else:
        h_idx = (aware.hour + 1) // 2
    h_num = h_idx + 1
    mb, jie = mh.month_branch_of(aware)
    ci = mh.cast_by_one_number(n, h_num, bc.ZHI[h_idx], {"branch": mb, "jie": jie})
    ci["cast_datetime"] = aware.strftime("%Y-%m-%d %H:%M")
    ci["note"] = "物数起上卦，时支数（%s=%d）配下卦与动爻。" % (bc.ZHI[h_idx], h_num)
    return ci


def cmd_meihua(args, parser):
    now = default_now()
    methods = sum(bool(x) for x in [args.time and not (args.upper or args.hexagram), args.numbers,
                                    args.number is not None, args.upper, args.hexagram])
    try:
        if args.hexagram:
            if args.upper or args.lower:
                parser.error("--hexagram 不能与 --upper/--lower 同用")
            h = mh.hexagram_by_name(args.hexagram)
            mv = args.moving
            if mv is None:
                # 可用 --number 或 --time 总数求动爻? 简化：须给出 --moving
                parser.error("--hexagram 须同时提供 --moving 1-6")
            t = parse_datetime(args.time) if args.time else now
            ci = mh.explicit_cast(h["upper"], h["lower"], mv, t)
        elif args.upper or args.lower:
            if not (args.upper and args.lower and args.moving):
                parser.error("--upper、--lower、--moving 须同时提供")
            t = parse_datetime(args.time) if args.time else now
            ci = mh.explicit_cast(args.upper, args.lower, args.moving, t)
        elif args.numbers:
            a, b = [int(x.strip()) for x in args.numbers.replace("，", ",").split(",")]
            ci = mh.cast_by_two_numbers(a, b)
            t = parse_datetime(args.time) if args.time else now
            attach_month_info(ci, t)
        elif args.number is not None:
            t = parse_datetime(args.time) if args.time else now
            ci = cast_by_one_number_with_time(args.number, t)
        else:
            t = parse_datetime(args.time) if args.time else now
            ci = mh.cast_by_time(t)
    except (ValueError, argparse.ArgumentTypeError) as exc:
        parser.error("梅花易数参数有误：%s" % exc)
    rd = mh.build_reading(ci["upper"], ci["lower"], ci["moving"], question=args.question,
                          category=args.category, cast_info=ci)
    return {"meihua": rd, "meta": {"conventions": {"起卦法": ci.get("method"), "变卦": "动爻阴阳互变",
                                                   "体用": "动爻所在之卦为用，另一卦为体"}}}


def cmd_liuyao(args, parser):
    try:
        cast_dt = parse_datetime(args.time) if args.time else default_now()
        if args.lines:
            lines = ly.parse_lines(args.lines)
            sim = False
        else:
            lines = ly.toss_coins()
            sim = True
        res = ly.build_liuyao(question=args.question, category=args.category, lines=lines,
                              cast_datetime=cast_dt, gender_for_marriage=args.gender_for_marriage)
    except ValueError as exc:
        parser.error("六爻参数有误：%s" % exc)
    if sim:
        res["cast"]["simulated_toss"] = True
        res["notes"].append("本次六爻由程序模拟三枚铜钱掷出（--toss 或未给 --lines）；正式占问应由求测者亲自掷币或明确提供六爻。")
    return {"liuyao": res, "meta": {"conventions": {"纳甲": "京房纳甲（乾甲壬、坤乙癸、震庚、巽辛、坎戊、离己、艮丙、兑丁）",
                                                   "六亲": "以本卦卦宫五行为我",
                                                   "月日": "以节气定月建；日界 23:00 换日"}}}


def cmd_all(args, parser):
    binfo = resolve_birth(args, parser)
    now = analysis_datetime(args)
    dt = binfo["adjusted_dt"]
    out = {"meta": {
        "tool": "sanming-hecan", "version": VERSION,
        "analysis_datetime": now.strftime("%Y-%m-%d %H:%M"),
        "birth_input": {"solar_input": binfo["solar_date_input"].isoformat(),
                        "lunar_input": binfo["lunar_input_text"],
                        "effective_datetime": dt.strftime("%Y-%m-%d %H:%M"),
                        "true_solar": binfo["true_solar"]},
        "conventions": {
            "bazi": "北京时间；立春换年、十二节换月；日界 23:00 换日（晚子时用次日日柱）；农历用定气定朔",
            "ziwei": ziwei_conventions(args),
            "calendar_note": "八字以立春分年，紫微默认以农历正月初一分年；两者在立春至春节之间可能年干支不同，此为流派口径差异，不是程序错误，合参时须分别标注。",
            "disclaimer": "术数属传统文化范畴，非科学预测；本工具输出仅供文化研究与自我反思，不构成医疗、法律、投资、婚恋等决策依据。",
        },
        "warnings": list(binfo["notes"]),
    }}
    # 八字
    try:
        if not binfo["hour_known"]:
            r = bc.compute(solar_date=dt.date(), hour=None, minute=None, shichen=None, sex=args.sex,
                           place=args.place, deceased_year=args.deceased_year, now=now)
        else:
            r = bc.compute(solar_date=dt.date(), hour=dt.hour, minute=dt.minute, sex=args.sex,
                           place=args.place, deceased_year=args.deceased_year, now=now)
    except ValueError as exc:
        parser.error(str(exc))
    bview = bv.build_bazi_view(r, now.year, now.month)
    bview["warnings"] = list(dict.fromkeys(list(bview.get("warnings", [])) + binfo["notes"]))
    out["bazi"] = bview
    # 紫微
    zchart = None
    if binfo["hour_known"]:
        try:
            zchart = make_ziwei(args, parser, binfo, now, require_hour=True)
        except ValueError as exc:
            out["meta"]["warnings"].append("紫微排盘失败：" + str(exc))
    else:
        out["meta"]["warnings"].append("时辰未知：未排紫微斗数（紫微安星必须依赖时辰）。")
    out["ziwei"] = zchart
    # 梅花、六爻（仅在显式给出参数时）
    m = _parse_meihua_for_all(args, parser, now)
    if m:
        out["meihua"] = m
    if args.liuyao_lines or args.liuyao_toss:
        try:
            cast_dt = parse_datetime(args.liuyao_time) if args.liuyao_time else now
            if args.liuyao_lines:
                lines = ly.parse_lines(args.liuyao_lines)
                sim = False
            else:
                lines = ly.toss_coins()
                sim = True
            lres = ly.build_liuyao(question=args.question, category=args.liuyao_category or None,
                                   lines=lines, cast_datetime=cast_dt,
                                   gender_for_marriage=args.liuyao_gender)
            if sim:
                lres["cast"]["simulated_toss"] = True
                lres["notes"].append("本次六爻由程序模拟三枚铜钱掷出；正式占问应由求测者亲自掷币或明确提供六爻。")
            out["liuyao"] = lres
        except ValueError as exc:
            parser.error("六爻参数有误：%s" % exc)
    return out


# ---------------------------------------------------------------------------
# 输出
# ---------------------------------------------------------------------------

def attach_common_meta(out, args):
    mode = getattr(args, "mode", "auto") or "auto"
    meta = out.setdefault("meta", {})
    meta.setdefault("tool", "sanming-hecan")
    meta.setdefault("version", VERSION)
    meta["command"] = args.command
    meta["output_mode"] = mode
    meta["mode_guidance"] = MODE_GUIDANCE[mode]
    return out


def render_markdown(out):
    lines = ["# 三命合参 · 排盘/起卦事实单", ""]
    meta = out.get("meta") or {}
    if meta.get("analysis_datetime"):
        lines.append("- 分析时间：%s" % meta["analysis_datetime"])
    if meta.get("output_mode"):
        mode = meta["output_mode"]
        lines.append("- 解读模式：%s" % MODE_LABELS.get(mode, mode))
    if out.get("bazi"):
        lines.append("")
        lines.append(bv.format_bazi_text(out["bazi"]))
    if "ziwei" in out:
        lines.append("")
        if out["ziwei"]:
            lines.append(zw.format_chart_text(out["ziwei"]))
        else:
            lines.append("【紫微斗数】时辰未知，未排盘。")
    if out.get("meihua"):
        lines.append("")
        lines.append(mh.format_reading_text(out["meihua"]))
    if out.get("liuyao"):
        lines.append("")
        lines.append(ly.format_liuyao_text(out["liuyao"]))
    if meta.get("warnings"):
        lines.append("")
        lines.append("## 口径与警告")
        for w in meta["warnings"]:
            lines.append("- " + w)
    lines.append("")
    lines.append("---")
    footer = meta.get("mode_guidance") or MODE_GUIDANCE["auto"]
    lines.append("> " + footer)
    return "\n".join(lines)


def emit(out, fmt, out_path=None):
    if fmt == "json":
        text = json.dumps(out, ensure_ascii=False, indent=2)
    else:
        text = render_markdown(out)
    if out_path:
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        print("已写入：%s" % p)
    else:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        print(text)


def build_parser():
    parser = argparse.ArgumentParser(description="三命合参：八字/紫微斗数/梅花易数/六爻纳甲统一排盘（纯标准库）")
    parser.add_argument("--version", action="version", version="sanming-hecan " + VERSION)
    sub = parser.add_subparsers(dest="command", required=True)

    def add_birth_opts(p):
        p.add_argument("--solar", help="阳历生日 YYYY-MM-DD")
        p.add_argument("--lunar", help="农历生日 YYYY-MM-DD（数字，如 1990-04-21）")
        p.add_argument("--leap", action="store_true", help="农历生日为闰月")
        p.add_argument("--hour", help="出生钟表时间 HH:MM（北京时间，除非启用 --true-solar）")
        p.add_argument("--shichen", choices=list(ZHI), help="只知时辰地支时使用")
        p.add_argument("--sex", required=True, choices=["男", "女"], help="性别")
        p.add_argument("--place", help="出生地（展示用，并用于上游脚本的时辰边界提示）")
        p.add_argument("--longitude", type=float, help="出生地经度（东经为正）；配合 --true-solar 校正真太阳时")
        p.add_argument("--true-solar", action="store_true", help="启用真太阳时校正（经度差+均时差近似）")
        p.add_argument("--dst-clock", action="store_true", help="出生钟点为1986–1991年中国夏令时期间的夏令时钟表时间：先减1小时")
        p.add_argument("--now", help="分析日期 YYYY-MM-DD（默认当前北京时间日期）")
        p.add_argument("--deceased-year", type=int, help="已故年份：流年只列到该年")
        p.add_argument("--ziwei-year", choices=["lunar", "lichun"], default="lunar",
                       help="紫微分年：lunar=农历正月初一（默认，通行三合派）；lichun=立春")
        p.add_argument("--leap-rule", choices=["fix", "same"], default="fix",
                       help="紫微闰月：fix=前十五作本月、十六起作下月（默认）；same=通作本月")

    def add_output_opts(p):
        p.add_argument(
            "--mode",
            type=parse_mode,
            default="auto",
            metavar="{auto,developer,querent}",
            help="解读输出模式标记：auto（默认自动路由）、developer（别名 dev/full，开发者完整解读）、querent（别名 plain/user，询问者纯文字输出）",
        )
        p.add_argument("--format", choices=["markdown", "json"], default="markdown")
        p.add_argument("--out", help="写入文件路径")

    p = sub.add_parser("all", help="综合排盘：八字+紫微，可选同时起梅花卦/六爻卦")
    add_birth_opts(p)
    p.add_argument("--question", help="所问事项（供梅花/六爻与合参使用）")
    p.add_argument("--meihua-time", help="梅花时间起卦时刻 'YYYY-MM-DD HH:MM'（默认分析时刻）")
    p.add_argument("--meihua-numbers", help="梅花两数起卦：A,B")
    p.add_argument("--meihua-number", type=int, help="梅花物数起卦：一个整数 + 起卦时刻的时支数")
    p.add_argument("--meihua-hex", help="梅花指定卦：'上卦,下卦,动爻(1-6)'，如 '兑,离,1'")
    p.add_argument("--meihua-category", choices=list(mh.CATEGORIES), help="梅花问事类别（十八类占）")
    p.add_argument("--liuyao-lines", help="六爻六个数（自初爻至上爻，6/7/8/9），如 '7,8,9,6,7,8'")
    p.add_argument("--liuyao-toss", action="store_true", help="无现成卦时模拟掷币起六爻")
    p.add_argument("--liuyao-time", help="六爻起卦时刻 'YYYY-MM-DD HH:MM'（默认分析时刻）")
    p.add_argument("--liuyao-category", help="六爻问事类别（求财/事业/婚姻男/婚姻女/考试/疾病/出行/失物等）")
    p.add_argument("--liuyao-gender", choices=["男", "女"], help="婚姻/感情占的性别（以定用神）")
    add_output_opts(p)

    p = sub.add_parser("bazi", help="仅排八字并附客观关系事实")
    add_birth_opts(p)
    add_output_opts(p)

    p = sub.add_parser("ziwei", help="仅排紫微斗数命盘")
    add_birth_opts(p)
    add_output_opts(p)

    p = sub.add_parser("meihua", help="梅花易数起卦与体用互变分析")
    p.add_argument("--question", help="所问事项")
    p.add_argument("--category", choices=list(mh.CATEGORIES), help="问事类别（十八类占）")
    p.add_argument("--time", help="起卦时刻 'YYYY-MM-DD HH:MM'（默认当前北京时间）")
    p.add_argument("--numbers", help="两数起卦：A,B")
    p.add_argument("--number", type=int, help="物数起卦：一个整数，配起卦时刻时支数")
    p.add_argument("--upper", choices=list(mh.TRIGRAMS), help="指定上卦")
    p.add_argument("--lower", choices=list(mh.TRIGRAMS), help="指定下卦")
    p.add_argument("--moving", type=int, choices=[1, 2, 3, 4, 5, 6], help="动爻：1=初爻…6=上爻")
    p.add_argument("--hexagram", help="指定本卦卦名（如 革），须同时给 --moving；上卦/下卦由卦名确定")
    add_output_opts(p)

    p = sub.add_parser("liuyao", help="六爻纳甲排盘")
    p.add_argument("--question", help="所问事项")
    p.add_argument("--category", choices=list(ly.YONGSHEN_RULES), help="问事类别（决定用神）")
    p.add_argument("--lines", help="六爻六个数（自初爻至上爻，6/7/8/9）")
    p.add_argument("--toss", action="store_true", help="未给 --lines 时模拟掷币起卦（不推荐代替亲掷）")
    p.add_argument("--time", help="起卦时刻 'YYYY-MM-DD HH:MM'（默认当前北京时间）")
    p.add_argument("--gender-for-marriage", choices=["男", "女"], help="婚姻/感情占的性别")
    add_output_opts(p)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "bazi":
            out = cmd_bazi(args, parser)
        elif args.command == "ziwei":
            out = cmd_ziwei(args, parser)
        elif args.command == "meihua":
            out = cmd_meihua(args, parser)
        elif args.command == "liuyao":
            if not args.lines and not args.toss:
                parser.error("六爻须提供 --lines '6/7/8/9...' 或显式 --toss")
            out = cmd_liuyao(args, parser)
        elif args.command == "all":
            out = cmd_all(args, parser)
        else:
            parser.error("未知命令")
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))
    attach_common_meta(out, args)
    emit(out, getattr(args, "format", "markdown"), getattr(args, "out", None))


if __name__ == "__main__":
    main()
