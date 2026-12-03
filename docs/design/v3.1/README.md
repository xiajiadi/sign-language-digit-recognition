# 面向特殊教育数概念入门的国家通用数字手语识别与交互学习系统

**v3.1 候选设计基线。** 项目负责人通过 PR 评审后再决定是否替代正式 v3.0。原 Word、PDF、图包和伦理材料保留。

- [报告 Word](software-design-report-v3.1.docx) · [报告 PDF](software-design-report-v3.1.pdf)
- [全部可编辑工程图与参考代码的 ZIP](engineering-kit-v3.1.zip)
- [接手与版本证据](baseline-evidence.md) · [设计变更](change-log.md)
- [真实数据盘点](data-audit.md) · [治理设计](data-governance.md) · [数据词典及迁移](data-dictionary.md)
- [实时接口](interface-contract.md) · [需求追踪表](traceability.csv) · [后续实施与五人分工](implementation-plan.md)
- [文件清单](DELIVERABLES.md) · [SHA-256](SHA256SUMS.txt) · [本轮参考测试记录](test-evidence.txt)

## 在本目录执行

Python 3.11 或更高版本。安装 jsonschema 和 Pillow 后可复现合成测试。SVG 图源可在 Inkscape 中打开或导出。实际数据和授权台账保存在受控环境，禁止用公开仓库公开身份映射或许可原件。

```bash
python -m pip install -r reference/requirements.txt
PYTHONPATH=reference python -m unittest discover -s tests -v
python reference/contracts.py templates
python reference/governance.py
```

模板中的数据字典、Schema 和迁移说明对齐。迁移用 python reference/migrate_metadata.py 指定旧表和受控的新输出路径，只生成隔离草稿。盘点用 python reference/audit_images.py 指向已核准可读的仓库快照，输出汇总，默认不写回。版本清单以项目 SHA 校验，表内未填结果为待测。

报告源可在整个 GitHub 仓库检出后运行 python render_report.py 输出目录，另需 python-docx、Inkscape 和 Noto CJK 字体。两个官方整理图从同仓库 docs/standards 读取。Word 可直接修改，PDF 由其导出。配套 ZIP 收录不含媒体和个人信息的工程源、模板和测试记录，Word/PDF 随仓库分别提供。

## 当前关口

可构建无摄像辅助练习，按合成事件推进边界集成。716个原图文件的技术盘点已完成，参与者和授权证据尚不足，正式分区与训练阻断。成人模型性能、相机/设备联调、专业动作复核和儿童共创保留为后续验收。30 天拟议保留期及首个课堂试用点需负责人确认。
