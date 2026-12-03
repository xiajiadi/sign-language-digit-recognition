# 数字手语识别系统 | Sign Language Digit Recognition

人工智能课程设计：面向特殊教育数学课堂的静态数字手语识别与互动学习。

本仓库是小组唯一的项目基线（Single Source of Truth）。数字类别范围及手势标准以小组最终确认的国家通用手语规范为准；尚未核验的图示不得作为标注依据。

## 目录
- `data/raw/`：经授权、去标识化的原始手势图片
- `data/processed/`：预处理结果（大型派生数据不入库）
- `data/splits/`：训练、开发、测试集划分清单
- `data/metadata.csv`：样本登记模板
- `docs/standards/`：规范出处与可公开引用的资料
- [`docs/`：课程设计文档与软件工程设计报告 v3.0 定稿](docs/README.md)
- `src/`：数据处理、训练及推理代码
- `models/`：模型说明、权重下载链接
- `experiments/`：实验配置、指标和结果
- `app/`：教育应用原型

## 协作
先阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。默认从 main 创建个人或任务分支，经 Pull Request 合并。提交图片前须核实授权及隐私，禁止提交未经授权的教材扫描件、可识别学生身份的图像、密钥及个人信息。
