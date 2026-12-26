# -*- coding: utf-8 -*-
"""八字算法补层（enrichBazi 的 Python 移植）。

融合自 dzcmemory-web/bazi-ziwei-skills 的 calculator/bazi-enrich：
在 bazi_core 的四柱结果之上追加「排盘引擎未算」的补充字段：
自坐 / 星运 / 纳音 / 五行旺相休囚死 / 五行统计（明现 + 含藏干）/
调候用神（穷通宝鉴 120 格）/ 格局 / 旺衰评分 / 天干关系 / 地支关系
（含拱合、拱会、暗合）/ 整柱（盖头、截脚、天地同气）。

本模块只做「算法层补字段」，与 bazi_view.py 一样不做人事断语；
所有字段都只是传统子平口径下的参考信号，不代替命理师综合判断。
"""
from __future__ import annotations

try:
    from . import bazi_core as bc
except ImportError:  # pragma: no cover
    import bazi_core as bc  # type: ignore

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
GAN_WX = dict(zip(GAN, "木木火火土土金金水水"))
ZHI_WX = {"子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
          "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水"}
WX_LIST = ["木", "火", "土", "金", "水"]
SHENG = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
KE = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}

PILLARS = ("年", "月", "日", "时")
PILLAR_KEY = {"年": "year", "月": "month", "日": "day", "时": "hour"}
ROLE_NAMES = ("本气", "中气", "余气")

# 地支藏干（沿用 bazi_core 同一张表，补上本气/中气/余气角色）
ZHI_CANG_GAN = {
    z: [(g, ROLE_NAMES[i]) for i, (g, _wx) in enumerate(rows)]
    for z, rows in bc.CANGGAN.items()
}

# 十二长生：阳干顺行、阴干逆行
CHANGSHENG_START = {"甲": "亥", "丙": "寅", "戊": "寅", "庚": "巳", "壬": "申",
                    "乙": "午", "丁": "酉", "己": "酉", "辛": "子", "癸": "卯"}
CHANGSHENG_ORDER = ["长生", "沐浴", "冠带", "临官", "帝旺", "衰", "病", "死", "墓", "绝", "胎", "养"]

# 天干五合：甲己合土、乙庚合金、丙辛合水、丁壬合木、戊癸合火
GAN_HE_PAIRS = [("甲", "己", "土"), ("乙", "庚", "金"), ("丙", "辛", "水"),
                ("丁", "壬", "木"), ("戊", "癸", "火")]

# 地支关系表
LIU_CHONG = [("子", "午"), ("丑", "未"), ("寅", "申"), ("卯", "酉"), ("辰", "戌"), ("巳", "亥")]
LIU_HE = [("子", "丑"), ("寅", "亥"), ("卯", "戌"), ("辰", "酉"), ("巳", "申"), ("午", "未")]
LIU_HAI = [("子", "未"), ("丑", "午"), ("寅", "巳"), ("卯", "辰"), ("申", "亥"), ("酉", "戌")]
SAN_HE = [(["申", "子", "辰"], "水"), (["亥", "卯", "未"], "木"),
          (["寅", "午", "戌"], "火"), (["巳", "酉", "丑"], "金")]
SAN_HUI = [(["寅", "卯", "辰"], "木"), (["巳", "午", "未"], "火"),
           (["申", "酉", "戌"], "金"), (["亥", "子", "丑"], "水")]
XIANG_XING = [(["子", "卯"], "无礼之刑"), (["寅", "巳", "申"], "恃势之刑"),
              (["丑", "戌", "未"], "无恩之刑")]
ZI_XING = ["辰", "午", "酉", "亥"]

