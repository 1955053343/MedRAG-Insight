# 6.7 固定轮数自反思实验

本节用于比较 **固定执行 3 轮自反思** 时，第 1/2/3 轮各自的检索效果、回答质量和耗时变化。  
每条样本只运行一次 `reflect_r3`，但脚本会为 **第 1 轮、第 2 轮、第 3 轮分别生成答案并记录完整数据**。

注意：这不是原始主链路中的“达到阈值就提前停止”逻辑。  
在本节实验里，即使某一轮 `overall_score >= 0.75`，脚本也不会提前停止，而是会继续跑满 3 轮；同时保留 `would_stop_round` 字段，用于对比“按原逻辑本应停止于哪一轮”。

## 设计说明

- 初始固定：
  - `retrieval_mode="hybrid"`
  - `enable_graph=False`
  - `enable_rerank=False`
  - `enable_reflection_rag=True`
- 后续轮次中：
  - `retrieval_mode` 与 `enable_graph` 允许按源码真实逻辑动态变化
  - `enable_rerank` 始终固定关闭

## 目录结构

- `scripts/`
- `configs/`
- `outputs/`
- `reports/`
- `figures/`
- `prompts/`

## 推荐运行顺序

1. 资源检查

```powershell
python data/test/final_test/6-7/scripts/00_inspect_reflection_round_sources.py
```

2. 生成配置

```powershell
python data/test/final_test/6-7/scripts/01_prepare_reflection_round_config.py
```

3. 先做 1 条 dry-run

```powershell
python data/test/final_test/6-7/scripts/02_run_reflection_round_eval.py --limit 1 --dry-run
```

4. 跑 1 条冒烟

```powershell
python data/test/final_test/6-7/scripts/02_run_reflection_round_eval.py --limit 1
```

5. 跑 20 条验证

```powershell
python data/test/final_test/6-7/scripts/02_run_reflection_round_eval.py --limit 20 --resume
```

6. 检索分析

```powershell
python data/test/final_test/6-7/scripts/03_analyze_reflection_round_metrics.py --latest
```

7. 回答质量自动指标

```powershell
python data/test/final_test/6-7/scripts/04_evaluate_reflection_round_answer_quality.py --latest
```

8. 导出 Judge Prompt

```powershell
python data/test/final_test/6-7/scripts/05_llm_judge_reflection_round.py --latest --mode export --bundle-parts 3
```

9. 网页端 Judge 结果导入

```powershell
python data/test/final_test/6-7/scripts/05_llm_judge_reflection_round.py --latest --mode import
```

10. 导出案例

```powershell
python data/test/final_test/6-7/scripts/06_export_reflection_round_cases.py --latest
```

11. 生成总报告

```powershell
python data/test/final_test/6-7/scripts/07_generate_6_7_summary_report.py --latest
```

## 样本数说明

- `--limit 1`：1 条冒烟
- `--limit 20`：20 条验证
- 不指定 `--limit` 时，默认使用配置中的 `default_sample_count=20`

## 输出说明

主实验输出目录：

- `data/test/final_test/6-7/outputs/reflection_round/{run_time}/`

核心文件：

- `details.jsonl`
- `trace_details.jsonl`
- `answers.csv`
- `raw_responses.jsonl`
- `errors.jsonl`
- `summary_by_group.csv`
- `summary_by_group.json`
- `summary_by_round.csv`
- `summary_by_round.json`

其中：
- `details.jsonl`：每条样本的总结果，包含最佳轮、最后一轮和 `would_stop_round`
- `trace_details.jsonl`：每条样本的第 1/2/3 轮详细记录，包含每轮答案
- `answers.csv`：按轮导出的答案表

后续分析文件：

- `reflection_round_metrics_summary.csv`
- `answer_quality_summary_by_group.csv`
- `llm_judge_summary_by_group.csv`
- `reflection_round_case_examples.jsonl`

## 运行环境

默认运行环境：

```powershell
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
```

如果当前 `python` 缺少 `langchain` 相关依赖，请改用项目虚拟环境：

```powershell
.\.venv\Scripts\python.exe data/test/final_test/6-7/scripts/02_run_reflection_round_eval.py --limit 1 --dry-run
```
