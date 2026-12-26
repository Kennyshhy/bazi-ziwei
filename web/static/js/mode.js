// 三命合参 · 进入模式（全局模式 / 询问者对话模式）与本地口令
// 说明：全局模式密码只是保存在本机浏览器里的「界面锁」（加盐 SHA-256 摘要），
// 不加密任何排盘数据，也不能替代系统账户；能使用此电脑或开发者工具的人仍可绕过。

import { $, $$, esc, toast } from "./util.js";

const AUTH_KEY = "sm-global-auth";
const HASH_PREFIX = "sanming-global-v1:";
const MIN_PW = 4;
const MAX_PW = 64;
const MODE_NAMES = { global: "全局模式", querent: "询问者对话模式" };

let currentMode = null; // null | "querent" | "global"
let memAuth = null; // localStorage 不可用时的内存回退
let gateOpen = false;
let gateClosable = false;
let gateView = "choose";
const listeners = new Set();
const els = { gate: null, body: null, title: null, close: null, badge: null, badgeText: null };

// ---------------------------------------------------------------------------
// 摘要（crypto.subtle，失败时退回纯 JS SHA-256）
// ---------------------------------------------------------------------------

const SHA256_K = [
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
];

function hexFromBytes(bytes) {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

function rotr(x, n) {
  return ((x >>> n) | (x << (32 - n))) >>> 0;
}

/** 纯 JS SHA-256（仅用于 crypto.subtle 不可用或失败时的回退）。输入 Uint8Array，返回十六进制串。 */
function sha256FallbackHex(data) {
  const h = [
    0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
    0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
  ];
  const len = data.length;
  const padded = new Uint8Array((((len + 8) >> 6) + 1) << 6);
  padded.set(data);
  padded[len] = 0x80;
  const dv = new DataView(padded.buffer);
  const bits = len * 8;
  dv.setUint32(padded.length - 8, Math.floor(bits / 0x100000000), false);
  dv.setUint32(padded.length - 4, bits >>> 0, false);

  const w = new Uint32Array(64);
  for (let off = 0; off < padded.length; off += 64) {
    for (let i = 0; i < 16; i++) w[i] = dv.getUint32(off + i * 4, false);
    for (let i = 16; i < 64; i++) {
      const s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >>> 3);
      const s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
    }
    let [a, b, c, d, e, f, g, hh] = h;
    for (let i = 0; i < 64; i++) {
      const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const ch = (e & f) ^ (~e & g);
      const t1 = (hh + S1 + ch + SHA256_K[i] + w[i]) >>> 0;
      const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const t2 = (S0 + maj) >>> 0;
      hh = g;
      g = f;
      f = e;
      e = (d + t1) >>> 0;
      d = c;
      c = b;
      b = a;
      a = (t1 + t2) >>> 0;
    }
    h[0] = (h[0] + a) >>> 0;
    h[1] = (h[1] + b) >>> 0;
    h[2] = (h[2] + c) >>> 0;
    h[3] = (h[3] + d) >>> 0;
    h[4] = (h[4] + e) >>> 0;
    h[5] = (h[5] + f) >>> 0;
    h[6] = (h[6] + g) >>> 0;
    h[7] = (h[7] + hh) >>> 0;
  }
  return h.map((x) => (x >>> 0).toString(16).padStart(8, "0")).join("");
}

async function sha256Hex(text) {
  const data = new TextEncoder().encode(text);
  if (globalThis.crypto && globalThis.crypto.subtle && typeof globalThis.crypto.subtle.digest === "function") {
    try {
      const buf = await globalThis.crypto.subtle.digest("SHA-256", data);
      return hexFromBytes(new Uint8Array(buf));
    } catch (_) {
      /* 某些环境（非安全上下文等）会拒绝，改用纯 JS 回退 */
    }
  }
  return sha256FallbackHex(data);
}

function makeSalt() {
  const bytes = new Uint8Array(16);
  if (globalThis.crypto && typeof globalThis.crypto.getRandomValues === "function") {
    globalThis.crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
  }
  return hexFromBytes(bytes);
}

// ---------------------------------------------------------------------------
// 本地口令记录（localStorage["sm-global-auth"]，仅一项；清除站点数据即清除）
// ---------------------------------------------------------------------------

