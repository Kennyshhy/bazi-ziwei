# -*- coding: utf-8 -*-
"""八字事实层：在 bazi_core 排盘结果上追加客观关系与结构化字段。

除了事实标注（五行计数、藏干根气、刑冲合害、大运时间轴等），
还挂载 bazi_enrich 的「算法补层」（格局 / 旺衰评分 / 调候用神 / 五行统计 /
干支关系含拱合拱会暗合 / 整柱 / 自坐）—— 这些是通行子平口径的参考信号，
不代替命理师综合判断；view["enrich"] 仅作补层输出，不改变事实层字段。
"""
from __future__ import annotations

from datetime import datetime

try:
    from . import bazi_core as bc
    from . import bazi_enrich as be
except ImportError:  # pragma: no cover
    import bazi_core as bc  # type: ignore
    import bazi_enrich as be  # type: ignore

GAN = bc.GAN
ZHI = bc.ZHI
GAN_WX = dict(zip(GAN, "木木火火土土金金水水"))
ZHI_WX = {"子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
          "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水"}
SHENG = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
KE = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
WX_LIST = ["木", "火", "土", "金", "水"]

LIUHE = {frozenset(p): v for p, v in [
    (("子", "丑"), "土"), (("寅", "亥"), "木"), (("卯", "戌"), "火"),
    (("辰", "酉"), "金"), (("巳", "申"), "水"), (("午", "未"), "土/火")]}
LIUCHONG = [frozenset(p) for p in [("子", "午"), ("丑", "未"), ("寅", "申"),
                                  ("卯", "酉"), ("辰", "戌"), ("巳", "亥")]]
LIUHAI = [frozenset(p) for p in [("子", "未"), ("丑", "午"), ("寅", "巳"),
                                 ("卯", "辰"), ("申", "亥"), ("酉", "戌")]]
# 三刑：寅巳申、丑戌未、子卯；自刑：辰午酉亥
SANXING = [set(("寅", "巳", "申")), set(("丑", "戌", "未"))]
SELF_XING = set("辰午酉亥")
SANHE = [("申", "子", "辰", "水"), ("亥", "卯", "未", "木"),
         ("寅", "午", "戌", "火"), ("巳", "酉", "丑", "金")]
SANHUI = [("寅", "卯", "辰", "木"), ("巳", "午", "未", "火"),
          ("申", "酉", "戌", "金"), ("亥", "子", "丑", "水")]
GAN_HE = {"甲": "己", "己": "甲", "乙": "庚", "庚": "乙", "丙": "辛", "辛": "丙",
          "丁": "壬", "壬": "丁", "戊": "癸", "癸": "戊"}
GAN_CHONG = {frozenset(p) for p in [("甲", "庚"), ("乙", "辛"), ("丙", "壬"), ("丁", "癸")]}
# 十二月令五行旺相休囚死（《渊海子平》通行口径）
SEASON_STATE = {
    "寅": ("木", "火", "水", "金", "土"), "卯": ("木", "火", "水", "金", "土"),
    "巳": ("火", "土", "木", "水", "金"), "午": ("火", "土", "木", "水", "金"),
    "申": ("金", "水", "土", "火", "木"), "酉": ("金", "水", "土", "火", "木"),
    "亥": ("水", "木", "金", "土", "火"), "子": ("水", "木", "金", "土", "火"),
    "辰": ("土", "金", "火", "木", "水"), "戌": ("土", "金", "火", "木", "水"),
    "丑": ("土", "金", "火", "木", "水"), "未": ("土", "金", "火", "木", "水"),
}
STATE_NAMES = ["旺", "相", "休", "囚", "死"]
GAN_LABELS = ["年干", "月干", "日干", "时干"]
ZHI_LABELS = ["年支", "月支", "日支", "时支"]


def _elem_state(month_zhi, elem):
    order = SEASON_STATE[month_zhi]
    return STATE_NAMES[order.index(elem)] if elem in order else "未知"


