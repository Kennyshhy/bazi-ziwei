// 三命合参 · 检查更新（仅用户主动点击时联网；应用启动与排盘过程不发起任何网络请求）
import { $, esc, getJSON, postJSON, openModal, closeModal, toast } from "./util.js";

const state = { info: null, downloaded: null, busy: false };

function fmtSize(bytes) {
  const n = Number(bytes) || 0;
  if (n >= 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  if (n >= 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${n} B`;
}

function platformLabel(p) {
  if (p === "windows") return "Windows";
  if (p === "macos") return "macOS";
  if (p === "linux") return "Linux";
  return p || "当前平台";
}

function setBody(html) {
  const body = $("#modalBody");
  if (body) body.innerHTML = html;
}

function renderError(message, hint = "") {
  setBody(
    `<p class="upd-p upd-err">${esc(message)}</p>` +
      (hint ? `<p class="upd-hint">${esc(hint)}</p>` : "") +
      `<div class="upd-actions"><button type="button" class="btn btn-sm" data-upd-action="close">关闭</button></div>`
  );
}

function releaseLink(info) {
  const url = String(info.htmlUrl || "");
  if (!/^https:\/\//.test(url)) return "";
  return `<a class="btn btn-ghost btn-sm" href="${esc(url)}" target="_blank" rel="noopener noreferrer">打开发布页</a>`;
}

function renderInfo(info) {
  if (!info.hasUpdate) {
    setBody(
      `<p class="upd-p">当前已是最新版本：<strong>v${esc(info.current)}</strong></p>` +
        `<p class="upd-hint">仓库最新发布：${esc(info.releaseTag || "（暂无发布）")} · ${esc(platformLabel(info.platform))}</p>` +
        `<div class="upd-actions"><button type="button" class="btn btn-sm" data-upd-action="close">关闭</button>${releaseLink(info)}</div>`
    );
    return;
  }
  const notes = String(info.notes || "").trim();
  const asset = info.asset;
  const assetLine = asset
    ? `<p class="upd-hint">安装包：${esc(asset.name)}（${fmtSize(asset.size)}）· 下载后自动校验 SHA-256</p>`
    : `<p class="upd-p upd-err">该发布没有 ${esc(platformLabel(info.platform))} 平台的安装包。</p>`;
  setBody(
    `<p class="upd-p">发现新版本：<strong>v${esc(info.latest)}</strong> <span class="upd-hint">（当前 v${esc(info.current)}）</span></p>` +
      `<p class="upd-hint">发布：${esc(info.name || info.tag)}${info.publishedAt ? " · " + esc(String(info.publishedAt).slice(0, 10)) : ""}</p>` +
      (notes ? `<pre class="upd-notes">${esc(notes)}</pre>` : "") +
      assetLine +
      `<div class="upd-actions">` +
      (asset ? `<button type="button" class="btn btn-primary btn-sm" data-upd-action="download">下载更新</button>` : "") +
      `<button type="button" class="btn btn-ghost btn-sm" data-upd-action="close">关闭</button>${releaseLink(info)}</div>`
  );
}

function renderReady(res, message, platform) {
  const isWin = platform === "windows";
  setBody(
    `<p class="upd-p">${esc(message)}</p>` +
      `<p class="upd-hint">已下载并校验：${esc(res.filename)}（${fmtSize(res.size)}，SHA-256 一致）</p>` +
      `<div class="upd-actions">` +
      `<button type="button" class="btn btn-primary btn-sm" data-upd-action="install">${isWin ? "立即安装并重启" : "在文件管理器中显示"}</button>` +
      `<button type="button" class="btn btn-ghost btn-sm" data-upd-action="close">稍后</button></div>`
  );
}

async function onCheck() {
  if (state.busy) return;
  state.busy = true;
  state.info = null;
  state.downloaded = null;
  openModal({ title: "检查更新", html: `<p class="upd-p">正在连接 GitHub 查询最新发布…</p>` });
  try {
    const info = await getJSON("/api/update/check");
    state.info = info;
    renderInfo(info);
  } catch (err) {
    renderError(`检查更新失败：${(err && err.message) || "未知错误"}`, "检查更新需要能访问 github.com；本应用不会在后台自动联网。");
  } finally {
    state.busy = false;
  }
}

async function onDownload() {
  const info = state.info;
  if (!info || state.busy) return;
  state.busy = true;
  setBody(`<p class="upd-p">正在下载并校验 ${esc(info.asset.name)}（${fmtSize(info.asset.size)}）…请勿关闭窗口。</p>`);
  try {
    const res = await postJSON("/api/update/download", { tag: info.tag });
    state.downloaded = res;
    const msg = info.platform === "windows"
      ? "下载并校验通过（SHA-256 一致）。点击「立即安装并重启」后应用将退出，安装完成后自动打开新版本。"
      : "下载并校验通过（SHA-256 一致）。点击下方按钮在文件管理器中显示安装包并按提示覆盖旧版。";
    renderReady(res, msg, info.platform);
  } catch (err) {
    renderError(`下载失败：${(err && err.message) || "未知错误"}`);
  } finally {
    state.busy = false;
  }
}

async function onInstall() {
  const res = state.downloaded;
  if (!res || state.busy) return;
  state.busy = true;
  setBody(`<p class="upd-p">正在启动安装程序…</p>`);
  try {
    const out = await postJSON("/api/update/install", { filename: res.filename });
    if (out.exiting) {
      setBody(
        `<p class="upd-p">${esc(out.message)}</p>` +
          `<p class="upd-hint">如果没有自动重新打开，请从开始菜单 / 桌面快捷方式手动启动「三命合参」。</p>`
      );
      toast("安装程序已启动，应用即将退出…");
    } else {
      setBody(
        `<p class="upd-p">${esc(out.message)}</p>` +
          `<div class="upd-actions"><button type="button" class="btn btn-sm" data-upd-action="close">关闭</button></div>`
      );
    }
  } catch (err) {
    renderError(`安装失败：${(err && err.message) || "未知错误"}`);
  } finally {
    state.busy = false;
  }
}

export function initUpdateView() {
  const btn = $("#updateBtn");
  if (btn) btn.addEventListener("click", onCheck);
  document.addEventListener("click", (e) => {
    const t = e.target instanceof Element ? e.target : null;
    if (!t) return;
    const act = t.closest("[data-upd-action]");
    if (!act) return;
    const action = act.dataset.updAction;
    if (action === "close") closeModal();
    else if (action === "download") onDownload();
    else if (action === "install") onInstall();
  });
}
