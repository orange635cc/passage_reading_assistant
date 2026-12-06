# SAGE 第 8 页双栏串栏修复技术设计（sage_p8_column_fix）

> 本文承接 `.codeartsdoer/specs/sage_p8_column_fix/spec.md`（REQ-01~REQ-13），给出增量技术方案。
> 根因结论基于对 SAGE PDF 第 8 页（解析口径，实测为文档第 8 页，含 540 个文本 span、67 个基线行）的实际诊断，修正了 spec 与复核报告中「回退单栏直拼」的推测。

---

# 一、需求与存量功能关系分析

## 1.1 需求功能与存量功能对比

### 1.1.1 已实现功能

| 需求功能 | 存量功能 | 代码位置 | 匹配度 |
|---------|---------|---------|--------|
| 双栏版式判定（REQ-05 判定入口） | `detect_layout` 两阶段判定：投影剖面扫描间隙带 + 行首双峰验证，失败回退 undetermined 不中断 | core/pdfread/layout.py:300-341 | 100% |
| 双栏先左后右行流（REQ-03） | `_two_column_rows` 按行几何归类左右栏与 band，`_assemble_flow` 按 band 纵向切区段、区段内先左后右 | core/pdfread/segment.py:184-261 | 75% |
| 跨栏元素独立成段（REQ-04） | 拆分失败的横跨行按 band 处理，`_row_copy(band=True)` 置 break_before/break_after 使其独立成段 | core/pdfread/segment.py:169-181, 243-261 | 75% |
| 行内空格恢复（REQ-02b 部分） | `_needs_space` 双 ASCII alnum 按间距恢复空格（SPACE_GAP_RATIO=0.10），「标点续小写」特例恢复标点后空格 | core/pdfread/segment.py:79-114 | 75% |
| 断词三态合并 | `_hyphen_merge_ok` 收紧式条件（Q5），行尾连字符合并 | core/pdfread/segment.py:117-145 | 100%（不在本次改动范围） |
| 三级开关与回滚等价（REQ-11） | 模块级常量 LAYOUT_DETECT/SPACE_RESTORE/HYPHEN_MERGE，全关输出与修复前逐字等价（T177 测试保障） | core/pdfread/layout.py:13-16；tests/test_pdfread_rollback.py | 100% |
| 版式判定日志（DFX 4.4.1） | `layout_decided` 日志：页码/模式/原因/行数/间隙带，判定异常用告警级别 | core/pdfread/__init__.py:81-96 | 100% |
| 版式统计（layout_stats） | 双栏页数/单栏页数/待判定页清单（≤10 页） | core/pdfread/__init__.py:109, 131-137 | 100% |
| 判定预算与异常安全（REQ-05） | 200ms 软预算 `_check_budget`、NaN 坐标 `_check_finite`、G7 全异常回退 | core/pdfread/layout.py:53-54, 115-124, 336-341 | 100% |
| 验收脚本只读运行 | `real_pdf_acceptance.py` 九步验收，素材 SHA256 前后比对（step9） | tests/real_pdf_acceptance.py:340-343 | 50% |

判定依据：匹配度按「机制已存在且对 SAGE p8 实测生效」评估。行流组织与空格恢复为 75%，因机制存在但存在口径缺陷（见 1.1.2）；验收脚本 50%，因只读与检查框架在，但素材路径硬编码且缺少必要证据检查。

### 1.1.2 需要扩展的功能

| 需求功能 | 存量功能 | 差异说明 | 扩展方向 |
|---------|---------|---------|---------|
| 混行拆分（REQ-01/02 核心） | `_split_spanning_row`：行内空隙覆盖 gutter ≥ 60%（SPAN_GAP_COVER_RATIO×gutter 宽）处拆为两半，拆不出整行按 band | **口径与 SAGE p8 真实几何失配**（实测证据见 1.2.2）：真实栏间隙仅 16~20pt，gutter 候选带左缘（268.14）深入左栏文本区（行尾真实右缘 289~301），混行空隙对 gutter 的表观覆盖仅 15~27pt < 28.8pt 阈值，**该页全部 17 个「左栏正文+右栏正文」混行拆分失败**，整行按 band 直拼产生串栏 | 拆分点判定改为「区域条件」：前 span 不在右栏且未连续横跨到右栏、后 span 起点在右栏、间隙非负；拆分后两侧直接归左右栏（不再按半区中点判 side） |
| 行内空格恢复（REQ-02b：`scenes.To`、`work.Our`） | `_needs_space` 对「句号+大写」一律不插空格（保 two_columns.pdf 基线的跨栏直拼特例） | SAGE p8 栏内正常词间空格（gap=5.42/7.09pt）被该特例吞掉，产生 REQ-02b 明令禁止的 `scenes.To`、`work.Our` 零间隔形态；而 two_columns.pdf 的跨栏 gap 实测为 36.4~89.7pt，与词间空格（≤1em）量级天然可分 | 「句号+大写」增加 gap 量级判定：gap ≤ 1.0×size 插空格（栏内空格），gap 超限保持直拼（跨栏间隙，基线不变） |
| 空格恢复的 gap 精度（REQ-02b：`settingsas`） | `estimated_end` 分档字符宽估算（layout.py:65-112），`_needs_space` 用估算 gap 与 0.10×size 阈值比较 | `settings`→`as` 实测估算 gap=0.42pt < 1.002pt 阈值不插空格；按字体 /Widths 精确计算 gap=1.36pt ≥ 阈值。估算误差把边界场景判反 | `estimated_end` 升级双轨制：span 携带字体精确宽度时用精确值，无 Widths 回退分档估算（fixture 无 Widths，行为不变） |
| undetermined 回退防串栏（REQ-05 异常场景 2b） | 判定失败一律 `_single_column_rows` 直拼；`_scan_gutter` suspect 分支返回 `("cover")` 时**丢弃嫌疑带坐标**（layout.py:231-235） | 判定失败页若有嫌疑间隙带（覆盖率 35%~50% 的居中空白带），直拼会把左右栏同基线行拼进同句，违反「回退不得产生左右栏拼接」 | `_scan_gutter` suspect 分支返回嫌疑带区间；行流组织扩展为「有嫌疑带即按带软分栏」，判定结果与统计口径不变 |
| 验收素材参数化（REQ-12/13） | `PAPERS_DIR = r"C:\Users\lenovo\Documents\ChatGPT\课程实践"` 硬编码 | 当前账号 Administrator 下直接运行报路径找不到；无传参能力 | argparse 命令行参数 + 环境变量 + 默认目录三级解析；启动校验与明确缺失提示 |

