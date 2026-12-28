// 三命合参 · 前端入口：主题、标签页、悬停提示、全局错误、进入模式
import { $, $$, cachedJSON, toast, initModal } from "./util.js";
import { initMode, getMode, onModeChange } from "./mode.js";
import { initChartView } from "./chart.js";
import { initMeihuaView } from "./meihua.js";
import { initLiuyaoView } from "./liuyao.js";
import { initClassicsView } from "./classics.js";
import { initAiView } from "./ai.js";
import { initUpdateView } from "./update.js";

const VIEWS = ["chart", "meihua", "liuyao", "classics"];
const THEME_KEY = "sm-theme";

// ---------------------------------------------------------------------------
// 主题
// ---------------------------------------------------------------------------

function readTheme() {
  try {
    const t = localStorage.getItem(THEME_KEY);
    if (t === "dark" || t === "light") return t;
  } catch (_) {
    /* 本地存储不可用时退回系统偏好 */
  }
  return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const btn = $("#themeToggle");
  if (!btn) return;
  const dark = theme === "dark";
  btn.textContent = dark ? "☀" : "☾";
  const label = dark ? "切换到浅色主题" : "切换到深色主题";
  btn.setAttribute("aria-label", label);
  btn.title = label;
}

function initTheme() {
  let theme = readTheme();
  applyTheme(theme);
  const btn = $("#themeToggle");
  if (!btn) return;
  btn.addEventListener("click", () => {
    theme = theme === "dark" ? "light" : "dark";
    applyTheme(theme);
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch (_) {
      /* 忽略 */
    }
  });
}

// ---------------------------------------------------------------------------
// 标签页（#chart / #meihua / #liuyao / #classics）
// ---------------------------------------------------------------------------

function switchView(name, { updateHash = true, silent = false } = {}) {
  let target = VIEWS.includes(name) ? name : "chart";
  // 梅花 / 六爻 / 古籍 只在全局模式可用；询问者模式只开放命盘（询问者对话）
  if (target !== "chart" && getMode() !== "global") {
    if (!silent && getMode() === "querent") {
      toast("这个功能在全局模式里；请点右上角切换模式并输入密码");
    }
    target = "chart";
  }
  $$(".tab[data-tab]").forEach((tab) => {
    const on = tab.dataset.tab === target;
    tab.classList.toggle("is-active", on);
    if (on) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  });
  VIEWS.forEach((v) => {
    const el = $("#view-" + v);
    if (el) el.classList.toggle("is-active", v === target);
  });
  if (updateHash) {
    try {
      history.replaceState(null, "", "#" + target);
    } catch (_) {
      location.hash = target;
    }
  }
}

