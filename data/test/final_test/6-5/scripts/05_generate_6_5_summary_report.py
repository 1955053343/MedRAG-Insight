# -*- coding: utf-8 -*-
"""
本脚本用于汇总 6.5“图谱增强前后检索效果对比实验”结果，生成后续写论文用的表格、图表和 Markdown 汇总报告。
输入文件：
- summary_by_group.csv
- graph_metrics_summary.csv
- graph_recovery_degradation.csv
- graph_latency_summary.csv
- graph_trace_status_summary.csv
- graph_case_examples.jsonl
输出文件：
- reports/6_5_summary_report_{run}.md
- outputs/6_5_summary_tables/*.csv
- figures/*.png
是否调用大模型：不会。
是否会修改知识库 / 向量库 / Neo4j：不会。
"""

from __future__ import annotations

import argparse
import csv
import shutil
from pathlib import Path
from typing import Any, Dict, List

from common_graph import resolve_latest_graph_run, save_text


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate 6.5 summary report and figures.")
    parser.add_argument("--run-dir", default="", help="Explicit graph_eval output dir.")
    parser.add_argument("--latest", action="store_true", help="Use latest run dir.")
    return parser.parse_args()


def read_csv(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def maybe_make_bar_chart(rows: List[Dict[str, Any]], x_key: str, y_keys: List[str], title: str, output_path: Path) -> bool:
    try:
        import matplotlib.pyplot as plt
    except Exception:
        return False
    if not rows:
        return False
    labels = [str(row[x_key]) for row in rows]
    x = list(range(len(labels)))
    width = 0.8 / max(1, len(y_keys))
    plt.figure(figsize=(10, 5))
    for idx, y_key in enumerate(y_keys):
        values = [float(row.get(y_key, 0.0)) for row in rows]
        offset = [item + idx * width for item in x]
        plt.bar(offset, values, width=width, label=y_key)
    plt.xticks([item + width * (len(y_keys) - 1) / 2 for item in x], labels, rotation=20)
    plt.title(title)
    plt.legend()
    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=160)
    plt.close()
    return True


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_graph_run(args.run_dir if not args.latest else None)
    metrics_csv = run_dir / "graph_metrics_summary.csv"
    recovery_csv = run_dir / "graph_recovery_degradation.csv"
    latency_csv = run_dir / "graph_latency_summary.csv"
    trace_csv = run_dir / "graph_trace_status_summary.csv"
    summary_csv = run_dir / "summary_by_group.csv"
    case_jsonl = run_dir / "graph_case_examples.jsonl"

    metrics_rows = read_csv(metrics_csv)
    recovery_rows = read_csv(recovery_csv)
    latency_rows = read_csv(latency_csv)
    trace_rows = read_csv(trace_csv)
    summary_rows = read_csv(summary_csv)

    tables_dir = run_dir.parent.parent / "outputs" / "6_5_summary_tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    for src in (summary_csv, metrics_csv, recovery_csv, latency_csv, trace_csv):
        if src.exists():
            shutil.copy2(src, tables_dir / src.name)

    figures_dir = run_dir.parent.parent / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    overall_metrics = [row for row in metrics_rows if row.get("subset") == "overall"]
    graph_hit_fig = figures_dir / "graph_hit_mrr_compare.png"
    graph_latency_fig = figures_dir / "graph_latency_compare.png"
    graph_recovery_fig = figures_dir / "graph_recovery_degradation.png"
    graph_trace_fig = figures_dir / "graph_trace_status.png"

    maybe_make_bar_chart(overall_metrics, "group_name", ["hit_at_1", "hit_at_3", "mrr"], "Graph vs Base Retrieval Metrics", graph_hit_fig)
    maybe_make_bar_chart(overall_metrics, "group_name", ["avg_latency_sec", "p95_latency_sec"], "Graph vs Base Latency", graph_latency_fig)
    maybe_make_bar_chart(recovery_rows, "subset", ["recovery_rate", "degradation_rate"], "Graph Recovery vs Degradation", graph_recovery_fig)
    maybe_make_bar_chart(trace_rows, "subset", ["graph_applied_rate", "graph_degraded_rate"], "Graph Applied vs Degraded", graph_trace_fig)

    report_lines = [
        "# 6.5 图谱增强汇总报告",
        "",
        "## 1. 实验目的",
        "",
        "- 比较 `hybrid` 与 `hybrid_graph` 在 6-4 完整困难集 200 条上的检索效果差异。",
        "- 重点观察图谱增强是否真正参与排序、是否带来 recovery，以及是否频繁退化回 `hybrid`。",
        "",
        "## 2. 测试集说明",
        "",
        "- 测试集使用 `data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl`。",
        "- 该集合由 `historical_hard 80 + hard_rewrite 120` 组成，属于困难样本集，不是普通总体测试集。",
        "",
        "## 3. 实验组说明",
        "",
        "- `hybrid_base`: `retrieval_mode=\"hybrid\"`, `enable_graph=False`",
        "- `hybrid_graph`: `retrieval_mode=\"hybrid_graph\"`, `enable_graph=True`",
        "- 固定关闭：rerank / reflection / MCP / tools / personalized / web search",
        "",
        "## 4. 图数据库映射说明",
        "",
        "- 源码中 `test2_qa_question_only -> test2-qa-question-only-stage2`。",
        "- 若 `hybrid_graph` 发生自动退化，本轮结果不能直接等价于“图谱增强已生效”。",
        "",
        "## 5. 主要结果文件",
        "",
        f"- summary_by_group.csv: `{summary_csv}`",
        f"- graph_metrics_summary.csv: `{metrics_csv}`",
        f"- graph_recovery_degradation.csv: `{recovery_csv}`",
        f"- graph_trace_status_summary.csv: `{trace_csv}`",
        f"- graph_case_examples.jsonl: `{case_jsonl}`",
        "",
        "## 6. 初步结论提示",
        "",
        "- 若 `graph_applied_rate` 低而 `graph_degraded_rate` 高，应优先解释“图谱接入可用性不足”，而不是直接解释为图谱无效。",
        "- 若 `recovery_rate` 高于 `degradation_rate`，则图谱增强对困难样本具有净正向作用。",
        "- 若 `graph_context` 存在但 `Hit@1/MRR` 无提升，说明图谱信息可能已注入，但未形成更优候选排序。",
        "",
        "## 7. 需要人工确认的问题",
        "",
        "- 当前报告不直接连 Neo4j 校验数据量；仍需人工只读确认 `test2-qa-question-only-stage2` 当前存在且有完整图数据。",
        "",
    ]
    report_path = run_dir.parent.parent / "reports" / f"6_5_summary_report_{run_dir.name}.md"
    save_text(report_path, "\n".join(report_lines))
    print(f"[DONE] 已输出 6.5 汇总报告：{report_path}")


if __name__ == "__main__":
    main()
