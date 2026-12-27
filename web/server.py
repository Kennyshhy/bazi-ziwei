#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三命合参 · 可交互排盘台 —— 本地 Web 服务（纯 Python 标准库）。

用法:
    python server.py                 # 默认 http://127.0.0.1:8765
    python server.py --port 9000 --open

本服务只监听本机回环地址，所有排盘/起卦都通过子进程调用技能脚本
scripts/sanming.py 完成；前端为纯静态资源。

可选 AI 解读：页面点击「生成 AI 解读 / 角色匹配」时，本服务会把排盘事实单
发给用户在页面设置里填写的 AI 接口（或环境变量 SANMING_AI_PROVIDER / BASE_URL /
API_KEY / MODEL / MAX_TOKENS / TIMEOUT 指定的接口）；不配置时可用「提示词包」
复制给任意 AI 本体。API Key 不写盘、不写日志、不在返回值或错误信息中回显。

技能仓库定位顺序：
1. 环境变量 SANMING_DIR；
2. 本文件所在目录的上一级（web/ 位于技能仓库内时的仓库根目录，含 scripts/sanming.py）；
3. 本文件上一级的 repo/bazi-ziwei（web/ 与技能仓库并列的独立部署布局）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import ai as ai_mod
import posters
from supplement import compute_supplement

BASE_DIR = Path(__file__).resolve().parent

# 冻结模式（PyInstaller 打成的 exe）：静态资源、脚本与数据都在解包目录 _MEIPASS 里，
# 目录布局与仓库一致（web/static、web/templates、scripts/、assets/）。
FROZEN = bool(getattr(sys, "frozen", False))
BUNDLE_DIR: Path | None = None
if FROZEN:
    _meipass = getattr(sys, "_MEIPASS", None)
    BUNDLE_DIR = Path(_meipass).resolve() if _meipass else BASE_DIR


def _default_repo_dir() -> Path:
    if BUNDLE_DIR is not None:
        return BUNDLE_DIR  # exe 内：按仓库布局打包在 _MEIPASS 中
    env = os.environ.get("SANMING_DIR")
    if env:
        return Path(env)
    parent = BASE_DIR.parent
    if (parent / "scripts" / "sanming.py").exists():
        return parent  # web/ 位于技能仓库内
    return parent / "repo" / "bazi-ziwei"  # web/ 与 repo/bazi-ziwei 并列


REPO_DIR = _default_repo_dir().resolve()
STATIC_DIR = ((BUNDLE_DIR / "web" / "static") if BUNDLE_DIR is not None else (BASE_DIR / "static")).resolve()
SANMING = REPO_DIR / "scripts" / "sanming.py"
CLASSICS_DIR = REPO_DIR / "assets" / "classics"

SHICHEN = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
SHICHEN_LABELS = {
    "子": "子时（23:00–01:00）",
    "丑": "丑时（01:00–03:00）",
    "寅": "寅时（03:00–05:00）",
    "卯": "卯时（05:00–07:00）",
    "辰": "辰时（07:00–09:00）",
    "巳": "巳时（09:00–11:00）",
    "午": "午时（11:00–13:00）",
    "未": "未时（13:00–15:00）",
    "申": "申时（15:00–17:00）",
    "酉": "酉时（17:00–19:00）",
    "戌": "戌时（19:00–21:00）",
    "亥": "亥时（21:00–23:00）",
}
TRIGRAMS = [
    {"name": "乾", "symbol": "☰"},
    {"name": "兑", "symbol": "☱"},
    {"name": "离", "symbol": "☲"},
    {"name": "震", "symbol": "☳"},
    {"name": "巽", "symbol": "☴"},
    {"name": "坎", "symbol": "☵"},
    {"name": "艮", "symbol": "☶"},
    {"name": "坤", "symbol": "☷"},
]
MEIHUA_CATEGORIES = [
    "天时", "人事", "家宅", "屋舍", "婚姻", "生产", "饮食", "求谋", "求名",
    "求财", "交易", "出行", "行人", "谒见", "失物", "疾病", "官讼", "坟墓",
]
LIUYAO_CATEGORIES = [
    "求财", "财运", "交易", "事业", "工作", "功名", "考试", "婚姻男", "婚姻女",
    "感情男", "感情女", "婚姻", "感情", "疾病", "出行", "行人", "失物", "官讼",
    "家宅", "子女", "宠物",
]

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
}

VERBOSE = False
CLASSICS_CACHE: dict | None = None


# ---------------------------------------------------------------------------
# 错误类型
# ---------------------------------------------------------------------------

class BadRequest(Exception):
    """请求参数不合法 → HTTP 400。"""


class UpstreamError(Exception):
    """技能脚本报错 → HTTP 422。"""


