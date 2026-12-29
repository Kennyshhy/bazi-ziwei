# 三命合参（sanming-hecan）· 整合技能 v2.0.0

> 融合**四柱八字 + 紫微斗数 + 梅花易数 + 六爻纳甲**的排盘与综合解读技能。  
> 脚本只输出可核验的“盘面/卦象事实单”，由 Agent 按 `SKILL.md` 与 `skills/sanming-hecan/references/` 的古籍规则在内部完成**不迎合、严谨、条件化**的取证，再按**双模式**输出：面向普通询问者的**严格零 Markdown 纯文字白话版**，或面向开发者的**完整结构化证据解读版**。
>
> GitHub 仓库：https://github.com/Kennyshhy/bazi-ziwei

---

## 1. 这是什么

- 一个标准 Agent Skill（`SKILL.md` + 脚本 + 参考资料 + 测试），可安装到 Claude Code、DeepSeek Harness（DSH）或其他支持 Agent Skills 的环境。
- **纯 Python 标准库**（技能脚本本身 Python 3.8+ 即可，无需 pip 安装、无 API Key、无联网调用）；Windows / macOS / Linux 通用。网页版 `web/` 与命令行 `web/ai_cli.py` 的可选 AI 解读见下文：装进任意 harness 时优先**自动复用该 harness 已有的 API Key 环境变量**，拿不到再让你自己填 Key，也可改用提示词包交给宿主 AI 本体。
- 四个引擎：
  1. **八字**：定气定朔、立春换年、十二节换月、大运起运/流年、神煞；新增旺相休囚死、藏干根气、刑冲合害、三合三会、大运公历近似时间轴等客观事实。
  2. **紫微斗数**：三合派通行口径；命身宫、五行局、十四主星、十四辅星（六吉六煞+禄马）、38 杂曜、生年四化、庙旺、大限/小限、流年命宫与流年四化、格局结构识别；附**宫干飞化/自化**客观层，支持庚干四化异说切换。
  3. **梅花易数**：年月日时起卦、两数起卦、物数占、指定卦；主/互/变卦、体用、体之互/用之互、生克链、旺衰、周易卦爻辞、十八类占原文；应期按数应/理应输出低置信候选，支持记录用户提供的**外应/己身动静**（不自动编造）。
  4. **六爻纳甲**：京房八宫、世应、纳甲、六亲、六神、月建日辰、旬空月破、伏神、用神/原神/忌神/仇神、动变回头生克冲合；新增**进/退神、卦变反吟/伏吟、三合局候选、独发/独静/全静**结构层。
- 解读协议：**不迎合、不恐吓、不编造古籍、不把术数当科学预测**；每条规定都有可核验的古籍引文（`skills/sanming-hecan/references/classical-quotes.md`，71 条）。
- **双模式输出与开局询问**（同一套排盘与取证底线，两套呈现层）：
  - **开局先问模式**：用户未明确指定时，Agent 第一轮先询问“开发者模式还是询问者模式”，不擅自默认直接排盘输出；用户明确说“直接给结论/自动判断”时才可跳过询问。
  - **开发者完整解读模式（`developer`）**：要求看到**全局**——结构化 Markdown 完整解读，展示运行口径与复现参数、逐体系盘面证据、可核验古籍原文、合参矩阵、置信度、反证、替代流派与可证伪校准点。
  - **询问者纯文字模式（`querent`）**：严格零 Markdown 纯文本、全白话；默认**逐步互动解读**——先给初判，再向询问者提出具体、可核验的校准问题，根据回答修正/降低/维持判断，必要时再进行一轮，最后给出 4–5 段可转发的白话结论；不甩术语、古籍原文与脚本字段。
  - **同盘互转**：支持一句话在两种模式间互转而不重新起卦；核心结论方向保持一致。
