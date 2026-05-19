# 医疗知识图谱构建方案说明

## 1. 研究背景与目标

本项目的目标不是继续沿用传统的“关键词共现图”，而是面向医疗问答语料，构建一套可用于 GraphRAG 的医疗知识图谱流程。该流程需要同时满足以下要求：

1. 能适配当前 `question.csv / answer.csv` 的问答型医疗语料。
2. 能在 Neo4j 中形成结构化节点和边，而不是只有无语义的共现关系。
3. 能与现有知识库向量检索链路并行工作。
4. 能在前端“刷新图谱预览/三元组”功能中直接观察构图效果。

在原始实现中，图谱构建主要存在三个问题：

1. 实体抽取依赖 `jieba.analyse.extract_tags`，本质上是关键词提取，不是医疗命名实体识别。
2. 关系类型只有 `MENTIONS` 和 `RELATED`，缺少医学语义。
3. 图更接近文本共现图，难以为医疗场景下的 GraphRAG 提供高质量结构化证据。

因此，本项目将图谱构建拆分为两个阶段：

1. 第一阶段：医疗 QA 结构图 + 规则关系抽取。
2. 第二阶段：在第一阶段基础上，引入 `CMeIE` 监督式关系抽取模型，替代纯规则关系。

## 2. 数据结构与总体思路

当前输入数据为两份 CSV：

- `data/test/knowledge/question.csv`
- `data/test/knowledge/answer.csv`

字段结构如下：

1. `question.csv`
   - `question_id`
   - `content`
2. `answer.csv`
   - `ans_id`
   - `question_id`
   - `content`

这意味着语料天然具有如下结构：

- 一个问题 `Question`
- 对应一个或多个答案 `Answer`

结合这一结构，本项目将检索链路与图谱链路分离：

1. 向量检索链路
   - 主入口仍然是 `question`
   - 问题文本切分、向量化后进入知识库
   - 命中后根据 `question_id` 关联答案
2. 图谱构建链路
   - 直接读取原始 `question.csv / answer.csv`
   - 在图数据库中构建 `Question / Answer / Chunk / Entity / Relation`
   - 为后续 GraphRAG 提供实体与关系层面的结构化补充

因此，图谱构建不依赖先构建向量库，二者是并行链路。

## 3. 第一阶段工作

### 3.1 第一阶段目标

第一阶段的目标是把原来的“关键词共现图”升级为“医疗 QA 结构图”，核心思想是：

1. 保留问题作为主检索入口。
2. 将答案作为主要医学事实载体。
3. 把图谱核心结构从“实体-文本块”扩展为“问题-答案-句子块-实体-关系”。
4. 在没有现成可直接使用的中文医疗关系抽取模型前，先用规则方式落地 typed relation。

### 3.2 第一阶段节点设计

第一阶段图谱包含以下核心节点：

1. `Question`
   - 表示用户问题
   - 关键属性：
     - `question_id`
     - `text`
     - `source`
     - `kb_name`

2. `Answer`
   - 表示某个问题的一条答案
   - 关键属性：
     - `answer_id`
     - `question_id`
     - `text`
     - `source`
     - `kb_name`

3. `Chunk`
   - 当前主要有两种：
     - `question` 类型文本块
     - `answer_sentence` 类型文本块
   - 关键属性：
     - `chunk_id`
     - `content`
     - `chunk_kind`
     - `question_id`
     - `answer_id`
     - `sentence_index`
     - `source`
     - `kb_name`

4. `Entity`
   - 表示实体节点
   - 关键属性：
     - `name`
     - `canonical_name`
     - `entity_type`
     - `kb_name`

### 3.3 第一阶段边设计

第一阶段使用两层边：

#### 1. 结构边

- `Question -[:HAS_QUESTION_CHUNK]-> Chunk`
- `Question -[:HAS_ANSWER]-> Answer`
- `Answer -[:HAS_SENTENCE]-> Chunk`
- `Entity -[:MENTIONS]-> Chunk`

这些边用于明确表达 QA 结构和文本证据来源。

#### 2. 医疗语义边

第一阶段新增了以下 typed relation：

- `INDICATES_DISEASE`
- `RECOMMENDS_EXAM`
- `RECOMMENDS_DRUG`
- `TREATS`
- `BELONGS_TO_DEPARTMENT`
- `HAS_WARNING_SIGN`
- `CONTRAINDICATED_FOR`
- `LOCATED_IN`
- `RELATED`

