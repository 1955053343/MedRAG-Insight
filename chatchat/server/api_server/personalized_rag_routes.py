from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, HTTPException, Query, Request

from chatchat.server.api_server.api_schemas import OpenAIChatInput
from chatchat.server.db.base import Base, engine
from chatchat.server.db.models.personalized_models import (
    MemoryModel,
    PlanModel,
    ProfileModel,
    SubPlanModel,
    WorkLogModel,
)
from chatchat.server.db.repository import (
    confirm_memory,
    create_memory,
    create_plan,
    create_sub_plan,
    create_work_log,
    delete_memory,
    delete_personalized_conversation,
    delete_plan,
    delete_sub_plan,
    extract_memory_from_message,
    get_memory_extraction_context,
    list_memories,
    list_personalized_conversations,
    list_personalized_messages,
    list_plans,
    list_sub_plans,
    list_work_logs,
    toggle_memory,
    update_memory,
    update_plan,
    update_sub_plan,
    update_work_log,
    upsert_profile,
    get_profile,
    delete_work_log,
    normalize_memory_category,
    PERSONALIZED_CHAT_TYPE,
)
from chatchat.server.personalized_rag import personalized_kb_chat
from chatchat.server.pydantic_v2 import BaseModel, Field
from chatchat.server.utils import BaseResponse, get_ChatOpenAI, get_default_llm
from chatchat.settings import Settings
from chatchat.utils import build_logger
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_chatchat.utils.try_parse_json_object import try_parse_json_object


logger = build_logger()
personalized_rag_router = APIRouter(prefix="/api/v1/personalized_rag", tags=["Personalized RAG"])


def _ensure_personalized_tables():
    Base.metadata.create_all(
        bind=engine,
        tables=[
            ProfileModel.__table__,
            MemoryModel.__table__,
            PlanModel.__table__,
            SubPlanModel.__table__,
            WorkLogModel.__table__,
        ],
    )


_ensure_personalized_tables()


class ProfileUpsertRequest(BaseModel):
    identity: str = ""
    major: str = ""
    research_interest: str = ""
    language_preference: str = "zh"
    answer_style: str = "structured"
    coding_preference: bool = True
    point_preference: bool = True
    long_term_goal: str = ""
    extra_info: str = ""


class MemoryRequest(BaseModel):
    content: str = Field(..., min_length=1)
    category: str = "fact"
    source_type: str = "manual"
    source_ref: str = ""
    importance: int = 1
    confirmed: bool = False
    enabled: bool = True
    pinned: bool = False
    use_count: int = 0


class MemoryUpdateRequest(BaseModel):
    content: Optional[str] = None
    category: Optional[str] = None
    source_type: Optional[str] = None
    source_ref: Optional[str] = None
    importance: Optional[int] = None
    confirmed: Optional[bool] = None
    enabled: Optional[bool] = None
    pinned: Optional[bool] = None
    use_count: Optional[int] = None


class PlanRequest(BaseModel):
    title: str = Field(..., min_length=1)
    project: str = ""
    description: str = ""
    priority: str = "medium"
    status: str = "todo"
    start_time: Optional[str] = None
    due_date: Optional[str] = None


class PlanUpdateRequest(BaseModel):
    title: Optional[str] = None
    project: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    start_time: Optional[str] = None
    due_date: Optional[str] = None


class SubPlanRequest(BaseModel):
    title: str = Field(..., min_length=1)
    status: str = "todo"
    note: str = ""


class SubPlanUpdateRequest(BaseModel):
    title: Optional[str] = None
    status: Optional[str] = None
    note: Optional[str] = None


class WorkLogRequest(BaseModel):
    plan_id: str = Field(..., min_length=1)
    content: str = ""
    progress: str = ""
    problem: str = ""
    next_step: str = ""


class WorkLogUpdateRequest(BaseModel):
    content: Optional[str] = None
    progress: Optional[str] = None
    problem: Optional[str] = None
    next_step: Optional[str] = None


