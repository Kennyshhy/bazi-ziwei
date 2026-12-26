// 三命合参 · AI 解读与《大明王朝1566》角色匹配
//
// 隐私约定：
// - 只有用户点击「生成」/「测试连接」时，才把排盘事实单（或一句最小测试请求）经本机服务发往用户填写的接口；
// - API Key 只在页面内存里，或用户勾选「记住」后存到本机浏览器 localStorage；
// - 服务端不写盘、不写日志、不在返回值与错误信息中回显 Key；
// - 未配置接口时，可生成「提示词包」复制给任意 AI 本体（Cherry Studio 等），全程不出本机。
//
// 本模块只负责界面与请求编排；提示词拼装与接口调用在 web/ai.py 与 web/daming1566.py。

import { $, esc, getJSON, postJSON, copyText, downloadText, toast, openModal } from "./util.js";

const STORAGE_KEY = "sm-ai-settings";

// 与 web/ai.py 的 PRESETS 保持一致；仅在 /api/ai/status 尚未返回时用于渲染下拉框
const PRESETS_FALLBACK = [
  { id: "deepseek", label: "DeepSeek", provider: "openai", baseUrl: "https://api.deepseek.com/v1", model: "deepseek-chat" },
  { id: "openai", label: "OpenAI", provider: "openai", baseUrl: "https://api.openai.com/v1", model: "gpt-4o-mini" },
  { id: "kimi", label: "Moonshot Kimi", provider: "openai", baseUrl: "https://api.moonshot.cn/v1", model: "moonshot-v1-8k" },
  { id: "zhipu", label: "智谱 GLM", provider: "openai", baseUrl: "https://open.bigmodel.cn/api/paas/v4", model: "glm-4-flash" },
  { id: "dashscope", label: "通义千问（阿里云百炼）", provider: "openai", baseUrl: "https://dashscope.aliyuncs.com/compatible-mode/v1", model: "qwen-plus" },
  { id: "openrouter", label: "OpenRouter", provider: "openai", baseUrl: "https://openrouter.ai/api/v1", model: "openai/gpt-4o-mini" },
  { id: "ollama", label: "Ollama（本机模型）", provider: "openai", baseUrl: "http://127.0.0.1:11434/v1", model: "qwen2.5:7b" },
  { id: "anthropic", label: "Anthropic Claude", provider: "anthropic", baseUrl: "https://api.anthropic.com", model: "claude-opus-5-5" },
  { id: "custom", label: "自定义", provider: "openai", baseUrl: "", model: "" },
];

const KIND_TITLES = {
  bazi: "八字命理解读",
  ziwei: "紫微斗数解读",
  zonghe: "八字·紫微综合印证",
  poster: "综合印证海报（JSON）",
  global: "全局命理解读",
  character: "《大明王朝1566》角色匹配",
};
const KIND_BUTTONS = {
  bazi: "生成八字解读",
  ziwei: "生成紫微解读",
  zonghe: "生成综合印证",
  poster: "生成综合印证海报",
  global: "生成全局命理解读",
  character: "角色匹配 · 《大明王朝1566》",
};

// 结果页三个页签各自可用的 AI 类型：八字独立 / 紫微独立 / 综合印证与扩展
const SCOPES = {
  bazi: ["bazi"],
  ziwei: ["ziwei"],
  zonghe: ["zonghe", "poster", "global", "character"],
};

const SCOPE_HEADINGS = {
  bazi: "AI 解读 · 八字独立",
  ziwei: "AI 解读 · 紫微独立",
  zonghe: "AI 解读 · 综合印证与扩展",
};

const SCOPE_HINTS = {
  bazi: "只依据上方八字事实单（四柱、十神、藏干、格局旺衰、大运流年等）生成八字独立解读，不与紫微混写；紫微解读请到「紫微斗数」页签单独生成。只有你点击下面的按钮时，排盘事实单才会经本机服务发往你填写的接口；不配置接口也可以复制「提示词包」交给任意 AI。",
  ziwei: "只依据上方紫微斗数事实单（十二宫、星曜、四化、大限等）生成紫微独立解读，不与八字混写；八字解读请到「八字命盘」页签单独生成。只有你点击下面的按钮时，排盘事实单才会经本机服务发往你填写的接口；不配置接口也可以复制「提示词包」交给任意 AI。",
  zonghe: "综合印证同时对照八字与紫微两侧盘面事实做交叉印证；另有「综合印证海报（JSON）」由 AI 输出结构化 JSON 并自动套版成单文件水墨海报，以及全局合参与《大明王朝1566》角色匹配。只有你点击下面的按钮时，排盘事实单才会经本机服务发往你填写的接口；不配置接口也可以复制「提示词包」交给任意 AI。",
};

/** 从按钮的 data-ai-kind 取合法 kind，非法或缺失时回退到 fallback */
function kindOf(btn, fallback = "global") {
  const k = btn && btn.dataset ? btn.dataset.aiKind : "";
  return k && Object.prototype.hasOwnProperty.call(KIND_TITLES, k) ? k : fallback;
}

function defaultSettings() {
  const p = PRESETS_FALLBACK[0];
  return {
    preset: p.id, provider: p.provider, baseUrl: p.baseUrl, model: p.model,
    apiKey: "", maxTokens: "",
  };
}

