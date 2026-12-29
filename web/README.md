# 三命合参 · 可交互排盘台（本地 Web）

以技能包 [`sanming-hecan` v2.0.0](https://github.com/Kennyshhy/bazi-ziwei) 为唯一推演后端的本地网页：
四柱八字、紫微斗数、梅花易数、六爻纳甲、古籍典藏，全部在一页之内完成；全局模式下还可联动你自己配置的 AI 接口，按**八字独立 / 紫微独立 / 综合印证**三种模式生成解读，另有**综合印证海报**、**全局命理解读**与**《大明王朝1566》角色匹配**趣味小环节，并可导出三张本地单文件水墨海报与文墨天机风格树状文本。

- **默认本地、AI 需你主动触发**：只监听 `127.0.0.1`，页面不加载 CDN/字体/统计脚本；出生信息默认只在本机内存里交给 Python 脚本处理。只有你在全局模式点击「AI 解读」卡片里的生成按钮或「测试连接」时，本机服务才会把排盘事实单（测试连接只发一句「请只回复：OK」）发往你自己填写的 AI 接口；不配置接口也可用「提示词包」复制给任意 AI 本体。
- **更新也只在你点击时联网**：顶栏 ⟳「检查更新」才会访问 GitHub Releases；应用启动、排盘与界面操作都不发起任何网络请求，也没有后台自动检查。
- **零构建**：Python 标准库 HTTP 服务 + 原生 ES Modules / CSS，无 npm、无打包步骤、无第三方依赖。
- **不编造**：所有排盘、起卦、引文都来自 `scripts/sanming.py` 与技能包 `assets/classics` 的可核验材料；算法补层只是脚本补算的参考信号，本地海报只排版算法层与安星引擎事实；AI 解读只是把盘面事实单交给模型按固定提示词组织语言，卡片内固定附免责声明。
- **分开解读与海报**：排盘结果分「八字命盘 / 紫微斗数 / 综合印证」三个页签，八字与紫微分开显示、分开 AI 解读，综合印证再做双盘对账。本地海报与 AI 印证海报均为单文件 HTML（CSS 内联、系统字体栈、无脚本、无外部请求），可直接保存或打印为 PDF。
- **先选模式再排盘**：载入后先选「全局模式」（需设置/输入本机密码）或「询问者对话模式」（逐步问答 + 纯文字事实摘要，不需要密码）；同一张盘可随时切换展示方式，不会重新排盘。

---

## 快速开始

### 前置条件

- Python 3.10+（仅用标准库；技能脚本自身的要求以仓库说明为准）。
- 技能目录 [https://github.com/Kennyshhy/bazi-ziwei](https://github.com/Kennyshhy/bazi-ziwei) 已克隆。服务按以下顺序自动定位技能脚本：
  1. 环境变量 `SANMING_DIR`；
  2. 本仓库内 `skills/sanming-hecan/`（`web` 上一级仓库根下的技能包，含 `scripts/sanming.py`）；
  3. 兼容旧布局：`web/` 直接位于技能目录内（`web` 的上一级含 `scripts/sanming.py`）；
  4. 独立部署：`web` 的上一级 `repo/bazi-ziwei`。

**方式 A（推荐，本仓库自带）**：`web/` 与技能包 `skills/sanming-hecan/` 同在仓库内，克隆后直接启动：

```text
bazi-ziwei/                ← https://github.com/Kennyshhy/bazi-ziwei
├─ skills/sanming-hecan/   ← 技能包
│  ├─ scripts/sanming.py
│  └─ assets/classics/
└─ web/                    ← 本目录（软件）
   └─ server.py
```

**方式 B（独立放置）**：把 `web/` 与技能仓库并列，或任意位置加 `SANMING_DIR`：

```text
<任意目录>/
├─ repo/
│  └─ bazi-ziwei/          ← https://github.com/Kennyshhy/bazi-ziwei
└─ web/                    ← 本目录
```

```powershell
# PowerShell
$env:SANMING_DIR = "D:\path\to\bazi-ziwei"
python server.py --open
```

```bash
# bash / zsh
SANMING_DIR=/path/to/bazi-ziwei python server.py --open
```

### 启动

```bash
cd web
python server.py            # 默认 http://127.0.0.1:8765
python server.py --open     # 启动后自动打开浏览器
python server.py --port 9000 --verbose
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `--host` | `127.0.0.1` | 监听地址。默认仅本机可访问；改成 `0.0.0.0` 会暴露给局域网，请自行评估隐私风险。 |
| `--port` | `8765` | 监听端口；被占用时换一个，如 `--port 8766`。 |
| `--open` | 关 | 启动 0.6 秒后调用系统浏览器打开页面。 |
| `--verbose` | 关 | 在终端输出每条请求日志与错误堆栈（排障用）。 |
| `--no-open` | 关 | 不自动打开系统浏览器（仅 `--open` 生效）。 |
| `--gui` | exe 双击默认开 | 打开桌面应用窗口（`web/desktop.py`，pywebview：Windows Edge WebView2 / macOS WKWebView / Linux WebKit2GTK）托管服务；源码模式 `python server.py --gui` 也可用。 |
| `--no-gui` | 关 | exe 内强制命令行模式（不开窗口，适合脚本 / CI 调用）。 |

按 `Ctrl+C` 停止服务。命令行模式启动成功时会打印技能版本、技能路径与访问地址（桌面窗口模式不打印，地址由窗口自己加载）。

### 桌面应用与安装包（Windows / macOS / Linux，可选）

不想装 Python、想双击就用？`web/tools/build_exe.py` 把网页版打成桌面应用（PyInstaller onedir + pywebview；仅打包时需要依赖，运行机器无需 Python）：

```powershell
python -m pip install "pyinstaller>=6.11" "pywebview>=6"
python web/tools/build_exe.py              # Windows：dist/sanming-hecan/；macOS：dist/sanming-hecan.app + zip；Linux：dist/sanming-hecan/ + tar.gz
python web/tools/build_exe.py --console    # 保留控制台窗口（排障用）
python web/tools/build_release.py          # 发布构建：跑测试 → 打包 → Windows 安装包 → dist/release/ + SHA256SUMS.txt（--skip-tests 跳过测试）
```

**三平台外壳（`web/desktop.py`）**

| 平台 | 系统 WebView | 单实例 | 图标 | 用户数据目录 |
|---|---|---|---|---|
| Windows | Edge WebView2（`gui="edgechromium"`） | 命名互斥体 `Local\sanming-hecan-single-instance`，重复启动把已有窗口提到前台后退出 | `web/static/favicon.ico`（`WM_SETICON` 设任务栏图标） | `%LOCALAPPDATA%\sanming-hecan` |
| macOS | WKWebView（`gui="cocoa"`） | 文件锁 `instance.lock`，重复启动直接退出 | `.app` 包内 `.icns`（由 `build_exe.py` 用 `sips` / `iconutil` 从 `web/static/icon.png` 生成） | `~/Library/Application Support/sanming-hecan` |
| Linux | GTK / Qt WebKit（由 pywebview 自动选择） | 文件锁 `instance.lock`，重复启动直接退出 | `web/static/icon.png` 传给 pywebview | `$XDG_DATA_HOME/sanming-hecan` 或 `~/.local/share/sanming-hecan` |

- 双击打开**独立应用窗口**（自己的标题栏、任务栏 / Dock 图标与 Alt-Tab 条目，不是浏览器标签页）；关闭窗口即退出整个进程。端口被占时自动改用后续端口（8766 起）。
- 为什么用 onedir：onefile 每次启动都要解压整包到 `%TEMP%\_MEIxxxx`（慢且会残留）；onedir 就地运行、启动快，且**排盘引擎在进程内运行**（`web/engine.py` 把 `scripts/sanming.py` 当模块加载后直接调用），不再为每次请求派生第二个进程。
- 主题 / 界面锁等 localStorage 持久化在用户数据目录的 `webview` 下（Windows 为 `%LOCALAPPDATA%\sanming-hecan\webview`）；导出 JSON / Markdown / HTML 海报走系统「另存为」对话框，站外链接用系统浏览器打开。
- 目录内已内置 `scripts/`、`assets/`、`web/static`、`web/templates`，数据仍只在本机处理。`--no-gui` 退回命令行方式（`sanming-hecan.exe --no-gui --port 8766`）；源码模式可用 `python server.py --gui` 体验同一窗口。

**Windows 安装包（Inno Setup 6）**

`python web/tools/build_release.py` 先跑测试（`--skip-tests` 可跳过），再调用 `build_exe.py`，然后找 `ISCC.exe`（环境变量 `ISCC` → PATH → 默认安装位置）编译 `web/tools/installer.iss`，把 `sanming-hecan-setup-2.0.0.exe`、绿色版 `sanming-hecan-2.0.0-windows-portable.zip` 与 `SHA256SUMS.txt` 汇总到 `dist/release/`：

- 默认按**当前用户**安装到 `%LOCALAPPDATA%\Programs\sanming-hecan`（`PrivilegesRequired=lowest`，向导里可改为为所有用户安装）；开始菜单文件夹「三命合参」含应用与卸载快捷方式；「桌面图标」为可选任务（默认不勾）；卸载项注册在 Windows「应用和功能」。
- `AppMutex=Local\sanming-hecan-single-instance`：应用在运行时安装向导会提示先关闭；卸载前自动结束仍在运行的实例。
- 安装时检测 Microsoft Edge WebView2 运行时，未检测到会弹消息框提示安装 Evergreen 运行时（Windows 11 通常自带）。
- 向导为简体中文：`web/tools/ChineseSimplified.isl` 来自 Inno Setup 社区非官方翻译（https://github.com/kira-96/Inno-Setup-Chinese-Simplified-Translation），仅用于安装向导文本。
- 静默安装（应用内更新用的 `/SILENT /NORESTART`）完成后会自动启动应用。

**macOS（由 CI 构建，未经本机实测）**

- `build_exe.py` 产出 `dist/sanming-hecan.app` 与 `dist/sanming-hecan-2.0.0-macos.zip`（用系统 `ditto` 打包）；没有 `.dmg` / `.pkg`。
- 未签名 / 未公证：首次打开需在 Finder 里右键 → 打开。

**Linux（由 CI 构建，未经本机实测）**

- `build_exe.py` 产出 `dist/sanming-hecan/` 与 `dist/sanming-hecan-2.0.0-linux-x64.tar.gz`，压缩包内含 `sanming-hecan/` 与 `install.sh`（拷贝到 `~/.local/opt/sanming-hecan`、在 `~/.local/bin/sanming-hecan` 建软链，并现场生成带绝对路径 `Exec=` / `Icon=` 的 `~/.local/share/applications/sanming-hecan.desktop`）。构建时用系统 `python3`（需 `python3-gi`、`gir1.2-webkit2-4.1`、`gir1.2-gtk-3.0`）；`web/tools/hooks/hook-gi.repository.WebKit2.py` 负责把 WebKit2 typelib 收进包。注意 `gi.repository.WebKit2` 是运行时动态生成的模块，必须配合 `web/tools/hooks/pre_safe_import_module/hook-gi.repository.WebKit2.py`（调用 `add_runtime_module`）才会被 PyInstaller 当作运行时模块执行常规 hook，否则 typelib 不会被收集。
- 运行需要系统已装 GTK3 + WebKit2GTK（如 Debian / Ubuntu 的 `python3-gi`、`gir1.2-webkit2-4.1`）。
- 目前只在 CI（ubuntu-22.04）上构建与冒烟，尚未在真实 Linux 桌面上实测。

**发布与 CI**

- `.github/workflows/release.yml`：推送 tag `v*`（或手动指定 tag）触发，在 windows-latest / macos-15-intel（Intel x64）/ ubuntu-22.04 上分别构建，合并资产并重算 `SHA256SUMS.txt`，用 `RELEASE_NOTES.md` 作为说明创建 GitHub Release 并上传资产。
- `.github/workflows/tests.yml`：测试矩阵（Python 3.9 / 3.12 / 3.13 × ubuntu-22.04 / windows-latest）+ 三平台桌面打包与冒烟作业（`desktop-windows` / `desktop-linux` / `desktop-macos`，均以 `--no-gui` 运行打包产物后调用 `web/tools/smoke_api.py`）。
- 图标：Windows 用 `web/static/favicon.ico`，macOS / Linux 用 `web/static/icon.png`；版本资源取自 `scripts/sanming.py` 的 `VERSION`。

### 检查更新（顶栏 ⟳，仅点击时联网）

顶栏右侧的 ⟳ 按钮（`#updateBtn`，`web/static/js/update.js`）是应用里**唯一**会访问外网的入口；应用启动、排盘、切页签都不联网。

1. **检查**：`GET /api/update/check` → 服务端读 GitHub Releases API（`https://api.github.com/repos/Kennyshhy/bazi-ziwei/releases`，仓库可用环境变量 `SANMING_UPDATE_REPO` 覆盖），按 semver 与当前版本比较（跳过草稿与预发布），并按当前平台挑资产：
   - Windows：`sanming-hecan-setup-<版本>.exe`
   - macOS：`sanming-hecan-<版本>-macos.zip`
   - Linux：`sanming-hecan-<版本>-linux-x64.tar.gz`
2. **下载并校验**：点「下载更新」→ `POST /api/update/download` `{tag}`。服务端会**重新查询** GitHub（不信任前端传来的地址），只接受 GitHub 域名下的 https 链接，下载到 `user_data_dir()/updates/`（先写 `.part` 临时文件，校验通过才改名），再按资产的 GitHub `digest` 或发布附件 `SHA256SUMS.txt` 校验 SHA-256；不一致会删除文件并报错（HTTP 502）。
3. **安装**：`POST /api/update/install` `{filename}`，只接受 `user_data_dir()/updates/` 目录内的文件。
   - **Windows**：写入 `apply-update.ps1` 助手（PowerShell，不隶属于应用进程树），等旧进程退出（释放单实例互斥体）后以 `/SILENT /NORESTART` 运行 Inno Setup 安装包；安装完成后由安装程序自动打开新版本；应用在接口返回约 1.2 秒后退出（若优雅关窗失败，5 秒后强制结束）。
   - **macOS / Linux**：不做静默替换，只在文件管理器（Finder / `xdg-open`）里定位已校验的压缩包，并提示解压后覆盖旧版 / 重新运行 `install.sh`。

下载文件位置（用户数据目录下的 `updates/`）：

| 平台 | 更新下载目录 |
|---|---|
| Windows | `%LOCALAPPDATA%\sanming-hecan\updates` |
| macOS | `~/Library/Application Support/sanming-hecan/updates` |
| Linux | `$XDG_DATA_HOME/sanming-hecan/updates` 或 `~/.local/share/sanming-hecan/updates` |

**隐私与安全边界**：更新检查与下载完全由你点击触发，没有后台轮询、启动自检或遥测；除 GitHub 域名（`api.github.com` / `github.com` / `objects.githubusercontent.com`）的 https 地址外一律拒绝。**注意**：目前所有构建都**未做代码签名**，SHA-256 校验只能防止下载损坏，**不能**防止发布账号被篡改；代码签名属于后续计划。

---

## 进入模式与四个视图

页面载入后先弹出「选择进入模式」门禁；未选模式前不显示排盘表单，也不可关闭或按 Esc 跳过：

| 模式 | 开启方式 | 可见内容 |
|---|---|---|
| **全局模式** | 首次进入设置 4–64 位本机密码（两次输入确认），之后每次进入输入密码 | 全部四个标签；完整盘面（四柱、十神、藏干、算法补层、大运流年、紫微十二宫、格局）、三个结果页签（八字命盘 / 紫微斗数 / 综合印证）、七项辅助信息、神煞释义、事实单 Markdown、树状文本、本地海报（八字 / 紫微 / 综合印证）、复制/下载 JSON；各页签的「AI 解读」卡片（八字独立 / 紫微独立 / 综合印证 / 印证海报 / 全局命理解读 / 角色匹配，需你主动点击生成） |
| **询问者对话模式** | 不需要密码 | 左侧 7 步问答收集资料；右侧只给简化盘头、七项辅助信息格子和纯文字事实摘要（可复制）。不显示技术盘面，不显示梅花 / 六爻 / 古籍标签，不开放事实单与 JSON 导出，**也没有 AI 解读卡片** |

- 模式只在本次页面会话内有效，**刷新后会重新询问**；全局密码摘要保存在浏览器 `localStorage`，刷新后进入全局仍需输入密码。
- 顶栏右侧的模式徽标可随时重新打开门禁切换：全局 → 询问者不需要密码；询问者 → 全局需要输入密码（尚未设置则先设置）。同一张盘在两种模式间切换只重绘展示，**不会重新调用脚本排盘**；从询问者流程切到全局时，左侧表单会自动同步为这张盘的出生信息。若在全局模式用表单另排了一张新盘，再切到询问者模式，右侧展示的是这张新盘的纯文字摘要，左侧问答会重置成新一轮并提示「右侧这张盘来自全局模式表单」，答完点「开始排盘」才会替换右侧结果。
- **密码只是本机界面锁**：以 16 字节随机盐 + SHA-256 摘要存于 `localStorage["sm-global-auth"]`，不加密任何排盘数据，不能替代系统账户，也无法阻止能使用这台电脑或开发者工具的人；输错不锁定次数；忘记密码可在校验页点「忘记密码？清除本地密码重设」；清除浏览器站点数据也会一并清除。请勿使用你的重要密码。
- 全局模式下请求 `/api/chart` 带 `mode:"developer"`，询问者模式带 `mode:"querent"`；脚本仅据此写入 `meta.output_mode` 与提示，不改动盘面事实。

### 1. 命盘（八字 + 紫微斗数）

左侧「出生信息」表单：

- 历法：阳历 / 农历（农历可选闰月）；钟点（时:分）/ 只知时辰（十二时辰）。
- 性别、分析日期（流年/大运以该日期取当值）、出生地（选填，用于时辰边界提示）、真太阳时（勾选后需填经度，东经为正）。
- 「高级口径」折叠：夏令时口径、紫微分年（农历年 / 立春）、紫微闰月规则、庚干四化表（通行 / 庚干同科）、已故年份（1500–2500，用于四化查表边界）。

点击「开始排盘」后，服务端调用 `sanming.py all … --format json`，一次返回；结果区分 **八字命盘 / 紫微斗数 / 综合印证** 三个页签（可随时切换，不重新排盘）：

- **四柱八字**：四柱干支、日主摘要、藏干明细、五行力量条形图（天干 + 地支本气计数，含数值标签与悬停提示）、刑冲合会、空亡、神煞（按柱位分列于年/月/日/时四柱下方，悬停看查法提示；点击任一神煞可看精评、古诀出处、脚本查法、通行释义与在四柱全局中的位置高亮）、大运时间轴（可横向滚动并点选查看大运详情）、流年选择；**算法补层**（格局 / 旺衰 / 调候 / 月令旺相 / 五行统计 / 天干关系 / 地支关系 / 整柱判定 / 自坐·星运·纳音，页面标明「脚本补算 · 仅作参考」）。
- **紫微斗数**：十二宫 4×4 盘面，四化层可切换（生年 / 大限 / 流年），可勾选杂曜；点击宫位查看星曜、四化、宫位信息详情。
- **综合印证（盘面速览）**：只并列八字与紫微两侧脚本事实（双盘概览 + 六维盘面事实对照），不写断语；下方「综合印证海报」按钮生成综合印证本地事实版海报。
- **命盘要览与格局**：由脚本给出的要点与格局列表。
- **辅助信息（本页补算）**：盘头下方七个可点击的格子——星座、命卦、星宿、胎元、身宫、命宫、胎息，每格标「补算」，点击弹出该格的值、口径依据与提醒；折叠区也列出七项依据。七项由 `supplement.py` 按通行口径补算，**脚本未输出、非古籍原文、不作断语**，不参与格局/用神判定（详见「口径与边界」第 10 条）。
- **事实单 Markdown**：弹窗查看并可一键复制（`all … --format markdown`）。
- **文本盘（树状）**：点击后调用 `POST /api/tree`（等价 `--format text`），弹窗查看文墨天机风格树状文本（紫微斗数命盘 + 八字命盘 + 算法补层），可复制。
- **本地海报**：八字页签「八字命盘海报」、紫微页签「紫微命盘海报」、综合印证页签「综合印证海报」——调用 `POST /api/poster` 生成单文件 HTML 海报，在弹窗内以 iframe 预览，并可「下载 HTML 海报」；综合印证未带 AI JSON 时为本地事实版（只排版算法层与安星引擎事实，标注「待 AI 印证」）。
- **复制 JSON / 下载 JSON**：`sanming-chart-<日期>-<性别>.json`。
- **AI 解读（仅全局模式，可选）**：每个页签下方有对应的「AI 解读」卡片，作用域分开——**八字页签**只有「八字独立」（`bazi`）；**紫微页签**只有「紫微独立」（`ziwei`）；**综合印证页签**有「综合印证」（`zonghe`）、「综合印证海报（JSON）」（`poster`）、「全局命理解读」（`global`）与「角色匹配 · 《大明王朝1566》」（`character`）。只有点击生成按钮才发起请求（非流式，可点「停止」中止）；结果可「复制解读」或「下载 Markdown」。没配置接口时可点「提示词包」，把同一套系统指令、排盘事实单与输出结构复制给任意 AI 本体（不经过任何外部网络）。
  - 八字独立解读按子平派展开，覆盖事业 / 财运 / 婚恋 / 子女 / 六亲 / 健康六大维度；紫微独立解读以三合派为主干，按 A→D 四层推进，流年按 🔴🟡⚪ 分层；综合印证以两份独立解读（或从事实单分别提炼的两盘主轴）为对账对象，用 🟢/🟡/🔴/⚪ 标注并按四类冲突规则判定。生成综合印证/海报时若本页已有两份独立解读，会一并作为 `reports` 传给后端（没有则由模型从事实单提炼主轴）。
  - **AI 印证海报**：在综合印证页签点「生成综合印证海报」后，模型按固定结构输出 poster JSON（strengths 3 / weaknesses 3 / conflicts 3 / dim 6 / nodes 5 / risks 3 / leverage 2 / advice 4），服务端解析、归一化并自动套版为单文件水墨海报，在卡片内以 iframe 预览，可「下载 HTML 海报」；若模型返回的不是合法 JSON，会提示解析失败并照常显示原始文本。
  - 「接口设置」：服务预设（DeepSeek / OpenAI / Kimi / 智谱 / 通义 / OpenRouter / Ollama / Anthropic / 自定义）、接口类型（OpenAI 兼容 / Anthropic）、Base URL、模型、输出上限、超时、API Key，并可「测试连接」（只发一句「请只回复：OK」，不带出生信息）。API Key 为密码框，只在点击生成/测试时经本机服务转发，不写盘、不写日志、不在错误信息或返回值中回显；只有勾选「记住到本机浏览器」才把设置（含 API Key 明文）存入 `localStorage["sm-ai-settings"]`，取消勾选或点「清除已保存的设置」即删除。
  - Anthropic 接口默认启用服务端拒答回退：请求带 `anthropic-beta: server-side-fallback-2026-07-01` 与 `fallbacks: "default"`；若接口不支持该字段（如兼容代理返回 400），会自动去掉它重试一次。模型若仍拒答（`stop_reason: "refusal"`）或输出被 `max_tokens` 截断，卡片会给出对应提示。
  - AI 生成内容仅作传统文化参考，卡片内固定附免责声明；角色匹配纯属娱乐，不是对剧中或历史人物的评价。

### 询问者对话模式（命盘标签内的简化视图）

左侧为逐步问答：所问事项（选填）→ 阳历/农历 → 出生日期（农历可勾闰月）→ 钟点或只知时辰 → 性别 → 出生地（选填）→ 确认信息摘要 → 开始排盘；可返回上一步修改、完成后可「修改信息」或「重新开始」。

右侧只呈现：基本资料、四柱与五行概览、大运与流年、紫微斗数结构、七项辅助信息格子，以及一段**零 Markdown 的纯文字事实摘要**（【所问事项】【基本资料】【四柱与五行】【大运与流年】【紫微斗数结构】【辅助信息（本页补算，脚本未输出）】【脚本提示】【说明】），可一键复制。**询问者模式不接入 AI**（没有 AI 解读卡片），不会自动生成吉凶断语、初判或结论；需要完整盘面或 AI 解读时按提示切换全局模式并输入密码。

### 2. 梅花易数

五种起卦方式，切换时只显示对应字段：

| 方式（界面） | 所需输入 |
|---|---|
| 时间起卦 | 起卦时间（日期 + 时刻，精确到分钟，必填） |
| 两数 | 两个整数 A、B（1–999999），可选起卦时间（只用于月令旺衰，留空按脚本当前时刻） |
| 物数占 | 一个整数（1–999999），可选起卦时间（时支数参与起卦，并定月令旺衰） |
| 指定卦象 | 上卦、下卦（八卦）+ 动爻（1–6），可选起卦时间（只用于月令旺衰） |
| 卦名 | 六十四卦短名（如「蛊」）+ 动爻（1–6），可选起卦时间（只用于月令旺衰） |

可选项：问事类别（脚本提供的 18 类）、所问事项、**外应**（只采用你亲手填写的内容，页面不会自动生成）、己身动静。

结果区呈现本卦 / 互卦 / 变卦、体用与旺衰、起卦算式说明、卦辞 / 大象 / 动爻爻辞与古籍引文；提供「复制 JSON」「下载 JSON」（`sanming-meihua-<method>-<YYYYMMDDHHmm>.json`，`method` 为 `time` / `numbers` / `number` / `trigram` / `hexagram`）。

### 3. 六爻纳甲

- 输入六爻：自初爻至上爻，每爻选择 6 老阴 / 7 少阳 / 8 少阴 / 9 老阳；也可点「程序模拟掷币」自动填入（页面会弹出提示，结果区顶部也会带警示框，**仅供演示**；正式占问请以亲手掷币结果为准）。
- 可选：起卦时间、问事类别（21 类）、所问事项；婚姻 / 感情类可填性别以便取用神。

结果区呈现：本卦与变卦（含宫位、五行、世应、六合/六冲等标记）、六亲纳甲六神表（可横向滚动）、旬空月破、用神 / 原神 / 忌神 / 仇神取用提示、三合候选与反吟伏吟提示、动爻爻辞、卦辞大象与古籍引文；提供「复制 JSON」「下载 JSON」（`sanming-liuyao-<YYYYMMDDHHmm>.json`）。

### 4. 古籍典藏

- **古籍引文**：来自 `assets/classics` 的 71 条引文，按 八字 26 / 紫微斗数 13 / 梅花易数 11 / 六爻纳甲 16 / 周易 5 分组；可按书名、篇章、原文、用法搜索，可按组筛选。
- **资料来源与说明**：折叠面板列出 `quoteNote` 说明与 8 部书的版本、来源链接、本包文件列（仅周易、梅花易数在包内有对应 JSON，其余显示「—」）。
- **周易六十四卦**：64 卦网格（卦名、上下卦、卦画符号），可按卦名 / 卦辞 / 大象 / 爻辞搜索；点击任一卦弹出详情（第 N 卦、上下卦徽标、卦辞、大象、爻辞列表，乾卦含「用九」共 7 条），支持复制全文与 Esc 关闭。

---

## 口径与边界

1. **脚本才是推演者**。页面上的排盘、起卦、断语、用神、格局、历史引文，均由本机服务调用技能仓库的 `scripts/sanming.py` 获得（进程内调用，见 `engine.py`）；前端不做吉凶判断、不补写断语、不缓存历史结果充当新结果。
2. **引文只引可核验原文**。古籍引文只取自技能包 `assets/classics`（`quotes.json`、`meihua_classic.json`、`zhouyi.json`），保留原书章节标注；查不到就写「本包未检得原文」，不编造、不改写、不把现代总结冒充古籍。
3. **不迎合、不恐吓**。输出保持脚本的中性表述，用于文化研究与自我反思，不构成医疗、法律、投资、婚恋等决策依据。术数属传统文化范畴，非科学预测。
4. **一事一占**。同一件事只起一卦（「初筮告，再三渎」）；页面不会在重复点击或调整参数时自动重起卦，已有卦象也不会因校准而改变，需要重新起卦须由你主动操作。
5. **外应只来自用户输入**。梅花易数的外应、己身动静等字段完全由用户填写，页面不自动生成、不脑补。
6. **模拟掷币仅供演示**。六爻的「程序模拟掷币」只是把随机数填进六爻方便体验；凡由程序生成的盘，界面都会注明「仅供演示」，真实占问请亲手掷币后录入。
7. **隐私与 AI 发送边界**。服务默认只绑定 `127.0.0.1`；API 响应带 `Cache-Control: no-store`，静态响应带 `no-cache`；页面不请求任何外部资源。出生信息默认只在本机处理、不写入文件（下载 JSON 只在你主动点击时由浏览器保存）。**只有**你点击「AI 解读」卡片里的任一生成按钮（八字独立 / 紫微独立 / 综合印证 / 印证海报 / 全局命理解读 / 角色匹配）或「测试连接」时，本机服务才会把排盘事实单（测试连接只发一句「请只回复：OK」）发往你在「接口设置」里填写的 AI 接口（或环境变量 `SANMING_AI_*` 指定的接口）；不点击不发送。API Key 只随该次请求由本机服务转发，不写盘、不写日志、不在错误信息或返回值中回显；勾选「记住到本机浏览器」时设置（含 API Key 明文）保存在本机浏览器 `localStorage`，取消勾选或点「清除已保存的设置」即删除。AI 接口返回的内容由该服务生成，不代表本页观点。
8. **脚本口径提示会原样呈现**。晚子时、夏令时、真太阳时、立春分年、闰月规则等边界情况，以脚本返回的 `meta` / 提示 / `warn` 为准；页面不会替脚本另行解释。
9. **神煞只作旁证，释义标明来源**。技能包古籍库（`assets/classics`）未收神煞专条，点击神煞看到的「作用」是现代通行释义整理，页面已标注「非古籍原文」；神煞只作辅助参考，不单独断吉凶，吉凶服从格局与用神（`references/bazi.md` §8）。释义避免恐吓与过度延伸（华盖、桃花、羊刃等均附「别过度延伸」提醒），宫位采用通行说法，仅帮助定位。
10. **七项辅助信息是本页补算，不是脚本输出**。星座、命卦、星宿、胎元、身宫、命宫、胎息由 `supplement.py` 按通行口径独立补算（星座取公历日期段、命卦取三元立春年、星宿取二十七宿农历月日、胎元月干进一支进三、胎息日干五合日支六合、命宫/身宫取子平法），页面每格与依据处均标「本页按通行口径补算 · 脚本未输出 · 非古籍原文 · 不作断语」。这些项目流派不一（尤其命宫/身宫与紫微斗数的同名宫位不是同一体系、星宿有二十七/二十八宿异说、星座交界日可能差一天），仅作定位与参考，不参与格局/用神判定，不写入事实单。
11. **双模式与密码边界**。全局模式是本页的完整工作台，密码只作本机界面锁（加盐 SHA-256 摘要，不加密数据、不替代系统账户、可用开发者工具绕过、忘记可清除重设、清除站点数据会丢失）；询问者对话模式不设密码、不显示技术盘面与梅花/六爻/古籍，也**不接入 AI**、不提供任何 AI 断语或自动解读。全局模式的「AI 解读」默认不显示任何内容，只有你点击生成时才调用你自己配置的 AI 接口（不配置则只可复制提示词包）。模式选择仅保存在内存，刷新重问。
12. **更新只在点击时联网**。顶栏 ⟳「检查更新」是应用里唯一会访问外网的入口（GitHub Releases API 与发布资产）；应用启动、排盘、界面操作都不发起网络请求，也没有后台自动检查。下载的安装包保存在用户数据目录的 `updates/` 下并按 SHA-256 校验；未签名构建的 SHA-256 只能防传输损坏，不能防发布账号被篡改。

---

## 目录结构

```text
web/
├─ server.py                 # 本地 HTTP 服务 + JSON API（标准库；含 /api/poster、/api/tree、/api/update/*；--gui 打开桌面窗口）
├─ engine.py                 # 进程内排盘引擎：加载 scripts/sanming.py 并在当前进程内调用（StringIO 捕获 stdout/stderr，锁串行化）
├─ app_paths.py              # 源码 / 打包（_MEIPASS）路径解析 + user_data_dir() / icon_png_path() / platform_tag()
├─ updater.py                # 检查更新 / 下载并校验 SHA-256 / 启动安装（纯标准库；仅用户点击时联网，只接受 GitHub 域名与 updates 目录内文件）
├─ supplement.py             # 七项辅助信息补算（星座/命卦/星宿/胎元/身宫/命宫/胎息，纯标准库）
├─ ai.py                     # AI 解读：六类提示词拼装（bazi/ziwei/zonghe/poster/global/character）、提示词包、OpenAI 兼容 / Anthropic 调用、harness 环境变量 Key 自动检测（约 1200 行）
├─ ai_cli.py                 # AI 解读命令行：任意 harness / 终端直接调用（--status / --test / --kind … / --prompt-only），与 /api/interpret 同一套逻辑与 Key 解析
├─ posters.py                # 单文件水墨海报渲染（八字四柱 / 紫微十二宫 / 综合印证本地事实版与 AI 版；约 1570 行）
├─ desktop.py                # 桌面应用外壳（pywebview：Windows Edge WebView2 / macOS WKWebView / Linux WebKit2GTK：独立窗口、单实例、任务栏 / Dock 图标、另存为对话框；不参与排盘）
├─ templates/                # 海报样式与页面骨架（CSS 内联、系统字体栈、无脚本、无外部请求）
│  ├─ poster-base.css        # 海报基础样式（纸墨配色、页眉页脚、打印）
│  ├─ bazi-pan.css           # 八字四柱盘海报样式
│  ├─ bazi-pan.html          # 八字海报页面骨架
│  ├─ ziwei-pan.css          # 紫微十二宫盘海报样式
│  ├─ ziwei-pan.html         # 紫微海报页面骨架
│  ├─ zonghe-poster.css      # 综合印证海报样式
│  └─ zonghe-poster.html     # 综合印证海报页面骨架
├─ daming1566.py             # 《大明王朝1566》21 位角色性格卡（角色匹配环节素材）
├─ static/
│  ├─ index.html             # 单页应用（模式门禁 + 四个视图 + 弹窗 + Toast）
│  ├─ favicon.svg
│  ├─ favicon.ico           # Windows exe 图标 / 桌面窗口图标（与 favicon.svg 同款绘制）
│  ├─ icon.png              # macOS / Linux 窗口图标（macOS 的 .icns 由 build_exe.py 用 sips / iconutil 生成）
│  ├─ css/styles.css         # 全部样式（明/暗主题、响应式、打印）
│  └─ js/
│     ├─ main.js             # 启动、标签切换、主题、全局 tooltip 与错误提示
│     ├─ mode.js             # 进入模式门禁、本地口令（SHA-256 摘要 + 纯 JS 回退）、模式切换
│     ├─ util.js             # $、esc、toast、openModal、initSeg、fetch 缓存等
│     ├─ chart.js            # 命盘：表单 → /api/chart、/api/factsheet；三个结果页签（八字/紫微/综合印证）；算法补层；树状文本与本地海报；七格弹窗；询问者对话与纯文字摘要
│     ├─ ai.js               # AI 解读卡片：按页签作用域选择类型、接口设置、生成/停止、复制/下载、提示词包、测试连接、AI 印证海报预览与下载
│     ├─ update.js           # 检查更新：顶栏 ⟳ 按钮 → /api/update/check、/download、/install 的弹窗流程
│     ├─ meihua.js           # 梅花易数：五种起卦方式 → /api/meihua
│     ├─ liuyao.js           # 六爻纳甲：六爻录入/模拟掷币 → /api/liuyao
│     └─ classics.js         # 古籍典藏：引文筛选/搜索、资料来源、周易六十四卦
├─ tools/
│  ├─ smoke_api.py           # API 冒烟测试（真实起服务后运行）
│  ├─ dump_schema.py         # 开发辅助：打印 JSON 结构
│  ├─ inspect_all.py         # 开发辅助：查看 /api/chart 返回结构
│  ├─ json_get.py            # 开发辅助：命令行取 JSON 路径
│  ├─ build_exe.py           # 打包桌面应用（PyInstaller onedir + pywebview；Windows / macOS / Linux）
│  ├─ build_release.py       # 发布构建：测试 → 打包 → Windows 安装包 → dist/release/ + SHA256SUMS.txt（--skip-tests）
│  ├─ hooks/                 # PyInstaller 自定义 hook：hook-gi.repository.WebKit2.py + pre_safe_import_module/
│  ├─ installer.iss          # Windows 安装程序（Inno Setup 6：当前用户安装、开始菜单、卸载项、WebView2 检测）
│  └─ ChineseSimplified.isl  # Inno Setup 社区非官方简体中文向导翻译（仅安装向导文本）
└─ README.md
```

前端之间的约定：所有请求都走同源 `/api/*`；`util.js` 的 `cachedJSON()` 只缓存 `GET` 元数据（`/api/meta`、`/api/classics`），排盘/起卦一律 `POST` 实时计算。

---

## HTTP API

所有接口返回 UTF-8 JSON；错误统一为 `{"error": "说明"}`。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | `{ok: true, skill: "sanming-hecan", version: "2.0.0"}` |
| GET | `/api/meta` | 技能元信息：`name`、`version`、`repo`、`shichen[12]`、`trigrams[8]`、`meihuaCategories[18]`、`liuyaoCategories[21]` |
| GET | `/api/classics` | 古籍资料：`quoteGroups`、`quoteSources`、`quoteNote`、`categoryExcerpts`、`keyExcerpts`、`zhouyi[64]` |
| POST | `/api/chart` | 排盘（八字 + 紫微），返回 `{meta, bazi, ziwei, supplement}`；`bazi.enrich` 为算法补层，`supplement` 为七项页面补算 |
| POST | `/api/factsheet` | 排盘事实单，请求体同 `/api/chart`（接受 `mode`），返回 `{markdown}`（含【算法补层 · 参考信号】）；不含七项补算 |
| POST | `/api/poster` | 生成单文件 HTML 海报（八字 / 紫微 / 综合印证），返回 `{ok, type, mode, html, filename, disclaimer}`；详见下文 |
| POST | `/api/tree` | 文墨天机风格树状文本，请求体同 `/api/chart`，返回 `{ok, text}`（与 CLI `--format text` 相同） |
| POST | `/api/meihua` | 梅花易数，返回 `{meihua, meta}` |
| POST | `/api/liuyao` | 六爻纳甲，返回 `{liuyao, meta}` |
| GET | `/api/ai/status` | AI 配置状态（**非敏感**）：`service`、`provider`、`baseUrl`、`model`、`hasKey`、`keySource`（`SANMING_AI_API_KEY` / 自动检测到的 harness 环境变量名，如 `ANTHROPIC_AUTH_TOKEN`，或空）、`keyLabel`（展示名）、`configured`、`maxTokens`、`timeout`、`providers`、`presets[9]`、`kinds[6]`（顺序 `bazi, ziwei, zonghe, poster, global, character`）、`hint`；**不含 API Key** |
| POST | `/api/ai/prompt` | 生成「提示词包」（不调用任何 AI 接口）：请求体同 `/api/chart` + `kind`（`bazi` \| `ziwei` \| `zonghe` \| `poster` \| `global` \| `character`，缺省 `global`）+ 可选 `reports`；返回 `{ok, kind, title, system, user, combined, suggestedMaxTokens, disclaimer, characterNote, factsheet}` |
| POST | `/api/interpret` | AI 解读：请求体同 `/api/chart` + `kind` + `ai`（可选配置）+ 可选 `reports`；返回 `{ok, kind, title, text, provider, model, requestedModel, finishReason, truncated, usage, disclaimer, characterNote}`；`kind=poster` 时另含 `poster` 字段 |
| POST | `/api/ai/test` | 连通性测试：`{ai: {…}}`，只发一句「请只回复：OK」，不带出生信息；返回 `{ok, provider, model, reply, usage}` |
| GET | `/api/update/check` | 检查更新（**仅调用时**访问 GitHub Releases）：`{current, latest, hasUpdate, platform, tag, releaseTag, name, notes, publishedAt, htmlUrl, prerelease, asset: {name, size, digest, url} \| null}`；更新错误返回 502 |
| POST | `/api/update/download` | 下载并校验当前平台安装包：`{tag}`（服务端重新查询 GitHub，不信任前端 URL）；返回 `{filename, sha256, size, verified, latest, tag}`（不返回本机绝对路径）；已是最新 / 无当前平台资产 / tag 已过期返回 400，下载或校验失败返回 502 |
| POST | `/api/update/install` | 安装 / 在文件管理器中显示已下载的安装包：`{filename}`（只允许 `updates/` 目录内的文件名）；返回 `{action, message, exiting}`；Windows 返回 `exiting: true`，应用约 1.2 秒后退出；文件名不合法返回 400 |

### POST `/api/chart` 与 `/api/factsheet` 请求体

| 字段 | 类型 / 取值 | 默认 | 说明 |
|---|---|---|---|
| `calendar` | `solar` \| `lunar` | `solar` | 历法 |
| `date` | `YYYY-MM-DD` | 必填 | 出生日期 |
| `leap` | bool | `false` | 农历闰月（仅 `calendar=lunar` 时有效） |
| `timeMode` | `hour` \| `shichen` | `hour` | 钟点或只知时辰 |
| `hour` | `HH:MM` | — | `timeMode=hour` 时必填 |
| `shichen` | `子`…`亥` | — | `timeMode=shichen` 时必填 |
| `sex` | `男` \| `女` | 必填 | 性别 |
| `place` | string ≤ 40 | 空 | 出生地（时辰边界提示用） |
| `trueSolar` | bool | `false` | 是否启用真太阳时 |
| `longitude` | -180 ~ 180 | — | `trueSolar=true` 时必填（东经为正） |
| `dstPolicy` | `auto` \| `standard` | `auto` | 夏令时口径 |
| `now` | `YYYY-MM-DD` | 空 | 分析日期（当值大运 / 流年） |
| `ziweiYear` | `lunar` \| `lichun` | `lunar` | 紫微分年 |
| `leapRule` | `fix` \| `same` | `fix` | 紫微闰月规则 |
| `sihuaVariant` | `standard` \| `geng-tong-ke` | `standard` | 庚干四化表 |
| `deceasedYear` | 四位年份 1500–2500 | 空 | 已故年份（查表边界） |
| `mode` | `auto` \| `developer` \| `querent` | `auto`（不传则不附加 `--mode`） | 解读模式：页面全局模式传 `developer`、询问者对话模式传 `querent`；仅影响 `meta.output_mode` 与提示，不改盘面 |

`/api/chart` 额外返回 `supplement`：`{source:"page-supplement", available, label, disclaimer, order[7], items:{xingzuo, minggua, xingxiu, taiyuan, shengong, minggong, taixi}}`，每项含 `label/value/sub/basis/note`。补算异常时 `available:false` 并给降级说明，不影响其余盘面。星宿按八字输入的出生农历（`bazi.input.lunar`）起算，缺失时退回紫微安星农历；闰月按本月计并在 `note` 注明；若与紫微晚子时换日安星日不同，`note` 会说明差异。

### AI 解读：`/api/interpret`、`/api/ai/prompt`、`/api/ai/test`

`/api/interpret`、`/api/ai/prompt` 的请求体 = `/api/chart` 字段 + `kind`（六类：`bazi` 八字独立解读 / `ziwei` 紫微独立解读 / `zonghe` 综合印证 / `poster` 综合印证海报（JSON） / `global` 全局命理解读 / `character` 《大明王朝1566》角色匹配；缺省 `global`）。事实单一律按开发者完整模式重新生成（与页面 `mode` 无关），再拼入页面补算七项；`kind` 属于 `QUOTE_KINDS = bazi/ziwei/zonghe/poster/global` 时加载 `assets/classics/quotes.json` 的 `quoteGroups` 可引用原文清单（`bazi` 取 `bazi` 组、`ziwei` 取 `ziwei` 组，`zonghe` / `global` 取全部；`poster` 以固定 JSON Schema 为主），`kind=character` 另附 `daming1566.py` 的 21 位角色设定卡。只有 `poster` 要求模型只输出纯 JSON（不要 Markdown 代码块或解释）；其余五类都要求模型只输出 Markdown 正文、不得自行重算盘面、结尾附固定免责声明。

`/api/interpret` 与 `/api/ai/test` 还接受可选的 `ai` 对象（优先级：请求体 `ai` > 环境变量 `SANMING_AI_*` > 自动复用当前 harness 环境变量里的 API Key > 默认值；`/api/ai/prompt` 不需要 `ai`，不会发起任何外网请求）：

| 字段 | 类型 / 取值 | 默认 | 说明 |
|---|---|---|---|
| `provider` | `openai` \| `anthropic`（`openai-compatible` 等别名归一为 `openai`） | `openai`（或 `SANMING_AI_PROVIDER`） | `openai` = OpenAI 兼容 `{base}/chat/completions`；`anthropic` = Anthropic `{base}/v1/messages`（原始 HTTP，`anthropic-version: 2026-10-21`） |
| `baseUrl` | http(s) URL ≤ 500，不含空白/用户名密码 | `https://api.openai.com/v1` / `https://api.anthropic.com` | 可填到 `/v1` 或完整端点（自动补全路径、去尾部 `/`） |
| `model` | ≤ 120 字符 | 按 Base URL 主机匹配预设（如 `api.deepseek.com` → `deepseek-chat`、`api.moonshot.cn` → `moonshot-v1-8k`），否则 `gpt-4o-mini` / `claude-opus-5-5` | 模型名 |
| `apiKey` | ≤ 500 字符，不含空白 | 空（或 `SANMING_AI_API_KEY`；再不行自动复用 harness 环境变量，见下） | Anthropic 必填；OpenAI 兼容接口若 Base URL 为本机回环地址（如 Ollama）可留空，否则必填 |
| `maxTokens` | 64–64000 | openai 兼容 4096；anthropic 16000 | 非流式输出上限；`claude-opus-5-5` 默认启用自适应思考，思考 token 也计入上限，故留足空间。长报告（如 `zonghe`）在 16000 下可能收到 `truncated` 提示，可调高至 64000 重试（实际可接受上限取决于模型与接口，超出会被接口拒绝） |
| `timeout` | 10–600 秒 | openai 兼容 180；anthropic 300 | 单次请求超时 |

环境变量：`SANMING_AI_PROVIDER`、`SANMING_AI_BASE_URL`、`SANMING_AI_API_KEY`、`SANMING_AI_MODEL`、`SANMING_AI_MAX_TOKENS`、`SANMING_AI_TIMEOUT`。页面预设 9 个（DeepSeek、OpenAI、Moonshot Kimi、智谱 GLM、通义千问、OpenRouter、Ollama、Anthropic Claude、自定义），只含公开接口地址与示例模型名。

**自动复用 harness 环境变量里的 API Key（v1.6.0）**：页面/请求没填 `apiKey`、也没设 `SANMING_AI_API_KEY` 时，服务按顺序检测当前运行环境里已有的 Key（只读环境变量，不写盘、不回显；定义见 `web/ai.py` 的 `HARNESS_KEY_SOURCES`）：`ANTHROPIC_API_KEY`、`ANTHROPIC_AUTH_TOKEN`（两者尊重 `ANTHROPIC_BASE_URL` / `ANTHROPIC_MODEL`）、`OPENAI_API_KEY`（尊重 `OPENAI_BASE_URL` / `OPENAI_MODEL`）、`DEEPSEEK_API_KEY`、`MOONSHOT_API_KEY`、`ZHIPUAI_API_KEY`、`ZHIPU_API_KEY`、`DASHSCOPE_API_KEY`、`OPENROUTER_API_KEY`、`SILICONFLOW_API_KEY`、`GROQ_API_KEY`、`MISTRAL_API_KEY`、`XAI_API_KEY`、`GEMINI_API_KEY`、`GOOGLE_API_KEY`。取第一个非空项，配它所属服务的地址与默认模型（如 `DEEPSEEK_API_KEY` → `https://api.deepseek.com/v1` · `deepseek-chat`）。**安全限制**：自动检测到的 Key 只会发往它所属服务的主机，或本机回环地址（本地网关/代理）；若页面显式换了别的 provider 或 Base URL，不会带上该 Key，而是按未配置报错并在错误里点明来源变量名。全部没有时返回 400 并提示：在页面「接口设置」填 Key、设 `SANMING_AI_API_KEY`，或用「提示词包」交给宿主 AI 本体。

**命令行（任意 harness 可直接调用）**：`python web/ai_cli.py --status` 查看 Key 来源与接口（不出网）；`--test` 连通性测试；`--kind bazi|ziwei|zonghe|poster|global|character --solar 1990-05-15 --hour 12:00 --sex 男 [--out 文件] [--poster-out 海报.html]` 生成解读（与 `/api/interpret` 同一套逻辑与 Key 解析）；`--prompt-only` 只打印提示词包（不出网、不需要 Key）。另有 `--ai-provider/--ai-base-url/--ai-model/--api-key/--max-tokens/--timeout`、`--bazi-report-file/--ziwei-report-file`、`--json`、`--now/--place/--true-solar/--longitude/--dst-policy/--ziwei-year/--leap-rule/--sihua-variant/--deceased-year`。`--api-key` 会出现在进程命令行里，能设环境变量时优先用环境变量。

调用细节：

- **OpenAI 兼容**：请求体 `{model, messages:[system, user], max_tokens, stream:false}`，`Authorization: Bearer <key>`（有 Key 时）；若接口返回 400 且错误详情同时提到 `max_tokens` 与 `max_completion_tokens`（如 o 系列推理模型），自动改用 `max_completion_tokens` 重试一次。
- **Anthropic**：请求体 `{model, max_tokens, system, messages:[{role:"user", content}], fallbacks:"default"}`，请求头 `x-api-key`、`anthropic-version: 2026-10-21`、`anthropic-beta: server-side-fallback-2026-07-01`（服务端拒答回退，不需要客户端维护模型列表）；若接口返回 400 且错误详情提到 `fallback` 或 `anthropic-beta`（如兼容代理不支持），自动去掉 `fallbacks` 与该 beta 头重试一次。`stop_reason: "refusal"` 视为接口拒答（502）；`stop_reason: "max_tokens"` 标记 `truncated: true`。只取 `text` 块，忽略 `thinking` 块。
- **错误脱敏**：HTTP 错误只取响应体里的 `error.message` / `msg` 等短说明（截断 180 字），把其中出现的 API Key 替换为 `***` 后再拼进错误消息；API Key 不写盘、不写日志、不出现在任何返回值中。
- `/api/ai/test`：Anthropic 用 `max(cfg.maxTokens, 2048)`（给自适应思考留空间），OpenAI 兼容用 `min(cfg.maxTokens, 64)`；只发「请只回复：OK」，不带出生信息，返回的 `reply` 折叠空白后截 80 字。

### POST `/api/meihua` 请求体

| 字段 | 类型 / 取值 | 说明 |
|---|---|---|
| `method` | `time` \| `numbers` \| `number` \| `trigram` \| `hexagram` | 默认 `time` |
| `time` | `YYYY-MM-DDTHH:MM` | 时间起卦时必填；其余方式仅用于月令旺衰，省略则按脚本当前时刻 |
| `numbers` | `[A, B]` 或 `"A,B"`，1–999999 | `method=numbers` |
| `number` | 整数 1–999999 | `method=number` |
| `upper` / `lower` | 八卦名（乾兑离震巽坎艮坤） | `method=trigram` |
| `hexagram` | 六十四卦短名（如「蛊」） | `method=hexagram` |
| `moving` | `"1"`…`"6"` | `trigram` / `hexagram` 必填 |
| `category` | `meta.meihuaCategories` 之一 | 选填 |
| `question` | 多行文本 ≤ 500 | 所问事项 |
| `waiying` | 单行文本 ≤ 200 | 外应（用户自填） |
| `selfState` | 单行文本 ≤ 40 | 己身动静 |

### POST `/api/liuyao` 请求体

| 字段 | 类型 / 取值 | 说明 |
|---|---|---|
| `lines` | 6 个 `6`/`7`/`8`/`9`（数组或逗号字符串），自初爻至上爻 | 必填；6 老阴、7 少阳、8 少阴、9 老阳 |
| `time` | `YYYY-MM-DDTHH:MM` | 选填（起卦时间） |
| `category` | `meta.liuyaoCategories` 之一 | 选填 |
| `question` | 多行文本 ≤ 500 | 所问事项 |
| `genderForMarriage` | `男` \| `女` | 婚姻 / 感情类取用神用 |

### 状态码与限制

- `400`：请求体不是合法 JSON、字段缺失 / 取值非法，AI 配置不完整 / 不合法（如未知 provider、非 http(s) Base URL、缺 API Key、`kind` 非法），或更新接口参数不合法（已是最新版本、发布无当前平台资产、安装包文件名不合法；返回具体原因）。
- `404`：未知路径或对未注册路径使用的方法（如 `GET /api/chart`）。
- `413`：请求体超过 2 MB。
- `422`：上游 `sanming.py` 执行失败（脚本报错信息会被整理后返回）。
- `500`：服务内部错误；加 `--verbose` 可在终端看到堆栈。
- `502`：AI 接口调用失败（认证失败、限流、超时、返回格式异常、模型拒答 `refusal` 等；错误消息已脱敏，不回显 API Key）；更新检查 / 下载 / 校验失败也返回 502（如连不上 GitHub、发布缺少校验值、SHA-256 不一致——校验失败的下载文件会被删除）。
- 排盘引擎在当前进程内运行（`web/engine.py`：把 `scripts/sanming.py` 当模块加载后调用 `main(argv)`，用 StringIO 捕获 stdout/stderr，一把可重入锁串行化）；不再派生 Python 子进程，也无 90 秒子进程超时（脚本为纯计算、无阻塞 I/O，单次排盘毫秒级）。冻结打包与源码模式走同一条路径，报错语义一致（argparse 报错 → `ok=False`，stderr 原文整理后返回 422）。AI 请求为**非流式**，单次超时默认 180 秒（OpenAI 兼容）/ 300 秒（Anthropic），可调 10–600 秒；`/api/interpret` 会先跑两次排盘（事实单 + 补算），再调用 AI 接口。更新接口（`web/updater.py`，纯标准库）只在用户点击 ⟳「检查更新」时访问 GitHub（查询超时 15 秒 / 下载超时 120 秒），应用启动与排盘不联网。

---

## 冒烟测试

先启动服务，再在另一个终端运行：

```bash
cd web
python -X utf8 tools/smoke_api.py                 # 默认 http://127.0.0.1:8765
python -X utf8 tools/smoke_api.py http://127.0.0.1:9000
```

脚本逐项打印 `[PASS]` / `[FAIL]`，覆盖：静态资源（含 `mode.js`、`ai.js`）与路径穿越防护、`/api/health`、`/api/meta`、`/api/classics`、命盘基本盘 / 农历 / 时辰 / 真太阳时 / 各高级口径 / 晚子时 / 闰月 / 错误输入、**七项补算（5 组场景值与声明、立春前按立春年推命卦、闰月星宿注明）**、**`mode` 参数（developer / querent / auto / 非法 400、不改盘面、仍带补算）**、`/api/factsheet`（含 `mode` 可用、不写入补算）、**AI 解读（`/api/ai/status` 非敏感字段与预设、`/api/ai/prompt` 六类提示词包（bazi / ziwei / zonghe / poster / global / character）、非法 `kind` / 非 JSON / 非法 `provider` / 非 http(s) Base URL / 含空白 API Key 等 400；不发起任何外网请求）**、梅花五种方式与全部 18 类别、六爻静卦 / 全动 / 全部 21 类别 / 错误输入，以及 JSON 协议层错误。全部通过时以 `ALL PASS` 结束，否则退出码为 1。

---

## 常见问题

- **启动提示「找不到技能脚本」**：确认 `skills/sanming-hecan/scripts/sanming.py` 存在（`web` 在仓库根目录内时位于 `skills/sanming-hecan/`；旧布局位于 `web` 的上一级；独立部署时位于上一级 `repo/bazi-ziwei` 下），或设置 `SANMING_DIR` 指向技能目录（exe 已内置脚本与数据，不受此影响）。
- **端口被占用**：`python server.py --port 8766`（exe 桌面窗口模式下会自动改用 8766 起的空闲端口）。
- **exe 双击没弹出窗口 / 想以命令行方式运行**：先确认已安装 Microsoft Edge WebView2 运行时（Windows 11 自带；Windows 10 可装 Evergreen 运行时）且没有被杀毒软件拦截；可用 `sanming-hecan.exe --no-gui --port 8766` 走命令行方式排查；启动失败（内置文件缺失、端口全占、WebView2 不可用等）时会弹系统消息框说明原因。
- **再次双击没反应**：已有一个实例在跑时，Windows 会把已有窗口提到前台后退出（命名互斥体单实例）；macOS / Linux 是文件锁单实例，重复启动会直接退出、不会新开窗口——不是没启动。
- **首次运行被 SmartScreen 拦下 / 提示“Windows 已保护你的电脑”**：Windows 构建（安装包与绿色版）未做代码签名，属正常现象；点「更多信息 → 仍要运行」即可。目前所有平台都没有代码签名 / 公证。
- **安装或启动时提示缺少 WebView2**：安装向导会检测 Microsoft Edge WebView2 运行时，未检测到会弹消息框；Windows 11 通常自带，Windows 10 可装 Evergreen 运行时（https://developer.microsoft.com/microsoft-edge/webview2/），装完重新启动应用即可。
- **macOS 打不开 / 提示“无法验证开发者”**：macOS 产物由 CI 构建、未签名、未公证；首次打开请在 Finder 里右键 `sanming-hecan.app` → 打开，再在弹窗里确认。解压后把 `sanming-hecan.app` 拖到「应用程序」即可（没有 `.dmg` / `.pkg`）。
- **Linux 启动失败 / 提示缺少 webkit2gtk**：运行需要系统已装 GTK3 + WebKit2GTK（如 Debian / Ubuntu 的 `python3-gi`、`gir1.2-webkit2-4.1`）。Linux 产物目前只在 CI（ubuntu-22.04）上构建与冒烟，尚未在真实桌面实测；排查时可在终端运行 `~/.local/opt/sanming-hecan/sanming-hecan --no-gui --port 8766` 看输出。
- **检查更新失败 / 想回退到旧版本**：更新只下载并校验安装包，不改动你的排盘数据与设置；下载失败或校验不过会直接报错（不会装上半成品）。想回退时，到 GitHub Releases 页面下载旧版本安装包重新安装即可（Windows 直接覆盖安装，macOS 用旧 `.app` 覆盖，Linux 解压后重跑 `install.sh`）。下载的安装包留在 `updates/` 目录：Windows `%LOCALAPPDATA%\sanming-hecan\updates`，macOS `~/Library/Application Support/sanming-hecan/updates`，Linux `$XDG_DATA_HOME/sanming-hecan/updates`（或 `~/.local/share/sanming-hecan/updates`）。
- **为什么应用启动不自动检查更新**：更新检查只在点击 ⟳ 时进行（不在后台联网），需要时手动点一下；应用也不会在启动时提示新版本。
- **导出文件存到哪了 / 为什么弹另存为**：桌面窗口模式下导出 JSON / Markdown / HTML 海报会弹系统「另存为」对话框，自己选保存位置；源码 + 浏览器模式则由浏览器下载目录接管。
- **页面操作后提示 422**：这是上游脚本返回的错误（例如输入超出脚本允许范围），按提示修正输入即可；需要细节时用 `--verbose` 启动查看。
- **为什么结果和别处排的不一样**：所有口径（晚子时、真太阳时、夏令时、立春分年、闰月、四化表）都以本技能脚本的设置为准；页面上切换的选项会原样传给脚本，`meta` 中也会体现。
- **切换明暗主题**：右上角按钮切换，选择保存在浏览器 `localStorage`（键 `sm-theme`），不涉及排盘数据。
- **忘记全局模式密码 / 密码能保护隐私吗**：在校验页点「忘记密码？清除本地密码重设」即可重设，没有次数锁定。它只是本机界面锁（加盐 SHA-256 摘要存 `localStorage`），不加密数据、不替代系统账户，也不能阻止他人用开发者工具或直接调用本机 API；清除浏览器站点数据会一并清除。隐私的根本保障是服务只监听 `127.0.0.1`，且只有你主动点击生成/测试时才会把排盘事实单发往你自己填写的 AI 接口（详见下一条）。
- **刷新后为什么又问模式**：模式选择只在内存里（刷新重问），这样共用电脑时不会自动停在全局模式；全局密码摘要会保留，重新进入全局仍需输入密码。
- **七项辅助信息为什么和别处不同 / 算不算断语**：它们由 `supplement.py` 按通行口径补算，流派不一（命宫/身宫有中气过宫等异说、星宿有二十七/二十八宿差别、星座交界日可能差一天），仅作定位参考，不参与格局/用神判断，也不是古籍原文或吉凶断语。
- **询问者对话模式是 AI 在回答吗**：不是。询问者模式不接入 AI（没有 AI 解读卡片），只做逐步问答收集与脚本事实的纯文字转写，不生成吉凶断语、初判或结论。AI 解读只在全局模式的命盘结果下方、由你点击按钮触发。
- **AI 解读会把我的出生信息发到哪里？** 只有你在全局模式点击任一 AI 生成按钮（八字独立 / 紫微独立 / 综合印证 / 印证海报 / 全局命理解读 / 角色匹配）时，排盘事实单（由本机脚本生成，含出生信息与盘面事实）才会经本机服务发往你在「接口设置」里填写的 AI 接口（或环境变量 `SANMING_AI_*` 指定的接口）；不点不发。点「测试连接」只发一句「请只回复：OK」，不带出生信息。点「提示词包」只在本机生成文字，不发起任何网络请求。
- **不填 API Key 能用吗？** 可以。不配置接口时仍可用各类型的「提示词包 · <类型>」按钮（八字命理解读 / 紫微斗数解读 / 八字·紫微综合印证 / 综合印证海报（JSON） / 全局命理解读 / 《大明王朝1566》角色匹配），把同一套系统指令、排盘事实单与输出结构粘贴给 Cherry Studio、Claude、ChatGPT 等任意 AI。OpenAI 兼容接口若填本机地址（如 Ollama `http://127.0.0.1:11434/v1`）可留空 Key；Anthropic 接口必须填 Key。
- **Anthropic 接口的 `anthropic-beta` / `fallbacks` 是什么？** 调用 Anthropic `/v1/messages` 时本页默认带 `anthropic-beta: server-side-fallback-2026-07-01` 与 `fallbacks: "default"`，由接口在安全策略拒答时自动回退到默认回退模型；若该接口（如兼容代理）不支持此字段并返回 400，本页会自动去掉它重试一次。若模型仍拒答（`stop_reason: "refusal"`）或输出被 `max_tokens` 截断，卡片会给出对应提示（可调大「输出上限」或换模型）。
- **API Key 存在哪里？** 默认不存：只在点击生成/测试时随该次请求由本机服务转发，不写盘、不写日志、不在错误或返回值中回显。只有你勾选「接口设置 → 记住到本机浏览器」才会连同其它设置存入本机浏览器 `localStorage["sm-ai-settings"]`（明文）；取消勾选或点「清除已保存的设置」即删除。
- **没填 API Key 也能用吗？** 能：若当前运行环境（Claude Code、Cherry Studio Agent、DeepSeek Harness 等 harness）已经注入了 `ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN` / `OPENAI_API_KEY` / `DEEPSEEK_API_KEY` 等环境变量，本服务会自动复用（`/api/ai/status` 的 `keySource` 会显示来源变量名），无需再填；自动检测到的 Key 只发往它所属服务的主机或本机回环地址，不会发往其它 Base URL。都没有时才会提示你自己填 Key（或改用提示词包）。
- **AI 解读和别处算命软件有什么不同？** 提示词强制模型以《排盘事实单》与《页面补算》为唯一数据来源，不得自行重算或编造盘面；引用古籍只能引用随提示词提供的原文清单；不同体系冲突要直说；不做宿命论断言、不给医疗/法律/投资等确定性指令；结尾必须附固定免责声明。但 AI 输出仍由第三方模型生成，可能出现幻觉，请自行核对盘面事实。
