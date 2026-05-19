from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import requests


@dataclass(frozen=True)
class EvalConfig:
    name: str
    retrieval_mode: str
    enable_rerank: bool
    enable_graph: bool


EVAL_CONFIGS = [
    EvalConfig("Dense", "dense", False, False),
    EvalConfig("Hybrid", "hybrid", False, False),
    EvalConfig("Hybrid+Rerank", "hybrid", True, False),
    EvalConfig("Hybrid+Rerank+Graph", "hybrid_graph", True, True),
]


def _load_eval_set(path: Path) -> List[Dict]:
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            raw = line.strip()
            if not raw:
                continue
            item = json.loads(raw)
            for field in ("question", "gold_answer", "gold_evidence_ids", "type"):
                if field not in item:
                    raise ValueError(f"line {line_no}: missing field '{field}'")
            item["gold_evidence_ids"] = [str(x) for x in item["gold_evidence_ids"]]
            rows.append(item)
    return rows


def _char_f1(pred: str, gold: str) -> float:
    pred_chars = [c for c in (pred or "") if not c.isspace()]
    gold_chars = [c for c in (gold or "") if not c.isspace()]
    if not pred_chars or not gold_chars:
        return 0.0
    pred_counter = Counter(pred_chars)
    gold_counter = Counter(gold_chars)
    common = sum((pred_counter & gold_counter).values())
    precision = common / max(len(pred_chars), 1)
    recall = common / max(len(gold_chars), 1)
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def _tokenize_for_support(text: str) -> List[str]:
    tokens = []
    token = []
    for ch in (text or "").lower():
        if ch.isalnum():
            token.append(ch)
            continue
        if token:
            tokens.append("".join(token))
            token = []
        if "\u4e00" <= ch <= "\u9fff":
            tokens.append(ch)
    if token:
        tokens.append("".join(token))
    return tokens


def _support_ratio(answer: str, evidence_text: str) -> float:
    answer_tokens = set(_tokenize_for_support(answer))
    if not answer_tokens:
        return 0.0
    evidence_tokens = set(_tokenize_for_support(evidence_text))
    overlap = answer_tokens & evidence_tokens
    return len(overlap) / len(answer_tokens)


def _recall_at_k(retrieved_ids: Sequence[str], gold_ids: Sequence[str], k: int) -> float:
    if not gold_ids:
        return 0.0
    retrieved = set(retrieved_ids[:k])
    hits = sum(1 for gid in gold_ids if gid in retrieved)
    return hits / len(gold_ids)


def _mrr(retrieved_ids: Sequence[str], gold_ids: Sequence[str], k: int) -> float:
    gold_set = set(gold_ids)
    for rank, doc_id in enumerate(retrieved_ids[:k], start=1):
        if doc_id in gold_set:
            return 1.0 / rank
    return 0.0


def _ndcg(retrieved_ids: Sequence[str], gold_ids: Sequence[str], k: int) -> float:
    gold_set = set(gold_ids)
    dcg = 0.0
    for i, doc_id in enumerate(retrieved_ids[:k]):
        rel = 1.0 if doc_id in gold_set else 0.0
        dcg += rel / math.log2(i + 2)
    ideal_hits = min(len(gold_set), k)
    if ideal_hits == 0:
        return 0.0
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_hits))
    return dcg / idcg if idcg > 0 else 0.0


def _evidence_hit(retrieved_ids: Sequence[str], gold_ids: Sequence[str], k: int) -> float:
    gold_set = set(gold_ids)
    return 1.0 if any(doc_id in gold_set for doc_id in retrieved_ids[:k]) else 0.0


