// 三命合参 · 命盘（四柱八字 + 紫微斗数）
// 页面只负责把脚本输出整理成可读的盘面；所有排盘数据均来自 /api/chart（sanming.py all）。

import {
  $, $$, esc, postJSON, copyText, downloadText, toast, openModal,
  initSeg, todayStr, EL_CLASS, GAN_ELEMENT, ZHI_ELEMENT, elClassOf,
} from "./util.js";
import { getMode, onModeChange, openModeGate } from "./mode.js";
import { renderAiCard } from "./ai.js";

const PILLAR_DEFS = [
  ["year", "年柱"],
  ["month", "月柱"],
  ["day", "日柱"],
  ["hour", "时柱"],
];

// 紫微十二宫在 4×4 盘面上的位置：pos 0..11 自寅宫起顺时针
const GRID_POS = {
  0: [4, 1], 1: [3, 1], 2: [2, 1], 3: [1, 1],
  4: [1, 2], 5: [1, 3], 6: [1, 4], 7: [2, 4],
  8: [3, 4], 9: [4, 4], 10: [4, 3], 11: [4, 2],
};
const WX_ORDER = ["木", "火", "土", "金", "水"];
const SIHUA_ORDER = ["禄", "权", "科", "忌"];
const ZW_LAYERS = ["birth", "daxian", "liunian"];

const EXAMPLES = {
  sample1: {
    calendar: "solar", date: "1990-05-15", leap: false, timeMode: "hour", hour: "12:00",
    shichen: "午", sex: "男", place: "北京", trueSolar: false, longitude: "",
    dstPolicy: "auto", ziweiYear: "lunar", leapRule: "fix", sihuaVariant: "standard", deceasedYear: "",
  },
  sample2: {
    calendar: "solar", date: "1995-08-20", leap: false, timeMode: "hour", hour: "08:30",
    shichen: "辰", sex: "女", place: "", trueSolar: false, longitude: "",
    dstPolicy: "auto", ziweiYear: "lunar", leapRule: "fix", sihuaVariant: "standard", deceasedYear: "",
  },
};

const state = {
  payload: null,     // 最近一次成功提交的请求体（事实单沿用同一口径）
  data: null,        // { meta, bazi, ziwei, supplement }
  zwLayer: "birth",
  zwSelectedPos: null,
  showMinor: false,
  selectedDayun: 0,
  busy: false,
  chartSource: null, // 当前 state.data 由哪边排出："global"（表单）| "querent"（问答）
  querent: null,     // 询问者对话：{ step, answers, log, error, completed }
  resultTab: "bazi", // 全局模式结果页签："bazi" | "ziwei" | "zonghe"
};

const RESULT_TABS = [
  { id: "bazi", seal: "八", title: "八字命盘", desc: "四柱 · 格局 · 大运", tip: "四柱八字：四柱十神、藏干、格局旺衰、五行统计、大运流年与独立 AI 解读" },
  { id: "ziwei", seal: "紫", title: "紫微斗数", desc: "十二宫 · 四化 · 大限", tip: "紫微斗数：十二宫星曜、生年／大限／流年四化、大限与流年命宫、独立 AI 解读" },
  { id: "zonghe", seal: "合", title: "综合印证", desc: "双盘交叉印证", tip: "综合印证：八字与紫微盘面速览、双盘对照、综合印证海报与 AI 综合解读" },
];

// 海报弹窗预览内容暂存（iframe 预览 + 下载按钮共用同一份 HTML）
const posterStore = new Map();
let posterSeq = 0;

function showPosterModal({ title, html, filename }) {
  const key = "p" + (++posterSeq);
  posterStore.set(key, { html, filename });
  openModal({
    title,
    wide: true,
    html: `<div class="poster-actions"><button type="button" class="btn btn-primary btn-sm" data-poster-download="${key}">下载 HTML 海报</button><span class="mini-hint">单文件 HTML，可直接用浏览器打开或截图分享；不依赖任何外部资源。</span></div>
      <iframe class="poster-frame" title="${esc(title)}" sandbox="allow-same-origin" srcdoc="${esc(html)}"></iframe>`,
  });
}

const SHICHEN = [
  ["子", "子时（23:00–01:00）"],
  ["丑", "丑时（01:00–03:00）"],
  ["寅", "寅时（03:00–05:00）"],
  ["卯", "卯时（05:00–07:00）"],
  ["辰", "辰时（07:00–09:00）"],
  ["巳", "巳时（09:00–11:00）"],
  ["午", "午时（11:00–13:00）"],
  ["未", "未时（13:00–15:00）"],
  ["申", "申时（15:00–17:00）"],
  ["酉", "酉时（17:00–19:00）"],
  ["戌", "戌时（19:00–21:00）"],
  ["亥", "亥时（21:00–23:00）"],
];

let segCal = null;
let segTime = null;
let segSex = null;
const emptyHtml = { global: "", querent: "" };

function makeQuerentState() {
  return {
    step: 0,
    answers: {
      question: "",
      calendar: "solar",
      date: "",
      leap: false,
      timeMode: "hour",
      hour: "12:00",
      shichen: "午",
      sex: "",
      place: "",
    },
    log: [],       // [{ step, q, a }]
    error: "",
    completed: false,
  };
}

// ---------------------------------------------------------------------------
// 初始化
// ---------------------------------------------------------------------------

export function initChartView() {
  const form = $("#chartForm");
  if (!form) return;

  const nowInput = $("#chartNow");
  if (nowInput && !nowInput.value) nowInput.value = todayStr();

  segCal = initSeg(form, "calendar", syncChartForm);
  segTime = initSeg(form, "timeMode", syncChartForm);
  segSex = initSeg(form, "sex");

  const ts = $("#chartTrueSolar");
  if (ts) ts.addEventListener("change", syncChartForm);

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    runChart();
  });

  const result = $("#chartResult");
  if (result) {
    result.addEventListener("click", onResultClick);
    result.addEventListener("change", onResultChange);
  }

  // 海报弹窗里的「下载 HTML 海报」按钮（弹窗在 #chartResult 之外，挂在 document 上）
  document.addEventListener("click", (e) => {
    const t = e.target instanceof Element ? e.target : null;
    if (!t) return;
    const dl = t.closest("[data-poster-download]");
    if (!dl) return;
    const item = posterStore.get(dl.dataset.posterDownload);
    if (!item) {
      toast("海报预览已失效，请重新生成", { error: true });
      return;
    }
    downloadText(item.filename, item.html, "text/html;charset=utf-8");
    toast(`已开始下载 ${item.filename}`);
  });

  // 保存两个空状态模板，之后重绘（切换模式 / 重新开始）可以复用
  const ge = $("#chartEmpty");
  const qe = $("#querentEmpty");
  if (ge) {
    emptyHtml.global = emptyMarkupOf(ge);
    ge.hidden = true;
  }
  if (qe) {
    emptyHtml.querent = emptyMarkupOf(qe);
    qe.hidden = true;
  }

  if (!state.querent) state.querent = makeQuerentState();
  initQuerentPanel();
  onModeChange((mode) => {
    syncChartModeUI(mode);
    // 从询问者流程切到全局：让表单同步为当前这张盘，避免表单还停在之前手填的旧日期
    if (mode === "global" && state.chartSource === "querent" && state.payload) fillChartForm(state.payload);
    if (state.data) renderChart();
    else if (mode === "global" || mode === "querent") renderEmptyState(mode === "global");
  });

  syncChartForm();
  syncChartModeUI(getMode());
}

function emptyMarkupOf(el) {
  const clone = el.cloneNode(true);
  clone.hidden = false;
  clone.removeAttribute("hidden");
  return clone.outerHTML;
}

function syncChartModeUI(mode) {
  const global = mode === "global";
  const querent = mode === "querent";
  const form = $("#chartForm");
  if (form) form.hidden = !global;
  const panel = $("#querentPanel");
  if (panel) panel.hidden = !querent;
  if (querent) renderQuerentPanel();
}

function renderEmptyState(global) {
  const root = $("#chartResult");
  if (!root) return;
  const html = global ? emptyHtml.global : emptyHtml.querent;
  root.innerHTML = html || `<div class="card empty-state"><h2>${global ? "输入出生信息开始排盘" : "在左侧回答问题开始排盘"}</h2></div>`;
}

function syncChartForm() {
  const calendar = segCal ? segCal.get() : "solar";
  const timeMode = segTime ? segTime.get() : "hour";

  const leapWrap = $("#leapWrap");
  if (leapWrap) leapWrap.hidden = calendar !== "lunar";

  const hourWrap = $("#hourWrap");
  if (hourWrap) hourWrap.hidden = timeMode !== "hour";

  const shichenWrap = $("#shichenWrap");
  if (shichenWrap) shichenWrap.hidden = timeMode !== "shichen";

  const lonWrap = $("#lonWrap");
  const ts = $("#chartTrueSolar");
  if (lonWrap) lonWrap.hidden = !(ts && ts.checked);

  // 阳历用原生日期控件；农历日期无法用公历日历选择，改为文本框输入 YYYY-MM-DD
  const dateInput = $("#chartDate");
  if (dateInput) {
    if (calendar === "lunar") {
      if (dateInput.type !== "text") dateInput.type = "text";
      dateInput.placeholder = "农历日期 YYYY-MM-DD，如 1990-04-21";
      dateInput.maxLength = 10;
      dateInput.setAttribute("inputmode", "numeric");
    } else {
      if (dateInput.type !== "date") dateInput.type = "date";
      dateInput.placeholder = "";
      dateInput.removeAttribute("maxlength");
      dateInput.removeAttribute("inputmode");
    }
  }
}

function readPayload() {
  const calendar = segCal ? segCal.get() || "solar" : "solar";
  const timeMode = segTime ? segTime.get() || "hour" : "hour";
  const hourRaw = (($("#chartHour") || {}).value || "").trim();
  return {
    calendar,
    date: (($("#chartDate") || {}).value || "").trim(),
    leap: calendar === "lunar" ? !!($("#chartLeap") || {}).checked : false,
    timeMode,
    hour: hourRaw.slice(0, 5),
    shichen: ($("#chartShichen") || {}).value || "午",
    sex: (segSex && segSex.get()) || "男",
    now: (($("#chartNow") || {}).value || "").trim(),
    place: (($("#chartPlace") || {}).value || "").trim(),
    trueSolar: !!($("#chartTrueSolar") || {}).checked,
    longitude: (($("#chartLongitude") || {}).value || "").trim(),
    dstPolicy: ($("#chartDst") || {}).value || "auto",
    ziweiYear: ($("#chartZiweiYear") || {}).value || "lunar",
    leapRule: ($("#chartLeapRule") || {}).value || "fix",
    sihuaVariant: ($("#chartSihua") || {}).value || "standard",
    deceasedYear: (($("#chartDeceased") || {}).value || "").trim(),
  };
}

function validateChartPayload(p) {
  const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
  if (!DATE_RE.test(p.date)) return "请填写出生日期（YYYY-MM-DD）";
  const parts = p.date.split("-").map(Number);
  const y = parts[0], m = parts[1], d = parts[2];
  if (y < 1500 || y > 2500) return "出生年份需在 1500–2500 之间（技能查表范围）";
  if (p.calendar === "solar") {
    const dt = new Date(y, m - 1, d);
    if (dt.getFullYear() !== y || dt.getMonth() !== m - 1 || dt.getDate() !== d) return "出生日期不是有效的阳历日期";
  } else if (m < 1 || m > 12 || d < 1 || d > 30) {
    return "农历日期格式应为 YYYY-MM-DD，月 1–12、日 1–30";
  }
  if (p.timeMode === "hour" && !/^\d{2}:\d{2}$/.test(p.hour)) return "请填写出生钟点（HH:MM）";
  if (p.now) {
    if (!DATE_RE.test(p.now)) return "分析日期格式应为 YYYY-MM-DD";
    const ny = Number(p.now.slice(0, 4));
    if (ny < 1500 || ny > 2500) return "分析日期年份需在 1500–2500 之间";
  }
  if (p.trueSolar) {
    const lon = parseFloat(p.longitude);
    if (p.longitude === "" || Number.isNaN(lon)) return "启用真太阳时校正时请填写出生地经度（东经为正，如 116.4）";
    if (lon < -180 || lon > 180) return "经度应在 -180 到 180 之间";
  }
  return "";
}

