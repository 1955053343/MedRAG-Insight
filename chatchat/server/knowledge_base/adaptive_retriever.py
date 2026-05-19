from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi.concurrency import run_in_threadpool

from chatchat.server.knowledge_base.kb_doc_api import search_docs
from chatchat.server.knowledge_base.reflection_schema import AllowedRetrievalMode


class AdaptiveRetrieveResult(dict):
    @property
    def docs(self) -> List[Dict[str, Any]]:
        return self.get("docs", [])

    @property
    def retrieval_trace(self) -> Dict[str, Any]:
        return self.get("retrieval_trace", {})

    @property
    def graph_context(self) -> str:
        return self.get("graph_context", "")

    @property
    def graph_trace(self) -> Dict[str, Any]:
        return self.get("graph_trace", {})

    @property
    def top_doc_scores(self) -> List[float]:
        return self.get("top_doc_scores", [])


def _extract_retrieval_sidecars(docs: List[Dict[str, Any]]) -> Dict[str, Any]:
    first_meta = {}
    if docs:
        first_meta = (docs[0].get("metadata") or {}) if isinstance(docs[0], dict) else {}

    def _to_float(value: Any) -> Optional[float]:
        try:
            if value is None:
                return None
            return float(value)
        except Exception:
            return None

    top_doc_scores: List[float] = []
    for doc in docs[:10]:
        meta = (doc.get("metadata") or {}) if isinstance(doc, dict) else {}
        for key in ("final_score", "rerank_score", "dense_score", "score"):
            score = _to_float(meta.get(key, doc.get(key) if isinstance(doc, dict) else None))
            if score is not None:
                top_doc_scores.append(round(score, 4))
                break

    return {
        "retrieval_trace": first_meta.get("retrieval_trace") or {},
        "graph_context": str(first_meta.get("graph_context") or ""),
        "graph_trace": first_meta.get("graph_trace") or {},
        "top_doc_scores": top_doc_scores,
    }


async def adaptive_retrieve(
    *,
    query: str,
    knowledge_base_name: str,
    top_k: int,
    score_threshold: float,
    retrieval_mode: AllowedRetrievalMode = "hybrid",
    candidate_k: Optional[int] = None,
    enable_graph: bool = False,
    graph_hops: int = 2,
    graph_context_max_chars: int = 1800,
    enable_rerank: bool = False,
    rerank_top_n: Optional[int] = None,
    reranker_model: str = "",
    reranker_max_length: int = 512,
    rerank_doc_max_chars: Optional[int] = None,
    answers_per_question: int = 2,
) -> AdaptiveRetrieveResult:
    docs = await run_in_threadpool(
        search_docs,
        query=query,
        knowledge_base_name=knowledge_base_name,
        top_k=top_k,
        score_threshold=score_threshold,
        file_name="",
        metadata={},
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
        return_retrieval_trace=True,
    )
    sidecars = _extract_retrieval_sidecars(docs)
    return AdaptiveRetrieveResult(
        docs=docs,
        retrieval_trace=sidecars["retrieval_trace"],
        graph_context=sidecars["graph_context"],
        graph_trace=sidecars["graph_trace"],
        top_doc_scores=sidecars["top_doc_scores"],
    )