### 1.1.3 需要新增的功能或接口

**版式解析模块（core/pdfread）**

1. **字体精确宽度解析**：`fonts.py` 的 `build_decoder` 目前仅解析 ToUnicode CMap（fonts.py:83-99），未读取 /Widths。新增：TrueType/Type1 字体解析 FirstChar+Widths 数组，Type0 解析 DescendantFonts 的 /W 与 /DW；`FontDecoder` 增加按原始编码字节测量文本宽度的能力。输入：字体对象引用；输出：code→宽度（千分之一 em）映射。依赖：Document 解析（已有）。
2. **span 精确宽度注入**：`extract_pdf` 构造 span 时（__init__.py:117-127）携带可选 `width` 字段（该 span 全部字符按 Widths 的精确渲染宽度）。无 Widths 字体时省略该字段。
3. **拆分区域条件常量**：`layout.py` 常量体系（现 11 项）新增拆分最小间隙与空格量级上限常量，纳入同一校准口径。

**阅读质量验收模块（tests/）**

4. **人工确认片段清单**（数据文件）：SAGE p8 左栏/右栏/跨栏片段，含 id/page/column/expected_text/confirmed_by/confirmed_at；初始候选按实测几何修正归属（见 2.3.2），须经人工对照 PDF 原文固化。
5. **禁止跨栏连接对清单**（数据文件）：id/page/tail/head/note/匹配口径（glued=仅零间隔命中 / any=零间隔或单空格命中）。初始 5 对中 X1/X3/X5 为伪连接对（tail/head 在原文中同栏正常相邻，错误形态仅为空格丢失），需按口径字段修正（见 2.3.3）。
6. **片段命中检查器**：按页检索片段完整命中（断词/空白规范化后比较）+ 同栏片段相对顺序校验；输出逐条命中/未命中明细。
7. **禁止跨栏连接检查器**：按页扫描输出段落，检测 tail+head 直接相连（按连接对的口径字段）；输出命中对、页码、段号。
8. **图表/跨栏元素页检查**（REQ-10）：题注模式（`Figure N.`/`Table N.`）识别图表页清单，对清单页执行连接检查并在报告中单独呈现。
9. **SAGE p8 串栏回归测试**：以数据清单驱动的 unittest，固化第 49/51 段串栏案例（spec DFX 4.4.2）。
10. **验收脚本 CLI 参数化**：`--papers-dir` 参数与 `PAPERS_DIR` 环境变量；缺失时输出传参方式说明并以非零状态退出。

依赖关系：2 依赖 1；3/4/5 为纯数据，被 6/7/9 消费；8 依赖 7 与解析输出；10 独立。

## 1.2 存量功能详细分析

### 1.2.1 版式判定链（对 SAGE p8 实测生效）

`detect_layout(spans, page_width)`（layout.py:300-341）执行链：坐标有限性校验 → 基线聚合成行（`group_rows_by_baseline`，容差 max(2.0, size×0.5)）→ 行数 ≥ 6 → 投影剖面扫描（`_scan_gutter`：2pt 带宽覆盖计数，空白容差 0.35×行数，居中窗口 0.25~0.75，最小间隙宽 max(18pt, 0.03×页宽)）→ 双峰验证（`_verify_bimodal`：行首双簇 P10/P90 分离 + 栏行数均衡 ≥ 0.20）。

**SAGE p8 实测**：判定结果 `two_column / ok / gutter=[268.14, 316.14] / rows=67`。左栏行首 x≈58.5，右栏行首 x≈317.2，双峰清晰。**判定阶段无缺陷**——spec 问题背景中「跨栏元素干扰双栏判定使页面回退单栏直拼」的推测不成立：该页从未回退，串栏发生在其后的行流组织阶段。

判定约束：gutter 候选带取「覆盖率 ≤ 35% 的最宽居中空白带」，SAGE p8 真实栏间隙约 [297~301, 317.2]（宽 16~20pt）低于最小间隙宽 18.36pt 不满足，故剖面接受了左缘深入左栏文本区、宽 48pt 的候选带 [268.14, 316.14]（该带被 22/67≈33% 的行交叉覆盖，恰在容差内）。**候选带偏宽是后续拆分失败的几何根源，但判定本身符合既有设计口径，本次不改判定逻辑**（改动会波及五篇 68 页的判定分布与回归面）。

