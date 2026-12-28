## 这次更新

桌面应用不再只属于 Windows：v2.0.0 把 `web/desktop.py` 扩展为 **Windows / macOS / Linux 三平台外壳**，并补上发行版真正缺的三件事——**安装程序**、**应用内检查更新**与**三平台发布流水线**。

- **Windows**：新增 Inno Setup 6 安装程序 `sanming-hecan-setup-2.0.0.exe`（默认按当前用户装到 `%LOCALAPPDATA%\Programs\sanming-hecan`，开始菜单「三命合参」，注册到「应用和功能」，安装时检测 WebView2 运行时），绿色目录版保留为 `sanming-hecan-2.0.0-windows-portable.zip`。
- **macOS / Linux**：`build_exe.py` 现在产出 `dist/sanming-hecan.app` + `sanming-hecan-2.0.0-macos.zip`（WKWebView）与 `dist/sanming-hecan/` + `sanming-hecan-2.0.0-linux-x64.tar.gz`（GTK / Qt WebKit，含 `install.sh` 与 `.desktop` 入口）。
- **检查更新**：顶栏新增 ⟳「检查更新」按钮——只有你点击时才访问 GitHub Releases（应用启动与排盘过程不联网）；下载后按 SHA-256 校验，Windows 上应用退出后静默运行安装包并自动打开新版本，macOS / Linux 只在文件管理器里显示已校验的压缩包。
- **发布工具**：`web/tools/build_release.py` 一键完成「测试 → 打包 → Windows 安装包 → `dist/release/` + `SHA256SUMS.txt`」；`.github/workflows/release.yml` 在 tag `v*` 时于 windows-latest / macos-latest / ubuntu-22.04 分别构建、合并资产并创建 GitHub Release。

排盘算法、网页端 AI 解读、海报与命令行模式均未改动。

### 改动文件（8 个修改 + 8 个新增，另 3 份文档）

