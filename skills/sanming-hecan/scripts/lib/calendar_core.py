# -*- coding: utf-8 -*-
"""Verified lunar <-> solar conversion, pure stdlib.

The table in assets/calendar/lunar_1500_2500.json was generated at build time
from lunar-python 1.5.0 (MIT) and stores, for every lunar year 1499-2501
(primary coverage 1500-2500; adjacent years cover Gregorian year boundaries):
  - cny: Gregorian date of lunar new year (正月初一)
  - leap: leap month number (0 if none)
  - months: [[signed_month_number, day_count], ...]; negative = leap month

Why a table?  The astronomical approximation in bazi_core mis-numbered some
years (e.g. 1985-02-10 was converted to 1985-01-21 instead of 1984-12-21),
which would corrupt 紫微斗数 安星 and lunar inputs.  A compact, fixed table is
deterministic across Python versions and platforms.
"""
from __future__ import annotations

import json
from bisect import bisect_right
from datetime import date, timedelta
from pathlib import Path

_CAL_PATH = Path(__file__).resolve().parent.parent.parent / "assets" / "calendar" / "lunar_1500_2500.json"
_TABLE = None

LUNAR_DAY_NAMES = {
    1: "初一", 2: "初二", 3: "初三", 4: "初四", 5: "初五", 6: "初六", 7: "初七", 8: "初八",
    9: "初九", 10: "初十", 11: "十一", 12: "十二", 13: "十三", 14: "十四", 15: "十五",
    16: "十六", 17: "十七", 18: "十八", 19: "十九", 20: "二十", 21: "廿一", 22: "廿二",
    23: "廿三", 24: "廿四", 25: "廿五", 26: "廿六", 27: "廿七", 28: "廿八", 29: "廿九", 30: "三十",
}
LUNAR_MONTH_NAMES = {
    1: "正月", 2: "二月", 3: "三月", 4: "四月", 5: "五月", 6: "六月",
    7: "七月", 8: "八月", 9: "九月", 10: "十月", 11: "十一月", 12: "十二月",
}


def _load():
    global _TABLE
    if _TABLE is None:
        raw = json.loads(_CAL_PATH.read_text(encoding="utf-8"))
        years = {}
        for ys, v in raw["years"].items():
            y = int(ys)
            cny = tuple(int(x) for x in v["cny"].split("-"))
            years[y] = {"cny": date(*cny), "leap": v["leap"], "months": v["months"]}
        ordered = sorted(years)
        _TABLE = {
            "years": years, "first": ordered[0], "last": ordered[-1],
            "ordered": ordered, "cnys": [years[y]["cny"] for y in ordered],
        }
    return _TABLE


def solar_to_lunar(y, m, d):
    """公历日 -> (农历年, 月, 日, 是否闰月)。

    主覆盖农历 1500-2500（公历约 1500-01-31 至 2501 年初）；
    表内另含 1499/2501，用于春节前后的跨年公历日期。
    """
    target = date(y, m, d)
    tbl = _load()
    years = tbl["years"]
    idx = bisect_right(tbl["cnys"], target) - 1
    if idx < 0:
        raise ValueError("无法把 %04d-%02d-%02d 换成农历（早于 %d 年正月初一）" % (
            y, m, d, tbl["first"]))
    ly = tbl["ordered"][idx]
    info = years[ly]
    # 必须在下一年春节前；最后一年无下一年数据时按 13 个月上限估计
    if ly < tbl["last"]:
        nxt = years[ly + 1]["cny"]
    else:
        total_days = sum(days for _, days in info["months"])
        nxt = info["cny"] + timedelta(days=total_days)
        if target >= nxt:
            raise ValueError("无法把 %04d-%02d-%02d 换成农历（晚于 %d 年正月初一前）" % (
                y, m, d, tbl["last"] + 1))
    offset = (target - info["cny"]).days
    for num, days in info["months"]:
        if offset < days:
            return ly, abs(num), offset + 1, num < 0
        offset -= days
    raise ValueError("无法把 %04d-%02d-%02d 换成农历（内部数据错误）" % (y, m, d))


def lunar_to_solar(ly, lm, ld, leap=False):
    """农历日 -> 公历 date。闰月必须 leap=True。"""
    tbl = _load()
    years = tbl["years"]
    if ly not in years:
        raise ValueError("找不到农历 %d 年（支持 %d-%d）" % (ly, tbl["first"], tbl["last"]))
    info = years[ly]
    target_num = -lm if leap else lm
    if leap and info["leap"] != lm:
        raise ValueError("农历 %d年没有闰%s" % (ly, LUNAR_MONTH_NAMES.get(lm, str(lm) + "月")))
    if lm < 1 or lm > 12:
        raise ValueError("农历月份须为 1-12")
    acc = 0
    found = None
    for num, days in info["months"]:
        if num == target_num:
            found = (acc, days)
            break
        acc += days
    if found is None:
        if leap:
            raise ValueError("农历 %d年没有闰%s" % (ly, LUNAR_MONTH_NAMES.get(lm, str(lm) + "月")))
        raise ValueError("找不到农历 %d年%s" % (ly, LUNAR_MONTH_NAMES.get(lm, str(lm) + "月")))
    start_offset, days = found
    if ld < 1 or ld > days:
        raise ValueError("农历 %d年%s%s只有 %d 天" % (
            ly, "闰" if leap else "", LUNAR_MONTH_NAMES.get(lm, str(lm) + "月"), days))
    return info["cny"] + timedelta(days=start_offset + ld - 1)


def format_lunar(ly, lm, ld, leap):
    return "%d年%s%s%s" % (
        ly, "闰" if leap else "", LUNAR_MONTH_NAMES.get(lm, str(lm) + "月"),
        LUNAR_DAY_NAMES.get(ld, str(ld)))


def year_leap_month(ly):
    tbl = _load()
    return tbl["years"][ly]["leap"] if ly in tbl["years"] else 0