### 1.2.2 行流组织与拆分口径缺陷（串栏直接成因）

`_two_column_rows`（segment.py:184-204）对每行三分：`end ≤ g1` 归左栏、`x ≥ g2` 归右栏、其余调用 `_split_spanning_row`（segment.py:207-240）尝试拆分。拆分口径：相邻 span 间隙与 gutter 的 overlap = min(gap_end, g2) − max(gap_start, g1) ≥ 0.60×gutter 宽（28.8pt）。

**SAGE p8 混行拆分实测（17 个失败样本的代表性数据，含左右栏正文同基线混行）**：

| 行基线 y | 左栏行尾 span（x → 估算/精确右缘） | 右栏行首 span x | 空隙对 gutter 的 overlap | 结果 |
|---------|---------|---------|---------|---------|
| 165.4/165.5 | `To further demonstrate the generalizability of our `（92.58 → 289.07/293.77） | 317.22 | 27.07 | 拆分失败 → band 直拼 → 第 49 段串栏 |
| 141.5/141.7 | `, despite a distribution `（205.90 → 297.89/297.48） | 317.23 | 18.66 | 拆分失败 → band 直拼 → 第 51 段串栏 |
| 153.5/153.6 | `scenes `（271.06 → 300.82/300.82） | 317.20 | 15.32 | 拆分失败（`scenes sizes` 串栏） |
| 129.6 | `higher `（270.89 → 297.65/299.00） | 317.26 | 18.49 | 拆分失败（`higher is promising.` 串栏） |
| 117.8 | `compar`（263.79 → 296.19） | 317.26 | 19.95 | 拆分失败（`comparcompositions` 粘词） |
| 235.0 | `SAGE policies generalize better on `（164.28 → 292.98/293.50） | 316.90 | 23.16 | 拆分失败（`better on mentation` 串栏） |

判据说明：左栏行尾 span 的**精确右缘**（按字体 /Widths 计算）与分档估算值差 < 5pt（如 297.89 vs 297.48），证明 `estimated_end` 并未高估——**左栏行尾真实渲染右缘就是 289~301**（左栏文本区实际延伸越过候选带左缘 g1=268.14 达 21~33pt）。因此「空隙覆盖 gutter 60%」对真实栏间隙仅 16~20pt 的版面**在结构上不可能满足**：overlap 上限 = g2 − 左栏行尾右缘 ≈ 15~27pt < 28.8pt。

拆分失败的连锁：整行按 band（`_row_copy(row, spans, band=True)`）→ band 独立成段 → 行内 `_spans_to_text` 直拼（左右栏 span 连同跨栏元素 span 一并拼接）→ 左栏行尾与右栏行首进入同一段同句。**band 机制本身正确（REQ-04 依赖它），错误在于把「左栏正文+右栏正文」混行也整行当作了 band**。

对照：**拆分成功的行**（12 个）均为左栏行尾较短（end ≤ 267，如 `generated scenes.` end=181.62、`Rollout` end=265.02）的混行，overlap ≥ 28.8 恰好满足——印证口径失配而非机制失效。

**跨栏题注行为对照**（不应拆分的行，新口径下必须保持 band）：Figure 6 题注行 y=600.1（span `diverse` x=302.54 → end=328.19 **连续横跨 g2**）、Figure 7 题注行 y=460.0/449.0/427.1（存在 end ≥ g2 的连续跨栏 span 或无右栏起点 span）。这些行的共性特征：**行内存在估算右缘越过 g2 的连续 span**（题注文本横跨全页连续渲染），与「左栏行尾 + 右栏行首」混行（左栏尾 span end < g2，右栏首 span x ≥ g2）在几何上可区分。

### 1.2.3 行内空格恢复的「句号+大写」特例与基线约束

`_needs_space`（segment.py:79-114）对 tail∈{,.;:!?} 且 head 为大写字母的形态一律返回 False（不插空格）。注释明示动机：保 two_columns.pdf 单栏回退路径的「句号+大写」跨栏直拼与基线逐字一致。

**实测约束数据**：
- two_columns.pdf（回归基线样本，undetermined/too_few_rows 直拼路径）：`question.`→`Right` 行内跨栏 gap 实测 36.4~89.7pt（3 行样本 36.40/89.70/50.50），size=10；
- SAGE p8 栏内正常空格：`scenes.`→`To` gap=5.42pt、`work.`→`Our` gap=7.09pt（run-in 节标题后空格），size=10.02；
- simple_en.pdf（回归基线样本）：每行单 span，`papers.A` 为**行间**拼接（`_join_rows` 产物），行内修复不影响。

结论：词间空格（≤1em）与跨栏间隙（≥3.5em）在 gap 量级上完全可分，「按 gap 量级恢复句号后空格」可同时满足 REQ-02b 与 two_columns.pdf 基线不变。

