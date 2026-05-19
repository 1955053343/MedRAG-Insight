from __future__ import annotations

import hashlib
import math
import os
import pickle
import re
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Literal, Optional, Tuple

import jieba
from langchain.docstore.document import Document
from rank_bm25 import BM25Okapi

from chatchat.server.knowledge_base.graph_retriever import Neo4jGraphRetriever
from chatchat.server.knowledge_base.kb_service.faiss_kb_service import FaissKBService
from chatchat.server.reranker.reranker import LangchainReranker
from chatchat.utils import build_logger


logger = build_logger()
DEFAULT_LOCAL_RERANKER_MODEL = str(
    Path(__file__).resolve().parents[3] / "models" / "BAAI" / "bge-reranker-base"
)

RetrievalMode = Literal["dense", "hybrid", "hybrid_graph"]


@dataclass
class ScoredDocument:
    doc: Document
    dense_score: float = 0.0
    sparse_score: float = 0.0
    graph_score: float = 0.0
    rerank_score: float = 0.0
    final_score: float = 0.0

    def to_document(self) -> Document:
        metadata = dict(self.doc.metadata or {})
        metadata.update(
            {
                "dense_score": float(self.dense_score),
                "sparse_score": float(self.sparse_score),
                "graph_score": float(self.graph_score),
                "rerank_score": float(self.rerank_score),
                "final_score": float(self.final_score),
            }
        )
        return Document(page_content=self.doc.page_content, metadata=metadata)


def _doc_fingerprint(doc: Document) -> str:
    source = str((doc.metadata or {}).get("source", ""))
    content = (doc.page_content or "")[:256]
    raw = f"{source}::{content}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def _distance_to_relevance(distance: float) -> float:
    # Convert distance (lower is better) into relevance score (higher is better).
    return float(1.0 / (1.0 + max(distance, 0.0)))


def _normalize_scores(items: Dict[str, float]) -> Dict[str, float]:
    if not items:
        return {}
    values = list(items.values())
    v_min = min(values)
    v_max = max(values)
    if math.isclose(v_min, v_max):
        return {k: (1.0 if v_max > 0 else 0.0) for k in items}
    scale = v_max - v_min
    return {k: (v - v_min) / scale for k, v in items.items()}


@dataclass
class _BM25Bundle:
    signature: Tuple[int, str, str]
    doc_ids: List[str]
    docs: List[Document]
    index: BM25Okapi


_BM25_CACHE: Dict[Tuple[str, str], _BM25Bundle] = {}
_BM25_CACHE_LOCK = threading.Lock()


def _build_bm25_bundle(kb: FaissKBService) -> _BM25Bundle:
    with kb.load_vector_store().acquire() as vs:
        items = list(vs.docstore._dict.items())

    doc_ids = [x[0] for x in items]
    docs = [x[1] for x in items]
    signature = (
        len(doc_ids),
        doc_ids[0] if doc_ids else "",
        doc_ids[-1] if doc_ids else "",
    )
    tokenized_corpus = _load_bm25_cache(kb, signature, doc_ids)
    if tokenized_corpus is None:
        tokenized_corpus = [
            jieba.lcut_for_search((d.page_content or "").strip()) for d in docs
        ]
        _save_bm25_cache(kb, signature, doc_ids, tokenized_corpus)
    index = BM25Okapi(tokenized_corpus) if tokenized_corpus else BM25Okapi([[""]])
    return _BM25Bundle(signature=signature, doc_ids=doc_ids, docs=docs, index=index)


def _get_cached_bm25_bundle(kb: FaissKBService) -> _BM25Bundle:
    cache_key = (kb.kb_name, kb.vector_name or kb.embed_model)
    with kb.load_vector_store().acquire() as vs:
        keys = list(vs.docstore._dict.keys())
    signature = (len(keys), keys[0] if keys else "", keys[-1] if keys else "")

    with _BM25_CACHE_LOCK:
        cached = _BM25_CACHE.get(cache_key)
        if cached and cached.signature == signature:
            return cached
        bundle = _build_bm25_bundle(kb)
        _BM25_CACHE[cache_key] = bundle
        return bundle


