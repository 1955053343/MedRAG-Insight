# -*- coding: utf-8 -*-
"""
脚本用途：
从 6.6 回答质量实验结果中导出典型案例，供论文写作与人工分析使用。
输入文件：
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/answer_quality_metrics_details.jsonl
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/llm_judge_details.jsonl（若存在）
输出文件：
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/answer_quality_case_examples.jsonl
- data/test/final_test/6-6/reports/answer_quality_case_report_{run_time}.md
是否调用大语言模型：
- 不调用
是否调用图谱：
- 不直接调用；只读取已有 graph_context 结果
是否高成本：
- 否
是否会改变系统状态：
- 不会；仅在 6-6 目录下输出案例分析材料
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[5]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common_answer_quality import (
    EXP_ROOT,
    detect_group_names,
    load_eval_rows,
    resolve_latest_answer_quality_run,
    save_jsonl,
    save_text,
    shorten,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="导出 6.6 回答质量典型案例")
    parser.add_argument("--run-dir", type=str, default="", help="指定 answer_quality 输出目录")
    parser.add_argument("--latest", action="store_true", help="使用最新输出目录")
    return parser.parse_args()


def build_pivot(rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Dict[str, Any]]]:
    pivot: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(dict)
    for row in rows:
        pivot[str(row.get("sample_id"))][str(row.get("group_name"))] = row
    return pivot


def pick_positive_delta(
    pivot: Dict[str, Dict[str, Dict[str, Any]]],
    target_group: str,
    base_group: str = "basic_rag",
    limit: int = 3,
) -> List[Dict[str, Any]]:
    scored = []
    for sample_id, group_map in pivot.items():
        base = group_map.get(base_group)
        target = group_map.get(target_group)
        if not base or not target:
            continue
        delta = float(target.get("answer_similarity") or 0.0) - float(base.get("answer_similarity") or 0.0)
        if delta > 0:
            scored.append((delta, sample_id, group_map))
    scored.sort(reverse=True, key=lambda x: x[0])
    return [build_case_record(group_map, sample_id, f"{target_group}_improved") for _, sample_id, group_map in scored[:limit]]


def pick_negative_delta(
    pivot: Dict[str, Dict[str, Dict[str, Any]]],
    enhanced_groups: List[str],
    base_group: str = "basic_rag",
    limit: int = 3,
) -> List[Dict[str, Any]]:
    scored = []
    for sample_id, group_map in pivot.items():
        base = group_map.get(base_group)
        if not base:
            continue
        base_score = float(base.get("answer_similarity") or 0.0)
        for group_name in enhanced_groups:
            row = group_map.get(group_name)
            if not row:
                continue
            delta = float(row.get("answer_similarity") or 0.0) - base_score
            if delta < 0:
                scored.append((delta, sample_id, group_name, group_map))
    scored.sort(key=lambda x: x[0])
    return [build_case_record(group_map, sample_id, f"{group_name}_worse") for delta, sample_id, group_name, group_map in scored[:limit]]


def pick_full_rag_cases(
    pivot: Dict[str, Dict[str, Dict[str, Any]]],
    limit: int = 3,
) -> List[Dict[str, Any]]:
    scored = []
    for sample_id, group_map in pivot.items():
        row = group_map.get("full_rag")
        if not row:
            continue
        scored.append((float(row.get("answer_similarity") or 0.0), sample_id, group_map))
    if not scored:
        return []
    scored.sort(reverse=True, key=lambda x: x[0])
    best = [build_case_record(group_map, sample_id, "full_rag_best") for _, sample_id, group_map in scored[: min(limit, len(scored))]]
    worst = [build_case_record(group_map, sample_id, "full_rag_worst") for _, sample_id, group_map in scored[-min(limit, len(scored)):]]
    return best + worst


def build_case_record(group_map: Dict[str, Dict[str, Any]], sample_id: str, category: str) -> Dict[str, Any]:
    first = next(iter(group_map.values()))
    return {
        "category": category,
        "sample_id": sample_id,
        "query": first.get("query"),
        "subset": first.get("subset"),
        "gold_question_id": first.get("gold_question_id"),
        "reference_answers_preview": [shorten(x, 120) for x in (first.get("answers") or [])[:3]],
        "group_answers": {
            group_name: {
                "answer_preview": shorten(row.get("answer_clean") or "", 220),
                "answer_similarity": row.get("answer_similarity"),
                "rouge_l": row.get("rouge_l"),
                "answer_char_f1": row.get("answer_char_f1"),
                "judge_label": row.get("judge_label"),
                "source_documents_preview": [shorten(x, 120) for x in (row.get("source_documents") or [])[:3]],
                "graph_context_preview": shorten(row.get("graph_context") or "", 220),
                "reflection_trace_summary": shorten(json.dumps(row.get("reflection_trace") or {}, ensure_ascii=False), 220),
            }
            for group_name, row in sorted(group_map.items())
        },
        "observation": "",
    }


def attach_judge(rows: List[Dict[str, Any]], judge_rows: List[Dict[str, Any]]) -> None:
    judge_map = {(str(r.get("sample_id")), str(r.get("group_name"))): r for r in judge_rows}
    for row in rows:
        key = (str(row.get("sample_id")), str(row.get("group_name")))
        judge = judge_map.get(key)
        if judge:
            row["judge_label"] = judge.get("judge_label")
            row["judge_score"] = judge.get("judge_score")


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_answer_quality_run(args.run_dir if args.run_dir else None)
    metrics_path = run_dir / "answer_quality_metrics_details.jsonl"
    if not metrics_path.exists():
        raise FileNotFoundError(f"未找到回答质量指标明细：{metrics_path}")
    metric_rows = load_eval_rows(metrics_path)
    judge_path = run_dir / "llm_judge_details.jsonl"
    judge_rows = load_eval_rows(judge_path) if judge_path.exists() else []
    attach_judge(metric_rows, judge_rows)

    pivot = build_pivot(metric_rows)
    cases: List[Dict[str, Any]] = []
    cases.extend(pick_positive_delta(pivot, "rag_graph", limit=3))
    cases.extend(pick_positive_delta(pivot, "rag_reflection", limit=3))
    cases.extend(pick_positive_delta(pivot, "rag_rerank", limit=3))
    cases.extend(pick_full_rag_cases(pivot, limit=2))
    cases.extend(pick_negative_delta(pivot, ["rag_rerank", "rag_graph", "rag_reflection", "full_rag"], limit=3))

    out_jsonl = run_dir / "answer_quality_case_examples.jsonl"
    out_md = EXP_ROOT / "reports" / f"answer_quality_case_report_{run_dir.name}.md"
    save_jsonl(out_jsonl, cases)

    md = []
    md.append("# 6.6 典型案例报告")
    md.append("")
    if not cases:
        md.append("- 当前未找到满足筛选条件的典型案例。")
    else:
        for case in cases:
            md.append(f"## {case['category']} | {case['sample_id']}")
            md.append("")
            md.append(f"- subset: `{case.get('subset')}`")
            md.append(f"- gold_question_id: `{case.get('gold_question_id')}`")
            md.append(f"- query: {case.get('query')}")
            md.append(f"- reference answers: {json.dumps(case.get('reference_answers_preview') or [], ensure_ascii=False)}")
            md.append("")
            for group_name, info in case["group_answers"].items():
                md.append(f"- `{group_name}`")
                md.append(f"  - answer: {info.get('answer_preview')}")
                md.append(f"  - similarity: {info.get('answer_similarity')}")
                md.append(f"  - rouge_l: {info.get('rouge_l')}")
                md.append(f"  - char_f1: {info.get('answer_char_f1')}")
                if info.get("judge_label"):
                    md.append(f"  - judge: {info.get('judge_label')}")
            md.append("")
    save_text(out_md, "\n".join(md) + "\n")

    print(f"[DONE] 已导出回答质量案例：{out_jsonl}、{out_md}")


if __name__ == "__main__":
    main()