def _pair_relations(branches):
    """branches: [(label, zhi)] -> list of dicts for 六合/六冲/六害/刑."""
    out = []
    n = len(branches)
    for i in range(n):
        for j in range(i + 1, n):
            l1, z1 = branches[i]
            l2, z2 = branches[j]
            pair = frozenset((z1, z2))
            if z1 == z2:
                if z1 in SELF_XING:
                    out.append({"type": "自刑", "pair": [l1, l2], "chars": [z1, z2], "note": "辰午酉亥自刑"})
                continue
            if pair in LIUHE:
                out.append({"type": "六合", "pair": [l1, l2], "chars": [z1, z2], "element": LIUHE[pair]})
            if pair in LIUCHONG:
                out.append({"type": "六冲", "pair": [l1, l2], "chars": [z1, z2]})
            if pair in LIUHAI:
                out.append({"type": "六害", "pair": [l1, l2], "chars": [z1, z2]})
            if {z1, z2} == {"子", "卯"}:
                out.append({"type": "相刑（无礼之刑）", "pair": [l1, l2], "chars": [z1, z2]})
            for tri in SANXING:
                if z1 in tri and z2 in tri:
                    out.append({"type": "相刑（待三字全）", "pair": [l1, l2], "chars": [z1, z2]})
    # 三合/三会（三字全）
    zset = {z for _, z in branches}
    for a, b, c, el in SANHE:
        if {a, b, c} <= zset:
            labs = [l for l, z in branches if z in (a, b, c)]
            out.append({"type": "三合局", "chars": [a, b, c], "element": el, "positions": labs})
    for a, b, c, el in SANHUI:
        if {a, b, c} <= zset:
            labs = [l for l, z in branches if z in (a, b, c)]
            out.append({"type": "三会局", "chars": [a, b, c], "element": el, "positions": labs})
    # 半合（两支同属一三合局且非中神单独）：仅作提示
    for a, b, c, el in SANHE:
        for pair in [(a, c), (a, b), (b, c)]:
            if set(pair) <= zset and not {a, b, c} <= zset:
                labs = [l for l, z in branches if z in pair]
                out.append({"type": "半合（两支）", "chars": list(pair), "element": el,
                            "positions": labs, "note": "缺一字，不作三合全局论"})
    return out


def _stem_relations(stems):
    out = []
    n = len(stems)
    for i in range(n):
        for j in range(i + 1, n):
            l1, g1 = stems[i]
            l2, g2 = stems[j]
            if g1 == "—" or g2 == "—":
                continue
            if GAN_HE.get(g1) == g2:
                el = {"甲": "土", "乙": "金", "丙": "水", "丁": "木", "戊": "火"}.get(g1, "")
                out.append({"type": "天干五合", "pair": [l1, l2], "chars": [g1, g2],
                            "hua_element": el, "note": "合而能否化气须看月令与地支；合绊亦需考虑"})
            if frozenset((g1, g2)) in GAN_CHONG:
                out.append({"type": "天干相冲", "pair": [l1, l2], "chars": [g1, g2]})
    return out


def _add_months(year, month, add_years, add_months):
    total = (year * 12 + (month - 1)) + add_years * 12 + add_months
    return total // 12, total % 12 + 1


