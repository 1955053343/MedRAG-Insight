# -*- coding: utf-8 -*-
"""
本脚本用于从 6.4 hard_rewrite 校验结果中筛选最终 120 条正式高难改写测试集。
输入文件：data/test/final_test/6-4/outputs/hard_rewrite_seed_140.jsonl，以及 outputs/rewrite_results/validated/hard_rewrite_seed_140/validated_results.jsonl。
输出文件：data/test/final_test/6-4/outputs/hard_rewrite_cases_120.jsonl、hard_rewrite_cases_120.csv、reports/hard_rewrite_eval_set_build_report.md。
是否调用大模型：不会。
是否会改变知识库或向量库状态：不会。
运行风险：低风险；只在已通过校验的改写结果中筛选正式子集。
"""

from __future__ import annotations

import argparse
import csv
import difflib
import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Set, Tuple


SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]


TYPE_PRIORITY = {
    "mixed_hard": 4,
    "hard_semantic_paraphrase": 4,
    "implicit_context_rewrite": 3,
    "multi_clause_rewrite": 3,
    "mixed": 2,
    "colloquial": 1,
    "concise": 1,
    "reordered": 1,
}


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


def markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build final 120-case hard rewrite eval set for 6.4.")
    parser.add_argument(
        "--seed-set",
        default=str(EXP_ROOT / "outputs" / "hard_rewrite_seed_140.jsonl"),
    )
    parser.add_argument(
        "--validated",
        default=str(EXP_ROOT / "outputs" / "rewrite_results" / "validated" / "hard_rewrite_seed_140" / "validated_results.jsonl"),
    )
    parser.add_argument("--target-count", type=int, default=120)
    parser.add_argument("--include-statuses", default="pass")
    return parser.parse_args()


def difficulty_score(original: str, rewritten: str, rewrite_type: str) -> float:
    sim = difflib.SequenceMatcher(None, str(original), str(rewritten)).ratio()
    ratio_gap = abs(len(str(rewritten)) - len(str(original))) / max(1, len(str(original)))
    type_bonus = TYPE_PRIORITY.get(str(rewrite_type).strip(), 0)
    return round((1 - sim) * 10 + ratio_gap + type_bonus, 6)


def main() -> None:
    args = parse_args()
    seed_set_path = Path(args.seed_set)
    if not seed_set_path.is_absolute():
        seed_set_path = PROJECT_ROOT / seed_set_path
    validated_path = Path(args.validated)
    if not validated_path.is_absolute():
        validated_path = PROJECT_ROOT / validated_path

    source_rows = load_jsonl(seed_set_path)
    validated_rows = load_jsonl(validated_path)
    source_by_sample = {str(row["sample_id"]): row for row in source_rows}
    include_statuses: Set[str] = {x.strip() for x in args.include_statuses.split(",") if x.strip()}

    print(
        f"[START] 构建 6.4 hard_rewrite 正式子集 | source_samples={len(source_rows)} | "
        f"validated_records={len(validated_rows)} | include={sorted(include_statuses)} | target={args.target_count}"
    )

    candidates: List[Dict[str, Any]] = []
    for idx, row in enumerate(validated_rows, start=1):
        sample_id = str(row.get("sample_id", "")).strip()
        if not sample_id or row.get("status") not in include_statuses:
            continue
        if sample_id not in source_by_sample:
            continue
        source_row = source_by_sample[sample_id]
        score = difficulty_score(
            original=str(source_row["question"]),
            rewritten=str(row.get("rewritten_question", "")),
            rewrite_type=str(row.get("rewrite_type", "")),
        )
        candidates.append(
            {
                "sample_id": sample_id,
                "subset": "hard_rewrite",
                "source_type": "hard_rewrite",
                "question_id": str(source_row["question_id"]),
                "query": str(row["rewritten_question"]).strip(),
                "question": str(row["rewritten_question"]).strip(),
                "original_question": str(source_row["question"]),
                "answers": source_row.get("answers", []),
                "answer_count": source_row.get("answer_count", 0),
                "rewrite_type": str(row.get("rewrite_type", "")).strip(),
                "rewrite_source": str(row.get("rewrite_source", "")).strip(),
                "validation_status": str(row.get("status", "")).strip(),
                "validation_issues": row.get("issues", []),
                "difficulty_score": score,
                "notes": "高难改写样本：用于 6.4 自反思困难测试集。",
            }
        )
        if idx % 20 == 0 or idx == len(validated_rows):
            print(f"[PROGRESS] collect={idx}/{len(validated_rows)} | candidates={len(candidates)}")

    candidates.sort(
        key=lambda row: (
            -TYPE_PRIORITY.get(row.get("rewrite_type", ""), 0),
            -float(row.get("difficulty_score", 0.0)),
            row.get("sample_id", ""),
        )
    )
    final_rows = candidates[: args.target_count]

    out_jsonl = EXP_ROOT / "outputs" / "hard_rewrite_cases_120.jsonl"
    out_csv = EXP_ROOT / "outputs" / "hard_rewrite_cases_120.csv"
    report_path = EXP_ROOT / "reports" / "hard_rewrite_eval_set_build_report.md"

    save_jsonl(out_jsonl, final_rows)
    save_csv(
        out_csv,
        [
            {
                **row,
                "answers": " || ".join(str(x) for x in row.get("answers", [])),
            }
            for row in final_rows
        ],
        fieldnames=[
            "sample_id",
            "subset",
            "source_type",
            "question_id",
            "query",
            "original_question",
            "answers",
            "answer_count",
            "rewrite_type",
            "rewrite_source",
            "validation_status",
            "difficulty_score",
            "notes",
        ],
    )

    type_counter = Counter(row.get("rewrite_type", "") for row in final_rows)
    summary = {
        "seed_set": str(seed_set_path),
        "validated_input": str(validated_path),
        "include_statuses": sorted(include_statuses),
        "candidate_count": len(candidates),
        "final_count": len(final_rows),
        "rewrite_type_counts": dict(type_counter),
    }
    save_json(EXP_ROOT / "outputs" / "hard_rewrite_cases_120_summary.json", summary)

    report = "\n".join(
        [
            "# 6.4 hard_rewrite 正式子集构建报告",
            "",
            f"- 原始候选集：`{seed_set_path}`",
            f"- 校验输入：`{validated_path}`",
            f"- 候选样本数：{len(candidates)}",
            f"- 目标数量：{args.target_count}",
            f"- 实际数量：{len(final_rows)}",
            "",
            "## 筛选原则",
            "",
            "- 默认仅纳入 `pass` 状态样本；",
            "- 优先保留高难类型改写（如 `mixed_hard`、`hard_semantic_paraphrase`、`implicit_context_rewrite`）；",
            "- 在类型优先级相同的情况下，优先保留与原题差异更大的样本。",
            "",
            "## 改写类型分布",
            "",
            markdown_table(
                ["改写类型", "数量"],
                [[k or "(empty)", v] for k, v in sorted(type_counter.items())] if type_counter else [["无", 0]],
            ),
            "",
            "## 样例预览",
            "",
            "```json",
            json.dumps(final_rows[:3], ensure_ascii=False, indent=2),
            "```",
            "",
        ]
    )
    save_text(report_path, report)
    print(f"[DONE] 6.4 hard_rewrite 正式子集已生成 | final={len(final_rows)} | output={out_jsonl}")


if __name__ == "__main__":
    main()
