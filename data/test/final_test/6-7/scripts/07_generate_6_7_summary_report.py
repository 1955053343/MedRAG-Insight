# -*- coding: utf-8 -*-
"""
脚本用途：
汇总 6.7 单组固定三轮实验的按轮检索指标、按轮回答质量、Judge 结果与案例，生成总报告和图表。
输入文件：
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/reflection_round_metrics_summary.csv
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/answer_quality_summary_by_round.csv
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/llm_judge_summary_by_round.csv（若存在）
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/reflection_round_case_examples.jsonl（若存在）
输出文件：
- data/test/final_test/6-7/reports/6_7_summary_report_{run_time}.md
- data/test/final_test/6-7/outputs/6_7_summary_tables/*.csv
- data/test/final_test/6-7/figures/reflection_round_answer_quality.png
- data/test/final_test/6-7/figures/reflection_round_retrieval_score.png
- data/test/final_test/6-7/figures/reflection_round_latency.png
- data/test/final_test/6-7/figures/reflection_round_stop_behavior.png
是否调用大语言模型：
- 不调用
是否调用图谱：
- 不直接调用；仅统计已有结果字段
是否高成本：
- 否
是否会改变系统状态：
- 不会；仅在 6-7 目录下输出汇总报告和图表
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any, Dict, List

import matplotlib.pyplot as plt

from common_reflection_round import (
    EXP_ROOT,
    load_eval_rows,
    markdown_table,
    resolve_latest_reflection_round_run,
    save_csv,
    save_text,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="生成 6.7 固定三轮总报告")
    parser.add_argument("--run-dir", type=str, default="", help="指定 reflection_round 输出目录")
    parser.add_argument("--latest", action="store_true", help="使用最新输出目录")
    return parser.parse_args()


def load_csv_rows(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            rows.append(dict(row))
    return rows


def maybe_float(value: Any) -> float:
    try:
        return float(value)
    except Exception:
        return 0.0


def line_plot(rounds: List[int], series: Dict[str, List[float]], figure_path: Path, ylim: float = 1.0) -> None:
    plt.figure(figsize=(10, 5))
    for label, values in series.items():
        plt.plot(rounds, values, marker="o", label=label)
    plt.xticks(rounds)
    plt.ylim(0, ylim)
    plt.tight_layout()
    plt.legend()
    plt.savefig(figure_path, dpi=180)
    plt.close()


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_reflection_round_run(args.run_dir if args.run_dir else None)
    metrics_rows = load_csv_rows(run_dir / "reflection_round_metrics_summary.csv")
    answer_rows = load_csv_rows(run_dir / "answer_quality_summary_by_round.csv")
    judge_rows = load_csv_rows(run_dir / "llm_judge_summary_by_round.csv") if (run_dir / "llm_judge_summary_by_round.csv").exists() else []
    case_rows = load_eval_rows(run_dir / "reflection_round_case_examples.jsonl") if (run_dir / "reflection_round_case_examples.jsonl").exists() else []

    tables_dir = EXP_ROOT / "outputs" / "6_7_summary_tables"
    figures_dir = EXP_ROOT / "figures"
    reports_dir = EXP_ROOT / "reports"
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    if metrics_rows:
        save_csv(tables_dir / "reflection_round_metrics_summary.csv", metrics_rows, metrics_rows[0].keys())
    if answer_rows:
        save_csv(tables_dir / "reflection_round_answer_quality_summary.csv", answer_rows, answer_rows[0].keys())
    if judge_rows:
        save_csv(tables_dir / "reflection_round_llm_judge_summary.csv", judge_rows, judge_rows[0].keys())

    rounds = [int(row["round_index"]) for row in answer_rows] if answer_rows else [1, 2, 3]
    answer_fig = figures_dir / "reflection_round_answer_quality.png"
    retrieval_fig = figures_dir / "reflection_round_retrieval_score.png"
    latency_fig = figures_dir / "reflection_round_latency.png"
    stop_fig = figures_dir / "reflection_round_stop_behavior.png"

    if answer_rows:
        line_plot(
            rounds,
            {
                "Answer Similarity": [maybe_float(r["answer_similarity_mean"]) for r in answer_rows],
                "ROUGE-L": [maybe_float(r["rouge_l_mean"]) for r in answer_rows],
                "Char-F1": [maybe_float(r["answer_char_f1_mean"]) for r in answer_rows],
            },
            answer_fig,
            ylim=1.0,
        )
        line_plot(
            rounds,
            {
                "Latency Mean": [maybe_float(r["latency_mean_sec"]) for r in answer_rows],
                "Latency P95": [maybe_float(r["latency_p95_sec"]) for r in answer_rows],
            },
            latency_fig,
            ylim=max([maybe_float(r["latency_p95_sec"]) for r in answer_rows] + [1.0]) * 1.1,
        )
    if metrics_rows:
        line_plot(
            [int(row["round_index"]) for row in metrics_rows],
            {
                "Eval Score": [maybe_float(r["eval_score_mean"]) for r in metrics_rows],
                "MRR": [maybe_float(r["mrr_mean"]) for r in metrics_rows],
                "Hit@1": [maybe_float(r["hit_at_1_mean"]) for r in metrics_rows],
            },
            retrieval_fig,
            ylim=1.0,
        )
    stop_rows = load_csv_rows(run_dir / "reflection_round_stop_behavior_summary.csv") if (run_dir / "reflection_round_stop_behavior_summary.csv").exists() else []
    if stop_rows:
        line_plot(
            [1, 2, 3][:len(stop_rows)],
            {"Stop Behavior": [maybe_float(r["value"]) for r in stop_rows[:3]]},
            stop_fig,
            ylim=1.0,
        )

    report_path = reports_dir / f"6_7_summary_report_{run_dir.name}.md"
    lines = [
        "# 6.7 单组固定三轮自反思实验总报告",
        "",
        "## 实验目的",
        "",
        "- 单次运行固定执行 3 轮自反思，并分别记录第 1/2/3 轮的检索结果与答案质量。",
        "- 通过按轮分析，判断继续执行更多轮次是否带来优化或扰动。",
        "",
        "## 按轮检索指标",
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
                for row in metrics_rows
            ],
        ) if metrics_rows else "- 当前无检索汇总数据",
        "",
        "## 按轮回答质量",
        "",
        markdown_table(
            ["轮次", "Answer Similarity", "ROUGE-L", "Char-F1", "平均耗时(s)"],
            [
                [
                    row["round_index"],
                    row["answer_similarity_mean"],
                    row["rouge_l_mean"],
                    row["answer_char_f1_mean"],
                    row["latency_mean_sec"],
                ]
                for row in answer_rows
            ],
        ) if answer_rows else "- 当前无回答质量数据",
        "",
        "## 按轮 Judge 结果",
        "",
        markdown_table(
            ["轮次", "Judge Score", "Evidence Support", "Correct", "Partial", "Wrong"],
            [
                [
                    row["round_index"],
                    row["judge_score_mean"],
                    row["evidence_supported_rate"],
                    row["correct_count"],
                    row["partially_correct_count"],
                    row["wrong_count"],
                ]
                for row in judge_rows
            ],
        ) if judge_rows else "- 当前未导入 Judge 结果",
        "",
        "## 案例索引",
        "",
    ]
    if case_rows:
        for row in case_rows[:10]:
            lines.append(f"- `{row.get('category')}` | `{row.get('sample_id')}` | {row.get('query')}")
    else:
        lines.append("- 当前未导出案例。")
    lines.extend(
        [
            "",
            "## 初步结论",
            "",
            "- 本节结果按轮次给出，因此可以直接比较第 1/2/3 轮是否带来检索与回答质量提升。",
            "- 由于保留了 would_stop_round，可同时观察“原逻辑应停止”与“继续多跑”的差异。",
        ]
    )
    save_text(report_path, "\n".join(lines) + "\n")
    print(f"[DONE] 已输出 6.7 汇总报告：{report_path}")


if __name__ == "__main__":
    main()