class ExtractMemoryWithLLMRequest(BaseModel):
    conversation_id: Optional[str] = ""
    query: Optional[str] = ""
    answer: Optional[str] = ""
    knowledge_matches: List[Dict[str, Any]] = Field(default_factory=list)
    personalization_refs: Dict[str, Any] = Field(default_factory=dict)
    kb_name: Optional[str] = ""


class ExtractedMemoryDraft(BaseModel):
    content: str
    category: str = "fact"
    importance: int = 2
    reason: Optional[str] = None
    source_summary: Optional[str] = None
    source_type: str = "llm_extracted"
    source_ref: str = ""
    enabled: bool = True
    pinned: bool = False
    confirmed: bool = False


MEMORY_EXTRACTION_SYSTEM_PROMPT = """
你是一个“个性化记忆提炼器”，负责从一轮个性化 RAG 问答中提炼真正值得长期保留的用户相关信息。

你的目标不是总结知识库内容，而是识别“未来回答这个用户时仍然有价值的信息”。

只允许提炼以下四类记忆：
1. fact：长期事实，例如身份、研究方向、长期目标、稳定背景
2. preference：偏好设定，例如回答风格、展示偏好、是否偏好代码/分点
3. plan：任务上下文，例如近期正在推进的任务、阶段重点、当前安排
4. conclusion：阶段结论，例如已经形成的重要判断、方案取舍、阶段性共识

严格要求：
- 只提炼 1 到 3 条记忆；如果没有值得沉淀的内容，返回空数组
- 严禁直接摘抄纯知识库事实，除非回答明确体现了用户自己的偏好、长期背景、任务状态或阶段结论
- 每条记忆都必须简洁、清晰、可长期复用，避免把一次性的细枝末节写成记忆
- 不要输出解释性正文，只输出 JSON

输出格式必须是：
{
  "items": [
    {
      "content": "记忆内容",
      "category": "fact|preference|plan|conclusion",
      "importance": 1-5,
      "reason": "为什么值得沉淀"
    }
  ]
}
"""


def _format_knowledge_matches(knowledge_matches: List[Dict[str, Any]]) -> str:
    if not knowledge_matches:
        return "无"

    lines: List[str] = []
    for index, item in enumerate(knowledge_matches[:5], start=1):
        file_name = item.get("file_name") or item.get("fileName") or f"片段 {index}"
        relative_path = item.get("relative_path") or item.get("relativePath") or ""
        excerpt = str(item.get("excerpt") or "").strip()
        score = item.get("score")
        lines.append(
            f"{index}. 文件: {file_name}; 路径: {relative_path or '无'}; 相关度: {score if score is not None else '未知'}; 命中片段: {excerpt or '无'}"
        )
    return "\n".join(lines)


def _format_personalization_refs(personalization_refs: Dict[str, Any]) -> str:
    if not personalization_refs:
        return "无"

    parts: List[str] = []
    profile = personalization_refs.get("profile") or {}
    if profile:
        parts.append(
            "画像: "
            + "; ".join(
                filter(
                    None,
                    [
                        f"身份={profile.get('identity')}" if profile.get("identity") else "",
                        f"专业={profile.get('major')}" if profile.get("major") else "",
                        f"研究方向={profile.get('research_interest')}" if profile.get("research_interest") else "",
                        f"长期目标={profile.get('long_term_goal')}" if profile.get("long_term_goal") else "",
                        f"回答风格={profile.get('answer_style')}" if profile.get("answer_style") else "",
                    ],
                )
            )
        )

    memories = personalization_refs.get("memories") or []
    if memories:
        parts.append(
            "命中记忆: "
            + " | ".join(
                f"[{normalize_memory_category(item.get('category'))}] {item.get('content', '')}".strip()
                for item in memories[:5]
            )
        )

    plans = personalization_refs.get("plans") or []
    if plans:
        parts.append(
            "命中计划: "
            + " | ".join(
                f"{item.get('title', '')} (status={item.get('status', '')}, priority={item.get('priority', '')})".strip()
                for item in plans[:5]
            )
        )

    work_logs = personalization_refs.get("work_logs") or personalization_refs.get("workLogs") or []
    if work_logs:
        parts.append(
            "命中日志: "
            + " | ".join(
                filter(
                    None,
                    [
                        f"{item.get('progress') or item.get('content') or ''}; next={item.get('next_step') or ''}".strip()
                        for item in work_logs[:5]
                    ],
                )
            )
        )

    return "\n".join(parts) if parts else "无"