其中：

1. `RELATED` 保留为低语义强度的共现边。
2. 其他关系作为面向医学语义的 typed relation。

### 3.4 第一阶段实体抽取

第一阶段不再使用纯 `jieba` 关键词，而是引入本地 NER 模型：

- `models/medical_ie/ner/bert-base-chinese-medical-ner`

实现方式为：

1. 优先使用 `BertForTokenClassification` 做序列标注。
2. 根据非 `O` 标签恢复实体 span。
3. 若模型未抽到足够实体，再使用规则和正则做 fallback。

这是“模型优先，规则兜底”的混合方案，目的是在不增加过多工程复杂度的前提下提高实体召回。

### 3.5 第一阶段实体标准化与分类

第一阶段实现了轻量标准化，而非完整医学本体链接：

1. 去除噪声字符和多余空白。
2. 统一大小写和常见格式。
3. 预留本地别名映射目录：
   - `models/medical_ie/linking/alias_dict`
   - `models/medical_ie/linking/canonical_map`

同时对实体进行粗粒度类型分类，主要包括：

- `Symptom`
- `Disease`
- `Drug`
- `Exam`
- `LabTest`
- `BodyPart`
- `Treatment`
- `Population`
- `Department`
- `WarningSign`
- `Entity`

其中 `Entity` 为兜底类别。

### 3.6 第一阶段关系抽取

第一阶段关系集合是预先定义的，具体某条边是否成立则由规则分析得出，因此属于“预定义 schema + 规则识别”的方案。

典型规则包括：

1. `INDICATES_DISEASE`
   - 当句中出现“考虑、可能、提示、不排除”等表达时，将症状与疾病连接。

2. `RECOMMENDS_EXAM`
   - 当句中出现“建议检查、复查、完善检查、监测”等表达时，将症状或疾病与检查相连。

3. `RECOMMENDS_DRUG`
   - 当句中出现“服用、口服、使用、可用”等表达时，将症状或疾病与药物相连。

4. `TREATS`
   - 当句中出现“治疗、缓解、改善”等表达时，将药物或治疗方式与疾病或症状相连。

5. `BELONGS_TO_DEPARTMENT`
   - 当句中出现“挂某科、去某科就诊”等表达时，将症状或疾病与科室相连。

6. `HAS_WARNING_SIGN`
   - 当句中出现“如出现……立即就医、警惕、危险信号”等表达时，将疾病或症状与警示信号相连。

7. `CONTRAINDICATED_FOR`
   - 当句中出现“禁用、慎用、不适合某类人群”等表达时，将药物或治疗方式与人群相连。

8. `LOCATED_IN`
   - 当症状或疾病有明确身体部位描述时建立部位关系。

### 3.7 第一阶段图谱效果

第一阶段的优势：

1. 让图谱从单纯共现图升级为带医学语义的结构图。
2. 形成了 `Question / Answer / Chunk / Entity` 的清晰结构。
3. 可以在前端直接观察 typed relation 分布。

第一阶段的局限：

1. 规则关系抽取上限明显。
2. 对复杂长句、跨句关系和隐含语义的识别能力有限。
3. 规则容易出现领域覆盖不全和边界歧义问题。

因此，第一阶段完成后需要引入监督式关系抽取，这就是第二阶段工作的动机。

## 4. 第二阶段工作

### 4.1 第二阶段目标

第二阶段的目标是：

1. 使用 `CMeIE` 标注数据训练监督式中文医疗关系抽取模型。
2. 将模型接入图谱构建流程，替代或补充第一阶段规则关系。
3. 让图谱中的 typed relation 更接近真实医学关系，而不是单纯由模板触发。

第二阶段采用的基础资源包括：

- 基座模型：`models/medical_ie/base/medbert-kd-chinese`
- 关系抽取数据：`models/medical_ie/datasets/CBLUE-main/CBLUE-main/CBLUEDatasets/CMeIE`
- 训练脚本：`data/test/Graph_test/stage_2/train_cmeie_relation_re_only.py`
- 构图脚本：`data/test/Graph_test/stage_2/build_test2_qa_question_only_graph_stage2.py`

