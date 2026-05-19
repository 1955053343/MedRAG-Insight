# -*- coding: utf-8 -*-
"""
本脚本用于为 6.4“自反思检索优化实验”构建 hard_rewrite 原始候选集。
输入文件：6.3 正式原始检索测试集 qa_retrieval_formal_500.jsonl，以及本目录下已生成的 historical_hard_cases_100.jsonl。
输出文件：data/test/final_test/6-4/outputs/hard_rewrite_seed_140.jsonl、hard_rewrite_seed_140.csv、reports/hard_rewrite_seed_report.md。
是否调用大模型：不会。
是否会改变知识库或向量库状态：不会，只读取已有测试集并做随机抽样。
运行风险：低风险；若 historical_hard 尚未生成或可用样本不足 140 条，脚本会保留现有最大样本数并在报告中说明。
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import statistics
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence


SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]
FINAL_63_ROOT = PROJECT_ROOT / "data" / "test" / "final_test" / "6-3"


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_text(path: Path, content: str) -> None:
    ensure_dir(path.parent)
    path.write_text(content, encoding="utf-8")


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


def shorten(text: Any, limit: int = 120) -> str:
    text = str(text or "").replace("\n", " ").strip()
    if len(text) <= limit:
        return text
    return text[:limit] + "..."


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sample hard rewrite seed questions for 6.4.")
    parser.add_argument(
        "--source-eval-set",
        default=str(FINAL_63_ROOT / "outputs" / "eval_sets" / "qa_retrieval_formal_500.jsonl"),
    )
    parser.add_argument(
        "--historical-hard",
        default=str(EXP_ROOT / "outputs" / "historical_hard_cases_100.jsonl"),
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--target-count", type=int, default=140)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    start = time.perf_counter()

    source_eval_path = Path(args.source_eval_set)
    if not source_eval_path.is_absolute():
        source_eval_path = PROJECT_ROOT / source_eval_path
    historical_path = Path(args.historical_hard)
    if not historical_path.is_absolute():
        historical_path = PROJECT_ROOT / historical_path

    print("[START] 构建 6.4 hard_rewrite 原始候选集")
    print(f"[INPUT] source_eval_set={source_eval_path}")
    print(f"[INPUT] historical_hard={historical_path}")
    print(f"[INPUT] seed={args.seed} | target_count={args.target_count}")

    source_rows = load_jsonl(source_eval_path)
    historical_rows = load_jsonl(historical_path) if historical_path.exists() else []
    print(f"[LOAD] source_rows={len(source_rows)} | historical_rows={len(historical_rows)}")

    used_sample_ids = {str(row.get('sample_id') or '') for row in historical_rows}
    used_question_ids = {str(row.get('question_id') or '') for row in historical_rows}

    candidate_rows: List[Dict[str, Any]] = []
    skipped = 0
    for idx, row in enumerate(source_rows, start=1):
        sample_id = str(row.get("sample_id") or "")
        question_id = str(row.get("question_id") or "")
        if sample_id in used_sample_ids or question_id in used_question_ids:
            skipped += 1
            if skipped % 20 == 0 or idx == len(source_rows):
                elapsed = time.perf_counter() - start
                print(
                    f"[PROGRESS] stage=exclude_historical | scanned={idx}/{len(source_rows)} "
                    f"| skipped={skipped} | retained={len(candidate_rows)} | elapsed={elapsed:.1f}s"
                )
            continue
        candidate_rows.append(
            {
                "sample_id": sample_id,
                "subset": "hard_rewrite_seed",
                "question_id": question_id,
                "question": row.get("question", ""),
                "original_question": row.get("question", ""),
                "answers": row.get("answers", []),
                "answer_count": row.get("answer_count", 0),
                "sample_source": row.get("sample_source", ""),
                "notes": "从 formal_500 原始问题中随机抽样，且不与 historical_hard 重复。",
            }
        )
        if idx % 50 == 0 or idx == len(source_rows):
            elapsed = time.perf_counter() - start
            print(
                f"[PROGRESS] stage=exclude_historical | scanned={idx}/{len(source_rows)} "
                f"| skipped={skipped} | retained={len(candidate_rows)} | elapsed={elapsed:.1f}s"
            )

    rnd = random.Random(args.seed)
    rnd.shuffle(candidate_rows)
    final_rows = candidate_rows[: args.target_count]

    output_jsonl = EXP_ROOT / "outputs" / "hard_rewrite_seed_140.jsonl"
    output_csv = EXP_ROOT / "outputs" / "hard_rewrite_seed_140.csv"
    report_path = EXP_ROOT / "reports" / "hard_rewrite_seed_report.md"

    save_jsonl(output_jsonl, final_rows)
    save_csv(
        output_csv,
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
            "question_id",
            "question",
            "original_question",
            "answers",
            "answer_count",
            "sample_source",
            "notes",
        ],
    )

    question_lengths = [len(str(row.get("question") or "")) for row in final_rows]
    answer_counts = [int(row.get("answer_count") or 0) for row in final_rows]

    report = "\n".join(
        [
            "# 6.4 hard_rewrite 原始候选集构建报告",
            "",
            "## 1. 任务说明",
            "",
            "- 目标：为 6.4 自反思检索优化实验补充另一部分高难改写样本。",
            "- 处理方式：从 6.3 formal_500 原始问题集中随机抽样，并显式排除已经进入 historical_hard 的样本。",
            "",
            "## 2. 输入来源",
            "",
            markdown_table(
                ["来源", "文件"],
                [
                    ["source_eval_set", str(source_eval_path)],
                    ["historical_hard", str(historical_path)],
                ],
            ),
            "",
            "## 3. 抽样结果",
            "",
            f"- 原始 formal_500 样本数：{len(source_rows)}",
            f"- historical_hard 已占用样本数：{len(historical_rows)}",
            f"- 排除重复后可抽样池：{len(candidate_rows)}",
            f"- 目标抽样数量：{args.target_count}",
            f"- 实际抽样数量：{len(final_rows)}",
            "",
            "## 4. 样本统计",
            "",
            markdown_table(
                ["统计项", "数值"],
                [
                    ["平均问题长度", round(statistics.mean(question_lengths), 2) if question_lengths else 0.0],
                    ["平均答案数量", round(statistics.mean(answer_counts), 2) if answer_counts else 0.0],
                    ["最短问题长度", min(question_lengths) if question_lengths else 0],
                    ["最长问题长度", max(question_lengths) if question_lengths else 0],
                ],
            ),
            "",
            "## 5. 为什么这些样本适合作为 hard_rewrite 来源",
            "",
            "- 它们未与 `historical_hard` 重复，能够为 6.4 提供另一部分新样本来源；",
            "- 这些样本来自正式检索测试集，结构完整，保留了 `question_id` 与答案列表；",
            "- 后续通过更高难度改写后，可以构成比 6.3 更难的表达变体测试集，用于突出自反思机制的价值。",
            "",
            "## 6. 样例预览",
            "",
            "```json",
            json.dumps(final_rows[:3], ensure_ascii=False, indent=2),
            "```",
            "",
        ]
    )
    save_text(report_path, report)

    elapsed = time.perf_counter() - start
    print(
        f"[DONE] hard_rewrite 原始候选集已生成 | final={len(final_rows)} | "
        f"elapsed={elapsed:.1f}s | jsonl={output_jsonl} | csv={output_csv} | report={report_path}"
    )


if __name__ == "__main__":
    main()