# 调候用神：穷通宝鉴 120 格（日干 × 月支），主用神在前
TIAO_HOU = {
    "甲": {"子": ["丁", "庚", "丙"], "丑": ["丁", "庚", "丙"], "寅": ["丙", "癸"],
           "卯": ["庚", "丙", "丁", "戊", "己"], "辰": ["庚", "丁", "壬"], "巳": ["癸", "丁", "庚"],
           "午": ["癸", "丁", "庚"], "未": ["癸", "丁", "庚"], "申": ["庚", "丁", "壬"],
           "酉": ["庚", "丙", "丁"], "戌": ["庚", "甲", "壬", "癸"], "亥": ["庚", "丁", "戊", "丙"]},
    "乙": {"子": ["丙", "戊"], "丑": ["丙"], "寅": ["丙", "癸"],
           "卯": ["丙", "癸"], "辰": ["癸", "丙", "戊"], "巳": ["癸"],
           "午": ["癸", "丙"], "未": ["癸", "丙"], "申": ["丙", "癸", "己"],
           "酉": ["癸", "丁", "丙"], "戌": ["癸", "辛"], "亥": ["丙", "戊"]},
    "丙": {"子": ["壬", "戊", "己"], "丑": ["壬", "甲"], "寅": ["壬", "庚"],
           "卯": ["壬", "己"], "辰": ["壬", "甲"], "巳": ["壬", "庚", "癸"],
           "午": ["壬", "庚"], "未": ["壬", "庚"], "申": ["壬", "戊"],
           "酉": ["壬", "癸"], "戌": ["甲", "壬"], "亥": ["甲", "戊", "庚", "壬"]},
    "丁": {"子": ["甲", "庚"], "丑": ["甲", "庚"], "寅": ["庚", "壬"],
           "卯": ["庚", "甲"], "辰": ["甲", "庚"], "巳": ["甲", "庚"],
           "午": ["壬", "庚", "癸"], "未": ["甲", "壬", "庚"], "申": ["甲", "庚", "丙", "戊"],
           "酉": ["甲", "庚", "丙", "戊"], "戌": ["甲", "庚", "戊"], "亥": ["甲", "庚"]},
    "戊": {"子": ["丙", "甲"], "丑": ["丙", "甲"], "寅": ["丙", "甲", "癸"],
           "卯": ["丙", "甲", "癸"], "辰": ["甲", "丙", "癸"], "巳": ["甲", "丙", "癸"],
           "午": ["壬", "甲", "丙"], "未": ["癸", "丙", "甲"], "申": ["丙", "癸", "甲"],
           "酉": ["丙", "癸"], "戌": ["甲", "丙", "癸"], "亥": ["甲", "丙"]},
    "己": {"子": ["丙", "甲", "戊"], "丑": ["丙", "甲", "戊"], "寅": ["丙", "庚", "甲"],
           "卯": ["甲", "癸", "丙"], "辰": ["丙", "癸", "甲"], "巳": ["癸", "丙"],
           "午": ["癸", "丙"], "未": ["癸", "丙"], "申": ["丙", "癸"],
           "酉": ["丙", "癸"], "戌": ["甲", "丙", "癸"], "亥": ["丙", "甲", "戊"]},
    "庚": {"子": ["丁", "甲", "丙"], "丑": ["丙", "丁", "甲"], "寅": ["丙", "甲", "壬"],
           "卯": ["丁", "甲", "庚", "丙"], "辰": ["甲", "丁", "壬", "癸"], "巳": ["壬", "戊", "丙", "丁"],
           "午": ["壬", "癸"], "未": ["丁", "甲"], "申": ["丁", "甲"],
           "酉": ["丁", "甲", "丙"], "戌": ["甲", "壬"], "亥": ["丁", "丙"]},
    "辛": {"子": ["丙", "戊", "壬", "甲"], "丑": ["丙", "壬", "戊", "己"], "寅": ["己", "壬", "庚"],
           "卯": ["壬", "甲"], "辰": ["壬", "甲"], "巳": ["壬", "甲", "癸"],
           "午": ["壬", "己", "癸"], "未": ["壬", "庚", "甲"], "申": ["壬", "甲", "戊"],
           "酉": ["壬", "甲"], "戌": ["壬", "甲"], "亥": ["壬", "丙"]},
    "壬": {"子": ["戊", "丙"], "丑": ["丙", "丁", "甲"], "寅": ["庚", "丙", "戊"],
           "卯": ["戊", "辛", "庚"], "辰": ["甲", "庚"], "巳": ["壬", "辛", "庚", "癸"],
           "午": ["癸", "庚", "辛"], "未": ["辛", "甲"], "申": ["戊", "丁"],
           "酉": ["甲", "庚"], "戌": ["甲", "丙"], "亥": ["戊", "丙", "庚"]},
    "癸": {"子": ["丙", "辛"], "丑": ["丙", "丁"], "寅": ["辛", "丙"],
           "卯": ["庚", "辛"], "辰": ["丙", "辛", "甲"], "巳": ["辛"],
           "午": ["庚", "辛", "壬", "癸"], "未": ["庚", "辛", "壬", "癸"], "申": ["丁"],
           "酉": ["辛", "丙"], "戌": ["辛", "甲", "壬", "癸"], "亥": ["庚", "辛", "戊", "丁"]},
}

