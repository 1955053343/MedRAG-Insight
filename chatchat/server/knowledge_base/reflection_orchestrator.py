from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, List, Optional

from chatchat.server.knowledge_base.adaptive_retriever import adaptive_retrieve
from chatchat.server.knowledge_base.query_rewriter import rewrite_query
from chatchat.server.knowledge_base.reflection_schema import (
    ReflectionResultBundle,
    ReflectionRoundTrace,
    ReflectionStatus,
    RetrievalEvaluation,
)
from chatchat.server.knowledge_base.retrieval_evaluator import evaluate_retrieval, fallback_evaluation
from chatchat.server.knowledge_base.retrieval_router import (
    build_initial_retrieval_params,
    route_next_round,
)
from chatchat.utils import build_logger


logger = build_logger()


async def _emit_status(
    callback: Optional[Callable[[ReflectionStatus], Awaitable[None]]],
    *,
    stage: str,
    round_index: Optional[int],
    message: str,
    query: Optional[str] = None,
    retrieval_mode: Optional[str] = None,
    enable_graph: Optional[bool] = None,
    score: Optional[float] = None,
) -> None:
    if callback is None:
        return
    await callback(
        ReflectionStatus(
            stage=stage,
            round_index=round_index,
            message=message,
            query=query,
            retrieval_mode=retrieval_mode,
            enable_graph=enable_graph,
            score=score,
        )
    )