- `web/updater.py`（新增）：更新检查 / 下载校验 / 启动安装（纯标准库）——读 GitHub Releases 列表、按 semver 挑出比当前版本新的正式版、按平台命名约定挑资产（Windows `sanming-hecan-setup-<ver>.exe`、macOS `sanming-hecan-<ver>-macos.zip`、Linux `sanming-hecan-<ver>-linux-x64.tar.gz`）；下载到 `user_data_dir()/updates/`（先写 `.part` 再原子改名），用资产自带的 GitHub `digest` 或发布附件 `SHA256SUMS.txt` 校验 SHA-256，不一致删除并报错；只接受 GitHub 域名（`api.github.com` / `github.com` / `objects.githubusercontent.com`）的 https 地址；只允许安装 `updates/` 目录内的文件；仓库可用环境变量 `SANMING_UPDATE_REPO` 覆盖
- `web/desktop.py`（重写为跨平台）：Windows 用 Edge WebView2（`gui="edgechromium"`）、命名互斥体 `Local\sanming-hecan-single-instance` + 把已有窗口提到前台、`WM_SETICON` 设任务栏图标；macOS 用 WKWebView（`gui="cocoa"`）、POSIX 文件锁 `instance.lock`、图标来自 `.app` 包；Linux 用 GTK / Qt WebKit（`gui=None` 由 pywebview 自动选择）、文件锁单实例、PNG 图标传给 pywebview；新增 `quit_app()` 供更新安装前关闭窗口；无控制台时的报错消息框也按平台适配（Windows `MessageBoxW` / macOS `osascript` / Linux `zenity` 或 `kdialog`）
- `web/app_paths.py`：新增 `user_data_dir()`（Windows `%LOCALAPPDATA%\sanming-hecan`、macOS `~/Library/Application Support/sanming-hecan`、Linux `$XDG_DATA_HOME/sanming-hecan` 或 `~/.local/share/sanming-hecan`）、`icon_png_path()`、`platform_tag()`
- `web/server.py`：新增 `GET /api/update/check`、`POST /api/update/download`、`POST /api/update/install`；下载接口由服务端重新查询 GitHub（不信任前端传来的 URL）；更新错误统一映射 502，参数不合法 400；Windows 安装启动后约 1.2 秒退出应用（`_schedule_shutdown(1.2)`）
- `web/static/index.html`、`web/static/css/styles.css`、`web/static/js/main.js`、`web/static/js/update.js`（新增）：顶栏 ⟳「检查更新」按钮（`#updateBtn`）与弹窗流程（检查 → 下载 → 安装 / 在文件管理器中显示），仅点击时调用接口
- `web/static/icon.png`（新增）：macOS / Linux 窗口图标
- `web/tools/installer.iss`（新增）：Windows 安装程序（Inno Setup 6）——按当前用户安装（`PrivilegesRequired=lowest`，向导里可改为为所有用户安装）、开始菜单「三命合参」（应用 + 卸载）、可选桌面图标任务（默认不勾）、卸载项注册到「应用和功能」、`AppMutex=Local\sanming-hecan-single-instance`、安装时检测 WebView2 运行时、静默安装后自动重启应用、卸载前结束运行中的实例
- `web/tools/ChineseSimplified.isl`（新增）：Inno Setup 社区非官方简体中文向导翻译（https://github.com/kira-96/Inno-Setup-Chinese-Simplified-Translation），仅用于安装向导文本
- `web/tools/build_exe.py`：支持三平台打包——Windows 仍为 `dist/sanming-hecan/`；macOS 产出 `dist/sanming-hecan.app` + `dist/sanming-hecan-<版本>-macos.zip`（`ditto`），`.icns` 由 `sips` / `iconutil` 从 `web/static/icon.png` 生成；Linux 产出 `dist/sanming-hecan/` + `dist/sanming-hecan-<版本>-linux-x64.tar.gz`（含 `sanming-hecan/`、`install.sh`、`sanming-hecan.desktop`）
- `web/tools/build_release.py`（新增）：跑测试（`--skip-tests` 跳过）→ `build_exe.py` → Windows 上用 ISCC 编译 `installer.iss`（ISCC 从环境变量 `ISCC`、PATH 或默认安装路径查找）并打便携 zip → 汇总到 `dist/release/` 并写 `SHA256SUMS.txt`（`<sha256>  <文件名>`）
- `.github/workflows/release.yml`（新增）：tag `v*`（或手动指定 tag）触发，windows-latest / macos-13（Intel x64）/ ubuntu-22.04 分别构建，合并资产并重算 `SHA256SUMS.txt`，以 `RELEASE_NOTES.md` 为正文创建 GitHub Release 并上传资产
- `tests/test_updater.py`（新增，19 项）：版本比较、正式版筛选、按平台挑资产、拒绝非 GitHub 地址、SHA-256 来源（资产 digest / `SHA256SUMS.txt`）、下载校验与失败清理、安装路径保护、Windows 更新助手、服务端更新接口（不访问真实网络）
- `scripts/sanming.py`：版本号 2.0.0
- `README.md`、`web/README.md`：三平台桌面应用与安装包、检查更新流程、参数表、HTTP API、状态码、目录树、已知局限与常见问题
- `RELEASE_NOTES.md`：本说明

## 主要变化

### 1. 跨平台桌面外壳

| 平台 | 系统 WebView | 单实例 | 图标 | 用户数据目录 |
|---|---|---|---|---|
| Windows | Edge WebView2（`gui="edgechromium"`） | 命名互斥体 `Local\sanming-hecan-single-instance`，重复启动把已有窗口提到前台后退出 | `web/static/favicon.ico`（`WM_SETICON`） | `%LOCALAPPDATA%\sanming-hecan` |
| macOS | WKWebView（`gui="cocoa"`） | 文件锁 `instance.lock`，重复启动直接退出 | `.app` 包内 `.icns`（`build_exe.py` 用 `sips` / `iconutil` 从 `web/static/icon.png` 生成） | `~/Library/Application Support/sanming-hecan` |
| Linux | GTK / Qt WebKit（`gui=None`，pywebview 自动选择） | 文件锁 `instance.lock`，重复启动直接退出 | `web/static/icon.png` 传给 pywebview | `$XDG_DATA_HOME/sanming-hecan` 或 `~/.local/share/sanming-hecan` |

