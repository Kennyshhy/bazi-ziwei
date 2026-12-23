// 三命合参 · 六爻纳甲视图
import {
  $, $$, esc, postJSON, copyText, downloadText, toast, nowLocalInput, EL_CLASS,
} from "./util.js";

// 三枚铜钱：字=2，背=3；三枚之和即爻值。6 老阴(×)、7 少阳(—)、8 少阴(--)、9 老阳(○)
const LY_VALUES = [
  { value: 6, label: "老阴", glyph: "×" },
  { value: 7, label: "少阳", glyph: "—" },
  { value: 8, label: "少阴", glyph: "--" },
  { value: 9, label: "老阳", glyph: "○" },
];
const LINE_POS = ["初", "二", "三", "四", "五", "上"];
const LINE_POS_YAO = ["初爻", "二爻", "三爻", "四爻", "五爻", "上爻"];
const VALUE_NAMES = { 6: "老阴", 7: "少阳", 8: "少阴", 9: "老阳" };
const WX_ORDER = ["木", "火", "土", "金", "水"];
const TIME_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$/;

const state = {
  values: [7, 8, 9, 6, 7, 8],
  tossed: false,
  simulated: false,
  payload: null,
  result: null,
  data: null,
  meta: {},
  busy: false,
};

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
  const btn = $("#lySubmit");
  if (!btn) return;
  btn.disabled = busy;
  btn.innerHTML = busy ? '<span class="spinner"></span> 排卦中…' : "排卦";
}

// ---------------------------------------------------------------------------
// 六爻输入（自初爻至上爻）
// ---------------------------------------------------------------------------

function renderPicker() {
  const host = $("#lyInput");
  if (!host) return;
  const rows = [];
  for (let line = 6; line >= 1; line--) {
    const cur = state.values[line - 1];
    const opts = LY_VALUES.map((o) => {
      const on = o.value === cur;
      return `<button type="button" class="pick-btn${on ? " is-active" : ""}" data-line="${line}" data-value="${o.value}" aria-pressed="${on}" aria-label="${LINE_POS_YAO[line - 1]} ${o.label} ${o.value}">${o.label} ${o.value}<i>${o.glyph}</i></button>`;
    }).join("");
    const yin = cur === 6 || cur === 8;
    const moving = cur === 6 || cur === 9;
    const bars = yin ? "<i></i><i></i>" : "<i></i>";
    rows.push(`<div class="ly-pick">
      <span class="ly-pick-pos">${LINE_POS_YAO[line - 1]}</span>
      <div class="ly-pick-opts" role="group" aria-label="${LINE_POS_YAO[line - 1]}阴阳动静">${opts}</div>
      <span class="ly-pick-glyph" aria-hidden="true"><span class="mini-wrap"><span class="mini-yao${moving ? " is-moving" : ""}">${bars}</span><span class="mini-move">${moving ? "动" : ""}</span></span></span>
    </div>`);
  }
  host.innerHTML = rows.join("");
}

function tossCoins() {
  const vals = [];
  for (let i = 0; i < 6; i++) {
    let backs = 0;
    for (let c = 0; c < 3; c++) {
      if (Math.random() < 0.5) backs++;
    }
    vals.push(6 + backs); // 0 背=6 老阴；1 背=7 少阳；2 背=8 少阴；3 背=9 老阳
  }
  state.values = vals;
  state.tossed = true;
  const note = $("#lyTossNote");
  if (note) note.hidden = false;
  renderPicker();
  toast("已模拟掷币 6 次并填入六爻（仅供演示）");
}

// ---------------------------------------------------------------------------
// 初始化与表单
// ---------------------------------------------------------------------------

export function initLiuyaoView() {
  const form = $("#liuyaoForm");
  const root = $("#lyResult");
  if (!form || !root) return;

  const t = $("#lyTime");
  if (t && !t.value) t.value = nowLocalInput();
  renderPicker();

  const host = $("#lyInput");
  if (host) {
    host.addEventListener("click", (e) => {
      const target = e.target instanceof Element ? e.target : null;
      const btn = target ? target.closest(".pick-btn[data-line]") : null;
      if (!btn) return;
      const line = Number(btn.dataset.line);
      const value = Number(btn.dataset.value);
      if (!Number.isInteger(line) || line < 1 || line > 6) return;
      if (![6, 7, 8, 9].includes(value)) return;
      if (state.values[line - 1] === value) return;
      state.values[line - 1] = value;
      state.tossed = false;
      const note = $("#lyTossNote");
      if (note) note.hidden = true;
      renderPicker();
    });
  }
  const tossBtn = $("#lyTossBtn");
  if (tossBtn) tossBtn.addEventListener("click", tossCoins);

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    runLiuyao();
  });
  root.addEventListener("click", onLiuyaoClick);
}

