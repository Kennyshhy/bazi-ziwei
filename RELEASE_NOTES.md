## 这次更新

网页版（`web/`）现在可以打包成 **Windows 单文件 exe**（`sanming-hecan.exe`，PyInstaller）：双击弹出桌面小窗口并自动用默认浏览器打开界面，关闭窗口即停止服务；运行 exe 的机器**无需安装 Python**。源码方式 `python server.py` 用法不变。

### 改动文件（7 个修改 + 3 个新增）

- `web/desktop.py`（新增）：exe 双击 / `--gui` 的桌面小窗口外壳（tkinter，纯标准库）：显示访问地址与技能版本，「打开界面 / 复制地址 / 退出」，启动后自动打开浏览器一次
- `web/server.py`：冻结模式支持（`sys.frozen` / `_MEIPASS` 路径、`--sanming-child` 子进程入口、`--gui` / `--no-gui` / `--no-open` 参数、桌面窗口模式端口被占自动顺延）
- `web/posters.py`：冻结模式下模板与 `scripts/lib` 改从 `_MEIPASS` 定位
- `web/tools/build_exe.py`（新增）：一键打包脚本（PyInstaller onefile / windowed；`--onedir` / `--console` / `--no-icon` 可选）
- `web/static/favicon.ico`（新增）：exe 图标 / 桌面窗口图标（与 `favicon.svg` 同款，16–256 多尺寸）
- `README.md`、`web/README.md`：exe 用法、构建说明、参数表、目录树与常见问题
- `scripts/sanming.py`：版本号 1.8.0
- `.gitattributes`：新增 `*.ico binary`；`RELEASE_NOTES.md`：本说明

### exe 模式要点

- 打包：`python -m pip install "pyinstaller>=6.11"`，然后 `python web/tools/build_exe.py` → `dist/sanming-hecan.exe`（约 11.8 MB）；`--onedir` 目录版启动更快、`--console` 保留控制台
- 冻结后 `sys.executable` 是 exe 本身：`run_sanming` 改为拉起 `sanming-hecan.exe --sanming-child …` 子进程（同一份 `scripts/sanming.py` 在子进程内 `runpy` 运行，stdout/stderr 经临时文件回传），报错与超时语义与源码模式一致；超时用 `taskkill /T` 结束整棵进程树，不留孤儿进程
- 双击 exe：桌面小窗口显示 `http://127.0.0.1:8765/` 并自动用默认浏览器打开；端口被占自动改用 8766 起的空闲端口；关窗即停服
- 命令行：`sanming-hecan.exe --no-gui --port 8766` 走命令行方式（不弹桌面窗口）；`--sanming-child --version` 可验证内置脚本
- 内置 `scripts/`、`assets/classics`、`assets/calendar`、`web/static`、`web/templates`；不联网，数据仍只在本机处理，AI 解读等原有功能照旧

### 顺带修复

- Windows 上 `HTTPServer.allow_reuse_address=1`（SO_REUSEADDR）会让两个进程同时绑同一端口 → 本机服务改用 `_HTTPServer` 子类（Windows 下不使用 SO_REUSEADDR），端口占用判断与顺延才可靠

## 没有改动

排盘算法（`scripts/lib/*`）、静态前端与 API 字段保持原样；未打包时 `python web/server.py` 行为不变。

## 验证

- `python -m unittest discover -s tests`：88 项全部通过
- exe 实测（Windows 11 / Python 3.13 / PyInstaller 6.22.3）：`--no-gui` 模式跑官方 `web/tools/smoke_api.py` → **ALL PASS**；`/api/chart` 经子进程返回约 157 ms；`--sanming-child --version` → `sanming-hecan 1.8.0`
- 桌面窗口实测：窗口标题「三命合参 · 可交互排盘台」出现、`/api/health` 返回 1.8.0；双实例端口顺延 8903 → 8904；关窗后进程退出、端口释放；源码 `python web/server.py --gui` 同样可用
- exe 体积约 11.8 MB，版本资源 1.8.0（FileVersion / ProductVersion / FileDescription）

## 链接

- 仓库：https://github.com/Kennyshhy/bazi-ziwei
- 附件：`sanming-hecan-v1.8.0.zip`（`git archive` 快照，顶层目录 `sanming-hecan/`）、`sanming-hecan-v1.8.0.exe`（Windows x64 单文件，免安装）
