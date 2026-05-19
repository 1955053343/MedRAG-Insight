# -*- coding: utf-8 -*-
"""
脚本用途：
按 round1/round2/round3 分析 6.7 单组固定三轮自反思实验的检索指标、评分变化、停止行为和耗时变化。
输入文件：
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/details.jsonl
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/trace_details.jsonl
输出文件：
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/reflection_round_metrics_summary.csv
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/reflection_round_score_summary.csv
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/reflection_round_latency_summary.csv
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/reflection_round_stop_behavior_summary.csv
- data/test/final_test/6-7/reports/reflection_round_metrics_report_{run_time}.md
是否调用大语言模型：
- 不调用
是否调用图谱：
- 不直接调用；仅统计已有 trace 中的图谱字段
是否高成本：
- 否
是否会改变系统状态：
- 不会；仅在 6-7 目录下写分析结果
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict, List

from common_reflection_round import (
    EXP_ROOT,
    actual_score_range,
    load_eval_rows,
    markdown_table,
    mean_or_zero,
    percentile,
    resolve_latest_reflection_round_run,
    save_csv,
    save_text,
    safe_float,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="分析 6.7 固定三轮检索指标与停止行为")
    parser.add_argument("--run-dir", type=str, default="", help="指定 reflection_round 输出目录")
    parser.add_argument("--latest", action="store_true", help="使用最新输出目录")
    return parser.parse_args()


def summarize_round(trace_rows: List[Dict[str, Any]], round_index: int) -> Dict[str, Any]:
    rows = [row for row in trace_rows if int(row.get("round_index") or 0) == round_index]
    latencies = [safe_float(row.get("round_total_latency_sec")) for row in rows if not row.get("error")]
    return {
        "round_index": round_index,
        "sample_count": len(rows),
        "accepted_rate": round(sum(1 for r in rows if r.get("accepted_by_threshold")) / max(len(rows), 1), 6),
        "graph_enabled_rate": round(sum(1 for r in rows if r.get("enable_graph")) / max(len(rows), 1), 6),
        "graph_context_available_rate": round(sum(1 for r in rows if r.get("graph_context")) / max(len(rows), 1), 6),
        "hit_at_1_mean": round(mean_or_zero([safe_float(r.get("hit_at_1")) for r in rows]), 6),
        "hit_at_3_mean": round(mean_or_zero([safe_float(r.get("hit_at_3")) for r in rows]), 6),
        "hit_at_5_mean": round(mean_or_zero([safe_float(r.get("hit_at_5")) for r in rows]), 6),
        "mrr_mean": round(mean_or_zero([safe_float(r.get("rr")) for r in rows]), 6),
        "eval_score_mean": round(mean_or_zero([safe_float(r.get("eval_score")) for r in rows]), 6),
        "latency_mean_sec": round(mean_or_zero(latencies), 6),
        "latency_p95_sec": round(percentile(latencies, 0.95), 6),
    }


def summarize_stop_behavior(details: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [
        {
            "metric": "would_stop_round_mean",
            "value": round(mean_or_zero([safe_float(r.get("would_stop_round")) for r in details if r.get("would_stop_round")]), 6),
        },
        {
            "metric": "continued_after_threshold_rate",
            "value": round(sum(1 for r in details if safe_float(r.get("would_stop_round")) > 0 and safe_float(r.get("would_stop_round")) < 3) / max(len(details), 1), 6),
        },
        {
            "metric": "last_vs_best_degradation_rate",
            "value": round(sum(1 for r in details if safe_float(r.get("last_round_score")) < safe_float(r.get("best_score"))) / max(len(details), 1), 6),
        },
    ]


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_reflection_round_run(args.run_dir if args.run_dir else None)
    details = load_eval_rows(run_dir / "details.jsonl")
    traces = load_eval_rows(run_dir / "trace_details.jsonl")

    round_rows = [summarize_round(traces, idx) for idx in (1, 2, 3)]
    score_rows = [
        {
            "round_index": row["round_index"],
            "eval_score_mean": row["eval_score_mean"],
            "accepted_rate": row["accepted_rate"],
            "graph_enabled_rate": row["graph_enabled_rate"],
            "graph_context_available_rate": row["graph_context_available_rate"],
        }
        for row in round_rows
    ]
    latency_rows = [
        {
            "round_index": row["round_index"],
            "latency_mean_sec": row["latency_mean_sec"],
            "latency_p95_sec": row["latency_p95_sec"],
        }
        for row in round_rows
    ]
    stop_rows = summarize_stop_behavior(details)

    metrics_csv = run_dir / "reflection_round_metrics_summary.csv"
    score_csv = run_dir / "reflection_round_score_summary.csv"
    latency_csv = run_dir / "reflection_round_latency_summary.csv"
    stop_csv = run_dir / "reflection_round_stop_behavior_summary.csv"
    report_md = EXP_ROOT / "reports" / f"reflection_round_metrics_report_{run_dir.name}.md"

    save_csv(metrics_csv, round_rows, round_rows[0].keys() if round_rows else [])
    save_csv(score_csv, score_rows, score_rows[0].keys() if score_rows else [])
    save_csv(latency_csv, latency_rows, latency_rows[0].keys() if latency_rows else [])
    save_csv(stop_csv, stop_rows, stop_rows[0].keys() if stop_rows else [])

    score_min, score_max = actual_score_range(traces)
    lines = [
        "# 6.7 固定三轮检索与停止行为分析报告",
        "",
        "## 按轮次汇总",
        "",
        markdown_table(
            ["轮次", "Hit@1", "MRR", "Eval Score", "Accepted Rate", "平均耗时(s)"],
            [
                [
                    row["round_index"],
                    row["hit_at_1_mean"],
                    row["mrr_mean"],
                    row["eval_score_mean"],
                    row["accepted_rate"],
                    row["latency_mean_sec"],
                ]
                for row in round_rows
            ],
        ),
        "",
        "## 评分范围",
        "",
        f"- eval_score min={score_min} max={score_max}",
        "",
        "## 停止行为说明",
        "",
        "- would_stop_round 表示按原始逻辑在达到阈值时本应停止的轮次。",
        "- 本节实验会继续执行到第 3 轮，因此可以直接观察继续多跑后的收益或扰动。",
    ]
    save_text(report_md, "\n".join(lines) + "\n")
    print(f"[DONE] 已输出 6.7 固定三轮检索分析：{metrics_csv}、{score_csv}、{report_md}")


if __name__ == "__main__":
    main()
