# -*- coding: utf-8 -*-
"""六爻纳甲排盘核心（纯标准库，京房八宫纳甲法）。

依据：
- 八宫卦次序、世应：京房八宫法（通行《卜筮正宗》《增删卜易》）。
- 纳甲：乾纳甲壬、坤纳乙癸、震纳庚、巽纳辛、坎纳戊、离纳己、艮纳丙、兑纳丁；
  内卦前三爻，外卦后三爻。
- 六亲：以本卦卦宫五行为“我”，生克制化定父母、兄弟、子孙、妻财、官鬼。
- 六神：按日干起青龙、朱雀、勾陈、螣蛇、白虎、玄武。
- 月建、日辰、旬空、月破、动变回头生克等，为《增删卜易》常用判断依据。
- 用神：按问事类别取六亲（或世爻）；原神、忌神、仇神按六亲相生相克推导。

本模块只给排盘与关系事实，不自动断吉凶；断卦须看用神旺衰、动静、
生克冲合、月日制化与卦爻辞。
"""
from __future__ import annotations

import json
import secrets
from datetime import date, datetime, timedelta
from pathlib import Path

try:
    from . import bazi_core as bc
except ImportError:  # pragma: no cover
    import bazi_core as bc  # type: ignore

ASSET_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "classics"
ZHOUYI_PATH = ASSET_DIR / "zhouyi.json"

# 八卦：自下而上三爻（1=阳，0=阴）
TRIGRAM_BITS_BOTTOM = {
    "乾": "111", "兑": "110", "离": "101", "震": "100",
    "巽": "011", "坎": "010", "艮": "001", "坤": "000",
}
BITS_TO_TRIGRAM_BOTTOM = {v: k for k, v in TRIGRAM_BITS_BOTTOM.items()}
# 纳甲：八卦 -> (内卦三爻干支, 外卦三爻干支) 自初爻至上爻
NAJIA = {
    "乾": (["甲子", "甲寅", "甲辰"], ["壬午", "壬申", "壬戌"]),
    "坤": (["乙未", "乙巳", "乙卯"], ["癸丑", "癸亥", "癸酉"]),
    "震": (["庚子", "庚寅", "庚辰"], ["庚午", "庚申", "庚戌"]),
    "巽": (["辛丑", "辛亥", "辛酉"], ["辛未", "辛巳", "辛卯"]),
    "坎": (["戊寅", "戊辰", "戊午"], ["戊申", "戊戌", "戊子"]),
    "离": (["己卯", "己丑", "己亥"], ["己酉", "己未", "己巳"]),
    "艮": (["丙辰", "丙午", "丙申"], ["丙戌", "丙子", "丙寅"]),
    "兑": (["丁巳", "丁卯", "丁丑"], ["丁亥", "丁酉", "丁未"]),
}
ZHI_WX = {"子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
          "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水"}
SHENG = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
KE = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
LIUHE = {frozenset(p) for p in [("子", "丑"), ("寅", "亥"), ("卯", "戌"),
                                 ("辰", "酉"), ("巳", "申"), ("午", "未")]}
LIUCHONG = {frozenset(p) for p in [("子", "午"), ("丑", "未"), ("寅", "申"),
                                   ("卯", "酉"), ("辰", "戌"), ("巳", "亥")]}
MONTH_STATE = {
    "寅": ("木", "火", "水", "金", "土"), "卯": ("木", "火", "水", "金", "土"),
    "巳": ("火", "土", "木", "水", "金"), "午": ("火", "土", "木", "水", "金"),
    "申": ("金", "水", "土", "火", "木"), "酉": ("金", "水", "土", "火", "木"),
    "亥": ("水", "木", "金", "土", "火"), "子": ("水", "木", "金", "土", "火"),
    "辰": ("土", "金", "火", "木", "水"), "戌": ("土", "金", "火", "木", "水"),
    "丑": ("土", "金", "火", "木", "水"), "未": ("土", "金", "火", "木", "水"),
}
STATE_NAMES = ["旺", "相", "休", "囚", "死"]
LIUSHEN = ["青龙", "朱雀", "勾陈", "螣蛇", "白虎", "玄武"]
LIUSHEN_START = {"甲": 0, "乙": 0, "丙": 1, "丁": 1, "戊": 2, "己": 3,
                 "庚": 4, "辛": 4, "壬": 5, "癸": 5}
