# -*- coding: utf-8 -*-
"""文墨天机风格树状文本（融合自 bazi-ziwei-skills 的 dump-text.ts）。

把 sanming.py 的排盘结果（含 bazi.enrich 算法补层）转成带 │ ├ └ 的树状纯文本，
便于阅读、存档、或整段粘贴给 AI。只做排版，不新增任何推断。
"""
from __future__ import annotations

try:
    from . import bazi_enrich as be
except ImportError:  # pragma: no cover
    import bazi_enrich as be  # type: ignore

PILLAR_ORDER = ("年", "月", "日", "时")
SIHUA_ORDER = ("禄", "权", "科", "忌")


def _solar_text(bz: dict) -> str:
    inp = (bz or {}).get("input") or {}
    s = inp.get("solar") or ""
    return s if s else "—"


def _sizhu_line(bz: dict) -> str:
    pp = (bz or {}).get("pillars") or {}
    parts = []
    for k in ("year", "month", "day", "hour"):
        p = pp.get(k)
        if p and p.get("gan"):
            parts.append(p["gan"] + p["zhi"])
        else:
            parts.append("未知")
    return " ".join(parts)


_CN_NUM = "一二三四五六七八九十"


def _cn_month(m: int) -> str:
    return {1: "正", 11: "冬", 12: "腊"}.get(m, _CN_NUM[m - 1] if 1 <= m <= 10 else str(m))


def _cn_day(d: int) -> str:
    if not 1 <= d <= 30:
        return "—"
    if d <= 10:
        return "初" + _CN_NUM[d - 1]
    if d < 20:
        return "十" + _CN_NUM[d - 11]
    if d == 20:
        return "二十"
    if d < 30:
        return "廿" + _CN_NUM[d - 21]
    return "三十"


def _fmt_lunar(lunar: dict) -> str:
    try:
        y = lunar.get("lunar_year", "—")
        m = int(lunar.get("lunar_month") or 0)
        d = int(lunar.get("lunar_day") or 0)
        leap = "闰" if lunar.get("is_leap") else ""
        return "%s年%s%s月%s" % (y, leap, _cn_month(m), _cn_day(d))
    except Exception:  # noqa: BLE001
        return "—"


def _fmt_star(star: dict) -> str:
    name = star.get("name") or ""
    bits = []
    if star.get("brightness"):
        bits.append(star["brightness"])
    if star.get("sihua"):
        bits.append("生年" + star["sihua"])
    return name + ("(" + "·".join(bits) + ")" if bits else "")


