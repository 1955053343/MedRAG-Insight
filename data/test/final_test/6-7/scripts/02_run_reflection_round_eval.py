# -*- coding: utf-8 -*-
"""
脚本用途：
运行 6.7 单组固定三轮自反思实验。每条样本只执行一次 reflect_r3，但会强制跑满 3 轮，
并为第 1/2/3 轮分别记录检索结果、评分、图谱状态和最终生成答案。
输入文件：
- data/test/final_test/6-7/configs/reflection_round_eval_config.json
- data/test/final_test/6-4/outputs/reflection_eval_set_debug_20.jsonl
- data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl
- 项目业务源码中的 build_initial_retrieval_params / evaluate_retrieval / rewrite_query / route_next_round
输出文件：
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/details.jsonl
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/answers.csv
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/raw_responses.jsonl
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/trace_details.jsonl
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/errors.jsonl
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/run_config.json
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/progress.log
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/summary_by_group.csv
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/summary_by_group.json
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/summary_by_round.csv
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/summary_by_round.json
是否调用大语言模型：
- 会；用于每轮检索评估、查询改写和每轮最终答案生成
是否调用图谱：
- 会；初始关闭，但后续轮次可按源码真实逻辑动态启停
是否高成本：
- 是；每条样本会执行 3 轮评估与改写，并为每轮生成答案
是否会改变系统状态：
- 不会；仅调用只读检索与推理链路，并将结果写入 6-7 目录
"""

from __future__ import annotations

import argparse
import asyncio
import json
import pickle
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
import sys

try:
    from langchain_core.prompts import ChatPromptTemplate
except Exception:  # pragma: no cover
    from langchain.prompts.chat import ChatPromptTemplate

from common_reflection_round import (
    EXP_ROOT,
    PROJECT_ROOT,
    ProgressLogger,
    build_group_specs,
    build_question_lookup,
    build_source_row_mapping,
    build_top_k_results,
    choose_reflection_round_eval_set,
    clean_answer_text,
    compute_hit_metrics,
    count_reflection_rewrites,
    detect_group_names,
    ensure_dir,
    extract_gold_question_id,
    extract_query,
    extract_reference_answers,
    extract_sample_id,
    load_eval_rows,
    load_json,
    mean_or_zero,
    now_str,
    percentile,
    read_question_rows,
    save_csv,
    save_json,
    save_jsonl,
    save_text,
    safe_float,
)

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from chatchat.server.chat.kb_chat import (  # noqa: E402
    DEFAULT_LOCAL_RERANKER_MODEL,
    EVIDENCE_CONSTRAINT_APPEND_PROMPT,
    EVIDENCE_REFUSAL_MESSAGE,
    _append_graph_context,
    _build_evidence_catalog,
    _build_evidence_context,
    _extract_evidence_mapping,
    _sanitize_evidence_answer,
    api_address,
    build_knowledge_matches,
    format_reference,
    get_ChatOpenAI,
    get_prompt_template,
)
from chatchat.server.chat.utils import History  # noqa: E402
from chatchat.server.knowledge_base import qa_kb  # noqa: E402
from chatchat.server.knowledge_base.adaptive_retriever import (  # noqa: E402
    AdaptiveRetrieveResult,
    adaptive_retrieve,
)
from chatchat.server.knowledge_base.kb_service.base import KBServiceFactory  # noqa: E402
from chatchat.server.knowledge_base.query_rewriter import rewrite_query  # noqa: E402
from chatchat.server.knowledge_base.retrieval_engine import retrieve_documents  # noqa: E402
from chatchat.server.knowledge_base.retrieval_evaluator import (  # noqa: E402
    evaluate_retrieval,
)
from chatchat.server.knowledge_base.retrieval_router import (  # noqa: E402
    build_initial_retrieval_params,
    route_next_round,
)


LEGACY_QA_INDEX_CACHE: Dict[str, Dict[str, Any]] = {}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="运行 6.7 单组固定三轮自反思实验")
    parser.add_argument("--debug", action="store_true", help="使用 debug 测试集")
    parser.add_argument("--formal", action="store_true", help="使用 formal 测试集")
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 条样本")
    parser.add_argument("--sample-start", type=int, default=0, help="从指定样本位置开始")
    parser.add_argument("--sample-ids", type=str, default="", help="仅运行指定 sample_id，逗号分隔")
    parser.add_argument("--groups", type=str, default="", help="兼容参数；当前仅支持 reflect_r3")
    parser.add_argument("--resume", action="store_true", help="复用最新输出目录并跳过已完成样本")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不真正执行")
    return parser.parse_args()


