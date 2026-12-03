# 基线恢复记录

| 输入 | 实际读取和版本 | 发现 |
|---|---|---|
| GitHub main | 8cb472573907bfb860d17bad903d45bedf810e98。前序 79e2d91（PR #4 v3.0），36fdb6c（原图），3d61af8（PR #3 伦理更新） | PR #3 的 Word 修订晚于 v3.0 正文采用的旧伦理表。 |
| Handoff v1.0 | 2026-12-03，现有用户交接材料，1675 行，完整两段读取；另一个副本内容一致 | 保留课程要求、自主模型、教学和数据原则。“约50人、已获授权”仍缺逐样本原始证据。 |
| docs/design v3.0 | Word blob 5150ca25aaacf22e0ececa092692f221d269feda，PDF blob c63dab3635fb18928551220ace5840367477d28f | Word 读取到289个段落、35张表及15幅图，PDF逐页抽取39页文本。复用生成源和版式，修订特定章节。 |
| v3.0 配套 ZIP | acddd138b6477d54319be5094cba90f3e878b5df，CRC 合格，解包检查全部27成员 | 13 个 SVG、11 个 CSV、说明和参考源/测试。原窗口规则保留。 |
| 最新伦理文件 | ethics-report.docx fdff773abc601dc375a79f32ebafc75ec3f608cc，ethics-one-page.docx 47515d0d5ac3c29c4ce0ac040a64912e89cb5f56 | 完整读段落和表格。以最新六项标准为准，删除期限是拟议。 |
| docs/standards | 两张国家通用数字手语 0–5／6–10 图，b0981ea3802a2344412240fffbec214c6f61121b 和 559e898237f677120e579f8db9e7d72aaaa37a0d | 核对两图及出处索引；保留示意、掌向和变体管理。原典页码及专业复核状态未改变。 |
| 数据目录 | 716 个跟踪图像，metadata.csv 3aa344602ad8099dab06dd372d2de8fa4a8fc39c，splits 只有说明 | 旧表0行。文件级审计已完成，真实人和授权证据缺失。 |
| 各项目说明 | README、CONTRIBUTING、docs/ethics/README、docs/standards/README、data/raw/README、data/processed/README、data/splits/README、app/src/models/experiments 的 README | 旧文案中的“采集者”容易混同参与者。v3.1 契约明确区分角色，既有说明与组员产物保留。 |