const state = {
  settings: defaultSettings(),
  remember: false,        // 是否已勾选「记住到本机浏览器」
  fromSaved: false,       // 初始设置是否来自 localStorage
  touched: false,         // 用户是否在本页改动过接口设置（未改动时不向服务端发送字段，交给环境变量/默认值）
  status: null,           // GET /api/ai/status
  statusLoaded: false,
  settingsOpen: false,
  testing: false,
  selftest: null,         // { ok, text }
  active: null,           // 正在生成的 kind："bazi" | "ziwei" | "zonghe" | "poster" | "global" | "character" | null
  abort: null,            // AbortController
  timerId: null,
  timerStart: 0,
  scope: "zonghe",        // 当前 AI 卡片所在的结果页签范围："bazi" | "ziwei" | "zonghe"
  view: "zonghe",         // 当前展示的解读页签（由 renderAiCard 按 scope 归一）
  results: {},            // kind -> { text, model, poster, ... }
  errors: {},             // kind -> string
  notices: {},            // kind -> string（如「已停止生成」）
  promptBusy: null,       // 正在生成提示词包的 kind
  chartRef: null,         // 当前 AI 状态对应的 state.data 对象（用来判断是否换了新盘）
  chartPayload: null,     // 当前盘的排盘请求体（事实单沿用它）
  runToken: 0,
  cleanSaved: false,      // 本机是否有存过设置（用于显示「清除」按钮）
};

// ---------------------------------------------------------------------------
// 初始化 / 设置存取
// ---------------------------------------------------------------------------

export function initAiView() {
  loadSaved();
  bindEvents();
  loadStatus();
}

function loadSaved() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return;
    const d = JSON.parse(raw);
    if (!d || typeof d !== "object" || d.remember !== true) return;
    const base = defaultSettings();
    state.settings = {
      preset: typeof d.preset === "string" ? d.preset : base.preset,
      provider: d.provider === "anthropic" ? "anthropic" : "openai",
      baseUrl: typeof d.baseUrl === "string" ? d.baseUrl : base.baseUrl,
      model: typeof d.model === "string" ? d.model : base.model,
      apiKey: typeof d.apiKey === "string" ? d.apiKey : "",
      maxTokens: d.maxTokens === undefined || d.maxTokens === null ? "" : String(d.maxTokens),
    };
    state.remember = true;
    state.fromSaved = true;
    state.touched = true;
    state.cleanSaved = true;
  } catch (_) {
    /* 本地存储不可用或内容损坏：忽略，使用默认值 */
  }
}

function persist() {
  if (!state.remember) return;
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...state.settings, remember: true }));
    state.cleanSaved = true;
  } catch (_) {
    /* localStorage 不可用：只保留在内存里 */
  }
}

function forgetSaved() {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch (_) {
    /* 忽略 */
  }
  state.remember = false;
  state.fromSaved = false;
  state.cleanSaved = false;
}

async function loadStatus() {
  try {
    const st = await getJSON("/api/ai/status");
    state.status = st && typeof st === "object" ? st : null;
  } catch (_) {
    state.status = null;
  }
  state.statusLoaded = true;
  if (!state.fromSaved) applyStatusDefaults();
  if (document.getElementById("aiCard")) refreshAiCard();
}

/** 没有本机保存的设置时：环境变量已配置就按环境变量预填；否则用默认预设（DeepSeek） */
function applyStatusDefaults() {
  const st = state.status;
  if (st && st.configured) {
    const base = defaultSettings();
    state.settings = {
      preset: guessPreset(st.provider, st.baseUrl),
      provider: st.provider === "anthropic" ? "anthropic" : "openai",
      baseUrl: st.baseUrl || base.baseUrl,
      model: st.model || base.model,
      apiKey: "",
      maxTokens: "",
    };
  } else {
    state.settings = defaultSettings();
  }
  state.touched = false;
}

function currentPresets() {
  const list = state.status && Array.isArray(state.status.presets) ? state.status.presets : null;
  return list && list.length ? list : PRESETS_FALLBACK;
}