### 4.2 第二阶段训练环境处理

第二阶段实际落地过程中，先后处理了以下环境与兼容性问题：

1. `CMeIE` 数据目录兼容
   - 用户下载的数据中 schema 文件名为 `schema.json`
   - 原始代码期望 `53_schemas.json`
   - 因此修改代码，使其兼容：
     - `53_schemas.json`
     - `53_schema.jsonl`
     - `schema.json`

2. `transformers` 与本地 `.bin` 权重兼容
   - 当前 `transformers` 在某些版本下会对低版本 `torch` 加载 `.bin` 权重施加限制
   - 因此在本地模型加载处加入了兼容逻辑，允许从本地 `pytorch_model.bin` 恢复编码器参数

3. `tokenizer.encode_plus` 兼容
   - 对 CBLUE 数据集编码逻辑进行了兼容改写，统一使用 tokenizer 的现代接口

4. CBLUE 训练器兼容
   - 修复了优化器导入和 GPU/CPU mask 索引上的兼容问题

这些处理的目标是保证第二阶段可以在当前本地环境中稳定训练和推理，而不依赖重新搭建全新项目。

### 4.3 第二阶段训练策略

第二阶段最初尝试直接复用完整 IE 流程，但考虑到：

1. 第一阶段已完成 `ER` 训练。
2. 当前主要瓶颈在 `RE`。
3. 重跑整个 IE 流程耗时过高。

因此最终采用了 `RE-only` 的训练策略，即只继续关系抽取部分的训练。

第二阶段最终采用的较优参数为：

- `max_length = 128`
- `train_batch_size = 16`
- `eval_batch_size = 32`
- `learning_rate = 3e-5`
- `epochs = 4`
- `earlystop_patience = 4`
- `logging_steps = 200`

其中最关键的调整是：

1. 将 `max_length` 控制在 128，降低计算量。
2. 将验证触发频率从高频改为 `200 step` 一次。
3. 提高 `earlystop_patience`，避免模型在仍然上涨时被过早停止。

### 4.4 第二阶段训练结果

在最终一版训练中，开发集最佳结果为：

- `precision = 0.7208775802993732`
- `recall = 0.6480148858063866`
- `f1 = 0.6639966232576745`
- `best step = 5400`

与前一版 `F1 = 0.4489` 的结果相比，提升约 `21.5` 个点，说明第二阶段训练策略有效。

从可比公开结果来看，这一结果已经达到较强工程可用水平，可以作为第二阶段图谱构建的正式关系模型。

### 4.5 第二阶段关系抽取接入方式

第二阶段在后端中引入了 `MedicalRelationExtractor`，并支持三种模式：

1. `rule`
   - 仅使用第一阶段规则关系

2. `hybrid`
   - 规则关系 + `CMeIE` 模型关系
   - 适合作为默认模式，既保留规则稳定性，又引入监督式关系

3. `cblue`
   - 优先使用监督式关系
   - 规则仅在模型不可用时回退

第二阶段构图默认建议使用 `hybrid` 模式，因为它更稳妥：

1. 对规则非常明确的关系保留高可解释性。
2. 对复杂句式则由监督模型补足。
3. 不会因模型偶尔漏召回而完全丢失明显关系。

### 4.6 第二阶段构图脚本

第二阶段构图脚本位于：

- `data/test/Graph_test/stage_2/build_test2_qa_question_only_graph_stage2.py`

它默认绑定以下资源：

1. 知识库：`test2_qa_question_only`
2. Neo4j 数据库：`test2-qa-question-only-stage2`
3. 问题数据：`data/test/knowledge/question.csv`
4. 答案数据：`data/test/knowledge/answer.csv`
5. NER 模型：`models/medical_ie/ner/bert-base-chinese-medical-ner`
6. 基座模型：`models/medical_ie/base/medbert-kd-chinese`
7. 关系模型：`models/medical_ie/relation/finetuned/ie/medbert-kd-chinese`
8. `CMeIE` schema：自动兼容 `53_schemas.json / 53_schema.jsonl / schema.json`

推荐的构图方式是：

1. 先用小规模样本试构，如 `--max-source-chunks 1000`
2. 确认前端预览正常后，再扩大规模

为了将第一阶段与第二阶段图谱分开保存，当前项目新增了知识库到 Neo4j database 的映射规则：

