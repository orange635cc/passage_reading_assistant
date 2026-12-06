# 文献阅读与整理助手

以大模型智能阅读为核心，支持5篇论文的问答、五栏目速读卡、2至5篇比较、元数据工具和数字引用回查。单Agent，原生JavaScript前端与Python标准库后端。

## 在线课程交付

- [完整交付包与原始演示视频（发行版附件）](https://gitcode.com/gcw_aombpXjD/passage_reading_assistant/-/releases/course-delivery-20261206)
- [交付材料索引与运行说明](docs/交付/README.md)
- [规格书](docs/交付/项目规划书/spec.md)、[设计书](docs/交付/项目规划书/design.md)、[任务书](docs/交付/项目规划书/tasks.md)
- [项目交付与验收说明](docs/交付/项目交付与验收说明.pdf)

直接克隆本仓库时使用 `py -3.13 server.py`，然后上传论文并设置模型；下方外部演示数据的启动方式适用于发行版完整压缩包。

## 启动

安装Python 3.9以上，推荐3.13。Node.js仅用于前端回归，不是运行依赖。
在本目录运行：

```powershell
py -3.13 server.py --data-dir "../07_演示数据"
```

也可双击交付包根目录“启动演示.cmd”。浏览器打开终端显示的地址，默认 http://127.0.0.1:8765。关闭服务按Ctrl+C。

五篇PDF与已生成速读卡/比较表位于源码目录外的07_演示数据。当前默认安全离线，不附任何个人密钥。PDF、已有卡片、已有表格、元数据可直接查看；新问答、生成卡片/比较、语义Agent需要在页面模型设置中填写自己的兼容模型接口、模型名和密钥，测试连接后关闭离线模式。未经配置会明确提示，不能把摘录当成模型成功。

## 结构与证据

server.py入口；app业务；core解析/索引/检索/引用；infra模型与存储；web接口；static和vendor前端；skills两个技能；tests与tests_js回归。完整CodeArts开发资料在.codeartsdoer，并在交付包02_开发过程单独列出spec.md、design.md、tasks.md及会话。

RAG采用倒排索引与BM25变体排序，不要求向量数据库。默认界面以模型阅读全文/长文分段综合回答；传统检索链路通过问答接口mode="retrieval"单独验证，完整检索命中与逐字引用证据在04_验收证据。两条链路明确区分。

元数据使用app/agent_tools.py注册的metadata_query进程内工具，满足“工具调用或MCP”中的工具调用选项，不声称部署了远程MCP服务。产品为单Agent，开发工具历史中的子任务不属于产品多Agent架构。

## 验证

推荐双击“运行回归.cmd”，它会设置PAPERS_DIR指向交付包中的SAGE真实测试素材；需安装Node.js才能运行JS回归。手动运行Python时，先设置 `$env:PAPERS_DIR="../07_演示数据/测试素材"`。没有设置素材目录时，另有3项真实SAGE测试会跳过，不等于已经通过。

```powershell
py -3.13 -B -m unittest discover -s tests -q
node --test tests_js/*.test.js
```

当前全量：Python732项中726通过、6项历史范围冻结检查跳过；JavaScript142通过。真实在线API35项场景通过；后续界面交互另有独立DOM验证。6项跳过可用RUN_HISTORICAL_SCOPE_CHECKS=1启用，仅针对旧阶段冻结范围。

已知边界：无自动OCR，不访问搜索/爬虫；模型输出仍需审阅。元数据未知或冲突字段需人工核对。展示视频按用户要求保留原片5分05.6秒。演示视频未完整展示五栏目速读成品，已在真实生成样例与演示数据中补充。更详细说明见06_项目文档。
