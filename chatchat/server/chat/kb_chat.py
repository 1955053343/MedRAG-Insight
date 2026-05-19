from __future__ import annotations

import asyncio, json, re, time
import uuid
from pathlib import Path
from typing import AsyncIterable, Dict, List, Optional, Literal

from fastapi import Body, Request
from fastapi.concurrency import run_in_threadpool
from sse_starlette.sse import EventSourceResponse
from langchain.callbacks import AsyncIteratorCallbackHandler
from langchain.prompts.chat import ChatPromptTemplate


from chatchat.settings import Settings
from chatchat.server.agent.tools_factory.search_internet import search_engine
from chatchat.server.api_server.api_schemas import OpenAIChatOutput
from chatchat.server.chat.utils import History
from chatchat.server.knowledge_base.reflection_orchestrator import run_reflection_rag
from chatchat.server.knowledge_base.reflection_schema import ReflectionStatus, dumps_json
from chatchat.server.knowledge_base.kb_service.base import KBServiceFactory
from chatchat.server.knowledge_base.qa_kb import DEFAULT_QA_ANSWERS_PER_QUESTION
from chatchat.server.knowledge_base.kb_doc_api import search_docs, search_temp_docs
from chatchat.server.knowledge_base.utils import build_knowledge_matches, format_reference
from chatchat.server.utils import (wrap_done, get_ChatOpenAI, get_default_llm,
                                   BaseResponse, get_prompt_template, build_logger,
                                   check_embed_model, api_address
                                )


logger = build_logger()
DEFAULT_LOCAL_RERANKER_MODEL = str(
    Path(__file__).resolve().parents[3] / "models" / "BAAI" / "bge-reranker-base"
)

EVIDENCE_REFUSAL_MESSAGE = "根据现有证据无法回答该问题。请补充更具体的症状、时间和检查信息后再问。"
EVIDENCE_CONSTRAINT_APPEND_PROMPT = """

【证据约束要求】
1. 你只能依据“已知信息”中的证据片段作答，证据片段使用 [E1]...[En] 编号。
2. 分析完每个证据片段后给出一个结论，每条结论后必须标注证据编号，格式示例：[E1] 或 [E1][E2]。
3. 如果证据不足以支持结论，必须明确写“根据现有证据无法回答该问题”。
4. 关键词或者医学术语优先加粗
5. 回答末尾必须附加一个 Markdown 表格（图表），表头固定为：序号 | 结论 | 片段编号 | 对应片段重点核心句子。
6. 表格中每一行对应一条结论，片段编号 填写一个或多个证据编号（如 [E1]、[E2],[E3]），对应一个或多个片段重点核心句子 必须来自已知证据片段并保持完全一致不得修改，如果核心句子不连贯：中间的非必要非核心句子用省略号代替。
"""


def _normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _build_evidence_catalog(docs: List[Dict], max_chars: int = 280) -> List[Dict]:
    catalog = []
    for i, doc in enumerate(docs, start=1):
        metadata = doc.get("metadata") or {}
        content = _normalize_space(doc.get("page_content", ""))
        if len(content) > max_chars:
            content = content[:max_chars] + "..."
        catalog.append(
            {
                "evidence_id": f"E{i}",
                "source": str(metadata.get("source", "")),
                "doc_id": str(doc.get("id") or metadata.get("id") or ""),
                "content": content,
            }
        )
    return catalog


def _build_evidence_context(catalog: List[Dict]) -> str:
    lines = []
    for item in catalog:
        source = item.get("source", "")
        doc_id = item.get("doc_id", "")
        meta = f"来源: {source}" if source else "来源: 未知"
        if doc_id:
            meta += f" | 文档ID: {doc_id}"
        lines.append(
            f"[{item['evidence_id']}] {meta}\n证据内容: {item.get('content', '')}"
        )
    return "\n\n".join(lines)


def _append_graph_context(base_context: str, graph_context: str) -> str:
    graph_context = _normalize_space(graph_context)
    if not graph_context:
        return base_context
    if not base_context:
        return f"[GRAPH CONTEXT]\n{graph_context}"
    return f"{base_context}\n\n[GRAPH CONTEXT]\n{graph_context}"


def _serialize_reflection_event(event_type: str, payload: Dict) -> str:
    return dumps_json({"type": event_type, "data": payload})