def dump_ziwei(zw: dict, bz: dict, meta: dict) -> list[str]:
    lines = ["紫微斗数命盘", "│"]
    inp = (bz or {}).get("input") or {}
    lunar = zw.get("lunar") or {}
    yb = (zw.get("year_boundary") or {})
    year_gan = (yb.get("year_ganzhi") or "")[:1]
    yy = ("阳" if year_gan and be.GAN.index(year_gan) % 2 == 0 else "阴") if year_gan else ""
    sex = inp.get("sex") or ("男" if (zw.get("birth") or {}).get("gender") == "male" else "女")
    ming = zw.get("ming_gong") or {}
    shen = zw.get("shen_gong") or {}
    ju = zw.get("wuxing_ju") or {}

    lines.append("├基本信息")
    lines.append("│ ├性别 : %s" % sex)
    lines.append("│ ├阳历 : %s" % _solar_text(bz))
    if lunar.get("lunar_month") is not None:
        lines.append("│ ├农历 : %s %s时" % (_fmt_lunar(lunar), zw.get("lunar_hour_name") or (
            "子丑寅卯辰巳午未申酉戌亥"[(int(lunar.get("hour_index") or 0)) % 12])))
    lines.append("│ ├节气四柱 : %s" % _sizhu_line(bz))
    lines.append("│ ├阴阳 : %s%s" % (yy, sex))
    lines.append("│ ├五行局 : %s" % (ju.get("name") or "—"))
    lines.append("│ ├来因宫 : %s" % ((zw.get("laiyin_gong") or {}).get("palace") or "—"))
    if zw.get("ming_zhu") or zw.get("shen_zhu"):
        lines.append("│ ├命主/身主 : %s / %s" % (zw.get("ming_zhu") or "—", zw.get("shen_zhu") or "—"))
    lines.append("│ └命宫=%s  身宫=%s%s" % (
        ming.get("branch") or "—", shen.get("branch") or "—",
        ("（" + shen["palace"] + "）") if shen.get("palace") else ""))
    lines.append("│")

    table = zw.get("sihua_table") or {}
    if table:
        lines.append("├生年四化")
        lines.append("│ └" + " · ".join(
            "%s化%s" % (table.get(h, "—"), h) for h in SIHUA_ORDER if table.get(h)))
        lines.append("│")

    lines.append("├命盘十二宫")
    palaces = zw.get("palaces") or []
    for idx, p in enumerate(palaces):
        is_last = idx == len(palaces) - 1
        pre = "│ └" if is_last else "│ ├"
        sub = "│   " if is_last else "│ │ "
        marks = []
        if p.get("is_ming"):
            marks.append("[命]")
        if p.get("is_body"):
            marks.append("[身]")
        if p.get("is_current_daxian"):
            marks.append("[当前大限]")
        lines.append("%s%s[%s]%s" % (pre, p.get("name") or "—", p.get("ganzhi") or "—", "".join(marks)))
        stars = p.get("stars") or []
        main = [s for s in stars if s.get("kind") == "main"]
        lucky = [s for s in stars if s.get("kind") == "lucky"]
        sha = [s for s in stars if s.get("kind") == "sha"]
        adj = [s for s in stars if s.get("kind") == "adjective"]
        lines.append(sub + "├主星 : " + ("·".join(_fmt_star(s) for s in main) if main else "无主星"))
        if lucky:
            lines.append(sub + "├辅星 : " + "·".join(_fmt_star(s) for s in lucky))
        if sha:
            lines.append(sub + "├煞星 : " + "·".join(_fmt_star(s) for s in sha))
        if adj:
            lines.append(sub + "├杂曜 : " + "·".join(s.get("name") or "" for s in adj))
        dx = p.get("daxian") or []
        if len(dx) == 2:
            lines.append(sub + "├大限 : %s-%s虚岁%s" % (
                dx[0], dx[1], " ★当前" if p.get("is_current_daxian") else ""))
        ss = [f for f in (p.get("self_sihua") or []) if f]
        if ss:
            lines.append(sub + "├自化 : " + "·".join(str(x) for x in ss))
        xx = p.get("xiaoxian_ages") or []
        if xx:
            lines.append(sub + "└小限 : " + "·".join(str(a) for a in xx[:6]) + "虚岁")
        if not is_last:
            lines.append("│ │")
    lines.append("│")

    cur = zw.get("current") or {}
    dxc = cur.get("current_daxian") or {}
    ln = cur.get("liunian") or {}
    if dxc or ln:
        lines.append("├当前运限")
        if dxc:
            lines.append("│ ├当前大限 : %s（%s）%s岁" % (
                dxc.get("palace") or "—", dxc.get("ganzhi") or "—", dxc.get("age", "—")))
        if ln:
            lines.append("│ ├流年 : %s %s，流年命宫落%s（%s）" % (
                ln.get("year", "—"), ln.get("ganzhi") or "—",
                ln.get("minggong_palace") or "—", ln.get("minggong_branch") or "—"))
            lsh = ln.get("sihua") or {}
            if lsh:
                lines.append("│ │ └流年四化 : " + " · ".join(
                    "%s化%s" % ((lsh.get(h) or {}).get("star", "—"), h)
                    for h in SIHUA_ORDER if lsh.get(h)))
        lines.append("│")

    patterns = zw.get("patterns") or []
    if patterns:
        lines.append("├结构提示")
        for i, pat in enumerate(patterns):
            last = i == len(patterns) - 1
            lines.append("│ %s%s [%s]" % ("└" if last else "├", pat.get("name") or "—", pat.get("status") or ""))
            for ev in pat.get("evidence") or []:
                lines.append("│ %s └ %s" % (" " if last else "│", ev))
            if pat.get("note"):
                lines.append("│ %s   %s" % (" " if last else "│", pat.get("note")))
        lines.append("│")

    return lines