function initTabs() {
  document.addEventListener("click", (e) => {
    const t = e.target instanceof Element ? e.target : null;
    if (!t) return;
    const tab = t.closest(".tab[data-tab]");
    if (tab) {
      switchView(tab.dataset.tab);
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    const goto = t.closest("[data-goto]");
    if (goto) {
      e.preventDefault();
      switchView(goto.dataset.goto);
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  });
  window.addEventListener("hashchange", () => {
    const h = location.hash.replace(/^#/, "");
    if (VIEWS.includes(h)) switchView(h, { updateHash: false });
  });
  const initial = location.hash.replace(/^#/, "");
  switchView(VIEWS.includes(initial) ? initial : "chart", { updateHash: false, silent: true });
}

// 切换到全局模式：若地址里带着 #meihua / #liuyao / #classics，就进入对应标签；
// 切到询问者模式：只留命盘（询问者对话）。
function onModeChanged(mode) {
  if (mode === "global") {
    const h = location.hash.replace(/^#/, "");
    if (VIEWS.includes(h)) switchView(h, { updateHash: false, silent: true });
  } else if (mode === "querent") {
    switchView("chart");
  }
}

// ---------------------------------------------------------------------------
// 版本号
// ---------------------------------------------------------------------------

function initVersion() {
  cachedJSON("/api/meta")
    .then((meta) => {
      const el = $("#verText");
      if (el && meta && meta.version) el.textContent = `v${meta.version}`;
    })
    .catch(() => { /* 版本号缺失不阻塞页面 */ });
}

// ---------------------------------------------------------------------------
// 悬停 / 聚焦提示（[data-tip]）
// ---------------------------------------------------------------------------

function initTooltips() {
  const tip = $("#tooltip");
  if (!tip) return;
  let current = null;

  const hide = () => {
    current = null;
    tip.hidden = true;
  };

  const place = (el) => {
    const text = el.getAttribute("data-tip");
    if (!text || !el.isConnected) {
      hide();
      return;
    }
    current = el;
    tip.textContent = text;
    tip.hidden = false;
    const r = el.getBoundingClientRect();
    const tr = tip.getBoundingClientRect();
    const margin = 8;
    let left = r.left + r.width / 2 - tr.width / 2;
    left = Math.max(margin, Math.min(left, window.innerWidth - tr.width - margin));
    let top = r.top - tr.height - 8;
    if (top < margin) top = r.bottom + 8;
    tip.style.left = `${Math.round(left)}px`;
    tip.style.top = `${Math.round(top)}px`;
  };

  const fromEvent = (e) => {
    const t = e.target instanceof Element ? e.target : null;
    return t ? t.closest("[data-tip]") : null;
  };

  document.addEventListener("mouseover", (e) => {
    const el = fromEvent(e);
    if (el && el !== current) place(el);
  });

  document.addEventListener("mouseout", (e) => {
    if (!current) return;
    const el = fromEvent(e);
    if (el !== current) return;
    const related = e.relatedTarget instanceof Node ? e.relatedTarget : null;
    if (related && current.contains(related)) return;
    hide();
  });

  document.addEventListener("focusin", (e) => {
    const el = fromEvent(e);
    if (el && el !== current) place(el);
  });

  document.addEventListener("focusout", (e) => {
    if (!current) return;
    if (fromEvent(e) === current) hide();
  });

  document.addEventListener("click", () => {
    if (current) hide();
  });

  window.addEventListener("scroll", () => {
    if (current) place(current);
  }, true);
  window.addEventListener("resize", () => {
    if (current) place(current);
  });

  // 结果区重绘后，旧的触发元素可能已脱离文档
  const observer = new MutationObserver(() => {
    if (current && !current.isConnected) hide();
  });
  observer.observe(document.body, { childList: true, subtree: true });
}

// ---------------------------------------------------------------------------
// 全局错误兜底
// ---------------------------------------------------------------------------

function initGlobalErrors() {
  let last = 0;
  const report = (msg) => {
    const now = Date.now();
    if (now - last < 800) return;
    last = now;
    toast(msg || "页面发生错误，请刷新重试", { error: true, ms: 3200 });
  };
  window.addEventListener("unhandledrejection", (e) => {
    const r = e.reason;
    const msg = r && r.message ? r.message : (typeof r === "string" ? r : "");
    report(msg);
  });
  window.addEventListener("error", (e) => {
    if (e && e.message) report(e.message);
  });
}

// ---------------------------------------------------------------------------
// 启动
// ---------------------------------------------------------------------------

function boot() {
  initTheme();
  initModal();
  initMode(); // 先弹模式门禁：未选择模式前不显示排盘表单
  initTabs();
  initVersion();
  initTooltips();
  initGlobalErrors();

  [initChartView, initMeihuaView, initLiuyaoView, initClassicsView, initAiView, initUpdateView].forEach((fn) => {
    try {
      fn();
    } catch (err) {
      console.error("[sanming] view init failed:", err);
      toast((err && err.message) || "页面初始化失败", { error: true });
    }
  });
  onModeChange(onModeChanged);
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", boot);
} else {
  boot();
}