# ---------------------------------------------------------------------------
# 通用校验 / 清洗
# ---------------------------------------------------------------------------

def _clean_line(value, max_len: int, label: str) -> str:
    """单行文本：去首尾空白、折叠空白、限制长度。"""
    if value is None:
        return ""
    if not isinstance(value, (str, int, float)):
        raise BadRequest(f"{label}格式不正确")
    s = " ".join(str(value).split())
    if len(s) > max_len:
        raise BadRequest(f"{label}过长（最多 {max_len} 字）")
    return s


def _clean_multiline(value, max_len: int, label: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise BadRequest(f"{label}格式不正确")
    s = value.replace("\x00", "").strip()
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    if len(s) > max_len:
        raise BadRequest(f"{label}过长（最多 {max_len} 字）")
    return s


DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
TIME_RE = re.compile(r"^(\d{2}):(\d{2})$")
DT_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})(?::\d{2})?$")


def _check_date(s, label: str = "日期") -> date:
    m = DATE_RE.match(s or "")
    if not m:
        raise BadRequest(f"{label}格式应为 YYYY-MM-DD")
    try:
        d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        raise BadRequest(f"{label}不是有效日期：{s}") from None
    if not (1500 <= d.year <= 2500):
        raise BadRequest(f"{label}超出技能查表范围（1500–2500 年）")
    return d


def _check_time(s, label: str = "时间") -> str:
    m = TIME_RE.match(s or "")
    if not m:
        raise BadRequest(f"{label}格式应为 HH:MM")
    hh, mm = int(m.group(1)), int(m.group(2))
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        raise BadRequest(f"{label}不合法：{s}")
    return f"{hh:02d}:{mm:02d}"


def _normalize_datetime(value, label: str = "起卦时间") -> str:
    """接受 'YYYY-MM-DD HH:MM' / 'YYYY-MM-DDTHH:MM[:SS]'，返回规范串；空值返回 ''。"""
    s = _clean_line(value, 32, label)
    if not s:
        return ""
    m = DT_RE.match(s)
    if not m:
        raise BadRequest(f"{label}格式应为 'YYYY-MM-DD HH:MM'")
    _check_date(m.group(1), label)
    _check_time(m.group(2), label)
    return f"{m.group(1)} {m.group(2)}"


def _check_choice(value, choices, label: str, default: str | None = None) -> str:
    if value is None or value == "":
        if default is not None:
            return default
        raise BadRequest(f"缺少{label}")
    s = str(value).strip()
    if s not in choices:
        raise BadRequest(f"{label}只能取：{' / '.join(choices)}")
    return s


# ---------------------------------------------------------------------------
# 调用技能脚本
# ---------------------------------------------------------------------------

def _friendly_error(stderr: str, stdout: str) -> str:
    text = (stderr or "").strip() or (stdout or "").strip()
    for line in reversed(text.splitlines()):
        line = line.strip()
        if not line:
            continue
        m = re.search(r"error:\s*(.+)$", line)
        if m:
            return m.group(1).strip()
    return text[-800:] if text else "未知错误"


def run_sanming(args: list[str], timeout: int = 90) -> tuple[bool, str, str]:
    if not SANMING.exists():
        return False, "", f"找不到技能脚本：{SANMING}（请把 web/ 放在技能仓库内，或把仓库克隆到 web 的上一级 repo/bazi-ziwei，或设置环境变量 SANMING_DIR）"
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if FROZEN:
        return _run_sanming_frozen(args, timeout, env)
    cmd = [sys.executable, "-X", "utf8", str(SANMING), *args]
    kwargs: dict = dict(
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=env,
        cwd=str(BASE_DIR),
    )
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(cmd, **kwargs)
    except subprocess.TimeoutExpired:
        return False, "", "排盘脚本运行超时（超过 %d 秒）" % timeout
    except OSError as exc:
        return False, "", f"无法启动 Python 脚本：{exc}"
    return proc.returncode == 0, proc.stdout or "", proc.stderr or ""