**「Limitations and future work.」的真实形态**：实测为**右栏内 run-in 节标题**（span x=317.22~440.38，全部位于右栏区，与右栏正文首行 `Our current scope empha-` 同基线 y=165.540、同字号 10.02、同段连续排版），**不是跨栏节标题**。spec 2「跨栏节标题干扰双栏判定」与 6.4 候选片段 C1/C2/C5 的栏归属（C1=right/C2=left/C5=band）与实测相反（实测 C1=left、C2=right、C5=right）。spec 6.4 已要求「归属须经人工对照 PDF 原文核对后固化」，本设计提供实测几何作为人工核对依据，最终归属以人工确认为准。

### 1.2.4 undetermined 回退路径与嫌疑带信息丢失

`_scan_gutter`（layout.py:231-235）在空白带扫描失败后进入 suspect 分支：若存在覆盖率 ≤ 50% 的居中嫌疑带，返回 `(None, "cover")`——**嫌疑带区间被丢弃**，`detect_layout` 仅记录 reason 字符串。判定失败的页统一走 `_single_column_rows` 直拼。对「有嫌疑带但双峰验证失败」的页（spec 异常场景 2：跨栏元素干扰行首分布），直拼会拼接左右栏同基线行，违反 REQ-05 异常场景 2b「回退不得产生左右栏拼接输出」。

约束：two_columns.pdf（too_few_rows，无嫌疑带）与 simple_en.pdf（too_foo_rows）的直拼输出固化在回归基线中——软分栏**只能**以「存在嫌疑带坐标」为触发条件，too_few_rows/no_gutter 等无带原因必须维持直拼，基线才安全。

### 1.2.5 验收脚本结构与路径硬编码

`real_pdf_acceptance.py` 九步验收（step1 入库~step9 只读证据），头部硬编码 `PAPERS_DIR = r"C:\Users\lenovo\Documents\ChatGPT\课程实践"`（第 23 行），TEST_DIR/REFERENCE/OLD_DATA 派生于它（第 24-26 行）；step8 还直接引用 `PAPERS_DIR` 定位原文件（第 317 行）。现有检查证据为长词正则（GLUED_RE 25+ 字母）、逗号粘接、引用回查——按 REQ-09 全部属辅助证据，缺少必要的片段命中与连接检查。脚本以 `python -m tests.real_pdf_acceptance` 运行（main 入口无参数）。

### 1.2.6 存量约束条件（设计必须满足）

