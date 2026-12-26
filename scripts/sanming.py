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
import tree_text as tt  # noqa: E402

VERSION = "1.6.0"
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


def equation_of_time_minutes(dt):
    """均时差（视太阳时 - 平太阳时，分钟）。

    采用 NOAA/Meeus 低精度太阳坐标公式（太阳平黄经、平近点角、轨道离心率、
    黄赤交角与章动修正），典型误差约数秒。仍未计入海拔、大气折射与记录误差。
    """
    if isinstance(dt, date) and not isinstance(dt, datetime):
        dt = datetime(dt.year, dt.month, dt.day, 12, 0)
    # 输入按北京时间（UTC+8）钟表时刻处理；均时差按同一物理瞬间的 UTC 求值。
    utc = dt - timedelta(hours=8)
    y, m = utc.year, utc.month
    day = utc.day
    a = (14 - m) // 12
    yy = y + 4800 - a
    mm = m + 12 * a - 3
    jdn = day + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - yy // 100 + yy // 400 - 32045
    frac = (utc.hour - 12) / 24.0 + utc.minute / 1440.0 + utc.second / 86400.0
    jd = jdn + frac
    t = (jd - 2451545.0) / 36525.0
    rad = math.radians
    l0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360.0
    m_anom = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    m_rad = rad(m_anom)
    c = (math.sin(m_rad) * (1.914602 - t * (0.004817 + 0.000014 * t))
         + math.sin(2 * m_rad) * (0.019993 - 0.000101 * t)
         + math.sin(3 * m_rad) * 0.000289)
    true_long = l0 + c
    omega = 125.04 - 1934.136 * t
    # 视黄经的低精度章动修正不参与均时差主式，此处仅保留轨道/交角项。
    eps0 = 23.0 + (26.0 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60.0) / 60.0
    eps = eps0 + 0.00256 * math.cos(rad(omega))
    y_var = math.tan(rad(eps / 2.0)) ** 2
    l0_rad = rad(l0)
    e_time = 4.0 * math.degrees(
        y_var * math.sin(2 * l0_rad)
        - 2 * e * math.sin(m_rad)
        + 4 * e * y_var * math.sin(m_rad) * math.cos(2 * l0_rad)
        - 0.5 * y_var * y_var * math.sin(4 * l0_rad)
        - 1.25 * e * e * math.sin(2 * m_rad)
    )
    return e_time


def true_solar_datetime(dt, longitude):
    """北京时间（UTC+8 标准时）+ 经度差 + 均时差，换算真太阳时。

    均时差用 NOAA/Meeus 低精度太阳坐标公式，典型误差约数秒；保留秒精度，
    避免旧版取整到分钟造成的额外误差。
    """
    eot = equation_of_time_minutes(dt)
    offset_min = (longitude - 120.0) * 4.0 + eot
    adj = dt + timedelta(seconds=round(offset_min * 60.0))
    return adj, {
        "longitude": longitude,
        "offset_minutes": round(offset_min, 3),
        "offset_seconds": round(offset_min * 60.0, 1),
        "equation_of_time_minutes": round(eot, 3),
        "equation_of_time_seconds": round(eot * 60.0, 1),
        "clock_time": dt.strftime("%Y-%m-%d %H:%M"),
        "true_solar_time": adj.strftime("%Y-%m-%d %H:%M:%S"),
        "method": "NOAA/Meeus 太阳坐标公式（经度差+均时差，秒级）；不含海拔、大气折射与记录误差",
    }


CHINA_DST_RANGES = {
    1986: ((5, 4), (9, 14)), 1987: ((4, 12), (9, 13)), 1988: ((4, 10), (9, 11)),
    1989: ((4, 16), (9, 17)), 1990: ((4, 15), (9, 16)), 1991: ((4, 14), (9, 15)),
}