- `test2_qa_question_only -> test2-qa-question-only-stage2`

这样做的结果是：

1. 第二阶段构图会写入独立数据库。
2. 前端预览该知识库时会默认读取该数据库。
3. 后续 GraphRAG 检索该知识库时，也会默认连接该数据库。

### 4.7 第二阶段产物

第二阶段训练输出目录为：

- `models/medical_ie/relation/finetuned/ie/medbert-kd-chinese`

核心产物包括：

1. `pytorch_model_re.pt`
2. `re/model.safetensors`
3. `re/config.json`
4. `ie_medbert-kd-chinese_re_only.log`

其中：

1. `re/` 目录是后续推理和构图时实际使用的关系模型目录。
2. `pytorch_model_re.pt` 是额外保存的关系模型权重。
3. `log` 文件用于记录训练过程与最佳指标。

### 4.8 第二阶段工程优化

在第二阶段关系模型接入完成后，实际构图测试表明，全量构图的主要瓶颈不是 Neo4j 写入，而是关系模型推理。具体来说，耗时主要集中在以下部分：

1. 每个答案被切分为多个句子块。
2. 每个句子块会抽取多个实体。
3. 关系模型需要对句内实体对逐一判断关系。

如果不做工程优化，构图时间会随着“句子数 × 实体对数”明显增长。因此，本项目在第二阶段进一步加入了三项低风险优化。

#### 1. 候选实体类型预筛

关系模型不再对所有实体对无差别尝试，而是先按实体粗类型做方向约束。例如：

- `Symptom -> Disease / Exam / Drug / BodyPart / Department`
- `Disease -> Symptom / Exam / Drug / Treatment / Department`
- `Drug -> Disease / Symptom / Population`
- `BodyPart -> Disease / Symptom`

这样做的目的有两个：

1. 去掉大量明显无意义的候选对，例如 `Department -> BodyPart`。
2. 在尽量不损失医学语义关系召回的前提下，减少关系模型前向推理次数。

这类优化属于“可控约束”，通常带来的是提速与降噪，而不是简单的性能损失。

#### 2. 句子级标记文本缓存

在关系抽取过程中，同一句子内的主体-客体对需要插入 `<s> / <o>` 标记形成模型输入。原先每个候选对都是即时构造。优化后，系统在句子级维护主体/客体到标记文本的缓存，避免重复字符串查找和重复标记。

这一优化主要减少的是：

1. 实体 span 重复查找。
2. 文本标记构造开销。

它不会改变模型输出逻辑，因此基本不影响效果。

#### 3. 关系推理批处理

原始实现更接近“单个候选对逐条推理”，即每个候选对都单独做一次 tokenizer 编码和模型前向。优化后，系统将同一句子中的候选对按 batch 合并：

1. 先构造一批带标记的候选文本。
2. 批量调用 tokenizer。
3. 批量送入 GPU 做关系预测。

这项优化的收益最明显，因为它提高了 GPU 利用率，并显著减少了 Python 侧循环调度和多次前向调用开销。

#### 4. 优化后的统计输出

为便于实验分析，当前构图统计中补充了关系模型推理相关指标，例如：

- `raw_candidate_pairs`
- `filtered_candidate_pairs`
- `encoded_candidate_pairs`
- `skipped_missing_markers`
- `model_batches`
- `predicted_relations`

其中：

1. `raw_candidate_pairs` 表示类型预筛前的原始实体对数量。
2. `filtered_candidate_pairs` 表示经过类型筛选后真正进入候选集的实体对数量。
3. `encoded_candidate_pairs` 表示实际送入模型编码并参与推理的候选对数量。
4. `model_batches` 表示关系模型本轮构图总共执行了多少个 batch 前向。

这些指标可以直接用于分析优化前后的提速效果。

## 5. 第二阶段构图与验证建议

### 5.1 推荐构图环境

第二阶段构图建议优先使用具备 GPU 的 `biyesheji` 环境，而不是普通 `base` 环境。原因是：

1. 构图阶段仍需要进行 NER 和关系模型推理。
2. `biyesheji` 环境已经验证过 GPU 可用。
3. 该环境中 `torch / transformers / numpy / pandas / sklearn` 已经调到兼容状态。