窗口形态与 v1.9.0 相同：独立应用窗口、关窗即退出、进程内排盘引擎（`web/engine.py`）、导出走系统「另存为」对话框、`--no-gui` 仍可走命令行方式。

### 2. 自动更新（仅用户点击时联网）

顶栏新增 ⟳「检查更新」按钮（`#updateBtn`，`web/static/js/update.js`），流程：

1. `GET /api/update/check`：读 GitHub Releases API（`https://api.github.com/repos/Kennyshhy/bazi-ziwei/releases`），按 semver 与当前版本比较（跳过草稿与预发布），并按当前平台挑出对应安装包资产。
2. `POST /api/update/download` `{tag}`：服务端**重新查询** GitHub（不信任客户端传来的地址），下载到 `user_data_dir()/updates/`，校验 SHA-256（优先资产 `digest`，否则发布附件 `SHA256SUMS.txt`）；不一致删除文件并返回 502。
3. `POST /api/update/install` `{filename}`：只接受 `user_data_dir()/updates/` 内的文件。
   - Windows：写入 `apply-update.ps1` 助手（PowerShell，不隶属于应用进程树），等旧进程退出（释放单实例互斥体）后以 `/SILENT /NORESTART` 运行 Inno Setup 安装包；安装完成后由安装程序自动重新打开应用；应用在接口返回约 1.2 秒后退出（若优雅关窗失败，5 秒后强制结束）。
   - macOS / Linux：不做静默替换，只在文件管理器（Finder / `xdg-open`）里定位已校验的压缩包，并提示解压后覆盖旧版 / 重新运行 `install.sh`。

**隐私**：更新检查与下载完全由用户点击触发，没有后台轮询、启动自检或遥测；应用启动与排盘过程不发起任何网络请求。

**安全边界**：目前所有构建都**未做代码签名**，SHA-256 校验只能防止下载损坏，**不能**防止发布账号被篡改；代码签名是后续工作。

### 3. 安装程序与三平台产物

- **Windows**：`sanming-hecan-setup-2.0.0.exe`（Inno Setup 6，`web/tools/installer.iss`）——默认按当前用户装到 `%LOCALAPPDATA%\Programs\sanming-hecan`（`PrivilegesRequired=lowest`，向导里可改为为所有用户安装）；开始菜单文件夹「三命合参」含应用与卸载快捷方式；桌面图标为可选任务（默认不勾）；卸载项注册在「应用和功能」；`AppMutex=Local\sanming-hecan-single-instance`；安装时检测 WebView2 运行时，缺失时弹消息框提示；静默安装完成后自动重启应用；卸载前结束运行中的实例；向导为简体中文（`web/tools/ChineseSimplified.isl`，Inno Setup 社区非官方翻译，仅用于向导文本）。另提供绿色版 `sanming-hecan-2.0.0-windows-portable.zip`。
- **macOS**：`dist/sanming-hecan.app` + `dist/sanming-hecan-2.0.0-macos.zip`（`ditto` 打包）；未签名 / 未公证，首次打开需右键 → 打开；没有 `.dmg` / `.pkg`。
- **Linux**：`dist/sanming-hecan/` + `dist/sanming-hecan-2.0.0-linux-x64.tar.gz`，含 `sanming-hecan/` 与 `install.sh`（拷贝到 `~/.local/opt/sanming-hecan`、在 `~/.local/bin/sanming-hecan` 建软链，并现场生成带绝对路径的 `sanming-hecan.desktop`）；运行需要系统已装 GTK3 + WebKit2GTK（`python3-gi`、`gir1.2-webkit2-4.1`）。