function hostOf(url) {
  const s = String(url || "").trim();
  try {
    return new URL(s).host;
  } catch (_) {
    return s.replace(/^https?:\/\//i, "").split("/")[0] || "";
  }
}

function guessPreset(provider, baseUrl) {
  const host = hostOf(baseUrl);
  const hit = currentPresets().find((p) => p.id !== "custom" && p.provider === provider && p.baseUrl && hostOf(p.baseUrl) === host);
  return hit ? hit.id : "custom";
}

function providerName(p) {
  return p === "anthropic" ? "Anthropic" : "OpenAI 兼容";
}

/** 发给服务端的 ai 配置：空字段不发，交给服务端环境变量或默认值 */
function configPayload() {
  const s = state.settings;
  const ai = {};
  if (state.touched || state.fromSaved) {
    ai.provider = s.provider === "anthropic" ? "anthropic" : "openai";
    ai.baseUrl = String(s.baseUrl || "").trim();
    ai.model = String(s.model || "").trim();
    ai.apiKey = String(s.apiKey || "").trim();
  }
  const mt = String(s.maxTokens || "").trim();
  if (mt) ai.maxTokens = Number(mt) || mt;
  return ai;
}

// ---------------------------------------------------------------------------
// 状态切换
// ---------------------------------------------------------------------------

/** 换了一张新盘：清空上一种盘的解读结果，并中止尚未完成的请求 */
function ensureChart(data, payload) {
  if (state.chartRef === data) {
    if (payload) state.chartPayload = payload;
    return;
  }
  state.chartRef = data || null;
  state.chartPayload = payload || null;
  state.runToken += 1;
  if (state.abort) {
    try { state.abort.abort(); } catch (_) { /* 忽略 */ }
  }
  state.abort = null;
  state.active = null;
  stopTimer();
  state.results = {};
  state.errors = {};
  state.notices = {};
  state.promptBusy = null;
  // 由下一次 renderAiCard 按当前 scope 归一为 kinds[0]（八字 / 紫微 / 综合印证）
  state.view = "";
}

function startTimer() {
  stopTimer();
  state.timerStart = Date.now();
  state.timerId = setInterval(() => {
    const secs = Math.floor((Date.now() - state.timerStart) / 1000);
    document.querySelectorAll("#aiTimer, #aiTimer2").forEach((el) => {
      el.textContent = String(secs);
    });
  }, 500);
}

function stopTimer() {
  if (state.timerId) clearInterval(state.timerId);
  state.timerId = null;
}

// ---------------------------------------------------------------------------
// 渲染
// ---------------------------------------------------------------------------

function inlineFmt(s) {
  return String(s)
    .replace(/`([^`\n]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
    .replace(/__([^_\n]+)__/g, "<strong>$1</strong>");
}

function splitTableRow(line) {
  let s = String(line || "").trim();
  if (s.startsWith("|")) s = s.slice(1);
  if (s.endsWith("|")) s = s.slice(0, -1);
  return s.split("|").map((c) => c.trim());
}

function isTableSepLine(line) {
  const s = String(line || "").trim();
  if (!s.includes("-")) return false;
  const cells = splitTableRow(s);
  return cells.length > 0 && cells.every((c) => /^:?-{2,}:?$/.test(c));
}

function renderTableHtml(headers, rows) {
  const th = headers.map((h) => `<th>${inlineFmt(esc(h))}</th>`).join("");
  const body = rows.map((r) => {
    const cells = headers.map((_, idx) => `<td>${inlineFmt(esc(r[idx] || ""))}</td>`).join("");
    return `<tr>${cells}</tr>`;
  }).join("");
  return `<div class="ai-table-wrap"><table class="ai-table"><thead><tr>${th}</tr></thead><tbody>${body}</tbody></table></div>`;
}

/**
 * 极简 Markdown 渲染（安全版）：先把每一段文字做 HTML 转义，再识别标题 / 列表 / 表格 / 引用 / 粗体 / 行内代码。
 * 不解析链接、图片与原始 HTML，避免 AI 输出注入。
 */
export function renderMarkdownLite(text) {
  const lines = String(text || "").replace(/\r\n?/g, "\n").split("\n");
  const out = [];
  let i = 0;
  const startsBlock = (idx) => {
    const t = lines[idx].trim();
    if (!t) return true;
    if (/^#{1,4}\s+/.test(t)) return true;
    if (t.startsWith(">")) return true;
    if (t.startsWith("|") && idx + 1 < lines.length && isTableSepLine(lines[idx + 1])) return true;
    if (/^[-*•]\s+/.test(t) || /^\d{1,2}[.、)]\s+/.test(t)) return true;
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(t)) return true;
    return false;
  };
  while (i < lines.length) {
    const line = lines[i].trim();
    if (!line) { i += 1; continue; }

    if (line.startsWith("|") && i + 1 < lines.length && isTableSepLine(lines[i + 1])) {
      const headers = splitTableRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(splitTableRow(lines[i]));
        i += 1;
      }
      out.push(renderTableHtml(headers, rows));
      continue;
    }

    if (/^(-{3,}|\*{3,}|_{3,})$/.test(line)) {
      out.push("<hr>");
      i += 1;
      continue;
    }

    const hm = /^(#{1,4})\s+(.*)$/.exec(line);
    if (hm) {
      const tag = hm[1].length >= 3 ? "h5" : "h4";
      out.push(`<${tag}>${inlineFmt(esc(hm[2].trim()))}</${tag}>`);
      i += 1;
      continue;
    }

    if (line.startsWith(">")) {
      const buf = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        buf.push(inlineFmt(esc(lines[i].trim().replace(/^>\s?/, ""))));
        i += 1;
      }
      out.push(`<blockquote>${buf.join("<br>")}</blockquote>`);
      continue;
    }

    if (/^[-*•]\s+/.test(line) || /^\d{1,2}[.、)]\s+/.test(line)) {
      const ordered = /^\d{1,2}[.、)]\s+/.test(line);
      const items = [];
      while (i < lines.length) {
        const t = lines[i].trim();
        const m = ordered ? /^\d{1,2}[.、)]\s+(.*)$/.exec(t) : /^[-*•]\s+(.*)$/.exec(t);
        if (!m) break;
        items.push(`<li>${inlineFmt(esc(m[1]))}</li>`);
        i += 1;
      }
      out.push(ordered ? `<ol>${items.join("")}</ol>` : `<ul>${items.join("")}</ul>`);
      continue;
    }

    const para = [];
    while (i < lines.length) {
      const t = lines[i].trim();
      if (!t || startsBlock(i)) break;
      para.push(inlineFmt(esc(t)));
      i += 1;
    }
    if (para.length) out.push(`<p>${para.join("<br>")}</p>`);
    else {
      out.push(`<p>${inlineFmt(esc(line))}</p>`);
      i += 1;
    }
  }
  return out.join("\n");
}

// ---------------------------------------------------------------------------
// 卡片 HTML
// ---------------------------------------------------------------------------

function envLineHtml() {
  const st = state.status;
  if (!st) {
    return state.statusLoaded ? "" : '<p class="ai-env">正在检测环境变量里的默认接口…</p>';
  }
  if (st.hasKey) {
    const via = st.keySource === "SANMING_AI_API_KEY"
      ? "检测到环境变量 SANMING_AI_API_KEY"
      : (st.keyLabel
        ? `已自动复用当前 harness 的 ${esc(st.keyLabel)}`
        : "检测到环境变量已配置 API Key");
    return `<p class="ai-env">${via}（${esc(providerName(st.provider))} · ${esc(st.model)} · ${esc(hostOf(st.baseUrl))}）：下面 API Key 留空就直接使用；页面里填写的字段优先。</p>`;
  }
  if (st.configured) {
    return `<p class="ai-env">检测到环境变量已指向本机接口（${esc(st.provider)} · ${esc(hostOf(st.baseUrl))}）：API Key 留空即可直接使用。</p>`;
  }
  return '<p class="ai-env">尚未检测到环境变量里的 API Key：在下面填写即可使用，或改用「提示词包」复制给任意 AI 本体。</p>';
}