def warm_bm25_cache(kb: FaissKBService) -> bool:
    begin = time.perf_counter()
    try:
        bundle = _get_cached_bm25_bundle(kb)
        elapsed = time.perf_counter() - begin
        logger.info(
            "bm25 cache ready for kb=%s docs=%s elapsed=%.4fs",
            kb.kb_name,
            len(bundle.docs),
            elapsed,
        )
        return True
    except Exception as e:
        logger.warning(f"warm bm25 cache failed for kb={kb.kb_name}: {e}")
        return False


def _extract_doc_id(doc: Document) -> str:
    meta = doc.metadata or {}
    return str(meta.get("id") or meta.get("doc_id") or _doc_fingerprint(doc))


def _extract_question_id(doc: Document) -> str:
    meta = doc.metadata or {}
    question_id = str(meta.get("question_id") or "").strip()
    if question_id:
        return question_id
    doc_id = str(meta.get("id") or meta.get("doc_id") or "").strip()
    if doc_id.startswith("question:"):
        return doc_id.split(":", 1)[1].strip()
    return ""


def _clean_query_for_retrieval(query: str) -> str:
    text = str(query or "").strip()
    if not text:
        return ""

    lines = [str(raw_line or "").strip() for raw_line in text.splitlines()]
    option_line_count = sum(
        1
        for line in lines
        if re.match(r"^[A-E][\.\u3001\uFF0E]\s*", line, flags=re.IGNORECASE)
    )
    has_mcq_marker = any(
        marker in text
        for marker in [
            "题目",
            "选项",
            "请直接回答最可能的选项字母",
            "仅输出",
        ]
    )
    if option_line_count < 2 and not has_mcq_marker:
        return text

    kept: List[str] = []
    for line in lines:
        if not line:
            continue
        line = re.sub(r"^[题題]\s*[目干][:：]\s*", "", line)
        if re.match(r"^[选選]\s*[项項][:：]?\s*$", line):
            continue
        if re.match(r"^[A-E][\.\u3001\uFF0E]\s*", line, flags=re.IGNORECASE):
            continue
        if any(marker in line for marker in ["请直接回答", "仅输出", "一句理由", "给出一句"]):
            continue
        kept.append(line)

    cleaned = "\n".join(kept).strip()
    return cleaned or text


def _get_bm25_cache_path(kb: FaissKBService) -> Path:
    vs_path = getattr(kb, "vs_path", None) or kb.get_vs_path()
    return Path(vs_path) / "bm25_cache.pkl"


def _load_bm25_cache(
    kb: FaissKBService,
    signature: Tuple[int, str, str],
    doc_ids: List[str],
) -> Optional[List[List[str]]]:
    cache_path = _get_bm25_cache_path(kb)
    if not cache_path.exists():
        return None
    try:
        with cache_path.open("rb") as f:
            payload = pickle.load(f)
        if payload.get("signature") != signature:
            return None
        if payload.get("doc_ids") != doc_ids:
            return None
        tokenized_corpus = payload.get("tokenized_corpus")
        if not isinstance(tokenized_corpus, list):
            return None
        if len(tokenized_corpus) != len(doc_ids):
            return None
        return tokenized_corpus
    except Exception as e:
        logger.warning(f"load bm25 cache failed, rebuilding cache: {e}")
        return None


def _save_bm25_cache(
    kb: FaissKBService,
    signature: Tuple[int, str, str],
    doc_ids: List[str],
    tokenized_corpus: List[List[str]],
) -> None:
    cache_path = _get_bm25_cache_path(kb)
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with cache_path.open("wb") as f:
            pickle.dump(
                {
                    "signature": signature,
                    "doc_ids": doc_ids,
                    "tokenized_corpus": tokenized_corpus,
                },
                f,
                protocol=pickle.HIGHEST_PROTOCOL,
            )
    except Exception as e:
        logger.warning(f"save bm25 cache failed: {e}")