PALACE_ORDER = ["乾", "坎", "艮", "震", "巽", "离", "坤", "兑"]
PALACE_ELEMENT = {"乾": "金", "兑": "金", "离": "火", "震": "木", "巽": "木",
                  "坎": "水", "艮": "土", "坤": "土"}
STAGES = [
    ("本宫", [], 6, 3), ("一世", [1], 1, 4), ("二世", [1, 2], 2, 5),
    ("三世", [1, 2, 3], 3, 6), ("四世", [1, 2, 3, 4], 4, 1),
    ("五世", [1, 2, 3, 4, 5], 5, 2), ("游魂", [1, 2, 3, 5], 4, 1),
    ("归魂", [5], 3, 6),  # 游魂再变下三爻 [1,2,3]：相对本宫只剩第五爻变
]

HEX_BY_KEY = {}          # (upper, lower) -> info
HEX_BY_BITS = {}         # bottom-to-top 6-bit string -> info
HEX_BY_NAME = {}
_ZHOUYI = None


def _init_tables():
    global _ZHOUYI
    if _ZHOUYI is not None:
        return
    data = json.loads(ZHOUYI_PATH.read_text(encoding="utf-8"))
    _ZHOUYI = []
    for i, raw in enumerate(data):
        h = dict(raw)
        h["index"] = i + 1
        _ZHOUYI.append(h)
        HEX_BY_KEY[(h["upper"], h["lower"])] = h
        HEX_BY_NAME[h["name"]] = h
    # 八宫生成
    for pal in PALACE_ORDER:
        tri_bits = TRIGRAM_BITS_BOTTOM[pal]      # 自下而上
        pure = tri_bits + tri_bits               # 初→上 sextet
        for stage_name, flips, shi, ying in STAGES:
            bits = list(pure)
            for ln in flips:
                bits[ln - 1] = "0" if bits[ln - 1] == "1" else "1"
            sext = "".join(bits)                 # 初→上
            lower = BITS_TO_TRIGRAM_BOTTOM[sext[:3]]
            upper = BITS_TO_TRIGRAM_BOTTOM[sext[3:]]
            h = HEX_BY_KEY[(upper, lower)]
            info = {
                "name": h["name"], "full": full_name(h), "upper": upper, "lower": lower,
                "index": h["index"], "palace": pal, "palace_element": PALACE_ELEMENT[pal],
                "stage": stage_name, "shi": shi, "ying": ying,
                "bits_bottom": sext, "gua_ci": h["gua_ci"], "yao_ci": h["yao_ci"],
                "daxiang": h["daxiang"],
            }
            h["liuyao"] = info
            HEX_BY_BITS[sext] = info


def full_name(h):
    special = {"乾": "乾为天", "坤": "坤为地", "震": "震为雷", "巽": "巽为风",
               "坎": "坎为水", "离": "离为火", "艮": "艮为山", "兑": "兑为泽"}
    if h["upper"] == h["lower"]:
        return special[h["upper"]]
    nat = {"乾": "天", "兑": "泽", "离": "火", "震": "雷", "巽": "风", "坎": "水", "艮": "山", "坤": "地"}
    return nat[h["upper"]] + nat[h["lower"]] + h["name"]


def _ensure():
    _init_tables()


def hex_info_by_bits(bits_bottom):
    _ensure()
    return HEX_BY_BITS[bits_bottom]


def hex_info_by_name(name):
    _ensure()
    h = HEX_BY_NAME.get(name)
    if not h:
        raise ValueError("未找到卦名：%s" % name)
    return h["liuyao"]


def hex_info_by_key(upper, lower):
    _ensure()
    return HEX_BY_KEY[(upper, lower)]["liuyao"]


def six_qin(palace_elem, branch_elem):
    """以卦宫五行为我，定六亲。"""
    if branch_elem == palace_elem:
        return "兄弟"
    if SHENG.get(branch_elem) == palace_elem:
        return "父母"
    if SHENG.get(palace_elem) == branch_elem:
        return "子孙"
    if KE.get(palace_elem) == branch_elem:
        return "妻财"
    if KE.get(branch_elem) == palace_elem:
        return "官鬼"
    raise ValueError("bad elements")