async def run_reflection_rag(
    *,
    original_query: str,
    knowledge_base_name: str,
    top_k: int,
    score_threshold: float,
    retrieval_mode: str,
    enable_graph: bool,
    candidate_k: Optional[int],
    graph_hops: int,
    graph_context_max_chars: int,
    enable_rerank: bool,
    rerank_top_n: Optional[int],
    reranker_model: str,
    reranker_max_length: int,
    rerank_doc_max_chars: Optional[int],
    answers_per_question: int,
    model_name: str,
    temperature: float,
    max_reflection_rounds: int,
    reflection_score_threshold: float,
    enable_query_rewrite: bool,
    enable_retrieval_evaluation: bool,
    reflection_graph_context_mode: str,
    status_callback: Optional[Callable[[ReflectionStatus], Awaitable[None]]] = None,
) -> ReflectionResultBundle:
    rounds: List[ReflectionRoundTrace] = []
    best_round_docs: List[Dict[str, Any]] = []
    best_round_index = 1
    best_score = -1.0
    best_query = original_query
    best_graph_context = ""
    best_graph_trace: Dict[str, Any] = {}
    best_retrieval_trace: Dict[str, Any] = {}
    best_evaluation: RetrievalEvaluation = fallback_evaluation(docs=[], top_doc_scores=[], graph_context="")
    current_query = original_query
    current_params = build_initial_retrieval_params(
        top_k=top_k,
        score_threshold=score_threshold,
        retrieval_mode=retrieval_mode,
        enable_graph=enable_graph,
        candidate_k=candidate_k,
        enable_rerank=enable_rerank,
        rerank_top_n=rerank_top_n,
        reranker_model=reranker_model,
        reranker_max_length=reranker_max_length,
        rerank_doc_max_chars=rerank_doc_max_chars,
        graph_hops=graph_hops,
        graph_context_max_chars=graph_context_max_chars,
        answers_per_question=answers_per_question,
    )

    await _emit_status(
        status_callback,
        stage="started",
        round_index=None,
        message="已启用自反思检索优化，开始分析问题……",
        query=current_query,
        retrieval_mode=current_params["retrieval_mode"],
        enable_graph=current_params["enable_graph"],
    )

    for round_index in range(1, max(1, int(max_reflection_rounds)) + 1):
        stage = "retrieving" if round_index == 1 else "reretrieving"
        await _emit_status(
            status_callback,
            stage=stage,
            round_index=round_index,
            message=f"正在进行第 {round_index} 轮检索……",
            query=current_query,
            retrieval_mode=current_params["retrieval_mode"],
            enable_graph=current_params["enable_graph"],
        )
        logger.info(
            "reflection_rag round={} query={} mode={} enable_graph={}",
            round_index,
            current_query,
            current_params["retrieval_mode"],
            current_params["enable_graph"],
        )

        round_docs: List[Dict[str, Any]] = []
        round_graph_context = ""
        round_graph_trace: Dict[str, Any] = {}
        round_retrieval_trace: Dict[str, Any] = {}
        top_doc_scores: List[float] = []
        evaluation: RetrievalEvaluation
        rewrite_payload: Optional[Dict[str, Any]] = None
        round_error: Optional[str] = None

        try:
            retrieve_result = await adaptive_retrieve(
                query=current_query,
                knowledge_base_name=knowledge_base_name,
                top_k=current_params["top_k"],
                score_threshold=current_params["score_threshold"],
                retrieval_mode=current_params["retrieval_mode"],
                candidate_k=current_params.get("candidate_k"),
                enable_graph=current_params["enable_graph"],
                graph_hops=current_params["graph_hops"],
                graph_context_max_chars=current_params["graph_context_max_chars"],
                enable_rerank=current_params["enable_rerank"],
                rerank_top_n=current_params.get("rerank_top_n"),
                reranker_model=current_params["reranker_model"],
                reranker_max_length=current_params["reranker_max_length"],
                rerank_doc_max_chars=current_params.get("rerank_doc_max_chars"),
                answers_per_question=current_params["answers_per_question"],
            )
            round_docs = retrieve_result.docs
            round_graph_context = retrieve_result.graph_context
            round_graph_trace = retrieve_result.graph_trace
            round_retrieval_trace = retrieve_result.retrieval_trace
            top_doc_scores = retrieve_result.top_doc_scores
            logger.info(
                "reflection_rag round={} docs={} graph_available={}",
                round_index,
                len(round_docs),
                bool(round_graph_context),
            )
        except Exception as e:
            round_error = f"retrieval_failed: {e}"
            logger.warning("reflection_rag retrieval failed at round={}: {}", round_index, e)

        await _emit_status(
            status_callback,
            stage="evaluating",
            round_index=round_index,
            message=f"正在评价第 {round_index} 轮检索结果……",
            query=current_query,
            retrieval_mode=current_params["retrieval_mode"],
            enable_graph=current_params["enable_graph"],
        )

        try:
            evaluation = await evaluate_retrieval(
                original_query=original_query,
                current_query=current_query,
                docs=round_docs,
                retrieval_trace=round_retrieval_trace,
                graph_context=round_graph_context,
                retrieval_mode=current_params["retrieval_mode"],
                enable_graph=current_params["enable_graph"],
                top_k=current_params["top_k"],
                previous_trace=[r.model_dump() for r in rounds],
                model_name=model_name,
                temperature=min(float(temperature or 0.0), 0.2),
                enable_retrieval_evaluation=enable_retrieval_evaluation,
                top_doc_scores=top_doc_scores,
                reflection_score_threshold=reflection_score_threshold,
            )
        except Exception as e:
            logger.warning("reflection_rag evaluation failed at round={}: {}", round_index, e)
            evaluation = fallback_evaluation(
                docs=round_docs,
                top_doc_scores=top_doc_scores,
                graph_context=round_graph_context,
            )

        logger.info(
            "reflection_rag round={} overall_score={:.4f} need_rewrite={} suggested_actions={}",
            round_index,
            evaluation.overall_score,
            evaluation.need_rewrite,
            evaluation.suggested_actions,
        )

        if evaluation.overall_score > best_score:
            best_score = evaluation.overall_score
            best_round_index = round_index
            best_query = current_query
            best_round_docs = round_docs
            best_graph_context = round_graph_context
            best_graph_trace = round_graph_trace
            best_retrieval_trace = round_retrieval_trace
            best_evaluation = evaluation

        accepted = evaluation.overall_score >= reflection_score_threshold
        round_trace = ReflectionRoundTrace(
            round_index=round_index,
            original_query=original_query,
            current_query=current_query,
            retrieval_mode=current_params["retrieval_mode"],
            enable_graph=current_params["enable_graph"],
            top_k=current_params["top_k"],
            score_threshold=current_params["score_threshold"],
            doc_count=len(round_docs),
            top_doc_scores=top_doc_scores[:10],
            evaluation=evaluation.model_dump(),
            rewrite=None,
            selected_as_final=False,
            error=round_error,
            graph_context_available=bool(round_graph_context),
            graph_context_used=False,
            query=current_query,
            reason=evaluation.reason,
            suggested_actions=list(evaluation.suggested_actions),
            rewritten_query=None,
            overall_score=evaluation.overall_score,
            calibrated=evaluation.calibrated,
            calibration_notes=list(evaluation.calibration_notes),
            matched_entities=list(evaluation.matched_entities),
            missing_entities=list(evaluation.missing_entities),
            graph_relations=list(evaluation.graph_relations),
            strong_graph_relations=list(evaluation.strong_graph_relations),
        )

        if accepted:
            round_trace.selected_as_final = True
            rounds.append(round_trace)
            await _emit_status(
                status_callback,
                stage="accepted",
                round_index=round_index,
                message=f"第 {round_index} 轮评分：{evaluation.overall_score:.2f}，检索结果已达到阈值，开始生成答案……",
                query=current_query,
                retrieval_mode=current_params["retrieval_mode"],
                enable_graph=current_params["enable_graph"],
                score=evaluation.overall_score,
            )
            break

        if round_index >= max(1, int(max_reflection_rounds)):
            rounds.append(round_trace)
            await _emit_status(
                status_callback,
                stage="fallback",
                round_index=round_index,
                message="已达到最大反思轮数，系统将选择评分最高的一轮结果生成答案……",
                query=current_query,
                retrieval_mode=current_params["retrieval_mode"],
                enable_graph=current_params["enable_graph"],
                score=evaluation.overall_score,
            )
            break

        await _emit_status(
            status_callback,
            stage="rewriting",
            round_index=round_index,
            message=f"第 {round_index} 轮评分：{evaluation.overall_score:.2f}，证据不足，准备改写问题……",
            query=current_query,
            retrieval_mode=current_params["retrieval_mode"],
            enable_graph=current_params["enable_graph"],
            score=evaluation.overall_score,
        )

        rewrite_result = await rewrite_query(
            original_query=original_query,
            current_query=current_query,
            evaluation=evaluation,
            previous_trace=[r.model_dump() for r in rounds] + [round_trace.model_dump()],
            current_params=current_params,
            model_name=model_name,
            temperature=min(max(float(temperature or 0.1), 0.05), 0.3),
            enable_query_rewrite=enable_query_rewrite,
        )
        rewrite_payload = rewrite_result.model_dump()
        round_trace.rewrite = rewrite_payload
        round_trace.rewritten_query = rewrite_result.rewritten_query or None
        rounds.append(round_trace)

        graph_available = bool(round_graph_trace.get("available", False)) if isinstance(round_graph_trace, dict) else False
        graph_context_available = bool(round_graph_context)
        next_params = route_next_round(
            current_params=current_params,
            evaluation=evaluation,
            rewrite_result=rewrite_result,
            graph_available=graph_available,
            graph_context_available=graph_context_available,
        )
        if (
            current_params.get("retrieval_mode") == "hybrid_graph"
            and next_params.get("retrieval_mode") == "hybrid"
        ):
            await _emit_status(
                status_callback,
                stage="fallback",
                round_index=round_index,
                message="图谱检索不可用，已自动退回混合检索模式……",
                query=rewrite_result.rewritten_query,
                retrieval_mode="hybrid",
                enable_graph=False,
            )

        logger.info(
            "reflection_rag round={} rewritten_query={} next_mode={} next_enable_graph={} next_top_k={}",
            round_index,
            rewrite_result.rewritten_query,
            next_params.get("retrieval_mode"),
            next_params.get("enable_graph"),
            next_params.get("top_k"),
        )
        next_query = rewrite_result.rewritten_query or current_query
        if "keyword_expansion" in evaluation.suggested_actions and rewrite_result.expanded_keywords:
            suffix = " ".join([x for x in rewrite_result.expanded_keywords if x])
            if suffix and suffix not in next_query:
                next_query = f"{next_query} {suffix}".strip()
        current_query = next_query
        current_params = next_params

    if not best_round_docs:
        best_round_docs = round_docs
        best_query = current_query
        best_graph_context = round_graph_context
        best_graph_trace = round_graph_trace
        best_retrieval_trace = round_retrieval_trace
        best_evaluation = evaluation
        best_score = evaluation.overall_score

    use_graph_context = False
    graph_mode = str(reflection_graph_context_mode or "auto").lower()
    if graph_mode == "on":
        use_graph_context = bool(best_graph_context)
    elif graph_mode == "off":
        use_graph_context = False
    else:
        use_graph_context = bool(best_graph_context and best_evaluation.use_graph_context)

    for round_trace in rounds:
        if round_trace.round_index == best_round_index:
            round_trace.selected_as_final = True
            round_trace.graph_context_used = use_graph_context
        else:
            round_trace.selected_as_final = False

    await _emit_status(
        status_callback,
        stage="generating",
        round_index=best_round_index,
        message="检索优化完成，正在生成最终答案……",
        query=current_query,
        retrieval_mode=current_params.get("retrieval_mode"),
        enable_graph=use_graph_context,
        score=best_score,
    )

    return ReflectionResultBundle(
        final_query=best_query,
        final_context=None,
        graph_context=best_graph_context,
        reflection_trace=rounds,
        best_round_index=best_round_index,
        best_score=max(0.0, best_score),
        total_rounds=len(rounds),
        use_graph_context=use_graph_context,
        final_docs=best_round_docs,
        final_retrieval_trace=best_retrieval_trace,
        final_graph_trace=best_graph_trace,
    )
