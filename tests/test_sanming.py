# -*- coding: utf-8 -*-
"""Regression tests for sanming-hecan (stdlib unittest only).

Run:  python -m unittest discover -s tests -v   (from repo root)
"""
import json
import subprocess
import sys
import unittest
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "sanming-hecan"
LIB = SKILL / "scripts" / "lib"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(LIB))
sys.path.insert(0, str(SCRIPTS))

import bazi_core as bc  # noqa: E402
import bazi_view as bv  # noqa: E402
import ziwei_core as zw  # noqa: E402
import meihua_core as mh  # noqa: E402
import liuyao_core as ly  # noqa: E402
import sanming as sm  # noqa: E402

CLI = SKILL / "scripts" / "sanming.py"


class BaziTests(unittest.TestCase):
    def test_golden_1990(self):
        r = bc.compute(date(1990, 5, 15), hour=12, minute=0, sex="男",
                       now=datetime(2026, 7, 7, tzinfo=bc.BJ))
        p = r["pillars"]
        self.assertEqual("".join(p["year"][:2]), "庚午")
        self.assertEqual("".join(p["month"][:2]), "辛巳")
        self.assertEqual("".join(p["day"][:2]), "庚辰")
        self.assertEqual("".join(p["hour"][:2]), "壬午")
        self.assertTrue(r["forward"])
        self.assertEqual((r["qiyun_years"], r["qiyun_months"]), (7, 3))
        self.assertEqual(r["dayun_rows"][1][2], "壬午")
        self.assertEqual(r["dayun_rows"][3][2], "甲申")

    def test_lichun_and_late_zi(self):
        r = bc.compute(date(1990, 2, 3), hour=10, minute=0, sex="男")
        self.assertEqual(r["pillars"]["year"][0] + r["pillars"]["year"][1], "己巳")
        r2 = bc.compute(date(1990, 5, 15), hour=23, minute=30, sex="男")
        self.assertEqual(r2["pillars"]["day"][0] + r2["pillars"]["day"][1], "辛巳")  # 次日
        self.assertEqual(r2["zishi"], "夜子时")
        self.assertEqual(r2["pillars"]["hour"][1], "子")

    def test_unknown_hour(self):
        r = bc.compute(date(1990, 5, 15), sex="男")
        self.assertEqual(r["pillars"]["hour"][0], "未知")
        self.assertEqual(r["pillars"]["day"][0] + r["pillars"]["day"][1], "庚辰")

    def test_lunar_roundtrip(self):
        self.assertEqual(bc.lunar_to_solar(1990, 4, 21), date(1990, 5, 15))
        self.assertEqual(bc.solar_to_lunar(1990, 5, 15), (1990, 4, 21, False))
        self.assertEqual(bc.solar_to_lunar(2023, 4, 10), (2023, 2, 20, True))
        # 1985-02-10 在春节（1985-02-20）前，应为甲子年十二月廿一；上游天文近似曾算错，查表法修正
        self.assertEqual(bc.solar_to_lunar(1985, 2, 10), (1984, 12, 21, False))
        self.assertEqual(bc.lunar_to_solar(1985, 2, 10), date(1985, 3, 30))
        self.assertEqual(bc.solar_to_lunar(1990, 1, 20), (1989, 12, 24, False))
        # 扩展覆盖：1500–2500 主范围（另含 1499/2501 边界年）
        self.assertEqual(bc.solar_to_lunar(1500, 2, 1), (1500, 1, 2, False))
        self.assertEqual(bc.solar_to_lunar(1600, 2, 14), (1600, 1, 1, False))
        self.assertEqual(bc.solar_to_lunar(2400, 1, 27), (2400, 1, 1, False))
        self.assertEqual(bc.lunar_to_solar(2400, 1, 1), date(2400, 1, 27))
        self.assertEqual(bc.lunar_to_solar(1500, 1, 2), date(1500, 2, 1))
        with self.assertRaises(ValueError):
            bc.solar_to_lunar(1400, 1, 1)

    def test_bazi_view(self):
        r = bc.compute(date(1990, 5, 15), hour=12, minute=0, sex="男",
                       now=datetime(2026, 12, 21, tzinfo=bc.BJ))
        v = bv.build_bazi_view(r, 2026, 12)
        self.assertEqual(v["wuxing"]["visible_counts"], {"木": 0, "火": 3, "土": 1, "金": 3, "水": 1})
        self.assertEqual(v["day_master"]["month_state_of_self"], "死")
        cur = v["dayun"]["current_approx"]
        self.assertEqual(cur["ganzhi"], "甲申")
        rel_types = {x["type"] for x in v["relations"]["branch_pairs"]}
        self.assertIn("自刑", rel_types)
        self.assertEqual(v["liunian"]["ganzhi"], "丙午")
        txt = bv.format_bazi_text(v)
        self.assertIn("庚（阳金）", txt)
        json.dumps(v, ensure_ascii=False)

    def test_unknown_hour_ziwei_not_built(self):
        # 时辰未知时，CLI 的 all 不应编造紫微盘
        out = subprocess.run(
            [sys.executable, str(CLI), "all", "--solar", "1990-05-15", "--sex", "男",
             "--now", "2026-12-21", "--format", "json"],
            capture_output=True, text=True, encoding="utf-8", check=True)
        data = json.loads(out.stdout)
        self.assertIsNone(data["ziwei"])
        self.assertIsNone(data["bazi"]["pillars"]["hour"])
        self.assertTrue(data["bazi"]["input"]["hour_unknown"])
        self.assertTrue(any("时辰未知" in w for w in data["meta"]["warnings"]))


class ZiweiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref = json.loads((ROOT / "tests" / "fixtures" / "ziwei_iztro_ref.json").read_text(encoding="utf-8"))
        cls.hours = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 23]

    @staticmethod
    def _norm_name(n):
        if n == "命宫":
            return "命宫"
        n = {"仆役": "交友"}.get(n, n)
        return n if n.endswith("宫") else n + "宫"

    def test_against_iztro_10_cases(self):
        for r in self.ref:
            c = r["input"]
            y, m, d = map(int, c["solar"].split("-"))
            h = self.hours[c["timeIndex"]]
            chart = zw.build_chart(date(y, m, d), h, 0, c["gender"], now_year=2026)
            with self.subTest(case=c):
                self.assertEqual(chart["year_boundary"]["year_ganzhi"], r["chinese"].split()[0])
                self.assertEqual(chart["wuxing_ju"]["name"], r["ju"])
                self.assertEqual(chart["ming_gong"]["branch"], r["soul"])
                self.assertEqual(chart["shen_gong"]["branch"], r["body"])
                self.assertEqual(chart["ming_zhu"], r["soulStar"])
                self.assertEqual(chart["shen_zhu"], r["bodyStar"])
                for p in chart["palaces"]:
                    rp = next(x for x in r["palaces"] if self._norm_name(x["name"]) == p["name"])
                    self.assertEqual(p["ganzhi"], rp["stem"] + rp["branch"])
                    self.assertEqual(p["is_body"], rp["isBody"])
                    self.assertEqual(p["daxian"], rp["decadal"])
                    self.assertEqual(p["ganzhi"], rp["dxGZ"])
                    # main stars (allow known 七杀 at 酉 brightness variant)
                    mine = sorted([s["name"], s["brightness"], s["sihua"] or ""] for s in p["stars"] if s["kind"] == "main")
                    ref = sorted([s[0], s[1], s[2]] for s in rp["major"])
                    if mine != ref:
                        # only allow 七杀 brightness variant
                        diffs = [x for x in zip(mine, ref) if x[0] != x[1]]
                        self.assertTrue(all(a[0] == "七杀" and b[0] == "七杀" and a[2:] == b[2:] for a, b in diffs),
                                        msg="main mismatch %s: %s vs %s" % (p["name"], mine, ref))
                    mine_m = sorted([s["name"], s["brightness"], s["sihua"] or ""] for s in p["stars"] if s["kind"] in ("lucky", "sha"))
                    ref_m = sorted([s[0], s[1], s[2]] for s in rp["minor"])
                    self.assertEqual(mine_m, ref_m, msg="minor mismatch %s" % p["name"])
                    mine_a = sorted(s["name"] for s in p["stars"] if s["kind"] == "adjective")
                    ref_a = sorted(rp["adj"])
                    self.assertEqual(mine_a, ref_a, msg="adj mismatch %s" % p["name"])

    def test_against_mingli_bench_32_cases(self):
        """MingLi-Bench（MIT）预排盘对照：32 组真实命例。

        - 命宫/身宫/五行局/命主身主/宫干支/大限/小限/主星辅星/四化/杂曜 全部核对。
        - 已知且经核实的旧版 iztro 差异（最新 iztro main 与本包一致）：
          ① 酉宫亮度异文：太阳 陷/平、太阴 不/旺、七杀 庙/旺（前为旧版 iztro，后为本包）；
          ② 晚子时 23:xx 两例：旧版 iztro rawDates 仍显示当日农历，本包按通行“晚子时换日”；
          ③ case_31（1988-02-15，立春后春节前）：该数据四化用丁卯年而杂曜用戊辰年，
             本包统一按农历丁卯年取安星；此处不比对杂曜，其余字段照常核对。
        """
        ref = json.loads((ROOT / "tests" / "fixtures" / "mingli_bench_ziwei_32.json").read_text(encoding="utf-8"))
        self.assertEqual(len(ref["cases"]), 32)
        allowed_brightness = {
            ("太阳", "酉"): ("陷", "平"),
            ("太阴", "酉"): ("不", "旺"),
            ("七杀", "酉"): ("庙", "旺"),
        }
        adj_skip = {"case_31"}
        allowed_brightness_hits = 0
        for case in ref["cases"]:
            cid = case["case_id"]
            inp = case["input"]
            y, m, d = map(int, inp["solar"].split("-"))
            chart = zw.build_chart(date(y, m, d), inp["hour"], inp["minute"], inp["gender"], now_year=2026)
            with self.subTest(case=cid):
                self.assertEqual(chart["ming_gong"]["branch"], case["ming_branch"])
                self.assertEqual(chart["shen_gong"]["branch"], case["shen_branch"])
                self.assertEqual(chart["wuxing_ju"]["name"], case["wuxing_ju"])
                self.assertEqual(chart["ming_zhu"], case["ming_zhu"])
                self.assertEqual(chart["shen_zhu"], case["shen_zhu"])
                # 晚子时换日后农历日加一；其余日期直接相等
                lu = chart["lunar"]
                exp_day = case["lunar"]["day"] + (1 if inp["hour"] == 23 else 0)
                self.assertEqual(lu["lunar_year"], case["lunar"]["year"])
                self.assertEqual(lu["lunar_month"], case["lunar"]["month"])
                self.assertEqual(lu["lunar_day"], exp_day)
                self.assertEqual(lu["is_leap"], case["lunar"]["is_leap"])
                by_branch = {p["branch"]: p for p in chart["palaces"]}
                self.assertEqual(len(by_branch), 12)
                for rp in case["palaces"]:
                    br = rp["branch"]
                    p = by_branch[br]
                    self.assertEqual(p["name"], rp["name"], msg="palace name %s" % br)
                    self.assertEqual(p["stem"], rp["stem"], msg="palace stem %s" % br)
                    self.assertEqual(bool(p["is_body"]), rp["is_body"], msg="is_body %s" % br)
                    self.assertEqual(p["daxian"], rp["daxian"], msg="daxian %s" % br)
                    self.assertEqual(p["xiaoxian_ages"], rp["xiaoxian_ages"], msg="xiaoxian %s" % br)
                    mine_major = sorted([s["name"], s["brightness"] or "", s["sihua"] or ""]
                                        for s in p["stars"] if s["kind"] == "main")
                    ref_major = sorted(rp["major"])
                    self.assertEqual(len(mine_major), len(ref_major), msg="major count %s" % br)
                    for ms, rs in zip(mine_major, ref_major):
                        self.assertEqual(ms[0], rs[0], msg="major name %s %s" % (br, ms))
                        self.assertEqual(ms[2], rs[2], msg="major sihua %s %s" % (br, ms))
                        if ms[1] != rs[1]:
                            key = (ms[0], br)
                            self.assertIn(key, allowed_brightness, msg="major brightness %s %s: %s vs %s" % (br, ms[0], ms[1], rs[1]))
                            self.assertEqual((rs[1], ms[1]), allowed_brightness[key])
                            allowed_brightness_hits += 1
                    mine_minor = sorted([s["name"], s["brightness"] or "", s["sihua"] or ""]
                                        for s in p["stars"] if s["kind"] in ("lucky", "sha"))
                    ref_minor = sorted(rp["minor"])
                    self.assertEqual(len(mine_minor), len(ref_minor), msg="minor count %s" % br)
                    for ms, rs in zip(mine_minor, ref_minor):
                        self.assertEqual(ms[0], rs[0], msg="minor name %s %s" % (br, ms))
                        self.assertEqual(ms[2], rs[2], msg="minor sihua %s %s" % (br, ms))
                        if ms[1] != rs[1]:
                            key = (ms[0], br)
                            self.assertIn(key, allowed_brightness, msg="minor brightness %s %s: %s vs %s" % (br, ms[0], ms[1], rs[1]))
                            self.assertEqual((rs[1], ms[1]), allowed_brightness[key])
                            allowed_brightness_hits += 1
                    if cid not in adj_skip:
                        mine_adj = sorted(s["name"] for s in p["stars"] if s["kind"] == "adjective")
                        self.assertEqual(mine_adj, sorted(rp["adjective"]), msg="adj %s" % br)
                if cid == "case_31":
                    # 本包按农历丁卯年统一取杂曜（四化同为丁卯），与 iztro 数据的戊辰杂曜不同
                    self.assertEqual(chart["year_boundary"]["year_ganzhi"], "丁卯")
        # 32 例共 10 处旧版亮度异文（太阳@酉 1 + 太阴@酉 6 + 七杀@酉 2 + case_31 1 处 太阳@酉）
        self.assertEqual(allowed_brightness_hits, 10)

    def test_sample_chart(self):
        c = zw.build_chart(date(1990, 5, 15), 12, 0, "male", now_year=2026)
        self.assertEqual(c["wuxing_ju"]["name"], "土五局")
        self.assertEqual(c["ming_gong"]["ganzhi"], "丁亥")
        self.assertEqual(c["shen_gong"]["ganzhi"], "丁亥")
        self.assertEqual(c["shen_gong"]["palace"], "命宫")
        self.assertEqual(c["ming_zhu"], "巨门")
        self.assertEqual(c["shen_zhu"], "火星")
        self.assertEqual(c["sihua_table"], {"禄": "太阳", "权": "武曲", "科": "太阴", "忌": "天同"})
        ming = next(p for p in c["palaces"] if p["is_ming"])
        self.assertEqual([s["name"] for s in ming["stars"] if s["kind"] == "main"], ["天梁"])
        self.assertEqual(c["current"]["nominal_age"], 37)
        self.assertEqual(c["current"]["current_daxian"]["palace"], "田宅宫")
        self.assertEqual(c["current"]["current_daxian"]["range"], [35, 44])
        self.assertEqual(c["current"]["liunian"]["minggong_branch"], "午")
        self.assertEqual(c["daxian_direction"], "顺行")
        # female reverse
        cf = zw.build_chart(date(1990, 5, 15), 12, 0, "female", now_year=2026)
        self.assertEqual(cf["daxian_direction"], "逆行")
        self.assertEqual(next(p for p in cf["palaces"] if p["name"] == "命宫")["daxian"], [5, 14])

    def test_year_boundary_and_leap(self):
        c_lunar = zw.build_chart(date(1985, 2, 10), 12, 0, "male", year_boundary="lunar")
        self.assertEqual(c_lunar["year_boundary"]["year_ganzhi"], "甲子")
        c_lichun = zw.build_chart(date(1985, 2, 10), 12, 0, "male", year_boundary="lichun",
                                  year_pillar=("乙", "丑"))
        self.assertEqual(c_lichun["year_boundary"]["year_ganzhi"], "乙丑")
        # 立春后、春节前（午时）：年干口径不同会改变命宫干支与五行局（命宫地支同为未）
        self.assertEqual(c_lunar["ming_gong"]["ganzhi"], "辛未")
        self.assertEqual(c_lunar["wuxing_ju"]["name"], "土五局")
        self.assertEqual(c_lichun["ming_gong"]["ganzhi"], "癸未")
        self.assertEqual(c_lichun["wuxing_ju"]["name"], "木三局")
        c1 = zw.build_chart(date(2023, 4, 10), 12, 0, "female", fix_leap=True)
        c2 = zw.build_chart(date(2023, 4, 10), 12, 0, "female", fix_leap=False)
        self.assertEqual(c1["lunar"]["month_for_an"], 3)
        self.assertEqual(c2["lunar"]["month_for_an"], 2)

    def test_late_rat_normalization(self):
        c = zw.build_chart(date(1995, 2, 23), 23, 0, "female")
        self.assertTrue(c["birth"]["late_rat_forward"])
        self.assertEqual(c["birth"]["normalized_solar_date"], "1995-02-24")
        self.assertEqual(c["lunar"]["hour_index"], 0)

    def test_input_validation_and_exposed_conventions(self):
        d = date(1990, 5, 15)
        c = zw.build_chart(d, 12, 0, "male", now_year=2026)
        self.assertTrue(c["lunar"]["fix_leap"])
        self.assertTrue(c["birth"]["late_zi_forward"])
        c2 = zw.build_chart(d, 12, 0, "male", now_year=2026, fix_leap=False, late_zi_forward=False)
        self.assertFalse(c2["lunar"]["fix_leap"])
        self.assertFalse(c2["birth"]["late_zi_forward"])
        # 大限序号 1 起算（第 1 限 … 第 12 限），与大限区间一一对应
        by_order = sorted(c["palaces"], key=lambda p: p["daxian_order"])
        self.assertEqual([p["daxian_order"] for p in by_order], list(range(1, 13)))
        ju = c["wuxing_ju"]["number"]
        self.assertEqual(by_order[0]["daxian"], [ju, ju + 9])
        self.assertEqual(by_order[1]["daxian"][0], ju + 10)
        self.assertEqual(by_order[-1]["daxian"][0], ju + 110)
        # 非法输入必须显式报错，而不是静默按别的口径计算
        bad_cases = (
            {"year_boundary": "bogus"},
            {"year_boundary": "lichun"},  # 立春分年却没给 year_pillar
            {"gender": "other"},
            {"hour": 24},
            {"minute": 60},
            {"year_boundary": "lichun", "year_pillar": ("甲", "X")},
            {"sihua_variant": "bogus"},
        )
        for extra in bad_cases:
            with self.subTest(extra=extra):
                kw = {"solar_date": d, "hour": 12, "minute": 0, "gender": "male"}
                kw.update(extra)
                with self.assertRaises(ValueError):
                    zw.build_chart(**kw)
        with self.assertRaises(ValueError):
            zw.get_sihua("甲", "bogus")
        with self.assertRaises(ValueError):
            zw.get_sihua("X")

    def test_format_text_serializable(self):
        c = zw.build_chart(date(1990, 5, 15), 12, 0, "male", now_year=2026)
        txt = zw.format_chart_text(c)
        self.assertIn("命宫：丁亥", txt)
        self.assertNotIn("宫宫", txt)
        json.dumps(c, ensure_ascii=False)

    def test_flying_sihua_and_variant(self):
        c = zw.build_chart(date(1990, 5, 15), 12, 0, "male", now_year=2026)
        self.assertEqual(c["sihua_variant"], "standard")
        self.assertEqual(len(c["flying_sihua"]["palaces"]), 12)
        by_name = {p["name"]: p for p in c["palaces"]}
        self.assertIn("科", by_name["财帛宫"]["self_sihua"])
        self.assertIn("忌", by_name["疾厄宫"]["self_sihua"])
        self.assertIn("禄", by_name["夫妻宫"]["self_sihua"])
        txt = zw.format_chart_text(c)
        self.assertIn("宫干飞化与自化", txt)
        self.assertIn("自化科", txt)
        c2 = zw.build_chart(date(1990, 5, 15), 12, 0, "male", now_year=2026,
                            sihua_variant="geng-tong-ke")
        self.assertEqual(c2["sihua_table"], {"禄": "太阳", "权": "武曲", "科": "天同", "忌": "太阴"})
        stars = [s for p in c2["palaces"] for s in p["stars"] if s["name"] in ("天同", "太阴")]
        self.assertTrue(any(s["name"] == "天同" and s["sihua"] == "科" for s in stars))
        self.assertTrue(any(s["name"] == "太阴" and s["sihua"] == "忌" for s in stars))
        with self.assertRaises(ValueError):
            zw.build_chart(date(1990, 5, 15), 12, 0, "male", sihua_variant="unknown")