def _faiss_dense_retrieve(
    kb: FaissKBService,
    query: str,
    candidate_k: int,
    score_threshold: float,
) -> Dict[str, ScoredDocument]:
    results: Dict[str, ScoredDocument] = {}
    with kb.load_vector_store().acquire() as vs:
        dense = vs.similarity_search_with_score(query, k=candidate_k)

    # Keep compatibility with existing threshold usage:
    # score_threshold >= 1 means "do not filter".
    threshold = score_threshold if score_threshold < 1.0 else None

    for doc, distance in dense:
        dense_score = _distance_to_relevance(float(distance))
        if threshold is not None and dense_score < threshold:
            continue
        doc_id = _extract_doc_id(doc)
        doc.metadata = dict(doc.metadata or {})
        doc.metadata.setdefault("id", doc_id)
        results[doc_id] = ScoredDocument(
            doc=doc,
            dense_score=dense_score,
            final_score=dense_score,
        )
    return results


def _faiss_bm25_retrieve(
    kb: FaissKBService,
    query: str,
    candidate_k: int,
) -> Dict[str, ScoredDocument]:
    bundle = _get_cached_bm25_bundle(kb)
    if not bundle.docs:
        return {}
    tokens = jieba.lcut_for_search(_clean_query_for_retrieval(query).strip())
    raw_scores = bundle.index.get_scores(tokens)
    if len(raw_scores) == 0:
        return {}

    # Pick top-k indices by score.
    ranked = sorted(
        enumerate(raw_scores),
        key=lambda x: float(x[1]),
        reverse=True,
    )[:candidate_k]
    sparse_raw_map = {bundle.doc_ids[i]: float(s) for i, s in ranked}
    sparse_norm_map = _normalize_scores(sparse_raw_map)

    results: Dict[str, ScoredDocument] = {}
    for i, _ in ranked:
        doc = bundle.docs[i]
        doc_id = bundle.doc_ids[i]
        doc.metadata = dict(doc.metadata or {})
        doc.metadata.setdefault("id", doc_id)
        sparse_score = sparse_norm_map.get(doc_id, 0.0)
        results[doc_id] = ScoredDocument(
            doc=doc,
            sparse_score=sparse_score,
            final_score=sparse_score,
        )
    return results


def _graph_retrieve(
    query: str,
    candidate_k: int,
    graph_hops: int,
    kb_name: Optional[str] = None,
    graph_context_max_chars: int = 1800,
) -> Tuple[Dict[str, ScoredDocument], Dict]:
    retriever = Neo4jGraphRetriever(kb_name=kb_name)
    if not retriever.available:
        return {}, {"available": False}

    output = retriever.retrieve_with_context(
        query=query,
        top_k=candidate_k,
        graph_hops=graph_hops,
        kb_name=kb_name,
        graph_context_max_chars=graph_context_max_chars,
    )
    chunks = output.chunks
    results: Dict[str, ScoredDocument] = {}
    for c in chunks:
        doc = Document(
            page_content=c.content,
            metadata={
                "source": c.source,
                "id": c.chunk_id,
                "is_graph_chunk": True,
                "graph_result_level": "question",
                "question_id": str(c.question_id or ""),
                "answer_id": str(c.answer_id or ""),
                "chunk_kind": str(c.chunk_kind or "generic"),
                "parent_chunk_id": str(c.parent_chunk_id or ""),
                "graph_matched_entities": list(c.matched_entities),
                "graph_min_hop": int(c.min_hop),
                "graph_support_chunk_ids": list(c.support_chunk_ids),
                "graph_support_chunk_kinds": list(c.support_chunk_kinds),
                "graph_support_chunk_count": int(c.support_chunk_count),
                "graph_support_question_chunk_count": int(c.support_question_chunk_count),
                "graph_support_answer_chunk_count": int(c.support_answer_chunk_count),
            },
        )
        results[c.chunk_id] = ScoredDocument(
            doc=doc,
            graph_score=float(c.graph_score),
            final_score=float(c.graph_score),
        )
    graph_meta = {
        "available": True,
        "context": output.graph_context,
        "trace": output.trace,
    }
    return results, graph_meta


