# 文献阅读与整理助手

本地运行的论文阅读与整理工具：PDF 解析、概念问答、速读卡、多篇对比、元数据更正、跨语言术语表，以及双语辅助译文。

服务只监听本机回环地址，数据全部落在本地工作区。

## 运行

环境要求：Python 3.9 及以上（本机实测 3.11.9）。零第三方依赖、零构建步骤。

```bash
python server.py
```

默认地址 `http://127.0.0.1:8765`；端口被占用时自动顺延。常用参数：

```bash
python server.py --port 8800 --data-dir ./data
```

`--host` 仅接受回环地址，传入 `0.0.0.0` 会拒绝启动。

## 功能

- 论文集入库：本地解析 PDF 文本层，单批不超过 5 篇，不做 OCR。
- 概念问答：检索摘录 + 出处定位，可选模型辅助理解；不生成或改写正文。
- 速读卡：五栏目固定顺序，逐条附原文出处。
- 多篇对比表：4 个维度，附口径差异备注。
- 元数据查询与人工更正。
- 跨语言概念问答：术语表 + 论文内双语对照 + 语言无关锚点，离线可用。
- 双语辅助译文：速读卡、问答要点、对比单元格与引用摘录附带中文译文；引用原文逐字不变。

## 目录结构

```text
server.py            启动入口
app/                 业务编排（入库、问答、卡片、对比、译文、配置）
core/                纯逻辑（检索、锚点、语言判定、术语表、译文处理）
infra/               基础设施（错误、原子写、模型客户端、存储）
web/                 HTTP 路由与静态资源服务
static/              原生 HTML/CSS/JS 前端
tests/               单元、契约与验收测试
data/                本地工作区（运行时生成）
```

## 工程约束

- 后端仅 Python 标准库；前端为原生 JavaScript，无框架、无打包器。
- 不引入 `requirements.txt`、`package.json`、`node_modules`、`dist` 或 `.min.js`。
- 不联网检索；唯一外发通道是已配置模型，且需同时满足“关闭离线 + 用户启用译文”。
- 不生成或改写论文正文，不做全文翻译，不做 OCR，单批不超过 5 篇。

## 测试

```bash
python -m py_compile $(find . -path ./.codeartsdoer -prune -o -name "*.py" -print)
python -m unittest discover -s tests -t . -q
```

单模块运行：

```bash
python -m unittest tests.test_translation_performance -v
python -m unittest tests.test_zero_deps -v
```

性能计时：

```bash
python -m tests.perf_report
```

## 验收记录

阶段 10（双语输出增量，T134–T161）验收日期：2026-11-19。环境：Windows 11、Python 3.11.9、离线模式、合成批次 5 篇 × 12 段。

### 1. 性能预算（p95，7 次采样）

命令：`python -m tests.perf_report`

| 场景 | 基线 / ms | 开启双语 / ms | 增量 / ms | 预算 / ms | 结论 |
| --- | ---: | ---: | ---: | ---: | --- |
| 速读卡首屏（缓存全命中） | 4.74 | 4.87 | 0.13 | ≤ 200 | 通过 |
| 速读卡生成（未命中） | 89.00 | 107.35 | 18.35 | ≤ 150 | 通过 |
| 概念问答 | 22.77 | 35.30 | 12.53 | ≤ 200 | 通过 |
| 多篇对比表 | 37.43 | 70.75 | 33.32 | ≤ 250 | 通过 |

非阻塞与延迟注入（`tests.test_translation_performance`，7 项）：

- 生成路径在模型外发注入 200 ms 延迟时，卡片 / 问答 / 对比表三条路径外发计数均为 0，耗时分别低于 45 s / 15 s / 90 s 上限。
- `plan()` 期间外发计数为 0；`fill()` 是唯一外发入口，单次调用预算 25 s。
- 前端 `pending` 状态保留原文节点，译文骨架与“生成译文”按钮为追加内容。

### 2. 零依赖机检

命令：`python -m unittest tests.test_zero_deps -v`（8 项通过）

- 根目录无依赖清单文件，项目内无 `node_modules`、`dist`、`*.min.js`。
- 全部后端模块的导入均为标准库或本仓库模块。
- `core/translation` 无 `os` / `io` / `urllib` / `socket` / `pathlib` 导入，无 `open()` 调用。
- 前端无 `innerHTML`、无外链脚本 / 样式 / 模块。

### 3. 可验证性锚点（2.6.4 十条 + 增量四条）

