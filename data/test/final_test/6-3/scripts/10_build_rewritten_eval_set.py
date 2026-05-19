# -*- coding: utf-8 -*-
"""
本脚本用于将“人工/半人工改写结果”的校验产物组装为最终可直接用于 6.3 检索实验的改写测试集。

输入文件：
1. 原始检索测试集，例如：
   - outputs/eval_sets/qa_retrieval_debug_50.jsonl
   - outputs/eval_sets/qa_retrieval_formal_500.jsonl
2. 校验后的改写结果，例如：
   - outputs/rewrite_results/validated/<dataset_tag>/validated_results.jsonl

输出文件：
1. outputs/eval_sets/<dataset_tag>_rewritten.jsonl
2. outputs/eval_sets/<dataset_tag>_rewritten.csv
3. outputs/rewrite_results/final/<dataset_tag>/build_summary.json
4. reports/rewrite_eval_set_build_<dataset_tag>.md

是否会构建知识库：不会。
是否会调用模型：不会。
是否会改变状态：不会修改业务代码、不会重建知识库；只会在 data/test/final_test/6-3 下生成最终改写测试集与报告。
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Set

from common import exp_path, load_jsonl, markdown_table, now_str, save_csv, save_json, save_jsonl, save_text


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build final rewritten QA retrieval eval set from validated rewrite results.")
    parser.add_argument(
        "--eval-set",
        default=str(exp_path("outputs", "eval_sets", "qa_retrieval_debug_50.jsonl")),
        help="原始检索测试集。",
    )
    parser.add_argument(
        "--validated",
        default="",
        help="校验后的改写结果文件。为空时自动推断为 outputs/rewrite_results/validated/<dataset_tag>/validated_results.jsonl",
    )
    parser.add_argument(
        "--dataset-tag",
        default="",
        help="数据集标签。为空时根据 eval_set 文件名自动生成。",
    )
    parser.add_argument(
        "--include-statuses",
        default="pass",
        help="允许进入最终测试集的状态，逗号分隔。默认仅包含 pass；如需纳入人工复核后的结果，可传 pass,needs_review。",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    eval_path = Path(args.eval_set)
    if not eval_path.is_absolute():
        eval_path = eval_path.resolve()
    source_rows = load_jsonl(eval_path)
    if not source_rows:
        raise RuntimeError(f"空测试集：{eval_path}")

    dataset_tag = args.dataset_tag.strip() or eval_path.stem
    validated_path = Path(args.validated) if args.validated else exp_path(
        "outputs", "rewrite_results", "validated", dataset_tag, "validated_results.jsonl"
    )
    if not validated_path.is_absolute():
        validated_path = validated_path.resolve()
    if not validated_path.exists():
        raise RuntimeError(f"校验结果文件不存在：{validated_path}")

    include_statuses: Set[str] = {part.strip() for part in args.include_statuses.split(",") if part.strip()}
    validated_rows = load_jsonl(validated_path)
    source_by_sample = {str(row["sample_id"]): row for row in source_rows}

    print(
        f"[START] 组装最终改写测试集 | dataset={dataset_tag} | source_samples={len(source_rows)} | validated_records={len(validated_rows)} | include={sorted(include_statuses)}"
    )

    final_rows: List[Dict[str, Any]] = []
    dropped_rows: List[Dict[str, Any]] = []
    seen_sample_ids: Set[str] = set()

    for idx, row in enumerate(validated_rows, start=1):
        sample_id = str(row.get("sample_id", "")).strip()
        status = str(row.get("status", "")).strip()

        if sample_id in seen_sample_ids:
            continue

        if status not in include_statuses:
            dropped_rows.append(
                {
                    "sample_id": sample_id,
                    "status": status,
                    "issues": row.get("issues", []),
                }
            )
            continue

        if sample_id not in source_by_sample:
            dropped_rows.append(
                {
                    "sample_id": sample_id,
                    "status": "missing_source",
                    "issues": ["sample_not_found_in_source_eval_set"],
                }
            )
            continue

        source_row = source_by_sample[sample_id]
        final_rows.append(
            {
                "sample_id": sample_id,
                "question_id": str(source_row["question_id"]),
                "question": str(row["rewritten_question"]).strip(),
                "answers": source_row.get("answers", []),
                "answer_count": source_row.get("answer_count", 0),
                "sample_source": f"{source_row.get('sample_source', 'unknown')}|rewritten",
                "original_question": str(source_row["question"]),
                "original_question_id": str(source_row["question_id"]),
                "rewritten_question": str(row["rewritten_question"]).strip(),
                "rewrite_type": str(row.get("rewrite_type", "")).strip(),
                "rewrite_source": str(row.get("rewrite_source", "")).strip(),
                "validation_status": status,
                "validation_issues": row.get("issues", []),
            }
        )
        seen_sample_ids.add(sample_id)

        if idx % 20 == 0 or idx == len(validated_rows):
            print(f"[PROGRESS] processed={idx}/{len(validated_rows)} | final_rows={len(final_rows)}")

    final_eval_jsonl = exp_path("outputs", "eval_sets", f"{dataset_tag}_rewritten.jsonl")
    final_eval_csv = exp_path("outputs", "eval_sets", f"{dataset_tag}_rewritten.csv")
    summary_json = exp_path("outputs", "rewrite_results", "final", dataset_tag, "build_summary.json")

    save_jsonl(final_eval_jsonl, final_rows)
    save_csv(
        final_eval_csv,
        final_rows,
        fieldnames=[
            "sample_id",
            "question_id",
            "question",
            "answer_count",
            "rewrite_type",
            "rewrite_source",
            "validation_status",
            "original_question",
        ],
    )

    rewrite_type_counter = Counter(row.get("rewrite_type", "") for row in final_rows)
    summary = {
        "dataset_tag": dataset_tag,
        "source_eval_set": str(eval_path),
        "validated_input": str(validated_path),
        "include_statuses": sorted(include_statuses),
        "source_sample_count": len(source_rows),
        "validated_record_count": len(validated_rows),
        "final_sample_count": len(final_rows),
        "dropped_sample_count": len(dropped_rows),
        "rewrite_type_counts": dict(rewrite_type_counter),
        "generated_at": now_str(),
    }
    save_json(summary_json, summary)

    report = "\n".join(
        [
            f"# 最终改写测试集构建报告：{dataset_tag}",
            "",
            f"- 原始测试集：`{eval_path}`",
            f"- 校验结果文件：`{validated_path}`",
            f"- 允许纳入状态：`{', '.join(sorted(include_statuses))}`",
            f"- 原始样本数：{len(source_rows)}",
            f"- 校验记录数：{len(validated_rows)}",
            f"- 最终样本数：{len(final_rows)}",
            f"- 剔除样本数：{len(dropped_rows)}",
            "",
            "## 改写类型分布",
            "",
            markdown_table(
                ["改写类型", "数量"],
                [[k or "(empty)", v] for k, v in sorted(rewrite_type_counter.items())] or [["无", 0]],
            ),
            "",
            "## 输出文件",
            "",
            markdown_table(
                ["文件", "说明"],
                [
                    [final_eval_jsonl.name, "最终改写测试集 JSONL，可直接用于后续检索评测"],
                    [final_eval_csv.name, "最终改写测试集 CSV，便于人工查看"],
                    [summary_json.name, "构建摘要 JSON"],
                ],
            ),
            "",
            "## 说明",
            "",
            "1. 最终测试集中的 `question` 字段已替换为改写问题，可直接作为检索查询文本。",
            "2. 同时保留 `original_question` 和 `original_question_id`，便于后续论文分析与人工复核。",
            "3. 如果需要纳入人工复核后的 `needs_review` 样本，可重新运行本脚本并传入 `--include-statuses pass,needs_review`。",
            "",
        ]
    )
    save_text(exp_path("reports", f"rewrite_eval_set_build_{dataset_tag}.md"), report)
    print(f"[DONE] 最终改写测试集已生成 | final_samples={len(final_rows)} | output={final_eval_jsonl}")


if __name__ == "__main__":
    main()
