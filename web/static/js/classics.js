// 三命合参 · 古籍典藏视图（引文与周易六十四卦均来自技能包 assets/classics）
import {
  $, $$, esc, toast, initSeg, cachedJSON, debounce, safeUrl, openModal,
} from "./util.js";

const GROUP_ORDER = ["bazi", "ziwei", "meihua", "liuyao", "zhouyi"];
const GROUP_LABELS = {
  bazi: "八字", ziwei: "紫微斗数", meihua: "梅花易数", liuyao: "六爻纳甲", zhouyi: "周易",
};
const TRIGRAM_SYMBOLS = {
  乾: "☰", 兑: "☱", 离: "☲", 震: "☳", 巽: "☴", 坎: "☵", 艮: "☶", 坤: "☷",
};

const state = { data: null, group: "all", query: "", zyQuery: "" };

export function initClassicsView() {
  const view = $("#view-classics");
  if (!view) return;

  initSeg(view, "clsMode", (value) => {
    const quotesPane = $("#clsQuotesPane");
    const zyPane = $("#clsZhouyiPane");
    if (quotesPane) quotesPane.hidden = value !== "quotes";
    if (zyPane) zyPane.hidden = value !== "zhouyi";
  });

  const search = $("#clsSearch");
  if (search) {
    search.addEventListener("input", debounce(() => {
      state.query = search.value.trim();
      renderQuotes();
    }, 120));
  }
  const filters = $("#clsFilters");
  if (filters) {
    filters.addEventListener("click", (e) => {
      const btn = e.target instanceof Element ? e.target.closest(".filter-chip[data-group]") : null;
      if (!btn) return;
      state.group = btn.dataset.group || "all";
      renderQuotes();
    });
  }
  const zySearch = $("#zySearch");
  if (zySearch) {
    zySearch.addEventListener("input", debounce(() => {
      state.zyQuery = zySearch.value.trim();
      renderZhouyi();
    }, 120));
  }
  const grid = $("#zyGrid");
  if (grid) {
    grid.addEventListener("click", (e) => {
      const tile = e.target instanceof Element ? e.target.closest(".hex-tile[data-name]") : null;
      if (!tile || !state.data) return;
      const h = (state.data.zhouyi || []).find((x) => x.name === tile.dataset.name);
      if (h) openZhouyi(h);
    });
  }

  renderQuotes();
  renderZhouyi();

  cachedJSON("/api/classics")
    .then((cls) => {
      state.data = cls || {};
      renderSources();
      renderQuotes();
      renderZhouyi();
    })
    .catch((err) => {
      const msg = (err && err.message) || "加载古籍资料失败";
      const list = $("#clsQuotesList");
      if (list) list.innerHTML = `<div class="card empty-state"><p>${esc(msg)}</p></div>`;
      const zy = $("#zyGrid");
      if (zy) zy.innerHTML = `<p class="note-line">${esc(msg)}</p>`;
      toast(msg, { error: true });
    });
}

function buildItems(cls) {
  const groups = cls.quoteGroups || {};
  const order = [
    ...GROUP_ORDER.filter((g) => g in groups),
    ...Object.keys(groups).filter((g) => !GROUP_ORDER.includes(g)),
  ];
  const items = [];
  order.forEach((g) => {
    (groups[g] || []).forEach((q) => items.push({ group: g, ...q }));
  });
  const counts = {};
  order.forEach((g) => { counts[g] = (groups[g] || []).length; });
  return { items, order, counts };
}

function renderQuotes() {
  const list = $("#clsQuotesList");
  const filters = $("#clsFilters");
  const countEl = $("#clsCount");
  if (!list) return;
  if (!state.data) {
    if (countEl) countEl.textContent = "加载中…";
    return;
  }
  const { items, order, counts } = buildItems(state.data);
  const total = items.length;

  if (filters) {
    const chip = (value, label, n) => `<button type="button" class="filter-chip${state.group === value ? " is-active" : ""}" data-group="${esc(value)}" aria-pressed="${state.group === value}">${esc(label)} ${n}</button>`;
    filters.innerHTML = [
      chip("all", "全部", total),
      ...order.map((g) => chip(g, GROUP_LABELS[g] || g, counts[g])),
    ].join("");
  }

  const q = state.query.toLowerCase();
  const filtered = items.filter((it) => {
    if (state.group !== "all" && it.group !== state.group) return false;
    if (!q) return true;
    const hay = [it.book, it.chapter, it.quote, it.use].filter(Boolean).join("\n").toLowerCase();
    return hay.includes(q);
  });

  if (countEl) {
    const narrow = state.query || state.group !== "all";
    countEl.textContent = `共 ${filtered.length} 条${narrow ? `（全部 ${total} 条）` : ""}`;
  }

  if (!filtered.length) {
    list.innerHTML = `<div class="card empty-state"><p>没有找到匹配的引文${state.query ? `（关键词：${esc(state.query)}）` : ""}。</p></div>`;
    return;
  }

  list.innerHTML = filtered.map((it) => `<article class="quote-card">
    <div class="quote-head">
      <span class="group-tag">${esc(GROUP_LABELS[it.group] || it.group)}</span>
      <span class="quote-src">《${esc(it.book || "")}》${it.chapter ? ` · ${esc(it.chapter)}` : ""}</span>
    </div>
    <blockquote>${esc(it.quote || "")}</blockquote>
    ${it.use ? `<p class="quote-use"><b>用法</b>${esc(it.use)}</p>` : ""}
  </article>`).join("");
}