function readPayload() {
  const val = (sel) => {
    const el = $(sel);
    return el ? String(el.value || "") : "";
  };
  const payload = {
    lines: state.values.slice(),
    category: val("#lyCategory"),
    question: val("#lyQuestion").trim(),
  };
  const time = val("#lyTime");
  if (time) payload.time = time;
  const gender = val("#lyGender");
  if (gender) payload.genderForMarriage = gender;
  return payload;
}

function validate(p) {
  if (!Array.isArray(p.lines) || p.lines.length !== 6) return "六爻需自初爻至上爻各给一个爻值";
  if (p.lines.some((v) => ![6, 7, 8, 9].includes(Number(v)))) return "爻值只能是 6、7、8、9";
  if (p.time && !TIME_RE.test(p.time)) return "起卦时间格式有误";
  return "";
}

async function runLiuyao() {
  if (state.busy) return;
  const errEl = $("#lyErr");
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
    const res = await postJSON("/api/liuyao", payload);
    state.payload = payload;
    state.result = res;
    state.meta = (res && res.meta) || {};
    state.data = (res && res.liuyao) || null;
    if (!state.data) throw new Error("服务端未返回卦象数据");
    state.simulated = state.tossed;
    renderLiuyao();
    const root = $("#lyResult");
    if (root && window.matchMedia && window.matchMedia("(max-width: 1080px)").matches) {
      root.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  } catch (err) {
    const m = (err && err.message) || "排卦失败";
    showErr(errEl, m);
    toast(m, { error: true });
  } finally {
    setBusy(false);
  }
}

// ---------------------------------------------------------------------------
// 渲染：总入口与头部
// ---------------------------------------------------------------------------

function renderLiuyao() {
  const root = $("#lyResult");
  const l = state.data;
  if (!root || !l) return;
  root.innerHTML = `<div class="result-stack">
    ${renderLyHead(l, state.meta || {})}
    ${renderGuaCards(l)}
    ${renderYongShen(l)}
    ${renderLyTable(l)}
    ${renderMovingYao(l)}
    ${renderSanheCard(l)}
  </div>`;
}

