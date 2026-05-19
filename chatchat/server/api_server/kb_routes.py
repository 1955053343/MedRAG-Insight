from __future__ import annotations

from typing import List, Literal

from fastapi import APIRouter, Request

from chatchat.settings import Settings
from chatchat.server.api_server.api_schemas import OpenAIChatInput
from chatchat.server.chat.file_chat import upload_temp_docs
from chatchat.server.chat.kb_chat import kb_chat
from chatchat.server.knowledge_base.kb_api import create_kb, delete_kb, list_kbs
from chatchat.server.knowledge_base.kb_cache.faiss_cache import memo_faiss_pool
from chatchat.server.knowledge_base.kb_doc_api import (
    build_graph_index,
    delete_docs,
    download_doc,
    graph_config_recommendation,
    list_files,
    preview_graph_data,
    recreate_qa_vector_store,
    recreate_vector_store,
    search_docs,
    search_temp_docs,
    update_docs,
    update_info,
    upload_docs,
    upload_qa_docs,
)
from chatchat.server.knowledge_base.kb_summary_api import (
    recreate_summary_vector_store,
    summary_doc_ids_to_vector_store,
    summary_file_to_vector_store,
)
from chatchat.server.utils import BaseResponse, ListResponse


kb_router = APIRouter(prefix="/knowledge_base", tags=["Knowledge Base Management"])


def _as_bool(value, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "y", "on"}:
            return True
        if lowered in {"0", "false", "no", "n", "off"}:
            return False
    return default


def _as_int(value, default: int, minimum: int | None = None, maximum: int | None = None) -> int:
    try:
        parsed = int(value)
    except Exception:
        parsed = default
    if minimum is not None:
        parsed = max(minimum, parsed)
    if maximum is not None:
        parsed = min(maximum, parsed)
    return parsed


def _as_float(value, default: float, minimum: float | None = None, maximum: float | None = None) -> float:
    try:
        parsed = float(value)
    except Exception:
        parsed = default
    if minimum is not None:
        parsed = max(minimum, parsed)
    if maximum is not None:
        parsed = min(maximum, parsed)
    return parsed


def _as_graph_context_mode(value, default: str) -> str:
    if value is None:
        return default
    mode = str(value).strip().lower()
    if mode in {"off", "on", "auto"}:
        return mode
    return default


@kb_router.post(
    "/{mode}/{param}/chat/completions",
    summary="Knowledge base chat, OpenAI-compatible",
)
async def kb_chat_endpoint(
    mode: Literal["local_kb", "temp_kb", "search_engine"],
    param: str,
    body: OpenAIChatInput,
    request: Request,
):
    if body.max_tokens in [None, 0]:
        body.max_tokens = Settings.model_settings.MAX_TOKENS

    extra = body.model_extra
    return await kb_chat(
        query=body.messages[-1]["content"],
        mode=mode,
        kb_name=param,
        top_k=extra.get("top_k", Settings.kb_settings.VECTOR_SEARCH_TOP_K),
        score_threshold=extra.get("score_threshold", Settings.kb_settings.SCORE_THRESHOLD),
        history=body.messages[:-1],
        stream=body.stream,
        model=body.model,
        temperature=body.temperature,
        max_tokens=body.max_tokens,
        prompt_name=extra.get("prompt_name", "default"),
        return_direct=extra.get("return_direct", False),
        retrieval_mode=extra.get("retrieval_mode", "hybrid"),
        candidate_k=extra.get("candidate_k"),
        enable_graph=extra.get("enable_graph", False),
        graph_hops=extra.get("graph_hops", 2),
        enable_rerank=extra.get("enable_rerank", False),
        rerank_top_n=extra.get("rerank_top_n"),
        reranker_model=extra.get("reranker_model", "BAAI/bge-reranker-large"),
        reranker_max_length=extra.get("reranker_max_length", 1024),
        rerank_doc_max_chars=extra.get("rerank_doc_max_chars"),
        return_retrieval_trace=extra.get("return_retrieval_trace", False),
        graph_context_in_prompt=extra.get("graph_context_in_prompt", False),
        graph_context_max_chars=extra.get("graph_context_max_chars", 1200),
        answers_per_question=extra.get("answers_per_question", 2),
        enforce_evidence=extra.get("enforce_evidence", True),
        return_evidence_mapping=extra.get("return_evidence_mapping", True),
        enable_reflection_rag=_as_bool(
            extra.get("enable_reflection_rag"),
            Settings.kb_settings.ENABLE_REFLECTION_RAG,
        ),
        max_reflection_rounds=_as_int(
            extra.get("max_reflection_rounds"),
            Settings.kb_settings.MAX_REFLECTION_ROUNDS,
            minimum=1,
            maximum=3,
        ),
        reflection_score_threshold=_as_float(
            extra.get("reflection_score_threshold"),
            Settings.kb_settings.REFLECTION_SCORE_THRESHOLD,
            minimum=0.0,
            maximum=1.0,
        ),
        return_reflection_trace=_as_bool(
            extra.get("return_reflection_trace"),
            Settings.kb_settings.RETURN_REFLECTION_TRACE,
        ),
        reflection_graph_context_mode=_as_graph_context_mode(
            extra.get("reflection_graph_context_mode"),
            Settings.kb_settings.REFLECTION_GRAPH_CONTEXT_MODE,
        ),
        request=request,
    )