def six_qin_element(palace_elem, qin):
    """六亲对应五行。"""
    mapping = {"兄弟": palace_elem}
    for e in "木火土金水":
        if six_qin(palace_elem, e) == qin:
            return e
    raise ValueError(qin)


def _month_branch(dt):
    aware = dt if dt.tzinfo else bc.beijing(dt.year, dt.month, dt.day, dt.hour, dt.minute)
    year_num, y_gan, y_zhi, _ = bc.resolve_year_pillar(aware)
    _, m_zhi, jie_name, _, _, _ = bc.resolve_month_pillar(aware, bc.GAN.index(y_gan))
    return m_zhi, jie_name


def _day_pillar_for_cast(dt, late_zi_forward=True):
    d = dt.date()
    if dt.hour >= 23 and late_zi_forward:
        d = d + timedelta(days=1)
    idx = bc.day_gz_index(d.year, d.month, d.day)
    return bc.GAN[idx % 10], bc.ZHI[idx % 12], d


def _line_najia(upper, lower):
    """返回六爻纳甲（初→上）。"""
    inner = NAJIA[lower][0]
    outer = NAJIA[upper][1]
    return inner + outer


def _flags_for_branch(branch, month_branch, day_branch, xunkong):
    flags = []
    if branch == month_branch:
        flags.append("临月建")
    if frozenset((branch, month_branch)) in LIUCHONG:
        flags.append("月破")
    if frozenset((branch, month_branch)) in LIUHE:
        flags.append("月合")
    if branch == day_branch:
        flags.append("临日辰")
    if frozenset((branch, day_branch)) in LIUCHONG:
        flags.append("日冲")
    if frozenset((branch, day_branch)) in LIUHE:
        flags.append("日合")
    if branch in xunkong:
        flags.append("旬空")
    return flags


def _month_state(month_branch, elem):
    order = MONTH_STATE[month_branch]
    return STATE_NAMES[order.index(elem)]


# 用神取法（按类别）
YONGSHEN_RULES = {
    "求财": {"primary": ["妻财"], "secondary": [], "note": "占求财以妻财为用神，子孙为原神，兄弟为忌神。"},
    "财运": {"primary": ["妻财"], "secondary": ["子孙"], "note": "占财以妻财为用，子孙为财源。"},
    "交易": {"primary": ["妻财"], "secondary": ["世爻"], "note": "交易以妻财为用，兼看世应。"},
    "事业": {"primary": ["官鬼"], "secondary": ["父母"], "note": "事业、职位以官鬼为用，父母为文书、单位、靠山。"},
    "工作": {"primary": ["官鬼"], "secondary": ["父母"], "note": "工作、升迁以官鬼为用，父母为辅。"},
    "功名": {"primary": ["官鬼"], "secondary": ["父母"], "note": "功名以官鬼为用，父母为文书；须看官父旺衰。"},
    "考试": {"primary": ["父母"], "secondary": ["官鬼"], "note": "考试、文书以父母为用，官鬼为辅。"},
    "婚姻男": {"primary": ["妻财"], "secondary": ["世爻", "应爻"], "note": "男占婚姻以妻财为用，世应看双方态度。"},
    "婚姻女": {"primary": ["官鬼"], "secondary": ["世爻", "应爻"], "note": "女占婚姻以官鬼为用，世应看双方态度。"},
    "感情男": {"primary": ["妻财"], "secondary": ["世爻", "应爻"], "note": "男占感情以妻财为用。"},
    "感情女": {"primary": ["官鬼"], "secondary": ["世爻", "应爻"], "note": "女占感情以官鬼为用。"},
    "婚姻": {"primary": ["世爻", "应爻"], "secondary": ["妻财", "官鬼"], "note": "婚姻须先明确性别：男以妻财为用，女以官鬼为用；世应看双方关系。"},
    "感情": {"primary": ["世爻", "应爻"], "secondary": ["妻财", "官鬼"], "note": "感情须先明确性别：男以妻财为用，女以官鬼为用；世应看双方关系。"},
    "疾病": {"primary": ["世爻"], "secondary": ["官鬼", "子孙"], "note": "自占疾病以世爻为用、官鬼为病、子孙为医药；占他人须按六亲取用。"},
    "出行": {"primary": ["世爻"], "secondary": ["父母", "子孙"], "note": "占出行以世爻为用，兼看父母（车船、行李）与子孙（平安）。"},
    "行人": {"primary": ["世爻", "应爻"], "secondary": [], "note": "占行人须按所问之人取六亲（父母/兄弟/子孙/妻财/官鬼），并以应爻为行人宫位。"},
    "失物": {"primary": ["妻财"], "secondary": ["世爻"], "note": "占失物以妻财为用，兼看世应；变卦可参方位。"},
    "官讼": {"primary": ["世爻"], "secondary": ["官鬼", "父母"], "note": "官讼以世爻为己、应爻为对方，官鬼为官非，父母为状纸文书。"},
    "家宅": {"primary": ["父母"], "secondary": ["世爻"], "note": "家宅以父母为宅，世爻为人；兼看二爻宅位。"},
    "子女": {"primary": ["子孙"], "secondary": [], "note": "占子女以子孙为用。"},
    "宠物": {"primary": ["子孙"], "secondary": [], "note": "占宠物、小辈以子孙为用。"},
}

