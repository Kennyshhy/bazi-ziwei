// 三命合参 · 梅花易数视图
import {
  $, $$, esc, postJSON, copyText, downloadText, toast, initSeg,
  nowLocalInput, cachedJSON, EL_CLASS,
} from "./util.js";

const TRIGRAM_BITS = {
  乾: [1, 1, 1], 兑: [1, 1, 0], 离: [1, 0, 1], 震: [1, 0, 0],
  巽: [0, 1, 1], 坎: [0, 1, 0], 艮: [0, 0, 1], 坤: [0, 0, 0],
};
const LINE_POS = ["初", "二", "三", "四", "五", "上"];
const LINE_OPTIONS = [
  ["1", "初爻（1）"], ["2", "二爻（2）"], ["3", "三爻（3）"],
  ["4", "四爻（4）"], ["5", "五爻（5）"], ["6", "上爻（6）"],
];
const FIELD_MAP = {
  time: ["time"],
  numbers: ["numbers", "time"],
  number: ["number", "time"],
  trigram: ["trigram", "time"],
  hexagram: ["hexagram", "time"],
};
const METHOD_NAMES = {
  time: "时间起卦", numbers: "两数起卦", number: "物数占",
  trigram: "指定卦象", hexagram: "卦名",
};
const WX_ORDER = ["木", "火", "土", "金", "水"];

const state = { method: "time", payload: null, data: null, meta: {}, busy: false };
let segMethod = null;
let staticReady = false;

function showErr(el, msg) {
  if (!el) return;
  el.textContent = msg;
  el.hidden = false;
}

function hideErr(el) {
  if (!el) return;
  el.textContent = "";
  el.hidden = true;
}

function setBusy(busy) {
  state.busy = busy;
  const btn = $("#mhSubmit");
  if (!btn) return;
  btn.disabled = busy;
  btn.innerHTML = busy ? '<span class="spinner"></span> 起卦中…' : "起卦";
}

// ---------------------------------------------------------------------------
// 初始化与表单
// ---------------------------------------------------------------------------

export function initMeihuaView() {
  const form = $("#meihuaForm");
  const root = $("#mhResult");
  if (!form || !root) return;

  const t = $("#mhTime");
  if (t && !t.value) t.value = nowLocalInput();

  segMethod = initSeg(form, "mhMethod", (value) => {
    state.method = value;
    syncFields();
  });
  state.method = (segMethod && segMethod.get()) || "time";
  syncFields();

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    runMeihua();
  });
  root.addEventListener("click", onMeihuaClick);

  fillMeihuaStatic().catch((err) => {
    toast((err && err.message) || "加载起卦资料失败", { error: true });
  });
}

async function fillMeihuaStatic() {
  const [meta, cls] = await Promise.all([cachedJSON("/api/meta"), cachedJSON("/api/classics")]);
  const upper = $("#mhUpper");
  const lower = $("#mhLower");
  if (upper && lower) {
    const opts = (meta.trigrams || [])
      .map((t) => `<option value="${esc(t.name)}">${esc(t.name)} ${esc(t.symbol || "")}</option>`)
      .join("");
    upper.innerHTML = opts;
    lower.innerHTML = opts;
    upper.value = "乾";
    lower.value = "坤";
  }
  const movOpts = LINE_OPTIONS.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("");
  ["#mhMoving", "#mhMoving2"].forEach((sel) => {
    const el = $(sel);
    if (!el) return;
    el.innerHTML = movOpts;
    el.value = "1";
  });
  const hex = $("#mhHex");
  if (hex) {
    hex.innerHTML = (cls.zhouyi || [])
      .map((h) => `<option value="${esc(h.name)}">${esc(h.name)}（上${esc(h.upper)}下${esc(h.lower)}）</option>`)
      .join("");
  }
  staticReady = true;
}

function syncFields() {
  const form = $("#meihuaForm");
  if (!form) return;
  const fields = FIELD_MAP[state.method] || ["time"];
  $$("[data-mh-field]", form).forEach((el) => {
    el.hidden = !fields.includes(el.dataset.mhField);
  });
  const label = $("#mhTimeLabel");
  if (!label) return;
  if (state.method === "time") label.textContent = "起卦时间";
  else if (state.method === "number") label.textContent = "起卦时间（定月令旺衰；时支数参与起卦）";
  else label.textContent = "起卦时间（选填，用于月令旺衰；留空按当前时刻）";
}

