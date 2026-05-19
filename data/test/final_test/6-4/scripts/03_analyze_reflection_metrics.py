# -*- coding: utf-8 -*-
"""
本脚本用于分析 6.4 自反思实验的整体指标，包括 Base vs Reflection、Recovery/Degradation、
轮数影响、耗时拆分以及每轮 eval_score 变化。
输入文件：outputs/reflection_eval/{run_time}/details.jsonl、trace_details.jsonl。
输出文件：同一 run 目录下的 reflection_metrics_summary.csv、reflection_recovery_degradation.csv、
reflection_rounds_summary.csv、reflection_latency_breakdown.csv、reflection_round_score_summary.csv、
reflection_score_change_summary.csv，以及 reports/reflection_metrics_report_{run_time}.md。
是否调用大模型：不会。
是否会修改知识库 / 向量库 / Neo4j：不会。
是否高成本：否。
推荐运行方式：
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
python data/test/final_test/6-4/scripts/03_analyze_reflection_metrics.py --latest
"""

from __future__ import annotations

import argparse
import math
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from common_reflection import (
    actual_score_range,
    load_jsonl,
    markdown_table,
    percentile,
    resolve_latest_reflection_run,
    save_csv,
    save_text,
    safe_float,
    safe_int,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze reflection evaluation metrics.")
    parser.add_argument("--run-dir", default="", help="Specific reflection_eval run directory.")
    parser.add_argument("--latest", action="store_true", help="Use latest reflection_eval run directory.")
    return parser.parse_args()


def mean(values: Sequence[float]) -> float:
    if not values:
        return float("nan")
    return sum(values) / len(values)


def median(values: Sequence[float]) -> float:
    if not values:
        return float("nan")
    sorted_vals = sorted(values)
    mid = len(sorted_vals) // 2
    if len(sorted_vals) % 2 == 1:
        return sorted_vals[mid]
    return (sorted_vals[mid - 1] + sorted_vals[mid]) / 2.0


def metric_or_blank(value: float) -> Any:
    if isinstance(value, float) and math.isnan(value):
        return ""
    return round(value, 6)


def group_details_by(rows: Sequence[Dict[str, Any]]) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    grouped: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(str(row.get("group_name") or ""), str(row.get("subset") or ""))].append(row)
        grouped[(str(row.get("group_name") or ""), "overall")].append(row)
    return grouped


def build_trace_index(trace_rows: Sequence[Dict[str, Any]]) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    index: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for row in trace_rows:
        key = (str(row.get("group_name") or ""), str(row.get("sample_id") or ""))
        index[key].append(row)
    for value in index.values():
        value.sort(key=lambda x: safe_int(x.get("round_index"), default=0))
    return index


