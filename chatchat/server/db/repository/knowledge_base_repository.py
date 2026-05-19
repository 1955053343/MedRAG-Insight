from chatchat.server.db.models.knowledge_base_model import (
    KnowledgeBaseModel,
    KnowledgeBaseSchema,
)
from chatchat.server.db.session import with_session


@with_session
def add_kb_to_db(
    session,
    kb_name,
    kb_info,
    vs_type,
    embed_model,
    kb_type: str = None,
):
    kb = (
        session.query(KnowledgeBaseModel)
        .filter(KnowledgeBaseModel.kb_name.ilike(kb_name))
        .first()
    )
    if not kb:
        kb = KnowledgeBaseModel(
            kb_name=kb_name,
            kb_info=kb_info,
            vs_type=vs_type,
            embed_model=embed_model,
            kb_type=kb_type or "generic_file",
        )
        session.add(kb)
    else:
        kb.kb_info = kb_info
        kb.vs_type = vs_type
        kb.embed_model = embed_model
        if kb_type:
            kb.kb_type = kb_type
        else:
            kb.kb_type = kb.kb_type or "generic_file"
    return True


@with_session
def list_kbs_from_db(session, min_file_count: int = -1):
    kbs = (
        session.query(KnowledgeBaseModel)
        .filter(KnowledgeBaseModel.file_count > min_file_count)
        .all()
    )
    return [KnowledgeBaseSchema.model_validate(kb) for kb in kbs]


@with_session
def kb_exists(session, kb_name):
    kb = (
        session.query(KnowledgeBaseModel)
        .filter(KnowledgeBaseModel.kb_name.ilike(kb_name))
        .first()
    )
    return True if kb else False


@with_session
def load_kb_from_db(session, kb_name):
    kb = (
        session.query(KnowledgeBaseModel)
        .filter(KnowledgeBaseModel.kb_name.ilike(kb_name))
        .first()
    )
    if kb:
        return kb.kb_name, kb.vs_type, kb.embed_model, (kb.kb_type or "generic_file")
    return None, None, None, None


@with_session
def delete_kb_from_db(session, kb_name):
    kb = (
        session.query(KnowledgeBaseModel)
        .filter(KnowledgeBaseModel.kb_name.ilike(kb_name))
        .first()
    )
    if kb:
        session.delete(kb)
    return True


@with_session
def get_kb_detail(session, kb_name: str) -> dict:
    kb: KnowledgeBaseModel = (
        session.query(KnowledgeBaseModel)
        .filter(KnowledgeBaseModel.kb_name.ilike(kb_name))
        .first()
    )
    if not kb:
        return {}
    return {
        "kb_name": kb.kb_name,
        "kb_info": kb.kb_info,
        "vs_type": kb.vs_type,
        "embed_model": kb.embed_model,
        "kb_type": kb.kb_type or "generic_file",
        "file_count": kb.file_count,
        "create_time": kb.create_time,
    }