只有当 `biyesheji` 环境无法导入项目依赖时，才建议回退到项目默认环境。

### 5.2 推荐构图命令

```powershell
conda run -n biyesheji python F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\data\test\Graph_test\stage_2\build_test2_qa_question_only_graph_stage2.py --relation-extractor-mode hybrid --max-source-chunks 5000
```

如果要全量构图，可在验证通过后去掉 `--max-source-chunks 5000`。

如果需要进一步兼顾全量构图时间与效果，推荐优先调整以下参数，而不是直接退回第一阶段规则版：

1. `--max-answers-per-question 1`
2. `--top-entities-per-chunk 4`
3. `--answer-sentence-max-chars 140` 或 `160`
4. `--relation-confidence-threshold 0.65` 到 `0.70`

这些参数的本质都是控制“关系模型候选对规模”，从而降低全量构图时间。

### 5.3 前端验证方式

在前端选择知识库 `test2_qa_question_only` 后，点击“刷新图谱预览/三元组”，重点观察以下内容：

1. 顶部统计指标
   - 文本块节点数
   - 实体节点数
   - 提及关系边数
   - 关联关系边数

2. “关系边”页签
   - 是否出现更多 typed relation，而不再主要只有 `MENTIONS / RELATED`
   - 是否出现如下关系：
     - `INDICATES_DISEASE`
     - `RECOMMENDS_EXAM`
     - `RECOMMENDS_DRUG`
     - `TREATS`
     - `BELONGS_TO_DEPARTMENT`
     - `HAS_WARNING_SIGN`
     - `CONTRAINDICATED_FOR`
     - `LOCATED_IN`

3. “关系类型分布”小表
   - 是否出现更丰富的医疗语义关系分布
   - `RELATED` 占比是否下降

4. “三元组”页签
   - 查看主语、谓语、宾语是否更符合医学语义
   - 重点看实体之间是否形成明确可解释关系

5. “图可视化”页签
   - 查看中心实体四周是否出现更多语义边
   - 双击节点切换中心实体后，观察关系扩展是否合理

### 5.4 评估重点

前端验证时应重点比较第一阶段与第二阶段的区别：

1. typed relation 数量是否明显增加。
2. `RELATED` 是否被更具体的关系替代。
3. 关系边是否更符合人工阅读直觉。
4. 图可视化中是否能通过关系边看出更清晰的医学结构。

## 6. 当前阶段结论

截至当前版本，项目已经完成：

1. 第一阶段：
   - 医疗 QA 结构图落地
   - 本地医疗 NER 接入
   - 规则型 typed relation 构建

2. 第二阶段：
   - `CMeIE` 监督式关系抽取训练环境打通
   - `RE-only` 训练完成
   - 最佳 `dev F1 = 0.6640`
   - 关系模型已可正式接入图谱构建

当前最合理的下一步不是继续盲目调参，而是：

1. 使用第二阶段模型构建图数据库。
2. 在前端验证 typed relation 的实际质量。
3. 根据图谱效果，再决定后续是：
   - 继续优化关系模型
   - 还是进入 GraphRAG 检索与回答质量评估阶段

如果后续仍需要继续压缩全量构图时间，则优先沿着以下工程方向推进：

1. 进一步收紧候选实体类型组合。
2. 在关系推理阶段做更大的 batch。
3. 将 `RELATED` 的生成策略从“广覆盖”调整为“高置信、低噪声”。

## 7. QA 分离知识库主系统集成

### 7.1 集成动机

前两阶段主要解决的是“如何为 QA 分离医疗语料构建向量库与知识图谱”。但如果知识库管理页面和主问答链路仍沿用通用文件方案，那么这些能力只能停留在实验脚本层，无法被正式产品使用。因此，本项目继续完成了 QA 分离知识库在主系统中的集成。

集成目标包括：

1. 在新建知识库时显式区分“通用文件”和“QA 分离”两类知识库。
2. 让 QA 分离知识库拥有独立的上传、重建向量库、构图配置和构图入口。
3. 让主 RAG 问答链路在选择 QA 分离知识库时自动切换到“问题向量检索 + 答案回填”模式。
4. 保证已有知识库能够自动补齐类型信息，而不是要求用户手工迁移。

### 7.2 知识库元数据扩展

为支持两类知识库并存，项目在数据库层新增了两类元数据字段：

