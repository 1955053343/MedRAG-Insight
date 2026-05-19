# -*- coding: utf-8 -*-
"""
本脚本用于将 6.4 的 historical_hard 与 hard_rewrite 两部分合并为完整测试集。
输入文件：data/test/final_test/6-4/outputs/historical_hard_cases_100.jsonl、hard_rewrite_cases_120.jsonl。
输出文件：data/test/final_test/6-4/outputs/reflection_hard_complete_200.jsonl、reflection_hard_complete_200.csv、reports/reflection_hard_complete_report.md。
是否调用大模型：不会。
是否会改变知识库或向量库状态：不会。
运行风险：低风险；仅执行文件合并与重复检查。
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence


SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]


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
    parser = argparse.ArgumentParser(description="Merge 6.4 historical_hard and hard_rewrite into one complete eval set.")
    parser.add_argument(
        "--historical-hard",
        default=str(EXP_ROOT / "outputs" / "historical_hard_cases_100.jsonl"),
    )
    parser.add_argument(
        "--hard-rewrite",
        default=str(EXP_ROOT / "outputs" / "hard_rewrite_cases_120.jsonl"),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    historical_path = Path(args.historical_hard)
    if not historical_path.is_absolute():
        historical_path = PROJECT_ROOT / historical_path
    hard_rewrite_path = Path(args.hard_rewrite)
    if not hard_rewrite_path.is_absolute():
        hard_rewrite_path = PROJECT_ROOT / hard_rewrite_path

    historical_rows = load_jsonl(historical_path)
    hard_rewrite_rows = load_jsonl(hard_rewrite_path)
    print(
        f"[START] 合并 6.4 完整测试集 | historical_hard={len(historical_rows)} | "
        f"hard_rewrite={len(hard_rewrite_rows)}"
    )

    all_rows: List[Dict[str, Any]] = []
    seen_sample_ids = set()
    duplicate_sample_ids: List[str] = []

    for group_name, rows in [("historical_hard", historical_rows), ("hard_rewrite", hard_rewrite_rows)]:
        for idx, row in enumerate(rows, start=1):
            sample_id = str(row.get("sample_id", "")).strip()
            if sample_id in seen_sample_ids:
                duplicate_sample_ids.append(sample_id)
                continue
            copied = dict(row)
            copied["subset"] = copied.get("subset") or group_name
            copied["question"] = copied.get("question") or copied.get("query") or ""
            copied["query"] = copied.get("query") or copied.get("question") or ""
            all_rows.append(copied)
            seen_sample_ids.add(sample_id)
            if idx % 20 == 0 or idx == len(rows):
                print(f"[PROGRESS] group={group_name} | processed={idx}/{len(rows)} | merged={len(all_rows)}")

    out_jsonl = EXP_ROOT / "outputs" / "reflection_hard_complete_200.jsonl"
    out_csv = EXP_ROOT / "outputs" / "reflection_hard_complete_200.csv"
    report_path = EXP_ROOT / "reports" / "reflection_hard_complete_report.md"

    save_jsonl(out_jsonl, all_rows)
    save_csv(
        out_csv,
        [
            {
                **row,
                "answers": " || ".join(str(x) for x in row.get("answers", [])),
            }
            for row in all_rows
        ],
        fieldnames=[
            "sample_id",
            "subset",
            "source_type",
            "question_id",
            "question",
            "query",
            "original_question",
            "answers",
            "answer_count",
            "base_strategy",
            "base_hit_at_1",
            "base_hit_at_5",
            "base_rank",
            "rewrite_type",
            "rewrite_source",
            "notes",
        ],
    )

    subset_counter = Counter(row.get("subset", "") for row in all_rows)
    summary = {
        "historical_hard_input": str(historical_path),
        "hard_rewrite_input": str(hard_rewrite_path),
        "historical_hard_count": len(historical_rows),
        "hard_rewrite_count": len(hard_rewrite_rows),
        "merged_count": len(all_rows),
        "subset_counts": dict(subset_counter),
        "duplicate_sample_ids": duplicate_sample_ids,
    }
    save_json(EXP_ROOT / "outputs" / "reflection_hard_complete_summary.json", summary)

    report = "\n".join(
        [
            "# 6.4 完整困难测试集合并报告",
            "",
            f"- historical_hard 输入：`{historical_path}`",
            f"- hard_rewrite 输入：`{hard_rewrite_path}`",
            f"- 合并后总数：{len(all_rows)}",
            f"- 重复 sample_id 数：{len(duplicate_sample_ids)}",
            "",
            "## 子集分布",
            "",
            markdown_table(
                ["子集", "数量"],
                [[k or "(empty)", v] for k, v in subset_counter.items()] if subset_counter else [["无", 0]],
            ),
            "",
            "## 说明",
            "",
            "- 完整 6.4 测试集由 `historical_hard` 和 `hard_rewrite` 两部分组成；",
            "- 前者主要用于反映 6.3 历史检索困难样本，后者主要用于更高难度的表达改写样本；",
            "- 若后续需要继续扩充总集，可在保持不重复的前提下继续补充 hard_rewrite 或其他困难来源。",
            "",
        ]
    )
    save_text(report_path, report)
    print(f"[DONE] 6.4 完整测试集已生成 | final={len(all_rows)} | output={out_jsonl}")


if __name__ == "__main__":
    main()