def collect_round_scores(index: Dict[Tuple[str, str], List[Dict[str, Any]]], group_name: str, sample_ids: Sequence[str]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for sample_id in sample_ids:
        rounds = index.get((group_name, sample_id), [])
        row = {
            "sample_id": sample_id,
            "round_1": safe_float(rounds[0].get("eval_score")) if len(rounds) >= 1 else None,
            "round_2": safe_float(rounds[1].get("eval_score")) if len(rounds) >= 2 else None,
            "round_3": safe_float(rounds[2].get("eval_score")) if len(rounds) >= 3 else None,
        }
        rows.append(row)
    return rows


def build_metric_rows(
    detail_rows: Sequence[Dict[str, Any]],
    trace_index: Dict[Tuple[str, str], List[Dict[str, Any]]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    valid_rows = [row for row in detail_rows if not row.get("error") and not row.get("skipped")]
    grouped = group_details_by(valid_rows)
    metric_rows: List[Dict[str, Any]] = []
    recovery_rows: List[Dict[str, Any]] = []
    rounds_rows: List[Dict[str, Any]] = []
    latency_rows: List[Dict[str, Any]] = []
    round_score_rows: List[Dict[str, Any]] = []
    score_change_rows: List[Dict[str, Any]] = []

    for (group_name, subset), rows in sorted(grouped.items()):
        base_strategy = str(rows[0].get("base_strategy") or "")
        sample_count = len(rows)
        sample_ids = [str(x.get("sample_id") or "") for x in rows]
        round_scores = collect_round_scores(trace_index, group_name, sample_ids)

        initial_hit1 = [safe_float(x.get("initial_hit_at_1")) for x in rows]
        initial_hit3 = [safe_float(x.get("initial_hit_at_3")) for x in rows]
        initial_hit5 = [safe_float(x.get("initial_hit_at_5")) for x in rows]
        initial_rr = [safe_float(x.get("initial_rr")) for x in rows]
        final_hit1 = [safe_float(x.get("final_hit_at_1")) for x in rows]
        final_hit3 = [safe_float(x.get("final_hit_at_3")) for x in rows]
        final_hit5 = [safe_float(x.get("final_hit_at_5")) for x in rows]
        final_rr = [safe_float(x.get("final_rr")) for x in rows]
        round_count_vals = [safe_float(x.get("round_count")) for x in rows]
        rewrite_count_vals = [safe_float(x.get("rewrite_count")) for x in rows]
        score_first_vals = [safe_float(x.get("score_first")) for x in rows]
        score_best_vals = [safe_float(x.get("score_best")) for x in rows]
        score_improvement_vals = [safe_float(x.get("score_improvement")) for x in rows]
        initial_latency_vals = [safe_float(x.get("initial_retrieval_latency_sec")) for x in rows]
        retrieval_total_vals = [safe_float(x.get("retrieval_total_latency_sec")) for x in rows]
        evaluator_total_vals = [safe_float(x.get("evaluator_total_latency_sec")) for x in rows]
        rewrite_total_vals = [safe_float(x.get("rewrite_total_latency_sec")) for x in rows]
        total_latency_vals = [safe_float(x.get("total_latency_sec")) for x in rows]
        extra_latency_vals = [safe_float(x.get("reflection_extra_latency_sec")) for x in rows]

        metric_rows.append(
            {
                "group_name": group_name,
                "base_strategy": base_strategy,
                "subset": subset,
                "sample_count": sample_count,
                "initial_hit_at_1": round(mean(initial_hit1), 6),
                "initial_hit_at_3": round(mean(initial_hit3), 6),
                "initial_hit_at_5": round(mean(initial_hit5), 6),
                "initial_mrr": round(mean(initial_rr), 6),
                "final_hit_at_1": round(mean(final_hit1), 6),
                "final_hit_at_3": round(mean(final_hit3), 6),
                "final_hit_at_5": round(mean(final_hit5), 6),
                "final_mrr": round(mean(final_rr), 6),
                "hit_at_1_delta": round(mean(final_hit1) - mean(initial_hit1), 6),
                "mrr_delta": round(mean(final_rr) - mean(initial_rr), 6),
                "avg_rounds": round(mean(round_count_vals), 6),
                "rewrite_rate": round(sum(1 for x in rows if safe_int(x.get("rewrite_count")) > 0) / max(1, sample_count), 6),
                "score_improvement_mean": round(mean(score_improvement_vals), 6),
                "avg_latency_sec": round(mean(total_latency_vals), 6),
                "p95_latency_sec": round(percentile(total_latency_vals, 0.95), 6),
            }
        )

        initial_failed = [x for x in rows if safe_int(x.get("initial_hit_at_1")) == 0]
        recovered = [x for x in rows if safe_int(x.get("initial_hit_at_1")) == 0 and safe_int(x.get("final_hit_at_1")) == 1]
        initial_correct = [x for x in rows if safe_int(x.get("initial_hit_at_1")) == 1]
        degraded = [x for x in rows if safe_int(x.get("initial_hit_at_1")) == 1 and safe_int(x.get("final_hit_at_1")) == 0]
        recovery_rows.append(
            {
                "group_name": group_name,
                "base_strategy": base_strategy,
                "subset": subset,
                "sample_count": sample_count,
                "initial_failed_count": len(initial_failed),
                "recovered_count": len(recovered),
                "recovery_rate": round(len(recovered) / max(1, len(initial_failed)), 6) if initial_failed else "",
                "initial_correct_count": len(initial_correct),
                "degraded_count": len(degraded),
                "degradation_rate": round(len(degraded) / max(1, len(initial_correct)), 6) if initial_correct else "",
            }
        )

        rounds_rows.append(
            {
                "group_name": group_name,
                "base_strategy": base_strategy,
                "subset": subset,
                "sample_count": sample_count,
                "avg_rounds": round(mean(round_count_vals), 6),
                "median_rounds": round(median(round_count_vals), 6),
                "avg_rewrite_count": round(mean(rewrite_count_vals), 6),
                "rewrite_rate": round(sum(1 for x in rows if safe_int(x.get("rewrite_count")) > 0) / max(1, sample_count), 6),
                "score_first_mean": round(mean(score_first_vals), 6),
                "score_best_mean": round(mean(score_best_vals), 6),
                "score_improvement_mean": round(mean(score_improvement_vals), 6),
            }
        )

        latency_rows.append(
            {
                "group_name": group_name,
                "base_strategy": base_strategy,
                "subset": subset,
                "sample_count": sample_count,
                "initial_retrieval_latency_mean": round(mean(initial_latency_vals), 6),
                "initial_retrieval_latency_p95": round(percentile(initial_latency_vals, 0.95), 6),
                "retrieval_total_latency_mean": round(mean(retrieval_total_vals), 6),
                "retrieval_total_latency_p95": round(percentile(retrieval_total_vals, 0.95), 6),
                "evaluator_total_latency_mean": round(mean(evaluator_total_vals), 6),
                "evaluator_total_latency_p95": round(percentile(evaluator_total_vals, 0.95), 6),
                "rewrite_total_latency_mean": round(mean(rewrite_total_vals), 6),
                "rewrite_total_latency_p95": round(percentile(rewrite_total_vals, 0.95), 6),
                "reflection_extra_latency_mean": round(mean(extra_latency_vals), 6),
                "reflection_extra_latency_p95": round(percentile(extra_latency_vals, 0.95), 6),
                "total_latency_mean": round(mean(total_latency_vals), 6),
                "total_latency_p95": round(percentile(total_latency_vals, 0.95), 6),
            }
        )

        round1 = [float(x["round_1"]) for x in round_scores if x["round_1"] is not None]
        round2 = [float(x["round_2"]) for x in round_scores if x["round_2"] is not None]
        round3 = [float(x["round_3"]) for x in round_scores if x["round_3"] is not None]
        delta12 = [float(x["round_2"]) - float(x["round_1"]) for x in round_scores if x["round_1"] is not None and x["round_2"] is not None]
        delta23 = [float(x["round_3"]) - float(x["round_2"]) for x in round_scores if x["round_2"] is not None and x["round_3"] is not None]
        improved = sum(1 for x in rows if safe_float(x.get("score_best")) > safe_float(x.get("score_first")))
        unchanged = sum(1 for x in rows if safe_float(x.get("score_best")) == safe_float(x.get("score_first")))
        decreased = sum(1 for x in rows if safe_float(x.get("score_best")) < safe_float(x.get("score_first")))

        round_score_rows.append(
            {
                "group_name": group_name,
                "base_strategy": base_strategy,
                "subset": subset,
                "sample_count": sample_count,
                "round_1_score_count": len(round1),
                "round_1_score_mean": metric_or_blank(mean(round1)),
                "round_1_score_median": metric_or_blank(median(round1)),
                "round_2_score_count": len(round2),
                "round_2_score_mean": metric_or_blank(mean(round2)),
                "round_2_score_median": metric_or_blank(median(round2)),
                "round_3_score_count": len(round3),
                "round_3_score_mean": metric_or_blank(mean(round3)),
                "round_3_score_median": metric_or_blank(median(round3)),
            }
        )
        score_change_rows.append(
            {
                "group_name": group_name,
                "base_strategy": base_strategy,
                "subset": subset,
                "sample_count": sample_count,
                "round_1_to_2_score_delta_mean": metric_or_blank(mean(delta12)),
                "round_2_to_3_score_delta_mean": metric_or_blank(mean(delta23)),
                "best_minus_first_score_delta_mean": round(mean(score_improvement_vals), 6),
                "score_improved_rate": round(improved / max(1, sample_count), 6),
                "score_unchanged_rate": round(unchanged / max(1, sample_count), 6),
                "score_decreased_rate": round(decreased / max(1, sample_count), 6),
            }
        )

    return metric_rows, recovery_rows, rounds_rows, latency_rows, round_score_rows, score_change_rows


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_reflection_run(args.run_dir if args.run_dir else None) if (args.latest or args.run_dir) else resolve_latest_reflection_run()
    details_path = run_dir / "details.jsonl"
    trace_path = run_dir / "trace_details.jsonl"
    if not details_path.exists() or not trace_path.exists():
        raise FileNotFoundError(f"未找到 reflection 评测明细文件：{details_path} / {trace_path}")

    print(f"[START] 分析自反思实验指标 | run_dir={run_dir}")
    detail_rows = load_jsonl(details_path)
    trace_rows = load_jsonl(trace_path)
    print(f"[LOAD] details={len(detail_rows)} | trace_rows={len(trace_rows)}")

    trace_index = build_trace_index(trace_rows)
    metric_rows, recovery_rows, rounds_rows, latency_rows, round_score_rows, score_change_rows = build_metric_rows(detail_rows, trace_index)

    save_csv(
        run_dir / "reflection_metrics_summary.csv",
        metric_rows,
        [
            "group_name", "base_strategy", "subset", "sample_count",
            "initial_hit_at_1", "initial_hit_at_3", "initial_hit_at_5", "initial_mrr",
            "final_hit_at_1", "final_hit_at_3", "final_hit_at_5", "final_mrr",
            "hit_at_1_delta", "mrr_delta", "avg_rounds", "rewrite_rate",
            "score_improvement_mean", "avg_latency_sec", "p95_latency_sec",
        ],
    )
    save_csv(
        run_dir / "reflection_recovery_degradation.csv",
        recovery_rows,
        [
            "group_name", "base_strategy", "subset", "sample_count",
            "initial_failed_count", "recovered_count", "recovery_rate",
            "initial_correct_count", "degraded_count", "degradation_rate",
        ],
    )
    save_csv(
        run_dir / "reflection_rounds_summary.csv",
        rounds_rows,
        [
            "group_name", "base_strategy", "subset", "sample_count",
            "avg_rounds", "median_rounds", "avg_rewrite_count", "rewrite_rate",
            "score_first_mean", "score_best_mean", "score_improvement_mean",
        ],
    )
    save_csv(
        run_dir / "reflection_latency_breakdown.csv",
        latency_rows,
        [
            "group_name", "base_strategy", "subset", "sample_count",
            "initial_retrieval_latency_mean", "initial_retrieval_latency_p95",
            "retrieval_total_latency_mean", "retrieval_total_latency_p95",
            "evaluator_total_latency_mean", "evaluator_total_latency_p95",
            "rewrite_total_latency_mean", "rewrite_total_latency_p95",
            "reflection_extra_latency_mean", "reflection_extra_latency_p95",
            "total_latency_mean", "total_latency_p95",
        ],
    )
    save_csv(
        run_dir / "reflection_round_score_summary.csv",
        round_score_rows,
        [
            "group_name", "base_strategy", "subset", "sample_count",
            "round_1_score_count", "round_1_score_mean", "round_1_score_median",
            "round_2_score_count", "round_2_score_mean", "round_2_score_median",
            "round_3_score_count", "round_3_score_mean", "round_3_score_median",
        ],
    )
    save_csv(
        run_dir / "reflection_score_change_summary.csv",
        score_change_rows,
        [
            "group_name", "base_strategy", "subset", "sample_count",
            "round_1_to_2_score_delta_mean", "round_2_to_3_score_delta_mean",
            "best_minus_first_score_delta_mean",
            "score_improved_rate", "score_unchanged_rate", "score_decreased_rate",
        ],
    )

    score_min, score_max = actual_score_range(trace_rows)
    improved_but_not_hit1 = sum(
        1
        for row in detail_rows
        if safe_float(row.get("score_best")) > safe_float(row.get("score_first"))
        and safe_int(row.get("initial_hit_at_1")) == safe_int(row.get("final_hit_at_1"))
    )

    report_lines: List[str] = []
    report_lines.append("# 6.4 自反思实验指标分析报告")
    report_lines.append("")
    report_lines.append(f"- 运行目录：`{run_dir}`")
    report_lines.append(f"- details 条数：`{len(detail_rows)}`")
    report_lines.append(f"- trace 条数：`{len(trace_rows)}`")
    report_lines.append(
        f"- evaluator 数值评分范围：`{score_min if score_min is not None else 'N/A'} ~ {score_max if score_max is not None else 'N/A'}`"
    )
    report_lines.append("")
    report_lines.append("## 1. Base vs Reflection 指标汇总")
    report_lines.append("")
    overall_metric_rows = [row for row in metric_rows if row["subset"] == "overall"]
    report_lines.append(
        markdown_table(
            ["group", "base_strategy", "Hit@1(init)", "Hit@1(final)", "MRR(init)", "MRR(final)", "AvgRounds", "RewriteRate"],
            [
                [
                    row["group_name"], row["base_strategy"], row["initial_hit_at_1"], row["final_hit_at_1"],
                    row["initial_mrr"], row["final_mrr"], row["avg_rounds"], row["rewrite_rate"],
                ]
                for row in overall_metric_rows
            ],
        )
    )
    report_lines.append("")
    report_lines.append("## 2. Recovery / Degradation")
    report_lines.append("")
    overall_recovery_rows = [row for row in recovery_rows if row["subset"] == "overall"]
    report_lines.append(
        markdown_table(
            ["group", "subset", "recovered", "recovery_rate", "degraded", "degradation_rate"],
            [
                [
                    row["group_name"], row["subset"], row["recovered_count"], row["recovery_rate"],
                    row["degraded_count"], row["degradation_rate"],
                ]
                for row in overall_recovery_rows
            ],
        )
    )
    report_lines.append("")
    report_lines.append("## 3. 自反思评分变化分析")
    report_lines.append("")
    overall_score_rows = [row for row in round_score_rows if row["subset"] == "overall"]
    report_lines.append(
        markdown_table(
            ["group", "r1_mean", "r2_mean", "r3_mean", "r1_median", "r2_median", "r3_median"],
            [
                [
                    row["group_name"], row["round_1_score_mean"], row["round_2_score_mean"], row["round_3_score_mean"],
                    row["round_1_score_median"], row["round_2_score_median"], row["round_3_score_median"],
                ]
                for row in overall_score_rows
            ],
        )
    )
    report_lines.append("")
    overall_change_rows = [row for row in score_change_rows if row["subset"] == "overall"]
    report_lines.append(
        markdown_table(
            ["group", "Δ1→2", "Δ2→3", "best-first", "improved_rate", "unchanged_rate", "decreased_rate"],
            [
                [
                    row["group_name"], row["round_1_to_2_score_delta_mean"], row["round_2_to_3_score_delta_mean"],
                    row["best_minus_first_score_delta_mean"], row["score_improved_rate"],
                    row["score_unchanged_rate"], row["score_decreased_rate"],
                ]
                for row in overall_change_rows
            ],
        )
    )
    report_lines.append("")
    report_lines.append("## 4. 耗时拆分")
    report_lines.append("")
    overall_latency_rows = [row for row in latency_rows if row["subset"] == "overall"]
    report_lines.append(
        markdown_table(
            ["group", "init_retrieval_mean", "eval_mean", "rewrite_mean", "extra_mean", "total_mean", "total_p95"],
            [
                [
                    row["group_name"], row["initial_retrieval_latency_mean"], row["evaluator_total_latency_mean"],
                    row["rewrite_total_latency_mean"], row["reflection_extra_latency_mean"],
                    row["total_latency_mean"], row["total_latency_p95"],
                ]
                for row in overall_latency_rows
            ],
        )
    )
    report_lines.append("")
    report_lines.append("## 5. 初步观察")
    report_lines.append("")
    report_lines.append(f"- `score_best > score_first` 但 `Hit@1` 未提升的样本数：`{improved_but_not_hit1}`。这类样本说明检索证据相关性可能增强，但 gold question 的排名未发生改变。")
    report_lines.append("- 本报告中的 round_2 / round_3 评分均只对实际执行到该轮的样本求均值，提前停止的样本未强行补 0。")
    report_lines.append("- 若后续发现 evaluator 评分范围不在 0~1，应优先检查 retrieval_evaluator 的实际校准逻辑与模型输出格式。")

    report_path = run_dir.parents[2] / "reports" / f"reflection_metrics_report_{run_dir.name}.md"
    save_text(report_path, "\n".join(report_lines))
    print(f"[DONE] 已输出指标分析：{run_dir / 'reflection_metrics_summary.csv'} 和 {report_path}")


if __name__ == "__main__":
    main()