def _project_graph_scores_to_question_docs(
    dense_map: Dict[str, ScoredDocument],
    sparse_map: Dict[str, ScoredDocument],
    graph_map: Dict[str, ScoredDocument],
) -> Tuple[Dict[str, ScoredDocument], Dict]:
    if not graph_map:
        return {}, {
            "projected_question_count": 0,
            "ignored_graph_chunk_count": 0,
            "question_chunk_supported_count": 0,
            "answer_only_supported_count": 0,
        }

    question_doc_by_qid: Dict[str, Tuple[str, ScoredDocument]] = {}
    for source_map in (dense_map, sparse_map):
        for doc_id, scored in source_map.items():
            question_id = _extract_question_id(scored.doc)
            if not question_id:
                continue
            current = question_doc_by_qid.get(question_id)
            current_base = -1.0
            if current:
                current_base = max(float(current[1].dense_score), float(current[1].sparse_score))
            new_base = max(float(scored.dense_score), float(scored.sparse_score))
            if current is None or new_base > current_base:
                question_doc_by_qid[question_id] = (doc_id, scored)

    grouped: Dict[str, Dict] = {}
    direct_projected: Dict[str, ScoredDocument] = {}
    ignored_graph_chunk_count = 0
    for chunk_id, scored in graph_map.items():
        question_id = _extract_question_id(scored.doc)
        if not question_id or question_id not in question_doc_by_qid:
            ignored_graph_chunk_count += 1
            continue
        metadata = dict(scored.doc.metadata or {})
        if str(metadata.get("graph_result_level") or "") == "question":
            target_doc_id, target_scored = question_doc_by_qid[question_id]
            base_metadata = dict(target_scored.doc.metadata or {})
            base_metadata.update(
                {
                    "graph_question_score": float(scored.graph_score),
                    "graph_support_chunk_ids": list(metadata.get("graph_support_chunk_ids") or []),
                    "graph_support_chunk_kinds": list(metadata.get("graph_support_chunk_kinds") or []),
                    "graph_support_chunk_count": int(metadata.get("graph_support_chunk_count", 0) or 0),
                    "graph_support_question_chunk_count": int(metadata.get("graph_support_question_chunk_count", 0) or 0),
                    "graph_support_answer_chunk_count": int(metadata.get("graph_support_answer_chunk_count", 0) or 0),
                    "graph_support_entities": list(metadata.get("graph_matched_entities") or []),
                }
            )
            current = direct_projected.get(target_doc_id)
            if current is None or float(scored.graph_score) > float(current.graph_score):
                direct_projected[target_doc_id] = ScoredDocument(
                    doc=Document(page_content=target_scored.doc.page_content, metadata=base_metadata),
                    graph_score=float(scored.graph_score),
                    final_score=float(scored.graph_score),
                )
            continue
        chunk_kind = str(metadata.get("chunk_kind") or "generic")
        item = grouped.setdefault(
            question_id,
            {
                "question_scores": [],
                "answer_scores": [],
                "chunk_ids": [],
                "chunk_kinds": set(),
                "matched_entities": set(),
            },
        )
        score = float(scored.graph_score)
        if chunk_kind == "question":
            item["question_scores"].append(score)
        else:
            item["answer_scores"].append(score)
        item["chunk_ids"].append(chunk_id)
        item["chunk_kinds"].add(chunk_kind)
        for name in metadata.get("graph_matched_entities") or []:
            text = str(name or "").strip()
            if text:
                item["matched_entities"].add(text)

    direct_projected_question_ids = {
        _extract_question_id(scored.doc)
        for scored in direct_projected.values()
        if _extract_question_id(scored.doc)
    }
    projected: Dict[str, ScoredDocument] = dict(direct_projected)
    question_chunk_supported_count = 0
    answer_only_supported_count = 0
    for question_id, item in grouped.items():
        if question_id in direct_projected_question_ids:
            continue
        question_scores = sorted((float(x) for x in item["question_scores"]), reverse=True)
        answer_scores = sorted((float(x) for x in item["answer_scores"]), reverse=True)
        question_component = question_scores[0] if question_scores else 0.0
        answer_component = (
            sum(answer_scores[:2]) / min(2, len(answer_scores))
            if answer_scores
            else 0.0
        )
        if question_component > 0:
            aggregated_score = 0.7 * question_component + 0.3 * answer_component
            aggregated_score += min(0.03 * max(0, len(answer_scores) - 1), 0.09)
            question_chunk_supported_count += 1
        else:
            aggregated_score = min(0.35, 0.5 * answer_component)
            answer_only_supported_count += 1
        aggregated_score = min(1.0, max(0.0, aggregated_score))

        target_doc_id, target_scored = question_doc_by_qid[question_id]
        base_metadata = dict(target_scored.doc.metadata or {})
        base_metadata.update(
            {
                "graph_question_score": float(aggregated_score),
                "graph_support_chunk_ids": item["chunk_ids"][:10],
                "graph_support_chunk_kinds": sorted(item["chunk_kinds"]),
                "graph_support_chunk_count": len(item["chunk_ids"]),
                "graph_support_question_chunk_count": len(question_scores),
                "graph_support_answer_chunk_count": len(answer_scores),
                "graph_support_entities": sorted(item["matched_entities"])[:12],
            }
        )
        projected[target_doc_id] = ScoredDocument(
            doc=Document(page_content=target_scored.doc.page_content, metadata=base_metadata),
            graph_score=float(aggregated_score),
            final_score=float(aggregated_score),
        )

    summary = {
        "projected_question_count": len(projected),
        "ignored_graph_chunk_count": ignored_graph_chunk_count,
        "question_chunk_supported_count": question_chunk_supported_count,
        "answer_only_supported_count": answer_only_supported_count,
        "direct_question_projection_count": len(direct_projected),
    }
    return projected, summary