1. `knowledge_base.kb_type`
   - `generic_file`
   - `qa_separated`

2. `knowledge_file.file_role`
   - `generic`
   - `question`
   - `answer`

这样做的意义是：

1. `kb_type` 用于控制前端交互、向量化方式、图谱构建模式和聊天链路分支。
2. `file_role` 用于区分同一知识库中的问题文件和答案文件，便于展示、删除、重建和图谱构建。

### 7.3 旧知识库迁移策略

考虑到系统中已经存在旧知识库，项目在迁移逻辑中增加了自动补设类型的处理：

1. `test2_qa_question_only`
   - 自动补设为 `qa_separated`

2. 其他已有知识库
   - 默认补设为 `generic_file`

3. 文件角色补设
   - 文件名为 `question.csv` 的记录自动补设为 `question`
   - 文件名为 `answer.csv` 的记录自动补设为 `answer`
   - 其他文件补设为 `generic`

这样可以保证：

1. 已有 QA 实验知识库可直接进入新的产品化链路。
2. 旧的普通知识库不受影响，继续沿用原有逻辑。

### 7.4 QA 分离知识库的文件管理流程

在知识库管理页面中，新增知识库时加入了“知识库类型”选项：

1. `通用文件`
2. `QA 分离`

当选择 `通用文件` 时：

1. 页面继续使用原有的多文件上传方式。
2. 向量库重建逻辑与原系统一致。
3. 图谱构建默认走通用文件模式。

当选择 `QA 分离` 时：

1. 上传入口拆分为两个按钮：
   - 上传问题文件 `question.csv`
   - 上传答案文件 `answer.csv`
2. 文件处理配置改为固定展示：
   - 问题文件名
   - 答案文件名
   - 默认答案回填数
3. 问题文件与答案文件都会保存在知识库目录中，但只有问题文件参与向量化。

这一设计的核心思想是：

1. 用界面显式体现 QA 分离知识库与普通文档库的差异。
2. 保证用户在答辩和演示时能直观看到该系统不是通用文件流程的简单复用。

### 7.5 QA 分离知识库的向量化逻辑

QA 分离知识库不再调用原来的通用 `recreate_vector_store` 逻辑，而是单独走 `recreate_qa_vector_store`：

1. 自动读取知识库目录下固定命名的：
   - `question.csv`
   - `answer.csv`
2. 从 `question.csv` 中构建 question-only 向量文档。
3. 按 `question_id` 建立 `question -> answers[]` 映射。
4. 将答案索引保存为 sidecar 数据文件，供问答阶段扩展答案。

这意味着：

1. QA 分离知识库的主检索对象始终是问题文本。
2. 答案不会直接参与向量召回，从而避免长答案和模板化语言稀释问题匹配信号。

### 7.6 QA 分离知识库的图谱构建逻辑

QA 分离知识库在点击“构建/更新图谱索引”或“重建向量库后自动构图”时，会自动切换为 `medical_qa` 模式。

其特点是：

1. 图谱输入固定来自：
   - `question.csv`
   - `answer.csv`
2. 关系抽取模式支持：
   - `rule`
   - `hybrid`
   - `cblue`
3. 前端图谱配置中新增了适用于 QA 分离知识库的展示项，例如：
   - 图谱模式
   - 关系抽取模式
   - 关系置信度阈值
   - 答案句最大字符数
   - 图谱使用答案上限
   - NER 模型路径
   - 关系模型路径
   - Schema 路径
   - CBLUE 根目录

其中一部分参数允许调整，另一部分默认只展示不建议修改。这样做兼顾了：

1. 真实可配置性
2. 答辩展示时的系统可解释性

### 7.7 主问答链路集成

在主 RAG 对话页面中，当用户选择的是 `qa_separated` 类型知识库时，系统会自动切换检索行为：

1. 先对 `question.csv` 中的问题向量进行检索。
2. 获取命中问题对应的 `question_id`。
3. 再按配置的“每个命中问题扩展答案数”回填答案。
4. 将“相似问题 + 参考答案”组合为最终上下文，再交给大模型。

这与通用文件知识库的区别在于：

1. 通用文件知识库：直接把命中的文档块送入 Prompt。
2. QA 分离知识库：先检索问题，再把答案作为后召回证据补入 Prompt。