def _coerce_message_content(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(
            item.get("text", "") if isinstance(item, dict) else str(item)
            for item in value
        ).strip()
    return str(value or "")


async def _extract_memory_drafts_with_llm(
    *,
    query: str,
    answer: str,
    knowledge_matches: List[Dict[str, Any]],
    personalization_refs: Dict[str, Any],
    kb_name: str,
    message_id: str,
) -> List[Dict[str, Any]]:
    llm = get_ChatOpenAI(
        model_name=get_default_llm(),
        temperature=0.2,
        max_tokens=min(Settings.model_settings.MAX_TOKENS or 1024, 1200),
    )

    human_prompt = f"""
请基于以下一轮个性化 RAG 问答内容，提炼 1-3 条适合长期沉淀的候选记忆。

知识库名称：{kb_name or '未指定'}

用户提问：
{query}

系统回答：
{answer}

知识库命中结果：
{_format_knowledge_matches(knowledge_matches)}

已使用的个性化信息：
{_format_personalization_refs(personalization_refs)}
"""

    response = await llm.ainvoke(
        [
            SystemMessage(content=MEMORY_EXTRACTION_SYSTEM_PROMPT.strip()),
            HumanMessage(content=human_prompt.strip()),
        ]
    )
    _, parsed = try_parse_json_object(_coerce_message_content(response.content))
    raw_items = parsed.get("items") if isinstance(parsed, dict) else []
    if not isinstance(raw_items, list):
        raw_items = []

    items: List[Dict[str, Any]] = []
    for raw in raw_items[:3]:
        if not isinstance(raw, dict):
            continue
        content = str(raw.get("content") or "").strip()
        if not content:
            continue
        try:
            importance = int(raw.get("importance", 2))
        except Exception:
            importance = 2
        importance = max(1, min(5, importance))
        items.append(
            {
                "content": content[:300],
                "category": normalize_memory_category(raw.get("category")),
                "importance": importance,
                "reason": str(raw.get("reason") or raw.get("source_summary") or "").strip() or None,
                "source_summary": str(raw.get("source_summary") or raw.get("reason") or "").strip() or None,
                "source_type": "llm_extracted",
                "source_ref": message_id,
                "enabled": True,
                "pinned": False,
                "confirmed": False,
            }
        )
    return items


@personalized_rag_router.post("/chat/completions", summary="个性化RAG对话（OpenAI兼容）")
async def personalized_chat_completions(
    body: OpenAIChatInput,
    request: Request,
):
    if body.max_tokens in [None, 0]:
        body.max_tokens = Settings.model_settings.MAX_TOKENS

    extra = body.model_extra or {}
    ret = await personalized_kb_chat(
        query=body.messages[-1]["content"],
        mode=extra.get("mode", "local_kb"),
        kb_name=extra.get("kb_name", ""),
        conversation_id=extra.get("conversation_id", ""),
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
        graph_context_max_chars=extra.get("graph_context_max_chars", 1800),
        answers_per_question=extra.get("answers_per_question", 3),
        enable_rerank=extra.get("enable_rerank", False),
        rerank_top_n=extra.get("rerank_top_n"),
        reranker_model=extra.get("reranker_model", "BAAI/bge-reranker-large"),
        reranker_max_length=extra.get("reranker_max_length", 1024),
        rerank_doc_max_chars=extra.get("rerank_doc_max_chars"),
        return_retrieval_trace=extra.get("return_retrieval_trace", False),
        enable_personalization=extra.get("enable_personalization", True),
        auto_memory_candidate=extra.get("auto_memory_candidate", True),
        request=request,
    )
    return ret


@personalized_rag_router.get("/profile", response_model=BaseResponse)
async def get_profile_endpoint():
    return BaseResponse(data=get_profile())


@personalized_rag_router.put("/profile", response_model=BaseResponse)
async def update_profile_endpoint(body: ProfileUpsertRequest):
    data = upsert_profile(body.model_dump())
    return BaseResponse(msg="profile updated", data=data)


@personalized_rag_router.get("/memories", response_model=BaseResponse)
async def list_memories_endpoint(
    keyword: str = Query("", description="search keyword"),
    confirmed: Optional[bool] = Query(None),
    enabled: Optional[bool] = Query(None),
    category: str = Query(""),
):
    data = list_memories(
        keyword=keyword,
        confirmed=confirmed,
        enabled=enabled,
        category=category,
    )
    return BaseResponse(data=data)


@personalized_rag_router.post("/memories", response_model=BaseResponse)
async def create_memory_endpoint(body: MemoryRequest):
    data = create_memory(body.model_dump())
    return BaseResponse(msg="memory created", data=data)


@personalized_rag_router.put("/memories/{memory_id}", response_model=BaseResponse)
async def update_memory_endpoint(memory_id: str, body: MemoryUpdateRequest):
    ok = update_memory(memory_id, body.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail=f"memory not found: {memory_id}")
    return BaseResponse(msg="memory updated", data={"id": memory_id})


@personalized_rag_router.delete("/memories/{memory_id}", response_model=BaseResponse)
async def delete_memory_endpoint(memory_id: str):
    ok = delete_memory(memory_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"memory not found: {memory_id}")
    return BaseResponse(msg="memory deleted", data={"id": memory_id})


@personalized_rag_router.post("/memories/{memory_id}/confirm", response_model=BaseResponse)
async def confirm_memory_endpoint(memory_id: str):
    ok = confirm_memory(memory_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"memory not found: {memory_id}")
    return BaseResponse(msg="memory confirmed", data={"id": memory_id})


@personalized_rag_router.post("/memories/{memory_id}/toggle", response_model=BaseResponse)
async def toggle_memory_endpoint(
    memory_id: str,
    enabled: bool = Body(..., embed=True),
):
    ok = toggle_memory(memory_id, enabled)
    if not ok:
        raise HTTPException(status_code=404, detail=f"memory not found: {memory_id}")
    return BaseResponse(msg="memory toggled", data={"id": memory_id, "enabled": enabled})


@personalized_rag_router.get("/conversations", response_model=BaseResponse)
async def list_conversations_endpoint():
    return BaseResponse(data=list_personalized_conversations())


@personalized_rag_router.get("/conversations/{conversation_id}/messages", response_model=BaseResponse)
async def list_messages_endpoint(conversation_id: str):
    return BaseResponse(data=list_personalized_messages(conversation_id))


@personalized_rag_router.delete("/conversations/{conversation_id}", response_model=BaseResponse)
async def delete_conversation_endpoint(conversation_id: str):
    delete_personalized_conversation(conversation_id)
    return BaseResponse(msg="conversation deleted", data={"id": conversation_id})


@personalized_rag_router.post("/messages/{message_id}/extract_memory", response_model=BaseResponse)
async def extract_memory_endpoint(
    message_id: str,
    category: str = Body("fact", embed=True),
):
    memory_id = extract_memory_from_message(message_id, category)
    if not memory_id:
        raise HTTPException(status_code=404, detail=f"message not found: {message_id}")
    return BaseResponse(msg="memory extracted", data={"id": memory_id})


@personalized_rag_router.post("/messages/{message_id}/extract_memory_with_llm", response_model=BaseResponse)
async def extract_memory_with_llm_endpoint(message_id: str, body: ExtractMemoryWithLLMRequest):
    context = get_memory_extraction_context(message_id)
    if not context:
        raise HTTPException(status_code=404, detail=f"message not found: {message_id}")
    if context.get("chat_type") != PERSONALIZED_CHAT_TYPE:
        raise HTTPException(status_code=400, detail="message is not from personalized rag chat")

    query = (context.get("query") or body.query or "").strip()
    answer = (context.get("answer") or body.answer or "").strip()
    if not answer:
        raise HTTPException(status_code=400, detail="message answer is empty")

    knowledge_matches = context.get("knowledge_matches") or body.knowledge_matches or []
    personalization_refs = context.get("personalization_refs") or body.personalization_refs or {}
    conversation_id = context.get("conversation_id") or body.conversation_id or ""
    kb_name = context.get("kb_name") or body.kb_name or ""

    try:
        items = await _extract_memory_drafts_with_llm(
            query=query,
            answer=answer,
            knowledge_matches=knowledge_matches if isinstance(knowledge_matches, list) else [],
            personalization_refs=personalization_refs if isinstance(personalization_refs, dict) else {},
            kb_name=kb_name,
            message_id=message_id,
        )
    except Exception as exc:
        logger.exception("extract_memory_with_llm failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return BaseResponse(
        msg="memory drafts generated" if items else "no durable memory extracted",
        data={
            "message_id": message_id,
            "conversation_id": conversation_id,
            "items": [ExtractedMemoryDraft(**item).model_dump() for item in items],
        },
    )


@personalized_rag_router.get("/plans", response_model=BaseResponse)
async def list_plans_endpoint(status: str = Query("")):
    return BaseResponse(data=list_plans(status=status))


@personalized_rag_router.post("/plans", response_model=BaseResponse)
async def create_plan_endpoint(body: PlanRequest):
    return BaseResponse(msg="plan created", data=create_plan(body.model_dump()))


@personalized_rag_router.put("/plans/{plan_id}", response_model=BaseResponse)
async def update_plan_endpoint(plan_id: str, body: PlanUpdateRequest):
    ok = update_plan(plan_id, body.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail=f"plan not found: {plan_id}")
    return BaseResponse(msg="plan updated", data={"id": plan_id})


@personalized_rag_router.delete("/plans/{plan_id}", response_model=BaseResponse)
async def delete_plan_endpoint(plan_id: str):
    delete_plan(plan_id)
    return BaseResponse(msg="plan deleted", data={"id": plan_id})


@personalized_rag_router.get("/plans/{plan_id}/sub_plans", response_model=BaseResponse)
async def list_sub_plans_endpoint(plan_id: str):
    return BaseResponse(data=list_sub_plans(plan_id))


@personalized_rag_router.post("/plans/{plan_id}/sub_plans", response_model=BaseResponse)
async def create_sub_plan_endpoint(plan_id: str, body: SubPlanRequest):
    payload = body.model_dump()
    payload["plan_id"] = plan_id
    return BaseResponse(msg="sub plan created", data=create_sub_plan(payload))


@personalized_rag_router.put("/sub_plans/{sub_plan_id}", response_model=BaseResponse)
async def update_sub_plan_endpoint(sub_plan_id: str, body: SubPlanUpdateRequest):
    ok = update_sub_plan(sub_plan_id, body.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail=f"sub plan not found: {sub_plan_id}")
    return BaseResponse(msg="sub plan updated", data={"id": sub_plan_id})


@personalized_rag_router.delete("/sub_plans/{sub_plan_id}", response_model=BaseResponse)
async def delete_sub_plan_endpoint(sub_plan_id: str):
    delete_sub_plan(sub_plan_id)
    return BaseResponse(msg="sub plan deleted", data={"id": sub_plan_id})


@personalized_rag_router.get("/work_logs", response_model=BaseResponse)
async def list_work_logs_endpoint(plan_id: str = Query("")):
    return BaseResponse(data=list_work_logs(plan_id=plan_id))


@personalized_rag_router.post("/work_logs", response_model=BaseResponse)
async def create_work_log_endpoint(body: WorkLogRequest):
    return BaseResponse(msg="work log created", data=create_work_log(body.model_dump()))


@personalized_rag_router.put("/work_logs/{work_log_id}", response_model=BaseResponse)
async def update_work_log_endpoint(work_log_id: str, body: WorkLogUpdateRequest):
    ok = update_work_log(work_log_id, body.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail=f"work log not found: {work_log_id}")
    return BaseResponse(msg="work log updated", data={"id": work_log_id})


@personalized_rag_router.delete("/work_logs/{work_log_id}", response_model=BaseResponse)
async def delete_work_log_endpoint(work_log_id: str):
    ok = delete_work_log(work_log_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"work log not found: {work_log_id}")
    return BaseResponse(msg="work log deleted", data={"id": work_log_id})
