# -*- coding: utf-8 -*-
"""
脚本用途：
汇总 6.6 回答质量实验的自动指标、LLM Judge 抽样结果与典型案例，生成后续论文写作所需
的汇总报告、表格和初稿图表。
输入文件：
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/answer_quality_summary_by_group.csv
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/llm_judge_summary_by_group.csv（若存在）
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/answer_quality_case_examples.jsonl（若存在）
输出文件：
- data/test/final_test/6-6/reports/6_5_1_summary_report_{run_time}.md
- data/test/final_test/6-6/outputs/6_5_1_summary_tables/*.csv
- data/test/final_test/6-6/figures/answer_quality_similarity_rouge_f1.png
- data/test/final_test/6-6/figures/answer_quality_llm_judge.png
- data/test/final_test/6-6/figures/answer_quality_latency.png
是否调用大语言模型：
- 不调用
是否调用图谱：
- 不直接调用；仅统计已有结果字段
是否高成本：
- 否
是否会改变系统状态：
- 不会；仅在 6-6 目录下写汇总报告和图表
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any, Dict, List
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[5]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import matplotlib.pyplot as plt

from common_answer_quality import (
    EXP_ROOT,
    detect_group_names,
    load_eval_rows,
    markdown_table,
    resolve_latest_answer_quality_run,
    save_csv,
    save_text,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="生成 6.6 回答质量汇总报告")
    parser.add_argument("--run-dir", type=str, default="", help="指定 answer_quality 输出目录")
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


def plot_similarity(summary_rows: List[Dict[str, Any]], figure_path: Path) -> None:
    groups = [row["group_name"] for row in summary_rows]
    sim = [maybe_float(row["answer_similarity_mean"]) for row in summary_rows]
    rouge = [maybe_float(row["rouge_l_mean"]) for row in summary_rows]
    f1 = [maybe_float(row["answer_char_f1_mean"]) for row in summary_rows]

    x = range(len(groups))
    width = 0.24
    plt.figure(figsize=(10, 5))
    plt.bar([i - width for i in x], sim, width=width, label="Similarity")
    plt.bar(list(x), rouge, width=width, label="ROUGE-L")
    plt.bar([i + width for i in x], f1, width=width, label="Char-F1")
    plt.xticks(list(x), groups, rotation=15)
    plt.ylim(0, 1.0)
    plt.tight_layout()
    plt.legend()
    plt.savefig(figure_path, dpi=180)
    plt.close()


def plot_latency(summary_rows: List[Dict[str, Any]], figure_path: Path) -> None:
    groups = [row["group_name"] for row in summary_rows]
    mean_vals = [maybe_float(row["latency_mean_sec"]) for row in summary_rows]
    p95_vals = [maybe_float(row["latency_p95_sec"]) for row in summary_rows]

    x = range(len(groups))
    width = 0.32
    plt.figure(figsize=(10, 5))
    plt.bar([i - width / 2 for i in x], mean_vals, width=width, label="Latency Mean")
    plt.bar([i + width / 2 for i in x], p95_vals, width=width, label="Latency P95")
    plt.xticks(list(x), groups, rotation=15)
    plt.tight_layout()
    plt.legend()
    plt.savefig(figure_path, dpi=180)
    plt.close()


def plot_llm_judge(summary_rows: List[Dict[str, Any]], figure_path: Path) -> None:
    groups = [row["group_name"] for row in summary_rows]
    scores = [maybe_float(row["judge_score_mean"]) for row in summary_rows]
    support = [maybe_float(row["evidence_supported_rate"]) for row in summary_rows]
    x = range(len(groups))
    width = 0.35
    plt.figure(figsize=(10, 5))
    plt.bar([i - width / 2 for i in x], scores, width=width, label="Judge Score")
    plt.bar([i + width / 2 for i in x], support, width=width, label="Evidence Support Rate")
    plt.xticks(list(x), groups, rotation=15)
    plt.tight_layout()
    plt.legend()
    plt.savefig(figure_path, dpi=180)
    plt.close()


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_answer_quality_run(args.run_dir if args.run_dir else None)
    summary_csv = run_dir / "answer_quality_summary_by_group.csv"
    if not summary_csv.exists():
        raise FileNotFoundError(f"未找到自动指标汇总：{summary_csv}")

    summary_rows = load_csv_rows(summary_csv)
    judge_csv = run_dir / "llm_judge_summary_by_group.csv"
    judge_rows = load_csv_rows(judge_csv) if judge_csv.exists() else []
    case_jsonl = run_dir / "answer_quality_case_examples.jsonl"
    case_rows = load_eval_rows(case_jsonl) if case_jsonl.exists() else []

    tables_dir = EXP_ROOT / "outputs" / "6_5_1_summary_tables"
    figures_dir = EXP_ROOT / "figures"
    reports_dir = EXP_ROOT / "reports"
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    save_csv(tables_dir / "answer_quality_summary_by_group.csv", summary_rows, summary_rows[0].keys() if summary_rows else [])
    if judge_rows:
        save_csv(tables_dir / "llm_judge_summary_by_group.csv", judge_rows, judge_rows[0].keys())

    fig1 = figures_dir / "answer_quality_similarity_rouge_f1.png"
    fig2 = figures_dir / "answer_quality_llm_judge.png"
    fig3 = figures_dir / "answer_quality_latency.png"
    if summary_rows:
        plot_similarity(summary_rows, fig1)
        plot_latency(summary_rows, fig3)
    if judge_rows:
        plot_llm_judge(judge_rows, fig2)

    report_path = reports_dir / f"6_5_1_summary_report_{run_dir.name}.md"
    md = []
    md.append("# 6.6 不同增强模块对回答质量影响汇总")
    md.append("")
    md.append("## 实验目的")
    md.append("")
    md.append("- 在相同测试集、相同知识库、相同模型与相同 Prompt 条件下，比较不同增强模块对最终回答质量的影响。")
    md.append("")
    md.append("## 测试集说明")
    md.append("")
    md.append("- 本实验使用 6-4 构建的困难测试集，而不是普通随机测试集。")
    md.append("- 困难集由 `historical_hard` 与 `hard_rewrite` 两部分组成。")
    md.append("")
    md.append("## 自动指标结果")
    md.append("")
    md.append(markdown_table(
        ["组别", "Answer Similarity", "ROUGE-L", "Char-F1", "平均耗时(s)", "错误数"],
        [
            [
                row["group_name"],
                row["answer_similarity_mean"],
                row["rouge_l_mean"],
                row["answer_char_f1_mean"],
                row["latency_mean_sec"],
                row["error_count"],
            ]
            for row in summary_rows
        ],
    ))
    md.append("")
    md.append("## LLM Judge 结果")
    md.append("")
    if judge_rows:
        md.append(markdown_table(
            ["组别", "样本数", "平均分", "证据支持率", "Correct", "Partial", "Wrong", "Unsupported", "Uncertain"],
            [
                [
                    row["group_name"],
                    row["sample_count"],
                    row["judge_score_mean"],
                    row["evidence_supported_rate"],
                    row["correct_count"],
                    row["partially_correct_count"],
                    row["wrong_count"],
                    row["unsupported_count"],
                    row["uncertain_count"],
                ]
                for row in judge_rows
            ],
        ))
    else:
        md.append("- 当前未找到 LLM Judge 汇总结果。")
    md.append("")
    md.append("## 典型案例索引")
    md.append("")
    if case_rows:
        for row in case_rows[:10]:
            md.append(f"- `{row.get('category')}` | `{row.get('sample_id')}` | {row.get('query')}")
    else:
        md.append("- 当前未找到已导出的典型案例。")
    md.append("")
    md.append("## 初步结论")
    md.append("")
    md.append("- 请结合自动指标、LLM Judge 与案例分析综合判断不同增强模块对最终回答质量的影响。")
    md.append("- 本汇总报告仅生成写作材料，不直接替代正文。")
    md.append("")
    md.append("## 需要人工确认的问题")
    md.append("")
    md.append("- 若 Full RAG 未运行，请在正文中明确说明其仅做可选扩展组。")
    md.append("- 若 LLM Judge 未运行，请在正文中明确说明仅报告自动指标。")
    save_text(report_path, "\n".join(md) + "\n")

    print(f"[DONE] 已输出 6.6 汇总报告：{report_path}")


if __name__ == "__main__":
    main()