系统默认每个问题扩展 `2` 条答案，同时保留前端可配置能力，以便实验比较。

### 7.8 集成后的系统收益

完成该集成后，项目不再只是“写了一个实验脚本”，而是把 QA 分离医疗知识库真正变成了主系统的一等能力。其收益主要体现在：

1. 知识库管理层面
   - 用户可以显式创建 QA 分离知识库。
   - 上传、重建、构图和预览流程形成闭环。

2. 问答链路层面
   - 主检索入口与数据结构保持一致，即只对问题进行向量检索。
   - 答案通过 `question_id` 后召回，更符合该医疗 QA 数据集的实际特征。

3. 图谱链路层面
   - 图谱构建不再依赖通用文件路径猜测，而是明确使用问题文件和答案文件。
   - 第二阶段关系模型可以直接在主系统图谱流程中发挥作用。

4. 实验与答辩展示层面
   - 可以在前端清晰展示“知识库类型不同，处理流程不同”的系统设计思想。
   - 便于从工程实现角度论证该方法并非简单套用通用文档 RAG。

### 7.9 Vue 前端适配

在系统主前端 `langchain_chatRAG` 中，本项目进一步将 QA 分离知识库的概念落到实际页面交互，而不再停留在后端脚本或 Streamlit 原型层面。适配主要包括以下几部分：

1. 知识库管理页
   - 新建知识库表单新增 `知识库类型` 下拉框：
     - `通用文件`
     - `QA 分离`
   - 当选择 `QA 分离` 时，上传区不再显示通用的拖拽上传，而是拆分为：
     - `上传问题文件`
     - `上传答案文件`
   - 页面会显式提示：
     - 仅 `question.csv` 参与向量化
     - `answer.csv` 在问答阶段按 `question_id` 回填
     - 图谱构建同时使用问题与答案文件

2. 文件处理配置展示
   - 对 `QA 分离` 类型知识库，不再展示通用文本切分参数，而改为展示更符合该数据结构的配置项：
     - 向量化文件：`question.csv`
     - 答案回填方式：按 `question_id`
     - 默认回填答案数
   - 这样可以让用户在前端直接看到该知识库与普通文档库在检索策略上的差异。

3. 图谱处理配置展示
   - 当知识库类型为 `QA 分离` 时，图谱配置区会额外显示第二阶段相关参数：
     - `relation_extractor_mode`
     - `relation_confidence_threshold`
     - `answer_sentence_max_chars`
     - `max_answers_per_question`
     - `ner_model_path`
     - `relation_model_path`
     - `relation_schema_path`
     - `cblue_root_path`
   - 其中一部分参数可直接调节，另一部分默认展示为系统推荐值，主要用于答辩展示和流程解释。

4. 向量库重建分支
   - 对 `通用文件` 知识库，前端继续调用原有的 `recreate_vector_store`。
   - 对 `QA 分离` 知识库，前端切换为调用 `recreate_qa_vector_store`。
   - 这保证了主系统页面上的“重建向量库”按钮已经能够真正触发 QA 分离知识库的专用处理逻辑。

5. 文件列表与文档编辑区差异化处理
   - `QA 分离` 类型知识库的文件表新增 `文件角色` 列，用于显示：
     - `问题文件`
     - `答案文件`
   - 同时隐藏通用文档库里的“向量库内文档编辑”和“添加至向量库”等操作，避免用户误将 QA 文件当作普通 chunk 文档编辑。

6. RAG 对话设置面板
   - 在 RAG 对话页中，当用户选择 `QA 分离` 类型知识库时，设置面板会额外显示：
     - 当前知识库为 `QA 分离`
     - 检索逻辑说明
     - `每个命中问题扩展答案数`
   - 这一设置最终会随聊天请求一起传入后端，真正影响主问答链路。

通过这一层前端适配，系统最终实现了“后端支持 QA 分离逻辑 + 前端可显式操作 QA 分离流程”的完整闭环。这一点对于系统演示和论文答辩尤其重要，因为它能够直观说明：

1. 本项目并不是只在后台实现了一套实验性脚本。
2. QA 分离医疗知识库已经被产品化为主系统能力。
3. 知识库创建、文件上传、向量化、图谱构建、问答检索之间的差异化流程在界面上均有明确体现。
