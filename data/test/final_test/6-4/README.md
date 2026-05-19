# 6.4 自反思检索优化实验

本目录用于毕业论文第六章 6.4“自反思检索优化实验”的测试集、批量评测脚本和汇总分析材料。

## 1. 实验目标

本节实验只研究**自反思检索优化**，不评价最终回答生成质量，不测试图谱增强、MCP、工具调用、个性化 RAG 或多模态能力。

6.4 的核心任务包括：

1. 在困难测试集上比较自反思开启前后检索效果；
2. 比较不同最大轮数（r2 / r3）对 Hit@K、MRR、恢复率、退化率和耗时的影响；
3. 收集逐轮 evaluator 评分、query rewrite 和 top-k 轨迹，用于论文案例分析。

## 2. 为什么使用困难测试集

6.3 已经表明，在正式改写测试集上，`test2_qa_question_only + dense` 的检索效果已经较强。  
如果继续使用一般样本，自反思提升空间会被压缩，难以体现其价值。

因此 6.4 采用专门构建的困难测试集：

- `historical_hard`
  - 来自 6.3 历史失败样本或边界样本；
  - 重点覆盖 “Top5 命中但 Top1 错误”“策略不一致”“完全失败” 等情况。

- `hard_rewrite`
  - 从正式样本中随机抽样后，人工/大模型辅助改写为更难检索的表达；
  - 保持医学语义不变，但提高表达变体强度。

当前完整 6.4 测试集为：

- `historical_hard = 80`
- `hard_rewrite = 120`
- `total = 200`

## 3. 测试集文件

- 完整 200 条正式集：
  - `data/test/final_test/6-4/outputs/reflection_hard_complete_200.jsonl`
- 规范化正式集：
  - `data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl`
- 规范化 debug_20：
  - `data/test/final_test/6-4/outputs/reflection_eval_set_debug_20.jsonl`

## 4. 实验组说明

正式实验组共四组：

1. `dense_reflect_r2`
   - Dense 检索
   - 开启自反思
   - 最大轮数 2

2. `dense_reflect_r3`
   - Dense 检索
   - 开启自反思
   - 最大轮数 3

3. `hybrid_rerank_reflect_r2`
   - Hybrid + Rerank 检索
   - 开启自反思
   - 最大轮数 2

4. `hybrid_rerank_reflect_r3`
   - Hybrid + Rerank 检索
   - 开启自反思
   - 最大轮数 3

仅 debug 模式可额外加入：

- `dense_reflect_r1`
- `hybrid_rerank_reflect_r1`

用于验证源码中 `max_round=1` 的真实行为。

## 5. 为什么不单独运行 base 和 r1

当前项目源码中，当 `max_round=1` 时，行为已确认是：

> 检索一次 → 评价一次 → 不改写 → 结束

因此正式实验不再单独运行：

- `dense_base`
- `hybrid_rerank_base`
- `dense_reflect_r1`
- `hybrid_rerank_reflect_r1`

而是采用以下原则：

- **Base Retrieval** = 同一实验组第 1 轮 `initial_result`
- **Reflection Final Result** = 源码实际选择的 `best_round/final_result`

这样可以避免重复运行额外实验组，同时保持和项目真实实现一致。

## 6. initial_result 如何作为 Base Retrieval

对每条样本：

- 第 1 轮检索结果保存为 `initial_result`
- 第 1 轮检索耗时保存为 `initial_retrieval_latency_sec`
- 第 1 轮命中指标保存为：
  - `initial_hit_at_1`
  - `initial_hit_at_3`
  - `initial_hit_at_5`
  - `initial_rr`

正式论文中 Dense Base / Hybrid + Rerank Base 的所有指标，都从对应反思实验组的 `initial_result` 提取，而不是单独再跑一遍基础检索。

## 7. Dense + Reflection 与 Hybrid + Rerank + Reflection 的区别

### Dense + Reflection

- 每一轮都固定使用 `retrieval_mode='dense'`
- 每一轮都关闭 rerank
- 每一轮都关闭 graph

### Hybrid + Rerank + Reflection

- 每一轮都固定使用 `retrieval_mode='hybrid'`
- 每一轮都启用 rerank
- 每一轮都关闭 graph

## 8. 每轮基础检索策略固定不变

自反思不是新的底层检索器，而是包裹在基础检索器外层的：

- 检索
- 评价
- 改写
- 再检索

因此在同一实验组内：

- Dense + Reflection：每轮都必须是 Dense
- Hybrid + Rerank + Reflection：每轮都必须是 Hybrid + Rerank

禁止出现：

- 第一轮 Dense，第二轮 Hybrid
- 第一轮不开 rerank，第二轮开 rerank
- 第一轮无图，第二轮切成图谱模式

虽然源码默认允许 `route_next_round` 切换模式，但 6.4 实验脚本会在每轮路由后重新锁定：

- `retrieval_mode`
- `enable_rerank`
- `enable_graph`

## 9. graph / MCP / tools / personalized 等模块必须关闭

6.4 只测试自反思检索优化。

实验脚本中已按以下方式关闭非必要模块：

- graph / GraphRAG：关闭
- MCP：不经过相关路由
- tools / Agent：不经过相关路由
- personalized RAG：不进入 personalized 链路
- web search：不触发
- 临时知识库：关闭
- 多模态：关闭

具体实现方式见：

- `scripts/00_inspect_reflection_eval_sources.py`