kb_router.get("/list_knowledge_bases", response_model=ListResponse, summary="List knowledge bases")(list_kbs)
kb_router.post("/create_knowledge_base", response_model=BaseResponse, summary="Create knowledge base")(create_kb)
kb_router.post("/delete_knowledge_base", response_model=BaseResponse, summary="Delete knowledge base")(delete_kb)
kb_router.get("/list_files", response_model=ListResponse, summary="List files in a knowledge base")(list_files)
kb_router.post("/search_docs", response_model=List[dict], summary="Search knowledge base docs")(search_docs)
kb_router.post("/upload_docs", response_model=BaseResponse, summary="Upload files to a generic knowledge base")(upload_docs)
kb_router.post("/upload_qa_docs", response_model=BaseResponse, summary="Upload question.csv or answer.csv to a QA-separated knowledge base")(upload_qa_docs)
kb_router.post("/delete_docs", response_model=BaseResponse, summary="Delete files from knowledge base")(delete_docs)
kb_router.post("/update_info", response_model=BaseResponse, summary="Update knowledge base description")(update_info)
kb_router.post("/update_docs", response_model=BaseResponse, summary="Re-index existing files in a generic knowledge base")(update_docs)
kb_router.get("/download_doc", summary="Download a knowledge base file")(download_doc)
kb_router.post("/recreate_vector_store", summary="Rebuild vector store from content folder for a generic knowledge base")(recreate_vector_store)
kb_router.post("/recreate_qa_vector_store", response_model=BaseResponse, summary="Rebuild vector store for a QA-separated knowledge base")(recreate_qa_vector_store)
kb_router.get("/graph/config/recommendation", response_model=BaseResponse, summary="Get recommended graph build config")(graph_config_recommendation)
kb_router.post("/graph/build", response_model=BaseResponse, summary="Build or rebuild knowledge graph index")(build_graph_index)
kb_router.post("/graph/preview", response_model=BaseResponse, summary="Preview graph nodes, relations and triples")(preview_graph_data)
kb_router.post("/upload_temp_docs", summary="Upload files into a temporary store for file chat")(upload_temp_docs)
kb_router.post("/search_temp_docs", summary="Search a temporary knowledge base")(search_temp_docs)


summary_router = APIRouter(prefix="/kb_summary_api")
summary_router.post("/summary_file_to_vector_store", summary="Summarize a single file")(summary_file_to_vector_store)
summary_router.post("/summary_doc_ids_to_vector_store", summary="Summarize docs by doc ids", response_model=BaseResponse)(summary_doc_ids_to_vector_store)
summary_router.post("/recreate_summary_vector_store", summary="Rebuild summary vector store")(recreate_summary_vector_store)

kb_router.include_router(summary_router)
