#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""页面侧「辅助信息」补算（纯 Python 标准库）。

本包技能脚本 sanming.py 不输出：星座、命卦、星宿、胎元、身宫、命宫、胎息。
这七项由本页在服务端按通行术数/西占口径补算，仅用于展示与定位，不写入
factsheet，不参与格局/用神判断，也不作任何吉凶断语。

口径参考（均按通行口径整理，非古籍原文）：
- 星座：西占太阳星座的公历日期段（交界日可能因年份/时区差一天）。
- 命卦：三元命卦（八宅），立春分年、按性别起数；五数男寄坤、女寄艮。
- 星宿：二十七宿本命宿（不含牛宿），以出生农历月日起宿循环；优先取八字输入的
  出生农历（bazi.input.lunar），缺失时退回紫微盘的农历月日；闰月按本月计。
- 胎元：月柱天干进一位、地支进三位。
- 胎息：日干五合、日支六合。
- 命宫 / 身宫：子平法，以月支、时支序数（寅=1）相加取宫支，再以五虎遁起宫干。
  与紫微斗数的命宫/身宫不是同一体系。
"""
from __future__ import annotations

import re

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"

# 子平命宫/身宫用的月支表（1 起，寅=1 … 丑=12）
MONTH_ZHI = ("", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥", "子", "丑")

# 二十七宿（不含牛宿），以及各农历月起宿在串中的下标
MANSION_SEQ = "室壁奎娄胃昴毕觜参井鬼柳星张翼轸角亢氐房心尾箕斗女虚危"
MANSION_START = [0, 2, 4, 6, 8, 10, 13, 16, 18, 20, 23, 25]  # 正月…十二月

# 西占太阳星座（公历日期段）
SIGNS = [
    ("摩羯座", (12, 22), (1, 19)),
    ("水瓶座", (1, 20), (2, 18)),
    ("双鱼座", (2, 19), (3, 20)),
    ("白羊座", (3, 21), (4, 19)),
    ("金牛座", (4, 20), (5, 20)),
    ("双子座", (5, 21), (6, 21)),
    ("巨蟹座", (6, 22), (7, 22)),
    ("狮子座", (7, 23), (8, 22)),
    ("处女座", (8, 23), (9, 22)),
    ("天秤座", (9, 23), (10, 23)),
    ("天蝎座", (10, 24), (11, 22)),
    ("射手座", (11, 23), (12, 21)),
]
SIGN_BOUNDARY = {321, 419, 420, 520, 521, 621, 622, 722, 723, 822, 823, 922, 923, 1023, 1024, 1122, 1123, 1221, 1222, 119, 120, 218, 219, 320}

# 三元命卦：1 坎 2 坤 3 震 4 巽 6 乾 7 兑 8 艮 9 离（5 男寄坤、女寄艮）
MINGGUA = {
    1: ("坎", "东四命"),
    2: ("坤", "西四命"),
    3: ("震", "东四命"),
    4: ("巽", "东四命"),
    6: ("乾", "西四命"),
    7: ("兑", "西四命"),
    8: ("艮", "西四命"),
    9: ("离", "东四命"),
}

HE_GAN_5 = "己庚辛壬癸甲乙丙丁戊"  # 日干五合，按 甲…癸 下标取
HE_ZHI_6 = "丑子亥戌酉申未午巳辰卯寅"  # 日支六合，按 子…亥 下标取

DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
CN_MONTH = ["正", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二"]
CN_NUM = "零一二三四五六七八九十"

DISCLAIMER = (
    "以上七项由本页按通行口径补算，sanming.py 未输出，也非古籍原文；"
    "仅作定位与参考，不参与格局/用神判定，不作吉凶断语。"
)


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------

def _item(label, value, sub="", basis="", note=""):
    return {
        "label": label,
        "value": value or "—",
        "sub": sub or "",
        "basis": basis or "",
        "note": note or "",
    }


def _pillar(chart, name):
    p = ((chart.get("bazi") or {}).get("pillars") or {}).get(name) or {}
    return str(p.get("gan") or "").strip()[:1], str(p.get("zhi") or "").strip()[:1]


def _cn_day(d):
    if d < 1 or d > 30:
        return str(d)
    if d <= 10:
        return "初" + ("十" if d == 10 else CN_NUM[d])
    if d < 20:
        return "十" + CN_NUM[d - 10]
    if d == 20:
        return "二十"
    if d < 30:
        return "廿" + CN_NUM[d - 20]
    return "三十"


CN_MONTH_MAP = {name: i + 1 for i, name in enumerate(CN_MONTH)}
CN_DAY_MAP = {_cn_day(d): d for d in range(1, 31)}
LUNAR_TEXT_RE = re.compile(r"^(\d{4})年(闰)?(.+?)月(.+)$")


def _lunar_from_bazi(chart):
    """从 bazi.input.lunar（形如 1990年九月廿九 / 2020年闰四月初一）解析出生农历。

    返回 (month, day, is_leap, 原文) 或 None。
    """
    raw = str(((chart.get("bazi") or {}).get("input") or {}).get("lunar") or "").strip()
    m = LUNAR_TEXT_RE.match(raw)
    if not m:
        return None
    mo = CN_MONTH_MAP.get(m.group(3))
    day = CN_DAY_MAP.get(m.group(4))
    if mo is None or day is None:
        return None
    return mo, day, bool(m.group(2)), raw


def _parse_date(text):
    m = DATE_RE.match(str(text or "").strip())
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return None
    return y, mo, d


def _solar_date(chart):
    """用于星座的公历日期：优先脚本生效时间（已含夏令时/真太阳时换算）。"""
    meta = chart.get("meta") or {}
    bi = meta.get("birth_input") or {}
    bz = chart.get("bazi") or {}
    candidates = [
        bi.get("effective_datetime"),
        (bz.get("input") or {}).get("solar"),
        bi.get("solar_input"),
        ((chart.get("ziwei") or {}).get("birth") or {}).get("normalized_solar_date"),
    ]
    for raw in candidates:
        got = _parse_date(raw)
        if got:
            return got, str(raw or "").strip()
    return None, ""


# ---------------------------------------------------------------------------
# 七项补算
# ---------------------------------------------------------------------------

def _xingzuo(chart):
    got, raw = _solar_date(chart)
    if not got:
        return _item("星座", "—", note="缺少公历出生日期，无法推算星座。")
    y, mo, d = got
    md = mo * 100 + d
    name, start, end = "", (0, 0), (0, 0)
    for nm, st, en in SIGNS:
        a, b = st[0] * 100 + st[1], en[0] * 100 + en[1]
        if (a <= b and a <= md <= b) or (a > b and (md >= a or md <= b)):
            name, start, end = nm, st, en
            break
    if not name:
        return _item("星座", "—", note="日期未能匹配到星座日期段。")
    sub = f"{start[0]}月{start[1]}日–{end[0]}月{end[1]}日"
    basis = (
        "按西占太阳星座的通行公历日期段推算；取脚本生效时间 "
        f"{raw or f'{y:04d}-{mo:02d}-{d:02d}'} 的日期。"
    )
    note = ""
    if md in SIGN_BOUNDARY:
        note = (
            f"出生日期恰在星座交界日（{mo}月{d}日），太阳过宫时刻逐年可能相差约一天，"
            "具体星座请以专业星历为准。"
        )
    return _item("星座", name, sub, basis, note)


def _minggua(chart):
    yg, yz = _pillar(chart, "year")
    bz = chart.get("bazi") or {}
    sex = str((bz.get("input") or {}).get("sex") or "").strip()
    got, raw = _solar_date(chart)
    solar_year = got[0] if got else None
    if not (yg and yz and sex in ("男", "女") and solar_year):
        return _item("命卦", "—", note="缺少年柱或性别，无法推算命卦。")

    # 用八字年柱（立春分年）反推立春年
    year = None
    for y in (solar_year, solar_year - 1):
        if GAN[(y - 4) % 10] == yg and ZHI[(y - 4) % 12] == yz:
            year = y
            break
    basis_extra = ""
    if year is None:
        year = solar_year
        basis_extra = "（未匹配到年柱，暂按公历年）"
    elif year != solar_year:
        basis_extra = f"（公历 {solar_year} 年出生时尚未立春，依八字年柱取立春年 {year}）"

    r = 1 + (year - 1) % 9
    if sex == "男":
        n = (11 - r) % 9
        if n == 0:
            n = 9
        if n == 5:
            n = 2  # 男寄坤
    else:
        n = (r + 4) % 9
        if n == 0:
            n = 9
        if n == 5:
            n = 8  # 女寄艮

    gua, group = MINGGUA[n]
    sub = f"{group} · 立春年 {year}"
    basis = (
        f"三元命卦（八宅）通行算法：以立春年 {year}（{yg}{yz}年）起数，"
        f"r=1+（年−1）mod 9={r}，{sex}命代入"
        + ("（11−r）mod 9" if sex == "男" else "（r+4）mod 9")
        + f"得 {n} 数，配 {gua} 卦；五数男寄坤、女寄艮。{basis_extra}"
    )
    note = "八宅派以命卦配宅，仅作传统参考；换年口径（立春/公历元旦/冬至）不同，结果可能不同，不作断语。"
    return _item("命卦", f"{gua}卦", sub, basis, note)


def _xingxiu(chart):
    ziwei_lunar = (chart.get("ziwei") or {}).get("lunar") or {}
    birth = _lunar_from_bazi(chart)
    if birth:
        mo_i, day_i, is_leap, raw_lunar = birth
        basis_src = f"按八字输入的出生农历 {raw_lunar}"
    else:
        try:
            mo_i, day_i = int(ziwei_lunar.get("lunar_month")), int(ziwei_lunar.get("lunar_day"))
        except (TypeError, ValueError):
            return _item("星宿", "—", note="脚本未返回出生农历月日，无法推算本命宿。")
        is_leap = bool(ziwei_lunar.get("is_leap"))
        basis_src = "按紫微盘安星农历月日"
    if not (1 <= mo_i <= 12 and 1 <= day_i <= 30):
        return _item("星宿", "—", note="农历月日超出范围，无法推算本命宿。")

    idx = (MANSION_START[mo_i - 1] + (day_i - 1)) % 27
    star = MANSION_SEQ[idx]
    if 16 <= idx <= 22:
        symbol = "东方青龙"
    elif idx >= 23 or idx <= 1:
        symbol = "北方玄武"
    elif 2 <= idx <= 8:
        symbol = "西方白虎"
    else:
        symbol = "南方朱雀"
    sub = f"{symbol} · 农历{'闰' if is_leap else ''}{CN_MONTH[mo_i - 1]}月{_cn_day(day_i)}"
    basis = (
        f"{basis_src}，按通行二十七宿（不含牛宿）以农历月日推本命宿：{CN_MONTH[mo_i - 1]}月起"
        f"{MANSION_SEQ[MANSION_START[mo_i - 1]]}宿，初一起逐日循环，第 {day_i} 日得{star}宿。"
    )
    note = "与宿曜经二十七宿、二十八宿值日等流派算法不同，结果可能不同；闰月归属亦有异说。"
    if is_leap:
        note = f"生月为农历闰{CN_MONTH[mo_i - 1]}月，此处按本月计。" + note
    try:
        zmo, zday = int(ziwei_lunar.get("lunar_month")), int(ziwei_lunar.get("lunar_day"))
    except (TypeError, ValueError):
        zmo = zday = None
    if birth and zmo and zday and 1 <= zmo <= 12 and (zmo, zday) != (mo_i, day_i):
        note += (
            f"紫微斗数安星用农历 {CN_MONTH[zmo - 1]}月{_cn_day(zday)}，与出生农历"
            f" {CN_MONTH[mo_i - 1]}月{_cn_day(day_i)} 相差约 {abs((zmo * 30 + zday) - (mo_i * 30 + day_i))} 日"
            "（多因 23:00 后晚子时按次日安星）；本命宿按出生农历起算，若改按安星日则可能相差一宿。"
        )
    return _item("星宿", f"{star}宿", sub, basis, note)


def _taiyuan(chart):
    mg, mz = _pillar(chart, "month")
    if not (mg in GAN and mz in ZHI):
        return _item("胎元", "—", note="缺少月柱，无法推算胎元。")
    value = GAN[(GAN.index(mg) + 1) % 10] + ZHI[(ZHI.index(mz) + 3) % 12]
    basis = f"传统胎元法：月柱天干进一位、地支进三位（月柱 {mg}{mz} → 胎元 {value}）。"
    note = "另有以月柱纳音、受胎月等推算者，流派不一；只作补充，不作断语。"
    return _item("胎元", value, f"由月柱 {mg}{mz} 推", basis, note)


def _taixi(chart):
    dg, dz = _pillar(chart, "day")
    if not (dg in GAN and dz in ZHI):
        return _item("胎息", "—", note="缺少日柱，无法推算胎息。")
    value = HE_GAN_5[GAN.index(dg)] + HE_ZHI_6[ZHI.index(dz)]
    basis = f"传统胎息法：日干取五合、日支取六合（日柱 {dg}{dz} → 胎息 {value}）。"
    note = "胎息与胎元同为传统补充项，流派互有异同；只作参考，不作断语。"
    return _item("胎息", value, f"由日柱 {dg}{dz} 合", basis, note)


def _gong_value(chart, kind):
    mg, mz = _pillar(chart, "month")
    hg, hz = _pillar(chart, "hour")
    yg, _yz = _pillar(chart, "year")
    label = "命宫" if kind == "ming" else "身宫"
    if not (mz in MONTH_ZHI[1:] and hz in MONTH_ZHI[1:] and yg in GAN):
        return _item(label, "—", note=f"缺少月柱/时柱/年干，无法推算{label}。")
    mi = MONTH_ZHI.index(mz)  # 寅=1 … 丑=12
    ti = MONTH_ZHI.index(hz)
    s = mi + ti
    if kind == "ming":
        offset = 26 - s if s >= 14 else 14 - s
        rule = "以「14 或 26 减序数和」取宫支"
    else:
        offset = s - 12 if s > 12 else s
        rule = "序数和逾 12 减 12 取宫支"
    gz = GAN[(2 * GAN.index(yg) + 1 + offset) % 10] + MONTH_ZHI[offset]
    basis = (
        f"子平法{label}通行算法：月支{mz}（{mi}）、时支{hz}（{ti}）序数和为 {s}，"
        f"{rule}得{MONTH_ZHI[offset]}，再以五虎遁取年干{yg}之宫干，得 {gz}。"
    )
    note = (
        f"与紫微斗数的「{label}」不是同一体系；另有按中气过宫等流派，结果可能相差一位，"
        "只作补充，不作断语。"
    )
    return _item(label, gz, f"月支{mz} + 时支{hz}", basis, note)


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------

def compute_supplement(chart: dict) -> dict:
    """根据 sanming.py all 的 JSON 输出，补算七项页面辅助信息。"""
    chart = chart if isinstance(chart, dict) else {}
    items = {
        "xingzuo": _xingzuo(chart),
        "minggua": _minggua(chart),
        "xingxiu": _xingxiu(chart),
        "taiyuan": _taiyuan(chart),
        "shengong": _gong_value(chart, "shen"),
        "minggong": _gong_value(chart, "ming"),
        "taixi": _taixi(chart),
    }
    return {
        "source": "page-supplement",
        "available": True,
        "label": "辅助信息（本页补算）",
        "disclaimer": DISCLAIMER,
        "order": ["xingzuo", "minggua", "xingxiu", "taiyuan", "shengong", "minggong", "taixi"],
        "items": items,
    }