def _kill_process_tree(proc: subprocess.Popen) -> None:
    """超时后连同子孙进程一起结束（PyInstaller onefile 的 exe 还会再派生真正的解释器子进程）。"""
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                timeout=15,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        proc.kill()
    except OSError:
        pass
    try:
        proc.wait(timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


def _run_sanming_frozen(args: list[str], timeout: int, env: dict) -> tuple[bool, str, str]:
    """exe（冻结）模式：重新拉起本 exe 的 `--sanming-child` 子进程运行 scripts/sanming.py。

    冻结后 sys.executable 是 exe 本身，不能再拼 "-X utf8 script.py" 调用 Python；
    子进程把 stdout / stderr 写到环境变量指定的文件（windowed 构建下标准流为 None，
    无法用管道回传），超时与报错语义与源码模式一致。超时用 taskkill /T 结束整棵进程树，
    避免只杀到 onefile 的引导进程而留下孤儿解释器进程与临时解包目录。
    """
    try:
        tmpdir = tempfile.mkdtemp(prefix="sanming-hecan-")
    except OSError as exc:
        return False, "", f"无法创建临时目录：{exc}"
    out_path = os.path.join(tmpdir, "stdout.txt")
    err_path = os.path.join(tmpdir, "stderr.txt")
    child_env = dict(env)
    child_env["SANMING_CHILD_OUT"] = out_path
    child_env["SANMING_CHILD_ERR"] = err_path
    cmd = [sys.executable, "--sanming-child", *args]
    popen_kwargs: dict = dict(env=child_env, cwd=str(BUNDLE_DIR or BASE_DIR))
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    ok = False
    out = ""
    err = ""
    rc: int | None = None
    try:
        proc = subprocess.Popen(cmd, **popen_kwargs)
        try:
            rc = proc.wait(timeout=timeout)
            ok = rc == 0
        except subprocess.TimeoutExpired:
            _kill_process_tree(proc)
            err = "排盘脚本运行超时（超过 %d 秒）" % timeout
    except OSError as exc:
        err = f"无法启动内置排盘进程：{exc}"
    else:
        try:
            with open(out_path, "r", encoding="utf-8", errors="replace") as f:
                out = f.read()
            with open(err_path, "r", encoding="utf-8", errors="replace") as f:
                err = f.read()
        except OSError:
            pass
        if not ok and not err and not out and rc not in (None, 0):
            err = f"内置排盘进程异常退出（返回码 {rc}）"
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return ok, out, err


def _run_json(args: list[str]) -> dict:
    ok, out, err = run_sanming(args + ["--format", "json"])
    if not ok:
        raise UpstreamError(_friendly_error(err, out))
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        raise UpstreamError("排盘脚本返回了无法解析的内容") from None


# ---------------------------------------------------------------------------
# 构建 CLI 参数
# ---------------------------------------------------------------------------

def build_chart_args(body: dict) -> list[str]:
    calendar = _check_choice(body.get("calendar"), ("solar", "lunar"), "历法", "solar")
    ds = _clean_line(body.get("date"), 10, "出生日期")
    _check_date(ds, "出生日期")
    args = ["all", "--" + calendar, ds]
    if calendar == "lunar" and bool(body.get("leap")):
        args.append("--leap")

    time_mode = _check_choice(body.get("timeMode"), ("hour", "shichen"), "时间输入方式", "hour")
    if time_mode == "hour":
        hhmm = _check_time(_clean_line(body.get("hour"), 8, "出生时间"), "出生时间")
        args += ["--hour", hhmm]
    else:
        sc = _check_choice(body.get("shichen"), SHICHEN, "时辰")
        args += ["--shichen", sc]

    sex = _check_choice(body.get("sex"), ("男", "女"), "性别")
    args += ["--sex", sex]

    place = _clean_line(body.get("place"), 40, "出生地")
    if place:
        args += ["--place", place]

    if bool(body.get("trueSolar")):
        raw_lon = body.get("longitude")
        try:
            lon = float(raw_lon)
        except (TypeError, ValueError):
            raise BadRequest("启用真太阳时需要填写出生地经度（东经为正，如北京 116.4）") from None
        if not (-180.0 <= lon <= 180.0):
            raise BadRequest("经度应在 -180 到 180 之间")
        args += ["--true-solar", "--longitude", ("%g" % lon)]

    dst = _check_choice(body.get("dstPolicy"), ("auto", "standard"), "夏令时口径", "auto")
    if dst != "auto":
        args += ["--dst-policy", dst]

    now = _clean_line(body.get("now"), 10, "分析日期")
    if now:
        _check_date(now, "分析日期")
        args += ["--now", now]

    ziwei_year = _check_choice(body.get("ziweiYear"), ("lunar", "lichun"), "紫微分年", "lunar")
    if ziwei_year != "lunar":
        args += ["--ziwei-year", ziwei_year]

    leap_rule = _check_choice(body.get("leapRule"), ("fix", "same"), "紫微闰月规则", "fix")
    if leap_rule != "fix":
        args += ["--leap-rule", leap_rule]

    sihua = _check_choice(body.get("sihuaVariant"), ("standard", "geng-tong-ke"), "庚干四化表", "standard")
    if sihua != "standard":
        args += ["--sihua-variant", sihua]

    dec = _clean_line(body.get("deceasedYear"), 6, "已故年份")
    if dec:
        if not re.fullmatch(r"\d{4}", dec):
            raise BadRequest("已故年份应为四位年份，如 2020")
        y = int(dec)
        if not (1500 <= y <= 2500):
            raise BadRequest("已故年份超出技能查表范围（1500–2500 年）")
        args += ["--deceased-year", dec]

    # 解读模式：页面「全局模式」传 developer，「询问者对话模式」传 querent；
    # 脚本仅以此设置 meta.output_mode 与提示，不改变排盘事实内容。
    mode = _clean_line(body.get("mode"), 16, "解读模式")
    if mode:
        if mode not in ("auto", "developer", "querent"):
            raise BadRequest("解读模式只能取：auto / developer / querent")
        args += ["--mode", mode]

    return args


def _hexagram_names() -> list[str]:
    data = load_classics()
    return [h["name"] for h in data.get("zhouyi", [])]


def build_meihua_args(body: dict) -> list[str]:
    method = _check_choice(
        body.get("method"), ("time", "numbers", "number", "trigram", "hexagram"), "起卦方式", "time"
    )
    args = ["meihua"]

    if method == "time":
        t = _normalize_datetime(body.get("time"), "起卦时间")
        if t:
            args += ["--time", t]
    elif method == "numbers":
        nums = body.get("numbers")
        if isinstance(nums, str):
            parts = [p.strip() for p in nums.replace("，", ",").split(",") if p.strip()]
        elif isinstance(nums, list):
            parts = [str(p).strip() for p in nums]
        else:
            parts = []
        if len(parts) != 2:
            raise BadRequest("两数起卦需要提供两个整数 A、B")
        try:
            a, b = int(parts[0]), int(parts[1])
        except ValueError:
            raise BadRequest("两数起卦的两个数必须是整数") from None
        if not (1 <= a <= 999999 and 1 <= b <= 999999):
            raise BadRequest("两数起卦的数值应在 1–999999 之间")
        args += ["--numbers", f"{a},{b}"]
        # 两数起卦本身不用时间，--time 只用于月令旺衰（不填则脚本按当前时刻）
        t = _normalize_datetime(body.get("time"), "起卦时间")
        if t:
            args += ["--time", t]
    elif method == "number":
        raw = body.get("number")
        try:
            n = int(str(raw).strip())
        except (TypeError, ValueError):
            raise BadRequest("物数占需要提供一个整数") from None
        if not (1 <= n <= 999999):
            raise BadRequest("物数占的数值应在 1–999999 之间")
        args += ["--number", str(n)]
        t = _normalize_datetime(body.get("time"), "起卦时间")
        if t:
            args += ["--time", t]
    elif method == "trigram":
        upper = _check_choice(body.get("upper"), [t["name"] for t in TRIGRAMS], "上卦")
        lower = _check_choice(body.get("lower"), [t["name"] for t in TRIGRAMS], "下卦")
        moving = _check_choice(body.get("moving"), [str(i) for i in range(1, 7)], "动爻")
        args += ["--upper", upper, "--lower", lower, "--moving", moving]
        # 指定卦象本身不用时间，--time 只用于月令旺衰（不填则脚本按当前时刻）
        t = _normalize_datetime(body.get("time"), "起卦时间")
        if t:
            args += ["--time", t]
    elif method == "hexagram":
        names = _hexagram_names()
        name = _clean_line(body.get("hexagram"), 8, "卦名")
        if name not in names:
            raise BadRequest("卦名不在六十四卦表内（填卦名全称中的短名，如「蛊」「革」）")
        moving = _check_choice(body.get("moving"), [str(i) for i in range(1, 7)], "动爻")
        args += ["--hexagram", name, "--moving", moving]
        t = _normalize_datetime(body.get("time"), "起卦时间")
        if t:
            args += ["--time", t]

    if body.get("category"):
        cat = _check_choice(body.get("category"), MEIHUA_CATEGORIES, "问事类别")
        args += ["--category", cat]

    q = _clean_multiline(body.get("question"), 500, "所问事项")
    if q:
        args += ["--question", q]

    waiying = _clean_line(body.get("waiying"), 200, "外应")
    if waiying:
        args += ["--waiying", waiying]

    self_state = _clean_line(body.get("selfState"), 40, "己身动静")
    if self_state:
        args += ["--self-state", self_state]

    return args


def build_liuyao_args(body: dict) -> list[str]:
    lines = body.get("lines")
    if isinstance(lines, str):
        parts = [p.strip() for p in lines.replace("，", ",").split(",") if p.strip()]
    elif isinstance(lines, list):
        parts = [str(p).strip() for p in lines]
    else:
        parts = []
    if len(parts) != 6 or any(p not in ("6", "7", "8", "9") for p in parts):
        raise BadRequest("六爻需自初爻至上爻给出 6 个数字（6 老阴 / 7 少阳 / 8 少阴 / 9 老阳）")
    args = ["liuyao", "--lines", ",".join(parts)]

    t = _normalize_datetime(body.get("time"), "起卦时间")
    if t:
        args += ["--time", t]

    if body.get("category"):
        cat = _check_choice(body.get("category"), LIUYAO_CATEGORIES, "问事类别")
        args += ["--category", cat]

    q = _clean_multiline(body.get("question"), 500, "所问事项")
    if q:
        args += ["--question", q]

    g = body.get("genderForMarriage")
    if g:
        g = _check_choice(g, ("男", "女"), "性别（婚姻/感情占）")
        args += ["--gender-for-marriage", g]

    return args


# ---------------------------------------------------------------------------
# API 实现
# ---------------------------------------------------------------------------

def api_chart(body: dict) -> dict:
    chart = _run_json(build_chart_args(body))
    # 七项页面补算（星座/命卦/星宿/胎元/身宫/命宫/胎息）：
    # 脚本不输出，由 supplement.py 按通行口径独立补算，仅随图表返回，不写入事实单。
    try:
        chart["supplement"] = compute_supplement(chart)
    except Exception as exc:  # noqa: BLE001
        if VERBOSE:
            traceback.print_exc()
        chart["supplement"] = {
            "source": "page-supplement",
            "available": False,
            "label": "辅助信息（本页补算）",
            "disclaimer": "本页补算失败，请刷新重试；其余盘面仍以脚本输出为准。",
            "order": [],
            "items": {},
            "error": str(exc),
        }
    return chart


def api_factsheet(body: dict) -> dict:
    args = build_chart_args(body) + ["--format", "markdown"]
    ok, out, err = run_sanming(args)
    if not ok:
        raise UpstreamError(_friendly_error(err, out))
    return {"markdown": out}


# ---------------------------------------------------------------------------
# AI 解读（提示词拼装 / 可选直连接口）
# ---------------------------------------------------------------------------

def _check_kind(value) -> str:
    if value is None or value == "":
        return "global"
    s = str(value).strip()
    if s not in ai_mod.KINDS:
        raise BadRequest("AI 解读类型只能取：" + " / ".join(ai_mod.KINDS))
    return s


def _clean_reports(value) -> dict | None:
    """独立解读报告（八字 / 紫微），用于综合印证与印证海报；只接受字符串并限长。"""
    if not isinstance(value, dict):
        return None
    out: dict[str, str] = {}
    for key in ("bazi", "ziwei"):
        v = value.get(key)
        if isinstance(v, str) and v.strip():
            out[key] = v.strip()[:24000]
    return out or None


def _interpret_context(body: dict) -> dict:
    """重建事实单与页面补算。事实单一律使用开发者完整模式（与页面解读模式无关）。"""
    ctx = dict(body)
    ctx["mode"] = "developer"
    chart = api_chart(ctx)
    factsheet = api_factsheet(ctx)["markdown"]
    return {"chart": chart, "factsheet": factsheet, "supplement": chart.get("supplement") or {}}


def api_ai_status() -> dict:
    return ai_mod.env_status()


def api_ai_prompt(body: dict) -> dict:
    kind = _check_kind(body.get("kind"))
    ctx = _interpret_context(body)
    groups = load_classics().get("quoteGroups", {}) if kind in ai_mod.QUOTE_KINDS else None
    reports = _clean_reports(body.get("reports"))
    bundle = ai_mod.build_prompt_bundle(kind, ctx["factsheet"], ctx["supplement"], groups, reports)
    bundle["factsheet"] = ctx["factsheet"]
    return bundle


def api_interpret(body: dict) -> dict:
    kind = _check_kind(body.get("kind"))
    cfg = ai_mod.normalize_ai_config(body.get("ai"))
    ctx = _interpret_context(body)
    groups = load_classics().get("quoteGroups", {}) if kind in ai_mod.QUOTE_KINDS else None
    reports = _clean_reports(body.get("reports"))
    system, user = ai_mod.build_messages(kind, ctx["factsheet"], ctx["supplement"], groups, reports)
    result = ai_mod.call_llm(system, user, cfg)
    payload = {
        "ok": True,
        "kind": kind,
        "title": ai_mod.KIND_TITLES[kind],
        "text": result["text"],
        "provider": cfg["provider"],
        "model": result.get("model") or cfg["model"],
        "requestedModel": cfg["model"],
        "finishReason": result.get("finish_reason", ""),
        "truncated": bool(result.get("truncated")),
        "usage": result.get("usage") or {},
        "disclaimer": ai_mod.DISCLAIMERS[kind],
        "characterNote": ai_mod.daming1566.CHARACTER_NOTE if kind == "character" else "",
    }
    if kind == "poster":
        # 印证海报：解析模型返回的 JSON 并直接渲染单文件海报；解析失败时保留原文与错误说明
        parsed, err = posters.parse_ai_json(result["text"])
        poster = {"json": parsed, "html": None, "filename": "", "parseError": err}
        if parsed is not None:
            rendered = posters.render_poster(ctx["chart"], "zonghe", parsed)
            poster["html"] = rendered["html"]
            poster["filename"] = rendered["filename"]
        payload["poster"] = poster
    return payload


def api_poster(body: dict) -> dict:
    """本地海报：bazi（八字四柱盘）/ ziwei（紫微十二宫盘）/ zonghe（综合印证 · 本地事实版或传入 AI JSON）。"""
    raw_type = body.get("type") if body.get("type") not in (None, "") else body.get("posterType")
    ptype = _check_choice(raw_type, posters.POSTER_TYPES, "海报类型", "zonghe")
    poster_json = body.get("poster")
    if poster_json is not None and not isinstance(poster_json, dict):
        raise BadRequest("poster 应为 JSON 对象（AI 输出的印证海报 JSON）")
    ctx = _interpret_context(body)
    return posters.render_poster(ctx["chart"], ptype, poster_json if ptype == "zonghe" else None)


def api_tree(body: dict) -> dict:
    """文墨天机风格树状文本（融合 bazi-ziwei-skills dump-text）。"""
    ok, out, err = run_sanming(build_chart_args(body) + ["--format", "text"])
    if not ok:
        raise UpstreamError(_friendly_error(err, out))
    return {"ok": True, "text": out}


def api_ai_test(body: dict) -> dict:
    """连通性测试：只发一句最小请求，不带任何出生信息。"""
    cfg = ai_mod.normalize_ai_config(body.get("ai"))
    if cfg["provider"] == "anthropic":
        # claude-opus-5-5 默认启用自适应思考，思考 token 也计入 max_tokens，测试时留足空间
        mt = max(cfg["max_tokens"], 2048)
    else:
        mt = min(cfg["max_tokens"], 64)
    result = ai_mod.call_llm("你是一个连通性测试助手。", "请只回复：OK", cfg, max_tokens=mt)
    reply = " ".join((result.get("text") or "").split())[:80]
    return {
        "ok": True,
        "provider": cfg["provider"],
        "model": result.get("model") or cfg["model"],
        "reply": reply,
        "usage": result.get("usage") or {},
    }


def api_meihua(body: dict) -> dict:
    return _run_json(build_meihua_args(body))


def api_liuyao(body: dict) -> dict:
    return _run_json(build_liuyao_args(body))


def skill_version() -> str:
    try:
        text = SANMING.read_text(encoding="utf-8")
        m = re.search(r'^VERSION\s*=\s*["\']([^"\']+)', text, re.M)
        return m.group(1) if m else "unknown"
    except OSError:
        return "unknown"


def api_meta() -> dict:
    return {
        "name": "sanming-hecan",
        "version": skill_version(),
        "repo": str(REPO_DIR),
        "shichen": [{"value": s, "label": SHICHEN_LABELS[s]} for s in SHICHEN],
        "trigrams": TRIGRAMS,
        "meihuaCategories": MEIHUA_CATEGORIES,
        "liuyaoCategories": LIUYAO_CATEGORIES,
    }


def load_classics() -> dict:
    global CLASSICS_CACHE
    if CLASSICS_CACHE is not None:
        return CLASSICS_CACHE
    try:
        quotes = json.loads((CLASSICS_DIR / "quotes.json").read_text(encoding="utf-8"))
        meihua = json.loads((CLASSICS_DIR / "meihua_classic.json").read_text(encoding="utf-8"))
        zhouyi = json.loads((CLASSICS_DIR / "zhouyi.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UpstreamError(f"读取古籍资料失败：{exc}") from None
    CLASSICS_CACHE = {
        "quoteGroups": quotes.get("quotes", {}),
        "quoteSources": quotes.get("sources", []),
        "quoteNote": quotes.get("note", ""),
        "categoryExcerpts": meihua.get("category_excerpts", {}),
        "keyExcerpts": meihua.get("key_excerpts", {}),
        "zhouyi": zhouyi,
    }
    return CLASSICS_CACHE


def api_classics() -> dict:
    return load_classics()


# ---------------------------------------------------------------------------
# HTTP Handler
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = "SanmingWeb/1.0"

    # ---- 基础输出 ----
    def _send(self, status: int, data: bytes, content_type: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        if data and self.command != "HEAD":
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _send_json(self, obj, status: int = 200) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(status, data, "application/json; charset=utf-8", {"Cache-Control": "no-store"})

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json({"error": message}, status)

    def log_message(self, fmt, *args):  # noqa: A003
        if VERBOSE and sys.stderr is not None:
            sys.stderr.write("[web] %s - %s\n" % (self.address_string(), fmt % args))

    # ---- 静态文件 ----
    def _serve_static(self, rel: str) -> None:
        rel = rel.lstrip("/")
        target = (STATIC_DIR / rel).resolve()
        try:
            target.relative_to(STATIC_DIR)
        except ValueError:
            self._send_json({"error": "非法路径"}, 400)
            return
        if not target.is_file():
            self._send_json({"error": "未找到该资源"}, 404)
            return
        ctype = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
        try:
            data = target.read_bytes()
        except OSError:
            self._send_json({"error": "读取资源失败"}, 500)
            return
        self._send(200, data, ctype, {"Cache-Control": "no-cache"})

    # ---- GET ----
    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        try:
            if path in ("/", "/index.html"):
                return self._serve_static("index.html")
            if path == "/favicon.ico":
                return self._serve_static("favicon.svg")
            if path.startswith("/static/"):
                return self._serve_static(path[len("/static/"):])
            if path == "/api/health":
                return self._send_json({"ok": True, "skill": "sanming-hecan", "version": skill_version()})
            if path == "/api/meta":
                return self._send_json(api_meta())
            if path == "/api/classics":
                return self._send_json(api_classics())
            if path == "/api/ai/status":
                return self._send_json(api_ai_status())
            return self._send_error_json(404, "未找到该资源")
        except UpstreamError as exc:
            return self._send_error_json(422, str(exc))
        except Exception as exc:  # noqa: BLE001
            if VERBOSE:
                traceback.print_exc()
            return self._send_error_json(500, f"服务器内部错误：{exc}")

    # ---- POST ----
    def do_POST(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        routes = {
            "/api/chart": api_chart,
            "/api/meihua": api_meihua,
            "/api/liuyao": api_liuyao,
            "/api/factsheet": api_factsheet,
            "/api/interpret": api_interpret,
            "/api/ai/prompt": api_ai_prompt,
            "/api/ai/test": api_ai_test,
            "/api/poster": api_poster,
            "/api/tree": api_tree,
        }
        handler = routes.get(path)
        if handler is None:
            return self._send_error_json(404, "未找到该接口")

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length > 2 * 1024 * 1024:
            return self._send_error_json(413, "请求体过大")
        raw = self.rfile.read(length) if length > 0 else b""
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._send_error_json(400, "请求体不是合法的 UTF-8 JSON")
        if not isinstance(body, dict):
            return self._send_error_json(400, "请求体应为 JSON 对象")

        try:
            result = handler(body)
            self._send_json(result)
        except BadRequest as exc:
            self._send_error_json(400, str(exc))
        except ai_mod.AiConfigError as exc:
            self._send_error_json(400, str(exc))
        except UpstreamError as exc:
            self._send_error_json(422, str(exc))
        except ai_mod.AiProviderError as exc:
            self._send_error_json(502, str(exc))
        except Exception as exc:  # noqa: BLE001
            if VERBOSE:
                traceback.print_exc()
            self._send_error_json(500, f"服务器内部错误：{exc}")


# ---------------------------------------------------------------------------
# 启动
# ---------------------------------------------------------------------------

class _HTTPServer(ThreadingHTTPServer):
    """本机服务实例。

    Windows 下不用 SO_REUSEADDR：默认值（1）会让两个进程同时绑同一端口，
    桌面窗口模式的端口顺延探测就会失效。请求线程沿用 ThreadingHTTPServer
    默认的守护线程（daemon_threads=True），关窗退出不等待在途请求。
    """

    allow_reuse_address = os.name != "nt"


def main(argv: list[str] | None = None) -> int:
    global VERBOSE
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(description="三命合参 · 可交互排盘台 本地 Web 服务")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认仅本机 127.0.0.1）")
    parser.add_argument("--port", type=int, default=8765, help="端口（默认 8765）")
    parser.add_argument("--open", action="store_true", help="启动后自动打开浏览器")
    parser.add_argument("--no-open", action="store_true", help="不自动打开浏览器（exe 桌面窗口模式默认会自动打开一次）")
    gui_group = parser.add_mutually_exclusive_group()
    gui_group.add_argument("--gui", action="store_true", help="用桌面小窗口托管服务（exe 双击默认启用）")
    gui_group.add_argument("--no-gui", action="store_true", help="强制命令行模式（exe 内不弹桌面窗口，适合脚本调用）")
    parser.add_argument("--verbose", action="store_true", help="输出请求日志与错误堆栈")
    args = parser.parse_args(argv)
    VERBOSE = args.verbose
    use_gui = args.gui or (FROZEN and not args.no_gui)

    def _fatal(message: str) -> int:
        if use_gui or (FROZEN and sys.stdout is None):
            try:
                import desktop
                desktop.show_error("三命合参", message)
                return 1
            except Exception:
                pass
        print(message)
        return 1

    if not (1 <= args.port <= 65535):
        return _fatal(f"端口超出范围：{args.port}（应为 1–65535）")

    if not SANMING.exists():
        return _fatal(
            f"找不到技能脚本：{SANMING}\n"
            "请把 web/ 放在技能仓库内（仓库根目录应有 scripts/sanming.py），\n"
            "或把 https://github.com/Kennyshhy/bazi-ziwei 克隆到 web 的上一级 repo/bazi-ziwei，\n"
            "或设置环境变量 SANMING_DIR 指向技能仓库根目录。"
        )
    if not (STATIC_DIR / "index.html").exists():
        return _fatal(f"找不到前端文件：{STATIC_DIR / 'index.html'}")

    port = args.port
    httpd: _HTTPServer | None = None
    if use_gui:
        # 桌面窗口模式：默认端口被占时自动往后试几个端口
        last_exc: Exception | None = None
        for candidate in range(args.port, min(args.port + 10, 65536)):
            try:
                httpd = _HTTPServer((args.host, candidate), Handler)
                break
            except (OSError, OverflowError) as exc:
                last_exc = exc
        if httpd is None:
            return _fatal(f"无法监听 {args.host}:{args.port} —— {last_exc}\n端口可能已被占用，请换一个端口：--port 8766")
    else:
        try:
            httpd = _HTTPServer((args.host, args.port), Handler)
        except (OSError, OverflowError) as exc:
            print(f"无法监听 {args.host}:{args.port} —— {exc}")
            print("端口可能已被占用，请换一个端口：python server.py --port 8766")
            return 1
    port = httpd.server_address[1]

    shown_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    url = f"http://{shown_host}:{port}/"

    if use_gui:
        gui_err: Exception | None = None
        try:
            import desktop
            return desktop.run_gui(httpd, url, version=skill_version(), open_browser=not args.no_open)
        except Exception as exc:  # tkinter 不可用 / 窗口初始化失败等
            gui_err = exc
        if FROZEN and (sys.stdout is None or sys.stderr is None):
            # windowed 构建没有控制台：弹原生消息框后退出，避免留下一个看不见的服务进程
            try:
                import desktop
                desktop.show_error(
                    "三命合参",
                    f"桌面窗口不可用：{gui_err}\n\n可用命令行方式运行：sanming-hecan.exe --no-gui --port 8766",
                )
            except Exception:
                pass
            try:
                httpd.server_close()
            except Exception:
                pass
            return 1
        print(f"桌面窗口不可用（{gui_err}），改用命令行模式。")

    print("=" * 56)
    print("  三命合参 · 可交互排盘台")
    print(f"  技能版本：sanming-hecan {skill_version()}")
    print(f"  技能路径：{REPO_DIR}")
    print(f"  访问地址：{url}")
    print("  按 Ctrl+C 停止服务")
    print("=" * 56)
    if args.open and not args.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        httpd.server_close()
    return 0


def _sanming_child(argv: list[str]) -> int:
    """冻结 exe 的内部子进程入口：以子进程方式运行 scripts/sanming.py。

    由 _run_sanming_frozen() 以 `exe --sanming-child <sanming 参数...>` 调用；
    stdout / stderr 写入环境变量 SANMING_CHILD_OUT / SANMING_CHILD_ERR 指定的文件
    （windowed 构建下标准流为 None，无法用管道回传）。
    """
    out_path = os.environ.pop("SANMING_CHILD_OUT", "")
    err_path = os.environ.pop("SANMING_CHILD_ERR", "")
    out_fh = err_fh = None
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    try:
        if out_path:
            out_fh = open(out_path, "w", encoding="utf-8", errors="replace")
            sys.stdout = out_fh
        if err_path:
            err_fh = open(err_path, "w", encoding="utf-8", errors="replace")
            sys.stderr = err_fh
        import runpy
        sys.argv = [str(SANMING), *argv]
        runpy.run_path(str(SANMING), run_name="__main__")
        return 0
    except SystemExit as exc:
        code = exc.code
        if isinstance(code, int):
            return code
        if code is None:
            return 0
        print(str(code), file=sys.stderr)
        return 1
    except BaseException:  # noqa: BLE001
        traceback.print_exc()
        return 1
    finally:
        for fh in (out_fh, err_fh):
            if fh is not None:
                try:
                    fh.flush()
                    fh.close()
                except OSError:
                    pass


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--sanming-child":
        raise SystemExit(_sanming_child(sys.argv[2:]))
    raise SystemExit(main())