def _merge_scores(
    mode: RetrievalMode,
    dense_map: Dict[str, ScoredDocument],
    sparse_map: Dict[str, ScoredDocument],
    graph_map: Dict[str, ScoredDocument],
) -> Dict[str, ScoredDocument]:
    ids = set(dense_map) | set(sparse_map) | set(graph_map)
    merged: Dict[str, ScoredDocument] = {}

    for doc_id in ids:
        base = dense_map.get(doc_id) or sparse_map.get(doc_id) or graph_map.get(doc_id)
        merged_doc = ScoredDocument(doc=base.doc)
        merged_doc.dense_score = dense_map.get(doc_id, ScoredDocument(base.doc)).dense_score
        merged_doc.sparse_score = sparse_map.get(doc_id, ScoredDocument(base.doc)).sparse_score
        merged_doc.graph_score = graph_map.get(doc_id, ScoredDocument(base.doc)).graph_score
        merged_doc.rerank_score = 0.0

        if mode == "dense":
            merged_doc.final_score = merged_doc.dense_score
        elif mode == "hybrid":
            merged_doc.final_score = 0.5 * merged_doc.dense_score + 0.5 * merged_doc.sparse_score
        else:
            base_score = 0.55 * merged_doc.dense_score + 0.45 * merged_doc.sparse_score
            graph_bonus = 0.15 * merged_doc.graph_score
            if merged_doc.dense_score < 0.45 and merged_doc.sparse_score < 0.08:
                graph_bonus = 0.0
            merged_doc.final_score = base_score + graph_bonus
        merged[doc_id] = merged_doc
    return merged


