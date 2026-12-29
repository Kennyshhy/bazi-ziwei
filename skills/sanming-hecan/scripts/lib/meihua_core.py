# -*- coding: utf-8 -*-
"""梅花易数排卦与体用分析核心（纯标准库）。

古籍依据：《梅花易数》（旧题邵雍）卷一“年月日时起例”“互卦起例”
“物数占例”，卷二“体用总诀”及十八类占，卷三“体用生克之诀”“体用衰旺
之诀”。周易卦爻辞取自维基文库公有领域《周易》并校对。

原则：本模块给出卦象、体用互变生克、旺衰、卦爻辞等“事实”，不把
生克数量简单相加当作吉凶结论。真正的断卦必须结合问事类别、旺衰、
类象、外应与常理；一事一占，不可再三渎占。
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

try:
    from . import bazi_core as bc
    from . import calendar_core
except ImportError:  # pragma: no cover
    import bazi_core as bc  # type: ignore
    import calendar_core  # type: ignore

ASSET_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "classics"
ZHOUYI_PATH = ASSET_DIR / "zhouyi.json"

# 先天八卦数：乾1 兑2 离3 震4 巽5 坎6 艮7 坤8
TRIGRAMS = {
    "乾": {"num": 1, "bits": "111", "symbol": "☰", "element": "金", "nature": "健",
           "family": "父", "direction": "西北", "season": "秋",
           "xiang": "天、父、老人、官贵、头、骨、马、金玉、圆物、刚物、西北"},
    "兑": {"num": 2, "bits": "011", "symbol": "☱", "element": "金", "nature": "悦",
           "family": "少女", "direction": "西", "season": "秋",
           "xiang": "泽、少女、口舌、羊、金器、毁折之物、西方、喜悦、口食"},
    "离": {"num": 3, "bits": "101", "symbol": "☲", "element": "火", "nature": "丽",
           "family": "中女", "direction": "南", "season": "夏",
           "xiang": "火、日、电、中女、目、心、文书、甲胄、雉、南方、干燥之物"},
    "震": {"num": 4, "bits": "001", "symbol": "☳", "element": "木", "nature": "动",
           "family": "长男", "direction": "东", "season": "春",
           "xiang": "雷、长男、足、龙、竹木、乐器、草木、东方、震动、虚惊"},
    "巽": {"num": 5, "bits": "110", "symbol": "☴", "element": "木", "nature": "入",
           "family": "长女", "direction": "东南", "season": "春夏之交",
           "xiang": "风、长女、股、鸡、木、绳、直物、香气、东南、进退不果"},
    "坎": {"num": 6, "bits": "010", "symbol": "☵", "element": "水", "nature": "陷",
           "family": "中男", "direction": "北", "season": "冬",
           "xiang": "水、雨、月、中男、耳、血、盗、沟渎、北方、险陷、酒"},
    "艮": {"num": 7, "bits": "100", "symbol": "☶", "element": "土", "nature": "止",
           "family": "少男", "direction": "东北", "season": "冬春之交/土月",
           "xiang": "山、土、少男、手、狗、石、门阙、径路、东北、阻隔、止"},
    "坤": {"num": 8, "bits": "000", "symbol": "☷", "element": "土", "nature": "顺",
           "family": "母", "direction": "西南", "season": "土月/夏秋之交",
           "xiang": "地、母、老妇、腹、牛、布帛、方物、五谷、西南、柔顺、众多"},
}
NUM_TO_TRIGRAM = {v["num"]: k for k, v in TRIGRAMS.items()}
BITS_TO_TRIGRAM = {v["bits"]: k for k, v in TRIGRAMS.items()}
ELEMENTS = ["木", "火", "土", "金", "水"]
SHENG = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
KE = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
# 十二月令旺相休囚死
MONTH_STATE = {
    "寅": ("木", "火", "水", "金", "土"), "卯": ("木", "火", "水", "金", "土"),
    "巳": ("火", "土", "木", "水", "金"), "午": ("火", "土", "木", "水", "金"),
    "申": ("金", "水", "土", "火", "木"), "酉": ("金", "水", "土", "火", "木"),
    "亥": ("水", "木", "金", "土", "火"), "子": ("水", "木", "金", "土", "火"),
    "辰": ("土", "金", "火", "木", "水"), "戌": ("土", "金", "火", "木", "水"),
    "丑": ("土", "金", "火", "木", "水"), "未": ("土", "金", "火", "木", "水"),
}
STATE_NAMES = ["旺", "相", "休", "囚", "死"]

ELEMENT_WINDOWS = {
    "木": {"season": "春", "branches": ["寅", "卯"],
           "months": "寅卯月（春季，约农历正/二月）"},
    "火": {"season": "夏", "branches": ["巳", "午"],
           "months": "巳午月（夏季，约农历四/五月）"},
    "土": {"season": "四季月", "branches": ["辰", "戌", "丑", "未"],
           "months": "辰戌丑未月（季末土旺）"},
    "金": {"season": "秋", "branches": ["申", "酉"],
           "months": "申酉月（秋季，约农历七/八月）"},
    "水": {"season": "冬", "branches": ["亥", "子"],
           "months": "亥子月（冬季，约农历十/十一月）"},
}

CATEGORIES = {
    "天时": "天时占第一", "人事": "人事占第二", "家宅": "家宅占第三", "屋舍": "屋舍占第四",
    "婚姻": "婚姻占第五", "生产": "生产占第六", "饮食": "饮食占第七", "求谋": "求谋占第八",
    "求名": "求名占第九", "求财": "求财占第十", "交易": "交易占第十一", "出行": "出行占第十二",
    "行人": "行人占第十三", "谒见": "谒见占第十四", "失物": "失物占第十五", "疾病": "疾病占第十六",
    "官讼": "官讼占第十七", "坟墓": "坟墓占第十八",
}

_ZHOUYI = None
_MEIHUA_CLASSIC = None


def load_zhouyi():
    global _ZHOUYI
    if _ZHOUYI is None:
        data = json.loads(ZHOUYI_PATH.read_text(encoding="utf-8"))
        idx = {}
        for i, h in enumerate(data):
            h = dict(h)
            h["index"] = i + 1
            idx[(h["upper"], h["lower"])] = h
        _ZHOUYI = {"list": data, "index": idx}
    return _ZHOUYI


def load_classic():
    """Load curated Meihua excerpts if present (created at build time)."""
    global _MEIHUA_CLASSIC
    if _MEIHUA_CLASSIC is None:
        p = ASSET_DIR / "meihua_classic.json"
        if p.exists():
            _MEIHUA_CLASSIC = json.loads(p.read_text(encoding="utf-8"))
        else:
            _MEIHUA_CLASSIC = {"category_excerpts": {}, "key_excerpts": {}}
    return _MEIHUA_CLASSIC


def hexagram(upper, lower):
    zy = load_zhouyi()
    return zy["index"][(upper, lower)]


def hexagram_by_name(name):
    zy = load_zhouyi()
    for h in zy["list"]:
        if h["name"] == name:
            out = dict(h)
            out["index"] = zy["list"].index(h) + 1
            return out
    raise ValueError("未找到卦名：%s" % name)


def trigram_from_num(n):
    r = n % 8
    if r == 0:
        r = 8
    return NUM_TO_TRIGRAM[r]


def bits_to_hex(bits6_top_to_bottom):
    """6 bits in top-to-bottom order -> (upper, lower)."""
    return BITS_TO_TRIGRAM[bits6_top_to_bottom[:3]], BITS_TO_TRIGRAM[bits6_top_to_bottom[3:]]


def hexagram_bits(upper, lower):
    return TRIGRAMS[upper]["bits"] + TRIGRAMS[lower]["bits"]


def _hour_branch_num(hour):
    # 23:00 起为子时（子=1）
    if hour == 23 or hour == 0:
        return 1, 0
    idx = (hour + 1) // 2
    return idx + 1, idx


def month_branch_of(dt):
    """按节气定月支，用于卦气旺衰。"""
    aware = dt if dt.tzinfo else bc.beijing(dt.year, dt.month, dt.day, dt.hour, dt.minute)
    year_num, y_gan, y_zhi, _ = bc.resolve_year_pillar(aware)
    _, m_zhi, jie_name, _, _, _ = bc.resolve_month_pillar(aware, bc.GAN.index(y_gan))
    return m_zhi, jie_name


def _element_state(month_branch, element):
    order = MONTH_STATE[month_branch]
    return STATE_NAMES[order.index(element)]


def cast_by_time(dt, late_zi_forward=True):
    """年月日时起卦：年支数+农历月+农历日为上卦，加时支数为下卦，总数除六为动爻。"""
    aware = dt if dt.tzinfo else bc.beijing(dt.year, dt.month, dt.day, dt.hour, dt.minute)
    d = aware.date()
    if aware.hour == 23 and late_zi_forward:
        d = d + timedelta(days=1)
    ly, lm, ld, leap = calendar_core.solar_to_lunar(d.year, d.month, d.day)
    year_zhi_idx = bc.year_gz_index(ly) % 12
    y_num = year_zhi_idx + 1               # 子=1 ... 亥=12
    hour_num, hour_idx = _hour_branch_num(aware.hour)
    if aware.hour == 23:
        hour_idx = 0                        # 子时
        hour_num = 1
    upper_sum = y_num + lm + ld
    lower_sum = upper_sum + hour_num
    upper = trigram_from_num(upper_sum)
    lower = trigram_from_num(lower_sum)
    moving = lower_sum % 6 or 6
    y_gan, y_zhi = bc.gz_from_index(bc.year_gz_index(ly))
    m_branch, jie = month_branch_of(aware)
    return {
        "method": "年月日时起卦（梅花易数·卷一）",
        "cast_datetime": aware.strftime("%Y-%m-%d %H:%M"),
        "used_lunar_date": d.isoformat(),
        "late_rat_forward": bool(aware.hour == 23 and late_zi_forward),
        "lunar": {"year": ly, "month": lm, "day": ld, "is_leap": leap,
                  "year_ganzhi": y_gan + y_zhi, "year_branch_num": y_num,
                  "month_num": lm, "day_num": ld, "hour_branch_num": hour_num,
                  "hour_branch": bc.ZHI[hour_idx]},
        "upper": upper, "lower": lower, "moving": moving,
        "arithmetic": {"year_num": y_num, "month": lm, "day": ld, "hour_num": hour_num,
                       "upper_sum": upper_sum, "upper_mod8": upper_sum % 8,
                       "lower_sum": lower_sum, "lower_mod8": lower_sum % 8,
                       "moving_mod6": lower_sum % 6},
        "month_command_for_wangshuai": {"branch": m_branch, "jie": jie},
    }


def cast_by_two_numbers(a, b):
    upper = trigram_from_num(a)
    lower = trigram_from_num(b)
    moving = (a + b) % 6 or 6
    return {
        "method": "两数起卦：第一数除八取上卦，第二数除八取下卦，两数之和除六取动爻",
        "numbers": [a, b], "upper": upper, "lower": lower, "moving": moving,
        "arithmetic": {"a_mod8": a % 8, "b_mod8": b % 8, "sum_mod6": (a + b) % 6},
        "month_command_for_wangshuai": None,
    }


def cast_by_one_number(n, time_branch_num, hour_branch="—", month_command=None):
    """物数占例：以物数起上卦，时数配下卦，合数取动爻。"""
    upper = trigram_from_num(n)
    lower = trigram_from_num(n + time_branch_num)
    moving = (n + time_branch_num) % 6 or 6
    return {
        "method": "物数占例：物数为上卦，加时数为下卦，合数除六取动爻",
        "numbers": [n, time_branch_num], "upper": upper, "lower": lower, "moving": moving,
        "arithmetic": {"n_mod8": n % 8, "lower_sum": n + time_branch_num,
                       "lower_mod8": (n + time_branch_num) % 8,
                       "sum_mod6": (n + time_branch_num) % 6},
        "hour_branch": hour_branch,
        "month_command_for_wangshuai": month_command,
    }


def explicit_cast(upper, lower, moving, cast_datetime=None):
    if upper not in TRIGRAMS or lower not in TRIGRAMS:
        raise ValueError("上卦/下卦须为：乾兑离震巽坎艮坤")
    if not (1 <= moving <= 6):
        raise ValueError("动爻须为 1-6（1=初爻，6=上爻）")
    out = {"method": "指定上卦、下卦、动爻（须由用户明确提供或由起卦法得出）",
           "upper": upper, "lower": lower, "moving": moving,
           "month_command_for_wangshuai": None}
    if cast_datetime:
        aware = cast_datetime if cast_datetime.tzinfo else bc.beijing(
            cast_datetime.year, cast_datetime.month, cast_datetime.day,
            cast_datetime.hour, cast_datetime.minute)
        m_branch, jie = month_branch_of(aware)
        out["cast_datetime"] = aware.strftime("%Y-%m-%d %H:%M")
        out["month_command_for_wangshuai"] = {"branch": m_branch, "jie": jie}
    return out


def relation_to_ti(other_elem, ti_elem, role):
    """role: 用/互/变。返回生克关系与吉凶倾向（仅作结构提示）。"""
    if other_elem == ti_elem:
        return {"relation": "比和", "verdict": "吉（比和）",
                "detail": "%s卦与体卦同属%s，比和" % (role, ti_elem), "score": 1}
    if SHENG.get(other_elem) == ti_elem:
        return {"relation": "%s生体" % role, "verdict": "吉（%s生体）" % role,
                "detail": "%s卦%s生体卦%s" % (role, other_elem, ti_elem), "score": 2}
    if KE.get(other_elem) == ti_elem:
        return {"relation": "%s克体" % role, "verdict": "不利（%s克体）" % role,
                "detail": "%s卦%s克体卦%s" % (role, other_elem, ti_elem), "score": -2}
    if SHENG.get(ti_elem) == other_elem:
        return {"relation": "体生%s" % role, "verdict": "泄（体生%s）" % role,
                "detail": "体卦%s生%s卦%s，为泄" % (ti_elem, role, other_elem), "score": -1}
    if KE.get(ti_elem) == other_elem:
        return {"relation": "体克%s" % role, "verdict": "吉（体克%s）" % role,
                "detail": "体卦%s克%s卦%s，为制" % (ti_elem, role, other_elem), "score": 1}
    raise ValueError("invalid elements")


def _split_external(value):
    if not value:
        return []
    if isinstance(value, (list, tuple)):
        items = []
        for value_item in value:
            items.extend(_split_external(value_item))
        return items
    text = str(value).strip()
    if not text:
        return []
    out = []
    for chunk in re.split(r"[\n；;]+", text):
        for piece in chunk.split("、"):
            piece = piece.strip()
            if piece:
                out.append(piece)
    return out


def _self_state_note(self_state):
    if not self_state:
        return None
    state = str(self_state).strip()
    if not state:
        return None
    if any(x in state for x in ("走", "行")):
        adjust = "行/走：事应较速（《占卜总决》‘行则事应速，走则愈速’）"
    elif "坐" in state:
        adjust = "坐：事应较迟（《占卜总决》‘坐则事应迟’）"
    elif "卧" in state:
        adjust = "卧：事应更迟（《占卜总决》‘卧则愈迟’）"
    else:
        adjust = "非典型身态，仅作记录；须以圆机参看。"
    return {"state": state, "adjustment": adjust}


def _yingqi_candidates(rd, cast_info, self_state):
    """按《梅花易数·占卜克应之诀》生成应期候选（低置信，不保证日期）。"""
    ti = rd["ti_yong"]["ti"]
    yong = rd["ti_yong"]["yong"]
    ti_elem = ti["element"]
    # 收集用/互/变的五行与生克分数；detail 文本用于区分克体/体生等
    rels = rd["relations"]
    sources = []
    yong_elem = yong["element"]
    hu_u = rd["mutual_hexagram"]["upper_trigram"]["element"]
    hu_l = rd["mutual_hexagram"]["lower_trigram"]["element"]
    ct = rd["changed_hexagram"].get("changed_trigram")
    changed_elem = TRIGRAMS[ct]["element"] if ct in TRIGRAMS else None
    sources = [
        ("用卦", yong_elem, rels["yong_to_ti"]),
        ("上互", hu_u, rels["hu_upper_to_ti"]),
        ("下互", hu_l, rels["hu_lower_to_ti"]),
    ]
    if changed_elem:
        sources.append(("变卦", changed_elem, rels["changed_to_ti"]))
    fav, adverse, neutral = [], [], []
    for label, elem, rel in sources:
        score = rel.get("score", 0)
        item = {"source": label, "element": elem, "relation": rel.get("relation"),
                "detail": rel.get("detail"), "score": score}
        if score > 0:
            fav.append(item)
        elif score < 0:
            adverse.append(item)
        else:
            neutral.append(item)

    def _windows(items, kind):
        out = []
        seen = set()
        for it in items:
            elem = it["element"]
            if elem in seen:
                continue
            seen.add(elem)
            w = ELEMENT_WINDOWS.get(elem, {})
            out.append({
                "kind": kind, "elements": [elem], "season": w.get("season"),
                "month_branches": w.get("branches", []), "months": w.get("months"),
                "sources": [it["source"] + "：" + str(it.get("relation") or "")],
                "note": ("生体/比和/体克用之气，可作吉期或推进窗口候选" if kind == "favorable"
                         else "克体/体生用之气，可作不吉或阻力窗口候选"),
            })
        return out

    # 数应：主卦体用数、全卦六卦数和，以及起卦总数（若可计算）
    ti_num = ti.get("num")
    yong_num = yong.get("num")
    nums = []
    if isinstance(ti_num, int) and isinstance(yong_num, int):
        nums.append(("体用本卦数（%s%d+%s%d）" % (ti["trigram"], ti_num, yong["trigram"], yong_num),
                     ti_num + yong_num))
    hu_nums = []
    for tri in (rd["mutual_hexagram"]["upper"], rd["mutual_hexagram"]["lower"],
                rd["changed_hexagram"]["upper"], rd["changed_hexagram"]["lower"]):
        if tri in TRIGRAMS:
            hu_nums.append(TRIGRAMS[tri]["num"])
    if isinstance(ti_num, int) and isinstance(yong_num, int) and len(hu_nums) == 4:
        nums.append(("全卦六卦数之和（体+用+互上+互下+变上+变下）", ti_num + yong_num + sum(hu_nums)))
    cast_total = None
    arith = (cast_info or {}).get("arithmetic") or {}
    if isinstance(arith.get("lower_sum"), int):
        cast_total = arith["lower_sum"]
    elif isinstance((cast_info or {}).get("numbers"), list):
        cast_total = sum(x for x in cast_info["numbers"] if isinstance(x, int))
    elif isinstance(arith.get("sum"), int):
        cast_total = arith["sum"]
    if cast_total:
        nums.append(("起卦总数（年月日时/两数/物数之和）", cast_total))
    number_candidates = []
    seen_nums = set()
    for basis, n in nums:
        if not isinstance(n, int) or n <= 0 or (basis, n) in seen_nums:
            continue
        seen_nums.add((basis, n))
        number_candidates.append({
            "basis": basis, "number": n,
            "near_term": "%d日" % n, "mid_term": "%d月" % n, "far_term": "%d年" % n,
            "note": "《占卜克应之诀》：远以年、近以月、又近以日；须按事之迟速择一，不能三个同时套用。",
        })
    self_info = _self_state_note(self_state)
    return {
        "method": "《梅花易数·占卜克应之诀》理应与数应",
        "principle": "吉期候选看生体、比和及体克用之气；不吉/阻力期看克体、体生用之气；数应以全卦之数与起卦总数为候选，远年近月又近日，须审事之迟速。",
        "favorable_windows": _windows(fav, "favorable"),
        "adverse_windows": _windows(adverse, "adverse"),
        "neutral": neutral,
        "number_candidates": number_candidates,
        "self_state": self_info,
        "confidence": "低",
        "uncertainty": "应期规则本身分歧极大，且须结合事之缓急、己身动静与现场外应；以上只是候选窗口/数字，不是确定日期，不可据此作重大决策。",
    }


def build_reading(upper, lower, moving, question=None, category=None, cast_info=None,
                  waiying=None, self_state=None):
    """根据上卦、下卦、动爻（1-6）生成完整卦象事实单。"""
    if upper not in TRIGRAMS or lower not in TRIGRAMS:
        raise ValueError("上卦/下卦须为：乾兑离震巽坎艮坤")
    if moving not in (1, 2, 3, 4, 5, 6):
        raise ValueError("动爻须为 1..6")

    bits = hexagram_bits(upper, lower)  # top -> bottom
    arr = list(bits)
    # 动爻自下而上 1..6 -> 数组下标 5..0
    flip_idx = 6 - moving
    changed = list(arr)
    changed[flip_idx] = "0" if changed[flip_idx] == "1" else "1"
    ch_upper, ch_lower = bits_to_hex("".join(changed))
    # 互卦：去初、上，二三四为下互，三四五为上互（自下而上）
    # arr 为自上而下；l2=arr[4], l3=arr[3], l4=arr[2], l5=arr[1]
    hu_lower_bits = arr[2] + arr[3] + arr[4]   # 自上而下
    hu_upper_bits = arr[1] + arr[2] + arr[3]
    hu_upper = BITS_TO_TRIGRAM[hu_upper_bits]
    hu_lower = BITS_TO_TRIGRAM[hu_lower_bits]

    moving_trigram_pos = "下卦" if moving <= 3 else "上卦"
    if moving <= 3:
        ti_pos, yong_pos = "上卦", "下卦"
        yong = lower
        ti = upper
        changed_yong = ch_lower
        changed_ti = ch_upper
    else:
        ti_pos, yong_pos = "下卦", "上卦"
        yong = upper
        ti = lower
        changed_yong = ch_upper
        changed_ti = ch_lower

    main_hex = hexagram(upper, lower)
    hu_hex = hexagram(hu_upper, hu_lower)
    changed_hex = hexagram(ch_upper, ch_lower)

    ti_elem = TRIGRAMS[ti]["element"]
    yong_elem = TRIGRAMS[yong]["element"]
    rel_yong = relation_to_ti(yong_elem, ti_elem, "用")
    rel_hu_upper = relation_to_ti(TRIGRAMS[hu_upper]["element"], ti_elem, "互")
    rel_hu_lower = relation_to_ti(TRIGRAMS[hu_lower]["element"], ti_elem, "互")
    rel_changed = relation_to_ti(TRIGRAMS[changed_yong]["element"], ti_elem, "变")
    # 《体用互变之诀》：体在上，则上互为体之互、下互为用之互；体在下则反之。体互最紧。
    if ti_pos == "上卦":
        ti_hu_pos, yong_hu_pos = "上互", "下互"
        ti_hu_tri, yong_hu_tri = hu_upper, hu_lower
    else:
        ti_hu_pos, yong_hu_pos = "下互", "上互"
        ti_hu_tri, yong_hu_tri = hu_lower, hu_upper

    month_info = (cast_info or {}).get("month_command_for_wangshuai")
    wangshuai = None
    if month_info:
        mb = month_info["branch"]
        ti_state = _element_state(mb, ti_elem)
        yong_state = _element_state(mb, yong_elem)
        wangshuai = {
            "month_branch": mb, "jie": month_info.get("jie"),
            "ti_element": ti_elem, "ti_state": ti_state,
            "yong_element": yong_elem, "yong_state": yong_state,
            "all_elements": {e: _element_state(mb, e) for e in ELEMENTS},
            "note": "旺相休囚死按节令月支判定；得令则力强，失令则力弱，但还须看卦中比助与生克。",
        }

    # 互卦对用卦的作用（如“互巽木生离火”助用克体），供解读层使用
    def _mutual_to_yong(tri, role):
        e = TRIGRAMS[tri]["element"]
        ye = yong_elem
        if e == ye:
            return {"role": role, "trigram": tri, "element": e, "relation": "比和用卦"}
        if SHENG.get(e) == ye:
            return {"role": role, "trigram": tri, "element": e, "relation": "生用卦（助用）"}
        if KE.get(e) == ye:
            return {"role": role, "trigram": tri, "element": e, "relation": "克用卦（制用）"}
        if SHENG.get(ye) == e:
            return {"role": role, "trigram": tri, "element": e, "relation": "用卦生之（泄用）"}
        if KE.get(ye) == e:
            return {"role": role, "trigram": tri, "element": e, "relation": "用卦克之（用制互）"}
        return {"role": role, "trigram": tri, "element": e, "relation": "无明显生克"}

    mutual_to_yong = [_mutual_to_yong(hu_upper, "上互"), _mutual_to_yong(hu_lower, "下互")]
    favorable = []
    adverse = []
    for key, r in [("用卦→体", rel_yong), ("上互→体", rel_hu_upper),
                   ("下互→体", rel_hu_lower), ("变卦→体", rel_changed)]:
        item = "%s：%s" % (key, r["detail"])
        if r["score"] > 0:
            favorable.append(item)
        else:
            adverse.append(item)
    # 互生用 / 互克体 等组合提示
    chain_notes = []
    if rel_yong["relation"] == "用克体":
        for m in mutual_to_yong:
            if "生用" in m["relation"]:
                chain_notes.append("%s%s属%s，生用卦属%s，助用克体之势" % (
                    m["role"], m["trigram"], m["element"], yong_elem))
            elif "克用" in m["relation"]:
                chain_notes.append("%s%s制用，可减用克体之力" % (m["role"], m["trigram"]))
    if rel_yong["relation"] == "用生体":
        for m in mutual_to_yong:
            if "克用" in m["relation"]:
                chain_notes.append("%s%s克用，用受制则生体之力减" % (m["role"], m["trigram"]))

    yao_ci = None
    if 1 <= moving <= len(main_hex["yao_ci"]):
        yao_ci = main_hex["yao_ci"][moving - 1]
    changed_yao_ci = None
    if 1 <= moving <= len(changed_hex["yao_ci"]):
        changed_yao_ci = changed_hex["yao_ci"][moving - 1]

    classic = load_classic()
    cat_excerpt = None
    if category:
        cat_excerpt = (classic.get("category_excerpts") or {}).get(category)
        if cat_excerpt is None:
            # allow prefix matching e.g. 求财 / 财运
            for k, v in (classic.get("category_excerpts") or {}).items():
                if category in k or k in category:
                    cat_excerpt = v
                    category = k
                    break

    reading = {
        "system": "梅花易数（体用互变）",
        "question": question, "category": category,
        "cast": cast_info or {"method": "指定卦象", "upper": upper, "lower": lower, "moving": moving},
        "main_hexagram": {
            "index": main_hex["index"], "name": main_hex["name"],
            "full_name": _full_hex_name(main_hex),
            "upper": upper, "lower": lower,
            "upper_trigram": _tri_info(upper), "lower_trigram": _tri_info(lower),
            "gua_ci": main_hex["gua_ci"], "daxiang": main_hex["daxiang"],
            "moving_line": moving, "moving_line_label": _line_label(moving, bits),
            "moving_yao_ci": yao_ci,
        },
        "ti_yong": {
            "ti": {"position": ti_pos, "trigram": ti, **_tri_info(ti)},
            "yong": {"position": yong_pos, "trigram": yong, **_tri_info(yong)},
            "moving_trigram": moving_trigram_pos,
            "rule": "动爻所在之卦为用，另一卦为体（《梅花易数·体用总诀》）",
        },
        "relations": {
            "yong_to_ti": rel_yong,
            "hu_upper_to_ti": rel_hu_upper,
            "hu_lower_to_ti": rel_hu_lower,
            "changed_to_ti": rel_changed,
        },
        "hu_roles": {
            "ti_hu": {"position": ti_hu_pos, "trigram": ti_hu_tri,
                      "element": TRIGRAMS[ti_hu_tri]["element"],
                      "relation_to_ti": (rel_hu_upper if ti_hu_pos == "上互" else rel_hu_lower)},
            "yong_hu": {"position": yong_hu_pos, "trigram": yong_hu_tri,
                        "element": TRIGRAMS[yong_hu_tri]["element"],
                        "relation_to_ti": (rel_hu_lower if yong_hu_pos == "下互" else rel_hu_upper)},
            "rule": "体在上则上互为体之互、下互为用之互；体在下则下互为体之互、上互为用之互。体互最紧，用互次之。",
        },
        "mutual_hexagram": {
            "name": hu_hex["name"], "upper": hu_upper, "lower": hu_lower,
            "upper_trigram": _tri_info(hu_upper), "lower_trigram": _tri_info(hu_lower),
            "note": "互卦取主卦去初、上两爻，二三四为下互、三四五为上互（《梅花易数·互卦起例》）",
        },
        "changed_hexagram": {
            "name": changed_hex["name"], "full_name": _full_hex_name(changed_hex),
            "upper": ch_upper, "lower": ch_lower,
            "upper_trigram": _tri_info(ch_upper), "lower_trigram": _tri_info(ch_lower),
            "changed_trigram": changed_yong,
            "changed_yao_ci": changed_yao_ci,
            "note": "变卦由动爻阴阳互变而来；体卦不变，用卦随动爻而变。",
        },
        "wangshuai": wangshuai,
        "mutual_to_yong": mutual_to_yong,
        "signal_summary": {
            "favorable_signals": favorable,
            "adverse_signals": adverse,
            "chain_notes": chain_notes,
            "warning": "以上只是逐项生克信号，故意不给出总分或自动吉凶；互卦可生用助克、旺衰可改轻重、类象可定人事，必须由解读层综合权衡。",
        },
        "category_excerpt": cat_excerpt,
        "classical_excerpts": classic.get("key_excerpts") or {},
        "rule_notes": [
            "《梅花易数·占卜总决》断卦次序：先看《周易》爻辞，次看体用生克，又次看克应，复验己身动静；要在圆机，不可执。",
            "《梅花易数·体用总诀》：用生体及比和则吉，体生用及克体则不吉（体克用为制，亦作吉论，但须费力）。",
            "《梅花易数·体用互变之诀》：用为即应，互为中间，变为终应；互卦又分体之互与用之互，体互最紧。",
            "互卦主中间过程，变卦主终局；体卦宜旺，不宜衰；用卦宜生体、比和，不宜克体。",
            "《周易·蒙》：初筮告，再三渎，渎则不告——同一事不宜反复起卦直到满意。",
        ],
    }
    waiying_list = _split_external(waiying)
    reading["external_context"] = {
        "waiying": waiying_list,
        "self_state": str(self_state).strip() if self_state else None,
        "source": "用户提供" if waiying_list else "未提供",
        "note": "外应（三要十应）须由求测者现场观察提供，本包不自动生成；此处只记录用户提供的外应文本，供解读层按类象与生克参看。",
    }
    reading["yingqi"] = _yingqi_candidates(reading, cast_info, self_state)
    return reading


def _tri_info(name):
    t = TRIGRAMS[name]
    return {"name": name, "num": t["num"], "symbol": t["symbol"], "element": t["element"],
            "nature": t["nature"], "family": t["family"], "direction": t["direction"],
            "xiang": t["xiang"]}


def _full_hex_name(h):
    return _traditional_full_name(h)


def _traditional_full_name(h):
    # 通行卦名：上卦+下卦+卦名（如 泽火革、山水蒙）；八纯卦另用专名。
    special = {"乾": "乾为天", "坤": "坤为地", "震": "震为雷", "巽": "巽为风",
               "坎": "坎为水", "离": "离为火", "艮": "艮为山", "兑": "兑为泽"}
    if h["upper"] == h["lower"]:
        return special[h["upper"]]
    nat = {"乾": "天", "兑": "泽", "离": "火", "震": "雷", "巽": "风", "坎": "水", "艮": "山", "坤": "地"}
    return nat[h["upper"]] + nat[h["lower"]] + h["name"]


def _line_label(moving, bits):
    """bits top->bottom; moving 1=初. Label by yin/yang and position."""
    idx = 6 - moving
    yang = bits[idx] == "1"
    pos_names = ["初", "二", "三", "四", "五", "上"]
    if moving == 1:
        return ("初九" if yang else "初六") + "（初爻）"
    if moving == 6:
        return ("上九" if yang else "上六") + "（上爻）"
    return ("九" if yang else "六") + pos_names[moving - 1] + "（%d爻）" % moving


def format_reading_text(rd):
    out = ["【梅花易数】"]
    cast = rd["cast"]
    out.append("起卦法：%s" % cast.get("method", "指定卦象"))
    if cast.get("cast_datetime"):
        lu = cast.get("lunar")
        if lu:
            out.append("起卦时间：%s（农历 %s年 %d月 %d日 %s时；年支数%d 月数%d 日数%d 时支数%d）" % (
                cast["cast_datetime"], lu["year_ganzhi"], lu["month_num"], lu["day_num"],
                lu["hour_branch"], lu["year_branch_num"], lu["month_num"], lu["day_num"],
                lu["hour_branch_num"]))
        else:
            out.append("起卦时间：%s" % cast["cast_datetime"])
    if rd.get("question"):
        out.append("所问：%s%s" % (rd["question"], ("；类别：" + rd["category"]) if rd.get("category") else ""))
    mh = rd["main_hexagram"]
    out.append("主卦：%s（%s上%s下，第%d卦）" % (mh["full_name"], mh["upper"], mh["lower"], mh["index"]))
    out.append("卦辞：%s" % mh["gua_ci"])
    out.append("大象：%s" % mh["daxiang"])
    out.append("动爻：%s；爻辞：%s" % (mh["moving_line_label"], mh["moving_yao_ci"] or "未见"))
    ty = rd["ti_yong"]
    out.append("体用：体=%s（%s；%s；%s）；用=%s（%s；%s；%s）" % (
        ty["ti"]["trigram"], ty["ti"]["position"], ty["ti"]["element"], ty["ti"]["xiang"],
        ty["yong"]["trigram"], ty["yong"]["position"], ty["yong"]["element"], ty["yong"]["xiang"]))
    rel = rd["relations"]
    out.append("生克：用→体：%s；上互→体：%s；下互→体：%s；变→体：%s" % (
        rel["yong_to_ti"]["detail"], rel["hu_upper_to_ti"]["detail"],
        rel["hu_lower_to_ti"]["detail"], rel["changed_to_ti"]["detail"]))
    hr = rd.get("hu_roles")
    if hr:
        out.append("互卦主次：体之互=%s%s（%s）；用之互=%s%s（%s）" % (
            hr["ti_hu"]["position"], hr["ti_hu"]["trigram"], hr["ti_hu"]["relation_to_ti"]["detail"],
            hr["yong_hu"]["position"], hr["yong_hu"]["trigram"], hr["yong_hu"]["relation_to_ti"]["detail"]))
    mh2 = rd["mutual_hexagram"]
    out.append("互卦：%s（上%s下%s）" % (mh2["name"], mh2["upper"], mh2["lower"]))
    ch = rd["changed_hexagram"]
    out.append("变卦：%s（上%s下%s）；变爻辞：%s" % (ch["full_name"], ch["upper"], ch["lower"], ch["changed_yao_ci"] or "—"))
    ws = rd.get("wangshuai")
    if ws:
        out.append("卦气旺衰（节令%s月，%s）：体%s属%s为「%s」；用%s属%s为「%s」" % (
            ws["month_branch"], ws["jie"] or "", ty["ti"]["trigram"], ws["ti_element"], ws["ti_state"],
            ty["yong"]["trigram"], ws["yong_element"], ws["yong_state"]))
    ss = rd["signal_summary"]
    out.append("生体/比和/体克用信号：" + ("；".join(ss["favorable_signals"]) or "无"))
    out.append("克体/体生用信号：" + ("；".join(ss["adverse_signals"]) or "无"))
    if ss["chain_notes"]:
        out.append("生克链提示：" + "；".join(ss["chain_notes"]))
    if rd.get("mutual_to_yong"):
        out.append("互卦对用卦：" + "；".join("%s%s→%s" % (x["role"], x["trigram"], x["relation"]) for x in rd["mutual_to_yong"]))
    if rd.get("category_excerpt"):
        ce = rd["category_excerpt"]
        out.append("古法【%s】：%s" % (ce.get("section", rd.get("category", "")), ce.get("text", "")))
    ec = rd.get("external_context")
    if ec:
        if ec.get("waiying"):
            out.append("外应（用户提供，不自动计算）：" + "；".join(ec["waiying"]))
        else:
            out.append("外应：未提供（外应须由求测者现场观察，本包不自动计算）")
        if ec.get("self_state"):
            out.append("己身动静：%s（%s）" % (
                ec["self_state"], (_self_state_note(ec["self_state"]) or {}).get("adjustment", "仅记录")))
    yq = rd.get("yingqi")
    if yq:
        out.append("应期候选（低置信，非确定日期；%s）：" % yq.get("method", "梅花克应"))
        for key, label in (("favorable_windows", "吉期/推进窗口候选"),
                           ("adverse_windows", "阻力/不吉窗口候选")):
            for w in yq.get(key, []):
                out.append("- %s：%s %s（%s；%s）" % (
                    label, "、".join(w.get("elements", [])), w.get("season") or "",
                    w.get("months") or "", "；".join(w.get("sources", []))))
        if yq.get("number_candidates"):
            out.append("数应候选：" + "；".join(
                "%s=%d（近%s/中%s/远%s）" % (
                    c["basis"], c["number"], c["near_term"], c["mid_term"], c["far_term"])
                for c in yq["number_candidates"]))
        if yq.get("self_state"):
            out.append("己身动静调整：" + yq["self_state"]["adjustment"])
        out.append("应期说明：" + yq.get("uncertainty", ""))
    return "\n".join(out)