function settingsHtml() {
  const s = state.settings;
  const presets = currentPresets();
  const known = presets.some((p) => p.id === s.preset);
  const presetOpts = presets.map((p) => `<option value="${esc(p.id)}"${p.id === s.preset ? " selected" : ""}>${esc(p.label)}</option>`).join("");
  const options = known ? presetOpts : `<option value="${esc(s.preset)}" selected>${esc(s.preset)}</option>${presetOpts}`;

  let selftest = "";
  if (state.testing) {
    selftest = '<p class="ai-selftest"><span class="spinner"></span> 正在测试连接…</p>';
  } else if (state.selftest) {
    selftest = `<p class="ai-selftest ${state.selftest.ok ? "is-ok" : "is-err"}" role="status">${esc(state.selftest.text)}</p>`;
  }
  const clearBtn = state.cleanSaved || s.apiKey
    ? '<button type="button" class="btn btn-sm btn-ghost" data-ai-action="clear-saved">清除已保存的设置</button>'
    : "";

  return `<div class="ai-settings" id="aiSettings">
    <div class="ai-settings-head">
      <b>接口设置</b>
      <span class="mini-hint">选好预设、填上 API Key 与模型名即可，不需要改代码或环境变量。</span>
    </div>
    ${envLineHtml()}
    <div class="field-row">
      <div class="field">
        <label class="label" for="aiPreset">服务预设</label>
        <select class="input" id="aiPreset" data-ai-field="preset">${options}</select>
      </div>
      <div class="field">
        <label class="label" for="aiProvider">接口类型</label>
        <select class="input" id="aiProvider" data-ai-field="provider">
          <option value="openai"${s.provider !== "anthropic" ? " selected" : ""}>OpenAI 兼容（/chat/completions）</option>
          <option value="anthropic"${s.provider === "anthropic" ? " selected" : ""}>Anthropic（/v1/messages）</option>
        </select>
      </div>
    </div>
    <div class="field">
      <label class="label" for="aiBaseUrl">Base URL</label>
      <input class="input" type="url" id="aiBaseUrl" data-ai-field="baseUrl" value="${esc(s.baseUrl)}" placeholder="https://api.deepseek.com/v1" spellcheck="false" autocomplete="off">
      <p class="hint">OpenAI 兼容接口填到 <code>/v1</code> 级别（如 https://api.deepseek.com/v1）；Anthropic 填 https://api.anthropic.com（会自动补 /v1/messages）。</p>
    </div>
    <div class="field-row">
      <div class="field">
        <label class="label" for="aiModel">模型名</label>
        <input class="input" type="text" id="aiModel" data-ai-field="model" value="${esc(s.model)}" placeholder="如 deepseek-chat" spellcheck="false" autocomplete="off">
      </div>
      <div class="field">
        <label class="label" for="aiMaxTokens">最大输出 tokens <span class="opt">选填</span></label>
        <input class="input" type="number" id="aiMaxTokens" data-ai-field="maxTokens" value="${esc(s.maxTokens)}" min="64" max="64000" step="1" placeholder="留空用默认（4096 / 16000）">
      </div>
    </div>
    <div class="field">
      <label class="label" for="aiApiKey">API Key</label>
      <input class="input" type="password" id="aiApiKey" data-ai-field="apiKey" value="${esc(s.apiKey)}" placeholder="sk-…（只保存在本页内存；勾选下方才会存浏览器）" autocomplete="off" spellcheck="false" autocapitalize="off">
    </div>
    <label class="check">
      <input type="checkbox" data-ai-field="remember"${state.remember ? " checked" : ""}> 记住到本机浏览器（含 API Key，存 localStorage；不勾选则关闭页面即忘）
    </label>
    <div class="ai-settings-actions">
      <button type="button" class="btn btn-sm" data-ai-action="test"${state.testing ? " disabled" : ""}>${state.testing ? '<span class="spinner"></span> 测试中…' : "测试连接"}</button>
      ${clearBtn}
      <span class="mini-hint">「测试连接」只发送一句「请只回复：OK」，不带任何出生信息。</span>
    </div>
    ${selftest}
    <p class="ai-privacy">隐私：API Key 只在你点击「生成」或「测试连接」时经本机服务转发给你填写的接口；本机服务不写盘、不写日志，也不会在返回内容或错误信息里显示它。勾选「记住」才会保存到本机浏览器（localStorage）。</p>
  </div>`;
}

