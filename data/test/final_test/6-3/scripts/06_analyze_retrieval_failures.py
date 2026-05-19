# -*- coding: utf-8 -*-
"""
本脚本用于读取检索实验的 details.jsonl，筛选失败样本并生成失败案例分析报告。
输入文件：03 或 04 脚本输出的 details.jsonl。
输出文件：outputs/failure_analysis/{run_time}/failure_cases.jsonl、failure_summary.json，reports/failure_analysis_report_{run_time}.md。
是否会构建知识库：不会。
是否会调用模型：不会。
是否会改变状态：不会，只分析已有实验输出。
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List

from common import exp_path, find_latest_output_dir, markdown_table, project_path, save_json, save_jsonl, save_text


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze retrieval failure cases from details.jsonl.")
    parser.add_argument("--details-file", default="")
    return parser.parse_args()


def resolve_details_file(arg_value: str) -> Path:
    if arg_value:
        path = Path(arg_value)
        return path if path.is_absolute() else project_path(str(path))
    for base_name in ["kb_organization", "retrieval_strategies"]:
        latest = find_latest_output_dir(exp_path("outputs", base_name))
        if latest and (latest / "details.jsonl").exists():
            return latest / "details.jsonl"
    raise FileNotFoundError("未找到可分析的 details.jsonl，请使用 --details-file 指定。")


def char_overlap(a: str, b: str) -> float:
    aset = set(str(a or ""))
    bset = set(str(b or ""))
    if not aset or not bset:
        return 0.0
    return len(aset & bset) / len(aset | bset)


def classify_failure(row: Dict[str, Any]) -> str:
    top_results = row.get("top_k_results") or []
    if not top_results:
        return "无检索结果"
    if all(not item.get("question_id") for item in top_results):
        return "metadata 缺失导致无法判断命中"

    query = str(row.get("query") or "")
    overlaps = [char_overlap(query, item.get("content_preview", "")) for item in top_results]
    best_overlap = max(overlaps) if overlaps else 0.0

    if best_overlap < 0.15:
        return "问题表达差异较大"
    if any(float(item.get("bm25_score", 0.0)) > float(item.get("dense_score", 0.0)) + 0.3 for item in top_results):
        return "关键词匹配过强"
    if any(float(item.get("dense_score", 0.0)) > float(item.get("bm25_score", 0.0)) + 0.3 for item in top_results):
        return "向量匹配过泛"
    if any(int((item.get("metadata") or {}).get("answer_count", 0) or 0) >= 5 for item in top_results):
        return "多答案噪声"
    if best_overlap >= 0.35:
        return "相似疾病或症状干扰"
    return "需要人工复核"


def main() -> None:
    args = parse_args()
    details_path = resolve_details_file(args.details_file)
    run_time = time.strftime("%Y%m%d_%H%M%S")
    out_dir = exp_path("outputs", "failure_analysis", run_time)
    out_dir.mkdir(parents=True, exist_ok=True)

    failures: List[Dict[str, Any]] = []
    with details_path.open("r", encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if int(row.get("hit_at_5", 0)) == 1:
                continue
            failure_type = classify_failure(row)
            failures.append(
                {
                    "sample_id": row.get("sample_id"),
                    "question_id": row.get("question_id"),
                    "query": row.get("query"),
                    "group": row.get("kb_name") or row.get("strategy"),
                    "failure_type": failure_type,
                    "top_k_results": row.get("top_k_results") or [],
                }
            )

    counter: Counter = Counter(item["failure_type"] for item in failures)
    grouped_cases: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for item in failures:
        grouped_cases[item["failure_type"]].append(item)

    summary_rows = [{"failure_type": key, "count": value, "ratio": round(value / len(failures), 6) if failures else 0.0} for key, value in counter.items()]
    save_jsonl(out_dir / "failure_cases.jsonl", failures)
    save_json(out_dir / "failure_summary.json", {"details_file": str(details_path), "summary": summary_rows})

    case_sections: List[str] = []
    for failure_type, items in grouped_cases.items():
        case_sections.append(f"### {failure_type}")
        case_sections.append("")
        case_sections.append("```json")
        case_sections.append(json.dumps(items[:2], ensure_ascii=False, indent=2))
        case_sections.append("```")
        case_sections.append("")

    report = "\n".join(
        [
            f"# 6.3 检索失败案例分析报告（{run_time}）",
            "",
            f"- 输入文件：`{details_path}`",
            f"- 失败样本数：{len(failures)}",
            "",
            "## 1. 失败类型分布",
            "",
            markdown_table(
                ["失败类型", "数量", "比例"],
                [[row["failure_type"], row["count"], row["ratio"]] for row in summary_rows] if summary_rows else [["无失败样本", 0, 0.0]],
            ),
            "",
            "## 2. 代表案例",
            "",
            *case_sections,
            "## 3. 对后续实验的启发",
            "",
            "- 若失败集中在表达差异较大样本，可优先安排自反思与改写检索实验。",
            "- 若失败集中在相似疾病干扰样本，可重点观察图谱增强是否有帮助。",
            "- 若失败集中在 metadata 缺失，则需优先补齐 question_id 标注或建立稳定映射。",
            "",
        ]
    )
    report_path = exp_path("reports", f"failure_analysis_report_{run_time}.md")
    save_text(report_path, report)
    print(f"[DONE] 已输出失败案例分析：{out_dir} 和 {report_path}")


if __name__ == "__main__":
    main()
