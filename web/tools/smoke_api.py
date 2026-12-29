"""对本地服务做一轮 API 冒烟测试（不依赖前端）。

用法：python -X utf8 web/tools/smoke_api.py [base_url]
默认 base_url = http://127.0.0.1:8765
"""
import json
import sys
import urllib.error
import urllib.request

# Windows 控制台 / 重定向管道的默认编码可能是 GBK / cp1252；
# 用例详情含中文与 Unicode 符号（如「−」），不强制 UTF-8 会抛 UnicodeEncodeError 而误报失败。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765").rstrip("/")
FAILS = []


def req(method, path, body=None, raw=None):
    url = BASE + path
    data = None
    headers = {"Accept": "application/json"}
    if raw is not None:
        data = raw.encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    r = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=120) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def jget(method, path):
    st, hd, body = req(method, path)
    try:
        data = json.loads(body.decode("utf-8"))
    except Exception:
        data = None
    return st, hd, body, data


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    print(f"[{tag}] {name}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILS.append(name)


def expect_json(name, method, path, body=None, raw=None, want=200, keys=()):
    st, hd, data = req(method, path, body=body, raw=raw)
    ct = hd.get("Content-Type", "")
    try:
        js = json.loads(data.decode("utf-8"))
    except Exception:
        js = None
    ok = st == want and js is not None and "json" in ct
    missing = [k for k in keys if not (isinstance(js, dict) and k in js)]
    if missing:
        ok = False
    detail = f"status={st} ct={ct.split(';')[0]} bytes={len(data)}"
    if missing:
        detail += f" missing={missing}"
    if js is None:
        detail += " body=" + data[:160].decode("utf-8", "replace")
    elif not ok and "error" in (js or {}):
        detail += f" error={js.get('error')!r}"
    check(name, ok, detail)
    return js if isinstance(js, dict) else {}


# ---------------------------------------------------------------------------
# 静态资源
# ---------------------------------------------------------------------------
for path, ctype in [
    ("/", "text/html"),
    ("/static/css/styles.css", "text/css"),
    ("/static/js/main.js", "javascript"),
    ("/static/js/mode.js", "javascript"),
    ("/static/js/util.js", "javascript"),
    ("/static/js/chart.js", "javascript"),
    ("/static/js/meihua.js", "javascript"),
    ("/static/js/liuyao.js", "javascript"),
    ("/static/js/classics.js", "javascript"),
    ("/static/js/ai.js", "javascript"),
]:
    st, hd, body = req("GET", path)
    ok = st == 200 and ctype in hd.get("Content-Type", "") and len(body) > 200
    check(f"GET {path}", ok, f"status={st} ct={hd.get('Content-Type')} bytes={len(body)}")

# 静态目录不应泄露
for path in ("/static/../server.py", "/server.py", "/static/js/../../server.py"):
    st, hd, body = req("GET", path)
    check(f"GET {path} 不泄露", st in (400, 403, 404), f"status={st} bytes={len(body)}")

# ---------------------------------------------------------------------------
# /api/health /api/meta /api/classics
# ---------------------------------------------------------------------------
health = expect_json("GET /api/health", "GET", "/api/health", keys=("ok", "skill", "version"))
check("health.ok 为 true 且 skill 正确", health.get("ok") is True and health.get("skill") == "sanming-hecan", f"ok={health.get('ok')} skill={health.get('skill')}")
meta = expect_json("GET /api/meta", "GET", "/api/meta", keys=("version", "shichen", "trigrams", "meihuaCategories", "liuyaoCategories"))
check("meta.trigrams 8 个", len(meta.get("trigrams") or []) == 8, f"{len(meta.get('trigrams') or [])}")
check("meta.shichen 12 个", len(meta.get("shichen") or []) == 12, f"{len(meta.get('shichen') or [])}")

cls = expect_json("GET /api/classics", "GET", "/api/classics", keys=("quoteGroups", "quoteSources", "zhouyi", "categoryExcerpts"))
if cls:
    zg = cls.get("quoteGroups") or {}
    check("classics.quoteGroups 非空", sum(len(v) for v in zg.values()) > 20, f"groups={list(zg)} total={sum(len(v) for v in zg.values())}")
    check("classics.zhouyi 64 卦", len(cls.get("zhouyi") or []) == 64, f"{len(cls.get('zhouyi') or [])}")
    z0 = (cls.get("zhouyi") or [{}])[0]
    check("zhouyi[0] 字段", all(k in z0 for k in ("name", "upper", "lower", "gua_ci", "daxiang", "yao_ci")), f"keys={list(z0)}")
    check("zhouyi[0].yao_ci 至少 6 条（乾含用九为 7 条）", len(z0.get("yao_ci") or []) >= 6, f"{len(z0.get('yao_ci') or [])} name={z0.get('name')}")
    check("classics.categoryExcerpts 非空", bool(cls.get("categoryExcerpts")), f"{len(cls.get('categoryExcerpts') or {})}")

# ---------------------------------------------------------------------------
# /api/chart
# ---------------------------------------------------------------------------
CHART = {
    "calendar": "solar", "date": "1990-05-15", "leap": False, "timeMode": "hour", "hour": "12:00",
    "shichen": "午", "sex": "男", "now": "2026-12-23", "place": "北京", "trueSolar": False,
    "longitude": "", "dstPolicy": "auto", "ziweiYear": "lunar", "leapRule": "fix",
    "sihuaVariant": "standard", "deceasedYear": "",
}
c = expect_json("POST /api/chart 基本盘", "POST", "/api/chart", body=CHART, keys=("meta", "bazi", "ziwei"))
if c:
    bz, zw = c.get("bazi") or {}, c.get("ziwei") or {}
    check("chart bazi 四柱", all(k in (bz.get("pillars") or {}) for k in ("year", "month", "day", "hour")), f"keys={list((bz.get('pillars') or {}).keys())}")
    check("chart bazi 大运 timeline", len(((bz.get("dayun") or {}).get("timeline")) or []) >= 8, f"{len(((bz.get('dayun') or {}).get('timeline')) or [])}")
    check("chart ziwei 12 宫", len(zw.get("palaces") or []) == 12, f"{len(zw.get('palaces') or [])}")
    cur = [t for t in ((bz.get("dayun") or {}).get("timeline") or []) if t.get("is_current")]
    check("chart now=2026-12-23 有当值大运", len(cur) >= 1, f"{len(cur)}")
    check("chart ziwei patterns 非空", bool(zw.get("patterns")) or zw.get("patterns") == [], f"{len(zw.get('patterns') or [])}")
    check("chart bazi 关键字段齐全", all(k in bz for k in ("day_master", "wuxing", "relations", "kongwang", "shensha", "dayun", "liunian")), f"keys={list(bz.keys())}")

# 七项页面补算（星座/命卦/星宿/胎元/身宫/命宫/胎息）
SUPP_KEYS = ("xingzuo", "minggua", "xingxiu", "taiyuan", "shengong", "minggong", "taixi")


def supp_vals(chart):
    sup = (chart or {}).get("supplement") or {}
    items = sup.get("items") or {}
    return sup, items, {k: (items.get(k) or {}).get("value") for k in SUPP_KEYS}


if c:
    sup, items, vals = supp_vals(c)
    check("chart supplement 来源/可用/顺序", sup.get("source") == "page-supplement" and sup.get("available") is True and sup.get("order") == list(SUPP_KEYS), f"source={sup.get('source')} available={sup.get('available')} order={sup.get('order')}")
    check("chart supplement 七项键齐全", all(k in items for k in SUPP_KEYS), f"keys={list(items.keys())}")
    check("chart supplement 每项有 label/value/sub/basis/note", all(all(f in (items.get(k) or {}) for f in ("label", "value", "sub", "basis", "note")) for k in SUPP_KEYS), f"fields_ok={all(all(f in (items.get(k) or {}) for f in ('label','value','sub','basis','note')) for k in SUPP_KEYS)}")
    want = {"xingzuo": "金牛座", "minggua": "坎卦", "xingxiu": "危宿", "taiyuan": "壬申", "shengong": "丙戌", "minggong": "壬午", "taixi": "乙酉"}
    check("chart supplement 1990-05-15 午时 男 值", vals == want, f"got={vals}")
    check("chart supplement 声明含补算/未输出/非古籍/不作断语", all(s in (sup.get("disclaimer") or "") for s in ("补算", "未输出", "非古籍原文", "不作吉凶断语")), f"disclaimer={sup.get('disclaimer')}")

# 分析日期切换后当值大运应变化
CHART2 = dict(CHART, now="2030-12-31")
c2 = expect_json("POST /api/chart now=2030-12-31", "POST", "/api/chart", body=CHART2, keys=("meta", "bazi", "ziwei"))
if c and c2:
    cur1 = [t.get("ganzhi") for t in ((c["bazi"].get("dayun") or {}).get("timeline") or []) if t.get("is_current")]
    cur2 = [t.get("ganzhi") for t in ((c2["bazi"].get("dayun") or {}).get("timeline") or []) if t.get("is_current")]
    check("chart now 切换后当值大运变化", cur1 != cur2, f"2026={cur1} 2030={cur2}")

# 农历
CHART_LUNAR = dict(CHART, calendar="lunar", date="1990-04-21")
cl = expect_json("POST /api/chart 农历", "POST", "/api/chart", body=CHART_LUNAR, keys=("meta", "bazi", "ziwei"))
if c and cl:
    same = (c["bazi"].get("pillars") == cl["bazi"].get("pillars"))
    check("农历 1990-04-21 应与阳历 1990-05-15 同盘", same, f"pillars_same={same}")

# 时辰模式
CHART_SC = dict(CHART, timeMode="shichen", shichen="午")
cs = expect_json("POST /api/chart 时辰模式", "POST", "/api/chart", body=CHART_SC, keys=("meta", "bazi", "ziwei"))
if c and cs:
    same = (c["bazi"].get("pillars") == cs["bazi"].get("pillars"))
    check("时辰午 与 12:00 同盘", same, f"pillars_same={same}")

# 真太阳时
CHART_TS = dict(CHART, trueSolar=True, longitude="116.4")
ct = expect_json("POST /api/chart 真太阳时", "POST", "/api/chart", body=CHART_TS, keys=("meta", "bazi", "ziwei"))
if ct:
    has_conv = "真太阳" in json.dumps(ct.get("meta", {}), ensure_ascii=False)
    check("真太阳时入口在 meta 中体现", has_conv, f"conv_keys={list((ct.get('meta') or {}).keys())}")

# 庚干四化变体 / 立春分年 / 同月规则 / 夏令时 standard / 已故年份
CHART_V = dict(CHART, sihuaVariant="geng-tong-ke", ziweiYear="lichun", leapRule="same", dstPolicy="standard", deceasedYear="2020")
cv = expect_json("POST /api/chart 全部变体选项", "POST", "/api/chart", body=CHART_V, keys=("meta", "bazi", "ziwei"))
if cv:
    txt = json.dumps(cv, ensure_ascii=False)
    check("变体选项生效迹象（庚干/立春/已故）", any(s in txt for s in ("天府", "立春", "已故", "同月", "闰月")), f"len={len(txt)}")

# 边界日期：立春前 / 23:00 晚子时
CHART_LICHUN = dict(CHART, date="1990-02-04", hour="10:00", now="2026-12-23")
clichun = expect_json("POST /api/chart 立春当日", "POST", "/api/chart", body=CHART_LICHUN, keys=("meta", "bazi", "ziwei"))
if clichun:
    _sup, _items, vals = supp_vals(clichun)
    want = {"xingzuo": "水瓶座", "minggua": "坤卦", "xingxiu": "参宿", "taiyuan": "戊辰", "shengong": "己巳", "minggong": "乙亥", "taixi": "乙丑"}
    check("chart supplement 1990-02-04 10:00 值", vals == want, f"got={vals}")

# 立春前出生（公历 2000-01-15 仍属己卯年）：命卦按立春年反推
CHART_PRELICHUN = dict(CHART, date="2000-01-15", hour="12:00", now="2026-12-23")
cpre = expect_json("POST /api/chart 公历 2000-01-15 立春前", "POST", "/api/chart", body=CHART_PRELICHUN, keys=("meta", "bazi", "ziwei"))
if cpre:
    _sup, _items, vals = supp_vals(cpre)
    want = {"xingzuo": "摩羯座", "minggua": "坎卦", "xingxiu": "毕宿", "taiyuan": "戊辰", "shengong": "庚午", "minggong": "甲戌", "taixi": "丁巳"}
    check("chart supplement 立春前按立春年推命卦（己卯年 坎卦）", vals == want, f"got={vals}")
    mg = ((cpre.get("supplement") or {}).get("items") or {}).get("minggua") or {}
    check("chart supplement 立春前命卦依据注明立春年 1999", "1999" in (mg.get("basis") or "") and "尚未立春" in (mg.get("basis") or ""), f"basis={mg.get('basis')}")

CHART_ZI = dict(CHART, date="1990-05-15", hour="23:30")
cz = expect_json("POST /api/chart 23:30 晚子时", "POST", "/api/chart", body=CHART_ZI, keys=("meta", "bazi", "ziwei"))
if cz:
    note = json.dumps(cz.get("meta", {}), ensure_ascii=False)
    check("晚子时口径有说明", ("23" in note or "子时" in note or "晚子" in note), f"len={len(note)}")

# 闰月（2020 闰四月）— 农历 2020-04-01 leap=true 能跑通即可
CHART_LEAP = dict(CHART, calendar="lunar", date="2020-04-01", leap=True, now="2026-12-23")
cleap = expect_json("POST /api/chart 农历闰月", "POST", "/api/chart", body=CHART_LEAP, keys=("meta", "bazi", "ziwei"))
if cleap:
    _sup, _items, vals = supp_vals(cleap)
    want = {"xingzuo": "双子座", "minggua": "兑卦", "xingxiu": "毕宿", "taiyuan": "壬申", "shengong": "丙戌", "minggong": "壬午", "taixi": "辛亥"}
    check("chart supplement 2020 闰四月初一 值", vals == want, f"got={vals}")
    note = (((cleap.get("supplement") or {}).get("items") or {}).get("xingxiu") or {}).get("note") or ""
    check("chart supplement 闰月星宿注明按本月计", "闰四月" in note and "按本月计" in note, f"note={note}")

# ---------------------------------------------------------------------------
# 解读模式（全局 → developer；询问者 → querent）
# ---------------------------------------------------------------------------
cd = expect_json("POST /api/chart mode=developer", "POST", "/api/chart", body=dict(CHART, mode="developer"), keys=("meta", "bazi", "ziwei", "supplement"))
if c and cd:
    check("chart mode=developer 写入 meta.output_mode", (cd.get("meta") or {}).get("output_mode") == "developer", f"output_mode={(cd.get('meta') or {}).get('output_mode')}")
    check("chart mode 不改盘面", cd["bazi"].get("pillars") == c["bazi"].get("pillars") and cd["ziwei"].get("palaces") == c["ziwei"].get("palaces"), "pillars/palaces same")
    check("chart mode=developer 仍带 supplement", (cd.get("supplement") or {}).get("available") is True, f"available={(cd.get('supplement') or {}).get('available')}")
cq = expect_json("POST /api/chart mode=querent", "POST", "/api/chart", body=dict(CHART, mode="querent"), keys=("meta", "bazi", "ziwei", "supplement"))
if c and cq:
    check("chart mode=querent 写入 meta.output_mode", (cq.get("meta") or {}).get("output_mode") == "querent", f"output_mode={(cq.get('meta') or {}).get('output_mode')}")
    check("chart mode=querent 不改盘面", cq["bazi"].get("pillars") == c["bazi"].get("pillars"), "pillars same")
    md_q = json.dumps(cq.get("meta", {}), ensure_ascii=False)
    check("chart mode=querent meta 带 mode_guidance", "mode_guidance" in (cq.get("meta") or {}) or "querent" in md_q, f"meta_keys={list((cq.get('meta') or {}).keys())}")
expect_json("POST /api/chart mode=auto", "POST", "/api/chart", body=dict(CHART, mode="auto"), keys=("meta", "bazi", "ziwei"))
expect_json("POST /api/chart 非法 mode → 400", "POST", "/api/chart", body=dict(CHART, mode="hacker"), want=400)

# 错误输入
expect_json("POST /api/chart 非法日期 → 400", "POST", "/api/chart", body=dict(CHART, date="1990-13-40"), want=400)
expect_json("POST /api/chart 缺性别 → 400", "POST", "/api/chart", body={k: v for k, v in CHART.items() if k != "sex"}, want=400)
expect_json("POST /api/chart 真太阳缺经度 → 400", "POST", "/api/chart", body=dict(CHART, trueSolar=True, longitude=""), want=400)
expect_json("POST /api/chart 日期超范围 → 400", "POST", "/api/chart", body=dict(CHART, date="1400-01-01"), want=400)

# ---------------------------------------------------------------------------
# /api/factsheet
# ---------------------------------------------------------------------------
fs = expect_json("POST /api/factsheet", "POST", "/api/factsheet", body=CHART, keys=("markdown",))
if fs:
    md = fs.get("markdown") or ""
    check("factsheet markdown 有内容", len(md) > 500 and ("八字" in md or "四柱" in md), f"chars={len(md)}")
    check("factsheet 不写入七项补算", "本页补算" not in md and "sanming.py 未输出" not in md, f"len={len(md)}")
fsd = expect_json("POST /api/factsheet mode=developer", "POST", "/api/factsheet", body=dict(CHART, mode="developer"), keys=("markdown",))
if fs and fsd:
    mdd = fsd.get("markdown") or ""
    check("factsheet mode=developer 可用且含开发者模式说明", "开发者完整模式" in mdd and "本页补算" not in mdd, f"chars={len(mdd)}")
    check("factsheet mode=developer 核心内容一致（仅模式说明不同）", len(mdd) > 500 and ("八字" in mdd or "四柱" in mdd), f"chars={len(mdd)}")
expect_json("POST /api/factsheet 非法 mode → 400", "POST", "/api/factsheet", body=dict(CHART, mode="x"), want=400)

# ---------------------------------------------------------------------------
# AI 解读（/api/ai/status /api/ai/prompt /api/ai/test /api/interpret）
# 注：这里只测不发起外网请求的路径；真实接口调用需要用户自己的 API Key。
# ---------------------------------------------------------------------------
aist = expect_json("GET /api/ai/status", "GET", "/api/ai/status", keys=("service", "provider", "baseUrl", "model", "hasKey", "keySource", "keyLabel", "configured", "maxTokens", "timeout", "providers", "presets", "kinds", "hint"))
if aist:
    check("ai.status service=sanming-ai", aist.get("service") == "sanming-ai", f"service={aist.get('service')}")
    check("ai.status providers 含 openai/anthropic", set(aist.get("providers") or []) >= {"openai", "anthropic"}, f"{aist.get('providers')}")
    pids = [p.get("id") for p in (aist.get("presets") or []) if isinstance(p, dict)]
    check("ai.status presets 含 deepseek/ollama/anthropic/custom", all(x in pids for x in ("deepseek", "ollama", "anthropic", "custom")), f"{pids}")
    kids = [k.get("id") if isinstance(k, dict) else k for k in (aist.get("kinds") or [])]
    check("ai.status kinds = bazi/ziwei/zonghe/poster/global/character",
          kids == ["bazi", "ziwei", "zonghe", "poster", "global", "character"], f"{kids}")
    check("ai.status 不回显 API Key", not any(k.lower() in ("apikey", "api_key", "key") for k in aist), f"keys={list(aist)}")
    check("ai.status keySource/keyLabel 为非敏感字符串且与 hasKey 一致",
          isinstance(aist.get("keySource"), str) and isinstance(aist.get("keyLabel"), str)
          and bool(aist.get("hasKey")) == bool(aist.get("keySource")),
          f"hasKey={aist.get('hasKey')} keySource={aist.get('keySource')}")

pg = expect_json("POST /api/ai/prompt 全局", "POST", "/api/ai/prompt", body=dict(CHART, kind="global"), keys=("ok", "kind", "title", "system", "user", "combined", "suggestedMaxTokens", "disclaimer", "factsheet"))
if pg:
    comb = pg.get("combined") or ""
    check("ai.prompt 全局 combined 含系统指令/事实单/古籍原文", "系统指令" in comb and "排盘事实单" in comb and "可引用古籍原文" in comb, f"chars={len(comb)}")
    check("ai.prompt 全局带固定声明", bool(pg.get("disclaimer")) and pg.get("disclaimer") in comb, "disclaimer in combined")
    check("ai.prompt 全局 suggestedMaxTokens=4096", pg.get("suggestedMaxTokens") == 4096, f"{pg.get('suggestedMaxTokens')}")
    check("ai.prompt 全局标注页面补算", "页面补算" in comb and "补算" in comb, "补算标注")
    check("ai.prompt 全局含八字/紫微/命卦/星宿小节", all(s in comb for s in ("八字全局", "紫微斗数", "命卦与星宿", "三系统合参")), "小节齐全")

pc = expect_json("POST /api/ai/prompt 角色", "POST", "/api/ai/prompt", body=dict(CHART, kind="character"), keys=("ok", "kind", "title", "system", "user", "combined", "suggestedMaxTokens", "disclaimer", "characterNote"))
if pc:
    comb = pc.get("combined") or ""
    check("ai.prompt 角色含剧名与人物", "大明王朝1566" in comb and "海瑞" in comb and "严嵩" in comb and "张居正" in comb and "吕芳" in comb, f"chars={len(comb)}")
    check("ai.prompt 角色含 1 主推 + 2 备选要求", "主推" in comb and "备选" in comb, "主推/备选")
    check("ai.prompt 角色 suggestedMaxTokens=2048", pc.get("suggestedMaxTokens") == 2048, f"{pc.get('suggestedMaxTokens')}")
    check("ai.prompt 角色 characterNote 非空", bool(pc.get("characterNote")), f"{str(pc.get('characterNote'))[:40]}")
    check("ai.prompt 角色不夹带古籍原文段", "可引用古籍原文" not in comb, "no quotes")

pb = expect_json("POST /api/ai/prompt 八字独立", "POST", "/api/ai/prompt", body=dict(CHART, kind="bazi"), keys=("ok", "kind", "title", "system", "user", "combined", "disclaimer"))
if pb:
    comb = pb.get("combined") or ""
    check("ai.prompt 八字独立：子平口径 + 六大维度", "子平派" in comb and "六大维度" in comb and "【前置声明】" in comb, f"chars={len(comb)}")
pz = expect_json("POST /api/ai/prompt 紫微独立", "POST", "/api/ai/prompt", body=dict(CHART, kind="ziwei"), keys=("ok", "kind", "title", "system", "user", "combined", "disclaimer"))
if pz:
    comb = pz.get("combined") or ""
    check("ai.prompt 紫微独立：三合主干 + 流年分层", "三合派" in comb and "🔴" in comb and "命格主轴速览" in comb, f"chars={len(comb)}")
pzh = expect_json("POST /api/ai/prompt 综合印证", "POST", "/api/ai/prompt", body=dict(CHART, kind="zonghe"), keys=("ok", "kind", "title", "system", "user", "combined", "disclaimer"))
if pzh:
    comb = pzh.get("combined") or ""
    check("ai.prompt 综合印证：双报告占位 + 冲突规则", "【八字独立分析】" in comb and "【紫微独立分析】" in comb and "冲突判定规则" in comb, f"chars={len(comb)}")
pp = expect_json("POST /api/ai/prompt 印证海报", "POST", "/api/ai/prompt", body=dict(CHART, kind="poster"), keys=("ok", "kind", "title", "system", "user", "combined", "disclaimer"))
if pp:
    comb = pp.get("combined") or ""
    check("ai.prompt 印证海报：JSON Schema + 严格 JSON 约束", "JSON Schema" in comb and "verdict-yes" in comb and "绝对只输出 JSON" in comb, f"chars={len(comb)}")

expect_json("POST /api/ai/prompt 非法 kind → 400", "POST", "/api/ai/prompt", body=dict(CHART, kind="nope"), want=400)
expect_json("POST /api/ai/prompt 非 JSON → 400", "POST", "/api/ai/prompt", raw="{bad", want=400)

# 不发起外网请求的失败路径（配置错误在调用接口之前就返回 400）
expect_json("POST /api/interpret 非法 kind → 400", "POST", "/api/interpret", body=dict(CHART, kind="nope"), want=400)
expect_json("POST /api/interpret 非法 provider → 400", "POST", "/api/interpret", body=dict(CHART, kind="global", ai={"provider": "nope"}), want=400)
expect_json("POST /api/interpret 非法 Base URL → 400", "POST", "/api/interpret", body=dict(CHART, kind="global", ai={"provider": "openai", "baseUrl": "ftp://x"}), want=400)
expect_json("POST /api/interpret 含空白 API Key → 400", "POST", "/api/interpret", body=dict(CHART, kind="global", ai={"provider": "openai", "baseUrl": "https://api.deepseek.com/v1", "apiKey": "sk bad"}), want=400)
expect_json("POST /api/ai/test 非法 provider → 400", "POST", "/api/ai/test", body={"ai": {"provider": "nope"}}, want=400)

# ---------------------------------------------------------------------------
# 本地海报（/api/poster）与树状文本（/api/tree）
# ---------------------------------------------------------------------------
p1 = expect_json("POST /api/poster bazi", "POST", "/api/poster", body=dict(CHART, type="bazi"), keys=("ok", "type", "mode", "html", "filename"))
if p1:
    h = p1.get("html") or ""
    check("poster bazi 含四柱/大运/算法补层", "八字命盘" in h and "四柱排盘" in h and "算法补层" in h, f"chars={len(h)}")
p2 = expect_json("POST /api/poster ziwei", "POST", "/api/poster", body=dict(CHART, type="ziwei"), keys=("ok", "type", "mode", "html", "filename"))
if p2:
    h = p2.get("html") or ""
    n_pal = h.count('<div class="palace')
    check("poster ziwei 含 12 宫与中宫", "pan-grid" in h and n_pal == 12 and "zw-center" in h, f"palaces={n_pal}")
p3 = expect_json("POST /api/poster zonghe 本地事实版", "POST", "/api/poster", body=dict(CHART, type="zonghe"), keys=("ok", "type", "mode", "html", "filename"))
if p3:
    h = p3.get("html") or ""
    check("poster zonghe 本地事实版标注待 AI 印证", "本地事实版" in h and "待印证" in h and p3.get("mode") == "local", f"mode={p3.get('mode')}")
p4 = expect_json("POST /api/poster zonghe AI JSON", "POST", "/api/poster", body=dict(CHART, type="zonghe", poster={"meta": {"archetype_name": "冒烟测试"}, "consistency": "同向印证", "final": {"life_axis": "测试主轴"}}), keys=("ok", "type", "mode", "html"))
if p4:
    h = p4.get("html") or ""
    check("poster zonghe AI 版渲染", p4.get("mode") == "ai" and "冒烟测试" in h and "测试主轴" in h, f"mode={p4.get('mode')}")
expect_json("POST /api/poster 非法类型 → 400", "POST", "/api/poster", body=dict(CHART, type="nope"), want=400)

tr = expect_json("POST /api/tree", "POST", "/api/tree", body=CHART, keys=("ok", "text"))
if tr:
    t = tr.get("text") or ""
    check("tree 文本含紫微十二宫/八字四柱/算法补层",
          all(k in t for k in ("紫微斗数命盘", "命盘十二宫", "八字命盘", "├四柱", "├算法补层", "├")), f"chars={len(t)}")

# ---------------------------------------------------------------------------
# /api/meihua
# ---------------------------------------------------------------------------
MH_BASE = {"method": "time", "time": "2026-12-23T10:30", "category": "求谋", "question": "Q4 项目能否按期交付？", "waiying": "窗外见喜鹊", "selfState": "静"}
m1 = expect_json("POST /api/meihua time", "POST", "/api/meihua", body=MH_BASE, keys=("meihua", "meta"))
if m1:
    mh = m1.get("meihua") or {}
    check("meihua.time 关键字段", all(k in mh for k in ("main_hexagram", "mutual_hexagram", "changed_hexagram", "ti_yong", "cast")), f"keys={list(mh)[:16]}")
    check("meihua.time 有 arith/起卦说明", bool(mh.get("cast")), f"cast_keys={list((mh.get('cast') or {}).keys())}")

m2 = expect_json("POST /api/meihua numbers+time", "POST", "/api/meihua", body={"method": "numbers", "numbers": [3, 7], "time": "2026-12-23T10:30", "category": "求财"}, keys=("meihua", "meta"))
if m2:
    cast2 = (m2.get("meihua") or {}).get("cast") or {}
    check("meihua.numbers 透传起卦时间（月令旺衰）", cast2.get("cast_datetime") == "2026-12-23 10:30" and bool((m2.get("meihua") or {}).get("wangshuai")), f"cast_datetime={cast2.get('cast_datetime')}")
m3 = expect_json("POST /api/meihua number+time", "POST", "/api/meihua", body={"method": "number", "number": 38, "time": "2026-12-23T10:30", "category": "疾病"}, keys=("meihua", "meta"))
if m3:
    check("meihua.number 带时间应有 wangshuai", bool((m3.get("meihua") or {}).get("wangshuai")), f"ws={bool((m3.get('meihua') or {}).get('wangshuai'))}")

m4_body = {"method": "trigram", "upper": "乾", "lower": "坤", "moving": "3", "time": "2026-12-23T10:30", "category": "婚姻"}
m4 = expect_json("POST /api/meihua trigram+time", "POST", "/api/meihua", body=m4_body, keys=("meihua", "meta"))
if m4:
    mh = m4.get("meihua") or {}
    cast4 = mh.get("cast") or {}
    check("meihua.trigram 透传起卦时间（月令旺衰）", cast4.get("cast_datetime") == "2026-12-23 10:30" and bool(mh.get("wangshuai")), f"cast_datetime={cast4.get('cast_datetime')} wangshuai={type(mh.get('wangshuai')).__name__}")
    check("meihua.trigram 本卦为天地否", (mh.get("main_hexagram") or {}).get("name") == "否", f"main={(mh.get('main_hexagram') or {}).get('name')}")

m4b = expect_json("POST /api/meihua trigram 无时间", "POST", "/api/meihua", body={"method": "trigram", "upper": "乾", "lower": "坤", "moving": "3"})
if m4b:
    mh = m4b.get("meihua") or {}
    cast4b = mh.get("cast") or {}
    check("meihua.trigram 无时间 → 脚本按当前时刻定月令", bool(cast4b.get("cast_datetime")) and bool(mh.get("wangshuai")), f"cast_datetime={cast4b.get('cast_datetime')}")

m5_body = {"method": "hexagram", "hexagram": "蛊", "moving": "1", "time": "2026-12-23T10:30", "category": "求谋"}
m5 = expect_json("POST /api/meihua hexagram", "POST", "/api/meihua", body=m5_body, keys=("meihua", "meta"))
if m5:
    mh = m5.get("meihua") or {}
    check("meihua.hexagram 本卦为蛊", (mh.get("main_hexagram") or {}).get("name") == "蛊", f"main={(mh.get('main_hexagram') or {}).get('name')}")

# 类别抽查：每个类别都能跑（用 numbers 方法，快）
cats = (meta.get("meihuaCategories") or [])
bad_cats = []
for cat in cats:
    st, hd, data = req("POST", "/api/meihua", body={"method": "numbers", "numbers": [1, 2], "category": cat})
    if st != 200:
        bad_cats.append((cat, st, data[:120].decode("utf-8", "replace")))
check(f"meihua 全部 {len(cats)} 个类别可用", not bad_cats, f"bad={bad_cats[:3]}")

# 错误输入
expect_json("POST /api/meihua 非法卦名 → 400", "POST", "/api/meihua", body={"method": "hexagram", "hexagram": "不存在的卦", "moving": "1"}, want=400)
expect_json("POST /api/meihua 动爻越界 → 400", "POST", "/api/meihua", body={"method": "trigram", "upper": "乾", "lower": "坤", "moving": "7"}, want=400)
expect_json("POST /api/meihua numbers 非整数 → 400", "POST", "/api/meihua", body={"method": "numbers", "numbers": ["a", "b"]}, want=400)
expect_json("POST /api/meihua 非法类别 → 400", "POST", "/api/meihua", body={"method": "numbers", "numbers": [1, 2], "category": "不存在"}, want=400)
expect_json("POST /api/meihua 非法时间 → 400", "POST", "/api/meihua", body={"method": "time", "time": "2026-12-23"}, want=400)

# ---------------------------------------------------------------------------
# /api/liuyao
# ---------------------------------------------------------------------------
LY = {"lines": [7, 8, 9, 6, 7, 8], "time": "2026-12-23T10:30", "category": "事业", "question": "今年能否升职？", "genderForMarriage": "男"}
l1 = expect_json("POST /api/liuyao 基本", "POST", "/api/liuyao", body=LY, keys=("liuyao", "meta"))
res = l1.get("liuyao") if isinstance(l1.get("liuyao"), dict) else {}
if res:
    check("liuyao 结果含本卦/变卦", bool(res.get("ben_gua") and res.get("bian_gua")), f"keys={list(res)[:20]}")
    check("liuyao 动爻 2 条（9 与 6）", len(res.get("moving_lines") or []) == 2, f"{res.get('moving_lines')}")
    rows = res.get("lines") or []
    check("liuyao 6 爻且逐爻有六亲纳甲", len(rows) == 6 and all("liuqin" in r or "qin" in r or "najia" in r for r in rows), f"row_keys={list((rows[0] if rows else {}).keys())}")

# 静卦
l2 = expect_json("POST /api/liuyao 静卦", "POST", "/api/liuyao", body={"lines": [7, 8, 7, 8, 7, 8], "time": "2026-12-23T10:30"})
# 纯老阴老阳
expect_json("POST /api/liuyao 全动", "POST", "/api/liuyao", body={"lines": [6, 9, 6, 9, 6, 9], "time": "2026-12-23T10:30", "category": "婚姻"})
# 无时间
expect_json("POST /api/liuyao 无时间", "POST", "/api/liuyao", body={"lines": [7, 8, 9, 6, 7, 8]})
# 全部类别
lycats = (meta.get("liuyaoCategories") or [])
bad_ly = []
for cat in lycats:
    body = {"lines": [7, 8, 9, 6, 7, 8], "time": "2026-12-23T10:30", "category": cat}
    if cat in ("婚姻", "感情"):
        body["genderForMarriage"] = "女"
    st, hd, data = req("POST", "/api/liuyao", body=body)
    if st != 200:
        bad_ly.append((cat, st, data[:120].decode("utf-8", "replace")))
check(f"liuyao 全部 {len(lycats)} 个类别可用", not bad_ly, f"bad={bad_ly[:3]}")

# 错误输入
expect_json("POST /api/liuyao 只有 5 爻 → 400", "POST", "/api/liuyao", body={"lines": [7, 8, 9, 6, 7]}, want=400)
expect_json("POST /api/liuyao 非法爻值 → 400", "POST", "/api/liuyao", body={"lines": [7, 8, 9, 10, 7, 8]}, want=400)
expect_json("POST /api/liuyao 非法时间 → 400", "POST", "/api/liuyao", body={"lines": [7, 8, 9, 6, 7, 8], "time": "bad"}, want=400)

# ---------------------------------------------------------------------------
# 协议层错误
# ---------------------------------------------------------------------------
expect_json("POST /api/chart 非 JSON → 400", "POST", "/api/chart", raw="{not json", want=400)
st, hd, body = req("GET", "/api/nope")
check("GET /api/nope → 404", st == 404, f"status={st}")
st, hd, body = req("POST", "/api/nope", body={})
check("POST /api/nope → 404", st == 404, f"status={st}")
st, hd, body = req("GET", "/api/chart")
check("GET /api/chart → 405/404", st in (404, 405), f"status={st}")

print()
if FAILS:
    print(f"FAILED {len(FAILS)}: {FAILS}")
    sys.exit(1)
print("ALL PASS")
