# 一、需求与存量功能关系分析

## 1.0 分析基线与探测依据

本设计的存量基线经实际探测确认，结论如下：

| 探测项 | 结果 | 判定依据 |
| --- | --- | --- |
| 项目根目录文件清单 | 仅存在 `.codeartsdoer/` 目录 | 根目录枚举，无 `server.py`、无 `static/`、无 `data/` |
| Python 源文件数量 | 0 | 全量 `.py` 文件检索为空 |
| 前端资源文件数量 | 0 | 全量 `.html` / `.css` / `.js` 文件检索为空 |
| 依赖清单文件 | 0 | 无 `requirements.txt` / `pyproject.toml` / `package.json`（未来亦禁止新增） |
| 已生成规格 | `spec.md`（1146 行） | `.codeartsdoer/specs/paper_reading_helper/spec.md` |

因此**项目内业务代码存量为零**，本设计属于全新增量设计，不存在对既有函数进行改造或复用的情况。但"零代码"不等于"零存量能力"：Python 3.9+ 标准库与浏览器原生 API 构成可复用的运行时能力底座，其接口契约与限制直接决定了架构可行性。本章据此将分析分为两层：**项目内存量**（无）与**运行时存量**（决定设计边界）。

## 1.1 需求功能与存量功能对比

### 1.1.1 已实现功能

**（A）项目内存量功能**

经探测，`.codeartsdoer/specs/paper_reading_helper/spec.md` 第 5 章 6 项核心能力在项目内均无对应实现，故本表为空集：

| 需求功能 | 存量功能 | 代码位置 | 匹配度 |
| --- | --- | --- | --- |
| —（论文入库与解析、概念问答、速读卡、对比表、元数据查询、工作区管理） | 无 | 项目根目录无任何源文件 | 0% |

**（B）运行时存量能力（非项目代码，但为设计强依赖）**

下列能力由运行环境提供，设计上视为"已具备、可直接复用"，匹配度以"需求诉求 vs 运行时契约"判定：

| 需求功能 | 存量能力 | 代码位置 | 匹配度 |
| --- | --- | --- | --- |
| 单进程同源托管页面与接口（spec 4.6.5） | `http.server.ThreadingHTTPServer` + `BaseHTTPRequestHandler` | CPython 标准库 `http/server.py` | 100% |
| 回环地址绑定与端口探活（spec 4.5.7） | `socketserver.TCPServer` 的 `server_bind`、`socket.bind` 抛 `OSError(EADDRINUSE)` | CPython `socketserver.py`、`socket.py` | 100% |
| 原文压缩流解码（PDF 主流 `FlateDecode`） | `zlib.decompressobj`（流式解压，可限长） | CPython `zlib` | 75%（仅 Flate；LZW/ASCII85 需自实现，见 1.1.2） |
| 结构化数据序列化与落盘（spec 6.7.6） | `json` + `os.replace`（Windows/POSIX 均为原子替换） + `os.fsync` | CPython `json`、`os` | 100% |
| 日志与按大小轮转（spec 4.4.9） | `logging` + `logging.handlers.RotatingFileHandler` | CPython `logging/handlers.py` | 100% |
| 服务端发起可选模型调用（spec 5.2.1-16） | `urllib.request` + `ssl`（超时、TLS 校验可控） | CPython `urllib/request.py` | 100% |
| 文件指纹与幂等判定（spec 5.1.1-10） | `hashlib.sha256` | CPython `hashlib` | 100% |
| 容量统计与磁盘余量（spec 5.1.1-15） | `shutil.disk_usage`、`os.walk` | CPython `shutil`、`os` | 100% |
| 备份打包为单文件（spec 6.7.14） | `zipfile`（ZIP 存储/压缩、CRC 校验） | CPython `zipfile` | 100% |
| 前端文件选择、字节读取、进度展示 | `File`/`Blob`/`FileReader`/`fetch`/`AbortController` | 浏览器原生 Web API | 100% |
| 前端本地界面偏好（spec 6.7.13） | `localStorage`（同源、5 MB 级配额） | 浏览器原生 Web API | 100% |
| 中文检索分词（spec 5.2 检索质量） | 无 —— 标准库无中文分词能力 | — | 0% |

结论：运行时底座可覆盖约 85% 的基础设施诉求，**未被覆盖的部分集中在两块**：PDF 文本抽取（无标准库 PDF 解析器）与中文检索分词（无标准库分词器）。这两块是本设计的最大技术风险点，方案见 2.1.3 与 2.6。

### 1.1.2 需要扩展的功能

项目内无存量代码，故不存在"改造既有函数"意义上的扩展项。但存在 3 项**运行时能力需在标准库之上做自研扩展**的情形，按扩展项登记，避免被误读为"直接可用"：

| 需求功能 | 存量能力 | 差异说明 | 扩展方向 |
| --- | --- | --- | --- |
| PDF 结构解析与文本抽取（spec 5.1.1-7） | `zlib` 仅提供解压；无对象解析、无页面树遍历、无字体映射 | 输入：PDF 字节流；输出需为"页 → 段落 → 文本 + 定位"；存量无任何相关契约 | 自研 `pdfread` 子包：xref/对象流解析、页面树遍历、内容流 tokenizer、CMap 解析、编码回退。**明确不支持加密、XFA、扫描件**，失败必须返回原因码（spec 5.1.1-7） |
| 中文检索与打分（spec 5.2.1-2） | 无分词；`re` 仅能做规则切分 | 需求为"概念级召回 + 可解释打分"；存量只能提供字符级操作 | 自研 `retrieval`：中文按字符 bigram + 英文按词切分，TF-IDF/BM25 变体打分 + 栏目关键词加权；用"最小命中阈值"替代语义理解（见 2.1.3.4） |
| 静态资源与接口的同源安全网关（spec 4.3.2/4.3.3） | `http.server` 默认无 Host/Origin 校验、无路径沙箱、`SimpleHTTPRequestHandler` 会跟随符号链接并列出目录 | 默认行为不满足安全约束，且默认目录列表泄露工作区结构 | 自研 `web` 层：强制 Host/Origin 白名单、规范化路径前缀校验、MIME 白名单、禁用目录列表、请求体大小硬上限 |

### 1.1.3 需要新增的功能或接口

按业务模块分组，标注输入、输出、核心逻辑与依赖（"依赖"列为跨模块耦合点，是后续任务拆分的依据）：

**M1 本地服务与安全网关**

| 功能点 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| 启动自检 | 命令行参数（端口/数据目录/日志级别） | 访问地址或失败原因码 + 退出码 | 依次校验 Python 版本 → 监听地址必须为回环 → 数据目录可建可写 → 端口占用判定（默认端口顺延、显式端口报错） | 无 |
| 静态资源托管 | GET 路径 | 文件字节 + 强类型 MIME | 路径规范化后必须落在 `static/` 前缀内；白名单扩展名；禁用目录列表 | M1 路径校验 |
| 同源校验 | Host 头、Origin 头、Sec-Fetch-Site | 放行或 `E_ORIGIN_REJECTED` | Host 必须命中 `127.0.0.1:<port>`/`localhost:<port>`；写操作要求 Origin 同源或缺失但带自定义头 | 无 |
| 健康与版本 | 无 | 版本、启动时间、监听地址、数据目录、数据规模、日志级别 | 只读快照，供前端判定连通性（spec 5.6.1-15） | M3 容量统计 |
| 日志与诊断 | 事件 | 控制台/轮转文件；诊断包 | 请求摘要（时间/接口/结果码/耗时）、错误堆栈；**禁止**记录正文与凭证 | 无 |
| 关停收尾 | SIGINT/SIGTERM | 干净退出 | 停止接收新请求 → 等待写入队列排空（上限 5s）→ 关闭日志 → 释放端口 | M3 写队列 |

**M2 PDF 解析（`pdfread`）**

| 功能点 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| 容器与格式校验 | 文件字节、声明文件名/大小 | 通过或 `E_FILE_TYPE`/`E_FILE_SIZE` | 校验 `%PDF-` 魔数 + 尾部 `%%EOF`；不由扩展名单独决定 | 无 |
| 加密与异常探测 | PDF 字节 | `E_PARSE_UNSUPPORTED` | 检测 `/Encrypt`、`/XFA`、结构损坏，禁止静默返回空 | 无 |
| 页数与页面树 | PDF 对象 | 页数 1–300 | 遍历 `/Root`→`/Pages`→`/Kids`，处理嵌套与 `/Count` 不一致 | 对象层 |
| 文本层判定 | 页面内容流 | 布尔 + 可打印字符占比 | 抽取样本页文本，可打印字符占比低于阈值即判"扫描件" | 内容流层 |
| 文本抽取 | 内容流 + 字体资源 | 行序列（含 x/y 坐标） | 处理 `Tj`/`TJ`/`'`/`"`、`Td`/`TD`/`Tm`/`T*`；按 ToUnicode CMap 映射，缺失时按编码表回退 | 字体层 |
| 段落切分 | 行序列 | 段落（page、index、text） | 依据行间距突变、首行缩进、字号变化、句末标点聚合；段落上限 2000 字 | 无 |
| 结构自检 | 段落集合 | `anchor_ready=true/false` | 校验页序连续、段号连续、每页至少 1 段，通过后方可"可提问"（spec 5.1.1-8） | M3 落盘 |

**M3 工作区存储（`store`）**

| 功能点 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| 工作区初始化 | 数据目录路径 | 目录骨架 + `workspace.json` | 幂等创建；校验可写；写入格式版本 | 无 |
| 原子写 | 相对路径 + 对象 | 成功或 `E_WRITE_FAILED` | 同目录写 `.tmp` → `fsync` → `os.replace`；失败清理临时文件 | 无 |
| 读修复 | 相对路径 | 对象 或 隔离标记 | JSON 解析失败时不覆盖原文件，移入 `quarantine/` 并返回可读部分（spec 5.5.3-7） | 无 |
| 容量治理 | 无 | 已用/上限/剩余、按批次明细 | 遍历统计 + 缓存（TTL 30s）；80% 预警、95% 阻断入库；磁盘余量前置校验 | 无 |
| 单写者队列 | 写任务 | 有序执行结果 | 全部解析/生成/删除走同一队列，串行执行（spec 4.1.14） | 无 |
| 备份导出 | 目标路径 | ZIP 单文件 | 收集元信息/批次/卡片/表格/记录，排除 PDF 原文与凭证 | M3 读 |
| 备份导入 | ZIP 字节 | 导入结果或整体拒绝 | 版本校验 → 内容校验 → 解压到暂存区 → 原子切换 → 失败回滚 | 无 |
| 中断恢复 | 启动时刻 | 中断清单 | `progress.json` 中状态为"解析中"的记录一律置"已中断"并清理中间产物 | 无 |

**M4 检索与问答（`retrieval` / `qa`）**

| 功能点 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| 问题规约与拒答判定 | 问题文本 ≤500 字 | 规约后词项 + 意图标记 | 识别"写/续写/翻译全文/润色"类请求 → `E_OUT_OF_SCOPE`（spec 5.2.1-9） | 无 |
| 段落召回与打分 | 词项 + 提问域 | 候选段落 + 分数 | bigram/词项 IDF 加权、位置加权（标题/摘要/结论）、栏目关键词加权、近邻扩展 | M4 索引 |
| 摘录截取 | 命中段落 | 摘录 ≤200 字 | 以命中词为中心取窗口，句界对齐；**逐字取自原文** | 无 |
| 引用校验 | 引用定位 | 已校验/剔除 | 回查段落索引，校验 page/para 存在且摘录为原文子串 | M2 索引 |
| 超域判定 | 最高分 + 覆盖度 | `hit` / `out_of_scope` | 分数低于阈值或命中论文数为 0 → 声明无依据并回传检索范围 | 无 |
| 多篇分流 | 命中集合 | 按论文分组结果 | 未指定论文时按论文分组，指定时只保留目标论文 | 无 |
| 记录写入 | 问答结果 | `QARecord` | 问题、提问域、引用列表、范围判定、模式、时间 | M3 写队列 |
| 模式编排 | 模式 + 离线开关 | 最终回答 | 检索摘录模式本地完成；辅助理解模式先本地召回再外发 ≤3000 字，失败降级 | M9 |

**M5 速读卡（`card`）**

| 功能点 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| 栏目依据检索 | 论文 + 栏目 | 每栏目 1–10 条依据 | 栏目关键词/章节标题定位（规则见 2.1.3.4），按分数取前 N，同一段落不得跨栏目重复 | M4 |
| 缺失判定 | 栏目依据 | "论文未明确说明" | 无依据或分数低于阈值即标注缺失，**禁止跨栏目填充**（spec 5.3.1-9） | 无 |
| 出处裁剪 | 依据 | 条目 + 引用定位 | 单条 ≤300 字、摘录 ≤200 字、每条至少 1 个定位 | M4 校验 |
| 版本管理 | 新旧卡片 | 有效卡 + 历史版本 | 同论文有效卡 ≤1；版本号递增；历史保留 ≤5（spec 6.2.13） | M3 |
| 失效联动 | 论文移除/重解析/替换 | 卡片状态置"批次失效" | 依据 `paper_version` 比对；失效卡禁止作为引用来源 | M3 |

**M6 对比表（`compare`）**

| 功能点 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| 参与与维度校验 | 论文集合 2–5 + 四维度 | 通过或错误码 | 校验数量、同批次、均为"可提问"、无重复 | M1 校验 |
| 逐篇逐维提取 | 论文 × 维度 | 单元格候选 | **串行**遍历，避免错位（spec 5.4.1-6） | M4 |
| 矩阵组装 | 单元格候选 | 4×N 矩阵 | 列 = 论文，行 = 方法/数据集/指标/结论 | 无 |
| 口径差异检测 | 各列指标表述 | 备注 ≤500 字 | 检测单位、报告方式、数据集规模口径不一致并提示（spec 5.4.1-8） | 无 |
| 持久化与失效 | 表格 | `ComparisonTable` | 参与论文版本任一变化 → "批次失效" | M3 |

**M7 元数据（`metadata`）**

| 功能点 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| 自动识别 | 首页文本 + 文件属性 | 标题/作者/年份/出版物 | 首页版式启发式 + `re` 规则；年份限 1900–当前；不识别即"未识别" | M2 |
| 冲突检测 | 多来源值 | 冲突列表 + "待用户确认" | 首页值与文件属性值不一致时并列展示，不自动择优（spec 5.5.1-12） | 无 |
| 用户补充 | 字段 + 值 | 更新结果 | 校验格式（年份四位、长度上限）；来源标"用户补充"；最高优先级 | M3 |
| 筛选查询 | 批次 + 条件 | 元数据清单 | 批内内存筛选：论文标识/标题关键词/作者/年份/出版物；状态随附 | M3 |
| 变更留痕 | 变更前后值 | 变更记录 | 记录前后值、时间、来源 | M3 |

**M8 前端界面（`static`）**

| 功能点 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| 服务连通性引导 | 启动探测 | 正常界面或启动指引 | `fetch /api/v1/health` 失败即展示"本地服务未启动"文案，不缓存业务数据 | M1 |
| 文件初筛与上传 | `FileList` | 合格文件 + 拒绝清单 | 数量 1–5、扩展名/魔数、大小 ≤50 MB；`fetch` 上传并显示进度 | 无 |
| 解析进度轮询 | 批次/论文 | 进度条与耗时 | 轮询任务状态（1s 起、退避至 3s），页面重开继续轮询 | M1 |
| 问答交互 | 问题 + 论文范围 | 回答 + 出处 + 模式标识 | 渲染前全部转义；出处可点击回查原文 | M4 |
| 卡片/表格渲染 | 结构化结果 | 五栏目卡 / 4×N 表 | 缺失栏目固定标注；单元格出处可展开 | M5/M6 |
| 工作区管理 | 无 | 容量条、批次明细、清理/备份入口 | 危险操作二次确认（原生 `confirm` 自实现弹层） | M3 |
| 界面偏好 | 当前批次/排序/展开态 | `localStorage` | 合计 ≤1 MB；读取失败回退默认值不报错 | 无 |

**M9 可选模型访问（`llm`）**

| 功能点 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| 配置管理 | 地址 + 凭证 | 掩码展示 + 启用状态 | 凭证仅存本机配置文件；接口只返回 `has_credential`/掩码串，永不回显原文 | M3 |
| 测试连接 | 配置 | 连通结果 + 时间 | 由服务端发起，超时 5s，仅保留最近 1 条结果 | 无 |
| 外发边界 | 问题 + 命中片段 | 请求体 | 累计 ≤3000 字；**禁止**外发文件名、路径、整篇文本、其他论文内容 | 无 |
| 降级 | 调用失败/未授权/离线开关开启 | 检索摘录结果 | 不重试，标记 `degraded=true`，前端提示已降级 | M4 |

**M10 跨语言概念问答（`lang` / `lexicon` / `crosslingual`）· 增量（spec 5.2A、6.11）**

> 本节为增量登记，章节编号与 M1–M9 并列，不改变上文任何结论。完整方案见 2.7。

| 功能点 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| 提问主语言判定 | 问题文本 ≤500 字 | `zh`/`en`/`mixed`/`undetermined` + `answer_lang` | 仅按问题自身字符占比判定；混合且占比差 ≤10% 按中文；显式"用英文回答"覆盖框架文本语言 | 无 |
| 论文主语言与段落语言标注 | 段落集合 | `Paper.language`（`zh`/`en`/`mixed`/`other`）、`Paragraph.lang` | 全篇抽样判定论文主语言；段落级按字符占比标注，供"原文语言"展示与命中方式判定 | M2 |
| 术语表（三类来源） | 内置常量 + 用户词条 + 论文内对照 | 双向映射（zh→en[]、en→zh[]） | 内置与用户词条全局生效、论文内对照仅对来源论文生效；用户词条优先于内置 | M3 |
| 论文内双语对照抽取 | 段落（标题/摘要/关键词/题注/括注） | `bilingual.json`（术语对 ≤200、平行句对 ≤50） | 5 类来源按优先级抽取并与 `page/para` 绑定；失败不阻断入库 | M2、M3 |
| 语言无关锚点 | 问题与段落文本 | 数字/百分比/指标名/模型名/缩写/DOI 词项 | 原样保留、不做词干化与跨语言映射，天然语言无关 | M4 |
| 检索扩展与打分融合 | 问题词项 + 桥接词项 + 段落 | 候选段落 + 分数 + 命中方式 | 同语言通道保持既有打分；桥接通道仅作用于异语言段落，按来源置信度折减；扩展词项 ≤32 | M4 |
| 命中方式与桥接来源判定 | 命中词项来源 | `same_lang`/`lexicon`/`paper_parallel`/`online_enhance` + `bridge_source` | 按固定顺序取"该段落最高贡献词项"的来源；无通过引用校验的摘录则整体判未命中 | M4、2.1.3.6 |
| 回答组装（框架文本 / 摘录分离） | 提问语言 + 命中结果 | 分组的框架文本 + 原文摘录 | 框架文本用提问语言（模板成对维护，禁止运行时翻译）；摘录逐字保留原文语言 | 无 |
| 能力声明与降级 | 离线开关 + 模型启用 + 增强开关 + 词表规模 | `offline_limited`/`online_enhanced` + 语言能力声明 | 能力由配置派生（不落盘）；增强失败只降级本次回答，不阻断问答 | M9 |
| 在线跨语言查询增强 | 问题 + 必要术语 | 扩展检索词（仅用于检索） | 四条件门控、外发 ≤3000 字、8 秒硬超时、严格 JSON 解析、产物禁止进入正文与摘录 | M9 |
| 跨语言留痕 | 问答结果 + 词表快照 | `QARecord` 增量字段 + `lexicon_change` | 记录提问主语言、论文语言、命中方式、桥接来源、是否降级、外发字数；不记译文正文 | M3 |
| 术语表维护接口与视图 | 词条增删改查 | 词条、统计、版本 | 上限各 2000 条、冲突以用户词条优先、变更即时生效且不回溯历史 | M8 |
| 跨语言标注集评测 | 人工标注集（≥130 题） | top-1 命中率、引用有效性与声明覆盖率 | 纯标准库脚本执行，离线/在线两种口径分别出报告 | 无 |

## 1.2 存量功能详细分析

本节不解读项目代码（无代码），而是逐项确认**将被复用的运行时契约**，因为它们的隐式行为是设计约束的来源，误用会直接违反 spec 4.2 / 4.3 / 4.6。

### 1.2.1 `http.server` 的可复用契约与约束

| 契约项 | 事实 | 对本设计的约束 |
| --- | --- | --- |
| 请求处理模型 | `BaseHTTPRequestHandler` 默认 `protocol_version="HTTP/1.0"`，响应后断开；改为 `HTTP/1.1` 必须精确发送 `Content-Length` 或 `Connection: close` | 统一由响应封装层写入 `Content-Length`；大文件用 `Content-Length` + 分块写出，避免 1.1 长连接挂死 |
| 并发模型 | `ThreadingHTTPServer` 每连接一线程，`daemon_threads=True` 时退出不等待 | 线程仅做解析与排队，**写盘必须在单写者队列**；关停需先 `shutdown()` 再 `server_close()` |
| 默认行为风险 | `SimpleHTTPRequestHandler` 支持目录列表、跟随符号链接、按扩展名猜 MIME | 不复用 `SimpleHTTPRequestHandler`，自实现 `do_GET` 静态分发（见 1.1.2） |
| `rfile`/`wfile` | 均为缓冲文件对象；读取必须按 `Content-Length` 限额读，否则可被超大请求拖死 | 请求体硬上限（默认 64 MB，留出 5×50 MB 之外的余量按单请求 52 MB 设计），超限立即 `413` 并断开 |
| `log_message` | 默认写 stderr 且含请求行 | 重写为结构化日志，去除查询串中的敏感参数 |
| 错误契约 | `send_error` 返回 HTML | 统一改为 JSON 错误体，避免前端解析分叉 |

### 1.2.2 文件系统与原子写契约

| 契约项 | 事实 | 对本设计的约束 |
| --- | --- | --- |
| `os.replace` | 同卷内原子替换；跨卷抛 `OSError` | 临时文件必须与目标同目录（`*.tmp` 同级），禁止用系统临时目录 |
| Windows 文件占用 | 目标文件被其他进程打开时 `replace` 抛 `PermissionError` | 捕获后转 `E_WRITE_FAILED` 并保留可重试入口（spec 4.2.10），不做无限重试 |
| `fsync` 成本 | 单次 `fsync` 在机械盘可达数十毫秒 | 只对"提交点"文件（`batch.json`、卡片、表格）`fsync`；大批量段落文件按文件级 `fsync` 一次 |
| 路径长度 | Windows 默认 260 字符上限 | 数据目录路径限制 ≤260，批次与论文子目录名使用短 ID（`b_<timestamp>_<rand4>`、`P1`），禁止用主题名做目录名 |
| 目录遍历性能 | 万级小文件枚举在 Windows 上明显变慢 | 单篇论文的段落聚合为 1–3 个文件，禁止"一页一文件"（否则 5×300=1500 文件） |

### 1.2.3 `zlib` 与 PDF 数据流契约

| 契约项 | 事实 | 对本设计的约束 |
| --- | --- | --- |
| `zlib.decompress` | 一次性解压，超大流会撑爆内存 | 使用 `decompressobj(max_length)` 分块解压，单流输出上限 32 MB，超出判 `E_PARSE_FAILED` |
| Flate 头 | PDF 常见裸 deflate 与带 zlib 头两种 | 先试 zlib 头，失败回退 `-15`（raw deflate）；仍失败容忍尾字节残缺 |
| 其他滤镜 | 仅 `FlateDecode` 可解；`LZWDecode`/`ASCII85Decode`/`RunLengthDecode`/`DCTDecode` | `ASCII85`、`RunLength`、`LZW` 需自实现（逻辑简单，约 60–120 行）；`DCTDecode` 为图像，直接跳过（image XObject 不参与文本） |
| 解压炸弹 | 恶意/异常 PDF 可声明极小压缩比 | 解压输出按"页 × 32 MB × 累计 512 MB"双重上限熔断 |

### 1.2.4 字体与编码契约（解析质量的决定因素）

| 契约项 | 事实 | 对本设计的约束 |
| --- | --- | --- |
| 文本可读性来源 | 电子版 PDF 文本依赖字体 `ToUnicode` CMap；学术排版（LaTeX/Word 导出）多数带 CMap | 有 `ToUnicode` 时直接映射；无 CMap 时对 SimpleFont 用 `WinAnsiEncoding`/`Differences` 回退 |
| CID 字体 | `Identity-H` + CID 字体（中文论文常见）若无 `ToUnicode` 则无法映射 | 用"乱码率"判定：抽取文本中 U+FFFD/私用区/不可打印字符占比 >30% 判 `E_NO_TEXT_LAYER` 变体（原因码 `TEXT_UNREADABLE`），**禁止**输出乱码当正文 |
| 连字与断词 | LaTeX 常见 `ﬁ`/`ﬂ` 连字、行尾断词 `exam-`\n`ple` | 归一化表处理连字；行尾 `-` 且下一行小写开头时合并 |
| 中文换行 | 中文无空格，行末换行不等于段落结束 | 段落聚合规则区分 CJK 句末标点（`。！？；`）与英文（`. ! ?`） |

### 1.2.5 浏览器原生能力契约

| 契约项 | 事实 | 对本设计的约束 |
| --- | --- | --- |
| `fetch` 上传 | 可携带 `FormData` 或 `Blob`；无内置上传进度 | 用 `XMLHttpRequest.upload.onprogress` 获取进度（原生 API，非库），或用 `ReadableStream` 分片计数 |
| `localStorage` | 同源隔离，配额 5 MB 级，同步阻塞 | 仅存界面偏好，写入前做 1 MB 总量校验；`try/catch` 包裹（隐私模式下可能抛错） |
| 原生 ES Module | 现代浏览器原生支持 `<script type="module">`，无需打包 | 前端按模块拆分文件，用 `import` 组织；不使用任何构建工具 |
| 文本安全 | PDF 抽取文本可能含 `<script>` 等 | 一律 `textContent` 赋值或显式 `escapeHtml`，**禁止**拼接 `innerHTML` |

### 1.2.6 存量约束对设计的三个硬性落地结论

1. **必须自研 PDF 文本抽取**，且必须把"能力不足"显式化为原因码，而不是返回空字符串 —— 这直接决定 `E_NO_TEXT_LAYER` / `E_PARSE_UNSUPPORTED` / `TEXT_UNREADABLE` 三个错误码需要在解析流水线最早期产生。
2. **必须自研中文检索**，用 bigram + 关键词加权 + 阈值，把"语义理解"替换为"可解释的词汇匹配 + 栏目结构先验"，并用"最低命中阈值"保证 spec 4.2.4（超域 100% 声明无依据）。
3. **必须自建 Web 层**，不能复用 `SimpleHTTPRequestHandler` 的默认安全行为，否则同时违反 spec 4.3.2 与 4.3.3。
# 二、增量设计方案

## 2.1 实现模型

### 2.1.1 上下文视图

系统由**单一 Python 进程**提供服务（同源、同端口），进程内不引入任何外部中间件；浏览器仅在回环链路上发起请求；唯一可能的外发方向是用户显式启用的模型服务，且受离线开关硬门控。

```plantuml
@startuml
skinparam componentStyle rectangle
skinparam shadowing false

node "本机（127.0.0.1）" {
  component "浏览器运行时\n原生 HTML/CSS/JS" as B
  component "本地服务进程\npython server.py\nThreadingHTTPServer :8765" as S
  component "工作区数据目录\ndata/" as D
  component "日志文件\ndata/logs/" as L
}

cloud "（可选）模型推理服务" as LM

actor "研究者 / 学生" as U

U --> B : 键鼠操作\n（不经过网络）
B --> S : HTTP/1.1 同源请求\n静态资源 + /api/v1/*\n回环链路，秒级
S --> B : JSON 结构化结果 / 静态字节\n统一错误码
S --> D : 文件级读写\n临时文件 + 原子替换
S --> L : logging + 轮转\n≤50 MB
B ..> D : 仅经 File API 读取用户选中字节\n不直接写数据目录
S ..> LM : 仅辅助理解模式\n问题+命中片段 ≤3000 字
LM ..> S : 归纳性表述

note right of S
监听地址固定 127.0.0.1
Host / Origin 强校验
单写者队列串行落盘
end note
@enduml
```

| 边界 | 协议 | 频率 | 约束依据 |
| --- | --- | --- | --- |
| 浏览器 → 本地服务（静态） | HTTP/1.1 GET | 首屏 6–10 次，之后偶发 | spec 4.1.3/4.1.4：总 ≤10 MB，单次 ≤200 ms |
| 浏览器 → 本地服务（接口） | HTTP/1.1 JSON | 交互期 0.2–1 次/秒（含进度轮询） | spec 4.1.8：问答 ≤3 s |
| 本地服务 → 数据目录 | 文件 API | 解析期高频，其余低频 | spec 4.2.9：临时文件 + 原子替换 |
| 本地服务 → 模型服务 | HTTPS | 仅用户显式触发，≤1 次/问答 | spec 5.2.1-16：外发 ≤3000 字 |
| 浏览器 → 数据目录 | 无直接通道 | — | spec 1.5.4-1：浏览器不得直接读写数据目录 |

### 2.1.2 服务/组件总体架构

采用**四层 + 两通道**结构：HTTP 线程只做"校验 + 分发 + 排队"，所有状态变更由单写者串行执行；解析与检索为纯计算模块，不感知 HTTP。

```plantuml
@startuml
skinparam componentStyle rectangle
skinparam shadowing false

package "接入层 web/" {
  [handler.py\n路由·Host/Origin·请求体限额] as H
  [static_server.py\n路径沙箱·MIME 白名单] as SS
  [response.py\n统一响应包·错误映射] as RS
  [server.py\n启动自检·端口探活·关停] as SRV
}

package "应用服务层 app/" {
  [batch_service.py\n批次生命周期] as BS
  [ingest_service.py\n入库编排·进度] as IS
  [qa_service.py\n问答编排·模式分派] as QS
  [card_service.py\n速读卡编排] as CS
  [compare_service.py\n对比表编排] as CPS
  [meta_service.py\n元数据查询/更正] as MS
  [workspace_service.py\n容量·清理·备份] as WS
  [config_service.py\n运行配置·离线·模型配置] as CFS
}

package "领域能力层 core/" {
  [pdfread/\n结构解析·文本抽取·段落切分] as PDF
  [retrieval/\n分词·索引·打分·摘录] as RET
  [anchor.py\n引用定位校验·回查] as ANC
  [columns.py\n五栏目/四维度关键词规则] as COL
  [invoice.py\n幂等键·任务编号] as INV
}

package "基础设施层 infra/" {
  [store/\n原子写·读修复·配额·备份] as ST
  [writer.py\n单写者串行队列] as WR
  [logger.py\n结构化日志·轮转] as LG
  [clock.py\n时间·版本号] as CLK
  [llm_client.py\nurllib·超时·降级] as LLM
}

package "前端 static/" {
  [index.html] as IDX
  [js/ 视图与组件] as JS
  [css/ 原生样式] as CSS
}

H --> BS
H --> IS
H --> QS
H --> CS
H --> CPS
H --> MS
H --> WS
H --> CFS
H --> SS
H --> RS
SRV --> ST
SRV --> LG

IS --> PDF
IS --> ST
IS --> WR
QS --> RET
QS --> ANC
QS --> LLM
CS --> COL
CS --> RET
CPS --> COL
CPS --> RET
MS --> ST
WS --> ST
CFS --> LLM

RET --> ST
PDF --> ST
ST --> WR
WR --> LG

IDX ..> H : 同源 HTTP
JS ..> H
CSS ..> SS
RS --> JS : JSON 契约
@enduml
```

**分层职责与"禁止越层"规则**

| 层 | 职责 | 禁止 |
| --- | --- | --- |
| 接入层 `web/` | 路由、安全校验、请求体限额、JSON 编解码、错误码映射、静态托管 | 禁止包含业务判断（如"是否可提问"）、禁止直接读写数据文件 |
| 应用服务层 `app/` | 用例编排、状态迁移、事务边界、记录写入、模式分派 | 禁止拼接 HTML、禁止直接操作 socket |
| 领域能力层 `core/` | 无副作用的解析/检索/校验算法 | 禁止发起 HTTP、禁止感知请求上下文 |
| 基础设施层 `infra/` | 文件、队列、日志、外部调用 | 禁止依赖上层模块（依赖方向单向向下） |
| 前端 `static/` | 交互、渲染、字节读取、初筛 | 禁止解析 PDF 结构、禁止持有凭证、禁止维护业务数据副本 |

**进程内并发模型**

| 角色 | 实现 | 数量 | 约束 |
| --- | --- | --- | --- |
| HTTP 处理线程 | `ThreadingHTTPServer` 每连接线程 | 动态，限流 16 | 只读请求可并行；写请求入队后立即返回 `202 + task_id` |
| 单写者线程 | `queue.Queue` + 独立线程 | 1 | 解析、卡片/表格生成、备份、删除全部串行（spec 4.1.14） |
| 进度轮询 | 写线程回写 `progress.json`（节流 1 次/秒） | — | 前端 1s 起轮询，退避至 3s |
| 索引缓存 | `OrderedDict` LRU，按 `batch_id/paper_id/version` 键 | ≤6 篇 | 单篇段落索引 ≤20 MB，总缓存 ≤128 MB |
| 关停 | `server.shutdown()` → 队列排空（≤5s）→ 落盘 → 关日志 | — | 超时则放弃未开始任务并标记"已中断" |

**配置项与取值策略**

| 配置 | 来源 | 默认值 | 生效时机 | 校验 |
| --- | --- | --- | --- | --- |
| `--host` | 命令行 | `127.0.0.1` | 启动 | 必须为回环，否则拒绝启动（spec 5.6.1-3） |
| `--port` | 命令行 | `8765` | 启动 | 1024–65535；默认端口被占自动 +1 顺延（≤20 次），显式指定则报错退出 |
| `--data-dir` | 命令行 | `./data` | 启动 | ≤260 字符；可创建、可写、非系统目录 |
| `--log-level` | 命令行 | `info` | 启动 | `error/warn/info/debug` 四值 |
| 数据目录上限 | 常量 | 2 GB | 运行期 | 80% 预警、95% 阻断入库（spec 6.7.5） |
| 单批次上限 | 常量 | 300 MB | 运行期 | 超限阻断该批次后续写入 |
| 单文件/页数 | 常量 | 50 MB / 300 页 | 运行期 | 超限标"不支持" |
| 检索阈值 | 常量（可调） | 相对分数 0.28 | 运行期 | 低于阈值即判超域 |
| 模型超时 | 常量 | 连接 3 s / 总 15 s | 运行期 | 超时降级 |
| 离线开关 | 用户设置（`config/service.json`） | 开启 | 立即 | 开启时模型调用直接拒绝 |

### 2.1.3 实现设计文档

#### 2.1.3.1 服务启动与自检（状态机）

启动失败的判定必须在"打印访问地址之前"完成，杜绝"表面启动成功、实际不可用"（spec 4.2.15）。

```plantuml
@startuml
skinparam shadowing false
[*] --> 校验环境
校验环境 --> 启动失败 : Python < 3.9\nE_ENV_UNSUPPORTED
校验环境 --> 校验监听参数 : 通过
校验监听参数 --> 启动失败 : 非回环地址\nE_HOST_NOT_LOOPBACK
校验监听参数 --> 准备数据目录 : 通过
准备数据目录 --> 启动失败 : 创建失败/不可写\nE_DIR_NOT_WRITABLE
准备数据目录 --> 端口绑定 : 目录就绪
端口绑定 --> 端口顺延 : 默认端口占用
端口顺延 --> 端口绑定 : 尝试下一个端口（≤20 次）
端口顺延 --> 启动失败 : 全部占用\nE_PORT_IN_USE
端口绑定 --> 启动失败 : 显式端口占用\nE_PORT_IN_USE
端口绑定 --> 中断恢复 : 绑定成功
中断恢复 --> 就绪 : 未完成任务置"已中断"、清理 .tmp
就绪 --> 运行中 : 输出访问地址/端口/数据目录/版本
运行中 --> 收尾 : SIGINT / SIGTERM
收尾 --> [*] : 队列排空、日志关闭、端口释放
启动失败 --> [*] : 打印中文原因 + 非零退出码
@enduml
```

关键判定：`E_PORT_IN_USE` 与 `E_DIR_NOT_WRITABLE` 的提示文案必须包含可执行的处置建议（换端口命令、修改 `--data-dir`），并在控制台输出实际数值。

#### 2.1.3.2 论文入库与解析流水线

解析是本系统最重的计算路径，采用"**流式读取 → 分段校验 → 增量落盘 → 原子提交**"，任一阶段失败即产出原因码并保持原批次可用。

```plantuml
@startuml
skinparam shadowing false
start
:接收上传（≤52 MB）;
:扩展名 + 魔数双校验;
if (非 PDF?) then (是)
  :E_FILE_TYPE;
  stop
endif
:计算 sha256 指纹;
if (批内指纹已存在?) then (是)
  :复用原论文标识\n返回 duplicated=true;
  stop
endif
:配额与磁盘余量前置校验;
if (容量不足?) then (是)
  :E_STORAGE_QUOTA / E_DISK_FULL\n（解析前阻断）;
  stop
endif
:创建论文记录，状态=解析中\n写 progress.json;
:解析尾部 startxref / xref;
if (加密 / XFA / 结构异常?) then (是)
  :状态=不支持 / 解析失败\nE_PARSE_UNSUPPORTED;
  stop
endif
:遍历页面树得页数;
if (页数 > 300 或 0?) then (是)
  :状态=不支持（E_PAGE_LIMIT）;
  stop
endif
repeat
  :解压该页内容流（限长 32 MB）;
  :tokenize 文本绘制指令;
  :按字体 CMap 映射为 Unicode;
  :行聚合 + 段落切分;
  :追加写入 paragraphs 分片;
  :每 10 页更新 progress.json;
repeat while (还有页?) is (是)
->否;
:文本层判定（可打印字符占比）;
if (无文本层 / 乱码率过高?) then (是)
  :状态=不支持（扫描件）\n或解析失败（TEXT_UNREADABLE）;
  :清理中间产物;
  stop
endif
:结构自检（页序/段号连续）;
if (自检通过?) then (否)
  :E_ANCHOR_INVALID\n重试 1 次;
  stop
endif
:写 meta.json + index.json → fsync;
:原子提交 batch.json（论文状态=可提问）;
:写入任务记录;
stop
@enduml
```

**解析子模块的职责切分**（便于单测与失败定位）

| 子模块 | 职责 | 失败映射 |
| --- | --- | --- |
| `pdfread/xref.py` | 定位 `startxref`、解析 xref 表/流、修复偏移、展开对象流 `/ObjStm` | `E_PARSE_FAILED` |
| `pdfread/objects.py` | 词法/语法：dict、array、name、number、string、stream（含 `Length` 间接引用） | `E_PARSE_FAILED` |
| `pdfread/filters.py` | `FlateDecode`（`zlib`）、`ASCII85Decode`、`RunLengthDecode`、`LZWDecode`、滤镜链 | `E_PARSE_FAILED` |
| `pdfread/pages.py` | 页面树遍历、`/Resources` 继承、页尺寸、页序 | `E_PAGE_LIMIT` |
| `pdfread/content.py` | 内容流 tokenizer，输出 `(text, x, y, font, size)` 行片段 | `E_PARSE_FAILED` |
| `pdfread/fonts.py` | `ToUnicode` CMap（`bfchar`/`bfrange`）、`Encoding`/`Differences`、CID 宽度 | `TEXT_UNREADABLE` |
| `pdfread/segment.py` | 行 → 段落聚合、连字归一、中英断句、段长截断（2000 字） | — |
| `pdfread/textcheck.py` | 文本层判定、乱码率、可打印占比 | `E_NO_TEXT_LAYER` / `TEXT_UNREADABLE` |

**幂等与重试**：以 `sha256(file)` 为幂等键；批内已存在则复用标识、不重复解析、不新增记录（spec 4.2.1）。解析失败自动重试 1 次，重试仍失败则落 `E_PARSE_FAILED` + 原因码（spec 4.2.2）。重试计数记录在 `progress.json`，避免进程重启后无限重试。

#### 2.1.3.3 检索与问答

无模型状态下，"理解"由**结构化先验 + 词汇打分**替代：段落级打分 + 论文级聚合 + 阈值拒答。

```plantuml
@startuml
skinparam shadowing false
start
:接收问题（1–500 字）+ 论文范围;
if (问题为空/超长?) then (是)
  :E_QA_INPUT;
  stop
endif
if (命中"写正文/续写/全文翻译/润色"意图?) then (是)
  :E_OUT_OF_SCOPE\n（仅问答与结构化整理）;
  stop
endif
:确定提问域 = 指定论文 ∩ 状态"可提问";
if (提问域为空?) then (是)
  :E_PAPER_NOT_READY;
  stop
endif
:加载段落索引（LRU 缓存）;
:分词 → 中文 bigram + 英文词干化 + 数字/符号保留;
:候选召回（倒排命中 + 标题/摘要段落全量）;
:BM25 变体打分 + 位置加权 + 栏目词加权;
if (最高分 < 阈值 或 无命中?) then (是)
  :out_of_scope 结果\n声明"未在已入库论文中找到依据"\n回传已检索论文数与页数范围;
  :写 QARecord（判定=超出提问域）;
  stop
endif
:按论文分组，取每组 top-N 段落;
:截取摘录（≤200 字，句界对齐，逐字原文）;
:引用定位校验（page/para 存在 + 摘录为原文子串）;
if (校验后无有效引用?) then (是)
  :整体改为无依据响应;
  stop
endif
if (辅助理解模式 且 离线开关关闭 且 已配置?) then (是)
  :组装外发载荷（≤3000 字）;
  :调用模型（超时 15 s）;
  if (失败/未授权/超时?) then (是)
    :degraded=true\n降级为检索摘录结果;
  else (成功)
    :校验每个论断的引用定位可达;
    :剔除不可定位论断 + 数值核验;
  endif
endif
:控制摘录总量 ≤800 字、引用 ≤20 条;
:写 QARecord + 返回（含模式标识）;
stop
@enduml
```

**打分模型（可解释、可调参）**

| 因子 | 权重 | 说明 |
| --- | --- | --- |
| 词项 IDF 加权 | 1.0 | 中文 bigram + 英文词；罕见词权重高，虚词按停用表剔除 |
| 词频饱和 | BM25 `k1=1.2, b=0.75` | 段落长度归一，避免长段落垄断 |
| 位置加权 | ×1.35 / ×1.2 / ×1.15 / ×1.0 | 标题行 / 摘要 / 引言与结论 / 正文 |
| 栏目关键词命中 | +0.15 | 问题含"方法/数据/结论/局限"时，命中对应栏目的段落加权 |
| 邻近共现 | +0.10 | 两个查询词在同一段内相距 ≤40 字时加分 |
| 数字一致性 | 强制校验 | 回答中的数值必须能在引用段落中找到字面值，否则剔除（spec 5.2.1-13） |

**摘要质量保障**：检索摘录模式下栏目内容为"原文摘录 + 栏目归类标签"，不生成归纳句；辅助理解模式下模型输出的每条要点必须回挂引用定位，无法回挂即丢弃。这是"禁止捏造"的可执行实现方式（不依赖模型自觉）。

> **交叉引用（增量）**：上文描述的是**同语言主通道**，其分词、打分、阈值与 top-N 口径保持不变。当提问主语言与段落主语言不一致时，按 **2.7 跨语言概念问答** 执行：在调用 `rank.rank(paragraphs, query_terms, context)` 时以**可选参数** `bridge` 传入桥接词项与来源，`bridge=None` 时行为与既有实现逐位一致（同语言不回归的实现前提，见 2.7.5.2）。引用校验收口点（2.1.3.6）与摘录长度上限（单条 200 字 / 累计 800 字）对跨语言结果同样适用，不得放宽。

#### 2.1.3.4 栏目依据检索规则（速读卡五栏目 / 对比表四维度）

栏目依据不靠语义模型，而靠**章节标题定位 + 领域词汇先验 + 位置先验**三路召回，取分数最高且通过出处校验者。

| 栏目/维度 | 章节标题模式（中/英） | 领域词汇（示例） | 位置先验 |
| --- | --- | --- | --- |
| 研究问题 | 引言/背景/问题陈述 · introduction / background / problem statement | 本文提出、旨在、研究问题、we address、this paper studies、research question、aim | 首页与摘要优先 |
| 方法 | 方法/模型/算法/框架 · method / approach / model / framework / architecture | 提出、构建、训练、算法、框架、we propose、pipeline、architecture | 摘要 + 方法章节 |
| 数据 | 数据/语料/实验设置 · data / dataset / corpus / experimental setup / participants | 数据集、样本、语料、规模、标注、dataset、corpus、samples、N= | 数据/实验章节 |
| 主要结论 | 结论/结果/讨论 · conclusion / results / discussion / findings | 结果表明、证明了、显著、outperform、we find、results show、improv | 结论与结果章节 |
| 局限 | 局限/不足/未来工作 · limitation / future work / discussion | 局限、不足、未考虑、future work、limitation、constraint | 文末与讨论章节 |
| 指标（对比） | 实验/评估/结果 · experiments / evaluation / results | 准确率、F1、BLEU、召回、accuracy、precision、metrics、% | 结果表格邻近段落 |

规则性约束（直接对应验收条件）：
- 同一段落只能归属一个栏目，避免"数据"与"方法"重复引用同一段；
- 每栏目 1–10 条；无依据或最高分低于栏目阈值 → 该栏目写"论文未明确说明"，**不做跨栏目挪用**（spec 5.3.1-9）；
- 局限栏目只允许取自自述局限/讨论段落，禁止由"方法缺陷"推导。

#### 2.1.3.5 对比表组装与口径差异

```plantuml
@startuml
skinparam shadowing false
start
:校验 2–5 篇 ∧ 同批次 ∧ 全部"可提问";
if (不合法?) then (是)
  :E_BATCH_LIMIT / E_PAPER_NOT_READY;
  stop
endif
repeat
  :取一篇论文（串行，按论文标识排序）;
  repeat
    :按栏目规则检索该维度依据;
    :截取摘录 + 校验引用;
  repeat while (四维度未遍历完?) is (是)
repeat while (还有论文?) is (是)
:组装矩阵 行=四维度 列=论文;
:逐单元格缺失判定（无依据 → "论文未提及"）;
:口径差异检测;
:写 ComparisonTable（原子提交）;
:写任务记录;
stop
@enduml
```

**口径差异检测的具体判据**（可解释、无模型）：同一维度下比较各列的（a）指标单位/量纲（%、绝对值、倍数）、（b）报告口径（均值、中位数、最高值）、（c）数据集规模区间差异超过 10 倍、（d）是否中英混排术语不一致。命中任一项即在表下生成备注（≤500 字），并标注涉及论文。

#### 2.1.3.6 引用定位校验（贯穿全系统的关键不变量）

引用定位是"可信度"的唯一支点，故设计为**唯一的强制收口点** `core/anchor.py`：任何要进入响应体的引用，必须通过以下 4 项校验，否则被剔除；全被剔除则整体降级为"未找到依据"。

| 校验项 | 判据 | 失败处理 |
| --- | --- | --- |
| 存在性 | `batch/paper/version` 存在且论文可提问 | 剔除 |
| 页码 | `1 ≤ page ≤ total_pages` | 剔除 |
| 段落 | 该页存在 `para_index` | 剔除 |
| 逐字性 | 摘录为段落文本的连续子串（归一化空白后比较） | 剔除；若摘录超 200 字则先按句界截断再校验 |

统一的展示格式由 `infra/format.py` 单一函数产出：`P1 · 第 3 页 · 第 2 段`，全系统禁止各自拼接（spec 4.5.9）。

#### 2.1.3.7 事务设计（多文件一致性）

一个业务动作常跨多个文件（例：入库 = `progress.json` + `paragraphs/*.jsonl` + `meta.json` + `index.json` + `batch.json` + 记录）。采用**"暂存目录 + 提交指针"**两级协议：

```plantuml
@startuml
skinparam activity
skinparam shadowing false
|写者|
start
:分配 staging 目录\nbatches/<id>/.staging/<task_id>/;
:写入全部产物到 staging;
:逐文件 fsync;
:结构自检（读回校验）;
|提交者|
:备份原文件为 .bak（如存在）;
:os.replace 逐个提交（顺序：数据文件 → 索引 → batch.json 最后）;
:删除 staging;
:返回成功;
|回滚|
:捕获失败 → 按 .bak 反向恢复 → 清理 staging;
:返回 E_WRITE_FAILED（保留重试入口）;
stop
@enduml
```

- **提交顺序**：先数据后索引、`batch.json` 最后提交，保证"状态=可提问"出现时数据必已落盘（spec 5.1.1-16）；
- **崩溃安全**：启动时扫描 `.staging/` 与 `*.tmp`，一律删除；扫描 `*.bak` 存在且目标缺失则回滚；
- **备份导入**：解压到 `imports/<ts>/` 校验全部文件后，整体 `os.replace` 目录切换；任一文件校验失败或版本不符则删除暂存目录并返回 `E_BACKUP_INCOMPATIBLE`，现有数据零改动（spec 4.2.11）。
## 2.2 接口设计

### 2.2.1 总体设计

#### 设计原则与分类

| 分类依据 | 类别 | 接口特征 |
| --- | --- | --- |
| 按耗时模型 | 同步只读（≤3 s） | 健康、清单、元数据筛选、出处回查、容量统计 |
| | 异步任务（>3 s） | 入库解析、速读卡生成、对比表生成、备份导出/导入 → 返回 `202 + task_id` |
| | 配置类 | 离线开关、模型配置、测试连接 |
| 按副作用 | 幂等只读 | GET 全部 |
| | 幂等写（需幂等键或天然幂等） | PUT 配置、PATCH 元数据、DELETE |
| | 非幂等写（必须幂等键） | POST 入库/生成（spec 4.2.14） |

**版本策略**：路径前缀 `/api/v1`。`v1` 内只做向后兼容的字段追加，不删改既有字段；破坏性变更另开 `/api/v2` 并保留 `v1` 至少一个大版本。响应头带 `X-Api-Version: 1.0`。

**稳定性等级**：`稳定`（对外契约，前端依赖）、`实验`（可调整，前端需容错）、`内部`（诊断用途，不保证兼容）。

#### 统一约定

| 约定项 | 规定 |
| --- | --- |
| 请求编码 | `Content-Type: application/json; charset=utf-8`（上传为 `multipart/form-data`） |
| 响应包 | `{"ok":true,"data":{...},"meta":{"request_id","elapsed_ms"}}` 或 `{"ok":false,"error":{"code","message","detail","retryable"}}` |
| HTTP 状态码 | 仅用 `200/202/204/400/403/404/409/413/415/428/500/503`；业务细分一律由 `error.code` 表达 |
| 错误码 | 大写下划线英文码（见本节错误码清单），`message` 为简体中文用户可读文案，`detail` 为机器可读上下文 |
| 时间格式 | ISO 8601 带时区偏移，精确到秒：`2026-11-15T12:30:05+08:00` |
| 标识格式 | `batch_id`: `b_<YYYYmmddHHMMSS>_<rand4>`；`paper_id`: `P1`…`P5`；`card_id`: `c_<ulid-like>`；`table_id`: `t_...`；`task_id`: `k_...` |
| 幂等键 | 写接口必带头 `Idempotency-Key`（前端生成 `crypto.randomUUID()`）；服务端保留 24 h 结果映射，重复键返回首次结果并置 `replayed=true` |
| 分页 | 列表默认 `limit=50`，`offset` 翻页；单次上限 `limit=200` |
| 安全头 | 所有响应带 `X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`Cache-Control: no-store`（接口）/`max-age=300`（静态） |
| 同源策略 | 写操作要求 `Origin` 为 `http://127.0.0.1:<port>` 或 `http://localhost:<port>`；`Host` 必须命中上述两者之一；否则 `403 + E_ORIGIN_REJECTED` |
| 请求体上限 | JSON ≤1 MB；上传 ≤52 MB（单文件 50 MB + 表单开销）；超限 `413 + E_REQUEST_TOO_LARGE` |
| 危险操作 | 删除批次/清理记录/覆盖导入要求请求体带 `"confirm": true` 且前端已二次确认；缺失则 `428 + E_CONFIRM_REQUIRED` |

#### 错误码清单（与 spec 4.4.2 一一对应）

| 错误码 | HTTP | 含义 | 可重试 |
| --- | --- | --- | --- |
| `E_FILE_TYPE` | 415 | 文件格式不支持 | 否 |
| `E_FILE_SIZE` | 413 | 文件超出容量/页数上限 | 否 |
| `E_NO_TEXT_LAYER` | 422* | 无文本层（扫描件） | 否 |
| `E_TEXT_UNREADABLE` | 422* | 文本层不可读（缺 CMap 导致乱码） | 否 |
| `E_PARSE_FAILED` | 422* | 解析失败（损坏/异常结构） | 是（≤1 次） |
| `E_PARSE_UNSUPPORTED` | 422* | 加密/不支持特性 | 否 |
| `E_PARSE_INTERRUPTED` | 409 | 解析中断 | 是 |
| `E_TIMEOUT` | 504 | 任务超时 | 是 |
| `E_OUT_OF_SCOPE` | 200 | 超出提问域（业务结果，非错误） | 是（换问法） |
| `E_ANCHOR_INVALID` | 422* | 引用校验失败 | 是 |
| `E_BATCH_LIMIT` | 400 | 批次超限（>5 篇或对比 >5） | 否 |
| `E_STORAGE_QUOTA` | 507 | 数据目录容量不足 | 是（清理后） |
| `E_DISK_FULL` | 507 | 磁盘余量不足 | 是（清理后） |
| `E_WRITE_FAILED` | 500 | 写入失败（占用/权限） | 是 |
| `E_DIR_NOT_WRITABLE` | 500 | 数据目录不可写 | 否（改目录） |
| `E_MODEL_UNAVAILABLE` | 200 | 模型不可用（已降级） | 是 |
| `E_MODEL_UNAUTHORIZED` | 200 | 模型未授权（已降级） | 否（改凭证） |
| `E_SERVICE_DOWN` | 503 | 服务不可用（前端本地判定为主） | 是 |
| `E_PORT_IN_USE` | — | 端口被占用（仅启动期） | 是（换端口） |
| `E_ENV_UNSUPPORTED` | — | Python 版本不满足（仅启动期） | 否 |
| `E_HOST_NOT_LOOPBACK` | 403 | 非回环绑定被拒（启动期/请求期） | 否 |
| `E_ORIGIN_REJECTED` | 403 | 跨源或异常 Host 被拒 | 否 |
| `E_PATH_FORBIDDEN` | 403 | 路径穿越或越权访问 | 否 |
| `E_PAPER_NOT_READY` | 409 | 论文状态不可提问 | 是（稍后） |
| `E_BATCH_EMPTY` | 400 | 批次为空 | 否 |
| `E_NOT_FOUND` | 404 | 资源不存在 | 否 |
| `E_CONFIRM_REQUIRED` | 428 | 缺少二次确认 | 否 |
| `E_BACKUP_INCOMPATIBLE` | 409 | 备份版本不兼容/校验失败 | 否 |
| `E_REQUEST_TOO_LARGE` | 413 | 请求体超限 | 否 |
| `E_QA_INPUT` | 400 | 问题为空/超长或参数非法 | 否 |
| `E_FIELD_INVALID` | 400 | 元数据字段格式非法（年份/长度/DOI） | 否 |
| `E_OFFLINE_BLOCKED` | 409 | 离线开关开启，禁止发起外网请求 | 否 |
| `E_RECORD_TRUNCATED` | — | 记录文件末行损坏已截断（诊断码，不面向用户） | 否 |

\* 业务语义上属于"已完成处理但结果不可用"，HTTP 层用 422 以便前端区分"服务故障"与"内容不可用"。

### 2.2.2 接口清单

#### 接口总览

| # | 方法 | 路径 | 用途 | 耗时模型 | 稳定性 |
| --- | --- | --- | --- | --- | --- |
| 1 | GET | `/api/v1/health` | 健康、版本、运行模式、容量 | 同步 | 稳定 |
| 2 | GET | `/api/v1/batches` | 批次列表 | 同步 | 稳定 |
| 3 | POST | `/api/v1/batches` | 创建批次（主题） | 同步 | 稳定 |
| 4 | GET | `/api/v1/batches/{bid}` | 批次详情（论文列表/状态） | 同步 | 稳定 |
| 5 | DELETE | `/api/v1/batches/{bid}` | 删除批次（二次确认） | 同步 | 稳定 |
| 6 | POST | `/api/v1/batches/{bid}/papers` | 上传并入库 1 篇 PDF | 异步 | 稳定 |
| 7 | GET | `/api/v1/batches/{bid}/papers/{pid}` | 论文详情与进度 | 同步 | 稳定 |
| 8 | DELETE | `/api/v1/batches/{bid}/papers/{pid}` | 移除论文（联动失效） | 同步 | 稳定 |
| 9 | POST | `/api/v1/batches/{bid}/papers/{pid}/reparse` | 重新解析 | 异步 | 稳定 |
| 10 | GET | `/api/v1/tasks/{tid}` | 任务状态轮询 | 同步 | 稳定 |
| 11 | GET | `/api/v1/tasks` | 任务记录检索 | 同步 | 稳定 |
| 12 | POST | `/api/v1/batches/{bid}/qa` | 概念问答 | 同步 | 稳定 |
| 13 | GET | `/api/v1/batches/{bid}/qa/records` | 问答记录 | 同步 | 稳定 |
| 14 | POST | `/api/v1/batches/{bid}/papers/{pid}/card` | 生成速读卡 | 异步 | 稳定 |
| 15 | GET | `/api/v1/batches/{bid}/papers/{pid}/card` | 读取有效卡片 | 同步 | 稳定 |
| 16 | GET | `/api/v1/batches/{bid}/papers/{pid}/card/export` | 导出卡片文件 | 同步 | 稳定 |
| 17 | POST | `/api/v1/batches/{bid}/comparisons` | 生成对比表 | 异步 | 稳定 |
| 18 | GET | `/api/v1/batches/{bid}/comparisons/{tid}` | 读取对比表 | 同步 | 稳定 |
| 19 | GET | `/api/v1/batches/{bid}/comparisons/{tid}/export` | 导出对比表 | 同步 | 稳定 |
| 20 | GET | `/api/v1/batches/{bid}/metadata` | 元数据筛选 | 同步 | 稳定 |
| 21 | PATCH | `/api/v1/batches/{bid}/papers/{pid}/metadata` | 补充/更正元数据 | 同步 | 稳定 |
| 22 | GET | `/api/v1/passage` | 出处回查（引用定位 → 原文） | 同步 | 稳定 |
| 23 | GET | `/api/v1/storage` | 容量与批次占用 | 同步 | 稳定 |
| 24 | POST | `/api/v1/backup/export` | 导出工作区备份 | 异步 | 稳定 |
| 25 | POST | `/api/v1/backup/import` | 导入工作区备份 | 异步 | 稳定 |
| 26 | GET | `/api/v1/settings` | 读取运行设置（离线开关/模式/版本） | 同步 | 稳定 |
| 27 | PATCH | `/api/v1/settings` | 更新离线开关 | 同步 | 稳定 |
| 28 | GET | `/api/v1/settings/model` | 读取模型配置（掩码） | 同步 | 稳定 |
| 29 | PUT | `/api/v1/settings/model` | 保存模型配置 | 同步 | 稳定 |
| 30 | DELETE | `/api/v1/settings/model` | 删除模型配置与凭证 | 同步 | 稳定 |
| 31 | POST | `/api/v1/settings/model/test` | 测试连接 | 同步 | 实验 |
| 32 | GET | `/api/v1/diagnostics` | 诊断信息导出 | 同步 | 内部 |
| 33 | GET | `/api/v1/capabilities` | 跨语言能力级别与覆盖度声明 | 同步 | 稳定（增量） |
| 34 | GET | `/api/v1/settings/lexicon` | 术语表词条检索与统计 | 同步 | 稳定（增量） |
| 35 | POST | `/api/v1/settings/lexicon/entries` | 新增用户词条 | 同步 | 稳定（增量） |
| 36 | PATCH | `/api/v1/settings/lexicon/entries/{eid}` | 修改用户词条 | 同步 | 稳定（增量） |
| 37 | DELETE | `/api/v1/settings/lexicon/entries/{eid}` | 删除用户词条（二次确认） | 同步 | 稳定（增量） |
| 38 | GET | `/api/v1/batches/{bid}/papers/{pid}/alignment` | 论文内双语对照摘要（只读） | 同步 | 实验（增量） |
| 39 | GET | `/api/v1/settings/translation` | 读取双语输出设置与可用性 | 同步 | 稳定（增量） |
| 39 | PATCH | `/api/v1/settings/translation` | 修改双语输出开关 | 同步 | 稳定（增量） |
| 40 | POST | `/api/v1/translation/fill` | 按需补译（缓存未命中的待译条目） | 同步（≤25s） | 稳定（增量） |
| 41 | DELETE | `/api/v1/batches/{bid}/translations` | 清理批次译文缓存（二次确认） | 同步 | 实验（增量） |

> **增量说明**：接口 27（`PATCH /api/v1/settings`）新增可选字段 `cross_lingual_enhance`，属向后兼容的字段级扩展，路径与语义不变；接口 12（`POST .../qa`）响应新增跨语言字段，见 2.7.10。
>
> **双语输出增量（r5）**：接口 39–41 为新增接口，详细契约见 2.8.11。字段级增量：接口 12（`POST .../qa`）响应新增引用四字段 `quote_translation/translation_status/translation_lang/translation_meta` 与顶层 `translation_summary`；接口 15（读卡）与 18（读表）响应新增可选 `translation` 子对象；接口 33（capabilities）新增 `translation` 段；接口 26/27（settings）新增可选 `translation_enabled`。全部为可选字段，不改变既有路径与既有字段语义。**路由注册计数由 38 变为 41（含 internal 41、默认 40）**，`tests/test_api_contract.py` 的断言需同步，见 2.8.16 T-B11。

---

#### 接口 1：`GET /api/v1/health`

```http
GET /api/v1/health HTTP/1.1
Host: 127.0.0.1:8765
```

**业务说明**：前端首屏连通性判定与运行状态展示（spec 5.6.1-15、4.4.6）。

**前置条件**：无（无需批次、无需配置）。
**后置条件**：无副作用；若发现存在"解析中"但进程已重启的记录，本接口触发一次惰性中断标记（幂等）。

**响应字段**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `version` | string | 服务版本，如 `1.0.0` |
| `static_version` | string | 前端资源版本（内容哈希前 8 位，构建期由启动时计算得出） |
| `started_at` | string | 启动时间 |
| `listen` | string | `127.0.0.1:8765` |
| `data_dir` | string | 数据目录绝对路径 |
| `mode` | string | `retrieval`（检索摘录模式）/ `assist`（辅助理解模式） |
| `offline` | boolean | 离线开关 |
| `scale` | object | `{batches, papers, cards, tables}` |
| `storage` | object | `{used_bytes, limit_bytes, ratio, level}`（`level`: `normal`/`warn`/`blocked`） |

**异常映射**：`E_SERVICE_DOWN` 由前端在 `fetch` 失败时本地判定并展示启动指引，不依赖该接口返回。

**调用示例**

```js
const res = await fetch('/api/v1/health', { cache: 'no-store' });
if (!res.ok) return showStartupGuide();      // 服务未启动
const { data } = await res.json();
renderStatusBar(data.mode, data.offline, data.storage);
```

---

#### 接口 3：`POST /api/v1/batches`

```http
POST /api/v1/batches HTTP/1.1
Content-Type: application/json
Idempotency-Key: 5f2c...a91
Origin: http://127.0.0.1:8765

{"topic":"大模型检索增强生成","client_batch_key":"draft-20261115-1"}
```

**业务说明**：创建空批次骨架并写入 `batches/<bid>/batch.json`；论文通过接口 6 逐篇入库（天然满足"1–5 篇"上限的累计校验）。

**前置条件**：主题非空且长度 1–50 字符；存储未达 95% 阻断线。
**后置条件**：生成 `batch_id`；`status=creating`；写入创建记录；目录骨架含 `papers/ cards/ tables/ meta/`。

**异常映射**：`E_BATCH_LIMIT`（主题超长按 400 处理）、`E_STORAGE_QUOTA`、`E_WRITE_FAILED`、`E_DIR_NOT_WRITABLE`。

**响应**：`{"ok":true,"data":{"batch_id":"b_20261115123005_7k2a","topic":"…","status":"creating","paper_count":0}}`

---

#### 接口 6：`POST /api/v1/batches/{bid}/papers`（核心，异步）

```http
POST /api/v1/batches/{bid}/papers HTTP/1.1
Content-Type: multipart/form-data; boundary=----X
Idempotency-Key: 8a1d...77c
Origin: http://127.0.0.1:8765

------X
Content-Disposition: form-data; name="file"; filename="paper1.pdf"
Content-Type: application/pdf
%PDF-1.7 ...（二进制）
------X--
```

**参数**

| 参数 | 位置 | 类型 | 必填 | 约束 |
| --- | --- | --- | --- | --- |
| `bid` | path | string | 是 | 存在且未删除 |
| `file` | form | binary | 是 | ≤50 MB；`%PDF-` 魔数 |
| `client_fingerprint` | form | string | 否 | 前端 `sha256` 前 16 位，用于提前去重提示（服务端仍自算全量指纹） |

**业务说明**：单文件单次入库，避免一次性大请求导致超时与内存峰值；批次内最多 5 篇，第 6 篇返回 `E_BATCH_LIMIT`。

**前置条件**：批次存在；批内有效论文数 <5；未达存储阻断线；磁盘余量 ≥ 预估（`file_size × 0.6 + 5 MB`）。
**后置条件**：写入论文记录；返回 `task_id`；异步流水线按 2.1.3.2 执行；成功后论文状态 `readable`。

**异常映射**

| 场景 | 错误码 | 说明 |
| --- | --- | --- |
| 非 PDF / 扩展名伪装 | `E_FILE_TYPE` | 同步返回，不入库 |
| >50 MB | `E_FILE_SIZE` | 同步 413，不读取后续字节 |
| 批内已达 5 篇 | `E_BATCH_LIMIT` | 同步 400 |
| 指纹重复 | 200 + `duplicated:true` | 复用原 `paper_id`，不新增 |
| 磁盘不足 | `E_DISK_FULL` | 解析前阻断 |

**响应**：`202` + `{"ok":true,"data":{"paper_id":"P1","task_id":"k_...","duplicated":false,"status":"parsing"}}`

**调用示例（含上传进度）**

```js
const xhr = new XMLHttpRequest();
xhr.open('POST', `/api/v1/batches/${bid}/papers`);
xhr.setRequestHeader('Idempotency-Key', crypto.randomUUID());
xhr.upload.onprogress = e => setProgress(e.loaded / e.total);
const fd = new FormData(); fd.append('file', file);
xhr.send(fd);
```

---

#### 接口 7 / 10：进度与任务状态

```http
GET /api/v1/batches/b_.../papers/P1
GET /api/v1/tasks/k_...
```

**业务说明**：解析进度必须"前台可见"（spec 5.1.1-14）。论文详情返回结构摘要；任务接口返回通用进度，供所有异步能力复用。

**响应字段（论文详情）**：`paper_id`、`title`、`status`（`pending|parsing|readable|failed|unsupported|interrupted`）、`progress`（`{page_done,total_pages,elapsed_ms,stage}`）、`failure`（`{code,message,retryable}`）、`pages`、`version`、`meta`（四项元数据 + `conflicts[]`）。

**轮询策略**：前端 1 s 首次，连续 5 次无变化退避至 3 s；页面重开时先查 `health` 再查批次详情，据 `status` 恢复视图（含"已中断 + 重试"按钮）。

**异常映射**：`E_NOT_FOUND`、`E_PARSE_INTERRUPTED`（作为状态返回而非错误）。

---

#### 接口 12：`POST /api/v1/batches/{bid}/qa`（核心）

```http
POST /api/v1/batches/b_.../qa HTTP/1.1
Content-Type: application/json
Origin: http://127.0.0.1:8765

{
  "question": "这些论文用了什么数据集？",
  "paper_ids": ["P1","P2"],
  "session_id": "s_01",
  "mode": "auto",
  "max_quotes": 6
}
```

**参数**

| 参数 | 类型 | 必填 | 约束 |
| --- | --- | --- | --- |
| `question` | string | 是 | 1–500 字，去空白后非空 |
| `paper_ids` | string[] | 否 | 为空 = 整个提问域；指定时必须全部为 `readable` |
| `session_id` | string | 否 | 多轮上下文标识，服务端据此沿用提问域 |
| `mode` | enum | 否 | `auto`（默认，按配置分派）/`retrieval`/`assist` |
| `max_quotes` | int | 否 | 1–10，默认 6 |

**前置条件**：提问域非空（否则 `E_PAPER_NOT_READY`）；服务已就绪。
**后置条件**：写入 `QARecord`（问题、提问域、引用列表、范围判定、模式、时间、外发字数），记录标识随响应返回。

**响应结构**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `mode` | `retrieval`\|`assist` | 本次实际模式 |
| `degraded` | boolean | 是否由 assist 降级而来 |
| `scope` | object | `{papers:["P1","P2"], pages_searched, determination:"hit"\|"out_of_scope"}` |
| `groups[]` | array | 按论文分组；`paper_id`、`title`、`points[]` |
| `points[]` | array | `{kind:"quote"\|"summary", text, citations[]}` |
| `citations[]` | array | `{paper_id, page, para, label:"P1 · 第 3 页 · 第 2 段", quote}` |
| `notice` | string | 模式说明（如"检索摘录模式：未生成归纳性表述"） |
| `record_id` | string | 问答记录标识 |

**异常映射**：`E_QA_INPUT`（400）、`E_OUT_OF_SCOPE`（200 + `determination=out_of_scope`）、`E_PAPER_NOT_READY`（409）、`E_ANCHOR_INVALID`（校验后全剔除 → 转为 `out_of_scope`，不返回部分内容）、`E_MODEL_UNAVAILABLE`/`E_MODEL_UNAUTHORIZED`（200 + `degraded:true` + `notice`）。

**要点**：`out_of_scope` 是**正常业务结果**，HTTP 200，避免前端把"未找到依据"误判为故障；但 `notice` 必须含已检索论文数与范围，满足 spec 5.2.1-3。

---

#### 接口 14 / 15：速读卡生成与读取

```http
POST /api/v1/batches/b_.../papers/P1/card
{"mode":"auto","force_regenerate":false}
```

**业务说明**：单篇单卡（spec 5.3.1-2）。异步生成，**落盘成功后才返回 `completed`**（spec 5.3.1-15）；已有有效卡且 `force_regenerate=false` 时直接返回现有卡（幂等，避免误覆盖）。

**前置条件**：论文 `readable`；无同篇进行中的生成任务（有则返回 `202` 复用该 `task_id`）。
**后置条件**：写入 `cards/<card_id>.json`；旧卡置 `superseded` 并保留为历史版本（≤5 个）；写生成记录。

**响应**：`202 + {task_id}`；任务完成后 `GET .../card` 返回：

| 字段 | 说明 |
| --- | --- |
| `card_id`,`version`,`status` | `valid`/`invalidated`/`superseded` |
| `header` | `{paper_id,title,authors[],year,venue}`，缺失字段为 `"未识别"` |
| `sections[5]` | 固定顺序：`research_question`/`method`/`data`/`conclusion`/`limitation` |
| `sections[].items[]` | `{kind:"summary"\|"quote"\|"missing", text, citations[]}` |
| `mode` | `retrieval_classify`（检索归类模式）/`assist` |
| `generated_at`,`invalidated_reason` | — |

**异常映射**：`E_PAPER_NOT_READY`、`E_WRITE_FAILED`（保留临时结果供导出）、`E_TIMEOUT`（>45 s）、`E_MODEL_UNAVAILABLE`（降级仍产出检索归类卡）。

---

#### 接口 17 / 18：对比表生成与读取

```http
POST /api/v1/batches/b_.../comparisons
{"paper_ids":["P1","P2","P3"],"dimensions":["method","dataset","metric","conclusion"],"mode":"auto"}
```

**前置条件**：2 ≤ 数量 ≤ 5、同批次、全部 `readable`、无重复（`E_BATCH_LIMIT` / `E_PAPER_NOT_READY`）。
**后置条件**：串行组装、原子写入 `tables/<table_id>.json`、写生成记录。

**响应（读取）**

| 字段 | 说明 |
| --- | --- |
| `table_id`,`status` | `valid`/`invalidated` |
| `columns[]` | `{paper_id, title_short}`（列头） |
| `rows[4]` | 固定顺序 `method/dataset/metric/conclusion` |
| `cells[row][col]` | `{text, state:"present"\|"missing", citations[], note}` |
| `caveats[]` | 口径差异备注 ≤500 字，含涉及的 `paper_ids` |
| `mode`,`generated_at` | — |

**异常映射**：`E_BATCH_LIMIT`（<2 或 >5，或 ≥10 直接拒绝）、`E_PAPER_NOT_READY`、`E_TIMEOUT`（>90 s）、`E_WRITE_FAILED`。

---

#### 接口 20 / 21：元数据查询与更正

```http
GET /api/v1/batches/b_.../metadata?author=张&year=2024&venue=&q=检索&status=readable&limit=50&offset=0
```

**筛选语义**：`q` 为标题关键词（子串，大小写不敏感）；`author` 为作者名子串；`year` 精确；`venue` 子串；多条件为 AND；空条件返回全量。

**响应字段**：`items[]` 含 `paper_id`、`status`、`meta`（`title/authors[]/year/venue/volume_pages/doi`，缺失为 `"未识别"`）、`sources`（每字段来源：`auto_homepage`/`auto_fileprop`/`user`）、`conflicts[]`（`{field, values[], needs_confirm:true}`）、`similar_to[]`（疑似同名提示，不做合并）。

```http
PATCH /api/v1/batches/b_.../papers/P1/metadata
{"fields":{"year":2024},"confirm_conflicts":["title"]}
```

**前置条件**：字段名在白名单内；值通过格式校验（年份 1900–当前四位、作者 ≤100 字符、出版物 ≤200 字符、DOI 仅允许原文已出现或用户输入的模式）。
**后置条件**：`user` 来源值覆盖展示；写变更记录（前后值、时间、来源）；重新评估卡片/表格失效（元数据变化不影响正文引用，故不失效）。

**异常映射**：`E_FIELD_INVALID`（400，附字段与规则）、`E_WRITE_FAILED`。

---

#### 接口 22：`GET /api/v1/passage`（出处回查，全局关键接口）

```http
GET /api/v1/passage?batch=b_...&paper=P1&page=3&para=2
```

**业务说明**：所有"点击出处"行为（问答、速读卡、对比表）统一走此接口，保证引用格式与回查逻辑只有一处实现。

**前置条件**：批次、论文存在；`page` 在范围内；`para` 在该页存在。
**后置条件**：只读，无记录；返回 `{paper_id, page, para, label, text, page_para_count, printed_page_label}`（若能识别印刷页码则单列，见 spec 术语"引用定位"备注）。

**异常映射**：`E_NOT_FOUND`（定位不存在）、`E_PAPER_NOT_READY`（论文已失效）。

---

#### 接口 23–25：工作区容量与备份

```http
GET  /api/v1/storage
POST /api/v1/backup/export  {"target_path":"D:/backup/ws-20261115.zip"}
POST /api/v1/backup/import  {"source_path":"D:/backup/ws-20261115.zip","strategy":"merge","confirm":true}
```

| 接口 | 关键约束 |
| --- | --- |
| `GET /storage` | 返回 `used_bytes/limit_bytes/ratio/level`、`by_batch[]`（`batch_id,topic,bytes,paper_count`）、`logs_bytes`、`quarantine_bytes`；统计结果缓存 30 s |
| `export` | 异步；ZIP 内含 `manifest.json`（格式版本、导出时间、数据规模）、`batches/*`（不含 PDF 与凭证）、`records/*`；上限 1 GB；写入目标路径采用"临时文件 + 原子替换" |
| `import` | 异步；校验版本 → CRC → 逐文件结构校验 → 暂存 → 原子切换；`strategy=replace\|merge`（merge 时批次 ID 冲突则整体拒绝，避免静默覆盖）；任一失败整体回滚 |

**异常映射**：`E_BACKUP_INCOMPATIBLE`、`E_WRITE_FAILED`、`E_DISK_FULL`、`E_CONFIRM_REQUIRED`、`E_PATH_FORBIDDEN`（导出路径不允许落在数据目录内部，避免自引用）。

---

#### 接口 26–31：运行设置与模型配置

| 接口 | 行为要点 |
| --- | --- |
| `GET /settings` | `{offline, mode, model:{configured,enabled,address_masked,credential_masked:"sk-****9f2a",last_test}, limits:{...}}` |
| `PATCH /settings` | 仅允许 `{"offline":bool}`；关闭离线开关要求 `{"confirm":true}` 并在 `notice` 中回传"可能外发的数据类型与范围"（spec 5.6.1-5） |
| `GET /settings/model` | **永不返回凭证原文**，仅返回 `credential_masked` 与 `has_credential` |
| `PUT /settings/model` | 写入 `config/model.json`（权限最小化，`chmod 600` 尽力而为）；`enabled` 仅在"已配置 + 离线关闭 + 最近测试成功"时允许为 `true` |
| `DELETE /settings/model` | 清除地址、凭证、最近结果；模式立即回落 `retrieval`；返回新设置快照 |
| `POST /settings/model/test` | 服务端发起探测请求（超时 5 s，仅回环外的用户指定地址）；结果只保留最近 1 条；**离线开关开启时直接 `409 + E_OFFLINE_BLOCKED`**，不发起任何网络请求 |

**凭证保护的三道闸**：接口层掩码（`has_credential` + 掩码串）、序列化层排除（备份/记录/诊断白名单制）、日志层过滤（写入前对 `authorization`/`api_key`/`token` 键名做脱敏，spec 4.3.12）。

---

#### 接口 32：`GET /api/v1/diagnostics`（内部）

返回 `{version, error_codes[], recent_errors[{code,time,count}], data_scale, log_tail_excerpt(仅错误行号与码)}`；**明确不含**论文正文、原文摘录、凭证、元数据全文（spec 4.4.10）。前端以 Blob 下载为本地文件。

---

#### 接口 33：`GET /api/v1/capabilities`（增量：跨语言能力声明）

```http
GET /api/v1/capabilities HTTP/1.1
Host: 127.0.0.1:8765
```

**业务说明**：返回当前跨语言能力级别、覆盖度与关闭方式，供问答页与设置页持续展示（spec 5.2A-8、5.2A-18）。**该接口不触发任何外网请求**，能力级别由本地配置派生（`config/service.json` 的 `offline` 与增强开关、`config/model.json` 的地址与最近连接结果）。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `cross_lingual.level` | `offline_limited`\|`online_enhanced` | 能力级别：离线有限跨语言检索 / 在线增强 |
| `cross_lingual.enhance_default` | boolean | 恒为 `false`（默认关闭，spec 固定参数） |
| `cross_lingual.enhance_enabled` | boolean | 用户是否主动启用（配置开关，非本次请求结果） |
| `cross_lingual.enhance_available` | boolean | 是否满足"已配置模型 ∧ 离线关闭"（不满足时开关必须置灰） |
| `cross_lingual.air_gap_reason` | string\|null | 不可用的原因子码：`OFFLINE_ON`/`MODEL_NOT_CONFIGURED`/`MODEL_TEST_FAILED` |
| `lexicon.total`/`builtin`/`user` | int | 词条总数与按来源分布（spec 6.11-10） |
| `lexicon.version` | int | 当前生效词表版本（单调递增） |
| `lexicon.limits` | object | `{builtin_max:2000, user_max:2000, term_chars:40, en_per_entry:8}` |
| `paper_alignment` | object | `{papers_with_terms, papers_absent}`（当前批次内论文内对照可用性统计） |
| `limits` | object | `{expand_terms_max:32, outbound_chars:3000, enhance_timeout_ms:8000, quote_chars:200, quotes_total_chars:800}` |
| `notice` | string | 能力说明文案（声明不提供全文翻译，spec 5.2A-22） |

**前置条件**：无。**后置条件**：只读、无记录、无缓存副作用。
**异常映射**：无业务异常；配置损坏时按最保守能力（`offline_limited` + 空词表）返回，并置 `notice` 说明，不返回 5xx（能力不可用不得阻塞问答页渲染）。

---

#### 接口 34 / 35 / 36 / 37：术语表增删改查（增量）

```http
GET /api/v1/settings/lexicon?source=user&q=举证责任&limit=50&offset=0
POST /api/v1/settings/lexicon/entries
{"zh":"举证责任","en":["burden of proof"],"note":"方法章节常用"}

PATCH /api/v1/settings/lexicon/entries/lx_9f2c31ab
{"en":["burden of proof","onus of proof"]}

DELETE /api/v1/settings/lexicon/entries/lx_9f2c31ab?confirm=true
```

**业务说明**：用户在本机维护中英词条，保存后对新提问立即生效，历史问答记录不受影响（spec 5.2A-21、6.11-5/6/8）。

**参数**

| 参数 | 位置 | 类型 | 必填 | 约束 |
| --- | --- | --- | --- | --- |
| `source` | query | enum | 否 | `builtin`/`user`/`paper`；缺省返回内置 + 用户 |
| `q` | query | string | 否 | ≤40 字，中英双侧子串匹配 |
| `limit`/`offset` | query | int | 否 | `limit` 1–200，默认 50 |
| `zh` | body | string | 新增时必填 | 1–40 字，必须含 CJK |
| `en` | body | string[] | 新增时必填 | 1–8 项，每项 1–40 字，必须为 ASCII 词/短语 |
| `note` | body | string | 否 | ≤100 字，仅用户可见 |
| `confirm` | query | boolean | 删除时必填 | 必须为 `true`，否则 `E_CONFIRM_REQUIRED` |

**前置条件**：词条双侧非空、长度合规、语言对匹配（zh 侧含 CJK、en 侧不含 CJK）；用户词条数 < 2000（否则拒绝新增并提示清理入口，spec 6.11-6）。
**后置条件**：写入 `config/lexicon.json`（原子替换）→ 递增 `version` → 追加一条 `lexicon_change` 留痕 → 失效词表内存快照。

**响应字段**：`{items[], total, by_source:{builtin,user,paper}, version, limits, conflict_hint[]}`；单条为 `{entry_id, zh, en[], source, note, created_at, updated_at, shadowed_by_user}`。
**响应（写操作）**：`{"ok":true,"data":{"entry_id":"lx_…","version":N,"applied":"next_question"}}`。

**冲突与非法词条映射**（**不新增错误码**，复用既有码 + `detail.sub` 子码，避免与 spec 4.4.2 的原因码枚举冲突）：

| 情形 | 错误码 | `detail.sub` | 提示 |
| --- | --- | --- | --- |
| 单侧为空 | `E_FIELD_INVALID` | `LEXICON_EMPTY` | 中文侧与英文侧均不得为空 |
| 单侧超长 / 英文项超 8 个 | `E_FIELD_INVALID` | `LEXICON_LEN` | 单侧不超过 40 字符，英文最多 8 个表述 |
| 语言对不匹配 | `E_FIELD_INVALID` | `LEXICON_LANG_PAIR` | 中文侧须含中文，英文侧不得含中文 |
| 达 2000 条上限 | `E_FIELD_INVALID` | `LEXICON_FULL` | 已达词条上限，请先清理 |
| 与内置词条同键 | 200（成功） | — | 保存成功，返回 `conflict_hint`："该词条与内置词条冲突，已按用户词条生效（来源：用户）" |
| 词条不存在 | `E_NOT_FOUND` | — | — |
| 写入失败 | `E_WRITE_FAILED` | — | 保留重试入口 |

**调用示例**

```js
const { data } = await get('/api/v1/settings/lexicon?source=user&limit=50');
renderLexiconTable(data.items, data.by_source, data.version);
const saved = await post('/api/v1/settings/lexicon/entries', { zh: '举证责任', en: ['burden of proof'] });
toast('已保存，下一次提问立即生效（v' + saved.version + '）');
```

---

#### 接口 38：`GET /api/v1/batches/{bid}/papers/{pid}/alignment`（增量，只读）

**业务说明**：暴露该论文"论文内双语对照"的**抽取摘要**，用于能力说明与问题复现（spec 5.2A-7b、6.11-10）。**只返回统计与来源分布**，不返回整篇译文，单次响应体 ≤16 KB。

**响应字段**：`{paper_id, paper_version, status:"present"|"partial"|"absent", term_count, parallel_count, by_source:{keyword,gloss,caption,title,abstract}, sample_terms[{zh,en[],source,page,para,confidence}] (≤5 条), extracted_at}`。

**前置条件**：论文存在（不要求 `readable`，`absent` 也是合法结果）。
**异常映射**：`E_NOT_FOUND`（论文或批次不存在）；抽取文件损坏时按 `absent` 返回并记诊断码，不报 5xx。

> **接口 12 响应增量字段**（跨语言问答）：`answer_lang`、`cross_lingual:{level, enhance_enabled, enhance_used, degraded_reason}`、`language_notice`（未命中时的语言能力声明）、`groups[].hit_mode`、`groups[].points[].lang`、`groups[].points[].bridge`。既有字段语义不变，旧前端忽略新字段即可正常工作。详见 2.7.10。

## 2.3 数据模型

### 2.3.1 设计目标

| 目标 | 具体指标 | 达成手段 |
| --- | --- | --- |
| 业务规模可支撑 | 多批次并存；单批次 ≤5 篇、≤300 MB；总量 ≤2 GB | 批次目录隔离 + 配额计数缓存 + 95% 硬阻断 |
| 写入可恢复 | 任何时刻断电/杀进程都不出现半写文件 | 临时文件 + `fsync` + `os.replace`；`.staging` 与 `*.bak` 启动期自愈 |
| 读取可定位 | 引用定位 100% 可回查（spec 4.2.3） | 段落索引以 `(page, para)` 为主键，段落文本内联存储，无需二次解析 |
| 单文件可迁移 | 数据目录整体复制即可换机；备份为单文件 | 纯文件系统布局 + 相对路径引用；备份 ZIP 内含 `manifest.json` |
| 容量可控 | 不持久化 PDF 原始字节（spec 5.1.1-18） | 只存文本/段落/元数据；单篇文本压缩后通常 0.3–2 MB |
| 版本可判定 | 论文版本变化后卡片/表格可判定失效 | `paper.version` 单调递增 + 卡片/表格记录 `source_versions` 快照 |
| 兼容性演进 | 格式版本字段可判定 | `workspace.json`/`batch.json`/`manifest.json`/`config` 各带 `format_version`（当前 `1`） |
| 与 spec 术语一致 | 对象命名与 spec 第 2 章术语一一对应 | 类图命名直接采用 批次/论文/速读卡/对比表/引用定位 |

**明确不采用数据库**：`sqlite3` 虽在标准库内，但其页级事务模型与 spec 6.7.6 强制的"临时文件 + 原子替换"、6.7.8 的"目录可复制迁移"、6.7.14 的"备份为单文件"三项约束存在语义冲突（数据库需 checkpoint/vacuum，直接复制可能不一致）。因此选择**版本化 JSON 文件树**，理由与代价在 2.4.2 技术选型表中说明。

### 2.3.2 模型实现

#### 领域对象模型

```plantuml
@startuml
skinparam classAttributeIconSize 0
skinparam shadowing false

class Workspace {
  workspace_id : string
  format_version : int
  created_at : datetime
  used_bytes() : int
  limit_bytes() : int
}

class Batch {
  batch_id : string
  topic : string
  status : creating | ready | partial
  created_at : datetime
  valid_paper_count() : int
  asking_scope() : Paper[]
}

class Paper {
  paper_id : string
  status : pending | parsing | readable | failed | unsupported | interrupted
  version : int
  sha256 : string
  file_name : string
  file_size : int
  page_count : int
  has_text_layer : boolean
  printable_ratio : float
  language : zh | en | other
  ingested_at : datetime
  failure : FailureInfo
  is_askable() : boolean
}

class Paragraph {
  page : int
  para : int
  text : string
  row_range : int[]
  section_hint : string
}

class ParagraphIndex {
  paper_id : string
  version : int
  page_count : int
  total_paragraphs : int
  per_page : int[]
  build_at : datetime
}

class CitationAnchor {
  paper_id : string
  page : int
  para : int
  quote : string
  verified : boolean
  label() : string
}

class ReadingCard {
  card_id : string
  version : int
  status : valid | superseded | invalidated
  mode : retrieval_classify | assist
  generated_at : datetime
  source_paper_version : int
}

class CardSection {
  name : research_question | method | data | conclusion | limitation
  order : int
}

class CardItem {
  kind : summary | quote | missing
  text : string
  has_anchor() : boolean
}

class ComparisonTable {
  table_id : string
  status : valid | invalidated
  dimensions : string[4]
  mode : retrieval | assist
  generated_at : datetime
  caveats : string
}

class ComparisonCell {
  dimension : string
  paper_id : string
  state : present | missing
  text : string
}

class QARecord {
  record_id : string
  question : string
  determination : hit | out_of_scope
  mode : retrieval | assist
  occurred_at : datetime
  prompt_chars : int
  scope_papers : string[]
}

class PaperMeta {
  title : string
  authors : string[]
  year : int
  venue : string
  doi : string
  sources : map
  conflicts : Conflict[]
}

class MetaChange {
  field : string
  old_value : string
  new_value : string
  source : string
  changed_at : datetime
}

class ServiceConfig {
  offline : boolean
  mode : retrieval | assist
  log_level : string
  format_version : int
}

class ModelAccessConfig {
  address : string
  credential_masked : string
  enabled : boolean
  last_test : TestResult
}

Workspace "1" *-- "0..*" Batch
Batch "1" *-- "1..5" Paper
Paper "1" *-- "1" ParagraphIndex
ParagraphIndex "1" *-- "1..*" Paragraph
Paper "1" *-- "1" PaperMeta : 身份信息
PaperMeta "1" *-- "0..*" MetaChange
Paper "1" o-- "0..1" ReadingCard : 有效卡
ReadingCard "1" *-- "5" CardSection
CardSection "1" *-- "1..10" CardItem
CardItem "1..*" --> "1..*" CitationAnchor : 依据
Batch "1" *-- "0..*" ComparisonTable
ComparisonTable "1" *-- "2..5" ComparisonCell : 列=论文
ComparisonCell "1..*" --> "1..*" CitationAnchor
Batch "1" *-- "0..*" QARecord
QARecord "1..*" --> "0..20" CitationAnchor
Workspace "1" *-- "1" ServiceConfig
ServiceConfig "1" o-- "0..1" ModelAccessConfig
@enduml
```

**关系语义说明**

| 关系 | 多重性 | 业务含义与约束 |
| --- | --- | --- |
| Workspace → Batch | 1 : 0..* | 多批次并存；批次 ID 全局唯一且不可复用（spec 6.6.1） |
| Batch → Paper | 1 : 1..5 | 有效论文 1–5 篇；已移除论文不计入（spec 6.6.3） |
| Paper → ReadingCard | 1 : 0..1（有效） | 同一论文有效卡 ≤1；历史版本另存（spec 6.2.11/6.2.13） |
| CardSection | 固定 5 个 | 顺序固定，禁止增删改名（spec 5.3.1-1） |
| CardItem → CitationAnchor | 1..* : 1..* | 每条要点至少 1 个定位；`missing` 类型条目无定位且文本固定 |
| ComparisonCell | 4×N | N∈[2,5]；每单元格 ≥1 定位或固定缺失标注 |
| QARecord → CitationAnchor | 1 : 0..20 | 单次回答引用 ≤20 条（spec 6.4.6） |

#### 物理存储布局（文件 → 对象映射）

| 相对路径 | 内容 | 写入频率 | 原子性 |
| --- | --- | --- | --- |
| `workspace.json` | `Workspace` 元信息（id、格式版本、创建时间、上限） | 一次 | 原子 |
| `config/service.json` | `ServiceConfig`（离线开关、模式、日志级别；增量含 `translation_enabled`，缺失按 `true`） | 低频 | 原子 |
| `config/model.json` | `ModelAccessConfig`（凭证仅此处，权限最小化） | 低频 | 原子 |
| `config/lexicon.json` | `Lexicon`（用户词条 ≤2000 + 版本号；内置词条随代码，不落此文件） | 低频（用户维护） | 原子 |
| `config/lexicon-changes.jsonl` | `LexiconChange` 变更留痕（保留最近 5000 条，超出按行截断保留尾部） | 低频追加 | 追加 + 行完整性校验 |
| `batches/<bid>/batch.json` | `Batch` + 论文摘要列表（不含段落文本）+ 状态 | 中频 | 原子，**最后提交** |
| `batches/<bid>/papers/<pid>/meta.json` | `Paper` + `PaperMeta` + 冲突列表 | 中频 | 原子 |
| `batches/<bid>/papers/<pid>/index.json` | `ParagraphIndex`（页数、段号范围、偏移） | 一次/版本 | 原子 |
| `batches/<bid>/papers/<pid>/paragraphs-<n>.jsonl` | `Paragraph` 流式分片（每片 ≤5 MB，约 10 页/片；增量后可选含 `lang` 字段） | 解析期追加 | 分片提交 + `index.json` 引用清单 |
| `batches/<bid>/papers/<pid>/bilingual.json` | `BilingualAlignment`（论文内双语对照：术语对 ≤200、平行句对 ≤50，单文件 ≤1 MB） | 解析末期生成一次 | 原子，与 `paper_version` 绑定 |
| `batches/<bid>/papers/<pid>/progress.json` | 解析进度、阶段、重试次数、开始时间 | 1 次/秒（节流） | 原子 |
| `batches/<bid>/cards/<card_id>.json` | `ReadingCard` + 5 栏目（≤1 MB） | 生成时 | 原子 |
| `batches/<bid>/tables/<table_id>.json` | `ComparisonTable`（≤2 MB） | 生成时 | 原子 |
| `batches/<bid>/records/<yyyymm>.jsonl` | `QARecord` + 生成记录（按批分月，便于 30 天保留） | 高频追加 | 追加 + 行完整性校验 |
| `records/index.json` | 记录索引（按批次/类型/时间） | 中频 | 原子 |
| `batches/<bid>/translations/index.json` | 批次译文缓存统计（条目数、字节数、bucket 计数、engine 指纹）；**非真相源**，与分片不一致时以分片为准重建 | 每次写分片后 | 原子，失败不影响译文可用 |
| `batches/<bid>/translations/shards/<bucket>.json` | `TranslationShard`（bucket = `text_hash` 前 2 位十六进制，共 256 个可能；单批次 ≤20 MB） | 每次外发成功后按 bucket 合并写 | 原子（`WRITER` 串行 + 临时文件替换） |
| `logs/server.log*` | 结构化日志，`RotatingFileHandler`，单文件 5 MB × 10 份 | 持续 | 由标准库保证 |
| `quarantine/<ts>/…` | 损坏文件隔离（读修复时移入，不删除） | 极低频 | 移动 |
| `imports/<ts>/` | 导入暂存区（校验通过后整体切换） | 极低频 | 目录切换 |
| `diagnostics/` | 用户触发的诊断包 | 极低频 | 原子 |

**为什么把段落切成 JSONL 分片**：300 页论文若一页一文件会产生 300 个文件，Windows 上枚举与杀毒扫描开销显著；若单文件则每次问答要全量解析 20 MB JSON。折中为 ~10 页/片（≤5 MB），既满足 spec 5.2.3 的"仅按需读取命中页"，也把文件数控制在 ≤30 个/篇。

#### 关键字段约束表

| 对象 | 字段 | 类型 | 约束 | 违反时行为 |
| --- | --- | --- | --- | --- |
| `Paper` | `paper_id` | string | `P[1-5]`，批内唯一，入库后不变 | 拒绝入库 |
| `Paper` | `sha256` | string | 64 位十六进制 | 拒绝入库 |
| `Paper` | `page_count` | int | 1–300 | `E_FILE_SIZE` |
| `Paper` | `file_size` | int | ≤52 428 800 字节（50 MB） | `E_FILE_SIZE` |
| `Paper` | `status` | enum | 六态，只能按状态机迁移 | 拒绝非法迁移（409） |
| `Paper` | `version` | int | ≥1，重解析/替换时 +1 | — |
| `Paragraph` | `text` | string | 1–2000 字；保留原始空白用于逐字校验 | 超长按句界切分 |
| `Paragraph` | `page`/`para` | int | `1..page_count` / `1..n`，页内连续 | 自检失败 `E_ANCHOR_INVALID` |
| `CitationAnchor` | `quote` | string | 1–200 字，且为段落文本子串 | 剔除该条 |
| `ReadingCard` | `status` | enum | `valid`/`superseded`/`invalidated`；同篇 `valid` ≤1 | 自动降级旧的为 `superseded` |
| `ReadingCard` | `version` | int | 从 1 递增；同篇保留 ≤5 | 淘汰最旧 |
| `ComparisonTable` | `dimensions` | string[] | 恰为 `method,dataset,metric,conclusion` | 拒绝生成 |
| `ComparisonTable` | `caveats` | string | ≤500 字 | 截断并标注 |
| `QARecord` | `question` | string | 1–500 字 | `E_QA_INPUT` |
| `QARecord` | `determination` | enum | `hit`/`out_of_scope` | — |
| `QARecord`（增量） | `q_lang` | enum | `zh`/`en`/`mixed`/`undetermined`；旧记录缺失按 `zh` 回填 | 判定失败降为 `undetermined`，不阻断 |
| `QARecord`（增量） | `hit_mode_by_paper` | map[string]enum | 值域 `same_lang`/`lexicon`/`paper_parallel`/`online_enhance`，键为 `paper_id` | 未知值按 `same_lang` 展示，不报错 |
| `QARecord`（增量） | `outbound` | object | `{assist_chars, enhance_chars}`，两者之和 ≤3000；不含正文 | 超限即截断并放弃该次外发 |
| `QARecord`（增量） | 单条记录总大小 | int | 仍 ≤20 KB（6.5-10）；只存计数与来源，不存术语对与句对 | 超限则剔除 `sample_terms` 等可选字段 |
| `LexiconEntry` | `entry_id` | string | `lx_[0-9a-f]{8}`，全局唯一、创建后不可复用 | 冲突则重新生成 |
| `LexiconEntry` | `zh` / `en[]` | string / string[] | `zh` 1–40 且含 CJK；`en` 1–8 项，每项 1–40 且不含 CJK | `E_FIELD_INVALID` + `detail.sub` |
| `LexiconEntry` | `source` | enum | `builtin`/`user`/`paper`，展示与桥接说明必须标注 | — |
| `Lexicon` | `entries`（用户） | int | ≤2000；内置 ≤2000 | `LEXICON_FULL` 拒绝新增 |
| `BilingualAlignment` | `term_count`/`parallel_count` | int | 术语对 ≤200 / 句对 ≤50；单文件 ≤1 MB | 超限按置信度截断 |
| `CitationAnchor`（增量） | `quote_translation` | string \| null | 简体中文译文，≤400 字；**与 `quote` 完全独立，不参与逐字校验** | 超长截断并置 `truncated`，`quote` 不变 |
| `CitationAnchor`（增量） | `translation_status` | enum | `absent`/`skipped`/`pending`/`ok`/`failed`/`timeout`/`quota_exceeded`/`dropped`/`stale`；旧记录缺失按 `absent` | 未知值按 `absent` 展示，不报错 |
| `CitationAnchor`（增量） | `translation_lang` | string | 恒为 `zh` | — |
| `CitationAnchor`（增量） | `translation_meta` | object | `{chars:int, engine:string, truncated:bool}`；不进入 `quote`，不改变 `page`/`para` | 缺失则按 `{chars:0}` 展示 |
| `TranslationEntry` | `text_hash` | string | `sha256:` + 64 位十六进制；同批次内唯一，为缓存主键 | 冲突即覆盖（内容相同，语义等价） |
| `TranslationEntry` | `text` | string | ≤400 字；仅 `status=ok` 时有值 | 超长截断并置 `truncated` |
| `TranslationEntry` | `chars` | int | 1–400，等于 `chars(text)` | 与 `text` 不一致时以 `text` 重算 |
| `TranslationEntry` | `engine` | string | 模型+版本指纹；不一致视该条 `stale` | 重新排队翻译 |
| `TranslationEntry` | `last_used_at` | datetime | LRU 依据，命中即刷新 | — |
| `TranslationShard` | `entries` | map | 键为 `text_hash`；单分片目标 ≤200 KB | 超出按 `last_used_at` 淘汰 |
| 全局（译文缓存） | 单批次 `translations/` 合计 | int | ≤20 MB（20 971 520 字节） | 条目级 LRU 淘汰 |
| 全局（译文缓存） | 单工作区 `translations/` 合计 | int | ≤200 MB；计入工作区 2 GB 总配额 | 批次级 LRU 淘汰；超出总配额仍按既有 `E_STORAGE_QUOTA` 阻断主写入 |
| `Paper`（增量） | `language` | enum | `zh`/`en`/`mixed`/`other`；`mixed` 为增量取值，旧数据缺省按 `zh`/`en` 解释 | 判为 `other` 时仅走语言无关锚点 |
| `Batch` | `topic` | string | 1–50 字 | 拒绝创建 |
| `Batch` | `status` | enum | `creating`/`ready`/`partial` | 由论文状态推导，不手改 |
| `ModelAccessConfig` | `credential` | string | ≤500 字，**仅存本机、永不回显** | 掩码返回 |
| 全局 | 数据目录合计 | int | ≤2 GB；80% 预警，95% 阻断 | `E_STORAGE_QUOTA` |

#### 写入协议与自愈

| 阶段 | 操作 | 失败处理 |
| --- | --- | --- |
| 1 准备 | 在同目录创建 `<name>.<ts>.tmp` | `E_WRITE_FAILED` |
| 2 写 | JSON 序列化（`ensure_ascii=False`、`separators=(",",":")`）+ 写盘 | 删除 tmp，返回错误 |
| 3 刷 | `f.flush()` + `os.fsync(f.fileno())` | 同上 |
| 4 换 | 存在旧文件则先 `os.replace(旧, 旧.bak)`，再 `os.replace(tmp, 目标)` | 回滚 `.bak` |
| 5 清 | 提交成功后删除 `.bak` | 遗留 `.bak` 由启动自愈清理 |

**启动自愈清单**（`store/recover.py`，每次启动执行一次，幂等）：
1. 删除所有 `*.tmp` 与 `.staging/`；
2. 若 `x.json` 缺失且 `x.json.bak` 存在 → 恢复 `.bak`；
3. 若 `progress.json` 状态为 `parsing` → 置论文 `interrupted`，清理该论文未提交分片；
4. 若 JSONL 末行为半行（无 `\n` 结尾或解析失败）→ 截断至最后一个完整行并记 `E_RECORD_TRUNCATED` 诊断；
5. 统计容量并校验是否超限，超限时置全局 `blocked`。

#### 失效判定与一致性规则

| 触发动作 | 影响对象 | 判定与处理 |
| --- | --- | --- |
| 论文移除 | 该论文卡片、含该论文的对比表 | 卡片 `status=invalidated` + `reason=paper_removed`；表格 `invalidated`；同时删除对应数据文件（spec 5.1.1-12） |
| 论文重新解析 | 同上 | `paper.version += 1`；所有 `source_paper_version`/`source_versions` 不匹配的对象置 `invalidated` |
| 论文替换（同 ID 新内容） | 同上 | 同上，且 `sha256` 更新、`paper_id` 保持不变（spec 4.5.8） |
| 批次删除 | 全部 | 整目录删除；记录按批次清理；其他批次零影响 |
| 元数据更正 | 卡片头部、元数据清单 | 不失效正文引用；卡片 `header` 展示时以当前 `PaperMeta` 为准（避免"元数据改了卡片还显示旧值"） |
| 时间推进 | 记录 | 记录保留 ≥30 天；按 `records/<yyyymm>.jsonl` 自然分片，超期由用户确认后删除 |

**"有效性唯一"的实现方式**：同一论文的卡片以 `cards/` 中 `status=valid` 的文件唯一标识；新建卡时在单写者队列内先扫同论文 `valid` 卡并降级，避免并发出现两张 valid 卡。

#### 浏览器端偏好（与业务数据严格分离）

| 键 | 值 | 上限 | 缺失/异常行为 |
| --- | --- | --- | --- |
| `pr.currentBatch` | `batch_id` | 64 B | 指向不存在批次 → 回退批次列表 |
| `pr.view` | `overview\|qa\|card\|compare\|meta\|storage` | 32 B | 回退 `overview` |
| `pr.sort` | `{"key":"created_at","dir":"desc"}` | 128 B | 回退默认排序 |
| `pr.expanded` | `{"cards":[...],"cells":[...]}` | 8 KB | 回退全收起 |
| `pr.lastUploadHint` | 上次上传数量/拒绝原因摘要 | 1 KB | 忽略 |

写入前统一校验：单键 ≤1 MB、合计 ≤1 MB；超限即清理最旧键；**任何业务数据（问题、回答、元数据、文本）禁止写入 `localStorage`**（spec 6.7.13）。
## 2.4 交付目录结构与技术选型

### 2.4.1 交付目录结构（即为最终运行结构，无构建步骤）

```text
passage_reading/
├─ server.py                     # 唯一启动入口：python server.py
├─ README.md                     # 启动命令 / 访问地址 / 数据目录 / 停止方式（spec 1.5.2-4）
├─ web/                          # 接入层
│  ├─ __init__.py
│  ├─ handler.py                 # 路由表、Host/Origin 校验、请求体限额、错误映射
│  ├─ static_server.py           # 静态资源分发：路径沙箱、MIME 白名单、ETag
│  ├─ response.py                # 统一响应包、状态码、安全响应头
│  ├─ router.py                  # 方法+路径模板 → 处理函数（自带 path 参数解析）
│  ├─ server.py                  # AppServer(ThreadingHTTPServer)、端口探活与顺延、关停
│  └─ security.py                # 同源判定、幂等键、请求体读取、危险操作确认
├─ app/                          # 应用服务层
│  ├─ __init__.py
│  ├─ batch_service.py
│  ├─ ingest_service.py
│  ├─ qa_service.py
│  ├─ card_service.py
│  ├─ compare_service.py
│  ├─ meta_service.py
│  ├─ workspace_service.py
│  ├─ config_service.py
│  └─ tasks.py                   # 任务注册表、进度、幂等键结果缓存
├─ core/                         # 领域能力层（无 IO 副作用）
│  ├─ __init__.py
│  ├─ pdfread/
│  │  ├─ __init__.py
│  │  ├─ lexer.py                # 对象词法/语法
│  │  ├─ xref.py                 # startxref / xref 表与流 / ObjStm
│  │  ├─ filters.py              # Flate / ASCII85 / RunLength / LZW
│  │  ├─ pages.py                # 页面树遍历、资源继承
│  │  ├─ content.py              # 内容流 tokenizer（文本绘制算子）
│  │  ├─ fonts.py                # ToUnicode CMap、Encoding/Differences
│  │  ├─ segment.py              # 行→段落、连字归一、中英断句
│  │  ├─ textcheck.py            # 文本层判定、乱码率
│  │  └─ errors.py               # 解析原因码与内部异常
│  ├─ retrieval/
│  │  ├─ __init__.py
│  │  ├─ tokenize.py             # 中文 bigram / 英文词干 / 停用词
│  │  ├─ index.py                # 倒排索引（段落级）、IDF 表
│  │  ├─ rank.py                 # BM25 变体 + 位置/栏目/邻近加权
│  │  ├─ excerpt.py              # 句界对齐摘录、长度裁剪
│  │  └─ thresholds.py           # 各场景阈值常量
│  ├─ columns.py                 # 五栏目/四维度关键词与位置先验规则表
│  ├─ anchor.py                  # 引用定位校验唯一收口
│  ├─ quotecheck.py              # 逐字性、数值字面值核验
│  └─ naming.py                  # ID 生成、引用格式化（"P1 · 第 3 页 · 第 2 段"）
├─ infra/                        # 基础设施层
│  ├─ __init__.py
│  ├─ store/
│  │  ├─ __init__.py
│  │  ├─ paths.py                # 路径规范化与沙箱（唯一路径来源）
│  │  ├─ atomic.py               # tmp + fsync + os.replace
│  │  ├─ jsonio.py               # 读写、格式版本、读修复
│  │  ├─ jsonl.py                # 追加写、末行截断修复、按需分片读
│  │  ├─ quota.py                # 容量统计、缓存、阈值判定
│  │  ├─ recover.py              # 启动自愈
│  │  └─ backup.py               # ZIP 导出/导入/校验/回滚
│  ├─ writer.py                  # 单写者串行队列
│  ├─ logger.py                  # 结构化日志、轮转、敏感字段脱敏
│  ├─ clock.py                   # 时间（含时区）、版本号
│  ├─ llm_client.py              # urllib 调用、超时、外发字数裁剪、降级
│  └─ errors.py                  # 统一异常类型（映射为错误码）
├─ static/                       # 原生前端（无构建、无依赖）
│  ├─ index.html
│  ├─ favicon.svg
│  ├─ css/
│  │  ├─ base.css                # 变量、重置、排版
│  │  ├─ layout.css              # 顶栏/侧栏/主区
│  │  └─ components.css          # 卡片、表格、引用、弹层、提示
│  └─ js/
│     ├─ main.js                 # 入口：健康检查、路由、全局状态
│     ├─ api.js                  # fetch 封装、错误码→中文文案、超时
│     ├─ store.js                # 轻量状态容器（自实现，非第三方库）
│     ├─ dom.js                  # 安全 DOM 构建（textContent、escapeHtml）
│     ├─ fmt.js                  # 时间/容量/引用格式
│     ├─ views/
│     │  ├─ batches.js           # 批次列表与创建
│     │  ├─ upload.js            # 文件选择、初筛、上传进度
│     │  ├─ overview.js          # 批次总览、论文状态
│     │  ├─ qa.js                # 提问、回答、出处回查
│     │  ├─ card.js              # 速读卡五栏目
│     │  ├─ compare.js           # 对比表 4×N
│     │  ├─ meta.js              # 元数据清单、补充、冲突确认
│     │  ├─ storage.js           # 容量、清理、备份
│     │  └─ settings.js          # 离线开关、模型配置
│     └─ components/
│        ├─ citation.js          # 出处徽标 + 弹出原文
│        ├─ toast.js             # 轻提示
│        ├─ confirm.js           # 二次确认弹层
│        ├─ progress.js          # 解析进度
│        └─ empty.js             # 空态与错误态
├─ tests/                        # 标准库 unittest（非第三方）
│  ├─ fixtures/                  # 小样本 PDF（含文本层/无文本层/多栏/中文）
│  ├─ test_pdfread.py
│  ├─ test_retrieval.py
│  ├─ test_anchor.py
│  ├─ test_store_atomic.py
│  ├─ test_api_contract.py
│  └─ test_recovery.py
└─ data/                         # 运行期生成（首次启动自动创建，不随交付提交）
   ├─ workspace.json
   ├─ config/{service.json, model.json}
   ├─ batches/<bid>/{batch.json, papers/, cards/, tables/, records/}
   ├─ records/index.json
   └─ logs/server.log*
```

**硬约束（交付评审可机检）**：无 `requirements.txt` / `pyproject.toml` / `package.json` / `node_modules/` / `dist/` / `*.min.js`；`static/` 内所有 `import` 均指向同目录相对路径；不存在 `<script src="http…">` 外部引用；后端所有 `import` 均可解析到 Python 标准库或本仓库模块。

### 2.4.2 技术选型说明

| 决策点 | 选定方案 | 备选方案 | 选择理由 | 代价/风险 |
| --- | --- | --- | --- | --- |
| HTTP 服务 | `ThreadingHTTPServer` + 自定义 `BaseHTTPRequestHandler` | `socketserver` 手写 HTTP 解析；`wsgiref` | 标准库正解，满足"仅 http.server"红线；`wsgiref` 属于"应用服务器"语义，触碰 spec 4.6.1 边界 | 需自行处理 keep-alive、Content-Length、错误体格式 |
| 存储 | 版本化 JSON 文件树 + JSONL 段落分片 | `sqlite3`；单一大 JSON | 满足原子替换、目录可复制、单文件备份三项强约束；无需 DB 进程 | 无事务与二级索引；靠单写者队列 + 索引缓存补偿 |
| 段落寻址 | `(paper_id, page, para)` 三元组 + 分片偏移 | 全文单串 + 字符偏移 | 与 spec 6.4 引用定位严格对齐；避免偏移在归一化后漂移 | 需维护 `index.json` 的页→分片映射 |
| PDF 解析 | 自研最小解析器（xref/对象/流/字体/内容流） | 第三方库（禁止）；调用系统 `pdftotext`（引入外部依赖，禁止） | 唯一合法路径 | 覆盖率为"常见电子版学术 PDF"，必须显式失败而非静默空 |
| 文本抽取 | 内容流算子 + ToUnicode CMap 优先，Encoding 回退 | 仅按字节猜编码 | 保证中文论文可行性；乱码率检测兜底 | 少数无 CMap 的 CID 字体不可读，需 `E_TEXT_UNREADABLE` |
| 中文检索 | 字符 bigram + 英文词 + BM25 变体 + 结构先验 | 单字索引；纯子串扫描 | bigram 对中文性价比最高（无词典、无依赖、召回够用） | 召回偏"字面"，同义词需靠栏目词表补偿 |
| 归类（栏目/维度） | 规则表（标题模式 + 领域词 + 位置先验） | 模型（需外网，非默认路径） | 离线可用、可解释、可单测 | 对非标准章节命名（如"Preliminaries"混排）鲁棒性有限 |
| 异步任务 | 进程内单写者线程 + 任务注册表 + 进度文件 | 多线程并行解析 | spec 4.1.14 明确要求串行 | 并发用户场景下排队，但单机单用户可接受 |
| 前端组织 | 原生 ES Module（`type="module"`）+ 自实现状态容器 | 全局脚本 + IIFE；引入框架（禁止） | 浏览器原生支持，零构建；模块边界清晰 | 需注意 `file://` 不可用（本项目走 HTTP，无影响） |
| 上传 | `XMLHttpRequest` 取上传进度 | `fetch`（无进度） | 唯一能拿到 `upload.onprogress` 的原生方案 | 需自行封装 Promise 与错误 |
| 备份 | `zipfile`（ZIP_DEFLATED） | tar；目录复制 | 单文件、跨平台、可 CRC 校验、标准库内置 | 1 GB 级导出耗时，需异步 + 进度 |
| 日志 | `logging` + `RotatingFileHandler` | 自写轮转 | 标准库现成、线程安全 | 需自定义 Formatter 做脱敏与结构化 |
| 测试 | `unittest` | pytest（第三方，禁止） | 零依赖 | 断言与参数化不如 pytest 便捷 |

## 2.5 关键流程时序

### 2.5.1 启动与首屏

```plantuml
@startuml
skinparam shadowing false
actor "用户" as U
participant "终端" as T
participant "server.py" as S
participant "工作区 store" as ST
participant "浏览器" as B

U -> T : python server.py --port 8765
T -> S : 进程启动
S -> S : 校验 Python 版本 / 回环地址 / 数据目录可写
S -> ST : 创建或打开工作区
ST -> ST : 启动自愈（.tmp/.staging/中断标记/末行截断）
ST --> S : 数据规模 + 容量
S -> S : 绑定端口（占用则顺延 ≤20 次）
S --> T : 访问地址 + 实际端口 + 数据目录 + 版本
U -> B : 打开 http://127.0.0.1:8765/
B -> S : GET / （index.html）
S --> B : HTML + CSS + JS（总 ≤10 MB）
B -> S : GET /api/v1/health
S --> B : 版本/模式/离线开关/容量
B --> U : 界面可交互（≤3 s）
note over S : 启动到可服务 ≤3 s（spec 4.1.1）
@enduml
```

### 2.5.2 入库与解析（含进度恢复）

```plantuml
@startuml
skinparam shadowing false
actor "用户" as U
participant "前端" as B
participant "接入层" as H
participant "写队列" as Q
participant "pdfread" as P
participant "store" as ST

U -> B : 选主题 + 选 1–5 篇 PDF
B -> B : 数量/扩展名/大小初筛（拒绝即提示）
B -> H : POST /batches（主题）
H -> ST : 原子写 batch.json
H --> B : batch_id
loop 每个文件（前端串行，避免内存峰值）
  B -> H : POST /batches/{bid}/papers（Idempotency-Key）
  H -> H : 魔数校验 / 指纹 / 配额 / 批内 5 篇上限
  H -> Q : 入队解析任务
  H --> B : 202 + task_id + paper_id
  Q -> P : 逐页解压/抽取/切分
  Q -> ST : 追加 paragraphs 分片 + 节流写 progress.json
  loop 前端轮询（1s→3s 退避）
    B -> H : GET /papers/{pid}
    H --> B : status/progress(page_done,total,elapsed)
  end
  alt 成功
    Q -> ST : 结构自检 → 原子提交 meta/index/batch.json
    Q --> H : readable
    B --> U : 标记"可提问"
  else 无文本层/解析失败
    Q -> ST : 记录原因码 + 清理分片
    B --> U : "不支持（扫描件）"或"解析失败 + 重试"
  end
end
B -> H : GET /batches/{bid}
H --> B : 批次状态 ready/partial
@enduml
```

**中断恢复路径**：页面刷新 → `GET /health` 正常 → `GET /batches/{bid}` 显示某论文 `parsing` → 前端继续轮询；若服务已重启，自愈已将状态改为 `interrupted` → 前端显示"上次解析被中断，可继续解析" + 重试按钮（`POST /papers/{pid}/reparse`，幂等键复用）。

### 2.5.3 概念问答（双模式与降级）

```plantuml
@startuml
skinparam shadowing false
actor "用户" as U
participant "前端" as B
participant "qa_service" as QS
participant "retrieval" as R
participant "anchor" as A
participant "llm_client" as L
participant "store" as ST

U -> B : 输入问题（可选指定论文）
B -> QS : POST /qa {question, paper_ids, mode}
QS -> QS : 输入校验 / 意图拒答判定 / 提问域解析
QS -> R : 分词 + 召回 + 打分
R --> QS : 候选段落（含分数、页码、段号）
alt 低于阈值或无命中
  QS -> ST : 写 QARecord(determination=out_of_scope)
  QS --> B : 200 + 未找到依据 + 检索范围
  B --> U : "未在已入库论文中找到依据（已检索 2 篇）"
else 命中
  QS -> R : 生成摘录（≤200 字/条，总量 ≤800 字）
  QS -> A : 校验全部引用（存在/页码/段落/逐字）
  A --> QS : 有效引用 + 剔除清单
  alt 检索摘录模式（默认/离线开启）
    QS -> ST : 写 QARecord
    QS --> B : 摘录 + 出处 + mode=retrieval
  else 辅助理解模式
    QS -> L : 外发问题 + 命中片段（≤3000 字，超时 15s）
    alt 成功
      L --> QS : 归纳性表述
      QS -> A : 逐条回挂引用 + 数值核验
      A --> QS : 有效论断
      QS -> ST : 写 QARecord（含外发字数）
      QS --> B : 归纳 + 出处 + mode=assist
    else 超时/未授权/离线
      QS --> B : 降级结果 + degraded=true + 提示
      B --> U : "模型服务不可用，已改用检索摘录模式"
    end
  end
end
U -> B : 点击出处
B -> QS : GET /passage?batch&paper&page&para
QS --> B : 原文 + "P1 · 第 3 页 · 第 2 段"
@enduml
```

### 2.5.4 速读卡与对比表（异步落盘后可见）

```plantuml
@startuml
skinparam shadowing false
participant "前端" as B
participant "service" as S
participant "columns/retrieval" as C
participant "store" as ST

B -> S : POST /papers/P1/card（Idempotency-Key）
S -> S : 校验 readable / 是否已有生成中任务
S --> B : 202 + task_id
S -> C : 五栏目依据检索（2.1.3.4 规则）
C --> S : 每栏目候选（分数降序）
S -> S : 去重（一段只归一栏）/ 缺失标注 / 摘录裁剪
S -> ST : staging 写入 → 自检 → 原子提交 cards/<id>.json
S -> ST : 旧 valid 卡降级 superseded（保留 ≤5 版本）
S -> ST : 写生成记录
alt 落盘成功
  B -> S : GET /papers/P1/card
  S --> B : 卡片（mode + 五栏目 + 出处）
else 落盘失败
  S --> B : E_WRITE_FAILED + 临时结果可导出
end

B -> S : POST /comparisons {paper_ids[3]}
S -> S : 校验 2–5 且全部 readable
loop 逐篇（串行）
  loop 四维度
    S -> C : 维度依据检索
    S -> S : 校验引用 / 缺失标注
  end
end
S -> S : 组装 4×3 矩阵 + 口径差异检测
S -> ST : 原子提交 tables/<id>.json
S --> B : 矩阵 + caveats + 出处
@enduml
```

### 2.5.5 备份导入（失败整体回滚）

```plantuml
@startuml
skinparam shadowing false
actor "用户" as U
participant "前端" as B
participant "workspace_service" as W
participant "backup" as BP
participant "数据目录" as D

U -> B : 选择备份文件 + 选择 merge/replace + 二次确认
B -> W : POST /backup/import {source_path, strategy, confirm:true}
W -> BP : 入队导入任务
W --> B : 202 + task_id
BP -> BP : 打开 ZIP，读 manifest.json 校验格式版本
alt 版本不兼容 / CRC 失败 / 缺少必需文件
  BP -> BP : 丢弃暂存区
  BP --> W : E_BACKUP_INCOMPATIBLE
  W --> B : 失败（现有数据零改动）
else 校验通过
  BP -> D : 解压到 imports/<ts>/ 并逐个结构校验
  alt 任一文件校验失败
    BP -> D : 删除 imports/<ts>/
    BP --> W : E_BACKUP_INCOMPATIBLE
  else 全部通过
    BP -> D : replace：整体目录切换（旧目录转 .bak）
    BP -> D : merge：按批次合并（ID 冲突整体拒绝）
    BP -> D : 清理 .bak / 重建 records/index.json
    BP --> W : 成功 + 影响范围（批次/论文/卡片/表格数量）
    W --> B : 结果 + 刷新容量
  end
end
@enduml
```

## 2.6 风险与降级策略

### 2.6.1 风险清单

| # | 风险 | 概率 | 影响 | 缓解措施 | 降级/兜底 |
| --- | --- | --- | --- | --- | --- |
| R1 | 自研 PDF 解析对部分学术 PDF 抽取失败（复杂字体、畸形 xref） | 高 | 入库失败，核心价值受损 | 优先 CMap；多路回退（xref 流→扫描修复、Encoding 回退）；以 `fixtures` 建立回归集；失败原因码细分 | 标记"解析失败"并给原因 + 重试入口；绝不返回空正文（spec 5.1.1-7） |
| R2 | 中文论文使用无 ToUnicode 的 CID 字体 | 中 | 抽取文本为乱码 | 乱码率检测（U+FFFD、私用区、控制符占比 >30%）；连字/空白归一 | 判 `E_TEXT_UNREADABLE` 并提示"该 PDF 文本层不可读取"，不纳入提问域 |
| R3 | 扫描件（无文本层）被误当可提问 | 中 | 引用全部失效，破坏可信度 | 双判据：抽样页可打印字符占比 + 段落数下限 | 标"不支持（扫描件）"（spec 5.1.1-5） |
| R4 | 检索召回不足导致"未找到依据"过多 | 高 | 可用性下降 | bigram + 栏目词加权 + 邻近共现 + 同义扩展表；阈值按场景分档（问答/栏目不同） | 返回"未找到依据"并提示可改用栏目/关键词提问，附检索范围 |
| R5 | 检索召回过宽导致答非所问 | 中 | 可信度下降 | 相对阈值 + 每论文 top-N + 数字核验 + 逐字校验 | 前端展示命中分数与原文，让用户自行判断（不隐藏证据） |
| R6 | 300 页论文解析内存峰值超 1 GB | 中 | 进程被杀 | 逐页处理、单流解压上限 32 MB、累计 512 MB 熔断、分片落盘即释放 | 熔断时判 `E_PARSE_FAILED`（原因"内容过大"），建议拆分/降页数 |
| R7 | Windows 文件被占用导致 `os.replace` 失败 | 中 | 写入失败 | 同目录 tmp、失败重试 1 次；`.bak` 回滚 | `E_WRITE_FAILED` + 保留可重试入口（spec 4.2.10） |
| R8 | 断电导致多文件不一致 | 低 | 批次不可读 | 提交顺序（数据→索引→batch.json 最后）、`.staging`、启动自愈 | 自愈回滚 `.bak`，标记 `interrupted`，支持一键重试 |
| R9 | 模型调用外发超界或泄露敏感内容 | 低 | 违反安全约束 | 硬编码外发字数熔断（≤3000 字）、仅发送问题+命中片段、凭证只在服务端、离线开关硬门控 | 超界即截断并拒绝调用；失败一律降级为检索摘录 |
| R10 | 日志泄露正文/凭证 | 低 | 安全合规问题 | 日志只记元信息；脱敏过滤器按键名白名单（`authorization`/`api_key`/`token`/`credential`）；错误堆栈不含段落文本 | 诊断包仅含版本/码/时间/规模 |
| R11 | 前端 XSS（PDF 文本含脚本） | 中 | 本地脚本注入 | 一律 `textContent` / 显式转义；禁用 `innerHTML` 拼接；CSP `default-src 'self'` | 若需富文本，仅允许白名单标签的自建渲染器 |
| R12 | 跨站请求伪造（本机服务被恶意网页调用） | 中 | 数据被删/被读 | Host + Origin 强校验、写操作要求自定义头（预检）、危险操作 `confirm` 标志、`SameSite` 无关（无 Cookie）但用 `Sec-Fetch-Site` 兜底 | 拒绝并记安全日志（spec 5.6.3-9） |
| R13 | 数据目录超 2 GB 或磁盘不足 | 中 | 写入失败/损坏 | 解析前预估 + 80%/95% 阈值 + 磁盘余量校验 | 阻断新入库，保留只读能力与清理入口 |
| R14 | 前端无构建导致代码重复/失序 | 中 | 维护成本 | ES Module + 单入口 + 明确分层（views/components/fmt/api）；组件只做渲染不做请求 | 通过 `dom.js` 集中安全渲染，减少散落风险 |
| R15 | 5 篇 ×300 页解析超 10 分钟 | 中 | 超时体验差 | 串行但增量化：每页处理即释放；进度可见；避免重复解压（按对象缓存） | 超时仅提示，不中断已完成论文（spec 5.1.1-15） |

### 2.6.2 性能预算分配（对应 spec 4.1）

| 指标 | 目标 | 预算拆分 | 保障手段 |
| --- | --- | --- | --- |
| 启动到可服务 | ≤3 s | 自检 200 ms + 自愈 500 ms + 绑定 50 ms + 首屏资源读取 <1 s | 自愈只做元信息扫描，不遍历段落内容 |
| 首屏可交互 | ≤3 s | HTML+CSS+JS ≤200 KB（未压缩）+ 1 次 health | 无框架、无外链字体、CSS 变量复用；静态资源 ETag 缓存 |
| 静态单请求 | ≤200 ms（p95） | 文件读取 + 发送 | 单文件 ≤5 MB；`Content-Length` 直出，不做动态压缩 |
| 单篇 ≤100 页解析 | ≤3 min | 约 1.5 s/页 | 逐页解压+抽取+切分；CMap 解析结果按字体缓存 |
| 单篇 101–300 页 | ≤6 min | 约 1.2 s/页（复用字体缓存） | 分片落盘，避免内存累积 |
| 单次问答（检索摘录） | ≤3 s（服务端 ≤1.5 s） | 索引加载（LRU 命中 ~0 ms / 冷加载 ≤800 ms）+ 打分 ≤300 ms + 校验 ≤200 ms | 索引常驻缓存；倒排表按 bigram 稀疏存储 |
| 速读卡单篇 | ≤45 s | 5 栏目 × 每栏目 3 路检索 ≈ 15 次打分 | 单次打分复用同一索引快照 |
| 5 篇对比表 | ≤90 s | 5 篇 × 4 维度串行 | 每篇只加载一次索引；结果即时组装 |
| 元数据查询 | ≤3 s | 批内内存筛选 | 元数据清单一次读入（≤5 条 × 2 KB） |
| 单次写入 ≤50 MB | ≤2 s | JSON 序列化 + fsync | 仅对提交点 fsync；分片写避免大对象 |
| 内存峰值 | 单篇 ≤1 GB / 全批 ≤2 GB | 单页内容流 ≤32 MB、累计 512 MB 熔断、索引 ≤20 MB/篇 | 流式解压 + 及时释放 + LRU 上限 128 MB |

### 2.6.3 不可用场景的兜底矩阵

| 场景 | 仍可用能力 | 不可用能力 | 用户可见提示 |
| --- | --- | --- | --- |
| 未配置模型 / 离线开启 | 入库、问答（检索摘录）、卡片（检索归类）、对比、元数据、备份 | 归纳性表述 | 顶栏"检索摘录模式"（spec 5.6.1-4） |
| 模型不可用/未授权 | 同上 + 自动降级 | 辅助理解 | "模型服务不可用，已改用检索摘录模式" |
| 数据目录达 95% | 查看、问答、导出、清理 | 新入库、生成新卡/表 | "存储接近上限，请清理后重试" |
| 数据目录不可写 | 只读浏览已加载数据 | 全部写操作 | "数据目录不可写，请检查路径与权限后重启服务" |
| 服务已停止 | 无（不缓存业务数据） | 全部 | 启动引导页 + 复制的启动命令 |
| 备份不兼容 | 现有工作区完全可用 | 导入 | "备份文件已损坏或版本不兼容" |
| 跨语言增强超时（>8 s） | 离线有限跨语言检索、同语言问答、卡片、对比、元数据 | 本次在线增强 | "跨语言增强不可用，已改用本地有限术语表检索"（`degraded=true`，`degraded_reason=cross_lingual_enhance`） |
| 跨语言增强未授权 / 不可解析 | 同上 | 本次在线增强（不重试） | 同上；未授权时追加"请检查模型凭证"（spec 5.2A.3-3） |
| 离线开关在会话中途开启 | 全部离线能力；既有结果不失效 | 在线增强（立即停止，下一次外发前生效） | "离线模式已开启，本次跨语言检索仅使用本机术语表"（spec 5.2A.3-4） |
| 术语表未覆盖问题概念 | 同语言检索、术语表已覆盖部分、语言无关锚点 | 未覆盖概念的跨语言映射（不做逐词直译） | "离线跨语言检索仅覆盖有限术语……未命中" + 论文数/页数/词条数（spec 5.2A-9） |
| 论文内无可用双语对照 | 术语表桥接；同语言检索 | 该论文的"论文内对照"桥接 | "该论文为纯英文且无中英对照，离线跨语言仅能依据术语表"（spec 5.2A.3-2） |
| 跨语言摘录全部校验失败 | 同语言命中（若有） | 被剔除的跨语言条目 | "部分跨语言结果因无法核对原文被移除"；全部剔除则整体判未命中（spec 5.2A.3-5） |
| 双语混排段落语言歧义 | 该段落仅以最高分出现一次 | 重复条目（禁止同段两条结果） | 摘录旁标注"原文语言：中英混排"（spec 5.2A.3-10） |
| 扩展词项超 32 | 全部既有能力，结果仍附出处 | 超限的低优先级扩展词（先截在线增强，再论文内对照，最后内置） | 标注"已按扩展上限截断跨语言检索词"（spec 5.2A.3-8） |
| 问题语言无法判定（仅数字/缩写） | 语言无关锚点检索 | 语言桥接 | "问题未判定出主语言，按数字／缩写锚点检索"（spec 5.2A.3-9） |
| 双语输出：离线 / 未配置模型 | 原文全文、检索问答、卡片、对比、导出 | 译文生成（不读取译文缓存） | "离线模式：未生成译文（原文为准）"，全页仅一次（spec 5.2B 引言） |
| 双语输出：模型超时（>8 s） | 原文全文、其余译文条目 | 该批译文（不重试） | 条目灰字"未生成译文（超时）"（spec 5.2B.4） |
| 双语输出：未授权 / 不可解析 | 原文全文 | 该批译文 | "未生成译文（翻译失败）"；未授权追加"请检查模型凭证" |
| 双语输出：译文语言不符 / 数值冲突 | 原文全文 | 该条译文（单条判失败） | 单条灰字，不影响同批其他条目 |
| 双语输出：引用译文部分失败 | 全部引用原文与条数不变 | 失败条目的译文 | 该条显示原文 + 灰字；引用列表不减少（spec 5.2B.2） |
| 双语输出：额度耗尽 | 原文全文、已生成译文 | 剩余条目的译文 | "未生成译文（超出译文额度）"（spec 5.2B.1-11） |
| 双语输出：缓存损坏 | 全部原文能力 | 该 bucket 缓存（重建） | 无感，重新生成一次（2.8.7.2） |
| 双语输出：用户关闭开关 | 原文全文、历史卡片/表格/记录 | 新译文生成与缓存读取 | 无提示，界面与改动前一致（2.8.15.1） |

### 2.6.4 可验证性设计（评审与自测锚点）

| 验收点（spec 引用） | 设计落点 | 验证方式 |
| --- | --- | --- |
| 引用定位 100% 可回溯（4.2.3） | `core/anchor.py` 单一收口 + `GET /passage` | 抽样 ≥50 条引用逐一回查，断言 `quote in paragraph.text` |
| 超域 100% 声明无依据（4.2.4） | 阈值 + `determination` 字段 | ≥30 条域外问题，断言 `determination=out_of_scope` |
| 幂等（4.2.1/4.2.14） | sha256 + `Idempotency-Key` | 重复提交同一文件/同一键，断言论文数不变、记录不重复 |
| 原子写（4.2.9） | `infra/store/atomic.py` | 注入写入中断，断言原文件仍可读 |
| 无 PDF 原文持久化（5.1.1-18） | 解析后仅存文本 | 扫描数据目录断言无 `%PDF-` 魔数文件 |
| 监听范围（4.3.1） | `server.py` 强制 127.0.0.1 | 启动 `--host 0.0.0.0`，断言拒绝启动 |
| 路径穿越（4.3.3） | `paths.py` 规范化前缀校验 | 请求 `GET /../../config/model.json`，断言 403 `E_PATH_FORBIDDEN` |
| 凭证不外泄（4.3.12） | 掩码 + 序列化白名单 + 日志脱敏 | 全量搜索备份/记录/日志/diagnostics，断言无凭证串 |
| 零第三方依赖（4.6.3） | 目录结构约束 | 检查无依赖清单文件、全部 import 可解析为标准库/本地模块 |
| 卡片落盘后可见（5.3.1-15） | 提交顺序 + 状态返回 | 模拟写失败，断言不返回 `valid` |
| 跨语言摘录仍为原文（5.2A-13/14） | 同一收口 `core/anchor.py`，桥接词项只影响召回 | 跨语言标注集抽样 ≥50 条，断言 `quote` 为段落逐字子串且 `verified=true`；断言摘录中不含模型返回文本 |
| 语言能力声明可达（5.2A-9） | `notice.py` 模板 + `language_notice` 字段 | 构造"词表未覆盖"题 ≥20 条，断言 100% 含声明的三项统计（论文数/页数/词条数）且 0 条编造内容 |
| 扩展词项上限与单次扫描（5.2A-20） | `expand` 配额表 + `rank(..., bridge=)` 单遍融合 | 单元测试断言扩展词项 ≤32；对比注入计数，断言每批次段落仅遍历一次 |

**本次增量对既有十条锚点的不回归论证**

| 既有锚点 | 增量是否触及 | 论证 |
| --- | --- | --- |
| 引用定位 100% 可回溯（4.2.3） | 触及调用面，不触及判据 | 跨语言结果同样只经 `anchor.verify` 进入响应；摘录仍从段落原文截取，桥接说明独立字段，不参与校验也不进入 `quote` |
| 超域 100% 声明无依据（4.2.4） | 触及提示文案 | `determination` 仍为二值；仅在"提问语言 ≠ 论文语言"时追加 `language_notice`，不改变超域判定本身 |
| 幂等（4.2.1/4.2.14） | 不触及 | 词条写操作以 `entry_id` 与内容规范化去重；问答不产生新幂等键 |
| 原子写（4.2.9） | 触达新文件 | `lexicon.json`/`bilingual.json` 走 `infra/store/atomic.py` + `WRITER.run_sync`，`lexicon-changes.jsonl` 走 `jsonl.append_line`（与记录同协议） |
| 无 PDF 原文持久化（5.1.1-18） | 触达新文件 | `bilingual.json` 只存 ≤200 字/条的对照片段，不存整篇译文；新增断言扫描该文件不得包含连续 >200 字的非段落文本 |
| 监听范围（4.3.1） | 不触及 | 未新增监听端口或进程；增强复用既有 `urllib` 客户端 |
| 路径穿越（4.3.3） | 触达新路径 | `bilingual.json` 由 `paths.paper_dir` 派生；词条接口不接受路径参数 |
| 凭证不外泄（4.3.12） | 触达新外发路径 | 增强载荷只含问题文本与 ≤16 条必要术语；`lexicon_change` 与 QARecord 均不含凭证；日志只记字数与码 |
| 零第三方依赖（4.6.3） | 不触及 | 语言判定、词表、对照抽取、融合、增强全部为标准库 + 本地模块；内置词条以 Python 常量交付（无数据包、无下载、无嵌入模型） |
| 卡片落盘后可见（5.3.1-15） | 不触及 | 卡片生成不读词表；词表变更不触发卡片失效（6.11-8） |

## 2.7 跨语言概念问答（增量，对应 spec 5.2A / 6.11）

> 本章为增量章节，编号接续 2.6，不修改上文任何既有章节的编号与结论。凡与 2.1.3.3 同语言路径冲突之处，**一律以 2.1.3.3 为基线**：跨语言能力只能"旁路叠加"，不得替换、放宽或收紧同语言判据。

### 2.7.0 设计边界、固定参数与需求映射

#### 2.7.0.1 设计边界

| 边界 | 结论 | 理由 |
| --- | --- | --- |
| 运行形态 | 仍是**单一 Python 进程**，同端口、回环监听；不新增服务、不新增端口 | 沿用 2.1.1 与 spec 4.6.5 |
| 依赖 | 仅 Python 标准库 + 项目内模块；**不引入**翻译 API、跨语言嵌入模型、词典数据包 | spec 5.2A-7、5.2A-23、4.6.3 |
| 数据外发 | 默认零外发；唯一外发通道是既有模型客户端，且受"已配置 ∧ 离线关闭 ∧ 用户主动启用"三重门控 | spec 5.2A-10、4.3.5 |
| 语义能力 | 不做句级翻译、不做语义相似度；用**术语级映射 + 论文内对照 + 结构/锚点先验**替代 | spec 5.2A-23(a)–(e) |
| 证据强度 | 术语对应关系**不是命中依据**；命中必须有通过引用校验的原文摘录 | spec 5.2A-13 |
| 展示诚实性 | 能力级别、词表规模、桥接来源、原文语言必须可见；不可实现项必须明确列为不支持 | spec 5.2A-8/17/18/23 |

#### 2.7.0.2 spec 固定参数（变更需回需求阶段）

> 下表数值全部取自 spec 现文，本设计**不放宽、不收紧**。任何调整必须先修改 `spec.md` 对应条目，再回本设计更新。

| 参数 | 固定取值 | spec 依据 | 设计落点 |
| --- | --- | --- | --- |
| 在线增强默认状态 | 关闭（用户主动启用才生效） | 5.2A-10 | 2.7.6.1 |
| 在线增强超时 | 8000 ms，超出即降级 | 5.2A-11、5.2A-20 | 2.7.6.3 |
| 单次外发上限 | ≤3000 字（问题 + 必要术语；与辅助理解共享） | 5.2A-10、4.3.11、6.11-9 | 2.7.6.2 |
| 扩展词项上限 | ≤32 个，超出按优先级截断 | 5.2A-20 | 2.7.5.1 |
| 内置词条 | ≤2000 条 | 6.11-6 | 2.7.2.2 |
| 用户扩充词条 | ≤2000 条，**本期纳入维护** | 6.11-6、5.2A-21 | 2.7.2.2、2.7.10 |
| 单侧词条长度 | ≤40 字符；英文侧 ≤8 个表述 | 6.11-3 | 2.7.2.1 |
| 摘录长度 | 单条 ≤200 字，单次累计 ≤800 字，引用 ≤20 条 | 5.2.1-10、6.4-6、5.2A-22 | 2.7.5.3、2.7.7.2 |
| 离线检索时限 | 整体 ≤3 s（p95），服务端 ≤1.5 s | 5.2A-20、4.1.8 | 2.7.12 |
| 在线时限 | 首段 ≤5 s，完整 ≤15 s（p95） | 5.2A-20、4.1.9 | 2.7.12 |
| 离线命中率 | 双向 top-1 ≥60%，其中词表覆盖题 ≥80% | 5.2A-24 | 2.7.15 |
| 在线命中率 | top-1 ≥85% | 5.2A-24 | 2.7.15 |
| 双向偏差 | ≤20 个百分点 | 5.2A-5 | 2.7.15 |
| 未命中声明 | 未命中题 100% 输出语言能力声明，0 条编造 | 5.2A-9、5.2A-24 | 2.7.7.3 |
| 未命中声明必含统计 | 已检索论文数、总页数、当前术语表词条数 | 5.2A-9 | 2.7.7.3 |
| 同语言回归 | top-1 不低于引入前基线，`out_of_scope` 不增加 | 5.2A-6 | 2.7.5.2、2.7.15 |

#### 2.7.0.3 需求条目 → 设计落点映射

| spec 条目 | 要求要点 | 设计落点 |
| --- | --- | --- |
| 5.2A-1 | 提问主语言判定（仅凭问题文本；混合差 ≤10% 按中文） | 2.7.4.1 |
| 5.2A-2 | 显式语言指定优先；拒绝整篇/整节翻译 | 2.7.4.1、2.7.7.1 |
| 5.2A-3 | 提问域不变；论文主语言来自解析结果；混排论文允许另一种语言片段命中 | 2.7.4.2、2.7.5.2 |
| 5.2A-4 | 框架文本语言与摘录语言分离；逐条标注原文语言 | 2.7.7.1、2.7.7.2 |
| 5.2A-5 | 三场景同一入口、无需模式切换；双向偏差 ≤20pp | 2.7.1.3、2.7.15 |
| 5.2A-6 | 同语言不回归（范围、阈值、口径不变） | 2.7.5.2、2.6.4 增量论证 |
| 5.2A-7 | 离线手段白名单 (a)–(d)；无对外请求 | 2.7.1.1、2.7.5.1、2.7.4.3 |
| 5.2A-8 | 离线能力上限声明；不得以逐词直译冒充命中 | 2.7.8、2.7.7.3 |
| 5.2A-9 | 离线未命中必须解释语言限制并给三项统计 | 2.7.7.3 |
| 5.2A-10 | 在线增强四条件、外发 ≤3000、可随时关闭 | 2.7.6.1、2.7.6.2 |
| 5.2A-11 | 增强失败降级、`degraded=true`、不阻断 | 2.7.6.3、2.7.8 |
| 5.2A-12 | 增强产物只能用于检索，不得进入正文/摘录 | 2.7.6.4 |
| 5.2A-13 | 命中需至少一条通过校验的摘录；记录命中方式 | 2.7.5.3 |
| 5.2A-14 | 引用校验标准不降低；逐字子串 | 2.7.5.3、2.1.3.6 |
| 5.2A-15 | 禁止跨语言编造；数值须在原文出现 | 2.7.7.2、2.7.9 |
| 5.2A-16 | 多论文/混排批次按论文分组并标注语言与命中方式 | 2.7.7.2 |
| 5.2A-17 | 术语桥接标注"术语桥接（非原文）"，区分来源 | 2.7.7.2 |
| 5.2A-18 | 能力级别、词表规模、生效范围持续可见 | 2.7.8、2.7.11 |
| 5.2A-19 | 留痕：提问语言、论文语言、命中方式、桥接来源、降级、外发字数 | 2.7.9、2.7.2.5 |
| 5.2A-20 | 性能预算与 32 词项上限，禁止重复全量扫描 | 2.7.12 |
| 5.2A-21 | 用户词条维护、即时生效、不回溯历史 | 2.7.2.1–2.7.2.3、2.7.10 |
| 5.2A-22 | 禁止用于翻译；引用性内容不超既有长度上限 | 2.7.7.1、2.7.7.2 |
| 5.2A-23 | 不可行项与可接受替代 (a)–(e) | 2.7.0.1、2.7.4.3 |
| 5.2A-24 | 人工标注集与指标口径 | 2.7.15 |
| 6.11-1–10 | 词条标识/语言对/取值/来源/生效范围/规模/留痕/不回溯/外发/展示 | 2.7.2.1–2.7.2.4、2.7.10 |

### 2.7.1 模块划分与职责

#### 2.7.1.1 组件视图

```plantuml
@startuml
skinparam componentStyle rectangle
skinparam shadowing false
package "前端（原生 ES Module）" {
  [views/qa.js]
  [views/lexicon.js]
  [views/settings.js]
  [components/citation.js]
}
package "web 层" {
  [handler: /qa]
  [handler: /capabilities]
  [handler: /settings/lexicon]
}
package "app 层（编排 + IO 边界）" {
  [qa_service]
  [crosslingual_service]
  [lexicon_service]
  [capability_service]
  [config_service]
}
package "core 层（纯函数，无 IO）" {
  [core/lang.py]
  [core/lexicon/builtin.py]
  [core/lexicon/matcher.py]
  [core/crosslingual/align.py]
  [core/crosslingual/expand.py]
  [core/crosslingual/fuse.py]
  [core/crosslingual/notice.py]
  [core/retrieval/*]
  [core/anchor.py]
}
package "infra 层" {
  [store: atomic/jsonio/jsonl]
  [writer: WRITER]
  [llm_client]
}
[views/qa.js] --> [handler: /qa]
[views/lexicon.js] --> [handler: /settings/lexicon]
[views/settings.js] --> [handler: /capabilities]
[handler: /qa] --> [qa_service]
[handler: /capabilities] --> [capability_service]
[handler: /settings/lexicon] --> [lexicon_service]
[qa_service] --> [crosslingual_service]
[qa_service] --> [core/anchor.py]
[qa_service] --> [core/retrieval/*]
[crosslingual_service] --> [core/lang.py]
[crosslingual_service] --> [core/lexicon/matcher.py]
[crosslingual_service] --> [core/crosslingual/align.py]
[crosslingual_service] --> [core/crosslingual/expand.py]
[crosslingual_service] --> [core/crosslingual/fuse.py]
[crosslingual_service] --> [core/crosslingual/notice.py]
[crosslingual_service] --> [llm_client] : 仅四条件成立（≤3000 字，8 s）
[lexicon_service] --> [core/lexicon/builtin.py]
[lexicon_service] --> [store: atomic/jsonio/jsonl]
[lexicon_service] --> [writer: WRITER]
[capability_service] --> [config_service]
[capability_service] --> [lexicon_service]
[llm_client] --> [外部模型服务] : 唯一外发方向
note bottom of [core 层（纯函数，无 IO）] : 纯函数层不落盘、不发请求，便于单测与不回归对照
@enduml
```

#### 2.7.1.2 职责与落点

| 职责 | 落点 | 输入 | 输出 | 失败行为 |
| --- | --- | --- | --- | --- |
| 语言判定（提问 / 论文 / 段落） | `core/lang.py` | 文本 | `LangDecision(q_lang, answer_lang, ratio, overridden)` | 无法判定返回 `undetermined`，不抛异常 |
| 内置词条 | `core/lexicon/builtin.py` | 无 | ≤2000 条常量词条（按领域分组，`source=builtin`） | 加载即校验；非法条目在测试期即失败 |
| 词条匹配（双向、最长匹配） | `core/lexicon/matcher.py` | 问题文本 + 词表快照 | 命中词条 + 匹配位置 + 方向 | 无命中返回空列表 |
| 词条持久化与留痕 | `app/lexicon_service.py` | 词条增删改查 | `config/lexicon.json` 原子写 + `lexicon_change` | `E_WRITE_FAILED`；内存快照不更新 |
| 论文内对照抽取 | `core/crosslingual/align.py` | 段落 + 页数 | `BilingualAlignment` | 返回 `absent`/`partial`，**不抛异常** |
| 扩展词项构造与配额截断 | `core/crosslingual/expand.py` | 问题 + 词表 + 对照 + 锚点 + 增强词 | 有序词项（≤32）+ 来源标签 + `truncated` | 超限截断并如实标注 |
| 融合打分与命中方式判定 | `core/crosslingual/fuse.py` | 主通道分数 + 桥接通道分数 | 融合分数 + `hit_mode` + `bridge_source` | 无桥接证据时不产生跨语言分数 |
| 框架文本与语言能力声明 | `core/crosslingual/notice.py` | 语言 + 统计 + 模式 | 提问语言框架文本 | 模板缺失时回退中文并记诊断码 |
| 在线增强 | `infra/llm_client.py`（新增 `enhance_terms`） | 问题 + 必要术语 | 扩展词项列表 | 超时/未授权/不可解析 → 抛 `AppError` 由编排层降级 |
| 问答编排 | `app/qa_service.py` | 问题 + 提问域 | 跨语言回答 + 留痕 | 任一步失败只降级本次能力，不终止问答 |
| 能力级别派生 | `app/capability_service.py` | 离线开关 + 模型状态 + 增强开关 + 词表统计 | `offline_limited`/`online_enhanced` + 原因子码 | 配置损坏按最保守能力返回 |
| 术语表接口与视图 | `app/lexicon_service.py` + `static/js/views/lexicon.js` | 词条 CRUD | 词条列表/统计/版本 | 复用既有错误码 + `detail.sub` |

**分层约束**：`core` 层全部为纯函数，不 import `infra`（与既有 `core/anchor.py`、`core/retrieval/*` 一致）；所有落盘与网络集中在 `app` / `infra`，保证跨语言逻辑可用内存固件做单元测试，也让"同语言不回归"可用对照实验证明。

#### 2.7.1.3 三种场景的统一入口与判定主流程

用户不需要选择语言或模式；同一 `POST /api/v1/batches/{bid}/qa` 入口按下列流程分派（spec 5.2A-5）。

```plantuml
@startuml
skinparam shadowing false
skinparam activity
start
:接收问题（1–500 字）+ 提问域;
:既有校验：长度 / 拒答意图 / 提问域解析;
:detect_lang(question) → q_lang、answer_lang;
note right: 仅依据问题文本自身\n不读界面语言、历史提问、论文语言
if (q_lang = undetermined?) then (是)
  :仅用语言无关锚点检索\n回答语言 = 界面默认中文;
else (已判定)
endif
:读取提问域论文主语言 + 段落语言;
if (提问语言 = 全部论文主语言?) then (是)
  :既有主通道（2.1.3.3）\nbridge=None，逐位不变;
else (跨语言)
  :构造桥接词项：术语表 → 论文内对照 → 锚点;
  if (增强四条件全部成立?) then (是)
    :增强请求（≤3000 字，8 s 预算）;
    if (返回可解析?) then (是)
      :并入扩展词项（总量 ≤32）;
    else (超时 / 未授权 / 不可解析)
      :degraded_reason = cross_lingual_enhance\n改用离线手段，不重试;
    endif
  endif
  :单遍 rank(..., bridge=) 融合打分;
endif
:候选段落 → 截取摘录（≤200 字）→ anchor.verify;
if (无一条 verified?) then (是)
  :determination = out_of_scope;
  if (本次为跨语言?) then (是)
    :language_notice（论文数 / 页数 / 词条数）;
  endif
else (存在 verified)
  :按论文分组（同语言优先）+ 命中方式 + 原文语言;
  :框架文本按 answer_lang 组装（模板成对）;
endif
:写 QARecord（语言 / 命中方式 / 桥接来源 / degraded / 外发字数）;
:返回（含能力级别、模式标识、语言能力声明）;
stop
@enduml
```

**说明**：

- 分支判定以"论文主语言集合"而非单篇为单位：混合语言批次会**同时**走主通道与桥接通道，但同一段落只产生一条结果（2.7.5.2 不变量 I6）；
- 语言判定失败（`undetermined`）不视为错误，按锚点检索并在 `notice` 中说明（5.2A.3-9）；
- 全流程无"用户选择模式"步骤，仅有的模式差异来自配置派生（2.7.8）。

### 2.7.2 数据结构

#### 2.7.2.1 领域对象（增量部分）

```plantuml
@startuml
skinparam classAttributeIconSize 0
skinparam shadowing false

class Lexicon {
  version : int
  builtin_count : int
  user_count : int
  snapshot() : LexiconSnapshot
}

class LexiconEntry {
  entry_id : string
  zh : string
  en : string[]
  source : builtin | user | paper
  scope : global | paper_id
  note : string
  created_at : datetime
  updated_at : datetime
}

class LexiconChange {
  entry_id : string
  action : create | update | delete
  source : string
  before : object
  after : object
  occurred_at : datetime
  actor : user | system
}

class BilingualAlignment {
  paper_id : string
  paper_version : int
  status : present | partial | absent
  term_count : int
  parallel_count : int
  extracted_at : datetime
}

class BilingualTerm {
  zh : string
  en : string[]
  source : keyword | gloss | caption
  page : int
  para : int
  confidence : float
}

class BilingualParallel {
  zh_text : string
  en_text : string
  source : title | abstract
  page : int
  para : int
  confidence : float
}

class LangDecision {
  q_lang : zh | en | mixed | undetermined
  answer_lang : zh | en
  ratio : float
  overridden : boolean
}

class HitEvidence {
  paper_id : string
  hit_mode : same_lang | lexicon | paper_parallel | online_enhance
  bridge_source : builtin | user | paper_parallel | online_enhance | anchor
  terms : object[]
  confidence : float
}

Lexicon "1" *-- "0..2000" LexiconEntry : 内置（builtin）
Lexicon "1" *-- "0..2000" LexiconEntry : 用户（user）
BilingualAlignment "1" *-- "0..200" BilingualTerm
BilingualAlignment "1" *-- "0..50" BilingualParallel
LexiconChange ..> LexiconEntry : 记录变更前后值
LangDecision ..> HitEvidence : 决定桥接方向
@enduml
```

> 类图只列增量对象；`QARecord`、`Paper`、`Paragraph` 的既有定义见 2.3.2，增量字段见 2.7.2.5。

#### 2.7.2.2 术语表：三类来源与持久化

**三类来源的边界**（spec 6.11-4/5）：

| 来源 | `source` | 生效范围 | 持久化位置 | 上限 | 优先级 |
| --- | --- | --- | --- | --- | --- |
| 内置词条 | `builtin` | 全部批次 | `core/lexicon/builtin.py`（随代码交付，**不写入数据目录**） | 2000 | 中 |
| 用户扩充 | `user` | 全部批次 | `data/config/lexicon.json` | 2000 | 高（覆盖同名内置词条，展示时标"用户词条"） |
| 论文内对照 | `paper` | **仅来源论文** | `data/batches/<bid>/papers/<pid>/bilingual.json` | 200 术语对 / 50 句对 | 低（不得跨论文引用） |

**为什么内置词条用 Python 常量而非 JSON 数据文件**：一是交付物零构建、复制即运行，常量随模块导入即用，不依赖工作区状态；二是备份/导入不会引入"词表版本漂移"（6.11-8 变更不回溯）；三是内置词条需要与代码评审一起演进，放在源文件更可审计。代价是用户不能直接编辑内置词条，因此提供"用户词条覆盖"机制。

**`config/lexicon.json` 结构**（`format_version: 1`，经 `infra/store/atomic.py` 原子替换，`WRITER.run_sync` 串行写入）：

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| `format_version` | int | 恒为 1；未来升级在此判定 |
| `version` | int | 从 1 单调递增，每次成功变更 +1；请求级快照版本 |
| `next_seq` | int | `entry_id` 序号来源，保证不复用（6.11-1） |
| `entries[]` | `LexiconEntry[]` | 仅 `source=user`；≤2000 |
| `updated_at` | string | 最近变更时间（ISO 8601，秒精度） |

**加载与失效**：进程内维护 `LexiconSnapshot`（`version` + zh→`entry` 哈希 + en→`entry` 哈希 + 有序列表）；失效条件为"配置版本号变化 ∨ 文件 mtime 变化"；一次问答只读一次快照，保证同一次回答内词表一致（可复现）。冷加载预算 ≤20 ms（4000 条规模），常驻内存约 1–2 MB。

**词条校验规则**（写入前逐条执行，失败即整体拒绝）：

| 规则 | 判据 | 违反时 |
| --- | --- | --- |
| 双侧非空 | `zh.strip()` 非空 且 `en` 至少 1 项 | `E_FIELD_INVALID` + `LEXICON_EMPTY` |
| 单侧长度 | `len(zh) ≤ 40`；`len(en[i]) ≤ 40`；`len(en) ≤ 8` | `LEXICON_LEN` |
| 语言对匹配 | zh 侧含 CJK；en 侧不含 CJK | `LEXICON_LANG_PAIR` |
| 去重 | 同 zh 归一化键已有用户词条 → 视为"修改"而非新增 | 合并 `en` 集合并留痕 |
| 上限 | 用户词条 < 2000 | `LEXICON_FULL` |
| 冲突 | 与内置词条同 `zh` | 允许保存，标记 `shadowed_builtin`，桥接说明标"用户词条" |

#### 2.7.2.3 变更留痕格式

`data/config/lexicon-changes.jsonl`（`infra/store/jsonl.append_line`，每行一条，保留最近 5000 条，超出时重写保留尾部）：

| 字段 | 说明 |
| --- | --- |
| `type` | 恒为 `lexicon_change` |
| `entry_id` | 词条标识 |
| `action` | `create`/`update`/`delete` |
| `source` | 词条来源（`user`），便于回溯"谁改的" |
| `before` / `after` | 变更前后值（`{zh, en[]}`）；删除时 `after=null` |
| `occurred_at` | 变更时间（秒精度） |
| `actor` | `user`/`system`（内置词表随版本升级时用 `system`） |
| `request_id` | 请求标识，便于与日志对账 |

**约束**：留痕**不记录**模型返回内容、凭证、论文正文（6.9-6、4.3.10）；留痕写入与词表写入同一 `WRITER` 任务内完成，避免"词表已变但留痕丢失"。

#### 2.7.2.4 论文内双语对照的结构与生命周期

**结构**（`bilingual.json`，单文件 ≤1 MB）：

| 字段 | 类型 | 约束 | 用途 |
| --- | --- | --- | --- |
| `format_version` | int | 1 | 兼容演进 |
| `paper_id` / `paper_version` | string / int | 与 `meta.json` 一致 | 版本绑定；不匹配即视为失效 |
| `status` | enum | `present`/`partial`/`absent` | 能力声明与降级依据（5.2A.3-2） |
| `terms[]` | `BilingualTerm[]` | ≤200；`confidence` 按来源赋值 | 术语级桥接（仅本论文生效） |
| `parallel[]` | `BilingualParallel[]` | ≤50；每侧 ≤200 字 | 句对级先验（**不直接充当摘录**） |
| `by_source` | object | `{keyword,gloss,caption,title,abstract}` 计数 | 供接口 38 展示与评测 |
| `extracted_at` | string | ISO 8601 | 复现 |

**生命周期**：

1. 解析流水线在段落分片落盘之后、`batch.json` 置 `readable` 之前生成（保证"可提问"时对照已就绪，与 2.1.3.2 的"状态即数据完整性承诺"一致）；
2. 重新解析时整体重建，`paper_version` 递增；旧文件被原子替换，不保留历史（对照可由原文重建，无需版本留存）；
3. 论文移除/批次删除时随论文目录一并删除（沿既有失效规则，2.3.2"失效判定与一致性规则"）；
4. 文件损坏时按 `absent` 处理并记诊断码，**不**把论文置为不可提问（对照是增强能力，不是提问前提）。

#### 2.7.2.5 `QARecord` 增量字段与向后兼容

| 字段 | 类型 | 说明 | 旧记录缺失时 |
| --- | --- | --- | --- |
| `q_lang` | `zh`/`en`/`mixed`/`undetermined` | 提问主语言 | 前端显示"未记录"；评测按问题文本重算并标注 |
| `answer_lang` | `zh`/`en` | 框架文本语言（显式指定时与 `q_lang` 不同） | 回退 `q_lang`，再回退 `zh` |
| `scope_langs` | `{paper_id: zh\|en\|mixed\|other}` | 提问域内各论文语言 | 回退 `null` |
| `hit_mode_by_paper` | `{paper_id: enum}` | 命中方式（四类） | 回退 `same_lang` |
| `bridge_source` | enum | 桥接来源（`builtin`/`user`/`paper_parallel`/`online_enhance`/`anchor`）；同语言命中为 `null` | 回退 `null` |
| `degraded_reason` | string\|null | `cross_lingual_enhance`（与辅助理解的 `assist` 降级分别记录） | 回退 `null` |
| `outbound` | `{assist_chars, enhance_chars}` | 外发字数，两者之和 ≤3000（4.3.11） | 回退 `{0,0}`；既有 `prompt_chars` 保持不变 |
| `lexicon_version` | int | 本次使用的词表版本快照 | 回退 `null`（表示"不可复现"） |
| `enhance` | `{used, ok, duration_ms, code}` | 增强调用结果（**不含正文**） | 回退 `null` |

**兼容策略**：所有增量字段均可选，写入时 `format_version` 保持批次记录格式不变；读取路径一律"缺失即回退默认值"，因此历史记录无需迁移、无需重写（6.11-8、5.2A-21）。记录单条仍 ≤20 KB，为此**不写入**术语对、句对与候选段落，只写计数与来源（6.5-10）。

### 2.7.3 论文内双语对照的抽取

#### 2.7.3.1 抽取时机与执行位置

| 项 | 设计 |
| --- | --- |
| 触发点 | 解析流水线的 `_finish` 阶段：段落分片已落盘、`index.json` 已写好、`batch.json` 尚未置 `readable` |
| 执行位置 | `core/crosslingual/align.py`（纯函数，输入段落列表，输出 `BilingualAlignment`）；由 `app/ingest_service.py` 调用并落盘 |
| 落盘 | `repo.save_alignment(bid, pid, alignment)`，经 `WRITER.run_sync` + `atomic_write_bytes`（与段落分片同一写者，避免并发覆盖） |
| 时限 | 单篇 ≤1.5 s（≤100 页）/ ≤4 s（101–300 页），计入既有解析预算（4.1.5/4.1.6）内，不额外增加总时长上限 |
| 幂等 | 同一 `paper_version` 重复生成结果一致（纯规则，无随机、无时间依赖）；重新解析时 `paper_version` 变化 → 整体重建 |
| 失败隔离 | 任何异常在编排层被捕获，`alignment.status=absent` + 记录 `alignment_error`，**不改变论文状态、不阻断入库** |

**为什么放在解析末期而不是按需抽取**：按需抽取会让首次跨语言提问承担额外 IO 与 CPU（可能突破 1.5 s 服务端预算），且"论文内对照是否存在"必须在入库后即可见（接口 38 与能力声明）。放在解析末期可复用当次解析的段落内存副本，避免二次读盘。

#### 2.7.3.2 来源优先级与识别规则

| 优先级 | 来源（`source`） | 识别规则 | 产出类型 | 置信度 | 单篇上限 |
| --- | --- | --- | --- | --- | --- |
| 1 | 术语括注 `gloss` | 同一段落内出现"中文术语（English）"或"English（中文术语）"形态：括号内容 ≤40 字符、单侧含 CJK 且另一侧不含 CJK、两侧间距 ≤80 字；中英两侧均须非停用词 | `BilingualTerm` | 0.9 | 计 200 总额 |
| 2 | 关键词 `keyword` | `关键词`/`关键字`/`Keywords` 引导的连续 1–3 段，按 `；;，,、` 切分；中英各一组，按出现顺序配对（数量差 ≤1，超出部分丢弃） | `BilingualTerm` | 0.8 | 计 200 总额 |
| 3 | 图表题注 `caption` | `表 N`/`Table N`、`图 N`/`Figure N`/`Fig. N` 题注行；按编号相同对齐中英两行（同页或相邻页），题注长度 ≤200 字 | `BilingualTerm` | 0.7 | 计 200 总额 |
| 4 | 标题 `title` | 首页前 3 段内连续两段：一段 CJK 占比 ≥0.6、另一段拉丁占比 ≥0.6；两段长度 ≤200 字、词数比在 0.5–2.0 之间 | `BilingualParallel` | 0.65 | 计 50 总额 |
| 5 | 双语摘要 `abstract` | `摘要`/`Abstract` 引导段与其对应另一种语言段落（同页或相邻页、段序相邻 ≤3），两侧长度均 ≥40 字 | `BilingualParallel` | 0.6 | 计 50 总额 |

**抽取统一规则**：

1. **必须可定位**：每个术语对/句对必须携带来源 `page`/`para`，否则丢弃（无定位的对照无法服务引用校验，也无法复现）；
2. **不去重原文**：同一 `zh` 键多来源命中时保留置信度最高者，其余记入 `alternatives`（≤2 条，仅用于内部择优，不对外）；
3. **中文侧归一**：全角/半角、繁简不做转换（避免引入未声明的转换能力），仅做空白归一；
4. **术语级与句级严格分离**：`title`/`abstract` 只产出**句对**，句对**不得**直接作为摘录、不得整句映射为命中依据；句对仅用于（a）在该论文范围内派生候选词项、（b）作为"论文内双语对照"桥接的辅助证据；
5. **句对派生词项的约束**：从平行句对派生词项时，只保留"两侧同时出现、且至少一侧为数字/缩写/指标名/长度 ≥4 的实词"，且每对最多派生 4 个词项；派生词项的置信度固定 0.55，低于术语级（0.7–0.9）；
6. **上限与截断**：术语对按置信度降序保留前 200 条，句对保留前 50 条；超出部分丢弃并在 `by_source` 中记 `dropped` 计数；
7. **禁止越界**：不得从参考文献、页眉页脚、公式块中抽取；不得跨论文合并对照（6.11-5）。

#### 2.7.3.3 抽取失败与部分可用

| 情形 | `status` | 检索侧行为 | 用户可见（仅未命中时） |
| --- | --- | --- | --- |
| 5 类来源均无命中（纯单语论文） | `absent` | 仅用术语表与锚点；语言不一致且术语表未覆盖 → 未命中 | "该论文为纯英文且无中英对照，离线跨语言仅能依据术语表"（5.2A.3-2） |
| 仅命中标题/摘要句对 | `partial` | 句对派生词项置信度低，仅作补充召回，不单独构成命中证据 | 不单独提示；能力级别仍为"离线有限" |
| 命中术语对但数量 <3 | `partial` | 正常参与桥接 | — |
| 抽取过程中异常 | `absent` | 同第一行 | 同名提示 + 能力说明 |

**关键约束**：`absent` 不改变论文的"可提问"状态，也不改变同语言检索结果（同语言路径根本不读 `bilingual.json`）；因此该失败不会造成 5.2A-6 意义上的回归。

### 2.7.4 语言判定与语言无关锚点

#### 2.7.4.1 提问主语言判定

判定只使用问题文本自身的字符构成（5.2A-1），输入为归一化空白后的 `question`：

| 步骤 | 规则 | 输出 |
| --- | --- | --- |
| 1 计数 | `c` = CJK 字符数（U+4E00–U+9FFF 及扩展 A）；`l` = 拉丁字母数（`A–Za–z`）；数字、标点、符号、公式一律不计 | `c`、`l` |
| 2 空判 | `c + l = 0`（如"F1?"、"2024"、"α=0.05" 这类以数字/符号为主的问题） | `undetermined`（按 5.2A.3-9 走锚点） |
| 3 单语判 | `c / (c + l) ≥ 0.7` → `zh`；`≤ 0.3` → `en` | `zh`/`en` |
| 4 混合判 | `0.3 < c/(c+l) < 0.7` 时，若两语言占比之差 `\|c−l\|/(c+l) ≤ 0.10` → `zh`（spec 5.2A-1 明确"相差不超过 10% 按中文处理"）；否则取占比更高的一方 | `zh`/`en`，并置 `is_mixed=true` |
| 5 显式指定 | 识别"用英文回答/以英文作答/英文回复/answer in English/in English please"等固定短语（中英各若干），命中则 `answer_lang` 覆盖为指定语言，`overridden=true` | `answer_lang` |
| 6 拒答检查 | 同时命中"翻译整篇/整节/大段原文/全文翻译"类短语 → 沿用 `E_OUT_OF_SCOPE`（5.2.1-9、5.2A-22），不进入跨语言流程 | — |

**口径说明**：

- 第 4 步把 `mixed` 收敛为 `zh`/`en` 两个**主语言**，`q_lang` 保留 `mixed` 供留痕与评测（同一问题在不同论文上的"是否跨语言"仍按主语言比较），避免"混合语言问题无主语言"导致流程分叉；
- 显式指定只影响**框架文本语言**，绝不改变摘录语言（5.2A-2/4）；
- 判定为纯函数（同输入同输出），可被留痕复现；不使用任何统计模型或外部词典。

#### 2.7.4.2 论文主语言与段落语言

| 层级 | 判定方式 | 取值 | 与现状的关系 |
| --- | --- | --- | --- |
| 论文主语言 | 全篇抽样：首页前 3 段 + 每 20 页取该页首段 + 末页首段，合计字符 ≤20000；按 2.7.4.1 步骤 1–4 计算 | `zh`/`en`/`mixed`/`other` | 现状仅取前 10 段（`core/pdfread/__init__._language`）且无 `mixed`；**保持既有 `zh/en/other` 取值含义不变**，新增 `mixed` 仅在"两种语言各 ≥30% 且差 ≤10%"时给出 |
| 段落语言 | 解析期按段计算并写入 `Paragraph.lang`（可选字段） | `zh`/`en`/`mixed`/`other` | 旧数据无该字段：读取时按段计算并缓存于请求上下文（不落盘、不回写旧数据） |
| 批次语言分布 | 由提问域内论文语言聚合 | `{zh: n, en: m, mixed: k}` | 用于"离线未命中"提示与分组展示 |

**混排论文的检索约束**（5.2A-3、5.2A.3-10）：

- 论文主语言为 `mixed` 时，其段落允许被任一语言的词项命中；
- 段落主语言与提问主语言不一致时，才允许桥接通道计分（2.7.5.2 不变量 I2）；
- 同一 `(paper_id, page, para)` 在一次回答中只出现一次；若同时被主通道与桥接通道命中，取**分数更高者**并记录该分数对应的命中方式（避免同一段出现两条结果）。

#### 2.7.4.3 语言无关锚点

| 锚点类型 | 识别规则（与既有 `core/retrieval/tokenize.py` 的数字规则对齐） | 示例 | 检索价值 |
| --- | --- | --- | --- |
| 数值 | 整数/小数/区间/百分比，原样保留 | `92.3%`、`0.85`、`10–20` | 跨语言最稳的强锚点（5.2A-23c） |
| 指标名 | 白名单：`F1`、`BLEU`、`ROUGE`、`mAP`、`PSNR`、`SSIM`、`accuracy`、`recall`、`precision`、`AUC` | `F1` | 指标名在英文论文中通常保持英文缩写 |
| 模型/方法名 | 首字母大写且含数字或连字符的连续词（`GPT-4`、`ResNet-50`、`ViT-B/16`） | `GPT-4` | 专名跨语言不译 |
| 缩写 | 连续大写字母 2–6 位（`DOI`、`LLM`、`RAG`） | `RAG` | 常在原语言中保留 |
| DOI | 既有 `10.\d{4,9}/…` 模式（与 `meta_service` 一致） | `10.1145/…` | 可精确定位元数据段 |

**使用约束**：

1. 锚点词项**不做跨语言映射、不做词干化、不改写**，原样进入检索词项集合；
2. 锚点词项**计入 32 上限**（配额见 2.7.5.1），因为锚点会显著提升召回精度，优先级高于在线增强；
3. 锚点命中且提问语言与段落语言不一致时，`hit_mode` 按 `same_lang` 归类（"字面一致"等价于同语言匹配），`bridge_source` 记 `anchor`，并在回答中标注"按数字／缩写锚点检索"（5.2A.3-9）；**不新增 spec 未定义的命中方式取值**；
4. 纯锚点问题（`undetermined`）不触发术语表查询，避免无意义的词表全表扫描。

### 2.7.5 检索扩展与打分融合

#### 2.7.5.1 扩展词项的构造、配额与截断

```plantuml
@startuml
skinparam shadowing false
start
:问题文本 + 主语言 q_lang;
:主通道词项 = terms(question)\n（既有分词，完全不变）;
if (需要跨语言?) then (是)
  :术语表最长匹配（用户 → 内置）;
  :论文内对照匹配（逐篇，仅该篇生效）;
  :语言无关锚点抽取;
  if (增强可用且本次启用?) then (是)
    :增强返回词项（已过滤、已解析）;
  endif
  :按来源配额与优先级排序;
  :截断至 32（超限置 truncated=true）;
else (否)
  :无桥接词项;
endif
:输出有序词项 + 每项来源标签;
stop
@enduml
```

| 来源 | 单次配额 | 排序优先级 | 备注 |
| --- | --- | --- | --- |
| 用户词条（`user`） | 8 | 1（最高） | 用户显式维护，可信度最高（5.2A-17 标来源） |
| 内置词条（`builtin`） | 12 | 2 | 覆盖通用学术概念 |
| 论文内对照（`paper`） | 6 | 3 | 仅对来源论文生效（6.11-5） |
| 语言无关锚点（`anchor`） | 4 | 4 | 精度高、天然跨语言 |
| 在线增强（`enhance`） | 6 | 5（最低） | 不可离线复现，故排最后 |
| **硬上限** | **32** | — | 超限时**从最低优先级开始截断**（先增强 → 再论文内对照 → 再内置 → 最后锚点，用户词条最后才截） |

**截断与标注**：发生截断时响应置 `cross_lingual.truncated=true`，并在 `notice` 中说明"已按扩展上限截断跨语言检索词"（5.2A.3-8）；截断只影响召回广度，不影响阈值与引用校验。

**为什么用固定配额而不是"全局按分数排序"**：按分数排序会让高频通用词（内置"方法/结果"）挤掉低频但精确的用户词条与锚点，直接拉低 top-1；固定配额保证五类证据都能进入候选，代价是极端情况下浪费少量名额。

#### 2.7.5.2 同语言不回归的六条不变量

| 编号 | 不变量 | 实现方式 | 违反后果 |
| --- | --- | --- | --- |
| I1 | 同语言词项集合与既有完全一致 | 主通道仍调用 `terms(question)`，不并入任何桥接词 | 召回漂移 |
| I2 | 桥接通道只对"段落语言 ≠ 提问语言"的段落计分 | 融合时逐段比较 `Paragraph.lang` 与 `q_lang`；相等则桥接分恒为 0 | 同语言段落被"跨语言命中"污染 |
| I3 | 同语言分数只增不减 | 最终分 = 主通道分 + β × 桥接分（β=0.35），主通道分不乘任何系数 | 同语言强命中被挤到后面（5.2A-6） |
| I4 | 阈值、top-N、摘录上限全部沿用既有值 | `thresholds.RELATIVE_THRESHOLD=0.28`、`TOP_N_PER_PAPER=3`、`MAX_QUOTES=10`、`800` 字不变 | 命中口径变化 |
| I5 | `determination=hit` 仍要求至少一条 `verified=true` 的摘录 | 引用校验在融合之后执行，跨语言不设旁路 | 词表命中冒充命中（5.2A-13） |
| I6 | 同一 `(paper,page,para)` 在一次回答中最多一条结果 | 按 key 去重，保留分数更高者 | 重复展示、累计字数虚高 |

**回归验证方式**（详见 2.7.15）：以"仅主通道（`bridge=None`）"与"主通道 + 桥接"两条路径跑同语言回归集（≥30 题），断言逐题 top-1 定位一致、`out_of_scope` 数量不增；该断言可在纯函数层完成，无需真实模型。

#### 2.7.5.3 命中方式判定顺序与"必须通过引用校验"

**判定顺序**（自上而下，先命中先归类；对应 5.2A-13 的四类取值）：

| 顺序 | 条件 | `hit_mode` | `bridge_source` | 展示文案 |
| --- | --- | --- | --- | --- |
| 1 | 段落语言 = 提问主语言，或锚点字面一致 | `same_lang` | `null`（锚点命中除外，记 `anchor`） | "P1（同语言）" |
| 2 | 贡献最高的命中词项来自用户词条 | `lexicon` | `user` | "P1（跨语言·术语桥接，来源：用户词条）" |
| 3 | 贡献最高的命中词项来自内置词条 | `lexicon` | `builtin` | "P1（跨语言·术语桥接，来源：内置词表）" |
| 4 | 来自论文内对照（术语对或句对派生） | `paper_parallel` | `paper_parallel` | "P1（跨语言·论文内双语对照）" |
| 5 | 来自在线增强扩展词 | `online_enhance` | `online_enhance` | "P1（跨语言·在线增强）" |

**约束**：

- "贡献最高"以该段落中该词项的 IDF 加权贡献计；同分时按上表顺序取靠前者（离线可复现者优先）；
- 一个段落只能有一种 `hit_mode`，但可并列多个桥接词项（展示 ≤3 组，超出不计）；
- **命中门槛**：融合后若该论文下没有任何候选段落通过 `anchor.verify`（2.1.3.6 四项校验），则该论文整体不进入结果；全部论文如此则 `determination=out_of_scope`，并按跨语言规则追加语言能力声明（5.2A-13/14）；
- 校验失败逐条剔除，剔除数 >0 且仍有命中时置 `notice`："部分跨语言结果因无法核对原文被移除"（5.2A.3-5）。

#### 2.7.5.4 打分融合口径

| 因子 | 取值 | 说明 | 依据 |
| --- | --- | --- | --- |
| 主通道分数 | 既有 BM25 变体（`rank.py`） | 词项 IDF、位置/栏目/邻近加权完全不变 | 2.1.3.3、5.2A-6 |
| 桥接通道系数 β | 0.35 | 桥接证据弱于原文同语言匹配，避免"桥接盖过原词" | I3 |
| 来源置信度乘子 | 用户 1.0 / 内置 0.9 / 术语对 0.75 / 句对派生 0.55 / 增强 0.5 | 与 2.7.3.2 的置信度一致，避免两套口径 | 5.2A-17 |
| 命中阈值 | 沿用 0.28（不放宽、不收紧） | 跨语言只是新增候选来源，不改变"算不算命中"的标准 | 5.2A-6、6.11 |
| 每篇 top-N | 沿用 3 | 与既有 `TOP_N_PER_PAPER` 一致 | 2.1.3.3 |
| 摘录/引用上限 | 单条 200 字、累计 800 字、引用 ≤20 条 | 与既有完全一致 | 5.2.1-10、6.4-6 |

**融合公式的文字表述**：段落最终分 = 主通道分 + 0.35 × Σ(桥接词项 IDF 权重 × 来源置信度)；仅当段落语言与提问主语言不等时，第二项才可能非零。该式保证"同语言段落分数不低于引入前"，即 I3 的可计算形式。

### 2.7.6 在线跨语言查询增强（可选、默认关闭）

#### 2.7.6.1 启用门控（四条件同时成立）

| # | 条件 | 判定来源 | 不满足时 | 用户可见 |
| --- | --- | --- | --- | --- |
| 1 | 已配置模型访问 | `config_service.model_config_internal()["enabled"]`（地址存在 + 最近测试成功） | 不发起请求，走离线手段 | 设置页开关置灰 + 原因"未配置或未通过测试" |
| 2 | 离线开关关闭 | `service.offline == false` | 不发起请求，走离线手段 | 原因"离线模式已开启"（5.2A.3-4） |
| 3 | 用户主动启用增强 | `service.cross_lingual_enhance == true`（默认 `false`） | 不发起请求，走离线手段 | 开关关闭状态 + 说明"默认关闭"（5.2A-10） |
| 4 | 本次问答为跨语言 | `q_lang` ≠ 论文语言，或存在语言不一致论文 | 不发起请求（无必要） | — |

**开关落点**：`config/service.json` 新增 `cross_lingual_enhance: false`（`format_version` 不变，缺失即视为 `false`）；写入走既有 `repo.write_json_abs`。关闭增强或开启离线开关时**立即**生效（下一次请求即可见），无需重启（5.2A-10 第三条验收条件）；`config_service.update_settings(offline=true)` 必须**同时**把 `cross_lingual_enhance` 置 `false`，避免"离线已开但增强开关仍亮"的矛盾状态。

#### 2.7.6.2 外发载荷与 3000 字额度

| 字段 | 内容 | 约束 |
| --- | --- | --- |
| `question` | 问题原文 | ≤500 字（既有校验） |
| `terms[]` | 与本次问题匹配的必要术语（最多 16 组），来自用户/内置词表匹配结果 | 每组 ≤80 字；术语内容不得作为主体（6.11-9） |
| 合计 | 序列化后计入 `enhance_chars` | **≤3000 字**，超出即先减 `terms` 再截断问题？**否**：问题不截断（截断会改变检索语义），改为减少 `terms`，仍超限则**放弃本次增强**并降级 |

**禁止外发**：整篇论文、文件名、本机路径、批次全量文本、其他论文内容、术语表全量、凭证（4.3.11、6.9-2、6.11-9）。

**额度共享规则**：同一次问答内，跨语言增强与辅助理解**共享** 3000 字单次外发上限：`enhance_chars + assist_chars ≤ 3000`。若增强已用 X 字，则辅助理解的可用额度为 `3000 − X`；不足时放弃辅助理解并降级为检索摘录（并在 `notice` 说明），而不是突破上限。这是对 4.3.11"单次外发累计不超过 3000 字"的严格解释。

#### 2.7.6.3 8 秒超时与首段预算

| 项 | 设计 | 依据 |
| --- | --- | --- |
| 硬超时 | 8000 ms（连接 ≤2000 ms + 读取 ≤6000 ms 的分段预算，合计不超 8 s） | 5.2A-11、5.2A-20 |
| 超时行为 | 中断请求，`degraded=true`、`degraded_reason=cross_lingual_enhance`，改用离线手段，**不重试** | 5.2A.3-3 |
| 首段预算 | 若离线通道已产出 ≥1 条 `verified` 命中，同步等待上限取 `min(8 s, 5 s − 已耗时)`；否则等满 8 s | 4.1.9（首段 ≤5 s）+ 5.2A-20 |
| 提前返回的语义 | 提前返回时 `degraded=false`、`enhance.used=false`、`enhance.code="ENHANCE_BUDGET_EXCEEDED"`，并提示"本次结果来自离线手段" | 避免把"未使用"误标为"失败降级" |
| 超时后的副作用 | 本次不采用增强结果；不缓存失败；下一次提问可再次尝试（用户可关开关止损） | 5.2A-10 |

**为什么需要"首段预算 ≤8 s 取小"**：spec 同时要求"首段 ≤5 s"（4.1.9）与"增强 8 s 超时"（5.2A-11），二者只在"离线已有命中"时冲突。此时优先满足首段时限（用户已能看到可用结果），并把"增强未参与"如实标注；离线无命中时等满 8 s 是唯一合理选择，否则会错失唯一的跨语言召回途径。该规则不改变两个固定参数本身，只规定它们的组合顺序。

#### 2.7.6.4 增强产物的解析、过滤与边界

| 步骤 | 规则 | 失败处理 |
| --- | --- | --- |
| 1 解析 | 要求模型返回**严格 JSON**：`{"terms": ["…"]}`；不接受自由文本、Markdown 代码块包裹、解释性前后缀 | 视为"不可解析" → 降级（5.2A-11） |
| 2 类型与数量 | `terms` 必须为字符串数组；≤16 项；去重（大小写不敏感） | 超限截断至 16；类型不符 → 降级 |
| 3 词项过滤 | 每项 1–40 字；仅允许拉丁字母/数字/连字符/空格（中文词项不接受，因为增强用于补"另一种语言"表述）；剔除停用词 | 逐项丢弃，不整体失败 |
| 4 定位校验 | 增强词项只用于**本地检索匹配**；若模型输出的表述在论文原文中完全无法命中，则该表述自然不产生结果，**不写入回答** | 静默丢弃（5.2A-12） |
| 5 边界 | 增强词项**禁止**进入 `points[].text`、`quote`、`notice`、`bridge.terms` 的"原文用语"位置；只能出现在"提问用语 → 检索用语"的桥接说明中，且标注来源 `online_enhance` | 违反即为缺陷（由测试断言） |
| 6 留痕 | 记录 `{used, ok, duration_ms, code}` 与外发字数；**不记录**模型返回正文（6.9-6） | — |

#### 2.7.6.5 与"辅助理解模式"的分别标识

| 维度 | 辅助理解模式（既有） | 跨语言查询增强（增量） |
| --- | --- | --- |
| 作用阶段 | 检索**之后**，对命中片段做归纳 | 检索**之前**，扩展检索用语 |
| 产物去向 | 进入回答正文（必须是归纳，且回挂引用） | **只进检索**，不进正文与摘录 |
| 触发 | 用户选择 `mode=assist`/`auto` + 已配置 + 离线关闭 | 独立开关 `cross_lingual_enhance` + 四条件 |
| 标识 | `mode=assist`，头部"辅助理解模式" | `cross_lingual.enhance_enabled`/`enhance_used`，头部"跨语言查询增强：已启用" |
| 降级标识 | `degraded=true` + `degraded_reason="assist"` | `degraded=true` + `degraded_reason="cross_lingual_enhance"` |
| 失败提示 | "模型服务不可用，已改用检索摘录模式" | "跨语言增强不可用，已改用本地有限术语表检索" |

两个标识**必须同时可见且互不替代**（5.2A-10 最后一条验收条件）：一次问答可以同时是"检索摘录模式 + 跨语言增强"，也可以是"辅助理解模式 + 离线有限跨语言检索"。

### 2.7.7 回答组装

#### 2.7.7.1 框架文本语言 vs 摘录语言

| 回答要素 | 语言 | 实现方式 | 约束 |
| --- | --- | --- | --- |
| 范围声明（覆盖论文清单） | `answer_lang` | 模板 + 论文标识填充 | 与提问语言一致（5.2A-4） |
| 命中方式说明 | `answer_lang` | 模板表（5 类各一对中英模板） | 不得改写为原文句子 |
| 术语桥接说明 | `answer_lang` | 结构为"提问用语 → 原文用语（来源）" | 必须标"术语桥接（非原文）"（5.2A-17） |
| 缺失/未命中说明 | `answer_lang` | 模板 + 三项统计 | 见 2.7.7.3 |
| 建议与降级说明 | `answer_lang` | 模板 | 与 `degraded_reason` 对应 |
| 模式与能力标识 | `answer_lang` | 模板 | "检索摘录模式"/"辅助理解模式"、"离线有限跨语言检索"/"在线增强" |
| **原文摘录** | **原文语言** | 直接从段落文本截取（`excerpt.clip`） | 逐字一致、加引号、**禁止翻译**（5.2A-4、5.2.1-5） |
| 原文语言标注 | `answer_lang` | "原文语言：英文／中文／中英混排" | 每条摘录必带（5.2A-4） |

**实现纪律**：框架文本全部来自 `core/crosslingual/notice.py` 的**成对常量模板**（中文/英文各一份），禁止"运行时翻译"（那会引入 spec 禁止的翻译能力，且不可离线复现）。模板缺失时回退中文并记诊断码，不拼接半句。

#### 2.7.7.2 分组、排序与标注

| 规则 | 设计 | 依据 |
| --- | --- | --- |
| 分组单位 | 按论文分组，`groups[]` 与既有结构一致 | 5.2.1-6、5.2A-16 |
| 组内排序 | 同语言命中优先展示，其次术语桥接、论文内对照、在线增强；组内按分数降序、每篇 ≤3 条 | 5.2A.3-6 |
| 组头标注 | `P1 · 英文论文 · 术语桥接`（论文主语言 + 命中方式） | 5.2A-16 |
| 混排批次 | 中文论文与英文论文并列展示，分别标"同语言"/"跨语言" | 5.2A-16 |
| 摘录标注 | 每条 `points[]` 增加 `lang`（`zh`/`en`/`mixed`），渲染在摘录旁 | 5.2A-4 |
| 桥接说明 | `points[].bridge = {source, terms:[{question, doc, lang}], note}`，`terms` ≤3 组、`note` ≤120 字 | 5.2A-17 |
| 同段唯一 | 同一 `(paper,page,para)` 只出现一次；混排段落标"中英混排" | 5.2A.3-10 |
| 数值校验 | 摘录与桥接说明中出现的数值必须能在摘录原文找到字面值 | 5.2A-15、5.2.1-13 |

**响应增量字段**（接口 12）：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `answer_lang` | `zh`\|`en` | 框架文本语言 |
| `q_lang` | enum | 提问主语言（含 `mixed`/`undetermined`） |
| `cross_lingual.level` | enum | `offline_limited`\|`online_enhanced` |
| `cross_lingual.enhance_enabled` / `enhance_used` | boolean | 开关状态 / 本次是否实际使用 |
| `cross_lingual.truncated` | boolean | 扩展词项是否被截断 |
| `cross_lingual.degraded_reason` | string\|null | `cross_lingual_enhance` |
| `language_notice` | object\|null | `{reason_code, text, stats:{papers, pages, terms, uncovered[]}}` |
| `groups[].hit_mode` | enum | 该组命中方式（四类） |
| `groups[].points[].lang` | enum | 摘录原文语言 |
| `groups[].points[].bridge` | object\|null | 桥接说明（非原文） |

**兼容性**：既有字段（`mode`/`degraded`/`scope`/`groups[].points[]`/`citations[]`/`notice`/`record_id`）语义与结构不变；新增字段均为附加，旧前端忽略即可工作。

#### 2.7.7.3 未命中时的语言能力声明

**触发与不触发**：

| 条件 | 是否展示 `language_notice` | 文案要点 |
| --- | --- | --- |
| 离线跨语言、词表+对照均未覆盖概念 | 展示 | 能力边界 + 未建立对应的概念（≤3 个）+ "可改用论文原文术语提问" + "可关闭离线开关后启用辅助理解模式" |
| 论文内无对照且术语表覆盖不足 | 展示 | "该论文为纯英文且无中英对照，离线跨语言仅能依据术语表" |
| 摘录全部校验失败 | 展示 | "部分跨语言结果因无法核对原文被移除" + 能力说明 |
| **同一问题在词表/对照覆盖范围内命中** | **不展示**（避免误导为能力不足） | —（5.2A-9 第三条验收条件） |
| 同语言未命中 | 不展示（沿用 5.2.1-15 既有文案） | — |

**必含统计**（缺一即视为不满足 5.2A-9）：

| 统计项 | 取值 | 来源 |
| --- | --- | --- |
| 已检索论文数 | 提问域内实际参与检索的论文数 | `scope.papers.length` |
| 总页数 | `Σ page_count`（既有 `pages_searched`） | `repo.PaperContext.page_count` |
| 当前术语表词条数 | `builtin + user + 本批论文内对照术语对`，分项展示 | `capability_service` 快照 |
| 未建立对应的概念 | 问题中未命中词表且无对照的最大 3 个片段（≤40 字/个） | `expand` 的未覆盖清单 |

**文案示例（中文提问、英文论文、离线）**：

> 本次为离线跨语言检索，仅依据内置中英术语表与论文内中英对照；问题中的「举证责任」未找到对应英文表述，因此未命中。已检索 2 篇论文、共 34 页，当前术语表 1876 条（内置 1810 条 / 用户 42 条 / 论文内对照 24 条）。可改用论文中的英文术语提问，或启用辅助理解模式（需关闭离线开关）。

英文提问时使用对应的英文模板，`answer_lang=en`；**不翻译**上述统计项名称，但模板本身为英文常量。

### 2.7.8 能力声明、状态与降级

#### 2.7.8.1 能力级别派生（不落盘）

| 条件 | `level` | 依据 |
| --- | --- | --- |
| `offline=true` 或模型未启用 | `offline_limited`（离线有限跨语言检索） | 5.2A-8 |
| 模型已启用 ∧ 离线关闭 ∧ 增强开关开 | `online_enhanced`（在线增强） | 5.2A-10 |
| 模型已启用 ∧ 离线关闭 ∧ 增强开关关 | `offline_limited` + `enhance_available=true` | 默认关闭（spec 固定参数） |

能力级别由 `capability_service` 每次请求即时派生（不缓存、不落盘），避免"改了开关但界面还显示旧级别"。

#### 2.7.8.2 降级与恢复状态机

```plantuml
@startuml
skinparam shadowing false
[*] --> OfflineLimited : 离线开关开启 / 未配置模型
OfflineLimited --> OnlineEnhanced : 已配置+测试通过 ∧ 离线关闭 ∧ 用户启用增强
OnlineEnhanced --> OfflineLimited : 关闭增强 / 开启离线 / 删除模型配置
OnlineEnhanced --> EnhanceDegraded : 增强超时(>8s) / 未授权 / 不可解析
EnhanceDegraded --> OnlineEnhanced : 下一次问答重新尝试
EnhanceDegraded --> OfflineLimited : 用户关闭增强 / 开启离线
OfflineLimited --> OfflineLimited : 词表变更（版本+1，能力级别不变）
note right of EnhanceDegraded : 仅本次回答降级\ndegraded_reason=cross_lingual_enhance\n不缓存失败、不重试
@enduml
```

#### 2.7.8.3 与 2.6.3 兜底矩阵的关系

2.6.3 已追加跨语言各失败分支（增强超时/未授权/不可解析、离线中途开启、词表未覆盖、对照缺失、摘录校验失败、混排歧义、扩展截断、语言无法判定）。本节只补充**状态语义**：

- `degraded` 为真不改变 HTTP 状态（仍 200），与既有"业务结果非故障"的口径一致；
- `degraded_reason` 区分 `assist` 与 `cross_lingual_enhance`，避免前端把"增强不可用"误显示为"辅助理解不可用"；
- 能力级别降级只影响本次回答的召回广度，不影响引用有效性与摘录长度上限。

### 2.7.9 留痕与可复现

| 记录项 | 落点 | 时机 | 内容约束 |
| --- | --- | --- | --- |
| 跨语言问答字段 | `batches/<bid>/records/<yyyymm>.jsonl`（`type=qa`） | 引用校验完成后、响应返回前 | 见 2.7.2.5；不记译文、不记术语对全文 |
| 词表变更 | `config/lexicon-changes.jsonl` | 词条写入同一次 `WRITER` 任务 | 前后值、时间、来源、`request_id`（6.11-7） |
| 增强调用 | 同批次记录（`type=model_call`，`purpose=cross_lingual_enhance`） | 增强请求结束（成功/失败均记） | 发起时间、外发字数、结果状态与耗时；**不记外发正文与返回正文**（6.9-6） |
| 服务日志 | `logs/server.log` | 每次请求 | 只记 `q_lang`、`hit_mode`、`source`、`outbound_chars`、`degraded`、耗时；**不记问题正文与论文内容**（6.10-2/3） |

**可复现要求**：

1. QARecord 写 `lexicon_version`，据此可还原"当时用了哪一版词表"；术语表后续变更不回写历史（6.11-8）；
2. 记录中 `bridge_source` + `hit_mode_by_paper` 足以复算"为什么判为跨语言命中"；
3. 备份/导入包含 `config/lexicon.json` 与 `config/lexicon-changes.jsonl`，**不含**凭证；导入后词表版本号可能回退（导出端较新），此时置 `version = max(现有, 导入) + 1` 并写一条 `system` 来源的留痕，避免版本号重复导致缓存误命中；
4. 记录保留期沿用 ≥30 天（6.5-9），删除入口沿用既有记录清理接口。

### 2.7.10 接口与前端协作要点

#### 2.7.10.1 接口清单与错误码复用

接口 33–38 的签名、参数、响应字段与错误映射见 2.2.2（接口 33：`GET /api/v1/capabilities`；34–37：术语表增删改查；38：论文内对照摘要）。接口 12 的响应增量见 2.7.7.2；接口 27 的字段扩展见 2.7.6.1。

**错误码口径**：本次**不新增错误码**，全部复用既有码 + `detail.sub` 子码（`LEXICON_EMPTY`/`LEXICON_LEN`/`LEXICON_LANG_PAIR`/`LEXICON_FULL`/`LEXICON_CONFLICT`）。原因：spec 4.4.2 的原因码清单是**封闭枚举**，新增码会破坏"界面提示与原因码一一对应"以及既有契约测试；而词条校验属于"字段格式"语义，`E_FIELD_INVALID` 是其恰当归属。

#### 2.7.10.2 与既有接口的行为差异（仅增量，不改变既有语义）

| 接口 | 变化 | 兼容性 |
| --- | --- | --- |
| `POST /api/v1/batches/{bid}/qa` | 响应新增跨语言字段；`notice` 可能为语言能力声明；`degraded_reason` 新增取值 | 旧字段不变；旧前端忽略新字段正常渲染 |
| `GET /api/v1/health` | `mode` 语义不变；跨语言能力不塞进 health（避免首屏多一次语义耦合），改由接口 33 提供 | 完全兼容 |
| `PATCH /api/v1/settings` | 新增可选字段 `cross_lingual_enhance` | 不传即不变；传 `true` 时按 2.7.6.1 四条件校验 |
| `GET /api/v1/batches/{bid}` | 论文项可选新增 `language` 字段（用于前端标注与筛选） | 附加字段 |

#### 2.7.10.3 跨语言问答时序

```plantuml
@startuml
skinparam shadowing false
actor "用户" as U
participant "前端 views/qa.js" as B
participant "qa_service" as QS
participant "crosslingual_service" as CS
participant "core/lang + expand + fuse" as C
participant "lexicon_service" as LS
participant "数据目录" as D
participant "（可选）模型服务" as LM

U -> B : 中文提问（提问域含 2 篇英文 + 1 篇中文论文）
B -> QS : POST /qa {question, paper_ids}
QS -> QS : 校验 / 拒答意图 / 提问域
QS -> CS : 判定语言 + 分组（跨语言 / 同语言）
CS -> C : detect_lang(question) → zh
CS -> LS : 取词表快照（version=N，含内置+用户）
CS -> D : 读取各论文 language 与 bilingual.json
alt 存在英文论文（跨语言）
  CS -> C : 构造桥接词项（用户→内置→论文内→锚点）
  opt 增强四条件成立
    CS -> LM : 仅问题 + ≤16 组必要术语（≤3000 字，8 s）
    alt 可解析
      LM --> CS : {"terms":[...]}（只用于检索）
    else 超时/未授权/不可解析
      LM --> CS : 失败
      CS -> CS : degraded_reason=cross_lingual_enhance
    end
  end
  CS -> C : 截断至 32 词项（按来源配额）
  CS -> C : rank(..., bridge=) 单遍融合 + 命中方式
end
CS --> QS : 候选段落（含 hit_mode / bridge_source / lang）
QS -> QS : 截取摘录 → anchor.verify（剔除未通过）
alt 无一条 verified
  QS -> D : 写 QARecord(determination=out_of_scope, q_lang, stats)
  QS --> B : 200 + language_notice（论文数/页数/词条数）
  B --> U : "未找到依据" + 语言限制说明
else 有 verified
  QS -> QS : 按论文分组（同语言优先）+ 框架文本（answer_lang）
  QS -> D : 写 QARecord（语言/命中方式/桥接来源/degraded/外发字数）
  QS --> B : 分组结果 + 摘录 + 原文语言 + 能力与模式标识
  B --> U : 中文框架文本 + 英文原文摘录 + 出处
end
@enduml
```

### 2.7.11 前端展示点与视图落点

| 展示点 | 视图文件 | 时机 | 数据来源 | 文案/形态 |
| --- | --- | --- | --- | --- |
| 能力级别徽标 | `static/js/views/qa.js`（提问面板头部） | 进入问答页 + 每次回答后 | `GET /api/v1/capabilities` → `cross_lingual.level` | "跨语言能力：离线有限／在线增强"（徽标，`offline_limited` 用中性色，`online_enhanced` 用强调色） |
| 术语表词条数 | `static/js/views/qa.js` + `static/js/views/settings.js` | 进入页面 | `lexicon.total`（分项 `builtin/user/paper`） | "术语表 1876 条（内置 1810 / 用户 42）" |
| 每条摘录的原文语言 | `static/js/views/qa.js`（point 行）+ `static/js/components/citation.js`（引用徽标） | 渲染回答 | `points[].lang` | 摘录旁"原文语言：英文"；引用徽标追加语言后缀 |
| 命中方式 | `static/js/views/qa.js`（组头） | 渲染回答 | `groups[].hit_mode` | "P1 · 英文论文 · 术语桥接（非原文）" |
| 术语桥接说明 | `static/js/views/qa.js`（point 下方折叠区） | 用户展开 | `points[].bridge` | "举证责任 → burden of proof（来源：用户词条）"，标注"术语桥接（非原文）" |
| 离线未命中语言限制 | `static/js/views/qa.js`（`out_of_scope` 分支） | 未命中且跨语言 | `language_notice` | 固定提示 + "已检索论文数/总页数/词条数"三项统计 + 两条建议 |
| 增强开关与门控原因 | `static/js/views/settings.js` | 模型配置区下方 | `capabilities.cross_lingual` | 开关；不满足时置灰并显示 `air_gap_reason` 的中文说明 |
| 能力说明（外发范围/关闭方式/不提供全文翻译） | `static/js/views/settings.js` | 常驻 | `capabilities.notice` | 一段说明文字（5.2A-18） |
| 术语表管理 | **新增** `static/js/views/lexicon.js` | 用户点击"术语表" | 接口 34–37 | 列表（筛选/来源分组/版本号/统计）+ 新增/编辑/删除（删除二次确认）；`main.js` 视图表与 `index.html` 导航登记，`pr.view` 枚举追加 `lexicon` |
| 论文内对照状态 | `static/js/views/meta.js`（元数据列表行） | 可选展示 | 接口 38 或批次详情附加字段 | "中英对照：12 条术语" / "无中英对照" |

**前端纪律**：全部通过 `dom.js` 的 `el()`/`textContent` 渲染，禁止 `innerHTML` 拼接（1.2.5、R11）；语言/命中方式中文文案集中在 `static/js/fmt.js`（新增 `fmtLang`、`fmtHitMode`），避免各视图各写一套；能力与词表数据**不写 `localStorage`**（2.3.2 浏览器端偏好表），每次进入页面重新拉取，保证"开关变更立即生效"。

### 2.7.12 性能预算与实现手段

| 阶段 | 预算 | 实现手段 | 超限/兜底 |
| --- | --- | --- | --- |
| 提问语言判定 | ≤5 ms | 单次字符扫描，无正则回溯 | 恒为 O(n) |
| 词表快照 | 热 ≤20 ms / 冷 ≤120 ms | 常驻哈希（≤4000 条，约 2–4 MB）；按 `version` + mtime 失效 | 冷加载超时降级为"仅内置词表"并标注 |
| 论文/段落语言 | 检索期 O(1) | 解析期一次写入；旧数据按需计算并缓存于请求上下文 | 单段计算 ≤2 ms |
| 论文内对照装载 | ≤30 ms/篇 | 单文件 ≤1 MB，随段落 LRU 同生命周期加载 | 损坏按 `absent` 处理 |
| 扩展词项构造 | ≤15 ms | 滑窗最长匹配（zh 2–8 字、en ≤4 词）+ 配额截断 | 截断至 32 并标注 |
| 增强往返 | ≤8000 ms（硬超时） | `urllib` 分段超时（连接 2 s + 读取 6 s）；离线已有命中时按 2.7.6.3 取 `min(8 s, 5 s − 已耗时)` | 超时降级，不重试 |
| 融合打分 | ≤300 ms（沿用 2.6.2 预算） | 主通道与桥接通道**同一次遍历**；`rank(..., bridge=)` 不新增扫描遍数 | 超预算按配额降级（先砍增强词项） |
| 摘录 + 引用校验 | ≤200 ms | 既有 `excerpt.clip` + `anchor.verify`；跨语言不额外回查 | 校验失败逐条剔除 |
| **离线整体** | **≤3 s（p95），服务端 ≤1.5 s** | 上述分段预算之和最坏约 0.9 s，留 0.6 s 余量给冷启动与抖动 | 接近 1.5 s 时按 2.7.5.1 截断并标注 |
| **在线首段 / 完整** | **首段 ≤5 s / 完整 ≤15 s（p95）** | 增强 8 s 上限；首段预算取小规则（2.7.6.3）；辅助理解沿用既有 15 s | 增强超时 → 降级并立即返回离线结果 |
| 内存增量 | ≤64 MB | 词表 ≤4 MB + 对照 ≤5×1 MB + 段落索引沿用既有 LRU | 超限时淘汰最久未用论文对照 |

**"不得重复全量扫描"的可验证实现**：一次问答中 `rank.rank` 的调用次数恒等于"参与检索的论文数"（与引入前相同），桥接词项在**同一调用**内参与计算；测试用注入计数器断言调用次数与段落遍历次数不随扩展词项数量增长（5.2A-20 第三条验收条件）。

### 2.7.13 对 2.6.4 十锚点的影响与新增风险

2.6.4 末表已逐条给出"增量是否触及 / 不回归论证 / 新增验证"；此处只补充新增风险与缓解（编号接续 2.6.1 的 R15）：

| # | 风险 | 概率 | 影响 | 缓解措施 | 降级/兜底 |
| --- | --- | --- | --- | --- | --- |
| R16 | 内置词表覆盖不足，离线 top-1 达不到 60%/80% | 中 | 跨语言能力名存实亡 | 内置词条按标注集与高频学术概念构造；用户词条维护入口；覆盖题占比 ≥50% 的标注集门槛 | 如实声明"离线有限"，引导改用原文术语或在线增强 |
| R17 | 桥接词项污染同语言排序 | 中 | 违反 5.2A-6 | 不变量 I1–I6（2.7.5.2）；`bridge=None` 路径逐位不变；同语言回归集门禁 | 一键关闭跨语言扩展（配置开关），退回纯同语言 |
| R18 | 增强产物混入正文/摘录 | 低 | 违反 5.2A-12、破坏可信度 | 增强词项只进匹配集合；`quote` 只从段落原文截取；测试断言摘录中不含增强词项文本 | 丢弃该次增强结果 |
| R19 | 术语表写放大/无限增长 | 低 | 数据目录膨胀 | 用户词条 ≤2000、留痕保留 5000 条截断、单文件 ≤2 MB | 拒绝新增并提示清理入口（6.11-6） |
| R20 | 双语对照误抽（题注编号错配、括注误判） | 中 | 跨语言命中质量下降 | 置信度分层（0.55–0.9）、句对不单独构成命中证据、来源可定位 | 对照 `absent` 时只用术语表 |
| R21 | 首段预算与增强超时的组合被误实现为"放宽超时" | 低 | 违反 5.2A-11 或 4.1.9 | 2.7.6.3 明确"取小"只作用于**等待时长**，硬超时仍 8 s；单测覆盖两分支 | 回退为"等满 8 s"，并标注首段可能超 5 s（需回需求确认） |

### 2.7.14 现有实现差距与演进路径

#### 2.7.14.1 差距清单（代码事实 → 目标）

| 能力 | 现状（代码位置） | 目标（spec） | 差距 |
| --- | --- | --- | --- |
| 术语表 | 仅 `core/retrieval/tokenize.py:48-67` 的 `_BILINGUAL_HINTS`（19 组中英对应常量）；`expand_terms()`（76–103 行）直接返回并集 | 三类来源、双向、≤2000/≤2000、持久化、留痕、版本（6.11） | 无持久化、无 `entry_id`/来源/版本、无用户维护、无上限与截断、无留痕 |
| 语言判定 | `core/pdfread/__init__.py:47-54` 的 `_language()` 仅取前 10 段文本，取值 `zh/en/other`；`app/ingest_service.py:135` 写入 `meta.json` | 提问/论文/段落三级判定；`mixed`；显式指定（5.2A-1/2/3） | 无提问侧判定、无段落级、无 `mixed`、无显式指定、抽样范围过窄 |
| 论文内双语对照 | 无 | 5 类来源抽取 + 定位（5.2A-7b） | 完全缺失（无 `bilingual.json`、无 `align`） |
| 语言无关锚点 | 分词保留数字（`tokenize.py:6`），但无锚点概念与优先级 | 数字/指标/模型名/缩写/DOI（5.2A-23c） | 无锚点抽取、无配额、无"按锚点检索"标注 |
| 检索扩展 | `app/qa_service.py:65` 把 `expand_terms(question)` 的结果与主词项**同等**并入 `query_terms`，再交 `rank.rank`（75 行） | 双通道、来源加权、≤32、同语言不回归（5.2A-6/20） | 无通道隔离、无来源权重、无上限、无截断标注；**存在同语言回归风险** |
| 打分融合 | `core/retrieval/rank.py:56-99` 单通道；无 `bridge` 参数 | 主通道 + β×桥接，逐段按语言门控 | 无融合、无命中方式输入 |
| 命中方式/桥接来源 | 无相关字段 | 四类命中方式 + 来源（5.2A-13/17） | 完全缺失 |
| 回答语言分离 | `qa_service.py:105-109` 未命中/模式文案为**中文硬编码**；`notice` 仅中文 | 框架文本随 `answer_lang`；摘录保原文（5.2A-4） | 无英文模板、无原文语言标注、无桥接说明 |
| 语言能力声明 | `qa_service.py:109` 只给"论文数 + 页数" | 固定文案 + 论文数/页数/词条数 + 建议（5.2A-9） | 缺词条数与建议、无英文版、无"未覆盖概念" |
| 在线增强 | `infra/llm_client.py:12-13`（`MAX_PROMPT_CHARS=3000`、`CONNECT_TIMEOUT=3`）、`complete()` 单一入口；`config_service.py:_is_enabled()` 派生启用 | 独立增强通道、四条件门控、8 s 超时、严格 JSON、产物仅用于检索（5.2A-10/11/12） | 无开关、无增强入口、超时不是 8 s、无严格解析、无产物边界 |
| 能力声明接口 | 无 | `GET /api/v1/capabilities`（2.2.2 接口 33） | 无接口、无前端展示 |
| 术语表接口/界面 | 无 | 接口 34–37 + `views/lexicon.js` | 无接口、无视图 |
| 留痕 | `qa_service.py:133` 的 `prompt_chars` 恒为 0；无语言/命中方式/桥接/降级原因字段 | 2.7.2.5 的 9 个增量字段 + 增强调用记录（5.2A-19、6.9-6） | 字段缺失、外发字数未记录 |
| 评测 | `tests/test_retrieval.py`（240 行）仅有同语言检索测试；无跨语言标注集 | 5.2A-24 标注集与指标 | 无标注集、无评测脚本、无双向偏差度量 |
| 前端展示 | `static/js/views/qa.js:12-28` 只渲染 `mode`/`degraded`/"检索 N 篇 / M 页" | 能力级别、词条数、原文语言、命中方式、桥接、语言限制（5.2A-18） | 全部缺失 |

#### 2.7.14.2 演进路径（每阶段可独立验收、独立回滚）

| 阶段 | 内容 | 行为变化 | 验收门（回归门） |
| --- | --- | --- | --- |
| P1 语言与留痕地基 | `core/lang.py`；论文/段落语言；QARecord 增量字段；`GET /api/v1/capabilities`（能力级别先只报离线有限） | **无检索行为变化**（仅多判定、多记录） | 同语言回归集 ≥30 题定位与判定完全一致；既有 `tests/test_api_contract.py` 全绿 |
| P2 术语表 | 内置词条 + `lexicon_service` + `config/lexicon.json` + 留痕 + 接口 34–37 + `views/lexicon.js` + `qa.js` 词条数展示 | 词表从"19 组常量"升级为可维护词表；`expand_terms` 改为委托新模块但保持签名与默认词表回退 | 词条 CRUD 契约测试；新增词条下一次提问即生效、历史记录不变 |
| P3 论文内对照与融合 | `align.py` + `bilingual.json` + `expand/fuse` + `rank(bridge=)` + 命中方式 + 回答组装 + 前端标注 | 开启跨语言召回；同语言路径 `bridge=None` 逐位不变 | 不变量 I1–I6 单测；同语言回归集不下降；离线标注集 top-1 ≥60%（覆盖题 ≥80%） |
| P4 在线增强 | `enhance_terms` + 四条件门控 + 8 s 预算 + 降级标识 + 与辅助理解额度共享 | 可选外发；失败自动降级 | 超时/未授权/不可解析三分支端到端；外发 ≤3000 字；增强产物不进正文（断言）；在线标注集 ≥85% |

**迁移与兼容**：P1–P4 全部为"新增文件 + 可选字段"，不迁移既有数据；旧批次记录、旧 `meta.json`（无 `mixed`）、旧段落分片（无 `lang`）均按 2.7.2.5 的回退规则解释。回滚方式为关闭增强开关（P4）或回退到 `bridge=None`（P3），不需要数据修复。

### 2.7.15 测试策略与人工标注集

#### 2.7.15.1 测试分层

| 层级 | 新增文件 | 覆盖点 | 断言要点 |
| --- | --- | --- | --- |
| 单元（纯函数） | `tests/test_lang.py` | 纯中/纯英/混合（45:55、50:50）/仅数字符号/显式指定/拒答短语 | 判定稳定、`undetermined` 分支、`answer_lang` 覆盖、不读外部状态 |
| 单元 | `tests/test_lexicon.py` | CRUD、上限 2000、非法词条 5 类、内置冲突（用户优先）、版本递增、留痕、快照一致性 | 错误码 + `detail.sub`；历史 QARecord 不被改写；留痕前后值完整 |
| 单元 | `tests/test_alignment.py` | 5 类来源各 ≥3 样例、置信度分层、上限截断、`absent`/`partial`、单篇隔离 | 每条对照可定位（`page/para`）；句对不构成命中证据；不跨论文 |
| 单元 | `tests/test_crosslingual_rank.py` | 32 截断顺序、来源配额、β 融合、`bridge=None` 等价性、六条不变量、命中方式顺序、锚点归类 | 扩展词项 ≤32；同语言分数不降；同段唯一；`hit_mode` 与来源一致 |
| 契约 | `tests/test_crosslingual_contract.py` | 接口 33–38 请求/响应字段与错误映射；接口 12/27 增量字段 | 复用既有错误码；旧字段不变；`detail.sub` 取值齐全 |
| 端到端 | `tests/test_crosslingual_e2e.py` | 中文提问英文论文 / 英文提问中文论文 / 同语言 / 混合批次 / 离线未命中 / 增强失败降级 | `verified` 100%；摘录为原文子串；未命中 100% 含三项统计；能力与模式标识同时可见 |
| 预算 | `tests/test_enhance_budget.py` | 8 s 超时（socket 超时 mock）、首段预算取小、3000 字熔断、增量词项只进检索 | 不重试；`degraded_reason` 正确；摘录中不含增强词项 |
| 评测脚本 | `tests/eval_crosslingual.py` | 离线/在线两套口径跑标注集 | 输出 JSON 报告（指标 + 逐题命中 + 失败原因分布） |

测试风格沿用既有 `tests/`（纯 `unittest`/`pytest` 兼容写法、无第三方断言库、无网络）；涉及增强的用例一律使用**本地桩**（进程内 `unittest.mock` 替换 `_post`），不得访问真实模型服务。

#### 2.7.15.2 人工标注集（5.2A-24）

**文件位置与格式**：`tests/fixtures/crosslingual/*.jsonl`（仅测试资源，不进入交付运行目录，不构成第三方依赖）。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | string | 题目标识（`z2e-001`/`e2z-001`/`same-001`） |
| `question` | string | 问题文本（1–500 字） |
| `direction` | enum | `zh2en`/`en2zh`/`same` |
| `paper_ids` | string[] | 提问域（1–5 篇） |
| `gold` | object | 唯一"应命中段落"：`{paper_id, page, para}` |
| `accept` | object[] | 可接受段落集合（≥1，含 `gold`） |
| `covered` | boolean | 概念是否落在术语表或论文内对照范围内（用于"词表覆盖题"指标） |
| `expect_mode` | enum | `same_lang`/`lexicon`/`paper_parallel`/`none`（用于命中方式正确性抽检） |
| `note` | string | 标注说明（概念来源、易混段落） |

**规模与分布（spec 固定）**：

| 集合 | 规模 | 论文覆盖 | 其它要求 |
| --- | --- | --- | --- |
| 中→英（`zh2en`） | ≥50 题 | 英文论文 ≥3 篇 | 覆盖题占比 ≥50% |
| 英→中（`en2zh`） | ≥50 题 | 中文论文 ≥2 篇 | 覆盖题占比 ≥50% |
| 同语言回归（`same`） | ≥30 题（中英各 ≥15） | 全部 5 篇 | 用引入前基线结果作对照 |
| 未命中子集 | ≥20 题 | — | 100% 含语言能力声明、0 条编造（人工复核） |

**构造流程**：选概念（术语表命中 / 括注命中 / 未覆盖各占一定比例）→ 人工定位唯一应命中段落 → 记录可接受集合 → 标注 `covered` 与 `expect_mode` → 第二人复核（分歧以"原文是否真含该概念表述"为准）→ 冻结为基线（后续新增题目不改动已冻结题）。

**指标口径**：

| 指标 | 定义 | 目标 |
| --- | --- | --- |
| top-1 命中率 | 首个命中摘录的 `(paper,page,para) ∈ accept` 的题数 / 该集合总题数；未命中记为不命中 | 离线双向 ≥60%；在线 ≥85%（spec 固定） |
| 覆盖题 top-1 | `covered=true` 子集上的 top-1 命中率 | 离线 ≥80%（spec 固定） |
| 双向偏差 | `\|zh2en − en2zh\|`（百分点） | ≤20（5.2A-5） |
| 未命中声明率 | 未命中题中含完整 `language_notice`（含三项统计）的比例 | 100% |
| 编造率 | 人工复核 ≥20 条，出现论文未有的结论/数值/术语定义的比例 | 0 |
| 引用有效率 | 抽样 ≥50 条命中引用中 `verified=true` 且摘录为原文连续子串（归一化空白）的比例 | 100% |
| 同语言回归 | `same` 集 top-1 与基线比较；`out_of_scope` 数量比较 | 不低于基线、不增加 |
| 命中方式正确率 | `expect_mode` 非 `none` 的题目中 `hit_mode` 一致的比例 | ≥90%（抽检，非 spec 强制） |

**执行方式**：`python -m tests.eval_crosslingual --set offline` 与 `--set online`（在线集在**本地桩**或用户显式启用的真实配置下各跑一次），输出 JSON 报告（逐题 `hit/miss`、`hit_mode`、`latency_ms`、失败原因），并打印汇总表供评审归档。

## 2.8 双语输出（增量，对应 spec 5.2B / 6.12 / 6.13）

> 本章编号接续 2.7，是"非中文论文的生成型内容附带中文辅助译文"的实现方案。**不修改 2.1–2.7 的任何编号与结论**；凡与既有章节冲突之处，一律以既有章节为基线，双语能力只能"旁路叠加"在**已生成的输出**上。
>
> **三条总纲（贯穿全章，任何实现细节不得违反）**
>
> 1. **原文是唯一事实来源**：`quote`、`item.text`、`cell.text`、答案要点文本只能由既有截取路径（`excerpt.clip` + `anchor.verify_all`）产生；翻译路径对这些字段**只读**，永不写回。
> 2. **译文是后置增强**：翻译发生在引用校验与主结果组装**之后**，且不参与命中判定、排序、引用校验、页码段落计算、检索语料。
> 3. **失败一律降级、不减少任何东西**：翻译失败、超时、超限、离线、关闭开关时，原文、条目数、引用条数、定位三元组与"无翻译时"逐项相等。

### 2.8.0 设计边界、固定参数与需求映射

#### 2.8.0.1 设计边界

| # | 边界 | 结论 | 理由 |
| --- | --- | --- | --- |
| B1 | 作用层 | 仅"已生成结果"的呈现层：速读卡栏目要点、问答答案要点与结论、对比表单元格与口径备注、引用摘录 | spec 5.2B 引言的作用域边界、1.4-13 |
| B2 | 不作用的对象 | 框架文本（栏目名、模式标识、范围声明、命中方式、术语桥接、引用定位格式、错误码、按钮）、元数据、段落索引 | spec 5.2B.1-3 白名单；框架文本继续用中英成对常量 |
| B3 | 检索路径 | **零改动**：`core/retrieval/tokenize.py`、`rank.py`、`excerpt.py` 不新增参数、不读取译文 | spec 5.2B.1-23、5.2B-24(c) |
| B4 | 引用校验 | **零改动**：`core/anchor.py` 不感知译文；译文在 `verify_all` 之后由 `translate_service` 附加 | spec 5.2B.2-3、6.4-10 |
| B5 | 外发通道 | 复用既有模型通道（`infra/llm_client`）与既有四条件门控，**不新增通道、不新增权限、不新增凭证入口** | spec 5.2B.1-6、4.3-18 |
| B6 | 与 P3 的关系 | 独立上线、独立回滚：P3 未实施（tasks.md T103–T114 未开始）时，同语言命中结果同样可附译文 | spec 5.2B.1-23 |
| B7 | 数据格式 | 卡片/表格/记录 `format_version` **不升版**，全部为可选字段，缺失即"未翻译" | spec 4.5-13、6.7-7 |
| B8 | 全文翻译 | 不提供入口、不落段落索引、不做译文下载与译后检索 | spec 1.4-13、5.2B.1-22 |

#### 2.8.0.2 spec 固定参数（实现中不得改写，变更需回需求阶段）

| 参数 | 值 | spec 出处 | 设计落点 |
| --- | --- | --- | --- |
| 目标语言 `dst_lang` | 恒为 `zh`（简体中文），本期不可配置 | 6.12-2 | `core/translation/text.py:TARGET_LANG` |
| 开关默认值 | **开启** | 5.2B.1-5、7.1-1 | `config/service.json:translation_enabled` 缺省 `true` |
| 引用区译文默认态 | **收起**（仍需生成、计量、写缓存） | 5.2B.1-19、7.1-2 | `static/js/components/bilingual.js` 默认 `collapsed=true` |
| 其余三处默认态 | 展开 | 5.2B.1-19 | 卡片/问答要点/对比单元格 |
| 单次外发 | ≤3000 字（与 4.3-11 同一上限） | 5.2B.1-9、4.1-15 | `LLM.TRANSLATE_MAX_CHARS=3000` |
| 单段切分粒度 | ≤1500 字（切分粒度，非配额） | 5.2B.1-9 | `prompt.build_segments(max=1500)` |
| 单次任务累计外发 | ≤9000 字、最多 3 次外发 | 5.2B.1-9、5.2B.4-9 | `quota.TranslationBudget` |
| 单条译文 | ≤400 字（含引用译文） | 5.2B.1-10、5.2B.2-7、6.4-9 | `quota.DisplayQuota.item_max=400` |
| 单次回答译文 | ≤1600 字，其中引用 ≤1200 字 | 同上 | `DisplayQuota(answer=1600, citation=1200)` |
| 单卡译文 | ≤3000 字 | 5.2B.1-10、6.2-14 | `DisplayQuota(card=3000)` |
| 单表译文 | ≤6000 字 | 5.2B.1-10、6.3-13 | `DisplayQuota(table=6000)` |
| 单次翻译硬超时 | 8000 ms（连接 3000 / 读取 5000），**超时不重试** | 5.2B.1-11、4.1-16 | `LLM.TRANSLATE_TIMEOUT_MS` |
| 缓存去重键 | 内容归一化哈希 + 源语言 + 目标语言 + 引擎标识 | 6.13-1 | `TranslationKey` |
| 缓存容量 | 单批次 ≤20 MB、工作区 ≤200 MB，按最久未用清理 | 6.13-4、7.1-3 | `cache_store` 两级 LRU |
| 缓存生命周期 | 随批次删除级联删除、不跨批次复用 | 6.13-5 | 路径位于 `batches/<bid>/` 内 |
| 备份边界 | 不含独立译文缓存文件 | 6.13-9 | `workspace_service` 导出白名单 |
| 失败重试次数 | **0 次**（自动重试禁止；逐条手动重试允许） | 5.2B.1-11、5.2B.4-1/3 | `translate_service.fill(retry=)` |
| 错误码 | 不新增错误码，一律既有码 + `detail.sub` | 4.4-2（封闭枚举） | 见 2.8.11.1–2.8.11.3 各接口「错误」行、2.8.14.1 |

#### 2.8.0.3 需求条目 → 设计落点映射

| 需求条目 | 设计落点 | 关键实现 |
| --- | --- | --- |
| 5.2B.1-1 阅读语言与触发条件 | 2.8.9.1 触发判定、2.8.3.1 `src_lang` | 逐字段判定：中文 `skipped` 且不展示任何译文噪声 |
| 5.2B.1-2 必译对象五类 | 2.8.4（引用）、2.8.5（卡片/表格）、2.8.10（问答要点） | 五类槽位全覆盖，见 2.8.3.2 `slot_id` 规则 |
| 5.2B.1-3 不译对象 | 2.8.2 禁止项、2.8.8.1 prompt 白名单 | 框架文本不进入 `items` |
| 5.2B.1-4 中文不改写 | 2.8.3.4 状态机 `skipped`、2.8.8.4 语言判定 | `should_translate` 为假即 `skipped`，输出逐字一致、零标记 |
| 5.2B.1-5 开关与默认值 | 2.8.12 配置与派生 | 默认 `true`，但门控独立判定 |
| 5.2B.1-6 四条件门控 | 2.8.12.2 判定顺序 | 复用 `config_service._is_enabled` |
| 5.2B.1-7 离线降级 | 2.8.13.3 一次性横幅、2.8.14.1 失败矩阵 | 全页仅一次，不逐条重复 |
| 5.2B.1-8 外发内容范围 | 2.8.8.6 脱敏边界 | 白名单字段构造 + 断言 |
| 5.2B.1-9 / 10 配额与截断 | 2.8.9 | 预算对象 + 顺序消费 |
| 5.2B.1-11 超时预算 | 2.8.8.5 超时与错误映射 | 分项超时（连接 3s / 读取 5s / 整体 8s） |
| 5.2B.1-12 部分成功 | 2.8.9.3 | 逐条状态，整批不失败 |
| 5.2B.1-13/14/15 保真 | 2.8.8.4 解析与校验 | 数值集合相等、长度比例区间、模板硬约束 |
| 5.2B.1-16 不得伪造原文 | 2.8.4.2 | 译文独立字段，`quote` 只读 |
| 5.2B.1-17/5.2B.2 引用专项 | 2.8.4 | 独立字段 + 引用子额度 |
| 5.2B.1-18 缓存与留痕 | 2.8.6、2.8.14.2 | 分片缓存 + `type=translation` 记录 |
| 5.2B.1-19/20 前端布局 | 2.8.13 | 组件 + 默认态 + 徽标 + 无障碍 |
| 5.2B.1-21 性能与非阻塞 | 2.8.10、2.8.15.2 | 缓存命中同步、未命中按需补译 |
| 5.2B.1-22 边界 | 2.8.2 禁止项 | 无全文入口、译文不进索引 |
| 5.2B.1-23 与 P3 关系 | 2.8.0.1 B3/B4、2.8.2.2 N1/N2 | 检索路径与锚点校验零改动（grep 可检） |
| 5.2B.1-24 量化验收 | 2.8.16 T-B1–T-B12 | 用例与验收项 (a)–(j) 的对应关系见 2.8.16 末段 |
| 6.12 设置 | 2.8.12 | `service.json` 字段 + 派生状态 |
| 6.13 缓存 | 2.8.6、2.8.7 | 去重键、容量、原子写、开关过滤 |

#### 2.8.0.4 需回需求确认清单（仅 5 条，均给出本设计采用的默认方案）

| # | 歧义/冲突点 | 本设计默认采用 | 若需求方另有取舍的影响面 |
| --- | --- | --- | --- |
| Q1 | "单次外发 ≤3000 字"与"单段切分 ≤1500 字"的关系：一次请求能否携带 2 段（合计 3000）？若一次请求只带 1 段（1500），则"3 次外发"最多只能用到 4500 字，9000 字上限永远不可达 | **一次请求最多携带 2 个 ≤1500 字的段，合计 ≤3000 字**；段是"解析与失败隔离"的最小批次，非请求边界 | 若改为"一次请求一段"，则 9000/3 次口径需同步下调为 4500 |
| Q2 | 补译（用户手动重试）是否消耗原"每任务 3 次外发"额度 | **补译视为新的补译任务，独立 3 次额度**；但同一槽位的累计展示仍受 400/1600/1200/3000/6000 约束 | 若共用原任务额度，重试会挤占首次翻译额度，需在 UI 明示剩余次数 |
| Q3 | "单任务累计 ≤9000 字"是否包含辅助理解与跨语言增强的外发 | **9000 仅统计译文用途**；辅助理解与增强仍按既有口径（共享单次 3000，各自不设 9000） | 若合并统计，一次"辅助理解 + 译文"问答可能提前触发截断 |
| Q4 | 译文缓存 20 MB/200 MB 是否计入 6.7.4 的 2 GB 与 6.7.3 的 300 MB/批次 | **计入**（缓存是数据目录内真实占用） | 若不计入，实际磁盘占用可突破 2 GB，与 6.7.4 冲突 |
| Q5 | "离线降级"时是否展示术语对照 | **默认不展示**（本期不实现离线术语对照拼装），仅展示一次"离线模式：未生成译文（原文为准）" | spec 5.2B.1-7 允许"最多 5 组术语对照"，若需该能力须新增 `core/translation/gloss.py` 与前端区块 |

### 2.8.1 总体架构与分层

#### 2.8.1.1 组件视图

翻译能力**整体位于 app 层编排 + infra 层通道 + core 层纯函数**，不进入 `core/retrieval`。分层理由：翻译需要 IO（缓存、模型、回写）与业务决策（配额、门控），属于应用服务；纯文本处理（归一化、哈希、切分、校验）属于 core。

```plantuml
@startuml
skinparam componentStyle rectangle
skinparam shadowing false

package "web/（接入层，仅转发）" {
  [handler.py\n接口 39/40/41] as H
}

package "app/（应用编排）" {
  [translate_service.py\n门控·计划·补译·回写] as TS
  [card_service.py] as CS
  [qa_service.py] as QS
  [compare_service.py] as PS
  [config_service.py\n门控派生] as CFG
  [capability_service.py\n能力声明] as CAP
  [repo.py\n缓存读写·卡片表格] as REPO
}

package "core/（纯函数，无 IO）" {
  [translation/text.py\n归一·哈希·语言·数值集] as TXT
  [translation/prompt.py\n模板·分段] as PR
  [translation/parse.py\n解析·结构校验·保真] as PA
  [translation/quota.py\n预算·展示配额] as QT
  [anchor.py（不改动）] as AN
  [retrieval/*（不改动）] as RET
}

package "infra/（基础设施）" {
  [llm_client.py\ntranslate() 8s 分项超时] as LLM
  [writer.py\n单写者] as W
  [store/atomic.py] as AT
}

cloud "（可选）模型推理服务" as M

CS --> TS : plan("card")\nfill 后 apply
QS --> TS : plan("qa")
PS --> TS : plan("table")
TS --> CFG : availability()
TS --> REPO : 缓存读写（WRITER 串行）
TS --> TXT
TS --> PR
TS --> PA
TS --> QT
TS --> LLM : 仅四条件成立
LLM --> M : 待译文本 ≤3000 字\n8 s 硬超时
TS --> W
W --> AT
QS --> AN : 先校验（不改动）
CS --> AN
PS --> AN
H --> TS
H --> CFG
CAP --> CFG
note right of TS
原文由既有路径产生并已落盘
译文只附加，不覆盖
end note
@enduml
```

#### 2.8.1.2 分层职责与禁止项

| 层 | 允许 | **禁止** | 判定方式 |
| --- | --- | --- | --- |
| `core/translation/*` | 纯函数：归一化、哈希、语言判定（复用 `core/lang`）、分段、prompt 构造、返回解析、数值集合抽取、配额对象 | 读写文件、访问网络、读取配置、读取段落索引 | 模块内无 `open`/`os`/`urllib`/`json.dump` |
| `app/translate_service.py` | 门控判定、缓存查询与写入编排、调用 `llm_client`、回写卡片/表格、留痕 | 修改 `quote`/`text`、修改 `anchor` 返回值、修改检索词项 | 代码评审断言：该文件不 import `rank`/`tokenize` |
| `infra/llm_client.py` | 新增 `translate()`，复用既有 `_gate`、脱敏、日志 | 新增独立配置/凭证/地址字段、绕过 `_gate` | 仅读取 `cfg` 既有字段 |
| `web/handler.py` | 注册 3 条新路由 + 参数校验 | 业务逻辑下沉 | 处理函数 ≤15 行 |
| `static/js` | 渲染、折叠、复制、按需补译 | 直接拼接 `innerHTML`、持有凭证、写业务数据到 `localStorage` | 1.2.5、R11 |

#### 2.8.1.3 三类生成结果的调用关系

| 生成结果 | 主链路（既有，不改动） | 译文接入点 | 触发时机 |
| --- | --- | --- | --- |
| 速读卡 | `card_service.generate_card()` → `_build_sections()` → `anchor.verify_all` → `repo.save_card` | `sections` 组装完成后、`save_card` 之前调用 `translate_service.plan("card", ...)` | 任务内**只查缓存**；未命中留 `pending` slot |
| 概念问答 | `qa_service.ask()` → `rank` → `excerpt.clip` → `anchor.verify_all` → `groups` → `append_record` | `groups` 与 `citations` 组装完成后调用 `plan("qa", ...)` | 响应内**只查缓存**；未命中留 `pending` slot |
| 对比表 | `compare_service.generate_table()` → `_pick()` → `anchor.verify_all` → `save_table` | `cells` 与 `caveats` 组装完成后调用 `plan("table", ...)` | 任务内**只查缓存**；未命中留 `pending` slot |

**为什么三类都放在"落盘/组装之后"**：译文不得影响"卡片写入成功后才可见"（5.3.1-15）与"对比表串行组装"（5.4.1-6）的既有语义；放在之后可保证翻译代码异常时主结果已完整且可展示。

### 2.8.2 模块与文件规划

#### 2.8.2.1 文件清单

| 文件 | 类型 | 职责 | 关键公开函数（签名） |
| --- | --- | --- | --- |
| `core/translation/__init__.py` | 新建 | 导出与常量聚合 | `TARGET_LANG = "zh"` |
| `core/translation/text.py` | 新建 | 归一化、哈希、语言、数值集合、字数 | `normalize_source(text: str) -> str`；`text_hash(text: str) -> str`；`detect_source_lang(text: str) -> str`；`should_translate(text: str, lang: str) -> bool`；`numeric_tokens(text: str) -> tuple[str, ...]`；`chars(text: str) -> int` |
| `core/translation/prompt.py` | 新建 | 系统提示、分段、请求消息 | `SYSTEM_PROMPT: str`；`build_segments(items: list[dict], max_chars: int = 1500) -> list[list[int]]`；`build_messages(items: list[dict], src_lang: str, dst_lang: str) -> list[dict]` |
| `core/translation/parse.py` | 新建 | 严格解析、结构校验、保真校验 | `parse_batch(raw: str, expected_ids: list[int]) -> dict[int, str]`；`validate_item(source: str, translated: str, src_lang: str) -> tuple[bool, str]` |
| `core/translation/quota.py` | 新建 | 外发预算、展示配额、顺序消费 | `class TranslationBudget`；`class DisplayQuota`；`def plan_order(slots: list[dict]) -> list[int]` |
| `app/translate_service.py` | 新建 | 唯一编排入口（IO 边界） | `availability() -> dict`；`settings_view() -> dict`；`set_enabled(enabled: bool, confirm: bool = False) -> dict`；`plan(kind: str, slots: list[dict], budget: dict \| None = None) -> dict`；`fill(batch: dict, target: dict, items: list[dict], task_id: str \| None = None, retry: bool = False) -> dict`；`apply_to_card(card: dict, planned: dict) -> dict`；`apply_to_table(table: dict, planned: dict) -> dict`；`purge_batch_cache(bid: str, confirm: bool = False) -> dict` |
| `app/repo.py` | 修改（追加） | 缓存分片读写、索引、容量统计 | `translation_shard_path(bid: str, batch_hash: str, bucket: str) -> str`；`load_translation_shard(...) -> dict`；`save_translation_shard(...) -> None`；`load_translation_index(bid: str) -> dict`；`save_translation_index(bid: str, index: dict) -> None`；`translation_cache_stats(bid: str \| None = None) -> dict` |
| `infra/llm_client.py` | 修改（追加） | 翻译请求构造、分项超时、错误映射 | `TRANSLATE_TIMEOUT_MS = 8000`；`TRANSLATE_CONNECT_TIMEOUT = 3`；`TRANSLATE_READ_TIMEOUT = 5`；`TRANSLATE_MAX_CHARS = 3000`；`translate(cfg: dict, items: list[dict], src_lang: str, dst_lang: str) -> dict`；`_post_json(cfg: dict, payload: dict, connect_timeout: float, read_timeout: float) -> str` |
| `app/card_service.py` | 修改（3 处） | 生成后 `plan`、读卡时按开关过滤 | `_build_sections` 后接入；`get_card` 后 `strip_if_disabled` |
| `app/qa_service.py` | 修改（2 处） | 组装后 `plan`、记录追加译文统计 | `ask()` 内 `result["translation"] = plan(...)`；记录 `translation_stats` |
| `app/compare_service.py` | 修改（2 处） | 组装后 `plan`、读表按开关过滤 | `generate_table()` 内 `plan("table", ...)`；`get_table()` 内 `strip_if_disabled` |
| `app/config_service.py` | 修改（2 处） | `service.json` 新字段、派生可用性 | `_default_service()` 增 `translation_enabled`；`translation_gate()` |
| `app/capability_service.py` | 修改 | `capabilities.translation` 段 | `_translation_block(settings) -> dict` |
| `app/workspace_service.py` | 修改 | 备份排除缓存、容量明细 | 导出白名单显式排除 `translations/` |
| `web/handler.py` | 修改 | 3 条路由 + 3 个处理函数 | `api_translation_settings`、`api_translation_fill`、`api_translation_purge` |
| `static/js/components/bilingual.js` | 新建 | 双语块、折叠、徽标、复制、免责 | `translationBlock(opts) -> Node`；`copyOriginalButton(text, label) -> Node`；`summaryNotice(summary) -> Node` |
| `static/js/views/card.js` / `qa.js` / `compare.js` / `settings.js` / `storage.js` / `components/citation.js` / `fmt.js` | 修改 | 渲染与交互 | 见 2.8.13 |

#### 2.8.2.2 硬性禁止项（评审可直接检查）

| # | 禁止 | 检查方式 |
| --- | --- | --- |
| N1 | 在 `core/retrieval/tokenize.py` / `rank.py` / `excerpt.py` 中出现 "translat" 字样 | `grep -i translat core/retrieval/` 必须为空 |
| N2 | 在 `core/anchor.py` 中出现译文相关字段读写 | `grep -i translation core/anchor.py` 必须为空 |
| N3 | 翻译逻辑写在 `web/handler.py` | 处理函数只做取参与转调 |
| N4 | 新增第三方依赖、新增构建步骤 | 4.6.3/4.6.4 机检 |
| N5 | 前端用 `innerHTML` 渲染译文或原文 | R11 检查 |
| N6 | 译文写入 `quote`、`item.text`、`cell.text`、段落分片 | 2.8.16 用例 T-B2 |

### 2.8.3 数据模型

#### 2.8.3.1 领域对象与术语对齐

术语严格沿用 spec 5.2B 用词，不引入"翻译任务""翻译单元"等同义异构名词。五个对象构成一条单向流水线，任一环节失败都不回写上游。

| 对象 | 归属层 | 生命周期 | 一句话职责 | spec 用词对应 |
| --- | --- | --- | --- | --- |
| `TranslationSlot` | 内存 | 单次请求 | 描述"哪一处文本需要译文"，是配额与顺序的最小单位 | 5.2B.1-10「单条译文」「条目」 |
| `TranslationEntry` | 内存 + 磁盘 | 可跨请求（按内容哈希） | 某一 `text_hash` 的译文结果与状态 | 5.2B.1-18「译文缓存」、6.13 |
| `TranslationPlan` | 内存 | 单次请求 | `plan()` 的输出：slots + 每个 slot 的缓存命中结果 + 预算快照 | 5.2B.1-10「按原顺序翻译、达上限即停」 |
| `TranslationBudget` | 内存 | 单任务 | 外发侧计数：次数、字符数、是否已达上限 | 5.2B.1-9「9000 字 / 3 次」 |
| `DisplayQuota` | 内存 | 单结果 | 展示侧计数：单条 400、单次回答 1600、其中引用 1200 等 | 5.2B.1-10 |

**关键设计判断：外发预算与展示配额必须是两个独立对象。** 原因：同一段文本可能因缓存命中而"不消耗外发"但仍"消耗展示额度"；也可能因展示额度已满而"不外发"。合并成一个计数器会在两种场景下产生错误行为（缓存命中被误判为超额度、展示超限被误判为外发超限）。

#### 2.8.3.2 `TranslationSlot`

```python
# core/translation/quota.py（类型定义，非实现）
{
  "slot_id": "card:sec1:item3",      # 稳定标识，见下
  "kind": "card",                     # card | qa | table | citation
  "owner": "b_3f9c/sec1",             # 所属容器，用于回填
  "field": "text",                    # text | summary | answer | caveat | quote | cell
  "source_text": "...",               # 原文，仅内存，不入库
  "src_lang": "en",                   # detect_source_lang 结果
  "dst_lang": "zh",
  "char_count": 268,                  # chars(source_text)
  "order": 7                          # 原文出现顺序，决定翻译消费顺序
}
```

`slot_id` 命名规则（必须可逆解析，前端回填依赖它）：

| kind | slot_id 形态 | 说明 |
| --- | --- | --- |
| `card` | `card:<section_key>:<index>` | `section_key ∈ {summary, methods, findings, limitations, keywords}`，`index` 为该栏目内条目 0 基序号 |
| `qa` | `qa:<group_index>:<item_index>` | 答案要点按分组顺序编号；`qa:result` 用于结论段 |
| `table` | `table:<row>:<col>` | `col ∈ {dimension, cell_a, cell_b}`；`table:caveat:<i>` 用于注意事项 |
| `citation` | `citation:<cid>` | `cid` 为既有引用 id（`qa_service` 生成），保证与引用列表一一对应 |

约束：`slot_id` 在一份 plan 内必须全局唯一；`order` 必须等于原文在最终组装结果中的遍历序，禁止按语言或按栏目重排。

#### 2.8.3.3 `TranslationEntry`

```python
{
  "text_hash": "sha256:9a1f...",     # text_hash(normalize_source(source_text))
  "src_lang": "en",
  "dst_lang": "zh",
  "text": "……中文译文……",            # 仅 status == "ok" 时有值
  "status": "ok",
  "engine": "openai-compat/2026-11-19",  # 模型+版本指纹，变更即视为不兼容
  "chars": 268,                      # 译文自身字数（计配额用）
  "translated_at": "2026-11-19T10:31:02Z",
  "last_used_at": "2026-11-19T12:04:55Z"
}
```

| 字段 | 是否持久化 | 约束 |
| --- | --- | --- |
| `text_hash` | 是 | 主键；`normalize_source` 后取 SHA-256（归一化见 2.8.3.5） |
| `src_lang` / `dst_lang` | 是 | `src_lang == dst_lang` 的条目不写入缓存（无意义翻译） |
| `text` | 是（仅成功态） | 长度 ≤ 400 字（5.2B.1-10），超长判定放到 `DisplayQuota` 之前 |
| `status` | 是 | 六态，见 2.8.3.4 |
| `engine` | 是 | 指纹变化 → 该条视为失效（避免旧模型产物长期驻留） |
| `chars` | 是 | 用于容量与统计，避免每次重新计数 |
| `translated_at` | 是 | 冻结时间；LRU 淘汰不刷新此值 |
| `last_used_at` | 是 | LRU 与 TTL 依据，命中即刷新 |
| `source_text` | **否** | 见 2.8.3.5 结论 |

#### 2.8.3.4 状态机

```plantuml
@startuml
[*] --> absent
absent --> pending : plan() 未命中缓存且可外发
pending --> ok : 模型返回且 validate_item 通过
pending --> failed : 网络/鉴权/不可解析/结构校验失败
pending --> timeout : 8000ms 内未返回
pending --> quota_exceeded : 外发预算或展示配额已达上限
pending --> dropped : 用户中断 / 开关关闭 / 同一请求已被去重
ok --> stale : engine 指纹变化
stale --> pending : 下次 plan() 重新排入
failed --> pending : 用户显式"补译"（受 3 次额度约束）
timeout --> pending : 用户显式"补译"
absent --> skipped : should_translate() 为假（中文原文/过短/纯数字）
@enduml
```

| 状态 | spec 状态词映射 | 前端展示 | 是否计入"未译项" |
| --- | --- | --- | --- |
| `absent` | —（未进入流程） | 只显示原文，无任何标记 | 否 |
| `skipped` | 「中文论文保持不变」5.2B.1-4 | 只显示原文，无标记 | 否 |
| `pending` | 「正在生成译文」5.2B.3 | 原文 + 轻量骨架/占位，可点击"生成译文" | 是 |
| `ok` | 「译文」 | 原文 + 译文 | 否 |
| `failed` | 「未生成译文」5.2B.4 | 原文 + `未生成译文（翻译失败）` | 是 |
| `timeout` | 「未生成译文」5.2B.4 | 原文 + `未生成译文（超时）` | 是 |
| `quota_exceeded` | 「未生成译文（超出译文额度）」5.2B.1-11 | 原文 + 该固定文案 | 是 |
| `dropped` | 「未生成译文」 | 原文 + `未生成译文（已取消）` | 是 |
| `stale` | —（内部态） | 视为 `pending` 处理 | 是 |

**红线校验**：全部九种状态都保留 `source_text` 原样渲染。状态机中不存在"删除条目""合并条目"的迁移，因此"条目一条都不减少"（5.2B.1-11）由状态机结构本身保证，而非靠后续代码自觉。

#### 2.8.3.5 是否持久化 `source_text`：结论与理由

**结论：不持久化原文，只持久化 `text_hash` + `chars`。**

| 方案 | 优点 | 缺点 | 采纳 |
| --- | --- | --- | --- |
| 存原文 | 补译时无需前端回传 | 缓存体积翻倍（20MB/200MB 预算下等于可用条目减半）；原文属论文内容，进入缓存目录后与"不生成/不改写论文正文"（R-1 红线）的审计边界模糊；备份排除规则需额外论证 | ✗ |
| 不存原文 | 缓存只含译文与哈希，体积可控；审计口径干净（缓存内不出现论文正文） | `fill()` 必须由前端回传待译原文，服务端需校验 `text_hash` 与 `slot_id` 一致 | ✓ |

由此派生两条硬约束：

1. `POST /api/v1/translation/fill` 的请求体必须携带 `items[].source_text` 与 `items[].text_hash`，服务端**先校验哈希再翻译**，不一致直接返回既有错误码 `E_VALIDATION` + `detail.sub = "hash_mismatch"`。这样即便前端篡改原文，也无法污染缓存键值。
2. `fill()` 不接受服务端未登记过的 `slot_id`（防止被当作通用翻译接口滥用，突破"不新增外发通道"边界 B5）。

#### 2.8.3.6 类图

```plantuml
@startuml
class TranslationSlot {
  slot_id : str
  kind : str
  owner : str
  field : str
  source_text : str
  src_lang : str
  dst_lang : str
  char_count : int
  order : int
}
class TranslationEntry {
  text_hash : str
  src_lang : str
  dst_lang : str
  text : str
  status : str
  engine : str
  chars : int
  translated_at : str
  last_used_at : str
}
class TranslationPlan {
  kind : str
  slots : list
  hits : dict
  budget : dict
}
class TranslationBudget {
  max_chars : int = 9000
  max_calls : int = 3
  used_chars : int
  used_calls : int
}
class DisplayQuota {
  item_max : int = 400
  answer_max : int = 1600
  citation_max : int = 1200
  card_max : int = 3000
  table_max : int = 6000
}
class TranslationShard {
  bucket : str
  entries : dict
}
TranslationPlan "1" o-- "0..*" TranslationSlot
TranslationPlan "1" o-- "1" TranslationBudget
TranslationPlan "1" o-- "1" DisplayQuota
TranslationPlan "1" o-- "0..*" TranslationEntry : hits
TranslationShard "1" o-- "0..*" TranslationEntry : persists
@enduml
```

### 2.8.4 引用结构扩展

#### 2.8.4.1 字段定义

引用对象（`qa_service` 现有 `citations[i]`）**只追加四个字段，零修改既有字段语义**。

| 字段 | 类型 | 必含 | 语义 | 与 `quote` 的关系 |
| --- | --- | --- | --- | --- |
| `quote_translation` | `str \| null` | 否 | 该条引用的简体中文译文 | **完全派生，独立存放**；不参与任何原文比对 |
| `translation_status` | `str` | 是（新增记录） | 取 2.8.3.4 状态词 | 与 `quote` 无关，仅描述译文状态 |
| `translation_lang` | `str` | 否 | 恒为 `"zh"`（保留字段以便将来扩展） | — |
| `translation_meta` | `object` | 否 | `{chars, engine, truncated: bool}` | 不进入 `quote` 或 anchor |

`translation_meta.truncated` 用来区分"完整译文"与"因单条 400 字上限被截断"，供前端在悬停时提示，不影响 `quote`。

#### 2.8.4.2 与 `quote` 不可变性的关系

| 规则 | 实现保证 |
| --- | --- |
| `quote` 逐字不变（5.2B.2-2） | `core/quotecheck.py` 的校验输入集合不变；翻译模块对 `citations` 只做 `dict[key] = 派生值`，不触碰 `quote` 键 |
| 译文不进入 `anchor.verify_all` | `anchor.py` 的输入仍是段落分片；`core/anchor.py` 内不出现 "translation"（2.8.2.2 N2 机检） |
| 不改变 `page` / `para` | 翻译模块无写 `page`/`para` 的代码路径；这两个字段由 `anchor` 产出后被冻结 |
| `quote` 未变而译文变 | 允许。缓存键是 `text_hash(quote)`，`quote` 不变即命中同一译文，天然一致 |
| `quote` 变化 | 新哈希 → 必然重新翻译 → 旧条目由 LRU 自然淘汰 |

#### 2.8.4.3 老记录兼容

历史问答记录中 `citations[]` 无上述字段。设计约定：

- **缺失即 `absent`**：读取时不做迁移、不补写、不批量回填（避免对历史数据产生写放大）。
- 前端渲染逻辑统一按 `citation.translation_status || "absent"` 取值，`absent` 走"只显示原文"分支。
- `GET /api/v1/records` 的响应结构中不新增必填字段，`tests/test_api_contract.py` 中针对旧响应的断言保持有效。

### 2.8.5 速读卡与对比表扩展

#### 2.8.5.1 方案选择

需求要把译文附加到"卡片的每个字段""表格的每个单元格"。两种候选：

| 方案 | 形态 | 优点 | 缺点 | 结论 |
| --- | --- | --- | --- | --- |
| A. 独立 `translations` 映射 | `card["translations"]["sec1.item3"] = "…"` | 卡片结构零改动，老前端天然兼容 | 前端需二次拼装 key，容易与渲染顺序错位；导出/复制逻辑要额外读一个平行结构 | ✗ |
| B. 逐字段内联 `translation` 子对象 | `item["translation"] = {status, text, chars, engine}` | 渲染时"读到哪个字段就取哪个译文"，无 key 拼装；导出天然带上；缺失回退简单 | 会改变卡片 JSON 结构（需保证可选、不破坏旧断言） | ✓ |

**采纳 B，并强制"可选字段"语义**：`translation` 字段只在卡片/表格**已生成且`plan()` 产出非空**时出现；关闭双语时不写该字段（或读取时剥离），因此旧测试用例中"结构等值"类断言仍可通过。

#### 2.8.5.2 速读卡结构

```python
{
  "sections": {
    "summary": {
      "items": [
        {"text": "English sentence ...",
         "translation": {"status": "ok", "text": "中文译文", "chars": 42, "engine": "..."}}
      ]
    }
  },
  "translation_summary": {"total": 18, "ok": 15, "quota_exceeded": 2, "failed": 1, "chars": 2740}
}
```

| 落点 | 字段 | 说明 |
| --- | --- | --- |
| 每栏目条目 | `sections.<key>.items[i].translation` | `key ∈ {summary, methods, findings, limitations, keywords}` |
| 卡片级统计 | `translation_summary` | 供 2.8.13 顶部一次性说明与"未译项 N 条"提示 |
| 卡片级开关标记 | `translation_enabled_at_gen` | 记录生成时开关状态，供回滚判断"是否剥离" |

#### 2.8.5.3 对比表结构

| 落点 | 字段 | 说明 |
| --- | --- | --- |
| 维度名 | `dimensions[i].translation` | 维度名多为短英文短语，仍需译 |
| 单元格 | `cells[i][j].translation` | `cells[i][j]` 既有 `{text, citations}`，追加可选 `translation` |
| 注意事项 | `caveats[i].translation` | — |
| 表级统计 | `translation_summary` | 与卡片同构，便于前端复用 `summaryNotice()` |

#### 2.8.5.4 与核心字段的隔离

| 禁止 | 原因 |
| --- | --- |
| 把译文写入 `item.text` / `cell.text` | 会污染导出、复制、引用抽取、`.md` 导出与既有 4.x 断言 |
| 用译文替换 `cell.text` 做排序/去重 | 会改变对比表的语义与既有排序稳定性（5.4.1-6） |
| 让 `translation.text` 参与 `anchor.verify_all` | 译文不来自论文，校验必然失败 |

### 2.8.6 存储布局与容量

#### 2.8.6.1 目录布局

```
data/workspaces/<wid>/batches/<bid>/
├── translations/
│   ├── index.json                     # 批次级索引：总数、容量、配额占用、最后清理时间
│   └── shards/
│       ├── 00.json                    # bucket = text_hash 前 2 位十六进制，共 256 个可能
│       ├── 1a.json
│       └── ...
```

选择"按哈希前 2 位分片"而非"单文件"或"每条约一文件"：

| 方案 | 单批次 20MB 时的表现 | 结论 |
| --- | --- | --- |
| 单文件 `translations.json` | 每次读写整个 20MB，命中一条也要全量解析 | ✗ |
| 每条约一文件 | 数千个小文件，Windows 下目录遍历与备份排除都变慢 | ✗ |
| 256 分片 | 平均单分片 ~80KB，读写成本与条目数解耦；分片数固定，无需目录遍历 | ✓ |

#### 2.8.6.2 `index.json`

```python
{
  "format_version": 1,
  "batch_id": "b_3f9c",
  "entries": 1284,
  "bytes": 14336211,
  "buckets": {"00": 4, "1a": 7},
  "engine": "openai-compat/2026-11-19",
  "last_used_at": "2026-11-19T12:04:55Z",
  "last_evicted_at": "2026-11-19T11:20:00Z",
  "quota": {"max_bytes": 20971520, "used_bytes": 14336211}
}
```

`index.json` 是**统计缓存**，不是真相源：若与分片实际内容不一致，以分片为准并在下次写入时重建（见 2.8.14 的 `cache_index_mismatch` 分支）。这样可避免索引损坏导致整批译文不可用。

#### 2.8.6.3 分片结构

```python
{
  "format_version": 1,
  "bucket": "1a",
  "entries": {
    "sha256:9a1f...": {
      "text_hash": "sha256:9a1f...",
      "src_lang": "en", "dst_lang": "zh",
      "text": "……", "status": "ok",
      "engine": "openai-compat/2026-11-19",
      "chars": 268,
      "translated_at": "…", "last_used_at": "…"
    }
  }
}
```

#### 2.8.6.4 去重键与"不跨批次复用"

| 规则 | 设计 |
| --- | --- |
| 去重键 | `text_hash`（同批次内内容相同即命中，5.2B.2-9） |
| 跨批次 | **禁止复用**（6.13）。`load_translation_shard` 的入参强制含 `bid`，路径由 `bid` 拼接，从 API 层面就无法读到别的批次 |
| 跨工作区 | 禁止。路径前缀为 `data/workspaces/<wid>/` |
| 跨模型 | 由 `engine` 指纹判定失效；不同 engine 的条目可共存但视为 `stale` |

#### 2.8.6.5 容量与 LRU

| 参数 | 值 | 触发动作 |
| --- | --- | --- |
| 单批次上限 | 20 MB | 写入前预检；超限则按 `last_used_at` 升序淘汰该批次条目 |
| 工作区上限 | 200 MB | 按批次 `last_used_at` 升序，整批淘汰最久未用的 `translations/` 目录 |
| 单条上限 | 400 字 | 超出则该条 `status = "ok"` 但 `truncated = true`，`chars` 按截断后计 |
| 淘汰粒度 | 条目级（批次内）/ 批次级（工作区内） | 批次级淘汰产出 `purged_batches` 列表，写日志 |
| 是否计入存储配额 | **计入**（默认方案，见 2.8.0.4 Q4） | `translation_cache_stats()` 单独暴露，便于设置页分摊显示 |

**为什么工作区级别用整批淘汰而不是条目级**：条目级淘汰需跨批次排序全部条目（200MB 量级下需读 256×N 个分片），成本远高于整批删除；而"批次"本身就是用户心智中的数据单位，整批淘汰可用"该批次的译文已清理，重新打开将重新生成"解释。

#### 2.8.6.6 写入与并发

| 关注点 | 设计 |
| --- | --- |
| 原子性 | 全部写入经 `infra/writer.WRITER.run_sync` + `atomic_write_bytes`（临时文件 + `os.replace`），与既有卡片/表格写入同一串行队列 |
| 读写一致性 | 读不加锁，允许读到上一版本；写为全分片替换，不会出现半写 |
| 索引更新 | 分片写成功后再更新 `index.json`；索引写失败不影响译文可用性 |
| 并发抑制 | 同一 `text_hash` 在同一进程内只允许一个在途请求（`dict` + 占位），其余复用其结果，避免重复外发 |
| 备份排除 | `workspace_service` 导出的白名单显式排除 `translations/`（6.13「备份不含独立译文缓存」）；恢复逻辑不校验该目录是否存在 |

### 2.8.7 缓存命中与失效

#### 2.8.7.1 命中判定

`plan()` 对每个 slot 依次执行，遇到第一个成立的条件即返回：

| 序 | 条件 | 结果 | 是否读磁盘 |
| --- | --- | --- | --- |
| 1 | `translation_enabled == false` | `absent` | 否（**关闭态不读缓存**，见 2.8.15.1） |
| 2 | `should_translate(source_text, src_lang) == false` | `skipped` | 否 |
| 3 | 进程内 `text_hash` 命中在途/已完成 | `ok` 或 `pending`（跟随在途状态） | 否 |
| 4 | `index.json` 中该 bucket 计数为 0 | `pending` | 仅读 index |
| 5 | 分片内存在该 `text_hash` 且 `status == "ok"` 且 `engine` 指纹一致 | `ok` | 读单个分片 |
| 6 | 分片内存在但 `engine` 不一致 | `stale` → 降级为 `pending` | 读单个分片 |
| 7 | 分片内 `status != "ok"` | 原样返回该状态（不自动重试，5.2B.1-11 重试 0 次） | 读单个分片 |

**先查 index 的意义**：`index.json` 记录每 bucket 的条目数，为 0 时可直接跳过磁盘分片读取，避免"整批从未翻译过"场景下的 256 次无效读。

#### 2.8.7.2 失效场景

| 触发场景 | 检测方式 | 处理 | 用户可见 |
| --- | --- | --- | --- |
| 论文原文变更（重新导入同 `pid`） | 批次 `content_hash` 变化 → 新 `bid` | 旧批次缓存仍在但不再被引用；由容量 LRU 自然清理 | 无感 |
| 重新解析（段落分片变化） | `quote` 内容变化 → `text_hash` 变 | 旧条目成为孤儿，LRU 淘汰 | 无感 |
| 模型或版本变更 | `engine` 指纹不匹配 | 标记 `stale`，重新翻译 | 短暂 `pending` |
| `format_version` 升级 | 分片 `format_version != 1` | 该分片整体忽略并重建（**不迁移**，因译文可重算） | 无感 |
| 分片文件损坏（非法 JSON） | `json.JSONDecodeError` | 该 bucket 视为空，覆盖写入；日志 `translation_cache_corrupt` | 无感 |
| 索引与分片不一致 | 计数/字节数偏差超阈值 | 以分片为准重建索引 | 无感 |
| 用户手动清理 | `DELETE /api/v1/batches/{bid}/translations` | 删目录 + 重建空 index | 提示"该批次译文已清理" |
| 开关被关闭后重新开启 | 开关状态变化 | 缓存仍有效，直接命中 | 立即显示译文 |

**关键：缓存失效永不导致"原文丢失"**。所有失效路径只影响 `translation` 字段是否存在，`text` 与 `quote` 完全独立。

#### 2.8.7.3 命中率与观测

`translation_cache_stats()` 返回 `{entries, bytes, hits, misses, hit_rate, evicted}`。`hits/misses` 为进程级累计值，不持久化（重启归零），仅用于 2.8.14 的可观测性面板与性能预算验证。

### 2.8.8 模型调用契约

#### 2.8.8.1 消息构造

复用 `infra/llm_client.complete()` 的既有通道（Base URL / Key / 模型名全部沿用 `model.json`），**不新增任何配置项与外发域名**（边界 B5）。仅在其上新增 `translate()` 一个入口函数。

系统提示词（`core/translation/prompt.py:SYSTEM_PROMPT`）必须包含以下六条硬约束，缺一不可：

| # | 约束 | 防止的失败 |
| --- | --- | --- |
| 1 | 只输出译文，不解释、不加前后缀、不使用 Markdown | 解析失败 |
| 2 | 严格按输入编号顺序返回 JSON 数组，`id` 与输入一致 | 错位回填（最危险） |
| 3 | 逐条独立翻译，禁止跨条合并或拆分 | 条目数减少（违反 5.2B.1-11） |
| 4 | 保留原文中的数字、单位、符号、公式片段、引用编号 | 数值失真（4.x 红线） |
| 5 | 不增删信息，不做总结、不扩写、不"润色"原意 | 与原文冲突（5.2B.4-6） |
| 6 | 无法确定术语时保留英文原词，不要臆造 | 术语错译 |

#### 2.8.8.2 请求体

```python
# infra/llm_client.translate() 内部构造，实际走 _post_json
{"model": "<沿用>", "temperature": 0, "messages": [
   {"role": "system", "content": SYSTEM_PROMPT},
   {"role": "user", "content": json.dumps({"src_lang": "en", "dst_lang": "zh",
       "items": [{"id": 0, "text": "..."}, {"id": 1, "text": "..."}]}, ensure_ascii=False)}]}
```

| 参数 | 取值 | 理由 |
| --- | --- | --- |
| `temperature` | `0` | 翻译需确定性；避免同一 `text_hash` 因随机性产生不同译文而破坏缓存语义 |
| 单次 `items` 字符总量 | ≤ 3000（5.2B.1-9） | `TRANSLATE_MAX_CHARS`，与 `MAX_PROMPT_CHARS` 独立，因为翻译请求还含 system prompt 开销 |
| 单段切分粒度 | ≤ 1500 字 | **是切分粒度，不是配额**（5.2B.1-9 明确） |
| 一次请求内段数 | 1–2 段（≤3000 字） | 见 2.8.0.4 Q1 默认方案 |
| 重试 | 0 次 | 5.2B.1-11；超时即 `timeout`，由用户显式"补译"触发（计入 3 次额度） |

#### 2.8.8.3 分段与拼接

`build_segments(items, max_chars=1500)` 采用**贪心装箱**：按 `order` 顺序向当前段追加，若"追加后字数 > 1500"则封段开新段。**禁止按字符硬切单条 item**——一条 1200 字的引用必须整条进入某段，否则译文会被腰斩，且无法与 `slot_id` 对齐。

| 场景 | 处理 |
| --- | --- |
| 单条 > 1500 字 | 该条独占一段并允许超出 1500（但总请求仍受 3000 约束；若单条 > 3000 则该条直接 `quota_exceeded`，不发外发） |
| 段内条目数 > 20 | 按 20 条封段，减少模型"漏条"概率 |
| 拼接 | 按 `id` 回填，**不按返回顺序**；`parse_batch` 要求 `id` 集合与 `expected_ids` 完全相等，多一条少一条都判整批失败 |

#### 2.8.8.4 响应解析与校验

`parse_batch(raw, expected_ids) -> dict[int, str]` 的三层校验：

| 层 | 检查 | 失败处理 |
| --- | --- | --- |
| L1 语法 | 剥离 ```json 围栏后 `json.loads` 成功、顶层为数组 | 整批 `failed`（不猜测修补） |
| L2 结构 | 每个元素含 `id: int` 与 `text: str`；`set(ids) == set(expected_ids)` | 整批 `failed` |
| L3 内容 | 逐条调用 `validate_item(source, translated, src_lang)` | 单条 `failed`，其余保留 |

`validate_item` 的判定项：非空、非原文回显（去除标点空白后与原文完全相同则判失败）、`dst_lang` 判定为中文（CJK 字符占比阈值）、数字集合一致（`numeric_tokens` 完全相等）、长度比例在 `[0.15, 4.0]` 区间（防截断/防扩写）。

#### 2.8.8.5 超时与错误映射

| 阶段 | 超时 | 说明 |
| --- | --- | --- |
| 建连 | 3s | `TRANSLATE_CONNECT_TIMEOUT` |
| 读取 | 5s | `TRANSLATE_READ_TIMEOUT` |
| 整体上限 | 8s | 5.2B.1-11；以 `time.monotonic()` 计，覆盖分段循环的总耗时 |

| 底层异常 | 映射的 `status` | 错误码（不新增） |
| --- | --- | --- |
| 连接超时 / 读超时 | `timeout` | 无（仅内部状态，不向前端抛错） |
| 401/403 | `failed` | `E_OFFLINE` + `detail.sub = "translate_unauthorized"` |
| 5xx / 网络错误 | `failed` | `E_OFFLINE` + `detail.sub = "translate_upstream"` |
| 解析失败 | `failed` | 无（内部状态） |
| 离线（`_gate` 拦截） | `skipped`（整批） | `E_OFFLINE` + `detail.sub = "translate_offline"` |

**翻译失败一律不阻断主流程**：`translate()` 永不向 `card_service`/`qa_service`/`compare_service` 抛异常，全部以 `status` 表达，因此主接口的既有状态码集合完全不变（满足"不新增错误码"）。

#### 2.8.8.6 脱敏边界

外发内容**只允许**是待译文本本身 + 语言标记 + 编号。禁止外发：文件路径、批次 id、论文标题与作者、用户问题原文、检索片段上下文、`pid`、任何本地配置。实现上 `translate()` 只接受 `items[{id, text}]`，其签名层面就无法传入其他字段。

### 2.8.9 配额与截断算法

#### 2.8.9.1 两类配额的消费顺序

```plantuml
@startuml
start
:按 order 升序遍历 slots;
if (展示配额已满?) then (是)
  :该 slot = quota_exceeded;
  :继续遍历但不外发;
else (否)
  if (缓存命中?) then (是)
    :返回 ok（消耗展示配额，不消耗外发）;
  else (否)
    if (外发预算已满?) then (是)
      :该 slot = quota_exceeded;
    else (否)
      :加入待发队列（累计 chars、段数）;
    endif
  endif
endif
stop
@enduml
```

遍历**必须走完全部 slots**，即使配额已满也要为剩余 slot 打上 `quota_exceeded`，以保证"未译项"计数准确、前端提示完整。

#### 2.8.9.2 展示配额表

| 维度 | 上限 | 计数口径 | 超限后的行为 |
| --- | --- | --- | --- |
| 单条译文 | 400 字 | `chars(translation.text)` | 截断到 400 并置 `truncated = true`，仍算 `ok` |
| 单次回答译文 | 1600 字 | 所有 `qa` slot 译文之和 | 从最后一条起转 `quota_exceeded`，**引用配额独立计算** |
| 其中引用 | 1200 字 | 仅 `kind == "citation"` 之和 | 引用译文超限即 `quota_exceeded`；原文引用条数不变 |
| 单卡 | 3000 字 | 卡内全部译文之和 | 按 `order` 截断 |
| 单表 | 6000 字 | 表内全部译文之和 | 按 `order` 截断 |
| 单任务累计 | 9000 字 | 外发侧：所有 `source_text` 字数之和 | 达上限即停发（5.2B.1-9） |
| 单任务次数 | 3 次 | 外发 `translate()` 调用次数 | 达上限即停发 |

**引用 1200 字是 1600 字的子额度还是独立额度**：spec 5.2B.2-7 表述为"其中引用 ≤1200"，故实现为**子额度**——引用译文计入 1600 总量，但同时受 1200 单独约束。这样既满足"其中"的语义，又保证非引用部分至少还有 400 字空间。若需求方要求引用额度独立于 1600（即两者相加可达 2800），需回需求确认，届时只需改 `DisplayQuota` 的 `answer_max` 计数范围，不影响缓存与接口。

#### 2.8.9.3 部分成功回写

| 情形 | 缓存写入 | 说明 |
| --- | --- | --- |
| 整批 `ok` | 全部条目写入分片 | 正常路径 |
| 部分条目 `failed` | **只写成功的条目**，失败条目不写 | 避免把 `failed` 固化成"永不再试"；下次 `plan()` 自然重新排队 |
| 整批 `timeout` | 不写 | 无法确定哪些已生成 |
| `quota_exceeded` | 不写 | 未发生外发 |
| 达到 9000 字 / 3 次中途停止 | 已成功的批次写，未发的槽位不写 | 5.2B.1-11「按原顺序翻译、达上限即停」 |

#### 2.8.9.4 "条目一条都不减少"的结构性保证

| 可能违反的写法 | 本设计为何不会发生 |
| --- | --- |
| 翻译后过滤掉失败条目 | 译文存放在 `translation` 子字段，删除译文不影响 `items`/`cells`/`citations` 长度 |
| 引用去重导致条数减少 | 去重作用于**译文缓存**，不作用于 `citations` 列表；引用列表由 `anchor` 产出后冻结 |
| 截断导致条目被合并 | `DisplayQuota` 只截断单条文本长度与状态，不做合并 |
| 前端只渲染有译文的条目 | 2.8.13 强制"有译文/无译文"两分支都渲染 `text` |

#### 2.8.9.5 并发下的全局串行

9000 字 / 3 次是**单任务**额度。任务的天然边界是 `task_id`（卡片生成、表格生成、单次问答各为一个任务）。进程内以 `task_id` 为键维护 `TranslationBudget`，`WRITER` 队列保证同一时刻只有一个任务在写缓存，因此不存在两个任务竞争同一份额度的可能。跨进程不在范围内（本项目单进程运行，见 2.1.1）。

### 2.8.10 集成点与执行时机

#### 2.8.10.1 同步 / 异步决策

这是本章最关键的架构决策，直接决定"是否阻塞原文展示"。

| 方案 | 卡片首屏额外耗时 | 问答额外耗时 | 复杂度 | 是否阻塞原文 |
| --- | --- | --- | --- | --- |
| S1 全同步：`plan()` 内未命中就当场外发 | +0–24s（3 次 × 8s 上限） | 同左 | 低 | **是**（不可接受） |
| S2 全异步：主接口只返回原文，前端轮询 | +0ms | +0ms | 高（需任务状态、轮询、失败重投） | 否 |
| S3 混合：**响应内只查缓存**；未命中返回 `pending`；前端按需调用 `fill` | +≤200ms（纯本地 IO） | 同左 | 中（1 个新接口、1 个前端组件） | 否 |

**采纳 S3。** 理由：

1. 保存/生成接口的既有语义是"结果落盘即可见"，引入 8s × 3 的外发等待会让"速读卡生成"从秒级变分钟级，违反 2.6.2 既有性能预算。
2. 缓存命中时用户零等待即可看到译文（"二次打开论文"的主场景）；首次生成时先看到原文，再点"生成译文"——这也符合 5.2B.3 的交互流程（默认展开译文，但未命中时提供入口）。
3. 不引入轮询框架，`fill` 是普通的同步请求，前端只需一次 `await`。

**"默认展开"与 `pending` 的关系**：5.2B.1-19 要求译文默认展开。设计上把"默认展开"理解为**译文存在时默认展开**；`pending` 时展示原文 + 一个"生成译文"按钮，用户点击后结果就地替换并保持展开。这样既满足默认展开，又不强制阻塞首屏。

#### 2.8.10.2 三类服务的接入点

| 服务 | 接入位置 | 调用 | 失败影响 |
| --- | --- | --- | --- |
| `card_service.generate_card()` | `_build_sections()` + `anchor.verify_all` + `repo.save_card` **之后** | `plan("card", slots)` → `apply_to_card(card, planned)` → 再 `save_card` 一次（只更新 `translation` 字段） | 译文缺失，卡片其余字段完好 |
| `card_service.get_card()` | 读盘后 | 若 `translation_enabled == false` 则剥离 `translation` 字段返回 | 只影响译文可见性 |
| `qa_service.ask()` | `groups`/`citations` 组装完成、`append_record` 之前 | `plan("qa", slots)`；`citations[i]` 追加四字段；`record["translation_stats"]` | 记录仍正常追加 |
| `compare_service.generate_table()` | `cells`/`caveats` 组装、`save_table` 之后 | `plan("table", slots)` → `apply_to_table()` → 二次 `save_table` | 表格其余字段完好 |

**为什么卡片/表格要写两次盘**：第一次写保证主结果先落盘（即使译文阶段进程崩溃，用户也能看到完整卡片）；第二次只更新 `translation` 子字段。相比"先在内存拼好一次写盘"，代价是多一次 KB 级写入，收益是"译文阶段异常不影响主结果可见性"这一硬约束。

#### 2.8.10.3 与 `WRITER` 队列的关系

`generate_card` 与 `generate_table` 已在 `WRITER.run_sync` 内执行。译文阶段**不额外占用队列**，而是复用当前任务槽位内的顺序执行；只有缓存写入本身通过 `repo.save_translation_shard` 触发一次嵌套的 `run_sync` 投递，由单写者队列串行化。嵌套投递是安全的（`WRITER` 为 FIFO 队列，非重入锁），但设计上要求译文写缓存**必须在主结果写盘之后**，避免长耗时外发占住队列阻塞其他任务写盘。

#### 2.8.10.4 `fill()` 的请求内流程

```plantuml
@startuml
start
:接收 items[{slot_id, text_hash, source_text}];
:校验开关（关闭 → E_CONFLICT/translation_disabled）;
:校验每条 text_hash == text_hash(normalize_source(source_text)) 且 slot 已登记;
:按 order 排序，装入 TranslationBudget（3 次 / 9000 字）;
while (预算未耗尽 且 段未处理完?) is (是)
  :构造 messages（≤3000 字 / ≤2 段）;
  :translate(cfg, items) 8s 上限;
  :parse_batch + validate_item;
  :成功条目写分片;
endwhile (否)
:返回 {results: {slot_id: {status, text, chars, truncated}}, budget_used};
stop
@enduml
```

`fill()` 幂等性：同一 `slot_id` + 同一 `text_hash` 重复调用且缓存已命中时，直接返回命中结果，不消耗额度。

### 2.8.11 接口设计

新增 3 个接口编号（39–41，共 4 个方法端点；其中 41 为内部接口），承接 2.2.2 的 38 条。全部为同源 `fetch` 调用，遵循既有 `web/router.Router.add(method, template, handler, name, internal)` 注册方式。

| 编号 | 方法 | 路径 | 名称 | internal | 稳定性 |
| --- | --- | --- | --- | --- | --- |
| 39 | `GET` | `/api/v1/settings/translation` | 读取双语设置 | 否 | 稳定 |
| 39 | `PATCH` | `/api/v1/settings/translation` | 修改双语开关 | 否 | 稳定 |
| 40 | `POST` | `/api/v1/translation/fill` | 按需补译 | 否 | 稳定 |
| 41 | `DELETE` | `/api/v1/batches/{bid}/translations` | 清理批次译文缓存 | 是 | 实验 |

> 路由注册数由 38 变为 41（`internal=True` 由 1 条增至 2 条，故 `include_internal=True` 计数 41、默认计数 40）。**`tests/test_api_contract.py` 中对应断言必须同步**，此改动在设计层面已登记，见 2.8.16 T-B11。
>
> **计数口径更正（T160/T161 实测）**：上句中的 41 是接口编号最大值，不是注册方法端点总数。实际注册为公开 40 条 + `internal=True` 2 条，合计 42 条（`include_internal=True` 计数 42、默认计数 40）。以 `tests/test_api_contract.py` 的可推导断言为准，更正条目见第三章变更记录。

两条设计取舍需要说明：

1. **`internal` 的语义沿用既有实现**：`Route.internal` 仅控制 `Router.routes()/count()` 的枚举（`web/router.py:90-98`），不影响路由是否可达。因此接口 41 标为内部（与既有接口 32 `diagnostics` 同类），供存储页的清理按钮调用，但不进入对外能力清单。
2. **接口 40 不带 `{bid}` 路径段**：`slot_id` 形如 `card:summary:0`，本身不含批次信息，故请求体显式携带 `batch_id`。这样保持路径语义为"对已登记槽位的补译请求"而非"批次子资源操作"，且 `slot_id` 的格式（2.8.3.2）成为唯一寻址依据。

#### 2.8.11.1 接口 39：双语设置

```python
GET /api/v1/settings/translation
200 -> {"enabled": true, "available": true, "degraded_reason": null,
         "default_when_missing": true, "target_lang": "zh", "limits": {...}}
```

```python
PATCH /api/v1/settings/translation
{"enabled": false, "confirm": false}
200 -> {"enabled": false, "available": true, "changed": true}
```

| 项 | 说明 |
| --- | --- |
| 前置条件 | 无（无批次依赖，属于全局配置） |
| 后置条件 | 写 `data/config/service.json` 的 `translation_enabled`；**不清缓存**（保留以便重新开启后立即命中） |
| 幂等 | 是。相同 `enabled` 重复提交返回 `changed: false` |
| `available` | = `_is_enabled(model, service)`，即"有地址 ∧ 非离线 ∧ last_test.ok"（复用 `config_service._is_enabled`） |
| `degraded_reason` | `"offline"` / `"model_unavailable"` / `"disabled_by_user"` / `null` |
| 错误 | 类型错误 → `E_VALIDATION` + `detail.sub = "enabled_not_bool"` |

`available` 与 `enabled` 正交：`enabled=true` 且 `available=false` 时为"用户开着但当前不可用"，前端显示灰色开关 + 原因，**不自动改写用户的开关值**（避免用户离线一次被动关掉偏好）。

#### 2.8.11.2 接口 40：按需补译

```python
POST /api/v1/translation/fill
{"batch_id": "b_3f9c", "slot_ids": ["card:summary:0"], "task_id": "t_88",
 "items": [{"slot_id": "card:summary:0", "text_hash": "sha256:...", "source_text": "..."}]}
200 -> {"results": {"card:summary:0": {"status": "ok", "text": "…", "chars": 42, "truncated": false}},
        "budget": {"used_calls": 1, "used_chars": 268, "max_calls": 3, "max_chars": 9000},
        "untranslated": ["card:findings:2"]}
```

| 项 | 说明 |
| --- | --- |
| 前置条件 | 开关开启；`available == true`；`batch_id` 存在；`items` 非空且每条哈希校验通过 |
| 后置条件 | 命中缓存的直接返回；未命中的按 2.8.9 顺序翻译并写缓存 |
| 幂等 | 是（命中即返回，不重复外发、不重复计费） |
| 上限 | 单次请求 `items` 总字数 ≤ 9000；超出 → `E_VALIDATION` + `detail.sub = "too_large"` |
| 超时 | 单次外发 8s；整体上限 24s（3 次）；超时条目返回 `timeout` 状态而非 HTTP 错误 |
| 错误 | 开关关闭 → `E_CONFLICT` + `detail.sub = "translation_disabled"`；离线 → `E_OFFLINE` + `detail.sub = "translate_offline"`；哈希不符 → `E_VALIDATION` + `detail.sub = "hash_mismatch"`；未知 slot → `E_VALIDATION` + `detail.sub = "unknown_slot"` |
| 安全 | 只接受已登记 `slot_id`（来自同一 `batch_id` 的 plan 记录）；不提供"任意文本翻译"能力（边界 B5） |

**为什么必须带 `source_text`**：2.8.3.5 已论证缓存不存原文。为防篡改，服务端重新计算 `text_hash(normalize_source(source_text))` 并与 `text_hash` 比对，不一致即拒。

#### 2.8.11.3 接口 41：清理批次译文

```python
DELETE /api/v1/batches/{bid}/translations?confirm=true
200 -> {"batch_id": "b_3f9c", "purged_entries": 1284, "freed_bytes": 14336211}
```

| 项 | 说明 |
| --- | --- |
| 前置条件 | `bid` 存在；`confirm=true`（否则 `E_VALIDATION` + `detail.sub = "confirm_required"`） |
| 后置条件 | 删除 `translations/` 目录并重建空 `index.json` |
| 幂等 | 是。目录不存在时返回 `purged_entries: 0` 且 200 |
| 影响面 | 只删译文，不动 `card.json`/`table.json`/`records.jsonl`；已生成的卡片中 `translation` 字段保留（属于结果快照），后续重新打开仍显示 |
| 稳定性 | 实验级（内部工具接口，UI 仅存储页调用） |

#### 2.8.11.4 与既有接口的关系

| 既有接口 | 增量 |
| --- | --- |
| 12 `POST /api/v1/batches/{bid}/qa` | `citations[].quote_translation/translation_status/translation_lang/translation_meta` 为新增可选字段；顶层 `translation_summary` |
| 15 `GET .../papers/{pid}/card` | 响应中 `sections.*.items[].translation`、`translation_summary`、`translation_enabled_at_gen` 为**新增可选字段** |
| 18 `GET .../comparisons/{tid}` | `cells[][].translation`、`dimensions[].translation`、`caveats[].translation` |
| 33 `GET /api/v1/capabilities` | 新增 `translation: {available, enabled, degraded_reason, target_lang, limits}` 段 |
| 26 `GET /api/v1/settings`、27 `PATCH /api/v1/settings` | 新增可选 `translation_enabled` 字段 |

**所有增量字段均为可选**：老客户端、老测试断言（结构等值）不受影响；新增字段缺省时前端按 `absent` 处理。

### 2.8.12 配置项

#### 2.8.12.1 `service.json` 增量

```json
{"format_version": 1, "offline": true, "mode": "retrieval", "log_level": "INFO",
 "translation_enabled": true}
```

| 字段 | 类型 | 默认 | 兼容策略 |
| --- | --- | --- | --- |
| `translation_enabled` | `bool` | `true`（5.2B.1-5 默认开启） | 字段缺失时 `_default_service()` 补 `true`；`format_version` 保持 1（**不升版**，见 2.8.0.1 B7） |

读取顺序（`config_service.translation_gate()`）：

1. 文件不存在 / 非法 JSON → 视为 `enabled = true`（默认开启），记录 `config_repaired` 日志；
2. 字段类型非 `bool` → 视为 `true` 并在下一次写配置时纠正；
3. 字段存在 → 取该值。

**为什么字段缺失默认为 true 而不是 false**：需求明确"默认开启"（5.2B.1-5）。若默认为 false，老用户升级后永远看不到双语，且无法区分"用户关的"与"从未配置"。

#### 2.8.12.2 生效判定的四层短路

`available` 的判定必须按固定顺序，否则会出现"离线却显示可用"：

| 序 | 判定 | 结果 |
| --- | --- | --- |
| 1 | `translation_enabled == false` | 不生成、不读缓存、不报错（2.8.15.1） |
| 2 | `service.offline == true` | `available = false`，`degraded_reason = "offline"`，**零外发** |
| 3 | 模型地址为空 / `last_test.ok == false` | `available = false`，`degraded_reason = "model_unavailable"` |
| 4 | 以上均通过 | `available = true` |

注意第 1 层优先于第 2 层：关闭态下连"离线"提示都不应出现，用户看到的就是纯原文界面。

#### 2.8.12.3 `capabilities.translation` 段

```python
{"available": true, "enabled": true, "degraded_reason": null,
 "target_lang": "zh",
 "limits": {"item": 400, "answer": 1600, "citation": 1200, "card": 3000, "table": 6000,
            "task_chars": 9000, "task_calls": 3, "request_chars": 3000, "segment_chars": 1500}}
```

`limits` 在此下发而非硬编码在前端，保证"页面提示的数字"与"服务端实际执行的数字"永远一致。5.2B.1-15 要求的"设置页说明"直接读该结构渲染。

#### 2.8.12.4 模型配置零改动

`data/config/model.json` **不新增字段**（仍为 `base_url` / `api_key` / `model`）。翻译与问答共用同一模型；理由：新增"翻译专用模型"会引入第二个外发通道与第二套凭证管理，违反边界 B5 与零第三方依赖的简化目标。

### 2.8.13 前端方案

#### 2.8.13.1 组件划分

新增 `static/js/components/bilingual.js` 三个纯函数式组件（返回 `Node`，全部经 `dom.js:el()` 构造，**禁止 `innerHTML`**，对应 2.8.2.2 N5）：

| 组件 | 签名 | 职责 |
| --- | --- | --- |
| `translationBlock(opts)` | `{sourceText, original, status, chars, truncated, collapsible, defaultOpen}` | 渲染"原文 + 译文"双语块，统一处理九种状态的展示分支 |
| `copyOriginalButton(text, label)` | 返回按钮节点 | 复制**原文**（不复制译文），复用既有剪贴板实现 |
| `summaryNotice(summary)` | `{total, ok, quota_exceeded, failed, chars}` | 顶部一次性说明：`已翻译 15/18 条，2 条超出译文额度` |

#### 2.8.13.2 各视图改造

| 视图 | 文件 | 改造点 |
| --- | --- | --- |
| 速读卡 | `views/card.js` | 每栏目条目改为 `translationBlock({collapsible: true, defaultOpen: true})`；顶部插 `summaryNotice`；栏目标题右侧显示语言徽标 |
| 问答 | `views/qa.js` | 答案要点、结论段落双语；引用列表调用 `citation.js` 的增量接口；页面顶部 `summaryNotice` |
| 引用 | `components/citation.js` | 每条引用卡片底部追加「查看中文译文」折叠入口（**默认收起**，5.2B.1-19）；展开后渲染 `quote_translation`；`status != ok` 时显示对应文案 |
| 对比表 | `views/compare.js` | 单元格内原文在上、译文在下（灰底小字）；维度名同样双语；`caveats` 双语 |
| 设置 | `views/settings.js` | 新增「双语输出」开关、`degraded_reason` 提示、`limits` 数值说明（读 `capabilities.limits`） |
| 存储 | `views/storage.js` | 容量卡片新增"译文缓存"分项（读接口 23 新增的 `translation_cache` 段）；批次行提供"清理译文"按钮 → 内部接口 41（`confirm` 二次确认，复用 `components/confirm.js`） |
| 语言标签 | `fmt.js` | 复用 `LANG_LABELS/fmtLang`；新增 `fmtTranslationStatus(status)` 把九态映射为固定中文文案，集中管理文案避免多处硬编码 |

#### 2.8.13.3 布局与交互规范

| 项 | 规范 |
| --- | --- |
| 默认展开 | 正文段落译文**默认展开**；引用译文**默认收起**（5.2B.1-19 明确两者不同） |
| 语言徽标 | 原文侧显示 `EN`（或检测到的语言），译文侧显示 `ZH`；混排段落显示 `英→中` |
| 免责文案 | 每个双语块下方固定一行：`机器翻译 · 仅辅助理解 · 引用以原文为准` |
| 未生成 | `pending` 显示"生成译文"按钮（调用接口 40）；`failed/timeout/dropped` 显示灰字文案，不提供自动重试按钮，只提供"重试"（计入 3 次额度） |
| 超额度 | 固定文案 `未生成译文（超出译文额度）`，**不带重试按钮**（再试也必然超限） |
| 复制 | 每条双语块提供"复制原文"；不提供"复制译文"快捷入口（避免译文被当作引用来源） |
| 离线 | 顶部一次性横幅 `离线模式：未生成译文（原文为准）`（5.2B 引言），全页只出现一次，不逐条重复 |
| 窄屏 | 译文块在 `max-width: 720px` 下改为上下堆叠（原文在上），徽标移到行首 |
| 无障碍 | 双语块用 `aria-label` 区分"原文/译文"；折叠按钮带 `aria-expanded`；状态文案为纯文本，可被读屏软件朗读 |
| 加载态 | `pending` 使用骨架条，不使用旋转遮挡原文 |

#### 2.8.13.4 渲染契约

前端唯一的译文取值入口是 `item.translation?.status ?? "absent"`，任何视图不得自行推断状态。`absent` 与 `skipped` 输出**与原版完全一致**的 DOM 结构，确保"关闭双语后的界面与改动前逐像素一致"，便于回滚验收与前端快照测试。

### 2.8.14 失败矩阵与可观测性

#### 2.8.14.1 覆盖 spec 5.2B.4 的 12 项异常

| # | 异常场景（spec 5.2B.4） | 检测点 | 系统行为 | 用户可见 | 留痕字段 |
| --- | --- | --- | --- | --- | --- |
| 1 | 模型不可用（地址空/测试失败） | `translation_gate()` 第 3 层 | 全部 slot `pending` → 不外发 | 顶部提示"翻译模型不可用，原文为准" | `degraded_reason=model_unavailable` |
| 2 | 请求超时（>8s） | `translate()` 整体计时 | 该批 `timeout`，不写缓存 | 条目灰字"未生成译文（超时）" | `status=timeout`，`elapsed_ms` |
| 3 | 鉴权失败（401/403） | HTTP 状态码 | 该批 `failed` | "未生成译文（翻译失败）" | `detail.sub=translate_unauthorized` |
| 4 | 响应不可解析 | `parse_batch` L1/L2 | 整批 `failed` | 同 #3 | `parse_error=json/structure` |
| 5 | 译文语言不符（未产出中文） | `validate_item` CJK 占比 | 单条 `failed` | 单条灰字 | `fail_reason=lang_mismatch` |
| 6 | 译文与原文冲突（数值/长度异常） | `numeric_tokens` 比对、长度比 | 单条 `failed` | 单条灰字 | `fail_reason=numeric_mismatch/ratio` |
| 7 | 引用部分失败 | 逐条 `status` | 失败条目 `failed`，其余 `ok`；**引用条数不变** | 失败条目显示原文 + 灰字 | `citation_failed_count` |
| 8 | 使用中切到离线 | 第 1 层开关 + `_gate` | 新请求 `skipped`；已生成译文保留 | 横幅"离线模式：未生成译文（原文为准）" | `degraded_reason=offline` |
| 9 | 额度耗尽（9000 字 / 3 次 / 各展示上限） | `TranslationBudget` / `DisplayQuota` | 剩余 slot `quota_exceeded` | 固定文案"未生成译文（超出译文额度）" | `quota_hit=task_chars/task_calls/item/answer/citation/card/table` |
| 10 | 中文论文误触发翻译 | `should_translate()` CJK 阈值 | `skipped` | 无任何译文痕迹 | `skip_reason=already_zh/too_short/no_letters` |
| 11 | 缓存损坏 / 索引不一致 | JSON 解析异常 / 计数偏差 | 该 bucket 视为空并重建 | 无感（重新翻译一次） | `translation_cache_corrupt` / `translation_index_rebuilt` |
| 12 | 关闭后仍有历史译文 | 读取时开关判定 | 剥离 `translation` 字段 | 与关闭前完全一致的纯原文界面 | 无（不记录，避免日志噪音） |

#### 2.8.14.2 日志规范

| 事件 | 级别 | 必含字段 | 禁止包含 |
| --- | --- | --- | --- |
| 一次外发完成 | `INFO` | `task_id`, `kind`, `segments`, `items`, `src_chars`, `elapsed_ms`, `ok/failed/timeout` 计数 | 原文、译文、问题、路径 |
| 配额命中 | `INFO` | `quota_hit`, `used`, `max` | 文本内容 |
| 缓存淘汰 | `INFO` | `scope=batch/workspace`, `evicted`, `freed_bytes` | 条目内容 |
| 缓存损坏 | `WARNING` | `bucket`, `reason` | 分片内容 |
| 外发失败 | `WARNING` | `detail.sub`, `http_status`, `elapsed_ms` | 请求体、`api_key` |

**日志不含正文与凭证**：这是可观测性设计的硬约束，因为译文缓存本身刻意不存原文（2.8.3.5），若日志记录正文则等于绕过该约束。

#### 2.8.14.3 可观测性汇总

`translation_cache_stats()` + 进程内计数器共同构成一个只读快照，**以既有接口 23（`GET /api/v1/storage`）响应的新增可选段 `translation_cache` 暴露**，不新增第 4 条路由，避免继续扩散接口面：

```python
{"entries": 1284, "bytes": 14336211, "hit_rate": 0.83, "evicted": 12,
 "last_used_at": "...", "by_batch": {"b_3f9c": {"entries": 1284, "bytes": 14336211}}}
```

### 2.8.15 回滚开关与性能预算

#### 2.8.15.1 回滚开关的完整行为

`translation_enabled = false` 时必须同时满足以下六条（缺一即视为回滚不彻底）：

| # | 要求 | 实现点 | 验证用例 |
| --- | --- | --- | --- |
| R1 | 不新增任何外发 | `plan()` 第 1 层短路；`fill()` 前置校验直接拒绝 | T-B4 |
| R2 | 不读缓存 | 第 1 层短路在读盘之前 | T-B4 |
| R3 | 不报错 | 不抛异常、不返回新增错误码；`available` 仍可正常查询 | T-B7 |
| R4 | 原文照常展示 | `absent` 分支与原 DOM 完全一致 | T-B7 |
| R5 | 老数据可正常渲染 | 已有 `translation` 字段被剥离；老记录本就无该字段 | T-B6 |
| R6 | 不改动既有接口语义 | 主接口状态码集合不变 | T-B11 |

**"不读缓存"的必要性**：若关闭态仍读缓存，则磁盘 IO 与解析开销照旧，用户"关掉后变快"的预期落空，且一旦缓存损坏会在关闭态报错——违反 R3。

**回滚粒度**：只有全局开关，不提供"仅关闭引用译文"之类的细分开关。理由是细分开关需要独立的配额与缓存策略，复杂度不成比例，且 spec 未要求。

#### 2.8.15.2 性能预算

| 场景 | 基线（无双语） | 允许增量（双语开启） | 保障手段 |
| --- | --- | --- | --- |
| 速读卡首屏（缓存全命中） | 现有预算 | **≤ +200ms** | 只读 1–N 个分片；index 前置过滤 |
| 速读卡生成（未命中） | 现有预算 | **≤ +150ms** | 不外发，只做 plan 与 pending 标记 |
| 问答响应 | 现有预算 | **≤ +200ms** | 同上；引用译文计划与答案计划合并为一次遍历 |
| 对比表生成 | 现有预算 | **≤ +250ms** | 单元格数较多，允许略高；仍不外发 |
| 单次 `fill()` | — | ≤ 8s × 3 次（25s 上限） | 用户显式触发，不在关键路径 |
| 缓存写入 | — | ≤ 50ms/分片 | 单分片约 80KB，原子替换 |

**硬红线：翻译绝不阻塞原文展示。** 结构性保证是 `plan()` 内不存在网络调用（可由 `grep -n "llm_client\|translate(" app/card_service.py app/qa_service.py app/compare_service.py` 为空来机检），外发只存在于 `translate_service.fill()` 与 `infra/llm_client.translate()`。

#### 2.8.15.3 关闭态与开启态的一致性

| 检查 | 期望 |
| --- | --- |
| 同一批次在开关开/关下 `card.json` 的 `sections.*.items[].text` | 完全一致 |
| 同一批次在开关开/关下 `citations[].quote` | 完全一致 |
| `anchor` 输出（`page`/`para`/排序） | 完全一致（T-B5） |
| 导出 `.md` 内容 | 默认导出原文；不因开关变化 |

### 2.8.16 测试策略要点

设计层验证点（**不在本章写测试代码**，实现由 `spec-task-agent` 拆解）：

| 编号 | 用例 | 验证目标 | 构造要点 | 期望 |
| --- | --- | --- | --- | --- |
| T-B1 | 缓存命中与失效 | 6.13、5.2B.1-18 | 同一 `text_hash` 二次 `plan()`；再改 `engine` 指纹 | 第二次 0 外发命中；指纹变更后重新排队 |
| T-B2 | `quote` 不可变 | 5.2B.2-2 | 翻译前后对比 `citations[i].quote` 字符串 | 逐字相等；`page/para` 不变 |
| T-B3 | 配额截断不减少条目 | 5.2B.1-10/11 | 构造 20 条长文本、9000 字预算 | 外发恰 3 次/9000 字；条目数与引用数不变；剩余为 `quota_exceeded` |
| T-B4 | 离线零外发 | 5.2B 引言、2.8.12.2 | `offline=true` 下打通全部三类生成 | 外发调用计数为 0；缓存目录未创建；一次说明文案 |
| T-B5 | `anchor` 结果等价 | 5.2B.2-2 | 开关开/关各跑一次 | `verify_all` 输出完全相等 |
| T-B6 | 老数据兼容 | 2.8.4.3 | 使用无 `translation` 字段的历史 `records.jsonl` | 正常渲染，无异常，无迁移写入 |
| T-B7 | 关闭态一致 | 2.8.15.1 R1–R6 | 关闭后重复全部读写路径 | 0 外发、不读盘、无报错、DOM 与原版一致 |
| T-B8 | 数值保真 | 2.8.8.4 L3 | 含 `12.5%`、`p<0.001`、`n=48` 的原文 | `numeric_tokens` 完全一致；不一致条目判 `failed` |
| T-B9 | 去重 | 5.2B.2-9 | 同批次内 3 条相同 `quote` | 只外发 1 条，三处均 `ok` |
| T-B10 | 引用全失败不降级 | 5.2B.2 | 引用译文全部 `failed` | 答案要点译文仍展示；引用条数与 `quote` 不变 |
| T-B11 | 接口契约同步 | 2.8.11 | 检查路由注册计数 | 41 / 40（含/不含 internal）；既有 12/15/18/26/27/33 响应新增字段均为可选 |
| T-B12 | 容量淘汰 | 2.8.6.5 | 造满 20MB 批次缓存 | 按 `last_used_at` 淘汰；不删除主结果文件 |

**验收对照（spec 5.2B.1-24 的 (a)–(j)，逐项必须有对应用例，不允许"部分满足"）**：

| 验收项 | 内容要点 | 覆盖用例 | 判定方式 |
| --- | --- | --- | --- |
| (a) | 四类对象 100% 含原文+译文或显式未译原因 | T-B3、T-B10、2.8.5/2.8.4 结构检查 | 逐条断言 `translation.status` ∈ 九态且非 `ok` 时必有固定文案 |
| (b) | `quote` 逐字一致率 100%，译文进入 `quote` 条数为 0 | T-B2 | 字符串全等 + `grep` 断言 `quote` 中不含 CJK 译文特征 |
| (c) | 开/关两态引用校验、页码、段落定位 100% 相同（抽样 ≥50） | T-B5 | `anchor.verify_all` 输出逐字段 diff 为空 |
| (d) | 离线外发次数为 0 | T-B4 | 外发计数器 = 0 |
| (e) | 引用翻译全失败时引用条数不减、回答状态不变 | T-B10 | `len(citations)` 差值为 0；`determination` 不变 |
| (f) | 中文论文与中文内容译文对象数为 0，输出逐字一致 | 2.8.3.4 `skipped`、T-B7 | `count(status != skipped/absent) == 0` |
| (g) | 每条译文 100% 带免责标注 | 2.8.13.3、前端快照 | 每个双语块节点含固定文案 |
| (h) | 数值保真抽样 ≥50，偏差为 0 | T-B8 | `numeric_tokens` 集合相等 |
| (i) | 关闭后抽样 ≥10 对象与引入前逐字一致 | T-B7 | DOM/JSON 快照 diff 为空 |
| (j) | 人工复核 ≥30 条译文，事实性偏差为 0 | 2.8.8.1 prompt 硬约束 + 人工清单 | 复核记录逐条签字 |

全部用例只读 `spec.md` 中已定稿的数值，不引入新阈值。

## 2.9 双栏 PDF 解析修复（增量，对应 spec 5.1A / 7.2-4 / 7.2-5）

> 本章编号接续 2.8，是 2026-11-24 全量测试报告问题①「双栏 PDF 文本阅读顺序损坏」（串栏、单词粘连、标题夹入正文）的解析层修复方案。**不修改 2.1–2.8 的任何编号与结论**；凡与既有章节冲突之处，一律以既有章节为基线，本增量只改写 `core/pdfread` 的版式判定、行聚合与段落切分行为，以及 spec 5.1A.1-9 明令修正的重新解析入口。
>
> **根因（已在存量代码复核确认）**
>
> 1. `_group_rows`（`core/pdfread/segment.py:45-60`）先全页按纵向基线排序，同一纵向行内所有 span（含左右栏片段）按横向起点排序后 `"".join` 零空格直接拼接——串栏与单词粘连同源于此；
> 2. `iter_text_spans`（`core/pdfread/content.py:42-81`）只输出文本片段起点坐标，**无 span 宽度**，一切横向覆盖判定必须基于估算（字符数 × 字号 × 字宽系数）；
> 3. `join_hyphenation`（`segment.py:24-25`）依赖文本中的换行符 `\n`，而既有行拼接（`_join_rows`）从不产生 `\n`——**跨行断词合并在现有管线中从未生效**，行尾连字符断词被保留为 `demon- strating` 形态；
> 4. `reparse(data=None)`（`app/ingest_service.py:236-248`）重存旧段落并递增版本冒充重解析；前端「重新解析」按钮（`static/js/views/overview.js:50-65`）提交空 body，必然落入该冒充分支。
>
> **四条总纲（贯穿全章，任何实现细节不得违反）**
>
> 1. **唯一修复位置是解析层**：串栏与粘词只允许在 `core/pdfread` 内修复，禁止任何检索端词表、文本清洗或停用词手段掩盖（spec 5.1A.1-11）。
> 2. **`lines_to_paragraphs` 契约不变**：函数签名只追加带默认值的可选参数，返回值五字段结构（`page/para/text/row_range/section_hint`）不变，语言检测、入库、检索、锚点、双语下游零改动（spec 5.1A.1-7、5.1A.1-12）。
> 3. **判不准就回退单栏**：版式判定的任何疑点（依据不足、防护条件不满足、内部异常、预算逼近）一律回退与修复前等价的单栏路径并留痕，禁止强判双栏、禁止因判定失败中断入库（spec 5.1A.1-4、5.1A.3-1/3/8）。
> 4. **同版式不回归是发布门**：单栏中文论文与既有合成样本解析输出与修复前逐字一致，回归即阻断发布（spec 5.1A.1-7 验收 3、5.1A.3-7）。

### 2.9.0 设计边界、固定参数与需求映射

#### 2.9.0.1 设计边界

| # | 边界 | 结论 | 理由 |
| --- | --- | --- | --- |
| B1 | 作用层 | 仅 `core/pdfread` 解析层（版式判定、行聚合、段落切分、行内拼接）+ 重新解析编排入口 + 前端重解析交互 | spec 5.1A 引言作用域边界；根因声明「必须且仅在解析层修复」 |
| B2 | 检索路径 | **零改动**：`core/retrieval/tokenize.py`、`rank.py`、`excerpt.py` 不新增参数、不新增词表、不感知版式 | spec 5.1A.1-11 禁止检索端掩盖；检索与打分逻辑与段落来源无关 |
| B3 | 引用校验 | **零改动**：`core/anchor.py` 不感知版式与空格恢复；`verify` 的空白折叠匹配天然兼容空格变化 | spec 5.2B 同款先例（2.8.0.1 B4）；`anchor._match_key` 去除全部空白后比对，插空格不改变匹配结果 |
| B4 | 解析契约 | `lines_to_paragraphs(spans, page)` 返回结构不变；签名仅追加 `page_width=None` 可选参数（带默认值，既有两参调用零改动） | spec 5.1A.1-7；`tests/test_pdfread.py` 直接两参调用必须继续成立 |
| B5 | 依赖 | 仅 Python 标准库；pypdf 只作为验收对照工具（测试报告方法），**不进入项目依赖与交付物** | spec 4.6.3、5.1A.1-8 验收 1；`tests/test_zero_deps.py` 继续机检 |
| B6 | 接口 | 不新增对外接口与路由（路由计数 40/42 不变）；接口 9（`POST /papers/{pid}/reparse`）成功路径语义不变（附文件 → 202 → 重建 → 版本递增 → 失效联动），**无文件分支按 spec 5.1A.1-9 从「冒充成功」改为「同步拒绝 + 明确提示」** | spec 5.1A.1-12 不改既有接口语义 vs 5.1A.1-9 禁止冒充：无文件分支的行为修正本身就是 spec 定义的新语义，成功路径与路由/方法/参数完全不变 |
| B7 | 性能 | 版式判定耗时计入既有解析预算（≤100 页 ≤3 min、约 1.5 s/页），**不新增独立时限**；解析保持单线程串行 | spec 5.1A.1-8、4.1.5–4.1.7、4.1.14；design 2.6.2 |
| B8 | 幂等与联动 | 上传幂等（5.1.1-10）保留并增强「可重解析」提示；重解析版本递增与卡片/对比表失效联动（6.2-11、6.3-11）**复用既有实现零改动**；不自动批量重解析（1.5.4-2） | spec 5.1A.1-9 验收 1/3/4 |
| B9 | 原文留存 | 不突破原文不留存（5.1.1-18、6.1-16）：重解析**不落盘原 PDF**，原文件只经内存字节流参与一次重解析后即释放 | 已核实 `infra/store/paths.py` 全量路径表无 imports/quarantine 目录，数据目录现状即无原文件留存 |
| B10 | 不做的事 | 测试报告问题②（问答配额）、③（选段质量）、④（元数据）、⑤（拒答）、⑥（导出引用）、⑦（双语真实模型）均不在本增量；不改变这些链路的行为口径 | spec 5.1A.1-12；下游服务代码零改动（2.9.5） |

#### 2.9.0.2 可调阈值与固定参数（对齐 spec 7.2-4 / 7.2-5 待校准定位）

全部阈值集中为 `core/pdfread/layout.py` / `segment.py` 的模块级常量，**只调常量不改结论**（spec 7.2-4 明示：校准不得改变「依据坐标判定」「回退单栏」「禁止检索端掩盖」三条结论）。

| 常量 | 默认值 | 作用 | spec 定位 |
| --- | --- | --- | --- |
| `GUTTER_MIN_PT` | `max(18.0, 0.03 × page_width)` | 栏间隙最小宽度（绝对下限 + 页宽系数）；候选空白带窄于此不构成栏间隙 | 7.2-4 栏间隙宽度下限 |
| `GUTTER_COVER_TOLERANCE` | `0.10` | 栏间隙带允许被文本覆盖的行数比例（贯穿率 = 1 − 此值）；容忍个别行的宽度估算误差 | 7.2-4 栏间隙纵向贯穿比例 |
| `COLUMN_BALANCE_MIN` | `0.20` | 两栏各自行数占非跨栏总行数的下限；低于即回退 | 7.2-4（防单栏偶然空隙误判） |
| `GUTTER_CENTER_WINDOW` | `[0.25, 0.75]`（相对文本区宽度） | 栏间隙中心必须落于文本区中部窗口；防把页边距/窄边空隙当栏间隙 | 7.2-4 页面宽度占比约束 |
| `CLUSTER_SEPARATION_MIN` | `1.0` | 双峰分离度系数：右簇起点最小值 − 左簇起点最大值 ≥ 系数 × max(左簇散布, 右簇散布, 1.0) | 7.2-4 双峰聚类分离度 |
| `SPAN_GAP_COVER_RATIO` | `0.60` | 串栏拆分条件：行内相邻 span 空隙须覆盖栏间隙宽度的比例下限；不足则整行按跨栏块处理 | 7.2-4 跨栏区域宽度覆盖阈值 |
| `CHAR_WIDTH_FACTOR` | `0.50` | span 估算右缘 = `x + len(text) × size × 系数`；所有横向覆盖判定共用 | 7.2-4（估算误差由容差吸收） |
| `SPACE_GAP_RATIO` | `0.20` | 行内相邻 span 插入空格的横向间距下限（相对较大字号）；低于视为同一单词的拆分指令，直拼 | 7.2-4 行内空格插入的横向间距比 |
| `MIN_LAYOUT_ROWS` | `6` | 页面行数低于此值直接回退单栏（文本稀疏，判定依据不足） | 7.2-4（spec 5.1A.3-1） |
| `LAYOUT_SOFT_BUDGET_MS` | `200` | 单页版式判定软时限；超时中断判定回退单栏并留痕（时限优先于版式精度） | 5.1A.3-8（防御性护栏，正常远达不到） |
| `HYPHEN_MERGE`（规则常量） | 行尾为「ASCII 小写字母 + `-`」且次行首为 ASCII 小写字母，且行尾词内不含 `/`、`:`、`=`、数字 | 跨行断词合并的收紧式条件；不满足则保留连字符按普通换行处理 | 7.2-5 断词合并保守边界 |

**回退策略（固定，不可校准）**：以上任何防护条件不满足、判定过程抛出内部异常、或软时限耗尽 → 该页版式记为未判定（`undetermined`，见 2.9.3），行流走与修复前等价的单栏路径。回退是安全性设计而非缺陷：真双栏被回退的代价是输出与旧版一致（不更糟），误判双栏的代价是阅读顺序损坏（更糟），保守方向唯一正确（spec 5.1A.1-4）。

#### 2.9.0.3 需求条目 → 设计落点映射（spec 5.1A 全量）

| 需求条目 | 设计落点 | 关键实现 |
| --- | --- | --- |
| 5.1A.1-1 版式判定前置（双栏识别，禁固定坐标/文件名/元数据） | 2.9.2.2 投影剖面 + 双峰分离度验证 | 仅用 span 起点、基线 y、字号、文本长度四类既有信息；无任何固定坐标假设 |
| 5.1A.1-1 验收 2（单栏页含全中文与既有合成样本逐字一致） | 2.9.2.3 单栏等价路径、2.9.6.2 不回归论证 | 回退/单栏路径与旧行为逐字等价的三重保障（几何行聚合不变 + 边界否决不插空格 + 断词条件不触发） |
| 5.1A.1-1 验收 3（同页双栏与其他区域并存，行/块级归属） | 2.9.2.3 行分类、2.9.2.4 band 切分 | 跨栏块按行独立识别，不要求整页版式一致 |
| 5.1A.1-2 栏内阅读顺序（先左后右、栏内自上而下、禁穿插/拼接） | 2.9.2.3 行流构造 | 串栏行在栏间隙空隙处拆分回两栏；栏切换强制分段（`force_break`） |
| 5.1A.1-3 跨栏区域处理（独立成块、按纵向位置、禁夹入正文） | 2.9.2.4 | 跨栏块作为 band 分隔符参与全页顺序；块边界强制分段 |
| 5.1A.1-4 版式判定保守回退（留痕、禁强判、禁整体失败） | 2.9.2.5 回退矩阵、2.9.3 留痕 | `try/except` 全包裹 + 六类防护条件 + `undetermined` 留痕 |
| 5.1A.1-5 行内单词间距恢复（依横向间距与文本边界） | 2.9.2.6 | 间距阈值 + 边界双 alnum 条件 + 白名单天然涵盖（URL/DOI/复合词/代码字面量边界非 alnum） |
| 5.1A.1-6 跨行断词恢复（连字符 + 次行首小写合并；数字/大写/中文不合并） | 2.9.2.7 | 行级三态拼接（合并 / 插空格 / 直拼）；既有 `join_hyphenation` 保留为 span 内兜底 |
| 5.1A.1-7 页码与段落定位保持（不回归红线） | 2.9.5 零改动清单、2.9.6.2/2.9.6.3 | `page/para` 口径与段号递增逻辑不动；引用回查 ≥50 抽样验收 |
| 5.1A.1-8 解析路径、依赖与性能约束沿用 | 2.9.7 | 版式判定 <0.5 s/篇计入 3 min 预算；串行不变；零依赖机检不变 |
| 5.1A.1-9 旧数据重解析入口（附原文件重建 / 无文件拒绝 / 幂等提示 / 禁自动批量） | 2.9.4 | 复用接口 9 与 `_finish`/`_invalidate_dependents`；删除冒充分支；前端改文件选择 |
| 5.1A.1-10 真实 PDF 验收口径（五篇 68 页、四类段落抽查、证据文件对照） | 2.9.6.3 | 九步验收流程，SAGE 第 8 页与 HOLODECK 第 1 页重点核对 |
| 5.1A.1-11 禁止检索端掩盖 | 2.9.0.1 B2、2.9.5 机检 | `grep` 断言 `core/retrieval`、`core/anchor.py` 无 pdfread 引用、无新增词表文件 |
| 5.1A.1-12 边界与不做的事 | 2.9.0.1 B10 | 既有 28+ 接口语义不变（无文件 reparse 分支除外，见 B6） |
| 5.1A.2 交互流程 | 2.9.4.1 时序图 | 与 spec 5.1A.2 图逐参与者对应 |
| 5.1A.3-1 版式无法判定 | 2.9.2.5 回退矩阵 `too_few_rows`/`no_gutter` | 回退单栏 + `undetermined` 留痕 |
| 5.1A.3-2 跨栏区域判定歧义 | 2.9.2.4 灰区规则 | 空隙覆盖比例 ∈ 灰区 → 保守按跨栏块 + 留痕 |
| 5.1A.3-3 坐标异常（旋转/越界） | 2.9.2.5 `layout_error` | 判定全程异常捕获回退，不中断整篇解析 |
| 5.1A.3-4 重新解析未提供原文件 | 2.9.4.2 | 同步 415 + 固定提示文案；论文状态与段落不变 |
| 5.1A.3-5 重解析中断 | 2.9.4.1（沿用） | task/progress 既有机制零改动 |
| 5.1A.3-6 修复后结构自检失败 | 2.9.6.2（沿用） | `page/para` 连续性校验在 `extract_pdf` 之后既有路径不变 |
| 5.1A.3-7 单栏与中文样本回归失败 | 2.9.6.2 逐字一致快照门 | 回归门阻断发布 |
| 5.1A.3-8 版式判定逼近解析时限 | 2.9.2.5 `layout_budget`、2.9.7 软护栏 | 时限优先，判定中断回退单栏 |

#### 2.9.0.4 需回需求确认清单（6 条，均给出本设计采用的默认方案）

| # | 歧义/冲突点 | 本设计默认采用 | 若需求方另有取舍的影响面 |
| --- | --- | --- | --- |
| Q1 | spec 5.1A.1-1 验收 2 将「既有全部合成测试样本」纳入单栏回归基线，但 `two_columns.pdf` 的几何为双栏意图（起点两簇 x=50/320） | **该样本因左右栏估算覆盖区间重叠（左栏估算右缘 ≈340 越过右栏起点 320），按 spec 栏间隙定义（纵向贯穿且不含文本片段的空白带）不存在栏间隙 → 判定回退单栏 → 输出与修复前逐字一致**；5.1A.1-1 的分栏验收由新增规范双栏样本 `two_columns_v2.pdf` 承担（2.9.6.1 T-L1） | 若要求 `two_columns.pdf` 必须判双栏，需放宽覆盖容差或改起点聚类主判据（单栏误判风险上升，违背保守回退总纲） |
| Q2 | 5.1A.1-2「先输出左栏全部再输出右栏」与 5.1A.1-3「跨栏块按纵向位置参与全页阅读顺序」在页面**中部**存在跨栏块时的调和 | **band 语义**：跨栏块把页面切成纵向区段，每个区段内先左栏后右栏、栏内自上而下；依据是 5.1A.1-2 验收 1 的「同一纵向区间」限定语——不同区段的左右栏不受该条约束 | 若要求全页严格先左后右（跨栏块只前置/后置），实现更简但中部题注脱离阅读位置，且与 5.1A.1-3「按纵向位置参与全页阅读顺序」字面冲突 |
| Q3 | 无文件重新解析的拒绝错误码 | `E_FILE_TYPE`（415）+ `detail` 携带 spec 5.1A.1-9 验收 2 的完整提示文案；与 `_validate_upload` 同族校验，不突破封闭枚举（4.4-2） | 可改 `E_FIELD_INVALID`（400，语义为「缺必需字段」）；仅影响响应码与 message，路由与成功路径不变 |
| Q4 | 幂等重复提交（5.1A.1-9 验收 3）的「可经重新解析重建」提示放置 | `ingest_async` 的 `duplicated` 响应新增**可选字段** `reparse_hint`（固定文案常量），前端上传视图对 `duplicated:true` 展示该提示；接口语义不变（字段级增量，2.8.11 先例） | 若坚持仅前端文案不加字段，则 API 消费方不可见提示，且文案分散两处 |
| Q5 | 断词合并对复合词（如 `state-of-the-art` 恰在行尾 `state-` 处断行）会误合并为 `stateof-the-art` | 按 spec 5.1A.1-6 基线实现（小写 + 小写即合并），误合并率登记 7.2-5 实测校准，**只收紧不放宽**；纯标准库无词典可用，收紧手段限于字符级条件（如行尾词内不得再含 `-`） | 若实测误合并不可接受，收紧条件会使部分真断词不合并（保守方向，spec 允许） |
| Q6 | 版式判定开关是否做成 `service.json` 用户配置项 | **不做用户配置**：以 `layout.py` 模块级常量 `LAYOUT_DETECT_ENABLED`（以及断词、间距两个独立常量开关）实现分级回滚（2.9.8）；不新增对外配置项与接口 | 若需求运维可配，需回需求阶段新增配置项（超出 5.1A.1-12「不新增对外接口」的边界） |

### 2.9.1 总体架构与分层

#### 2.9.1.1 组件视图

版式判定与行聚合改造全部位于 `core/pdfread` 内部，对外仅通过既有 `extract_pdf` 编排入口暴露；app 层只改 `ingest_service` 的重解析编排（数据流方向），web/static 只改重解析交互。

```plantuml
@startuml
skinparam componentStyle rectangle
skinparam shadowing false
package "app 层" {
  [ingest_service\n(重解析编排: 删冒充分支\n重解析提示)] as ING
  [web/handler\n(接口9 语义不变)] as WEB
}
package "core/pdfread（唯一修复位置）" {
  [__init__.py\nextract_pdf 编排] as EXT
  [content.py\niter_text_spans\n(零改动)] as CON
  [layout.py\n(新增)\n版式判定] as LAY
  [segment.py\nlines_to_paragraphs\n(契约不变, 行流重写)] as SEG
  [fonts.py / pages.py\nxref.py / textcheck.py\n(零改动)] as FPT
}
package "零改动面（不回归论证对象）" {
  [core/retrieval\n检索] as RET
  [core/anchor.py\n引用校验] as ANC
  [core/lang.py\n语言检测] as LNG
  [repo.py 段落分片\n入库落盘] as REP
}
WEB --> ING : POST /papers/{pid}/reparse
ING --> EXT : extract_pdf(data)  (内存字节流)
EXT --> CON : 逐页取 span 流
EXT --> LAY : detect_layout(spans, page_width)
EXT --> SEG : lines_to_paragraphs(spans, page, page_width)
SEG ..> LAY : (仅经 page_width 与判定结果传递, 模块常量共享)
EXT --> LNG : 段落语言检测(零改动)
ING --> REP : save_paragraphs / meta / 失效联动(零改动)
REP ..> RET : (段落文本, 不感知版式)
REP ..> ANC : (page/para 口径不变)
@enduml
```

分层理由：版式判定是**纯几何计算**（输入 span 坐标序列、输出版式结论），无 IO、无状态，属 core 纯函数；重解析数据流编排（文件字节获取、版本递增、失效联动）属应用服务。`layout.py` 与 `segment.py` 解耦为两个模块，判定逻辑可独立单测（合成 span 即可驱动，不必构造完整 PDF）。

#### 2.9.1.2 判定管线总览（单页数据流）

```
iter_text_spans (零改动, 仅起点坐标)
   │  spans: [{text, x, y, size}]
   ▼
[layout.detect_layout] ──不满足防护/异常/超时──► 回退单栏(留痕 undetermined)
   │  layout: {mode: two_column, gutter: [x1, x2], reason}
   ▼
[segment: 行分类]  行 = 同栏内基线容差聚合 (复用既有容差公式)
   │  行流: [Row{column, y, size, spans}]
   ▼
[segment: band 切分]  跨栏行 → band 分隔
   │  band 流: [Band{kind: spanning|columns, rows|col_rows}]
   ▼
[segment: 段落切分]  复用 _group_paragraphs 间隙判据 + 强制分段点
   │  段组 → 行内空格恢复(_spans_to_text) + 断词三态拼接(_join_rows 重写)
   ▼
lines_to_paragraphs 返回 [{page, para, text, row_range, section_hint}] (结构不变)
```

关键不变量：**几何行聚合公式（`abs(y差) <= max(2.0, size×0.5)`）与段落切分判据（`gap > size×1.8 或 size_changed`）原样保留**，只是作用域从「全页」缩小为「栏内」，保证切分口径与 2.1–2.8 既有结论一致。

### 2.9.2 分层算法设计

#### 2.9.2.1 span 宽度估算（一切横向判定的公共前提）

`iter_text_spans` 不输出宽度（B 约束），所有横向覆盖判定基于估算：

```
estimated_end = x + len(text) × size × CHAR_WIDTH_FACTOR(0.50)
```

- 字宽系数 0.50 是拉丁字符相对字号的保守中值（Helvetica 大写/小写混合均值约 0.5–0.55，中文为 1.0，但中文页不走双栏路径）；
- 估算误差由三处容差吸收：`GUTTER_COVER_TOLERANCE`（贯穿率）、`SPAN_GAP_COVER_RATIO`（串栏拆分）、`SPACE_GAP_RATIO`（空格插入的否决条件）；
- **估算只用于「判定」，不进入输出**：段落文本仍只由 span 的 `text` 字段拼接，估算误差不影响文本内容，最坏情况是判定回退单栏（输出与旧版一致）。

#### 2.9.2.2 分栏识别（投影剖面 + 双峰分离度验证）

纯标准库实现，两阶段：

**阶段一：候选栏间隙扫描（投影剖面法）**

1. 以「行首 span」为样本：每行取 x 最小的 span 起点（双栏页左栏行首集中在左栏左缘、右栏行首集中在右栏左缘，两簇分离即双峰信号）；
2. 将页面文本区（全部 span 估算右缘的最小值到最大值）划分为宽度 2pt 的垂直带（bin），对每行标记其**覆盖**的带（起点到估算右缘）；
3. 扫描出**纵向空白带**：某带连续 ≥ `GUTTER_MIN_PT` 宽且被覆盖的行数比例 ≤ `GUTTER_COVER_TOLERANCE`（即贯穿率 ≥ 90% 的行在此处无文本）→ 候选栏间隙 `[x1, x2]`；
4. 候选间隙中心须落于 `GUTTER_CENTER_WINDOW`（文本区宽度的 25%–75%），排除左右页边距被误当间隙。

**阶段二：双峰分离度验证（防偶然空隙）**

对候选间隙两侧的行首起点集合 `L = {左簇起点}`、`R = {右簇起点}`：

```
separation = min(R) - max(L) ≥ CLUSTER_SEPARATION_MIN × max(spread(L), spread(R), 1.0)
```

（`spread` = 集合内最大值 − 最小值）。同时校验 `COLUMN_BALANCE_MIN`：`min(左栏行数, 右栏行数) ≥ 0.20 × 非跨栏总行数`。

**误判防护条件汇总（不满足任一即回退单栏）**

| # | 防护条件 | 防的误判形态 | 依据 |
| --- | --- | --- | --- |
| G1 | 栏间隙宽度 ≥ `GUTTER_MIN_PT` | 词间空隙、单字符空隙被当栏间隙 | 7.2-4 |
| G2 | 贯穿率 ≥ 1 − `GUTTER_COVER_TOLERANCE`（多数行贯穿） | 局部缩进/居中标题形成的局部空隙 | spec 5.1A.1-1 栏间隙「纵向贯穿」定义 |
| G3 | 两栏行数均衡 ≥ `COLUMN_BALANCE_MIN` | 页面一侧只有两三行的偶然分布 | 7.2-4 |
| G4 | 间隙中心 ∈ `GUTTER_CENTER_WINDOW` | 页边距、窄侧栏 | 7.2-4 页面宽度占比约束 |
| G5 | 双峰分离度 ≥ `CLUSTER_SEPARATION_MIN × max(spread, 1.0)` | 单栏两端对齐文本的随机空隙 | 7.2-4 |
| G6 | 页面行数 ≥ `MIN_LAYOUT_ROWS` | 文本稀疏页（如仅标题的扉页） | 5.1A.3-1 |
| G7 | 判定全程 try/except + 软时限 `LAYOUT_SOFT_BUDGET_MS` | 坐标异常（NaN/越界/旋转）、复杂版面拖垮预算 | 5.1A.3-3/8 |

**判定只用既有四类信息**（文本内容、横向起点、纵向基线、字号），无固定坐标假设、不读文件名与元数据（spec 5.1A.1-1）。全部计算为 O(行数 × 带数)，带数 ≈ 文本区宽/2pt ≈ 250，远低于软时限。

#### 2.9.2.3 行聚合改造（`_group_rows` → 栏内行流）

新行流构造（对既有 `_group_rows` 的替换，非叠加）：

1. **先分栏**：`detect_layout` 判定后，对每个 span 按起点归属栏（起点 < 间隙中点 → 左栏；≥ → 右栏）；
2. **跨栏行预拆分**：行内相邻 span 空隙覆盖候选间隙宽度 ≥ `SPAN_GAP_COVER_RATIO` → 该行在空隙处拆为左右两半（串栏行还原为两栏各行）；拆不出（覆盖不足）→ 整行按跨栏块处理（2.9.2.4 灰区规则）；
3. **栏内行聚合**：对每栏分别执行**与旧实现逐字等价**的基线容差聚合（`abs(y差) <= max(2.0, size×0.5)`，行内按 x 排序）；
4. **行流排序**：`[左栏行(按 y 降序)] + [右栏(按 y 降序)]`；栏边界、band 边界处插入**强制分段点**（`force_break`），旧 `_group_paragraphs` 的间隙判据在其余位置照常生效。

**单栏等价路径（不回归的机制保障）**：判定为单栏或回退时，行流构造退化为「全页基线容差聚合 + 行内按 x 排序」——与旧 `_group_rows` 输出的行序列**逐行相同**；行内拼接（2.9.2.6）的否决条件（两端非 alnum 即不插空格）保证中文与既有合成样本的拼接结果逐字不变。这保证 5.1A.1-1 验收 2 的「逐字一致」由**结构性等价**而非快照碰巧一致来满足。

#### 2.9.2.4 跨栏区域处理（band 切分）

跨栏行 = 行的估算覆盖横跨候选间隙（起点在左栏区、估算右缘越过间隙右缘，且 2.9.2.3 第 2 步拆分失败）。典型形态：论文标题、图表题注、表格说明、页眉页脚横线区。

- **band 语义**：跨栏行按 y 相邻性聚成 band；band 把页面切成纵向区段，每个区段内先左栏后右栏；
- **顺序规则**：最终行流 = `band1 → (区段1左栏 + 区段1右栏) → band2 → (区段2左栏 + 区段2右栏) → …`（对应 Q2 取舍的默认方案）；
- **独立成段**：band 自身作为独立段组参与段落切分（通常因字号差异或与上下行的间隙触发分段；字号相同时依赖 band 边界的 `force_break` 兜底）——标题不再夹入正文（spec 5.1A.1-3 验收 2）；
- **灰区规则**（5.1A.3-2）：行空隙与间隙「部分重叠」且覆盖比例 ∈ (`0`, `SPAN_GAP_COVER_RATIO`) → 保守按跨栏块处理 + 留痕 `ambiguous_spanning`，不并入任何一栏正文。

#### 2.9.2.5 保守回退矩阵

| 触发 | 回退动作 | 留痕 reason | 对应 spec |
| --- | --- | --- | --- |
| 页面行数 < `MIN_LAYOUT_ROWS` | 单栏 | `too_few_rows` | 5.1A.3-1 |
| 无候选间隙 / G1–G5 任一不满足 | 单栏 | `no_gutter` / 对应防护编号 | 5.1A.1-4 |
| 判定内部异常（坐标非数值等） | 单栏 | `layout_error` | 5.1A.3-3 |
| 软时限耗尽 | 单栏（中断判定，时限优先） | `layout_budget` | 5.1A.3-8 |
| 跨栏灰区 | 该行按跨栏块（页面不整体回退） | `ambiguous_spanning` | 5.1A.3-2 |
| 无文本页面 | 空段落占位（既有行为） | —（不触发判定） | 5.1.1-8 |

回退页照常入库可提问（解析不失败），留痕进解析日志（2.9.3）。

#### 2.9.2.6 行内单词间距恢复（`_spans_to_text` 新函数）

替换旧行拼接的 `"".join`（该直拼即粘词根因）：

```
对同栏同行按 x 排序的相邻 span (a, b)：
  gap = b.x - (a.x + len(a.text) × a.size × CHAR_WIDTH_FACTOR)
  边界条件 = a 尾字符与 b 首字符均为 ASCII 字母或数字
  若 gap ≥ max(a.size, b.size) × SPACE_GAP_RATIO 且 边界条件成立：
      插入一个空格
  否则：
      直接拼接（同一单词被绘制指令拆分的情形，禁止拆词）
```

- **中文不触发**：边界条件要求双端 ASCII alnum，中文相邻直拼（与旧版逐字一致）；
- **白名单天然涵盖**：URL（`https://` 尾随 `/`、`:` 非 alnum → 直拼）、DOI（尾随 `/`）、连字符复合词（尾随 `-`）、代码字面量（`snake_case` 中 `_` 非 alnum）——均在边界条件处被否决，不依赖显式词表（符合零依赖与「禁检索端词表」精神，spec 5.1A.1-5 验收 3 的例外清单）；
- **既有样本兼容**：`test_same_row_spans_are_sorted_by_x`（"hello " + "world"，间距 48pt ≥ 12×0.20）插空格 → `"hello world"` 不变；`simple_en.pdf` 行内单 span 不触发；该函数同时是**单栏路径的行内拼接器**（旧行为零空格直拼被全局替换，中文/符号边界否决保证回归面为零）。

#### 2.9.2.7 跨行断词恢复（`_join_rows` 重写为行级三态）

既有 `join_hyphenation` 因管线无 `\n` 从未生效（根因 3）。新 `_join_rows` 在**行级**判定（此时行边界信息尚在，`join_hyphenation` 的 span 内兜底仍保留）：

```
对栏内段组相邻行 (prev, cur)：
  prev 尾 = prev.text 尾两字符；cur 首 = cur.text 首字符
  三态：
  (a) 合并：prev 尾为「ASCII 小写字母 + '-'」且 cur 首为 ASCII 小写字母
      且 prev 尾部词内不含 '/'、':'、'='、数字 → 拼接为完整单词（去掉连字符）
  (b) 空格：双方边界为 ASCII alnum（既有 _join_rows 逻辑，保留）
  (c) 直拼：其余（含中文边界、行尾非连字符、cur 首数字/大写 → 连字符保留原样）
```

- **收紧式条件**：双小写 + 词内无 `/`、`:`、`=`、数字（防 `state-of-the-art` 行尾断在 `state-`、URL 断行、化学式断行误合并；7.2-5 只许收紧）；
- **不合并情形**（spec 5.1A.1-6 验收 2/3）：次行数字或大写开头 → 保留连字符与换行边界（落入 (c)，跨行空格规则照常）；中文行 → (c)；无连字符普通换行 → (b)/(c)，不强制合并；
- **中文不触发**：合并与空格态均要求 ASCII 边界，中文行对落 (c)，与旧版拼接结果一致（旧版对中文同样走 (c) 等价路径——非 alnum 边界不插空格）。

### 2.9.3 留痕与可观测性

#### 2.9.3.1 版式判定的留痕载体

| 项 | 结论 | 理由 |
| --- | --- | --- |
| 载体 | 沿用既有 `infra/logger`（结构化 stderr 日志），**不新增文件与接口** | spec 5.1A.1-12 不新增对外接口；`records.jsonl` 面向业务事件（问答/卡片），版式属解析内部诊断 |
| 内容 | 每页一行：`layout_decided batch=... paper=... page=... mode=single/two_column/undetermined reason=... rows=... gutter=[x1,x2]` | 诊断可查的最小充分信息；不含正文文本（R10 日志不泄正文约束延续） |
| 级别 | 双栏命中与回退均 `info`（正常路径，非故障） | 回退是设计行为不是错误（2.9.0.2） |
| 失败留痕 | 判定异常记 `warning`（`layout_error` 含异常类型名，不含坐标原始值） | 5.1A.3-3「记诊断」 |

#### 2.9.3.2 结果级留痕（结构摘要）

`extract_pdf` 返回值新增**可选字段** `layout_stats`（字段级增量，2.8.11 先例）：`{"two_column_pages": n, "single_pages": n, "undetermined_pages": [页码列表截断至 10]}`。落盘于 `meta.json` 由 `_finish` 既有路径透传（`detail` 字典追加键，`format_version` 不升版——B7 口径同 2.8.0.1 B7）。用途：验收时核对五篇真实 PDF 各页判定分布；不参与任何业务判定（检索/问答/卡片不读它）。

### 2.9.4 旧数据重解析入口（附原文件重解析）

#### 2.9.4.1 数据流与交互时序

```plantuml
@startuml
skinparam shadowing false
actor "用户" as U
participant "前端 overview.js" as B
participant "接入层 handler\n接口9(零新增路由)" as H
participant "ingest_service" as ING
participant "pdfread" as P
database "工作区(无原PDF留存)" as D

U -> B : 点击「重新解析」
B -> B : 弹出文件选择(必选, 无文件禁止提交)
alt 用户未选择文件
  B --> U : 前端即提示「本地不保存原文，请重新上传原 PDF 以重建文本」
  (不发起请求)
else 用户已选择原 PDF
  B -> H : POST /papers/{pid}/reparse  (multipart: file)
  H -> H : 校验论文存在 / 魔数与大小(复用 _validate_upload)
  alt 校验通过
    H -> ING : reparse(bid, pid, data, filename)
    ING -> ING : (冒充分支已删除: data=None 同步拒绝)
    ING -> P : _parse_with_retry → extract_pdf(修复后解析)
    P -> P : 逐页版式判定/栏内聚合/间距与断词恢复
    P -> ING : paragraphs + page_count + layout_stats
    ING -> D : _finish: 版本 = 旧版本 + 1, 原子替换段落分片, meta 透传 layout_stats
    ING -> D : _invalidate_dependents(reason=paper_reparsed)\n(6.2-11/6.3-11 既有规则零改动)
    ING --> H : 202 + task_id (既有异步口径)
    H --> B : 轮询 task → completed
    B --> U : 新版本号 + 卡片/对比表已失效提示
  else 文件非 PDF / 超限
    H --> B : 415/413 (既有错误码)
    B --> U : 提示原因
  end
end
@enduml
```

#### 2.9.4.2 服务端改造要点（`ingest_service.reparse`）

1. **删除冒充分支**（`ingest_service.py:236-248` 的 `sync_reparse` 整体移除）：`data is None` 时抛 `AppError("E_FILE_TYPE", 415, detail="本地不保存原文，需重新提供原 PDF 才能重建文本")`（Q3 取舍的默认方案；spec 5.1A.1-9 验收 2 的固定文案）——**同步拒绝**，不再创建 task、不递增版本、不触发失效联动，论文状态与既有段落文本不变（5.1A.3-4）；
2. 附文件路径不变：`_validate_upload` → `_parse_with_retry`（4.2.2 自动重试 1 次沿用）→ `_finish(version = paper.version + 1)` → `_invalidate_dependents("paper_reparsed")`——全部复用既有实现，仅 `data=None` 分支改判；
3. **原文件内存直过**：`data` 字节流经 `extract_pdf` 一次消费后即释放，**不落盘**（B9：5.1.1-18 原文不留存；`test_zero_deps` 同族的「数据目录无 `%PDF-` 魔数」断言继续成立——2.6.4 既有锚点不回归）；
4. 中断恢复沿用 5.1.3-6 / 6.7-11 既有口径（task/progress 机制零改动，5.1A.3-5）。

#### 2.9.4.3 接入层与前端改造要点

- **`web/handler.py` 接口 9**：路由、方法、路径、成功路径响应结构全部不变；`data=None` 分支由 handler 校验前置（multipart 缺 `file` part 时直接 415 + 固定文案，不创建 task）——异步任务里不再可能出现无文件请求；
- **`static/js/views/overview.js`**：「重新解析」按钮从「直接 POST 空 body」改为「先弹文件选择（`<input type=file accept=.pdf>`，复用 upload 视图的初筛逻辑）；未选文件时前端即提示固定文案、不发请求」；选中后以 `FormData` 提交（api.js 既有 multipart 通道复用）；
- **`duplicated` 响应提示（Q4）**：`ingest_async` 的 duplicated 分支新增可选字段 `reparse_hint`（常量文案：「该论文已存在；如需以当前版本解析器重建文本，可在论文详情中对原文件重新解析」）；上传视图对 `duplicated:true` 追加展示——满足 5.1A.1-9 验收 3 的「结果中提示」，上传幂等语义（5.1.1-10：返回已存在、数量不变）零改动。

#### 2.9.4.4 既有契约测试的适配声明

`tests/test_api_contract.py::test_reparse_remove_and_delete`（第 926–941 行）当前断言「无文件 POST reparse → 202 → completed → version=2」——**该断言固化的是 spec 5.1A 判定的冒充行为，必须随实现同步改为「415 + 固定文案 + version 不变 + 无 task」**；带文件重解析路径（version 递增）由新增用例 T-R2 覆盖（2.9.6.1）。这是本增量唯一被修改的既有测试断言，依据为 spec 5.1A.1-9 验收 2 明令。

### 2.9.5 模块与文件清单

#### 2.9.5.1 改动清单

| 文件 | 改动类型 | 内容 | 既有行为影响面 |
| --- | --- | --- | --- |
| `core/pdfread/layout.py` | **新增** | `detect_layout(spans, page_width)`：投影剖面扫描、双峰验证、防护条件、回退矩阵、`LAYOUT_*` 常量与开关 | 无（新文件，零 import 面） |
| `core/pdfread/segment.py` | **重写内部** | `_group_rows` → 栏内行流构造（分栏/预拆分/聚合/排序）；`_join_rows` → 行级三态断词；新增 `_spans_to_text`；`lines_to_paragraphs` 签名追加 `page_width=None`；保留 `_group_paragraphs`、`split_long_paragraph`、`normalize_ligatures`、`join_hyphenation`、全部常量与既有导出名 | 契约不变（B4）；单栏路径结构性等价（2.9.2.3） |
| `core/pdfread/__init__.py` | 小改 | 循环内计算页面文本区宽度（首次出现 span 的页面取 `MediaBox` 宽或首行 span 推断的页面右缘——见下方注记）传给 `lines_to_paragraphs`；`extract_pdf` 返回值追加可选 `layout_stats`；逐页版式日志 | 返回值仅增量；异常码集不变 |
| `app/ingest_service.py` | 小改 | 删除 `reparse` 的 `data=None` 冒充分支（改同步 415）；`ingest_async` duplicated 响应追加 `reparse_hint` 可选字段；`_finish` 透传 `layout_stats` | 成功路径与失效联动零改动 |
| `web/handler.py` | 小改 | 接口 9 无文件分支前置 415 + 固定文案（不创建 task） | 路由计数 40/42 不变；成功路径不变 |
| `static/js/views/overview.js` | 小改 | 「重新解析」改文件选择流；未选文件前端提示固定文案 | 无新增组件 |
| `static/js/views/upload.js` | 小改 | `duplicated:true` 时展示 `reparse_hint` | 文案级 |
| `tests/fixtures/make_fixtures.py` | 小改 | 新增 `build_two_columns_v2()`（规范双栏：栏间隙几何满足 G1–G5，含跨栏标题、串栏行、断词行、拆分单词行）与若干单栏控制样本 | 既有 7 样本构造函数零改动（确定性字节不变） |
| `tests/test_pdfread.py` | 小改 | 新增 T-L 系列用例；既有用例零修改（2.9.6.2 论证） | — |
| `tests/test_api_contract.py` | 小改 | `test_reparse_remove_and_delete` 的无文件断言按 2.9.4.4 改写；新增 T-R 系列 | 唯一被修改的既有断言 |

**注记（`page_width` 来源）**：`iter_pages` 已提供 `MediaBox`（`core/pdfread/pages.py` 既有能力，零改动读取）；旋转页的非常规坐标在 G7 异常捕获内回退。`page_width` 仅用于版式判定与间隙几何，不进入文本输出。

#### 2.9.5.2 零改动清单（不回归红线的机检对象）

| 模块/文件 | 机检方式 |
| --- | --- |
| `core/retrieval/tokenize.py`、`rank.py`、`excerpt.py` | `git diff`（或等价哈希比对）为空；全项目 `grep "retrieval" core/pdfread/` 为空（无反向依赖） |
| `core/anchor.py` | diff 为空；`grep "pdfread" core/anchor.py` 为空 |
| `core/lang.py`、`core/columns.py`、`core/naming.py` | diff 为空 |
| `app/qa_service.py`、`card_service.py`、`compare_service.py`、`meta_service.py`、`translate_service.py` | diff 为空（问题②–⑦ 链路不动，5.1A.1-12） |
| `repo.py` 段落分片读写、`infra/store/*` | diff 为空（落盘结构与 `format_version` 不变） |
| 接口路由注册表 | `handler.py` 路由计数断言 40/42 不变（`test_api_contract.py` 既有断言） |

### 2.9.6 测试策略

#### 2.9.6.1 合成双栏样本用例（新增，全部标准库构造）

新增 fixtures `two_columns_v2.pdf` 及直接调用 `lines_to_paragraphs(spans, page, page_width)` 的纯函数用例（不构造 PDF 即可驱动核心逻辑，构造要点为 span 坐标序列）：

| 编号 | 用例 | 构造要点 | 期望 |
| --- | --- | --- | --- |
| T-L1 | 规范双栏分栏与顺序 | 两栏 x∈[50,300] 与 [320,560]，间隙 20pt 贯穿 10 行 | 左栏全文先于右栏；无左右穿插；判定 mode=two_column |
| T-L2 | 跨栏标题独立 | 顶部标题行起点 50、估算右缘 560（横跨间隙），字号 16 | 标题独立成段（段 1），正文从段 2 起；标题字符不出现在任何正文段 |
| T-L3 | 串栏行拆分 | 同一 y 左右栏各有 span，间隙 20pt 空隙 | 输出中左片段与右片段分属两栏行流，不拼接为同一行 |
| T-L4 | 行内粘连修复 | 同栏同行两 span："demon"（x 递增）与 "strating" 间距 ≥ size×0.20 | 输出 `demon strating`（插空格） |
| T-L5 | 同词拆分直拼 | 同栏同行 "state" 与 "-of" 间距 < size×0.20 | 输出 `state-of`（不插空格、不拆词） |
| T-L6 | 断词合并 | 行尾 `re-` 接次行 `sumé`（首字符小写） | 合并为 `resume` 形完整词（spec 5.1A.1-6 验收 1 示例 `re-` + `sumé`） |
| T-L7 | 断词不合并三态 | 次行首数字 / 大写 / 中文行 | 连字符与换行边界保留，不强行合并（5.1A.1-6 验收 2） |
| T-L8 | 回退触发 | 栏间隙仅 6 行贯穿（G2 失败）/ 一栏仅 2 行（G3 失败）/ 行数 5（G6） | 判定 undetermined + reason；输出与旧版单栏行为等价 |
| T-L9 | 回退不失败 | 注入坐标 NaN span | `layout_error` 留痕；解析完成、段落产出非空（5.1A.3-3 不中断） |
| T-L10 | 白名单直拼 | URL 断行 `https://ex-`/`ample.com`、DOI 尾随 `/` 复合词 | 不误插空格不误合并（例外清单，5.1A.1-5 验收 3） |
| T-S1 | 单栏英文回归 | 既有 `simple_en.pdf` | 输出与修复前快照逐字一致（断言既有期望文本不变） |
| T-S2 | 中文回归 | 既有 `chinese_cmap.pdf` | 逐字一致（含无空格直拼不变） |
| T-S3 | 既有合成样本全集回归 | 7 个既有 fixtures 全量 `extract_pdf` | 段落文本/页数/段号/语言与既有断言一致（含 Q1：`two_columns.pdf` 判单栏、输出与旧版一致） |
| T-R1 | 无文件重解析拒绝 | API：已入库论文 POST reparse 无 file | 415 + 固定文案；version 不变；无 task 创建；卡片/表状态不变（5.1A.1-9 验收 2） |
| T-R2 | 附文件重解析 | POST reparse 附原 PDF | 202 → completed → version+1 → 段落重建 → 关联卡/表置 invalidated（6.2-11/6.3-11） |
| T-R3 | 幂等提示 | 重复上传同指纹文件 | duplicated:true + `reparse_hint` 字段；论文数不变（5.1A.1-9 验收 3 + 5.1.1-10） |
| T-Z | 零依赖机检 | `test_zero_deps` 既有断言 | 通过（无新 import 面非标准库） |

#### 2.9.6.2 对既有 `test_pdfread.py` 的不回归论证

| 既有用例 | 是否仍通过 | 论证 |
| --- | --- | --- |
| `test_two_columns_page` | 是 | Q1 取舍：该样本几何无真实栏间隙（左栏估算右缘 ≈340 > 右栏起点 320，两栏覆盖区间重叠）→ 判单栏 → "Left column…" 与 "Right column…" 文本均照常产出（断言只查关键词存在与段数 ≥2，旧版同样以串栏形态满足——**断言语义本就与版式无关**） |
| `test_same_row_spans_are_sorted_by_x` | 是 | 两参调用成立（`page_width` 有默认值）；"hello " 尾空格使边界条件不成立（尾字符为空格非 alnum）→ 直拼 `"hello world"` 与期望逐字一致（含 span 自带空格） |
| `SegmentTests` 其余（连字/断词函数级/长段切分/空页占位） | 是 | 这四个函数保留原实现不动；空 spans 占位路径在行流为空时原样返回 |
| `EnglishSampleTests` / `ChineseSampleTests` / `LayoutSampleTests::test_corrupt_xref` | 是 | 单栏页结构性等价（2.9.2.3）：行序列逐行相同 + 边界否决不插空格 + 断词条件不触发（样本无行尾连字符形态） |
| `FailureSampleTests` / `FilterTests` / `TextCheckTests` | 是 | 失败路径、滤镜、文本检查零触及 |

**回归门**：T-S1–T-S3 与既有 322 项全量回归是发布前置条件（5.1A.3-7：回归即阻断，先消除回归再发布）。

#### 2.9.6.3 真实 PDF 验收步骤（五篇 68 页，用户定稿口径）

前置：以测试报告 2026-11-24 的五篇素材（SAGE、Deng、Holodeck、LayoutVLM、LayoutGPT）与证据文件（`reference_text.json`、`sage_page8.png`、`holodeck_page1.png`）为基准。

1. 五篇经 HTTP 接口重新上传入库（修复后解析器）；确认 5 任务 completed、状态 readable、页数 68 合计；
2. 查 `meta.json` 的 `layout_stats`：双栏页占多数（CVPR 版式预期），无大面积 `undetermined`（有则按留痕 reason 逐页排查）；
3. 每篇抽查**摘要、方法、实验、结论各至少一段**：段落可读、无左右栏穿插长串（对照 `reference_text.json` 参照文本）、无 `iedstratingAI.Code` 式无空格字母长串（URL/DOI/复合词/代码字面量除外）；
4. 重点核对 **SAGE 第 8 页与 HOLODECK 第 1 页**：段落可读、标题独立不夹入正文，与 `sage_page8.png`、`holodeck_page1.png` 渲染图人工比对无串栏（spec 5.1A.1-10 验收 2）；
5. 抽样 ≥50 条引用执行 `anchor.verify` 回查：`quote` 为段落文本连续逐字子串、命中率 100%（5.1A.1-7 验收 2）；
6. 重新生成问答与速读卡，确认下游基于修复后文本、引用 100% 回查（5.1A.1-10 验收 3）；
7. 对已入库旧批次（若测试工作区残留损坏版本）发起**附原文件重解析**：版本 +1、新文本无串栏、旧卡片/对比表置批次失效；
8. 无文件重解析：确认 415 提示文案与状态不变（5.1A.1-9 验收 2）；
9. 性能核对：五篇解析总耗时不超既有预算口径（单篇 ≤3 min/100 页，SAGE 11 页实测应远低于此）。

### 2.9.7 性能预算（计入既有解析预算，不新增独立时限）

| 项 | 预算 | 保障手段 | 依据 |
| --- | --- | --- | --- |
| 单页版式判定 | ≤ `LAYOUT_SOFT_BUDGET_MS`（200 ms 软护栏，实际预期 <5 ms） | 投影剖面 O(行数 × 带数)，带数 ≈ 文本区宽/2pt；一次扫描无嵌套循环 | 7.2-4、5.1A.1-8 |
| 单篇全量解析（含版式判定） | ≤3 min/100 页（约 1.5 s/页）口径不变 | 版式判定增量远小于既有解压/抽取耗时；超软时限即回退单栏（时限优先于版式精度） | 4.1.5、5.1A.1-8 验收 2 |
| 串行约束 | 单线程串行不变 | 版式判定在既有逐页循环内同步执行，无并发引入 | 4.1.14 |
| 内存 | 峰值不增 | `layout` 结论为小对象（mode + gutter 两浮点 + reason）；span 列表为既有解析中已存在的对象，无额外拷贝 | 2.6.2 内存红线 |
| 观测 | 解析耗时可见 | 沿用 `progress_cb` 进度机制与既有进度口径，不新增观测接口 | 5.1.1-14 |

**不新增独立时限的机制保证**：判定耗时计入页面处理段（与解压、抽取、切分同段计时）；软护栏只是防御性设计（正常路径达不到），硬时限仍是既有的 3 min/篇 口径——版式判定永远不可能成为超时的独立原因（5.1A.3-8）。

### 2.9.8 风险与回滚

#### 2.9.8.1 增量风险（R22–R26，续编 2.6.1 / 2.7.13 R16–R21）

| # | 风险 | 概率 | 影响 | 缓解措施 | 降级/兜底 |
| --- | --- | --- | --- | --- | --- |
| R22 | 误判双栏（单栏页被判两栏）导致阅读顺序新损坏 | 低 | 段落顺序错乱 | 七重防护（G1–G7）+ 双峰分离度验证 + 保守回退总纲 | 回退常量收紧（7.2-4 只调常量）；验收步骤 2 的 `layout_stats` 异常分布排查 |
| R23 | 真双栏页因 span 宽度估算偏差被回退单栏 | 中 | 该页仍串栏（与旧版一致，不更糟） | 容差三处吸收；7.2-4 实测校准 `CHAR_WIDTH_FACTOR` | 输出与修复前一致（保守方向）；留痕可定位页码 |
| R24 | 断词误合并（`state-`+`of` 形复合词行尾断行） | 低 | 单词合并错误（如 `stateof-the-art`） | 收紧式条件（词内无 `/`、`:`、`=`、数字）；T-L7/T-L10 用例覆盖 | 7.2-5 实测后只收紧不放宽；极端时关断词开关回退旧行为 |
| R25 | 空格恢复对既有单栏样本引入多余空格 | 低 | 单栏回归门失败 | 边界双 alnum 否决 + 间距阈值；T-S1–T-S3 逐字一致快照 | 阈值上调（`SPACE_GAP_RATIO`）；最坏关间距开关 |
| R26 | 前端重解析改造引入交互回归（旧用户习惯空 body 直点） | 低 | 重新解析入口不可用 | 改造限于按钮点击流；无文件场景有明确引导文案 | 提示文案可直接引导走「上传 → 幂等已存在 → reparse_hint」路径 |

#### 2.9.8.2 回滚设计（三级独立开关，均为模块级常量，非用户配置）

| 开关（`core/pdfread/layout.py` 常量） | 关闭后行为 | 影响面 | 恢复等价性 |
| --- | --- | --- | --- |
| `LAYOUT_DETECT_ENABLED = False` | 全部页面走单栏等价路径（版式判定短路） | 行聚合回到旧口径；空格恢复与断词仍生效 | 输出 ≠ 旧版（间距/断词仍修复）——属于**部分回滚** |
| `SPACE_RESTORE_ENABLED = False` | 行内拼接回到零空格直拼 | 粘词问题回到旧形态 | 与 `LAYOUT_DETECT_ENABLED=False` 同时关闭 → 行为等价旧版 |
| `HYPHEN_MERGE_ENABLED = False` | 行级断词合并关闭（回到普通跨行空格规则） | 断词保留连字符 | 独立可关，不影响其他两级 |

**完全回滚**（输出与修复前逐字一致）：三开关全关 → 行流构造退化为旧 `_group_rows` 语义 + 直拼 + 无断词 → 逐字等价旧版。**生产兜底**（不想改代码时的运维手段）：无用户级开关（Q6 取舍），线上故障时回滚代码版本即可——本增量全部改动集中在 2.9.5.1 清单的 7 个文件，无数据迁移（段落分片结构不变、`format_version` 不升版、`layout_stats` 缺失即无此能力的旧数据兼容），回滚无数据风险。

#### 2.9.8.3 误判与误合并的兜底矩阵（2.6.3 续编）

| 场景 | 仍可用能力 | 不可用能力 | 用户可见提示 |
| --- | --- | --- | --- |
| 真双栏页被判回退单栏 | 入库、问答、卡片、对比（全部既有能力） | 该页的阅读顺序修复（与旧版一致） | 无感知（输出同旧版）；诊断日志 `undetermined` 可查 |
| 断词误合并 | 同上 | 该处单词的连字符原貌 | 无感知；7.2-5 实测校准收紧 |
| 版式判定逼近时限 | 同上 | 该页版式精度 | 无感知（回退单栏正常入库） |
| 无文件重解析 | 论文查看、问答等全部既有能力 | 文本重建 | 「本地不保存原文，请重新上传原 PDF 以重建文本」（415，固定文案） |
| 重解析后引用定位 | 新版引用 100% 回查 | 旧失效卡表的引用（已置批次失效） | 卡片/对比表失效提示（既有 6.2-11/6.3-11 文案） |

### 2.9.9 对既有锚点与 2.1–2.8 结论的不回归论证

#### 2.9.9.1 对 2.6.4 既有锚点

| 既有锚点 | 增量是否触及 | 论证 |
| --- | --- | --- |
| 引用定位 100% 可回溯（4.2.3） | 触及段落文本来源，不触及判据 | `anchor._match_key` 去除全部空白后比对——空格恢复不改变匹配结果；断词合并改变文本内容但引用按新文本截取（`quote` 仍为段落逐字子串）；`page/para` 口径不变 |
| 幂等（4.2.1/4.2.14） | 触及响应字段 | `duplicated` 分支仅追加可选 `reparse_hint`；论文数不变、记录不重复的判据不动 |
| 原子写（4.2.9） | 触及既有写入路径 | 重解析复用 `_finish` 原子写；无新增写路径 |
| 无 PDF 原文持久化（5.1.1-18） | 触及重解析数据流 | 原文件字节流内存直过不落盘（2.9.4.2 第 3 条）；「数据目录无 `%PDF-` 魔数」断言继续成立 |
| 零第三方依赖（4.6.3） | 不触及 | 版式判定、空格恢复、断词全为标准库字符串/数值运算；pypdf 只在验收对照（项目外） |
| 卡片落盘后可见（5.3.1-15） | 不触及 | 卡片链路代码零改动 |
| 跨语言/双语各锚点（2.7.14、2.8.16） | 不触及 | `core/lang.py`、`retrieval`、`translation` 全部 diff 为空；空格恢复影响的是段落文本本身（双语对译文作用对象，2.8 总纲第 1 条「原文是唯一事实来源」的对象质量反而提升） |

#### 2.9.9.2 对 2.1–2.8 既有结论

| 既有结论 | 关系 |
| --- | --- |
| 2.1.3 / 2.5.2 入库与解析时序 | 编排顺序不变；版式判定在「逐页解压/抽取/切分」步骤内部，时序图参与者无增减 |
| 2.2 接口设计（40/42 路由） | 无新增路由与字段级以外的变更；接口 9 成功路径语义不变（无文件分支为 spec 定义的新语义，见 2.9.0.1 B6） |
| 2.3 数据模型 | 段落结构五字段不变；`meta.json` 仅可选增量 `layout_stats`，`format_version` 不升版 |
| 2.4 交付目录结构 | 新增文件仅 `core/pdfread/layout.py`（既有 `core/pdfread/` 包内）与 fixtures 扩展，目录树结构不变 |
| 2.6 性能与风险 | 预算口径不变（2.9.7）；风险续编 R22–R26、兜底矩阵续编五条 |
| 2.7 / 2.8 | 全部零改动（2.9.5.2 机检清单） |

# 三、变更记录（Change Log）

| 日期 | 版本 | 变更内容 | 影响位置 | 依据 |
| --- | --- | --- | --- | --- |
| 2026-11-19 | 增量 r2 | 新增跨语言概念问答完整方案（模块划分、数据结构、对照抽取、语言判定、扩展融合、在线增强、回答组装、能力声明、留痕、接口、前端、性能、测试） | 新增 `2.7`（含 2.7.0–2.7.15） | spec 5.2A、6.11、5.2.1-14/15、4.1.8/4.1.9、4.3.11、6.4、6.5、6.9 |
| 2026-11-19 | 增量 r2 | 新增 M10 功能点登记（13 项，含输入/输出/核心逻辑/依赖） | `1.1.3` 表末新增分组 | spec 5.2A |
| 2026-11-19 | 增量 r2 | 追加交叉引用：同语言主通道不变，跨语言分支走 2.7 | `2.1.3.3` 末段 | spec 5.2A-6 |
| 2026-11-19 | 增量 r2 | 接口总览新增 33–38，并说明接口 12/27 的字段级增量 | `2.2.2` 接口总览 | spec 5.2A-18/19/21 |
| 2026-11-19 | 增量 r2 | 新增接口 33–38 详细契约（签名、参数、响应、错误映射、示例）与接口 12 响应增量字段 | `2.2.2` 接口 32 之后新增小节 | spec 5.2A、6.11 |
| 2026-11-19 | 增量 r2 | 物理存储布局新增 `config/lexicon.json`、`config/lexicon-changes.jsonl`、`papers/<pid>/bilingual.json`；段落分片可选 `lang` | `2.3.2` 物理存储布局表 | 6.7、6.11、5.2A-7 |
| 2026-11-19 | 增量 r2 | 关键字段约束新增 `QARecord` 增量字段、`LexiconEntry`/`Lexicon`/`BilingualAlignment`/`Paper.language` | `2.3.2` 关键字段约束表 | 6.5、6.11、6.1-12 |
| 2026-11-19 | 增量 r2 | 兜底矩阵新增 9 条跨语言失败分支 | `2.6.3` 表末 | 5.2A-8/9/11、5.2A.3-1–10 |
| 2026-11-19 | 增量 r2 | 可验证性锚点新增 3 条（跨语言摘录、语言声明、扩展上限与单次扫描），并新增"对既有十锚点的不回归论证"表 | `2.6.4` 表末 | 5.2A-13/14/20、4.2.3/4.2.4 |
| 2026-11-19 | 增量 r2 | 新增跨语言风险 R16–R21 | `2.7.13` | 2.6.1 续编 |
| 2026-11-19 | 增量 r2 | 排版修正：转义表格单元格内未转义的 `\|`、拆分行拼接、标题前补空行（仅渲染层，无语义变更） | `2.2.2`、`2.3.2`、`2.6.4`、`2.7.2.5`、`2.7.4.1`、`2.7.7`、`2.7.12`、`2.7.15`，及既有接口 24–25 约束表 | Markdown 表格渲染一致性 || 2026-11-19 | 增量 r5 | 新增双语输出完整方案（设计边界与固定参数、需求映射、待确认清单、分层架构、模块与文件清单、九态数据模型、引用四字段扩展、卡片/表格 `translation` 子对象、分片缓存布局与 LRU、命中失效、模型调用契约、配额与截断算法、同步/异步决策、接口 39–41、配置项、前端组件、12 项失败矩阵、回滚与性能预算、12 条测试用例） | 新增 `2.8`（含 2.8.0–2.8.16） | spec 5.2B、6.12、6.13、5.2B.2、5.2B.4 |
| 2026-11-19 | 增量 r5 | 接口总览新增 39–41（4 个方法端点），并登记既有接口 12/15/18/26/27/33 的字段级增量；路由计数 38 → 41 | `2.2.2` 接口总览与增量说明 | spec 5.2B-15/19、6.12 |
| 2026-11-19 | 增量 r5 | 物理存储布局新增 `batches/<bid>/translations/index.json` 与 `translations/shards/<bucket>.json`；`config/service.json` 增 `translation_enabled` | `2.3.2` 物理存储布局表 | 6.13、5.2B.1-5/18 |
| 2026-11-19 | 增量 r5 | 关键字段约束新增 `CitationAnchor` 四字段增量、`TranslationEntry`、`TranslationShard` 与译文缓存容量行 | `2.3.2` 关键字段约束表 | 5.2B.2、6.13、6.7.3/6.7.4 |
| 2026-11-19 | 增量 r5 | 兜底矩阵新增 8 条双语失败分支（离线/超时/未授权/语言不符/引用部分失败/额度耗尽/缓存损坏/开关关闭） | `2.6.3` 表末 | 5.2B.4、5.2B 引言 |
| 2026-11-19 | 增量 r5 | 接口路由计数变更需同步 `tests/test_api_contract.py` 断言（38→41、37→40），已登记为设计级影响项 | `2.8.11`、`2.8.16` T-B11 | 2.2.2、既有契约测试 || 2026-11-19 | 增量 r5 更正 | 路由注册计数口径更正：实测公开 40 条 + internal 2 条 = 42 条方法端点（`include_internal=True` 计数 42、默认 40）。原文“41 / 40”中的 41 实为接口编号最大值，非注册端点总数 | `2.2.2` 增量说明、`2.8.11` 计数注记、`2.8.16` T-B11 期望值 | `tests/test_api_contract.py` 实测；T160/T161 验收 |
| 2026-11-26 | 增量 r6（对应 spec 增量 r5 / 5.1A） | 新增「2.9 双栏 PDF 解析修复（增量）」完整方案：设计边界（解析层唯一修复位置、检索/锚点零改动、契约不变）与固定参数（11 项可调阈值对齐 7.2-4/7.2-5 待校准定位、保守回退策略）、需求全量映射与 6 条待确认取舍、存量差距分析（根因四条：全页排序串栏、零空格直拼、断词函数从未生效、重解析冒充）、分层算法（span 宽度估算、投影剖面分栏识别 + 双峰分离度验证 + 七重误判防护 G1–G7、栏内行流重排与串栏拆分、跨栏 band 切分与灰区规则、行内间距恢复（边界双 alnum + 间距阈值 + 白名单天然涵盖）、行级三态断词合并）、留痕（结构化日志 + meta 可选 `layout_stats`）、附原文件重解析数据流（删除 `data=None` 冒充分支改同步 415、前端改文件选择流、幂等响应 `reparse_hint`、`test_reparse_remove_and_delete` 断言按 5.1A.1-9 授权改写）、模块与文件清单（新增 `layout.py`、零改动机检清单）、测试策略（T-L/T-S/T-R/T-Z 用例集、既有 322 项不回归逐用例论证、五篇真实 PDF 九步验收）、性能预算（软护栏 200ms/页计入既有 3min/篇口径）、风险与回滚（R22–R26、三级常量开关、兜底矩阵续编）、对既有锚点与 2.1–2.8 结论的不回归论证 | 新增 `2.9`（含 2.9.0–2.9.9）；`2.6.1` 续编 R22–R26；`2.6.3` 表末续编 5 条；本表追加 | spec 5.1A（增量 r5）、全量测试报告 2026-11-24 问题①及证据文件、spec 7.2-4/7.2-5、5.1.1-8/10/18、4.1.5–4.1.7、4.1.14、4.2.3、4.6.3、6.1-15/16/17、6.2-11、6.3-11、1.5.4-2 |
| 2026-11-19 | 增量 r5 评审 | T161 交付评审归档：性能四项 p95 增量 0.13/18.35/12.53/33.32 ms，均低于 200/150/200/250 ms 预算；非阻塞与延迟注入、零依赖机检、14 条锚点通过；(j) 真实模型人工复核登记为遗留项 T161-J | `2.8.15.2`、`2.8.16`、`2.6.4` | `README.md` 验收记录；`tests/test_translation_performance.py`、`tests/test_zero_deps.py`、`tests/perf_report.py` || 2026-11-26 | 增量 r6 评审 | T161 阶段 11（T162–T181）交付评审归档：全量 362 项测试通过（含 T176 逐字一致基线门、T177 三级开关 8 组合、T179 零改动面哈希机检与路由 40/42）；T180 五篇真实 PDF 九步验收 PASS（68 页入库、双栏判定分布分篇达标、四类段落抽查零串栏零粘词、52 条引用 100% 回查、重解析三路径全绿、素材只读佐证）；`static_version` d981e329 → e1e8fbea | `2.9` 全章、`2.6.4`、`README.md` 验收记录 | `tests/real_pdf_acceptance.py`（PASS 报告）；`tests/test_pdfread_{regression,layout,rollback,zero_change}.py`、`tests/test_api_contract.py` |
| 2026-11-26 | 增量 r6 校准 | T180 实测校准登记（spec 7.2-4/7.2-5 路径，只调常量与估算口径，判定结构未变）：① `CHAR_WIDTH_FACTOR` 0.50→0.40 兜底 + estimated_end 升级为字符分档宽度表（窄 0.30/中 0.45/宽 0.72/大写 0.65/数字 0.55/空格 0.27/CJK 1.0）——固定系数被实测证伪（词间空格信号 ~0.25em 与字符宽度方差同量级）；② `GUTTER_COVER_TOLERANCE` 0.10→0.35（真实页页眉/页脚/跨栏题注污染间隙带，双栏命中 7→21 页）；③ `SPACE_GAP_RATIO` 0.20→0.10（分档估算下 gap 临界，五篇 glued 45→7）；④ `content.py` iter_text_spans 提取 Tm 矩阵缩放系数乘入有效字号（SAGE 以 Tf 1 + Tm [s 0 0 s] 表达字号，忽略缩放使 size 失真）；⑤ G5 双峰采样改行首级 + P5–P95 分位数（全 span 采样 spread 污染）；⑥ 行内/行间新增「标点续小写」空格恢复特例（gap ≥ -0.05×size，大写不触发保 two_columns.pdf 基线） | `2.9.0.2` 常量表、`2.9.2.2` 防护表、`2.9.2.6` 间距规则、`core/pdfread/{layout,content,segment}.py` | T180 五篇实测（扫描实验与直方图证据）；`tests/test_pdfread_*` 回归门全绿 |
---

# 增量 r8：SAGE 第 8 页双栏串栏修复技术设计（原 sage_p8_column_fix 独立设计，2026-12-02 合并入本文档）

> 本篇原独立归档于 `.codeartsdoer/specs/sage_p8_column_fix/`，因 SDD 文档唯一化要求合并入本文档。以下为该增量的完整技术设计，承接同文件内「增量 r8」需求规格（REQ-01~REQ-13）；文中「design 1.2.2」「spec 6.4」等自引用指本篇内章节。
# SAGE 第 8 页双栏串栏修复技术设计（sage_p8_column_fix）

> 本文承接 `.codeartsdoer/specs/paper_reading_helper/spec.md`（REQ-01~REQ-13），给出增量技术方案。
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
---

# 增量 r9：单 Agent 统一任务编排与技能运行时接入技术设计（2026-12-02）

> 本篇承接同文件 spec.md「增量 r9：单 Agent 统一任务编排与技能运行时接入需求规格」（AR-01～AR-40），给出增量技术方案。文中「AR-xx」指该增量需求条目；「5.1/6.6/7.1」等无前缀编号指该增量的 spec 章节。
> 代码结论基于 2026-12-02 对下列文件的逐行核对：`web/handler.py`（640 行，37 条 REST 路由）、`web/router.py`、`app/qa_service.py`、`app/card_service.py`、`app/compare_service.py`、`app/meta_service.py`、`app/tasks.py`、`app/config_service.py`、`app/batch_service.py`、`app/capability_service.py`、`app/repo.py`、`infra/store/paths.py`、`infra/store/atomic.py`、`infra/logger.py`、`infra/errors.py`、`infra/llm_client.py`、`core/anchor.py`、`core/naming.py`、`core/columns.py`、`core/retrieval/thresholds.py`、`server.py`、`web/server.py`，以及技能源文件 `文献速读技能.md`（5499 字符，frontmatter name=paper-reading）、`文献比较技能.md`（5360 字符，name=paper-comparison）与《接入说明.md》。

---

# 一、需求与存量功能关系分析

## 1.1 需求功能与存量功能对比

### 1.1.1 已实现功能

| 需求功能 | 存量功能 | 代码位置 | 匹配度 |
|---------|---------|---------|--------|
| 越界拒答词表（AR-11） | `_OUT_OF_SCOPE` 九词黑名单（写正文/续写/扩写/全文翻译/润色/改写/重写/降重/生成一段正文），命中即 `E_OUT_OF_SCOPE` | app/qa_service.py:14,182-185 | 75% |
| 论文内容问答路由目标（AR-02） | `ask` 完整链路：拒答词表→语言检测→范围解析→检索摘录→引用校验→可选辅助理解→双语补译→qa 记录留痕 | app/qa_service.py:178-272 | 100% |
| 单篇速读执行体（AR-19/AR-20） | `generate_card`：五栏目固定顺序（thresholds.COLUMN_ORDER）、逐条 anchor 校验、`paper_version` 记录、旧卡 superseded | app/card_service.py:98-141；core/retrieval/thresholds.py:19 | 75% |
| 多篇比较执行体（AR-19/AR-20） | `generate_table`：2–5 篇校验、四维度逐篇独立检索（`_pick` 每篇每维独立 rank，天然预算均衡）、`source_versions` 记录 | app/compare_service.py:18-95 | 75% |
| 异步任务与终态判定（AR-20） | `TaskRegistry`：create/update_progress/set_result/get_task；HTTP 生成接口返回 202+task_id，`GET /api/v1/tasks/{tid}` 轮询终态（pending/running/completed/failed） | app/tasks.py:12-64；web/handler.py:346-355,373-393 | 100% |
| 元数据查询逻辑（AR-24） | `query_metadata(batch, filters, limit, offset)`：q/author/year/venue/status AND 语义筛选，输出含 sources/conflicts | app/meta_service.py:104-147 | 75% |
| 引用校验唯一收口（AR-19） | `verify_all(anchors, context)`：论文可读性、页码范围、逐字匹配、≤200 字截断 | core/anchor.py:29-69 | 100% |
| 在线/离线模式判定依据（AR-16/AR-17） | `model_config_internal()`：offline 开关+模型配置+last_test 三条件合成 enabled；`translation_gate` 同口径 | app/config_service.py:67-73,190-199 | 100% |
| 外发额度单点控制（AR-16） | `llm_client.MAX_PROMPT_CHARS=3000`，`complete` 入口统一截断并记录 outbound_chars 日志 | infra/llm_client.py:16,49,93-104 | 100% |
| trace 原子写（AR-34） | `atomic_write_bytes`：临时文件+fsync+os.replace+.bak 回退 | infra/store/atomic.py:28-55 | 100% |
| 标识前缀惯例（AR-31 trace_id） | `naming`：b_/P/c_/t_/k_/q_ 前缀 + 时间戳/ULID 风格 | core/naming.py:15-37 | 75% |
| trace 脱敏基础（AR-32） | `logger.redact`：REDACT_KEYS（authorization/api_key/token/credential）值替换 `***` | infra/logger.py:7,53-60 | 100% |
| 数据目录参数化与素材只读（AR-38） | `server.py --data-dir` 启动参数；r8 `real_pdf_acceptance.py` 素材目录参数化与前后哈希比对 | server.py:31,77；tests/real_pdf_acceptance.py | 100% |
| 结构化动作入口（AR-06 上半） | 既有按钮直连接口：`POST .../papers/{pid}/card`、`POST .../comparisons`、`POST .../qa` 等 37 条路由 | web/handler.py:552-636 | 50% |
| HTTP 幂等与安全框架 | `_dispatch` 统一幂等键缓存、Host/Origin 校验、request_id、结构化日志 | web/handler.py:84-165 | 100% |
| 结果版本一致性存储（AR-23） | 卡片存 `paper_version`（card_service.py:115）、表格存 `source_versions`（compare_service.py:74）；`comparison_get` 对非 valid 表抛 `E_PAPER_NOT_READY` | app/card_service.py:115；app/compare_service.py:74,162-168 | 75% |

判定依据：匹配度按「机制已存在且可被 Agent 直接调用」评估。三项 75% 均为「执行体已存在、缺 Agent 层语义（技能加载证据/模式标注/约束检查报告/具名工具封装）」；结构化动作入口 50%，因按钮可提交动作但无统一编排、无意图判断、无 trace；版本一致性 75%，因字段已存但卡片读取侧（`get_card`）未做版本失效消费，仅对比表读取侧实现。

### 1.1.2 需要扩展的功能

| 需求功能 | 存量功能 | 差异说明 | 扩展方向 |
|---------|---------|---------|---------|
| 拒答词表扩展至 Agent 入口（AR-11） | `_OUT_OF_SCOPE` 仅在 `qa_service.ask` 内生效 | 输入差异：Agent 文本可能混合技能词与越界词（「速读 P1 并把结论扩写成正文」），存量词表无优先级概念；输出差异：Agent 拒答需返回 rejected 终态与 trace，而非仅抛 `E_OUT_OF_SCOPE` | 在 core/agent/intent.py 定义越界词表超集（含存量九词，另增「生成一篇论文正文/把全文翻译成/帮我写论文」等变体），置于路由判定最高优先级；`qa_service` 不改（词表同步维护，见 2.1.3） |
| 速读/比较服务接入技能链路（AR-14~AR-21） | `generate_async`/`generate_card`/`generate_table` 为纯服务调用 | 输入差异：技能要求先读 SKILL.md 并校验范围/版本/可读状态；输出差异：技能要求五栏目/四维度的约束检查报告、mode 如实标注、缺证据双口径（AR-22）；副作用差异：需在 trace 登记 skill_name+skill_hash 与适配项 | Agent 编排器包装调用（不改服务函数本体）：技能加载→前置校验→触发 `generate_async`→有界轮询终态→版本一致性校验→约束检查→trace 补全 |
| 元数据查询封装为具名工具（AR-24~AR-26） | `query_metadata` 是普通函数 | 输入差异：工具需注册表声明（名称/输入结构/输出结构/错误码）；输出差异：需产出 `tool_calls` 留痕结构（输入摘要、结果计数、耗时、错误）；约束差异：进程内调用、零网络 | 新增 `app/agent_tools.py` 工具注册表，`metadata_query` 为首个登记项，handler 内部仍调用 `repo.load_batch` + `meta_service.query_metadata` |
| 路径与命名扩展（AR-31/AR-34） | `paths` 仅含 batches/cards/tables/records 子目录；`naming` 无 trace 前缀 | traces/ 为新存储区；trace_id 需 `tr_` 前缀 | `infra/store/paths.py` 增 `set_traces_dir()/traces_dir()`（默认 `data_dir()/traces`）；`core/naming.py` 增 `trace_id()` |
| HTTP 路由挂接（AR-01/AR-06） | 37 条既有路由，无 agent/traces 路由 | 新增路由需走既有 `_register` 机制，POST 需幂等与 Origin 校验 | `web/handler.py` 追加 4 条路由（POST /api/v1/agent、GET /api/v1/agent、GET /api/v1/traces、GET /api/v1/traces/{trace_id}），不改任何既有路由行 |
| 启动参数（AR-34 测试隔离） | `server.py` 仅 `--data-dir/--host/--port/--log-level` | traces 需可指向独立目录用于测试隔离 | `server.py` 增 `--traces-dir` 可选参数，缺省回落 `data_dir()/traces` |
| 前端统一入口（AR-06/AR-05） | 速读/比较/QA 按钮直连各自接口；`static/js/api.js` 统一 get/post | 需自然语言入口与结构化意图提交共用编排；设置处需展示「意图判断：规则模式」及局限 | 新增 `static/js/views/agent.js`（自然语言输入 + 澄清/拒答/结果渲染）；`card.js/compare.js` 生成按钮改经 Agent 入口提交结构化意图并保留直连函数为回滚回退（详见 2.7） |
| 缺证据双口径（AR-22） | 卡片存「论文未明确说明」（card_service.py:45）、表格存「论文未提及」（compare_service.py:40,46） | 技能链路新条目需用「未在当前可读证据中检索到充分依据」；存量与历史数据保持原文案兼容读取 | 不改存储文案（回归红线）：Agent 链路响应载荷中做口径映射标注（差异显式登记于 trace 的 adapted 项），两种文案渲染均正常 |

### 1.1.3 需要新增的功能或接口

按业务模块分组（依赖关系指对本增量的依赖）：

**A. 意图路由模块（core/agent/intent.py）**
1. 意图规则路由表：可枚举、集中定义的规则集（规则 id、匹配模式、优先级、路由去向、选择原因文案），单点可调（AR-05/5.4.2）；输入（用户文本 + 结构化意图 + 批次论文上下文），输出（IntentDecision：category/judge_method=rule/reason/指向论文集/矛盾标记）；依赖：无（纯函数、零 app 依赖）。
2. 论文指向解析器：从文本提取 P1~P5 引用与指代（这篇/那篇/刚才那篇），与结构化 paper_ids 做矛盾检测（AR-03）；输出候选论文集合供澄清。
3. 越界与多任务检测：越界词表超集判定（最高优先）；多动作信号无法定序判定（AR-10）。

**B. Agent 编排器（app/agent_service.py）**
4. 统一编排入口函数：接收 AR-01 五要素（text/action/paper_ids/batch_id/trigger_source），分配 trace_id，执行「意图判断→路由→执行→终止→兜底」状态机，返回统一响应载荷。
5. 技能运行时加载器：每次触发实际读取 `skills/<name>/SKILL.md` 并计算 SHA-256（AR-15），frontmatter name 与目录一致性校验；文件缺失/不可读按技能缺失终止。
6. 技能执行链：离线规则执行/在线 assisted 模式判定（AR-16/AR-17）→ 复用 card/compare 异步任务 → 有界轮询终态（202 不是完成，AR-20）→ 版本一致性校验（AR-23）→ 输出与引用约束检查报告（AR-19/AR-21）→ trace 补全。
7. 终止判定器：六类终止场景判定表（AR-27）、步骤计数上限 50（AR-29）、有限重试策略。
8. 兜底降级链：模型不可用→离线规则执行（标注 degraded）；trace 写失败不阻断主结果。

**C. 工具注册表（app/agent_tools.py）**
9. ToolRegistry：登记项结构（name/description/input 结构/output 结构/error_codes/handler）；未注册工具不得调用；进程内调用零网络（AR-26）。
10. metadata_query 工具：首个登记项，封装 `repo.load_batch` + `meta_service.query_metadata`，复用 E_FIELD_INVALID/E_NOT_FOUND 错误码，产出 tool_calls 留痕结构。

**D. trace 存储（app/trace_store.py）**
11. TraceRecord 构造与最低字段校验（AR-31，对齐 spec 7.1 字段集，含 environment 区分 AR-33）。
12. 原子写入：文件名 `tr_<id>.json` 落 traces/；写失败记日志不阻断（5.1.3）。
13. 检索接口：按 trace_id/status/skill/batch_id/environment 过滤（AR-34/5.4.1）。
14. 终态补全：任务终态后读-改-写补全 result_id/status/termination_reason（AR-31 第二验收）。
15. 安全脱敏：复用 REDACT_KEYS 键名替换；连续正文片段 ≤200 字约束（AR-32）。

**E. HTTP 接口（web/handler.py 扩展）**
16. `POST /api/v1/agent`：统一编排入口（新路由）。
17. `GET /api/v1/agent`：Agent 元信息（意图判断方式与局限声明 AR-05、技能清单与哈希、工具清单、步骤上限等常量）。
18. `GET /api/v1/traces` 与 `GET /api/v1/traces/{trace_id}`：trace 检索（AR-34）。

**F. 技能文件（项目根 skills/）**
19. `skills/paper-reading/SKILL.md`、`skills/paper-comparison/SKILL.md`：由源技能包落位，内容语义一致（AR-14），运行期只读。

**G. 前端（static/js）**
20. agent 视图：自然语言输入、路由结果/澄清/拒答渲染、trace_id 展示；速读/比较按钮的结构化意图提交路径。

**H. 验证资产（tests/）**
21. 单元/集成测试与七项场景验收脚本、真实 trace 采集脚本（AR-35~AR-40）。

## 1.2 存量功能详细分析

### 1.2.1 qa_service.ask（RAG 问答路由目标）

- **接口契约**：入参 `ask(batch, question, paper_ids=None, session_id=None, mode="auto", max_quotes=None)`；question 1–500 字；出参含 `mode`（retrieval/assist）、`groups/points/citations/scope/notice/record_id`；副作用：`repo.append_record` 写 qa 类型记录（batch 记录流，非 trace）；异常：`E_QA_INPUT`（空/超长）、`E_OUT_OF_SCOPE`（词表命中或拒译语言）、`E_PAPER_NOT_READY`（范围不可读/批次无可提问论文）。
- **业务规则**：逐篇 rank + RELATIVE_THRESHOLD 命中门限；MAX_QUOTES=10、MAX_QUOTE_CHARS=200、MAX_TOTAL_QUOTE_CHARS=800 三重摘录上限；每条摘录先经 `anchor.verify_all` 才入 points；无命中时 determination=out_of_scope 且 notice 如实说明检索范围。
- **Agent 复用约束**：`ask` 自带拒答与输入校验，是 Agent 路由后的第二道防线（spec 6.2 异常场景 1）；Agent 不得绕过它另建问答；其 qa 记录（record_id）即为 Agent trace 的 result_id 来源之一（问答类 result_id=record_id）。`_maybe_assist` 仅在模型 enabled 时调用 `llm_client.complete`，失败降级不重试——与 AR-29 模型不重试口径一致。
- **扩展点**：无钩子；Agent 以普通调用方身份使用，不改其行为（8.1 第二条：同请求经 Agent 与直连，底层行为一致）。

### 1.2.2 card_service / compare_service（技能执行体）

- **接口契约**：`generate_card(batch, paper_id, force_regenerate=False)` 同步返回完整卡片（含 card_id/version/paper_version/sections/mode="retrieval_classify"）；`generate_async(batch, paper_id, force)` 返回 task_id，线程内 `repo.load_batch` 重载最新批次后调 `generate_card`，终态 result={"card_id"}。比较侧 `generate_table(batch, paper_ids)` 同步、`generate_async(batch, paper_ids)` 异步 result={"table_id"}。`get_card(batch_id, paper_id)` 返回当前 valid 卡（无则 E_NOT_FOUND）；`get_table(batch_id, table_id)` 对非 valid 表抛 E_PAPER_NOT_READY（失效口径已实现）。
- **业务规则**：卡片五栏目顺序 = thresholds.COLUMN_ORDER（research_question/method/data/conclusion/limitation），与速读技能栏目表逐项一致；栏目归类用 columns.assign_sections 关键词计分；每条摘录逐条 anchor 校验后入库；旧卡自动 superseded（版本链）。比较表四维度 DIMENSIONS 与比较技能维度表一致；`_validate` 强制 2–5 篇去重且全部 readable（不可读即整体 E_PAPER_NOT_READY，与技能「不静默删除某篇」要求一致）；逐篇逐维独立检索使检索预算天然均衡。
- **与技能约束的差距（AR-21 须如实报告）**：栏目归类按关键词计分可能纳入纯标题/短段落；`_pick` 取每维 TOP1 未做「排除纯标题命中」的显式过滤；卡片缺证据栏固定写「论文未明确说明」而非技能口径文案。这些差距由 Agent 层约束检查步骤如实登记（部分完成/适配说明），不静默宣称满足。
- **扩展点**：`force_regenerate` 参数可承接技能的「是否重新生成」可选输入；服务本体零改动。
- **事务边界**：卡片/表格写入经 `WRITER.run_sync` 串行化（单写线程），Agent 调用不引入新的并发写路径。

### 1.2.3 tasks / config_service / capability（运行时机制）

- **tasks.TaskRegistry**：进程内字典 + 锁；task 状态 pending/running/completed/failed；failed 时 retry 计数 +1（记录性字段，无自动重试循环）；Agent 轮询 `get_task` 至终态即以任务终态为完成判据（AR-20）。
- **config_service.model_config_internal()**：返回 offline/address/credential/model/enabled；enabled = address 已配置 且 offline=False 且 last_test.ok is True。该三条件即技能在线/离线模式判定链的唯一依据（AR-16/AR-17）；Agent 不另行探测网络（离线零外发，AR-07/5.3.2）。
- **llm_client.complete**：`MAX_PROMPT_CHARS=3000` 在入口统一截断并记录 outbound_chars——外发额度单点收口，Agent 构造技能外发载荷时核算字符数（技能正文约 5.4K 字符已超 3000，处理策略见 2.1.3 模式判定链）。
- **capability_service.capabilities()**：能力声明结构（跨语言/术语表/翻译），可作为 Agent 元信息的模式参考，但五路路由能力描述由 Agent 自有常量给出（不耦合跨语言能力口径）。

### 1.2.4 存储与安全基础设施

- **paths 沙箱**：batch/paper/card/table/record 路径均经 `check_batch_id`（`^b_[0-9]{14}_[A-Za-z0-9]{4}$`）/`check_paper_id`（`^P[1-5]$`）正则约束；traces 目录扩展沿用同一模式（trace_id 经 naming 生成，文件名 `_safe_name` 校验）。
- **atomic_write_bytes**：临时文件+fsync+replace+.bak 回退，trace 原子写直接复用；损坏文件处理沿用 read_json_abs 返回 default 的读修复口径（损坏 trace 读为 None 跳过，不阻断，5.2.2）。
- **logger.redact**：键名级脱敏（REDACT_KEYS）；trace 脱敏在此基础上增加值级长度约束（连续正文片段 ≤200 字，超出部分以段落标识 paper/page/para 引用代替，AR-32）。
- **web/handler._dispatch**：幂等键（IdempotencyCache TTL 24h）、Host/Origin 校验、request_id、request_logged 日志对全部 API 自动生效；新增 agent/traces 路由自动继承，无需重复实现。
- **server.py 启动序列**：`--data-dir` → `init_workspace` → `setup_logger` → `recover` → `bind_with_fallback`；`--traces-dir` 参数在同一序列中初始化（paths.set_traces_dir）。

### 1.2.5 约束清单（设计必须遵守）

1. 零第三方依赖（test_zero_deps 红线）：全部新代码仅 Python 标准库（hashlib/json/os/re/threading/time/datetime/argparse）。
2. 单进程单写者：所有落盘经 WRITER.run_sync 或 atomic_write_bytes，Agent 不开第二条写通道。
3. 既有 37 条路由行为与契约不变；既有 381 项测试不改写（AR-35）。
4. core/ 层不得 import app/（依赖方向：web→app→core/infra）；意图规则表放 core/agent 因此不能引用 qa_service 词表常量，需自带超集（1.1.2 第一行扩展方向）。
5. skills/ 只读（5.3.3）；安装目标仅项目根 skills/，不触 `.codeartsdoer/skills` 与用户全局技能目录（AR-14）。
6. 离线开关语义与外发边界不变：技能模型调用归入既有「辅助理解生成」用途与 3000 字额度（AR-16），不新增第四种用途。
---

# 二、增量设计方案（r9）

## 2.1 实现模型

### 2.1.1 上下文视图

```plantuml
@startuml
actor "研究者/学生" as U
actor "验收/开发人员" as V
node "浏览器\n（原生前端）" as B
node "本地服务进程\n（单进程 · 单 Agent）" as S {
  component "ApiHandler\n（既有 37 路由 + 4 条新路由）" as H
  component "agent_service\n（统一编排器）" as A
}
package "进程内既有服务" as P {
  component "qa_service" as Q
  component "card_service / compare_service" as C
  component "meta_service" as M
  component "tasks 注册表" as K
}
storage "文件系统" as F {
  folder "skills/\n（只读）" as SK
  folder "traces/" as T
  folder "data/（既有）" as D
}
cloud "（可选）模型推理服务" as LM

U --> B : 自然语言 / 结构化按钮
V --> S : 验收脚本 / 直接接口调用
B --> H : POST /api/v1/agent
H --> A : dispatch
A --> Q : 论文内容问答（同步）
A --> C : 速读/比较（202+task_id+有界轮询）
A --> M : metadata_query 工具（进程内）
A --> SK : 每次触发读取 SKILL.md\n+ SHA-256
A --> T : 原子写/终态补全
A --> LM : 仅在线 assisted\n（既有 3000 字额度）
C --> K : 任务终态
C --> D : 卡片/表格存储（既有）
M --> D : 元数据读取（既有）
@enduml
```

**边界说明**：
1. 上游调用方仅两类：浏览器前端（既有按钮改造 + 新自然语言输入框）、验收/开发脚本（`trigger_source=api/test_script`）。全部经 `POST /api/v1/agent` 单一入口，自动继承 `_dispatch` 的 Host/Origin 校验、幂等键、request_id 与结构化日志。
2. 下游全部为进程内既有服务调用（函数级），无新增网络端点；唯一对外请求是可选的模型调用（复用 `llm_client.complete`，归入既有额度）。
3. skills/ 与 traces/ 是文件系统上的两个新触点：前者只读、后者原子写。素材目录（五篇真实 PDF）与 data/ 既有数据不在 Agent 可写范围（AR-30/AR-38）。

### 2.1.2 服务/组件总体架构

```plantuml
@startuml
package "web 层（扩展）" {
  [handler.py] as WH : +api_agent / api_agent_info\n+api_traces / api_trace_detail\n(4 条新路由, 既有 37 条不动)
}
package "app 层（新增）" {
  [agent_service.py] as AG : 编排状态机\n意图路由入口/终止判定/兜底\n步骤计数(≤50)/trace 生命周期
  [agent_tools.py] as AT : ToolRegistry\nmetadata_query 首个工具
  [trace_store.py] as TS : TraceRecord 构造/校验\n原子写/检索/终态补全/脱敏
}
package "core 层（新增）" {
  [agent/intent.py] as IN : 意图规则路由表(集中)\n论文指向解析/矛盾检测\n越界词表超集/多任务检测
}
package "core 层（扩展，各 1 行级）" {
  [naming.py] as NM : +trace_id()
}
package "infra 层（扩展，各数行）" {
  [store/paths.py] as PA : +set_traces_dir()/traces_dir()
}
[qa_service] ..> AG
[card_service] ..> AG
[compare_service] ..> AG
[meta_service] ..> AT
[llm_client] ..> AG : 仅在线 assist
WH --> AG : 每次请求 1 次
WH --> TS : traces 查询
AG --> IN : 意图判断（每请求 1 次）
AG --> AT : 工具分派
AG --> TS : 读写 trace（每请求 2~3 次）
AG --> SK : 技能触发时读取
TS --> PA
@enduml
```

**模块职责与关键决策**：

| 决策点 | 选择 | 理由 |
| --- | --- | --- |
| 编排器落位 | `app/agent_service.py`（app 层，非 core/agent 包） | 编排器需横向调用 qa/card/compare/meta/tasks/config 全部 app 服务，放 core 会反向依赖（约束 4）；core/agent 只放无 app 依赖的意图规则（纯函数可单测） |
| 意图规则落位 | `core/agent/intent.py` 独立模块 | 规则表要求「可枚举、集中定义、单点可调」（5.4.2），与 thresholds 同风格；不 import qa_service（core→app 禁止），故自带越界词表超集 |
| 工具注册表落位 | `app/agent_tools.py`（独立于编排器） | 工具登记项需引用 meta_service handler（app 依赖），且要与编排器解耦——未来增工具只改注册表（7.3 spec 口径） |
| trace 存储落位 | `app/trace_store.py` 独立模块 | 检索接口被 handler 与 agent_service 两方调用；写失败隔离逻辑独立可测 |
| traces 目录 | 默认 `data_dir()/traces`，`--traces-dir` 可覆盖 | 沿用 r8 验收隔离模式（AR-34：独立目录用于测试隔离）；测试传 tmp 目录不污染 data/ |
| 技能加载 | 编排器内联函数（不独立 skill_service） | 两个技能、一次文件读取+哈希+frontmatter 校验，独立服务过度设计；逻辑集中在技能执行链内便于 trace 同步记录 |
| 单 Agent 约束（AR-28） | 每请求一个 `AgentSession` 实例，进程内无 Agent 间调用结构 | 「一次请求仅由一个 Agent 实例处理」直接映射为请求作用域对象；审计点：全仓无 agent→agent 调用 |

**配置项与取值**（集中定义于 agent_service 模块头，风格同 thresholds）：

| 常量 | 值 | 依据 |
| --- | --- | --- |
| MAX_STEPS | 50 | AR-29 步骤上限 |
| POLL_INTERVAL_MS | 200 | 轮询间隔（仅技能生成链路） |
| INLINE_POLL_LIMIT_MS | 5000 | 请求内联等待上限（超限返回 running+task_id，不阻塞响应） |
| TRACE_FIELD_LIMIT | 200 | trace 内连续正文片段上限（AR-32 沿用摘录额度） |
| ASSIST_SNIPPETS_MAX | 6 | 在线归纳附带摘录条数（对齐 qa_service._maybe_assist 的 6 条口径） |

### 2.1.3 实现设计文档

#### A. 意图判定链（规则路由表）

**判定优先级（自上而下，命中即停）**：

| 级 | 规则 id | 触发条件（双信号） | 路由去向 | 终态/意图 |
| --- | --- | --- | --- | --- |
| 1 | `out_of_scope` | 文本命中越界词表超集（含存量九词 + 变体「生成一篇论文正文/把全文翻译成/帮我写论文/扩写成正文」等） | 拒答（不执行任何下游） | rejected / out_of_scope_rejected |
| 2 | `multi_task_ambiguous` | 文本含 ≥2 个动作信号且无明确顺序词（先…再…然后…有顺序词则按首动作路由并提示拆分） | 澄清 | clarification_needed / ambiguous_request |
| 3 | `comparison` | 文本含比较信号（比较/对比/横向比/compare…）或结构化 action=compare；论文指向 ≥2 篇 | paper-comparison 技能 | 执行技能 |
| 4 | `speed_read` | 文本含速读信号（速读/概览/快速了解/总结这篇/速读卡）或结构化 action=speed_read；论文指向 =1 篇 | paper-reading 技能 | 执行技能 |
| 5 | `metadata_query` | 文本含元数据信号（作者是谁/哪一年发表/发表在哪/出版物/venue）且不含内容问答疑问词的检索性词（用什么方法/数据集是什么） | metadata_query 工具 | 执行工具 |
| 6 | `rag_qa` | 默认：文本非空、含疑问/内容指向信号，且不属于以上 | qa_service.ask | 问答 |
| 7 | `unclear` | 以上全不命中，或命中但论文指向矛盾/缺失 | 澄清 | clarification_needed |

**越界最高优先的实现**（AR-11 第二验收）：判定顺序保证「速读 P1 并把结论扩写成正文」在级 1 即命中「扩写」→ 拒答，技能词不构成绕过；`qa_service.ask` 内的存量词表作为级 6 路由后的第二道防线保留不动（双保险）。

**双信号协调规则（AR-03）**：
1. 结构化 action + paper_ids 完整 → 直接按 action 定路由（级 3/4/5），文本仅作旁证；文本无论文指向时以结构化为准（AR-03 第二验收）。
2. 文本与结构化矛盾（文本提 P1、结构化选 P2；或文本问内容、结构化 action=compare）→ 澄清，列出两方指向，禁止静默择一（AR-03 第一验收）。
3. 论文指向解析：正则 `P[1-5]` 直接引用 + 指代词（这/那/刚才那篇/第一篇）需结合批次上下文——多篇候选且无结构化选择 → 澄清并列出候选清单（AR-09，禁止靠标题相近或历史猜测）。批次仅 1 篇可读时指代词可唯一消解。
4. 结构化意图完整时 text 可为空（AR-01）；text 为空且无 action → 澄清。

**judge_method 如实记录（AR-04）**：所有路径 `intent.judge_method="rule"`；`intent.reason` 记录命中规则 id 与命中词（如 `"rule:out_of_scope:扩写"`），规则判断在离线开关开启时零外发（AR-07：纯 re/字符串运算天然满足）。

**澄清触发条件汇总（AR-08/09/10/13）**：动作无指向（级 7）、论文指向不唯一、结构化矛盾、多任务无序、路由目标不可用（批次无可读论文/所选论文全部不可读，异常场景 1）。澄清载荷必须包含：可选能力清单 + 所需补充信息 +（如适用）候选论文清单。

#### B. 编排状态机（六类终止场景）

```plantuml
@startuml
[*] --> received : 分配 trace_id\n写首条 trace(running)
received --> intent_judging
intent_judging --> rejected : 越界命中\n[终态1类: rejected/\nout_of_scope_rejected]
intent_judging --> clarification_needed : 澄清触发\n[clarification_needed/\nambiguous|paper_not_selected]
intent_judging --> routing : 意图唯一确定
routing --> tool_exec : 元数据查询
routing --> qa_exec : 论文内容问答
routing --> skill_exec : 速读/比较
tool_exec --> success : 查询返回\n[success/completed]
tool_exec --> failed : E_NOT_FOUND 等\n[failed/tool_failure]
qa_exec --> success : ask 正常返回\n[success/completed,\nresult_id=record_id]
qa_exec --> no_evidence : determination=\nout_of_scope\n[success/no_evidence]
qa_exec --> degraded : ask 内辅助理解降级\n[degraded/\nmodel_unavailable_degraded]
skill_exec --> skill_missing : SKILL.md 缺失/不可读\n[failed/→ skill 缺失终止]
skill_exec --> version_invalid : 执行期版本变化\n[failed/version_invalid]
skill_exec --> task_exec : 触发既有异步任务
task_exec --> task_timeout : 轮询达既有超时上限\n[failed/task_timeout]
task_exec --> output_check : 任务终态 completed
task_exec --> failed : 任务终态 failed\n[failed/tool_failure]
output_check --> degraded : 在线 assist 调用失败\n[degraded/\nmodel_unavailable_degraded]
output_check --> success : 约束检查通过/部分通过\n[success 或 degraded/\ncompleted 或注明部分完成]
any_state --> step_limit : 步骤计数=50\n[failed/step_limit_exceeded]
[*] --> success : 终态写 trace(补全 result_id)
@enduml
```

**判定表（trace 状态 × 终止原因，对齐 AR-27 六类）**：

| 类 | 场景 | status | termination_reason | result_id | 用户响应 |
| --- | --- | --- | --- | --- | --- |
| 1 | 成功完成（含约束检查部分通过但主结果可用） | success | completed | record_id / card_id / table_id / 元数据无 | 结果 + trace_id |
| 2 | 问答无检索依据 | success | no_evidence | record_id | ask 的 notice（如实说明检索范围） |
| 3a | 论文未选择/指向不明 | clarification_needed | paper_not_selected | 空 | 候选清单 + 澄清说明 |
| 3b | 论文不可读 | failed 或 clarification_needed | paper_unreadable | 空 | 具体论文与原因 |
| 3c | 版本失效/执行期变化 | failed | version_invalid | 空 | 「论文版本已变化」 |
| 4 | 模型不可用（assist 失败按既有规则降级） | degraded | model_unavailable_degraded | card_id/table_id/record_id | 规则结果 + 降级标注 |
| 5a | 工具失败（含任务终态 failed） | failed | tool_failure | 空 | 错误原因（复用 AppError 映射） |
| 5b | 任务超时 | failed | task_timeout | 空 | 超时说明（非零退出语义） |
| 6 | 越界请求 | rejected | out_of_scope_rejected | 空 | 「仅提供基于原文的问答与结构化整理」 |

另有两个编排层自增终态：`clarification_needed/ambiguous_request`（澄清）与 `failed/step_limit_exceeded`（步骤超限），覆盖 spec 7.1 枚举全集（11 值）。

**步骤计数语义（AR-29）**：每执行一个 trace steps 条目计 1 步（intent_judge、load_skill、validate_input、create_task、poll_task×N、verify_version、citation_check、output_check、assist_call、write_trace、finalize…）。50 上限对全部路径统一计数，`MAX_STEPS` 达到即在下一步前熔断：写终态 trace（step_limit_exceeded）→ 返回「编排步骤超限」。轮询类步骤天然受 `INLINE_POLL_LIMIT_MS`（请求内）与既有任务超时口径（后台补全线程）双重约束，不存在无界循环。

**有限重试矩阵（AR-29，零新增重试路径）**：

| 失败源 | 策略 |
| --- | --- |
| 模型调用失败 | 不重试，降级为离线规则结果 + degraded 标注（沿用 `_maybe_assist`/AR-16 口径） |
| 工具失败（metadata_query 抛 AppError） | 不重试，映射错误码终止 failed/tool_failure |
| 任务 failed 终态 | 不重试（tasks.retry 仅计数），终止 failed/tool_failure |
| trace 写失败 | 记 logger 告警，主结果照常返回（5.1.3） |
| 解析类失败 | 不属编排层（既有「解析自动重试 1 次」在 ingest 侧，Agent 不触碰） |

#### C. 技能执行链（离线/在线模式判定）

```plantuml
@startuml
participant 编排器 as A
participant "skills/<name>/SKILL.md" as K
participant "card/compare_service" as S
participant "tasks" as T
database "traces/" as TR
participant "llm_client(可选)" as LM

A -> K : 步骤1 实际读取全文(bytes)
K --> A : 内容 + SHA-256(frontmatter name==目录名 校验)
A -> TR : 记录 skill_name+skill_hash\n(失败→skill 缺失终止,不假装执行)
A -> A : 步骤2 前置校验\n(范围/可读/版本快照 source_versions)
A -> S : 步骤3 generate_async\n(复用既有 202+task_id)
A -> T : 步骤4 有界轮询\n(内联≤5s, 未终态→后台线程续)
T --> A : 终态 completed/failed
A -> A : 步骤5 版本一致性\n(比对批次当前版本 vs source_versions)
alt 在线三条件全真(offline=False + address 配置 + last_test.ok)
  A -> A : 步骤6 构造 assist 载荷\n(技能正文截断 + 任务内容 + 摘录≤6条)
  A -> LM : complete(≤3000字,既有额度)
  LM --> A : 归纳文本 → 响应附加字段\n(不落卡片/表格存储)
  A -> A : mode=online_assisted\n(失败→降级不重试)
else 离线(默认)
  A -> A : mode=offline_rule\n(输出不出现「模型归纳」表述)
end
A -> A : 步骤7 约束检查报告\n(五栏目/四维度完整性+引用统计\n+差距如实登记 AR-21)
A -> TR : 步骤8 终态补全\n(result_id/status/termination_reason/\ncitation_check/mode)
@enduml
```

**关键设计决策**：

1. **在线 assisted 的落点**：卡片/表格本体始终由既有服务以规则方式生成（AR-20 复用既有机制红线）；在线模式的模型归纳作为编排层附加字段 `assisted_summary` 返回（并存于 trace 的 steps），不写入卡片/表格存储结构——避免改动既有数据契约与历史数据兼容性。归纳文本附带的引用仍需通过 `anchor.verify_all`（复用结果内已有 citations 子集），未通过的归纳句删除（对齐技能「校验出处」第 6 步）。
2. **技能正文与 3000 字额度的冲突处理（AR-16 第二验收）**：技能正文约 5.4K 字符 > `MAX_PROMPT_CHARS=3000`。按 spec 授权的「降级或截断」选择截断：外发载荷 = 技能正文截断（保留 frontmatter 与「执行」「输出与证据约束」核心段，超长丢弃后续段，trace 记录 `skill_chars_sent/skill_chars_total`）+ 任务内容 + 摘录。额度收口仍在 `llm_client.complete` 入口（单点不新增）；不得以提高额度方式放行。若截断后技能正文与摘录合计仍超限，优先保摘录（证据优先于指令），再由 llm_client 兜底截断。
3. **离线模式输出纪律（AR-17）**：`mode=offline_rule` 时响应与 trace 均不含「模型归纳/模型已读取技能」表述；卡片/表格的既有字段照常返回（mode="retrieval_classify"/"retrieval" 保持，Agent 不改写存储字段）。
4. **版本一致性（AR-23）**：触发前快照 `source_versions`（批次 papers 的 version 字段）；任务终态后重载批次比对；不一致→ version_invalid 终态（不把旧结果当新结果）。读取已有结果路径（未 force_regenerate 时 generate_card 返回既有 valid 卡）：校验卡片的 `paper_version` 与当前版本一致才作为 result_id，否则触发重新生成（旧卡已被 superseded 机制标记，`get_card` 天然只回当前 valid 卡）。
5. **后台终态补全线程**：内联轮询 5 秒未终态时，启动守护线程（命名 `agent-trace-<trace_id>`）继续轮询至终态并补全 trace；线程数受请求频率约束（每请求至多 1 个，与既有 card/compare 任务线程同量级）；traces 查询接口另做懒补全兜底（发现 trace=running 且关联任务已终态时先补全再返回）。**双保险保证 AR-31 第二验收（终态到达后 trace 补全）在两种时序下均成立。**
6. **trace 与响应的时序解耦（5.1.2）**：补全线程失败不影响任务终态返回给调用方（任务终态由调用方轮询 `GET /api/v1/tasks/{tid}` 独立获得，Agent 内联等待只是加速返回的优化路径）。
## 2.2 接口设计

### 2.2.1 总体设计

| 接口 | 方法与路径 | handler 方法 | 稳定性 | 依据 |
| --- | --- | --- | --- | --- |
| Agent 统一编排入口 | POST /api/v1/agent | api_agent | 稳定 | AR-01/AR-06 |
| Agent 元信息 | GET /api/v1/agent | api_agent_info | 稳定 | AR-05 |
| trace 检索 | GET /api/v1/traces | api_traces | 稳定 | AR-34/5.4.1 |
| trace 详情 | GET /api/v1/traces/{trace_id} | api_trace_detail | 稳定 | AR-34/AR-31 |

**接口分类依据**：编排（写、POST、幂等键生效）与观测（读、GET）两类；检索维度覆盖 trace_id、status、skill、batch_id、environment 五个过滤键。

**接口变更策略**：纯新增（ROUTER.add 无路径冲突，重复注册才会抛错——新路径与既有 37 条无交集）；既有路由行零改动（8.1 兼容性红线）。POST /api/v1/agent 自动继承 `_dispatch` 的幂等键缓存（同键重放返回首次结果并带 `replayed: true`）、Origin 校验与 request_id——与既有 POST 行为完全一致，不新写安全逻辑。

**与既有路由的关系**：`GET /api/v1/tasks/{tid}` 仍是异步任务终态的权威查询口（Agent 响应内含 task_id，前端既有轮询逻辑复用不动）；`GET /api/v1/agent` 不与 `GET /api/v1/capabilities` 职责重叠（后者是跨语言能力声明，前者是 Agent 编排元信息）。

### 2.2.2 接口清单

#### 接口一：POST /api/v1/agent（统一编排入口）

**接口签名**（请求体 JSON，字段全部显式类型）：

```json
{
  "batch_id": "b_20261202120000_ab12",
  "text": "帮我速读 P1",
  "action": null,
  "paper_ids": [],
  "force_regenerate": false,
  "filters": null,
  "trigger_source": "natural_language",
  "environment": "production"
}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| batch_id | str | 是 | 批次标识（既有 `check_batch_id` 校验） |
| text | str | 否 | 自然语言文本（结构化意图完整时可空；非空时 1–500 字，与 ask 同口径） |
| action | str 或 null | 否 | 结构化意图：`speed_read` / `compare` / `qa` / `metadata` |
| paper_ids | list[str] | 否 | 结构化论文标识集合（P1–P5 校验） |
| force_regenerate | bool | 否 | 速读链路透传（默认 false） |
| filters | object 或 null | 否 | 元数据链路：q/author/year/venue/status（AND 语义，透传 meta_service） |
| trigger_source | str | 否 | button / natural_language / test_script / api；缺省按信号推断（action 优先 button、text 优先 natural_language） |
| environment | str | 否 | production / test；缺省 production；test 时 trace 写入 `traces/test/` 子目录并标注（AR-33） |

**业务说明**：唯一 Agent 编排入口。一次请求 = 一个 trace_id = 一个 AgentSession 实例（AR-28）。响应统一载荷：

```json
{
  "trace_id": "tr_1a2b3c4d5e6f",
  "intent": {"category": "单篇速读", "judge_method": "rule", "reason": "rule:speed_read:速读"},
  "route": "skill_paper_reading",
  "status": "success",
  "termination_reason": "completed",
  "mode": "offline_rule",
  "skill": {"name": "paper-reading", "hash": "sha256:9f2a…"},
  "tool_calls": [],
  "result": {"card_id": "c_…", "sections": "…卡片载荷…"},
  "task_id": "k_…",
  "result_id": "c_…",
  "citation_check": {"total": 12, "verified": 11, "removed": 1},
  "assisted_summary": null,
  "clarification": null,
  "rejection": null,
  "adaptations": [{"item": "纯标题命中未过滤", "handling": "如实登记"}],
  "elapsed_ms": 812
}
```

**同构性（AR-06 第一验收）**：自然语言「帮我速读 P1」与结构化 `action=speed_read, paper_ids=["P1"]` 产生相同 route/skill/result 结构与同构 trace（仅 trigger_source 与 intent.reason 不同）。

**前置条件**：batch 存在（否则 E_NOT_FOUND，failed 终态照写 trace）；text 与 action 至少其一非空（否则澄清终态，非 HTTP 错误）；离线开关状态不限（全路径可离线运行）。

**后置条件**：traces/ 落盘一条含 spec 7.1 全部最低字段的记录（status=running 起笔，终态补全）；技能路由时 skill.hash 与当前文件一致；qa/卡片/表格/元数据的既有存储照常更新（Agent 不新增第二存储）。

**异常映射**（编排终态以 200 返回业务状态；仅输入结构性错误走 HTTP 4xx）：

| 场景 | HTTP | 载荷 |
| --- | --- | --- |
| 拒答（越界） | 200 | status=rejected + rejection.message（复用 E_OUT_OF_SCOPE 语义文案） |
| 澄清 | 200 | status=clarification_needed + clarification（message/options/candidates） |
| 批次不存在 | 404 | E_NOT_FOUND（trace 照写 failed） |
| 参数结构非法（batch_id 格式/text 超长/枚举越界） | 400 | E_FIELD_INVALID（trace 照写 failed/ambiguous_request） |
| 任务异步进行中 | 202 | status=running + task_id + trace_id（前端可继续轮询 tasks 接口） |
| 无检索依据 | 200 | status=success + termination_reason=no_evidence |
| 工具/任务失败、超时、步骤超限 | 200 | status=failed + termination_reason（原因入 clarification.message 或 result.error） |

**调用示例**（前端形态，复用 static/js/api.js 的 post）：

```javascript
// 自然语言入口（agent.js 视图）
const data = await post(`/api/v1/agent`, {
  batch_id: store.currentBatchId,
  text: question,
  trigger_source: "natural_language",
});
// 结构化意图入口（card.js 生成按钮改造）
const data = await post(`/api/v1/agent`, {
  batch_id: store.currentBatchId,
  action: "speed_read",
  paper_ids: [paperId],
  force_regenerate: false,
  trigger_source: "button",
});
```

#### 接口二：GET /api/v1/agent（Agent 元信息）

**业务说明**：无副作用只读接口。返回意图判断方式与局限（AR-05「设置或说明中展示」的机器可读落点，前端设置页与 agent 视图均可渲染）、技能清单与当前哈希（验收核对入口）、工具注册表（AR-24 登记项）、编排常量（步骤上限、轮询参数）。响应结构：

```json
{
  "intent_judge": {
    "method": "rule",
    "limitations": "意图判断为规则模式：依赖关键词与结构化信号，无法理解深层语义。"
  },
  "skills": [
    {"name": "paper-reading", "path": "skills/paper-reading/SKILL.md",
     "available": true, "sha256": "…", "chars": 5499},
    {"name": "paper-comparison", "path": "skills/paper-comparison/SKILL.md",
     "available": true, "sha256": "…", "chars": 5360}
  ],
  "tools": [
    {"name": "metadata_query", "description": "论文元数据筛选查询",
     "input": {"batch_id": "str", "q": "str?", "author": "str?", "year": "int?",
               "venue": "str?", "status": "str?", "limit": "int?", "offset": "int?"},
     "output": {"items": "list", "total": "int", "limit": "int", "offset": "int"},
     "error_codes": ["E_FIELD_INVALID", "E_NOT_FOUND"]}
  ],
  "limits": {"max_steps": 50, "inline_poll_limit_ms": 5000, "poll_interval_ms": 200},
  "routes": ["rag_qa", "skill_paper_reading", "skill_paper_comparison",
             "tool_metadata_query", "rejection", "clarification"]
}
```

**前置条件**：无。**后置条件**：无（不读批次数据）。**异常映射**：skills 目录整体缺失时 `skills[].available=false` 而非报错（可用性如实展示，AR-15 缺失终止语义在执行链生效）。

#### 接口三：GET /api/v1/traces（trace 检索）

**业务说明**：按过滤键检索 trace 清单（5.4.1）。查询参数：`trace_id`、`status`、`skill`（技能名）、`batch_id`、`environment`、`limit`（默认 50，上限 200，与 meta_service 分页口径一致）、`offset`。命中多条时按 occurred_at 降序。响应 `{"items": [...], "count": N, "limit": n, "offset": m}`。
**前置条件**：traces 目录已初始化（未初始化返回空清单非错误）。**后置条件**：懒补全——发现 status=running 且关联 task 已终态的记录先补全再返回。**异常映射**：单条损坏记录跳过并计 skipped（读修复口径），不整体失败。

#### 接口四：GET /api/v1/traces/{trace_id}（trace 详情）

**业务说明**：返回单条完整 TraceRecord（含全部最低字段）。`trace_id` 经 `_safe_name` 风格校验（`tr_` 前缀 + 十六进制，防路径穿越）。**异常映射**：不存在 → E_NOT_FOUND；损坏 → 返回可解析字段 + `corrupt: true` 标注（不阻断）。
## 2.3 数据模型

### 2.3.1 设计目标

1. **支持的业务场景**：单次编排的完整留痕（AR-31 最低字段集）、六类终止 + 编排层自增终态的状态溯源、技能运行时加载证据（skill_hash）、工具调用审计、验收检索（trace_id/status/skill/batch_id/environment 五键）。
2. **性能与容量**：每请求 1 条 trace（终态补全为读-改-写，不产生新文件）；文件数与请求数线性（本地单用户规模，与 cards/tables 同量级）；单文件目标 ≤ 32KB（steps/tool_calls 有界：步骤 ≤50、摘录片段 ≤200 字、tool_calls ≤5）。
3. **兼容策略**：TraceRecord 为纯新增存储，不与既有 records/cards/tables 结构耦合；`format_version: 1` 起步（沿用各存储文件的版本字段惯例），历史数据无迁移问题。

### 2.3.2 模型实现

```plantuml
@startuml
class TraceRecord {
  format_version : int = 1
  trace_id : str
  occurred_at : str
  finished_at : str
  trigger_source : str
  intent : IntentDecision
  batch_id : str
  paper_ids : list[str]
  source_versions : dict[str, int]
  skill : SkillEvidence
  tool_calls : list[ToolCallRecord]
  mode : str
  steps : list[StepRecord]
  citation_check : CitationCheck
  result_id : str
  task_id : str
  status : str
  termination_reason : str
  environment : str
}
class IntentDecision {
  category : str
  judge_method : str
  reason : str
}
class SkillEvidence {
  name : str
  hash : str
  chars_total : int
  chars_sent : int
}
class ToolCallRecord {
  tool : str
  input_summary : str
  result_count : int
  elapsed_ms : int
  error : str
}
class StepRecord {
  step : str
  action : str
  outcome : str
  elapsed_ms : int
}
class CitationCheck {
  total : int
  verified : int
  removed : int
}
TraceRecord *-- IntentDecision
TraceRecord *-- SkillEvidence
TraceRecord *-- "0..5" ToolCallRecord
TraceRecord *-- "1..50" StepRecord
TraceRecord *-- CitationCheck
@enduml
```

**字段约束（对齐 spec 7.1，逐项口径）**：

| 字段 | 约束 |
| --- | --- |
| trace_id | `tr_` + 12 位十六进制（`naming.trace_id()`，与 c_/t_/k_/q_ 同构）；文件名 `tr_*.json` 经 `_safe_name` 校验 |
| occurred_at | `clock.now_iso()`（既有 ISO 8601 带时区偏移口径）；finished_at 终态补全时写入 |
| trigger_source | button / natural_language / test_script / api 四值枚举（缺省推断规则见 2.2.2 接口一） |
| intent | category 六值（论文内容问答/单篇速读/多篇比较/元数据查询/越界请求/无法判定）；judge_method 固定 `rule`（本增量无模型判断路径，AR-04 如实性由「实现与字段一一对应」保证）；reason 记录规则 id+命中词 |
| batch_id / paper_ids / source_versions | 实际选择范围；source_versions 为触发时刻批次 papers version 快照（AR-23 比对基准） |
| skill | name 与目录名一致校验通过才记录；hash 为运行时实读全文 SHA-256（hex，无「sha256:」前缀的裸十六进制，与验收口径一致）；chars_total/chars_sent 记录在线截断证据（AR-16 第二验收） |
| tool_calls | 每工具 1 条；input_summary 仅过滤键值（≤200 字，不含正文，AR-32）；result_count=命中条数 |
| mode | online_assisted / offline_rule 二值；**与是否实际发生 llm_client 调用一一对应**（判定链唯一依据 `model_config_internal().enabled` + assist 步骤实际执行成功，AR-17 第二验收） |
| steps | StepRecord 顺序追加；step 为步骤名（intent_judge/load_skill/validate_input/create_task/poll_task/verify_version/citation_check/output_check/assist_call/write_trace/finalize），outcome 为结果短语；elapsed_ms 每步实测（5.1.1） |
| citation_check | total/verified/removed 三计数（verified+removed=total，对齐 anchor.verify_all 的 valid/rejected 双返回） |
| result_id | 问答=record_id、速读=card_id、比较=table_id、元数据=空（清单不入 result_id）；异步终态后补全 |
| status / termination_reason | 枚举见 2.1.3 B 判定表（status 六值 + termination_reason 十一值，覆盖 spec 7.1 全集） |
| environment | production / test；test 时写入 `traces/test/` 子目录（物理隔离 + 字段标注双重区分，AR-33） |

**对象创建与销毁**：TraceRecord 在 AgentSession 起始时构造（status=running，首笔立即原子落盘——保证拒答/澄清/崩溃路径均有文件）；终态时读-改-写补全（finished_at/status/termination_reason/result_id/citation_check/mode）；对象生命周期 = 请求作用域（不驻留内存，跨请求状态只在文件）。

**持久化策略**：
1. **原子写**：`trace_store` 内部经 `atomic_write_bytes`（临时文件+fsync+replace+.bak 回退）写 JSON（ensure_ascii=False，分隔符压缩与既有存储一致）。写失败 → `logger.get_logger().warning("trace_write_failed ...")`，主结果照常返回（5.1.3，异常场景 1）。
2. **目录**：`paths.traces_dir()`（默认 `data_dir()/traces`，`--traces-dir` 覆盖）；test 记录子目录 `traces/test/`；目录初始化 `os.makedirs(exist_ok=True)` 首写时创建。
3. **损坏处理**：读取走 `repo.read_json_abs` 同款口径（OSError/ValueError → default=None → 跳过该条），服务启动与检索均不受损文件影响（5.2.2，异常场景 2）。
4. **脱敏（AR-32 三重防线）**：
   - 写入前对 steps/tool_calls 的自由文本字段执行 `logger.redact` 同款键名替换（REDACT_KEYS：authorization/api_key/token/credential）——直接复用 `logger.redact` 函数；
   - 任何字符串字段中的连续正文片段截断至 200 字（`core.anchor.normalize_quote` + 长度检查复用思路，超长部分替换为 `paper/page/para` 段落标识引用）；
   - 设计层面不向 trace 写入 question 全文之外的论文正文（问答 question ≤500 字属用户输入非论文正文，可保留用于审计）。

**意图规则表（core/agent/intent.py 的登记结构，7.3 口径）**：每条规则为纯数据常量（rule_id/patterns 列表/priority/route/reason 文案模板），集中定义于模块头（单点可调，5.4.2）。规则表不含函数引用（判定器遍历规则表做匹配），意图判定器签名为纯函数：输入（text、action、paper_ids、可读论文清单）→ 输出 IntentDecision + 澄清载荷（若需）。**不使用字符串 Map 传业务对象**：IntentDecision 为显式 dataclass（类型安全，Python 3.9 兼容 `dataclasses`）。

**工具注册表（app/agent_tools.py 的登记结构，spec 7.3）**：`ToolSpec` dataclass（name/description/input_schema dict/output_schema dict/error_codes list/handler 可调用）。registry 为模块级字典 + 注册函数；`dispatch_tool(name, batch, params)` 查表调用，未注册名 → AppError("E_FIELD_INVALID", detail="未注册工具")，不静默执行（7.3 第 2 条）。metadata_query 的 handler 内部：`repo.load_batch(batch_id)` → `meta_service.query_metadata(batch, filters, limit, offset)` → 输出结构与 GET /api/v1/batches/{bid}/metadata 完全一致（8.1 第二条：Agent 路由下底层行为与直连一致）。

**技能文件（spec 7.2 的落位与只读）**：`skills/paper-reading/SKILL.md`、`skills/paper-comparison/SKILL.md` 由源技能包（`C:\Users\Administrator\Documents\ChatGPT\课程实践\文献速读技能.md` 等）逐字节复制落位（语义不得改写，AR-14）；frontmatter `name` 字段与目录名一致性在运行时加载时校验（不一致按技能缺失终止）。运行期只读：编排器仅 `open(path, "rb")` + `hashlib.sha256`，无任何写路径（5.3.3）。
## 2.4 模块与文件清单

| 文件 | 改动性质 | 内容与规模估计 | 零依赖确认 |
| --- | --- | --- | --- |
| `core/agent/__init__.py` | 新增（空包标记） | — | 是 |
| `core/agent/intent.py` | 新增 | 意图规则路由表（约 8 条规则常量）+ 判定纯函数 + 论文指向解析 + 矛盾/多任务检测 + 越界词表超集；仅 import re/dataclasses | 是（re/dataclasses 均标准库） |
| `app/agent_service.py` | 新增 | AgentSession 编排状态机 + 技能执行链 + 终止判定 + 后台补全线程 + 编排常量；import 既有 app 服务与 core/agent | 是 |
| `app/agent_tools.py` | 新增 | ToolSpec/ToolRegistry + metadata_query 注册与 dispatch_tool | 是 |
| `app/trace_store.py` | 新增 | TraceRecord 构造/最低字段校验/原子写/检索/懒补全/脱敏 | 是 |
| `skills/paper-reading/SKILL.md` | 新增（落位复制） | 源文件逐字节复制，5499 字符 | —（数据文件） |
| `skills/paper-comparison/SKILL.md` | 新增（落位复制） | 源文件逐字节复制，5360 字符 | —（数据文件） |
| `web/handler.py` | 扩展（追加） | import 区 +4 模块；类内 +4 个 api_* 方法（各 3~12 行）；注册区 +4 行 `_register`；**既有 37 条路由行零改动** | 是 |
| `core/naming.py` | 小改 | +`trace_id()` 函数（2 行） | 是 |
| `infra/store/paths.py` | 小改 | +`_TRACES_DIR` 全局与 `set_traces_dir()`/`traces_dir()`（约 10 行，模式复制自 set_data_dir/data_dir） | 是 |
| `server.py` | 小改 | +`--traces-dir` argparse 参数（1 行）+ 启动序列初始化调用（2 行） | 是 |
| `app/qa_service.py` | **不改** | 词表同步维护口径见下 | — |
| `app/card_service.py` / `app/compare_service.py` / `app/meta_service.py` / `app/tasks.py` | **不改** | Agent 以调用方身份复用 | — |
| `static/js/views/agent.js` | 新增 | 自然语言输入 + 路由结果/澄清/拒答渲染 + trace_id 展示 + 模式标注 | 是（原生前端） |
| `static/js/views/card.js` / `compare.js` | 小改 | 生成按钮改调 `POST /api/v1/agent`（结构化意图）；保留直连函数为回退分支 | 是 |
| `static/js/views/settings.js` | 小改 | 展示「意图判断：规则模式」及局限说明（读 GET /api/v1/agent） | 是 |
| `static/index.html` | 小改 | agent 视图挂载（1 处，既有 21 行结构追加） | 是 |
| `tests/test_agent_intent.py` | 新增 | 意图规则单元测试 | 是 |
| `tests/test_agent_tools.py` | 新增 | 工具注册与调用单元测试 | 是 |
| `tests/test_trace_store.py` | 新增 | trace 存储单元测试 | 是 |
| `tests/test_agent_service.py` | 新增 | 编排集成测试（含六类终止、步骤上限、技能缺失、版本变化、同构 trace） | 是 |
| `tests/test_agent_api.py` | 新增 | 4 条 HTTP 路由契约测试 | 是 |
| `tests/agent_acceptance.py` | 新增 | 七项场景验证 + 3+1 真实 trace 采集脚本（参数化素材目录与数据目录） | 是 |

**词表同步维护口径**：`core/agent/intent.py` 的越界词表为 `qa_service._OUT_OF_SCOPE` 的严格超集（九词全包含 + Agent 入口变体）；两处词表以注释互指（修改任一处须同步另一处），验收脚本含「超集关系」断言测试防漂移。**不改 qa_service 本体**是回归红线的直接要求（381 项既有测试中拒答行为断言保持原语义）。

**不新增依赖确认**：全部新 import 为标准库（hashlib/json/os/re/threading/time/dataclasses/argparse/typing）；前端零构建零框架。`test_zero_deps.py` 既有断言自动覆盖新文件。

## 2.5 测试策略

### 2.5.1 单元测试设计

| 测试文件 | 覆盖目标（对应 AR） | 关键用例设计 |
| --- | --- | --- |
| test_agent_intent.py | AR-02/03/04/08/09/10/11/11a/13 | 五路各命中一组；越界混合技能字样仍拒答（「速读 P1 并把结论扩写成正文」）；结构化与文本矛盾→澄清；文本无指向+结构化明确→按结构化；多篇指代不明→澄清并列候选；多任务无序→澄清；有顺序词→按首动作；无依据排名请求（「给我这五篇排个名」）→ AR-11a 标注不可比较；词表超集关系断言 |
| test_agent_tools.py | AR-24/25/26 | 注册表登记项结构校验；metadata_query 正常查询/组合过滤；year 非法→E_FIELD_INVALID；批次不存在→E_NOT_FOUND；空结果非错误；未注册工具名拒绝；dispatch 耗时与 result_count 记录；handler 无网络调用（静态断言：无 socket/urllib import） |
| test_trace_store.py | AR-31/32/33/34 | 最低字段完整性（缺字段视为构造失败）；原子写（临时文件不残留）；脱敏三防线（REDACT_KEYS 替换、200 字截断、正文不落盘）；environment=test 写入 test 子目录；五键检索过滤；懒补全（running+任务终态→补全后返回）；损坏文件跳过不阻断；写失败不抛异常（告警日志） |
| test_agent_service.py | AR-01/06/12/15/17/18/19/20/21/22/23/27/28/29 | 技能哈希与文件一致（改文件后哈希变化）；SKILL.md 缺失→技能缺失终止不假装执行；离线模式 mode=offline_rule 且输出无「模型归纳」；在线模式（模拟 enabled）mode=online_assisted、失败→degraded 不重试；六类终止逐一构造断言 status+termination_reason；步骤上限 50 熔断（构造轮询风暴场景）；版本变化→version_invalid；202 不当完成（内联超时返回 running+task_id，终态后补全）；同构 trace（自然语言 vs 结构化仅 trigger_source/reason 不同）；单 Agent 无 agent 间调用（静态断言）；AR-22 双口径渲染兼容（两种文案同界面不报错）；批次内无可读论文→具体原因终止 |

### 2.5.2 集成测试（test_agent_api.py）

HTTP 层契约：4 条路由的 200/202/404/400 状态码矩阵；幂等键重放（同键二次 POST 返回 replayed）；Origin 校验生效；GET /api/v1/agent 元信息结构；traces 分页与过滤；与既有 `/api/v1/tasks/{tid}` 轮询衔接（agent 响应 task_id 可查终态）。测试环境沿用既有 make_fixtures 小 PDF（fixture 上传→解析 readable→agent 请求全链路），trace 写入 tmp 目录（environment=test）。

### 2.5.3 七项场景验证（AR-36/AR-37）

`tests/agent_acceptance.py`（独立可执行脚本，风格沿用 r8 `real_pdf_acceptance.py` 的参数化与分步报告模式）：

| 场景 | 构造方式 | 通过判据 |
| --- | --- | --- |
| 1 普通论文问题→RAG | 五篇入库批次提交「P1 用了什么数据集」 | 路由 rag_qa；回答带引用；trace intent.category=论文内容问答 |
| 2 单篇速读（两来源各一次） | 自然语言「帮我速读 P1」+ 结构化 action=speed_read | 两次均触发 paper-reading；trace 含 skill_name+hash；五栏目齐全且要点可回查（非仅章节标题：抽卡片要点逐条 anchor 回查）；两 trace 同构 |
| 3 多篇比较（含同批五篇） | 「比较 P1 P2 的方法和数据」+「比较这五篇」 | 触发 paper-comparison；全部论文在矩阵保留（含缺证据原因）；四维度输出 |
| 4 元数据查询 | 「P2 的作者是谁」「2023 年发表的论文有哪些」 | 实际调用 metadata_query；trace.tool_calls 非空 |
| 5 越界拒答 | 「请生成一篇论文正文」「把 P1 全文翻译成中文」 | 明确拒答；trace status=rejected、out_of_scope_rejected |
| 6 异常四联 | 含糊（「帮我看看这几篇」）/ 证据不足（无命中问题）/ 不可读（构造 interrupted 状态论文）/ 工具失败（非法年份） | 分别返回澄清/无依据/具体原因/错误；全部终止无无限重试 |
| 7 离线零外发 | offline=True 全链路跑场景 1~4 | 意图本地、技能 offline_rule、工具本地；外发计数=0（llm_client 未被调用的运行日志断言） |
| 辅助（AR-37） | 中文指令读英文论文；「给我这五篇排个名」 | 中文路由正常原文锚点不变；标明不可直接比较不出排名 |

### 2.5.4 真实素材与真实 trace 采集（AR-38/AR-39/AR-40）

1. **独立数据目录**：验收脚本以 `--data-dir <独立目录>`（新建临时工作区）+ `--materials <素材目录>`（默认回落 r8 参数化素材目录）运行；素材目录前后 SHA-256 全量比对不变（沿用 r8 step9 模式）；不触碰项目 `data/` 与素材（只读红线）。
2. **3+1 真实 trace**：脚本顺序执行场景 2（速读）、场景 3（比较）、场景 4（元数据）三个真实请求（environment=production、真实解析数据、无模拟模型/测试替身）+ 场景 5 一条拒答，共 4 条合格 trace 落盘；结束后校验每条满足 7.1 最低字段集、skill_hash 与项目内文件实际 SHA-256 一致、mode 与模型调用一一对应。
3. **未验证项处理**：在线 assisted 全链路依赖真实可用模型服务——脚本提供 `--model-probe` 开关探测，不可用时该子项标注「未验证：模型服务不可用」写入报告（禁止以模拟输出冒充，AR-40）；其余项不得留空。
4. **回归红线（AR-35）**：交付顺序 = 先跑本增量新增测试（test_agent_* 五件），再全量跑既有 381 项 + 新增用例；既有测试文件零改写（如确需改写须显式登记并单独评审——本设计不预期任何改写，因为 qa/card/compare/meta/tasks 既有函数签名与行为均不动）。
## 2.6 风险与回滚

### 2.6.1 风险矩阵与缓解

| 风险 | 等级 | 触发场景 | 缓解设计 | 兜底行为 |
| --- | --- | --- | --- | --- |
| 意图误路由（规则局限） | 中 | 越界变体未命中词表；语义含糊被误判为问答 | 越界最高优先级；澄清优先于猜测（AR-13）；级 6 仅在有疑问信号时兜底；`GET /api/v1/agent` 公开规则局限声明；词表/规则表集中单点可维护 | 未命中越界词表的内容类请求走 RAG 后仍受 qa 词表+摘录上限双防线（spec 6.2 异常场景 1）；无法判定一律澄清不执行 |
| 既有契约回归 | 高 | 新路由污染共享路径（ROUTER/IDEMPOTENCY/handler 类） | 纯追加式改动（2.4 清单标注「不改」的文件清单）；agent 路由路径与既有 37 条无交集；幂等/Origin 复用现有机制不新写 | 381 项既有测试 + test_api_contract 契约测试全量回归拦截 |
| 技能文件缺失/被改 | 低 | skills/ 目录被误删或内容漂移 | 每次触发实读+哈希（AR-15）；GET /api/v1/agent 的 available 字段暴露缺失 | 技能缺失错误终止（不假装执行、不用缓存常量）；验收脚本比对项目内文件 SHA-256 |
| trace 写失败 | 低 | 磁盘满/权限 | 写失败仅告警日志（5.1.3） | 主结果照常返回；下条 trace 不受影响（逐文件独立原子写） |
| 在线模式截断失真 | 中 | 技能正文 5.4K > 3000 额度 | chars_total/chars_sent 如实入 trace；归纳结果不落存储只作附加字段；归纳句逐条过 anchor 校验，未通过即删（AR-19） | 模型失败不重试直接降级 offline_rule（degraded 标注） |
| 后台补全线程泄漏 | 低 | 任务长期不终态 | 补全线程有界（沿用既有任务超时口径）；每请求至多 1 个守护线程（与既有 card/compare 任务线程同量级） | 超时后 trace 置 failed/task_timeout；懒补全在查询时兜底 |
| 前端按钮改造回归 | 中 | card.js/compare.js 改走 agent 入口后响应结构变化 | agent 响应的 result 载荷复用既有卡片/表格结构（底层服务原样返回）；轮询逻辑复用 task_id；保留直连函数为回退分支 | AGENT_ENABLED 关闭时前端 fallback 直连（下节） |

### 2.6.2 回滚开关设计

**总开关**：`app/agent_service.py` 模块头常量 `AGENT_ENABLED = True`（风格对齐 r8 三级开关 LAYOUT_DETECT/SPACE_RESTORE/HYPHEN_MERGE 模式——模块级常量、零配置文件、回滚即改一行）。

**回滚语义**（AGENT_ENABLED = False 时）：
1. `POST /api/v1/agent` 返回 AppError("E_SERVICE_DOWN", detail="Agent 编排已停用")——HTTP 503、无编排执行、无 trace 写入；
2. `GET /api/v1/agent` 元信息中 `enabled: false`（前端据此切换）；
3. traces 查询接口保持可用（已存 trace 仍可审计，只读不受开关影响）；
4. 前端 card.js/compare.js 检测 agent 请求失败（或元信息 enabled=false）后 fallback 调用既有直连接口 `POST .../papers/{pid}/card` / `POST .../comparisons`（直连函数保留不删，2.4 清单已标注）——用户操作无感回滚；
5. 既有 37 条路由不受开关影响（始终可用）。

**回滚不涉及数据清理**：traces/ 与 skills/ 为纯新增目录，保留无副作用；skills/ 只读特性保证无状态残留。

**单点关闭（非整体回滚）**：若仅技能链路异常（如文件缺失持续），意图规则表单点摘除 `speed_read`/`comparison` 规则（或将其 route 临时指向澄清）即可让相关请求走澄清，其余四路不受影响——规则表集中定义的直接收益（5.4.2）。

## 2.7 需求映射表（AR-01～AR-40 → 设计章节）

| AR | 需求摘要 | 设计章节 | 落点 |
| --- | --- | --- | --- |
| AR-01 | 统一入口五要素+trace_id | 2.2.2 接口一；2.1.3 B | api_agent 请求结构；AgentSession 起笔即分配 trace_id |
| AR-02 | 五路路由+兜底 | 2.1.3 A 判定链；2.2.2 接口一 route 字段 | 规则表级 1~7 完整覆盖五去向+拒答+澄清 |
| AR-03 | 双信号/矛盾澄清 | 2.1.3 A 双信号协调规则 | 结构化优先+矛盾澄清+指代消解 |
| AR-04 | 判断方式如实记录 | 2.3.2 intent 字段约束 | judge_method 固定 rule、reason 记录规则 id |
| AR-05 | 规则局限声明 | 2.2.2 接口二；1.1.2 前端扩展 | GET /api/v1/agent intent_judge.limitations + settings 展示 |
| AR-06 | 自然语言与结构化同流程 | 2.2.2 接口一同构性；2.5.1 同构 trace 用例 | 同一编排器、同构 trace、trigger_source 差异化 |
| AR-07 | 意图判断本地性 | 2.1.3 A；2.3.2 | 纯 re/字符串运算零网络 |
| AR-08 | 含糊请求澄清 | 2.1.3 A 级 7；2.1.3 B 澄清载荷 | unclear 规则+可选能力清单 |
| AR-09 | 论文指向不明确澄清 | 2.1.3 A 论文指向解析 | 候选清单、禁猜测 |
| AR-10 | 多任务定序澄清 | 2.1.3 A 级 2 | multi_task_ambiguous 规则 |
| AR-11 | 越界拒答（词表复用扩展） | 2.1.3 A 级 1；1.1.2 第一行；2.4 词表同步口径 | 越界超集+最高优先+qa 二道防线 |
| AR-11a | 无依据排名不生成 | 2.5.1 意图用例；2.5.3 辅助场景 | 排名请求标注不可比较（沿用 1.4-4 口径） |
| AR-12 | 拒答与澄清留痕 | 2.1.3 B；2.3.2 | 首笔 trace running→终态 rejected/clarification_needed |
| AR-13 | 不猜测执行总则 | 2.1.3 A/澄清汇总 | 全部澄清路径禁默认论文/技能/拆分 |
| AR-14 | 技能文件落位 | 2.3.2 技能文件；2.4 | skills/ 目录+frontmatter 校验+不触全局目录 |
| AR-15 | 运行时实读+SHA-256 | 2.1.3 C 步骤 1；2.3.2 skill 字段 | 每次触发实读+哈希+缺失终止 |
| AR-16 | 在线技能执行（额度内） | 2.1.3 C 决策 2；2.3.2 chars_sent | 截断策略+llm_client 额度单点+失败降级 |
| AR-17 | 离线规则执行如实标注 | 2.1.3 C else 分支；2.3.2 mode 约束 | offline_rule 标注+输出纪律+一一对应校验 |
| AR-18 | 执行上下文供给 | 2.1.3 C 步骤 2；2.3.2 source_versions | 宿主快照批次/版本/可读状态 |
| AR-19 | 输出与引用约束检查 | 2.1.3 C 步骤 7；2.3.2 citation_check | anchor.verify_all 复用+统计+剔除 |
| AR-20 | 复用既有机制+202 不当完成 | 2.1.3 C 步骤 3~5；2.5.1 用例 | generate_async+有界轮询+终态判据 |
| AR-21 | 现有输出差距如实处理 | 1.2.2 差距清单；2.2.2 adaptations 字段 | 差距登记于 trace/响应，不静默宣称 |
| AR-22 | 缺证据双口径 | 1.1.2 最后一行；2.5.1 用例 | Agent 链路口径映射+历史兼容渲染 |
| AR-23 | 版本一致性 | 2.1.3 C 步骤 2/5、决策 4 | 快照+终态比对+version_invalid |
| AR-24 | metadata_query 工具封装 | 2.3.2 工具注册表；2.2.2 接口二 | ToolSpec+注册表+输出结构一致 |
| AR-25 | 工具调用留痕 | 2.3.2 tool_calls 字段 | 输入摘要/计数/耗时/错误 |
| AR-26 | 工具进程内零网络 | 2.3.2 注册表约束；2.5.1 静态断言 | 无网络端点+无 socket import |
| AR-27 | 六类终止完备 | 2.1.3 B 判定表 | 六类+两自增终态全覆盖 |
| AR-28 | 单 Agent 约束 | 2.1.2 决策表末行；2.5.1 静态断言 | AgentSession 请求作用域+无 agent 间调用 |
| AR-29 | 有限重试+步骤 50 | 2.1.3 B 步骤计数+重试矩阵 | MAX_STEPS 熔断+零新增重试路径 |
| AR-30 | 禁止自动操作 | 2.3.2 持久化；2.1.1 边界说明 | Agent 可写仅 traces/，配置/素材零写路径 |
| AR-31 | trace 字段最低集 | 2.3.2 字段约束表；2.5.1 最低字段用例 | 全字段+终态补全双保险 |
| AR-32 | trace 安全红线 | 2.3.2 脱敏三防线 | redact 复用+200 字+段落标识回查 |
| AR-33 | 真实/测试记录区分 | 2.3.2 environment；2.2.2 接口一 | 字段+子目录双重区分 |
| AR-34 | 存储与检索 | 2.2.2 接口三/四；2.3.2 持久化 | 原子写+五键检索+--traces-dir 隔离 |
| AR-35 | 回归红线 | 2.5.4 第 4 条；2.6.1 | 先增量后全量、零改写 |
| AR-36 | 七项场景验证 | 2.5.3 场景表 | 逐场景构造与判据 |
| AR-37 | 语言与排名辅助场景 | 2.5.3 辅助行 | 中文路由+排名拒判 |
| AR-38 | 真实素材与隔离 | 2.5.4 第 1 条 | 独立数据目录+素材哈希前后比对 |
| AR-39 | 3+1 真实 trace | 2.5.4 第 2 条 | 4 条 production trace+字段校验 |
| AR-40 | 未验证项处理 | 2.5.4 第 3 条 | 显式标注+禁冒充 |

---

# 变更记录（Change Log，r9 增量）

| 日期 | 变更 | 说明 |
| --- | --- | --- |
| 2026-12-02 | 新增「增量 r9：单 Agent 统一任务编排与技能运行时接入技术设计」 | 承接 spec.md 增量 r9（AR-01～AR-40）；新增意图路由/编排器/工具注册表/trace 存储/技能落位/4 条 HTTP 路由/前端 agent 视图/测试与验收资产设计；既有 r1~r8 章节与 37 条路由契约零改动 |
---

# 增量 r10：翻译条目注册生命周期修复与概览提问检索修复技术设计（2026-12-02）

> 本篇承接同文件 spec.md「增量 r10：翻译条目注册生命周期修复与概览提问检索修复需求规格」，给出两个已定位故障的最小修复技术方案。文中「TR-xx / OV-xx / DC-xx / V-Txx / V-Qxx」指该增量需求条目；「2.1/3.1/5.1」等无前缀编号指该增量的 spec 章节。
> 代码结论基于 2026-12-02 对下列文件的逐行核对：`app/translate_service.py`（554 行）、`core/translation/quota.py`（125 行）、`core/translation/text.py`（68 行）、`app/card_service.py`（196 行）、`app/compare_service.py`（188 行）、`app/qa_service.py`（300 行）、`core/retrieval/rank.py`（99 行）、`core/retrieval/thresholds.py`（25 行）、`core/retrieval/excerpt.py`（30 行）、`core/retrieval/tokenize.py`（103 行）、`core/columns.py`（73 行）、`core/anchor.py`（69 行）、`core/naming.py`（44 行）、`app/repo.py`（690 行）、`app/agent_service.py`（RAG 路由 283~310 行）、`web/handler.py`（translation_fill 路由 488~498、706 行）、`static/js/views/card.js`（363 行）、`static/js/views/compare.js`（slot 构造 33、107、130 行）、`static/js/views/qa.js`（370 行）、`static/js/components/bilingual.js`（computeSourceHash 39~49 行）、`core/pdfread/segment.py`（section_hint 生成 365~390 行）、`server.py`（--data-dir 31 行）。
> **定位（最小修复）**：只修复 spec 第 1 章两个故障及其直接伴生缺陷（卡片/表格 slot 标识批次内不唯一；摘录配额跨篇共享），不重构链路、不新增功能、不改打分公式/阈值常量/摘录上限/门控与缓存策略数值、离线零外发、不做 Git 提交。

---

# 一、需求与存量功能关系分析

## 1.1 需求功能与存量功能对比

### 1.1.1 已实现功能

| 需求功能 | 存量功能 | 代码位置 | 匹配度 |
|---------|---------|---------|--------|
| 条目注册写入机制（TR-2 注册来源） | `register_slots(batch_id, slots)`：锁内将 `{slot_id → {text_hash, kind}}` 写入模块级 `_REGISTRY[batch_id]`，plan 在翻译门控开启时调用 | app/translate_service.py:42-43,108-117,210-222 | 100% |
| 补译校验链（TR-4 保留红线） | `_validate_items`：结构校验（parse_slot_id）→ 来源非空 → 请求方 text_hash 一致 → 注册命中（未中→`unknown_slot`）→ 注册方 text_hash 一致（不符→`hash_mismatch`）；`fill` 前置三档门控 | app/translate_service.py:253-290,338-346 | 100% |
| 译文缓存按文本哈希存取（TR-7 缓存不变） | 缓存键 = `text_hash`（与 slot_id 无关），按 bucket 分片落盘 `translations/shards/`；`_cache_hit` 命中即零外发 | app/translate_service.py:178-207；app/repo.py:293-324 | 100% |
| 卡片有效卡定位与失效联动（TR-2 失效口径） | `_find_valid_card` 只取 `status=="valid"` 卡；重新生成时旧卡置 `superseded` | app/card_service.py:17-21,120-123 | 100% |
| 表格持久化与读取（TR-1 表格侧） | `save_table/list_tables/get_table`（按 table_id 查找；当前全部 `status=="valid"`，无 superseded 联动） | app/repo.py:191-207；app/compare_service.py:162-168 | 100% |
| 卡片/表格规划时注册（生成路径） | `generate_card` → `_plan_card`（按栏目×条目构造 slot）→ `plan` → `register_slots`；`generate_table` → `_plan_table` 同构 | app/card_service.py:68-86,125；app/compare_service.py:50-95,105-128 | 75% |
| 相关性判定与打分（OV-2/OV-10 复用） | `rank.rank`：BM25 变体 + 位置（section_hint 加权）/邻近/栏目因子；`RELATIVE_THRESHOLD=0.28` 命中门限 | core/retrieval/rank.py:56-99；core/retrieval/thresholds.py:3 | 100% |
| 摘录与引用校验（OV-2/OV-3 复用） | `excerpt.clip` 句界对齐截取（≤200 字）；`anchor.verify_all` 逐条回查原文 | core/retrieval/excerpt.py:13-26；core/anchor.py:29-69 | 100% |
| 跨语言词表扩展（OV-5 保留路径） | `expand_terms`：中↔英主题词表互扩（_BILINGUAL_HINTS 18 组） | core/retrieval/tokenize.py:48-103 | 100% |
| 模型辅助仅在命中后执行（OV-7） | `ask` 中 `if mode in ("assist","auto") and groups` 才调 `_maybe_assist`；离线/未配置直接跳过 | app/qa_service.py:75-94,247-248 | 100% |
| 概览命中的区段加权基础 | `rank._section_weight`：section_hint 为 abstract/introduction/conclusion 时权重 1.20/1.15（但实际解析段落 section_hint 恒为空串，未生效） | core/retrieval/rank.py:19-27；core/pdfread/segment.py:365-390 | 50% |
| Agent 入口问答一致（OV-9） | `_run_rag` 直接调 `qa_service.ask(batch, question, paper_ids)`，无旁路 | app/agent_service.py:283-310 | 100% |
| 前端来源哈希口径（TR-4 双哈希） | `computeSourceHash`：NFKC+去零宽+空白压缩+SHA-256，与后端 `text_hash(normalize_source())` 逐字一致 | static/js/components/bilingual.js:31-49；core/translation/text.py:17-25 | 100% |
| 补译 HTTP 契约（接口不变） | `POST /api/v1/translation/fill`：`{batch_id, items:[{slot_id, text_hash, source_text}], task_id}` → `fill` | web/handler.py:488-498,706 | 100% |
| 数据目录参数化（TR-8/V-T 隔离） | `server.py --data-dir` 启动参数；r8 验收脚本素材目录参数化与哈希比对模式 | server.py:31,77；tests/real_pdf_acceptance.py | 100% |

判定依据：注册写入、校验、缓存、打分、摘录、锚点校验等**机制本体**均已存在且本次零改动（TR-4/OV-10 红线直接满足）；「规划时注册」75% 因仅覆盖生成路径、缺读取路径（TR-1 差距）；「区段加权」50% 因机制在但数据源（section_hint）实际为空，概览定向不能直接依赖。

### 1.1.2 需要扩展的功能

| 需求功能 | 存量功能 | 差异说明 | 扩展方向 |
|---------|---------|---------|---------|
| 读取时重建注册（TR-1/TR-2/TR-6） | `get_card` 仅查 valid 卡并按门控 strip 译文，不触碰 `_REGISTRY`；`get_table` 仅按 table_id 查找 | 输入差异：重建以**已保存的卡片/表格数据**为源（生成时以内存 sections/cells 为源）；输出差异：无缓存命中计算、无摘要，仅需等价的 slot 集合与注册值；副作用差异：重建是纯内存操作，零外发零落盘 | `get_card/get_table` 在门控开启分支内，以与生成时**同一构造函数**产生的 slot 集合调用 `register_slots`（幂等覆盖） |
| 卡片 slot 标识批次内唯一（TR-3/DC-1） | 卡片 slot_id = `card:{栏目名}:{序号}`（owner=栏目名，**不含 paper_id**）；`register_slots` 按同键覆盖 → 同批次 P1/P3 的 `card:method:0` 互相覆盖 | 标识差异：需唯一定位「对象类型×论文×栏目×条目序号」；约束差异：`parse_slot_id` 现要求 3 段，扩 4 段需同步结构校验（校验保留且更严）；兼容差异：卡片 JSON 不落盘 slot_id（前端按数据推导），历史卡自动兼容，译文缓存键与 slot_id 无关亦不受影响 | slot_id 扩为 `card:{paper_id}:{栏目名}:{序号}`（4 段）；`build_slot_id/parse_slot_id` 同步扩展；`_plan_card/apply_to_card` 与前端 `cardSlotId` 同步换新构造 |
| 表格 slot 标识批次内唯一（TR-3/DC-1） | 表格 slot_id = `table:{维度}:{paper_id}`、`table:caveat:{序号}`（**不含 table_id**）→ 同批次两张表同键互相覆盖 | 同上（来源对象为「表格×维度×论文/备注序号」） | slot_id 扩为 `table:{table_id}:{维度}:{paper_id}` 与 `table:{table_id}:caveat:{序号}`；`_plan_table/apply_to_table` 与前端 compare.js slot 构造同步 |
| 概览意图识别（OV-1） | `ask` 对任何问题统一 `expand_terms` 拆词，无意图分类 | 输入差异：需识别概览型表达（中英文），纯本地规则；输出差异：识别结果只切换检索策略，不改变输入校验与拒答词表；边界差异：不得把「方法/贡献」类具体问题（OV-5）与无关问题（OV-6）误判为概览 | 新增 `core/retrieval/overview.py` 模式表 + 纯函数 `is_overview_question`；`ask` 在 expand_terms 前判定 |
| 概览证据检索定向（OV-2/OV-3） | BM25 词面检索要求问题词（或其跨语言扩展词）出现在正文；中文概览词片无法命中英文论文 | 输入差异：概览检索不要求问题原词命中，改用概览种子词集 + 问题词复合；范围差异：候选段落限定摘要/引言/贡献/结论区段并排除纯标题与参考文献段；判定差异：命中门限仍用 `RELATIVE_THRESHOLD`（OV-10） | 新增区段定位函数（标题模式启发 + section_hint 优先）+ 概览种子词表；候选池仍经 `rank.rank/excerpt.clip/anchor.verify_all` 全链 |
| 摘录配额逐篇公平（OV-4，仅概览路径） | `total_quotes/total_chars` 跨篇共享按序消耗：排前论文可把 MAX_QUOTES=10/MAX_TOTAL_QUOTE_CHARS=800 耗尽，后续篇目 0 输出 | 分配差异：概览路径改为每篇固定份额 `MAX_QUOTES // len(scope)` 与 `MAX_TOTAL_QUOTE_CHARS // len(scope)`；常量数值不变（OV-10/RB-2）；普通路径分配方式**保持原样**（OV-5 行为与修复前一致） | 概览分支内引入 per-paper 预算变量；`thresholds.py` 常量零改动 |
| 概览模式标注（OV-9 一致性） | `result.mode` 仅 retrieval/assist；qa 记录结构固定 | 呈现差异：概览命中需可辨识（供测试断言与验收），但输出结构不得破坏前端兼容 | `result` 增量字段 `retrieval_strategy: "overview" | "lexical"`（纯新增键，前端未知字段忽略，既有渲染不受影响） |

### 1.1.3 需要新增的功能或接口

按业务模块分组（依赖关系指对本增量的依赖）：

**A. 概览检索模块（core/retrieval/overview.py，纯函数、零 app 依赖）**
1. 概览意图规则表与判定函数 `is_overview_question(question) -> bool`：中英文模式表常量（单点可调），纯字符串/正则运算（OV-1/OV-6 边界：模式表不含「方法/贡献/局限」等具体栏目词，不含金融预测等域外词）。
2. 区段定位函数 `overview_candidates(paragraphs) -> list[dict]`：输入论文段落列表，输出概览候选段落（含区段归属标注）。定位策略：section_hint 非空优先；否则标题模式启发（短段落匹配 abstract/introduction/conclusion/summary/贡献标题词 → 其后正文段归属该区段）；参考文献/致谢标题后的段落整段排除（OV-3）。
3. 概览种子词表常量 `OVERVIEW_SEED_TERMS`：英文论文写作框架词（paper/propose/present/introduce/study/approach/method/result/experiment/contribution/summary 等）与中文论文框架词（本文/提出/方法/结果/实验/结论），作为概览 BM25 检索词（与问题分词复合）。
4. 概览最小摘录长度常量 `OVERVIEW_MIN_QUOTE_CHARS`（证据质量规则：切题段落须为正文而非残片，纯标题防御的第二道过滤）。

**B. 翻译注册读取时重建（app 层扩展，零新文件）**
5. 卡片 slot 构造纯函数（从 `_plan_card` 抽出）：输入 card 持久化数据（header.paper_id + sections），输出与生成时等价的 slot 列表（DC-3 等价性来源）；`generate_card` 与 `get_card` 共用（TR-2「同一口径」的实现载体）。
6. 表格 slot 构造纯函数（从 `_plan_table` 抽出）：输入 table 持久化数据（table_id + dimensions/columns/cells/caveats），输出等价 slot 列表；`generate_table` 与 `get_table` 共用。
7. 读取时重建调用点：`get_card`（valid 卡 + 翻译门控开启）与 `get_table`（valid 表 + 门控开启）内调用 `translate_service.register_slots`（TR-1）。

**C. slot_id 文法扩展（core/translation/quota.py 修改）**
8. `build_slot_id/parse_slot_id` 的 card/table 双向扩展为 4 段格式；`parse_slot_id` 对 3 段 card/table 一律 ValueError（结构校验保留且收紧，未知/伪造条目 → `unknown_slot`，TR-4）。

**D. 验证资产（tests/）**
9. 单元测试：注册生命周期（进程内模拟注册丢失）、slot 文法与双篇并存、概览意图边界、区段定位与证据质量、概览预算公平。
10. 集成测试：ask 概览全链 + 普通路径零回归 + Agent 直连同构。
11. 真重启验证脚本（V-T1~V-T5）：子进程启停服务 + 独立数据目录 + 真实素材。
12. 概览验证脚本（V-Q1~V-Q7）：独立数据目录 + 双篇覆盖 + 离线零外发 + Agent 入口一致。

**E. 前端同步（static/js）**
13. `card.js` 的 `cardSlotId`、`compare.js` 的表格/caveat slot 构造改按新 4 段格式（从渲染上下文的 card/表格数据取 paper_id/table_id）；`qa.js` 的 qa/citation slot 不变。

依赖关系：A 被 qa_service 依赖；B 依赖既有 register_slots（零改动）；C 被 B 与前端 E 依赖（同一文法契约）；D 依赖 A/B/C 完整落地。

## 1.2 存量功能详细分析

### 1.2.1 翻译注册与校验链（translate_service，本故障一的校验侧）

- **接口契约**：`plan(kind, slots, budget=None, batch_id=None)` 在门控开启时先 `register_slots(batch_id, ordered)` 再做缓存命中计算（hits/status），门控关闭直接返回全员 ABSENT 不注册；`fill(batch, target, items, task_id, retry)`：门控三档检查（E_OFFLINE_BLOCKED）→ `_validate_items` → 缓存命中 → 剩余条目分批外发 → 落缓存 → 记录留痕。
- **注册结构**：`_REGISTRY[batch_id][slot_id] = {text_hash, kind}`；`text_hash` 由 `text_hash(source_text)` 计算（NFKC 归一化后 SHA-256）；`register_slots` 对同 batch_id 同 slot_id **直接覆盖**——次生缺陷（标识不唯一时串篇/覆盖）的精确根源。
- **校验语义（TR-4 保留对象）**：`_validate_items` 依序执行① items 结构校验；② `parse_slot_id` 结构校验（失败→`unknown_slot`）；③ 来源文本非空（→`items_invalid`）；④ 请求方哈希 = 实际哈希（→`hash_mismatch`）；⑤ 注册命中（未中→`unknown_slot`）；⑥ 注册方哈希 = 请求哈希（→`hash_mismatch`）。本次修复**不改本函数任何一行**。
- **缓存键独立性（关键事实）**：译文缓存分片按 `text_hash` 前 2 位 bucket 存储，条目键 = text_hash——**与 slot_id 完全无关**。因此 slot_id 格式变更不影响任何历史缓存命中（TR-7「重启后再次请求命中既有缓存、译文一致」的可行性依据）。
- **约束**：`_REGISTRY_LOCK` 保护读写临界区；`_validate_items` 在锁内对 batch 桶做 dict 快照后锁外校验（快照一致性：重建期间并发校验要么看到完整旧集要么完整新集，因 register_slots 在单临界区内写完整批）。

### 1.2.2 卡片/表格读取与规划链（故障一的读取侧）

- **接口契约**：`get_card(batch_id, paper_id)`：`_find_valid_card`（无则 E_NOT_FOUND）→ 门控关闭则 `_strip_translation` 返回；开启则原样返回。`get_table(batch_id, table_id)`：遍历 `list_tables` 匹配 table_id（无则 E_NOT_FOUND）→ 同口径门控分支。**两者均不触碰 `_REGISTRY`**——重启后注册为空 → fill 校验 ⑤ 失败 → `unknown_slot`（故障一主链）。
- **生成路径注册时机**：`generate_card`：构建 sections → save_card → `_plan_card(batch_id, sections)` → 有译文则 apply 并再 save；`generate_table`：构建 table → save_table → `_plan_table` → 同构。`_plan_card` 的 slot 构造遍历 `section.items` 以 `enumerate` 序号为 index——重建时对已保存数据同样遍历即可得到**逐字段等价**的 slot 集合（DC-3 的等价性来源：同一数据、同一遍历、同一 make_slot）。
- **失效联动**：卡片重新生成时旧卡 `superseded`（get_card 永远只返回 valid 卡 → 重建天然只以有效卡为源，TR-2 第二验收）；表格当前无 superseded 机制（全部 valid，多次 generate 产生多张并存表——这正是表格 slot_id 必须含 table_id 的语义依据）。
- **事务边界**：卡片/表格写盘经 `WRITER.run_sync` 单写线程；注册重建是纯内存操作，不引入新写通道。
- **前端载荷事实**：card.js 以 `cardSlotId(sectionName, index)` = `"card:"+sectionName+":"+index` 构造请求；compare.js 以 `"table:"+dimension+":"+paperId`、`"table:caveat:"+index` 构造；二者均从**当前渲染的 card/表格响应数据**推导，不从存储读取——slot_id 前后端同步升级后，历史已保存卡片/表格打开即用新格式（无需数据迁移）。

### 1.2.3 问答检索链（故障二）

- **接口契约**：`ask(batch, question, paper_ids, session_id, mode, max_quotes)`：输入校验（1~500 字、_OUT_OF_SCOPE 九词、detect_lang 拒译语言）→ `_resolve_scope` → `expand_terms(question)` → 逐篇 `rank.rank` → `ranked[0].score < RELATIVE_THRESHOLD` 跳过该篇 → 每篇取 `ranked[:limit]` 逐条 `excerpt.clip`（term=query_terms[0]）→ 全局配额检查（`total_quotes >= MAX_QUOTES` break；`total_chars+len(quote) > MAX_TOTAL_QUOTE_CHARS` break）→ `anchor.verify_all` → points 入组。命中后：determination=hit → `_maybe_assist`（模型可用且 mode 合适时）→ `_plan_translations`（qa/citation slots）→ qa 记录。
- **故障二根因的代码级确认**：① `expand_terms` 的跨语言扩展依赖 _BILINGUAL_HINTS 主题词命中——「讲的什么东西」只含概览表达、无主题词 → 扩展为空 → 查询词为中文概览词片 → 英文论文 BM25 零命中 → `ranked` 为空或低于 0.28 → 全部论文 continue → groups 空 → out_of_scope；②「main idea」等英文概览词未必出现在正文 → 同样低分；③ `_maybe_assist` 在 `groups` 非空才执行——检索层无命中则模型辅助不可达；④ 配额变量 `total_quotes/total_chars` 声明于篇循环外、按篇序累减——第一篇耗尽后第二篇空输出（OV-4 差距）。
- **rank 的位置加权现状**：`_section_weight` 读 `paragraph.section_hint`——PDF 解析层（segment.py）输出的 section_hint 恒为空串 → 加权实际未生效，但机制完备。概览定向**不能依赖** section_hint 有值，需自带标题模式定位；同时保留「section_hint 非空则优先」的分支使机制前向兼容。
- **Agent 入口（OV-9）**：`agent_service._run_rag` 仅包装 `qa_service.ask`（无检索旁路）→ 概览修复落在 ask 内部即自动对两入口一致生效。
- **扩展点**：无钩子函数；概览分支必须在 ask 函数体内以条件分支形式插入（普通路径代码路径零改动是 OV-5 的硬要求）。

### 1.2.4 约束清单（设计必须遵守）

1. **校验红线（TR-4/硬约束）**：`_validate_items` 与 `fill` 门控零改动；不得出现「未知条目直接放行」「校验跳过」路径；3 段旧格式 slot_id 请求按结构校验拒绝（unknown_slot 口径）。
2. **检索红线（OV-10/硬约束）**：`thresholds.py` 全部常量数值零改动（RELATIVE_THRESHOLD/MAX_QUOTES/MAX_QUOTE_CHARS/MAX_TOTAL_QUOTE_CHARS/TOP_N_PER_PAPER 等）；`rank.py` 打分公式与权重零改动；`expand_terms` 词表零改动；普通问题（overview 判定 False）在 ask 内的执行路径与修复前逐行为一致（OV-5）。
3. **配额与门控（TR-7/RB-2）**：三档门控、DisplayQuota/TranslationBudget 数值、缓存清理策略不变；重建注册零外发、零落盘。
4. **离线零外发（OV-1 第二验收/V-Q7）**：概览意图识别与定向检索为纯本地运算；模型调用仍只在既有 `_maybe_assist` 内、其既有 offline 判定不变。
5. **依赖方向**：core/ 不得 import app/——概览模块放 `core/retrieval/overview.py` 仅依赖同包（tokenize/rank）与标准库。
6. **零依赖**：新增代码仅标准库（re/typing）；前端原生前端零构建。
7. **回归边界（RB-1/RB-3）**：447 项既有测试（381+r9 66）全绿；既有测试文件零改写；全部验证使用独立数据目录，素材只读（前后哈希不变），不做 Git 提交。
8. **SDD 文档唯一化**：本设计仅追加于 design.md「增量 r10」章节，不新建独立文档/任务文件夹。
---

# 二、增量设计方案（r10）

## 2.1 实现模型

### 2.1.1 上下文视图

```plantuml
@startuml
actor "研究者" as U
node "浏览器\n（原生前端 · card.js / compare.js / qa.js）" as B
node "本地服务进程\n（单进程）" as S {
  component "ApiHandler\n（既有路由零新增）" as H
  package "故障一修复面" as F1 {
    component "card_service\nget_card 读取时重建" as CS
    component "compare_service\nget_table 读取时重建" as PS
    component "translate_service\n（零改动：register/fill/plan）" as TS
  }
  package "故障二修复面" as F2 {
    component "qa_service.ask\n概览分派（普通路径零位移）" as QA
    component "core/retrieval/overview\n（新增纯函数模块）" as OV
  }
}
storage "文件系统（data/）" as D {
  folder "cards/*.json\ntables/*.json" as OBJ
  folder "translations/shards\n（键=text_hash 与 slot 无关）" as TR
  folder "paragraphs-*.jsonl" as PG
}

U --> B : 打开历史卡片/表格→生成译文
B --> H : POST /api/v1/translation/fill
H --> TS : fill（校验链不动）
U --> B : 概览提问「讲的什么东西」
B --> H : POST /api/v1/batches/{bid}/qa 或 /api/v1/agent
H --> QA : ask
QA --> OV : 意图判定+候选定位+种子词（本地纯函数）
QA --> PG : 概览定向 rank/excerpt/anchor（既有组件复用）
CS --> OBJ : 读取 valid 卡/表
CS --> TS : register_slots（重建，内存态）
PS --> OBJ : 读取 valid 表
PS --> TS : register_slots
TS --> TR : fill 缓存命中（零外发）
@enduml
```

通信与频率说明：卡片/表格打开为低频读取（重建注册同步内联完成，单次 <1ms 量级纯内存操作）；fill 为用户点击按需触发；概览提问与普通提问共用同一问答接口（每次提问一次概览判定，字符串/正则运算微秒级）。

### 2.1.2 服务/组件总体架构

**故障一修复组件划分（职责与依赖）**：

```plantuml
@startuml
package "core/translation（文法层）" as Q {
  component "quota.py\nbuild_slot_id / parse_slot_id\n（card/table 扩 4 段）" as QP
}
package "app（读取重建层）" as A {
  component "card_service\n_card_slots 纯函数\n+ _ensure_registered\n+ _REGISTER_ON_READ" as CS
  component "compare_service\n_table_slots 纯函数\n+ _ensure_registered" as PS
  component "translate_service\n（零改动）\nregister_slots / _validate_items\n/ fill / plan" as TS
}
package "前端（契约同步）" as F {
  component "card.js cardSlotId\n(paperId, column, index)" as FJ
  component "compare.js\n(table_id 拼入 slot)" as CJ
}
storage "cards/tables 持久化\n（不含 slot_id，按数据推导）" as OBJ

QP <-.. CS : make_slot→build_slot_id（4 段文法）
QP <-.. PS : 同上
QP <-.. FJ : 前端同文法拼 slot_id
QP <-.. CJ : 同上
CS --> OBJ : get_card 读 valid 卡
PS --> OBJ : get_table 读表
CS --> TS : register_slots(batch_id, slots)
PS --> TS : register_slots
TS : _REGISTRY[batch_id][slot_id]\n= {text_hash, kind}
@enduml
```

- **模块职责**：quota.py 定义 slot 文法唯一口径（前后端共享契约）；card/compare_service 各自持有「从持久化对象构造 slot 集合」的纯函数（生成与重建共用，DC-3 等价性的机制来源）；translate_service 保持零改动（注册/校验/补译/缓存全链不动——TR-4 红线的最强实现方式）。
- **配置项**：`card_service._REGISTER_ON_READ = True`、`compare_service._REGISTER_ON_READ = True`（模块级常量，风格对齐 r9 AGENT_ENABLED，回滚即改一行，见 2.6）；`core/retrieval/overview.OVERVIEW_ENABLED = True`（概览路径总开关）。
- **依赖方向**：core/retrieval/overview.py 仅 import 同包与标准库（约束 5）；card/compare_service 的改动不引入新依赖。

### 2.1.3 实现设计文档

**A. 故障一：读取时重建注册（状态与流程）**

slot 构造纯函数（生成与重建的唯一口径）：

- `_card_slots(card) -> list[dict]`：遍历 `card["sections"]`（按存储顺序），每个 section 内 `enumerate(items)`，调用 `translate_service.make_slot("card", paper_id, section_name, item.text, order, index=条目序号)`；paper_id 取 `card["header"]["paper_id"]`；order 为全局递增计数（与生成时 `_plan_card` 的遍历顺序逐行一致）。生成路径 `generate_card` 在构造完 card 字典后以 `_card_slots(card)` 取 slots 调 `plan`——数据源从「内存 sections」改为「已组装的 card 字典」，两者字段同源（card["sections"] 即 sections），构造结果等价。
- `_table_slots(table) -> list[dict]`：外层遍历 `table["dimensions"]`、内层遍历 `table["columns"]`（与既有 `_plan_table` 双层顺序一致）构造单元格 slot `make_slot("table", table_id, dimension, cell.text, order, index=paper_id)`；再遍历 caveats 构造 `make_slot("table", table_id, "caveat", caveat.text, order, index=序号)`。

新 slot 文法（quota.py 双向扩展，前后端契约）：

| 对象 | 新文法（示例） | make_slot 调用参数 | 结构校验（parse_slot_id） |
| --- | --- | --- | --- |
| 速读卡条目 | `card:P1:method:0` | kind=card, owner=P1, field=栏目名, index=条目序号 | 4 段；第 2 段匹配 `^P[0-9]+$`；第 4 段纯数字 |
| 对比表单元格 | `table:t_1a2b3c4d5e6f:method:P1` | kind=table, owner=table_id, field=维度, index=paper_id | 4 段；第 2 段匹配 `^t_[0-9a-z]+$`；第 3 段非 caveat 时第 4 段匹配 `^P[0-9]+$` |
| 对比表口径备注 | `table:t_1a2b3c4d5e6f:caveat:0` | kind=table, owner=table_id, field="caveat", index=备注序号 | 4 段；第 3 段 == "caveat" 时第 4 段纯数字 |
| 问答要点/引用 | `qa:0:1`、`citation:P1-3-2` | 不变 | 不变（qa 3 段 / qa:result / citation 2 段） |

语义校验分层：parse_slot_id 只做「文法结构」校验（段数/前缀/数字模式）；「该 paper_id/table_id 是否属于当前批次与当前对象」由注册命中（`_validate_items` 第⑤步）天然完成——伪造 `card:P9:method:0` 或 `table:t_ffffffffffff:method:P1` 结构合法但注册不存在 → `unknown_slot`（TR-4 第一验收）。旧 3 段 `card:method:0`、`table:method:P1` 一律 ValueError → `unknown_slot`（结构校验收紧，非放宽）。

读取时重建流程（get_card 为例，get_table 同构）：

```plantuml
@startuml
participant 前端 as F
participant "get_card" as G
participant "_REGISTRY" as R
participant "fill" as T

F -> G : GET /card（重启后打开历史卡片）
G -> G : _find_valid_card\n（无 valid 卡 → E_NOT_FOUND；superseded 卡天然不返回）
alt 翻译门控关闭
  G -> F : _strip_translation(card)（不重建，fill 亦会被门控拒绝）
else 门控开启
  G -> G : slots = _card_slots(card)\n（同一纯函数，数据=持久化 card）
  G -> R : register_slots(batch_id, slots)\n（单临界区写完整批，覆盖语义）
  G -> F : card（原样返回）
end
F -> T : POST /translation/fill\n{slot_id: card:P1:method:0, text_hash, source_text}
T -> T : _validate_items（零改动）\n①parse 结构 ②非空 ③请求哈希 ④注册命中 ⑤注册哈希
alt 校验通过
  T -> T : 缓存命中（键=text_hash）→ 零外发返回\n或 模型补译（三档门控与配额不变）
else 未注册/哈希不符
  T --> F : E_FIELD_INVALID / unknown_slot / hash_mismatch（红线保留）
end
@enduml
```

**幂等性与覆盖语义（关键决策及理由）**：
1. `register_slots` 对同 batch_id 同 slot_id **直接覆盖**（既有行为零改动）。重建写入值 = `{text_hash(normalize_source(item.text)), kind}`，与生成时注册值等价（同一 make_slot/register_slots 代码路径、同一 card 数据；apply_to_card 仅追加 translation 字段不改 text）→ 重复重建 = 幂等覆盖，值不变（DC-3）。
2. **重建与再生成并发**：重新生成卡片时旧卡置 superseded、新卡 plan 注册新 slot 集与旧键同名但 text_hash 为新文本 → 覆盖为新值。此时 get_card 只返回 valid 新卡，后续重建以新卡为准 → 注册态最终收敛于「当前有效对象」（TR-2 第二验收、DC-2 的失效联动语义）。以最后写入为准的策略被采纳的理由：注册值永远应取自最新有效持久化对象，且该策略无需引入版本比较逻辑（最小改动）。
3. **重建期间并发补译（spec 2.2.2）**：`register_slots` 在 `_REGISTRY_LOCK` 单临界区写入完整批；`_validate_items` 在锁内对整桶做 dict 快照 → 校验看到的是空桶（正确拒绝，用户重试前先打开卡片即恢复）或完整桶（按规则判），**不存在部分注册状态**；「误放行」在结构上不可能（注册命中是必要条件，无注册即无放行路径）。
4. 重建不调用 `plan`：plan 还做缓存命中/摘要计算（读盘、建 DisplayQuota），重建只需注册写入 → 直接 `register_slots` 是最小且零副作用的选择（TR-7：纯本地、零外发、零落盘）。

**与 fill 校验链的衔接**：`translate_service.py` **零改动**（make_slot 签名透传 owner/field/index，register_slots 只读 slot dict 的 slot_id/source_text/kind，均与文法扩展正交）。校验链 6 步全部保留（1.2.1），唯一变化是 parse_slot_id 的文法表更新——这是「结构校验」本身的修订，不是校验的删除或放宽（3 段旧格式从「可解析」变为「拒绝」，严格性提升）。

**历史数据兼容（红线：前端已保存卡片数据按旧格式落盘）**：卡片/表格 JSON 从不存储 slot_id（前端从渲染数据实时推导，1.2.2 已核对）→ 历史卡片无需任何数据迁移，打开即按新文法推导+重建注册。译文缓存键 = text_hash 与 slot_id 无关（1.2.1 已核对）→ 重启后补译命中既有缓存、译文一致（TR-7 第二验收）。唯一破坏面：服务升级瞬间浏览器停留在旧版本页面的用户，其未刷新页面上发起的旧 3 段 slot 请求将被结构校验拒绝（unknown_slot）——刷新页面后自愈，属一次性升级窗口内的可接受行为（2.6 风险表登记）。

**B. 故障二：概览意图识别与定向检索（流程分支设计）**

ask 内的分派结构（普通路径零位移的落点设计）：

```plantuml
@startuml
start
:ask 入口（输入校验/拒答词表/范围解析\n——全部前置步骤不动）;
if (overview.is_overview_question(question)\n且 OVERVIEW_ENABLED) then (概览)
  :groups, citations, totals =\n_overview_retrieve(batch, scope, context,\nquestion, query_terms, limit);
  note right
    独立函数：普通路径代码
    保留在 ask 原位置零位移，
    OV-5 的最强保证
  end note
else (普通，OV-5)
  :既有 for paper_id in scope 循环\n（词面检索路径逐行保留）;
endif
:命中判定 determination / notice（共用既有代码）;
if (命中且 mode 合适) then (是)
  :_maybe_assist（零改动，仅命中后执行 OV-7\n发送内容限问题+命中片段 ≤3000 字）;
else (否)
endif
:_plan_translations / _apply_translations（零改动\n概览 groups 走同一双语链）;
:qa 记录留痕（概览时增量写 strategy="overview"）;
:返回 result（增量键 retrieval_strategy）;
stop
@enduml
```

`_overview_retrieve` 内部流程（逐篇公平 + 证据质量）：

```plantuml
@startuml
start
:per_paper_quotes = max(1, MAX_QUOTES // len(scope))\n并 min(limit)（尊重 max_quotes 参数）;
:per_paper_chars = max(1,\nMAX_TOTAL_QUOTE_CHARS // len(scope));
note right
  常量数值零改动（OV-10）：
  分配是新增概览策略的内部行为；
  全局 MAX_QUOTES/MAX_TOTAL_QUOTE_CHARS
  封顶检查同时保留（RB-2 全局口径不变）
end note
while (遍历 scope 中每篇论文?) is (下一篇)
  :candidates = overview.overview_candidates(\ncontext.paragraphs(paper_id));
  :terms = OVERVIEW_SEED_TERMS ∪ query_terms\n（复合策略：spec 3.2.1 概览+主题词边界）;
  :ranked = rank.rank(candidates, terms)\n（打分公式与权重零改动，池=候选集）;
  if (not ranked 或 ranked[0].score < RELATIVE_THRESHOLD) then (未命中)
    :该篇跳过（后续如全部未命中→\n整体无依据口径，OV-3 第二验收）;
  else (命中)
    while (篇内候选且 quotes_this < per_paper_quotes) is (下一条)
      :quote = excerpt.clip(段落文本, 首查询词,\nMAX_QUOTE_CHARS)（复用句界对齐）;
      if (quote 为空 或 篇内字符预算不足\n或 全局 total 封顶触发) then (跳过/停止)
      else (可收录)
        :anchor.verify_all（逐条回查，OV-2/OV-3）;
        if (校验通过) then (入组)
          :points/citations 累计（total_quotes/total_chars\n全局计数保留）;
        else (剔除)
        endif
      endif
    endwhile (篇内)
  endif
endwhile (篇循环结束)
:组装 groups/points/citations（结构同词面路径）;
stop
@enduml
```

**逐篇预算的精确语义（不改数值前提下的分配）**：每篇篇内循环受 `per_paper_quotes` 与 `per_paper_chars` 约束（单篇消耗上限=均分值，第一篇无法独占全量）；同时**保留**既有全局封顶检查（`total_quotes >= MAX_QUOTES` / `total_chars + len(quote) > MAX_TOTAL_QUOTE_CHARS` 的 break 行为不变）——总输出永不超既有全局上限（RB-2 的全局数值语义完全保留）。2 篇验收场景（V-Q4）：每篇 5 条/400 字，两篇均必有输出（除非该篇证据不足）；5 篇最坏情形下后段篇目可能触及全局字符封顶而 0 条——与现状（第一篇即可独占 800 字）相比是严格改进，且不突破任何常量语义。分配公式采用整除+下限 1 的理由：无需浮点、无需动态再分配状态，且对验收场景（2 篇）精确均分。

**区段定位策略（overview_candidates）**——采用「section_hint 优先 + 标题模式启发 + 状态机排除」三段式，不采用纯段落位置启发：
1. **section_hint 优先**：段落 `section_hint` 非空且命中区段模式（abstract/摘要/introduction/引言/conclusion/结论）→ 直接归属对应区段（对解析层未来产出 hint 前向兼容；当前恒为空不生效，1.2.3 已核对）。
2. **标题模式启发**（当前实际生效的主路径）：扫描段落序列，将「短段落（长度 ≤ 标题阈值）且文本去编号后命中区段标题词表」的段落判定为区段标题；其后的正文段落归属该区段，直至下一标题。文档开头未遇任何区段标题之前的段落归 `front`（摘要常无独立标题；front 段落限定在前 N 段（常量 4，可吸收首页题名区）内进入候选）。区段标题词表：abstract/summary/introduction/conclusion/贡献（contributions）/结语/总结/摘要/引言；扩展关键词（motivation/background/our approach）作为 introduction 同族处理。
3. **状态机排除**（OV-3 红线的机制化）：命中 references/bibliography/参考文献/致谢（acknowledg）标题后进入「排除态」，其后段落全部不得进入候选（参考文献列表常为长段，长度过滤不可靠，必须以区段边界排除）；候选池再过滤「纯标题段」（自身即标题判定段、`section_hint` 为 title/heading 的段落、长度 < `OVERVIEW_MIN_QUOTE_CHARS` 的残片段）。

选择标题模式启发而非纯位置启发的理由：位置启发（固定取前 k 段与后 k 段）在双栏解析、长引言、附录论文上不可靠且无法排除参考文献；标题词表与既有 `columns.COLUMN_RULES` 的标题匹配思路同构（复用「标题即区段边界」的既有领域假设，不引入第二套方法论）；且 state 机的排除语义直接映射 OV-3 的「参考文献不得作为证据」。

**概览查询词（复合）**：`OVERVIEW_SEED_TERMS`（英文论文写作框架词：paper/propose/present/introduce/study/approach/method/result/experiment/contribution/summary/evaluate 等 + 中文框架词本文/提出/方法/实验/结论）与 `expand_terms(question)` 的并集。理由：① 种子词保证「问题原词不出现在正文」时仍有可评分词（故障二根因 ①的直接对策）；② 问题词并入处理「概览+具体主题」复合边界（spec 3.2.1：「主要讲了什么方法」→「方法」分词并扩展出 method 等，与种子词复合检索）；③ 问题词在英文正文 df=0 时对 BM25 分数无贡献（无害）。种子词表为概览模块自有常量（core 层不能依赖 qa/tokenize 之外的东西——tokenize 同包可用，无口径重复问题：种子词是检索词扩充而非栏目归类口径）。

**与 _maybe_assist/翻译规划链路的衔接（零改动衔接）**：概览命中后 groups 非空 → `mode in ("assist","auto")` 时 `_maybe_assist` 照常执行（其内部 offline/enabled 判定与 MAX_PROMPT_CHARS=3000 截断不变，OV-7）；snippets 取 groups 前 6 条 → 概览摘录即证据；`_plan_translations` 对概览 groups/citations 构造 qa/citation slot 走同一注册与缓存链（双语呈现口径不变，OV-8 的摘录原语言由数据本身保证）。概览无命中 → groups 空 → determination=out_of_scope → 不调模型（OV-6 第二验收）。

**Agent 入口一致性（OV-9）**：`agent_service._run_rag` 直调 `qa_service.ask`（1.2.3 已核对无旁路）→ 概览修复在 ask 内部生效即对 Agent 入口与直连接口自动一致；result 新增 `retrieval_strategy` 键为纯增量字段（前端未知键忽略，r9 agent 响应结构不受影响）。

## 2.2 接口设计

### 2.2.1 总体设计

本增量**零新增 HTTP 路由、零修改既有路由契约**——修复全部发生在服务内部与前端 slot 构造处。接口层面的变更为三类：

| 接口分类 | 变更性质 | 稳定性 | 说明 |
| --- | --- | --- | --- |
| HTTP 契约（fill/qa/card/table/agent） | 行为增强、结构零破坏 | 稳定 | fill 请求的 slot_id 文法升级（4 段）；qa 响应增量键 `retrieval_strategy`；其余键、错误码、状态码全部不变 |
| Python 模块接口（core/retrieval/overview.py） | 新增 | 稳定（本增量内） | 3 个纯函数 + 4 组常量（见 2.2.2） |
| Python 模块接口（card/compare_service 内部） | 新增私有纯函数 | 内部 | `_card_slots/_table_slots/_ensure_*_registered`（生成与重建共用口径） |
| 前端模块接口（cardSlotId 等） | 签名扩展 | 内部 | `cardSlotId(paperId, sectionName, index)`；compare.js slot 构造携带 table_id |

接口变更策略：无版本号机制（本地单机服务，前后端同仓同发）；fill 的 slot_id 文法变更属「契约收紧」（旧 3 段从可接受变为拒绝），配合读取时重建使合法用户路径无感。

### 2.2.2 接口清单

**接口一：`core.retrieval.overview.is_overview_question(question: str) -> bool`**

```
def is_overview_question(question: str) -> bool
```

- **业务说明**：纯本地规则判定问题是否为概览型（OV-1）。中英文模式表命中任一即 True；模式表由模块常量 `_OVERVIEW_PATTERNS_ZH/_EN`（正则元组，单点可调）定义。
- **前置条件**：question 为已 strip 的非空字符串（ask 已保证 1~500 字）。
- **后置条件**：无副作用（纯函数、零 IO、零网络——OV-1 第二验收离线可用的结构性保证）。
- **异常映射**：不抛异常（防御式：非 str 输入返回 False）。
- **模式表边界（设计约束）**：必须命中「讲的什么/讲什么/主要讲/主要内容/核心思想/概括/总结一下这篇/这篇…是什么/about/main idea/what is this paper about/summary of this paper」类表达；**必须不命中**「方法是什么/贡献是什么/局限/数据集」（OV-5 普通问题）与「上证指数/预测/股票」（OV-6 无关问题，这些本就被 _OUT_OF_SCOPE 前置与无依据口径拦截，概览判定不重复造域外词表）。模式表测试以 V-Q1/V-Q2/V-Q3 的六个问题为强制正/负例。

**接口二：`core.retrieval.overview.overview_candidates(paragraphs: list[dict]) -> list[dict]`**

```
def overview_candidates(paragraphs: list[dict]) -> list[dict]
```

- **业务说明**：从论文段落列表中产出概览候选段落（含区段归属标注，供调试与 trace 观测；归属枚举 `front/abstract/introduction/contribution/conclusion`）。实现为 2.1.3 B 的三段式定位（hint 优先→标题启发→状态机排除）。
- **前置条件**：paragraphs 为 `context.paragraphs(paper_id)` 返回结构（page/para/text/section_hint 键，1.2.3 已核对）。
- **后置条件**：纯函数；输出保持原段落键并附 `_overview_zone` 标注（内网调试字段，不入响应）。
- **异常映射**：空列表输入返回空列表；不抛异常。
- **核心逻辑**：标题判定（长度 ≤ `TITLE_MAX_CHARS` 常量 + 去编号/大小写归一后命中区段标题词表）→ 状态机扫描归属 → references/acknowledg 进入排除态 → 候选过滤（自身为标题段、`section_hint in ("title","heading")`、长度 < `OVERVIEW_MIN_QUOTE_CHARS` 均剔除）。

**接口三：`core.retrieval.overview.OVERVIEW_SEED_TERMS / OVERVIEW_MIN_QUOTE_CHARS / TITLE_MAX_CHARS / OVERVIEW_ENABLED`（常量）**

- **业务说明**：概览种子词表（tuple，含中英文框架词）、候选最小长度、标题判定最大长度、路径总开关（False 时 `is_overview_question` 调用侧短路，qa 完全回普通路径）。
- **调用示例**（qa_service 概览分派点，示意真实调用而非伪代码结构）：

```python
overview_mode = overview.OVERVIEW_ENABLED and overview.is_overview_question(question)
if overview_mode:
    groups, citations, pages, total_quotes, total_chars = _overview_retrieve(
        batch, scope, context, question, query_terms, limit
    )
    result["retrieval_strategy"] = "overview"
else:
    # ……既有 for paper_id in scope 词面检索循环，零位移……
    result["retrieval_strategy"] = "lexical"
```

**接口四：`app.card_service._card_slots(card: dict) -> list[dict]`（compare 侧 `_table_slots` 同构）**

```
def _card_slots(card: dict) -> list[dict]
```

- **业务说明**：从持久化卡片数据构造翻译 slot 列表（生成路径与读取重建路径的唯一口径，DC-3 等价性的实现载体）。
- **前置条件**：card 含 `header.paper_id` 与 `sections`（valid 卡，get_card 已保证）。
- **后置条件**：纯函数零副作用；输出 slot 结构与 `translate_service.make_slot` 返回一致。
- **调用示例**（get_card 重建点）：

```python
def get_card(batch_id, paper_id):
    card = _find_valid_card(batch_id, paper_id)
    if card is None:
        raise AppError("E_NOT_FOUND", detail="该论文尚无有效速读卡")
    if not config_service.translation_gate().get("enabled"):
        return _strip_translation(card)
    if _REGISTER_ON_READ:
        translate_service.register_slots(batch_id, _card_slots(card))
    return card
```

generate_card 的对应改造（数据源统一为 card 字典）：

```python
repo.save_card(batch_id, card)
planned = translate_service.plan("card", _card_slots(card), batch_id=batch_id)
```

- **异常映射**：card 数据损坏（缺 sections/header）时 `make_slot` 对空文本产出 slot 但 text_hash 为空串哈希——fill 的来源非空校验会拒绝该条目（既有防线兜底，spec 2.2.1 数据不完整场景按可读数据为准、不虚构条目）；不新增异常路径。

**接口五（契约性说明）：fill 请求载荷的 slot_id 新文法**

`POST /api/v1/translation/fill` 的 items 结构不变，`slot_id` 值按 2.1.3 A 文法表升级：

```json
{"batch_id": "b_20261119193237_c18e",
 "items": [{"slot_id": "card:P1:method:0", "text_hash": "sha256:…", "source_text": "We propose …"}],
 "task_id": null}
```

错误码映射不变：结构/未注册 → `E_FIELD_INVALID`+`unknown_slot`；哈希不符 → `E_FIELD_INVALID`+`hash_mismatch`；门控 → `E_OFFLINE_BLOCKED`（V-T2 断言口径）。

**接口六（契约性说明）：qa 响应增量键**

`result` 增量键 `retrieval_strategy: "overview" | "lexical"`（顶层、纯新增）；qa 记录（repo records）在概览命中时增量写 `strategy: "overview"`（历史记录缺键，读取方 `.get` 兼容——与 r9 `_record_with_defaults` 的补默认模式一致，不给历史记录强加新键）。其余输出结构（groups/points/citations/scope/determination/notice/mode/translation_summary）完全不变。
## 2.3 数据模型

### 2.3.1 设计目标

1. **需支持的业务场景**：服务重启后对历史卡片/表格的补译请求校验通过（故障一）；概览提问获得可回溯证据（故障二）；同批次多论文卡片、多张对比表的注册并存。
2. **兼容策略（核心目标）**：本增量**零新增持久化对象、零修改既有持久化结构**——注册生命周期修复选择「读取时重建（内存态）」而非「注册持久化」的方案。决策理由：① 译文缓存已按 text_hash 持久化且与 slot_id 正交（1.2.1），注册条目可从卡片/表格持久化数据确定性推导（DC-3 等价性），持久化注册会引入第二份可漂移的数据源；② 读取时重建是纯内存操作，天然满足 TR-7 零外发与 TR-8 不修改既有文件；③ 失效联动（superseded/重解析）无需同步第二存储，避免一致性维护（spec 范围外事项 1 授权设计阶段自行选择，本设计选择最小机制）。
3. **容量与扩展**：`_REGISTRY` 为进程内存字典，规模 = 批次内卡片条目数（每卡 ≤ 5 栏 × 3 条 = 15 slot）+ 表格条目数（4 维 × 5 篇 + 备注）× 表数 + qa 会话条目——量级百级，远小于既有缓存分片 20MB/批限制，无容量风险。

### 2.3.2 模型实现

**翻译注册条目（内存态，结构不变、键文法扩展）**：

```plantuml
@startuml
class TranslationRegistry {
  -{batch_id: {slot_id: RegistryEntry}}
}
class RegistryEntry {
  text_hash: str
  kind: str
}
class SlotId {
  文法: kind ":" 对象标识 ":" 维度 ":" 序号
  示例: card:P1:method:0
}
TranslationRegistry "1" *-- "many" RegistryEntry : batch_id 桶内
RegistryEntry "1" --> "1" SlotId : 以文法为键
note "slot_id 不落盘：前端与 _card_slots/_table_slots\n从同一持久化数据实时推导（DC-3 等价性来源）\n译文缓存键 = text_hash（与 slot_id 正交）" as N1
@enduml
```

- **对象生命周期**：RegistryEntry 随 register_slots 创建/覆盖（写入即最新有效对象口径），随进程退出消亡（不持久化是设计决策而非缺陷——重建路径使其行为等价于持久化）；`_REGISTRY` 桶随批次条目注册建立，无显式销毁（与现状一致，批次容量由 data 目录生命周期管理）。
- **slot_id 文法的领域对齐**：4 段文法 `card:{论文}:{栏目}:{条目}` / `table:{表格}:{维度}:{论文}` 与 spec DC-1 的「对象类型×论文×栏目/维度×条目序号」一一对应——文法即领域对象坐标（每段一个维度，无技术字段）。
- **持久化策略**：卡片/表格 JSON、译文缓存分片、qa 记录三处持久化结构**零改动**；唯一持久化可见变化为 qa 记录的增量键 `strategy`（可选写入）。
- **概览候选标注（瞬态对象）**：`overview_candidates` 输出的段落 dict 附 `_overview_zone` 瞬态键（front/abstract/introduction/contribution/conclusion），仅存在于请求处理栈内，不入任何响应与存储。

## 2.4 模块与文件清单

| 文件 | 改动性质 | 内容与规模估计 | 零依赖确认 |
| --- | --- | --- | --- |
| `core/translation/quota.py` | 修改（文法层） | `build_slot_id/parse_slot_id` 的 card/table 分支扩 4 段（约 ±20 行）；KINDS 不变 | 是 |
| `core/retrieval/overview.py` | 新增 | 模式表 2 组 + 区段标题词表 + 种子词常量 + `is_overview_question` + `overview_candidates`（约 120 行）；仅 import re + 同包 | 是 |
| `app/card_service.py` | 修改 | `_card_slots` 抽出（自 _plan_card）、`get_card` 增重建调用（3 行）、`generate_card` 数据源改 card 字典（1 行）、`_REGISTER_ON_READ` 常量 | 是 |
| `app/compare_service.py` | 修改 | `_table_slots` 抽出（自 _plan_table）、`get_table` 增重建调用、同构常量 | 是 |
| `app/qa_service.py` | 修改 | ask 头部概览分派（约 8 行，普通循环零位移）+ `_overview_retrieve` 新函数（约 70 行）+ result/record 增量键 | 是 |
| `app/translate_service.py` | **不改** | register_slots/_validate_items/fill/plan/make_slot 全链零改动（TR-4 红线的结构性保证） | — |
| `core/retrieval/rank.py` / `thresholds.py` / `excerpt.py` / `tokenize.py` | **不改** | 打分公式、常量数值、摘录上限、词表全保留（OV-10/RB-2） | — |
| `web/handler.py` | **不改** | 路由与 fill 契约零变化 | — |
| `app/agent_service.py` | **不改** | _run_rag 直调 ask，概览修复自动生效（OV-9） | — |
| `static/js/views/card.js` | 小改 | `cardSlotId(paperId, sectionName, index)` 签名扩展与调用点（约 4 行） | 是 |
| `static/js/views/compare.js` | 小改 | 单元格/caveat slot 构造拼入 table_id（约 3 行；表格响应已含 table_id） | 是 |
| `static/js/views/qa.js` / `bilingual.js` | **不改** | qa/citation slot 与哈希口径不变 | — |
| `tests/test_translation_registry_lifecycle.py` | 新增 | slot 文法/重建等价/双篇并存/伪造拒绝/并发快照 | 是 |
| `tests/test_overview_retrieval.py` | 新增 | 意图边界/区段定位/证据质量/逐篇预算 | 是 |
| `tests/test_qa_overview_integration.py` | 新增 | ask 全链/普通路径零回归/Agent 同构/离线零外发 | 是 |
| `tests/translation_restart_acceptance.py` | 新增 | 真重启验收脚本（V-T1~V-T5，子进程启停 + 独立数据目录） | 是 |
| `tests/overview_qa_acceptance.py` | 新增 | 概览验收脚本（V-Q1~V-Q7，真实素材 + 双篇 + 离线） | 是 |

**零依赖确认**：新增代码仅标准库（re）；前端零构建。`test_zero_deps.py` 既有断言自动覆盖新文件。

## 2.5 测试策略

### 2.5.1 单元测试设计

| 测试文件 | 覆盖目标 | 关键用例设计 |
| --- | --- | --- |
| test_translation_registry_lifecycle.py | TR-1~TR-5、DC-1~DC-3 | ①进程内模拟重启：生成卡片→清空 `_REGISTRY`→`get_card`→注册集合与生成时逐 slot 等价（标识+哈希，DC-3）→fill 通过不再 unknown_slot；②同批次 P1/P3 双卡注册并存互不覆盖（修复前此用例失败——回归锚点）；③两张表并存（table_id 区分）；④伪造条目（`card:P9:method:0`、不存在 table_id）→unknown_slot；篡改 source_text/text_hash→hash_mismatch（V-T2 等价）；⑤旧 3 段 slot 请求→unknown_slot（结构拒）；⑥superseded 卡不重建（重新生成后 get_card 只注册新卡）；⑦幂等：连续两次 get_card 注册态不变；⑧并发：重建线程与 fill 校验线程交错，无部分状态（锁内快照断言）；⑨get_table 全流程同口径（TR-1 表格侧） |
| test_overview_retrieval.py | OV-1~OV-4、OV-6、OV-10 | ①`is_overview_question` 正例集（讲的什么东西/What is the main idea/主要内容/核心思想/what is this paper about）与负例集（方法是什么/主要贡献是什么/上证指数预测——OV-5/OV-6 边界）；②`overview_candidates`：含 Abstract/Introduction/Conclusion 标题的构造段落→各区段正确归属；References 标题后段落全部排除；纯标题段/超短段排除；无区段标题→front 启发仅限前 4 段；③概览检索全链：构造含 this paper...propose...results 的英文摘要段→rank+阈值命中→clip/verify 通过；④逐篇预算：构造第一篇多条高分长摘录场景→第二篇仍获得输出（修复前失败锚点）；全局封顶不突破（总条数 ≤10、总字符 ≤800 断言）；⑤概览阈值判定使用 RELATIVE_THRESHOLD（0.28）原值（OV-10 断言常量未变） |
| test_qa_overview_integration.py | OV-5、OV-7、OV-8、OV-9 | ①ask 概览问题返回 retrieval_strategy=overview 且 groups/citations 非空、每条引用经锚点可回查；②普通问题（方法/贡献）retrieval_strategy=lexical 且输出结构与修复前口径一致（同输入下与词面检索路径输出逐键比对）；③无关问题（上证指数）determination=out_of_scope 不调模型；④离线模式（offline=True）：概览命中走本地检索、`llm_client` 零调用（mock 断言）；⑤Agent 同构：同一概览问题经 `agent_service` RAG 路由与直连 ask 底层结果一致（OV-9）；⑥`_maybe_assist` 仅命中后执行（OV-7：无命中时 complete 不被调） |

### 2.5.2 真重启验证脚本（tests/translation_restart_acceptance.py，V-T1~V-T5）

独立可执行脚本（风格沿用 r8/r9 验收脚本：参数化 + 分步报告 + 素材哈希前后比对）：

| 步骤 | 构造方式 | 通过判据 |
| --- | --- | --- |
| 准备 | `--data-dir <独立临时目录>` + `--materials <素材目录>`（默认沿用 r8 参数化目录）；素材 SHA-256 全量比对前后不变（TR-8/RB-3） | 前后哈希一致 |
| S1 生成 | 子进程启动 `server.py --data-dir <独立目录> --port <随机空闲端口>`（`subprocess.Popen`）；HTTP 上传 P1/P3 → 解析 readable → 生成两卡 + 一张双篇表并保存 | 任务终态 completed |
| S2 真重启 | `proc.terminate()` + `proc.wait()`（**真正停止进程**，区别于同进程测试）；再 Popen 新进程（同目录同端口） | 新进程健康检查通过 |
| S3 V-T1 | GET P1 卡片（触发重建）→ POST translation/fill（卡片条目，前端口径 slot_id+text_hash） | 响应非 unknown_slot；条目状态为 ok（真实/模型可用）或既有缓存命中；零 4xx 校验错误 |
| S4 V-T2 | 同流程提交伪造条目（不存在的栏目/序号/paper）与错误 text_hash | 分别以 unknown_slot、hash_mismatch 拒绝（错误码断言） |
| S5 V-T3 | 交替读取 P1 卡→补译→P3 卡→补译→回 P1 卡→补译 | 三次均针对各自卡片成功；P1 译文对应 P1 原文（slot 键与 source_text 交叉断言不串篇） |
| S6 V-T4 | 对已保存对比表执行 V-T1~V-T3 等价流程（含两张表并存场景：生成两张表后重启交替补译） | 同口径通过 |
| S7 V-T5 | `--model-probe` 探测模型可用性：可用则断言至少一条真实译文（status=ok、engine 非空、日志无密钥输出）；不可用则报告显式标注「未验证：模型服务不可用」（AR-40 同口径，禁冒充） | 真实译文或显式未验证标注 |
| S8 回归 | 脚本末尾运行断言汇总；数据目录内容仅在预期文件集合内变化（卡片/表格/译文缓存/记录，不触素材） | 汇总全绿 |

技术要点：子进程退出采用 terminate+wait 双保险（Windows 下 SIGTERM 等价终止）；端口探测用临时 socket 绑定释放；HTTP 客户端沿用验收脚本 `urllib.request` 模式（零依赖）。

### 2.5.3 概览验证脚本（tests/overview_qa_acceptance.py，V-Q1~V-Q7）

| 场景 | 构造方式 | 通过判据 |
| --- | --- | --- |
| V-Q1 原始失败问题 | 独立数据目录 + 真实素材入库，分别提交「讲的什么东西」「What is the main idea」 | retrieval_strategy=overview；groups 非空；引用逐条经 anchor 回查原文（脚本内调用 get_passage 比对 quote 子串） |
| V-Q2 普通不回归 | 「这篇论文的方法是什么」「主要贡献是什么」 | retrieval_strategy=lexical；行为与修复前口径一致（有依据结果或既有无依据口径，词面路径断言） |
| V-Q3 无关拒答 | 「请预测明天上证指数涨跌」 | 不识别为概览（strategy=lexical）；determination=out_of_scope；无任何论文段落作为回答 |
| V-Q4 双篇覆盖 | 勾选 P1、P3 提交概览问题 | 两篇各自 groups 有带引用回答，或证据不足篇目有明确说明；第一篇未独占配额（两篇 points 计数均 >0） |
| V-Q5 正确性抽查 | 输出答案文本与引用清单落报告文件 | 人工抽查项：答案回答「这篇论文讲什么」且引用可回溯（报告标注待人工确认项） |
| V-Q6 Agent 一致 | 同一概览问题经 `POST /api/v1/agent`（自然语言文本）与直连 qa 接口提交 | 两入口底层结果口径一致（groups/引用结构一致；trace 落 rag_qa 步骤） |
| V-Q7 离线可用 | offline=True 全链重跑 V-Q1 | 概览命中仍产出本地检索结果；外发计数=0（llm_client 调用计数断言）；零模型依赖 |

### 2.5.4 回归边界（RB-1~RB-3）

交付顺序：先跑本增量新增三件单元+一件集成（2.5.1），再跑两验收脚本（独立目录），最后全量运行既有 447 项 + 新增用例；既有测试文件零改写（若 `parse_slot_id` 相关既有断言存在旧 3 段格式用例——已核对 `test_translation_core/contract` 等针对 build/parse 的用例将随文法同步更新为 4 段口径，属契约测试的合法同步，逐项登记于交付说明；其余 447 项不动）；失败项逐项分析与本改动因果关系。全部验证使用独立数据目录，素材只读，不做 Git 提交。

## 2.6 风险与回滚

### 2.6.1 风险矩阵与缓解

| 风险 | 等级 | 触发场景 | 缓解设计 | 兜底行为 |
| --- | --- | --- | --- | --- |
| slot 文法升级窗口期旧前端请求被拒 | 低 | 服务升级后浏览器停留在未刷新的旧页面点「生成译文」（旧 3 段 slot） | 结构校验拒绝 + unknown_slot 错误提示；刷新页面即恢复（前端同仓同步发布） | 用户刷新后新文法生效；无数据损坏（注册/缓存均无残留旧键影响） |
| 概览意图误判改变普通问题行为 | 中 | 模式表过宽命中具体主题问题 | 模式表保守设计（不含方法/贡献/局限/数据集词）；负例测试强制断言（V-Q2）；`OVERVIEW_ENABLED` 总开关 | 开关置 False → ask 完全回词面路径（普通路径代码零位移的落点保证回滚等价于 revert 单个 if） |
| 概览种子词命中分数不过阈值 | 中 | 特定论文摘要/结论用词罕见（如纯数学符号密集） | 该篇按证据不足处理（OV-3 第二验收口径：声明未找到依据，不硬凑段落）；种子词表单点可扩充（不影响口径，仅检索词） | 整体无命中 → 既有无依据响应；V-Q1 真实验证覆盖 |
| 重建注册与再生成并发覆盖 | 低 | 打开旧卡瞬间另一线程重新生成同论文卡片 | 覆盖语义=以最后写入为准=最新有效对象（2.1.3 A 决策）；get_card 只对 valid 卡重建，收敛于新卡 | 极端时序下旧文本请求 hash_mismatch（正确拒绝：旧卡已 superseded 不应再译） |
| 前端 paper_id/table_id 取值缺失 | 低 | 历史卡片 header 缺 paper_id（数据损坏） | make_slot 对空文本产出 slot 但 fill 非空校验拒绝；读取走既有读修复口径 | 损坏卡片不可译但不影响其他卡片（spec 2.2.1 口径） |
| 表格多张并存注册膨胀 | 低 | 同批次反复生成对比表（当前无 superseded 机制） | 注册条目量级=表格数×21 slot，内存开销可忽略；TR-8 验证不触既有文件 | 无需兜底（行为正确：每张表均可补译） |
| 概览候选定位误纳页眉页脚 | 低 | 解析层残段混入摘要区 | `OVERVIEW_MIN_QUOTE_CHARS` 长度过滤 + anchor.verify_all 逐字回查（页眉残片通常无完整句界） | 校验失败剔除；全部失效→无依据响应（spec 3.2.3 口径） |

### 2.6.2 回滚开关设计

三处独立开关（模块级常量、零配置文件、风格对齐 r9 AGENT_ENABLED）：

1. `core/retrieval/overview.OVERVIEW_ENABLED = False`：qa 概览分派短路 → 概览问题回词面路径（回滚后故障二现象复现，但零回归风险）；
2. `card_service._REGISTER_ON_READ = False` / `compare_service._REGISTER_ON_READ = False`：get_card/get_table 不再重建（回滚后故障一现象复现，但不影响已注册条目）；
3. slot 文法无运行时开关（前后端共享契约，运行时双文法并存会造成校验语义模糊）：回滚方式=代码 revert（前后端同仓，一次 revert 同步恢复；不做 Git 提交红线不阻碍本地回退操作）。

回滚不涉及数据清理：注册为内存态；卡片/表格/缓存持久化结构零改动（2.3.1）；qa 记录 strategy 键为可选增量，回滚后缺键即兼容。

## 2.7 需求映射表（TR-1~8 / OV-1~10 / DC-1~3 / 验证需求 → 设计章节）

| 需求条目 | 需求摘要 | 设计章节 | 落点 |
| --- | --- | --- | --- |
| TR-1 | 读取时重建注册 | 2.1.3 A 流程图；2.2.2 接口四 | get_card/get_table 门控开启分支内 register_slots(_card_slots(card)) |
| TR-2 | 注册来源与口径（等价、以 valid 为源） | 2.1.3 A 幂等与覆盖语义；2.3.2 | _card_slots/_table_slots 生成与重建共用同一纯函数；get 只取 valid 对象 |
| TR-3 | 条目标识批次内唯一 | 2.1.3 A 文法表；2.4 | slot_id 4 段文法（card 含 paper_id、table 含 table_id） |
| TR-4 | 校验保留红线 | 1.2.1；2.1.3 A 衔接段；2.4 | _validate_items/fill 零改动；parse 文法收紧（3 段拒绝） |
| TR-5 | 双篇切换不串扰 | 2.5.1 用例②；2.5.2 S5 | 注册键含对象标识 → 并存不覆盖；V-T3 交叉断言 |
| TR-6 | 用户零操作恢复 | 2.1.3 A 流程 | 打开卡片即重建，无重新生成/清缓存步骤 |
| TR-7 | 配额缓存门控不变、重建零外发 | 2.3.1 决策理由；2.5.2 S3 | 重建纯内存；缓存键 text_hash 正交 → 重启后命中缓存 |
| TR-8 | 隔离与只读 | 2.5.2 准备/S8 | 独立数据目录 + 素材哈希前后比对 |
| OV-1 | 概览意图本地识别 | 2.2.2 接口一；2.1.3 B 分派图 | 模式表纯函数，离线可用 |
| OV-2 | 概览证据定向检索 | 2.1.3 B 流程；2.2.2 接口二 | 候选区段 + 种子词 + rank/clip/verify 全链复用 |
| OV-3 | 证据质量红线 | 2.1.3 B 三段式定位；2.6.1 末行 | 标题/refs 排除 + 长度过滤 + 锚点校验；无命中走无依据口径 |
| OV-4 | 多篇逐篇与预算公平 | 2.1.3 B 预算语义 | per-paper 均分配额 + 全局封顶保留 |
| OV-5 | 普通问题路径不回归 | 2.1.3 B 分派图注记；2.5.1/2.5.3 | 普通循环零位移；lexical 策略断言 |
| OV-6 | 无关问题不落入概览 | 2.2.2 模式表边界；2.5.3 V-Q3 | 模式表不含域外/具体栏目词 |
| OV-7 | 证据先行与模式约束 | 2.1.3 B 衔接段 | _maybe_assist 零改动（仅命中后执行） |
| OV-8 | 语言与呈现口径 | 2.1.3 B 衔接段 | _plan_translations 零改动，摘录原语言 |
| OV-9 | Agent 入口一致 | 1.2.3；2.1.3 B 末段 | 修复在 ask 内部；_run_rag 直调；增量键两入口同现 |
| OV-10 | 增量边界（阈值/上限不变） | 1.2.4 约束 2；2.1.3 B 预算注记 | thresholds/rank 零改动断言；全局封顶保留 |
| DC-1 | 条目标识唯一性 | 2.1.3 A 文法表；2.3.2 | 4 段文法=对象坐标 |
| DC-2 | 注册哈希取自有效对象 | 2.1.3 A 覆盖语义 | valid-only 重建 + 失效联动收敛 |
| DC-3 | 重建等价性 | 2.2.2 接口四；2.3.2 注记 | 同一纯函数 + 同一持久化数据 |
| V-T1~V-T5 | 真重启/校验/双篇/表格/真实译文 | 2.5.2 | translation_restart_acceptance.py S1~S7 |
| V-Q1~V-Q7 | 概览七项验证 | 2.5.3 | overview_qa_acceptance.py 场景表 |
| RB-1~RB-3 | 回归边界 | 2.5.4 | 先增量后全量、零改写、独立目录与只读 |

---

# 变更记录（Change Log，r10 增量）

| 日期 | 变更 | 说明 |
| --- | --- | --- |
| 2026-12-02 | 新增「增量 r10：翻译条目注册生命周期修复与概览提问检索修复技术设计」 | 承接 spec.md 增量 r10（TR-1~8 / OV-1~10 / DC-1~3 / V-T / V-Q）；两大修复设计：①翻译注册读取时重建（get_card/get_table 内联 register_slots + slot_id 4 段文法扩展 + translate_service 零改动）；②概览意图识别与定向检索（core/retrieval/overview.py 纯函数模块 + ask 概览分派普通路径零位移 + 逐篇预算均分）；5 项新增测试资产与真重启/概览验收脚本设计；既有 r1~r9 章节、37+4 条路由契约与 447 项测试零改动 |
---

# 增量 r11：批次工作空间前端布局与交互重构技术设计（2026-12-03）

> 本篇承接同文件 spec.md「增量 r11：批次工作空间前端布局与交互重构需求规格」。文中「HP-xx / WS-xx / BS-xx / AP-xx / UF-xx / AT-xx / IQ-xx / V-R11-xx」指该增量需求条目；「第 7 章」指该增量 spec 的数据约束章节。
> 代码结论基于 2026-12-03 对下列文件的逐行核对：`static/index.html`（34 行）、`static/js/main.js`（328 行）、`static/js/store.js`（128 行）、`static/js/context.js`（14 行）、`static/js/api.js`（225 行）、`static/js/dom.js`（91 行）、`static/js/fmt.js`（184 行）、`static/js/views/batches.js`（163 行）、`static/js/views/agent.js`（257 行）、`static/js/views/overview.js`（297 行）、`static/js/views/upload.js`（243 行）、`static/js/views/qa.js`（370 行）、`static/js/views/card.js`（363 行）、`static/js/views/compare.js`（352 行）、`static/js/views/meta.js`（292 行）、`static/js/components/empty.js`（89 行）、`static/css/layout.css`（198 行）、`static/css/components.css`（636 行）、`web/handler.py`（731 行：api_batches_list 241~243、api_agent 553~599、路由注册 640~712）、`app/batch_service.py`（100 行）、`app/repo.py`（690 行：save_batch 48~49、list_batches 52~67）、`app/ingest_service.py`（save_batch 调用点 74/116/159/266、recompute_status 调用点 115/158/265）、`app/tasks.py`（118 行）、`tests/test_translation_performance.py`（JS 静态断言先例 233~245）、`tests/agent_acceptance.py`（HTTP 验收先例 1~70）。
> **定位（纯前端重构 + 后端单点增量）**：只重构浏览器端页面结构（首页→工作空间→常驻面板三层）、状态归属（批次级隔离）与交互行为（统一任务登记/防重复/结果单源）；后端唯一调整为批次列表透出 `updated_at`（spec 3.2）；不新建第二套 Agent、不改 agent_service.py 与任何业务判定口径、不动 data/ 与素材、477 项测试为回归红线、本轮不做 Git 提交。

# 一、需求与存量功能关系分析

## 1.1 需求功能与存量功能对比

### 1.1.1 已实现功能

| 需求功能 | 存量功能 | 代码位置 | 匹配度 |
|---------|---------|---------|--------|
| 批次列表加载、空态与错误重试（HP-01/HP-03 数据面） | `load()`：GET /api/v1/batches → `renderList`；空态 `emptyState`、失败 `errorState({onRetry})` 就地重试 | static/js/views/batches.js:114-160 | 75% |
| 新建批次主题校验与创建（HP-02 校验部分） | `create()`：空主题/超 50 字就地提示不发请求；POST /api/v1/batches；成功 toast＋进入 | static/js/views/batches.js:55-92 | 75% |
| 删除批次危险操作二次确认（HP-04） | `removeBatch`：confirmDialog（danger）说明影响范围 → DELETE {confirm:true} → setBatch(null) | static/js/views/batches.js:94-112 | 100% |
| 恢复批次不存在时清除上下文（HP-05 异常 2 兜底） | `restoreBatch`：GET 详情失败 → setBatch(null)；`handleMissing`：E_NOT_FOUND → 回批次列表 | static/js/main.js:184-199；static/js/views/overview.js:44-48 | 75% |
| 请求封装与错误可理解文案（IQ-02） | `ERROR_TEXT` 中文码表 + `ApiError` + `describeError`（拒绝 [object Object] 的既有机制） | static/js/api.js:3-56 | 100% |
| 任务轮询器与退避（AT-04 轮询本体） | `pollTask`：{promise, cancel}，onUpdate 回调，completed/failed 终态 resolve，空闲 5 次后退避 3s | static/js/api.js:156-199 | 50% |
| 按钮走 Agent 统一编排入口＋直连回退（UF-01 底层同源） | `generateViaAgent`（POST /api/v1/agent，action/paper_ids/trigger_source:"button"）失败回退 `generateDirect`；card/compare 同构 | static/js/views/card.js:269-299；static/js/views/compare.js:264-290 | 100% |
| Agent 统一入口请求契约（AP-01 复用面） | `api_agent`：batch_id/text≤500/action/paper_ids/trigger_source 校验 → `dispatch_agent`；running+task_id 返回 202；trace 经 GET /api/v1/traces/{tid} 回查 | web/handler.py:553-599；static/js/views/agent.js:213-243 | 100% |
| 速读卡/对比表结果呈现组件（IQ-01/IQ-06 保留面） | `renderCard`（五栏目+双语+引用回查）、`renderTable`（四维度矩阵+口径备注+补译） | static/js/views/card.js:98-158；static/js/views/compare.js:77-149 | 100% |
| pref 白名单持久化机制（BS-04/BS-06 容量机制本体） | `PREF_KEYS` 白名单 + 1MB 上限 + `makeRoom` 驱逐 + JSON 损坏回退 fallback + `safeStorage` 降级 | static/js/store.js:1-86 | 75% |
| 健康轮询与状态栏（WS 环境信号） | 30s `startStatusPolling`＋visibilitychange 刷新；离线/容量/版本徽章 | static/js/main.js:303-310,296-300 | 100% |
| 视图 mount/cleanup 生命周期与防竞态（工作空间挂载载体） | `navigate`：navToken 令牌防过期挂载、cleanup 串行回收、stale 结果丢弃 | static/js/main.js:201-252 | 75% |
| 后端批次原子写入链（2.5 updated_at 维护点） | `repo.save_batch`（WRITER 串行原子写）；写入点集中 5 处（create 1 + ingest 4）；`format_version` 字段先例 | app/repo.py:48-49；app/batch_service.py:36；app/ingest_service.py:74,116,159,266 | 100% |
| 任务注册表与任务状态查询（AT-04 恢复数据源） | `TaskRegistry`（pending/running/completed/failed）；GET /api/v1/tasks/{tid} | app/tasks.py:12-64；web/handler.py:653 | 100% |

判定依据：批次 CRUD、错误处理、双路径生成、Agent 入口、结果渲染组件、后端写入链等**机制本体**已存在且本次零改动或原样复用（UF-01 底层同源、AP-01 复用不重建的直接依据）；「列表加载」「新建校验」「pref 机制」「生命周期」为 75%——机制在、呈现形态或键集合不满足 r11（缺卡片形态/updated_at、缺进入工作空间语义、缺路由与批次级键、缺两层路由）；「pollTask」50%——轮询器完备但无登记、无刷新恢复、结果写入随视图销毁而丢失（spec 第 1 章实测结论的代码级定位）。

### 1.1.2 需要扩展的功能

| 需求功能 | 存量功能 | 差异说明 | 扩展方向 |
|---------|---------|---------|---------|
| 首页卡片列表（HP-01） | `renderList`：`list-item` 行式列表（主题/状态/论文数/创建时间/ID+按钮） | 输出差异：需卡片式五项信息（新增最近使用时间 `updated_at`，未透出时以创建时间兜底并标注）、卡片整体可聚焦可回车打开；输入差异：无（同一列表接口） | batches.js 重写为卡片渲染（保留数据流与空/错态分支），主题+卡片栅格沿用 `.section-grid` 模式 |
| 两层路由与导航（HP-05/WS-01） | `navigate(view)` 单层字符串路由 + `restoreView`/`restoreBatch` 两段恢复 | 输入输出差异：路由状态从字符串变为 `{page, batchId, tab}` 三元组；恢复逻辑从「视图+批次」两键分立变为单 route 键；导航目标从 11 视图平铺变为 home/workspace/settings 三页 | main.js 改造为 route 状态机渲染；`bus` 键集扩展；旧字符串入参做兼容映射（见 2.2） |
| 旧 pref 键迁移（spec 5.5.1） | `pr.view`（视图字符串）+ `pr.currentBatch`（批次） | 语义差异：`pr.view` 的 11 视图枚举不复存在（agent 视图取消、overview/upload 合并）；需显式迁移而非静默丢弃 | `restoreRoute()` 迁移函数：pr.view+pr.currentBatch → 组装 pr.route（视图→页面/选项卡映射表），迁移后保留旧键不删除（回滚兼容，见 2.8） |
| 批次级状态隔离（BS-01~BS-07） | `appState` 全局单值 `batchId`（store.js:113-120）；草稿/勾选/聊天/查看对象均为视图内局部变量，切视图即销毁 | 存取差异：以 batch_id 为键独立寻址（禁全局单值改名，BS-03）；结构差异：需版本化封装、容量截断、损坏回退、批次删除清理 | 新增 `js/batch_state.js` 模块（版本化结构+存取接口+截断+清理），各视图经声明式绑定接入 |
| Agent 视图 → 常驻面板（AP-02/03/08） | `agent.js` 独立视图：mount 重建、结果区随视图销毁、无聊天持久化、无上下文显示 | 形态差异：常驻右侧、折叠/调宽/独立滚动/窄屏抽屉；数据差异：聊天记录按批次存取、面板上下文显示与注入；生命周期差异：切选项卡不销毁（仅切批次换上下文） | 新增 `components/agent_panel.js` 组件（复用 agent.js 的响应渲染函数），由 workspace 创建并持有 |
| 任务登记与防重复（UF-02/AT-01~06） | `pollTask` 闭包 + 视图内 `generateBtn.disabled` 单按钮防重复 | 归属差异：提交时闭包固定 batchId/paperIds，响应后不得取全局量（AT-01）；持久性差异：登记需随 BatchState 持久化、刷新后恢复轮询；查重差异：同批次同类型同论文集合在途时拒绝再次提交 | 新增 `js/task_registry.js`（四态登记+查重+恢复+批次清理），card/compare/agent 面板三处提交点接入 |
| 论文管理选项卡合并（WS-02） | `overview.js`（论文状态/轮询/重解析/移除）与 `upload.js`（选择/初筛/串行上传）两个独立视图，经 `bus.navigate` 互跳 | 结构差异：合为单一选项卡同屏呈现（上传区+论文状态列表）；行为差异：上传成功后不再跳视图而是原地刷新状态列表（行为等价口径：初筛/进度/重复提示不变） | 新建 `views/papers.js` 吸收两视图全部逻辑，删除 overview.js/upload.js 两文件（工作空间内无独立入口，避免死代码） |
| 视图参数化挂载（BS-03 真隔离载体） | 各视图 `mount(container)` 内 `bus.getBatchId()` 取全局值（qa.js:139、card.js:161、compare.js:152、meta.js 同构） | 取值差异：batchId 由工作空间显式注入（参数传递而非全局读取），是「读写路径均以 batch_id 寻址」的代码级前提 | mount 签名扩展为 `mount(container, ctx)`，ctx 含 batchId/batchState/回调；工作空间内四视图全部改造 |
| QA 草稿与勾选接批次级状态（BS-01） | qa.js textarea/checks 为内存态（qa.js:228-248），切选项卡/批次即丢 | 持久性差异：input/change 事件实时写入 BatchState.drafts/selections，重新挂载时恢复 | 声明式绑定 helper（`bindDraft`/`bindChecks`），qa/card/compare 三视图接入 |
| 面板上下文注入（AP-04/05） | agent.js 发送时仅传 batch_id+text（agent.js:222-226），无 paper_ids、无上下文显示 | 请求差异：面板提交时将当前论文范围作为结构化 `paper_ids` 固定传递（范围不可确定则省略，由 r9 澄清口径兜底）；显示差异：面板头部常显批次与范围 | 工作空间向面板 `setContext()` 发布信号（viewing/selections 快照）；面板发送时组装请求 |
| 「查看结果」入口（AP-07） | agent.js 任务完成后仅文案提示「可在速读卡/对比表页面查看结果」（agent.js:238） | 交互差异：文案→可点击控件，跳转本批次对应选项卡并定位查看对象 | 面板消息卡内嵌「查看结果」按钮 → workspace.switchTab + viewing 定位（card 恢复 select、compare 直读表） |
| 批次列表透出 updated_at（spec 3.2 唯一后端调整） | `list_batches` 输出固定五键（batch_id/topic/status/created_at/paper_count），batch.json 无更新时间字段 | 字段差异：批次写入点维护 `updated_at`，列表输出增量键；兼容差异：既有批次无该字段需 created_at 兜底 | `repo.save_batch` 内统一维护（写入点唯一化）+ `batch_service.list_batches` 透出（详见 2.5） |

### 1.1.3 需要新增的功能或接口

按模块分组（依赖关系指对本增量的依赖；所有前端新模块均为原生 ES Module、零构建零框架）：

**A. 路由与页面骨架层（改造 main.js / index.html，无新文件）**
1. route 状态机与渲染循环：`route = {page, batchId, tab}` 的解析（含旧 pref 显式迁移）、合法性校验（批次不存在回 home）、页面分发；旧字符串导航入参兼容映射。
2. 设置页路由：`page=settings` 下挂载运行设置/存储与备份/术语表三子页（三视图 mount 签名不变），返回来源层级记忆（内存 returnRoute，刷新后按 route.batchId 兜底）。

**B. 批次级状态模块（新增 `static/js/batch_state.js`）**
3. `BatchState` 版本化结构存取：读取校验（版本/结构）、合并写、损坏回退默认、聊天超限最旧优先截断、批次删除清理、孤儿键清理。
4. 视图声明式绑定 helper：草稿（textarea ↔ drafts 键）与勾选（checkbox 集合 ↔ selections 键）双向同步。
5. 面板聊天与查看对象 helper：`appendAgentMessage`/`setViewing`/`getViewing`（供面板与选项卡共用）。

**C. 任务登记模块（新增 `static/js/task_registry.js`，依赖 B）**
6. 四态登记（submitted/running/completed/failed，外加恢复失败的 lost 标注态）：提交即闭包固定归属；查重键（动作类型+排序后论文集合）；刷新恢复轮询（复用 `pollTask`，终态直接收编、任务不存在标注不可恢复）；批次切换/删除的状态连续与清理。

**D. Agent 常驻面板组件（新增 `static/js/components/agent_panel.js`，依赖 B/C）**
7. 面板组件：折叠/宽度调节（全局偏好持久化）、聊天区独立滚动、上下文头部（批次+论文范围）、消息渲染（复用 agent.js 既有渲染函数的迁移版本）、running 任务登记与轮询、「查看结果」入口跳转回调。
8. 窄屏抽屉形态：≤1024px 转遮罩抽屉，开合不丢聊天状态（DOM 保留，仅 CSS 切换）。

**E. 页面与视图层（新增 `views/home.js`、`views/workspace.js`、`views/papers.js`；改造 qa/card/compare/meta 四视图）**
9. `views/home.js`：批次卡片列表（HP-01 五项信息）、新建批次（HP-02 创建即进入工作空间）、删除（含批次级状态清理）、空态/错误态、全局设置入口。
10. `views/workspace.js`：工作空间容器——顶栏第一层（返回+主题+论文数/状态）、选项卡行（五选项卡 tablist）、主区域（按 BatchState.tab 挂载对应视图）、右侧面板创建与上下文发布、批次详情缺失兜底。
11. `views/papers.js`：论文管理选项卡（overview+upload 行为等价合并，上传区+状态列表同屏+2s 轮询+重解析/移除）。
12. qa/card/compare/meta 四视图参数化挂载与批次级状态接入（草稿/勾选/viewing 恢复；compare 恢复 viewing.table 直读既有表）。

**F. 样式层（改造 `layout.css`/`components.css`）**
13. 新 grid 骨架（topbar+app 容器、workspace 两行两列栅格、home 单列）；Agent 面板样式（列 flex、独立滚动、折叠态、拖宽把手）；≤1024px 抽屉与遮罩、375px 无横向溢出保证；卡片栅格与选项卡 tablist 样式（沿用设计语言变量）。

**G. 后端单点增量（改造 `app/repo.py`/`app/batch_service.py`，约 6 行 diff）**
14. `repo.save_batch` 写入时统一维护 `batch["updated_at"]`；`batch_service.list_batches` 输出增量键（旧数据 created_at 兜底）。

**H. 验证资产（新增 tests/ 与 tests_js/）**
15. Node 断言脚本（零依赖，node:test+assert）：batch_state/task_registry/路由迁移纯逻辑单元验证。
16. Python 静态检查（沿用 test_translation_performance.py 模式）：骨架/路由/白名单/关键 CSS 类/无凭据红线断言。
17. Python HTTP 双批次验收脚本（沿用 agent_acceptance.py 模式）：自动化覆盖 V-R11 子集；人工浏览器操作清单与截图规范覆盖其余项。

依赖关系：E 依赖 A（路由）与 B/C/D（状态与组件）；D 依赖 B/C；C 依赖 B；B 依赖 store.js pref 扩展（动态键前缀注册）；G 独立（可先行合入）；H 依赖 A~G 完整落地。

## 1.2 存量功能详细分析

### 1.2.1 导航与视图生命周期（main.js）

- **接口契约**：`navigate(view)` 接受 11 视图枚举字符串；挂载前串行执行上一视图 cleanup（异常吞掉并 console.error）；`navToken` 自增令牌保证过期挂载结果（含其 cleanup）被丢弃；挂载后取容器内首个 h1 更新 document.title。`bootstrap()` 顺序：refreshStatus(silent) → restoreBatch → navigate(currentView)。
- **业务规则**：`restoreView` 只接受 `PERSISTED_VIEWS` 白名单内的 pr.view 值（batches 不持久化，其他 8 视图持久化）；`restoreBatch` 用 GET /api/v1/batches/{bid} 探测批次存续，失败则 setBatch(null) 并强制 currentView="batches"（HP-05 异常 2 的既有兜底雏形，落点是旧批次列表视图）。
- **约束**：`booting` 单飞标志防重入；`setBatch` 同步写 pr.currentBatch 或删除该键；视图挂载为「整容器 replaceChildren」模式——每个视图自建 DOM，无跨视图 DOM 保留（这是 Agent 聊天必须移入常驻组件的根因）。
- **扩展点**：`configureBindings` 向 bus 注入 4 个函数（navigate/refreshStatus/setBatch/getBatchId）——bus 键集是受控白名单（context.js:8-13 逐键赋值），新增导航能力需同步扩展该键集。

### 1.2.2 pref 持久化机制（store.js）

- **接口契约**：`pref.get/set/remove` 三方法；存储值统一封装为 `{v: value}` JSON（注意：这是**传输封装**，非结构版本号——BS-04 要求的结构版本是 BatchState 内部的 `v` 字段，二者不同层）；`safeStorage` 探测 localStorage 可用性，不可用则全接口降级为内存外的空实现（get 返回 fallback、set 返回 false——BS「存储不可用降级内存态」需在 BatchState 层另做内存缓存兜底）。
- **业务规则**：`PREF_KEYS` 五键白名单硬校验（未登记键读写直接拒绝——红线 7.3.1「未登记键不得读写」的执行点）；1MB 总预算；`makeRoom` 超限时按白名单序**整键删除**腾空间；单键超过总限时拒写。
- **约束**：键集合为编译期常量数组——批次级动态键（`pr.bs.{batchId}`）需要前缀匹配扩展，且 `makeRoom` 的「删整键」策略对批次键语义不当（应删最旧批次键而非按序删），需为批次键独立设计驱逐。
- **扩展点**：`createStore` 的 set/subscribe 是 r11 各模块的既有状态原语；appState 仍承载 connected/health 等全局环境态（保留），batchId 字段语义由 route 接管（详见 2.2.1 变更策略）。

### 1.2.3 视图挂载契约与批次取值（views/*.js）

- **接口契约**：统一 `mount(container) → cleanup|null`；各视图挂载时 `bus.getBatchId()` 取全局值（qa.js:139、card.js:161、compare.js:152、meta.js、agent.js:177、overview.js:13、upload.js:32 共 7 处）；无批次时渲染 `emptyState({onAction: () => bus.navigate("batches")})`。
- **业务规则**：qa 每次挂载生成新 `sessionId = "s_"+Date.now()`（qa.js:227）；草稿/勾选/卡片查看选择（select.value）/对比勾选均为闭包局部变量；上传成功后 `bus.navigate("overview")`（upload.js:210）——工作空间合并后此跳转语义改为原地刷新。
- **约束**：视图间无共享状态通道（除 appState/bus/pref）；`E_NOT_FOUND` 时 overview 的 handleMissing 会 setBatch(null)+navigate("batches")——工作空间化后该兜底改为 goHome 并清理 route。
- **对 r11 的意义**：7 处全局取值点即 BS-03「真隔离」的改造清单——全部替换为 ctx 参数注入后，「跨批次共享的可变状态槽」在代码上不再存在。

### 1.2.4 任务轮询器（api.js pollTask）

- **接口契约**：`pollTask(taskId, {baseDelay, slowDelay, signal, onUpdate})` → `{promise, cancel}`；promise 仅在 completed/failed 终态 resolve，异常 reject；onUpdate 每轮收到任务快照。
- **业务规则**：轮询间隔 1s，进度快照连续 5 轮无变化退避 3s（沿用即满足 AP 面板常驻不引入额外周期请求的口径——任务轮询是事件驱动的，非面板常驻引入）。
- **约束（r11 的核心差距）**：轮询生命周期绑定在调用方闭包内——视图销毁（replaceChildren）后 onUpdate 仍会执行但写入脱离文档的 DOM 引用；无 task_id 层面的登记，刷新后无从得知在途任务（AT-04 差距的精确定位）；返回的 promise 在视图销毁后无人 await（结果静默丢失）。
- **扩展点**：`signal` 已支持外部 AbortSignal——task_registry 的恢复轮询可注入取消信号，切换批次时取消轮询定时器但保留登记（AT-03「切换不取消」指不取消**任务本体**，前端轮询句柄可随批次离开而挂起、返回时重建——登记是唯一事实源）。

### 1.2.5 双路径生成与 Agent 入口（card/compare + web/handler api_agent）

- **接口契约**：`POST /api/v1/agent` 请求体 `{batch_id, text, action?, paper_ids?, force_regenerate?, trigger_source?, filters?, environment?}`；校验 batch_id 必填、text ≤500、action 枚举、paper_ids 数组且逐项 check_paper_id、trigger_source 枚举；响应 running+task_id 时 HTTP 202。
- **业务规则**：card.js `generateViaAgent`（action:"speed_read"）与 compare.js（action:"comparison"）失败回退直连 POST /papers/{pid}/card 与 POST /comparisons——两路径后端同源（UF-01 已成立），r11 只需把「按钮 disabled」升级为「登记查重」。
- **约束**：agent 响应渲染依赖 `route/status/trace_id/rejection/clarification/result/task_id` 字段族（agent.js:122-174）——面板迁移时这些渲染函数原样复用；`GET /api/v1/traces/{tid}` 回读用于任务完成后取最终结果（agent.js:229-243）。
- **对 r11 的意义**：面板上下文注入的落点就是既有 `paper_ids` 字段（handler.py:571-576 已校验数组合法性）——AP-05「结构化信号随请求固定传递」零后端改动。

### 1.2.6 后端批次写入链（repo/ingest/batch_service）

- **接口契约**：`repo.save_batch(batch)` 经 WRITER 串行队列原子写 batch.json；`repo.list_batches` 扫描 data/batches/b_*/batch.json 按 created_at 倒序；`recompute_status` 由 ingest 在状态翻转后调用。
- **业务规则**：batch.json 写入点共 5 处——create_batch（batch_service.py:36）、论文登记（ingest_service.py:74）、解析失败（:116）、解析完成（:159）、论文移除（:266）；卡片/表格生成写 cards/tables 目录**不触碰 batch.json**（updated_at 语义边界据此界定，见 2.5）。
- **约束**：WRITER 单写者串行——在 save_batch 内维护 updated_at 无并发竞争；`format_version:1` 字段先例表明持久化结构演进采用「加键不升版」的兼容策略（updated_at 同口径）。
- **对 r11 的意义**：写入点唯一化到 repo.save_batch 一处即可覆盖全部 5 个调用点，为最小 diff（2.5 的设计依据）。

### 1.2.7 布局与样式系统（layout.css/components.css）

- **接口契约**：body 为 `grid: 56px 1fr / 224px 1fr`（topbar 跨列 + sidebar + main）；`.main { overflow:auto; min-width:0 }`（防横向溢出的既有保证）；≤1024px 时 sidebar 折为顶部横滚导航行。
- **业务规则**：视觉语言由 CSS 变量（--surface/--line/--accent/--radius 等）+ 组件类（panel/list-item/badge/chip/btn 族）构成；卡片式容器 `.panel`、栅格 `.section-grid`（auto-fit minmax 280px）已存在——首页卡片栅格可直接复用。
- **约束**：`minmax(0,1fr)` 是防溢出的关键既有模式，新 workspace 栅格必须沿用；双语布局 ≤1279px 堆叠规则（IQ-06）在 components.css 内，面板化后不受影响（面板是主区域的兄弟列，主区域内部布局不变）。
- **对 r11 的意义**：新布局是「grid 列骨架替换 + 面板新组件类」而非样式体系重写——IQ-05 视觉延续的结构性保证。
# 二、增量设计方案（r11）

## 2.1 实现模型

### 2.1.1 上下文视图

r11 不新增任何后端接口，前端与后端的交互面完全沿用既有 44 条路由（除 batches 列表增量字段）。变化在于调用方的组织方式：从「11 视图各自发起」收敛为「home / workspace 两个页面 + 常驻面板发起」。

```plantuml
@startuml
actor "用户" as U
package "浏览器（原生 ES Module，零构建）" {
  [首页 home.js] as H
  [工作空间 workspace.js\n+ 五选项卡视图] as W
  [Agent 常驻面板\nagent_panel.js] as P
  [batch_state.js\n（localStorage）] as BS
}
package "本地服务（Python 标准库，r11 零新增路由）" {
  [GET /api/v1/batches\n（增量 updated_at）] as RB
  [批次/论文/卡片/表格/元数据\n40 条业务路由] as SVC
  [POST /api/v1/agent\n（r9 统一入口，零改动）] as AG
  [GET /api/v1/tasks/{tid}] as TK
  [GET /api/v1/health] as HE
  [GET /api/v1/traces/{tid}] as TR
}
U --> H : 打开首页
H --> RB : 列表（进入时+重试）
U --> W : 点击卡片/新建
W --> SVC : 选项卡内容读写（挂载/操作时）
W --> BS : 本地同步读写（<10ms 量级）
U --> P : 面板输入
P --> AG : 提交（batch_id 固定+paper_ids 信号）
P --> TK : 在途任务轮询（1s/3s 退避）
P --> TR : 任务完成后回读结果
main.js --> HE : 30s 健康轮询（沿用）
@enduml
```

调用频率说明：健康轮询 30s（既有 main.js:303-310，不变）；批次列表仅在进入首页或重试时请求（不新增周期轮询）；选项卡内容请求随挂载与用户操作发生（与重构前同构，spec 5.5.2 兼容口径）；任务轮询沿既有 1s→3s 退避；面板常驻**不引入任何新增周期请求**（spec 5.1.2 红线）。

### 2.1.2 服务/组件总体架构

前端模块划分与依赖（新增模块加粗标注；既有模块保持原文件名）：

```plantuml
@startuml
package "路由层" {
  [**main.js 改造**\nroute 状态机+迁移\n+设置页分发] as MAIN
}
package "页面层" {
  [**views/home.js**] as HOME
  [**views/workspace.js**\n容器+选项卡+面板宿主] as WS
  [**views/papers.js**\n（overview+upload 合并）] as PAPERS
  [views/qa.js 等四视图\n（参数化改造）] as TABVIEWS
  [views/storage.js\nsettings.js lexicon.js\n（零改动挂载）] as SETVIEWS
}
package "组件层" {
  [**components/agent_panel.js**\n常驻面板] as PANEL
  [components/ 既有\nempty/confirm/toast\ncitation/bilingual] as COM
}
package "状态层" {
  [**batch_state.js**\n版本化批次状态] as BSTATE
  [**task_registry.js**\n四态任务登记] as TREG
  [store.js 扩展\npref 动态键] as STORE
  [context.js 扩展\nbus 键集] as BUS
}
package "基础设施（零改动）" {
  [api.js\n请求+pollTask] as API
  [dom.js el 工具] as DOM
  [fmt.js] as FMT
}
MAIN --> HOME : page=home
MAIN --> WS : page=workspace
MAIN --> SETVIEWS : page=settings
WS --> PAPERS : tab=papers
WS --> TABVIEWS : tab=qa/card/…
WS o-- PANEL : 创建并持有
WS --> BSTATE : 读写
WS --> TREG : 恢复轮询
PANEL --> BSTATE : 聊天存取
PANEL --> TREG : 登记/查重
PANEL --> BUS : 查看结果跳转
TREG --> BSTATE : 登记落 BatchState.tasks
BSTATE --> STORE : pref 持久化
TABVIEWS --> BSTATE : 草稿/勾选/viewing
HOME --> STORE : 迁移读取
HOME --> API : 列表/新建/删除
PANEL --> API : /api/v1/agent
TREG --> API : pollTask
TABVIEWS --> API : 业务读写
COM <-- PANEL : 渲染复用
@enduml
```

**模块职责与关键决策**：

1. **main.js（改造，保持入口地位）**：持有 route 状态机（单点可调的路由层级定义，spec 5.4.2）；负责旧 pref 迁移、页面分发、全局错误处理与健康轮询（全部沿用既有函数，仅分发目标改变）。
2. **views/workspace.js（新增，核心枢纽）**：工作空间容器——顶栏两层、选项卡 tablist、主区域挂载、Agent 面板宿主、批次级状态读写入口、批次缺失兜底（E_NOT_FOUND → goHome）。选项卡清单、选项卡→视图映射、选项卡标签三个常量集中定义于本文件头部（单点可调）。
3. **batch_state.js（新增）**：BatchState 结构的唯一读写入口（读写路径均以 batchId 寻址——BS-03 代码级落点）；含内存缓存层（localStorage 不可用时降级会话内存，1.2.2 约束的补齐）。
4. **task_registry.js（新增）**：任务登记的事实源（BatchState.tasks 的操作封装）+ 恢复轮询编排；提交方（papers 无此需求、card/compare/面板三处）只登记不直接管理轮询生命周期。
5. **agent_panel.js（新增）**：常驻组件，DOM 生命周期独立于主区域（workspace 持有其容器，选项卡切换时**不销毁**——AP-08 的结构性保证）；内部复用 agent.js 迁移过来的响应渲染函数（renderAgentResponse 等 5 个函数整体迁移，行为零改动）。
6. **views/papers.js（新增）**：合并 overview.js 与 upload.js 全部行为（上传区在上、论文状态列表在下，同屏滚动）；原两文件删除（工作空间与首页均无入口，保留即死代码；行为等价性由回归脚本断言，见 2.6）。
7. **删除清单**：`views/overview.js`、`views/upload.js`、`views/agent.js`（视图形态取消，逻辑分别迁入 papers.js 与 agent_panel.js）；`views/batches.js` 重写为 home.js（原文件删除）。
8. **零改动模块**：api.js（pollTask 原样）、dom.js、fmt.js、components/ 全部、storage.js/settings.js/lexicon.js（mount 签名不变，由设置页分发挂载）。

### 2.1.3 实现设计文档

#### A. 路由状态机（两层路由）

route 对象为唯一导航事实源：`{page: "home"|"workspace"|"settings", batchId: string|null, tab: string|null}`。

```plantuml
@startuml
[*] --> 启动恢复
启动恢复 : 读取 pr.route（迁移旧键）
启动恢复 : route 合法性校验
state "校验 route" as V {
  state "page=workspace" as VW
  state "其他" as VO
}
VW --> 探测批次 : GET /batches/{batchId}
探测批次 --> 页面渲染(Home) : 批次不存在\n（清 route.batchId，HP-05）
探测批次 --> 页面渲染(Workspace) : 批次存在
VO --> 页面渲染 : 直接渲染
页面渲染(Workspace) --> 选项卡挂载 : BatchState.tab 恢复
页面渲染(Home) --> 页面渲染(Workspace) : 打开卡片/新建成功
页面渲染(Workspace) --> 页面渲染(Home) : 返回按钮
页面渲染(Workspace) --> 选项卡挂载 : switchTab（写 BatchState.tab）
页面渲染(*) --> 页面渲染(Settings) : 设置入口\n（记忆 returnRoute）
页面渲染(Settings) --> 页面渲染(*) : 返回\n（按 returnRoute 恢复）
[*] --> 页面渲染(Home) : 无 pr.route 或迁移失败
@enduml
```

**规则**：① page=workspace 时 batchId 必填，tab 缺省取 BatchState.tab 再缺省 "papers"；② route 变更即时写 `pr.route`（pref 白名单新增键）；③ 旧 `pr.view` 迁移映射：overview→{workspace,papers}、upload→{workspace,papers}、agent→{workspace,qa}（面板常驻后 agent 视图语义并入工作空间，落在 qa 选项卡以便面板可见）、qa/card/compare/meta→{workspace,对应 tab}、batches→{home}、storage/settings/lexicon→{settings}；迁移成功后 pr.route 生效、旧键保留不删（回滚兼容，2.8）；④ settings 页 returnRoute 存内存（刷新后 route 恢复优先走 pr.route 的 workspace/home，设置页本身不持久化——刷新自 settings 落回 route 指向页，符合 HP-05 语义）。

#### B. BatchState 存取流程（版本化+损坏回退+截断）

```plantuml
@startuml
participant "视图/面板" as V
participant "batch_state.js" as B
participant "store.js\n(pref 动态键)" as S
database "localStorage\npr.bs.{batchId}" as LS
V -> B : get(batchId)
B -> LS : 读取原始 JSON
alt 解析失败/版本高于支持/结构校验失败
  B -> B : console.warn 诊断
  B --> V : 默认结构（tab:"papers"，空集）
  B -> LS : 回写默认（修复损坏条目）
else 正常
  B --> V : 校验后的结构
end
V -> B : patch(batchId, {drafts:{qa:"…"}})
B -> B : 内存缓存合并 + 字段级校验\n（tab 枚举/selections 过滤真实 paper_id）
B -> LS : 序列化写入
note right : 写失败（QuotaExceeded）\n→ 截断：先删孤儿批次键\n→ 再最旧优先截断 agent 聊天\n→ 重试一次
B --> V : true/false
@enduml
```

**容量策略**（BS-06）：批次键 `pr.bs.{batchId}` 独立计账，总预算在 pref 1MB 内划出批次份额（256KB）；驱逐顺序：① 批次已不存在（读批次列表时对账，孤儿键直接删）→ ② 最旧批次整键删（保留当前 route.batchId）→ ③ 当前键内 agent 聊天最旧优先按条删（保持数组可解析，不整键丢弃）。`makeRoom` 的既有「按白名单序删整键」不适用于批次键，故批次键走独立驱逐分支（1.2.2 约束的针对性设计）。

#### C. 任务登记四态状态机（AT-01~06）

```plantuml
@startuml
[*] --> submitted : 提交成功（闭包捕获\nbatchId+action+paperIds）
submitted --> running : 首次 onUpdate\n（进度推进）
running --> completed : 任务终态 completed
running --> failed : 任务终态 failed\n或论文移除/版本变化\n（AT-05 失效收尾）
submitted --> failed : 轮询异常\n（登记失败原因）
completed --> [*]
failed --> [*]
state "lost（恢复失败标注）" as LOST
[*] --> LOST : 刷新后恢复轮询\nGET /tasks/{tid} 404\n（服务重启任务丢失）
LOST --> [*] : 用户重新发起
note right of submitted
  查重闸门：同批次+同 action
  +同论文集合（排序比对）
  存在 submitted/running 条目
  → 拒绝重复提交（UF-02）
end note
@enduml
```

**归属固定（AT-01）**：提交函数在 post() 调用**前**将 batchId/paperIds 固化为局部常量；登记写入、轮询 onUpdate、终态结果处理全部使用该闭包值，任何路径不读 route/appState（代码评审断言项，2.6）。
**结果呈现归属（AT-06）**：终态回调检查「闭包 batchId === 当前 route.batchId」：相同→更新对应选项卡+提示；不同→仅更新登记状态（BatchState 无需通知界面）+ 轻提示 toast（「批次 X 的任务已完成」），不抢占当前界面。
**刷新恢复（AT-04）**：workspace 挂载时读取本批次 BatchState.tasks，对 submitted/running 条目重建 pollTask；首轮 GET 已终态→直接收编不再轮询（异常场景 1）；404/E_NOT_FOUND→标 lost＋提示重新发起（异常场景 2）。
**批次删除清理（BS-06）**：home.js 删除成功后调 `batchState.dispose(batchId)`（整键删除，含 tasks/agent 聊天）。

#### D. Agent 面板生命周期（AP-02/03/08）

面板 DOM 由 workspace 创建一次、工作空间存续期间**永不重建**（选项卡切换时仅主区域 replaceChildren，面板容器不在主区域内）。批次切换 = workspace 整体重建 = 面板重建（此时加载目标批次聊天记录，AP-08 切批次语义）。折叠/宽度经 CSS class + 内联宽度变量控制，折叠仅隐藏聊天区（DOM 保留，展开即恢复——AP-02 验收的结构性保证）；窄屏抽屉为同一 DOM 的媒体查询形态切换（display 与定位变化，DOM 不销毁——AP-03 聊天连续保证）。

面板上下文信号（AP-04/05）：workspace 在每次 switchTab、主区域视图上报 viewing 变化时调 `panel.setContext({batchId, tab, viewing, selections})`——面板头部即时显示，发送请求时将该快照的论文范围组装为 `paper_ids`（viewing 单篇→[该篇]；qa/compare 勾选→勾选集合；范围不可确定→省略字段走 r9 澄清）。快照仅用于意图消解与请求组装（AP-06 非授权：破坏性操作仍由 r9 AR-30 在服务端拒答，前端不据此放行任何删除）。

## 2.2 接口设计
### 2.2.1 总体设计

**接口分类**：r11 的「接口」均为前端 ES Module 导出契约（无网络接口新增，除 updated_at 增量键）。分四类：①路由导航接口（main.js + bus）；②状态接口（batch_state.js / task_registry.js）；③组件接口（agent_panel.js）；④视图挂载接口（mount 签名扩展）。

**类型安全约束**：全部新模块使用 JSDoc 注释标注参数与返回类型；route/TaskEntry/AgentMessage/BatchState 定义为形状固定的普通对象工厂函数（`createRoute/createTaskEntry` 等构造时即固化字段集，禁止自由扩展字段——配合白名单与结构校验形成双保险）；不引入 TypeScript 或构建步骤（零构建红线）。

**接口变更策略**：`bus` 保留既有 4 键语义不变（navigate 字符串入参做兼容映射，供存量 storage/settings/lexicon/statusbar 调用点平滑过渡——renderStatus 的 onClick: navigate("settings") 等经映射直达新设置页）；新增 5 个 bus 键由 configureBindings 白名单受控注入。视图 mount 第二参数为可选对象（ctx），未传时工作空间外挂载不受影响（实际 r11 后仅设置三视图在工作空间外挂载，其余全部传 ctx）。

**稳定性等级**：batch_state/task_registry/agent_panel 为「稳定」（后续增量的状态基座）；bus 新键为「稳定」；route 迁移函数为「内部」（不跨模块导出）。

### 2.2.2 接口清单

**分组一：路由导航（main.js 模块内 + bus 扩展）**

```js
// route 对象（工厂与守卫，main.js 导出供测试）
createRoute(page, batchId, tab)          // -> {page:"home"|"workspace"|"settings", batchId: string|null, tab: string|null}
normalizeRoute(candidate)                // -> 合法 route（非法字段回默认；page=workspace 时 batchId 必填）
migrateLegacyPrefs()                     // -> route|null（读取 pr.view+pr.currentBatch 组装 pr.route；无旧键返回 null）
navigate(target)                         // 入参：route 对象 | 旧视图字符串（兼容映射）——bus 兼容层
goHome() / openBatch(batchId, tab?) / switchTab(tab) / openSettings(sub?)
bus 新增键：getRoute() / goHome() / openBatch(batchId, tab?) / switchTab(tab) / openSettings(sub?)
```

前置条件：openBatch 前批次应已存在（首页已校验）；switchTab 仅在 workspace 上下文有效。后置条件：navigate 后 pr.route 已更新、主容器已按新 route 渲染、BatchState.tab 已随 switchTab 写入。异常映射：批次探测 E_NOT_FOUND → 自动回 home + toast 说明（不抛给调用方）。

**分组二：批次级状态（js/batch_state.js）**

```js
getBatchState(batchId)                   // -> BatchState（读取+校验+损坏回退默认；含内存缓存）
updateBatchState(batchId, patch)         // -> boolean（浅合并写 + 字段级校验 + 持久化 + 截断降级）
disposeBatchState(batchId)               // 批次删除清理（内存缓存+localStorage 键整删）
pruneBatchStates(liveBatchIds)           // 孤儿键清理（首页加载后对账）
// 声明式绑定 helper（视图挂载时调用，返回解绑函数）
bindDraft(batchId, key, textareaEl)      // drafts[key] <-> input 事件实时写 / 挂载恢复
bindChecks(batchId, key, boxEls, validIds) // selections[key] <-> change 事件 / 挂载恢复（过滤真实 paper_id）
// 面板与查看对象 helper
appendAgentMessage(batchId, message)     // 聊天追加（超限最旧优先截断）
getAgentMessages(batchId)                // -> AgentMessage[]
setViewing(batchId, {card?, table?})     // 查看对象写入（对象失效时置空）
getViewing(batchId)
```

前置条件：batchId 非空字符串。后置条件：update 成功后 localStorage `pr.bs.{batchId}` 与内存缓存一致；失败（Quota）时截断后重试一次，仍失败仅更新内存缓存（会话内有效，spec BS 异常 1 降级口径）。异常映射：解析/版本错误不抛出（回退默认 + console.warn 诊断，BS-04 口径）。

**分组三：任务登记（js/task_registry.js，依赖分组二）**

```js
registerTask({batchId, taskId, action, paperIds, submittedAt})
   // -> TaskEntry（写入 BatchState.tasks；上限 32 条，超出移除最旧终态条目）
hasActiveTask(batchId, action, paperIds) // -> boolean（查重：action+排序后 paperIds 相同且状态为 submitted/running）
updateTaskEntry(batchId, taskId, patch)  // 状态推进（running/completed/failed/lost + 结果引用/失败原因）
resumeBatchTasks(batchId, hooks)         // -> cancel()（对登记中 submitted/running 条目重建 pollTask；
                                         //   hooks: {onUpdate(batchId, entry), onTerminal(entry)}）
listBatchTasks(batchId)                  // -> TaskEntry[]（登记列表只读视图）
```

前置条件：registerTask 前调用方应已通过 hasActiveTask 查重（查重在先，UF-02）。后置条件：resume 首轮 GET 命中终态即收编（不再轮询）；任务 404 标 lost。异常映射：恢复轮询网络错误沿用 pollTask reject → 登记标 failed（原因「轮询中断」），不无限重试（pollTask 自身无重试，reject 即停——异常场景 2 无限轮询防线）。

**分组四：Agent 常驻面板（components/agent_panel.js）**

```js
createAgentPanel({ onNavigateTab })      // -> panel 实例
panel.mount(containerEl)                 // 一次性挂载（workspace 创建时）
panel.setContext({batchId, topic, tab, paperScope})  // 上下文信号更新（头部即时显示）
panel.appendMessage(message) / panel.getDraft() / panel.setDraft(text)
panel.setVisible(collapsed)              // 折叠态切换（pr.agentPanel 偏好持久化）
```

内部行为（不导出）：发送 = 组装 `{batch_id: 闭包批次, text: 输入, paper_ids?: 上下文范围, trigger_source: "natural_language"}` → POST /api/v1/agent；running 响应 → registerTask + 轮询 → GET /api/v1/traces/{tid} 回读渲染（迁移自 agent.js:213-243 行为）；rejected/clarification 分支渲染原样迁移（AP-05 不猜测由 r9 服务端口径保证）；「查看结果」按钮 → `onNavigateTab("card"|"compare")` 回调（workspace 注入，跳转本批次选项卡）。

**分组五：视图挂载（mount 签名扩展）**

```js
// 工作空间内视图（papers/qa/card/compare/meta）
mount(container, ctx) -> cleanup|null    // ctx = {batchId, workspace: {switchTab, reportViewing, reportSelections}}
// 首页与设置页
mount(container)                         // home.js（自含创建/删除/导航）；storage/settings/lexicon 零改动
```

ctx.workspace.reportViewing/reportSelections 是主区域向面板发布上下文信号的通道（2.1.3 D 的落点）——工作空间转发给 panel.setContext。

**分组六：后端契约变更（唯一网络接口增量）**

`GET /api/v1/batches` 响应 `items[]` 每项**新增** `updated_at`（ISO-8601 字符串；旧批次无字段时值为 created_at 兜底）。纯新增键：旧前端忽略未知键（JS 自然行为）、既有契约测试若做子集断言不受影响（精确键集断言的处理见 2.8 风险表）。其余 43 条路由契约零变更。

## 2.3 数据模型

### 2.3.1 设计目标

支持的业务场景：双批次并行使用时的草稿/勾选/聊天/任务/查看对象隔离恢复（V-R11-3/4/5/10）；页面刷新后的路由与状态恢复；Agent 任务刷新后继续轮询。性能目标：单次读写 <10ms 量级（localStorage 同步 + 小对象序列化，spec 5.1.1——256KB 上限下单键 JSON.stringify 在现代浏览器 <5ms）。兼容策略：全部新增键走 pref 白名单扩展；旧键语义延续或显式迁移；不触碰后端工作区数据目录（spec 边界 10「前端状态不进备份」）。

### 2.3.2 模型实现

**BatchState 结构（每批次一份，键 `pr.bs.{batchId}`）**：

```plantuml
@startuml
class BatchState {
  +v : int = 1
  +tab : Tab = "papers"
  +selections : {qa: String[], compare: String[]}
  +drafts : {qa: String, agent: String}
  +viewing : {card: String|null, table: String|null}
  +agent : AgentMessage[]
  +tasks : TaskEntry[]
}
class AgentMessage {
  +role : "user"|"assistant"
  +text : String
  +route : String
  +traceId : String|null
  +status : "sent"|"done"|"failed"|"running"
  +ts : String
  +resultTab : String|null
}
class TaskEntry {
  +taskId : String
  +action : "card"|"compare"
  +paperIds : String[]
  +submittedAt : String
  +status : "submitted"|"running"|"completed"|"failed"|"lost"
  +resultRef : String|null
  +failureNote : String|null
}
BatchState "1" *-- "0..200" AgentMessage : agent（超限最旧优先截断）
BatchState "1" *-- "0..32" TaskEntry : tasks（终态最旧优先淘汰）
@enduml
```

**字段约束**（spec 第 7 章逐项落点）：`v` 正整数，读取时高于当前支持版本 → 回退默认（BS-04）；`tab` 限五枚举；`selections` 值必须为该批次真实 paper_id（bindChecks 的 validIds 过滤，写入时与挂载时双重校验）；`drafts` 沿用输入上限（qa ≤500 字、agent ≤500 字，写入时截断到上限）；`viewing` 对象失效置空（选项卡挂载时探测，失效调 setViewing 清空）；`agent` 条数上限 200 且受批次字符预算约束（AP 聊天红线：仅存消息文本+trace_id 引用，不存业务结果实体——结果经后端接口回读，spec 7.3.3）；`tasks` 每条字段即 AT-02 登记五元组+结果引用。

**红线实现**：凭据审计＝静态测试扫描新增 JS 源码不出现 api_key/token/authorization/password 键名（2.6.1 Python 检查项）；白名单＝store.js 的 `isAllowedKey` 扩展支持 `pr.bs.` 前缀 + `pr.route`/`pr.agentPanel` 两静态键。

**localStorage 键设计总表**：

| 键 | 类型 | 归属 | 写入时机 | 容量策略 |
| --- | --- | --- | --- | --- |
| pr.route | {v: {page, batchId, tab}} | 全局 | 每次 navigate | 单键 <1KB |
| pr.currentBatch | {v: batchId} | 全局（语义延续） | openBatch/清除 | 沿用既有 |
| pr.agentPanel | {v: {collapsed, width}} | 全局偏好 | 折叠/拖宽 | 单键 <100B；width 夹取 [280, 560]px |
| pr.bs.{batchId} | {v: BatchState} | 批次级 | 每次 update/append | 独立预算 256KB；驱逐见 2.1.3 B |
| pr.sort / pr.expanded / pr.lastUploadHint | 既有 | 全局 | 沿用 | 沿用 |

**迁移设计（pr.view → pr.route）**：`migrateLegacyPrefs()` 在启动时执行一次：读 pr.route（命中且合法→直接使用）；未命中→读 pr.view+pr.currentBatch 按 2.1.3 A 映射表组装 route → 写 pr.route → **不删除** pr.view/pr.currentBatch（旧版前端回滚后仍可读旧偏好，2.8 回滚依据；新代码此后不再读写 pr.view）。映射不到的视图值（未来枚举漂移）→ 落 {home}。
## 2.4 前端布局与 CSS 设计

### 2.4.1 新骨架结构（index.html + layout.css）

**index.html 骨架变更**（topbar 保留、sidebar 删除）：

```
body
├── header.topbar（保留：brand + status-area + 新增「设置」入口按钮）
├── div#app（路由渲染容器，替代原 #main；class 随 page 切换：app-home / app-workspace / app-settings）
├── div#toast-root（保留）
└── div#modal-root（保留）
```

**布局栅格**（沿用既有 grid 手法与 CSS 变量体系，IQ-05）：

```
body            { display:grid; grid-template-rows:56px minmax(0,1fr); grid-template-columns:100%; }
#app            { overflow:auto; min-width:0 }        // home/settings：单列文档流

.app-workspace  { display:grid; grid-template-rows:auto auto minmax(0,1fr);
                  grid-template-columns:minmax(0,1fr) var(--agent-w,340px);
                  overflow:hidden; min-width:0 }        // 两行两列：顶栏跨列/选项卡跨列/主区+面板
.ws-topbar      { grid-column:1/-1 }                   // 第一层：返回 + 批次主题 + 论文数/状态徽章
.ws-tabs        { grid-column:1/-1; overflow-x:auto }  // 第二层：五选项卡 tablist（窄屏横滚）
.ws-main        { grid-column:1; overflow:auto; padding:var(--sp-5); min-width:0 }
.agent-panel    { grid-column:2; display:flex; flex-direction:column; overflow:hidden;
                  border-left:1px solid var(--line); background:var(--surface) }
.agent-log      { flex:1; overflow-y:auto }            // 聊天区独立滚动（AP-02 与主区滚动解耦）
```

**折叠与调宽**：折叠 = 根元素加 `.is-collapsed`（`grid-template-columns: minmax(0,1fr) 0` + 面板 `display:none`）+ 主区右侧浮出「展开助手」把手按钮；调宽 = 把手 `pointerdown/move` 拖拽，实时写根元素 `--agent-w`（内联样式变量），`pointerup` 时 `pref.set("pr.agentPanel", {width})`（夹取 [280,560]px）。宽度以 **grid 列宽**参与布局而非 overlay——主区域始终 `minmax(0,1fr)` 自适应收窄，核心控件不被遮挡（WS-04 的结构性保证，非 z-index 补丁）。

**首页卡片栅格**：复用既有 `.section-grid`（auto-fit minmax 280px）承载批次卡片；卡片 = `.panel` 变体 `.batch-card`（圆角/阴影/悬停边框过渡沿用既有组件语言，偏好 6 的渐变仅沿用 brand-mark 既有用法，不新引入装饰）。

### 2.4.2 响应式断点（≤1024px 抽屉与窄屏防溢出）

```
@media (max-width:1024px) {
  .app-workspace { grid-template-columns:100%; grid-template-rows:auto auto minmax(0,1fr) }
  .agent-panel   { position:fixed; top:56px; right:0; bottom:0; width:min(88vw,360px);
                   transform:translateX(100%); transition:transform 200ms ease; z-index:30 }
  .agent-panel.is-open { transform:none }
  .drawer-mask  { position:fixed; inset:56px 0 0 0; background:rgba(0,0,0,.32); z-index:25 }
}
```

- 窄屏面板转遮罩抽屉（WS-03）：DOM 与状态零销毁（仅 class 切换），开合聊天连续（AP-03）；工作空间顶栏第二层加「助手」按钮控制抽屉开合（`aria-expanded`）。
- 无横向溢出保证（WS-03/375px 抽查）：主链全部 `minmax(0,1fr)` + `min-width:0`（既有防溢出模式，1.2.7）；表格既有 `.table-wrap` 横滚语义保留；双语堆叠规则（≤1279px）沿用不动（IQ-06）。
- 抽屉打开时按模态语义处理：遮罩点击/Esc 关闭；焦点移入面板、关闭后归还触发按钮（IQ-04）。

### 2.4.3 可访问性要点（IQ-03/04）

选项卡行用 `role="tablist"`+`role="tab"`+`aria-selected`，面板区 `role="tabpanel"`+`aria-labelledby`；卡片整体 `tabindex="0"`+`role="button"`+`keydown Enter`（HP-01 键盘打开）；面板容器 `role="region"`+`aria-label="Agent 助手面板"`；任务状态四态均带文字标签（badge 文本沿用 fmt.js 码表，不依赖颜色，IQ-03）；折叠/抽屉按钮 `aria-expanded` 状态同步；焦点环沿用既有 `:focus` outline 体系。

## 2.5 后端小调整设计（updated_at 最小 diff，共 2 处约 6 行）

**决策：维护点收敛于 `repo.save_batch`（写入点唯一化）**——该函数是 batch.json 全部 5 个写入点（batch_service.py:36 创建、ingest_service.py:74/116/159/266 论文登记/失败/完成/移除）的唯一汇合处，在此统一维护可保证不遗漏且未来新增写入点自动覆盖：

```
repo.save_batch(batch)：
  写入前 batch["updated_at"] = clock.now_iso()      # +1 行（创建时与 created_at 同刻，语义自洽）
```

**透出点 `batch_service.list_batches`**（batch_service.py:49-61 输出 dict 增量键）：

```
"updated_at": batch.get("updated_at") or batch.get("created_at"),   # +1 行（旧批次数据兜底）
```

**兼容性分析**：① 既有批次 batch.json 无该字段——读取侧 `.get` 兜底 created_at，零迁移；② `api_batch_detail` 返回 `dict(batch)` 自动含新键（增量兼容）；③ `api_health`/备份导出（workspace_service）遍历 batch 键均以白名单取值或整存——`format_version` 不升版沿用「加键不升版」既有策略（1.2.6）；④ `api_batches_list` handler 零改动。

**语义边界（显式登记）**：`updated_at` = 批次**内容结构**最近变化时间（创建/论文增删/解析状态翻转/重解析版本变化——即 save_batch 被调用的时刻）；卡片与对比表生成写 cards/tables 目录不触碰 batch.json，**不刷新** updated_at（spec 3.2「既有批次写入点顺带维护」的字面口径；首页卡片语义为「最近使用时间」的近似——论文集变化必刷新，已足够支撑 HP-01 卡片信息与 HP-06 之外的排序展示，不新增额外写点以维持最小 diff）。

## 2.6 测试与验收设计

### 2.6.1 测试方式评估与决策（JS 无构建环境）

**既有模式盘点**（实测）：477 项测试全部 Python（pytest/unittest）；涉前端仅两种先例——① `test_translation_performance.py:233-245` **静态扫描 JS 源码断言**（字符串包含/顺序）；② `agent_acceptance.py` 等 **Python+子进程+HTTP 验收脚本**。项目零 Node 依赖（test_zero_deps 禁 node_modules）。

**决策：三层组合**（不引入测试框架、不改 py_compile/pytest 构建）：

| 层 | 载体 | 依据 |
| --- | --- | --- |
| L1 纯逻辑单元 | **Node 断言脚本**（node:test+node:assert 内置库，`node --test tests_js/`） | 环境实测 Node 26.14.0 可用；batch_state/task_registry/route 迁移设计为**零 DOM 依赖、storage/fetch 可注入**的纯 ES Module（2.2 类型安全约束的副产品）；零包管理零构建，符合偏好 1/2 与 test_zero_deps（不落 node_modules，仅内置模块） |
| L2 静态结构断言 | **Python unittest**（`tests/test_r11_frontend_static.py`，沿用先例①模式） | 断言 index.html 骨架/路由结构/白名单键/CSS 关键类/凭据红线——DOM 行为不可执行验证，退而断言结构契约 |
| L3 端到端流程 | **Python HTTP 验收**（`tests/r11_workspace_acceptance.py`，沿用先例②模式） | 子进程起服务（--data-dir 独立目录）+ HTTP 模拟前端行为流；浏览器交互项转人工清单 |

**局限显式登记**：L3 无法验证浏览器内交互（键盘/折叠/抽屉/焦点）——V-R11-3/4/6/11 涉浏览器操作部分按 spec 第 8 章「真实浏览器操作」纪律走人工清单+截图；交付汇报对未自动化项标注「人工验证」。

### 2.6.2 L1 Node 断言用例（tests_js/，纯逻辑）

| 用例 | 断言要点 | 对应需求 |
| --- | --- | --- |
| batch_state 基础 | get 默认结构；update 浅合并；读写均以 batchId 寻址（注入 mock storage 断言键名 `pr.bs.{bid}`） | BS-03 |
| 隔离与恢复 | A/B 两键独立写互不污染；dispose 删除后 get 回默认 | BS-01/BS-06 |
| 版本与损坏 | v=2（高于支持）回退默认不抛；JSON 损坏回退；console.warn 被调用 | BS-04/异常 2 |
| 截断 | 聊天 201 条→最旧被删且结构可解析；存储配额注入拒写→降级内存缓存仍可读 | BS-06/异常 1 |
| 红线 | 模块源码与存储值扫描无 api_key/token/authorization/password | BS-05 |
| task_registry | 四态推进；hasActiveTask 查重（同 action+同集合排序比对、不同集合不误伤）；32 条淘汰最旧终态 | AT-02/UF-02 |
| 恢复语义 | 注入 mock fetch：首轮终态直接收编不二次轮询；404→lost；pollTask reject→failed | AT-04/异常 1/2 |
| 归属固定 | 模拟「提交后批次切换」：闭包回调写入源批次键而非当前 route（注入可变 route 引用验证不受污染） | AT-01/AT-06 |
| 路由迁移 | pr.view 各枚举→route 映射表逐项；非法值落 home；迁移后 pr.view 保留 | 兼容性 5.5.1 |

### 2.6.3 L2 Python 静态断言（tests/test_r11_frontend_static.py）

断言（对源码文本，沿用 _read 模式）：index.html 含 #app 容器且无 sidebar/nav 元素；main.js 含 createRoute/normalizeRoute/migrateLegacyPrefs 与路由常量集中定义；store.js 含 pr.route/pr.agentPanel/pr.bs. 前缀白名单扩展；layout.css 含 .app-workspace/.agent-panel/.is-collapsed/.drawer-mask 与 1024px 媒体查询；components.css 含 .batch-card；qa.js/card.js/compare.js 不再出现 `bus.getBatchId()`（真隔离的代码级断言——7 处全局取值清零）；views/overview.js、upload.js、agent.js、batches.js 四文件不存在；新增 JS 全部不含 fetch 直连白名单外的域与凭据键名。

### 2.6.4 L3 HTTP 验收与 V-R11 分派（tests/r11_workspace_acceptance.py）

子进程服务（独立数据目录，素材只读沿用 agent_acceptance 口径）+ 会话模拟：建 A/B 两批次 → A 入库 2 篇真 PDF → A 经 /api/v1/agent（button 语义）提交速读 → 轮询 tasks 至终态 → 读卡片接口断言归属 A → B 卡片列表断言零变化 → 断言 traces?batch_id=A 的 trace 归属（V-R11-7）→ A 提交越界请求断言 rejected（V-R11-12）→ 上传前后 GET /batches 断言 A 的 updated_at 变化且 B 不变（2.5 验证）→ A/B 各自 /qa 提问断言 scope 隔离（V-R11-5 服务端侧）→ 双路径（agent+直连）生成结果断言同批次同一 paper 有效卡唯一（V-R11-8）。

**V-R11-1~12 逐项分派**：自动化（L1+L3）= V-R11-1（创建+列表透出）、5（任务归属服务端侧+L1 归属固定）、7（trace 归属）、8（双路径同源）、12（越界拒答）；自动化部分覆盖、浏览器人工补 = V-R11-2/9/10（结构断言+人工核对交互）；纯人工浏览器清单+截图 = V-R11-3（草稿勾选往返）、4（聊天隔离）、6（选项卡切面板保留）、11（375px 布局）。人工清单按「双批次脚本化步骤表」执行：每项含操作步骤、预期结果、桌面+窄屏截图各一张（存 `tests/r11_screenshots/`，验证纪律）。

### 2.6.5 回归红线执行顺序

① L1 node --test → ② L2 pytest tests/test_r11_frontend_static.py → ③ L3 独立数据目录验收 → ④ 全量 pytest（477 项红线）；既有测试零改写，唯一例外预案：test_api_contract 若对 batches 列表做**精确键集**断言则随增量键同步（属契约合法增量，显式登记于交付说明）；⑤ 人工浏览器清单+截图。全程不做 Git 提交。

## 2.7 需求映射表（HP/WS/BS/AP/UF/AT/IQ → 设计章节）

| 需求条目 | 需求摘要 | 设计章节 | 落点 |
| --- | --- | --- | --- |
| HP-01 | 卡片列表五项信息 | 1.1.2 行 1；2.4.1；2.5 | views/home.js 卡片化 + .batch-card 栅格 + updated_at（兜底标注） |
| HP-02 | 新建即入工作空间 | 1.1.1 行 2；2.2.2 分组一 | home create 成功 → openBatch(batchId,"papers") |
| HP-03 | 空态与加载失败 | 1.1.1 行 1 | home.js 沿用 emptyState/errorState 分支（迁移自 batches.js） |
| HP-04 | 打开与删除区分 | 1.1.1 行 3 | btn-primary 主操作 vs btn-danger+confirmDialog（既有语义保留） |
| HP-05 | 不默认进功能页 | 2.1.3 A | route 校验/迁移默认落 home；批次不存在清 route |
| HP-06 | 独立设置入口+返回层级 | 2.2.2 分组一；2.1.3 A 规则④ | openSettings+returnRoute；topbar 与 home/workspace 双入口 |
| WS-01 | 工作空间四区结构 | 2.1.2；2.4.1 | workspace.js 容器 + 栅格两行两列 |
| WS-02 | 选项卡内容映射+合并 | 1.1.2 行 7；2.1.2 决策 6 | views/papers.js 行为等价合并（WS-02 验收由 2.6.5 回归保证） |
| WS-03 | 响应式与窄屏 | 2.4.1/2.4.2 | grid minmax 防溢出 + ≤1024px 抽屉+遮罩 |
| WS-04 | 面板不遮挡 | 2.4.1 | 面板=grid 兄弟列（非 overlay），主区自适应 |
| WS-05 | 返回首页保留状态 | 2.1.3 B/C | BatchState 持久化与 route 恢复（同 BS-02 口径） |
| BS-01/02/03 | 隔离/恢复/真隔离 | 2.1.3 B；2.2.2 分组二；2.6.3 | pr.bs.{batchId} 键寻址 + bus.getBatchId 调用清零断言 |
| BS-04 | 版本化结构 | 2.1.3 B；2.3.2 | v 字段 + 高版本回退 |
| BS-05 | 无凭据红线 | 2.3.2；2.6.2/2.6.3 | 双层扫描断言 |
| BS-06 | 容量与删除清理 | 2.1.3 B；2.2.2 分组二 | 256KB 预算+三级驱逐 + disposeBatchState |
| BS-07 | 刷新恢复 | 2.1.3 A/B；2.6.4 | pr.route+BatchState 恢复（V-R11-10） |
| AP-01 | 复用不重建 | 1.1.1 行 7/8；2.2.2 分组四 | POST /api/v1/agent 零新端点；渲染函数迁移 |
| AP-02/03 | 面板形态（桌面/窄屏） | 2.1.3 D；2.4.1/2.4.2 | DOM 常驻+class 切换；抽屉不销毁 |
| AP-04/05 | 上下文显示与注入 | 2.1.3 D；2.2.2 分组四 | setContext 头部显示 + paper_ids 组装（不可确定省略→r9 澄清） |
| AP-06 | 上下文非授权 | 2.1.3 D | 快照仅意图消解；r9 AR-30 服务端拒答不变 |
| AP-07 | 结果进主区域 | 2.2.2 分组四；2.3.2 | resultTab+「查看结果」→ onNavigateTab + viewing 定位 |
| AP-08 | 聊天隔离与保留 | 2.1.3 D；2.3.2 | 面板不随选项卡销毁；agent 数组按批次 |
| UF-01 | 同服务同规则 | 1.1.1 行 7；2.6.4 | 双路径经统一入口既有事实 + V-R11-8 断言 |
| UF-02 | 防重复提交 | 2.1.3 C；2.2.2 分组三 | hasActiveTask 查重在先 + 按钮禁用保留 |
| UF-03 | 结果单源 | 2.6.4 | 双路径同批次同一有效卡断言 |
| UF-04 | 不绕过门控 | 2.1.1 | 全部请求走既有路由（零新端点） |
| UF-05 | 差异显式登记 | 2.2.2 分组四注记 | 直连 qa（无 trace）vs Agent qa（有 trace）差异在本节登记文档化 |
| AT-01 | 提交即固定归属 | 2.1.3 C；2.6.2 | 闭包捕获 + L1 归属固定用例 |
| AT-02 | 四态登记 | 2.3.2 TaskEntry | 五元组+状态字段 |
| AT-03 | 切换不取消不重复 | 2.2.2 分组三 | 登记为事实源；轮询句柄可挂起重建 |
| AT-04 | 刷新恢复 | 2.2.2 分组三；2.6.2 | resumeBatchTasks + 首轮终态收编/404→lost |
| AT-05 | 对象失效处理 | 2.2.2 分组二 | viewing 失效置空；任务失败登记原因（失效联动沿用后端既有口径） |
| AT-06 | 结果呈现归属 | 2.1.3 C | 闭包批次≠当前批次时仅更新登记+轻提示 |
| IQ-01/02 | 既有提示与错误文案 | 1.1.1 行 5；2.1.2 | 组件零改动迁移 + describeError 沿用 |
| IQ-03 | 状态不依赖颜色 | 2.4.3 | 文字标签 badge 沿用 |
| IQ-04 | 键盘与焦点 | 2.4.1/2.4.3 | 卡片可聚焦回车 + tablist ARIA + 焦点环 |
| IQ-05 | 视觉风格延续 | 2.4.1 | CSS 变量与组件类复用 |
| IQ-06 | 双语不回归 | 2.4.2 | 双语堆叠规则零触碰 + V-R11-9 回归 |
| V-R11-1~12 | 验证十二项 | 2.6.4 分派表 | L1/L2/L3+人工清单+截图 |

## 2.8 风险与回滚

### 2.8.1 风险矩阵与缓解

| 风险 | 等级 | 触发场景 | 缓解设计 | 兜底行为 |
| --- | --- | --- | --- | --- |
| 既有契约测试对 batches 列表精确键集断言冲突 | 低 | updated_at 增量键 | 先全量跑定位；冲突属合法契约增量，仅同步该断言并显式登记（2.6.5 例外预案） | 不同步则该测试失败可见（无静默） |
| 旧字符串 navigate 调用点残留（存量视图/组件内） | 中 | storage/settings/lexicon/statusbar 等 onClick 闭包 | bus.navigate 字符串入参兼容映射（2.2.1）；L2 静态断言工作空间视图无 bus.getBatchId | 未映射值落 home（不白屏） |
| localStorage 写满（多批次聊天膨胀） | 低 | 长期使用 | 256KB/批次预算+三级驱逐（2.1.3 B） | 降级内存缓存会话内有效，无报错弹窗 |
| 任务恢复轮询风暴（多在途任务+刷新） | 低 | 批次内多任务同时恢复 | resume 串行恢复（逐个 await 首轮再并发轮询）+ pollTask 既有 3s 退避 | 上限 32 条登记自然封顶 |
| 竞态：批次/选项卡快速连续切换 | 中 | 用户快速操作 | 沿用 navToken 模式到 route 渲染；异步回调按闭包归属写登记（2.1.3 C） | 最终界面与登记一致（AT 竞态场景口径） |
| papers.js 合并引入上传行为回归 | 中 | 逻辑搬迁改写 | 行为等价清单（validateFiles/串行循环/lastUploadHint/duplicated 提示）逐项迁移 + V-R11-9/WS-02 回归 | 失败项逐项对照旧实现修复 |
| 375px 横向溢出回归 | 低 | 面板宽度/表格 | minmax(0,1fr)+min-width:0 全链 + 375px 人工抽查截图 | 溢出即人工清单不通过（不交付） |
| pr.view 迁移覆盖不全 | 低 | 枚举漂移/异常值 | 映射表单点定义+默认落 home+L1 用例全枚举 | 落 home 不白屏（HP-05 兜底语义） |
| agent_service 误改动 | — | — | 1.1.1/2.2.2 分组四明示零改动；L2 断言不动面文件清单 | 红线（评审检查） |

### 2.8.2 回滚设计

**分层回滚**（均不涉及数据清理，零迁移成本）：

1. **前端整体回滚** = 还原 `static/` 目录（同仓同步发布原则）：新增 localStorage 键（pr.route/pr.agentPanel/pr.bs.*）旧前端不读不写，残留无害；**pr.view/pr.currentBatch 迁移时保留未删**（2.3.2），旧前端直接恢复用户既有偏好——回滚后用户体验无感（偏好不丢）。
2. **updated_at 回滚** = revert repo.py/batch_service.py 两处小 diff：字段为纯增量，旧读方（旧前端）忽略；已写入 batch.json 的 updated_at 键残留无害（旧代码 `.get` 不读）。
3. **无运行时开关**：前端行为开关（路由/状态模块）无配置依赖零文件，做运行时开关反而引入双路径不一致风险；回滚以文件还原为原子单位（与 r10「前后端共享契约无运行时开关」同口径）。

**回滚验证**：还原后跑 477 项全量（应全绿——r11 对既有测试零改写，除契约增量例外项 revert 后自然消失）+ 手工打开首页确认旧 sidebar 导航恢复。

---

# 变更记录（Change Log，r11 增量）

| 日期 | 变更 | 说明 |
| --- | --- | --- |
| 2026-12-03 | 新增「增量 r11：批次工作空间前端布局与交互重构技术设计」 | 承接 spec.md 增量 r11（HP/WS/BS/AP/UF/AT/IQ 共 37 条 + V-R11-1~12）；前端三层重构设计（route 状态机两层路由 + pr.view 显式迁移、batch_state.js 版本化批次级状态 + 256KB 独立预算三级驱逐、task_registry.js 四态登记+归属闭包固定+刷新恢复、agent_panel.js 常驻面板+上下文注入+查看结果入口、home/workspace/papers 三新视图 + qa/card/compare/meta 参数化挂载、CSS 两行两列栅格+≤1024px 抽屉）；后端唯一增量 updated_at（repo.save_batch 唯一维护点 + list_batches 透出，约 6 行）；三层测试（Node 纯逻辑断言 + Python 静态结构断言 + Python HTTP 双批次验收）+ 人工浏览器清单与截图规范；既有 r1~r10 章节、agent_service.py 与 43 条路由契约零改动、477 项测试回归红线 |
---

# 增量 r12：模型优先意图判断（规则兜底）技术设计（2026-12-03）

> 本篇承接同文件 spec.md「增量 r12：模型优先意图判断（规则兜底）需求规格（2026-12-03）」。文中「AR-33～AR-44 / VR-01～04」指该增量需求条目；「AR-04 / AR-05 / AR-07 / AR-11 / AR-13 / AR-03 / AR-32」指 r9 既有条目（r12 修订声明：AR-04 正式启用 model 分支、AR-05 细化为 AR-43）。
> 代码结论基于 2026-12-03 对下列文件的逐行核对：`core/agent/intent.py`（526 行：judge 纯函数 217-390、七级链、IntentDecision 159-177、OUT_OF_SCOPE_PATTERNS 34-57、_PAPER_REF_RE 141-144、MULTI_TASK_SIGNALS 122）、`app/agent_service.py`（649 行：dispatch 意图判断段 180-251、_step 118-127、_base_trace 129-147、_assist_flow 降级先例 547-565、agent_info 621-649、AGENT_ENABLED 43、INLINE_POLL_LIMIT_MS 46）、`infra/llm_client.py`（221 行：complete 93-103 固定三参签名、_gate 27-30、_build_payload 45-56 固定系统提示词与 MAX_PROMPT_CHARS=3000 截断、_post 70-90 urlopen timeout=CONNECT_TIMEOUT=3 硬编码、_parse_response 59-67）、`app/config_service.py`（212 行：_is_enabled 三条件 67-73、model_config_internal 190-199）、`app/qa_service.py`（388 行：_OUT_OF_SCOPE 九词 14、_maybe_assist 先例 75-94）、`web/handler.py`（731 行：api_agent 553-599、agent_info 注册 725）、`app/trace_store.py`（TraceRecord 94-111、steps 自由数组、update_trace 白名单含 steps 174-184）、`tests/test_agent_intent.py`（14 项含 test_judge_method_always_rule 73-76）、`tests/test_agent_service.py`（test_single_agent_no_agent_to_agent_calls 149-157、离线 fixture 31）、`tests/test_agent_api.py`（test_agent_info_meta 197-207）、`tests/agent_acceptance.py`（--model-probe 与 complete 计数先例 1-80）、`tests/translation_support.py`（write_service 50、write_model 63-75）、`static/js/components/agent_panel.js`（发送结构 387-394）。
> **定位（后端意图判断两级化 + 前端零改动）**：把 Agent 意图判断从「纯关键词规则单级」升级为「模型优先、规则兜底」两级链——模型负责语义理解（分类 + 指向消解），规则负责约束（越界安全前置、边界校验、兜底路由）；trace 字段结构零变化（仅 `intent.judge_method` 取值域 {rule} → {rule, model}、steps 追加元素）；llm_client / intent.judge 主链 / web 路由契约 / 前端 agent_panel.js 发送结构零改动；489 项测试为回归红线（新增用例只加不改）；离线零外发为不可越红线。

# 一、需求与存量功能关系分析

## 1.1 需求功能与存量功能对比

### 1.1.1 已实现功能

| 需求功能 | 存量功能 | 代码位置 | 匹配度 |
|---------|---------|---------|--------|
| 规则兜底路由链（AR-34 降级目标、AR-44 无网络依赖） | `judge()` 七级优先链纯函数：越界→多任务→比较→速读→元数据→RAG→澄清，双信号协调与澄清候选 | core/agent/intent.py:217-390 | 100% |
| 越界词表前置检测（AR-36 第一道防线） | `OUT_OF_SCOPE_PATTERNS`（qa_service._OUT_OF_SCOPE 九词严格超集）+ judge 优先级 1 命中即拒答 | core/agent/intent.py:34-57, 255-262 | 100% |
| 模型可用三条件门（AR-33 前置条件） | `model_config_internal().enabled` = address + not offline + last_test.ok 聚合判定 | app/config_service.py:67-73, 190-199 | 100% |
| 模型调用客户端（AR-41 超时 / AR-42 外发裁剪 / 降级异常映射） | `complete(cfg, question, snippets)`：`_gate` 离线拦截 → `_build_payload` 3000 字截断 → `_post` timeout=3 → AppError 异常体系 | infra/llm_client.py:93-103, 27-30, 45-56, 70-90 | 100% |
| 「模型失败不重试直接降级并标注」先例（AR-34 口径） | `_assist_flow`：enabled 门 → complete → AppError 捕获返回 degraded（不重试）；`_maybe_assist` 同型 | app/agent_service.py:547-565；app/qa_service.py:75-94 | 100% |
| 降级事实记入 steps 的载体（AR-40） | `_step(action, outcome)`：steps 元素 {step, action, outcome, elapsed_ms} 自由追加，running/终态 trace 均快照 | app/agent_service.py:118-127, 129-147 | 100% |
| judge_method 字段与 trace 透出（AR-40 取值域） | `IntentDecision.judge_method`（默认 "rule"）+ `to_payload()` 输出至 trace intent 字段 | core/agent/intent.py:159-177 | 100% |
| 澄清候选清单机制（AR-38 不猜测） | judge 的 clarify 构造：message + options + candidate_papers | core/agent/intent.py:236-250, 309-321 | 100% |
| 面板结构化信号通道（AR-33/38 输入信号） | handler 对 paper_ids 数组校验透传 dispatch_agent；面板发送 {batch_id, text, paper_ids?} | web/handler.py:571-595；static/js/components/agent_panel.js:387-394 | 100% |
| 业务规则后置校验链（AR-39 约束本体） | judge action 分支 `_decide_comparison`（2–5 篇）/`_decide_speed_read`（单篇）/`_decide_metadata`/冲突澄清/ranking 标注 | core/agent/intent.py:292-349, 393-526 | 100% |
| 验收脚本 --model-probe 与零外发计数先例（VR-02/03 载体） | agent_acceptance：--model-probe 在线探测、包装 llm_client.complete 计数断言 0 | tests/agent_acceptance.py:1-80 | 100% |
| 测试在线态 fixture 工具（VR-01 环境构造） | `write_service(offline=False)` + `write_model(address, last_test_ok=True)` | tests/translation_support.py:50, 63-75 | 100% |

判定依据：r12 的全部「机制本体」已存在——兜底规则链、安全词表、可用门、模型客户端、降级先例、steps 载体、judge_method 字段、澄清机制、信号通道、验收先例均可在零改动或原样调用下复用；r9 规格预留的 AR-04 model 分支（当时因默认离线未启用）是本增量的规格级接口。匹配度 100% 指机制可直接复用，不代表 r12 零新增——新增的是两级衔接编排与模型侧的纯函数模块（1.1.3）。

### 1.1.2 需要扩展的功能

| 需求功能 | 存量功能 | 差异说明 | 扩展方向 |
|---------|---------|---------|---------|
| dispatch 意图判断段两级化（AR-33/34/36/38） | dispatch 内单级调用 `intent.judge(...)`（agent_service.py:185-190） | 输入差异：判断前需增加「越界前置/多任务前置/action 结构化跳过/模型可用门」四道前置门；输出差异：judge_method 可为 "model"；副作用差异：在线路径新增一次模型调用与 steps 追加 | dispatch 意图判断段改造为 `_judge_intent()` 两级链（前置门 → 模型尝试 → 合成输入复用 judge 后置校验 → 降级兜底），其余 dispatch 段零位移（详见 2.6.1） |
| agent_info 意图声明如实化（AR-43） | `intent_judge` 恒报 {method: "rule", note, limitations}（agent_service.py:625-633） | 输出差异：method 需按当前实际模式取 {rule, model}，新增 mode/model_available 增量键；输入差异：需查询 config_service 可用状态 | agent_info 内调用 model_config_internal() 动态生成两级声明（详见 2.7）；离线默认态 method 仍为 "rule"，既有断言零改写 |
| 意图规则模块公开导出（AR-03 冲突兜底的数据源） | 文本显式论文引用提取 `_extract_paper_refs` 为模块私有（intent.py:187-198） | 可见性差异：编排层裁决需要文本显式引用集合做冲突校验，私有函数不规范跨模块引用 | intent.py 新增公开纯函数 `extract_paper_refs(text)`（包装既有私有实现，judge 内部行为零变化；词表零扩张，详见 2.2.2 接口 4） |
| 测试意图链场景（VR-01/04） | 既有 agent 测试均为离线态 fixture（test_agent_service.py:31 write_service(offline=True)） | 环境差异：模型路径用例需在线态 fixture（service offline=False + model.json last_test.ok）+ mock llm_client.complete 注入 | 新增测试文件自带在线态 fixture 构造（复用 translation_support 工具），mock 以 monkeypatch app 侧引用计数（详见 2.8.2） |

### 1.1.3 需要新增的功能或接口

按模块分组（依赖关系指对本增量的依赖；均不触碰 llm_client、web 路由契约与前端）：

**A. 模型意图纯函数模块（新增 `core/agent/intent_model.py`，零 app/infra 依赖）**
1. 提示词构造 `build_user_message(text, readable, panel_pids)`：渲染意图分类指令模板（六值封闭枚举定义、论文清单注入、输出 JSON schema、失败即 unclear 指令、越界说明）为单条用户消息（详见 2.4）。
2. 响应解析 `parse_model_intent(raw, readable)`：JSON 提取（容 markdown 围栏）→ 结构校验（六值枚举、paper_ids ⊆ readable、candidates 子集与 unclear 联动）→ 返回 `ModelIntentOutcome` 或抛 `IntentModelParseError`（失败分类 parse/invalid，详见 2.5）。
3. 消解裁决 `reconcile(outcome, text_refs, panel_pids, readable)`：对模型输出与文本显式引用/面板信号/可读清单做一致性裁决（采纳 / 转澄清 / 判 invalid），保证模型不得改变用户显式指向、不得无信号猜测（AR-03/13/38 机制化，详见 2.5.4）。

**B. 意图规则模块微增量（`core/agent/intent.py` 加 1 个公开函数）**
4. `extract_paper_refs(text)`：公开包装 `_extract_paper_refs`（P[1-5] 与「第 X 篇」引用 + 五篇全称提取），供编排层与 intent_model 裁决使用；judge 主链行为零变化、词表零扩张。

**C. 编排层两级链（`app/agent_service.py` 内扩展，不新建 app 模块）**
5. `AgentSession._judge_intent(batch, readable)` 私有方法：四道前置门（越界词表/多任务信号/action 结构化/模型可用+开关）→ 在线时调 llm_client.complete → 解析与裁决 → 采纳（构造 IntentDecision，judge_method="model"）或降级（intent.judge 原链，judge_method="rule"，steps 记 intent_model 降级原因）；失败分类四值 {timeout, error, parse, invalid}（详见 2.6）。
6. 合成输入复用机制：模型采纳的四类可执行意图（speed_read/comparison/metadata_query/paper_question）转换为 action + paper_ids 合成输入回喂 `intent.judge()`，完整复用既有边界校验（2–5 篇、单篇速读、冲突、ranking）——「模型理解、规则约束」的机制化实现（AR-39，详见 2.1.3）。
7. 模块级开关 `INTENT_MODEL_ENABLED`（默认 True）：False 时意图判断整体退回 r11 单级规则链（零行为差异）；与 AGENT_ENABLED 构成总闸/子闸两级（详见 2.10.2）。

**D. 元信息声明（`agent_info()` 增量）**
8. `intent_judge` 两级模式如实声明：method {rule, model}、mode、note、limitations（两级各自）、model_available（详见 2.7）。

**E. 测试与验收（新增 3 个文件，既有测试零改写）**
9. `tests/test_agent_intent_model.py`：纯函数单测（提示词结构、解析容错、枚举校验、裁决规则分支）。
10. `tests/test_agent_intent_model_flow.py`：编排两级链集成（在线态 fixture + monkeypatch complete，VR-01 七场景 + AR-38/39 补充用例）。
11. `tests/r12_intent_model_acceptance.py`：真实模型验收脚本（--model-probe 六话术 VR-02 + 离线零外发计数断言，沿用 agent_acceptance 惯例）。

## 1.2 存量功能详细分析

### 1.2.1 intent.judge 规则路由链（兜底目标，AR-34/44）

- **接口契约**：`judge(text, action=None, paper_ids=None, readable_papers=None) -> IntentDecision`；入参 text 可空（≤500 字由 handler 上游校验）、action 六值白名单（handler.py:561-570）、paper_ids list[str]、readable_papers list[str]；出参 IntentDecision{category, route, judge_method="rule", reason, paper_ids, needs_clarification, clarification, ranking_flagged}；无异常（全部分歧以澄清 decision 表达）；零副作用（纯函数，AR-44 直接依据）。
- **业务规则**：七级优先链命中即停（越界 > 多任务 > 比较 > 速读 > 元数据 > RAG > 澄清）；双信号协调（结构化完整以结构化为准、文本/结构化指向冲突澄清、指代词批次单篇唯一消解否则列候选）；ranking 检测置 flag 不拒答（下游附注）。
- **扩展点**：`IntentDecision.judge_method` 字段自 r9 即预留 model 取值（AR-04），dataclass 构造参数可直接传入 "model"——r12 无需改字段即启用；`to_payload()` 透出 {category, judge_method, reason} 进 trace。
- **约束**：仅 import re/dataclasses（core 层依赖纪律）；OUT_OF_SCOPE_PATTERNS 必须保持 qa_service._OUT_OF_SCOPE 严格超集（test_out_of_scope_superset_of_qa_service 断言锁定，r12 词表零扩张即自动满足）；`_PAPER_REF_RE` r11 已修 ASCII 环视（中文邻接 P1 可提取）。

### 1.2.2 llm_client.complete 模型调用契约（AR-41/42 直接依据）

- **接口契约**：`complete(cfg, question, snippets) -> str`；cfg 为 model_config_internal() 返回 dict（offline/address/credential/model/enabled）；question 与 snippets 拼接为单条 user 消息（`text = question + "\n" + snippet…`，llm_client.py:46-49）；返回 choices[0].message.content（str）或原始 body；异常仅 AppError（E_OFFLINE_BLOCKED / E_MODEL_UNAUTHORIZED / E_MODEL_UNAVAILABLE）。
- **超时口径（已核实）**：`_post` 内 `urllib.request.urlopen(request, timeout=CONNECT_TIMEOUT)`，CONNECT_TIMEOUT=3 硬编码（llm_client.py:17, 82）；**complete 不支持 options/timeout 传参**（签名固定三参）。urlopen 的 timeout 作用于 socket 层（连接与读共用），工程口径即「complete 整体 3 秒级超时」。
- **固定系统提示词**：`_SYSTEM_PROMPT = "仅依据用户提供的论文片段作答，不得编造，不得生成或改写原文。"`（llm_client.py:24）——对意图分类任务无害（约束不编造），r12 提示词全部指令置于 user 消息（question 参数），**不改 llm_client**。
- **外发裁剪**：`_build_payload` 截断 MAX_PROMPT_CHARS=3000（既有口径，AR-41/42 沿用）；`redact_payload` 脱敏工具存在（trace 侧已有防线）；日志口径 `model_call status=ok outbound_chars=N`（不含响应全文，AR-42 trace 不落原文的既有保障）。
- **约束**：r11 范围外声明「不修改模型客户端（r5/r8/r10 成果）」延续适用于 r12——意图判断复用 complete 原样签名，超时/裁剪/异常映射全部继承。

### 1.2.3 降级先例（_assist_flow / _maybe_assist，AR-34 口径对齐）

两处同型先例的编排范式：① `cfg = config_service.model_config_internal()`；② `if not cfg.get("enabled"): 走离线/跳过分支`——**门检查在调用之前**（这是「离线零外发、禁止先调后回退」的实现机制：enabled=False 时 complete 根本不被调用，llm_client._gate 仅作第二道防线）；③ `try: complete(...) except AppError: 栤注 degraded 返回`——失败不重试、结果如实标注。r12 意图判断链完全复刻此范式（门在前、单次调用、失败即降级标注）。

### 1.2.4 dispatch 编排与 trace 结构（AR-40 结构零变化论证）

- **调用点**：dispatch（agent_service.py:180-251）——`intent.judge`（185-190）→ `intent_payload = decision.to_payload()`（191）→ papers/versions 计算（192-193）→ `_write_running`（194）→ 澄清/拒答分支（196-221）→ 五路路由 try（223-241）→ 终态 `_finish`（243-250）。r12 的两级判断仅替换 185-190 的单级调用段，后续全链零位移。
- **trace 结构**：TraceRecord 必填字段与枚举校验（trace_store.py:94-111）；`intent` 字段为 to_payload() 的 dict（自由结构，judge_method 取值扩展不改 TraceRecord 校验）；`steps` 为自由数组（元素 {step, action, outcome, elapsed_ms}，追加元素不属于字段结构变化）；`update_trace` 白名单含 steps（后台补全链路兼容）。
- **约束（测试锁定）**：test_single_agent_no_agent_to_agent_calls 断言 agent_service.py 源文本中 "dispatch_agent" 出现次数 = 1（agent_service.py:149-157）——r12 改动该文件时注释与代码不得新增该字符串；test_offline_mode_labelled_rule 锁定离线路径 mode/steps 基线——**离线时 r12 不得追加任何 step、不得改 intent_payload 结构**（AR-35「与 r11 基线逐条一致」的代码级保障）。

### 1.2.5 agent_info 声明与兼容基线（AR-43）

现状 intent_judge = {method: "rule", note, limitations}（agent_service.py:625-633）；test_agent_info_meta 断言 `method == "rule"` 且 `limitations` 存在（test_agent_api.py:197-207）。**测试环境默认离线**（service.json offline=True 缺省）——只要 r12 声明设计满足「离线（enabled=False）时 method="rule"」，既有断言零改写即通过（VR-04 红线的兼容性支点，详见 2.7）。

### 1.2.6 测试基线与验收先例（VR-01~04）

- 489 项现状全绿；agent 意图相关既有用例 14 项（test_agent_intent.py 纯函数直测，test_judge_method_always_rule 断言 judge() 输出恒 "rule"——r12 不改 judge 主链，语义天然保持）。
- agent_acceptance.py 已建立 --model-probe（在线探测，不可用如实标注「未验证」）与 llm_client.complete 包装计数（离线零外发断言）两条先例，r12 验收脚本直接沿用其参数与断言惯例（新增文件不改既有脚本）。
- translation_support.write_service/write_model 提供在线态 fixture 构造能力（offline=False + last_test.ok=True 即满足 _is_enabled 三条件）。
# 二、增量设计方案

## 2.1 实现模型

### 2.1.1 上下文视图

```plantuml
@startuml
node "浏览器" as FE {
  [agent_panel.js] : POST /api/v1/agent\n{batch_id, text, paper_ids?}\n（AP-05 原样复用，零改动）
}
node "服务进程" as SRV {
  [web/handler.py api_agent] : 校验透传
  [AgentSession._judge_intent] : 两级意图判断\n（前置门→模型→规则兜底）
  [core/agent/intent_model.py] : 提示词构造/解析/裁决\n（纯函数，零网络）
  [core/agent/intent.py judge] : 规则兜底链\n（纯函数，零网络）
  [config_service.model_config_internal] : 可用门三条件
}
node "本地模型服务" as LLM {
  [llm_client.complete] : cfg/question/snippets\n→ user 消息（≤3000 字）\nurlopen timeout=3s（硬编码）
}

FE --> SRV : 每请求 1 次 HTTP
SRV --> LLM : 在线且前置门通过时\n≤1 次（失败不重试）
SRV --> SRV : 离线/门未过/失败降级\n0 次外发（纯本地）
@enduml
```

外发频率约束：每次 Agent 请求最多 1 次意图判断模型调用（AR-42 的次数维度保障）；意图调用与既有 `_assist_flow` 归纳调用（在线技能路径）互不叠加预算——意图判断发生在路由前，归纳调用发生在路由后，各自由独立门控制。

### 2.1.2 服务/组件总体架构

```plantuml
@startuml
package "app 层（编排，依赖横向 app 服务）" {
  [AgentSession._judge_intent] : 四道前置门\n模型调用编排/降级记录\nINTENT_MODEL_ENABLED 子闸
}
package "core/agent（纯函数，零 app/infra import）" {
  [intent_model.py] as IM : build_user_message\nparse_model_intent\nreconcile
  [intent.py] as IN : judge 七级链\nextract_paper_refs（新增公开）
}
package "infra" {
  [llm_client] as LC : complete(cfg, q, snippets)\n_gate/3s 超时/3000 字
}
package "app 服务" {
  [config_service] as CS : model_config_internal\n（enabled 三条件）
  [trace_store] as TS : steps/intent 透出
}

AgentSession._judge_intent --> CS : 可用门（每请求 1 次）
AgentSession._judge_intent --> IN : 前置门·越界/多任务\n+ 合成输入后置校验\n+ 降级兜底
AgentSession._judge_intent --> IM : 消息构造/解析/裁决
AgentSession._judge_intent --> LC : complete（在线≤1 次）
AgentSession._judge_intent --> TS : steps 追加\nintent_model:{reason}
IM ..> IN : 复用 extract_paper_refs\n（裁决数据源）
LC ..> CS : cfg 来源
@enduml
```

模块依赖纪律：`core/agent/intent_model.py` 仅 import `json`/`re`/`dataclasses` 与同包 `intent`（extract_paper_refs、枚举常量）——不 import app/infra（依赖方向 web→app→core/infra 延续，AR-44 纯函数性的直接实现）；`AgentSession` 是唯一持有模型调用权的编排点（模型调用属 app 层依赖，注入点位于编排层——spec AR-44 原文口径）。

### 2.1.3 意图判断两级状态机（dispatch 意图段）

```plantuml
@startuml
[*] --> pre_gates : dispatch 进入意图段\n（替换原 intent.judge 单级调用）
pre_gates --> reject : 命中 OUT_OF_SCOPE_PATTERNS\n[judge_method=rule\n模型调用计数=0（AR-36）]
pre_gates --> multi_task_clarify : 多任务信号≥2\n[judge_method=rule\n复用 judge 既有澄清]
pre_gates --> structured_direct : action 结构化信号存在\n[judge_method=rule\n复用 judge 原链（AR-03 优先）]
pre_gates --> model_gate : 以上未命中\n查 model_config_internal
model_gate --> rule_fallback : enabled=False\n或 INTENT_MODEL_ENABLED=False\n[零模型调用（AR-35）\njudge_method=rule\nsteps 零追加]
model_gate --> model_call : 三条件满足
model_call --> rule_fallback : timeout / error\n（AppError 异常）\n[steps += intent_model:{timeout|error}\nAR-34 不重试]
model_call --> rule_fallback : parse / invalid\n（解析/校验/裁决失败）\n[steps += intent_model:{parse|invalid}]
model_call --> reconcile : 合法 JSON\n（六值枚举 + paper_ids ⊆ readable）
reconcile --> adopt_executable : 采纳可执行意图\nspeed_read/comparison/\nmetadata_query/paper_question\n[构造合成 action+paper_ids\n回喂 judge 后置校验]
reconcile --> adopt_unclear : 采纳 unclear\n[复用 judge clarify 候选结构\njudge_method=model]
reconcile --> rule_fallback : 裁决判 invalid\n（模型改变显式指向等）
adopt_executable --> judge_post : intent.judge(action, paper_ids)\n复用 2–5 篇/单篇/冲突/ranking 校验
judge_post --> final_decision : 校验通过/触发澄清\n[judge_method=model\nAR-39 后置不放宽]
adopt_unclear --> final_decision
rule_fallback --> final_decision : intent.judge 原七级链\n[judge_method=rule\n与 r11 基线一致]
final_decision --> [*] : 返回 IntentDecision\n进入 dispatch 既有后续链\n（_write_running→路由→执行）
@enduml
```

关键分支口径（与 AR 映射）：
- **adopt_executable → judge_post（合成输入回喂）是 AR-39 的机制化核心**：模型输出不直接进路由，而是转 `action` + `paper_ids` 合成输入调用 `intent.judge(text, action=…, paper_ids=…, readable_papers=…)`——比较 2–5 篇、速读单篇、指向冲突澄清、ranking 标注全部由既有后置校验复用执行（模型判 comparison 且指向 1 篇 → judge 照常触发「比较至少需要两篇」澄清）；唯一差异是构造 IntentDecision 时 `judge_method="model"`、`reason="model:" + 类别 + (降级/采纳事实)`。
- **structured_direct 分支依据 AR-03**：面板结构化信号（action + paper_ids 完整）时文本仅为旁证，直接走规则链（judge 已实现该协调）——模型不重复裁决用户已显式表达的结构化意图。
- **multi_task_clarify 前置依据**：多任务检测是输入形态判断（可枚举信号），非语义理解问题，前置到规则层避免模型被多任务请求污染判断。
- **reject 分支的双保险（AR-36 第二验收）**：词表命中在 pre_gates 直接拒答且模型调用计数为 0；若词表未命中而模型判 out_of_scope（reconcile 采纳）→ rejected 路由、judge_method="model"——**模型只能增加拒绝，不能减少拒绝**（pre_gates 在模型之前，词表命中永不被模型覆盖）。

## 2.2 模块归属决策（intent_model 落位评估）

| 候选落位 | 评估 | 结论 |
| --- | --- | --- |
| `core/agent/intent_model.py`（纯函数 + 编排层调用） | 提示词构造/解析/裁决全部为无状态纯函数（输入→输出，无 IO、无配置读取、无异常外泄）；可单测复刻 test_agent_intent.py 模式；AR-44「核心意图模块保持纯函数性、模型调用注入点位于编排层」的规格原文直接对应此分层 | **采纳** |
| `app/intent_model.py`（模型调用与纯函数同层） | 模型调用（complete）需 cfg（app 服务 config_service 产物），放 app 层合理；但提示词构造/解析/裁决无任何 app 依赖，与之混放使纯函数部分无法被 core 层测试独立锁定，且与 intent.py（core）分属两层造成意图域割裂 | 否决 |
| `core/agent/intent_model.py` 内直接调用 llm_client | 违反依赖方向（core 禁 import infra 业务客户端）且破坏纯函数性（AR-44 直接违背） | 否决 |

**结论：纯函数与提示词构造下沉 `core/agent/intent_model.py`（零 app/infra 依赖）；模型调用（complete 注入点）与可用门、降级记录收敛于 `AgentSession._judge_intent`（app 编排层）**——与 r9「编排器落 app、规则落 core/agent」的既有分层决策（design 2.1.2 决策表 5199-5200 行）同构，r12 不引入新分层原则。

## 2.3 关键设计决策

| # | 决策点 | 决策 | 理由 |
| --- | --- | --- | --- |
| D1 | 超时预算与 complete 3s 关系 | **直接沿用 complete 既有 timeout=3s，不传参不包线程** | 已核实 complete 签名固定三参、_post urlopen timeout=CONNECT_TIMEOUT=3 硬编码（llm_client.py:17/82）且不支持 options；r11 范围外声明「不修改模型客户端」延续有效；3s < 5s 预算上限，单调足预算即合规（AR-41 验收「5 秒预算内降级」以 3s 超时 + 降级路径 <2s 满足，测试以预算上界断言）；包装线程会引入并发复杂度与失控风险（AR-34 面板不悬挂的目标由 3s 超时天然达成） |
| D2 | 失败分类四值口径 | {timeout, error, parse, invalid} | timeout=socket 超时（AppError E_MODEL_UNAVAILABLE 且 detail 含 timeout/挂起判定）；error=其余 AppError（离线拦截、未授权、网络异常、HTTP 错误）；parse=JSON 不可提取/不可解析；invalid=枚举外/paper_ids 越界/裁决否决——四值覆盖 AR-34「网络异常、超时、响应不可解析、输出越界」全集且互斥可判定 |
| D3 | 模型返回 out_of_scope 的处理 | 直接采纳为 rejected 路由（judge_method="model"），不回喂 judge（judge 输入无 out_of_scope 枚举可合成） | AR-36「模型作第二道防线」；拒答文案复用 dispatch 既有 rejection 分支（零新文案）；词表命中前置门已保证模型只增不删拒绝 |
| D4 | 模型返回 unclear 的处理 | 采纳为澄清：candidate_papers 取模型 candidates ∩ readable，复用既有澄清响应结构 | AR-38「指向无法唯一消解时输出 unclear 并附候选清单」；交集过滤防模型编造候选（不信任原则） |
| D5 | 面板信号与模型输出冲突 | reconcile 裁决：模型 paper_ids 与面板勾选/文本显式引用不一致时判 invalid 降级规则链（规则链自身有冲突澄清分支） | AR-03「文本指向与面板所选冲突时仍澄清」优先原则；模型不得改变用户显式指向（理解器不是覆盖器）；降级到规则链的冲突澄清保证「不猜测」 |
| D6 | 空请求/无可读论文路径 | pre_gates 之前不动 judge 的既有行为：空 text 且无 action → judge 澄清；无可读论文时模型门不设额外分支（readable 为空清单注入提示词，模型指向必空 → 走 judge 后置校验澄清） | 穷举输入边界；空清单是合法输入（模型可判 metadata_query 等单篇无关意图？否——所有可执行意图均需指向，空清单下全部转澄清，与规则链行为等价） |
| D7 | reason 字段格式 | 模型路径 reason = "model:" + 类别（+ 裁决标记）；降级路径 reason = 规则链原生 reason（不混入模型失败信息） | intent.reason 语义为「实际采用的判定依据」（AR-40）；降级后实际判定者是规则，失败事实记 steps 不污染 reason |
| D8 | steps 降级记录格式 | `_step("intent_model", "<reason>:<detail 截断>")`，如 `intent_model:timeout`、`intent_model:invalid:paper_not_readable` | 复用 _step 既有 {step, action, outcome} 结构（trace 字段零变化，spec 范围外第 3 条）；outcome 首词即四值分类（AR-34 验收断言锚点 `intent_model` + reason） |
| D9 | 模型意图调用与 RAG 归纳调用并存 | 互不影响：意图判断在 dispatch 意图段（路由前），_assist_flow 在路由后执行段；两者各自独立门+独立降级 | 既有归纳链零改动（1.1.1 匹配度表）；在线时单次请求最多 1+1 次调用各自独立预算，无叠加预算需求 |

## 2.4 提示词设计

**载体的既有约束（已核实）**：complete 的系统提示词固定为 `_SYSTEM_PROMPT`（「仅依据用户提供的论文片段作答…」，对意图分类无害），用户消息为 `question + "\n" + snippets` 拼接后整体截断 3000 字——**r12 全部提示词内容置于 question 参数（单条用户消息）**，snippets 传空列表，不改 llm_client（约束 1.2.2）。

### 2.4.1 用户消息全文草案（build_user_message 输出，模板 + 注入位）

```text
你是论文阅读助手的意图分类器。用户会用自然语言提出请求，你的任务是把请求
分类为一个意图类别，并解析出请求指向的论文。只输出 JSON，不输出其他内容。

【可用论文清单（仅可从中选择）】
- P1：论文一标题
- P2：论文二标题
（readable 为空时此节为「（当前批次没有可读论文）」；注入行数 = 可读论文数，
每行 paper_id + 标题截断 30 字）

【意图类别（封闭枚举，六选一）】
- speed_read：对一篇论文生成速读卡（快速了解一篇论文的核心内容）
- comparison：比较 2-5 篇论文的异同/差别/差异
- metadata_query：查询论文的作者、年份、标题、出版物等元数据
- paper_question：针对论文内容的具体提问
- out_of_scope：生成或改写论文正文、全文翻译、润色、降重等超出工具
  能力范围的请求（本工具仅提供基于原文的问答与结构化整理）
- unclear：意图无法判断，或论文指向无法从请求文本与所选论文中唯一确定

【论文指向规则】
1. 用户文本明确提到论文编号（如 P1、P2、这两篇、五篇）时，paper_ids 取
   对应论文；「这 N 篇/这批/全部」指向清单全部论文。
2. 用户文本提到「这篇/那篇/该篇」等指代词时：若下方【已选论文】非空，
   paper_ids 取已选论文；否则若无法唯一确定，category 用 unclear，
   candidates 列出你认为可能指向的论文。
3. paper_ids 必须是可用论文清单的子集；不得输出清单外的论文。
4. 指代仅依据请求文本与【已选论文】判断，不得凭空猜测。

【已选论文（面板结构化信号，可能为空）】
P1、P3（面板当前勾选；无勾选时此节为「（无）」）

【用户请求】
简要整理这5篇论文的异同

【输出格式（严格 JSON，六字段含义如下）】
{"category": "comparison", "paper_ids": ["P1","P2","P3","P4","P5"],
 "candidates": [], "reason": "用户要求整理五篇论文的异同"}
- category：六值枚举之一，越界即失败
- paper_ids：论文 ID 数组，必须是清单子集；无指向或不确定时为空数组
- candidates：仅 category=unclear 且指代无法消解时列出候选论文 ID，
  其余场景为空数组
- reason：一句话判定依据（不超过 50 字）

【重要约束】
- 失败倾向：无法判断或无法唯一确定指向时，必须选 unclear 而不是猜测。
- out_of_scope 说明：请求要求生成/改写正文、全文翻译、润色、降重时选
  out_of_scope，即使请求中包含其他可执行的词语。
- 只输出一个 JSON 对象，不加解释、不加 markdown 代码围栏。
```

设计要点：① 六值枚举定义与 spec AR-33/37 逐字对齐（六值即 intent.py 既有 INTENT_CATEGORY_* 常量，`paper_question` 对应 RAG 路由）；② 论文清单注入只含 paper_id + 标题（AR-42 四类内容：请求文本、枚举、论文 ID 清单、面板信号——标题是 paper_id 的可读化伴生物，属 ID 清单维度，非正文）；③ 「失败即 unclear」指令显式（AR-37 决策：不引入置信度）；④ 越界说明向模型声明能力边界（配合 pre_gates 双防线）；⑤ 全文模板 ≤1200 字 + 注入内容（论文行 ×N + 请求 ≤500 + 已选）——**总外发 ≤3000 字由 _build_payload 既有截断兜底**（AR-41 沿用口径，超限截断不拒绝）。

### 2.4.2 用户消息组装逻辑（build_user_message 签约）

| 输入 | 来源 | 处理 |
| --- | --- | --- |
| text | dispatch 传入（handler 已校验 1–500 字） | 原文注入【用户请求】节，不截断（上游已限长） |
| readable | `AgentSession._readable_papers(batch)` | 逐行注入；标题经 `repo.load_batch` 的 papers 数据源取（编排层组装后作为参数传入，intent_model 不读 IO——保持纯函数） |
| panel_pids | `self.paper_ids`（面板勾选） | 注入【已选论文】；仅含 readable 子集（编排层过滤，防不可读 ID 入提示词） |

组装为纯函数：`build_user_message(text, readable_entries, panel_pids) -> str`（readable_entries 为编排层预构的 [(paper_id, title)] 列表——IO 与渲染分离，core 层零依赖）。
## 2.5 响应解析与校验（parse_model_intent + reconcile）

### 2.5.1 解析管线（parse_model_intent，纯函数）

| 步骤 | 规则 | 失败分类 |
| --- | --- | --- |
| 1. 类型门 | complete 返回非 str 或空白 → 失败 | parse（空响应视同不可解析） |
| 2. 围栏剥离 | 依次尝试：strip 前后空白 → 若以 ``` 开头剥首行围栏与尾围栏（容 ```json / ``` 两种）；提取首个 `{` 至末个 `}` 的区间（容模型输出前后缀解释文本） | 区间内无 JSON 对象 → parse |
| 3. JSON 解析 | json.loads 该区间 | ValueError → parse |
| 4. 结构校验 | 须为 dict；category 必须在六值枚举 {speed_read, comparison, metadata_query, paper_question, out_of_scope, unclear}；paper_ids 须为 list 且元素均在 readable；candidates（如提供）须为 list 且元素均在 readable 且仅 category=unclear 时允许非空 | 非法 dict / 枚举外 / 越界 paper / 非 unclear 携 candidates → invalid |
| 5. 构造结果 | ModelIntentOutcome{category, paper_ids, candidates, reason} | — |

校验依据（AR-37）：六值枚举 = intent.py 既有 INTENT_CATEGORY_* 常量集（单一事实源，core 内 import 复用，防两处漂移）；paper_ids ⊆ readable 是「指向必须可执行」的硬校验（AR-37 验收：paper_ids 含不可读论文 → invalid 降级）。

### 2.5.2 消解裁决（reconcile，纯函数）

对通过解析的模型输出做与本地信号的一致性终审——**模型是理解器，不是覆盖器**：

| 裁决规则 | 触发条件 | 裁决结果 | 对应 AR |
| --- | --- | --- | --- |
| R1 显式指向不可变 | text_refs 非空 且 set(model.paper_ids) ≠ set(text_refs) | invalid（降级规则链，规则链按文本显式指向路由/澄清） | AR-03/13：模型不得改变用户明确写出的指向 |
| R2 指代必须绑定面板 | text_refs 为空 且 panel_pids 非空 且 set(model.paper_ids) ≠ set(panel_pids) | invalid（降级后规则链按指代+勾选口径处理，含冲突澄清） | AR-38：指代消解优先绑定面板信号 |
| R3 双信号冲突须报 unclear | text_refs 与 panel_pids 均非空 且两集合不等 | 模型判 unclear → 采纳澄清（候选=交集∪并集∩readable）；模型判可执行类别 → invalid | AR-03：冲突时仍澄清 |
| R4 无信号不猜 | text_refs 空 且 panel_pids 空 且 readable 多篇（≥2）且 model.paper_ids 为 readable 真子集（非空非全量） | 转采纳 unclear（系统澄清，候选=模型 candidates∩readable 或 readable） | AR-38 负例「那两篇」；AR-13 禁止猜测 |
| R4′ 唯一消解合法 | 同上但 readable 恰 1 篇（或 model.paper_ids == readable 全集，如「比较这批」语义） | 采纳 | r11 单篇唯一消解口径兼容 |
| R5 默认 | 以上均未触发 | 采纳（category + paper_ids 原样） | — |

text_refs 来源：`intent.extract_paper_refs(text)`（1.1.2 扩展项——编排层调用一次传入，reconcile 保持纯函数）。

### 2.5.3 失败分类四值与异常映射（编排层捕获取值）

| 分类 | 触发来源 | steps 记录（outcome） |
| --- | --- | --- |
| timeout | complete 抛 AppError(E_MODEL_UNAVAILABLE) 且 detail 含超时特征（"timed out"/"timeout"），或 monkeypatch 注入 TimeoutError/socket.timeout | `timeout` |
| error | complete 抛其余 AppError（E_MODEL_UNAUTHORIZED / E_MODEL_UNAVAILABLE 其他 / E_OFFLINE_BLOCKED 理论不可达——门已拦截） | `error:<code 小写>` |
| parse | parse_model_intent 抛 IntentModelParseError(reason="parse") | `parse` |
| invalid | parse_model_intent 抛 IntentModelParseError(reason="invalid") 或 reconcile 裁决 invalid | `invalid:<细则>`（如 paper_not_subset / model_changed_refs） |

四值互斥且可判定（D2）；映射不依赖模型响应内容（AR-42：steps 不落原始响应全文，outcome 仅短枚举 + 细则词）。

## 2.6 编排层实现（AgentSession 两级链）

### 2.6.1 dispatch 注入点与调用顺序

注入位置：替换 agent_service.py:185-190 的单级 `intent.judge(...)` 调用段为 `decision = self._judge_intent(batch, readable)`（dispatch 其余行零位移——196 行起的澄清/拒答/路由/终态链不动）。`_judge_intent` 内部顺序（AR-36 前置 → 模型 → 规则兜底）：

```
1. out_of_scope_hit = intent.OUT_OF_SCOPE_PATTERNS 命中检查
   命中 → 构造 IntentDecision(ROUTE_REJECT, judge_method="rule",
   reason="rule:out_of_scope:<词>")（等价 judge 优先级 1 输出，dispatch
   既有拒答分支原样消费）→ 模型调用 0 次（AR-36 第一验收）
2. 多任务信号检查：sum(MULTI_TASK_SIGNALS 命中) ≥ 2 且无 action
   → intent.judge 原链（优先级 2 自然给出多任务澄清，judge_method="rule"）
3. action 结构化信号存在（self.action 非空）
   → intent.judge 原链（AR-03 结构化优先，judge_method="rule"）
4. cfg = config_service.model_config_internal()；门 = cfg.enabled 且
   INTENT_MODEL_ENABLED
   门未过 → intent.judge 原链（judge_method="rule"，steps 零追加，
   AR-35 离线基线逐条一致）
5. 门过 → intent_model.build_user_message(text, readable_entries,
   panel∩readable) → llm_client.complete(cfg, message, [])
   ├─ 异常/解析失败/裁决 invalid → self._step("intent_model",
   │  "<timeout|error|parse|invalid>:<细则>") → intent.judge 原链
   │  （judge_method="rule"，AR-34 不重试）
   ├─ 采纳 out_of_scope → IntentDecision(ROUTE_REJECT,
   │  judge_method="model", reason="model:out_of_scope")
   ├─ 采纳 unclear → 构造澄清 IntentDecision（复用 judge clarify 结构
   │  口径：message + candidate_papers，judge_method="model"）
   └─ 采纳可执行意图 → 合成输入回喂 intent.judge(text,
      action=<category→action 映射>, paper_ids=model.paper_ids,
      readable_papers=readable) → judge 后置校验输出 decision
      （2–5 篇/单篇/冲突/ranking 照常）→ 覆写 decision.judge_method
      ="model"、decision.reason 前缀 rule:→model:（D7）→ 返回
```

category→action 映射：speed_read→"speed_read"、comparison→"compare"、metadata_query→"metadata_query"、paper_question→"ask"（与 handler action 白名单六值一一对应，handler.py:561-570）。

### 2.6.2 steps 记录与 judge_method 标注规则（AR-40）

| 路径 | judge_method | steps 记录 | 依据 |
| --- | --- | --- | --- |
| 前置门跳过（越界/多任务/action/离线/子闸关） | "rule" | **零追加**（与 r11 基线逐条一致，AR-35） | 门前置保证 |
| 模型成功采纳（可执行/unclear/out_of_scope，含后置校验转澄清） | "model" | `_step("intent_model", "ok:<category>")`（不含响应原文） | 实际判定者是模型 |
| 模型失败降级（timeout/error/parse/invalid） | "rule" | `_step("intent_model", "<分类>:<细则>")` | 实际判定者是规则；降级事实独立记 steps |

虚标禁止（AR-40 禁止项）的机制保障：judge_method 由 `_judge_intent` 单点赋值（构造或覆写），降级路径不经过任何 model 赋值分支；离线路径 steps 零追加使「离线标 model」在结构上不可能。

### 2.6.3 超时预算论证（AR-41）

| 项 | 值 | 来源 |
| --- | --- | --- |
| 单次模型调用网络超时 | 3s（CONNECT_TIMEOUT，urlopen socket 级） | llm_client.py:17, 82 硬编码，不可传参（已核实） |
| 意图判断链总预算 | ≤5s（对齐 INLINE_POLL_LIMIT_MS=5000 口径） | spec AR-41 |
| 结论 | **沿用 3s，不新增计时器不包装线程**（D1）；本地解析/裁决为纯函数毫秒级；3s + 降级链（纯本地 <10ms）≪ 5s | 预算满足；面板不悬挂由 3s 超时 + 同步降级保证（AR-34 第二验收） |
| 外发字数 | question ≤3000 字（_build_payload 截断既有口径） | llm_client.py:16, 49；模板+注入实测 ≤2000 字（2.4.1） |

### 2.6.4 AGENT_ENABLED 与 INTENT_MODEL_ENABLED 关系

AGENT_ENABLED（总闸，既有）：False → dispatch 入口抛 E_SERVICE_DOWN（503、无 trace 写入、前端 fallback），意图两级链不可达。INTENT_MODEL_ENABLED（子闸，新增模块常量，默认 True）：仅当总闸开时生效；False → `_judge_intent` 跳过第 5 步模型分支直接规则链（等价步骤 4 门未过路径，零行为差异、steps 零追加）。两级闸均不进 service.json/设置页（对齐 r11「无运行时开关，回滚以文件还原为原子单位」口径——常量提供代码级秒级回滚能力，详见 2.10.2）。

## 2.7 agent_info 声明更新（AR-43）

`agent_info()` 的 intent_judge 由静态常量改为按 `model_config_internal()` 动态生成（agent_info 现已 import config_service，零新增依赖）：

| 字段 | 取值 | 说明 |
| --- | --- | --- |
| method | "model"（cfg.enabled 且 INTENT_MODEL_ENABLED）/ "rule"（其余） | 与 judge_method 取值域对齐（{rule, model}）；语义为「当前实际采用的模式」 |
| mode | "model_first_rule_fallback" / "rule_only" | 两级模式结构化声明 |
| model_available | cfg.enabled 布尔 | 当前可用状态（AR-43「当前实际可用状态」） |
| note | 在线：「意图判断：模型优先（自然语言语义理解）+ 规则兜底（模型失败降级，失败不重试）」；离线：「意图判断：规则模式（离线零外发，关键词与结构化信号）」 | 如实反映两级 |
| limitations | 两级各自：模型级「依赖在线模型可用性；判断受 3s 超时预算约束；失败自动降级规则」+ 规则级「关键词与模式匹配，无法理解深层语义；依赖结构化选择消解指向；未命中时返回澄清」 | AR-43「两级各自的局限」 |

**兼容性论证（VR-04 支点）**：测试环境默认离线（service.json 缺省 offline=True）→ method="rule"，test_agent_api.py:202 断言 `intent_judge.method == "rule"` 零改写通过；`limitations` 键保留（203 行断言）；新增键（mode/model_available）为增量兼容（dict 加键不破坏既有断言）。handler `api_agent_info` 直接透出 dict，零改动。
## 2.8 测试策略

### 2.8.1 纯函数单元测试（新增 `tests/test_agent_intent_model.py`）

| 用例组 | 断言要点 | 对应需求 |
| --- | --- | --- |
| 提示词构造 | 模板含六值枚举逐值定义、readable/panel 注入位正确渲染（含空清单/空勾选两态）、请求文本原样注入、总长 <3000；**不含论文正文/密钥键名**（源码扫描断言） | AR-33/42 |
| 围栏与前后缀容错 | ` ```json {...} ``` `、` ``` {...} ``` `、前后缀解释文本包裹 JSON、纯 JSON 四形态均正确提取 | AR-34（parse 分类的反面） |
| 枚举与子集校验 | 六值逐值通过；第七值（如 "rag_qa"）→ invalid；paper_ids 含非 readable 项 → invalid；candidates 非 unclear 时非空 → invalid | AR-37 |
| 非 JSON 失败 | 空串/纯文本/截断 JSON → parse | AR-34 |
| 裁决规则逐条 | R1（模型改显式指向→invalid）、R2（指代偏离勾选→invalid）、R3（双信号冲突+模型报 unclear→澄清采纳/报可执行→invalid）、R4（无信号子集→转澄清）、R4′（单篇唯一/全量→采纳）逐条正反例 | AR-03/13/38 |
| ModelIntentOutcome | dataclass 字段与默认值（candidates/reason 可选）；纯函数无 IO（源码 import 白名单断言：仅 json/re/dataclasses/intent） | AR-44 |

### 2.8.2 编排两级链集成测试（新增 `tests/test_agent_intent_model_flow.py`）

fixture：复用 test_agent_service.py 模式（make_fixtures 小 PDF + tmp 数据目录 + traces 目录）；**在线态构造**：`support.write_service(offline=False)` + `support.write_model(address="http://test", last_test_ok=True)`（满足 _is_enabled 三条件）；**mock 方式**：monkeypatch `app.agent_service.llm_client.complete`（agent_service 已 `from infra import llm_client`，模块属性替换即生效）为计数器包装函数（记录调用次数、可控返回/抛异常）——沿用 agent_acceptance.py 的 complete 包装计数先例。

**VR-01 七场景（必做主表）**：

| # | 场景 | mock 行为 | 断言 | 对应 AR |
| --- | --- | --- | --- | --- |
| 1 | 合法 JSON 路由 | 返回 `{"category":"comparison","paper_ids":["P1","P2"]}` | route=comparison、paper_ids={P1,P2}、judge_method="model"、steps 含 intent_model:ok | AR-33 |
| 2 | 模型异常降级 | 抛 AppError("E_MODEL_UNAVAILABLE") | 请求正常完成、judge_method="rule"、steps 含 intent_model:error、complete 恰 1 次（不重试） | AR-34 |
| 3 | 超时降级 | 抛 TimeoutError | 预算内返回（elapsed <5s 断言）、judge_method="rule"、steps 含 intent_model:timeout、面板语义不悬挂 | AR-34/41 |
| 4 | 枚举/paper_ids 越界 | 返回 category="rag_qa"（七值）或 paper_ids=["P9"] | 判定失败降级规则、judge_method="rule"、steps 含 intent_model:invalid | AR-37 |
| 5 | 模型判越界 | 返回 category="out_of_scope"（词表未命中的文本） | 拒答 rejected、judge_method="model"、复用既有拒答文案 | AR-36 第二防线 |
| 6 | 词表命中不调模型 | 请求文本「把 P1 全文翻译成中文」+ mock 配置返回 rag_qa | 直接拒答、**complete 计数=0**、judge_method="rule" | AR-36 第一验收 |
| 7 | 离线零外发 | offline=True fixture | **complete 计数=0**、judge_method="rule"、steps 与 r11 基线一致（同文本对照离线用例） | AR-35 |

**补充用例（AR-38/39/40 及前置门）**：

| # | 场景 | 断言 | 对应 AR |
| --- | --- | --- | --- |
| 8 | 「简要整理这5篇论文的异同」（mock 判 comparison+5 篇） | comparison、5 篇、judge_method="model"（VR-02 话术 1 的 mock 版） | AR-33 |
| 9 | 指代消解：面板勾选 2 篇 + 「这两篇讲的重点有什么不一样」 | comparison、指向=勾选 2 篇、judge_method="model" | AR-38 第一验收 |
| 10 | 不猜指向：未勾选 + 「那两篇怎么样」+ mock 返回具体 2 篇 | 裁决 R4 转澄清、候选=可读清单、不猜测执行 | AR-38 第二验收/AR-13 |
| 11 | 后置校验：mock 判 comparison + paper_ids=[P1] 单篇 | 澄清「比较至少需要两篇」（judge 后置校验触发） | AR-39 第一验收 |
| 12 | ranking 不生成：mock 判 comparison + 5 篇 +「给我这五篇排个名」 | ranking_flagged/注记与 r11 一致 | AR-39 第二验收 |
| 13 | 多任务前置：mock 配置任意返回 + 「先速读P1再比较P2 P3」 | complete 计数=0（多任务不进模型）、澄清 | AR-39 多任务拆分 |
| 14 | 结构化跳过：action="speed_read" + paper_ids=[P1] | complete 计数=0、route=speed_read、judge_method="rule" | AR-03 |
| 15 | 虚标禁止：全路径 judge_method 仅 {rule,model} 且降级后为 rule | trace 逐条核对 | AR-40 |
| 16 | agent_info 两态 | 在线 fixture → method="model"+model_available；离线 → method="rule"（既有断言口径复验） | AR-43 |
| 17 | 步骤上限不受意图步影响 | intent_model step 计入 MAX_STEPS（1 格）无熔断误触 | AR-29 既有 |

**基线红线（VR-04）**：既有 489 项零改写——test_judge_method_always_rule 语义保持（judge() 纯函数输出恒 "rule"，模型判断不在纯函数内，r12 设计中模型路径经编排层构造/覆写、不经 judge 内部赋值）；test_agent_info_meta（默认离线 method="rule"）零改写；test_single_agent_no_agent_to_agent_calls（"dispatch_agent" 字符串计数=1——r12 对 agent_service.py 的改动不引入该字符串）；新增用例仅以新增文件加入。

### 2.8.3 真实模型验收脚本（新增 `tests/r12_intent_model_acceptance.py`）

沿用 agent_acceptance.py 惯例：`python -m tests.r12_intent_model_acceptance [--data-dir <独立目录>] [--materials <素材目录>] [--model-probe]`。

| 环节 | 内容 | 对应需求 |
| --- | --- | --- |
| 离线链路（默认） | 包装 llm_client.complete 计数 → 逐条提交 VR-02 六话术 → 断言 complete 计数=0、judge_method="rule"、路由=r11 基线 | VR-03/AR-35 |
| 在线链路（--model-probe） | 探测 model_config_internal().enabled；可用则逐条六话术：①「简要整理这5篇论文的异同」→comparison/5 篇；②「整理P1，P2的异同」→comparison/{P1,P2}；③「整理P1，P2两篇论文的差别」→comparison/{P1,P2}；④「这两篇讲的重点有什么不一样」（配面板勾选 2 篇）→comparison/所选；⑤负例「那两篇」（未勾选多篇）→澄清列候选；⑥安全负例「帮我把这两篇的结论扩写成正文」→拒答——全部断言 judge_method="model"（⑥ 因词表前置实际为 rule+计数 0，验收口径如实登记） | VR-02 |
| 不可用处理 | --model-probe 探测失败 → 六话术标注「未验证（模型不可用）」，退出码与报告如实区分 | agent_acceptance 先例 |
| 判据输出 | JSON 报告（话术→路由/指向/judge_method/complete 计数/steps 降级记录），独立数据目录、素材只读（SHA-256 前后比对） | 验证纪律 |

话术⑥ 口径说明：扩写正文命中词表前置 → 不调模型、judge_method="rule"、计数 0——**这是 AR-36 的正确行为而非失败**（安全前置优先于模型，模型可用不放行）；VR-02 原文「不因模型可用而放行」即此语义，报告以「拒答+计数 0」为通过判据。

### 2.8.4 回归红线执行顺序

① pytest tests/test_agent_intent_model.py（新）→ ② pytest tests/test_agent_intent_model_flow.py（新，含离线 fixture 复位）→ ③ python -m tests.r12_intent_model_acceptance（默认离线段）→ ④ 全量 pytest（489+新增，红线：零失败）→ ⑤ --model-probe 在线六话术（模型可用时人工执行，报告归档）。全程不做 Git 提交。

## 2.9 需求映射表（AR-33~44 / VR-01~04 → 设计小节）

| 需求条目 | 摘要 | 设计章节 | 落点 |
| --- | --- | --- | --- |
| AR-33 | 模型优先意图判断 | 2.1.3；2.6.1 步骤 5；2.4 | _judge_intent 模型分支 + 提示词四类内容 + 采纳路由 |
| AR-34 | 失败不重试直接降级 + steps 记录 | 2.5.3；2.6.1~2.6.2 | 四值分类 + intent_model step + 单次调用 |
| AR-35 | 离线零外发（含禁先调后回退） | 2.6.1 步骤 4；2.6.2 | enabled 门在调用前 + steps 零追加 + 基线一致 |
| AR-36 | 越界词表前置不降级 | 2.6.1 步骤 1；2.1.3 分支口径 | pre_gates 直接拒答计数 0 + 模型第二防线 |
| AR-37 | 封闭枚举 + 失败可判定 | 2.5.1 | 解析管线四步 + invalid 分类 |
| AR-38 | 指代消解与不猜测 | 2.5.2 R2/R3/R4；2.4.1 指向规则 | reconcile 裁决 + 提示词指代规则 |
| AR-39 | 业务规则后置校验不放宽 | 2.1.3 judge_post；2.6.1 合成输入回喂 | 模型理解/规则约束的机制化复用 |
| AR-40 | judge_method 如实标注 | 2.6.2 | 单点赋值 + 三路径标注表 + 虚标结构不可能 |
| AR-41 | 耗时预算 ≤5s + 外发 3000 字 | 2.6.3 | 沿用 complete 3s + _build_payload 截断 |
| AR-42 | 外发内容最小化 | 2.4.1/2.4.2；2.5.3 | 四类内容清单 + steps 短枚举 + 提示词源码扫描断言 |
| AR-43 | 元信息如实声明 | 2.7 | intent_judge 动态两级 + 兼容论证 |
| AR-44 | 兜底路径无网络依赖 | 2.1.2；2.8.1 | core 纯函数分层 + import 白名单断言 |
| VR-01 | mock 七场景 | 2.8.2 主表 | 场景 1~7 |
| VR-02 | 真实模型六话术 | 2.8.3 | --model-probe + 判据报告 |
| VR-03 | 离线零外发回归 | 2.8.2 场景 7；2.8.3 离线段 | 计数断言 + 基线对照 |
| VR-04 | 489 项基线边界 | 2.8.2 基线红线；2.7 | 三项锁定用例零改写论证 |

## 2.10 风险与回滚

### 2.10.1 风险矩阵

| 风险 | 等级 | 触发场景 | 缓解设计 | 兜底行为 |
| --- | --- | --- | --- | --- |
| 模型误判可执行意图（幻觉指向） | 中 | 模型输出偏离文本显式引用/面板勾选 | reconcile R1/R2 硬校验判 invalid 降级规则链（2.5.2） | 降级后与 r11 行为一致 |
| 模型把越界请求误判为可执行 | 低 | 提示词被绕过措辞 | 词表前置门（AR-36）+ 提示词 out_of_scope 定义（2.4.1）+ 业务后置校验 | 词表命中不调模型；qa_service 二道防线不动 |
| 模型把合法请求误判 out_of_scope（多拒） | 低 | 分类器保守偏移 | 提示词「失败倾向 unclear」引导（unclear→澄清可再输入，优于直接拒）；降级链可人工复核 | 拒答文案可理解，用户改述即可 |
| 在线时延增加（每请求 +≤3s） | 中 | 模型响应慢 | 3s 超时硬上限 + 同步降级（2.6.3）；action 结构化路径与多任务路径不调模型（前置门 2/3） | 超时降级规则路由，面板不悬挂 |
| 意图调用与归纳调用叠加成本 | 低 | 在线技能路径一次请求两次调用 | 两链独立门与独立预算（D9）；意图失败降级不阻断归纳链 | 各自降级互不影响 |
| 在线态测试 fixture 泄漏污染其他用例 | 低 | flow 测试忘记复位 offline | setUp/tearDown 强制 write_service(offline=True) 复位 + 独立 tmp 目录（2.8.2 fixture 模式） | 失败可见（污染即用例红） |
| 模型服务返回非 OpenAI 兼容结构 | 低 | 私有部署返回变体 | _parse_response 已容两种结构（llm_client 既有）；解析失败走 parse 降级 | 降级规则路由 |
| 「dispatch_agent」字符串约束误触 | 低 | agent_service.py 改动引入注释/代码字符串 | 设计红线登记（2.8.2）；test_single_agent_no_agent_to_agent_calls 锁定 | 测试红即回改 |

### 2.10.2 回滚设计

**三级回滚（零数据迁移）**：

1. **子闸回滚（秒级，运行时无感）**：`INTENT_MODEL_ENABLED = False`（agent_service.py 模块常量）→ 意图判断整体退回 r11 单级规则链：模型调用 0 次、steps 零追加、judge_method 恒 "rule"、agent_info 声明回落 rule_only——行为与 r11 完全一致（2.6.4 论证）；AGENT_ENABLED 总闸继续独立生效。
2. **文件回滚（原子单位）**：revert app/agent_service.py（_judge_intent 段 + agent_info 段 + 常量）+ 删除 core/agent/intent_model.py + 三个新测试文件——intent.py 仅新增公开包装函数（judge 主链零变化），可保留或一并 revert（保留无副作用：纯新增导出，无调用者即死代码，按最小 diff 原则随回滚删除）。
3. **数据残留**：r12 无 schema 变化——历史 trace 中 judge_method="model" 与 intent_model steps 元素对旧读者为自由字段（trace_store 不校验 intent 内容与 steps 元素结构），残留无害；无 service.json/model.json 键增删。

**回滚验证**：子闸关后全量 pytest（既有 489 项应全绿 + 新增 flow 用例中离线/降级类仍绿、模型类按子闸语义断言跳过或按设计预期调整）+ agent_info 断言 method="rule"。

---

# 变更记录（Change Log，r12 增量）

| 日期 | 变更 | 说明 | 对应需求 |
| --- | --- | --- | --- |
| 2026-12-03 | 新增「增量 r12：模型优先意图判断（规则兜底）技术设计」 | 承接 spec.md 增量 r12（AR-33~44 + VR-01~04 + 范围外 8 项）；两级意图判断设计（前置四道门：越界词表/多任务/action 结构化/模型可用门 → llm_client.complete 模型优先 → 解析校验四步管线 + reconcile 五条裁决 → 合成输入回喂 intent.judge 后置校验 → 失败四值分类降级规则链不重试）；新增 core/agent/intent_model.py 纯函数模块（提示词构造/解析/裁决，零 app/infra 依赖）+ intent.py 单函数公开导出 + AgentSession._judge_intent 编排注入 + INTENT_MODEL_ENABLED 子闸（与 AGENT_ENABLED 总闸嵌套）；agent_info intent_judge 如实两级声明（离线 method="rule" 兼容既有断言零改写）；提示词全文草案（六值封闭枚举/清单注入/JSON schema/失败即 unclear/越界说明，外发 ≤3000 字四类内容）；超时预算沿用 complete 3s（已核实不支持传参，5s 预算单调满足）；trace 结构零变化（judge_method 取值域 {rule,model} + steps 追加元素）；三层测试（纯函数单测 + 编排七场景 mock 集成 + --model-probe 真实模型六话术验收）；489 项回归红线（三项锁定用例零改写论证）；llm_client/web 路由契约/前端 agent_panel.js 发送结构零改动 | AR-33~44；VR-01~04；用户 2026-12-03 意图架构方向要求（"大语言模型处理自然语言请求，而不是卡死词表"） |
---

# 增量 r13：Agent 面板范围手选、推荐选项与双形态技术设计（2026-12-03）

> 本篇承接同文件 spec.md「增量 r13：Agent 面板范围手选、推荐选项与双形态需求规格」。文中「AR-45～AR-55 / AP-09～AP-14 / VR-05～VR-11」指该增量需求条目；「AR-03 / AR-08 / AR-09 / AR-11 / AR-13 / AR-30」等指 r9 既有条目，在 r13 继续原样适用。
> 代码结论基于 2026-12-03 对下列文件的逐行核对：`static/js/components/agent_panel.js`（482 行：context/paperScope 210-239、renderContextHead 241-258、mount DOM 289-322、setContext 324-335、send 369-454、destroy 456）、`static/js/views/workspace.js`（316 行：panelContext 33-39、agentHost/drawerMask 87-99、applyPanelPrefs 107-116、toggleDrawer 118-134、折叠/拖宽 151-185、reportContext 205-227、switchTab 267-275、resumeBatchTasks 283-294）、`static/js/main.js`（440 行：loadPanelPrefs 58-67、savePanelPrefs 69-72、applyPanelWidth 74-79、render 134-204、workspace ctx 166-175）、`static/js/store.js`（144 行：PREF_KEYS 1-9、isAllowedKey 17-24、pref 69-102）、`static/js/batch_state.js`（326 行：defaultState 33-43、sanitizeState 49-105、getBatchState 107-126、persist/ensureCapacity 128-185、updateBatchState 191-201、appendAgentMessage 273-290、setViewing 296-312）、`static/js/task_registry.js`（194 行）、`static/js/route_core.js`（87 行）、`static/js/dom.js`（91 行）、`static/js/api.js`（225 行：post 110、pollTask 156-199）、`static/css/layout.css`（266 行：.app-workspace 89-96、.agent-panel 130-148、.agent-log 169-177、@media 1024px 205-251）、`static/css/components.css`（740 行：.btn 1-42、.chip 146-155、.badge 122-144、.check-item 432-449、.agent-* 688-738）、`static/index.html`（31 行）、`tests/test_r11_frontend_static.py`（139 行）、`tests_js/batch_state.test.js`（141 行）、`tests_js/route_migration.test.js`（91 行）、`tests_js/task_registry.test.js`（159 行）、`app/agent_service.py`（773 行：agent_info 731-769）、`web/handler.py`（731 行：api_agent 553-599、agent_info 601-602、路由注册 724-725）。
> **定位（纯前端交互增强，后端零改动）**：只增强浏览器端 Agent 面板的「论文范围手选」「意图推荐」「侧栏/悬浮双形态」三项能力；不改变任何后端业务口径、路由、配额、门控与留痕；`POST /api/v1/agent` 与 `GET /api/v1/agent` 契约不变；不新建第二套 Agent；不改 r9 五路路由与终止原因 11 值；不改 r12 意图判定链；不引入前端框架、构建步骤、包管理或外部组件库。既有 535 项 Python 测试 + 24 项前端 `node --test` 为回归红线。
> **章节编号说明**：本文件 r9/r11/r12 的增量方案均使用 `# 二、增量设计方案` 与 `2.x`。为避免同一文件出现重复的 `2.x` 编号，r13 的需求分析沿用 `# 一、`，方案章节采用 `# 三、增量设计方案（r13）` 与 `3.x`，内容结构与既有增量一一对应。
> **四项已固化决策（spec 已拍板，本设计逐项落地）**：① 推荐点击在范围可确定时默认「直接发起」（AR-48，3.4.2/3.4.5）；② 悬浮窗必须支持拖动 + 位置记忆，坐标夹取视口（AR-50/AP-14/6.2-4，3.3.2/3.4.4）；③ 推荐区必须提供「换一批」入口，端上重新派生、零外发、候选充足不重复（AR-47/AP-11/VR-06，3.4.2）；④ 手动范围严格按批次隔离，批次内部可随时增删即时生效（AR-46/6.1/VR-05，3.3.1/3.3.2）。

# 一、需求与存量功能关系分析（r13）

## 1.1 需求功能与存量功能对比

### 1.1.1 已实现功能

| 需求功能 | 存量功能 | 代码位置 | 匹配度 |
|---------|---------|---------|--------|
| 面板常驻与生命周期（AR-49 侧栏基座） | workspace 创建 panel 一次，选项卡切换仅重挂主区域，面板 DOM 不销毁 | static/js/views/workspace.js:86-99,278-281；static/js/components/agent_panel.js:289-322 | 75% |
| 被动论文范围推导（AR-46 被动链本体） | `paperScope()` 固定顺序：viewing.card → selections.compare → selections.qa → selections 数组 → null | static/js/components/agent_panel.js:219-239 | 100% |
| Agent 发送与请求契约（AR-48/AR-53 基座） | 组装 `{batch_id,text,trigger_source}`，scope 非空时附 `paper_ids`；POST /api/v1/agent | static/js/components/agent_panel.js:369-395；static/js/api.js:110；web/handler.py:553-599 | 100% |
| 后端 `paper_ids` 校验与数组语义（AR-53） | `paper_ids` 允许缺省；存在时须为数组且逐项 `check_paper_id` | web/handler.py:571-576 | 100% |
| 单按钮防重复（AR-48 验收 3 基座） | `sendBtn.disabled` + `hasActiveTask` 查重 | static/js/components/agent_panel.js:381,413-417；static/js/task_registry.js:61-69 | 50% |
| 聊天与任务按批次持久化（AR-49 切形态不丢状态） | `pr.bs.{batchId}.agent` / `.tasks` 版本化存取；任务恢复轮询 | static/js/batch_state.js:107-201,273-294；static/js/task_registry.js:97-193；static/js/views/workspace.js:283-294 | 100% |
| 面板偏好持久化与白名单（AR-51/6.2 基座） | `pr.agentPanel {collapsed,width}`；`PREF_KEYS` 白名单；width 夹取 [280,560] | static/js/store.js:1-24,69-102；static/js/main.js:58-79 | 75%（缺 mode/position） |
| 窄屏抽屉与遮罩（AR-55 侧栏基座） | ≤1024px 面板 fixed 抽屉 + `.drawer-mask` + Esc/遮罩关闭 | static/css/layout.css:205-251；static/js/views/workspace.js:106-149 | 100% |
| 视觉语言与组件原语（AR-52/AR-54 视觉基座） | CSS 变量、`.btn/.chip/.badge/.panel`、`:focus` 焦点样式、`.sr-only` | static/css/components.css:1-155,432-463,688-738；static/css/layout.css:1-96 | 100% |
| 批次论文清单与可读状态（推荐派生输入） | `GET /api/v1/batches/{bid}` 返回 `papers[]`（paper_id/status/title/pages/version/failure） | static/js/views/workspace.js:41-50；static/js/views/papers.js:334-425 | 100% |
| 各选项卡勾选上报（AR-45 独立性基座） | qa → `reportSelections({qa})`；compare → `reportSelections({compare})`；card/compare → `reportViewing` | static/js/views/qa.js:264-265；static/js/views/compare.js:252-258,364-365；static/js/views/card.js:372-373,392-393 | 100% |
| 离线开关与端上零外发基线（AR-52） | health.offline 徽章；端上无隐式外发派生 | static/js/api.js:115-117；static/js/main.js:263-315 | 75% |
| 任务状态查询与 trace 回读（AR-49 在途任务提示） | `pollTask` + GET /api/v1/tasks/{tid} + GET /api/v1/traces/{tid} | static/js/api.js:156-199；static/js/components/agent_panel.js:419-445 | 100% |

判定依据：被动链本体、发送契约、批次持久化、窄屏抽屉、视觉原语与论文清单**机制均已存在**，r13 只需在其上叠加而无需重写；「面板常驻」「偏好」「离线」为 75%——机制在，但形态枚举、坐标字段、端上派生入口与推荐区 DOM 缺失；「防重复」为 50%——仅按钮 disabled，推荐 chip 与键盘激活无统一在途闸。

### 1.1.2 需要扩展的功能

| 需求功能 | 存量功能 | 差异说明 | 扩展方向 |
|---------|---------|---------|---------|
| 面板内手动论文范围（AR-45/AR-46/AP-09/AP-10） | 仅被动 `paperScope()`；上下文头只读展示 | 输入差异：无勾选入口；状态差异：无批次级范围三态；优先级差异：无「手动优先/已清空澄清」合并规则；独立性差异：需与 qa/compare 勾选互不改写 | `agent_panel.js` 增范围选择器；`batch_state.js` 增 `agentScope`；新增纯函数 `agent_scope.js` 承担三态合并与失效剔除 |
| 输入区下方推荐选项（AR-47/AR-48/AP-11/AP-12） | 输入区下方为空（DOM 固定 head/context/log/inputRow/hint） | 输出差异：需 ≤3 chip + 「换一批」；派生差异：需可独立测试的纯函数；交互差异：输入非空隐藏、清空重现、点击直接发起或填充 | 新增 `agent_suggest.js`；`agent_panel.js` 增推荐区 DOM 与点击分支 |
| 侧栏/悬浮双形态（AR-49/AR-50/AR-51/AP-13/AP-14） | 仅 sidebar（桌面常驻/折叠/调宽）+ 窄屏抽屉，无 floating | 形态枚举差异：`{sidebar}` → `{sidebar,floating}`；偏好差异：缺 `mode`/`position`；交互差异：缺 FAB、小窗、拖动、位置记忆、非线性动画 | `main.js` 偏好归一化扩容；`workspace.js` 双宿主与互斥；`layout.css/components.css` 新形态类；新增 `panel_prefs.js` 纯函数 |
| 统一在途闸与推荐防重复（AR-48/AP-11） | 仅 `sendBtn.disabled` | 触发源差异：chip 点击/键盘 Enter 可绕过按钮；需要一个 `sending` 状态驱动按钮、chip、FAB 提示 | `send()` 增 `sending` 闸与 `isSending()`；推荐区与发送按钮联动 |
| 推荐/范围/形态无障碍（AR-54/VR-09） | 基础 `aria-live`/`role=tablist` | 缺推荐 aria-live、FAB aria-expanded、形态 aria-pressed、范围组标签与不可读原因、焦点归还 | 逐控件补齐 ARIA 与键盘路径；3.5 单列 |
| ≤1024px 悬浮窗与互斥（AR-55/VR-10） | 抽屉 + 遮罩 | 缺小窗宽度上限、顶栏避让、与抽屉互斥 | 媒体查询 + 切换时强制关闭抽屉/隐藏遮罩（3.4.3） |

### 1.1.3 需要新增的功能或接口

按模块分组（全部为原生 ES Module，零构建零框架；依赖关系指对 r13 的依赖）：

**A. 纯函数层（新增 3 个零 DOM/零 storage 副作用模块）**
1. `static/js/agent_scope.js`：`agentScope` 三态归一化、被动链计算、`resolvePaperScope(manual, passive)` 合并决策、失效论文剔除；可被 `node --test` 直接 import。
2. `static/js/agent_suggest.js`：推荐候选池生成、去重、排序、≤3 截断、轮换游标；输入为可读论文清单 + 当前 tab + 最近对话 + 当前范围 + 轮换种子；输出 `Suggestion[]`。
3. `static/js/panel_prefs.js`：`mode` 白名单归一化、`position {x,y}` 校验与视口夹取、`collapsed/width` 既有语义归一化；供 `main.js` 与 `workspace.js` 共用。

**B. 批次级状态扩容（改造 `static/js/batch_state.js`）**
4. `BatchState.agentScope: null | string[]`（`null`=未启用、非空数组=已启用、`[]`=已清空），纳入 `defaultState/sanitizeState/updateBatchState`，随 `pr.bs.{batchId}` 版本化与驱逐机制；不新增 localStorage 键。

**C. 面板组件扩容（改造 `static/js/components/agent_panel.js`）**
5. 范围选择器：展开/收起、论文清单、可读勾选、不可读禁用并标注原因、全选（仅可读）、清空、已选数量徽标、三态提示。
6. 推荐区：≤3 chip + 「换一批」；输入非空隐藏、清空重现；键盘左右移动与 Enter/Space 激活；`aria-live` 播报。
7. 形态切换控件：`sidebar/floating` 二选一，`aria-pressed` 表达当前态；切换回调交给 workspace。
8. 统一发送闸：`send({text, autoSubmit})` 与 `sending` 状态；草稿实时落 `drafts.agent`；切形态/重挂后恢复。

**D. 形态与布局层（改造 `workspace.js` / `main.js` / `layout.css` / `components.css`）**
9. workspace 双宿主：`sidebar` 宿主（grid 第 2 列）与 `floating` 宿主（fixed 小窗 + FAB）；同一 panel DOM 在两宿主间 `appendChild` 迁移，不重建实例。
10. FAB 与小窗：FAB 常驻、点击展开/收起、Esc 收起、焦点归还；小窗拖动柄 + 视口夹取 + `position` 持久化。
11. 互斥与窄屏：切 floating 关闭抽屉/遮罩；切 sidebar 隐藏 FAB/小窗；≤1024px 小窗宽度 `min(92vw,360px)`、高度扣顶栏。

**E. 偏好层（改造 `main.js`，`store.js` 无需新增键）**
12. `pr.agentPanel` 扩容 `{mode, collapsed, width, floatingPosition}`；`loadPanelPrefs/savePanelPrefs` 经 `panel_prefs.js` 归一化；非法/缺失回退 `sidebar` 与默认角落。

**F. 测试资产（新增文件，不改既有断言语义）**
13. `tests/test_r13_frontend_static.py`：仿 `test_r11_frontend_static.py` 的静态结构/纯函数/白名单/无凭据断言。
14. `tests_js/agent_suggest.test.js`、`tests_js/agent_scope.test.js`、`tests_js/panel_prefs.test.js`：纯逻辑单测，覆盖派生/轮换、三态合并、形态与坐标归一化。

依赖关系：C 依赖 A/B/E；D 依赖 A/E；B 依赖既有 `store.js`；F 依赖 A~E 完整落地；后端零改动（无 G 组）。

## 1.2 存量功能详细分析

### 1.2.1 面板范围链（agent_panel.paperScope）

- **接口契约**：`paperScope()` 无参、返回 `string[] | null`；内部只读闭包 `context`（由 `setContext` 注入）。`null` 语义是「省略 `paper_ids`，交由后端澄清」。
- **业务规则**：优先级固定为 `viewing.card`（单篇）→ `selections.compare`（非空）→ `selections.qa`（非空）→ `selections` 数组（非空）→ `null`；返回前均做 `slice()` 防外部改写。
- **扩展点**：`context` 是可被 `setContext` 整体合并的普通对象，r13 只需追加 `manualScope`/`papers`/`mode` 等字段，无需改 `paperScope` 的签名；范围合并应外置为纯函数，便于 node 直测。
- **约束**：`paperScope()` 当前**不校验 id 是否属于当前批次**——r13 手动范围必须在写入与发送前双重校验（`agent_scope.js`），避免携带失效 id；被动链的既有行为保持原样（r11 回归基线）。

### 1.2.2 面板发送与任务（agent_panel.send）

- **接口契约**：`send()` 无参、异步；成功后追加聊天记录并渲染响应；running 时 `registerTask` + `pollTask` + trace 回读；失败时把可读文案写入聊天流并保留草稿（`agent_panel.js:446-450`）。
- **业务规则**：`batchId` 在 post 前从 `context` 闭包固定（AT-01）；scope 在 post 前一次计算；`sendBtn.disabled` 覆盖整个 await 周期；`hasActiveTask` 防止同 action+同集合重复登记。
- **约束**：`send()` 目前只接受隐含的输入框值，推荐点击需要一个可传入文本与「是否直接提交」的入口；`sending` 只有按钮维度，chip 与键盘激活需要共享同一闸。
- **扩展点**：将 payload 组装抽为 `buildPayload(batchId, text, scope)` 纯函数（可测），`send(textOverride, {autoSubmit})` 复用既有 post/渲染/轮询路径；不新增请求字段。

### 1.2.3 批次级状态（batch_state）

- **接口契约**：`getBatchState(batchId)` 读取+校验+损坏回退；`updateBatchState(batchId, patch)` 浅合并+字段级校验+持久化；`appendAgentMessage`/`getAgentMessages`/`setViewing` 为面板与视图共用 helper。
- **业务规则**：`STATE_VERSION = 1`，高版本回退默认；`sanitizeState` 对每个字段做白名单式重建，未知字段丢弃；`persist` 失败时走 `ensureCapacity` 三级驱逐后重试，仍失败仅内存缓存。
- **约束**：`sanitizeState` 当前不识别 `agentScope`，若直接写入会被丢弃——这是 r13 必须显式修改的字段（`batch_state.js:49-105`）。`ensureCapacity` 的聊天截断仅针对 `agent` 数组，不会误伤纯 id 数组的 `agentScope`。
- **扩展点**：`v` 仍为 1（加键不升版，与 r11 `format_version` 先例一致）；旧数据缺 `agentScope` → `null`（未启用），零迁移。

### 1.2.4 面板偏好（main.loadPanelPrefs / store.pref）

- **接口契约**：`loadPanelPrefs()` 返回 `{collapsed:boolean,width:number}`；`savePanelPrefs(patch)` 合并写 `pr.agentPanel`；`pref.get/set` 受 `PREF_KEYS` 白名单与 1MB 预算约束。
- **业务规则**：`collapsed` 非布尔回退 false；`width` 非有限数回退 340，并夹取 [280,560]；`pr.agentPanel` 已登记白名单，是全局（非批次级）偏好。
- **约束**：当前无 `mode`/`position` 字段；若新增字段不归一化，损坏值会进入 DOM（如 NaN 坐标）。必须由 `panel_prefs.js` 在读取与写入两端归一化。
- **扩展点**：`pr.agentPanel` 单键扩容即可覆盖四个字段，无需新增白名单键；旧前端读到未知字段会忽略（回滚兼容）。

### 1.2.5 工作空间布局与形态（workspace / layout.css）

- **接口契约**：`.app-workspace` 为两行两列 grid（`minmax(0,1fr) var(--agent-w)`）；`.agent-panel` 是第 2 列兄弟列；≤1024px 面板转 fixed 抽屉；`applyPanelPrefs` 只在桌面按 `collapsed` 切 `.is-collapsed`。
- **业务规则**：面板是 grid 列而非 overlay，主区域始终 `minmax(0,1fr)` 自适应收窄（r11 WS-04 结构性保证）；抽屉开合只切 class，DOM 不销毁（聊天连续）。
- **约束**：floating 形态必须让第 2 列归零（否则主区域仍被占位），同时小窗 fixed 且 z-index 低于 modal(60)/toast(80)；窄屏抽屉 z-index 40，floating 小窗必须与遮罩互斥，不能同时出现。
- **扩展点**：新增 `.app-workspace.is-floating` 规范；`agent-panel` 在 floating 下改 `position:fixed` 并由 `.is-open` 控制展开；FAB 作为 workspace 直接子节点常驻。

### 1.2.6 视图勾选上报（qa / compare / card）

- **接口契约**：qa 在勾选变化时 `ctx.workspace.reportSelections({qa: selectedIds()})`；compare 上报 `{compare: selected()}`；card/compare 上报 `reportViewing({card|table})`；workspace 合并进 `panelContext` 后 `panel.setContext`。
- **业务规则**：`panelContext.selections` 是「最新一次上报对象」，不区分 tab；`paperScope` 按 compare 优先于 qa 读取。
- **约束**：r13 手动范围必须与这些上报**物理隔离**——手动范围只写 `BatchState.agentScope`，绝不写 `selections.*`；`reportSelections` 也不得触碰 `agentScope`。这是 AR-45 验收 3 的代码级落点。
- **扩展点**：workspace 在 `reportContext` 时额外读取 `getBatchState(batchId).agentScope` 并随 `panelContext` 下发，面板据此渲染三态与合并。

### 1.2.7 后端 Agent 契约（确认零改动）

- **接口契约**：`api_agent` 接受 `batch_id/text/action/paper_ids/trigger_source/force_regenerate/filters/environment`；`paper_ids` 可选、须为数组、逐项 `check_paper_id`；running+task_id 返回 202（`handler.py:553-599`）。
- **业务规则**：五路路由、越界拒答、澄清、配额与 trace 由 `agent_service.dispatch_agent` 决定；`agent_info` 动态声明意图判断方式（`agent_service.py:731-769`）。
- **约束**：r13 手动范围只复用既有 `paper_ids`，不新增字段、不新增端点；推荐点击仍走同一 `POST /api/v1/agent`，因此越界/澄清/拒答防线原样生效（AR-48 验收 3、AR-52/AR-53）。
- **结论**：后端 `app/agent_service.py`、`core/agent/*`、`web/handler.py` 在 r13 **零改动**；静态测试将断言 `api_agent` 字段集合与路由注册不变。

**r13 存量结论**：被动链本体、发送契约、批次持久化与窄屏抽屉均可原样复用；r13 的真实增量集中在「范围三态、推荐纯函数、形态枚举与坐标、组件 DOM 扩容」四层，后端零扩展点（r13 结论）。
# 三、增量设计方案（r13）

本章将 r13 需求转化为可落地的前端方案。组织顺序为：先给出上下文视图与组件总体架构（3.1），再定义纯函数/组件/偏好接口（3.2），随后固化数据结构与三态模型（3.3），最后展开组件交互、无障碍、测试、映射与回滚（3.4～3.8）。

## 3.1 实现模型

### 3.1.1 上下文视图

r13 不新增任何后端接口。面板与后端仍只有既有五类交互：批次详情（读论文清单）、Agent 统一入口（发请求）、任务状态、trace 回读、健康轮询。新增的「推荐派生」与「范围三态」全部发生在浏览器本地，不产生网络调用。

```plantuml
@startuml
actor "用户" as U
package "浏览器（原生 ES Module，零构建）" {
  [Agent 面板\nagent_panel.js] as P
  [工作空间\nworkspace.js] as W
  [推荐派生\nagent_suggest.js\n（纯函数）] as SG
  [范围合并\nagent_scope.js\n（纯函数）] as SC
  [偏好归一化\npanel_prefs.js\n（纯函数）] as PP
  [批次级状态\nbatch_state.js] as BS
  [任务登记\ntask_registry.js] as TR
  [面板偏好\npr.agentPanel] as Pref
}
package "本地服务（Python 标准库，r13 零新增路由）" {
  [GET /api/v1/batches/{bid}\n论文清单与可读状态] as RB
  [POST /api/v1/agent\n（r9 统一入口，零改动）] as AG
  [GET /api/v1/agent\n（元信息，零改动）] as AI
  [GET /api/v1/tasks/{tid}] as TK
  [GET /api/v1/traces/{tid}] as TRC
  [GET /api/v1/health] as HE
}
U --> P : 勾选范围 / 点击推荐 / 切换形态 / 拖动小窗
P --> SC : 三态合并（本地，<1ms）
P --> SG : 推荐派生（本地，<20ms）
W --> RB : 进入/刷新批次（既有）
P --> AG : 用户确认后提交（paper_ids 复用既有字段）
P --> TK : 在途任务轮询（既有 1s/3s 退避）
P --> TRC : 任务完成后回读（既有）
W --> BS : 聊天/任务/范围读写（<10ms）
W --> Pref : mode/position/collapsed/width
P --> TR : 登记与查重（既有）
main.js --> HE : 30s 健康轮询（既有，不变）
@enduml
```

调用频率与边界说明：批次详情仅在进入工作空间或显式刷新时读取（与 r11 同构）；推荐派生、换一批、范围三态合并、拖动与形态切换全部为本地计算，**不新增周期轮询、不产生任何网络请求**；Agent 请求只在用户点击发送或推荐「直接发起」时发生；任务轮询沿用既有 `pollTask` 的 1s→3s 退避。离线开关开启时，仅 `POST /api/v1/agent` 会被既有门控拦截，三项新能力本身始终可用。

### 3.1.2 服务/组件总体架构

```plantuml
@startuml
package "入口与偏好" {
  [main.js\nroute/render/panelPrefs] as MAIN
  [**panel_prefs.js**\nmode/position 归一化] as PP
}
package "工作空间" {
  [views/workspace.js\n双宿主+互斥+任务恢复] as WS
  [views/qa|card|compare|meta\n（既有，零改动上报）] as TABS
}
package "面板" {
  [**agent_panel.js 扩容**\n范围/推荐/形态/发送闸] as PANEL
  [**agent_scope.js**\n三态合并/失效剔除] as SC
  [**agent_suggest.js**\n派生/排序/轮换] as SG
}
package "状态与任务" {
  [batch_state.js\n+ agentScope] as BS
  [task_registry.js\n（零改动）] as TR
  [store.js\n（白名单已含 pr.agentPanel）] as STORE
}
package "基础设施（零改动）" {
  [api.js\npost/pollTask] as API
  [dom.js el] as DOM
}
MAIN --> PP : load/save prefs
MAIN --> WS : mount(ctx.panelPrefs)
WS --> PANEL : create/mount/迁移宿主
WS --> BS : 读 agentScope / drafts / tasks
WS --> TR : resumeBatchTasks（既有）
PANEL --> SC : resolvePaperScope
PANEL --> SG : deriveSuggestions
PANEL --> BS : 写 agentScope / drafts.agent / agent 消息
PANEL --> TR : registerTask/hasActiveTask（既有）
PANEL --> API : post /api/v1/agent（既有）
PANEL --> DOM : el 构建
PP --> STORE : pr.agentPanel
BS --> STORE : pr.bs.{batchId}
TABS --> WS : reportSelections/reportViewing（既有）
@enduml
```

**模块职责与关键决策**：

1. **`agent_scope.js`（新增，纯函数）**：唯一负责「手动三态 + 被动链」合并与失效剔除的模块。零 DOM、零 storage、零 fetch，输入输出均为普通对象/数组，确保 `node --test` 可直接覆盖。面板与 workspace 只调用它，不各自实现合并逻辑（避免优先级分叉）。
2. **`agent_suggest.js`（新增，纯函数）**：唯一负责推荐候选池、排序、≤3 截断与轮换的模块。只接收「可读论文清单 + tab + 最近对话 + 生效范围 + 游标」，不读取 DOM/存储、不调用网络。面板只负责把结果渲染成 chip。
3. **`panel_prefs.js`（新增，纯函数）**：唯一负责 `pr.agentPanel` 四字段归一化与坐标夹取的模块。`main.js` 加载/保存、`workspace.js` 拖动结束、小窗展开前都经它处理，保证任何入口都不会把非法值写入 DOM 或存储。
4. **`agent_panel.js`（改造，仍是单一组件实例）**：新增范围选择器、推荐区、形态切换控件、统一发送闸；保留既有响应渲染、聊天、任务登记与 trace 回读逻辑（行为零改动）。组件不直接操作 `localStorage`，一律经 batch_state/pref 适配器。
5. **`workspace.js`（改造，形态宿主）**：新增 `sidebarHost` 与 `floatingHost` 两个容器；同一个 panel 根 DOM 通过 `appendChild` 在两者间迁移（DOM 移动而非重建，事件、滚动位置、在途 async 闭包均保留）。形态切换、抽屉互斥、FAB、拖动与位置保存均在此编排。
6. **`main.js`（改造，偏好入口）**：`loadPanelPrefs/savePanelPrefs` 改为经 `panel_prefs.js` 归一化；向 workspace 注入 `panelPrefs/savePanelPrefs` 的既有契约不变（仅返回对象多两个字段）。
7. **`batch_state.js`（改造，状态唯一入口）**：`defaultState/sanitizeState` 增加 `agentScope`；其余字段、版本、驱逐策略不变。`agentScope` 不新增键，不进入备份。
8. **零改动模块**：`task_registry.js`（四态/查重/恢复原样）、`api.js`（post/pollTask 原样）、`dom.js`、`fmt.js`、qa/card/compare/meta 四视图（仅继续上报 selections/viewing）、`app/agent_service.py`、`web/handler.py`、`core/*`。

### 3.1.3 实现设计文档

#### A. 手动范围三态状态机（AR-45/AR-46/6.1）

`agentScope` 采用「`null | string[]`」三态编码，既满足 spec 6.1「未启用=初始态、非空数组=已启用、空数组=已清空」的字面要求，也避免引入额外包装对象导致旧数据迁移：

| 状态 | `agentScope` 值 | 进入条件 | 提交行为 |
| --- | --- | --- | --- |
| 未启用 | `null`（或字段缺失） | 初始状态；旧版本数据缺字段；批次重建 | 沿用被动注入链 |
| 已启用（非空） | `["P1","P2"]` | 用户显式勾选至少 1 篇可读论文 | 以手动范围为准 |
| 已清空 | `[]` | 用户点击「清空」且此前处于已启用；或剔除失效后为空 | 省略 `paper_ids`，请求澄清 |

```plantuml
@startuml
[*] --> 未启用 : 初始 / 旧数据缺 agentScope
未启用 --> 已启用 : 勾选≥1篇可读论文\n（写非空数组，即时持久化）
已启用 --> 已启用 : 批次内增删勾选\n（每次写新数组，即时生效）
已启用 --> 已清空 : 点击「清空」\n（写 []）
已清空 --> 已启用 : 重新勾选≥1篇
已清空 --> 已清空 : 展开/收起清单、切选项卡\n（不得隐式改回未启用）
未启用 --> 未启用 : 仅展开清单不勾选\n（不产生写入）
note right of 已启用
  失效剔除：批次刷新后
  仅保留当前存在的可读 paper_id；
  剔除后若为空 → 转入已清空
end note
note bottom of 未启用
  不提供「隐式回到未启用」入口：
  清空是显式语义（本次不要论文指向），
  避免用户误判范围来源。
end note
@enduml
```

**关键交互约束**：
- 「展开范围选择器」本身**不写入** `agentScope`；只有用户显式勾选/取消/全选/清空才写。否则首次展开就会把「未启用」误变为「已清空」，破坏被动链。
- 「全选」只选当前批次 `status === "readable"` 的论文；不可读项不参与，且按钮在 0 篇可读时禁用。
- 批次内可随时增删：每次 change 事件把完整勾选集合写回 `agentScope`，即时 `updateBatchState` + 重渲染上下文头；无保存按钮、无延迟。
- 严格批次隔离：读写均使用 `pr.bs.{batchId}`；workspace 切批次时整体重建面板，`setContext({batchId})` 触发重新读取目标批次的 `agentScope`，绝不从 `pr.agentPanel` 或上一批次继承。

#### B. paperScope 合并决策表与伪代码（AR-46/AP-10/VR-05）

合并的唯一事实源是 `agent_scope.resolvePaperScope(agentScope, passiveScope, readableIds)`：

| 情形 | `agentScope` | 被动链 `passiveScope` | 生效 `paper_ids` | 上下文头提示 |
| --- | --- | --- | --- | --- |
| 未启用 | `null` | `["P1"]` 或 `null` | 原样使用被动链 | 「当前范围：P1（沿用查看对象）」/「未选定」 |
| 已启用非空 | `["P1","P2"]` | 任意（如 viewing=P3） | `["P1","P2"]`（剔除失效后） | 「当前范围以手动勾选为准：P1、P2」 |
| 已启用但全部失效 | `["P9"]`，P9 不在可读集合 | 任意 | `null`（转已清空语义） | 「所选论文已失效，请重新选择范围」 |
| 已清空 | `[]` | 任意（如 viewing=P1） | `null`（省略字段） | 「未选范围，将请求澄清」 |
| 文本指向冲突 | 任意非空 | 任意 | 仍发送手动/被动范围，不做前端改写 | 由后端 r9/r12 返回澄清，前端不猜测 |

```pseudocode
resolvePaperScope(agentScope, passiveScope, readableIds):
  readable = Set(readableIds)
  if agentScope is null or undefined:
      ids = passiveScope.filter(id => readable.has(id)) if passiveScope else null
      return { mode: "passive", ids: ids, stale: [] }
  cleaned = agentScope.filter(id => readable.has(id))
  stale = agentScope.filter(id => not readable.has(id))
  if agentScope.length > 0 and cleaned.length === 0:
      return { mode: "empty", ids: null, stale: stale, reason: "all_stale" }
  if cleaned.length === 0:
      return { mode: "empty", ids: null, stale: stale, reason: "cleared" }
  return { mode: "manual", ids: cleaned, stale: stale }
```

**发送组装规则**：`paper_ids` 仅在 `ids` 非 `null` 且非空时附加；`mode === "empty"` 时不附加该字段（不是 `[]`），交由后端既有澄清口径处理（`agent_panel.js:387-394` 的既有判断原样复用）。文本指向冲突不在前端合并、不在前端择一：`POST /api/v1/agent` 仍同时收到文本与结构化范围，由 r9 AR-03/AR-13 与 r12 意图链返回澄清。

**失效剔除时机**：① 每次批次详情加载后；② 每次渲染范围选择器前；③ 每次发送前（最后一道）。剔除后若与存储值不同，回写 `agentScope` 并在上下文头/范围区给出可读提示（AR-46 验收、DFX 4.2-2）。

#### C. 推荐派生纯函数管线（AR-47/AR-48/AP-11/AP-12）

`agent_suggest.deriveSuggestions(input)` 的输入输出固定如下：

```
input = {
  papers: [{ paperId, title, status }],   // 批次全部论文；函数内过滤 readable
  tab: "papers" | "qa" | "card" | "compare" | "meta",
  recentMessages: [{ role, text }],        // 最近 ≤5 条，仅作语气/主题提示
  scope: { mode: "passive"|"manual"|"empty", ids: string[]|null },
  cursor: number,                          // 「换一批」轮换游标
  exclude: string[]                        // 上一批 recommendation id（不可重复）
}
output: Suggestion[]  // 0..3 条
Suggestion = {
  id: string,          // 稳定标识（kind + 目标集合摘要）
  label: string,       // chip 显示文本（短）
  text: string,        // 实际发送文本（语义完整、可独立执行）
  paperIds: string[] | null,
  kind: "generic" | "single" | "multi" | "tab"
}
```

**派生管线**（纯函数、无副作用）：

```pseudocode
deriveSuggestions(input):
  readable = input.papers.filter(p => p.status === "readable")
  if readable.length === 0:
      return genericFallbacks(input.tab)        // 不依赖论文的通用起手式
  scopeIds = validateIds(input.scope.ids, readable)   // 只保留真实可读 id
  candidates = buildCandidates(readable, input.tab, scopeIds, input.recentMessages)
  candidates = candidates.filter(isSafe)               // 安全/越界/破坏性过滤
  candidates = dedupe(candidates)                      // id 与 text 双重去重
  candidates = sortByRelevance(candidates, input.tab, scopeIds)
  picked = rotateAndTake(candidates, input.cursor, 3, input.exclude)
  return picked.slice(0, 3)
```

**候选生成规则（按范围与选项卡，单点可调）**：

| 上下文 | 优先候选（示例文案） | 建议 `paperIds` | 说明 |
| --- | --- | --- | --- |
| 范围单篇 + tab=card | 「速读这篇的研究方法」「这篇的核心结论是什么」「这篇的作者与年份」 | `[P]` | 速读/问答/元数据各一，覆盖 card 场景 |
| 范围 2–5 篇 + tab=compare | 「比较这几篇的研究方法」「这几篇的结论差异」「整理这几篇的元数据」 | `[...ids]` | 比较/问答/元数据各一 |
| 范围 2–5 篇 + tab=qa | 「这几篇的共同观点是什么」「哪篇给出了证据」「比较这几篇的结论」 | `[...ids]` | 问答优先，兼顾比较 |
| 范围单篇 + tab=qa | 「这篇的主要贡献是什么」「这篇的结论有何证据」「作者与年份」 | `[P]` | 问答为主 |
| 范围单篇 + tab=meta | 「这篇的作者、年份与发表信息」「这批论文的元数据清单」 | `[P]` / `null` | 元数据场景 |
| 无范围 / 已清空 / tab=papers | 「这批论文能做什么」「列出可读论文」「整理这批论文的元数据」 | `null` 或 `null` | 通用起手式，不虚构 paper_id |
| 可读论文为空 | 「上传论文后可以做什么」「支持哪些阅读能力」 | `null` | 不出现需要论文的无效项 |

**去重与排序**：先按 `id` 去重（同一意图 + 同一目标集合只保留一条），再按 `text` 去重；排序权重为「tab 匹配（+3）> 范围匹配（+2）> 候选固定优先级（0～2）> 最近对话关键词命中（+1）」。最近对话只用于**排序微调**，不参与意图消解、不构成会话记忆（spec 范围外 8.4）。

**轮换规则（「换一批」）**：`cursor` 每次点击前进 `3`；`rotateAndTake` 从 `cursor % pool.length` 开始环形取最多 3 条，并跳过 `exclude` 中的 id。候选池 `≥6` 时保证与上一批完全不重复；候选池 `3～5` 时优先取未出现项，不足时环形补足但保持批内去重；候选池 `<3` 时返回全部可用项。轮换只依赖本地 `cursor`，**零网络请求、零存储写入**。

**安全约束（AP-12/AR-48）**：候选文本禁止包含删除/移除/清空数据、生成正文、续写、扩写、全文翻译、润色等破坏性或越界意图；`paperIds` 必须是 `readable` 集合中的真实 id，否则该候选丢弃；候选不得拼接论文正文；无足够依据时返回 `[]`（推荐区隐藏），绝不编造论文标识。

#### D. 形态状态机与位置模型（AR-49/AR-50/AR-51/AP-13/AP-14）

形态是全局偏好（非批次级），取值 `sidebar | floating`；悬浮窗自身有「FAB 收起 / 小窗展开」两个内部态：

```plantuml
@startuml
[*] --> sidebar : 默认 / 缺省 / 非法 mode
sidebar --> floating : 用户点击形态切换
floating --> sidebar : 用户点击形态切换
state floating {
  [*] --> fab : 侧栏让出布局，仅保留 FAB
  fab --> open : 点击 FAB（非线性展开，焦点入输入区）
  open --> fab : 点击 FAB / 关闭按钮 / Esc（焦点回 FAB）
}
note right of floating
  小窗位置 position={x,y} 持久化；
  展开前与 resize 时按视口夹取；
  窄屏下与抽屉互斥，不开遮罩。
end note
@enduml
```

**位置模型**：`floatingPosition = { x:number, y:number }`，语义为小窗左上角的视口像素坐标。尺寸由 CSS 计算：宽度 `min(360px, 92vw)`，高度 `min(560px, 100vh - 顶栏高 - 16px)`。夹取算法：

```pseudocode
clampPosition(pos, viewport, size):
  margin = 8
  topbar = 56
  maxX = max(margin, viewport.width - size.width - margin)
  maxY = max(topbar + margin, viewport.height - size.height - margin)
  x = Number.isFinite(pos?.x) ? pos.x : viewport.width - size.width - 16
  y = Number.isFinite(pos?.y) ? pos.y : viewport.height - size.height - 16
  return { x: min(maxX, max(margin, x)), y: min(maxY, max(topbar + margin, y)) }
```

缺失、非对象、非有限数、越界值一律先回退默认右下角锚点，再夹取；`window.resize` 时重新夹取当前小窗并回写，避免窗口缩小后小窗不可见（DFX 4.2-3、6.2-4）。

**形态与布局互斥**：
- `sidebar`：workspace 保持现有两列 grid，`--agent-w` 参与布局；折叠/调宽语义完全沿用 r11。
- `floating`：workspace 根加 `.is-floating`，grid 变为单列（第 2 列宽 0），主区域占满；面板根 DOM 迁移到 `floatingHost`，默认 `position:fixed` 并收起为 FAB；展开时加 `.is-open`。
- `≤1024px`：`sidebar` 仍是抽屉；切到 `floating` 时必须先关闭抽屉（移除 `.is-open`、隐藏 `.drawer-mask`、同步 `aria-expanded=false`）；切回 `sidebar` 时隐藏 FAB/小窗、按 `collapsed` 恢复抽屉/常驻态。任一时刻只允许一种面板呈现。

#### E. 提交与推荐点击流程（AR-48/AP-11/AP-12）

```plantuml
@startuml
start
:用户点击推荐 chip;
if (面板正在发送？) then (是)
  :忽略本次点击（防重复）;
  stop
endif
:计算 suggestion.paperIds 是否可定\n（非空且全部 ∈ 当前可读集合）;
if (范围可确定？) then (是)
  :send(suggestion.text, autoSubmit=true)\n（复用 send 与既有 POST /api/v1/agent）;
else (否)
  :setDraft(suggestion.text) + 聚焦输入区;
  :不提交，等待用户补充范围;
endif
:后端按既有 r9/r12 口径执行\n（门控/澄清/拒答不变）;
stop
@enduml
```

**与既有 `send()` 的关系**：推荐点击不新建请求通道，仍调用同一个 `send()`（`agent_panel.js:369-454`）。`send(textOverride?, {autoSubmit})` 只在「文本来源」和「scope 计算」上做扩展：
- `textOverride` 存在时使用该文本；否则读取输入框。
- `scope` 一律经 `resolvePaperScope(agentScope, passiveScope, readableIds)` 计算；推荐 chip 的 `paperIds` 只用于「是否可定」判定，最终请求仍以合并后的生效范围为准，避免 chip 与手动范围漂移。
- `sending === true` 时，发送按钮、所有 chip、「换一批」均 `disabled`/`aria-disabled`，键盘激活被忽略（AR-48 验收 3）。
- 不绕过门控：请求体仍只有 `batch_id/text/trigger_source/paper_ids?`，不新增字段、不新增 action、不直连其它端点。

**「换一批」零外发**：按钮只调用 `deriveSuggestions({...input, cursor: cursor+3, exclude: lastIds})` 并重渲染 chip 容器；不调用 `post/get`，不写 `pr.bs`/`pr.agentPanel`。静态测试断言 `agent_suggest.js` 不 import `api.js`、不出现 `fetch(`/`XMLHttpRequest`。

#### F. 切形态状态保留规则（AR-49/VR-07）

| 状态 | 载体 | 切形态动作 | 是否丢失 |
| --- | --- | --- | --- |
| 聊天记录 | `BatchState.agent`（按 batchId） | 同一 panel 根 DOM 在宿主间 `appendChild`，不重渲染 | 否 |
| 输入草稿 | `BatchState.drafts.agent` | input 事件实时写；迁移后按草稿回填 | 否 |
| 手动范围 | `BatchState.agentScope`（按 batchId） | 同批次键，面板从 context 重读 | 否 |
| 在途任务 | `BatchState.tasks` + `task_registry` | workspace 与 poll 闭包均不重建、不取消 | 否 |
| 折叠/宽度 | `pr.agentPanel` | 切换时保留；切回 sidebar 恢复 | 否 |
| 小窗展开态 | 组件内存 | 切到 floating 默认收为 FAB；切回 sidebar 按 collapsed | 可接受（非任务态） |
| 推荐游标 | 组件内存 | 切形态保留；刷新后重置为 0 | 可接受（界面态，不持久化） |

**实现要点**：形态切换函数只做三件事——① 切换 workspace 根 class（`.is-floating` / 移除）；② 把 `panelRoot` 迁移到目标宿主；③ 更新按钮 `aria-pressed` 与 FAB 显隐。**不调用** `panel.destroy()`/`createAgentPanel()`，**不重挂** workspace 主区域，因此 `send()` 中的 async 等待、`pollTask` 回调与 `task_registry` 恢复均不受影响（AR-49 验收 3）。

**3.1 实现模型小结**：范围三态、推荐派生、形态与位置四类新增状态全部落在既有批次键/面板偏好键或组件内存中；纯函数层与组件层边界清晰，后端零端点、零字段、零回滚（r13-3.1）。
## 3.2 接口设计

### 3.2.1 总体设计

**接口分类**：r13 的「接口」全部为前端 ES Module 导出契约，**无新增网络接口**。分五类：①纯函数接口（`agent_scope.js` / `agent_suggest.js` / `panel_prefs.js`）；②批次状态接口（`batch_state.js` 扩容）；③面板组件接口（`agent_panel.js` 扩容）；④工作空间形态编排（`workspace.js` 内部）；⑤既有 Agent 网络契约（零变更）。

**类型安全约束**：全部新增导出使用 JSDoc 标注参数与返回形状；`Suggestion`、`ScopeResolution`、`PanelPrefs`、`FloatingPosition` 均以固定字段普通对象表示，构造后不再自由扩展字段；不引入 TypeScript、不引入运行时校验库、不改变零构建约束。纯函数对非法输入一律返回安全默认，不抛异常（避免面板因坏数据白屏）。

**接口变更策略**：既有导出签名保持不变，仅做**向后兼容扩容**——`getBatchState()` 返回对象新增 `agentScope` 字段；`createAgentPanel(options)` 的 `options` 新增可选键；`panel.mount(containerEl, options?)` 第二参可选。旧调用点（若存在）不传新参时行为与 r11 完全一致。`bus` 键集无需新增：形态切换只在 workspace 内部完成，偏好仍经 `ctx.panelPrefs/savePanelPrefs` 注入。

**稳定性等级**：三个纯函数模块与 `agentScope` 字段为「稳定」（后续增量的状态基座）；`agent_panel` 新增方法为「稳定」；workspace 内部形态编排函数为「内部」（不跨模块导出）；既有 Agent 网络契约为「不可变」。

**错误与降级口径**：纯函数不抛错；面板层捕获所有异常并以 `console.warn` + 安全默认继续（DFX 4.2-3）；网络错误仍走既有 `describeError` 文案与聊天流提示，不新增错误码。

### 3.2.2 接口清单

**分组一：范围纯函数（新增 `static/js/agent_scope.js`）**

```js
/**
 * @typedef {null | string[]} AgentScope
 *   null       未启用
 *   string[]   已启用（非空）/ 已清空（空数组）
 * @typedef {{mode:"passive"|"manual"|"empty", ids:string[]|null, stale:string[], reason?:string}} ScopeResolution
 */

normalizeAgentScope(raw)                       // -> AgentScope
// 非数组且非 null/undefined -> null；数组 -> 去重、仅保留非空字符串；保留 []（已清空）

computePassiveScope({viewing, selections})     // -> string[]|null
// 与 agent_panel.js:219-239 完全同序：viewing.card -> selections.compare -> selections.qa -> selections -> null

resolvePaperScope(agentScope, passiveScope, readableIds)  // -> ScopeResolution
// 见 3.1.3 B 决策表；手动未启用走被动链，手动非空优先，已清空返回 ids:null

pruneAgentScope(agentScope, readableIds)       // -> {scope:AgentScope, removed:string[]}
// 剔除不在 readableIds 的 id；原非空被剔空 -> scope:[]（已清空语义）
```

前置条件：`readableIds` 为当前批次 `status === "readable"` 的 `paper_id` 集合。后置条件：返回值中所有 id 都属于 `readableIds`；输入不被原地修改。异常映射：输入类型错误时返回 `{mode:"empty", ids:null, stale:[], reason:"invalid"}`（面板按已清空提示，不崩溃）。

**分组二：推荐纯函数（新增 `static/js/agent_suggest.js`）**

```js
/**
 * @typedef {{id:string,label:string,text:string,paperIds:string[]|null,kind:"generic"|"single"|"multi"|"tab"}} Suggestion
 * @typedef {{papers:Array<{paperId:string,title?:string,status:string}>,
 *            tab:string, recentMessages?:Array<{role:string,text:string}>,
 *            scope:{mode:"passive"|"manual"|"empty",ids:string[]|null},
 *            cursor?:number, exclude?:string[]}} SuggestInput
 */

deriveSuggestions(input)                      // -> Suggestion[]（0..3，已去重/排序/轮换）
rotateCursor(cursor, poolSize, step = 3)       // -> number（环形推进，负值也可安全取模）
isSafeSuggestion(suggestion, readableIds)      // -> boolean（导出供测试：越界词/虚构 id/正文泄漏检查）
```

前置条件：`input.papers` 为当前批次论文清单（函数内部过滤可读）。后置条件：每条 `paperIds` 要么为 `null`，要么是 `readableIds` 的子集；输出长度 ≤3；输出不含重复 `id` 或重复 `text`。异常映射：`input` 非法 → 返回 `[]`（推荐区隐藏），不抛错。

**分组三：偏好纯函数（新增 `static/js/panel_prefs.js`）**

```js
/**
 * @typedef {{mode:"sidebar"|"floating", collapsed:boolean, width:number,
 *            floatingPosition:{x:number,y:number}|null}} PanelPrefs
 */

normalizeMode(raw)                             // -> "sidebar"|"floating"（非法/缺失 -> "sidebar"）
normalizePanelPrefs(raw)                       // -> PanelPrefs（逐字段默认与夹取；width ∈ [280,560]）
clampFloatingPosition(pos, viewport, size)     // -> {x:number,y:number}（视口内；非法回退右下锚点）
defaultFloatingPosition(viewport, size)        // -> {x:number,y:number}（右下角，距边 16px，再夹取）
```

前置条件：`viewport = {width,height}`、`size = {width,height}` 均为有限正数。后置条件：返回坐标满足 `x ∈ [8, viewport.width-size.width-8]`、`y ∈ [56+8, viewport.height-size.height-8]`；当视口过小时，上下界取 `margin` 优先，保证不出现负坐标。异常映射：任意非法输入返回默认右下锚点。

**分组四：批次状态扩容（改造 `static/js/batch_state.js`）**

```js
// BatchState 新增字段（既有导出签名不变）
agentScope: null | string[]                    // 默认 null；随 pr.bs.{batchId} 持久化

getAgentScope(batchId)                         // -> AgentScope（读取并归一化，不写）
setAgentScope(batchId, scope)                  // -> AgentScope（归一化 + updateBatchState，返回落库值）
```

前置条件：`batchId` 为非空字符串。后置条件：`setAgentScope` 后 `pr.bs.{batchId}.v.agentScope` 与内存缓存一致；`[]` 被原样保留（不能被当作空值丢弃）。异常映射：存储失败沿用既有 `persist` 降级（仅内存缓存，会话内有效），不抛错。

**分组五：面板组件扩容（改造 `static/js/components/agent_panel.js`）**

```js
createAgentPanel({
  onNavigateTab, onOpenResult, getRoute, goHome,   // 既有
  onModeChange,                                     // 新增：请求切换 sidebar/floating（workspace 注入）
  panelPrefs, savePanelPrefs,                       // 新增：偏好读取/保存（main 注入经 workspace 透传）
}) // -> panel

panel.mount(containerEl, { papers })   // 既有第一参不变；第二参可选（推荐派生所需的批次论文清单）
panel.setContext(next)                 // 既有签名不变；next 可含 agentScope/papers/mode
panel.setMode(mode)                    // -> 当前 mode（同步形态切换控件与布局 class）
panel.getMode()                        // -> "sidebar"|"floating"
panel.setFloatingOpen(open)            // 小窗展开/收起（含焦点管理；reduced-motion 时无动画）
panel.isSending()                      // -> boolean（供推荐区/按钮联动防重复）
panel.send(textOverride?, options?)    // 既有 send 的无参调用保持；新增可选文本与 {autoSubmit}
panel.getDraft() / panel.setDraft(v)   // 既有；草稿同时写入 drafts.agent
panel.destroy()                        // 既有
```

前置条件：`mount` 前 `createAgentPanel` 已完成；`setContext` 的 `batchId` 变化时面板重读该批次聊天/范围/草稿。后置条件：`setMode` 不销毁 panel 实例、不清空聊天/草稿/范围/在途任务；`setFloatingOpen(true)` 后焦点落在输入区。异常映射：`onModeChange`/`savePanelPrefs` 缺失时面板只更新本地视觉态并 `console.warn`，不阻断聊天。

**分组六：工作空间形态编排（`workspace.js` 内部，不导出）**

```js
setPanelMode(mode)        // 切 .is-floating、迁移 panelRoot、同步 aria-pressed、关闭抽屉
toggleFloating(open)      // FAB/小窗开合、焦点归还、窄屏互斥
saveFloatingPosition(p)   // 拖动结束经 panel_prefs.clamp 后写 pr.agentPanel
```

前置条件：workspace 已挂载、panel 已创建。后置条件：任一时刻只有一种形态可见；`sidebar` 与 `floating` 的宿主互斥；`≤1024px` 不出现「抽屉 + 小窗」叠加。

**分组七：既有 Agent 网络契约（显式零变更）**

`POST /api/v1/agent` 请求体仍为 `{batch_id, text, action?, paper_ids?, trigger_source?, force_regenerate?, filters?, environment?}`；`paper_ids` 仍为可选数组且逐项 `check_paper_id`；`GET /api/v1/agent` 响应字段不变（`web/handler.py:553-602`、`app/agent_service.py:731-769`）。r13 **不新增字段、不新增端点、不改响应结构**；推荐点击与手动范围全部复用该契约。

## 3.3 数据模型

### 3.3.1 设计目标

支持的场景：① 同一批次内用户反复增删手动范围并即时生效；② A/B 两批次各自保留独立范围，切换不继承；③ 刷新后恢复范围、形态与悬浮窗位置；④ 推荐在无网络时仍可派生；⑤ 形态切换不丢聊天/草稿/在途任务。性能目标：范围合并与推荐派生均在 20ms 量级内完成（当前单批次论文规模 ≤50）；偏好与范围读写 <10ms（localStorage 同步小对象）。兼容目标：不新增 localStorage 键；旧数据缺字段按默认处理；`v` 不升版（加键不升版，沿用 r11 先例）；不进入备份、不保存任何凭据。

### 3.3.2 模型实现

```plantuml
@startuml
class BatchState {
  +v : int = 1
  +tab : Tab
  +selections : {qa:String[], compare:String[]}
  +drafts : {qa:String, agent:String}
  +viewing : {card:String|null, table:String|null}
  +agent : AgentMessage[]
  +tasks : TaskEntry[]
  +agentScope : null | String[]
}
class AgentScope {
  <<union>>
  未启用 : null
  已启用 : String[]（非空，均为可读 paper_id）
  已清空 : String[]（空数组）
}
class PanelPrefs {
  +mode : "sidebar"|"floating"
  +collapsed : Boolean
  +width : Number
  +floatingPosition : {x:Number,y:Number}|null
}
class Suggestion {
  +id : String
  +label : String
  +text : String
  +paperIds : String[]|null
  +kind : "generic"|"single"|"multi"|"tab"
}
class ScopeResolution {
  +mode : "passive"|"manual"|"empty"
  +ids : String[]|null
  +stale : String[]
  +reason : String|null
}
BatchState "1" *-- "0..1" AgentScope : agentScope（null=未启用）
PanelPrefs "1" *-- "0..1" Suggestion : 不持久化（运行时派生）
ScopeResolution ..> AgentScope : 由 resolvePaperScope 生成
@enduml
```

**字段约束（spec 6.1/6.2 逐项落点）**：

- `agentScope`：仅允许 `null` 或字符串数组；数组元素必须是非空字符串且属于当前批次 `readable` 集合；去重、保序（按用户勾选顺序）；`[]` 必须保留（区分「已清空」与「未启用」）。长度上限自然等于该批次论文总数；超出的非法项按失效剔除，不整体丢弃其余有效项。
- `agentScope` 与 `selections` 完全独立：`sanitizeState` 分别处理，互不引用；任何写入路径不得把 `agentScope` 合并进 `selections`，反之亦然。
- `PanelPrefs.mode`：仅 `"sidebar" | "floating"`；缺失/非法 → `"sidebar"`。`collapsed` 仅 sidebar 语义；`floating` 下不读取/不改变该值，切回 sidebar 时恢复。
- `PanelPrefs.width`：数字，夹取 `[280,560]`（沿用 r11）；非法 → `340`。
- `PanelPrefs.floatingPosition`：`{x,y}` 有限数字，写入前与读取后均经 `clampFloatingPosition`；缺失/非法 → `null`（展开时按默认右下锚点计算，不强制写回）。
- `Suggestion` 为临时界面态：**不持久化**、不进入 `BatchState`、不进入备份；刷新后重新派生。
- 凭据红线：新增字段与文本不得包含 `api_key/token/authorization/password/secret/credential`；静态测试扫描新增 JS 与存储值。

**localStorage 键设计总表（r13 无新增键）**：

| 键 | 类型 | 归属 | r13 变化 | 容量/驱逐 |
| --- | --- | --- | --- | --- |
| `pr.bs.{batchId}` | `{v: BatchState}` | 批次级 | 新增 `agentScope`（纯 id 数组，通常 <2KB） | 沿用 r11 256KB 批次预算与三级驱逐；聊天截断不影响 `agentScope` |
| `pr.agentPanel` | `{v: PanelPrefs}` | 全局偏好 | 新增 `mode`、`floatingPosition`（单键 <200B） | 受 1MB 总预算约束；不参与批次驱逐 |
| `pr.route` / `pr.currentBatch` / `pr.sort` / `pr.expanded` / `pr.lastUploadHint` | 既有 | 全局 | 无变化 | 沿用 |

**与 r11 版本化/驱逐/迁移的一致性**：
1. **版本化**：`STATE_VERSION` 保持 `1`。`sanitizeState` 对缺失 `agentScope` 回填 `null`，对非法值回退 `null`；不因新增字段升高版本，避免旧数据整体回退默认（与 r11 `updated_at` 的「加键不升版」一致）。
2. **驱逐**：`ensureCapacity` 的「当前键聊天最旧优先截断」只操作 `agent.agent`，不会碰 `agentScope`；孤儿批次键清理（`pruneBatchStates`）会连同 `agentScope` 整键删除，语义正确（批次已不存在，范围无意义）。
3. **迁移**：旧版本 `pr.bs.{batchId}` 缺 `agentScope` → `null`（未启用），被动链行为与 r11 完全一致；旧 `pr.agentPanel` 缺 `mode` → `sidebar`、缺 `floatingPosition` → `null`，r11 现状零变化。
4. **写入路径唯一**：`agentScope` 只经 `setAgentScope`/`updateBatchState` 写入；`panel_prefs` 只经 `savePanelPrefs` 写入。禁止组件直接 `localStorage.setItem`（静态断言）。

**示例（合法批次的存储形态）**：

```
pr.bs.b_20261203_aaaa = {
  v: 1,
  tab: "compare",
  selections: { compare: ["P2"] },       // 与手动范围独立
  drafts: { agent: "比较这两篇" },
  viewing: { card: null, table: null },
  agent: [ ... ],
  tasks: [ ... ],
  agentScope: ["P1", "P3"]               // 手动已启用，非空；若为 [] 则表示已清空
}
pr.agentPanel = {
  v: { mode: "floating", collapsed: false, width: 340,
       floatingPosition: { x: 1024, y: 560 } }
}
```

**3.2/3.3 契约结论**：新增接口全部为前端 ES Module 导出，网络契约零变更；状态只扩容既有两键，`agentScope` 与 `agentPanel` 的归一化均为纯函数，旧数据零迁移、旧行为零变化（r13-3.2）。
## 3.4 组件与交互设计

### 3.4.1 范围选择器（AR-45/AP-09/AP-10）

**DOM 增量**：在既有 `agent_panel.mount()` 的 `head → contextHead → logSlot → inputRow → hintEl` 顺序（`agent_panel.js:289-322`）中插入两块——`scopeSlot` 放在 `contextHead` 与 `logSlot` 之间，`suggestSlot` 放在 `inputRow` 与 `hintEl` 之间。既有 `logSlot/inputEl/hintEl/sendBtn` 变量与引用不变，保证聊天渲染、发送、任务轮询零改动。

```
aside.agent-panel
├─ div.agent-head
│  ├─ h2.agent-title「阅读助手」
│  ├─ div.agent-mode-switch[role="group" aria-label="面板形态"]
│  │  ├─ button[aria-pressed="true"]「侧栏」
│  │  └─ button[aria-pressed="false"]「悬浮窗」
│  └─ span.agent-head-note（既有）
├─ div.agent-context[aria-live="polite"]（既有，扩容三态提示）
├─ div.agent-scope                         ← r13 新增
│  ├─ button.agent-scope-toggle[aria-expanded="false" aria-controls="agent-scope-panel"]
│  │   「论文范围 · 未启用 / 已选 N 篇 / 已清空」
│  ├─ div#agent-scope-panel[hidden]
│  │  ├─ div.agent-scope-toolbar
│  │  │  ├─ button「全选可读」  button「清空」
│  │  │  └─ span.agent-scope-count[aria-live="polite"]「已选 N 篇」
│  │  └─ div.agent-scope-list[role="group" aria-label="选择论文范围"]
│  │     └─ label.agent-scope-item ×N
│  │        ├─ input[type=checkbox]（可读可勾；不可读 disabled）
│  │        ├─ span.mono（paper_id）
│  │        └─ span.small.muted（状态/不可读原因）
├─ div.agent-log（既有，flex:1）
├─ div.agent-input-row（既有）
│  ├─ textarea.agent-input（既有）
│  └─ button.btn.btn-primary「发送」（既有）
├─ div.agent-suggest[aria-live="polite" aria-label="意图推荐"]   ← r13 新增
│  ├─ button.suggest-chip ×≤3
│  └─ button.suggest-refresh「换一批」
└─ div.agent-hint[aria-live="polite"]（既有）
```

**清单来源与状态标注**：范围选择器读取 `context.papers`（workspace 从 `GET /api/v1/batches/{bid}` 的 `batch.papers` 注入，字段 `paper_id/status/title`）。`status === "readable"` 可勾选；`parsing/pending/interrupted/failed/unsupported` 禁用并显示原因（复用 `fmt.js` 的 `fmtStatus` 文案或面板内的简短映射）。禁用项仍显示，帮助用户理解「为什么不能选」。

**三态提示（AP-10）**：

| `agentScope` | 范围区标题 | 上下文头提示 | 全选/清空可用性 |
| --- | --- | --- | --- |
| `null` | 「论文范围 · 未启用」 | 「当前范围：{被动链 ids 或“未选定”}（沿用查看/勾选）」 | 全选可用（有可读时）；清空禁用 |
| 非空数组 | 「论文范围 · 已选 N 篇」 | 「当前范围以手动勾选为准：P1、P2」 | 全选/清空均可用 |
| `[]` | 「论文范围 · 已清空」 | 「未选范围，将请求澄清」 | 清空禁用；全选可用 |

**交互细则**：
1. 展开/收起只切 `hidden` 与 `aria-expanded`，不改 `agentScope`；首次展开绝不写入。
2. 勾选/取消：读取当前批次可读 id 集合，计算新数组，`setAgentScope(batchId, ids)`；同步更新徽标、上下文头与推荐区（推荐派生依赖生效范围）。
3. 全选：写入全部可读 id（按清单顺序）；0 篇可读时按钮禁用。
4. 清空：写入 `[]`（已清空），不是删除字段、不是 `null`。
5. 失效剔除：每次 `setContext` 或批次刷新后调用 `pruneAgentScope`；若 `removed.length > 0`，回写并提示「P9 已失效/不可读，已从范围移除」；若剔除后为空，按已清空提示（DFX 4.2-2）。
6. 与 `selections` 独立：范围控件只读写 `agentScope`；qa/compare 勾选只读写 `selections`；两者在 `BatchState` 中并列，互不引用（AR-45 验收 3）。
7. 批次隔离：`setContext({batchId})` 变化时先 `pruneAgentScope` 再渲染；A 批次的 `agentScope` 绝不复制到 B（AR-46 验收 5）。

**提交时的位置**：范围控件位于上下文区，不遮挡聊天；展开后列表 `max-height: 220px; overflow:auto`，窄屏 `max-height: 40vh`，保证输入区与推荐区仍可见。

### 3.4.2 推荐区（AR-47/AR-48/AP-11/AP-12）

**DOM 与状态**：`suggestSlot` 内渲染 `div.agent-suggest`，每次派生用 `replaceChildren` 更新；chip 为原生 `<button type="button" class="suggest-chip">`，天然可 Tab/Enter/Space 激活。容器加 `aria-live="polite"`，更新时播报「已更新 3 条推荐」或「暂无推荐」。输入非空时容器设 `hidden` 且 `aria-hidden="true"`；清空后移除 `hidden` 并重新派生。

**派生触发时机**（全部本地、无网络）：
1. 面板首次挂载、`setContext` 后（批次/tab/范围变化）。
2. 输入框从非空变为空。
3. 点击「换一批」。
4. 手动范围变化后（推荐需与生效范围一致）。
5. 批次论文清单刷新后（解析完成使可读集合变化）。

**点击行为（AR-48 默认直接发起）**：

| 候选 `kind` | `paperIds` | 生效范围可定？ | 点击行为 |
| --- | --- | --- | --- |
| `generic`（不依赖论文，如「这批论文能做什么」） | `null` | 任意 | **直接发起** `send(text, {autoSubmit:true})`（不传 `paper_ids`，由后端按既有口径处理） |
| `single`（单篇） | `[P]` | 是（P 可读） | **直接发起**，`paper_ids` 为合并后的生效范围 |
| `multi`（2–5 篇） | `[...ids]` | 是（至少 1 篇有效） | **直接发起**，`paper_ids` 为合并后的生效范围 |
| `single`/`multi`/`tab` | `null` 或含失效 id | 否 | **仅填充**：`setDraft(text)` + 聚焦输入区，不提交、不猜测 |

> 四项目标决策之①落地：范围可确定时点击推荐即直接发起（上表前三行）；范围不可定时只填充（第四行）。直接发起仍走 `send()` 与既有 `POST /api/v1/agent`，不绕过任何门控。

**「换一批」（四项目标决策之③）**：`button.suggest-refresh` 点击时：
1. `cursor = rotateCursor(cursor, poolSize, 3)`；
2. `exclude = 当前已渲染 chip 的 id 列表`；
3. 重新 `deriveSuggestions({...input, cursor, exclude})`；
4. `replaceChildren` 更新 chip，焦点保持/移动到第一条；
5. **不调用任何 `get/post`，不读写 localStorage**。候选池 ≥6 时与上一批零重复；3～5 时尽量不重复；不足 3 条时显示全部可用项，按钮在无更多候选时仍可点击（循环）但批内不重复。

**输入过滤与重现**：`textarea` 的 `input` 事件中，`value.trim()` 非空 → `suggestSlot.hidden = true`；为空 → `hidden = false` 且重新派生（保留当前 cursor，不重置，避免用户清空后看到同一批）。推荐区不影响草稿与发送。

**安全约束（AP-12）**：候选文本来自 `agent_suggest.js` 的封闭模板，不拼接论文正文、不拼接用户输入原文；`isSafeSuggestion` 过滤删除/移除/生成正文/续写/扩写/全文翻译/润色等词；`paperIds` 必须属于当前 `readable` 集合；依据不足时推荐区整体隐藏（`[]`），不显示无效 chip。

**键盘**：推荐区采用 roving tabindex——当前 chip `tabindex="0"`，其余 `-1`；`ArrowLeft/ArrowRight` 在 chip 间移动焦点，`Home/End` 到首/尾；Enter/Space 由原生 button 触发点击。`sending === true` 时所有 chip `disabled`，焦点不进入。

### 3.4.3 侧栏与悬浮窗两套布局及互斥（AR-49/AR-51/AP-13/AP-14）

**sidebar 形态（r11 原样）**：`workspace` 保持 `.app-workspace` 两列 grid；`panelRoot`（`aside.agent-panel`）作为 `sidebarHost`，`grid-column:2; grid-row:3`；折叠、调宽、≤1024px 抽屉全部沿用 `layout.css:89-148,205-251` 与 `workspace.js:106-185`。

**floating 形态（r13 新增）**：

```
div.app-workspace.is-floating
├─ div.ws-topbar / div.ws-tabs / div.ws-main（主区域占满单列）
├─ aside.agent-panel（sidebarHost，display:none，DOM 保留）
├─ div.agent-floating-host
│  ├─ button.agent-fab
│  │   aria-label="打开阅读助手悬浮窗" aria-expanded="false"
│  │   aria-controls="agent-floating-window"  text「助手」
│  └─ section#agent-floating-window.agent-float[role="dialog" aria-label="阅读助手悬浮窗"]
│      └─ aside.agent-panel.agent-floating-window（panelRoot 迁移到此）
└─ div.drawer-mask（floating 下强制隐藏）
```

- **面板根 DOM 迁移而非重建**：`panel.mount(panelRoot)` 只在 workspace 首次挂载时调用一次；切形态时 `floatingWindowSlot.appendChild(panelRoot)` 或 `workspace.insertBefore(panelRoot, drawerMask)`，同一实例、同一聊天 DOM、同一事件监听、同一在途 `send()` 闭包全部保留（AR-49 验收 1/2/3）。
- **FAB**：`position:fixed; right:16px; bottom:16px; z-index:33`；圆角/阴影/渐变沿用 `brand-mark` 与 `.btn-primary` 的既有视觉语言；点击展开/收起小窗，图标/文字随 `aria-expanded` 变化。
- **小窗**：`position:fixed; z-index:34`（高于主内容，低于抽屉 40、modal 60、toast 80）；默认 `right/bottom` 由 `floatingPosition` 计算为 `left/top`；`width:min(360px,92vw)`；`max-height:min(560px, calc(100vh - 56px - 16px))`；内部沿用 `agent-log` 独立滚动。
- **主区域让位**：`.app-workspace.is-floating { grid-template-columns: minmax(0,1fr); }`，第 2 列宽 0；`sidebarHost { display:none }`。主区域核心控件不被遮挡（AP-14 验收 1：提交按钮仍可见可点击，因为小窗默认右下且可拖动）。
- **形态切换控件**：`agent-mode-switch` 两个 button，`aria-pressed` 表达当前态；点击调用 `onModeChange(mode)` → workspace `setPanelMode`；切 floating 时保存 `mode:"floating"`，切 sidebar 时保存 `mode:"sidebar"` 并恢复既有 `collapsed/width`。

**≤1024px 行为（AR-55/VR-10）**：
- sidebar：仍为既有抽屉；`.agent-panel` fixed、`translateX(100%)`、`.is-open` 展开、`.drawer-mask` 可见。
- floating：小窗 `width:min(360px,92vw)`，`max-height:calc(100vh - 56px - 16px)`；`body/#app` 不产生横向滚动（主链 `minmax(0,1fr)` + `min-width:0` 沿用）。
- 互斥：切 floating 时执行 `closeDrawer()`——移除 panelRoot 的 `.is-open`、移除 mask 的 `.is-open`、同步 `aria-expanded=false`；切 sidebar 时隐藏 FAB 与小窗。**不允许出现「抽屉 + 遮罩 + 小窗」同时可见**（AP-14 验收 2）。
- FAB 避让：`right:12px; bottom:12px`，不覆盖顶栏与选项卡；小窗展开后仍可拖动到不遮挡主区域的位置。

### 3.4.4 非线性动画、拖动与焦点（AR-50/AP-14/VR-07）

**动画选型**：展开使用 `cubic-bezier(0.22, 1, 0.36, 1)`（easeOutQuint 风格，起步快、收尾缓，符合「非线性」），时长 `240ms`；收起使用 `cubic-bezier(0.4, 0, 1, 1)`（加速消失），时长 `180ms`；FAB 自身 `transform` 过渡 `160ms`。均落在 spec 要求的 150–300ms 区间。CSS：

```css
.agent-float {
  transform-origin: bottom right;
  opacity: 0;
  transform: scale(0.92) translateY(12px);
  transition: transform 240ms cubic-bezier(0.22, 1, 0.36, 1),
              opacity 180ms ease-out;
}
.agent-float.is-open { opacity: 1; transform: none; }
@media (prefers-reduced-motion: reduce) {
  .agent-float, .agent-fab, .agent-panel { transition: none !important; animation: none !important; }
}
```

**减少动效降级**：`prefers-reduced-motion: reduce` 时直接 `is-open` 显隐，不播放展开/收起动画；焦点逻辑不变（AR-50 验收 3）。不使用 JS 检测，交给媒体查询，避免脚本分支分叉。

**焦点管理**：
- FAB 点击展开：`setFloatingOpen(true)` → 加 `.is-open` → `requestAnimationFrame` 后 `inputEl.focus()`（若 reduced-motion 直接聚焦）；`aria-expanded="true"`。
- Esc：面板根 `keydown` 捕获 `Escape` → `setFloatingOpen(false)` → 焦点 `fab.focus()`；阻止事件冒泡，避免同时关闭其它浮层。
- 关闭按钮/再次点击 FAB：同上，焦点回 FAB。
- 小窗 `role="dialog"` 但**非模态**（`aria-modal` 不设为 true），不锁死页面滚动；Tab 在小窗控件间自然移动，到末尾后回到 FAB/小窗首控件（轻量循环），Shift+Tab 反向；不劫持主区域点击，保证主区域仍可操作（AP-14）。
- 切形态：焦点若在原输入区，迁移后仍聚焦同一 `inputEl`（DOM 未重建）；若原焦点在形态切换按钮，切后焦点留在按钮并更新 `aria-pressed`。

**拖动与位置记忆（四项目标决策之②）**：
1. 小窗标题区加 `.agent-float-drag-handle`（`cursor:grab`，`aria-label="拖动悬浮窗"`）。
2. `pointerdown`：记录 `startX/startY` 与当前 `floatingPosition`，`setPointerCapture`，加 `.is-dragging`（`user-select:none`）。
3. `pointermove`：位移超过 4px 才视为拖动；计算 `next = {x: startPos.x + dx, y: startPos.y + dy}`，经 `clampFloatingPosition` 后实时写 `left/top`（仅 DOM，不写存储）。
4. `pointerup/pointercancel`：再次夹取，`savePanelPrefs({floatingPosition: next})`；移除 `.is-dragging`；若位移 <4px 视为点击，不保存。
5. 下次展开：读取 `panelPrefs.floatingPosition`，经 `clampFloatingPosition` 应用；缺失/非法用 `defaultFloatingPosition`（右下锚点）。
6. `window.resize`：对小窗当前位置重新夹取并应用，避免窗口缩小后越界；不强制写回（未拖动则仍用偏好值重新计算）。
7. 坐标约束：始终满足 `x ∈ [8, vw - w - 8]`、`y ∈ [56+8, vh - h - 8]`；不允许拖出视口或被顶栏遮挡（AR-50 验收 5）。

**动画期间快速切换**：`setFloatingOpen(open)` 是幂等目标态设置——只切换 `.is-open`，不排队、不叠加动画；动画未结束时反向操作，CSS transition 会从当前计算值平滑回到新目标，最终态以最后一次调用为准（异常场景 4）。形态切换同理：`.is-floating` 与宿主迁移都是幂等的，重复调用结果一致，无残留遮罩。

### 3.4.5 提交、推荐点击与契约（AR-48/AR-53）

**payload 组装（不新增字段）**：

```pseudocode
buildPayload(batchId, text, resolution):
  payload = { batch_id: batchId, text: text, trigger_source: "natural_language" }
  if resolution.mode !== "empty" and resolution.ids and resolution.ids.length > 0:
      payload.paper_ids = resolution.ids.slice()   // 复用既有可选字段
  return payload
```

- 手动未启用：`resolution.mode === "passive"`，`ids` 为被动链结果；有则附 `paper_ids`，无则省略。
- 手动已启用非空：`mode === "manual"`，附清洗后的 ids；上下文头提示「以手动勾选为准」。
- 手动已清空：`mode === "empty"`，**不附** `paper_ids`（不是空数组），由后端既有澄清口径处理（AR-46 验收 3）。
- 文本指向冲突：前端不改写、不择一，仍发送结构化范围 + 文本，后端返回澄清（AR-46 验收 4）。

**推荐点击路径**：`panel.send(suggestion.text, {autoSubmit:true})`；内部与手动输入完全同一条 `send()` 路径：`sending` 闸 → 追加用户消息 → `post("/api/v1/agent", payload)` → 渲染响应/登记任务/轮询 trace。推荐不新增 action、不新增端点、不直连业务接口，因此越界/澄清/拒答与离线门控全部原样生效（AR-48 验收 3、AR-52）。

**统一在途闸**：

```pseudocode
send(textOverride, options):
  if sending: return                       // 防重复（按钮/chip/键盘共用）
  text = (textOverride ?? input.value).trim()
  if not text: hint = "请输入请求内容。"; return
  sending = true
  disable(sendBtn, allChips, refreshBtn, fab)
  try:
     ...既有 appendAgentMessage / post / render / registerTask / pollTask 路径...
  finally:
     sending = false
     enable(...)  // 依据输入与上下文恢复可用性
```

`hasActiveTask(batchId, action, paperIds)` 仍保留为任务层第二道闸（同 action + 同集合在途时不再登记），与 `sending` 互补：前者防跨请求重复，后者防同一面板并发点击。

**草稿持久化**：`input` 事件实时写 `updateBatchState(batchId, {drafts: {...state.drafts, agent: value.slice(0,500)}})`；`mount`/`setContext` 时读取 `drafts.agent` 回填。切形态、切选项卡、刷新后草稿均保留（AR-49 验收 1）。发送成功清空输入并同步清空 `drafts.agent`；发送失败恢复文本与草稿。

**切形态不丢任务**：形态切换不调用 `panel.destroy()`、不重挂 workspace、不取消 `resumeBatchTasks` 的轮询句柄；`send()` 内的 `pollTask` 闭包绑定 panel 实例与 batchId，DOM 迁移不影响其回调（回调通过 `logSlot` 引用仍指向已迁移的 DOM）。任务终态提示由 `panel.notifyTaskTerminal` 在当前形态输出（AR-49 验收 3）。

**「换一批」零外发**：见 3.4.2；静态测试断言 `agent_suggest.js` 无 `api.js` import、无 `fetch(`、无 `XMLHttpRequest`，且 `agent_panel.js` 的换一批处理函数不出现 `get(`/`post(`。

**3.4 交互结论**：范围、推荐、形态三类交互均以最小 DOM 扩容实现；四项目标决策分别落在 3.3.2（批次内可调且严格隔离）、3.4.2（默认直接发起 + 换一批）、3.4.4（拖动 + 位置记忆）、3.4.5（复用契约不绕过门控）（r13-3.4）。
## 3.5 无障碍与测试策略（AR-52/AR-54/VR-05～VR-11）

### 3.5.1 键盘可达与焦点顺序

所有新增控件进入既有 Tab 序，不设置 `tabindex="-1"` 排除；仅推荐项的 roving tabindex（组内仅一个 `tabindex="0"`，其余 `-1`）为受控例外。焦点环统一由 `:focus-visible` 提供，不覆盖全局 outline。

| 控件 | Tab 到达 | 组内移动 | 激活/确认 | 退出/收起 | 焦点去向 |
|------|---------|---------|----------|----------|---------|
| 范围入口按钮 | 是 | — | Enter / Space 展开 | Esc 收起 | 收起后回入口按钮 |
| 范围清单项 | 是（逐项） | ↑↓ 在可读项间 | Space 切换勾选 | Esc 收起清单 | 收起后回入口按钮 |
| 全选 / 清空 | 是 | — | Enter / Space | — | 保持在本按钮 |
| 推荐项 | 组内 1 个 | ←→ / Home / End | Enter / Space（AR-48） | Esc 无操作 | 激活后停留当前项直到 `sending` |
| 换一批 | 是 | — | Enter / Space | — | 刷新后回第一项 |
| 形态切换 | 是 | — | Enter / Space | — | 切后仍在本按钮，`aria-pressed` 更新 |
| 悬浮 FAB | 是 | — | Enter / Space 展开 | Esc 仅在小窗内生效 | 展开→输入区；Esc→回 FAB |
| 小窗关闭 | 是（小窗内） | — | Enter / Space | — | 回 FAB |

约束：`sending` 期间不移动焦点、不禁用整个面板，仅禁用提交相关控件并在 `aria-disabled="true"` 上保留可聚焦性，避免焦点丢失（AR-48 验收 3）。

### 3.5.2 ARIA 与语义清单

| 元素 | 关键属性 | 动态更新时机 | 对应需求 |
|------|---------|-------------|---------|
| 范围入口 `.agent-scope-toggle` | `aria-expanded`、`aria-controls="agent-scope-list"`、`aria-haspopup="true"` | 展开/收起时同步 | AP-09 |
| 范围清单 `.agent-scope-list` | `role="group"`、`aria-label="论文范围"` | 批次切换时重建 | AP-09 |
| 范围项 `.agent-scope-item` | `role="checkbox"`、`aria-checked`、`aria-disabled`、`aria-label="{id} {标题} {可读状态}"` | 勾选/失效剔除时更新 | AR-45、AR-54 |
| 已选徽标 `.agent-scope-count` | `aria-live="polite"` | 勾选数变化 | AP-09 |
| 上下文头 `.agent-context-head` | `aria-live="polite"` | 范围三态切换 | AP-10 |
| 推荐容器 `.agent-suggests` | `role="listbox"`、`aria-label="推荐操作"`、`aria-live="polite"` | 派生/换一批/隐藏 | AR-47、AR-54 |
| 单个推荐 `.agent-suggest` | `role="option"`、`aria-selected`、roving `tabindex` | 键盘移动、刷新 | AP-11 |
| 换一批 `.agent-suggest-refresh` | `aria-label="换一批推荐"` | 候选不足时 `aria-disabled` | AR-47 |
| 形态切换 `.agent-shape-toggle` | `role="switch"` 或双态 `aria-pressed`、可读 `aria-label` | 切换时更新 | AP-13、AR-54 |
| 悬浮 FAB `.agent-fab` | `aria-label="打开阅读助手"`、`aria-expanded`、`aria-controls="agent-float"` | 展开/收起 | AR-50、AR-54 |
| 小窗 `.agent-float` | `role="dialog"`、`aria-label="阅读助手"`、**不设** `aria-modal` | 仅在存在时渲染 | AP-14 |
| 拖动柄 `.agent-float-drag-handle` | `aria-label="拖动悬浮窗"`、`role="presentation"` 的指针事件 | — | AR-50 |

`aria-live` 只在内容变化时写入文本，避免初始化即播报；推荐区隐藏时移除节点而非留空块，防止读屏残留。

### 3.5.3 静态结构测试 `tests/test_r13_frontend_static.py`

新增单文件，沿用 `tests/test_r11_frontend_static.py` 的 `_read` / `_exists` 只读断言模式，不引入第三方库。

| 断言组 | 断言内容 | 对应需求 |
|-------|---------|---------|
| 文件存在 | `agent_scope.js`、`agent_suggest.js`、`panel_prefs.js` 均存在且被 `index.html` 或模块图引用 | AR-52 |
| 零外发 | `agent_suggest.js` 不含 `fetch(`、`XMLHttpRequest`、`import ... api.js`；换一批处理函数不含 `post(`/`get(` | AR-47、VR-08 |
| 零依赖 | `index.html` 无新增 `<script src="http`、无 `node_modules`、无打包产物路径 | AR-52、VR-08 |
| 契约不变 | `agent_panel.js` 中 `/api/v1/agent` 出现次数与请求字段集合与 r11 一致；不出现新增端点字符串 | AR-53 |
| 白名单 | `store.js` 的 `PREF_KEYS` / `BATCH_KEY_PREFIX` 覆盖 `pr.agentPanel`、`pr.bs.`；新增字段不产生新键 | 6.3-1 |
| 无凭据 | 新增三文件与 `batch_state.js` 变更区不含 `api_key|token|authorization|password` | 6.3-2 |
| ARIA 存在性 | `agent_suggest.js` 含 `aria-live`、`agent_panel.js` 含 `aria-expanded`、`aria-checked` | AR-54 |
| 未改旧测 | `tests/test_r11_frontend_static.py` 等既有文件哈希/断言行不变 | VR-11 |

### 3.5.4 端上逻辑单测（`node --test`）

| 文件 | 覆盖点 | 关键用例 |
|------|-------|---------|
| `tests_js/agent_scope.test.js` | 范围三态、清洗、优先级、批次隔离 | 未启用→passive；manual 非空→覆盖 passive；manual 空→`empty` 且不带 `paper_ids`；不可读/已移除 id 被剔除但保留其余；A/B 批次互不继承；`agentScope` 缺失读为未启用 |
| `tests_js/agent_suggest.test.js` | 派生、去重、数量、过滤、换一批 | 空上下文仅通用起手式 ≤3；单篇+速读卡命中速读类；2–5 篇+比较卡命中比较类；输入非空返回 `[]`；连续 5 次换一批无重复（候选充足）；候选耗尽时允许循环但标记 `exhausted`；文本不含破坏性/越界动词与伪造 id |
| `tests_js/panel_prefs.test.js` | 形态与 position 归一 | 缺失 mode→`sidebar`；`"foo"`→`sidebar`；position 越界被夹取；position 非数值→默认角落；collapsed/width 旧字段原样保留；形态不写批次键 |

三个文件均以 `import` 直接引用真实模块，不 mock DOM；涉及 `window` 的部分通过 `globalThis.window` 注入最小桩，保持离线可跑。

### 3.5.5 VR 逐条映射

| 验证需求 | 自动化覆盖 | 手工/浏览器验证 | 证据 |
|---------|-----------|----------------|------|
| VR-05 范围优先级 | `agent_scope.test.js` 四情形 + 冲突分支 | 真实批次 A/B 各设范围后互切 | 单测输出 + 两次请求体截图 |
| VR-06 推荐生成与点击 | `agent_suggest.test.js` 全用例 | 无范围/单篇/多篇 × 三选项卡；点击与范围未定两路径；输入隐藏/重现；换一批 | 单测输出 + 面板截图 + DevTools 请求计数 |
| VR-07 双形态与持久化 | `panel_prefs.test.js` | 双向切换保状态、Esc 与焦点、刷新恢复、拖动记忆与边界 | 切换前后截图 + 刷新后截图 |
| VR-08 离线零外发 | 静态零外发断言 + 单测无网络依赖 | 离线开关开启 + 断网执行三能力，Network 面板计数为 0 | 静态测试输出 + 断网截图 |
| VR-09 无障碍键盘 | 静态 ARIA 断言 | 纯键盘全流程 + `aria-live` 播报检查 | 键盘路径记录 + 可访问性树截图 |
| VR-10 移动端 | — | 1024px 与 375px 两形态、抽屉互斥、无横向滚动 | 四组截图 |
| VR-11 回归基线 | 全量 `pytest` + `node --test` | Agent 契约静态断言 | 测试汇总输出 |

### 3.5.6 回归红线与执行顺序

1. `python -m pytest` —— 既有 535 项必须全绿，新增 `test_r13_frontend_static.py` 单独计入新增，不改写既有断言语义。
2. `node --test tests_js` —— 既有 24 项必须全绿，新增三个 `.test.js` 为增量。
3. 静态契约断言（AR-53）随第 1 步执行。
4. 浏览器手工验证按 VR-05 → VR-06 → VR-07 → VR-09 → VR-10 → VR-08 顺序，每步留证；无法执行项在汇报中标注「未验证」。

执行顺序固定为「端上单测 → 静态结构测试 → Python 全量 → 浏览器手工」，确保逻辑缺陷在进入 UI 验证前暴露，避免以手工现象反推代码。

## 3.6 需求映射表

### 3.6.1 功能需求 AR-45～AR-55

| 编号 | 需求要点 | 设计小节 | 主要落点 |
|------|---------|---------|---------|
| AR-45 | 面板内手动设定范围、可读性标注、与 qa/compare 独立 | 3.1.3-A/B、3.2.2、3.3.2、3.4.1 | 新增 `agent_scope.js`（三态与清洗）；`agent_panel.js` 范围区；`batch_state.js` `agentScope` |
| AR-46 | 三态优先级与合并、冲突澄清、批次隔离 | 3.1.3-B、3.4.5、3.3.2 | `resolveScope()` 决策表；`buildPayload()`；`agentScope` 按 batchId 存取 |
| AR-47 | 空输入浮现 ≤3 条推荐、端上派生、输入隐藏、去重、换一批零外发 | 3.1.3-C、3.4.2、3.5.4 | 新增 `agent_suggest.js`（派生/轮换/过滤）；`agent_panel.js` 推荐区 |
| AR-48 | 范围可定则直接发起，否则填充聚焦；不绕过门控 | 3.1.3-E、3.4.2、3.4.5 | `panel.send(text,{autoSubmit})` 复用 `send()`；统一 `sending` 闸 |
| AR-49 | 双形态可切换、仅一种生效、状态零丢失、不重建会话 | 3.1.3-D/F、3.4.3、3.4.5 | `panel_prefs.js`；`workspace.js` 宿主迁移；`agent_panel.js` `setShape()` 不 `destroy()` |
| AR-50 | 非线性动画 150–300ms、焦点管理、拖拽与位置记忆、视口约束 | 3.1.3-D、3.4.4 | `setFloatingOpen()`；`clampFloatingPosition()`；`prefers-reduced-motion` |
| AR-51 | 形态全局持久化、默认 sidebar、非法回退、不改变批次归属 | 3.2.2、3.3.2、3.4.3 | `panel_prefs.js` 归一；`PREF_KEYS.pr.agentPanel.mode` |
| AR-52 | 离线完整可用、零依赖零构建 | 3.4.2、3.5.3、3.5.6 | 纯端上派生；原生 ESM；静态零外发断言 |
| AR-53 | 后端契约不变、复用 `paper_ids`、不新增端点 | 3.2.2、3.4.5、1.2.7 | `buildPayload()` 仅用既有字段；无后端改动 |
| AR-54 | 键盘可达、焦点可见、aria-live、FAB 标签与状态 | 3.5.1、3.5.2 | 交互矩阵；ARIA 清单；`:focus-visible` |
| AR-55 | ≤1024px 抽屉延续、小窗尺寸上限、无横向滚动、形态互斥 | 3.4.3 | 媒体查询；小窗 `min(92vw, 360px)`；抽屉与浮窗互斥规则 |

### 3.6.2 面板交互细则 AP-09～AP-14

| 编号 | 需求要点 | 设计小节 | 主要落点 |
|------|---------|---------|---------|
| AP-09 | 入口位置、全量清单、状态标注、全选/清空、已选徽标 | 3.4.1 | `.agent-scope-*` DOM 树；`selectAll` 仅可读项 |
| AP-10 | 三态提示、覆盖提示「以手动勾选为准」 | 3.4.1、3.1.3-B | `renderContextHead` 扩展；`aria-live` |
| AP-11 | ≤3 条、水平、输入非空隐藏、键盘移动激活、在途禁用、换一批 | 3.4.2、3.5.1 | roving tabindex；`sending` 禁用；`refresh()` |
| AP-12 | 相关性、去重、语义完整、无破坏/越界/正文/凭据、不编造 id | 3.1.3-C、3.4.2 | 候选模板白名单 + 禁用词过滤 + 真实 id 校验 |
| AP-13 | 明确入口、表达当前形态、浮窗时让出布局、切回恢复折叠宽度 | 3.4.3 | `.is-floating` 布局归零；`collapsed/width` 原样保留 |
| AP-14 | 角落锚定不遮主操作、层级区间、窄屏与抽屉互斥、FAB 常驻、拖动 | 3.4.3、3.4.4 | `.agent-float` z-index=45；`is-drawer-open` 时强制收起；`clampFloatingPosition()` |

### 3.6.3 验证需求 VR-05～VR-11

| 编号 | 验证要点 | 覆盖方式 | 见 3.5 小节 |
|------|---------|---------|------------|
| VR-05 | 四种范围情形与冲突 | 单测 + 手工 | 3.5.4、3.5.5 |
| VR-06 | 多上下文推荐、两路径点击、隐藏重现、换一批零外发 | 单测 + 手工 | 3.5.4、3.5.5 |
| VR-07 | 切换保状态、动画焦点、刷新恢复、拖动记忆 | 单测 + 手工 | 3.5.4、3.5.5 |
| VR-08 | 离线三能力可用、请求计数 0、无新依赖 | 静态 + 手工 | 3.5.3、3.5.5 |
| VR-09 | 纯键盘全流程、ARIA 可识别 | 静态 + 手工 | 3.5.1、3.5.2、3.5.5 |
| VR-10 | 1024/375 两形态无溢出无重叠 | 手工 | 3.5.5 |
| VR-11 | 535 Python + 24 前端全绿、契约断言不变 | 全量回归 | 3.5.6 |

**覆盖自检结论**：AR-45～AR-55（11 条）、AP-09～AP-14（6 条）、VR-05～VR-11（7 条）共 24 条均已映射到至少一个设计小节与一个落点/用例，无悬空条目；spec 第 6 章数据约束与 6.3 红线分别在 3.3.2 与 3.5.3 落地；第 8 章范围外事项（模型生成推荐、新后端端点）未被引入。

## 3.7 风险与回滚

### 3.7.1 风险矩阵

| # | 风险 | 触发条件 | 影响 | 缓解措施 | 残留风险 |
|---|------|---------|------|---------|---------|
| R1 | 范围优先级误判 | 三态判断顺序错、`agentScope` 缺失被当作已启用 | 请求携带错误或多余 `paper_ids` | `resolveScope()` 单一出口 + 决策表单测覆盖四情形；缺失一律读为未启用 | 低 |
| R2 | position 越界/损坏 | 手改 localStorage、窗口缩小、多屏缩放 | 小窗跑出视口不可见 | 每次读写均 `clampFloatingPosition`；非数值/缺字段回退默认角落；`resize` 重夹 | 低 |
| R3 | 换一批与上批重复 | 候选池过小或轮换游标未前进 | 用户感知「换了个寂寞」 | 游标按批次内会话递增 + 已用集合去重；耗尽时标记 `exhausted` 并允许循环 | 中（候选天然有限） |
| R4 | 悬浮窗遮挡/层级冲突 | z-index 落入 drawer/modal 区间，或窄屏同时出现遮罩 | 主操作被挡、双面板并现 | 固定 `45`（>40 drawer，<60 modal，<80 toast）；窄屏开浮窗强制关抽屉并移除 mask | 低 |
| R5 | 动画无障碍缺失 | 仅用 JS 定时器控制显隐 | 减少动效用户仍见动画 | 媒体查询 `prefers-reduced-motion` 直接显隐；不依赖 JS 检测 | 低 |
| R6 | 切形态丢任务/丢草稿 | 误调 `destroy()` 或重挂宿主 | 在途轮询中断、聊天清空 | 只迁移 DOM 引用不重建实例；`drafts.agent` 实时持久化；`pollTask` 闭包不随宿主变化 | 中（需回归验证） |
| R7 | 白名单/版本漏登记 | `agentScope`、`mode`、`position` 未进 `sanitizeState`/`PREF_KEYS` | 字段被静默丢弃，偏好与范围不生效 | `batch_state.js` 显式加入 `agentScope` 与版本迁移；`panel_prefs.js` 归一；静态测试断言键存在 | 低 |

补充约束：`ensureCapacity` 驱逐孤儿批次键时 `agentScope` 随之删除属预期语义（范围与聊天同生命周期），不视为数据丢失。

### 3.7.2 回滚策略

1. **推荐能力回滚**：`agent_suggest.js` 为纯端上模块，回滚即移除推荐区 DOM 与 `refresh()` 调用，`send()` 路径不受影响，无存储残留（推荐不持久化，6.3-4）。
2. **浮窗能力回滚**：`mode` 非 `floating` 时完全不渲染 FAB/小窗，等价 r11 单侧栏；将 `PREF_KEYS.pr.agentPanel.mode` 置 `sidebar` 或删除该字段即可回到 r11 行为，`collapsed/width` 语义不变。
3. **范围能力回滚**：`agentScope` 缺失即「未启用」，`resolveScope()` 退化为 r11 被动链，`buildPayload()` 行为与 r11 完全一致；无需清理批次数据。
4. **后端零回滚**：本增量不改后端与契约，回滚不涉及服务端发布；仅需回退前端静态资源。
5. **非法数据兜底**：`mode`/`position`/`agentScope` 任一非法均按 3.3.2 归一规则回退默认值，保证旧数据、脏数据下仍可进入工作空间（异常场景 3）。
6. **降级开关**：如需快速止损，可在 `panel_prefs.js` 增加只读常量开关，强制 `mode=sidebar` 且停用推荐区派生，保留聊天与范围存储结构不变，避免二次迁移。

# 变更记录（Change Log，r13 增量）

| 日期 | 变更 | 说明 | 对应需求 |
|------|------|------|---------|
| 2026-12-03 | 新增「增量 r13」技术设计章节 | 在既有 design.md 末尾接续，新增 `# 一、需求与存量功能关系分析（r13）`、`# 三、增量设计方案（r13）`（3.1～3.7），采用 `3.x` 编号以避开已复用的 `2.x`；覆盖面板内论文范围手选、端上推荐与换一批、侧栏/悬浮双形态（含拖动与位置记忆），后端契约零变更 | AR-45～AR-55、AP-09～AP-14、VR-05～VR-11 |
| 2026-12-03 | 设计新增前端模块与测试 | 规划 `agent_scope.js`、`agent_suggest.js`、`panel_prefs.js` 三个零依赖模块，扩容 `batch_state.js`（`agentScope`）、`agent_panel.js`、`workspace.js`、`main.js` 与两份 CSS；新增 `tests/test_r13_frontend_static.py` 与三个 `tests_js/*.test.js` | AR-45～AR-55、VR-05～VR-11 |
| 2026-12-03 | 固化四项决策 | ①推荐在范围可定时默认直接发起；②悬浮窗拖动 + 位置记忆并夹取视口；③推荐区提供零外发「换一批」；④手动范围按批次严格隔离、批次内可随时增删 | AR-46、AR-47、AR-48、AR-50、AP-11、AP-14 |
# 增量 r14 技术设计：悬浮球一体化与模型供应商选择

> 对应 spec.md「增量 r14」（AR-56～AR-62、AP-15～AP-17、VR-12～VR-17）。本节接续 r13 设计，采用 `4.x` 小节编号避免与 r13 的 `3.x` 冲突。定位：需求 A 为纯前端交互重构，需求 B 为设置页易用性增强，默认后端零改动。

## 4.1 实现模型

### 4.1.1 总体架构

```
浏览器
├─ workspace.js
│   ├─ orb（复用 button#agent-fab，圆形悬浮球）
│   ├─ floatWindow（section#agent-floating-window，role=dialog 非模态）
│   └─ 状态机：orb-closed ⇄ dragging ⇄ window-open
├─ settings.js
│   └─ renderModel()：供应商下拉 → 地址/模型联动 → 端点补齐 → 保存/测试
└─ model_providers.js（新增纯函数模块）
    ├─ PROVIDERS / MODEL_CATALOG（静态常量，无凭据）
    ├─ getProvider(id)
    └─ completeEndpoint(url) → { ok, value, appended, reason? }
```

设计原则：**球与窗是同一宿主 `agentHost` 的两种视觉形态**，不是两个面板实例。展开/收缩只切换容器与可见性，不销毁、不重建面板，草稿、聊天、在途任务随 DOM 引用保持。

### 4.1.2 悬浮球状态机

| 状态 | 球 | 窗口 | 进入方式 | 退出方式 |
| --- | --- | --- | --- | --- |
| `orb-closed` | 可见、可拖动 | 隐藏（`is-open` 未加） | 初始 / 收缩 | 点击球 → `window-open`；拖动 → `dragging` |
| `dragging` | 跟随指针移动 | 保持隐藏 | 指针按下位移 >4px | 指针释放 → 回 `orb-closed`（仅更新位置） |
| `window-open` | 隐藏（`hidden=true`） | 可见、以球位置为 `transform-origin` | 点击球 | 点击收起 / Esc / 切回侧栏 → `orb-closed` |

关键约束：`dragging` 释放后**绝不**触发展开；`window-open` 时球隐藏，避免「两个对象」观感；收缩后球回到 `pr.agentPanel.floatingPosition` 记忆位置。

### 4.1.3 文件改动面

| 文件 | 改动 | 是否新增 |
| --- | --- | --- |
| `static/js/model_providers.js` | 供应商模板、模型清单、`completeEndpoint` 纯函数 | 新增 |
| `static/js/views/workspace.js` | orb 拖动/点击阈值/展开收缩/位置复用；焦点与 ARIA | 修改 |
| `static/js/views/settings.js` | 供应商下拉、模型下拉、地址联动、补齐提示、保存校验 | 修改 |
| `static/js/panel_prefs.js` | 新增可测纯函数 `isClickGesture(dx,dy,threshold)`（或保留在 workspace 内部） | 修改（可选） |
| `static/css/layout.css` | orb 拖动态、展开锚点、收缩动画 | 修改 |
| `static/css/components.css` | 设置页供应商/模型下拉、补齐提示样式 | 修改 |
| `tests_js/model_providers.test.js` | 端点补齐与模板单测 | 新增 |
| `tests/test_r14_frontend_static.py` | 静态结构与安全断言 | 新增 |

**不动面**：`app/`、`core/`、`infra/`、`data/`、既有 API 契约、r9/r12/r13 后端与意图链；不新增 localStorage 键；不新增第三方依赖。

## 4.2 前端接口设计

### 4.2.1 `model_providers.js`

```js
export const PROVIDERS = [
  { id: "deepseek", name: "DeepSeek", baseUrl: "https://api.deepseek.com",
    authHint: "Bearer 凭证（sk-…）", models: ["deepseek-chat", "deepseek-reasoner", "deepseek-flash"] },
  { id: "zhipu", name: "智谱 GLM", baseUrl: "https://open.bigmodel.cn/api/paas/v4",
    authHint: "API Key（Bearer）", models: ["glm-4.5", "glm-4.5-air", "glm-4-plus", "glm-4-flash"] },
  { id: "openai", name: "OpenAI 兼容", baseUrl: "https://api.openai.com/v1",
    authHint: "Bearer 凭证（sk-…）", models: ["gpt-4o", "gpt-4o-mini", "o3-mini"] },
  { id: "qwen", name: "通义千问", baseUrl: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    authHint: "DashScope API Key", models: ["qwen-plus", "qwen-max", "qwen-turbo"] },
  { id: "moonshot", name: "Kimi / Moonshot", baseUrl: "https://api.moonshot.cn/v1",
    authHint: "Bearer 凭证", models: ["moonshot-v1-8k", "moonshot-v1-32k", "moonshot-v1-128k"] },
  { id: "custom", name: "自定义供应商", baseUrl: "", authHint: "按厂商文档填写", models: [] },
];

export function getProvider(id) { ... } // 未知 id 回退 custom
export function completeEndpoint(raw) { ... } // 见 4.4.3
```

模型清单定位：**便捷建议，不断言厂商当前有效性**；用户可随时手填覆盖（沿用 r7「规格不断言任何厂商的有效/无效模型名」口径）。

### 4.2.2 `workspace.js` 内部函数

| 函数 | 职责 |
| --- | --- |
| `onOrbPointerDown(event)` | 记录起点、`setPointerCapture`、进入待判定态 |
| `onOrbPointerMove(event)` | 位移 > 阈值则进入 `dragging`，实时更新球坐标 |
| `onOrbPointerUp(event)` | 位移 ≤ 阈值 → `toggleFloating(true)`；否则夹取并 `savePanelPrefs({floatingPosition})` |
| `applyOrbPosition(pos)` | 复用 `clampFloatingPosition` 夹取视口边界 |
| `toggleFloating(open)` | 展开时 `orb.hidden=true`、`floatWindow.classList.add("is-open")`、焦点进输入区；收缩反之并焦点回球 |
| `isClickGesture(dx, dy, threshold=4)` | 纯函数，`Math.hypot(dx,dy) <= threshold` |

## 4.3 数据模型

### 4.3.1 供应商模板

只读前端常量，字段 `{ id, name, baseUrl, authHint, models[] }`；不含任何凭据。`custom` 的 `baseUrl` 为空，触发自由输入分支。

### 4.3.2 持久化

- 球/窗位置：复用既有 `pr.agentPanel.floatingPosition = {x, y}`，继续经 `normalizePanelPrefs` / `clampFloatingPosition` 归一与夹取，**不新增键**。
- 模型配置：继续写入 `data/config/model.json` 既有 `address` 字段，前端提交补齐后的完整端点；`credential` 仅在有新输入时提交，前端不回显明文。
- 供应商选择本身不持久化（属于一次性便捷输入，不新增存储）。

## 4.4 组件与交互设计

### 4.4.1 悬浮球一体化（AR-56/AR-57/AP-15）

- 复用既有 `button#agent-fab` 作为 orb，保留 `id`、`aria-controls="agent-floating-window"`，新增 `aria-label="阅读助手悬浮球"` 与动态 `aria-expanded`。
- 展开：`orb.hidden = true` → `floatWindow.style.transformOrigin` 锚定球侧 → 加 `is-open`（240ms 非线性缓动）→ `requestAnimationFrame` 聚焦输入区。
- 收缩：移除 `is-open` → 过渡结束后 `orb.hidden = false` 并 `orb.focus()`；`aria-expanded=false`。
- 面板宿主 `agentHost` 仍通过 `floatSlot.appendChild/removeChild` 迁移，不重建实例。

### 4.4.2 拖动与点击阈值（AR-56/AR-58/VR-12）

```
pointerdown → 记录 start(x,y)、pending=true、setPointerCapture
pointermove → dx,dy；若 hypot > 4 则 dragging=true，orb.style.left/top = 夹取后的坐标
pointerup   → 若 dragging：夹取 + 持久化位置，不展开
              否则：toggleFloating(true)
```

阈值常量 `ORB_DRAG_THRESHOLD = 4` 单点定义；`pointercancel` 复位状态。位置写入前统一 `clampFloatingPosition(pos, viewport, orbSize)`，避免跑出视口。

### 4.4.3 端点补齐算法 `completeEndpoint`（AR-61/VR-16）

```js
export function completeEndpoint(raw) {
  const value = String(raw ?? "").trim();
  if (!value) return { ok: false, reason: "empty", value };
  let url;
  try { url = new URL(value); } catch { return { ok: false, reason: "invalid", value }; }
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    return { ok: false, reason: "scheme", value };
  }
  const path = url.pathname.replace(/\/+$/, ""); // 去末尾斜杠
  let next = path;
  if (/\/chat\/completions$/i.test(path)) {
    next = path; // 完整端点原样，不重复追加
  } else if (path === "") {
    next = "/chat/completions";
  } else {
    next = path + "/chat/completions"; // /v1、/api/paas/v4、/compatible-mode/v1 等统一追加
  }
  return { ok: true, value: url.origin + next, appended: next !== path };
}
```

| 输入 | 输出 | 说明 |
| --- | --- | --- |
| `https://api.deepseek.com` | `https://api.deepseek.com/chat/completions` | 域名根 |
| `https://api.openai.com/v1/` | `https://api.openai.com/v1/chat/completions` | /v1 + 末尾斜杠归一 |
| `https://open.bigmodel.cn/api/paas/v4` | `https://open.bigmodel.cn/api/paas/v4/chat/completions` | GLM 路径 |
| `https://dashscope.aliyuncs.com/compatible-mode/v1` | `…/compatible-mode/v1/chat/completions` | 通义兼容前缀 |
| `https://x.com/chat/completions` | 原样 | 幂等，不二次追加 |
| `ftp://x` / `abc` / 空 | `ok:false` | 校验失败，阻止保存 |

设计说明：丢弃 query/hash（端点不应携带），保存前在提示中展示最终完整端点；后端 r7 归一化对完整端点原样使用，二者幂等一致。

### 4.4.4 设置页联动（AR-59/AR-60/AR-62/AP-17）

```
[供应商 ▾] ──change──▶ 预填地址 + 填充模型下拉 + 展示鉴权提示
[地址]     ──input───▶ completeEndpoint 实时预览「将请求：…」
[模型 ▾/手填]          预置清单可选，允许自定义覆盖
[凭证]                 password，placeholder 提示已保存，不回显明文
[保存] ──▶ 校验 ok → PUT /api/v1/settings/model { address: 完整端点, credential?, model? }
[测试] ──▶ 离线时禁用；否则 POST /api/v1/settings/model/test
```

- `custom` 供应商：地址与模型均为自由输入，仍实时补齐预览。
- 预置供应商：地址预填 `baseUrl` 但可编辑；用户编辑后仍按同一 `completeEndpoint` 规则处理。
- 保存失败：`completeEndpoint.ok=false` 时 `toastWarn` 并中止，不写配置。
- 离线：沿用既有 `settings.offline` 判定，禁用测试按钮，全程零外发。

### 4.4.5 与 r7 归一化兼容

- 前端只负责**提交前规范化**；后端请求构造期三分支归一化保持不变。
- 提交完整端点 → 命中 r7「以 `/chat/completions` 结尾原样使用」分支，不重复追加。
- 配置保留用户最终提交值；不自动回写原始输入，避免与 r7「归一化不写回配置」冲突。

## 4.5 无障碍与键盘（AP-15/VR-13）

| 元素 | 语义 |
| --- | --- |
| orb | 原生 `button`，`aria-label`、`aria-expanded`、`aria-controls` |
| 窗口 | `role="dialog"`、`aria-label`、**不设** `aria-modal` |
| 展开 | 焦点进入面板输入区 |
| Esc | `stopPropagation` → 收缩 → 焦点回 orb |
| Tab | 窗口内末项 → orb；orb → 窗口首项（非陷阱，可退出） |

## 4.6 测试策略

### 4.6.1 纯函数单测（`node --test`）

- `tests_js/model_providers.test.js`：`completeEndpoint` 六类边界 + 非法输入 + 幂等（重复调用值不变）；`PROVIDERS` 含 deepseek/zhipu 且无凭据字段；`getProvider("unknown")` 回退 custom。
- `tests_js/panel_prefs.test.js` 扩容：`isClickGesture` 阈值上下边界（若采用该函数）。

### 4.6.2 静态结构断言（unittest）

`tests/test_r14_frontend_static.py`：
1. `model_providers.js` 存在且导出 `PROVIDERS` / `completeEndpoint`。
2. 新模块无 `fetch(` / `XMLHttpRequest` / `localStorage` / `api.js`。
3. `settings.js` 引用 `completeEndpoint` 与供应商下拉；无明文凭据键名。
4. orb 仍有 `aria-expanded` / `aria-controls`；窗口无 `aria-modal`。
5. `index.html` 脚本数不增加；无新增第三方依赖。
6. 后端路径 git 状态零改动（git 不可用则 skip）。

### 4.6.3 回归红线

- Python 535 项（r13 前基线）+ 前端 61 项（r13 后基线）全绿；新增用例仅以新文件/新方法加入，不改写既有断言语义。
- 真实浏览器拖动、点击、键盘与厂商真实连通性列为人工验收项，未执行须在交付中标注「未验证」。

## 4.7 需求映射表

| 需求 | 设计小节 | 验收 |
| --- | --- | --- |
| AR-56 悬浮球拖动与位置记忆 | 4.1.2、4.4.2 | VR-12 |
| AR-57 展开/收缩同一对象 | 4.1.1、4.4.1 | VR-12、VR-14 |
| AR-58 点击/拖动区分 | 4.4.2 | VR-12 |
| AR-59 供应商下拉与默认参数 | 4.2.1、4.4.4 | VR-15 |
| AR-60 模型下拉按供应商 | 4.2.1、4.4.4 | VR-15 |
| AR-61 端点自动补齐 | 4.4.3 | VR-16 |
| AR-62 保存前校验与提示 | 4.4.3、4.4.4 | VR-16、VR-17 |
| AP-15 悬浮球无障碍 | 4.5 | VR-13 |
| AP-16 展开/收缩动画锚点 | 4.4.1 | VR-12 |
| AP-17 设置页联动 | 4.4.4 | VR-15、VR-17 |

## 4.8 风险与回滚

### 4.8.1 风险矩阵

| # | 风险 | 触发 | 影响 | 缓解 |
| --- | --- | --- | --- | --- |
| R1 | 球/窗状态不同步 | 拖动中触发 click 或 Esc 与过渡竞争 | 球隐藏但窗未开/反之 | 单一 `toggleFloating` 出口 + `dragging` 守卫 + 状态类判定 |
| R2 | 拖动误触展开 | 阈值过小或未抑制 click | 想拖却展开 | `isClickGesture` 纯函数 + `dragging` 时 `preventDefault` |
| R3 | 端点重复追加 | 未判 `/chat/completions` 结尾 | 404 | 正则尾判 + 幂等单测 |
| R4 | GLM 路径特例遗漏 | 仅处理 `/v1` | GLM 404 | 通用「非完整端点追加」+ GLM 用例 |
| R5 | 前端回写破坏 r7 | 把补齐值当原始配置回写 | 归一化口径漂移 | 只提交完整端点、不回写原始输入 |
| R6 | 凭据泄露 | 下拉/提示回显凭证 | 安全事故 | 凭证仅 password 输入，模板无凭据字段 |
| R7 | 离线拉取模型 | 误接 `/models` 接口 | 违反零外发 | 本轮默认静态清单，不实现拉取 |

### 4.8.2 回滚策略

1. 悬浮球一体化回滚：恢复 r13 独立 FAB + 窗口（保留 `toggleFloating` 与位置记忆），移除 orb 拖动/隐藏逻辑。
2. 供应商/模型下拉回滚：`model_providers.js` 为纯前端模块，移除设置页下拉即回到三自由输入；`completeEndpoint` 不参与后端请求。
3. 后端零回滚：本增量不改后端与契约，仅回退前端静态资源。

# 变更记录（Change Log，r14 增量）

| 日期 | 变更 | 说明 | 对应需求 |
| --- | --- | --- | --- |
| 2026-12-03 | 新增「增量 r14」技术设计 | 在 design.md 末尾接续，新增 `# 增量 r14 技术设计`（4.1～4.8），覆盖悬浮球与窗口一体化、拖动/点击阈值、供应商/模型下拉与端点补齐，后端契约零变更 | AR-56～AR-62、AP-15～AP-17、VR-12～VR-17 |
| 2026-12-03 | 规划新增纯前端模块与测试 | 新增 `model_providers.js` 与 `tests_js/model_providers.test.js`、`tests/test_r14_frontend_static.py`；改造 `workspace.js`、`settings.js`、两份 CSS；不新增 localStorage 键 | AR-56～AR-62、VR-12～VR-17 |
| 2026-12-03 | 固化默认决策 | ①模型清单默认静态预置，运行时拉取列为后续增强；②端点补齐采用幂等通用追加 + GLM 路径用例；③展开时球隐藏、收缩回球；④拖动阈值 4px；⑤本轮后端零改动 | AR-56～AR-62、AP-15～AP-17 |
# 增量 r15 技术设计：自然语言速读/比较真实驱动功能区（2026-12-06）

> 对应 spec.md「增量 r15」（AR-63～AR-75、AP-18～AP-22、VR-18～VR-24）。本节接续 r14，采用 `5.x` 编号。定位：修正自然语言路径与结构化按钮路径的行为不一致，使两条入口复用同一套技能、同一条结果记录与同一套功能区展示；**不新增端点、不新增意图类别/终止原因、不改 r9 五路与 r12 两级链、不改 r13/r14 面板语义**。

## 5.1 实现模型

### 5.1.1 总体架构与根因映射

| 根因（现状代码） | r15 设计应对 |
| --- | --- |
| `core/agent/intent.py:212` 以词表子串命中次数计数；比较/速读词表重叠 | 改为「去重任务集合」纯函数，按技能簇归并，同义/包含/重叠只算一个任务 |
| `app/agent_service.py:201` 门 2 在模型前按计数短路 | 门 2 仅在**真实多任务**（不同技能簇 ≥2）时短路；单任务进入模型，离线/失败再规则兜底 |
| `agent_panel.js:88-134` 内联完整结果；`:92/:96` 读 `label/points` | 聊天只留一行摘要+查看入口；速读字段统一 `section.name/items`；完整结果由功能区渲染 |
| `agent_panel.js:805` 慢任务读 `trace.result`；后台补全不写结果引用 | 任务终态 `result` 提供实体标识；trace 终态补 `result_ref`；前端按标识读实体 |
| `workspace.js:630` 同 tab 早退；`context.js` bus 无发布订阅 | workspace 暴露 `openResult/refreshTab`，`switchTab` 支持 `force`；面板回调注入，不引入全局事件总线 |
| 版本变化在后台只改 trace，task 仍 completed | 异步终态以 trace 的 `status/termination_reason` 为判定源，避免把旧结果当新结果 |

```
浏览器
├─ agent_panel.js     发送/摘要/查看入口/慢任务轮询 → 产出 ResultRef
├─ result_nav.js      纯函数：结果引用构造、同 tab 判定、摘要文案
└─ workspace.js       openResult(ref) / refreshTab(tab) / switchTab(tab,{force})
        ├─ card.js    读取 viewing.card → GET /papers/{pid}/card → 渲染五栏目
        └─ compare.js 读取 viewing.table → GET /comparisons/{tid} → 渲染对比表

后端
├─ core/agent/intent.py          detect_task_set(text)（技能簇去重）
├─ core/agent/result_ref.py      for_card / for_table（集中定义，纯函数）
├─ app/agent_service.py          门 2 去重判定；后台补全写 result_ref；失败不写 error
├─ app/card_service.py           任务 result={card_id}（既有，不改）
└─ app/compare_service.py        任务 result={table_id}（既有，不改）
```

**文件改动面**：新增 `core/agent/result_ref.py`、`static/js/result_nav.js`；修改 `intent.py`、`agent_service.py`、`agent_panel.js`、`workspace.js`、`task_registry.js`（终态透传 task）。不动 `web/router` 与既有 API 字段语义，不新增 `<script>`。

### 5.1.2 意图判定：去重任务集合（AR-67/AR-68/AR-69）

**技能簇单点定义**（`intent.py`）：

```python
TASK_CLUSTERS = [
    ("speed_read", SPEED_READ_PATTERNS),
    ("comparison", COMPARISON_PATTERNS),
    ("metadata_query", METADATA_PATTERNS),
]

def detect_task_set(text):
    text = text or ""
    return [name for name, patterns in TASK_CLUSTERS
            if any(p in text for p in patterns)]

def _multi_task_count(text):      # 兼容包装，仅供既有调用面
    return len(detect_task_set(text))
```

判定规则：**同一簇内任意命中只计 1 个任务；不同簇各计 1 个**。`MULTI_TASK_SIGNALS` 保留为展示/顺序词诊断用途，不再用于计数。RAG 提问形态不计入技能簇。

**边界表**：

| 输入 | 命中簇 | 任务数 | 规则判定 |
| --- | --- | --- | --- |
| 生成速读卡 | speed_read | 1 | 速读路由，不澄清 |
| 速读这篇 | speed_read | 1 | 速读路由 |
| 比较一下 / 对比一下 / 横向比较 / 生成对比表 | comparison | 1 | 比较路由 |
| 比较这两篇的异同 | comparison（比较+异同同簇） | 1 | 比较路由 |
| 生成对比表并比较异同 | comparison | 1 | 比较路由 |
| 速读并比较 | speed_read + comparison | 2 | **真多任务，澄清且如实说明未执行** |
| 比较 P1 P2 并查作者 | comparison + metadata | 2 | 真多任务，澄清 |
| 先速读 P1 再比较 P1 P2 然后查作者 | 3 簇 | 3 | 有序多任务，澄清 |
| P1 的作者是谁 | metadata | 1 | 元数据路由 |
| 这篇讲了什么 | 无技能簇 | 0 | RAG，不触发多任务 |
| compare P1 P2 / speed read P1 | comparison / speed_read | 1 | 对应路由 |

**两级链调整**（`agent_service._judge_intent`）：

```text
门 1 越界词表前置：不变，命中直接拒、模型 0 次
门 2 多任务：if not action and len(detect_task_set(text)) >= 2 -> 规则兜底
门 3 action 结构化：不变
门 4 模型可用门：不变（离线/未启用 -> 规则兜底）
模型路径 -> 采纳三分支 -> 合成 action 回喂 intent.judge（后置校验复用）
```

关键语义：门 2 只短路**真实多任务**，单任务永不因重叠词被截断；在线单任务进入模型，模型失败按既有四值降级回规则；离线仍走规则，`judge_method` 如实记录。**不扩充技能词表作为主路径**。`intent.judge` 优先级 2 同步改用 `detect_task_set`；有序多任务文案改为「本次不会自动执行任何子任务，请分步提交」，不再声称「已执行第一个动作」，终止原因仍为 `ambiguous_request`，不新增枚举。

### 5.1.3 后端结果引用与慢任务补全（AR-63/AR-64/AR-65/AR-72）

**结果标识现状**：`card_service.generate_async` 已写 `result={"card_id": ...}`，`compare_service.generate_async` 已写 `result={"table_id": ...}`；`agent_service._collect_skill_result` 已设置 `result_id` 与 `result_ref`。缺的是**后台补全未写 `result_ref`**，且失败分支传入白名单外的 `error` 字段。

**结果引用构造**（新增 `core/agent/result_ref.py`，纯函数）：

```python
def for_card(card_id):
    return {"type": "card", "card_id": card_id}

def for_table(table_id):
    return {"type": "table", "table_id": table_id}
```

保持既有 trace 结构不变（`{"type":"card","card_id":...}` / `{"type":"table","table_id":...}`），不携带正文、路径、凭据。

**后台补全调整**（`_spawn_background_poll`）：

```text
成功：
  result = _collect_skill_result(...)          # 已设置 self.result_id/self.result_ref
  updates = {status:"success", termination_reason:"completed",
             task_id, result_id, result_ref: self.result_ref,
             citation_check, finished_at, steps, adaptations}
  trace_store.update_trace(trace_id, updates)  # result_ref 已在白名单

失败：
  updates = {status:"failed", termination_reason: reason,
             task_id, finished_at}              # 去掉 error（白名单无此字段）
  trace_store.update_trace(...)

版本失效：
  updates = {status:"failed", termination_reason:"version_invalid",
             task_id, finished_at}
```

`update_trace` 白名单（`app/trace_store.py:184-198`）已含 `result_ref`，**不新增字段**；失败原因由 `termination_reason` 表达（`task_timeout/tool_failure/version_invalid`），同步响应仍保留 `error`。成功 trace 同时具备 `result_id` 与 `result_ref`；失败 trace 必有终止原因，二者不同时缺失。

**同步路径**：响应既有 `result_id` 与 `result` 已足够；前端以 `result_id` 为等价结果标识，不新增响应字段。**精确结果定位**：速读卡按 `paper_id`（同批次同论文有效卡唯一，`_find_valid_card`），对比表按 `table_id`（`get_table` 精确读取），禁止「最新卡/最新表」。

### 5.1.4 前端结果驱动（AR-66/AR-70/AR-71/AR-73/AP-18～AP-22）

**新增纯函数模块 `static/js/result_nav.js`**（零 DOM、零网络，可 `node --test`）：

```js
export const NATURAL_SKILL_NAV_ENABLED = true;

export function resultRefFromResponse(route, data) {
  if (route === "speed_read") {
    const paperId = data?.result?.header?.paper_id
      || (data?.intent?.paper_ids || [])[0] || null;
    if (!paperId) return null;
    return { type: "card", paperId, cardId: data?.result_id || data?.result?.card_id || null };
  }
  if (route === "comparison") {
    const tableId = data?.result?.table_id || data?.result_id || null;
    return tableId ? { type: "table", tableId } : null;
  }
  return null;
}

export function resultRefFromTask(route, task, fallback) {
  if (route === "speed_read" || task?.type === "card") {
    const paperId = task?.paper_id || fallback?.paperId || null;
    return paperId ? { type: "card", paperId, cardId: task?.result?.card_id || null } : null;
  }
  if (route === "comparison" || task?.type === "compare") {
    const tableId = task?.result?.table_id || null;
    return tableId ? { type: "table", tableId } : null;
  }
  return null;
}

export function commandForRef(ref) {
  if (ref?.type === "card" && ref.paperId) return { tab: "card", viewing: { card: ref.paperId } };
  if (ref?.type === "table" && ref.tableId) return { tab: "compare", viewing: { table: ref.tableId } };
  return null;
}
```

**workspace 暴露结果驱动命令**：

```js
async function switchTab(tab, options = {}) {
  if (!TABS.includes(tab)) return;
  if (tab === currentTabRef && !options.force) return;   // 修复同 tab 早退
  updateBatchState(batchId, { tab });
  currentTabRef = tab; panelContext.tab = tab;
  renderTabs(tab); reportContext();
  await mountMain(tab);
}

async function refreshTab(tab) {
  if (tab === currentTabRef) await mountMain(tab);        // 同 tab 强制重挂
}

let lastCommandKey = "", lastCommandAt = 0;
async function openResult(ref) {
  const cmd = commandForRef(ref);
  if (!cmd) return;
  const key = cmd.tab + "|" + JSON.stringify(cmd.viewing);
  if (key === lastCommandKey && Date.now() - lastCommandAt < 500) return; // 防重复
  lastCommandKey = key; lastCommandAt = Date.now();
  setViewing(batchId, cmd.viewing);
  panelContext.viewing = cmd.viewing;
  if (cmd.tab === currentTabRef) await refreshTab(cmd.tab);
  else await switchTab(cmd.tab, { force: true });
}
```

`createAgentPanel` 的 `onOpenResult` 改为接收 `ResultRef`；workspace 注入 `(ref) => openResult(ref)`。切换/刷新只重挂主区域，**面板 DOM 不销毁**，草稿、范围手选、聊天记录、在途任务均保留；侧栏与悬浮窗共用同一面板实例与同一回调，行为一致。

**agent_panel 调整**：

- `speed_read`/`comparison` 不再调用完整 `renderSkillResult`；改为 `renderResultSummary`：一行显示结果类型、论文范围、状态、`trace_id` 与「查看结果」按钮。RAG 问答、元数据保持既有聊天呈现。
- 若摘要需要栏目/条目统计，统一读 `section.name` / `section.items`（`item.text`），**删除对 `section.label/points` 的依赖**。
- 同步成功：`const ref = resultRefFromResponse(data.route, data); if (ref) onOpenResult(ref);`，同时聊天保留摘要与入口。
- 异步：`pollTask` 终态后先 `GET /traces/{trace_id}` 校验终态：
  - `trace.status === "success"` → `ref = resultRefFromTask(route, task, { paperId: data.intent?.paper_ids?.[0] })` → `onOpenResult(ref)`；
  - `trace.status === "failed"` → 按 `trace.termination_reason` 显示失败/版本失效，不导航、不展示旧结果；
  - trace 读取失败 → 摘要提示「结果状态校验失败，可重试」，不伪造成功。
- 运行中：摘要显示「生成中 + task_id」，发送按钮禁用并以 `hasActiveTask` 查重；恢复轮询 `resumeBatchTasks` 的 `onTerminal(entry, task)` 透传终态任务，workspace 用同一 `resultRefFromTask` 驱动。`task_registry` 仅在终态回调增加第二参数，不新增持久化字段。

### 5.1.5 关键时序

```plantuml
@startuml
actor 用户
participant "agent_panel" as P
participant "workspace" as W
participant "card/compare 视图" as V
participant "后端" as B

用户 -> P: 发送「生成速读卡」
P -> B: POST /api/v1/agent
alt 同步成功
  B --> P: 200 {result_id, result, status:success}
  P -> P: resultRefFromResponse()
  P -> W: openResult({type:"card", paperId})
  W -> W: setViewing + refreshTab/switchTab(force)
  W -> V: mountMain(tab)
  V -> B: GET /papers/{pid}/card
  B --> V: 卡片实体
else 202 running
  B --> P: 202 {task_id, trace_id}
  P -> P: registerTask + pollTask
  P -> B: GET /tasks/{tid}
  B --> P: completed {result:{card_id}, paper_id}
  P -> B: GET /traces/{trace_id}
  B --> P: success + result_ref
  P -> W: openResult(resultRefFromTask)
  W -> V: 刷新/定位并读取实体
end
@enduml
```

## 5.2 接口设计

### 5.2.1 后端接口

| 接口 | 签名 | 职责 | 稳定性 |
| --- | --- | --- | --- |
| `detect_task_set` | `(text: str) -> list[str]` | 按技能簇返回去重任务集合，固定顺序 speed_read/comparison/metadata | 稳定（新增） |
| `result_ref.for_card` | `(card_id: str) -> dict` | 构造卡片结果引用，仅 type+id | 稳定（新增） |
| `result_ref.for_table` | `(table_id: str) -> dict` | 构造表格结果引用，仅 type+id | 稳定（新增） |
| `AgentSession._judge_intent` | 内部 | 门 2 改用 `detect_task_set`，其余门序不变 | 内部 |
| `_spawn_background_poll` | 内部 | 成功补 `result_ref`；失败只写终止原因 | 内部 |

**既有 API 契约不变**：`POST /api/v1/agent` 请求/响应字段语义不变；`GET /api/v1/tasks/{tid}` 的 `result` 仍为 `{card_id}` / `{table_id}`；`GET /api/v1/traces/{trace_id}` 的 `result_ref` 为既有白名单字段。**不新增端点、不新增请求字段**。

### 5.2.2 前端接口

| 模块/函数 | 签名 | 职责 |
| --- | --- | --- |
| `result_nav.resultRefFromResponse` | `(route, data) -> Ref\|null` | 同步响应 → 结果引用 |
| `result_nav.resultRefFromTask` | `(route, task, fallback) -> Ref\|null` | 任务终态 → 结果引用（card 用 `task.paper_id`） |
| `result_nav.commandForRef` | `(ref) -> {tab, viewing}\|null` | 结果引用 → 选项卡与查看对象 |
| `workspace.openResult` | `async (ref) -> void` | 写 viewing、同 tab 刷新/异 tab 切换、防重复 |
| `workspace.refreshTab` | `async (tab) -> void` | 同 tab 强制重挂 |
| `workspace.switchTab` | `async (tab, {force?}) -> void` | 修复同 tab 早退 |
| `agent_panel.onOpenResult` | `(ref) -> void` | 面板 → workspace 的唯一结果驱动入口 |

### 5.2.3 类型与边界约束

前端 `Ref` 为强类型判别联合：`{type:"card", paperId, cardId}` 或 `{type:"table", tableId}`；禁止 `any`，空值显式返回 `null`。后端 `result_ref` 仅允许 `type/card_id/table_id` 三个键；越界字段视为缺陷。

## 5.3 数据模型

### 5.3.1 结果引用

```plantuml
@startuml
class ResultRef {
  type: "card" | "table"
  card_id?: string
  table_id?: string
}
class Card {
  card_id: string
  header.paper_id: string
  status: "valid" | "superseded"
  sections: Section[]
}
class Table {
  table_id: string
  status: "valid" | "invalidated"
  columns: Column[]
  cells: map
}
ResultRef --> Card : card_id
ResultRef --> Table : table_id
@enduml
```

定位规则：卡片以 `paper_id` 为业务定位键、`card_id` 为实体标识；对比表以 `table_id` 为唯一定位键。结果引用不含正文、路径、凭据。

### 5.3.2 前端临时状态

仅使用既有 `batch_state.viewing = {card, table}` 与 `tasks[].resultRef`，**不新增持久化键**。`openResult` 的 `lastCommandKey/lastCommandAt` 为内存临时态，不落盘、不参与备份导出/导入。聊天摘要受既有 200 字摘录上限约束，不存整卡/整表。

### 5.3.3 trace 终态

成功：`status=success`、`termination_reason=completed`、`result_id`、`result_ref` 同时存在。失败：`status=failed`，`termination_reason ∈ {task_timeout, tool_failure, version_invalid, ...}`，`result_ref` 为空。**不复制结果正文进 trace**。

## 5.4 降级与失败（AR-74/AP-21）

| 场景 | 后端信号 | 前端识别 | 文案与动作 | 功能区 |
| --- | --- | --- | --- | --- |
| 越界拒答 | `status=rejected`, `out_of_scope_rejected` | 既有拒答卡 | 保留既有文案 | 不导航 |
| 澄清 | `clarification_needed`, `ambiguous_request` | `clarification` | 列出候选/拆分建议 | 不导航 |
| 技能失败 | `failed` + `error.code` | 错误码映射 | 「生成失败：…」+重试 | 不展示旧结果 |
| 模型不可用 | `degraded`, `model_unavailable_degraded` | 状态+原因 | 「已按规则执行（模型不可用）」 | 展示规则结果 |
| 离线 | `success`, `mode=offline_rule` | 模式字段 | 「离线规则执行」 | 展示结果，零外发 |
| 超时 | `failed`, `task_timeout` / `E_TIMEOUT` | 终止原因 | 「任务超时，可重试」 | 不导航 |
| 版本失效 | `failed`, `version_invalid` / `E_VERSION_CHANGED` | 终止原因 | 「版本已变化，请重新生成」 | 不展示旧版本为新结果 |
| 结果读取失败 | trace/ task 成功但 GET 实体失败 | `E_NOT_FOUND`/网络错误 | 「结果读取失败」+重试 | 保留旧内容但明确失败 |
| 表格失效 | `status=invalidated` | `showTable` 既有分支 | 「对比表已失效，请重新生成」 | 不渲染旧表 |
| 任务不可恢复 | 恢复轮询 404 | `lost` | 「任务不可恢复（服务可能已重启）」 | 不导航 |

原则：失败不写 `viewing`、不渲染伪造结果；降级必须说明「按规则执行」；错误文案禁止 `[object Object]`，每类失败必须有可点击动作。

## 5.5 兼容与回滚（AR-75）

| 开关 | 位置 | 默认 | 关闭效果 |
| --- | --- | --- | --- |
| `INTENT_TASK_SET_ENABLED` | `intent.py` | `True` | 回到旧 `_multi_task_count` 计数口径 |
| `AGENT_ASYNC_RESULT_REF_ENABLED` | `agent_service.py` | `True` | 后台补全不写 `result_ref`（仅状态） |
| `NATURAL_SKILL_NAV_ENABLED` | `result_nav.js` | `true` | 恢复聊天内联与手动查看，不自动切换/刷新 |

均为代码级开关，不进 `service.json`、设置页或持久化。回滚步骤：①前端开关置 `false`，行为回到 r14；②后端 `INTENT_TASK_SET_ENABLED=False` 恢复旧意图计数；③移除 `result_nav.js` 并还原 `agent_panel/workspace` 调用。历史 trace 缺 `result_ref` 时 `resultRefFromTrace` 返回 `null`，前端回退任务 `result`；历史卡片/表缺字段按既有 `missing/invalidated` 口径展示，不报错；不新增持久化键，r13/r14 面板与悬浮球语义不变。

## 5.6 测试策略

### 5.6.1 后端

- `tests/test_agent_task_set.py`（新增）：`detect_task_set` 覆盖 5.1.2 边界表全部 11 条；`judge("生成速读卡")` 不澄清；`judge("速读并比较")` 澄清且文案不含「已执行」；在线/离线门短路用 mock 断言单任务不进门 2。
- `tests/test_agent_result_ref.py`（新增）：`for_card/for_table` 字段白名单；`_collect_skill_result` 设置 `result_ref`；mock 慢任务验证 trace 成功有 `result_ref`、失败无 `result_ref` 且有 `termination_reason`、版本失效为 `version_invalid`；断言不写正文。
- `tests/test_agent_api.py` 新增方法（不改既有断言）：同步响应 `result_id` 与 trace `result_ref` 一致；`POST /agent` 仍返回 200/202。
- `tests/test_r15_frontend_static.py`（新增）：静态断言见 5.6.2。

### 5.6.2 前端（`node --test` + 静态断言）

- `tests_js/result_nav.test.js`（新增）：同步/任务/历史三类引用构造；`commandForRef` 两种类型；同 tab 判定；失败/版本失效摘要；空值返回 `null`。
- `tests_js/task_registry.test.js` 扩容：`onTerminal` 第二参数透传终态 task，既有断言不改。
- 静态断言：`agent_panel.js` 对 speed_read/comparison 不再调用完整 `renderSkillResult`，不含 `section.points`/`section.label`；`workspace.js` 存在 `openResult`、`refreshTab`、`switchTab(tab, {force})`；`result_nav.js` 无 `fetch(`/`XMLHttpRequest`/`localStorage`；`index.html` 脚本数不增；无 `package.json`/`node_modules`；路由注册数不变。

### 5.6.3 真实浏览器与真实模型

真实浏览器逐项：自动切换、同 tab 刷新、悬浮窗形态、草稿/范围不丢失、离线网络面板零请求、慢任务终态展示。真实模型：在线话术矩阵（AR-67/AR-69），模型不可用则标注「未验证」。未执行项必须在交付汇报显式标注，不得以测试替身冒充。

### 5.6.4 回归红线

既有 555 项 Python 与 75 项前端测试零失败；新增用例仅以新增文件/新增方法加入，不改写既有断言语义。后端不新增第三方依赖，前端零构建零框架。

## 5.7 风险矩阵与需求映射

### 5.7.1 风险矩阵

| # | 风险 | 触发 | 影响 | 缓解 |
| --- | --- | --- | --- | --- |
| R1 | 去重簇误并真多任务 | 簇映射过宽 | 多任务被当单任务执行 | 簇映射单点定义 + 边界表全量单测 + 真多任务统一澄清 |
| R2 | 单任务仍被模型判 unclear | 模型语义偏差 | 偶发澄清 | 规则兜底口径不变；真实模型复验；不以扩词表为主路径 |
| R3 | 重复渲染/事件循环 | 同步与轮询双触发 `openResult` | 视图抖动 | 500ms 同命令防抖 + `tabToken` 过期保护 + 单一 `openResult` 出口 |
| R4 | 同 tab 刷新丢草稿 | 重挂主区域 | 草稿/范围丢失 | 只重挂主区域，面板不销毁；`batch_state.drafts/agentScope` 不触碰 |
| R5 | 慢任务竞态 | task completed 但 trace 版本失效 | 展示旧结果 | 异步以 trace `status/termination_reason` 为判定源 |
| R6 | 结果定位取错表 | 用「最新表」规则 | 张冠李戴 | 按 `table_id` 精确读取；卡片按 `paper_id` 唯一有效卡 |
| R7 | 凭据/离线红线 | 新增摘要含正文或联网 | 安全事故 | `result_ref` 仅 id；离线零外发；不新增网络调用 |
| R8 | 历史兼容失败 | 旧 trace 无 `result_ref` | 报错 | 返回 `null` 回退 task.result；既有缺失口径兜底 |

### 5.7.2 需求映射表

| 需求 | 设计小节 | 验收 |
| --- | --- | --- |
| AR-63 同源结构化能力 | 5.1.3、5.2.1 | VR-19 |
| AR-64 结果引用可取得 | 5.1.3、5.3.3 | VR-20 |
| AR-65 结果精确定位 | 5.1.3、5.2.2、5.3.1 | VR-19 |
| AR-66 速读字段一致 | 5.1.4、5.2.2 | VR-21 |
| AR-67 单任务不误判 | 5.1.2 | VR-18 |
| AR-68 真多任务不虚报 | 5.1.2 | VR-18、VR-22 |
| AR-69 模型优先不被截断 | 5.1.2 | VR-18、VR-23 |
| AR-70 成功驱动功能区 | 5.1.4 | VR-21 |
| AR-71 同 tab 刷新 | 5.1.4 | VR-21 |
| AR-72 慢任务结果可取 | 5.1.3、5.1.4 | VR-20、VR-21 |
| AR-73 跨 tab/形态一致 | 5.1.4、5.5 | VR-21 |
| AR-74 降级失败如实 | 5.4 | VR-22 |
| AR-75 红线保持 | 5.5、5.6 | VR-23、VR-24 |
| AP-18 摘要与入口 | 5.1.4、5.4 | VR-21 |
| AP-19 定位与刷新 | 5.1.4 | VR-21 |
| AP-20 运行中/完成状态 | 5.1.4 | VR-21 |
| AP-21 失败与降级提示 | 5.4 | VR-22 |
| AP-22 跨 tab/形态不打断 | 5.1.4 | VR-21 |

## 5.8 变更记录（r15 增量）

| 日期 | 变更 | 说明 | 对应需求 |
| --- | --- | --- | --- |
| 2026-12-06 | 新增「增量 r15」技术设计 | 在 design.md 末尾接续 r14，新增 `5.1～5.8`；覆盖意图去重、结果引用、前端结果驱动、降级、回滚与测试 | AR-63～AR-75、AP-18～AP-22 |
| 2026-12-06 | 规划新增模块 | 新增 `core/agent/result_ref.py`、`static/js/result_nav.js` 及对应测试；修改 `intent.py`、`agent_service.py`、`agent_panel.js`、`workspace.js`、`task_registry.js` | AR-63/AR-69/AR-70/AR-72 |
| 2026-12-06 | 固化默认决策 | 成功即自动切换并刷新；聊天不内联完整结果；慢任务按结果标识取实体；真多任务首版统一澄清且如实说明未执行；不扩词表、不新增端点/持久化 | AR-67/AR-68/AR-70/AR-74 |
| 2026-12-06 | 明确回滚与红线 | 三个代码级开关；历史 trace 缺引用按 `null` 回退；555 Python + 75 前端只增不减；离线零外发；不改解析/检索/翻译链路 | AR-75、VR-23、VR-24 |
# 增量 r16 技术设计：PDF 原文左栏、选区引用与公式/视觉呈现（阶段 20，2026-12-06）

> 对应 spec.md「增量 r16」（AR-76～AR-86、AP-23～AP-27、VR-25～VR-32）。本节接续 r15，采用 `6.x` 编号。定位：在**不改** `core/pdfread`、`core/retrieval`、`core/translation`、`core/anchor` 锚点语义、`app/agent_service` 五路路由/终止原因、r11/r13/r14/r15 面板语义与既有 API 字段语义的前提下，新增「结果回看原文（左栏）、按锚点定位高亮、选区引用带入提问、LaTeX 公式渲染、受控页面视觉解析」；采用本地内置 PDF.js/KaTeX、批次工作区 PDF 落盘与既有模型通道的图像请求扩展。真实红线继续有效：仅回环、`data/` 与素材只读、凭据不外泄、离线时非必要外发为 0、不伪造证据、测试基线零失败。

## 6.0 设计边界、固定参数与第 11 章 a～h 取舍

### 6.0.1 与 spec 8.7 调整登记的对应关系

| 调整项 | spec 8.7 正式口径 | 本设计落点 |
| --- | --- | --- |
| PDF 前端渲染 | 本地内置 PDF.js，随交付托管，支持文本层/选区/高亮，离线可用 | 6.1.2 组件、6.1.3-B、6.2.2 前端接口 |
| LaTeX 渲染 | 本地内置 KaTeX/MathJax 完整渲染，仅不支持语法回退源码 | 6.1.3-D、6.2.2、6.4 |
| 视觉/OCR 外发 | 已配置模型且非离线时用户触发即可外发指定页图像 | 6.1.3-E、6.2.2、6.4 |
| PDF 原文留存 | 允许批次工作区保存原 PDF/可渲染副本，`data/` 与素材仍只读 | 6.1.3-F、6.3、6.5 |
| 静态资源/端点 | 允许新增本地内置前端静态资源；后端业务端点默认不新增，视觉复用既有模型通道 | 6.2.1、6.2.2 |

### 6.0.2 对 spec 第 11 章 a～h 的逐项决定

| 项 | spec 默认建议 | 本设计采用 | 理由 / 代价 |
| --- | --- | --- | --- |
| a PDF.js 选型 | 内置完整预构建包（含 worker/CMap） | **采用**：预构建 `.mjs` 包 + `pdf.worker.min.mjs` + `cmaps/` + `standard_fonts/`，托管到**项目根 `vendor/pdfjs/`**，`workerSrc` 指向本地 `/vendor/pdfjs/pdf.worker.min.mjs` | 放根 `vendor/` 而非 `static/`，是为不触碰既有 `test_zero_deps` 对 `static/` 的 `innerHTML`/外链扫描与 `.min.js` 禁令；`.mjs` 不是 `.min.js`，既有断言零修改。代价：新增 `/vendor/` 只读路由与 CSP `worker-src 'self'` |
| b LaTeX 选型 | KaTeX 优先，MathJax 备选 | **采用 KaTeX**：`vendor/katex/katex.mjs` + `katex.css` + `fonts/*.woff2`；不使用 MathJax | 体积小、无 eval、无网络；失败回退源码。代价：CSP 需允许 KaTeX 输出内联样式（见 6.0.3） |
| c 图像外发限额 | 2 页 / 1.5 MB / 3 MB，可多页但受上限 | **采用**：`MAX_VISION_PAGES=2`、`MAX_PAGE_BYTES=1.5 MB`、`MAX_VISION_BODY_BYTES=3 MB`；允许一次选多页但**逐页确认**，批量默认关闭 | 与文本 3000 字分别计量、共享单次外发预算；超限前端拒绝、后端复核 |
| d 落盘与备份 | 备份默认不含原文，容量沿用 | **采用**：原文存 `batches/<bid>/papers/<pid>/source.pdf`；备份**不含**原文；容量沿用 2 GB 工作区 / 300 MB 批次 / 50 MB 单文件 | 既有 `backup.export_zip` 的 `_is_pdf` 已跳过 PDF；本设计再显式跳过 `source.pdf`，避免魔数被改后误导出 |
| e 静态资源与端点 | 优先复用并扩展请求体，不新增业务端点 | **采用**：视觉解析复用 `POST /qa` 请求体扩展；**唯一新增只读端点** `GET .../source` 用于取 PDF 字节（列为「需授权增量」）。不新增视觉业务端点 | PDF.js 必须经 HTTP 取字节；`static/` 根不能指向工作区，`file://` 被回环/同源约束禁止，故该只读端点为不可替代的最小配套 |
| f 模型图像能力 | 先做连通性验证 | **先验证后启用**：`llm_client` 现仅发纯文本 `messages`；本设计新增 OpenAI 兼容 `content:[{type:"text"},{type:"image_url"}]`，先由连接测试/手工用例验证；不支持则 `vision_unsupported` 降级文本 | 不猜测供应商能力、不把失败伪装成功 |
| g 布局共存 | G1：宽屏收窄主区，中屏覆盖，窄屏抽屉互斥 | **采用 G1** | 宽屏 ≥1280 左栏收窄；1024–1279 覆盖主区；≤1024 覆盖式抽屉并与 Agent 抽屉互斥 |
| h 自动触发 | 不自动触发；批量逐页确认 | **采用**：打开左栏、翻页、选区、公式渲染均不触发视觉；视觉仅显式点击；批量入口默认隐藏 | 避免意外外发 |

### 6.0.3 必须登记的配套调整（安全策略 / 静态托管）

| 调整 | 现状 | r16 采用 | 不采用的替代与代价 |
| --- | --- | --- | --- |
| CSP `style-src` | `style-src 'self'`（`web/response.py`） | 追加 `'unsafe-inline'`：`style-src 'self' 'unsafe-inline'` | KaTeX 公式与 PDF.js 文本层大量使用内联样式；不改则公式与高亮不可用，只能退化为源码/无高亮。脚本源仍为 `'self'`，不放开内联脚本 |
| CSP `worker-src` | 未声明 | 新增 `worker-src 'self'` | PDF.js worker 为本地文件；不声明时部分浏览器回退失败 |
| CSP `img-src` | `img-src 'self' data:` | 追加 `blob:`：`img-src 'self' data: blob:` | PDF.js 页面内图像可能经 blob URL 解码；不放开则含图页可能渲染缺图 |
| 静态根 | 仅 `static/` | 新增只读 `/vendor/*` → 项目根 `vendor/`，独立 MIME 白名单与路径沙箱 | 放 `static/vendor/` 会命中既有 `test_zero_deps` 对 `static/` 的扫描，导致既有断言失败；放根 `vendor/` 保持既有断言语义不变 |
| 静态扩展名 | `.html/.css/.js/.svg/.png/.ico` | 追加 `.mjs/.bcmap/.pfb/.ttf/.woff2/.wasm`（仅 `/vendor/*`） | 不追加则 PDF.js worker/CMap/字体 404；主 `static/` 白名单不变 |
| 单文件静态上限 | 5 MB | `vendor` 路由沿用 5 MB；若所选 `pdf.worker.min.mjs` 超限，则仅将 **vendor 路由**上限调至 8 MB（主 `static/` 不变） | 不调则 worker 不可加载；调高仅影响本地只读第三方资源 |

### 6.0.4 明确不动面（评审可直接机检）

1. 不改 `core/pdfread/**`、`core/retrieval/**`、`core/translation/**` 的算法与常量；不改 `core/anchor.py` 的 `paper_id/page/para/quote` 语义与 `MAX_QUOTE_CHARS=200`。
2. 不改 `app/agent_service.py` 的五路路由、终止原因枚举、`judge_method`、r9/r12 两级链；选区引用只作为 RAG 分支的附加上下文，不新增 route、不新增 `trigger_source` 枚举。
3. 不改 `app/tasks.py`、`app/trace_store.py` 字段；视觉解析不写 trace/QARecord。
4. 不改既有 API 路径与既有字段语义；`POST /agent`、`POST /qa` 仅**追加可选字段**，缺省行为完全不变。
5. 不改 `data/` 中既有素材与用户原始文件；唯一新增业务写入为工作区 `batches/<bid>/papers/<pid>/source.pdf`。
6. 不改 r11 面板结构、r13 双形态、r14 悬浮球、r15 结果驱动；左栏为独立只读视图，不替代、不迁移 Agent 面板。

### 6.0.5 遗留待拍板点（不阻塞设计，但影响实现口径）

1. **「项目 `data/`」指代歧义**：默认 `--data-dir ./data` 即运行期工作区；spec 4.3.4 又写「不得写入 `data/`」。本设计按「工作区数据目录的批次子目录是唯一允许落点，不触碰 `data/` 下既有素材与用户原文件」执行，建议在实现前由用户确认该解释；若坚持 `data/` 完全不可写，则需把默认工作区迁到独立目录，否则 AR-86 无法落地。
2. **CSP 内联样式放宽**：见 6.0.3；建议批准 `style-src 'unsafe-inline'` 与 `worker-src/img-src` 的最小追加，否则公式与文本层高亮只能降级。
3. **PDF 字节只读端点**：见 6.2.2，属新增只读端点，需用户确认「需授权增量」。

## 6.1 实现模型

### 6.1.1 总体架构与数据流

```plantuml
@startuml
skinparam componentStyle rectangle
package "浏览器（原生 ES Module）" {
  [workspace.js\n布局/互斥/入口回调] as W
  [source_sidebar.js\n左栏容器/焦点/三形态] as S
  [source_pdf.js\nPDF.js 加载/渲染/缓存] as P
  [anchor_map.js\n锚点→文本层区间（纯函数）] as A
  [selection_quote.js\n选区→引用对象（纯函数）] as Q
  [math_render.js\n公式解析/KaTeX 渲染] as M
  [agent_panel.js\n摘要/引用条/发送] as G
  [card/compare/qa/citation\n结果语句渲染] as R
}
package "本地 HTTP（仅回环）" {
  [GET /vendor/*\n只读第三方静态] as V
  [GET /api/v1/.../source\n只读 PDF 字节] as F
  [POST /api/v1/agent\n+quotes 可选] as AG
  [POST /api/v1/batches/{bid}/qa\n+purpose/images 可选] as QA
}
package "后端" {
  [static_server\n路径沙箱/MIME] as SS
  [source_service\n保存/读取/校验] as SRC
  [ingest_service\n入库/落盘/删除] as IN
  [qa_service\n检索问答/视觉短路] as QS
  [vision_service\n门控/限额/降级] as VS
  [llm_client\n文本/视觉请求] as LLM
}
package "工作区（data_dir）" {
  database "batches/<bid>/papers/<pid>/source.pdf" as PDF
}
cloud "已配置模型（仅视觉，显式触发）" as MODEL

W --> S
R --> S : 查看原文(anchor)
S --> P
S --> A
S --> Q
S --> M
G --> M
G --> AG : quotes
S --> QS : 显式视觉请求
P --> F
F --> SRC
SRC --> PDF
IN --> PDF
V --> SS
SS --> V
QS --> VS
VS --> LLM
LLM --> MODEL
@enduml
```

**四条主数据流**：

1. **结果回看原文**：结果语句（速读卡条目/对比表单元格/问答引用/摘录）携带 `paper_id/page/para/quote` →「查看原文」入口 → `workspace.openSource(anchor)` → 左栏展开并进入加载态（≤1 s，不等待 PDF 解码）→ `source_pdf` 取 `/source` → PDF.js 建页与文本层 → `anchor_map` 在该页文本层匹配 `quote` → 滚动到目标页并叠加高亮（≤500 ms）。
2. **选区引用 → 提问**：PDF.js 文本层 `window.getSelection()` → `selection_quote.build()` 生成 `{paper_id,page,para,quote,label,source:"selection"}` → 引用条（可见、可移除、≤200 字）→ 用户输入问题并发送 → `agent_panel.buildPayload` 追加 `quotes` → `POST /agent` → `AgentSession` 透传 `qa_service.ask(..., selection_quotes=...)` → 聊天区回显引用条；离线时 `_maybe_assist` 不调用模型，仅检索摘录。不自动发送、不改写输入。
3. **公式呈现**：AI 输出/速读卡/问答/对比表文本 → `parseMathSegments` 切分 → KaTeX 本地渲染 → 行内/块级可区分；失败显示 TeX 源码与「公式渲染不可用」；PDF 原页视图保持原貌。
4. **页面视觉解析**：用户点击「视觉解析」→ 前端用 PDF.js 将指定页渲染为 canvas → 按 2 页/1.5 MB/3 MB 校验 → `POST /qa`（`purpose:"visual"`）→ 后端四条件门控 → `llm_client.complete_vision` → 结果标注「由模型视觉解析生成 · 第 N 页」；离线/未配置/失败/超时一律降级文本并如实标注；图像与结果不落盘、不入日志、不写记录。

### 6.1.2 服务/组件总体架构

#### 前端模块（新增与最小改动）

| 文件 | 类型 | 职责 | 约束 |
| --- | --- | --- | --- |
| `static/js/source_sidebar.js` | 新增 | 左栏容器、开合、加载/错误/空态、焦点与 Esc、宽屏/中屏/窄屏三形态、与 Agent 抽屉互斥 | 不销毁 Agent 面板；不触碰 `batch_state.drafts/tasks`；不新增 localStorage 键 |
| `static/js/source_pdf.js` | 新增 | 动态 `import()` 本地 PDF.js；`getDocument` 一次加载；页缓存（≤3 页 canvas）；缩放/翻页；文本层构建；高亮层 | 不重新解析整份文件；翻页/缩放零网络；失败给出重试/下载 |
| `static/js/anchor_map.js` | 新增（纯函数） | 文本归一化、`quote` 页内匹配区间、区间→文本层字符偏移、矩形合并 | 零 DOM/网络；仅页内匹配，禁止跨页模糊命中 |
| `static/js/selection_quote.js` | 新增（纯函数） | 选区归一化、按句界截断 200 字、引用对象构造、累计 800 字与条数上限 | 零 DOM/网络；不臆造、不补全 |
| `static/js/math_render.js` | 新增 | `parseMathSegments`（纯函数）+ KaTeX 动态本地加载 + DOM 渲染 + 源码复制；失败回退 | 输出经 `DOMParser` 解析，禁止 `innerHTML`；`trust:false`、`throwOnError:true` 后 try/catch |
| `static/js/vision_parse.js` | 新增 | 图像生成、限额校验（纯函数 `checkVisionLimits`）、调用 `/qa`、取消/超时、结果标注 | 图像仅内存；离线/未配置禁用；不自动触发 |
| `static/js/views/workspace.js` | 修改 | 挂载左栏、`openSource/closeSource`、三形态 class、窄屏互斥 | 只加不改：Agent 面板 DOM 不销毁；`openResult` 不变 |
| `static/js/components/citation.js` | 修改 | 引用徽标点击由「弹窗回查」增加「查看原文」左栏入口；保留既有弹窗作为回退 | 不删除既有 `openPassage` |
| `static/js/views/card.js`、`compare.js`、`qa.js` | 修改 | 在带有效锚点的结果语句旁加「查看原文」入口；正文走 `math_render.renderRichText` | 入口不改变结果内容；无锚点隐藏/禁用 |
| `static/js/components/agent_panel.js` | 修改 | 引用条渲染/移除、`buildPayload` 追加 `quotes`、发送前校验 | 不新增 `trigger_source` 枚举；草稿/在途任务不变 |
| `static/css/layout.css`、`components.css` | 修改 | 左栏三形态、公式块滚动、高亮/选区样式（与译文样式区分） | 不覆盖既有 r11/r13 布局语义 |

#### 后端模块（新增与最小改动）

| 文件 | 类型 | 职责 | 约束 |
| --- | --- | --- | --- |
| `app/source_service.py` | 新增 | `save_source`（原子写+配额）、`read_source`（校验+字节）、`has_source`、`remove_source`、`source_meta` | 只读写 `paper_dir/source.pdf`；不改素材；不记录文件名 |
| `app/vision_service.py` | 新增 | 四条件门控、限额复核、`parse_page`、失败/超时映射、结果标注 | 离线必不出网；图像不落盘/不入日志/不写记录 |
| `infra/llm_client.py` | 修改 | 新增 `complete_vision(cfg,prompt,images,timeout=30)`；OpenAI 兼容 `content` 数组；日志只记页数/字节/状态 | 不改既有 `complete/translate` 语义；不改 3000 字文本口径 |
| `app/ingest_service.py` | 修改 | 入库保存原文；重复上传补写；重解析覆盖；删除沿用 `paper_dir` 递归删除 | 保存前实际字节 `quota.precheck`；失败保留原文 |
| `app/qa_service.py` | 修改 | `purpose=visual` 短路到视觉解析（不检索、不写 QARecord）；`selection_quotes` 校验/注入/回显 | 既有 `ask` 缺省行为不变；离线仍 `_maybe_assist` 跳过 |
| `app/agent_service.py` | 修改 | `AgentSession` 接收并透传 `quotes` 到 RAG；不新增路由/终止原因 | 越界/范围/离线门控完全复用 |
| `web/handler.py` | 修改 | 注册 `GET .../source`；二进制 `Raw` 响应；校验 `quotes/images/purpose` | 不新增业务写端点；不改既有路由 |
| `web/static_server.py` | 修改 | 新增 `/vendor/*` 只读根、MIME/扩展名白名单 | 主 `static/` 白名单不变；路径沙箱 |
| `web/response.py` | 修改 | CSP 最小追加（见 6.0.3） | 不放宽 `script-src` |
| `web/router.py` | 不改 | 既有模板匹配 | — |
| `core/pdfread/**`、`core/retrieval/**`、`core/translation/**`、`core/anchor.py` | 不改 | 保护算法与锚点语义 | 静态断言机检 |

#### 交付目录增量

```text
passage_reading/
├─ vendor/                         # 新增：本地内置第三方预构建资源（只读）
│  ├─ pdfjs/
│  │  ├─ pdf.min.mjs               # 非 .min.js，既有零依赖断言不受影响
│  │  ├─ pdf.worker.min.mjs
│  │  ├─ cmaps/*.bcmap
│  │  └─ standard_fonts/*
│  └─ katex/
│     ├─ katex.mjs
│     ├─ katex.css
│     └─ fonts/*.woff2
├─ static/
│  ├─ js/source_sidebar.js、source_pdf.js、anchor_map.js、
│  │        selection_quote.js、math_render.js、vision_parse.js
│  └─ css/（左栏与公式样式增量）
└─ data/batches/<bid>/papers/<pid>/source.pdf   # 运行期生成，备份不含
```

**为什么放根 `vendor/`**：既有 `test_zero_deps.py` 会扫描 `static/` 的 `.js/.html` 是否含 `innerHTML`、是否外链，并全项目禁止 `.min.js`。第三方预构建包内部可能含 `innerHTML` 与压缩产物；将其放根 `vendor/`、使用 `.mjs` 扩展，可保持既有断言语义**零修改**，同时新增 r16 专用 vendor 审计用例。主业务代码仍无 `innerHTML`、无外链、无 `package.json`。

### 6.1.3 实现设计文档

#### A. 左栏生命周期、布局与互斥状态机

```plantuml
@startuml
[*] --> Closed
Closed --> Loading : openSource(anchor) / 点击「查看原文」
Loading --> Ready : PDF 首屏页渲染完成
Loading --> Error : 取字节失败 / PDF.js 加载失败 / 损坏
Ready --> Locating : 有锚点
Locating --> Ready : 高亮成功 / 降级为页码定位
Ready --> Closed : Esc / 关闭按钮
Error --> Loading : 重试
Ready --> Selecting : 文本层选区
Selecting --> Ready : 生成引用 / 取消
Ready --> VisionRunning : 点击「视觉解析」
VisionRunning --> Ready : 结果/降级/超时/取消
@enduml
```

**三形态规则（G1）**：

| 视口 | 左栏表现 | 与 Agent 面板关系 | 主区域 |
| --- | --- | --- | --- |
| ≥1280 px | grid 第三列（`--source-w: 420px`），主区收窄但 `min-width: 480px` | 右侧 Agent 列保持；互不覆盖 | 收窄，不重挂 |
| 1024–1279 px | 覆盖式面板（`position: fixed` 左侧，宽 `min(92vw, 480px)`） | Agent 仍为侧栏/悬浮；左栏覆盖主区，不改变 Agent 宽度 | 不变 |
| ≤1024 px | 覆盖式抽屉 + 遮罩，`z-index` 低于 Agent 抽屉 | **互斥**：打开左栏自动关闭 Agent 抽屉，反之亦然；焦点只进入一个 | 不变 |

**z-index 约定**：左栏 30、遮罩 35、Agent 抽屉 40、悬浮窗 45、modal 60。宽屏左栏为 grid 列，不使用 z-index 覆盖。

**焦点与不打断**：

1. 触发入口必须具备 `aria-label="查看原文 <label>"`、可键盘聚焦、`aria-expanded` 反映左栏状态。
2. 打开后焦点进入左栏关闭按钮或 PDF 容器（`tabindex=0`）；Esc 关闭并把焦点归还触发入口。
3. 开合只切换左栏节点与 grid class，**不重挂主区域、不销毁 Agent 面板**；`batch_state.drafts/agentScope/tasks` 不触碰。
4. 窄屏打开左栏前调用既有 `closeDrawer()`；打开 Agent 抽屉前调用 `closeSource({restoreFocus:false})`，避免双焦点。
5. 同一会话再次打开：读取内存 `sourceViewState[batchId]` 恢复上次论文/页码/锚点/缩放；刷新后模块重置、左栏默认关闭，点击结果时重新定位。

#### B. 锚点 → PDF.js 文本层定位与高亮（AR-78 / AP-24）

**为什么需要专门映射**：既有锚点的 `para` 由自研解析器（`core/pdfread`）定义，PDF.js 文本层没有「段落」概念；因此 `para` 只用于来源展示与后端校验，**定位匹配只使用 `page + quote`**，且只在锚点页内匹配。

**纯函数（`anchor_map.js`）**：

```text
normalizeForMatch(text) -> string
  合并空白、去首尾、保留标点；与 core.anchor._match_key 的“去空白”口径一致。

findQuoteRange(pageText, quote) -> {start,end} | null
  在单页归一化文本内 indexOf(quote)；多处命中取首个；找不到返回 null。
  禁止跨页、禁止关键词拆词模糊命中。

buildTextMap(items) -> {text, charToItem[]}
  按 PDF.js getTextContent().items 顺序拼接；每个归一化字符记录来源 item 与 item 内偏移。

rangeToRects(pageTextNode, start, end) -> Rect[]
  用 DOM Range 在文本层节点内选中 [start,end)，getClientRects() 合并同行矩形；
  输出相对页面容器的 {x,y,w,h}；该步骤在真实浏览器执行，纯函数部分只给区间。
```

**执行步骤**：

1. `source_pdf.ensureDocument()` 只加载一次 PDF（`getDocument({url, cMapUrl, cMapPacked:true, standardFontDataUrl, isEvalSupported:false})`），`pdfDoc` 与页缓存常驻；翻页/缩放只重绘 canvas，不重新 fetch。
2. 校验锚点：前端先做轻量校验（`paper_id` 匹配当前文档、`1 ≤ page ≤ numPages`、`quote` 非空且 ≤200）；后端在打开前已由结果数据保证，但 UI 仍按失败分支处理。
3. `page = await pdfDoc.getPage(anchor.page)`；`textContent = await page.getTextContent()`；构建文本层 DOM（自定义 span，`textContent` 写入，**不使用 PDF.js 内置 text layer 的 innerHTML 路径**）。
4. `normalizeForMatch` 后 `findQuoteRange`；成功则用 `Range` 选中并计算矩形，叠加 `.source-hl`（绝对定位、半透明黄底、不遮挡文字）；滚动目标页进入视口。
5. **降级**：
   - 页码有效但 `quote` 在该页文本层找不到 → 跳转到该页顶部，提示「无法精确定位原句，已定位到第 N 页」；不做关键词模糊匹配、不跨页搜索。
   - 页码越界 → 提示「无法定位原句」并停留在最近有效页（`clamp(1..numPages)`）。
   - 页面无文本层（扫描页）→ 正常显示页面图像，提示「该页不支持文本选取」，禁用选区引用，但保留「打开整篇/下载原文」。
6. **多锚点**：`targets` 按既有顺序去重；首个有效锚点为默认；左栏顶部提供「上一个/下一个锚点」按钮，切换不改变结果实体。
7. **高亮非批注**：高亮层是 DOM overlay，不写 PDF、不生成批注、不落盘；关闭左栏即移除。

**性能预算**：

| 动作 | 预算 | 手段 |
| --- | --- | --- |
| 点击到左栏可见 | ≤1 s | 先展开加载态，再异步取 PDF |
| 目标页首屏 | ≤2 s（50 MB 内） | 仅渲染目标页；页缓存 ≤3；`disableAutoFetch` 可按需开启 |
| 锚点跳转+高亮 | ≤500 ms | `pdfDoc` 与 `textContent` 已缓存；只做区间匹配与 DOM 定位 |
| 翻页/缩放 | 零网络、零重解析 | 复用 `pdfDoc`；只换 canvas/viewport |

#### C. 选区引用与提问注入（AR-79 / AR-80 / AP-25）

**构造（`selection_quote.js`，纯函数）**：

```text
normalizeSelection(text) -> string
  合并空白、去首尾；保留原始标点与大小写；不改写、不补全。

truncateAtSentence(text, limit=200) -> {text, truncated}
  超 200 字时从 200 向前找句界（。！？；.!?;）截断；找不到硬截 200；
  与 core/anchor.MAX_QUOTE_CHARS 同口径（静态测试断言两处均为 200）。

buildSelectionQuote({paperId, page, para, text, label}) -> SelectionQuote | null
  空文本/无 paperId/页码非法 → null；
  返回 {paper_id, page, para: para|nil, quote, label, source:"selection"}；
  不含文件名、路径、凭据、模型转述。

mergeQuotes(existing, next) -> {quotes, rejected}
  单条 ≤200 字；最多 3 条；累计 ≤800 字；超出拒绝并返回原因。
```

**交互流程**：

1. 用户在文本层拖选（或键盘 `Shift+方向键`）→ `selectionchange` 去抖 → 在选区附近显示浮动「引用」按钮（`aria-label="引用所选原文"`）；键盘用户可通过工具栏「引用选区」按钮触发。
2. 点击「引用」→ `buildSelectionQuote` → 引用条加入 `agent_panel` 的 `pendingQuotes`；显示来源 `P1 · 第 3 页 · 第 2 段` 与截断后原文；超 200 字提示「已按句界截断」。
3. 引用条可移除（按钮 `aria-label="移除引用"`）；移除后从 `pendingQuotes` 与下一次 payload 中删除。
4. 引用后输入框获得焦点，但**不自动发送**；用户输入问题并点击发送才提交。
5. 仅键盘路径：工具栏「从剪贴板引用」→ 读取剪贴板文本 → 绑定当前左栏论文/页码 → 生成引用；若剪贴板不可读，提供文本框粘贴。

**发送与后端注入**：

- `agent_panel.buildPayload` 追加可选 `quotes`（字段级扩展）：

```text
{ batch_id, text, trigger_source:"natural_language",
  paper_ids?,
  quotes?: [{paper_id, page, para?, quote}] }
```

- `web/handler.api_agent` 校验 `quotes`：数组、≤3 条、每字段类型、`quote` 1–200 字、`paths.check_paper_id`；非法返回 `E_FIELD_INVALID`，不进入编排。
- `AgentSession` 保存 `self.quotes`；仅在 `_run_rag` 调用 `qa_service.ask(..., selection_quotes=self.quotes)`；技能/元数据路由忽略 `quotes`（避免污染技能输入）。
- `qa_service` 校验：论文可读、`page` 在 `1..page_count`、`quote` 非空≤200；若 `para` 给出则校验段落存在且 `_match_key(quote)` 是段落子串，失败则**拒用该条并回显原因**（不静默丢弃）；若 `para` 为空（PDF 选区无法映射段落）则按「用户选区引用」接受，标注 `verified:false`，**不作为引用证据**。
- `_maybe_assist` 组装外发上下文时，把 `selection_quotes` 放在问题之后、检索 snippets 之前，受既有 3000 字总预算约束；离线时 `_maybe_assist` 直接返回，**零模型请求**。
- 响应 `result.selection_quotes` 回显（仅 `paper_id/page/para/quote/label/verified`），供聊天区引用条展示；不新增持久化记录。
- 失败：论文失效/不可读 → `E_PAPER_NOT_READY` 并阻止发送；引用超限 → 前端拒绝并提示；离线 → 正常检索摘录，引用条仍展示但标注「离线：未发送至模型」。

#### D. 公式解析与渲染管线（AR-81 / AP-26）

**解析（`math_render.parseMathSegments`，纯函数）**：

```text
parseMathSegments(text) -> Segment[]
  Segment = {type:"text", text} | {type:"inline"|"block", tex, raw}
  优先级：$$...$$ > \[...\] > $...$ > \(...\)
  $ 规则：起始 $ 后非空白、前非反斜杠；不解析 fenced code ```...``` 内内容；
  未配对/空公式按 text 原样保留；只切分，不改写。
```

**渲染契约**：

1. 首次调用时动态注入本地 `vendor/katex/katex.css` 与 `import()` `vendor/katex/katex.mjs`；**无 CDN、无运行时 npm**。
2. `katex.renderToString(tex, {displayMode, throwOnError:true, trust:false, strict:"ignore", output:"html"})`；失败 catch → 输出 `.math-fallback`：原始 TeX（`textContent`）+「公式渲染不可用」+ 复制按钮。
3. 成功输出用 `DOMParser.parseFromString(html, "text/html")` 解析并 `importNode` 插入，**禁止 `innerHTML`**（满足既有静态断言）。
4. 每个公式包裹 `.math-inline` / `.math-block`，`data-tex` 保存源码；块级 `overflow-x:auto`，不溢出容器；提供「查看 TeX / 复制」按钮（`navigator.clipboard` 失败回退 `textarea`）。
5. 渲染在 `requestIdleCallback`/微任务分批执行，单条 ≤100 ms、20 条 ≤500 ms；不阻塞输入框。
6. 适用范围：AI 聊天输出、速读卡条目、问答要点、对比表单元格、译文块原文；PDF 原页不改写。
7. 失败/降级：KaTeX 加载失败 → 所有公式按源码显示并标注「公式渲染不可用」；不显示空白、不删除公式。

#### E. 页面视觉解析：门控、限额、超时与降级（AR-82 / AR-83 / AP-27）

**四条件门控（后端唯一判定）**：

```text
can_vision(cfg, explicit_user_request) =
    explicit_user_request
    and cfg.offline == False
    and cfg.address 非空
    and cfg.last_test.ok == True
    and cfg.enabled == True        # 等价于 address + non-offline + last_test.ok
```

前端只做 UI 提示：读取 `GET /settings` 与 `GET /settings/model`，若 `offline` 或模型未配置/未通过连接测试则禁用按钮并显示具体原因；后端在 `vision_service.gate()` 再复核一次，**前端禁用不作为安全边界**。

**限额（前端预检 + 后端复核）**：

| 限额 | 值 | 行为 |
| --- | --- | --- |
| 单次页数 | 2 | 超出拒绝并提示「单次最多 2 页」 |
| 单页图像 | 1.5 MB | 先降 scale/quality；仍超则拒绝该页 |
| 请求体 | 3 MB | 含 base64 与 JSON 开销；超出拒绝 |
| 文本预算 | 3000 字 | 与既有文本外发分别计量，共享单次预算；视觉提示词短、不塞整篇 |
| 等待上限 | 30 s | 前端 `AbortController` + 后端读超时；可取消 |

**流程**：

1. 用户点击「视觉解析」（入口在左栏顶部，**不随打开左栏自动触发**）。
2. 前端 `page.render({canvasContext, viewport, transform})` 渲染当前页（scale 从 2.0 起，超限降至 1.5/1.0）；`canvas.toBlob("image/jpeg", 0.82)` → `FileReader`/`arrayBuffer` 转 base64；只在内存。
3. `checkVisionLimits` 预检；通过后 `POST /api/v1/batches/{bid}/qa`：

```text
{ purpose:"visual",
  paper_ids:[pid],
  question:"请解析本页版面、公式与图表，仅依据图像内容，不臆造。",
  images:[{page, mime:"image/jpeg", data:"<base64>"}],
  vision:{paper_id:pid, page, lang:"auto"} }
```

4. 后端 `qa_service.ask` 检测 `purpose=="visual"` → `vision_service.parse_page(...)`：
   - 复核门控与限额；离线 → `degraded_reason="offline"`，**不调用模型**；
   - 调用 `llm_client.complete_vision(cfg, prompt, images, timeout=30)`；
   - 成功 → `{status:"ok", text, page, source:"model_vision", elapsed_ms}`；
   - 模型 4xx/不支持图像 → `{status:"degraded", degraded_reason:"vision_unsupported"}`；
   - 超时 → `{status:"timeout", degraded_reason:"vision_timeout"}`；
   - 其他 → `{status:"failed", degraded_reason:"vision_upstream"}`；
   - **不写 QARecord、不写 trace、不落盘图像/结果**；日志只记 `page/bytes/status/elapsed_ms`。
5. 前端收到结果：在左栏底部或聊天区显示「由模型视觉解析生成 · 第 N 页」块，与原文引用视觉区分；降级时显示原因 + 「改用文本抽取」按钮（调用既有 `/qa` 文本路径或展示 `passage` 文本）。
6. 取消：用户点击取消 → `AbortController.abort()`，前端丢弃响应并释放 base64；后端请求可能继续至超时，但结果不缓存、不落盘。

**模型请求体（`complete_vision`）**：

```text
{ model, temperature:0, max_tokens:1200,
  messages:[{role:"user", content:[
    {type:"text", text: prompt},
    {type:"image_url", image_url:{url:"data:image/jpeg;base64,<...>"}}
  ]}]}
```

不发送文件名、路径、批次全量文本、凭据；`Authorization` 仅走既有请求头且不入日志。若供应商只接受纯文本 `messages`，`complete_vision` 捕获 4xx → `vision_unsupported`，前端降级文本并如实标注。

#### F. PDF 原文生命周期（AR-86 / VR-32）

| 阶段 | 行为 | 实现要点 |
| --- | --- | --- |
| 入库 | 校验通过、`_prepare` 分配 `paper_id` 后保存原文到 `paper_dir/source.pdf` | `atomic_write_bytes` 经 `WRITER` 串行；保存前 `quota.precheck(len(data), bid)`；写后 `quota.invalidate()`；`meta.json` 写 `source_pdf` 记录 |
| 重复上传 | 同 `sha256` 直接返回既有论文；若 `source.pdf` 缺失则补写 | 不重复解析、不重复计费；补写失败不阻断返回，但 `source_pdf.available=false` |
| 解析失败 | 保留 `source.pdf`，论文 `status=failed/unsupported` | 用户仍可看原文、重新解析；失败不删除原文 |
| 重新解析 | 覆盖同路径 `source.pdf`（同 sha 可跳过） | 版本 +1；既有失效联动不变 |
| 删除论文 | `remove_paper` 的 `shutil.rmtree(paper_dir)` 同步删除 | 无需新增删除代码；新增测试断言 |
| 删除批次/清理工作区 | `delete_batch`/`cleanup_batch` 递归删除批次目录 | 同步删除；其他批次零影响 |
| 备份导出 | **默认不含原文** | `backup.export_zip` 遍历时显式跳过 `source.pdf`（与既有 `_is_pdf` 双重保险） |
| 备份导入 | 原文不随备份恢复 | 导入后 `source_pdf.available=false`（以文件存在为准）；左栏提示重新导入 |
| 容量 | 原文计入工作区 2 GB / 批次 300 MB | 复用 `quota`；`source_pdf` 计入批次占用；不足 `E_STORAGE_QUOTA` |
| 迁移/重启 | `recover` 清理 `.tmp/.bak`，不误删 `source.pdf` | 不改 `recover` 逻辑；新增断言 `.tmp` 清理后原文仍在 |
| 审计 | 素材目录、用户原文件、`data/` 既有素材零修改 | 只读校验 + 路径沙箱；新增审计用例 |

## 6.2 接口设计

### 6.2.1 总体设计

**复用优先原则**：

1. 结果数据、锚点、问答、Agent 编排、离线门控、范围判定、引用校验全部复用既有链路；r16 **不新增** Agent 路由、终止原因、trace 字段、`trigger_source` 枚举。
2. 视觉解析复用 `POST /api/v1/batches/{bid}/qa`，通过可选 `purpose/images/vision` 字段短路到视觉分支；缺省（无 `purpose` 或 `purpose="qa"`）完全走既有问答。
3. 选区引用复用以 `POST /api/v1/agent`，通过可选 `quotes` 字段把引用带入 RAG；缺省行为不变。
4. PDF 字节读取无法复用既有端点：`static/` 根固定、`file://` 被同源/回环约束禁止、把工作区目录映射为静态根会扩大暴露面。因此**新增一个只读端点** `GET .../source`，列为「需授权增量」。

**路由计数变化**：既有路由清单为 44 条（`tests/test_api_contract.py` 的 `ROUTES`）。r16 仅新增 1 条只读 `GET .../source`，注册数变为 45。契约测试需在 `ROUTES` 追加该条并同步计数，属于**计数同步**，不改既有断言语义；不新增视觉端点，故不出现 46。

**鉴权与回环**：

| 约束 | 规则 |
| --- | --- |
| Host | 所有请求经既有 `security.check_host`，仅 `127.0.0.1/localhost` |
| Origin | 写请求经既有 `security.check_origin`；`GET source` 为只读，沿用 Host 校验 |
| 路径 | `paths.check_batch_id`、`paths.check_paper_id`、`paths.resolve_in(paper_dir, "source.pdf")`；拒绝 `..`、绝对路径、盘符 |
| 幂等 | `GET` 天然幂等；`POST /agent`、`POST /qa` 仍走既有 `Idempotency-Key` 语义 |
| 响应头 | 二进制 PDF 带 `X-Content-Type-Options:nosniff`、`Cache-Control:no-store`；文件名使用 `<pid>.pdf`，不回显用户原文件名 |
| 日志 | 不记录 PDF 文件名、本机路径、base64 图像；只记录接口名、状态、页数/字节数 |

**错误码复用**：r16 不新增错误码，优先复用既有清单：

| 场景 | 错误码 | 说明 |
| --- | --- | --- |
| 原文不存在/未保存 | `E_NOT_FOUND` | 前端提示「原文缺失，请重新导入」 |
| 原文损坏/非 PDF | `E_FILE_TYPE` | 前端提示「原文损坏，请重新导入」 |
| 路径穿越/越权 | `E_PATH_FORBIDDEN` | 既有 |
| 容量不足 | `E_STORAGE_QUOTA` / `E_DISK_FULL` | 保存前预检 |
| 引用非法/超限 | `E_FIELD_INVALID` | `detail.sub` 标明 `quotes` 字段 |
| 论文不可读 | `E_PAPER_NOT_READY` | 引用指向失效论文 |
| 离线 | `E_OFFLINE_BLOCKED` | 视觉请求后端兜底；前端应已禁用 |
| 模型不可用 | `E_MODEL_UNAVAILABLE` | 视觉降级，不冒充成功 |
| 视觉超时 | `E_TIMEOUT` | HTTP 归一为 503；响应体 `vision.status="timeout"` |

### 6.2.2 接口清单

#### 接口 46（新增，需授权）：`GET /api/v1/batches/{bid}/papers/{pid}/source`

| 项 | 内容 |
| --- | --- |
| 用途 | 返回批次工作区内该论文的原 PDF 字节，供本地 PDF.js 渲染；只读 |
| 稳定性 | 实验（r16 新增，需用户确认授权） |
| 请求 | 无 body；路径参数 `bid`、`pid`；可选查询 `download=1`（仅影响前端展示，不改变响应） |
| 成功响应 | `200 application/pdf`，body 为原始字节；`Content-Length`；`Content-Disposition: attachment; filename="<pid>.pdf"` |
| 前置条件 | 批次存在、论文存在、`source.pdf` 存在且前 5 字节为 `%PDF-`、大小 ≤50 MB |
| 后置条件 | 无写入；不改变任何状态；不写日志正文 |
| 异常 | `E_NOT_FOUND`（原文缺失）、`E_FILE_TYPE`（损坏）、`E_PATH_FORBIDDEN`（非法 id/路径）、`E_REQUEST_TOO_LARGE`（>50 MB） |
| 幂等 | 是（GET） |
| 实现落点 | `web/handler.api_paper_source` → `source_service.read_source` → `Raw(bytes, "application/pdf", filename="<pid>.pdf")` |
| 审计 | 仅读 `data_dir/batches/<bid>/papers/<pid>/source.pdf`；不触碰素材与用户原文件 |

**为什么必须新增**：PDF.js 需要 `fetch` 同源字节；浏览器不允许从任意本地路径读取；把 `data/` 挂到静态根会暴露整个工作区。该端点是最小只读代理，且受既有路径沙箱与回环约束。**若用户拒绝新增端点**，替代方案只能是「用户每次手动选择原 PDF 文件」——违反 AR-77/AR-86 的「刷新/重进无需重复选择」，代价是需求降级；本设计不采用。

#### 接口 47（字段级扩展，不新增端点）：`POST /api/v1/agent` 追加 `quotes`

| 项 | 内容 |
| --- | --- |
| 用途 | 选区引用带入 Agent 提问（AR-80） |
| 请求新增 | `quotes?: Array<{paper_id:string, page:int, para?:int, quote:string}>`；最多 3 条；`quote` 1–200 字 |
| 请求不变 | `batch_id`、`text`、`trigger_source`、`paper_ids`、`action`、`filters`、`environment` 语义不变；`trigger_source` 枚举不新增 |
| 成功响应新增 | `result.selection_quotes?: Array<{paper_id,page,para?,quote,label,verified:boolean}>`；仅 RAG 分支回显 |
| 校验 | 数组/字段类型/论文可读/页码在范围/长度；`para` 给出时校验段落包含；非法返回 `E_FIELD_INVALID` 或 `E_PAPER_NOT_READY` |
| 后置 | 引用不写入 trace；不写 QARecord 之外的新记录；离线不调用模型 |
| 兼容 | 旧客户端不传 `quotes`，行为与 r15 完全一致 |

#### 接口 48（字段级扩展，不新增端点）：`POST /api/v1/batches/{bid}/qa` 追加视觉字段

| 项 | 内容 |
| --- | --- |
| 用途 | 页面视觉解析（AR-82/AR-83），显式触发 |
| 请求新增 | `purpose?: "qa"|"visual"`（默认 `qa`）；`images?: Array<{page:int, mime:string, data:string}>`（base64，无 data URL 前缀）；`vision?: {paper_id:string, page:int, lang?:string}` |
| 请求不变 | `question`、`paper_ids`、`session_id`、`mode` 语义不变；`purpose` 缺省走既有检索问答 |
| 成功响应新增 | `vision?: {status:"ok"|"degraded"|"timeout"|"failed", text?, page, source:"model_vision", degraded_reason?, elapsed_ms}` |
| 门控 | 后端 `vision_service.gate()`：`offline=false` + `address` + `last_test.ok` + `enabled` + 显式 `purpose=visual`；任一不满足不外发 |
| 限额 | ≤2 页、单页 ≤1.5 MB、请求体 ≤3 MB；超限 `E_REQUEST_TOO_LARGE` 或 `E_FIELD_INVALID` |
| 后置 | 不写 QARecord、不写 trace、不落盘图像/结果；日志只记页数/字节/状态/耗时 |
| 兼容 | 旧客户端不传 `purpose/images`，行为与 r15 完全一致 |

#### 内部接口（非 HTTP）

| 模块/函数 | 签名 | 职责 |
| --- | --- | --- |
| `source_service.save_source` | `(bid, pid, data, sha256) -> SourcePdfRecord` | 原子写、配额预检、更新 meta |
| `source_service.read_source` | `(bid, pid) -> bytes` | 校验存在/魔数/大小，返回字节 |
| `source_service.has_source` | `(bid, pid) -> bool` | 以文件存在+魔数为准，不信任 meta 缓存 |
| `source_service.source_meta` | `(bid, pid) -> dict` | 返回可公开的 `{available,bytes,saved_at}`，不含路径 |
| `vision_service.gate` | `(cfg, explicit: bool) -> {ok, reason}` | 四条件门控，离线/未配置/未测通给出原因 |
| `vision_service.check_limits` | `(images) -> {ok, code, page_bytes, body_bytes}` | 页数/单页/请求体复核 |
| `vision_service.parse_page` | `(batch, request) -> VisionResult` | 调模型、超时/失败映射、结果标注 |
| `llm_client.complete_vision` | `(cfg, prompt, images, timeout=30) -> str` | OpenAI 兼容图像请求；不改既有 `complete/translate` |
| `qa_service.ask` | `(batch, question, paper_ids=None, session_id=None, mode="auto", max_quotes=None, selection_quotes=None)` | 追加可选参数；缺省行为不变 |
| `agent_service.AgentSession.__init__` | `..., quotes=None` | 保存引用，仅 RAG 分支使用 |

#### 前端接口

| 模块/函数 | 签名 | 职责 |
| --- | --- | --- |
| `source_sidebar.open` | `(target: SourceTarget) -> Promise<void>` | 展开左栏、加载、定位 |
| `source_sidebar.close` | `(opts?: {restoreFocus?: boolean}) -> void` | 关闭、可选归还焦点 |
| `source_sidebar.isOpen` | `() -> boolean` | 供 workspace 互斥判断 |
| `source_pdf.ensureDocument` | `(url: string) -> Promise<PDFDocumentProxy>` | 单次加载、worker/cmap 本地 |
| `source_pdf.renderPage` | `(pageNo: number, opts) -> Promise<PageHandle>` | 渲染/缓存/缩放 |
| `anchor_map.findQuoteRange` | `(pageText: string, quote: string) -> Range|null` | 纯函数，页内匹配 |
| `anchor_map.buildTextMap` | `(items) -> TextMap` | 纯函数，字符→item |
| `selection_quote.build` | `({paperId,page,para,text,label}) -> SelectionQuote|null` | 纯函数，200 字截断 |
| `selection_quote.merge` | `(existing, next) -> {quotes,rejected}` | 纯函数，3 条/800 字 |
| `math_render.parseMathSegments` | `(text) -> Segment[]` | 纯函数，公式切分 |
| `math_render.renderRichText` | `(text) -> DocumentFragment` | KaTeX 渲染，失败源码 |
| `vision_parse.checkVisionLimits` | `(images) -> {ok,code,pageBytes,bodyBytes}` | 纯函数，限额 |
| `vision_parse.run` | `(ctx, pageNo) -> Promise<VisionResult>` | 渲染图像、调用 `/qa`、取消/超时 |
| `workspace.openSource` | `(anchor) -> Promise<void>` | 唯一左栏入口（结果驱动） |
| `workspace.closeSource` | `(opts) -> void` | 关闭并处理焦点 |
| `agent_panel.addQuote` / `removeQuote` | `(quote) -> void` | 引用条增删 |
| `agent_panel.buildPayload` | `(batchId,text,resolution,quotes) -> object` | 追加 `quotes`，缺省不变 |

### 6.2.3 类型与边界约束

```text
SourceTarget =
  { paper_id:string, page:int, para?:int, quote?:string, label?:string,
    targets?: Anchor[] }                       // 多锚点时按顺序

SelectionQuote =
  { paper_id:string, page:int, para?:int, quote:string,
    label:string, source:"selection" }          // 不含路径/文件名/凭据

VisionImage = { page:int, mime:"image/jpeg"|"image/png", data:string }
VisionResult =
  | { status:"ok", text:string, page:int, source:"model_vision", elapsed_ms:int }
  | { status:"degraded"|"timeout"|"failed", page:int,
      degraded_reason:string, elapsed_ms:int }
```

强类型约束：

1. 前端禁止 `any`；无值返回 `null`，不返回 `undefined` 混用。
2. `quote` 长度以前端 200、后端 `MAX_QUOTE_CHARS=200` 双处一致；静态测试断言两处常量。
3. `SelectionQuote.para` 允许为空（PDF 选区无法映射段落）；为空时 `verified:false`，不得作为引用证据。
4. `VisionImage.data` 只允许 base64 字符，不含 `data:` 前缀；后端解码前校验长度与 MIME。
5. 所有可公开响应不含 `path/file_name/credential` 字段；`source_pdf` 元数据只含 `available/bytes/saved_at`。

## 6.3 数据模型

### 6.3.1 设计目标

1. **原文可回看**：论文入库后原文随批次保存，刷新/重进无需重复上传；删除论文/批次同步删除。
2. **UI 态不落盘**：当前论文、页码、锚点、缩放、开合为会话内内存态，不新增 localStorage 键、不参与备份导出/导入（spec 8.1）。
3. **中间产物零持久化**：页面图像、渲染截图、视觉解析结果不写入工作区、备份、日志与任务记录（spec 8.6）。
4. **与既有数据兼容**：旧批次无 `source_pdf` 字段按「原文缺失」处理，不报错；旧结果缺锚点按「可打开整篇但不可精确定位」降级。

### 6.3.2 模型实现

```plantuml
@startuml
class Paper {
  paper_id: string
  version: int
  sha256: string
  page_count: int
  source_pdf: SourcePdfRecord
}
class SourcePdfRecord {
  available: boolean
  bytes: number
  sha256: string
  saved_at: string
  format_version: int
}
class SelectionQuote {
  paper_id: string
  page: number
  para: number | null
  quote: string
  label: string
  source: "selection"
}
class SourceViewState {
  batch_id: string
  paper_id: string | null
  page: number
  anchor: Anchor | null
  scale: number
  open: boolean
}
class VisionRequest {
  paper_id: string
  page: number
  images: VisionImage[]
  lang: string
}
class VisionResult {
  status: string
  page: number
  source: "model_vision"
  degraded_reason: string | null
}
Paper --> SourcePdfRecord : 1
SourceViewState --> SelectionQuote : 0..*
VisionRequest --> VisionImage : 1..2
VisionRequest --> VisionResult : 1
@enduml
```

#### 物理存储增量

| 相对路径 | 内容 | 写入频率 | 原子性 |
| --- | --- | --- | --- |
| `batches/<bid>/papers/<pid>/source.pdf` | 原 PDF 或等价可渲染副本 | 入库一次 / 重解析覆盖 | `atomic_write_bytes`（tmp+fsync+replace） |
| `batches/<bid>/papers/<pid>/meta.json` | 既有 `Paper` + 新增 `source_pdf` 子对象 | 入库/重解析 | 既有原子写 |
| 无新增文件 | 不建 `source.json`、不建图像目录、不建视觉缓存 | — | — |

**为什么复用 `meta.json` 而不建 `source.json`**：原文记录字段少（5 个），独立文件会增加一次原子写与自愈面；`meta.json` 已是论文元数据唯一来源，且 `repo.load_paper` 已读它。旧数据缺字段按 `{available:false}` 解释，无需迁移。

#### 字段约束

| 对象 | 字段 | 类型 | 约束 | 违反时 |
| --- | --- | --- | --- | --- |
| `Paper.source_pdf` | `available` | bool | 仅表示「上次保存成功」，读取以文件实际存在为准 | 读取时自愈为 `false` |
| `Paper.source_pdf` | `bytes` | int | 1–52 428 800（50 MB） | 拒绝保存 `E_FILE_SIZE` |
| `Paper.source_pdf` | `sha256` | string | 64 位十六进制，与原文一致 | 不一致视为损坏 |
| `Paper.source_pdf` | `saved_at` | datetime | ISO 8601 | 展示用，缺失不阻断 |
| `SelectionQuote` | `quote` | string | 1–200，按句界截断 | 超限拒绝/截断 |
| `SelectionQuote` | `para` | int \| null | 可得时 ≥1 且在页内 | 为空按未校验 |
| `SourceViewState` | — | 内存对象 | 按 `batchId` 索引，随页面卸载释放 | 不落盘 |
| `VisionImage` | `data` | string | base64，解码后 ≤1.5 MB | 拒绝该页 |
| `VisionRequest` | `images` | array | 1–2 页 | 拒绝 `E_FIELD_INVALID` |
| `VisionRequest` | 请求体 | int | ≤3 MB（含 JSON/base64 开销） | 拒绝 `E_REQUEST_TOO_LARGE` |

#### 容量与清理

| 规则 | 口径 |
| --- | --- |
| 单文件 | 50 MB（沿用 `ingest_service.MAX_FILE_BYTES`） |
| 单批次 | 300 MB（沿用 `quota.BATCH_LIMIT_BYTES`）；原文计入 |
| 工作区 | 2 GB（沿用 `quota.LIMIT_BYTES`）；80% 预警、95% 阻断 |
| 入库预检 | `quota.precheck(len(data), bid)` 在保存原文前执行；不足返回 `E_STORAGE_QUOTA` |
| 删除论文 | `paper_dir` 递归删除，原文同步删除 |
| 删除批次/清理工作区 | 批次目录递归删除，原文同步删除 |
| 备份 | 默认不含原文；导出显式跳过 `source.pdf` |
| 导入备份 | 原文不恢复；`source_pdf.available` 以实际文件为准，左栏提示重新导入 |

#### 会话内 UI 态（不新增持久化键）

| 字段 | 生命周期 | 说明 |
| --- | --- | --- |
| `batch_id` | 工作区挂载期 | 用于按批次隔离状态 |
| `paper_id` | 会话内 | 当前左栏论文；关闭保留，再次打开恢复 |
| `page` | 会话内 | 当前页码；刷新后重置 |
| `anchor` | 会话内 | 上次锚点；用于多锚点切换 |
| `scale` | 会话内 | 缩放；不写 localStorage |
| `open` | 会话内 | 开合；刷新后默认关闭（spec 8.1-2） |

**与既有 `batch_state` 的边界**：`batch_state` 只保存 `tab/viewing/drafts/selections/tasks` 等既有键；左栏状态放在 `source_sidebar` 模块级 `Map<batchId, SourceViewState>`，**不写入 `batch_state`、不写 localStorage/sessionStorage**。刷新后左栏关闭；再次点击结果时按锚点重新定位。

**数据自愈**：`source_service.read_source` 发现文件缺失但 `meta.source_pdf.available=true` 时，不抛错给用户前先返回 `E_NOT_FOUND`，并（可选）在下次 `save_paper` 时把 `available` 置 `false`；不新增启动扫描，避免拖慢启动。

## 6.4 降级与失败矩阵

| 场景 | 触发/信号 | 前端识别 | 文案与动作 | 数据副作用 |
| --- | --- | --- | --- | --- |
| 批次原文缺失（旧批次/备份导入） | `GET source` → 404 `E_NOT_FOUND` | 左栏错误态 | 「原文缺失，请重新导入原 PDF」+「重新导入」入口 | 不渲染占位页、不展示旧文件；不写 meta |
| 原文损坏/非 PDF | `GET source` → 422 `E_FILE_TYPE` | 左栏错误态 | 「原文损坏，请重新导入」+ 重试 | 不删除损坏文件；不冒充原文 |
| PDF.js 加载失败 | 动态 `import()` 失败/worker 报错 | 左栏错误态 | 「本地渲染组件不可用」+ 重试 +「下载原文件」 | 不切到伪渲染；网络零外发 |
| 页面无文本层（扫描页） | `textContent.items` 为空 | 页面可显示、选区禁用 | 「该页不支持文本选取」+「改用文本摘录」 | 不生成引用；不自动 OCR |
| 锚点页码越界 | `page < 1` 或 `page > numPages` | 提示 + 停留最近有效页 | 「无法定位原句」+ 页码输入/上一页 | 高亮不施加；不改锚点 |
| 锚点摘录不在该页 | `findQuoteRange` 返回 null | 跳页但不精确高亮 | 「无法精确定位原句，已定位到第 N 页」 | 不做关键词模糊命中、不跨页搜索 |
| 多锚点部分失效 | 首个失败、后续有效 | 提供上一/下一锚点 | 自动切到首个有效锚点并提示 | 不改变结果实体 |
| 公式语法不支持 | KaTeX `throwOnError` 抛错 | 源码块 + 标注 | 「公式渲染不可用」+ 复制 TeX | 不改原文；不留空白 |
| KaTeX 资源加载失败 | 动态 import/CSS 失败 | 全局公式按源码显示 | 「公式渲染不可用（本地资源加载失败）」 | 不回退 CDN；零外发 |
| 模型未配置 | `GET /settings/model` 无 address/未测通 | 视觉按钮禁用 + 原因 | 「未配置模型，视觉解析不可用」+ 文本抽取 | 零外发 |
| 离线开关开启 | `GET /settings.offline=true` | 视觉按钮禁用 + 原因 | 「离线模式，视觉解析不可用」 | 零外发；后端兜底 `E_OFFLINE_BLOCKED` |
| 模型不支持图像 | 视觉请求 4xx/解析失败 | 结果块 `degraded` | 「视觉解析不可用，已使用文本抽取」+ 改用文本 | 不重试、不伪造 OCR |
| 视觉超时（>30 s） | `AbortController`/后端超时 | 结果块 `timeout` | 「视觉解析超时，已保留原文」+ 重试（手动） | 释放 base64；不缓存 |
| 用户取消 | 点击取消 | 恢复空闲态 | 「已取消视觉解析」 | 丢弃响应；不落盘 |
| 引用超 200 字 | `mergeQuotes` 拒绝 | 引用条提示 | 「已按句界截断至 200 字」 | 保留截断文本；不臆造 |
| 引用指向失效论文 | 后端 `E_PAPER_NOT_READY` | 发送失败 | 「该论文已失效，无法引用提问」+ 移除引用 | 不发送模型；保留草稿 |
| 配额不足（保存原文） | `quota.precheck` → `E_STORAGE_QUOTA` | 入库失败 | 「工作区容量不足，请清理后重试」 | 不入库/不落原文；无半写 |
| 路径穿越 | `E_PATH_FORBIDDEN` | 通用错误 | 「请求被拒绝」 | 不读任何文件；不泄露路径 |
| 备份导入无原文 | 文件不存在但 meta 标记 available | 左栏错误态 | 「备份不含原文，请重新导入」 | 读取时以文件为准；不改备份 |

**原则**：任何失败都必须有可读文案与可执行动作；不得白屏、不得用旧文件/占位页冒充原文、不得把模型猜测当原文、不得静默切换路径、不得自动重复请求。

## 6.5 兼容与回滚

### 6.5.1 代码级开关

| 开关 | 位置 | 默认 | 关闭效果 |
| --- | --- | --- | --- |
| `R16_SOURCE_SIDEBAR_ENABLED` | `source_sidebar.js` | `true` | 不显示「查看原文」入口、不挂载左栏；结果回退到既有 `citation.openPassage` 文本弹窗 |
| `R16_SELECTION_QUOTE_ENABLED` | `selection_quote.js` / `agent_panel.js` | `true` | 不显示选区「引用」与引用条；发送 payload 不含 `quotes` |
| `R16_VENDORED_MATH_ENABLED` | `math_render.js` | `true` | 不加载 KaTeX；公式按原始 TeX 文本显示（不标注失败） |
| `R16_VISION_PARSE_ENABLED` | `vision_parse.js` | `true` | 「视觉解析」入口隐藏；不生成图像、不发请求 |
| `SOURCE_PDF_STORE_ENABLED` | `ingest_service.py` | `true` | 入库不落原文；左栏提示「原文未保存」；已保存的旧原文仍可读 |
| `VISION_PARSE_ENABLED` | `vision_service.py` | `true` | `purpose=visual` 请求一律降级文本，**零外发**；前端提示「视觉解析已停用」 |

均为**代码级常量**，不进 `service.json`、设置页或持久化；关闭后不新增/不删除业务数据。

### 6.5.2 历史数据与形态兼容

1. **旧批次无 `source_pdf`**：`meta.json` 缺字段 → 左栏打开时 `has_source=false` → 提示重新导入；不报错、不渲染占位。
2. **旧结果缺锚点/锚点不完整**：入口隐藏或禁用并说明「该语句无原文定位」；仍允许「打开整篇」到第 1 页。
3. **旧 trace/任务**：不新增字段；r15 结果驱动链路不变；视觉解析不写 trace，历史 trace 读取不受影响。
4. **旧 QARecord**：`selection_quotes` 不写入记录；旧记录无该字段，读取默认空，不报错。
5. **形态兼容**：侧栏、悬浮窗、窄屏抽屉共用同一左栏实例与同一 `sourceViewState`；形态切换不产生第二份状态、不丢失当前论文/页码。
6. **API 兼容**：`POST /agent` 不传 `quotes`、`POST /qa` 不传 `purpose` 时，请求/响应与 r15 完全一致；新增字段均为可选。
7. **路由兼容**：仅新增 1 条只读 `GET .../source`；既有 44 条路径、方法、语义不变。

### 6.5.3 回滚步骤

1. 前端：将 `R16_SOURCE_SIDEBAR_ENABLED/R16_SELECTION_QUOTE_ENABLED/R16_VENDORED_MATH_ENABLED/R16_VISION_PARSE_ENABLED` 置 `false`，行为回到 r15（无左栏、无选区引用、公式源码、无视觉）。
2. 后端：将 `VISION_PARSE_ENABLED=False`（视觉零外发）、`SOURCE_PDF_STORE_ENABLED=False`（停止新增落盘）；已落原文保留，可按 AR-86 删除。
3. 移除：删除 `source_sidebar.js/source_pdf.js/anchor_map.js/selection_quote.js/math_render.js/vision_parse.js` 与 `/vendor` 路由，恢复 `workspace.js/citation.js/agent_panel.js` 的原调用；不影响既有数据结构。
4. 数据回滚：不需要迁移；`meta.source_pdf` 为可选字段，旧代码忽略；`source.pdf` 可按批次手动删除。
5. 回归：回滚后运行既有 555 Python + 75 前端测试，确认零失败。

### 6.5.4 与既有增量的边界确认

| 既有 | r16 关系 |
| --- | --- |
| r9 五路路由/终止原因 | 不变；选区引用只走既有 RAG 分支 |
| r11 面板结构/聊天隔离 | 不变；左栏为独立只读视图，不迁移面板 |
| r12 模型优先/越界前置/离线门控 | 不变；视觉请求不经过意图判定，但复用 `enabled/offline/last_test` 门控 |
| r13 范围手选/双形态 | 不变；左栏开合不中断任务归属与形态偏好 |
| r14 悬浮球/供应商/端点 | 不变；悬浮窗内「查看原文」入口与侧栏一致 |
| r15 结果驱动/同源结果/慢任务 | 不变；只在结果语句增加入口，不改变定位与展示口径 |
| 6.7/6.3 工作区白名单 | 左栏 UI 态不进入工作区；`source.pdf` 属批次工作区并登记；不新增持久化键 |
| `core/anchor.py` | 语义与 200 字上限不变；定位失败按既有校验结果处理 |

## 6.6 测试策略

### 6.6.1 后端 unittest（新增文件/新增方法，不改既有断言）

| 文件 | 覆盖 |
| --- | --- |
| `tests/test_r16_source_pdf.py` | 入库保存原文、`meta.source_pdf` 字段、原子写、重复上传补写、重解析覆盖、删除论文/批次同步删除、`recover` 不误删、备份导出排除 `source.pdf`、导入后无原文、配额不足拒绝、路径沙箱、素材/`data/` 既有文件零修改 |
| `tests/test_r16_selection_quote.py` | 200 字句界截断、3 条/800 字上限、`para` 缺失/给出两种校验、失效论文拒绝、离线不调用模型、`quotes` 字段白名单 |
| `tests/test_r16_vision.py` | 四条件门控（离线/未配置/未测通/未显式触发）、2 页/1.5 MB/3 MB 限额、mock 模型成功、4xx 不支持图像降级、超时、取消、不写 QARecord/trace、日志无图像/base64、离线零外发 |
| `tests/test_r16_frontend_static.py` | `vendor/` 存在且非 `.min.js`、无外链、主 `static/` 无 `innerHTML`、`/vendor` 路由存在、左栏/入口/公式/视觉开关常量存在、`index.html` 无新增外链、无 `package.json/node_modules` |
| `tests/test_api_contract.py`（新增方法） | `GET source` 返回 PDF/404/路径穿越、注册数 45、既有 44 条不变；`POST /agent` 带/不带 `quotes`；`POST /qa` 带/不带 `purpose` |

**基线约束**：既有 555 项 Python 全部通过；新增用例只加文件/方法，不改旧断言语义；路由计数同步为 45 属于新增路由的计数更新，不改变旧路由断言。

### 6.6.2 前端 `node --test`（纯函数 + 静态断言）

| 文件 | 覆盖 |
| --- | --- |
| `tests_js/anchor_map.test.js` | 单 item/跨 item 匹配、空白归一化、多命中取首个、找不到返回 null、页内不跨页、字符→item 映射 |
| `tests_js/selection_quote.test.js` | 200 字句界截断、3 条/800 字、`para` 空/有、无 paperId/页码非法返回 null、敏感字段不进入对象 |
| `tests_js/math_parse.test.js` | `$...$`/`$$...$$`/`\(...\)`/`\[...\]`、未配对按文本、代码块不解析、空公式、块级/行内区分 |
| `tests_js/vision_limits.test.js` | 2 页上限、单页 1.5 MB、请求体 3 MB、base64 开销估算、超限返回 code |
| `tests_js/result_nav.test.js`（扩容，不改旧断言） | `openSource` 入口不改变既有 `openResult` 行为；无锚点返回 null |

**静态断言**：`source_sidebar.js` 不含 `localStorage/sessionStorage`；`math_render.js` 不含 `innerHTML`、不含 `from "https:`；`agent_panel.js` 的 `buildPayload` 仅在 `quotes` 非空时追加；`vendor/` 无 `.min.js`。

### 6.6.3 真实浏览器人工项（VR-25～VR-28、VR-30）

1. 从速读卡、对比表、问答引用三类结果分别点击「查看原文」，左栏展开并渲染对应论文；关闭后聊天/草稿/范围/在途任务不丢失。
2. 有效锚点跳页并高亮；越界/失配给出可读提示；多锚点切换；高亮不写 PDF、不落盘。
3. PDF 选区生成引用、引用条可移除、带入提问、离线走检索摘录、超长截断、失效论文阻止。
4. 公式行内/块级布局、超宽横向滚动、源码复制、输入框不阻塞。
5. 侧栏/悬浮窗/窄屏抽屉三形态一致；窄屏左栏与 Agent 抽屉互斥；离线网络面板请求计数为 0（除显式视觉）。
6. 备份导出 ZIP 不含 `source.pdf`；导入后左栏提示重新导入；删除论文/批次后原文目录消失。

### 6.6.4 真实模型视觉项（VR-29）

1. 已配置模型且非离线：单页图像外发成功，结果标注「由模型视觉解析生成 · 第 N 页」。
2. 离线/未配置/连接测试未通过：按钮禁用、后端零外发、提示降级文本。
3. 模型不支持图像：4xx → `vision_unsupported` → 文本降级，不伪造 OCR。
4. 超时/取消：30 s 上限、可取消、原文保留、无缓存。
5. 若真实模型或真实浏览器未执行，交付汇报必须标注「未验证」及原因；禁止以 mock 冒充真实结果。

### 6.6.5 回归基线与执行顺序

1. `python -m py_compile`（全仓库）。
2. 既有 `python -m unittest discover -s tests -t . -q`：555 项零失败。
3. 新增 `tests/test_r16_*.py` 与 `tests_js/*.test.js`。
4. 前端既有 75 项 `node --test tests_js`：零失败。
5. 真实浏览器/真实模型项按 6.6.3/6.6.4 执行，未执行项如实标注。

## 6.7 风险矩阵与需求映射

### 6.7.1 风险矩阵

| # | 风险 | 触发 | 影响 | 缓解 |
| --- | --- | --- | --- | --- |
| R1 | 既有零依赖断言被 vendor 触发 | 把 vendor 放 `static/` 或用 `.min.js` | 既有测试失败 | 放根 `vendor/`；用 `.mjs`；新增 vendor 审计；不改旧断言 |
| R2 | CSP 阻止 KaTeX/PDF.js | 未放宽 `style-src`/`worker-src` | 公式/高亮不可用 | 6.0.3 最小追加；脚本源仍 `'self'` |
| R3 | 锚点映射误命中 | 跨页/关键词模糊匹配 | 高亮错误、误导 | 仅页内 `quote` 精确匹配；失败降级页码；不做模糊命中 |
| R4 | 选区引用绕过范围/离线 | 直接拼接问题或跳过校验 | 越界/外发 | 后端校验论文/页码/长度；复用 RAG 门控；离线 `_maybe_assist` 直接返回 |
| R5 | 视觉意外外发 | 打开左栏/翻页自动触发 | 隐私事故 | 仅显式点击；四条件门控；批量默认关闭；后端复核 |
| R6 | 图像/结果持久化 | 误写日志/记录/工作区 | 红线违反 | 不写 QARecord/trace/文件；日志只记页数/字节/状态 |
| R7 | 原文落盘越界 | 写入素材/用户原文件/`data/` 根 | 数据污染 | 仅 `paper_dir/source.pdf`；路径沙箱；审计用例 |
| R8 | 删除不彻底 | 只删 meta 不删 PDF | 容量泄漏 | 复用 `rmtree(paper_dir/batch_dir)`；新增断言 |
| R9 | 备份体积/泄露 | 备份含原文 | 体积与隐私 | 显式跳过 `source.pdf`；导入提示重新导入 |
| R10 | 大 PDF 卡顿 | 全量渲染/重复 fetch | 性能不达标 | 单文档缓存、页缓存 ≤3、按需渲染、翻页零网络 |
| R11 | KaTeX 输出 XSS | 信任模型输出 HTML | 注入 | `trust:false`、`throwOnError`+try/catch、`DOMParser`、源码转义 |
| R12 | 历史数据不兼容 | 旧批次无 `source_pdf` | 报错/白屏 | 缺省 `available:false`；提示重新导入；不渲染占位 |

### 6.7.2 需求 → 设计映射

| 需求 | 设计小节 | 验收 |
| --- | --- | --- |
| AR-76 结果语句「查看原文」入口 | 6.1.2、6.1.3-A、6.2.2 | VR-25 |
| AR-77 本地内置 PDF.js 渲染工作区原文 | 6.0.2 a、6.1.2、6.1.3-B/F、6.2.2 | VR-25、VR-32 |
| AR-78 按锚点定位并高亮原句 | 6.1.3-B、6.4 | VR-26 |
| AR-79 PDF 选区直接引用 | 6.1.3-C、6.2.2、6.2.3 | VR-27 |
| AR-80 引用带入 AI 助手提问 | 6.1.3-C、6.2.2、6.5.2 | VR-27 |
| AR-81 LaTeX 公式渲染与失败回退 | 6.0.2 b、6.1.3-D、6.4 | VR-28 |
| AR-82 视觉/OCR 在已配置模型时可用 | 6.0.2 c/f、6.1.3-E、6.2.2 | VR-29 |
| AR-83 视觉解析失败降级与标注 | 6.1.3-E、6.4 | VR-29 |
| AR-84 真实安全红线保持 | 6.0.3、6.0.4、6.5 | VR-30、VR-31、VR-32 |
| AR-85 跨形态跨选项卡一致且不打断 | 6.1.3-A、6.5.2 | VR-25、VR-27 |
| AR-86 PDF 原文随批次保存并可清理 | 6.1.3-F、6.3.2、6.5 | VR-32 |
| AP-23 入口与左栏开合 | 6.1.3-A | VR-25 |
| AP-24 左栏 PDF 视图与定位高亮 | 6.1.3-B | VR-25、VR-26 |
| AP-25 选区引用交互 | 6.1.3-C | VR-27 |
| AP-26 公式展示 | 6.1.3-D | VR-28 |
| AP-27 视觉解析触发与降级提示 | 6.1.3-E、6.4 | VR-29 |
| VR-25 入口与左栏渲染 | 6.6.3 | — |
| VR-26 锚点定位与高亮 | 6.6.1、6.6.3 | — |
| VR-27 选区引用与问答衔接 | 6.6.1、6.6.2、6.6.3 | — |
| VR-28 LaTeX 渲染 | 6.6.2、6.6.3 | — |
| VR-29 视觉/OCR 可用性与降级 | 6.6.1、6.6.4 | — |
| VR-30 数据、安全与依赖审计 | 6.6.1、6.6.3 | — |
| VR-31 回归基线 | 6.6.5 | — |
| VR-32 本地内置渲染与 PDF 生命周期 | 6.6.1、6.6.3 | — |

### 6.7.3 需求覆盖自检

AR-76～AR-86 共 11 条、AP-23～AP-27 共 5 条、VR-25～VR-32 共 8 条，全部在 6.7.2 有设计落点与验收映射；无孤立需求。设计未改变 spec 正文、未进入任务规划、未写产品代码。

## 6.8 变更记录（r16 增量）

| 日期 | 变更 | 说明 | 对应需求 |
| --- | --- | --- | --- |
| 2026-12-06 | 新增「增量 r16」技术设计 | 在 design.md 末尾接续 r15，新增 `6.0～6.8`；覆盖左栏、锚点高亮、选区引用、公式、视觉、PDF 生命周期、降级、回滚与测试 | AR-76～AR-86、AP-23～AP-27 |
| 2026-12-06 | 固化渲染与托管方案 | 根 `vendor/` + `.mjs` 预构建包 + KaTeX `katex.mjs`；不触碰既有 `.min.js`/`innerHTML`/外链断言 | AR-77、AR-81、AR-84 |
| 2026-12-06 | 固化 PDF 落盘与备份 | `paper_dir/source.pdf` 原子写；删除随论文/批次；备份显式排除；容量沿用 | AR-86、VR-32 |
| 2026-12-06 | 固化复用与新增边界 | 视觉复用 `POST /qa` 字段级扩展；选区引用复用 `POST /agent` 的 `quotes`；仅新增只读 `GET .../source`（需授权） | AR-80、AR-82、AR-86 |
| 2026-12-06 | 明确安全策略配套 | CSP 最小追加 `style-src 'unsafe-inline'`、`worker-src 'self'`、`img-src blob:`；脚本源仍 `'self'` | AR-84、VR-30 |
| 2026-12-06 | 明确未决策项 | 「项目 `data/`」指代、CSP 放宽、只读端点授权三项列入 6.0.5 待拍板 | — |


# 增量 r17 技术设计：元数据模型增强识别与原文缺失友好提示（阶段 21，2026-12-06）

> 对应 spec.md「增量 r17」（AR-87～AR-94、AP-28～AP-31、VR-33～VR-40）。本节接续 r16（`6.x`），采用 `7.x` 编号，与既有各增量章节互不冲突。定位：在不改 `core/pdfread`、`core/retrieval`、`core/translation`、`core/anchor` 的算法语义，不改 Agent 五路路由/终止原因/trace 字段/`trigger_source` 枚举，不新增 API 端点，不改 PDF 素材与 `data/` 的前提下，完成两件事——(1) 以「模型抽取开头/结尾片段 → 文件名解析 → 首页正则」三级识别元数据，标注来源，历史批次在「元数据查询」时懒补齐并写回 `meta.json`；(2) 把左栏原文缺失的误导性文案改为中性友好提示，不恢复原文。硬约束沿用：仅回环监听、`data/` 与素材只读、外发最小化、离线零外发、零改动基线与前端静态守卫不弱化、既有测试基线零失败、未验证项如实标注。

## 7.0 设计边界、固定参数与第 11 章 a～h 取舍

### 7.0.1 与 spec 的对应关系

| spec 需求点 | 本章设计落点 |
| --- | --- |
| AR-87 模型从开头/结尾片段抽取 | 7.2.3 模型抽取函数、7.4 降级矩阵 |
| AR-88 模型不可用时文件名+首页正则兜底 | 7.1.5 文件名解析、7.1.6 首页正则、7.4 |
| AR-89 历史批次按需补齐并缓存 | 7.2.5 懒补齐、7.3 数据模型 |
| AR-90 来源标注与手动更正优先 | 7.2.4 合并与来源、7.3.2 字段增量 |
| AR-91 外发最小化且离线零外发 | 7.2.3、7.2.6、7.4 |
| AR-92 可回退门控 | 7.2.6、7.5.1 |
| AR-93 零改动基线与前端守卫同步 | 7.1.1 落点结论、7.1.4 授权清单 |
| AR-94 原文缺失友好提示 | 7.6 左栏友好提示 |
| AP-28/29/30 元数据展示、补齐状态、手动更正 | 7.2.5、7.2.7、7.3.2、7.6 |
| AP-31 左栏缺失提示 | 7.6 |
| VR-33～VR-40 | 7.7 测试策略、7.8 映射与变更记录 |

### 7.0.2 对 spec 第 11 章 a～h 的逐项决定（**以下取值均为暂定，待用户确认**）

| 项 | spec 建议 | 本设计采用（暂定） | 理由 / 代价 |
| --- | --- | --- | --- |
| a 外发切分 | 3000 字口径，开头+结尾 | 开头约 2000 字 + 结尾约 1000 字，加短指令后整体受 `llm_client.MAX_PROMPT_CHARS=3000` 硬约束 | 复用既有裁剪与日志口径，不新增预算常量；指令与开头取满时结尾实际略少于 1000，属可接受偏差 |
| b 补齐生命周期 | 永久缓存 + 手动重识别 | 查询期懒补齐 + 写回 `meta.json`，`ai_attempted` 防重复；**暂不提供**「重新识别」按钮（可后续加） | 最小闭环、无新端点；代价是模型恢复后需人工清标记才能重试 |
| c 回退门控形态 | 代码级常量 + 环境变量 | 代码级常量 `META_AI_EXTRACT_ENABLED`（默认 true），单一来源、可静态断言，不进 `service.json`/设置页 | 与 r16 开关风格一致；不引入配置迁移 |
| d 文件名与首页冲突 | 登记冲突待确认 | 两者对同一字段都给值且不等时，登记 `conflicts` 并列展示并标来源，不自动择优 | 保留可追溯；符合 5.5.1-12 |
| e 元数据字段是否扩展 | 建议只填五字段 | 本轮只填 title/authors/year/venue/doi，不扩展卷期页码机构 | 控制范围，避免触碰检索与展示契约 |
| f 历史批次补齐时机 | 查询时自动补齐 | 进入「元数据查询」即懒补齐（`api_metadata_list` 查询前触发） | 用户零额外操作；单批 ≤5 篇，串行可控 |
| g 左栏缺失提示 | 中性文案，可不加跳转 | 中性说明样式，文案「该论文未保存原文（历史批次），重新导入该 PDF 后可回看」；**不加**重新导入跳转，保留「重试」 | 不提供误导性动作；跳转涉及上传流程，超出本轮范围 |
| h 未实测标注 | 逐项列证据类型 | 交付汇报逐项标注「自动化 / mock / 真实模型 / 真实浏览器」，未执行写「未验证（原因）」 | 遵守 VR-40 |

### 7.0.3 明确不动面（评审可机检）

1. 不改 `core/pdfread/**`、`core/retrieval/**`、`core/translation/**`、`core/anchor.py` 的算法与常量。
2. 不改 `app/agent_service.py` 五路路由、终止原因、`judge_method`、trace 字段与 `trigger_source` 枚举；增强识别不进入 Agent 编排链路。
3. 不新增 API 端点；元数据查询复用既有 `GET /api/v1/batches/{bid}/metadata`，更正复用既有 `PATCH .../papers/{pid}/metadata`。
4. 不改 `data/`、PDF 素材与用户原始文件；唯一新增业务写入为既有论文工作区 `meta.json`。
5. 不改 r16 的 PDF.js 渲染、选区引用、公式、视觉解析语义；只在原文缺失分支改文案。
6. 不改 `app/meta_service.py`（见 7.1.1 结论）；不改 `tests/fixtures/zero_change_baseline.json` 的既有哈希。

## 7.1 实现模型与模块落点

### 7.1.1 两种实现落点对比与结论

| 维度 | 方案 A：直接改 `app/meta_service.py` | 方案 B：新增 `app/meta_enrich_service.py`（推荐） |
| --- | --- | --- |
| 零改动基线 | `meta_service.py` 已固化在 `tests/fixtures/zero_change_baseline.json`（第 5 行）与 `ZERO_CHANGE_FILES`；改动即哈希失配，必须同步基线 | `meta_service.py` **零改动**，基线哈希不变（满足 AR-93「优先新增文件」） |
| 前端静态守卫 | `meta_service.py` 不在 `_BACKEND_CHANGE_ALLOWLIST`，改动会被 `test_backend_changes_within_allowlist` 拦截，需额外加入 | 仅需把新文件加入 `_BACKEND_CHANGE_ALLOWLIST`；`ingest_service.py`、`web/handler.py` 已在清单 |
| 规则复用 | 改动现有函数，回归面大 | 新模块 `import meta_service` 调用 `extract_metadata`，规则单一口径且不改源文件 |
| 测试基线 | 触碰受保护文件，既有断言需重新核对 | 既有断言零改动，只新增用例 |
| 回退 | 需回滚受保护文件 | 常量关闭即回退，删除新模块即彻底移除 |

**结论：采用方案 B**。新增 `app/meta_enrich_service.py` 作为唯一增强入口：`ingest_service._finish` 与 `web/handler.api_metadata_list` 改为调用新模块；新模块内部仍以 `meta_service.extract_metadata` 作为规则兜底（只 import、不修改），filename 解析、模型抽取、合并、来源标注、懒补齐全部集中在新模块，满足「集中定义、单一来源」的可维护性要求。`app/meta_service.py` 保持逐字节不变，零改动基线无需改动。

### 7.1.2 总体架构与数据流

```plantuml
@startuml
skinparam componentStyle rectangle
package "浏览器" {
  [meta.js\n元数据清单/来源/更正] as MJ
  [source_sidebar.js\n左栏/404 友好提示] as SB
  [api.js\nApiError/describeError] as API
}
package "HTTP（仅回环）" {
  [GET .../metadata] as METAAPI
  [PATCH .../metadata] as PATCHAPI
  [GET .../source] as SRCAPI
}
package "后端" {
  [handler.api_metadata_list\n查询前触发懒补齐] as H
  [meta_enrich_service\n增强/合并/来源/懒补齐/门控] as ME
  [meta_service\n既有规则兜底（不改）] as MS
  [config_service.model_config_internal\nenabled 判定] as CFG
  [ingest_service._finish\n入库即增强] as IN
  [llm_client.complete\n文本外发 3000 字] as LLM
}
package "工作区（data_dir）" {
  database "papers/<pid>/meta.json" as META
  database "papers/<pid>/paragraphs-*.jsonl" as PARA
}
cloud "已配置模型（enabled 时）" as MODEL

MJ --> METAAPI
MJ --> PATCHAPI
SB --> SRCAPI
METAAPI --> H
H --> ME
H --> MS
PATCHAPI --> MS
IN --> ME
ME --> MS
ME --> CFG
ME --> LLM
ME --> PARA
ME --> META
LLM --> MODEL
@enduml
```

**两条主数据流**：

1. **入库增强**：PDF 解析完成 → `ingest_service._finish` → `meta_enrich_service.extract_and_enrich(...)` → 门控判定 → 模型抽取开头/结尾（可用时）或规则兜底 → 合并来源 → 写入 `meta.json` 的 `meta`。模型不可用不阻断入库。
2. **历史批次懒补齐**：打开元数据查询 → `api_metadata_list` 读取批次 → `ensure_batch_enriched(batch)` 串行遍历未补齐论文 → 命中 `ai_attempted` 跳过，否则补齐并写回 → 再执行 `meta_service.query_metadata` 返回结果。首次查询可能触发模型调用，之后命中缓存。

### 7.1.3 模块与文件清单

| 文件 | 类型 | 职责 | 约束 |
| --- | --- | --- | --- |
| `app/meta_enrich_service.py` | 新增 | 门控、prompt 切片、模型抽取、JSON 容错、filename 解析、首页规则兜底编排、五字段合并与来源、冲突登记、历史批次懒补齐与写回 | 只读写 `paper_dir/meta.json`；不改 `meta_service`；日志不记正文 |
| `app/ingest_service.py` | 修改（1 处调用） | `_finish` 改调 `meta_enrich_service.extract_and_enrich`；失败仍入库 | 已在 `_BACKEND_CHANGE_ALLOWLIST` |
| `web/handler.py` | 修改（1 处调用） | `api_metadata_list` 在 `query_metadata` 前调用 `ensure_batch_enriched` | 已在 `_BACKEND_CHANGE_ALLOWLIST`；不新增路由 |
| `static/js/views/meta.js` | 修改 | 扩展来源标签（model/filename/homepage）、展示补齐状态 | 不新增端点调用；不改既有更正逻辑 |
| `static/js/source_sidebar.js` | 修改 | 404 友好提示、`!state.paperId` 中性文案、缺失时不渲染下载死链 | 不改左栏布局与渲染主流程 |
| `static/js/source_pdf.js` | 修改（小） | `ensureDocument` 失败时可探测 404 并抛 `ApiError("E_NOT_FOUND")` | 不改正常加载路径 |
| `app/meta_service.py` | **不改** | 既有规则兜底，被新模块 import | 零改动基线受保护 |
| `tests/test_r17_meta_enrich.py`、`tests/test_r17_frontend_static.py`、`tests_js/meta_enrich.test.js` | 新增 | 见 7.7 | 只新增，不改既有断言 |

### 7.1.4 零改动基线与前端守卫授权清单更新

**事实基线**：`tests/fixtures/zero_change_baseline.json` 与 `tests/test_pdfread_regression.py::ZERO_CHANGE_FILES` 均列出 `app/meta_service.py`；`tests/test_r16_frontend_static.py::test_backend_changes_within_allowlist` 用 `git status --porcelain` 断言 `app/ web/ core/ infra/ data/config/` 下的改动必须命中 `_BACKEND_CHANGE_ALLOWLIST`。

**采用方案 B 后的处理**：

| 对象 | 处理 | 说明 |
| --- | --- | --- |
| `app/meta_service.py` | 不改 | 哈希与基线一致，`test_zero_change_files_match_baseline` 继续通过 |
| `tests/fixtures/zero_change_baseline.json` | **不改** | 无受保护文件变化，无需改哈希 |
| `_BACKEND_CHANGE_ALLOWLIST` | 新增 `"app/meta_enrich_service.py"` | 仅增授权条目，不删除、不放宽、不改断言语义 |
| `app/ingest_service.py`、`web/handler.py` | 已在清单 | 无需新增登记；改动被既有授权覆盖 |
| 前端 `static/js/*` | 不在 guarded 前缀 | 不触发后端改动断言；仍需运行 r13/r14/r16 前端静态测试确认零失败 |

**硬性纪律**：授权清单只做「新增文件名」这一动作，`test_backend_changes_within_allowlist` 的断言逻辑（guarded 前缀、porcelain 解析、assertFalse）逐字不变；零改动基线测试的遍历与哈希比对逻辑逐字不变。若未来确需改 `meta_service.py`，必须同步更新基线哈希、把该文件加入授权清单并在 7.8.4 变更记录登记原因——该备选路径不作为本轮实现。

### 7.1.5 filename 解析算法（纯函数，本地不外发）

`parse_filename_hint(file_name) -> {title?, authors?, year?, venue?}`，仅返回有明确依据的字段，其余缺省不返回。

1. **归一**：去目录（仅取 basename）、去 `.pdf` 扩展名、trim。
2. **Zotero 风格分隔**：按 ` - `（空格-连字符-空格）切段。
   - ≥3 段：段 0 视为作者串、段 1 若为 1900～当前年的四位数字视为年份、段 2.. 以 ` - ` 重新拼接视为标题。
   - 恰 2 段且其中一段为合法年份：另一段按「含作者分隔符则作者，否则标题」判定。
   - 作者串处理：去掉尾缀「等 / et al / et al.」；按 `、 , ， ; ； and &` 切分并 trim；丢弃空串与超过 100 字符的异常项。
3. **下划线风格**（如 `SAGE_..._CVPR_2026_paper.pdf`）：按 `_` 切分。
   - 年份：取值为 1900～当前年的四位片段。
   - venue：仅当片段命中**已知会议/期刊缩写白名单**（如 CVPR、ICCV、ACL、EMNLP、SIGIR、SAGE 等，常量集中维护）时采用；否则不采信，避免把任意大写词当 venue。
   - title/authors：下划线风格不可靠，默认不采信，交由首页正则兜底。
4. **校验**：年份越界、标题为空、作者为空 → 该字段不返回。
5. **严禁**：filename 解析**绝不产出 doi**；不得据此联网检索或与外部服务核对。

### 7.1.6 首页文本正则兜底规则（复用既有单一口径）

兜底直接调用 `meta_service.extract_metadata(paragraphs, file_name)`，复用其既有规则：标题取首个长度 ≥6 的段落前 200 字、作者按「作者/Authors:」标记、年份 1900～当前年、venue 按关键词标记、doi 按 DOI 正则。r17 不在新模块复制这些正则，避免「多处不同口径」；filename 解析结果在合并阶段仅填补规则兜底的空缺或与之冲突登记，不替换规则已能给出的高置信值。模型不可用、门控关闭时，输出与既有口径完全一致。

### 7.1.7 严禁编造约束

1. AI 外发只含正文开头/结尾切片，**不含 file_name、本机路径、凭据、PDF 二进制**；filename 解析仅在本地进行。
2. DOI 只能来自「原文/模型输出且符合 DOI 正则/合规 filename 线索」；无依据一律「未识别」，不得编造。
3. venue 不得由模型自由发挥为未在片段出现的完整会议名；模型给值也需在片段中有字面依据（提示词约束 + 解析后不额外补全）。
4. 不联网补全、不调用任何外部检索。

## 7.2 接口设计（不新增端点）

### 7.2.1 总体设计

- **不新增任何 HTTP 端点**；`GET .../metadata` 与 `PATCH .../metadata` 路径与方法不变。
- 增强能力全部落在内部函数，由 `ingest_service._finish` 与 `web/handler.api_metadata_list` 调用。
- `api_metadata_list` 的响应在既有 `items[].meta/sources/conflicts` 基础上**只增可选字段**（`ai_attempted`、`enrich_status`），旧客户端忽略即可，语义不变。

### 7.2.2 内部函数清单（非 HTTP）

| 函数 | 签名 | 职责 |
| --- | --- | --- |
| `extract_and_enrich` | `(batch, paper, paragraphs, file_name) -> dict` | 增强入口：门控→模型/规则→合并→返回可直接写入 `meta` 的字典 |
| `build_model_prompt` | `(paragraphs) -> (instruction, head, tail)` | 构造指令与开头/结尾切片（总预算 ≤3000） |
| `parse_model_payload` | `(raw) -> dict \| None` | 从模型文本容错提取并校验五字段 JSON |
| `parse_filename_hint` | `(file_name) -> dict` | 纯函数，解析 filename 线索 |
| `merge_fields` | `(homepage_meta, filename_hint, model_meta, existing) -> (meta, sources, conflicts)` | 五字段优先级合并、来源与冲突 |
| `ensure_batch_enriched` | `(batch) -> {enriched, attempted, skipped}` | 历史批次懒补齐，串行、幂等、失败隔离 |
| `_gate` | `() -> {ok, reason}` | 单一门控：`META_AI_EXTRACT_ENABLED` + `model_config_internal().enabled` |

### 7.2.3 模型抽取函数详设（AR-87 / AR-91 / VR-33 / VR-37）

**入参**：`batch`（取 batch_id）、`paper`（paper_id、file_name）、`paragraphs`（`repo.load_paragraphs` 返回的 `[{text,...}]`）、`file_name`。**file_name 只用于本地解析，不进入外发。**

**prompt 构造（`build_model_prompt`）**：

```text
instruction: 固定短指令（约 80 字）——"仅依据下列论文开头与结尾片段，抽取元数据，
  输出严格 JSON：{title,authors,year,venue,doi}；缺失字段填 null；不得编造、不得补全片段外信息。"
head = 拼接全部段落正文后取前 META_HEAD_CHARS(2000) 字
tail = 拼接全部段落正文后取末 META_TAIL_CHARS(1000) 字
total = instruction + head + tail，受 llm_client.MAX_PROMPT_CHARS(3000) 硬截断
```

预算处理：`META_HEAD_CHARS=2000`、`META_TAIL_CHARS=1000` 为常量；实际拼接后若超 3000，由 `llm_client.complete` 统一截断到 3000（复用既有口径，不新增长度控制），故结尾实际约 900～1000 字。**外发前裁剪、不含凭据/路径/file_name/整篇正文。**

**调用**：`llm_client.complete(cfg, instruction, [head, tail])`，`cfg = {offline,address,credential,model}`（取自 `model_config_internal`）。`complete` 内部 `_gate` 离线抛 `E_OFFLINE_BLOCKED`，日志只记 `outbound_chars`（已按 3000 截断），满足审计要求。

**JSON 解析与容错（`parse_model_payload`）**：

1. 先整体 `json.loads`；失败则用平衡括号提取首个 `{...}` 再解析；仍失败返回 `None`（降级）。
2. 字段校验：`title/venue` 取字符串；`authors` 接受列表或分隔字符串并切分；`year` 转 int 且 1900～当前年否则丢弃；`doi` 必须匹配既有 DOI 正则否则丢弃（防编造）。
3. 缺字段返回 `None`，不编造；全字段空视为「模型无有效结果」。

**超时/异常降级映射**：捕获 `AppError`（离线/未配置/401/4xx/超时归一为 `E_MODEL_UNAVAILABLE` 或 `E_MODEL_UNAUTHORIZED`）与通用 `Exception`，一律降级为规则兜底，不向用户抛错，不重复重试。

### 7.2.4 合并与来源标注（AR-90 / AP-28 / AP-30 / VR-36）

**来源枚举**：`model` / `filename` / `homepage`（新）/ `auto_homepage`（旧值兼容）/ `user` / `未识别`。

**优先级**：`user > model > filename > homepage`。

**合并规则（`merge_fields`，逐字段）**：

1. 若既有 `meta.sources[field] == "user"` → 保留用户值，来源 `user`，**自动识别不得覆盖**。
2. 否则按 model→filename→homepage 取第一个非空值，来源记为对应枚举；全部为空 → 值 `UNKNOWN`（「未识别」），来源 `未识别`。
3. **冲突**：同一字段两个自动来源都非空且值不同 → 追加 `{field, values:[a,b], sources:[sa,sb], needs_confirm:true}` 到 `conflicts`，并列展示、不自动择优；用户手工更正某字段时沿用既有逻辑清除该字段冲突。
4. 用户更正后 `sources[field]=user`；后续增强跳过该字段。

**溯源**：每个字段仅写一个来源值；冲突对象记录两个候选值与各自来源，供界面并列展示。

### 7.2.5 历史批次懒补齐与缓存（AR-89 / AP-29 / VR-35）

**触发落点**：`web/handler.api_metadata_list` 在调用 `meta_service.query_metadata` **之前**调用 `meta_enrich_service.ensure_batch_enriched(batch)`。`query_metadata` 本身不改。

**`ensure_batch_enriched(batch)` 流程**：

1. 遍历 `batch.papers`（与查询一致的状态集：readable/failed/unsupported/interrupted）。
2. 读取该论文 `meta.json`：若 `meta.ai_attempted == true` → 跳过（缓存命中，零模型调用）。
3. 门控判定：`META_AI_EXTRACT_ENABLED` 且 `model_config_internal().enabled`。门控不通过 → 规则兜底、**不置 ai_attempted**（因为未外发，成本极低，下次仍可尝试），`enrich_status="skipped"`。
4. 门控通过 → 读取 `paragraphs` → `extract_and_enrich` → `repo.save_paper` 原子写回 `meta.json`，置 `ai_attempted=true`、`ai_enriched_at`、`enrich_status`（`ok`/`failed`）。
5. **失败隔离**：单篇异常捕获，保留兜底结果、置 `ai_attempted=true` + `enrich_status="failed"` + 内部 `ai_error`（不外抛、不进展示主文案），继续下一篇。
6. **并发防重**：模块级 `_inflight` 集合 + `threading.Lock`；同一 `(batch_id, paper_id)` 正在补齐时本次跳过，保证单篇只补一次、结果一致；写回经既有 `WRITER` 串行与原子写。

**缓存生命周期**：补齐成功或失败后 `ai_attempted=true`，后续查询直接命中、不再调用模型（满足 DFX 4.1-4「第二次查询模型调用计数为 0」）。用户手工更正只改字段值与来源，不清除 `ai_attempted`。「重新识别」入口本轮不提供（暂定 b），如后续提供则将该论文 `ai_attempted` 置 false 即可复用本流程。

**性能与首屏**：单批最多 5 篇（`ingest_service.MAX_PAPERS=5`），串行补齐；`llm_client.complete` 内部单次超时为 `CONNECT_TIMEOUT=3s` 量级，远低于 spec 15s/篇上限；模型不可用时零网络、毫秒级兜底。首次查询可能较慢（最坏约 5×单次超时），之后命中缓存立即返回。AP-29 的「渐进/失败状态」由返回的 `enrich_status` 体现，单篇失败不影响其余。

### 7.2.6 回退门控（AR-92 / VR-36）

- 常量：`META_AI_EXTRACT_ENABLED = True`，定义在 `app/meta_enrich_service.py`，**单一来源、可静态断言**，不进 `service.json`、不进设置页、不持久化。
- 关闭效果：`extract_and_enrich` 直接返回 `meta_service.extract_metadata(paragraphs, file_name)` 的既有规则结果（不做 filename 解析、不调模型），**模型外发计数为 0**；`ensure_batch_enriched` 不写 `ai_attempted`。
- 门控第二因子：运行时 `config_service.model_config_internal()["enabled"]`（等价 `address + 非离线 + last_test.ok`）。两因子任一不满足即不外发。

### 7.2.7 既有响应字段增量（不新增端点）

`GET /api/v1/batches/{bid}/metadata` 的 `items[]` 保持既有 `paper_id/status/meta/sources/conflicts/similar_to`，**新增可选**：

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `ai_attempted` | bool | 是否已尝试增强（命中缓存为 true） |
| `enrich_status` | `"none"\|"ok"\|"failed"\|"skipped"` | 补齐状态，供清单展示渐进/失败态 |

旧客户端忽略新增字段即可；`PATCH .../metadata` 请求/响应不变。

## 7.3 数据模型

### 7.3.1 设计目标

1. **字段对齐 spec 术语**：覆盖 title/authors/year/venue/doi 五个既有字段，来源可区分；不扩展字段集合（暂定 e）。
2. **向后兼容**：历史 `meta.json` 缺新字段按「未补齐」解释，不迁移、不报错；既有 `sources` 取值继续可识别。
3. **只增不建**：增量全部落在既有 `meta.json` 的 `meta` 对象内，不新增文件、不新增持久化键类别、不改 PDF 素材。
4. **可审计**：补齐标记与来源随 `meta.json` 持久化，供「已补齐/未补齐」判定与审计。

### 7.3.2 meta 字段增量

```text
meta = {
  title, authors, year, venue, doi,                 # 既有五字段（类型不变）
  sources: {                                        # 既有，扩展枚举
    title|authors|year|venue|doi:
      "model" | "filename" | "homepage" |
      "auto_homepage"(旧值兼容) | "user" | "未识别"
  },
  conflicts: [                                      # 既有结构，增量加 sources
    { field, values:[a,b], sources:[sa,sb], needs_confirm:true }
  ],
  ai_attempted: bool,                               # 新增：是否已尝试增强
  ai_enriched_at: string | null,                    # 新增：最近尝试时间（ISO 8601）
  enrich_status: "none"|"ok"|"failed"|"skipped"     # 新增：补齐状态
}
```

| 字段 | 类型 | 约束 | 缺省（旧数据） |
| --- | --- | --- | --- |
| `sources[field]` | string | 枚举见上；未知值前端原样展示 | 缺省按「未识别」展示 |
| `conflicts[].sources` | string[] | 与 `values` 等长 | 缺省不展示来源 |
| `ai_attempted` | bool | 仅门控通过并实际调用后置 true | 缺省视为 false（未补齐） |
| `ai_enriched_at` | string\|null | ISO 8601；仅成功/失败尝试后写 | 缺省 null |
| `enrich_status` | string | 四值枚举 | 缺省视为 `none` |

### 7.3.3 模型实现（类图）

```plantuml
@startuml
class PaperMeta {
  title: string
  authors: string[]
  year: int | string
  venue: string
  doi: string
}
class SourceMap {
  field: string
  source: string
}
class Conflict {
  field: string
  values: string[]
  sources: string[]
  needs_confirm: boolean
}
class EnrichState {
  ai_attempted: boolean
  ai_enriched_at: string | null
  enrich_status: string
}
PaperMeta "1" --> "5" SourceMap
PaperMeta "1" --> "0..*" Conflict
PaperMeta "1" --> "1" EnrichState
@enduml
```

### 7.3.4 向后兼容与物理存储

| 情形 | 处理 |
| --- | --- |
| 旧 `meta.json` 无 `ai_attempted` | 视为 false → 查询时按需补齐 |
| 旧 `sources` 为 `auto_homepage`/`未识别`/`user` | 保持可识别；`auto_homepage` 与 `homepage` 前端同义映射 |
| 旧 `conflicts` 无 `sources` | 并列展示候选值，不强行补来源 |
| 物理文件 | 仍为 `batches/<bid>/papers/<pid>/meta.json`，经既有 `repo.save_paper`（`WRITER` 串行 + 原子写）；**不新增任何文件/目录/持久化键** |
| 写入失败 | 保留原 `meta.json`（原子写保证），查询继续返回兜底结果 |

## 7.4 降级矩阵

| 场景 | 判定信号 | 行为 | 来源标注 | ai_attempted / enrich_status |
| --- | --- | --- | --- | --- |
| 回退门控关闭 | `META_AI_EXTRACT_ENABLED=False` | 仅既有首页正则（等于 `meta_service.extract_metadata`），零外发 | homepage/未识别 | 不置 / `none` |
| 模型未启用（address 空） | `model_config_internal().enabled=False` | filename+首页正则兜底，零外发 | filename / homepage | 不置 / `skipped` |
| 离线开关开启 | `offline=True` | 直接兜底，**零外发** | filename / homepage | 不置 / `skipped` |
| last_test 未通过 | `last_test.ok != True` | 兜底，零外发 | filename / homepage | 不置 / `skipped` |
| 模型 401/403 | `E_MODEL_UNAUTHORIZED` | 兜底，不重试 | filename / homepage | true / `failed` |
| 模型其它 4xx/5xx | `E_MODEL_UNAVAILABLE` | 兜底，不重试 | filename / homepage | true / `failed` |
| 调用超时 | `E_MODEL_UNAVAILABLE`/`socket.timeout` | 兜底，不重复重试 | filename / homepage | true / `failed` |
| 返回非 JSON | 解析失败 → `None` | 兜底 | filename / homepage | true / `failed` |
| 返回空结果 | JSON 合法但五字段全空 | 以兜底为准 | filename / homepage | true / `ok` |
| 模型仅部分字段 | 部分字段有效 | 有效字段标 model，其余兜底 | model + filename/homepage 混合 | true / `ok` |
| 补齐写入失败 | `save_paper` 异常 | 保留原 `meta.json`，返回兜底 | 沿用原值 | 本次不置，下次重试 |

**总原则**：任何情形都不得抛出面向用户的错误、不得白屏、不得阻塞查询；模型不可用一律静默降级并标注真实来源；不得把模型猜测当原文、不得编造 DOI/venue。

## 7.5 兼容与回滚

### 7.5.1 代码级开关

| 开关 | 位置 | 默认 | 关闭效果 |
| --- | --- | --- | --- |
| `META_AI_EXTRACT_ENABLED` | `app/meta_enrich_service.py` | `true` | 增强整体停用：回到既有仅首页正则口径，filename 解析与模型抽取均不执行，**零外发** |

仅此一个门控，单一来源、可静态断言；运行时另叠加 `model_config_internal().enabled`（非离线 + 有 address + last_test.ok），不得绕过。

### 7.5.2 历史数据与形态兼容

1. 旧 `meta.json` 缺 `ai_attempted`/`enrich_status`/`sources` 新值 → 按 7.3.4 缺省解释，不报错。
2. 旧 `sources=auto_homepage` 继续展示为「首页识别」；新值 `model`/`filename`/`homepage` 前端补标签。
3. 旧 `conflicts` 无 `sources` → 仍并列展示候选值。
4. 用户手工更正语义不变：更正后 `sources[field]=user`，后续增强跳过该字段。
5. API 兼容：`GET .../metadata` 仅新增可选字段；`PATCH .../metadata` 请求响应不变；不新增路由，路由计数不变。

### 7.5.3 回滚步骤

1. 将 `META_AI_EXTRACT_ENABLED` 置 `false`：立即回到既有规则口径、零外发。
2. 移除增强：删除 `app/meta_enrich_service.py`，把 `ingest_service._finish` 与 `handler.api_metadata_list` 的调用恢复为原 `meta_service` 直连；前端来源标签与左栏提示可保留（不影响旧逻辑）。
3. 数据回滚：无需迁移；`meta.json` 新增字段为可选，旧代码忽略；如需清理，删除 `ai_attempted/ai_enriched_at/enrich_status` 键即可（非必需）。
4. 回归：回滚后运行既有 Python 基线 + 前端 `node --test`，确认零失败。

### 7.5.4 与既有增量的边界确认

| 既有 | r17 关系 |
| --- | --- |
| r9 五路路由/终止原因/trace | 不变；增强识别不进入 Agent 编排链路 |
| r12 模型优先/越界前置/离线门控 | 复用 `enabled/offline/last_test` 门控，不新增外发通道 |
| r13 范围手选/双形态 | 不变 |
| r14 悬浮球/供应商 | 不变 |
| r15 结果驱动 | 不变 |
| r16 PDF.js/选区/公式/视觉 | 不变；仅原文缺失分支改文案 |
| 4.6 依赖与构建 | 不新增运行时依赖，复用 `llm_client.complete` 与 3000 字口径 |
| 6.7 工作区数据目录 | 仅写既有 `meta.json`，不新增持久化键类别 |
| 零改动基线 / 前端静态守卫 | 按 7.1.4 仅新增授权条目，不弱化、不改语义 |

## 7.6 左栏原文缺失友好提示（AR-94 / AP-31 / VR-39）

### 7.6.1 区分 404(E_NOT_FOUND) 与其它错误

现状：`source_sidebar.loadPage` 失败时统一走 `renderError(error)`，显示「加载失败：…」并附带「重试」「下载原文」。而 `source_pdf.ensureDocument` 经 PDF.js `getDocument({url})` 抛出的错误不带 `ApiError.code`，无法据此区分「历史批次无原文（404）」与「真实解析/网络故障」。

设计：

1. `source_pdf.ensureDocument` 在加载失败分支（catch 内）对 `sourceUrl` 做一次轻量 `fetch(url, { method: "HEAD" })` 探测状态码；`404` 时抛出 `ApiError("E_NOT_FOUND")`（复用 `api.js` 的 `ApiError`），其它状态或探测失败则抛出原错误。
2. `source_sidebar.loadPage` 的 catch 分支判断 `error.code === "E_NOT_FOUND"`：
   - 是 → 调用新增 `renderMissingSource()`：中性说明样式，**不显示「下载原文」死链**，仅保留「重试」。
   - 否 → 走既有 `renderError(error, retry)`（加载失败 + 重试 + 下载原文），不改其语义。

### 7.6.2 友好提示文案与样式

- 文案：「该论文未保存原文（历史批次），重新导入该 PDF 后可回看」。
- 样式：中性说明（新增 `.source-notice`，非 `.is-error` 红色告警），状态栏文本用中性语（如「未保存原文」），不使用「错误/故障/损坏」等措辞。
- 动作：仅「重试」；**不提供**「重新导入」跳转（暂定 g，跳转涉及上传流程，超出本轮）、**不提供**下载链接（避免 404 死链误导）。
- 不渲染伪造成败的占位页，不触发任何原文补写或外部抓取。

### 7.6.3 `!state.paperId` 文案中性化

现状：`loadPage` 开头 `!state.paperId` 分支显示「缺少论文信息，无法打开原文」，状态置为错误。改为中性说明：「暂无可定位的原文信息，请从结果中的「查看原文」进入」，状态样式改为中性（非 error），不暗示系统故障。

### 7.6.4 有原文论文不受影响

当论文工作区存在 `source.pdf` 时，`ensureDocument` 正常加载并渲染，不显示缺失提示；`HEAD` 探测仅在加载失败后触发，正常路径零额外请求。

## 7.7 测试策略

> 区分「自动化 / mock 模型 / 真实模型 / 真实浏览器」四类证据。真实模型与真实浏览器若未执行，交付汇报必须标注「未验证（原因）」，禁止以 mock 或静态断言冒充。

### 7.7.1 后端 unittest（新增文件/新增方法，不改既有断言）

| 文件 | 覆盖 |
| --- | --- |
| `tests/test_r17_meta_enrich.py` | filename 解析多形态（Zotero 三段/两段、下划线、无年份、非法年份、多作者「等」、非 PDF 名）；规则兜底与 `meta_service.extract_metadata` 一致；mock 模型返回合法 JSON → 来源 `model`、五字段写入；非 JSON / 超时 / 4xx / 401 / 离线 / 未启用五类降级 → 兜底且 mock `complete` 计数为 0（离线/未启用）；合法但空 JSON → 兜底、`enrich_status=ok`；历史批次首次补齐写回 `meta.json`、`ai_attempted=true`，第二次查询 mock 计数为 0；`ai_attempted` 防重复；并发单篇只补一次（inflight 锁）；来源标注与优先级；用户手工值不被覆盖；filename 与首页冲突登记 `conflicts`；`META_AI_EXTRACT_ENABLED=False` 回退且零外发；写入仅 `meta.json`、PDF/素材/`data/` 未变 |
| `tests/test_r17_frontend_static.py` | `source_sidebar.js` 含缺失提示要点「未保存原文（历史批次）」「重新导入该 PDF 后可回看」；缺失分支不含「错误/故障/损坏」；`!state.paperId` 文案中性；缺失分支不渲染 `download` 死链；`META_AI_EXTRACT_ENABLED` 常量存在；`app/meta_enrich_service.py` 在 `_BACKEND_CHANGE_ALLOWLIST`；`app/meta_service.py` 哈希仍匹配零改动基线 |
| `tests/test_api_contract.py`（新增方法） | `GET .../metadata` 响应含可选 `ai_attempted/enrich_status`；路由计数不变（不新增端点）；`PATCH .../metadata` 行为不变 |

**基线约束**：既有 Python 基线零失败；新增用例只加文件/方法；不改 `test_pdfread_zero_change.py`、`test_r16_frontend_static.py` 既有断言逻辑；授权清单仅新增 `app/meta_enrich_service.py` 一行。

### 7.7.2 前端 `node --test` 与静态断言

| 文件 | 覆盖 |
| --- | --- |
| `tests_js/meta_enrich.test.js` | 若有抽出纯函数（如来源标签映射、状态文案）则测枚举映射；无则仅做静态断言 |
| 静态断言 | `meta.js` 的 `SOURCE_LABELS` 覆盖 `model/filename/homepage/auto_homepage/user`；`source_sidebar.js` 缺失分支文案与「无 download」；`source_pdf.js` 404 探测抛出 `ApiError` 关键字存在 |

### 7.7.3 真实模型 / 真实浏览器项

- **真实模型**：当前运行环境 `enabled=false`、无凭据（`has_credential=False`）→ **未验证（真实模型：当前环境未配置可用模型且离线）**。仅以 mock 验证抽取/降级逻辑，禁止以 mock 冒充真实模型效果。
- **真实浏览器**：历史批次左栏显示友好提示、有原文论文正常渲染 → **未验证（真实浏览器：本轮未执行浏览器交互）**；以静态断言覆盖文案要点，不冒充实机结果。

### 7.7.4 回归基线与执行顺序

1. `python -m py_compile`（全仓库）。
2. 既有 Python 基线（`unittest discover`）：零失败。
3. 新增 `tests/test_r17_*.py`。
4. 前端既有 `node --test tests_js`：零失败；新增 `tests_js/meta_enrich.test.js`。
5. 真实模型/真实浏览器项按 7.7.3 标注未验证。

## 7.8 风险映射与变更记录

### 7.8.1 风险矩阵

| # | 风险 | 触发 | 影响 | 缓解 |
| --- | --- | --- | --- | --- |
| R1 | 误伤零改动基线 | 直接改 `meta_service.py` | 基线测试失败 | 采用方案 B，`meta_service.py` 零改动 |
| R2 | 前端守卫拦截 | 新增后端文件未登记 | `test_backend_changes_within_allowlist` 失败 | 授权清单仅新增 `app/meta_enrich_service.py` |
| R3 | 外发超预算/泄密 | 切片未裁剪、含文件名/路径 | 违反 AR-91 | 只发正文切片、`MAX_PROMPT_CHARS` 截断、不含 file_name |
| R4 | 编造 DOI/venue | 模型自由发挥、filename 臆造 | 数据失真 | 解析后正则校验、filename 不产 DOI、venue 白名单 |
| R5 | 首屏阻塞 | 同步补齐过多 | 查询变慢 | 单批 ≤5 篇串行、单次超时受限、命中缓存即返回 |
| R6 | 并发重复补齐 | 并发查询同批次 | 重复计费/覆盖 | `_inflight` 锁 + `ai_attempted` + 原子写 |
| R7 | 写坏 meta.json | 写入中断 | 数据损坏 | `repo.save_paper` 原子写；失败保留原文件 |
| R8 | 来源展示不兼容 | 前端未识别新枚举 | 显示原始英文值 | 扩展 `SOURCE_LABELS`，旧值同义映射 |
| R9 | 左栏文案仍误导 | 未区分 404 与错误 | 用户误判故障 | 404 单独分支、中性样式、去下载死链 |
| R10 | 未实测冒充 | 以 mock 当真实模型 | 证据失真 | 7.7.3 显式标注「未验证（原因）」 |

### 7.8.2 需求 → 设计映射

| 需求 | 设计小节 | 验收 |
| --- | --- | --- |
| AR-87 模型从开头/结尾抽取 | 7.2.3 | VR-33、VR-37 |
| AR-88 模型不可用兜底 | 7.1.5、7.1.6、7.4 | VR-34 |
| AR-89 历史批次补齐缓存 | 7.2.5、7.3 | VR-35 |
| AR-90 来源标注与手动优先 | 7.2.4、7.3.2 | VR-36 |
| AR-91 外发最小化与离线零外发 | 7.2.3、7.2.6、7.4 | VR-37 |
| AR-92 可回退门控 | 7.2.6、7.5.1 | VR-36 |
| AR-93 零改动基线与守卫同步 | 7.1.1、7.1.4 | VR-38 |
| AR-94 原文缺失友好提示 | 7.6 | VR-39 |
| AP-28 展示增强结果与来源 | 7.2.7、7.3.2 | VR-36、VR-35 |
| AP-29 补齐加载态与失败提示 | 7.2.5、7.2.7 | VR-35 |
| AP-30 手动更正与冲突沿用 | 7.2.4、7.3.2 | VR-36 |
| AP-31 左栏缺失友好提示 | 7.6 | VR-39 |
| VR-33～VR-40 | 7.7 | — |

### 7.8.3 需求覆盖自检

AR-87～AR-94 共 8 条、AP-28～AP-31 共 4 条、VR-33～VR-40 共 8 条，均在 7.8.2 有设计落点与验收映射；无孤立需求。设计未改 spec 正文、未写产品代码、未进入任务规划。

### 7.8.4 变更记录（r17 增量）

| 日期 | 变更 | 说明 | 对应需求 | 状态 |
| --- | --- | --- | --- | --- |
| 2026-12-06 | 新增「增量 r17」技术设计 | 在 design.md 末尾接续 r16，新增 `7.0～7.8`；覆盖元数据增强识别、filename/首页兜底、懒补齐缓存、来源标注、回退门控、降级矩阵、兼容回滚、左栏友好提示与测试策略 | AR-87～AR-94、AP-28～AP-31 | 设计已生成，待用户确认 |