class MeihuaTests(unittest.TestCase):
    def test_guanmei_anchor(self):
        ci = mh.explicit_cast("兑", "离", 1)
        rd = mh.build_reading("兑", "离", 1, cast_info=ci)
        self.assertEqual(rd["main_hexagram"]["name"], "革")
        self.assertEqual(rd["main_hexagram"]["full_name"], "泽火革")
        self.assertEqual(rd["mutual_hexagram"]["upper"], "乾")
        self.assertEqual(rd["mutual_hexagram"]["lower"], "巽")
        self.assertEqual(rd["changed_hexagram"]["name"], "咸")
        self.assertEqual(rd["changed_hexagram"]["full_name"], "泽山咸")
        self.assertEqual(rd["ti_yong"]["ti"]["trigram"], "兑")
        self.assertEqual(rd["ti_yong"]["yong"]["trigram"], "离")
        self.assertEqual(rd["relations"]["yong_to_ti"]["relation"], "用克体")
        self.assertEqual(rd["relations"]["changed_to_ti"]["relation"], "变生体")
        self.assertEqual(rd["hu_roles"]["ti_hu"]["position"], "上互")
        self.assertEqual(rd["hu_roles"]["yong_hu"]["position"], "下互")
        # 互巽木生用离火 -> chain note
        self.assertIn("生用", rd["mutual_to_yong"][1]["relation"])
        self.assertEqual(rd["mutual_hexagram"]["name"], "姤")

    def test_time_cast(self):
        ci = mh.cast_by_time(datetime(2026, 12, 21, 10, 30))
        self.assertEqual((ci["upper"], ci["lower"], ci["moving"]), ("艮", "巽", 1))
        rd = mh.build_reading(ci["upper"], ci["lower"], ci["moving"], category="求财", cast_info=ci)
        self.assertEqual(rd["main_hexagram"]["name"], "蛊")
        self.assertEqual(rd["mutual_hexagram"]["name"], "归妹")
        self.assertEqual(rd["changed_hexagram"]["name"], "大畜")
        self.assertIn("category_excerpt", rd)
        self.assertIn("求财", rd["category_excerpt"]["section"])
        self.assertEqual(rd["wangshuai"]["month_branch"], "子")
        self.assertEqual(rd["ti_yong"]["ti"]["trigram"], "艮")
        self.assertEqual(rd["wangshuai"]["ti_state"], "囚")

    def test_time_cast_guanmei_like(self):
        # 1990-05-15 12:00 未时：4+4+21=29 -> 5巽? verify via script semantics only
        ci = mh.cast_by_time(datetime(1990, 5, 15, 12, 0))
        self.assertEqual(ci["lunar"]["year_branch_num"], 7)  # 午年
        self.assertEqual(ci["upper"], mh.trigram_from_num(7 + 4 + 21))

    def test_numbers_and_upper_moving(self):
        ci = mh.cast_by_two_numbers(27, 43)
        self.assertEqual((ci["upper"], ci["lower"], ci["moving"]), ("离", "离", 4))
        rd = mh.build_reading("离", "离", 4)
        self.assertEqual(rd["ti_yong"]["ti"]["position"], "下卦")  # 动在上卦 -> 上为用，下为体
        self.assertEqual(rd["ti_yong"]["yong"]["position"], "上卦")
        self.assertEqual(rd["relations"]["yong_to_ti"]["relation"], "比和")

    def test_zhouyi_dataset(self):
        data = json.loads((SKILL / "assets" / "classics" / "zhouyi.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data), 64)
        self.assertEqual(len({h["name"] for h in data}), 64)
        for h in data:
            self.assertIn(len(h["yao_ci"]), (6, 7), msg=h["name"])
            self.assertTrue(h["gua_ci"] and h["daxiang"], msg=h["name"])
            self.assertNotIn("span", h["gua_ci"])
            self.assertNotIn("alt=", h["gua_ci"])
        ge = next(h for h in data if h["name"] == "革")
        self.assertTrue(ge["gua_ci"].startswith("己日乃孚"))
        sun = next(h for h in data if h["name"] == "损")
        self.assertIn("已事遄往", sun["yao_ci"][0])
        zf = next(h for h in data if h["name"] == "中孚")
        self.assertIn("月几望", zf["yao_ci"][3])
        # 64卦 upper/lower 组合应互不重复
        self.assertEqual(len({(h["upper"], h["lower"]) for h in data}), 64)

    def test_external_omen_and_yingqi(self):
        ci = mh.explicit_cast("兑", "离", 1, datetime(2026, 12, 21, 10, 30))
        rd = mh.build_reading("兑", "离", 1, category="求谋", cast_info=ci,
                              waiying="见少女折花；闻笑声", self_state="行")
        self.assertEqual(rd["external_context"]["source"], "用户提供")
        self.assertEqual(rd["external_context"]["waiying"], ["见少女折花", "闻笑声"])
        self.assertEqual(rd["yingqi"]["confidence"], "低")
        fav_elems = {e for w in rd["yingqi"]["favorable_windows"] for e in w["elements"]}
        adv_elems = {e for w in rd["yingqi"]["adverse_windows"] for e in w["elements"]}
        self.assertIn("金", fav_elems)
        self.assertIn("土", fav_elems)
        self.assertIn("火", adv_elems)
        nums = {c["number"] for c in rd["yingqi"]["number_candidates"]}
        self.assertIn(5, nums)
        self.assertIn(20, nums)
        self.assertIn("事应较速", rd["yingqi"]["self_state"]["adjustment"])
        txt = mh.format_reading_text(rd)
        self.assertIn("外应（用户提供，不自动计算）", txt)
        self.assertIn("应期候选（低置信，非确定日期", txt)
        # 未提供外应时不虚构外应
        rd2 = mh.build_reading("兑", "离", 1, cast_info=ci)
        self.assertEqual(rd2["external_context"]["source"], "未提供")
        self.assertEqual(rd2["external_context"]["waiying"], [])


class LiuyaoTests(unittest.TestCase):
    def test_qian(self):
        r = ly.build_liuyao(lines=[7, 7, 7, 7, 7, 7], category="求财",
                            cast_datetime=datetime(2026, 7, 7, 14, 30))
        b = r["ben_gua"]
        self.assertEqual(b["full_name"], "乾为天")
        self.assertEqual((b["palace"], b["stage"], b["shi"], b["ying"]), ("乾", "本宫", 6, 3))
        qins = [x["qin"] for x in r["lines"]]
        self.assertEqual(qins, ["子孙", "妻财", "父母", "官鬼", "兄弟", "父母"])
        self.assertEqual(r["lines"][0]["najia"], "甲子")
        self.assertEqual(r["lines"][3]["najia"], "壬午")
        self.assertEqual(r["lines"][0]["liushen"], "玄武")  # 壬日起玄武
        self.assertEqual(r["cast"]["day_pillar"]["ganzhi"], "壬午")
        self.assertEqual(r["cast"]["xunkong"], ["申", "酉"])
        self.assertEqual(r["cast"]["month_command"]["branch"], "未")
        self.assertEqual(r["yongshen"]["lines"], [2])
        self.assertEqual(r["yongshen"]["shen_relations"]["原神"], "子孙")
        self.assertIn("六冲卦", b["special"])

    def test_kun_and_relations(self):
        r = ly.build_liuyao(lines=[8, 8, 8, 8, 8, 8], cast_datetime=datetime(2026, 7, 7, 14, 30))
        self.assertEqual(r["ben_gua"]["full_name"], "坤为地")
        self.assertEqual([x["qin"] for x in r["lines"]], ["兄弟", "父母", "官鬼", "兄弟", "妻财", "子孙"])
        self.assertEqual(r["lines"][0]["najia"], "乙未")
        self.assertIn("月破", r["lines"][3]["flags"])
        self.assertEqual(r["lines"][5]["najia"], "癸酉")

    def test_kun_zhi_jie_and_moving(self):
        # 6,7,8,9,7,8 -> 泽水困 (兑宫一世) 之 水泽节; 动爻 1,4
        r = ly.build_liuyao(lines="6,7,8,9,7,8", category="求财",
                            cast_datetime=datetime(2026, 7, 7, 14, 30))
        self.assertEqual(r["ben_gua"]["full_name"], "泽水困")
        self.assertEqual(r["bian_gua"]["full_name"], "水泽节")
        self.assertEqual(r["moving_lines"], [1, 4])
        self.assertEqual(r["ben_gua"]["palace"], "兑")
        self.assertEqual(r["ben_gua"]["stage"], "一世")
        self.assertEqual((r["ben_gua"]["shi"], r["ben_gua"]["ying"]), (1, 4))
        self.assertIn("六合卦", r["ben_gua"]["special"])
        self.assertEqual(r["lines"][0]["changed"]["najia"], "丁巳")
        self.assertEqual(r["lines"][3]["changed"]["najia"], "戊申")
        self.assertIn("回头生", r["lines"][3]["changed"]["relation_to_original"])
        self.assertEqual(r["yongshen"]["lines"], [1])
        self.assertEqual(r["lines"][0]["liushen"], "玄武")

    def test_fushen_and_validation(self):
        # 天风姤 (乾宫一世) 缺妻财? find a hexagram with missing qin via generated data
        r = ly.build_liuyao(lines=[7, 7, 7, 7, 7, 7], category="事业",
                            cast_datetime=datetime(2026, 7, 7, 14, 30))
        self.assertEqual(r["yongshen"]["primary"], ["官鬼"])
        self.assertEqual(r["yongshen"]["shen_relations"]["原神"], "妻财")
        with self.assertRaises(ValueError):
            ly.parse_lines("7,8,9")
        with self.assertRaises(ValueError):
            ly.parse_lines("7,8,9,10,7,8")
        vals = ly.toss_coins()
        self.assertEqual(len(vals), 6)
        self.assertTrue(all(v in (6, 7, 8, 9) for v in vals))

    def test_liuyao_known_table(self):
        # 八宫卦名核对（乾宫、坎宫）
        qian = [ly.hex_info_by_key(u, l)["name"] for u, l in [
            ("乾", "乾"), ("乾", "巽"), ("乾", "艮"), ("乾", "坤"),
            ("巽", "坤"), ("艮", "坤"), ("离", "坤"), ("离", "乾")]]
        self.assertEqual(qian, ["乾", "姤", "遁", "否", "观", "剥", "晋", "大有"])
        kan = [ly.hex_info_by_key(u, l)["name"] for u, l in [
            ("坎", "坎"), ("坎", "兑"), ("坎", "震"), ("坎", "离"),
            ("兑", "离"), ("震", "离"), ("坤", "离"), ("坤", "坎")]]
        self.assertEqual(kan, ["坎", "节", "屯", "既济", "革", "丰", "明夷", "师"])

    @staticmethod
    def _lines_for(ben_name, bian_name):
        b = ly.hex_info_by_name(ben_name)["bits_bottom"]
        t = ly.hex_info_by_name(bian_name)["bits_bottom"]
        vals = []
        for x, y in zip(b, t):
            if x == y:
                vals.append(7 if x == "1" else 8)
            else:
                vals.append(9 if x == "1" else 6)
        return vals

    def test_advanced_rules(self):
        dt = datetime(2026, 7, 7, 14, 30)
        # 独发 + 卦内三合（乾初爻动；申子辰水局，仅一爻动）
        r = ly.build_liuyao(lines=[9, 7, 7, 7, 7, 7], category="求财", cast_datetime=dt)
        self.assertEqual(r["moving_pattern"]["type"], "独发")
        self.assertEqual(r["moving_pattern"]["focus_line"], 1)
        self.assertIn("独发", r["ben_gua"]["special"])
        water = [c for c in r["sanhe"]["candidates"] if c["group"] == "水局"][0]
        self.assertEqual(water["mode"], "卦内三合")
        self.assertIn("一爻动", water["status"])
        self.assertTrue(water["shi_in_group"] is False)
        # 独静（五爻动、唯上爻静）
        r5 = ly.build_liuyao(lines=[9, 9, 9, 9, 9, 7], category="事业", cast_datetime=dt)
        self.assertEqual(r5["moving_pattern"]["type"], "独静")
        self.assertEqual(r5["moving_pattern"]["focus_line"], 6)
        # 全静
        rq = ly.build_liuyao(lines=[7, 7, 7, 7, 7, 7], category="求财", cast_datetime=dt)
        self.assertEqual(rq["moving_pattern"]["type"], "六爻安静（全静）")
        self.assertIn("六爻安静", rq["ben_gua"]["special"])
        # 反吟/伏吟对照古籍例：比之井（内卦反吟）、姤之恒（外卦伏吟）
        rb = ly.build_liuyao(lines=self._lines_for("比", "井"), category="事业", cast_datetime=dt)
        self.assertEqual(rb["fanfu"]["inner"]["type"], "反吟")
        self.assertIn("内卦反吟", rb["ben_gua"]["special"])
        rh = ly.build_liuyao(lines=self._lines_for("姤", "恒"), category="事业", cast_datetime=dt)
        self.assertEqual(rh["fanfu"]["outer"]["type"], "伏吟")
        self.assertIn("外卦伏吟", rh["ben_gua"]["special"])
        txt = ly.format_liuyao_text(rh)
        self.assertIn("反吟伏吟", txt)
        self.assertIn("动爻格局", txt)
        # 进退神：水雷屯二爻寅化卯为进神；乾之履三爻辰化丑为退神
        rj = ly.build_liuyao(lines=[7, 6, 8, 8, 7, 8], category="求财", cast_datetime=dt)
        self.assertEqual(rj["lines"][1]["changed"]["advance_retreat"], "进神")
        self.assertIn("化进神", rj["lines"][1]["changed"]["relation_to_original"])
        rt = ly.build_liuyao(lines=[7, 7, 9, 7, 7, 7], category="求财", cast_datetime=dt)
        self.assertEqual(rt["lines"][2]["changed"]["advance_retreat"], "退神")
        self.assertIn("化退神", rt["lines"][2]["changed"]["relation_to_original"])


class QuoteAndCliTests(unittest.TestCase):
    def test_quotes_bank(self):
        q = json.loads((SKILL / "assets" / "classics" / "quotes.json").read_text(encoding="utf-8"))
        ids = set()
        total = 0
        for sec in ("bazi", "ziwei", "meihua", "liuyao", "zhouyi"):
            for item in q["quotes"][sec]:
                self.assertTrue(item["book"] and item["chapter"] and item["quote"] and item["use"])
                self.assertNotIn(item["id"], ids)
                ids.add(item["id"])
                total += 1
        self.assertGreaterEqual(total, 60)
        md = (SKILL / "references" / "classical-quotes.md").read_text(encoding="utf-8")
        self.assertIn("初筮告，再三渎，渎则不告", md)
        self.assertIn("旺则宜泄宜伤，衰则喜帮喜助", md)
        self.assertNotIn("体gin", md)

    def test_cli_all_json_and_markdown(self):
        cmd = [sys.executable, str(CLI), "all", "--solar", "1990-05-15", "--hour", "12:00",
               "--sex", "男", "--now", "2026-12-21", "--question", "测试",
               "--meihua-hex", "兑,离,1", "--liuyao-lines", "6,7,8,9,7,8",
               "--liuyao-category", "事业", "--format", "json"]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True)
        data = json.loads(proc.stdout)
        self.assertTrue(set(["bazi", "ziwei", "meihua", "liuyao", "meta"]).issubset(data.keys()))
        self.assertEqual(data["meihua"]["main_hexagram"]["name"], "革")
        self.assertEqual(data["liuyao"]["ben_gua"]["full_name"], "泽水困")
        self.assertTrue(any("夏令时" in w for w in data["meta"]["warnings"]))
        # markdown
        proc2 = subprocess.run(cmd[:-1] + ["markdown"], capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertIn("# 三命合参", proc2.stdout)
        self.assertIn("【六爻纳甲】", proc2.stdout)
        self.assertIn("泽火革", proc2.stdout)

    def test_cli_true_solar_and_dst(self):
        cmd = [sys.executable, str(CLI), "bazi", "--solar", "1990-05-15", "--hour", "12:00",
               "--sex", "男", "--longitude", "87.6", "--true-solar", "--dst-clock", "--format", "json"]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True)
        data = json.loads(proc.stdout)
        self.assertIn("true_solar", data["bazi"])
        self.assertTrue(any("真太阳时" in w for w in data["bazi"]["warnings"]))
        # 12:00 DST -> 11:00 standard, longitude 87.6 => about -126 min -> same day ~08:54
        self.assertTrue(data["bazi"]["true_solar"]["true_solar_time"].startswith("1990-05-15 08:"))

    def test_calendar_time_and_dst_policy(self):
        # 均时差改进公式与已知值对照（分钟）
        self.assertAlmostEqual(sm.equation_of_time_minutes(datetime(2024, 2, 11, 12, 0)), -14.23, places=1)
        self.assertAlmostEqual(sm.equation_of_time_minutes(datetime(2024, 11, 3, 12, 0)), 16.49, places=1)
        adj, info = sm.true_solar_datetime(datetime(2026, 5, 15, 12, 0), 116.4)
        self.assertIn("true_solar_time", info)
        self.assertEqual(len(info["true_solar_time"]), 19)  # YYYY-MM-DD HH:MM:SS
        self.assertLess(abs(info["offset_seconds"] - (-646)), 10)
        # DST 默认 auto 减 1 小时；standard 不减；clock/--dst-clock 兼容减 1
        base = [sys.executable, str(CLI), "bazi", "--solar", "1990-05-15", "--hour", "12:00",
                "--sex", "男", "--format", "json"]
        def run(extra):
            p = subprocess.run(base + extra, capture_output=True, text=True, encoding="utf-8", check=True)
            return json.loads(p.stdout)["bazi"]
        auto = run([])
        self.assertTrue(auto["dst"]["in_period"])
        self.assertTrue(auto["dst"]["applied"])
        self.assertEqual(auto["dst"]["effective_datetime"], "1990-05-15 11:00")
        std = run(["--dst-policy", "standard"])
        self.assertFalse(std["dst"]["applied"])
        self.assertEqual(std["dst"]["effective_datetime"], "1990-05-15 12:00")
        old = run(["--dst-clock"])
        self.assertTrue(old["dst"]["applied"])
        # 非夏令时日期不自动减
        p = subprocess.run([sys.executable, str(CLI), "bazi", "--solar", "1990-12-15", "--hour", "12:00",
                            "--sex", "男", "--format", "json"], capture_output=True, text=True, encoding="utf-8", check=True)
        d = json.loads(p.stdout)["bazi"]
        self.assertFalse(d["dst"]["in_period"])
        self.assertFalse(d["dst"]["applied"])

    def test_cli_meihua_and_liuyao_standalone(self):
        p1 = subprocess.run([sys.executable, str(CLI), "meihua", "--numbers", "27,43",
                             "--category", "求谋", "--format", "json"],
                            capture_output=True, text=True, encoding="utf-8", check=True)
        d1 = json.loads(p1.stdout)
        self.assertEqual(d1["meihua"]["main_hexagram"]["name"], "离")
        p2 = subprocess.run([sys.executable, str(CLI), "liuyao", "--lines", "6,7,8,9,7,8",
                             "--category", "求财", "--time", "2026-07-07 14:30", "--format", "json"],
                            capture_output=True, text=True, encoding="utf-8", check=True)
        d2 = json.loads(p2.stdout)
        self.assertEqual(d2["liuyao"]["ben_gua"]["palace"], "兑")
        p3 = subprocess.run([sys.executable, str(CLI), "meihua", "--upper", "兑", "--lower", "离",
                             "--moving", "1", "--waiying", "见少女折花", "--self-state", "行",
                             "--format", "json"], capture_output=True, text=True, encoding="utf-8", check=True)
        d3 = json.loads(p3.stdout)["meihua"]
        self.assertEqual(d3["external_context"]["waiying"], ["见少女折花"])
        self.assertEqual(d3["yingqi"]["confidence"], "低")
        p4 = subprocess.run([sys.executable, str(CLI), "ziwei", "--solar", "1990-05-15", "--hour", "12:00",
                             "--sex", "男", "--sihua-variant", "geng-tong-ke", "--format", "json"],
                            capture_output=True, text=True, encoding="utf-8", check=True)
        d4 = json.loads(p4.stdout)["ziwei"]
        self.assertEqual(d4["sihua_variant"], "geng-tong-ke")
        self.assertEqual(d4["sihua_table"]["科"], "天同")

    def test_cli_lunar_matches_solar(self):
        c1 = subprocess.run([sys.executable, str(CLI), "bazi", "--solar", "1990-05-15", "--hour", "12:00",
                             "--sex", "男", "--now", "2026-12-21", "--format", "json"],
                            capture_output=True, text=True, encoding="utf-8", check=True)
        c2 = subprocess.run([sys.executable, str(CLI), "bazi", "--lunar", "1990-04-21", "--hour", "12:00",
                             "--sex", "男", "--now", "2026-12-21", "--format", "json"],
                            capture_output=True, text=True, encoding="utf-8", check=True)
        j1, j2 = json.loads(c1.stdout), json.loads(c2.stdout)
        self.assertEqual(j1["bazi"]["pillars"], j2["bazi"]["pillars"])

    def test_no_leftover_junk_in_docs(self):
        for p in list((SKILL / "references").glob("*.md")) + [SKILL / "SKILL.md"]:
            txt = p.read_text(encoding="utf-8")
            for bad in ["体gin", "if False", "TODO", "placeholder"]:
                self.assertNotIn(bad, txt, msg="%s contains %s" % (p.name, bad))

    def test_skill_frontmatter(self):
        txt = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(txt.startswith("---\n"))
        front = txt.split("---", 2)[1]
        self.assertIn("name: sanming-hecan", front)
        self.assertIn("description:", front)
        for kw in ["八字", "紫微斗数", "梅花易数", "六爻"]:
            self.assertIn(kw, front)

    def test_cli_modes_and_aliases(self):
        base = [sys.executable, str(CLI), "bazi", "--solar", "1990-05-15",
                "--hour", "12:00", "--sex", "男", "--now", "2026-12-21"]
        # default auto
        p_auto = subprocess.run(base + ["--format", "json"],
                                capture_output=True, text=True, encoding="utf-8", check=True)
        d_auto = json.loads(p_auto.stdout)
        self.assertEqual(d_auto["meta"]["output_mode"], "auto")
        self.assertEqual(d_auto["meta"]["command"], "bazi")
        # developer & aliases
        for flag in ("developer", "dev", "full"):
            p = subprocess.run(base + ["--mode", flag, "--format", "json"],
                               capture_output=True, text=True, encoding="utf-8", check=True)
            d = json.loads(p.stdout)
            self.assertEqual(d["meta"]["output_mode"], "developer")
        p_dev_md = subprocess.run(base + ["--mode", "developer", "--format", "markdown"],
                                  capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertIn("开发者完整解读模式", p_dev_md.stdout)
        self.assertIn("当前指定【开发者完整模式】", p_dev_md.stdout)
        # querent & aliases across subcommands
        for flag in ("querent", "plain", "user"):
            p = subprocess.run(
                [sys.executable, str(CLI), "meihua", "--numbers", "27,43",
                 "--mode", flag, "--format", "json"],
                capture_output=True, text=True, encoding="utf-8", check=True)
            d = json.loads(p.stdout)
            self.assertEqual(d["meta"]["output_mode"], "querent")
        p_q_md = subprocess.run(base + ["--mode", "querent", "--format", "markdown"],
                                capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertIn("询问者纯文字模式", p_q_md.stdout)
        self.assertIn("不得直接展示给询问者", p_q_md.stdout)
        self.assertIn("当前指定【询问者纯文字模式】", p_q_md.stdout)
        # invalid mode -> exit code 2
        p_bad = subprocess.run(base + ["--mode", "invalid_mode"],
                               capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p_bad.returncode, 2)

    def test_dual_mode_docs_and_querent_example(self):
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        proto = (SKILL / "references" / "interpretation-protocol.md").read_text(encoding="utf-8")
        for doc in (skill, proto):
            self.assertIn("developer", doc)
            self.assertIn("querent", doc)
            self.assertIn("零 Markdown", doc)
        qtxt = (SKILL / "examples" / "sample_interpretation_querent.txt").read_text(encoding="utf-8")
        self.assertGreaterEqual(len(qtxt.strip()), 400)
        # 严格零 Markdown 校验
        for bad_md in ("#", "**", "*", "`", "|", ">", "---", "- ["):
            self.assertNotIn(bad_md, qtxt, msg="querent example contains Markdown token: %s" % bad_md)
        for line in qtxt.splitlines():
            s = line.lstrip()
            self.assertFalse(s.startswith(("- ", "• ", "1. ", "2. ")), msg="list marker found: %s" % line)
        # 不泄露术数黑话、古籍书名号或工程字段
        for jargon in ("庚午", "辛巳", "庚辰", "壬午", "七杀", "自刑", "三方四正", "化忌",
                       "空宫", "地空", "体用", "用克体", "官鬼", "旬空", "月破",
                       "合参矩阵", "置信度", "可证伪", "《", "》", "--dst-clock", "sanming.py"):
            self.assertNotIn(jargon, qtxt, msg="querent example leaks jargon: %s" % jargon)
        # 保留核心反迎合结论、时间边界提醒与现实声明
        for must_have in ("裸辞", "2027", "夏令时", "不是科学预测"):
            self.assertIn(must_have, qtxt)

    def test_mode_open_question_and_interactive_protocol_docs(self):
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        proto = (SKILL / "references" / "interpretation-protocol.md").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for kw in ("开局", "开发者模式", "询问者模式", "全局", "校准"):
            self.assertIn(kw, skill)
            self.assertIn(kw, proto)
        self.assertIn("先询问", skill)
        self.assertIn("逐步", skill)
        self.assertIn("未做现实校准", skill)
        self.assertIn("未做现实校准", proto)
        self.assertIn("直接给结论", proto)
        self.assertIn("开局先问模式", readme)
        self.assertIn("逐步互动解读", readme)


class EnrichAndTreeTests(unittest.TestCase):
    """算法补层（enrichBazi 移植）与文墨天机风格树状文本（--format text）。"""

    @classmethod
    def setUpClass(cls):
        cmd = [sys.executable, str(CLI), "all", "--solar", "1991-11-14", "--hour", "09:30",
               "--sex", "男", "--place", "北京", "--now", "2026-12-26", "--format", "json"]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True)
        cls.chart = json.loads(proc.stdout)
        cls.en = cls.chart["bazi"]["enrich"]

    def test_enrich_core_signals(self):
        en = self.en
        self.assertTrue(en["available"])
        self.assertEqual(en["geju"]["primary"], "偏财格")
        self.assertEqual(en["geju"]["confidence"], "中")
        self.assertEqual(en["wangshuai"]["verdict"], "偏弱")
        self.assertAlmostEqual(en["wangshuai"]["score"], -2.8, places=1)
        self.assertEqual(en["tiaohou"], ["甲", "丙"])
        self.assertEqual(en["wuxing_stats"]["surface"], {"木": 0, "火": 2, "土": 3, "金": 1, "水": 2})
        self.assertEqual(en["wuxing_stats"]["missing"], ["木"])
        self.assertEqual(en["wuxing_wangxiang"]["水"], "旺")
        self.assertEqual(en["nayin"]["日"], "霹雳火")
        self.assertEqual(en["xingyun"]["时"], "临官")
        self.assertEqual(en["zizuo"]["时"], "帝旺")

    def test_enrich_relations_and_pillar_verdicts(self):
        en = self.en
        gan = {(r["type"], tuple(r["gans"])) for r in en["gan_relations"]}
        self.assertIn(("天干相克", ("辛", "丁")), gan)
        zhi = {(r["type"], tuple(r["zhi"])) for r in en["zhi_relations"]}
        self.assertIn(("六冲", ("亥", "巳")), zhi)
        self.assertIn(("六害", ("未", "子")), zhi)
        self.assertIn(("暗合", ("子", "巳")), zhi)
        self.assertTrue(any(r["type"] in ("拱合", "拱会") for r in en["zhi_relations"]))
        pv = {p["pillar"]: p["verdict"] for p in en["pillar_verdicts"]}
        self.assertEqual(pv["月"], "盖头")
        self.assertEqual(pv["时"], "天地同气")

    def test_bazi_view_includes_enrich(self):
        r = bc.compute(date(1991, 11, 14), hour=9, minute=30, sex="男",
                       now=datetime(2026, 12, 26, tzinfo=bc.BJ))
        v = bv.build_bazi_view(r, 2026, 12)
        self.assertIn("enrich", v)
        self.assertTrue(v["enrich"]["available"])
        self.assertEqual(v["enrich"]["geju"]["primary"], "偏财格")
        txt = bv.format_bazi_text(v)
        self.assertIn("偏财格", txt)
        self.assertIn("调候用神", txt)

    def test_cli_format_text_tree(self):
        cmd = [sys.executable, str(CLI), "all", "--solar", "1991-11-14", "--hour", "09:30",
               "--sex", "男", "--place", "北京", "--now", "2026-12-26", "--format", "text"]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True)
        t = proc.stdout
        for kw in ("紫微斗数命盘", "├基本信息", "├生年四化", "├命盘十二宫", "├当前运限", "├结构提示",
                   "八字命盘", "├四柱", "├大运", "├分析流年", "├算法补层",
                   "格局 : 偏财格", "旺衰 : 偏弱", "调候用神 : 甲、丙", "enrichBazi 移植"):
            self.assertIn(kw, t)
        self.assertEqual(t.count("宫["), 12)
        self.assertIn("★当前", t)
        self.assertIn("命宫", t)

    def test_cli_format_text_unknown_hour(self):
        cmd = [sys.executable, str(CLI), "bazi", "--solar", "1990-05-15", "--sex", "男",
               "--now", "2026-12-21", "--format", "text"]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True)
        t = proc.stdout
        self.assertIn("八字命盘", t)
        self.assertNotIn("紫微斗数命盘", t)
        self.assertIn("时柱 : 未知", t)
        self.assertIn("时辰未知", t)
        self.assertIn("├口径与警告", t)


if __name__ == "__main__":
    unittest.main(verbosity=2)