function resultPaneHtml() {
  const kind = state.view;
  const res = state.results[kind];
  const err = state.errors[kind];
  const notice = state.notices[kind];
  const running = state.active === kind;
  const parts = [];

  if (running) {
    parts.push(`<div class="ai-progress" role="status">
      <span class="spinner"></span>
      <div>
        <b>正在生成${esc(KIND_TITLES[kind] || "解读")}…</b>
        <p class="mini-hint">已用 <span id="aiTimer2">0</span> 秒 · 请求经本机服务发往你填写的 AI 接口，生成期间可以点上方「停止」取消。</p>
      </div>
    </div>`);
  }
  if (err) {
    parts.push(`<div class="ai-error" role="alert">
      <b>生成失败</b>
      <p>${esc(err)}</p>
      <div class="ai-error-actions">
        <button type="button" class="btn btn-sm" data-ai-action="toggle-settings">打开接口设置</button>
        <button type="button" class="btn btn-sm" data-ai-action="prompt" data-ai-kind="${esc(kind)}">改复制提示词包</button>
      </div>
    </div>`);
  }
  if (notice && !running) {
    parts.push(`<p class="ai-notice" role="status">${esc(notice)}</p>`);
  }

  if (res) {
    const usage = res.usage || {};
    const inT = Number(usage.input_tokens || 0);
    const outT = Number(usage.output_tokens || 0);
    const meta = [];
    meta.push(`<span class="tag tag-soft">${esc(providerName(res.provider))}</span>`);
    meta.push(`<span class="mini-hint">模型 ${esc(res.model || res.requestedModel || "—")}</span>`);
    if (res.elapsedMs) meta.push(`<span class="mini-hint">用时 ${Math.max(1, Math.round(res.elapsedMs / 1000))} 秒</span>`);
    if (inT || outT) meta.push(`<span class="mini-hint">tokens ${inT} → ${outT}</span>`);
    if (res.truncated) meta.push('<span class="tag tag-warn">输出可能被截断</span>');
    const metaHtml = meta.join("");
    const truncatedWarn = res.truncated ? '<div class="warn-box"><p><strong>提示</strong>本次输出达到最大输出 tokens 上限，内容可能没有写完。可在「接口设置」里把「最大输出 tokens」调大（如 40000，上限 64000）后重试。</p></div>' : "";
    const disclaimer = res.disclaimer ? `<p class="disclaimer-note ai-disclaimer">${esc(res.disclaimer)}</p>` : "";
    const characterNote = res.characterNote ? `<p class="ai-fine">${esc(res.characterNote)}</p>` : "";
    const fine = '<p class="ai-fine">以上内容由 AI 生成，仅供传统文化研究与娱乐参考；请对照盘面事实自行判断，重要决定请以现实情况与专业意见为准。</p>';
    const poster = res.poster && typeof res.poster === "object" ? res.poster : null;
    const posterHtml = kind === "poster" && poster && poster.html ? String(poster.html) : "";
    const posterErr = kind === "poster" && poster && poster.parseError ? String(poster.parseError) : "";

    if (posterHtml) {
      // 综合印证海报：AI 输出 JSON 由服务端套版成单文件 HTML，这里直接预览
      parts.push(`<div class="ai-result">
        <div class="ai-result-head">
          <div class="ai-meta">${metaHtml}</div>
          <div class="action-bar">
            <button type="button" class="btn btn-sm btn-primary" data-ai-action="download-poster" data-ai-kind="poster">下载 HTML 海报</button>
            <button type="button" class="btn btn-sm" data-ai-action="copy-result" data-ai-kind="poster">复制 JSON</button>
          </div>
        </div>
        ${truncatedWarn}
        ${posterErr ? `<div class="warn-box"><p><strong>海报解析提示</strong>${esc(posterErr)}</p></div><article class="ai-body">${renderMarkdownLite(res.text)}</article>` : ""}
        <iframe class="poster-frame" title="综合印证海报" sandbox="allow-same-origin" srcdoc="${esc(posterHtml)}"></iframe>
        <details class="fold"><summary>AI 返回的 JSON 与原始文本</summary><pre>${esc(res.text)}</pre></details>
        ${disclaimer}
        ${characterNote}
        ${fine}
      </div>`);
    } else if (kind === "poster" && posterErr) {
      // JSON 解析失败：提示错误，并照常展示原始文本
      parts.push(`<div class="ai-result">
        <div class="ai-result-head">
          <div class="ai-meta">${metaHtml}</div>
          <div class="action-bar">
            <button type="button" class="btn btn-sm" data-ai-action="copy-result" data-ai-kind="poster">复制 JSON</button>
            <button type="button" class="btn btn-sm btn-ghost" data-ai-action="download-result" data-ai-kind="poster">下载 Markdown</button>
          </div>
        </div>
        ${truncatedWarn}
        <div class="warn-box"><p><strong>海报解析失败</strong>AI 返回的内容未能解析为海报 JSON：${esc(posterErr)}。下面先显示原始文本，可复制后手动检查。</p></div>
        <article class="ai-body">${renderMarkdownLite(res.text)}</article>
        ${disclaimer}
        ${characterNote}
        ${fine}
      </div>`);
    } else {
      parts.push(`<div class="ai-result">
        <div class="ai-result-head">
          <div class="ai-meta">${metaHtml}</div>
          <div class="action-bar">
            <button type="button" class="btn btn-sm" data-ai-action="copy-result" data-ai-kind="${esc(kind)}">复制解读</button>
            <button type="button" class="btn btn-sm btn-ghost" data-ai-action="download-result" data-ai-kind="${esc(kind)}">下载 Markdown</button>
          </div>
        </div>
        ${truncatedWarn}
        <article class="ai-body">${renderMarkdownLite(res.text)}</article>
        ${disclaimer}
        ${characterNote}
        ${fine}
      </div>`);
    }
  }

  if (!parts.length) {
    const btnLabel = KIND_BUTTONS[kind] || KIND_TITLES[kind] || "生成解读";
    parts.push(`<p class="ai-empty">还没有生成${esc(KIND_TITLES[kind] || "解读")}。点上方「${esc(btnLabel)}」即可；没有 API Key 的话，可先生成提示词包，复制给任意 AI 本体。</p>`);
  }
  return parts.join("");
}

function renderTabs(kinds) {
  if (!kinds || kinds.length <= 1) return "";
  const tab = (kind) => {
    const on = state.view === kind;
    const done = !!state.results[kind];
    const err = !!state.errors[kind];
    let dot = "";
    if (state.active === kind) dot = '<span class="ai-dot is-run" aria-hidden="true"></span>';
    else if (err) dot = '<span class="ai-dot is-err" aria-hidden="true"></span>';
    else if (done) dot = '<span class="ai-dot is-done" aria-hidden="true"></span>';
    return `<button type="button" class="seg-btn${on ? " is-active" : ""}" role="tab" aria-selected="${on ? "true" : "false"}" data-ai-action="view" data-ai-kind="${kind}">${dot}${esc(KIND_TITLES[kind])}</button>`;
  };
  return `<div class="ai-tabs"><div class="seg" role="tablist" aria-label="AI 解读页签">${kinds.map(tab).join("")}</div></div>`;
}