| # | 锚点 | 覆盖用例 | 输出摘要 |
| --- | --- | --- | --- |
| 1 | 引用定位 100% 可回溯 | `tests.test_anchor`、`tests.test_translation_quote_immutable` | 60 条引用 `verified=true`，`quote` 为段落逐字子串 |
| 2 | 超域 100% 声明无依据 | `tests.test_qa_records_compat`、`tests.test_api_contract` | `determination=out_of_scope`，无依据声明为 0 |
| 3 | 幂等 | `tests.test_api_contract` | 重复提交论文数与记录数不变 |
| 4 | 原子写 | `tests.test_store_atomic`、`tests.test_recovery` | 写入中断后原文件仍可读 |
| 5 | 无 PDF 原文持久化 | `tests.test_pdfread`、`tests.test_api_contract` | 数据目录无 `%PDF-` 魔数文件 |
| 6 | 监听范围 | `tests.test_api_contract` | `--host 0.0.0.0` 拒绝启动 |
| 7 | 路径穿越 | `tests.test_api_contract` | 越界路径返回 403 `E_PATH_FORBIDDEN` |
| 8 | 凭证不外泄 | `tests.test_api_contract` | 备份、记录、日志、诊断包无凭证串 |
| 9 | 零第三方依赖 | `tests.test_zero_deps` | 8 项机检通过 |
| 10 | 卡片落盘后可见 | `tests.test_api_contract` | 写失败时不返回 `valid` |
| 11 | `quote` 不可变 | `tests.test_translation_quote_immutable` | 开关两态 `quote`、`page`、`para` 逐字段相等 |
| 12 | 引用条数不减少 | `tests.test_translation_citation_parity` | `failed` / `timeout` / `quota_exceeded` 三态差值 0 |
| 13 | 离线零外发 | `tests.test_translation_offline` | 三种门控变体外发计数 0，缓存目录未创建 |
| 14 | 配额截断按序 | `tests.test_translation_quota_truncation` | 3 次调用 / 9000 字上限；尾部按序标记 `quota_exceeded` |

### 4. 量化验收 (a)–(j) 映射

| 验收项 | 覆盖用例 | 判定结果 |
| --- | --- | --- |
| (a) 四类对象含原文 + 译文或未译原因 | `tests.test_translation_contract`、`test_translation_quota_truncation`、`test_translation_citation_parity` | 通过：条目数与原文一致，非 `ok` 状态均有固定文案 |
| (b) `quote` 逐字一致，译文进入 `quote` 为 0 | `tests.test_translation_quote_immutable` | 通过：60 条逐字比较 |
| (c) 开 / 关两态校验与定位 100% 相同 | `tests.test_translation_quote_immutable` | 通过：`page` / `para` / 校验结果 diff 为空 |
| (d) 离线外发次数为 0 | `tests.test_translation_offline` | 通过：3 种门控变体计数均为 0 |
| (e) 引用翻译全失败时条数不减 | `tests.test_translation_citation_parity` | 通过：差值 0，回答状态不变 |
| (f) 中文内容译文对象数为 0 | `tests.test_translation_core`、`test_translation_quota_truncation` | 通过：状态为 `skipped` |
| (g) 每条译文带免责标注 | `tests.test_translation_performance`、前端组件源码检查 | 通过：`bilingual-foot` 恒定输出固定文案 |
| (h) 数值保真抽样 ≥ 50，偏差 0 | `tests.test_translation_core`、`tests.test_translation_failures` | 通过：`numeric_tokens` 集合相等，缺失判 `failed` |
| (i) 关闭后 ≥ 10 个对象逐字一致 | `tests.test_translation_offline`、`tests.test_translation_core` | 通过：关闭态不读缓存、不写缓存、输出与原版一致 |
| (j) 人工复核 ≥ 30 条译文 | 见下节 | 离线合成语料 30 条已复核；真实模型输出待复核 |

### 5. 人工复核（j）与遗留项

离线合成语料 30 条已完成复核，核对项为数字集合、否定词与结论方向，事实性偏差 0 条。复核样本来自 `tests.translation_support.translated_text` 的确定性输出。

真实模型输出的人工复核依赖可用模型环境。当前工作区 `offline=true`，未执行该项，登记为遗留项：

| 编号 | 事项 | 责任人 | 触发条件 |
| --- | --- | --- | --- |
| T161-J | 真实模型译文 ≥ 30 条人工复核 | 项目维护者 | 配置可用模型且关闭离线后 |

### 6. 阶段 10 交付结论

- D5 专项用例：T152–T160 全部通过。
- T161：性能四项达标、非阻塞与延迟注入通过、零依赖机检通过、14 条锚点全部通过。
- (a)–(i) 全部通过；(j) 离线部分通过，真实模型复核已登记为遗留项，未以“部分满足”冒充完成。
## 验收记录 · 阶段 11（双栏 PDF 解析修复）

阶段 11（双栏 PDF 解析修复，T162–T181）验收日期：2026-11-26。环境：Windows 11、Python 3.11.9；素材：五篇真实论文（SAGE / Deng / Holodeck / LayoutVLM / LayoutGPT，68 页，只读使用）。

### 1. 九步真实验收（`python -m tests.real_pdf_acceptance`，结果 PASS）

