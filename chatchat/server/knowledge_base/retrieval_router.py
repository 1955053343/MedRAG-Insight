from __future__ import annotations

from typing import Dict, Optional

from chatchat.server.knowledge_base.reflection_schema import QueryRewriteResult, RetrievalEvaluation


MAX_TOP_K_MULTIPLIER = 2


def build_initial_retrieval_params(
    *,
    top_k: int,
    score_threshold: float,
    retrieval_mode: str,
    enable_graph: bool,
    candidate_k: Optional[int],
    enable_rerank: bool,
    rerank_top_n: Optional[int],
    reranker_model: str,
    reranker_max_length: int,
    rerank_doc_max_chars: Optional[int],
    graph_hops: int,
    graph_context_max_chars: int,
    answers_per_question: int,
) -> Dict:
    mode = retrieval_mode if retrieval_mode in {"dense", "hybrid", "hybrid_graph"} else "hybrid"
    return {
        "top_k": int(max(1, top_k)),
        "score_threshold": float(score_threshold),
        "retrieval_mode": mode,
        "enable_graph": bool(enable_graph or mode == "hybrid_graph"),
        "candidate_k": int(candidate_k) if candidate_k else None,
        "enable_rerank": bool(enable_rerank),
        "rerank_top_n": int(rerank_top_n) if rerank_top_n else None,
        "reranker_model": reranker_model,
        "reranker_max_length": int(reranker_max_length),
        "rerank_doc_max_chars": int(rerank_doc_max_chars) if rerank_doc_max_chars else None,
        "graph_hops": int(graph_hops),
        "graph_context_max_chars": int(graph_context_max_chars),
        "answers_per_question": int(max(1, answers_per_question)),
        "base_top_k": int(max(1, top_k)),
    }


def route_next_round(
    *,
    current_params: Dict,
    evaluation: RetrievalEvaluation,
    rewrite_result: Optional[QueryRewriteResult],
    graph_available: bool,
    graph_context_available: bool,
) -> Dict:
    next_params = dict(current_params)
    base_top_k = int(current_params.get("base_top_k") or current_params.get("top_k") or 5)
    max_top_k = max(base_top_k, base_top_k * MAX_TOP_K_MULTIPLIER)

    if rewrite_result:
        next_params["retrieval_mode"] = rewrite_result.suggested_retrieval_mode
        next_params["enable_graph"] = bool(rewrite_result.enable_graph)
        if rewrite_result.increase_top_k:
            next_params["top_k"] = min(max_top_k, int(current_params.get("top_k", base_top_k)) + max(1, base_top_k // 2))
    else:
        next_params["retrieval_mode"] = current_params.get("retrieval_mode", "hybrid")

    if "switch_to_hybrid_graph" in evaluation.suggested_actions:
        next_params["retrieval_mode"] = "hybrid_graph"
        next_params["enable_graph"] = True

    if "enable_graph" in evaluation.suggested_actions:
        next_params["enable_graph"] = True
        if next_params.get("retrieval_mode") == "hybrid":
            next_params["retrieval_mode"] = "hybrid_graph"

    if ("fallback_to_hybrid" in evaluation.suggested_actions) or (
        next_params.get("retrieval_mode") == "hybrid_graph"
        and (not graph_available or not graph_context_available)
    ):
        next_params["retrieval_mode"] = "hybrid"
        next_params["enable_graph"] = False

    if "increase_top_k" in evaluation.suggested_actions and not rewrite_result:
        next_params["top_k"] = min(max_top_k, int(current_params.get("top_k", base_top_k)) + max(1, base_top_k // 2))

    top_k = int(next_params.get("top_k", base_top_k))
    next_params["candidate_k"] = max(top_k * 4, int(next_params.get("candidate_k") or 0))
    return next_params
