# -*- coding: utf-8 -*-
"""
本脚本用于导出 6.5“图谱增强前后检索效果对比实验”的典型案例。
输入文件：
- outputs/graph_eval/{run}/details.jsonl
- outputs/graph_eval/{run}/trace_details.jsonl
输出文件：
- outputs/graph_eval/{run}/graph_case_examples.jsonl
- reports/graph_case_report_{run}.md
是否调用大模型：不会。
是否会修改知识库 / 向量库 / Neo4j：不会。
"""

from __future__ import annotations

import argparse
from typing import Any, Dict, List

from common_graph import load_jsonl, resolve_latest_graph_run, save_jsonl, save_text, shorten


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export 6.5 graph retrieval case examples.")
    parser.add_argument("--run-dir", default="", help="Explicit graph_eval output dir.")
    parser.add_argument("--latest", action="store_true", help="Use latest run dir.")
    return parser.parse_args()


def pair_rows(details: List[Dict[str, Any]]) -> Dict[str, Dict[str, Dict[str, Any]]]:
    out: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for row in details:
        sample_id = str(row.get("sample_id") or "")
        if not sample_id:
            continue
        out.setdefault(sample_id, {})[str(row.get("group_name") or "")] = row
    return out


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_graph_run(args.run_dir if not args.latest else None)
    details = load_jsonl(run_dir / "details.jsonl")
    paired = pair_rows(details)

    success: List[Dict[str, Any]] = []
    unchanged: List[Dict[str, Any]] = []
    degraded: List[Dict[str, Any]] = []

    for sample_id, item in paired.items():
        base = item.get("hybrid_base")
        graph = item.get("hybrid_graph")
        if not base or not graph:
            continue
        case = {
            "sample_id": sample_id,
            "subset": graph.get("subset"),
            "query": graph.get("query"),
            "gold_question_id": graph.get("gold_question_id"),
            "hybrid_top1_question_id": base.get("top1_question_id"),
            "hybrid_graph_top1_question_id": graph.get("top1_question_id"),
            "hybrid_top_k_results": base.get("top_k_results"),
            "hybrid_graph_top_k_results": graph.get("top_k_results"),
            "graph_context_available": graph.get("graph_context_available"),
            "graph_context_chars": graph.get("graph_context_chars"),
            "graph_trace_summary": graph.get("graph_trace_summary"),
            "hybrid_hit_at_1": base.get("hit_at_1"),
            "hybrid_graph_hit_at_1": graph.get("hit_at_1"),
        }
        if int(base.get("hit_at_1") or 0) == 0 and int(graph.get("hit_at_1") or 0) == 1:
            case["case_type"] = "recovered"
            success.append(case)
        elif int(base.get("hit_at_1") or 0) == 1 and int(graph.get("hit_at_1") or 0) == 0:
            case["case_type"] = "degraded"
            degraded.append(case)
        elif int(base.get("hit_at_1") or 0) == int(graph.get("hit_at_1") or 0) and bool(graph.get("graph_context_available")):
            case["case_type"] = "unchanged_with_graph_context"
            unchanged.append(case)

    selected = success[:5] + unchanged[:5] + degraded[:5]
    output_path = run_dir / "graph_case_examples.jsonl"
    save_jsonl(output_path, selected)

    lines = [
        "# 6.5 图谱增强典型案例报告",
        "",
        f"- 运行目录：`{run_dir}`",
        f"- 成功修正案例数：{len(success)}",
        f"- 无明显变化但有图谱上下文案例数：{len(unchanged)}",
        f"- 退化案例数：{len(degraded)}",
        "",
    ]
    for case in selected:
        lines.extend(
            [
                f"## {case['case_type']} | {case['sample_id']}",
                "",
                f"- subset: `{case['subset']}`",
                f"- query: {case['query']}",
                f"- gold_question_id: `{case['gold_question_id']}`",
                f"- hybrid Top1: `{case['hybrid_top1_question_id']}`",
                f"- hybrid_graph Top1: `{case['hybrid_graph_top1_question_id']}`",
                f"- graph_context_available: `{case['graph_context_available']}` | chars=`{case['graph_context_chars']}`",
                f"- graph_trace_summary: `{case['graph_trace_summary']}`",
                f"- hybrid Top1 preview: {shorten((case['hybrid_top_k_results'] or [{}])[0].get('content_preview', ''), 120) if case['hybrid_top_k_results'] else ''}",
                f"- hybrid_graph Top1 preview: {shorten((case['hybrid_graph_top_k_results'] or [{}])[0].get('content_preview', ''), 120) if case['hybrid_graph_top_k_results'] else ''}",
                "",
            ]
        )

    report_path = run_dir.parent.parent / "reports" / f"graph_case_report_{run_dir.name}.md"
    save_text(report_path, "\n".join(lines))
    print(f"[DONE] 已输出图谱增强典型案例：{report_path}")


if __name__ == "__main__":
    main()