# 六十甲子纳音（三十组）
NAYIN_30 = [
    "海中金", "炉中火", "大林木", "路旁土", "剑锋金", "山头火", "涧下水", "城头土",
    "白蜡金", "杨柳木", "泉中水", "屋上土", "霹雳火", "松柏木", "长流水", "沙中金",
    "山下火", "平地木", "壁上土", "金箔金", "覆灯火", "天河水", "大驿土", "钗钏金",
    "桑柘木", "大溪水", "沙中土", "天上火", "石榴木", "大海水",
]

SHISHEN_TO_GE = {
    "比肩": "比肩格", "劫财": "劫财格", "食神": "食神格", "伤官": "伤官格",
    "偏财": "偏财格", "正财": "正财格", "七杀": "七杀格", "正官": "正官格",
    "偏印": "偏印格", "正印": "正印格",
}

DISCLAIMER = (
    "算法补层（格局 / 旺衰 / 调候 / 五行统计 / 干支关系 / 整柱 / 自坐）按通行子平口径由程序推算，"
    "属参考信号：格局与旺衰为各家流派通行简化算法，边界情况（旺衰临界、格局模糊、缺时辰）置信度会标低，"
    "不代替命理师综合判断；与排盘事实的干支、十神冲突时，以事实为准。"
)


# ---------------------------------------------------------------------------
# 基础函数
# ---------------------------------------------------------------------------

def shengke(a: str, b: str) -> str:
    if a == b:
        return "同"
    if SHENG.get(a) == b:
        return "生"
    if KE.get(a) == b:
        return "克"
    if SHENG.get(b) == a:
        return "被生"
    if KE.get(b) == a:
        return "被克"
    return "同"


def get_shishen(day_gan: str, target: str) -> str:
    """以日干为基准的十神（与技能仓库口径一致：七杀 / 偏财 / 正印…）。"""
    dm_wx, dm_yy = GAN_WX[day_gan], GAN.index(day_gan) % 2
    t_wx, t_yy = GAN_WX[target], GAN.index(target) % 2
    same = dm_yy == t_yy
    rel = shengke(dm_wx, t_wx)
    if rel == "同":
        return "比肩" if same else "劫财"
    if rel == "生":
        return "食神" if same else "伤官"
    if rel == "克":
        return "偏财" if same else "正财"
    if rel == "被克":
        return "七杀" if same else "正官"
    return "偏印" if same else "正印"


def get_changsheng(gan: str, zhi: str) -> str:
    if gan not in CHANGSHENG_START or zhi not in ZHI:
        return "—"
    start = ZHI.index(CHANGSHENG_START[gan])
    idx = ZHI.index(zhi)
    if GAN.index(gan) % 2 == 0:  # 阳干顺行
        step = (idx - start) % 12
    else:  # 阴干逆行
        step = (start - idx) % 12
    return CHANGSHENG_ORDER[step]


def get_tiaohou(day_gan: str, month_zhi: str) -> list[str]:
    return list(TIAO_HOU.get(day_gan, {}).get(month_zhi, []))