### 4. 发布工具链与测试

- `web/tools/build_release.py`：本地一键发布构建，产物汇总到 `dist/release/` 并生成 `SHA256SUMS.txt`。
- `.github/workflows/release.yml`：tag `v*` 触发三平台构建并发布 GitHub Release。
- `.github/workflows/tests.yml`：未改动——原测试矩阵（3.9 / 3.12 / 3.13 × ubuntu-22.04 / windows-latest）与 `desktop-windows` 作业（打包 onedir 应用并以 `--no-gui` 跑 `web/tools/smoke_api.py`）继续生效。
- 测试：**117 项**（`tests/test_sanming.py` 42 + `tests/test_web_ai.py` 46 + `tests/test_desktop_engine.py` 10 + `tests/test_updater.py` 19）。

### 相比 v1.9.0 的实质变化

| | v1.9.0 | v2.0.0 |
|---|---|---|
| 平台 | 仅 Windows x64 | Windows / macOS / Linux（macOS、Linux 由 CI 构建，未经本机实测） |
| 安装方式 | 绿色目录版，手动解压 | Windows 有 Inno Setup 安装包（当前用户安装、开始菜单、卸载项、WebView2 检测）+ 绿色 zip；macOS `.app` + zip；Linux tar.gz + `install.sh` |
| 更新 | 手动去 Releases 页下载 | 顶栏 ⟳「检查更新」：检查 → 下载并校验 SHA-256 → Windows 静默安装并重启；macOS / Linux 显示已校验压缩包 |
| 发布 | 手动打包上传 | `build_release.py` 本地发布构建 + `.github/workflows/release.yml` 三平台 CI 发布 + `SHA256SUMS.txt` |
| 测试 | 98 项 | 117 项（新增 19 项更新相关测试） |

## 升级与回退

**从 v1.9.0 升级**

- Windows：运行 `sanming-hecan-setup-2.0.0.exe`（默认装到 `%LOCALAPPDATA%\Programs\sanming-hecan`，可在向导里改路径）。之前若用绿色目录版，安装后删除旧文件夹即可。用户数据（主题、界面锁、AI 设置等 localStorage，位于 `%LOCALAPPDATA%\sanming-hecan`）不会被覆盖或删除。
- macOS / Linux：v1.9.0 没有对应产物，直接使用 v2.0.0 的 `sanming-hecan-2.0.0-macos.zip` / `sanming-hecan-2.0.0-linux-x64.tar.gz`。

**之后的版本**：在应用内点 ⟳「检查更新」→「下载更新」→「立即安装并重启」（Windows）；macOS / Linux 应用内只下载、校验并显示压缩包，按提示手动覆盖。

**回退**：更新只下载并校验安装包，不改动排盘数据与设置；校验不过会删除文件并报错，不会装上半成品。想回退时，到 GitHub Releases 页面下载旧版本安装包重新安装即可（Windows 覆盖安装；macOS 用旧 `.app` 覆盖；Linux 解压后重跑 `install.sh`）。下载的安装包留在用户数据目录的 `updates/` 下（Windows `%LOCALAPPDATA%\sanming-hecan\updates`、macOS `~/Library/Application Support/sanming-hecan/updates`、Linux `$XDG_DATA_HOME/sanming-hecan/updates` 或 `~/.local/share/sanming-hecan/updates`），可手动清理。

## 已知限制

