# 6.6 不同增强模块对回答质量的影响

## 实验目标

本节实验不再继续只看 `Hit@K / MRR` 这类纯检索指标，而是直接比较不同增强模块对**最终回答质量**的影响。  
比较对象包括：

- `basic_rag`
- `rag_rerank`
- `rag_graph`
- `rag_reflection`
- `full_rag`（可选）

## 为什么评价回答质量

前面章节已经完成：

- 6.3 医疗 QA 检索效果实验
- 6.4 自反思困难集与检索优化实验
- 6.5 图谱增强前后检索效果对比

这些实验已经证明：某些增强模块即使没有明显改善 `Hit@K / MRR`，也可能仍然影响最终回答质量。  
因此本节改用以下口径：

- 在相同知识库、相同测试集、相同 LLM、相同 Prompt 条件下
- 比较不同增强模块生成的**最终回答**
- 用自动指标与可选 LLM Judge 共同评价

## 测试集来源

优先使用 6-4 已构建完成的困难测试集：

- `data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl`

该测试集由两部分组成：

- `historical_hard`
- `hard_rewrite`

它不是普通随机集，而是复杂检索场景下更适合观察回答质量差异的困难集。

## 默认设置

- 知识库：`test2_qa_question_only`
- LLM：读取当前项目默认 LLM
- Embedding：读取当前项目默认 Embedding
- Prompt：`rag/default`
- `top_k = 5`
- `temperature = 0.2`
- `max_tokens = 1024`
- `reflection_max_round = 2`

## 实验组说明

### `basic_rag`

- `retrieval_mode = hybrid`
- `rerank = false`
- `graph = false`
- `reflection = false`

### `rag_rerank`

- `retrieval_mode = hybrid`
- `rerank = true`
- `graph = false`
- `reflection = false`

### `rag_graph`

- `retrieval_mode = hybrid_graph`
- `rerank = false`
- `graph = true`
- `reflection = false`

### `rag_reflection`

- `retrieval_mode = hybrid`
- `rerank = false`
- `graph = false`
- `reflection = true`
- `max_round = 2`

### `full_rag`（可选）

- `retrieval_mode = hybrid_graph`
- `rerank = true`
- `graph = true`
- `reflection = true`
- `max_round = 2`

## 为什么 `rag_reflection` 关闭 Rerank 和 Graph

本节希望单独观察“自反思”这一增强模块对回答质量的影响，因此：

- `rag_reflection` 中固定关闭 `rerank`
- 固定关闭 `graph`

避免将图谱和重排的影响混入自反思实验结果。

## 如何保证关闭 MCP / tools / personalized / web search

本节脚本**不走 agent 路由**，也不走 personalized RAG 路由。  
统一直接调用：

- `chatchat/server/chat/kb_chat.py::kb_chat`

并固定：

- `mode = local_kb`

因此：

- 不启用 MCP
- 不启用 tools
- 不启用 personalized
- 不启用 web search

## 推荐运行顺序

1. 检查资源

```powershell
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
python data/test/final_test/6-6/scripts/00_inspect_answer_quality_sources.py
```

如果当前 `python` 解释器不是项目内 `.venv`，可改用：

```powershell
.\.venv\Scripts\python.exe data/test/final_test/6-6/scripts/00_inspect_answer_quality_sources.py
```

2. 生成配置

```powershell
python data/test/final_test/6-6/scripts/01_prepare_answer_quality_config.py
```

3. 先 dry-run

```powershell
python data/test/final_test/6-6/scripts/02_run_answer_quality_eval.py --formal --limit 10 --groups basic_rag,rag_reflection --dry-run
```

4. 先跑 10 条验证

```powershell
python data/test/final_test/6-6/scripts/02_run_answer_quality_eval.py --formal --limit 10 --groups basic_rag,rag_rerank,rag_graph,rag_reflection
```

5. 检查 10 条后再跑 50 条

```powershell
python data/test/final_test/6-6/scripts/02_run_answer_quality_eval.py --formal --limit 50 --groups basic_rag,rag_rerank,rag_graph,rag_reflection --resume
```

6. 正式跑 200 条

```powershell
python data/test/final_test/6-6/scripts/02_run_answer_quality_eval.py --formal --groups basic_rag,rag_rerank,rag_graph,rag_reflection --resume
```

7. 可选运行 Full RAG

```powershell
python data/test/final_test/6-6/scripts/02_run_answer_quality_eval.py --formal --limit 50 --groups full_rag --include-full --resume
```

8. 计算自动指标

```powershell
python data/test/final_test/6-6/scripts/03_evaluate_answer_quality_metrics.py --latest
```

9. 运行 LLM Judge 抽样评价

```powershell
python data/test/final_test/6-6/scripts/04_llm_judge_answer_quality.py --latest --sample-size 50
```

10. 导出案例

```powershell
python data/test/final_test/6-6/scripts/05_export_answer_quality_cases.py --latest
```

11. 生成汇总报告

```powershell
python data/test/final_test/6-6/scripts/06_generate_6_5_1_summary_report.py --latest
```

## 如何先跑 10 条

最推荐的第一条验证命令：

```powershell
python data/test/final_test/6-6/scripts/02_run_answer_quality_eval.py --formal --limit 10 --groups basic_rag,rag_rerank,rag_graph,rag_reflection
```

## 输出文件说明

### 运行输出

- `outputs/answer_quality/{run_time}/details.jsonl`
- `outputs/answer_quality/{run_time}/answers.csv`
- `outputs/answer_quality/{run_time}/raw_responses.jsonl`
- `outputs/answer_quality/{run_time}/errors.jsonl`
- `outputs/answer_quality/{run_time}/run_config.json`
- `outputs/answer_quality/{run_time}/progress.log`

### 自动指标

- `outputs/answer_quality/{run_time}/answer_quality_metrics_details.csv`
- `outputs/answer_quality/{run_time}/answer_quality_summary_by_group.csv`

### LLM Judge

- `outputs/answer_quality/{run_time}/llm_judge_details.jsonl`
- `outputs/answer_quality/{run_time}/llm_judge_summary_by_group.csv`
- `outputs/answer_quality/{run_time}/llm_judge_requests.jsonl`（模型不可用时）

### 案例导出

- `outputs/answer_quality/{run_time}/answer_quality_case_examples.jsonl`

### 汇总表和图

- `outputs/6_5_1_summary_tables/*.csv`
- `figures/answer_quality_similarity_rouge_f1.png`
- `figures/answer_quality_llm_judge.png`
- `figures/answer_quality_latency.png`