## 10. 当前脚本清单

### 测试集构建阶段

- `01_select_hard_cases_from_6_3.py`
  - 构建 `historical_hard`

- `02_sample_hard_rewrite_candidates.py`
  - 从 6.3 正式样本中抽样 `hard_rewrite` 原始候选

- `03_export_hard_rewrite_batches.py`
  - 导出高难改写批次 prompt

- `04_validate_hard_rewrite_results.py`
  - 校验改写结果

- `05_build_hard_rewrite_eval_set.py`
  - 生成正式 `hard_rewrite` 120 条子集

- `06_merge_6_4_complete_eval_set.py`
  - 合并为完整 200 条测试集

### 自反思实验阶段

- `00_inspect_reflection_eval_sources.py`
  - 检查源码入口、参数控制、graph 关闭方式

- `01_prepare_reflection_eval_config.py`
  - 生成统一实验配置和规范化 debug/formal 测试集

- `02_run_reflection_eval.py`
  - 运行自反思整体实验

- `03_analyze_reflection_metrics.py`
  - 生成 Base vs Reflection、Recovery / Degradation、评分变化等统计

- `04_export_reflection_cases.py`
  - 导出典型轨迹案例

- `05_generate_6_4_summary_report.py`
  - 汇总所有结果并生成总报告与图表

## 11. 推荐运行顺序

1. 检查源码与资源：

```powershell
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
python data/test/final_test/6-4/scripts/00_inspect_reflection_eval_sources.py
```

2. 生成统一配置：

```powershell
python data/test/final_test/6-4/scripts/01_prepare_reflection_eval_config.py
```

3. 先只检查运行计划，不执行实验：

```powershell
python data/test/final_test/6-4/scripts/02_run_reflection_eval.py --formal --limit 10 --groups dense_reflect_r2 --dry-run
```

4. 先跑 10 条验证脚本、trace、指标和耗时是否正常：

```powershell
python data/test/final_test/6-4/scripts/02_run_reflection_eval.py --formal --limit 10 --groups dense_reflect_r2
```

5. 如果 10 条结果正常，再跑 20 条或 50 条：

```powershell
python data/test/final_test/6-4/scripts/02_run_reflection_eval.py --formal --limit 50 --groups dense_reflect_r2,dense_reflect_r3
```

6. debug 模式验证 `r1 / r2 / r3`：

```powershell
python data/test/final_test/6-4/scripts/02_run_reflection_eval.py --debug --include-r1-debug
```

7. 确认所有实验组都正常后，再跑完整 200 条：

```powershell
python data/test/final_test/6-4/scripts/02_run_reflection_eval.py --formal --resume
```

8. 生成指标汇总：

```powershell
python data/test/final_test/6-4/scripts/03_analyze_reflection_metrics.py --latest
```

9. 导出典型案例：

```powershell
python data/test/final_test/6-4/scripts/04_export_reflection_cases.py --latest
```

10. 生成 6.4 总报告：

```powershell
python data/test/final_test/6-4/scripts/05_generate_6_4_summary_report.py --latest
```

## 12. 断点续跑

如果某次 6.4 自反思实验中途中断，可用：

```powershell
python data/test/final_test/6-4/scripts/02_run_reflection_eval.py --formal --resume
```

脚本会尝试复用最近一次同类输出目录，并跳过已经完成的 `(group_name, sample_id)` 组合。

## 13. small-scale 验证与正式结论的区别

- `--limit 10`
- `--limit 20`
- `--limit 50`

这类运行结果只用于：

- 检查 trace 是否完整
- 检查耗时拆分是否合理
- 检查评分和 rewrite 是否正常

不能直接作为论文正式结论。  
论文正式结果应基于完整困难测试集。

## 14. 结果文件说明

### 运行目录

每次运行结果保存在：

- `data/test/final_test/6-4/outputs/reflection_eval/{run_time}_limit10/`
- `data/test/final_test/6-4/outputs/reflection_eval/{run_time}_limit50/`
- `data/test/final_test/6-4/outputs/reflection_eval/{run_time}_formal200/`

### 关键文件

- `details.jsonl`
  - 每条样本的 initial / final 指标与总耗时

- `trace_details.jsonl`
  - 每轮检索、评分、改写和 stop_reason

- `initial_base_results.jsonl`
  - 第 1 轮 base 结果

- `summary_by_group.csv/json`
  - 运行阶段的快速汇总

- `reflection_metrics_summary.csv`
  - Base vs Reflection 正式汇总

- `reflection_recovery_degradation.csv`
  - 恢复率 / 退化率

- `reflection_rounds_summary.csv`
  - 平均轮数、rewrite rate

- `reflection_latency_breakdown.csv`
  - 耗时拆分

- `reflection_round_score_summary.csv`
  - 每轮评分均值 / 中位数

- `reflection_score_change_summary.csv`
  - 评分变化和 improved / unchanged / decreased 比例

- `reflection_case_examples.jsonl`
  - 典型案例

- `reports/6_4_summary_report_*.md`
  - 最终汇总报告

## 15. 备注

- 当前脚本回归源码实现，明确遵循：
  - `max_round=1`：检索一次 → 评价一次 → 不改写 → 结束
- 6.4 批量实验脚本不会修改业务代码，也不会修改知识库或向量库。
- 如果后续切换到 `test2` 这类非 QA-separated baseline，需额外使用 6.3 生成的 `source,row -> question_id` 映射恢复命中标签。