function renderSources() {
  const host = $("#clsSources");
  if (!host || !state.data) return;
  const cls = state.data;
  const note = cls.quoteNote ? `<p class="src-note">${esc(cls.quoteNote)}</p>` : "";
  const rows = (cls.quoteSources || []).map((s) => {
    const url = safeUrl(s.url);
    const link = url
      ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(url)}</a>`
      : "—";
    const local = s.local ? `<code>${esc(s.local)}</code>` : "—";
    return `<tr><td>《${esc(s.book || "")}》</td><td>${esc(s.edition || "")}</td><td>${link}</td><td>${local}</td></tr>`;
  }).join("");
  host.innerHTML = `${note}<div class="src-table-wrap"><table class="src-table">
    <thead><tr><th>书名</th><th>版本</th><th>来源链接</th><th>本包文件</th></tr></thead>
    <tbody>${rows}</tbody>
  </table></div>`;
}

// ---------------------------------------------------------------------------
// 周易六十四卦
// ---------------------------------------------------------------------------

function renderZhouyi() {
  const grid = $("#zyGrid");
  const countEl = $("#zyCount");
  if (!grid) return;
  if (!state.data) {
    if (countEl) countEl.textContent = "加载中…";
    return;
  }
  const all = state.data.zhouyi || [];
  const q = state.zyQuery.toLowerCase();
  const shown = all
    .map((h, idx) => ({ h, idx }))
    .filter(({ h }) => {
      if (!q) return true;
      const hay = [h.name, h.upper, h.lower, h.gua_ci, h.daxiang, ...(h.yao_ci || [])].filter(Boolean).join("\n").toLowerCase();
      return hay.includes(q);
    });

  if (countEl) {
    countEl.textContent = q ? `匹配 ${shown.length} 卦（共 ${all.length} 卦）` : `共 ${shown.length} 卦`;
  }
  if (!shown.length) {
    grid.innerHTML = `<p class="note-line">没有找到匹配的卦名或卦爻辞${state.zyQuery ? `（关键词：${esc(state.zyQuery)}）` : ""}。</p>`;
    return;
  }
  grid.innerHTML = shown.map(({ h, idx }) => `<button type="button" class="hex-tile" data-name="${esc(h.name)}" aria-label="查看${esc(h.name)}卦卦辞、大象与爻辞（第 ${idx + 1} 卦）">
    <span class="hex-tile-name">${esc(h.name)}</span>
    <span class="hex-tile-sub">上${esc(h.upper)}下${esc(h.lower)}</span>
    <span class="hex-tile-sym" aria-hidden="true">${esc(TRIGRAM_SYMBOLS[h.upper] || "")} ${esc(TRIGRAM_SYMBOLS[h.lower] || "")}</span>
  </button>`).join("");
}

function openZhouyi(h) {
  const all = (state.data && state.data.zhouyi) || [];
  const idx = all.indexOf(h);
  const upSym = TRIGRAM_SYMBOLS[h.upper] || "";
  const lowSym = TRIGRAM_SYMBOLS[h.lower] || "";
  const yao = h.yao_ci || [];
  const title = `周易 · ${h.name}（第 ${idx + 1} 卦）`;

  const copyLines = [
    title,
    `上${h.upper}（${upSym}）下${h.lower}（${lowSym}）`,
    "",
    `卦辞：${h.gua_ci || ""}`,
    `大象：${h.daxiang || ""}`,
    "",
    ...yao.map((t) => String(t)),
  ];

  const yaoHtml = yao.map((t, i) => {
    const parts = String(t).split("：");
    const head = parts.length > 1 ? parts[0] : String(i + 1);
    const body = parts.length > 1 ? parts.slice(1).join("：") : String(t);
    return `<li><span class="yao-idx">${esc(head)}</span>${esc(body)}</li>`;
  }).join("");

  const html = `<div class="zy-detail">
    <div class="zy-detail-top">
      <span class="zy-detail-name">${esc(h.name)}</span>
      <span class="zy-detail-badges">
        <span class="tag tag-soft">第 ${idx + 1} 卦</span>
        <span class="tag tag-soft">上${esc(h.upper)} ${esc(upSym)}</span>
        <span class="tag tag-soft">下${esc(h.lower)} ${esc(lowSym)}</span>
      </span>
    </div>
    <div>
      <div class="yp-label">卦辞 · 《周易》</div>
      <div class="classic-quote"><span class="cq-label">卦辞</span>${esc(h.gua_ci || "—")}</div>
    </div>
    <div>
      <div class="yp-label">大象 · 《周易》</div>
      <div class="classic-quote"><span class="cq-label">大象</span>${esc(h.daxiang || "—")}</div>
    </div>
    <div>
      <div class="yp-label">爻辞（${yao.length} 条）</div>
      <ul class="zy-yao-list">${yaoHtml || '<li>本包未检得爻辞。</li>'}</ul>
    </div>
  </div>`;

  openModal({ title, html, copy: copyLines.join("\n") });
}