def load_config() -> Dict[str, Any]:
    config_path = EXP_ROOT / "configs" / "reflection_round_eval_config.json"
    if not config_path.exists():
        raise FileNotFoundError(f"未找到配置文件：{config_path}")
    return load_json(config_path)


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


def install_qa_answer_index_fallback() -> None:
    original_loader = qa_kb.load_answer_index

    def _compat_load_answer_index(kb_name: str) -> Dict[str, Any]:
        payload = original_loader(kb_name)
        if payload:
            return payload
        return load_legacy_answer_index(kb_name)

    qa_kb.load_answer_index = _compat_load_answer_index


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
            lines.append(f"参考答案{idx}：{str(answer.get('content') or '').strip()}")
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
        expanded_docs.append({"page_content": "\n".join(lines), "metadata": expanded_metadata})

    trace = dict(trace or {})
    graph_meta = trace.get("graph") or {}
    graph_context = str(graph_meta.get("context") or "")
    graph_trace = graph_meta.get("trace") or {}
    top_doc_scores: List[float] = []
    for doc in question_docs[:10]:
        metadata = dict(getattr(doc, "metadata", None) or {})
        for key in ("final_score", "rerank_score", "dense_score", "score", "relevance_score"):
            value = metadata.get(key)
            try:
                top_doc_scores.append(round(float(value), 4))
                break
            except Exception:
                continue
    return AdaptiveRetrieveResult(
        docs=expanded_docs,
        retrieval_trace=trace,
        graph_context=graph_context,
        graph_trace=graph_trace,
        top_doc_scores=top_doc_scores,
    )


def select_eval_path(args: argparse.Namespace) -> Tuple[Path, str]:
    debug_path, formal_path = choose_reflection_round_eval_set()
    if args.formal:
        return formal_path, "formal"
    if args.debug:
        return debug_path, "debug"
    return debug_path, "debug"


def choose_rows(rows: List[Dict[str, Any]], *, sample_start: int, limit: int, sample_ids: Sequence[str]) -> List[Dict[str, Any]]:
    filtered = rows
    sample_id_set = {x.strip() for x in sample_ids if x.strip()}
    if sample_id_set:
        filtered = [row for row in filtered if extract_sample_id(row) in sample_id_set]
    if sample_start > 0:
        filtered = filtered[sample_start:]
    if limit > 0:
        filtered = filtered[:limit]
    return filtered


def resolve_output_dir(run_label: str, resume: bool) -> Path:
    base = EXP_ROOT / "outputs" / "reflection_round"
    ensure_dir(base)
    if resume and base.exists():
        dirs = sorted([p for p in base.iterdir() if p.is_dir()])
        if dirs:
            return dirs[-1]
    return base / f"{now_str()}_{run_label}"


def log_progress(path: Path, message: str) -> None:
    ensure_dir(path.parent)
    with path.open("a", encoding="utf-8") as f:
        f.write(message + "\n")


def summarize_group(detail_rows: List[Dict[str, Any]], group_name: str) -> Dict[str, Any]:
    rows = [r for r in detail_rows if str(r.get("group_name")) == group_name]
    latencies = [safe_float(r.get("latency_sec")) for r in rows if not r.get("error")]
    return {
        "group_name": group_name,
        "sample_count": len(rows),
        "success_count": sum(1 for r in rows if not r.get("error")),
        "error_count": sum(1 for r in rows if r.get("error")),
        "success_rate": round(sum(1 for r in rows if not r.get("error")) / max(len(rows), 1), 6),
        "best_round_index_mean": round(mean_or_zero([safe_float(r.get("best_round_index")) for r in rows]), 6),
        "would_stop_round_mean": round(mean_or_zero([safe_float(r.get("would_stop_round")) for r in rows if r.get("would_stop_round")]), 6),
        "best_score_mean": round(mean_or_zero([safe_float(r.get("best_score")) for r in rows]), 6),
        "last_round_score_mean": round(mean_or_zero([safe_float(r.get("last_round_score")) for r in rows]), 6),
        "graph_applied_rate": round(sum(1 for r in rows if r.get("graph_applied")) / max(len(rows), 1), 6),
        "avg_reflection_round_count": round(mean_or_zero([safe_float(r.get("reflection_round_count")) for r in rows]), 6),
        "avg_rewrite_count": round(mean_or_zero([safe_float(r.get("rewrite_count")) for r in rows]), 6),
        "avg_latency_sec": round(mean_or_zero(latencies), 6),
        "p95_latency_sec": round(percentile(latencies, 0.95), 6),
    }


