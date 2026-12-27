# -*- coding: utf-8 -*-
"""三命合参 · 单文件水墨海报渲染（纯 Python 标准库，无外链资源）。

三张海报（融合自 bazi-ziwei-skills 的 UI-DESIGN / ziwei-mockup / report-zonghe-poster）：
- bazi   八字四柱盘（模板 B：四柱 / 大运带 / 流年带 / 算法补层 / 神煞）
- ziwei  紫微斗数 4×4 十二宫盘（命宫朱砂框、身宫角标、四化染色、中宫 2×2）
- zonghe 八字·紫微综合印证海报：
    * 传入 AI 输出的 poster JSON → 完整印证海报（主轴 / 结构 / 六维对账 / 冲突 / 定论 / 置信度）
    * 未传 → 本地事实版（只排版算法层事实与时间轴，不编造断语，注明“待 AI 印证”）

所有 HTML 均为单文件（CSS 内联、系统宋体栈、无脚本、无外部请求），可直接保存或打印为 PDF。
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

if getattr(sys, "frozen", False) and getattr(sys, "_MEIPASS", None):
    # PyInstaller 冻结 exe：模板与 scripts/lib 按仓库布局打在解包目录 _MEIPASS 中
    WEB_DIR = Path(sys._MEIPASS).resolve() / "web"
else:
    WEB_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = WEB_DIR / "templates"
LIB_DIR = WEB_DIR.parent / "scripts" / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))

try:
    import bazi_enrich as be  # type: ignore
except Exception:  # pragma: no cover - 仅在后端目录结构异常时降级
    be = None

GAN_WX = dict(zip("甲乙丙丁戊己庚辛壬癸", "木木火火土土金金水水"))
ZHI_WX = {"子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
          "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水"}
WX_LIST = ["木", "火", "土", "金", "水"]
WX_CLASS = {"木": "wood", "火": "fire", "土": "earth", "金": "metal", "水": "water"}
PILLAR_KEYS = (("year", "年柱", "年"), ("month", "月柱", "月"), ("day", "日柱", "日"), ("hour", "时柱", "时"))
DIM_LABELS = (("career", "事业"), ("wealth", "财运"), ("marriage", "婚恋"),
              ("children", "子女"), ("family", "六亲"), ("health", "健康"))
SIHUA_ORDER = ("禄", "权", "科", "忌")
_SIHUA_CLASS = {"禄": "hl", "权": "hq", "科": "hk", "忌": "hj"}

_TEMPLATE_CACHE: dict[str, str] = {}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------

def e(value) -> str:
    """HTML 转义。"""
    return html.escape("" if value is None else str(value), quote=True)


def _txt(value, default="—") -> str:
    if value is None:
        return default
    s = str(value).strip()
    return s if s else default


_CN_NUM = "一二三四五六七八九十"


def _cn_month(m: int) -> str:
    return {1: "正", 11: "冬", 12: "腊"}.get(m, _CN_NUM[m - 1] if 1 <= m <= 10 else str(m))


def _cn_day(d: int) -> str:
    if d <= 10:
        return "初" + _CN_NUM[d - 1]
    if d < 20:
        return "十" + _CN_NUM[d - 11]
    if d == 20:
        return "二十"
    if d < 30:
        return "廿" + _CN_NUM[d - 21]
    return "三十"


def _lunar_cn(lunar, prefix="") -> str:
    """农历日期中文串（与 tree_text._fmt_lunar 同口径）；缺字段时返回占位，不丢日。"""
    if not isinstance(lunar, dict) or not lunar:
        return "—"
    try:
        y = _txt(lunar.get("lunar_year"), "—")
        m = int(lunar.get("lunar_month") or 0)
        d = int(lunar.get("lunar_day") or 0)
    except (TypeError, ValueError):
        return "—"
    if not (1 <= m <= 12 and 1 <= d <= 30):
        return "—"
    leap = "闰" if lunar.get("is_leap") else ""
    return "%s%s年%s%s月%s" % (prefix, y, leap, _cn_month(m), _cn_day(d))


def _num(value, nd=1, default="—") -> str:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return default
    if abs(f - round(f)) < 1e-9:
        return str(int(round(f)))
    return ("%." + str(nd) + "f") % f


def _signed(value) -> str:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return "—"
    if abs(f - round(f)) < 1e-9:
        f = int(round(f))
        return ("+%d" % f) if f > 0 else str(f)
    return ("%+.1f" % f)


def _wx_of_gan(g) -> str:
    return GAN_WX.get(g or "", "")


def _wx_of_zhi(z) -> str:
    return ZHI_WX.get(z or "", "")


def _wx_span(char, element=None, cls_prefix="wx-") -> str:
    wx = element or (GAN_WX.get(char) if char in GAN_WX else ZHI_WX.get(char))
    cls = WX_CLASS.get(wx or "", "earth")
    return '<span class="%s%s">%s</span>' % (cls_prefix, cls, e(char))


def _read_template(name: str) -> str:
    if name not in _TEMPLATE_CACHE:
        _TEMPLATE_CACHE[name] = (TEMPLATE_DIR / name).read_text(encoding="utf-8")
    return _TEMPLATE_CACHE[name]


def _wrap(template_name: str, poster_css: str, title: str, body: str) -> str:
    out = _read_template(template_name)
    out = out.replace("{{title}}", e(title))
    out = out.replace("{{base_css}}", _read_template("poster-base.css"))
    out = out.replace("{{poster_css}}", _read_template(poster_css))
    if "{{ziwei_css}}" in out:
        out = out.replace("{{ziwei_css}}", _read_template("ziwei-pan.css"))
    out = out.replace("{{body}}", body)
    return out


def _bazi(chart) -> dict:
    return (chart or {}).get("bazi") or {}


def _ziwei(chart) -> dict:
    return (chart or {}).get("ziwei") or {}


def _meta(chart) -> dict:
    return (chart or {}).get("meta") or {}


def _solar_slug(chart) -> str:
    inp = _bazi(chart).get("input") or {}
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", inp.get("solar") or "")
    return "-".join(m.groups()) if m else "chart"


def _analysis_year(chart, default=0) -> int:
    bz = _bazi(chart)
    ln = bz.get("liunian") or {}
    y = ln.get("analysis_year")
    if y:
        return int(y)
    zw = _ziwei(chart)
    cur = zw.get("current") or {}
    if cur.get("analysis_year"):
        return int(cur["analysis_year"])
    return default or 0


def _ganzhi_of_year(year: int) -> str:
    return "甲乙丙丁戊己庚辛壬癸"[(year - 4) % 10] + "子丑寅卯辰巳午未申酉戌亥"[(year - 4) % 12]


# ---------------------------------------------------------------------------
# 八字：四柱 / 大运 / 流年 / 算法补层
# ---------------------------------------------------------------------------

def _canggan_html(day_gan: str, zhi: str) -> str:
    parts = []
    rows = be.ZHI_CANG_GAN.get(zhi) if be is not None else None
    if rows:
        for g, role in rows:
            ss = be.get_shishen(day_gan, g) if day_gan else ""
            role_mark = "" if role == "本气" else "<em>%s</em>" % ("中" if role == "中气" else "余")
            wx = _wx_of_gan(g)
            parts.append('<span class="cg"><span class="wx-%s">%s</span><i>%s</i>%s</span>' % (
                WX_CLASS.get(wx, "earth"), e(g), e(ss), role_mark))
    return "".join(parts) or '<span class="faint">—</span>'


def _bazi_pillar_card(day_gan: str, key: str, label: str, short: str, p: dict, enrich: dict) -> str:
    if not p or not p.get("gan"):
        return ('<div class="pillar"><div class="p-head"><span class="p-label">%s</span>'
                '<span class="p-ss faint">未知</span></div><div class="p-gz faint">— —</div>'
                '<div class="p-wx">时辰未知</div></div>') % label
    gan, zhi = p.get("gan") or "", p.get("zhi") or ""
    ss = p.get("shishen") or ("日主" if key == "day" else "—")
    gwx, zwx = _wx_of_gan(gan), _wx_of_zhi(zhi)
    xy = (enrich.get("xingyun") or {}).get(short) or "—"
    zz = (enrich.get("zizuo") or {}).get(short) or "—"
    ny = (enrich.get("nayin") or {}).get(short) or "—"
    cls = "pillar day" if key == "day" else "pillar"
    return (
        '<div class="%s">'
        '<div class="p-head"><span class="p-label">%s</span><span class="p-ss">%s</span></div>'
        '<div class="p-gz"><span class="gan wx-%s">%s</span><span class="zhi wx-%s">%s</span></div>'
        '<div class="p-wx">%s · %s</div>'
        '<dl class="p-meta">'
        '<div><dt>藏干</dt><dd>%s</dd></div>'
        '<div><dt>星运</dt><dd>%s</dd></div>'
        '<div><dt>自坐</dt><dd>%s</dd></div>'
        '<div><dt>纳音</dt><dd>%s</dd></div>'
        '</dl></div>'
    ) % (cls, label, e(ss),
         WX_CLASS.get(gwx, "earth"), e(gan), WX_CLASS.get(zwx, "earth"), e(zhi),
         e(gwx), e(zwx), _canggan_html(day_gan, zhi), e(xy), e(zz), e(ny))


def _dayun_band(bz: dict) -> str:
    day_gan = ((bz.get("pillars") or {}).get("day") or {}).get("gan") or ""
    tl = [t for t in ((bz.get("dayun") or {}).get("timeline") or []) if t.get("seq") != "起运前"]
    if not tl:
        return ""
    cur_idx = next((i for i, t in enumerate(tl) if t.get("is_current")), None)
    if len(tl) > 8:
        if cur_idx is None:
            shown = tl[:8]
            offset = 0
        else:
            offset = max(0, min(cur_idx - 3, len(tl) - 8))
            shown = tl[offset:offset + 8]
    else:
        shown = tl
        offset = 0
    items = []
    for i, t in enumerate(shown):
        gz = t.get("ganzhi") or ""
        ss_txt = ""
        if len(gz) == 2 and day_gan and be is not None:
            try:
                ss_txt = "%s/%s" % (be.get_shishen(day_gan, gz[0]),
                                    be.get_shishen(day_gan, be.ZHI_CANG_GAN[gz[1]][0][0])
                                    if gz[1] in be.ZHI_CANG_GAN else "—")
            except Exception:  # noqa: BLE001
                ss_txt = ""
        cls = "dy cur" if t.get("is_current") else "dy"
        items.append(
            '<div class="%s"><div class="dy-gz">%s</div><div class="dy-age">%s</div>'
            '<div class="dy-yr">%s</div><div class="dy-ss">%s</div></div>' % (
                cls, e(gz), e(_txt(t.get("ages"))), e(_txt(t.get("approx_years"))), e(ss_txt)))
    return ('<div class="dayun-band" style="grid-template-columns:repeat(%d,1fr)">%s</div>'
            % (len(shown), "".join(items)))


def _liunian_band(bz: dict) -> str:
    ly = (bz.get("liunian") or {})
    ay = int(ly.get("analysis_year") or 0)
    if not ay:
        return ""
    chips = []
    for y in range(ay - 5, ay + 6):
        gz = _ganzhi_of_year(y)
        cur = " cur" if y == ay else ""
        chips.append('<div class="ln%s"><span class="ln-y">%d%s</span><span class="ln-gz">%s</span></div>' % (
            cur, y, " · 分析年" if y == ay else "", e(gz)))
    return '<div class="liunian-band">%s</div>' % "".join(chips)


def _ws_bars(breakdown: dict) -> str:
    dims = (("deling", "得令"), ("changsheng", "长生"), ("dedi", "得地"), ("deshi", "得势"))
    vals = []
    for key, _ in dims:
        try:
            vals.append(float(breakdown.get(key) or 0))
        except (TypeError, ValueError):
            vals.append(0.0)
    scale = max([abs(v) for v in vals] + [1.0])
    rows = []
    for (key, label), v in zip(dims, vals):
        pct = min(50.0, abs(v) / scale * 50.0)
        cls = "pos" if v > 0 else ("neg" if v < 0 else "zero")
        rows.append(
            '<div class="ws-bar"><span class="lbl">%s</span>'
            '<div class="track"><span class="fill %s" style="width:%.1f%%"></span></div>'
            '<span class="v">%s</span></div>' % (label, cls, pct, e(_signed(v))))
    return "".join(rows)


def _wx_count_bars(surface: dict, with_cang: dict) -> str:
    allvals = []
    for src in (surface, with_cang):
        for w in WX_LIST:
            try:
                allvals.append(float(src.get(w) or 0))
            except (TypeError, ValueError):
                pass
    peak = max(allvals + [1.0])

    def row(label, src):
        bars = []
        for w in WX_LIST:
            try:
                v = float(src.get(w) or 0)
            except (TypeError, ValueError):
                v = 0.0
            h = (v / peak * 100.0) if peak else 0
            bars.append(
                '<div class="wxstat"><span class="wxval">%s</span>'
                '<span class="col bg-%s" style="height:%.0f%%"></span>'
                '<span class="wxname">%s</span></div>' % (
                    e(_num(v)), WX_CLASS.get(w, "earth"), max(2.0 if v > 0 else 0.0, h), w))
        return '<div class="wxstat-row"><span class="rl">%s</span><div class="wxstat-bars">%s</div></div>' % (
            label, "".join(bars))

    return row("明现", surface) + row("含藏干", with_cang)


_REL_TAG_CLASS = {
    "六冲": "chong", "天干相克": "chong", "天干相冲": "chong",
    "六合": "he", "三合": "he", "三会": "he", "天干合": "he",
    "六害": "hai", "相刑": "xing", "自刑": "xing", "相刑（无子之刑）": "xing",
    "拱合": "gong", "拱会": "gong", "暗合": "an",
}


def _rel_tag_class(rtype: str) -> str:
    t = rtype or ""
    if t in _REL_TAG_CLASS:
        return _REL_TAG_CLASS[t]
    for k, v in _REL_TAG_CLASS.items():
        if k in t:
            return v
    return "k"


def _gan_relations_html(en: dict) -> str:
    rows = en.get("gan_relations") or []
    if not rows:
        return '<div class="muted" style="font-size:11.5px">原局天干未见合 / 克关系</div>'
    items = []
    for r in rows:
        gans = "".join(r.get("gans") or [])
        pils = "·".join(r.get("pillars") or [])
        detail = ("<span class=\"rd\">%s</span>" % e(r.get("detail"))) if r.get("detail") else ""
        items.append(
            '<div class="rel-item"><span class="rt %s">%s</span>'
            '<span class="rg">%s</span><span class="rp">%s柱</span>%s</div>' % (
                _rel_tag_class(r.get("type")), e(r.get("type") or ""), e(gans), e(pils), detail))
    return '<div class="rel-list">%s</div>' % "".join(items)


def _zhi_relations_html(en: dict) -> str:
    rows = en.get("zhi_relations") or []
    if not rows:
        return '<div class="muted" style="font-size:11.5px">原局地支未见刑冲合害关系</div>'
    items = []
    for r in rows:
        zhi = "".join(r.get("zhi") or [])
        pils = "·".join(r.get("pillars") or [])
        detail = ("<span class=\"rd\">%s</span>" % e(r.get("detail"))) if r.get("detail") else ""
        items.append(
            '<div class="rel-item"><span class="rt %s">%s</span>'
            '<span class="rg">%s</span><span class="rp">%s柱</span>%s</div>' % (
                _rel_tag_class(r.get("type")), e(r.get("type") or ""), e(zhi), e(pils), detail))
    return '<div class="rel-list">%s</div>' % "".join(items)


def _enrich_html(en: dict, bz: dict) -> str:
    if not en.get("available"):
        return '<div class="card muted" style="font-size:11.5px">本盘未提供算法补层（如缺时辰或输入不完整）。</div>'
    geju = en.get("geju") or {}
    ws = en.get("wangshuai") or {}
    bd = ws.get("breakdown") or {}
    stats = en.get("wuxing_stats") or {}
    wx_wx = en.get("wuxing_wangxiang") or {}
    tiaohou = en.get("tiaohou") or []
    dm = (bz.get("day_master") or {})
    month_zhi = dm.get("month_command") or ""

    # 格局
    notes = "".join('<div class="mini-note">· %s</div>' % e(n) for n in (geju.get("notes") or []))
    geju_card = (
        '<div class="ecard span-4">'
        '<div class="ec-title"><span>格局</span><span class="note">置信度 %s</span></div>'
        '<div class="geju-main">%s</div>'
        '<div class="geju-basis">%s</div>%s</div>' % (
            e(_txt(geju.get("confidence"), "—")), e(_txt(geju.get("primary"), "—")),
            e(_txt(geju.get("basis"), "—")), notes))

    # 旺衰
    verdict = _txt(ws.get("verdict"), "—")
    ws_cls = "wx-water" if "弱" in verdict else ("wx-fire" if "旺" in verdict else "wx-earth")
    details = "；".join(bd.get("details") or [])
    ws_card = (
        '<div class="ecard span-4">'
        '<div class="ec-title"><span>旺衰</span><span class="note">score %s · 置信度 %s</span></div>'
        '<div class="ws-head"><span class="ws-verdict %s">%s</span></div>'
        '<div class="ws-bars">%s</div>'
        '<div class="ws-details">%s</div></div>' % (
            e(_signed(ws.get("score"))), e(_txt(ws.get("confidence"), "—")),
            ws_cls, e(verdict), _ws_bars(bd), e(details or "（无明细）")))

    # 调候
    th_html = "".join('<span class="th-char">%s</span>' % e(c) for c in tiaohou) or '<span class="faint">—</span>'
    th_card = (
        '<div class="ecard span-4">'
        '<div class="ec-title"><span>调候用神</span><span class="note">月令 × 日干 · 通行表</span></div>'
        '<div class="tiaohou">%s</div>'
        '<div class="mini-note">调候用神 = 按出生月令寒暖燥湿，对日主最需要的调济五行（参考信号，非喜用神全论）。</div></div>'
        % th_html)

    # 月令旺相
    chips = []
    for w in WX_LIST:
        chips.append('<div class="wx-chip"><b class="wx-%s">%s</b><span>%s</span></div>' % (
            WX_CLASS.get(w, "earth"), w, e(_txt(wx_wx.get(w), "—"))))
    yueling_card = (
        '<div class="ecard span-4">'
        '<div class="ec-title"><span>月令旺相休囚死</span><span class="note">月支 %s</span></div>'
        '<div class="wx-chips">%s</div></div>' % (e(month_zhi or "—"), "".join(chips)))

    # 五行统计
    surface = stats.get("surface") or {}
    with_cang = stats.get("with_canggan") or {}
    missing = stats.get("missing") or []
    strongest = stats.get("strongest") or []
    groups = stats.get("shishen_groups") or {}
    grp_txt = " · ".join("%s%d" % (_txt((v or {}).get("group"), "?"), int((v or {}).get("count") or 0))
                         for v in groups.values()) if groups else ""
    meta_line = (
        '<div class="wxstat-meta">'
        '<span>缺失五行：<b>%s</b></span>'
        '<span>最旺：<b>%s</b></span>'
        '%s</div>' % (
            e("、".join(missing) or "无"), e("、".join(strongest) or "—"),
            ('<span>十神分组（本气）：%s</span>' % e(grp_txt)) if grp_txt else ""))
    wxstat_card = (
        '<div class="ecard span-8">'
        '<div class="ec-title"><span>五行统计</span><span class="note">明现 = 天干 + 地支本气；含藏干 = 另加中余气加权</span></div>'
        '%s%s</div>' % (_wx_count_bars(surface, with_cang), meta_line))

    # 天干 / 地支关系
    gan_card = (
        '<div class="ecard span-4">'
        '<div class="ec-title"><span>天干关系</span><span class="note">合 / 克</span></div>%s</div>'
        % _gan_relations_html(en))
    zhi_card = (
        '<div class="ecard span-8">'
        '<div class="ec-title"><span>地支关系</span><span class="note">冲 / 合 / 害 / 刑 / 拱合拱会 / 暗合</span></div>%s</div>'
        % _zhi_relations_html(en))

    # 整柱
    pvs = en.get("pillar_verdicts") or []
    pv_html = "".join(
        '<div class="pv"><div class="pv-p">%s柱</div><div class="pv-gz"><span class="wx-%s">%s</span>'
        '<span class="wx-%s">%s</span></div><div class="pv-v">%s</div></div>' % (
            e(p.get("pillar") or ""), WX_CLASS.get(_wx_of_gan(p.get("gan")), "earth"), e(p.get("gan") or ""),
            WX_CLASS.get(_wx_of_zhi(p.get("zhi")), "earth"), e(p.get("zhi") or ""), e(p.get("verdict") or ""))
        for p in pvs)
    pv_card = (
        '<div class="ecard span-12">'
        '<div class="ec-title"><span>整柱判定</span><span class="note">盖头 / 截脚 / 相生 / 天地同气</span></div>'
        '<div class="pv-list">%s</div></div>' % (pv_html or '<span class="faint">—</span>'))

    return '<div class="enrich-grid">%s</div>' % "".join(
        [geju_card, ws_card, th_card, yueling_card, wxstat_card, gan_card, zhi_card, pv_card])


def _shensha_html(bz: dict) -> str:
    rows = bz.get("shensha") or []
    if not rows:
        return ""
    tags = []
    for line in rows:
        s = str(line).lstrip("- ").strip()
        parts = [p.strip() for p in s.split("—")]
        name = parts[0] if parts else s
        where = parts[1].replace("见于", "") if len(parts) > 1 else ""
        tags.append('<span class="tag">%s%s</span>' % (e(name), (" · " + e(where)) if where else ""))
    return '<div class="shensha">%s</div>' % "".join(tags)


# ---------------------------------------------------------------------------
# 海报 1：八字四柱盘
# ---------------------------------------------------------------------------

def render_bazi_poster(chart: dict) -> str:
    bz = _bazi(chart)
    meta = _meta(chart)
    inp = bz.get("input") or {}
    pp = bz.get("pillars") or {}
    en = bz.get("enrich") or {}
    day_gan = (pp.get("day") or {}).get("gan") or ""
    dm = bz.get("day_master") or {}
    ay = _analysis_year(chart)

    solar = _txt(inp.get("solar"))
    lunar = _txt(inp.get("lunar"))
    shichen = inp.get("shichen") or ""
    place = inp.get("place") or ""
    sex = _txt(inp.get("sex"))
    sub = "%s · %s %s%s｜农历 %s" % (
        e(sex), e(solar), e(shichen), (" · " + e(place)) if place else "", e(lunar))

    header = (
        '<header class="hdr">'
        '<div class="seal two">八字</div>'
        '<div class="hdr-title"><h1>八字命盘</h1><div class="hdr-sub">%s</div></div>'
        '<div class="hdr-right"><div class="brand">三命合参 · sanming-hecan</div>'
        '<div>v%s · 分析年 %s</div><div class="stamp">子平排盘 · 算法补层</div></div>'
        '</header>' % (sub, e(_txt(meta.get("version"), "—")), e(ay or "—")))

    pillars_html = "".join(_bazi_pillar_card(day_gan, key, label, short, pp.get(key) or {}, en)
                           for key, label, short in PILLAR_KEYS)

    # 日主摘要
    dm_line = (
        '<div class="wxstat-meta" style="margin-top:-4px;margin-bottom:10px">'
        '<span>日主：<b>%s（%s%s）</b></span><span>月令：<b>%s（%s）</b></span>'
        '<span>日主在月令：<b>%s</b></span><span>同五行根气：<b>%s</b></span>'
        '<span>印星根气：<b>%s</b></span></div>' % (
            e(_txt(dm.get("gan"))), e(_txt(dm.get("yin_yang"), "")), e(_txt(dm.get("element"), "")),
            e(_txt(dm.get("month_command"))), e(_txt(dm.get("month_command_element"), "")),
            e(_txt(dm.get("month_state_of_self"))),
            e("、".join(dm.get("roots_same_element") or []) or "无"),
            e("、".join(dm.get("roots_resource_element") or []) or "无")))

    # 大运 / 流年
    dayun = _dayun_band(bz)
    qiyun = (bz.get("dayun") or {}).get("qiyun") or "—"
    direction = (bz.get("dayun") or {}).get("direction") or "—"
    liunian = _liunian_band(bz)

    sec_pillars = (
        '<section class="sec"><h2 class="sec-title">四柱排盘<span class="hint">年 / 月 / 日 / 时 · 藏干按本气中气余气标注十神</span></h2>'
        '<div class="pillars">%s</div>%s</section>' % (pillars_html, dm_line))

    sec_dayun = (
        '<section class="sec"><h2 class="sec-title">大运<span class="hint">%s · 起运 %s · 周岁口径（年份为近似交运年）</span></h2>%s</section>'
        % (e(direction), e(qiyun), dayun or '<div class="card muted">本盘未提供大运</div>'))

    sec_liunian = (
        '<section class="sec"><h2 class="sec-title">流年<span class="hint">分析年前后各 5 年</span></h2>%s</section>'
        % (liunian or '<div class="card muted">本盘未提供流年</div>'))

    sec_enrich = (
        '<section class="sec"><h2 class="sec-title">算法补层 · 参考信号<span class="hint">格局 / 旺衰 / 调候 / 月令 / 五行 / 干支关系 / 整柱（融合 bazi-ziwei-skills enrichBazi）</span></h2>'
        '%s</section>' % _enrich_html(en, bz))

    # 神煞 / 空亡
    kong = bz.get("kongwang") or {}
    kw_line = '<div class="mini-note" style="margin-bottom:6px">日柱旬空：%s ｜ 原局空亡落：%s</div>' % (
        e("、".join(kong.get("branches") or []) or "无"), e("、".join(kong.get("hits") or []) or "无"))
    shensha_html = _shensha_html(bz)
    sec_shensha = ""
    if shensha_html:
        sec_shensha = (
            '<section class="sec"><h2 class="sec-title">神煞<span class="hint">脚本口径 · 辅助参考</span></h2>'
            '%s%s</section>' % (kw_line, shensha_html))

    # 警告
    warns = list(dict.fromkeys(list(bz.get("warnings") or []) + list(meta.get("warnings") or [])))
    warn_html = ""
    if warns:
        warn_html = '<div class="card" style="border-color:#e4c9a3;background:var(--warn-bg);font-size:11px;line-height:1.8">' \
                    + "；".join(e(w.rstrip("。")) for w in warns) + "</div>"

    disc = (en.get("disclaimer") or "算法补层属参考信号，不代替命理师综合判断；与排盘事实冲突时以事实为准。")
    footer = (
        '<div class="foot">'
        '<div class="disc">%s</div>'
        '<div class="row"><span>三命合参 · sanming-hecan v%s · %s · 本海报由本地排盘引擎直接生成（非 AI 断语）</span>'
        '<span>仅供文化研究与娱乐参考 · 不构成决策依据</span></div></div>' % (
            e(disc), e(_txt(meta.get("version"), "—")), e(_txt(meta.get("analysis_datetime"), ""))))

    body = (
        '<div class="poster bazi-poster">%s%s%s%s%s%s%s%s</div>' % (
            header, sec_pillars, sec_dayun, sec_liunian, sec_enrich, sec_shensha, warn_html, footer))
    return body


# ---------------------------------------------------------------------------
# 海报 2：紫微斗数 4×4 盘
# ---------------------------------------------------------------------------

GRID_POS = {
    "巳": (1, 1), "午": (1, 2), "未": (1, 3), "申": (1, 4),
    "辰": (2, 1), "酉": (2, 4),
    "卯": (3, 1), "戌": (3, 4),
    "寅": (4, 1), "丑": (4, 2), "子": (4, 3), "亥": (4, 4),
}
GRID_ORDER = ["巳", "午", "未", "申", "辰", "酉", "卯", "戌", "寅", "丑", "子", "亥"]


def _zw_star_html(star: dict, compact=False) -> str:
    name = star.get("name") or ""
    br = star.get("brightness") or ""
    sh = star.get("sihua")
    kind = star.get("kind") or "adjective"
    cls = ""
    if sh:
        cls = " sihua-%s" % sh
    elif kind == "sha":
        cls = " sha"
    br_html = ('<span class="br">%s</span>' % e(br)) if br and kind == "main" else ""
    sh_html = ('<span class="sh">%s</span>' % e(sh)) if sh else ""
    return '<span class="star%s">%s%s%s</span>' % (cls, e(name), br_html, sh_html)


def _zw_grid_html(zw: dict, compact=False, center: str = "") -> str:
    palaces = zw.get("palaces") or []
    by_branch = {p.get("branch"): p for p in palaces}
    laiyin = (zw.get("laiyin_gong") or {}).get("branch")
    cur_dx = ((zw.get("current") or {}).get("current_daxian") or {})
    cur_branch = cur_dx.get("branch")
    cells = []
    for branch in GRID_ORDER:
        p = by_branch.get(branch)
        row, col = GRID_POS[branch]
        style = "grid-column:%d;grid-row:%d" % (col, row)
        if not p:
            cells.append('<div class="palace" style="%s"><span class="palace-empty">%s</span></div>' % (style, e(branch)))
            continue
        classes = ["palace"]
        if p.get("is_ming"):
            classes.append("ming")
        if p.get("is_body"):
            classes.append("body")
        if p.get("is_current_daxian") or (cur_branch and branch == cur_branch):
            classes.append("current-daxian")
        stars = p.get("stars") or []
        main = [s for s in stars if s.get("kind") == "main"]
        lucky = [s for s in stars if s.get("kind") == "lucky"]
        sha = [s for s in stars if s.get("kind") == "sha"]
        adj = [s for s in stars if s.get("kind") == "adjective"]
        main_html = "".join(_zw_star_html(s, compact) for s in main) or '<span class="palace-empty">空宫</span>'
        aux_parts = [_zw_star_html(s, compact) for s in lucky]
        aux_parts += ['<span class="sha">%s</span>' % _zw_star_html(s, compact) for s in sha]
        aux_html = " · ".join(aux_parts)
        adj_html = "·".join(e(s.get("name") or "") for s in adj)
        dx = p.get("daxian") or []
        dx_txt = ("大限 %s-%s" % (dx[0], dx[1])) if len(dx) == 2 else ""
        xx = p.get("xiaoxian_ages") or []
        xx_txt = ("小限 " + "·".join(str(a) for a in xx[:5])) if xx else ""
        self_hua = [x for x in (p.get("self_sihua") or []) if x]
        self_txt = (" · 自化 " + "·".join(str(x) for x in self_hua)) if self_hua and not compact else ""
        laiyin_html = '<span class="laiyin">来因</span>' if laiyin and branch == laiyin else ""
        limits_html = ""
        if not compact:
            limits_html = ('<div class="limits"><div class="daxian">%s%s</div><div>%s</div></div>'
                           % (e(dx_txt), e(self_txt), e(xx_txt)))
        cells.append(
            '<div class="%s" style="%s">'
            '<div class="p-top"><span class="p-name">%s</span><span class="p-gz">%s</span></div>'
            '<div class="main-stars">%s</div>'
            '<div class="aux-stars">%s</div>'
            '<div class="small-stars">%s</div>'
            '%s%s</div>' % (
                " ".join(classes), style,
                e(_txt(p.get("name"))), e(_txt(p.get("ganzhi"))),
                main_html, aux_html or "—", adj_html, limits_html, laiyin_html))
    return '<div class="pan-grid">%s%s</div>' % ("".join(cells), center)


def _zw_center_html(chart: dict) -> str:
    zw = _ziwei(chart)
    bz = _bazi(chart)
    pp = bz.get("pillars") or {}
    inp = bz.get("input") or {}
    lunar = zw.get("lunar") or {}
    ming = zw.get("ming_gong") or {}
    shen = zw.get("shen_gong") or {}
    ju = zw.get("wuxing_ju") or {}
    yb = (zw.get("year_boundary") or {})
    yg = (yb.get("year_ganzhi") or "")[:1]
    yy = ("阳" if yg and yg in "甲丙戊庚壬" else ("阴" if yg else "")) + _txt(inp.get("sex"), "")
    shen_txt = "%s%s" % (_txt(shen.get("ganzhi")), ("（%s）" % shen.get("palace")) if shen.get("palace") else "")
    table = zw.get("sihua_table") or {}
    sh_line = " · ".join(
        '<span class="%s">%s化%s</span>' % (_SIHUA_CLASS[h], e(table.get(h) or "—"), h)
        for h in SIHUA_ORDER if table.get(h))
    sizhu = []
    for key, label, _short in PILLAR_KEYS:
        p = pp.get(key) or {}
        if not p or not p.get("gan"):
            continue
        sizhu.append(
            '<div class="pillar"><div class="label">%s</div>'
            '<div class="gan wx-%s">%s</div><div class="zhi wx-%s">%s</div></div>' % (
                label[0], WX_CLASS.get(_wx_of_gan(p.get("gan")), "earth"), e(p.get("gan")),
                WX_CLASS.get(_wx_of_zhi(p.get("zhi")), "earth"), e(p.get("zhi"))))
    lunar_txt = _lunar_cn(lunar, "农历 ") if lunar else "农历 —"
    meta_lines = [
        "阳历 %s" % e(_txt(inp.get("solar"))),
        "%s · %s 时" % (e(lunar_txt), e((inp.get("shichen") or "").split("/")[0].strip() or "—")),
        "%s · %s · 命主 %s · 身主 %s" % (e(yy), e(_txt(ju.get("name"))), e(_txt(zw.get("ming_zhu"))), e(_txt(zw.get("shen_zhu")))),
        "命宫 %s · 身宫 %s" % (e(_txt(ming.get("ganzhi"))), e(shen_txt)),
    ]
    return (
        '<div class="zw-center">'
        '<div class="name">紫微斗数</div>'
        '<div class="meta">%s</div>'
        '<div class="sizhu">%s</div>'
        '<div class="sihua-line">生年四化：%s</div>'
        '<div class="seal-mini">命</div></div>' % (
            "<br>".join(meta_lines), "".join(sizhu), sh_line or "—"))


def _zw_strip_html(chart: dict) -> str:
    zw = _ziwei(chart)
    cur = zw.get("current") or {}
    dxc = cur.get("current_daxian") or {}
    ln = cur.get("liunian") or {}
    table = zw.get("sihua_table") or {}
    laiyin = zw.get("laiyin_gong") or {}
    boxes = []

    sh = " · ".join(
        '<span class="%s">%s %s</span>' % (
            {"禄": "wx-fire", "权": "wx-water", "科": "wx-wood", "忌": "mono"}[h],
            h, e(table.get(h) or "—"))
        for h in SIHUA_ORDER if table.get(h))
    boxes.append('<div class="zw-box"><div class="k">生年四化</div><div class="v">%s</div></div>' % (sh or "—"))

    if dxc:
        rng = dxc.get("range") or []
        rng_txt = ("%s-%s 岁" % (rng[0], rng[1])) if len(rng) == 2 else ""
        boxes.append('<div class="zw-box"><div class="k">当前大限</div><div class="v">%s <span class="sub">%s · %s · %s</span></div></div>'
                     % (e(_txt(dxc.get("palace"))), e(_txt(dxc.get("ganzhi"))), e(rng_txt), e(("%s 岁" % dxc.get("age")) if dxc.get("age") else "—")))
    if ln:
        lsh = ln.get("sihua") or {}
        lsh_txt = " ".join("%s化%s" % ((lsh.get(h) or {}).get("star", ""), h) for h in SIHUA_ORDER if lsh.get(h))
        boxes.append('<div class="zw-box"><div class="k">流年 %s</div><div class="v">%s · 流年命宫落 <b>%s</b>（%s）<div class="sub">%s</div></div></div>'
                     % (e(_txt(ln.get("year"))), e(_txt(ln.get("ganzhi"))), e(_txt(ln.get("minggong_palace"))),
                        e(_txt(ln.get("minggong_branch"))), e(lsh_txt)))
    boxes.append('<div class="zw-box"><div class="k">宫位坐标</div><div class="v">来因宫 <b>%s</b> <span class="sub">%s</span><div class="sub">大限走向：%s</div></div></div>'
                 % (e(_txt(laiyin.get("palace"))), e(_txt(laiyin.get("ganzhi"))), e(_txt(zw.get("daxian_direction")))))
    return '<div class="zw-strip">%s</div>' % "".join(boxes)


def _zw_patterns_html(zw: dict) -> str:
    pats = zw.get("patterns") or []
    if not pats:
        return ""
    items = []
    for p in pats:
        ev = "；".join(str(x) for x in (p.get("evidence") or []))
        note = p.get("note") or ""
        items.append(
            '<div class="card" style="padding:9px 12px;margin-bottom:6px">'
            '<div style="font-size:12px;letter-spacing:1px"><b>%s</b>'
            '<span class="tag k" style="margin-left:6px">%s</span></div>'
            '<div class="muted" style="font-size:11px;margin-top:3px;line-height:1.7">%s</div>'
            '%s</div>' % (
                e(_txt(p.get("name"))), e(_txt(p.get("status"), "")), e(ev),
                ('<div class="faint" style="font-size:10px;margin-top:3px;line-height:1.6">%s</div>' % e(note)) if note else ""))
    return '<section class="sec"><h2 class="sec-title">结构提示<span class="hint">三合派通行口径 · 客观结构事实</span></h2>%s</section>' % "".join(items)


def render_ziwei_poster(chart: dict) -> str:
    zw = _ziwei(chart)
    bz = _bazi(chart)
    meta = _meta(chart)
    inp = bz.get("input") or {}
    _yg = ((zw.get("year_boundary") or {}).get("year_ganzhi") or "")[:1]
    yy = "阳" if _yg and _yg in "甲丙戊庚壬" else ("阴" if _yg else "")
    sex = _txt(inp.get("sex"), "")
    ju = zw.get("wuxing_ju") or {}
    lu = zw.get("lunar") or {}
    lunar_txt = _lunar_cn(lu) if lu else "—"
    sub = "%s%s · %s · 命主 %s · 身主 %s｜%s · %s · 援 %s" % (
        yy, sex, e(_txt(ju.get("name"))), e(_txt(zw.get("ming_zhu"))), e(_txt(zw.get("shen_zhu"))),
        e(_txt(inp.get("solar"))), e(lunar_txt), e(_txt(inp.get("place"), "")))

    header = (
        '<header class="hdr">'
        '<div class="seal two">紫微</div>'
        '<div class="hdr-title"><h1>紫微斗数命盘</h1><div class="hdr-sub">%s</div></div>'
        '<div class="hdr-right"><div class="brand">三命合参 · sanming-hecan</div>'
        '<div>v%s · 分析年 %s</div><div class="stamp">三合派通行口径 · 安星引擎</div></div>'
        '</header>' % (sub, e(_txt(meta.get("version"), "—")), e(_analysis_year(chart) or "—")))

    # 中宫 2×2 置于网格末尾，由 CSS .zw-center 的 grid-column/grid-row 固定占位
    pan = _zw_grid_html(zw, center=_zw_center_html(chart))

    sec_pan = '<section class="sec">%s%s</section>' % (pan, _zw_strip_html(chart))
    sec_patterns = _zw_patterns_html(zw)

    warns = list(dict.fromkeys(list(zw.get("warnings") or []) + list(meta.get("warnings") or [])))
    warn_html = ""
    if warns:
        warn_html = '<div class="card" style="border-color:#e4c9a3;background:var(--warn-bg);font-size:11px;line-height:1.8">' \
                    + "；".join(e(w.rstrip("。")) for w in warns) + "</div>"

    footer = (
        '<div class="foot">'
        '<div class="disc">紫微命盘由本地安星引擎按三合派通行口径推算（十四主星 / 十四辅星 / 杂曜 / 生年四化）；'
        '四化变体、闰月与晚子时口径以排盘设置为准。本海报只呈现盘面事实与结构提示，不含 AI 断语。</div>'
        '<div class="row"><span>三命合参 · sanming-hecan v%s · %s · 本海报由本地排盘引擎直接生成</span>'
        '<span>仅供文化研究与娱乐参考 · 不构成决策依据</span></div></div>' % (
            e(_txt(meta.get("version"), "—")), e(_txt(meta.get("analysis_datetime"), ""))))

    return '<div class="poster ziwei-poster">%s%s%s%s%s</div>' % (header, sec_pan, sec_patterns, warn_html, footer)


# ---------------------------------------------------------------------------
# 海报 3：综合印证（AI JSON / 本地事实版）
# ---------------------------------------------------------------------------

VERDICT_TEXT = {"verdict-yes": "🟢 同向", "verdict-partial": "⚠ 部分冲突",
                "verdict-no": "🔴 矛盾", "verdict-wait": "⚪ 待印证"}
IMPACT_TEXT = {"low": "低", "mid": "中", "high": "高"}


def _verdict_pair(raw: dict) -> tuple[str, str]:
    raw = raw or {}
    vc = str(raw.get("verdict_class") or "").strip().lower()
    v = str(raw.get("verdict") or "").strip()
    if vc not in ("verdict-yes", "verdict-partial", "verdict-no"):
        if "🟢" in v or "同向" in v or "印证" in v and "矛盾" not in v:
            vc = "verdict-yes"
        elif "🔴" in v or "矛盾" in v:
            vc = "verdict-no"
        elif "⚠" in v or "部分冲突" in v or "冲突" in v:
            vc = "verdict-partial"
        else:
            vc = "verdict-wait"
    if not v:
        v = VERDICT_TEXT[vc]
    return v, vc


def _impact_pair(raw: dict) -> tuple[str, str]:
    raw = raw or {}
    ic = str(raw.get("impact_class") or "").strip().lower()
    it = str(raw.get("impact") or "").strip()
    if ic not in ("low", "mid", "high"):
        if it in ("低", "low"):
            ic = "low"
        elif it in ("高", "high"):
            ic = "high"
        elif it in ("中", "mid"):
            ic = "mid"
        else:
            ic = "mid"
    if not it:
        it = IMPACT_TEXT[ic]
    return it, ic


def _s(value, limit: int = 0, default: str = "") -> str:
    if value is None:
        text = ""
    elif isinstance(value, (dict, list)):
        text = ""
    else:
        text = str(value).strip()
    if not text:
        text = default
    if limit and len(text) > limit:
        text = text[:limit]
    return text


def _clamp01(value, default=0.5) -> float:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return default
    if f > 1.0 and f <= 100.0:
        f = f / 100.0
    f = max(0.0, min(1.0, f))
    return round(f, 2)


def _fix_list(value, n: int) -> list:
    arr = value if isinstance(value, list) else []
    arr = list(arr[:n])
    while len(arr) < n:
        arr.append(None)
    return arr


def normalize_poster(raw) -> dict:
    """把 AI 输出的 poster JSON 归一化：补全缺省字段 / 截断超长 / 规范枚举。"""
    raw = raw if isinstance(raw, dict) else {}
    meta = raw.get("meta") if isinstance(raw.get("meta"), dict) else {}
    axes = raw.get("axes") if isinstance(raw.get("axes"), dict) else {}
    s01 = raw.get("section_01") if isinstance(raw.get("section_01"), dict) else {}
    s02 = raw.get("section_02") if isinstance(raw.get("section_02"), dict) else {}
    dim_raw = raw.get("dim") if isinstance(raw.get("dim"), dict) else {}
    final_raw = raw.get("final") if isinstance(raw.get("final"), dict) else {}
    conf_raw = raw.get("confidence") if isinstance(raw.get("confidence"), dict) else {}

    consistency = _s(raw.get("consistency"), 20, "未注明")
    if consistency not in ("同向印证", "互补印证", "存在矛盾"):
        if "同向" in consistency:
            consistency = "同向印证"
        elif "互补" in consistency:
            consistency = "互补印证"
        elif "矛盾" in consistency:
            consistency = "存在矛盾"
        else:
            consistency = "未注明"

    def sw_list(value):
        out = []
        for it in _fix_list(value, 3):
            it = it if isinstance(it, dict) else {}
            out.append({"title": _s(it.get("title"), 24, "—"), "desc": _s(it.get("desc"), 80, "—")})
        return out

    dims = {}
    for key, _label in DIM_LABELS:
        d = dim_raw.get(key) if isinstance(dim_raw.get(key), dict) else {}
        v, vc = _verdict_pair(d)
        dims[key] = {"bazi": _s(d.get("bazi"), 60, "—"), "ziwei": _s(d.get("ziwei"), 60, "—"),
                     "verdict": v, "verdict_class": vc, "fused": _s(d.get("fused"), 60, "—")}

    conflicts = []
    for it in _fix_list(raw.get("conflicts"), 3):
        it = it if isinstance(it, dict) else {}
        imp, impc = _impact_pair(it)
        conflicts.append({"point": _s(it.get("point"), 24, "—"), "bazi": _s(it.get("bazi"), 60, "—"),
                          "ziwei": _s(it.get("ziwei"), 60, "—"), "impact": imp, "impact_class": impc,
                          "advice": _s(it.get("advice"), 60, "—")})

    nodes = []
    for it in _fix_list(final_raw.get("nodes"), 5):
        it = it if isinstance(it, dict) else {}
        nodes.append({"age": _s(it.get("age"), 8, "—"), "year": _s(it.get("year"), 8, "—"),
                      "event": _s(it.get("event"), 80, "—")})
    risks = []
    for it in _fix_list(final_raw.get("risks"), 3):
        it = it if isinstance(it, dict) else {}
        risks.append({"range": _s(it.get("range"), 32, "—"), "desc": _s(it.get("desc"), 80, "—")})
    leverage = []
    for it in _fix_list(final_raw.get("leverage"), 2):
        it = it if isinstance(it, dict) else {}
        leverage.append({"title": _s(it.get("title"), 20, "—"), "desc": _s(it.get("desc"), 80, "—")})
    advice = [_s(_advice_text(a), 60, "—") for a in _fix_list(final_raw.get("advice"), 4)]

    text01 = _s(s01.get("text"), 600, "—")
    wc_raw = s01.get("word_count")
    try:
        wc01 = 0 if isinstance(wc_raw, bool) else int(wc_raw or 0)
    except (TypeError, ValueError):
        wc01 = 0
    if wc01 <= 0:
        wc01 = len(text01.replace(" ", ""))
    conf = {
        "bazi_level": _s(conf_raw.get("bazi_level"), 6, "—"),
        "bazi_score": _clamp01(conf_raw.get("bazi_score")),
        "ziwei_level": _s(conf_raw.get("ziwei_level"), 6, "—"),
        "ziwei_score": _clamp01(conf_raw.get("ziwei_score")),
        "consistency_level": _s(conf_raw.get("consistency_level"), 6, "—"),
        "consistency_score": _clamp01(conf_raw.get("consistency_score")),
        "stability_level": _s(conf_raw.get("stability_level"), 6, "—"),
        "stability_score": _clamp01(conf_raw.get("stability_score")),
        "note": _s(conf_raw.get("note"), 160, ""),
    }
    return {
        "meta": {"archetype_name": _s(meta.get("archetype_name"), 24, "三命合参"),
                 "axis_oneliner": _s(meta.get("axis_oneliner"), 60, "")},
        "axes": {"bazi_main": _s(axes.get("bazi_main"), 90, "—"), "ziwei_main": _s(axes.get("ziwei_main"), 90, "—")},
        "consistency": consistency,
        "strengths": sw_list(raw.get("strengths")),
        "weaknesses": sw_list(raw.get("weaknesses")),
        "section_01": {"text": text01, "word_count": wc01},
        "section_02": {"conclusion": _s(s02.get("conclusion"), 200, "—")},
        "dim": dims,
        "conflicts": conflicts,
        "final": {"life_axis": _s(final_raw.get("life_axis"), 60, "—"), "nodes": nodes,
                  "risks": risks, "leverage": leverage, "advice": advice},
        "confidence": conf,
    }


def _advice_text(a) -> str:
    if isinstance(a, dict):
        return _s(a.get("text") or a.get("advice") or a.get("desc"), 60)
    return _s(a, 60)


def parse_ai_json(text):
    """从模型回复里解析 poster JSON → (normalized | None, error)。兼容 ```json 代码块与前后杂文。"""
    if not isinstance(text, str) or not text.strip():
        return None, "模型未返回文本"
    s = text.strip()
    m = re.search(r"```(?:json|JSON)?\s*(.*?)```", s, re.S)
    if m:
        s = m.group(1).strip()
    if not s.startswith("{"):
        i, j = s.find("{"), s.rfind("}")
        if i >= 0 and j > i:
            s = s[i:j + 1]
    try:
        obj = json.loads(s)
    except Exception as exc:  # noqa: BLE001
        return None, "JSON 解析失败：%s" % exc
    if not isinstance(obj, dict):
        return None, "JSON 顶层不是对象"
    return normalize_poster(obj), ""


def _consistency_badge(consistency: str, forced_wait=False) -> tuple[str, str]:
    if forced_wait:
        return "待 AI 印证", "wait"
    if consistency == "同向印证":
        return consistency, ""
    if consistency == "互补印证":
        return consistency, "warn"
    if consistency == "存在矛盾":
        return consistency, "bad"
    return consistency or "未注明", "wait"


# ---- 两盘缩略 ----

def _bz_mini_html(chart: dict) -> str:
    bz = _bazi(chart)
    pp = bz.get("pillars") or {}
    en = bz.get("enrich") or {}
    geju = en.get("geju") or {}
    ws = en.get("wangshuai") or {}
    stats = en.get("wuxing_stats") or {}
    with_cang = stats.get("with_canggan") or {}
    wx_txt = " ".join("%s%s" % (w, _num(with_cang.get(w))) for w in WX_LIST)
    rels = []
    for r in (en.get("zhi_relations") or [])[:5]:
        rels.append("%s%s" % (r.get("type") or "", "".join(r.get("zhi") or [])))
    cards = []
    for key, label, short in PILLAR_KEYS:
        p = pp.get(key) or {}
        if not p or not p.get("gan"):
            cards.append('<div class="bz-p"><span class="lbl">%s</span><span class="gz faint">—</span><span class="ss">未知</span></div>' % label[0])
            continue
        cards.append(
            '<div class="bz-p%s"><span class="lbl">%s</span>'
            '<span class="gz"><span class="wx-%s">%s</span><span class="wx-%s">%s</span></span>'
            '<span class="ss">%s</span></div>' % (
                " day" if key == "day" else "", label[0],
                WX_CLASS.get(_wx_of_gan(p.get("gan")), "earth"), e(p.get("gan")),
                WX_CLASS.get(_wx_of_zhi(p.get("zhi")), "earth"), e(p.get("zhi")),
                e(_txt(p.get("shishen"), ""))))
    facts = [
        ("格局", "%s（置信度 %s）" % (_txt(geju.get("primary")), _txt(geju.get("confidence")))),
        ("旺衰", "%s（score %s · 置信度 %s）" % (_txt(ws.get("verdict")), _signed(ws.get("score")), _txt(ws.get("confidence")))),
        ("调候", " · ".join(en.get("tiaohou") or []) or "—"),
        ("五行", "含藏干：" + wx_txt),
        ("地支", " · ".join(rels) or "—"),
    ]
    facts_html = "".join('<div class="row"><span class="k">%s</span><span><b>%s</b></span></div>' % (k, e(v)) for k, v in facts)
    return (
        '<div class="bz-mini"><div class="bz-title"><span>八字四柱</span><span>%s</span></div>'
        '<div class="bz-pillars">%s</div><div class="bz-facts">%s</div></div>' % (
            e(_txt(bz.get("day_master", {}).get("gan")) + bz.get("day_master", {}).get("element", "")
              + "日主"), "".join(cards), facts_html))


# ---- 本地事实版各段 ----

def _dim_facts_rows(chart: dict) -> list[tuple[str, str, str]]:
    """构造六维度事实对照行： (维度, 八字侧事实, 紫微侧事实)，只罗列机械事实，不下印证结论。"""
    bz = _bazi(chart)
    zw = _ziwei(chart)
    pp = bz.get("pillars") or {}
    en = bz.get("enrich") or {}
    stats = en.get("wuxing_stats") or {}
    groups = stats.get("shishen_groups") or {}
    dm = bz.get("day_master") or {}
    palaces = {p.get("branch"): p for p in (zw.get("palaces") or [])}

    def grp_count(name):
        for wx, g in groups.items():
            if (g or {}).get("group") == name:
                return "%s %d" % (name, int((g or {}).get("count") or 0))
        return "%s —" % name

    def p_ganzhi(key):
        p = pp.get(key) or {}
        return ("%s%s" % (p.get("gan"), p.get("zhi"))) if p.get("gan") else "未知"

    def palace_by_name(*names):
        for p in palaces.values():
            if p.get("name") in names:
                return p
        return None

    def pal_stars(p, kinds=("main", "lucky", "sha"), limit=4):
        if not p:
            return "—"
        stars = [s for s in (p.get("stars") or []) if s.get("kind") in kinds]
        txt = " · ".join(s.get("name") + (("(%s)" % s.get("sihua")) if s.get("sihua") else "") if s.get("sihua")
                        else s.get("name") for s in stars[:limit])
        return txt or "无主星"

    def pal(name):
        p = palace_by_name(name)
        if not p:
            return "%s：—" % name
        return "%s %s：%s" % (name, p.get("ganzhi") or "", pal_stars(p))

    all_zhi = "".join(((pp.get(k) or {}).get("zhi") or "") for k, _, _ in PILLAR_KEYS)
    bazi_wealth = "%s · %s · %s" % (grp_count("财"), grp_count("食伤"), grp_count("比劫"))
    bazi_official = "%s · %s" % (grp_count("官杀"), grp_count("印"))
    missing = "、".join(stats.get("missing") or []) or "无"
    bazi_marriage = "日支（配偶宫）%s · 原局 %s" % (
        _txt((pp.get("day") or {}).get("zhi")),
        "、".join("%s%s" % (r.get("type"), "".join(r.get("zhi") or []))
                 for r in (en.get("zhi_relations") or []) if (pp.get("day") or {}).get("zhi") in (r.get("zhi") or [])) or "未见刑冲合害")
    bazi_children = "时柱 %s（%s）· 藏干 %s" % (
        p_ganzhi("hour"), _txt((pp.get("hour") or {}).get("shishen")),
        _txt((pp.get("hour") or {}).get("canggan")))
    bazi_family = "年柱 %s（%s）· 月柱 %s（%s）" % (
        p_ganzhi("year"), _txt((pp.get("year") or {}).get("shishen")),
        p_ganzhi("month"), _txt((pp.get("month") or {}).get("shishen")))
    bazi_health = "日主 %s%s · 五行缺 %s · 月令%s（日主%s）" % (
        _txt(dm.get("gan")), _txt(dm.get("element")), missing, _txt(dm.get("month_command")),
        _txt(dm.get("month_state_of_self")))
    ziwei_wealth = "%s；%s" % (pal("财帛宫"), pal("田宅宫"))
    ziwei_career = pal("官禄宫")
    ziwei_marriage = pal("夫妻宫")
    ziwei_children = pal("子女宫")
    ziwei_family = "%s；%s" % (pal("父母宫"), pal("兄弟宫"))
    ziwei_health = pal("疾厄宫")
    return [
        ("事业", bazi_official, ziwei_career),
        ("财运", bazi_wealth, ziwei_wealth),
        ("婚恋", bazi_marriage, ziwei_marriage),
        ("子女", bazi_children, ziwei_children),
        ("六亲", bazi_family, ziwei_family),
        ("健康", bazi_health, ziwei_health),
    ]


def _timeline_rows(chart: dict, window: int = 3) -> list[tuple[str, str, str]]:
    """合并八字大运与紫微大限为年龄时间轴（事实），返回 [(年龄段, 八字大运, 紫微大限)]。"""
    bz = _bazi(chart)
    zw = _ziwei(chart)
    bz_ranges = []
    for t in ((bz.get("dayun") or {}).get("timeline") or []):
        if t.get("seq") == "起运前":
            continue
        m = re.match(r"\s*(\d+)\s*-\s*(\d+)", str(t.get("ages") or ""))
        if not m:
            continue
        bz_ranges.append({"a": int(m.group(1)), "b": int(m.group(2)), "txt": "%s %s" % (
            t.get("ganzhi") or "", t.get("approx_years") or ""), "cur": bool(t.get("is_current"))})
    zw_ranges = []
    for p in (zw.get("palaces") or []):
        dx = p.get("daxian") or []
        if len(dx) != 2:
            continue
        try:
            a, b = int(dx[0]), int(dx[1])
        except (TypeError, ValueError):
            continue
        zw_ranges.append({"a": a, "b": b, "txt": "%s %s" % (p.get("name") or "", p.get("ganzhi") or ""),
                          "cur": bool(p.get("is_current_daxian"))})
    if not bz_ranges and not zw_ranges:
        return []
    points = set()
    for r in bz_ranges + zw_ranges:
        points.add(r["a"])
        points.add(r["b"] + 1)
    pts = sorted(points)
    rows = []
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1] - 1
        if b < a:
            continue
        bzi = next((r for r in bz_ranges if r["a"] <= a <= r["b"]), None)
        zwi = next((r for r in zw_ranges if r["a"] <= a <= r["b"]), None)
        if not bzi and not zwi:
            continue
        rows.append((a, b, bzi, zwi))
    if not rows:
        return []
    cur_i = next((i for i, (_a, _b, bzi, zwi) in enumerate(rows)
                  if (bzi and bzi["cur"]) or (zwi and zwi["cur"])), None)
    if cur_i is None:
        shown = rows[:8]
    else:
        lo = max(0, cur_i - window)
        hi = min(len(rows), cur_i + window + 1)
        shown = rows[lo:hi]
    out = []
    for a, b, bzi, zwi in shown:
        bz_txt = (bzi["txt"] if bzi else "—") + (" ★" if bzi and bzi["cur"] else "")
        zw_txt = (zwi["txt"] if zwi else "—") + (" ★" if zwi and zwi["cur"] else "")
        out.append(("%d-%d 岁" % (a, b), bz_txt, zw_txt))
    return out


def _local_fact_text(chart: dict) -> str:
    bz = _bazi(chart)
    zw = _ziwei(chart)
    en = bz.get("enrich") or {}
    geju = en.get("geju") or {}
    ws = en.get("wangshuai") or {}
    pp = bz.get("pillars") or {}
    dm = bz.get("day_master") or {}
    ming = zw.get("ming_gong") or {}
    shen = zw.get("shen_gong") or {}
    palaces = {p.get("branch"): p for p in (zw.get("palaces") or [])}
    cur = zw.get("current") or {}
    dxc = cur.get("current_daxian") or {}
    ln = cur.get("liunian") or {}
    table = zw.get("sihua_table") or {}

    def pal_stars(branch):
        p = palaces.get(branch) or {}
        stars = [s for s in (p.get("stars") or []) if s.get("kind") == "main"]
        return "、".join(s.get("name") + (("化" + s.get("sihua")) if s.get("sihua") else "") for s in stars) or "空宫"

    sizhu = " ".join("%s%s" % ((pp.get(k) or {}).get("gan") or "?", (pp.get(k) or {}).get("zhi") or "?")
                     for k, _, _ in PILLAR_KEYS)
    rels = "；".join("%s（%s）%s" % (
        r.get("type") or "", "".join(r.get("zhi") or []),
        (" " + r["detail"]) if r.get("detail") else "") for r in (en.get("zhi_relations") or []))
    sh_txt = "、".join("%s化%s" % (table.get(h), h) for h in SIHUA_ORDER if table.get(h))
    parts = [
        "八字：四柱 %s，日主 %s%s，月令 %s。格局 %s（置信度 %s，依据：%s）；旺衰 %s（score %s，置信度 %s）；调候用神 %s；原局地支关系：%s。" % (
            sizhu, _txt(dm.get("gan")), _txt(dm.get("element")), _txt(dm.get("month_command")),
            _txt(geju.get("primary")), _txt(geju.get("confidence")), _txt(geju.get("basis")),
            _txt(ws.get("verdict")), _signed(ws.get("score")), _txt(ws.get("confidence")),
            "、".join(en.get("tiaohou") or []) or "—", rels or "未见刑冲合害"),
        "紫微：命宫 %s（主星 %s），身宫 %s%s（主星 %s），生年四化 %s；当前大限 %s %s（%s 岁），流年 %s %s 流年命宫落%s（%s）。" % (
            _txt(ming.get("ganzhi")), pal_stars(ming.get("branch")),
            _txt(shen.get("ganzhi")), ("（%s）" % shen.get("palace")) if shen.get("palace") else "",
            pal_stars(shen.get("branch")), sh_txt or "—",
            _txt(dxc.get("palace")), _txt(dxc.get("ganzhi")), _txt(dxc.get("age")),
            _txt(ln.get("year")), _txt(ln.get("ganzhi")), _txt(ln.get("minggong_palace")), _txt(ln.get("minggong_branch"))),
        "说明：以上为算法层与安星引擎的盘面事实摘要，不含交叉印证结论；两盘是否同向、互补或矛盾，需由 AI 综合印证或命理师判断。",
    ]
    return "".join(parts)


def _ai_sections_html(p: dict) -> str:
    """由归一化后的 poster dict 生成正文各段（不含头部与两盘缩略）。"""
    # 主轴
    axes_html = (
        '<section class="sec"><h2 class="sec-title">两盘主轴<span class="hint">八字一句 · 紫微一句</span></h2>'
        '<div class="axes-row">'
        '<div class="axis-box bazi"><div class="ax-label">八字主轴</div><div class="ax-text">%s</div></div>'
        '<div class="axis-box ziwei"><div class="ax-label">紫微主轴</div><div class="ax-text">%s</div></div>'
        '</div></section>' % (e(p["axes"]["bazi_main"]), e(p["axes"]["ziwei_main"])))

    # 主轴印证 / 阶段印证
    s01 = p["section_01"]
    s02 = p["section_02"]
    evidence_html = (
        '<section class="sec"><h2 class="sec-title">主轴印证<span class="hint">两盘如何相互印证</span></h2>'
        '<div class="prose-card">%s<div class="wc">约 %s 字</div></div></section>' % (
            e(s01["text"]).replace("\n", "<br>"), e(s01["word_count"])))
    phase_html = (
        '<section class="sec"><h2 class="sec-title">阶段印证<span class="hint">大运 × 大限时间窗</span></h2>'
        '<div class="conclusion-card"><span class="k">阶段结论</span>%s</div></section>'
        % e(s02["conclusion"]).replace("\n", "<br>"))

    # 优势 / 短板
    def sw_items(items, good=True):
        rows = []
        for it in items:
            rows.append('<div class="sw-item"><span class="ico">%s</span><span><b>%s</b><span>%s</span></span></div>'
                        % ("✦" if good else "✧", e(it["title"]), e(it["desc"])))
        return "".join(rows)

    sw_html = (
        '<section class="sec"><h2 class="sec-title">结构优势与短板</h2><div class="sw-grid">'
        '<div class="sw-panel good"><h4>优势 · 可放大</h4>%s</div>'
        '<div class="sw-panel bad"><h4>短板 · 需留意</h4>%s</div>'
        '</div></section>' % (sw_items(p["strengths"], True), sw_items(p["weaknesses"], False)))

    # 六维度
    dim_rows = []
    for key, label in DIM_LABELS:
        d = p["dim"][key]
        dim_rows.append(
            '<tr><td class="dim-name">%s</td><td class="dim-bazi">%s</td><td class="dim-ziwei">%s</td>'
            '<td><span class="verdict %s">%s</span></td><td class="dim-fused">%s</td></tr>' % (
                label, e(d["bazi"]), e(d["ziwei"]), e(d["verdict_class"]), e(d["verdict"]), e(d["fused"])))
    dim_html = (
        '<section class="sec"><h2 class="sec-title">六维度交叉对账<span class="hint">财 / 官 / 婚 / 子 / 六亲 / 健</span></h2>'
        '<table class="dim-table"><thead><tr><th style="width:54px">维度</th><th>八字依据</th><th>紫微依据</th>'
        '<th style="width:96px">印证判定</th><th>合成判断</th></tr></thead><tbody>%s</tbody></table></section>'
        % "".join(dim_rows))

    # 冲突清单
    conflict_html = ""
    if any(c["point"] != "—" or c["bazi"] != "—" or c["ziwei"] != "—" for c in p["conflicts"]):
        items = []
        for idx, c in enumerate(p["conflicts"], 1):
            items.append(
                '<div class="conflict">'
                '<div class="c-point"><b>%s %s</b></div>'
                '<div class="c-side"><span class="side-tag">八字</span>%s</div>'
                '<div class="c-side"><span class="side-tag">紫微</span>%s</div>'
                '<div class="c-impact"><span class="impact %s">影响·%s</span></div>'
                '<div class="c-advice"><b>应对</b>%s</div>'
                '</div>' % (idx, e(c["point"]), e(c["bazi"]), e(c["ziwei"]), e(c["impact_class"]),
                            e(c["impact"]), e(c["advice"])))
        conflict_html = (
            '<section class="sec"><h2 class="sec-title">冲突清单<span class="hint">按时间窗 / 方向 / 力度 / 完全对立四规则判定</span></h2>'
            '%s</section>' % "".join(items))

    # 综合定论
    fin = p["final"]
    nodes_html = "".join(
        '<div class="node"><span class="n-year">%s</span><span class="n-age">%s 岁</span>%s</div>' % (
            e(n["year"]), e(n["age"]), e(n["event"])) for n in fin["nodes"])
    risks_html = "".join(
        '<div class="risk-item"><div class="r-range">%s</div><div>%s</div></div>' % (e(r["range"]), e(r["desc"]))
        for r in fin["risks"])
    lev_html = "".join('<div class="lev-item"><b>%s</b>%s</div>' % (e(l["title"]), e(l["desc"]))
                       for l in fin["leverage"])
    adv_html = "".join('<li>%s</li>' % e(a) for a in fin["advice"])
    final_html = (
        '<section class="sec"><h2 class="sec-title">综合定论</h2>'
        '<div class="final-axis"><span class="k">一句话人生主轴</span>%s</div>'
        '<div class="final-grid">'
        '<div class="final-card"><h4>5 个终身关键时间节点</h4><div class="node-list">%s</div></div>'
        '<div style="display:grid;gap:10px">'
        '<div class="final-card"><h4>3 个高风险窗口</h4>%s</div>'
        '<div class="final-card"><h4>2 条优势放大策略</h4>%s</div>'
        '<div class="final-card"><h4>行动建议</h4><ul class="advice-list">%s</ul></div>'
        '</div></div></section>' % (
            e(fin["life_axis"]), nodes_html, risks_html, lev_html, adv_html))

    # 置信度
    c = p["confidence"]

    def conf_item(label, level, score):
        pct = max(0.0, min(1.0, float(score))) * 100.0
        return ('<div class="conf-item"><div class="c-label"><span>%s</span><b>%s</b></div>'
                '<div class="c-score">%.2f</div><div class="c-meter"><i style="width:%.0f%%"></i></div></div>'
                % (label, e(level), float(score), pct))

    note_html = ('<div class="conf-note">%s</div>' % e(c["note"])) if c["note"] else ""
    conf_html = (
        '<section class="sec"><h2 class="sec-title">置信度自评<span class="hint">AI 自评 · 信号强且双盘一致 → 高</span></h2>'
        '<div class="conf-grid">%s%s%s%s</div>%s</section>' % (
            conf_item("八字置信度", c["bazi_level"], c["bazi_score"]),
            conf_item("紫微置信度", c["ziwei_level"], c["ziwei_score"]),
            conf_item("一致性", c["consistency_level"], c["consistency_score"]),
            conf_item("稳定性", c["stability_level"], c["stability_score"]),
            note_html))

    return axes_html + evidence_html + phase_html + sw_html + dim_html + conflict_html + final_html + conf_html


def _local_sections_html(chart: dict) -> str:
    """本地事实版：只呈现机械事实，不做 AI 式断语。"""
    bz = _bazi(chart)
    en = bz.get("enrich") or {}
    zw = _ziwei(chart)
    note = ('<div class="local-note"><b>本地事实版</b>本海报由算法层（八字 enrich）与安星引擎（紫微）的盘面事实直接排版，'
            '未经 AI 交叉印证；因此不包含“同向 / 互补 / 矛盾”判定、冲突判定与综合定论。'
            '点击页面「综合印证」生成 AI 解读后，再点「AI 印证海报」即可输出完整印证海报。</div>')

    geju = en.get("geju") or {}
    ws = en.get("wangshuai") or {}
    ming = zw.get("ming_gong") or {}
    shen = zw.get("shen_gong") or {}
    table = zw.get("sihua_table") or {}
    palaces = {p.get("branch"): p for p in (zw.get("palaces") or [])}
    pp = bz.get("pillars") or {}

    def pal_stars(branch):
        p = palaces.get(branch) or {}
        stars = [s for s in (p.get("stars") or []) if s.get("kind") == "main"]
        return "、".join(s.get("name") + (("化" + s.get("sihua")) if s.get("sihua") else "") for s in stars) or "空宫"

    bazi_axis = "格局 %s · 旺衰 %s（%s）· 调候 %s" % (
        _txt(geju.get("primary")), _txt(ws.get("verdict")), _signed(ws.get("score")),
        "、".join(en.get("tiaohou") or []) or "—")
    ziwei_axis = "命宫 %s（%s）· 身宫 %s%s（%s）· 生年四化 %s" % (
        _txt(ming.get("ganzhi")), pal_stars(ming.get("branch")),
        _txt(shen.get("ganzhi")), ("（%s）" % shen.get("palace")) if shen.get("palace") else "",
        pal_stars(shen.get("branch")),
        "、".join("%s化%s" % (table.get(h), h) for h in SIHUA_ORDER if table.get(h)) or "—")

    axes_html = (
        '<section class="sec"><h2 class="sec-title">两盘盘面速览<span class="hint">事实 · 待 AI 交叉印证</span></h2>'
        '<div class="axes-row">'
        '<div class="axis-box bazi"><div class="ax-label">八字盘面</div><div class="ax-text">%s</div></div>'
        '<div class="axis-box ziwei"><div class="ax-label">紫微盘面</div><div class="ax-text">%s</div></div>'
        '</div></section>' % (e(bazi_axis), e(ziwei_axis)))

    fact_text = _local_fact_text(chart)
    prose_html = (
        '<section class="sec"><h2 class="sec-title">盘面事实摘要<span class="hint">算法层与安星引擎输出</span></h2>'
        '<div class="prose-card">%s<div class="wc">本地事实版 · 未含 AI 结论</div></div></section>' % e(fact_text))

    # 六维度事实对照
    rows = []
    for label, bz_txt, zw_txt in _dim_facts_rows(chart):
        rows.append(
            '<tr><td class="dim-name">%s</td><td class="dim-bazi">%s</td><td class="dim-ziwei">%s</td>'
            '<td><span class="verdict verdict-wait">⚪ 待印证</span></td><td class="dim-fused faint">—</td></tr>'
            % (label, e(bz_txt), e(zw_txt)))
    dim_html = (
        '<section class="sec"><h2 class="sec-title">六维度盘面事实对照<span class="hint">左列：八字信号 · 中列：紫微宫位 · 判定待 AI 印证</span></h2>'
        '<table class="dim-table"><thead><tr><th style="width:54px">维度</th><th>八字侧盘面事实</th><th>紫微侧宫位星曜</th>'
        '<th style="width:86px">印证判定</th><th style="width:74px">合成判断</th></tr></thead><tbody>%s</tbody></table></section>'
        % "".join(rows))

    # 时间轴对照
    tl_rows = _timeline_rows(chart)
    if tl_rows:
        trs = ['<div class="h">年龄段</div><div class="h">八字大运（干支 · 近似年份）</div><div class="h">紫微大限（宫位 · 干支）</div>']
        cur_found = False
        for age_txt, bz_txt, zw_txt in tl_rows:
            is_cur = ("★" in bz_txt or "★" in zw_txt) and not cur_found
            if is_cur:
                cur_found = True
            cls = ' class="cur"' if is_cur else ""
            bz_show = bz_txt.replace("★", "").strip()
            zw_show = zw_txt.replace("★", "").strip()
            trs.append('<div%s>%s</div><div%s>%s</div><div%s>%s</div>' % (cls, e(age_txt), cls, e(bz_show), cls, e(zw_show)))
        tl_html = (
            '<section class="sec"><h2 class="sec-title">大运 · 大限时间轴对照<span class="hint">★ 当前阶段</span></h2>'
            '<div class="dual-tl">%s</div></section>' % "".join(trs))
    else:
        tl_html = ""

    # 结构特征（关系 + 结构提示）
    rels = []
    for r in (en.get("zhi_relations") or []):
        rels.append("<span class=\"tag %s\">%s %s%s</span>" % (
            {"chong": "v", "hai": "v", "gong": "a", "an": "a", "he": "j"}.get(_rel_tag_class(r.get("type")), "k"),
            e(r.get("type") or ""), e("".join(r.get("zhi") or [])),
            (" · " + e(r["detail"])) if r.get("detail") else ""))
    for r in (en.get("gan_relations") or []):
        rels.append('<span class="tag k">%s %s</span>' % (e(r.get("type") or ""), e("".join(r.get("gans") or []))))
    pats = "".join(
        '<div class="sw-item"><span class="ico">·</span><span><b>%s</b><span>%s</span></span></div>' % (
            e(_txt(p.get("name"))), e("；".join(str(x) for x in (p.get("evidence") or []))))
        for p in (zw.get("patterns") or []))
    pattern_html = (
        '<section class="sec"><h2 class="sec-title">结构特征<span class="hint">干支关系事实 · 紫微结构提示</span></h2>'
        '<div class="sw-grid">'
        '<div class="sw-panel"><h4 style="color:var(--azure)">八字干支关系</h4><div style="font-size:11.5px;line-height:2">%s</div></div>'
        '<div class="sw-panel"><h4 style="color:var(--vermillion)">紫微结构提示</h4>%s</div>'
        '</div></section>' % ("".join(rels) or '<span class="faint">原局未见显著合冲刑害</span>',
                              pats or '<span class="faint">无结构提示</span>'))

    # 置信度（算法层口径）
    geju_conf = _txt(geju.get("confidence"), "—")
    ws_conf = _txt(ws.get("confidence"), "—")
    score_map = {"高": 0.85, "中高": 0.75, "中": 0.55, "中低": 0.35, "低": 0.2}

    def conf_item(label, level, score):
        pct = max(0.0, min(1.0, float(score))) * 100.0
        return ('<div class="conf-item"><div class="c-label"><span>%s</span><b>%s</b></div>'
                '<div class="c-score" style="font-size:15px">%s</div>'
                '<div class="c-meter"><i style="width:%.0f%%"></i></div></div>'
                % (label, e(level), e(level), pct))

    conf_html = (
        '<section class="sec"><h2 class="sec-title">置信度 · 算法层口径<span class="hint">AI 综合自评需生成综合印证后获得</span></h2>'
        '<div class="conf-grid">%s%s%s%s</div>'
        '<div class="conf-note">“格局 / 旺衰置信度”为八字算法补层自评（边界情况会标低）；紫微侧与综合自评留待 AI 印证。'
        '置信度只反映符号层面判断的把握，不代表现实必然性。</div></section>' % (
            conf_item("八字 · 格局置信度", geju_conf, score_map.get(geju_conf, 0.4)),
            conf_item("八字 · 旺衰置信度", ws_conf, score_map.get(ws_conf, 0.4)),
            conf_item("紫微置信度", "待 AI", 0.0),
            conf_item("综合自评", "待 AI", 0.0)))

    return note + axes_html + prose_html + dim_html + tl_html + pattern_html + conf_html


def _pan_pair_html(chart: dict) -> str:
    zw = _ziwei(chart)
    return (
        '<section class="sec"><h2 class="sec-title">两盘原局<span class="hint">八字四柱 × 紫微十二宫</span></h2>'
        '<div class="pan-pair">%s<div class="zw-mini">%s</div></div></section>'
        % (_bz_mini_html(chart), _zw_grid_html(zw, compact=True, center=_zw_center_html(chart))))


def render_zonghe_poster(chart: dict, poster=None) -> str:
    """poster 为 AI 输出的原始 JSON（dict）；为 None 时渲染本地事实版。"""
    bz = _bazi(chart)
    meta = _meta(chart)
    inp = bz.get("input") or {}
    ay = _analysis_year(chart)
    ai_mode = isinstance(poster, dict) and bool(poster)

    if ai_mode:
        p = normalize_poster(poster)
        archetype = p["meta"]["archetype_name"]
        oneliner = p["meta"]["axis_oneliner"]
        cons_txt, cons_cls = _consistency_badge(p["consistency"])
        stamp = "AI 交叉印证"
        body_sections = _ai_sections_html(p)
        html_poster = True
    else:
        en = bz.get("enrich") or {}
        geju = en.get("geju") or {}
        zw = _ziwei(chart)
        ming = zw.get("ming_gong") or {}
        palaces = {x.get("branch"): x for x in (zw.get("palaces") or [])}
        mp = palaces.get(ming.get("branch")) or {}
        main = [s for s in (mp.get("stars") or []) if s.get("kind") == "main"]
        main_txt = "、".join(s.get("name") + (("化" + s.get("sihua")) if s.get("sihua") else "") for s in main) or "空宫"
        archetype = "%s · %s坐命" % (_txt(geju.get("primary"), "八字"), main_txt)
        oneliner = "旺衰 %s（%s）｜调候 %s｜命宫 %s" % (
            _txt((en.get("wangshuai") or {}).get("verdict")),
            _signed((en.get("wangshuai") or {}).get("score")),
            "、".join(en.get("tiaohou") or []) or "—", _txt(ming.get("ganzhi")))
        cons_txt, cons_cls = "待 AI 印证", "wait"
        stamp = "本地事实版"
        body_sections = _local_sections_html(chart)
        html_poster = False

    solar = _txt(inp.get("solar"))
    lunar = _txt(inp.get("lunar"))
    sex = _txt(inp.get("sex"))
    place = inp.get("place") or ""
    sub = "%s · %s｜农历 %s%s" % (e(sex), e(solar), e(lunar), (" · " + e(place)) if place else "")

    header = (
        '<header class="hdr">'
        '<div class="seal two">合参</div>'
        '<div class="hdr-title"><h1>八字 · 紫微 综合印证</h1><div class="hdr-sub">%s</div></div>'
        '<div class="hdr-right"><div class="brand">三命合参 · sanming-hecan</div>'
        '<div>v%s · 分析年 %s</div><div class="stamp">%s</div></div>'
        '</header>' % (sub, e(_txt(meta.get("version"), "—")), e(ay or "—"), e(stamp)))

    hero = (
        '<section class="zh-hero">'
        '<h2 class="archetype">%s</h2>'
        '%s'
        '<div class="consistency %s">%s</div>'
        '</section>' % (
            e(archetype), ('<div class="axis-oneliner">%s</div>' % e(oneliner)) if oneliner else "",
            cons_cls, e(cons_txt)))

    disc = ("本海报由 AI 依据本地排盘事实（八字 enrich 算法补层 + 紫微安星引擎）交叉印证生成，仅供文化研究与娱乐参考，"
            "不构成任何决策依据；置信度为 AI 对符号层面判断的自评。") if ai_mode else (
            "本海报为本地事实版：由算法层与安星引擎的盘面事实直接排版（非 AI 断语），仅供文化研究与娱乐参考，"
            "不构成任何决策依据；交叉印证结论请生成综合印证后查看。")
    footer = (
        '<div class="foot"><div class="disc">%s</div>'
        '<div class="row"><span>三命合参 · sanming-hecan v%s · %s · %s</span>'
        '<span>仅供文化研究与娱乐参考 · 不构成决策依据</span></div></div>' % (
            e(disc), e(_txt(meta.get("version"), "—")), e(_txt(meta.get("analysis_datetime"), "")),
            "AI 交叉印证海报" if ai_mode else "本地事实海报"))

    body = '<div class="poster zonghe-poster">%s%s%s%s%s</div>' % (
        header, hero, _pan_pair_html(chart), body_sections, footer)
    return body


# ---------------------------------------------------------------------------
# 对外入口
# ---------------------------------------------------------------------------

POSTER_TYPES = ("bazi", "ziwei", "zonghe")


def render_poster(chart: dict, ptype: str, poster=None) -> dict:
    """渲染指定类型海报 → {ok, type, mode, html, filename, disclaimer}。"""
    t = (ptype or "").strip().lower()
    if t not in POSTER_TYPES:
        raise ValueError("海报类型只能取：bazi / ziwei / zonghe")
    slug = _solar_slug(chart)
    if t == "bazi":
        body = render_bazi_poster(chart)
        title = "八字命盘 · %s" % slug
        html_text = _wrap("bazi-pan.html", "bazi-pan.css", title, body)
        fname = "sanming-bazi-%s.html" % slug
        mode = "local"
    elif t == "ziwei":
        body = render_ziwei_poster(chart)
        title = "紫微斗数命盘 · %s" % slug
        html_text = _wrap("ziwei-pan.html", "ziwei-pan.css", title, body)
        fname = "sanming-ziwei-%s.html" % slug
        mode = "local"
    else:
        raw = poster if isinstance(poster, dict) and poster else None
        body = render_zonghe_poster(chart, raw)
        norm = normalize_poster(raw) if raw else None
        title = "%s · 八字紫微综合印证" % ((norm["meta"]["archetype_name"] if norm else "三命合参"))
        html_text = _wrap("zonghe-poster.html", "zonghe-poster.css", title, body)
        fname = "sanming-zonghe-%s.html" % slug
        mode = "ai" if raw else "local"
    return {
        "ok": True,
        "type": t,
        "mode": mode,
        "html": html_text,
        "filename": fname,
        "disclaimer": "本海报仅供文化研究与娱乐参考，不构成任何决策依据。",
    }
