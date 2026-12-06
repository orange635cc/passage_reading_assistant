# 课程交付入口

完整交付包：[GitCode发行版附件](https://gitcode.com/gcw_aombpXjD/passage_reading_assistant/-/releases/course-delivery-20261206)。

该附件为已经核查的原始交付快照，约246MB，SHA-256：`e6a1edc100344eaf1f48a6915a458e84925ff81d7f6ad64f0c0572011dc6e343`。线上仓库在该快照源码基础上增加了本页及文档、验收证据的直接查看入口，应用源码行为保持一致。

- 可运行代码、Git历史及完整`.codeartsdoer`：仓库根目录。
- 三份完整规划书：[spec.md](项目规划书/spec.md)、[design.md](项目规划书/design.md)、[tasks.md](项目规划书/tasks.md)。原始位置仍保留在`.codeartsdoer/specs/paper_reading_helper/`。
- 38个CodeArts项目会话的索引：开发过程/CodeArts会话索引.json。完整JSON和可读Markdown在发行版压缩包的02_开发过程/CodeArts会话中，含开发工具子会话。
- 两个技能：仓库skills/paper-reading及skills/paper-comparison。
- 六条真实调用链：仓库traces/；元数据工具、检索命中与测试证据见本目录验收证据/。
- 五篇PDF、生成样例、原始展示视频及完整演示数据：发行版压缩包内。

## 运行

直接克隆仓库后，可运行`py -3.13 server.py`建立空工作区，再上传论文并配置自己的模型接口。
需要直接查看已有产物时，下载并完整解压发行版交付包，双击其根目录“启动演示.cmd”；默认http://127.0.0.1:8765，以终端显示为准。

个人模型密钥不随代码或交付包发布；新的模型问答与生成需要配置自己的接口。原视频按用户要求保持未剪辑版本。

Python732项中726通过、6项历史范围检查跳过；JS142通过。详细结果及交付副本启动核查随附。
