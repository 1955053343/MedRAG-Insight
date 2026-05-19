# -*- coding: utf-8 -*-
"""
本脚本用于汇总 6.5“图谱增强前后检索效果对比实验”的正式指标，并分析 recovery / degradation。
输入文件：
- outputs/graph_eval/{run}/details.jsonl
- outputs/graph_eval/{run}/summary_by_group.json
输出文件：
- graph_metrics_summary.csv
- graph_recovery_degradation.csv
- graph_latency_summary.csv
- graph_trace_status_summary.csv
- reports/graph_metrics_report_{run}.md
是否调用大模型：不会。
是否会修改知识库 / 向量库 / Neo4j：不会。
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

from common_graph import (
    load_jsonl,
    markdown_table,
    percentile,
    resolve_latest_graph_run,
    save_csv,
    save_text,
    safe_float,
    safe_int,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze 6.5 graph retrieval metrics.")
    parser.add_argument("--run-dir", default="", help="Explicit graph_eval output dir.")
    parser.add_argument("--latest", action="store_true", help="Use latest run dir.")
    return parser.parse_args()


def build_group_subset_index(rows: Sequence[Dict[str, Any]]) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    grouped: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for row in rows:
        group = str(row.get("group_name") or "")
        subset = str(row.get("subset") or "")
        grouped.setdefault((group, subset), []).append(row)
        grouped.setdefault((group, "overall"), []).append(row)
    return grouped


def metric_summary(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    hit1 = [safe_float(x.get("hit_at_1")) for x in rows]
    hit3 = [safe_float(x.get("hit_at_3")) for x in rows]
    hit5 = [safe_float(x.get("hit_at_5")) for x in rows]
    rr = [safe_float(x.get("rr")) for x in rows]
    latency = [safe_float(x.get("latency_sec")) for x in rows if safe_float(x.get("latency_sec")) > 0]
    return {
        "sample_count": len(rows),
        "hit_at_1": round(sum(hit1) / max(1, len(hit1)), 6),
        "hit_at_3": round(sum(hit3) / max(1, len(hit3)), 6),
        "hit_at_5": round(sum(hit5) / max(1, len(hit5)), 6),
        "mrr": round(sum(rr) / max(1, len(rr)), 6),
        "avg_latency_sec": round(sum(latency) / max(1, len(latency)), 6),
        "p95_latency_sec": round(percentile(latency, 0.95), 6),
        "graph_applied_rate": round(sum(1 for x in rows if x.get("graph_applied")) / max(1, len(rows)), 6),
        "graph_degrade_rate": round(sum(1 for x in rows if x.get("graph_degraded_to_hybrid")) / max(1, len(rows)), 6),
    }


def pair_rows(rows: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Dict[str, Any]]]:
    paired: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for row in rows:
        sample_id = str(row.get("sample_id") or "")
        if not sample_id:
            continue
        paired.setdefault(sample_id, {})[str(row.get("group_name") or "")] = row
    return paired


def recovery_degradation(rows: Sequence[Dict[str, Any]], subset_name: str) -> Dict[str, Any]:
    filtered = [row for row in rows if subset_name == "overall" or str(row.get("subset") or "") == subset_name]
    paired = pair_rows(filtered)
    initial_failed = 0
    initial_correct = 0
    recovered = 0
    degraded = 0
    for _, item in paired.items():
        base = item.get("hybrid_base")
        graph = item.get("hybrid_graph")
        if not base or not graph:
            continue
        base_hit = safe_int(base.get("hit_at_1"))
        graph_hit = safe_int(graph.get("hit_at_1"))
        if base_hit == 0:
            initial_failed += 1
            if graph_hit == 1:
                recovered += 1
        if base_hit == 1:
            initial_correct += 1
            if graph_hit == 0:
                degraded += 1
    return {
        "subset": subset_name,
        "initial_failed": initial_failed,
        "initial_correct": initial_correct,
        "recovered": recovered,
        "degraded": degraded,
        "recovery_rate": round(recovered / max(1, initial_failed), 6),
        "degradation_rate": round(degraded / max(1, initial_correct), 6),
    }


def trace_status(rows: Sequence[Dict[str, Any]], subset_name: str) -> Dict[str, Any]:
    filtered = [row for row in rows if subset_name == "overall" or str(row.get("subset") or "") == subset_name]
    graph_rows = [row for row in filtered if str(row.get("group_name") or "") == "hybrid_graph"]
    return {
        "subset": subset_name,
        "sample_count": len(graph_rows),
        "graph_applied_count": sum(1 for x in graph_rows if x.get("graph_applied")),
        "graph_applied_rate": round(sum(1 for x in graph_rows if x.get("graph_applied")) / max(1, len(graph_rows)), 6),
        "graph_degraded_count": sum(1 for x in graph_rows if x.get("graph_degraded_to_hybrid")),
        "graph_degraded_rate": round(sum(1 for x in graph_rows if x.get("graph_degraded_to_hybrid")) / max(1, len(graph_rows)), 6),
        "graph_context_available_count": sum(1 for x in graph_rows if x.get("graph_context_available")),
        "graph_context_available_rate": round(sum(1 for x in graph_rows if x.get("graph_context_available")) / max(1, len(graph_rows)), 6),
    }


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_graph_run(args.run_dir if not args.latest else None)
    details = load_jsonl(run_dir / "details.jsonl")
    grouped = build_group_subset_index(details)
    metric_rows: List[Dict[str, Any]] = []
    latency_rows: List[Dict[str, Any]] = []
    for group_name in ("hybrid_base", "hybrid_graph"):
        for subset in ("historical_hard", "hard_rewrite", "overall"):
            rows = grouped.get((group_name, subset), [])
            summary = {"group_name": group_name, "subset": subset, **metric_summary(rows)}
            metric_rows.append(summary)
            latency_rows.append(
                {
                    "group_name": group_name,
                    "subset": subset,
                    "sample_count": summary["sample_count"],
                    "avg_latency_sec": summary["avg_latency_sec"],
                    "p95_latency_sec": summary["p95_latency_sec"],
                }
            )

    recovery_rows = [recovery_degradation(details, subset) for subset in ("historical_hard", "hard_rewrite", "overall")]
    trace_rows = [trace_status(details, subset) for subset in ("historical_hard", "hard_rewrite", "overall")]

    metrics_csv = run_dir / "graph_metrics_summary.csv"
    recovery_csv = run_dir / "graph_recovery_degradation.csv"
    latency_csv = run_dir / "graph_latency_summary.csv"
    trace_csv = run_dir / "graph_trace_status_summary.csv"
    save_csv(metrics_csv, metric_rows, fieldnames=list(metric_rows[0].keys()))
    save_csv(recovery_csv, recovery_rows, fieldnames=list(recovery_rows[0].keys()))
    save_csv(latency_csv, latency_rows, fieldnames=list(latency_rows[0].keys()))
    save_csv(trace_csv, trace_rows, fieldnames=list(trace_rows[0].keys()))

    report_lines = [
        "# 6.5 图谱增强指标分析报告",
        "",
        f"- 运行目录：`{run_dir}`",
        "- 本报告只汇总结果，不直接写成论文正文。",
        "",
        "## 1. 整体指标",
        "",
        markdown_table(
            ["组别", "子集", "样本数", "Hit@1", "Hit@3", "Hit@5", "MRR", "Avg Latency", "P95 Latency", "Graph Applied Rate", "Graph Degrade Rate"],
            [
                [
                    row["group_name"],
                    row["subset"],
                    row["sample_count"],
                    row["hit_at_1"],
                    row["hit_at_3"],
                    row["hit_at_5"],
                    row["mrr"],
                    row["avg_latency_sec"],
                    row["p95_latency_sec"],
                    row["graph_applied_rate"],
                    row["graph_degrade_rate"],
                ]
                for row in metric_rows
            ],
        ),
        "",
        "## 2. Recovery / Degradation",
        "",
        markdown_table(
            ["子集", "初始失败", "初始正确", "Recovered", "Degraded", "Recovery Rate", "Degradation Rate"],
            [
                [
                    row["subset"],
                    row["initial_failed"],
                    row["initial_correct"],
                    row["recovered"],
                    row["degraded"],
                    row["recovery_rate"],
                    row["degradation_rate"],
                ]
                for row in recovery_rows
            ],
        ),
        "",
        "## 3. 图谱状态",
        "",
        markdown_table(
            ["子集", "样本数", "Graph Applied", "Applied Rate", "Degraded", "Degrade Rate", "Graph Context Available", "Context Rate"],
            [
                [
                    row["subset"],
                    row["sample_count"],
                    row["graph_applied_count"],
                    row["graph_applied_rate"],
                    row["graph_degraded_count"],
                    row["graph_degraded_rate"],
                    row["graph_context_available_count"],
                    row["graph_context_available_rate"],
                ]
                for row in trace_rows
            ],
        ),
        "",
        "## 4. 初步观察",
        "",
        "- 若 `graph_applied_rate` 很低、`graph_degrade_rate` 很高，说明当前结果更接近 `hybrid` 回退，不宜直接当作图谱有效结论。",
        "- 若 `graph_context` 存在但 `Hit@1/MRR` 未提升，可能表示图谱信息已接入，但未形成更优排序增益。",
        "- 若 `recovery_rate > degradation_rate`，可认为图谱增强在困难样本上有净正向作用；反之则需要谨慎解释。",
        "",
        "## 5. 需要人工确认",
        "",
        "- 当前脚本不直接连接 Neo4j 做存在性写入检查，因此仍需人工确认 `test2-qa-question-only-stage2` 在 Neo4j 中确有完整数据。",
        "",
    ]
    report_path = run_dir.parent.parent / "reports" / f"graph_metrics_report_{run_dir.name}.md"
    save_text(report_path, "\n".join(report_lines))
    print(f"[DONE] 已输出图谱增强指标分析：{report_path}")


if __name__ == "__main__":
    main()