def in_china_dst(d):
    """中国 1986–1991 夏令时区间。接受 date 或 datetime；边界日 02:00 近似处理。"""
    date_only = d.date() if isinstance(d, datetime) else d
    rng = CHINA_DST_RANGES.get(date_only.year)
    if not rng:
        return False
    md = (date_only.month, date_only.day)
    if md < rng[0] or md > rng[1]:
        return False
    if isinstance(d, datetime):
        # 起日 02:00 开始，止日 02:00 结束（边界附近钟表有重复/缺失，另作提示）
        if md == rng[0] and (d.hour, d.minute) < (2, 0):
            return False
        if md == rng[1] and (d.hour, d.minute) >= (2, 0):
            return False
    return True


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
    dst_policy = getattr(args, "dst_policy", "auto") or "auto"
    if getattr(args, "dst_clock", False):
        if dst_policy not in ("auto", "clock"):
            parser.error("--dst-clock 与 --dst-policy %s 不能同时使用" % dst_policy)
        dst_policy = "clock"
    dst_info = {
        "policy": dst_policy, "in_period": False, "applied": False,
        "original_datetime": dt.strftime("%Y-%m-%d %H:%M"),
    }
    if in_china_dst(dt):
        rng = CHINA_DST_RANGES.get(sd.year)
        dst_info["in_period"] = True
        dst_info["period"] = "%d-%02d-%02d 至 %d-%02d-%02d" % (sd.year, rng[0][0], rng[0][1], sd.year, rng[1][0], rng[1][1])
        boundary = (sd.month, sd.day) in (rng[0], rng[1])
        if dst_policy in ("auto", "clock"):
            before = dt
            dt = dt - timedelta(hours=1)
            dst_info.update({
                "applied": True, "original_datetime": before.strftime("%Y-%m-%d %H:%M"),
                "effective_datetime": dt.strftime("%Y-%m-%d %H:%M"),
                "mode": "默认自动将钟表时间减1小时（--dst-policy auto）" if dst_policy == "auto" else "--dst-clock / --dst-policy clock 减1小时",
            })
            notes.append(
                "出生日期处于中国 1986–1991 年夏令时期间（%s 起止）。已按 --dst-policy %s 以“钟表时间为夏令时”减 1 小时换算为标准时间：%s → %s；若出生记录其实已是换算后的标准时间，请加 --dst-policy standard 重新排盘。" % (
                    dst_info["period"], dst_policy, before.strftime("%H:%M"), dt.strftime("%H:%M")))
            if shichen_only:
                notes.append("仅提供时辰时，夏令时换算按该时辰中点减 1 小时；若落在时辰边界附近，请补充具体 --hour 复核。")
        else:
            dst_info.update({
                "applied": False, "effective_datetime": dt.strftime("%Y-%m-%d %H:%M"),
                "mode": "--dst-policy standard：视为已换算的标准时间，不减 1 小时",
            })
            notes.append(
                "出生日期处于中国 1986–1991 年夏令时期间（%s 起止）；已按 --dst-policy standard 视为标准时间，未减 1 小时。若所报为当时夏令时钟表时间，请改用默认 --dst-policy auto 或 --dst-clock。" % dst_info["period"])
        if boundary:
            notes.append("出生日期是当地夏令时起止日（02:00 切换，钟表有缺失/重复），时钟记录存在歧义；建议核对原始记录并用 --dst-policy standard/auto 双排。")
    elif getattr(args, "dst_clock", False):
        dst_info["effective_datetime"] = dt.strftime("%Y-%m-%d %H:%M")
        notes.append("--dst-clock 仅在 1986–1991 年中国夏令时区间生效；此出生日期不在区间内，未作减 1 小时处理。")
    else:
        dst_info["effective_datetime"] = dt.strftime("%Y-%m-%d %H:%M")
    true_solar_info = None
    if args.true_solar:
        dt, true_solar_info = true_solar_datetime(dt, args.longitude)
        true_solar_info["after_dst_policy"] = dst_policy
        notes.append("已按真太阳时校正：%s（经度 %s°；均时差 %+.1f 秒，NOAA/Meeus 秒级公式）；校正后日期为 %s。" % (
            true_solar_info["true_solar_time"], args.longitude,
            true_solar_info["equation_of_time_seconds"], dt.date().isoformat()))
    return {
        "solar_date_input": sd, "lunar_input_text": lunar_input_text,
        "adjusted_dt": dt, "hour_known": hour_known, "shichen_only": shichen_only,
        "true_solar": true_solar_info, "dst": dst_info, "notes": notes,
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
    view["dst"] = binfo["dst"]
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
                               late_zi_forward=True, year_pillar=year_pillar, now_year=now.year,
                               sihua_variant=getattr(args, "sihua_variant", "standard"))
    except ValueError as exc:
        parser.error(str(exc))
    if binfo["true_solar"]:
        chart["true_solar"] = binfo["true_solar"]
    chart["dst"] = binfo["dst"]
    chart["warnings"] = list(binfo["notes"])
    return chart


def cmd_ziwei(args, parser):
    binfo = resolve_birth(args, parser)
    now = analysis_datetime(args)
    chart = make_ziwei(args, parser, binfo, now, require_hour=True)
    return {"ziwei": chart, "meta": {"conventions": ziwei_conventions(args)}}


