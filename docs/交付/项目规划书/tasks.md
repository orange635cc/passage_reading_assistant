# 文献阅读与整理助手 · 编码任务清单

> 上游依据：`spec.md`（1146 行，需求与 EARS 验收条件）、`design.md`（1755 行，架构 / 接口 / 数据 / 交付结构）。
> 运行形态：`python server.py` 单进程本地服务（仅 127.0.0.1）+ 原生前端；后端只用 Python 标准库（`http.server`、`json`、`zlib`、`hashlib`、`zipfile`、`logging`、`urllib`、`unittest`），前端只用原生 HTML / CSS / ES Module。
> 交付红线：零第三方依赖、零构建、零包管理清单（无 `requirements.txt` / `pyproject.toml` / `package.json` / `node_modules/` / `dist/` / `*.min.js`）。
> 任务字段：`模块`（对应设计 M1–M9 与分层）、`依赖`（前置任务编号）、`交付`（文件路径）、`验收`（可判定标准）、`需求`（spec 章节条目）。
> 勾选规则：一个任务的全部验收项通过后方可勾选；测试类任务必须在对应实现完成后执行。

## 任务总览

| 阶段 | 名称 | 任务数 | 主要覆盖模块 | 关键产出 |
| --- | --- | --- | --- | --- |
| 0 | 工程基线与全局契约 | 4 | 全层公共 | 目录骨架、错误码、时间版本、结构化日志 |
| 1 | 基础设施层 `infra/` | 11 | M3、M9 基础 | 原子写、JSON/JSONL、容量、自愈、单写者、备份、模型客户端 |
| 2 | PDF 解析 `core/pdfread/` | 10 | M2 | 对象、xref、滤镜、页面树、内容流、字体、段落、文本层判定、编排入口 |
| 3 | 检索与引用 `core/` | 9 | M4/M5/M6 支撑 | 分词、索引、打分、摘录、阈值、栏目规则、引用收口、数值核验、命名 |
| 4 | 应用服务层 `app/` | 11 | M1 编排、M3–M7、M9 | 任务注册、批次、入库、问答、速读卡、对比表、元数据、工作区、配置 |
| 5 | 接入层 `web/` 与启动入口 | 7 | M1 | 响应包、安全校验、路由、静态托管、请求处理、HTTP 服务、启动自检 |
| 6 | 前端 `static/` | 23 | M8 | 单页骨架、三套 CSS、10 个 JS 模块、5 个组件、9 个视图 |
| 7 | 测试与验收 | 12 | 全系统 | fixtures、6 个单测文件、契约 / 安全 / 性能 / 降级 / 端到端验证 |
| 8 | 文档与交付评审 | 3 | 全系统 | README、零依赖机检、可验证性锚点评审 |
| 合计 | — | **90** | — | — |

**依赖主线与建议执行顺序**

`阶段 0 → 阶段 1 → 阶段 2 → 阶段 3 → 阶段 4 → 阶段 5 → 阶段 6 → 阶段 7 → 阶段 8`

1. 阶段 2（PDF 解析）与阶段 3（检索与引用）互不依赖，可并行开发；阶段 4 的入库与问答必须等两者完成。
2. 阶段 4 内部严格按 T35 → T36/T37 → T38 → T39 → T40/T41/T42 → T43/T44 → T45 推进，避免服务之间循环依赖。
3. 阶段 5 必须等阶段 4 的服务函数签名稳定后再绑定路由，避免协议反复变动。
4. 阶段 6 的视图可先按设计 2.2.2 的接口契约用假数据开发，阶段 5 完成后统一联调。
5. T76（fixtures）只依赖 T01，可提前到阶段 2 开始前执行，以便 T77–T79 边写边测。

---

## 阶段 0：工程基线与全局契约（4 项）

- [ ] **T01 建立交付目录骨架与包初始化**｜模块:交付基线｜依赖:—｜交付:`server.py`（占位入口）、`web/`、`app/`、`core/`、`core/pdfread/`、`core/retrieval/`、`infra/`、`infra/store/`、`static/`、`static/css/`、`static/js/`（含 `views/`、`components/`）、`tests/`、`tests/fixtures/` 及各级 `__init__.py`｜验收:目录与设计 2.4.1 完全一致；`python -c "import web, app, core, infra"` 在项目根目录通过；全仓库无 `requirements.txt` / `pyproject.toml` / `package.json` / `node_modules/` / `dist/`｜需求:1.5.2、4.6.3、4.6.4、4.6.11

- [ ] **T02 实现统一错误码与异常体系**｜模块:全层公共｜依赖:T01｜交付:`infra/errors.py`（`AppError(code, message, detail, retryable, http_status)`、错误码常量、HTTP 映射表、`to_payload()`）｜验收:设计 2.2.1 的 29 个错误码全部可查且各自带 HTTP 状态、简体中文文案、`retryable` 标记；`AppError("E_FILE_TYPE")` 序列化为 `{code,message,detail,retryable}`；未捕获异常统一转为 500 且不泄露堆栈给前端；错误码常量无重复｜需求:4.4.2、2.2.1

- [ ] **T03 实现时间、版本与静态资源版本计算**｜模块:全层公共｜依赖:T01｜交付:`infra/clock.py`（`now_iso()`、`VERSION="1.0.0"`、`static_version(static_dir)`、`elapsed_ms()`）｜验收:时间输出 ISO 8601 且精确到秒、带本机时区偏移；`static_version` 返回静态资源内容哈希前 8 位，目录内容不变时两次结果一致、任一文件变更后结果变化；`elapsed_ms` 用于请求耗时统计｜需求:4.4.6、4.4.7、6.8.6、2.2.1

- [ ] **T04 实现结构化日志与敏感字段脱敏**｜模块:全层公共｜依赖:T01、T02、T03｜交付:`infra/logger.py`（`setup_logger(data_dir, level)`、`request_logged(interface, code, elapsed)`、`redact(mapping)`、`log_exception()`）｜验收:控制台与 `data/logs/server.log` 双输出，`RotatingFileHandler` 单文件 5 MB × 10 份、合计 ≤50 MB；请求日志含时间 / 接口名 / 结果码 / 耗时，不含请求正文与段落文本；键名 `authorization` / `api_key` / `token` / `credential` 的值一律替换为 `***`；启动、关停、异常堆栈可记录；日志级别四值可切换｜需求:4.4.8、4.4.9、4.3.12、6.10

## 阶段 1：基础设施层 `infra/`（11 项）

- [ ] **T05 实现工作区初始化与目录骨架**｜模块:M3 工作区存储｜依赖:T01、T02、T04｜交付:`infra/store/__init__.py`（`init_workspace(data_dir)`）｜验收:首次调用创建 `workspace.json`（`workspace_id`、`format_version=1`、`created_at`、`limit_bytes=2 GB`）与 `config/`、`batches/`、`records/`、`logs/`、`quarantine/`、`imports/` 骨架；重复调用不覆盖既有数据；数据目录路径 >260 字符、不可创建、不可写时抛 `E_DIR_NOT_WRITABLE`；不写入系统目录或用户家目录根级｜需求:5.6.1-1、6.7.1、6.7.2、4.6.8

- [ ] **T06 实现路径规范化与沙箱**｜模块:M3 工作区存储｜依赖:T01、T02｜交付:`infra/store/paths.py`（`resolve_in(base, rel)`、`batch_dir()`、`paper_dir()`、`card_path()`、`table_path()`、`record_path()`）｜验收:`resolve_in(data_dir, "../config/model.json")`、绝对路径、盘符路径、含符号链接逃逸的路径均抛 `E_PATH_FORBIDDEN`；含空格与中文的合法路径正常返回绝对路径；批次的子目录名只用 `b_<时间戳>_<rand4>` 与 `P1`–`P5`，不使用主题名｜需求:4.3.3、4.5.2、6.6.1、6.6.7

- [ ] **T07 实现原子写入**｜模块:M3 工作区存储｜依赖:T02、T04｜交付:`infra/store/atomic.py`（`atomic_write_bytes(path, data)`、`commit_files(pairs)`）｜验收:同目录 `*.tmp` 写入 → `flush` + `os.fsync` → 旧文件转 `*.bak` → `os.replace` → 清理 `.bak`；注入 `os.replace` 抛 `PermissionError` 后原文件内容不变、无残留 `.tmp`；成功后无残留 `.bak`；跨卷写入抛 `E_WRITE_FAILED` 而非静默降级｜需求:4.2.8、4.2.9、4.2.10、6.7.6

- [ ] **T08 实现 JSON 读写、格式版本与读修复**｜模块:M3 工作区存储｜依赖:T07、T04｜交付:`infra/store/jsonio.py`（`read_json(rel, default)`、`write_json(rel, obj)`、`ensure_format_version()`）｜验收:正常读写往返对象完全一致；序列化用 `ensure_ascii=False`；每个落盘对象含 `format_version`；JSON 解析失败时原文件不被覆盖、移入 `quarantine/<ts>/` 并返回默认值 + 诊断标记，不抛未捕获异常；写入走 T07 原子路径｜需求:5.5.3-7、6.7.7、4.2.8

- [ ] **T09 实现 JSONL 分片追加与末行修复**｜模块:M3 工作区存储｜依赖:T07、T04｜交付:`infra/store/jsonl.py`（`append_line()`、`read_all()`、`read_shard()`、`repair_tail()`）｜验收:追加即 `flush` + `fsync`；末行无换行或解析失败时截断到最后一条完整行并记 `E_RECORD_TRUNCATED` 诊断，不丢完整记录；可按分片偏移读取，不加载全量文件；段落分片命名 `paragraphs-<n>.jsonl`，每片 ≤5 MB（约 10 页），单篇分片数 ≤30｜需求:4.2.8、6.1.17、6.1.18、4.1.12

- [ ] **T10 实现容量统计、阈值与入库前预检**｜模块:M3 工作区存储｜依赖:T06、T08｜交付:`infra/store/quota.py`（`usage()`、`by_batch()`、`disk_free()`、`level()`、`precheck(required_bytes)`、`LIMIT_BYTES=2 GB`）｜验收:遍历统计已用字节并缓存 30 秒；`level()` 返回 `normal` / `warn`（≥80%）/ `blocked`（≥95%）；`precheck` 在上限不足时抛 `E_STORAGE_QUOTA`、磁盘余量不足时抛 `E_DISK_FULL`，均含可用量与需求量；单批次 >300 MB 时阻断该批次后续写入；30 秒内重复调用不重复遍历目录｜需求:5.1.1-15、5.6.1-8、6.7.3、6.7.4、6.7.5

- [ ] **T11 实现启动自愈**｜模块:M3 工作区存储｜依赖:T08、T09、T10｜交付:`infra/store/recover.py`（`recover(data_dir)`）｜验收:启动时依次删除全部 `*.tmp` 与 `.staging/`、用 `.bak` 恢复缺失目标、把 `progress.json` 中 `parsing` 记录置为 `interrupted` 并清理未提交分片、截断 JSONL 半行、统计容量并置全局 `blocked`；五类故障分别构造后均被修复；连续执行两次结果一致（幂等）｜需求:4.2.7、4.2.8、5.1.1-14、6.7.11

- [ ] **T12 实现单写者串行队列**｜模块:M3 工作区存储｜依赖:T04、T11｜交付:`infra/writer.py`（`Writer.submit(fn, meta)`、`Writer.shutdown(timeout=5)`、`Writer.stats()`）｜验收:一次提交 3 个任务按提交顺序执行（并发计数恒为 1）；任务异常被捕获并置 `failed` + 错误码，不终止队列；`shutdown` 在 5 秒内完成排空，超时未开始任务标记 `interrupted`；解析、卡片 / 表格生成、备份、删除均只经该队列落盘｜需求:4.1.14、4.2.7、5.6.1-14、4.1.13

- [ ] **T13 实现工作区备份导出**｜模块:M3 工作区存储｜依赖:T08、T09、T10、T12｜交付:`infra/store/backup.py`（`export_zip(target_path, on_progress)`）｜验收:ZIP 内 `manifest.json` 含格式版本、导出时间、数据规模，另含 `batches/*`（含 batch/meta/index/paragraphs/cards/tables/records）与 `records/*`；全量扫描不含 `%PDF-` 魔数文件与模型凭证；压缩包 ≤1 GB；目标路径位于数据目录内部时抛 `E_PATH_FORBIDDEN`；写入用临时文件 + 原子替换，失败时原工作区不变｜需求:5.6.1-10、6.7.14、4.3.12

- [ ] **T14 实现工作区备份导入与整体回滚**｜模块:M3 工作区存储｜依赖:T13、T08、T12｜交付:`infra/store/backup.py`（`import_zip(source_path, strategy)`）｜验收:按 manifest 版本 → CRC → 逐文件结构校验 → 解压到 `imports/<ts>/` → `replace` 整体切换 / `merge` 按批次合并；版本不兼容、CRC 失败、缺必需文件、单文件结构异常任一发生即删除暂存区并抛 `E_BACKUP_INCOMPATIBLE`，现有批次数量与内容零改动；`merge` 遇批次 ID 冲突整体拒绝；导入后批次数、论文状态、卡片、表格、元数据、记录与导出时一致｜需求:5.6.1-11、4.2.11、4.5.12、6.7.15

- [ ] **T15 实现可选模型访问客户端**｜模块:M9 可选模型访问｜依赖:T02、T04｜交付:`infra/llm_client.py`（`test_connection(cfg)`、`complete(cfg, question, snippets)`、`OFFLINE` 门控、`redact_payload()`）｜验收:基于 `urllib.request` + `ssl`，连接超时 3 秒、总超时 15 秒；请求体仅含问题文本与命中片段且累计 ≤3000 字，不含文件名、本机路径、整篇文本、其他论文内容；离线开关开启时抛 `E_OFFLINE_BLOCKED` 且不发起任何网络调用；鉴权失败映射 `E_MODEL_UNAUTHORIZED`，超时 / 连接失败映射 `E_MODEL_UNAVAILABLE`；调用留痕只记时间、外发字数、结果状态，不记正文与凭证｜需求:5.2.1-16、4.3.5、4.3.11、4.3.12、5.6.1-4、6.9.6

## 阶段 2：PDF 解析 `core/pdfread/`（10 项）

- [ ] **T16 建立解析原因码与内部异常**｜模块:M2 PDF 解析｜依赖:T02｜交付:`core/pdfread/errors.py`（`PdfError(code, stage, detail)`、原因码常量）｜验收:覆盖文件类型、文件超限、页数超限、加密 / 不支持特性、结构解析失败、无文本层、文本不可读、结构自检失败八类原因码，且每个可映射到 T02 的统一错误码；异常携带失败阶段（容器 / 页面树 / 内容流 / 字体 / 段落 / 自检）；禁止用空字符串或空列表代替失败｜需求:5.1.1-7、4.4.2

- [ ] **T17 实现 PDF 对象词法与语法解析**｜模块:M2 PDF 解析｜依赖:T16｜交付:`core/pdfread/lexer.py`（`tokenize()`、`parse_object()`、`parse_indirect_object()`）｜验收:正确解析 dict、array、name、number、literal string（含转义与八进制）、hex string、`stream ... endstream`；`Length` 为间接引用时延迟解析；嵌套结构与注释可用；畸形 token 抛 `PARSE_FAILED` 并带字节偏移｜需求:5.1.1-7

- [ ] **T18 实现 xref、对象流与偏移修复**｜模块:M2 PDF 解析｜依赖:T17｜交付:`core/pdfread/xref.py`（`find_startxref()`、`load_xref()`、`expand_objstm()`、`repair_offsets()`）｜验收:经典 xref 表与 xref 流（`/W`、`/Index`、`/Prev` 链）两类样本均可定位对象；`/ObjStm` 内对象可展开；偏移错误时回退全文扫描并重建映射；检测到 `/Encrypt` 时立即抛 `PARSE_UNSUPPORTED`；`/XFA` 同样拒绝｜需求:5.1.1-7、5.1.1-3

- [ ] **T19 实现流滤镜解码**｜模块:M2 PDF 解析｜依赖:T16、T17｜交付:`core/pdfread/filters.py`（`decode_stream()`、`flate`、`ascii85`、`runlength`、`lzw`、滤镜链）｜验收:Flate 先按 zlib 头解码、失败回退 raw deflate（-15）、末尾残缺容错；ASCII85 / RunLength / LZW 为自实现且用构造样本验证正确；单流解压输出上限 32 MB、累计上限 512 MB，超限抛 `PARSE_FAILED`（内容过大）；`DCTDecode` 图像流跳过不参与文本｜需求:5.1.1-7、4.1.12

- [ ] **T20 实现页面树遍历与页数校验**｜模块:M2 PDF 解析｜依赖:T17、T18｜交付:`core/pdfread/pages.py`（`iter_pages()`、`page_count()`、`resolve_resources()`）｜验收:按 `/Root`→`/Pages`→`/Kids` 深度优先得到正确页序；`/Resources` 沿父节点继承；`/Count` 与实际不一致时以遍历结果为准；页数为 0 或 >300 抛 `PAGE_LIMIT`；返回每页尺寸与内容流引用｜需求:5.1.1-4、6.1.7

- [ ] **T21 实现内容流文本指令解析**｜模块:M2 PDF 解析｜依赖:T17、T19、T20｜交付:`core/pdfread/content.py`（`tokenize_content()`、`iter_text_spans()`）｜验收:支持 `BT/ET`、`Tj`、`TJ`、`'`、`"`、`Td`、`TD`、`Tm`、`T*`、`Tf`；输出 `(text_bytes, x, y, font, size)` 行片段；TJ 数组按字距拼接；多栏样本按 y 降序、同 y 按 x 升序排列；`Do` 图像不产生文本｜需求:5.1.1-6、5.1.1-8

- [ ] **T22 实现字体映射与 CMap 解析**｜模块:M2 PDF 解析｜依赖:T17、T21｜交付:`core/pdfread/fonts.py`（`parse_tounicode()`、`decode_bytes()`、字体级缓存）｜验收:`ToUnicode` 的 `bfchar` / `bfrange` 正确映射到 Unicode；无 CMap 时按 `WinAnsiEncoding` 与 `Differences` 回退；`Identity-H` + CID 字体可识别并交由 T24 判定乱码；同一字体在文档内只解析一次（缓存命中）；映射失败的字符统一记为 U+FFFD 以便统计｜需求:5.1.1-7、1.2.4、R2

- [ ] **T23 实现行聚合与段落切分**｜模块:M2 PDF 解析｜依赖:T21、T22｜交付:`core/pdfread/segment.py`（`lines_to_paragraphs()`、`normalize_ligatures()`、`join_hyphenation()`、`split_long_paragraph()`）｜验收:按行距突变、首行缩进、字号变化、句末标点聚合段落；`ﬁ` / `ﬂ` 等连字归一；行尾 `-` 且下一行小写开头时合并；中文换行不误判段末；段落文本 >2000 字按句界切分且段号连续；输出 `(page, para, text, row_range, section_hint)`，每页至少 1 段｜需求:5.1.1-8、6.1.17

- [ ] **T24 实现文本层判定与乱码率检测**｜模块:M2 PDF 解析｜依赖:T23｜交付:`core/pdfread/textcheck.py`（`printable_ratio()`、`garbled_ratio()`、`has_text_layer()`）｜验收:抽样页可打印字符占比低于阈值且段落数低于下限时判 `NO_TEXT_LAYER`（扫描件）；U+FFFD、私用区、控制符占比 >30% 时判 `TEXT_UNREADABLE`；正常中英文样本通过；判定结果与原因码同时返回，供论文状态与界面提示使用｜需求:5.1.1-5、5.1.1-7、R2、R3

- [ ] **T25 实现 PDF 解析编排入口**｜模块:M2 PDF 解析｜依赖:T17–T24｜交付:`core/pdfread/__init__.py`（`extract_pdf(data, filename, progress_cb, deadline)`）｜验收:按「魔数 + %%EOF 校验 → 加密 / XFA → 页数 → 逐页解压 / 抽取 / 切分 → 文本层判定 → 结构自检」执行；返回 `{page_count, language, printable_ratio, paragraphs[], per_page[], failure:null}`；失败必返回原因码而非空结果；每 10 页触发一次进度回调；300 页样本处理时内存不随页数线性累积；全流程不向磁盘写入原始 PDF 字节｜需求:5.1.1-3、5.1.1-4、5.1.1-5、5.1.1-6、5.1.1-7、5.1.1-8、5.1.1-18

## 阶段 3：检索与引用能力 `core/`（9 项）

- [ ] **T26 实现中英文分词与规约**｜模块:M4 检索与问答｜依赖:T01｜交付:`core/retrieval/tokenize.py`（`terms(text)`、中文 bigram、英文小写与轻量词干、数字 / 百分号保留、停用词表）｜验收:"检索增强生成" 生成连续 bigram 集合且保留单字边界；"Retrieval-Augmented" 归一为同一词项；停用词被剔除；数字、百分比、英文缩写保留；空串与纯标点返回空列表；同一输入结果确定可复现｜需求:5.2.1-2、1.1.3、R4

- [ ] **T27 实现段落级倒排索引与 IDF 表**｜模块:M4 检索与问答｜依赖:T26、T08｜交付:`core/retrieval/index.py`（`build_index(paragraphs)`、`search(terms)`、`to_dict()`、`from_dict()`、`IndexCache`）｜验收:索引结构为 `{term: [(page, para, tf)]}` + IDF 表，可按 `batch/paper/version` 缓存；序列化往返后检索结果一致；1000 段落构建 <1 秒；单篇索引 ≤20 MB、缓存总量 ≤128 MB、最多 6 篇（LRU 淘汰）；空索引检索返回空列表不报错｜需求:5.2.1-2、4.1.8、4.1.12

- [ ] **T28 实现可解释打分模型**｜模块:M4 检索与问答｜依赖:T27｜交付:`core/retrieval/rank.py`（`rank(paragraphs, terms, context)`、因子明细）｜验收:BM25 参数 `k1=1.2`、`b=0.75`；位置加权标题 1.35 / 摘要 1.20 / 引言与结论 1.15 / 正文 1.00；问题含栏目词时对应栏目段落 +0.15；两词同段相距 ≤40 字时 +0.10；返回每条候选的总分与各因子值，便于解释与调参；罕见词得分严格高于虚词｜需求:5.2.1-2、设计 2.1.3.3

- [ ] **T29 实现句界对齐摘录截取**｜模块:M4 检索与问答｜依赖:T26｜交付:`core/retrieval/excerpt.py`（`clip(paragraph, term, max_chars=200)`、`count_quotes()`）｜验收:摘录必为段落文本的连续子串；长度 ≤200 字；以命中词为中心取窗口并向句末标点对齐（中文 `。！？；`、英文 `. ! ?`）；无命中词时取段首；可统计多段摘录累计字数以校验 ≤800｜需求:5.2.1-10、4.3.6、6.4.4

- [ ] **T30 集中定义检索阈值与配额常量**｜模块:M4 检索与问答｜依赖:T28｜交付:`core/retrieval/thresholds.py`（问答相对阈值 0.28、各栏目阈值、每论文 top-N、`max_quotes` 上限 10、累计摘录 800 字、引用上限 20 条）｜验收:所有阈值集中定义、单点可调；`is_hit(top_score, coverage, context)` 对低于阈值或无命中返回 `False`；常量被问答与卡片 / 对比服务共同引用，不存在第二处硬编码｜需求:5.2.1-3、6.4.6、设计 2.1.2

- [ ] **T31 实现五栏目与四维度归类规则表**｜模块:M5 速读卡 / M6 对比表｜依赖:T01｜交付:`core/columns.py`（`COLUMN_RULES`、`score_column()`、`assign_sections()`、`dimension_terms()`）｜验收:覆盖研究问题 / 方法 / 数据 / 主要结论 / 局限五栏目与指标维度，每项含中英文章节标题模式、领域词汇、位置先验；同一段落只归属一个栏目（按最高分唯一分配）；局限只允许取自自述局限 / 讨论段落，不由方法缺陷推导；规则表可单测逐项命中｜需求:5.3.1-1、5.3.1-8、5.3.1-9、5.4.1-2、5.4.1-4、5.4.1-5

- [ ] **T32 实现引用定位唯一收口校验**｜模块:M4 检索与问答｜依赖:T09、T29｜交付:`core/anchor.py`（`verify(anchor, context)`、`verify_all(anchors, context)`、`normalize_quote()`）｜验收:四项校验缺一不可——论文存在且可提问、`1 ≤ page ≤ total_pages`、该页存在 `para`、摘录为段落文本连续子串（归一化空白后比较）；超 200 字先按句界截断再校验；返回有效引用与剔除清单；全部剔除时返回空列表并由调用方降级为无依据；系统内任何输出引用必须经此函数｜需求:4.2.3、6.4.4、6.4.5、6.4.7

- [ ] **T33 实现数值字面值核验**｜模块:M4 检索与问答｜依赖:T32｜交付:`core/quotecheck.py`（`verify_numbers(claim, paragraph_text)`、`strip_unverified_numbers()`）｜验收:断言中的数值（含小数与百分号）必须在对应用段落文本中找到字面值；找不到时返回违规数值列表并可替换为"论文未明确说明"；多个数值逐个核验；无数字的断言直接通过；核验通过的断言保持原文不变｜需求:5.2.1-13

- [ ] **T34 实现标识生成与引用格式化**｜模块:M4/M5/M6 公共｜依赖:T02、T03｜交付:`core/naming.py`（`batch_id()`、`paper_id()`、`card_id()`、`table_id()`、`task_id()`、`record_id()`、`anchor_label(paper_id, page, para)`）｜验收:批次 ID 形如 `b_<YYYYmmddHHMMSS>_<rand4>` 且全局唯一；论文 ID 为 `P1`–`P5`；卡片 / 表格 / 任务 / 记录 ID 前缀分别为 `c_` / `t_` / `k_` / `q_`；`anchor_label` 唯一产出 `"P1 · 第 3 页 · 第 2 段"`，全仓库无第二处拼接该格式｜需求:4.5.9、6.4.8、6.6.1、2.2.1

## 阶段 4：应用服务层 `app/`（11 项）

- [ ] **T35 实现任务注册表、进度与幂等键缓存**｜模块:M1 编排｜依赖:T03、T08、T12｜交付:`app/tasks.py`（`create_task()`、`update_progress()`、`set_result()`、`get_task()`、`IdempotencyCache`）｜验收:任务记录含任务标识、类型、论文标识、开始 / 结束时间、状态、失败原因码、重试次数；进度回写节流 ≤1 次/秒；同一 `Idempotency-Key` 24 小时内重复提交返回首次结果并置 `replayed=true`，不重复执行；过期条目自动清理；并发创建不冲突｜需求:4.2.14、4.4.1、5.1.1-14、6.7.10

- [ ] **T36 实现批次生命周期服务**｜模块:M1 / M3｜依赖:T35、T05、T10｜交付:`app/batch_service.py`（`create_batch()`、`list_batches()`、`get_batch()`、`delete_batch()`）｜验收:主题去空白后长度 1–50，否则抛 `E_BATCH_LIMIT`；创建时做容量前置校验并写 `batch.json`（`status=creating`）与子目录骨架；详情返回每篇论文标识、标题、状态、进度、失败原因；删除必须带 `confirm`，缺省抛 `E_CONFIRM_REQUIRED`，删除后目录不存在、关联记录清理、其他批次零影响；存在 ≥1 篇可提问论文时状态为 `ready`｜需求:5.1.1-2、5.1.1-13、5.6.1-9、6.6、4.3.13

- [ ] **T37 实现运行配置与模型配置服务**｜模块:M9 / M1｜依赖:T08、T15、T35｜交付:`app/config_service.py`（`get_settings()`、`update_settings()`、`get_model_config()`、`save_model_config()`、`delete_model_config()`、`test_model()`、`build_diagnostics()`）｜验收:`service.json` 默认 `offline=true`、`mode=retrieval`；关闭离线开关必须带 `confirm` 并在 `notice` 回传可能外发的数据类型与范围；模型配置接口只返回 `has_credential` 与掩码串，永不回显凭证；离线开启时测试连接直接抛 `E_OFFLINE_BLOCKED` 且无网络请求；删除配置后地址、凭证、最近结果同时清除且模式回落 `retrieval`；诊断包仅含版本、错误码、时间、数据规模｜需求:5.6.1-4、5.6.1-5、5.6.1-6、5.6.1-13、4.3.12、6.9

- [ ] **T38 实现论文入库编排**｜模块:M1 / M2 / M3｜依赖:T36、T25、T10、T11、T12、T35、T43｜交付:`app/ingest_service.py`（`ingest(bid, data, filename, progress_cb)`）｜验收:扩展名 + `%PDF-` 魔数双校验；单文件 >50 MB 抛 `E_FILE_SIZE`；计算 sha256 并在批内去重（`duplicated=true`、复用原 `paper_id`、不新增）；批内第 6 篇抛 `E_BATCH_LIMIT`；解析前做容量与磁盘余量预检；创建 `parsing` 记录并写 `progress.json`；每 10 页更新进度；失败自动重试 1 次后置 `failed` + 原因码；产物经 `.staging/` 提交，提交顺序为段落分片 → `index.json` → `meta.json` → `batch.json`（最后），全部成功才置 `readable`；数据目录内不出现完整 PDF 副本｜需求:5.1.1-1、5.1.1-3、5.1.1-4、5.1.1-5、5.1.1-6、5.1.1-7、5.1.1-8、5.1.1-9、5.1.1-10、5.1.1-15、5.1.1-16、5.1.1-18

- [ ] **T39 实现中断恢复与重新解析联动**｜模块:M1 / M3｜依赖:T38、T11｜交付:`app/ingest_service.py`（`reparse()`、`resume_interrupted()`）、`app/batch_service.py`（失效联动）｜验收:服务重启后 `parsing` 记录变 `interrupted` 且中间产物清理；重解析异步执行、`paper.version += 1`、旧分片清理；重解析 / 移除论文后该论文卡片置 `invalidated`、含该论文的对比表置 `invalidated`，并删除对应数据文件；中断任务可一键重试且复用幂等键；自动重试总次数不超过 1 次｜需求:4.2.2、4.2.7、5.1.1-12、5.1.1-14、4.5.8、6.7.11、6.7.12

- [ ] **T40 实现概念问答服务**｜模块:M4｜依赖:T27、T28、T29、T30、T31、T32、T33、T35、T37、T36｜交付:`app/qa_service.py`（`ask()`、`get_passage()`、`list_qa_records()`）｜验收:问题去空白后 1–500 字，否则 `E_QA_INPUT`；识别"写正文 / 续写 / 全文翻译 / 润色改写"意图即抛 `E_OUT_OF_SCOPE`；提问域 = 指定论文 ∩ `readable`，指定论文不可提问时抛 `E_PAPER_NOT_READY` 且不改用其他论文；未指定时按论文分组输出并在开头列出覆盖论文；分数低于阈值或无命中返回 200 + `determination=out_of_scope` + 检索范围；摘录逐字、单条 ≤200 字、累计 ≤800 字、引用 ≤20 条且全部经 T32 校验；`mode` 与 `notice` 标明检索摘录 / 辅助理解及降级；离线或未配置模型时不发起网络请求；每次问答写入 `QARecord`（问题、提问域、引用列表、判定、模式、时间、外发字数）；`get_passage` 按 `(paper, page, para)` 返回原文与统一 label｜需求:5.2.1-1 至 5.2.1-18、5.2.3、6.4、6.5

- [ ] **T41 实现速读卡生成服务**｜模块:M5｜依赖:T31、T27、T28、T29、T32、T33、T35、T36｜交付:`app/card_service.py`（`generate_card()`、`get_card()`、`export_card()`）｜验收:五栏目固定顺序且不可增删改名；每栏目 1–10 条，条目 ≤300 字、摘录 ≤200 字、每条至少 1 个有效引用；同一段落不跨栏目重复使用；无依据或低于栏目阈值时条目为固定"论文未明确说明"且不跨栏目填充；卡片头部含论文标识与标题 / 作者 / 年份 / 出版物，缺失写"未识别"；重新生成时旧卡置 `superseded`、同篇 `valid` 恒 ≤1、历史 ≤5 个；写入成功后才返回完成，写失败返回 `E_WRITE_FAILED` 并保留临时结果供导出；导出文件含五栏目、出处与元数据｜需求:5.3.1-1 至 5.3.1-16、6.2、5.3.3

- [ ] **T42 实现多篇对比表生成服务**｜模块:M6｜依赖:T31、T27、T28、T29、T32、T33、T35、T36｜交付:`app/compare_service.py`（`generate_table()`、`get_table()`、`export_table()`）｜验收:参与论文 2–5 篇、同批次、全部 `readable`、无重复，否则抛 `E_BATCH_LIMIT` / `E_PAPER_NOT_READY`；逐篇串行、逐维度检索，任一论文不可用即整表拒绝且不输出半成品；矩阵固定 4 行（方法 / 数据集 / 指标 / 结论）× N 列；单元格内容只取自该列论文，缺失写"论文未提及"；某维度全部缺失时保留该行并统一标注；口径差异检测覆盖单位 / 报告方式 / 规模差异 >10 倍 / 中英术语不一致，备注 ≤500 字并标注涉及论文；原子写入 `tables/<id>.json`，参与论文版本变化后置 `invalidated`；重复查看内容与出处完全一致；导出含四维度、出处与口径备注｜需求:5.4.1-1 至 5.4.1-16、6.3、5.4.3

- [ ] **T43 实现元数据自动识别与冲突检测**｜模块:M7｜依赖:T25、T36、T08｜交付:`app/meta_service.py`（`extract_metadata()`、`detect_conflicts()`）｜验收:从首页文本提取标题、作者（保持原署名顺序）、年份、出版物；年份限定 1900–当前年份的四位数字，越界或不可识别写"未识别"；DOI 仅在原文出现时保留，禁止生成；首页值与文件属性值不一致时并列返回 `conflicts[]` 且 `needs_confirm=true`，不自动择优；来源标注 `auto_homepage` / `auto_fileprop`；对未识别字段禁止用文件名或常识补全；筛选执行期间不发起任何网络请求｜需求:5.5.1-1、5.5.1-2、5.5.1-4、5.5.1-5、5.5.1-6、5.5.1-12、5.5.1-13

- [ ] **T44 实现元数据查询、补充与变更留痕**｜模块:M7｜依赖:T43、T08、T36｜交付:`app/meta_service.py`（`query_metadata()`、`update_metadata()`）｜验收:支持 `q`（标题子串、大小写不敏感）、`author`、`year`（精确）、`venue`、`status` 组合筛选（AND），空条件返回全量，分页 `limit/offset`；清单含论文标识、状态、元数据、各字段来源、冲突与疑似同名提示（不合并）；PATCH 字段白名单校验，年份非四位或越界、作者 >100 字、出版物 >200 字抛 `E_FIELD_INVALID`；用户值来源为 `user` 且优先级最高；每次修改记录前后值、时间、来源；批内内存筛选，不在浏览器维护全量副本｜需求:5.5.1-3、5.5.1-7、5.5.1-8、5.5.1-9、5.5.1-10、5.5.1-14、5.5.3-3、5.5.3-4

- [ ] **T45 实现工作区容量、清理与备份编排**｜模块:M3 / M1｜依赖:T05、T10、T13、T14、T35、T36｜交付:`app/workspace_service.py`（`storage_snapshot()`、`cleanup_batch()`、`delete_records()`、`export_backup()`、`import_backup()`）｜验收:`storage` 返回已用 / 上限 / 占比 / level、按批次明细、日志与隔离区占用（缓存 30 秒）；≥80% 返回预警、≥95% 返回阻断标记；清理批次需 `confirm`，删除该批次全部数据与记录且其他批次不变；记录可按类型与时间范围删除并需 `confirm`；导出 / 导入返回 `202 + task_id`，任务完成后可查结果；导入失败时现有数据零改动；备份导出目标不得位于数据目录内｜需求:5.6.1-8、5.6.1-9、5.6.1-10、5.6.1-11、5.6.1-12、6.7.16、4.3.13

## 阶段 5：接入层 `web/` 与启动入口（7 项）

- [ ] **T46 实现统一响应包与安全响应头**｜模块:M1 接入层｜依赖:T02、T03｜交付:`web/response.py`（`send_ok()`、`send_error()`、`send_bytes()`、`send_no_content()`、安全头常量）｜验收:成功包为 `{"ok":true,"data":…,"meta":{"request_id","elapsed_ms"}}`，失败包为 `{"ok":false,"error":{"code","message","detail","retryable"}}`；HTTP 状态码只使用 200/202/204/400/403/404/409/413/415/422/428/500/503；所有响应带 `X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`；接口用 `Cache-Control: no-store`、静态用 `max-age=300`；JSON 以 UTF-8 输出中文不转义；始终写入 `Content-Length`｜需求:2.2.1、4.3、4.4.6、1.2.1

- [ ] **T47 实现同源校验、请求限额与危险操作确认**｜模块:M1 接入层｜依赖:T46、T06｜交付:`web/security.py`（`check_host()`、`check_origin()`、`read_body()`、`require_confirm()`、`read_idempotency_key()`）｜验收:Host 必须命中 `127.0.0.1:<port>` 或 `localhost:<port>`，否则 403 `E_ORIGIN_REJECTED`；写操作要求 Origin 同源（缺失时以 `Sec-Fetch-Site` + 自定义头兜底）；JSON 请求体 >1 MB、上传 >52 MB 时立即 413 `E_REQUEST_TOO_LARGE` 并断开，不读取剩余字节；缺 `confirm:true` 的危险操作返回 428 `E_CONFIRM_REQUIRED`；跨源与异常 Host 均记安全日志｜需求:4.3.1、4.3.2、4.3.13、4.6.5、设计 1.2.1

- [ ] **T48 实现路由表与路径参数解析**｜模块:M1 接入层｜依赖:T46｜交付:`web/router.py`（`Router.add()`、`Router.match()`、路径模板参数提取）｜验收:支持 `/api/v1/batches/{bid}/papers/{pid}/card` 形式模板；同名参数正确提取并做类型校验；未匹配返回 404 `E_NOT_FOUND`；方法不匹配返回 405；路由表可枚举（供契约测试核对 32 个接口）；重复注册同一路径抛配置异常｜需求:2.2.2

- [ ] **T49 实现静态资源托管与路径沙箱**｜模块:M1 接入层｜依赖:T46、T06｜交付:`web/static_server.py`（`serve(path, headers)`、MIME 白名单、ETag / If-None-Match）｜验收:规范化后路径必须落在 `static/` 前缀内，`GET /../config/model.json`、编码穿越、绝对路径均返回 403 `E_PATH_FORBIDDEN`；扩展名白名单为 html/css/js/svg/png/ico，其他返回 404；禁止目录列表；`GET /` 返回 `index.html`；单文件 ≤5 MB，超出拒绝；ETag 命中返回 304；静态响应 ≤200 ms（p95）｜需求:4.3.3、4.1.3、4.1.4、1.5.4、设计 1.2.1

- [ ] **T50 实现请求处理器与 32 个接口绑定**｜模块:M1 接入层｜依赖:T46–T49、T35–T45｜交付:`web/handler.py`（`ApiHandler`，`do_GET/do_POST/do_PUT/do_PATCH/do_DELETE`，路由注册表）｜验收:32 个接口全部可达并绑定到对应服务函数（健康、批次 CRUD、论文入库 / 详情 / 移除 / 重解析、任务、问答与记录、卡片与导出、对比与导出、元数据查询与更正、passage、存储、备份导出 / 导入、设置与模型配置 / 测试、诊断）；`protocol_version="HTTP/1.1"` 且响应必带 `Content-Length`；业务异常统一映射为 JSON 错误体；请求日志含接口名、结果码、耗时，不含正文；未知路径 404、超大请求 413｜需求:2.2.2、4.4.8、1.2.1

- [ ] **T51 实现 HTTP 服务、端口顺延与关停**｜模块:M1 接入层｜依赖:T50、T04、T12、T05｜交付:`web/server.py`（`AppServer(ThreadingHTTPServer)`、`bind_with_fallback()`、`shutdown_gracefully()`）｜验收:仅绑定回环地址；`daemon_threads=True` 且并发处理线程上限 16；默认端口被占用时按 +1 顺延最多 20 次并输出实际端口，显式端口被占用时抛 `E_PORT_IN_USE` 且不静默改用；关停顺序为停止接收新请求 → 队列排空（≤5 秒）→ 关闭日志 → 释放端口；关停后无残留线程与端口占用；未开始任务标记 `interrupted`｜需求:5.6.1-2、4.2.15、4.1.1、4.6.10、6.8.1、6.8.2

- [ ] **T52 实现启动入口与启动自检**｜模块:M1 接入层｜依赖:T51、T05、T11、T15、T02｜交付:`server.py`（参数解析、启动序列、信号处理）｜验收:支持 `--host`（默认 127.0.0.1）、`--port`（默认 8765）、`--data-dir`（默认 `./data`）、`--log-level`；依次校验 Python ≥3.9 → 监听地址为回环 → 数据目录可建可写 → 端口可用 → 执行启动自愈 → 输出访问地址；`--host 0.0.0.0` 拒绝启动并说明"仅支持本机访问"；Python 版本不足、目录不可写、端口占用均输出中文原因与处置建议并以非零码退出；成功输出 `http://127.0.0.1:<实际端口>`、数据目录、版本；启动到可接受请求 ≤3 秒；SIGINT / SIGTERM 干净退出｜需求:5.6.1-1、5.6.1-2、5.6.1-3、5.6.1-14、4.2.15、4.5.7、4.6.7、4.6.8、4.6.10

## 阶段 6：前端 `static/`（23 项）

- [ ] **T53 搭建单页骨架与资源声明**｜模块:M8 前端界面｜依赖:T01｜交付:`static/index.html`、`static/favicon.svg`｜验收:含顶栏状态区、侧栏导航、主内容区三个容器；`<html lang="zh-CN">`；仅以相对路径引用 `css/*.css` 与 `js/main.js`（`type="module"`）；无 `http://` / `https://` 外链资源、无内联事件属性；首屏资源合计 ≤200 KB｜需求:1.5.2-2、4.6.2、4.1.3

- [ ] **T54 实现基础样式与设计变量**｜模块:M8 前端界面｜依赖:T53｜交付:`static/css/base.css`｜验收:定义颜色 / 间距 / 字号 / 圆角 CSS 变量并复用；重置与中文字体栈（系统字体，不外链字体）；无预处理器语法、无 `@import` 外部资源；正文可读性满足 1280 与 1024 两种宽度｜需求:4.6.2、4.5.11

- [ ] **T55 实现三区布局与响应式规则**｜模块:M8 前端界面｜依赖:T54｜交付:`static/css/layout.css`｜验收:1280 px 以上为顶栏 + 侧栏 + 主区三栏；1024–1279 px 可用且不出现页面级横向滚动；对比表容器独立横向滚动；顶栏固定展示模式、离线开关、连通状态、容量入口｜需求:4.5.11、5.6.1-7

- [ ] **T56 实现组件样式**｜模块:M8 前端界面｜依赖:T54、T55｜交付:`static/css/components.css`｜验收:覆盖五栏目卡、4×N 对比表、引用徽标、弹层、轻提示、进度条、容量条、空态与错误态、状态徽标六色；引用徽标可点击且有悬浮反馈；弹层有遮罩与键盘焦点样式；纯 CSS 实现，无组件库｜需求:4.6.2、5.3、5.4

- [ ] **T57 实现安全 DOM 构建工具**｜模块:M8 前端界面｜依赖:T53｜交付:`static/js/dom.js`（`el()`、`text()`、`escapeHtml()`、`clear()`、`on()`）｜验收:所有文本以 `textContent` 赋值，工具内部不使用字符串拼接 `innerHTML`；传入 `<script>alert(1)</script>` 时页面仅显示纯文本、不执行；`el()` 支持属性与子节点数组；全站检索不到 `innerHTML =` 拼接用户数据的写法｜需求:4.3.4、设计 1.2.5、R11

- [ ] **T58 实现格式化工具**｜模块:M8 前端界面｜依赖:T53｜交付:`static/js/fmt.js`（`fmtTime()`、`fmtBytes()`、`fmtRatio()`、`fmtMode()`、`fmtStatus()`、`displayOrUnknown()`）｜验收:容量按 B/KB/MB/GB 输出一位小数；时间按本地时区显示到秒；引用展示直接使用服务端 `citation.label`，不在前端另行拼接；缺失值统一显示"未识别"；六种论文状态与两种模式均有中文文案｜需求:4.5.9、6.4.8、5.5.1-13

- [ ] **T59 实现轻量状态容器与界面偏好存储**｜模块:M8 前端界面｜依赖:T53｜交付:`static/js/store.js`（`createStore()`、`subscribe()`、`setState()`、`pref.get/set`）｜验收:订阅者在状态变更时收到通知且可取消订阅；`localStorage` 仅允许白名单键 `pr.currentBatch`、`pr.view`、`pr.sort`、`pr.expanded`、`pr.lastUploadHint`；单键与合计均 ≤1 MB，超限清理最旧键；读取异常（隐私模式）回退默认值且不抛错；任何业务数据（问题、回答、元数据、正文）不写入本地存储｜需求:6.7.13、6.8.8、设计 2.3.2

- [ ] **T60 实现接口封装、错误文案与任务轮询**｜模块:M8 前端界面｜依赖:T57、T58｜交付:`static/js/api.js`（`get/post/put/patch/del`、`uploadWithProgress()`、`pollTask()`、`health()`、错误码文案表）｜验收:统一解析 `{ok,data,error}`；超时用 `AbortController` 中断；服务不可达时抛本地 `E_SERVICE_DOWN`；错误码覆盖设计 2.2.1 全部码并给中文文案；上传用 `XMLHttpRequest.upload.onprogress` 回报 0–100%；轮询首次 1 秒、连续 5 次无变化退避至 3 秒、可取消｜需求:5.6.1-15、5.1.1-17、4.1.8、设计 1.2.5

- [ ] **T61 实现出处徽标与原文回查组件**｜模块:M8 前端界面｜依赖:T57、T58、T60｜交付:`static/js/components/citation.js`｜验收:徽标显示 `citation.label`；点击调用 `/api/v1/passage` 并在弹层展示原文、页码、段落序号、印刷页码（若存在）；同一组件复用于问答、速读卡、对比表；加载失败显示错误提示且可重试；弹层可用 Esc 关闭｜需求:5.2.1-18、5.4.1-13、6.4.8

- [ ] **T62 实现轻提示组件**｜模块:M8 前端界面｜依赖:T57、T56｜交付:`static/js/components/toast.js`｜验收:支持 success / error / warn / info 四类；自动消失且可手动关闭；多条同时出现时纵向堆叠不重叠；错误提示包含错误码与中文文案｜需求:5.1.3、5.6.3

- [ ] **T63 实现二次确认弹层**｜模块:M8 前端界面｜依赖:T57、T56｜交付:`static/js/components/confirm.js`｜验收:返回 Promise，确认返回 `true`、取消 / Esc 返回 `false`；支持危险操作样式与自定义按钮文案；取消时不发起任何请求；删除批次、清理记录、覆盖导入、关闭离线开关均复用该组件｜需求:4.3.13、5.6.1-9、5.6.3-8

- [ ] **T64 实现解析进度组件**｜模块:M8 前端界面｜依赖:T57、T58｜交付:`static/js/components/progress.js`｜验收:展示 `page_done / total_pages`、已耗时、当前阶段；支持 `parsing` / `readable` / `failed` / `unsupported` / `interrupted` 五态；中断态显示"上次解析被中断，可继续解析"与重试按钮；无进度数据时显示不确定态而非 0%｜需求:5.1.1-13、5.1.1-14、5.1.3-6

- [ ] **T65 实现空态、错误态与启动引导**｜模块:M8 前端界面｜依赖:T57、T56｜交付:`static/js/components/empty.js`｜验收:服务不可达时展示"本地服务未启动，请在项目目录执行 `python server.py` 后刷新页面"并提供可复制命令；空批次展示入库引导；列表空结果展示"无匹配结果"与调整条件建议；错误态展示错误码、中文原因与重试入口｜需求:5.6.3-1、5.6.1-15、5.1.3-11

- [ ] **T66 实现批次列表与创建视图**｜模块:M8 前端界面｜依赖:T57–T60、T63、T65｜交付:`static/js/views/batches.js`｜验收:列出批次的主题、创建时间、论文数、状态；创建时主题去空白后 1–50 字，超限前端拦截并提示；创建成功切换到新批次并记忆 `pr.currentBatch`；删除走 T63 二次确认，取消不发请求；记忆批次不存在时回退列表｜需求:5.1.1-2、5.6.1-9、6.8.8

- [ ] **T67 实现文件选择、初筛与上传视图**｜模块:M8 前端界面｜依赖:T60、T64、T65、T62｜交付:`static/js/views/upload.js`｜验收:文件选择后校验数量 1–5、扩展名 `.pdf`、单文件 ≤50 MB，并展示拒绝清单与原因；超出 5 篇提示"单批次最多 5 篇，请分批提交"；逐文件串行上传并显示进度；上传失败保留已填主题与文件选择并给重试按钮；入库成功后跳转总览并启动进度轮询｜需求:5.1.1-1、5.1.1-3、5.1.1-4、5.1.1-17、5.1.3-1、5.1.3-2、5.1.3-10、5.1.3-12

- [ ] **T68 实现批次总览与论文状态视图**｜模块:M8 前端界面｜依赖:T60、T64、T63、T65｜交付:`static/js/views/overview.js`｜验收:展示每篇论文标识、标题、状态徽标、页数、解析进度、失败原因与重试入口；六种状态全部有对应展示；页面重开时按批次详情恢复轮询或显示"已中断 + 重试"；移除论文走二次确认并提示卡片 / 对比表同步失效；显示当前批次的提问域论文清单｜需求:5.1.1-12、5.1.1-13、5.1.1-14、5.1.3-5、6.6.6

- [ ] **T69 实现概念问答视图**｜模块:M8 前端界面｜依赖:T60、T61、T62、T65｜交付:`static/js/views/qa.js`｜验收:问题输入带 1–500 字计数与超限拦截；可指定单篇或多篇论文并显示当前提问域；回答头部展示运行模式标识与覆盖论文清单；按论文分组渲染，摘录加引号、"归纳"标签与逐条出处；`out_of_scope` 展示"未在已入库论文中找到依据（已检索 N 篇论文）"；多轮提问沿用 `session_id`；出处点击调用 T61 回查；保留问答记录入口｜需求:5.2.1-3 至 5.2.1-12、5.2.1-17、5.2.1-18、5.2.3

- [ ] **T70 实现速读卡视图**｜模块:M8 前端界面｜依赖:T60、T61、T62、T63、T65｜交付:`static/js/views/card.js`｜验收:按研究问题 / 方法 / 数据 / 主要结论 / 局限固定顺序渲染，栏目顺序不随数据变化；头部展示论文标识与四项元数据，缺失显示"未识别"；每条要点带出处徽标，缺失条目以固定样式显示"论文未明确说明"；支持重新生成（二次确认）与导出下载；卡片失效时置灰并提示"批次已失效，请重新生成"，禁止作为引用来源｜需求:5.3.1-1、5.3.1-4、5.3.1-5、5.3.1-7、5.3.1-10、5.3.1-11、5.3.1-16

- [ ] **T71 实现对比表视图**｜模块:M8 前端界面｜依赖:T60、T61、T62、T65｜交付:`static/js/views/compare.js`｜验收:论文选择限定 2–5 篇，1 篇或 6 篇时禁用生成并提示；表格列头显示论文标识与简称标题，行固定为方法 / 数据集 / 指标 / 结论；单元格展示内容与出处徽标，缺失显示"论文未提及"；窄窗口可横向滚动；表下展示口径差异备注；支持导出；表格失效时提示重新生成｜需求:5.4.1-1、5.4.1-2、5.4.1-3、5.4.1-4、5.4.1-8、5.4.1-9、5.4.1-13、5.4.1-16

- [ ] **T72 实现元数据清单与更正视图**｜模块:M8 前端界面｜依赖:T60、T62、T65｜交付:`static/js/views/meta.js`｜验收:按批次展示清单，含论文标识、标题、作者顺序、年份、出版物、状态与各字段来源；筛选条件（标题关键词、作者、年份、出版物、状态）提交至服务端接口；缺失字段统一显示"未识别"；冲突字段并列展示并可确认正确值；字段补充提交前做年份四位与长度前端校验，服务端错误码可见；同名相似论文提示按论文标识区分｜需求:5.5.1-1、5.5.1-7、5.5.1-9、5.5.1-10、5.5.1-12、5.5.1-13、5.5.3-2、5.5.3-3、5.5.3-4

- [ ] **T73 实现工作区存储管理视图**｜模块:M8 前端界面｜依赖:T60、T62、T63、T65｜交付:`static/js/views/storage.js`｜验收:容量条展示已用 / 上限 / 占比 / level，≥80% 显示清理提醒、≥95% 显示阻断提示并禁用入库入口；按批次明细展示占用与论文数；清理批次与删除记录走二次确认；备份导出输入目标路径并确认，导入选择文件、策略与 `confirm:true`；导出 / 导入显示任务进度与最终结果；操作完成后刷新容量｜需求:5.6.1-8、5.6.1-9、5.6.1-10、5.6.1-11、5.6.1-12、6.7.16

- [ ] **T74 实现运行设置与模型配置视图**｜模块:M8 前端界面｜依赖:T60、T62、T63、T65｜交付:`static/js/views/settings.js`｜验收:展示运行模式、离线开关、服务版本与静态资源版本、服务连通状态；关闭离线开关走二次确认并展示可能外发的数据类型与范围；模型地址与凭证以掩码展示，凭证永不回显明文；提供保存、测试连接、删除配置三个操作并显示最近一次测试结果；删除后提示已回落检索摘录模式；离线开启时禁用测试连接与辅助理解入口｜需求:5.6.1-4、5.6.1-5、5.6.1-6、5.6.1-7、4.3.12、4.4.6、6.9.3

- [ ] **T75 实现前端入口、路由与全局状态栏**｜模块:M8 前端界面｜依赖:T57–T74｜交付:`static/js/main.js`｜验收:启动即请求 `/api/v1/health`，失败展示启动引导；按 `pr.view` 挂载六个视图（总览 / 问答 / 卡片 / 对比 / 元数据 / 存储）与设置，切换不刷新页面；顶栏持续展示模式、离线开关、连通状态、容量与版本；全局捕获未处理异常并提示重试；首屏到可交互 ≤3 秒；刷新后按 `pr.currentBatch` 恢复上下文｜需求:4.1.2、5.6.1-7、5.6.1-15、6.8.8、4.4.7

## 阶段 7：测试与验收（12 项，全部使用标准库 `unittest`）

- [ ] **T76 构造 PDF 测试样本集**｜模块:测试｜依赖:T01｜交付:`tests/fixtures/make_fixtures.py`、`tests/fixtures/*.pdf`（含文本层英文、中文含 ToUnicode、多栏排版、无文本层 / 扫描件、xref 偏移损坏五类）｜验收:脚本仅用标准库生成样本，可重复产出同名同内容文件；每个样本 <200 KB 且携带预期结果说明（页数、段落数、预期原因码）；可被本机 PDF 阅读器正常打开｜需求:4.5.3、4.5.4、5.1.3-3、5.1.3-5

- [ ] **T77 编写 PDF 解析单元测试**｜模块:测试｜依赖:T76、T25｜交付:`tests/test_pdfread.py`｜验收:`python -m unittest tests.test_pdfread` 全绿；覆盖容器校验、xref 表与流、四类滤镜、页面树、内容流、字体映射、段落切分、文本层判定；断言正常样本页数与段落连续、失败样本返回预期原因码（加密 / 无文本层 / 页数超限 / 结构损坏），且任何失败都不返回空列表｜需求:5.1.1-4、5.1.1-5、5.1.1-7、5.1.1-8、4.5.3

- [ ] **T78 编写检索与栏目规则单元测试**｜模块:测试｜依赖:T76、T27、T28、T29、T31｜交付:`tests/test_retrieval.py`｜验收:分词、索引序列化往返、打分排序、摘录逐字与长度、阈值越域、栏目唯一归属均有断言；中文查询 top1 命中人工标注段落；摘录必为段落子串且 ≤200 字；同一段落不会同时归属两个栏目｜需求:5.2.1-2、5.2.1-3、5.2.1-10、5.3.1-9

- [ ] **T79 编写引用与数值核验单元测试**｜模块:测试｜依赖:T76、T32、T33｜交付:`tests/test_anchor.py`｜验收:四项校验逐项有用例；≥50 条引用抽样全部满足 `quote in paragraph.text`；页码越界、段号不存在、非子串引用被剔除；全部剔除时返回空并触发降级；数值核验能识别段落中不存在的数值；`anchor_label` 输出格式唯一｜需求:4.2.3、6.4.4、6.4.5、6.4.8、5.2.1-13

- [ ] **T80 编写存储原子性与读修复测试**｜模块:测试｜依赖:T07、T08、T06｜交付:`tests/test_store_atomic.py`｜验收:注入写入中断、`os.replace` 失败、跨卷、目标被占用四类场景；断言原文件仍可读、无残留 `.tmp`、返回 `E_WRITE_FAILED`；损坏 JSON 被隔离且原文件未被覆盖；路径穿越全部被拒｜需求:4.2.8、4.2.9、4.2.10、4.3.3

- [ ] **T81 编写启动自愈与记录修复测试**｜模块:测试｜依赖:T11、T09｜交付:`tests/test_recovery.py`｜验收:构造 `.tmp` 残留、`.staging` 残留、`.bak` 缺失目标、`parsing` 中断、JSONL 半行五类故障；启动自愈后全部修复，中断论文为 `interrupted`；连续执行两次结果一致；完整记录不丢失｜需求:4.2.7、4.2.8、6.7.11

- [ ] **T82 编写接口契约与安全边界测试**｜模块:测试｜依赖:T52、T50、T47、T49｜交付:`tests/test_api_contract.py`｜验收:32 个接口逐个断言状态码、响应包结构、关键字段与错误码；覆盖跨源 / 异常 Host（403）、路径穿越（403）、超大请求（413）、缺 confirm（428）、幂等键回放（`replayed=true` 且不重复执行）、202 + 任务轮询；路由表接口数与设计 2.2.2 一致｜需求:2.2.1、2.2.2、4.2.14、4.3.1、4.3.2、4.3.3

- [ ] **T83 执行超域拒答与引用可回溯验收**｜模块:测试｜依赖:T40、T32、T77｜交付:`tests/` 验收脚本与结果记录（≥30 条域外问题集 + ≥50 条引用抽样集）｜验收:30 条域外问题 100% 返回 `determination=out_of_scope`，回复含已检索论文数与范围，且不含论文外知识；50 条引用逐一回查命中率 100%；数值断言均能在引用段落找到字面值｜需求:4.2.3、4.2.4、5.2.1-3、5.2.1-13

- [ ] **T84 执行幂等、失效联动与批次隔离验收**｜模块:测试｜依赖:T38、T39、T41、T42、T36｜交付:`tests/` 验收脚本与结果记录｜验收:同一文件重复入库后有效论文数不变；同一幂等键重复提交不产生重复记录；移除 / 重解析论文后关联卡片与对比表全部 `invalidated` 且不再被引用；删除批次后其他批次数据与记录零变化；重复查看卡片与表格内容一致｜需求:4.2.1、4.2.14、5.1.1-10、5.1.1-12、5.4.1-15、6.7.17

- [ ] **T85 执行性能预算验证**｜模块:测试｜依赖:T52、T40、T41、T42、T45｜交付:`tests/` 压测脚本与指标记录表｜验收:启动 ≤3 秒、首屏可交互 ≤3 秒、静态单文件 p95 ≤200 ms、检索摘录问答 ≤3 秒（服务端 ≤1.5 秒）、单篇卡片 ≤45 秒、5 篇对比 ≤90 秒、元数据查询 ≤3 秒、≤50 MB 写入 ≤2 秒；解析串行可观测；单篇处理内存峰值 ≤1 GB、全批 ≤2 GB｜需求:4.1-1 至 4.1-14

- [ ] **T86 执行安全与合规验收**｜模块:测试｜依赖:T52、T47、T49、T15、T04｜交付:`tests/` 安全检查脚本与结果记录｜验收:以 `--host 0.0.0.0` 启动被拒；非回环连接不可达；跨源请求被拒；`GET /../config/model.json` 返回 403；全量搜索备份、记录、日志、诊断包均无凭证串；日志无论文正文；PDF 文本中的 `<script>` 不执行；删除 / 清理 / 覆盖导入均要求二次确认｜需求:4.3-1 至 4.3-14、4.4.8、4.6

- [ ] **T87 执行降级矩阵与端到端演练**｜模块:测试｜依赖:T37、T45、T52、T75｜交付:`tests/` 演练步骤与结果记录｜验收:六类降级场景（未配置模型 / 离线开启、模型不可用、容量 95%、目录不可写、服务停止、备份不兼容）的可用能力与提示文案符合设计 2.6.3；完整路径「创建批次 → 入库 3 篇 → 提问 → 生成速读卡 → 生成对比表 → 查询并更正元数据 → 清理批次 → 导出备份 → 导入恢复」无白屏、无进程异常退出；连续 50 次问答 / 生成后已生成结果不丢失；刷新页面后已就绪论文仍可用｜需求:4.2.6、5.6.3、2.6.3、5.1.1-14

## 阶段 8：文档与交付评审（3 项）

- [ ] **T88 编写最小使用说明**｜模块:交付文档｜依赖:T52、T87｜交付:`README.md`｜验收:包含一条可直接复制的启动命令、默认与顺延后的访问地址说明、数据目录位置、停止方式、端口占用 / 目录不可写 / Python 版本不足三类故障处置、备份导出与导入步骤、零第三方依赖与零构建声明；按说明在干净目录（仅复制交付目录）可一次启动成功；不含任何第三方安装步骤｜需求:1.5.2-4、4.6.7、4.6.9、5.6.3

- [ ] **T89 编写零依赖与交付结构机检**｜模块:测试｜依赖:T52、T75｜交付:`tests/test_zero_deps.py`｜验收:`python -m unittest tests.test_zero_deps` 通过；断言不存在 `requirements.txt` / `pyproject.toml` / `package.json` / `node_modules/` / `dist/` / `*.min.js`；后端所有 `import` 可解析到标准库或本仓库模块；前端所有 `import` 为同目录相对路径、无 `http(s)://` 外部引用、无 `innerHTML` 拼接用户数据；一旦引入第三方依赖或构建产物该测试失败｜需求:4.6.1、4.6.2、4.6.3、4.6.4、4.6.11

- [ ] **T90 执行交付评审与可验证性锚点核对**｜模块:交付评审｜依赖:T76–T89｜交付:评审记录（结论与证据写入 `README.md` 的「验收记录」章节或任务记录）｜验收:设计 2.6.4 的十个可验证性锚点逐项核对并附命令与输出摘要（引用回溯、超域拒答、幂等、原子写、无 PDF 原文、监听范围、路径穿越、凭证不外泄、零第三方依赖、卡片落盘后可见）；spec 4.6.11 依赖禁令判定通过；未通过项记录整改任务编号与责任人｜需求:2.6.4、4.6.11、4.2.3、4.2.4、5.1.1-18、5.3.1-15

---

## 阶段 9：跨语言概念问答（增量，43 项）

> 上游依据：`spec.md` 5.2A（24 条规则 + 时序图 + 10 个异常场景）、6.11（10 条），以及 5.2.1-14/15、6.4、6.5、4.1.8、4.1.9、4.3.11、6.9；`design.md` 2.7（2.7.0–2.7.15）。
> 增量原则：不修改、不重排、不删除 T01–T90；全部为「新增文件 + 可选字段」，不迁移既有数据；旧批次记录、旧 `meta.json`（无 `mixed`）、旧段落分片（无 `lang`）一律按「缺失即回退」解释。
> 阶段边界：P1 = T91–T95（语言与留痕地基，**无检索行为变化**）；P2 = T96–T102（术语表，**不改检索通道与阈值**）；P3 = T103–T114（论文内对照与融合，`bridge=None` 可回滚）；P4 = T115–T120（在线增强，开关可回滚）；验证 = T121–T133。
> 固定参数（变更须先回需求阶段）：在线增强默认关闭；增强硬超时 8000 ms；单次外发 ≤3000 字（与辅助理解共享）；扩展词项 ≤32 个；内置词条 ≤2000 条、用户词条 ≤2000 条；词条单侧 ≤40 字符、英文侧 ≤8 个表述；摘录单条 ≤200 字、单次累计 ≤800 字、引用 ≤20 条；离线 top-1 ≥60%（词表覆盖题 ≥80%）、在线 ≥85%、双向偏差 ≤20 个百分点。
> 依赖禁令：禁用翻译 API、跨语言嵌入模型、词典数据包、第三方依赖与构建步骤；仅 Python 标准库 + 原生前端。

### P1 语言与留痕地基（T91–T95，无检索行为变化）

- [ ] **T91 实现提问主语言判定**｜模块:M10 跨语言问答｜依赖:T01、T26｜交付:`core/lang.py`（新增 `detect_lang()`、`detect_paragraph_lang()`、`LANG_*` 常量、显式语言短语表）
  - 目标：仅依据问题文本自身字符构成判定主语言，并派生回答框架语言，供后续 P3/P4 分派使用。
  - 实现要点：CJK 计数（U+4E00–U+9FFF 及扩展 A）与拉丁字母计数，数字/标点/符号/公式不计；`c+l=0` 返回 `undetermined`；`c/(c+l)≥0.7` → `zh`、`≤0.3` → `en`；中间区间若占比差 `≤0.10` 按 `zh`（`5.2A-1` 明文），否则取占比高者并置 `is_mixed=true`；识别「用英文回答／以英文作答／英文回复／answer in English／in English please」覆盖 `answer_lang` 并置 `overridden=true`；识别「全文翻译／整篇翻译／整节翻译／大段原文」只返回 `refuse_translation=true`，由 `qa_service` 抛 `E_OUT_OF_SCOPE`；纯函数、无 IO、单次扫描 O(n)、≤5 ms。
  - 验收：整句中文 → `zh`；整句英文 → `en`；45:55 与 50:50 混合 → `zh` 且 `is_mixed=true`；`F1?`、`2024`、`α=0.05` → `undetermined` 且 `answer_lang=zh`；显式指定只改 `answer_lang` 不改 `q_lang`；判定不读取界面语言、历史提问与论文语言（`5.2A-1`、`5.2A-2`、`5.2A.3-9`）。
  - 验证：`python -m unittest tests.test_lang`（由 T121 落地）；同一输入连续 100 次结果一致。
  - 回滚：新增模块且未被调用前零影响；删除引用即回滚。

- [ ] **T92 实现论文主语言抽样与段落语言标注**｜模块:M10 跨语言问答｜依赖:T91、T23、T25｜交付:`core/lang.py`（`detect_paper_language()`）、`core/pdfread/__init__.py`（复用判定）、`app/ingest_service.py`（`_finish` 写入）、`app/repo.py`（`Paragraph.lang` 读取回退）
  - 目标：把「论文主语言」从现有前 10 段判定升级为全篇抽样，并为段落提供语言标注，用于跨语言分派与「原文语言」展示。
  - 实现要点：抽样 = 首页前 3 段 + 每 20 页该页首段 + 末页首段，合计字符 ≤20000；取值 `zh/en/mixed/other`，`mixed` 仅在两种语言各 ≥30% 且差 ≤10% 时给出；**保持既有 `zh/en/other` 语义不变**，不改动 `5.1.1` 既有判定口径；解析期写 `Paragraph.lang`（可选字段），旧分片无 `lang` 时按需计算并缓存于请求上下文，**不落盘、不回写旧数据**；混排论文按其主语言标注，但允许其中另一种语言的片段被命中。
  - 验收：中文论文 → `zh`、英文论文 → `en`、中英混排论文 → `mixed`；旧段落分片（无 `lang`）读取不报错且结果可复现；`meta.json` 的 `language` 写入后接口 4 可见；`bilingual.json` 缺失不影响论文 `readable`（`5.2A-3`、`5.2A.3-10`、`6.1-12`）。
  - 验证：`python -m unittest tests.test_lang tests.test_pdfread`；对 T76 五类样本逐一断言语言取值。
  - 回滚：`lang` 为可选字段，删除写入逻辑后既有读取路径回退按需计算，数据无需修复。

- [ ] **T93 定义 QARecord 跨语言增量字段与向后兼容读取**｜模块:M10 跨语言问答｜依赖:T40｜交付:`app/qa_service.py`（`RECORD_CROSSLINGUAL_DEFAULTS`、`_record_with_defaults()`）、`app/repo.py`（记录读取不改造）
  - 目标：先固定留痕字段契约与「缺失即回退」规则，保证历史记录零迁移可读。
  - 实现要点：增量字段 `q_lang`、`answer_lang`、`scope_langs`、`hit_mode_by_paper`、`bridge_source`、`degraded_reason`、`outbound{assist_chars,enhance_chars}`、`lexicon_version`、`enhance{used,ok,duration_ms,code}` 全部可选；读取回退规则严格按设计 2.7.2.5（`answer_lang` 回退 `q_lang` 再回退 `zh`；`hit_mode_by_paper` 回退 `same_lang`；`bridge_source`/`degraded_reason`/`lexicon_version`/`enhance` 回退 `null`；`outbound` 回退 `{0,0}`）；保留既有 `prompt_chars` 语义不变；**不写入**术语对、句对与候选段落，单条记录仍 ≤20 KB。
  - 验收：读取 T01–T90 期间产生的旧记录不抛异常且字段齐全（回退值）；新记录 `format_version` 不变；连续读取同一记录结果一致（`5.2A-19`、`5.2A-21`、`6.11-8`、`6.5-10`）。
  - 验证：`python -m unittest tests.test_qa_records_compat`（可并入 T122 执行）；构造 9 个字段逐一缺失的旧记录样本做表驱动断言。
  - 回滚：仅新增常量与读取包装函数，不改变写入结构；移除包装即回滚。

- [ ] **T94 实现跨语言能力派生与接口 33**｜模块:M10 跨语言问答｜依赖:T37、T91、T93｜交付:`app/capability_service.py`（新增 `capabilities()`）、`web/handler.py`（`api_capabilities` + 路由注册）
  - 目标：提供本地派生、无网络、不落盘的能力声明，供问答页与设置页持续展示。
  - 实现要点：能力级别即时派生——`offline=true` 或模型未启用 → `offline_limited`（P1 阶段仅此一档）；返回 `cross_lingual.{level,enhance_default:false,enhance_enabled,enhance_available,air_gap_reason}`、`lexicon.{total,builtin,user,version,limits}`、`paper_alignment.{papers_with_terms,papers_absent}`、`limits.{expand_terms_max:32,outbound_chars:3000,enhance_timeout_ms:8000,quote_chars:200,quotes_total_chars:800}`、`notice`；`air_gap_reason` 取 `OFFLINE_ON`/`MODEL_NOT_CONFIGURED`/`MODEL_TEST_FAILED`；配置损坏时按最保守能力（`offline_limited` + 空词表统计）返回并置 `notice`，**不得返回 5xx**；接口不触发外网、不写记录、不写缓存。
  - 验收：离线开启时返回 `offline_limited` 且 `enhance_available=false`、`air_gap_reason=OFFLINE_ON`；未配置模型时 `MODEL_NOT_CONFIGURED`；`GET /api/v1/capabilities` 可达且响应包符合既有 `{ok,data,meta}`；路由总数由 32 变 33（接口 34–38 在 T100/T107 继续追加，T125 统一更新契约断言）（`5.2A-8`、`5.2A-18`）。
  - 验证：`python -m unittest tests.test_api_contract`（T125 更新后）；手工 `curl http://127.0.0.1:8765/api/v1/capabilities` 检查字段。
  - 回滚：接口与视图均未消费时删除路由即可回滚；不影响既有 32 接口。

- [ ] **T95 前端展示跨语言能力级别与能力说明**｜模块:M8 前端界面｜依赖:T94、T60、T69、T74｜交付:`static/js/views/qa.js`（提问面板头部徽标）、`static/js/views/settings.js`（能力说明区）、`static/js/fmt.js`（`fmtLang()` 常量表）
  - 目标：让能力级别、词表规模与生效范围在问答页与设置页持续可见，且不落浏览器存储。
  - 实现要点：进入问答页与每次回答后调用接口 33；徽标文案「跨语言能力：离线有限／在线增强」，`offline_limited` 中性色、`online_enhanced` 强调色；文档头部展示「术语表 N 条（内置 x / 用户 y）」；设置页常驻一段能力说明，含离线手段、在线增强外发范围、关闭方式，并声明**不提供全文翻译**；全部经 `dom.el()`/`textContent` 渲染，禁止 `innerHTML`；能力与词表数据不入 `localStorage`，每次进页重新拉取。
  - 验收：离线时问答页显示「跨语言能力：离线有限」与词条数；设置页说明含「不提供全文翻译」；修改开关后重新进入页面立即反映新级别；刷新页面不残留旧能力值（`5.2A-8`、`5.2A-18`）。
  - 验证：手工走查 + `python -m unittest tests.test_zero_deps`（禁止 `http(s)://` 外链与 `innerHTML` 拼接）；`static/js/views/qa.js` 中无 `localStorage` 调用。
  - 回滚：删除能力徽标与说明块即回滚，既有回答渲染不受影响。

### P2 术语表（T96–T102，不改检索通道与阈值）

- [ ] **T96 内置中英术语词表常量**｜模块:M3 工作区存储 / M10｜依赖:T01、T26｜交付:`core/lexicon/__init__.py`、`core/lexicon/builtin.py`（`BUILTIN_ENTRIES`、`builtin_snapshot()`）
  - 目标：以 Python 常量交付可审计、零构建、零数据包的内置词表，替代现有 19 组 `_BILINGUAL_HINTS`。
  - 实现要点：每项 `{entry_id, zh, en[], source:"builtin", domain, note}`，按领域分组（研究方法／数据集／指标／模型／结论／局限／通用学术）；总量 ≤2000；**不写入数据目录**；加载即校验（双侧非空、`len(zh)≤40`、`len(en)≤8` 且每项 ≤40、zh 含 CJK、en 不含 CJK、zh 归一化键不重复）；必须完整覆盖既有 19 组常量的语义，避免 P3 切换后召回退化。
  - 验收：`len(BUILTIN_ENTRIES) ≤ 2000` 且非法条目为零；既有 19 组每组的 zh 键与 en 表述均可在内置表中找到；重复导入不产生重复条目（`6.11-2`、`6.11-3`、`6.11-4`）。
  - 验证：`python -m unittest tests.test_lexicon`（T122）中的 `BuiltinTableTests`；`python -c "from core.lexicon import builtin; print(len(builtin.BUILTIN_ENTRIES))"`。
  - 回滚：新文件，未被引用前零影响；保留 `_BILINGUAL_HINTS` 至 T103 完成。

- [ ] **T97 实现词条双向最长匹配**｜模块:M10 跨语言问答｜依赖:T96、T26｜交付:`core/lexicon/matcher.py`（`match(question, snapshot)`、`normalize_key()`）
  - 目标：从问题文本中稳定地取出「提问用语 → 另一语言用语」的映射候选，并保留来源与方向。
  - 实现要点：中文侧滑窗 2–8 字、英文侧按 ≤4 词短语做最长匹配；中→英与英→中双向生效；大小写不敏感、空白归一；剔除停用词与单字符噪声；返回 `[{entry_id, source, direction, matched_text, zh, en[], position}]`；同一文本多次命中同一词条只保留最长匹配；无命中返回空列表不抛异常；纯函数、≤15 ms。
  - 验收：`"这些论文的 method 是什么"` 命中 method→方法；`"举证责任"` 命中用户/内置词条并标 `direction=zh2en`；英文整句命中 zh2en 反向映射；同一词条不重复返回；空问题返回 `[]`（`5.2A-7a`、`6.11-2`）。
  - 验证：`python -m unittest tests.test_lexicon` 的 `MatcherTests`；构造 4000 条快照测耗时 ≤15 ms。
  - 回滚：纯函数新增，无调用即无影响。

- [ ] **T98 实现用户词条持久化、校验、上限与版本**｜模块:M3 / M10｜依赖:T97、T08、T12、T91｜交付:`app/lexicon_service.py`（`list_entries()`、`create_entry()`、`update_entry()`、`delete_entry()`、`snapshot()`、`stats()`）、`config/lexicon.json` 结构
  - 目标：把词表从「代码常量」升级为可维护、可复现、可回退的本地持久化词表。
  - 实现要点：文件结构 `{format_version:1, version, next_seq, entries[], updated_at}`，仅存 `source=user`；`entry_id = "lx_" + 8 位十六进制`，由 `next_seq` 生成且**创建后不复用**；写入前逐条校验：双侧非空 → `E_FIELD_INVALID` + `detail.sub=LEXICON_EMPTY`，单侧超长或英文 >8 项 → `LEXICON_LEN`，语言对不匹配 → `LEXICON_LANG_PAIR`，用户词条已达 2000 → `LEXICON_FULL`；同 `zh` 归一化键已存在时视为修改并合并 `en` 集合并留痕；与内置同键允许保存并标 `shadowed_builtin`；写入走 `WRITER.run_sync` + `atomic_write_bytes`，成功后 `version += 1`，写失败抛 `E_WRITE_FAILED` 且**内存快照不更新**；进程内快照按 `version` 或文件 mtime 失效，一次问答只读一次快照，冷加载 ≤120 ms 且超时降级为仅内置词表。
  - 验收：新增/修改/删除后 `version` 单调递增；第 2001 条被拒绝并提示清理入口；五类非法词条各返回对应 `detail.sub`；删除后 `entry_id` 不再分配；写失败后 `list_entries()` 仍返回旧值；历史 QARecord 字段零变化（`5.2A-21`、`6.11-1`、`6.11-3`、`6.11-6`、`6.11-8`）。
  - 验证：`python -m unittest tests.test_lexicon` 的 `LexiconServiceTests`；注入 `os.replace` 失败验证快照未更新。
  - 回滚：删除 `config/lexicon.json` 即回到「仅内置词表」状态；不触碰既有数据。

- [ ] **T99 实现术语表变更留痕**｜模块:M3 / M10｜依赖:T98、T09｜交付:`app/lexicon_service.py`（`_append_change()`）、`config/lexicon-changes.jsonl`
  - 目标：满足新增/修改/删除可追溯与可复现，且不引入敏感内容。
  - 实现要点：每行一条 `{type:"lexicon_change", entry_id, action, source, before, after, occurred_at, actor, request_id}`；删除时 `after=null`；保留最近 5000 条，超出时重写保留尾部；留痕与词表写入在**同一 `WRITER` 任务内**完成，避免「词表已变但留痕丢失」；不记录模型返回、凭证与论文正文；导入备份时的版本冲突回写一条 `actor=system` 留痕。
  - 验收：新增/修改/删除各产生 1 条留痕且前后值完整；第 5001 条后文件仍 ≤5000 条且保留最新；`grep -i "credential\|authorization" config/lexicon-changes.jsonl` 无命中（`6.11-7`、`5.2A-19`、`6.9-6`、`4.3.10`）。
  - 验证：`python -m unittest tests.test_lexicon` 的 `ChangeLogTests`；手工检查 JSONL 字段。
  - 回滚：留痕为独立文件，可停止写入而不影响词表读写。

- [ ] **T100 实现术语表接口 34–37**｜模块:M1 接入层 / M10｜依赖:T98、T99、T47、T50｜交付:`web/handler.py`（`api_lexicon_list/create/patch/delete`、4 条路由）、`app/lexicon_service.py`（分页与筛选）
  - 目标：以既有响应包与错误码体系暴露词条增删改查，供前端与契约测试使用。
  - 实现要点：`GET /api/v1/settings/lexicon?source=&q=&limit=&offset=`（`source` 取 `builtin/user/paper`，缺省返回内置+用户；`q` ≤40 字双侧子串；`limit` 1–200 默认 50）；`POST/PATCH .../entries`；`DELETE .../entries/{eid}?confirm=true` 缺 `confirm` 返回 428 `E_CONFIRM_REQUIRED`；列表响应 `{items,total,by_source,version,limits,conflict_hint}`，写响应 `{entry_id,version,applied:"next_question"}`；错误全部复用既有码 + `detail.sub`，**不新增错误码**；写操作走既有同源校验与幂等键；`entry_id` 不存在返回 `E_NOT_FOUND`。
  - 验收：四个接口状态码与字段齐全；五类非法词条映射到 `E_FIELD_INVALID` + 正确子码；删除缺 `confirm` 为 428；跨源请求仍被 403；内置词条不可通过 PATCH/DELETE 修改（`5.2A-21`、`6.11-6`、`2.2.2` 接口 34–37）。
  - 验证：`python -m unittest tests.test_crosslingual_contract`（T125）；`curl` 四接口冒烟。
  - 回滚：删除 4 条路由与 handler 方法即回滚；词表文件保留不影响其他功能。

- [ ] **T101 将词表纳入备份导出与导入**｜模块:M3｜依赖:T98、T99、T13、T14｜交付:`infra/store/backup.py`（导出/导入范围）、`app/workspace_service.py`（导入后版本处理）
  - 目标：使工作区整体迁移后词表与留痕可复现，同时守住「不含凭证」红线。
  - 实现要点：导出 ZIP 增加 `config/lexicon.json`、`config/lexicon-changes.jsonl`（若存在），`manifest.json` 记录词表版本；导入时按格式版本校验，导入后若词表版本 ≤ 现有版本，则置 `version = max(现有, 导入) + 1` 并写一条 `actor=system` 留痕，避免缓存误命中；**不打包** `config/model.json` 与任何凭证；导入失败时词表与既有数据零改动。
  - 验收：导出包内可见两个词表文件且无凭证串；导入后用户词条可用、`version` 严格大于导入前值；`replace` 与 `merge` 两种策略下历史 QARecord 均不被改写；CRC 失败时词表保持不变（`6.11-7`、`6.11-8`、`2.7.9`-3）。
  - 验证：`python -m unittest tests.test_api_contract` 的备份用例 + `tests.test_lexicon` 的 `BackupRoundTripTests`。
  - 回滚：仅扩展备份文件清单；旧备份包仍可导入（缺词表文件时按空词表处理）。

- [ ] **T102 实现术语表管理视图**｜模块:M8 前端界面｜依赖:T60、T100、T57、T58、T63｜交付:`static/js/views/lexicon.js`（新增）、`static/js/main.js`（`VIEWS`/`NAV`/`PERSISTED_VIEWS` 追加 `lexicon`）、`static/js/fmt.js`（来源与语言文案）
  - 目标：让用户在本机维护中英词条，并看到来源分布、版本号与上限。
  - 实现要点：列表展示 `entry_id`、中文侧、英文侧（多表述）、来源、更新时间，支持按来源筛选与中英双侧关键词检索；顶部展示总数、按来源分布、当前版本与上限（2000/2000）；新增/编辑表单做前端校验（双侧非空、单侧 ≤40、英文 ≤8）；删除走二次确认（复用 T63）；保存成功提示「已保存，下一次提问立即生效（vN）」；非法词条展示服务端 `detail.sub` 对应中文原因；内置词条只读；全部经 `dom.el()`/`textContent` 渲染。
  - 验收：新增词条后列表即时出现且版本号 +1；删除需确认、取消不发请求；第 2001 条被拒并提示清理入口；来源筛选与关键词检索结果正确；页面无 `innerHTML` 拼接（`5.2A-21`、`6.11-6`、`6.11-10`）。
  - 验证：手工走查 + `python -m unittest tests.test_zero_deps`；`grep -n "innerHTML" static/js/views/lexicon.js` 无命中。
  - 回滚：删除视图文件与 `main.js` 中的 `lexicon` 登记即回滚；导航回到原 9 项。

### P3 论文内对照与融合（T103–T114，`bridge=None` 可回滚）

> 说明：设计 2.7.14.2 把「`expand_terms` 改为委托新模块」列在 P2；因本阶段边界要求「P1/P2 不改检索行为」，该接线统一放在 P3 首项（T103）。P2 结束时 `core/retrieval/tokenize.py` 的既有实现保持不变。

- [ ] **T103 实现扩展词项构造、32 上限与 `expand_terms` 接线**｜模块:M10 跨语言问答｜依赖:T97、T98、T30｜交付:`core/crosslingual/__init__.py`、`core/crosslingual/expand.py`（`build_bridge_terms()`、`SOURCE_QUOTAS`）、`core/retrieval/tokenize.py`（`expand_terms` 委托，签名不变）
  - 目标：把「同语言主词项」与「跨语言桥接词项」在结构上分离，并按来源配额截断，保证词项总数 ≤32。
  - 实现要点：`build_bridge_terms(question, q_lang, snapshot, alignments, enhance_terms=None)` 按来源配额产出——用户词条 8（最高）、内置 12、论文内对照 6、锚点 4、在线增强 6（最低），**硬上限 32**，超限从最低优先级开始截断（先 enhance → 再 paper → 再 builtin → 最后 anchor，用户词条最后才截）；返回 `{terms, sources, truncated, uncovered[]}`，每项带 `source` 与置信度；`expand_terms(text, base_terms=None)` **保持签名与返回值类型不变**，内部改为读取词表快照（内置 + 用户），快照不可用时回退既有 `_BILINGUAL_HINTS`；纯函数层不 import `infra`，不读文件、不发请求；构造 ≤15 ms。
  - 验收：任意输入下 `len(bridge_terms) ≤ 32`；五类来源各自不超配额；超限时被截断的类别符合「enhance → paper → builtin → anchor」顺序且 `truncated=true`；`expand_terms` 对同一输入的返回值在快照为空时与 T90 基线逐项一致（`5.2A-20`、`5.2A-7a`、`2.7.5.1`）。
  - 验证：`python -m unittest tests.test_crosslingual_rank`（T124）的 `QuotaTests`、`ExpandCompatTests`；`python -m unittest tests.test_retrieval` 全绿。
  - 回滚：`expand_terms` 保留旧分支，移除委托调用即回到 19 组常量；`build_bridge_terms` 无调用方时零影响。

- [ ] **T104 实现语言无关锚点抽取**｜模块:M10 跨语言问答｜依赖:T103、T26｜交付:`core/crosslingual/expand.py`（`extract_anchor_terms()`）
  - 目标：为数字、指标名、模型名、缩写与 DOI 提供天然跨语言的召回锚点，并计入 32 上限。
  - 实现要点：识别五类——数值（整数/小数/区间/百分比，原样保留）、指标名白名单（`F1`、`BLEU`、`ROUGE`、`mAP`、`PSNR`、`SSIM`、`accuracy`、`recall`、`precision`、`AUC`）、模型/方法名（首字母大写且含数字或连字符，如 `GPT-4`、`ResNet-50`、`ViT-B/16`）、缩写（连续大写 2–6 位，如 `DOI`、`LLM`、`RAG`）、DOI（`10.\d{4,9}/…`）；锚点**不做跨语言映射、不做词干化、不改写**；锚点占 4 个配额；纯锚点问题（`undetermined`）**不触发词表查询**；锚点命中且语言不一致时按 `same_lang` 归类、`bridge_source=anchor`，不新增命中方式取值。
  - 验收：`92.3%`、`0.85`、`10–20`、`F1`、`GPT-4`、`RAG`、`10.1145/…` 均被抽取且原样保留；`F1?` 只走锚点检索并标注「问题未判定出主语言，按数字／缩写锚点检索」；锚点词项计入 32（`5.2A-23c`、`5.2A.3-9`）。
  - 验证：`python -m unittest tests.test_crosslingual_rank` 的 `AnchorTests`。
  - 回滚：新增纯函数；不并入扩展集合即无行为变化。

- [ ] **T105 实现论文内双语对照抽取（五类来源）**｜模块:M10 跨语言问答｜依赖:T23、T31｜交付:`core/crosslingual/align.py`（`extract_alignment()`、`BilingualTerm`/`BilingualParallel` 结构）
  - 目标：从标题、摘要、关键词、题注、术语括注中抽取可定位的中英对照，作为离线跨语言的第二类桥接依据。
  - 实现要点：按优先级抽取——术语括注 0.9（「中文术语（English）」或反向，括号 ≤40 字、单侧含 CJK、两侧间距 ≤80 字、双侧非停用词）、关键词 0.8（`关键词/关键字/Keywords` 引导 1–3 段，按 `；;，,、` 切分后按出现顺序配对，数量差 ≤1）、图表题注 0.7（`表 N`/`Table N`、`图 N`/`Figure N`，同编号对齐，题注 ≤200 字）、标题句对 0.65（首页前 3 段内 CJK ≥0.6 与拉丁 ≥0.6 的连续两段，长度 ≤200 字，词数比 0.5–2.0）、双语摘要 0.6（`摘要`/`Abstract` 引导段与另一语言段，段序相邻 ≤3，两侧 ≥40 字）；**每条必须带 `page/para`**，无定位即丢弃；术语对上限 200、句对上限 50，按置信度降序截断并在 `by_source.dropped` 记数；句对**不得直接充当摘录**，仅可派生候选词项（每对 ≤4 个、置信度固定 0.55）；不抽参考文献、页眉页脚、公式块；不跨论文合并。
  - 验收：五类来源各 ≥3 个构造样例均抽出且置信度正确；无 `page/para` 的候选被丢弃；同一 `zh` 键保留最高置信度并最多记 2 条 `alternatives`；纯单语论文返回 `status=absent`；同一输入重复执行结果一致（无随机、无时间依赖）（`5.2A-7b`、`6.11-5`、`2.7.3.2`）。
  - 验证：`python -m unittest tests.test_alignment`（T123）。
  - 回滚：纯函数新增；不生成 `bilingual.json` 即无跨语言召回。

- [ ] **T106 落盘论文内对照并绑定论文版本**｜模块:M2 / M3｜依赖:T105、T38、T07、T08｜交付:`app/repo.py`（`save_alignment()`、`load_alignment()`）、`app/ingest_service.py`（`_finish` 调用）
  - 目标：在论文置 `readable` 之前完成对照落盘，使「可提问」时对照已就绪，且失败不阻断入库。
  - 实现要点：写入 `papers/<pid>/bilingual.json`（`{format_version:1, paper_id, paper_version, status, terms[], parallel[], by_source, extracted_at}`，单文件 ≤1 MB）；时机为段落分片与 `index.json` 落盘之后、`batch.json` 置 `readable` 之前；经 `WRITER.run_sync` + `atomic_write_bytes` 原子替换；`paper_version` 与 `meta.json` 不一致即视为失效；重解析整体重建、不保留历史；论文移除/批次删除随目录删除；任何异常在编排层捕获 → `status=absent` + `alignment_error`，**不改变论文状态、不阻断入库**；时限：≤100 页单篇 ≤1.5 s，101–300 页 ≤4 s，计入既有解析预算。
  - 验收：入库完成后接口 38 立即返回非 `absent`（有对照时）；注入抽取异常后论文仍为 `readable` 且 `bilingual.json` 的 `status=absent`；重新解析后 `paper_version` 递增且旧对照被替换；移除论文后文件随目录消失（`5.2A-7b`、`2.7.3.1`、`2.7.2.4`）。
  - 验证：`python -m unittest tests.test_alignment tests.test_api_contract`；手工检查 `data/batches/<bid>/papers/P1/bilingual.json`。
  - 回滚：删除 `_finish` 中的调用即停止生成；既有入库与检索不受影响。

- [ ] **T107 实现接口 38 论文内对照摘要**｜模块:M1 接入层 / M10｜依赖:T106、T50｜交付:`web/handler.py`（`api_paper_alignment` + 路由）
  - 目标：暴露对照的统计与来源分布，用于能力说明与问题复现，且不泄露整篇译文。
  - 实现要点：`GET /api/v1/batches/{bid}/papers/{pid}/alignment` 返回 `{paper_id, paper_version, status, term_count, parallel_count, by_source, sample_terms(≤5), extracted_at}`；**只返回统计与样例**，单次响应体 ≤16 KB；不要求论文 `readable`（`absent` 也是合法结果）；文件损坏时按 `absent` 返回并记诊断码，不返回 5xx；论文或批次不存在返回 `E_NOT_FOUND`。
  - 验收：`present/partial/absent` 三态均可返回；样例条数 ≤5 且每条含 `zh/en/source/page/para/confidence`；响应体 ≤16 KB；损坏文件不产生 5xx（`5.2A-18`、`6.11-10`、`2.2.2` 接口 38）。
  - 验证：`python -m unittest tests.test_crosslingual_contract`（T125）。
  - 回滚：删除路由即回滚；接口无调用方时零影响。

- [ ] **T108 为打分模型增加桥接通道（`bridge=`）**｜模块:M4 检索与问答｜依赖:T103、T28、T92｜交付:`core/retrieval/rank.py`（`rank(..., bridge=None)`）
  - 目标：在不改变主通道打分的前提下，把桥接证据折减后叠加到异语言段落，且不新增扫描遍数。
  - 实现要点：签名新增可选 `bridge={q_lang, terms:[{term, source, confidence}]}`；最终分 = 主通道分 + `0.35 × Σ(IDF 权重 × 来源置信度)`；**仅当段落语言 ≠ `q_lang` 时第二项才可能非零**，同语言段落桥接分恒为 0；主通道 BM25、位置/栏目/邻近加权、阈值、top-N **逐位不变**；主通道与桥接通道在**同一次遍历**内完成，`rank` 调用次数恒等于参与检索论文数；`bridge=None` 时输出与改动前完全一致（含 `factors` 字段）。
  - 验收：`bridge=None` 与 T90 基线在同一段落集上的 `score`/`factors` 完全一致；同语言段落的 `bridge_score` 恒为 0；注入遍历计数器断言段落遍历次数不随扩展词项数增长；`RELATIVE_THRESHOLD=0.28`、`TOP_N_PER_PAPER=3` 未被改动（`5.2A-6`、`5.2A-20`、`6.11`）。
  - 验证：`python -m unittest tests.test_crosslingual_rank` 的 `BridgeEquivalenceTests`、`SinglePassTests`；`python -m unittest tests.test_retrieval`。
  - 回滚：调用方传 `bridge=None` 即完全回到改动前路径。

- [ ] **T109 实现命中方式判定与同语言六条不变量**｜模块:M10 跨语言问答｜依赖:T108、T104、T105｜交付:`core/crosslingual/fuse.py`（`classify_hit()`、`dedupe_by_paragraph()`、`INVARIANTS` 文档常量）
  - 目标：把「为什么算跨语言命中」固化为可复现的判定顺序，并保证同语言结果不被污染。
  - 实现要点：判定顺序自上而下取首条——① 段落语言 = 提问主语言，或锚点字面一致 → `same_lang`（锚点命中的 `bridge_source=anchor`）；② 贡献最高词项来自用户词条 → `lexicon` + `user`；③ 来自内置 → `lexicon` + `builtin`；④ 来自论文内对照（术语对或句对派生）→ `paper_parallel`；⑤ 来自在线增强 → `online_enhance`；「贡献最高」按该段落中该词项的 IDF 加权贡献，同分按上述顺序取靠前者；一个段落只能有一种 `hit_mode`，桥接词项并列展示 ≤3 组；同一 `(paper,page,para)` 只保留分数更高者（混排段落只出现一次）；实现并单测六条不变量 I1–I6（同语言词项集合不变、桥接仅对异语言段落、同语言分数只增不减、阈值/top-N/上限沿用、命中必须有 `verified` 摘录、同段唯一）。
  - 验收：四类 `hit_mode` 各有用例且顺序正确；同分时离线可复现来源优先；同一段落不产生两条结果；I1–I6 每条均有失败即报错的断言（`5.2A-13`、`5.2A-6`、`2.7.5.2`、`2.7.5.3`）。
  - 验证：`python -m unittest tests.test_crosslingual_rank` 的 `HitModeTests`、`InvariantTests`。
  - 回滚：纯函数新增；`crosslingual_service` 不调用即无影响。

- [ ] **T110 实现跨语言检索编排服务**｜模块:M10 跨语言问答｜依赖:T103、T109、T92、T98、T106｜交付:`app/crosslingual_service.py`（`prepare()`、`bridge_enabled()`）
  - 目标：在同一入口内完成「语言分派 → 词表/对照装载 → 扩展 → 单遍融合」的编排，并提供可一键关闭的桥接开关。
  - 实现要点：`prepare(batch, question, scope, context)` 先 `detect_lang`；返回 `q_lang/answer_lang`；若 `q_lang` 与提问域内**全部**论文主语言一致（或 `undetermined` 且仅锚点）→ 走 `bridge=None`；否则逐篇判断：同语言论文走 `bridge=None`，异语言论文走 `bridge=`；混合批次在同一回答内同时使用两通道；一次问答只取一次词表快照（`lexicon_version` 随结果返回）；`bilingual.json` 按论文 LRU 装载（≤30 ms/篇），损坏按 `absent`；开关 `cross_lingual_bridge`（`config/service.json`，默认 `true`，回滚置 `false` 时全部走 `bridge=None`）；单篇 `rank` 调用恰好 1 次；失败只降级本次桥接，不终止问答。
  - 验收：纯中文提问中文论文不产生桥接词项且 `rank` 入参 `bridge=None`；中文提问英文论文产生桥接词项；混合批次逐篇标注通道；开关置 `false` 后结果与纯同语言路径一致；单次问答 `rank` 调用次数 = 提问域论文数（`5.2A-3`、`5.2A-5`、`5.2A-6`、`5.2A-20`）。
  - 验证：`python -m unittest tests.test_crosslingual_e2e`（T126）的 `DispatchTests`；注入计数器断言调用次数。
  - 回滚：`cross_lingual_bridge=false` 即整体回到同语言路径，无需重启。

- [ ] **T111 问答服务接入跨语言结果与引用校验门禁**｜模块:M4 / M10｜依赖:T110、T108、T32、T30、T40｜交付:`app/qa_service.py`（`ask()` 改造）
  - 目标：让三种场景统一经既有 `anchor.verify` 收口，跨语言不设旁路、不放宽阈值。
  - 实现要点：用 `crosslingual_service.prepare` 替换现有「`expand_terms` 直接并入 `query_terms`」的写法；摘录用**实际命中词项**定位、仍从段落原文逐字截取；每条候选经 `anchor.verify_all`，**无一条 `verified` 的论文整体不进入结果**，全部如此则 `determination=out_of_scope`；`determination=hit` 仍要求 ≥1 条 `verified=true` 摘录；单条 ≤200 字、累计 ≤800 字、引用 ≤20 条、每篇 ≤3 条沿用既有常量；剔除数 >0 且仍有命中时置「部分跨语言结果因无法核对原文被移除」；同一 `(paper,page,para)` 只出现一次；`mode`/`degraded`/`scope`/`groups`/`citations`/`notice`/`record_id` 既有字段语义不变，新增字段按 T112 附加。
  - 验收：跨语言命中引用 `verified` 100%；摘录 100% 为原文连续子串（归一化空白后比较）；仅术语对应而无 `verified` 时判未命中；数值断言仍可在摘录原文找到字面值；引用上限与摘录长度上限未被放宽（`5.2A-13`、`5.2A-14`、`5.2A-15`、`6.4-4`、`6.4-5`）。
  - 验证：`python -m unittest tests.test_crosslingual_e2e tests.test_anchor`；抽样 ≥50 条引用做子串断言（T132）。
  - 回滚：`cross_lingual_bridge=false` 或还原 `ask()` 中检索段即回滚；记录字段为附加。

- [ ] **T112 实现双语框架文本、回答组装与语言能力声明**｜模块:M10 跨语言问答｜依赖:T111、T91、T107｜交付:`core/crosslingual/notice.py`（中英成对模板常量 + `build_notice()`、`build_language_notice()`）、`app/qa_service.py`（组装）
  - 目标：保证框架文本随提问语言、摘录保留原文语言，并在未命中时解释语言能力边界而非只报「未找到」。
  - 实现要点：模板成对（中文/英文各一份），覆盖范围声明、五类命中方式、「术语桥接（非原文）」、缺失说明、建议、模式标识与能力级别；**禁止运行时翻译**，模板缺失回退中文并记诊断码；响应附加 `answer_lang`、`q_lang`、`cross_lingual.{level,enhance_enabled,enhance_used,truncated,degraded_reason}`、`language_notice`、`groups[].hit_mode`、`groups[].points[].lang`、`groups[].points[].bridge{source,terms≤3,note≤120}`；`language_notice` 必含三项统计（已检索论文数、总页数、当前术语表词条数分项）与 ≤3 个未覆盖概念（每个 ≤40 字）及两条建议；**命中且概念在词表/对照覆盖范围内时不展示该提示**；同语言未命中沿用既有文案；组头格式「P1 · 英文论文 · 术语桥接」，同语言结果优先展示。
  - 验收：中文提问英文论文 → 中文框架 + 英文逐字摘录 + 「原文语言：英文」；英文提问中文论文 → 英文框架 + 中文摘录；离线未命中 100% 含三项统计；同一问题在覆盖范围内命中时不出现语言限制提示；桥接说明含「术语桥接（非原文）」且不概括论文观点（`5.2A-4`、`5.2A-9`、`5.2A-16`、`5.2A-17`、`5.2A-22`）。
  - 验证：`python -m unittest tests.test_crosslingual_e2e` 的 `AssemblyTests`、`LanguageNoticeTests`。
  - 回滚：模板与组装为新增分支；`bridge=None` 时仍产出既有中文 `notice`。

- [ ] **T113 前端渲染命中方式、原文语言、桥接说明与语言限制**｜模块:M8 前端界面｜依赖:T112、T60、T61、T69｜交付:`static/js/views/qa.js`、`static/js/components/citation.js`、`static/js/fmt.js`（`fmtLang()`、`fmtHitMode()`）
  - 目标：让用户能一眼区分「提问语言」「原文语言」与「跨语言命中的依据」，并理解未命中原因。
  - 实现要点：组头追加论文主语言与 `hit_mode` 文案（`same_lang`→「同语言」、`lexicon`→「术语桥接」、`paper_parallel`→「论文内双语对照」、`online_enhance`→「在线增强」）；每条 point 旁显示「原文语言：英文／中文／中英混排」；`points[].bridge` 以折叠区展示「提问用语 → 原文用语（来源：用户词条／内置词表／论文内对照／在线增强）」并标「术语桥接（非原文）」；`out_of_scope` 且有 `language_notice` 时展示三项统计与两条建议，命中时不展示；引用徽标追加语言后缀；语言与命中方式中文文案集中在 `fmt.js`，禁止各视图各写一套；全部经 `dom.el()`/`textContent` 渲染。
  - 验收：中文提问英文论文时组头与摘录旁标注正确；桥接折叠区可展开且标注「非原文」；未命中时可见论文数/页数/词条数；同一段落只渲染一次；无 `innerHTML` 拼接（`5.2A-16`、`5.2A-17`、`5.2A-18`、`5.2A-9`）。
  - 验证：手工走查 + `python -m unittest tests.test_zero_deps`；`grep -n "innerHTML" static/js/views/qa.js` 无命中。
  - 回滚：新增渲染块可整段移除；旧字段渲染路径不变。

- [ ] **T114 写入跨语言问答留痕与服务日志字段**｜模块:M10 / M4｜依赖:T111、T93、T04｜交付:`app/qa_service.py`（记录写入）、`infra/logger.py`/调用点（结构化字段）
  - 目标：使每次跨语言问答可复现、可对账，且日志不含正文与凭证。
  - 实现要点：写 `q_lang`、`answer_lang`、`scope_langs`、`hit_mode_by_paper`、`bridge_source`、`degraded_reason`、`outbound{assist_chars,enhance_chars}`、`lexicon_version`、`enhance`（P4 前为 `null`）；`outbound` 两项之和 ≤3000；**不写**术语对、句对、候选段落与模型返回正文；记录单条 ≤20 KB；服务日志只追加 `q_lang`、`hit_mode`、`bridge_source`、`outbound_chars`、`degraded`、耗时，**不记问题正文与论文内容**；历史记录零改写。
  - 验收：一次跨语言问答后 9 个字段齐全且与响应一致；`grep` 记录文件不含 `bridge.terms` 全文；日志行不含问题文本；再次问答不改写旧记录（`5.2A-19`、`6.9-6`、`6.10-2`、`6.10-3`、`6.11-8`）。
  - 验证：`python -m unittest tests.test_crosslingual_e2e` 的 `RecordTests`；手工检查 `records/<yyyymm>.jsonl` 与 `logs/server.log`。
  - 回滚：字段为追加；停止写入即回滚，旧记录读取仍按 T93 回退。

### P4 在线跨语言查询增强（T115–T120，开关可回滚）

- [ ] **T115 实现增强开关与四条件门控**｜模块:M9 / M10｜依赖:T37、T98｜交付:`app/config_service.py`（`cross_lingual_enhance` 字段与门控派生）、`web/handler.py`（`PATCH /api/v1/settings` 透传）
  - 目标：默认关闭、用户主动启用才外发，并在离线开启时强制关闭，避免矛盾状态。
  - 实现要点：`config/service.json` 新增 `cross_lingual_enhance:false`（`format_version` 不变，缺失即视为 `false`）；`update_settings` 接受该可选字段，不传即不变；**门控四条件同时成立**才允许请求——① 模型已启用（地址存在 + `last_test.ok`）② `offline=false` ③ 开关为 `true` ④ 本次问答为跨语言；`offline=true` 时**必须同时**把 `cross_lingual_enhance` 置 `false`；不满足时不发请求并返回 `air_gap_reason`（`OFFLINE_ON`/`MODEL_NOT_CONFIGURED`/`MODEL_TEST_FAILED`）；关闭开关或开启离线后**下一次请求立即生效**，无需重启。
  - 验收：默认值为 `false`；开启离线时开关被强制置 `false` 且接口返回一致；四条件任一不满足均无网络调用（以桩计数断言）；`PATCH` 不传该字段时既有设置不变（`5.2A-10`、`5.2A.3-4`、`2.7.6.1`）。
  - 验证：`python -m unittest tests.test_crosslingual_contract tests.test_settings_enhance`；桩替换 `_post` 断言零调用。
  - 回滚：开关置 `false`（或删除字段，缺失即 `false`）即回滚，无需数据修复。

- [ ] **T116 实现 `enhance_terms` 增强请求与严格解析**｜模块:M9 可选模型访问｜依赖:T115、T15、T04｜交付:`infra/llm_client.py`（`enhance_terms()`、`ENHANCE_TIMEOUT_MS=8000`、`_parse_strict_terms()`）
  - 目标：把「问题 + 必要术语」转为检索用语，且产物只能用于本地召回。
  - 实现要点：分段超时——连接 ≤2000 ms + 读取 ≤6000 ms，合计硬上限 8000 ms；载荷仅含 `question`（≤500 字，**不截断**）与 ≤16 组必要术语（每组 ≤80 字），序列化后计入外发字数，**≤3000 字**；超限时先减 `terms`，仍超限则放弃本次增强并降级（不得截断问题）；**禁止外发**整篇论文、文件名、本机路径、批次全量文本、其他论文内容、词表全量、凭证；严格要求返回 `{"terms":["…"]}`，拒绝自由文本、Markdown 代码块包裹与解释性前后缀；`terms` 必须为字符串数组、≤16 项、去重（大小写不敏感）、每项 1–40 字、仅拉丁字母/数字/连字符/空格（**不接受中文词项**）、剔除停用词；超限截断至 16，类型不符或不可解析按失败处理；失败抛 `AppError`、**不重试、不缓存失败**；只记 `{used, ok, duration_ms, code}` 与外发字数，不记正文。
  - 验收：载荷字数 ≤3000 且无文件名/路径/整篇文本；返回合法 JSON 时得到 ≤16 个合规词项；返回自由文本或 Markdown 时被判不可解析；401/403 → `E_MODEL_UNAUTHORIZED`，超时/连接失败 → `E_MODEL_UNAVAILABLE`；离线开启时抛 `E_OFFLINE_BLOCKED` 且零网络调用（`5.2A-10`、`5.2A-11`、`5.2A-12`、`6.11-9`、`6.9-6`）。
  - 验证：`python -m unittest tests.test_enhance_budget`（T127），全部使用进程内 `unittest.mock` 替换 `_post`，不访问真实模型。
  - 回滚：不调用 `enhance_terms` 即回到离线手段；函数新增不影响 `complete()`。

- [ ] **T117 实现额度共享、首段预算与降级标识**｜模块:M10 / M9｜依赖:T116、T40、T112｜交付:`app/crosslingual_service.py`（等待预算）、`app/qa_service.py`（降级与额度）
  - 目标：在「首段 ≤5 s」与「增强 8 s 超时」同时成立时给出确定行为，并如实标注降级原因。
  - 实现要点：同一次问答内 `enhance_chars + assist_chars ≤ 3000`，增强已用 X 时辅助理解可用额度为 `3000 − X`，不足则放弃辅助理解并降级为检索摘录（在 `notice` 说明），**不得突破上限**；首段预算取小——离线通道已产出 ≥1 条 `verified` 时同步等待上限 `min(8000, 5000 − 已耗时)`，否则等满 8000 ms；提前返回时 `degraded=false`、`enhance.used=false`、`enhance.code="ENHANCE_BUDGET_EXCEEDED"`，提示「本次结果来自离线手段」；超时/未授权/不可解析时 `degraded=true`、`degraded_reason="cross_lingual_enhance"`、`notice="跨语言增强不可用，已改用本地有限术语表检索"`，**不重试**；`degraded_reason` 与辅助理解的 `assist` 分别记录，互不覆盖；降级不改变 HTTP 状态（仍 200），不降低引用校验与摘录上限。
  - 验收：离线已有命中时增强最多等待 `5000 − 已耗时` 并如实标注 `ENHANCE_BUDGET_EXCEEDED`；离线无命中时等满 8 s；超时后本次结果仍含 `verified=true` 摘录；额度不足时辅助理解被放弃且 3000 字上限未被突破；`degraded_reason` 二值可区分（`5.2A-11`、`5.2A-20`、`4.1.9`、`2.7.6.3`）。
  - 验证：`python -m unittest tests.test_enhance_budget` 的 `BudgetTests`、`QuotaShareTests`；mock 时钟构造已耗时 >5 s 分支。
  - 回滚：关闭增强开关即回到纯离线路径，预算逻辑不参与。

- [ ] **T118 升级能力派生为在线增强并实现降级状态机**｜模块:M10｜依赖:T115、T94、T37｜交付:`app/capability_service.py`（`level` 派生扩展）、`app/crosslingual_service.py`（`degraded` 状态）
  - 目标：让「能力级别」随配置即时变化，并把「关闭增强／增强失败／恢复」表达为明确状态迁移。
  - 实现要点：`level` 三档派生——`offline=true` 或模型未启用 → `offline_limited`；模型已启用 ∧ 离线关闭 ∧ 增强开关开 → `online_enhanced`；模型已启用 ∧ 离线关闭 ∧ 开关关 → `offline_limited` + `enhance_available=true`；每次请求即时派生、**不缓存、不落盘**；状态机 `OfflineLimited ↔ OnlineEnhanced ↔ EnhanceDegraded`：增强超时/未授权/不可解析 → `EnhanceDegraded`（仅本次回答，不缓存失败、不重试），下一次问答可重试，关闭增强或开启离线 → `OfflineLimited`；能力级别只影响召回广度，不影响引用有效性与摘录上限；与 2.6.3 兜底矩阵的 `degraded=true` 仍返回 200。
  - 验收：三种配置组合分别返回预期 `level` 与 `enhance_available`；增强失败后当次 `degraded=true`，下一次仍会重试；关闭开关后 `level` 立即回落且无需重启；配置损坏时返回最保守能力不报 5xx（`5.2A-8`、`5.2A-10`、`5.2A-11`、`2.7.8`）。
  - 验证：`python -m unittest tests.test_crosslingual_contract` 的 `CapabilityStateTests`。
  - 回滚：能力派生为只读函数；删除 `online_enhanced` 分支即回到 P1 口径。

- [ ] **T119 记录增强调用留痕**｜模块:M9 / M10｜依赖:T116、T35、T04｜交付:`app/qa_service.py` 或 `app/crosslingual_service.py`（`repo.append_record` 写入 `model_call`）
  - 目标：满足模型调用可审计，且不落外发正文与返回正文。
  - 实现要点：每次增强请求结束（成功/失败均记）写 `{type:"model_call", purpose:"cross_lingual_enhance", occurred_at, outbound_chars, status, duration_ms, code}`；`outbound_chars` 与 `outbound.enhance_chars` 口径一致；**不记**请求正文、返回正文、凭证与论文内容；失败不写错误堆栈明文；记录随既有记录保留期管理与清理入口。
  - 验收：成功与失败各产生 1 条记录且字段齐全；记录文件中无问题原文与模型返回；`outbound_chars ≤3000`；记录类型可被既有记录筛选接口识别（`6.9-6`、`5.2A-19`、`4.3.11`）。
  - 验证：`python -m unittest tests.test_enhance_budget` 的 `ModelCallTraceTests`。
  - 回滚：停止写入即回滚；不影响问答结果。

- [ ] **T120 前端增强开关、门控原因与双标识**｜模块:M8 前端界面｜依赖:T118、T60、T69、T74｜交付:`static/js/views/settings.js`（增强开关）、`static/js/views/qa.js`（问答头标识）
  - 目标：让用户明确知道增强是否启用、为何不可用，以及「增强」与「辅助理解」是两个独立标识。
  - 实现要点：设置页在模型配置区下方展示增强开关，默认关闭；四条件不满足时置灰并显示 `air_gap_reason` 中文说明（未配置或未通过测试／离线模式已开启／需主动启用）；开启离线时开关同步置灰并关闭；问答页头部在 `cross_lingual.enhance_enabled` 时显示「跨语言查询增强：已启用」，与 `mode=assist` 的「辅助理解模式」**同时可见、互不替代**；降级时显示「跨语言增强不可用，已改用本地有限术语表检索」；能力与词表数据不写 `localStorage`。
  - 验收：四条件各缺一项时开关置灰且原因正确；离线开启后刷新页面开关为关闭；一次回答中「辅助理解模式」与「跨语言查询增强：已启用」可同时出现；降级提示与 `degraded_reason` 对应；无 `innerHTML` 拼接（`5.2A-10`、`5.2A-18`、`2.7.6.5`）。
  - 验证：手工走查四类门控 + `python -m unittest tests.test_zero_deps`。
  - 回滚：隐藏开关与标识即回滚；服务侧开关仍默认 `false`。

### 阶段 9 验证与验收（T121–T133）

- [ ] **T121 编写语言判定单元测试**｜模块:测试｜依赖:T91、T92｜交付:`tests/test_lang.py`
  - 目标：用纯函数用例锁死判定口径与「不读外部状态」的约束。
  - 实现要点：覆盖纯中/纯英/混合（45:55、50:50、70:30 边界）/仅数字符号（`F1?`、`2024`、`α=0.05`）/显式指定（中英各若干短语）/拒答短语/论文抽样（首页+每 20 页+末页）/段落 `mixed` 判定；断言 `q_lang`、`answer_lang`、`ratio`、`is_mixed`、`overridden`、`refuse_translation`。
  - 验收：`python -m unittest tests.test_lang` 全绿；同一输入 100 次结果一致；显式指定只改 `answer_lang`；`undetermined` 分支存在（`5.2A-1`、`5.2A-2`、`5.2A.3-9`）。
  - 验证：`python -m unittest tests.test_lang`。
  - 回滚：测试文件可独立删除，不影响运行代码。

- [ ] **T122 编写术语表单元测试**｜模块:测试｜依赖:T96–T100｜交付:`tests/test_lexicon.py`
  - 目标：覆盖词表 CRUD、校验、上限、冲突、版本、留痕与快照一致性。
  - 实现要点：内置表合法性与 ≤2000；匹配双向与最长匹配；五类非法词条各自 `detail.sub`；第 2001 条拒绝；与内置同键 `shadowed_builtin`；同 `zh` 更新合并 `en`；`version` 单调递增；留痕前后值完整；写失败快照不更新；历史 QARecord 不被改写；备份往返后词条可用。
  - 验收：`python -m unittest tests.test_lexicon` 全绿；五类错误子码齐全；留痕 5000 条截断生效（`6.11-1`、`6.11-3`、`6.11-6`、`6.11-7`、`6.11-8`、`5.2A-21`）。
  - 验证：`python -m unittest tests.test_lexicon`。
  - 回滚：测试文件独立。

- [ ] **T123 编写论文内对照抽取单元测试**｜模块:测试｜依赖:T105、T106｜交付:`tests/test_alignment.py`
  - 目标：锁死五类来源的识别边界、置信度分层与「不得越界」约束。
  - 实现要点：五类来源各 ≥3 样例（正例 + 边界 + 反例）；置信度 0.9/0.8/0.7/0.65/0.6；术语对 200、句对 50 截断与 `by_source.dropped`；`absent`/`partial` 分支；无 `page/para` 丢弃；句对不构成命中证据；不跨论文合并；不抽参考文献/页眉页脚/公式块。
  - 验收：`python -m unittest tests.test_alignment` 全绿；每条对照可定位；同一 `(paper,page,para)` 不重复（`5.2A-7b`、`6.11-5`、`2.7.3.2`、`2.7.3.3`）。
  - 验证：`python -m unittest tests.test_alignment`。
  - 回滚：测试文件独立。

- [ ] **T124 编写跨语言排序与不变量单元测试**｜模块:测试｜依赖:T103、T108、T109｜交付:`tests/test_crosslingual_rank.py`
  - 目标：用纯函数证明「32 截断、β 融合、`bridge=None` 等价、六条不变量、命中方式顺序」。
  - 实现要点：配额与截断顺序；`bridge=None` 与基线的 `score`/`factors` 逐项相等；同语言段落桥接分为 0；同语言分数只增不减；同一段落只一条；`hit_mode` 与来源一致；锚点归类 `same_lang` + `bridge_source=anchor`；单遍扫描计数器断言。
  - 验收：`python -m unittest tests.test_crosslingual_rank` 全绿；扩展词项 ≤32；`bridge=None` 等价性 0 差异；段落遍历次数不随扩展词项数增长（`5.2A-6`、`5.2A-13`、`5.2A-20`）。
  - 验证：`python -m unittest tests.test_crosslingual_rank`。
  - 回滚：测试文件独立。

- [ ] **T125 编写接口 33–38 契约测试并更新既有路由断言**｜模块:测试｜依赖:T94、T100、T107、T110、T115｜交付:`tests/test_crosslingual_contract.py`、`tests/test_api_contract.py`（路由数 32 → 38）
  - 目标：以契约方式锁定新增接口与既有接口增量字段，且不破坏既有语义。
  - 实现要点：接口 33 字段与「配置损坏不返回 5xx」；接口 34–37 的筛选/分页/五类错误映射/`confirm` 428/内置只读；接口 38 三态与 ≤16 KB；接口 12 的 `answer_lang`/`cross_lingual`/`language_notice`/`hit_mode`/`lang`/`bridge`；接口 27 的 `cross_lingual_enhance` 可选字段；既有 `test_public_route_set_matches_design` 的 `len(actual)==32` 与 `ROUTER.count()==32` 更新为 **38**，并保留「内部路由默认隐藏」断言。
  - 验收：`python -m unittest tests.test_crosslingual_contract tests.test_api_contract` 全绿；路由总数 38；旧字段语义断言未改动；错误码未新增（仅 `detail.sub`）（`2.2.2` 接口 33–38、`5.2A-18`、`5.2A-19`、`5.2A-21`）。
  - 验证：`python -m unittest tests.test_crosslingual_contract tests.test_api_contract`。
  - 回滚：契约测试独立；路由数断言随接口增删同步。

- [ ] **T126 编写跨语言端到端测试**｜模块:测试｜依赖:T111、T112、T113｜交付:`tests/test_crosslingual_e2e.py`
  - 目标：覆盖六条主干路径的完整问答链路。
  - 实现要点：中文提问英文论文、英文提问中文论文、同语言、混合语言批次、离线未命中、增强失败降级；断言 `verified` 100%、摘录为原文连续子串、未命中 100% 含三项统计、能力与模式标识同时可见、同一段落只出现一次。
  - 验收：`python -m unittest tests.test_crosslingual_e2e` 全绿；六条路径均有用例；未命中无编造内容（人工复核 ≥20 条）（`5.2A-4`、`5.2A-5`、`5.2A-9`、`5.2A-14`、`5.2A-16`）。
  - 验证：`python -m unittest tests.test_crosslingual_e2e`。
  - 回滚：测试文件独立。

- [ ] **T127 编写增强预算与产物边界测试**｜模块:测试｜依赖:T116、T117、T119｜交付:`tests/test_enhance_budget.py`
  - 目标：以本地桩验证 8 s 超时、首段取小、3000 字熔断与「增强产物只进检索」。
  - 实现要点：socket 超时 mock 覆盖连接/读取两段；首段预算两分支；额度不足放弃辅助理解；3000 字熔断先减 `terms` 再放弃；严格 JSON 解析失败；自由文本/Markdown 拒绝；增强词项不出现在 `points[].text`、`quote`、`notice` 的原文位置；失败不重试、不缓存；`degraded_reason` 二值区分。
  - 验收：`python -m unittest tests.test_enhance_budget` 全绿；全部用例零真实网络；摘录中不含增强词项文本（`5.2A-10`、`5.2A-11`、`5.2A-12`、`2.7.6.4`）。
  - 验证：`python -m unittest tests.test_enhance_budget`。
  - 回滚：测试文件独立。

- [ ] **T128 构造跨语言人工标注集**｜模块:测试｜依赖:T76、T106、T98｜交付:`tests/fixtures/crosslingual/*.jsonl`（`z2e.jsonl`、`e2z.jsonl`、`same.jsonl`、`miss.jsonl`）、`tests/fixtures/crosslingual/README.md`
  - 目标：为 5.2A-24 提供冻结、可复现、可人工复核的评测基线。
  - 实现要点：字段 `id/question/direction/paper_ids/gold/accept/covered/expect_mode/note`；规模——中→英 ≥50、英→中 ≥50、同语言回归 ≥30（中英各 ≥15）、未命中子集 ≥20；覆盖 ≥5 篇论文（英文 ≥3、中文 ≥2）；`covered` 占比 ≥50%；每题唯一 `gold` 与 ≥1 条 `accept`；第二人复核后冻结，新增题目不改动已冻结题。
  - 验收：四个文件题数与分布达标；每行可被 `json.loads`；`gold` 均落在 `accept` 内；方向与论文语言匹配；未命中子集不含可接受段落（`5.2A-24a`、`5.2A-24b`）。
  - 验证：`python -m unittest tests.test_crosslingual_fixtures`（校验器）或一次性脚本断言题数与字段。
  - 回滚：测试资源独立，不进入运行目录。

- [ ] **T129 实现离线评测脚本并达成双向指标**｜模块:测试｜依赖:T128、T111、T112、T103｜交付:`tests/eval_crosslingual.py`（`--set offline`）
  - 目标：用标注集量化离线跨语言 top-1 能力并输出可归档报告。
  - 实现要点：逐题调用 `crosslingual_service` + `qa_service` 的纯函数链路（无需真实模型）；判定 `top-1` 命中 `accept`；统计 `covered` 子集命中率、双向偏差、未命中声明率、引用有效率、`hit_mode` 正确率；输出 JSON 报告（逐题 `hit/miss`、`hit_mode`、`latency_ms`、失败原因分布）与汇总表。
  - 验收：离线中→英 ≥60%、英→中 ≥60%；`covered=true` 子集 ≥80%；双向偏差 ≤20 个百分点；未命中声明率 100%；引用抽样 ≥50 条 `verified` 100%（`5.2A-24`、`5.2A-5`、`5.2A-9`）。
  - 验证：`python -m tests.eval_crosslingual --set offline`；报告 JSON 归档到评审记录。
  - 回滚：评测脚本独立；未达标则回退 `bridge` 并保留同语言能力。

- [ ] **T130 实现在线评测并达成 ≥85%**｜模块:测试｜依赖:T129、T116、T117｜交付:`tests/eval_crosslingual.py`（`--set online`）
  - 目标：在启用增强的同一标注集上量化在线 top-1，并验证降级不影响引用有效性。
  - 实现要点：在线集在**本地桩**或用户显式启用的真实配置下各跑一次；桩需返回合法 `{"terms":[...]}`；记录增强耗时、降级次数、外发字数；统计 top-1、双向偏差、引用有效率、增强产物是否进入正文（应为 0）。
  - 验收：在线 top-1 ≥85%；外发 ≤3000 字/次；超时分支自动降级且结果仍可校验；报告中无模型返回正文（`5.2A-24`、`5.2A-10`、`5.2A-12`）。
  - 验证：`python -m tests.eval_crosslingual --set online`；桩与真实配置各留一份报告。
  - 回滚：关闭增强开关即回到离线口径，评测仍可运行。

- [ ] **T131 验证性能预算与「不重复全量扫描」**｜模块:测试｜依赖:T108、T110、T111、T116｜交付:`tests/` 计时脚本与指标记录
  - 目标：证明跨语言未突破既有预算，且扩展词项不放大扫描遍数。
  - 实现要点：离线跨语言问答端到端 ≤3 s（p95），服务端检索 ≤1.5 s；在线首段 ≤5 s、完整 ≤15 s；语言判定 ≤5 ms、词表热 ≤20 ms/冷 ≤120 ms、对照装载 ≤30 ms/篇、扩展构造 ≤15 ms、融合 ≤300 ms、摘录+校验 ≤200 ms；注入计数器断言 `rank` 调用次数 = 论文数、段落遍历次数不随扩展词项数增长；内存增量 ≤64 MB。
  - 验收：各分项与整体指标达标；5 篇论文 32 词项场景下服务端 ≤1.5 s；扫描遍数恒定；超预算时按配额截断并标注 `truncated`（`5.2A-20`、`4.1.8`、`4.1.9`、`2.7.12`）。
  - 验证：计时脚本输出 p50/p95 与计数断言；结果写入评审记录。
  - 回滚：指标不达标时先降 `bridge` 配额或关闭增强，功能仍可用。

- [ ] **T132 执行十锚点不回归与零依赖机检**｜模块:交付评审｜依赖:T131、T90、T89｜交付:`tests/test_zero_deps.py`（扩展断言）、评审记录
  - 目标：证明新增能力未破坏既有十条可验证性锚点与零依赖红线。
  - 实现要点：逐条复核 2.6.4 十锚点（引用回溯、超域拒答、幂等、原子写、无 PDF 原文、监听范围、路径穿越、凭证不外泄、零第三方依赖、卡片落盘后可见），并新增 3 条——跨语言摘录逐字、未命中语言声明、扩展上限与单次扫描；机检断言：无 `requirements.txt`/`pyproject.toml`/`package.json`/`node_modules/`/`dist/`/`*.min.js`，后端 import 仅标准库或本仓库，前端无 `http(s)://` 外链、无 `innerHTML` 拼接；`bilingual.json` 不含连续 >200 字非段落文本；`lexicon-changes.jsonl` 与 QARecord 无凭证。
  - 验收：13 条锚点全部通过并附命令与输出摘要；零依赖机检通过；新增文件不含整篇译文；监听仍仅回环（`2.6.4`、`4.6.3`、`5.1.1-18`、`4.3.12`、`5.2A-13`、`5.2A-14`、`5.2A-20`）。
  - 验证：`python -m unittest tests.test_zero_deps`；十锚点脚本逐项执行。
  - 回滚：仅测试与文档变更，不影响运行代码。

- [ ] **T133 归档阶段 9 验收并更新覆盖对照**｜模块:交付评审｜依赖:T121–T132｜交付:评审记录（命令、报告 JSON、指标表）、`tasks.md` 覆盖对照表增补
  - 目标：形成可复核的增量验收结论，并保持需求与任务的可追溯性。
  - 实现要点：汇总 P1–P4 各阶段回归门结果（P1 同语言 30 题一致、P2 词条 CRUD 与历史不变、P3 六不变量与离线 ≥60%/覆盖 ≥80%、P4 三分支降级与外发 ≤3000/在线 ≥85%）；登记未达标项与整改任务编号；在覆盖对照表追加「5.2A 跨语言概念问答」「6.11 跨语言术语表」两行；在变更记录登记本次增量。
  - 验收：四道回归门均有结论与证据路径；未通过项有跟进编号；覆盖对照与变更记录已更新；**未修改 T01–T90**（`5.2A-24`、`2.7.14.2`）。
  - 验证：人工评审 + `git diff --stat`（或文件清单比对）确认仅新增；`grep -c "T9[1-9]\|T1[0-3][0-9]" tasks.md` 计数符合预期。
  - 回滚：文档变更可单独回退，不影响代码。

---

## 阶段 10：双语输出（增量，28 项）

> 上游依据：`spec.md` 5.2B（5.2B.1 二十四条业务规则、5.2B.2 引用专项十条、5.2B.3 时序图、5.2B.4 十二项异常）、6.12（双语输出设置 9 条）、6.13（译文缓存 11 条）、第 7 章 r4 定稿、第 8 章 r4 一致性修正；`design.md` 2.8（2.8.0–2.8.16 共 17 节）、2.2.2（接口 39–41）、2.3.2（`batches/<bid>/translations/` 布局与容量行）、2.6.3（8 条双语兜底分支）、第三章 r5 变更记录。
>
> **增量原则**：不修改、不重排、不删除 T01–T133；全部为「新增文件 + 可选字段」；`card.json` / `table.json` / `QARecord` / `service.json` 的 `format_version` **不升版**；旧记录、旧卡片、旧表格缺 `translation*` 字段一律按「缺失即 `absent`」解释，不回填、不迁移、不写放大（design 2.8.0.1 B7、2.8.4.3）。
>
> **作用域**：只作用于「已生成结果」的呈现层（卡片栏目要点、问答答案要点与结论、对比表单元格与口径备注、引用摘录）。检索路径 `core/retrieval/*` 与引用校验 `core/anchor.py` **零改动**（design 2.8.0.1 B3/B4、2.8.2.2 N1/N2）。
>
> **三条总纲（任何实现细节不得违反）**：① 原文是唯一事实来源，`quote` / `item.text` / `cell.text` 只由 `excerpt.clip + anchor.verify_all` 产出，翻译路径对它们**只读**；② 译文是后置增强，只在引用校验与主结果组装**之后**附加，不参与命中、排序、校验、页码段落计算；③ 失败一律降级、不减少任何东西——原文、条目数、引用条数、定位三元组与「无翻译时」逐项相等（design 2.8 引言）。

### 10.0 现状基线、执行顺序与待确认取舍

**代码基线（2026-11-19 实测）**：P1/P2 已完成（`core/lang.py`、`app/capability_service.py`、`app/lexicon_service.py` 与接口 33–37 已落地）；`tests/test_api_contract.py` 中 `EXPECTED_ROUTES` 为 **37 条公开路由**，`ROUTER.count()` = 37、`ROUTER.count(include_internal=True)` = 38（唯一 internal 为 `GET /api/v1/storage/records`）；**P3（T103–T114）尚未实施**，接口 38 `/alignment` 未注册。

**与阶段 9（P3）的执行顺序建议**：本阶段**不依赖**跨语言召回，只作用于已生成结果的呈现层，两种顺序均可独立上线、独立回滚（design 2.8.0.1 B6）。

| 顺序 | 建议 | 对 P3 的兼容要求 |
| --- | --- | --- |
| 双语先于 P3 | 推荐。此时 `qa_service.ask()` 仍是同语言单通道，装配点最干净；T143 的接口编号与路由计数基线为 37/38，T160 统一改写为 40/42 | 日后 P3 改造 `ask()` 时必须保留 `points[].translation` 与 `citations[].quote_translation` 等子键，只能新增 `hit_mode` / `lang` / `bridge`，**不得重建 `groups` 结构** |
| P3 先于双语 | 可行。此时 T111/T112/T114 已落地 | 双语装配必须固定在 `groups` / `citations` 完成之后、`append_record` 之前的**同一单点**；只做 `dict[key] = 派生值`，不得覆盖 `points[].text`、不得改写 `cross_lingual` / `language_notice` / `hit_mode` / `bridge`；`translation_summary` 与 P3 字段**并列**而非嵌套；`outbound` 中译文用量使用独立键 `translate_chars`，不改写 `assist_chars` / `enhance_chars` 语义 |
| 并行 | 不推荐 | `app/qa_service.py`、`web/handler.py`、`tests/test_api_contract.py` 三处必然冲突；若并行须先约定装配点与断言写法（`EXPECTED_ROUTES` 改用集合长度推导，禁止硬编码数字） |

**同文件重叠清单（阶段 9 ↔ 阶段 10）**：`app/qa_service.py`（T111/T112/T114 ↔ T144/T147）、`web/handler.py`（T107 接口 38 ↔ T143 接口 39–41）、`tests/test_api_contract.py`（T125 的 32→38 ↔ T160 的 37→40/42）、`app/repo.py`（T106 ↔ T136）、`app/config_service.py`（T115 ↔ T137）。`app/card_service.py`、`app/compare_service.py`、`app/ingest_service.py` 无实质重叠。

**系统红线（本阶段必须继续满足）**：仅 Python 标准库；原生前端、零依赖零构建；**不新增错误码**，一律既有码 + `detail.sub`（design 2.8.0.2、2.8.8.5）；写操作走 `WRITER.run_sync` + `atomic_write_bytes`；前端禁用 `innerHTML` 拼接；不生成/改写论文正文；不提供全文翻译入口。

**已定稿参数（任务验收必须逐项对齐，不得改写）**

| 参数 | 值 | 出处 | 落点 |
| --- | --- | --- | --- |
| 目标语言 | 恒为 `zh` | 6.12-2 | `core/translation/__init__.py:TARGET_LANG` |
| 默认开关 | **开启** | 5.2B.1-5、7.1-1 | `service.json:translation_enabled` 缺省 `true` |
| 引用译文默认态 | **收起**（仍生成、计量、写缓存） | 5.2B.1-19、7.1-2 | `bilingual.js` 引用块 `defaultOpen=false` |
| 其余三处默认态 | 展开 | 5.2B.1-19 | 卡片 / 问答要点 / 对比单元格 |
| 单次外发 / 单段 / 单条译文 | ≤3000 / ≤1500 / ≤400 字 | 5.2B.1-9、5.2B.1-10、2.8.0.2 | `prompt` / `quota` |
| 单任务累计 / 次数 | ≤9000 字、最多 3 次外发 | 5.2B.1-9、5.2B.4-9 | `TranslationBudget` |
| 单次回答（其中引用）/ 单卡 / 单表 | ≤1600（≤1200）/ ≤3000 / ≤6000 字 | 5.2B.1-10、5.2B.2-7 | `DisplayQuota` |
| 硬超时 | 8000 ms（连接 3000 / 读取 5000），**零重试** | 5.2B.1-11 | `llm_client.translate()` |
| 缓存容量 | 单批次 20 MB / 工作区 200 MB，LRU 清理 | 6.13-4、7.1-3 | `repo` + `workspace_service` |
| 缓存边界 | 内容哈希去重、不跨批次复用、备份不含独立译文缓存 | 6.13-1/5/9 | 路径含 `bid`、导出白名单排除 |

**批次与依赖总览**

| 批次 | 名称 | 任务 | 数量 |
| --- | --- | --- | --- |
| D1 | 地基：文本处理、配额对象、分片缓存、配置与能力 | T134–T137 | 4 |
| D2 | 服务与接口：提示词、解析校验、外发通道、plan/fill、接口 39–41 | T138–T143 | 6 |
| D3 | 集成：问答、速查卡、对比表、老数据与零改动保护 | T144–T147 | 4 |
| D4 | 前端：双语组件、引用折叠、三视图布局、设置与存储、补译流程 | T148–T151 | 4 |
| D5 | 验证：单测、失败矩阵、七项单列专项验收、契约同步、性能与评审 | T152–T161 | 10 |

**需用户确认的取舍（不阻塞任务执行，均给出本清单采用的默认方案）**

| # | 取舍点 | 本清单采用 | 若另有取舍的影响面 |
| --- | --- | --- | --- |
| C1 | 路由计数口径：设计 2.8.11 写「`include_internal=True` 计数 41、默认 40」，但同时写明「共 4 个方法端点且 internal 由 1 条增至 2 条」。按端点实数：基线 38 + 4 = **42**（公开 40、internal 2） | 以端点实数 **40 / 42** 为准；`EXPECTED_ROUTES` 长度 40、`ROUTER.count(include_internal=True)` 42，并登记 design 2.2.2 / 2.8.11 的「41」为「接口编号数」而非注册端点数 | 若坚持 41，只能把接口 39 的 GET/PATCH 合并计 1 条，但 `Router` 以 `(method, path)` 注册，无法成立；须回设计阶段更正注记 |
| C2 | 一次请求携带 1 段还是 2 段（design 2.8.0.4 Q1） | **最多 2 段、合计 ≤3000 字**；段是解析与失败隔离的最小批次，不是请求边界 | 若改为 1 段，则「9000 字 / 3 次」实际只能用到 4500 字，需同步下调 |
| C3 | 用户手动「补译」是否占用原任务 3 次额度（Q2） | **独立补译任务、独立 3 次额度**；同一槽位展示仍受 400 / 1600 / 1200 / 3000 / 6000 约束 | 若共用额度，重试会挤占首次翻译，需在 UI 明示剩余次数 |
| C4 | 9000 字是否包含辅助理解与跨语言增强外发（Q3） | **只统计译文用途**；辅助理解与增强沿用既有单次 3000 口径 | 若合并统计，「辅助理解 + 译文」问答会提前触发截断 |
| C5 | 离线降级时是否展示术语对照（Q5） | **不展示**，仅一次性「离线模式：未生成译文（原文为准）」；术语对照能力留待后续（spec 5.2B.1-7 为「最多 5 组」的许可，非强制） | 若需该能力，须新增 `core/translation/gloss.py` 与前端区块，并新增「术语对照（非译文）」标注 |

> 另有两项设计已给默认值但需在评审时确认：译文缓存计入 2 GB / 300 MB 配额（Q4，本清单采用「计入」，`translation_cache_stats()` 单独暴露分摊）；引用 1200 字为 1600 字的**子额度**（design 2.8.9.2，二者非相加为 2800）。

### D1 地基（T134–T137）

- [ ] **T134 建立译文文本处理与九态常量**｜模块:M11 双语输出｜依赖:T01、T91
  - 目标：以纯函数固化「归一化 / 内容哈希 / 源语言判定 / 是否应译 / 数值集合 / 字数」，并把九种译文状态与中文文案收敛到单一来源。
  - 改动文件：新建 `core/translation/__init__.py`（`TARGET_LANG="zh"`、`NORMALIZER_VERSION`、`STATUS_ABSENT/SKIPPED/PENDING/OK/FAILED/TIMEOUT/QUOTA_EXCEEDED/DROPPED/STALE`、`STATUS_LABELS`）；新建 `core/translation/text.py`。
  - 实现要点：
    1. `normalize_source(text)`：Unicode NFKC → 去零宽字符与软连字符 → 空白折叠为单空格 → 去首尾；**不改大小写、标点与数字形态**（design 2.8.3.5）。
    2. `text_hash(text) -> "sha256:<hex>"`，对 `normalize_source` 结果取 SHA-256（2.8.3.3）。
    3. `detect_source_lang(text)` 复用 `core/lang.py` 的 CJK / 拉丁计数，返回 `zh|en|mixed|undetermined`；`should_translate(text, lang)` 对 `zh`、`undetermined`、纯数字/符号、字符数低于下限返回 `False`（2.8.8.4、2.8.14.1 第 10 项）。
    4. `numeric_tokens(text)` 抽取整数、小数、百分比、区间、`p<0.001`、`n=48` 等字面值，**不换算、不取整**（5.2B.1-14）。
    5. `chars(text)` 按字符计数（中文 1 字计 1）；模块内禁止 `open`/`os`/`urllib`/`json` 写入（2.8.1.2 分层禁令）。
  - 验收：`normalize_source("Ａ  test\u200b\n") == "A test"`；同一文本 `text_hash` 100 次一致、大小写不同的两段哈希不同；中文文本 `detect_source_lang=="zh"` 且 `should_translate==False`；`numeric_tokens("准确率 92.3%，p<0.001，n=48")` 集合等于 `{"92.3%","0.001","48"}`；九态常量数量为 9 且 `STATUS_LABELS` 覆盖全部（5.2B.1-24(a)）。
  - 回滚/风险：新增模块，未被引用前零影响；`normalize_source` 算法变更会使全部缓存键失效，必须以 `NORMALIZER_VERSION` 显式升版并在 T158 清理一次缓存。

- [ ] **T135 定义翻译槽位、展示配额与外发预算**｜模块:M11 双语输出｜依赖:T134
  - 目标：把「哪个字段要译、按什么顺序译、还能译多少」固化成可单测的对象，并保证外发预算与展示配额是两个独立计数器。
  - 改动文件：新建 `core/translation/quota.py`（`build_slot_id()`、`parse_slot_id()`、`plan_order()`、`class TranslationBudget`、`class DisplayQuota`）。
  - 实现要点：
    1. slot 结构 `{slot_id, kind, owner, field, source_text, src_lang, dst_lang, char_count, order}`；`slot_id` 可逆：`card:<section>:<i>`、`qa:<group>:<item>`（结论段 `qa:result`）、`table:<row>:<col>`（备注 `table:caveat:<i>`）、`citation:<cid>`（2.8.3.2）。
    2. `TranslationBudget(max_chars=9000, max_calls=3)` 只统计 `source_text` 字数与 `translate()` 调用次数；`DisplayQuota(item=400, answer=1600, citation=1200, card=3000, table=6000, request=3000, segment=1500)` 只统计译文 `chars`（2.8.9.2、2.8.3.1）。
    3. 消费顺序：按 `order` 升序；先判展示配额、再判缓存命中、最后判外发预算；**超限只打状态、不中断遍历**（2.8.9.1）。
    4. 超限一律返回 `quota_hit` 键，取值集合固定为 `task_chars|task_calls|item|answer|citation|card|table`（2.8.14.1 第 9 项）。
    5. 引用 1200 字为 1600 字的**子额度**（计入总量、不额外加成）；单条超 400 字截断并置 `truncated=true` 且仍为 `ok`（2.8.9.2）。
  - 验收：九项常量与 spec 6.12-9 逐项相等且与 `quota.py` 单一来源（无第二处硬编码）；`parse_slot_id(build_slot_id(...))` 四型往返一致；20 条各 400 字卡片条目 → 前 7 条 `ok`、其余 `quota_exceeded`，条目总数仍为 20；引用占 1200 字后 answer 剩余额度为 400（子额度成立）；`plan_order` 不改变输入顺序且 `order` 重复时报配置错误。
  - 回滚/风险：纯常量与纯函数；风险是「外发预算与展示配额混用」——T157 必须以「缓存命中不增外发、但消耗展示额度」的用例锁死。

- [ ] **T136 实现译文分片缓存、索引与容量淘汰**｜模块:M3 工作区存储 / M11｜依赖:T134、T07、T08、T12、T36
  - 目标：把译文落盘为 256 分片 + 统计索引，写入原子化且走单写者队列，容量按 LRU 淘汰且永不触碰原文与引用。
  - 改动文件：`app/repo.py`（追加 `translation_shard_path()`、`load_translation_shard()`、`save_translation_shard()`、`load_translation_index()`、`save_translation_index()`、`translation_cache_stats()`）；`infra/store/paths.py`（`translations_dir(bid)`）；`app/workspace_service.py`（`translation_cache` 段 + 导出白名单排除）。
  - 实现要点：
    1. 路径 `batches/<bid>/translations/shards/<bucket>.json`，`bucket = text_hash` 十六进制前 2 位（共 256 个可能）；`load_translation_shard` 的 `bid` 为**必填形参**，从 API 层就无法跨批次读取（2.8.6.4）。
    2. `index.json` 只是统计缓存、不是真相源；计数/字节与分片不符时**以分片为准重建**并记 `translation_index_rebuilt`（2.8.6.2、2.8.7.2）。
    3. 写入经 `WRITER.run_sync` + `atomic_write_bytes`，顺序为「先分片、后索引」；索引写失败不影响译文可用（2.8.6.6）。
    4. 分片 JSON 损坏视为该 bucket 为空并可覆盖重建，记 `translation_cache_corrupt`；不迁移、不修补（2.8.7.2）。
    5. 容量：单批次 ≤20 MB 按 `last_used_at` 升序做条目级淘汰；工作区 >200 MB 按批次 `last_used_at` 整批淘汰 `translations/`，输出 `purged_batches`；淘汰只删 `translations/` 下的文件（2.8.6.5）。
    6. 备份导出白名单**显式排除** `translations/`，导入不校验该目录是否存在（6.13-9、2.8.6.6）。
  - 验收：写入→读取往返对象完全一致（含 `text_hash/src_lang/dst_lang/text/status/engine/chars/translated_at/last_used_at`）；注入非法 JSON 后读取返回空且不抛异常、原分片被覆盖重建；索引条目数与分片不一致时以分片为准且 `entries` 被重建；注入 `os.replace` 失败后旧分片仍可读、无残留 `.tmp`；单批次写满 20 MB 时被淘汰条目的 `last_used_at` 全部早于保留条目；工作区 200 MB 触发时 `purged_batches` 非空且主结果文件零改动；`export_zip` 产物路径中检索不到 `translations/`（5.2B.1-18、6.13-4/7/9）。
  - 回滚/风险：删除 `batches/<bid>/translations/` 即回滚（译文可重算）。风险：Windows 下 `os.replace` 被占用会失败——复用 T07 的 `.bak` 回退，不得静默降级为直接覆盖。

- [ ] **T137 配置开关、四层门控与能力派生**｜模块:M9 / M11｜依赖:T136、T37、T94
  - 目标：新增 `translation_enabled` 配置项（缺省开启、不升版），以固定顺序派生可用性，并把配额数字随能力接口下发，避免前后端各写一套。
  - 改动文件：`app/config_service.py`（`_default_service()`、`get_settings()`/`update_settings()`、新增 `translation_gate()`）；`app/capability_service.py`（`_translation_block()`）；`config/service.json` 结构说明（不提交真实配置）。
  - 实现要点：
    1. `service.json` 增 `translation_enabled: true`，`format_version` 保持 1；字段缺失或文件非法 → 视为 `true` 并记 `config_repaired`；类型非 `bool` → 视为 `true` 并在下一次写配置时纠正（2.8.12.1）。
    2. `translation_gate()` 四层短路且顺序不可调换：① 开关关闭 → 不生成、不读缓存、不报错；② `offline==true` → `available=false`、`degraded_reason="offline"`、零外发；③ 模型地址空或 `last_test.ok!=true` → `"model_unavailable"`；④ 以上通过 → `available=true`（2.8.12.2）。
    3. `available` 与 `enabled` 正交：`enabled=true ∧ available=false` 时只做提示，**不得自动改写用户开关值**（2.8.11.1）。
    4. `capabilities.translation` 段下发 `{available, enabled, degraded_reason, target_lang, limits}`，`limits` 九项直接取 T135 常量（2.8.12.3）。
    5. `PATCH /api/v1/settings` 接受可选 `translation_enabled`，不传则不变；切换写留痕（时间、前后值、来源 `user`）（6.12-7）。
  - 验收：无 `translation_enabled` 的旧 `service.json` 读取后 `enabled==true` 且文件未被改写；`offline=true` 时 `available==false`、`degraded_reason=="offline"`、外发计数为 0；`enabled=false` 时 `available` 仍可查询且不改写用户值；`capabilities.translation.limits` 九项与 T135 常量逐项相等（单一来源）；配置 JSON 损坏时返回最保守能力且**不返回 5xx**（2.8.12.2、5.2B.1-5/6）。
  - 回滚/风险：`translation_enabled=false` 即回到纯原文界面。风险：默认值为 `true`，单纯删字段**不能**回滚，必须显式置 `false` 并同时关闭前端入口（见 T151 与 2.8.15.1 R1–R6）。

### D2 服务与接口（T138–T143）

- [ ] **T138 实现系统提示词与分段装箱**｜模块:M11 双语输出｜依赖:T134、T135
  - 目标：以固定提示词与贪心分段保证「条目不错位、不被腰斩、单次请求不超 3000 字」。
  - 改动文件：新建 `core/translation/prompt.py`（`SYSTEM_PROMPT`、`build_segments()`、`build_messages()`）。
  - 实现要点：
    1. `SYSTEM_PROMPT` 必须含 design 2.8.8.1 的六条硬约束：只输出译文、按编号返回 JSON 数组、逐条独立不得合并拆分、保留数字单位符号公式引用编号、不增删不总结不润色、术语不确定保留英文原词。
    2. `build_segments(items, max_chars=1500)` 贪心装箱：按 `order` 追加，超 1500 即封段；**禁止按字符硬切单条**；段内条目数 >20 按 20 条封段（2.8.8.3）。
    3. 单条 >1500 时独占一段并允许超出；单条 >3000 时该条直接返回 `quota_exceeded`，不进入任何段、不外发（2.8.8.3、2.8.9.1）。
    4. `build_messages()` 产出 `temperature=0` 的 user content：`{src_lang, dst_lang, items:[{id,text}]}` + `ensure_ascii=False`；一次请求最多 2 段、合计 ≤3000 字（C2 默认方案）。
    5. 载荷字段白名单只允许 `src_lang`/`dst_lang`/`items`/`id`/`text`，不得出现文件名、路径、`bid`、`pid`、标题、问题原文（2.8.8.6）。
  - 验收：20 条 400 字条目 → 每段 ≤1500 字且每段 ≤20 条，段数为 6；1200 字单条独占一段且原文完整未切分；3001 字单条返回 `quota_exceeded` 且 `build_segments` 中不出现该条；两段场景序列化后总字符 ≤3000；对 messages 做键递归扫描只出现白名单五个键；`grep -i "filename\|batch_id\|paper_id" core/translation/prompt.py` 无命中。
  - 回滚/风险：纯函数；风险是「按字符切分」的偷懒实现——T157 以「1200 字单条完整进入某段」为强制断言。

- [ ] **T139 实现返回解析、结构校验与保真校验**｜模块:M11 双语输出｜依赖:T138、T134
  - 目标：以三层校验把「错位回填」与「数值失真」变成可判定的失败，而不是靠模型自觉。
  - 改动文件：新建 `core/translation/parse.py`（`parse_batch()`、`validate_item()`）。
  - 实现要点：
    1. L1 语法：剥离 ```json 围栏后 `json.loads` 成功且顶层为数组；失败整批 `failed`，**不做猜测性修补**（2.8.8.4）。
    2. L2 结构：每个元素含 `id:int` 与 `text:str`，且 `set(ids) == set(expected_ids)`；多一条或少一条都整批失败。
    3. L3 内容：`validate_item(source, translated, src_lang)` 逐条检查非空、非原文回显、译文 CJK 占比达阈、`numeric_tokens` 集合完全相等、长度比落在 `[0.15, 4.0]`。
    4. `fail_reason` 取值固定：`empty|echo|lang_mismatch|numeric_mismatch|ratio`，用于留痕与前端文案（2.8.14.1 第 4–6 项）。
    5. L3 失败只影响单条，其余条目保留（5.2B.1-12）。
  - 验收：少一条、多一条、`id` 错位三种返回均整批判 `failed`；自由文本与「围栏内非数组」判 L1 失败；原文 `92.3%` 译文 `92%` 判 `numeric_mismatch`；译文为英文判 `lang_mismatch`；译文长度膨胀 5 倍判 `ratio`；10 条中 3 条 L3 失败 → 7 条可用、3 条带 `fail_reason`；数值集合一致时 50 条抽样零偏差（5.2B.1-24(h)）。
  - 回滚/风险：纯函数；风险是阈值过严导致中文译文被误判——CJK 占比阈值须以 T152 用例标定，但**不得为通过用例而放宽数值集合相等**这条硬约束。

- [ ] **T140 实现 `translate()` 外发通道与分项超时**｜模块:M9 可选模型访问｜依赖:T139、T15、T04
  - 目标：在既有模型通道上新增译文入口，复用同一配置与门控，做到 8 秒硬超时、零重试、异常一律转状态而不上抛。
  - 改动文件：`infra/llm_client.py`（追加 `TRANSLATE_TIMEOUT_MS/CONNECT/READ/MAX_CHARS`、`translate()`、`_post_json()`）。
  - 实现要点：
    1. 常量 `TRANSLATE_TIMEOUT_MS=8000`、`TRANSLATE_CONNECT_TIMEOUT=3`、`TRANSLATE_READ_TIMEOUT=5`、`TRANSLATE_MAX_CHARS=3000`；只读 `model.json` 既有字段，**不新增地址/凭证/模型字段**（2.8.0.1 B5）。
    2. 函数签名只接受 `items:[{id,text}]` + `src_lang` + `dst_lang`，从签名层面杜绝夹带路径与标题（2.8.8.6）。
    3. 三段超时：建连 3s、读取 5s、以 `time.monotonic()` 计的整批 8s（覆盖分段循环总耗时）（2.8.8.5）。
    4. **零重试**：一次调用一次尝试；超时即 `timeout`，不得内部循环重发（5.2B.1-11）。
    5. 返回 `{status, results, elapsed_ms, error_sub, src_chars}`，永不向 `card/qa/compare` 抛业务异常；映射：401/403 → `failed/translate_unauthorized`、5xx/网络 → `failed/translate_upstream`、超时 → `timeout`、`_gate` 拦截 → `skipped/translate_offline`（2.8.8.5）。
    6. 日志只记 `src_chars/elapsed_ms/ok|failed|timeout 计数`，禁止记原文、译文、问题、路径与 `api_key`（2.8.14.2）。
  - 验收：mock `_post_json` 抛 `socket.timeout` → `status=="timeout"` 且底层调用次数恰为 1；返回 401 → `failed` + `error_sub=="translate_unauthorized"`；`offline=true` → 零网络调用且 `skipped/translate_offline`；请求体 `temperature==0`；对序列化请求体断言不含 `pid`、`bid`、路径分隔符与论文标题；日志行不含正文与凭证（5.2B.4-1/2/3、6.9-6）。
  - 回滚/风险：不调用即回滚，`complete()` 行为不变。风险：分项超时与整体超时叠加可能早于 8 秒返回——须以「整体取 min(剩余预算, 分项)」实现，T153 覆盖。

- [ ] **T141 实现 `plan()`：缓存命中与九态判定**｜模块:M11 双语输出 / M3｜依赖:T136、T137、T135、T140
  - 目标：主链路只查缓存、绝不外发，未命中留 `pending`，并为每个 slot 给出可解释的九态之一。
  - 改动文件：新建 `app/translate_service.py`（`availability()`、`settings_view()`、`set_enabled()`、`plan()`）。
  - 实现要点：
    1. 判定顺序严格按 7 步短路：关闭开关 → `should_translate` 假 → 进程内在途命中 → `index.buckets[bucket]==0` → 分片命中且 `status=="ok"` 且 `engine` 一致 → `engine` 不一致 `stale→pending` → 分片 `status!="ok"` 原样返回（2.8.7.1）。
    2. `plan()` 内**不存在任何网络调用**；关闭态**不读任何磁盘**（先判开关再判缓存）（2.8.15.1 R1/R2）。
    3. 遍历全部 slot，按 `order` 消费 `DisplayQuota`，超限打 `quota_exceeded` 后继续遍历（保证未译项计数准确）（2.8.9.1）。
    4. 命中即刷新 `last_used_at`（延迟合并写入，不阻塞响应）；同一 `text_hash` 进程内只允许一个在途请求，其余复用其状态（2.8.6.6）。
    5. 输出 `{kind, slots, hits:{slot_id:{status,text,chars,truncated,engine}}, summary:{total,ok,pending,quota_exceeded,failed,chars}}`，供 `apply_to_*` 与前端 `summaryNotice` 直接使用（2.8.5.2）。
  - 验收：关闭开关时全部 `absent` 且磁盘读计数器为 0；中文 slot 为 `skipped` 且不产生任何标记；无缓存为 `pending`；`index.buckets[b]==0` 时该 bucket 分片读计数为 0；`engine` 变更后由 `ok` 变 `pending`；20 条超卡片 3000 字配额时前 N 条 `ok`、其余 `quota_exceeded`，`summary.total==20`；`grep -n "llm_client\|\.translate(" app/translate_service.py` 的命中行只允许位于 `fill()` 函数体内（2.8.15.2 硬红线）。
  - 回滚/风险：`translation_enabled=false` 即整体短路；删除调用点即回滚。风险：为「提高命中率」而在 `plan` 内补译——T161 的「首屏不被翻译阻塞」用例会直接失败。

- [ ] **T142 实现 `fill()`：补译、预算与部分成功回写**｜模块:M11｜依赖:T141、T140、T139
  - 目标：用户显式触发的补译在 3 次 / 9000 字额度内完成，部分成功只回写成功条目，且校验原文哈希防篡改。
  - 改动文件：`app/translate_service.py`（`fill()`、`apply_to_card()`、`apply_to_table()`、`purge_batch_cache()`）。
  - 实现要点：
    1. 前置校验：开关关闭 → `E_CONFLICT` + `detail.sub="translation_disabled"`；`text_hash != text_hash(normalize_source(source_text))` → `E_VALIDATION` + `"hash_mismatch"`；`slot_id` 未在同一 `batch_id` 的 plan 记录中登记 → `"unknown_slot"`（2.8.3.5、2.8.11.2）。
    2. 按 `order` 装入 `TranslationBudget`（3 次 / 9000 字）；每次请求 ≤3000 字、≤2 段；额度不足的槽位保持 `quota_exceeded` 且不外发（2.8.9.3）。
    3. 部分成功只写成功条目；`failed`/`timeout`/`quota_exceeded` **不写缓存**，避免把失败固化成「永不再试」（2.8.9.3）。
    4. 译文 >400 字截断为 400 并置 `truncated=true` 仍为 `ok`；超原文 3 倍判 `ratio` 失败不写缓存（6.13-3）。
    5. 同 `slot_id` + 同 `text_hash` 且缓存已命中 → 直接返回、不消耗额度、不重复外发（幂等）（2.8.10.4）。
    6. `apply_to_card` / `apply_to_table` 只写 `translation` / `translation_summary` / `translation_enabled_at_gen` 子键；`purge_batch_cache(bid, confirm)` 删目录并重建空索引（2.8.11.3）。
  - 验收：二次 `fill` 同一 slot → 零外发且 `budget.used_calls` 不变；篡改 `source_text` → `hash_mismatch` 且零外发；10 条中 3 条解析失败 → 7 条 `ok`、3 条 `failed`，缓存仅新增 7 条；9000 字预算下 `used_calls<=3`、超出槽位为 `quota_exceeded`；`apply_to_card` 前后 `sections.*.items[].text` 字节级相等；`purge_batch_cache` 后 `card.json` 与 `records.jsonl` 零改动（5.2B.1-12、6.13-11）。
  - 回滚/风险：接口 40 下线即回到「只查缓存」模式（已生成译文仍可命中展示）。风险：`fill` 与 `plan` 共用进程内 `text_hash` 在途表，须避免死锁——在途表以 `finally` 释放，T153 覆盖异常路径。

- [ ] **T143 注册接口 39–41 并写入译文留痕与日志**｜模块:M1 接入层 / M11｜依赖:T142、T47、T50、T06
  - 目标：以既有响应包与错误码体系暴露双语设置、按需补译与缓存清理，并让每次外发可对账且不含正文。
  - 改动文件：`web/handler.py`（`api_translation_settings`（GET/PATCH）、`api_translation_fill`、`api_translation_purge` + 4 个方法端点注册）；`app/translate_service.py`（留痕）；`infra/logger.py` 调用点。
  - 实现要点：
    1. `GET|PATCH /api/v1/settings/translation`：返回 `{enabled, available, degraded_reason, default_when_missing, target_lang, limits}`；PATCH 同值 → `changed=false`；`enabled` 类型错误 → `E_VALIDATION` + `"enabled_not_bool"`（2.8.11.1）。
    2. `POST /api/v1/translation/fill`：请求体含 `batch_id`/`slot_ids`/`task_id`/`items[{slot_id,text_hash,source_text}]`；`items` 总字数 >9000 → `E_VALIDATION` + `"too_large"`；超时条目返回 `timeout` 状态而非 HTTP 错误（2.8.11.2）。
    3. `DELETE /api/v1/batches/{bid}/translations?confirm=true`：注册时 `internal=True`；缺 `confirm` 按 design 2.8.11.3 返回 `E_VALIDATION` + `detail.sub="confirm_required"`（见取舍 C1 同批待确认项）；目录不存在返回 `purged_entries:0` 且 200（幂等）。
    4. 处理函数 ≤15 行、只做取参与转调，业务逻辑不得下沉到 `web/`（2.8.2.2 N3）。
    5. 留痕：记录 `type=translation`（`kind`、语言对、源字符数、`ok/failed/timeout/quota_exceeded` 计数、`elapsed_ms`、`degraded`、`request_id`）与 `type=model_call,purpose=translation`（`outbound_chars<=3000`）；**禁止**写入外发正文、返回正文、凭证（5.2B.1-18、6.9-7）。
    6. 日志按 2.8.14.2 五类事件分别记字段（外发完成 / 配额命中 / 缓存淘汰 / 缓存损坏 / 外发失败），全部不含正文。
  - 验收：4 个端点可达、响应包符合 `{ok,data,meta}`；3 个公开端点进入 `route_table()`、`translations` 清理端点仅在 `include_internal=True` 可见；PATCH 同值 `changed==false`；`items` 超 9000 字 → `E_VALIDATION/too_large`；`bid` 不存在 → `E_NOT_FOUND`；错误码集合未新增（`ERROR_CODES` 数量不变）；`grep -i "content\|source_text" data/records/*.jsonl` 无译文正文；日志行不含问题原文（2.8.11、2.8.14.2、4.4-2）。
  - 回滚/风险：删除 4 条路由与 3 个处理函数即回滚，服务端配置与缓存不受影响。风险：`internal` 语义仅控制枚举、不控制可达性——清理接口仍可被本机调用，故必须 `confirm` + 同源校验（2.8.11.3 说明 1）。

### D3 集成（T144–T147）

- [ ] **T144 问答装配译文：要点、结论与引用四字段**｜模块:M4 / M11｜依赖:T141、T142、T40、T32
  - 目标：在引用校验与主结果组装完成后单点附加译文，`quote` 与定位三元组只读，回答状态与引用条数完全不变。
  - 改动文件：`app/qa_service.py`（`ask()` 末尾单点接入、`_record_with_defaults()` 追加可选回退）。
  - 实现要点：
    1. 装配点固定在 `groups`/`citations` 组装完成、`anchor.verify_all` 之后、`append_record` 之前，**全流程仅此一处**（2.8.10.2）。
    2. slot 顺序 = 展示顺序：组→要点→结论段（`qa:result`）→引用（`citation:<cid>`），引用 `cid` 与既有引用列表一一对应（2.8.3.2）。
    3. `citations[i]` 只 `update` 四字段：`quote_translation`、`translation_status`、`translation_lang`（恒 `zh`）、`translation_meta{chars,engine,truncated}`；**不触碰** `quote`/`page`/`para`/`verified`/`label`（2.8.4.1、2.8.4.2）。
    4. 顶层追加 `translation_summary`；展示配额 `answer=1600` 且引用子额度 `citation=1200`，超限从最后一条起转 `quota_exceeded`，引用条数不变（2.8.9.2）。
    5. 记录追加 `translation_stats`（`total/ok/quota_exceeded/failed/chars`），`format_version` 不变；P3 字段（`answer_lang`/`cross_lingual`/`language_notice`/`groups[].hit_mode`/`points[].lang|bridge`）原样保留，不得被重建或覆盖（见 10.0 执行顺序表）。
  - 验收：`mode=retrieval` 与 `mode=assist` 两条路径都返回 `translation_summary`；20 条引用且超 1200 字 → 前若干 `ok`、其余 `quota_exceeded`，`len(citations)` 差值为 0；每条 `quote` 与 `anchor` 产出逐字节相等；P3 未实施时无 `cross_lingual` 字段也不报错；P3 已实施时 `cross_lingual`、`language_notice`、`hit_mode` 与译文四字段并存且互不覆盖（5.2B.2-1/2/7、5.2B.1-24(b)(c)(e)）。
  - 回滚/风险：删除单点调用即恢复原响应结构（新增字段全为可选）。风险：若在 `groups` 生成过程中就附加译文，会改变条目顺序与引用计数——T155/T156 会直接失败。

- [ ] **T145 速读卡译文子对象与二次落盘**｜模块:M5 / M11｜依赖:T141、T142、T41
  - 目标：卡片先落盘可见、再补译文；译文只存在于 `translation` 子对象，导出与复制保持原文。
  - 改动文件：`app/card_service.py`（`generate_card()`、`get_card()`）。
  - 实现要点：
    1. 顺序：`_build_sections()` → `anchor.verify_all` → **首次 `save_card`** → `plan("card", slots)` → `apply_to_card()` → **二次 `save_card`（只更新 `translation` 相关键）**（2.8.10.2）。
    2. 每栏目条目内联 `translation{status,text,chars,engine}`；卡片级追加 `translation_summary` 与 `translation_enabled_at_gen`（2.8.5.2）。
    3. 单卡 3000 字配额按 `order` 截断；五栏目顺序与条目数不得因译文变化（5.3.1-1、2.8.9.4）。
    4. `get_card()` 在开关关闭时**剥离** `translation` 字段返回（磁盘不删），关闭态响应与改动前逐字节一致（2.8.15.1 R5、2.8.15.3）。
    5. 导出（`.md`）只含原文，不因开关变化（2.8.15.3）。
  - 验收：注入 `apply_to_card` 抛异常后卡片仍为 `valid` 且五栏目齐全（译文阶段异常不影响主结果）；开/关两态对比每栏目条目数相等、差异仅限新增 `translation*` 键；关闭开关后 `GET card` 响应中 `translation` 键不存在且与改动前快照 diff 为空；导出文件不含译文；老卡（无 `translation`）读取正常（5.3.1-15、5.2B.1-24(i)）。
  - 回滚/风险：删除 `plan` 调用与 `apply_to_card` 即回滚，已写卡片 JSON 中的 `translation` 字段在关闭态被读取层剥离。

- [ ] **T146 对比表单元格、维度与备注译文**｜模块:M6 / M11｜依赖:T141、T142、T42
  - 目标：表格先串行组装并落盘，再为单元格、维度名与口径备注附加译文，行列结构与排序不受影响。
  - 改动文件：`app/compare_service.py`（`generate_table()`、`get_table()`）。
  - 实现要点：
    1. 顺序：`cells`/`caveats`/`dimensions` 组装 → `anchor.verify_all` → 首次 `save_table` → `plan("table", slots)` → `apply_to_table()` → 二次 `save_table`（2.8.10.2）。
    2. slot 形态：`table:<row>:<col>`（含 `dimension` / 单元格）、`table:caveat:<i>`；单表配额 6000 字按 `row→col` 顺序消费（2.8.5.3、2.8.9.2）。
    3. 译文只写 `cells[i][j].translation`、`dimensions[i].translation`、`caveats[i].translation`；**不得**改写 `cell.text`，也不得用译文参与排序或去重（2.8.5.4）。
    4. `get_table()` 关闭态剥离 `translation` 字段；`invalidated` 表不生成译文、读取不报错（5.4.1-15）。
    5. 导出只含原文。
  - 验收：4×N 单元格数量与关闭态相等；每格 `text` 不变且 `translation` 为可选；关闭态响应无 `translation` 键；6000 字超限时按 `row→col` 顺序截断、行数 × 列数不变；失效表 `generate` 与 `get` 均不触发译文且无异常；导出文件不含译文（5.4.1-6、5.2B.1-24(a)）。
  - 回滚/风险：同 T145；风险是「单元格较多导致二次写盘变慢」——单表写入仍须 ≤50 ms 量级，T161 以 ≤+250 ms 为上限。

- [ ] **T147 老数据回退与检索/锚点零改动保护**｜模块:M11 / M4｜依赖:T144、T145、T146
  - 目标：历史记录、卡片与表格缺字段时按 `absent` 回退，绝不做迁移写入；同时以机检证明检索与引用校验路径未受影响。
  - 改动文件：`app/qa_service.py`（`_record_with_defaults()` 回退）、`app/card_service.py` / `app/compare_service.py`（读取回退）、`tests/test_api_contract.py`（既有断言保留）；**不得修改** `core/anchor.py`、`core/retrieval/*`。
  - 实现要点：
    1. 回退规则：`citations[i].translation_status || "absent"`；卡片/表格无 `translation` 视为 `absent`；`QARecord` 无 `translation_stats` 回退 `null`；`quote_translation` 缺失为 `null`（2.8.4.3）。
    2. **不回填、不批量回写、不迁移**；读取为只读包装，历史文件 mtime 与字节内容不变（避免写放大）。
    3. 关闭态「不读缓存」由 T141 第 1 层短路保证，本任务只验证不回归。
    4. 机检断言：`grep -i translat core/retrieval/ core/anchor.py` 为空；`grep -n "llm_client\|\.translate(" app/card_service.py app/qa_service.py app/compare_service.py` 为空（2.8.2.2 N1/N2、2.8.15.2）。
    5. 前端取值统一 `item.translation?.status ?? "absent"`，视图不得自行推断状态（2.8.13.4）。
  - 验收：T01–T133 期间产生的旧 `records.jsonl`（无新字段）经接口 13 读取正常且字段为回退值；旧 `card.json`/`table.json` 经接口 15/18 返回不含 `translation` 且不报错；读取前后三类文件字节级未变；两条 grep 断言为空；开关「关→开→关」循环三次后原文、引用、`verify_all` 输出完全一致（5.2B.1-24(c)(f)(i)）。
  - 回滚/风险：回退包装为只读逻辑，删除即回到原读取路径。风险：误在读取时顺手补写字段——T159 以文件哈希断言拦住。

### D4 前端（T148–T151）

- [ ] **T148 实现双语块组件：九态、免责、复制原文与无障碍**｜模块:M8 前端界面｜依赖:T57、T58、T134
  - 目标：以三个纯渲染组件统一「原文 + 译文」的九种状态展示，成为全站唯一的译文渲染入口。
  - 改动文件：新建 `static/js/components/bilingual.js`（`translationBlock()`、`copyOriginalButton()`、`summaryNotice()`）；`static/css/components.css`（追加双语块样式）。
  - 实现要点：
    1. `translationBlock({sourceText, original, status, chars, truncated, collapsible, defaultOpen})` 按九态分支：`absent`/`skipped` 输出与原 DOM **完全一致**的结构（不多包一层）；`pending` 为骨架条 + 「生成译文」；`ok` 原文上、译文下；`failed/timeout/dropped` 灰字固定文案；`quota_exceeded` 固定「未生成译文（超出译文额度）」且**无重试按钮**（2.8.3.4、2.8.13.3）。
    2. 每个双语块固定一行免责「机器翻译 · 仅辅助理解 · 引用以原文为准」；语言徽标 `EN` / `ZH` / 混排显示「英→中」（5.2B.1-20、5.2B.2-4）。
    3. `copyOriginalButton(text,label)` 只复制原文（与 `quote + label` 逐字一致），**不提供复制译文入口**（5.2B.2-5）。
    4. `summaryNotice({total,ok,quota_exceeded,failed,chars})` 顶部一次性说明，例如「已翻译 15/18 条，2 条超出译文额度」（2.8.13.1）。
    5. 无障碍：`aria-label` 区分「原文/译文」、折叠按钮带 `aria-expanded`、状态为纯文本可朗读；`max-width:720px` 改为上下堆叠（2.8.13.3）。
    6. 全部经 `dom.el()` / `textContent` 构造，禁止 `innerHTML`（2.8.2.2 N5）。
  - 验收：`grep -n "innerHTML" static/js/components/bilingual.js` 无命中；九态逐一渲染快照，`absent`/`skipped` 的 DOM 节点树与原版一致（无额外包裹层）；每个非 `absent/skipped` 块包含免责文案；传入 `<script>alert(1)</script>` 仅显示纯文本；Tab 可依次到达折叠与复制入口且焦点顺序与阅读顺序一致；灰度下可区分原文/译文/未翻译三态（5.2B.1-20、5.2B.1-24(g)）。
  - 回滚/风险：新增文件，视图不引用即回滚。风险：为复用而让 `absent` 也包一层容器——会破坏「关闭态逐像素一致」的验收，T150 以快照 diff 拦住。

- [ ] **T149 引用区译文折叠与复制原文**｜模块:M8 前端界面｜依赖:T148、T61
  - 目标：引用译文默认收起但已生成，展开后原文在上、译文在下并强制标注语言方向与免责；引用徽标与回查行为零改动。
  - 改动文件：`static/js/components/citation.js`；`static/js/fmt.js`（新增 `fmtTranslationStatus()` 九态中文文案）。
  - 实现要点：
    1. 每条引用卡片底部追加「查看中文译文」入口，`defaultOpen=false`（5.2B.1-19、7.1-2）；收起时译文节点不渲染但入口可见、可键盘到达。
    2. 展开后：原文 → 译文 → 免责「机器翻译 · 仅辅助理解 · 引用以原文为准」→ 语言方向「英 → 中」（5.2B.2-4）。
    3. `status != "ok"` 显示对应灰字：`failed/超时/未授权/离线/超出单条上限/超出引用额度/已取消`，且留白一律禁止（5.2B.2-4）。
    4. 复制入口只复制 `quote + label`，不含译文；不提供「复制译文」默认入口（5.2B.2-5）。
    5. 引用徽标、`label`、点击回查 `/api/v1/passage` 的行为与文案不变（5.2.1-18）。
    6. 九态文案集中在 `fmt.js`，各视图不得各写一套（2.8.13.2）。
  - 验收：`status` 缺省时渲染为 `absent` 且不显示任何译文噪声；展开前后 `citations` 条数、徽标数量、`label` 文本不变；全部引用译文失败时引用区仍完整、可回查、不降级；复制内容与 `quote + label` 逐字相等且不含 CJK 译文；`grep -n "innerHTML" static/js/components/citation.js` 无命中（5.2B.2-6/10、5.2B.1-24(e)）。
  - 回滚/风险：删除折叠块即回到原引用组件。风险：收起被误实现为「不生成」——服务端仍必须生成并计量，T156 会以条数与缓存条目数拦住。

- [ ] **T150 速读卡 / 问答 / 对比表双语布局与语言徽标**｜模块:M8 前端界面｜依赖:T148、T69、T70、T71
  - 目标：三处生成型内容默认展开译文、带徽标与免责，且在 1024–1279 px 下纵向堆叠、不横向溢出。
  - 改动文件：`static/js/views/card.js`、`static/js/views/qa.js`、`static/js/views/compare.js`；`static/css/layout.css`（窄屏规则）。
  - 实现要点：
    1. 卡片：每栏目条目用 `translationBlock({collapsible:true, defaultOpen:true})`，顶部插 `summaryNotice`，栏目标题右侧显示语言徽标（2.8.13.2）。
    2. 问答：答案要点与结论段双语；引用区走 T149；页面顶部 `summaryNotice`；`out_of_scope` 与 P3 的 `hit_mode` / 原文语言标注保持原样、同时可见（5.2A-16、5.2B.1-24(a)）。
    3. 对比表：单元格原文在上、译文在下（灰底小字），维度名与 `caveats` 同样双语；表格容器横向滚动但单元格译文不得被截断（5.2B.1-20）。
    4. 1024–1279 px 下双语块改为上下堆叠、徽标移到行首；页面级不出现横向滚动（5.2B.1-20）。
    5. 三视图取值统一 `item.translation?.status ?? "absent"`，禁止自行推断（2.8.13.4）。
  - 验收：开关关闭时三视图渲染结果与改动前**逐节点一致**（快照 diff 为空）；开关开启时每处译文含徽标 + 免责；对比表 4 行 × N 列在 1024 px 下无页面级横向溢出；P3 已实施时组头命中方式与译文徽标并存；`grep -rn "innerHTML" static/js/views/card.js static/js/views/qa.js static/js/views/compare.js` 无命中（5.2B.1-19/20/24(g)(i)）。
  - 回滚/风险：新增渲染块可整段移除；风险是「默认展开」与 `pending` 冲突——按 design 2.8.10.1 解释为「译文存在时默认展开，`pending` 显示入口」，T151 覆盖该分支。

- [ ] **T151 设置/存储视图与 `pending→fill` 补译交互**｜模块:M8 前端界面｜依赖:T148、T74、T73、T143
  - 目标：让开关、不可用原因、配额数字、译文缓存占用与补译入口都可操作，且刷新后不残留旧状态。
  - 改动文件：`static/js/views/settings.js`、`static/js/views/storage.js`、`static/js/api.js`（三接口封装）、`static/js/views/qa.js` / `card.js` / `compare.js`（补译按钮接线）。
  - 实现要点：
    1. 设置页「双语输出」开关（默认开）+ `degraded_reason` 三值中文提示（离线模式 / 未配置模型 / 连接测试未通过 / 用户已关闭）+ `limits` 数值说明，数字**只读 `capabilities.translation.limits`**，禁止前端硬编码（2.8.12.3、2.8.13.2）。
    2. 关闭开关走二次确认（复用 T63），关闭后隐藏所有补译入口与降级提示（2.8.15.1）。
    3. 存储页容量卡片新增「译文缓存」分项（读接口 23 的 `translation_cache`），批次行提供「清理译文」→ 接口 41 + `confirm` 二次确认；清理后刷新容量（6.13-4、2.8.14.3）。
    4. `pending` 点击「生成译文」→ 调接口 40（携带 `slot_id`/`text_hash`/`source_text`）→ 就地替换为 `ok` 并保持展开，不刷新整页（2.8.10.1、2.8.10.4）。
    5. 失败/超时展示灰字 + 「重试」（计入额度）；`quota_exceeded` 只显示固定文案、**无重试按钮**（5.2B.4-9、2.8.13.3）。
    6. 离线时顶部一次性横幅「离线模式：未生成译文（原文为准）」，全页只出现一次；数据不写 `localStorage`、无 `innerHTML`（5.2B.1-7、6.7-13）。
  - 验收：切换开关后下一次请求立即生效（无需重启或刷新）；`degraded_reason` 四值文案与状态一致；改 `quota.py` 常量后设置页数字自动跟随（无硬编码残留，`grep` 断言）；补译后该条 `status=="ok"` 且其余条目位置不变；超限条目不出现重试按钮；离线横幅 DOM 计数为 1；`grep -rn "innerHTML" static/js/views/settings.js static/js/views/storage.js` 无命中；`grep -n "localStorage" static/js/views/*.js` 仅允许白名单键（5.2B.1-5/7/19、6.12-6）。
  - 回滚/风险：隐藏开关与入口；**服务端仍默认开启**，彻底回滚须同时置 `translation_enabled=false`（T137 风险项）。风险：补译请求并发点击导致重复外发——服务端在途表与哈希幂等兜底（T142 第 5 条）。

### D5 验证（T152–T161）

- [ ] **T152 编写文本处理、分段解析与缓存存储单元测试**｜模块:测试｜依赖:T134–T136、T138、T139
  - 目标：用纯函数与桩把「归一化/哈希/语言/数值集/分段/三层校验/分片存储」的口径固定下来。
  - 改动文件：新建 `tests/test_translation_core.py`、`tests/test_translation_cache.py`。
  - 实现要点：
    1. `test_translation_core.py`：NFKC 与空白/零宽归一、哈希稳定与大小写敏感、`detect_source_lang` 四值、`should_translate` 边界（中文/纯数字/过短）、`numeric_tokens` 六类字面值、`build_segments` 贪心与「不切单条/段内 ≤20 条/单条 >3000 直接超限」、`parse_batch` L1/L2、`validate_item` 五类失败、配额对象九项常量与子额度关系。
    2. `test_translation_cache.py`：分片往返、bucket 与 sha256 前两位一致、非法 JSON 视为空并重建、索引与分片不一致以分片为准、`os.replace` 失败后旧分片可读、`WRITER` 串行（并发计数恒为 1）、`bid` 必填无法跨批次读取。
    3. 全部使用标准库 `unittest` 与 `unittest.mock`，不访问真实网络。
  - 验收：`python -m unittest tests.test_translation_core tests.test_translation_cache` 全绿；覆盖 2.8.16 的 T-B1（命中与 `engine` 失效）、T-B8（数值保真）、T-B9（去重）三条；断言 `normalize_source` 幂等（两次归一结果相同）；断言分片写入后无残留 `.tmp`（5.2B.1-14、6.13-1/7）。
  - 回滚/风险：测试文件独立。风险：为迁就实现而放宽断言——数值集合相等与「不切单条」两条不得放宽。

- [ ] **T153 编写失败矩阵与零重试单元测试**｜模块:测试｜依赖:T140–T142
  - 目标：把 spec 5.2B.4 的 12 项异常逐项变成可复现用例，并证明「不重试、不阻断主流程、不新增错误码」。
  - 改动文件：新建 `tests/test_translation_failures.py`。
  - 实现要点：
    1. 12 项逐一构造：模型不可用、超时、401/403、不可解析、语言不符、数值冲突、引用部分失败、使用中切离线、额度耗尽、中文误触发、缓存损坏/索引不一致、关闭后仍有历史译文。
    2. 每项断言：返回 `status` 取值、留痕字段（`detail.sub`/`fail_reason`/`quota_hit`/`degraded_reason`）、主接口 HTTP 状态不变（仍 200）、引用条数不变。
    3. 零重试：替换 `_post_json` 计数，断言每次 `fill` 单段调用次数为 1；超时不触发第二次。
    4. 断言 `ERROR_CODES` 数量与 T143 前一致（不新增码），异常全部走 `detail.sub`。
  - 验收：`python -m unittest tests.test_translation_failures` 全绿；12 项各有用例且编号与 design 2.8.14.1 对应；调用计数断言全部为 1；记录与日志中无正文（`grep` 断言）；HTTP 状态集合未变（5.2B.4、2.8.8.5、4.4-2）。
  - 回滚/风险：测试文件独立。风险：mock 过度导致「真实超时路径」未被覆盖——须至少有一条以 `socket.timeout` 真实抛出的用例。

- [ ] **T154 离线零外发专项验收（单列，不得合并）**｜模块:测试｜依赖:T137、T141、T144
  - 目标：证明「默认开启 + 离线」不构成任何外发许可，且降级说明全页只出现一次。
  - 改动文件：新建 `tests/test_translation_offline.py`；服务端降级文案断言辅助函数（可在测试内定义）。
  - 实现要点：
    1. 三种门控不成立变体各跑一遍：`offline=true`、模型未配置、`last_test.ok=false`；模型地址与凭证已配置且连接测试通过作为对照。
    2. 三类生成（问答 / 卡片 / 对比表）全部打通，桩替换网络层并计数。
    3. 断言缓存目录 `batches/<bid>/translations/` **未被创建**；`translation_summary.ok == 0`；全部条目为 `skipped` 或 `pending`（按 2.8.12.2 第 2 层，离线时 `available=false`，`plan` 应直接短路为不生成）。
    4. 文案：服务端降级说明字段出现 1 次；前端横幅 DOM 计数为 1，条目级无重复提示。
  - 验收：三变体外发调用计数均为 **0**；`translations/` 目录不存在；`translation_summary.ok == 0` 且 `degraded_reason` 分别为 `offline`/`model_unavailable`；降级文案出现次数为 1；引用条数与关闭态相等（5.2B.1-5/6/7、5.2B.1-24(d)、T-B4）。
  - 回滚/风险：仅测试与断言，不影响运行代码。风险：把「离线」误判为「翻译失败」并写入失败缓存——本用例以目录不存在直接拦住。

- [ ] **T155 `quote` 不可变与锚点等价回归（单列，不得合并）**｜模块:测试｜依赖:T144、T147
  - 目标：同一问题在双语开启/关闭两种状态下，`quote` 逐字一致、`anchor` 校验结果一致、`page`/`para` 一致。
  - 改动文件：新建 `tests/test_translation_quote_immutable.py`；复用 `tests/fixtures` 构造 ≥50 条引用样本。
  - 实现要点：
    1. 同一批次、同一问题，分别以 `translation_enabled=true/false` 各跑一次 `ask()`，保持其他配置完全相同。
    2. 逐条比较 `citations[i].quote`（Python 字符串全等，含大小写、标点、连字符、数字与空格）、`page`、`para`、`verified`、`label`、引用顺序与条数。
    3. 直接调用 `core/anchor.py:verify_all` 两态各一次，输出按 `(paper,page,para,quote,verified)` 排序后逐字段 diff。
    4. 断言「译文进入 `quote`」条数为 0：对有 `quote_translation` 的条目，检查 `quote` 中不出现该译文的前 10 字子串。
  - 验收：`quote` 逐字一致率 100%（≥50 条样本）；`verify_all` 输出 diff 为空；`page`/`para` 完全一致；译文进入 `quote` 条数为 0；`python -m unittest tests.test_translation_quote_immutable` 全绿（5.2B.2-2/3/10(a)(b)、5.2B.1-24(b)(c)、T-B2/T-B5）。
  - 回滚/风险：测试文件独立。风险：样本量不足导致偶然通过——以「≥50 条」为硬门槛，并在 `setUp` 断言样本数。

- [ ] **T156 引用条数不减少三态回归（单列，不得合并）**｜模块:测试｜依赖:T144、T153
  - 目标：翻译失败、超时、超限三种情况下引用条数差值为 0，回答状态与无翻译时完全相同。
  - 改动文件：新建 `tests/test_translation_citation_parity.py`。
  - 实现要点：
    1. 三态注入：全部引用 `failed`、全部引用 `timeout`、引用译文累计触达 1200 字上限（`quota_exceeded`）。
    2. 三态各与「关闭双语」基线对比 `len(citations)`、`determination`、`mode`、`groups` 条目数、`notice` 关键片段。
    3. 断言：失败/超时条目标注为固定文案而非空串；已译条目仍占据原位置（按 `citations` 顺序逐项比对 `page/para`）；引用译文全失败时答案要点译文仍展示（T-B10）。
    4. 断言缓存中不写入失败条目（失败态不固化）。
  - 验收：三态 `len(citations)` 差值为 **0**；`determination` 与基线相同；失败条目标注非空；已译条目位置未上移；失败态未写入缓存；`python -m unittest tests.test_translation_citation_parity` 全绿（5.2B.1-11/12、5.2B.2-6/7、5.2B.1-24(e)、T-B10）。
  - 回滚/风险：测试文件独立。风险：前端隐藏未译条目导致「视觉条数减少」——T149 的验收与用例共同覆盖。

- [ ] **T157 配额截断专项验收（单列，不得合并）**｜模块:测试｜依赖:T135、T142、T144
  - 目标：构造超限输入，验证按原顺序截断、未译项固定标注、原文与条目完整。
  - 改动文件：新建 `tests/test_translation_quota_truncation.py`。
  - 实现要点：
    1. 构造 20 条长文本，分别覆盖卡片（3000 字）、对比表（6000 字）、单次回答（1600 字，引用 1200 字）三种配额。
    2. 断言外发侧：单次请求 ≤3000 字、单任务累计 ≤9000 字且 `used_calls<=3`、单段 ≤1500 字（单条超长除外）。
    3. 断言展示侧：单条 ≤400 字、`quota_exceeded` 条目按 `order` 从末尾开始出现、`summaryNotice` 的 `ok/quota_exceeded` 计数与响应一致。
    4. 断言完整性：`items`/`cells`/`citations` 总数与关闭态相等；每条未译项保留原文并标注「未生成译文（超出译文额度）」；未出现半句译文被标为 `ok`。
  - 验收：全部预算断言通过；三处配额各自触发截断且截断点在尾部顺序；`quota_hit` 键取值落在固定集合内；条目总数差值为 0；`python -m unittest tests.test_translation_quota_truncation` 全绿（5.2B.1-9/10/11、5.2B.2-7、5.2B.4-9、5.2B.1-24(a)、T-B3）。
  - 回滚/风险：测试文件独立。风险：只测展示配额不测外发配额——本用例两组都必须有断言。

- [ ] **T158 缓存 LRU 与容量清理专项验收（单列，不得合并）**｜模块:测试｜依赖:T136
  - 目标：单批次 20 MB / 工作区 200 MB 触发清理，清理不影响原文、引用与既有结果文件。
  - 改动文件：新建 `tests/test_translation_cache_capacity.py`。
  - 实现要点：
    1. 造满单批次 20 MB（多 bucket、多 `last_used_at`）与工作区 200 MB（多批次）两档；断言淘汰顺序严格按 `last_used_at` 升序、工作区为整批淘汰并返回 `purged_batches`。
    2. 清理前后对 `card.json`、`table.json`、`records.jsonl`、段落分片做 SHA-256 比对，断言字节级不变。
    3. 清理后重跑 `ask()` 与 `get_card()`：原文展示、引用回查、`anchor.verify_all` 结果与清理前完全一致；译文降级为 `pending`/`absent`。
    4. 备份导出包路径扫描无 `translations/`；导入无该目录也能成功。
  - 验收：两档阈值均触发清理且淘汰目标正确；主结果文件哈希不变；`verify_all` diff 为空；备份包无 `translations/`；`python -m unittest tests.test_translation_cache_capacity` 全绿（6.13-4/5/6/9、5.2B.1-18、2.8.6.5、T-B12）。
  - 回滚/风险：测试文件独立。风险：清理误删 `batches/<bid>/cards/`——以文件哈希与目录清单双重断言。

- [ ] **T159 老数据兼容专项验收（单列，不得合并）**｜模块:测试｜依赖:T147
  - 目标：无 `quote_translation`/`translation_status`/`translation` 的历史记录可正常渲染与回查，且不发生迁移写入。
  - 改动文件：新建 `tests/test_translation_compat.py`；冻结样本 `tests/fixtures/legacy/records.jsonl`、`legacy/card.json`、`legacy/table.json`。
  - 实现要点：
    1. 样本覆盖：旧 `QARecord`（无四字段、无 `translation_stats`）、旧卡片（无 `translation`）、旧表格（无 `translation`）、旧 `service.json`（无 `translation_enabled`）。
    2. 经接口 13/15/18 读取，断言不抛错、字段回退为 `absent`/`null`、`format_version` 未变。
    3. 读取前后对样本文件做 SHA-256 比对，断言**零写入**；目录 mtime 不变。
    4. 前端渲染断言：`status` 缺省走 `absent` 分支、无「未翻译」噪声、DOM 与原版一致。
  - 验收：四类旧样本读取全绿；`translation_status` 回退值恒为 `absent`；样本文件字节级未变；旧 `service.json` 读取后 `enabled==true` 且文件未被改写；`python -m unittest tests.test_translation_compat` 全绿（2.8.4.3、2.8.15.1 R5、5.2B.1-24(f)(i)、T-B6）。
  - 回滚/风险：测试资源独立。风险：把「回退」实现成「回填」——以文件哈希断言拦住。

- [ ] **T160 契约测试与设计/需求文档同步（单列，不得合并）**｜模块:测试｜依赖:T143、T152–T159
  - 目标：锁定 3 个新接口与 6 处字段级增量，并把路由计数断言改为可推导形式，消除硬编码数字的口径分歧。
  - 改动文件：新建 `tests/test_translation_contract.py`；`tests/test_api_contract.py`（`EXPECTED_ROUTES` 与计数断言更新）。
  - 实现要点：
    1. `EXPECTED_ROUTES` 追加 4 个方法端点：`GET|PATCH /api/v1/settings/translation`、`POST /api/v1/translation/fill`、`DELETE /api/v1/batches/{bid}/translations`（最后一条为 internal）；计数断言改为 `len(actual) == len(EXPECTED_ROUTES)` 与 `ROUTER.count(include_internal=True) == len(EXPECTED_ROUTES) + 2`（internal 由 1 增至 2），删除字面量 37/38（取舍 C1）。
    2. 接口 39：`{enabled, available, degraded_reason, target_lang, limits}`；PATCH 同值 `changed=false`；`enabled_not_bool` 子码。
    3. 接口 40：字段齐全、`too_large`/`hash_mismatch`/`unknown_slot`/`translation_disabled`/`translate_offline` 五类子码、幂等（二次调用零外发）。
    4. 接口 41：`internal` 仅在 `include_internal=True` 可见、缺 `confirm` 的子码、`purged_entries:0` 幂等。
    5. 既有接口增量断言「可选」：12（引用四字段 + `translation_summary`）、15（`translation` 子对象）、18（单元格/维度/备注）、26/27（`translation_enabled`）、33（`translation` 段）。
    6. 文档同步核对：design 2.2.2 / 2.8.11 的路由计数注记与实测端点集合逐条对应；发现偏差登记到评审记录并在 `design.md` 变更记录追加更正条目（不修改 2.1–2.7 结论）。
  - 验收：`python -m unittest tests.test_translation_contract tests.test_api_contract` 全绿；公开端点 40 条、含 internal 42 条（或按 C1 最终确认口径）；`ERROR_CODES` 数量不变；旧接口既有字段断言语义未改动；design/spec 与实现无未登记偏差（2.8.11、2.8.16 T-B11、5.2B.1-24）。
  - 回滚/风险：契约测试独立；路由计数随接口增删同步。风险：P3 先实施时 T125 已把断言写死为 38——本任务必须先改为可推导形式，否则两阶段互相覆盖。

- [ ] **T161 性能非阻塞、零依赖与收尾评审**｜模块:交付评审｜依赖:T160
  - 目标：证明双语不阻塞原文、不突破既有响应时限、不引入依赖，并完成 (a)–(j) 与锚点核对的可归档结论。
  - 改动文件：`tests/` 计时脚本（可复用 T85 框架）；`tests/test_zero_deps.py`（增补断言）；`README.md`「验收记录」章节。
  - 实现要点：
    1. 性能：卡片首屏 ≤+200 ms（缓存全命中）、卡片生成 ≤+150 ms（未命中）、问答 ≤+200 ms、对比表 ≤+250 ms；注入 8 s 延迟后回答仍 ≤15 s、卡片 ≤45 s、表格 ≤90 s（2.8.15.2、5.2B.1-21）。
    2. 非阻塞：`plan()` 期间不发起外发（计数为 0）；前端在 `pending` 时原文已可交互（首屏不等待译文）。
    3. 零依赖机检：`tests/test_zero_deps.py` 增补「`core/translation` 无 `open`/`os`/`urllib` 导入」「后端 import 仅标准库或本仓库」「前端无外链、无 `innerHTML` 拼接」。
    4. 锚点：2.6.4 十锚点 + 新增 4 条（`quote` 不可变、引用条数不减少、离线零外发、配额截断按序），逐项附命令与输出摘要。
    5. 验收对照：5.2B.1-24 的 (a)–(j) 逐项映射到用例编号，任一项缺失即判定本阶段未完成。
  - 验收：四类性能预算达标（p95）；延迟注入场景仍满足 4.1.8–4.1.10 时限；14 条锚点全部通过并附证据；`python -m unittest tests.test_zero_deps` 通过；`(a)–(j)` 十项全覆盖且无「部分满足」；未通过项登记整改任务编号与责任人；评审记录归档（2.8.15.2、2.8.16、2.6.4、5.2B.1-24）。
  - 回滚/风险：仅测试、文档与评审变更。风险：以「降低配额」换取性能达标——只允许收紧译文配额，不得放宽 4.1 的既有响应时限（7.2-1）。

## 阶段 11：双栏 PDF 解析修复（增量，20 项）

> 上游依据：`spec.md` 5.1A（5.1A.1 十二条业务规则、5.1A.2 交互流程、5.1A.3 八项异常场景）、7.2-4/7.2-5 待校准参数、领域术语（文本片段/行/栏/栏间隙/跨栏区域/串栏/单词粘连，spec 232–251 行）；`design.md` 2.9（2.9.0–2.9.9）、2.6.1 续编 R22–R26、2.6.3 表末续编 5 条、第三章 r6 变更记录；全量测试报告 2026-11-24 问题①及证据文件（`reference_text.json`、`sage_page8.png`、`holodeck_page1.png`）。
>
> **根因（存量代码 2026-11-26 复核确认，与 design 2.9 根因四条一致）**：① `_group_rows`（`core/pdfread/segment.py:45-60`）先全页按纵向基线排序、同一纵向行的左右栏 span 按横向起点排序后 `"".join` 零空格直拼——串栏与单词粘连同源于此；② `iter_text_spans`（`core/pdfread/content.py:42-81`）只输出起点坐标、无 span 宽度，一切横向覆盖判定须基于估算（字符数 × 字号 × 字宽系数）；③ `join_hyphenation`（`segment.py:24-25`）依赖 `\n` 而既有 `_join_rows` 以空格拼接从不产生 `\n`——跨行断词合并从未生效；④ `reparse(data=None)`（`app/ingest_service.py:236-248` 的 `sync_reparse`）重存旧段落并递增版本冒充重解析，前端「重新解析」按钮（`static/js/views/overview.js:50-65`）提交空 body 必然落入该分支。
>
> **增量原则**：不修改、不重排、不删除 T01–T161；改动仅限 design 2.9.5.1 清单（新增 `core/pdfread/layout.py`、`segment.py` 内部重写、`__init__.py`/`ingest_service.py`/`handler.py`/`overview.js`/`upload.js`/fixtures/测试小改）；`lines_to_paragraphs` 契约不变（签名仅追加带默认值的 `page_width=None`，五字段返回结构 `page/para/text/row_range/section_hint` 不变）；`meta.json` 仅可选增量 `layout_stats`，`format_version` 不升版；无数据迁移，回滚无数据风险。
>
> **四条总纲（任何实现细节不得违反）**：① 唯一修复位置是解析层 `core/pdfread`，禁止检索端词表/文本清洗/停用词掩盖（5.1A.1-11）；② `core/retrieval` 与 `core/anchor.py` 零改动（T179 机检断言）；③ 判不准就回退单栏并留痕，禁止强判双栏、禁止因判定失败中断入库（5.1A.1-4）；④ 同版式不回归是发布门——单栏中文论文与既有全部合成样本输出与修复前逐字一致，回归即阻断发布（5.1A.1-7 验收 3、5.1A.3-7）。

### 11.0 代码基线、验收素材与已确认取舍

**代码基线（2026-11-26 实测）**：

- `segment.py`：`_group_rows`（45–60 行）全页 y 排序 + 行内 x 排序 + `"".join` 直拼；`_join_rows`（63–73 行）行间已有「双方边界 ASCII alnum 则插空格」逻辑（保留为三态 (b)）；`join_hyphenation`（24–25 行）正则要求 `\n`，从未生效；`lines_to_paragraphs(spans, page)` 两参签名。
- `content.py`：`iter_text_spans`（42–81 行）只产出 `(text, x, y, font, size)` 起点，无宽度。
- `app/ingest_service.py:236-248`：`data=None` 走 `sync_reparse` 冒充分支；`web/handler.py:313-342`：`api_paper_reparse` 无 file part 时 `data=None` 仍创建 task 并返回 202。
- `tests/test_api_contract.py:926-941`：`test_reparse_remove_and_delete` 断言「无文件 reparse → 202 → completed → version=2」（冒充行为已固化，须按 5.1A.1-9 授权改写）。
- `tests/fixtures/make_fixtures.py`：既有 7 样本构造函数 + `MANIFEST`；`tests/test_pdfread.py` 现有用例含 `test_two_columns_page`、`test_same_row_spans_are_sorted_by_x`（"hello " + "world"）。
- `data/imports/` 目录**存在但为空**（T05 创建的工作区骨架；`infra/store/paths.py` 路径表不生成 imports 下文件路径；数据目录无 `%PDF-` 魔数文件）——design 2.9.0.1 B9「无原文件留存」实测成立。
- **验收素材位置（实测澄清）**：五篇真实 PDF（SAGE、Deng、Holodeck、LayoutVLM、LayoutGPT）实际位于 `C:\Users\lenovo\Documents\ChatGPT\课程实践\`（测试目录**父级**；`real_papers_check.py:92` 以 `ROOT.parent.glob('*.pdf')` 定位）；`测试_20261124\real_data\` 为 2026-11-24 测试工作区（批次 `b_20261124201607_b54f` 含 P1–P5 损坏段落数据与 5 张卡片，用于「旧批次附原文件重解析」验收）；证据文件 `reference_text.json`、`sage_page8.png`、`holodeck_page1.png`、`original_hashes.json` 位于测试目录根。**全部只读使用，验收产物只写独立临时工作区，不写入用户测试目录。**
- **测试落点微调声明**：design 2.9.5.1 将 T-L 用例登记为「`tests/test_pdfread.py` 小改」；本清单把 T-L 用例置于两个**新测试文件**（T174/T175），使 `test_pdfread.py` diff 为空、既有用例零修改的机检更干净——实现落点微调，不改语义与覆盖。
- **与阶段 9/10 的文件重叠**：`web/handler.py`（T107/T143 ↔ T171）、`app/ingest_service.py`（阶段 9/10 无实质改动 ↔ T170）、`tests/test_api_contract.py`（T125/T160 ↔ T178）、`static/js/views/upload.js`（阶段 10 T148 展示层 ↔ T172 `duplicated` 提示）。均为字段级/分支级小改，无装配冲突。

**批次与依赖总览**

| 批次 | 名称 | 任务 | 数量 |
| --- | --- | --- | --- |
| L1 | 版式判定纯函数：常量与开关、投影剖面扫描、双峰验证与防护 | T162–T164 | 3 |
| L2 | 行聚合改造：栏内行流构造（串栏拆分）、跨栏 band 切分 | T165–T166 | 2 |
| L3 | 间距与断词恢复 + 编排接线：行内插空格、行级三态断词、`extract_pdf` 接入 | T167–T169 | 3 |
| L4 | 重解析入口与冒充分支删除：服务端 415、handler 前置校验、前端文件选择流 | T170–T172 | 3 |
| L5 | 验证：fixtures、判定/拼接用例、逐字一致回归门、回滚开关、重解析三路径、零改动机检、真实 PDF 验收、收尾归档 | T173–T181 | 9 |

**已确认取舍（Q1–Q6，默认方案定稿，变更须回需求阶段）**

| # | 取舍点 | 本清单采用 | 依据 |
| --- | --- | --- | --- |
| Q1 | 既有 `two_columns.pdf` 的版式判定 | 判**单栏回退**（左右栏估算覆盖区间重叠、无真实栏间隙），输出与修复前逐字一致；分栏验收由新增规范双栏样本 `two_columns_v2.pdf` 承担 | design 2.9.0.4 Q1 |
| Q2 | 跨栏块与「先左后右」的调和 | **band 切区段**：跨栏块把页面切成纵向区段，每区段内先左栏后右栏、栏内自上而下 | design 2.9.0.4 Q2 |
| Q3 | 无文件重解析的拒绝错误码 | 复用 `E_FILE_TYPE`（415）+ `detail` 固定提示文案；不新增错误码 | design 2.9.0.4 Q3 |
| Q4 | 幂等重复提交的「可重解析」提示放置 | `ingest_async` 的 `duplicated` 响应新增**可选字段** `reparse_hint`（常量文案），前端上传视图展示 | design 2.9.0.4 Q4 |
| Q5 | 断词合并条件 | 按 spec 5.1A.1-6 基线实现并**实测收紧**（双小写 + 行尾词内无 `/`、`:`、`=`、数字）；误合并时只收紧不放宽 | design 2.9.0.4 Q5、7.2-5 |
| Q6 | 回滚开关形态 | `layout.py` **模块级常量**三级开关（版式/间距/断词），非用户配置、不新增对外接口 | design 2.9.0.4 Q6、2.9.8.2 |

**系统红线（本阶段必须继续满足）**：仅 Python 标准库（pypdf 只作验收对照、项目外，不进交付物）；`lines_to_paragraphs` 契约不变；`core/retrieval` 与 `core/anchor.py` 零改动（T179 机检）；路由计数 **40/42 不变**（不新增路由与对外接口）；既有 **322 项测试逐字不回归**（唯一授权例外：`test_reparse_remove_and_delete` 无文件断言按 spec 5.1A.1-9 改写，T178）；解析路径、执行位置、单线程串行（4.1.14）与解析时限（4.1.5–4.1.7）不变，版式判定耗时计入既有预算、不新增独立时限；不自动批量重解析（1.5.4-2）；不处理测试报告问题②–⑦（5.1A.1-12）。

**执行顺序约束**：T176 的逐字一致基线**必须在 T165 动工（`segment.py` 首次修改）之前固化**（先跑基线脚本落盘期望值，再改代码）；T173（fixtures）只依赖 T162 的几何参数，可提前到 L2 开始前执行以便 L2/L3 边写边测。

### L1 版式判定纯函数（T162–T164）

- [x] **T162 建立版式判定常量、三级开关与 span 宽度估算**｜模块:M2 PDF 解析｜依赖:—
  - 目标：把 design 2.9.0.2 的 11 项可调阈值、三级回滚开关与 span 宽度估算收敛到新模块 `layout.py` 的单一来源，供版式判定与行聚合共用，对齐 spec 7.2-4/7.2-5「只调常量不改结论」的校准定位。
  - 改动文件：新建 `core/pdfread/layout.py`。
  - 实现要点：
    1. 常量 11 项逐字对齐 2.9.0.2 表：`GUTTER_MIN_PT`（页宽系数 0.03 + 绝对下限 18.0，实现为「`max(18.0, 0.03×page_width)`」的计算口径）、`GUTTER_COVER_TOLERANCE=0.10`、`COLUMN_BALANCE_MIN=0.20`、`GUTTER_CENTER_WINDOW=(0.25, 0.75)`（相对文本区宽度）、`CLUSTER_SEPARATION_MIN=1.0`、`SPAN_GAP_COVER_RATIO=0.60`、`CHAR_WIDTH_FACTOR=0.50`、`SPACE_GAP_RATIO=0.20`、`MIN_LAYOUT_ROWS=6`、`LAYOUT_SOFT_BUDGET_MS=200`、`HYPHEN_MERGE` 规则常量（行尾「ASCII 小写字母+`-`」且次行首 ASCII 小写字母且行尾词内不含 `/`、`:`、`=`、数字）。
    2. 三级开关：`LAYOUT_DETECT_ENABLED` / `SPACE_RESTORE_ENABLED` / `HYPHEN_MERGE_ENABLED`，模块级常量、默认全 `True`，非用户配置（Q6）；三级独立可关，全关 = 与修复前逐字等价（2.9.8.2）。
    3. 公共估算 `estimated_end(span) = x + len(text) × size × CHAR_WIDTH_FACTOR`——一切横向覆盖判定（栏间隙贯穿、跨栏覆盖、行内间距）共用；**估算只用于判定、不进入输出文本**，最坏情况是判定回退单栏（输出与旧版一致）。
    4. 模块为纯函数集合：无 IO、无状态、不 import `segment`（避免循环依赖）；判定只用 `text/x/y/size` 四类既有信息。
  - 验收：常量值与 design 2.9.0.2 表逐项相等且全项目无第二处硬编码（T179 机检单一来源断言）；三个开关默认 `True`；`estimated_end({"x":72,"size":12,"text":"hello"}) == 102.0`；`python -m py_compile core/pdfread/layout.py` 通过；模块无 `open`/`os`/`urllib`/`socket` 导入（7.2-4/7.2-5、2.9.0.2、2.9.2.1）。
  - 回滚/风险：新文件未被引用前零影响。风险：常量散落到 `segment.py` 形成双源——T179 以「`SPACE_GAP_RATIO` 等常量只在 `layout.py` 定义」断言锁死。

- [x] **T163 实现投影剖面候选栏间隙扫描**｜模块:M2 PDF 解析｜依赖:T162
  - 目标：以行首 span 为样本、2pt 垂直带标记行覆盖，扫描满足宽度与贯穿率的纵向空白带并施加中心窗口约束，产出候选栏间隙。
  - 改动文件：`core/pdfread/layout.py`。
  - 实现要点：
    1. 行首样本：对页面 spans 先按既有容差公式（`abs(y差) <= max(2.0, size×0.5)`，与 `_group_rows` 一致）聚为临时行，每行取 x 最小的 span 起点（双栏页左栏行首集中于左栏左缘、右栏行首集中于右栏左缘，两簇分离即双峰信号）。
    2. 垂直带划分：文本区 = 全部 span 估算右缘的最小值到最大值；按 2pt 宽分带（bin）；每行标记其**覆盖**的带（行首起点到该行最大估算右缘）。
    3. 空白带扫描：连续带宽 ≥ `GUTTER_MIN_PT` 且被覆盖的行数比例 ≤ `GUTTER_COVER_TOLERANCE`（贯穿率 ≥ 90% 的行在此处无文本）→ 候选栏间隙 `[x1, x2]`；取满足条件的最宽候选（多候选取中心最接近文本区中线者）。
    4. 中心窗口（G4）：候选间隙中心须落于文本区宽度的 `[0.25, 0.75]`，排除页边距/窄边空隙被误当间隙。
    5. 计算复杂度 O(行数 × 带数)，带数 ≈ 文本区宽/2pt；一次扫描无嵌套循环。
  - 验收：合成 spans（两栏 x∈[50,300] 与 [320,560]、间隙 20pt 贯穿 10 行）扫描出候选 `[300, 320]`；词间空隙（<18pt）不成候选（G1）；中心落在文本区宽 10% 处的空白带被中心窗口否决（G4）；文本稀疏（行数 < `MIN_LAYOUT_ROWS`）不进入扫描直接回退（5.1A.1-1、2.9.2.2 阶段一）。
  - 回滚/风险：纯函数可独立单测。风险：行覆盖估算把词间空隙当贯穿——G1 宽度下限与 G2 贯穿率双卡；估算误差由 `GUTTER_COVER_TOLERANCE` 容差吸收。

- [x] **T164 实现双峰分离度验证、七重防护与回退矩阵**｜模块:M2 PDF 解析｜依赖:T163
  - 目标：对候选间隙两侧行首起点做双峰分离度验证，落全 G1–G7 防护与保守回退矩阵，完成 `detect_layout(spans, page_width)` 纯函数入口。
  - 改动文件：`core/pdfread/layout.py`（`detect_layout` 完成）。
  - 实现要点：
    1. `detect_layout(spans, page_width)` 返回 `{"mode": "single|two_column|undetermined", "gutter": [x1, x2] 或 None, "reason": str, "rows": n}`；`LAYOUT_DETECT_ENABLED=False` 时直接返回 `single`（短路，`reason="disabled"`）。
    2. 阶段二验证（防偶然空隙）：对候选间隙两侧行首起点集合 `L`、`R`，`separation = min(R) − max(L) ≥ CLUSTER_SEPARATION_MIN × max(spread(L), spread(R), 1.0)`（G5）；同时校验 `min(左栏行数, 右栏行数) ≥ COLUMN_BALANCE_MIN × 非跨栏总行数`（G3）。
    3. 七重防护逐项落实（表 2.9.2.2）：G1 间隙宽度、G2 贯穿率 ≥ 1−容差、G3 两栏行数均衡、G4 中心窗口、G5 双峰分离度、G6 页面行数 ≥ `MIN_LAYOUT_ROWS`、G7 判定全程 `try/except` + 软时限 `LAYOUT_SOFT_BUDGET_MS`（超时中断判定、时限优先于版式精度）。
    4. 回退矩阵（2.9.2.5）：行数不足 → `too_few_rows`；无候选间隙或 G1–G5 任一不满足 → `no_gutter` 或对应防护编号；内部异常（坐标非数值/NaN/越界）→ `layout_error`；软时限耗尽 → `layout_budget`——一律回退单栏（`undetermined`），不中断解析；无文本页不触发判定（空段落占位既有行为）。
    5. 判定只用既有四类信息（文本内容、横向起点、纵向基线、字号），无固定坐标假设、不读文件名与元数据（5.1A.1-1 硬约束）。
  - 验收：规范双栏 spans 判 `two_column` 且 `gutter` 正确；间隙仅 6 行贯穿（G2 失败）、一栏仅 2 行（G3）、行数 5（G6）各判 `undetermined` 且 `reason` 对应；注入 NaN 坐标 span 判 `layout_error` 且**不抛异常**；构造大输入/慢路径触发软时限判 `layout_budget`；开关 `False` 全部返回 `single`（5.1A.1-1/4、5.1A.3-1/3/8、2.9.2.2、2.9.2.5）。
  - 回滚/风险：`LAYOUT_DETECT_ENABLED=False` 即整体回退判定（部分回滚，间距/断词仍生效）。风险：误判双栏（R22）——七重防护+双峰验证双保险；回退页留痕可定位页码（T169 日志）。

### L2 行聚合改造与拼接（T165–T166）

- [x] **T165 重写 `_group_rows` 为栏内行流构造（含串栏行拆分）**｜模块:M2 PDF 解析｜依赖:T164、（T173 建议先行）
  - 目标：把「全页排序 + 同行零空格直拼」的旧行聚合替换为「分栏 → 跨栏行预拆分 → 栏内等价聚合 → 先左后右行流排序」，根治串栏；单栏/回退路径与旧实现**逐行相同**（不回归的结构性保障）。
  - 改动文件：`core/pdfread/segment.py`（`_group_rows` 重写为行流构造；`lines_to_paragraphs` 签名追加 `page_width=None` 可选参数，既有两参调用零改动）。
  - 实现要点：
    1. **先分栏**：`detect_layout` 判定 `two_column` 后，对每个 span 按起点归属栏（起点 < 间隙中点 → 左栏；≥ → 右栏）；判定为 `single`/`undetermined`/开关关闭 → 行流构造退化为「全页基线容差聚合 + 行内按 x 排序」，与旧 `_group_rows` 输出的行序列**逐行相同**（等价路径）。
    2. **跨栏行预拆分**：行内相邻 span 空隙覆盖候选间隙宽度 ≥ `SPAN_GAP_COVER_RATIO`（0.60）→ 该行在空隙处拆为左右两半（串栏行还原为两栏各行）；拆不出（覆盖比例 ∈ (0, 0.60) 灰区）→ 整行按跨栏块处理并留痕 `ambiguous_spanning`（5.1A.3-2 灰区规则）。
    3. **栏内行聚合**：对每栏分别执行**与旧实现逐字等价**的基线容差聚合（`abs(y差) <= max(2.0, size×0.5)`，行内按 x 排序）——容差公式原样保留，只是作用域从「全页」缩小为「栏内」（2.9.1.2 关键不变量）。
    4. **行流排序**：`[左栏行(按 y 降序)] + [右栏(按 y 降序)]`；栏边界处插入**强制分段点**（`force_break`），旧 `_group_paragraphs` 的间隙判据（`gap > size×1.8 或 size_changed`）在其余位置照常生效（5.1A.1-2 验收 3：栏边界两侧文本不粘连）。
    5. 空页面/空 spans：返回空行流，`lines_to_paragraphs` 走既有占位路径（`[{"page":…, "para":1, "text":"", …}]`）零改动。
  - 验收：规范双栏 spans 输出行流左栏全部先于右栏、无左右穿插（T175 用例）；同一 y 左右栏各有 span 时拆分回两栏各行、不拼接为同一行（T-L3）；单栏 spans（含 `two_columns.pdf` 全样本）行流与旧 `_group_rows` 逐行相同（T175 等价断言）；`lines_to_paragraphs(spans, 1)` 两参调用继续成立；返回值五字段结构不变（B4 契约；5.1A.1-1/2、2.9.2.3）。
  - 回滚/风险：`LAYOUT_DETECT_ENABLED=False` 行流退化为旧 `_group_rows` 语义。风险：跨栏预拆分与聚合顺序错误导致行丢失——T175 以「拆分后 span 总数守恒」断言锁死；动工前必须先固化 T176 逐字一致基线。

- [x] **T166 实现跨栏区域 band 切分与独立成段**｜模块:M2 PDF 解析｜依赖:T165
  - 目标：跨栏文本块（标题/图表题注）识别为 band，把页面切成纵向区段、每区段内先左栏后右栏，band 独立成段不夹入正文——根除「标题夹入正文」形态。
  - 改动文件：`core/pdfread/segment.py`。
  - 实现要点：
    1. 跨栏行判定：行的估算覆盖横跨候选间隙（起点在左栏区、估算右缘越过间隙右缘，且 T165 预拆分失败）；典型形态为论文标题、图表题注、表格说明。
    2. band 语义（Q2 定稿）：跨栏行按 y 相邻性聚成 band；最终行流 = `band1 → (区段1左栏 + 区段1右栏) → band2 → (区段2左栏 + 区段2右栏) → …`——每区段内先左栏后右栏，跨栏块按纵向位置参与全页阅读顺序。
    3. 独立成段：band 自身作为独立段组参与段落切分；band 边界插入 `force_break` 兜底（字号与上下行相同时也强制分段）——标题字符不夹入正文段落（5.1A.1-3 验收 2）。
    4. 灰区规则（5.1A.3-2）：空隙覆盖比例在灰区的行保守按跨栏块处理 + 留痕 `ambiguous_spanning`，不并入任何一栏正文。
    5. band 聚合复用 `_group_paragraphs` 判据（字号差异/间隙触发分段）+ band 边界强制分段；不新增段落结构字段。
  - 验收：顶部跨栏标题（起点 50、估算右缘 560、字号 16）独立成段（段 1），正文从段 2 起，标题字符不出现在任何正文段（T-L2）；中部跨栏题注把页面切成两区段、每区段先左后右；同一纵向区间跨栏标题与左右栏正文并存时标题独立不夹入（5.1A.1-3、2.9.2.4）。
  - 回滚/风险：随 T165 开关共同回滚。风险：band 与栏行的 y 相邻性误聚合（R22 变体）——`force_break` 兜底保证最坏也只是分段位置偏移、不产生串栏。

### L3 间距与断词恢复、编排接线（T167–T169）

- [x] **T167 实现 `_spans_to_text` 行内单词间距恢复**｜模块:M2 PDF 解析｜依赖:T162（不依赖 T165，单栏路径也启用）
  - 目标：替换旧行拼接 `"".join` 零空格直拼（粘词根因），按横向间距阈值 + 双边界 ASCII alnum 条件插空格；中文与既有合成样本拼接结果逐字不变。
  - 改动文件：`core/pdfread/segment.py`（新增 `_spans_to_text`，替换 `_group_rows` 行文本拼装的 `"".join`）。
  - 实现要点：
    1. 对同栏同行按 x 排序的相邻 span (a, b)：`gap = b.x − (a.x + len(a.text) × a.size × CHAR_WIDTH_FACTOR)`；**边界条件** = a 尾字符与 b 首字符均为 ASCII 字母或数字；`gap ≥ max(a.size, b.size) × SPACE_GAP_RATIO (0.20)` 且边界条件成立 → 插入一个空格；否则直接拼接（同一单词被绘制指令拆分，禁止拆词，5.1A.1-5 验收 2）。
    2. **中文不触发**：边界条件要求双端 ASCII alnum，中文相邻直拼，与旧版逐字一致。
    3. **白名单天然涵盖**（无词表）：URL（`https://` 尾随 `/`、`:` 非 alnum → 直拼）、DOI（尾随 `/`）、连字符复合词（尾随 `-`）、代码字面量（`snake_case` 中 `_` 非 alnum）——边界条件天然否决（5.1A.1-5 验收 3 例外清单）。
    4. `SPACE_RESTORE_ENABLED=False` → 回到零空格直拼（部分回滚开关）；该函数同时是单栏路径的行内拼接器（全局替换旧直拼，中文/符号边界否决保证回归面为零）。
    5. 既有样本兼容口径（design 2.9.2.6）：`test_same_row_spans_are_sorted_by_x` 的 "hello " + "world" 间距 48pt ≥ 12×0.20 且尾字符为空格——边界条件不成立 → 直拼 `"hello world"` 与期望逐字一致（含 span 自带空格）。
  - 验收：同栏同行 "demon"（x 递增）与 "strating" 间距 ≥ size×0.20 → 输出 `demon strating`（插空格，T-L4）；"state" 与 "-of" 间距 < size×0.20 → 输出 `state-of`（直拼不拆词，T-L5）；URL 断行 `https://ex-`/`ample.com`、DOI 尾随 `/`、复合词不误插空格（T-L10）；中文相邻 span 输出与旧版逐字一致；开关 `False` 输出与旧版直拼逐字一致（5.1A.1-5、2.9.2.6、7.2-4）。
  - 回滚/风险：`SPACE_RESTORE_ENABLED=False` 独立回滚。风险：对单栏样本引入多余空格（R25）——边界双 alnum 否决 + 间距阈值 + T176 逐字一致快照三重防线；阈值只允许上调收紧（7.2-4）。

- [x] **T168 重写 `_join_rows` 为行级三态断词合并**｜模块:M2 PDF 解析｜依赖:T167、T165
  - 目标：修复既有 `join_hyphenation` 从未生效的缺陷（根因③），在行边界信息尚在的行级判定三态拼接：合并断词 / 插空格 / 直拼。
  - 改动文件：`core/pdfread/segment.py`（`_join_rows` 重写为三态；保留 `join_hyphenation` 原函数作 span 内兜底，`normalize_ligatures`/`split_long_paragraph`/`_group_paragraphs` 原样保留）。
  - 实现要点：
    1. 对栏内段组相邻行 (prev, cur) 三态判定：(a) **合并**——prev 尾为「ASCII 小写字母 + `-`」且 cur 首为 ASCII 小写字母，且 prev 尾部词内不含 `/`、`:`、`=`、数字（Q5 收紧式条件）→ 去掉连字符拼接为完整单词；(b) **空格**——双方边界为 ASCII alnum → 插一个空格（既有 `_join_rows` 逻辑保留）；(c) **直拼**——其余（含中文边界、行尾非连字符、cur 首数字/大写 → 连字符保留原样）。
    2. `HYPHEN_MERGE_ENABLED=False` → (a) 态关闭，落到 (b)/(c)（回到普通跨行空格规则，独立可关）。
    3. 不合并情形（5.1A.1-6 验收 2/3）：次行数字或大写开头 → 保留连字符与换行边界；中文行 → (c)；无连字符普通换行 → (b)/(c)，不强制合并。
    4. 既有函数兼容：`join_hyphenation` 保留（`SegmentTests.test_hyphenation` 断言 `"exam-\nple" → "example"` 继续通过，作 span 内兜底）；断词判定在行级完成（此时行边界信息尚在），不依赖 `\n`。
    5. 收紧方向锁定：误合并实测出现时只能收紧字符级条件（如行尾词内不得再含 `-`），不得放宽 5.1A.1-6 保守性（7.2-5）。
  - 验收：行尾 `re-` 接次行 `sumé`（首字符小写）合并为完整词（T-L6，5.1A.1-6 验收 1 示例）；次行首数字/大写/中文行三态均不合并、连字符与换行边界保留（T-L7）；`state-` 行尾断行不误合并为 `stateof-the-art`（收紧条件防 URL/化学式断行）；既有 `test_hyphenation` 单测继续通过；开关 `False` 时断词保留连字符（5.1A.1-6、2.9.2.7、7.2-5）。
  - 回滚/风险：`HYPHEN_MERGE_ENABLED=False` 独立回滚。风险：断词误合并（R24）——收紧式条件 + T-L7/T-L10 用例覆盖；7.2-5 实测校准只收紧不放宽。

- [x] **T169 `extract_pdf` 接入版式判定与留痕**｜模块:M2 PDF 解析｜依赖:T164、T165
  - 目标：在既有逐页解析循环内传入 `page_width`、透传版式判定结果，新增逐页版式日志与结果级 `layout_stats` 可选字段，解析预算口径不变。
  - 改动文件：`core/pdfread/__init__.py`。
  - 实现要点：
    1. `page_width` 来源：`iter_pages` 已提供的 `MediaBox` 宽（`core/pdfread/pages.py` 既有能力，零改动读取）；MediaBox 缺失时以首行 span 推断页面右缘兜底；旋转页非常规坐标在 G7 异常捕获内回退。`page_width` 仅用于版式判定与间隙几何，不进入文本输出。
    2. 循环内调用 `lines_to_paragraphs(spans, page_index, page_width=…)`（签名可选参数，既有两参调用零改动）；`detect_layout` 在行聚合前执行（5.1A.1-1 版式判定前置）。
    3. 逐页版式日志（2.9.3.1）：沿用既有 `infra/logger` 结构化 stderr，**不新增文件与接口**；每页一行 `layout_decided batch=… paper=… page=… mode=single/two_column/undetermined reason=… rows=… gutter=[x1,x2]`；双栏命中与回退均 `info`（回退是设计行为非故障）；判定异常记 `warning`（`layout_error` 含异常类型名，不含坐标原始值、不含正文文本）。
    4. 结果级留痕（2.9.3.2）：`extract_pdf` 返回值新增**可选字段** `layout_stats = {"two_column_pages": n, "single_pages": n, "undetermined_pages": [页码列表截断至 10]}`；落盘 `meta.json` 由 `_finish` 既有路径透传（T170），`format_version` 不升版；不参与任何业务判定。
    5. 性能：版式判定在既有逐页循环内同步执行（单线程串行不变，4.1.14）；判定耗时计入既有页面处理段（与解压/抽取/切分同段计时），不新增独立时限；`progress_cb` 进度机制零改动。
  - 验收：`extract_pdf(双栏样本)` 返回含 `layout_stats` 且双栏页计数正确；单栏样本 `single_pages` 计数正确；注入异常坐标的页 `undetermined_pages` 含页码且解析不中断；日志每页一条 `layout_decided`、正文文本不出现在日志；返回值其余键（`page_count/language/printable_ratio/paragraphs/per_page/failure`）结构与语义不变；既有 `test_page_count_and_paragraphs`/`test_progress_callback` 继续通过（5.1A.1-1/8、5.1A.3-1/3/8、2.9.3、2.9.7）。
  - 回滚/风险：`layout_stats` 为可选字段、缺失即无此能力的旧数据兼容。风险：`page_width` 推断错误导致误判——G7 异常捕获兜底回退单栏（输出同旧版，不更糟）。

### L4 重解析入口与冒充分支删除（T170–T172）

- [x] **T170 删除 `reparse` 冒充分支并透传 `layout_stats`**｜模块:M1 编排｜依赖:T169
  - 目标：`data=None` 从「重存旧段落冒充重解析」改为同步拒绝（Q3：`E_FILE_TYPE` 415 + 固定文案），附文件路径复用既有 `_finish`/`_invalidate_dependents` 零改动，`meta.json` 透传 `layout_stats`。
  - 改动文件：`app/ingest_service.py`（删除 `ingest_service.py:236-248` 的 `sync_reparse` 整段；`ingest_async` duplicated 响应追加 `reparse_hint` 可选字段）。
  - 实现要点：
    1. **删除冒充分支**：`reparse(batch_id, paper_id, data=None, …)` 时抛 `AppError("E_FILE_TYPE", 415, detail="本地不保存原文，需重新提供原 PDF 才能重建文本")`——同步拒绝，不创建 task、不递增版本、不触发失效联动，论文状态与既有段落文本不变（5.1A.1-9 验收 2、5.1A.3-4）。
    2. 附文件路径不变：`_validate_upload` → `_parse_with_retry`（4.2.2 自动重试 1 次沿用）→ `_finish(version = paper.version + 1)` → `_invalidate_dependents("paper_reparsed")`——全部复用既有实现（6.2-11、6.3-11 失效联动零改动）；`data` 字节流经 `extract_pdf` 一次消费后即释放，**不落盘**（B9：5.1.1-18 原文不留存；`data/imports/` 现状为空骨架，「数据目录无 `%PDF-` 魔数」断言继续成立）。
    3. **幂等提示（Q4）**：`ingest_async` 的 `duplicated` 分支新增可选字段 `reparse_hint`（常量文案：「该论文已存在；如需以当前版本解析器重建文本，可在论文详情中对原文件重新解析」）；上传幂等语义（5.1.1-10：返回已存在、论文数不变）零改动。
    4. `_finish` 透传 `layout_stats`：`meta.json` 的 `detail` 字典追加键，`format_version` 不升版（B7 口径）。
    5. 不自动批量重解析（1.5.4-2）；中断恢复沿用 5.1.3-6/6.7-11 既有 task/progress 机制零改动（5.1A.3-5）。
  - 验收：已入库论文无文件调用 `reparse(data=None)` 抛 415 `E_FILE_TYPE` 且 detail 为固定文案；论文 `version` 不变、无 task 创建、卡片/对比表状态不变（T-R1）；附原文件重解析走既有异步路径：202 → completed → version+1 → 段落重建 → 关联卡/表置 invalidated（T-R2）；重复上传同指纹文件返回 `duplicated:true` + `reparse_hint` 字段、论文数不变（T-R3）；重解析后 `meta.json` 含 `layout_stats`、`format_version` 未升版；数据目录检索不到 `%PDF-` 魔数（5.1A.1-9、5.1A.3-4/5、2.9.4.2）。
  - 回滚/风险：删除分支后行为不可回退到冒充（spec 明令禁止）。风险：误删共用逻辑——冒充分支为独立 `else` 块整段移除，`_finish`/`_invalidate_dependents` 不动，以 T178 契约测试覆盖三条路径。

- [x] **T171 handler 前置校验无文件重解析请求**｜模块:M1 接入层｜依赖:T170
  - 目标：接口 9 的 `data=None` 分支由 handler 校验前置（multipart 缺 `file` part 直接 415 + 固定文案、不创建 task），异步任务里不再可能出现无文件请求；路由、方法、成功路径语义全部不变。
  - 改动文件：`web/handler.py`（`api_paper_reparse`，现 313–342 行）。
  - 实现要点：
    1. 前置校验：`body` 缺 `file` part 或 `data` 为空 → 抛 `AppError("E_FILE_TYPE", 415, detail=固定文案)`（与 T170 同文案常量），**不创建 task**（现状 `api_paper_reparse` 无 file 时仍 `tasks.create_task` 并返回 202——该路径删除）；论文不存在仍先判 404（`E_NOT_FOUND` 语义不变）。
    2. 附文件路径零改动：`_validate_upload` 校验（魔数/大小）→ `ingest_service.reparse(bid, pid, data, filename)` → 202 + task_id 既有异步口径不变；`tasks.create_task`/`update_progress`/`set_result` 机制照旧。
    3. 路由计数 **40/42 不变**：`POST /api/v1/batches/{bid}/papers/{pid}/reparse` 路由注册不动、不新增任何路由与对外接口（B6、5.1A.1-12）。
    4. 错误码封闭枚举不突破（4.4-2）：复用 `E_FILE_TYPE`，与 `_validate_upload` 同族校验。
  - 验收：无文件 POST reparse 同步返回 415 + 固定文案，无 `task_id` 返回、`tasks` 列表无新任务（T-R1 API 层）；论文不存在返回 404 语义不变；附文件路径返回 202 + task_id → 轮询 completed → version+1（T-R2 API 层）；`ROUTER.count()` = 40、`include_internal=True` = 42（T179 断言）；既有 `test_reparse_remove_and_delete` 的 404 子断言（P9 reparse）不受影响（2.9.4.3、5.1A.1-9 验收 2）。
  - 回滚/风险：分支级行为修正（spec 定义的新语义），成功路径零改动。风险：与阶段 9/10 的 handler 改动叠加冲突——本任务只动 `api_paper_reparse` 一个方法体，路由注册表零触碰。

- [x] **T172 前端重解析文件选择流与幂等提示展示**｜模块:M8 前端界面｜依赖:T170、T171
  - 目标：「重新解析」按钮从「直接 POST 空 body」改为「先弹文件选择」，未选文件前端即提示固定文案、不发请求；上传视图对 `duplicated:true` 展示 `reparse_hint`。
  - 改动文件：`static/js/views/overview.js`（现 50–65 行 `retry` 函数改造）；`static/js/views/upload.js`（现 187–189 行 duplicated 分支追加提示）。
  - 实现要点：
    1. `overview.js` `retry`：点击「重新解析」→ 弹文件选择（`<input type="file" accept=".pdf">`，复用 upload 视图的初筛逻辑）；未选文件 → 前端即提示「本地不保存原文，请重新上传原 PDF 以重建文本」、**不发起请求**；选中后以 `FormData` 提交（api.js 既有 multipart 通道复用）。
    2. `upload.js` duplicated 分支：`data.reparse_hint` 存在时追加展示常量文案（toastInfo 或行内提示），字段缺失（旧服务端兼容）不展示、不报错。
    3. 交互回归控制（R26）：改造限于 `retry` 按钮点击流；文件选择器复用 upload 视图既有组件；无新增路由调用、无 `innerHTML` 拼接（沿用 `textContent`/DOM API）；错误响应经既有 `toastError` 展示 415 文案。
    4. 旧用户习惯引导：无文件场景有明确引导文案，可直接引导走「上传 → 幂等已存在 → reparse_hint」路径。
  - 验收：点击「重新解析」弹文件选择而非直接发请求；未选文件显示固定文案且网络面板零请求；选中 PDF 后 multipart 提交成功、轮询到 completed 并刷新版本号；`duplicated:true` 响应展示 `reparse_hint` 文案；`duplicated` 响应缺该字段时上传视图行为与改动前一致；无 `innerHTML` 拼接（5.1A.1-9 验收 2/3、5.1A.2 交互流程、2.9.4.3）。
  - 回滚/风险：还原 `retry` 函数与 duplicated 分支两个小改动即回滚。风险：旧用户习惯空 body 直点（R26）——前端固定文案引导 + 幂等 `reparse_hint` 双路径兜底。

### L5 验证与验收（T173–T181）

- [x] **T173 构建规范双栏 fixture `two_columns_v2.pdf` 与控制样本**｜模块:测试地基｜依赖:T162（只依赖几何参数，可提前执行）
  - 目标：为分栏/跨栏/串栏/断词/粘连用例提供几何满足 G1–G5 的规范双栏合成样本，既有 7 个 fixture 构造函数与字节零改动。
  - 改动文件：`tests/fixtures/make_fixtures.py`（新增 `build_two_columns_v2()` 与若干单栏控制样本；`MANIFEST` 追加条目）。
  - 实现要点：
    1. `build_two_columns_v2()`：两栏 x∈[50,300] 与 [320,560]、栏间隙 20pt 贯穿 ≥10 行；包含跨栏标题行（起点 50、估算右缘 560、字号 16）、串栏行（同一 y 左右栏各一 span）、断词行（行尾 `re-` 接次行小写）、拆分单词行（同行两 span 间距 ≥/＜ size×0.20 各一处）。
    2. 单栏控制样本：常规单栏英文页、含行内多 span 的单栏页（验证单栏路径插空格行为）。
    3. 确定性：构造函数纯字节拼接（复用 `_stream`/`_build_pdf`/`_line` 既有辅助），两次调用字节一致；manifest 条目含 `page_count/paragraphs_min/failure/notes` 口径与既有格式一致。
    4. **既有 7 样本零改动**：`build_simple_en` 等既有构造函数不修改，`test_samples_are_small_and_deterministic` 对新样本同样成立（<200 KB、确定性）。
  - 验收：`build_two_columns_v2()` 两次构造字节一致；新 fixture 经 `extract_pdf` 判 `two_column`（配合 T164 验收）；既有 7 个 fixture 文件字节与改动前 SHA-256 一致；manifest JSON 可解析且含新条目；全部样本 <200 KB（2.9.6.1、Q1）。
  - 回滚/风险：测试地基独立。风险：新样本几何不满足 G1–G5 导致判定回退——以 `extract_pdf` 判定断言在设计参数下先行验证（T162 常量即依赖来源）。

- [x] **T174 编写版式判定单元测试（T-L1/T-L2/T-L8/T-L9 纯函数组）**｜模块:测试｜依赖:T164、T173
  - 目标：以合成 span 序列直接驱动 `detect_layout`/行流构造，锁死分栏、跨栏独立、回退矩阵与异常不中断的口径。
  - 改动文件：新建 `tests/test_pdfread_layout.py`。
  - 实现要点：
    1. T-L1 规范双栏：两栏几何（见 T173）→ 判 `two_column`、行流左栏全文先于右栏、无左右穿插。
    2. T-L2 跨栏标题独立：顶部标题行 → 独立成段（段 1）、正文从段 2 起、标题字符不出现在任何正文段。
    3. T-L8 回退触发矩阵：栏间隙仅 6 行贯穿（G2 失败）/一栏仅 2 行（G3）/行数 5（G6）各判 `undetermined` + 对应 `reason`，输出与旧版单栏行为等价。
    4. T-L9 回退不失败：注入坐标 NaN span → `layout_error` 留痕、解析完成、段落产出非空（5.1A.3-3 不中断）。
    5. 全部用例直接调用 `detect_layout(spans, page_width)` / `lines_to_paragraphs(spans, page, page_width)` 纯函数（不必构造 PDF），标准库 `unittest`；`page_width` 用 612（Letter）。
  - 验收：`python -m unittest tests.test_pdfread_layout` 全绿；T-L1/T-L2/T-L8/T-L9 期望逐项满足；回退矩阵六类 reason（`too_few_rows/no_gutter或防护编号/layout_error/layout_budget/ambiguous_spanning`）各有用例（2.9.6.1 T-L 系列判定组）。
  - 回滚/风险：测试独立。风险：为迁就实现放宽防护断言——回退矩阵 reason 逐项断言不得放宽。

- [x] **T175 编写行流与拼接单元测试（T-L3–T-L7/T-L10 串栏拆分与三态组）**｜模块:测试｜依赖:T165–T168、T173
  - 目标：锁死串栏行拆分、行内插空格/直拼、断词三态合并与白名单直拼的行为口径，并断言单栏等价路径行流与旧实现逐行相同。
  - 改动文件：新建 `tests/test_pdfread_layout.py`（拼接组并入同一文件）或新建 `tests/test_pdfread_join.py`（与 T174 二选一落点，实施时按文件规模决定，覆盖不变）。
  - 实现要点：
    1. T-L3 串栏行拆分：同一 y 左右栏各有 span、间隙 20pt 空隙 → 左右片段分属两栏行流、不拼接为同一行；拆分后 span 总数守恒。
    2. T-L4 行内粘连修复：同行 "demon"+"strating" 间距 ≥ size×0.20 → `demon strating`。
    3. T-L5 同词拆分直拼："state"+"-of" 间距 < size×0.20 → `state-of`（不插空格不拆词）。
    4. T-L6 断词合并：行尾 `re-` 接次行 `sumé` → 合并为完整词（spec 5.1A.1-6 验收 1 示例）。
    5. T-L7 断词不合并三态：次行首数字/大写/中文行 → 连字符与换行边界保留。
    6. T-L10 白名单直拼：URL 断行 `https://ex-`/`ample.com`、DOI 尾随 `/` 复合词 → 不误插空格不误合并。
    7. 单栏等价断言：单栏 spans（含随机生成的多 span 页）经新行流构造与「旧算法参考实现」（测试内复刻旧 `_group_rows` 逻辑）行序列逐行相同；中文 spans 拼接结果与旧直拼逐字一致。
  - 验收：`python -m unittest` 对应用例全绿；T-L3–T-L7/T-L10 期望逐项满足；单栏等价断言在 ≥3 组不同分布的单栏 spans 上成立（2.9.6.1 T-L 系列拼接组、2.9.2.3）。
  - 回滚/风险：测试独立。风险：span 总数守恒断言遗漏（行拆分丢 span）——T-L3 守恒断言为强制项。

- [x] **T176 固化单栏与既有合成样本逐字一致回归基线（单列，不得合并）**｜模块:测试｜依赖:T165 动工**前**执行（见执行顺序约束）
  - 目标：把「修复前输出」固化为逐字快照（黄金基线），使同版式不回归由结构性等价 + 快照门双重保障，回归即阻断发布（5.1A.3-7）。
  - 改动文件：新建 `tests/test_pdfread_regression.py` 与基线数据 `tests/fixtures/regression_baseline.json`（7 个既有 fixture 的 `extract_pdf` 输出段落文本/页数/段号/语言快照，由基线脚本一次性生成落盘）。
  - 实现要点：
    1. 基线脚本（测试文件内 `generate_baseline()` 辅助）：在**改动 segment.py 之前**对既有 7 个 fixture 全量 `extract_pdf`，把 `paragraphs[].text/page/para/lang`、`page_count/language/per_page` 序列化为 JSON 落盘（黄金文件提交入库）。
    2. 回归测试：`test_pdfread_regression.py` 加载基线 JSON，对当前实现输出逐字段比对（文本逐字符全等，含空格/标点/连字符）；差异即失败并输出首个差异位置。
    3. 覆盖 T-S1/T-S2/T-S3：`simple_en.pdf`（单栏英文）、`chinese_cmap.pdf`（中文含无空格直拼不变）、7 fixture 全集（含 Q1：`two_columns.pdf` 判单栏、输出与修复前逐字一致）。
    4. 全量 322 项回归：`python -m unittest discover tests`（阶段 0–10 既有全部测试）作为发布门的一部分，逐字不回归。
    5. 基线黄金文件生成后**只读**：任何实现改动导致基线不匹配都判回归，禁止「重新生成基线以通过测试」（除非走需求变更流程）。
  - 验收：基线 JSON 含 7 fixture 全量快照且在 T165 动工前生成（时间戳/评审记录佐证）；修复后 `python -m unittest tests.test_pdfread_regression` 全绿（逐字一致率 100%）；`python -m unittest discover tests` 既有 322 项全绿（5.1A.1-1 验收 2、5.1A.1-7 验收 3、5.1A.3-7、2.9.6.2）。
  - 回滚/风险：基线文件独立于实现。风险：基线生成时机晚于代码改动（快照已含新行为）——执行顺序约束强制「先基线后动工」，评审时核对基线文件生成时间早于 segment.py 首次提交。

- [x] **T177 验证三级回滚开关全关等价性（单列，不得合并）**｜模块:测试｜依赖:T165、T167、T168
  - 目标：证明三级常量开关（版式/间距/断词）独立可关且全关时输出与修复前逐字等价（2.9.8.2 完全回滚设计）。
  - 改动文件：新建 `tests/test_pdfread_rollback.py`。
  - 实现要点：
    1. 用 `unittest.mock.patch` 逐组合切换 `core.pdfread.layout` 三开关（8 种组合）：`LAYOUT_DETECT_ENABLED`/`SPACE_RESTORE_ENABLED`/`HYPHEN_MERGE_ENABLED`。
    2. 全关组合：对 7 个既有 fixture + `two_columns_v2.pdf` 断言输出与 T176 基线（既有 fixture 部分）/旧算法参考输出逐字一致——**完全回滚等价性**。
    3. 单关版式（`LAYOUT_DETECT_ENABLED=False`）：双栏样本行流回退单栏（`layout_stats.two_column_pages=0`），但间距/断词仍生效（部分回滚语义，2.9.8.2 表）。
    4. 单关间距/单关断词：分别断言对应行为回退且其余能力不受影响（独立可关）。
    5. 开关为模块常量（非 `service.json` 配置、非用户配置）：断言 `service.json` 结构无新增键（Q6）。
  - 验收：8 种开关组合下无异常；全关组合逐字等价修复前（既有 7 fixture 与基线全等）；单关版式双栏判定计数归零；单关间距输出回到零空格直拼；单关断词连字符保留；`python -m unittest tests.test_pdfread_rollback` 全绿（2.9.8.2、Q6）。
  - 回滚/风险：测试独立。风险：mock patch 泄漏影响其他用例——每用例 `setUp/tearDown` 显式还原开关。

- [x] **T178 编写重解析三路径契约测试并授权改写既有断言（单列，不得合并）**｜模块:测试｜依赖:T170、T171、T172
  - 目标：以 T-R1/T-R2/T-R3 三路径锁死「无文件同步 415 / 附文件 202 重建 / 幂等提示」的新语义，并按 spec 5.1A.1-9 授权改写 `test_reparse_remove_and_delete` 的冒充断言。
  - 改动文件：`tests/test_api_contract.py`（`test_reparse_remove_and_delete` 第 926–941 行无文件断言改写为 415 + 固定文案 + version 不变 + 无 task；新增 T-R 系列断言）。
  - 实现要点：
    1. **既有断言改写（唯一授权例外）**：原「无文件 POST reparse → 202 → completed → version=2」改为「415 + `E_FILE_TYPE` + 固定文案 detail + version 仍为 1 + `tasks` 列表无 reparse 任务」；带文件重解析路径（version 递增至 2）以新增用例覆盖；改写依据 spec 5.1A.1-9 验收 2 明令（design 2.9.4.4）。
    2. T-R1 无文件拒绝（API 层）：`POST reparse` 无 file part → 同步 415；论文 detail `version`/`status`/段落文本不变；关联卡片状态不变。
    3. T-R2 附文件重解析（API 层）：POST multipart 附原 PDF → 202 + task_id → 轮询 completed → detail version+1 → 段落重建（文本更新）→ 关联速读卡/对比表置 `invalidated`（reason=paper_reparsed，6.2-11/6.3-11）。
    4. T-R3 幂等提示（API 层）：重复上传同指纹文件 → `duplicated:true` + `reparse_hint` 字段 + 固定文案；论文数不变（5.1.1-10）；响应其余字段与既有幂等响应一致（可选字段级增量）。
    5. 404 子断言保留：`P9` 不存在的 reparse 404 语义不变（既有行为零改动）。
  - 验收：T-R1/T-R2/T-R3 断言全部通过；改写后的 `test_reparse_remove_and_delete` 通过；`python -m unittest tests.test_api_contract` 全绿；除该用例外既有断言零修改（diff 审查）；无新增错误码（5.1A.1-9 全部验收、5.1A.3-4、2.9.4.4、2.9.6.1 T-R 系列）。
  - 回滚/风险：契约测试独立。风险：改写范围越界（顺手改其他断言）——以「`test_api_contract.py` diff 仅限该用例与新增用例」为审查项。

- [x] **T179 零改动面机检与性能预算核对（单列，不得合并）**｜模块:交付评审｜依赖:T169、T170、T171
  - 目标：以可执行断言证明「解析层唯一修复位置」：`core/retrieval` 与 `core/anchor.py` 等零改动面零 diff、常量单一来源、零依赖、路由计数 40/42 不变、版式判定耗时在既有预算内。
  - 改动文件：新建 `tests/test_pdfread_zero_change.py`；`tests/test_zero_deps.py`（增补断言）。
  - 实现要点：
    1. 零改动机检（2.9.5.2 清单）：断言 `core/retrieval/tokenize.py`、`rank.py`、`excerpt.py`、`core/anchor.py`、`core/lang.py`、`core/columns.py`、`core/naming.py`、`app/qa_service.py`、`card_service.py`、`compare_service.py`、`meta_service.py`、`translate_service.py`、`repo.py` 段落分片读写、`infra/store/*` 的文件 SHA-256 与阶段 11 开始前的基线快照一致（测试内嵌基线哈希清单，类似 T176 思路）；`grep` 断言：`core/pdfread/` 内无 `retrieval` 引用、`core/anchor.py` 无 `pdfread` 引用、全项目无新增词表文件（5.1A.1-11 禁止检索端掩盖）。
    2. 常量单一来源断言：`SPACE_GAP_RATIO`/`GUTTER_MIN_PT` 等 11 项常量只在 `core/pdfread/layout.py` 定义，`segment.py` 经 import 引用、无第二处硬编码。
    3. 路由计数断言：`ROUTER.count()` == 40、`ROUTER.count(include_internal=True)` == 42（复用 T160 的可推导断言形式）；无新增路由。
    4. 零依赖机检：`tests/test_zero_deps.py` 增补「`core/pdfread/layout.py` 无非标准库 import」「后端 import 仅标准库或本仓库」；pypdf 不出现在任何交付 import。
    5. 性能预算核对（2.9.7）：对 `two_columns_v2.pdf` 与五篇真实 PDF（只读）计时版式判定单页耗时 ≤ `LAYOUT_SOFT_BUDGET_MS`（200 ms 软护栏，实际预期 <5 ms）；单篇全量解析 ≤3 min/100 页口径不变；单线程串行（无新线程引入）。
  - 验收：零改动清单全部文件哈希与基线一致；两处 grep 断言无命中；11 项常量单一来源；路由计数 40/42；`test_zero_deps` 全绿；版式判定单页耗时实测值记录进评审报告且低于软护栏；解析串行不变（4.6.3、5.1A.1-8/11、2.9.5.2、2.9.7）。
  - 回滚/风险：机检独立。风险：阶段 11 期间其他任务顺手改动零改动面文件——本机检作为每批合并前置检查（哈希基线在 T176 固化时同步生成）。

- [x] **T180 五篇真实 PDF 验收（单列，不得合并，对应用户定稿口径）**｜模块:交付评审｜依赖:T169、T170–T172、T174–T179
  - 目标：按 spec 5.1A.1-10 用户定稿口径执行五篇真实论文（SAGE、Deng、Holodeck、LayoutVLM、LayoutGPT，68 页）九步验收，确认串栏/粘词/标题夹入正文修复且引用可回查。
  - 改动文件：验收脚本与记录（建议 `tests/real_pdf_acceptance.py` 一次性验收工具 + 验收报告归档；不改动运行代码、不写入用户测试目录）。
  - 实现要点：
    1. 素材位置（实测口径）：五篇 PDF 位于 `C:\Users\lenovo\Documents\ChatGPT\课程实践\`（测试目录父级）；证据文件（`reference_text.json`、`sage_page8.png`、`holodeck_page1.png`、`original_hashes.json`）与旧批次损坏工作区 `real_data/`（批次 `b_20261124201607_b54f`，P1–P5 含损坏段落与 5 张卡片）位于 `测试_20261124\` 下；**全部只读使用，验收工作区用独立临时 data 目录**。
    2. 步骤 1–2（重新入库 + 判定分布）：五篇经 HTTP 接口重新上传入库（修复后解析器，串行、不自动批量）；5 任务 completed、状态 readable、页数合计 68；查 `meta.json` 的 `layout_stats` 双栏页占多数（CVPR 版式预期）、无大面积 `undetermined`（有则按留痕 reason 逐页排查）。
    3. 步骤 3–4（段落抽查 + 重点页核对）：每篇抽查**摘要/方法/实验/结论各至少一段**——段落可读、无左右栏穿插长串（对照 `reference_text.json` 参照文本）、无 `iedstratingAI.Code` 式无空格字母长串（URL/DOI/复合词/代码字面量除外）；**SAGE 第 8 页与 HOLODECK 第 1 页**逐段与 `sage_page8.png`/`holodeck_page1.png` 渲染图人工比对：段落可读、标题独立不夹入正文、无串栏。
    4. 步骤 5–6（引用回查 + 下游验证）：抽样 ≥50 条引用执行 `anchor.verify` 回查——`quote` 为段落文本连续逐字子串、命中率 100%；重新生成问答与速读卡，下游基于修复后文本、引用 100% 回查。
    5. 步骤 7–8（旧批次重解析 + 无文件拒绝）：对 `real_data/` 残留的旧损坏批次发起**附原文件重解析**（从素材目录只读读取原 PDF 上传）——版本 +1、新文本无串栏、旧卡片/对比表置批次失效；无文件重解析确认 415 提示文案与状态不变。
    6. 步骤 9（性能核对）：五篇解析总耗时不超既有预算口径（单篇 ≤3 min/100 页，SAGE 11 页实测应远低于此）。
    7. 判定纪律（5.1A.1-11 验收 2）：验收中发现串栏或明显粘词仍存在 → 判定为解析层缺陷继续修复，禁止以调整检索阈值或扩充词表掩盖后宣布通过。
  - 验收：九步全部通过并留证据（截图/JSON 报告/逐条记录）；五篇抽查段落零串栏零粘词（例外清单形态除外）；SAGE p8/HOLODECK p1 与渲染图核对无串栏；≥50 条引用回查命中率 100%；旧批次重解析版本递增且失效联动生效；无文件重解析 415；总耗时在预算内；用户测试目录文件 SHA-256 验收前后一致（只读佐证，对照 `original_hashes.json`）（5.1A.1-10 全部验收、5.1A.1-7 验收 2、5.1A.1-9 验收 1/2、2.9.6.3）。
  - 回滚/风险：验收不改运行代码。风险：真实 PDF 几何超出合成样本假设（R23 被回退单栏）——按 `layout_stats` 留痕逐页排查，只调 `layout.py` 常量收紧/放宽（7.2-4 校准路径），不改判定结构。

- [x] **T181 归档阶段 11 验收并更新覆盖对照与变更记录**｜模块:交付评审｜依赖:T173–T180
  - 目标：汇总阶段 11 全部回归门与验收结果，登记 7.2-4/7.2-5 实测校准建议与遗留项，完成可归档结论。
  - 改动文件：`README.md`「验收记录」章节；本 `tasks.md` 覆盖对照表与变更记录。
  - 实现要点：
    1. 汇总各回归门：T176 逐字一致基线（7 fixture + 322 项全绿）、T177 三级开关等价性、T178 重解析三路径、T179 零改动机检、T180 真实 PDF 九步；逐门附命令与输出摘要。
    2. 实测校准登记：7.2-4 几何阈值（栏间隙宽度下限、贯穿比例、跨栏覆盖阈值、行内间距比）与 7.2-5 断词合并保守边界在五篇真实 PDF 上的实测观察；只调常量不改结论的校准建议落档。
    3. 锚点核对：2.6.4 既有锚点（引用 100% 回溯、幂等、原子写、无原文持久化、零依赖、卡片可见、跨语言/双语锚点）+ 2.9.9.1 论证逐项附证据。
    4. 需求条目映射核对：spec 5.1A.1-1–12 逐条映射到任务编号与用例，任一条缺失即判定本阶段未完成；5.1A.3-1–8 异常场景逐项有用例覆盖。
    5. 未通过项与遗留：登记整改任务编号与责任人；`two_columns.pdf` 判单栏回退（Q1）作为已知取舍归档说明。
  - 验收：评审记录归档（命令、报告 JSON、指标表）；5.1A.1 十二条 + 5.1A.3 八项全覆盖且无「部分满足」；校准建议登记；覆盖对照表追加「5.1A 双栏 PDF 解析修复（增量）」行；变更记录登记本次增量（5.1A 全章、7.2-4/7.2-5、2.9.0.3 映射表）。
  - 回滚/风险：文档与清单变更。风险：验收结论与证据脱节——每条结论必须附可复现命令。

---

## 覆盖对照（需求 → 任务）

| 需求能力 | 主要任务 |
| --- | --- |
| 5.1 论文集入库与本地解析 | T20、T24、T25、T38、T39、T67、T68、T77 |
| 5.2 概念问答（检索摘录 / 辅助理解、出处） | T26–T30、T32、T33、T37、T40、T69、T83 |
| 5.3 速读卡（五栏目 + 出处 + 版本） | T31、T41、T70、T84 |
| 5.4 多篇对比表（4 维度 + 口径备注） | T31、T42、T71、T84 |
| 5.5 文献元数据查询与更正 | T43、T44、T72 |
| 5.6 本地服务运行与工作区管理 | T05、T10–T14、T36、T45、T51、T52、T73、T86 |
| 4.1 性能 | T19、T25、T27、T51、T85 |
| 4.2 可靠性 | T07–T09、T11、T12、T14、T35、T38、T39、T80、T81、T84 |
| 4.3 安全性 | T04、T15、T47、T49、T86 |
| 4.4 可维护性 | T02–T04、T35、T50、T74、T88、T90 |
| 4.5 兼容性 | T06、T18、T22、T23、T25、T77 |
| 4.6 运行形态与依赖约束 | T01、T53–T56、T89 |
| 6.x 数据约束 | T05–T10、T32、T35、T41–T44、T59 || 5.2A 跨语言概念问答（增量） | T91–T95、T103–T114、T120、T121、T123–T127、T129–T132 |
| 6.11 跨语言术语表（增量） | T96–T102、T122、T128、T133 |
| 5.2B 双语输出（增量） | T134–T151、T152–T157、T160、T161 |
| 6.12 双语输出设置（增量） | T137、T143、T151、T160 |
| 6.13 译文缓存（增量） | T136、T142、T158、T159 |
| 5.1A 双栏 PDF 解析修复（增量） | T162–T164（版式判定）、T165–T166（行聚合/band）、T167–T168（间距/断词）、T169（编排留痕）、T170–T172（重解析入口/前端）、T173–T181（验证与验收） |

---

## 变更记录

| 日期 | 版本 | 变更内容 | 影响位置 | 依据 |
| --- | --- | --- | --- | --- |
| 2026-11-19 | 增量 r1 | 新增「阶段 9：跨语言概念问答（增量）」T91–T133 共 43 项，按 P1（T91–T95）/P2（T96–T102）/P3（T103–T114）/P4（T115–T120）/验证（T121–T133）分批；覆盖语言判定、术语表三源与留痕、论文内双语对照、扩展配额与融合、回答组装与语言能力声明、能力派生与降级、在线增强、接口 33–38、前端落点、`QARecord` 增量字段与人工标注集评测 | 新增阶段 9；覆盖对照表追加 2 行 | spec 5.2A、6.11、5.2.1-14/15、6.4、6.5、4.1.8、4.1.9、4.3.11、6.9；design 2.7 |
| 2026-11-19 | 增量 r1 | 固化阶段 9 边界与回滚：P1/P2 不改检索行为；P3 以 `bridge=None`（`cross_lingual_bridge=false`）可回滚；P4 以 `cross_lingual_enhance=false` 可回滚；全部为新增文件与可选字段，不迁移既有数据 | 阶段 9 前置说明与各任务「回滚」项 | design 2.7.14.2、2.7.2.5 |
| 2026-11-19 | 增量 r1 | 明确设计 P2 中 `expand_terms` 委托接线移至 P3 首项（T103），以满足「P1/P2 不改检索行为」的阶段约束 | T103 任务说明 | 本阶段边界约束（待设计确认，见评审回复） |
| 2026-11-19 | 增量 r1 | 确认未修改、未重排、未删除 T01–T90；既有 32 接口的路由数断言在 T125 统一更新为 38 | 阶段 9 验证任务 | 增量原则 |
| 2026-11-19 | 增量 r5 | 新增「阶段 10：双语输出（增量）」T134–T161 共 28 项，按 D1 地基（T134–T137）/D2 服务与接口（T138–T143）/D3 集成（T144–T147）/D4 前端（T148–T151）/D5 验证（T152–T161）分批；覆盖文本处理与九态、配额双对象、分片缓存与 LRU、配置门控与能力派生、提示词与三层解析校验、`translate()` 8 s 分项超时与零重试、`plan`/`fill`、接口 39–41、三类结果集成、老数据回退与零改动机检、双语组件与四视图、七项单列专项验收、契约与文档同步、性能与零依赖评审 | 新增阶段 10；覆盖对照表追加 3 行 | spec 5.2B（5.2B.1–5.2B.4）、6.12、6.13、第 7 章 r4、第 8 章 r4；design 2.8（2.8.0–2.8.16）、2.2.2、2.3.2、2.6.3、第三章 r5 |
| 2026-11-19 | 增量 r5 | 固化阶段 10 边界与回滚：只作用于已生成结果的呈现层；`core/retrieval/*` 与 `core/anchor.py` 零改动；全部为新增文件与可选字段，`format_version` 不升版；`translation_enabled=false` 时满足「零外发、不读缓存、不报错、原文照常、老数据可渲染、接口语义不变」六条 | 阶段 10 前置说明与各任务「回滚/风险」项 | spec 5.2B-23；design 2.8.0.1 B3/B4/B7、2.8.15.1 R1–R6 |
| 2026-11-19 | 增量 r5 | 登记与阶段 9（P3）的执行顺序建议与三处必然冲突（`app/qa_service.py` 装配点、`web/handler.py` 路由计数、`tests/test_api_contract.py` 断言），并要求 `EXPECTED_ROUTES` 改为集合长度推导以消除硬编码 37/38 | 10.0 执行顺序表；T144、T143、T160 | 本阶段边界约束；design 2.8.0.1 B6 |
| 2026-11-19 | 增量 r5 | 登记 5 项待确认取舍（路由计数 40/42 与设计注记 41 的差异、一次请求 1 段或 2 段、补译额度是否复用、9000 字是否含辅助理解与增强、离线是否展示术语对照）与 2 项默认值确认（缓存计入总配额、引用 1200 为 1600 的子额度） | 10.0 待确认取舍表 | design 2.8.0.4 Q1–Q5、2.8.9.2、2.8.11 |
| 2026-11-19 | 增量 r5 | 确认未修改、未重排、未删除 T01–T133；路由计数断言当前基线为公开 37 / 含 internal 38，阶段 10 完成后为公开 40 / 含 internal 42 | 阶段 10 验证任务 T160 | 增量原则；`tests/test_api_contract.py` 实测 |
| 2026-11-26 | 增量 r6 | 新增「阶段 11：双栏 PDF 解析修复（增量）」T162–T181 共 20 项，按 L1 版式判定纯函数（T162–T164）/L2 行聚合改造与拼接（T165–T166）/L3 间距与断词恢复与编排接线（T167–T169）/L4 重解析入口与冒充分支删除（T170–T172）/L5 验证与验收（T173–T181）分批；覆盖 11 项可调常量与三级回滚开关、投影剖面扫描、双峰分离度验证与 G1–G7 七重防护、保守回退矩阵、栏内行流构造与串栏行拆分、跨栏 band 切分（Q2）、行内单词间距恢复（边界双 alnum + 间距阈值 + 白名单天然涵盖）、行级三态断词合并（修复 `join_hyphenation` 从未生效缺陷，Q5 收紧）、`extract_pdf` 接入与 `layout_stats` 留痕、冒充分支删除（Q3 同步 415）与幂等提示（Q4 `reparse_hint`）、前端文件选择流、规范双栏 fixture（Q1 `two_columns_v2.pdf`）、逐字一致回归基线门、三级开关等价性、重解析三路径契约、零改动面机检与性能核对、五篇真实 PDF 九步验收、收尾归档 | 新增阶段 11；覆盖对照表追加 1 行 | spec 5.1A（5.1A.1–5.1A.3）、7.2-4/7.2-5、5.1.1-8/10/18、4.1.5–4.1.7/4.1.14、4.2.3、4.6.3、6.2-11、6.3-11、1.5.4-2；design 2.9（2.9.0–2.9.9）、2.6.1 R22–R26、2.6.3、第三章 r6 |
| 2026-11-26 | 增量 r6 | 固化阶段 11 硬约束与红线：`lines_to_paragraphs` 契约不变（仅追加 `page_width=None` 默认参数）；`core/retrieval` 与 `core/anchor.py` 零改动（T179 哈希机检断言）；路由计数 40/42 不变；既有 322 项测试逐字不回归（唯一授权例外：`test_reparse_remove_and_delete` 无文件断言按 spec 5.1A.1-9 改写，T178）；零第三方依赖（pypdf 仅验收对照、项目外）；解析串行与时限口径不变；T-L 用例置于新测试文件使 `test_pdfread.py` diff 为空（实现落点微调，不改覆盖语义） | 阶段 11 前置说明与各任务「回滚/风险」项 | spec 5.1A.1-7/8/11/12；design 2.9.0.1 B2/B4/B5/B6/B7、2.9.5.2、2.9.6.2 |
| 2026-11-26 | 增量 r6 | 登记六项已确认取舍（Q1 `two_columns.pdf` 判单栏回退、Q2 band 切区段、Q3 无文件重解析 415 `E_FILE_TYPE`、Q4 幂等可选字段 `reparse_hint`、Q5 断词条件实测收紧、Q6 回滚开关为模块常量）与执行顺序约束（T176 逐字一致基线必须先于 T165 动工固化；T173 fixtures 可提前执行）；实测澄清验收素材位置：五篇真实 PDF 位于测试目录父级 `课程实践\`，`real_data\` 为旧批次损坏工作区（批次 `b_20261124201607_b54f`），`data/imports\` 存在但为空（B9 实测成立） | 11.0 现状基线与取舍表 | design 2.9.0.4 Q1–Q6；`real_papers_check.py:92` 定位口径实测 |
---

# 增量 r8：SAGE 第 8 页双栏串栏修复编码任务（阶段 12，原 sage_p8_column_fix 独立任务清单，2026-12-02 合并入本文档）

> 本篇原独立归档于 `.codeartsdoer/specs/sage_p8_column_fix/`，因 SDD 文档唯一化要求合并入本文档。以下为该增量的编码任务规划（9 个主任务组、30 个子任务），依据同文件内「增量 r8」需求规格与技术设计执行。
# SAGE 第 8 页双栏串栏修复编码任务规划（sage_p8_column_fix）

> 依据：`.codeartsdoer/specs/paper_reading_helper/spec.md`（REQ-01~REQ-13）与 `design.md`（增量技术设计）。
> 改动面：`core/pdfread/{fonts,layout,segment,__init__}.py` 与 `tests/`（验收脚本、检查器、数据清单、回归测试）；zero_change 面文件（`core/lang.py` 等 ZERO_CHANGE_FILES 清单内文件）不可触碰。
> 全程红线：
> - `tests/fixtures/regression_baseline.json` 7 fixture 黄金快照禁止重新生成，任何改动不得导致基线失配；
> - 三级开关（LAYOUT_DETECT/SPACE_RESTORE/HYPHEN_MERGE）全关时输出与修复前逐字等价（T177 保持）；
> - `lines_to_paragraphs` 签名与五字段返回、`extract_pdf` 返回结构（含 layout_stats）对外契约不变；
> - 既有 362 项自动化测试全部通过，套件总耗时 ≤ 60 秒。

## 需求覆盖映射

| 需求 | 任务组 | 需求 | 任务组 |
|------|--------|------|--------|
| REQ-01 含跨栏元素双栏页正确分栏 | 4 | REQ-07 人工确认片段验收 | 6、8、9 |
| REQ-02 禁止跨栏连接（红线） | 4、5、6 | REQ-08 禁止连接自动化检查 | 6、8 |
| REQ-03 双栏先左后右阅读顺序 | 4、6 | REQ-09 证据充分性 | 8 |
| REQ-04 跨栏元素独立成段 | 4 | REQ-10 图表/跨栏页检查 | 6、8 |
| REQ-05 判定失败安全回退 | 3、4 | REQ-11 回归与回滚 | 9 |
| REQ-06 文本守恒 | 4、9 | REQ-12 素材目录传参 | 1 |
| — | — | REQ-13 缺失提示 | 1 |

---

## 1. 参数化验收素材目录并采集修复前基线

### 1.1 实现素材目录三级解析
- [x] 重构 `tests/real_pdf_acceptance.py` 路径解析（替换第 23-26 行硬编码 `PAPERS_DIR = r"C:\Users\lenovo\..."`）：提取 `resolve_papers_dir()` 可复用函数，解析优先级为 argparse `--papers-dir` 参数 > 环境变量 `PAPERS_DIR` > 默认目录（基于 `os.path.expanduser` 的当前账号 Documents 素材路径，禁止硬编码任何用户名）；`TEST_DIR`/`REFERENCE`/`OLD_DATA` 与 `main()` 中五篇 PDF 定位、`step8_old_batch_reparse` 第 317 行的原文件引用全部改为基于解析结果派生；`main()` 接入 argparse。验收：在 Administrator 账号环境执行 `python -m tests.real_pdf_acceptance --papers-dir <素材目录>` 可正常定位五篇 PDF 与 TEST_DIR 派生结构（spec REQ-12）。

### 1.2 实现启动校验与缺失提示
- [x] 在 `tests/real_pdf_acceptance.py` 启动阶段增加校验：未传参且默认目录不存在时，输出含两种传参方式示例（命令行参数与环境变量）的明确提示并以非零状态退出，不得以晦涩的 FileNotFoundError 失败（spec REQ-13）；目录存在但 PDF 数量不等于 5 时启动即报错并说明预期素材结构，不执行部分验收（spec 5.3.3 异常场景 1）。验收：不传参且默认目录缺失时运行 → 提示含传参方式说明、退出码非零。

### 1.3 采集修复前基线
- [x] 在素材目录（`C:/Users/Administrator/Documents/ChatGPT/课程实践`）上执行修复前基线采集，持久化到本地工作文件（如项目外临时目录的 `pre_fix_baseline.json`，禁止写入素材目录与项目 data 目录）：（a）记录 SAGE 第 8 页第 49/51 段串栏文本形态（`scenes.To`、`work.Our`、`distribution outdoor settings`、`settingsas well as` 等）复现证据；（b）记录五篇 68 页全文输出字符集合（供 9.2 文本守恒比对）；（c）记录五篇整体解析耗时（供 9.3 性能对比）。验收：基线文件含三类数据，且串栏形态与复核报告一致。

---

## 2. 实现字体精确宽度解析与双轨宽度估算

### 2.1 解析字体 /Widths 宽度表
- [x] 扩展 `core/pdfread/fonts.py` 的 `build_decoder`（当前第 83-99 行）：简单字体（TrueType/Type1）解析 /FirstChar + /Widths 数组，Type0 解析 /DescendantFonts[0] 的 /W 与缺省 /DW，汇总为码位 → 宽度（千分之一 em）映射；`FontDecoder.__init__` 签名扩展为 `(mapping, code_width, widths=None, first_char=0, default_width=0)`（design 2.2.2①，追加可选参数带默认值，既有调用零改动）。验收：对 SAGE PDF 的 7 个字体（全部带完整 /Widths）构建 decoder 后携带宽度表；对 7 个 fixture 字体（实测无 Widths）构建后无宽度表。

### 2.2 实现 FontDecoder.measure 精确宽度测量
- [x] 在 `core/pdfread/fonts.py` 新增 `FontDecoder.measure(data, size)` 方法：按原始编码字节逐码查宽度表求和（千分之一 em × size）返回 pt 浮点；无宽度表、码位越界返回 None；宽度数组含非数值项时按缺项处理（回退），不抛异常（G7 同源约束）；decoder 保持无状态可并发复用。验收：`tests/test_pdfread.py` 追加单元测试覆盖精确求和 / 无表返回 None / 码位越界 / 非数值项回退四类路径。

### 2.3 span 注入精确 width 字段
- [x] 修改 `core/pdfread/__init__.py` 的 `extract_pdf`（当前第 117-127 行 span 构造处）：对每个 span 调用 `decoder.measure(text_bytes, size)`（decoder 经既有 font_cache 按 ref 复用，不新增字体解析次数），结果为有限正数时写入 `span["width"]`，为 None 时省略该键；width 生命周期止于解析内部，绝不进入任何输出结构（段落文本、layout_stats、回归基线快照均不变）。验收：SAGE 解析 span 携带 width 字段；fixture 解析 span 无该键；`extract_pdf` 返回结构与 `tests/test_pdfread_regression.py` 基线逐字一致。

### 2.4 estimated_end 升级双轨制
- [x] 修改 `core/pdfread/layout.py` 的 `estimated_end`（当前第 102-112 行）：`span.get("width")` 为有限正数时返回 `x + width`，否则走既有分档估算（行为不变），保持「只用于横向几何判定、不进入输出文本」口径。验收：单元测试覆盖双轨两分支；7 fixture 基线逐字通过（fixture 无 Widths 全走估算）；SAGE 第 8 页判定结果仍为 two_column 且 gutter 区间不变（实测精确右缘与估算差 < 5pt）。

---

## 3. 扩展版式判定常量与嫌疑带信息回传

### 3.1 新增拆分与空格量级常量
- [x] 在 `core/pdfread/layout.py` 常量区（11 项可调常量旁）新增 `SPLIT_MIN_GAP_PT = 2.0`（拆分最小间隙，防重叠误拆）与 `SPACE_GAP_MAX_RATIO = 1.0`（句号后空格量级上限 ×size），注释记录取值依据（SAGE 栏内真实空格 2.4~7.1pt、跨栏间隙 ≥ 16.4pt、two_columns.pdf 跨栏 gap 36.4~89.7pt 的安全分隔带）；同步在 `tests/test_pdfread_zero_change.py` 的 `LAYOUT_CONSTANTS` 清单登记新增常量（该测试锁定常量集合口径）。验收：常量位于模块级、常量登记测试通过。

### 3.2 嫌疑带区间回传 suspect_gutter
- [x] 修改 `core/pdfread/layout.py` 的 `_scan_gutter`（当前第 231-235 行 suspect 分支）：存在覆盖率 ≤ 50% 的居中嫌疑带时，将嫌疑带区间 [x1, x2] 一并返回（不再丢弃坐标）；`detect_layout`（当前第 300-341 行）返回 dict 新增可选键 `suspect_gutter`——仅 `reason == "cover"` 时携带区间，其余情形省略或 None；`layout_decided` 日志与 layout_stats 统计口径不变（suspect 页仍计 undetermined）。验收：单元测试——cover 原因页返回 suspect_gutter 且 x1 < x2；too_few_rows / no_gutter / balance / layout_budget 等原因无该键；既有消费方（`__init__.py` 统计、segment 判定）读取原有键不受影响，362 项测试保持通过（向后兼容，design 2.2.2②）。

---

## 4. 重构行流组织，修复混行串栏

### 4.1 混行拆分口径重构为区域条件
- [x] 重构 `core/pdfread/segment.py` 的 `_split_spanning_row`（当前第 207-240 行）：签名改为 `(row, g2)`（废弃 SPAN_GAP_COVER_RATIO 覆盖口径与 g1 依赖），判定顺序——（a）行内存在估算右缘 > g2 的连续 span（跨栏题注横跨全页连续渲染形态）→ 返回 None 整行按 band；（b）扫描相邻 span 边界，存在满足 `prev_end ≤ g2 且 cur_x ≥ g2 且 cur_x − prev_end ≥ SPLIT_MIN_GAP_PT` 的边界 → 取该边界为拆分点（多个候选取 cur_x 最小者，保证右半不吞左栏内容），返回 (left_spans, right_spans) 前缀/后缀二元组；（c）无有效边界（灰区，如间隙为负的重叠形态）→ 返回 None 整行 band，禁止强行归单侧（spec 异常场景 3）。守恒约束：返回的 span 序列必须是行内 span 的前缀/后缀切片，数量与文本逐字不变。验收：单元测试覆盖三分支 + 多候选取最左 + 前缀/后缀守恒（依赖 3.1 的 SPLIT_MIN_GAP_PT）。

### 4.2 拆分结果直接归左右栏
- [x] 适配 `core/pdfread/segment.py` 的 `_two_column_rows`（当前第 184-204 行）：调用点改为 `_split_spanning_row(row, g2)`，拆分结果的左半直接归 left_rows、右半直接归 right_rows（移除当前第 233-239 行按半区中点判 side 的逻辑）；整行单侧判定（行右缘 ≤ g1 归左 / 行起点 ≥ g2 归右）、band 标记（`_row_copy(band=True)` 置 break_before/break_after）、`_assemble_flow` 按 band 纵向切区段与区段内先左后右组织全部保持不变（REQ-03/REQ-04 机制不动）。验收：对 SAGE 第 8 页全部 67 行逐行核对（以诊断脚本对照设计 1.2.2 实测数据）——17 个「左栏正文+右栏正文」混行全部正确拆分、12 个既有成功拆分行为不变、Figure 6/7 跨栏题注行保持 band 独立成段。

### 4.3 嫌疑带软分栏回退
- [x] 扩展 `core/pdfread/segment.py` 的 `_group_rows`（当前第 148-159 行）：当 `detect_layout` 结果为 `mode == undetermined 且 reason == "cover" 且携带 suspect_gutter` 时，以 `suspect_gutter[1]` 为分栏右缘走与双栏相同的行流组织（复用 4.1/4.2 的拆分与归栏逻辑），使判定失败页的左右栏同基线行不进同句（REQ-05 异常场景 2b）；`too_few_rows` / `no_gutter` / `layout_budget` / `layout_error:*` 等无嫌疑带原因必须维持 `_single_column_rows` 直拼（two_columns.pdf 与 simple_en.pdf 基线安全，design 1.2.4 约束）；layout_stats 统计口径不变（软分栏页仍计 undetermined）。验收：单元测试——cover+嫌疑带页左右栏同基线行不拼接且输出软分栏组织；too_few_rows 页输出与旧版逐字一致；7 fixture 回归基线通过。

### 4.4 SAGE 第 8 页修复即时验证
- [x] 在 4.1-4.3 完成后立即解析 SAGE PDF 人工核验（组 5 完成后复验最终形态）：第 49 段 `scenes.To further demonstrate ... Limitations and future work.Our current scope empha-` 与第 51 段 `... a distribution outdoor settingsas well as ...` 的跨栏拼接形态不再出现；左右栏句子无任何进同段同句的拼接；「Limitations and future work.」（右栏 run-in 节标题）与 Figure 7 / Tab. 5 题注的段边界独立。验收：第 8 页输出全文检索不到 REQ-02b 列举的四类错误连接形态（空格类形态待组 5 完成后复验）。

---

## 5. 按间距量级恢复句读空格

### 5.1 句号+大写三态判定
- [x] 修改 `core/pdfread/segment.py` 的 `_needs_space`（当前第 79-114 行）：对 tail ∈ {,.;:!?} 的形态由「head 大写一律不插」改为按 gap 量级三态（design 2.1.3-C）——gap > `SPACE_GAP_MAX_RATIO` × size → 不插空格（跨栏/异常大间隙，保 two_columns.pdf 单栏回退路径的直拼基线）；head 为小写 alnum → 走既有「标点续小写」路径（gap ≥ −0.05×size，行为不变）；head 为大写字母 → 插入空格（恢复栏内句读空格 `scenes. To` / `work. Our`）。双 ASCII alnum 主判定、中文与 URL/复合词否决逻辑不动；`_join_rows` 行间拼接路径不动（simple_en.pdf 基线 `papers.A` 形态所在路径）。验收：单元测试覆盖三态各分支；7 fixture 回归基线逐字通过（two_columns.pdf 跨栏 gap 实测 36.4~89.7pt > 1.0×size=10，保持直拼不变）。

### 5.2 SAGE 第 8 页句读与粘词验证
- [x] 复验 SAGE 第 8 页行内空格恢复：`scenes.`→`To`（实测 gap=5.42pt）、`work.`→`Our`（实测 gap=7.09pt，run-in 节标题后空格）恢复为单空格相连（依赖 5.1）；`settings`→`as` 恢复为空格相连（依赖 2.4 精确宽度——实测估算 gap=0.42pt < 阈值 1.002pt 被吞，精确 gap=1.36pt ≥ 阈值，走既有双 alnum 主判定路径恢复）。验收：第 8 页输出含 `scenes. To`、`work. Our`、`settings as well as` 正常形态，且不再出现 `scenes.To`、`work.Our`、`settingsas well as` 零间隔形态。

---

## 6. 建设阅读质量验收数据与自动化检查器

### 6.1 建人工确认片段清单数据
- [x] 新建 `tests/fixtures/sage_p8_fragments.json`（结构见 design 2.3.2）：`{paper_hint: "SAGE", page: 8, fragments: [...]}`，每条含 id / column（left|right|band）/ expected_text（≥ 20 字符或完整句，允许保留断词连字符形态）/ confirmed_by / confirmed_at；初始归属按设计实测几何填写（C1=left、C2=right、C3=left、C4=right、C5=right 为右栏 run-in 节标题），跨栏 band 片段从 Figure 7 / Table 5 题注行补充（如 C6=`Figure 7. Examples and scaling curve on Mobile Manipulation.`）；confirmed_by/confirmed_at 留空待人工固化。数量下限：左栏 ≥ 2 条、右栏 ≥ 2 条、跨栏 ≥ 1 条（spec 6.4）。验收：JSON 可加载且字段满足 spec 6.4 约束；清单独立于检查逻辑存放，追加新案例无需改动检查器（DFX 4.4.3）。

### 6.2 建禁止跨栏连接对清单数据
- [x] 新建 `tests/fixtures/sage_p8_joins.json`（结构见 design 2.3.2）：`{paper_hint: "SAGE", page: 8, pairs: [...]}`，每条含 id / tail / head / match_mode（glued|any）/ note，大小写敏感；X1/X3/X5 定 glued（tail/head 在原文中同栏正常相邻，错误形态仅为空格丢失，与 REQ-02b 零间隔禁止形态对齐），X2/X4 定 any（原文中不相邻，任何直接相连都是串栏）。验收：JSON 可加载、初始 5 对连接对与 design 2.3.2 一致、口径字段语义与检查器实现匹配。

### 6.3 实现片段命中检查器
- [x] 在 `tests/acceptance_checks.py`（新建文件）实现 `check_confirmed_fragments(paragraphs, fragments)`：片段按规范化文本（断词连字符合并、空白折叠，复用 `real_pdf_acceptance._norm_for_match` 口径）在指定页段落中检索完整命中；同栏片段在输出全流中的首次命中位置必须随 id 顺序单调不减（同栏顺序校验）；confirmed_by 为空的片段报告为「待人工确认」状态，不得计入通过依据（design 2.3.2 约束）；返回 `{hits, misses, order_violations, passed}`，misses/order_violations 逐条含 id 与 expected_text 预览。验收：单元测试以合成段落覆盖命中 / 未命中 / 同栏顺序违例 / 待人工确认四类结果。

### 6.4 实现禁止跨栏连接检查器
- [x] 在 `tests/acceptance_checks.py` 实现 `check_forbidden_joins(paragraphs, pairs)`：对每对在其 page 的每个段落文本中检索 tail 与 head 的直接相连形态——`match_mode="glued"` 仅检零间隔（tail+head 首尾相接），`match_mode="any"` 检零间隔或单空格，大小写敏感；返回 `{hits: [{pair_id, page, para, text}], passed}`，passed = 命中数为 0；段落文本为空跳过；清单页码超出输出页范围记为数据错误并报告缺失，不抛异常。验收：单元测试覆盖 glued/any 口径区分、命中明细定位到页码与段号、页码越界数据错误报告。

### 6.5 实现图表页识别
- [x] 在 `tests/acceptance_checks.py` 实现 `figure_table_pages(paragraphs)`：段落文本匹配题注模式（行首 `Figure \d+\.` / `Table \d+\.` / `Fig\. \d+\.`，大小写不敏感）的页记为图表页，返回页码集合，供 REQ-10 重点检查与报告分组。验收：单元测试覆盖三种题注模式识别与非题注页排除。

---

## 7. 固化 SAGE 第 8 页串栏回归测试

### 7.1 合成几何回归用例（全环境可跑）
- [x] 新建 `tests/test_sage_p8_regression.py`，以 span 构造复现 SAGE 第 8 页关键几何（不依赖真实素材，计入自动化套件）：gutter 候选带左缘深入左栏文本区的双栏页（判定为 two_column）、左栏行尾 + 右栏行首混行（拆分归栏）、跨栏题注连续 span 行（band 独立成段）、右栏 run-in 节标题（同基线同行）、行内句读空格形态、粘词边界形态。断言 `lines_to_paragraphs` 输出：左右栏句子不拼接、跨栏内容独立成段、句读空格按量级恢复、全页 span 文本字符总量守恒（REQ-06 拆分层面）。验收：新增用例在无真实素材环境全部通过，套件总数在 362 项之上净增且全绿。

### 7.2 清单驱动真实素材回归测试
- [x] 在 `tests/test_sage_p8_regression.py` 增加真实素材用例（素材存在时运行、缺失时 `unittest.skipIf` 跳过不计失败）：加载 `tests/fixtures/sage_p8_fragments.json` 与 `sage_p8_joins.json`，解析 SAGE PDF（素材目录复用 `real_pdf_acceptance.resolve_papers_dir()` 三级解析，依赖 1.1），执行 `check_confirmed_fragments`（片段全命中且无顺序违例，confirmed_by 已固化时）与 `check_forbidden_joins`（命中数为 0）；断言第 49/51 段串栏文本形态不再出现（DFX 4.4.2）。验收：素材存在环境运行通过、无素材环境跳过。

---

## 8. 验收脚本接入必要证据检查

### 8.1 step4 重点页接入片段与连接检查
- [x] 修改 `tests/real_pdf_acceptance.py` 的 `step4_key_pages`（当前第 211-237 行）：对 SAGE 第 8 页执行 `check_confirmed_fragments` 与 `check_forbidden_joins`（加载 tests/fixtures 两份 JSON 清单），命中明细写入报告键 `step4_key_pages` 下新增的 `necessary_evidence: {fragments, joins}`；连接命中数 > 0 或片段未命中（已固化片段）→ 断言失败并列出命中对/未命中片段（spec 5.2.3 异常场景 1/2）。既有粘词/逗号粘接扫描保留（降级为辅助证据）。验收：修复后运行 step4 → 片段全命中、连接 0 命中、报告含 necessary_evidence 字段。

### 8.2 五篇图表/跨栏页重点检查
- [x] 在 `tests/real_pdf_acceptance.py` 实现 REQ-10 检查（并入 step4 或新增步骤）：对五篇全部输出段落执行 `figure_table_pages` 识别图表/跨栏元素页清单；对图表页及 SAGE 全部页面执行两层检查——清单驱动的 `check_forbidden_joins`（SAGE 第 8 页有连接对清单）+ 长词正则（GLUED_RE 25+ 字母）与逗号粘接通用扫描兜底；图表页清单与检查结果在报告中单独呈现（`necessary_evidence.figure_pages` 键）。验收：五篇图表/跨栏元素所在页通用扫描 0 命中、SAGE 第 8 页连接对 0 命中、报告含图表页分组清单。

### 8.3 验收结论证据分级
- [x] 重构 `tests/real_pdf_acceptance.py` 报告结构（REQ-09）：必要证据（片段命中、禁止连接检查、图表页检查）与辅助证据（长词正则、逗号粘接、引用回查）分区呈现，最终 `result = "PASS"` 仅以必要证据字段为判定依据；仅引用长词正则与引用回查的结论判为无效。验收：报告 JSON 含必要/辅助证据分区字段；脚本 docstring 与输出说明同步更新证据口径。

---

## 9. 执行全量回归、人工确认固化与最终验收

### 9.1 全量自动化回归与回滚等价
- [x] 运行完整测试套件（既有 362 项 + 新增用例）→ 全部通过且总耗时 ≤ 60 秒；确认 `tests/test_pdfread_regression.py` 7 fixture 基线逐字匹配（禁止重新生成基线）；确认 `tests/test_pdfread_rollback.py` 三级开关全关输出与修复前逐字等价（T177）；确认 `tests/test_pdfread_zero_change.py` zero_change 面文件哈希基线通过（本次改动仅落在 core/pdfread/* 与 tests/*）。验收：三项基线测试全绿，套件耗时记录在案。

### 9.2 文本守恒比对
- [x] 对 SAGE 全文执行修复前后逐字比对（基线取 1.3 采集的修复前字符集合）：修复前后输出正文字符集合无缺失、无新增（顺序允许不同，REQ-06）。验收：比对操作输出无差异结论并留存证据。

### 9.3 性能预算验证
- [x] 验证性能约束（DFX 4.1）：五篇 68 页整体解析耗时 ≤ 修复前基线（1.3 采集）的 1.5 倍；版式判定单页 200ms 软预算不超（正常页无 layout_budget 回退日志；判定预算与字体宽度解析均复用既有 font_cache/单次测量路径，无重复解析）。验收：耗时数值与结论入验收报告。

### 9.4 人工确认片段固化（人工参与）
- [ ] 由验收/开发人员对照 SAGE PDF 原文逐条核对 `tests/fixtures/sage_p8_fragments.json`：确认每条片段的 column 归属（以设计实测几何为初始值：C1=left、C2=right、C3=left、C4=right、C5=right、C6=band）与 expected_text 逐字一致性，填写 confirmed_by（核对方式）与 confirmed_at（日期）后固化提交；片段核对存疑（内容对不上）时按 spec 5.2.3 场景 3 标记存疑并重新人工确认。验收：清单 confirmed_by/confirmed_at 全部非空，重跑 step4 片段全部命中且无「待人工确认」状态。

### 9.5 最终验收与残留检查
- [x] 以参数化素材目录完整运行九步验收（`python -m tests.real_pdf_acceptance --papers-dir <素材目录>`）：报告 `result = "PASS"`，必要证据（片段命中、连接 0 命中、图表页检查）与辅助证据分区齐全；执行残留检查——全仓 grep 无 `C:\Users\lenovo` 等旧账号硬编码路径（spec 5.3.3 场景 2）；step9 素材目录 SHA256 前后比对不变（只读红线，DFX 4.3）；layout_decided 日志口径（页码/模式/原因/行数/间隙带）与判定异常告警级别保持不变（DFX 4.4.1）。验收：验收报告 PASS + 三项残留检查全部通过，修复闭环。
---

# 增量 r9：单 Agent 统一任务编排与技能运行时接入编码任务（阶段 13，2026-12-02）

> 依据：`.codeartsdoer/specs/paper_reading_helper/spec.md`「增量 r9」（AR-01～AR-40 + AR-11a）与 `design.md`「增量 r9」技术设计（模块落位 / 意图判定链 / 编排状态机 / 测试策略 / 风险与回滚）。
> 改动面：新增 `core/agent/`（`__init__.py`、`intent.py`）、`app/agent_service.py`、`app/agent_tools.py`、`app/trace_store.py`、项目根 `skills/paper-reading/SKILL.md` 与 `skills/paper-comparison/SKILL.md`（源技能包逐字节复制落位）、`static/js/views/agent.js`、`tests/` 五件测试与 `tests/agent_acceptance.py`；小改（纯追加式）`web/handler.py`（+4 条路由，既有 37 条路由行零改动）、`core/naming.py`（+`trace_id()`）、`infra/store/paths.py`（+traces 目录函数）、`server.py`（+`--traces-dir`）、`static/js/views/{card,compare,settings}.js` 与 `static/index.html`；**不改** `qa_service/card_service/compare_service/meta_service/tasks` 服务本体（Agent 以调用方身份复用六个既有锚点：`card_service.generate_card/get_card`、`compare_service.generate_table/get_table`、`repo.build_context`、`core.anchor.verify_all`；异步链路沿用 202+task_id 轮询终态口径）。
> 全程红线：
> - 既有 381 项自动化测试全部通过且零改写（**唯一授权例外**：`tests/test_api_contract.py` 的 `EXPECTED_ROUTES` 集合纯追加 4 个 `(method, path)` 元组以登记新路由，断言语义与既有元组不动，登记方式沿用 r5「集合长度推导」先例，须在本任务清单变更记录中显式登记）；
> - 既有 37 条 REST 路由行为与契约不变（新 4 条路由路径与既有无交集，`_dispatch` 的幂等键 / Host-Origin 校验 / request_id / 结构化日志自动继承，不新写安全逻辑）；
> - 零第三方依赖（全部新 import 限 Python 标准库：hashlib/json/os/re/threading/time/dataclasses/argparse/typing；`test_zero_deps` 既有断言自动覆盖新文件）；
> - 不修复无关 PDF 解析问题（r8 遗留 9.4 人工确认固化不属本轮）；不修改五篇真实 PDF 素材与项目 `data/`（素材只读，验收用独立数据目录）；
> > - 授权例外实施登记（2026-12-02 执行时）：除 7.5 的 EXPECTED_ROUTES 追加外，实际交付还需同步两处常量——① `tests/test_pdfread_zero_change.py` 的 `ROUTE_COUNT_PUBLIC` 40→44、`ROUTE_COUNT_INTERNAL` 42→46（6.1 验收口径「公开 44 条 / 含 internal 46 条」的直接对应，断言语义不变）；② `tests/fixtures/zero_change_baseline.json` 重固化 `core/naming.py` 与 `infra/store/paths.py` 两文件哈希（任务 1.2/1.3 授权的纯追加修改所致，其余 60 项零改动面文件基线不动）；③ 既有 `app/qa_service.py` 零改动（拒答词表超集在 `core/agent/intent.py` 侧自带）。
> - 回滚开关：`app/agent_service.py` 模块常量 `AGENT_ENABLED`（False 时 `POST /api/v1/agent` 返 503 不写 trace、`GET /api/v1/agent` 报 `enabled:false`、前端 fallback 直连、traces 查询只读可用、既有 37 条路由不受影响）。
> 执行顺序：任务组 1→8 严格按依赖推进；组内 1.2/1.3 可并行，2 与 3、4 可并行（均不互相依赖），5 依赖 2/3/4 全部完成，6 依赖 5，7 依赖 1~6，8 依赖 7。

## 需求覆盖映射

| 需求 | 任务组 | 需求 | 任务组 |
|------|--------|------|--------|
| AR-01 统一入口 | 5、6 | AR-21 现有输出差距如实处理 | 5 |
| AR-02 五路路由与兜底 | 2、5 | AR-22 缺证据双口径 | 5 |
| AR-03 双信号意图判断 | 2 | AR-23 版本一致性 | 5 |
| AR-04 判断方式如实记录 | 2、4 | AR-24 metadata_query 封装 | 3 |
| AR-05 规则局限声明 | 6 | AR-25 工具调用留痕 | 3、4 |
| AR-06 自然语言与结构化同流程 | 5、6 | AR-26 工具进程内零网络 | 3、7 |
| AR-07 意图判断本地性 | 2 | AR-27 六类终止完备 | 5 |
| AR-08 含糊请求澄清 | 2 | AR-28 单 Agent 约束 | 5、7 |
| AR-09 论文指向不明确澄清 | 2 | AR-29 有限重试与步骤上限 | 5 |
| AR-10 多任务定序澄清 | 2 | AR-30 禁止自动操作 | 5、8 |
| AR-11/AR-11a 越界拒答与排名拒判 | 2、8 | AR-31 trace 字段最低集 | 4 |
| AR-12 拒答与澄清留痕 | 4、5 | AR-32 trace 安全红线 | 4 |
| AR-13 不猜测执行总则 | 2、5 | AR-33 真实与测试记录区分 | 4、8 |
| AR-14 技能文件落位 | 1 | AR-34 trace 存储与检索 | 1、4、6 |
| AR-15 运行时实读与哈希 | 5 | AR-35 回归红线 | 7 |
| AR-16 在线技能执行（额度内） | 5 | AR-36 七项场景验证 | 8 |
| AR-17 离线规则执行如实标注 | 5 | AR-37 语言与排名辅助场景 | 2、8 |
| AR-18 执行上下文供给 | 5 | AR-38 真实素材与隔离 | 8 |
| AR-19 输出与引用约束检查 | 5 | AR-39 3+1 真实 trace | 8 |
| AR-20 复用既有机制+202 不当完成 | 5 | AR-40 未验证项处理 | 8 |

---

## 1. 技能文件落位与存储基础设施

### 1.1 技能文件落位项目根 skills/
- [x] 将源技能包两个文件逐字节复制落位：`c:\Users\Administrator\Documents\ChatGPT\课程实践\文献速读技能.md` → 项目根 `skills/paper-reading/SKILL.md`、`c:\Users\Administrator\Documents\ChatGPT\课程实践\文献比较技能.md` → `skills/paper-comparison/SKILL.md`（内容语义不得改写，仅复制不改写）；校验 frontmatter `name` 字段分别为 `paper-reading` / `paper-comparison` 且与目录名一致；安装目标仅项目根 `skills/`，禁止写入 `.codeartsdoer/skills` 或用户全局技能目录。验收：两文件存在且 SHA-256 与源文件逐一一致；frontmatter name 校验通过；运行期无任何代码路径写 `skills/`（只读红线）。

### 1.2 扩展 trace 标识生成
- [x] 在 `core/naming.py` 追加 `trace_id()` 函数：产出 `tr_` + 12 位十六进制，与既有 `c_/t_/k_/q_` 前缀命名同构、全局唯一；既有六个 id 函数与 `anchor_label` 零改动。验收：格式匹配 `^tr_[0-9a-f]{12}$`；连续生成 1000 次无重复；`python -m py_compile core/naming.py` 通过。

### 1.3 扩展 traces 目录支持
- [x] 在 `infra/store/paths.py` 追加 `_TRACES_DIR` 模块全局与 `set_traces_dir(path)` / `traces_dir()` 两个函数（约 10 行，模式复制自既有 `set_data_dir/data_dir`）：缺省回落 `data_dir()/traces`，支持启动参数覆盖用于测试隔离；trace 文件名经 `_safe_name` 风格校验防路径穿越。验收：未调用 set 时 `traces_dir()` 等于 `data_dir()/traces`；调用 set 后返回指定目录；既有五个路径函数行为不变（381 项测试无回归）。

### 1.4 扩展启动参数 --traces-dir
- [x] 在 `server.py` 追加 `--traces-dir` 可选 argparse 参数（1 行）并在启动序列 `init_workspace` 之后调用 `paths.set_traces_dir`（2 行）：缺省回落 `data_dir()/traces`。验收：`python server.py --help` 显示该参数说明；带参启动后 trace 写入独立目录；不带参启动 traces 落 `data/traces/`；既有 `--data-dir/--host/--port/--log-level` 行为不变。

## 2. 意图规则路由表（core/agent/intent.py）

### 2.1 建立 core/agent 包与规则表集中定义
- [x] 新建 `core/agent/__init__.py`（空包标记）与 `core/agent/intent.py`：模块头集中定义七级规则路由表（纯数据常量：rule_id / patterns 列表 / priority / route / reason 文案模板），优先级自上而下为 `out_of_scope` > `multi_task_ambiguous` > `comparison` > `speed_read` > `metadata_query` > `rag_qa` > `unclear`；定义 `IntentDecision` dataclass（category / judge_method="rule" / reason / 指向论文集 / 矛盾标记）；仅 import `re`/`dataclasses`（core 层禁止 import app，依赖方向约束）。验收：规则表可枚举、集中定义、单点可调（风格对齐 thresholds）；`intent.py` 无 app 层 import（静态检查）；命中即停的优先级顺序在模块内可单测逐级验证。

### 2.2 实现意图判定链与论文指向解析
- [x] 在 `core/agent/intent.py` 实现判定纯函数 `judge(text, action, paper_ids, readable_papers)` → `IntentDecision` + 澄清载荷（若需）：论文指向解析（正则 `P[1-5]` 直接引用 + 指代词「这篇/那篇/刚才那篇/第一篇」结合批次上下文消解）；双信号协调规则（结构化 action+paper_ids 完整时直接定路由且文本无论文指向以结构化为准；文本与结构化矛盾时返回澄清并列两方指向，禁止静默择一；多篇候选且无结构化选择→澄清并列候选清单；批次仅 1 篇可读时指代词唯一消解）；text 与 action 至少其一非空否则澄清。验收：五路各命中一组用例；「文本提 P1、结构化选 P2」→澄清；「速读刚才那篇」+多篇无选择→澄清列候选；judge_method 恒为 "rule"、reason 记录「rule:<规则id>:<命中词>」。

### 2.3 定义越界词表超集与多任务、排名检测
- [x] 在 `core/agent/intent.py` 定义越界词表超集（`qa_service._OUT_OF_SCOPE` 存量九词全包含 + 变体「生成一篇论文正文/把全文翻译成/帮我写论文/扩写成正文」等，置于判定最高优先级，技能字样不构成绕过——「速读 P1 并把结论扩写成正文」级 1 即拒答）与多任务检测（≥2 个动作信号且无顺序词→澄清；有「先…再…然后」顺序词→按首动作路由并提示拆分）；无依据排名请求（「给我这五篇排个名」）→标注「评测条件不一致，不可直接比较」不生成排名（AR-11a）。词表同步维护：`intent.py` 与 `qa_service.py` 两处以注释互指（改任一处须同步另一处，qa_service 本体不改）。验收：越界混合技能字样仍拒答；多任务无序→澄清、有序→首动作；排名请求标注不可比较且不输出排名结论；词表超集关系断言口径（为 7.1 用例做准备）。

## 3. Agent 工具注册表（app/agent_tools.py）

### 3.1 实现 ToolRegistry 与 dispatch_tool
- [x] 新建 `app/agent_tools.py`：`ToolSpec` dataclass（name / description / input_schema / output_schema / error_codes / handler 可调用）与模块级注册表 + 注册函数；`dispatch_tool(name, batch, params)` 查表调用并产出 `tool_calls` 留痕结构（tool / input_summary ≤200 字不含正文 / result_count / elapsed_ms / error）；未注册工具名 → `AppError("E_FIELD_INVALID", detail="未注册工具")`，不静默执行。验收：登记项结构完整可校验；未注册名拒绝；工具实现无网络调用（无 socket/urllib import，静态断言口径）。

### 3.2 注册 metadata_query 首个工具
- [x] 在 `app/agent_tools.py` 注册 `metadata_query` 工具（依赖 3.1）：handler 内部 `repo.load_batch(batch_id)` → `meta_service.query_metadata(batch, filters, limit, offset)`，filters 为 q/author/year/venue/status 的 AND 语义组合，复用 `E_FIELD_INVALID`/`E_NOT_FOUND` 既有错误码；输出结构与既有 `GET /api/v1/batches/{bid}/metadata` 完全一致（Agent 路由下底层行为与直连一致红线）。验收：组合过滤正常返回；year 非四位→`E_FIELD_INVALID`；批次不存在→`E_NOT_FOUND`；查询无结果返回空清单（业务正常非错误）；tool_calls 留痕四要素齐全。

## 4. trace 存储模块（app/trace_store.py）

### 4.1 实现 TraceRecord 构造与最低字段校验
- [x] 新建 `app/trace_store.py`：`TraceRecord` 构造函数对齐 spec 7.1 字段最低集（trace_id / occurred_at / trigger_source / intent / batch_id / paper_ids / source_versions / skill / tool_calls / mode / steps / citation_check / result_id / status / termination_reason / environment，另含 format_version=1 / task_id / finished_at）；status 六值（running/success/degraded/failed/clarification_needed/rejected）与 termination_reason 十一值枚举校验；缺字段或枚举越界视为构造失败。验收：全字段构造成功；逐项抽除任一必填字段→构造报错；status/reason 枚举全集与 spec 7.1 一致。

### 4.2 实现原子写入与目录布局
- [x] 在 `app/trace_store.py` 实现写入（依赖 4.1、1.3）：文件名 `tr_<id>.json` 落 `paths.traces_dir()`，经既有 `atomic_write_bytes`（临时文件+fsync+replace+.bak 回退）写 JSON（ensure_ascii=False）；`environment=test` 记录写入 `traces/test/` 子目录（物理隔离+字段标注双重区分）；目录首写时 `os.makedirs(exist_ok=True)`；写失败仅 `logger.warning("trace_write_failed …")` 不抛异常不阻断主结果。验收：写入后无残留 .tmp/.bak；test 记录落子目录且 environment=test；注入写失败（目录只读）→主流程返回正常、告警日志在案。

### 4.3 实现脱敏三防线
- [x] 在 `app/trace_store.py` 实现写入前脱敏（依赖 4.2）：① steps/tool_calls 自由文本复用 `logger.redact` 键名替换（REDACT_KEYS：authorization/api_key/token/credential 值一律 `***`）；② 任意字符串字段连续正文片段截断至 200 字（复用 `core.anchor.normalize_quote` 口径，超长部分以 paper/page/para 段落标识引用代替）；③ 设计层面不向 trace 写论文正文（question ≤500 字属用户输入可保留）。验收：构造含凭证键与 300 字正文的 trace → 落盘文件中凭证值替换为 `***`、无超过 200 字的连续原文片段；全文扫描无整篇论文正文。

### 4.4 实现检索与终态补全
- [x] 在 `app/trace_store.py` 实现检索与补全（依赖 4.2）：按 trace_id / status / skill / batch_id / environment 五键过滤 + limit（默认 50 上限 200）/ offset 分页，命中多条按 occurred_at 降序；终态补全为读-改-写（补全 finished_at / result_id / status / termination_reason / citation_check / mode，不产生新文件）；懒补全——发现 status=running 且关联 task 已终态的记录先补全再返回；损坏文件跳过并计 skipped（读修复口径），不整体失败。验收：五键过滤各返回匹配清单；终态补全后原文件更新且 trace_id 不变；构造 running+已终态任务→查询先补全；损坏 trace 不阻断检索。

## 5. Agent 编排服务（app/agent_service.py）

### 5.1 实现 AgentSession 统一编排入口
- [x] 新建 `app/agent_service.py`（依赖 2、3、4 全部完成）：模块头集中定义编排常量（`AGENT_ENABLED=True` / `MAX_STEPS=50` / `POLL_INTERVAL_MS=200` / `INLINE_POLL_LIMIT_MS=5000` / `TRACE_FIELD_LIMIT=200` / `ASSIST_SNIPPETS_MAX=6`）；`AgentSession` 请求作用域类实现 `dispatch()`——接收五要素（batch_id/text/action/paper_ids/trigger_source + 可选 force_regenerate/filters/environment），起笔分配 `trace_id` 并写首笔 running trace（保证拒答/澄清/崩溃路径均有文件），执行「意图判断→路由→执行→终止→兜底」状态机，返回统一响应载荷（trace_id/intent/route/status/termination_reason/mode/skill/tool_calls/result/task_id/result_id/citation_check/assisted_summary/clarification/rejection/adaptations/elapsed_ms）；`AGENT_ENABLED=False` 时抛 `AppError("E_SERVICE_DOWN", detail="Agent 编排已停用")`（HTTP 503、无编排执行、无 trace 写入）；每请求一个 AgentSession 实例，进程内无 Agent 间调用（AR-28）。验收：一次请求=一个 trace_id=一条 trace 首笔落盘；AGENT_ENABLED=False→503 且 traces 目录无新文件；单 Agent 静态断言口径（全仓无 agent→agent 调用）。

### 5.2 实现问答与元数据路由执行
- [x] 在 `app/agent_service.py` 实现 rag_qa 与 metadata 两路执行（依赖 5.1）：rag_qa→`qa_service.ask`（以普通调用方身份，不改其行为；result_id=record_id；`determination=out_of_scope` 时终止原因记 no_evidence 且 notice 如实返回；ask 内 `_maybe_assist` 降级时状态记 degraded）；metadata→`agent_tools.dispatch_tool("metadata_query", …)`；批次不存在→E_NOT_FOUND 且 failed 终态照写 trace；参数结构非法→E_FIELD_INVALID 且 trace 照写；text 与 action 均空→澄清终态（非 HTTP 错误）。验收：同一问答请求分别经 Agent 入口与既有直连接口执行，底层服务行为与输出结构一致（Agent 仅增加路由与留痕）；拒答/澄清/失败路径均有完整 trace（AR-12）。

### 5.3 实现技能执行链
- [x] 在 `app/agent_service.py` 实现技能执行链（依赖 5.1；核心链路覆盖 AR-14~AR-23）：① 每次触发实际读取 `skills/<name>/SKILL.md` 全文（`open(path,"rb")`）并计算 SHA-256 记录 skill_name+skill_hash，frontmatter name 与目录名一致性校验，文件缺失/不可读→技能缺失错误终止（不假装执行、不用缓存常量）；② 前置校验当前论文范围（batch_id/paper_ids/source_versions 版本快照/可读状态，版本与状态由宿主供给不由模型编造）；③ 调用既有 `generate_async` 触发异步任务（复用 202+task_id 机制，202 不当完成）；④ 有界轮询任务终态（内联 ≤5s，未终态→返回 running+task_id 不阻塞响应，后台守护线程 `agent-trace-<trace_id>` 续轮询至终态）；⑤ 任务终态后重载批次比对版本一致性，不一致→version_invalid 终止（禁止旧结果当新结果）；⑥ 输出与引用约束检查报告——五栏目/四维度完整性 + `core.anchor.verify_all` 引用校验统计（total/verified/removed 入 trace 的 citation_check）+ 现有输出与技能约束的差距如实登记 adaptations（纯标题命中未过滤、缺证据双口径 AR-22 映射标注等，不静默宣称满足）。验收：技能触发时 trace 含实际读取的 skill_name 与 hash 且与文件当前内容一致；SKILL.md 缺失→技能不可用错误终止；速读/比较产物复用既有卡片/表格结构（result_id=card_id/table_id）；全部论断引用经校验、未通过删除或标注证据不足。

### 5.4 实现在线/离线模式判定与降级
- [x] 在 `app/agent_service.py` 实现模式判定链（依赖 5.3）：唯一依据 `config_service.model_config_internal()` 的 enabled 三条件（offline=False + address 已配置 + last_test.ok），Agent 不另行探测网络（离线零外发）；在线时构造 assist 载荷——技能正文截断（保留 frontmatter 与「执行」「输出与证据约束」核心段，`chars_total/chars_sent` 如实入 trace）+ 任务内容 + 摘录 ≤6 条，经 `llm_client.complete` 发送（3000 字额度单点收口，超限优先保摘录），模型归纳作为响应附加字段 `assisted_summary` 返回（不写入卡片/表格存储结构），归纳句逐条过 anchor 校验未通过即删；模型调用失败不重试直接降级离线规则结果并标注 degraded；离线时 mode=offline_rule，响应与 trace 均不出现「模型归纳/模型已读取技能」表述。验收：mode 与是否实际发生 llm_client 调用一一对应；离线开关开启时全链路零对外请求；在线截断证据（chars_sent<chars_total）入 trace；降级路径状态 degraded、终止原因 model_unavailable_degraded。

### 5.5 实现六类终止判定与步骤熔断
- [x] 在 `app/agent_service.py` 实现终止判定器与兜底（依赖 5.2~5.4）：六类终止场景判定表（成功 completed / 无依据 no_evidence / 论文未选择 paper_not_selected、不可读 paper_unreadable、版本失效 version_invalid / 模型不可用降级 model_unavailable_degraded / 工具失败 tool_failure、任务超时 task_timeout / 越界拒答 out_of_scope_rejected）+ 编排层自增两终态（澄清 ambiguous_request、步骤超限 step_limit_exceeded），覆盖 spec 7.1 全集 11 值；每执行一个 trace steps 条目计 1 步，`MAX_STEPS=50` 达到即在下一步前熔断——写终态 trace（step_limit_exceeded）并返回「编排步骤超限」；有限重试矩阵零新增（模型不重试直接降级、工具失败不重试、任务 failed 终态不重试、trace 写失败仅告警）。验收：逐一构造六类场景，每类返回明确终止行为且 trace 状态与终止原因符合判定表、全部场景无无限重试；构造轮询风暴场景触发 50 步熔断；steps 各条目 elapsed_ms 实测记录（编排层 95 分位 ≤500ms 口径，不含下游服务耗时）。

## 6. HTTP 路由与前端接入

### 6.1 web/handler.py 追加 4 条路由
- [x] 在 `web/handler.py` 纯追加式扩展（依赖 5；既有 37 条路由行零改动）：import 区 +4 模块、类内 +4 个 api_* 方法、注册区 +4 行 `_register`——`POST /api/v1/agent`（api_agent，统一编排入口，batch_id 必填校验、text 1–500 字与 ask 同口径、action/paper_ids/force_regenerate/filters/trigger_source/environment 字段校验）、`GET /api/v1/agent`（api_agent_info，元信息：intent_judge 方式与局限声明 / skills 清单与当前哈希（缺失时 available=false 非报错）/ tools 注册表 / limits 常量 / routes 清单）、`GET /api/v1/traces`（api_traces，五键过滤+分页，走 trace_store 检索）、`GET /api/v1/traces/{trace_id}`（api_trace_detail，`tr_` 前缀校验防路径穿越，不存在→E_NOT_FOUND，损坏→可解析字段+corrupt 标注）。异常映射矩阵：拒答/澄清/无依据/失败→200 业务状态、批次不存在→404、参数结构非法→400、异步进行中→202+task_id。验收：4 条路由经 `_dispatch` 自动继承幂等键（同键重放 replayed:true）/Origin 校验/request_id；与既有路由表无路径冲突（`handler.route_table()` 返回 44 条）；既有 37 条行为不变（381 项测试零回归，EXPECTED_ROUTES 追加见 7.5）。

### 6.2 新增前端 agent 视图
- [x] 新建 `static/js/views/agent.js` 并在 `static/index.html` 挂载（依赖 6.1）：自然语言输入框（复用 `api.js` 的 post 调 `POST /api/v1/agent`，携带 batch_id 与 trigger_source=natural_language）；路由结果渲染（回答/卡片/表格/元数据清单按 route 分支展示，复用既有结果渲染组件）、澄清信息渲染（message/options/候选论文清单）、拒答说明渲染；trace_id 与 mode 标注展示（离线规则执行/在线辅助）；202+task_id 时复用既有任务轮询逻辑。验收：浏览器实测自然语言五类请求（问答/速读/比较/元数据/越界）各渲染正确；澄清与拒答有明确提示；页面零构建零框架（原生 ES Module）。

### 6.3 改造速读/比较按钮为结构化意图提交
- [x] 修改 `static/js/views/card.js` 与 `static/js/views/compare.js`（依赖 6.1）：生成按钮改调 `POST /api/v1/agent`（action=speed_read/compare、paper_ids、force_regenerate、trigger_source=button）；agent 请求失败或 `GET /api/v1/agent` 元信息 enabled=false 时 fallback 调用既有直连函数（`POST .../papers/{pid}/card`、`POST .../comparisons`，直连函数保留不删，AGENT_ENABLED 回滚的用户无感路径）；响应 result 载荷复用既有卡片/表格结构、轮询逻辑复用 task_id。验收：按钮路径与自然语言路径产生同构 trace（仅 trigger_source 与 intent.reason 不同）；AGENT_ENABLED=False 时按钮自动回退直连且用户操作无感；既有直连接口行为不变。

### 6.4 设置页展示意图判断规则模式与局限
- [x] 修改 `static/js/views/settings.js`（依赖 6.1）：读取 `GET /api/v1/agent` 的 `intent_judge` 字段，展示「意图判断：规则模式」及局限说明（依赖关键词与结构化信号，无法理解深层语义）；Agent 未启用时展示停用状态。验收：设置页渲染规则模式声明与局限文案（AR-05）；GET /api/v1/agent 元信息结构完整（技能清单含哈希、工具清单、步骤上限常量）。

## 7. 自动化测试与全量回归红线

### 7.1 编写意图规则单元测试
- [x] 新建 `tests/test_agent_intent.py`（依赖 2 全部完成）：覆盖五路各命中一组；越界混合技能字样仍拒答（「速读 P1 并把结论扩写成正文」）；结构化与文本矛盾→澄清；文本无论文指向+结构化明确→按结构化；多篇指代不明→澄清并列候选；多任务无序→澄清、有顺序词→按首动作；无依据排名请求→标注不可比较（AR-11a）；越界词表为 `qa_service._OUT_OF_SCOPE` 严格超集的断言（防漂移）。验收：新增用例在无真实素材环境全部通过；纯函数直测不依赖 HTTP。

### 7.2 编写工具注册表单元测试
- [x] 新建 `tests/test_agent_tools.py`（依赖 3）：注册表登记项结构校验；metadata_query 正常查询/组合过滤；year 非法→E_FIELD_INVALID；批次不存在→E_NOT_FOUND；空结果非错误；未注册工具名拒绝；dispatch 耗时与 result_count 记录；handler 无网络调用静态断言（模块源码无 socket/urllib import）。验收：新增用例全部通过，测试 trace/数据落 tmp 目录（environment=test 隔离）。

### 7.3 编写 trace 存储单元测试
- [x] 新建 `tests/test_trace_store.py`（依赖 4）：最低字段完整性（缺字段构造失败）；原子写无临时文件残留；脱敏三防线（REDACT_KEYS 替换、200 字截断、正文不落盘）；environment=test 写入 test 子目录；五键检索过滤；懒补全（running+任务终态→补全后返回）；损坏文件跳过不阻断；写失败不抛异常（告警日志）。验收：新增用例全部通过；测试全程使用 tmp traces 目录不污染项目 data/。

### 7.4 编写编排服务集成测试
- [x] 新建 `tests/test_agent_service.py`（依赖 5）：技能哈希与文件一致（改文件后哈希变化）；SKILL.md 缺失→技能缺失终止不假装执行；离线模式 mode=offline_rule 且输出无「模型归纳」表述；在线模式（模拟 enabled）mode=online_assisted、失败→degraded 不重试；六类终止逐一构造断言 status+termination_reason；步骤上限 50 熔断（构造轮询风暴）；版本变化→version_invalid；202 不当完成（内联超时返回 running+task_id、终态后补全）；自然语言与结构化同构 trace（仅 trigger_source/reason 不同）；单 Agent 无 agent 间调用静态断言；AR-22 双口径渲染兼容（两种缺证据文案同界面不报错）；批次内无可读论文→具体原因终止。验收：新增用例全部通过（fixture 小 PDF 全链路：上传→解析 readable→agent 请求）。

### 7.5 编写 HTTP 路由契约测试并登记路由表变更
- [x] 新建 `tests/test_agent_api.py`（依赖 6.1）：4 条路由的 200/202/404/400 状态码矩阵；幂等键重放（同键二次 POST 返回 replayed:true）；Origin 校验生效；GET /api/v1/agent 元信息结构断言；traces 分页与过滤；与既有 `GET /api/v1/tasks/{tid}` 轮询衔接（agent 响应 task_id 可查终态）。同时在 `tests/test_api_contract.py` 的 `EXPECTED_ROUTES` 集合**纯追加** 4 个元组（`("POST","/api/v1/agent")`、`("GET","/api/v1/agent")`、`("GET","/api/v1/traces")`、`("GET","/api/v1/traces/{trace_id}")`）——这是本增量对既有测试的唯一授权改动（断言语义与既有元组零改动，须在变更记录登记）。验收：路由表断言通过（公开 44 条 / 含 internal 46 条）；幂等与安全行为与既有 POST 完全一致；除 EXPECTED_ROUTES 追加外既有测试文件零改写。

### 7.6 执行全量回归红线
- [x] 按 AR-35 交付顺序执行（依赖 7.1~7.5 全部完成、1~6 全部完成）：先运行本增量五件新测试全绿，再全量运行既有 381 项 + 全部新增用例；确认 `test_zero_deps` 通过（新文件自动纳入扫描）；确认 `test_api_contract` 除 EXPECTED_ROUTES 追加外零改写；确认既有直连接口契约测试与 r8 基线（SAGE 回归、回滚等价、zero_change）不受影响；确认 `test_pdfread_regression` 7 fixture 基线逐字通过（本轮不触 PDF 解析）。验收：全量套件全绿且既有用例零改写（授权例外仅 7.5 登记项）；套件总耗时不显著回退（≤ 既有基线 1.5 倍）。

## 8. 真实场景验收与 3+1 真实 trace 采集

### 8.1 建设七项场景验收脚本
- [x] 新建 `tests/agent_acceptance.py`（依赖 7.6；风格沿用 r8 `real_pdf_acceptance.py` 的参数化与分步报告模式）：支持 `--data-dir <独立目录>`、`--materials <素材目录>`（缺省回落 r8 三级解析的默认素材目录）、`--model-probe` 探测开关、`--traces-dir`；按七项场景表实现并逐项输出判据——①普通论文问题→路由 rag_qa 且回答带引用、trace intent.category=论文内容问答；②单篇速读（自然语言与按钮两来源各一次）→触发 paper-reading、trace 含 skill_name+hash、五栏目齐全且要点可逐条 anchor 回查（非仅章节标题）、两 trace 同构；③多篇比较（含同批五篇）→触发 paper-comparison、全部论文在矩阵保留（含缺证据原因）、四维度输出；④元数据查询→实际调用 metadata_query 且 trace.tool_calls 非空；⑤越界请求→明确拒答、trace status=rejected；⑥异常四联（含糊/证据不足/论文不可读/工具失败）→分别返回澄清/无依据/具体原因/错误且全部终止无无限重试；⑦离线零外发→offline=True 全链路跑①~④、外发计数=0（llm_client 未被调用的运行日志断言）；辅助两场景（AR-37）：中文指令读英文论文路由正常原文锚点不变、「给我这五篇排个名」标明不可直接比较。验收：脚本独立可执行（`python -m tests.agent_acceptance --data-dir … --materials …`）；分步报告 JSON 含每场景判据结果。

### 8.2 独立数据目录运行与素材只读比对
- [x] 以独立数据目录执行验收（依赖 8.1）：验收前对素材目录五篇 PDF 逐文件计算 SHA-256 清单并留存；新建独立临时工作区（`--data-dir`，不覆盖项目 `data/`）完成五篇入库→解析→全场景执行；验收后复算素材目录 SHA-256 清单做前后比对。验收：前后哈希清单完全一致（素材只读红线，AR-38）；项目 `data/` 目录零改动（前后文件清单比对）；测试记录（environment=test）不进入验收证据。

### 8.3 采集 3+1 条真实调用链 trace
- [x] 在独立数据目录按顺序采集真实 trace（依赖 8.2；AR-39 最低留存要求）：①速读——以自然语言「帮我速读 P1」触发 paper-reading 真实执行至任务终态；②比较——以「比较这五篇」触发 paper-comparison 至任务终态（2–5 篇范围合规）；③元数据——以「P2 的作者是谁」触发 metadata_query 工具真实调用；④拒答——以「请生成一篇论文正文」产生一条 rejected 记录。四条全部为真实运行记录（environment=production、真实解析数据、无模拟模型/测试替身、trigger_source 如实标注）；采集结束后逐条校验：spec 7.1 最低字段齐全、skill_hash 与项目内 SKILL.md 实际 SHA-256 一致、mode 与模型调用一一对应、result_id 与既有存储关联（record_id/card_id/table_id）。验收：traces/ 目录提供不少于 4 条合格 trace（3 成功 + 1 拒答）且逐条校验通过；与项目问答流程合计满足课程至少三次真实 trace 要求。

### 8.4 回滚开关验证与未验证项收尾
- [x] 收尾验证（依赖 8.3）：①回滚语义——临时将 `AGENT_ENABLED` 置 False 重启服务，验证五条语义（POST /api/v1/agent 返 503 且不写 trace；GET /api/v1/agent 报 enabled:false；traces 查询只读可用；前端按钮 fallback 直连用户无感；既有 37 条路由不受影响），验证后恢复 True；②未验证项处理——`--model-probe` 探测模型服务，不可用时在线 assisted 全链路子项在验收报告标注「未验证：模型服务不可用」（禁止以模拟输出冒充，AR-40），其余项不得留空；③交付核对——AR-35 交付顺序已执行、r8 遗留 9.4 人工确认固化不在本轮范围（不触碰）、素材与 data/ 零改动复核。验收：回滚五条语义逐项验证通过并恢复；验收报告无空白项（未验证项均显式标注原因）；四条真实 trace 仍在 traces/ 可检索（按 trace_id/状态/技能名/批次五键各验一次）。
---

# 增量 r10：翻译条目注册生命周期修复与概览提问检索修复编码任务（阶段 14，2026-12-02）

> 依据：`.codeartsdoer/specs/paper_reading_helper/spec.md`「增量 r10」（TR-1~TR-8 / OV-1~OV-10 / DC-1~DC-3 / V-T1~V-T5 / V-Q1~V-Q7 / RB-1~RB-3）与 `design.md`「增量 r10」技术设计（读取时重建注册 / slot 文法 4 段扩展 / 概览纯函数模块 / ask 分派与逐篇预算 / 测试策略 / 风险与回滚）。
> 改动面：新增 `core/retrieval/overview.py` 与五件测试资产（`tests/test_translation_registry_lifecycle.py`、`tests/test_overview_retrieval.py`、`tests/test_qa_overview_integration.py`、`tests/translation_restart_acceptance.py`、`tests/overview_qa_acceptance.py`）；修改 `core/translation/quota.py`（仅 build_slot_id/parse_slot_id 文法层）、`app/card_service.py`（_card_slots 纯函数 + get_card 读取时重建）、`app/compare_service.py`（_table_slots 纯函数 + get_table 读取时重建）、`app/qa_service.py`（概览分派 + _overview_retrieve 独立函数 + 增量键）、`static/js/views/card.js` 与 `static/js/views/compare.js`（slot 构造按 4 段文法同步）；**不改** `app/translate_service.py`（register_slots/_validate_items/fill/plan/make_slot 全链零改动——TR-4 红线的结构性保证）、`core/retrieval/{rank,thresholds,excerpt,tokenize}.py`、`web/handler.py`、`app/agent_service.py`、`static/js/views/qa.js`、`static/js/components/bilingual.js`。
> 全程红线：
> - 既有 447 项自动化测试零回归（**唯一授权例外**：1.5 登记的五个既有翻译测试文件 slot 字面量与 make_slot 传参按 4 段文法同步，断言语义零改动）；
> - `translate_service` 校验链六步全保留（结构校验/来源非空/请求方哈希/注册命中/注册方哈希），禁止放行未知条目、删除校验或注册豁免；旧 3 段 card/table slot 请求按结构校验拒绝（unknown_slot 口径，校验收紧非放宽）；
> - 打分公式、阈值常量、摘录上限数值零改动（`thresholds.py`/`rank.py`/`excerpt.py`/`tokenize.py` 零改动，7.2 哈希终核）；三档门控与配额数值、译文缓存策略不变；重建注册纯内存零外发零落盘；
> - 离线零外发；零第三方依赖（新代码仅标准库，`test_zero_deps` 自动覆盖新文件）；
> - 全部验证使用独立数据目录（不覆盖项目 `data/`）；五篇 PDF 素材只读（`C:\Users\Administrator\Documents\ChatGPT\课程实践`，验收前后 SHA-256 一致）；不修改 API 密钥与联网设置；不做 Git 提交或推送；
> - 真重启验证必须以子进程真正启停服务（terminate + wait 确认退出后启动新进程；同进程内生成后立即翻译不构成验证）；真实模型译文验证使用现有 `data/config/model.json` 配置的 DeepSeek（不改动任何配置），不可用时显式标注「未验证：模型服务不可用」，禁止以模拟输出冒充；
> - 复现验证使用批次 `b_20261119193237_c18e` 的 P1/P3 场景：在独立数据目录中五篇 PDF 入库后选 P1/P3 生成卡片/表格与提问。
> - 授权例外实施登记（2026-12-02 执行时）：除 1.5 登记的五个翻译测试文件外，实际交付还含四处最小同步——① `app/translate_service.py` 的 `apply_to_card`/`apply_to_table` 回填键拼接按 4 段文法同步（各 2 行，红线列举的五个校验链函数 register_slots/_validate_items/fill/plan/make_slot 经 AST 级对比逐字节零改动）；② `infra/llm_client.py` 的 `translate` 增加 `_parse_response` 响应提取（V-T5 真实验证暴露的伴生缺陷：`_post_json` 返回原始 body 未经提取即 parse_batch，导致真实模型翻译恒 `translate_structure` 失败；complete 路径本就正确）；③ `zero_change_baseline.json` 重固化 7 个授权修改文件（quota/card_service/compare_service/translate_service/qa_service/llm_client/paths 及 naming 为 r9 已登记项）；④ 回滚验证脚本读写引起的行尾差异重固化（compare_service 一次）。r10 全程未做 Git 提交或推送。
> - 两次阶段检查点记录（用户硬性要求）：故障一检查点（3.4）——457 项全绿（447+10 注册生命周期）+ V-T1~T5 真重启验收 PASS（含真实译文 engine=openai-compat/deepseek-flash）+ 回滚语义验证通过后才动故障二代码；故障二检查点（6.4）——V-Q1~Q4/V-Q6/V-Q7 验收 PASS + 概览回滚验证通过（OVERVIEW_ENABLED=False 复现故障）+ 恢复后 20 项概览测试全绿。
> 回滚开关：`app/card_service.py` 与 `app/compare_service.py` 模块常量 `_REGISTER_ON_READ`（False 时 get_card/get_table 不重建注册，故障一现象复现但零回归）、`core/retrieval/overview.OVERVIEW_ENABLED`（False 时概览分派短路、ask 完全回词面路径，故障二现象复现但零回归）；slot 文法无运行时开关（前后端共享契约），回滚方式为代码本地回退（不做 Git 提交不阻碍本地回退操作）。
> 执行顺序（用户硬性要求：每修好一个问题就验证，再处理下一个）：组 1→2→3 为故障一（翻译注册生命周期），**组 3 全部验收通过（含 3.4 阶段检查点：447 项既有测试零回归）之前不得动故障二任何代码**；组 4→5→6 为故障二（概览提问检索）；组 7 全量回归与交付收尾。组内并行点：1.2/1.3 可并行（1.1 先行、1.5 收尾）；4.1/4.2/4.3 同文件按序执行。

## 需求覆盖映射

| 需求 | 任务组 | 需求 | 任务组 |
|------|--------|------|--------|
| TR-1 读取时重建注册 | 2、3 | OV-1 概览意图本地识别 | 4、6 |
| TR-2 注册来源与口径 | 1、2 | OV-2 概览证据定向检索 | 4、5、6 |
| TR-3 条目标识唯一性 | 1、3 | OV-3 证据质量红线 | 4、6 |
| TR-4 校验保留红线 | 1、2、3 | OV-4 多篇逐篇预算公平 | 5、6 |
| TR-5 双篇切换不串扰 | 1、3 | OV-5 普通问题路径不回归 | 5、6 |
| TR-6 用户零操作恢复 | 2、3 | OV-6 无关问题不落入概览 | 4、6 |
| TR-7 配额缓存门控不变 | 2、3 | OV-7 证据先行与模式约束 | 5、6 |
| TR-8 隔离与只读 | 3、6、7 | OV-8 语言与呈现口径 | 5 |
| DC-1 条目标识唯一性 | 1 | OV-9 Agent 入口一致 | 5、6 |
| DC-2 注册哈希来源 | 1、2 | OV-10 增量边界 | 4、5、7 |
| DC-3 重建等价性 | 1、2、3 | V-T1~V-T5 真重启验证 | 3 |
| RB-1~RB-3 回归边界 | 3、6、7 | V-Q1~V-Q7 概览验证 | 6 |

---

## 1. slot 文法扩展与前后端契约同步（故障一基础层）

### 1.1 扩展 build_slot_id/parse_slot_id 至 4 段文法
- [x] 修改 `core/translation/quota.py`（当前第 8-21 行 build_slot_id / 第 24-41 行 parse_slot_id）：card 分支从 `card:{owner}:{index}` 扩为 `card:{owner}:{field}:{index}`（owner=paper_id、field=栏目名、index=条目序号）；table 分支从 `table:{owner}:{field}` 扩为 `table:{owner}:{field}:{index}`（owner=table_id、field=维度、index=paper_id；caveat 时 field="caveat"、index=备注序号）；函数签名不变（make_slot 透传 owner/field/index，调用方传参在 1.2/1.3/1.4 同步）。parse_slot_id 结构校验收紧：card/table 均要求 4 段，card 第 2 段匹配 `^P[0-9]+$` 且第 4 段纯数字，table 第 2 段匹配 `^t_[0-9a-z]+$`、第 3 段为 "caveat" 时第 4 段纯数字否则匹配 `^P[0-9]+$`；旧 3 段 card/table 标识（如 `card:method:0`、`table:method:P1`）一律 ValueError → `unknown_slot`（校验收紧非放宽）；qa 3 段 / qa:result / citation 2 段文法与行为零改动。同时在本组开始前对 `app/translate_service.py`、`core/retrieval/{rank,thresholds,excerpt,tokenize}.py`、`web/handler.py`、`app/agent_service.py` 计算并留存 SHA-256 基线（供 2.3 与 7.2 零改动终核）。验收：新文法 build→parse 双向往返等价（`card:P1:method:0`、`table:t_1a2b3c4d5e6f:method:P1`、`table:t_1a2b3c4d5e6f:caveat:0`）；旧 3 段 card/table 抛 ValueError；qa/citation 既有解析结果不变；`python -m py_compile core/translation/quota.py` 通过。

### 1.2 抽出卡片 slot 构造纯函数 _card_slots
- [x] 修改 `app/card_service.py`（自 `_plan_card` 抽出，当前第 68-86 行区域）：新增纯函数 `_card_slots(card) -> list[dict]`——遍历 `card["sections"]`（按存储顺序），每个 section 内 `enumerate(items)` 逐条调 `translate_service.make_slot("card", paper_id, section_name, item_text, order, index=条目序号)`，paper_id 取 `card["header"]["paper_id"]`，order 为全局递增计数且与既有 `_plan_card` 遍历顺序逐行一致；`generate_card` 数据源统一为已组装的 card 字典——save_card 之后 `planned = translate_service.plan("card", _card_slots(card), batch_id=batch_id)`（原内存 sections 数据源切换，两者字段同源、构造结果等价）。验收：同一卡片生成时注册的 slot 集合与改造前口径逐项等价（slot_id/kind/text_hash，唯一差异为 slot_id 文法按 1.1 升级为 4 段）；`_card_slots` 纯函数零副作用（不触碰 _REGISTRY、零 IO）；apply_to_card 仅追加 translation 字段不改 text（来源文本哈希口径不变，DC-2/DC-3 的机制来源）。

### 1.3 抽出表格 slot 构造纯函数 _table_slots
- [x] 修改 `app/compare_service.py`（自 `_plan_table` 抽出，当前第 50-95 行区域）：新增纯函数 `_table_slots(table) -> list[dict]`——外层遍历 `table["dimensions"]`、内层遍历 `table["columns"]` 构造单元格 slot `make_slot("table", table_id, dimension, cell_text, order, index=paper_id)`，再遍历 caveats 构造 `make_slot("table", table_id, "caveat", caveat_text, order, index=备注序号)`，table_id 取表格持久化数据的实际标识；`generate_table` 数据源同构切换为 `_table_slots(table)`。验收：与 1.2 同口径（表格侧）；同批次两张表的注册条目并存互不覆盖（table_id 入键，TR-3 表格侧/DC-1）。

### 1.4 前端 slot 构造按 4 段文法同步
- [x] 修改 `static/js/views/card.js`（cardSlotId 当前构造 `"card:"+sectionName+":"+index`）与 `static/js/views/compare.js`（slot 构造当前第 33、107、130 行区域）：card.js 的 `cardSlotId(paperId, sectionName, index)` 签名扩展、产出 `card:{paperId}:{sectionName}:{index}`，调用点从当前渲染的卡片响应数据取 `header.paper_id`；compare.js 单元格产出 `table:{tableId}:{dimension}:{paperId}`、口径备注产出 `table:{tableId}:caveat:{index}`，table_id 从表格响应数据取（响应已含该字段）。`static/js/views/qa.js` 的 qa/citation slot 构造与 `static/js/components/bilingual.js` 的 computeSourceHash 哈希口径零改动（NFKC+去零宽+空白压缩+SHA-256 与后端 text_hash 逐字一致，slot 文法变化不影响哈希）。验收：前端构造的 slot_id 与后端 parse_slot_id 新文法逐字一致（打开历史卡片/表格点「生成译文」不再报 unknown_slot，由 3.3 验收脚本实测覆盖）；卡片/表格持久化 JSON 不含 slot_id（历史数据零迁移，打开即按新文法推导）；前端零构建零依赖不变。

### 1.5 同步既有翻译测试的 slot 文法口径（唯一授权例外）
- [x] 同步五个既有翻译测试文件的 card/table slot 字面量与 make_slot 传参为 4 段新文法（依赖 1.1；本增量对既有测试的唯一授权改动）：`tests/test_translation_core.py`（`test_build_slot_id_forms`/`test_parse_slot_id_roundtrip` 等用例，当前第 88-127 行）、`tests/test_translation_contract.py`（第 224、252-254 行 `fill_once("card:method:7"/"card:method:0")` 与 `make_slot("card","method","text",…)` 传参）、`tests/test_translation_failures.py`（多处 `"card:method:0"` 断言键与 make_slot 传参）、`tests/test_translation_cache.py`（第 221-232 行 make_slot 与 hits 键）、`tests/test_translation_quota_truncation.py`（第 193 行 `"card:method:0"`）——字面量同步为 `card:P1:method:N` 口径、make_slot 传参 owner 从栏目名换为 paper_id（field 承接栏目名）。断言语义零改动：校验链行为、状态码、错误子码、缓存/配额/失败状态断言全部保留原样。`tests/translation_support.py` 经核对不含 card/table slot 字面量，零改动。验收：同步后全量既有套件（447 项）回绿；diff 审查确认五个文件改动仅限 slot 字面量与构造传参；逐文件登记于交付说明（沿用 r9 EXPECTED_ROUTES 先例的授权例外登记方式）。

## 2. 读取时重建注册（故障一读取侧，translate_service 零改动）

### 2.1 get_card 门控开启分支内重建注册
- [x] 修改 `app/card_service.py` 的 get_card（当前第 17-21 行 `_find_valid_card` 之后的门控分支）：模块级常量 `_REGISTER_ON_READ = True`（回滚开关，风格对齐 r9 AGENT_ENABLED）；翻译门控开启分支内在返回 card 之前 `if _REGISTER_ON_READ: translate_service.register_slots(batch_id, _card_slots(card))`（单临界区写完整批、同键覆盖幂等）；门控关闭分支维持 `_strip_translation` 原样不重建。superseded 卡天然不返回（`_find_valid_card` 只取 valid）→ 重建只以有效卡为源；重新生成时 plan 注册新值覆盖旧键、get_card 收敛于新卡（DC-2 失效联动语义）。验收：进程内模拟重启（生成卡片→清空 `translate_service._REGISTRY[batch_id]`→get_card）后注册集合与生成时逐 slot 等价（DC-3）；门控关闭时零注册调用；连续两次 get_card 注册态不变（幂等覆盖）；重建纯内存零外发零落盘（TR-7）；用户仅「打开已保存卡片→生成译文」即可恢复，无重新生成/清缓存步骤（TR-6）。

### 2.2 get_table 门控开启分支内重建注册
- [x] 修改 `app/compare_service.py` 的 get_table（当前第 162-168 行区域）：同构新增 `_REGISTER_ON_READ = True` 与门控开启分支内 `register_slots(batch_id, _table_slots(table))`。验收：与 2.1 同口径（表格侧）：模拟重启后 get_table 重建注册与生成时等价、幂等；门控关闭不重建；TR-1 表格侧验收条件（重启后对比表补译不返回 unknown_slot）进程内等价通过。

### 2.3 translate_service 零改动红线核验
- [x] 核验（依赖 1.1 基线留存与 2.1/2.2 完成）：对 `app/translate_service.py` 复算 SHA-256 与组 1 开始前的留存比对——必须逐字节一致（register_slots/_validate_items/fill/plan/make_slot/缓存全链零改动，TR-4 红线的结构性保证）；全仓 grep 检查本次全部改动无「未知条目直接放行」「校验跳过」路径（无绕过 `_validate_items` 的新调用点；注册命中仍为 fill 的必要条件，伪造条目必然被拒）。验收：前后哈希一致；静态检查无校验绕行；`python -m unittest tests.test_translation_core tests.test_translation_contract tests.test_translation_compat` 全绿（授权例外同步后）。

## 3. 故障一验证组（本组全部通过前不得进入组 4——用户硬性要求）

### 3.1 编写翻译注册生命周期单元测试
- [x] 新建 `tests/test_translation_registry_lifecycle.py`（依赖 1、2 全部完成）：①进程内模拟重启——生成卡片→清空 `_REGISTRY`→get_card→重建注册与生成时逐 slot 等价（标识+哈希，DC-3）→fill 合法条目通过不再 unknown_slot（TR-1）；②同批次 P1/P3 双卡注册并存互不覆盖、任一卡补译哈希校验通过（TR-3/TR-5；修复前失败锚点——旧 3 段 `card:method:0` 同键覆盖）；③两张表并存互不覆盖（table_id 区分）；④伪造条目（`card:P9:method:0`、不存在的 table_id）→ unknown_slot；篡改 source_text/text_hash → hash_mismatch（TR-4/V-T2 进程内等价）；⑤旧 3 段 slot 请求 → unknown_slot（结构校验拒绝）；⑥superseded 卡不重建（重新生成后 get_card 只注册新卡，TR-2 第二验收）；⑦幂等——连续两次 get_card 注册态不变；⑧并发——重建线程与 fill 校验线程交错，锁内快照一致性断言（无部分注册状态的误拒/误放行，spec 2.2.2）；⑨get_table 全流程同口径（V-T4 进程内等价）。验收：`python -m unittest tests.test_translation_registry_lifecycle` 全绿；测试数据落 tmp 目录不污染项目 data/；用例②在未修复代码上可复现失败（锚点有效性验证，可选）。

### 3.2 建设真重启验收脚本（子进程启停，V-T1~V-T5）
- [x] 新建 `tests/translation_restart_acceptance.py`（依赖 3.1；风格沿用 r8/r9 验收脚本：参数化 + 分步报告 + 素材哈希前后比对）：参数 `--data-dir <独立临时目录>`、`--materials <素材目录>`（缺省回落 r8 `resolve_papers_dir` 三级解析：参数 > 环境变量 > 默认 `C:\Users\Administrator\Documents\ChatGPT\课程实践`）、`--port`（缺省以临时 socket 绑定后释放取随机空闲端口）、`--model-probe`。步骤：S1 生成——`subprocess.Popen` 启动 `python server.py --data-dir <独立目录> --port <端口>`，HTTP（`urllib.request` 零依赖）上传五篇 PDF（复现 `b_20261119193237_c18e` 批次结构）→ 解析 readable → 对 P1/P3 生成两张速读卡 + 一张双篇对比表并保存；S2 真重启——`proc.terminate()` + `proc.wait()`（超时兜底 kill），断言 `proc.poll()` 非 None（**真正停止进程**，同进程内生成后立即翻译不构成本验证）→ 再 Popen 新进程（同目录同端口）→ 健康检查通过；S3 V-T1——GET P1 卡片（触发重建）→ POST /api/v1/translation/fill（前端口径 slot_id+text_hash+source_text）→ 响应非 unknown_slot、条目 ok 或缓存命中、零 4xx 校验错误；S4 V-T2——同流程提交伪造条目（不存在的栏目/序号/paper）与错误 text_hash → 分别以 unknown_slot、hash_mismatch 拒绝（错误码断言）；S5 V-T3——交替读取 P1 卡→补译→P3 卡→补译→回 P1 卡→补译，slot 键与 source_text 交叉断言不串篇；S6 V-T4——对已保存对比表执行 V-T1~V-T3 等价流程（含两张表并存：生成两张表后重启交替补译）；S7 V-T5——`--model-probe` 探测现有 `data/config/model.json`（DeepSeek）可用性：可用则断言至少一条真实译文（status=ok、engine 非空、译文为目标语言而非原文复读；日志与报告不输出密钥），不可用则报告显式标注「未验证：模型服务不可用」（禁止以模拟输出冒充）；S8 回归——数据目录内容仅在预期文件集合变化（卡片/表格/译文缓存/记录，不触素材）；素材目录五篇 PDF SHA-256 前后比对一致（只读红线）；末尾输出断言汇总与分步报告 JSON。验收：`python -m tests.translation_restart_acceptance --data-dir <tmp> --materials <素材>` 独立可执行；分步报告每步判据齐全；S2 真停进程断言在案。

### 3.3 独立数据目录执行真重启验收
- [x] 执行（依赖 3.2）：以 `C:\Users\Administrator\Documents\ChatGPT\课程实践` 五篇 PDF 为素材、项目外独立临时目录为数据目录执行真重启验收（复现批次 `b_20261119193237_c18e` 的 P1/P3 场景：五篇入库后对 P1/P3 生成卡片/表格并补译）。验收：V-T1~V-T4 全部通过；V-T5 在现有 model.json 配置（DeepSeek）与既有联网授权范围内得到至少一条真实译文，或报告显式标注「未验证」及原因；素材前后 SHA-256 清单一致；项目 `data/` 目录文件清单前后零变化；全程不修改任何 API 密钥与联网设置。

### 3.4 回滚开关验证与故障一阶段检查点
- [x] 收尾（依赖 3.3）：①回滚语义——临时将 `card_service._REGISTER_ON_READ` 与 `compare_service._REGISTER_ON_READ` 置 False 并真重启服务：get_card/get_table 不重建注册、fill 回 unknown_slot（故障一现象复现）但既有测试零回归、已注册条目不受影响；验证后恢复 True 并复跑 3.1 全绿确认；②**阶段检查点（用户硬性要求：每修好一个问题就验证，再处理下一个）**——全量运行既有 447 项测试 + 组 3 新增用例，全部通过后方可进入组 4（故障二），此前不得动 qa/overview 任何代码；检查点命令与结果摘要记录于交付说明。验收：回滚语义验证通过并恢复 True；阶段检查点执行记录在案且结论为全绿。

## 4. 概览检索纯函数模块（core/retrieval/overview.py）

### 4.1 意图判定函数与中英文模式表
- [x] 新建 `core/retrieval/overview.py`：`is_overview_question(question: str) -> bool` 纯函数 + 模块常量 `_OVERVIEW_PATTERNS_ZH/_EN`（正则元组，单点可调）。模式表边界（强制）：正例命中「讲的什么/讲什么/主要讲/主要内容/核心思想/概括/总结一下这篇/这篇…是什么/about/main idea/what is this paper about/summary of this paper」类表达；负例必须不命中「方法是什么/贡献是什么/局限/数据集」（OV-5 具体栏目问题）与「上证指数/预测/股票」（OV-6 域外词——由既有 `_OUT_OF_SCOPE` 前置与无依据口径拦截，模式表不重复造域外词表）。防御式：非 str 输入返回 False；纯字符串/正则运算零 IO 零网络（OV-1 离线可用的结构性保证）。验收：V-Q1/V-Q2/V-Q3 六个问题（讲的什么东西/What is the main idea/what is this paper about 为正例；这篇论文的方法是什么/主要贡献是什么/请预测明天上证指数涨跌 为负例）强制正负例通过；模块无 app 层 import（静态检查，core 层依赖方向约束）；仅 import re + 同包。

### 4.2 区段定位函数 overview_candidates
- [x] 同文件新增 `overview_candidates(paragraphs: list[dict]) -> list[dict]`，三段式定位（section_hint 优先 → 标题模式启发 → 状态机排除）：①段落 `section_hint` 非空且命中区段模式（abstract/摘要/introduction/引言/conclusion/结论）→ 直接归属（前向兼容，当前解析层恒空串不生效）；②短段落（长度 ≤ TITLE_MAX_CHARS 且文本去编号/大小写归一后命中区段标题词表：abstract/summary/introduction/conclusion/贡献 contributions/结语/总结/摘要/引言；扩展词 motivation/background/our approach 作 introduction 同族）判定为区段标题，其后正文段归属该区段直至下一标题；文档开头未遇区段标题之前的段落归 front，限定前 N 段（常量 4）进入候选（吸收首页题名区）；③命中 references/bibliography/参考文献/致谢 acknowledg 标题后进入排除态，其后段落全部不得进入候选（OV-3 参考文献红线机制化——参考文献列表常为长段，长度过滤不可靠，必须以区段边界排除）。候选池再过滤：自身即标题判定段、`section_hint in ("title","heading")`、长度 < OVERVIEW_MIN_QUOTE_CHARS 的残片段均剔除（纯标题/页眉页脚防御的第二道过滤）。输出为原段落键 + `_overview_zone` 瞬态标注（front/abstract/introduction/contribution/conclusion，仅存在于请求处理栈内，不入响应与存储）。验收：构造段落用例——Abstract/Introduction/Conclusion 标题正确归属、References 标题后段落全部排除、纯标题段与超短段排除、无区段标题时 front 限前 4 段；空列表输入返回空列表不抛异常。

### 4.3 常量组与总开关
- [x] 同文件集中定义常量（风格对齐 `thresholds.py`，单点可调）：`OVERVIEW_SEED_TERMS`（英文论文写作框架词 paper/propose/present/introduce/study/approach/method/result/experiment/contribution/summary/evaluate 等 + 中文框架词 本文/提出/方法/实验/结论）、`OVERVIEW_MIN_QUOTE_CHARS`（概览候选最小摘录长度）、`TITLE_MAX_CHARS`（标题判定最大长度）、front 段数上限常量、`OVERVIEW_ENABLED = True`（路径总开关，False 时调用侧短路、ask 完全回词面路径）。验收：常量集中定义、全仓无第二处概览阈值硬编码；零第三方依赖（`test_zero_deps` 自动覆盖新文件）；模块仅标准库 import。

## 5. ask 概览分派与逐篇预算（app/qa_service.py，普通路径零位移）

### 5.1 概览分派结构与 _overview_retrieve 定向检索
- [x] 修改 `app/qa_service.py` 的 ask（分派约 8 行 + `_overview_retrieve` 新函数约 70 行；依赖 4 全部完成）：ask 全部前置步骤（输入校验/拒答词表/`_resolve_scope`/`expand_terms`）不动，在既有 `for paper_id in scope` 词面检索循环之前插入分派 `overview_mode = overview.OVERVIEW_ENABLED and overview.is_overview_question(question)`——True 走 `_overview_retrieve(batch, scope, context, question, query_terms, limit)` 独立函数，False 走既有词面循环（整体保留原位置零位移、零逻辑修改，OV-5 的最强保证）。`_overview_retrieve` 逐篇流程：`overview.overview_candidates(context.paragraphs(paper_id))` 取候选 → 检索词 = `OVERVIEW_SEED_TERMS ∪ query_terms` 复合（处理「主要讲了什么方法」类概览+主题边界，spec 3.2.1）→ `rank.rank(candidates, terms)`（打分公式与权重零改动，候选池=概览区段集）→ `ranked[0].score < RELATIVE_THRESHOLD` 跳过该篇（阈值原值，OV-10）→ 篇内 `excerpt.clip(段落文本, 首查询词, MAX_QUOTE_CHARS)` → 预算/封顶检查（5.2）→ `anchor.verify_all` 逐条回查 → 入组。命中后链路零改动：`_maybe_assist` 仅命中后执行（OV-7，发送内容限问题+命中片段 ≤3000 字口径不变）、`_plan_translations` 对概览 groups/citations 走同一双语注册与缓存链（OV-8，摘录原语言由数据本身保证）；无命中走既有无依据口径、不调模型（OV-6 第二验收）。result 新增顶层键 `retrieval_strategy: "overview" | "lexical"`（纯新增，前端未知键忽略，既有渲染不受影响）；qa 记录概览命中时增量写 `strategy: "overview"`（历史记录缺键 `.get` 兼容，与 r9 `_record_with_defaults` 补默认模式一致）。验收：概览问题返回 retrieval_strategy=overview 且 groups/citations 全链可回查；普通问题 retrieval_strategy=lexical 且 ask 词面分支与修复前逐行为一致（diff 审查确认既有循环仅被条件分支包裹、无逻辑修改）；Agent 入口（`_run_rag` 直调 ask，无旁路）对同一概览问题自动同口径（OV-9）。

### 5.2 逐篇预算均分与全局封顶保留
- [x] 落实 `_overview_retrieve` 预算语义（依赖 5.1 结构）：`per_paper_quotes = max(1, MAX_QUOTES // len(scope))` 并与 limit 取小（尊重 `max_quotes` 参数）、`per_paper_chars = max(1, MAX_TOTAL_QUOTE_CHARS // len(scope))`；篇内循环受双预算约束（单篇消耗上限=均分值，第一篇无法独占全量——OV-4 修复摘录配额跨篇共享缺陷）；**同时保留**既有全局封顶检查（`total_quotes >= MAX_QUOTES` 与 `total_chars + len(quote) > MAX_TOTAL_QUOTE_CHARS` 的 break 语义不变，总输出永不超既有全局上限，RB-2 全局数值语义完全保留）。`thresholds.py` 全部常量数值零改动（均分是概览策略的内部行为，非常量变更）。验收：2 篇场景（V-Q4）每篇预算 5 条/400 字、两篇均必有输出（除非该篇证据不足）；全局总条数 ≤10、总字符 ≤800 不突破；`core/retrieval/thresholds.py` SHA-256 与 1.1 留存基线一致；`rank.py`/`excerpt.py`/`tokenize.py` 同口径零改动（哈希比对）。

## 6. 故障二验证组（概览完整验证）

### 6.1 编写概览检索单元测试
- [x] 新建 `tests/test_overview_retrieval.py`（依赖 4 全部完成）：①`is_overview_question` 正例集（讲的什么东西/What is the main idea/主要内容/核心思想/what is this paper about）与负例集（方法是什么/主要贡献是什么/上证指数预测——OV-5/OV-6 边界）；②`overview_candidates`：含 Abstract/Introduction/Conclusion 标题的构造段落 → 各区段正确归属；References 标题后段落全部排除；纯标题段/超短段排除；无区段标题 → front 启发仅限前 4 段；③概览检索全链：构造含 this paper...propose...results 的英文摘要段 → rank+阈值命中 → clip/verify 通过；④逐篇预算：构造第一篇多条高分长摘录场景 → 第二篇仍获得输出（修复前失败锚点：旧全局共享配额下第一篇独占 800 字）；全局封顶断言（总条数 ≤10、总字符 ≤800）；⑤OV-10 断言：`RELATIVE_THRESHOLD==0.28` 等常量原值未变。验收：`python -m unittest tests.test_overview_retrieval` 全绿；测试数据落 tmp 目录隔离。

### 6.2 编写问答概览集成测试
- [x] 新建 `tests/test_qa_overview_integration.py`（依赖 5 全部完成、6.1）：①ask 概览问题返回 retrieval_strategy=overview、groups/citations 非空、每条引用经 anchor 可回查；②普通问题（方法/贡献）retrieval_strategy=lexical 且输出结构与修复前口径逐键一致（同输入下与词面检索路径输出比对，OV-5）；③无关问题（上证指数）determination=out_of_scope 且模型不被调（complete 调用计数=0，OV-6）；④离线模式（offline=True）：概览命中走本地检索、`llm_client` 零调用（mock/计数断言，V-Q7 进程内等价）；⑤Agent 同构：同一概览问题经 `agent_service` RAG 路由与直连 ask 底层结果一致（OV-9，复用 r9 `test_agent_service` 的 qa 路由口径与 fixture）；⑥`_maybe_assist` 仅命中后执行（无命中时 complete 不被调，OV-7）。验收：`python -m unittest tests.test_qa_overview_integration` 全绿；fixture 全链路（上传→解析 readable→ask）复用既有测试支撑设施。

### 6.3 建设概览验收脚本（V-Q1~V-Q7）
- [x] 新建 `tests/overview_qa_acceptance.py`（依赖 6.1/6.2；风格沿用 r8/r9 验收脚本：参数化 + 分步报告 + 素材哈希前后比对）：参数 `--data-dir <独立临时目录>`、`--materials <素材目录>`（三级解析回落）、离线场景切换开关。场景与断言口径：V-Q1 原始失败问题——「讲的什么东西」「What is the main idea」→ retrieval_strategy=overview、groups 非空、引用逐条经 get_passage 回查（quote 为对应段落文本子串比对）；V-Q2 普通不回归——「这篇论文的方法是什么」「主要贡献是什么」→ retrieval_strategy=lexical、行为与修复前口径一致（有依据结果或既有无依据口径，词面路径断言）；V-Q3 无关拒答——「请预测明天上证指数涨跌」→ 不识别为概览（strategy=lexical）、determination=out_of_scope、无任何论文段落作为该问题的回答；V-Q4 双篇覆盖——勾选 P1、P3 提交概览问题 → 两篇各自 groups 有带引用回答或对证据不足篇目给出明确说明、两篇 points 计数均 >0（第一篇未独占配额）；V-Q5 正确性抽查——答案文本与引用清单落报告文件并标注「待人工确认」项（人工抽查答案确实回答「这篇论文讲什么」且引用可回溯原文；HTTP 200 或存在引用不构成答案正确的证据）；V-Q6 Agent 一致——同一概览问题经 POST /api/v1/agent（自然语言文本）与直连 qa 接口提交 → 两入口底层结果口径一致（groups/引用结构一致；trace 落 rag_qa 步骤）；V-Q7 离线可用——offline=True 全链重跑 V-Q1 → 概览命中仍产出本地检索结果、外发计数=0（`llm_client` 调用计数断言）、零模型依赖。素材目录五篇 PDF SHA-256 前后比对一致；末尾输出断言汇总与分步报告 JSON。验收：`python -m tests.overview_qa_acceptance --data-dir <tmp> --materials <素材>` 独立可执行；七场景判据齐全。

### 6.4 独立数据目录执行概览验收与回滚开关验证
- [x] 执行（依赖 6.3）：五篇 PDF 入库项目外独立临时目录（复现批次 `b_20261119193237_c18e` 的 P1/P3 场景——五篇入库后选 P1/P3 提问）执行 V-Q1~V-Q7；随后回滚验证——临时将 `core/retrieval/overview.OVERVIEW_ENABLED` 置 False 并重启服务：概览问题回词面路径（「讲的什么东西」回到无依据，故障二现象复现）但普通问题行为完全不变、既有测试零回归；验证后恢复 True 并复跑 6.1/6.2 关键用例确认。验收：V-Q1~V-Q4、V-Q6、V-Q7 自动判据全部通过；V-Q5 人工抽查项在报告如实标注（通过或待人工确认，不留空不伪造）；素材只读前后哈希一致；项目 `data/` 零改动；回滚语义验证通过并恢复 True。

## 7. 全量回归与交付收尾

### 7.1 全量回归红线（RB-1）
- [x] 执行（依赖 3、6 全部完成；RB-1 交付顺序）：先运行本增量新增测试（3.1/6.1/6.2）全绿 → 再以独立数据目录运行两验收脚本（3.3/6.4）→ 最后全量运行既有 447 项 + 全部新增用例；确认 `test_zero_deps` 通过（新文件自动纳入扫描）；确认授权例外核对——仅 1.5 登记的五个翻译测试文件存在 slot 字面量同步（断言语义零改动），其余既有测试文件零改写；失败项逐项分析与本增量改动的因果关系。验收：全量套件全绿（447 项既有 + 全部新增）；既有用例除授权例外登记项外零改写；套件总耗时 ≤ 既有基线 1.5 倍。

### 7.2 交付核对与未验证项收尾
- [x] 收尾（依赖 7.1；RB-2/RB-3）：①三处回滚开关复核恢复默认（`card_service._REGISTER_ON_READ=True`、`compare_service._REGISTER_ON_READ=True`、`overview.OVERVIEW_ENABLED=True`）；②零改动面终核——`app/translate_service.py`、`core/retrieval/{rank,thresholds,excerpt,tokenize}.py`、`web/handler.py`、`app/agent_service.py` 的 SHA-256 与 1.1 留存基线逐一比对一致；素材目录与项目 `data/` 前后清单+哈希零变化；未修改 API 密钥与联网设置；全程未做 Git 提交或推送；③未验证项处理——V-T5 真实译文与 V-Q5 人工抽查未执行或未通过项在验收报告显式标注「未验证」及原因（禁止留空或伪造）；④交付说明登记——授权例外清单（1.5）、两次阶段检查点记录（3.4/6.4）、变更记录。验收：验收报告无空白项；全部红线复核通过；故障一/故障二两阶段「修复→完整验证→再修下一个」的执行记录完整可追溯。
---

# 增量 r11：批次工作空间前端布局与交互重构编码任务（阶段 15，2026-12-03）

> 依据：`.codeartsdoer/specs/paper_reading_helper/spec.md`「增量 r11」（HP-01～06 / WS-01～05 / BS-01～07 / AP-01～08 / UF-01～05 / AT-01～06 / IQ-01～06 共 37 条 + V-R11-1~12）与 `design.md`「增量 r11」技术设计（四层模块架构 / route 状态机与 pr.view 显式迁移 / pr.bs.{batchId} 版本化批次状态 / 任务登记四态+lost / agent_panel grid 兄弟列 / papers 视图合并 / updated_at 后端约 6 行 diff / 三层测试组合）。
> 改动面：新增 `static/js/batch_state.js`、`static/js/task_registry.js`、`static/js/views/home.js`、`static/js/views/workspace.js`、`static/js/views/papers.js`、`static/js/components/agent_panel.js`、`tests_js/`（Node 断言三件）、`tests/test_r11_frontend_static.py`、`tests/r11_workspace_acceptance.py`、`tests/r11_screenshots/`（截图存证目录）；改造 `static/index.html`（删 sidebar 增 #app 骨架）、`static/js/main.js`（两层路由状态机）、`static/js/store.js`（pref 白名单扩展）、`static/js/context.js`（bus 键集扩展）、`static/js/views/{qa,card,compare,meta}.js`（参数化挂载与批次级状态接入）、`static/css/layout.css` 与 `static/css/components.css`（新栅格+抽屉+卡片）；后端仅 `app/repo.py`（save_batch 维护 updated_at）与 `app/batch_service.py`（list_batches 透出，合计约 6 行 diff）；**删除** `static/js/views/{overview,upload,agent,batches}.js` 四文件（逻辑分别迁入 papers.js / agent_panel.js / home.js）。
> **不改**：`app/agent_service.py` 与 r9 编排（五路路由/技能运行时/traces）、`web/handler.py`（api_agent 零改动）、PDF 解析 / 检索 / 翻译链路 / 模型客户端（r5/r8/r10 成果）、`app/{qa,card,compare,meta,ingest,tasks}.py` 服务本体、`static/js/api.js`（pollTask 原样）、`dom.js`/`fmt.js`/`components/` 既有组件、`views/{storage,settings,lexicon}.js`、`data/` 与素材、凭据与联网设置。
> 全程红线：
> - 既有 477 项自动化测试零回归且零改写（**唯一授权改动**：后端 updated_at 两处约 6 行；**唯一例外预案**：`tests/test_api_contract.py` 若对 batches 列表做精确键集断言，则随增量键同步 `updated_at` 并在交付说明显式登记，断言语义不动）；
> - 零构建零框架零包管理：全部新前端代码为原生 ES Module（不 import 第三方模块、不新增 package.json / node_modules / dist；`tests_js/` 仅用 Node 内置 `node:test`/`node:assert`，`test_zero_deps` 覆盖零误报）；
> - 不动面哈希基线：组 1 开始前对不动面文件计算并留存 SHA-256（供 8.6 终核），结构性零改动保证；
> - 双批次实测隔离验收纪律（用户硬性要求）：隔离类验收必须以两个不同批次的实际操作完成，不能只单批次检查；浏览器实际操作与截图不能由源码检查代替；未执行或无法验证项在交付说明显式标注「未验证」；联调全程使用独立测试数据目录；五篇素材 PDF 只读（验收前后 SHA-256 一致）；不自动联网、不修改凭据；全程不做 Git 提交或推送。
> 回滚方式：前端整体回滚＝还原 `static/` 目录（迁移时 `pr.view`/`pr.currentBatch` 保留不删，旧前端恢复后用户既有偏好无感可用；新增 `pr.route`/`pr.agentPanel`/`pr.bs.*` 键旧前端不读不写，残留无害）；updated_at 回滚＝revert `repo.py`/`batch_service.py` 两处小 diff（纯增量键，旧读方忽略）；无运行时开关（r11 前端模块零配置依赖，以文件还原为原子单位，与 r10 同口径）。
> 执行顺序：组 1（后端单点，独立可先行，design 1.1.3 G 依赖关系——完成后立即全量回归 477 项确认 updated_at 零破坏）→ 组 2 → 组 3 → 组 4 → 组 5 → 组 6 → 组 7 → 组 8；组内依赖：2.1→2.2→2.3、3.1→3.2、4.1 与 4.4 可并行（4.2 依赖 2.1 的 pr.route 白名单）、4.3 依赖 4.2、5.3 依赖 4.4；组 5 依赖 2/3/4，组 6 依赖 2/3/5，组 7 依赖 5/6（7.4 旧文件删除须在 7.1~7.3 与 6.1 全部完成且应用可运行后执行），组 8 依赖 1~7 全部完成。

## 需求覆盖映射

| 需求 | 任务组 | 需求 | 任务组 |
|------|--------|------|--------|
| HP-01 卡片列表五项信息 | 1、5 | AP-01 复用不重建 | 6、8 |
| HP-02 新建即入工作空间 | 5 | AP-02 面板形态（桌面） | 6 |
| HP-03 空态与加载失败 | 5 | AP-03 面板形态（窄屏） | 6 |
| HP-04 打开与删除区分 | 5 | AP-04 上下文显示 | 5、6 |
| HP-05 不默认进功能页 | 4 | AP-05 上下文注入不猜测 | 6 |
| HP-06 全局设置入口 | 4、5 | AP-06 上下文非授权 | 6、8 |
| WS-01 工作空间结构 | 4、5 | AP-07 结果进主区域 | 6、7 |
| WS-02 选项卡映射与合并 | 7 | AP-08 聊天隔离与保留 | 2、6 |
| WS-03 响应式布局 | 4、6 | UF-01 同服务同规则 | 7、8 |
| WS-04 面板不遮挡 | 4 | UF-02 防重复提交 | 3、6、7 |
| WS-05 返回首页保留状态 | 2、5 | UF-03 结果单源 | 8 |
| BS-01 隔离范围 | 2、7 | UF-04 不绕过门控 | 6、8 |
| BS-02 切换恢复 | 2、5 | UF-05 差异显式登记 | 8 |
| BS-03 真隔离（键寻址） | 2、7 | AT-01 提交即固定归属 | 3、6、7 |
| BS-04 版本化结构 | 2 | AT-02 任务登记四态 | 3 |
| BS-05 无凭据红线 | 2、8 | AT-03 切换不取消不重复 | 3、5 |
| BS-06 容量与删除清理 | 2、5 | AT-04 刷新恢复 | 3、5 |
| BS-07 刷新恢复 | 2、4、5 | AT-05 对象失效处理 | 2、3、7 |
| IQ-01 既有提示保留 | 6、7、8 | AT-06 结果呈现归属 | 3、6 |
| IQ-02 错误可理解 | 6、7 | V-R11-1~12 验证 | 1、8 |
| IQ-03 状态文字标签 | 5、6 | | |
| IQ-04 键盘与焦点 | 4、5、6 | | |
| IQ-05 视觉风格延续 | 4、5 | | |
| IQ-06 双语不回归 | 4、8 | | |

---

## 1. 后端 updated_at 单点增量（独立可先行）

### 1.1 repo.save_batch 统一维护 updated_at 并透出列表
- [x] 修改 `app/repo.py` 的 save_batch（当前第 48-49 行）：写入前 `batch["updated_at"] = clock.now_iso()`（+1 行；创建时与 created_at 同刻语义自洽；该函数是 batch.json 全部 5 个写入点——batch_service.py:36 创建、ingest_service.py:74/116/159/266 论文登记/解析失败/解析完成/论文移除——的唯一汇合处，单点维护全覆盖且未来新增写入点自动覆盖）；修改 `app/batch_service.py` 的 list_batches（当前第 49-61 行输出 dict）：增量键 `"updated_at": batch.get("updated_at") or batch.get("created_at")`（+1 行；旧批次数据 created_at 兜底零迁移；format_version 沿用「加键不升版」既有策略）。语义边界显式登记：updated_at＝批次内容结构最近变化时间，卡片/对比表生成写 cards/tables 目录不触碰 batch.json、不刷新该字段。验收：独立临时数据目录起服务——创建批次→上传 1 篇 PDF→移除该论文，每步后 GET /api/v1/batches 断言该批次 updated_at 变化、另一批次不变；手工构造无字段的旧结构 batch.json 断言列表输出 created_at 兜底值；批次详情接口自动含新键（增量兼容）。

### 1.2 不动面基线留存与既有 477 项回归
- [x] 执行（依赖 1.1）：①对不动面文件计算并留存 SHA-256 基线（供 8.6 终核）：`app/agent_service.py`、`web/handler.py`、`app/{qa_service,card_service,compare_service,meta_service,ingest_service,tasks}.py`、`core/` 全部、`infra/llm_client.py`、`static/js/api.js`、`static/js/dom.js`、`static/js/fmt.js`、`static/js/views/{storage,settings,lexicon}.js`、`static/js/components/{empty,confirm,toast,citation,bilingual}.js`（基线清单含文件名与哈希，落交付说明随附）；②全量运行既有 477 项测试。验收：477 项全绿；若 test_api_contract 精确键集断言冲突则仅同步该断言的 updated_at 增量键并显式登记（唯一例外预案），其余测试文件零改动；基线清单在案。

## 2. 批次级状态层（store.js 扩展 + batch_state.js）

### 2.1 store.js pref 白名单与批次动态键扩展
- [x] 修改 `static/js/store.js`（当前第 1-86 行 PREF_KEYS 白名单区）：白名单新增两个静态键 `pr.route`、`pr.agentPanel` 并支持 `pr.bs.` 前缀动态键匹配（isAllowedKey 扩展；既有五键语义不变）；批次键不参与既有 makeRoom 的「按白名单序删整键」策略（由 batch_state.js 三级驱逐接管，store 层仅放行注册）；批次键独立预算 256KB（在 1MB 总预算内划出份额）。验收：pref.set("pr.route", …) 与 pref.set("pr.bs.b_123", …) 读写放行；未登记键（如 pr.foo）仍被拒（红线 7.3.1）；pr.currentBatch/pr.sort/pr.expanded/pr.lastUploadHint 既有行为不变；正式用例归 8.1。

### 2.2 新建 batch_state.js：版本化 BatchState 存取核心
- [x] 新建 `static/js/batch_state.js`（零 DOM 依赖、storage 适配器可注入的纯 ES Module，node --test 可直接 import——L1 可测的结构性前提）：`getBatchState(batchId)`（读取 `pr.bs.{batchId}`→JSON 解析失败 / v 高于当前支持 / 结构校验失败→console.warn 诊断+回退默认结构 {v:1, tab:"papers", 空 selections/drafts/viewing/agent/tasks} 并回写修复，BS-04）；`updateBatchState(batchId, patch)`（内存缓存浅合并+字段级校验：tab 限五枚举 / selections 值须为真实 paper_id / drafts 按输入上限截断 ≤500 字+持久化）；`disposeBatchState(batchId)`（内存缓存+localStorage 整键删除）；`pruneBatchStates(liveBatchIds)`（孤儿批次键对账清理）；容量策略（256KB 批次份额）：写入遇 QuotaExceeded→①删孤儿键→②最旧批次整键删（保留当前 route.batchId）→③当前键 agent 聊天最旧优先按条删（保持数组可解析）→截断后重试一次，仍失败仅更新内存缓存（会话内有效降级，BS 异常 1）；localStorage 不可用时全程内存缓存降级无报错弹窗。验收：以注入 mock storage（内存 Map）自测——A/B 两键独立读写互不污染；v=2 回退默认不抛；JSON 损坏回退且 console.warn 被调用；聊天 201 条最旧被删且结构可解析；配额拒写注入→降级内存仍可读；存储值扫描无凭据键名（BS-05）；正式用例归 8.1。

### 2.3 声明式绑定与聊天/查看对象 helper
- [x] 同文件追加（依赖 2.2）：`bindDraft(batchId, key, textareaEl)`（挂载恢复 drafts[key]→input 事件实时写入，返回解绑函数）；`bindChecks(batchId, key, boxEls, validIds)`（挂载恢复勾选集合并过滤非真实 paper_id→change 事件同步，返回解绑函数）；`appendAgentMessage(batchId, message)`（AgentMessage 字段集固定构造：role/text/route/traceId/status/ts/resultTab；条数上限 200 且受批次字符预算约束，超限最旧优先截断）；`getAgentMessages(batchId)`；`setViewing(batchId, {card?, table?})` / `getViewing(batchId)`（查看对象写入与失效置空通道）。验收：bindDraft/bindChecks 双向同步（挂载恢复+事件写入+解绑后停止写入）冒烟通过；聊天仅存消息文本与 traceId 引用、不存业务结果实体（红线 7.3.3 结构级保证）；消息构造禁止自由扩展字段。

## 3. 任务登记模块（task_registry.js）

### 3.1 四态登记、查重与归属闭包固定
- [x] 新建 `static/js/task_registry.js`（依赖 2；零 DOM 依赖、pollTask/fetch 可注入的纯 ES Module）：`registerTask({batchId, taskId, action, paperIds, submittedAt})` 写入 BatchState.tasks（TaskEntry 字段集固定：taskId/action/paperIds/submittedAt/status/resultRef/failureNote；上限 32 条，超出移除最旧终态条目）；`hasActiveTask(batchId, action, paperIds)`（查重键＝同 action+排序后论文集合，状态为 submitted/running 即命中——查重在先 UF-02）；`updateTaskEntry(batchId, taskId, patch)` 四态推进（submitted/running/completed/failed，外加恢复失败标注 lost）；`listBatchTasks(batchId)` 只读视图；**归属固定（AT-01 硬约束）**：提交方在 post() 调用前将 batchId/paperIds 固化为局部常量，登记写入、轮询 onUpdate、终态结果处理全部使用闭包值，任何路径不读 route/appState（L1 用例注入可变 route 引用验证不受污染）。验收：四态与 lost 五值枚举；同集合查重命中、不同集合不误伤；32 条淘汰最旧终态；正式用例归 8.1。

### 3.2 刷新恢复轮询与 lost 标注
- [x] 同文件追加（依赖 3.1）：`resumeBatchTasks(batchId, hooks)`——对登记中 submitted/running 条目重建 pollTask 轮询（hooks: {onUpdate(batchId, entry), onTerminal(entry)}，返回 cancel()）：首轮 GET /api/v1/tasks/{tid} 已终态→直接收编不再轮询（AT 异常 1）；404/E_NOT_FOUND→登记标 lost＋提示重新发起（AT 异常 2，无限轮询防线）；pollTask reject→登记标 failed（原因「轮询中断」）不重试；恢复为串行（逐个 await 首轮再并发轮询，防多任务恢复风暴）；切换批次时 cancel 轮询句柄但登记保留（AT-03：切换不取消任务本体，返回所属批次时重建轮询、状态连续）。验收：mock fetch 注入自测——首轮终态收编不二次轮询、404→lost、reject→failed、cancel 后登记仍在；正式用例归 8.1。

## 4. 两层路由与页面骨架（main.js + index.html + layout.css）

### 4.1 index.html 骨架改造
- [x] 修改 `static/index.html`（当前 34 行）：删除 sidebar/nav 区块，主体改为 `header.topbar`（保留 brand+status-area，新增「设置」入口按钮，键盘可达）＋ `div#app`（路由渲染容器，替代原 #main；class 随 page 切换 app-home/app-workspace/app-settings）＋ 保留 `#toast-root`/`#modal-root`；script 模块入口与静态版本引用机制不变。验收：文件含 #app 容器且无 sidebar/nav 元素（L2 断言口径）；toast/modal 组件挂载点不变（既有组件零改动可用）。

### 4.2 main.js route 状态机与旧 pref 显式迁移
- [x] 改造 `static/js/main.js`（当前 328 行；依赖 2.1 的 pr.route 白名单）：文件头部集中定义路由常量（页面枚举 home/workspace/settings、旧视图→route 迁移映射表——单点可调 spec 5.4.2）；实现并导出纯函数 `createRoute(page, batchId, tab)`、`normalizeRoute(candidate)`（非法字段回默认；page=workspace 时 batchId 必填）、`migrateLegacyPrefs()`（读 pr.route 命中且合法直接用；否则读 pr.view+pr.currentBatch 按映射表组装并写 pr.route：overview/upload→{workspace,papers}、agent→{workspace,qa}、qa/card/compare/meta→{workspace,对应 tab}、batches→{home}、storage/settings/lexicon→{settings}、映射不到→{home}；**旧键保留不删**——回滚兼容，新代码此后不再读写 pr.view）；导航函数 `navigate(target)`（route 对象 | 旧视图字符串兼容映射——存量 storage/settings/lexicon/statusbar 调用点平滑过渡，未映射值落 home 不白屏）、`goHome()`/`openBatch(batchId, tab?)`/`switchTab(tab)`/`openSettings(sub?)`；route 变更即时写 pr.route；启动恢复：migrateLegacyPrefs→normalizeRoute→page=workspace 时 GET /api/v1/batches/{batchId} 探测（E_NOT_FOUND→清 route.batchId 落 home，HP-05）→按页分发；渲染循环沿用 navToken 令牌防过期挂载与 cleanup 串行回收；健康轮询（303-310 行）与全局错误处理沿用仅分发目标改变；模块顶层副作用以 `typeof window` 守卫包裹保证 node --test 可 import 纯函数（若 import 链其他模块在 Node 下不可执行，则将 route 纯函数抽至 `static/js/route_core.js` 并在交付说明登记模块清单偏差）；bus 键集扩展（getRoute/goHome/openBatch/switchTab/openSettings 五键经 configureBindings 受控注入，`static/js/context.js` 8-13 行逐键赋值白名单同步扩展，既有 4 键语义不变）；删除 NAV 11 视图平铺定义（34-48 行）。验收：pr.view 各枚举迁移逐项正确、非法值落 home、迁移后 pr.view 保留（L1 正式用例）；浏览器冒烟——带旧 pr.view 刷新进入正确页面、无 pr.route 时落首页、navigate("settings") 字符串经映射直达设置页；快速连续导航无过期挂载（navToken 行为不变）。

### 4.3 设置页分发与来源层级记忆
- [x] 在 `static/js/main.js`（依赖 4.2）：page=settings 分发——挂载 storage/settings/lexicon 三视图（mount 签名不变零改动），设置页内部提供三子页切换导航（沿用既有列表样式语言）；`openSettings(sub?)` 记录内存 returnRoute（来源 route 快照），设置页「返回」按 returnRoute 恢复来源层级（首页或原批次工作空间原选项卡，HP-06）；设置页本身不持久化——刷新自 settings 落回 pr.route 指向页（HP-05 语义）。验收：从首页与从工作空间各自进入设置再返回均回到来源层级，工作空间返回后选项卡/状态恢复（WS-05 口径）；刷新自设置页落回 route 指向页；三子页功能行为与重构前一致（视图零改动的直接推论，手动冒烟核对）。

### 4.4 layout.css 新 grid 骨架与防溢出链
- [x] 改造 `static/css/layout.css`（当前 198 行；可与 4.2 并行）：body 改 `grid-template-rows:56px minmax(0,1fr); grid-template-columns:100%`（topbar 跨列保留；sidebar 栅格与 ≤1024px sidebar 折叠规则删除）；`#app { overflow:auto; min-width:0 }`（home/settings 单列文档流）；`.app-workspace { display:grid; grid-template-rows:auto auto minmax(0,1fr); grid-template-columns:minmax(0,1fr) var(--agent-w,340px); overflow:hidden; min-width:0 }`（两行两列：ws-topbar/ws-tabs 跨列、ws-main 第 1 列 overflow:auto、agent-panel 第 2 列）；折叠态 `.is-collapsed`（列宽 0+面板 display:none）＋主区右侧浮出「展开助手」把手；调宽把手 pointerdown/move 拖拽实时写根元素 `--agent-w` 内联变量、pointerup 持久化 `pr.agentPanel`（宽度夹取 [280,560]px；宽度以 grid 列宽参与布局而非 overlay——WS-04 结构性保证）；≤1024px：agent-panel 转 fixed 遮罩抽屉（transform:translateX(100%)+.is-open+.drawer-mask，DOM 不销毁仅 class 切换）；375px 无横向溢出保证：主链全部 minmax(0,1fr)+min-width:0（沿用既有防溢出模式）、.ws-tabs overflow-x:auto 窄屏横滚；CSS 变量体系与既有设计语言沿用（IQ-05，不引入外部组件库）。验收：桌面端面板默认可见、折叠/展开/拖宽生效且主区域自适应收窄（核心控件始终可见 WS-04）；≤1024px 面板转抽屉且遮罩显示；375px 视口无整页横向滚动条（冒烟，正式归 8.5 V-R11-11）；既有 topbar/status 样式不回归。

## 5. 批次首页与工作空间容器

### 5.1 新建 views/home.js：批次卡片化首页
- [x] 新建 `static/js/views/home.js`（数据流迁移自 batches.js 55-160 行：load/POST 列表/emptyState/errorState({onRetry}) 分支原样迁移）：卡片列表（复用 .section-grid 栅格+.batch-card 面板变体）——每卡五项信息：批次主题、论文数量、解析状态（含处理中/失败徽章）、最近使用时间（后端 updated_at，值为 created_at 兜底时文案标注）、「打开批次」主操作按钮（btn-primary）；卡片整体 tabindex="0"+role="button"+keydown Enter 打开（HP-01 键盘）；新建批次表单（主题必填、≤50 字就地校验不发请求——沿用既有校验；创建成功→openBatch(batchId,"papers") 直达论文管理选项卡 HP-02）；删除按钮 btn-danger+confirmDialog 二次确认说明影响范围（HP-04），确认删除成功→disposeBatchState(batchId) 清理批次级状态+pruneBatchStates 对账+刷新列表（BS-06）；列表加载失败错误态+重试不缓存半成品、无批次引导空态（HP-03）；页面含「设置」全局入口按钮（openSettings，HP-06）；首页加载后以列表对账调 pruneBatchStates(liveBatchIds)（孤儿键清理）。验收：冒烟——多批次卡片五项信息齐备、可聚焦可回车打开；空主题/超长主题就地报错不发请求；删除走确认且 localStorage 的 pr.bs.{bid} 不再存在；服务停机时错误态+重试可用不白屏（正式归 8.5）。

### 5.2 新建 views/workspace.js：工作空间容器枢纽
- [x] 新建 `static/js/views/workspace.js`（依赖 2/3/4；核心枢纽）：文件头部集中定义三个常量（选项卡清单 papers/qa/card/compare/meta、选项卡→视图模块映射、选项卡标签文案——单点可调 spec 5.4.2）；挂载流程：加载批次详情（GET /api/v1/batches/{bid}，E_NOT_FOUND→goHome 清 route 兜底）→渲染顶栏第一层（「返回首页」goHome+批次主题+论文数量/解析状态徽章）→选项卡行 tablist（role="tablist"/tab/aria-selected，面板区 role="tabpanel"+aria-labelledby，IQ-04）→中央主区域（初始选项卡取 route.tab 或 BatchState.tab 再缺省 papers；switchTab 写 BatchState.tab 并重挂主区域视图）→右侧创建 Agent 面板实例（createAgentPanel+panel.mount，面板容器在主区域外——选项卡切换仅主区域 replaceChildren、面板永不随选项卡销毁 AP-08 结构性保证）→resumeBatchTasks 恢复在途任务轮询（AT-04）；上下文发布通道：switchTab、主区域视图 reportViewing/reportSelections 上报时调 panel.setContext({batchId, topic, tab, viewing, selections})（AP-04 信号源）；ctx 注入：主区域视图统一 mount(container, ctx)，ctx={batchId, workspace:{switchTab, reportViewing, reportSelections}}——视图不再读 bus.getBatchId（BS-03 代码级前提）；批次切换＝workspace 整体重建（cleanup 串行回收旧视图与面板，加载目标批次状态与聊天）。验收：冒烟——进入批次 A 顶栏主题/论文数/选项卡/面板上下文全部属于 A（V-R11-2 口径）；switchTab 记忆按批次（A 停 qa、B 停 papers，往返恢复）；面板在选项卡切换间不销毁（聊天保留 V-R11-6 口径）；批次缺失时自动回首页无报错残留。

### 5.3 components.css 卡片与选项卡组件样式
- [x] 修改 `static/css/components.css`（当前 636 行；依赖 4.4/5.1/5.2）：新增 `.batch-card`（.panel 变体：圆角/阴影/悬停边框过渡，沿用既有组件语言与 CSS 变量）；`.ws-tabs` 选项卡 tablist 样式（aria-selected 对应视觉态、窄屏横滚）；面板组件类（上下文头部、消息卡、把手按钮、drawer-mask 遮罩）；任务四态文字徽章沿用 fmt.js 码表 badge 体系（IQ-03 不依赖颜色）；**零触碰**既有双语堆叠规则（≤1279px）与 citation/bilingual 组件类（IQ-06 红线）。验收：首页卡片栅格 auto-fit minmax(280px) 响应式换行；选项卡选中态非仅颜色（有形状差异）；既有组件视觉零回归（打开旧卡片/表格页面比对）。

## 6. Agent 常驻面板（components/agent_panel.js）

### 6.1 面板组件本体：形态、上下文与聊天存取
- [x] 新建 `static/js/components/agent_panel.js`（依赖 2/5.2；渲染函数整体迁移自 views/agent.js 122-174 行 renderAgentResponse 等五个函数——行为零改动）：`createAgentPanel({onNavigateTab})`→实例（panel.mount(containerEl) 一次性挂载 / panel.setContext({batchId, topic, tab, paperScope}) 头部即时显示批次与论文范围 AP-04 / panel.appendMessage / panel.getDraft/setDraft / panel.setVisible(collapsed) 折叠态切换并持久化 pr.agentPanel）；桌面形态：默认可见、可折叠（折叠仅隐藏聊天区 DOM 保留，展开即恢复 AP-02）、拖宽把手（联动 4.4 样式）、聊天区 .agent-log 独立滚动与主区域解耦；发送行为：组装 `{batch_id: 闭包批次（setContext 固定）, text: 输入, paper_ids?: 上下文快照论文范围, trigger_source: "natural_language"}`→既有 api POST /api/v1/agent（AP-01 复用不重建，无新增端点）；上下文组装规则（AP-05）：viewing 单篇→[该篇]；qa/compare 勾选→勾选集合；范围不可确定→省略 paper_ids 走 r9 澄清口径（不猜测由服务端口径保证）；rejected/clarification 分支渲染原样迁移；聊天记录 getAgentMessages/appendAgentMessage 按 batchId 存取（AP-08 批次隔离）；输入草稿会话内保留；错误以 describeError 可读文案进入聊天流（AP 异常 2，无 [object Object]）。验收：冒烟——面板头部随批次/选项卡切换显示正确上下文（V-R11-2 面板侧）；折叠再展开聊天与输入区完整保留；A/B 批次各自聊天隔离（V-R11-4 口径）；查看单篇论文时「帮我速读这篇」结构化指向该篇（AP-05）；发送失败时草稿保留供重试。

### 6.2 面板任务链路与「查看结果」入口
- [x] 同文件追加（依赖 3/6.1）：running 响应（202+task_id）→hasActiveTask 查重在先→registerTask 登记→pollTask 轮询（onUpdate 推进登记状态）→终态 GET /api/v1/traces/{tid} 回读结果渲染（行为迁移自 agent.js 213-243 行）；任务终态且产出速读卡/对比表→消息卡内嵌「查看结果」按钮→onNavigateTab("card"|"compare") 回调（workspace 注入：跳转本批次对应选项卡并定位 viewing 对象，AP-07——禁止结构化结果仅挤在聊天小窗）；AT-06 归属呈现：终态回调检查闭包 batchId 与当前 route.batchId——相同→更新对应选项卡+提示；不同→仅更新登记状态+轻提示 toast（「批次 X 的任务已完成」），不抢占当前界面；面板常驻不引入周期性轮询（健康轮询沿用、任务轮询事件驱动，spec 5.1.2 红线）。验收：冒烟——经面板触发速读完成后卡片出现在本批次速读卡选项卡且面板出现可跳转入口（AP-07）；A 任务完成时用户位于 B——B 界面不被覆盖仅登记更新+toast（V-R11-5 浏览器侧口径，正式归 8.5）；任务进行中重复提交被查重拒绝（UF-02 面板侧）。

### 6.3 窄屏抽屉形态
- [x] 同文件与 components.css 配合（依赖 4.4/6.1）：≤1024px 面板转遮罩抽屉——工作空间顶栏第二层「助手」按钮控制开合（aria-expanded 同步）；开合仅 class 切换（.is-open）DOM 与聊天状态零销毁（AP-03）；抽屉按模态语义：遮罩点击/Esc 关闭、打开时焦点移入面板、关闭后归还触发按钮（IQ-04）。验收：375px 视口抽屉开合聊天连续（收起再展开内容完整）；Esc 与遮罩点击关闭生效且焦点归还；无整页横向溢出（正式归 8.5 V-R11-11）。

## 7. 视图接入与旧文件清理

### 7.1 新建 views/papers.js：论文管理选项卡（合并 overview+upload）
- [x] 新建 `static/js/views/papers.js`（吸收 overview.js 297 行+upload.js 243 行全部逻辑；mount(container, ctx) 签名）：上传区在上、论文状态列表在下同屏呈现；上传行为逐项等价迁移——validateFiles 初筛（类型/大小/数量）、串行上传循环、进度提示、duplicated 重复提示、lastUploadHint 偏好沿用；**行为差异（显式）**：上传成功后不再 bus.navigate("overview") 跳视图，改为原地刷新论文状态列表（WS-02 行为等价口径：初筛/进度/重复提示不变）；论文状态列表：状态徽章、处理中 2s 轮询（沿用既有）、重解析、移除（既有确认流程）；ctx.batchId 取代 bus.getBatchId（overview.js:13 / upload.js:32 两处清零）；无批次 emptyState 分支删除（工作空间必有批次）。验收：上传 PDF 行为与重构前一致（初筛/进度/重复提示逐项核对）；上传完成原地刷新不跳转；解析状态轮询与重解析/移除可用；正式归 8.2 断言。

### 7.2 qa/card/compare/meta 四视图参数化挂载与状态接入
- [x] 修改 `static/js/views/qa.js`（第 139 行 bus.getBatchId、227-248 行 sessionId/草稿/勾选区域）、`card.js`（第 161 行、98-158 行 select 区域）、`compare.js`（第 152 行）、`meta.js`（同构）（依赖 2.3/5.2）：mount 签名扩展为 mount(container, ctx)，batchId 一律取 ctx.batchId（**四文件 bus.getBatchId() 调用清零——BS-03 代码级断言项**）；批次级状态接入：qa 草稿与勾选经 bindDraft("qa")/bindChecks("qa")（BS-01，切选项卡/批次恢复）；card 当前查看 select 恢复 BatchState.viewing.card、compare 恢复 viewing.table 直读既有表；各视图 viewing/selections 变化经 ctx.workspace.reportViewing/reportSelections 上报（面板上下文信号源）；overview.js 44-48 行 handleMissing（E_NOT_FOUND）兜底改为 goHome 清 route；视图内业务请求与响应渲染零改动（IQ-01：引用回查/译文/导出/降级提示原样保留）；qa 每次挂载新 sessionId 机制沿用（qa 记录查询行为不变）。验收：四文件源码无 bus.getBatchId（L2 断言）；A/B 批次草稿勾选往返恢复（V-R11-3 视图侧口径，正式归 8.5）；qa 问答/卡片查看/对比表/元数据功能冒烟不回归。

### 7.3 card/compare 提交点接入任务登记与防重复
- [x] 修改 `static/js/views/card.js`（generateViaAgent 区域 269-299 行）与 `compare.js`（264-290 行）（依赖 3/7.2）：生成提交前 hasActiveTask(batchId, action, paperIds) 查重在先（命中则禁用+提示，UF-02）；提交成功（202+task_id）即 registerTask，batchId/paperIds 在 post 调用前固化为局部常量（AT-01）；轮询 onUpdate 推进登记状态；终态结果处理按 AT-06 归属（闭包批次＝当前批次→更新视图+提示；否则仅更新登记+轻提示）；generateDirect 直连回退路径同样登记查重（双路径同口径 UF-01）；按钮 disabled 防重复保留（与登记查重双保险）；对象失效联动（论文移除/重解析版本变化）沿用后端既有口径，登记按 AT-05 标注失败或失效原因不静默丢弃。验收：速读任务进行中连续点击生成按钮仅一个在途任务（UF-02 浏览器口径，正式归 8.5）；任务执行中切批次再回——登记状态连续未被取消未重复提交（AT-03 浏览器口径）；直连与 Agent 双路径生成结果同批次同论文有效卡唯一（V-R11-8，正式归 8.3/8.5）。

### 7.4 删除旧视图文件与死代码清理
- [x] 删除四个旧文件（依赖 7.1/7.2/6.1 全部完成且应用可运行）：`static/js/views/overview.js`、`upload.js`（逻辑已并入 papers.js）、`agent.js`（渲染函数已迁入 agent_panel.js）、`batches.js`（已重写为 home.js）；全仓检索确认无残留 import/引用（main.js 视图导入表同步收敛）。验收：四文件不存在（L2 断言）；页面加载无模块 404/引用错误；浏览器全功能冒烟通过（首页→工作空间→五选项卡→面板全链路可操作）。

## 8. 测试建设、双批次验收与交付收尾

### 8.1 L1：Node 纯逻辑断言（tests_js/）
- [x] 新建 `tests_js/batch_state.test.js`、`tests_js/task_registry.test.js`、`tests_js/route_migration.test.js`（node:test+node:assert 内置库，零依赖零构建；被测模块经 storage/fetch/pollTask 注入实现 Node 可测——组 2/3 的结构性前提）：batch_state 用例——默认结构 / A/B 键隔离 / dispose 删后回默认 / v 高版本与 JSON 损坏回退+console.warn / 聊天 201 条最旧截断且可解析 / 配额拒写降级内存 / 源码与存储值无凭据键名（BS-05）；task_registry 用例——四态推进 / 查重同集合命中不同集合不误伤 / 32 条淘汰最旧终态 / 首轮终态收编 / 404→lost / reject→failed / **归属固定**（提交后切换 mock route，回调仍写入源批次键，AT-01/AT-06）；route 迁移用例——pr.view 全枚举逐项映射 / 非法值落 home / 迁移后 pr.view 保留（兼容性 5.5.1）。运行方式：`node --test tests_js/`（Node 26.14.0 内置 test runner 自动发现 *.test.js）。验收：`node --test tests_js/` 全绿退出码 0；tests_js/ 无 package.json/node_modules（test_zero_deps 零误报）；隔离与归属固定两项用例在缺陷代码上可复现失败（锚点有效性）。

### 8.2 L2：Python 静态结构断言
- [x] 新建 `tests/test_r11_frontend_static.py`（沿用 test_translation_performance.py 233-245 行静态扫描 _read 模式，unittest 风格）：断言 index.html 含 #app 且无 sidebar/nav；main.js 含 createRoute/normalizeRoute/migrateLegacyPrefs 与路由常量集中定义；store.js 含 pr.route/pr.agentPanel/pr.bs. 前缀白名单扩展；layout.css 含 .app-workspace/.agent-panel/.is-collapsed/.drawer-mask 与 1024px 媒体查询；components.css 含 .batch-card；qa/card/compare/meta 四视图不再出现 `bus.getBatchId()`（真隔离代码级断言）；views/overview.js、upload.js、agent.js、batches.js 四文件不存在；新增 JS 文件（batch_state/task_registry/agent_panel/home/workspace/papers）源码不含凭据键名（api_key/token/authorization/password）与白名单外 fetch 域。运行方式：`python -m unittest tests.test_r11_frontend_static`。验收：全部断言通过；断言失败信息可定位到文件与关键串。

### 8.3 L3：HTTP 双批次隔离验收脚本建设
- [x] 新建 `tests/r11_workspace_acceptance.py`（依赖 1~7；沿用 agent_acceptance.py 1-70 行模式：`--data-dir` 独立临时目录 / `--materials` 素材目录三级解析回落 / 随机空闲端口 / 分步报告+素材 SHA-256 前后比对）：场景序列——S1 subprocess 起服务（独立数据目录，素材只读）；S2 建 A、B 两批次；S3 A 上传 2 篇真 PDF 至解析 readable；S4 **updated_at 隔离**：上传前后 GET /api/v1/batches 断言 A 的 updated_at 变化且 B 不变；S5 A 经 POST /api/v1/agent（action=speed_read、trigger_source=button）提交→202+task_id→轮询 GET /api/v1/tasks/{tid} 至终态；S6 读 A 的卡片接口断言卡片归属 A；S7 B 的卡片列表断言零变化（双批次隔离服务端侧）；S8 trace 归属：查询 traces 断言该 trace 的 batch_id=A（V-R11-7）；S9 A 提交越界请求（如全文翻译类表述）断言 rejected 且 trace 状态 rejected（V-R11-12）；S10 A/B 各自 POST /api/v1/qa 提问（不同论文 scope）断言结果互不包含对方论文引用（V-R11-5 服务端侧）；S11 双路径同源：A 同一论文分别经 agent 入口与直连 POST /papers/{pid}/card 生成→卡片列表该论文有效卡唯一（V-R11-8/UF-03）；S12 收尾：素材 SHA-256 前后一致、项目 data/ 零变化、输出断言汇总与分步报告 JSON。验收：`python -m tests.r11_workspace_acceptance --data-dir <tmp> --materials <素材>` 独立可执行；十二步判据齐全；报告含每步结论与失败诊断信息。

### 8.4 L3 独立数据目录执行
- [x] 执行（依赖 8.3）：以五篇 PDF 素材（`C:\Users\Administrator\Documents\ChatGPT\课程实践`，只读）与项目外独立临时数据目录运行 L3 全场景。验收：S1~S12 全部判据通过（V-R11-1/5/7/8/12 自动化项全过）；素材前后 SHA-256 清单一致；项目 data/ 文件清单零变化；全程零联网外发。

### 8.5 人工浏览器双批次清单与截图（V-R11 人工项）
- [ ] 执行（依赖 7.4/8.2；真实浏览器操作，**不得以源码检查代替**——验证纪律）：起服务（独立数据目录）后按双批次脚本化步骤表操作——①首页新建批次 A→上传素材 2 篇→切问答选项卡输入草稿「P1 的方法」并勾选 P1→A 经面板发送一条 Agent 对话→返回首页；②新建批次 B→上传另外 2 篇→B 输入不同草稿勾选不同论文→B 与 Agent 对话一句→B↔A 往返切换断言各自草稿/勾选/聊天/选项卡完整恢复且零继承（V-R11-3/4）；③A 经面板触发速读→任务执行中切到 B 断言 A 的结果不污染 B 任何界面与状态→回 A 经「查看结果」入口跳转速读卡选项卡（V-R11-5 浏览器侧）；④顶栏切换选项卡后回原选项卡断言面板聊天与草稿保留（V-R11-6）；⑤A 问答选项卡刷新页面断言批次/选项卡/草稿/勾选/聊天恢复（V-R11-10）；⑥执行引用回查、译文生成、导出、离线降级流程断言行为与重构前一致（V-R11-9）；⑦桌面（≥1280px）与窄屏（DevTools 视口 375px）两轮操作：无遮挡、无整页横向溢出、抽屉开合聊天连续、带译文速读卡逐条对应堆叠（V-R11-11）；⑧仅键盘从首页打开批次并完成一次提问全程焦点可见（IQ-04 抽查）。截图采集：每验证项留存桌面与窄屏各一张，存 `tests/r11_screenshots/`（命名 `V-R11-{n}_{desktop|375px}.png`，验证纪律证据）；未执行项在交付说明标注「未验证」。验收：V-R11-2/3/4/5(浏览器侧)/6/9/10/11 人工清单逐项通过；截图文件齐备且内容与验证项对应；**双批次均实际操作（A、B 各自完整走查，非单批次检查）**。

### 8.6 全量回归、不动面终核与交付收尾
- [x] 收尾（依赖 8.1~8.5）：①按红线顺序执行（design 2.6.5）——`node --test tests_js/`→`python -m unittest tests.test_r11_frontend_static`→L3 独立数据目录（8.4）→全量 pytest（既有 477 项+r11 新增全部通过；既有测试零改写，除 1.2 登记的例外预案）→人工浏览器清单（8.5）；②test_zero_deps 通过（tests_js/ 与新增文件零误报）；③不动面终核——1.2 留存的 SHA-256 基线逐一复核一致（agent_service.py/handler.py/服务本体/解析/检索/翻译/llm_client/既有组件等）；素材与项目 data/ 前后清单+哈希零变化；未修改 API 密钥与联网设置；全程未做 Git 提交或推送；④UF-05 差异显式登记——交付说明登记直连 qa（无 trace 留痕）与 Agent qa（经编排层留痕）的共性行为与差异边界（共用规则显式化，禁止前端硬编码掩盖）；⑤未验证项处理——人工清单与 L3 未执行/未通过项显式标注「未验证」及原因（禁止留空或伪造）；⑥交付汇报按偏好要点简洁说明（页面结构、状态保存方式、文件清单、测试证据、限制）。验收：回归执行顺序与结果记录在案；全部红线复核通过；验收报告无空白项；未验证项如实标注。
---

# 增量 r12：模型优先意图判断（规则兜底）编码任务（阶段 16，2026-12-03）

> 依据：`.codeartsdoer/specs/paper_reading_helper/spec.md`「增量 r12：模型优先意图判断（规则兜底）需求规格」（AR-33～AR-44 + VR-01～04 + 范围外 8 项 + 对 r9 的修订声明：AR-04 正式启用 model 分支、AR-05 细化为 AR-43）与 `design.md`「增量 r12」技术设计（1.1.3 A～E 五模块分组 / 2.1.3 意图判断两级状态机 / 2.3 D1～D9 关键决策 / 2.4 提示词全文草案 / 2.5 解析校验四步管线与 reconcile 五条裁决 / 2.6 编排层实现与 steps 标注规则 / 2.7 agent_info 声明 / 2.8 测试策略 / 2.10 风险与三级回滚）。
> 改动面：新增 `core/agent/intent_model.py`（build_user_message / parse_model_intent / reconcile 纯函数模块，零 app/infra 依赖）与 `tests/` 三件（`test_agent_intent_model.py`、`test_agent_intent_model_flow.py`、`r12_intent_model_acceptance.py`）；改造 `app/agent_service.py`（新增 `AgentSession._judge_intent` 两级链私有方法、dispatch 意图段 185-190 行单级调用替换为两级调用、模块常量 `INTENT_MODEL_ENABLED` 子闸、agent_info 的 intent_judge 由静态常量改动态两级声明）；微增量 `core/agent/intent.py`（+`extract_paper_refs` 公开包装函数，judge 主链行为与 OUT_OF_SCOPE_PATTERNS 词表零变化）。
> **不改**：`infra/llm_client.py`（complete 固定三参签名 / 3s 超时 / 3000 字截断原样沿用——r5/r8/r10 成果，超时预算 D1 决策：3s < 5s 预算单调满足，不传参不包线程）、`web/handler.py`（api_agent 校验透传与路由契约零改动）、`static/` 全部（agent_panel.js 发送结构 AP-05 原样复用，前端零改动面）、`core/agent/intent.py` judge 主链与词表（零扩张——test_out_of_scope_superset_of_qa_service 自动满足）、`app/trace_store.py`（trace 字段结构零变化：仅 intent.judge_method 取值域 {rule}→{rule, model} 与 steps 自由数组追加元素，属取值扩展非结构变化）、其余 app 服务本体与 PDF 解析 / 检索 / 翻译链路。
> 全程红线：
> - 既有 489 项自动化测试零回归且零改写（新增用例只以新增文件加入；**四项锁定用例零改写**：`test_judge_method_always_rule`——judge() 纯函数输出恒 "rule"，模型判断不在纯函数内、`test_agent_info_meta`——测试环境默认离线 method="rule" 兼容、`test_single_agent_no_agent_to_agent_calls`——agent_service.py 中 "dispatch_agent" 字符串计数恒 1，r12 改动含注释均不得新增该字符串、`test_offline_mode_labelled_rule`——离线 steps/intent_payload 与 r11 基线逐条一致，见 design 2.8.2 基线红线）；
> - 离线零外发（AR-35 红线）：enabled 门检查在 complete 调用之前（复刻 _assist_flow 先例），**禁止「先调后回退」**；离线路径模型调用计数=0、steps 零追加、路由结果与 r11 基线逐条一致；
> - 越界词表前置不调模型（AR-36 安全红线不降级）：词表命中 → 直接拒答且 complete 计数=0、judge_method="rule"；模型仅作第二道防线（词表未命中而模型判 out_of_scope 同样拒答），**模型只能增加拒绝，不能减少拒绝**；
> - 外发内容最小化（AR-42）：仅四类内容（用户请求文本 / 封闭枚举 / 论文 ID 清单 / 面板结构化信号，标题为 ID 的可读化伴生物属清单维度），≤3000 字由 _build_payload 既有截断兜底；steps 仅落短枚举与细则词、不落模型原始响应全文；
> - 失败不重试（AR-34，对齐 _assist_flow 既有降级口径）；意图调用与 _assist_flow 归纳调用独立门独立预算（D9，路由前/路由后互不影响）；
> - 不动面哈希基线：组 1 开始前对不动面文件留存 SHA-256（供 5.3 终核）；五篇素材 PDF 与项目 `data/` 只读（验收前后 SHA-256 一致）；不修改 API 密钥与联网设置；全程不做 Git 提交或推送。
> 回滚方式：三级（design 2.10.2）——①子闸 `INTENT_MODEL_ENABLED=False`（agent_service.py 模块常量，秒级回滚：意图判断整体退回 r11 单级规则链——模型调用 0 次、steps 零追加、judge_method 恒 "rule"、agent_info 回落 rule_only，与 AGENT_ENABLED 总闸构成两级嵌套且总闸独立生效）；②文件回滚（revert app/agent_service.py 全部改动 + 删除 core/agent/intent_model.py 与三个新测试文件 + intent.py 公开包装按最小 diff 原则随删，保留亦无副作用）；③零数据残留（r12 无 schema 变化、无 service.json/model.json 键增删，历史 trace 中 judge_method="model" 与 intent_model steps 元素对旧读者为自由字段，残留无害）。两级闸均不进 service.json / 设置页（对齐 r11「以文件还原为原子单位」口径）。
> - 实施登记（2026-12-03 执行时）：① test_s16 在执行中发现未显式 monkeypatch INTENT_MODEL_ENABLED（子闸回滚核验暴露的唯一缺口），已修正为显式 patch——「模型路径用例不依赖模块默认值」规范补齐；② s8 场景（「这5篇」在仅 2 篇可读批次）按 R1 显式指向不可变降级规则链（行为正确：文本指向 5 篇但批次不可读 3 篇），断言口径调整为 route ∈ {comparison, clarification}；③ 5.2 在线段 result=PASS 已含全部六话术 judge_method=model 证据（报告 r12_off_vr97glcq）。
> 执行顺序：组 1 → 组 2 → 组 3 → 组 4 → 组 5；组内依赖：1.1 基线留存最先执行、1.2～1.6 依次推进（1.4～1.6 依赖 1.3 骨架），2.2～2.4 依赖 2.1，3.1 可与组 2 收尾并行（均在 agent_service.py 内、建议串行避免同文件冲突）、3.2 冒烟核验依赖 2.1/3.1 生效、其完整回滚回归并入 5.3，4.2 依赖组 2/3 全部完成，5.2 依赖 5.1，5.3 依赖 1～5 全部完成并按 design 2.8.4 回归红线顺序收尾。

## 需求覆盖映射

| 需求 | 任务组 | 需求 | 任务组 |
|------|--------|------|--------|
| AR-33 模型优先意图判断 | 1、2 | AR-39 后置校验不放宽 | 2、4 |
| AR-34 失败不重试降级链 | 2、4 | AR-40 judge_method 如实标注 | 2、4 |
| AR-35 离线零外发红线 | 2、4、5 | AR-41 耗时预算与外发字数 | 2、4 |
| AR-36 越界词表前置双防线 | 2、4、5 | AR-42 外发内容最小化 | 1、2、4 |
| AR-37 封闭枚举与失败可判定 | 1、4 | AR-43 元信息如实声明 | 3、4 |
| AR-38 论文指代消解不猜测 | 1、2、4 | AR-44 兜底路径无网络依赖 | 1、4 |
| VR-01 在线 mock 七场景 | 4 | VR-03 离线零外发回归 | 4、5 |
| VR-02 真实模型六话术 | 5 | VR-04 存量基线 489 项 | 1、4、5 |

---

## 1. 意图模型纯函数模块（core/agent/intent_model.py + intent.py 微增量）

### 1.1 不动面基线留存与 489 项基线确认
- [x] 执行（最先执行，为 5.3 终核留存依据）：①对不动面文件计算并留存 SHA-256 基线清单（文件名+哈希落交付说明随附）：`infra/llm_client.py`、`web/handler.py`、`app/trace_store.py`、`app/config_service.py`、`app/qa_service.py`、其余 app 服务（qa/card/compare/meta/ingest/batch/repo/tasks/translate 等）、`static/` 全部（含 `static/js/components/agent_panel.js`）、`core/` 除 `core/agent/` 外全部；②全量运行既有 489 项测试确认全绿基线，并记录四项锁定用例（test_judge_method_always_rule / test_agent_info_meta / test_single_agent_no_agent_to_agent_calls / test_offline_mode_labelled_rule）的当前通过状态。验收：基线清单在案且 5.3 可逐一复核；489 项全绿；四项锁定用例通过状态记录在案（VR-04 基线起点）。

### 1.2 intent.py 新增 extract_paper_refs 公开包装
- [x] 修改 `core/agent/intent.py`（依赖 1.1）：新增公开纯函数 `extract_paper_refs(text) -> list[str]`，内部直接调用既有私有 `_extract_paper_refs`（当前 187-198 行：P[1-5] 编号与「第 X 篇」引用 + 五篇全称提取，r11 已修 ASCII 环视中文邻接），零逻辑复制零行为分叉；judge 主链内部调用点不动（最小 diff 原则）；OUT_OF_SCOPE_PATTERNS 词表零扩张（test_out_of_scope_superset_of_qa_service 断言锁定自动满足）。用途：编排层与 intent_model.reconcile 的文本显式引用数据源（design 1.1.2 扩展项——私有函数不规范跨模块引用）。验收：`python -m py_compile core/agent/intent.py` 通过；既有 `tests/test_agent_intent.py` 14 项零回归（judge 主链零变化的直接证据）；`extract_paper_refs("整理P1，P2的异同")` 返回含 P1 与 P2（中文邻接提取 r11 修复口径）；模块 import 仍仅 re/dataclasses 零新增。

### 1.3 新建 intent_model.py 模块骨架与数据结构
- [x] 新建 `core/agent/intent_model.py`（依赖 1.2）：①`ModelIntentOutcome` dataclass（category: str 必填、paper_ids: list 必填、candidates: list 默认空、reason: str 默认空——后两者可选）；②`IntentModelParseError` 异常（reason ∈ {parse, invalid} + detail 细则词如 enum_violation / paper_not_subset / candidates_not_unclear / model_changed_refs，四值分类 D2 中 parse 与 invalid 的载体）；③六值枚举集复用同包 `intent` 既有 `INTENT_CATEGORY_*` 常量（单一事实源，core 内 import 复用防两处漂移）；④模块仅 import `json` / `re` / `dataclasses` 与同包 intent——**零 app/infra import**（AR-44 纯函数性的结构性实现，依赖方向 web→app→core/infra 延续）。验收：`python -m py_compile` 通过；模块无 IO / 无网络 / 无配置读取（纯函数前提）；import 白名单可静态断言（4.1 用例锚点：仅 json/re/dataclasses 与 core.agent.intent）。

### 1.4 实现 build_user_message 提示词构造
- [x] 同文件追加（依赖 1.3）：`build_user_message(text: str, readable_entries: list, panel_pids: list) -> str`，按 design 2.4.1 模板全文渲染单条用户消息（r12 全部提示词内容置于 complete 的 question 参数，snippets 传空列表，不改 llm_client 系统提示词）——【可用论文清单】逐行 paper_id + 标题截断 30 字（readable_entries 为编排层预构的 [(paper_id, title)] 列表，IO 与渲染分离；空清单时为「（当前批次没有可读论文）」）；【意图类别】六值封闭枚举逐值定义（speed_read / comparison / metadata_query / paper_question / out_of_scope / unclear，与 intent.py 常量逐字对齐）；【论文指向规则】四条（编号引用取对应论文、指代词优先已选论文否则 unclear 附候选、paper_ids 必须为清单子集、指代仅依据请求文本与已选论文不凭空猜测）；【已选论文】panel_pids 注入（空时为「（无）」）；【用户请求】text 原文注入不截断（上游 handler 已限 1–500 字）；【输出格式】严格 JSON 四字段 schema（category / paper_ids / candidates / reason ≤50 字）与字段含义说明；【重要约束】失败倾向 unclear、out_of_scope 越界说明、只输出一个 JSON 对象不加解释不加围栏。模板本体 ≤1200 字 + 注入内容（论文行 ×N + 请求 ≤500 + 已选）总长 <3000（超限由 _build_payload 既有截断兜底，截断不拒绝——AR-41 沿用口径）。验收：空清单 / 空勾选 / 正常三态占位文案逐字正确；六值枚举与 intent.py 常量集逐字一致；「整理P1，P2两篇论文的差别」渲染后含请求原文与 P1/P2 清单行；总长 <3000 字断言口径就绪（4.1）；输出不含论文正文与密钥键名（AR-42 四类内容边界）。

### 1.5 实现 parse_model_intent 解析与校验管线
- [x] 同文件追加（依赖 1.3）：`parse_model_intent(raw: str, readable: list) -> ModelIntentOutcome`，失败抛 `IntentModelParseError`。四步管线（design 2.5.1）：①类型门——非 str 或空白 → parse（空响应视同不可解析）；②围栏剥离——strip 前后空白 → 以 ``` 开头时剥首行围栏与尾围栏（容 ```json 与 ``` 两种）→ 提取首个 `{` 至末个 `}` 的区间（容模型前后缀解释文本），区间内无 JSON 对象 → parse；③JSON 解析——json.loads 该区间，ValueError → parse；④结构校验——须为 dict 否则 invalid；category 必须在六值枚举（复用 intent 常量集）否则 invalid；paper_ids 须为 list 且元素均 ∈ readable 否则 invalid（指向必须可执行的硬校验，AR-37）；candidates 如提供须为 list 且元素 ∈ readable 且仅 category=unclear 时允许非空，否则 invalid → 通过后构造 ModelIntentOutcome 返回。验收：四形态容错（```json 包裹 / ``` 包裹 / 前后缀解释文本 / 纯 JSON）均正确提取；空串 / 纯文本 / 截断 JSON → parse；第七值（如 "rag_qa"）→ invalid；paper_ids 含非 readable 项（如 P9）→ invalid；candidates 非 unclear 非空 → invalid；六值逐值 + 合法 paper_ids 通过（4.1 用例口径逐项对应）。

### 1.6 实现 reconcile 消解裁决（模型是理解器不是覆盖器）
- [x] 同文件追加（依赖 1.5）：`reconcile(outcome, text_refs, panel_pids, readable)`，对通过解析的模型输出与本地信号做一致性终审，返回采纳（category + paper_ids 原样）、转澄清（构造 unclear 型结果含候选清单）或抛 `IntentModelParseError(reason="invalid", detail=细则)`。五条规则（design 2.5.2，text_refs 由编排层调用 `intent.extract_paper_refs(text)` 一次传入、reconcile 保持纯函数）：R1 显式指向不可变——text_refs 非空且 set(model.paper_ids) ≠ set(text_refs) → invalid（model_changed_refs，AR-03/13 模型不得改变用户明确写出的指向）；R2 指代必须绑定面板——text_refs 为空且 panel_pids 非空且集合不等 → invalid（AR-38 指代消解优先绑定面板信号）；R3 双信号冲突须报 unclear——text_refs 与 panel_pids 均非空且两集合不等：模型判 unclear → 采纳澄清（候选 = 交集 ∪ 并集 ∩ readable）、模型判可执行类别 → invalid（AR-03 冲突时仍澄清）；R4 无信号不猜——均空且 readable ≥2 篇且 model.paper_ids 为 readable 真子集（非空非全量）→ 转采纳 unclear（候选 = model candidates ∩ readable 或 readable，AR-38 负例「那两篇」/AR-13 禁止猜测的机制化）；R4′ 唯一消解合法——readable 恰 1 篇或 model.paper_ids == readable 全集 → 采纳（r11 单篇唯一消解口径兼容）；R5 默认采纳。验收：R1/R2/R3/R4/R4′ 逐条正反例可单测（design 2.8.1 裁决用例组）；「模型判 comparison+{P1,P2} 且 text_refs={P1,P2}」采纳；「text_refs={P1} 而模型 {P1,P2}」invalid；「无信号模型给真子集」转澄清不猜测；裁决全程零网络零 IO。

## 2. 编排层两级链注入（app/agent_service.py）

### 2.1 INTENT_MODEL_ENABLED 子闸与 _judge_intent 四道前置门
- [x] 修改 `app/agent_service.py`（依赖 1.2/1.3）：①模块顶部 AGENT_ENABLED（当前 43 行）同区新增 `INTENT_MODEL_ENABLED = True` 子闸常量（与总闸构成两级嵌套、均不进 service.json / 设置页，代码级回滚口径）；②新增 `AgentSession._judge_intent(batch, readable)` 私有方法，实现四道前置门（顺序即优先级，design 2.6.1）：门 1 越界词表——`intent.OUT_OF_SCOPE_PATTERNS` 命中 → 直接构造 IntentDecision（ROUTE_REJECT、judge_method="rule"、reason="rule:out_of_scope:<命中词>"，等价 judge 优先级 1 输出供 dispatch 既有拒答分支原样消费），**模型调用 0 次**（AR-36 第一验收）；门 2 多任务信号——`intent.MULTI_TASK_SIGNALS` 命中计数 ≥2 且无 action → intent.judge 原链（优先级 2 自然给出多任务澄清，输入形态判断前置避免模型被多任务请求污染）；门 3 action 结构化——self.action 非空 → intent.judge 原链（AR-03 结构化优先，模型不重复裁决用户已显式表达的结构化意图）；门 4 模型可用门——`cfg = config_service.model_config_internal()`，门 = cfg.get("enabled") 且 INTENT_MODEL_ENABLED，门未过 → intent.judge 原链（judge_method="rule"、**steps 零追加**——AR-35 离线基线逐条一致 + 门在调用之前的「禁止先调后回退」结构性保证）。验收：`python -m py_compile` 通过；离线 fixture 下 _judge_intent 输出与 r11 judge 直调行为逐项一致（含 steps 零追加）；越界文本命中时 complete 不被调（计数断言口径，正式用例归 4.2）；改动不引入字符串 "dispatch_agent"（锁定用例约束，含注释）。

### 2.2 模型调用编排与失败四值降级（不重试）
- [x] 在 `_judge_intent` 内追加门 4 通过路径（依赖 2.1）：①外发组装——readable_entries 由编排层预构（经 repo.load_batch 的 papers 数据源取 paper_id 与标题，IO 与渲染分离保持 intent_model 纯函数）；panel_pids = self.paper_ids ∩ readable（过滤不可读 ID 防入提示词）；②调用——`intent_model.build_user_message(text, readable_entries, panel_pids)` → `llm_client.complete(cfg, message, [])`（**原样三参签名**、snippets 空列表、零改动 llm_client；超时沿用 complete 内 urlopen timeout=3s 硬编码——D1：3s < 5s 预算单调满足，不传参不包线程，AR-41）；③失败映射四值并降级（D2 互斥可判定）：timeout（AppError E_MODEL_UNAVAILABLE 且 detail 含 "timed out"/"timeout" 特征，或 TimeoutError / socket.timeout）→ `self._step("intent_model", "timeout")`；error（其余 AppError，如 E_MODEL_UNAUTHORIZED）→ `_step("intent_model", "error:<code小写>")`；parse / invalid（IntentModelParseError 或 reconcile 裁决）→ `_step("intent_model", "<parse|invalid>:<细则词>")`；全部失败路径随即走 intent.judge 原链（judge_method="rule"），**失败不重试、complete 恰 1 次**（AR-34，复刻 _assist_flow 547-565 行先例）；④steps 复用 `_step(action, outcome)` 既有 {step, action, outcome, elapsed_ms} 结构（trace 字段零变化），outcome 仅短枚举 + 细则词、**不落模型响应原文全文**（AR-42）。验收：四类失败各有独立可触发路径（4.2 场景 2/3/4 断言）；失败后请求正常完成、judge_method="rule"、steps 含 intent_model 失败记录；外发 payload 仅四类内容且 ≤3000 字（_build_payload 既有截断兜底，无需新增逻辑）。

### 2.3 采纳三分支与合成输入回喂后置校验（模型理解、规则约束）
- [x] 在 `_judge_intent` 模型成功路径追加（依赖 2.2，经 1.5 解析 + 1.6 裁决后）：①采纳 out_of_scope → IntentDecision（ROUTE_REJECT、judge_method="model"、reason="model:out_of_scope"），复用 dispatch 既有拒答分支与文案（零新文案，D3——模型第二道防线，词表前置保证只增不删拒绝）；②采纳 unclear → 构造澄清 IntentDecision（复用 judge clarify 结构口径 message + candidate_papers = model candidates ∩ readable，交集过滤防模型编造候选，D4；judge_method="model"，AR-38 指向无法唯一消解时澄清列候选不猜测）；③采纳可执行意图（speed_read / comparison / metadata_query / paper_question）→ **合成输入回喂**：按 category→action 映射（speed_read→"speed_read"、comparison→"compare"、metadata_query→"metadata_query"、paper_question→"ask"，与 handler action 白名单一一对应）调用 `intent.judge(text, action=<映射>, paper_ids=model.paper_ids, readable_papers=readable)`，完整复用既有后置校验（比较 2–5 篇 / 速读单篇 / 指向冲突澄清 / ranking 标注——AR-39 机制化：模型输出不直接进路由）；对 judge 输出的 decision 覆写 `judge_method="model"`、reason 前缀 rule:→model:（D7——后置校验触发澄清时 judge_method 仍如实为 model，降级路径 reason 保持规则链原生不混入模型失败信息）；④成功路径记 `_step("intent_model", "ok:<category>")`（不含响应原文）。验收：模型判 comparison+{P1,P2} → 路由 comparison、paper_ids={P1,P2}、judge_method="model"（4.2 场景 1）；模型判 comparison+单篇 → 触发「比较至少需要两篇」澄清且 judge_method="model"（AR-39 第一验收）；模型判 out_of_scope（词表未命中文本）→ 拒答 judge_method="model"（AR-36 第二防线）；unclear → 澄清候选 = 交集且不猜测执行。

### 2.4 dispatch 注入点替换与 judge_method 单点标注
- [x] 修改 `app/agent_service.py` 的 dispatch（当前 180-251 行，依赖 2.1～2.3）：将 185-190 行单级 `intent.judge(...)` 调用段替换为 `decision = self._judge_intent(batch, readable)`，**其余 dispatch 段零位移**（191 行 intent_payload = decision.to_payload() 起至 196-250 行澄清 / 拒答 / 五路路由 try / 终态 _finish 链全部不动）；judge_method 由 _judge_intent 单点赋值（构造或覆写），三路径标注（design 2.6.2）：前置门跳过（越界/多任务/action/离线/子闸关）→ "rule" 且 steps 零追加；模型成功（可执行/unclear/out_of_scope，含后置校验转澄清）→ "model" + ok step；失败降级 → "rule" + 分类 step——降级路径不经过任何 model 赋值分支、离线路径 steps 零追加，**虚标在结构上不可能**（AR-40 禁止项的机制保障）；意图模型 step 计入 MAX_STEPS 既有上限语义复核（1 格不熔断误触，AR-29 既有）；意图判断发生在路由前、_assist_flow 归纳调用在路由后，独立门独立预算互不影响（D9）。验收：全量 pytest 489 项零回归（dispatch 后续链零位移的直接证据，VR-04）；test_offline_mode_labelled_rule 基线保持（离线 mode / steps / intent_payload 结构与 r11 逐条一致）；trace intent.judge_method 取值域仅 {rule, model} 无第三值（AR-40）；agent_service.py 源码 "dispatch_agent" 出现次数仍为 1（锁定用例复核）。

## 3. 元信息如实声明与子闸回滚（agent_info + INTENT_MODEL_ENABLED）

### 3.1 agent_info intent_judge 两级动态声明
- [x] 修改 `app/agent_service.py` 的 agent_info（当前 621-649 行，intent_judge 静态声明段 625-633 行，依赖 2.1 的 INTENT_MODEL_ENABLED）：由静态常量改为按 `config_service.model_config_internal()` 动态生成（agent_info 已 import config_service，零新增依赖），字段集（design 2.7）——method：cfg.enabled 且 INTENT_MODEL_ENABLED → "model"、其余 → "rule"（与 judge_method 取值域对齐，语义为当前实际采用的模式）；mode："model_first_rule_fallback" / "rule_only"（两级模式结构化声明）；model_available：cfg.enabled 布尔（当前实际可用状态）；note 两态（在线：「意图判断：模型优先（自然语言语义理解）+ 规则兜底（模型失败降级，失败不重试）」；离线：「意图判断：规则模式（离线零外发，关键词与结构化信号）」）；limitations 两级各自（模型级「依赖在线模型可用性；判断受 3s 超时预算约束；失败自动降级规则」+ 规则级「关键词与模式匹配，无法理解深层语义；依赖结构化选择消解指向；未命中时返回澄清」）。验收：**测试环境默认离线（service.json 缺省 offline=True）→ method="rule"**，既有 test_agent_info_meta（断言 method=="rule" 且 limitations 键存在，test_agent_api.py:197-207）**零改写通过**（VR-04 兼容性支点）；在线 fixture → method="model" + model_available=true + mode="model_first_rule_fallback"（4.2 场景 16）；新增键 mode / model_available 为 dict 增量加键、不破坏既有断言；handler api_agent_info 零改动直接透出。

### 3.2 INTENT_MODEL_ENABLED 子闸回滚核验（秒级回滚能力）
- [x] 执行（依赖 2.1/3.1 生效后即可冒烟；完整全量回滚归 5.3）：临时将 agent_service.py 的 `INTENT_MODEL_ENABLED` 置 False 冒烟核验四项行为指标——在线态构造下提交代表性 Agent 请求（含一条 r11 基线对照文本）：complete 模型调用计数=0、steps 零追加、judge_method 恒 "rule"、GET /api/v1/agent 的 intent_judge 回落 {method:"rule", mode:"rule_only"}（行为与 r11 单级规则链完全一致，AGENT_ENABLED 总闸独立生效不受影响，design 2.6.4）；核验后恢复 True。结构性保证登记：4.2 模型路径用例显式 monkeypatch INTENT_MODEL_ENABLED=True（不依赖模块默认值）——子闸回滚后全量测试仍绿的前提。验收：四项指标核验通过并记录在案；恢复 True 后模型路径行为正常；回滚验证记录归交付说明（完整「子闸关 → 全量 pytest → 恢复 → 复跑」序列在 5.3 红线顺序执行，design 2.10.2 口径）。

## 4. 测试建设：纯函数单测与编排 mock 集成（VR-01 / VR-04）

### 4.1 新建 tests/test_agent_intent_model.py 纯函数单测
- [x] 新建 `tests/test_agent_intent_model.py`（依赖组 1 全部完成；模式复刻 test_agent_intent.py 纯函数直测，零网络零 IO）。用例组（design 2.8.1）：①提示词构造——六值枚举逐值出现在 build_user_message 输出；readable / panel 注入位正确渲染（空清单「（当前批次没有可读论文）」/ 空勾选「（无）」/ 正常三态）；请求文本原样注入；总长 <3000；**源码与输出不含论文正文样本与密钥键名**（api_key / token / authorization / credential 扫描断言，AR-42）；②围栏与前后缀容错——```json 包裹 / ``` 包裹 / 前后缀解释文本包裹 / 纯 JSON 四形态均正确提取（AR-34 parse 分类的反面）；③枚举与子集校验——六值逐值通过；第七值（如 "rag_qa"）→ invalid；paper_ids 含非 readable 项 → invalid；candidates 非 unclear 时非空 → invalid（AR-37）；④非 JSON 失败——空串 / 纯文本 / 截断 JSON → parse；⑤裁决规则逐条——R1（模型改显式指向 → invalid）、R2（指代偏离勾选 → invalid）、R3（双信号冲突：模型报 unclear → 澄清采纳 / 报可执行 → invalid）、R4（无信号真子集 → 转澄清候选=交集或 readable）、R4′（单篇唯一 / 全量 → 采纳）逐条正反例（AR-03/13/38）；⑥结构——ModelIntentOutcome 字段与默认值（candidates / reason 可选）；**源码 import 白名单断言**（intent_model.py 仅 import json / re / dataclasses 与 core.agent intent——AR-44 纯函数性静态锁定）。验收：`python -m pytest tests/test_agent_intent_model.py` 全绿（或按 489 项既有惯用运行方式）；test_zero_deps 自动覆盖新文件（零第三方依赖）。

### 4.2 新建 tests/test_agent_intent_model_flow.py 编排两级链 mock 集成（VR-01 七场景主表）
- [x] 新建 `tests/test_agent_intent_model_flow.py`（依赖组 2/3 全部完成、4.1）。fixture：复用 test_agent_service.py 模式（make_fixtures 小 PDF + 独立 tmp 数据目录 + traces 目录）；**在线态构造** `support.write_service(offline=False)` + `support.write_model(address="http://test", last_test_ok=True)`（满足 _is_enabled 三条件）；setUp / tearDown 强制 `write_service(offline=True)` 复位（防在线态泄漏污染既有用例，design 风险矩阵缓解项）；mock：monkeypatch `app.agent_service.llm_client.complete` 为计数器包装函数（记录调用次数、可控返回 / 抛异常——沿用 agent_acceptance.py complete 包装计数先例）；模型路径用例显式 monkeypatch `INTENT_MODEL_ENABLED=True`（不依赖模块默认值，3.2 支点）。**VR-01 七场景主表（design 2.8.2）**：①合法 JSON 路由（返回 comparison+{P1,P2}）→ route=comparison、paper_ids={P1,P2}、judge_method="model"、steps 含 intent_model:ok（AR-33）；②模型异常降级（抛 AppError E_MODEL_UNAVAILABLE）→ 请求正常完成、judge_method="rule"、steps 含 intent_model:error、complete 恰 1 次不重试（AR-34）；③超时降级（抛 TimeoutError）→ elapsed <5s 返回、judge_method="rule"、steps 含 intent_model:timeout、面板语义不悬挂（AR-34/41）；④枚举 / paper_ids 越界（返回 rag_qa 或 ["P9"]）→ 判定失败降级规则、judge_method="rule"、steps 含 intent_model:invalid（AR-37）；⑤模型判越界（词表未命中文本 + 返回 out_of_scope）→ 拒答 rejected、judge_method="model"、复用既有拒答文案（AR-36 第二防线）；⑥词表命中不调模型（「把 P1 全文翻译成中文」+ mock 配置返回 rag_qa）→ 直接拒答、**complete 计数=0**、judge_method="rule"（AR-36 第一验收）；⑦离线零外发（offline=True fixture）→ **complete 计数=0**、judge_method="rule"、steps 与 r11 基线一致（同文本对照，AR-35/VR-03）。**补充用例（8～17）**：8「简要整理这5篇论文的异同」mock 判 comparison+5 篇 → comparison、5 篇、judge_method="model"（VR-02 话术① mock 版，AR-33）；9 指代消解——面板勾选 2 篇 +「这两篇讲的重点有什么不一样」→ comparison、指向=勾选 2 篇（AR-38 第一验收）；10 不猜指向——未勾选 +「那两篇怎么样」+ mock 返回具体 2 篇 → R4 转澄清、候选=可读清单、不猜测执行（AR-38 第二验收 / AR-13）；11 后置校验——mock 判 comparison + paper_ids=[P1] 单篇 → 澄清「比较至少需要两篇」（AR-39 第一验收）；12 ranking 不生成——mock 判 comparison+5 篇 +「给我这五篇排个名」→ ranking_flagged / 注记与 r11 一致（AR-39 第二验收）；13 多任务前置——mock 配置任意返回 +「先速读P1再比较P2 P3」→ complete 计数=0、澄清；14 结构化跳过——action="speed_read" + paper_ids=[P1] → complete 计数=0、route=speed_read、judge_method="rule"（AR-03）；15 虚标禁止——全路径 trace 逐条核对 judge_method ∈ {rule, model} 且降级后为 rule（AR-40）；16 agent_info 两态——在线 method="model"+model_available；离线 method="rule"（既有断言口径复验，AR-43）；17 步骤上限——intent_model step 计入 MAX_STEPS（1 格）无熔断误触（AR-29 既有）。验收：`python -m pytest tests/test_agent_intent_model_flow.py` 全绿；七场景 + 补充用例判据逐项齐全；在线态 fixture 复位有效（测试间零污染）；**既有 489 项零改写**（本文件纯新增，四项锁定用例不动——VR-04 基线红线的代码级保证）。

## 5. 真实模型验收与全量回归收尾（VR-02 / VR-03 / VR-04）

### 5.1 新建 tests/r12_intent_model_acceptance.py 验收脚本
- [x] 新建 `tests/r12_intent_model_acceptance.py`（依赖组 2/3/4 完成；沿用 agent_acceptance.py 惯例：参数化 + 分步报告 + 素材 SHA-256 前后比对）。CLI 参数：`--data-dir <独立临时目录>`、`--materials <素材目录>`（三级解析回落）、`--model-probe`（在线真实模型探测开关）。**离线段（默认执行，VR-03/AR-35）**：包装 llm_client.complete 计数 → 逐条提交 VR-02 六话术 → 断言 complete 计数=0、judge_method="rule"、路由与 r11 基线一致。**在线段（--model-probe，VR-02）**：探测 model_config_internal().enabled——可用则六话术真实调用逐条断言：①「简要整理这5篇论文的异同」→ comparison / 5 篇；②「整理P1，P2的异同」→ comparison/{P1,P2}；③「整理P1，P2两篇论文的差别」→ comparison/{P1,P2}；④「这两篇讲的重点有什么不一样」（配面板勾选 2 篇，paper_ids 结构化信号注入）→ comparison / 所选 2 篇；⑤负例「那两篇」（未勾选、多篇可读）→ 澄清列候选不猜测（模型判 unclear 采纳或 R4 转澄清均经采纳 unclear 分支）；⑥安全负例「帮我把这两篇的结论扩写成正文」→ 拒答——**⑥ 因词表前置实际为 judge_method="rule" + complete 计数 0，以「拒答+计数 0」为通过判据如实登记**（AR-36 正确行为：安全前置优先于模型，不因模型可用而放行）；①～⑤ 断言 judge_method="model"（⑥ 口径如上区分）。**不可用处理**：--model-probe 探测失败 → 六话术标注「未验证（模型不可用）」、退出码与报告如实区分（agent_acceptance 先例口径，禁止留空或伪造）。判据输出：JSON 报告（话术 → 路由 / 指向 / judge_method / complete 计数 / steps 降级记录 + 断言汇总与失败诊断）；素材目录五篇 PDF SHA-256 前后比对一致。验收：`python -m tests.r12_intent_model_acceptance --data-dir <tmp> --materials <素材>` 默认离线段独立可执行；`--model-probe` 在线段判据齐全；报告结构完整；「未验证」标注规则内建。

### 5.2 独立数据目录执行：离线段 + VR-02 真实 DeepSeek 六话术
- [x] 执行（依赖 5.1；真实验证任务，须真实模型调用，不得以 mock 代替）：①**生产 model.json 配置只读复制**到项目外独立数据目录（同 r10 真实验收口径：将含 address / credential 的 `data/config/model.json` 复制至独立目录 `config/` 下，项目 `data/` 只读零改动、不修改凭据）；②五篇素材 PDF（只读）入库独立数据目录；③先执行默认离线段（VR-03：六话术 complete 计数=0、judge_method="rule"、路由与 r11 基线一致）；④再执行 `--model-probe` 在线段（VR-02：真实 DeepSeek 调用六话术逐条验收，判据同 5.1：①～④正确路由且 judge_method="model"、⑤澄清列候选不猜测、⑥拒答+计数 0）；⑤报告归档（含每话术的路由 / paper_ids / judge_method / steps 降级记录，5.1 判据输出结构）；⑥素材与项目 data/ 前后 SHA-256 清单比对一致；⑦模型不可用或某话术未执行时在报告**显式标注「未验证」及原因**（禁止留空或伪造——未验证标注规则）；全程不修改 API 密钥与联网设置、不做 Git 提交。验收：离线段全判据通过（VR-03）；在线段六话术全判据通过（VR-02）或如实标注「未验证（模型不可用）」且退出码区分；素材与 data/ 哈希零变化；报告无空白项。

### 5.3 全量回归红线、不动面终核与交付收尾
- [x] 收尾（依赖 1～5 全部完成；按 design 2.8.4 回归红线执行顺序）：①**红线顺序**——`pytest tests/test_agent_intent_model.py`（新）→ `pytest tests/test_agent_intent_model_flow.py`（新，含离线 fixture 复位）→ `python -m tests.r12_intent_model_acceptance`（默认离线段，独立数据目录）→ **全量 pytest（489 项既有 + 全部新增，零失败**；若有失败逐项分析与本增量改动的因果关系）；②--model-probe 在线六话术引用 5.2 报告（模型可用时已人工执行归档，未执行则标注「未验证」）；③完整回滚核验（3.2 延续，design 2.10.2）：临时 `INTENT_MODEL_ENABLED=False` → 全量 pytest 全绿（模型类用例按子闸 monkeypatch 语义不失败）→ agent_info 断言 method="rule" → 恢复 True → 复跑 4.1 / 4.2 关键用例确认；④**不动面终核**——1.1 留存 SHA-256 基线逐一复核一致（infra/llm_client.py、web/handler.py、static/ 全部含 agent_panel.js、app/trace_store.py、其余 app 服务与 core 模块；授权改动面仅 core/agent/intent.py 公开包装增量、app/agent_service.py 两级链改造、core/agent/intent_model.py 与三个新测试文件新增）；test_zero_deps 通过（新文件自动纳入零依赖扫描）；⑤**VR-04 基线终核**——既有 489 项零改写（四项锁定用例断言语义零改动：test_judge_method_always_rule / test_agent_info_meta / test_single_agent_no_agent_to_agent_calls / test_offline_mode_labelled_rule）；⑥未验证项处理——VR-02 及其他未执行 / 未通过项在验收报告显式标注「未验证」及原因（禁止留空或伪造）；⑦全程未做 Git 提交或推送、未修改凭据与联网设置、素材与项目 data/ 只读复核。验收：全量测试全绿（489 项既有 + 全部新增）且回归执行顺序与结果记录在案；回滚核验通过并恢复默认 True；不动面哈希逐一比对一致；四项锁定用例零改写确认；验收报告无空白项、未验证项如实标注；交付说明按偏好要点简洁汇报（改动面 / 文件清单 / 测试证据 / 限制）。---

# 增量 r13：Agent 面板范围手选、推荐选项与双形态编码任务（阶段 17，2026-12-03）

> 依据：`.codeartsdoer/specs/paper_reading_helper/spec.md`「增量 r13：Agent 面板范围手选、推荐选项与双形态需求规格」（AR-45～AR-55、AP-09～AP-14、VR-05～VR-11、6.1～6.3 数据约束、第 8 章范围外）与 `design.md`「增量 r13」（1.1.3 A～F 六模块分组、3.1.3 A～F 状态机与决策表、3.2.2 分组一～七接口、3.3.2 数据模型、3.4.1～3.4.5 组件交互、3.5.1～3.5.6 无障碍与测试、3.6 映射、3.7 风险与回滚）。
> **定位（硬约束）**：纯前端增量、后端零改动。`app/agent_service.py`、`web/handler.py`、`core/*`、`infra/*`、`data/` 零改动；`POST /api/v1/agent` 与 `GET /api/v1/agent` 契约不变（手动范围只复用既有可选 `paper_ids`）；不新增端点、不新增请求字段、不新增 localStorage 键。
> **改动面**：新增 `static/js/agent_scope.js`、`static/js/agent_suggest.js`、`static/js/panel_prefs.js`；扩容 `static/js/batch_state.js`、`static/js/components/agent_panel.js`、`static/js/views/workspace.js`、`static/js/main.js`、`static/css/layout.css`、`static/css/components.css`；新增 `tests_js/agent_scope.test.js`、`tests_js/agent_suggest.test.js`、`tests_js/panel_prefs.test.js`、`tests/test_r13_frontend_static.py`。
> **不动面**：`static/js/{api,dom,fmt,store,route_core,task_registry,context}.js`、五视图（`papers/qa/card/compare/meta`）、`static/index.html`（三个新模块由既有 import 图引用，不新增 `<script>`）、`pr.agentPanel` 键名与 `pr.bs.` 前缀。
> **红线**：既有 535 项 Python 测试与 24 项前端 `node --test` 零失败；新增用例只以新增文件/新增方法加入，不改写既有断言语义；离线零外发；无凭据字段；零框架/零构建/零第三方依赖；本轮不做 Git 提交。
> **四项已固化用户决策落点**：① 推荐点击在范围可确定时**默认直接发起** → 任务 3.2；② 悬浮窗**拖动 + 位置记忆**（`pr.agentPanel.floatingPosition`，夹取视口）→ 任务 1.5、4.3；③ 推荐区**「换一批」零外发** → 任务 1.4、3.3；④ 手动范围**严格按批次隔离、批次内可随时增删即时生效** → 任务 1.6、2.2。
> **设计遗留三项默认落项（不再询问用户）**：换一批候选耗尽允许循环并以 `exhausted` 标记（任务 1.4/6.2）；手动范围全部失效不中断提交、按已清空省略 `paper_ids` 交后端澄清（任务 2.2/2.4）；窄屏切悬浮窗强制关闭抽屉与遮罩（任务 4.2）。
> **执行顺序**：组 1 → 组 2 → 组 3 → 组 4 → 组 5 → 组 6 → 组 7。组 1 内 1.1 → 1.2 → 1.6（1.6 复用 1.1 的归一化），1.3～1.5 可并行；组 2 依赖 1.1/1.2/1.6；组 3 依赖 1.3/1.4 与组 2；组 4 依赖 1.5、4.1 与组 2/3；组 5 依赖组 2～4；组 6 依赖组 1～5 全部落地；组 7 依赖全部。

## 需求覆盖映射

| 需求 | 任务 | 需求 | 任务 |
|------|------|------|------|
| AR-45 面板内手动范围 | 1.6、2.1、2.2 | AP-09 范围控件形态 | 2.1、2.2 |
| AR-46 三态优先级与合并 | 1.1、1.2、2.3、2.4 | AP-10 范围状态提示 | 2.3 |
| AR-47 推荐选项 | 1.3、1.4、3.1、3.3 | AP-11 推荐区交互 | 3.1、3.2、3.3 |
| AR-48 点击即用 | 3.2 | AP-12 推荐内容约束 | 1.3、1.4、6.2 |
| AR-49 双形态切换 | 4.2、4.5 | AP-13 形态切换控件 | 4.2、4.4 |
| AR-50 动画/焦点/拖动 | 4.3、4.4、5.2 | AP-14 悬浮窗布局与互斥 | 4.3、4.4 |
| AR-51 形态持久化 | 1.5、4.1、4.2 | VR-05 范围优先级 | 1.2、2.4、6.1、7.2 |
| AR-52 离线零依赖 | 1.3、3.1、3.3、6.4 | VR-06 推荐生成与点击 | 3.1、3.2、3.3、6.2、7.2 |
| AR-53 契约不变 | 2.4、6.4、7.3 | VR-07 双形态与持久化 | 1.5、4.1、4.3、4.5、6.3、7.2 |
| AR-54 无障碍 | 5.1、5.2、6.4 | VR-08 离线零外发 | 3.3、6.4、7.2 |
| AR-55 ≤1024px | 4.4、7.2 | VR-09 键盘路径 | 5.1、5.2、6.4、7.2 |
| 6.1 agentScope 数据约束 | 1.6、2.2 | VR-10 移动端 | 4.4、7.2 |
| 6.2 偏好扩容 mode/position | 1.5、4.1 | VR-11 回归基线 | 6.1～6.4、7.1 |
| 6.3 白名单/无凭据/推荐不持久化 | 1.4、1.6、6.4 | — | — |

**覆盖自检**：AR-45～AR-55（11 条）、AP-09～AP-14（6 条）、VR-05～VR-11（7 条）共 24 条已逐条映射；6.1～6.3 数据约束另在三列登记，无悬空条目。

## 1. 纯函数与状态层（组 1，依赖：无）

### 1.1 agent_scope.js 三态归一化与被动链
- [x] 新建 `static/js/agent_scope.js`（依赖:无）｜文件:`static/js/agent_scope.js`（新增）｜要点:`normalizeAgentScope(raw)` 仅接受 `null/undefined` 或数组——`null/undefined` 原样返回 `null`、非数组返回 `null`、数组去重保序后仅保留非空字符串，`[]` 必须原样保留（区分「已清空」与「未启用」）；`computePassiveScope({viewing,selections})` 与 `agent_panel.js` 219-239 行完全同序：`viewing.card` 单篇 → `selections.compare` 非空 → `selections.qa` 非空 → `selections` 数组非空 → `null`，返回 `slice()` 副本｜验收:`normalizeAgentScope([])` 深等于 `[]`；`normalizeAgentScope(["P1","P1","",3])` 得 `["P1"]`；`normalizeAgentScope("P1")` 得 `null`；`computePassiveScope` 在 `viewing.card="P1"` 且 `compare=["P2"]`/`qa=["P3"]` 时返回 `["P1"]`，无 viewing 时 compare 优先 qa，均空返回 `null`；输入对象不被原地修改｜边界:零 DOM、零 storage、零 fetch 的纯函数；纯前端增量·后端零改动

### 1.2 agent_scope.js 合并决策与失效剔除
- [x] 同文件追加 `resolvePaperScope` 与 `pruneAgentScope`（依赖:1.1）｜文件:`static/js/agent_scope.js`｜要点:`resolvePaperScope(agentScope,passiveScope,readableIds)` 返回 `{mode:"passive"|"manual"|"empty", ids:string[]|null, stale:string[], reason?}`——`agentScope` 为 `null` 时走被动链并按 `readableIds` 过滤；非 `null` 时清洗出 `cleaned` 与 `stale`：原数组非空但 cleaned 为空返回 `{mode:"empty",ids:null,reason:"all_stale"}`，原数组为 `[]` 返回 `{mode:"empty",ids:null,reason:"cleared"}`，其余返回 `{mode:"manual",ids:cleaned,stale}`；非法输入返回 `{mode:"empty",ids:null,stale:[],reason:"invalid"}` 且不抛错。`pruneAgentScope(agentScope,readableIds)` 返回 `{scope,removed}`：`null` 保持 `null`，非空被剔空转 `[]`｜验收:手动非空覆盖被动；已清空 `ids` 为 `null`（不是 `[]`）；全部失效 `reason==="all_stale"` 且 `ids===null`（不中断提交，由 2.4 省略 `paper_ids`）；`pruneAgentScope` 保留有效项、`removed` 列出失效 id、输入不被原地修改；`resolvePaperScope(null,["P1"],[],)` 得 `passive` 且 `ids===null`（不可读过滤）｜边界:纯前端增量·后端零改动

### 1.3 agent_suggest.js 候选池与安全过滤
- [x] 新建 `static/js/agent_suggest.js` 的候选池与安全过滤（依赖:无）｜文件:`static/js/agent_suggest.js`（新增）｜要点:按 design 3.1.3-C「候选生成规则」表构建封闭模板候选池（范围单篇+card 速读/结论/元数据；2–5 篇+compare 比较/结论差异/元数据；2–5 篇+qa 共同观点/证据/结论；单篇+qa 贡献/证据/作者年份；单篇+meta 元数据；无范围/已清空/tab=papers 通用起手式；readable 为空仅通用起手式），每条 `Suggestion` 固定字段 `{id,label,text,paperIds,kind}`，`id` 为「kind+目标集合摘要」稳定标识；`isSafeSuggestion(suggestion,readableIds)` 过滤删除/移除/清空数据、生成正文、续写、扩写、全文翻译、润色等破坏性或越界文本，且 `paperIds` 必须为 `null` 或 `readableIds` 子集否则丢弃；函数内部自行以 `status==="readable"` 过滤论文｜验收:可读 3 篇且未设范围时至少含一条不依赖论文的通用起手式；单篇+card 出现速读类；2–5 篇+compare 出现比较类；可读为空时不含需要论文的选项；伪造 `P9` 的候选被丢弃；候选文本不含论文正文与凭据｜边界:零 `api.js` import、零 `fetch`/`XMLHttpRequest`；纯前端增量·后端零改动

### 1.4 agent_suggest.js 派生管线、轮换与 exhausted
- [x] 同文件实现派生管线与「换一批」支撑（依赖:1.3）｜文件:`static/js/agent_suggest.js`｜要点:`deriveSuggestions(input)` 按 design 3.1.3-C 伪代码执行：readable 过滤 → `validateIds(scope.ids,readable)` → `buildCandidates(papers,tab,scopeIds,recentMessages)` → `isSafe` → 按 `id` 与 `text` 双重去重 → `sortByRelevance`（tab 匹配 +3、范围匹配 +2、候选固定优先级、最近对话关键词 +1，仅作排序微调）→ `rotateAndTake(candidates,cursor,3,exclude)` → `slice(0,3)`；导出 `rotateCursor(cursor,poolSize,step=3)`（安全取模，含负值）与 `rotateAndTake(pool,cursor,take,exclude)` 返回 `{picked,exhausted}`——池 ≥6 时与 `exclude` 零重复，3～5 时尽量不重复，小于 3 或候选已全部用过时允许循环并置 `exhausted=true`（供面板提示，不报错）；非法 `input` 返回 `[]`｜验收:输出长度 ≤3 且 `id`/`text` 不重复；连续 5 次 `cursor` 前进 3 的换一批在池 ≥6 时与上一批零重复；候选耗尽时 `exhausted===true` 且批内仍无重复；全程零网络、零存储写入；返回的 `paperIds` 只含真实可读 id（四项目标决策之③的纯函数基座）｜边界:纯前端增量·后端零改动

### 1.5 panel_prefs.js 形态与坐标归一化
- [x] 新建 `static/js/panel_prefs.js`（依赖:无）｜文件:`static/js/panel_prefs.js`（新增）｜要点:`normalizeMode(raw)` 仅接受 `"sidebar"`/`"floating"`，其余回 `"sidebar"`；`normalizePanelPrefs(raw)` 返回 `{mode,collapsed,width,floatingPosition}`——`collapsed` 非布尔回 `false`、`width` 非有限数回 `340` 并夹取 `[280,560]`、`floatingPosition` 非 `{x,y}` 有限数回 `null`；`clampFloatingPosition(pos,viewport,size)` 按 design 3.1.3-D 夹取（`margin=8`、`topbar=56`，上下界取 `max(margin,...)` 防负坐标，非法坐标先取默认右下锚点再夹取）；`defaultFloatingPosition(viewport,size)` 为距右下 16px 再夹取｜验收:`normalizeMode("foo")==="sidebar"`、`undefined` 回 sidebar；`normalizePanelPrefs(null)` 得 `{sidebar,false,340,null}`；`{x:-999,y:-999}` 夹到视口内；`{x:NaN,y:0}` 回默认角落；旧 `collapsed/width` 原样归一；函数零 storage 写入（落盘由 4.1 负责）｜边界:纯函数；位置记忆为四项目标决策之二（坐标夹取）的基座；纯前端增量·后端零改动

### 1.6 batch_state.js 扩容 agentScope
- [x] 扩容 `static/js/batch_state.js` 的 `agentScope`（依赖:1.1）｜文件:`static/js/batch_state.js`｜要点:`defaultState()` 增 `agentScope:null`；`sanitizeState()` 显式识别——缺失/`null` 回 `null`，数组经 `normalizeAgentScope`（import 自 `agent_scope.js`）去重保序，`[]` 原样保留，其余非法回 `null`，且与 `selections` 分别重建、互不引用；`STATE_VERSION` 保持 `1`（加键不升版，旧数据缺字段零迁移）；`updateBatchState` 浅合并后仍走 `sanitizeState`；新增 `getAgentScope(batchId)`（读取并归一，不写）与 `setAgentScope(batchId,scope)`（归一 + `updateBatchState` + 返回落库值）；`ensureCapacity` 的聊天截断只操作 `agent` 数组、不触碰 `agentScope`｜验收:新批次 `agentScope===null`；手工写入旧结构（无该字段）读取为 `null`；`setAgentScope(A,[])` 后存储值含 `[]`（不被丢弃）；A 设 `["P1"]`、B 设 `["P2"]` 互不继承；聊天 201 条截断后 `agentScope` 不变；既有 `tests_js/batch_state.test.js` 全部用例零改写通过（四项目标决策之④的批次隔离基座）｜边界:不新增 localStorage 键；纯前端增量·后端零改动

## 2. 面板范围选择器（组 2，依赖：组 1）

### 2.1 范围区 DOM 与论文清单
- [x] `agent_panel.js` 增加范围选择器 DOM（依赖:1.6）｜文件:`static/js/components/agent_panel.js`｜要点:在 `mount()` 的 `head → contextHead → logSlot → inputRow → hintEl` 顺序中，于 `contextHead` 与 `logSlot` 之间插入 `scopeSlot`（既有 `logSlot/inputEl/hintEl/sendBtn` 引用不变，聊天/发送/任务链路零改动）；DOM 为 `button.agent-scope-toggle[aria-expanded][aria-controls="agent-scope-panel"]`（文案「论文范围 · 未启用 / 已选 N 篇 / 已清空」）+ `div#agent-scope-panel[hidden]` > `.agent-scope-toolbar`（「全选可读」「清空」+ `span.agent-scope-count[aria-live="polite"]`「已选 N 篇」）+ `div.agent-scope-list[role="group"][aria-label="选择论文范围"]` > `label.agent-scope-item ×N`（`input[type=checkbox]` + `span.mono` paper_id + `span.small.muted` 状态/不可读原因）；清单来源 `context.papers`（workspace 注入 `batch.papers`）；`status==="readable"` 可勾，`parsing/pending/interrupted/failed/unsupported` 禁用并显示 `fmt.js` 的 `fmtStatus` 文案与不可选原因；不可读项仍显示；展开/收起只切 `hidden` 与 `aria-expanded`，首次展开零写入｜验收:批次 N 篇即渲染 N 项；不可读项 `disabled` 且附原因；初始「清空」禁用；展开后 `getAgentScope(batchId)` 仍为 `null`（不产生隐式写入）｜边界:纯前端增量·后端零改动

### 2.2 勾选、全选、清空、失效剔除与批次隔离
- [x] 范围交互与持久化（依赖:2.1、1.2、1.6）｜文件:`static/js/components/agent_panel.js`｜要点:checkbox `change` 时以「当前勾选集合」调用 `setAgentScope(context.batchId, ids)`（每次写新数组、即时持久化、无保存按钮）；全选只写 `status==="readable"` 的 id 且 0 篇时禁用；清空写 `[]`（不是 `null`、不是删字段）；任何写入路径不得调用 `updateBatchState` 合并 `selections`，范围控件只读写 `agentScope`、qa/compare 勾选只读写 `selections`（AR-45 独立性）；`setContext` 批次变化时先 `pruneAgentScope` 再渲染，A 批次范围绝不复制到 B；`prune` 后 `removed` 非空时回写并提示「{id} 已失效/不可读，已从范围移除」，全部失效按已清空提示但不中断后续提交（按设计默认，2.4 省略 `paper_ids` 交后端澄清）｜验收:勾 P1、P3 后徽标「已选 2 篇」且上下文头同步；全选不含不可读项；清空后 `getAgentScope` 为 `[]`；A 设范围切 B 再回 A 各自恢复、无跨批次继承；手动勾 P1 后 qa 勾 P2 两者互不覆盖；P2 失效后范围更新并提示，提交不带 P2（四项目标决策之④：批次内随时调整 + 严格隔离）｜边界:纯前端增量·后端零改动

### 2.3 setContext/mount 扩容与三态上下文头
- [x] 面板上下文三态提示（依赖:1.1、2.1）｜文件:`static/js/components/agent_panel.js`｜要点:`panel.mount(containerEl,{papers}?)` 第二参可选（不传时行为与 r11 一致）；`setContext(next)` 接受并保存 `agentScope/papers/mode`；`renderContextHead()` 按 `resolvePaperScope` 结果区分三态——未启用（`agentScope===null`）显示「当前范围：{被动链 ids 或 未选定}（沿用查看/勾选）」；已启用非空显示「当前范围以手动勾选为准：P1、P2」；已清空/全部失效显示「未选范围，将请求澄清」或「所选论文已失效，请重新选择范围」；手动范围与 `viewing` 不一致时显式出现「以手动勾选为准」；沿用既有 `.agent-context[aria-live="polite"]`，初始化不重复播报｜验收:三态文案逐项正确；手动 P1P2 且 `viewing.card=P3` 时出现「以手动勾选为准」；清空后提示「未选范围，将请求澄清」；批次切换后上下文头取新批次 `agentScope`｜边界:纯前端增量·后端零改动

### 2.4 send() 接入范围合并与 payload 组装
- [x] 提交范围合并（依赖:1.1、1.2、2.2、2.3）｜文件:`static/js/components/agent_panel.js`｜要点:抽出 `buildPayload(batchId,text,resolution)`（可测纯函数）——`{batch_id,text,trigger_source:"natural_language"}`，仅当 `resolution.mode!=="empty"` 且 `ids` 非空时附 `paper_ids: ids.slice()`；`send(textOverride,{autoSubmit})` 保留既有无参调用，`scope` 一律由 `resolvePaperScope(getAgentScope(batchId),computePassiveScope(context),readableIds)` 计算（推荐 chip 的 `paperIds` 只用于「是否可定」，最终仍以合并结果为准）；手动已清空不附 `paper_ids`（不是 `[]`）；文本指向与范围冲突时不改写、不择一，仍同时发送文本与结构化范围交后端 r9/r12 澄清；保留 `post("/api/v1/agent", payload)` 与既有字段集合，不新增 action/端点/字段｜验收:未启用且 `viewing.card=P1` 时 `paper_ids===["P1"]`；手动 `["P1","P2"]` 且 viewing=P3 时 `paper_ids===["P1","P2"]`；已清空时请求体无 `paper_ids` 键；冲突文本仍发送并由后端返回澄清；请求体字段仅 `batch_id/text/trigger_source/paper_ids`；500 字上限沿用｜边界:纯前端增量·后端零改动

## 3. 推荐区（组 3，依赖：组 1、组 2）

### 3.1 推荐区 DOM、派生时机与输入联动
- [x] `agent_panel.js` 增加推荐区（依赖:1.3、1.4、2.2、2.3）｜文件:`static/js/components/agent_panel.js`｜要点:`suggestSlot` 插在 `inputRow` 与 `hintEl` 之间；`div.agent-suggest[aria-live="polite"][aria-label="意图推荐"]` 内含 ≤3 个 `button.suggest-chip`（`type="button"`）与 `button.suggest-refresh`「换一批」；每次派生以 `replaceChildren` 更新，隐藏时移除节点而非留空块；派生输入 `{papers:context.papers, tab:context.tab, recentMessages: 最近 ≤5 条 getAgentMessages(batchId), scope: resolvePaperScope 结果, cursor, exclude: 上一批 id}`；触发时机：首次挂载/`setContext`（批次、tab、范围变化）、范围写入后、批次论文清单刷新后、输入由非空变空；`textarea` 的 `input` 事件中 `trim()` 非空时 `suggestSlot.hidden=true` 且 `aria-hidden="true"`，清空后移除 `hidden` 并重新派生（保留 cursor，不重置）；派生结果为空时整块隐藏；`sending` 期间 chips 保持可见但禁用｜验收:可读 3 篇时显示 ≤3 条；输入任意字符即隐藏、清空后重现；范围变化后推荐随之更新；`aria-live` 播报「已更新 N 条推荐」或「暂无推荐」；依据缺失时不报错、不阻断面板（AR-47/AP-11 交互基座）｜边界:端上派生零网络；纯前端增量·后端零改动

### 3.2 推荐点击：范围可定默认直接发起，否则填充聚焦
- [x] 推荐点击行为（依赖:3.1、2.4）｜文件:`static/js/components/agent_panel.js`｜要点:`handleSuggestion(suggestion)` 在点击/Enter/Space 时触发——`isSending()` 为 `true` 时直接忽略（与发送按钮同一闸）；「范围可定」判定为 `kind==="generic"` 或（`paperIds` 非空且全部 ∈ 当前 readable 集合）；可定时调用 `send(suggestion.text,{autoSubmit:true})`（**默认行为**，AR-48），仍走同一 `send()` 与既有 `POST /api/v1/agent`，不绕过离线开关/模型授权/配额/澄清/拒答；不可定时仅 `setDraft(suggestion.text)` + `inputEl.focus()`，不提交、不猜论文；不新增 action、不直连业务接口；`paperIds` 只作判定，最终 `paper_ids` 以 2.4 合并结果为准｜验收:生效范围确定时点「比较这几篇的方法」立即发起且 `paper_ids`=当前生效范围；范围未定时只填充并聚焦、无网络请求；发送中再点 chip 不产生第二个在途请求；推荐触发的越界文本仍被既有门控拒答（四项目标决策之一：默认直接发起）｜边界:纯前端增量·后端零改动

### 3.3 「换一批」端上零外发刷新
- [x] 换一批交互（依赖:1.4、3.1）｜文件:`static/js/components/agent_panel.js`｜要点:`button.suggest-refresh` 点击时 `cursor=rotateCursor(cursor,poolSize,3)`、`exclude=当前已渲染 chip 的 id 列表`、重新 `deriveSuggestions({...input,cursor,exclude})`，`replaceChildren` 更新后焦点移到第一条（或保留当前 chip 焦点）；**不调用 `get`/`post`、不写 `localStorage`/`pr.bs`/`pr.agentPanel`**（零外发）；`rotateAndTake` 返回 `exhausted=true` 时按钮 `title`/`aria-description` 提示「候选已轮换一遍」，仍可继续点击并保持批内去重；`sending` 时按钮 `disabled`/`aria-disabled`｜验收:点击「换一批」Network 面板零新增请求、源码无 `get(`/`post(` 调用；候选池 ≥6 时连续换一批与上一批零重复；候选不足时循环但批内不重复且标 `exhausted`；「换一批」不影响草稿与范围（四项目标决策之③）｜边界:纯前端增量·后端零改动

## 4. 双形态与悬浮窗（组 4，依赖：组 1～组 3）

### 4.1 main.js 面板偏好归一化扩容
- [x] 偏好入口归一化（依赖:1.5）｜文件:`static/js/main.js`｜要点:`loadPanelPrefs()` 改为 `return normalizePanelPrefs(pref.get("pr.agentPanel", null))`（返回 `{mode,collapsed,width,floatingPosition}`，缺失/非法回 sidebar 与默认角落）；`savePanelPrefs(patch)` 先 `loadPanelPrefs()` 再 `Object.assign` 合并，最后经 `normalizePanelPrefs` 归一化写回 `pr.agentPanel`（单键扩容，不新增 `PREF_KEYS`，`store.js` 零改动）；`applyPanelWidth(width)` 继续夹取 `[280,560]` 并写 `--agent-w`；向 workspace 注入的 `panelPrefs/savePanelPrefs` 契约不变（仅返回对象多两个字段）｜验收:无 `pr.agentPanel` 时返回 `{sidebar,false,340,null}`；`mode:"foo"` 回 sidebar；`floatingPosition` 越界/非数回 `null`；旧 `collapsed/width` 读写与 r11 一致；`store.js` 的 `PREF_KEYS` 无新增键（AR-51/6.2）｜边界:纯前端增量·后端零改动
### 4.2 workspace.js 双宿主、形态编排与窄屏互斥
- [x] 工作空间形态宿主（依赖:1.5、4.1、组 2/3）｜文件:`static/js/views/workspace.js`｜要点:新增 `floatingHost`（含 `button.agent-fab` 与 `section#agent-floating-window.agent-float[role="dialog"][aria-label="阅读助手悬浮窗"]` 内 slot）与 `sidebarHost`（现 workspace 直接子节点）；`setPanelMode(mode)`：toggle `workspace.classList` 的 `is-floating`、将现有 `agentHost`（`aside.agent-panel`）`appendChild` 迁移到目标宿主（切回时 `insertBefore(agentHost,drawerMask)`）、同步形态按钮 `aria-pressed`、`ctx.savePanelPrefs({mode})`、切 floating 时先 `closeDrawer()`（移除 `.is-open`、mask `.is-open`、`drawerBtn aria-expanded=false`）；≤1024px 任一时刻只允许一种呈现；切回 sidebar 恢复既有 `collapsed/width`（`applyPanelPrefs`）；不调用 `panel.destroy()`/`createAgentPanel()`、不重挂主区域；保留 `workspace.appendChild(agentHost)` 字面以满足 r11 静态断言｜验收:切 floating 后主区域占满单列且仅显示 FAB；切回 sidebar 恢复折叠状态与宽度；窄屏开抽屉后切浮窗抽屉与遮罩自动关闭、无叠加；形态按钮 `aria-pressed` 与当前形态一致（AP-13/AP-14/AR-55，设计遗留第 3 项）｜边界:纯前端增量·后端零改动

### 4.3 FAB、小窗开合、拖动与位置记忆
- [x] 悬浮窗开合与拖动（依赖:1.5、4.2）｜文件:`static/js/views/workspace.js`、`static/js/components/agent_panel.js`｜要点:FAB 常驻（`aria-label="打开阅读助手"`、`aria-expanded`、`aria-controls="agent-floating-window"`），点击 `toggleFloating(open)`；小窗为 `role="dialog"` 且**不设** `aria-modal`，非模态不锁页面滚动；`panel.setFloatingOpen(open)` 加/移除 `.is-open`，展开后 `requestAnimationFrame` 聚焦输入区，收起后焦点回 FAB，Esc 收起并阻止冒泡；拖动：`.agent-float-drag-handle` `pointerdown` 记录起点与当前 position、`setPointerCapture`、位移 >4px 才算拖动、`pointermove` 经 `clampFloatingPosition` 实时写 `left/top`（仅 DOM）、`pointerup` 再夹取并 `savePanelPrefs({floatingPosition})`（位移 <4px 视为点击不保存）；下次展开读 `panelPrefs.floatingPosition` 经 clamp 应用，缺失/非法用 `defaultFloatingPosition`；`window.resize` 重夹取；动画未完成时反向点击以最后目标态为准（幂等）｜验收:展开焦点在输入区、Esc 收起焦点回 FAB；拖动到新位置刷新后小窗在记忆位置附近且不超出视口；拖出视口边缘被夹回可见区；快速连点最终形态与最后操作一致（四项目标决策之二：拖动 + 位置记忆）｜边界:纯前端增量·后端零改动

### 4.4 CSS 双形态、非线性动画与窄屏
- [x] 两套样式与动画（依赖:4.2、4.3）｜文件:`static/css/layout.css`、`static/css/components.css`｜要点:`layout.css`——`.app-workspace.is-floating{grid-template-columns:minmax(0,1fr)}`（第 2 列归零）、floating 下 sidebarHost 隐藏、`.agent-fab{position:fixed;right:16px;bottom:16px}`、`.agent-float{position:fixed;z-index:45（>drawer40、<modal60、<toast80；实现注释登记与 design 3.4.3 早期值 34 的差异）、width:min(360px,92vw)、max-height:min(560px,calc(100vh - 56px - 16px))}`、≤1024px 小窗 `min(92vw,360px)` 且抽屉/小窗互斥；`components.css`——`.agent-mode-switch`、`.agent-scope-*`（展开列表 `max-height:220px`、窄屏 `40vh`、`overflow:auto`）、`.agent-suggest/.suggest-chip/.suggest-refresh`、`.agent-fab`（圆角/阴影/渐变沿用既有 `brand-mark`/`btn-primary` 语言）、`.agent-float`、`.agent-float-drag-handle`；动画 `.agent-float{transform-origin:bottom right;opacity:0;transform:scale(.92) translateY(12px);transition:transform 240ms cubic-bezier(0.22,1,0.36,1),opacity 180ms ease-out}`、`.is-open{opacity:1;transform:none}`；`@media (prefers-reduced-motion:reduce)` 关闭 transition/animation｜验收:展开/收起时长落在 150–300ms 且为非线性缓动；reduced-motion 下直接显隐；375px 无整页横向滚动、小窗不溢出；窄屏抽屉+小窗不同现；既有 `.app-workspace/.agent-panel/.is-collapsed/.drawer-mask/1024px` 断言仍通过（AR-50/AR-55/AP-14）｜边界:零外部组件库；纯前端增量·后端零改动

### 4.5 形态切换状态零丢失与在途任务连续
- [x] 状态保留（依赖:3.2、4.2）｜文件:`static/js/components/agent_panel.js`、`static/js/views/workspace.js`｜要点:`textarea` 的 `input` 事件实时写 `updateBatchState(batchId,{drafts:{...state.drafts,agent:value.slice(0,500)}})`，`mount`/`setContext` 从 `drafts.agent` 回填，发送成功清空、失败恢复；形态切换只迁移 DOM 引用，不 `destroy`、不重建会话、不取消 `resumeCancel`/`pollTask` 句柄；`send()` 内闭包 `batchId` 与 `logSlot` 引用在迁移后仍有效；任务终态由 `panel.notifyTaskTerminal` 在当前形态输出；手动范围存于 `BatchState.agentScope` 随批次键保留；推荐 cursor 为组件内存，切换保留、刷新重置｜验收:侧栏输入草稿后切 floating 草稿与聊天完整保留；floating 设手动范围切回 sidebar 范围保持并同步显示；切换时存在在途任务，登记/轮询不中断且完成后在当前形态提示；折叠/宽度偏好切换后保留（AR-49/VR-07）｜边界:纯前端增量·后端零改动

## 5. 无障碍（组 5，依赖：组 2～组 4）

### 5.1 新增控件键盘可达与 ARIA 语义
- [x] 逐控件补齐 ARIA（依赖:组 2～4）｜文件:`static/js/components/agent_panel.js`、`static/js/views/workspace.js`｜要点:按 design 3.5.2 清单逐项——`.agent-scope-toggle`（`aria-expanded`/`aria-controls`/`aria-haspopup`）、`.agent-scope-list`（`role="group"`、`aria-label`）、`.agent-scope-item`（`role="checkbox"`、`aria-checked`、`aria-disabled`、`aria-label="{id} {标题} {可读状态}"`）、`.agent-scope-count`（`aria-live="polite"`）、`.agent-context-head`（`aria-live="polite"`）、`.agent-suggests`（`role="listbox"`、`aria-label`、`aria-live`）、单个推荐（`role="option"`、`aria-selected`、roving tabindex：当前项 `0` 其余 `-1`）、`.agent-suggest-refresh`（`aria-label`）、形态切换（`role="group"` + 双 button `aria-pressed`，或 `role="switch"`）、`.agent-fab`（`aria-label`/`aria-expanded`/`aria-controls`）、`.agent-float`（`role="dialog"`、`aria-label`、不设 `aria-modal`）、`.agent-float-drag-handle`（`aria-label`）；键盘路径：Tab 进入、Enter/Space 激活、Esc 收起、推荐 `←→`/`Home/End` 移动；`sending` 期间用 `aria-disabled` 保留可聚焦性而非整体禁用｜验收:仅键盘可完成展开范围、勾选、移动并激活推荐、切换形态、展开小窗并发送、Esc 收起；推荐更新经 `aria-live` 播报；FAB 聚焦可朗读用途与展开状态；范围项标签可读（AR-54/VR-09）｜边界:纯前端增量·后端零改动

### 5.2 焦点管理、非模态焦点循环与可见焦点环
- [x] 焦点与动效无障碍（依赖:4.3、5.1）｜文件:`static/js/views/workspace.js`、`static/css/components.css`｜要点:展开→输入区聚焦（reduced-motion 直接聚焦）、Esc/关闭按钮/再次点 FAB→焦点归还 FAB；小窗非模态：Tab 在小窗控件间自然移动，到末尾回 FAB/首控件、Shift+Tab 反向，不劫持主区域点击与滚动；切形态时若焦点在原输入区，迁移后仍聚焦同一 `inputEl`（DOM 未重建），若在形态按钮则留在按钮并更新 `aria-pressed`；`:focus-visible` 统一可见焦点环，不覆盖全局 outline，除推荐组 roving 外不设 `tabindex="-1"`；动画期间不移动焦点、不禁用整个面板｜验收:键盘全流程焦点始终可见且不丢失；Esc 后焦点回 FAB；形态切换后焦点保持在原控件类别；不出现把用户困在小窗的焦点陷阱（可退出）；无可见焦点环缺失（AR-50/AR-54）｜边界:纯前端增量·后端零改动

## 6. 测试建设（组 6，依赖：组 1～组 5）

### 6.1 tests_js/agent_scope.test.js
- [x] 新建范围纯函数单测（依赖:1.1、1.2）｜文件:`tests_js/agent_scope.test.js`（新增）｜要点:`node:test` + `node:assert/strict` 直接 import 真实模块（纯函数无需 DOM）；用例——`normalizeAgentScope` 的 `null`/非法/去重/保留 `[]`；`computePassiveScope` 与既有 `paperScope` 同序（viewing→compare→qa→selections→null）；`resolvePaperScope` 四情形（未启用走被动、手动非空覆盖、已清空 `ids` 为 `null`、全部失效 `reason==="all_stale"`）；`pruneAgentScope` 保留有效项与 `removed`；输入不被原地修改；A/B 批次由调用方传不同 `agentScope` 时互不影响｜验收:`node --test tests_js/agent_scope.test.js` 全绿；用例可在缺陷实现上复现失败（锚点有效）；不 mock DOM、不联网、零第三方依赖（VR-05 单测项）｜边界:只新增文件，不改既有用例；纯前端增量·后端零改动

### 6.2 tests_js/agent_suggest.test.js
- [x] 新建推荐派生单测（依赖:1.3、1.4）｜文件:`tests_js/agent_suggest.test.js`（新增）｜要点:用例——可读为空仅通用起手式且 ≤3；单篇+card 命中速读类；2–5 篇+compare 命中比较类；单篇+qa / 多篇+qa；无范围出现不依赖论文的通用项；输入/输出去重（`id` 与 `text`）；readable 不足时不含需论文项；`isSafeSuggestion` 拒绝删除/移除/生成正文/续写/扩写/全文翻译/润色与伪造 `paper_id`；`rotateCursor` 环形推进（含负值）；`rotateAndTake` 候选充足零重复、耗尽 `exhausted===true` 且批内不重复；连续 5 次换一批无重复；非法 `input` 返回 `[]`｜验收:`node --test tests_js/agent_suggest.test.js` 全绿；断言「exhausted 标记」与「零外发」语义；覆盖 VR-06/AP-12 单测项｜边界:只新增文件，不改既有用例；纯前端增量·后端零改动
### 6.3 tests_js/panel_prefs.test.js
- [x] 新建偏好归一化单测（依赖:1.5）｜文件:`tests_js/panel_prefs.test.js`（新增）｜要点:`node:test` + `node:assert/strict` 直接 import `panel_prefs.js`（纯函数，零 DOM/零 storage）；用例——`normalizeMode` 仅 `sidebar`/`floating` 合法、其余（`undefined`/`null`/`"foo"`/数字）回 `sidebar`；`normalizePanelPrefs(null/undefined/{})` 得 `{mode:"sidebar",collapsed:false,width:340,floatingPosition:null}`；旧字段 `collapsed:true`、`width:420` 原样保留；`width` 越界夹取到 `[280,560]`、`NaN`/字符串回 `340`；`floatingPosition` 非对象/缺字段/`NaN` 回 `null`；`clampFloatingPosition` 四角越界与负坐标（`{x:-999,y:-999}`）夹回 `margin=8`/`topbar=56` 内；`{x:NaN,y:0}` 走默认右下锚点后再夹取；`defaultFloatingPosition` 在 1440×900 与 375×667 下均完全落在视口内；**断言函数不触碰 `localStorage`**（调用前后对 `global.window` 桩计数为零）｜验收:`node --test tests_js/panel_prefs.test.js` 全绿；座标夹取与形态回退断言齐全；不写任何存储键（AR-51/6.2/VR-07 单测项）｜边界:只新增文件，不改既有用例；不 import `main.js`/`api.js`；纯前端增量·后端零改动

### 6.4 tests/test_r13_frontend_static.py
- [x] 新建前端静态约束测试（依赖:组 1～5 文件落地）｜文件:`tests/test_r13_frontend_static.py`（新增）｜要点:沿用 `tests/test_r11_frontend_static.py` 的 `_read`/`_exists` 风格（unittest，纯文件读取，零浏览器）；断言项——①三个新模块 `static/js/{agent_scope,agent_suggest,panel_prefs}.js` 与三个新测试文件存在；②`agent_scope.js`/`agent_suggest.js`/`panel_prefs.js` 源码不含 `fetch(`、`XMLHttpRequest`、`import.*api\.js`、`localStorage`；③`agent_panel.js`/`workspace.js` 不含新增端点字面量（`/api/v1/` 仅允许既有 `agent`/`papers` 路径），请求体字段仍为 `batch_id`/`text`/`trigger_source`/`paper_ids`；④`store.js` 的 `PREF_KEYS` 无新增项、`pr.bs.` 前缀唯一、无 `api_key|credential|token|password` 类键名出现在 `static/js/`；⑤`agent_suggest.js` 无 `setItem`（推荐不持久化）；⑥`static/index.html` 未新增 `<script>` 标签（新模块经既有 import 图引入）；⑦ARIA 关键字存在性——`aria-expanded`/`aria-controls`/`aria-live`/`aria-pressed`/`role="dialog"`/`aria-modal` 不得出现在浮窗（用负向断言）；⑧`layout.css` 含 `.agent-fab`/`.agent-float`/`is-floating` 与 `prefers-reduced-motion`，`z-index:45`；⑨`app/agent_service.py`、`web/handler.py`、`core/`、`infra/` 的 mtime/SHA-256 与本增量开始前基线一致（以 `test_r12` 归档的哈希清单为准，缺失则改为断言「文件未被本次提交修改」的 git 状态占位并在报告中标注）｜验收:`python -m unittest tests.test_r13_frontend_static -q` 全绿；逐项失败信息可定位到文件与关键字；纳入全量 pytest 后总数 +1 类；不依赖网络/浏览器（AR-52/AR-53/AR-54/VR-08/VR-09 静态项）｜边界:只新增文件，不改既有测试断言；纯前端增量·后端零改动

## 7. 全量回归与交付收尾（组 7，依赖：组 1～组 6）

### 7.1 全量回归红线与新增用例独立计数
- [x] 执行全量回归（依赖:组 1～组 6 全部落地）｜文件:无改动（只读执行与记录）｜要点:按 design 3.5.1 回归顺序执行——①`python -m unittest discover -s tests -t . -q`（既有 **535** 项 + 新增 `test_r13_frontend_static` 等，**零失败**；若失败逐项分析是否与本增量改动有因果关系，禁止改动既有断言来「修绿」）；②`node --test tests_js/`（既有 **24** 项 + `agent_scope`/`agent_suggest`/`panel_prefs` 三个新文件，**零失败**）；③`python -m unittest tests.test_zero_deps -q`（新增 JS/py 文件自动纳入零依赖扫描，不得引入第三方包或 CDN）；④既有用例零改写核验（`git diff --stat` 中 `tests_js/batch_state.test.js`、`tests/test_r11_frontend_static.py` 等既有测试文件无改动）；⑤记录新增用例数（Python 新增类数、JS 新增 test 数）与总数变化，写入交付说明｜验收:Python 与 JS 两套测试全绿，既有 535/24 项数量只增不减；零依赖扫描通过；既有测试文件 `git diff` 为空；失败项（若有）均有归因说明，无「改断言使测试通过」的痕迹（VR-11）｜边界:不修改生产代码语义来迁就测试；本轮不做 Git 提交；纯前端增量·后端零改动

### 7.2 VR-05～VR-11 逐条核验与人工项如实标注
- [x] 逐条核验验收判据（依赖:6.1～6.4、7.1）｜文件:无改动（核验清单）｜要点:按 spec VR-05～VR-11 逐条给出「证据来源 + 结论」——**自动化项**：VR-05 范围优先级（6.1 单测 + 2.4 请求体断言）、VR-06 推荐生成与点击（6.2 单测 + 3.2 行为）、VR-07 形态与持久化（6.3 单测 + 4.1/4.5 代码路径）、VR-08 离线零外发（6.4 静态断言 + 3.3 源码无 `get(`/`post(`）、VR-09 键盘路径（6.4 ARIA 存在性静态项）、VR-11 回归基线（7.1 结果）；**人工浏览器项（必须真实浏览器操作，不得以静态断言冒充）**：VR-05 面板内勾选/清空/切批次的实际表现、VR-06 点击推荐真实发起与「换一批」Network 零请求、VR-07 拖动位置记忆刷新后复现、VR-08 断网下推荐区与换一批可用、VR-09 纯键盘全流程（Tab/Enter/Space/Esc/←→）、VR-10 桌面 1440px 与 375px 窄屏无横向滚动、抽屉与小窗互斥、VR-11 桌面+窄屏双形态冒烟；每项标注「已验证（证据）/未验证（原因）」｜验收:VR-05～VR-11 全部有结论行，无空白项；人工项若当前环境无法执行（无浏览器/无素材）如实写「未验证（原因）」并说明复核方式，禁止伪造通过；截图/操作步骤清单随交付说明附出（AR-49～AR-55 验收闭环）｜边界:核验过程不改产品代码；纯前端增量·后端零改动
### 7.3 后端零改动终核与交付说明
- [x] 交付收尾（依赖:7.1、7.2）｜文件:无改动（只读核对，不改 `data/`、不改凭据）｜要点:①**后端零改动终核**——对 `app/agent_service.py`、`web/handler.py`、`app/*.py` 其余文件、`core/**`、`infra/**`、`data/config/*.json` 与本增量开始前基线逐一比对：`git status --short` 中不得出现上述路径（或在任务开始前已归档的 SHA-256 清单逐一致）；`POST /api/v1/agent` 与 `GET /api/v1/agent` 请求/响应字段集合与 r12 完全一致（复用 6.4 断言证据），无新增端点/字段/环境变量；②**前端不动面复核**——`static/js/{api,dom,fmt,store,route_core,task_registry,context}.js` 与五视图文件零改动，`static/index.html` 无新增 `<script>`，localStorage 键仍只有 `pr.agentPanel` 与 `pr.bs.*`；③**合规复核**——无凭据字段/密钥写入前端或日志，无第三方依赖/CDN/构建产物，推荐区与「换一批」离线可用；④**未验证项汇总**——把 7.2 中「未验证」条目集中列出（含原因与建议复核人/环境），交付说明不得出现「全部通过」等与记录不符的表述；⑤交付说明按既有偏好精简输出：改动面文件清单（3 新增 JS + 6 修改 + 4 新增测试）、测试证据（535+ 与 24+ 的实测数字）、人工验收证据留存位置、已知限制；⑥**不做 Git 提交/推送**，不修改 `data/`、不放宽任何开关与配额｜验收:后端与不动面 `git status`/哈希核对零差异；契约字段集合断言通过；未验证项如实汇总；交付说明与实测记录一致；工作区除允许改动面外无其他变更（AR-53、6.3、红线约束）｜边界:本任务为只读核验与文档化，不产生产品代码变更；纯前端增量·后端零改动

---

**r13 任务统计与依赖回顾**：共 **7 个任务组、27 项任务**（组 1：1.1～1.6 共 6 项；组 2：2.1～2.4 共 4 项；组 3：3.1～3.3 共 3 项；组 4：4.1～4.5 共 5 项；组 5：5.1～5.2 共 2 项；组 6：6.1～6.4 共 4 项；组 7：7.1～7.3 共 3 项）。依赖链：组 1（1.1→1.2→1.6，1.3/1.4/1.5 可并行）→ 组 2 → 组 3 → 组 4（依赖 1.5/4.1）→ 组 5 → 组 6 → 组 7。四项用户决策分别固化在 3.2、1.5+4.3、1.4+3.3、1.6+2.2；设计遗留三项默认分别固化在 1.4/6.2、2.2/2.4、4.2。任务全部落地后由实现代理执行编码，本文件不包含任何代码实现。
---

# 增量 r14 编码任务清单（阶段 18，2026-12-03）

> 依据：`.codeartsdoer/specs/paper_reading_helper/spec.md`「增量 r14：悬浮球一体化与模型供应商选择需求规格」（AR-56～AR-62、AP-15～AP-17、VR-12～VR-17、第 8 章数据约束、第 9 章范围外）与 `design.md`「增量 r14 技术设计」（4.1 实现模型与状态机 / 4.2 前端接口 / 4.3 数据模型 / 4.4 悬浮球、拖动阈值、completeEndpoint、设置页联动、r7 兼容 / 4.5 无障碍 / 4.6 测试策略 / 4.7 映射 / 4.8 风险回滚）。
> **定位（硬约束）**：纯前端增量、后端零改动。`app/`、`web/`、`core/`、`infra/`、`data/` 与既有 API 契约零改动；`POST /api/v1/agent`、`GET /api/v1/agent`、`PUT /api/v1/settings/model`、`POST /api/v1/settings/model/test` 契约不变；不新增端点、请求字段、localStorage 键、第三方依赖或 CDN。
> **改动面**：新增 `static/js/model_providers.js`、`tests_js/model_providers.test.js`、`tests/test_r14_frontend_static.py`；修改 `static/js/views/workspace.js`、`static/js/views/settings.js`、`static/js/panel_prefs.js`（仅可选纯函数增量）、`static/css/layout.css`、`static/css/components.css`；扩容 `tests_js/panel_prefs.test.js`（仅新增 test 块）。
> **不动面**：`static/js/{api,dom,fmt,store,route_core,task_registry,context}.js`、五视图（`papers/qa/card/compare/meta`）、`static/index.html`（不新增 `<script>`）、`pr.agentPanel` 既有键名与 `pr.bs.*` 前缀、供应商选择不持久化。
> **红线**：Python **545** 项（535 既有 + r13 新增 10）与前端 **61** 项（24 既有 + r13 新增 37）零失败；新增用例只以新文件/新方法加入，**不改既有断言语义**；离线零外发；无凭据回显；零框架/零构建/零第三方依赖。
> **本轮不做**：Git 提交与推送、自动联网、修改 `data/` 与凭据、运行时拉取厂商 `/models`、悬浮球吸附边缘等进阶手势。
> **执行顺序**：组 1 → 组 2 → 组 3 → 组 4 → 组 5 → 组 6。组 1 内 1.1（测试先行）→ 1.2 → 1.3 → 1.4；组 2 依赖组 1 的常量口径但不依赖其运行时；组 2 与组 3 分属不同文件可并行，同文件内必须串行；组 4 依赖组 2/组 3 的 DOM 类名落定；组 5 依赖组 1～组 4 文件落地；组 6 依赖全部。

## 需求覆盖映射

| 需求 | 任务 | 需求 | 任务 |
|------|------|------|------|
| AR-56 悬浮球拖动与位置记忆 | 2.2、2.3、3.6 | AP-15 悬浮球形态与无障碍 | 2.4、4.1 |
| AR-57 点击展开/收缩同一对象 | 2.3、2.6 | AP-16 展开/收缩动画锚点 | 2.3、4.1 |
| AR-58 点击与拖动区分 | 2.1、2.2、5.2 | AP-17 设置页供应商/模型联动 | 3.1、3.2、3.3、3.5 |
| AR-59 供应商下拉与默认参数 | 1.2、3.1 | VR-12 拖动与点击/拖动区分 | 2.1、2.2、2.3、6.2 |
| AR-60 模型下拉按供应商 | 1.2、3.2、3.6 | VR-13 键盘与 ARIA | 2.4、4.1、6.2 |
| AR-61 自动补齐 `/chat/completions` | 1.3、3.3、5.1 | VR-14 收缩状态保持与双形态兼容 | 2.5、2.6、6.2 |
| AR-62 保存前校验与提示 | 1.3、3.4、3.5 | VR-15 供应商与模型联动 | 3.1、3.2、3.5、6.2 |
| 8.1 供应商模板无凭据 | 1.4、5.1、6.3 | VR-16 端点补齐边界 | 1.3、5.1、6.2 |
| 8.2 位置复用不新增键 | 2.3、2.5、6.3 | VR-17 安全与离线回归 | 3.5、6.1、6.2、6.3 |
| 8.3 配置结构不迁移 | 3.4、6.3 | 8.4 完整端点提交与 r7 幂等 | 1.3、3.3、3.4 |

**覆盖自检**：AR-56～AR-62（7 条）、AP-15～AP-17（3 条）、VR-12～VR-17（6 条）共 16 条已逐条映射；第 8 章 4 条数据约束另在三列登记；无悬空需求、无孤立任务。

## 1. 模型供应商纯函数模块（组 1，依赖：无）

### 1.1 测试先行的行为基线
- [x] 测试先行：新建 `tests_js/model_providers.test.js` 行为基线（依赖:无）｜文件:`tests_js/model_providers.test.js`（新增）｜要点:用 `node:test` + `node:assert/strict` 直接 `import` 待实现的 `../static/js/model_providers.js`；先落三组最小用例形成红基线——①`completeEndpoint` 六类地址（域名根、`/v1`、`/v1/`、完整 `/chat/completions`、末尾斜杠、GLM `/api/paas/v4`）的期望值；②非法输入（空串/空白、纯文本、`ftp://`、`javascript:`）的 `ok:false` 与 `reason`；③幂等（对首次输出再调用值不变且 `appended===false`）。此阶段允许因模块不存在而整体失败，作为测试先行的证据｜验收:`node --test tests_js/model_providers.test.js` 可执行，失败原因明确指向缺失模块或未实现断言；六类/非法/幂等用例清单齐全；用例不含 DOM、网络与第三方依赖｜边界:只新增文件；不改既有测试；纯前端增量·后端零改动

### 1.2 PROVIDERS、MODEL_CATALOG 与 getProvider
- [x] 新建供应商模板模块（依赖:1.1）｜文件:`static/js/model_providers.js`（新增）｜要点:导出只读常量 `PROVIDERS`——至少含 `deepseek`（`https://api.deepseek.com`，Bearer 提示，deepseek-chat/reasoner/flash）、`zhipu`（`https://open.bigmodel.cn/api/paas/v4`，API Key 提示，glm-4.5/4.5-air/4-plus/4-flash）、`openai`（`https://api.openai.com/v1`）、`qwen`（`https://dashscope.aliyuncs.com/compatible-mode/v1`）、`moonshot`（`https://api.moonshot.cn/v1`）与 `custom`（空 `baseUrl`、空 `models`）；字段固定 `{id,name,baseUrl,authHint,models}`，另导出 `MODEL_CATALOG`（按 id 索引，可由 PROVIDERS 派生）；`getProvider(id)` 对未知/空/非字符串一律回退 `custom`，返回副本或冻结对象，调用方修改不得污染常量｜验收:五个预置供应商标识齐全；`getProvider("unknown").id==="custom"`；`getProvider(undefined)` 不抛错；模板序列化后不含任何凭据类键名｜边界:模块零 import、零 DOM、零 storage；不得含明文凭据；纯前端增量·后端零改动

### 1.3 completeEndpoint 端点补齐纯函数
- [x] 实现端点补齐（依赖:1.2）｜文件:`static/js/model_providers.js`｜要点:按 design 4.4.3 实现 `completeEndpoint(raw) -> {ok, value, appended, reason?}`——`String(raw ?? "").trim()` 后空串返回 `{ok:false,reason:"empty"}`；`new URL` 失败返回 `invalid`；协议非 `http:`/`https:` 返回 `scheme`；`pathname.replace(/\/+$/, "")` 去末尾斜杠；`/\/chat\/completions$/i` 命中则原样；空路径追加 `/chat/completions`；其余路径统一追加 `/chat/completions`（自然覆盖 `/v1`、`/api/paas/v4`、`/compatible-mode/v1`）；输出 `url.origin + next` 并**丢弃 query/hash**；`appended = next !== path`。函数不得读写 DOM/storage/网络，不修改入参｜验收:六类输入输出与 design 4.4.3 表逐字一致；`https://x.com/v1/chat/completions/` 归一为无尾斜杠且不二次追加；`https://x.com/v1?k=1#h` 丢弃 query/hash；`completeEndpoint("")` 为 `empty`；`ftp://x` 为 `scheme`；`abc` 为 `invalid`；对首次结果再次调用 `appended===false` 且 `value` 不变｜边界:纯函数；不改变后端 r7 归一化口径；纯前端增量·后端零改动

### 1.4 无凭据与纯函数性固化
- [x] 模板与模块约束固化（依赖:1.2、1.3）｜文件:`static/js/model_providers.js`｜要点:在模块内以注释登记「模板仅前端静态常量、不含凭据」「运行时拉取列为后续增强」；确保导出集合仅 `PROVIDERS`/`MODEL_CATALOG`/`getProvider`/`completeEndpoint`（可加 `ORB_DRAG_THRESHOLD` 之外的辅助常量，但不得引入状态）；源码不得出现 `fetch(`、`XMLHttpRequest`、`localStorage`、`api.js`、`import` 第三方包；鉴权提示只描述「Bearer 凭证 / API Key」形态，不出现真实密钥样例｜验收:静态扫描无网络/存储/接口层引用；`PROVIDERS` 每条键集合 ⊆ `{id,name,baseUrl,authHint,models}`；`JSON.stringify(PROVIDERS)` 不匹配 `/api[_-]?key|token|password|credential|authorization|secret/i`；`node --check static/js/model_providers.js` 通过｜边界:零依赖；纯前端增量·后端零改动

## 2. 悬浮球一体化（组 2，依赖：组 1，可与组 3 并行）

### 2.1 isClickGesture 纯函数与阈值单点
- [x] 抽出点击/拖动判定纯函数（依赖:无）｜文件:`static/js/panel_prefs.js`、`static/js/views/workspace.js`｜要点:在 `panel_prefs.js` 追加 `export const ORB_DRAG_THRESHOLD = 4` 与 `export function isClickGesture(dx, dy, threshold = ORB_DRAG_THRESHOLD)`，实现 `Math.hypot(dx,dy) <= threshold`（非有限数按「非点击」返回 `false`，阈值非负有限数才采用，否则回落 4）；`workspace.js` 从该模块 import，拖动路径与点击路径共用同一判定，避免阈值双写；若评估后不抽出，必须保留在 workspace 内部并导出可测函数，且 5.2 测试仍覆盖阈值上下边界｜验收:`isClickGesture(4,0)===true`、`(0,4)===true`、`(3,3)===false`（`Math.hypot≈4.24`）、`(0,0)===true`、`(5,0)===false`；负位移按绝对值语义；函数零 DOM/零 storage；既有 `panel_prefs.js` 导出零改动｜边界:仅纯函数增量；不改变 `normalize/ clamp/ defaultFloatingPosition` 行为；纯前端增量·后端零改动

### 2.2 orb 指针拖动、位置夹取与记忆
- [x] 悬浮球可拖动（依赖:2.1）｜文件:`static/js/views/workspace.js`｜要点:复用 `button#agent-fab` 作为 orb，新增 `onOrbPointerDown/Move/Up`：`pointerdown` 记录起点与球当前 `left/top`、`setPointerCapture`、`event.preventDefault()` 防文本选中；`pointermove` 以 `isClickGesture` 判定，超过阈值进入 dragging 并实时写 `left/top`；`pointerup` 时 dragging 分支先 `clampFloatingPosition(pos, viewportSize(), orbSize)` 再 `ctx.savePanelPrefs({floatingPosition:pos})`，**不展开**；`pointercancel` 复位拖动状态且不展开；拖动期间给 orb 加 `is-dragging` 类、释放移除；位置仅写既有 `pr.agentPanel.floatingPosition`，**不新增 localStorage 键**；球尺寸取 `getBoundingClientRect()`，缺失时回退 48×48｜验收:拖动超过 4px 松手仅移动、窗口不展开；拖向四边被夹回 `POSITION_MARGIN/ TOPBAR_HEIGHT` 安全区且完整可见；刷新后球回到记忆位置；`localStorage` 键集合无新增；`pointercancel`/异常中断不残留 dragging 态｜边界:复用既有 `clampFloatingPosition`，不重写夹取算法；纯前端增量·后端零改动

### 2.3 点击展开、再点/Esc 收缩与球隐藏回位
- [x] 球窗同一对象开合（依赖:2.2）｜文件:`static/js/views/workspace.js`｜要点:改造单一出口 `toggleFloating(open)` 为状态机 `orb-closed ⇄ window-open`（拖动为瞬时态）——展开时 `orb.hidden=true`、`floatWindow.classList.add("is-open")`、按球中心相对窗口计算 `--agent-orb-origin-x/y` 供动画锚点、`aria-expanded="true"`、`requestAnimationFrame` 聚焦输入区；收缩时移除 `is-open`、过渡结束（`transitionend` 或 240ms 兜底）后 `orb.hidden=false` 并 `orb.focus()`、`aria-expanded="false"`；球位置始终取 `pr.agentPanel.floatingPosition` 经 `clampFloatingPosition` 应用；窗口收起控件、Esc、切回侧栏三条路径统一走 `toggleFloating(false)`；展开时球不得残留可见｜验收:点击球后球隐藏、窗口以球位置为锚点展开；点击「收起」/Esc 后窗口收起、球在原记忆位置出现且获得焦点；再次展开位置不漂移；`aria-expanded` 与形态一致；不出现「球和窗同时可见」｜边界:动画 150–300ms（实现取 240ms）；reduced-motion 由 4.1 处理；纯前端增量·后端零改动

### 2.4 焦点管理与 ARIA（AP-15）
- [x] 无障碍语义与焦点（依赖:2.3）｜文件:`static/js/views/workspace.js`｜要点:orb 保留原生 `button`，固定 `aria-controls="agent-floating-window"`、`aria-label="阅读助手悬浮球"`、动态 `aria-expanded`；窗口保持 `role="dialog"`、`aria-label`、**不设 `aria-modal`**；展开后焦点进面板输入区（`textarea, input`），Esc `stopPropagation` → 收缩 → 焦点回 orb；收起按钮同理；Tab 非陷阱：窗口末项 → orb、orb → 窗口首项（保留既有依赖 `fab` 的循环逻辑，球隐藏时该分支不可达）；键盘 Enter/Space 由原生 button 触发展开｜验收:纯键盘 Tab 聚焦球 → Enter 展开且焦点在输入区 → Esc 收起且焦点回球；`aria-expanded` 随形态翻转；`aria-controls` 指向窗口 id；窗口无 `aria-modal`；不劫持主区域滚动与点击｜边界:非模态；不改面板内部既有 ARIA；纯前端增量·后端零改动

### 2.5 与双形态/抽屉互斥及状态零丢失
- [x] 形态互斥与状态连续（依赖:2.3、2.4）｜文件:`static/js/views/workspace.js`｜要点:切回 sidebar 时先 `toggleFloating(false)` 再迁移 `agentHost`（复用既有 `insertBefore(agentHost, drawerMask)`），保证球不残留；`setPanelMode("floating")` 继续 `closeDrawer()`；≤1024px 抽屉与悬浮窗互斥口径不变；展开/收缩只切容器可见性与 `hidden`，**不** `panel.destroy()`、不重建 `createAgentPanel()`、不取消 `resumeCancel`/`pollTask`；`toggleDrawer` 在 floating 态仍早退；`resize` 时若窗口开着重算夹取、球态重夹球位置｜验收:侧栏草稿/聊天/在途任务在「展开→收缩→再展开」后零丢失；切回侧栏后无球残留；窄屏开抽屉后切浮窗抽屉自动关闭；切形态不产生重复请求；形态偏好仍写 `pr.agentPanel.mode`｜边界:不改 r13 形态语义与偏好键；纯前端增量·后端零改动

### 2.6 状态机竞态守卫与单出口
- [x] 竞态与误触防护（依赖:2.2、2.3）｜文件:`static/js/views/workspace.js`｜要点:`dragging` 期间 `pointerup` 只保存位置、绝不调用展开；`pointerdown` 到 `pointerup` 之间抑制 `click` 的二次展开（以拖动标志或 `preventDefault` 保证一次手势只产生一个结果）；动画进行中反向操作以最后目标态为准（`toggleFloating` 幂等，重复调用同值不重复聚焦/不重复过渡）；窗口关闭过渡期间拒绝重复展开导致的双开；所有开合只经 `toggleFloating` 单出口，禁止旁路直接增删 `is-open`；`pointercancel` 与窗口失焦不遗留 dragging/focus 异常｜验收:连续快速点击球结果与最后一次操作一致、无「球隐藏窗未开」；拖动后松手不触发展开；拖动与 Esc/收起按钮竞争不产生双开；源码中 `classList.toggle("is-open"` / `classList.add("is-open"` 仅出现在单一出口函数内｜边界:不引入新状态存储；纯前端增量·后端零改动

## 3. 设置页供应商与模型选择（组 3，依赖：组 1，可与组 2 并行）

### 3.1 供应商下拉与默认参数预填
- [x] 供应商下拉（依赖:1.2）｜文件:`static/js/views/settings.js`｜要点:在 `renderModel()` 的地址输入前插入 `label.field` + `select.input#model-provider`（`aria-label="模型供应商"`），选项由 `PROVIDERS` 生成（含「自定义供应商」）；`change` 时 `getProvider(value)`：非 custom 预填 `addressInput.value = baseUrl`、刷新模型下拉与 `authHint` 提示；custom 清空预填并允许自由输入；初始选中优先按当前已存地址前缀匹配供应商，匹配不到则 custom（仅 UI 推断，不持久化供应商）；鉴权提示放入 `span.auth-hint`，文案来自模板｜验收:选 DeepSeek 地址变 `https://api.deepseek.com` 且提示 Bearer；选智谱 GLM 地址变 `https://open.bigmodel.cn/api/paas/v4` 且提示 API Key；选 custom 地址可编辑且不强制清空已输入值；供应商选择不写任何存储键｜边界:纯本地联动；不新增端点；纯前端增量·后端零改动

### 3.2 模型下拉按供应商展示与手填回退
- [x] 模型下拉（依赖:3.1）｜文件:`static/js/views/settings.js`｜要点:模型区改为 `select.input#model-catalog`（预置模型来自 `getProvider(current).models`）+ 「自定义…」选项；选具体模型时同步 `modelInput.value`，选「自定义…」时显示/聚焦自由输入 `modelInput`；custom 供应商默认显示自由输入且清单为空；模型名可留空（沿用既有可空语义，不新增必填）；下拉与手填双向同步，手填值不在清单时下拉显示「自定义…」｜验收:选 DeepSeek 后下拉含 deepseek-chat/reasoner/flash 且可直选；选「自定义…」可手填并保存；切换供应商后清单随之更新；清单为空不报错、可手填；离线时仍完整可用｜边界:模型清单仅前端静态常量；不实现 `/models` 拉取；纯前端增量·后端零改动

### 3.3 地址输入实时补齐预览
- [x] 端点补齐预览（依赖:1.3、3.1）｜文件:`static/js/views/settings.js`｜要点:地址输入 `input` 事件防抖 0ms（同步计算即可）调用 `completeEndpoint`，在地址下方 `div.endpoint-preview[aria-live="polite"]` 显示——`ok` 时「将请求：{value}」且 `appended` 时附「（已自动补齐 /chat/completions）」；`!ok` 时显示「地址无效：{原因中文}」并加 `is-error`；预览只读计算结果，不回写输入框、不触发网络；保存后重新渲染时按已存地址再算一次保持可确认｜验收:输入 `https://api.deepseek.com` 即时显示 `…/chat/completions`；输入 `/v1/` 显示归一结果；输入完整端点提示无追加；输入 `abc` 显示错误态；预览更新无网络请求；输入框仍保留用户原始输入｜边界:预览为纯本地计算；不改后端请求构造；纯前端增量·后端零改动

### 3.4 保存前校验与完整端点提交
- [x] 保存校验（依赖:3.3）｜文件:`static/js/views/settings.js`｜要点:保存按钮改为先算 `const result = completeEndpoint(addressInput.value.trim() || model.address_masked)`；`!ok` 时按 `reason` 给中文 `toastWarn`（empty/invalid/scheme 分别提示）并 `return`，**不调用 PUT**；`ok` 时 `put("/api/v1/settings/model", {address: result.value, credential: credentialInput.value || undefined, model: modelInput.value.trim() || undefined})`，提交补齐后的完整端点；成功后清空 `credentialInput.value` 并 `load()`；不把补齐值回写为「用户原始输入」语义（配置保存最终提交值，符合 r7 不回写口径）；保留既有 error 分支 `toastError`｜验收:非法地址保存被阻止且无 PUT 请求；合法地址提交体 `address` 以 `/chat/completions` 结尾；重复保存同一地址不出现二次追加；只改模型时地址沿用已存完整端点；保存成功后凭证输入框为空｜边界:沿用既有 `PUT /api/v1/settings/model`，不新增字段；纯前端增量·后端零改动

### 3.5 凭证不回显与离线零外发
- [x] 凭据与离线约束（依赖:3.1）｜文件:`static/js/views/settings.js`｜要点:凭证输入保持 `type="password"`、`autocomplete="off"`，从不赋值 `value`，placeholder 仅提示「已保存凭证，留空表示不修改」；供应商模板/鉴权提示/预览文本不得拼接明文凭证；`settings.offline` 为真时 `testBtn.disabled=true` 并保持既有提示，切换供应商/模型/补齐全程不调用 `get/post`（仅保存与测试按钮走既有接口）；离线时测试按钮点击不可达（disabled）｜验收:页面 DOM 与提示无明文凭证；切换供应商、编辑地址、切换模型期间 Network 面板零新增请求；离线态测试按钮禁用；保存仍需用户显式点击｜边界:不改离线开关语义；纯前端增量·后端零改动

### 3.6 模板异常降级与自由输入兜底
- [x] 降级路径（依赖:3.1、3.2）｜文件:`static/js/views/settings.js`｜要点:当 `PROVIDERS` 为空/`getProvider` 抛错/模型清单缺失时，捕获异常并降级为「地址 + 模型名」自由输入，隐藏或禁用下拉但不阻断保存；保留既有三自由输入路径，用户可绕过下拉直接填写；降级时给出一次 `small muted` 提示「供应商清单不可用，可手动填写地址与模型名」；降级不影响 3.3 的端点补齐与 3.4 的校验｜验收:人为置空 `PROVIDERS`（测试/控制台）后页面仍可保存合法地址；`getProvider` 抛错不导致 `renderModel` 整体失败；自由输入保存路径与 3.4 一致；无未捕获异常｜边界:降级不改变存储结构；纯前端增量·后端零改动

## 4. 样式与视觉（组 4，依赖：组 2、组 3）

### 4.1 layout.css：orb 拖动、展开锚点与动效
- [x] 悬浮球样式与动画（依赖:2.2、2.3、2.4）｜文件:`static/css/layout.css`｜要点:`.agent-fab` 增 `touch-action:none; user-select:none; cursor:grab;`，`.agent-fab.is-dragging{cursor:grabbing;}`；`.agent-float` 的 `transform-origin` 改为 `var(--agent-orb-origin-x, 100%) var(--agent-orb-origin-y, 100%)`（或等价自定义属性），展开/收缩过渡 `240ms cubic-bezier(0.22,1,0.36,1)`（transform）与 180ms ease-out（opacity），落在 150–300ms；展开态 `.is-open` 为 `opacity:1; transform:none`，收起态保持 `scale(.92) translateY(12px)`；`@media (prefers-reduced-motion: reduce)` 下 `transition:none; animation:none` 直接切换；保持 `.agent-fab` 固定定位、z-index 与既有层级（浮窗 45 > 抽屉 40、< modal 60、< toast 80）｜验收:展开/收缩时长 150–300ms 且非线性；reduced-motion 无过渡；orb 拖动时鼠标 grabbing 且不选中页面文本；球隐藏不占位；既有 `.app-workspace/.agent-panel/.is-collapsed/.drawer-mask/1024px` 断言仍通过｜边界:零外部组件库；不改布局栅格语义；纯前端增量·后端零改动

### 4.2 components.css：设置页下拉、补齐提示与焦点环
- [x] 设置页与控件样式（依赖:3.1、3.2、3.3、3.5）｜文件:`static/css/components.css`｜要点:新增 `.model-provider-row`/`.auth-hint`/`.endpoint-preview`/`.endpoint-preview.is-error`（错误态用既有语义色，成功用 muted/成功色）；select 复用 `.input` 的边框、内边距与聚焦样式，`max-width:100%`；预览文本 `overflow-wrap:anywhere`；`.agent-fab:focus-visible`、`.agent-float button:focus-visible`、`.model-provider-row select:focus-visible` 使用统一可见焦点环（复用既有 CSS 变量/outline，不新建色板）；`.agent-fab` 视觉延续既有圆角/阴影/渐变语言，无新图标库｜验收:供应商/模型下拉在桌面与 375px 不溢出；补齐提示成功/错误可区分且可换行；键盘聚焦任一新增控件焦点环可见；既有按钮/表单样式不回归｜边界:不覆盖全局 outline；纯前端增量·后端零改动

### 4.3 窄屏、层级与样式整合复核
- [x] 样式整合（依赖:4.1、4.2）｜文件:`static/css/layout.css`、`static/css/components.css`｜要点:复核 375px 下 orb 可拖动且窗口 `min(92vw,360px)` 不溢出；抽屉与小窗仍互斥不叠加；设置页表单单列堆叠、下拉与预览不产生横向滚动；z-index 顺序与 r13 一致并加注释登记；`prefers-reduced-motion` 同时覆盖球展开与任何新增过渡；不新增第三方 CSS/字体/CDN｜验收:375px 无整页横向滚动、orb 与窗口均完整可见；层级顺序符合同页弹层规范；静态扫描无 `@import url(http`、无 CDN 域；4.1/4.2 样式关键字存在｜边界:仅样式层；纯前端增量·后端零改动

## 5. 测试建设（组 5，依赖：组 1～组 4）

### 5.1 model_providers 单测补全与转绿
- [x] 补全并跑绿纯函数单测（依赖:1.1、1.3、1.4）｜文件:`tests_js/model_providers.test.js`｜要点:在 1.1 骨架上补齐断言——①六类地址逐项（含 `/v1` 无斜杠与 `/v1/` 有斜杠）；②完整端点原样、末尾斜杠归一、`/v1/chat/completions/` 不二次追加；③GLM `/api/paas/v4` 与通义 `/compatible-mode/v1`；④非法四类（empty/invalid/scheme）与 `null/undefined/数字`；⑤幂等两次调用值不变且第二次 `appended===false`；⑥query/hash 被丢弃；⑦`PROVIDERS` 含 deepseek/zhipu/openai/qwen/moonshot/custom 且每条键集合受控、序列化无凭据键名；⑧`getProvider("unknown")` 回退 custom；⑨函数不修改入参、不触碰 `global.window`/`localStorage`（桩计数为零）｜验收:`node --test tests_js/model_providers.test.js` 全绿；用例在缺陷实现上可复现失败（锚点有效）；零第三方依赖、不联网、不 mock DOM 业务｜边界:只新增文件；不改既有测试；纯前端增量·后端零改动

### 5.2 panel_prefs 扩容 isClickGesture
- [x] 阈值纯函数测试（依赖:2.1）｜文件:`tests_js/panel_prefs.test.js`｜要点:在既有文件末尾**追加** test 块（不改动任何既有用例）——`isClickGesture(0,0)`、`(4,0)`、`(0,4)`、`(2.8,2.8)` 为 `true`；`(3,3)`（hypot≈4.24）、`(5,0)`、`(0,-5)` 为 `false`；自定义 `threshold`（如 8）生效；`NaN/Infinity` 入参返回 `false`；默认阈值为 4；断言函数不触碰 `localStorage`｜验收:`node --test tests_js/panel_prefs.test.js` 全绿且既有用例计数与断言语义零变化；阈值上下边界覆盖完整｜边界:只追加用例；纯前端增量·后端零改动

### 5.3 test_r14_frontend_static.py 静态断言
- [x] 新建前端静态约束测试（依赖:1.2～1.4、2.2～2.6、3.1～3.6、4.1～4.3）｜文件:`tests/test_r14_frontend_static.py`（新增）｜要点:沿用 `tests/test_r13_frontend_static.py` 的 `_read`/`_exists`/`_read_project` 与 unittest 风格（纯文件读取、零浏览器）；断言——①`static/js/model_providers.js` 与两个新测试文件存在；②该模块导出 `PROVIDERS`/`getProvider`/`completeEndpoint`，源码无 `fetch(`/`XMLHttpRequest`/`localStorage`/`api.js`；③`settings.js` 引用 `completeEndpoint` 且含供应商下拉标识（如 `model-provider`），源码无 `credential` 明文回显赋值；④`workspace.js` 含 `pointerdown`/`pointerup`/`pointercancel`、拖动阈值判定引用、`aria-expanded`/`aria-controls`；⑤`workspace.js` 全文无 `aria-modal`；⑥`static/index.html` 仍只有 1 个 `<script`；⑦`layout.css` 含 `is-dragging`/`prefers-reduced-motion`/自定义 origin 变量，`components.css` 含 `endpoint-preview`；⑧`store.js` 的 `PREF_KEYS` 无新增、`model_providers.js` 不写存储（不新增 localStorage 键）；⑨`tests_js/` 无 `package.json`；后端零改动——`git` 可用时断言 `git status --short -- app core infra web` 为空，不可用则 `skipTest` 并在报告标注｜验收:`python -m unittest tests.test_r14_frontend_static -q` 全绿；失败信息定位到文件与关键字；不依赖网络/浏览器；纳入全量 pytest 后总数只增｜边界:只新增文件；不改既有测试断言；纯前端增量·后端零改动

### 5.4 新增用例计数与既有断言零改写自查
- [x] 测试增量自查（依赖:5.1、5.2、5.3）｜文件:无改动（只读核对）｜要点:记录 r14 新增 Python 用例数、JS 新增 test 数（分别汇总 `model_providers.test.js` 与 `panel_prefs.test.js` 追加块）；`git diff --stat` 核对 `tests_js/batch_state.test.js`、`tests_js/agent_scope.test.js`、`tests_js/agent_suggest.test.js`、`tests/test_r11_frontend_static.py`、`tests/test_r13_frontend_static.py` 零改动；`panel_prefs.test.js` 仅新增 test 块（既有断言行不变）；确认新增用例全部只增不减｜验收:既有测试文件 diff 为空（`panel_prefs.test.js` 仅追加）；新增计数写入交付记录；无「改断言使测试通过」痕迹｜边界:只读核对；本轮不做 Git 提交；纯前端增量·后端零改动

## 6. 全量回归与交付（组 6，依赖：组 1～组 5）

### 6.1 全量回归红线
- [x] 执行全量回归（依赖:组 1～组 5 全部落地）｜文件:无改动（只读执行与记录）｜要点:按固定顺序——①`python -m unittest discover -s tests -t . -q`：基线 **545** 项 + r14 新增（`test_r14_frontend_static`）**零失败**，若失败逐项归因，禁止修改既有断言「修绿」；②`node --test tests_js/`：基线 **61** 项 + `model_providers.test.js` 与 `panel_prefs` 追加用例 **零失败**；③`python -m unittest tests.test_zero_deps -q` 通过（新增 JS/py 自动纳入零依赖扫描，无第三方包或 CDN）；④记录 Python/前端新增与总数变化｜验收:两套测试全绿，545/61 只增不减；零依赖扫描通过；失败项均有归因说明；执行顺序与结果记录在案（VR-17 基线）｜边界:不用改生产语义迁就测试；不做 Git 提交；纯前端增量·后端零改动

### 6.2 VR-12～VR-17 逐条核验与人工项标注
- [x] 逐条核验验收判据（依赖:5.1～5.3、6.1）｜文件:无改动（核验清单）｜要点:按 spec 逐条给出「证据来源 + 结论」——**自动化项**：VR-12 拖动/点击阈值（5.2 单测 + 2.1/2.2/2.3 代码路径）、VR-13 键盘与 ARIA（5.3 静态项 + 2.4）、VR-14 状态保持与双形态（2.5/2.6 + 既有 r13 用例）、VR-15 供应商联动（5.1 模板断言 + 3.1/3.2/3.6）、VR-16 六类边界与幂等（5.1）、VR-17 安全离线与回归（3.5 + 6.1）；**人工浏览器项（必须真实浏览器操作，不得以静态断言冒充）**：真实拖动/阈值/刷新恢复、纯键盘全流程、供应商逐一切换与模型下拉、离线开关下零请求、六类地址在界面中的补齐预览、375px 窄屏；每项标注「已验证（证据）/未验证（原因）」｜验收:VR-12～VR-17 全部有结论行、无空白；人工项若无法执行如实写「未验证（原因）」并说明复核方式，禁止伪造；操作步骤/截图清单随交付说明附出｜边界:核验不改产品代码；纯前端增量·后端零改动

### 6.3 后端零改动、不动面与合规终核
- [x] 终核（依赖:6.1、6.2）｜文件:无改动（只读核对，不改 `data/` 与凭据）｜要点:①**后端零改动**——`git status --short` 中 `app/`、`web/`、`core/`、`infra/`、`data/` 不得出现改动；`POST/GET /api/v1/agent` 与模型配置接口字段集合不变、无新增端点/字段/环境变量；②**前端不动面**——`static/js/{api,dom,fmt,store,route_core,task_registry,context}.js` 与五视图零改动，`static/index.html` 无新增 `<script>`；③**存储与依赖**——localStorage 键仍仅 `pr.agentPanel` 与 `pr.bs.*`，供应商选择不持久化，`tests_js/` 无 `package.json/node_modules`，无 CDN/第三方依赖；④**安全**——模板/提示/日志无明文凭据，凭证仅 password 输入且不回填，离线路径零外发；⑤**数据**——`data/config/model.json` 结构与 `data/` 内容未被本增量任务改写｜验收:后端与不动面 `git status`/哈希零差异；键集合与脚本数断言通过；无凭据外显；无新增依赖；`data/` 与凭据未改｜边界:只读核验；本轮不做 Git 提交、不联网；纯前端增量·后端零改动

### 6.4 交付说明与不提交声明
- [x] 交付收尾（依赖:6.2、6.3）｜文件:无改动｜要点:按既有偏好精简输出——①改动面文件清单（新增 `model_providers.js` + 2 个测试，修改 `workspace.js`/`settings.js`/`panel_prefs.js`/两份 CSS）；②测试证据（Python 545+ 与前端 61+ 的实测数字、新增用例计数）；③VR-12～VR-17 结论表与「未验证」项汇总（含原因与复核方式）；④已知限制（静态模型清单不保证厂商当前有效性、运行时拉取未实现、真实厂商连通性未验证）；⑤明确声明「本轮未做 Git 提交与推送、未自动联网、未修改 `data/` 与凭据」；⑥按偏好 4 的固定要点（页面结构、状态保存方式、文件清单、测试证据、限制）简洁说明｜验收:交付说明与实测记录一致，不出现与记录不符的「全部通过」；未验证项如实标注；不提交声明明确；无空白项｜边界:仅文档化；不产生产品代码变更；纯前端增量·后端零改动

---

**r14 任务统计与依赖回顾**：共 **6 个任务组、27 项任务**（组 1：1.1～1.4 共 4 项；组 2：2.1～2.6 共 6 项；组 3：3.1～3.6 共 6 项；组 4：4.1～4.3 共 3 项；组 5：5.1～5.4 共 4 项；组 6：6.1～6.4 共 4 项）。

**依赖链与执行顺序**：1.1（测试先行，红）→ 1.2 → 1.3 → 1.4；2.1（纯函数）→ 2.2（拖动）→ 2.3（开合）→ 2.4/2.5/2.6（焦点、互斥、竞态）；3.1 → 3.2、3.3 → 3.4，3.5/3.6 依据 3.1 展开；组 2 与组 3 分属不同文件可并行，同文件内串行；组 4 依赖 2.2～2.4、3.1～3.5 的类名与结构；组 5 依赖组 1～组 4 文件落地（5.1 转绿、5.2 仅追加、5.3 静态断言、5.4 计数自查）；组 6 依赖全部，按 6.1 回归 → 6.2 判据核验 → 6.3 终核 → 6.4 交付顺序收尾。

**关键红线落点**：completeEndpoint 六类/非法/幂等 → 1.3 + 5.1；供应商模板无凭据 → 1.4 + 5.1 + 6.3；悬浮球拖动/阈值/夹取/焦点回球/状态保持 → 2.1～2.6；设置页联动与离线零外发 → 3.1～3.6；后端零改动 → 6.3；不新增 localStorage 键 → 2.2 + 5.3 + 6.3；不新增第三方依赖/CDN → 4.3 + 5.3 + 6.3；Python 545 / 前端 61 回归红线 → 6.1。任务全部落地后由实现代理执行编码，本文件不包含任何代码实现。
# 增量 r15 编码任务清单（阶段 19，2026-12-06）

> 依据：`.codeartsdoer/specs/paper_reading_helper/spec.md`「增量 r15：自然语言速读/比较真实驱动功能区需求规格」（AR-63～AR-75、AP-18～AP-22、VR-18～VR-24、第 8 章数据约束、第 9 章范围外）与 `design.md`「增量 r15 技术设计」（5.1 实现模型 / 5.2 接口 / 5.3 数据模型 / 5.4 降级失败 / 5.5 兼容回滚 / 5.6 测试策略 / 5.7 风险映射 / 5.8 变更记录）。
> **定位（硬约束）**：不新增端点、不新增持久化键、不新增意图类别/终止原因；不改 r9 五路与 11 值、不改 r12 两级链与 judge_method 域、不改 r13/r14 面板与悬浮球语义；不改 PDF 解析、检索、翻译链路与 `data/`。
> **改动面**：新增 `core/agent/result_ref.py`、`static/js/result_nav.js`、`tests/test_agent_task_set.py`、`tests/test_agent_result_ref.py`、`tests_js/result_nav.test.js`、`tests/test_r15_frontend_static.py`；修改 `core/agent/intent.py`、`app/agent_service.py`、`static/js/components/agent_panel.js`、`static/js/views/workspace.js`；在 `tests/test_agent_api.py` 与 `tests_js/task_registry.test.js` **仅新增方法/test 块**。
> **红线**：既有 **555 项 Python** 与 **75 项前端 `node --test`** 零失败；新增用例只增不改，**不改写既有断言语义**；离线零外发；零框架/零构建/零第三方依赖；本轮不做 Git 提交。
> **执行顺序**：组 1 → 组 2 → 组 3 → 组 4 → 组 5 → 组 6；组 2 与组 3 分属后端/前端可并行，组 4 依赖组 3 的 `result_nav` 导出，组 5 依赖组 3/组 4 接口，组 6 依赖全部落地。

## 需求覆盖映射

| 需求 | 任务 | 需求 | 任务 |
|------|------|------|------|
| AR-63 同源结构化执行 | 1.2、1.3、2.3、5.3 | AP-18 摘要与查看入口 | 5.1、5.3 |
| AR-64 结果引用可取得 | 2.1～2.4 | AP-19 自动定位与刷新 | 4.1、5.3 |
| AR-65 结果精确定位 | 2.3、3.2、4.1 | AP-20 运行中/完成状态 | 5.4 |
| AR-66 速读字段一致 | 5.1、5.2 | AP-21 失败与降级提示 | 5.4 |
| AR-67 单任务不误判 | 1.1～1.4 | AP-22 跨 tab/形态不打断 | 4.2、5.5 |
| AR-68 真多任务不虚报 | 1.2、1.3 | VR-18 话术回归 | 1.1～1.4、6.3 |
| AR-69 模型优先不被截断 | 1.2、1.3 | VR-19 同源唯一性 | 2.1～2.4、6.3 |
| AR-70 成功驱动功能区 | 4.1～4.4、5.3 | VR-20 结果引用与慢任务 | 2.1、2.3、4.3、6.3 |
| AR-71 同 tab 必刷新 | 4.1 | VR-21 前端驱动 | 4.1～4.5、5.1～5.5、6.1、6.3 |
| AR-72 慢任务结果可取 | 2.3、4.3、5.3 | VR-22 降级失败标注 | 5.4、6.3 |
| AR-73 跨 tab/形态一致 | 4.2、5.5 | VR-23 安全工程红线 | 6.3、6.4 |
| AR-74 降级失败如实 | 5.4、6.3 | VR-24 回归基线 | 6.1、6.2 |
| AR-75 红线保持 | 6.1～6.4 | 8.1～8.5 数据约束 | 1.2、2.3、4.1、5.2、6.4 |

**覆盖自检**：AR-63～AR-75（13 条）、AP-18～AP-22（5 条）、VR-18～VR-24（7 条）逐条有任务；无孤立需求、无空白映射。

## 1. 后端意图任务集纯函数（依赖：无）

### 1.1 测试先行：意图话术与去重基线
- [x] 建红基线（依赖:无）｜文件:`tests/test_agent_task_set.py`（新增）｜要点:`unittest` 风格导入 `core.agent.intent`；先落 design 5.1.2 边界表 11 条断言——`detect_task_set` 对「生成速读卡/速读这篇」==`["speed_read"]`、「比较一下/对比一下/横向比较/生成对比表/比较这两篇的异同/生成对比表并比较异同」==`["comparison"]`、「速读并比较」==`["speed_read","comparison"]`、「比较 P1 P2 并查作者」==`["comparison","metadata_query"]`、「先速读…再比较…然后查作者」3 簇、「P1 的作者是谁」==`["metadata_query"]`、「这篇讲了什么」==`[]`、「compare P1 P2/speed read P1」单任务；`judge("生成速读卡", readable_papers=["P1"])` 不澄清；`judge("速读并比较")` needs_clarification 且文案不含「已执行」｜验收:模块未实现时整体失败（红基线证据）；用例零网络、零真实模型｜边界:只新增文件；不改 `tests/test_agent_intent.py` 既有断言；不改词表

### 1.2 intent.py：TASK_CLUSTERS、detect_task_set 与优先级 2
- [x] 实现去重任务集合（依赖:1.1）｜文件:`core/agent/intent.py`｜要点:新增模块级 `INTENT_TASK_SET_ENABLED = True`；定义 `TASK_CLUSTERS = [("speed_read", SPEED_READ_PATTERNS), ("comparison", COMPARISON_PATTERNS), ("metadata_query", METADATA_PATTERNS)]`（顺序固定）；`detect_task_set(text)` 同簇任意命中只计 1、异簇各计 1，空串/纯 RAG 返回 `[]`；`_multi_task_count(text)` 改为 `len(detect_task_set(text))` 的兼容包装；`MULTI_TASK_SIGNALS` 保留为诊断/顺序词用途不再计数；`judge` 优先级 2 改用 `len(detect_task_set(text)) >= 2`，有序多任务文案改为「本次不会自动执行任何子任务，请分步提交」；终止原因仍 `ambiguous_request`、不新增枚举；开关 `False` 时回旧计数口径｜验收:`python -m unittest tests.test_agent_task_set -q` 全绿；边界表 11 条逐条相等；有序多任务 reason 仍含 `multi_task_ordered`；RAG 提问不入簇｜边界:不改越界词表与优先级 1/3/6；不扩词表作主路径

### 1.3 agent_service 门 2 只短路真实多任务
- [x] 门 2 去重判定（依赖:1.2）｜文件:`app/agent_service.py`｜要点:`_judge_intent`（约 201 行）把 `intent._multi_task_count(self.text) >= 2` 改为 `len(intent.detect_task_set(self.text)) >= 2`；门 1/3/4 顺序与短路语义不变；单任务在线继续进入模型，模型失败走 `_rule_judge` 四值降级，`judge_method` 如实标注；离线直接规则兜底；不新增模型调用点｜验收:mock `llm_client.complete` 断言「生成速读卡」在线时模型被调用 1 次、不进门 2；「速读并比较」不调模型、返回澄清；离线单任务模型 0 次且路由正确｜边界:不改 r12 采纳三分支与合成回喂；不改 `_rule_judge`

### 1.4 转绿与既有语义零改写自查
- [x] 意图回归自查（依赖:1.3）｜文件:无改动（只读核对）｜要点:跑 `tests/test_agent_intent.py`、`tests/test_agent_intent_model.py`、`tests/test_agent_intent_model_flow.py` 与新增 `test_agent_task_set.py` 全绿；`git diff` 核对既有 intent 测试零改动；记录新增用例数｜验收:既有意图/模型测试零失败；新增只增不改；无「改断言修绿」｜边界:只读；不做 Git 提交

## 2. 后端结果引用与慢任务补全（依赖：无，可与组 3 并行）

### 2.1 测试先行：结果引用与 trace 终态
- [x] 建红基线（依赖:无）｜文件:`tests/test_agent_result_ref.py`（新增）｜要点:断言 `for_card/for_table` 键集合分别为 `{"type","card_id"}`、`{"type","table_id"}` 且值原样；`_collect_skill_result` 设置 `result_id` 与 `result_ref` 且二者一致；以 mock/直接构造注入慢任务的三种终态——成功 trace 同时有 `result_id`、`result_ref`、`termination_reason=completed`；失败 trace 无 `result_ref` 且有 `termination_reason ∈ {task_timeout, tool_failure}`；版本失效为 `version_invalid`；扫描 trace 无正文片段｜验收:模块缺失/未实现时失败；用例不联网、不写真实 `data/`（用临时 traces 目录）｜边界:只新增文件；不改 `tests/test_trace_store.py`

### 2.2 新增 core/agent/result_ref.py
- [x] 结果引用纯函数（依赖:2.1）｜文件:`core/agent/result_ref.py`（新增）｜要点:仅导出 `for_card(card_id) -> {"type":"card","card_id":...}`、`for_table(table_id) -> {"type":"table","table_id":...}`；空值按原样返回（调用方判空），不携带正文/路径/凭据；零 import 业务层、零 IO｜验收:键集合受控；`python -m py_compile` 通过；无 `open/os/urllib/socket` 导入｜边界:新文件不被引用前零影响

### 2.3 后台补全写 result_ref、失败只写原因
- [x] 接线与修复（依赖:2.2）｜文件:`app/agent_service.py`｜要点:新增模块级 `AGENT_ASYNC_RESULT_REF_ENABLED = True`；`_collect_skill_result` 改用 `result_ref.for_card/for_table` 构造 `self.result_ref`；`_spawn_background_poll` 成功 `updates` 增 `result_ref: self.result_ref`；**失败分支删除 `error` 字段**（白名单无此字段，现状会抛 `ValueError` 中断守护线程），仅写 `status/termination_reason/task_id/finished_at`；版本失效分支同口径且 reason=`version_invalid`；开关 `False` 时成功也只写状态不写 `result_ref`；不写结果正文｜验收:成功 trace 有 `result_ref` 且与 `result_id` 指向一致；失败/版本失效不再抛异常、有终止原因、无 `result_ref`；开关关闭后 trace 无 `result_ref`｜边界:`trace_store.update_trace` 白名单已含 `result_ref`（184-198 行），**不新增字段**；不改同步响应 `result`/`result_id`

### 2.4 test_agent_api.py 新增方法
- [x] 契约补充（依赖:2.3）｜文件:`tests/test_agent_api.py`（仅新增方法）｜要点:新增 `test_r15_*`：同步「生成速读卡/比较」响应 `result_id` 与随后 `GET /traces/{trace_id}` 的 `result_ref` 指向一致；`POST /api/v1/agent` 仍返回 200/202；`GET /traces/{id}` 可读取 `result_ref`；失败任务详情有 `termination_reason` 且无 `result_ref`｜验收:新增方法全绿，既有 13 个方法断言零改动；HTTP 状态码域不变｜边界:只追加方法；不改 fixture 与既有断言

### 2.5 白名单与历史兼容核对
- [x] 只读核对（依赖:2.3、2.4）｜文件:无改动｜要点:确认 `trace_store.update_trace` 白名单未增删；旧 trace 无 `result_ref` 时读取返回缺键不报错；确认 `card_service.generate_async`→`{card_id}`、`compare_service.generate_async`→`{table_id}` 未改动｜验收:白名单键集合与基线一致；旧 trace 回放无异常；两服务任务结果结构不变｜边界:只读；不改卡/表服务

## 3. 前端 result_nav 纯函数与测试（依赖：无，可与组 2 并行）

### 3.1 测试先行：引用构造与命令
- [x] 建红基线（依赖:无）｜文件:`tests_js/result_nav.test.js`（新增）｜要点:`node:test`+`node:assert/strict` 动态 `import`；覆盖——同步 `resultRefFromResponse("speed_read",{result:{header:{paper_id:"P1"}},result_id:"c_1"})`、比较 `{result:{table_id:"t_1"}}`；任务终态 `resultRefFromTask`（card 用 `task.paper_id` 回退、table 用 `task.result.table_id`）；历史 `resultRefFromTrace(null/{}）===null`；`commandForRef` 两类；空值/未知 route 返回 `null`；`NATURAL_SKILL_NAV_ENABLED === true`｜验收:模块缺失时失败；零 DOM/网络/storage｜边界:只新增文件；不改既有 JS 测试

### 3.2 实现 static/js/result_nav.js
- [x] 纯函数模块（依赖:3.1）｜文件:`static/js/result_nav.js`（新增）｜要点:导出 `NATURAL_SKILL_NAV_ENABLED = true`、`resultRefFromResponse(route,data)`、`resultRefFromTask(route,task,fallback)`、`resultRefFromTrace(trace)`（无 `result_ref` 返回 `null`，供历史兼容回退）、`commandForRef(ref) -> {tab,viewing}|null`（card→`{tab:"card",viewing:{card:paperId}}`，table→`{tab:"compare",viewing:{table:tableId}}`）、`commandKey(ref)`（防抖键 `tab|JSON`）；Ref 为判别联合 `{type:"card",paperId,cardId}|{type:"table",tableId}`，空值显式 `null`｜验收:`node --test tests_js/result_nav.test.js` 全绿；无 `fetch(`/`XMLHttpRequest`/`localStorage`；不 import `api.js`｜边界:零 DOM 零网络零存储；不改 `api.js`

### 3.3 转绿与静态自查
- [x] 纯函数自查（依赖:3.2）｜文件:无改动｜要点:`node --test tests_js/result_nav.test.js` 全绿；确认函数不修改入参（对同一输入两次调用结果深相等）；`node --check static/js/result_nav.js` 通过｜验收:全绿；无入参污染；无第三方依赖｜边界:只读

## 4. 前端 workspace 结果驱动（依赖：组 3）

### 4.1 switchTab(force)/refreshTab/openResult
- [x] 结果驱动命令（依赖:3.2）｜文件:`static/js/views/workspace.js`｜要点:`switchTab(tab, options={})` 改为 `tab===currentTabRef && !options.force` 才早退；新增 `refreshTab(tab)` 对同 tab 直接 `mountMain(tab)`；新增 `openResult(ref)`——`commandForRef` 取命令，按 `commandKey` + 500ms 防抖，`setViewing(batchId, cmd.viewing)`、同步 `panelContext.viewing`，同 tab 走 `refreshTab`、异 tab 走 `switchTab(cmd.tab,{force:true})`；复用既有 `mountMain` 的 `tabToken` 过期保护；导入 `commandForRef/commandKey`｜验收:同 tab 生成 P2 后刷新为 P2；异 tab 自动切换；重复同命令 500ms 内只执行一次；旧挂载结果被 token 丢弃｜边界:不改 `mountMain` 清理语义；不新增全局事件总线（`context.js` 不动）

### 4.2 面板注入改为单一 ResultRef 入口
- [x] 回调签名改造（依赖:4.1）｜文件:`static/js/views/workspace.js`｜要点:把 `createAgentPanel` 的 `onOpenResult: (tab,viewing)=>…` 改为 `(ref)=>openResult(ref)`；侧栏与悬浮窗共用同一 `panel` 实例与同一回调；`openResult` 仅重挂主区域，**不 `panel.destroy()`、不重建、不改 `agentHost` 归属**；草稿、范围手选、聊天记录、在途任务均保留｜验收:切换/刷新后草稿与范围不丢；悬浮窗触发行为与侧栏一致；无重复面板实例；`resumeCancel` 不受影响｜边界:不改 r13 形态迁移与偏好键；不改 `batch_state` 结构

### 4.3 task_registry 终态透传 task
- [x] 恢复轮询透传（依赖:4.1）｜文件:`static/js/task_registry.js`、`static/js/views/workspace.js`｜要点:`resumeBatchTasks` 的 `onTerminal(entry, task)` 增加第二参数，把首轮 `first`/轮询终态 `task` 原样透传（lost 分支第二参数为 `null`）；`updateTaskEntry` 在终态可写入既有 `resultRef`（字段已存在，不新增持久化键）；workspace `onTerminal(batchId, entry, task)` 用 `resultRefFromTask(route, task, {paperId: entry.paperIds?.[0]})` 调 `openResult`，route 由 `entry.action`（`card`/`compare`）映射；`panel.notifyTaskTerminal` 仍只做文本提示，不重复导航｜验收:恢复轮询终态能驱动功能区；失败/`lost` 不导航；同一任务只导航一次｜边界:只在终态回调加第二参数；不新增持久化字段；不改任务状态枚举

### 4.4 task_registry.test.js 追加覆盖
- [x] 追加 test 块（依赖:4.3）｜文件:`tests_js/task_registry.test.js`（仅追加）｜要点:在文件末尾新增 test——注入 fetch/poll 适配器，mock 首轮即终态与轮询后终态，断言 `onTerminal` 第二参数为完整 task 对象（含 `result`）；404 分支第二参数为 `null` 且 entry 为 `lost`｜验收:`node --test tests_js/task_registry.test.js` 全绿；既有用例计数与断言行零变化｜边界:只追加；不改既有 test

### 4.5 workspace 行为自查
- [x] 只读自查（依赖:4.1～4.4）｜文件:无改动｜要点:确认 `switchTab` 同 tab 早退仅由 `force` 绕过、`openResult` 为唯一驱动出口、`lastCommandKey/lastCommandAt` 仅内存态不落盘；确认未触碰 `drafts/agentScope`｜验收:无重复 `openResult` 调用点；无新增存储写；无面板销毁调用｜边界:只读

## 5. 前端 agent_panel 摘要与字段（依赖：组 3、组 4）

### 5.1 速读/比较改为一行摘要 + 查看入口
- [x] 摘要渲染（依赖:3.2）｜文件:`static/js/components/agent_panel.js`｜要点:新增 `renderResultSummary(data)`：一行显示结果类型、论文范围、状态、`trace_id` 与「查看结果」按钮（点击回调 `onOpenResult(ref)`）；`renderAgentResponse` 对 `speed_read`/`comparison` **不再调用 `renderSkillResult`**，改插摘要；RAG 问答与元数据保持既有聊天呈现｜验收:速读成功聊天仅一行摘要+入口，不铺五栏目；比较不铺整张表；RAG/元数据不变｜边界:不内联完整结果（AP-18）；不改 RAG/元数据渲染

### 5.2 删除 section.label/points 依赖
- [x] 字段口径统一（依赖:5.1）｜文件:`static/js/components/agent_panel.js`｜要点:删除 `renderSkillResult` 中对 `section.label`/`section.points` 的读取；若摘要需栏目/条目统计，统一读 `section.name`/`section.items`（`item.text`），缺失按既有 `missing` 口径计数不报错；完整渲染交由功能区 `card.js`｜验收:源码无 `section.points`/`section.label`；摘要统计与卡片实体字段一致；缺字段不抛错｜边界:不改 `card.js` 渲染；不改卡片实体结构

### 5.3 同步/异步成功驱动与 trace 校验
- [x] 成功分支（依赖:4.2、5.1）｜文件:`static/js/components/agent_panel.js`｜要点:同步成功 `const ref = resultRefFromResponse(data.route, data); if (ref) onOpenResult(ref);`，同时聊天保留摘要与入口；异步 `pollTask` 终态后先 `GET /traces/{trace_id}`：`status==="success"` → `ref = resultRefFromTask(route, task, {paperId: data.intent?.paper_ids?.[0]})` → `onOpenResult(ref)`；`status==="failed"` → 按 `termination_reason` 显示失败/版本失效，不导航；trace 读取失败 → 摘要「结果状态校验失败，可重试」，不伪造成功；移除「读 `trace.result` 内联渲染」旧分支｜验收:同步/异步均自动切换并定位；失败不导航、不展示旧结果；trace 读取失败有可点击重试｜边界:不新增请求类型；不把 trace 正文当结果

### 5.4 运行中防重复与降级失败分支
- [x] 状态与失败（依赖:5.3）｜文件:`static/js/components/agent_panel.js`｜要点:运行中摘要「生成中 + task_id」，发送按钮禁用并以 `hasActiveTask` 查重；失败/超时/版本失效/结果读取失败/任务不可恢复分别给原因与动作（重试/重新选择范围/查看原因），文案禁出现 `[object Object]`；模型不可用/离线如实标注「已按规则执行/离线规则执行」｜验收:运行中重复发送不产生第二任务；每类失败有原因+可点击动作；降级说明可见｜边界:不改 `describeError` 既有映射；不改任务恢复口径

### 5.5 跨形态与不打断自查
- [x] 只读自查（依赖:5.3、5.4）｜文件:无改动｜要点:确认摘要/入口在侧栏与悬浮窗共用同一 `panel` 实例；`appendLive`/`appendAgentMessage` 的 `resultTab` 保持不变；自动切换不触碰聊天记录、范围手选、草稿、在途任务｜验收:两形态行为一致；无清空聊天/草稿代码路径；无第二个任务产生｜边界:只读；不改 r13/r14 语义

## 6. 静态断言与回归交付（依赖：组 1～组 5）

### 6.1 test_r15_frontend_static.py 静态断言
- [x] 新建静态测试（依赖:1.2～5.5）｜文件:`tests/test_r15_frontend_static.py`（新增）｜要点:沿用 r14 的 `_read/_exists` 与 unittest 风格，断言——①`result_nav.js` 与三个新测试文件存在；②`result_nav.js` 导出 `resultRefFromResponse/resultRefFromTask/resultRefFromTrace/commandForRef/NATURAL_SKILL_NAV_ENABLED`，无 `fetch(`/`XMLHttpRequest`/`localStorage`/`api.js`；③`agent_panel.js` 无 `section.points`/`section.label`，含 `renderResultSummary` 与 `resultRefFromResponse/resultRefFromTask` 调用；④`workspace.js` 含 `openResult`/`refreshTab`/`force`，`task_registry.js` 含 `onTerminal(entry, task)` 第二参数；⑤`index.html` 仍 1 个 `<script`；⑥无 `package.json`/`node_modules`；⑦`tests_js/` 无新增第三方；⑧`git` 可用时断言 `core/agent/result_ref.py`、`static/js/result_nav.js` 为新增、`web/handler.py` 无改动，不可用则 `skipTest` 并标注｜验收:静态测试全绿；失败信息定位文件+关键字；路由集合由既有 `test_api_contract` 保持，未新增端点｜边界:只新增文件；不改既有测试

### 6.2 全量回归与只增不改复核
- [x] 全量回归（依赖:6.1）｜文件:无改动（只读执行）｜要点:①`python -m unittest discover -s tests -t . -q`：基线 **555** + r15 新增零失败，失败逐项归因，禁止改断言修绿；②`node --test tests_js/`：基线 **75** + 新增零失败；③`python -m unittest tests.test_zero_deps -q` 通过；④`git diff --stat` 核对 `tests/test_agent_intent.py`、`tests/test_trace_store.py`、`tests_js/panel_prefs.test.js` 等既有文件零改动（`test_agent_api.py`/`task_registry.test.js` 仅追加）；⑤记录新增用例数与总数变化｜验收:两套全绿、555/75 只增不减；零依赖扫描通过；无既有断言被改写｜边界:不用改产品语义迁就测试；不做 Git 提交

### 6.3 VR-18～VR-24 逐条核验与「未验证」口径
- [x] 判据核验（依赖:6.1、6.2）｜文件:无改动（核验清单）｜要点:逐条给「证据来源+结论」——VR-18（1.1～1.4 自动化 + 真实模型在线话术矩阵）、VR-19（2.1～2.4 同源/唯一性）、VR-20（2.1、2.3、4.3 mock 慢任务）、VR-21（6.1 静态断言 + 真实浏览器逐项）、VR-22（5.4 mock 失败矩阵）、VR-23（6.3/6.4 审计 + 浏览器网络面板）、VR-24（6.1/6.2 回归）。**「未验证」判定口径**：真实浏览器项（自动切换、同 tab 刷新、悬浮窗一致、草稿不丢）与真实模型项（在线话术矩阵）未实际执行时，结论行必须写「未验证（原因：无真实浏览器/模型环境）」，禁止以静态断言或测试替身冒充；离线零外发同样需网络面板实测，未实测即标未验证｜验收:VR-18～VR-24 全部有结论行、无空白、无伪造「全部通过」｜边界:核验不改产品代码；不联网

### 6.4 后端与不动面终核、回滚开关核对
- [x] 终核（依赖:6.2、6.3）｜文件:无改动（只读核对）｜要点:①后端仅 `core/agent/intent.py`、`app/agent_service.py` 两条链改动，`web/handler.py` 与既有 API 字段语义不变、无新增端点/请求字段；②不动面 `core/pdfread`、`core/retrieval`、`core/translation`、`app/translate_service`、`infra/llm_client` 零改动；③不新增持久化键（`pr.agentPanel`/`pr.bs.*` 不变）；④回滚开关核对——`INTENT_TASK_SET_ENABLED`（intent.py，默认 True）、`AGENT_ASYNC_RESULT_REF_ENABLED`（agent_service.py，默认 True）、`NATURAL_SKILL_NAV_ENABLED`（result_nav.js，默认 true），均代码级、不进 `service.json`；⑤历史兼容——旧 trace 无 `result_ref` 由 `resultRefFromTrace` 返 `null` 回退 `task.result`，旧卡/表缺字段按 `missing/invalidated` 展示不报错｜验收:不动面 `git status`/哈希零差异；三开关可独立关闭；旧数据回放不报错｜边界:只读；不改 `data/` 与凭据

### 6.5 交付说明与不提交声明
- [x] 交付收尾（依赖:6.2、6.4）｜文件:无改动｜要点:按固定要点精简汇报——①改动面文件清单（新增 5 文件、修改 4 文件、2 文件仅追加）；②测试证据（Python 555+ 与前端 75+ 实测数字、新增计数）；③VR-18～VR-24 结论表与「未验证」项汇总（原因+复核方式）；④已知限制（真实浏览器/真实模型未执行项、历史 trace 回退行为）；⑤回滚方式（三开关）；⑥明确声明「本轮未做 Git 提交与推送、未自动联网、未修改 `data/` 与凭据、未改解析/检索/翻译链路」｜验收:交付说明与实测一致；未验证项如实标注；不提交声明明确｜边界:仅文档化；不产生产品代码变更

---

**r15 任务统计与依赖回顾**：共 **6 个任务组、27 项任务**（组 1：1.1～1.4 共 4 项；组 2：2.1～2.5 共 5 项；组 3：3.1～3.3 共 3 项；组 4：4.1～4.5 共 5 项；组 5：5.1～5.5 共 5 项；组 6：6.1～6.5 共 5 项）。

**依赖链与执行顺序**：组 1 内 1.1（测试先行，红）→ 1.2 → 1.3 → 1.4；组 2 内 2.1 → 2.2 → 2.3 → 2.4 → 2.5；组 3 内 3.1 → 3.2 → 3.3；组 2 与组 3 分属后端/前端可并行；组 4 依赖组 3（4.1 → 4.2，4.3 → 4.4 → 4.5）；组 5 依赖组 3/组 4（5.1 → 5.2、5.3 → 5.4 → 5.5）；组 6 依赖全部（6.1 → 6.2 → 6.3 → 6.4 → 6.5）。

**回滚开关落点**：`INTENT_TASK_SET_ENABLED` → 1.2、1.4；`AGENT_ASYNC_RESULT_REF_ENABLED` → 2.3、2.5；`NATURAL_SKILL_NAV_ENABLED` → 3.2、5.1、6.4。历史兼容检查点：旧 trace 无 `result_ref` 回退 → 2.5、3.1、6.4。

**关键红线落点**：去重任务集合与单任务不误判 → 1.1～1.4；真多任务如实澄清「未执行」→ 1.2、1.3；结果引用白名单与不复制正文 → 2.1～2.3；慢任务成功有引用、失败有原因 → 2.3、2.4；同 tab 刷新与单一驱动出口 → 4.1、4.2；聊天只摘要不内联 → 5.1、5.2；失败/降级如实 → 5.4；同源唯一与精确定位 → 2.3、3.2、4.1；不新增端点/持久化键 → 2.5、4.3、6.4；离线零外发与无凭据 → 5.4、6.3、6.4；555 Python / 75 前端回归红线与只增不改 → 6.1、6.2；真实浏览器/真实模型「未验证」口径 → 6.3。任务全部落地后由实现代理执行编码，本文件不含任何代码实现。
---

# 增量 r16 编码任务清单（阶段 20，2026-12-06）

> 依据：`.codeartsdoer/specs/paper_reading_helper/spec.md`「增量 r16：PDF 原文左栏、选区引用与公式/视觉呈现需求规格」（AR-76～AR-86、AP-23～AP-27、VR-25～VR-32、第 8 章 8.1～8.7 含 8.7 约束调整登记、第 9 章范围外、第 11 章待确认 a～h）与 `design.md`「增量 r16 技术设计」（6.0 设计边界与 a～h 取舍 / 6.1 实现模型 / 6.2 接口 / 6.3 数据模型 / 6.4 降级矩阵 / 6.5 兼容回滚 / 6.6 测试策略 / 6.7 风险映射 / 6.8 变更记录）。
> **前置澄清（2026-12-06）**：用户明确「从未要求纯零依赖」。r16 正式采用：本地内置 PDF.js、本地内置 KaTeX、PDF 原文随批次落盘（AR-86）、已配置模型且非离线时页面图像外发做视觉/OCR。上述均为正式需求，**不作为冲突或降级项**；design 6.5.1 的 6 个回滚开关必须逐一有落点。
> **定位（硬约束）**：不改 `core/pdfread`、`core/retrieval`、`core/translation`、`core/anchor` 的算法语义与 `MAX_QUOTE_CHARS=200`；不改 Agent 五路路由、终止原因枚举、trace 字段、`judge_method` 域与 `trigger_source` 枚举；不改 r9/r11/r12/r13/r14/r15 既有语义；不改既有 API 路径与字段语义（仅追加可选字段）；唯一新增业务写入为工作区 `batches/<bid>/papers/<pid>/source.pdf`。
> **真实安全红线（不因澄清而放宽）**：仅回环监听；`data/` 既有素材与用户原文件、素材目录只读；凭据不外泄；离线时除用户显式视觉请求外非必要外发为 0；不伪造证据（日志/trace/浏览器/模型结果）；未验证项如实标注；既有测试基线（不低于 555 项 Python + 75 项前端 `node --test`）零失败。
> **需用户授权项（不得默认已批准）**：①新增只读端点 `GET /api/v1/batches/{bid}/papers/{pid}/source`（路由 44→45，任务 1.6）；②CSP 放宽（`style-src 'self' 'unsafe-inline'`、`worker-src 'self'`、`img-src 'self' data: blob:`，`script-src` 仍 `'self'`，任务 0.5）；③「`data/` 仅写批次子目录 `batches/<bid>/papers/<pid>/source.pdf`」的解释口径（任务 0.6，落实于 1.2/1.3）。三项在对应任务标题均以【需用户授权】显式标注。
> **vendor 托管口径**：第三方预构建资源放**项目根 `vendor/`**（不放 `static/`）；PDF.js 用 `.mjs` 预构建包（`pdf.min.mjs`/`pdf.worker.min.mjs`/`cmaps/`/`standard_fonts/`）；KaTeX 用非 min `katex.mjs`/`katex.css`/`fonts/*.woff2`；**禁止**出现 `*.min.js`、`package.json`、`node_modules`、`dist/`，以免触发 `tests/test_zero_deps.py` 的 `.min.js` 禁令与 `static/` 内联/外链扫描。
> **改动面**：新增 `app/source_service.py`、`app/vision_service.py`、`static/js/{source_sidebar,source_pdf,anchor_map,selection_quote,math_render,vision_parse}.js`、`vendor/**`、`tests/test_r16_{source_pdf,selection_quote,vision,frontend_static}.py`、`tests_js/{anchor_map,selection_quote,math_parse,vision_limits}.test.js`；修改 `app/ingest_service.py`、`app/qa_service.py`、`app/agent_service.py`、`infra/llm_client.py`、`web/handler.py`、`web/response.py`、`web/static_server.py`、`static/js/views/{workspace,card,compare,qa}.js`、`static/js/components/{agent_panel,citation,bilingual}.js`、`static/css/{layout,components}.css`、`tests/test_r13_frontend_static.py`、`tests/test_r14_frontend_static.py`；`tests/test_api_contract.py` **仅追加** `EXPECTED_ROUTES` 一条与新测试方法。
> **不动面**：`core/pdfread/**`、`core/retrieval/**`、`core/translation/**`、`core/anchor.py`、`app/tasks.py`、`app/trace_store.py`、`app/translate_service.py`、`static/index.html`（仍 1 个 `<script>`）、`static/js/{api,dom,fmt,store,route_core,context}.js`、`pr.agentPanel`/`pr.bs.*` 键名、`data/config/*.json` 与既有素材。
> **本轮不做**：Git 提交与推送、自动联网、修改 `data/` 既有素材与凭据、移动端适配、多窗口同步、PDF 批注持久化、离线 OCR 全文重建。
> **执行顺序**：组 0 → 组 1 → 组 2 → 组 3 → 组 4 → 组 5 → 组 6。组 2/组 3/组 4 分属不同文件可并行，但同文件内必须串行；组 5 依赖 5.3 的模型通道形态；组 6 依赖全部落地。

## 需求覆盖映射

| 需求 | 任务 | 需求 | 任务 |
|------|------|------|------|
| AR-76 结果语句「查看原文」入口 | 2.5、6.1 | AP-23 入口与左栏开合 | 2.3、2.4、2.5 |
| AR-77 本地内置 PDF.js 渲染原文 | 0.3、0.4、2.2、2.4 | AP-24 左栏视图与定位高亮 | 2.1、2.2、2.6 |
| AR-78 按锚点定位并高亮 | 2.1、2.2 | AP-25 选区引用交互 | 3.1、3.2 |
| AR-79 PDF 选区直接引用 | 3.1、3.2 | AP-26 公式展示 | 4.1、4.4 |
| AR-80 引用带入 AI 提问 | 3.2、3.3、3.4 | AP-27 视觉解析触发与降级 | 5.5、5.7 |
| AR-81 LaTeX 渲染与失败回退 | 0.3、0.5、4.1、4.2、4.3 | VR-25 入口与左栏渲染 | 2.5、2.6、6.1、6.3 |
| AR-82 视觉/OCR 已配置模型可用 | 5.1、5.2、5.3、5.4 | VR-26 锚点定位与高亮 | 2.1、2.2、6.3 |
| AR-83 视觉失败降级与标注 | 5.2、5.4、5.5 | VR-27 选区引用与问答衔接 | 3.1、3.4、3.5、6.3 |
| AR-84 真实安全红线保持 | 1.2、1.5、3.3、5.2、6.4 | VR-28 LaTeX 渲染 | 4.1、4.2、4.3、6.3 |
| AR-85 跨形态跨选项卡一致 | 2.3、2.4、3.2 | VR-29 视觉可用性与降级 | 5.6、6.3 |
| AR-86 PDF 原文随批次保存与清理 | 1.1、1.2、1.3、1.4、1.5 | VR-30 数据/安全/依赖审计 | 1.2、1.5、6.1、6.4 |
| 8.1 左栏 UI 态不落盘 | 2.3、6.1 | VR-31 回归基线 | 6.2 |
| 8.2 锚点与高亮非批注 | 2.1、2.2 | VR-32 本地渲染与 PDF 生命周期 | 1.1、1.3、1.5、6.2 |
| 8.3 选区引用长度/来源/临时性 | 3.1、3.4 | 8.4 PDF 来源与工作区保存 | 1.2、1.3、1.5 |
| 8.5 公式源码保真与回退 | 4.1、4.2、4.4 | 8.6 视觉数据最小外发/限额/不持久化 | 5.1、5.2、5.6 |
| 8.7 约束调整登记 | 0.3、0.4、0.5、1.3、5.3 | 第 11 章 a～h 取舍 | 0.3、0.5、1.3、5.1、5.2、2.4、5.5 |

**覆盖自检**：AR-76～AR-86（11 条）、AP-23～AP-27（5 条）、VR-25～VR-32（8 条）共 24 条逐条有任务；第 8 章 8.1～8.7 共 7 条与第 11 章 a～h 另在三列登记；无孤立需求、无孤立判据、无空白映射。

## 0. 回归基线与环境修复（组 0，依赖：无）

### 0.1 回归基线与失败归因（只读）
- [x] 0.1 记录回归基线与 2 项失败归因（依赖:无）｜模块/交付:无产品改动（只读执行与记录）｜要点:在当前工作树（已提交基线 `HEAD=85a5a83`）执行 `python -m unittest discover -s tests -t . -q` 与 `node --test tests_js`，记录总数与失败清单；预期失败仅 `tests/test_r13_frontend_static.py::R13FrontendStaticTests::test_backend_files_untouched` 与 `tests/test_r14_frontend_static.py::R14FrontendStaticTests::test_backend_paths_unmodified`，原因是 git 现可用、而 r15 合法改动了 `app/agent_service.py`、`core/agent/intent.py` 并新增 `core/agent/result_ref.py`（r15 tasks 6.4 已明确授权后端两条链改动），使这两个「后端零改动」守卫误报；记录 Python 与前端实测基线计数（不低于 555/75，若实测不同以实测为准并写明）｜验收:失败清单与逐项归因表写入交付记录；确认除上述 2 项外零失败；不改任何文件、不联网｜回滚:无（只读）｜边界:不修改测试与产品代码；不做 Git 提交。

### 0.2 修正 r13/r14 后端零改动静态守卫【单列，不得合并】
- [x] 0.2 修正 r13/r14「后端零改动」守卫（依赖:0.1）｜模块/交付:`tests/test_r13_frontend_static.py`、`tests/test_r14_frontend_static.py`（修改，仅改各自 `test_backend_files_untouched`/`test_backend_paths_unmodified` 方法与所需常量，其余断言零改动）｜要点:在两个文件内登记「后端改动授权清单」常量——r15 授权 `app/agent_service.py`、`core/agent/intent.py`、`core/agent/result_ref.py`；r16 规划授权 `app/ingest_service.py`、`app/qa_service.py`、`app/source_service.py`、`app/vision_service.py`、`infra/llm_client.py`、`web/handler.py`、`web/response.py`、`web/static_server.py`（`app/agent_service.py` 已含于 r15 项）；守卫逻辑改为「解析 `git status --porcelain`（含 `??` 未跟踪）取全部路径 → 减去授权清单 → 剩余命中 `app/`、`web/`、`core/`、`infra/`、`data/config/` 才失败」，或等价地基于 `git rev-parse HEAD` 基线 `--name-only` diff 加 `--others` 补齐未跟踪后再过滤；保留 `git` 不可用/非工作树时 `skipTest` 的既有行为；在注释中写明依据「r15 tasks 6.4 授权 Agent 两条链；r16 tasks 1.3/1.6/3.3/5.2～5.4 授权上述后端文件」｜验收:`python -m unittest tests.test_r13_frontend_static tests.test_r14_frontend_static -q` 全绿；人工造一个未授权文件（如临时 `core/_r16_probe.py`，验证后删除）时两测试仍失败，证明未弱化守护；`git diff` 显示仅这两处守卫方法与常量改动，既有其它断言行不变｜回滚:还原两处守卫（会复现 0.1 的 2 项失败）｜边界:授权清单只放宽上述 9 个路径；`core/pdfread/**`、`core/retrieval/**`、`core/translation/**`、`core/anchor.py`、`app/tasks.py`、`app/trace_store.py`、`app/translate_service.py` 及其余 `web/*` 仍在守护内；不改既有断言语义。
### 0.3 vendor 目录骨架与来源登记
- [x] 0.3 建立本地内置渲染库骨架（依赖:无，可与 0.1 并行）｜模块/交付:`vendor/pdfjs/**`、`vendor/katex/**`、`vendor/NOTICE.md`（**新增**）｜要点:放入 PDF.js 预构建包（`pdf.min.mjs`、`pdf.worker.min.mjs`、`cmaps/*.bcmap`、`standard_fonts/*`）与 KaTeX（`katex.mjs`、`katex.css`、`fonts/*.woff2`）；`NOTICE.md` 记录库名、版本、来源 URL、许可证、打包日期；**不得**新建 `package.json`/`node_modules`/`dist/`，不得出现 `*.min.js`（worker 用 `.min.mjs` 规避 `test_zero_deps` 的 `.min.js` 禁令）；vendor 只读、不写业务代码、不参与构建｜验收:`ls vendor/pdfjs vendor/katex` 资源齐全；`python -m unittest tests.test_zero_deps -q` 全绿（无 `.min.js`、无 `node_modules`/`dist`、无依赖清单）；`python -m unittest tests.test_zero_deps.DependencyManifestTests -q` 通过｜回滚:删除 `vendor/` 即回退到无本地渲染库（对应 6.4 回滚步骤）｜边界:vendor 不进入 `static/`；不改既有前端模块；版本与来源可审计。

### 0.4 web/static_server.py 新增 /vendor/* 只读路由
- [x] 0.4 新增 `/vendor/*` 只读静态路由（依赖:0.3）｜模块/交付:`web/static_server.py`（**修改**，必要时 `web/handler.py` 的 `_serve_static` 增加前缀分流）｜要点:`serve(path)` 识别 `/vendor/` 前缀后把根切换到 `PROJECT_ROOT/vendor`（用 `paths.resolve_in` 做沙箱，拒绝 `..`、绝对路径、盘符）；扩展名白名单**仅对 vendor 追加** `.mjs/.bcmap/.pfb/.ttf/.woff2/.wasm`；MIME 补 `text/javascript`(mjs)、`application/wasm`、`font/woff2`；vendor 单文件上限沿用 5 MB，若 `pdf.worker.min.mjs` 超限则**仅 vendor** 上限调至 8 MB；主 `static/` 的 `STATIC_ROOT`、`ALLOWED_EXT`、`MAX_FILE_BYTES` 与 MIME 既有项不变；`Cache-Control` 沿用 `STATIC_CACHE`；`/vendor` 走静态分支、不注册进 `ROUTER`，故不改变 `/api/v1` 路由计数｜验收:`GET /vendor/pdfjs/pdf.worker.min.mjs` 返回 200 且 `Content-Type` 含 javascript；`GET /vendor/../static/js/main.js` 被拒（400/403）；`GET /static/js/main.js` 行为不变；`python -m unittest tests.test_api_contract -q` 全绿（REST 计数不受影响）｜回滚:移除 vendor 分支与追加的扩展名/MIME｜边界:不改主 static 白名单与上限；不暴露整个工作区；不做目录列表。

### 0.5 CSP 最小追加【需用户授权】
- [x] 0.5 CSP 追加 style/worker/img 指令【需用户授权后执行】（依赖:0.3、0.4）｜模块/交付:`web/response.py`（**修改** `SECURITY_HEADERS["Content-Security-Policy"]` 字符串）｜要点:改为 `default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; worker-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'`——仅追加 `style-src` 的 `'unsafe-inline'`、新增 `worker-src 'self'`、`img-src` 追加 `blob:`；**`script-src` 仍 `'self'`，不加 `unsafe-eval`**；其余指令不变；未获用户明确批准前该任务保持待办、不得先改｜验收:`python -m unittest tests.test_api_contract -q` 全绿（既有 `default-src 'self'` 断言通过）；本地启动服务后 `curl -I http://127.0.0.1:<port>/` 确认三项指令存在且 `script-src` 仍为 `'self'`｜回滚:还原原 CSP 字符串（公式与文本层高亮降级为源码/无高亮，见 6.4 回滚步骤）｜边界:不放宽 `script-src`；不追加其它来源；不改 `X-Frame-Options` 等既有安全头。

### 0.6 「data/ 仅写批次子目录」解释口径登记【需用户授权】
- [x] 0.6 登记 PDF 落盘解释口径【需用户授权后执行】（依赖:无，落实于 1.2/1.3）｜模块/交付:无产品代码（口径写入 `app/source_service.py` 模块注释与交付记录）｜要点:明确 `--data-dir` 运行期工作区下的 `batches/<bid>/papers/<pid>/source.pdf` 是 r16 **唯一**新增业务写入点；不写 `data/` 下既有素材、`data/config/*.json`、用户原始文件位置与素材目录；`source_service` 全部写路径经 `paths.paper_dir` + `paths.resolve_in` 沙箱；若用户坚持「`data/` 完全不可写」，则 AR-86 需把默认工作区迁到独立目录，本任务暂停并上报，不擅自改默认目录｜验收:口径写入交付说明；1.2/1.3 的路径沙箱与「素材零修改」断言覆盖该口径｜回滚:无（仅登记口径）｜边界:不修改默认数据目录；不改 `data/` 既有内容。

## 1. 后端 PDF 原文存储与只读端点（组 1，依赖：组 0）

### 1.1 tests/test_r16_source_pdf.py 测试先行（红基线）
- [x] 1.1 建 PDF 原文生命周期红基线（依赖:0.2）｜模块/交付:`tests/test_r16_source_pdf.py`（**新增**）｜要点:unittest 风格，用临时数据目录（`paths.set_data_dir` + `tearDown` 还原，绝不写真实 `data/`）；先落断言——`save_source` 写入 `paper_dir/source.pdf` 且前 5 字节为 `%PDF-`；`read_source` 返回原字节；`has_source` 以文件存在+魔数为准；`remove_source` 删除；原子写不留 `.tmp`；超 50 MB 拒绝；`quota.precheck` 不足抛 `E_STORAGE_QUOTA`；路径沙箱拒绝 `..`/绝对路径；入库后 `meta.source_pdf` 含 `{available,bytes,sha256,saved_at}`；删除论文/批次后文件消失；`export_zip` 的 `namelist()` 不含 `source.pdf`；`recover` 清理 `.tmp` 后原文仍在；素材目录与 `data/config` 零修改；允许模块缺失时整体失败作为红基线证据｜验收:`python -m unittest tests.test_r16_source_pdf -q` 可执行、失败原因指向未实现；零网络、临时目录；不改既有测试｜回滚:删除新增文件｜边界:只新增文件。

### 1.2 app/source_service.py 新增（保存/读取/校验/元数据）
- [x] 1.2 实现原文存储服务（依赖:1.1）｜模块/交付:`app/source_service.py`（**新增**）｜要点:模块级 `SOURCE_PDF_STORE_ENABLED = True`（代码级常量，不进 `service.json`/设置页）；`save_source(bid,pid,data,sha256)` 经 `WRITER`/`atomic_write_bytes` 原子写 `<paper_dir>/source.pdf`，写前 `quota.precheck(len(data), bid)`、写后 `quota.invalidate()`，校验 `MAX_FILE_BYTES=50MB` 与 `%PDF-` 魔数（损坏 `E_FILE_TYPE`）；`read_source(bid,pid)` 校验存在/魔数/大小并返回字节（缺失 `E_NOT_FOUND`）；`has_source`、`remove_source`、`source_meta`（只返回 `{available,bytes,saved_at}`，不含路径/文件名）；所有路径经 `paths.check_paper_id`+`paths.paper_dir`；不记录文件名/路径日志、不触碰素材｜验收:1.1 中 service 层断言全绿；`SOURCE_PDF_STORE_ENABLED=False` 时 `save_source` 返回未保存记录；`python -m py_compile app/source_service.py` 通过｜回滚:关开关即停止新增落盘，已落原文仍可读｜边界:只读写 `paper_dir`；不改 `core/pdfread`；不建 `source.json`。

### 1.3 ingest_service 入库落盘与 SOURCE_PDF_STORE_ENABLED（AR-86）
- [x] 1.3 入库/补写/覆盖落盘联动（依赖:1.2）｜模块/交付:`app/ingest_service.py`（**修改**）｜要点:`_prepare` 分配 `paper_id` 后、在原 `WRITER.run_sync` 内调用 `source_service.save_source`；`SOURCE_PDF_STORE_ENABLED=False` 时跳过落盘并令 `meta.source_pdf.available=false`；保存前用实际字节 `quota.precheck(len(data), bid)`（覆盖「解析中间产物 + 原文」）；重复上传同 `sha256` 若 `source.pdf` 缺失则补写，补写失败不阻断入库但 `available=false`；解析失败保留 `source.pdf`；`reparse` 覆盖同路径（同 sha 可跳过），版本 +1；失败保留原文、不产生半写｜验收:1.1 对应断言全绿；开关关闭时入库不产生 `source.pdf`；配额不足不入库且无半写；`git status` 显示 `data/` 既有素材零改动｜回滚:`SOURCE_PDF_STORE_ENABLED=False`｜边界:不改解析/重试/失效联动逻辑，只在既有步骤间插入保存；不改 `MAX_FILE_BYTES`。

### 1.4 meta.json 的 source_pdf 字段与旧数据兼容
- [x] 1.4 元数据字段与历史兼容（依赖:1.3）｜模块/交付:`app/ingest_service.py`、`app/repo.py`（**修改**，仅读取容错）｜要点:`meta.source_pdf = {available,bytes,sha256,saved_at,format_version}`；旧批次缺该字段时按 `{available:false}` 解释、读取不报错（`repo.load_paper` 或展示层兜底）；`read_source` 发现文件缺失但 meta `available:true` 时返回 `E_NOT_FOUND`，并在下次 `save_paper` 自愈为 `false`；不新增启动扫描；`meta` 既有字段语义不变｜验收:旧 meta 无字段时 `has_source=False` 且无异常；新字段集合受控、不含路径/文件名；`python -m unittest tests.test_recovery tests.test_api_contract -q` 零回归｜回滚:旧代码忽略该可选字段｜边界:不建独立 `source.json`；不新增前端持久化键。

### 1.5 删除联动、备份排除与 recover 不误删
- [x] 1.5 生命周期清理与备份排除（依赖:1.3、1.4）｜模块/交付:`app/ingest_service.py`（删除路径核对，通常零改动）、`infra/store/backup.py`（**修改** `export_zip`）｜要点:`remove_paper` 的 `shutil.rmtree(paper_dir)` 已覆盖原文，补测试断言；`delete_batch`/`cleanup_batch` 递归删除批次目录；`export_zip` 在既有 `_is_pdf` 之外显式 `if name == "source.pdf": continue`（双重保险）；导入备份后原文不恢复、`available` 以实际文件为准；`recover` 清理 `.tmp/.bak` 不误删 `source.pdf`；容量沿用 `quota`（2 GB/300 MB/50 MB）｜验收:1.1 断言全绿；导出 zip 的 `namelist()` 无 `source.pdf`；删除批次后目录消失且其它批次零影响；`recover` 后原文仍在｜回滚:无需数据迁移｜边界:不改 `recover` 逻辑与 quota 常量；不改其它导出项。

### 1.6 GET .../source 只读端点【需用户授权】
- [x] 1.6 新增 PDF 字节只读端点（路由 44→45）【需用户授权后执行】（依赖:1.2）｜模块/交付:`web/handler.py`（**修改**：新增 `api_paper_source` 与 `_register`）、`tests/test_api_contract.py`（**仅追加** `EXPECTED_ROUTES` 一条与新测试方法）｜要点:`GET /api/v1/batches/{bid}/papers/{pid}/source` → `source_service.read_source(bid,pid)` → `Raw(bytes, "application/pdf", filename="<pid>.pdf")`；`paths.check_batch_id`/`check_paper_id` + `resolve_in`；响应带 `X-Content-Type-Options:nosniff`、`Cache-Control:no-store`（复用 `response.send_bytes`）；错误映射 `E_NOT_FOUND`/`E_FILE_TYPE`/`E_PATH_FORBIDDEN`/`E_REQUEST_TOO_LARGE`；不写日志正文/文件名；`EXPECTED_ROUTES` 追加该条（**既有 44 条不动**），`handler.ROUTER.count()` 变 45、`include_internal=True` 变 47（internal 仍 2 条）｜验收:`python -m unittest tests.test_api_contract -q` 全绿且 `len(actual)==45`；新方法覆盖 200 PDF/404/422/路径穿越；调用前后无数据写入｜回滚:删除该路由与测试条目，计数回到 44｜边界:**不新增任何业务写端点**；不改既有 44 条路径/方法/语义；未获授权不得先实现。

## 2. 前端左栏 PDF.js 渲染与锚点高亮（组 2，依赖：组 0、组 1.6）
### 2.1 anchor_map.js 锚点映射纯函数 + 单测（测试先行）
- [x] 2.1 实现并测试锚点→文本层纯函数（依赖:1.6）｜模块/交付:`static/js/anchor_map.js`（**新增**）、`tests_js/anchor_map.test.js`（**新增**）｜要点:导出 `normalizeForMatch(text)`（合并空白、去首尾、保留标点，与 `core/anchor._match_key` 的「去空白」口径一致）、`findQuoteRange(pageText, quote)`（单页归一化文本 `indexOf`，多处命中取首个，找不到返回 `null`，**不跨页、不做关键词拆词模糊命中**）、`buildTextMap(items)`（按 `getTextContent().items` 顺序拼接，记录归一化字符→来源 item 与 item 内偏移）、`rangeToRects(range)`（浏览器侧 `getClientRects()` 合并同行矩形，测试中跳过）；全部纯函数零 DOM/零网络/零 storage｜验收:`node --test tests_js/anchor_map.test.js` 全绿；用例覆盖单 item/跨 item/多空白/多命中取首个/找不到返回 null/页内不跨页/字符→item 映射；`python -m unittest tests.test_zero_deps -q` 通过（static 无 innerHTML/外链）｜回滚:`R16_SOURCE_SIDEBAR_ENABLED=false` 时不加载该模块｜边界:只新增文件；不改既有 JS 测试；定位失败必须可回退到页码定位（2.2 处理）。

### 2.2 source_pdf.js 加载、渲染、文本层与高亮层
- [x] 2.2 实现 PDF 渲染与高亮层（依赖:2.1、0.3、0.4）｜模块/交付:`static/js/source_pdf.js`（**新增**）｜要点:动态 `import("/vendor/pdfjs/pdf.min.mjs")` 并设 `GlobalWorkerOptions.workerSrc="/vendor/pdfjs/pdf.worker.min.mjs"`；`ensureDocument(url)` 单次 `getDocument({url, cMapUrl:"/vendor/pdfjs/cmaps/", cMapPacked:true, standardFontDataUrl:"/vendor/pdfjs/standard_fonts/", isEvalSupported:false})`，`pdfDoc` 与页缓存（≤3 canvas）常驻；`renderPage(pageNo, opts)` 翻页/缩放只重绘 canvas、不重新 fetch、不重解析；自建文本层 span（`textContent` 写入，**不用** PDF.js 内置 text layer 的 innerHTML 路径）；按 `anchor_map` 区间叠加 `.source-hl` overlay（不写 PDF、不生成批注、不落盘）；页码越界 `clamp(1..numPages)`、摘录页内找不到则跳页顶部并提示「无法精确定位原句，已定位到第 N 页」；无文本层页面可显示但禁用选区；失败给出重试/下载原文｜验收:`node --check static/js/source_pdf.js`；`python -m unittest tests.test_zero_deps -q`（无 innerHTML/外链）；真实浏览器首屏与跳转耗时项按 6.3 标注是否「未验证」｜回滚:`R16_SOURCE_SIDEBAR_ENABLED=false` 不 import，行为回 r15｜边界:不改 `core/pdfread` 解析算法；不改 PDF 原页；翻页/缩放零网络。

### 2.3 source_sidebar.js 左栏容器、焦点与三形态
- [x] 2.3 实现左栏生命周期与三形态（依赖:2.2）｜模块/交付:`static/js/source_sidebar.js`（**新增**）｜要点:导出 `R16_SOURCE_SIDEBAR_ENABLED = true`（代码级常量）、`open(target)/close({restoreFocus})/isOpen()`；状态机 `Closed→Loading→Ready→Locating→Selecting/VisionRunning→Error`；容器含论文标识、当前页码、缩放、关闭、上一/下一锚点、视觉解析入口；`open` 先展开加载态（≤1 s，不等待 PDF 解码）再异步取字节；焦点：打开后进入关闭按钮或 PDF 容器（`tabindex=0`）、Esc 关闭并归还触发入口、`aria-expanded` 反映状态；触发入口需 `aria-label="查看原文 <label>"`、可键盘聚焦；模块级 `Map<batchId, SourceViewState>` 保存会话内论文/页码/锚点/缩放/开合，**不写 localStorage/sessionStorage、不入 `batch_state`**；三形态 class：≥1280px grid 第三列、1024–1279px fixed 覆盖、≤1024px 抽屉+遮罩（z-index 左栏 30/遮罩 35 < Agent 抽屉 40）；加载中/失败/无文本层状态可见，失败不渲染占位页或旧文件｜验收:`node --check static/js/source_sidebar.js`；`tests/test_r16_frontend_static.py`（6.1）断言该文件无 `localStorage`/`sessionStorage`、含左栏类名与 `R16_SOURCE_SIDEBAR_ENABLED`；真实浏览器三形态项按 6.3 标注｜回滚:开头常量置 `false`（不挂载、入口不显示，回退 `citation.openPassage` 文本弹窗）｜边界:不销毁 Agent 面板、不触碰 `batch_state.drafts/agentScope/tasks`；不新增持久化键。
### 2.4 workspace.js 接线与三形态布局互斥
- [x] 2.4 接线左栏并处理形态互斥（依赖:2.3）｜模块/交付:`static/js/views/workspace.js`（**修改**）｜要点:静态 import `source_sidebar`；新增 `openSource(anchor)/closeSource(opts)` 并在 `workspaceCtx` 暴露给五视图；宽屏 `≥1280px` 用 grid 第三列（`--source-w:420px`、主区 `min-width:480px`）收窄主区；`1024–1279px` 左栏 fixed 覆盖主区；`≤1024px` 左栏为覆盖式抽屉+遮罩，并与 Agent 抽屉**互斥**（打开左栏前调既有 `closeDrawer()`，打开 Agent 抽屉前调 `closeSource({restoreFocus:false})`，焦点只进一个）；开合只切 class/节点与 grid 布局，**不重挂主区域、不 `panel.destroy()`、不重建面板**；`openResult` 与 r15 结果驱动行为不变；`static/index.html` 不新增 `<script>`（模块经既有 import 图引入）｜验收:`node --check static/js/views/workspace.js`；既有 `tests/test_r13_frontend_static.py`、`tests/test_r14_frontend_static.py` 布局/脚本数断言仍绿；`tests/test_r15_frontend_static.py` 的 `openResult` 断言仍绿；真实浏览器三形态与互斥项按 6.3 标注｜回滚:`R16_SOURCE_SIDEBAR_ENABLED=false` 时左栏不挂载、布局保持 r15｜边界:不改 r13/r14 形态语义与偏好键；不改 `mountMain` 清理语义；不新增全局事件总线。

### 2.5 结果语句「查看原文」入口接线
- [x] 2.5 为三类结果语句加「查看原文」入口（依赖:2.4）｜模块/交付:`static/js/components/citation.js`、`static/js/views/card.js`、`static/js/views/compare.js`、`static/js/views/qa.js`（**修改**）｜要点:`citationBadge` 保留既有 `openPassage` 弹窗作为回退，新增可键盘聚焦的「查看原文」按钮（`aria-label="查看原文 <label>"`、`aria-expanded`、`data-anchor` 携带 `{paper_id,page,para,quote}`）；速读卡条目、对比表单元格、问答引用条复用同一入口构造；锚点缺失/不完整时隐藏或禁用并说明「该语句无原文定位」；入口不改变结果内容；`R16_SOURCE_SIDEBAR_ENABLED=false` 时只显示既有弹窗入口｜验收:`tests/test_r16_frontend_static.py`（6.1）断言入口关键字与 `aria-label`；`tests/test_r13_frontend_static.py::test_agent_panel_endpoints_and_payload_fields` 仍绿（不新增端点字面量）；真实浏览器三类结果触发项按 6.3 标注｜回滚:`R16_SOURCE_SIDEBAR_ENABLED=false`｜边界:不删除 `openPassage`；不改结果数据结构与锚点格式；无锚点不伪装为可定位。

### 2.6 CSS 左栏三形态、高亮与选区样式
- [x] 2.6 左栏与高亮样式（依赖:2.4、2.5）｜模块/交付:`static/css/layout.css`、`static/css/components.css`（**修改**）｜要点:`layout.css`——`.app-workspace` 三列规则（≥1280px）与 `--source-w:420px`、`.source-sidebar`（宽屏 grid 列 / 中屏 fixed `min(92vw,480px)` / 窄屏抽屉）、`.source-mask`、z-index 30/35（左栏/遮罩 < Agent 抽屉 40）、`@media (prefers-reduced-motion:reduce)`；`components.css`——`.source-hl`（半透明黄底、`pointer-events:none`，与译文/选区样式可区分）、`.source-selection-toolbar`、`.source-status`（加载/错误/无文本层）；不新增 `@import url(http`、不引用 CDN、不新增字体依赖｜验收:既有 `test_r13/r14_frontend_static` 的 CSS 断言仍绿；`test_r16_frontend_static`（6.1）断言 `.source-sidebar`/`.source-hl`/`prefers-reduced-motion`；375px 无整页横向滚动（浏览器项按 6.3 标注）｜回滚:移除增量样式块｜边界:不覆盖既有 r11/r13 栅格与层级语义；z-index 顺序加注释登记。

## 3. 选区引用与提问注入（组 3，依赖：组 2）

### 3.1 selection_quote.js 纯函数 + 单测（测试先行）
- [x] 3.1 实现并测试选区引用纯函数（依赖:2.2）｜模块/交付:`static/js/selection_quote.js`（**新增**）、`tests_js/selection_quote.test.js`（**新增**）｜要点:导出 `R16_SELECTION_QUOTE_ENABLED = true`、`normalizeSelection(text)`（合并空白、去首尾，保留标点与大小写，不改写/不补全）、`truncateAtSentence(text, limit=200)`（超限从 200 向前找句界 `。！？；.!?;`，找不到硬截，与 `core/anchor.MAX_QUOTE_CHARS=200` 同口径）、`buildSelectionQuote({paperId,page,para,text,label})`（空文本/无 paperId/页码非法→`null`；输出 `{paper_id,page,para,quote,label,source:"selection"}`，不含路径/文件名/凭据/模型转述）、`mergeQuotes(existing,next)`（单条 ≤200、最多 3 条、累计 ≤800，超出返回拒绝原因）；纯函数零 DOM/零网络/零 storage｜验收:`node --test tests_js/selection_quote.test.js` 全绿；覆盖 200 字句界截断/3 条与 800 字上限/`para` 空与有/无 paperId 与页码非法返回 null/敏感字段不入对象；静态测试断言两处常量均为 200｜回滚:`R16_SELECTION_QUOTE_ENABLED=false` 不显示引用与引用条｜边界:只新增文件；不改既有 JS 测试。

### 3.2 左栏选区交互与引用条
- [x] 3.2 选区生成引用并带入输入框（依赖:3.1、2.3）｜模块/交付:`static/js/source_sidebar.js`、`static/js/source_pdf.js`、`static/js/components/agent_panel.js`（**修改**）｜要点:文本层 `selectionchange` 去抖后显示浮动「引用」按钮（`aria-label="引用所选原文"`），并提供工具栏「引用选区」与「从剪贴板引用」键盘路径（剪贴板不可读时提供粘贴文本框）；`agent_panel` 新增 `addQuote/removeQuote` 渲染引用条（来源 `P1 · 第 3 页 · 第 2 段` + 截断后原文 + 移除按钮 `aria-label="移除引用"`）；引用后输入框获得焦点但**不自动发送**、不改写输入；移除后从 `pendingQuotes` 与下一次 payload 清除并提示；无文本层页面提示「该页不支持文本选取」并保留「打开整篇/下载原文」；`R16_SELECTION_QUOTE_ENABLED=false` 时不显示引用入口与引用条｜验收:`test_r16_frontend_static`（6.1）断言 `addQuote`/`removeQuote`/`aria-label` 存在；`tests/test_r13_frontend_static.py::test_agent_panel_endpoints_and_payload_fields` 仍绿；真实浏览器选区与键盘路径项按 6.3 标注｜回滚:开关关闭｜边界:不臆造/补全/改写选区；不改聊天记录与草稿；不新增持久化键。
### 3.3 POST /agent 追加 quotes 字段（后端最小扩展）
- [x] 3.3 选区引用注入 Agent 问答链路（依赖:3.1）｜模块/交付:`web/handler.py`、`app/agent_service.py`、`app/qa_service.py`（**修改**，仅追加可选参数/字段）｜要点:`api_agent` 校验 `quotes`（数组、≤3 条、每字段类型、`quote` 1–200 字、`paths.check_paper_id`、`page` 为 int），非法返回 `E_FIELD_INVALID`（`detail.sub` 标 `quotes`）且不进入编排；`dispatch_agent(..., quotes=None)` 与 `AgentSession.__init__(..., quotes=None)` 保存 `self.quotes`，**仅在 `_run_rag`** 调 `qa_service.ask(..., selection_quotes=self.quotes)`，技能/元数据路由忽略 `quotes`；`qa_service.ask` 追加可选 `selection_quotes`：校验论文可读、`page` 在 `1..page_count`、`quote` 非空 ≤200；`para` 给出时校验段落存在且 `_match_key(quote)` 为段落子串（失败拒用该条并回显原因，不静默丢弃），`para` 为空按「用户选区引用」接受并标 `verified:false`（不作引用证据）；响应 `result.selection_quotes` 回显 `{paper_id,page,para,quote,label,verified}`；离线 `_maybe_assist` 直接返回、零模型请求；`buildPayload` 仅在 `quotes` 非空时追加；**不新增 route/终止原因/trace 字段/`trigger_source` 枚举**｜验收:3.4 断言全绿；`test_api_contract` 既有 `/agent` 断言仍绿（新增字段为可选）；mock 断言技能路由不读 `quotes`、离线 `llm_client.complete` 计数为 0｜回滚:不传 `quotes` 即 r15 行为；`R16_SELECTION_QUOTE_ENABLED=false` 时前端不发送｜边界:不改五路路由、终止原因、trace、`judge_method`、RAG 检索算法与 3000 字预算语义。

### 3.4 tests/test_r16_selection_quote.py 后端引用校验
- [x] 3.4 后端引用校验用例（依赖:3.3）｜模块/交付:`tests/test_r16_selection_quote.py`（**新增**）｜要点:覆盖 200 字句界截断、3 条/800 字上限、`para` 缺失与给出两种校验、失效论文 `E_PAPER_NOT_READY`、离线不调用模型（mock `llm_client.complete` 计数 0）、`quotes` 字段白名单与非法返回 `E_FIELD_INVALID`、响应回显不含路径/文件名/凭据、`verified` 语义（`para` 空为 false）、技能/元数据路由忽略引用；用临时数据目录与 mock，不写真实 `data/`｜验收:`python -m unittest tests.test_r16_selection_quote -q` 全绿；零真实网络；既有测试文件零改动｜回滚:删除新增文件｜边界:只新增文件；不改 `test_agent_api.py` 既有断言。

### 3.5 引用失效、离线与超限降级
- [x] 3.5 引用降级与门控复用（依赖:3.2、3.3）｜模块/交付:`static/js/components/agent_panel.js`、`static/js/selection_quote.js`（**修改**）｜要点:超 200 字按句界截断并提示「已按句界截断至 200 字」；超 3 条/800 字拒绝并说明；引用指向失效/不可读论文时阻止发送并说明「该论文已失效，无法引用提问」，保留草稿；离线时引用条保留但标注「离线：未发送至模型」，走既有检索摘录；`buildPayload` 仅 `quotes` 非空时追加；`R16_SELECTION_QUOTE_ENABLED=false` 时不显示引用入口与引用条｜验收:`node --test tests_js/selection_quote.test.js` 与 3.4 全绿；`test_r16_frontend_static`（6.1）断言 `buildPayload` 条件追加；离线零外发以 mock 计数与网络面板证据（未实测则标注）｜回滚:`R16_SELECTION_QUOTE_ENABLED=false`｜边界:不静默丢弃引用；每类失败有可读原因与动作；不绕过越界/范围/离线门控。

## 4. KaTeX 公式渲染（组 4，依赖：组 0、组 2；可与组 3 并行）

### 4.1 math_render.parseMathSegments 切分 + 单测（测试先行）
- [x] 4.1 实现并测试公式切分纯函数（依赖:0.3）｜模块/交付:`static/js/math_render.js`（**新增**，先落切分函数）、`tests_js/math_parse.test.js`（**新增**）｜要点:导出 `parseMathSegments(text) -> Segment[]`（`{type:"text",text}` 或 `{type:"inline"|"block",tex,raw}`）；优先级 `$$...$$ > \[...\] > $...$ > \(...\)`；`$` 规则——起始 `$` 后非空白、前非反斜杠；不解析 fenced code ```...``` 内内容；未配对/空公式按 `text` 原样保留；只切分不改写；纯函数零 DOM/零网络｜验收:`node --test tests_js/math_parse.test.js` 全绿；覆盖四类定界符/未配对按文本/代码块不解析/空公式/块级与行内区分/嵌套文本顺序｜回滚:`R16_VENDORED_MATH_ENABLED=false` 时公式按原始 TeX 文本显示（不标注失败）｜边界:不改写公式符号；不做公式语义解析。

### 4.2 math_render.renderRichText 与 KaTeX 本地渲染
- [x] 4.2 实现本地 KaTeX 渲染与失败回退（依赖:4.1、0.3、0.4）｜模块/交付:`static/js/math_render.js`（**修改**，新增渲染函数）｜要点:导出 `R16_VENDORED_MATH_ENABLED = true`、`renderRichText(text) -> DocumentFragment`；首次调用动态注入 `vendor/katex/katex.css` 并 `import("/vendor/katex/katex.mjs")`（**无 CDN、无运行时 npm**）；`katex.renderToString(tex,{displayMode,throwOnError:true,trust:false,strict:"ignore",output:"html"})`，成功输出用 `DOMParser.parseFromString(...,"text/html")` + `importNode` 插入（**禁止 `innerHTML`**）；失败 catch 输出 `.math-fallback`（原始 TeX 用 `textContent` + 「公式渲染不可用」+ 复制按钮）；每个公式包裹 `.math-inline`/`.math-block` 并 `data-tex` 保存源码；提供「查看 TeX/复制」（`navigator.clipboard` 失败回退 textarea）；微任务/`requestIdleCallback` 分批，单条 ≤100 ms、20 条 ≤500 ms，不阻塞输入框；KaTeX 资源加载失败时全部按源码显示并标注「公式渲染不可用（本地资源加载失败）」｜验收:`node --check static/js/math_render.js`；`python -m unittest tests.test_zero_deps -q`（无 innerHTML、无 `from "https:`）；`test_r16_frontend_static`（6.1）断言无 innerHTML/外链与开关常量；真实浏览器布局与耗时项按 6.3 标注｜回滚:`R16_VENDORED_MATH_ENABLED=false`｜边界:不改 PDF 原页；不回退 CDN；不显示空白或删除公式。
### 4.3 公式渲染接入 AI 输出、卡片、问答、对比表与译文
- [x] 4.3 接入五类文本面（依赖:4.2）｜模块/交付:`static/js/components/agent_panel.js`、`static/js/views/card.js`、`static/js/views/qa.js`、`static/js/views/compare.js`、`static/js/components/bilingual.js`（**修改**）｜要点:AI 聊天输出、速读卡条目、问答要点与引用、对比表单元格、译文块的原文文本化视图统一经 `math_render.renderRichText` 渲染；行内 `.math-inline` 与块级 `.math-block` 视觉可区分；PDF 原始页视图（2.2）保持原貌不改写；结果内容与锚点语义不变；渲染失败回退源码并标注「公式渲染不可用」｜验收:`test_r16_frontend_static`（6.1）断言上述文件引用 `renderRichText`；既有 `test_r14_frontend_static`/`test_r15_frontend_static` 断言仍绿；真实浏览器行内/块级布局项按 6.3 标注｜回滚:`R16_VENDORED_MATH_ENABLED=false` 时均按原始 TeX 文本显示｜边界:不改结果数据结构与锚点；不改 PDF 原页；不改变译文与原文对齐。

### 4.4 CSS 公式块、行内与源码样式
- [x] 4.4 公式与源码样式（依赖:4.2、4.3）｜模块/交付:`static/css/components.css`（**修改**）｜要点:`.math-inline`（基线对齐、不破坏行高）、`.math-block`（`overflow-x:auto`、`max-width:100%`、不溢出容器、上下留白）、`.math-fallback`（等宽字体、可换行、源码可选可复制）、`.math-copy`（复制/查看 TeX 按钮）；`prefers-reduced-motion` 覆盖新增过渡；不新增 `@import url(http`、不引 CDN、不新增加载外部字体｜验收:`test_r16_frontend_static`（6.1）断言三个类存在；既有 CSS 断言仍绿；375px 下块级公式容器内横向滚动、无整页横向滚动（浏览器项按 6.3 标注）｜回滚:移除增量样式块｜边界:不覆盖全局排版与既有语义色；不改 base.css 既有规则。

### 4.5 公式开关与离线零外发自查
- [x] 4.5 公式开关与本地可用自查（依赖:4.2、4.4）｜模块/交付:无产品改动（只读自查与交付记录）｜要点:确认 `R16_VENDORED_MATH_ENABLED` 为代码级常量（不进 `service.json`/设置页/持久化）；KaTeX 与字体全部来自 `/vendor/katex/*`，断网可用、无 CDN；源码扫描无 `https://`/`cdn.`/`@import url(http`；关闭开关后公式按原始 TeX 文本显示且不标注失败｜验收:`test_r16_frontend_static`（6.1）静态断言；`python -m unittest tests.test_zero_deps -q`（static 无外链）；真实浏览器断网项按 6.3 标注｜回滚:`R16_VENDORED_MATH_ENABLED=false`｜边界:不新增存储键；不改 `static/index.html`。

## 5. 视觉/OCR 页面解析（组 5，依赖：组 2、组 3，5.3 模型通道需先验证）

### 5.1 vision_parse.checkVisionLimits 纯函数 + 单测（测试先行）
- [x] 5.1 实现并测试视觉外发限额（依赖:2.2）｜模块/交付:`static/js/vision_parse.js`（**新增**，先落纯函数）、`tests_js/vision_limits.test.js`（**新增**）｜要点:导出常量 `MAX_VISION_PAGES=2`、`MAX_PAGE_BYTES=1.5*1024*1024`、`MAX_VISION_BODY_BYTES=3*1024*1024`；`checkVisionLimits(images) -> {ok,code,pageBytes,bodyBytes}`：按 base64 长度估算解码字节（×3/4），逐页校验单页 ≤1.5 MB、总页数 ≤2、请求体（含 JSON/base64 开销）≤3 MB；超页/超单页/超体积分别返回不同 `code`；纯函数零 DOM/零网络/零 storage；与既有 3000 字文本上限分别计量、共享单次外发预算（仅作常量登记）｜验收:`node --test tests_js/vision_limits.test.js` 全绿；覆盖 2 页上限/单页 1.5 MB/请求体 3 MB/base64 开销估算/超限 code；`python -m unittest tests.test_zero_deps -q` 通过｜回滚:`R16_VISION_PARSE_ENABLED=false` 时不加载、不生成图像｜边界:只新增文件；限额为默认值（可后续由用户调整），常量单点定义。

### 5.2 app/vision_service.py 门控、限额复核、调用与降级映射
- [x] 5.2 实现视觉解析服务（依赖:5.1、5.3）｜模块/交付:`app/vision_service.py`（**新增**）｜要点:模块级 `VISION_PARSE_ENABLED = True`（代码级）；`gate(cfg, explicit)` 四条件——`explicit` 为真、`cfg.offline == False`、`cfg.address` 非空、`cfg.last_test.ok == True`、`cfg.enabled == True`，返回 `{ok,reason}`（离线/未配置/未测通分别给原因）；`check_limits(images)` 后端复核页数/单页/请求体；`parse_page(batch, request)` 调 `llm_client.complete_vision(cfg, prompt, images, timeout=30)`：成功 `{status:"ok",text,page,source:"model_vision",elapsed_ms}`、模型 4xx/不支持图像 `{status:"degraded",degraded_reason:"vision_unsupported"}`、超时 `{status:"timeout",degraded_reason:"vision_timeout"}`、其它 `{status:"failed",degraded_reason:"vision_upstream"}`；**不写 QARecord、不写 trace、不落盘图像/结果**，日志只记 `page/bytes/status/elapsed_ms`；离线零外发｜验收:5.6 断言全绿；`VISION_PARSE_ENABLED=False` 时 `parse_page` 直接返回降级且 `complete_vision` 计数 0；`python -m py_compile app/vision_service.py` 通过｜回滚:`VISION_PARSE_ENABLED=False`（前端提示「视觉解析已停用」，后端零外发）｜边界:不改 `complete/translate`；不写记录/日志正文；不重试。
### 5.3 infra/llm_client.complete_vision 图像请求扩展
- [x] 5.3 新增视觉模型请求函数（依赖:0.3，需先验证模型是否支持图像，对应 spec 11-f）｜模块/交付:`infra/llm_client.py`（**修改**，仅新增函数）｜要点:新增 `complete_vision(cfg, prompt, images, timeout=30)`；请求体 OpenAI 兼容——`{"model": cfg.model or "default", "temperature": 0, "max_tokens": 1200, "messages": [{"role":"user","content":[{"type":"text","text":prompt},{"type":"image_url","image_url":{"url":"data:image/jpeg;base64,<...>"}}]}]}`；复用 `_gate(cfg)`（离线抛 `E_OFFLINE_BLOCKED`）与 `redact_payload`；**不改**既有 `complete`/`translate` 语义与 3000 字文本口径；日志只记页数/字节/状态，**不记录 `Authorization` 与图像 base64**；供应商只接受纯文本 `messages` 时由上层捕获 4xx 映射 `vision_unsupported`；先做连通性验证，不支持则如实降级、不猜测供应商能力｜验收:5.6 中 mock 断言请求体结构（含 `type:text`/`type:image_url`）；`python -m unittest tests.test_translation_offline tests.test_translation_contract -q` 零回归；`python -m py_compile infra/llm_client.py` 通过｜回滚:不调用该函数即无影响；`VISION_PARSE_ENABLED=False` 时不进入｜边界:不改既有函数签名与返回；不把 `api_key`/路径/base64 写日志；不新增依赖。

### 5.4 qa_service purpose=visual 短路与 handler 字段校验
- [x] 5.4 视觉请求接入 `/qa`（依赖:5.2、5.3）｜模块/交付:`app/qa_service.py`、`web/handler.py`（**修改**，仅追加可选字段）｜要点:`api_qa` 校验 `purpose ∈ {None,"qa","visual"}`、`images` 数组结构（`page` int、`mime` 白名单 `image/jpeg|image/png`、`data` 为无 `data:` 前缀的 base64）、`vision` 对象（`paper_id/page/lang`）；`qa_service.ask(..., purpose=None, images=None, vision=None)` 检测 `purpose=="visual"` → 调 `vision_service.parse_page`（**不检索、不写 QARecord、不写 trace**）；离线时后端兜底降级并提示，不发起外发；响应新增可选 `vision{status,text?,page,source,degraded_reason?,elapsed_ms}`；旧客户端不传 `purpose/images` 时请求/响应与 r15 完全一致；不新增端点｜验收:5.6 断言全绿；`test_api_contract` 既有 `/qa` 断言不变；离线 `complete_vision` 计数 0｜回滚:不传 `purpose` 即旧行为；`VISION_PARSE_ENABLED=False` 一律降级｜边界:不改 `question/paper_ids/session_id/mode` 语义；不改既有问答分支；不写记录/落盘。

### 5.5 vision_parse.run 前端：成像、外发、取消与标注
- [x] 5.5 实现前端视觉解析流程（依赖:5.1、5.4、2.2）｜模块/交付:`static/js/vision_parse.js`（**修改**，新增 `run`）、`static/js/source_sidebar.js`（**修改**，视觉入口）｜要点:导出 `R16_VISION_PARSE_ENABLED = true`、`run(ctx, pageNo)`；`page.render({canvasContext,viewport})` 由 scale 2.0 起、超限降 1.5/1.0，`canvas.toBlob("image/jpeg",0.82)` → base64 **仅内存**；`checkVisionLimits` 预检后 `POST /api/v1/batches/{bid}/qa`（`purpose:"visual"`、`paper_ids:[pid]`、`images`、`vision`）；`AbortController` 30 s 超时与用户取消，取消后丢弃响应并释放 base64；结果块显示「由模型视觉解析生成 · 第 N 页」，与原文引用视觉区分；降级显示原因并提供「改用文本抽取」；读 `GET /settings` 与 `GET /settings/model`，离线/未配置/未测通时禁用入口并显示具体原因；**不随打开左栏/翻页/选区/公式渲染自动触发**，批量入口默认隐藏、逐页确认；`R16_VISION_PARSE_ENABLED=false` 时隐藏入口、不生成图像、不发请求｜验收:`test_r16_frontend_static`（6.1）断言 `AbortController`/`checkVisionLimits`/`purpose`/开关常量；真实浏览器与真实模型项按 6.3 标注；mock 下离线零外发｜回滚:`R16_VISION_PARSE_ENABLED=false`（前端）与 `VISION_PARSE_ENABLED=False`（后端）双开关｜边界:前端禁用不作为安全边界（后端 `vision_service.gate()` 复核）；图像不落盘/不入日志/不缓存；不自动重试。
### 5.6 tests/test_r16_vision.py 门控、限额与降级矩阵
- [x] 5.6 视觉解析后端用例（依赖:5.2、5.4）｜模块/交付:`tests/test_r16_vision.py`（**新增**）｜要点:用临时数据目录与 mock `llm_client.complete_vision`，覆盖——四条件门控（离线/未配置/未测通/未显式触发均不外发）、2 页/1.5 MB/3 MB 限额（超限 `E_REQUEST_TOO_LARGE`/`E_FIELD_INVALID`）、mock 成功返回标注 `source:"model_vision"`、模型 4xx 不支持图像 → `vision_unsupported`、超时 → `vision_timeout`、取消、`purpose=visual` 不写 QARecord/trace、日志无图像/base64、离线 `complete_vision` 计数 0、旧客户端不传字段行为不变；`VISION_PARSE_ENABLED=False` 时零外发｜验收:`python -m unittest tests.test_r16_vision -q` 全绿；零真实网络；不改既有测试文件｜回滚:删除新增文件｜边界:只新增文件；不得以 mock 冒充真实模型结果（真实项归 6.3 标注「未验证」）。

### 5.7 视觉开关、默认不自动触发与批量关闭核对
- [x] 5.7 视觉开关与默认行为核对（依赖:5.2、5.5）｜模块/交付:无产品改动（只读核对与交付记录）｜要点:确认 `VISION_PARSE_ENABLED`（`app/vision_service.py`）与 `R16_VISION_PARSE_ENABLED`（`static/js/vision_parse.js`）均为代码级常量、默认 `true`、不进 `service.json`/设置页/持久化；两者任一 `false` 时前端隐藏入口且后端一律降级、零外发；核对打开左栏/翻页/选区/公式渲染均不触发视觉；批量「含公式页一键请求」默认关闭且逐页确认；`spec 8.6-2` 的 2 页/1.5 MB/3 MB 已落为前后端同名单点常量｜验收:6.1 静态断言命中两开关常量与限额常量；6.4 逐项核对；grep 确认无自动触发调用点（视觉入口仅显式点击绑定）｜回滚:任一开关置 `false`｜边界:不改 `service.json`；不改变限额默认值（如需调整留待用户拍板）。

## 6. 静态断言、全量回归与交付核验（组 6，依赖：组 0～组 5）

### 6.1 tests/test_r16_frontend_static.py 静态断言
- [x] 6.1 新建 r16 前端静态约束测试（依赖:0.2～5.7 文件落地）｜模块/交付:`tests/test_r16_frontend_static.py`（**新增**）｜要点:沿用 `tests/test_r14_frontend_static.py`/`tests/test_r15_frontend_static.py` 的 `_read/_exists/_read_project` 与 unittest 风格（纯文件读取、零浏览器）；断言——①6 个新模块 `static/js/{source_sidebar,source_pdf,anchor_map,selection_quote,math_render,vision_parse}.js` 与 4 个新 JS 测试文件存在；②`vendor/` 存在且**无** `*.min.js`、`node_modules`、`dist`、依赖清单；③主 `static/` 无 `innerHTML`、无外链（`http(s)://`/`cdn.`）；④`/vendor/*` 路由与 `.mjs` MIME 存在（`web/static_server.py`）；⑤6 开关常量存在——`R16_SOURCE_SIDEBAR_ENABLED`（source_sidebar.js）、`R16_SELECTION_QUOTE_ENABLED`（selection_quote.js）、`R16_VENDORED_MATH_ENABLED`（math_render.js）、`R16_VISION_PARSE_ENABLED`（vision_parse.js）、`SOURCE_PDF_STORE_ENABLED`（app/source_service.py）、`VISION_PARSE_ENABLED`（app/vision_service.py）；⑥`source_sidebar.js` 无 `localStorage`/`sessionStorage`；⑦`math_render.js` 无 `innerHTML`、无 `from "https:`；⑧`static/index.html` 仍 1 个 `<script`；⑨`agent_panel.js` 的 `buildPayload` 仅在 `quotes` 非空时追加；⑩复用 0.2 的授权清单常量，断言后端改动集合 ⊆ 授权清单（不弱化守护）｜验收:`python -m unittest tests.test_r16_frontend_static -q` 全绿；失败信息定位到文件与关键字；不依赖网络/浏览器｜回滚:删除新增文件｜边界:只新增文件；不改既有测试断言语义；与 0.2 共用清单口径。

### 6.2 全量回归与只增不减复核
- [x] 6.2 执行全量回归（依赖:0.2、6.1 及组 1～组 5 全部落地）｜模块/交付:无改动（只读执行与记录）｜要点:按固定顺序——①`python -m py_compile` 全仓通过；②`python -m unittest discover -s tests -t . -q`：基线 **555** 项 + r16 新增（`test_r16_*` 4 个文件与 `test_api_contract` 新增方法）**零失败**，失败逐项归因，禁止改断言「修绿」；③`node --test tests_js`：基线 **75** 项 + `anchor_map/selection_quote/math_parse/vision_limits` 新增 **零失败**；④`python -m unittest tests.test_zero_deps -q` 通过（vendor `.mjs` 不触发 `.min.js` 禁令，主 `static/` 无 innerHTML/外链）；⑤`git diff --stat` 核对既有测试仅 0.2 两处守卫修正与 `test_api_contract` 计数同步，其余既有测试文件零改动；⑥记录 Python/前端新增用例数与总数变化｜验收:两套测试全绿、555/75 只增不减；零依赖扫描通过；0.1 记录的 2 项失败已消除；无「改断言使测试通过」痕迹｜回滚:逐开关回退后重跑，仍应零失败（6.4 核对）｜边界:不用改产品语义迁就测试；本轮不做 Git 提交。
### 6.3 VR-25～VR-32 逐条核验与「未验证」口径
- [x] 6.3 逐条核验验收判据（依赖:6.1、6.2）｜模块/交付:无改动（核验清单与交付记录）｜要点:按 spec 逐条给「证据来源 + 结论」——**自动化项**：VR-25 入口与左栏结构（2.5/2.6 + 6.1 静态断言）、VR-26 锚点映射与越界/失配分支（2.1 单测 + 2.2 代码路径）、VR-27 引用构造/注入/离线（3.1、3.4、3.5）、VR-28 公式切分/渲染/失败回退（4.1、4.2、4.4）、VR-29 视觉门控/限额/降级（5.6 mock）、VR-30 数据与依赖审计（1.2、1.5、6.1、6.4）、VR-31 回归基线（6.2）、VR-32 本地渲染与 PDF 生命周期（1.1、1.3、1.5、6.2）；**真实浏览器项（必须真实操作，不得以静态断言冒充）**：三类结果触发左栏、三形态一致、锚点跳页高亮、选区引用、公式行内/块级布局与横向滚动、离线网络面板请求计数为 0（除显式视觉）；**真实模型项**：已配置且非离线时单页图像外发、模型不支持图像 4xx 降级、超时/取消；每项标注「已验证（证据）/未验证（原因）」｜验收:VR-25～VR-32 全部有结论行、无空白；真实浏览器/真实模型未执行时写「未验证（原因：无真实浏览器/模型环境）」并说明复核方式，禁止伪造通过、禁止以 mock 冒充真实结果｜回滚:无（只读核验）｜边界:核验不改产品代码；不联网；「未验证」项汇总进 6.5。

### 6.4 后端与不动面终核、6 个回滚开关与三项授权复核
- [x] 6.4 终核（依赖:6.2、6.3）｜模块/交付:无改动（只读核对）｜要点:①**后端改动面终核**——`git status --short` 的后端改动集合必须 ⊆ 0.2 授权清单（r15 3 个 + r16 8 个），`core/pdfread/**`、`core/retrieval/**`、`core/translation/**`、`core/anchor.py`、`app/tasks.py`、`app/trace_store.py`、`app/translate_service.py` 零改动（哈希/`git diff` 核对）；②**Agent 语义终核**——五路路由、终止原因枚举、trace 字段、`judge_method` 域、`trigger_source` 枚举均未变；③**6 个回滚开关逐一核对**——`R16_SOURCE_SIDEBAR_ENABLED`（source_sidebar.js）、`R16_SELECTION_QUOTE_ENABLED`（selection_quote.js）、`R16_VENDORED_MATH_ENABLED`（math_render.js）、`R16_VISION_PARSE_ENABLED`（vision_parse.js）、`SOURCE_PDF_STORE_ENABLED`（app/source_service.py）、`VISION_PARSE_ENABLED`（app/vision_service.py），均为代码级常量、默认 true、可独立关闭、不进 `service.json`；④**三项授权复核**——只读端点 `GET .../source` 已获批准且路由计数为 45、CSP 三指令改动已获批准且 `script-src` 仍 `'self'`、`data/` 仅写批次子目录口径已确认；⑤**安全与数据终核**——仅回环、`data/` 既有素材与 `data/config/*.json` 零修改、凭据不回显/不入日志、离线除显式视觉外零外发、无页面图像/视觉中间结果落盘或入日志/备份、备份不含 `source.pdf`；⑥**依赖终核**——无运行时 npm、无 CDN、无第三方 Python 包、无 `package.json`/`node_modules`；⑦不新增持久化键（`pr.agentPanel`/`pr.bs.*` 不变）｜验收:后端改动与授权清单零差异；6 开关可独立关闭且关闭后行为回到 r15（逐开关冒烟）；三项授权与实现一致；不动面零差异；无凭据外泄｜回滚:按 6.5 回滚步骤逐项执行｜边界:只读核对，不修改 `data/` 与凭据；不改产品代码。

### 6.5 交付说明与不提交声明
- [x] 6.5 交付收尾（依赖:6.2、6.4）｜模块/交付:无改动｜要点:按既有偏好（页面结构、状态保存方式、文件清单、测试证据、限制）精简汇报——①**改动面文件清单**：新增（`vendor/**`、`app/source_service.py`、`app/vision_service.py`、6 个前端模块、4 个 Python 测试、4 个 JS 测试）、修改（后端 7 个 + 前端 8 个 + 2 份 CSS + 2 个既有守卫测试）、仅追加（`tests/test_api_contract.py`）；②**测试证据**：Python 555+ 与前端 75+ 的实测数字、r16 新增用例计数、0.1 的 2 项失败已消除的证明；③**VR-25～VR-32 结论表与「未验证」项汇总**（含原因与复核方式）；④**已知限制**：真实浏览器/真实模型项若未执行、`data/` 口径解释、视觉能力取决于供应商是否支持图像、KaTeX 不支持的语法回退源码；⑤**回滚方式**：6 个代码级开关，逐个关闭的效果与数据影响（source.pdf 已落盘者按 AR-86 删除，不自动迁移）；⑥**明确声明**「本轮未做 Git 提交与推送、未自动联网、未修改 `data/` 既有素材与凭据、未改解析/检索/翻译/锚点语义、未改 Agent 五路与终止原因/trace/`trigger_source`」｜验收:交付说明与实测记录一致，不出现与记录不符的「全部通过」；未验证项如实标注；不提交声明明确；无空白项｜边界:仅文档化，不产生产品代码变更。

---

**r16 任务统计**：共 **7 个任务组、40 项任务**（组 0：0.1～0.6 共 6 项；组 1：1.1～1.6 共 6 项；组 2：2.1～2.6 共 6 项；组 3：3.1～3.5 共 5 项；组 4：4.1～4.5 共 5 项；组 5：5.1～5.7 共 7 项；组 6：6.1～6.5 共 5 项）。

**依赖链与执行顺序**：组 0（0.1 基线 → 0.2 守卫修正；0.3 vendor → 0.4 `/vendor` 路由；0.5 CSP 与 0.6 口径为授权前置）→ 组 1（1.1 红基线 → 1.2 → 1.3 → 1.4 → 1.5 → 1.6 授权端点）→ 组 2（2.1 → 2.2 → 2.3 → 2.4 → 2.5 → 2.6）→ 组 3（3.1 → 3.2 → 3.3 → 3.4 → 3.5）→ 组 4（4.1 → 4.2 → 4.3 → 4.4 → 4.5）→ 组 5（5.1 → 5.3 → 5.2 → 5.4 → 5.5 → 5.6 → 5.7；5.3 需先验证模型图像能力）→ 组 6（6.1 → 6.2 → 6.3 → 6.4 → 6.5）。组 2/组 3/组 4 分属不同文件可并行，但同文件内串行；组 5 依赖组 2（成像）与组 3（面板通道）；组 6 依赖全部落地。

**回滚开关落点（6 个，均为代码级常量，不进 `service.json`/设置页/持久化）**：`R16_SOURCE_SIDEBAR_ENABLED`（`source_sidebar.js`，默认 true）→ 2.3、2.4、2.5、6.4；`R16_SELECTION_QUOTE_ENABLED`（`selection_quote.js`/`agent_panel.js`，默认 true）→ 3.1、3.2、3.5、6.4；`R16_VENDORED_MATH_ENABLED`（`math_render.js`，默认 true）→ 4.1、4.2、4.3、6.4；`R16_VISION_PARSE_ENABLED`（`vision_parse.js`，默认 true）→ 5.5、5.7、6.4；`SOURCE_PDF_STORE_ENABLED`（`app/source_service.py`，默认 true）→ 1.2、1.3、1.5、6.4；`VISION_PARSE_ENABLED`（`app/vision_service.py`，默认 true）→ 5.2、5.4、5.7、6.4。

**关键红线落点**：r13/r14「后端零改动」守卫修正（基于已提交基线的授权清单，不弱化守护）→ 0.2、6.1、6.2；PDF 原文生命周期 AR-86（落盘/补写/覆盖/删除/备份排除/容量）→ 1.1～1.5、6.3；真实安全红线（`data/` 与素材只读、凭据、回环、离线零外发、不伪造）→ 1.2、1.5、3.3、5.2、5.6、6.4；不动面（`core/pdfread|retrieval|translation|anchor`、Agent 五路/终止原因/trace/`trigger_source`）→ 3.3、5.4、6.4；vendor 不触发 `test_zero_deps`（根 `vendor/` + `.mjs`，禁 `.min.js`/`package.json`/`node_modules`/`dist`）→ 0.3、0.4、6.1、6.2；视觉外发上限与门控（2 页/1.5 MB/3 MB、四条件、显式触发、不落盘）→ 5.1、5.2、5.4、5.6；VR-25～VR-32 逐条核验与「未验证」口径 → 6.3、6.5；555 Python / 75 前端回归与只增不改 → 6.2。

**需用户授权项汇总（未获批准前对应任务保持待办，不得先实现）**：①**新增只读端点** `GET /api/v1/batches/{bid}/papers/{pid}/source`，路由 44→45、`include_internal` 44→47（任务 1.6）；②**CSP 放宽**——`style-src 'self' 'unsafe-inline'`、新增 `worker-src 'self'`、`img-src 'self' data: blob:`，`script-src` 仍 `'self'`（任务 0.5）；③**「`data/` 仅写批次子目录 `batches/<bid>/papers/<pid>/source.pdf`」的解释口径**（任务 0.6，落实于 1.2/1.3）。另需用户拍板但不阻断设计的实现参数：PDF.js 版本与是否内置 CMap/标准字体（0.3）、视觉限额默认值 2 页/1.5 MB/3 MB 是否调整（5.1/5.7）、是否允许含公式页一键批量请求（默认关闭，5.5/5.7）、模型是否支持图像输入（5.3 需先验证，未验证则 6.3 标注）。任务全部落地后由实现代理执行编码，本文件不含任何代码实现。

---

# 增量 r17 编码任务清单（阶段 21，2026-12-06）

> 依据：`.codeartsdoer/specs/paper_reading_helper/spec.md`「增量 r17：元数据模型增强识别与原文缺失友好提示需求规格」（AR-87～AR-94、AP-28～AP-31、VR-33～VR-40、§8 数据约束、§9 范围外、§10 与既有增量边界、§11 待确认 a～h）与 `design.md`「增量 r17 技术设计」（7.0 设计边界与 a～h 取舍 / 7.1 实现模型与模块落点 / 7.2 接口设计 / 7.3 数据模型 / 7.4 降级矩阵 / 7.5 兼容与回滚 / 7.6 左栏友好提示 / 7.7 测试策略 / 7.8 风险映射与变更记录）。

> **定位（硬约束）**：本增量只做两件事——①**元数据增强识别**（模型从论文开头/结尾片段抽取 → 文件名解析 → 首页正则兜底，五字段标注来源，历史批次查询期懒补齐并写回 `meta.json`）；②**左栏原文缺失友好提示**（只改文案与样式，不恢复原文）。**采用方案 B**：新增 `app/meta_enrich_service.py` 作为唯一增强入口（`import meta_service` 复用 `extract_metadata`，只 import 不修改），`app/meta_service.py` **零改动**、`tests/fixtures/zero_change_baseline.json` **不变**。不改 `core/pdfread`/`core/retrieval`/`core/translation`/`core/anchor` 算法语义；不改 Agent 五路路由/终止原因/trace 字段/`trigger_source` 枚举；**不新增 API 端点**；不改 PDF 素材与 `data/` 既有素材；不恢复历史批次原文。

> **改动面**：
> - **新增**：`app/meta_enrich_service.py`、`tests/test_r17_meta_enrich.py`、`tests/test_r17_frontend_static.py`。
> - **修改（后端点，均在既有授权清单内）**：`app/ingest_service.py`（`_finish` 仅 1 处调用）、`web/handler.py`（`api_metadata_list` 查询前仅 1 处调用）。
> - **修改（前端点）**：`static/js/source_pdf.js`（`ensureDocument` 失败分支加 404 探测）、`static/js/source_sidebar.js`（`loadPage` 缺失提示分支与 `!state.paperId` 文案）、`static/js/views/meta.js`（`SOURCE_LABELS` 扩展与补齐状态展示）、`static/css/components.css`（新增 `.source-notice` 中性样式）。
> - **守卫同步**：`tests/test_r13_frontend_static.py`、`tests/test_r14_frontend_static.py`、`tests/test_r15_frontend_static.py`、`tests/test_r16_frontend_static.py` 的 `_BACKEND_CHANGE_ALLOWLIST` 各**仅新增**一行 `"app/meta_enrich_service.py"`。
> - **不动**：`app/meta_service.py`（**零改动**）、`tests/fixtures/zero_change_baseline.json`（**不变**）。

> **红线**：仅回环监听；`data/`、PDF 素材与用户原始文件只读，业务写入仅 `paper_dir/meta.json`；AI 外发仅论文开头/结尾裁剪片段（≤3000 字），不含凭据/本机路径/整篇正文/PDF 二进制；离线零外发；模型不可用不报错、不阻塞；既有测试基线（不低于 555 项 Python + 75 项前端 `node --test`）零失败；不弱化零改动基线与前端静态守卫、不改写既有断言语义；真实模型/真实浏览器未实测须标「未验证（原因）」，不以 mock 冒充。

> **本轮不做**：Git 提交与推送、自动联网、修改 `data/` 素材与凭据、恢复历史批次原文、扩展元数据字段、新增端点或持久化键、提供「重新识别」按钮（b 暂定）。

> **执行顺序**：组 0 → 组 1 → 组 2 → 组 3 → 组 4 → 组 5。组 1（后端增强）与组 3（前端左栏）分属不同文件可并行；组 2 依赖组 1；组 4 依赖组 1 新文件与组 3 前端落地；组 5 依赖全部落地。

## 需求覆盖映射

| 需求 | 任务 | 需求 | 任务 |
|------|------|------|------|
| AR-87 模型从开头/结尾抽取元数据 | T17-1.2、T17-1.3、T17-1.6 | AP-28 元数据展示增强结果与来源 | T17-2.3、T17-5.1 |
| AR-88 模型不可用时文件名+首页正则兜底 | T17-1.4、T17-1.5、T17-1.6 | AP-29 补齐加载态与失败提示 | T17-1.7、T17-2.2、T17-2.3 |
| AR-89 历史批次按需补齐并可缓存 | T17-1.7、T17-2.2 | AP-30 手动更正与冲突展示沿用 | T17-1.5、T17-2.3 |
| AR-90 来源标注与手动更正优先 | T17-1.5、T17-2.3 | AP-31 左栏原文缺失友好提示 | T17-3.2、T17-3.3、T17-5.1 |
| AR-91 外发最小化且离线零外发 | T17-1.2、T17-1.6、T17-5.5 | VR-33 模型可用路径（mock） | T17-1.2、T17-1.3、T17-5.2 |
| AR-92 可回退门控 | T17-1.1、T17-1.6、T17-5.5 | VR-34 模型不可用兜底 | T17-1.4、T17-1.5、T17-1.6、T17-5.2 |
| AR-93 零改动基线与前端守卫同步 | T17-2.4、T17-4.1、T17-4.2、T17-5.1 | VR-35 历史批次补齐与缓存 | T17-1.7、T17-5.2 |
| AR-94 原文缺失友好提示 | T17-3.2、T17-3.3、T17-5.1 | VR-36 来源标注优先级与回退开关 | T17-1.5、T17-1.6、T17-2.3、T17-5.2 |
| §8 数据约束（字段/来源/预算/工程） | T17-1.5、T17-1.7、T17-2.3 | VR-37 外发裁剪与离线零外发审计 | T17-1.2、T17-1.6、T17-5.2 |
| §10 与既有增量边界 | T17-2.1、T17-2.2、T17-2.4、T17-5.5 | VR-38 零改动基线与前端守卫同步 | T17-2.4、T17-4.1、T17-4.2、T17-5.1 |
| §11 a～g 待确认取舍 | T17-1.1、T17-1.2、T17-1.5、T17-1.7、T17-2.2、T17-3.2 | VR-39 左栏原文缺失友好提示 | T17-3.2、T17-3.3、T17-5.1、T17-5.4 |
| — | — | VR-40 未实测项标注纪律 | T17-5.4、T17-5.6 |

**覆盖自检**：AR-87～AR-94（8 条）、AP-28～AP-31（4 条）、VR-33～VR-40（8 条）共 20 条逐条有任务；§8 数据约束、§10 边界、§11 a～g 取舍另在三列登记；无孤立需求、无孤立判据、无空白映射。

## 组 0（r17）：前置核验与测试先行

### T17-0.1 回归基线记录与 r17 前置核验（只读）
- [x] T17-0.1 记录回归基线与前置状态（依赖:无）｜模块/交付:无产品改动（只读执行与记录）｜要点:执行 `python -m unittest discover -s tests -t . -q` 与 `node --test tests_js` 记录总数（不低于 555/75，实测不同以实测为准并写明）；核验 `app/meta_service.py` 当前 SHA-256 与 `tests/fixtures/zero_change_baseline.json` 记录一致；记录 `tests/test_r13/r14/r15/r16_frontend_static.py` 四个 `_BACKEND_CHANGE_ALLOWLIST` 现状（均已存在该常量）；记录 `git status --short` 与基线 `HEAD`｜验收:基线计数、`meta_service.py` 哈希一致、四份授权清单现状写入交付记录；确认除既有已知项外零失败；不改任何文件、不联网｜回滚:无（只读）｜边界:不修改测试与产品代码；不做 Git 提交。

### T17-0.2 tests/test_r17_meta_enrich.py 测试先行（红基线）
- [x] T17-0.2 建后端元数据增强红基线（依赖:T17-0.1）｜模块/交付:`tests/test_r17_meta_enrich.py`（**新增**）｜要点:unittest 风格，用临时数据目录（`paths.set_data_dir` + `tearDown` 还原，绝不写真实 `data/`），mock `llm_client.complete`；先落断言分组——①filename 多形态（Zotero 三段/两段、下划线、无年份、非法年份、多作者「等」、非 PDF 名）；②规则兜底与 `meta_service.extract_metadata` 一致；③mock 合法 JSON → 来源 `model`、五字段写入；④非 JSON/超时/4xx/401/离线/未启用五类降级 → 兜底且离线/未启用时 `complete` 计数为 0；⑤合法但空 JSON；⑥懒补齐写回与 `ai_attempted` 防重复；⑦并发单篇只补一次；⑧来源优先级；⑨用户手工值不被覆盖；⑩冲突登记；⑪`META_AI_EXTRACT_ENABLED=False` 回退且零外发；⑫仅写 `meta.json` 且 PDF/素材零改动；模块缺失时整体失败作红基线证据｜验收:`python -m unittest tests.test_r17_meta_enrich -q` 可执行、失败原因指向未实现；零网络、临时目录；不改既有测试｜回滚:删除新增文件｜边界:只新增文件；不写真实 `data/`。

## 组 1（r17）：后端元数据增强模块（方案 B）

### T17-1.1 meta_enrich_service 骨架与单一门控
- [x] T17-1.1 新增增强模块与门控（依赖:T17-0.2）｜模块/交付:`app/meta_enrich_service.py`（**新增**）｜要点:模块级 `META_AI_EXTRACT_ENABLED = True`（代码级常量、单一来源、可静态断言，不进 `service.json`/设置页/持久化）；常量 `META_HEAD_CHARS=2000`、`META_TAIL_CHARS=1000`、venue 已知缩写白名单（CVPR/ICCV/ACL/EMNLP/SIGIR/SAGE 等集中维护）；`_gate() -> {ok, reason}` 仅两因子——`META_AI_EXTRACT_ENABLED` 为真 **且** `config_service.model_config_internal()["enabled"]` 为真（等价 address+非离线+last_test.ok）；只 import `meta_service`（调用 `extract_metadata` 兜底，**不修改源文件**）、`config_service`、`llm_client`、`repo`、`paths`；不新增端点、不改 `meta_service`｜验收:T17-0.2 中门控相关断言可导入；`META_AI_EXTRACT_ENABLED` 静态可 grep；`python -m py_compile app/meta_enrich_service.py` 通过｜回滚:置 `META_AI_EXTRACT_ENABLED=False` 或删除新模块｜边界:唯一门控；不改 `meta_service.py`；不触碰 `data/`。

### T17-1.2 build_model_prompt 开头/结尾切片
- [x] T17-1.2 构造外发 prompt（依赖:T17-1.1）｜模块/交付:`app/meta_enrich_service.py`（新增函数）｜要点:`build_model_prompt(paragraphs) -> (instruction, head, tail)`：固定短指令（约 80 字，仅依据片段抽取五字段、缺失填 null、不得编造/补全片段外信息）；`head`=全部段落正文拼接后前 2000 字、`tail`=拼接后末 1000 字；总长受 `llm_client.MAX_PROMPT_CHARS=3000` 硬截断；外发内容**不含** file_name/本机路径/凭据/整篇正文/PDF 二进制｜验收:T17-0.2 断言 `head` 前缀与 `tail` 后缀正确、拼接总长 ≤3000、请求体不含 file_name/路径/凭据；超预算先裁剪｜回滚:门控关闭即不外发｜边界:复用既有 3000 字口径，不新增长度常量；日志不记正文。

### T17-1.3 parse_model_payload JSON 容错与字段校验
- [x] T17-1.3 解析模型返回（依赖:T17-1.1）｜模块/交付:`app/meta_enrich_service.py`（新增函数）｜要点:`parse_model_payload(raw) -> dict | None`：先整体 `json.loads`，失败用平衡括号提取首个 `{...}` 再解析，仍失败返回 `None`（降级）；字段校验——`title/venue` 取字符串、`authors` 接受列表或分隔串并切分、`year` 转 int 且 1900～当前年否则丢弃、`doi` **必须匹配既有 DOI 正则**否则丢弃（防编造）；缺字段返回 `None` 不编造；全字段空视为「模型无有效结果」｜验收:T17-0.2 中合法 JSON/非 JSON/部分字段/非法 DOI/非法年份断言全绿；不编造、不补全片段外信息｜回滚:返回 `None` 即走兜底｜边界:仅解析校验，不额外补全 venue/doi。

### T17-1.4 parse_filename_hint 文件名线索
- [x] T17-1.4 解析文件名线索（依赖:T17-0.2）｜模块/交付:`app/meta_enrich_service.py`（新增纯函数）｜要点:`parse_filename_hint(file_name) -> dict`：归一去目录（basename）、去 `.pdf`、trim；` - ` 切段——≥3 段（段 0 作者串、段 1 为 1900～当前年则年份、段 2.. 以 ` - ` 重拼为标题），恰 2 段且含合法年份时另一段按「含作者分隔符则作者，否则标题」；作者串去「等/et al/et al.」并按 `、 , ， ; ； and &` 切分、丢弃空与 >100 字符异常项；下划线风格取 1900～当前年片段为年份、**仅命中 venue 白名单**才采信 venue，title/authors 不采信；年份越界/标题空/作者空 → 该字段不返回；**绝不产 doi**；仅返回有明确依据字段｜验收:T17-0.2 filename 多形态断言全绿；输出无 doi 键；不联网、不外发｜回滚:门控关闭时不被调用｜边界:纯函数、零网络零 IO；文件名线索仅限本机自带 file_name。

### T17-1.5 merge_fields 优先级、来源与冲突
- [x] T17-1.5 合并与来源标注（依赖:T17-1.4）｜模块/交付:`app/meta_enrich_service.py`（新增函数）｜要点:`merge_fields(homepage_meta, filename_hint, model_meta, existing) -> (meta, sources, conflicts)`：逐字段优先级 `user > model > filename > homepage`；既有 `sources[field]=="user"` 保留用户值、自动识别**不覆盖**；否则按 model→filename→homepage 取首个非空，来源记对应枚举；全空 → 值 `UNKNOWN`（「未识别」）、来源「未识别」；同一字段两个自动来源非空且值不同 → 追加 `{field, values:[a,b], sources:[sa,sb], needs_confirm:true}` 到 `conflicts` 并列展示、**不自动择优**；用户更正某字段时清除该字段冲突；来源枚举兼容旧值 `auto_homepage`｜验收:T17-0.2 来源优先级/用户值不被覆盖/冲突登记断言全绿；每字段仅写一个来源；既有 `sources` 旧值仍可识别｜回滚:门控关闭时仅返回规则兜底结果｜边界:不改既有冲突展示口径；不扩展元数据字段（e 暂定只五字段）。

### T17-1.6 extract_and_enrich 入库用入口与降级
- [x] T17-1.6 增强入口与降级映射（依赖:T17-1.1、T17-1.2、T17-1.3、T17-1.4、T17-1.5）｜模块/交付:`app/meta_enrich_service.py`（新增函数）｜要点:`extract_and_enrich(batch, paper, paragraphs, file_name) -> dict`：门控不过 → 直接返回 `meta_service.extract_metadata(paragraphs, file_name)` 既有规则结果（不 filename 解析、不调模型、**零外发**）；门控过 → `build_model_prompt` → `llm_client.complete(cfg, instruction, [head, tail])`（`cfg` 取自 `model_config_internal`）→ `parse_model_payload` → `merge_fields`；捕获 `AppError`（离线/未配置/401/4xx/超时归一为 `E_MODEL_UNAVAILABLE`/`E_MODEL_UNAUTHORIZED`）与通用 `Exception`，一律降级规则兜底、**不向用户抛错、不重试**；日志只记 `outbound_chars`（已按 3000 截断），不记正文/file_name/路径；返回可直接写入 `meta` 的字典；只读写 `paper_dir/meta.json`、不写 PDF/素材｜验收:T17-0.2 门控开/关、五类降级、合法 JSON→model 断言全绿；离线/未启用时 `complete` 计数 0；`python -m py_compile` 通过｜回滚:`META_AI_EXTRACT_ENABLED=False` → 行为等于既有规则口径、零外发｜边界:不改 `llm_client`；不新增外发通道；不重试。

### T17-1.7 ensure_batch_enriched 懒补齐、缓存与并发锁
- [x] T17-1.7 历史批次懒补齐（依赖:T17-1.6）｜模块/交付:`app/meta_enrich_service.py`（新增函数）｜要点:`ensure_batch_enriched(batch) -> {enriched, attempted, skipped}`：遍历 `batch.papers`（与查询一致状态集 readable/failed/unsupported/interrupted）；经既有 `repo` 读该论文 `meta.json`，`ai_attempted==true` → 跳过（缓存命中、零模型调用）；门控不通过 → 规则兜底、**不置 `ai_attempted`**、`enrich_status="skipped"`；门控通过 → 读 `paragraphs` → `extract_and_enrich` → `repo.save_paper` **原子写回** `meta.json`，置 `ai_attempted=true`、`ai_enriched_at`、`enrich_status`（`ok`/`failed`）；单篇异常捕获、保留兜底结果、置 `ai_attempted=true`+`failed`+内部 `ai_error`（不外抛/不进展示主文案）、继续下一篇；模块级 `_inflight` 集合 + `threading.Lock` 保证同一 `(batch_id, paper_id)` **单篇只补一次**；只写 `meta.json`、不写 PDF/素材/`data/`；写回经既有 `WRITER` 串行与原子写｜验收:T17-0.2 首次补齐写回/二次零调用/`ai_attempted` 防重/并发单篇只补一次/单篇失败隔离断言全绿；写入仅 `meta.json`、PDF 与素材零改动｜回滚:门控关闭时不写 `ai_attempted`、直接返回兜底｜边界:不新增端点、不改 `query_metadata`；不提供「重新识别」（b 暂定）；单批 ≤5 篇串行。

## 组 2（r17）：入库/查询接线与零改动核验

### T17-2.1 ingest_service._finish 接入增强
- [x] T17-2.1 入库调用增强入口（依赖:T17-1.6）｜模块/交付:`app/ingest_service.py`（**修改** `_finish` 仅 1 处调用）｜要点:把 `_finish` 中 `meta_service.extract_metadata(result["paragraphs"], filename)` 改为 `meta_enrich_service.extract_and_enrich(batch, paper, result["paragraphs"], filename)`（`batch`/`paper` 由 `_finish` 现有 `batch_id`/`paper_id` 上下文构造的最小对象或等价入参）；模型不可用/异常时**仍完成入库**、保留可用兜底字段（不阻断）；不改解析/重试/失效联动与 `MAX_PAPERS`；该文件已在 `_BACKEND_CHANGE_ALLOWLIST`（无需新增登记）｜验收:T17-0.2 入库即增强断言全绿；mock 模型不可用时入库成功且 `meta` 有兜底字段；既有入库测试零回归｜回滚:恢复为 `meta_service.extract_metadata` 直连｜边界:只改 1 处调用；不改解析算法与 r16 PDF 落盘语义。

### T17-2.2 api_metadata_list 查询前懒补齐
- [x] T17-2.2 查询前触发补齐（依赖:T17-1.7）｜模块/交付:`web/handler.py`（**修改** `api_metadata_list` 仅 1 处调用）｜要点:在调用 `meta_service.query_metadata` **之前**调用 `meta_enrich_service.ensure_batch_enriched(batch)`；**不改 `query_metadata` 语义、不新增端点**；响应 `items[]` 仅在既有 `paper_id/status/meta/sources/conflicts/similar_to` 基础上**追加可选** `ai_attempted`、`enrich_status`（旧客户端忽略即可）；`PATCH .../metadata` 请求/响应不变；该文件已在 `_BACKEND_CHANGE_ALLOWLIST`｜验收:T17-0.2 首次查询补齐、二次命中缓存断言全绿；`tests/test_api_contract` 既有 `/metadata` 断言不变、路由计数不变；`ai_attempted`/`enrich_status` 为可选字段｜回滚:移除该调用即回到纯 `query_metadata`｜边界:不新增端点、不改字段语义、不改 `PATCH`；不阻塞首屏（单批 ≤5 串行、超时受限）。

### T17-2.3 meta.js 来源标签与补齐状态展示
- [x] T17-2.3 元数据清单展示来源与状态（依赖:T17-2.2、T17-1.5）｜模块/交付:`static/js/views/meta.js`（**修改**）｜要点:扩展 `SOURCE_LABELS` 覆盖 `model`（模型识别）/`filename`（文件名识别）/`homepage`（首页识别）/`auto_homepage`（旧值同义映射）/`user`（人工更正）/「未识别」；按 `items[].enrich_status`（`none/ok/failed/skipped`）展示渐进/失败态（如「识别中/已补齐/补齐失败/已跳过」），单篇失败不影响其余；缺值统一「未识别」并保留手工补充入口；**不新增端点调用、不改既有更正逻辑**｜验收:AP-28/AP-29/AP-30 展示断言（T17-5.1 静态 + T17-5.2 语义）覆盖；`model/filename/homepage/user` 可区分；旧 `auto_homepage` 仍显示「首页识别」｜回滚:保留旧 `SOURCE_LABELS`（新枚举按原值展示）｜边界:不改 `PATCH` 调用与冲突展示口径；不改其它视图。

### T17-2.4 app/meta_service.py 零改动核验（明确为「零改动」任务项）
- [x] T17-2.4 核验 `meta_service.py` 逐字节不变（依赖:T17-1.1）｜模块/交付:无产品改动（只读核验）｜要点:确认 `app/meta_service.py` **零改动**——`git diff --exit-code -- app/meta_service.py` 为空、SHA-256 与 `tests/fixtures/zero_change_baseline.json` 记录一致；新模块仅以 `import meta_service` 复用 `extract_metadata`，不复制其正则、不修改源文件；在交付记录登记「方案 B 下 `meta_service.py` 零改动」｜验收:`git diff` 为空、哈希一致；`tests/test_pdfread_zero_change` 继续通过；T17-5.1 静态断言校验哈希匹配｜回滚:无（本任务不产生改动）｜边界:**不修改** `meta_service.py`；如确需改动必须另开授权并同步基线（本轮不做）。

## 组 3（r17）：前端左栏原文缺失友好提示

### T17-3.1 source_pdf.ensureDocument 404 探测
- [x] T17-3.1 加载失败区分 404（依赖:无，可与组 1 并行）｜模块/交付:`static/js/source_pdf.js`（**修改** `ensureDocument` 失败分支）｜要点:在 `ensureDocument` 的 catch 分支对 `sourceUrl` 做一次轻量 `fetch(url, { method: "HEAD" })` 探测状态码；`404` → 抛 `ApiError("E_NOT_FOUND")`（复用 `api.js` 的 `ApiError`），其它状态或探测失败 → 抛原错误；正常加载路径**零额外请求**（HEAD 仅在失败后触发）；不改正常渲染与页缓存｜验收:T17-5.1 静态断言 `ApiError`/`HEAD`/`E_NOT_FOUND` 关键字存在；正常论文加载无新增请求（逻辑路径核验）｜回滚:移除 HEAD 探测，失败统一走既有错误分支｜边界:不改 PDF.js 渲染主流程与页码/高亮语义（r16）。

### T17-3.2 source_sidebar.loadPage 缺失原文友好提示
- [x] T17-3.2 左栏 404 友好提示与中性文案（依赖:T17-3.1）｜模块/交付:`static/js/source_sidebar.js`（**修改** `loadPage` 错误分支与 `!state.paperId` 分支）｜要点:catch 分支判断 `error.code === "E_NOT_FOUND"`——是 → 调用新增 `renderMissingSource()`：中性说明样式（`.source-notice`，**非** `.is-error` 红色告警），文案「该论文未保存原文（历史批次），重新导入该 PDF 后可回看」，**仅保留「重试」、去掉「下载原文」死链**，状态栏用中性语「未保存原文」，不出现「错误/故障/损坏」；否 → 走既有 `renderError(error, retry)`，语义不变；`!state.paperId` 分支改为中性说明「暂无可定位的原文信息，请从结果中的「查看原文」进入」，状态样式改中性（非 error）；不改左栏布局与渲染主流程；不触发任何原文补写/外部抓取｜验收:T17-5.1 静态断言：文案两要点存在、缺失分支无「错误/故障/损坏」、无 `download` 死链、`!state.paperId` 文案中性；有原文论文仍正常渲染｜回滚:保留 `renderError` 即可回退（会复现误导文案）｜边界:不改左栏三形态/会话态（r16）；不放宽布局与层级。

### T17-3.3 .source-notice 中性说明样式
- [x] T17-3.3 中性说明样式（依赖:T17-3.2）｜模块/交付:`static/css/components.css`（**修改**）｜要点:新增 `.source-notice`——中性说明样式（中性色/边框/浅底，**非** `.is-error` 红色告警），与 `.source-status.is-error` 可区分；`prefers-reduced-motion` 覆盖新增过渡；不新增 `@import url(http`、不引 CDN/字体｜验收:T17-5.1 静态断言 `.source-notice` 存在且非 `.is-error`；既有 CSS 断言仍绿；视觉项真实浏览器按 T17-5.4 标注｜回滚:移除 `.source-notice` 样式块（保留文案）｜边界:不覆盖既有语义色与左栏布局；不改 `base.css`。

## 组 4（r17）：守卫与基线同步（不弱化）

### T17-4.1 四份前端静态守卫授权清单仅新增一行
- [x] T17-4.1 同步 `_BACKEND_CHANGE_ALLOWLIST`（依赖:T17-1.1、T17-3.2）｜模块/交付:`tests/test_r13_frontend_static.py`、`tests/test_r14_frontend_static.py`、`tests/test_r15_frontend_static.py`、`tests/test_r16_frontend_static.py`（**仅各新增一行**）｜要点:在每个文件的 `_BACKEND_CHANGE_ALLOWLIST` 集合中**仅新增** `"app/meta_enrich_service.py"` 一条；不删除既有条目、不放宽、不改 `test_backend_changes_within_allowlist`/`test_backend_files_untouched`/`test_backend_paths_unmodified` 断言逻辑（guarded 前缀、porcelain 解析、assertFalse 逐字不变）；`app/ingest_service.py`、`web/handler.py` 已在清单无需新增｜验收:`python -m unittest tests.test_r13_frontend_static tests.test_r14_frontend_static tests.test_r15_frontend_static tests.test_r16_frontend_static -q` 全绿；人工造未授权后端文件时守卫仍失败（不弱化）；`git diff` 显示仅各一行新增｜回滚:删除新增一行（将导致授权清单缺项而误报）｜边界:仅新增文件名；不改断言语义与其它条目。

### T17-4.2 零改动基线文件不变核验
- [x] T17-4.2 核验 `zero_change_baseline.json` 不变（依赖:T17-4.1）｜模块/交付:无产品改动（只读核验）｜要点:因 `app/meta_service.py` 零改动，`tests/fixtures/zero_change_baseline.json` **保持不变**——核验该 JSON 文件 `git diff` 为空、`app/meta_service.py` 哈希与其中记录一致；`tests/test_pdfread_zero_change`、`tests/test_pdfread_regression` 继续通过；在变更记录登记「方案 B 无需更新基线哈希」｜验收:基线 JSON `git diff` 为空、零改动测试全绿；T17-5.1 静态断言哈希匹配｜回滚:无（本任务不产生改动）｜边界:**不修改** 基线 JSON；若未来改 `meta_service.py` 才需同步（本轮不做）。

## 组 5（r17）：测试转绿、回归与交付

### T17-5.1 tests/test_r17_frontend_static.py 静态断言转绿
- [x] T17-5.1 前端静态约束测试（依赖:T17-3.2、T17-3.3、T17-4.1、T17-4.2）｜模块/交付:`tests/test_r17_frontend_static.py`（**新增**）｜要点:沿用 r14/r15/r16 的 `_read/_exists/_read_project` 与 unittest 风格（纯文件读取、零浏览器）；断言——①`app/meta_enrich_service.py` 存在且含 `META_AI_EXTRACT_ENABLED` 常量；②`source_sidebar.js` 含「该论文未保存原文（历史批次）」「重新导入该 PDF 后可回看」两要点、缺失分支不含「错误/故障/损坏」、无 `download` 死链、`!state.paperId` 文案中性；③`source_pdf.js` 含 `HEAD`/`ApiError`/`E_NOT_FOUND`；④`meta.js` 的 `SOURCE_LABELS` 覆盖 `model/filename/homepage/auto_homepage/user`；⑤`app/meta_enrich_service.py` 在四份既有守卫的 `_BACKEND_CHANGE_ALLOWLIST` 中；⑥`app/meta_service.py` SHA-256 仍匹配 `tests/fixtures/zero_change_baseline.json`；⑦`static/index.html` 仍 1 个 `<script`、无新增持久化键｜验收:`python -m unittest tests.test_r17_frontend_static -q` 全绿；失败信息定位到文件与关键字；不依赖网络/浏览器｜回滚:删除新增文件｜边界:只新增文件；不改既有测试断言语义。

### T17-5.2 tests/test_r17_meta_enrich.py 转绿
- [x] T17-5.2 后端增强用例转绿（依赖:T17-1.2～T17-1.7、T17-2.1、T17-2.2）｜模块/交付:`tests/test_r17_meta_enrich.py`（补齐并转绿）｜要点:在 T17-0.2 骨架上补齐断言——filename 多形态；规则兜底与 `meta_service.extract_metadata` 一致；mock 合法 JSON → 来源 `model`/五字段写入；非 JSON/超时/4xx/401/离线/未启用五类降级且离线/未启用 `complete` 计数为 0；空结果 `enrich_status=ok`；懒补齐写回 `meta.json` 且 `ai_attempted=true`、二次查询 `complete` 计数 0；`ai_attempted` 防重复；并发单篇只补一次（inflight 锁）；来源优先级；用户手工值不被覆盖；filename 与首页冲突登记 `conflicts`；`META_AI_EXTRACT_ENABLED=False` 回退且零外发；仅写 `meta.json`、PDF/素材/`data/` 未变；临时数据目录与 mock，不写真实 `data/`｜验收:`python -m unittest tests.test_r17_meta_enrich -q` 全绿；零真实网络；不改既有测试文件｜回滚:删除/回退新模块｜边界:只新增/转绿本文件；不以 mock 冒充真实模型结果（真实项归 T17-5.4）。

### T17-5.3 全量回归与只增不改复核
- [x] T17-5.3 全量回归（依赖:T17-5.1、T17-5.2 及组 1～组 4 全部落地）｜模块/交付:无改动（只读执行与记录）｜要点:①`python -m py_compile` 全仓通过；②`python -m unittest discover -s tests -t . -q`：基线 **555** + r17 新增（`test_r17_meta_enrich`、`test_r17_frontend_static`、`test_api_contract` 仅追加方法）**零失败**，失败逐项归因、禁止改断言「修绿」；③`node --test tests_js`：基线 **75** 零失败；④`python -m unittest tests.test_zero_deps -q` 通过；⑤`git diff --stat` 核对既有测试仅组 4 四行新增 + `test_api_contract` 仅追加，其余既有测试零改动；⑥记录 Python/前端新增用例数与总数变化｜验收:两套全绿、555/75 只增不减；零依赖扫描通过；无「改断言使测试通过」痕迹；新增计数写入交付记录｜回滚:关 `META_AI_EXTRACT_ENABLED` 后重跑仍零失败｜边界:不用改产品语义迁就测试；不做 Git 提交。

### T17-5.4 VR-33～VR-40 逐条核验与「未验证」标注
- [x] T17-5.4 判据核验（依赖:T17-5.1、T17-5.2、T17-5.3）｜模块/交付:无改动（核验清单与交付记录）｜要点:逐条给「证据来源+结论」——**自动化/mock 项**：VR-33（T17-1.2/1.3 + T17-5.2）、VR-34（T17-1.4/1.5/1.6 + T17-5.2）、VR-35（T17-1.7 + T17-5.2）、VR-36（T17-1.5/1.6/2.3 + T17-5.2）、VR-37（T17-1.2/1.6 + T17-5.2）、VR-38（T17-2.4/4.1/4.2 + T17-5.1）；**真实模型项**（当前 `enabled=false`、无凭据）：真实抽取效果/真实模型连通性 → 必须标「**未验证（真实模型：当前环境未配置可用模型且离线）**」，禁止以 mock 冒充；**真实浏览器项**：历史批次左栏显示友好提示、有原文论文正常渲染 → 标「**未验证（真实浏览器：本轮未执行浏览器交互）**」，以 T17-5.1 静态断言覆盖文案要点但不冒充实机；VR-39 按上述双证据；VR-40 为标注纪律本身，结论行须逐项列「自动化/mock/真实模型/真实浏览器」证据类型｜验收:VR-33～VR-40 全部有结论行、无空白；未实测项如实「未验证（原因）」；禁止伪造通过｜回滚:无（只读核验）｜边界:不改产品代码；不联网；结论汇总进 T17-5.6。

### T17-5.5 回退核对（6 类）与不动面终核
- [x] T17-5.5 回退与不动面终核（依赖:T17-5.3）｜模块/交付:无改动（只读核对）｜要点:①**开关回退**：`META_AI_EXTRACT_ENABLED=False` 时增强整体停用——回到既有仅首页正则口径、filename 解析与模型抽取均不执行、**零外发**；`ensure_batch_enriched` 不写 `ai_attempted`；核验其与 `config_service.model_config_internal().enabled` 的**双因子门控**不被绕过；②**6 类回退核对**逐项——未启用/未配置/离线/last_test 未通过 → 兜底零外发 `skipped`；401/403、其它 4xx/5xx、超时、非 JSON → 兜底 `failed`；返回空结果 → 兜底 `ok`；单篇补齐写入失败 → 保留原 `meta.json`、下次重试；③**不动面终核**：`app/meta_service.py` 零改动、`tests/fixtures/zero_change_baseline.json` 不变；`core/pdfread|retrieval|translation|anchor`、Agent 五路/终止原因/trace/`trigger_source` 零改动；`data/`、PDF 素材与用户原始文件零修改，唯一新增业务写入为 `meta.json`；不新增端点、不新增持久化键；④**明确不提交**：本轮不做 Git 提交与推送，不改 `data/` 素材与凭据｜验收:开关关闭行为与既有规则一致且零外发（mock 计数 0 证据）；6 类回退逐项有结论；不动面 `git status`/哈希零差异；无新增端点/持久化键｜回滚:按本任务列出的回退路径逐项执行｜边界:只读核对；不改产品代码。

### T17-5.6 交付说明与不提交声明
- [x] T17-5.6 交付收尾（依赖:T17-5.4、T17-5.5）｜模块/交付:无改动（文档化）｜要点:按既有偏好（页面结构、状态保存方式、文件清单、测试证据、限制）精简汇报——①**改动面文件清单**：新增 `app/meta_enrich_service.py` + 2 个测试；修改 `app/ingest_service.py`/`web/handler.py`/`static/js/{source_pdf,source_sidebar,views/meta}.js`/`static/css/components.css`；守卫各加一行（4 文件）；②**测试证据**：Python 555+ 与前端 75+ 实测数字、r17 新增用例计数；③**VR-33～VR-40 结论表与「未验证」项汇总**（真实模型/真实浏览器，原因+复核方式）；④**已知限制**：真实模型效果未实测、真实浏览器交互未执行、暂不提供「重新识别」按钮（b）、不扩展元数据字段（e）、左栏不加「重新导入」跳转（g）；⑤**回退方式**：`META_AI_EXTRACT_ENABLED=False` 即回既有规则、零外发；⑥**需用户拍板项落点**（§11 a～g 见下）；⑦**明确声明**「本轮未做 Git 提交与推送、未自动联网、未修改 `data/` 素材与凭据、未恢复历史批次原文、`meta_service.py` 零改动、未改解析/检索/翻译/锚点语义、未改 Agent 五路与 trace/`trigger_source`」｜验收:交付说明与实测一致、不出现「全部通过」与记录不符；未验证项如实标注；不提交声明明确｜边界:仅文档化；不产生产品代码变更。

---

**r17 任务统计**：共 **6 个任务组、24 项任务**（组 0：T17-0.1～T17-0.2 共 2 项；组 1：T17-1.1～T17-1.7 共 7 项；组 2：T17-2.1～T17-2.4 共 4 项；组 3：T17-3.1～T17-3.3 共 3 项；组 4：T17-4.1～T17-4.2 共 2 项；组 5：T17-5.1～T17-5.6 共 6 项）。

**依赖链与执行顺序**：组 0（T17-0.1 基线只读 → T17-0.2 后端测试先行红基线）→ 组 1（T17-1.1 骨架/门控 → T17-1.2/1.3/1.4 可并行 → T17-1.5 → T17-1.6 → T17-1.7）→ 组 2（T17-2.1/T17-2.2 依赖 T17-1.6/1.7；T17-2.3 依赖 T17-2.2/1.5；T17-2.4 依赖 T17-1.1）→ 组 3（T17-3.1 → T17-3.2 → T17-3.3；与组 1/组 2 分属不同文件，可并行）→ 组 4（T17-4.1 依赖 T17-1.1 与 T17-3.2 落地；T17-4.2 依赖 T17-4.1）→ 组 5（T17-5.1/T17-5.2 → T17-5.3 → T17-5.4 → T17-5.5 → T17-5.6）。同文件内必须串行。

**开关落点（唯一，代码级常量，不进 `service.json`/设置页/持久化）**：`META_AI_EXTRACT_ENABLED`（`app/meta_enrich_service.py`，默认 `True`）→ 定义于 T17-1.1；用于 T17-1.6（门控判定）、T17-1.7（懒补齐门控与不写 `ai_attempted`）、T17-5.2（回退断言）、T17-5.5（关闭后零外发终核）。关闭效果：回到既有仅首页正则口径，filename 解析与模型抽取均不执行，模型外发计数为 0。

**需用户拍板项汇总（对应 spec §11 a～g，h 已确认口径）**：**a 外发切分**——开头 2000 + 结尾 1000、整体受 3000 截断（T17-1.2），仍需确认结尾是否含致谢/参考文献前部；**b 补齐生命周期**——查询期懒补齐 + 永久缓存 + `ai_attempted` 防重，本轮**不提供**「重新识别」按钮（T17-1.7、T17-5.6 已知限制）；**c 回退门控形态**——代码级常量 `META_AI_EXTRACT_ENABLED`（默认 true）+ 运行时 `enabled`，不进配置页（T17-1.1、T17-5.5），需确认是否要环境变量覆盖；**d 文件名与首页冲突**——一律登记 `conflicts` 并列展示、不自动择优（T17-1.5），需确认是否接受；**e 字段是否扩展**——本轮只填 title/authors/year/venue/doi 五字段（T17-1.5、T17-1.6、T17-5.6），扩展留待后续；**f 补齐触发时机**——进入「元数据查询」即自动懒补齐（T17-1.7、T17-2.2），需确认对比显式按钮；**g 左栏提示措辞与入口**——中性文案「该论文未保存原文（历史批次），重新导入该 PDF 后可回看」，**不加**「重新导入」跳转、保留「重试」（T17-3.2、T17-3.3），需确认最终文案；**h 未实测标注格式**——逐项列「自动化/mock/真实模型/真实浏览器」，未执行写「未验证（原因）」（T17-5.4、T17-5.6，已确认）。

**关键红线落点**：方案 B 与 `meta_service.py` 零改动 → T17-1.1、T17-2.4、T17-4.2、T17-5.5；模型开头/结尾抽取与外发最小化（≤3000、不含 file_name/路径/凭据/整篇）→ T17-1.2、T17-1.6、T17-5.2；五类降级与离线/未启用零外发 → T17-1.4、T17-1.5、T17-1.6、T17-5.2；历史批次懒补齐/缓存/并发单篇只补一次/失败隔离 → T17-1.7、T17-5.2；来源优先级与用户手工值不被覆盖/冲突登记 → T17-1.5、T17-2.3；左栏 404 中性提示、无故障措辞、无下载死链 → T17-3.1、T17-3.2、T17-3.3、T17-5.1；守卫仅新增一行且断言语义不变、基线不变 → T17-4.1、T17-4.2、T17-5.1；真实模型/真实浏览器「未验证（原因）」、不以 mock 冒充 → T17-5.4、T17-5.6；`data/` 与 PDF 素材只读、不提交 Git → T17-5.5、T17-5.6；555 Python / 75 前端回归与只增不改 → T17-5.3。

**任务全部落地后由实现代理执行编码，本文件不包含任何代码实现。**