YUAN_SHEN = {"父母": "官鬼", "兄弟": "父母", "子孙": "兄弟", "妻财": "子孙", "官鬼": "妻财"}
JI_SHEN = {"父母": "妻财", "兄弟": "官鬼", "子孙": "父母", "妻财": "兄弟", "官鬼": "子孙"}
CHOU_SHEN = {"父母": "子孙", "兄弟": "妻财", "子孙": "官鬼", "妻财": "父母", "官鬼": "兄弟"}


def toss_coins():
    """模拟三枚铜钱掷六次（自初爻至上爻）：字=2、背=3，和数 6/7/8/9 对应老阴/少阳/少阴/老阳。"""
    lines = []
    for _ in range(6):
        s = sum(2 + secrets.randbelow(2) for _ in range(3))  # 2/3 之和，概率 1/8,3/8,3/8,1/8
        # 2+2+2=6 老阴；两背一正=7 少阳；一背两正=8 少阴；三背=9 老阳
        lines.append(s)
    return lines


def parse_lines(values):
    if isinstance(values, str):
        vals = [int(x.strip()) for x in values.replace("，", ",").split(",") if x.strip()]
    else:
        vals = list(values)
    if len(vals) != 6:
        raise ValueError("须提供六爻，自初爻至上爻共 6 个数（6/7/8/9）")
    if any(v not in (6, 7, 8, 9) for v in vals):
        raise ValueError("爻值只能是 6(老阴)、7(少阳)、8(少阴)、9(老阳)")
    return vals


