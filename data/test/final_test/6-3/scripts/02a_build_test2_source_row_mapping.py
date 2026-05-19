# -*- coding: utf-8 -*-
"""
本脚本用于为论文第 6.3 节的 `test2` baseline 知识库生成 `{source,row} -> question_id` 映射文件，
并验证“是否可以仅依赖顺序推出 question_id”这一假设。
输入文件：
1. data/test/knowledge/question.csv
2. data/knowledge_base/test2/content/part_*.csv
输出文件：
1. outputs/test2_source_row_mapping/test2_source_row_question_id_mapping.jsonl
2. outputs/test2_source_row_mapping/test2_source_row_question_id_mapping.csv
3. outputs/test2_source_row_mapping/test2_source_row_mapping_summary.json
4. reports/test2_source_row_mapping_report.md
是否会构建知识库：不会。
是否会调用模型：不会。
是否会改变状态：不会修改业务代码、不会重建知识库、不会写 Neo4j；只会在 data/test/final_test/6-3 下写入实验输出文件。
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from common import (
    ProgressLogger,
    exp_path,
    json_fallback,
    project_path,
    read_questions,
    save_csv,
    save_json,
    save_jsonl,
    save_text,
)


QUESTION_PREFIXES = ("患者提问：", "患者提问:", "问题：", "问题:", "text: ")
ANSWER_MARKERS = ("\n医生解答：", "\r\n医生解答：", "\n医生解答:", "\r\n医生解答:")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build source,row -> question_id mapping for test2 baseline KB.")
    parser.add_argument("--kb-name", default="test2")
    parser.add_argument("--question-file", default="data/test/knowledge/question.csv")
    parser.add_argument("--content-dir", default="data/knowledge_base/test2/content")
    parser.add_argument("--max-files", type=int, default=0, help="仅用于调试；0 表示扫描全部 part 文件。")
    parser.add_argument("--sample-limit", type=int, default=10, help="报告中保留的代表样本数量。")
    return parser.parse_args()


def resolve_project_file(path_str: str) -> Path:
    path = Path(path_str)
    if path.is_absolute():
        return path
    return project_path(*path_str.replace("\\", "/").split("/"))


def normalize_question(text: str) -> str:
    return "".join(str(text or "").strip().split())


def strip_known_prefixes(text: str) -> str:
    current = str(text or "").strip()
    changed = True
    while changed:
        changed = False
        for prefix in QUESTION_PREFIXES:
            if current.startswith(prefix):
                current = current[len(prefix) :].strip()
                changed = True
    return current


def extract_question_from_test2_text(text: str) -> str:
    raw = str(text or "")
    for marker in ANSWER_MARKERS:
        if marker in raw:
            raw = raw.split(marker, 1)[0]
            break
    first_line = raw.splitlines()[0] if raw.splitlines() else raw
    return strip_known_prefixes(first_line)


def build_question_lookup(question_rows: List[Dict[str, str]]) -> Dict[str, List[Dict[str, object]]]:
    lookup: Dict[str, List[Dict[str, object]]] = {}
    for idx, row in enumerate(question_rows):
        key = normalize_question(row["content"])
        lookup.setdefault(key, []).append(
            {
                "question_id": row["question_id"],
                "question": row["content"],
                "question_index": idx,
            }
        )
    return lookup


def iter_part_files(content_dir: Path, max_files: int) -> Iterable[Path]:
    files = sorted(content_dir.glob("part_*.csv"), key=lambda p: p.name)
    if max_files > 0:
        files = files[:max_files]
    return files


def read_part_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def validate_sequence_hypothesis(
    *,
    question_rows: List[Dict[str, str]],
    content_dir: Path,
    part_row_counts: Dict[str, int],
) -> Dict[str, object]:
    """
    验证“part_*.csv 按文件顺序简单拼接后，row 是否等于 question.csv 的全局行号偏移”这一假设。
    只做少量关键点检查，不做全文扫描。
    """
    sorted_parts = sorted(part_row_counts.items(), key=lambda item: item[0])
    checks = []
    cumulative = 0
    for part_name, count in sorted_parts[:5]:
        part_path = content_dir / part_name
        rows = read_part_rows(part_path)
        if not rows:
            cumulative += count
            continue
        expected_index = cumulative
        expected_question = question_rows[expected_index]["content"] if expected_index < len(question_rows) else None
        actual_question = extract_question_from_test2_text(rows[0].get("text", ""))
        checks.append(
            {
                "part": part_name,
                "expected_question_index": expected_index,
                "expected_question": expected_question,
                "actual_row0_question": actual_question,
                "matches_expected": bool(expected_question == actual_question),
            }
        )
        cumulative += count
    supported = all(item["matches_expected"] for item in checks) if checks else False
    return {
        "supported": supported,
        "checked_parts": checks,
        "conclusion": (
            "支持按简单顺序推出 question_id" if supported else "不支持按简单顺序推出 question_id，需要显式映射。"
        ),
    }


def main() -> None:
    args = parse_args()
    question_file = resolve_project_file(args.question_file)
    content_dir = resolve_project_file(args.content_dir)
    output_dir = exp_path("outputs", "test2_source_row_mapping")
    report_path = exp_path("reports", "test2_source_row_mapping_report.md")
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"[START] 构建 {args.kb_name} 的 source,row -> question_id 映射")
    print(f"[INPUT] question_file={question_file}")
    print(f"[INPUT] content_dir={content_dir}")

    if not question_file.exists():
        raise FileNotFoundError(f"question file not found: {question_file}")
    if not content_dir.exists():
        raise FileNotFoundError(f"content dir not found: {content_dir}")

    question_rows = read_questions(question_file)
    lookup = build_question_lookup(question_rows)
    part_files = list(iter_part_files(content_dir, int(args.max_files or 0)))
    if not part_files:
        raise RuntimeError(f"no part_*.csv files found in {content_dir}")

    total_rows = 0
    part_row_counts: Dict[str, int] = {}
    for part_file in part_files:
        with part_file.open("r", encoding="utf-8-sig", newline="") as f:
            count = sum(1 for _ in f) - 1
        part_row_counts[part_file.name] = max(count, 0)
        total_rows += max(count, 0)

    progress = ProgressLogger(total=total_rows, label="build_test2_mapping", every=2000)
    stats = Counter()
    mapping_rows: List[Dict[str, object]] = []
    unmatched_samples: List[Dict[str, object]] = []
    ambiguous_samples: List[Dict[str, object]] = []
    matched_samples: List[Dict[str, object]] = []

    current = 0
    for part_file in part_files:
        rows = read_part_rows(part_file)
        for row_index, row in enumerate(rows):
            text = str(row.get("text") or "")
            question = extract_question_from_test2_text(text)
            norm_question = normalize_question(question)
            hits = lookup.get(norm_question, [])

            record: Dict[str, object] = {
                "source": part_file.name,
                "row": row_index,
                "question": question,
                "question_id": None,
                "question_index": None,
                "match_status": "unmatched",
                "candidate_question_ids": [],
            }

            if len(hits) == 1:
                hit = hits[0]
                record["question_id"] = hit["question_id"]
                record["question_index"] = hit["question_index"]
                record["match_status"] = "matched_unique"
                stats["matched_unique"] += 1
                if len(matched_samples) < args.sample_limit:
                    matched_samples.append(
                        {
                            "source": part_file.name,
                            "row": row_index,
                            "question_id": hit["question_id"],
                            "question_index": hit["question_index"],
                            "question": question[:120],
                        }
                    )
            elif len(hits) > 1:
                record["candidate_question_ids"] = [item["question_id"] for item in hits]
                record["match_status"] = "matched_ambiguous"
                stats["matched_ambiguous"] += 1
                if len(ambiguous_samples) < args.sample_limit:
                    ambiguous_samples.append(
                        {
                            "source": part_file.name,
                            "row": row_index,
                            "candidate_question_ids": [item["question_id"] for item in hits[:5]],
                            "question": question[:120],
                        }
                    )
            else:
                stats["unmatched"] += 1
                if len(unmatched_samples) < args.sample_limit:
                    unmatched_samples.append(
                        {
                            "source": part_file.name,
                            "row": row_index,
                            "question": question[:160],
                        }
                    )

            mapping_rows.append(record)
            current += 1
            progress.tick(current, extra=f"file={part_file.name}")

    stats["total"] = len(mapping_rows)
    stats["matchable"] = stats["matched_unique"] + stats["matched_ambiguous"]
    coverage = {
        "total": int(stats["total"]),
        "matched_unique": int(stats["matched_unique"]),
        "matched_ambiguous": int(stats["matched_ambiguous"]),
        "unmatched": int(stats["unmatched"]),
        "matched_unique_rate": round((stats["matched_unique"] / stats["total"]) if stats["total"] else 0.0, 6),
        "matchable_rate": round((stats["matchable"] / stats["total"]) if stats["total"] else 0.0, 6),
    }

    sequence_validation = validate_sequence_hypothesis(
        question_rows=question_rows,
        content_dir=content_dir,
        part_row_counts=part_row_counts,
    )

    jsonl_path = output_dir / "test2_source_row_question_id_mapping.jsonl"
    csv_path = output_dir / "test2_source_row_question_id_mapping.csv"
    summary_path = output_dir / "test2_source_row_mapping_summary.json"

    save_jsonl(jsonl_path, mapping_rows)
    save_csv(
        csv_path,
        mapping_rows,
        fieldnames=[
            "source",
            "row",
            "question_id",
            "question_index",
            "match_status",
            "question",
            "candidate_question_ids",
        ],
    )

    summary = {
        "kb_name": args.kb_name,
        "question_file": str(question_file),
        "content_dir": str(content_dir),
        "part_file_count": len(part_files),
        "part_row_counts": part_row_counts,
        "coverage": coverage,
        "sequence_hypothesis": sequence_validation,
        "samples": {
            "matched_unique": matched_samples,
            "matched_ambiguous": ambiguous_samples,
            "unmatched": unmatched_samples,
        },
    }
    save_json(summary_path, summary)

    report = "\n".join(
        [
            "# test2 source,row 映射报告",
            "",
            "## 目的",
            "",
            "- 为 `test2` baseline 知识库生成 `{source,row} -> question_id` 映射。",
            "- 验证是否可以只依赖顺序推出 `question_id`，从而判断 `test2` 是否必须重构。",
            "",
            "## 覆盖率统计",
            "",
            f"- 总文档数：{coverage['total']}",
            f"- 唯一匹配数：{coverage['matched_unique']}",
            f"- 多重匹配数：{coverage['matched_ambiguous']}",
            f"- 未匹配数：{coverage['unmatched']}",
            f"- 唯一匹配率：{coverage['matched_unique_rate']:.4f}",
            f"- 可匹配率（唯一+多重）：{coverage['matchable_rate']:.4f}",
            "",
            "## 顺序假设验证",
            "",
            f"- 是否支持“按简单顺序推出 question_id”：`{sequence_validation['supported']}`",
            f"- 结论：{sequence_validation['conclusion']}",
            "",
            "## 代表样本：唯一匹配",
            "",
            "```json",
            json.dumps(matched_samples, ensure_ascii=False, indent=2, default=json_fallback),
            "```",
            "",
            "## 代表样本：多重匹配",
            "",
            "```json",
            json.dumps(ambiguous_samples, ensure_ascii=False, indent=2, default=json_fallback),
            "```",
            "",
            "## 代表样本：未匹配",
            "",
            "```json",
            json.dumps(unmatched_samples, ensure_ascii=False, indent=2, default=json_fallback),
            "```",
            "",
            "## 顺序假设检查点",
            "",
            "```json",
            json.dumps(sequence_validation["checked_parts"], ensure_ascii=False, indent=2, default=json_fallback),
            "```",
            "",
            "## 建议",
            "",
            "- 如果唯一匹配率足够高，则 `test2` 可在不重构向量库的前提下，通过外部映射文件参与 `Hit@K / MRR` 评测。",
            "- 如果未匹配较多，或者顺序假设明确不成立，则不应直接依赖 `row` 或排序推断 `question_id`。",
            "- 论文正式实验建议优先使用 `test2_qa_question_only` 与 `test2_qa_question_preview` 作为主实验组，将 `test2` 作为 baseline 辅助组。",
            "",
        ]
    )
    save_text(report_path, report)

    print(f"[DONE] mapping_jsonl={jsonl_path}")
    print(f"[DONE] mapping_csv={csv_path}")
    print(f"[DONE] summary_json={summary_path}")
    print(f"[DONE] report_md={report_path}")


if __name__ == "__main__":
    main()