function readPayload() {
  const method = state.method;
  const val = (sel) => {
    const el = $(sel);
    return el ? String(el.value || "") : "";
  };
  const payload = {
    method,
    category: val("#mhCategory"),
    question: val("#mhQuestion").trim(),
    waiying: val("#mhWaiying").trim(),
    selfState: val("#mhSelfState"),
  };
  const time = val("#mhTime");
  if (method === "time") {
    payload.time = time;
  } else if (method === "numbers") {
    payload.numbers = [val("#mhNumA").trim(), val("#mhNumB").trim()];
    if (time) payload.time = time;
  } else if (method === "number") {
    payload.number = val("#mhNumber").trim();
    if (time) payload.time = time;
  } else if (method === "trigram") {
    payload.upper = val("#mhUpper");
    payload.lower = val("#mhLower");
    payload.moving = val("#mhMoving");
    if (time) payload.time = time;
  } else if (method === "hexagram") {
    payload.hexagram = val("#mhHex");
    payload.moving = val("#mhMoving2");
    if (time) payload.time = time;
  }
  return payload;
}

const TIME_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$/;

function validate(p) {
  if (p.method === "time") {
    if (!p.time) return "请填写起卦时间（时间起卦需年月日时）";
    if (!TIME_RE.test(p.time)) return "起卦时间格式有误";
  }
  if (p.method === "numbers") {
    const [a, b] = p.numbers || [];
    if (!/^\d+$/.test(String(a || "")) || !/^\d+$/.test(String(b || ""))) {
      return "两数起卦需要填写两个整数 A、B";
    }
    if (+a < 1 || +a > 999999 || +b < 1 || +b > 999999) {
      return "两数起卦的数值应在 1–999999 之间";
    }
  }
  if (p.method === "number") {
    const n = String(p.number || "");
    if (!/^\d+$/.test(n)) return "物数占需要填写一个整数";
    if (+n < 1 || +n > 999999) return "物数占的数值应在 1–999999 之间";
  }
  if (p.method === "trigram" || p.method === "hexagram") {
    if (!staticReady) return "卦象资料尚未加载完成，请稍候再试";
    if (p.method === "trigram" && (!p.upper || !p.lower)) return "请选择上卦与下卦";
    if (p.method === "hexagram" && !p.hexagram) return "请选择本卦卦名";
    if (!p.moving) return "请选择动爻";
  }
  if (p.method !== "time" && p.time && !TIME_RE.test(p.time)) return "起卦时间格式有误";
  return "";
}