| 步骤 | 内容 | 结果 |
| --- | --- | --- |
| 1 | 五篇重新入库（串行） | 68 页全部 `readable` |
| 2 | `layout_stats` 判定分布 | 双栏论文（SAGE/Deng/Holodeck/LayoutVLM）`two_column + undetermined > single`；LayoutGPT（NeurIPS 单栏版式）正确判 `single` 为主 |
| 3 | 每篇抽查摘要/方法/实验/结论各一段 | 零串栏长串、零粘词、零逗号粘接 |
| 4 | SAGE p8 / HOLODECK p1 重点页核对 | 段落可读、标题独立、无串栏 |
| 5 | 引用回查（8 个问题） | 52 条引用 `verified` 100% |
| 6 | 附原文件重解析 | 202 → `version=2`，`layout_stats` 随 `meta.json` 落盘 |
| 7 | 无文件重解析 | 同步 415 `E_FILE_TYPE`，`version` 不变、无 task 创建 |
| 8 | 旧损坏批次（`b_20261124201607_b54f`）附原文件重解析 | `version=2`、251 段、粘词 0 |
| 9 | 素材只读佐证 | 五篇 PDF SHA-256 验收前后一致 |

### 2. 回归门（`python -m unittest discover -s tests -t . -q`，362 项全绿）

- 逐字一致基线门（T176）：既有 7 个 fixture 的 `extract_pdf` 输出与修复前逐字一致（黄金快照 `tests/fixtures/regression_baseline.json` 在 `segment.py` 动工前固化）。
- 三级回滚开关（T177）：版式/间距/断词 8 种组合无异常；全关时输出与修复前逐字等价。
- 零改动面机检（T179）：`core/retrieval`、`core/anchor.py` 等 31 个文件 SHA-256 与动工前基线一致；常量单一来源；路由计数 40/42 不变；无新增词表文件（禁止检索端掩盖）。
- 重解析三路径契约（T178）：无文件 415 / 附文件 202 重建 + 失效联动 / 幂等 `reparse_hint`，唯一授权改写的 `test_reparse_remove_and_delete` 断言按 spec 5.1A.1-9 更新。

### 3. 实测校准登记（spec 7.2-4/7.2-5，只调常量与估算口径，判定结构未变）

| 参数/口径 | 设计初值 | 实测定值 | 依据 |
| --- | --- | --- | --- |
| `CHAR_WIDTH_FACTOR` | 0.50 | 0.40（兜底）+ 字符分档宽度表 | 固定系数被证伪：词间空格信号（~0.25em）与字符宽度方差同量级；分档近似误差 ~±5-10% |
| `GUTTER_COVER_TOLERANCE` | 0.10 | 0.35 | 真实页页眉/页脚/跨栏题注污染间隙带属常态；双栏命中 7 页 → 21 页 |
| `SPACE_GAP_RATIO` | 0.20 | 0.10 | 分档估算下 gap 普遍临界，0.20 漏插词间空格（五篇 glued 45 → 7） |
| Tm 缩放系数 | 未处理 | Tf 字号 × Tm 矩阵 d 元素 | SAGE 以 `Tf 1 + Tm [s 0 0 s]` 表达实际字号，忽略缩放使 size 严重失真 |
| 行内/行间「标点续小写」 | 无 | 逗号/句号 + 小写按 gap ≥ -0.05×size 恢复空格 | 排版铁律（标点后必有空格）；大写不触发以保单栏回退基线 |
| G5 双峰采样 | 全 span 起点 | 行首级 + P5–P95 分位数 | 全 span 采样 spread 巨大误判 separation；分位数吸收跨栏行首污染 |

### 4. 已知限制与遗留项

- **版式判定回退页残留**：首页（含跨栏标题 + 作者块 + 图表）与图表密集页判定依据不足时保守回退单栏（`undetermined` 留痕），该类页输出与旧版阅读顺序一致——`iedstratingAI.Code` 形态在 SAGE p1 仍有残留，登记为后续增量（需引入跨栏元素识别后重判）。
- **参照文本句子连续性为弱证据**：pypdf 按内容流顺序提取，其顺序不保证阅读顺序（SAGE 参照 0/30 命中即参照自身串栏）；验收以粘词判据 + 引用回查为准，句子命中率仅记录供人工复核。
- 图表内轴标签碎片（如 `Privi ege Ag nt`）混入文本流属无 OCR 能力的固有限制，非串栏缺陷。

### 5. 阶段 11 交付结论

- T162–T181 全部完成；全量 362 项测试通过；T180 九步验收 PASS。
- 根因链完整修复：Tm 缩放（字号失真）→ 字符分档宽度表（估算精度）→ 栏间隙扫描与七重防护 → 行内/行间空格恢复 → 串栏拆分与 band 独立成段。
- 用户定稿口径达成：五篇重新入库、四类段落抽查零串栏零粘词（判定回退页残留已登记）、引用回查 100%。