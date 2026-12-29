# NOTICE · 来源、归属与许可

本项目（sanming-hecan）的原创代码、规则整理与文档以 MIT 许可证发布（见 `LICENSE`）。以下为第三方组件、公开领域文本与参考项目的归属说明。

## 1. 直接包含的第三方代码 / 数据

### 1.1 bazi-skill（MIT）

- 来源：https://github.com/jinchenma94/bazi-skill （快照 `de259a6`，2026-12-12）
- 版权：Copyright (c) 2025 jinchenma94
- 许可：MIT License（全文见下）
- 使用：`skills/sanming-hecan/scripts/lib/bazi_core.py` 由该仓库 `scripts/pai_pan.py` 改名而来，保留其排盘、节气、大运、神煞核心；本包对其农历换算增加了 `calendar_core` 查表修正，并新增 `bazi_view.py`、CLI 与文档。
- MIT 许可全文：

```
MIT License

Copyright (c) 2025 jinchenma94

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### 1.2 农历查表数据（由 lunar-python 生成）

- `skills/sanming-hecan/assets/calendar/lunar_1500_2500.json` 在构建期由 `lunar-python 1.5.0`（MIT，https://github.com/6tail/lunar-python）计算生成，仅包含历法事实数据（春节日期、闰月、月大小），不包含其源代码。主范围 1500–2500，另含 1499/2501 边界年用于公历跨年换算。
- 该表已与 lunar-python 逐项校验（1900–2100 每年春节前后 + 随机 3000 日全部一致）。

### 1.3 古籍文本与周易数据（公有领域）

以下文本来自中文维基文库（zh.wikisource.org）的公有领域古籍录入本，构建期抓取并做简繁转换、模板清理与标注校勘：

- 《周易》六十四卦卦辞、爻辞、大象 → `skills/sanming-hecan/assets/classics/zhouyi.json`
- 《梅花易数》卷一至卷三节选 → `skills/sanming-hecan/assets/classics/meihua_classic.json`
- 《滴天髓》《渊海子平》《三命通会》《神峰通考》《紫微斗数全书》《增删卜易》节选引文 → `skills/sanming-hecan/assets/classics/quotes.json` / `skills/sanming-hecan/references/classical-quotes.md`

维基文库文本按其页面声明属公有领域（PD-old），同时维基文库社区贡献部分采用 CC BY-SA 4.0；本包对古籍原文的使用属于公有领域复制与引用，并在此及 `skills/sanming-hecan/references/sources.md` 中保留来源链接与校勘说明。

### 1.4 dzcmemory-web/bazi-ziwei-skills（MIT）

- 来源：https://github.com/dzcmemory-web/bazi-ziwei-skills （快照 `2cde65c`，2026-08-30）
- 版权：Copyright (c) 2026 dzcmemory-web
- 许可：MIT License（全文见下）
- 使用：本包自 v1.6.0 起移植 / 改编了该仓库的以下部分（其排盘引擎依赖 mingpan、iztro 等未引入，本包排盘仍为独立实现）：
  - `calculator/bazi-enrich/*.ts`（enrichBazi 算法补层）→ `skills/sanming-hecan/scripts/lib/bazi_enrich.py`：格局 / 旺衰评分 / 调候用神 / 月令五行旺相休囚死 / 五行统计 / 天干关系 / 地支关系（含拱合、拱会、暗合）/ 整柱判定（盖头、截脚、天地同气）/ 自坐 / 星运 / 纳音；作为「算法补层 · 参考信号」并入 `bazi.enrich`、事实单与树状文本。
  - `calculator/dump-text.ts`（文墨天机风格树状文本）→ `skills/sanming-hecan/scripts/lib/tree_text.py`：CLI `--format text` 与 `POST /api/tree`。
  - `prompts/bazi-prompt.md`、`prompts/ziwei-prompt.md`、`prompts/zonghe-yinzheng-prompt.md`、`prompts/zonghe-poster.md` → `web/ai.py` 的 `bazi` / `ziwei` / `zonghe` / `poster` 四类提示词（按本包事实单、页面补算与固定声明改写）。
  - `templates/UI-DESIGN.md`、`templates/ziwei-mockup.html`、`templates/report-zonghe-poster.html`（视觉方向、配色 token 与版式结构）→ `web/templates/` 的三套海报样式与页面骨架（`poster-base.css`、`bazi-pan.css|html`、`ziwei-pan.css|html`、`zonghe-poster.css|html`）及 `web/posters.py` 的渲染逻辑；本包实现一律使用系统字体栈、内联 CSS，不引用字体 CDN 或任何外部资源。
  - `templates/OUTPUT-SCHEMA.md`（「八字+紫微 Skill 输出结构规范 v2.0」）→ `skills/sanming-hecan/references/output-schema.md`：正文原样保留，仅前置导入与本地化说明，作为海报与报告版式的设计参考。
- MIT 许可全文：

```
MIT License

Copyright (c) 2026 dzcmemory-web

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### 1.5 安装向导翻译与图标（打包用）

- `web/tools/ChineseSimplified.isl`：Inno Setup 6 安装向导的简体中文消息文本，取自 Inno Setup 社区非官方翻译仓库 https://github.com/kira-96/Inno-Setup-Chinese-Simplified-Translation （与 Inno Setup 官方 istrans 收集页同源）。**仅在编译 Windows 安装程序时用于向导界面文本**，不进入应用运行逻辑；若不需要中文向导，删除该文件并把 `web/tools/installer.iss` 的 `[Languages]` 改为只用 `compiler:Default.isl` 即可。
- `web/static/icon.png`：由本仓库 `web/static/favicon.svg` / `favicon.ico` 导出的 256×256 PNG（MIT），供 macOS / Linux 桌面窗口与 `.icns` 生成使用。

## 2. 仅作参考 / 验证、未复制代码的项目

### 2.1 Renhuai123/ziwei-2.0（未附许可证）

- 来源：https://github.com/Renhuai123/ziwei-2.0 （快照 `f9e59c5`，2026-04-10）
- **该仓库未附 LICENSE**，因此本包**没有复制其代码、提示词、榜单文案或页面素材**。
- 本包仅参考其产品需求（融合紫微斗数等）并审计其算法缺陷（天府位置、十二宫方向、火铃起法、格局判断等，详见 `skills/sanming-hecan/references/ziwei.md` 第 11 节）；紫微核心为独立实现。

### 2.2 Hsiao-Feng/MeiHuaYiShu-Analysis（MIT）

- 来源：https://github.com/Hsiao-Feng/MeiHuaYiShu-Analysis （快照 `4df7546`，2025-08-18）
- 版权：Copyright (c) 2022 Hsiao Feng；MIT License
- 本包未复用其 HTML/JS 代码；仅参考其“体用生克/互变卦/十八类占”的功能思路，所有起卦、断卦、卦爻辞、旺衰与规则均独立实现。其引用的《梅花易数》文本属公有领域，本包直接采用维基文库校本。

### 2.3 SylarLong/iztro（MIT）与 py-iztro（MIT）

- iztro：https://github.com/SylarLong/iztro （快照 `70fce09`，2026-12-17），Copyright (c) 2023 All Contributors，MIT License。
- 本包**未打包 iztro 代码**；仅在构建/测试阶段将 iztro 2.5.0 浏览器包（来自 `py-iztro 0.1.5` wheel）作为独立参照，与自研 `ziwei_core.py` 对照。对照样例的期望结果保存在 `tests/fixtures/ziwei_iztro_ref.json`（仅数据：星曜、宫位、大限等事实字段）。
- iztro 的算法口径用于核对传统通行规则（紫微/天府安星、纳音五行局、四化、辅星、杂曜等），具体实现为独立编写。

### 2.4 DestinyLinker/MingLi-Bench（MIT）

- 来源：https://github.com/DestinyLinker/MingLi-Bench （快照 `b743328`，2026-05-10）
- 版权：Copyright (c) 2026 MingLi-Bench Contributors；MIT License
- 本包**未打包其代码**；仅从 `data/fortune_api_results.json` 抽取 32 例紫微预排盘结果（星曜、宫位、大限、小限、四化、农历等事实字段），存于 `tests/fixtures/mingli_bench_ziwei_32.json`，用于 `tests/test_sanming.py::ZiweiTests.test_against_mingli_bench_32_cases` 的回归对照。差异与放行项见 `skills/sanming-hecan/references/ziwei.md` 第 12 节。

## 3. 古籍与历史局限声明

- 古籍引文保留原文，但其中包含古代宿命论、性别偏见、以死亡/灾祸恐吓的断语（如部分紫微赋文、女命论断）。本包在 `SKILL.md` 与 `skills/sanming-hecan/references/interpretation-protocol.md` 中明确要求：**不得将此类断语直接套用于现代用户**，引用须标注历史语境并作现代转译。
- 术数属传统文化与符号系统，不是现代科学预测；本包不对预测准确性作任何宣称。

## 4. 免责声明

本软件与文档按“现状”提供，不附带任何明示或暗示担保。使用者应自行判断并承担使用风险；不得用于医疗、法律、投资、赌博、婚恋、生育等重大决策的唯一依据，不得用于骚扰、歧视、敲诈或侵犯他人隐私。