/**
 * 渲染「AI 解读」卡片。由 chart.js 在全局模式的 renderChart() 里拼进结果区。
 * @param {object} data    /api/chart 返回的盘面数据
 * @param {object} payload 排盘请求体（事实单沿用同一口径）
 * @param {object} opts    { scope: "bazi" | "ziwei" | "zonghe" } 当前结果页签范围
 */
export function renderAiCard(data, payload, opts = {}) {
  ensureChart(data, payload);
  const scope = opts.scope && Object.prototype.hasOwnProperty.call(SCOPES, opts.scope) ? opts.scope : "zonghe";
  state.scope = scope;
  const kinds = SCOPES[scope];
  if (!kinds.includes(state.view)) state.view = kinds[0];
  const s = state.settings;
  const active = state.active;
  const busyAny = !!active || !!state.promptBusy;
  const disabled = busyAny ? " disabled" : "";
  const modelLine = `${esc(providerName(s.provider))} · ${esc(s.model || "未填模型")}${s.baseUrl ? ` · ${esc(hostOf(s.baseUrl))}` : ""}`;
  const heading = SCOPE_HEADINGS[scope] || SCOPE_HEADINGS.zonghe;
  const hint = SCOPE_HINTS[scope] || SCOPE_HINTS.zonghe;

  const genButtons = kinds.map((kind, i) => {
    const running = active === kind;
    const cls = i === 0 ? "btn btn-primary" : "btn";
    const runningText = kind === "character" ? "正在匹配角色…" : `正在生成${KIND_TITLES[kind]}…`;
    const label = running ? `<span class="spinner"></span> ${esc(runningText)}` : esc(KIND_BUTTONS[kind] || KIND_TITLES[kind]);
    return `<button type="button" class="${cls}" data-ai-action="generate" data-ai-kind="${kind}"${disabled}>${label}</button>`;
  }).join("");

  const promptButtons = kinds.map((kind) => {
    const busy = state.promptBusy === kind;
    const label = busy ? '<span class="spinner"></span> 生成中…' : `提示词包 · ${esc(KIND_TITLES[kind])}`;
    return `<button type="button" class="btn btn-sm" data-ai-action="prompt" data-ai-kind="${kind}"${state.promptBusy ? " disabled" : ""}>${label}</button>`;
  }).join("");

  return `<section class="card ai-card" id="aiCard" data-scope="${scope}" aria-label="AI 解读">
    <div class="sec-head">
      <div>
        <h3 class="sec-title">${esc(heading)} <span class="tag tag-soft">联动 AI 本体</span></h3>
        <p class="hint">${esc(hint)}</p>
      </div>
      <div class="action-bar">
        <button type="button" class="btn btn-sm btn-ghost" data-ai-action="toggle-settings" aria-expanded="${state.settingsOpen ? "true" : "false"}" aria-controls="aiSettings">接口设置</button>
        <button type="button" class="btn btn-sm btn-ghost" data-ai-action="help">怎么用？</button>
      </div>
    </div>

    <div class="ai-run-row">
      ${genButtons}
      ${active ? '<button type="button" class="btn btn-sm btn-ghost" data-ai-action="stop">停止</button>' : ""}
    </div>
    <div class="ai-run-meta">
      <span class="mini-hint">当前接口：<b>${modelLine}</b></span>
      ${active ? '<span class="mini-hint ai-running"><span class="spinner"></span> 已用 <b id="aiTimer">0</b> 秒 · 一次性请求可能需要几十秒</span>' : ""}
    </div>

    <div class="ai-prompt-row">
      <span class="mini-hint">没有 API Key？生成提示词包，粘贴给 Cherry Studio / Claude / ChatGPT 等任意 AI：</span>
      ${promptButtons}
    </div>

    ${state.settingsOpen ? settingsHtml() : ""}

    ${renderTabs(kinds)}
    <div class="ai-pane" role="tabpanel">${resultPaneHtml()}</div>
  </section>`;
}

function refreshAiCard() {
  const el = document.getElementById("aiCard");
  if (!el) return;
  const wrap = document.createElement("div");
  // 保留当前结果页签对应的 scope，避免刷新时把八字/紫微卡片切回综合印证
  wrap.innerHTML = renderAiCard(state.chartRef, state.chartPayload, { scope: state.scope });
  const fresh = wrap.firstElementChild;
  if (fresh) el.replaceWith(fresh);
}

// ---------------------------------------------------------------------------
// 交互
// ---------------------------------------------------------------------------

function bindEvents() {
  document.addEventListener("click", (e) => {
    const t = e.target instanceof Element ? e.target : null;
    if (!t) return;
    const btn = t.closest("[data-ai-action]");
    if (!btn || !btn.closest("#aiCard")) return;
    onAction(btn.dataset.aiAction, btn);
  });

  document.addEventListener("input", (e) => {
    const t = e.target;
    if (!(t instanceof HTMLElement) || !t.closest("#aiCard")) return;
    if (!(t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement)) return;
    const field = t.dataset.aiField;
    if (!field || field === "remember") return;
    setField(field, t.value);
    if (state.remember) persist();
  });

  document.addEventListener("change", (e) => {
    const t = e.target;
    if (!(t instanceof HTMLElement) || !t.closest("#aiCard")) return;
    const field = t.dataset.aiField;
    if (!field) return;
    if (field === "preset") onPresetChange(t.value);
    else if (field === "provider") onProviderChange(t.value);
    else if (field === "remember") onRememberChange(!!t.checked);
    else if (field in state.settings) {
      setField(field, t.value);
      if (state.remember) persist();
    }
  });
}

