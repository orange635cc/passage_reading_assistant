# 项目交接状态

更新：2026-12-06。Python 标准库后端、原生 JS、PDF.js、KaTeX 的论文助手。

## 授权与约束

- 已授权全量排查并直接修复，取代早期只读指导；大模型智能阅读为核心，不得用检索摘录冒充回答。
- 项目 C:\Users\Lenovo\IDEProjects\passage_reading；工作区 C:\Users\Lenovo\Documents\ChatGPT\课程实践。
- 不修改原始 PDF、原项目 data 或凭证；本轮用原批次 b_20261206154727_cd04（5 篇、68 页）的独立副本。凭证仅内存读取。
- 大量源码改动未提交，先看 diff，不覆盖；一次只改一处并验证，不顺手改无关文件。
- 用户正在使用 Edge，明确要求先完成后台测试。不得继续操作、激活或关闭其浏览器。

## 核心改动

- app/model_reading.py：模型问答、五栏速读、比较；150000 字符以内读全部解析正文，超长按 60000 字符分段阅读后综合。旧检索保留内部兼容。
- 来源 ID 由后端解析真实原文；拒绝未知 ID 和错误论文归属。旧显式 quote 仍逐字核验。中间笔记过滤无依据评论，最终结果严格核验。reading_revision=3。
- infra/llm_client.py：独立长文本通道、阅读输出预算10000、截断明确失败；DeepSeek 官方端点关闭 thinking。视觉同样关闭 thinking，预算5000，修复只耗推理无正文。
- app/conversation_service.py：上下文、多工具规划、标题简称和追问，自动展示结果区域。失败明确报 E_READING_FAILED，未配置报 E_READING_CONFIG。
- app/agent_service.py：修复超过5秒转后台时 running 状态带终止原因、错误终结及完成竞态；先写 running 再启动线程，保留 task_id。
- static/js/math_render.js：修复 importNode 克隆而不移除原节点导致 while 无限循环、整个页面卡死；改为有限节点快照遍历，增加 DOM 路径回归。
- source_pdf.js/source_sidebar.js：高亮后滚到原句，避免随后滚回页首。数字引用→来源卡→大幅 PDF；默认约88vw，支持铺满与适合宽度。
- web/handler.py、api.js、main.js：通用异常不再误报 E_WRITE_FAILED，使用服务错误并展示实际消息。
- 前轮已修元数据识别与更正、PDF 渲染竞态/文本层、写入/配置校验和导出；细节见 git diff 与工作区修复_20261206。

## 最新验证（替代旧报告计数）

- Python732项：726通过，6项历史源码冻结/范围检查跳过；RUN_HISTORICAL_SCOPE_CHECKS=1 可启用。无新增功能跳过。此计数包含引用随Agent提问的3项新增回归。
- JS142项全部通过；git diff --check 通过（换行符提示）。
- 真实模型 deepseek-flash 后台35项通过：主矩阵29、辅助5、默认全部论文问答1；另有真实视觉解析成功。
- 涵盖逐篇中英文问答、5张卡及导出、2篇/5篇比较、Agent追问/复合调用、元数据更正筛选、术语CRUD、翻译、备份恢复、上传解析、PDF来源等。
- 5篇比较约58秒；默认5篇问答约38秒，8个要点。异步慢任务实际成功。
- 同ID备份merge正确拒绝冲突；replace在隔离数据恢复成功。备份不包含PDF，测试恢复后已补回测试用源PDF副本。
- 原生Edge已验证复合Agent、结果区域、中文卡、来源弹窗、PDF和视觉正文；随后复现公式卡死并修复。公式修复后界面、引用滚动修复后实际定位尚未复测，不能宣称UI全量通过。
- 独立测试服务18910已停止；用户原服务和Edge未停止。旧卡死页需关闭重开，源码更新不能解除已执行的死循环。

## 启动与证据

- 项目目录：py -3.13 server.py，默认127.0.0.1:8765，占用顺延；更新后重启后端并重开网页。
- Python：py -3.13 -B -m unittest discover -s tests -q
- JS：node --test tests_js/*.test.js
- 工作区全量验收_20261206：report.json、auxiliary_report.json、default_scope_report.json、responses/、python_regression.log、js_regression.log、全量测试与修复报告.md。

## 下一步与边界

- 交付整理（2026-12-06）：工作区`文献阅读助手_交付包_20261206`为独立交付副本，含原Git历史、最新源码、完整.codeartsdoer的25个文件、spec/design/tasks原规划、38个本项目CodeArts会话只读脱敏导出、两个技能、至少6条真实trace、PDF验收说明和原视频。五篇PDF与成品放在包内`07_演示数据`，仍在源码目录外。原始视频为305.6秒，用户明确要求不处理，未剪辑/加速；原项目演示批次无速读卡，交付包另附此前真实5张卡。交付副本11项启动/接口检查及5次检索29条逐字引用校验通过；携带SAGE素材并设置PAPERS_DIR后，交付副本Python732项中726通过/6历史跳过，JS142通过。只在副本建交付快照提交，不向远端推送，不提交原仓库。构建与核查脚本在工作区`交付核查_20261206`。

- 最新界面增量：`agent_delivery.js`统一四类工具完成出口，`result_nav.js`加入qa/meta引用，工作区每次接收完整结果并强制刷新，移除500ms同目标去重，私有挂载容器与版本检查防止旧异步页面覆盖新结果。Agent问答/元数据仅保留摘要和查看入口，全文进入功能栏。异步速读登记使用实际操作论文范围，完成消息立即展示。
- 批次顶栏新增论文选择与“阅读 PDF”，论文管理每篇也有直接阅读按钮。引文发送时快照随用户消息显示并清空待发送框；网络请求失败恢复问题/引文，成功后的新引文不受旧请求清理。`batch_state.js`白名单保存最多3条、每条200字符的用户引文，重挂聊天仍显示。
- 独立linkedom验证真实前端模块（模拟HTTP响应，无Edge操作）：引文请求与消息、即时清空、失败恢复、连续问答更新、异步卡片完成自动刷新、比较/元数据填充、逐篇PDF按钮均通过。证据工作区全量验收_20261206/agent_ui_probe.mjs与agent_ui_dom_probe.log，测试依赖只装在该工作区ui-test-tools。新增5项JS回归，完整JS142通过、Python732项中726通过/6历史跳过。最新日志agent_ui_js_regression.log与agent_ui_python_regression.log。视觉布局/真实PDF点击仍未用原生Edge复核。

- 最新增量：用户要求引用后向 Agent 提问须同时发送引文。前端原已携带 quotes，断点在 conversation_service 的规划提示未包含它。现规划提示携带完整引文/页码/论文，预留3000字符传输预算；本地回退优先引文范围而非旧话题，ask材料确保包含引文所属论文。model_reading 明确解释引文及上下文。新增3项回归，包括真实 AgentSession→问答模型的模拟运输链路。未操作 Edge；最新日志 quote_regression.log。

- 用户方便后复测公式不冻结、引用滚到原句、视觉内容显示及后续操作。
- 引用来源存在不能代替语义/统计正确性审阅；30条真实译文人工复核尚未完成，本轮仅抽测。扫描PDF无自动OCR，现有视觉工具单独调用。
- 新故障先抓请求、响应和trace定点修复，不要回退到摘录拼装。