function readAuth() {
  if (memAuth) return memAuth;
  try {
    const raw = localStorage.getItem(AUTH_KEY);
    if (!raw) return null;
    const obj = JSON.parse(raw);
    if (obj && obj.v === 1 && typeof obj.salt === "string" && typeof obj.hash === "string" && obj.salt && obj.hash) {
      return obj;
    }
  } catch (_) {
    /* 本地存储不可用或内容损坏，按未设置处理 */
  }
  return null;
}

function writeAuth(obj) {
  memAuth = obj;
  try {
    localStorage.setItem(AUTH_KEY, JSON.stringify(obj));
    return { persisted: true };
  } catch (_) {
    return { persisted: false };
  }
}

function clearAuth() {
  memAuth = null;
  try {
    localStorage.removeItem(AUTH_KEY);
  } catch (_) {
    /* 忽略 */
  }
}

// ---------------------------------------------------------------------------
// 模式状态
// ---------------------------------------------------------------------------

export function getMode() {
  return currentMode;
}

export function isGlobal() {
  return currentMode === "global";
}

export function onModeChange(fn) {
  if (typeof fn === "function") listeners.add(fn);
  return () => listeners.delete(fn);
}

function setMode(next) {
  if (next !== "global" && next !== "querent") return;
  const prev = currentMode;
  currentMode = next;
  applyModeUI();
  listeners.forEach((fn) => {
    try {
      fn(next, prev);
    } catch (err) {
      console.error("[sanming] mode listener failed:", err);
    }
  });
}

function applyModeUI() {
  const root = document.documentElement;
  root.dataset.mode = currentMode || "none";
  const global = currentMode === "global";
  $$(".tab[data-tab]").forEach((tab) => {
    if (tab.dataset.tab === "chart") return;
    tab.hidden = !global;
  });
  if (els.badge) {
    els.badge.dataset.mode = currentMode || "none";
    const name = currentMode ? MODE_NAMES[currentMode] : "未选择模式";
    const label = currentMode ? (global ? "全局模式" : "询问者") : "选模式";
    if (els.badgeText) els.badgeText.textContent = label;
    els.badge.title = `当前：${name}；点击切换进入模式`;
    els.badge.setAttribute("aria-label", `当前：${name}；点击切换进入模式`);
  }
}

// ---------------------------------------------------------------------------
// 模式门禁弹层
// ---------------------------------------------------------------------------

function gateChooseHtml() {
  const cur = currentMode ? `<p class="mode-current">当前模式：${esc(MODE_NAMES[currentMode])}</p>` : "";
  return `
    <p class="mode-intro">开始排盘前，请先选择本次会话的模式。两种模式使用同一份由本机脚本排出的盘，只是展示方式不同；切换模式不会重新起卦，也不会改写已排出的盘。</p>
    <div class="mode-choices">
      <button type="button" class="mode-choice" data-mode-pick="global">
        <span class="mode-choice-title">全局模式<em class="mode-lock">需密码</em></span>
        <span class="mode-choice-desc">完整盘面与工具：四柱、十神、藏干、大运流年、紫微十二宫、格局、事实单与 JSON 导出、AI 解读与《大明王朝1566》角色匹配，以及梅花易数、六爻纳甲、古籍典藏全部标签。</span>
        <span class="mode-choice-meta">首次进入要设置密码，之后每次进入凭密码开启。</span>
      </button>
      <button type="button" class="mode-choice" data-mode-pick="querent">
        <span class="mode-choice-title">询问者对话模式</span>
        <span class="mode-choice-desc">逐步问答收集出生信息；右侧只给纯文字事实摘要与七项辅助格子，不显示技术盘面，也不显示梅花／六爻／古籍。</span>
        <span class="mode-choice-meta">不需要密码。询问者模式不接入 AI，不会自动写吉凶断语。</span>
      </button>
    </div>
    <p class="mode-note">全局模式的密码只保存在本机浏览器，以加盐摘要形式存放，仅作界面锁：不加密任何数据，不能替代系统账户，也无法阻止能使用此电脑或开发者工具的人。出生信息只在本机由 Python 脚本处理，不上传网络；全局模式的「AI 解读」只有在你点击生成时才会把排盘事实单发给你设置的 AI 接口。</p>
    ${cur}`;
}