- **未做代码签名 / 公证**：Windows 首次运行会被 SmartScreen 提示（更多信息 → 仍要运行）；macOS 未签名、未公证，首次打开需右键 → 打开，没有 Apple Developer ID 签名。SHA-256 校验只能防传输损坏，不能防发布账号被篡改；代码签名是后续工作。
- **macOS / Linux 由 CI 构建（需核实）**：本机只有 Windows 11，macOS 与 Linux 产物未经本机实测；Linux 也尚未在真实 Linux 桌面上实测（只在 CI 的 ubuntu-22.04 上构建与冒烟）。
- **Linux 运行依赖**：需要系统已装 GTK3 + WebKit2GTK（如 Debian / Ubuntu 的 `python3-gi`、`gir1.2-webkit2-4.1`）；未提供 AppImage / Flatpak / deb。
- **无自动检查**：更新只在用户点击 ⟳ 时联网，应用启动不提示新版本。
- **无托盘图标、无开机自启、无文件关联**；**无增量更新**（每次下载完整安装包）。
- macOS 只提供 `.app` 压缩包（无 `.dmg` / `.pkg`），应用内不静默替换，只在文件管理器里显示已校验的压缩包。
- Windows 安装向导的中文文本来自 Inno Setup 社区非官方翻译（`web/tools/ChineseSimplified.isl`）。
- 进程内排盘引擎没有硬超时（沿用 v1.9.0）：脚本为纯计算、无阻塞 I/O，单次毫秒级。
- 源码模式 `--gui` 仍需本机装有 `pywebview`；Linux 源码模式还需要系统 GTK3 + WebKit2GTK。

## 没有改动

排盘算法（`scripts/lib/*`）、`assets/`、`references/`、`SKILL.md`、网页端 AI 解读（`web/ai.py`、`web/ai_cli.py`）、海报（`web/posters.py`、`web/templates/`）、页面补算（`web/supplement.py`）、进程内引擎（`web/engine.py`）、`web/desktop.py` 的窗口尺寸与交互行为、`python web/server.py` 命令行模式与既有 API 字段（仅新增 `/api/update/*`）；`.github/workflows/tests.yml` 未改动。

## 验证

本机：Windows 11、Python 3.13.14、PyInstaller 6.22.3、pywebview 6.2.1、Inno Setup 6.7.3。

- `python -m unittest discover -s tests`：**117 项全部通过**（`tests/test_sanming.py` 42 + `tests/test_web_ai.py` 46 + `tests/test_desktop_engine.py` 10 + `tests/test_updater.py` 19）
- `python web/tools/build_release.py`：产出 `dist/release/sanming-hecan-setup-2.0.0.exe`（14.4 MB）、`sanming-hecan-2.0.0-windows-portable.zip`（15.9 MB）与 `SHA256SUMS.txt`
- 静默安装（`/VERYSILENT`）实测：创建 `%LOCALAPPDATA%\Programs\sanming-hecan`、开始菜单快捷方式与「应用和功能」卸载项，并自动启动应用；窗口标题「三命合参 · 可交互排盘台 v2.0.0」，`/api/health` → `2.0.0`
- macOS 与 Linux 构建**未在本机运行**：由 CI（`.github/workflows/release.yml`，macos-latest / ubuntu-22.04）构建，需核实

## 链接

- 仓库：https://github.com/Kennyshhy/bazi-ziwei
- 发布页：https://github.com/Kennyshhy/bazi-ziwei/releases/tag/v2.0.0
- 附件：
  - `sanming-hecan-setup-2.0.0.exe`：Windows 安装程序（Inno Setup 6，默认按当前用户安装到 `%LOCALAPPDATA%\Programs\sanming-hecan`）
  - `sanming-hecan-2.0.0-windows-portable.zip`：Windows 绿色版（解压 `sanming-hecan/` 文件夹，双击 `sanming-hecan.exe`）
  - `sanming-hecan-2.0.0-macos.zip`：macOS（`sanming-hecan.app`；未签名 / 未公证，首次打开需右键 → 打开）
  - `sanming-hecan-2.0.0-linux-x64.tar.gz`：Linux x64（含 `install.sh`，安装时生成桌面入口；需系统 GTK3 + WebKit2GTK）
  - `SHA256SUMS.txt`：全部附件的 SHA-256 校验值（`<sha256>  <文件名>`）
  - `sanming-hecan-v2.0.0.zip`：源码快照（`git archive`，顶层目录 `sanming-hecan/`，可直接放进 `skills/` 目录）
