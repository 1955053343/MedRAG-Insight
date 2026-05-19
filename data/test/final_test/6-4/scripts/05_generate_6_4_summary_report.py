# -*- coding: utf-8 -*-
"""
本脚本用于汇总 6.4 自反思实验结果，生成总报告、表格副本和图表初稿。
输入文件：summary_by_group.csv、reflection_metrics_summary.csv、reflection_recovery_degradation.csv、
reflection_rounds_summary.csv、reflection_latency_breakdown.csv、reflection_round_score_summary.csv、
reflection_score_change_summary.csv、reflection_case_examples.jsonl。
输出文件：reports/6_4_summary_report_{run_time}.md、outputs/6_4_summary_tables/*.csv、figures/*.png。
是否调用大模型：不会。
是否会修改知识库 / 向量库 / Neo4j：不会。
是否高成本：否。
推荐运行方式：
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
python data/test/final_test/6-4/scripts/05_generate_6_4_summary_report.py --latest
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path
from typing import Any, Dict, List

import matplotlib.pyplot as plt

from common_reflection import EXP_ROOT, load_json, load_jsonl, markdown_table, resolve_latest_reflection_run, save_text


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate 6.4 final summary report and figures.")
    parser.add_argument("--run-dir", default="")
    parser.add_argument("--latest", action="store_true")
    return parser.parse_args()


def read_csv_dicts(path: Path) -> List[Dict[str, Any]]:
    import csv

    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            rows.append(dict(row))
    return rows


def to_float(value: Any) -> float:
    try:
        if value in ("", None):
            return float("nan")
        return float(value)
    except Exception:
        return float("nan")


def copy_summary_tables(run_dir: Path) -> None:
    target_dir = EXP_ROOT / "outputs" / "6_4_summary_tables"
    target_dir.mkdir(parents=True, exist_ok=True)
    for name in [
        "summary_by_group.csv",
        "reflection_metrics_summary.csv",
        "reflection_recovery_degradation.csv",
        "reflection_rounds_summary.csv",
        "reflection_latency_breakdown.csv",
        "reflection_round_score_summary.csv",
        "reflection_score_change_summary.csv",
    ]:
        source = run_dir / name
        if source.exists():
            shutil.copy2(source, target_dir / name)


def overall_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [row for row in rows if str(row.get("subset") or "") == "overall"]


def plot_hit_mrr(metrics_rows: List[Dict[str, Any]], output_path: Path) -> None:
    rows = overall_rows(metrics_rows)
    labels = [row["group_name"] for row in rows]
    initial = [to_float(row["initial_hit_at_1"]) for row in rows]
    final = [to_float(row["final_hit_at_1"]) for row in rows]
    plt.figure(figsize=(10, 5))
    xs = range(len(labels))
    plt.bar([x - 0.15 for x in xs], initial, width=0.3, label="Base Hit@1")
    plt.bar([x + 0.15 for x in xs], final, width=0.3, label="Final Hit@1")
    plt.xticks(list(xs), labels, rotation=20, ha="right")
    plt.ylim(0, 1.05)
    plt.ylabel("Score")
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path, dpi=160)
    plt.close()


def plot_rounds_latency(round_rows: List[Dict[str, Any]], latency_rows: List[Dict[str, Any]], output_path: Path) -> None:
    r_rows = overall_rows(round_rows)
    l_rows = {row["group_name"]: row for row in overall_rows(latency_rows)}
    labels = [row["group_name"] for row in r_rows]
    avg_rounds = [to_float(row["avg_rounds"]) for row in r_rows]
    avg_latency = [to_float(l_rows[row["group_name"]]["total_latency_mean"]) for row in r_rows]
    fig, ax1 = plt.subplots(figsize=(10, 5))
    xs = range(len(labels))
    ax1.bar(xs, avg_rounds, color="#4C78A8", alpha=0.8, label="Avg Rounds")
    ax1.set_ylabel("Avg Rounds")
    ax1.set_xticks(list(xs))
    ax1.set_xticklabels(labels, rotation=20, ha="right")
    ax2 = ax1.twinx()
    ax2.plot(list(xs), avg_latency, color="#F58518", marker="o", label="Avg Latency")
    ax2.set_ylabel("Avg Latency (s)")
    fig.tight_layout()
    fig.savefig(output_path, dpi=160)
    plt.close(fig)


def plot_recovery_degradation(rows: List[Dict[str, Any]], output_path: Path) -> None:
    rows = overall_rows(rows)
    labels = [row["group_name"] for row in rows]
    recovery = [to_float(row["recovery_rate"]) for row in rows]
    degradation = [to_float(row["degradation_rate"]) for row in rows]
    plt.figure(figsize=(10, 5))
    xs = range(len(labels))
    plt.bar([x - 0.15 for x in xs], recovery, width=0.3, label="Recovery")
    plt.bar([x + 0.15 for x in xs], degradation, width=0.3, label="Degradation")
    plt.xticks(list(xs), labels, rotation=20, ha="right")
    plt.ylim(0, 1.05)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path, dpi=160)
    plt.close()


def plot_latency_breakdown(rows: List[Dict[str, Any]], output_path: Path) -> None:
    rows = overall_rows(rows)
    labels = [row["group_name"] for row in rows]
    init = [to_float(row["initial_retrieval_latency_mean"]) for row in rows]
    evalv = [to_float(row["evaluator_total_latency_mean"]) for row in rows]
    rewrite = [to_float(row["rewrite_total_latency_mean"]) for row in rows]
    xs = range(len(labels))
    plt.figure(figsize=(10, 5))
    plt.bar(xs, init, label="Initial Retrieval")
    plt.bar(xs, evalv, bottom=init, label="Evaluator")
    plt.bar(xs, rewrite, bottom=[a + b for a, b in zip(init, evalv)], label="Rewrite")
    plt.xticks(list(xs), labels, rotation=20, ha="right")
    plt.ylabel("Mean Latency (s)")
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path, dpi=160)
    plt.close()


def plot_round_score_trend(rows: List[Dict[str, Any]], output_path: Path) -> None:
    rows = overall_rows(rows)
    plt.figure(figsize=(10, 5))
    for row in rows:
        xs = []
        ys = []
        for idx, key in enumerate(["round_1_score_mean", "round_2_score_mean", "round_3_score_mean"], start=1):
            value = to_float(row.get(key))
            if value == value:
                xs.append(idx)
                ys.append(value)
        if xs:
            plt.plot(xs, ys, marker="o", label=row["group_name"])
    plt.xticks([1, 2, 3], ["Round1", "Round2", "Round3"])
    plt.ylim(0, 1.05)
    plt.ylabel("Mean eval_score")
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path, dpi=160)
    plt.close()


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_reflection_run(args.run_dir if args.run_dir else None) if (args.latest or args.run_dir) else resolve_latest_reflection_run()

    summary_rows = read_csv_dicts(run_dir / "summary_by_group.csv")
    metrics_rows = read_csv_dicts(run_dir / "reflection_metrics_summary.csv")
    recovery_rows = read_csv_dicts(run_dir / "reflection_recovery_degradation.csv")
    rounds_rows = read_csv_dicts(run_dir / "reflection_rounds_summary.csv")
    latency_rows = read_csv_dicts(run_dir / "reflection_latency_breakdown.csv")
    round_score_rows = read_csv_dicts(run_dir / "reflection_round_score_summary.csv")
    score_change_rows = read_csv_dicts(run_dir / "reflection_score_change_summary.csv")
    case_rows = load_jsonl(run_dir / "reflection_case_examples.jsonl") if (run_dir / "reflection_case_examples.jsonl").exists() else []
    run_config = load_json(run_dir / "run_config.json") if (run_dir / "run_config.json").exists() else {}

    copy_summary_tables(run_dir)

    figures_dir = EXP_ROOT / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)
    plot_hit_mrr(metrics_rows, figures_dir / "reflection_on_off_hit_mrr.png")
    plot_rounds_latency(rounds_rows, latency_rows, figures_dir / "reflection_rounds_latency.png")
    plot_recovery_degradation(recovery_rows, figures_dir / "reflection_recovery_degradation.png")
    plot_latency_breakdown(latency_rows, figures_dir / "reflection_latency_breakdown.png")
    plot_round_score_trend(round_score_rows, figures_dir / "reflection_round_score_trend.png")

    overall_metric_rows = overall_rows(metrics_rows)
    overall_score_change_rows = overall_rows(score_change_rows)
    overall_recovery_rows = overall_rows(recovery_rows)

    report_lines: List[str] = []
    report_lines.append("# 6.4 自反思检索优化实验汇总报告")
    report_lines.append("")
    report_lines.append("## 1. 实验目的")
    report_lines.append("")
    report_lines.append("- 比较自反思开启前后的检索效果差异。")
    report_lines.append("- 比较不同最大轮数对效果、评分与耗时的影响。")
    report_lines.append("- 比较 Dense + Reflection 与 Hybrid + Rerank + Reflection 两套固定基础检索链路。")
    report_lines.append("")
    report_lines.append("## 2. 测试集说明")
    report_lines.append("")
    report_lines.append("- 本实验使用 6.4 困难测试集，而不是普通总体测试集。")
    report_lines.append("- 测试集由 `historical_hard` 与 `hard_rewrite` 两部分构成。")
    report_lines.append(f"- 运行配置中的 planned_sample_count：`{run_config.get('planned_sample_count', '')}`。")
    report_lines.append("")
    report_lines.append("## 3. 实验组说明")
    report_lines.append("")
    report_lines.append(f"- groups: `{', '.join(run_config.get('group_names', []))}`")
    report_lines.append("- graph / MCP / tools / personalized / web search 在 6.4 脚本中均通过直接调用检索函数或显式固定参数方式关闭。")
    report_lines.append("- Base Retrieval 不单独跑实验组，而是从每个反思组的第 1 轮 `initial_result` 提取。")
    report_lines.append("")
    report_lines.append("## 4. 主要结果表")
    report_lines.append("")
    report_lines.append(
        markdown_table(
            ["group", "Hit@1(init)", "Hit@1(final)", "MRR(init)", "MRR(final)", "AvgRounds", "RewriteRate"],
            [
                [
                    row["group_name"], row["initial_hit_at_1"], row["final_hit_at_1"],
                    row["initial_mrr"], row["final_mrr"], row["avg_rounds"], row["rewrite_rate"],
                ]
                for row in overall_metric_rows
            ],
        )
    )
    report_lines.append("")
    report_lines.append("## 5. Recovery / Degradation")
    report_lines.append("")
    report_lines.append(
        markdown_table(
            ["group", "recovered", "recovery_rate", "degraded", "degradation_rate"],
            [
                [
                    row["group_name"], row["recovered_count"], row["recovery_rate"],
                    row["degraded_count"], row["degradation_rate"],
                ]
                for row in overall_recovery_rows
            ],
        )
    )
    report_lines.append("")
    report_lines.append("## 6. 自反思评分变化分析")
    report_lines.append("")
    report_lines.append(
        markdown_table(
            ["group", "Δ1→2", "Δ2→3", "best-first", "score_improved", "score_unchanged", "score_decreased"],
            [
                [
                    row["group_name"], row["round_1_to_2_score_delta_mean"], row["round_2_to_3_score_delta_mean"],
                    row["best_minus_first_score_delta_mean"], row["score_improved_rate"],
                    row["score_unchanged_rate"], row["score_decreased_rate"],
                ]
                for row in overall_score_change_rows
            ],
        )
    )
    report_lines.append("")
    report_lines.append("- 若评分提升但 Hit@1 未提升，通常表示检索证据相关性增强，但 gold question 的首位排序未发生改变。")
    report_lines.append("")
    report_lines.append("## 7. 轮数影响与耗时拆分")
    report_lines.append("")
    report_lines.append("- 详见：`reflection_rounds_summary.csv`、`reflection_latency_breakdown.csv`。")
    report_lines.append("- 图表：`reflection_rounds_latency.png`、`reflection_latency_breakdown.png`。")
    report_lines.append("")
    report_lines.append("## 8. 典型案例索引")
    report_lines.append("")
    if case_rows:
        report_lines.append(
            markdown_table(
                ["case_type", "sample_id", "group_name", "initial_hit1", "final_hit1", "score_improvement"],
                [
                    [
                        row["case_type"], row["sample_id"], row["group_name"],
                        row["initial_hit_at_1"], row["final_hit_at_1"], row["score_improvement"],
                    ]
                    for row in case_rows[:12]
                ],
            )
        )
    else:
        report_lines.append("- 当前未检测到案例文件，请先运行 `04_export_reflection_cases.py`。")
    report_lines.append("")
    report_lines.append("## 9. 初步结论")
    report_lines.append("")
    report_lines.append("- 自反思的基础对照来自同一实验组第 1 轮 initial_result，而非单独 base 组。")
    report_lines.append("- 评分变化、Recovery / Degradation 与最终 Hit@1 / MRR 需要联合分析，不能只看单一指标。")
    report_lines.append("- 若 hybrid_rerank 组相较 dense 组得分变化更明显，应结合 rerank 开销一起判断是否值得作为正式主配置。")
    report_lines.append("")
    report_lines.append("## 10. 需要人工确认的问题")
    report_lines.append("")
    report_lines.append("- 如果后续发现 evaluator 输出不稳定，应回查 retrieval_evaluator 的数值评分范围和校准逻辑。")
    report_lines.append("- 若论文最终只展示正式 200 条结果，请避免把 limit10 / limit50 的小样本验证结果直接写成正式结论。")

    report_path = EXP_ROOT / "reports" / f"6_4_summary_report_{run_dir.name}.md"
    save_text(report_path, "\n".join(report_lines))
    print(f"[DONE] 已输出 6.4 汇总报告：{report_path}")


if __name__ == "__main__":
    main()
