# Stage 2

这一阶段用于把第一阶段的“规则关系抽取”升级成“`CMeIE` 监督关系抽取 + 规则回退”的混合图谱构建流程。

目录说明：

- `train_cmeie_relation_model.py`
  - 使用本地 `CBLUE` 仓库和 `medbert-kd-chinese` 微调 `CMeIE`
  - 产出关系模型目录：`models/medical_ie/relation/finetuned/ie/medbert-kd-chinese`
- `build_test2_qa_question_only_graph_stage2.py`
  - 用第二阶段关系模型重新构建 `test2_qa_question_only` 的图数据库

必备前提：

- 已有本地 `CBLUE` 仓库：
  - `models/medical_ie/datasets/CBLUE-main/CBLUE-main`
- 仍需单独下载 `CBLUEDatasets/CMeIE` 标注数据，并放到：
  - `models/medical_ie/datasets/CBLUE-main/CBLUE-main/CBLUEDatasets/CMeIE`

至少需要这些文件：

- `CMeIE_train.json`
- `CMeIE_dev.json`
- `53_schemas.json`

推荐顺序：

1. 先运行训练脚本，得到第二阶段关系模型。
2. 再运行构图脚本，把 `test2_qa_question_only` 重新构建成第二阶段混合图。