def ziwei_conventions(args):
    variant = getattr(args, "sihua_variant", "standard")
    sihua_text = ("四化用通行表（庚阳武阴同）" if variant == "standard"
                  else "四化用庚干异说表（庚阳武同阴）")
    return {
        "ziwei_year_boundary": "农历正月初一分年（通行三合派）" if args.ziwei_year == "lunar" else "立春分年",
        "leap_month_rule": "闰月前十五日作本月、十六日起作下月（fix）" if args.leap_rule == "fix" else "闰月通作本月（same）",
        "late_zi": "23:00-24:00 晚子时换日安星（通行）",
        "school": "三合派通行口径；十四主星、十四辅星、三十八杂曜；" + sihua_text,
        "sihua_variant": variant,
        "flying_sihua": "附宫干飞化/自化客观层（飞星派参看）；未穷尽钦天四化与中州派全部口诀",
        "deceased_year": "仅作用于八字流年（只列到该年）；紫微流年按分析日期推算，不随截断",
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
        if getattr(args, "meihua_waiying", None):
            kw["waiying"] = args.meihua_waiying
        if getattr(args, "meihua_self_state", None):
            kw["self_state"] = args.meihua_self_state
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
                          category=args.category, cast_info=ci,
                          waiying=getattr(args, "waiying", None),
                          self_state=getattr(args, "self_state", None))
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
                        "true_solar": binfo["true_solar"], "dst": binfo["dst"]},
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
    elif fmt == "text":
        text = tt.format_tree_text(out)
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
        p.add_argument("--true-solar", action="store_true", help="启用真太阳时校正（经度差+NOAA/Meeus 均时差，秒级）")
        p.add_argument("--dst-policy", choices=["auto", "standard", "clock"], default="auto",
                       help="夏令时口径：auto=默认按当时钟表时间自动减1小时（中国1986–1991）；standard=已换算标准时间不减；clock=同auto，兼容旧版")
        p.add_argument("--dst-clock", action="store_true", help="[兼容旧参数] 等同于 --dst-policy clock：夏令时钟表时间减1小时")
        p.add_argument("--now", help="分析日期 YYYY-MM-DD（默认当前北京时间日期）")
        p.add_argument("--deceased-year", type=int, help="已故年份：仅八字流年只列到该年（紫微流年不截断）")
        p.add_argument("--ziwei-year", choices=["lunar", "lichun"], default="lunar",
                       help="紫微分年：lunar=农历正月初一（默认，通行三合派）；lichun=立春")
        p.add_argument("--leap-rule", choices=["fix", "same"], default="fix",
                       help="紫微闰月：fix=前十五作本月、十六起作下月（默认）；same=通作本月")
        p.add_argument("--sihua-variant", choices=["standard", "geng-tong-ke"], default="standard",
                       help="紫微四化表：standard=通行（庚干太阳禄武曲权太阴科天同忌）；geng-tong-ke=庚干异说（天同科太阴忌）")

    def add_output_opts(p):
        p.add_argument(
            "--mode",
            type=parse_mode,
            default="auto",
            metavar="{auto,developer,querent}",
            help="解读输出模式标记：auto（默认自动路由）、developer（别名 dev/full，开发者完整解读）、querent（别名 plain/user，询问者纯文字输出）",
        )
        p.add_argument("--format", choices=["markdown", "json", "text"], default="markdown",
                       help="markdown=事实单；json=结构化对象；text=文墨天机风格树状文本（融合 bazi-ziwei-skills dump-text）")
        p.add_argument("--out", help="写入文件路径")

    p = sub.add_parser("all", help="综合排盘：八字+紫微，可选同时起梅花卦/六爻卦")
    add_birth_opts(p)
    p.add_argument("--question", help="所问事项（供梅花/六爻与合参使用）")
    p.add_argument("--meihua-time", help="梅花时间起卦时刻 'YYYY-MM-DD HH:MM'（默认分析时刻）")
    p.add_argument("--meihua-numbers", help="梅花两数起卦：A,B")
    p.add_argument("--meihua-number", type=int, help="梅花物数起卦：一个整数 + 起卦时刻的时支数")
    p.add_argument("--meihua-hex", help="梅花指定卦：'上卦,下卦,动爻(1-6)'，如 '兑,离,1'")
    p.add_argument("--meihua-category", choices=list(mh.CATEGORIES), help="梅花问事类别（十八类占）")
    p.add_argument("--meihua-waiying", action="append", help="用户现场观察到的外应（可重复或分号分隔；脚本不自动生成）")
    p.add_argument("--meihua-self-state", help="己身动静（坐/行/走/卧等），供梅花应期迟速参考")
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
    p.add_argument("--waiying", action="append", help="用户现场观察到的外应（可重复或分号分隔；脚本不自动生成）")
    p.add_argument("--self-state", help="己身动静（坐/行/走/卧等），供应期迟速参考")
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