def build_bazi_view(result, analysis_year, analysis_month=7):
    """result 为 bazi_core.compute 的返回值。"""
    p = result["pillars"]
    y_gan, y_zhi = p["year"][0], p["year"][1]
    m_gan, m_zhi = p["month"][0], p["month"][1]
    d_gan, d_zhi = p["day"][0], p["day"][1]
    hour_known = p["hour"][0] != "未知"
    h_gan, h_zhi = (p["hour"][0], p["hour"][1]) if hour_known else (None, None)
    stems = [(GAN_LABELS[0], y_gan), (GAN_LABELS[1], m_gan), (GAN_LABELS[2], d_gan)]
    branches = [(ZHI_LABELS[0], y_zhi), (ZHI_LABELS[1], m_zhi), (ZHI_LABELS[2], d_zhi)]
    if hour_known:
        stems.append((GAN_LABELS[3], h_gan))
        branches.append((ZHI_LABELS[3], h_zhi))

    dm_elem = GAN_WX[d_gan]
    dm_yinyang = "阳" if GAN.index(d_gan) % 2 == 0 else "阴"
    # 五行计数：天干 + 地支本气
    counts = {w: 0 for w in WX_LIST}
    for _, g in stems:
        counts[GAN_WX[g]] += 1
    for _, z in branches:
        counts[ZHI_WX[z]] += 1
    # 藏干出现的五行（不计旺衰权重，只标“有根/无根”）
    hidden = []
    for lab, z in branches:
        for g, wx in bc.CANGGAN[z]:
            hidden.append({"position": lab, "branch": z, "stem": g, "element": wx,
                           "role": "本气" if g == bc.CANGGAN[z][0][0] else "中余气"})
    roots_same = sorted({h["position"] for h in hidden if h["element"] == dm_elem})
    roots_resource = sorted({h["position"] for h in hidden if h["element"] == next(k for k, v in SHENG.items() if v == dm_elem)})
    same_or_resource_stems = []
    resource_elem = next(k for k, v in SHENG.items() if v == dm_elem)
    for lab, g in stems:
        if lab == "日干":
            continue
        el = GAN_WX[g]
        if el == dm_elem or el == resource_elem:
            same_or_resource_stems.append({"position": lab, "stem": g, "element": el})
    # 月令旺相休囚死
    month_state = {w: _elem_state(m_zhi, w) for w in WX_LIST}

    relations = {
        "branch_pairs": _pair_relations(branches),
        "stem_pairs": _stem_relations(stems),
    }
    # 空亡
    kw = bc.kongwang_zhi(d_gan, d_zhi)
    kongwang_hits = [lab for lab, z in branches if z in kw]

    # 大运时间轴（近似交运年：出生年 + 起运岁数；未按具体交运日精细校准）
    birth_year = result["birth_dt"].year
    qy, qm = result["qiyun_years"], result["qiyun_months"]
    start_y, start_m = _add_months(birth_year, result["birth_dt"].month, qy, qm)
    timeline = []
    for seq, ages, gz in result["dayun_rows"]:
        if seq == "起运前":
            timeline.append({"seq": seq, "ages": ages, "ganzhi": gz, "approx_years": "—",
                             "approx_range": "—",
                             "is_current": False})
            continue
        idx = int(seq) - 1
        sy, sm = _add_months(start_y, start_m, idx * 10, 0)
        ny, nm = _add_months(start_y, start_m, (idx + 1) * 10, 0)
        ey, em = _add_months(ny, nm, 0, -1)
        cur = (analysis_year, analysis_month) >= (sy, sm) and (analysis_year, analysis_month) <= (ey, em)
        timeline.append({"seq": seq, "ages": ages, "ganzhi": gz,
                         "approx_years": "%d-%d" % (sy, ey),
                         "approx_range": "%04d-%02d 至 %04d-%02d" % (sy, sm, ey, em),
                         "is_current": cur})
    current_dx = next((t for t in timeline if t["is_current"]), None)

    # 分析年流年与原局/大运关系
    ln_gan, ln_zhi = bc.gz_from_index(bc.year_gz_index(analysis_year))
    ln_branch_rels = []
    for lab, z in branches:
        pair = frozenset((ln_zhi, z))
        if z == ln_zhi:
            rel = "伏吟（同支）"
        elif pair in LIUHE:
            rel = "六合"
        elif pair in LIUCHONG:
            rel = "六冲（岁破）"
        elif pair in LIUHAI:
            rel = "六害"
        elif {ln_zhi, z} == {"子", "卯"} or (ln_zhi in "寅巳申" and z in "寅巳申") or (ln_zhi in "丑戌未" and z in "丑戌未"):
            rel = "相刑"
        elif z in SELF_XING and ln_zhi == z:
            rel = "自刑"
        else:
            rel = None
        if rel:
            ln_branch_rels.append({"with": lab, "branch": z, "relation": rel})
    ln_stem_rels = []
    for lab, g in stems:
        if GAN_HE.get(ln_gan) == g:
            ln_stem_rels.append({"with": lab, "stem": g, "relation": "天干五合"})
        elif frozenset((ln_gan, g)) in GAN_CHONG:
            ln_stem_rels.append({"with": lab, "stem": g, "relation": "天干相冲"})
    dx_rels = None
    if current_dx and current_dx.get("ganzhi") and len(current_dx["ganzhi"]) == 2:
        dxg, dxz = current_dx["ganzhi"][0], current_dx["ganzhi"][1]
        rels = []
        if GAN_HE.get(ln_gan) == dxg:
            rels.append("流年干与大运干五合")
        if frozenset((ln_gan, dxg)) in GAN_CHONG:
            rels.append("流年干与大运干相冲")
        if frozenset((ln_zhi, dxz)) in LIUCHONG:
            rels.append("流年支冲大运支")
        if frozenset((ln_zhi, dxz)) in LIUHE:
            rels.append("流年支合大运支")
        dx_rels = rels

    view = {
        "system": "四柱八字（子平定气定朔，北京时间）",
        "input": {
            "solar": result["solar_text"], "lunar": result["lunar_text"],
            "shichen": result["shichen_text"], "sex": result["sex"], "place": result["place"],
            "zishi_rule": result["zishi"], "hour_unknown": result["hour_unknown"],
        },
        "pillars": {
            "year": {"gan": y_gan, "zhi": y_zhi, "shishen": p["year"][2], "canggan": p["year"][3]},
            "month": {"gan": m_gan, "zhi": m_zhi, "shishen": p["month"][2], "canggan": p["month"][3]},
            "day": {"gan": d_gan, "zhi": d_zhi, "shishen": "日主", "canggan": p["day"][3]},
            "hour": ({"gan": h_gan, "zhi": h_zhi, "shishen": p["hour"][2], "canggan": p["hour"][3]}
                     if hour_known else None),
        },
        "day_master": {
            "gan": d_gan, "element": dm_elem, "yin_yang": dm_yinyang,
            "month_command": m_zhi, "month_command_element": ZHI_WX[m_zhi],
            "month_state": month_state,
            "month_state_of_self": month_state[dm_elem],
            "roots_same_element": roots_same,
            "roots_resource_element": roots_resource,
            "same_or_resource_other_stems": same_or_resource_stems,
            "note": "以上只是得令、得地、得势的客观信号，不等于旺衰结论；须综合月令权重、透干、刑冲合会、从格与调候。",
        },
        "wuxing": {"visible_counts": counts, "hidden_stems": hidden},
        "relations": relations,
        "kongwang": {"branches": list(kw), "hits": kongwang_hits},
        "shensha": result["shensha_lines"],
        "warnings": result["warnings"],
        "dayun": {
            "direction": "顺排" if result["forward"] else "逆排",
            "qiyun": result["qiyun_text"],
            "timeline": timeline, "current_approx": current_dx,
            "note": "岁数为周岁口径（3日折1年，余日折月）；公历年份为近似交运年，精确交运日须按节气时刻核对。",
        },
        "liunian": {
            "analysis_year": analysis_year, "ganzhi": ln_gan + ln_zhi,
            "branch_relations_with_natal": ln_branch_rels,
            "stem_relations_with_natal": ln_stem_rels,
            "relations_with_current_dayun": dx_rels,
            "all_years_to_analysis": [{"year": y, "ganzhi": bc.liunian_gz(y)}
                                      for y in result["liunian_years"]],
        },
        "dayun_rows": result["dayun_rows"],
        "deceased_year": result.get("deceased_year"),
    }
    # 算法补层（融合自 bazi-ziwei-skills 的 enrichBazi）：
    # 格局 / 旺衰评分 / 调候用神 / 五行统计 / 天干关系 / 地支关系（含拱合拱会暗合）/ 整柱 / 自坐
    si_zhu = {
        "年": {"gan": y_gan, "zhi": y_zhi},
        "月": {"gan": m_gan, "zhi": m_zhi},
        "日": {"gan": d_gan, "zhi": d_zhi},
        "时": ({"gan": h_gan, "zhi": h_zhi} if hour_known else None),
    }
    view["enrich"] = be.enrich_bazi(si_zhu)
    return view