function gateSetupHtml() {
  return `
    <form class="mode-form" id="modeGateForm" autocomplete="off" novalidate>
      <p class="mode-intro">首次进入全局模式，请先设置一个本机密码（${MIN_PW}–${MAX_PW} 位）。这个密码只用来开启页面上的全局界面，不加密排盘数据。</p>
      <label class="label" for="modePw1">设置密码</label>
      <input class="input" type="password" id="modePw1" maxlength="${MAX_PW}" autocomplete="new-password" aria-label="设置全局模式密码">
      <label class="label" for="modePw2">再输一次</label>
      <input class="input" type="password" id="modePw2" maxlength="${MAX_PW}" autocomplete="new-password" aria-label="再次输入全局模式密码">
      <p class="mode-err" id="modeErr" role="alert" hidden></p>
      <div class="mode-actions">
        <button type="button" class="btn btn-ghost" data-mode-act="back">返回选择</button>
        <button type="submit" class="btn btn-primary" id="modeSubmit">设置密码并进入</button>
      </div>
      <p class="mode-note">密码仅作本地界面锁：加盐 SHA-256 摘要存在浏览器 localStorage（键 sm-global-auth），不加密数据，可通过开发者工具绕过，也不能替代系统账户。请勿使用你的重要密码。清除浏览器站点数据会同时清除此密码。</p>
    </form>`;
}

function gateVerifyHtml() {
  return `
    <form class="mode-form" id="modeGateForm" autocomplete="off" novalidate>
      <p class="mode-intro">进入全局模式需要输入本机设置的密码。</p>
      <label class="label" for="modePw">全局模式密码</label>
      <input class="input" type="password" id="modePw" maxlength="${MAX_PW}" autocomplete="current-password" aria-label="全局模式密码">
      <p class="mode-err" id="modeErr" role="alert" hidden></p>
      <div class="mode-actions">
        <button type="button" class="btn btn-ghost" data-mode-act="back">返回选择</button>
        <button type="submit" class="btn btn-primary" id="modeSubmit">解锁并进入</button>
      </div>
      <div class="mode-actions mode-actions-sub">
        <button type="button" class="link-btn" data-mode-act="reset">忘记密码？清除本地密码重设</button>
      </div>
      <p class="mode-note">只在当前浏览器本地校验，没有输错次数锁定。密码只是界面锁，不能阻止能访问此电脑或开发者工具的人。</p>
    </form>`;
}

function gateResetHtml() {
  return `
    <p class="mode-intro">确认清除本机浏览器里保存的全局模式密码摘要吗？清除后任何能打开此页面的人都可以重新设置密码——这只是界面锁，不是账户安全。</p>
    <div class="mode-actions">
      <button type="button" class="btn btn-ghost" data-mode-act="back-verify">取消</button>
      <button type="button" class="btn btn-primary" data-mode-act="confirm-reset">确认清除并重设</button>
    </div>`;
}

function renderGate(view) {
  if (!els.gate || !els.body) return;
  gateView = view;
  let title = "选择进入模式";
  let html = "";
  if (view === "setup") {
    title = "设置全局模式密码";
    html = gateSetupHtml();
  } else if (view === "verify") {
    title = "输入全局模式密码";
    html = gateVerifyHtml();
  } else if (view === "reset") {
    title = "清除本地密码";
    html = gateResetHtml();
  } else {
    title = currentMode ? "切换进入模式" : "选择进入模式";
    html = gateChooseHtml();
  }
  if (els.title) els.title.textContent = title;
  els.body.innerHTML = html;
  if (els.close) els.close.hidden = !gateClosable;
  const target = els.body.querySelector("input[type=password], input, textarea")
    || els.body.querySelector(".mode-choice, .btn-primary, button");
  if (target && typeof target.focus === "function") {
    try {
      target.focus({ preventScroll: true });
    } catch (_) {
      target.focus();
    }
  }
}

export function openModeGate({ closable = true } = {}) {
  if (!els.gate) return;
  gateOpen = true;
  gateClosable = !!closable && currentMode !== null;
  els.gate.hidden = false;
  renderGate("choose");
  document.body.style.overflow = "hidden";
}

export function closeModeGate() {
  if (!gateOpen || !gateClosable || !els.gate) return;
  gateOpen = false;
  els.gate.hidden = true;
  const modal = $("#modal");
  document.body.style.overflow = modal && !modal.hidden ? "hidden" : "";
  if (els.badge && typeof els.badge.focus === "function") {
    try {
      els.badge.focus({ preventScroll: true });
    } catch (_) {
      /* 忽略 */
    }
  }
}

function showGateError(message) {
  const el = $("#modeErr");
  if (!el) return;
  el.textContent = message;
  el.hidden = false;
}

function finishGate(nextMode, message) {
  gateClosable = true;
  setMode(nextMode);
  closeModeGate();
  if (message) toast(message);
}

