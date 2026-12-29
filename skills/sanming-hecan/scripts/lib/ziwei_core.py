# -*- coding: utf-8 -*-
"""紫微斗数排盘核心（纯标准库）。

口径（通行三合派／《紫微斗数全书》系统）：
- 命身宫：寅起正月，顺数至生月；命宫逆数生时，身宫顺数生时。
- 五行局：命宫纳音（水二、木三、金四、土五、火六）。
- 紫微星：按日数与局数求商、补数安星；天府与紫微以寅申为轴相对。
- 十四主星、十四辅星（六吉六煞加禄马）、三十八杂曜。
- 四化：以生年天干起（甲廉破武阳……癸破巨阴贪）。
- 大限：阳男阴女顺行，阴男阳女逆行；虚岁起于五行局数，十年一限。
- 流年：以流年地支所在宫为流年命宫；流年四化以流年天干起。

实现参照公开之 iztro（MIT）算法与《紫微斗数全书》通行规则独立编写；
历法转换复用 bazi_core（MIT，jinchenma94/bazi-skill）。本文件不复制
Renhuai123/ziwei-2.0 的代码或提示词（该仓库未附许可证）。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

try:
    from . import bazi_core
    from . import calendar_core
except ImportError:  # direct execution / sys.path import
    import bazi_core  # type: ignore
    import calendar_core  # type: ignore

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
PALACE_NAMES = ["命宫", "兄弟宫", "夫妻宫", "子女宫", "财帛宫", "疾厄宫",
                "迁移宫", "交友宫", "官禄宫", "田宅宫", "福德宫", "父母宫"]

JU_NAMES = {2: "水二局", 3: "木三局", 4: "金四局", 5: "土五局", 6: "火六局"}
# 五行局数 -> 局五行
JU_ELEMENT = {2: "水", 3: "木", 4: "金", 5: "土", 6: "火"}

# 生年天干四化（禄、权、科、忌）
SIHUA = {
    "甲": ["廉贞", "破军", "武曲", "太阳"],
    "乙": ["天机", "天梁", "紫微", "太阴"],
    "丙": ["天同", "天机", "文昌", "廉贞"],
    "丁": ["太阴", "天同", "天机", "巨门"],
    "戊": ["贪狼", "太阴", "右弼", "天机"],
    "己": ["武曲", "贪狼", "天梁", "文曲"],
    "庚": ["太阳", "武曲", "太阴", "天同"],
    "辛": ["巨门", "太阳", "文曲", "文昌"],
    "壬": ["天梁", "紫微", "左辅", "武曲"],
    "癸": ["破军", "巨门", "太阴", "贪狼"],
}
SIHUA_VARIANTS = {
    "standard": SIHUA,
    # 庚干异说：部分中州/飞星口径作「太阳禄、武曲权、天同科、太阴忌」。
    # 本包只收此一常见异说为可选项，不声称穷尽所有流派。
    "geng-tong-ke": {**SIHUA, "庚": ["太阳", "武曲", "天同", "太阴"]},
}
SIHUA_KEYS = ["禄", "权", "科", "忌"]

# 十四主星亮度：[寅,卯,辰,巳,午,未,申,酉,戌,亥,子,丑]（自寅起）
BRIGHTNESS = {
    "紫微": ["旺", "旺", "得", "旺", "庙", "庙", "旺", "旺", "得", "旺", "平", "庙"],
    "天机": ["得", "旺", "利", "平", "庙", "陷", "得", "旺", "利", "平", "庙", "陷"],
    "太阳": ["旺", "庙", "旺", "旺", "旺", "得", "得", "平", "不", "陷", "陷", "不"],
    "武曲": ["得", "利", "庙", "平", "旺", "庙", "得", "利", "庙", "平", "旺", "庙"],
    "天同": ["利", "平", "平", "庙", "陷", "不", "旺", "平", "平", "庙", "旺", "不"],
    "廉贞": ["庙", "平", "利", "陷", "平", "利", "庙", "平", "利", "陷", "平", "利"],
    "天府": ["庙", "得", "庙", "得", "旺", "庙", "得", "旺", "庙", "得", "庙", "庙"],
    "太阴": ["旺", "陷", "陷", "陷", "不", "不", "利", "旺", "旺", "庙", "庙", "庙"],
    "贪狼": ["平", "利", "庙", "陷", "旺", "庙", "平", "利", "庙", "陷", "旺", "庙"],
    "巨门": ["庙", "庙", "陷", "旺", "旺", "不", "庙", "庙", "陷", "旺", "旺", "不"],
    "天相": ["庙", "陷", "得", "得", "庙", "得", "庙", "陷", "得", "得", "庙", "庙"],
    "天梁": ["庙", "庙", "庙", "陷", "庙", "旺", "陷", "得", "庙", "陷", "庙", "旺"],
    "七杀": ["庙", "旺", "庙", "平", "旺", "庙", "庙", "旺", "庙", "平", "旺", "庙"],
    "破军": ["得", "陷", "旺", "平", "庙", "旺", "得", "陷", "旺", "平", "庙", "旺"],
    "文昌": ["陷", "利", "得", "庙", "陷", "利", "得", "庙", "陷", "利", "得", "庙"],
    "文曲": ["平", "旺", "得", "庙", "陷", "旺", "得", "庙", "陷", "旺", "得", "庙"],
    "火星": ["庙", "利", "陷", "得", "庙", "利", "陷", "得", "庙", "利", "陷", "得"],
    "铃星": ["庙", "利", "陷", "得", "庙", "利", "陷", "得", "庙", "利", "陷", "得"],
    "擎羊": ["", "陷", "庙", "", "陷", "庙", "", "陷", "庙", "", "陷", "庙"],
    "陀罗": ["陷", "", "庙", "陷", "", "庙", "陷", "", "庙", "陷", "", "庙"],
}
MAIN_STARS = ["紫微", "天机", "太阳", "武曲", "天同", "廉贞",
              "天府", "太阴", "贪狼", "巨门", "天相", "天梁", "七杀", "破军"]
LUCKY_STARS = ["左辅", "右弼", "文昌", "文曲", "天魁", "天钺", "禄存", "天马"]
SHA_STARS = ["擎羊", "陀罗", "火星", "铃星", "地空", "地劫"]
MINOR_STARS = LUCKY_STARS + SHA_STARS

# 年干 -> 禄存地支；天魁/天钺
LUCUN = {"甲": "寅", "乙": "卯", "丙": "巳", "丁": "午", "戊": "巳",
         "己": "午", "庚": "申", "辛": "酉", "壬": "亥", "癸": "子"}
KUYUE = {"甲": ("丑", "未"), "乙": ("子", "申"), "丙": ("亥", "酉"), "丁": ("亥", "酉"),
         "戊": ("丑", "未"), "己": ("子", "申"), "庚": ("丑", "未"), "辛": ("午", "寅"),
         "壬": ("卯", "巳"), "癸": ("卯", "巳")}
TIANMA = {"寅": "申", "午": "申", "戌": "申", "申": "寅", "子": "寅", "辰": "寅",
          "巳": "亥", "酉": "亥", "丑": "亥", "亥": "巳", "卯": "巳", "未": "巳"}
# 命主（按命宫地支）
MINGZHU = {"子": "贪狼", "丑": "巨门", "寅": "禄存", "卯": "文曲", "辰": "廉贞", "巳": "武曲",
           "午": "破军", "未": "武曲", "申": "廉贞", "酉": "文曲", "戌": "禄存", "亥": "巨门"}
# 身主（按生年地支）
SHENZHU = {"子": "火星", "丑": "天相", "寅": "天梁", "卯": "天同", "辰": "文昌", "巳": "天机",
           "午": "火星", "未": "天相", "申": "天梁", "酉": "天同", "戌": "文昌", "亥": "天机"}
# 小限起宫（按年支三合）
XIAOXIAN_START = {"寅": "辰", "午": "辰", "戌": "辰", "申": "戌", "子": "戌", "辰": "戌",
                  "巳": "未", "酉": "未", "丑": "未", "亥": "丑", "卯": "丑", "未": "丑"}


def fix(n, mod=12):
    return n % mod


def bi(branch):
    """地支名或地支索引 -> 自寅起之宫位索引（寅=0）。"""
    idx = BRANCHES.index(branch) if isinstance(branch, str) else branch
    return (idx - 2) % 12


def branch_of(pos):
    """自寅起宫位索引 -> 地支名。"""
    return BRANCHES[(pos + 2) % 12]


def hour_branch_index(hour):
    """0-23 时 -> 时辰支索引 0..11（23 点归子）。"""
    if hour == 23 or hour == 0:
        return 0
    return (hour + 1) // 2


def effective_lunar(solar_date, hour, minute, fix_leap=True, late_zi_forward=True):
    """处理晚子时换日并返回用于安星的农历信息。"""
    d = solar_date
    late_rat = hour == 23
    if late_rat and late_zi_forward:
        d = d + timedelta(days=1)
    ly, lm, ld, leap = calendar_core.solar_to_lunar(d.year, d.month, d.day)
    hour_idx = hour_branch_index(hour)
    # 紫微斗数闰月：默认前十五日作本月，十六日起作下月（iztro 通行口径）
    eff_month = lm
    if leap and fix_leap and ld > 15:
        eff_month = lm + 1
        if eff_month > 12:
            eff_month = 1
    return {
        "normalized_date": d.isoformat(), "late_rat": late_rat,
        "lunar_year": ly, "lunar_month": lm, "lunar_day": ld, "is_leap": leap,
        "month_for_an": eff_month, "hour_index": hour_idx,
        "fix_leap": bool(fix_leap),
    }


def get_ziwei_index(lunar_day, ju):
    """紫微星自寅起之宫位索引。"""
    offset = 0
    while (lunar_day + offset) % ju != 0:
        offset += 1
    quotient = ((lunar_day + offset) // ju) % 12
    idx = quotient - 1
    if offset % 2 == 0:
        idx += offset
    else:
        idx -= offset
    return fix(idx)


def get_five_elements_class(stem_idx, branch_idx):
    """命宫干支纳音 -> 五行局数。"""
    stem_num = stem_idx // 2 + 1
    branch_num = fix(branch_idx, 6) // 2 + 1
    n = stem_num + branch_num
    while n > 5:
        n -= 5
    # 1木3, 2金4, 3水2, 4火6, 5土5
    return [3, 4, 2, 6, 5][n - 1]


def yin_month_stem(year_stem_idx):
    """五虎遁：年干 -> 寅宫天干索引。"""
    return (2 * ((year_stem_idx % 5) + 1)) % 10


def get_sihua(stem, variant="standard"):
    if variant not in SIHUA_VARIANTS:
        raise ValueError("未知四化口径：%s（支持：%s）" % (
            variant, "、".join(SIHUA_VARIANTS)))
    table = SIHUA_VARIANTS[variant]
    if stem not in table:
        raise ValueError("未知天干：%s" % (stem,))
    return {star: SIHUA_KEYS[i] for i, star in enumerate(table[stem])}


def _pos_stem(year_stem_idx, pos):
    return STEMS[(yin_month_stem(year_stem_idx) + pos) % 10]


def _yang_branch(year_branch_idx):
    return year_branch_idx % 2 == 0


def build_chart(solar_date, hour, minute, gender, year_boundary="lunar",
                fix_leap=True, late_zi_forward=True, year_pillar=None, now_year=None,
                sihua_variant="standard"):
    """排紫微斗数本命盘。

    year_pillar: 可选 (gan, zhi) 覆盖年干支（用于立春分年口径）。
    sihua_variant: 四化表口径；standard=通行（庚阳武阴同），geng-tong-ke=庚阳武同阴。
    """
    if sihua_variant not in SIHUA_VARIANTS:
        raise ValueError("未知四化口径：%s（支持：%s）" % (
            sihua_variant, "、".join(SIHUA_VARIANTS)))
    if year_boundary not in ("lunar", "lichun"):
        raise ValueError("未知分年口径：%s（支持：lunar、lichun）" % (year_boundary,))
    if gender not in ("male", "female"):
        raise ValueError("性别参数应为 male 或 female")
    if isinstance(hour, bool) or not isinstance(hour, int) or not (0 <= hour <= 23):
        raise ValueError("出生小时应为 0–23 的整数")
    if isinstance(minute, bool) or not isinstance(minute, int) or not (0 <= minute <= 59):
        raise ValueError("出生分钟应为 0–59 的整数")
    if year_boundary == "lichun" and year_pillar is None:
        # 不能一边标注「立春分年」、一边又悄悄按农历年取年干支
        raise ValueError("立春分年口径需要同时传入 year_pillar（年干支）")
    if year_pillar is not None:
        try:
            y_gan, y_zhi = year_pillar
        except (TypeError, ValueError):
            raise ValueError("year_pillar 应为 (年干, 年支) 二元组") from None
        if y_gan not in STEMS or y_zhi not in BRANCHES:
            raise ValueError("year_pillar 含非法干支：%r" % (year_pillar,))
    sihua_table = SIHUA_VARIANTS[sihua_variant]
    late = effective_lunar(solar_date, hour, minute, fix_leap=fix_leap,
                           late_zi_forward=late_zi_forward)
    m = late["month_for_an"]
    h = late["hour_index"]
    d = late["lunar_day"]

    if year_pillar is not None:
        y_gan, y_zhi = year_pillar
    else:
        ly = late["lunar_year"]
        y_gan, y_zhi = bazi_core.gz_from_index(bazi_core.year_gz_index(ly))
    yg = STEMS.index(y_gan)
    yz = BRANCHES.index(y_zhi)

    # 命宫、身宫（自寅起索引）
    month_idx = fix(m - 1)
    soul_idx = fix(month_idx - h)
    body_idx = fix(month_idx + h)
    soul_branch_idx = (soul_idx + 2) % 12
    body_branch_idx = (body_idx + 2) % 12
    soul_stem_idx = (yin_month_stem(yg) + soul_idx) % 10
    ju = get_five_elements_class(soul_stem_idx, soul_branch_idx)

    # 紫微、天府
    ziwei_idx = get_ziwei_index(d, ju)
    tianfu_idx = fix(12 - ziwei_idx)
    star_pos = {}
    for off, name in zip([0, 1, 3, 4, 5, 8],
                         ["紫微", "天机", "太阳", "武曲", "天同", "廉贞"]):
        star_pos[name] = fix(ziwei_idx - off)
    for off, name in zip([0, 1, 2, 3, 4, 5, 6, 10],
                         ["天府", "太阴", "贪狼", "巨门", "天相", "天梁", "七杀", "破军"]):
        star_pos[name] = fix(tianfu_idx + off)

    # 十四辅星
    zuo = fix(bi("辰") + (m - 1))
    you = fix(bi("戌") - (m - 1))
    chang = fix(bi("戌") - h)
    qu = fix(bi("辰") + h)
    kui, yue = (bi(x) for x in KUYUE[y_gan])
    lu = bi(LUCUN[y_gan])
    ma = bi(TIANMA[y_zhi])
    kong = fix(bi("亥") - h)
    jie = fix(bi("亥") + h)
    if yz in (2, 6, 10):          # 寅午戌
        huo, ling = fix(bi("丑") + h), fix(bi("卯") + h)
    elif yz in (8, 0, 4):         # 申子辰
        huo, ling = fix(bi("寅") + h), fix(bi("戌") + h)
    elif yz in (5, 9, 1):         # 巳酉丑
        huo, ling = fix(bi("卯") + h), fix(bi("戌") + h)
    else:                          # 亥卯未
        huo, ling = fix(bi("酉") + h), fix(bi("戌") + h)
    minor_pos = {
        "左辅": zuo, "右弼": you, "文昌": chang, "文曲": qu,
        "天魁": kui, "天钺": yue, "禄存": lu, "天马": ma,
        "地空": kong, "地劫": jie, "火星": huo, "铃星": ling,
        "擎羊": fix(lu + 1), "陀罗": fix(lu - 1),
    }
    star_pos.update(minor_pos)

    # 三十八杂曜（iztro 默认派别口径）
    day_idx = d - 1
    zhi = lambda name: bi(name)
    adj = {}
    # 年支系
    adj["红鸾"] = fix(zhi("卯") - yz)
    adj["天喜"] = fix(adj["红鸾"] + 6)
    adj["咸池"] = {"寅": zhi("卯"), "午": zhi("卯"), "戌": zhi("卯"),
                  "申": zhi("酉"), "子": zhi("酉"), "辰": zhi("酉"),
                  "巳": zhi("午"), "酉": zhi("午"), "丑": zhi("午"),
                  "亥": zhi("子"), "卯": zhi("子"), "未": zhi("子")}[y_zhi]
    adj["华盖"] = {"寅": zhi("戌"), "午": zhi("戌"), "戌": zhi("戌"),
                  "申": zhi("辰"), "子": zhi("辰"), "辰": zhi("辰"),
                  "巳": zhi("丑"), "酉": zhi("丑"), "丑": zhi("丑"),
                  "亥": zhi("未"), "卯": zhi("未"), "未": zhi("未")}[y_zhi]
    adj["孤辰"] = {"寅": zhi("巳"), "卯": zhi("巳"), "辰": zhi("巳"),
                  "巳": zhi("申"), "午": zhi("申"), "未": zhi("申"),
                  "申": zhi("亥"), "酉": zhi("亥"), "戌": zhi("亥"),
                  "亥": zhi("寅"), "子": zhi("寅"), "丑": zhi("寅")}[y_zhi]
    adj["寡宿"] = {"寅": zhi("丑"), "卯": zhi("丑"), "辰": zhi("丑"),
                  "巳": zhi("辰"), "午": zhi("辰"), "未": zhi("辰"),
                  "申": zhi("未"), "酉": zhi("未"), "戌": zhi("未"),
                  "亥": zhi("戌"), "子": zhi("戌"), "丑": zhi("戌")}[y_zhi]
    adj["天才"] = fix(soul_idx + yz)
    adj["天寿"] = fix(body_idx + yz)
    adj["天厨"] = zhi(["巳", "午", "子", "巳", "午", "申", "寅", "午", "酉", "亥"][yg])
    adj["破碎"] = zhi(["巳", "丑", "酉"][yz % 3])
    adj["蜚廉"] = zhi(["申", "酉", "戌", "巳", "午", "未", "寅", "卯", "辰", "亥", "子", "丑"][yz])
    adj["龙池"] = fix(zhi("辰") + yz)
    adj["凤阁"] = fix(zhi("戌") - yz)
    adj["天哭"] = fix(zhi("午") - yz)
    adj["天虚"] = fix(zhi("午") + yz)
    adj["天官"] = zhi(["未", "辰", "巳", "寅", "卯", "酉", "亥", "酉", "戌", "午"][yg])
    adj["天福"] = zhi(["酉", "申", "子", "亥", "卯", "寅", "午", "巳", "午", "巳"][yg])
    adj["天德"] = fix(zhi("酉") + yz)
    adj["月德"] = fix(zhi("巳") + yz)
    adj["天空"] = fix(zhi(y_zhi) + 1)
    adj["截路"] = zhi(["申", "午", "辰", "寅", "子"][yg % 5])
    adj["空亡"] = zhi(["酉", "未", "巳", "卯", "丑"][yg % 5])
    xunkong = fix(zhi(y_zhi) + (9 - yg) + 1)
    if (yz % 2) != (xunkong % 2):
        xunkong = fix(xunkong + 1)
    adj["旬空"] = xunkong
    adj["年解"] = zhi(["戌", "酉", "申", "未", "午", "巳", "辰", "卯", "寅", "丑", "子", "亥"][yz])
    adj["天伤"] = fix(soul_idx + 5)
    adj["天使"] = fix(soul_idx + 7)
    # 月系
    adj["天姚"] = fix(zhi("丑") + month_idx)
    adj["天刑"] = fix(zhi("酉") + month_idx)
    adj["解神"] = zhi(["申", "戌", "子", "寅", "辰", "午"][month_idx // 2])
    adj["阴煞"] = zhi(["寅", "子", "戌", "申", "午", "辰"][month_idx % 6])
    adj["天月"] = zhi(["戌", "巳", "辰", "寅", "未", "卯", "亥", "未", "寅", "午", "戌", "寅"][month_idx])
    adj["天巫"] = zhi(["巳", "申", "寅", "亥"][month_idx % 4])
    # 日系
    adj["三台"] = fix(zuo + day_idx)
    adj["八座"] = fix(you - day_idx)
    adj["恩光"] = fix(chang + day_idx - 1)
    adj["天贵"] = fix(qu + day_idx - 1)
    # 时系
    adj["台辅"] = fix(zhi("午") + h)
    adj["封诰"] = fix(zhi("寅") + h)
    adj["地空"] = kong
    adj["地劫"] = jie
    # 地空、地劫已列辅星，杂曜中去重（保留在 minor 层）
    adj.pop("地空", None)
    adj.pop("地劫", None)

    sihua = get_sihua(y_gan, sihua_variant)
    # 四化也可飞左辅右弼文昌文曲，但杂曜表中若同名不重复安放
    star_meta = {}
    for name in MAIN_STARS:
        pos = star_pos[name]
        arr = BRIGHTNESS[name]
        star_meta[name] = {"name": name, "kind": "main", "pos": pos,
                           "brightness": arr[pos], "sihua": sihua.get(name)}
    lucky_set = set(LUCKY_STARS)
    sha_set = set(SHA_STARS)
    for name in MINOR_STARS:
        pos = star_pos[name]
        arr = BRIGHTNESS.get(name, [""] * 12)
        star_meta[name] = {"name": name, "kind": "lucky" if name in lucky_set else "sha",
                           "pos": pos, "brightness": arr[pos], "sihua": sihua.get(name)}
    for name in sorted(adj, key=lambda n: (adj[n], n)):
        star_meta[name] = {"name": name, "kind": "adjective", "pos": adj[name],
                           "brightness": "", "sihua": sihua.get(name)}

    # 十二宫
    palace_names = {}
    for pos in range(12):
        # 自命宫起，按命、兄、夫、子……的顺序逆布十二宫：
        # 宫位索引自寅顺行时，宫名序号为 (命宫索引 - 当前索引)。
        palace_names[pos] = PALACE_NAMES[fix(soul_idx - pos)]
    # 大限：阳男阴女顺行，阴男阳女逆行
    forward = (_yang_branch(yz) and gender == "male") or ((not _yang_branch(yz)) and gender == "female")
    daxian_by_pos = {}
    for k in range(12):
        pos = fix(soul_idx + (k if forward else -k))
        # order 用 1 起算（第 1 限、第 2 限……），与页面「第 N 限」及常识一致
        daxian_by_pos[pos] = {"range": [ju + 10 * k, ju + 10 * k + 9], "order": k + 1}
    # 小限：男顺女逆，起宫按年支三合
    xx_start = bi(XIAOXIAN_START[y_zhi])
    xx_step = 1 if gender == "male" else -1
    xiaoxian_by_pos = {}
    for age in range(1, 121):
        pos = fix(xx_start + (age - 1) * xx_step)
        xiaoxian_by_pos.setdefault(pos, []).append(age)

    palaces = []
    for pos in range(12):
        stars_here = [star_meta[n] for n in star_meta if star_meta[n]["pos"] == pos]
        stars_here.sort(key=lambda s: ({"main": 0, "lucky": 1, "sha": 2, "adjective": 3}[s["kind"]],
                                       -len(s["name"])))
        stem = _pos_stem(yg, pos)
        branch = branch_of(pos)
        dx = daxian_by_pos[pos]
        palaces.append({
            "pos": pos, "branch": branch, "stem": stem, "ganzhi": stem + branch,
            "name": palace_names[pos],
            "is_ming": pos == soul_idx, "is_body": pos == body_idx,
            "is_current_daxian": False,
            "daxian": dx["range"], "daxian_order": dx["order"],
            "xiaoxian_ages": xiaoxian_by_pos.get(pos, []),
            "stars": stars_here,
        })

    # 宫干飞化与自化（飞星派常用客观层；本包只列结构，不据此自动断吉凶）。
    # 《全书》与通行飞星法：以各宫宫干起四化，落宫即飞化目标；若四化星在本宫即为自化。
    soul_sf = set(_sanfang_positions(soul_idx))
    for p in palaces:
        fly = {}
        self_keys = []
        self_detail = []
        for key, star in zip(SIHUA_KEYS, sihua_table[p["stem"]]):
            target = star_meta.get(star)
            if target is None:
                fly[key] = {"star": star, "pos": None, "branch": None, "palace": None,
                            "is_self": False, "in_ming_sanfang": False}
                continue
            tpos = target["pos"]
            is_self = tpos == p["pos"]
            item = {"star": star, "pos": tpos, "branch": branch_of(tpos),
                    "palace": palace_names[tpos], "is_self": is_self,
                    "in_ming_sanfang": tpos in soul_sf}
            fly[key] = item
            if is_self:
                self_keys.append(key)
                self_detail.append({"sihua": key, "star": star, "palace": p["name"],
                                    "ganzhi": p["ganzhi"]})
        p["flying_sihua"] = fly
        p["self_sihua"] = self_keys
        p["self_sihua_detail"] = self_detail

    # 当前虚岁与大限/流年（虚岁 = 分析年 - 出生农历年 + 1）
    if now_year is None:
        now_year = date.today().year
    nominal_age = now_year - late["lunar_year"] + 1
    current_dx = None
    if nominal_age >= 1:
        for p in palaces:
            if p["daxian"][0] <= nominal_age <= p["daxian"][1]:
                p["is_current_daxian"] = True
                current_dx = {"palace": p["name"], "branch": p["branch"], "ganzhi": p["ganzhi"],
                              "range": p["daxian"], "age": nominal_age}
                break
    # 流年命宫：流年地支所在宫（branch index）
    ln_index = bazi_core.year_gz_index(now_year)
    ln_gan, ln_zhi = bazi_core.gz_from_index(ln_index)
    ln_pos = bi(ln_zhi)
    ln_palace = next(p for p in palaces if p["pos"] == ln_pos)
    # 流年四化落宫
    ln_sihua_map = {}
    for k, star in enumerate(sihua_table[ln_gan]):
        target = star_meta.get(star)
        if target:
            ln_sihua_map[SIHUA_KEYS[k]] = {"star": star, "pos": target["pos"],
                                           "branch": branch_of(target["pos"]),
                                           "palace": palace_names[target["pos"]]}
    daxian_sihua_map = None
    if current_dx:
        dx_gan = current_dx["ganzhi"][0]
        daxian_sihua_map = {}
        for k, star in enumerate(sihua_table[dx_gan]):
            target = star_meta.get(star)
            if target:
                daxian_sihua_map[SIHUA_KEYS[k]] = {"star": star, "pos": target["pos"],
                                                   "branch": branch_of(target["pos"]),
                                                   "palace": palace_names[target["pos"]]}

    # 来因宫：宫干与生年干相同之宫（不取子丑）
    laiyin = None
    for p in palaces:
        if p["branch"] not in ("子", "丑") and p["stem"] == y_gan:
            laiyin = {"palace": p["name"], "ganzhi": p["ganzhi"], "branch": p["branch"]}
            break

    chart = {
        "system": "紫微斗数（三合派通行口径；附宫干飞化/自化客观层）",
        "birth": {
            "solar_date_input": solar_date.isoformat(), "hour": hour, "minute": minute,
            "gender": gender, "normalized_solar_date": late["normalized_date"],
            "late_rat_forward": bool(late["late_rat"] and late_zi_forward),
            "late_zi_forward": bool(late_zi_forward),
        },
        "lunar": {**{k: late[k] for k in ("lunar_year", "lunar_month", "lunar_day", "is_leap",
                                          "month_for_an", "hour_index")}, "fix_leap": bool(fix_leap)},
        "year_boundary": {"rule": year_boundary, "year_ganzhi": y_gan + y_zhi},
        "sihua_variant": sihua_variant,
        "sihua_table": dict(zip(SIHUA_KEYS, sihua_table[y_gan])),
        "ming_gong": {"branch": branch_of(soul_idx), "ganzhi": _pos_stem(yg, soul_idx) + branch_of(soul_idx),
                      "pos": soul_idx},
        "shen_gong": {"branch": branch_of(body_idx), "ganzhi": _pos_stem(yg, body_idx) + branch_of(body_idx),
                      "pos": body_idx, "palace": palace_names[body_idx]},
        "wuxing_ju": {"number": ju, "name": JU_NAMES[ju], "element": JU_ELEMENT[ju]},
        "ziwei_position": {"branch": branch_of(ziwei_idx), "palace": palace_names[ziwei_idx]},
        "ming_zhu": MINGZHU[branch_of(soul_idx)],
        "shen_zhu": SHENZHU[y_zhi],
        "laiyin_gong": laiyin,
        "flying_sihua": {
            "rule": "宫干四化：以十二宫各自宫干起禄权科忌，飞入目标星所在宫；目标星在本宫称自化。",
            "school_note": "供飞星派参看；三合派解读不必逐宫飞化，钦天四化完整体系（含向心/离心自化等）本包未穷尽。",
            "palaces": [
                {
                    "palace": p["name"], "ganzhi": p["ganzhi"], "stem": p["stem"],
                    "sihua": p["flying_sihua"], "self_sihua": p["self_sihua"],
                }
                for p in palaces
            ],
        },
        "daxian_direction": "顺行" if forward else "逆行",
        "palaces": palaces,
        "current": {
            "analysis_year": now_year, "nominal_age": nominal_age,
            "current_daxian": current_dx,
            "daxian_sihua": daxian_sihua_map,
            "liunian": {"year": now_year, "ganzhi": ln_gan + ln_zhi,
                        "minggong_pos": ln_pos, "minggong_branch": ln_zhi,
                        "minggong_palace": ln_palace["name"], "sihua": ln_sihua_map},
        },
    }
    chart["patterns"] = detect_patterns(chart)
    chart["summary"] = _summarize(chart)
    return chart


# ---------------------------------------------------------------------------
# 格局识别（只列结构性条件，不作吉凶断语；须由解读层按古籍权衡）
# ---------------------------------------------------------------------------

def _palace(chart, pos):
    return chart["palaces"][pos]


def _star_pos(chart, name):
    for p in chart["palaces"]:
        for s in p["stars"]:
            if s["name"] == name:
                return p, s
    return None, None


def _sanfang_positions(pos):
    return [pos, fix(pos + 4), fix(pos + 8), fix(pos + 6)]


def _stars_in_positions(chart, positions, kinds=("main",)):
    out = []
    for p in chart["palaces"]:
        if p["pos"] in positions:
            out.extend([s["name"] for s in p["stars"] if s["kind"] in kinds])
    return out


def detect_patterns(chart):
    """识别常见格局的结构性成立条件。

    仅在条件客观成立时报告；古诀多主吉凶，但格局有成败、破格、会照与否，
    故这里只给结构证据与古籍提示，不下最终断语。
    """
    patterns = []
    ming_pos = chart["ming_gong"]["pos"]
    sf = _sanfang_positions(ming_pos)
    ming = _palace(chart, ming_pos)
    ming_main = [s["name"] for s in ming["stars"] if s["kind"] == "main"]
    sf_main = _stars_in_positions(chart, sf, ("main",))
    sf_all_main = set(sf_main)

    def add(name, condition, evidence, note=""):
        if condition:
            patterns.append({"name": name, "status": "结构成立（需看会照、四化与破格）",
                             "evidence": evidence, "note": note})

    # 命无正曜
    if not ming_main:
        opp = _palace(chart, fix(ming_pos + 6))
        opp_main = [s["name"] for s in opp["stars"] if s["kind"] == "main"]
        add("命无正曜（空宫）", True,
            ["命宫无十四主星", "对宫%s主星：%s" % (opp["name"], "、".join(opp_main) or "亦空")],
            "古法借对宫星曜看，但仍须三方四正合参，不能只以空宫断吉凶。")

    # 紫府同宫（守命）
    if set(ming_main) == {"紫微", "天府"}:
        add("紫府同宫", True, ["紫微、天府同守命宫（%s）" % ming["ganzhi"]],
            "《紫微斗数全书》重紫府同宫，须得禄、权、科及吉曜会照，忌空劫、化忌冲破。")
    elif {"紫微", "天府"} <= set(sf_main):
        add("紫府会照", True, ["紫微、天府会于命宫三方四正"],
            "非紫府同宫守命，只是会照；力度次于同宫守命。")

    # 杀破狼
    if {"七杀", "破军", "贪狼"} <= sf_all_main:
        add("杀破狼", True, ["命宫三方四正会齐七杀、破军、贪狼"],
            "主变动、开创；须看禄权科及煞曜制化，不能一概断吉。")
    # 机月同梁
    if {"天机", "太阴", "天同", "天梁"} <= sf_all_main:
        add("机月同梁", True, ["命宫三方四正会齐天机、太阴、天同、天梁"],
            "古称“机月同梁作吏人”，宜公职、专业、文教；仍须看四化与煞曜。")

    # 日月并明 / 日丽中天 / 月朗天门 （守命）
    if "太阳" in ming_main and ming["branch"] == "卯":
        add("日照雷门（太阳卯宫守命）", True, ["太阳在卯守命"],
            "《紫微斗数全书》以卯宫太阳为日出扶桑；须看会照与四化。")
    if "太阳" in ming_main and ming["branch"] == "午":
        add("日丽中天（太阳午宫守命）", True, ["太阳在午守命"], "日丽中天，仍须看吉煞会照。")
    if "太阴" in ming_main and ming["branch"] == "亥":
        add("月朗天门（太阴亥宫守命）", True, ["太阴在亥守命"], "太阴在亥为庙旺，喜吉曜会照。")
    if "太阴" in ming_main and ming["branch"] == "酉":
        add("月生沧海（太阴酉宫守命）", True, ["太阴在酉守命"], "太阴酉宫旺地，须看会照。")

    # 武曲七杀、廉贞天相、天同天梁 同宫（守命）
    for combo, label in [({"武曲", "七杀"}, "武曲七杀同宫"),
                         ({"廉贞", "天相"}, "廉贞天相同宫"),
                         ({"天同", "天梁"}, "天同天梁同宫"),
                         ({"太阳", "太阴"}, "日月同宫")]:
        if combo <= set(ming_main):
            add(label, True, ["%s同守命宫" % "、".join(sorted(combo))],
                "组合只说明结构，吉凶须看庙旺、四化与三方四正。")

    # 火贪 / 铃贪（命宫三方四正见贪狼与火/铃同会）
    for sha, label in [("火星", "火贪格"), ("铃星", "铃贪格")]:
        tan_pos = _star_pos(chart, "贪狼")[0]
        sha_pos = _star_pos(chart, sha)[0]
        if tan_pos and sha_pos and tan_pos["pos"] == sha_pos["pos"] and tan_pos["pos"] in sf:
            add(label, True, ["贪狼与%s同宫于%s，且会入命宫三方四正" % (sha, tan_pos["name"])],
                "古称主偏财、暴发；须看庙旺与制化，现代不可据此投机。")

    # 禄马交驰（命宫三方四正见禄存与天马）
    lu_p, _ = _star_pos(chart, "禄存")
    ma_p, _ = _star_pos(chart, "天马")
    if lu_p and ma_p and lu_p["pos"] in sf and ma_p["pos"] in sf:
        if lu_p["pos"] == ma_p["pos"]:
            add("禄马同宫", True, ["禄存、天马同宫于%s，会入命宫三方四正" % lu_p["name"]],
                "禄马交驰喜动中得财，仍须看四化与煞忌。")
        else:
            add("禄马交驰（会照）", True,
                ["禄存在%s，天马在%s，均会入命宫三方四正" % (lu_p["name"], ma_p["name"])],
                "古以禄马交驰为动中求生、财禄随迁；须看有无冲破。")

    # 左右夹命、魁钺夹命、昌曲夹命（两邻宫）
    neighbors = {fix(ming_pos + 1), fix(ming_pos - 1)}
    for pair, label in [({"左辅", "右弼"}, "左辅右弼夹命"),
                        ({"天魁", "天钺"}, "天魁天钺夹命"),
                        ({"文昌", "文曲"}, "文昌文曲夹命"),
                        ({"太阳", "太阴"}, "日月夹命")]:
        p1, _ = _star_pos(chart, sorted(pair)[0])
        p2, _ = _star_pos(chart, sorted(pair)[1])
        if p1 and p2 and {p1["pos"], p2["pos"]} == neighbors:
            add(label, True, ["%s在%s、%s在%s，分夹命宫%s" % (
                sorted(pair)[0], p1["name"], sorted(pair)[1], p2["name"], ming["name"])],
                "夹命为外援之象，仍须命宫本身有根、三方四正不破。")

    # 化忌入命/迁移/福德等关键宫
    ji_star = chart["sihua_table"]["忌"]
    ji_p, _ = _star_pos(chart, ji_star)
    if ji_p:
        patterns.append({
            "name": "生年化忌星位", "status": "结构事实",
            "evidence": ["%s化忌，落%s（%s）" % (ji_star, ji_p["name"], ji_p["ganzhi"])],
            "note": "化忌主收束、执着、阻滞；入何宫须看该宫职事，不可见忌即断凶。",
        })

    # 三方四正煞星聚集度
    sha_in_sf = _stars_in_positions(chart, sf, ("sha",))
    if len(sha_in_sf) >= 3:
        patterns.append({
            "name": "三方四正煞曜偏多", "status": "结构事实",
            "evidence": ["三方四正见煞：" + "、".join(sha_in_sf)],
            "note": "煞多只是结构紧张，须看有无禄权科及空宫制化，不可渲染灾祸。",
        })
    return patterns


def _summarize(chart):
    palaces = chart["palaces"]
    rows = []
    for p in sorted(palaces, key=lambda x: x["pos"]):
        main = [s["name"] + ("化" + s["sihua"] if s["sihua"] else "") for s in p["stars"] if s["kind"] == "main"]
        lucky = [s["name"] + ("化" + s["sihua"] if s["sihua"] else "") for s in p["stars"] if s["kind"] == "lucky"]
        sha = [s["name"] for s in p["stars"] if s["kind"] == "sha"]
        rows.append({
            "name": p["name"], "ganzhi": p["ganzhi"], "branch": p["branch"],
            "main": main, "lucky": lucky, "sha": sha,
            "daxian": p["daxian"], "is_body": p["is_body"], "is_ming": p["is_ming"],
            "is_current_daxian": p["is_current_daxian"],
        })
    # order by palace name order starting from 命宫
    order = {n: i for i, n in enumerate(PALACE_NAMES)}
    rows.sort(key=lambda r: order.get(r["name"], 99))
    return {"palaces": rows, "note": "十二宫按命、兄、夫、子、财、疾、迁、友、官、田、福、父排列。"}


def format_chart_text(chart):
    """紧凑文本事实单，便于人读或喂给模型。"""
    out = []
    b = chart["birth"]
    l = chart["lunar"]
    yb = chart["year_boundary"]
    out.append("【紫微斗数】")
    out.append("公历：%s %02d:%02d（%s；晚子时换日=%s），农历：%d年%s%s月%s日，时辰支=%s" % (
        b["solar_date_input"], b["hour"], b["minute"],
        "男" if b["gender"] == "male" else "女", "是" if b["late_rat_forward"] else "否",
        l["lunar_year"], "闰" if l["is_leap"] else "", l["lunar_month"], l["lunar_day"],
        BRANCHES[l["hour_index"]]))
    out.append("年干支：%s（%s分年）；五行局：%s；命宫：%s；身宫：%s（%s）；命主：%s；身主：%s；来因宫：%s" % (
        yb["year_ganzhi"], "农历新年" if yb["rule"] == "lunar" else "立春",
        chart["wuxing_ju"]["name"], chart["ming_gong"]["ganzhi"],
        chart["shen_gong"]["ganzhi"], chart["shen_gong"]["palace"],
        chart["ming_zhu"], chart["shen_zhu"],
        (chart["laiyin_gong"]["palace"] + "（" + chart["laiyin_gong"]["ganzhi"] + "）") if chart["laiyin_gong"] else "无"))
    out.append("生年四化：禄=%s 权=%s 科=%s 忌=%s%s" % (
        *tuple(chart["sihua_table"][k] for k in SIHUA_KEYS),
        ("（四化口径：%s）" % chart.get("sihua_variant")) if chart.get("sihua_variant", "standard") != "standard" else ""))
    out.append("大限方向：%s；当前（%d年，虚岁%d）：%s" % (
        chart["daxian_direction"], chart["current"]["analysis_year"], chart["current"]["nominal_age"],
        ("%s %s 大限 %d-%d岁" % (chart["current"]["current_daxian"]["ganzhi"],
                                 chart["current"]["current_daxian"]["palace"],
                                 chart["current"]["current_daxian"]["range"][0],
                                 chart["current"]["current_daxian"]["range"][1]))
        if chart["current"]["current_daxian"] else "不在大限内/未起运"))
    out.append("流年：%d %s，流年命宫在%s（%s）" % (
        chart["current"]["liunian"]["year"], chart["current"]["liunian"]["ganzhi"],
        chart["current"]["liunian"]["minggong_branch"], chart["current"]["liunian"]["minggong_palace"]))
    out.append("十二宫：")
    for row in chart["summary"]["palaces"]:
        src = next(x for x in chart["palaces"] if x["name"] == row["name"])
        xx = [str(a) for a in src["xiaoxian_ages"]]
        flags = []
        if row["is_ming"]: flags.append("命")
        if row["is_body"]: flags.append("身")
        if row["is_current_daxian"]: flags.append("当前大限")
        out.append("- %s %s%s：主星[%s] 吉辅[%s] 煞[%s] 大限%d-%d 小限虚岁[%s]" % (
            row["name"], row["ganzhi"], ("（" + "、".join(flags) + "）") if flags else "",
            "、".join(row["main"]) or "空宫", "、".join(row["lucky"]) or "无",
            "、".join(row["sha"]) or "无", row["daxian"][0], row["daxian"][1],
            "、".join(xx)))
    if chart["patterns"]:
        out.append("格局/结构：")
        for pt in chart["patterns"]:
            out.append("- %s：%s（%s）%s" % (pt["name"], "；".join(pt["evidence"]), pt["status"],
                                            ("；" + pt["note"]) if pt.get("note") else ""))
    fs = chart.get("flying_sihua")
    if fs:
        out.append("宫干飞化与自化（飞星派参看；仅列客观落宫，不自动断吉凶）：")
        for row in fs["palaces"]:
            parts = []
            for key in SIHUA_KEYS:
                it = row["sihua"][key]
                if it.get("pos") is None:
                    parts.append("%s %s→未定位" % (key, it.get("star")))
                else:
                    parts.append("%s %s→%s（%s）" % (key, it["star"], it["palace"], it["branch"]))
            self_txt = ("自化" + "、".join(row["self_sihua"])) if row.get("self_sihua") else "无自化"
            out.append("- %s %s：%s；%s" % (row["palace"], row["ganzhi"], "；".join(parts), self_txt))
        out.append("> 注：以上为宫干四化/自化的客观结构；本包未穷尽钦天四化（含向心/离心自化等）与中州派全部口诀，解读须标注流派。")
    return "\n".join(out)
