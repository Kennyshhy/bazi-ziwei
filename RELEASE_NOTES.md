## 这次更新

网页版（`web/`）现在打包成 **Windows 桌面应用**（`dist/sanming-hecan/`，PyInstaller onedir + pywebview / Edge WebView2）：双击 `sanming-hecan.exe` 打开的是**独立应用窗口**——自己的标题栏、任务栏图标与 Alt-Tab 条目，没有地址栏、没有浏览器标签页，关窗即退出整个进程。运行机器无需 Python；源码方式 `python server.py` 用法不变。

v1.8.0 的「单文件 exe + tkinter 小窗口 + 默认浏览器」形态整体废弃：那不是应用，是一个开着本地服务的浏览器标签页。

### 改动文件（8 个修改 + 4 个新增）

- `web/engine.py`（新增）：进程内排盘引擎——把 `scripts/sanming.py` 当模块加载一次，之后每次排盘直接在当前进程内调用 `main(argv)`，StringIO 捕获 stdout/stderr，一把可重入锁串行化；不再为每次请求派生 Python 子进程，也不再有 onefile 二次解包
- `web/app_paths.py`（新增）：源码 / 打包（`_MEIPASS`）路径解析的唯一一处判断（原来在 `server.py`、`posters.py`、`desktop.py` 各写一遍）
- `web/desktop.py`（重写）：pywebview + Edge WebView2 桌面外壳——独立窗口（1280×860，最小 980×660）、单实例（命名互斥体，重复启动把已有窗口提到前台后退出）、任务栏 / 标题栏图标、导出文件走系统「另存为」对话框、站外链接交系统浏览器、localStorage 持久化到 `%LOCALAPPDATA%\sanming-hecan\webview`；失败时用系统消息框报错（不再依赖 tkinter）
- `web/server.py`：`run_sanming` 改调进程内引擎；删除 `_kill_process_tree` / `_run_sanming_frozen` / `--sanming-child` 子进程入口（约 100 行）；`--gui` 改为打开桌面应用窗口，`--no-gui` 仍为命令行模式；`_HTTPServer` 更名 `_LocalHTTPServer`；`_fatal` 只在无控制台的 windowed 构建弹消息框（源码 / 命令行模式照常打印后退出 1）
- `web/posters.py`：改用 `app_paths.WEB_DIR`
- `web/tools/build_exe.py`（重写）：默认 `--onedir`（不再提供 onefile），产物 `dist/sanming-hecan/`（整个文件夹即绿色版软件，可整体拷贝）；新增构建依赖 `pywebview>=6` 检查、pywebview / pythonnet hidden-import、排除 tkinter
- `tests/test_desktop_engine.py`（新增，10 项）：进程内引擎版本 / 排盘 JSON / 参数错误语义 / 缺脚本 / 6 线程并发不串输出；`run_sanming` 走引擎；源码模式 `--gui --port 70000` 立即返回 1 不阻塞；路径解析；桌面外壳可导入不弹窗；单实例互斥体
- `README.md`、`web/README.md`：桌面应用用法、参数表、目录树、执行模型说明、常见问题
- `scripts/sanming.py`：版本号 1.9.0
- `RELEASE_NOTES.md`：本说明

### 相比 v1.8.0 的实质变化

| | v1.8.0 | v1.9.0 |
|---|---|---|
| 界面形态 | tkinter 三按钮小窗口 + 系统浏览器标签页 | 独立应用窗口（WebView2），任务栏 / Alt-Tab 有自己的图标与条目 |
| 每次排盘 | 重新拉起 exe 子进程（onefile 再解包 25.2 MB 到 `%TEMP%`） | 进程内调用，实测 `/api/chart` 首次 ~105 ms、之后 ~6 ms（源码模式 6 ms） |
| 启动 | onefile 每次解压到 `%TEMP%\_MEIxxxx`（残留 12 个目录 × 25 MB） | onedir 就地运行，不写 `%TEMP%` |
| 单实例 | 无（双击两次得到两个窗口、两个端口） | 有（互斥体 + 聚焦已有窗口） |
| 导出文件 | 浏览器下载目录 | 系统「另存为」对话框 |
| 关窗 | 在途子进程可能成孤儿、阻塞解包目录删除 | 进程内引擎随进程一起结束，实测 0.64 s 退出、端口释放 |
| 报错语义 | 冻结模式超时提示被覆盖成「未知错误」 | 与源码模式同一条代码路径，参数错误返回可读原因（422） |
| 体积 | 单文件 11.8 MB | 目录 34.7 MB（含 WebView2 桥接与 .NET 运行时，绿色版免安装） |

### 已知限制

- 仅 Windows x64；运行机器需要 Microsoft Edge WebView2 运行时（Windows 11 自带；Windows 10 需装 Evergreen 运行时，缺失时启动会弹消息框说明）。
- 未做代码签名：首次运行会被 SmartScreen 提示（自用选「仍要运行」即可）。
- 未做安装程序 / 自动更新 / 托盘 / 文件关联；绿色目录版拷走即用（`dist/sanming-hecan/` 整个文件夹）。
- 进程内引擎没有硬超时（原 90 秒子进程超时取消）：脚本是纯计算、无阻塞 I/O，单次毫秒级；若未来脚本引入慢操作，需要重新引入可中断的执行方式。
- `--gui` 需要本机装有 `pywebview`（源码模式）；未安装时 `python web/server.py` 命令行模式照常可用。

## 没有改动

排盘算法（`scripts/lib/*`）、静态前端与 API 字段保持原样；`python web/server.py` 命令行模式行为不变（除 `--gui` 改为桌面应用窗口）。

## 验证

- `python -m unittest discover -s tests`：**98 项全部通过**（原 88 项 + 新增 10 项）
- 打包：`python web/tools/build_exe.py` → `dist/sanming-hecan/sanming-hecan.exe`（目录 34.7 MB，Python 3.13.14 / PyInstaller 6.22.3 / pywebview 6.2.1）
- 打包产物命令行模式（`--no-gui --port 8791`）跑官方 `web/tools/smoke_api.py` → **ALL PASS**；`/api/health` → `1.9.0`；`POST /api/chart` → 200，首次 105 ms
- 打包产物桌面模式实测（Windows 11）：窗口标题「三命合参 · 可交互排盘台 v1.9.0」、截图确认页面渲染与图标；`/api/health` 200；数据目录 `%LOCALAPPDATA%\sanming-hecan\webview\EBWebView` 生成；`%TEMP%` 不新增 `_MEI*` 目录；第二次启动 5 秒内以返回码 0 退出且只保留 1 个实例；关闭窗口 642 ms 后进程退出、8765 端口释放
- 源码模式：`python web/server.py` 88 项旧测试 + 10 项新测试通过；`--gui --port 70000` 立即返回 1 并打印原因（不再挂起）

## 链接

- 仓库：https://github.com/Kennyshhy/bazi-ziwei
- 附件：`sanming-hecan-v1.9.0.zip`（`git archive` 快照，顶层目录 `sanming-hecan/`，可直接放进 `skills/` 目录）、`sanming-hecan-v1.9.0-win64.zip`（绿色版：解压 `sanming-hecan/` 文件夹，双击 `sanming-hecan.exe`）