1. **回归基线红线**：`regression_baseline.json` 为 7 fixture 的黄金快照，「任何实现改动导致不匹配都判回归，禁止重新生成基线」（test_pdfread_regression.py 模块注释）。修复 2/3 的行为变化必须对无 Widths 的 fixture 逐字无影响（实测 fixture 字体均无 Widths：Type1 仅 BaseFont+Encoding，CIDFontType2 仅 DW）。
2. **回滚等价**：三级开关全关时输出与修复前逐字等价（T177），新增逻辑必须全部位于既有开关之后。
3. **契约不变**：`lines_to_paragraphs` 签名（spans/page/page_width）与五字段返回、`extract_pdf` 返回结构（含 layout_stats）不变；`detect_layout` 返回 dict 只增不改（新增可选键向后兼容）。
4. **zero_change 基线**：core/pdfread/* 不在 ZERO_CHANGE_FILES 清单中，layout/segment/fonts 可改；app/infra 系列文件不可改（验收脚本的参数化改动只能落在 tests/ 内）。
5. **性能预算**：版式判定 200ms/页软预算；五篇 68 页整体耗时 ≤ 修复前 1.5 倍；362 项测试 ≤ 60s。
---

# 二、增量设计方案

## 2.1 实现模型

### 2.1.1 上下文视图

```plantuml
@startuml
actor "论文阅读用户" as reader
actor "验收/开发人员" as tester
component "PDF 解析组件\ncore/pdfread" as parser
component "入库服务\napp/repo.py" as repo
component "验收脚本\ntests/real_pdf_acceptance.py" as accept
component "阅读质量检查器\ntests/acceptance_checks.py（新增）" as checker
database "人工确认数据（新增）\nconfirmed_fragments.json\nforbidden_joins.json" as data

reader --> parser: 上传 PDF（每文档一次）
repo --> parser: 调用 extract_pdf（每文档一次）
parser --> repo: 段落流 + layout_stats
tester --> accept: 指定素材目录运行验收
accept --> parser: 解析五篇 PDF（低频）
parser --> accept: 段落流 + layout_stats
accept --> checker: 输出段落 + 页码
checker --> data: 加载片段/连接对清单（每次验收）
checker --> accept: 片段命中 + 连接命中结果
accept --> tester: 验收结论（必要证据 + 辅助证据分离）
@enduml
```

通信方式全部为进程内函数调用，无跨进程协议、无中间件。解析对上游（repo.py / 验收脚本）的返回契约不变。

### 2.1.2 服务/组件总体架构

```plantuml
@startuml
package "core/pdfread（改动集中区）" {
  component "fonts.py\n字体解码 + Widths 宽度解析（扩展）" as fonts
  component "content.py\n内容流 span 提取（不动）" as content
  component "layout.py\n判定/常量/estimated_end（扩展）" as layout
  component "segment.py\n行流组织/拆分/空格恢复（扩展）" as segment
  component "__init__.py\nextract_pdf 编排（微扩）" as api
}
package "tests/（验收侧）" {
  component "real_pdf_acceptance.py\n九步验收 + CLI 参数化（扩展）" as accept
  component "acceptance_checks.py\n片段/连接检查器（新增）" as checks
  component "fixtures/ 验收数据 JSON（新增）" as data
  component "test_pdfread_layout.py 等\n回归测试（扩展）" as tests
}

api --> content: 提取原始 span（每页）
api --> fonts: 解码文本（每 span）
api --> fonts: 测量精确宽度（每 span，一次）
fonts --> api: 宽度或 None（无 Widths 回退）
api --> layout: detect_layout（每页一次）
api --> segment: lines_to_paragraphs（每页一次）
segment --> layout: 拆分阈值/gutter/estimated_end
accept --> api: extract_pdf（每篇）
accept --> checks: 段落流 + 清单
tests --> data: 数据驱动断言
@enduml
```

模块职责与改动范围：

| 模块 | 职责（增量后） | 改动性质 |
|------|--------------|---------|
| fonts.py | FontDecoder 在 ToUnicode 解码之外，解析 /FirstChar+/Widths（简单字体）与 /DescendantFonts /W+/DW（Type0），提供按原始编码字节与字号的精确宽度测量；无宽度表时测量返回 None | 扩展 |
| __init__.py | 构造 span 时注入可选 `width` 字段（精确渲染宽度）；判定日志不变 | 微扩 |
| layout.py | `estimated_end` 升级双轨（span 带精确宽度优先）；`_scan_gutter` suspect 分支回传嫌疑带区间（detect_layout 返回新增可选键 `suspect_gutter`）；新增 2 个常量（拆分最小间隙、空格量级上限），纳入 11 项常量同一口径 | 扩展 |
| segment.py | `_split_spanning_row` 拆分口径改为区域条件（仅依赖 g2）；拆分后直接按拆分点归左右栏；`_group_rows` 对「undetermined 且带嫌疑带」的页执行软分栏（复用同一拆分与组织逻辑）；`_needs_space` 增加「句号+大写」gap 量级判定 | 扩展 |
| tests/acceptance_checks.py | 片段命中检查、同栏顺序校验、连接对命中检查（分 glued/any 两种口径）、图表页识别 | 新增 |
| tests/fixtures/*.json | 人工确认片段清单、禁止跨栏连接对清单（独立数据） | 新增 |
| tests/real_pdf_acceptance.py | 素材目录三级解析（CLI > 环境变量 > 默认）+ 启动校验 + step3/step4 接入必要证据检查 | 扩展 |

配置项：拆分最小间隙 `SPLIT_MIN_GAP_PT = 2.0`（pt，防重叠误拆）、句号后空格量级上限 `SPACE_GAP_MAX_RATIO = 1.0`（×size）。取值依据：SAGE p8 栏内真实空格 2.4~7.1pt、跨栏间隙 ≥16.4pt、two_columns.pdf 跨栏 gap 36.4~89.7pt，2.0pt 与 1.0×size 均落在两类间隙的安全分隔带内。二者与既有 11 项常量同处 layout.py 模块级，非用户配置（Q6 口径），初值即设计值，校准记录追加注释。

### 2.1.3 实现设计文档

#### A. 含跨栏元素的双栏页行流组织（核心流程）

每页行流组织（`_group_rows` → `_two_column_rows` 改造）的判定与分支：

```plantuml
@startuml
start
:基线聚合得行序列（group_rows_by_baseline，不变）;
:detect_layout 判定;
if (mode == two_column?) then (是)
  :g = gutter[1]（g2，右栏左缘）;
elseif (mode == undetermined 且 reason == "cover"\n且带 suspect_gutter?) then (是)
  :g = suspect_gutter[1]（软分栏，统计口径不变）;
else (否)
  :单栏直拼（既有路径，逐字不变）;
  stop
endif
:逐行三分;
if (行右缘 ≤ g1 或行起点 ≥ g2?) then (整行单侧)
  :归对应栏（既有逻辑）;
elseif (行内存在估算右缘 > g2 的连续 span?) then (连续跨栏文本)
  :整行 band 独立成段\n（Figure 6/7 题注等，既有行为保持）;
else (混行)
  :扫描相邻 span 边界(prev_end, cur_x);
  if (存在边界满足 prev_end ≤ g2\n且 cur_x ≥ g2\n且 cur_x - prev_end ≥ SPLIT_MIN_GAP_PT?) then (是)
    :取满足条件的边界为拆分点\n(多个时取 cur_x 最小者);
    :拆分点前全部 span 归左栏\n拆分点后全部 span 归右栏;
  else (否)
    :整行 band 独立成段（灰区，spec 异常场景 3）;
  endif
endif
:band 按纵位置切区段，区段内先左后右（_assemble_flow 不变）;
stop
@enduml
```

分支触发条件与处理策略逐条对应 spec 异常场景：
- 「跨栏题注/图表覆盖间隙带」（场景 1）：题注行内必含估算右缘 > g2 的连续 span（题注横跨全页连续渲染），落入「连续跨栏文本」分支，整行 band；左右栏正文混行落入「混行」分支被正确拆分——**双栏组织不因跨栏元素存在而放弃**（REQ-01）。
- 「跨栏节标题干扰行首分布」（场景 2）：判定失败回退 undetermined；若 reason=cover 且带嫌疑带，走软分栏行流（不直拼）；统计仍记 undetermined，日志含判定原因（REQ-05 及其异常场景 2b）。
- 「串栏行拆分灰区」（场景 3）：混行无有效拆分边界（如间隙为负的重叠形态）→ 整行 band，禁止强行归单侧（REQ-04）。

**拆分点判定口径的决策理由**（相对备选方案的取舍）：
1. *备选一：收窄 gutter 判定*（把最小间隙带宽降到 16pt 使候选带贴合真实间隙）——被否决：改变 `detect_layout` 判定分布，五篇 68 页的 layout_stats 与全部版式测试预期连锁失效，回归面不可控；且 16pt 已低于既有 GUTTER_MIN_ABS_PT=18 的工程下限。
2. *备选二：降低 SPAN_GAP_COVER_RATIO*（0.60 → 0.25 使 18~27pt 的表观覆盖达标）——被否决：实测 Figure 6 题注内部最大空隙对 gutter 的 overlap 为 13.6pt，与正文混行 15~27pt 的区分度不足 2pt，任何全局阈值都无法同时满足「正文拆分」与「题注不拆」。
3. *选定：区域条件*（前文不越过 g2 + 后文起点 ≥ g2 + 间隙非负）——直接对「左栏尾 → 右栏首」的物理形态建模，不依赖 gutter 左缘精度（本页 g1 偏左 30pt 的误差被完全绕开）；对 SAGE p8 全部 67 行逐行验证：17 个串栏混行中正文混行全部正确拆分，12 个既有成功拆分行为不变，跨栏题注行全部保持 band。

#### B. 混行拆分守恒与状态

拆分只重组 span 的行归属，不修改 span 文本与顺序：左半行按原 span 序拼接、右半行同；band 整行保持。行流重组前后全页 span 总数、每个 span 文本逐字不变（REQ-06 文本守恒在拆分层面由构造保证；输出层面由验收的字符集合比对覆盖）。

#### C. 行内空格恢复的「句号+大写」三态

`_needs_space` 对 tail ∈ {,.;:!?} 的形态由「一律不插」改为按 gap 量级三态判定：

```plantuml
@startuml
start
:取 prev 精确/估算右缘与 cur.x 计算 gap;
if (gap > SPACE_GAP_MAX_RATIO × size?) then (是：跨栏/异常大间隙)
  :不插空格（保持 two_columns.pdf 基线直拼形态）;
  stop
elseif (head 为小写 alnum?) then (是)
  :既有「标点续小写」路径（不变）;
  stop
else (head 为大写字母)
  :插入空格（恢复栏内句读空格，scenes. To / work. Our）;
  stop
endif
@enduml
```

决策理由：实测数据（two_columns.pdf 跨栏 gap 36.4~89.7pt ≈ 3.6~9em；SAGE 栏内 gap 5.42/7.09pt ≤ 0.71em）表明两类形态在 1.0×size 处完全可分。该判定仅改变行内行为；`_join_rows` 行间拼接（simple_en.pdf 基线 `papers.A` 所在路径）不动。

#### D. 精确宽度双轨制

`estimated_end` 的求值顺序：span 带 `width` 字段 → x + width；否则 → x + 分档估算。Widths 来源按 PDF 字体规范：简单字体（TrueType/Type1）取 /FirstChar+/Widths 数组；Type0 取 /DescendantFonts[0] 的 /W 与缺省 /DW；数组缺项与越界码位回退分档估算。**fixture 实测无 Widths（Type1 仅 BaseFont+Encoding，CIDFontType2 仅 DW），全部回退估算，行为逐字不变**；SAGE 实测 7 个字体全部带完整 /Widths（Times 系度量）。

风险对策：若真实 PDF 存在 Widths 残缺（部分码位为 0 或缺项）导致精确宽度异常偏小，拆分区域条件的「间隙非负」下限与「前文不越过 g2」条件仍提供防线（宽度偏小只会使 prev_end 更小、gap 更大，不产生误拆；宽度偏大则触发「连续跨栏」判 band，保守安全）。

#### E. 验收执行流（REQ-07~REQ-10）

```plantuml
@startuml
actor "验收/开发人员" as tester
participant "验收脚本" as script
participant "检查器" as check
participant "解析组件" as parser
tester -> script: 运行（--papers-dir 或环境变量）
script -> script: 解析素材目录并校验（5 篇 PDF）
script -> parser: 逐篇 extract_pdf
parser --> script: 段落流 + layout_stats
script -> check: 传入输出与数据清单
check -> check: ①片段命中（含同栏顺序）
check -> check: ②连接对命中（glued/any 口径）
check -> check: ③图表页识别 + 重点页连接检查
check --> script: 命中明细（页/段定位）
script --> tester: 验收结论：必要证据（①②③）+ 辅助证据（长词/引用回查）
note right of tester
  清单数据（片段归属/连接对口径）
  须经人工对照 PDF 原文固化后方可
  作为通过依据（spec REQ-07/DFX 4.4.2）
end note
@enduml
```

## 2.2 接口设计

### 2.2.1 总体设计

接口分类：①解析内部函数（core/pdfread 内部，非跨模块契约）；②解析对外契约（extract_pdf / lines_to_paragraphs，稳定性=稳定，本次不变）；③验收侧接口（tests/ 内新增，稳定性=实验）。接口变更策略：**对外契约零变更，内部函数签名可调，新增能力一律追加可选字段/可选参数并带默认值**，保证既有 362 项测试与 7 fixture 基线在默认参数下逐字等价。

| 接口 | 类型 | 稳定性 | 变更方式 |
|------|------|--------|---------|
| `extract_pdf(data, filename, ...)` | 对外契约 | 稳定 | 不变（内部注入 span width） |
| `lines_to_paragraphs(spans, page, page_width)` | 对外契约 | 稳定 | 不变 |
| `detect_layout(spans, page_width)` | 对外契约 | 稳定 | 返回 dict 新增可选键 `suspect_gutter`（向后兼容） |
| `FontDecoder.measure(data, size)` | 内部新增 | 稳定 | 新增方法 |
| `estimated_end(span)` / `estimate_text_width` | 内部 | 稳定 | 双轨语义升级（无 width 字段行为不变） |
| `_split_spanning_row(row, g2)` | 内部 | 实验 | 签名与口径重构 |
| `check_confirmed_fragments` / `check_forbidden_joins` / `figure_table_pages` | 验收新增 | 实验 | 新增 |
| `real_pdf_acceptance.main` | 验收入口 | 实验 | 增加 argparse |

### 2.2.2 接口清单

**① `FontDecoder`（core/pdfread/fonts.py，扩展）**

- 签名：`FontDecoder(mapping, code_width, widths=None, first_char=0, default_width=0)`；`decoder.measure(data: bytes, size: float) -> float | None`
- 业务说明：measure 按原始编码字节逐码查宽度表求和（千分之一 em × size），无宽度表或码位越界返回 None。
- 前置条件：data 为该 decoder 所属字体的原始编码字节；size > 0。
- 后置条件：返回值为有限非负浮数或 None；decoder 无状态（可并发复用）。
- 异常映射：宽度数组含非数值项时按缺项处理（回退），不抛异常（G7 同源约束）。
- 调用场景：extract_pdf 构造 span 时对每 span 调用一次，结果存入 span["width"]（None 时省略键）。

**② `detect_layout` 返回结构（扩展键）**

- 返回：`{"mode": ..., "gutter": [x1,x2]|None, "reason": ..., "rows": n, "suspect_gutter": [x1,x2]|None}`（仅 reason="cover" 时携带嫌疑带区间，其余情形省略或 None）
- 业务说明：为软分栏提供几何依据；mode 统计口径不受影响（suspect 页仍计 undetermined）。
- 兼容性：既有消费方（__init__.py 统计、segment 判定）仅读取原有键，新增键无感知。

**③ `estimated_end(span)`（双轨）**

- 求值顺序：`span.get("width")`（有限正数）→ `x + width`；否则 → 既有分档估算。
- 约束：width 仅参与横向几何判定（拆分/空格/剖面），绝不进入输出文本（与 estimated_end 既有口径一致）。

**④ `_split_spanning_row(row, g2)`（重构）**

- 输入：基线聚合行（含 spans/x/end）、右栏左缘 g2、SPLIT_MIN_GAP_PT。
- 输出：`(left_spans, right_spans)` 二元组或 None（灰区，整行 band）。
- 判定：见 2.1.3A；多候选拆分点取 cur_x 最小者（最靠左的右栏起点，保证右半不吞左栏内容）。
- 守恒：返回的 span 序列是行内 span 前缀/后缀切片，数量与文本逐字守恒。

**⑤ `check_confirmed_fragments(paragraphs, fragments)`（tests/acceptance_checks.py，新增）**

- 签名：入参为指定论文的全部输出段落 dict 列表与片段清单（结构见 2.3.2）；出参 `{"hits": [...], "misses": [...], "order_violations": [...], "passed": bool}`。
- 业务说明：片段按规范化文本（断词连字符合并、空白折叠，复用 real_pdf_acceptance 既有 `_norm_for_match` 口径）在**指定页**段落中检索完整命中；同栏片段在输出全流中的首次命中位置必须随 id 顺序单调不减。
- 前置条件：清单片段已人工固化（confirmed_by/confirmed_at 非空）。
- 后置条件：misses/order_violations 逐条含 id 与 expected_text 预览；passed = 全命中且无顺序违例。

**⑥ `check_forbidden_joins(paragraphs, pairs)`（新增）**

- 签名：入参为输出段落与连接对清单（结构见 2.3.3）；出参 `{"hits": [{"pair_id", "page", "para", "text"}...], "passed": bool}`。
- 业务说明：对每对在其 page 的每个段落文本中检索 tail 与 head 的直接相连形态；`match_mode="glued"` 仅检零间隔（tail+head 首尾相接），`match_mode="any"` 检零间隔或单空格。大小写敏感。
- 后置条件：命中明细定位到页码与段号；passed = 命中数为 0。
- 异常映射：段落文本为空跳过；清单页码超出输出页范围记为数据错误（报告缺失，不抛异常）。

**⑦ `figure_table_pages(paragraphs)`（新增）**

- 签名：入参为输出段落；出参为页码集合。
- 业务说明：段落文本匹配题注模式（行首 `Figure \d+\.` / `Table \d+\.` / `Fig\. \d+\.`，大小写不敏感）的页记为图表页，供 REQ-10 重点检查与报告分组。

**⑧ `real_pdf_acceptance.main` CLI（扩展）**

- 签名：`python -m tests.real_pdf_acceptance [--papers-dir PATH]`；解析优先级 CLI > 环境变量 `PAPERS_DIR` > 默认目录（当前账号 Documents 下的素材路径常量）。
- 前置条件：目录存在且含 5 篇 PDF 与既有 TEST_DIR 派生结构。
- 异常映射：未传参且默认目录不存在 → 输出「素材目录缺失 + 两种传参方式示例」的明确提示，以非零状态退出（REQ-13）；目录存在但 PDF 数量 ≠ 5 → 启动即报错不执行部分验收。
- 后置条件：验收运行全程对素材目录只读（step9 哈希比对不变）。

## 2.3 数据模型

### 2.3.1 设计目标

1. 支撑 REQ-01~REQ-06 的分栏重组：行/span 层几何数据完整（x、估算右缘、精确宽度），重组不丢字符。
2. 支撑 REQ-07~REQ-10 的验收：片段与连接对为**独立可追加数据**（DFX 4.4.3），检查逻辑与数据解耦。
3. 兼容存量：span 与段落结构仅追加可选字段；回归基线快照字段不受影响（width 不进输出）。

### 2.3.2 模型实现

**span（内部流转对象，扩展）**：`{text, x, y, size, width?}`——width 为可选浮点（该 span 按字体 Widths 的精确渲染宽度，pt）。无宽度信息的字体省略该键。生命周期：content 提取后由 extract_pdf 注入，随行聚合/拆分/归栏流转，不进入任何输出结构。

**段落输出（不变）**：`{page, para, text, row_range, section_hint, lang}`——契约字段与语义均不动。

**人工确认片段清单（新增数据文件 tests/fixtures/sage_p8_fragments.json）**：

```json
{
  "paper_hint": "SAGE",
  "page": 8,
  "fragments": [
    {"id": "C1", "column": "left",  "expected_text": "...", "confirmed_by": "", "confirmed_at": ""},
    {"id": "C6", "column": "band",  "expected_text": "Figure 7. Examples and scaling curve on Mobile Manipulation.", "confirmed_by": "", "confirmed_at": ""}
  ]
}
```

字段约束对齐 spec 6.4（id 唯一、column ∈ {left,right,band}、expected_text ≥ 20 字符或完整句、confirmed_by/confirmed_at 记录人工核对方式与日期）。**归属以实测几何为初始值、人工对照 PDF 原文后固化**：实测修正建议 C1=left（y=165.412，x=92.58，左栏行内）、C2=right（y=165.540，右栏）、C3=left（y=141.525）、C4=right（y=141.652）、C5=right（右栏 run-in 节标题，与 C2 同行同段）；跨栏 band 片段从 Figure 7 / Table 5 题注行补充（如 C6）。固化前 confirmed_by 为空，检查器将该状态报告为「待人工确认」，不得作为通过依据。

**禁止跨栏连接对清单（新增数据文件 tests/fixtures/sage_p8_joins.json）**：

```json
{
  "paper_hint": "SAGE",
  "page": 8,
  "pairs": [
    {"id": "X1", "tail": "scenes.", "head": "To further demonstrate", "match_mode": "glued", "note": "左栏行内空格丢失形态（第 49 段实测串栏）"},
    {"id": "X2", "tail": "of our", "head": "Limitations and future work", "match_mode": "any", "note": "左栏行尾与右栏行首跨栏拼接"},
    {"id": "X5", "tail": "settings", "head": "as well as", "match_mode": "glued", "note": "右栏行内空格丢失形态（第 51 段实测粘词）"}
  ]
}
```

**match_mode 的决策依据**：spec 6.5 统一「零间隔或单空格」口径与 REQ-02b 的零间隔形态（`scenes.To`、`work.Our`、`settingsas well as`）存在内部冲突——实测证明 X1（`scenes.`→`To`，左栏同行相邻）、X3（`work.`→`Our`，右栏 run-in 标题与正文同行）、X5（`settings`→`as`，右栏同行相邻）的 tail/head 在 PDF 原文中是**同栏同行的正常相邻文本**，其错误形态仅为空格丢失；修复 2/3 恢复空格后正确输出为单空格相连，若按 any 口径判则正确输出必然命中（验收永假）。故引入 match_mode：X1/X3/X5 定 glued（与 REQ-02b 的零间隔禁止形态对齐），X2/X4 定 any（tail/head 原文中不相邻，任何直接相连都是串栏）。该字段是**数据口径修正而非检查逻辑变更**，符合 spec 6.4「清单须经人工核对后固化」的同源要求；清单追加新案例无需改检查器（DFX 4.4.3）。

**字体宽度模型（fonts.py 内部）**：简单字体 `{first_char: int, widths: [float]}`（码位 → 千分之一 em）；Type0 汇总 CID 宽度数组与缺省 DW。生命周期：随 FontDecoder 构建（font_cache 缓存，按字体 ref 复用），解析结束随对象回收。

**验收报告模型（real_pdf_acceptance report 增量键）**：`step3`/`step4` 增挂 `"necessary_evidence": {"fragments": {...}, "joins": {...}, "figure_pages": [...]}`；既有长词/引用回查字段保留但归类为辅助证据（REQ-09：结论仅引用必要证据字段）。

**关系与持久化**：span/段落为解析期内存对象（既有持久化走 repo 入库，不受本次影响）；两份 JSON 清单为版本库内静态数据（随测试固化管理，DFX 4.4.2 回归资产）；验收报告 JSON 输出至临时目录（既有行为）。