def _normalize_evidence_ids(ids) -> List[str]:
    normalized = []
    if not isinstance(ids, list):
        return normalized
    for x in ids:
        s = str(x).strip().upper()
        if not s:
            continue
        if not s.startswith("E"):
            s = f"E{s}"
        if re.fullmatch(r"E\d+", s) and s not in normalized:
            normalized.append(s)
    return normalized


def _extract_evidence_mapping(answer_text: str) -> List[Dict]:
    text = str(answer_text or "")
    mappings: List[Dict] = []

    # Backward compatibility: still parse JSON block if model unexpectedly outputs it.
    for block in re.findall(r"```json\s*([\s\S]*?)```", text, flags=re.IGNORECASE):
        try:
            payload = json.loads(block.strip())
        except Exception:
            continue
        items = payload.get("conclusion_evidence_map", [])
        if isinstance(items, list):
            for item in items:
                if not isinstance(item, dict):
                    continue
                conclusion = _normalize_space(item.get("conclusion", ""))
                evidence_ids = _normalize_evidence_ids(item.get("evidence_ids", []))
                if conclusion and evidence_ids:
                    mappings.append(
                        {
                            "conclusion": conclusion,
                            "evidence_ids": evidence_ids,
                        }
                    )
        if mappings:
            return mappings

    section_text = text
    section_match = re.search(
        r"(?:^|\n)\s*(?:结论|结论列表|要点)\s*[：:]\s*([\s\S]*)$",
        text,
        flags=re.IGNORECASE,
    )
    if section_match:
        section_text = section_match.group(1)

    weak_reasoning_markers = [
        "首先",
        "接下来",
        "根据已知信息",
        "最后",
        "这样一来",
        "json",
        "conclusion_evidence_map",
        "我需要",
    ]

    for line in section_text.splitlines():
        raw = _normalize_space(line)
        if not raw:
            continue
        if raw.startswith("```") or raw.startswith("{") or raw.startswith("}"):
            continue
        ids = re.findall(r"\[E(\d+)\]", line, flags=re.IGNORECASE)
        if not ids:
            continue

        conclusion = re.sub(r"^\s*(?:[-*•]|(?:\d+[\.?\)]))\s*", "", raw)
        conclusion = re.sub(r"(?:\s*\[E\d+\])+\s*$", "", conclusion, flags=re.IGNORECASE)
        conclusion = re.sub(r"^\s*(?:结论|要点)\s*[：:]\s*", "", conclusion).strip()
        conclusion = _normalize_space(conclusion)

        if any(marker in conclusion.lower() for marker in [x.lower() for x in weak_reasoning_markers]):
            continue
        if len(conclusion) < 2 or len(conclusion) > 80:
            continue

        evidence_ids = _normalize_evidence_ids([f"E{i}" for i in ids])
        if conclusion and evidence_ids:
            mappings.append(
                {
                    "conclusion": conclusion,
                    "evidence_ids": evidence_ids,
                }
            )

    dedup = []
    seen = set()
    for item in mappings:
        key = (item["conclusion"], tuple(item["evidence_ids"]))
        if key in seen:
            continue
        seen.add(key)
        dedup.append(item)
    return dedup


def _format_answer_from_mapping(evidence_mapping: List[Dict]) -> str:
    if not evidence_mapping:
        return ""
    lines = ["基于已知证据，结论如下："]
    for idx, item in enumerate(evidence_mapping, start=1):
        conclusion = _normalize_space(item.get("conclusion", ""))
        evidence_ids = _normalize_evidence_ids(item.get("evidence_ids", []))
        if not conclusion or not evidence_ids:
            continue
        refs = "".join([f"[{e}]" for e in evidence_ids])
        lines.append(f"{idx}. {conclusion}：{refs}")
    return "\n".join(lines) if len(lines) > 1 else ""


