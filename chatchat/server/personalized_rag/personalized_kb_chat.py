from __future__ import annotations

import asyncio
import json
import uuid
from typing import AsyncIterable, Dict, List, Literal, Optional

from fastapi import Body, Request
from fastapi.concurrency import run_in_threadpool
from langchain.callbacks import AsyncIteratorCallbackHandler
from langchain.prompts.chat import ChatPromptTemplate
from sse_starlette.sse import EventSourceResponse

from chatchat.server.agent.tools_factory.search_internet import search_engine
from chatchat.server.api_server.api_schemas import OpenAIChatOutput
from chatchat.server.chat.utils import History
from chatchat.server.db.repository import (
    PERSONALIZED_CHAT_TYPE,
    add_memory_use_count,
    add_message_to_db,
    create_memory_candidate_from_round,
    ensure_personalized_conversation,
    get_personalization_context,
    update_message,
)
from chatchat.server.knowledge_base.kb_doc_api import (
    DEFAULT_QA_ANSWERS_PER_QUESTION,
    search_docs,
    search_temp_docs,
)
from chatchat.server.knowledge_base.kb_service.base import KBServiceFactory
from chatchat.server.knowledge_base.utils import build_knowledge_matches, format_reference
from chatchat.server.utils import (
    BaseResponse,
    api_address,
    build_logger,
    check_embed_model,
    get_ChatOpenAI,
    get_default_llm,
    get_prompt_template,
    wrap_done,
)
from chatchat.settings import Settings


logger = build_logger()


def _build_personalized_context(base_context: str, personalized_context: str) -> str:
    if not personalized_context:
        return base_context
    if not base_context:
        return f"[Personalized Context]\n{personalized_context}"
    return f"{base_context}\n\n[Personalized Context]\n{personalized_context}"


def _extract_used_memory_ids(personalization_refs: Dict) -> List[str]:
    return [x.get("id") for x in personalization_refs.get("memories", []) if x.get("id")]


