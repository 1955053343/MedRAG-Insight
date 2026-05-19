# -*- coding: utf-8 -*-
"""
本脚本用于从 6.4 自反思实验 trace 中筛选典型案例，供论文 6.4.4 进行案例展示。
输入文件：outputs/reflection_eval/{run_time}/details.jsonl、trace_details.jsonl。
输出文件：reflection_case_examples.jsonl、reflection_case_report_{run_time}.md。
是否调用大模型：不会。
是否会修改知识库 / 向量库 / Neo4j：不会。
是否高成本：否。
推荐运行方式：
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
python data/test/final_test/6-4/scripts/04_export_reflection_cases.py --latest
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

from common_reflection import load_jsonl, markdown_table, resolve_latest_reflection_run, save_jsonl, save_text, safe_float, safe_int, shorten


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export representative reflection cases.")
    parser.add_argument("--run-dir", default="")
    parser.add_argument("--latest", action="store_true")
    return parser.parse_args()


def build_trace_index(trace_rows: Sequence[Dict[str, Any]]) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    index: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for row in trace_rows:
        key = (str(row.get("group_name") or ""), str(row.get("sample_id") or ""))
        index[key].append(row)
    for rows in index.values():
        rows.sort(key=lambda x: safe_int(x.get("round_index"), 0))
    return index


def build_case_row(detail: Dict[str, Any], rounds: Sequence[Dict[str, Any]], case_type: str) -> Dict[str, Any]:
    return {
        "case_type": case_type,
        "sample_id": detail.get("sample_id"),
        "subset": detail.get("subset"),
        "group_name": detail.get("group_name"),
        "base_strategy": detail.get("base_strategy"),
        "query": detail.get("query"),
        "gold_question_id": detail.get("gold_question_id"),
        "initial_hit_at_1": detail.get("initial_hit_at_1"),
        "final_hit_at_1": detail.get("final_hit_at_1"),
        "initial_top1_question_id": detail.get("initial_top_k_results", [{}])[0].get("question_id", "") if detail.get("initial_top_k_results") else "",
        "final_top1_question_id": detail.get("final_top_k_results", [{}])[0].get("question_id", "") if detail.get("final_top_k_results") else "",
        "score_first": detail.get("score_first"),
        "score_best": detail.get("score_best"),
        "score_improvement": detail.get("score_improvement"),
        "round_count": detail.get("round_count"),
        "rewrite_count": detail.get("rewrite_count"),
        "rounds": [
            {
                "round_index": row.get("round_index"),
                "query": row.get("query"),
                "eval_score": row.get("eval_score"),
                "top1_question_id": (row.get("top_k_results") or [{}])[0].get("question_id", "") if row.get("top_k_results") else "",
                "top1_preview": (row.get("top_k_results") or [{}])[0].get("content_preview", "") if row.get("top_k_results") else "",
                "hit_at_1": row.get("hit_at_1"),
                "rewrite_query": row.get("rewrite_query"),
                "stop_reason": row.get("stop_reason"),
            }
            for row in rounds
        ],
        "short_analysis": build_short_analysis(detail, rounds, case_type),
    }


def build_short_analysis(detail: Dict[str, Any], rounds: Sequence[Dict[str, Any]], case_type: str) -> str:
    if case_type == "success_recovered":
        return "初始 Top1 未命中，但通过后续评价与改写使正确问题提升到首位，适合展示自反思的正向修正能力。"
    if case_type == "still_failed":
        return "初始检索与后续自反思均未将 gold question 提升到 Top1，说明当前样本更适合用于分析表达差异或相似问题竞争。"
    return "初始检索正确，但后续自反思后 Top1 退化，适合分析过度改写或重排带来的负面影响。"


def pick_cases(rows: Sequence[Dict[str, Any]], *, case_type: str, limit: int = 4) -> List[Dict[str, Any]]:
    if case_type == "success_recovered":
        filtered = [x for x in rows if safe_int(x.get("initial_hit_at_1")) == 0 and safe_int(x.get("final_hit_at_1")) == 1]
        filtered.sort(key=lambda x: (safe_float(x.get("score_improvement")), safe_int(x.get("round_count"))), reverse=True)
    elif case_type == "still_failed":
        filtered = [x for x in rows if safe_int(x.get("initial_hit_at_1")) == 0 and safe_int(x.get("final_hit_at_1")) == 0]
        filtered.sort(key=lambda x: (safe_float(x.get("score_best")), -safe_float(x.get("final_rr"))), reverse=True)
    else:
        filtered = [x for x in rows if safe_int(x.get("initial_hit_at_1")) == 1 and safe_int(x.get("final_hit_at_1")) == 0]
        filtered.sort(key=lambda x: (safe_float(x.get("score_improvement")), -safe_int(x.get("round_count"))))
    return filtered[:limit]


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_reflection_run(args.run_dir if args.run_dir else None) if (args.latest or args.run_dir) else resolve_latest_reflection_run()
    detail_rows = [row for row in load_jsonl(run_dir / "details.jsonl") if not row.get("error") and not row.get("skipped")]
    trace_rows = load_jsonl(run_dir / "trace_details.jsonl")
    trace_index = build_trace_index(trace_rows)

    picked = []
    for case_type in ("success_recovered", "still_failed", "degraded"):
        chosen = pick_cases(detail_rows, case_type=case_type, limit=4)
        for detail in chosen:
            rounds = trace_index.get((str(detail.get("group_name") or ""), str(detail.get("sample_id") or "")), [])
            picked.append(build_case_row(detail, rounds, case_type))

    output_jsonl = run_dir / "reflection_case_examples.jsonl"
    save_jsonl(output_jsonl, picked)

    report_lines: List[str] = []
    report_lines.append("# 6.4 自反思轨迹案例报告")
    report_lines.append("")
    counts = defaultdict(int)
    for row in picked:
        counts[row["case_type"]] += 1
    report_lines.append(
        markdown_table(
            ["case_type", "count"],
            [[key, counts[key]] for key in ["success_recovered", "still_failed", "degraded"]],
        )
    )
    report_lines.append("")
    for case_type in ["success_recovered", "still_failed", "degraded"]:
        report_lines.append(f"## {case_type}")
        report_lines.append("")
        for row in [x for x in picked if x["case_type"] == case_type]:
            report_lines.append(f"### {row['sample_id']} | {row['group_name']}")
            report_lines.append(f"- query: {row['query']}")
            report_lines.append(f"- gold_question_id: {row['gold_question_id']}")
            report_lines.append(f"- initial_top1: {row['initial_top1_question_id']}")
            report_lines.append(f"- final_top1: {row['final_top1_question_id']}")
            report_lines.append(f"- score_first / score_best: {row['score_first']} / {row['score_best']}")
            report_lines.append(f"- analysis: {row['short_analysis']}")
            report_lines.append("")
            report_lines.append(
                markdown_table(
                    ["round", "query", "score", "top1_qid", "hit1", "rewrite_query", "stop_reason"],
                    [
                        [
                            item["round_index"],
                            shorten(item["query"], 60),
                            item["eval_score"],
                            item["top1_question_id"],
                            item["hit_at_1"],
                            shorten(item["rewrite_query"], 50),
                            item["stop_reason"],
                        ]
                        for item in row["rounds"]
                    ],
                )
            )
            report_lines.append("")

    report_path = run_dir.parents[2] / "reports" / f"reflection_case_report_{run_dir.name}.md"
    save_text(report_path, "\n".join(report_lines))
    print(f"[DONE] 已输出自反思案例：{output_jsonl} 和 {report_path}")


if __name__ == "__main__":
    main()
