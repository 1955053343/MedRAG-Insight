# -*- coding: utf-8 -*-
"""
本脚本用于校验“人工/半人工改写检索测试集”的原始改写结果，适配由 Codex 或网页版 ChatGPT
手工生成的 JSON 文件，不调用任何大模型。

输入文件：
1. 原始检索测试集，例如：
   - outputs/eval_sets/qa_retrieval_debug_50.jsonl
   - outputs/eval_sets/qa_retrieval_formal_500.jsonl
2. 原始改写结果目录，例如：
   - outputs/rewrite_results/raw/qa_retrieval_debug_50/
   目录内可包含多个 .json 文件，每个文件通常对应一个 batch 的改写结果。

输出文件：
1. outputs/rewrite_results/validated/<dataset_tag>/validated_results.jsonl
2. outputs/rewrite_results/validated/<dataset_tag>/validated_results.csv
3. outputs/rewrite_results/validated/<dataset_tag>/validation_summary.json
4. reports/rewrite_validation_<dataset_tag>.md

是否会构建知识库：不会。
是否会调用模型：不会。
是否会改变状态：不会修改业务代码、不会重建知识库；只会在 data/test/final_test/6-3 下生成校验结果与报告。
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple

from common import exp_path, load_json, load_jsonl, markdown_table, now_str, save_csv, save_json, save_jsonl, save_text


REQUIRED_FIELDS = [
    "sample_id",
    "original_question_id",
    "original_question",
    "rewritten_question",
    "rewrite_type",
    "rewrite_source",
]

ALLOWED_REWRITE_TYPES = {"colloquial", "concise", "reordered"}
RECOMMENDED_REWRITE_TYPES = {
    "colloquial",
    "concise",
    "reordered",
    "multi_clause_rewrite",
    "implicit_context_rewrite",
    "mixed",
}
SUSPICIOUS_ANSWER_PHRASES = [
    "建议你",
    "建议您",
    "可以吃",
    "可以用",
    "应该做",
    "应该去",
    "考虑是",
    "多半是",
    "需要做",
    "需要去",
    "最好去",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate manual rewrite results for QA retrieval evaluation.")
    parser.add_argument(
        "--eval-set",
        default=str(exp_path("outputs", "eval_sets", "qa_retrieval_debug_50.jsonl")),
        help="原始检索测试集文件。",
    )
    parser.add_argument(
        "--raw-dir",
        default="",
        help="原始改写结果目录。为空时自动推断为 outputs/rewrite_results/raw/<dataset_tag>/",
    )
    parser.add_argument(
        "--dataset-tag",
        default="",
        help="数据集标签。为空时根据 eval_set 文件名自动生成。",
    )
    parser.add_argument(
        "--min-length-ratio",
        type=float,
        default=0.4,
        help="改写长度低于原题该比例时标记为需要人工复核。",
    )
    parser.add_argument(
        "--max-length-ratio",
        type=float,
        default=1.8,
        help="改写长度高于原题该比例时标记为需要人工复核。",
    )
    return parser.parse_args()


def normalize(text: str) -> str:
    return re.sub(r"\s+", "", str(text or "").strip())


def safe_read_json(path: Path) -> Any:
    try:
        return load_json(path)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"JSON 解析失败：{path} | {e}") from e


def load_raw_rows(raw_dir: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    rows: List[Dict[str, Any]] = []
    file_stats: List[Dict[str, Any]] = []
    files = sorted(raw_dir.glob("*.json"))
    if not files:
        raise RuntimeError(f"未找到原始改写结果 JSON 文件：{raw_dir}")

    for idx, path in enumerate(files, start=1):
        payload = safe_read_json(path)
        if not isinstance(payload, list):
            raise RuntimeError(f"原始改写文件必须为 JSON 数组：{path}")
        count_before = len(rows)
        for item in payload:
            if isinstance(item, dict):
                copied = dict(item)
                copied["_source_file"] = path.name
                rows.append(copied)
        file_stats.append(
            {
                "file_name": path.name,
                "record_count": len(rows) - count_before,
            }
        )
        print(f"[LOAD] file={path.name} | index={idx}/{len(files)} | records={len(rows) - count_before}")
    return rows, file_stats


def validate_row(
    row: Dict[str, Any],
    source_row: Dict[str, Any],
    min_ratio: float,
    max_ratio: float,
) -> Dict[str, Any]:
    issues: List[str] = []
    status = "pass"

    for field in REQUIRED_FIELDS:
        if str(row.get(field, "")).strip() == "":
            issues.append(f"missing:{field}")
            status = "fail"

    sample_id = str(row.get("sample_id", "")).strip()
    original_question_id = str(row.get("original_question_id", "")).strip()
    original_question = str(row.get("original_question", "")).strip()
    rewritten_question = str(row.get("rewritten_question", "")).strip()
    rewrite_type = str(row.get("rewrite_type", "")).strip()

    if original_question_id and original_question_id != str(source_row["question_id"]):
        issues.append("question_id_mismatch")
        status = "fail"

    if original_question and normalize(original_question) != normalize(source_row["question"]):
        issues.append("original_question_mismatch")
        status = "fail"

    if rewrite_type:
        if rewrite_type not in RECOMMENDED_REWRITE_TYPES:
            issues.append("nonstandard_rewrite_type")
            status = "needs_review" if status != "fail" else status
    else:
        issues.append("missing:rewrite_type")
        status = "fail"

    if rewritten_question:
        if normalize(rewritten_question) == normalize(source_row["question"]):
            issues.append("same_as_original")
            status = "fail"

        orig_len = max(1, len(str(source_row["question"]).strip()))
        new_len = len(rewritten_question)
        ratio = new_len / orig_len
        if ratio < min_ratio:
            issues.append(f"too_short:{ratio:.2f}")
            status = "needs_review" if status != "fail" else status
        if ratio > max_ratio:
            issues.append(f"too_long:{ratio:.2f}")
            status = "needs_review" if status != "fail" else status

        for phrase in SUSPICIOUS_ANSWER_PHRASES:
            if phrase in rewritten_question:
                issues.append(f"suspicious_answer_phrase:{phrase}")
                status = "needs_review" if status != "fail" else status
                break

    return {
        "sample_id": sample_id,
        "original_question_id": original_question_id,
        "original_question": original_question,
        "rewritten_question": rewritten_question,
        "rewrite_type": rewrite_type,
        "rewrite_source": str(row.get("rewrite_source", "")).strip(),
        "source_file": row.get("_source_file", ""),
        "status": status,
        "issues": issues,
        "issue_count": len(issues),
        "original_length": len(str(source_row["question"]).strip()),
        "rewritten_length": len(rewritten_question),
        "length_ratio": round((len(rewritten_question) / max(1, len(str(source_row["question"]).strip()))), 4) if rewritten_question else None,
    }


def main() -> None:
    args = parse_args()
    eval_path = Path(args.eval_set)
    if not eval_path.is_absolute():
        eval_path = eval_path.resolve()
    source_rows = load_jsonl(eval_path)
    if not source_rows:
        raise RuntimeError(f"空测试集：{eval_path}")

    dataset_tag = args.dataset_tag.strip() or eval_path.stem
    raw_dir = Path(args.raw_dir) if args.raw_dir else exp_path("outputs", "rewrite_results", "raw", dataset_tag)
    if not raw_dir.is_absolute():
        raw_dir = raw_dir.resolve()
    if not raw_dir.exists():
        raise RuntimeError(f"原始改写目录不存在：{raw_dir}")

    validated_dir = exp_path("outputs", "rewrite_results", "validated", dataset_tag)
    validated_dir.mkdir(parents=True, exist_ok=True)

    source_by_sample = {str(row["sample_id"]): row for row in source_rows}
    raw_rows, file_stats = load_raw_rows(raw_dir)
    print(f"[START] 校验改写结果 | dataset={dataset_tag} | source_samples={len(source_rows)} | raw_records={len(raw_rows)}")

    seen_sample_ids: Dict[str, int] = {}
    validated_rows: List[Dict[str, Any]] = []
    for idx, row in enumerate(raw_rows, start=1):
        sample_id = str(row.get("sample_id", "")).strip()
        if sample_id in seen_sample_ids:
            validated_rows.append(
                {
                    "sample_id": sample_id,
                    "original_question_id": str(row.get("original_question_id", "")).strip(),
                    "original_question": str(row.get("original_question", "")).strip(),
                    "rewritten_question": str(row.get("rewritten_question", "")).strip(),
                    "rewrite_type": str(row.get("rewrite_type", "")).strip(),
                    "rewrite_source": str(row.get("rewrite_source", "")).strip(),
                    "source_file": row.get("_source_file", ""),
                    "status": "fail",
                    "issues": ["duplicate_sample_id"],
                    "issue_count": 1,
                    "original_length": None,
                    "rewritten_length": len(str(row.get("rewritten_question", "")).strip()),
                    "length_ratio": None,
                }
            )
        elif sample_id not in source_by_sample:
            validated_rows.append(
                {
                    "sample_id": sample_id,
                    "original_question_id": str(row.get("original_question_id", "")).strip(),
                    "original_question": str(row.get("original_question", "")).strip(),
                    "rewritten_question": str(row.get("rewritten_question", "")).strip(),
                    "rewrite_type": str(row.get("rewrite_type", "")).strip(),
                    "rewrite_source": str(row.get("rewrite_source", "")).strip(),
                    "source_file": row.get("_source_file", ""),
                    "status": "fail",
                    "issues": ["unknown_sample_id"],
                    "issue_count": 1,
                    "original_length": None,
                    "rewritten_length": len(str(row.get("rewritten_question", "")).strip()),
                    "length_ratio": None,
                }
            )
        else:
            seen_sample_ids[sample_id] = 1
            validated_rows.append(
                validate_row(
                    row=row,
                    source_row=source_by_sample[sample_id],
                    min_ratio=args.min_length_ratio,
                    max_ratio=args.max_length_ratio,
                )
            )

        if idx % 20 == 0 or idx == len(raw_rows):
            print(f"[PROGRESS] validated={idx}/{len(raw_rows)}")

    missing_from_raw = sorted(set(source_by_sample.keys()) - set(seen_sample_ids.keys()))
    for sample_id in missing_from_raw:
        source_row = source_by_sample[sample_id]
        validated_rows.append(
            {
                "sample_id": sample_id,
                "original_question_id": str(source_row["question_id"]),
                "original_question": str(source_row["question"]),
                "rewritten_question": "",
                "rewrite_type": "",
                "rewrite_source": "",
                "source_file": "",
                "status": "fail",
                "issues": ["missing_rewrite_result"],
                "issue_count": 1,
                "original_length": len(str(source_row["question"]).strip()),
                "rewritten_length": 0,
                "length_ratio": 0.0,
            }
        )

    status_counter = Counter(row["status"] for row in validated_rows)
    issue_counter = Counter()
    for row in validated_rows:
        for issue in row.get("issues", []):
            issue_counter[issue] += 1

    validated_jsonl = validated_dir / "validated_results.jsonl"
    validated_csv = validated_dir / "validated_results.csv"
    summary_json = validated_dir / "validation_summary.json"

    save_jsonl(validated_jsonl, validated_rows)
    save_csv(
        validated_csv,
        validated_rows,
        fieldnames=[
            "sample_id",
            "original_question_id",
            "rewrite_type",
            "rewrite_source",
            "status",
            "issue_count",
            "source_file",
            "original_length",
            "rewritten_length",
            "length_ratio",
            "rewritten_question",
        ],
    )

    summary = {
        "dataset_tag": dataset_tag,
        "eval_set": str(eval_path),
        "raw_dir": str(raw_dir),
        "source_sample_count": len(source_rows),
        "raw_record_count": len(raw_rows),
        "validated_record_count": len(validated_rows),
        "status_counts": dict(status_counter),
        "top_issues": issue_counter.most_common(20),
        "missing_from_raw_count": len(missing_from_raw),
        "file_stats": file_stats,
        "generated_at": now_str(),
    }
    save_json(summary_json, summary)

    top_issue_rows = [[name, count] for name, count in issue_counter.most_common(10)]
    report = "\n".join(
        [
            f"# 改写结果校验报告：{dataset_tag}",
            "",
            f"- 原始测试集：`{eval_path}`",
            f"- 原始改写目录：`{raw_dir}`",
            f"- 原始样本数：{len(source_rows)}",
            f"- 收到改写记录数：{len(raw_rows)}",
            f"- 校验后记录数：{len(validated_rows)}",
            "",
            "## 状态统计",
            "",
            markdown_table(
                ["状态", "数量"],
                [[status, count] for status, count in sorted(status_counter.items())],
            ),
            "",
            "## 高风险问题统计",
            "",
            markdown_table(["问题类型", "数量"], top_issue_rows or [["无", 0]]),
            "",
            "## 原始文件统计",
            "",
            markdown_table(
                ["文件名", "记录数"],
                [[row["file_name"], row["record_count"]] for row in file_stats],
            ),
            "",
            "## 说明",
            "",
            "1. `pass` 表示规则校验通过，可直接进入最终改写测试集候选。",
            "2. `needs_review` 表示存在长度异常或可疑回答语气，建议人工抽查。",
            "3. `fail` 表示字段缺失、样本不匹配、重复或未提交改写结果，默认不进入最终测试集。",
            "",
        ]
    )
    save_text(exp_path("reports", f"rewrite_validation_{dataset_tag}.md"), report)
    print(f"[DONE] 改写结果校验完成 | pass={status_counter.get('pass', 0)} | needs_review={status_counter.get('needs_review', 0)} | fail={status_counter.get('fail', 0)}")


if __name__ == "__main__":
    main()
