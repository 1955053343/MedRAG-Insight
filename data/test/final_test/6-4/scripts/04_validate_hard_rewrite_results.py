# -*- coding: utf-8 -*-
"""
本脚本用于校验 6.4 hard_rewrite 原始改写结果，适配人工、Codex 或网页版 ChatGPT 返回的 JSON 结果。
输入文件：data/test/final_test/6-4/outputs/hard_rewrite_seed_140.jsonl，以及 outputs/rewrite_results/raw/hard_rewrite_seed_140/ 下的各批改写 JSON。
输出文件：data/test/final_test/6-4/outputs/rewrite_results/validated/hard_rewrite_seed_140/validated_results.jsonl、validated_results.csv、validation_summary.json，以及 reports/hard_rewrite_validation_report.md。
是否调用大模型：不会。
是否会改变知识库或向量库状态：不会。
运行风险：低风险；只读取已有改写结果并生成校验产物。
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple


SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]


REQUIRED_FIELDS = [
    "sample_id",
    "original_question_id",
    "original_question",
    "rewritten_question",
    "rewrite_type",
    "rewrite_source",
]

RECOMMENDED_REWRITE_TYPES = {
    "hard_semantic_paraphrase",
    "multi_clause_rewrite",
    "implicit_context_rewrite",
    "mixed_hard",
    "colloquial",
    "concise",
    "reordered",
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


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_text(path: Path, content: str) -> None:
    ensure_dir(path.parent)
    path.write_text(content, encoding="utf-8")


def save_json(path: Path, payload: Any) -> None:
    ensure_dir(path.parent)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def save_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def save_csv(path: Path, rows: Sequence[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def normalize(text: str) -> str:
    return re.sub(r"\s+", "", str(text or "").strip())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate 6.4 hard rewrite results.")
    parser.add_argument(
        "--seed-set",
        default=str(EXP_ROOT / "outputs" / "hard_rewrite_seed_140.jsonl"),
    )
    parser.add_argument(
        "--raw-dir",
        default=str(EXP_ROOT / "outputs" / "rewrite_results" / "raw" / "hard_rewrite_seed_140"),
    )
    parser.add_argument("--min-length-ratio", type=float, default=0.45)
    parser.add_argument("--max-length-ratio", type=float, default=2.2)
    return parser.parse_args()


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
        raise RuntimeError(f"未找到原始改写 JSON 文件：{raw_dir}")
    for idx, path in enumerate(files, start=1):
        payload = safe_read_json(path)
        if not isinstance(payload, list):
            raise RuntimeError(f"改写文件必须为 JSON 数组：{path}")
        count_before = len(rows)
        for item in payload:
            if isinstance(item, dict):
                copied = dict(item)
                copied["_source_file"] = path.name
                rows.append(copied)
        file_stats.append({"file_name": path.name, "record_count": len(rows) - count_before})
        print(f"[LOAD] file={path.name} | index={idx}/{len(files)} | records={len(rows) - count_before}")
    return rows, file_stats


def detect_added_medical_risk(original: str, rewritten: str) -> bool:
    # 启发式：如果改写后新增明显检查/药物/疾病触发词，而原题没有，则记为风险。
    keywords = [
        "ct", "mri", "b超", "彩超", "核磁", "拍片", "抽血", "化验", "手术", "住院",
        "吃药", "服药", "抗生素", "输液", "怀孕", "流产", "癌", "肿瘤", "糖尿病", "高血压",
    ]
    orig = normalize(original).lower()
    new = normalize(rewritten).lower()
    for kw in keywords:
        if kw not in orig and kw in new:
            return True
    return False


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
            if status != "fail":
                status = "needs_review"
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
            if status != "fail":
                status = "needs_review"
        if ratio > max_ratio:
            issues.append(f"too_long:{ratio:.2f}")
            if status != "fail":
                status = "needs_review"

        for phrase in SUSPICIOUS_ANSWER_PHRASES:
            if phrase in rewritten_question:
                issues.append(f"suspicious_answer_phrase:{phrase}")
                if status != "fail":
                    status = "needs_review"
                break

        if detect_added_medical_risk(str(source_row["question"]), rewritten_question):
            issues.append("possible_added_medical_fact")
            if status != "fail":
                status = "needs_review"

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
        "length_ratio": round((len(rewritten_question) / max(1, len(str(source_row["question"]).strip()))), 4)
        if rewritten_question else None,
    }


def main() -> None:
    args = parse_args()
    seed_set_path = Path(args.seed_set)
    if not seed_set_path.is_absolute():
        seed_set_path = PROJECT_ROOT / seed_set_path
    raw_dir = Path(args.raw_dir)
    if not raw_dir.is_absolute():
        raw_dir = PROJECT_ROOT / raw_dir

    source_rows = load_jsonl(seed_set_path)
    if not source_rows:
        raise RuntimeError(f"空原始候选集：{seed_set_path}")
    source_by_sample = {str(row["sample_id"]): row for row in source_rows}

    validated_dir = EXP_ROOT / "outputs" / "rewrite_results" / "validated" / "hard_rewrite_seed_140"
    ensure_dir(validated_dir)

    raw_rows, file_stats = load_raw_rows(raw_dir)
    print(f"[START] 校验 6.4 hard_rewrite 改写结果 | source_samples={len(source_rows)} | raw_records={len(raw_rows)}")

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
        "seed_set": str(seed_set_path),
        "raw_dir": str(raw_dir),
        "source_sample_count": len(source_rows),
        "raw_record_count": len(raw_rows),
        "validated_record_count": len(validated_rows),
        "status_counts": dict(status_counter),
        "top_issues": issue_counter.most_common(20),
        "missing_from_raw_count": len(missing_from_raw),
        "file_stats": file_stats,
    }
    save_json(summary_json, summary)

    report = "\n".join(
        [
            "# 6.4 hard_rewrite 改写结果校验报告",
            "",
            f"- 原始候选集：`{seed_set_path}`",
            f"- 原始改写目录：`{raw_dir}`",
            f"- 原始样本数：{len(source_rows)}",
            f"- 收到改写记录数：{len(raw_rows)}",
            f"- 校验后记录数：{len(validated_rows)}",
            "",
            "## 状态分布",
            "",
            markdown_table(
                ["状态", "数量"],
                [[k, v] for k, v in status_counter.items()] if status_counter else [["无", 0]],
            ),
            "",
            "## 主要问题",
            "",
            markdown_table(
                ["问题类型", "数量"],
                [[k, v] for k, v in issue_counter.most_common(10)] if issue_counter else [["无", 0]],
            ),
            "",
        ]
    )
    save_text(EXP_ROOT / "reports" / "hard_rewrite_validation_report.md", report)
    print(
        f"[DONE] 6.4 hard_rewrite 校验完成 | pass={status_counter.get('pass', 0)} | "
        f"needs_review={status_counter.get('needs_review', 0)} | fail={status_counter.get('fail', 0)}"
    )


if __name__ == "__main__":
    main()