function renderLyHead(l, meta) {
  const ben = l.ben_gua || {};
  const bian = l.bian_gua || {};
  const cast = l.cast || {};
  const ys = l.yongshen || {};
  const mp = l.moving_pattern || {};
  const moving = l.moving_lines || [];
  const mc = cast.month_command || {};
  const dp = cast.day_pillar || {};
  const primary = ys.primary || [];
  const secondary = ys.secondary || [];
  const yongText = primary.length
    ? `${primary.join("、")}${secondary.length ? `（辅 ${secondary.join("、")}）` : ""}`
    : "—";

  const stats = [
    ["本卦", `${ben.full_name || ""} · ${ben.palace || ""}宫${ben.palace_element || ""} · ${ben.stage || ""}`],
    ["变卦", `${bian.full_name || ""} · ${bian.palace || ""}宫${bian.palace_element || ""} · ${bian.stage || ""}`],
    ["起卦时间", cast.datetime || "未提供"],
    ["月令", mc.branch ? `${mc.jie || ""}后 ${mc.branch}月` : "—"],
    ["日柱", dp.ganzhi ? `${dp.ganzhi}${cast.liushen_start ? `（${cast.liushen_start}）` : ""}` : "—"],
    ["旬空", (cast.xunkong || []).join("、") || "—"],
    ["月破", (cast.month_po || []).join("、") || "—"],
    ["用神", yongText],
  ];

  const kv = [
    ["起卦时间", cast.datetime || "—"],
    ["日界", `23:00 换日；晚子时进日：${cast.late_rat_forward ? "是" : "否"}`],
    ["起卦用日", cast.day_used_for_pillar || "—"],
    ["月令", mc.branch ? `${mc.jie || ""}后 ${mc.branch}月` : "—"],
    ["日柱", dp.ganzhi || "—"],
    ["旬空", (cast.xunkong || []).join("、") || "无"],
    ["月破", (cast.month_po || []).join("、") || "无"],
    ["六神起", cast.liushen_start || "—"],
    ["卦宫五行", `本卦卦宫五行为我（${ben.palace || "—"}宫${ben.palace_element || ""}）；变卦六亲仍以本卦卦宫为准`],
    ["动变取机", `${mp.type || "—"}（动爻 ${moving.join("、") || "无"}）`],
  ];

  const conv = (meta && meta.conventions) || {};
  const convItems = Object.entries(conv).map(([k, v]) => `<li><b>${esc(k)}</b>${esc(v)}</li>`).join("");

  const warn = state.simulated
    ? '<div class="warn-box"><p><strong>提示</strong>本次六爻由本页程序模拟掷币生成，仅供演示；正式占问请以亲手掷币结果为准。</p></div>'
    : "";

  const title = `六爻纳甲 · ${ben.full_name || ""}`;
  const gz = moving.length ? `之 ${bian.full_name || ""}` : (ben.name ? "静卦" : "");

  return `<section class="card result-head">
    <div class="head-row">
      <div>
        <h2 class="result-title"><span>${esc(title)}</span>${gz ? `<span class="gz">${esc(gz)}</span>` : ""}</h2>
        <div class="result-sub">${esc([l.category, l.question].filter(Boolean).join(" · ") || "京房八宫 · 纳甲装卦")}</div>
      </div>
      <div class="action-bar">
        <button type="button" class="btn btn-sm" data-action="ly-copy-json">复制 JSON</button>
        <button type="button" class="btn btn-sm" data-action="ly-download-json">下载 JSON</button>
      </div>
    </div>
    ${warn}
    <div class="stat-grid">${stats.map(([k, v]) => `<div class="stat"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</div>
    <details class="fold">
      <summary>起卦与装卦口径</summary>
      <div class="fold-body">
        <div class="kv-grid">${kv.map(([k, v]) => `<div class="kv"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</div>
        ${convItems ? `<ul class="conv-list">${convItems}</ul>` : ""}
        <p class="disclaimer-note">以上为六爻装卦事实，不含自动吉凶断语；术数属传统文化范畴，非科学预测，仅供文化研究与自我反思。</p>
      </div>
    </details>
  </section>`;
}

// ---------------------------------------------------------------------------
// 渲染：卦象（本卦 / 变卦）
// ---------------------------------------------------------------------------

function renderGuaCards(l) {
  const ben = l.ben_gua || {};
  const bian = l.bian_gua || {};
  const mp = l.moving_pattern || {};
  const moving = l.moving_lines || [];
  const special = ben.special || [];

  return `<section class="card">
    <div class="sec-head">
      <h3 class="sec-title">卦象：本卦与变卦</h3>
      <span class="sec-sub">${esc(l.system || "")}</span>
    </div>
    <div class="gua-cards">
      <div class="gua-card is-ben">
        <div class="gua-card-head">
          <span class="gua-name">${esc(ben.full_name || "")}（${esc(ben.name || "")}）</span>
          <span class="gua-meta">上${esc(ben.upper || "")}下${esc(ben.lower || "")} · ${esc(ben.palace || "")}宫${esc(ben.palace_element || "")} · ${esc(ben.stage || "")}</span>
        </div>
        <div class="chips" style="margin-bottom:8px">
          <span class="chip chip-rel"><b>世</b>第 ${esc(ben.shi)} 爻</span>
          <span class="chip chip-rel"><b>应</b>第 ${esc(ben.ying)} 爻</span>
          ${special.map((s) => `<span class="tag tag-soft">${esc(s)}</span>`).join("")}
        </div>
        <div class="yp-label">卦辞</div>
        <div class="gua-ci">${esc(ben.gua_ci || "—")}</div>
        <div class="yp-label" style="margin-top:8px">大象</div>
        <div class="gua-ci">${esc(ben.daxiang || "—")}</div>
      </div>
      <div class="gua-card is-bian">
        <div class="gua-card-head">
          <span class="gua-name">${esc(bian.full_name || "")}（${esc(bian.name || "")}）</span>
          <span class="gua-meta">上${esc(bian.upper || "")}下${esc(bian.lower || "")} · ${esc(bian.palace || "")}宫${esc(bian.palace_element || "")} · ${esc(bian.stage || "")}</span>
        </div>
        <div class="chips" style="margin-bottom:8px">
          <span class="chip chip-rel"><b>动爻</b>${moving.join("、") || "无"}</span>
          <span class="chip chip-rel"><b>取机</b>${esc(mp.type || "—")}</span>
        </div>
        <div class="yp-label">卦辞</div>
        <div class="gua-ci">${esc(bian.gua_ci || "—")}</div>
        ${bian.note ? `<p class="note-line">${esc(bian.note)}</p>` : ""}
      </div>
    </div>
  </section>`;
}

// ---------------------------------------------------------------------------
// 渲染：用神与取机
// ---------------------------------------------------------------------------

function renderYongShen(l) {
  const ys = l.yongshen || {};
  const rule = l.yongshen_rule || {};
  const cast = l.cast || {};
  const mp = l.moving_pattern || {};
  const primary = ys.primary || rule.primary || [];
  const secondary = ys.secondary || rule.secondary || [];
  const lines = ys.lines || [];
  const rel = ys.shen_relations || null;
  const fushen = (ys.fushen && ys.fushen.length ? ys.fushen : l.fushen) || [];
  const mc = cast.month_command || {};
  const ms = cast.month_states || {};

  const relPairs = rel
    ? [["用神", rel["用神六亲"], rel["用神五行"]], ["原神", rel["原神"], rel["原神五行"]], ["忌神", rel["忌神"], rel["忌神五行"]], ["仇神", rel["仇神"], rel["仇神五行"]]]
    : [];

  const yong = `<div class="yong-panel">
    <div class="yp-line">
      <span class="yp-label">用神</span>
      ${primary.length ? primary.map((t) => `<span class="yp-tag is-primary">${esc(t)}</span>`).join("") : '<span class="empty-inline">—</span>'}
      ${secondary.length ? `<span class="yp-label">辅神</span>${secondary.map((t) => `<span class="yp-tag">${esc(t)}</span>`).join("")}` : ""}
      ${l.category ? `<span class="hint">问事类别：${esc(l.category)}</span>` : ""}
    </div>
    <div class="yp-line">
      <span class="yp-label">用神所在</span>
      <span>${lines.length ? `第 ${lines.map((n) => esc(n)).join("、")} 爻` : "卦中不见用神，可参伏神"}</span>
    </div>
    ${relPairs.length ? `<div class="yp-line"><span class="yp-label">生克角色</span><span class="chips">${relPairs.map(([k, qin, wx]) => `<span class="chip chip-rel"><b>${k}</b>${esc(qin || "—")}（${esc(wx || "—")}）</span>`).join("")}</span></div>` : ""}
    ${fushen.length ? `<div class="yp-line"><span class="yp-label">伏神</span><span class="chips">${fushen.map((f) => `<span class="chip chip-rel"><b>${esc(f.qin || "")} ${esc(f.najia || "")}（${esc(f.element || "")}）</b>伏第 ${esc(f.line)} 爻${f.under_flying ? ` ${esc(f.under_flying.qin || "")} ${esc(f.under_flying.najia || "")}（${esc(f.under_flying.element || "")}）` : ""}下</span>`).join("")}</span></div>` : ""}
    ${ys.note || rule.note ? `<p class="yp-note">${esc(ys.note || rule.note)}</p>` : ""}
  </div>`;

  return `<section class="card">
    <div class="sec-head">
      <h3 class="sec-title">用神与取机</h3>
      <span class="sec-sub">用神为事之主 · 月令定旺衰 · 不自动判吉凶</span>
    </div>
    ${yong}
    <div class="panel-title" style="margin-top:14px">月令旺衰 <small>${esc(mc.jie || "")}后 ${esc(mc.branch || "")}月 · 五行状态</small></div>
    <div class="chips">${WX_ORDER.map((el) => `<span class="chip"><b>${el}</b>${esc(ms[el] || "—")}</span>`).join("")}</div>
    <div class="panel-title" style="margin-top:14px">动变取机 <small>独发 · 独静 · 多爻动 · 全静 · 全动</small></div>
    <div class="chips">
      <span class="chip chip-rel"><b>动变</b>${esc(mp.type || "—")}</span>
      <span class="chip chip-rel"><b>动爻</b>${(mp.moving_lines || []).join("、") || "无"}</span>
      <span class="chip chip-rel"><b>静爻</b>${(mp.static_lines || []).join("、") || "无"}</span>
      ${mp.focus_line ? `<span class="chip chip-rel"><b>取机</b>第 ${esc(mp.focus_line)} 爻</span>` : ""}
    </div>
    ${mp.note ? `<p class="note-line">${esc(mp.note)}</p>` : ""}
    ${mp.classical_note ? `<p class="note-line">${esc(mp.classical_note)}</p>` : ""}
  </section>`;
}

// ---------------------------------------------------------------------------
// 渲染：六爻排盘表
// ---------------------------------------------------------------------------

function flagClass(text) {
  const s = String(text || "");
  if (/(破|冲|空|墓|绝|刑|害|克|退|泄|伏吟|制)/.test(s)) return "flag flag-rel";
  if (/(合|临|生|进)/.test(s)) return "flag flag-good";
  return "flag";
}

function flagHtml(text) {
  return `<span class="${flagClass(text)}">${esc(text)}</span>`;
}

function renderLyTable(l) {
  const ben = l.ben_gua || {};
  const cast = l.cast || {};
  const ysLines = (l.yongshen && l.yongshen.lines) || [];
  const fushen = (l.yongshen && l.yongshen.fushen && l.yongshen.fushen.length ? l.yongshen.fushen : l.fushen) || [];
  const mc = cast.month_command || {};
  const lines = [...(l.lines || [])].sort((a, b) => b.line - a.line);

  const rows = lines.map((row) => {
    const elCls = EL_CLASS[row.element] || "";
    const isMove = !!row.moving;
    const isYong = ysLines.includes(row.line);
    const f = fushen.find((x) => x.line === row.line);
    const yin = row.yinyang === "阴";
    const yao = `<span class="yao-glyph" aria-hidden="true">${yin ? "<i></i><i></i>" : "<i></i>"}</span>`;
    const badges = [];
    if (row.shi) badges.push('<span class="badge badge-shi">世</span>');
    if (row.ying) badges.push('<span class="badge badge-ying">应</span>');
    if (isYong) badges.push('<span class="badge badge-yong">用</span>');
    if (isMove) badges.push('<span class="badge badge-move">动</span>');
    const flags = (row.flags || []).map(flagHtml).join("");

    const uf = f && f.under_flying ? f.under_flying : null;
    const fuTip = f
      ? `伏神：${esc(f.qin || "")} ${esc(f.najia || "")}（${esc(f.element || "")}）伏于本爻 ${esc((uf && uf.qin) || "")} ${esc((uf && uf.najia) || "")}（${esc((uf && uf.element) || "")}）下`
      : "";
    const fuHtml = f
      ? `<span class="fu-tag" data-tip="${fuTip}">${esc(f.qin || "")} <b>${esc(f.najia || "")}</b><small>${esc(f.element || "")}</small></span>`
      : "";

    const mainHtml = `<span class="ly-main">
      <span class="ly-qin ${elCls ? "el-" + elCls : ""}">${esc(row.qin || "")}</span>
      <span class="ly-najia">${esc(row.najia || "")}<small class="${elCls ? "el-" + elCls : ""}">${esc(row.element || "")}</small></span>
      <span class="ly-state" data-tip="爻值 ${esc(row.value)}（${esc(VALUE_NAMES[row.value] || "")}）">${esc(row.value)}</span>
      ${yao}
      <span class="ly-badges">${badges.join("")}</span>
      ${flags}
      ${row.month_state ? `<span class="ly-state" data-tip="月令状态（${esc(mc.branch || "")}月）">${esc(row.month_state)}</span>` : ""}
    </span>`;

    let changedHtml = '<span class="ly-none">—</span>';
    if (row.changed) {
      const ch = row.changed;
      const cCls = EL_CLASS[ch.element] || "";
      const cYao = `<span class="yao-glyph" aria-hidden="true">${row.yinyang === "阳" ? "<i></i><i></i>" : "<i></i>"}</span>`;
      const cBadges = [
        ...(ch.relation_to_original || []).map(flagHtml),
        ...(ch.flags || []).map(flagHtml),
        ch.advance_retreat
          ? `<span class="flag ${ch.advance_retreat === "进神" ? "flag-good" : "flag-rel"}">${esc(ch.advance_retreat)}</span>`
          : "",
        ch.month_state ? `<span class="ly-state">${esc(ch.month_state)}</span>` : "",
      ].join("");
      changedHtml = `<span class="ly-arrow">→</span>
        <span class="ly-qin ${cCls ? "el-" + cCls : ""}">${esc(ch.qin || "")}</span>
        <span class="ly-najia">${esc(ch.najia || "")}<small class="${cCls ? "el-" + cCls : ""}">${esc(ch.element || "")}</small></span>
        ${cYao}
        <span class="ly-badges">${cBadges}</span>`;
    }

    return `<div class="ly-row${isMove ? " is-moving" : ""}${isYong ? " is-yong" : ""}">
      <span class="ly-shen">${esc(row.liushen || "")}<span class="hint" style="display:block;font-size:10px;line-height:1.2">${esc(LINE_POS_YAO[row.line - 1] || "")}</span></span>
      <span class="ly-fu">${fuHtml}</span>
      ${mainHtml}
      <span class="ly-changed">${changedHtml}</span>
    </div>`;
  }).join("");

  return `<section class="card">
    <div class="sec-head">
      <h3 class="sec-title">六爻排盘</h3>
      <span class="sec-sub">自上爻至初爻 · 本卦六亲以${esc(ben.palace || "")}宫${esc(ben.palace_element || "")}为我</span>
    </div>
    <div class="ly-table-wrap">
      <div class="ly-table" aria-label="六爻排盘表">
        <div class="ly-head"><span>六神</span><span>伏神</span><span>本卦 · 六亲 / 纳甲 / 爻象</span><span>变卦 · 六亲 / 纳甲 / 爻象</span></div>
        ${rows || '<span class="empty-inline">—</span>'}
      </div>
    </div>
    <p class="note-line">读法：每行依次为六神（附爻位）、伏神、本卦（六亲、纳甲地支与五行、爻值、爻象、世应/用神/动爻与月日标记）与变卦（动爻所化六亲纳甲、变爻爻象及回头生克）。爻值 6 老阴（×，动）、7 少阳、8 少阴、9 老阳（○，动）；月令状态为五行在月建之旺相休囚死。</p>
  </section>`;
}

// ---------------------------------------------------------------------------
// 渲染：动爻爻辞
// ---------------------------------------------------------------------------

function renderMovingYao(l) {
  const mp = l.moving_pattern || {};
  const list = l.moving_yao || [];
  const moving = l.moving_lines || [];
  return `<section class="card">
    <div class="sec-head">
      <h3 class="sec-title">动爻爻辞</h3>
      <span class="sec-sub">${esc(mp.type || "")}${moving.length ? ` · 动爻 ${moving.join("、")}` : ""}</span>
    </div>
    ${list.length
      ? `<div class="moving-list">${list.map((m) => `<div class="moving-item">
          <div class="moving-item-head"><span class="badge badge-move">动</span>第 ${esc(m.line)} 爻（${esc(LINE_POS_YAO[m.line - 1] || "")}）<span class="tag tag-soft">${esc(m.ben_qin || "")} → ${esc(m.bian_qin || "")}</span></div>
          <p><span class="mv-label">本卦爻辞</span>${esc(m.ben_yao || "—")}</p>
          <p><span class="mv-label">变卦爻辞</span>${esc(m.bian_yao || "—")}</p>
        </div>`).join("")}</div>`
      : '<p class="note-line">六爻安静，无动爻爻辞；以本卦卦辞、世应、用神旺衰与日月冲合为参。</p>'}
  </section>`;
}

// ---------------------------------------------------------------------------
// 渲染：三合、反吟伏吟与断卦提示
// ---------------------------------------------------------------------------

function sanheEntryText(e) {
  const occ = (e.occurrences || []).map((o) => {
    const bits = [o.source || ""];
    if (o.line != null) bits.push(`第${o.line}爻`);
    if (o.qin) bits.push(o.qin);
    if (o.moving) bits.push("动");
    (o.flags || []).forEach((f) => bits.push(f));
    return bits.filter(Boolean).join("·");
  }).join("，");
  return `${e.branch || ""}：${occ}`;
}

function renderSanheCard(l) {
  const sh = l.sanhe || {};
  const cands = sh.candidates || [];
  const inc = sh.incomplete || [];
  const ff = l.fanfu || {};

  const candHtml = cands.map((c) => `<div class="sanhe-card">
    <div class="sanhe-head">
      <b>${esc(c.group || "")}</b>
      <span class="tag tag-soft">${esc(c.mode || "")}</span>
      ${c.status ? `<span class="flag flag-rel">${esc(c.status)}</span>` : ""}
      ${c.shi_in_group ? '<span class="badge badge-shi">世在局</span>' : ""}
      ${c.yong_in_group ? '<span class="badge badge-yong">用神在局</span>' : ""}
    </div>
    <div class="sanhe-meta">
      <div>成局依据：${esc(c.basis || "—")} · 涉及爻：${esc((c.involved_lines || []).join("、") || "—")}${c.shi_relation ? ` · 与世爻：${esc(c.shi_relation)}` : ""}</div>
      <div>${(c.entries || []).map((e) => esc(sanheEntryText(e))).join("；")}</div>
      ${(c.conditions || []).length ? `<div>条件：${esc(c.conditions.join("；"))}</div>` : ""}
    </div>
    ${c.note ? `<div class="sanhe-note">${esc(c.note)}</div>` : ""}
  </div>`).join("");

  const incHtml = inc.map((x) => `<div class="sanhe-card">
    <div class="sanhe-head">
      <b>${esc(x.group || "")}</b>
      <span class="tag tag-soft">虚三待用</span>
      ${x.status ? `<span class="flag">${esc(x.status)}</span>` : ""}
    </div>
    <div class="sanhe-meta">已见：${esc((x.present || []).join("、") || "—")} · 缺：${esc(x.missing || "—")}</div>
    ${x.note ? `<div class="sanhe-note">${esc(x.note)}</div>` : ""}
  </div>`).join("");

  const ffItems = [ff.inner, ff.outer].filter(Boolean);
  const ffHtml = ffItems.length
    ? `<div class="chips">${ffItems.map((f) => `<span class="chip chip-rel"><b>${esc(f.label || "")}${esc(f.type || "")}</b>${esc(f.original_trigram || "")}（${esc((f.original_branches || []).join(""))}）→ ${esc(f.changed_trigram || "")}（${esc((f.changed_branches || []).join(""))}）</span>`).join("")}</div>`
    : '<span class="empty-inline">未见卦变反吟 / 伏吟（单爻化回头冲克另列于变爻关系）</span>';

  const notes = l.notes || [];
  return `<section class="card">
    <div class="sec-head">
      <h3 class="sec-title">三合、反吟伏吟与断卦提示</h3>
      <span class="sec-sub">结构候选，不自动断吉凶</span>
    </div>
    <div class="panel-title">三合候选 <small>${cands.length} 组</small></div>
    ${candHtml ? `<div class="sanhe-list">${candHtml}</div>` : '<p class="note-line">未见三合成局候选。</p>'}
    ${incHtml ? `<div class="panel-title" style="margin-top:12px">虚三待用 <small>${inc.length} 组</small></div><div class="sanhe-list">${incHtml}</div>` : ""}
    <p class="note-line"><b>规则：</b>${esc(sh.rule || "—")}</p>
    ${sh.classical_note ? `<p class="note-line">${esc(sh.classical_note)}</p>` : ""}
    ${sh.disclaimer ? `<p class="disclaimer-note">${esc(sh.disclaimer)}</p>` : ""}

    <div class="panel-title" style="margin-top:14px">反吟伏吟 <small>卦变层面</small></div>
    ${ffHtml}

    ${notes.length ? `<div class="panel-title" style="margin-top:14px">断卦提示</div><ul class="rule-list">${notes.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>` : ""}
    <p class="disclaimer-note">以上为六爻装卦与结构事实，不含自动吉凶断语；术数属传统文化范畴，非科学预测，仅供文化研究与自我反思。</p>
  </section>`;
}

// ---------------------------------------------------------------------------
// 交互
// ---------------------------------------------------------------------------

function onLiuyaoClick(e) {
  const target = e.target instanceof Element ? e.target : null;
  if (!target) return;
  const btn = target.closest("[data-action]");
  if (!btn || !state.data) return;
  const action = btn.dataset.action;
  const full = () => JSON.stringify(state.result || { liuyao: state.data, meta: state.meta }, null, 2);

  if (action === "ly-copy-json") {
    copyText(full())
      .then(() => toast("已复制六爻排盘 JSON"))
      .catch((err) => toast((err && err.message) || "复制失败", { error: true }));
  } else if (action === "ly-download-json") {
    const stamp = String((state.data.cast && state.data.cast.datetime) || "").replace(/[^\d]/g, "").slice(0, 12);
    const filename = `sanming-liuyao-${stamp || "output"}.json`;
    downloadText(filename, full());
    toast(`已开始下载 ${filename}`);
  }
}

