from typing import Literal

from fastapi import APIRouter, Body

from chatchat.server.types.server.response.base import BaseResponse
from chatchat.settings import Settings
from chatchat.server.utils import (
    get_config_models,
    get_config_platforms,
    get_prompt_template,
    get_server_configs,
)
from chatchat.server.knowledge_base.kb_service.base import SupportedVSType

server_router = APIRouter(prefix="/server", tags=["Server State"])

available_template_types = list(Settings.prompt_settings.model_fields.keys())


server_router.post(
    "/configs",
    summary="获取服务端原始配置信息",
)(get_server_configs)


@server_router.get("/model_options", summary="获取模型配置选项")
def get_server_model_options():
    platforms = list(get_config_platforms().keys())
    data = []

    for platform_name in platforms:
        models = list(
            get_config_models(model_type="llm", platform_name=platform_name).keys()
        )
        models += list(
            get_config_models(
                model_type="image2text", platform_name=platform_name
            ).keys()
        )

        seen = set()
        unique_models = []
        for model in models:
            if model in seen:
                continue
            seen.add(model)
            unique_models.append(model)

        data.append(
            {
                "platform_name": platform_name,
                "models": unique_models,
            }
        )

    return {
        "object": "list",
        "data": data,
    }


@server_router.get("/kb_options", summary="获取知识库创建选项")
def get_server_kb_options():
    embed_models = list(get_config_models(model_type="embed").keys())
    if not embed_models:
        embed_models = [""]

    vector_store_types = [
        value.lower()
        for key, value in SupportedVSType.__dict__.items()
        if not key.startswith("_") and isinstance(value, str)
    ]
    seen = set()
    vector_store_types = [item for item in vector_store_types if not (item in seen or seen.add(item))]

    return {
        "object": "list",
        "data": {
            "vector_store_types": vector_store_types,
            "embed_models": embed_models,
        },
    }


@server_router.post(
    "/get_prompt_template",
    summary="获取服务区配置的 prompt 模板",
    response_model=BaseResponse,
)
def get_server_prompt_template(
    type: str = Body(
        "llm_model", description="模板类型，可选值见 available_template_types"
    ),
    name: str = Body("default", description="模板名称"),
):
    prompt_template = get_prompt_template(type=type, name=name)
    if prompt_template is None:
        return BaseResponse.error("Prompt template not found")
    return BaseResponse.success(prompt_template)