def summarize_by_round(trace_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[int, List[Dict[str, Any]]] = {}
    for row in trace_rows:
        grouped.setdefault(int(row.get("round_index") or 0), []).append(row)
    result: List[Dict[str, Any]] = []
    for round_index in sorted(grouped.keys()):
        rows = grouped[round_index]
        latencies = [safe_float(r.get("round_total_latency_sec")) for r in rows if not r.get("error")]
        result.append(
            {
                "round_index": round_index,
                "sample_count": len(rows),
                "accepted_rate": round(sum(1 for r in rows if r.get("accepted_by_threshold")) / max(len(rows), 1), 6),
                "graph_enabled_rate": round(sum(1 for r in rows if r.get("enable_graph")) / max(len(rows), 1), 6),
                "graph_context_available_rate": round(sum(1 for r in rows if r.get("graph_context")) / max(len(rows), 1), 6),
                "hit_at_1_mean": round(mean_or_zero([safe_float(r.get("hit_at_1")) for r in rows]), 6),
                "hit_at_3_mean": round(mean_or_zero([safe_float(r.get("hit_at_3")) for r in rows]), 6),
                "hit_at_5_mean": round(mean_or_zero([safe_float(r.get("hit_at_5")) for r in rows]), 6),
                "mrr_mean": round(mean_or_zero([safe_float(r.get("rr")) for r in rows]), 6),
                "eval_score_mean": round(mean_or_zero([safe_float(r.get("eval_score")) for r in rows]), 6),
                "latency_mean_sec": round(mean_or_zero(latencies), 6),
                "latency_p95_sec": round(percentile(latencies, 0.95), 6),
            }
        )
    return result


async def generate_answer_from_docs(
    *,
    query: str,
    docs: List[Dict[str, Any]],
    graph_context: str,
    reflection_trace: Dict[str, Any],
    retrieval_trace: Dict[str, Any],
    config: Dict[str, Any],
) -> Dict[str, Any]:
    source_documents = format_reference(config["kb_name"], docs, api_address(is_public=True))
    knowledge_matches = build_knowledge_matches(config["kb_name"], docs, api_address(is_public=True))
    enforce_evidence = bool(config.get("enforce_evidence", False))
    evidence_catalog = _build_evidence_catalog(docs) if enforce_evidence else []
    if enforce_evidence:
        context = _build_evidence_context(evidence_catalog)
    else:
        context = "\n\n".join([str(doc.get("page_content") or "") for doc in docs])
    if graph_context:
        context = _append_graph_context(context, graph_context)

    retrieval_trace = dict(retrieval_trace or {})
    retrieval_trace.setdefault("stages", {})
    retrieval_trace["stages"]["docs_count"] = len(docs)
    retrieval_trace["stages"]["context_chars"] = len(context)
    retrieval_trace["stages"]["graph_context_chars"] = len(graph_context or "")
    prompt_name = "empty" if len(docs) == 0 else "default"

    if len(source_documents) == 0:
        source_documents.append("<span style='color:red'>未找到相关文档，该回答为大模型自身能力解答！</span>")
    if len(docs) == 0 and enforce_evidence:
        payload = {
            "content": EVIDENCE_REFUSAL_MESSAGE,
            "docs": source_documents,
            "knowledge_matches": knowledge_matches,
            "retrieval_trace": retrieval_trace,
            "reflection_trace": reflection_trace,
            "graph_context": graph_context or None,
            "graph_trace": None,
            "evidence_mapping": [],
        }
        return {
            "answer_raw": EVIDENCE_REFUSAL_MESSAGE,
            "answer_clean": EVIDENCE_REFUSAL_MESSAGE,
            "source_documents": source_documents,
            "retrieval_trace": retrieval_trace,
            "graph_context": graph_context,
            "payload": payload,
        }

    prompt_template = get_prompt_template("rag", prompt_name)
    if enforce_evidence and prompt_name != "empty":
        prompt_template = f"{prompt_template.rstrip()}\n{EVIDENCE_CONSTRAINT_APPEND_PROMPT}"
    input_msg = History(role="user", content=prompt_template).to_msg_template(False)
    chat_prompt = ChatPromptTemplate.from_messages([input_msg])
    llm = get_ChatOpenAI(
        model_name=str(config["llm_model"]),
        temperature=float(config["temperature"]),
        max_tokens=int(config["max_tokens"]),
        callbacks=[],
    )
    llm_begin = time.perf_counter()
    chain = chat_prompt | llm
    llm_result = await chain.ainvoke({"context": context, "question": query})
    answer_raw = str(getattr(llm_result, "content", llm_result) or "")
    retrieval_trace["stages"]["llm_total_sec"] = round(time.perf_counter() - llm_begin, 4)
    if enforce_evidence:
        answer_clean = _sanitize_evidence_answer(answer_raw) or EVIDENCE_REFUSAL_MESSAGE
        evidence_mapping = _extract_evidence_mapping(answer_raw) if bool(config.get("return_evidence_mapping", False)) else []
    else:
        answer_clean = clean_answer_text(answer_raw)
        evidence_mapping = []
    payload = {
        "content": answer_clean,
        "docs": source_documents,
        "knowledge_matches": knowledge_matches,
        "retrieval_trace": retrieval_trace,
        "reflection_trace": reflection_trace,
        "graph_context": graph_context or None,
        "graph_trace": None,
        "evidence_mapping": evidence_mapping,
    }
    return {
        "answer_raw": answer_raw,
        "answer_clean": answer_clean,
        "source_documents": source_documents,
        "retrieval_trace": retrieval_trace,
        "graph_context": graph_context,
        "payload": payload,
    }


async def run_sample(
    *,
    sample: Dict[str, Any],
    group_spec: Any,
    config: Dict[str, Any],
    question_lookup: Dict[str, List[str]],
    source_row_mapping: Dict[Tuple[str, int], Dict[str, Any]],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    query = extract_query(sample)
    sample_id = extract_sample_id(sample)
    subset = str(sample.get("subset") or "")
    gold_question_id = extract_gold_question_id(sample)
    references = extract_reference_answers(sample)
    top_k = int(config["top_k"])
    threshold = float(config["reflection_score_threshold"])

    current_query = query
    current_params = build_initial_retrieval_params(
        top_k=top_k,
        score_threshold=float(config["score_threshold"]),
        retrieval_mode=group_spec.retrieval_mode,
        enable_graph=group_spec.enable_graph,
        candidate_k=int(config.get("candidate_k") or max(top_k * 4, 20)),
        enable_rerank=False,
        rerank_top_n=top_k,
        reranker_model=str(config.get("reranker_model") or DEFAULT_LOCAL_RERANKER_MODEL),
        reranker_max_length=int(config.get("reranker_max_length") or 512),
        rerank_doc_max_chars=config.get("rerank_doc_max_chars"),
        graph_hops=2,
        graph_context_max_chars=int(config.get("graph_context_max_chars") or 800),
        answers_per_question=int(config.get("answers_per_question") or 3),
    )

    round_rows: List[Dict[str, Any]] = []
    raw_rows: List[Dict[str, Any]] = []
    accepted_round_count = 0
    would_stop_round: Optional[int] = None
    sample_begin = time.perf_counter()

    for round_index in range(1, group_spec.forced_rounds + 1):
        round_begin = time.perf_counter()
        retrieval_begin = time.perf_counter()
        retrieve_result = await compat_adaptive_retrieve(
            query=current_query,
            knowledge_base_name=config["kb_name"],
            top_k=int(current_params["top_k"]),
            score_threshold=float(current_params["score_threshold"]),
            retrieval_mode=str(current_params["retrieval_mode"]),
            candidate_k=current_params.get("candidate_k"),
            enable_graph=bool(current_params["enable_graph"]),
            graph_hops=int(current_params["graph_hops"]),
            graph_context_max_chars=int(current_params["graph_context_max_chars"]),
            enable_rerank=False,
            rerank_top_n=current_params.get("rerank_top_n"),
            reranker_model=str(current_params["reranker_model"]),
            reranker_max_length=int(current_params["reranker_max_length"]),
            rerank_doc_max_chars=current_params.get("rerank_doc_max_chars"),
            answers_per_question=int(current_params["answers_per_question"]),
        )
        retrieval_latency = time.perf_counter() - retrieval_begin
        docs = list(retrieve_result.docs or [])
        retrieval_trace = dict(retrieve_result.retrieval_trace or {})
        graph_context = str(retrieve_result.graph_context or "")
        graph_trace = dict(retrieve_result.graph_trace or {})

        top_k_results, parse_counter = build_top_k_results(
            docs,
            question_lookup=question_lookup,
            source_row_mapping=source_row_mapping,
        )
        hit_metrics = compute_hit_metrics(top_k_results, gold_question_id)

        evaluation = await evaluate_retrieval(
            original_query=query,
            current_query=current_query,
            docs=docs,
            retrieval_trace=retrieval_trace,
            graph_context=graph_context,
            retrieval_mode=str(current_params["retrieval_mode"]),
            enable_graph=bool(current_params["enable_graph"]),
            top_k=int(current_params["top_k"]),
            previous_trace=[
                {
                    "round_index": record["round_index"],
                    "query": record["query"],
                    "overall_score": record["eval_score"],
                    "reason": record["reason"],
                }
                for record in round_rows
            ],
            model_name=str(config["llm_model"]),
            temperature=min(float(config.get("temperature") or 0.0), 0.2),
            enable_retrieval_evaluation=True,
            top_doc_scores=list(retrieve_result.top_doc_scores or []),
            reflection_score_threshold=threshold,
        )
        accepted = safe_float(evaluation.overall_score) >= threshold
        if accepted:
            accepted_round_count += 1
            if would_stop_round is None:
                would_stop_round = round_index

        partial_trace = {
            "forced_rounds": group_spec.forced_rounds,
            "current_round": round_index,
            "would_stop_round": would_stop_round,
            "rounds": [
                {
                    "round_index": record["round_index"],
                    "query": record["query"],
                    "retrieval_mode": record["retrieval_mode"],
                    "enable_graph": record["enable_graph"],
                    "overall_score": record["eval_score"],
                }
                for record in round_rows
            ]
            + [
                {
                    "round_index": round_index,
                    "query": current_query,
                    "retrieval_mode": str(current_params["retrieval_mode"]),
                    "enable_graph": bool(current_params["enable_graph"]),
                    "overall_score": round(safe_float(evaluation.overall_score), 6),
                }
            ],
        }
        answer_bundle = await generate_answer_from_docs(
            query=query,
            docs=docs,
            graph_context=graph_context,
            reflection_trace=partial_trace,
            retrieval_trace=retrieval_trace,
            config=config,
        )

        round_record = {
            "sample_id": sample_id,
            "reflection_eval_id": sample_id,
            "subset": subset,
            "query": query,
            "gold_question_id": gold_question_id,
            "answers": references,
            "group_name": group_spec.name,
            "round_index": round_index,
            "forced_rounds": group_spec.forced_rounds,
            "current_query": current_query,
            "retrieval_mode": str(current_params["retrieval_mode"]),
            "enable_graph": bool(current_params["enable_graph"]),
            "top_k": int(current_params["top_k"]),
            "doc_count": len(docs),
            "top_doc_scores": list(retrieve_result.top_doc_scores or []),
            "eval_score": round(safe_float(evaluation.overall_score), 6),
            "accepted_by_threshold": accepted,
            "would_stop_here": False,
            "reason": str(evaluation.reason or ""),
            "suggested_actions": list(getattr(evaluation, "suggested_actions", []) or []),
            "rewrite_payload": None,
            "rewritten_query": None,
            "graph_context_available": bool(graph_context),
            "graph_context_used": bool(graph_context),
            "calibration_notes": list(getattr(evaluation, "calibration_notes", []) or []),
            "matched_entities": list(getattr(evaluation, "matched_entities", []) or []),
            "missing_entities": list(getattr(evaluation, "missing_entities", []) or []),
            "graph_relations": list(getattr(evaluation, "graph_relations", []) or []),
            "strong_graph_relations": list(getattr(evaluation, "strong_graph_relations", []) or []),
            "selected_as_best": False,
            "selected_as_last": round_index == group_spec.forced_rounds,
            "error": "",
            "hit_at_1": hit_metrics["hit_at_1"],
            "hit_at_3": hit_metrics["hit_at_3"],
            "hit_at_5": hit_metrics["hit_at_5"],
            "rr": hit_metrics["rr"],
            "rank": hit_metrics["rank"],
            "top1_question_id": hit_metrics["top1_question_id"],
            "top1_content_preview": hit_metrics["top1_content_preview"],
            "top_k_results": top_k_results[:top_k],
            "question_id_parse_summary": dict(parse_counter),
            "retrieval_latency_sec": round(retrieval_latency, 6),
            "answer_raw": answer_bundle["answer_raw"],
            "answer_clean": answer_bundle["answer_clean"],
            "source_documents": answer_bundle["source_documents"],
            "graph_context": answer_bundle["graph_context"],
            "reflection_trace": partial_trace,
            "retrieval_trace": answer_bundle["retrieval_trace"],
            "round_total_latency_sec": round(time.perf_counter() - round_begin, 6),
        }

        if round_index < group_spec.forced_rounds:
            rewrite_result = await rewrite_query(
                original_query=query,
                current_query=current_query,
                evaluation=evaluation,
                previous_trace=[
                    {
                        "round_index": record["round_index"],
                        "query": record["current_query"],
                        "overall_score": record["eval_score"],
                        "reason": record["reason"],
                    }
                    for record in round_rows + [round_record]
                ],
                current_params=current_params,
                model_name=str(config["llm_model"]),
                temperature=min(max(float(config.get("temperature") or 0.1), 0.05), 0.3),
                enable_query_rewrite=True,
            )
            rewrite_payload = rewrite_result.model_dump()
            round_record["rewrite_payload"] = rewrite_payload
            round_record["rewritten_query"] = str(rewrite_result.rewritten_query or "").strip() or None
            next_params = route_next_round(
                current_params=current_params,
                evaluation=evaluation,
                rewrite_result=rewrite_result,
                graph_available=bool(graph_trace.get("available", bool(graph_context))),
                graph_context_available=bool(graph_context),
            )
            next_params["enable_rerank"] = False
            next_params["rerank_top_n"] = top_k
            next_params["reranker_model"] = str(config.get("reranker_model") or DEFAULT_LOCAL_RERANKER_MODEL)
            next_params["reranker_max_length"] = int(config.get("reranker_max_length") or 512)
            next_params["rerank_doc_max_chars"] = config.get("rerank_doc_max_chars")
            next_params["answers_per_question"] = int(config.get("answers_per_question") or 3)
            next_params["graph_hops"] = 2
            next_params["graph_context_max_chars"] = int(config.get("graph_context_max_chars") or 800)
            next_params["candidate_k"] = max(int(next_params.get("top_k", top_k)) * 4, int(config.get("candidate_k") or 20))
            current_params = next_params
            current_query = str(rewrite_result.rewritten_query or current_query).strip() or current_query

        round_rows.append(round_record)
        raw_rows.append(
            {
                "sample_id": sample_id,
                "group_name": group_spec.name,
                "round_index": round_index,
                "payload": answer_bundle["payload"],
                "evaluation": evaluation.model_dump(),
                "graph_trace": graph_trace,
            }
        )

    if would_stop_round is not None:
        for record in round_rows:
            if int(record["round_index"]) == int(would_stop_round):
                record["would_stop_here"] = True

    best_round = max(round_rows, key=lambda row: safe_float(row.get("eval_score")))
    best_round["selected_as_best"] = True
    final_trace = {
        "forced_rounds": group_spec.forced_rounds,
        "would_stop_round": would_stop_round,
        "accepted_round_count": accepted_round_count,
        "best_round_index": best_round["round_index"],
        "last_round_index": group_spec.forced_rounds,
        "best_score": best_round["eval_score"],
        "last_round_score": round_rows[-1]["eval_score"],
        "rounds": [
            {
                "round_index": record["round_index"],
                "query": record["current_query"],
                "retrieval_mode": record["retrieval_mode"],
                "enable_graph": record["enable_graph"],
                "overall_score": record["eval_score"],
                "accepted_by_threshold": record["accepted_by_threshold"],
                "would_stop_here": record["would_stop_here"],
                "selected_as_best": record["selected_as_best"],
                "selected_as_last": record["selected_as_last"],
                "rewrite": record["rewrite_payload"],
                "rewritten_query": record["rewritten_query"],
            }
            for record in round_rows
        ],
    }
    total_latency = time.perf_counter() - sample_begin
    detail = {
        "sample_id": sample_id,
        "reflection_eval_id": sample_id,
        "subset": subset,
        "query": query,
        "gold_question_id": gold_question_id,
        "answers": references,
        "group_name": group_spec.name,
        "forced_rounds": group_spec.forced_rounds,
        "would_stop_round": would_stop_round,
        "accepted_round_count": accepted_round_count,
        "best_round_index": best_round["round_index"],
        "last_round_index": group_spec.forced_rounds,
        "best_score": best_round["eval_score"],
        "last_round_score": round_rows[-1]["eval_score"],
        "answer_raw": best_round["answer_raw"],
        "answer_clean": best_round["answer_clean"],
        "source_documents": best_round["source_documents"],
        "graph_context": best_round["graph_context"],
        "reflection_trace": final_trace,
        "retrieval_trace": best_round["retrieval_trace"],
        "graph_applied": any(bool(row.get("enable_graph")) or bool(row.get("graph_context")) for row in round_rows),
        "reflection_round_count": group_spec.forced_rounds,
        "rewrite_count": count_reflection_rewrites(final_trace),
        "latency_sec": round(total_latency, 6),
        "error": "",
        "initial_hit_at_1": round_rows[0]["hit_at_1"],
        "initial_hit_at_3": round_rows[0]["hit_at_3"],
        "initial_hit_at_5": round_rows[0]["hit_at_5"],
        "initial_mrr": round_rows[0]["rr"],
        "best_hit_at_1": best_round["hit_at_1"],
        "best_hit_at_3": best_round["hit_at_3"],
        "best_hit_at_5": best_round["hit_at_5"],
        "best_mrr": best_round["rr"],
        "last_hit_at_1": round_rows[-1]["hit_at_1"],
        "last_hit_at_3": round_rows[-1]["hit_at_3"],
        "last_hit_at_5": round_rows[-1]["hit_at_5"],
        "last_mrr": round_rows[-1]["rr"],
        "round_summaries": [
            {
                "round_index": row["round_index"],
                "eval_score": row["eval_score"],
                "accepted_by_threshold": row["accepted_by_threshold"],
                "retrieval_mode": row["retrieval_mode"],
                "enable_graph": row["enable_graph"],
                "answer_clean": row["answer_clean"],
            }
            for row in round_rows
        ],
    }
    return detail, round_rows, raw_rows


async def main_async() -> None:
    args = parse_args()
    config = load_config()
    install_qa_answer_index_fallback()
    eval_path, mode_label = select_eval_path(args)
    rows = load_eval_rows(eval_path)
    effective_limit = args.limit if args.limit > 0 else int(config.get("default_sample_count") or 20)
    rows = choose_rows(
        rows,
        sample_start=max(args.sample_start, 0),
        limit=effective_limit,
        sample_ids=[x for x in args.sample_ids.split(",") if x.strip()],
    )
    group_spec = build_group_specs()["reflect_r3"]
    run_label = f"limit{len(rows)}" if effective_limit else f"{mode_label}{len(rows)}"
    output_dir = resolve_output_dir(run_label, args.resume)

    plan = {
        "mode": mode_label,
        "run_label": run_label,
        "eval_set_path": str(eval_path),
        "planned_sample_count": len(rows),
        "sample_start": args.sample_start,
        "limit": effective_limit,
        "sample_ids": [x for x in args.sample_ids.split(",") if x.strip()],
        "group_name": group_spec.name,
        "forced_rounds": group_spec.forced_rounds,
        "output_dir": str(output_dir),
        "dry_run": bool(args.dry_run),
        "per_round_answer_generation": True,
    }
    print("[PLAN] 6.7 单组固定三轮自反思实验运行计划")
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    if args.dry_run:
        print("[DRY-RUN] 仅打印计划，不真正执行。")
        return

    ensure_dir(output_dir)
    progress_log = output_dir / "progress.log"
    save_json(output_dir / "run_config.json", {**config, **plan})

    existing_ids = set()
    detail_rows: List[Dict[str, Any]] = []
    trace_rows: List[Dict[str, Any]] = []
    raw_rows: List[Dict[str, Any]] = []
    error_rows: List[Dict[str, Any]] = []
    if args.resume:
        if (output_dir / "details.jsonl").exists():
            detail_rows = load_eval_rows(output_dir / "details.jsonl")
            existing_ids = {str(r.get("sample_id")) for r in detail_rows if not r.get("error")}
        if (output_dir / "trace_details.jsonl").exists():
            trace_rows = load_eval_rows(output_dir / "trace_details.jsonl")
        if (output_dir / "raw_responses.jsonl").exists():
            raw_rows = load_eval_rows(output_dir / "raw_responses.jsonl")
        if (output_dir / "errors.jsonl").exists():
            error_rows = load_eval_rows(output_dir / "errors.jsonl")

    question_lookup = build_question_lookup(read_question_rows())
    source_row_mapping = build_source_row_mapping()
    rows_to_run = [row for row in rows if extract_sample_id(row) not in existing_ids]
    progress = ProgressLogger(total=len(rows_to_run), label="reflection_round", every=1)

    print(f"[GROUP] {group_spec.name} | sample_count={len(rows_to_run)} | forced_rounds={group_spec.forced_rounds}")
    for idx, sample in enumerate(rows_to_run, start=1):
        sample_id = extract_sample_id(sample)
        error_text = ""
        try:
            detail, sample_traces, sample_raw_rows = await run_sample(
                sample=sample,
                group_spec=group_spec,
                config=config,
                question_lookup=question_lookup,
                source_row_mapping=source_row_mapping,
            )
            detail_rows.append(detail)
            trace_rows.extend(sample_traces)
            raw_rows.extend(sample_raw_rows)
        except Exception as e:
            error_text = f"{e.__class__.__name__}: {e}"
            detail_rows.append(
                {
                    "sample_id": sample_id,
                    "reflection_eval_id": sample_id,
                    "subset": str(sample.get("subset") or ""),
                    "query": extract_query(sample),
                    "gold_question_id": extract_gold_question_id(sample),
                    "answers": extract_reference_answers(sample),
                    "group_name": group_spec.name,
                    "forced_rounds": group_spec.forced_rounds,
                    "error": error_text,
                }
            )
            error_rows.append({"sample_id": sample_id, "group_name": group_spec.name, "error": error_text})

        msg = progress.tick(
            idx,
            extra=f"sample={idx}/{len(rows_to_run)} | current_error={'yes' if error_text else 'no'}",
        )
        if msg:
            log_progress(progress_log, msg)
        save_jsonl(output_dir / "details.jsonl", detail_rows)
        save_jsonl(output_dir / "trace_details.jsonl", trace_rows)
        save_jsonl(output_dir / "raw_responses.jsonl", raw_rows)
        save_jsonl(output_dir / "errors.jsonl", error_rows)

    summary_group_rows = [summarize_group(detail_rows, group_spec.name)]
    summary_round_rows = summarize_by_round(trace_rows)
    save_csv(output_dir / "summary_by_group.csv", summary_group_rows, summary_group_rows[0].keys() if summary_group_rows else [])
    save_json(output_dir / "summary_by_group.json", {"groups": {group_spec.name: summary_group_rows[0]} if summary_group_rows else {}})
    save_csv(output_dir / "summary_by_round.csv", summary_round_rows, summary_round_rows[0].keys() if summary_round_rows else [])
    save_json(output_dir / "summary_by_round.json", summary_round_rows)
    save_csv(
        output_dir / "answers.csv",
        [
            {
                "sample_id": row.get("sample_id"),
                "round_index": row.get("round_index"),
                "group_name": row.get("group_name"),
                "subset": row.get("subset"),
                "query": row.get("query"),
                "gold_question_id": row.get("gold_question_id"),
                "eval_score": row.get("eval_score"),
                "accepted_by_threshold": row.get("accepted_by_threshold"),
                "retrieval_mode": row.get("retrieval_mode"),
                "enable_graph": row.get("enable_graph"),
                "answer_clean": row.get("answer_clean"),
                "round_total_latency_sec": row.get("round_total_latency_sec"),
            }
            for row in trace_rows
        ],
        [
            "sample_id",
            "round_index",
            "group_name",
            "subset",
            "query",
            "gold_question_id",
            "eval_score",
            "accepted_by_threshold",
            "retrieval_mode",
            "enable_graph",
            "answer_clean",
            "round_total_latency_sec",
        ],
    )

    print(
        f"[DONE] 已输出单组固定三轮自反思实验结果："
        f"{output_dir / 'details.jsonl'}、{output_dir / 'summary_by_group.csv'}、{output_dir / 'summary_by_round.csv'}"
    )


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