def _sanitize_evidence_answer(answer_text: str) -> str:
    text = str(answer_text or "")
    text = re.sub(r"```[\s\S]*?```", "", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\{\s*\"conclusion_evidence_map\"\s*:[\s\S]*?\}\s*$",
        "",
        text,
        flags=re.IGNORECASE,
    )
    drop_markers = (
        "首先，我需要",
        "接下来",
        "根据已知信息",
        "最后",
        "这样一来",
        "每个要点都需要",
        "并附上json",
    )
    kept: List[str] = []
    for line in text.splitlines():
        raw = _normalize_space(line)
        if not raw:
            continue
        low = raw.lower()
        if raw.startswith("```") or raw.startswith("{") or raw.startswith("}"):
            continue
        if "conclusion_evidence_map" in low:
            continue
        if any(marker in low for marker in [x.lower() for x in drop_markers]):
            continue
        kept.append(raw)
    return "\n".join(kept).strip()


async def kb_chat(query: str = Body(..., description="用户输入", examples=["你好"]),
                mode: Literal["local_kb", "temp_kb", "search_engine"] = Body("local_kb", description="知识来源"),
                kb_name: str = Body("", description="mode=local_kb时为知识库名称；temp_kb时为临时知识库ID，search_engine时为搜索引擎名称", examples=["samples"]),
                top_k: int = Body(Settings.kb_settings.VECTOR_SEARCH_TOP_K, description="匹配向量数"),
                score_threshold: float = Body(
                    Settings.kb_settings.SCORE_THRESHOLD,
                    description="知识库匹配相关度阈值，取值范围在0-1之间，SCORE越小，相关度越高，取到1相当于不筛选，建议设置在0.5左右",
                    ge=0,
                    le=2,
                ),
                history: List[History] = Body(
                    [],
                    description="历史对话",
                    examples=[[
                        {"role": "user",
                        "content": "我们来玩成语接龙，我先来，生龙活虎"},
                        {"role": "assistant",
                        "content": "虎头虎脑"}]]
                ),
                stream: bool = Body(True, description="流式输出"),
                model: str = Body(get_default_llm(), description="LLM 模型名称。"),
                temperature: float = Body(Settings.model_settings.TEMPERATURE, description="LLM 采样温度", ge=0.0, le=2.0),
                max_tokens: Optional[int] = Body(
                    Settings.model_settings.MAX_TOKENS,
                    description="限制LLM生成Token数量，默认None代表模型最大值"
                ),
                prompt_name: str = Body(
                    "default",
                    description="使用的prompt模板名称(在prompt_settings.yaml中配置)"
                ),
                return_direct: bool = Body(False, description="直接返回检索结果，不送入 LLM"),
                retrieval_mode: Literal["dense", "hybrid", "hybrid_graph"] = Body(
                    "hybrid", description="检索模式：dense / hybrid / hybrid_graph"
                ),
                candidate_k: Optional[int] = Body(
                    None, description="重排前候选数量（默认 top_k*4）"
                ),
                enable_graph: bool = Body(False, description="是否启用图检索增强"),
                graph_hops: int = Body(2, description="图扩展跳数"),
                enable_rerank: bool = Body(False, description="是否启用重排"),
                rerank_top_n: Optional[int] = Body(
                    None, description="重排后保留数量（默认 top_k）"
                ),
                reranker_model: str = Body(
                    DEFAULT_LOCAL_RERANKER_MODEL, description="重排模型"
                ),
                reranker_max_length: int = Body(
                    512, description="重排模型最大输入长度"
                ),
                rerank_doc_max_chars: Optional[int] = Body(
                    None, description="重排前单个文档截断字符数"
                ),
                return_retrieval_trace: bool = Body(
                    False, description="是否返回检索轨迹"
                ),
                graph_context_in_prompt: bool = Body(
                    False, description="是否将图上下文拼接到Prompt"
                ),
                graph_context_max_chars: int = Body(
                    1800, ge=200, le=8000, description="图上下文最大字符数"
                ),
                answers_per_question: int = Body(
                    DEFAULT_QA_ANSWERS_PER_QUESTION,
                    ge=1,
                    le=20,
                    description="QA-separated KB answer expansion count per retrieved question",
                ),
                enforce_evidence: bool = Body(
                    True, description="是否启用证据约束生成"
                ),
                return_evidence_mapping: bool = Body(
                    True, description="是否返回结论-证据映射结构"
                ),
                enable_reflection_rag: bool = Body(
                    Settings.kb_settings.ENABLE_REFLECTION_RAG,
                    description="是否启用自反思检索优化",
                ),
                max_reflection_rounds: int = Body(
                    Settings.kb_settings.MAX_REFLECTION_ROUNDS,
                    ge=1,
                    le=3,
                    description="自反思检索最大轮数",
                ),
                reflection_score_threshold: float = Body(
                    Settings.kb_settings.REFLECTION_SCORE_THRESHOLD,
                    ge=0.0,
                    le=1.0,
                    description="自反思检索达标阈值",
                ),
                return_reflection_trace: bool = Body(
                    Settings.kb_settings.RETURN_REFLECTION_TRACE,
                    description="是否返回自反思过程日志",
                ),
                reflection_graph_context_mode: Literal["off", "on", "auto"] = Body(
                    Settings.kb_settings.REFLECTION_GRAPH_CONTEXT_MODE,
                    description="图谱上下文进入最终 prompt 的策略",
                ),
                request: Request = None,
                ):
    if mode == "local_kb":
        kb = KBServiceFactory.get_service_by_name(kb_name)
        if kb is None:
            return BaseResponse(code=404, msg=f"未找到知识库 {kb_name}")
    # Respect caller preference; default to stream when value is absent.
    stream = True if stream is None else bool(stream)
    
    async def knowledge_base_chat_iterator() -> AsyncIterable[str]:
        try:
            nonlocal history, prompt_name, max_tokens

            history = [History.from_data(h) for h in history]

            retrieval_trace = {}
            graph_context = ""
            graph_trace = {}
            reflection_trace_payload = None
            evidence_catalog: List[Dict] = []
            knowledge_matches: List[Dict] = []
            if mode == "local_kb":
                kb = KBServiceFactory.get_service_by_name(kb_name)
                ok, msg = kb.check_embed_model()
                if not ok:
                    raise ValueError(msg)
                if enable_reflection_rag:
                    status_queue: asyncio.Queue = asyncio.Queue()

                    async def _status_callback(status: ReflectionStatus):
                        await status_queue.put(status.model_dump())

                    try:
                        reflection_task = asyncio.create_task(
                            run_reflection_rag(
                                original_query=query,
                                knowledge_base_name=kb_name,
                                top_k=top_k,
                                score_threshold=score_threshold,
                                retrieval_mode=retrieval_mode,
                                enable_graph=enable_graph,
                                candidate_k=candidate_k,
                                graph_hops=graph_hops,
                                graph_context_max_chars=graph_context_max_chars,
                                enable_rerank=enable_rerank,
                                rerank_top_n=rerank_top_n,
                                reranker_model=reranker_model,
                                reranker_max_length=reranker_max_length,
                                rerank_doc_max_chars=rerank_doc_max_chars,
                                answers_per_question=answers_per_question,
                                model_name=model,
                                temperature=temperature,
                                max_reflection_rounds=max_reflection_rounds,
                                reflection_score_threshold=reflection_score_threshold,
                                enable_query_rewrite=Settings.kb_settings.ENABLE_QUERY_REWRITE,
                                enable_retrieval_evaluation=Settings.kb_settings.ENABLE_RETRIEVAL_EVALUATION,
                                reflection_graph_context_mode=reflection_graph_context_mode,
                                status_callback=_status_callback,
                            )
                        )
                        while True:
                            if reflection_task.done() and status_queue.empty():
                                break
                            try:
                                payload = await asyncio.wait_for(status_queue.get(), timeout=0.1)
                                if stream:
                                    yield _serialize_reflection_event("reflection_status", payload)
                            except asyncio.TimeoutError:
                                continue
                        reflection_bundle = await reflection_task
                        docs = reflection_bundle.final_docs
                        retrieval_trace = reflection_bundle.final_retrieval_trace or {}
                        graph_context = (
                            str(reflection_bundle.graph_context or "").strip()
                            if reflection_bundle.use_graph_context
                            else ""
                        )
                        graph_trace = reflection_bundle.final_graph_trace or {}
                        if return_reflection_trace:
                            reflection_trace_payload = reflection_bundle.to_frontend_payload()
                    except Exception as e:
                        logger.warning(f"reflection rag failed, fallback to single retrieval: {e}")
                        if stream:
                            yield _serialize_reflection_event(
                                "reflection_status",
                                {
                                    "stage": "fallback",
                                    "round_index": None,
                                    "message": "自反思检索过程中出现异常，已退回普通检索流程……",
                                    "query": query,
                                    "retrieval_mode": retrieval_mode,
                                    "enable_graph": enable_graph,
                                    "score": None,
                                },
                            )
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
                            enable_rerank=enable_rerank,
                            rerank_top_n=rerank_top_n,
                            reranker_model=reranker_model,
                            reranker_max_length=reranker_max_length,
                            rerank_doc_max_chars=rerank_doc_max_chars,
                            answers_per_question=answers_per_question,
                            return_retrieval_trace=(
                                return_retrieval_trace or (enable_graph and graph_context_in_prompt)
                            ),
                        )
                else:
                    docs = await run_in_threadpool(search_docs,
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
                                                    enable_rerank=enable_rerank,
                                                    rerank_top_n=rerank_top_n,
                                                    reranker_model=reranker_model,
                                                    reranker_max_length=reranker_max_length,
                                                    rerank_doc_max_chars=rerank_doc_max_chars,
                                                    answers_per_question=answers_per_question,
                                                    return_retrieval_trace=(
                                                        return_retrieval_trace
                                                        or (enable_graph and graph_context_in_prompt)
                                                    ))
                if docs and not retrieval_trace:
                    first_meta = docs[0].get("metadata") or {}
                    retrieval_trace = first_meta.get("retrieval_trace", {})
                    if not graph_context:
                        graph_context = str(first_meta.get("graph_context") or "").strip()
                    if not graph_trace:
                        graph_trace = first_meta.get("graph_trace") or {}
                source_documents = format_reference(kb_name, docs, api_address(is_public=True))
                knowledge_matches = build_knowledge_matches(kb_name, docs, api_address(is_public=True))
            elif mode == "temp_kb":
                ok, msg = check_embed_model()
                if not ok:
                    raise ValueError(msg)
                docs = await run_in_threadpool(search_temp_docs,
                                                kb_name,
                                                query=query,
                                                top_k=top_k,
                                                score_threshold=score_threshold)
                source_documents = format_reference(kb_name, docs, api_address(is_public=True))
                knowledge_matches = build_knowledge_matches(kb_name, docs, api_address(is_public=True))
            elif mode == "search_engine":
                result = await run_in_threadpool(search_engine, query, top_k, kb_name)
                docs = [x.dict() for x in result.get("docs", [])]
                source_documents = [f"""出处 [{i + 1}] [{d['metadata']['filename']}]({d['metadata']['source']}) \n\n{d['page_content']}\n\n""" for i,d in enumerate(docs)]
            else:
                docs = []
                source_documents = []

            if enforce_evidence:
                evidence_catalog = _build_evidence_catalog(docs)
            # import rich
            # rich.print(dict(
            #     mode=mode,
            #     query=query,
            #     knowledge_base_name=kb_name,
            #     top_k=top_k,
            #     score_threshold=score_threshold,
            # ))
            # rich.print(docs)
            if return_direct:
                ret = OpenAIChatOutput(
                    id=f"chat{uuid.uuid4()}",
                    model=None,
                    object="chat.completion",
                    content="",
                    role="assistant",
                    finish_reason="stop",
                    docs=source_documents,
                    knowledge_matches=knowledge_matches,
                    retrieval_trace=retrieval_trace if return_retrieval_trace else None,
                    reflection_trace=reflection_trace_payload if return_reflection_trace else None,
                    evidence_catalog=evidence_catalog if enforce_evidence else None,
                    graph_context=graph_context or None,
                    graph_trace=graph_trace or None,
                )
                yield ret.model_dump_json()
                if stream and enable_reflection_rag and return_reflection_trace and reflection_trace_payload:
                    yield _serialize_reflection_event("reflection_trace", reflection_trace_payload)
                return

            callback = AsyncIteratorCallbackHandler()
            callbacks = [callback]

            # Enable langchain-chatchat to support langfuse
            import os
            langfuse_secret_key = os.environ.get('LANGFUSE_SECRET_KEY')
            langfuse_public_key = os.environ.get('LANGFUSE_PUBLIC_KEY')
            langfuse_host = os.environ.get('LANGFUSE_HOST')
            if langfuse_secret_key and langfuse_public_key and langfuse_host :
                from langfuse import Langfuse
                from langfuse.callback import CallbackHandler
                langfuse_handler = CallbackHandler()
                callbacks.append(langfuse_handler)

            if max_tokens in [None, 0]:
                max_tokens = Settings.model_settings.MAX_TOKENS

            llm = get_ChatOpenAI(
                model_name=model,
                temperature=temperature,
                max_tokens=max_tokens,
                callbacks=callbacks,
            )
            # TODO： 视情况使用 API
            # # 加入reranker
            # if Settings.kb_settings.USE_RERANKER:
            #     reranker_model_path = get_model_path(Settings.kb_settings.RERANKER_MODEL)
            #     reranker_model = LangchainReranker(top_n=top_k,
            #                                     device=embedding_device(),
            #                                     max_length=Settings.kb_settings.RERANKER_MAX_LENGTH,
            #                                     model_name_or_path=reranker_model_path
            #                                     )
            #     print("-------------before rerank-----------------")
            #     print(docs)
            #     docs = reranker_model.compress_documents(documents=docs,
            #                                              query=query)
            #     print("------------after rerank------------------")
            #     print(docs)
            if enforce_evidence:
                context = _build_evidence_context(evidence_catalog)
            else:
                context = "\n\n".join([doc["page_content"] for doc in docs])
            if enable_reflection_rag and graph_context:
                context = _append_graph_context(context, graph_context)
            elif graph_context_in_prompt:
                context = _append_graph_context(context, graph_context)
            if retrieval_trace is None:
                retrieval_trace = {}
            retrieval_trace.setdefault("stages", {})
            retrieval_trace["stages"]["docs_count"] = len(docs)
            retrieval_trace["stages"]["context_chars"] = len(context)
            retrieval_trace["stages"]["graph_context_chars"] = len(graph_context or "")

            if len(docs) == 0:  # 如果没有找到相关文档，使用empty模板
                prompt_name = "empty"
            prompt_template = get_prompt_template("rag", prompt_name)
            if enforce_evidence and prompt_name != "empty":
                prompt_template = f"{prompt_template.rstrip()}\n{EVIDENCE_CONSTRAINT_APPEND_PROMPT}"
            input_msg = History(role="user", content=prompt_template).to_msg_template(False)
            chat_prompt = ChatPromptTemplate.from_messages(
                [i.to_msg_template() for i in history] + [input_msg])

            if len(source_documents) == 0:  # 没有找到相关文档
                source_documents.append(f"<span style='color:red'>未找到相关文档,该回答为大模型自身能力解答！</span>")

            if len(docs) == 0 and enforce_evidence:
                if stream:
                    ret = OpenAIChatOutput(
                        id=f"chat{uuid.uuid4()}",
                        object="chat.completion.chunk",
                        content="",
                        role="assistant",
                        model=model,
                        docs=source_documents,
                        knowledge_matches=knowledge_matches,
                        retrieval_trace=retrieval_trace if return_retrieval_trace else None,
                        reflection_trace=reflection_trace_payload if return_reflection_trace else None,
                        evidence_catalog=evidence_catalog,
                        graph_context=graph_context or None,
                        graph_trace=graph_trace or None,
                    )
                    yield ret.model_dump_json()
                    if enable_reflection_rag and return_reflection_trace and reflection_trace_payload:
                        yield _serialize_reflection_event("reflection_trace", reflection_trace_payload)
                    ret = OpenAIChatOutput(
                        id=f"chat{uuid.uuid4()}",
                        object="chat.completion.chunk",
                        content=EVIDENCE_REFUSAL_MESSAGE,
                        role="assistant",
                        model=model,
                    )
                    yield ret.model_dump_json()
                    if return_evidence_mapping:
                        ret = OpenAIChatOutput(
                            id=f"chat{uuid.uuid4()}",
                            object="chat.completion.chunk",
                            content="",
                            role="assistant",
                            model=model,
                            evidence_mapping=[],
                        )
                        yield ret.model_dump_json()
                else:
                    ret = OpenAIChatOutput(
                        id=f"chat{uuid.uuid4()}",
                        object="chat.completion",
                        content=EVIDENCE_REFUSAL_MESSAGE,
                        role="assistant",
                        model=model,
                        docs=source_documents,
                        retrieval_trace=retrieval_trace if return_retrieval_trace else None,
                        reflection_trace=reflection_trace_payload if return_reflection_trace else None,
                        evidence_catalog=evidence_catalog,
                        graph_context=graph_context or None,
                        graph_trace=graph_trace or None,
                        evidence_mapping=[] if return_evidence_mapping else None,
                    )
                    yield ret.model_dump_json()
                return

            chain = chat_prompt | llm

            # Begin a task that runs in the background.
            llm_begin = time.perf_counter()
            task = asyncio.create_task(wrap_done(
                chain.ainvoke({"context": context, "question": query}),
                callback.done),
            )

            if stream:
                # yield documents first
                ret = OpenAIChatOutput(
                    id=f"chat{uuid.uuid4()}",
                    object="chat.completion.chunk",
                    content="",
                    role="assistant",
                    model=model,
                    docs=source_documents,
                    knowledge_matches=knowledge_matches,
                    retrieval_trace=retrieval_trace if return_retrieval_trace else None,
                    reflection_trace=reflection_trace_payload if return_reflection_trace else None,
                    evidence_catalog=evidence_catalog if enforce_evidence else None,
                    graph_context=graph_context or None,
                    graph_trace=graph_trace or None,
                )
                yield ret.model_dump_json()
                if enable_reflection_rag and return_reflection_trace and reflection_trace_payload:
                    yield _serialize_reflection_event("reflection_trace", reflection_trace_payload)

                answer_text = ""
                first_token_sec = None
                async for token in callback.aiter():
                    if first_token_sec is None:
                        first_token_sec = round(time.perf_counter() - llm_begin, 4)
                    answer_text += token or ""
                    ret = OpenAIChatOutput(
                        id=f"chat{uuid.uuid4()}",
                        object="chat.completion.chunk",
                        content=token,
                        role="assistant",
                        model=model,
                    )
                    yield ret.model_dump_json()
                await task
                retrieval_trace["stages"]["llm_total_sec"] = round(time.perf_counter() - llm_begin, 4)
                retrieval_trace["stages"]["llm_first_token_sec"] = first_token_sec
                evidence_mapping = _extract_evidence_mapping(answer_text) if enforce_evidence else None
                if return_evidence_mapping and enforce_evidence:
                    ret = OpenAIChatOutput(
                        id=f"chat{uuid.uuid4()}",
                        object="chat.completion.chunk",
                        content="",
                        role="assistant",
                        model=model,
                        evidence_mapping=evidence_mapping,
                    )
                    yield ret.model_dump_json()
            else:
                answer = ""
                first_token_sec = None
                async for token in callback.aiter():
                    if first_token_sec is None:
                        first_token_sec = round(time.perf_counter() - llm_begin, 4)
                    answer += token
                await task
                retrieval_trace["stages"]["llm_total_sec"] = round(time.perf_counter() - llm_begin, 4)
                retrieval_trace["stages"]["llm_first_token_sec"] = first_token_sec
                evidence_mapping = (
                    _extract_evidence_mapping(answer)
                    if (return_evidence_mapping and enforce_evidence)
                    else None
                )
                if enforce_evidence:
                    rendered_answer = ""
                    if not rendered_answer:
                        rendered_answer = _sanitize_evidence_answer(answer)
                    answer = rendered_answer or EVIDENCE_REFUSAL_MESSAGE
                ret = OpenAIChatOutput(
                    id=f"chat{uuid.uuid4()}",
                    object="chat.completion",
                    content=answer,
                    role="assistant",
                    model=model,
                    docs=source_documents,
                    knowledge_matches=knowledge_matches,
                    retrieval_trace=retrieval_trace if return_retrieval_trace else None,
                    evidence_catalog=evidence_catalog if enforce_evidence else None,
                    graph_context=graph_context or None,
                    graph_trace=graph_trace or None,
                    evidence_mapping=evidence_mapping,
                )
                yield ret.model_dump_json()
        except asyncio.exceptions.CancelledError:
            logger.warning("streaming progress has been interrupted by user.")
            return
        except Exception as e:
            logger.error(f"error in knowledge chat: {e}")
            yield {"data": json.dumps({"error": str(e)})}
            return

    if stream:
        return EventSourceResponse(knowledge_base_chat_iterator())
    else:
        return await knowledge_base_chat_iterator().__anext__()