def _p95(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return ordered[index]


def _post_json(session: requests.Session, url: str, payload: Dict, timeout: int) -> Tuple[Dict, float]:
    start = time.perf_counter()
    response = session.post(url, json=payload, timeout=timeout)
    latency_ms = (time.perf_counter() - start) * 1000
    response.raise_for_status()
    return response.json(), latency_ms


def _search_docs(
    session: requests.Session,
    api_base: str,
    kb_name: str,
    question: str,
    top_k: int,
    candidate_k: int,
    config: EvalConfig,
    graph_hops: int,
    timeout: int,
) -> Tuple[List[Dict], float, bool]:
    payload = {
        "query": question,
        "knowledge_base_name": kb_name,
        "top_k": top_k,
        "score_threshold": 2.0,
        "retrieval_mode": config.retrieval_mode,
        "candidate_k": candidate_k,
        "enable_graph": config.enable_graph,
        "graph_hops": graph_hops,
        "enable_rerank": config.enable_rerank,
        "rerank_top_n": top_k,
        "return_retrieval_trace": True,
    }
    url = f"{api_base.rstrip('/')}/knowledge_base/search_docs"
    result, latency_ms = _post_json(session, url, payload, timeout)
    degraded = False
    if result:
        metadata = (result[0].get("metadata") or {})
        trace = metadata.get("retrieval_trace") or {}
        degraded = bool(trace.get("degraded_to_hybrid", False))
    return result, latency_ms, degraded


def _chat_answer(
    session: requests.Session,
    api_base: str,
    kb_name: str,
    question: str,
    top_k: int,
    candidate_k: int,
    config: EvalConfig,
    graph_hops: int,
    timeout: int,
    model: str,
) -> Tuple[str, float]:
    payload = {
        "messages": [{"role": "user", "content": question}],
        "stream": False,
        "top_k": top_k,
        "score_threshold": 2.0,
        "retrieval_mode": config.retrieval_mode,
        "candidate_k": candidate_k,
        "enable_graph": config.enable_graph,
        "graph_hops": graph_hops,
        "enable_rerank": config.enable_rerank,
        "rerank_top_n": top_k,
    }
    if model:
        payload["model"] = model
    url = f"{api_base.rstrip('/')}/knowledge_base/local_kb/{kb_name}/chat/completions"
    result, latency_ms = _post_json(session, url, payload, timeout)
    answer = ""
    choices = result.get("choices") or []
    if choices:
        message = choices[0].get("message") or {}
        answer = message.get("content") or ""
    return answer, latency_ms


def _write_csv(path: Path, rows: List[Dict], fieldnames: List[str]):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _format_pct(x: float) -> str:
    return f"{x * 100:.2f}%"


def _write_markdown_report(path: Path, summary_rows: List[Dict], detail_count: int):
    headers = [
        "Config",
        "Recall@k",
        "MRR",
        "nDCG",
        "Evidence Hit",
        "Answer Acc",
        "Hallucination",
        "Avg Latency (ms)",
        "P95 (ms)",
    ]
    lines = [
        "# RAG Evaluation Report",
        "",
        f"- Samples: {detail_count}",
        "- Compared systems: Dense / Hybrid / Hybrid+Rerank / Hybrid+Rerank+Graph",
        "- Metrics: Recall@k, MRR, nDCG, evidence hit rate, answer accuracy, hallucination rate, latency avg, P95",
        "",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in summary_rows:
        lines.append(
            "| "
            + " | ".join(
                [
                    row["config"],
                    f'{row["recall_at_k"]:.4f}',
                    f'{row["mrr"]:.4f}',
                    f'{row["ndcg"]:.4f}',
                    _format_pct(row["evidence_hit_rate"]),
                    _format_pct(row["answer_accuracy"]),
                    _format_pct(row["hallucination_rate"]),
                    f'{row["avg_latency_ms"]:.2f}',
                    f'{row["p95_latency_ms"]:.2f}',
                ]
            )
            + " |"
        )
    path.write_text("\n".join(lines), encoding="utf-8")


def evaluate(args):
    eval_set = _load_eval_set(Path(args.eval_set))
    if not args.allow_size_mismatch and len(eval_set) != args.expected_size:
        raise ValueError(
            f"evaluation set size={len(eval_set)} != expected_size={args.expected_size}. "
            "use --allow-size-mismatch to bypass this check"
        )

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    detail_rows: List[Dict] = []
    session = requests.Session()

    for config in EVAL_CONFIGS:
        for index, sample in enumerate(eval_set):
            question = sample["question"]
            gold_answer = sample["gold_answer"]
            gold_ids = [str(x) for x in sample["gold_evidence_ids"]]
            sample_type = sample["type"]

            docs, retrieval_latency_ms, degraded = _search_docs(
                session=session,
                api_base=args.api_base,
                kb_name=args.kb_name,
                question=question,
                top_k=args.top_k,
                candidate_k=args.candidate_k,
                config=config,
                graph_hops=args.graph_hops,
                timeout=args.timeout,
            )
            retrieved_ids = [str(x.get("id") or "") for x in docs if str(x.get("id") or "")]
            evidence_text = "\n".join(x.get("page_content", "") for x in docs)

            answer = ""
            generation_latency_ms = 0.0
            if args.eval_generation:
                answer, generation_latency_ms = _chat_answer(
                    session=session,
                    api_base=args.api_base,
                    kb_name=args.kb_name,
                    question=question,
                    top_k=args.top_k,
                    candidate_k=args.candidate_k,
                    config=config,
                    graph_hops=args.graph_hops,
                    timeout=args.timeout,
                    model=args.model,
                )

            total_latency_ms = retrieval_latency_ms + generation_latency_ms
            answer_f1 = _char_f1(answer, gold_answer) if args.eval_generation else 0.0
            answer_correct = 1.0 if answer_f1 >= args.answer_f1_threshold else 0.0
            support_ratio = _support_ratio(answer, evidence_text) if args.eval_generation else 0.0
            hallucination = (
                1.0
                if args.eval_generation
                and answer_correct < 1.0
                and support_ratio < args.support_ratio_threshold
                else 0.0
            )

            detail_rows.append(
                {
                    "config": config.name,
                    "sample_index": index,
                    "type": sample_type,
                    "question": question,
                    "gold_answer": gold_answer,
                    "gold_evidence_ids": "|".join(gold_ids),
                    "retrieved_ids": "|".join(retrieved_ids),
                    "recall_at_k": _recall_at_k(retrieved_ids, gold_ids, args.top_k),
                    "mrr": _mrr(retrieved_ids, gold_ids, args.top_k),
                    "ndcg": _ndcg(retrieved_ids, gold_ids, args.top_k),
                    "evidence_hit": _evidence_hit(retrieved_ids, gold_ids, args.top_k),
                    "answer": answer,
                    "answer_f1": answer_f1,
                    "answer_correct": answer_correct,
                    "support_ratio": support_ratio,
                    "hallucination": hallucination,
                    "retrieval_latency_ms": retrieval_latency_ms,
                    "generation_latency_ms": generation_latency_ms,
                    "total_latency_ms": total_latency_ms,
                    "degraded_to_hybrid": 1.0 if degraded else 0.0,
                }
            )

    # Aggregate summary
    summary_rows: List[Dict] = []
    for config in EVAL_CONFIGS:
        rows = [r for r in detail_rows if r["config"] == config.name]
        latencies = [float(r["total_latency_ms"]) for r in rows]
        summary_rows.append(
            {
                "config": config.name,
                "samples": len(rows),
                "recall_at_k": statistics.fmean(r["recall_at_k"] for r in rows),
                "mrr": statistics.fmean(r["mrr"] for r in rows),
                "ndcg": statistics.fmean(r["ndcg"] for r in rows),
                "evidence_hit_rate": statistics.fmean(r["evidence_hit"] for r in rows),
                "answer_accuracy": statistics.fmean(r["answer_correct"] for r in rows),
                "hallucination_rate": statistics.fmean(r["hallucination"] for r in rows),
                "avg_latency_ms": statistics.fmean(latencies) if latencies else 0.0,
                "p95_latency_ms": _p95(latencies),
                "degraded_to_hybrid_rate": statistics.fmean(
                    r["degraded_to_hybrid"] for r in rows
                ),
            }
        )

    detail_path = output_dir / "rag_eval_details.csv"
    summary_path = output_dir / "rag_eval_summary.csv"
    report_path = output_dir / "rag_eval_report.md"

    _write_csv(
        detail_path,
        detail_rows,
        fieldnames=[
            "config",
            "sample_index",
            "type",
            "question",
            "gold_answer",
            "gold_evidence_ids",
            "retrieved_ids",
            "recall_at_k",
            "mrr",
            "ndcg",
            "evidence_hit",
            "answer",
            "answer_f1",
            "answer_correct",
            "support_ratio",
            "hallucination",
            "retrieval_latency_ms",
            "generation_latency_ms",
            "total_latency_ms",
            "degraded_to_hybrid",
        ],
    )
    _write_csv(
        summary_path,
        summary_rows,
        fieldnames=[
            "config",
            "samples",
            "recall_at_k",
            "mrr",
            "ndcg",
            "evidence_hit_rate",
            "answer_accuracy",
            "hallucination_rate",
            "avg_latency_ms",
            "p95_latency_ms",
            "degraded_to_hybrid_rate",
        ],
    )
    _write_markdown_report(report_path, summary_rows, len(eval_set))

    print(f"[ok] detail csv: {detail_path}")
    print(f"[ok] summary csv: {summary_path}")
    print(f"[ok] report md: {report_path}")


def parse_args():
    parser = argparse.ArgumentParser(description="Offline RAG evaluation pipeline")
    parser.add_argument("--api-base", default="http://127.0.0.1:7861", help="API base URL")
    parser.add_argument("--kb-name", required=True, help="Knowledge base name")
    parser.add_argument("--eval-set", required=True, help="JSONL file path")
    parser.add_argument("--output-dir", default="outputs/eval", help="Output directory")
    parser.add_argument("--top-k", type=int, default=5, help="Top-k for retrieval")
    parser.add_argument(
        "--candidate-k",
        type=int,
        default=20,
        help="Candidate docs before rerank",
    )
    parser.add_argument("--graph-hops", type=int, default=2, help="Graph hops")
    parser.add_argument("--model", default="", help="Chat model name (empty uses server default)")
    parser.add_argument("--timeout", type=int, default=120, help="HTTP timeout (seconds)")
    parser.add_argument(
        "--expected-size",
        type=int,
        default=200,
        help="Expected eval set size",
    )
    parser.add_argument(
        "--allow-size-mismatch",
        action="store_true",
        help="Allow eval set size not equal to expected-size",
    )
    parser.add_argument(
        "--no-eval-generation",
        action="store_true",
        help="Skip answer generation and only evaluate retrieval metrics",
    )
    parser.add_argument(
        "--answer-f1-threshold",
        type=float,
        default=0.55,
        help="Threshold to count answer as correct",
    )
    parser.add_argument(
        "--support-ratio-threshold",
        type=float,
        default=0.25,
        help="Evidence support threshold for hallucination detection",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    args.eval_generation = not args.no_eval_generation
    evaluate(args)