def dump_bazi(bz: dict, meta: dict | None = None) -> list[str]:
    lines = ["八字命盘", "│"]
    pp = bz.get("pillars") or {}
    en = bz.get("enrich") or {}
    day_gan = (pp.get("day") or {}).get("gan") or ""

    def cang_str(zhi: str) -> str:
        rows = be.ZHI_CANG_GAN.get(zhi) or []
        parts = []
        for g, role in rows:
            ss = be.get_shishen(day_gan, g) if day_gan else ""
            parts.append("%s(%s%s)" % (g, ss, ("" if role == "本气" else "·" + role)))
        return " ".join(parts) if parts else "—"

    lines.append("├四柱")
    keys = (("year", "年"), ("month", "月"), ("day", "日"), ("hour", "时"))
    for i, (key, label) in enumerate(keys):
        is_last = i == 3
        pre = "│ └" if is_last else "│ ├"
        sub = "│   " if is_last else "│ │ "
        p = pp.get(key)
        if not p or not p.get("gan"):
            lines.append("%s%s柱 : 未知" % (pre, label))
            if not is_last:
                lines.append("│ │")
            continue
        tag = "[日主]" if key == "day" else "[%s]" % (p.get("shishen") or "—")
        lines.append("%s%s柱 : %s%s %s" % (pre, label, p["gan"], p["zhi"], tag))
        lines.append(sub + "├藏干 : " + cang_str(p["zhi"]))
        xy = (en.get("xingyun") or {}).get(label)
        zz = (en.get("zizuo") or {}).get(label)
        ny = (en.get("nayin") or {}).get(label)
        lines.append(sub + "├星运 : %s" % (xy or "—"))
        lines.append(sub + "├自坐 : %s" % (zz or "—"))
        lines.append(sub + "└纳音 : %s" % (ny or "—"))
        if not is_last:
            lines.append("│ │")
    lines.append("│")

    dayun = bz.get("dayun") or {}
    timeline = dayun.get("timeline") or []
    if timeline:
        lines.append("├大运 (起运 %s)" % (dayun.get("qiyun") or "—"))
        shown = [t for t in timeline if t.get("seq") != "起运前"][:10]
        for i, t in enumerate(shown):
            last = i == len(shown) - 1
            gz = t.get("ganzhi") or ""
            # 地支十神按藏干本气论
            zhi_ss = ""
            if len(gz) >= 2 and day_gan and gz[1] in be.ZHI_CANG_GAN:
                zhi_ss = be.get_shishen(day_gan, be.ZHI_CANG_GAN[gz[1]][0][0])
            tag = " (%s/%s)" % (be.get_shishen(day_gan, gz[0]), zhi_ss) if len(gz) >= 2 and day_gan else ""
            lines.append("│ %s%s  %s  %s%s%s" % (
                "└" if last else "├", t.get("approx_years") or "—", gz, t.get("ages") or "—",
                tag, "  ★当前" if t.get("is_current") else ""))
        lines.append("│")

    ln = bz.get("liunian") or {}
    if ln:
        lines.append("├分析流年")
        lines.append("│ └%s %s" % (ln.get("analysis_year", "—"), ln.get("ganzhi") or "—"))
        lines.append("│")

    if en.get("available"):
        lines.append("├算法补层")
        gj = en.get("geju") or {}
        lines.append("│ ├格局 : %s  (置信度: %s)" % (gj.get("primary", "—"), gj.get("confidence", "—")))
        if gj.get("basis"):
            lines.append("│ │ └依据 : " + gj["basis"])
        for n in gj.get("notes") or []:
            lines.append("│ │ └备注 : " + n)
        ws = en.get("wangshuai") or {}
        bd = ws.get("breakdown") or {}
        lines.append("│ ├旺衰 : %s  (score=%s, 置信度: %s)" % (
            ws.get("verdict", "—"), ws.get("score", "—"), ws.get("confidence", "—")))
        lines.append("│ │ └四维 : 得令%+g 长生%+g 得地%+g 得势%+g" % (
            bd.get("deling", 0) or 0, bd.get("changsheng", 0) or 0,
            bd.get("dedi", 0) or 0, bd.get("deshi", 0) or 0))
        if en.get("tiaohou"):
            lines.append("│ ├调候用神 : " + "、".join(en["tiaohou"]))
        wx = en.get("wuxing_wangxiang") or {}
        if wx:
            lines.append("│ ├五行旺相 : " + " ".join("%s%s" % (k, wx.get(k, "—")) for k in be.WX_LIST))
        st = en.get("wuxing_stats") or {}
        if st:
            lines.append("│ ├五行统计(surface) : " + " ".join(
                "%s%s" % (k, st.get("surface", {}).get(k, 0)) for k in be.WX_LIST))
            lines.append("│ ├五行统计(含藏干) : " + " ".join(
                "%s%s" % (k, st.get("with_canggan", {}).get(k, 0)) for k in be.WX_LIST))
        gr = en.get("gan_relations") or []
        if gr:
            lines.append("│ ├天干关系")
            for i, r in enumerate(gr):
                lines.append("│ │ %s%s : %s  (%s柱)%s" % (
                    "└" if i == len(gr) - 1 else "├", r.get("type", ""),
                    "".join(r.get("gans") or []), "-".join(r.get("pillars") or []),
                    ("  " + r["detail"]) if r.get("detail") else ""))
        zr = en.get("zhi_relations") or []
        if zr:
            lines.append("│ ├地支关系")
            for i, r in enumerate(zr):
                lines.append("│ │ %s%s : %s  (%s柱)%s" % (
                    "└" if i == len(zr) - 1 else "├", r.get("type", ""),
                    "".join(r.get("zhi") or []), "-".join(r.get("pillars") or []),
                    ("  " + r["detail"]) if r.get("detail") else ""))
        pv = en.get("pillar_verdicts") or []
        if pv:
            lines.append("│ └整柱判定")
            for i, p in enumerate(pv):
                lines.append("│   %s%s柱 %s%s : %s" % (
                    "└" if i == len(pv) - 1 else "├", p.get("pillar", ""),
                    p.get("gan", ""), p.get("zhi", ""), p.get("verdict", "")))
        if en.get("note"):
            lines.append("│   备注 : " + en["note"])
        lines.append("│")

    warn = list(dict.fromkeys(list((bz.get("warnings") or [])) + list((meta or {}).get("warnings") or [])))
    if warn:
        lines.append("├口径与警告")
        for i, w in enumerate(warn):
            lines.append("│ %s%s" % ("└" if i == len(warn) - 1 else "├", w))
        lines.append("│")

    ver = (meta or {}).get("version") or "—"
    lines.append(
        "└[备注: 本盘由 三命合参 sanming-hecan v" + str(ver)
        + " 生成 — 子平排盘引擎 + 算法补层（enrichBazi 移植）；紫微斗数为安星引擎输出，非 LLM 排盘]")
    return lines


def format_tree_text(chart: dict) -> str:
    """chart 为 sanming.py all --format json 的输出对象。"""
    meta = chart.get("meta") or {}
    bz = chart.get("bazi") or {}
    zw = chart.get("ziwei")
    lines: list[str] = []
    if zw:
        lines.extend(dump_ziwei(zw, bz, meta))
        lines.append("")
    lines.extend(dump_bazi(bz, meta))
    return "\n".join(lines) + "\n"