def _apply_graph_local_rerank(
    candidates: List[ScoredDocument],
    graph_map: Dict[str, ScoredDocument],
    top_n: int,
) -> List[ScoredDocument]:
    if not candidates or not graph_map:
        return candidates
    top_n = min(max(1, int(top_n)), len(candidates))
    reranked: List[ScoredDocument] = []
    untouched = list(candidates[top_n:])

    for scored in candidates[:top_n]:
        doc_id = _extract_doc_id(scored.doc)
        graph_scored = graph_map.get(doc_id)
        if graph_scored is None:
            reranked.append(scored)
            continue

        metadata = dict(scored.doc.metadata or {})
        graph_meta = dict(graph_scored.doc.metadata or {})
        metadata.update(
            {
                "graph_question_score": float(graph_scored.graph_score),
                "graph_support_chunk_ids": list(graph_meta.get("graph_support_chunk_ids") or []),
                "graph_support_chunk_kinds": list(graph_meta.get("graph_support_chunk_kinds") or []),
                "graph_support_chunk_count": int(graph_meta.get("graph_support_chunk_count", 0) or 0),
                "graph_support_question_chunk_count": int(graph_meta.get("graph_support_question_chunk_count", 0) or 0),
                "graph_support_answer_chunk_count": int(graph_meta.get("graph_support_answer_chunk_count", 0) or 0),
                "graph_support_entities": list(graph_meta.get("graph_support_entities") or []),
            }
        )
        question_support = int(metadata.get("graph_support_question_chunk_count", 0) or 0)
        answer_support = int(metadata.get("graph_support_answer_chunk_count", 0) or 0)
        graph_score = float(graph_scored.graph_score)
        if question_support > 0:
            graph_bonus = 0.12 * graph_score + min(0.015 * max(0, answer_support - 1), 0.03)
        elif answer_support >= 2:
            graph_bonus = 0.05 * graph_score
        else:
            graph_bonus = 0.0
        dense_gate = float(scored.dense_score)
        sparse_gate = float(scored.sparse_score)
        if dense_gate < 0.45 and sparse_gate < 0.08:
            graph_bonus = 0.0

        reranked_doc = ScoredDocument(
            doc=Document(page_content=scored.doc.page_content, metadata=metadata),
            dense_score=float(scored.dense_score),
            sparse_score=float(scored.sparse_score),
            graph_score=float(graph_score),
            rerank_score=float(scored.rerank_score),
            final_score=float(scored.final_score + graph_bonus),
        )
        reranked.append(reranked_doc)

    reranked.sort(key=lambda x: x.final_score, reverse=True)
    return reranked + untouched


@lru_cache(maxsize=4)
def _get_reranker(model_name_or_path: str, max_length: int, device: str):
    return LangchainReranker(
        model_name_or_path=model_name_or_path,
        top_n=1,  # overwritten dynamically on call
        max_length=max_length,
        device=device,
    )


def _apply_rerank(
    query: str,
    docs: List[ScoredDocument],
    rerank_top_n: int,
    reranker_model: str,
    reranker_max_length: int,
    rerank_doc_max_chars: Optional[int] = None,
) -> List[ScoredDocument]:
    if not docs:
        return docs
    top_n = min(max(1, rerank_top_n), len(docs))
    device = os.getenv("RERANKER_DEVICE", "cpu")
    reranker = _get_reranker(reranker_model, int(reranker_max_length), device)
    reranker.top_n = top_n

    source_docs = [x.doc for x in docs]
    rerank_docs: List[Document] = []
    clip_limit = int(rerank_doc_max_chars or 0)
    for doc in source_docs:
        if clip_limit > 0 and len(doc.page_content or "") > clip_limit:
            clipped = (doc.page_content or "")[:clip_limit]
            rerank_docs.append(
                Document(page_content=clipped, metadata=dict(doc.metadata or {}))
            )
        else:
            rerank_docs.append(doc)

    reranked_docs = reranker.compress_documents(rerank_docs, query=query)
    ranked_by_id: Dict[str, float] = {}
    for idx, d in enumerate(reranked_docs):
        meta = d.metadata or {}
        rid = str(meta.get("id") or _doc_fingerprint(d))
        score_obj = meta.get("relevance_score")
        try:
            score = float(score_obj.item()) if hasattr(score_obj, "item") else float(score_obj)
        except Exception:
            score = float(top_n - idx)
        ranked_by_id[rid] = score

    norm = _normalize_scores(ranked_by_id)
    reranked = []
    for x in docs:
        rid = _extract_doc_id(x.doc)
        if rid in norm:
            x.rerank_score = norm[rid]
            x.final_score = x.rerank_score
            reranked.append(x)
    reranked.sort(key=lambda x: x.rerank_score, reverse=True)
    return reranked[:top_n]


def _fallback_dense(
    kb,
    query: str,
    candidate_k: int,
    score_threshold: float,
) -> List[ScoredDocument]:
    docs = kb.search_docs(query, candidate_k, score_threshold)
    results = []
    total = max(len(docs), 1)
    for rank, doc in enumerate(docs):
        doc.metadata = dict(doc.metadata or {})
        doc.metadata.setdefault("id", _extract_doc_id(doc))
        score = 1.0 - (rank / total)
        results.append(
            ScoredDocument(
                doc=doc,
                dense_score=score,
                final_score=score,
            )
        )
    return results


