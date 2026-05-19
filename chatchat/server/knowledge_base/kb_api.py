import urllib

from fastapi import Body

from chatchat.settings import Settings
from chatchat.server.db.repository.knowledge_base_repository import list_kbs_from_db
from chatchat.server.knowledge_base.kb_service.base import KBServiceFactory
from chatchat.server.knowledge_base.qa_kb import KB_TYPE_GENERIC, KB_TYPE_QA
from chatchat.server.knowledge_base.utils import validate_kb_name
from chatchat.server.utils import BaseResponse, ListResponse, get_default_embedding
from chatchat.utils import build_logger


logger = build_logger()


def list_kbs():
    return ListResponse(data=list_kbs_from_db())


def create_kb(
    knowledge_base_name: str = Body(..., examples=["samples"]),
    vector_store_type: str = Body(Settings.kb_settings.DEFAULT_VS_TYPE),
    kb_info: str = Body("", description="knowledge base description"),
    embed_model: str = Body(get_default_embedding()),
    kb_type: str = Body(KB_TYPE_GENERIC, description="knowledge base type"),
) -> BaseResponse:
    if not validate_kb_name(knowledge_base_name):
        return BaseResponse(code=403, msg="Don't attack me")
    if knowledge_base_name is None or knowledge_base_name.strip() == "":
        return BaseResponse(code=404, msg="knowledge base name can not be empty")
    if kb_type not in {KB_TYPE_GENERIC, KB_TYPE_QA}:
        return BaseResponse(code=422, msg=f"unsupported knowledge base type: {kb_type}")

    kb = KBServiceFactory.get_service_by_name(knowledge_base_name)
    if kb is not None:
        return BaseResponse(code=404, msg=f"knowledge base already exists: {knowledge_base_name}")

    kb = KBServiceFactory.get_service(
        knowledge_base_name,
        vector_store_type,
        embed_model,
        kb_info=kb_info,
        kb_type=kb_type,
    )
    try:
        kb.create_kb(kb_type=kb_type)
    except Exception as e:
        msg = f"failed to create knowledge base: {e}"
        logger.error(f"{e.__class__.__name__}: {msg}")
        return BaseResponse(code=500, msg=msg)
    return BaseResponse(code=200, msg=f"knowledge base created: {knowledge_base_name}")


def delete_kb(
    knowledge_base_name: str = Body(..., examples=["samples"]),
) -> BaseResponse:
    if not validate_kb_name(knowledge_base_name):
        return BaseResponse(code=403, msg="Don't attack me")
    knowledge_base_name = urllib.parse.unquote(knowledge_base_name)

    kb = KBServiceFactory.get_service_by_name(knowledge_base_name)
    if kb is None:
        return BaseResponse(code=404, msg=f"knowledge base not found: {knowledge_base_name}")

    try:
        status = kb.clear_vs()
        status = kb.drop_kb()
        if status:
            return BaseResponse(code=200, msg=f"knowledge base deleted: {knowledge_base_name}")
    except Exception as e:
        msg = f"unexpected error when deleting knowledge base: {e}"
        logger.error(f"{e.__class__.__name__}: {msg}")
        return BaseResponse(code=500, msg=msg)

    return BaseResponse(code=500, msg=f"failed to delete knowledge base: {knowledge_base_name}")