def build_liuyao(question=None, category=None, lines=None, cast_datetime=None,
                 late_zi_forward=True, gender_for_marriage=None, sim_date=None):
    """排六爻卦并给出用神、旺衰、动变关系等结构化事实。"""
    _ensure()
    if lines is None:
        lines = toss_coins()
    vals = parse_lines(lines)
    if cast_datetime is None:
        cast_datetime = datetime.now(bc.BJ)
    elif cast_datetime.tzinfo is None:
        cast_datetime = bc.beijing(cast_datetime.year, cast_datetime.month, cast_datetime.day,
                                   cast_datetime.hour, cast_datetime.minute)
    dt = cast_datetime
    month_zhi, jie = _month_branch(dt)
    day_gan, day_zhi, day_used = _day_pillar_for_cast(dt, late_zi_forward=late_zi_forward)
    xunkong = bc.kongwang_zhi(day_gan, day_zhi)

    # 本卦、变卦
    bits = "".join("1" if v in (7, 9) else "0" for v in vals)  # 初→上
    moving_idx = [i + 1 for i, v in enumerate(vals) if v in (6, 9)]
    changed_bits_list = list(bits)
    for ln in moving_idx:
        changed_bits_list[ln - 1] = "0" if changed_bits_list[ln - 1] == "1" else "1"
    changed_bits = "".join(changed_bits_list)
    ben = hex_info_by_bits(bits)
    bian = hex_info_by_bits(changed_bits)
    pal_elem = ben["palace_element"]
    ben_najia = _line_najia(ben["upper"], ben["lower"])
    bian_najia = _line_najia(bian["upper"], bian["lower"])
    # 本宫纯卦（用于伏神）
    pure_info = hex_info_by_bits(TRIGRAM_BITS_BOTTOM[ben["palace"]] * 2)
    pure_najia = _line_najia(pure_info["upper"], pure_info["lower"])
    pure_qin = [six_qin(pal_elem, ZHI_WX[gz[1]]) for gz in pure_najia]
    ben_qin = [six_qin(pal_elem, ZHI_WX[gz[1]]) for gz in ben_najia]

    liushen_start = LIUSHEN_START[day_gan]
    liushen = [LIUSHEN[(liushen_start + i) % 6] for i in range(6)]
    month_states = {e: _month_state(month_zhi, e) for e in "木火土金水"}

    def line_flags(branch):
        return _flags_for_branch(branch, month_zhi, day_zhi, xunkong)

    rows = []
    for i in range(6):
        ln = i + 1
        gz = ben_najia[i]
        branch = gz[1]
        elem = ZHI_WX[branch]
        is_moving = ln in moving_idx
        yang = bits[i] == "1"
        row = {
            "line": ln, "position": ["初", "二", "三", "四", "五", "上"][i],
            "liushen": liushen[i], "qin": ben_qin[i], "najia": gz, "gan": gz[0], "branch": branch,
            "element": elem, "yinyang": "阳" if yang else "阴",
            "moving": is_moving, "value": vals[i],
            "shi": ln == ben["shi"], "ying": ln == ben["ying"],
            "month_state": month_states[elem],
            "flags": line_flags(branch),
            "role": "世爻" if ln == ben["shi"] else ("应爻" if ln == ben["ying"] else ""),
        }
        if is_moving:
            bgz = bian_najia[i]
            bb = bgz[1]
            be = ZHI_WX[bb]
            changes = []
            if SHENG.get(be) == elem:
                changes.append("回头生")
            if KE.get(be) == elem:
                changes.append("回头克")
            if SHENG.get(elem) == be:
                changes.append("动化泄")
            if KE.get(elem) == be:
                changes.append("动化制（化退/受制需合参）")
            if be == elem:
                changes.append("化伏吟（同五行）")
            if bb == branch:
                changes.append("化伏吟（同支）")
            if frozenset((bb, branch)) in LIUCHONG:
                changes.append("化回头冲")
            if frozenset((bb, branch)) in LIUHE:
                changes.append("化回头合")
            row["changed"] = {
                "qin": six_qin(pal_elem, be), "najia": bgz, "branch": bb, "element": be,
                "month_state": month_states[be], "flags": line_flags(bb),
                "relation_to_original": changes,
            }
        rows.append(row)

    # 六冲/六合卦
    LIUCHONG_HEX = {"乾", "坤", "震", "巽", "坎", "离", "艮", "兑", "无妄", "大壮"}
    LIUHE_HEX = {"否", "泰", "节", "困", "贲", "旅", "豫", "复"}
    special = []
    if ben["name"] in LIUCHONG_HEX:
        special.append("六冲卦")
    if ben["name"] in LIUHE_HEX:
        special.append("六合卦")
    if bian["name"] in LIUCHONG_HEX:
        special.append("变卦为六冲卦")
    if bian["name"] in LIUHE_HEX:
        special.append("变卦为六合卦")

    # 伏神：本卦缺少的六亲，从本宫首卦借伏
    present = set(ben_qin)
    fushen = []
    for qin in ["父母", "兄弟", "子孙", "妻财", "官鬼"]:
        if qin not in present:
            for i in range(6):
                if pure_qin[i] == qin:
                    fushen.append({
                        "qin": qin, "line": i + 1, "najia": pure_najia[i],
                        "element": ZHI_WX[pure_najia[i][1]],
                        "under_flying": {"line": i + 1, "qin": ben_qin[i], "najia": ben_najia[i],
                                         "element": ZHI_WX[ben_najia[i][1]]},
                    })
                    break

    # 确定用神规则
    cat = category
    rule = None
    if cat:
        if cat in YONGSHEN_RULES:
            rule = YONGSHEN_RULES[cat]
        else:
            for k, v in YONGSHEN_RULES.items():
                if k in cat or cat in k:
                    cat = k
                    rule = v
                    break
    # 婚姻/感情性别自动细分
    if cat in ("婚姻", "感情") and gender_for_marriage in ("男", "女", "male", "female"):
        g = "男" if gender_for_marriage in ("男", "male") else "女"
        key = ("婚姻" if cat == "婚姻" else "感情") + g
        rule = YONGSHEN_RULES[key]
        cat = key
    if rule is None:
        rule = {"primary": ["世爻"], "secondary": [], "note": "未指定问事类别：暂以世爻为主看整体，具体事项须按六亲取用神。"}
        cat = category or "通用"
    primary_qins = [x for x in rule["primary"] if x in ("父母", "兄弟", "子孙", "妻财", "官鬼")]
    primary_yao = [x for x in rule["primary"] if x in ("世爻", "应爻")]
    yong_lines = []
    for r in rows:
        if (r["qin"] in primary_qins) or ("世爻" in primary_yao and r["shi"]) or ("应爻" in primary_yao and r["ying"]):
            yong_lines.append(r["line"])
    # 用神伏藏
    yong_fushen = [f for f in fushen if f["qin"] in primary_qins]
    # 原神/忌神/仇神（以第一个六亲用神为主；世爻用神则按所求之事另取）
    shen_rels = None
    if primary_qins:
        main_qin = primary_qins[0]
        shen_rels = {"用神六亲": main_qin, "原神": YUAN_SHEN[main_qin], "忌神": JI_SHEN[main_qin],
                     "仇神": CHOU_SHEN[main_qin], "用神五行": six_qin_element(pal_elem, main_qin),
                     "原神五行": six_qin_element(pal_elem, YUAN_SHEN[main_qin]),
                     "忌神五行": six_qin_element(pal_elem, JI_SHEN[main_qin]),
                     "仇神五行": six_qin_element(pal_elem, CHOU_SHEN[main_qin])}

    # 卦爻辞
    def yao_for(info, ln):
        return info["yao_ci"][ln - 1] if 1 <= ln <= len(info["yao_ci"]) else None

    moving_yao = [{"line": ln, "ben_yao": yao_for(ben, ln), "bian_yao": yao_for(bian, ln),
                   "ben_qin": rows[ln - 1]["qin"], "bian_qin": rows[ln - 1].get("changed", {}).get("qin")}
                  for ln in moving_idx]

    res = {
        "system": "六爻纳甲（京房八宫，通行《增删卜易》口径）",
        "question": question, "category": cat, "yongshen_rule": rule,
        "cast": {
            "datetime": dt.strftime("%Y-%m-%d %H:%M"),
            "late_rat_forward": bool(late_zi_forward),
            "day_used_for_pillar": day_used.isoformat(),
            "month_command": {"branch": month_zhi, "jie": jie},
            "day_pillar": {"gan": day_gan, "branch": day_zhi, "ganzhi": day_gan + day_zhi},
            "xunkong": list(xunkong),
            "month_po": [b for b in bc.ZHI if frozenset((b, month_zhi)) in LIUCHONG],
            "month_states": month_states,
            "liushen_start": day_gan + "日起" + LIUSHEN[liushen_start],
        },
        "ben_gua": {
            "name": ben["name"], "full_name": ben["full"], "upper": ben["upper"], "lower": ben["lower"],
            "palace": ben["palace"], "palace_element": pal_elem, "stage": ben["stage"],
            "shi": ben["shi"], "ying": ben["ying"], "special": special,
            "gua_ci": ben["gua_ci"], "daxiang": ben["daxiang"],
        },
        "bian_gua": {
            "name": bian["name"], "full_name": bian["full"], "upper": bian["upper"], "lower": bian["lower"],
            "palace": bian["palace"], "palace_element": bian["palace_element"], "stage": bian["stage"],
            "gua_ci": bian["gua_ci"],
            "note": "变卦六亲仍以本卦卦宫五行为准（通行法）。",
        },
        "lines": rows,
        "moving_lines": moving_idx,
        "yongshen": {
            "primary": rule["primary"], "secondary": rule["secondary"],
            "lines": yong_lines,
            "fushen": yong_fushen,
            "shen_relations": shen_rels,
            "note": rule["note"],
        },
        "fushen": fushen,
        "moving_yao": moving_yao,
        "notes": [
            "用神多现时，取持世、动爻、临月日、不空不破者，或按所问之人取用，不可机械取一爻。",
            "月建、日辰为六爻旺衰与生杀之权；旬空、月破、日冲须结合旺衰动静判断，不可见空即断无。",
            "本模块不自动判吉凶；须按用神旺衰、原神忌神、动变生克、世应关系与爻辞综合论断。",
        ],
    }
    return res


