# -*- coding: utf-8 -*-
"""
本脚本用于运行 6.4“自反思检索优化实验”的整体批量评测。
输入文件：configs/reflection_eval_config.json、6.4 正式/调试测试集、项目源码中的 adaptive_retrieve / evaluate_retrieval / rewrite_query / route_next_round。
输出文件：outputs/reflection_eval/{run_time_xxx}/details.jsonl、trace_details.jsonl、summary_by_group.csv/json、initial_base_results.jsonl、errors.jsonl、run_config.json、progress.log。
是否调用大模型：会。evaluate_retrieval 与 rewrite_query 均可能调用当前配置的大语言模型。
是否会修改知识库 / 向量库 / Neo4j：不会；只读现有知识库与测试集，不重建向量库，不写 Neo4j。
是否高成本：是。尤其是正式 200 条 + 多实验组时，会产生较长运行时间与模型调用成本。
推荐运行方式：
1. 先 dry-run 检查计划：
   python data/test/final_test/6-4/scripts/02_run_reflection_eval.py --formal --limit 10 --groups dense_reflect_r2 --dry-run
2. 再小样本验证：
   python data/test/final_test/6-4/scripts/02_run_reflection_eval.py --formal --limit 10 --groups dense_reflect_r2
3. 确认无误后再扩大到 50 或正式 200。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import pickle
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from langchain_core.documents import Document

from chatchat.server.knowledge_base.adaptive_retriever import adaptive_retrieve
from chatchat.server.knowledge_base.adaptive_retriever import AdaptiveRetrieveResult
from chatchat.server.knowledge_base.kb_service.base import KBServiceFactory
from chatchat.server.knowledge_base.query_rewriter import rewrite_query
from chatchat.server.knowledge_base.retrieval_engine import retrieve_documents
from chatchat.server.knowledge_base.retrieval_evaluator import evaluate_retrieval
from chatchat.server.knowledge_base.retrieval_router import (
    build_initial_retrieval_params,
    route_next_round,
)
from chatchat.server.reranker.reranker import LangchainReranker

from common_reflection import (
    ProgressLogger,
    actual_score_range,
    build_question_lookup,
    build_source_row_mapping,
    build_top_k_results,
    compute_hit_metrics,
    ensure_dir,
    exp_path,
    load_json,
    load_jsonl,
    now_str,
    percentile,
    read_question_rows,
    resolve_latest_reflection_run,
    save_csv,
    save_json,
    save_jsonl,
    save_text,
    safe_float,
    shorten,
)


@dataclass
class GroupConfig:
    group_name: str
    base_strategy: str
    retrieval_mode: str
    enable_rerank: bool
    max_round: int
    reflection_enabled: bool = True


LEGACY_QA_INDEX_CACHE: Dict[str, Dict[str, Any]] = {}
RERANKER_COMPAT_PATCHED = False


def ensure_reranker_predict_compat() -> None:
    global RERANKER_COMPAT_PATCHED
    if RERANKER_COMPAT_PATCHED:
        return

    def compress_documents_compat(
        self,
        documents: Sequence[Document],
        query: str,
        callbacks: Optional[Any] = None,
    ) -> Sequence[Document]:
        if len(documents) == 0:
            return []
        doc_list = list(documents)
        sentence_pairs = [[query, d.page_content] for d in doc_list]
        try:
            results = self._model.predict(
                sentence_pairs,
                batch_size=self.batch_size,
                convert_to_tensor=True,
            )
        except TypeError as e:
            # Compatibility fallback for environments where older wrappers still expect keyword args.
            if "unexpected keyword argument" in str(e):
                results = self._model.predict(
                    sentence_pairs,
                    batch_size=self.batch_size,
                    convert_to_tensor=True,
                )
            else:
                raise
        top_k = self.top_n if self.top_n < len(results) else len(results)
        values, indices = results.topk(top_k)
        final_results: List[Document] = []
        for value, index in zip(values, indices):
            doc = doc_list[index]
            doc.metadata["relevance_score"] = value
            final_results.append(doc)
        return final_results

    LangchainReranker.compress_documents = compress_documents_compat
    RERANKER_COMPAT_PATCHED = True


def get_standard_answer_index_path(kb_name: str) -> Path:
    return PROJECT_ROOT / "data" / "knowledge_base" / kb_name / "qa" / "answers.pkl"


def get_legacy_answer_index_path(kb_name: str) -> Path:
    return PROJECT_ROOT / "data" / "test" / "qa_structure_test" / "index" / f"{kb_name}.answers.pkl"


def load_legacy_answer_index(kb_name: str) -> Dict[str, Any]:
    if kb_name in LEGACY_QA_INDEX_CACHE:
        return LEGACY_QA_INDEX_CACHE[kb_name]
    path = get_legacy_answer_index_path(kb_name)
    if not path.exists():
        LEGACY_QA_INDEX_CACHE[kb_name] = {}
        return {}
    with path.open("rb") as f:
        payload = pickle.load(f)
    if not isinstance(payload, dict):
        payload = {}
    LEGACY_QA_INDEX_CACHE[kb_name] = payload
    return payload


def extract_top_doc_scores_from_docs(docs: Sequence[Any]) -> List[float]:
    scores: List[float] = []
    for doc in docs[:10]:
        metadata = dict(getattr(doc, "metadata", None) or {})
        for key in ("final_score", "rerank_score", "dense_score", "score", "relevance_score"):
            value = metadata.get(key)
            try:
                scores.append(round(float(value), 4))
                break
            except Exception:
                continue
    return scores


async def compat_adaptive_retrieve(
    *,
    query: str,
    knowledge_base_name: str,
    top_k: int,
    score_threshold: float,
    retrieval_mode: str,
    candidate_k: Optional[int],
    enable_graph: bool,
    graph_hops: int,
    graph_context_max_chars: int,
    enable_rerank: bool,
    rerank_top_n: Optional[int],
    reranker_model: str,
    reranker_max_length: int,
    rerank_doc_max_chars: Optional[int],
    answers_per_question: int,
) -> AdaptiveRetrieveResult:
    standard_index = get_standard_answer_index_path(knowledge_base_name)
    if standard_index.exists():
        return await adaptive_retrieve(
            query=query,
            knowledge_base_name=knowledge_base_name,
            top_k=top_k,
            score_threshold=score_threshold,
            retrieval_mode=retrieval_mode,
            candidate_k=candidate_k,
            enable_graph=enable_graph,
            graph_hops=graph_hops,
            graph_context_max_chars=graph_context_max_chars,
            enable_rerank=enable_rerank,
            rerank_top_n=rerank_top_n,
            reranker_model=reranker_model,
            reranker_max_length=reranker_max_length,
            rerank_doc_max_chars=rerank_doc_max_chars,
            answers_per_question=answers_per_question,
        )

    legacy_index = load_legacy_answer_index(knowledge_base_name)
    answers_by_question = legacy_index.get("answers_by_question", {}) if isinstance(legacy_index, dict) else {}
    if not answers_by_question:
        return await adaptive_retrieve(
            query=query,
            knowledge_base_name=knowledge_base_name,
            top_k=top_k,
            score_threshold=score_threshold,
            retrieval_mode=retrieval_mode,
            candidate_k=candidate_k,
            enable_graph=enable_graph,
            graph_hops=graph_hops,
            graph_context_max_chars=graph_context_max_chars,
            enable_rerank=enable_rerank,
            rerank_top_n=rerank_top_n,
            reranker_model=reranker_model,
            reranker_max_length=reranker_max_length,
            rerank_doc_max_chars=rerank_doc_max_chars,
            answers_per_question=answers_per_question,
        )

    kb = KBServiceFactory.get_service_by_name(knowledge_base_name)
    if kb is None:
        raise ValueError(f"knowledge base not found: {knowledge_base_name}")

    question_docs, trace = await asyncio.to_thread(
        retrieve_documents,
        kb=kb,
        query=query,
        top_k=top_k,
        score_threshold=score_threshold,
        retrieval_mode=retrieval_mode,
        candidate_k=candidate_k,
        enable_graph=enable_graph,
        graph_hops=graph_hops,
        enable_rerank=enable_rerank,
        rerank_top_n=rerank_top_n,
        reranker_model=reranker_model,
        reranker_max_length=reranker_max_length,
        rerank_doc_max_chars=rerank_doc_max_chars,
        graph_context_max_chars=graph_context_max_chars,
    )

    expanded_docs: List[Dict[str, Any]] = []
    expansion_stats: List[Dict[str, Any]] = []
    for doc in question_docs:
        metadata = dict(getattr(doc, "metadata", None) or {})
        question_id = str(metadata.get("question_id") or "").strip()
        if not question_id:
            continue
        answers = list(answers_by_question.get(question_id, []))[: max(1, int(answers_per_question or 1))]
        if not answers:
            continue
        lines = [f"相似问题（question_id={question_id}）：{str(getattr(doc, 'page_content', '')).strip()}"]
        for idx, answer in enumerate(answers, start=1):
            lines.append(f"参考回答{idx}：{str(answer.get('content') or '').strip()}")
        expanded_metadata = dict(metadata)
        expanded_metadata.update(
            {
                "id": f"qa::{question_id}",
                "source": "answer.csv",
                "source_file": "answer.csv",
                "question_source": "question.csv",
                "question_id": question_id,
                "answer_count_used": len(answers),
                "kb_type": "qa_separated",
                "qa_index_source": "legacy_test_index",
            }
        )
        expanded_docs.append(
            {
                "page_content": "\n".join(lines),
                "metadata": expanded_metadata,
            }
        )
        expansion_stats.append({"question_id": question_id, "answer_count_used": len(answers)})

    trace = dict(trace or {})
    trace["qa_expansion"] = {
        "answers_per_question": int(answers_per_question or 2),
        "expanded_question_count": len(expanded_docs),
        "details": expansion_stats[:20],
        "index_source": "legacy_test_index",
        "standard_index_missing": True,
    }
    graph_meta = trace.get("graph") or {}
    graph_context = str(graph_meta.get("context") or "")
    graph_trace = graph_meta.get("trace") or {}
    top_doc_scores = extract_top_doc_scores_from_docs(question_docs)
    return AdaptiveRetrieveResult(
        docs=expanded_docs,
        retrieval_trace=trace,
        graph_context=graph_context,
        graph_trace=graph_trace,
        top_doc_scores=top_doc_scores,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run 6.4 reflection retrieval evaluation.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--debug", action="store_true", help="Run on debug_20 test set.")
    mode.add_argument("--formal", action="store_true", help="Run on formal_200 test set.")
    parser.add_argument("--config", default="data/test/final_test/6-4/configs/reflection_eval_config.json")
    parser.add_argument("--groups", default="", help="Comma separated group names.")
    parser.add_argument("--include-r1-debug", action="store_true", help="Include r1 groups in debug mode.")
    parser.add_argument("--resume", action="store_true", help="Resume latest matching run directory.")
    parser.add_argument("--limit", type=int, default=0, help="Only evaluate first N filtered samples.")
    parser.add_argument("--sample-start", type=int, default=0, help="Start from sample index after filtering.")
    parser.add_argument("--sample-ids", default="", help="Only evaluate specific sample_id values, comma separated.")
    parser.add_argument("--dry-run", action="store_true", help="Only print plan and output dir, do not execute.")
    parser.add_argument("--output-dir", default="", help="Optional explicit output dir under outputs/reflection_eval.")
    return parser.parse_args()


def load_config(path_str: str) -> Dict[str, Any]:
    path = Path(path_str)
    if not path.is_absolute():
        path = Path.cwd() / path
    if not path.exists():
        raise FileNotFoundError(f"未找到配置文件：{path}")
    return load_json(path)


def build_group_catalog() -> Dict[str, GroupConfig]:
    return {
        "dense_reflect_r1": GroupConfig("dense_reflect_r1", "dense", "dense", False, 1),
        "dense_reflect_r2": GroupConfig("dense_reflect_r2", "dense", "dense", False, 2),
        "dense_reflect_r3": GroupConfig("dense_reflect_r3", "dense", "dense", False, 3),
        "hybrid_rerank_reflect_r1": GroupConfig("hybrid_rerank_reflect_r1", "hybrid_rerank", "hybrid", True, 1),
        "hybrid_rerank_reflect_r2": GroupConfig("hybrid_rerank_reflect_r2", "hybrid_rerank", "hybrid", True, 2),
        "hybrid_rerank_reflect_r3": GroupConfig("hybrid_rerank_reflect_r3", "hybrid_rerank", "hybrid", True, 3),
    }


def resolve_group_list(args: argparse.Namespace) -> List[GroupConfig]:
    catalog = build_group_catalog()
    if args.groups:
        names = [x.strip() for x in args.groups.split(",") if x.strip()]
        return [catalog[name] for name in names if name in catalog]
    if args.formal:
        names = [
            "dense_reflect_r2",
            "dense_reflect_r3",
            "hybrid_rerank_reflect_r2",
            "hybrid_rerank_reflect_r3",
        ]
    else:
        names = [
            "dense_reflect_r2",
            "dense_reflect_r3",
            "hybrid_rerank_reflect_r2",
            "hybrid_rerank_reflect_r3",
        ]
        if args.include_r1_debug:
            names = [
                "dense_reflect_r1",
                "dense_reflect_r2",
                "dense_reflect_r3",
                "hybrid_rerank_reflect_r1",
                "hybrid_rerank_reflect_r2",
                "hybrid_rerank_reflect_r3",
            ]
    return [catalog[name] for name in names]


def resolve_eval_rows(args: argparse.Namespace, config: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    eval_path_str = config["debug_set"] if args.debug else config["eval_set"]
    eval_path = Path(eval_path_str)
    if not eval_path.is_absolute():
        eval_path = Path.cwd() / eval_path
    rows = load_jsonl(eval_path)

    sample_ids = {x.strip() for x in args.sample_ids.split(",") if x.strip()}
    if sample_ids:
        rows = [row for row in rows if str(row.get("sample_id") or "") in sample_ids]

    if args.sample_start:
        rows = rows[max(0, args.sample_start) :]

    if args.limit and args.limit > 0:
        rows = rows[: args.limit]

    return rows, str(eval_path)


def build_run_label(args: argparse.Namespace, sample_count: int, full_count: int) -> str:
    if args.limit and args.limit > 0:
        return f"limit{sample_count}"
    if args.sample_ids:
        return f"custom{sample_count}"
    if args.sample_start:
        return f"start{args.sample_start}_{sample_count}"
    if args.formal:
        return f"formal{sample_count}" if sample_count == full_count else f"formal{sample_count}"
    return f"debug{sample_count}"


def resolve_output_dir(args: argparse.Namespace, run_label: str) -> Path:
    base_dir = exp_path("outputs", "reflection_eval")
    ensure_dir(base_dir)
    if args.output_dir:
        path = Path(args.output_dir)
        if not path.is_absolute():
            path = Path.cwd() / path
        return path
    if args.resume:
        candidates = [p for p in base_dir.iterdir() if p.is_dir() and p.name.endswith(f"_{run_label}")]
        if candidates:
            candidates.sort(key=lambda p: p.name)
            return candidates[-1]
    return base_dir / f"{now_str()}_{run_label}"


def log_progress(path: Path, message: str) -> None:
    ensure_dir(path.parent)
    with path.open("a", encoding="utf-8") as f:
        f.write(message + "\n")


def serialize_group_summary(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    if not rows:
        return {
            "planned_sample_count": 0,
            "actual_sample_count": 0,
            "skipped_sample_count": 0,
            "error_sample_count": 0,
        }
    final_hit1 = [safe_float(x.get("final_hit_at_1")) for x in rows]
    final_hit3 = [safe_float(x.get("final_hit_at_3")) for x in rows]
    final_hit5 = [safe_float(x.get("final_hit_at_5")) for x in rows]
    final_rr = [safe_float(x.get("final_rr")) for x in rows]
    initial_hit1 = [safe_float(x.get("initial_hit_at_1")) for x in rows]
    initial_rr = [safe_float(x.get("initial_rr")) for x in rows]
    total_latency = [safe_float(x.get("total_latency_sec")) for x in rows]
    return {
        "planned_sample_count": int(rows[0].get("planned_sample_count") or len(rows)),
        "actual_sample_count": len(rows),
        "skipped_sample_count": sum(1 for x in rows if x.get("skipped")),
        "error_sample_count": sum(1 for x in rows if x.get("error")),
        "initial_hit_at_1_mean": round(sum(initial_hit1) / max(1, len(initial_hit1)), 6),
        "final_hit_at_1_mean": round(sum(final_hit1) / max(1, len(final_hit1)), 6),
        "final_hit_at_3_mean": round(sum(final_hit3) / max(1, len(final_hit3)), 6),
        "final_hit_at_5_mean": round(sum(final_hit5) / max(1, len(final_hit5)), 6),
        "initial_mrr_mean": round(sum(initial_rr) / max(1, len(initial_rr)), 6),
        "final_mrr_mean": round(sum(final_rr) / max(1, len(final_rr)), 6),
        "avg_total_latency_sec": round(sum(total_latency) / max(1, len(total_latency)), 6),
    }


def group_rows_by_name(rows: Sequence[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row.get("group_name") or "unknown"), []).append(row)
    return grouped


async def run_one_group(
    *,
    group: GroupConfig,
    rows: Sequence[Dict[str, Any]],
    config: Dict[str, Any],
    output_dir: Path,
    question_lookup: Dict[str, List[str]],
    source_row_mapping: Dict[Tuple[str, int], Dict[str, Any]],
    mode_label: str,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    details: List[Dict[str, Any]] = []
    traces: List[Dict[str, Any]] = []
    initials: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    progress = ProgressLogger(total=len(rows), label=group.group_name, every=1)
    progress_log_path = output_dir / "progress.log"

    for idx, sample in enumerate(rows, start=1):
        sample_start = time.perf_counter()
        sample_id = str(sample.get("sample_id") or "")
        gold_qid = str(sample.get("question_id") or "")
        initial_query = str(sample.get("query") or sample.get("question") or sample.get("rewritten_question") or sample.get("original_question") or "").strip()
        subset = str(sample.get("subset") or "")
        planned_sample_count = len(rows)
        if not initial_query or not gold_qid:
            error_row = {
                "reflection_eval_id": sample_id,
                "sample_id": sample_id,
                "group_name": group.group_name,
                "error": "missing_query_or_gold_question_id",
                "subset": subset,
            }
            details.append(
                {
                    "reflection_eval_id": sample_id,
                    "sample_id": sample_id,
                    "subset": subset,
                    "query": initial_query,
                    "gold_question_id": gold_qid,
                    "group_name": group.group_name,
                    "base_strategy": group.base_strategy,
                    "reflection_enabled": group.reflection_enabled,
                    "max_round": group.max_round,
                    "planned_sample_count": planned_sample_count,
                    "actual_sample_count": 0,
                    "skipped": True,
                    "error": "missing_query_or_gold_question_id",
                }
            )
            errors.append(error_row)
            msg = progress.tick(idx, extra="skipped=missing_query_or_gold_question_id")
            if msg:
                log_progress(progress_log_path, msg)
            continue

        try:
            current_query = initial_query
            current_params = build_initial_retrieval_params(
                top_k=int(config["top_k"]),
                score_threshold=float(config["score_threshold"]),
                retrieval_mode=group.retrieval_mode,
                enable_graph=False,
                candidate_k=int(config.get("candidate_k") or int(config["top_k"]) * 4),
                enable_rerank=group.enable_rerank,
                rerank_top_n=int(config.get("rerank_top_n") or config["top_k"]),
                reranker_model=str(config["reranker_model"]),
                reranker_max_length=int(config["reranker_max_length"]),
                rerank_doc_max_chars=int(config.get("rerank_doc_max_chars") or 0) or None,
                graph_hops=2,
                graph_context_max_chars=1800,
                answers_per_question=int(config.get("answers_per_question") or 2),
            )

            round_records: List[Dict[str, Any]] = []
            best_round_index = 1
            best_score = -1.0
            best_record: Optional[Dict[str, Any]] = None
            retrieval_total_latency = 0.0
            evaluator_total_latency = 0.0
            rewrite_total_latency = 0.0
            rewrite_count = 0
            trace_id = f"{group.group_name}::{sample_id}"
            stop_reason = "unknown"

            for round_index in range(1, group.max_round + 1):
                round_begin = time.perf_counter()

                retrieval_begin = time.perf_counter()
                retrieve_result = await compat_adaptive_retrieve(
                    query=current_query,
                    knowledge_base_name=str(config["default_kb_name"]),
                    top_k=int(current_params["top_k"]),
                    score_threshold=float(current_params["score_threshold"]),
                    retrieval_mode=str(current_params["retrieval_mode"]),
                    candidate_k=current_params.get("candidate_k"),
                    enable_graph=False,
                    graph_hops=int(current_params.get("graph_hops") or 2),
                    graph_context_max_chars=int(current_params.get("graph_context_max_chars") or 1800),
                    enable_rerank=bool(current_params["enable_rerank"]),
                    rerank_top_n=current_params.get("rerank_top_n"),
                    reranker_model=str(current_params["reranker_model"]),
                    reranker_max_length=int(current_params["reranker_max_length"]),
                    rerank_doc_max_chars=current_params.get("rerank_doc_max_chars"),
                    answers_per_question=int(current_params["answers_per_question"]),
                )
                retrieval_latency = time.perf_counter() - retrieval_begin
                retrieval_total_latency += retrieval_latency

                top_k_results, parse_counter = build_top_k_results(
                    retrieve_result.docs,
                    question_lookup=question_lookup,
                    source_row_mapping=source_row_mapping,
                )
                hit_metrics = compute_hit_metrics(top_k_results, gold_qid)

                evaluator_begin = time.perf_counter()
                evaluation = await evaluate_retrieval(
                    original_query=initial_query,
                    current_query=current_query,
                    docs=retrieve_result.docs,
                    retrieval_trace=retrieve_result.retrieval_trace,
                    graph_context="",
                    retrieval_mode=str(group.retrieval_mode),
                    enable_graph=False,
                    top_k=int(current_params["top_k"]),
                    previous_trace=[{"round_index": x["round_index"], "overall_score": x["eval_score"], "query": x["query"]} for x in round_records],
                    model_name=str(config["llm_model_name"]),
                    temperature=float(config.get("temperature") or 0.1),
                    enable_retrieval_evaluation=bool(config.get("enable_retrieval_evaluation", True)),
                    top_doc_scores=retrieve_result.top_doc_scores,
                    reflection_score_threshold=float(config["reflection_score_threshold"]),
                )
                evaluator_latency = time.perf_counter() - evaluator_begin
                evaluator_total_latency += evaluator_latency

                rewrite_latency = 0.0
                rewrite_payload: Optional[Dict[str, Any]] = None
                rewrite_query_text: str = ""
                should_rewrite = bool(evaluation.need_rewrite)
                round_stop_reason = ""

                round_record = {
                    "trace_id": trace_id,
                    "reflection_eval_id": sample_id,
                    "sample_id": sample_id,
                    "subset": subset,
                    "group_name": group.group_name,
                    "base_strategy": group.base_strategy,
                    "round_index": round_index,
                    "query": current_query,
                    "retrieval_strategy": group.base_strategy,
                    "top_k_results": top_k_results,
                    "question_id_parse_modes": dict(parse_counter),
                    "hit_at_1": hit_metrics["hit_at_1"],
                    "hit_at_3": hit_metrics["hit_at_3"],
                    "hit_at_5": hit_metrics["hit_at_5"],
                    "rr": hit_metrics["rr"],
                    "rank": hit_metrics["rank"],
                    "top1_question_id": hit_metrics["top1_question_id"],
                    "top1_content_preview": hit_metrics["top1_content_preview"],
                    "retrieval_latency_sec": round(retrieval_latency, 6),
                    "eval_score": round(float(evaluation.overall_score), 6),
                    "eval_reason": str(evaluation.reason or ""),
                    "evaluator_latency_sec": round(evaluator_latency, 6),
                    "should_rewrite": should_rewrite,
                    "rewrite_query": "",
                    "rewrite_latency_sec": 0.0,
                    "stop_reason": "",
                    "round_latency_sec": 0.0,
                    "retrieval_trace": retrieve_result.retrieval_trace,
                    "graph_trace": retrieve_result.graph_trace,
                    "top_doc_scores": retrieve_result.top_doc_scores,
                    "suggested_actions": list(evaluation.suggested_actions),
                    "matched_entities": list(evaluation.matched_entities),
                    "missing_entities": list(evaluation.missing_entities),
                    "graph_relations": list(evaluation.graph_relations),
                    "strong_graph_relations": list(evaluation.strong_graph_relations),
                }

                if float(evaluation.overall_score) > best_score:
                    best_score = float(evaluation.overall_score)
                    best_round_index = round_index
                    best_record = dict(round_record)

                accepted = float(evaluation.overall_score) >= float(config["reflection_score_threshold"])
                if accepted:
                    round_stop_reason = "accepted_score_threshold"
                elif round_index >= group.max_round:
                    round_stop_reason = "max_round_reached"
                else:
                    rewrite_begin = time.perf_counter()
                    rewrite_result = await rewrite_query(
                        original_query=initial_query,
                        current_query=current_query,
                        evaluation=evaluation,
                        previous_trace=[
                            {
                                "round_index": x["round_index"],
                                "query": x["query"],
                                "overall_score": x["eval_score"],
                                "reason": x["eval_reason"],
                            }
                            for x in round_records + [round_record]
                        ],
                        current_params=current_params,
                        model_name=str(config["llm_model_name"]),
                        temperature=min(max(float(config.get("temperature") or 0.1), 0.05), 0.3),
                        enable_query_rewrite=bool(config.get("enable_query_rewrite", True)),
                    )
                    rewrite_latency = time.perf_counter() - rewrite_begin
                    rewrite_total_latency += rewrite_latency
                    rewrite_count += 1
                    rewrite_payload = rewrite_result.model_dump()
                    rewrite_query_text = str(rewrite_result.rewritten_query or "").strip()
                    routed = route_next_round(
                        current_params=current_params,
                        evaluation=evaluation,
                        rewrite_result=rewrite_result,
                        graph_available=False,
                        graph_context_available=False,
                    )
                    # 6.4 固定策略实验：每轮重新锁定底层检索链路。
                    routed["retrieval_mode"] = group.retrieval_mode
                    routed["enable_graph"] = False
                    routed["enable_rerank"] = group.enable_rerank
                    routed["rerank_top_n"] = int(config.get("rerank_top_n") or config["top_k"])
                    routed["reranker_model"] = str(config["reranker_model"])
                    routed["reranker_max_length"] = int(config["reranker_max_length"])
                    routed["rerank_doc_max_chars"] = int(config.get("rerank_doc_max_chars") or 0) or None
                    routed["answers_per_question"] = int(config.get("answers_per_question") or 2)
                    routed["graph_hops"] = 2
                    routed["graph_context_max_chars"] = 1800
                    routed["candidate_k"] = max(int(routed.get("top_k", config["top_k"])) * 4, int(config.get("candidate_k") or int(config["top_k"]) * 4))
                    current_params = routed
                    current_query = rewrite_query_text or current_query
                    round_stop_reason = "rewrite_and_continue"

                round_record["rewrite_query"] = rewrite_query_text
                round_record["rewrite_latency_sec"] = round(rewrite_latency, 6)
                round_record["rewrite_payload"] = rewrite_payload
                round_record["stop_reason"] = round_stop_reason
                round_record["round_latency_sec"] = round(time.perf_counter() - round_begin, 6)
                round_records.append(round_record)
                traces.append(round_record)

                if accepted or round_index >= group.max_round:
                    stop_reason = round_stop_reason
                    break

            first_record = round_records[0]
            final_record = best_record or first_record
            initials.append(
                {
                    "reflection_eval_id": sample_id,
                    "sample_id": sample_id,
                    "subset": subset,
                    "group_name": group.group_name,
                    "base_strategy": group.base_strategy,
                    "initial_query": initial_query,
                    "initial_top_k_results": first_record["top_k_results"],
                    "initial_hit_at_1": first_record["hit_at_1"],
                    "initial_hit_at_3": first_record["hit_at_3"],
                    "initial_hit_at_5": first_record["hit_at_5"],
                    "initial_rr": first_record["rr"],
                    "initial_retrieval_latency_sec": first_record["retrieval_latency_sec"],
                }
            )

            total_latency = time.perf_counter() - sample_start
            details.append(
                {
                    "reflection_eval_id": sample_id,
                    "sample_id": sample_id,
                    "subset": subset,
                    "query": initial_query,
                    "gold_question_id": gold_qid,
                    "group_name": group.group_name,
                    "base_strategy": group.base_strategy,
                    "reflection_enabled": group.reflection_enabled,
                    "max_round": group.max_round,
                    "planned_sample_count": planned_sample_count,
                    "actual_sample_count": 1,
                    "skipped": False,
                    "initial_hit_at_1": first_record["hit_at_1"],
                    "initial_hit_at_3": first_record["hit_at_3"],
                    "initial_hit_at_5": first_record["hit_at_5"],
                    "initial_rr": first_record["rr"],
                    "initial_rank": first_record.get("rank"),
                    "initial_retrieval_latency_sec": first_record["retrieval_latency_sec"],
                    "initial_top_k_results": first_record["top_k_results"],
                    "final_query": final_record["query"],
                    "final_round": best_round_index,
                    "final_score": round(safe_float(final_record["eval_score"]), 6),
                    "final_hit_at_1": final_record["hit_at_1"],
                    "final_hit_at_3": final_record["hit_at_3"],
                    "final_hit_at_5": final_record["hit_at_5"],
                    "final_rr": final_record["rr"],
                    "final_rank": final_record.get("rank"),
                    "final_top_k_results": final_record["top_k_results"],
                    "best_round": best_round_index,
                    "best_score": round(best_score, 6),
                    "score_first": round(safe_float(first_record["eval_score"]), 6),
                    "score_best": round(best_score, 6),
                    "score_improvement": round(best_score - safe_float(first_record["eval_score"]), 6),
                    "round_count": len(round_records),
                    "rewrite_count": rewrite_count,
                    "used_reflection": bool(rewrite_count > 0),
                    "retrieval_total_latency_sec": round(retrieval_total_latency, 6),
                    "evaluator_total_latency_sec": round(evaluator_total_latency, 6),
                    "rewrite_total_latency_sec": round(rewrite_total_latency, 6),
                    "total_latency_sec": round(total_latency, 6),
                    "reflection_extra_latency_sec": round(max(0.0, total_latency - safe_float(first_record["retrieval_latency_sec"])), 6),
                    "trace_id": trace_id,
                    "stop_reason": stop_reason,
                    "error": "",
                }
            )
            msg = progress.tick(
                idx,
                extra=(
                    f"rounds={len(round_records)} | best_round={best_round_index} | "
                    f"initial_hit1={first_record['hit_at_1']} | final_hit1={final_record['hit_at_1']}"
                ),
            )
            if msg:
                log_progress(progress_log_path, msg)
        except Exception as e:
            err_msg = f"{e.__class__.__name__}: {e}"
            details.append(
                {
                    "reflection_eval_id": sample_id,
                    "sample_id": sample_id,
                    "subset": subset,
                    "query": initial_query,
                    "gold_question_id": gold_qid,
                    "group_name": group.group_name,
                    "base_strategy": group.base_strategy,
                    "reflection_enabled": group.reflection_enabled,
                    "max_round": group.max_round,
                    "planned_sample_count": planned_sample_count,
                    "actual_sample_count": 0,
                    "skipped": False,
                    "error": err_msg,
                }
            )
            errors.append(
                {
                    "reflection_eval_id": sample_id,
                    "sample_id": sample_id,
                    "subset": subset,
                    "group_name": group.group_name,
                    "error": err_msg,
                }
            )
            msg = progress.tick(idx, extra=f"error={shorten(err_msg, 80)}")
            if msg:
                log_progress(progress_log_path, msg)
    return details, traces, initials, errors


async def main_async() -> None:
    args = parse_args()
    if not args.formal and not args.debug:
        args.debug = True

    ensure_reranker_predict_compat()
    config = load_config(args.config)
    groups = resolve_group_list(args)
    if not groups:
        raise ValueError("未解析到任何实验组。")

    base_rows, eval_path = resolve_eval_rows(args, config)
    full_count = len(load_jsonl(Path.cwd() / config["debug_set" if args.debug else "eval_set"]))
    run_label = build_run_label(args, len(base_rows), full_count)
    output_dir = resolve_output_dir(args, run_label)

    plan = {
        "mode": "formal" if args.formal else "debug",
        "run_label": run_label,
        "eval_set_path": eval_path,
        "group_names": [g.group_name for g in groups],
        "planned_sample_count": len(base_rows),
        "sample_start": args.sample_start,
        "limit": args.limit,
        "sample_ids": [x.strip() for x in args.sample_ids.split(",") if x.strip()],
        "output_dir": str(output_dir),
        "dry_run": bool(args.dry_run),
        "include_r1_debug": bool(args.include_r1_debug),
    }

    print("[PLAN] 6.4 自反思实验运行计划")
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    if args.dry_run:
        print("[DRY-RUN] 仅打印计划，不执行检索与自反思。")
        return

    ensure_dir(output_dir)
    progress_log_path = output_dir / "progress.log"
    save_json(output_dir / "run_config.json", {**config, **plan})
    log_progress(progress_log_path, "[START] reflection evaluation")

    existing_done_keys = set()
    all_details: List[Dict[str, Any]] = []
    all_traces: List[Dict[str, Any]] = []
    all_initials: List[Dict[str, Any]] = []
    all_errors: List[Dict[str, Any]] = []

    if args.resume and (output_dir / "details.jsonl").exists():
        existing_rows = load_jsonl(output_dir / "details.jsonl")
        all_details.extend(existing_rows)
        existing_done_keys = {
            (str(row.get("group_name") or ""), str(row.get("sample_id") or ""))
            for row in existing_rows
            if not row.get("error")
        }
        if (output_dir / "trace_details.jsonl").exists():
            all_traces.extend(load_jsonl(output_dir / "trace_details.jsonl"))
        if (output_dir / "initial_base_results.jsonl").exists():
            all_initials.extend(load_jsonl(output_dir / "initial_base_results.jsonl"))
        if (output_dir / "errors.jsonl").exists():
            all_errors.extend(load_jsonl(output_dir / "errors.jsonl"))
        print(f"[RESUME] 已加载历史结果 | done={len(existing_done_keys)} | output_dir={output_dir}")

    question_lookup = build_question_lookup(read_question_rows())
    source_row_mapping = build_source_row_mapping()

    for group in groups:
        group_rows = [row for row in base_rows if (group.group_name, str(row.get("sample_id") or "")) not in existing_done_keys]
        print(f"[GROUP] {group.group_name} | sample_count={len(group_rows)} | max_round={group.max_round}")
        if not group_rows:
            log_progress(progress_log_path, f"[SKIP] {group.group_name} 无需执行，全部样本已完成。")
            continue
        details, traces, initials, errors = await run_one_group(
            group=group,
            rows=group_rows,
            config=config,
            output_dir=output_dir,
            question_lookup=question_lookup,
            source_row_mapping=source_row_mapping,
            mode_label="formal" if args.formal else "debug",
        )
        all_details.extend(details)
        all_traces.extend(traces)
        all_initials.extend(initials)
        all_errors.extend(errors)

        grouped = [row for row in all_details if str(row.get("group_name") or "") == group.group_name]
        summary = serialize_group_summary(grouped)
        log_progress(
            progress_log_path,
            f"[GROUP-DONE] {group.group_name} | actual={summary['actual_sample_count']} | "
            f"errors={summary['error_sample_count']} | final_hit1={summary.get('final_hit_at_1_mean', 0):.4f}",
        )

        save_jsonl(output_dir / "details.jsonl", all_details)
        save_jsonl(output_dir / "trace_details.jsonl", all_traces)
        save_jsonl(output_dir / "initial_base_results.jsonl", all_initials)
        save_jsonl(output_dir / "errors.jsonl", all_errors)

    grouped = group_rows_by_name(all_details)
    summary_rows: List[Dict[str, Any]] = []
    summary_json: Dict[str, Any] = {
        "planned_sample_count": len(base_rows),
        "actual_sample_count": len(all_details),
        "skipped_sample_count": sum(1 for x in all_details if x.get("skipped")),
        "error_sample_count": sum(1 for x in all_details if x.get("error")),
        "groups": {},
        "score_range": {},
    }
    for group_name, rows in grouped.items():
        summary = serialize_group_summary(rows)
        summary["group_name"] = group_name
        summary_rows.append(summary)
        summary_json["groups"][group_name] = summary

    min_score, max_score = actual_score_range(all_traces)
    summary_json["score_range"] = {"min": min_score, "max": max_score}
    save_csv(
        output_dir / "summary_by_group.csv",
        summary_rows,
        [
            "group_name",
            "planned_sample_count",
            "actual_sample_count",
            "skipped_sample_count",
            "error_sample_count",
            "initial_hit_at_1_mean",
            "final_hit_at_1_mean",
            "final_hit_at_3_mean",
            "final_hit_at_5_mean",
            "initial_mrr_mean",
            "final_mrr_mean",
            "avg_total_latency_sec",
        ],
    )
    save_json(output_dir / "summary_by_group.json", summary_json)
    save_jsonl(output_dir / "details.jsonl", all_details)
    save_jsonl(output_dir / "trace_details.jsonl", all_traces)
    save_jsonl(output_dir / "initial_base_results.jsonl", all_initials)
    save_jsonl(output_dir / "errors.jsonl", all_errors)

    print(
        f"[DONE] 已输出自反思实验结果：{output_dir / 'details.jsonl'}、"
        f"{output_dir / 'summary_by_group.csv'}、{output_dir / 'summary_by_group.json'}"
    )


if __name__ == "__main__":
    asyncio.run(main_async())
