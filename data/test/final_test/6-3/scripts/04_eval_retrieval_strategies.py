# -*- coding: utf-8 -*-
"""
本脚本用于在固定知识库组织方式下比较 Dense、BM25、Hybrid、Hybrid + Rerank 的检索效果。
输入文件：outputs/eval_sets/qa_retrieval_debug_50.jsonl 或 outputs/eval_sets/qa_retrieval_formal_500.jsonl，以及指定知识库。
输出文件：outputs/retrieval_strategies/{run_time}/details.jsonl、summary.csv、summary.json，reports/retrieval_strategies_report_{run_time}.md。
是否会构建知识库：不会。
是否会调用模型：不会调用大语言模型；Hybrid + Rerank 会加载本地 reranker 模型，耗时相对更高。
是否会改变状态：不会，只读取已有知识库并在 6-3 目录下生成实验结果。
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any, Dict, List

from common import (
    DEFAULTS,
    EvalSummary,
    ProgressLogger,
    build_question_lookup,
    clean_query_for_retrieval,
    compute_hit_metrics,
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
    summarize_numeric,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare retrieval strategies on a fixed QA KB.")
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


def retrieve_by_strategy(
    strategy: str,
    kb_name: str,
    query: str,
    top_k: int,
    candidate_k: int,
    score_threshold: float,
    reranker_model: str,
    reranker_max_length: int,
    reranker_device: str,
) -> List[Dict[str, Any]]:
    if strategy == "dense":
        return dense_search(kb_name, query, candidate_k=candidate_k, score_threshold=score_threshold)[:top_k]
    if strategy == "bm25":
        return bm25_search(kb_name, query, candidate_k=candidate_k)[:top_k]
    dense_rows = dense_search(kb_name, query, candidate_k=candidate_k, score_threshold=score_threshold)
    sparse_rows = bm25_search(kb_name, query, candidate_k=candidate_k)
    hybrid_rows = merge_hybrid_candidates(
        dense_rows,
        sparse_rows,
        dense_weight=float(DEFAULTS["retrieval"]["dense_weight"]),
        sparse_weight=float(DEFAULTS["retrieval"]["sparse_weight"]),
    )
    if strategy == "hybrid":
        return hybrid_rows[:top_k]
    if strategy == "hybrid_rerank":
        reranker_path = Path(reranker_model)
        if not reranker_path.exists():
            raise FileNotFoundError(f"reranker model not found: {reranker_model}")
        return rerank_candidates(
            query=query,
            candidates=hybrid_rows[:candidate_k],
            top_k=top_k,
            model_name_or_path=reranker_model,
            max_length=reranker_max_length,
            device=reranker_device,
        )
    raise ValueError(f"unsupported strategy: {strategy}")


def run_group(
    strategy: str,
    kb_name: str,
    samples: List[Dict[str, Any]],
    question_lookup: Dict[str, List[str]],
    args: argparse.Namespace,
) -> Dict[str, Any]:
    print(f"[GROUP] strategy={strategy} | kb={kb_name}")
    detail_rows: List[Dict[str, Any]] = []
    latencies: List[float] = []
    hit1 = hit3 = hit5 = 0
    rr_sum = 0.0
    progress = ProgressLogger(total=len(samples), label=f"{strategy}", every=5 if len(samples) <= 100 else 20)

    for idx, sample in enumerate(samples, start=1):
        query = clean_query_for_retrieval(sample["question"])
        begin = time.perf_counter()
        candidates = retrieve_by_strategy(
            strategy=strategy,
            kb_name=kb_name,
            query=query,
            top_k=args.top_k,
            candidate_k=args.candidate_k,
            score_threshold=args.score_threshold,
            reranker_model=args.reranker_model,
            reranker_max_length=args.reranker_max_length,
            reranker_device=args.reranker_device,
        )
        latency = time.perf_counter() - begin
        latencies.append(latency)
        top_results = finalize_candidates(candidates, question_lookup, args.top_k)
        metrics = compute_hit_metrics(sample["question_id"], top_results)
        hit1 += metrics["hit_at_1"]
        hit3 += metrics["hit_at_3"]
        hit5 += metrics["hit_at_5"]
        rr_sum += metrics["rr"]
        detail_rows.append(
            {
                "sample_id": sample["sample_id"],
                "question_id": sample["question_id"],
                "query": sample["question"],
                "kb_name": kb_name,
                "strategy": strategy,
                "top_k_results": top_results,
                "hit_at_1": metrics["hit_at_1"],
                "hit_at_3": metrics["hit_at_3"],
                "hit_at_5": metrics["hit_at_5"],
                "rr": metrics["rr"],
                "latency_sec": round(latency, 6),
            }
        )
        progress.tick(idx, extra=f"latency={latency:.3f}s")

    stats = summarize_numeric(latencies)
    summary = EvalSummary(
        group_name=strategy,
        sample_count=len(samples),
        judgeable_sample_count=len(samples),
        hit_at_1=round(hit1 / len(samples), 6) if samples else 0.0,
        hit_at_3=round(hit3 / len(samples), 6) if samples else 0.0,
        hit_at_5=round(hit5 / len(samples), 6) if samples else 0.0,
        mrr=round(rr_sum / len(samples), 6) if samples else 0.0,
        latency_mean_sec=stats["mean"],
        latency_p95_sec=stats["p95"],
    )
    return {"details": detail_rows, "summary": summary.to_dict()}


def main() -> None:
    args = parse_args()
    if not get_kb_folder(args.kb_name).exists():
        raise FileNotFoundError(f"knowledge base not found: {args.kb_name}")
    eval_path = Path(args.eval_set)
    if not eval_path.is_absolute():
        eval_path = project_path(str(eval_path))
    samples = load_eval_set(eval_path)
    question_lookup = build_question_lookup(read_questions())
    run_time = time.strftime("%Y%m%d_%H%M%S")
    out_dir = exp_path("outputs", "retrieval_strategies", run_time)
    out_dir.mkdir(parents=True, exist_ok=True)

    strategies = ["dense", "bm25", "hybrid", "hybrid_rerank"]
    all_details: List[Dict[str, Any]] = []
    summary_rows: List[Dict[str, Any]] = []
    skipped: List[Dict[str, str]] = []

    for strategy in strategies:
        try:
            result = run_group(strategy, args.kb_name, samples, question_lookup, args)
        except Exception as exc:
            print(f"[SKIP] strategy={strategy} | reason={exc}")
            skipped.append({"strategy": strategy, "reason": repr(exc)})
            continue
        all_details.extend(result["details"])
        summary_rows.append(result["summary"])

    details_path = out_dir / "details.jsonl"
    summary_csv_path = out_dir / "summary.csv"
    summary_json_path = out_dir / "summary.json"
    save_jsonl(details_path, all_details)
    save_csv(
        summary_csv_path,
        summary_rows,
        fieldnames=[
            "group_name",
            "sample_count",
            "judgeable_sample_count",
            "hit_at_1",
            "hit_at_3",
            "hit_at_5",
            "mrr",
            "latency_mean_sec",
            "latency_p95_sec",
        ],
    )
    save_json(
        summary_json_path,
        {
            "run_time": run_time,
            "eval_set": str(eval_path),
            "kb_name": args.kb_name,
            "groups": summary_rows,
            "skipped": skipped,
        },
    )

    report_rows = [
        [row["group_name"], row["hit_at_1"], row["hit_at_3"], row["hit_at_5"], row["mrr"], row["latency_mean_sec"], row["latency_p95_sec"]]
        for row in summary_rows
    ]
    report = "\n".join(
        [
            f"# 6.3 检索策略对比报告（{run_time}）",
            "",
            "## 1. 实验目的",
            "",
            "在固定知识库组织方式下比较 Dense、BM25、Hybrid、Hybrid + Rerank 的检索效果差异。",
            "",
            "## 2. 固定条件",
            "",
            f"- 知识库：`{args.kb_name}`",
            f"- 测试集：`{eval_path}`",
            f"- top_k：{args.top_k}",
            f"- candidate_k：{args.candidate_k}",
            "",
            "## 3. 结果汇总",
            "",
            markdown_table(
                ["策略", "Hit@1", "Hit@3", "Hit@5", "MRR", "Latency Mean(s)", "Latency P95(s)"],
                report_rows if report_rows else [["无有效结果", "-", "-", "-", "-", "-", "-"]],
            ),
            "",
            "## 4. 解释提示",
            "",
            "- Dense 更偏语义相似。",
            "- BM25 更偏关键词匹配。",
            "- Hybrid 同时考虑语义与关键词。",
            "- Rerank 主要影响排序位置，尤其适合观察 Hit@1 和 MRR 是否改善。",
            "",
            "## 5. 跳过项",
            "",
            json.dumps(skipped, ensure_ascii=False, indent=2),
            "",
        ]
    )
    report_path = exp_path("reports", f"retrieval_strategies_report_{run_time}.md")
    save_text(report_path, report)
    print(f"[DONE] 已输出：{details_path}、{summary_csv_path}、{summary_json_path}、{report_path}")


if __name__ == "__main__":
    main()