async function runChart(overrides) {
  if (state.busy) return;
  const mode = getMode();
  if (mode !== "global" && mode !== "querent") return;
  const errEl = $("#chartErr");
  hideError(errEl);

  const base = readPayload();
  const payload = overrides ? { ...base, ...overrides } : base;
  const msg = validateChartPayload(payload);
  if (msg) {
    showError(errEl, msg);
    return;
  }

  setChartBusy(true);
  try {
    // 全局模式传 developer、询问者模式传 querent；脚本仅记录 output_mode，不改变盘面事实
    const data = await postJSON("/api/chart", { ...payload, mode: mode === "global" ? "developer" : "querent" });
    state.payload = payload; // 不保存 mode，切换模式后事实单仍按同一盘重出
    state.data = data;
    state.chartSource = "global";
    // 全局表单排出的新盘会替换当前结果：旧的一轮询问者问答不再对应当前盘，重置成新一轮
    state.querent = makeQuerentState();
    state.zwLayer = "birth";
    state.zwSelectedPos = null;
    state.showMinor = false;
    const timeline = (data && data.bazi && data.bazi.dayun && data.bazi.dayun.timeline) || [];
    let idx = timeline.findIndex((t) => t.is_current);
    state.selectedDayun = idx >= 0 ? idx : 0;

    // 切换流年时，成功后才把「分析日期」写回表单，保持表单与结果口径一致
    if (overrides && overrides.now) {
      const nowInput = $("#chartNow");
      if (nowInput) nowInput.value = overrides.now;
    }

    renderChart();

    const res = $("#chartResult");
    if (res && window.matchMedia && window.matchMedia("(max-width: 1080px)").matches) {
      res.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  } catch (err) {
    const text = (err && err.message) || "排盘失败";
    showError(errEl, text);
    toast(text, { error: true });
  } finally {
    setChartBusy(false);
  }
}

function setChartBusy(busy) {
  state.busy = busy;
  const btn = $("#chartSubmit");
  if (btn) {
    btn.disabled = busy;
    btn.innerHTML = busy ? '<span class="spinner"></span> 排盘中…' : "开始排盘";
  }
  const qbtn = $("#querentSubmit");
  if (qbtn) {
    qbtn.disabled = busy;
    qbtn.innerHTML = busy ? '<span class="spinner"></span> 排盘中…' : "开始排盘";
  }
}

function showError(el, message) {
  if (!el) return;
  el.textContent = message;
  el.hidden = false;
}

function hideError(el) {
  if (!el) return;
  el.hidden = true;
  el.textContent = "";
}

// ---------------------------------------------------------------------------
// 示例 / 表单回填
// ---------------------------------------------------------------------------

function setValue(sel, v) {
  const el = $(sel);
  if (el) el.value = v;
}

function setChecked(sel, v) {
  const el = $(sel);
  if (el) el.checked = !!v;
}

function fillChartForm(p) {
  if (segCal) segCal.set(p.calendar || "solar");
  if (segTime) segTime.set(p.timeMode || "hour");
  if (segSex) segSex.set(p.sex || "男");
  setValue("#chartDate", p.date || "");
  setChecked("#chartLeap", p.leap);
  setValue("#chartHour", p.hour || "");
  setValue("#chartShichen", p.shichen || "午");
  setValue("#chartNow", p.now || todayStr());
  setValue("#chartPlace", p.place || "");
  setChecked("#chartTrueSolar", p.trueSolar);
  setValue("#chartLongitude", p.longitude === undefined || p.longitude === null ? "" : p.longitude);
  setValue("#chartDst", p.dstPolicy || "auto");
  setValue("#chartZiweiYear", p.ziweiYear || "lunar");
  setValue("#chartLeapRule", p.leapRule || "fix");
  setValue("#chartSihua", p.sihuaVariant || "standard");
  setValue("#chartDeceased", p.deceasedYear === undefined || p.deceasedYear === null ? "" : p.deceasedYear);
  syncChartForm();
}

function applyExample(name) {
  const ex = EXAMPLES[name];
  if (!ex) return;
  fillChartForm({ ...ex, now: todayStr() });
  runChart();
}

// ---------------------------------------------------------------------------
// 渲染：总入口
// ---------------------------------------------------------------------------

function renderChart() {
  const root = $("#chartResult");
  if (!root) return;
  const mode = getMode();
  const data = state.data;
  if (!data) {
    renderEmptyState(mode === "global");
    return;
  }
  if (mode === "global") {
    const tabs = RESULT_TABS.map((t) => t.id);
    if (!tabs.includes(state.resultTab)) state.resultTab = "bazi";
    const tab = state.resultTab;
    root.innerHTML = `<div class="result-stack">
      ${renderHead(data, { globalMode: true })}
      ${renderResultTabs(tab)}
      <div class="result-panel" role="tabpanel" data-panel="${tab}">
        ${tab === "bazi" ? renderBaziCard(data) + renderAiCard(data, state.payload, { scope: "bazi" }) : ""}
        ${tab === "ziwei" ? renderZiweiCard(data) + renderAiCard(data, state.payload, { scope: "ziwei" }) : ""}
        ${tab === "zonghe" ? renderZongheCard(data) + renderAiCard(data, state.payload, { scope: "zonghe" }) : ""}
      </div>
    </div>`;
    updateDayunDetail();
    updateZiweiBody();
    return;
  }
  if (mode === "querent") {
    // 询问者模式：只给简化事实头 + 纯文字摘要，不渲染技术盘面与全局工具
    root.innerHTML = `<div class="result-stack">${renderHead(data, { globalMode: false })}${renderQuerentSummary(data)}</div>`;
  }
}

function renderResultTabs(tab) {
  const buttons = RESULT_TABS.map((t) => {
    const on = t.id === tab;
    return `<button type="button" class="rt-btn${on ? " is-active" : ""}" role="tab" aria-selected="${on ? "true" : "false"}" data-action="result-tab" data-value="${t.id}" data-tip="${esc(t.tip)}">
      <span class="rt-seal" aria-hidden="true">${esc(t.seal)}</span>
      <span class="rt-text">
        <span class="rt-title">${esc(t.title)}</span>
        <span class="rt-desc">${esc(t.desc)}</span>
      </span>
    </button>`;
  }).join("");
  return `<div class="result-tabs" role="tablist" aria-label="结果分区：八字命盘 / 紫微斗数 / 综合印证">${buttons}</div>`;
}

function uniqueStrings(list) {
  const out = [];
  (list || []).forEach((s) => {
    if (s && !out.includes(s)) out.push(s);
  });
  return out;
}

// ---------------------------------------------------------------------------
// 渲染：结果头部
// ---------------------------------------------------------------------------

function renderHead(data, { globalMode = true } = {}) {
  const meta = data.meta || {};
  const bz = data.bazi || {};
  const zw = data.ziwei || {};
  const input = bz.input || {};
  const pillars = bz.pillars || {};
  const gz = PILLAR_DEFS.map(([k]) => (pillars[k] ? `${pillars[k].gan || ""}${pillars[k].zhi || ""}` : "")).join(" ").trim();

  const warns = uniqueStrings([...(meta.warnings || []), ...(bz.warnings || []), ...(zw.warnings || [])]);

  const stats = [
    ["公历", input.solar || (meta.birth_input && meta.birth_input.solar_input) || "—"],
    ["农历", input.lunar || "—"],
    ["时辰", input.shichen || "—"],
    ["性别", input.sex || "—"],
    ["出生地", input.place || "未填"],
    ["分析日期", meta.analysis_datetime || "—"],
    ["命主 / 身主", `${zw.ming_zhu || "—"} / ${zw.shen_zhu || "—"}`],
    ["五行局", (zw.wuxing_ju && zw.wuxing_ju.name) || "—"],
  ];

  const conv = meta.conventions || {};
  const bi = meta.birth_input || {};
  const kv = [];
  if (bi.solar_input) kv.push(["阳历输入", bi.solar_input]);
  if (bi.lunar_input) kv.push(["农历输入", bi.lunar_input]);
  if (bi.effective_datetime) kv.push(["生效时间", bi.effective_datetime]);
  const dst = bi.dst;
  if (dst) {
    if (dst.applied) {
      kv.push(["夏令时", `已减 1 小时（${dst.policy}，${dst.period}）：${dst.original_datetime} → ${dst.effective_datetime}`]);
    } else if (dst.policy === "standard") {
      kv.push(["夏令时", "standard：按标准时间，不换算"]);
    } else {
      kv.push(["夏令时", "未应用（不在 1986–1991 夏令时期间）"]);
    }
  }
  const ts = bi.true_solar;
  if (ts) {
    kv.push(["真太阳时", `${ts.clock_time} → ${ts.true_solar_time}（经度 ${ts.longitude}°，经度差 ${ts.offset_minutes} 分，均时差 ${ts.equation_of_time_minutes} 分）`]);
    if (ts.method) kv.push(["校正方法", ts.method]);
  }
  if (input.zishi_rule && input.zishi_rule !== "无") kv.push(["晚子时处理", input.zishi_rule]);
  if (input.hour_unknown) kv.push(["出生钟点", "未知（仅按时辰）"]);

  const convItems = [];
  if (conv.bazi) convItems.push(["八字口径", conv.bazi]);
  if (conv.ziwei && typeof conv.ziwei === "object") {
    const labels = {
      ziwei_year_boundary: "分年", leap_month_rule: "闰月", late_zi: "晚子时",
      school: "流派", sihua_variant: "四化表", flying_sihua: "飞化",
    };
    Object.entries(conv.ziwei).forEach(([k, v]) => convItems.push([`紫微 · ${labels[k] || k}`, v]));
  }
  if (conv.calendar_note) convItems.push(["分年差异", conv.calendar_note]);
  if (bz.dayun && bz.dayun.note) convItems.push(["大运岁数", bz.dayun.note]);

  const supp = data.supplement || {};
  const suppRows = supp.available && Array.isArray(supp.order)
    ? supp.order.map((k) => (supp.items || {})[k]).filter(Boolean)
    : [];
  const title = globalMode ? "四柱八字 · 紫微斗数" : "排盘事实 · 纯文字摘要";
  const actionBar = globalMode
    ? `<div class="action-bar">
        <button type="button" class="btn btn-sm" data-action="chart-factsheet">事实单 Markdown</button>
        <button type="button" class="btn btn-sm" data-action="chart-tree">文本盘（树状）</button>
        <button type="button" class="btn btn-sm" data-action="chart-copy-json">复制 JSON</button>
        <button type="button" class="btn btn-sm" data-action="chart-download-json">下载 JSON</button>
      </div>`
    : "";
  const fold = globalMode
    ? `<details class="fold">
      <summary>口径与计算说明</summary>
      <div class="fold-body">
        ${kv.length ? `<div class="kv-grid">${kv.map(([k, v]) => `<div class="kv"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</div>` : ""}
        ${convItems.length ? `<ul class="conv-list">${convItems.map(([k, v]) => `<li><b>${esc(k)}</b>${esc(v)}</li>`).join("")}</ul>` : ""}
        ${suppRows.length ? `<div class="fold-sub">
          <div class="fold-sub-title">辅助信息 · 七项补算依据 <small>本页按通行口径补算，脚本未输出，非古籍原文</small></div>
          <ul class="supp-basis-list">${suppRows.map((it) => `<li><b>${esc(it.label)}：${esc(it.value || "—")}${it.sub ? `（${esc(it.sub)}）` : ""}</b><span>${esc(it.basis || "")}${it.note ? ` ${esc(it.note)}` : ""}</span></li>`).join("")}</ul>
          <p class="disclaimer-note">${esc(supp.disclaimer || "")}</p>
        </div>` : ""}
        ${conv.disclaimer ? `<p class="disclaimer-note">${esc(conv.disclaimer)}</p>` : ""}
      </div>
    </details>`
    : "";

  return `<section class="card result-head${globalMode ? "" : " is-querent"}">
    <div class="head-row">
      <div>
        <h2 class="result-title"><span>${esc(title)}</span><span class="gz">${esc(gz)}</span></h2>
        <div class="result-sub">${esc([input.solar, input.shichen, input.sex, input.place].filter(Boolean).join(" · "))}</div>
      </div>
      ${actionBar}
    </div>
    ${warns.length ? `<div class="warn-box">${warns.map((w) => `<p><strong>提示</strong>${esc(w)}</p>`).join("")}</div>` : ""}
    <div class="stat-grid">${stats.map(([k, v]) => `<div class="stat"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</div>
    ${renderSupplement(data)}
    ${fold}
  </section>`;
}

// ---------------------------------------------------------------------------
// 渲染：七项辅助信息（本页补算）
// ---------------------------------------------------------------------------

function renderSupplement(data) {
  const supp = data && data.supplement;
  if (!supp || !supp.available || !Array.isArray(supp.order) || !supp.order.length) return "";
  const items = supp.items || {};
  const cells = supp.order.map((key) => {
    const it = items[key];
    if (!it) return "";
    const tip = [it.basis, it.note].filter(Boolean).join("；") || it.sub || "";
    const label = it.label || key;
    return `<button type="button" class="supp-cell" data-supp-key="${esc(key)}" aria-haspopup="dialog" aria-label="查看${esc(label)}的推算依据（${esc(it.value || "—")}）"${tip ? ` data-tip="${esc(tip)}"` : ""}>
      <span class="supp-label">${esc(label)}<em class="supp-tag">补算</em></span>
      <b class="supp-value">${esc(it.value || "—")}</b>
      <span class="supp-sub">${esc(it.sub || "")}</span>
    </button>`;
  }).join("");
  if (!cells) return "";
  return `<div class="supp">
    <div class="supp-head">
      <div class="supp-title">辅助信息 <small>本页补算 · 脚本未输出</small></div>
      <div class="supp-note">七项按通行口径补算（身宫／命宫为子平法，与紫微斗数的命宫／身宫不是同一体系）；仅作定位参考，不参与判断，也不作断语。点击任一格看推算依据。</div>
    </div>
    <div class="supp-grid" role="list" aria-label="七项辅助信息（本页补算）">${cells}</div>
    <p class="supp-foot">${esc(supp.disclaimer || "以上七项由本页按通行口径补算，sanming.py 未输出，也非古籍原文；仅作定位与参考，不参与格局/用神判定，不作吉凶断语。")}</p>
  </div>`;
}

function openSupplementModal(key) {
  const supp = state.data && state.data.supplement;
  if (!supp || !supp.items) return;
  const it = supp.items[key];
  if (!it) return;
  const label = it.label || key;
  const html = `<div class="ss-detail supp-detail">
    <div class="ss-top">
      <span class="tag tag-soft">本页补算 · 脚本未输出</span>
      <span class="tag tag-soft">非古籍原文</span>
      <span class="tag tag-soft">仅作参考 · 不作断语</span>
    </div>
    <section class="ss-sec">
      <div class="ss-sec-title">${esc(label)} <small>${esc(it.sub || "")}</small></div>
      <p class="ss-value-big">${esc(it.value || "—")}</p>
      ${it.basis ? `<p class="ss-text">${esc(it.basis)}</p>` : ""}
      ${it.note ? `<p class="ss-caution"><b>说明</b>${esc(it.note)}</p>` : ""}
      <p class="ss-fine">本包技能脚本 sanming.py 不输出这一项；以上为通行口径的推算说明，仅供理解与定位。</p>
    </section>
    <section class="ss-sec ss-note">
      <div class="ss-sec-title">口径提示</div>
      <p class="ss-text">${esc(supp.disclaimer || "")}</p>
      <p class="ss-fine">七项辅助信息不写入事实单，不参与格局与用神判断，也不单独断吉凶。</p>
    </section>
  </div>`;
  const copy = [
    `辅助信息 · ${label}`,
    `结果：${it.value || "—"}${it.sub ? `（${it.sub}）` : ""}`,
    "",
    "【推算依据（本页按通行口径补算，脚本未输出，非古籍原文）】",
    it.basis || "—",
    ...(it.note ? ["", "【说明】", it.note] : []),
    "",
    "【口径提示】",
    supp.disclaimer || "",
    "不写入事实单，不参与格局/用神判断，不作吉凶断语。",
  ].join("\n");
  openModal({ title: `辅助信息 · ${label}`, html, copy });
}

// ---------------------------------------------------------------------------
// 渲染：四柱八字
// ---------------------------------------------------------------------------

function parseShensha(line) {
  const s = String(line || "").replace(/^\s*-\s*/, "").trim();
  const parts = s.split(/\s*—\s*/);
  return { name: parts[0] || "", where: parts[1] || "", how: parts[2] || "" };
}

// 神煞说明：本包古籍库（assets/classics）未收神煞专条，以下「作用」为现代通行释义整理，
// 不是古籍原文；神煞只作旁证，不单独断吉凶，吉凶服从格局与用神（references/bazi.md §8）。
const SHENSHA_INFO = {
  天乙贵人: {
    kind: "吉神",
    what: "传统上视为贵人之首：象征易得他人相助、遇事有转圜余地，常与长辈、上级或专业人士的提携有关；落柱不同，所应的人事宫位也不同。",
  },
  天德: {
    kind: "吉神",
    what: "与月德并称「天月二德」。传统上象征性情宽厚、处事有回旋，遇事较易得到体谅与化解。",
  },
  月德: {
    kind: "吉神",
    what: "与天德同属福德类吉神，取月支三合之气；传统上象征温厚、少灾、易得人和。",
  },
  文昌: {
    kind: "吉神",
    what: "传统上主文采、学习与表达，常用来观察读书、考试、写作、文书方面的倾向；落在哪一柱，就结合该柱的人事场域看。",
    caution: "文昌只说明有文书或学习上的助力倾向，不等于「必定功名」。",
  },
  学堂: {
    kind: "吉神",
    what: "传统上主求知与学业根基，象征对新知识有兴致、适合系统学习或钻研；常与文昌、词馆合看。",
  },
  词馆: {
    kind: "吉神",
    what: "传统上主文词、讲授与著述，象征表达、论辩或学术方面的潜力；与学堂同看更完整。",
  },
  将星: {
    kind: "吉神",
    what: "传统上象征统御、担当与组织力，常被看作能掌事、带团队的信号；落在不同柱位，要结合宫位与十神看是号召力还是责任压力。",
  },
  华盖: {
    kind: "中性",
    what: "传统上关联艺术、哲学、宗教、独处与钻研，象征精神世界或审美较丰富，也常表现为喜欢思考专业或形而上问题。",
    caution: "不能一见华盖就断「出家」「孤僻」——它只是兴趣与气质的旁证，是否孤独要看全局与格局。",
  },
  驿马: {
    kind: "中性",
    what: "传统上主走动、迁移与变化，象征与远方、出行、交通、换环境有缘，也常用来观察外出发展或工作变动的倾向。",
    caution: "动得顺不顺，要看用神喜忌与刑冲合会；不等于必然奔波劳碌。",
  },
  天医: {
    kind: "中性",
    what: "传统上关联医药、疗愈与调养，象征对身心、医术、保健较敏感或亲近，也作为观察健康议题的旁证。",
    caution: "不能据此断疾病；健康问题请以医学检查与专业意见为准。",
  },
  禄神: {
    kind: "吉神",
    what: "传统上象征俸禄、资源、安定与自立，常用来观察收入、职位或身体根基的支撑。",
    caution: "禄也要看喜忌：为喜用则得力，为忌则可能表现为守成或依赖。",
  },
  金舆: {
    kind: "吉神",
    what: "传统上主车马、交通与生活条件，象征出行、物质或家庭方面的便利与助力。",
    caution: "属吉神类旁证，不单独断富贵或婚姻。",
  },
  羊刃: {
    kind: "吉凶两论",
    what: "传统上象征刚强、魄力、竞争与执行强度（又称「阳刃」），也代表遇事敢冲、抗压较强的一面。",
    caution: "羊刃为喜为忌要结合身强身弱与格局看（羊刃亦可为用）；不宜一见羊刃就联系血光、暴力。",
  },
  劫煞: {
    kind: "凶煞",
    what: "传统上属凶煞类，象征耗损、争夺或突发变化，提醒留意资源分配、合同与竞争风险；格局有制时也可转化为果断与冲劲。",
    caution: "只作风险提醒，不据此断灾祸。",
  },
  灾煞: {
    kind: "凶煞",
    what: "传统上属凶煞类，象征意外波折与安全、健康方面的提醒；现代更适合当作谨慎行事的提示。",
    caution: "具体吉凶服从全局格局，不能据此断灾。",
  },
  亡神: {
    kind: "凶煞",
    what: "传统上属凶煞类，象征心神易散、思虑偏多或暗中耗损，也有「主谋略机变」的一说。",
    caution: "只作心理与风险层面的旁证，不可用来断生死。",
  },
  "桃花/咸池": {
    kind: "中性",
    what: "传统上主人缘、魅力、审美与情感互动，也关联社交、表演、艺术与异性缘；落柱不同，对应的人生阶段与关系场域不同。",
    caution: "不宜一见桃花就断「出轨」；是否成好事要看格局、用神与宫位。",
  },
  孤辰: {
    kind: "凶煞",
    what: "传统上属孤煞类，象征独立、独处或与亲缘保持距离的倾向，也常表现为自我边界感强、能独自做事。",
    caution: "不宜据此断「六亲无缘」；应与全局和宫位合看。",
  },
  寡宿: {
    kind: "凶煞",
    what: "传统上属孤煞类，象征内向、独立或情感表达较含蓄，倾向自己消化情绪；常与孤辰合看。",
    caution: "不单独断孤独或婚姻不顺。",
  },
  "空亡/旬空": {
    kind: "中性",
    what: "传统上以日柱所在旬的空亡地支为「空」，象征所落之柱的人事容易打折、落空或需待时而成，也可理解为不执着、有弹性。",
    caution: "落空不等于凶，要看你所空的是什么十神、喜忌与刑冲合会。",
  },
  元辰: {
    kind: "凶煞",
    what: "传统上又名「大耗」，属凶煞类，象征情绪起伏、耗神或关系中的摩擦，提醒留意冲动与无谓消耗；取法按年支阴阳与男女顺逆而不同。",
    caution: "仅作提醒，不据此断灾祸。",
  },
  血刃: {
    kind: "凶煞",
    what: "传统取「血」之象，常作为外伤、手术或见血之事的旁证，现代更适合当作活动、出行中的安全提醒。",
    caution: "不宜据此断「血光之灾」；注意安全即可，不必恐慌。",
  },
};

const SHENSHA_ALIASES = {
  天乙: "天乙贵人",
  天德贵人: "天德",
  月德贵人: "月德",
  桃花: "桃花/咸池",
  咸池: "桃花/咸池",
  空亡: "空亡/旬空",
  旬空: "空亡/旬空",
};

// 精评：一句话点出这一神煞最常见的读法（现代通行口径整理，非古籍原文）。
const SHENSHA_FINE = {
  天乙贵人: "一生人缘佳，遇事常有人帮扶解围，逢凶化吉，是化险为夷最有力的贵人之星。",
  天德: "心地仁厚，行事有回旋余地，得先天福德之荫，逢凶易得化解。",
  月德: "性情温厚平和，一生少灾，易得人和之助，福泽绵长。",
  文昌: "聪明好学、文采出众，利于读书考试、文书契约与著述表达。",
  学堂: "求知欲旺、学业根基扎实，宜系统钻研深造，利学术与专业之途。",
  词馆: "词章口才俱佳，有讲授、论辩与著述之才，利文教传播之业。",
  将星: "有统御担当之才，能掌事掌权，组织号召力强，居中调度得力。",
  华盖: "天资聪颖、气质孤高，与艺术、哲学、宗教玄学有缘，宜专精之学。",
  驿马: "多走动迁移之机，宜外出发展，变动中反而得利，一生多远行机遇。",
  天医: "与医药养生有缘，对身心健康敏感，宜调养有道，亦可亲近医道之业。",
  禄神: "主衣禄丰足、自立自强，易得职位与资源之助，身体根基较稳。",
  金舆: "有车马之福，生活条件优渥，出行多得照应，有安闲富贵之象。",
  羊刃: "性格刚强、魄力十足，敢冲敢拼、执行力强，为喜用时掌权得利。",
  劫煞: "易有耗损争夺与突发变化，须防合作竞争之失；格局有制则化为果断冲劲。",
  灾煞: "主意外波折，出行安全与健康须多留意，谨慎行事、防患未然可解。",
  亡神: "心思深沉、多谋略机变，然易神思耗损、忧思偏多，宜静心养性。",
  "桃花/咸池": "人缘魅力俱佳、异性缘旺，利于社交、艺术与表演之途，感情机会较多。",
  孤辰: "性喜独处、边界感强，宜独立作业与研究；六亲缘分宜主动经营。",
  寡宿: "性格内敛含蓄，情感多自己消化，宜开朗交友；婚缘宜迟不宜急。",
  "空亡/旬空": "所落之柱的人事易有起落反复，成败多一波三折，待时而动为宜。",
  元辰: "情绪起伏较大，易有暗耗与是非摩擦，宜节制冲动、慎防小人。",
  血刃: "活动出行须注意安全，防外伤见血之事；宜谨慎驾驶、做好运动防护。",
};

// 古诀：通行传本的古籍条文 / 歌诀，供与查法对照；异文句读或有出入，仅作知识参考。
const SHENSHA_GUJUE = {
  天乙贵人: {
    text: "甲戊庚牛羊，乙己鼠猴乡；丙丁猪鸡位，壬癸兔蛇藏；六辛逢虎马，此是贵人方。",
    source: "《三命通会·论天乙贵人》（通行传本）",
  },
  天德: {
    text: "正丁二坤中，三壬四辛同；五乾六甲上，七癸八艮逢；九丙十居乙，子巽丑庚中。",
    note: "坤＝申、巽＝巳、乾＝亥、艮＝寅，以四维卦代四支。",
    source: "《三命通会·论天月德》（通行传本）",
  },
  月德: {
    text: "寅午戌月在丙，申子辰月在壬，亥卯未月在甲，巳酉丑月在庚。",
    source: "《三命通会·论天月德》（通行传本）",
  },
  文昌: {
    text: "甲乙巳午报君知，丙戊申宫丁己鸡；庚猪辛鼠壬逢虎，癸人见卯入云梯。",
    source: "《三命通会·文昌贵人歌》（通行传本）",
  },
  学堂: {
    text: "学堂者，五行长生之宫；人命得之，主聪明智巧，文章显达。",
    source: "《三命通会·论学堂词馆》（通行传本大意）",
  },
  词馆: {
    text: "词馆者，五行临官之宫；人命得之，主翰苑词章，论辩出众。",
    source: "《三命通会·论学堂词馆》（通行传本大意）",
  },
  将星: {
    text: "将星文武两相宜，禄重权高足可知。",
    source: "《三命通会·论将星》（通行传本）",
  },
  华盖: {
    text: "华盖者，喻如宝盖；华盖逢空，偏宜僧道。",
    note: "华盖取三合墓辰：寅午戌见戌、申子辰见辰、巳酉丑见丑、亥卯未见未。",
    source: "《三命通会·论华盖》（通行传本）",
  },
  驿马: {
    text: "驿马者，三合冲辰也。马头带剑，威镇边疆。",
    source: "《三命通会·论驿马》（通行传本）",
  },
  天医: {
    text: "天医者，月支之前一辰：正月生见丑，二月生见寅，三月生见卯，余仿此。",
    source: "《三命通会·论天医》（通行传本）",
  },
  禄神: {
    text: "甲禄在寅，乙禄在卯；丙戊禄在巳，丁己禄在午；庚禄在申，辛禄在酉；壬禄在亥，癸禄在子。",
    source: "《三命通会·论禄》（通行传本）",
  },
  金舆: {
    text: "金舆者，禄前二辰是也；舆者车也，乃富贵乘车之象。",
    source: "《三命通会·论金舆》（通行传本大意）",
  },
  羊刃: {
    text: "羊刃者，禄前一位是也。",
    source: "《三命通会·论羊刃》（通行传本）",
  },
  劫煞: {
    text: "劫者，夺也；自外夺之之谓劫。",
    note: "劫煞取三合五行绝位：申子辰见巳、寅午戌见亥、巳酉丑见寅、亥卯未见申。",
    source: "《三命通会·论劫煞》（通行传本）",
  },
  灾煞: {
    text: "灾煞者，三合旺神之对冲也。",
    note: "申子辰见午、寅午戌见子、巳酉丑见卯、亥卯未见酉。",
    source: "《三命通会·论灾煞》（通行传本大意）",
  },
  亡神: {
    text: "亡神者，三合临官之位也；主心机深巧，亦主暗耗不宁。",
    note: "申子辰见亥、寅午戌见巳、巳酉丑见申、亥卯未见寅。",
    source: "《三命通会·论亡神》（通行传本大意）",
  },
  "桃花/咸池": {
    text: "寅午戌兔从茅里出，申子辰鸡叫乱人伦；巳酉丑跃马南方走，亥卯未鼠子两头窜。",
    source: "《渊海子平·咸池歌》（通行传本）",
  },
  孤辰: {
    text: "亥子丑人，寅为孤辰。",
    source: "《三命通会·论孤辰寡宿》（通行传本）",
  },
  寡宿: {
    text: "亥子丑人，戌为寡宿。",
    source: "《三命通会·论孤辰寡宿》（通行传本）",
  },
  "空亡/旬空": {
    text: "甲子旬中无戌亥，甲戌旬中无申酉；甲申旬中无午未，甲午旬中无辰巳；甲辰旬中无寅卯，甲寅旬中无子丑。",
    source: "《渊海子平·论空亡》（通行传本）",
  },
  元辰: {
    text: "元辰者，大耗也。",
    source: "《三命通会·论元辰》（通行传本）",
  },
  // 血刃：早期经典未检得专条，不设古诀条目，弹窗回退为「未检得专条」说明。
};

function shenshaClassicsOf(name) {
  if (SHENSHA_FINE[name] || SHENSHA_GUJUE[name]) {
    return { fine: SHENSHA_FINE[name] || "", gujue: SHENSHA_GUJUE[name] || null };
  }
  const alias = SHENSHA_ALIASES[name];
  if (alias) return { fine: SHENSHA_FINE[alias] || "", gujue: SHENSHA_GUJUE[alias] || null };
  return { fine: "", gujue: null };
}

// 按柱位归组：返回 { year:[idx], month:[idx], day:[idx], hour:[idx] }，
// 同一神煞可落多柱（如天乙贵人见于年支、日支），同一柱内按去重保序。
function shenshaByPillar(shensha) {
  const map = { year: [], month: [], day: [], hour: [] };
  shensha.forEach((entry, i) => {
    parseShenshaWhere(entry.where).forEach((label) => {
      const pos = SHENSHA_POS[label];
      if (!pos) return;
      if (!map[pos.key].includes(i)) map[pos.key].push(i);
    });
  });
  return map;
}

const SHENSHA_DISCLAIMER = "神煞只作旁证，不单独断吉凶；吉凶须服从格局与用神（技能口径 references/bazi.md §8）。";

const SHENSHA_POS = {
  年干: { key: "year", part: "gan" },
  月干: { key: "month", part: "gan" },
  日干: { key: "day", part: "gan" },
  时干: { key: "hour", part: "gan" },
  年支: { key: "year", part: "zhi" },
  月支: { key: "month", part: "zhi" },
  日支: { key: "day", part: "zhi" },
  时支: { key: "hour", part: "zhi" },
};

const PILLAR_LABEL = Object.fromEntries(PILLAR_DEFS);
const PILLAR_ROLES = {
  year: "少年 · 祖上/根基",
  month: "青年 · 父母兄弟/事业环境",
  day: "中年 · 自身/配偶",
  hour: "晚年 · 子女/归宿",
};

function shenshaInfoOf(name) {
  if (SHENSHA_INFO[name]) return SHENSHA_INFO[name];
  const alias = SHENSHA_ALIASES[name];
  return alias ? SHENSHA_INFO[alias] || null : null;
}

function parseShenshaWhere(where) {
  return String(where || "")
    .replace(/^见于/, "")
    .split(/[、,，\s]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function resolveShenshaHits(entry, bazi) {
  const pillars = (bazi && bazi.pillars) || {};
  const hidden = ((bazi && bazi.wuxing && bazi.wuxing.hidden_stems) || []);
  const hits = [];
  const unknown = [];
  parseShenshaWhere(entry.where).forEach((label) => {
    const pos = SHENSHA_POS[label];
    if (!pos) {
      unknown.push(label);
      return;
    }
    const p = pillars[pos.key] || {};
    const ch = pos.part === "gan" ? p.gan : p.zhi;
    hits.push({
      key: pos.key,
      part: pos.part,
      label,
      pillarLabel: PILLAR_LABEL[pos.key] || pos.key,
      char: ch || "",
      element: (pos.part === "gan" ? GAN_ELEMENT[ch] : ZHI_ELEMENT[ch]) || "",
      shishen: pos.part === "gan" ? (p.shishen || "") : "",
      canggan: hidden
        .filter((h) => h.position === label)
        .map((h) => `${h.stem}${h.element}（${h.role}）`),
      role: PILLAR_ROLES[pos.key] || "",
    });
  });
  return { hits, unknown };
}

function shenshaMapLabel(hits, pillars) {
  const ptext = PILLAR_DEFS.map(([key, text]) => {
    const p = pillars[key] || {};
    return `${text}${p.gan || "—"}${p.zhi || "—"}`;
  }).join("，");
  const hitText = hits.length
    ? hits.map((h) => `${h.pillarLabel}·${h.label}${h.char}`).join("、")
    : "无";
  return `四柱全图：${ptext}。此神煞落在：${hitText}。`;
}

function renderShenshaMap(hits, pillars) {
  const hitSet = new Set(hits.map((h) => `${h.key}-${h.part}`));
  const cell = (key, part) => {
    const p = pillars[key] || {};
    const ch = part === "gan" ? p.gan : p.zhi;
    const hit = hitSet.has(`${key}-${part}`);
    const cls = elClassOf(ch);
    return `<div class="ss-cell${hit ? " is-hit" : ""}">
      <b class="ss-char${cls ? " el-" + cls : ""}">${esc(ch || "—")}</b>
      ${hit ? '<span class="ss-hitmark">神煞</span>' : ""}
    </div>`;
  };
  const label = (text) => `<div class="ss-mlabel">${esc(text)}</div>`;
  const head = `<div class="ss-mlabel"></div>${PILLAR_DEFS.map(([key, text]) => `<div class="ss-mhead">${esc(text)}</div>`).join("")}`;
  const ganRow = `${label("天干")}${PILLAR_DEFS.map(([key]) => cell(key, "gan")).join("")}`;
  const ssRow = `${label("十神")}${PILLAR_DEFS.map(([key]) => `<div class="ss-mtext">${esc((pillars[key] || {}).shishen || "—")}</div>`).join("")}`;
  const zhiRow = `${label("地支")}${PILLAR_DEFS.map(([key]) => cell(key, "zhi")).join("")}`;
  const cgRow = `${label("藏干")}${PILLAR_DEFS.map(([key]) => {
    const cg = String((pillars[key] || {}).canggan || "").replace(/[、,，]/g, " ").trim();
    return `<div class="ss-mtext ss-mtext-sub">${esc(cg || "—")}</div>`;
  }).join("")}`;
  return `<div class="ss-map" role="img" aria-label="${esc(shenshaMapLabel(hits, pillars))}">${head}${ganRow}${ssRow}${zhiRow}${cgRow}</div>`;
}

function shenshaHitContext(h) {
  if (h.part === "gan") {
    return h.shishen === "日主" ? "日主本身（日干）" : `十神：${h.shishen || "—"}`;
  }
  return h.canggan.length ? `藏干：${h.canggan.join("、")}` : "藏干：—";
}

function openShenshaModal(entry) {
  const bazi = (state.data && state.data.bazi) || {};
  const pillars = bazi.pillars || {};
  const info = shenshaInfoOf(entry.name);
  const classics = shenshaClassicsOf(entry.name);
  const { hits, unknown } = resolveShenshaHits(entry, bazi);
  const kind = info ? info.kind : "未分类";
  const what = info
    ? info.what
    : `本页暂未收录「${entry.name}」的通行释义；可先参考脚本给出的查法，并结合四柱全局参看。`;
  const caution = info && info.caution ? info.caution : "";
  const fine = classics.fine || "本页暂未收录这一神煞的精评；可先参考查法与作用，并结合四柱全局参看。";
  const gujue = classics.gujue;

  const posSummary = hits.length
    ? `四柱共 8 个字位（4 天干 + 4 地支）；本盘「${entry.name}」落在其中 ${hits.length} 处：${hits.map((h) => `${h.pillarLabel}·${h.label}（${h.char || "—"}）`).join("、")}。`
    : "脚本标注的位置未能在四柱中定位。";
  const unknownNote = unknown.length
    ? `<p class="ss-fine">另有未能定位的位置标记：${esc(unknown.join("、"))}。</p>`
    : "";

  const hitHtml = (h) => `<div class="ss-hit">
      <div class="ss-hit-head">
        <span class="ss-hit-pos">${esc(h.pillarLabel)} · ${esc(h.label)}</span>
        <b class="ss-hit-char${elClassOf(h.char) ? " el-" + elClassOf(h.char) : ""}">${esc(h.char || "—")}</b>
        ${h.element ? `<span class="tag tag-soft">${esc(h.element)}</span>` : ""}
      </div>
      <div class="ss-hit-meta">
        ${h.role ? `<span>宫位（通行）：${esc(h.role)}</span>` : ""}
        <span>${esc(shenshaHitContext(h))}</span>
      </div>
    </div>`;
  const hitsHtml = hits.length ? `<div class="ss-hit-list">${hits.map(hitHtml).join("")}</div>` : "";
  const mapHtml = hits.length ? renderShenshaMap(hits, pillars) : "";
  const whereLine = entry.where ? `本盘${esc(entry.where)}` : "";

  const html = `<div class="ss-detail">
    <div class="ss-top">
      <span class="tag tag-soft">传统归类（通行）：${esc(kind)}</span>
      <span class="tag tag-soft">只作旁证 · 不单独断吉凶</span>
      <span class="tag tag-soft">本盘 ${hits.length} 处</span>
    </div>

    <section class="ss-sec ss-sec-fine">
      <div class="ss-sec-title">精评 <small>一句话读法 · 现代通行口径整理</small></div>
      <p class="ss-fine-text">${esc(fine)}</p>
      ${caution ? `<p class="ss-caution"><b>别过度延伸</b>${esc(caution)}</p>` : ""}
    </section>

    <section class="ss-sec ss-sec-gujue">
      <div class="ss-sec-title">古诀 <small>通行传本 · 句读或有异文</small></div>
      ${gujue
        ? `<blockquote class="ss-gujue"><p>${esc(gujue.text)}</p>${gujue.note ? `<p class="ss-gujue-note">${esc(gujue.note)}</p>` : ""}<cite>——${esc(gujue.source)}</cite></blockquote>`
        : '<p class="ss-text">本包古籍库未检得这一神煞的古诀专条；此星多见于后世命书与民间歌诀，取法可参考下方查法。</p>'}
      <p class="ss-fine">古诀文字取通行传本，与各流派所见或有异文；以本页脚本查法口径为准，仅作对照参考。</p>
    </section>

    <section class="ss-sec">
      <div class="ss-sec-title">查法 <small>脚本口径</small></div>
      <p class="ss-text"><b>${esc(entry.how || "—")}</b>${whereLine ? `；${whereLine}` : ""}</p>
      <p class="ss-fine">查法原样取自脚本 shensha 输出，说明这一神煞按什么规则取用。</p>
    </section>

    <section class="ss-sec">
      <div class="ss-sec-title">作用 <small>通行释义 · 非古籍原文</small></div>
      <p class="ss-text">${esc(what)}</p>
      <p class="ss-fine">本包（assets/classics）未检得神煞专条原文；以上为现代通行释义整理，仅供理解术语，不是古籍原文。</p>
    </section>

    <section class="ss-sec">
      <div class="ss-sec-title">在全局的位置 <small>四柱八字 · 本盘</small></div>
      <p class="ss-text">${esc(posSummary)}</p>
      ${mapHtml}
      ${hitsHtml}
      ${unknownNote}
      <p class="ss-fine">高亮格为脚本标注的神煞所落字位；宫位取通行说法，只帮助定位，不作断语。</p>
    </section>

    <section class="ss-sec ss-note">
      <div class="ss-sec-title">读法提示</div>
      <p class="ss-text">${esc(SHENSHA_DISCLAIMER)}</p>
      <p class="ss-fine">同一神煞落在不同柱位，要结合该柱的十神、宫位与全局格局一起看；本页不据此给出吉凶结论。</p>
    </section>
  </div>`;

  const copy = [
    `神煞 · ${entry.name}`,
    `传统归类（通行）：${kind}；只作旁证，不单独断吉凶。`,
    "",
    "【精评（一句话读法，现代通行口径整理）】",
    fine,
    ...(caution ? [`别过度延伸：${caution}`] : []),
    "",
    "【古诀（通行传本，句读或有异文）】",
    gujue ? `${gujue.text}\n——${gujue.source}${gujue.note ? `\n（${gujue.note}）` : ""}` : "本包古籍库未检得这一神煞的古诀专条。",
    "",
    "【查法（脚本口径）】",
    `${entry.how || "—"}${entry.where ? `；本盘${entry.where}` : ""}`,
    "",
    "【作用（通行释义，非古籍原文）】",
    what,
    "",
    "【在全局的位置】",
    posSummary,
    ...hits.map((h) => `- ${h.pillarLabel} · ${h.label} ${h.char || "—"}${h.element ? `（${h.element}）` : ""}${h.role ? `；宫位（通行）：${h.role}` : ""}；${shenshaHitContext(h)}`),
    "",
    "【读法提示】",
    SHENSHA_DISCLAIMER,
  ].join("\n");

  openModal({ title: `神煞 · ${entry.name}`, html, copy });
}

// ---------------------------------------------------------------------------
// 渲染：算法补层（格局 / 旺衰 / 调候 / 五行统计 / 干支关系）
// ---------------------------------------------------------------------------

const WX_PHASE_CLASS = { 旺: "wang", 相: "xiang", 休: "xiu", 囚: "qiu", 死: "si" };

function fmtScore(value) {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  if (!Number.isFinite(n)) return String(value);
  const r = Math.round(n * 100) / 100;
  return `${r > 0 ? "+" : ""}${r}`;
}

function fmtNum(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  return String(Math.round(n * 100) / 100);
}

/** 旺衰综合分区间（约 −12 ～ +12）：≥8 极旺 / ≥3 偏旺 / >−2.5 中和 / >−8 偏弱 / 其余极弱 */
function wangshuaiVerdictOf(score) {
  if (score >= 8) return "极旺";
  if (score >= 3) return "偏旺";
  if (score > -2.5) return "中和";
  if (score > -8) return "偏弱";
  return "极弱";
}

function renderEnrichPanel(bz) {
  const en = bz && bz.enrich;
  if (!en || en.available === false) return "";
  const cards = [];

  // 格局卡
  const geju = en.geju || {};
  const tougan = Array.isArray(geju.tougan) ? geju.tougan : [];
  const gejuNotes = Array.isArray(geju.notes) ? geju.notes : [];
  if (geju.primary || geju.basis || tougan.length || gejuNotes.length) {
    cards.push(`<div class="enrich-card">
      <h4>格局 ${geju.primary ? `<span class="tag tag-soft">${esc(geju.primary)}</span>` : ""}${geju.confidence ? `<span class="tag tag-soft">置信 ${esc(geju.confidence)}</span>` : ""}</h4>
      ${geju.primary ? `<div class="enrich-kv"><span>主格</span><b>${esc(geju.primary)}</b></div>` : ""}
      ${geju.basis ? `<div class="enrich-kv"><span>依据</span><b>${esc(geju.basis)}</b></div>` : ""}
      ${tougan.length ? `<div class="enrich-kv"><span>透干</span><b class="chips">${tougan.map((t) => `<span class="chip chip-rel">${esc(t)}</span>`).join("")}</b></div>` : ""}
      ${gejuNotes.length ? `<ul class="enrich-list">${gejuNotes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
    </div>`);
  }

  // 旺衰卡（综合分 + 四维得分）
  const ws = en.wangshuai || {};
  const bd = ws.breakdown || {};
  const hasScore = ws.score !== null && ws.score !== undefined && ws.score !== "" && Number.isFinite(Number(ws.score));
  const score = hasScore ? Number(ws.score) : 0;
  const verdict = ws.verdict || (hasScore ? wangshuaiVerdictOf(score) : "");
  const pct = hasScore ? Math.max(0, Math.min(100, ((score + 12) / 24) * 100)) : 50;
  const wsCls = /旺/.test(verdict) ? "tag-wang" : /弱/.test(verdict) ? "tag-ruo" : "tag-mid";
  const dims = [["得令", bd.deling], ["长生", bd.changsheng], ["得地", bd.dedi], ["得势", bd.deshi]];
  if (verdict || hasScore || dims.some(([, v]) => v !== undefined && v !== null && v !== "")) {
    cards.push(`<div class="enrich-card">
      <h4>旺衰 ${verdict ? `<span class="tag ${wsCls}">${esc(verdict)}</span>` : ""}${ws.confidence ? `<span class="tag tag-soft">置信 ${esc(ws.confidence)}</span>` : ""}</h4>
      <div class="enrich-kv"><span>综合分</span><b>${hasScore ? esc(fmtScore(score)) : "—"} <small>（约 −12 ～ +12）</small></b></div>
      <div class="ws-meter" role="img" aria-label="旺衰综合分 ${esc(hasScore ? fmtScore(score) : "—")}，${esc(verdict || "未判定")}">
        <div class="ws-meter-fill" style="width:${pct.toFixed(1)}%"></div>
        <span class="ws-meter-mark" style="left:${pct.toFixed(1)}%"></span>
      </div>
      <div class="ws-scale" aria-hidden="true"><span>极弱</span><span>偏弱</span><span>中和</span><span>偏旺</span><span>极旺</span></div>
      <div class="ws-dims">
        ${dims.map(([k, v]) => `<div class="ws-dim"><span>${esc(k)}</span><b>${v === null || v === undefined || v === "" ? "—" : esc(fmtScore(v))}</b></div>`).join("")}
      </div>
    </div>`);
  }

  // 调候用神
  const tiaohou = Array.isArray(en.tiaohou) ? en.tiaohou : [];
  if (tiaohou.length) {
    cards.push(`<div class="enrich-card">
      <h4>调候用神</h4>
      <div class="chips tiaohou-chips">${tiaohou.map((t) => {
        const c = elClassOf(t);
        return `<span class="chip chip-rel tiaohou-chip${c ? " el-" + c : ""}">${esc(t)}</span>`;
      }).join("")}</div>
      <p class="enrich-note">脚本按节气寒暖燥湿所列的调候天干，与格局用神分开看。</p>
    </div>`);
  }

  // 五行旺相休囚死
  const phases = en.wuxing_wangxiang || {};
  if (Object.keys(phases).length) {
    cards.push(`<div class="enrich-card">
      <h4>五行旺相休囚死</h4>
      <div class="wx-phase-row">${WX_ORDER.map((el) => {
        const ph = phases[el];
        if (!ph) return "";
        const c = EL_CLASS[el] || "";
        const pcls = WX_PHASE_CLASS[ph] || "";
        return `<span class="wx-phase${pcls ? " phase-" + pcls : ""}"><b class="${c ? "el-" + c : ""}">${el}</b><small>${esc(ph)}</small></span>`;
      }).join("")}</div>
    </div>`);
  }

  // 五行统计（表层 vs 含藏干）
  const st = en.wuxing_stats || {};
  const surface = st.surface || {};
  const withCg = st.with_canggan || {};
  if (Object.keys(surface).length || Object.keys(withCg).length) {
    const maxStat = Math.max(1, ...WX_ORDER.map((el) => Math.max(Number(surface[el] || 0), Number(withCg[el] || 0))));
    const missing = Array.isArray(st.missing) ? st.missing : [];
    const strongest = Array.isArray(st.strongest) ? st.strongest : [];
    const groups = st.shishen_groups || {};
    const groupChips = WX_ORDER.map((el) => {
      const g = groups[el];
      if (!g) return "";
      const c = EL_CLASS[el] || "";
      return `<span class="chip chip-rel"><b class="${c ? "el-" + c : ""}">${el}</b>${esc(g.group || "")}<small>${esc(fmtNum(g.count))}</small></span>`;
    }).filter(Boolean).join("");
    cards.push(`<div class="enrich-card enrich-wide">
      <h4>五行统计 <span class="tag tag-soft">表层 / 含藏干</span></h4>
      <div class="wx-dual">
        ${WX_ORDER.map((el) => {
          const s = Number(surface[el] || 0);
          const w = Number(withCg[el] || 0);
          const cls = EL_CLASS[el] || "";
          const sp = Math.round((s / maxStat) * 100);
          const wp = Math.round((w / maxStat) * 100);
          return `<div class="wx-dual-row" data-tip="${esc(el)}：表层 ${esc(fmtNum(s))} / 含藏干 ${esc(fmtNum(w))}">
            <span class="wx-name el-${cls}">${el}</span>
            <div class="wx-dual-tracks">
              <div class="wx-dual-track"><div class="wx-dual-fill fill-${cls}" style="width:${sp}%"></div></div>
              <div class="wx-dual-track is-strong"><div class="wx-dual-fill fill-${cls}" style="width:${wp}%"></div></div>
            </div>
            <span class="wx-dual-val">${esc(fmtNum(s))} / ${esc(fmtNum(w))}</span>
          </div>`;
        }).join("")}
      </div>
      <div class="wx-dual-legend"><span><i></i>细条 = 表层（天干 + 地支本气）</span><span><i class="is-strong"></i>粗条 = 含藏干</span></div>
      <div class="enrich-kv"><span>缺失</span><b>${missing.length ? esc(missing.join("、")) : "无"}</b></div>
      <div class="enrich-kv"><span>最旺</span><b>${strongest.length ? esc(strongest.join("、")) : "—"}</b></div>
      ${groupChips ? `<div class="enrich-kv"><span>十神分组</span><b class="chips">${groupChips}</b></div>` : ""}
    </div>`);
  }

  // 天干 / 地支关系与整柱判定（gan_relations 可能为数组，也可能为单个对象，统一成数组）
  const asList = (v) => (Array.isArray(v) ? v : (v && typeof v === "object" ? [v] : []));
  const ganRels = asList(en.gan_relations);
  const zhiRels = asList(en.zhi_relations);
  const verdicts = asList(en.pillar_verdicts);
  if (ganRels.length || zhiRels.length || verdicts.length) {
    const ganChips = ganRels.map((r) => {
      const chars = (r.gans || []).join("");
      const where = (r.pillars || []).join("·");
      return `<span class="chip chip-rel"><b>${esc(r.type || "关系")}</b>${esc(chars)}${where ? `<small>${esc(where)}</small>` : ""}</span>`;
    }).join("");
    const zhiChips = zhiRels.map((r) => {
      const chars = (r.zhi || []).join("");
      const where = (r.pillars || []).join("·");
      const sub = [where, r.detail || ""].filter(Boolean).join(" · ");
      const tip = r.detail ? ` data-tip="${esc(r.detail)}"` : "";
      return `<span class="chip chip-rel"${tip}><b>${esc(r.type || "关系")}</b>${esc(chars)}${sub ? `<small>${esc(sub)}</small>` : ""}</span>`;
    }).join("");
    const verdictChips = verdicts.map((r) => {
      const raw = String(r.pillar || "");
      const label = /柱$/.test(raw) ? raw : `${raw}柱`;
      return `<span class="chip chip-rel"><b>${esc(label)}</b>${esc(`${r.gan || ""}${r.zhi || ""}`)}<small>${esc(r.verdict || "")}</small></span>`;
    }).join("");
    cards.push(`<div class="enrich-card enrich-wide">
      <h4>干支关系与整柱判定 <span class="tag tag-soft">原局</span></h4>
      <div class="enrich-rel-row">
        <div class="enrich-rel-label">天干关系</div>
        <div class="chips">${ganChips || '<span class="empty-inline">未见天干合克</span>'}</div>
      </div>
      <div class="enrich-rel-row">
        <div class="enrich-rel-label">地支关系 <small>含拱合 / 拱会 / 暗合</small></div>
        <div class="chips">${zhiChips || '<span class="empty-inline">未见地支刑冲合害</span>'}</div>
      </div>
      <div class="enrich-rel-row">
        <div class="enrich-rel-label">整柱判定</div>
        <div class="chips">${verdictChips || '<span class="empty-inline">—</span>'}</div>
      </div>
    </div>`);
  }

  // 旺衰计分明细
  const details = Array.isArray(bd.details) ? bd.details : [];
  const detailsHtml = details.length
    ? `<details class="fold enrich-details enrich-wide"><summary>旺衰计分明细（${details.length} 条）</summary><ul class="enrich-list">${details.map((d) => `<li>${esc(d)}</li>`).join("")}</ul></details>`
    : "";

  if (!cards.length && !detailsHtml) return "";
  const disclaimer = en.disclaimer || "算法补层由脚本按通行口径补算，仅作理解盘面参考，不作吉凶断语。";
  return `<div class="panel enrich-panel">
    <div class="panel-title">算法补层 · 格局旺衰 <small>脚本补算 · 仅作参考</small></div>
    <div class="enrich-grid">
      ${cards.join("")}
      ${detailsHtml}
    </div>
    <p class="enrich-note">${esc(disclaimer)}</p>
  </div>`;
}

const PILLAR_SHORT = { year: "年", month: "月", day: "日", hour: "时" };

function renderBaziCard(data) {
  const bz = data.bazi || {};
  const pillars = bz.pillars || {};
  const dm = bz.day_master || {};
  const wx = bz.wuxing || {};
  const rel = bz.relations || {};
  const kw = bz.kongwang || {};
  const dayun = bz.dayun || {};
  const timeline = dayun.timeline || [];
  const hidden = wx.hidden_stems || [];
  const counts = wx.visible_counts || {};
  const values = WX_ORDER.map((el) => Number(counts[el] || 0));
  const maxCount = Math.max(1, ...values);
  // 后端算法补层（可能缺失或 available:false，全部按可选处理）
  const enrich = bz.enrich && bz.enrich.available !== false ? bz.enrich : null;

  // 神煞：先解析并按柱位归组，用于在各柱下方分列展示
  const shensha = (bz.shensha || []).map(parseShensha).filter((x) => x.name);
  const pillarSS = shenshaByPillar(shensha);

  // 四柱
  const pillarHtml = PILLAR_DEFS.map(([key, label]) => {
    const p = pillars[key] || {};
    const ganCls = elClassOf(p.gan);
    const zhiCls = elClassOf(p.zhi);
    const cg = String(p.canggan || "").split(/[、,，\s]+/).filter(Boolean);
    const short = PILLAR_SHORT[key] || "";
    const metaItems = enrich ? [
      enrich.zizuo && enrich.zizuo[short] ? ["自坐", enrich.zizuo[short]] : null,
      enrich.xingyun && enrich.xingyun[short] ? ["星运", enrich.xingyun[short]] : null,
      enrich.nayin && enrich.nayin[short] ? ["纳音", enrich.nayin[short]] : null,
    ].filter(Boolean) : [];
    const ssIdxs = pillarSS[key] || [];
    const ssHtml = `<div class="pillar-ss" role="group" aria-label="${esc(label)}神煞">
      <div class="pillar-ss-head">神煞</div>
      ${ssIdxs.length
        ? ssIdxs.map((i) => {
            const x = shensha[i];
            const tip = x.how ? `${x.name} · 查法：${x.how}` : x.name;
            return `<button type="button" class="pillar-ss-item" data-shensha-idx="${i}" data-tip="${esc(tip)}" aria-haspopup="dialog" aria-label="查看${esc(x.name)}的精评、古诀与查法">${esc(x.name)}</button>`;
          }).join("")
        : '<span class="pillar-ss-none">—</span>'}
    </div>`;
    return `<div class="pillar${key === "day" ? " is-day" : ""}">
      <div class="pillar-label">${esc(label)}</div>
      <div class="pillar-shishen">${esc(p.shishen || "—")}</div>
      <div class="pillar-char"><span class="${ganCls ? "el-" + ganCls : ""}">${esc(p.gan || "—")}</span></div>
      <div class="pillar-char"><span class="${zhiCls ? "el-" + zhiCls : ""}">${esc(p.zhi || "—")}</span></div>
      <div class="pillar-canggan">${cg.map((t) => {
        const c = elClassOf(t);
        return `<span class="cg ${c ? "bg-" + c + " el-" + c : ""}">${esc(t)}</span>`;
      }).join("")}</div>
      ${metaItems.length ? `<div class="pillar-meta">${metaItems.map(([k, v]) => `<span>${esc(k)} ${esc(v)}</span>`).join("")}</div>` : ""}
      ${ssHtml}
    </div>`;
  }).join("");

  // 日主摘要条
  const dmItems = [];
  if (dm.gan) {
    dmItems.push(`<span class="dm-item"><span>日主</span><b>${esc(dm.gan)}${esc(dm.element || "")}</b><span>${esc(dm.yin_yang || "")}${esc(dm.element || "")}</span></span>`);
  }
  if (dm.month_command) {
    dmItems.push(`<span class="dm-item"><span>月令</span><b>${esc(dm.month_command)}（${esc(dm.month_command_element || "")}）</b><span>日主${esc(dm.month_state_of_self || "")}</span></span>`);
  }
  if (dm.month_state && Object.keys(dm.month_state).length) {
    const ms = WX_ORDER.map((el) => `${el}${dm.month_state[el] || "—"}`).join(" ");
    dmItems.push(`<span class="dm-item"><span>五行旺衰</span><b>${esc(ms)}</b></span>`);
  }
  const roots = [];
  if ((dm.roots_same_element || []).length) roots.push(`比劫根 ${dm.roots_same_element.join("、")}`);
  if ((dm.roots_resource_element || []).length) roots.push(`印根 ${dm.roots_resource_element.join("、")}`);
  if (dm.gan) dmItems.push(`<span class="dm-item"><span>通根</span><b>${esc(roots.join(" · ") || "无")}</b></span>`);
  const stems = (dm.same_or_resource_other_stems || []).map((s) => `${s.position}${s.stem}（${s.element}）`).join("、");
  if (dm.gan) dmItems.push(`<span class="dm-item"><span>比劫 / 印透干</span><b>${esc(stems || "无")}</b></span>`);

  // 五行条形图（直接标数值 + 悬停提示 + 下方藏干明细表）
  const barsHtml = WX_ORDER.map((el, i) => {
    const n = values[i];
    const pct = maxCount > 0 ? Math.round((n / maxCount) * 100) : 0;
    const cls = EL_CLASS[el];
    return `<div class="wx-row" data-tip="${esc(el)}：${n}（仅计天干 + 地支本气，未含藏干；详见下方藏干明细）">
      <span class="wx-name el-${cls}">${el}</span>
      <div class="wx-track"><div class="wx-fill fill-${cls}" style="width:${pct}%"></div></div>
      <span class="wx-val">${n}</span>
    </div>`;
  }).join("");
  const barsLabel = `五行计数（天干与地支本气）：${WX_ORDER.map((el, i) => `${el} ${values[i]}`).join("、")}`;

  const hiddenRows = hidden.map((h) => {
    const c = EL_CLASS[h.element] || "";
    return `<tr><td>${esc(h.position)}</td><td class="${c ? "el-" + c : ""}">${esc(h.branch)}</td><td>${esc(h.stem)}</td><td class="${c ? "el-" + c : ""}">${esc(h.element)}</td><td>${esc(h.role)}</td></tr>`;
  }).join("");

  // 刑冲合会 / 空亡
  const pairs = [...(rel.branch_pairs || []), ...(rel.stem_pairs || [])];
  const pairChips = pairs.map((it) => {
    const chars = (it.chars || []).join("");
    const where = (it.pair || []).join(" ↔ ");
    const tip = it.note ? ` data-tip="${esc(it.note)}"` : "";
    return `<span class="chip chip-rel"${tip}><b>${esc(it.type || "关系")}</b>${esc(chars)}${where ? `<small>${esc(where)}</small>` : ""}</span>`;
  }).join("");
  const kwBranches = kw.branches || [];
  const kwHits = kw.hits || [];

  // 大运
  const curApprox = dayun.current_approx || {};
  const dayunSub = [
    dayun.direction || "",
    dayun.qiyun ? `${dayun.qiyun}起运` : "",
    curApprox.ganzhi ? `当前 ${curApprox.ganzhi}（${curApprox.ages || ""}）` : "",
  ].filter(Boolean).join(" · ");
  const dayunHtml = timeline.length
    ? `<div class="dayun-scroll" role="group" aria-label="大运列表">
        ${timeline.map((t, i) => {
          const selected = i === state.selectedDayun;
          const tip = [
            t.approx_range && t.approx_range !== "—" ? t.approx_range : "",
            t.is_current ? "当前大运" : "",
          ].filter(Boolean).join(" · ");
          return `<button type="button" class="dayun-item${t.is_current ? " is-current" : ""}${selected ? " is-selected" : ""}" data-dayun-index="${i}"${tip ? ` data-tip="${esc(tip)}"` : ""} aria-pressed="${selected}">
            <span class="dy-seq">${t.seq === "起运前" ? "起运前" : `第 ${esc(t.seq)} 步`}</span>
            <span class="dy-gz">${esc(t.ganzhi || "")}</span>
            <span class="dy-ages">${esc(t.ages || "")}</span>
            <span class="dy-years">${esc(t.approx_years && t.approx_years !== "—" ? t.approx_years : "—")}</span>
          </button>`;
        }).join("")}
      </div>
      <div class="dayun-detail" id="dayunDetail"></div>`
    : '<span class="empty-inline">脚本未给出大运时间线。</span>';

  return `<section class="card">
    <div class="sec-head">
      <div class="sec-head-left">
        <h3 class="sec-title">四柱八字</h3>
        <span class="sec-sub">${esc(bz.system || "")}</span>
      </div>
      <div class="action-bar">
        <button type="button" class="btn btn-sm" data-action="poster-local" data-type="bazi">八字命盘海报</button>
      </div>
    </div>
    <div class="pillars">${pillarHtml}</div>
    ${dmItems.length ? `<div class="dm-strip">${dmItems.join("")}</div>` : ""}
    ${dm.note ? `<p class="note-line">${esc(dm.note)}</p>` : ""}

    ${renderEnrichPanel(bz)}

    <div class="sub-grid">
      <div class="panel">
        <div class="panel-title">五行分布 <small>天干 + 地支本气计数</small></div>
        <div class="wx-bars" role="img" aria-label="${esc(barsLabel)}">${barsHtml}</div>
        <details class="fold" style="margin-top:10px;background:transparent">
          <summary>藏干明细（${hidden.length} 项）</summary>
          <table class="wx-table">
            <thead><tr><th>位置</th><th>地支</th><th>藏干</th><th>五行</th><th>角色</th></tr></thead>
            <tbody>${hiddenRows || '<tr><td colspan="5">—</td></tr>'}</tbody>
          </table>
        </details>
      </div>
      <div class="panel">
        <div class="panel-title">刑冲合会 <small>原局干支</small></div>
        <div class="chips">${pairChips || '<span class="empty-inline">未见刑冲合会</span>'}</div>
        <div class="panel-title" style="margin-top:12px">空亡 <small>日柱旬空</small></div>
        <div class="chips">
          ${kwBranches.map((b) => `<span class="chip chip-rel"><b>旬空</b>${esc(b)}</span>`).join("") || '<span class="empty-inline">—</span>'}
          ${kwHits.map((h) => `<span class="chip"><b>${esc(h)}</b>落空</span>`).join("")}
        </div>
        ${kwBranches.length && !kwHits.length ? '<p class="note-line">原局四柱地支未落旬空。</p>' : ""}
      </div>
    </div>

    <p class="note-line ss-under-note">${shensha.length
      ? `神煞共 ${shensha.length} 项，已按柱位分列于四柱下方；点击柱下神煞名，可查看精评 · 古诀 · 查法。`
      : "脚本未列出神煞。"}</p>

    <div class="panel" style="margin-top:14px">
      <div class="panel-title">大运 <small>${esc(dayunSub)}</small></div>
      ${dayunHtml}
      ${dayun.note ? `<p class="note-line">${esc(dayun.note)}</p>` : ""}
    </div>

    ${renderLiunian(bz)}
  </section>`;
}

function renderLiunian(bz) {
  const ln = bz.liunian;
  if (!ln) return "";
  const years = ln.all_years_to_analysis || [];
  const opts = [...years].reverse().map((y) => `<option value="${esc(y.year)}"${y.year === ln.analysis_year ? " selected" : ""}>${esc(y.year)} ${esc(y.ganzhi)}${y.year === ln.analysis_year ? "（分析年）" : ""}</option>`).join("");
  const chips = (items, key) => (items && items.length)
    ? items.map((r) => `<span class="chip chip-rel"><b>${esc(r.with || "")}</b>${esc(r[key] || "")}<small>${esc(r.relation || "")}</small></span>`).join("")
    : '<span class="empty-inline">无</span>';
  const dyRels = (ln.relations_with_current_dayun || []).length
    ? ln.relations_with_current_dayun.map((s) => `<span class="chip">${esc(s)}</span>`).join("")
    : '<span class="empty-inline">无</span>';

  return `<div class="liunian-box">
    <div class="ln-head">
      <div class="ln-year">${esc(ln.analysis_year)}<span class="gz">${esc(ln.ganzhi || "")}</span><small>流年 · 当前分析年</small></div>
      <label class="ln-picker">切换流年
        <select class="input" id="liunianSelect" aria-label="选择流年">${opts}</select>
      </label>
    </div>
    <div class="ln-rel">
      <div class="kv"><span>年支与四柱</span><b class="chips" style="min-width:0">${chips(ln.branch_relations_with_natal, "branch")}</b></div>
      <div class="kv"><span>年干与四柱</span><b class="chips" style="min-width:0">${chips(ln.stem_relations_with_natal, "stem")}</b></div>
      <div class="kv"><span>与当前大运</span><b class="chips" style="min-width:0">${dyRels}</b></div>
    </div>
    <p class="note-line">切换流年将以其年 12 月 31 日为分析日期重新排盘；可选年份截至上方「分析日期（流年）」所在年（当前 ${esc(ln.analysis_year)} 年）。</p>
  </div>`;
}

function updateDayunDetail() {
  const el = $("#dayunDetail");
  if (!el || !state.data) return;
  const timeline = (state.data.bazi && state.data.bazi.dayun && state.data.bazi.dayun.timeline) || [];
  const t = timeline[state.selectedDayun];
  if (!t) {
    el.innerHTML = "";
    return;
  }
  const gz = String(t.ganzhi || "");
  const gan = gz.slice(0, 1);
  const zhi = gz.slice(1, 2);
  const parts = [];
  parts.push(`干支 <b>${esc(gz)}</b>`);
  const ganEl = GAN_ELEMENT[gan] || "";
  const zhiEl = ZHI_ELEMENT[zhi] || "";
  if (ganEl || zhiEl) parts.push(`天干${esc(gan)}${esc(ganEl)} · 地支${esc(zhi)}${esc(zhiEl)}`);
  if (t.ages) parts.push(esc(t.ages));
  if (t.approx_years && t.approx_years !== "—") parts.push(`约 ${esc(t.approx_years)}`);
  if (t.approx_range && t.approx_range !== "—") parts.push(esc(t.approx_range));
  el.innerHTML = parts.join(" · ") + (t.is_current ? ' <span class="badge badge-ming">当前大运</span>' : "");
}

// ---------------------------------------------------------------------------
// 渲染：紫微斗数
// ---------------------------------------------------------------------------

const pad2 = (n) => String(n).padStart(2, "0");

function renderZiweiCard(data) {
  const zw = data.ziwei || {};
  const cur = zw.current || {};
  const mg = zw.ming_gong || {};
  const sg = zw.shen_gong || {};
  const ju = zw.wuxing_ju || {};
  const lunar = zw.lunar || {};
  const yb = zw.year_boundary || {};
  const layin = zw.laiyin_gong || {};
  const fly = zw.flying_sihua || {};
  const ruleLabel = yb.rule === "lunar" ? "正月初一分年" : "立春分年";
  const variantLabel = zw.sihua_variant === "standard" ? "standard（中州通用四化表）" : (zw.sihua_variant || "—");
  const kv = [
    ["紫微星位", `${zw.ziwei_position ? `${zw.ziwei_position.branch}宫 · ${zw.ziwei_position.palace}` : "—"}`],
    ["来因宫", layin.palace ? `${layin.palace}（${layin.ganzhi}）` : "—"],
    ["大限方向", zw.daxian_direction || "—"],
    ["分年", `${ruleLabel} · 年干支 ${yb.year_ganzhi || "—"}`],
    ["农历", `${lunar.lunar_year || "—"} 年${lunar.is_leap ? "闰" : ""}${lunar.lunar_month || "?"} 月 ${lunar.lunar_day || "?"} 日${lunar.is_leap ? `（闰月安星按 ${lunar.month_for_an} 月）` : ""}`],
    ["分析年虚岁", cur.nominal_age != null ? `${cur.nominal_age} 岁（分析年 ${cur.analysis_year || "—"}）` : "—"],
    ["四化表", variantLabel],
  ];

  return `<section class="card">
    <div class="sec-head">
      <div class="sec-head-left">
        <h3 class="sec-title">紫微斗数</h3>
        <span class="sec-sub">${esc(zw.system || "")}</span>
      </div>
      <div class="action-bar">
        <button type="button" class="btn btn-sm" data-action="poster-local" data-type="ziwei">紫微命盘海报</button>
      </div>
    </div>
    <div class="zw-toolbar">
      <div class="zw-toolbar-left">
        <span class="label" style="margin:0">四化层</span>
        <div class="seg" data-seg="zwLayer" role="group" aria-label="四化层">
          <button type="button" class="seg-btn is-active" data-value="birth" aria-pressed="true">生年四化</button>
          <button type="button" class="seg-btn" data-value="daxian" aria-pressed="false">大限四化</button>
          <button type="button" class="seg-btn" data-value="liunian" aria-pressed="false">流年四化</button>
        </div>
        <label class="check" style="margin:0"><input type="checkbox" id="zwMinorToggle"${state.showMinor ? " checked" : ""}> 显示杂曜</label>
      </div>
    </div>
    <div id="zwBody"></div>
    <details class="fold">
      <summary>紫微盘面口径</summary>
      <div class="fold-body">
        <div class="kv-grid">${kv.map(([k, v]) => `<div class="kv"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</div>
        ${zw.summary && zw.summary.note ? `<p class="note-line">${esc(zw.summary.note)}</p>` : ""}
        ${fly.rule ? `<p class="note-line"><b>飞化规则：</b>${esc(fly.rule)}</p>` : ""}
        ${fly.school_note ? `<p class="note-line">${esc(fly.school_note)}</p>` : ""}
      </div>
    </details>
  </section>`;
}

function buildHuaByStar(zw, layer) {
  const map = {};
  if (layer === "birth") {
    (zw.palaces || []).forEach((p) => (p.stars || []).forEach((s) => {
      if (s.sihua) map[s.name] = s.sihua;
    }));
    return map;
  }
  const src = layer === "daxian"
    ? (zw.current && zw.current.daxian_sihua)
    : (zw.current && zw.current.liunian && zw.current.liunian.sihua);
  SIHUA_ORDER.forEach((h) => {
    if (src && src[h] && src[h].star) map[src[h].star] = h;
  });
  return map;
}

function renderLayerBar(zw, cur, layer) {
  const palaces = zw.palaces || [];
  const yb = zw.year_boundary || {};
  const table = zw.sihua_table || {};
  const titleMap = { birth: "生年四化", daxian: "大限四化", liunian: "流年四化" };
  let meta = "";
  const legend = [];

  if (layer === "birth") {
    meta = `生年干 ${(yb.year_ganzhi || "").slice(0, 1) || "—"} · 表：${SIHUA_ORDER.map((h) => `${h} ${table[h] || "—"}`).join(" / ")}`;
    SIHUA_ORDER.forEach((h) => {
      const star = table[h];
      if (!star) return;
      let target = "";
      for (const p of palaces) {
        if ((p.stars || []).some((s) => s.name === star)) {
          target = `${p.name}（${p.branch}）`;
          break;
        }
      }
      legend.push(`<span class="lg-item"><span class="sihua sh-${h}">${h}</span>${esc(star)} → ${esc(target || "未在十二宫主星中定位")}</span>`);
    });
  } else if (layer === "daxian") {
    const dx = cur.current_daxian || {};
    const range = dx.range || [];
    meta = `${dx.palace || "—"}（${dx.ganzhi || "—"}）· ${range.length ? `${range[0]}–${range[1]} 岁` : "—"} · 宫干四化`;
    const src = cur.daxian_sihua || {};
    SIHUA_ORDER.forEach((h) => {
      const v = src[h];
      if (!v) return;
      legend.push(`<span class="lg-item"><span class="sihua sh-${h}">${h}</span>${esc(v.star)} → ${esc(v.palace || "")}（${esc(v.branch || "")}）</span>`);
    });
  } else {
    const ln = cur.liunian || {};
    meta = `${ln.year || "—"} ${ln.ganzhi || ""} 年 · 流年干支四化 · 流年命宫在${ln.minggong_branch || "—"}（${ln.minggong_palace || "—"}）`;
    const src = ln.sihua || {};
    SIHUA_ORDER.forEach((h) => {
      const v = src[h];
      if (!v) return;
      legend.push(`<span class="lg-item"><span class="sihua sh-${h}">${h}</span>${esc(v.star)} → ${esc(v.palace || "")}（${esc(v.branch || "")}）</span>`);
    });
  }

  return `<div style="display:flex;flex-wrap:wrap;align-items:center;gap:6px 14px;margin:2px 0 10px;font-size:12px;color:var(--ink-3)">
    <strong style="color:var(--ink);font-family:var(--font-serif);font-size:14px">${titleMap[layer]}</strong>
    <span>${esc(meta)}</span>
    <span class="zw-legend" style="margin:0">${legend.join("")}</span>
  </div>`;
}

function starHtml(s, hua) {
  let cls = "star";
  if (s.kind === "main") cls += " star-main";
  else if (s.kind === "lucky") cls += " star-lucky";
  else if (s.kind === "sha") cls += " star-sha";
  const br = s.brightness ? `<span class="star-br">${esc(s.brightness)}</span>` : "";
  const h = hua ? `<span class="sihua sh-${hua}">${hua}</span>` : "";
  return `<span class="${cls}">${esc(s.name)}${br}${h}</span>`;
}

function renderPalaceCell(p, zw, layer, huaByStar) {
  const stars = p.stars || [];
  const main = stars.filter((s) => s.kind === "main");
  const lucky = stars.filter((s) => s.kind === "lucky");
  const sha = stars.filter((s) => s.kind === "sha");
  const adj = stars.filter((s) => s.kind === "adjective");
  const huaOf = (s) => (layer === "birth" ? (s.sihua || "") : (huaByStar[s.name] || ""));
  const ln = (zw.current && zw.current.liunian) || {};
  const isLnMing = layer === "liunian" && ln.minggong_pos === p.pos;
  const pos = GRID_POS[p.pos] || [1, 1];
  const cls = ["palace"];
  if (p.is_ming) cls.push("is-ming");
  if (p.is_current_daxian) cls.push("is-current-daxian");
  if (isLnMing) cls.push("is-ln-ming");
  if (state.zwSelectedPos === p.pos) cls.push("is-selected");

  const mainHtml = main.length
    ? main.map((s) => starHtml(s, huaOf(s))).join("")
    : '<span class="star-empty">空宫</span>';
  const subHtml = (lucky.length || sha.length)
    ? `<div class="palace-sub">${lucky.map((s) => starHtml(s, huaOf(s))).join("")}${sha.map((s) => starHtml(s, huaOf(s))).join("")}</div>`
    : "";
  const minorHtml = adj.length
    ? (state.showMinor
      ? `<div class="palace-sub">${adj.map((s) => `<span class="star" style="font-size:10.5px;color:var(--ink-3)">${esc(s.name)}</span>`).join("")}</div>`
      : `<div class="palace-adj">${esc(adj.map((s) => s.name).join(" · "))}</div>`)
    : "";
  const flags = `${p.is_ming ? '<span class="badge badge-ming">命</span>' : ""}${p.is_body ? '<span class="badge badge-body">身</span>' : ""}`;

  return `<button type="button" class="${cls.join(" ")}" data-pos="${p.pos}" style="grid-row:${pos[0]};grid-column:${pos[1]}" aria-pressed="${state.zwSelectedPos === p.pos}" aria-label="${esc(p.name)} ${esc(p.ganzhi)}">
    <span class="palace-top">
      <span class="palace-name">${esc(p.name)}</span>
      <span class="palace-flags">${flags}</span>
    </span>
    <span class="palace-ganzhi">${esc(p.ganzhi)} · ${esc(p.branch)} · 大限 ${(p.daxian || []).join("–")}</span>
    <span class="palace-main">${mainHtml}</span>
    ${subHtml}
    ${minorHtml}
  </button>`;
}

function renderZwCenter(zw, cur) {
  const birth = zw.birth || {};
  const lunar = zw.lunar || {};
  const mg = zw.ming_gong || {};
  const sg = zw.shen_gong || {};
  const ju = zw.wuxing_ju || {};
  const yb = zw.year_boundary || {};
  const table = zw.sihua_table || {};
  const dx = cur.current_daxian || {};
  const ln = cur.liunian || {};
  const dxSihua = cur.daxian_sihua || {};
  const lnSihua = ln.sihua || {};
  const genderText = birth.gender === "male" ? "男" : birth.gender === "female" ? "女" : (birth.gender || "—");
  const hourText = birth.hour != null ? `${pad2(birth.hour)}:${pad2(birth.minute || 0)}` : "—";
  const ruleText = yb.rule === "lunar" ? "正月初一分年" : "立春分年";

  const kv1 = [
    ["阳历", `${birth.normalized_solar_date || "—"} ${hourText}（${genderText}）`],
    ["农历", `${lunar.lunar_year || "—"} 年${lunar.is_leap ? "闰" : ""}${lunar.lunar_month || "?"} 月 ${lunar.lunar_day || "?"} 日`],
    ["年干支", `${yb.year_ganzhi || "—"}（${ruleText}）`],
    ["命宫", `${mg.branch || "—"}宫 · ${mg.ganzhi || "—"}`],
    ["身宫", `${sg.palace || "—"} · ${sg.ganzhi || "—"}`],
    ["五行局", ju.name || "—"],
    ["命主 / 身主", `${zw.ming_zhu || "—"} / ${zw.shen_zhu || "—"}`],
  ];

  const huaLine = (label, get) => `<div class="zw-sihua-line"><span class="sh-label">${label}</span>${SIHUA_ORDER.map((h) => `<span class="sihua sh-${h}">${h}</span> ${esc(get(h))}`).join(" · ")}</div>`;
  const dxRange = dx.range || [];

  return `<div class="zw-center">
    <div class="zw-block">
      <div class="zw-block-title">命盘要览</div>
      ${kv1.map(([k, v]) => `<div class="zw-kv"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}
      <div class="zw-legend">
        <span class="lg-item"><span class="badge badge-ming">命</span>命宫</span>
        <span class="lg-item"><span class="badge badge-body">身</span>身宫</span>
        <span class="lg-item"><span aria-hidden="true" style="width:10px;height:10px;border-radius:50%;background:var(--gold);display:inline-block"></span>当前大限宫</span>
        <span class="lg-item"><span aria-hidden="true" style="width:10px;height:10px;border-radius:50%;background:var(--blue);display:inline-block"></span>流年命宫</span>
        ${SIHUA_ORDER.map((h) => `<span class="lg-item"><span class="lg-dot sh-${h}">${h}</span>化${h}</span>`).join("")}
      </div>
    </div>
    <div class="zw-block">
      <div class="zw-block-title">四化与行限</div>
      ${huaLine("生年", (h) => `${table[h] || "—"}`)}
      ${huaLine("大限", (h) => (dxSihua[h] ? `${dxSihua[h].star}（${dxSihua[h].palace}）` : "—"))}
      ${huaLine("流年", (h) => (lnSihua[h] ? `${lnSihua[h].star}（${lnSihua[h].palace}）` : "—"))}
      <div class="zw-kv" style="margin-top:4px"><span>大限</span><b>${esc(`${dx.palace || "—"}（${dx.ganzhi || "—"}）${dxRange.length ? ` ${dxRange[0]}–${dxRange[1]} 岁` : ""} · ${zw.daxian_direction || "—"}`)}</b></div>
      <div class="zw-kv"><span>流年</span><b>${esc(`${ln.year || "—"} ${ln.ganzhi || ""} · 命宫在${ln.minggong_branch || "—"}（${ln.minggong_palace || "—"}）`)}</b></div>
      <div class="zw-kv"><span>虚岁</span><b>${esc(cur.nominal_age != null ? `${cur.nominal_age} 岁（分析年 ${cur.analysis_year || "—"}）` : "—")}</b></div>
      <p class="pd-small" style="margin-top:4px">点击任一宫位查看星曜、大限小限与宫干飞化；切换上方「四化层」可看大限、流年四化落宫。</p>
    </div>
  </div>`;
}

function updateZiweiBody() {
  const host = $("#zwBody");
  if (!host || !state.data) return;
  const zw = state.data.ziwei;
  if (!zw) {
    host.innerHTML = "";
    return;
  }
  const cur = zw.current || {};
  const layer = ZW_LAYERS.includes(state.zwLayer) ? state.zwLayer : "birth";
  const huaByStar = buildHuaByStar(zw, layer);
  const cells = [...(zw.palaces || [])]
    .sort((a, b) => a.pos - b.pos)
    .map((p) => renderPalaceCell(p, zw, layer, huaByStar))
    .join("");
  const detail = state.zwSelectedPos !== null ? renderPalaceDetail(zw, state.zwSelectedPos, layer, huaByStar) : "";
  host.innerHTML = renderLayerBar(zw, cur, layer)
    + `<div class="zw-wrap"><div class="zw-grid">${cells}${renderZwCenter(zw, cur)}</div></div>`
    + detail
    + renderPatterns(zw);
}

function renderPalaceDetail(zw, pos, layer, huaByStar) {
  const palaces = zw.palaces || [];
  const p = palaces.find((x) => x.pos === pos);
  if (!p) return "";
  const ln = (zw.current && zw.current.liunian) || {};
  const stars = p.stars || [];
  const main = stars.filter((s) => s.kind === "main");
  const lucky = stars.filter((s) => s.kind === "lucky");
  const sha = stars.filter((s) => s.kind === "sha");
  const adj = stars.filter((s) => s.kind === "adjective");
  const huaOf = (s) => (layer === "birth" ? (s.sihua || "") : (huaByStar[s.name] || ""));
  const starBadge = (s, mainStyle) => {
    const hua = huaOf(s);
    const cls = mainStyle ? "star-main" : (s.kind === "lucky" ? "star-lucky" : s.kind === "sha" ? "star-sha" : "");
    return `<span class="pd-star"><span class="star ${cls}">${esc(s.name)}${s.brightness ? `<span class="star-br">${esc(s.brightness)}</span>` : ""}</span>${hua ? `<span class="sihua sh-${hua}">${hua}</span>` : ""}</span>`;
  };
  const group = (title, inner) => `<div class="pd-group"><h4>${esc(title)}</h4>${inner}</div>`;

  const flags = [];
  if (p.is_ming) flags.push('<span class="badge badge-ming">命宫</span>');
  if (p.is_body) flags.push('<span class="badge badge-body">身宫</span>');
  if (p.is_current_daxian) flags.push('<span class="badge badge-ming">当前大限</span>');
  if (layer === "liunian" && ln.minggong_pos === p.pos) flags.push('<span class="badge badge-ln">流年命宫</span>');

  const mainHtml = main.length
    ? `<div class="pd-stars">${main.map((s) => starBadge(s, true)).join("")}</div>`
    : '<span class="star-empty">空宫（借对宫主星参看）</span>';
  const luckySha = [...lucky, ...sha];
  const luckyShaHtml = luckySha.length
    ? `<div class="pd-stars">${lucky.map((s) => starBadge(s, false)).join("")}${sha.map((s) => starBadge(s, false)).join("")}</div>`
    : '<span class="pd-small">无</span>';
  const adjHtml = adj.length
    ? `<div class="pd-stars">${adj.map((s) => `<span class="pd-star" style="font-size:12px;color:var(--ink-2)">${esc(s.name)}</span>`).join("")}</div>`
    : '<span class="pd-small">无</span>';

  const order = [pos, (pos + 4) % 12, (pos + 8) % 12, (pos + 6) % 12];
  const orderNames = ["本宫", "三合", "三合", "对宫"];
  const sfChips = order.map((op, i) => {
    const q = palaces.find((x) => x.pos === op);
    if (!q) return "";
    const qMain = (q.stars || []).filter((s) => s.kind === "main").map((s) => s.name).join("、") || "空宫";
    return `<span class="chip chip-rel"><b>${esc(q.name)}</b>${esc(qMain)}<small>${esc(orderNames[i])} · ${esc(q.ganzhi)}</small></span>`;
  }).join("");

  const dx = p.daxian || [];
  const params = [
    ["大限", `${dx.join("–")} 岁${p.daxian_order != null ? `（第 ${p.daxian_order} 限）` : ""}`],
    ["小限（虚岁）", (p.xiaoxian_ages || []).join("、") || "—"],
    ["宫干", p.stem || "—"],
    ["对宫", (() => { const q = palaces.find((x) => x.pos === (pos + 6) % 12); return q ? `${q.name}（${q.ganzhi}）` : "—"; })()],
  ];

  const fly = p.flying_sihua || {};
  const flyHtml = SIHUA_ORDER.map((h) => {
    const v = fly[h];
    if (!v) return "";
    return `<div class="pd-fly-item"><span class="sihua sh-${h}">${h}</span>${esc(v.star)}<span class="arrow">→</span>${esc(v.palace || "")}（${esc(v.branch || "")}）${v.is_self ? '<span class="mini-hint is-self">自化</span>' : ""}${v.in_ming_sanfang ? '<span class="mini-hint">入命三方</span>' : ""}</div>`;
  }).join("");
  const selfDetail = p.self_sihua_detail || [];
  const selfHtml = selfDetail.length
    ? selfDetail.map((d) => `<div class="pd-fly-item"><span class="sihua sh-${d.sihua}">${d.sihua}</span>${esc(d.star)}<span class="mini-hint is-self">自化 · ${esc(d.ganzhi || "")}干</span></div>`).join("")
    : '<span class="pd-small">本宫无自化</span>';

  return `<div class="palace-detail">
    <div class="pd-head">
      <div class="pd-title">${esc(p.name)}<span class="pd-gz">${esc(p.ganzhi)} · ${esc(p.branch)}宫</span>${flags.join("")}</div>
      <button type="button" class="btn btn-sm btn-ghost" data-action="zw-close-detail">收起</button>
    </div>
    <div class="pd-body">
      ${group("主星", mainHtml)}
      ${group("吉辅 / 煞曜", luckyShaHtml)}
      ${group(`杂曜（${adj.length}）`, adjHtml)}
      ${group("宫位参数", `<div class="zw-kv" style="display:grid;gap:3px">${params.map(([k, v]) => `<div class="zw-kv"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</div><h4 style="margin-top:8px">三方四正</h4><div class="chips">${sfChips}</div>`)}
      ${group(`宫干飞化（${p.stem || "—"}干）`, `<div class="pd-fly">${flyHtml || '<span class="pd-small">无</span>'}</div>`)}
      ${group("自化", `<div class="pd-fly">${selfHtml}</div>`)}
    </div>
  </div>`;
}
function renderPatterns(zw) {
  const list = zw.patterns || [];
  if (!list.length) return "";
  return `<div class="pattern-grid">${list.map((pt) => `<div class="pattern">
    <div class="pattern-head"><span class="pattern-name">${esc(pt.name || "")}</span><span class="pattern-status">${esc(pt.status || "结构事实")}</span></div>
    ${(pt.evidence || []).length ? `<ul class="pattern-ev">${pt.evidence.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : ""}
    ${pt.note ? `<p class="pattern-note">${esc(pt.note)}</p>` : ""}
  </div>`).join("")}</div>`;
}

// ---------------------------------------------------------------------------
// 渲染：综合印证 · 盘面速览（只并列两侧脚本事实，不写断语）
// ---------------------------------------------------------------------------

function baziShishenLabels(bz) {
  const pillars = bz.pillars || {};
  const out = [];
  PILLAR_DEFS.forEach(([key, label]) => {
    const p = pillars[key] || {};
    const s = String(p.shishen || "").trim();
    if (s && s !== "日主") out.push({ label: s, where: label });
  });
  return out;
}

/** 从 enrich.wuxing_stats.shishen_groups 里按组名正则取命中元素（无 enrich 时回退到四柱天干十神） */
function shishenGroupHits(bz, re) {
  const en = bz.enrich && bz.enrich.available !== false ? bz.enrich : null;
  const groups = (en && en.wuxing_stats && en.wuxing_stats.shishen_groups) || {};
  const hits = WX_ORDER.map((el) => {
    const g = groups[el];
    if (!g) return null;
    const group = String(g.group || "");
    const count = Number(g.count || 0);
    return group && re.test(group) ? { el, group, count } : null;
  }).filter((x) => x && x.count > 0);
  if (hits.length) return hits.map((x) => `${x.el}·${x.group}${fmtNum(x.count)}`);
  return baziShishenLabels(bz).filter((x) => re.test(x.label)).map((x) => `${x.where} ${x.label}`);
}

function ziweiPalaceOf(zw, name) {
  const palaces = zw.palaces || [];
  return palaces.find((p) => String(p.name || "").includes(name)) || null;
}

function ziweiPalaceFact(zw, name) {
  const p = ziweiPalaceOf(zw, name);
  if (!p) return [];
  const stars = p.stars || [];
  const mains = stars.filter((s) => s.kind === "main").map((s) => s.name);
  const hua = stars.filter((s) => s.sihua).map((s) => `${s.name}化${s.sihua}`);
  const out = [`${p.name || name + "宫"} ${mains.length ? mains.join("、") : "空宫"}`];
  if (hua.length) out.push(`生年${hua.join("、")}`);
  return out;
}

function ziweiSihuaTarget(zw, h) {
  const star = (zw.sihua_table || {})[h];
  if (!star) return "";
  for (const p of zw.palaces || []) {
    if ((p.stars || []).some((s) => s.name === star)) return `${h} ${star}→${p.name}`;
  }
  return `${h} ${star}`;
}

function zongheChips(items) {
  const list = (items || []).filter((s) => s && String(s).trim());
  if (!list.length) return '<span class="empty-inline">—</span>';
  return `<div class="chips">${list.map((s) => `<span class="chip chip-rel">${esc(s)}</span>`).join("")}</div>`;
}

function renderZongheCard(data) {
  const bz = data.bazi || {};
  const zw = data.ziwei || {};
  const dm = bz.day_master || {};
  const input = bz.input || {};
  const pillars = bz.pillars || {};
  const en = bz.enrich && bz.enrich.available !== false ? bz.enrich : null;
  const enStats = (en && en.wuxing_stats) || {};
  const vis = (bz.wuxing && bz.wuxing.visible_counts) || {};

  // 当前大运
  const timeline = (bz.dayun && bz.dayun.timeline) || [];
  const curDn = timeline.find((t) => t.is_current) || (bz.dayun && bz.dayun.current_approx) || {};

  // 最旺 / 缺失五行：优先 enrich.wuxing_stats，缺失时退回脚本的 visible_counts
  const missing = Array.isArray(enStats.missing)
    ? enStats.missing
    : WX_ORDER.filter((el) => Number(vis[el] || 0) === 0);
  let strongest = Array.isArray(enStats.strongest) ? enStats.strongest : [];
  if (!strongest.length) {
    const max = Math.max(0, ...WX_ORDER.map((el) => Number(vis[el] || 0)));
    strongest = max > 0 ? WX_ORDER.filter((el) => Number(vis[el] || 0) === max) : [];
  }

  // 八字侧轴
  const gejuText = (en && en.geju && en.geju.primary) || "—";
  const ws = (en && en.wangshuai) || {};
  const wsScore = ws.score !== null && ws.score !== undefined && ws.score !== "" && Number.isFinite(Number(ws.score))
    ? fmtScore(ws.score)
    : "";
  const wsText = ws.verdict ? `${ws.verdict}${wsScore ? `（${wsScore}）` : ""}` : "—";
  const tiaohouText = (en && Array.isArray(en.tiaohou) && en.tiaohou.length) ? en.tiaohou.join("、") : "—";
  const baziRows = [
    ["日主", `${dm.gan || "—"}${dm.element || ""}${dm.yin_yang ? `（${dm.yin_yang}${dm.element || ""}）` : ""}`],
    ["格局", gejuText],
    ["旺衰", wsText],
    ["调候", tiaohouText],
    ["最旺 / 缺失五行", `${strongest.length ? strongest.join("、") : "—"} / ${missing.length ? missing.join("、") : "无"}`],
    ["当前大运", curDn.ganzhi ? `${curDn.ganzhi}${curDn.ages ? `（${curDn.ages}）` : ""}` : "—"],
  ];

  // 紫微侧轴
  const mg = zw.ming_gong || {};
  const sg = zw.shen_gong || {};
  const ju = zw.wuxing_ju || {};
  const zwCur = zw.current || {};
  const dx = zwCur.current_daxian || {};
  const dxRange = Array.isArray(dx.range) ? dx.range : [];
  const mingPalace = (zw.palaces || []).find((p) => p.is_ming) || ziweiPalaceOf(zw, "命");
  const mingMains = mingPalace
    ? (mingPalace.stars || []).filter((s) => s.kind === "main").map((s) => s.name)
    : [];
  const table = zw.sihua_table || {};
  const sihuaText = SIHUA_ORDER.map((h) => `${h} ${table[h] || "—"}`).join(" · ");
  const zwRows = [
    ["命宫", `${mg.branch || "—"}宫${mg.ganzhi ? ` ${mg.ganzhi}` : ""} · 主星 ${mingMains.length ? mingMains.join("、") : (mingPalace ? "空宫" : "—")}`],
    ["身宫", sg.palace ? `${sg.palace}${sg.ganzhi ? `（${sg.ganzhi}）` : ""}` : (sg.ganzhi || "—")],
    ["生年四化", sihuaText],
    ["当前大限", dx.palace ? `${dx.palace}${dx.ganzhi ? `（${dx.ganzhi}）` : ""}${dxRange.length ? ` · ${dxRange[0]}–${dxRange[1]} 岁` : ""}` : "—"],
    ["五行局", ju.name || "—"],
  ];

  // 六维对照：只列两侧盘面依据
  const sex = String(input.sex || "");
  const dayP = pillars.day || {};
  const hourP = pillars.hour || {};
  const gzOf = (p) => `${p.gan || ""}${p.zhi || ""}`;

  const baziCareer = [];
  if (pillars.month && pillars.month.shishen && pillars.month.shishen !== "日主") baziCareer.push(`月柱 ${pillars.month.shishen}`);
  shishenGroupHits(bz, /官|杀|煞|印/).slice(0, 4).forEach((s) => baziCareer.push(s));

  const baziWealth = shishenGroupHits(bz, /财/).slice(0, 4);

  const baziLove = [];
  if (dayP.zhi) baziLove.push(`日支 ${dayP.zhi}${dayP.canggan ? `（藏 ${dayP.canggan}）` : ""}`);
  shishenGroupHits(bz, sex === "女" ? /官|杀|煞/ : /财/).slice(0, 3).forEach((s) => baziLove.push(s));

  const baziChild = [];
  if (hourP.gan || hourP.zhi) baziChild.push(`时柱 ${gzOf(hourP)}${hourP.shishen ? ` · ${hourP.shishen}` : ""}`);
  shishenGroupHits(bz, sex === "女" ? /官|杀|煞/ : /食|伤/).slice(0, 3).forEach((s) => baziChild.push(s));

  const baziKin = [];
  if (pillars.year && pillars.year.shishen && pillars.year.shishen !== "日主") baziKin.push(`年柱 ${pillars.year.shishen}`);
  if (pillars.month && pillars.month.shishen && pillars.month.shishen !== "日主") baziKin.push(`月柱 ${pillars.month.shishen}`);
  shishenGroupHits(bz, /印|比|劫/).slice(0, 3).forEach((s) => baziKin.push(s));

  const baziHealth = [];
  if (missing.length) baziHealth.push(`五行缺失 ${missing.join("、")}`);
  if (strongest.length) baziHealth.push(`最旺 ${strongest.join("、")}`);
  if (en && en.wuxing_wangxiang && Object.keys(en.wuxing_wangxiang).length) {
    baziHealth.push(`旺相休囚死 ${WX_ORDER.map((el) => `${el}${en.wuxing_wangxiang[el] || "—"}`).join(" ")}`);
  }

  const wealthSihua = ziweiSihuaTarget(zw, "禄");
  const dims = [
    ["事业", baziCareer, ziweiPalaceFact(zw, "官禄")],
    ["财运", baziWealth, [...ziweiPalaceFact(zw, "财帛"), wealthSihua]],
    ["婚恋", baziLove, ziweiPalaceFact(zw, "夫妻")],
    ["子女", baziChild, ziweiPalaceFact(zw, "子女")],
    ["六亲", baziKin, [...ziweiPalaceFact(zw, "父母"), ...ziweiPalaceFact(zw, "兄弟")]],
    ["健康", baziHealth, ziweiPalaceFact(zw, "疾厄")],
  ];

  return `<section class="card zonghe-card">
    <div class="sec-head">
      <div class="sec-head-left">
        <h3 class="sec-title">综合印证 · 盘面速览</h3>
        <span class="sec-sub">八字侧与紫微侧脚本事实并列 · 不作断语</span>
      </div>
    </div>

    <div class="zonghe-grid">
      <section class="zonghe-axis" aria-label="八字侧盘面事实">
        <div class="zonghe-axis-label"><span class="axis-seal" aria-hidden="true">八</span>八字侧<small>四柱盘面事实</small></div>
        ${baziRows.map(([k, v]) => `<div class="enrich-kv"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}
      </section>
      <section class="zonghe-axis" aria-label="紫微侧盘面事实">
        <div class="zonghe-axis-label"><span class="axis-seal" aria-hidden="true">紫</span>紫微侧<small>十二宫盘面事实</small></div>
        ${zwRows.map(([k, v]) => `<div class="enrich-kv"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}
      </section>
    </div>

    <div class="zonghe-table-wrap">
      <table class="zonghe-table">
        <thead><tr><th scope="col">维度</th><th scope="col">八字盘面依据</th><th scope="col">紫微盘面依据</th></tr></thead>
        <tbody>
          ${dims.map(([dim, bList, zList]) => `<tr>
            <th scope="row">${esc(dim)}</th>
            <td>${zongheChips(bList)}</td>
            <td>${zongheChips(zList)}</td>
          </tr>`).join("")}
        </tbody>
      </table>
    </div>

    <div class="zonghe-actions">
      <div class="action-bar">
        <button type="button" class="btn btn-sm btn-primary" data-action="poster-local" data-type="zonghe">综合印证海报</button>
      </div>
      <p class="mini-hint">AI「综合印证」解读与「综合印证海报（JSON）」在下方 AI 卡片中生成；本卡片只并列脚本盘面事实，不写吉凶断语。</p>
    </div>
  </section>`;
}

// ---------------------------------------------------------------------------
// 询问者对话模式：多步问答 + 纯文字摘要
// ---------------------------------------------------------------------------

function initQuerentPanel() {
  const panel = $("#querentPanel");
  if (!panel) return;

  panel.addEventListener("click", (e) => {
    const t = e.target instanceof Element ? e.target : null;
    if (!t) return;
    const cal = t.closest("[data-q-cal]");
    if (cal) {
      onQuerentChooseCal(cal.dataset.qCal);
      return;
    }
    const tm = t.closest("[data-q-timemode]");
    if (tm) {
      onQuerentChooseTimeMode(tm.dataset.qTimemode);
      return;
    }
    const sx = t.closest("[data-q-sex]");
    if (sx) {
      onQuerentChooseSex(sx.dataset.qSex);
      return;
    }
    const act = t.closest("[data-q-act]");
    if (act) onQuerentAction(act.dataset.qAct);
  });

  panel.addEventListener("input", (e) => {
    const id = e.target && e.target.id;
    if (id === "qQuestion" || id === "qDate" || id === "qPlace" || id === "qHour") readQuerentControls();
  });
  panel.addEventListener("change", (e) => {
    const id = e.target && e.target.id;
    if (id === "qLeap" || id === "qShichen") readQuerentControls();
  });
  panel.addEventListener("keydown", (e) => {
    const t = e.target;
    if (!(t instanceof HTMLElement) || e.key !== "Enter") return;
    if (t.tagName === "TEXTAREA") {
      if (e.ctrlKey || e.metaKey) {
        e.preventDefault();
        readQuerentControls();
        onQuerentAnswerQuestion(false);
      }
      return;
    }
    if (t.tagName === "INPUT" || t.tagName === "SELECT") {
      if (t.id === "qDate" || t.id === "qPlace" || t.id === "qHour") {
        e.preventDefault();
        readQuerentControls();
        if (t.id === "qDate") onQuerentAnswerDate();
        else if (t.id === "qPlace") onQuerentAnswerPlace(false);
        else onQuerentAnswerTime();
      }
    }
  });
}

function readQuerentControls() {
  const q = state.querent;
  if (!q || q.completed) return;
  const a = q.answers;
  const qt = $("#qQuestion");
  if (qt) a.question = qt.value.slice(0, 500);
  const dt = $("#qDate");
  if (dt) a.date = dt.value.trim();
  const lp = $("#qLeap");
  if (lp) a.leap = !!lp.checked;
  const hr = $("#qHour");
  if (hr) a.hour = hr.value ? hr.value.slice(0, 5) : "";
  const sc = $("#qShichen");
  if (sc) a.shichen = sc.value || "午";
  const pl = $("#qPlace");
  if (pl) a.place = pl.value.trim().slice(0, 40);
}

function qQuestionText(step, a) {
  switch (step) {
    case 0: return "你想先聊点什么事？";
    case 1: return "出生日期是按哪种历法记的？";
    case 2: return a.calendar === "lunar" ? "你的出生日期是？（农历）" : "你的出生日期是？（阳历）";
    case 3: return "你大概是什么时辰出生的？";
    case 4: return "性别是？";
    case 5: return "出生地在哪？";
    default: return "";
  }
}

function qCommit(step, answerText) {
  const q = state.querent;
  if (!q) return;
  q.log = q.log.filter((x) => x.step !== step);
  q.log.push({ step, q: qQuestionText(step, q.answers), a: answerText });
  q.log.sort((x, y) => x.step - y.step);
  q.step = Math.min(6, step + 1);
  q.error = "";
  q.completed = false;
  renderQuerentPanel({ focus: true });
}

function qGoBack() {
  const q = state.querent;
  if (!q || q.step <= 0) return;
  readQuerentControls();
  q.step -= 1;
  q.log = q.log.filter((x) => x.step < q.step);
  q.error = "";
  q.completed = false;
  renderQuerentPanel({ focus: true });
}

function qStepHtml(step, a) {
  if (step === 0) {
    return `<div class="q-question">你想先聊点什么事？<span class="q-opt">选填</span></div>
      <p class="q-help">可以写一件最近在意的事，比如工作、学业、关系或某个选择；不写也行。这段文字只在本页记录，不参与排盘，也不会被用来生成断语。</p>
      <textarea class="input q-textarea" id="qQuestion" rows="3" maxlength="500" placeholder="比如：最近在考虑要不要换工作…">${esc(a.question || "")}</textarea>
      <div class="q-actions">
        <button type="button" class="btn btn-primary" data-q-act="answer-question">继续</button>
        <button type="button" class="btn btn-ghost" data-q-act="skip-question">跳过</button>
      </div>`;
  }
  if (step === 1) {
    const opt = (val, label, desc) => `<button type="button" class="q-choice${a.calendar === val ? " is-active" : ""}" data-q-cal="${val}" aria-pressed="${a.calendar === val}"><b>${label}</b><span>${desc}</span></button>`;
    return `<div class="q-question">出生日期是按哪种历法记的？</div>
      <p class="q-help">很多人只记得农历生日（家里常说的「几月初几」）；不确定就选阳历，身份证上的日期通常是阳历。</p>
      <div class="q-choices">
        ${opt("solar", "阳历", "公历日期，如 1990-05-15")}
        ${opt("lunar", "农历", "阴历日期，如 1990-04-21")}
      </div>
      <div class="q-actions">
        <button type="button" class="btn btn-ghost" data-q-act="back">上一步</button>
      </div>`;
  }
  if (step === 2) {
    const isLunar = a.calendar === "lunar";
    return `<div class="q-question">你的出生日期是？</div>
      <p class="q-help">${isLunar ? "请填农历的年-月-日（如 1990-04-21 表示农历 1990 年四月廿一）。" : "请填公历的年-月-日（如 1990-05-15）。"}</p>
      <input class="input" type="${isLunar ? "text" : "date"}" id="qDate" value="${esc(a.date || "")}"${isLunar ? ' placeholder="如 1990-04-21" inputmode="numeric" maxlength="10" autocomplete="off"' : ""}>
      ${isLunar ? `<label class="check"><input type="checkbox" id="qLeap"${a.leap ? " checked" : ""}> 这个月是农历闰月</label>` : ""}
      <div class="q-actions">
        <button type="button" class="btn btn-ghost" data-q-act="back">上一步</button>
        <button type="button" class="btn btn-primary" data-q-act="answer-date">继续</button>
      </div>`;
  }
  if (step === 3) {
    const mode = a.timeMode === "shichen" ? "shichen" : "hour";
    const shiOpts = SHICHEN.map(([v, label]) => `<option value="${v}"${v === a.shichen ? " selected" : ""}>${esc(label)}</option>`).join("");
    return `<div class="q-question">你大概是什么时辰出生的？</div>
      <p class="q-help">如果只记得大概时段或不记得具体分钟，可以只选时辰；完全不知道也可以先选午时，之后再改。</p>
      <div class="q-choices q-choices-inline">
        <button type="button" class="q-choice${mode === "hour" ? " is-active" : ""}" data-q-timemode="hour" aria-pressed="${mode === "hour"}"><b>记得钟点</b><span>精确到分</span></button>
        <button type="button" class="q-choice${mode === "shichen" ? " is-active" : ""}" data-q-timemode="shichen" aria-pressed="${mode === "shichen"}"><b>只知时辰</b><span>十二时辰选一个</span></button>
      </div>
      <div class="field"${mode === "hour" ? "" : " hidden"}>
        <label class="label" for="qHour">大概几点</label>
        <input class="input" type="time" id="qHour" value="${esc(a.hour || "12:00")}">
      </div>
      <div class="field"${mode === "shichen" ? "" : " hidden"}>
        <label class="label" for="qShichen">或选一个时辰</label>
        <select class="input" id="qShichen">${shiOpts}</select>
      </div>
      <div class="q-actions">
        <button type="button" class="btn btn-ghost" data-q-act="back">上一步</button>
        <button type="button" class="btn btn-primary" data-q-act="answer-time">继续</button>
      </div>`;
  }
  if (step === 4) {
    return `<div class="q-question">性别是？</div>
      <p class="q-help">排盘计算大运顺逆与部分规则时需要用到。</p>
      <div class="q-choices q-choices-inline">
        <button type="button" class="q-choice${a.sex === "男" ? " is-active" : ""}" data-q-sex="男" aria-pressed="${a.sex === "男"}"><b>男</b></button>
        <button type="button" class="q-choice${a.sex === "女" ? " is-active" : ""}" data-q-sex="女" aria-pressed="${a.sex === "女"}"><b>女</b></button>
      </div>
      <div class="q-actions">
        <button type="button" class="btn btn-ghost" data-q-act="back">上一步</button>
      </div>`;
  }
  if (step === 5) {
    return `<div class="q-question">出生地在哪？<span class="q-opt">选填</span></div>
      <p class="q-help">只用来提示时辰边界（比如接近时辰交界），可以只写城市；不填也没关系。</p>
      <input class="input" type="text" id="qPlace" maxlength="40" value="${esc(a.place || "")}" placeholder="如：北京" autocomplete="off">
      <div class="q-actions">
        <button type="button" class="btn btn-ghost" data-q-act="back">上一步</button>
        <button type="button" class="btn btn-ghost" data-q-act="skip-place">跳过</button>
        <button type="button" class="btn btn-primary" data-q-act="answer-place">继续</button>
      </div>`;
  }
  const rows = [
    ["所问事项", a.question && a.question.trim() ? a.question.trim() : "（未填）"],
    ["历法", a.calendar === "lunar" ? "农历" : "阳历"],
    ["出生日期", `${a.calendar === "lunar" ? "农历" : "阳历"} ${a.date || "（未填）"}${a.calendar === "lunar" && a.leap ? "（闰月）" : ""}`],
    ["出生时间", a.timeMode === "shichen" ? `${a.shichen}时（只知时辰）` : (a.hour || "（未填）")],
    ["性别", a.sex || "（未填）"],
    ["出生地", a.place || "（未填）"],
    ["分析日期", todayStr()],
  ];
  return `<div class="q-question">确认一下这些信息</div>
    <p class="q-help">确认无误后就调用本机脚本排盘。询问者模式只展示纯文字事实摘要，不会自动写断语（想要 AI 解读，可切换到全局模式后使用「AI 解读」）；排完后仍可回来修改。</p>
    <div class="q-summary">${rows.map(([k, v]) => `<div class="q-sum"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</div>
    <div class="q-actions">
      <button type="button" class="btn btn-ghost" data-q-act="back">上一步</button>
      <button type="button" class="btn btn-primary" data-q-act="submit" id="querentSubmit">开始排盘</button>
    </div>
    <p class="hint">这里只显示纯文字摘要，不显示技术盘面。想进全局模式（完整盘面与工具）需点右上角切换并输入密码。</p>`;
}

function renderQuerentDone() {
  const q = state.querent;
  const a = q ? q.answers : {};
  return `<div class="q-done">
    <p class="q-done-title">已经按你的回答排好盘了</p>
    <p class="q-help">右侧是这张盘的纯文字事实摘要和七个辅助信息格子。询问者模式不接入 AI，不会自动给出吉凶结论、用神喜忌或行动建议；想要 AI 解读，可切换到全局模式。</p>
    <div class="q-actions">
      <button type="button" class="btn btn-ghost" data-q-act="back-edit">修改信息</button>
      <button type="button" class="btn btn-ghost" data-q-act="restart">重新开始</button>
      <button type="button" class="btn" data-q-act="open-global">切换到全局模式（需密码）</button>
    </div>
    <p class="hint">切换模式只换展示方式，不会重新排盘或改写已排出的盘。当前：${esc(a.calendar === "lunar" ? "农历" : "阳历")} · ${esc(a.sex || "—")}。</p>
  </div>`;
}

function renderQuerentPanel({ focus = false } = {}) {
  const logEl = $("#qLog");
  const stepEl = $("#qStep");
  const errEl = $("#qErr");
  const q = state.querent;
  if (!logEl || !stepEl || !q) return;

  logEl.innerHTML = q.log.map((m) => `<div class="q-msg is-bot"><span class="q-who">问</span><span class="q-msg-text">${esc(m.q)}</span></div>
    <div class="q-msg is-user"><span class="q-who">你</span><span class="q-msg-text">${esc(m.a)}</span></div>`).join("");

  if (q.completed) {
    stepEl.innerHTML = renderQuerentDone();
    if (errEl) hideError(errEl);
  } else {
    // 右侧这张盘来自全局模式表单时，明确告诉用户左侧是新一轮问答
    const note = state.chartSource === "global" && state.data
      ? `<p class="q-source-note">右侧当前展示的是全局模式表单排出的那张盘；左侧是新一轮询问者问答。答完并点「开始排盘」后会重新调用脚本排盘，替换右侧结果。</p>`
      : "";
    stepEl.innerHTML = note + qStepHtml(q.step, q.answers);
    if (errEl) {
      if (q.error) showError(errEl, q.error);
      else hideError(errEl);
    }
  }
  logEl.scrollTop = logEl.scrollHeight;

  if (focus) {
    const inp = stepEl.querySelector("textarea, input:not([type=hidden]), select");
    const target = inp || stepEl.querySelector(".btn-primary") || stepEl.querySelector("button");
    if (target && typeof target.focus === "function") {
      try {
        target.focus({ preventScroll: true });
      } catch (_) {
        target.focus();
      }
    }
  }
}

function validateQuerentDate(a) {
  const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
  if (!DATE_RE.test(a.date)) {
    return a.calendar === "lunar" ? "请按 年-月-日 填写农历日期，例如 1990-04-21" : "请选择或填写出生日期（年-月-日）";
  }
  const [y, m, d] = a.date.split("-").map(Number);
  if (y < 1500 || y > 2500) return "出生年份需在 1500–2500 之间（技能查表范围）";
  if (a.calendar === "solar") {
    const dt = new Date(y, m - 1, d);
    if (dt.getFullYear() !== y || dt.getMonth() !== m - 1 || dt.getDate() !== d) return "这不是一个有效的阳历日期，请检查年月日。";
  } else if (m < 1 || m > 12 || d < 1 || d > 30) {
    return "农历日期请按 年-月-日 填写，月 1–12、日 1–30。";
  }
  return "";
}

function onQuerentChooseCal(cal) {
  if (cal !== "solar" && cal !== "lunar") return;
  readQuerentControls();
  const q = state.querent;
  const a = q.answers;
  if (a.calendar !== cal) {
    a.calendar = cal;
    a.date = "";
    a.leap = false;
  }
  q.error = "";
  qCommit(1, cal === "lunar" ? "农历" : "阳历");
}

function onQuerentChooseTimeMode(mode) {
  if (mode !== "hour" && mode !== "shichen") return;
  readQuerentControls();
  const q = state.querent;
  const a = q.answers;
  if (mode === "hour" && !a.hour) a.hour = "12:00";
  if (mode === "shichen" && !a.shichen) a.shichen = "午";
  a.timeMode = mode;
  q.error = "";
  renderQuerentPanel({ focus: true });
}

function onQuerentChooseSex(sex) {
  if (sex !== "男" && sex !== "女") return;
  readQuerentControls();
  state.querent.answers.sex = sex;
  qCommit(4, sex);
}

function onQuerentAnswerQuestion(skip) {
  readQuerentControls();
  const q = state.querent;
  const a = q.answers;
  if (skip) a.question = "";
  const text = (a.question || "").trim();
  qCommit(0, text ? text : "未填写");
}

function onQuerentAnswerDate() {
  readQuerentControls();
  const q = state.querent;
  const a = q.answers;
  const msg = validateQuerentDate(a);
  if (msg) {
    q.error = msg;
    renderQuerentPanel();
    return;
  }
  q.error = "";
  qCommit(2, a.calendar === "lunar" ? `农历 ${a.date}${a.leap ? "（闰月）" : ""}` : `阳历 ${a.date}`);
}

function onQuerentAnswerTime() {
  readQuerentControls();
  const q = state.querent;
  const a = q.answers;
  if (a.timeMode === "shichen") {
    if (!a.shichen) {
      q.error = "请选择一个时辰。";
      renderQuerentPanel();
      return;
    }
    q.error = "";
    qCommit(3, `只知时辰 · ${a.shichen}时`);
    return;
  }
  if (!/^\d{2}:\d{2}$/.test(a.hour || "")) {
    q.error = "请填写出生钟点，或改为「只知时辰」。";
    renderQuerentPanel();
    return;
  }
  q.error = "";
  qCommit(3, a.hour);
}

function onQuerentAnswerPlace(skip) {
  readQuerentControls();
  const a = state.querent.answers;
  if (skip) a.place = "";
  qCommit(5, a.place || "未填写");
}

function qEdit() {
  const q = state.querent;
  if (!q) return;
  q.completed = false;
  q.step = 6;
  q.error = "";
  renderQuerentPanel({ focus: true });
}

function qRestart() {
  state.querent = makeQuerentState();
  state.data = null;
  state.payload = null;
  state.chartSource = null;
  renderChart();
  renderQuerentPanel({ focus: true });
}

function buildQuerentPayload(a) {
  return {
    calendar: a.calendar === "lunar" ? "lunar" : "solar",
    date: a.date,
    leap: a.calendar === "lunar" ? !!a.leap : false,
    timeMode: a.timeMode === "shichen" ? "shichen" : "hour",
    hour: a.timeMode === "shichen" ? "" : (a.hour || ""),
    shichen: a.shichen || "午",
    sex: a.sex,
    now: todayStr(),
    place: a.place || "",
    trueSolar: false,
    longitude: "",
    dstPolicy: "auto",
    ziweiYear: "lunar",
    leapRule: "fix",
    sihuaVariant: "standard",
    deceasedYear: "",
  };
}

async function submitQuerentChart() {
  const q = state.querent;
  if (!q || state.busy) return;
  const a = q.answers;
  if (a.sex !== "男" && a.sex !== "女") {
    q.step = 4;
    q.error = "请先选择性别。";
    renderQuerentPanel({ focus: true });
    return;
  }
  const payload = buildQuerentPayload(a);
  const msg = validateChartPayload(payload);
  if (msg) {
    q.error = msg;
    renderQuerentPanel();
    return;
  }
  q.error = "";
  q.completed = false;
  setChartBusy(true);
  try {
    const data = await postJSON("/api/chart", { ...payload, mode: "querent" });
    state.payload = payload;
    state.data = data;
    state.chartSource = "querent";
    state.zwLayer = "birth";
    state.zwSelectedPos = null;
    state.showMinor = false;
    const timeline = (data && data.bazi && data.bazi.dayun && data.bazi.dayun.timeline) || [];
    const idx = timeline.findIndex((t) => t.is_current);
    state.selectedDayun = idx >= 0 ? idx : 0;
    q.completed = true;
    q.step = 6;
    renderChart();
    renderQuerentPanel();
    const res = $("#chartResult");
    if (res && window.matchMedia && window.matchMedia("(max-width: 1080px)").matches) {
      res.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  } catch (err) {
    const text = (err && err.message) || "排盘失败";
    q.error = text;
    toast(text, { error: true });
    renderQuerentPanel();
  } finally {
    setChartBusy(false);
  }
}

async function onQuerentAction(act) {
  const q = state.querent;
  if (!q) return;
  if (act === "back") qGoBack();
  else if (act === "answer-question") onQuerentAnswerQuestion(false);
  else if (act === "skip-question") onQuerentAnswerQuestion(true);
  else if (act === "answer-date") onQuerentAnswerDate();
  else if (act === "answer-time") onQuerentAnswerTime();
  else if (act === "answer-place") onQuerentAnswerPlace(false);
  else if (act === "skip-place") onQuerentAnswerPlace(true);
  else if (act === "submit") await submitQuerentChart();
  else if (act === "back-edit") qEdit();
  else if (act === "restart") qRestart();
  else if (act === "open-global") openModeGate({ closable: true });
}

// 纯文字摘要：严格零 Markdown，只转写脚本事实，不写断语
function buildQuerentText(data, question) {
  const meta = data.meta || {};
  const bz = data.bazi || {};
  const zw = data.ziwei || {};
  const input = bz.input || {};
  const pillars = bz.pillars || {};
  const dm = bz.day_master || {};
  const wx = (bz.wuxing && bz.wuxing.visible_counts) || {};
  const dayun = bz.dayun || {};
  const ln = bz.liunian || {};
  const zwCur = zw.current || {};
  const dx = zwCur.current_daxian || {};
  const zwLn = zwCur.liunian || {};
  const gzOf = (key) => {
    const p = pillars[key] || {};
    return `${p.gan || ""}${p.zhi || ""}` || "—";
  };
  const lines = [];
  const add = (s) => lines.push(s);

  add("排盘事实 · 纯文字摘要");
  add("（由本机 sanming.py 的排盘结果转写；不是 AI 解读，也不含吉凶断语。询问者模式不接入大模型。）");
  add("");
  add("【所问事项】");
  const qText = String(question || "").trim();
  add(qText || "（未填写；这一项只在本页记录，不参与脚本排盘。）");
  add("");
  add("【基本资料】");
  add(`公历：${input.solar || "—"}`);
  add(`农历：${input.lunar || "—"}`);
  add(`时辰：${input.shichen || "—"}；性别：${input.sex || "—"}；出生地：${input.place || "未填"}`);
  add(`分析日期：${meta.analysis_datetime || "—"}`);
  add("");
  add("【四柱与五行】");
  add(`四柱：年柱 ${gzOf("year")}、月柱 ${gzOf("month")}、日柱 ${gzOf("day")}、时柱 ${gzOf("hour")}`);
  add(`四柱十神：年柱 ${((pillars.year || {}).shishen) || "—"}；月柱 ${((pillars.month || {}).shishen) || "—"}；日柱 ${((pillars.day || {}).shishen) || "—"}；时柱 ${((pillars.hour || {}).shishen) || "—"}`);
  if (dm.gan) {
    add(`日主：${dm.gan}${dm.element || ""}（${dm.yin_yang || "—"}${dm.element || ""}），生于${dm.month_command || "—"}月；月令对日主的状态为「${dm.month_state_of_self || "—"}」（这是客观月令信号，不等于旺衰结论）。`);
  }
  add(`五行可见计数（天干与地支本气，未含藏干）：木 ${Number(wx["木"] || 0)}、火 ${Number(wx["火"] || 0)}、土 ${Number(wx["土"] || 0)}、金 ${Number(wx["金"] || 0)}、水 ${Number(wx["水"] || 0)}`);
  add("");
  add("【大运与流年】");
  add(`起运：${dayun.qiyun || "—"}；大运：${dayun.direction || "—"}。`);
  const timeline = dayun.timeline || [];
  const curDn = timeline.find((t) => t.is_current) || dayun.current_approx || {};
  if (curDn && (curDn.ganzhi || curDn.ages)) {
    add(`当前大运（按分析日期）：${curDn.ganzhi || "—"}，${curDn.ages || ""}${curDn.approx_range ? `（约 ${curDn.approx_range}）` : ""}。`);
  }
  add(`分析流年：${ln.analysis_year || zwLn.year || "—"} ${ln.ganzhi || zwLn.ganzhi || ""}。`);
  if (zwCur.nominal_age != null) {
    const range = dx.range || [];
    add(`分析年虚岁：${zwCur.nominal_age} 岁。`);
    add(`紫微大限：${dx.palace || "—"}（${dx.ganzhi || "—"}）${range.length ? `，${range[0]}–${range[1]} 岁` : ""}；流年命宫：${zwLn.minggong_branch || "—"}（${zwLn.minggong_palace || "—"}）。`);
  }
  add("");
  add("【紫微斗数结构】");
  add(`五行局：${(zw.wuxing_ju && zw.wuxing_ju.name) || "—"}；命主：${zw.ming_zhu || "—"}；身主：${zw.shen_zhu || "—"}。`);
  const mg = zw.ming_gong || {};
  const sg = zw.shen_gong || {};
  const shenLabel = sg.palace ? `${sg.palace}${sg.ganzhi ? `（${sg.ganzhi}）` : ""}` : (sg.ganzhi || sg.branch || "—");
  add(`紫微命宫：${mg.ganzhi || "—"}（${mg.branch || "—"}宫）；紫微身宫：${shenLabel}。`);
  add("注：这里的命宫、身宫属紫微斗数体系；下方辅助信息里的命宫、身宫按子平法补算，不是同一体系。");
  const mingPalace = (zw.palaces || []).find((p) => p.is_ming);
  if (mingPalace) {
    const stars = mingPalace.stars || [];
    const mains = stars.filter((s) => s.kind === "main").map((s) => s.name);
    const lucky = stars.filter((s) => s.kind === "lucky").map((s) => s.name);
    const sha = stars.filter((s) => s.kind === "sha").map((s) => s.name);
    add(`紫微命宫主星：${mains.join("、") || "空宫"}${lucky.length ? `；吉辅：${lucky.join("、")}` : ""}${sha.length ? `；煞曜：${sha.join("、")}` : ""}。`);
  }
  const pats = (zw.patterns || []).map((p) => `${p.name || ""}${p.status ? `（${p.status}）` : ""}`).filter((s) => s.trim());
  if (pats.length) add(`脚本列出的格局与结构：${pats.join("、")}（逐条依据见全局模式）。`);
  add("");
  add("【辅助信息（本页补算，脚本未输出）】");
  const supp = data.supplement || {};
  (supp.order || []).forEach((k) => {
    const it = (supp.items || {})[k];
    if (!it) return;
    add(`${it.label || k}：${it.value || "—"}${it.sub ? `（${it.sub}）` : ""}`);
  });
  add("以上七项按通行口径补算，非古籍原文，仅作定位参考，不参与判断，也不作断语。");
  add("");
  const warns = uniqueStrings([...(meta.warnings || []), ...(bz.warnings || []), ...(zw.warnings || [])]);
  if (warns.length) {
    add("【脚本提示】");
    warns.forEach((w, i) => add(`提示 ${i + 1}：${w}`));
    add("");
  }
  add("【说明】");
  add("以上为脚本事实的纯文字转写，没有吉凶结论、用神喜忌或行动建议。需要完整盘面、十二宫、格局说明、古籍引文或 AI 解读时，可切换到全局模式查看（需密码）；切换模式不会重排或改写这张盘。");
  add("术数属传统文化范畴，非科学预测，不构成医疗、法律、投资、婚恋等决策依据。");
  return lines.join("\n");
}

function renderQuerentSummary(data) {
  const question = (state.querent && state.querent.answers.question) || "";
  const text = buildQuerentText(data, question);
  return `<section class="card querent-summary">
    <div class="sec-head">
      <h3 class="sec-title">纯文字事实摘要</h3>
      <div class="action-bar">
        <span class="mini-hint">非断语 · 询问者模式不接入 AI</span>
        <button type="button" class="btn btn-sm" data-action="querent-copy">复制纯文字</button>
      </div>
    </div>
    <pre class="querent-text" id="querentText">${esc(text)}</pre>
    <p class="hint">以上由脚本事实逐条转写；没有吉凶判断、用神喜忌或行动建议。需要完整盘面、十二宫、格局说明、古籍引文或 AI 解读时，点右上角「询问者」切换到全局模式（需密码）；切换只换展示，不会重排或改写这张盘。</p>
  </section>`;
}

// ---------------------------------------------------------------------------
// 交互
// ---------------------------------------------------------------------------

function selectDayun(index) {
  const timeline = (state.data && state.data.bazi && state.data.bazi.dayun && state.data.bazi.dayun.timeline) || [];
  if (!Number.isInteger(index) || index < 0 || index >= timeline.length) return;
  state.selectedDayun = index;
  $$(".dayun-item[data-dayun-index]", $("#chartResult")).forEach((btn) => {
    const on = Number(btn.dataset.dayunIndex) === index;
    btn.classList.toggle("is-selected", on);
    btn.setAttribute("aria-pressed", on ? "true" : "false");
  });
  updateDayunDetail();
}

function togglePalace(pos) {
  if (!Number.isInteger(pos)) return;
  state.zwSelectedPos = state.zwSelectedPos === pos ? null : pos;
  updateZiweiBody();
  if (state.zwSelectedPos !== null) {
    const detail = $(".palace-detail", $("#chartResult"));
    if (detail && typeof detail.scrollIntoView === "function") {
      detail.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }
}

function setZwLayer(layer) {
  if (!ZW_LAYERS.includes(layer) || state.zwLayer === layer) return;
  state.zwLayer = layer;
  $$(".zw-toolbar .seg[data-seg=\"zwLayer\"] .seg-btn", $("#chartResult")).forEach((btn) => {
    const on = btn.dataset.value === layer;
    btn.classList.toggle("is-active", on);
    btn.setAttribute("aria-pressed", on ? "true" : "false");
  });
  updateZiweiBody();
}

function onSelectLiunian(year) {
  if (!state.data || !state.data.bazi || !state.data.bazi.liunian) return;
  if (year === state.data.bazi.liunian.analysis_year) return;
  runChart({ now: `${year}-12-31` });
}

function onResultClick(e) {
  const target = e.target instanceof Element ? e.target : null;
  if (!target) return;

  const exampleBtn = target.closest("[data-example]");
  if (exampleBtn) {
    applyExample(exampleBtn.dataset.example);
    return;
  }

  const suppBtn = target.closest("[data-supp-key]");
  if (suppBtn && state.data) {
    openSupplementModal(suppBtn.dataset.suppKey);
    return;
  }

  const shenshaBtn = target.closest("[data-shensha-idx]");
  if (shenshaBtn && state.data) {
    const list = ((state.data.bazi && state.data.bazi.shensha) || [])
      .map(parseShensha)
      .filter((x) => x.name);
    const entry = list[Number(shenshaBtn.dataset.shenshaIdx)];
    if (entry) openShenshaModal(entry);
    return;
  }

  const segBtn = target.closest(".zw-toolbar .seg-btn[data-value]");
  if (segBtn) {
    setZwLayer(segBtn.dataset.value);
    return;
  }

  const actionBtn = target.closest("[data-action]");
  if (actionBtn) {
    handleChartAction(actionBtn.dataset.action, actionBtn);
    return;
  }

  const dayunBtn = target.closest(".dayun-item[data-dayun-index]");
  if (dayunBtn) {
    selectDayun(Number(dayunBtn.dataset.dayunIndex));
    return;
  }

  const palaceBtn = target.closest(".palace[data-pos]");
  if (palaceBtn) {
    togglePalace(Number(palaceBtn.dataset.pos));
  }
}

function onResultChange(e) {
  const t = e.target;
  if (!(t instanceof HTMLElement)) return;
  if (t.id === "liunianSelect") {
    onSelectLiunian(Number(t.value));
    return;
  }
  if (t.id === "zwMinorToggle") {
    state.showMinor = !!t.checked;
    updateZiweiBody();
  }
}

async function handleChartAction(action, btn) {
  if (!action || !state.data) return;

  if (action === "querent-copy") {
    const question = (state.querent && state.querent.answers.question) || "";
    try {
      await copyText(buildQuerentText(state.data, question));
      toast("已复制纯文字摘要");
    } catch (err) {
      toast(err.message || "复制失败", { error: true });
    }
    return;
  }

  if (action === "zw-close-detail") {
    state.zwSelectedPos = null;
    updateZiweiBody();
    return;
  }

  if (action === "result-tab") {
    const value = btn && btn.dataset ? btn.dataset.value : "";
    if (!RESULT_TABS.some((t) => t.id === value)) return;
    if (state.resultTab === value) return;
    state.resultTab = value;
    renderChart();
    const tabsEl = $("#chartResult .result-tabs");
    if (tabsEl && typeof tabsEl.scrollIntoView === "function") {
      tabsEl.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    return;
  }

  // 以下完整盘面操作只在全局模式开放（按钮本身也只在全局模式渲染）
  if (
    action === "chart-copy-json" || action === "chart-download-json" || action === "chart-factsheet"
    || action === "chart-tree" || action === "poster-local"
  ) {
    if (getMode() !== "global") {
      toast("完整盘面与导出只在全局模式开放；请点右上角切换并输入密码", { error: true, ms: 3200 });
      return;
    }
  }

  if (action === "chart-copy-json") {
    try {
      await copyText(JSON.stringify(state.data, null, 2));
      toast("已复制排盘 JSON");
    } catch (err) {
      toast(err.message || "复制失败", { error: true });
    }
    return;
  }

  if (action === "chart-download-json") {
    const p = state.payload || {};
    const safe = (s) => String(s || "").replace(/[^\w一-龥.-]+/g, "");
    const filename = `sanming-chart-${safe(p.date) || "output"}-${safe(p.sex) || ""}.json`;
    downloadText(filename, JSON.stringify(state.data, null, 2));
    toast(`已开始下载 ${filename}`);
    return;
  }

  if (action === "chart-factsheet") {
    if (!state.payload) return;
    const old = btn.textContent;
    btn.disabled = true;
    btn.textContent = "生成中…";
    try {
      const res = await postJSON("/api/factsheet", { ...state.payload, mode: "developer" });
      const md = res && res.markdown ? res.markdown : "";
      if (!md) throw new Error("服务端未返回事实单内容");
      openModal({ title: "排盘事实单（Markdown）", html: `<pre>${esc(md)}</pre>`, copy: md });
    } catch (err) {
      toast(err.message || "生成事实单失败", { error: true });
    } finally {
      btn.disabled = false;
      btn.textContent = old;
    }
    return;
  }

  if (action === "chart-tree") {
    if (!state.payload) return;
    const old = btn.textContent;
    btn.disabled = true;
    btn.textContent = "生成中…";
    try {
      const res = await postJSON("/api/tree", state.payload);
      const text = res && res.text ? String(res.text) : "";
      if (!text) throw new Error("服务端未返回文本盘内容");
      openModal({ title: "文墨天机风格 · 文本盘", html: `<pre>${esc(text)}</pre>`, copy: text });
    } catch (err) {
      toast(err.message || "生成文本盘失败", { error: true });
    } finally {
      btn.disabled = false;
      btn.textContent = old;
    }
    return;
  }

  if (action === "poster-local") {
    if (!state.payload) return;
    const type = btn && btn.dataset ? btn.dataset.type : "";
    if (!["bazi", "ziwei", "zonghe"].includes(type)) return;
    const old = btn.textContent;
    btn.disabled = true;
    btn.textContent = "生成海报…";
    try {
      const res = await postJSON("/api/poster", { ...state.payload, type });
      const html = res && res.html ? String(res.html) : "";
      if (!html) throw new Error("服务端未返回海报 HTML");
      const label = type === "bazi" ? "八字命盘" : type === "ziwei" ? "紫微斗数" : "综合印证";
      const filename = (res && res.filename) || `sanming-poster-${type}.html`;
      showPosterModal({ title: `${label}海报预览`, html, filename });
    } catch (err) {
      toast(err.message || "生成海报失败", { error: true });
    } finally {
      btn.disabled = false;
      btn.textContent = old;
    }
    return;
  }
}