- **融合自 [dzcmemory-web/bazi-ziwei-skills](https://github.com/dzcmemory-web/bazi-ziwei-skills)（MIT）的新增能力**：
  - **算法补层（enrich）**：JSON 的 `bazi.enrich` 与 Markdown 事实单的【算法补层 · 参考信号】——格局（primary / basis / confidence / notes）、旺衰（score / verdict / confidence / breakdown 得令·长生·得地·得势）、调候用神、月令五行旺相休囚死、五行统计（明现 / 含藏干 / 缺失 / 最旺 / 十神归类）、天干关系、地支关系（六冲 / 六合 / 三合 / 三会 / 六害 / 相刑 / 自刑 / 拱合 / 拱会 / 暗合）、整柱判定（盖头 / 截脚 / 天地同气…）、自坐 / 星运 / 纳音。属**参考信号**层，边界情况置信度标低，与排盘事实冲突时以事实为准。
  - **文墨天机风格树状文本**：`--format text` 输出紫微斗数命盘（基本信息 / 生年四化 / 命盘十二宫 / 当前运限 / 结构提示）+ 八字命盘（四柱 / 大运 / 分析流年 / 算法补层 / 口径与警告）。
  - **六类提示词**：网页端 AI 解读分**八字独立 / 紫微独立 / 综合印证 / 综合印证海报 JSON / 全局命理解读 / 《大明王朝1566》角色匹配**；八字与紫微分开解读、分开成文，综合印证再做交叉对账（🟢/🟡/🔴/⚪ 标注、四类冲突规则、置信度自评）。
  - **水墨海报**：三张本地单文件海报（八字四柱盘 / 紫微十二宫盘 / 综合印证本地事实版）+ **AI 印证海报**（AI 按固定结构输出 poster JSON，自动套版为单文件 HTML）；内联 CSS、系统字体栈、无脚本、无外部请求，可直接打印为 PDF。
  - **AI Key 自动复用（任意 harness）**：网页版 AI 解读与命令行 `web/ai_cli.py` 在没填 Key 时，自动读取当前 harness / 运行环境已有的 API Key 环境变量（`ANTHROPIC_API_KEY`、`ANTHROPIC_AUTH_TOKEN`、`OPENAI_API_KEY`、`DEEPSEEK_API_KEY` 等 15 个，见 `web/ai.py` 的 `HARNESS_KEY_SOURCES`），并自动配上该服务对应的地址与模型（`ANTHROPIC_BASE_URL` / `ANTHROPIC_MODEL`、`OPENAI_BASE_URL` / `OPENAI_MODEL` 也尊重）；自动检测到的 Key 只发往它所属服务的主机或本机回环地址，不会发往任意 Base URL；全都没有时才提示你自己提供 Key。`/api/ai/status` 的 `keySource` / `keyLabel` 会告诉你 Key 来自哪里（绝不回显 Key 本身）。

---

## 2. 安装

### 2.1 DeepSeek Harness

将技能目录 `skills/sanming-hecan/` 放到你的 DSH skills 目录，例如 `~/.dsh/skills/sanming-hecan`（Windows 为 `%USERPROFILE%\.dsh\skills\sanming-hecan`）；重启或新会话后生效。

### 2.2 Claude Code

```bash
# 在仓库根目录执行；只拷技能目录 skills/sanming-hecan（不含软件 web/ 与测试 tests/）
# 项目级
mkdir -p .claude/skills
cp -r skills/sanming-hecan .claude/skills/sanming-hecan
# 或用户级
cp -r skills/sanming-hecan ~/.claude/skills/sanming-hecan
```

### 2.3 其他 Agent Skills 兼容环境

把整个 `skills/sanming-hecan/` 目录放入对应 `skills/` 目录，保持目录结构不变。确保 `python`（或 `python3`）可用。Windows 上如提示 `python` 不存在，把命令中的 `python` 换成 `py -3` 或实际解释器路径。

---

## 3. 快速使用

以下命令在技能目录 `skills/sanming-hecan/` 内执行（已安装到 skills 目录时则在安装后的 `sanming-hecan/` 内）：

```bash
cd skills/sanming-hecan
# 综合命盘（八字 + 紫微；可选 --mode auto|developer|querent）
python scripts/sanming.py all --solar 1990-05-15 --hour 12:00 --sex 男 --place 北京 --now 2026-12-21
python scripts/sanming.py all --solar 1990-05-15 --hour 12:00 --sex 男 --place 北京 --now 2026-12-21 --mode developer
python scripts/sanming.py all --solar 1990-05-15 --hour 12:00 --sex 男 --place 北京 --now 2026-12-21 --mode querent

# 只排八字 / 只排紫微
python scripts/sanming.py bazi  --solar 1990-05-15 --shichen 午 --sex 男
python scripts/sanming.py ziwei --solar 1990-05-15 --hour 12:00 --sex 男

# 梅花易数：时间起卦（问事）
python scripts/sanming.py meihua --time "2026-12-21 10:30" --category 求财 --question "这笔合作能否推进？"

# 梅花易数：两数起卦 / 指定卦
python scripts/sanming.py meihua --numbers 27,43 --category 求谋
python scripts/sanming.py meihua --upper 兑 --lower 离 --moving 1 --category 失物

# 六爻：用户掷币结果（自初爻至上爻：6/7/8/9）
python scripts/sanming.py liuyao --lines "6,7,8,9,7,8" --time "2026-12-21 10:30" \
  --category 事业 --question "这次跳槽是否合适？"

# 一次跑完（显式给了起卦参数才起卦）；JSON 给 Agent 用
python scripts/sanming.py all --solar 1990-05-15 --hour 12:00 --sex 男 --now 2026-12-21 \
  --question "……" --meihua-time "2026-12-21 10:30" --meihua-category 求财 \
  --liuyao-lines "6,7,8,9,7,8" --liuyao-category 事业 --format json --out chart.json

# 文墨天机风格树状文本（紫微命盘 + 八字命盘；--format markdown|json|text，默认 markdown）
python scripts/sanming.py all --solar 1990-05-15 --hour 12:00 --sex 男 --now 2026-12-21 --format text
```

在 Agent 对话中直接说：
- 普通问事（首轮会先问模式）：“我 1990 年 5 月 15 日中午 12 点出生，男，北京，帮我看看 2026 年事业和适不适合换工作”——Agent 先问“开发者模式还是询问者模式”，选询问者模式后走“初判 → 校准提问 → 修正/再问 → 最终白话结论”的逐步流程。
- 专业核对（全局视图）：“用开发者模式排 1990-05-15 12:00 男命，核对八字旺衰、紫微四化叠宫，并附古籍依据与合参矩阵”
- 直接要结论：“询问者模式，不用提问，直接给我最终结论”（会跳过校准并在结果中标注未做现实校准）。
- 同盘切换：“把刚才的解读转成给本人看得懂的纯文字版” 或 “展开成开发者完整版让我核对盘面依据”（复用同一排盘/卦象，不重新起卦）

**三模式 / 分开解读**：只要八字时按「八字独立」解读（子平派、六大维度）；只要紫微时按「紫微独立」解读（三合派主干、A→D 四层、流年 🔴🟡⚪ 分层）；两者都要或明确要「综合」时才做「综合印证」——先各自独立成文，再做交叉对账（🟢 印证 / 🟡 部分冲突 / 🔴 矛盾 / ⚪ 各自独立，四类冲突规则，置信度自评）。**八字与紫微必须分开解读、分开成文，不混在同一段里说**；需要海报时在综合印证基础上输出固定结构 poster JSON（strengths 3 / weaknesses 3 / conflicts 3 / dim 6 / nodes 5 / risks 3 / leverage 2 / advice 4）。

### 常用选项

| 选项 | 说明 |
|---|---|
| `--solar` / `--lunar` + `--leap` | 阳历或农历生日（两者都给时以阳历为准） |
| `--hour HH:MM` / `--shichen 子..亥` | 钟点或时辰（互斥）；只给子时按早子时处理并警告 |
| `--sex 男|女` | 必填 |
| `--longitude` + `--true-solar` | 真太阳时校正（经度差 + NOAA/Meeus 均时差，秒级精度） |
| `--dst-policy auto|standard|clock` | 中国 1986–1991 夏令时口径：默认 `auto` 按钟表时间自动减 1 小时；`standard` 视为已换算标准时；`clock`/旧 `--dst-clock` 同 auto |
| `--now YYYY-MM-DD` | 分析日期（默认当前北京时间）；影响流年、当前大运/大限 |
| `--deceased-year YYYY` | 已故年份：仅八字流年只列到该年（紫微流年不截断） |
| `--ziwei-year lunar|lichun` | 紫微分年口径（默认农历正月初一；可选立春） |
| `--leap-rule fix|same` | 紫微闰月口径（默认前十五作本月、十六起作下月） |
| `--mode auto|developer|querent` | CLI 输出模式标记（默认 `auto` 仅供脚本/自动化使用；Agent 对话层仍须先问模式；`developer` 别名 `dev`/`full`，`querent` 别名 `plain`/`user`） |
| `--format markdown|json|text` | 输出格式：`markdown` 事实单（默认）、`json` 结构化对象（含 `bazi.enrich` 算法补层）、`text` 文墨天机风格树状文本 |
| `--out FILE` | 写入文件 |

### 退出码

- `0` 成功；`2` 参数错误/缺必要信息（CLI 会在 stderr 说明原因）。不支持的农历年份会报错，不会静默改盘。

### 本地网页版（`web/`）

仓库内 `web/` 提供一个零构建的可交互本地网页（四柱八字 + 紫微斗数 + 梅花易数 + 六爻纳甲 + 古籍典藏 + AI 解读）：

```bash
cd web
python server.py --open     # 默认 http://127.0.0.1:8765
```

- 纯 Python 标准库 + 原生 ES Modules / CSS，无 npm、无 CDN；页面本身不加载任何外部资源，出生信息默认只在本机内存中交给 `skills/sanming-hecan/scripts/sanming.py` 处理。
- 载入后先选进入模式：**全局模式**（首次设置本机密码，之后凭密码进入；完整盘面与全部工具）或**询问者对话模式**（逐步问答 + 纯文字事实摘要，不需密码；不接入 AI，不生成断语）。
- **分开解读（八字 / 紫微 / 综合印证 页签）**：排盘结果分为「八字命盘 / 紫微斗数 / 综合印证」三个页签，分别展示八字四柱与算法补层、紫微十二宫与四化、双盘盘面速览；**八字与紫微分开显示、分开 AI 解读**。结果区还提供「文本盘（树状）」查看文墨天机风格树状文本，以及本地海报按钮（八字命盘海报 / 紫微命盘海报 / 综合印证海报，单文件 HTML，可直接下载或打印为 PDF）。
- **AI 解读（仅全局模式，可选）**：各页签下方有对应的「AI 解读」卡片，**点击按钮后**才会把排盘事实单经本机服务发给你自己设置的 AI 接口；类型共 6 种：`bazi` 八字命理解读（仅八字页签）、`ziwei` 紫微斗数解读（仅紫微页签）、`zonghe` 八字·紫微综合印证、`poster` 综合印证海报（JSON，服务端自动套版成单文件海报并在页面内嵌预览，可下载 HTML）、`global` AI 全局命理解读（八字全局、紫微斗数、命卦与星宿、三系统合参）与 `character` 《大明王朝1566》角色匹配趣味小环节（21 位角色中主推 1 位 + 备选 2 位）。综合印证与印证海报可附带两份独立解读报告（`reports`）作为对账依据；不附时由模型从事实单分别提炼两盘主轴。共 9 个预设：7 个 OpenAI 兼容接口（DeepSeek、OpenAI、Kimi、智谱、通义、OpenRouter、本机 Ollama）、1 个 Anthropic 接口（默认 `claude-opus-5-5`，`anthropic-version: 2026-10-21`）与 1 个自定义预设。不填 API Key 也能用各类型的「提示词包 · <类型>」按钮把同一套提示词交给任意 AI 本体。**不填 Key 时先自动复用当前 harness 环境变量里的 Key**（`ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN` / `OPENAI_API_KEY` / `DEEPSEEK_API_KEY` 等，详见 `web/README.md`），检测不到才提示你自己填；页面顶部会写明当前 Key 的来源变量名。API Key 只在点击生成/测试时经本机服务转发，不写盘、不写日志、不在错误或返回值中回显；只有勾选「记住到本机浏览器」才存入浏览器 `localStorage`。
- **命令行 `web/ai_cli.py`（任意 harness 可直接调用）**：`python web/ai_cli.py --status` 看 Key 来源；`--test` 连通性测试；`python web/ai_cli.py --kind bazi --solar 1990-05-15 --hour 12:00 --sex 男 --out bazi.md` 生成八字独立解读（`--kind ziwei` 紫微独立、`zonghe` 综合印证、`poster` 印证海报 JSON、`global` 全局、`character` 角色匹配）；`--prompt-only` 只打印提示词包（不出网、不需要 Key）。与网页版同一套提示词、Key 解析与安全边界。
- 七项辅助信息（星座、命卦、星宿、胎元、身宫、命宫、胎息）由 `web/supplement.py` 按通行口径补算，页面标注「本页补算 · 脚本未输出 · 非古籍原文 · 不作断语」，不写入事实单。星宿按**出生农历**（`bazi.input.lunar`）起算；与紫微晚子时换日安星日不同时，会在说明里注明差异。
- 密码只是本机界面锁（`localStorage` 中加盐 SHA-256 摘要），不加密数据、不替代系统账户，刷新后会重新询问模式。
- **桌面应用（Windows / macOS / Linux，可选）**：`python web/tools/build_exe.py` 把网页版打成桌面应用（PyInstaller onedir + pywebview，仅打包时需要依赖；运行机器无需 Python）——Windows 为 `dist/sanming-hecan/` 绿色目录版（Edge WebView2，Win11 自带运行时），macOS 为 `dist/sanming-hecan.app` + `dist/sanming-hecan-2.0.0-macos.zip`（WKWebView；未签名 / 未公证，首次打开需右键 → 打开），Linux 为 `dist/sanming-hecan/` + `dist/sanming-hecan-2.0.0-linux-x64.tar.gz`（含 `install.sh` 与 `.desktop` 入口；需系统 GTK3 + WebKit2GTK）。双击打开**独立应用窗口**（自己的任务栏图标与标题栏，不是浏览器标签页），关窗即退出；排盘引擎在进程内运行（`web/engine.py`），不再每次请求拉起子进程；单实例；导出文件走系统「另存为」对话框；`--no-gui` 可走命令行方式。Windows 另可用 `python web/tools/build_release.py` 出 Inno Setup 安装包 `sanming-hecan-setup-2.0.0.exe`（按当前用户装到 `%LOCALAPPDATA%\Programs\sanming-hecan`，开始菜单「三命合参」，在「应用和功能」里注册卸载项，安装时检测 WebView2 运行时）。**自动更新**：顶栏 ⟳「检查更新」按钮（仅在你点击时才访问 GitHub Releases，应用启动与排盘过程不联网）→ 发现新版本 → 下载并按 SHA-256 校验 → Windows 上「立即安装并重启」（应用退出后静默运行安装程序，装完自动打开新版本），macOS / Linux 在文件管理器中显示已校验的压缩包，按提示手动覆盖。三平台产物与 `SHA256SUMS.txt` 发布在 [GitHub Releases](https://github.com/Kennyshhy/bazi-ziwei/releases)（tag `v*` 由 CI 构建；macOS / Linux 产物由 CI 构建、未经本机实测）。详见 [`web/README.md`](web/README.md)。

---

## 4. 目录结构

仓库把 **Agent 技能**（`skills/sanming-hecan/`）与 **软件**（`web/`）分开存放；安装技能只需拷 `skills/sanming-hecan/`。

```
bazi-ziwei/                               # 仓库根
├── README.md · LICENSE · NOTICE.md · CONTRIBUTING.md · RELEASE_NOTES.md
├── .github/workflows/
│   ├── tests.yml                         # CI：3.9 / 3.12 / 3.13 × ubuntu / windows 测试矩阵 + 三平台桌面打包与冒烟
│   └── release.yml                       # tag v* 触发：三平台构建 → 合并资产与 SHA256SUMS.txt → 创建 GitHub Release
│
├── skills/sanming-hecan/                 # ★ 技能包（可单独安装到任一 Agent Skills 目录）
│   ├── SKILL.md                          # Agent 入口：底线、流程、检查清单
│   ├── scripts/
│   │   ├── sanming.py                    # 统一 CLI（支持 --format markdown|json|text）
│   │   └── lib/
│   │       ├── bazi_core.py              # 八字排盘内核（基于 bazi-skill MIT，已修复农历）
│   │       ├── bazi_view.py              # 八字事实层（旺衰信号/关系/大运时间轴/流年关系）
│   │       ├── bazi_enrich.py            # 算法补层（enrichBazi 移植：格局/旺衰/调候/五行统计/干支关系/整柱/自坐星运纳音）
│   │       ├── tree_text.py              # 文墨天机风格树状文本（--format text，dump-text 移植）
│   │       ├── calendar_core.py          # 查表农历换算（主覆盖 1500–2500）
│   │       ├── ziwei_core.py             # 紫微斗数（独立重写）
│   │       ├── meihua_core.py            # 梅花易数
│   │       └── liuyao_core.py            # 六爻纳甲
│   ├── assets/
│   │   ├── calendar/lunar_1500_2500.json # 农历查表（含 1499/2501 边界年）
│   │   └── classics/{zhouyi,meihua_classic,quotes}.json
│   ├── references/
│   │   ├── interpretation-protocol.md    # 双模式模板、术语白话转译、反迎合、证据分级、冲突处理
│   │   ├── output-schema.md              # 海报与报告版式设计参考（导入自 bazi-ziwei-skills OUTPUT-SCHEMA v2.0）
│   │   ├── bazi.md · ziwei.md · meihua.md · liuyao.md
│   │   ├── cross-system.md               # 合参规则
│   │   ├── classical-quotes.md           # 71 条古籍引文（可核验）
│   │   └── sources.md                    # 版本、校勘、验证与局限
│   └── examples/
│       ├── sample_fact_sheet.md          # 示例事实单（由脚本生成）
│       ├── sample_interpretation.md      # 示例：开发者完整解读版（结构化 Markdown）
│       └── sample_interpretation_querent.txt # 示例：询问者纯文字版（同盘严格零 Markdown 白话）
│
├── tests/                                # 回归测试（技能与软件共用）
│   ├── test_sanming.py                   # 42 项回归与功能校验测试（含算法补层/树状文本与 MingLi-Bench 32 例对照）
│   ├── test_web_ai.py                    # 46 项网页端 AI / 提示词 / 海报 / 角色匹配 / 页面补算 / harness Key 复用 / 命令行测试（本机 mock 接口）
│   ├── test_desktop_engine.py            # 10 项进程内排盘引擎 / 桌面外壳 / 路径解析测试
│   ├── test_updater.py                   # 19 项更新检查 / 下载校验 / 安装路径保护 / 服务端更新接口测试（不访问真实网络）
│   └── fixtures/
│       ├── ziwei_iztro_ref.json          # iztro 2.5.0 对照样例
│       └── mingli_bench_ziwei_32.json    # MingLi-Bench（MIT）32 例预排盘对照数据
│
└── web/                                  # ★ 软件：本地可交互网页与桌面应用（详见 web/README.md）
    ├── server.py                         # 本地 HTTP 服务与 JSON API（含 /api/poster、/api/tree、/api/update/*；--gui 打开桌面窗口）
    ├── engine.py                         # 进程内排盘引擎：加载 skills/sanming-hecan/scripts/sanming.py 并在当前进程内调用
    ├── app_paths.py                      # 源码 / 打包（_MEIPASS）路径解析 + 用户数据目录与平台标记（Windows / macOS / Linux）
    ├── updater.py                        # 检查更新 / 下载并校验 SHA-256 / 启动安装：仅用户点击时联网，只接受 GitHub 地址与 updates 目录内文件
    ├── supplement.py                     # 七项辅助信息补算（非脚本输出、不作断语）
    ├── ai.py                             # AI 解读：六类提示词（bazi/ziwei/zonghe/poster/global/character）、提示词包、接口调用、harness 环境变量 Key 自动检测
    ├── ai_cli.py                         # AI 解读命令行（--status / --test / --kind … / --prompt-only；与网页版同一套 Key 解析）
    ├── posters.py                        # 单文件水墨海报渲染（八字四柱 / 紫微十二宫 / 综合印证本地事实版与 AI 版）
    ├── desktop.py                        # 桌面应用外壳（pywebview：Windows Edge WebView2 / macOS WKWebView / Linux WebKit2GTK）：独立窗口、单实例、任务栏图标、另存为对话框
    ├── templates/                        # 海报样式与页面骨架（poster-base / bazi-pan / ziwei-pan / zonghe-poster 的 css 与 html）
    ├── daming1566.py                     # 《大明王朝1566》角色性格卡（角色匹配环节素材）
    ├── static/
    │   ├── index.html · css/styles.css · js/*.js   # 单页前端（含 js/ai.js 与 js/update.js：顶栏 ⟳「检查更新」）
    │   ├── favicon.ico · favicon.svg               # Windows exe / 窗口图标
    │   └── icon.png                                # macOS / Linux 窗口图标（macOS 的 .icns 由 build_exe.py 用 sips/iconutil 生成）
    ├── tools/
    │   ├── smoke_api.py                  # API 冒烟测试
    │   ├── build_exe.py                  # 打包桌面应用（PyInstaller onedir + pywebview；Windows / macOS / Linux）
    │   ├── build_release.py              # 发布构建：测试 → 打包 → Windows 安装包 → dist/release/ + SHA256SUMS.txt
    │   ├── hooks/                        # PyInstaller 自定义 hook（hook-gi.repository.WebKit2.py + pre_safe_import_module/）
    │   ├── installer.iss                 # Windows 安装程序（Inno Setup 6：当前用户安装、开始菜单、卸载项、WebView2 检测）
    │   └── ChineseSimplified.isl         # Inno Setup 社区非官方简体中文向导翻译（仅安装向导文本）
    └── README.md
```

---

## 5. 测试与验证

```bash
cd bazi-ziwei            # 仓库根目录
python -m unittest discover -s tests -v
```

当前结果：**117 项测试全部通过**（仅标准库；`tests/test_sanming.py` 42 项 + `tests/test_web_ai.py` 46 项 + `tests/test_desktop_engine.py` 10 项 + `tests/test_updater.py` 19 项）。覆盖：

- 八字/历法：1990-05-15 午时男命四柱/顺排/起运/大运；立春换年；晚子时换日；六字（时辰未知）；农历往返；1985-02-10 农历月序修正；2023 闰二月；**1500–2500 扩展查表**；真太阳时秒级均时差；夏令时 `auto/standard/clock` 策略。
- 算法补层与树状文本：`bazi.enrich` 格局 / 旺衰 / 调候 / 五行统计 / 月令旺相 / 天干关系 / 地支关系（含六冲、六害、暗合、拱合拱会）/ 整柱判定 / 自坐星运纳音；事实单【算法补层 · 参考信号】；`--format text` 文墨天机风格树状文本（紫微十二宫 + 八字四柱/大运/分析流年/算法补层/口径与警告；时辰未知降级）。
- 紫微：10 组日期/时辰/性别（含晚子时、春节前后、闰月附近）与 iztro 2.5.0 对照命宫/身宫/五行局/十四主星/十四辅星/四化/庙旺/38 杂曜/大限全部通过；**MingLi-Bench（MIT）32 例预排盘对照**（命宫/身宫/五行局/命主身主/宫干支/大限/小限/主星辅星/四化/杂曜；3 处旧版亮度异文、2 例晚子时 `rawDates`、case_31 杂曜年界已登记放行，详见 `skills/sanming-hecan/references/ziwei.md` §12）；输入校验（非法分年/性别/时分/四化口径、立春分年缺年干支直接报错）；`daxian_order` 1 起算；大限顺逆、流年、格局；**宫干飞化/自化**与庚干四化异说切换。
- 梅花：《观梅占》锚点（泽火革 → 互天风姤 → 变泽山咸）；时间起卦；两数起卦；六十四卦数据完整性；3 处底本异文校正；**用户外应输入、己身动静与应期候选**。
- 六爻：乾/坤纳甲六亲六神世应；泽水困之泽水节（月建、日辰、旬空、月破、动变回头生）；八宫卦名表；参数校验；**进退神、反吟/伏吟、三合候选、独发/独静/全静**。
- 引文库：数量、字段完整、无残留坏字符。
- 交互协议：SKILL.md 与 interpretation-protocol.md 的开局模式询问、开发者全局视图要求、询问者逐步校准流程与“直接给结论”降级声明。
- CLI：`all` JSON/Markdown/Text、真太阳时 + 夏令时、单命令、农历与阳历一致、`--mode` 双模式（含 `dev/full/plain/user` 别名与非法值报错）及询问者纯文字示例的零 Markdown / 去术语自动校验。
- 网页端 AI 与补算（`tests/test_web_ai.py`）：配置优先级（请求 > 环境变量 > 默认）、输入校验与 API Key 不回显；六类提示词（八字独立 / 紫微独立 / 综合印证 / 印证海报 JSON / 全局 / 角色）与提示词包、`reports` 嵌入；三张本地海报（八字 / 紫微 / 综合印证本地事实版）与 AI JSON 海报（解析、归一化、套版）；`/api/poster`、`/api/tree` 与 `/api/interpret(kind=poster)` 联动；本机 mock 的 OpenAI 兼容 / Anthropic 调用（请求头、`max_completion_tokens` / `fallbacks` 回退重试、refusal、截断、错误映射与脱敏）；`server.api_ai_prompt / api_interpret / api_ai_test` 端到端；星宿按出生农历（含闰月与紫微安星日差异说明）；**harness 环境变量 Key 自动复用**（`ANTHROPIC_AUTH_TOKEN` + `ANTHROPIC_BASE_URL` / `ANTHROPIC_MODEL`、`DEEPSEEK_API_KEY`、`OPENAI_API_KEY` + `OPENAI_BASE_URL` / `OPENAI_MODEL` 检测，请求/SANMING Key 优先，主机不匹配拒绝携带并在报错点名来源变量，`env_status` 的 `keySource` / `keyLabel` 不回显 Key）与 **`web/ai_cli.py` 命令行**（`--status`、`--prompt-only`、缺参退出码、经本机 mock 用 harness Key 端到端生成）。
- 自动更新与发布（`tests/test_updater.py`，不访问真实网络）：版本号解析与比较、正式版筛选（跳过草稿 / 预发布）、按平台挑资产（Windows `sanming-hecan-setup-<ver>.exe` / macOS `sanming-hecan-<ver>-macos.zip` / Linux `sanming-hecan-<ver>-linux-x64.tar.gz`）、只接受 GitHub 域名的 https 地址、网络错误可读信息；期望 SHA-256 取自资产 `digest` 或发布附件 `SHA256SUMS.txt`；下载校验与校验失败后删除残留；安装只允许 `user_data_dir()/updates/` 内的文件；Windows 更新助手等待旧进程退出后再运行安装程序；`/api/update/check` 路由与更新错误映射 502、`/api/update/download` 在已是最新时返回 400、`/api/update/install` 拒绝非法文件名。

> 详细来源、校勘、农历查表验证和已知局限见 `skills/sanming-hecan/references/sources.md`。

---

## 6. 设计原则（为什么不是“赛博算命”）

1. **事实单与解读分离，取证与呈现解耦**：脚本只给盘面/卦象事实与客观关系，不自动输出“吉凶分数”或“你命很好/很差”；Agent 在内部统一按古籍规则取证，再按受众切换“开发者完整 Markdown”或“询问者零 Markdown 纯文字白话”输出，不因通俗化而牺牲严谨度。
2. **不迎合**：`skills/sanming-hecan/references/interpretation-protocol.md` 明确禁语表、反迎合规则、置信度与冲突处理；盘面不利必须直说并给条件与替代路径。
3. **古籍可核验**：71 条引文全部来自维基文库公有领域校本，标注书名/篇名；周易 64 卦含卦辞、爻辞、大象；梅花 18 类占附原文；不允许编造。
4. **修正上游硬伤**：紫微原项目天府公式、十二宫方向、火铃起法、格局检测均有误；八字上游农历在个别年份月序错误（如 1985-02-10）；本包全部修正并加测试；紫微另与 MingLi-Bench（MIT）32 例预排盘对照通过（旧版亮度异文 3 处已登记放行）。
5. **边界清楚**：不诊断疾病、不预测死亡、不替代法律/投资/婚恋专业意见；不卖“化解”；不鼓励反复占卜。

---

## 7. 已知局限（摘要）

- 术数属传统文化，非科学预测；本包不声称可验证预测未来。
- 农历查表主覆盖 **1500–2500**（含 1499/2501 边界年）；超出范围会报错，不作无提示推算。
- 真太阳时已改为 NOAA/Meeus 秒级均时差；仍不含海拔、大气折射与出生记录误差。夏令时默认 `auto` 按钟表时间减 1 小时，若记录已是标准时间须用 `--dst-policy standard`；起止日 02:00 附近仍有钟表歧义。
- 紫微已附宫干飞化/自化客观层，并提供庚干异说 `--sihua-variant geng-tong-ke`；仍未穷尽钦天四化（向心/离心自化等）、完整中州派口诀与其他小众庚干异说；闰月/分年/晚子时仍有流派分歧。
- 六爻已自动列进退神、反吟/伏吟、三合候选与虚三待用、独发/独静/全静；卦身命爻、六神异名、四建神煞等未自动覆盖；三合成败与吉凶仍须结合空破、旺衰与用神由解读层判断。
- 梅花外应不能由程序凭空生成，需用户现场观察并通过 `--waiying` 提供；应期已按数应/理应给出候选，但规则本身分歧大，仍是低置信候选而非确定日期。
- 询问者模式的逐步校准依赖用户如实回答现实问题；跳过提问或用户信息不准确时置信度会降低，校准对话不是科学验证，也不能保证预测准确。
- 古籍底本为维基文库社区录入本，非纸本学术校勘；正式论文引用请核对权威出版物。
- 网页端 AI 解读调用的是用户自行配置的第三方模型接口，输出由该模型生成，可能出现幻觉或与事实单不符；角色匹配纯属娱乐，不作为任何现实判断依据。
- 算法补层（`bazi.enrich`）为通行子平口径的简化算法，属参考信号：旺衰临界、格局模糊、缺时辰等边界情况置信度会标低，与排盘事实冲突时以事实为准；海报（本地事实版与 AI 印证版）仅供文化研究与娱乐参考，不构成决策依据。
- 桌面应用与自动更新：Windows / macOS / Linux 构建均未做代码签名（Windows 首次运行会弹 SmartScreen 提示；macOS 未公证，首次打开需右键 → 打开）；macOS / Linux 产物由 CI 构建、未经本机实测，Linux 还需系统已装 GTK3 + WebKit2GTK；更新只在用户点击 ⟳「检查更新」时联网，且每次下载完整安装包（无增量更新）；SHA-256 校验只防传输损坏，不能防发布账号被篡改；没有托盘图标、开机自启与文件关联。
- 完整清单见 `skills/sanming-hecan/references/sources.md` 第 4 节。

---

## 8. 许可与致谢

- 本项目原创代码与文档：MIT（见 `LICENSE`）。
- 八字内核来自 [jinchenma94/bazi-skill](https://github.com/jinchenma94/bazi-skill)（MIT）；体用生克/十八类占功能思路参考 [Hsiao-Feng/MeiHuaYiShu-Analysis](https://github.com/Hsiao-Feng/MeiHuaYiShu-Analysis)（MIT）；紫微算法与 [SylarLong/iztro](https://github.com/SylarLong/iztro)（MIT）公开实现交叉核对；**紫微对照数据**来自 [DestinyLinker/MingLi-Bench](https://github.com/DestinyLinker/MingLi-Bench)（MIT，仅取预排盘事实字段作测试对照）；[Renhuai123/ziwei-2.0](https://github.com/Renhuai123/ziwei-2.0)（未附许可证）仅作需求与缺陷审计，未复制其代码或提示词。
- **融合来源**：[dzcmemory-web/bazi-ziwei-skills](https://github.com/dzcmemory-web/bazi-ziwei-skills)（MIT，Copyright (c) 2026 dzcmemory-web）——本包 v1.6.0 的**算法补层 enrichBazi**（→ `skills/sanming-hecan/scripts/lib/bazi_enrich.py`）、**文墨天机风格 dump-text**（→ `skills/sanming-hecan/scripts/lib/tree_text.py`）、**三套提示词**（八字 / 紫微 / 综合印证，另含印证海报 JSON 提示词，→ `web/ai.py`）、**海报设计与 UI tokens**（→ `web/posters.py` 与 `web/templates/`）以及输出结构规范 `OUTPUT-SCHEMA.md`（→ `skills/sanming-hecan/references/output-schema.md`）均移植 / 改编自该仓库；其排盘引擎依赖未引入。详见 `NOTICE.md` 第 1.4 节。
- 古籍原文来自中文维基文库公有领域文本；农历表由 lunar-python 1.5.0（MIT）在构建期生成并校验。

---

## 9. 免责声明

本技能仅供中国传统文化、古籍文本与术数符号系统的学习、研究与自我反思。输出不构成医疗、心理、法律、投资、赌博、婚恋、生育等专业建议，不得作为重大决策的唯一依据。涉及健康请咨询合格医疗人员，心理危机请寻求专业援助，法律/财务问题请咨询持证专业人士。命理分析仅供参考，人生在于现实条件、自身努力与选择。
