# -*- coding: utf-8 -*-
"""
本脚本用于分析 Rerank 对正确结果排名的影响。
输入文件：outputs/eval_sets/qa_retrieval_debug_50.jsonl 或 outputs/eval_sets/qa_retrieval_formal_500.jsonl，以及指定知识库。
输出文件：outputs/rerank_rank_changes/{run_time}/rank_changes.jsonl、rank_change_summary.csv、rank_change_summary.json，reports/rerank_rank_change_report_{run_time}.md。
是否会构建知识库：不会。
是否会调用模型：不会调用大语言模型；会加载本地 reranker 模型，耗时中等。
是否会改变状态：不会，只读取已有知识库并在 6-3 目录下生成分析结果。
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from common import (
    DEFAULTS,
    ProgressLogger,
    build_question_lookup,
    clean_query_for_retrieval,
    dense_search,
    exp_path,
    finalize_candidates,
    get_kb_folder,
    markdown_table,
    merge_hybrid_candidates,
    bm25_search,
    project_path,
    read_questions,
    rerank_candidates,
    save_csv,
    save_json,
    save_jsonl,
    save_text,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze rerank-induced rank changes on retrieval results.")
    parser.add_argument(
        "--eval-set",
        default=str(exp_path("outputs", "eval_sets", "qa_retrieval_debug_50.jsonl")),
    )
    parser.add_argument("--kb-name", default=DEFAULTS["knowledge_bases"]["question_only"])
    parser.add_argument("--top-k", type=int, default=int(DEFAULTS["retrieval"]["top_k"]))
    parser.add_argument("--candidate-k", type=int, default=int(DEFAULTS["retrieval"]["candidate_k"]))
    parser.add_argument("--score-threshold", type=float, default=float(DEFAULTS["retrieval"]["score_threshold"]))
    parser.add_argument("--reranker-model", default=str(project_path(DEFAULTS["retrieval"]["reranker_model"])))
    parser.add_argument("--reranker-max-length", type=int, default=int(DEFAULTS["retrieval"]["reranker_max_length"]))
    parser.add_argument("--reranker-device", default=str(DEFAULTS["retrieval"]["reranker_device"]))
    return parser.parse_args()


def load_eval_set(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def find_rank(gold_qid: str, rows: List[Dict[str, Any]]) -> Optional[int]:
    for row in rows:
        if row.get("question_id") == gold_qid:
            return int(row["rank"])
    return None


def classify_change(before_rank: Optional[int], after_rank: Optional[int]) -> str:
    if before_rank is None and after_rank is None:
        return "始终未命中"
    if before_rank is None and after_rank is not None:
        return "原未命中，重排后命中"
    if before_rank is not None and after_rank is None:
        return "命中丢失"
    if before_rank and after_rank == 1 and before_rank > 1:
        return "提升到Top1"
    if before_rank and after_rank and after_rank < before_rank:
        return "排名提前但未到Top1"
    if before_rank == after_rank:
        return "排名不变"
    if before_rank and after_rank and after_rank > before_rank:
        return "排名下降"
    return "需要人工复核"


def main() -> None:
    args = parse_args()
    if not get_kb_folder(args.kb_name).exists():
        raise FileNotFoundError(f"knowledge base not found: {args.kb_name}")
    reranker_path = Path(args.reranker_model)
    if not reranker_path.exists():
        raise FileNotFoundError(f"reranker model not found: {reranker_path}")

    eval_path = Path(args.eval_set)
    if not eval_path.is_absolute():
        eval_path = project_path(str(eval_path))
    samples = load_eval_set(eval_path)
    question_lookup = build_question_lookup(read_questions())
    run_time = time.strftime("%Y%m%d_%H%M%S")
    out_dir = exp_path("outputs", "rerank_rank_changes", run_time)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows: List[Dict[str, Any]] = []
    category_counter: Counter = Counter()
    progress = ProgressLogger(total=len(samples), label="rerank_rank_changes", every=5 if len(samples) <= 100 else 20)

    for idx, sample in enumerate(samples, start=1):
        query = clean_query_for_retrieval(sample["question"])
        dense_rows = dense_search(args.kb_name, query, candidate_k=args.candidate_k, score_threshold=args.score_threshold)
        sparse_rows = bm25_search(args.kb_name, query, candidate_k=args.candidate_k)
        hybrid_rows = merge_hybrid_candidates(
            dense_rows,
            sparse_rows,
            dense_weight=float(DEFAULTS["retrieval"]["dense_weight"]),
            sparse_weight=float(DEFAULTS["retrieval"]["sparse_weight"]),
        )
        before = finalize_candidates(hybrid_rows[: args.top_k], question_lookup, top_k=args.top_k)
        after_raw = rerank_candidates(
            query=query,
            candidates=hybrid_rows[: args.candidate_k],
            top_k=args.top_k,
            model_name_or_path=str(reranker_path),
            max_length=args.reranker_max_length,
            device=args.reranker_device,
        )
        after = finalize_candidates(after_raw, question_lookup, top_k=args.top_k)
        before_rank = find_rank(sample["question_id"], before)
        after_rank = find_rank(sample["question_id"], after)
        category = classify_change(before_rank, after_rank)
        category_counter[category] += 1
        rows.append(
            {
                "sample_id": sample["sample_id"],
                "question_id": sample["question_id"],
                "query": sample["question"],
                "kb_name": args.kb_name,
                "before_rank": before_rank,
                "after_rank": after_rank,
                "change_category": category,
                "before_top_results": before,
                "after_top_results": after,
            }
        )
        progress.tick(idx, extra=f"category={category}")

    summary_rows = [{"category": key, "count": value, "ratio": round(value / len(rows), 6) if rows else 0.0} for key, value in category_counter.items()]
    save_jsonl(out_dir / "rank_changes.jsonl", rows)
    save_csv(out_dir / "rank_change_summary.csv", summary_rows, fieldnames=["category", "count", "ratio"])
    save_json(
        out_dir / "rank_change_summary.json",
        {
            "run_time": run_time,
            "eval_set": str(eval_path),
            "kb_name": args.kb_name,
            "summary": summary_rows,
        },
    )

    promoted_cases = [row for row in rows if row["change_category"] == "提升到Top1"][:5]
    report = "\n".join(
        [
            f"# 6.3 Rerank 排名变化报告（{run_time}）",
            "",
            "## 1. 统计汇总",
            "",
            markdown_table(
                ["类别", "数量", "比例"],
                [[row["category"], row["count"], row["ratio"]] for row in summary_rows] if summary_rows else [["无", 0, 0.0]],
            ),
            "",
            "## 2. 重点说明",
            "",
            f"- Top5 命中但 Top1 未命中的样本中，被 rerank 提升到 Top1 的数量：{category_counter.get('提升到Top1', 0)}",
            f"- 原未命中，rerank 后命中的样本数：{category_counter.get('原未命中，重排后命中', 0)}",
            "",
            "## 3. 典型样本（最多 5 个）",
            "",
            "```json",
            json.dumps(promoted_cases, ensure_ascii=False, indent=2),
            "```",
            "",
        ]
    )
    report_path = exp_path("reports", f"rerank_rank_change_report_{run_time}.md")
    save_text(report_path, report)
    print(f"[DONE] 已输出 rerank 排名变化分析结果：{out_dir} 和 {report_path}")


if __name__ == "__main__":
    main()
