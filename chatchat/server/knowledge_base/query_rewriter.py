from __future__ import annotations

from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage

from chatchat.server.knowledge_base.reflection_schema import (
    QueryRewriteResult,
    RetrievalEvaluation,
    dumps_json,
)
from chatchat.server.knowledge_base.retrieval_evaluator import extract_json_from_text
from chatchat.server.utils import get_ChatOpenAI
from chatchat.utils import build_logger


logger = build_logger()

REWRITE_SYSTEM_PROMPT = """你是一个 RAG 查询改写器。你的任务是根据检索质量评价结果，改写用户问题，让下一轮检索更容易命中相关知识。不要回答问题，只输出 JSON。

必须输出：
{
  "rewritten_query": string,
  "expanded_keywords": string[],
  "suggested_retrieval_mode": "hybrid" | "hybrid_graph" | "dense",
  "enable_graph": boolean,
  "increase_top_k": boolean,
  "reason": string
}
"""


def normalize_rewrite_payload(payload: Dict[str, Any], *, current_query: str) -> QueryRewriteResult:
    rewritten_query = str(payload.get("rewritten_query") or "").strip() or current_query
    expanded_keywords = [
        str(item).strip()
        for item in (payload.get("expanded_keywords") or [])
        if str(item).strip()
    ]
    suggested_retrieval_mode = str(payload.get("suggested_retrieval_mode") or "hybrid").strip()
    if suggested_retrieval_mode not in {"dense", "hybrid", "hybrid_graph"}:
        suggested_retrieval_mode = "hybrid"
    return QueryRewriteResult(
        rewritten_query=rewritten_query,
        expanded_keywords=expanded_keywords[:8],
        suggested_retrieval_mode=suggested_retrieval_mode,  # type: ignore[arg-type]
        enable_graph=bool(payload.get("enable_graph", False)),
        increase_top_k=bool(payload.get("increase_top_k", False)),
        reason=str(payload.get("reason") or "").strip() or "未返回明确改写原因，已使用默认改写结果。",
    )


def fallback_rewrite(
    *,
    original_query: str,
    current_query: str,
    evaluation: RetrievalEvaluation,
    enable_query_rewrite: bool,
) -> QueryRewriteResult:
    base_query = current_query or original_query
    if not enable_query_rewrite:
        return QueryRewriteResult(
            rewritten_query=base_query,
            expanded_keywords=[],
            suggested_retrieval_mode="hybrid_graph" if "enable_graph" in evaluation.suggested_actions else "hybrid",
            enable_graph="enable_graph" in evaluation.suggested_actions or "switch_to_hybrid_graph" in evaluation.suggested_actions,
            increase_top_k="increase_top_k" in evaluation.suggested_actions,
            reason="已关闭问题改写，仅根据评价结果调整检索参数。",
        )

    keywords = evaluation.missing_aspects[:4]
    rewritten_query = base_query
    if keywords:
        keyword_suffix = " ".join(keywords)
        if keyword_suffix not in rewritten_query:
            rewritten_query = f"{base_query} {keyword_suffix}".strip()
    return QueryRewriteResult(
        rewritten_query=rewritten_query,
        expanded_keywords=keywords,
        suggested_retrieval_mode="hybrid_graph" if ("enable_graph" in evaluation.suggested_actions or "switch_to_hybrid_graph" in evaluation.suggested_actions) else "hybrid",
        enable_graph="enable_graph" in evaluation.suggested_actions or "switch_to_hybrid_graph" in evaluation.suggested_actions,
        increase_top_k="increase_top_k" in evaluation.suggested_actions,
        reason="规则回退改写：根据缺失要素追加关键词并调整检索模式。",
    )


async def rewrite_query(
    *,
    original_query: str,
    current_query: str,
    evaluation: RetrievalEvaluation,
    previous_trace: Optional[List[Dict[str, Any]]] = None,
    current_params: Optional[Dict[str, Any]] = None,
    model_name: str,
    temperature: float = 0.1,
    enable_query_rewrite: bool = True,
) -> QueryRewriteResult:
    if not enable_query_rewrite and not evaluation.suggested_actions:
        return fallback_rewrite(
            original_query=original_query,
            current_query=current_query,
            evaluation=evaluation,
            enable_query_rewrite=enable_query_rewrite,
        )

    history_digest = dumps_json(previous_trace[-2:] if previous_trace else [])
    param_digest = dumps_json(current_params or {})
    human_prompt = f"""原始用户问题：
{original_query}

当前检索问题：
{current_query}

检索质量评价：
{dumps_json(evaluation)}

已有反思历史：
{history_digest or "无"}

当前检索参数：
{param_digest or "无"}
"""
    try:
        llm = get_ChatOpenAI(
            model_name=model_name,
            temperature=temperature,
            streaming=False,
            callbacks=[],
        )
        if llm is None:
            raise ValueError("failed to initialize rewriter llm")
        prompt_text = f"{REWRITE_SYSTEM_PROMPT}\n\n{human_prompt}"
        response = await llm.ainvoke([HumanMessage(content=prompt_text)])
        payload = extract_json_from_text(getattr(response, "content", response))
        if not payload:
            raise ValueError("rewriter returned non-json payload")
        return normalize_rewrite_payload(payload, current_query=current_query)
    except Exception as e:
        logger.warning(f"query rewriter fallback triggered: {e}")
        return fallback_rewrite(
            original_query=original_query,
            current_query=current_query,
            evaluation=evaluation,
            enable_query_rewrite=enable_query_rewrite,
        )