def nayin_of(gan: str, zhi: str) -> str:
    if gan not in GAN or zhi not in ZHI:
        return "—"
    g, z = GAN.index(gan), ZHI.index(zhi)
    if (g - z) % 2 != 0:
        return "—"
    idx = (g * 6 - z * 5) % 60  # 六十甲子序号（0=甲子）
    return NAYIN_30[idx // 2]


def wuxing_month_status(month_zhi: str) -> dict:
    month_wx = ZHI_WX[month_zhi]
    out = {}
    for wx in WX_LIST:
        rel = shengke(month_wx, wx)
        out[wx] = {"同": "旺", "生": "相", "被生": "休", "被克": "囚", "克": "死"}.get(rel, "—")
    return out


# ---------------------------------------------------------------------------
# 五行统计
# ---------------------------------------------------------------------------

def count_wuxing(si_zhu: dict, day_master: str) -> dict:
    surface = {w: 0 for w in WX_LIST}
    with_canggan = {w: 0.0 for w in WX_LIST}
    for p in PILLARS:
        item = si_zhu.get(p)
        if not item:
            continue
        gan, zhi = item["gan"], item["zhi"]
        surface[GAN_WX[gan]] += 1
        surface[ZHI_WX[zhi]] += 1
        with_canggan[GAN_WX[gan]] += 1
        for cg, role in ZHI_CANG_GAN[zhi]:
            w = 1.0 if role == "本气" else 0.5 if role == "中气" else 0.3
            with_canggan[GAN_WX[cg]] += w
    with_canggan = {w: round(v, 2) for w, v in with_canggan.items()}
    missing = [w for w in WX_LIST if surface[w] == 0]
    max_count = max(surface.values()) if surface else 0
    strongest = [w for w in WX_LIST if surface[w] == max_count]

    rep_gan = {"木": "甲", "火": "丙", "土": "戊", "金": "庚", "水": "壬"}
    groups = {}
    for wx in WX_LIST:
        ss = get_shishen(day_master, rep_gan[wx])
        if ss in ("比肩", "劫财"):
            group = "比劫"
        elif ss in ("食神", "伤官"):
            group = "食伤"
        elif ss in ("偏财", "正财"):
            group = "财"
        elif ss in ("七杀", "正官"):
            group = "官杀"
        else:
            group = "印"
        groups[wx] = {"group": group, "count": surface[wx]}
    return {
        "surface": surface,
        "with_canggan": with_canggan,
        "missing": missing,
        "strongest": strongest,
        "shishen_groups": groups,
    }


# ---------------------------------------------------------------------------
# 旺衰评分
# ---------------------------------------------------------------------------

def _score_month_order(dm: str, month_zhi: str) -> tuple[float, str]:
    cang = ZHI_CANG_GAN[month_zhi]
    benqi = cang[0][0]
    ss = get_shishen(dm, benqi)
    extra = 0.0
    extra_desc = []
    for cg, _role in cang[1:]:
        ss_y = get_shishen(dm, cg)
        if ss_y in ("比肩", "劫财"):
            extra += 1
            extra_desc.append("月余气%s比劫+1" % cg)
        elif ss_y in ("正印", "偏印"):
            extra += 0.7
            extra_desc.append("月余气%s印+0.7" % cg)
    base_map = {
        "比肩": (5, "建禄/月刃"), "劫财": (5, "建禄/月刃"),
        "正印": (3, ""), "偏印": (3, ""),
        "食神": (-3, ""), "伤官": (-3, ""),
        "正官": (-4, ""), "七杀": (-4, ""),
        "偏财": (-5, ""), "正财": (-5, ""),
    }
    base, suffix = base_map.get(ss, (0, ""))
    base_desc = "月支本气%s=%s%s %+g" % (benqi, ss, ("(" + suffix + ")") if suffix else "", base)
    return base + extra, "; ".join([base_desc] + extra_desc)


def _score_changsheng(dm: str, month_zhi: str) -> tuple[int, str]:
    cs = get_changsheng(dm, month_zhi)
    if cs in ("长生", "帝旺"):
        s = 2
    elif cs in ("临官", "冠带"):
        s = 1
    elif cs in ("沐浴", "衰"):
        s = 0
    elif cs in ("病", "死"):
        s = -1
    else:
        s = -3
    return s, "日主%s在月支%s为%s (%+d)" % (dm, month_zhi, cs, s)


def _score_ground(dm: str, si_zhu: dict) -> tuple[float, list[str]]:
    total = 0.0
    desc = []
    for p in ("年", "日", "时"):
        item = si_zhu.get(p)
        if not item:
            continue
        zhi = item["zhi"]
        for cg, role in ZHI_CANG_GAN[zhi]:
            ss = get_shishen(dm, cg)
            if ss in ("比肩", "劫财"):
                v = 2 if role == "本气" else 0.8 if role == "中气" else 0.5
                total += v
                desc.append("%s支%s藏%s(%s, %s) +%g" % (p, zhi, cg, ss, role, v))
            elif ss in ("正印", "偏印"):
                v = 1 if role == "本气" else 0.5 if role == "中气" else 0.3
                total += v
                desc.append("%s支%s藏%s(%s, %s) +%g" % (p, zhi, cg, ss, role, v))
    return total, desc


def _score_stems(dm: str, si_zhu: dict) -> tuple[float, list[str]]:
    total = 0.0
    desc = []
    for p in ("年", "月", "时"):
        item = si_zhu.get(p)
        if not item:
            continue
        gan = item["gan"]
        ss = get_shishen(dm, gan)
        v = 0.0
        if ss in ("比肩", "劫财"):
            v = 1
        elif ss in ("正印", "偏印"):
            v = 0.7
        elif ss in ("食神", "伤官"):
            v = -0.5
        elif ss in ("正财", "偏财"):
            v = -1
        elif ss in ("正官", "七杀"):
            v = -1.5
        total += v
        desc.append("%s干%s(%s) %+g" % (p, gan, ss, v))
    return total, desc


def judge_wangshuai(si_zhu: dict) -> dict:
    dm = si_zhu["日"]["gan"]
    month_zhi = si_zhu["月"]["zhi"]
    month_score, month_desc = _score_month_order(dm, month_zhi)
    cs_score, cs_desc = _score_changsheng(dm, month_zhi)
    ground_score, ground_desc = _score_ground(dm, si_zhu)
    stems_score, stems_desc = _score_stems(dm, si_zhu)
    score = round(month_score + cs_score + ground_score + stems_score, 2)

    if score >= 8:
        verdict = "极旺(可能从强)"
    elif score >= 3:
        verdict = "偏旺"
    elif score > -2.5:
        verdict = "中和"
    elif score > -8:
        verdict = "偏弱"
    else:
        verdict = "极弱(可能从弱)"

    dist = min(abs(score - 3), abs(score + 2.5), abs(score - 8), abs(score + 8))
    confidence = "高" if dist > 2 else "中" if dist > 0.8 else "低"
    return {
        "score": score,
        "verdict": verdict,
        "confidence": confidence,
        "breakdown": {
            "deling": round(month_score, 2),
            "changsheng": cs_score,
            "dedi": round(ground_score, 2),
            "deshi": round(stems_score, 2),
            "details": [month_desc, cs_desc] + ground_desc + stems_desc,
        },
    }


# ---------------------------------------------------------------------------
# 格局
# ---------------------------------------------------------------------------

def judge_geju(si_zhu: dict) -> dict:
    dm = si_zhu["日"]["gan"]
    month_zhi = si_zhu["月"]["zhi"]
    cang = ZHI_CANG_GAN[month_zhi]
    benqi = cang[0][0]
    benqi_ss = get_shishen(dm, benqi)
    other_gans = [si_zhu[p]["gan"] for p in ("年", "月", "时") if si_zhu.get(p)]
    tougan = [cg for cg, _role in cang if cg in other_gans]
    notes: list[str] = []
    confidence = "高"

    if month_zhi in ("子", "午", "卯", "酉"):
        primary = SHISHEN_TO_GE[benqi_ss]
        basis = "月支%s本气%s(%s) — 纯气月支直接立格" % (month_zhi, benqi, benqi_ss)
    else:
        tou_ss = [{"gan": g, "ss": get_shishen(dm, g)} for g in tougan]
        tou_ss = [x for x in tou_ss if x["ss"] not in ("比肩", "劫财")]
        if tou_ss:
            benqi_tou = next((x for x in tou_ss if x["gan"] == benqi), None)
            if benqi_tou:
                primary = SHISHEN_TO_GE[benqi_tou["ss"]]
                basis = "月支%s本气%s透干 (%s)" % (month_zhi, benqi, benqi_tou["ss"])
            else:
                first = tou_ss[0]
                primary = SHISHEN_TO_GE[first["ss"]]
                basis = "月支%s藏干%s透干 (%s)" % (month_zhi, first["gan"], first["ss"])
                confidence = "中"
                notes.append("月支本气%s未透,取藏干%s立格(%s格)" % (benqi, first["gan"], first["ss"]))
        else:
            primary = SHISHEN_TO_GE[benqi_ss]
            basis = "月支%s本气%s(%s) — 本气未透,以本气论格" % (month_zhi, benqi, benqi_ss)
            if benqi_ss not in ("比肩", "劫财"):
                confidence = "中"

    if benqi_ss == "比肩":
        primary = "比肩格"
        basis = "月支本气%s=日主同行(比肩) — 比肩格" % benqi
        confidence = "高"
        notes = []
        cs = get_changsheng(dm, month_zhi)
        if cs == "临官":
            notes.append("日干%s在月支%s为临官 — 传统称“建禄格”" % (dm, month_zhi))
        else:
            notes.append("日干%s在月支%s为%s(非临官) — 传统子平派不立建禄, 现代按比肩格论" % (dm, month_zhi, cs))
    elif benqi_ss == "劫财":
        primary = "劫财格"
        basis = "月支本气%s=日主劫财 — 劫财格" % benqi
        confidence = "高"
        notes = []
        cs = get_changsheng(dm, month_zhi)
        if cs == "帝旺":
            yy = "阳" if GAN.index(dm) % 2 == 0 else "阴"
            trad = "羊刃格" if yy == "阳" else "月刃格(阴干月刃有争议)"
            notes.append("日干%s在月支%s为帝旺 — 传统称“%s”" % (dm, month_zhi, trad))
        else:
            notes.append("日干%s在月支%s为%s(非帝旺) — 传统不立月刃, 现代按劫财格论" % (dm, month_zhi, cs))

    return {"primary": primary, "basis": basis, "tougan": tougan,
            "confidence": confidence, "notes": notes}


# ---------------------------------------------------------------------------
# 天干关系 / 地支关系 / 整柱
# ---------------------------------------------------------------------------

def detect_gan_relations(gans: dict) -> list[dict]:
    out = []
    items = [(p, gans[p]) for p in PILLARS if gans.get(p)]
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            pa, ga = items[i]
            pb, gb = items[j]
            he = next((h for h in GAN_HE_PAIRS
                       if (h[0] == ga and h[1] == gb) or (h[0] == gb and h[1] == ga)), None)
            if he:
                out.append({"type": "天干合", "gans": [ga, gb], "pillars": [pa, pb],
                            "detail": "%s%s合%s" % (he[0], he[1], he[2])})
                continue
            rel = shengke(GAN_WX[ga], GAN_WX[gb])
            if rel in ("克", "被克"):
                out.append({"type": "天干相克", "gans": [ga, gb], "pillars": [pa, pb]})
    return out


def detect_zhi_relations(zhis: dict) -> list[dict]:
    out: list[dict] = []
    items = [(p, zhis[p]) for p in PILLARS if zhis.get(p)]
    pairs = [(items[i], items[j]) for i in range(len(items)) for j in range(i + 1, len(items))]

    for a, b in pairs:
        for x, y in LIU_CHONG:
            if (a[1] == x and b[1] == y) or (a[1] == y and b[1] == x):
                out.append({"type": "六冲", "zhi": [a[1], b[1]], "pillars": [a[0], b[0]]})
    for a, b in pairs:
        for x, y in LIU_HE:
            if (a[1] == x and b[1] == y) or (a[1] == y and b[1] == x):
                out.append({"type": "六合", "zhi": [a[1], b[1]], "pillars": [a[0], b[0]]})
    for a, b in pairs:
        for x, y in LIU_HAI:
            if (a[1] == x and b[1] == y) or (a[1] == y and b[1] == x):
                out.append({"type": "六害", "zhi": [a[1], b[1]], "pillars": [a[0], b[0]]})

    for trio, name in XIANG_XING:
        matches = [it for it in items if it[1] in trio]
        distinct = []
        for _p, z in matches:
            if z not in distinct:
                distinct.append(z)
        if len(trio) == 2:
            if len(distinct) == 2:
                out.append({"type": "相刑", "zhi": distinct,
                            "pillars": [m[0] for m in matches], "detail": name})
        elif len(distinct) >= 2:
            out.append({"type": "相刑", "zhi": distinct,
                        "pillars": [m[0] for m in matches],
                        "detail": name + ("(全)" if len(distinct) == 3 else "(半)")})

    for zx in ZI_XING:
        matches = [it for it in items if it[1] == zx]
        if len(matches) >= 2:
            out.append({"type": "自刑", "zhi": [zx, zx], "pillars": [m[0] for m in matches]})

    for trio, wx in SAN_HE:
        present = [it for it in items if it[1] in trio]
        distinct = []
        for _p, z in present:
            if z not in distinct:
                distinct.append(z)
        if len(distinct) == 3:
            out.append({"type": "三合", "zhi": distinct, "pillars": [m[0] for m in present],
                        "detail": "三合%s局" % wx})
        elif len(distinct) == 2:
            missing = next(z for z in trio if z not in distinct)
            out.append({"type": "拱合", "zhi": distinct, "pillars": [m[0] for m in present],
                        "detail": "拱合%s(%s局)" % (missing, wx)})
    for trio, wx in SAN_HUI:
        present = [it for it in items if it[1] in trio]
        distinct = []
        for _p, z in present:
            if z not in distinct:
                distinct.append(z)
        if len(distinct) == 3:
            out.append({"type": "三会", "zhi": distinct, "pillars": [m[0] for m in present],
                        "detail": "三会%s方" % wx})
        elif len(distinct) == 2:
            missing = next(z for z in trio if z not in distinct)
            out.append({"type": "拱会", "zhi": distinct, "pillars": [m[0] for m in present],
                        "detail": "拱会%s(%s方)" % (missing, wx)})

    explicit_types = {"六冲", "六合", "六害", "三合", "三会", "拱合", "拱会", "相刑", "自刑"}

    def has_explicit(za: str, zb: str) -> bool:
        return any(r["type"] in explicit_types and za in r["zhi"] and zb in r["zhi"] for r in out)

    he_map = {}
    for x, y, _el in GAN_HE_PAIRS:
        he_map[x] = y
        he_map[y] = x
    for a, b in pairs:
        if a[1] == b[1] or has_explicit(a[1], b[1]):
            continue
        a_gans = [cg for cg, _r in ZHI_CANG_GAN[a[1]]]
        b_gans = [cg for cg, _r in ZHI_CANG_GAN[b[1]]]
        hits = []
        for ag in a_gans:
            for bg in b_gans:
                if he_map.get(ag) == bg:
                    hits.append("%s%s合" % (ag, bg))
        if hits:
            out.append({"type": "暗合", "zhi": [a[1], b[1]], "pillars": [a[0], b[0]],
                        "detail": "、".join(hits)})
    return out


def judge_pillars(si_zhu: dict) -> list[dict]:
    out = []
    for p in PILLARS:
        item = si_zhu.get(p)
        if not item:
            continue
        gan, zhi = item["gan"], item["zhi"]
        rel = shengke(GAN_WX[gan], ZHI_WX[zhi])
        verdict = {"克": "盖头", "被克": "截脚", "生": "天干生地支",
                   "被生": "地支生天干", "同": "天地同气"}.get(rel, "天地同气")
        out.append({"pillar": p, "gan": gan, "zhi": zhi, "verdict": verdict})
    return out


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

def enrich_bazi(si_zhu: dict) -> dict:
    """si_zhu: {"年": {"gan": .., "zhi": ..}, "月": ..., "日": ..., "时": ... 或 None}。"""
    si = {p: si_zhu.get(p) for p in PILLARS if si_zhu.get(p)}
    if "日" not in si or not si["日"] or not si["月"]:
        return {"available": False, "note": "四柱不足，无法计算算法补层"}
    dm = si["日"]["gan"]
    month_zhi = si["月"]["zhi"]

    zizuo, xingyun, nayin = {}, {}, {}
    for p in PILLARS:
        item = si.get(p)
        if not item:
            continue
        zizuo[p] = get_changsheng(item["gan"], item["zhi"])
        xingyun[p] = get_changsheng(dm, item["zhi"])
        nayin[p] = nayin_of(item["gan"], item["zhi"])

    note = "" if len(si) == 4 else "时柱缺失：算法补层按年、月、日三柱计算，格局、旺衰、五行统计与关系均不含时柱。"

    return {
        "available": True,
        "zizuo": zizuo,
        "xingyun": xingyun,
        "nayin": nayin,
        "wuxing_wangxiang": wuxing_month_status(month_zhi),
        "wuxing_stats": count_wuxing(si, dm),
        "tiaohou": get_tiaohou(dm, month_zhi),
        "geju": judge_geju(si),
        "wangshuai": judge_wangshuai(si),
        "gan_relations": detect_gan_relations({p: si[p]["gan"] for p in si}),
        "zhi_relations": detect_zhi_relations({p: si[p]["zhi"] for p in si}),
        "pillar_verdicts": judge_pillars(si),
        "note": note,
        "disclaimer": DISCLAIMER,
    }


# ---------------------------------------------------------------------------
# 文本格式化（供事实单 / 提示词 / 树状文本复用）
# ---------------------------------------------------------------------------

def format_enrich_lines(enrich: dict) -> list[str]:
    if not isinstance(enrich, dict) or not enrich.get("available"):
        return []
    out = ["【算法补层 · 参考信号】"]
    gj = enrich.get("geju") or {}
    if gj:
        out.append("格局：%s（置信度 %s）；依据：%s" % (
            gj.get("primary", "—"), gj.get("confidence", "—"), gj.get("basis", "—")))
        if gj.get("tougan"):
            out.append("月令透干：" + "、".join(gj["tougan"]))
        for n in gj.get("notes") or []:
            out.append("格局备注：" + n)
    ws = enrich.get("wangshuai") or {}
    if ws:
        bd = ws.get("breakdown") or {}
        out.append("旺衰：%s（score=%s，置信度 %s）；四维：得令 %s / 长生 %s / 得地 %s / 得势 %s" % (
            ws.get("verdict", "—"), ws.get("score", "—"), ws.get("confidence", "—"),
            bd.get("deling", "—"), bd.get("changsheng", "—"),
            bd.get("dedi", "—"), bd.get("deshi", "—")))
        if bd.get("details"):
            out.append("旺衰明细：" + "；".join(bd["details"]))
    if enrich.get("tiaohou"):
        out.append("调候用神（穷通宝鉴口径）：" + "、".join(enrich["tiaohou"]))
    wx = enrich.get("wuxing_wangxiang") or {}
    if wx:
        out.append("月令五行旺相休囚死：" + "、".join("%s%s" % (k, wx.get(k, "—")) for k in WX_LIST))
    st = enrich.get("wuxing_stats") or {}
    if st:
        out.append("五行统计（明现：天干+地支本气）：" + "、".join(
            "%s%s" % (k, st.get("surface", {}).get(k, 0)) for k in WX_LIST))
        out.append("五行统计（含藏干权重 本气1/中气0.5/余气0.3）：" + "、".join(
            "%s%s" % (k, st.get("with_canggan", {}).get(k, 0)) for k in WX_LIST))
        if st.get("missing"):
            out.append("五行缺失（明现口径）：" + "、".join(st["missing"]))
        if st.get("strongest"):
            out.append("最旺五行（明现口径）：" + "、".join(st["strongest"]))
        groups = st.get("shishen_groups") or {}
        if groups:
            out.append("五行十神归类：" + "；".join(
                "%s=%s(%s)" % (k, groups[k].get("group", ""), groups[k].get("count", 0))
                for k in WX_LIST if k in groups))
    zz = enrich.get("zizuo") or {}
    if zz:
        out.append("自坐（每柱天干在自身地支的长生）：" + "；".join("%s %s" % (k, zz[k]) for k in zz))
    xy = enrich.get("xingyun") or {}
    if xy:
        out.append("星运（日主在各柱地支的长生）：" + "；".join("%s %s" % (k, xy[k]) for k in xy))
    ny = enrich.get("nayin") or {}
    if ny:
        out.append("纳音：" + "；".join("%s %s" % (k, ny[k]) for k in ny))
    gr = enrich.get("gan_relations") or []
    if gr:
        out.append("天干关系（补层）：" + "；".join(
            "%s %s（%s柱）%s" % (r.get("type", ""), "".join(r.get("gans") or []),
                               "、".join(r.get("pillars") or []),
                               ("：" + r["detail"]) if r.get("detail") else "") for r in gr))
    else:
        out.append("天干关系（补层）：未见天干五合或相克")
    zr = enrich.get("zhi_relations") or []
    if zr:
        parts = []
        for r in zr:
            txt = "%s %s（%s柱）" % (r.get("type", ""), "".join(r.get("zhi") or []),
                                    "、".join(r.get("pillars") or []))
            if r.get("detail"):
                txt += "：" + r["detail"]
            parts.append(txt)
        out.append("地支关系（补层，含拱合/拱会/暗合）：" + "；".join(parts))
    else:
        out.append("地支关系（补层）：未见刑冲合害、拱合拱会或暗合")
    pv = enrich.get("pillar_verdicts") or []
    if pv:
        out.append("整柱判定：" + "；".join(
            "%s柱 %s%s %s" % (p.get("pillar", ""), p.get("gan", ""), p.get("zhi", ""), p.get("verdict", ""))
            for p in pv))
    if enrich.get("note"):
        out.append("补层说明：" + enrich["note"])
    if enrich.get("disclaimer"):
        out.append("补层声明：" + enrich["disclaimer"])
    return out
