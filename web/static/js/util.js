// 三命合参 · 前端公共工具（纯 ES 模块，无第三方依赖）

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

/** HTML 转义：所有来自脚本/用户的数据在拼接进 innerHTML 前都必须经过这里 */
export function esc(value) {
  if (value === null || value === undefined) return "";
  return String(value).replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}

/** 只允许 http(s) 链接用于 href */
export function safeUrl(url) {
  const s = String(url || "").trim();
  return /^https?:\/\//i.test(s) ? s : "";
}

// ---------------------------------------------------------------------------
// 网络
// ---------------------------------------------------------------------------

async function readJson(res) {
  let data = null;
  try {
    data = await res.json();
  } catch (_) {
    data = null;
  }
  if (!res.ok) {
    const msg = data && data.error ? data.error : `请求失败（HTTP ${res.status}）`;
    throw new Error(msg);
  }
  return data;
}

export async function getJSON(url) {
  let res;
  try {
    res = await fetch(url, { headers: { Accept: "application/json" } });
  } catch (err) {
    throw new Error("无法连接本地服务，请确认 server.py 仍在运行");
  }
  return readJson(res);
}

export async function postJSON(url, body, options = {}) {
  let res;
  try {
    res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body || {}),
      signal: options.signal,
    });
  } catch (err) {
    // 主动取消（AbortController）要原样抛给调用方，不能当成「连不上本地服务」
    if (err && err.name === "AbortError") throw err;
    throw new Error("无法连接本地服务，请确认 server.py 仍在运行");
  }
  return readJson(res);
}

const jsonCache = new Map();

/** 同一会话内共享一次 GET 请求（/api/meta、/api/classics 等静态资料） */
export function cachedJSON(url) {
  if (!jsonCache.has(url)) {
    const p = getJSON(url).catch((err) => {
      jsonCache.delete(url);
      throw err;
    });
    jsonCache.set(url, p);
  }
  return jsonCache.get(url);
}

// ---------------------------------------------------------------------------
// 提示 / 模态框 / 剪贴板 / 下载
// ---------------------------------------------------------------------------

let toastTimer = null;

export function toast(message, { error = false, ms = 2400 } = {}) {
  const el = $("#toast");
  if (!el) return;
  el.textContent = String(message || "");
  el.classList.toggle("is-error", !!error);
  el.classList.add("is-show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("is-show"), ms);
}

let modalCopyText = "";

export function openModal({ title = "", html = "", copy = "", wide = false } = {}) {
  const modal = $("#modal");
  if (!modal) return;
  const titleEl = $("#modalTitle");
  const bodyEl = $("#modalBody");
  const copyBtn = $("#modalCopy");
  const card = modal.querySelector(".modal-card");
  if (card) card.classList.toggle("is-wide", !!wide);
  if (titleEl) titleEl.textContent = title;
  if (bodyEl) bodyEl.innerHTML = html;
  modalCopyText = copy || "";
  if (copyBtn) copyBtn.hidden = !modalCopyText;
  modal.hidden = false;
  document.body.style.overflow = "hidden";
  // 每次都从顶部开始显示，避免上一段长内容（神煞/事实单/卦辞等）的滚动位置残留
  if (bodyEl) bodyEl.scrollTop = 0;
  const closeBtn = $("#modalClose");
  if (closeBtn) closeBtn.focus();
}

export function closeModal() {
  const modal = $("#modal");
  if (!modal || modal.hidden) return;
  modal.hidden = true;
  document.body.style.overflow = "";
}

export function initModal() {
  const modal = $("#modal");
  if (!modal) return;
  const closeBtn = $("#modalClose");
  if (closeBtn) closeBtn.addEventListener("click", closeModal);
  modal.addEventListener("click", (e) => {
    if (e.target === modal) closeModal();
  });
  const copyBtn = $("#modalCopy");
  if (copyBtn) {
    copyBtn.addEventListener("click", () => {
      if (!modalCopyText) return;
      copyText(modalCopyText)
        .then(() => toast("已复制到剪贴板"))
        .catch((err) => toast(err.message || "复制失败", { error: true }));
    });
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !modal.hidden) closeModal();
  });
}

export async function copyText(text) {
  const s = String(text ?? "");
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(s);
      return;
    } catch (_) {
      /* 回退到 execCommand */
    }
  }
  const ta = document.createElement("textarea");
  ta.value = s;
  ta.setAttribute("readonly", "");
  ta.style.position = "fixed";
  ta.style.top = "0";
  ta.style.left = "0";
  ta.style.opacity = "0";
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch (_) {
    ok = false;
  }
  ta.remove();
  if (!ok) throw new Error("复制失败，请手动选择文本复制");
}

export function downloadText(filename, text, mime = "application/json;charset=utf-8") {
  const blob = new Blob([text], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

// ---------------------------------------------------------------------------
// 日期
// ---------------------------------------------------------------------------

const pad2 = (n) => String(n).padStart(2, "0");

export function todayStr() {
  const d = new Date();
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

export function nowLocalInput() {
  const d = new Date();
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}T${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
}

// ---------------------------------------------------------------------------
// 五行 / 干支
// ---------------------------------------------------------------------------

export const EL_CLASS = { 木: "mu", 火: "huo", 土: "tu", 金: "jin", 水: "shui" };

export const GAN_ELEMENT = {
  甲: "木", 乙: "木", 丙: "火", 丁: "火", 戊: "土", 己: "土",
  庚: "金", 辛: "金", 壬: "水", 癸: "水",
};

export const ZHI_ELEMENT = {
  寅: "木", 卯: "木", 巳: "火", 午: "火",
  辰: "土", 戌: "土", 丑: "土", 未: "土",
  申: "金", 酉: "金", 亥: "水", 子: "水",
};

/** 单个天干/地支字符 → CSS 后缀（mu/huo/tu/jin/shui），未知返回 "" */
export function elClassOf(char) {
  const c = String(char || "").slice(0, 1);
  const el = GAN_ELEMENT[c] || ZHI_ELEMENT[c];
  return el ? EL_CLASS[el] : "";
}

// ---------------------------------------------------------------------------
// 分段按钮（.seg[data-seg]）
// ---------------------------------------------------------------------------

export function initSeg(root, name, onChange) {
  const seg = root.querySelector(`.seg[data-seg="${name}"]`);
  if (!seg) return null;
  const get = () => {
    const b = seg.querySelector(".seg-btn.is-active");
    return b ? b.dataset.value : null;
  };
  const set = (value, silent = true) => {
    let changed = false;
    seg.querySelectorAll(".seg-btn").forEach((btn) => {
      const on = btn.dataset.value === value;
      if (on !== btn.classList.contains("is-active")) changed = true;
      btn.classList.toggle("is-active", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
    if (changed && !silent && onChange) onChange(value);
    return changed;
  };
  seg.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.setAttribute("aria-pressed", btn.classList.contains("is-active") ? "true" : "false");
  });
  seg.addEventListener("click", (e) => {
    const btn = e.target.closest(".seg-btn");
    if (!btn || !seg.contains(btn) || btn.classList.contains("is-active")) return;
    set(btn.dataset.value, false);
  });
  return { get, set, el: seg };
}

export function setSeg(root, name, value) {
  const seg = root.querySelector(`.seg[data-seg="${name}"]`);
  if (!seg) return;
  seg.querySelectorAll(".seg-btn").forEach((btn) => {
    const on = btn.dataset.value === value;
    btn.classList.toggle("is-active", on);
    btn.setAttribute("aria-pressed", on ? "true" : "false");
  });
}

export function debounce(fn, ms = 120) {
  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}
