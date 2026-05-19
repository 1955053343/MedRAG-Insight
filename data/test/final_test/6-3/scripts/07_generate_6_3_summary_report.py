# -*- coding: utf-8 -*-
"""
本脚本用于汇总 6.3 各项检索实验结果，生成便于后续写论文和继续分析的总报告。
输入文件：03/04/05/06 脚本生成的 summary.json、summary.csv、failure_cases.jsonl 等。
输出文件：reports/6_3_summary_report.md，outputs/6_3_summary_tables/*.csv，以及可选 figures/*.png。
是否会构建知识库：不会。
是否会调用模型：不会。
是否会改变状态：不会，只汇总已有实验结果。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from common import exp_path, find_latest_output_dir, markdown_table, save_csv, save_text


def load_json_if_exists(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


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
    kb_dir = find_latest_output_dir(exp_path("outputs", "kb_organization"))
    strategy_dir = find_latest_output_dir(exp_path("outputs", "retrieval_strategies"))
    rerank_dir = find_latest_output_dir(exp_path("outputs", "rerank_rank_changes"))
    failure_dir = find_latest_output_dir(exp_path("outputs", "failure_analysis"))

    kb_summary = load_json_if_exists(kb_dir / "summary.json") if kb_dir else None
    strategy_summary = load_json_if_exists(strategy_dir / "summary.json") if strategy_dir else None
    rerank_summary = load_json_if_exists(rerank_dir / "rank_change_summary.json") if rerank_dir else None
    failure_summary = load_json_if_exists(failure_dir / "failure_summary.json") if failure_dir else None

    table_dir = exp_path("outputs", "6_3_summary_tables")
    table_dir.mkdir(parents=True, exist_ok=True)

    kb_rows = kb_summary.get("groups", []) if kb_summary else []
    strategy_rows = strategy_summary.get("groups", []) if strategy_summary else []
    rerank_rows = rerank_summary.get("summary", []) if rerank_summary else []
    failure_rows = failure_summary.get("summary", []) if failure_summary else []

    if kb_rows:
        save_csv(table_dir / "kb_organization_summary.csv", kb_rows, fieldnames=list(kb_rows[0].keys()))
    if strategy_rows:
        save_csv(table_dir / "retrieval_strategy_summary.csv", strategy_rows, fieldnames=list(strategy_rows[0].keys()))
    if rerank_rows:
        save_csv(table_dir / "rerank_rank_change_summary.csv", rerank_rows, fieldnames=list(rerank_rows[0].keys()))
    if failure_rows:
        save_csv(table_dir / "failure_type_summary.csv", failure_rows, fieldnames=list(failure_rows[0].keys()))

    kb_fig = exp_path("figures", "kb_organization_hit_mrr.png")
    strategy_fig = exp_path("figures", "retrieval_strategy_hit_mrr.png")
    rerank_fig = exp_path("figures", "rerank_rank_change.png")

    kb_fig_ok = maybe_make_bar_chart(kb_rows, "group_name", ["hit_at_1", "hit_at_3", "mrr"], "KB Organization Retrieval Metrics", kb_fig)
    strategy_fig_ok = maybe_make_bar_chart(strategy_rows, "group_name", ["hit_at_1", "hit_at_3", "mrr"], "Retrieval Strategy Metrics", strategy_fig)
    rerank_fig_ok = maybe_make_bar_chart(rerank_rows, "category", ["count"], "Rerank Rank Change Categories", rerank_fig)

    report = "\n".join(
        [
            "# 6.3 汇总实验报告",
            "",
            "## 1. 实验目的",
            "",
            "- 汇总 6.3 医疗 QA 检索效果实验的关键结果。",
            "- 为后续生成论文中的结果表、图表和分析段落提供结构化输入。",
            "",
            "## 2. 数据来源",
            "",
            f"- 知识库组织方式结果目录：`{kb_dir}`" if kb_dir else "- 知识库组织方式结果目录：未找到",
            f"- 检索策略结果目录：`{strategy_dir}`" if strategy_dir else "- 检索策略结果目录：未找到",
            f"- Rerank 排名变化目录：`{rerank_dir}`" if rerank_dir else "- Rerank 排名变化目录：未找到",
            f"- 失败案例分析目录：`{failure_dir}`" if failure_dir else "- 失败案例分析目录：未找到",
            "",
            "## 3. 知识库组织方式结果",
            "",
            markdown_table(
                ["知识库", "Hit@1", "Hit@3", "Hit@5", "MRR", "Latency Mean", "Latency P95"],
                [[r["group_name"], r["hit_at_1"], r["hit_at_3"], r["hit_at_5"], r["mrr"], r["latency_mean_sec"], r["latency_p95_sec"]] for r in kb_rows]
                if kb_rows
                else [["无", "-", "-", "-", "-", "-", "-"]],
            ),
            "",
            "## 4. 检索策略结果",
            "",
            markdown_table(
                ["策略", "Hit@1", "Hit@3", "Hit@5", "MRR", "Latency Mean", "Latency P95"],
                [[r["group_name"], r["hit_at_1"], r["hit_at_3"], r["hit_at_5"], r["mrr"], r["latency_mean_sec"], r["latency_p95_sec"]] for r in strategy_rows]
                if strategy_rows
                else [["无", "-", "-", "-", "-", "-", "-"]],
            ),
            "",
            "## 5. Rerank 排名变化",
            "",
            markdown_table(
                ["类别", "数量", "比例"],
                [[r["category"], r["count"], r["ratio"]] for r in rerank_rows] if rerank_rows else [["无", 0, 0.0]],
            ),
            "",
            "## 6. 失败类型分布",
            "",
            markdown_table(
                ["失败类型", "数量", "比例"],
                [[r["failure_type"], r["count"], r["ratio"]] for r in failure_rows] if failure_rows else [["无", 0, 0.0]],
            ),
            "",
            "## 7. 初步观察",
            "",
            "- 该报告只给出结果汇总和初步观察，不直接写成论文正文。",
            "- 如果某个知识库的 question_id 解析依赖内容回推，则相关 Hit@K / MRR 结果需要在论文中单独说明可信度边界。",
            "- 如果 rerank 主要改善 Hit@1 和 MRR，而 Hit@5 基本不变，说明其主要价值在于排序前移而非召回扩展。",
            "",
            "## 8. 图表生成情况",
            "",
            f"- `kb_organization_hit_mrr.png`：{'已生成' if kb_fig_ok else '未生成'}",
            f"- `retrieval_strategy_hit_mrr.png`：{'已生成' if strategy_fig_ok else '未生成'}",
            f"- `rerank_rank_change.png`：{'已生成' if rerank_fig_ok else '未生成'}",
            "",
            "## 9. 需要人工确认的问题",
            "",
            "- `test2` 是否作为正式 baseline 纳入主表，取决于 question_id 回推的稳定性。",
            "- `test2_qa_question_preview` 若未正式构建，则当前 preview 组不能进入主实验。",
            "- 失败类型归类目前是启发式结果，代表案例建议人工复核后再进入论文。",
            "",
        ]
    )
    report_path = exp_path("reports", "6_3_summary_report.md")
    save_text(report_path, report)
    print(f"[DONE] 已输出汇总报告：{report_path}")


if __name__ == "__main__":
    main()