async function handleGatePick(pick) {
  if (pick === "querent") {
    finishGate("querent", "已进入询问者对话模式");
    return;
  }
  if (pick === "global") {
    if (currentMode === "global") {
      closeModeGate();
      return;
    }
    renderGate(readAuth() ? "verify" : "setup");
  }
}

async function handleGateAct(act) {
  if (act === "back") {
    renderGate("choose");
    return;
  }
  if (act === "reset") {
    renderGate("reset");
    return;
  }
  if (act === "back-verify") {
    renderGate(readAuth() ? "verify" : "setup");
    return;
  }
  if (act === "confirm-reset") {
    clearAuth();
    renderGate("setup");
    toast("已清除本地密码，请设置新密码");
  }
}

async function handleSetupSubmit() {
  const p1El = $("#modePw1");
  const p2El = $("#modePw2");
  if (!p1El || !p2El) return;
  const p1 = p1El.value;
  const p2 = p2El.value;
  if (!p1.trim()) {
    showGateError("密码不能为空。");
    return;
  }
  if (p1.length < MIN_PW) {
    showGateError(`密码至少 ${MIN_PW} 位。`);
    return;
  }
  if (p1.length > MAX_PW) {
    showGateError(`密码最多 ${MAX_PW} 位。`);
    return;
  }
  if (p1 !== p2) {
    showGateError("两次输入的密码不一致。");
    if (p2El) {
      p2El.value = "";
      p2El.focus();
    }
    return;
  }
  const btn = $("#modeSubmit");
  if (btn) btn.disabled = true;
  try {
    const salt = makeSalt();
    const hash = await sha256Hex(`${HASH_PREFIX}${salt}:${p1}`);
    const res = writeAuth({ v: 1, salt, hash, createdAt: Date.now() });
    if (!res.persisted) {
      toast("浏览器禁止本地存储：密码仅在本次页面有效，刷新后需重设", { error: true, ms: 3200 });
    }
    finishGate("global", "全局模式已开启");
  } catch (err) {
    showGateError(`无法保存密码：${(err && err.message) || "未知错误"}`);
    if (btn) btn.disabled = false;
  }
}

async function handleVerifySubmit() {
  const pwEl = $("#modePw");
  if (!pwEl) return;
  const auth = readAuth();
  if (!auth) {
    renderGate("setup");
    return;
  }
  const btn = $("#modeSubmit");
  if (btn) btn.disabled = true;
  try {
    const hash = await sha256Hex(`${HASH_PREFIX}${auth.salt}:${pwEl.value}`);
    if (hash !== auth.hash) {
      showGateError("密码不正确，请重试。");
      if (btn) btn.disabled = false;
      pwEl.value = "";
      pwEl.focus();
      return;
    }
    finishGate("global", "全局模式已开启");
  } catch (err) {
    showGateError(`校验失败：${(err && err.message) || "未知错误"}`);
    if (btn) btn.disabled = false;
  }
}

function onGateClick(e) {
  const t = e.target instanceof Element ? e.target : null;
  if (!t) return;
  const pick = t.closest("[data-mode-pick]");
  if (pick) {
    handleGatePick(pick.dataset.modePick);
    return;
  }
  const act = t.closest("[data-mode-act]");
  if (act) handleGateAct(act.dataset.modeAct);
}

function onGateSubmit(e) {
  e.preventDefault();
  if (gateView === "setup") {
    handleSetupSubmit();
    return;
  }
  if (gateView === "verify") handleVerifySubmit();
}

// ---------------------------------------------------------------------------
// 初始化
// ---------------------------------------------------------------------------

export function initMode() {
  els.gate = $("#modeGate");
  els.body = $("#modeGateBody");
  els.title = $("#modeGateTitle");
  els.close = $("#modeGateClose");
  els.badge = $("#modeBadge");
  els.badgeText = $("#modeBadgeText");

  if (els.badge) {
    els.badge.addEventListener("click", () => {
      if (!gateOpen) openModeGate({ closable: true });
    });
  }
  if (els.gate) {
    els.gate.addEventListener("click", onGateClick);
    els.gate.addEventListener("submit", onGateSubmit);
    if (els.close) {
      els.close.addEventListener("click", () => closeModeGate());
    }
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && gateOpen && gateClosable) closeModeGate();
    });
  }

  applyModeUI();
  // 本次会话尚未选模式：先弹门禁，选完模式再排盘
  if (!currentMode) openModeGate({ closable: false });
}