function setField(field, value) {
  const v = String(value === undefined || value === null ? "" : value);
  if (field === "apiKey") state.settings.apiKey = v.slice(0, 500);
  else if (field === "baseUrl") state.settings.baseUrl = v.slice(0, 500);
  else if (field === "model") state.settings.model = v.slice(0, 120);
  else if (field === "maxTokens") state.settings.maxTokens = v.replace(/[^\d]/g, "").slice(0, 5);
  else return;
  state.touched = true;
  state.selftest = null;
}

function onPresetChange(id) {
  const presets = currentPresets();
  const p = presets.find((x) => x.id === id);
  if (!p) return;
  state.settings.preset = p.id;
  if (p.id !== "custom") {
    state.settings.provider = p.provider === "anthropic" ? "anthropic" : "openai";
    state.settings.baseUrl = p.baseUrl || "";
    state.settings.model = p.model || "";
  }
  state.touched = true;
  state.selftest = null;
  if (state.remember) persist();
  refreshAiCard();
}

function onProviderChange(v) {
  state.settings.provider = v === "anthropic" ? "anthropic" : "openai";
  const p = currentPresets().find((x) => x.id === state.settings.preset);
  if (!p || p.provider !== state.settings.provider) state.settings.preset = "custom";
  state.touched = true;
  state.selftest = null;
  if (state.remember) persist();
  refreshAiCard();
}

function onRememberChange(on) {
  state.remember = !!on;
  if (state.remember) {
    persist();
    toast("已在本机浏览器记住设置（含 API Key）");
  } else {
    forgetSaved();
    toast("已取消记住，并清除本机保存的设置");
  }
  refreshAiCard();
}

function clearSaved() {
  forgetSaved();
  if (state.status && state.status.configured) applyStatusDefaults();
  else state.settings = defaultSettings();
  state.selftest = null;
  toast("已清除本机保存的设置");
  refreshAiCard();
}

function onAction(action, btn) {
  if (action === "toggle-settings") {
    state.settingsOpen = !state.settingsOpen;
    refreshAiCard();
    return;
  }
  if (action === "view") {
    state.view = kindOf(btn);
    refreshAiCard();
    return;
  }
  if (action === "generate") {
    runInterpret(kindOf(btn));
    return;
  }
  if (action === "stop") {
    stopGeneration();
    return;
  }
  if (action === "prompt") {
    runPrompt(kindOf(btn));
    return;
  }
  if (action === "test") {
    runTest();
    return;
  }
  if (action === "clear-saved") {
    clearSaved();
    return;
  }
  if (action === "copy-result") {
    const kind = kindOf(btn);
    const res = state.results[kind];
    if (!res) return;
    const copied = kind === "poster" ? "已复制海报 JSON 原始文本" : "已复制解读正文";
    copyText(res.text)
      .then(() => toast(copied))
      .catch((err) => toast((err && err.message) || "复制失败", { error: true }));
    return;
  }
  if (action === "download-result") {
    const kind = kindOf(btn);
    const res = state.results[kind];
    if (!res) return;
    const p = state.chartPayload || {};
    const safe = (s) => String(s || "").replace(/[^\w一-龥.-]+/g, "");
    const filename = `sanming-ai-${kind}-${safe(p.date) || "chart"}.md`;
    downloadText(filename, res.text, "text/markdown;charset=utf-8");
    toast(`已开始下载 ${filename}`);
    return;
  }
  if (action === "download-poster") {
    const kind = kindOf(btn, "poster");
    const res = state.results[kind];
    const html = res && res.poster && res.poster.html ? String(res.poster.html) : "";
    if (!html) {
      toast("海报尚未生成或已失效，请重新生成", { error: true });
      return;
    }
    const p = state.chartPayload || {};
    const safe = (s) => String(s || "").replace(/[^\w一-龥.-]+/g, "");
    const filename = `sanming-poster-zonghe-${safe(p.date) || "chart"}.html`;
    downloadText(filename, html, "text/html;charset=utf-8");
    toast(`已开始下载 ${filename}`);
    return;
  }
  if (action === "help") {
    openHelp();
  }
}

// ---------------------------------------------------------------------------
// 动作：生成解读 / 提示词包 / 测试连接
// ---------------------------------------------------------------------------

async function runInterpret(kind) {
  if (state.active) {
    toast("已有生成任务在进行中，请稍候或先点「停止」");
    return;
  }
  if (!state.chartRef || !state.chartPayload) return;

  const token = state.runToken;
  const ctrl = new AbortController();
  state.abort = ctrl;
  state.active = kind;
  state.view = kind;
  delete state.errors[kind];
  delete state.notices[kind];
  startTimer();
  refreshAiCard();

  const started = Date.now();
  try {
    const res = await postJSON(
      "/api/interpret",
      { ...state.chartPayload, kind, ai: configPayload() },
      { signal: ctrl.signal },
    );
    if (state.runToken !== token) return;
    const poster = res && res.poster && typeof res.poster === "object" ? res.poster : null;
    if (!res || (!res.text && !(poster && poster.html))) throw new Error("服务端未返回解读正文");
    const text = res.text
      ? String(res.text)
      : (poster && poster.json !== undefined && poster.json !== null
        ? (typeof poster.json === "string" ? poster.json : JSON.stringify(poster.json, null, 2))
        : "");
    state.results[kind] = {
      text,
      title: res.title || KIND_TITLES[kind],
      provider: res.provider || state.settings.provider,
      model: res.model || state.settings.model,
      requestedModel: res.requestedModel || "",
      finishReason: res.finishReason || "",
      truncated: !!res.truncated,
      usage: res.usage || {},
      disclaimer: res.disclaimer || "",
      characterNote: res.characterNote || "",
      poster: res.poster || null,
      elapsedMs: Date.now() - started,
    };
    delete state.errors[kind];
    delete state.notices[kind];
  } catch (err) {
    if (state.runToken !== token) return;
    if (err && (err.name === "AbortError" || err.code === 20)) {
      state.notices[kind] = "已停止本次生成。可以重新生成，或改用提示词包。";
    } else {
      state.errors[kind] = (err && err.message) || "生成失败，请检查接口设置后重试";
    }
  } finally {
    if (state.runToken === token) {
      if (state.abort === ctrl) state.abort = null;
      if (state.active === kind) state.active = null;
      stopTimer();
      refreshAiCard();
    }
  }
}

