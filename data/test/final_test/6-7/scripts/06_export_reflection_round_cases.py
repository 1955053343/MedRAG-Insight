# -*- coding: utf-8 -*-
"""
脚本用途：
从 6.7 单组固定三轮实验结果中导出典型案例，重点比较第 1/2/3 轮是否带来回答改善。
输入文件：
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/answer_quality_metrics_details.jsonl
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/llm_judge_details.jsonl（若存在）
输出文件：
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/reflection_round_case_examples.jsonl
- data/test/final_test/6-7/reports/reflection_round_case_report_{run_time}.md
是否调用大语言模型：
- 不调用
是否调用图谱：
- 不直接调用；仅读取已有 graph_context 结果
是否高成本：
- 否
是否会改变系统状态：
- 不会；仅在 6-7 目录下输出案例材料
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from typing import Any, Dict, List

from common_reflection_round import (
    EXP_ROOT,
    load_eval_rows,
    resolve_latest_reflection_round_run,
    save_jsonl,
    save_text,
    shorten,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="导出 6.7 固定三轮典型案例")
    parser.add_argument("--run-dir", type=str, default="", help="指定 reflection_round 输出目录")
    parser.add_argument("--latest", action="store_true", help="使用最新输出目录")
    return parser.parse_args()


def build_pivot(rows: List[Dict[str, Any]]) -> Dict[str, Dict[int, Dict[str, Any]]]:
    pivot: Dict[str, Dict[int, Dict[str, Any]]] = defaultdict(dict)
    for row in rows:
        pivot[str(row.get("sample_id"))][int(row.get("round_index") or 0)] = row
    return pivot


def attach_judge(rows: List[Dict[str, Any]], judge_rows: List[Dict[str, Any]]) -> None:
    judge_map = {(str(r.get("sample_id")), int(r.get("round_index") or 0)): r for r in judge_rows}
    for row in rows:
        judge = judge_map.get((str(row.get("sample_id")), int(row.get("round_index") or 0)))
        if judge:
            row["judge_label"] = judge.get("judge_label")
            row["judge_score"] = judge.get("judge_score")


def build_case_record(round_map: Dict[int, Dict[str, Any]], sample_id: str, category: str) -> Dict[str, Any]:
    first = next(iter(round_map.values()))
    return {
        "category": category,
        "sample_id": sample_id,
        "query": first.get("query"),
        "subset": first.get("subset"),
        "gold_question_id": first.get("gold_question_id"),
        "reference_answers_preview": [shorten(x, 120) for x in (first.get("answers") or [])[:3]],
        "round_answers": {
            f"round_{round_index}": {
                "answer_preview": shorten(row.get("answer_clean") or "", 220),
                "answer_similarity": row.get("answer_similarity"),
                "rouge_l": row.get("rouge_l"),
                "answer_char_f1": row.get("answer_char_f1"),
                "judge_label": row.get("judge_label"),
                "graph_context_preview": shorten(row.get("graph_context") or "", 220),
                "reflection_trace_summary": shorten(json.dumps(row.get("reflection_trace") or {}, ensure_ascii=False), 220),
            }
            for round_index, row in sorted(round_map.items())
        },
        "observation": "",
    }


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_reflection_round_run(args.run_dir if args.run_dir else None)
    metrics_rows = load_eval_rows(run_dir / "answer_quality_metrics_details.jsonl")
    judge_rows = load_eval_rows(run_dir / "llm_judge_details.jsonl") if (run_dir / "llm_judge_details.jsonl").exists() else []
    attach_judge(metrics_rows, judge_rows)
    pivot = build_pivot(metrics_rows)

    r2_improved: List[tuple] = []
    r3_improved: List[tuple] = []
    graph_cases: List[tuple] = []
    for sample_id, round_map in pivot.items():
        r1 = round_map.get(1)
        r2 = round_map.get(2)
        r3 = round_map.get(3)
        if r1 and r2:
            delta = float(r2.get("answer_similarity") or 0.0) - float(r1.get("answer_similarity") or 0.0)
            if delta > 0:
                r2_improved.append((delta, sample_id, round_map))
        if r1 and r3:
            delta = float(r3.get("answer_similarity") or 0.0) - float(r1.get("answer_similarity") or 0.0)
            if delta > 0:
                r3_improved.append((delta, sample_id, round_map))
        if any(str((row.get("graph_context") or "")).strip() for row in round_map.values()):
            score = max(float(row.get("answer_similarity") or 0.0) for row in round_map.values())
            graph_cases.append((score, sample_id, round_map))

    r2_improved.sort(reverse=True, key=lambda x: x[0])
    r3_improved.sort(reverse=True, key=lambda x: x[0])
    graph_cases.sort(reverse=True, key=lambda x: x[0])

    cases: List[Dict[str, Any]] = []
    cases.extend(build_case_record(round_map, sample_id, "round2_improved_over_round1") for _, sample_id, round_map in r2_improved[:3])
    cases.extend(build_case_record(round_map, sample_id, "round3_improved_over_round1") for _, sample_id, round_map in r3_improved[:3])
    cases.extend(build_case_record(round_map, sample_id, "graph_triggered_case") for _, sample_id, round_map in graph_cases[:3])

    out_jsonl = run_dir / "reflection_round_case_examples.jsonl"
    out_md = EXP_ROOT / "reports" / f"reflection_round_case_report_{run_dir.name}.md"
    save_jsonl(out_jsonl, cases)
    lines = ["# 6.7 固定三轮典型案例报告", ""]
    if not cases:
        lines.append("- 当前未找到满足筛选条件的典型案例。")
    else:
        for case in cases:
            lines.append(f"## {case['category']} | {case['sample_id']}")
            lines.append("")
            lines.append(f"- query: {case.get('query')}")
            for round_name, info in case["round_answers"].items():
                lines.append(f"- `{round_name}`: sim={info.get('answer_similarity')} | answer={info.get('answer_preview')}")
            lines.append("")
    save_text(out_md, "\n".join(lines) + "\n")
    print(f"[DONE] 已导出 6.7 典型案例：{out_jsonl}、{out_md}")


if __name__ == "__main__":
    main()