def retrieve_documents(
    kb,
    query: str,
    top_k: int,
    score_threshold: float,
    retrieval_mode: RetrievalMode = "hybrid",
    candidate_k: Optional[int] = None,
    enable_graph: bool = False,
    graph_hops: int = 2,
    enable_rerank: bool = False,
    rerank_top_n: Optional[int] = None,
    reranker_model: str = DEFAULT_LOCAL_RERANKER_MODEL,
    reranker_max_length: int = 512,
    rerank_doc_max_chars: Optional[int] = None,
    graph_context_max_chars: int = 1800,
) -> Tuple[List[Document], Dict]:
    overall_begin = time.perf_counter()
    mode: RetrievalMode = retrieval_mode
    normalized_query = _clean_query_for_retrieval(query)
    candidate_k = int(candidate_k or max(top_k * 4, top_k))
    rerank_top_n = int(rerank_top_n or top_k)

    trace = {
        "mode": mode,
        "normalized_query": normalized_query,
        "top_k": int(top_k),
        "candidate_k": int(candidate_k),
        "score_threshold": float(score_threshold),
        "enable_graph": bool(enable_graph),
        "graph_hops": int(graph_hops),
        "enable_rerank": bool(enable_rerank),
        "rerank_top_n": int(rerank_top_n),
        "rerank_doc_max_chars": int(rerank_doc_max_chars or 0),
        "degraded_to_hybrid": False,
        "stages": {},
        "graph": {},
    }

    if isinstance(kb, FaissKBService):
        dense_begin = time.perf_counter()
        dense_map = _faiss_dense_retrieve(
            kb=kb,
            query=normalized_query,
            candidate_k=candidate_k,
            score_threshold=score_threshold,
        )
        trace["stages"]["dense_sec"] = round(time.perf_counter() - dense_begin, 4)
        sparse_map = {}
        if mode in ("hybrid", "hybrid_graph"):
            sparse_begin = time.perf_counter()
            sparse_map = _faiss_bm25_retrieve(
                kb=kb, query=normalized_query, candidate_k=candidate_k
            )
            trace["stages"]["sparse_sec"] = round(time.perf_counter() - sparse_begin, 4)

        graph_map = {}
        graph_meta: Dict = {}
        graph_projection_summary: Dict = {}
        if mode == "hybrid_graph" and enable_graph:
            graph_begin = time.perf_counter()
            graph_map, graph_meta = _graph_retrieve(
                query=query,
                candidate_k=candidate_k,
                graph_hops=graph_hops,
                kb_name=getattr(kb, "kb_name", None),
                graph_context_max_chars=graph_context_max_chars,
            )
            trace["stages"]["graph_sec"] = round(time.perf_counter() - graph_begin, 4)
            if not graph_map:
                trace["degraded_to_hybrid"] = True
            else:
                graph_map, graph_projection_summary = _project_graph_scores_to_question_docs(
                    dense_map=dense_map,
                    sparse_map=sparse_map,
                    graph_map=graph_map,
                )
        trace["graph"] = graph_meta
        if graph_projection_summary:
            trace["graph"]["question_projection"] = graph_projection_summary

        merge_begin = time.perf_counter()
        merged_map = _merge_scores(
            mode="hybrid" if mode == "hybrid_graph" else mode,
            dense_map=dense_map,
            sparse_map=sparse_map,
            graph_map={} if mode == "hybrid_graph" else graph_map,
        )
        candidates = sorted(merged_map.values(), key=lambda x: x.final_score, reverse=True)[
            :candidate_k
        ]
        if mode == "hybrid_graph" and enable_graph and graph_map:
            graph_rerank_begin = time.perf_counter()
            graph_local_top_n = min(candidate_k, max(top_k * 3, 10))
            candidates = _apply_graph_local_rerank(
                candidates=candidates,
                graph_map=graph_map,
                top_n=graph_local_top_n,
            )[:candidate_k]
            trace["stages"]["graph_local_rerank_sec"] = round(time.perf_counter() - graph_rerank_begin, 4)
            trace["stages"]["graph_local_rerank_top_n"] = int(graph_local_top_n)
        trace["stages"]["merge_sec"] = round(time.perf_counter() - merge_begin, 4)
    else:
        # Non-FAISS backends currently fallback to dense retrieval.
        dense_begin = time.perf_counter()
        candidates = _fallback_dense(kb, normalized_query, candidate_k, score_threshold)
        trace["stages"]["dense_sec"] = round(time.perf_counter() - dense_begin, 4)
        graph_meta: Dict = {}
        graph_projection_summary: Dict = {}
        if mode == "hybrid_graph" and enable_graph:
            graph_begin = time.perf_counter()
            graph_map, graph_meta = _graph_retrieve(
                query=query,
                candidate_k=candidate_k,
                graph_hops=graph_hops,
                kb_name=getattr(kb, "kb_name", None),
                graph_context_max_chars=graph_context_max_chars,
            )
            trace["stages"]["graph_sec"] = round(time.perf_counter() - graph_begin, 4)
            if graph_map:
                graph_map, graph_projection_summary = _project_graph_scores_to_question_docs(
                    dense_map={_extract_doc_id(x.doc): x for x in candidates},
                    sparse_map={},
                    graph_map=graph_map,
                )
                merge_begin = time.perf_counter()
                merged = _merge_scores(
                    mode="hybrid",
                    dense_map={_extract_doc_id(x.doc): x for x in candidates},
                    sparse_map={},
                    graph_map={},
                )
                candidates = sorted(
                    merged.values(), key=lambda x: x.final_score, reverse=True
                )[:candidate_k]
                graph_rerank_begin = time.perf_counter()
                graph_local_top_n = min(candidate_k, max(top_k * 3, 10))
                candidates = _apply_graph_local_rerank(
                    candidates=candidates,
                    graph_map=graph_map,
                    top_n=graph_local_top_n,
                )[:candidate_k]
                trace["stages"]["graph_local_rerank_sec"] = round(time.perf_counter() - graph_rerank_begin, 4)
                trace["stages"]["graph_local_rerank_top_n"] = int(graph_local_top_n)
                trace["stages"]["merge_sec"] = round(time.perf_counter() - merge_begin, 4)
            else:
                trace["degraded_to_hybrid"] = True
        trace["graph"] = graph_meta
        if graph_projection_summary:
            trace["graph"]["question_projection"] = graph_projection_summary

    trace["stages"]["candidate_count"] = len(candidates)

    if enable_rerank and candidates:
        try:
            rerank_begin = time.perf_counter()
            candidates = _apply_rerank(
                query=query,
                docs=candidates,
                rerank_top_n=rerank_top_n,
                reranker_model=reranker_model,
                reranker_max_length=reranker_max_length,
                rerank_doc_max_chars=rerank_doc_max_chars,
            )
            trace["stages"]["rerank_applied"] = True
            trace["stages"]["reranked_count"] = len(candidates)
            trace["stages"]["rerank_sec"] = round(time.perf_counter() - rerank_begin, 4)
        except Exception as e:
            logger.warning(f"rerank failed, fallback to fused ranking: {e}")
            trace["stages"]["rerank_applied"] = False
            candidates = candidates[:top_k]
    else:
        candidates = candidates[:top_k]
        trace["stages"]["rerank_applied"] = False

    trace["stages"]["final_count"] = len(candidates)
    trace["stages"]["total_retrieval_sec"] = round(time.perf_counter() - overall_begin, 4)
    trace["top_candidates"] = [
        {
            "id": _extract_doc_id(x.doc),
            "source": str((x.doc.metadata or {}).get("source", "")),
            "question_id": _extract_question_id(x.doc),
            "chunk_kind": str((x.doc.metadata or {}).get("chunk_kind", "")),
            "graph_support_chunk_count": int((x.doc.metadata or {}).get("graph_support_chunk_count", 0) or 0),
            "dense_score": float(x.dense_score),
            "sparse_score": float(x.sparse_score),
            "graph_score": float(x.graph_score),
            "rerank_score": float(x.rerank_score),
            "final_score": float(x.final_score),
        }
        for x in candidates[: min(20, len(candidates))]
    ]
    return [x.to_document() for x in candidates], trace
