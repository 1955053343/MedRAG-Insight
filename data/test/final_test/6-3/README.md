# 6.3 医疗 QA 检索效果实验说明

本目录用于毕业论文第六章 **6.3 医疗 QA 检索效果实验**。

本实验的目标不是评测最终大语言模型回答，而是评测 **医疗 QA 知识库检索阶段** 的效果，重点比较：

1. 不同知识库组织方式对检索命中率的影响。
2. 不同检索策略（Dense / BM25 / Hybrid / Hybrid + Rerank）对检索排序的影响。
3. Rerank 是否把正确结果从较低排名提前到更高排名。
4. 检索失败样本的主要类型与后续改进方向。

## 目录结构

- `scripts/`：实验脚本
- `configs/`：默认配置
- `outputs/`：原始输出
- `reports/`：Markdown 报告
- `figures/`：后续图表

## 推荐运行顺序

1. `00_inspect_6_3_resources.py`
   - 资源检查，确认已有知识库和 metadata 结构
2. `01_build_qa_retrieval_eval_set.py`
   - 构建 debug / formal 检索测试集
3. `02_build_question_answer_preview_kb.py`
   - 仅在需要时构建 `test2_qa_question_preview`
4. `03_eval_kb_organization_retrieval.py`
   - 比较不同知识库组织方式
5. `04_eval_retrieval_strategies.py`
   - 比较 Dense / BM25 / Hybrid / Hybrid + Rerank
6. `05_eval_rerank_rank_changes.py`
   - 分析 Rerank 对排名的影响
7. `06_analyze_retrieval_failures.py`
   - 汇总失败样本与失败类型
8. `07_generate_6_3_summary_report.py`
   - 汇总结果表和图表

## 脚本安全性说明

### 安全脚本，可直接运行

这些脚本不会修改业务代码，不会写入知识库，不会调用大模型，只会读取本地文件并在本目录生成输出：

- `00_inspect_6_3_resources.py`
- `01_build_qa_retrieval_eval_set.py`
- `03_eval_kb_organization_retrieval.py`
- `04_eval_retrieval_strategies.py`
- `05_eval_rerank_rank_changes.py`
- `06_analyze_retrieval_failures.py`
- `07_generate_6_3_summary_report.py`

说明：
- `03`、`04`、`05` 会读取现有向量库并可能加载本地 reranker 模型，耗时中等，但 **不会重建知识库**。
- 这些脚本默认优先使用 debug 集。

### 高成本 / 会改变状态脚本

- `02_build_question_answer_preview_kb.py`

风险说明：
- 会构建新的向量库知识库。
- 会向 `data/knowledge_base` 写入新的知识库目录。
- 默认启用 `--dry-run`，只生成预览样例，不真正写入知识库。
- 需要正式构建时，请显式使用 `--no-dry-run`，并确认知识库命名和输出路径。

## 运行环境

推荐在 `biyesheji` 环境下运行：

```powershell
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
```

## 示例命令

### 1. 资源检查

```powershell
python data/test/final_test/6-3/scripts/00_inspect_6_3_resources.py
```

### 2. 构建检索测试集

```powershell
python data/test/final_test/6-3/scripts/01_build_qa_retrieval_eval_set.py
```

### 3. Preview 知识库 dry-run

```powershell
python data/test/final_test/6-3/scripts/02_build_question_answer_preview_kb.py
```

### 4. 知识库组织方式对比（默认 debug）

```powershell
python data/test/final_test/6-3/scripts/03_eval_kb_organization_retrieval.py
```

### 5. 检索策略对比（默认 debug）

```powershell
python data/test/final_test/6-3/scripts/04_eval_retrieval_strategies.py
```

### 6. Rerank 排名变化分析

```powershell
python data/test/final_test/6-3/scripts/05_eval_rerank_rank_changes.py
```

### 7. 检索失败样本分析

```powershell
python data/test/final_test/6-3/scripts/06_analyze_retrieval_failures.py
```

### 8. 生成 6.3 汇总报告

```powershell
python data/test/final_test/6-3/scripts/07_generate_6_3_summary_report.py
```

## 注意事项

1. 默认知识库：
   - `test2`
   - `test2_qa_question_only`
   - `test2_qa_question_preview`（如不存在则跳过）
2. 当前仓库中还存在一个历史 preview 类知识库 `test2_qa_question`，资源检查脚本会单独报告其状态，但正式实验脚本默认不把它当作目标知识库，避免和论文中计划使用的 `test2_qa_question_preview` 混淆。
3. 如果某个知识库无法稳定解析 `question_id`，脚本会在报告中明确标注，并给出修复建议。
4. 本目录所有输出都只写到 `data/test/final_test/6-3`，不会覆盖已有实验数据。