def format_liuyao_text(res):
    out = ["【六爻纳甲】"]
    c = res["cast"]
    out.append("起卦时间：%s（%s月令%s，%s日，旬空%s，月破%s；六神%s起）" % (
        c["datetime"], c["month_command"]["jie"], c["month_command"]["branch"],
        c["day_pillar"]["ganzhi"], "、".join(c["xunkong"]), "、".join(c["month_po"]),
        c["day_pillar"]["gan"]))
    if res.get("question"):
        out.append("所问：%s%s" % (res["question"], "；类别：%s" % res["category"] if res.get("category") else ""))
    b = res["ben_gua"]
    out.append("本卦：%s（%s宫·%s，世%s应%s）%s" % (
        b["full_name"], b["palace"], b["stage"], b["shi"], b["ying"],
        ("；" + "、".join(b["special"])) if b["special"] else ""))
    out.append("卦辞：%s" % b["gua_ci"])
    bg = res["bian_gua"]
    out.append("变卦：%s（%s宫·%s）" % (bg["full_name"], bg["palace"], bg["stage"]))
    out.append("爻位（自初至上）：")
    for r in res["lines"]:
        marks = []
        if r["shi"]: marks.append("世")
        if r["ying"]: marks.append("应")
        if r["moving"]: marks.append("动")
        flags = "、".join(r["flags"])
        txt = "%s爻 %s %s%s %s%s%s [%s·%s]" % (
            r["position"], r["liushen"], r["qin"], r["najia"], r["yinyang"],
            "（" + "、".join(marks) + "）" if marks else "", " 动" if r["moving"] else "",
            r["element"], r["month_state"])
        if flags:
            txt += " {" + flags + "}"
        if r["moving"] and r.get("changed"):
            ch = r["changed"]
            txt += " → 变 %s %s %s" % (ch["qin"], ch["najia"], "、".join(ch["relation_to_original"]) or "无特殊生克")
        out.append("- " + txt)
    ys = res["yongshen"]
    out.append("用神：主取%s；辅取%s；用神爻位：%s%s；%s" % (
        "、".join(ys["primary"]), "、".join(ys["secondary"]) or "无",
        "、".join("第%d爻" % x for x in ys["lines"]) or "不上卦",
        ("；伏神：" + "、".join("%s伏第%d爻%s下" % (f["qin"], f["line"], f["najia"]) for f in ys["fushen"])) if ys["fushen"] else "",
        ys["note"]))
    sr = ys.get("shen_relations")
    if sr:
        out.append("原神忌神仇神（以%s为用）：原神%s（%s），忌神%s（%s），仇神%s（%s）" % (
            sr["用神六亲"], sr["原神"], sr["原神五行"], sr["忌神"], sr["忌神五行"], sr["仇神"], sr["仇神五行"]))
    if res["moving_yao"]:
        out.append("动爻爻辞：")
        for m in res["moving_yao"]:
            out.append("- 第%d爻：%s ｜ %s%s" % (
                m["line"], m["ben_yao"] or "—",
                ("之卦同位：" + m["bian_yao"]) if m["bian_yao"] else "",
                ""))
    return "\n".join(out)
