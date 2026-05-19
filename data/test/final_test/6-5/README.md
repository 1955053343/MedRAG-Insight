# 6.5 图谱增强前后检索效果对比实验

本目录用于第 6.5 节“图谱增强对检索效果的影响”实验脚本与输出结果管理。

## 1. 实验目标

- 比较 `hybrid` 与 `hybrid_graph` 两种检索模式在 6-4 困难测试集上的效果差异；
- 回归项目主链路确认图谱增强是否真正参与排序，而不是只返回附加上下文；
- 统计图谱增强带来的 `Hit@K / MRR / Latency / Recovery / Degradation` 变化；
- 收集图谱成功修正、无明显变化、退化三类案例。

## 2. 测试集说明

- 正式集：`data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl`
- Debug 集：`data/test/final_test/6-4/outputs/reflection_eval_set_debug_20.jsonl`
- 本节使用的是 **6-4 完整困难集 200 条**，即：
  - `historical_hard 80`
  - `hard_rewrite 120`

## 3. 实验组

- `hybrid_base`
  - `retrieval_mode="hybrid"`
  - `enable_graph=False`
- `hybrid_graph`
  - `retrieval_mode="hybrid_graph"`
  - `enable_graph=True`

## 4. 为什么只比较 hybrid 与 hybrid_graph

- 6.5 只测试“图谱增强前后”差异；
- 固定基座为 `hybrid`，便于只观察图谱候选和 `graph_score` 带来的变化；
- 不混入 rerank、不混入自反思，避免解释口径混乱。

## 5. 固定关闭的能力

- `enable_rerank = False`
- `enable_reflection = False`
- `disable_mcp = True`
- `disable_tools = True`
- `disable_personalized = True`
- `disable_web_search = True`

## 6. 图数据库映射

源码中已固定：

- `test2_qa_question_only -> test2-qa-question-only-stage2`

6.5 脚本不会自动重建图谱；若 `hybrid_graph` 图谱不可用，只会显式记录退化为 `hybrid`。

## 7. QA 回填兼容说明

`test2_qa_question_only` 当前缺少标准 `qa/answers.pkl` 时，6.5 脚本会像 6-4 一样，使用：

- `data/test/qa_structure_test/index/test2_qa_question_only.answers.pkl`

做只读兼容回填，以保证实验可运行，但不会修改业务代码和知识库。

## 8. 推荐运行顺序.\.venv\Scripts\python.exe

1. `python data/test/final_test/6-5/scripts/00_inspect_graph_eval_sources.py`
2. `python data/test/final_test/6-5/scripts/01_prepare_graph_eval_config.py`
3. `python data/test/final_test/6-5/scripts/02_run_graph_eval.py --formal --limit 10 --groups hybrid_base --dry-run`
4. `python data/test/final_test/6-5/scripts/02_run_graph_eval.py --formal --limit 200 --groups hybrid_base,hybrid_graph`
5. `python data/test/final_test/6-5/scripts/03_analyze_graph_metrics.py --latest`
6. `python data/test/final_test/6-5/scripts/04_export_graph_cases.py --latest`
7. `python data/test/final_test/6-5/scripts/05_generate_6_5_summary_report.py --latest`

## 9. 运行命令

```powershell
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
```

### 9.1 资源检查

```powershell
python data/test/final_test/6-5/scripts/00_inspect_graph_eval_sources.py
```

### 9.2 生成配置

```powershell
python data/test/final_test/6-5/scripts/01_prepare_graph_eval_config.py
```

### 9.3 只看运行计划，不执行

```powershell
python data/test/final_test/6-5/scripts/02_run_graph_eval.py --formal --limit 10 --groups hybrid_base --dry-run
```

### 9.4 先跑 10 条验证

```powershell
python data/test/final_test/6-5/scripts/02_run_graph_eval.py --formal --limit 10 --groups hybrid_base,hybrid_graph
```

### 9.5 分析最新结果

```powershell
python data/test/final_test/6-5/scripts/03_analyze_graph_metrics.py --latest
python data/test/final_test/6-5/scripts/04_export_graph_cases.py --latest
python data/test/final_test/6-5/scripts/05_generate_6_5_summary_report.py --latest
```

## 10. 可选参数

- `--limit N`
  - 例如：`--limit 10`
- `--sample-start INDEX`
  - 例如：`--sample-start 20`
- `--sample-ids id1,id2`
  - 只跑指定样本
- `--groups hybrid_base,hybrid_graph`
  - 指定实验组
- `--resume`
  - 复用同一 run_label 的最新输出目录
- `--dry-run`
  - 只打印计划

## 11. 输出文件说明

运行目录：

- `outputs/graph_eval/{run_time}_limit10/`
- `outputs/graph_eval/{run_time}_limit50/`
- `outputs/graph_eval/{run_time}_formal200/`

关键文件：

- `details.jsonl`
- `summary_by_group.csv`
- `summary_by_group.json`
- `trace_details.jsonl`
- `errors.jsonl`
- `run_config.json`
- `progress.log`

分析与汇总：

- `graph_metrics_summary.csv`
- `graph_recovery_degradation.csv`
- `graph_latency_summary.csv`
- `graph_trace_status_summary.csv`
- `graph_case_examples.jsonl`
- `reports/*.md`
- `figures/*.png`