async function runMeihua() {
  if (state.busy) return;
  const errEl = $("#mhErr");
  const payload = readPayload();
  const msg = validate(payload);
  if (msg) {
    showErr(errEl, msg);
    toast(msg, { error: true });
    return;
  }
  hideErr(errEl);
  setBusy(true);
  try {
    const res = await postJSON("/api/meihua", payload);
    state.payload = payload;
    state.meta = (res && res.meta) || {};
    state.data = (res && res.meihua) || null;
    if (!state.data) throw new Error("服务端未返回卦象数据");
    renderMeihua();
    const root = $("#mhResult");
    if (root && window.matchMedia && window.matchMedia("(max-width: 1080px)").matches) {
      root.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  } catch (err) {
    const m = (err && err.message) || "起卦失败";
    showErr(errEl, m);
    toast(m, { error: true });
  } finally {
    setBusy(false);
  }
}

// ---------------------------------------------------------------------------
// 渲染：总入口
// ---------------------------------------------------------------------------

function renderMeihua() {
  const root = $("#mhResult");
  const m = state.data;
  if (!root || !m) return;
  root.innerHTML = `<div class="result-stack">
    ${renderHead(m, state.meta || {})}
    ${renderHexCard(m)}
    ${renderTiYongCard(m)}
    ${renderWangShuaiCard(m)}
    ${renderYingqiCard(m)}
    ${renderRulesCard(m)}
  </div>`;
}

// ---------------------------------------------------------------------------
// 渲染：头部
// ---------------------------------------------------------------------------

function rem(a, mod) {
  const v = Number(a) || 0;
  return v === 0 ? `0（余 0 作 ${mod}）` : String(v);
}

function arithLines(cast) {
  const a = cast.arithmetic || {};
  const nums = cast.numbers || [];
  const out = [];
  if (a.upper_sum != null) {
    out.push(`上卦：年支数 ${a.year_num} + 月数 ${a.month} + 日数 ${a.day} = ${a.upper_sum}；${a.upper_sum} ÷ 8 余 ${rem(a.upper_mod8, 8)} → ${cast.upper} 卦`);
    out.push(`下卦：${a.upper_sum} + 时支数 ${a.hour_num} = ${a.lower_sum}；${a.lower_sum} ÷ 8 余 ${rem(a.lower_mod8, 8)} → ${cast.lower} 卦`);
    out.push(`动爻：${a.lower_sum} ÷ 6 余 ${rem(a.moving_mod6, 6)} → 第 ${cast.moving} 爻`);
  } else if (a.a_mod8 != null) {
    out.push(`上卦：第一数 ${nums[0]} ÷ 8 余 ${rem(a.a_mod8, 8)} → ${cast.upper} 卦`);
    out.push(`下卦：第二数 ${nums[1]} ÷ 8 余 ${rem(a.b_mod8, 8)} → ${cast.lower} 卦`);
    out.push(`动爻：两数之和 ${Number(nums[0]) + Number(nums[1])} ÷ 6 余 ${rem(a.sum_mod6, 6)} → 第 ${cast.moving} 爻`);
  } else if (a.n_mod8 != null) {
    out.push(`上卦：物数 ${nums[0]} ÷ 8 余 ${rem(a.n_mod8, 8)} → ${cast.upper} 卦`);
    out.push(`下卦：物数 ${nums[0]} + 时支数 ${nums[1]}${cast.hour_branch ? `（${cast.hour_branch}时）` : ""} = ${a.lower_sum}；÷ 8 余 ${rem(a.lower_mod8, 8)} → ${cast.lower} 卦`);
    out.push(`动爻：${a.lower_sum} ÷ 6 余 ${rem(a.sum_mod6, 6)} → 第 ${cast.moving} 爻`);
  } else {
    out.push(`指定卦象：上卦 ${cast.upper}、下卦 ${cast.lower}、动爻第 ${cast.moving} 爻（未用起卦数理）`);
  }
  return out;
}

function renderHead(m, meta) {
  const cast = m.cast || {};
  const lunar = cast.lunar;
  const mc = cast.month_command_for_wangshuai;
  const main = m.main_hexagram || {};
  const stats = [
    ["起卦方式", METHOD_NAMES[state.method] || "—"],
    ["起卦时间", cast.cast_datetime || "未提供"],
    ["农历", lunar
      ? `${lunar.year_ganzhi || ""}年 ${lunar.month_num}月 ${lunar.day_num}日 ${lunar.hour_branch}时${lunar.is_leap ? "（闰月）" : ""}`
      : "—"],
    ["月令", mc ? `${mc.jie || ""}后 ${mc.branch || ""}月` : "未提供（不判旺衰）"],
    ["问事类别", m.category || "未选"],
    ["所问事项", m.question || "—"],
  ];

  const notes = [];
  if (cast.method) notes.push(`<p class="note-line"><b>起卦法：</b>${esc(cast.method)}</p>`);
  if (cast.note) notes.push(`<p class="note-line">${esc(cast.note)}</p>`);
  if (cast.late_rat_forward) notes.push('<p class="note-line">晚子时（23:00 后）已按次日处理（late_rat_forward）。</p>');
  if (cast.used_lunar_date) notes.push(`<p class="note-line">所用农历日期：${esc(cast.used_lunar_date)}</p>`);

  const conv = (meta && meta.conventions) || {};
  const convItems = Object.entries(conv).map(([k, v]) => `<li><b>${esc(k)}</b>${esc(v)}</li>`).join("");

  const warn = !mc
    ? `<div class="warn-box"><p><strong>提示</strong>本次起卦未含月令（指定卦象方式或未填写时间），未判旺相休囚死；体用生克与卦爻辞照常列出。</p></div>`
    : "";

  return `<section class="card result-head">
    <div class="head-row">
      <div>
        <h2 class="result-title"><span>梅花易数 · ${esc(main.full_name || "")}</span><span class="gz">${esc(main.name || "")}</span></h2>
        <div class="result-sub">${esc([m.category, m.question].filter(Boolean).join(" · ") || "体用互变 · 卦爻辞原文")}</div>
      </div>
      <div class="action-bar">
        <button type="button" class="btn btn-sm" data-action="mh-copy-json">复制 JSON</button>
        <button type="button" class="btn btn-sm" data-action="mh-download-json">下载 JSON</button>
      </div>
    </div>
    ${warn}
    <div class="stat-grid">${stats.map(([k, v]) => `<div class="stat"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</div>
    <details class="fold">
      <summary>起卦数理与口径</summary>
      <div class="fold-body">
        <ul class="rule-list">${arithLines(cast).map((s) => `<li>${esc(s)}</li>`).join("")}</ul>
        ${notes.join("")}
        ${convItems ? `<ul class="conv-list">${convItems}</ul>` : ""}
        <p class="disclaimer-note">以上为起卦与卦象事实，不含自动吉凶断语；术数属传统文化范畴，非科学预测，仅供文化研究与自我反思。</p>
      </div>
    </details>
  </section>`;
}

// ---------------------------------------------------------------------------
// 渲染：卦象（本卦 · 互卦 · 变卦）
// ---------------------------------------------------------------------------

function hexBits(upper, lower) {
  const u = TRIGRAM_BITS[upper] || [1, 1, 1];
  const l = TRIGRAM_BITS[lower] || [1, 1, 1];
  return [...l, ...u]; // 自初爻至上爻（下卦在下、上卦在上）
}

function hexLineRows(bits, { moving = 0, markMoving = "", changedPos = 0, markChanged = "" } = {}) {
  const rows = [];
  for (let i = 5; i >= 0; i--) {
    const bit = bits[i] ? 1 : 0;
    const isMoving = moving > 0 && i === moving - 1;
    const isChanged = changedPos > 0 && i === changedPos - 1;
    const yao = bit ? '<span class="yao"><i></i></span>' : '<span class="yao"><i></i><i></i></span>';
    const mark = isMoving ? markMoving : isChanged ? markChanged : "";
    rows.push(`<div class="hex-line${isMoving ? " is-moving" : ""}${isChanged ? " is-changed-line" : ""}">
      <span class="hex-idx">${LINE_POS[i]}</span>
      ${yao}
      <span class="yao-mark">${esc(mark)}</span>
    </div>`);
  }
  return rows.join("");
}

function renderHexCard(m) {
  const main = m.main_hexagram || {};
  const ty = m.ti_yong || {};
  const ti = ty.ti || {};
  const yong = ty.yong || {};
  const hu = m.mutual_hexagram || {};
  const ch = m.changed_hexagram || {};
  const moving = Number(main.moving_line) || 0;

  const mainPane = `<div class="hex-pane is-main">
    <div class="hex-pane-head">
      <span class="hex-pane-kind">本卦</span>
      <span class="hex-name">${esc(main.full_name || "")}</span>
      <span class="hex-sub">${esc(main.name || "")}${main.index ? ` · 第 ${esc(main.index)} 卦` : ""}</span>
    </div>
    <div class="hex-tags">
      <span class="tag tag-soft">上${esc(main.upper || "")}下${esc(main.lower || "")}</span>
      <span class="tag tag-ti">体 ${esc(ti.trigram || "")}</span>
      <span class="tag tag-yong">用 ${esc(yong.trigram || "")}</span>
      ${moving ? `<span class="tag tag-soft">动 ${esc(main.moving_line_label || `第 ${moving} 爻`)}</span>` : ""}
    </div>
    <div class="hex-lines">${hexLineRows(hexBits(main.upper, main.lower), { moving, markMoving: "动" })}</div>
    <div class="hex-foot">${moving ? `动爻：${esc(main.moving_line_label || "")}（第 ${moving} 爻）；动爻所在之卦为用，另一卦为体。` : "—"}</div>
  </div>`;

  const huPane = `<div class="hex-pane">
    <div class="hex-pane-head">
      <span class="hex-pane-kind">互卦</span>
      <span class="hex-name">${esc(hu.name || "")}</span>
      <span class="hex-sub">上${esc(hu.upper || "")}下${esc(hu.lower || "")} · 中间过程</span>
    </div>
    <div class="hex-tags">
      <span class="tag tag-soft">上互 ${esc(hu.upper || "")}</span>
      <span class="tag tag-soft">下互 ${esc(hu.lower || "")}</span>
    </div>
    <div class="hex-lines">${hexLineRows(hexBits(hu.upper, hu.lower))}</div>
    <div class="hex-foot">${esc(hu.note || "")}</div>
  </div>`;

  const chPane = `<div class="hex-pane is-changed">
    <div class="hex-pane-head">
      <span class="hex-pane-kind">变卦</span>
      <span class="hex-name">${esc(ch.full_name || ch.name || "")}</span>
      <span class="hex-sub">${esc(ch.name || "")} · 上${esc(ch.upper || "")}下${esc(ch.lower || "")} · 终局</span>
    </div>
    <div class="hex-tags">
      <span class="tag tag-soft">上${esc(ch.upper || "")}下${esc(ch.lower || "")}</span>
      ${ch.changed_trigram ? `<span class="tag tag-soft">${esc(ch.changed_trigram)}卦动变</span>` : ""}
    </div>
    <div class="hex-lines">${hexLineRows(hexBits(ch.upper, ch.lower), { changedPos: moving, markChanged: "变" })}</div>
    <div class="hex-foot">${esc(ch.note || "")}</div>
  </div>`;

  const quotes = [];
  if (main.gua_ci) quotes.push(["本卦卦辞 · 《周易》", main.gua_ci]);
  if (main.daxiang) quotes.push(["本卦大象 · 《周易》", main.daxiang]);
  if (main.moving_yao_ci) quotes.push([`动爻爻辞（${main.moving_line_label || ""}）· 《周易》`, main.moving_yao_ci]);
  if (ch.changed_yao_ci) quotes.push(["变卦动爻爻辞 · 《周易》", ch.changed_yao_ci]);

  return `<section class="card">
    <div class="sec-head">
      <h3 class="sec-title">卦象：本卦 · 互卦 · 变卦</h3>
      <span class="sec-sub">${esc(ty.rule || "")}</span>
    </div>
    <div class="hex-trio">${mainPane}${huPane}${chPane}</div>
    ${quotes.length ? `<div class="quote-stack" style="margin-top:12px">${quotes.map(([label, text]) => `<div class="classic-quote"><span class="cq-label">${esc(label)}</span>${esc(text)}</div>`).join("")}</div>` : ""}
  </section>`;
}

// ---------------------------------------------------------------------------
// 渲染：体用生克与逐项信号
// ---------------------------------------------------------------------------

function trigramCard(t, kindLabel, cls) {
  return `<div class="trigram-card ${cls}">
    <span class="trigram-symbol" aria-hidden="true">${esc(t.symbol || "")}</span>
    <span class="trigram-name">${esc(t.trigram || t.name || "")}卦<span class="tag ${cls === "is-ti" ? "tag-ti" : "tag-yong"}">${esc(kindLabel)}</span><span class="hint" style="font-weight:400">${esc(t.position || "")}${t.position && t.element ? " · " : ""}${esc(t.element || "")}${t.nature ? ` · ${esc(t.nature)}` : ""}</span></span>
    <span class="trigram-meta">${esc([t.family, t.direction].filter(Boolean).join(" · "))}</span>
    <span class="trigram-xiang">${esc(t.xiang || "")}</span>
  </div>`;
}

function renderTiYongCard(m) {
  const ty = m.ti_yong || {};
  const ti = ty.ti || {};
  const yong = ty.yong || {};
  const rel = m.relations || {};
  const huRoles = m.hu_roles || {};
  const tiHu = huRoles.ti_hu || {};
  const yongHu = huRoles.yong_hu || {};
  const sig = m.signal_summary || {};

  const relDefs = [
    ["用卦 → 体卦", rel.yong_to_ti],
    ["上互 → 体卦", rel.hu_upper_to_ti],
    ["下互 → 体卦", rel.hu_lower_to_ti],
    ["变卦 → 体卦", rel.changed_to_ti],
  ];
  const relHtml = relDefs.map(([label, r]) => {
    const x = r || {};
    const score = Number(x.score) || 0;
    const cls = score > 0 ? " is-good" : score < 0 ? " is-bad" : "";
    return `<div class="rel-row${cls}">
      <span class="rel-label">${esc(label)}</span>
      <span class="rel-detail">${esc(x.detail || "—")}</span>
      <span class="rel-verdict">${esc(x.verdict || "—")}</span>
    </div>`;
  }).join("");

  const huChips = [];
  if (tiHu.trigram) {
    huChips.push(`<span class="chip chip-rel"><b>体之互</b>${esc(tiHu.position || "")}${esc(tiHu.trigram)}（${esc(tiHu.element || "")}）<small>${esc((tiHu.relation_to_ti && tiHu.relation_to_ti.verdict) || "")}</small></span>`);
  }
  if (yongHu.trigram) {
    huChips.push(`<span class="chip chip-rel"><b>用之互</b>${esc(yongHu.position || "")}${esc(yongHu.trigram)}（${esc(yongHu.element || "")}）<small>${esc((yongHu.relation_to_ti && yongHu.relation_to_ti.verdict) || "")}</small></span>`);
  }
  (m.mutual_to_yong || []).forEach((x) => {
    huChips.push(`<span class="chip chip-rel"><b>${esc(x.role || "互")} → 用</b>${esc(x.trigram || "")}（${esc(x.element || "")}）<small>${esc(x.relation || "")}</small></span>`);
  });

  const list = (arr) => ((arr && arr.length)
    ? `<ul>${arr.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`
    : '<span class="empty-inline">无</span>');

  return `<section class="card">
    <div class="sec-head">
      <h3 class="sec-title">体用生克与逐项信号</h3>
      <span class="sec-sub">${esc(ty.rule || "")}</span>
    </div>
    <div class="tiyong-grid">
      ${trigramCard(ti, "体", "is-ti")}
      ${trigramCard(yong, "用", "is-yong")}
    </div>
    <p class="note-line">动爻在${esc(ty.moving_trigram || "—")}，故该卦为用卦，另卦为体卦。</p>

    <div class="panel-title" style="margin-top:12px">体用互变生克 <small>逐项列出，不自动合成吉凶</small></div>
    <div class="rel-list">${relHtml}</div>
    ${huRoles.rule ? `<p class="note-line">${esc(huRoles.rule)}</p>` : ""}
    ${huChips.length ? `<div class="chips">${huChips.join("")}</div>` : ""}

    <div class="panel-title" style="margin-top:14px">逐项信号</div>
    <div class="signal-cols">
      <div class="signal-col is-good"><div class="signal-title">有利信号</div>${list(sig.favorable_signals)}</div>
      <div class="signal-col is-bad"><div class="signal-title">不利信号</div>${list(sig.adverse_signals)}</div>
      <div class="signal-col is-note"><div class="signal-title">组合提示</div>${list(sig.chain_notes)}</div>
    </div>
    ${sig.warning ? `<p class="note-line">${esc(sig.warning)}</p>` : ""}
  </section>`;
}

// ---------------------------------------------------------------------------
// 渲染：月令旺衰与类占原文
// ---------------------------------------------------------------------------

function renderWangShuaiCard(m) {
  const w = m.wangshuai;
  let stateHtml;
  if (w) {
    const all = w.all_elements || {};
    const tiles = WX_ORDER.map((el) => {
      const st = all[el] || "—";
      const cls = EL_CLASS[el] || "";
      const flags = [];
      if (w.ti_element === el) flags.push("体");
      if (w.yong_element === el) flags.push("用");
      const tileCls = ["state-tile"];
      if (st === "旺") tileCls.push("is-strong");
      if (st === "死" || st === "囚") tileCls.push("is-weak");
      if (w.ti_element === el) tileCls.push("is-focus");
      return `<div class="${tileCls.join(" ")}"><span class="st-el ${cls ? "el-" + cls : ""}">${el}</span><span class="st-state">${esc(st)}${flags.length ? ` · ${esc(flags.join("/"))}` : ""}</span></div>`;
    }).join("");
    const strip = [
      `<span class="dm-item"><span>月令</span><b>${esc(w.jie || "")}后 ${esc(w.month_branch || "")}月</b></span>`,
      `<span class="dm-item"><span>体卦</span><b>${esc(w.ti_element || "")} · ${esc(w.ti_state || "")}</b></span>`,
      `<span class="dm-item"><span>用卦</span><b>${esc(w.yong_element || "")} · ${esc(w.yong_state || "")}</b></span>`,
    ].join("");
    stateHtml = `<div class="state-tiles">${tiles}</div>
      <div class="dm-strip">${strip}</div>
      ${w.note ? `<p class="note-line">${esc(w.note)}</p>` : ""}`;
  } else {
    stateHtml = '<span class="empty-inline">本次起卦未提供起卦时间（无月令），未判旺相休囚死。</span>';
  }

  const cx = m.category_excerpt;
  const cxHtml = cx
    ? `<div class="panel-title" style="margin-top:14px">类占原文 <small>${esc(cx.section || "")}</small></div>
       <div class="classic-quote"><span class="cq-label">《梅花易数》类占 · ${esc(cx.section || m.category || "")}</span>${esc(cx.text || "")}</div>`
    : '<div class="panel-title" style="margin-top:14px">类占原文</div><p class="note-line">本包未检得该类占原文。</p>';

  return `<section class="card">
    <div class="sec-head">
      <h3 class="sec-title">月令旺衰与类占原文</h3>
      <span class="sec-sub">旺相休囚死按节令月支判定</span>
    </div>
    ${stateHtml}
    ${cxHtml}
  </section>`;
}

// ---------------------------------------------------------------------------
// 渲染：应期候选与数应
// ---------------------------------------------------------------------------

function renderYingqiCard(m) {
  const y = m.yingqi || {};
  const fav = y.favorable_windows || [];
  const adv = y.adverse_windows || [];
  const neutral = y.neutral || [];
  const nums = y.number_candidates || [];
  const ext = m.external_context || {};

  const winCard = (w, kind) => {
    const cls = kind === "favorable" ? " is-good" : kind === "adverse" ? " is-bad" : "";
    const title = kind === "favorable" ? "有利窗口" : kind === "adverse" ? "不利 / 阻力窗口" : "中性窗口";
    return `<div class="win-card${cls}">
      <div class="win-title">${title}${w.season ? ` · ${esc(w.season)}` : ""}</div>
      <div class="win-meta">${esc(w.months || "")}${(w.month_branches || []).length ? `（${esc(w.month_branches.join("、"))}月）` : ""}</div>
      ${(w.elements || []).length ? `<div class="win-meta">五行：${esc(w.elements.join("、"))}</div>` : ""}
      ${(w.sources || []).length ? `<div class="win-src">来源：${esc(w.sources.join("；"))}</div>` : ""}
      ${w.note ? `<div class="win-src">${esc(w.note)}</div>` : ""}
    </div>`;
  };
  const winHtml = [
    ...fav.map((w) => winCard(w, "favorable")),
    ...adv.map((w) => winCard(w, "adverse")),
  ].join("");

  const neutralHtml = neutral.map((n) => `<span class="chip chip-rel"><b>${esc(n.source || "—")}</b>${esc(n.element || "")}${n.relation ? ` · ${esc(n.relation)}` : ""}${n.detail ? `<small>${esc(n.detail)}</small>` : ""}</span>`).join("");

  const numHtml = nums.map((c) => `<span class="num-chip"${c.note ? ` data-tip="${esc(c.note)}"` : ""}><b>${esc(c.number)}</b>${esc(c.basis || "")}<small>近 ${esc(c.near_term || "—")} · 中 ${esc(c.mid_term || "—")} · 远 ${esc(c.far_term || "—")}</small></span>`).join("");

  const ss = y.self_state;
  const ssHtml = ss && (ss.state || ss.adjustment)
    ? `<p class="note-line"><b>己身动静：</b>${esc(ss.state || "")}${ss.adjustment ? ` —— ${esc(ss.adjustment)}` : ""}</p>`
    : "";

  const waiying = ext.waiying || [];
  const extHtml = `<details class="fold">
    <summary>外应与己身动静（用户提供）</summary>
    <div class="fold-body">
      <div class="kv-grid">
        <div class="kv"><span>外应</span><b>${waiying.length ? esc(waiying.join("；")) : "未提供（本包不自动生成外应）"}</b></div>
        <div class="kv"><span>己身动静</span><b>${esc(ext.self_state || "未提供")}</b></div>
        <div class="kv"><span>来源</span><b>${esc(ext.source || "未提供")}</b></div>
      </div>
      ${ext.note ? `<p class="note-line">${esc(ext.note)}</p>` : ""}
    </div>
  </details>`;

  return `<section class="card">
    <div class="sec-head">
      <h3 class="sec-title">应期候选与数应</h3>
      <span class="sec-sub">低置信 · 候选而非确定日期</span>
    </div>
    <div class="panel-title">应期方法与原则</div>
    <p class="note-line"><b>方法：</b>${esc(y.method || "—")}</p>
    ${y.principle ? `<p class="note-line">${esc(y.principle)}</p>` : ""}

    <div class="panel-title" style="margin-top:12px">月份窗口 <small>有利 ${fav.length} · 阻力 ${adv.length}</small></div>
    ${winHtml ? `<div class="win-grid">${winHtml}</div>` : '<p class="note-line">本次未从生克信号推出具体的应期月份窗口。</p>'}
    ${neutralHtml ? `<div class="panel-title" style="margin-top:12px">中性信号 <small>不直接构成吉凶</small></div><div class="chips">${neutralHtml}</div>` : ""}

    <div class="panel-title" style="margin-top:12px">数应候选 <small>全卦之数与起卦总数</small></div>
    ${numHtml ? `<div class="num-chips">${numHtml}</div>` : '<p class="note-line">本次无可列出的数应候选。</p>'}

    ${ssHtml}
    <p class="note-line">置信度：${esc(y.confidence || "低")}。${esc(y.uncertainty || "")}</p>
    ${extHtml}
  </section>`;
}

// ---------------------------------------------------------------------------
// 渲染：断卦规则与原文选录
// ---------------------------------------------------------------------------

function renderRulesCard(m) {
  const notes = m.rule_notes || [];
  const entries = Object.entries(m.classical_excerpts || {});
  return `<section class="card">
    <div class="sec-head">
      <h3 class="sec-title">断卦规则与原文选录</h3>
      <span class="sec-sub">规则为技能包口径；原文出自公有领域校本</span>
    </div>
    ${notes.length ? `<ol class="rule-list">${notes.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>` : ""}
    <div class="panel-title" style="margin-top:14px">《梅花易数》原文选录 <small>${entries.length} 篇</small></div>
    ${entries.length
      ? entries.map(([name, obj]) => `<details class="fold"><summary>${esc(name)}${obj && obj.source ? ` · ${esc(obj.source)}` : ""}</summary><div class="fold-body"><div class="classic-text">${esc((obj && obj.text) || "")}</div>${obj && obj.source ? `<p class="src-line">${esc(obj.source)}</p>` : ""}</div></details>`).join("")
      : '<p class="note-line">本包未检得原文。</p>'}
  </section>`;
}

// ---------------------------------------------------------------------------
// 交互
// ---------------------------------------------------------------------------

function onMeihuaClick(e) {
  const target = e.target instanceof Element ? e.target : null;
  if (!target) return;
  const btn = target.closest("[data-action]");
  if (!btn || !state.data) return;
  const action = btn.dataset.action;
  const full = () => JSON.stringify({ meihua: state.data, meta: state.meta }, null, 2);

  if (action === "mh-copy-json") {
    copyText(full())
      .then(() => toast("已复制梅花卦象 JSON"))
      .catch((err) => toast((err && err.message) || "复制失败", { error: true }));
  } else if (action === "mh-download-json") {
    const stamp = String((state.data.cast && state.data.cast.cast_datetime) || "").replace(/[^\d]/g, "").slice(0, 12);
    const filename = `sanming-meihua-${state.method}-${stamp || "output"}.json`;
    downloadText(filename, full());
    toast(`已开始下载 ${filename}`);
  }
}