function stopGeneration() {
  if (state.active && state.abort) {
    try { state.abort.abort(); } catch (_) { /* 忽略 */ }
  }
}

async function runPrompt(kind) {
  if (state.promptBusy || state.active) return;
  if (!state.chartPayload) return;
  state.promptBusy = kind;
  refreshAiCard();
  try {
    const res = await postJSON("/api/ai/prompt", { ...state.chartPayload, kind });
    const combined = (res && res.combined) || "";
    if (!combined) throw new Error("服务端未返回提示词包内容");
    const title = (res && res.title) || KIND_TITLES[kind];
    openModal({
      title: `提示词包 · ${title}`,
      html: `<div class="ai-help">
        <p class="hint">把下面整段内容复制给任意 AI（Cherry Studio、Claude、ChatGPT 等）。如果它支持单独填写「系统提示词」，就把【系统指令】段放进系统提示词，其余放进用户消息；不支持就整段粘贴。</p>
        <p class="hint">提示词包由本机 server.py 生成，不经过任何外部网络；点右上角「复制」即可。</p>
        <pre class="ai-prompt-pre">${esc(combined)}</pre>
      </div>`,
      copy: combined,
    });
  } catch (err) {
    toast((err && err.message) || "生成提示词包失败", { error: true });
  } finally {
    state.promptBusy = null;
    refreshAiCard();
  }
}

async function runTest() {
  if (state.testing) return;
  state.testing = true;
  state.selftest = null;
  refreshAiCard();
  try {
    const res = await postJSON("/api/ai/test", { ai: configPayload() });
    const reply = (res && res.reply) || "";
    const model = (res && res.model) || state.settings.model;
    state.selftest = { ok: true, text: `连接成功：${model} 回复「${reply || "（空）"}」（${providerName((res && res.provider) || state.settings.provider)}）` };
  } catch (err) {
    state.selftest = { ok: false, text: (err && err.message) || "连接失败" };
  } finally {
    state.testing = false;
    refreshAiCard();
  }
}

function openHelp() {
  const html = `<div class="ai-help">
    <ol>
      <li><b>推荐：填自己的 API Key 直连。</b>点「接口设置」，选服务预设（DeepSeek、Kimi、通义、智谱、OpenAI、Claude、本机 Ollama 等），填 API Key 与模型名，点「测试连接」确认可用，再点对应页签里的生成按钮。</li>
      <li><b>八字与紫微分开解读。</b>结果页分为「八字命盘 / 紫微斗数 / 综合印证」三个页签：<b>八字独立</b>解读只依据八字事实单（四柱、十神、藏干、格局旺衰、大运流年等）；<b>紫微独立</b>解读只依据紫微斗数事实单（十二宫、星曜、四化、大限等）；<b>综合印证</b>才把两侧盘面放在一起交叉对照。三份结果互不覆盖，可分别生成。</li>
      <li><b>综合印证海报（JSON）。</b>在「综合印证」页签里点「生成综合印证海报」，AI 按固定结构输出 JSON，本页自动把 JSON 套版成单文件水墨海报（内嵌在结果里，可预览、可下载 HTML）；也可在综合印证卡片点「综合印证海报」直接用脚本盘面事实生成本地海报，不经过 AI。若 AI 返回的 JSON 解析失败，页面会提示错误并照常显示原始文本。</li>
      <li><b>扩展：全局合参与角色匹配。</b>「综合印证」页签里另有「生成全局命理解读」（八字、紫微、命卦、星宿等合参）与「角色匹配 · 《大明王朝1566》」：按你的命盘推演性格底色、行事风格、做事态度与压力反应，再从 21 位人物里选 1 位主推、2 位备选。纯属娱乐，不是对剧中或历史人物的评价。</li>
      <li><b>不想填 Key：用提示词包。</b>每个页签都有对应的「提示词包」按钮，页面会把系统指令、排盘事实单与固定输出结构打包成一段文字；在弹窗里点「复制」，粘贴到 Cherry Studio、Claude、ChatGPT 等任意 AI 即可。</li>
      <li><b>AI 拿到的是什么？</b>就是你刚排出的这张盘：四柱、十神、藏干、大运流年、紫微十二宫、四化、格局，加上七项页面补算（星座、命卦、星宿等）。提示词要求 AI 只依据事实单解读、不得自行改盘，引用古籍只能引用事实单附带的原文，并明确标注补算项仅供参考。</li>
      <li><b>隐私：</b>API Key 只在点击「生成 / 测试连接」时经本机服务转发到你填写的接口，不写入服务器文件、不写日志、不在返回内容或错误信息里显示；勾选「记住」才会保存到本机浏览器。未点击时不会发起任何外网请求。出生信息默认只在本机脚本里处理；点「生成」时，排盘事实单（含出生日期）会发给你设置的 AI 接口。</li>
    </ol>
    <p class="hint">提示词包完全由本机 server.py 生成并显示在本页，不会发到任何外部服务。</p>
  </div>`;
  openModal({ title: "AI 解读 · 使用说明", html });
}