def format_bazi_text(view):
    out = ["【四柱八字】"]
    inp = view["input"]
    out.append("阳历：%s；农历：%s；时辰：%s；性别：%s；子时口径：%s%s" % (
        inp["solar"], inp["lunar"], inp["shichen"], inp["sex"], inp["zishi_rule"],
        ("；出生地：" + inp["place"]) if inp["place"] else ""))
    pp = view["pillars"]
    def gz(p):
        if not p:
            return "未知"
        if isinstance(p, dict):
            return p["gan"] + p["zhi"]
        return p[0] + p[1]
    out.append("四柱：年 %s｜月 %s｜日 %s｜时 %s" % (
        gz(pp["year"]), gz(pp["month"]), gz(pp["day"]), gz(pp["hour"])))
    out.append("天干十神：年 %s｜月 %s｜日 日主｜时 %s" % (
        pp["year"]["shishen"], pp["month"]["shishen"], pp["hour"]["shishen"] if pp["hour"] else "未知"))
    out.append("地支藏干：年 %s｜月 %s｜日 %s｜时 %s" % (
        pp["year"]["canggan"], pp["month"]["canggan"], pp["day"]["canggan"],
        pp["hour"]["canggan"] if pp["hour"] else "未知"))
    dm = view["day_master"]
    out.append("日主：%s（%s%s）；月令%s，日主在月令的五行气数为「%s」（仅旺相休囚死之气数，非人事吉凶）；同五行根气：%s；印星根气：%s；他干同类/印：%s" % (
        dm["gan"], dm["yin_yang"], dm["element"], dm["month_command"], dm["month_state_of_self"],
        "、".join(dm["roots_same_element"]) or "无",
        "、".join(dm["roots_resource_element"]) or "无",
        ("、".join("%s%s" % (x["position"], x["stem"]) for x in dm["same_or_resource_other_stems"]) or "无")))
    out.append("明现五行计数（天干+地支本气）：" + "、".join("%s%d" % (k, v) for k, v in view["wuxing"]["visible_counts"].items()))
    rels = view["relations"]
    if rels["branch_pairs"]:
        parts = []
        for rel in rels["branch_pairs"]:
            loc = rel.get("positions") or rel.get("pair") or []
            el = rel.get("element")
            txt = "%s %s" % (rel["type"], "".join(rel["chars"]))
            if el:
                txt += "[%s]" % el
            if loc:
                txt += "（%s）" % "、".join(loc)
            parts.append(txt)
        out.append("地支关系：" + "；".join(parts))
    else:
        out.append("地支关系：原局未见六合、六冲、六害、刑、三合、三会")
    if rels["stem_pairs"]:
        out.append("天干关系：" + "；".join("%s %s（%s）" % (r["type"], "".join(r["chars"]), "、".join(r["pair"])) for r in rels["stem_pairs"]))
    kw = view["kongwang"]
    out.append("日柱旬空：%s；原局空亡落：%s" % ("、".join(kw["branches"]), "、".join(kw["hits"]) or "无"))
    dy = view["dayun"]
    out.append("大运：%s；起运：%s（周岁口径）" % (dy["direction"], dy["qiyun"]))
    out.append("大运时间轴（近似公历年）：" + "；".join(
        "%s %s %s%s" % (t["seq"], t["ganzhi"], t["approx_range"],
                        "【当前】" if t["is_current"] else "") for t in dy["timeline"]))
    ln = view["liunian"]
    reltxt = []
    for r in ln["branch_relations_with_natal"]:
        reltxt.append("%s%s %s" % (r["with"], r["branch"], r["relation"]))
    for r in ln["stem_relations_with_natal"]:
        reltxt.append("%s%s %s" % (r["with"], r["stem"], r["relation"]))
    if ln["relations_with_current_dayun"]:
        reltxt.extend(ln["relations_with_current_dayun"])
    out.append("分析流年：%d %s%s" % (ln["analysis_year"], ln["ganzhi"],
                                     "；与原局/大运：" + "，".join(reltxt) if reltxt else "；与原局/大运未见显著冲合"))
    enrich_lines = be.format_enrich_lines(view.get("enrich") or {})
    if enrich_lines:
        out.extend(enrich_lines)
    if view["shensha"]:
        out.append("神煞（脚本口径，辅助参考）：")
        out.extend(view["shensha"])
    if view["warnings"]:
        out.append("警告：" + "；".join(w.rstrip("。") for w in view["warnings"]))
    return "\n".join(out)
