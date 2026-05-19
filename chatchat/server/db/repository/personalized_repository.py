from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import or_

from chatchat.server.db.models.conversation_model import ConversationModel
from chatchat.server.db.models.message_model import MessageModel
from chatchat.server.db.models.personalized_models import (
    MemoryModel,
    PlanModel,
    ProfileModel,
    SubPlanModel,
    WorkLogModel,
)
from chatchat.server.db.session import with_session


PERSONALIZED_CHAT_TYPE = "personalized_rag"
MEMORY_EXTRACTION_CATEGORIES = {"fact", "preference", "plan", "conclusion"}


def _to_datetime(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except Exception:
            return None
    return None


def normalize_memory_category(value: Optional[str]) -> str:
    normalized = (value or "").strip().lower()
    if normalized == "context":
        normalized = "plan"
    if normalized not in MEMORY_EXTRACTION_CATEGORIES:
        return "fact"
    return normalized


@with_session
def ensure_personalized_conversation(
    session,
    conversation_id: str,
    name: str = "",
) -> str:
    conv = session.query(ConversationModel).filter_by(id=conversation_id).first()
    if conv:
        return conv.id
    conv = ConversationModel(
        id=conversation_id,
        chat_type=PERSONALIZED_CHAT_TYPE,
        name=name,
    )
    session.add(conv)
    session.commit()
    return conv.id


@with_session
def get_profile(session) -> Dict:
    row = session.query(ProfileModel).filter_by(id=1).first()
    if not row:
        return {}
    return {
        "id": row.id,
        "identity": row.identity,
        "major": row.major,
        "research_interest": row.research_interest,
        "language_preference": row.language_preference,
        "answer_style": row.answer_style,
        "coding_preference": row.coding_preference,
        "point_preference": row.point_preference,
        "long_term_goal": row.long_term_goal,
        "extra_info": row.extra_info,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@with_session
def upsert_profile(session, payload: Dict) -> Dict:
    row = session.query(ProfileModel).filter_by(id=1).first()
    if not row:
        row = ProfileModel(id=1)
        session.add(row)
    for key in [
        "identity",
        "major",
        "research_interest",
        "language_preference",
        "answer_style",
        "coding_preference",
        "point_preference",
        "long_term_goal",
        "extra_info",
    ]:
        if key in payload and payload[key] is not None:
            setattr(row, key, payload[key])
    session.add(row)
    session.commit()
    return get_profile()


@with_session
def list_memories(
    session,
    keyword: str = "",
    confirmed: Optional[bool] = None,
    enabled: Optional[bool] = None,
    category: str = "",
) -> List[Dict]:
    q = session.query(MemoryModel)
    if keyword:
        q = q.filter(MemoryModel.content.ilike(f"%{keyword}%"))
    if confirmed is not None:
        q = q.filter_by(confirmed=confirmed)
    if enabled is not None:
        q = q.filter_by(enabled=enabled)
    if category:
        q = q.filter_by(category=category)
    rows = (
        q.order_by(
            MemoryModel.pinned.desc(),
            MemoryModel.importance.desc(),
            MemoryModel.updated_at.desc(),
        )
        .all()
    )
    return [
        {
            "id": x.id,
            "content": x.content,
            "category": x.category,
            "source_type": x.source_type,
            "source_ref": x.source_ref,
            "importance": x.importance,
            "confirmed": x.confirmed,
            "enabled": x.enabled,
            "pinned": x.pinned,
            "use_count": x.use_count,
            "created_at": x.created_at.isoformat() if x.created_at else None,
            "updated_at": x.updated_at.isoformat() if x.updated_at else None,
        }
        for x in rows
    ]


@with_session
def create_memory(session, payload: Dict) -> Dict:
    row = MemoryModel(
        content=payload.get("content", ""),
        category=payload.get("category", "fact"),
        source_type=payload.get("source_type", "manual"),
        source_ref=payload.get("source_ref", ""),
        importance=payload.get("importance", 1),
        confirmed=payload.get("confirmed", False),
        enabled=payload.get("enabled", True),
        pinned=payload.get("pinned", False),
        use_count=payload.get("use_count", 0),
    )
    session.add(row)
    session.commit()
    return {
        "id": row.id,
    }


@with_session
def update_memory(session, memory_id: str, payload: Dict) -> bool:
    row = session.query(MemoryModel).filter_by(id=memory_id).first()
    if not row:
        return False
    for key in [
        "content",
        "category",
        "source_type",
        "source_ref",
        "importance",
        "confirmed",
        "enabled",
        "pinned",
        "use_count",
    ]:
        if key in payload and payload[key] is not None:
            setattr(row, key, payload[key])
    session.add(row)
    session.commit()
    return True


@with_session
def delete_memory(session, memory_id: str) -> bool:
    row = session.query(MemoryModel).filter_by(id=memory_id).first()
    if not row:
        return False
    session.delete(row)
    session.commit()
    return True


@with_session
def confirm_memory(session, memory_id: str) -> bool:
    row = session.query(MemoryModel).filter_by(id=memory_id).first()
    if not row:
        return False
    row.confirmed = True
    session.add(row)
    session.commit()
    return True


@with_session
def toggle_memory(session, memory_id: str, enabled: bool) -> bool:
    row = session.query(MemoryModel).filter_by(id=memory_id).first()
    if not row:
        return False
    row.enabled = enabled
    session.add(row)
    session.commit()
    return True


@with_session
def add_memory_use_count(session, memory_ids: List[str]):
    if not memory_ids:
        return
    rows = session.query(MemoryModel).filter(MemoryModel.id.in_(memory_ids)).all()
    for row in rows:
        row.use_count = (row.use_count or 0) + 1
        session.add(row)
    session.commit()


@with_session
def get_personalization_context(
    session,
    query: str,
    memory_limit: int = 5,
    plan_limit: int = 3,
    log_limit: int = 5,
) -> Tuple[str, Dict]:
    profile_row = session.query(ProfileModel).filter_by(id=1).first()
    profile = {}
    if profile_row:
        profile = {
            "id": profile_row.id,
            "identity": profile_row.identity,
            "major": profile_row.major,
            "research_interest": profile_row.research_interest,
            "language_preference": profile_row.language_preference,
            "answer_style": profile_row.answer_style,
            "coding_preference": profile_row.coding_preference,
            "point_preference": profile_row.point_preference,
            "long_term_goal": profile_row.long_term_goal,
            "extra_info": profile_row.extra_info,
            "created_at": profile_row.created_at.isoformat() if profile_row.created_at else None,
            "updated_at": profile_row.updated_at.isoformat() if profile_row.updated_at else None,
        }
    refs: Dict = {
        "profile": {},
        "memories": [],
        "plans": [],
        "work_logs": [],
    }

    context_parts: List[str] = []

    if profile:
        refs["profile"] = profile
        profile_text = []
        for key, label in [
            ("identity", "Identity"),
            ("major", "Major"),
            ("research_interest", "Research Interest"),
            ("language_preference", "Language"),
            ("answer_style", "Answer Style"),
            ("long_term_goal", "Long Term Goal"),
            ("extra_info", "Extra Info"),
        ]:
            val = profile.get(key)
            if val:
                profile_text.append(f"{label}: {val}")
        if profile.get("coding_preference") is not None:
            profile_text.append(f"Prefer Code: {bool(profile.get('coding_preference'))}")
        if profile.get("point_preference") is not None:
            profile_text.append(f"Prefer Bullet Points: {bool(profile.get('point_preference'))}")
        if profile_text:
            context_parts.append("User Profile:\n" + "\n".join(profile_text))

    q = session.query(MemoryModel).filter_by(enabled=True, confirmed=True)
    if query:
        words = [w for w in query.strip().split(" ") if w][:3]
        if words:
            like_filters = [MemoryModel.content.ilike(f"%{w}%") for w in words]
            q = q.filter(or_(*like_filters))
    memories = (
        q.order_by(
            MemoryModel.pinned.desc(),
            MemoryModel.importance.desc(),
            MemoryModel.updated_at.desc(),
        )
        .limit(memory_limit)
        .all()
    )
    if memories:
        refs["memories"] = [
            {"id": m.id, "content": m.content, "category": m.category} for m in memories
        ]
        memory_lines = [f"- ({m.category}) {m.content}" for m in memories]
        context_parts.append("User Memories:\n" + "\n".join(memory_lines))

    plans = (
        session.query(PlanModel)
        .filter(PlanModel.status.in_(["todo", "doing", "blocked"]))
        .order_by(PlanModel.priority.asc(), PlanModel.due_date.asc())
        .limit(plan_limit)
        .all()
    )
    if plans:
        refs["plans"] = [
            {
                "id": p.id,
                "title": p.title,
                "status": p.status,
                "priority": p.priority,
                "due_date": p.due_date.isoformat() if p.due_date else None,
            }
            for p in plans
        ]
        plan_lines = [
            f"- {p.title} (status={p.status}, priority={p.priority}, due={p.due_date})"
            for p in plans
        ]
        context_parts.append("Active Plans:\n" + "\n".join(plan_lines))

    logs = session.query(WorkLogModel).order_by(WorkLogModel.created_at.desc()).limit(log_limit).all()
    if logs:
        refs["work_logs"] = [
            {
                "id": l.id,
                "plan_id": l.plan_id,
                "content": l.content,
                "progress": l.progress,
                "problem": l.problem,
                "next_step": l.next_step,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ]
        log_lines = [
            f"- [{l.plan_id}] progress={l.progress or ''}; problem={l.problem or ''}; next={l.next_step or ''}"
            for l in logs
        ]
        context_parts.append("Recent Work Logs:\n" + "\n".join(log_lines))

    return "\n\n".join(context_parts).strip(), refs


@with_session
def create_memory_candidate_from_round(
    session,
    query: str,
    answer: str,
    conversation_id: str,
    message_id: str,
) -> Optional[str]:
    text = (query or "").strip()
    if not text:
        return None

    triggers = ["记住", "记一下", "以后", "偏好", "我希望", "我的研究方向", "我的目标"]
    if not any(t in text for t in triggers):
        return None

    content = text[:300]
    exists = (
        session.query(MemoryModel)
        .filter(MemoryModel.content == content, MemoryModel.source_ref == message_id)
        .first()
    )
    if exists:
        return None

    category = "preference" if any(k in text for k in ["偏好", "喜欢", "希望"]) else "fact"
    row = MemoryModel(
        content=content,
        category=category,
        source_type="chat_round",
        source_ref=message_id,
        importance=2,
        confirmed=False,
        enabled=True,
        pinned=False,
    )
    session.add(row)
    session.commit()
    return row.id


@with_session
def list_personalized_conversations(session) -> List[Dict]:
    rows = (
        session.query(ConversationModel)
        .filter(ConversationModel.chat_type == PERSONALIZED_CHAT_TYPE)
        .order_by(ConversationModel.create_time.desc())
        .all()
    )
    result = []
    for row in rows:
        msg_count = (
            session.query(MessageModel)
            .filter(
                MessageModel.conversation_id == row.id,
                MessageModel.chat_type == PERSONALIZED_CHAT_TYPE,
            )
            .count()
        )
        result.append(
            {
                "id": row.id,
                "name": row.name,
                "chat_type": row.chat_type,
                "create_time": row.create_time.isoformat() if row.create_time else None,
                "message_count": msg_count,
            }
        )
    return result


@with_session
def list_personalized_messages(session, conversation_id: str) -> List[Dict]:
    rows = (
        session.query(MessageModel)
        .filter(
            MessageModel.conversation_id == conversation_id,
            MessageModel.chat_type == PERSONALIZED_CHAT_TYPE,
        )
        .order_by(MessageModel.create_time.asc())
        .all()
    )
    return [
        {
            "id": x.id,
            "query": x.query,
            "response": x.response,
            "meta_data": x.meta_data or {},
            "feedback_score": x.feedback_score,
            "feedback_reason": x.feedback_reason,
            "create_time": x.create_time.isoformat() if x.create_time else None,
        }
        for x in rows
    ]


@with_session
def delete_personalized_conversation(session, conversation_id: str) -> bool:
    session.query(MessageModel).filter(
        MessageModel.conversation_id == conversation_id,
        MessageModel.chat_type == PERSONALIZED_CHAT_TYPE,
    ).delete(synchronize_session=False)
    session.query(ConversationModel).filter(
        ConversationModel.id == conversation_id,
        ConversationModel.chat_type == PERSONALIZED_CHAT_TYPE,
    ).delete(synchronize_session=False)
    session.commit()
    return True


@with_session
def extract_memory_from_message(
    session,
    message_id: str,
    category: str = "fact",
) -> Optional[str]:
    row = session.query(MessageModel).filter_by(id=message_id).first()
    if not row:
        return None
    content = f"Q: {row.query}\nA: {row.response or ''}".strip()[:500]
    memory = MemoryModel(
        content=content,
        category=category,
        source_type="history_message",
        source_ref=message_id,
        importance=2,
        confirmed=True,
        enabled=True,
        pinned=False,
    )
    session.add(memory)
    meta = row.meta_data or {}
    meta["is_memory_extracted"] = True
    row.meta_data = meta
    session.add(row)
    session.commit()
    return memory.id


@with_session
def get_memory_extraction_context(session, message_id: str) -> Optional[Dict[str, Any]]:
    row = session.query(MessageModel).filter_by(id=message_id).first()
    if not row:
        return None

    meta = row.meta_data or {}
    return {
        "message_id": row.id,
        "conversation_id": row.conversation_id,
        "chat_type": row.chat_type,
        "query": row.query or "",
        "answer": row.response or "",
        "knowledge_matches": meta.get("knowledge_matches") or [],
        "personalization_refs": meta.get("personalization_refs") or {},
        "kb_name": meta.get("kb_name") or "",
        "meta_data": meta,
        "create_time": row.create_time.isoformat() if row.create_time else None,
    }


@with_session
def list_plans(session, status: str = "") -> List[Dict]:
    q = session.query(PlanModel)
    if status:
        q = q.filter_by(status=status)
    rows = q.order_by(PlanModel.created_at.desc()).all()
    return [
        {
            "id": x.id,
            "title": x.title,
            "project": x.project,
            "description": x.description,
            "priority": x.priority,
            "status": x.status,
            "start_time": x.start_time.isoformat() if x.start_time else None,
            "due_date": x.due_date.isoformat() if x.due_date else None,
            "created_at": x.created_at.isoformat() if x.created_at else None,
            "updated_at": x.updated_at.isoformat() if x.updated_at else None,
        }
        for x in rows
    ]


@with_session
def create_plan(session, payload: Dict) -> Dict:
    row = PlanModel(
        title=payload.get("title", ""),
        project=payload.get("project", ""),
        description=payload.get("description", ""),
        priority=payload.get("priority", "medium"),
        status=payload.get("status", "todo"),
        start_time=_to_datetime(payload.get("start_time")),
        due_date=_to_datetime(payload.get("due_date")),
    )
    session.add(row)
    session.commit()
    return {"id": row.id}


@with_session
def update_plan(session, plan_id: str, payload: Dict) -> bool:
    row = session.query(PlanModel).filter_by(id=plan_id).first()
    if not row:
        return False
    for key in ["title", "project", "description", "priority", "status"]:
        if key in payload and payload[key] is not None:
            setattr(row, key, payload[key])
    if "start_time" in payload:
        row.start_time = _to_datetime(payload.get("start_time"))
    if "due_date" in payload:
        row.due_date = _to_datetime(payload.get("due_date"))
    session.add(row)
    session.commit()
    return True


@with_session
def delete_plan(session, plan_id: str) -> bool:
    session.query(SubPlanModel).filter(SubPlanModel.plan_id == plan_id).delete(synchronize_session=False)
    session.query(WorkLogModel).filter(WorkLogModel.plan_id == plan_id).delete(synchronize_session=False)
    session.query(PlanModel).filter(PlanModel.id == plan_id).delete(synchronize_session=False)
    session.commit()
    return True


@with_session
def list_sub_plans(session, plan_id: str) -> List[Dict]:
    rows = (
        session.query(SubPlanModel)
        .filter_by(plan_id=plan_id)
        .order_by(SubPlanModel.created_at.asc())
        .all()
    )
    return [
        {
            "id": x.id,
            "plan_id": x.plan_id,
            "title": x.title,
            "status": x.status,
            "note": x.note,
            "created_at": x.created_at.isoformat() if x.created_at else None,
            "updated_at": x.updated_at.isoformat() if x.updated_at else None,
        }
        for x in rows
    ]


@with_session
def create_sub_plan(session, payload: Dict) -> Dict:
    row = SubPlanModel(
        plan_id=payload.get("plan_id", ""),
        title=payload.get("title", ""),
        status=payload.get("status", "todo"),
        note=payload.get("note", ""),
    )
    session.add(row)
    session.commit()
    return {"id": row.id}


@with_session
def update_sub_plan(session, sub_plan_id: str, payload: Dict) -> bool:
    row = session.query(SubPlanModel).filter_by(id=sub_plan_id).first()
    if not row:
        return False
    for key in ["title", "status", "note"]:
        if key in payload and payload[key] is not None:
            setattr(row, key, payload[key])
    session.add(row)
    session.commit()
    return True


@with_session
def delete_sub_plan(session, sub_plan_id: str) -> bool:
    session.query(SubPlanModel).filter(SubPlanModel.id == sub_plan_id).delete(synchronize_session=False)
    session.commit()
    return True


@with_session
def list_work_logs(session, plan_id: str = "") -> List[Dict]:
    q = session.query(WorkLogModel)
    if plan_id:
        q = q.filter_by(plan_id=plan_id)
    rows = q.order_by(WorkLogModel.created_at.desc()).all()
    return [
        {
            "id": x.id,
            "plan_id": x.plan_id,
            "content": x.content,
            "progress": x.progress,
            "problem": x.problem,
            "next_step": x.next_step,
            "created_at": x.created_at.isoformat() if x.created_at else None,
        }
        for x in rows
    ]


@with_session
def create_work_log(session, payload: Dict) -> Dict:
    row = WorkLogModel(
        plan_id=payload.get("plan_id", ""),
        content=payload.get("content", ""),
        progress=payload.get("progress", ""),
        problem=payload.get("problem", ""),
        next_step=payload.get("next_step", ""),
    )
    session.add(row)
    session.commit()
    return {"id": row.id}


@with_session
def update_work_log(session, work_log_id: str, payload: Dict) -> bool:
    row = session.query(WorkLogModel).filter_by(id=work_log_id).first()
    if not row:
        return False
    for key in ["content", "progress", "problem", "next_step"]:
        if key in payload and payload[key] is not None:
            setattr(row, key, payload[key])
    session.add(row)
    session.commit()
    return True


@with_session
def delete_work_log(session, work_log_id: str) -> bool:
    row = session.query(WorkLogModel).filter_by(id=work_log_id).first()
    if not row:
        return False
    session.delete(row)
    session.commit()
    return True