async def personalized_kb_chat(
    query: str = Body(..., description="user input", examples=["你好"]),
    mode: Literal["local_kb", "temp_kb", "search_engine"] = Body("local_kb", description="knowledge source mode"),
    kb_name: str = Body("", description="knowledge base name or temp id or search engine name", examples=["samples"]),
    conversation_id: str = Body("", description="conversation id"),
    top_k: int = Body(Settings.kb_settings.VECTOR_SEARCH_TOP_K, description="retrieval top k"),
    score_threshold: float = Body(
        Settings.kb_settings.SCORE_THRESHOLD,
        description="score threshold",
        ge=0,
        le=2,
    ),
    history: List[History] = Body([], description="chat history"),
    stream: bool = Body(True, description="stream output"),
    model: str = Body(get_default_llm(), description="llm model name"),
    temperature: float = Body(Settings.model_settings.TEMPERATURE, description="llm temperature", ge=0.0, le=2.0),
    max_tokens: Optional[int] = Body(Settings.model_settings.MAX_TOKENS, description="max tokens"),
    prompt_name: str = Body("default", description="prompt template name"),
    return_direct: bool = Body(False, description="only return retrieval results"),
    retrieval_mode: Literal["dense", "hybrid", "hybrid_graph"] = Body("hybrid", description="retrieval mode"),
    candidate_k: Optional[int] = Body(None, description="candidate count before rerank"),
    enable_graph: bool = Body(False, description="enable graph retrieval"),
    graph_hops: int = Body(2, description="graph expansion hops"),
    graph_context_max_chars: int = Body(1800, ge=200, le=8000, description="graph context max chars"),
    answers_per_question: int = Body(
        DEFAULT_QA_ANSWERS_PER_QUESTION,
        ge=1,
        le=20,
        description="answers per question for QA KB",
    ),
    enable_rerank: bool = Body(False, description="enable rerank"),
    rerank_top_n: Optional[int] = Body(None, description="rerank top n"),
    reranker_model: str = Body("BAAI/bge-reranker-large", description="reranker model"),
    reranker_max_length: int = Body(1024, description="reranker max length"),
    rerank_doc_max_chars: Optional[int] = Body(None, description="doc truncate length before rerank"),
    return_retrieval_trace: bool = Body(False, description="return retrieval trace"),
    enable_personalization: bool = Body(True, description="enable personalization context"),
    auto_memory_candidate: bool = Body(True, description="enable auto candidate extraction"),
    request: Request = None,
):
    if mode == "local_kb":
        kb = KBServiceFactory.get_service_by_name(kb_name)
        if kb is None:
            return BaseResponse(code=404, msg=f"知识库未找到: {kb_name}")

    stream = True
    chat_type = PERSONALIZED_CHAT_TYPE

    async def iterator() -> AsyncIterable[str]:
        message_id = None
        resolved_conversation_id = conversation_id
        try:
            nonlocal history, prompt_name, max_tokens
            history = [History.from_data(h) for h in history]

            docs = []
            source_documents: List[str] = []
            knowledge_matches: List[Dict] = []

            if mode == "local_kb":
                kb = KBServiceFactory.get_service_by_name(kb_name)
                ok, msg = kb.check_embed_model()
                if not ok:
                    raise ValueError(msg)
                docs = await run_in_threadpool(
                    search_docs,
                    query=query,
                    knowledge_base_name=kb_name,
                    top_k=top_k,
                    score_threshold=score_threshold,
                    file_name="",
                    metadata={},
                    retrieval_mode=retrieval_mode,
                    candidate_k=candidate_k,
                    enable_graph=enable_graph,
                    graph_hops=graph_hops,
                    graph_context_max_chars=graph_context_max_chars,
                    answers_per_question=answers_per_question,
                    enable_rerank=enable_rerank,
                    rerank_top_n=rerank_top_n,
                    reranker_model=reranker_model,
                    reranker_max_length=reranker_max_length,
                    rerank_doc_max_chars=rerank_doc_max_chars,
                    return_retrieval_trace=return_retrieval_trace,
                )
                source_documents = format_reference(kb_name, docs, api_address(is_public=True))
                knowledge_matches = build_knowledge_matches(kb_name, docs, api_address(is_public=True))
            elif mode == "temp_kb":
                ok, msg = check_embed_model()
                if not ok:
                    raise ValueError(msg)
                docs = await run_in_threadpool(
                    search_temp_docs,
                    kb_name,
                    query=query,
                    top_k=top_k,
                    score_threshold=score_threshold,
                )
                source_documents = format_reference(kb_name, docs, api_address(is_public=True))
                knowledge_matches = build_knowledge_matches(kb_name, docs, api_address(is_public=True))
            elif mode == "search_engine":
                result = await run_in_threadpool(search_engine, query, top_k, kb_name)
                docs = [x.dict() for x in result.get("docs", [])]
                source_documents = [
                    f"出处 [{i + 1}] [{d['metadata']['filename']}]({d['metadata']['source']})\n\n{d['page_content']}\n\n"
                    for i, d in enumerate(docs)
                ]

            if not source_documents:
                source_documents = ["<span style='color:red'>未找到相关文档，以下回答可能来自模型通用能力。</span>"]

            if not resolved_conversation_id:
                resolved_conversation_id = uuid.uuid4().hex
            ensure_personalized_conversation(
                conversation_id=resolved_conversation_id,
                name=(query[:20] if query else "个性化RAG会话"),
            )

            message_id = add_message_to_db(
                chat_type=chat_type,
                query=query,
                conversation_id=resolved_conversation_id,
            )

            personalized_context = ""
            personalization_refs = {
                "profile": {},
                "memories": [],
                "plans": [],
                "work_logs": [],
            }
            if enable_personalization:
                personalized_context, personalization_refs = get_personalization_context(query=query)

            if return_direct:
                ret = OpenAIChatOutput(
                    id=f"chat{uuid.uuid4()}",
                    object="chat.completion.chunk",
                    content="",
                    role="assistant",
                    model=model,
                    docs=source_documents,
                    knowledge_matches=knowledge_matches,
                    personalization_refs=personalization_refs,
                    conversation_id=resolved_conversation_id,
                    message_id=message_id,
                )
                yield ret.model_dump_json()
                return

            callback = AsyncIteratorCallbackHandler()
            callbacks = [callback]

            if max_tokens in [None, 0]:
                max_tokens = Settings.model_settings.MAX_TOKENS

            llm = get_ChatOpenAI(
                model_name=model,
                temperature=temperature,
                max_tokens=max_tokens,
                callbacks=callbacks,
            )

            doc_context = "\n\n".join([doc["page_content"] for doc in docs]) if docs else ""
            context = _build_personalized_context(doc_context, personalized_context)

            if len(docs) == 0:
                prompt_name = "empty"
            prompt_template = get_prompt_template("rag", prompt_name)
            input_msg = History(role="user", content=prompt_template).to_msg_template(False)
            chat_prompt = ChatPromptTemplate.from_messages([i.to_msg_template() for i in history] + [input_msg])
            chain = chat_prompt | llm

            task = asyncio.create_task(
                wrap_done(chain.ainvoke({"context": context, "question": query}), callback.done),
            )

            first_chunk = OpenAIChatOutput(
                id=f"chat{uuid.uuid4()}",
                object="chat.completion.chunk",
                content="",
                role="assistant",
                model=model,
                docs=source_documents,
                knowledge_matches=knowledge_matches,
                personalization_refs=personalization_refs,
                conversation_id=resolved_conversation_id,
                message_id=message_id,
            )
            yield first_chunk.model_dump_json()

            answer_text = ""
            async for token in callback.aiter():
                answer_text += token or ""
                ret = OpenAIChatOutput(
                    id=f"chat{uuid.uuid4()}",
                    object="chat.completion.chunk",
                    content=token,
                    role="assistant",
                    model=model,
                    conversation_id=resolved_conversation_id,
                    message_id=message_id,
                )
                yield ret.model_dump_json()
            await task

            update_message(
                message_id=message_id,
                response=answer_text,
                metadata={
                    "mode": mode,
                    "kb_name": kb_name,
                    "docs_count": len(docs),
                    "knowledge_matches": knowledge_matches,
                    "personalization_refs": personalization_refs,
                },
            )

            used_memory_ids = _extract_used_memory_ids(personalization_refs)
            add_memory_use_count(used_memory_ids)

            if auto_memory_candidate:
                candidate_memory_id = create_memory_candidate_from_round(
                    query=query,
                    answer=answer_text,
                    conversation_id=resolved_conversation_id,
                    message_id=message_id,
                )
                if candidate_memory_id:
                    tail = OpenAIChatOutput(
                        id=f"chat{uuid.uuid4()}",
                        object="chat.completion.chunk",
                        content="",
                        role="assistant",
                        model=model,
                        memory_candidate_id=candidate_memory_id,
                        conversation_id=resolved_conversation_id,
                        message_id=message_id,
                    )
                    yield tail.model_dump_json()

        except asyncio.exceptions.CancelledError:
            logger.warning("personalized rag stream has been interrupted by user.")
            return
        except Exception as e:
            logger.error(f"error in personalized rag chat: {e}")
            if message_id:
                update_message(message_id=message_id, response=f"[ERROR] {e}")
            yield {"data": json.dumps({"error": str(e)})}
            return

    if stream:
        return EventSourceResponse(iterator())
    return await iterator().__anext__()
