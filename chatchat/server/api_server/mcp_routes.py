from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from chatchat.server.api_server.api_schemas import (
    MCPConnectionCreate,
    MCPConnectionListResponse,
    MCPConnectionResponse,
    MCPConnectionSearchRequest,
    MCPConnectionStatusResponse,
    MCPConnectionTestResponse,
    MCPConnectionUpdate,
    MCPProfileCreate,
    MCPProfileResponse,
    MCPProfileStatusResponse,
)
from chatchat.server.db.repository.mcp_connection_repository import (
    add_mcp_connection,
    create_mcp_profile,
    delete_mcp_connection,
    delete_mcp_profile,
    disable_mcp_connection,
    enable_mcp_connection,
    get_all_mcp_connections,
    get_enabled_mcp_connections,
    get_mcp_connection_by_id,
    get_mcp_connections_by_server_name,
    get_mcp_profile,
    reset_mcp_profile,
    search_mcp_connections,
    update_mcp_connection,
    update_mcp_profile,
)
from chatchat.utils import build_logger
from langchain_chatchat.agent_toolkits.mcp_kit.client import MultiServerMCPClient


logger = build_logger()
mcp_router = APIRouter(prefix="/api/v1/mcp_connections", tags=["MCP Connections"])


def _to_response(connection: dict) -> MCPConnectionResponse:
    return MCPConnectionResponse(
        id=connection["id"],
        server_name=connection["server_name"],
        args=connection["args"],
        env=connection["env"],
        cwd=connection["cwd"],
        transport=connection["transport"],
        timeout=connection["timeout"],
        enabled=connection["enabled"],
        description=connection["description"],
        config=connection["config"],
        create_time=connection["create_time"],
        update_time=connection["update_time"],
    )


def _to_list_response(connections: list[dict]) -> MCPConnectionListResponse:
    return MCPConnectionListResponse(
        connections=[_to_response(connection) for connection in connections],
        total=len(connections),
    )


def _build_test_connection(connection_data: MCPConnectionCreate) -> dict:
    config = connection_data.config or {}
    profile = get_mcp_profile() or {}
    profile_env = profile.get("env_vars") or {}

    if connection_data.transport == "stdio":
        command = config.get("command") or (connection_data.args[0] if connection_data.args else "")
        if not command:
            raise ValueError("stdio 连接需要 command 或 args[0]")

        args = connection_data.args
        if not config.get("command") and args:
            args = args[1:]

        env = {}
        env.update(profile_env if isinstance(profile_env, dict) else {})
        env.update(connection_data.env or {})

        return {
            connection_data.server_name: {
                "transport": "stdio",
                "command": command,
                "args": args,
                "env": env,
            }
        }

    url = config.get("url")
    if not url:
        raise ValueError("sse 连接需要 config.url")

    return {
        connection_data.server_name: {
            "transport": "sse",
            "url": url,
            "headers": config.get("headers") or {},
            "timeout": connection_data.timeout,
        }
    }


def _default_profile_response() -> MCPProfileResponse:
    return MCPProfileResponse(
        timeout=30,
        working_dir="/tmp",
        env_vars={
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "PYTHONPATH": "/app",
            "HOME": "/tmp",
        },
        update_time=datetime.now().isoformat(),
    )


@mcp_router.get("/profile", response_model=MCPProfileResponse, summary="获取 MCP 通用配置")
async def get_mcp_profile_endpoint():
    logger.info("获取 MCP 通用配置")
    try:
        profile = get_mcp_profile()
        if not profile:
            return _default_profile_response()

        return MCPProfileResponse(
            timeout=profile["timeout"],
            working_dir=profile["working_dir"],
            env_vars=profile["env_vars"],
            update_time=profile["update_time"],
        )
    except Exception as e:
        logger.error(f"获取 MCP 通用配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_router.post("/profile", response_model=MCPProfileResponse, summary="创建/更新 MCP 通用配置")
async def create_or_update_mcp_profile(profile_data: MCPProfileCreate):
    logger.info("创建/更新 MCP 通用配置")
    try:
        create_mcp_profile(
            timeout=profile_data.timeout,
            working_dir=profile_data.working_dir,
            env_vars=profile_data.env_vars,
        )
        profile = get_mcp_profile()
        if not profile:
            return _default_profile_response()
        return MCPProfileResponse(
            timeout=profile["timeout"],
            working_dir=profile["working_dir"],
            env_vars=profile["env_vars"],
            update_time=profile["update_time"],
        )
    except Exception as e:
        logger.error(f"创建/更新 MCP 通用配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_router.put("/profile", response_model=MCPProfileResponse, summary="更新 MCP 通用配置")
async def update_mcp_profile_endpoint(profile_data: MCPProfileCreate):
    logger.info("更新 MCP 通用配置")
    try:
        update_mcp_profile(
            timeout=profile_data.timeout,
            working_dir=profile_data.working_dir,
            env_vars=profile_data.env_vars,
        )
        profile = get_mcp_profile()
        if not profile:
            return _default_profile_response()
        return MCPProfileResponse(
            timeout=profile["timeout"],
            working_dir=profile["working_dir"],
            env_vars=profile["env_vars"],
            update_time=profile["update_time"],
        )
    except Exception as e:
        logger.error(f"更新 MCP 通用配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_router.post("/profile/reset", response_model=MCPProfileStatusResponse, summary="重置 MCP 通用配置")
async def reset_mcp_profile_endpoint():
    logger.info("重置 MCP 通用配置")
    try:
        success = reset_mcp_profile()
        return MCPProfileStatusResponse(
            success=success,
            message="MCP 通用配置已重置为默认值" if success else "重置 MCP 通用配置失败",
        )
    except Exception as e:
        logger.error(f"重置 MCP 通用配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_router.delete("/profile", response_model=MCPProfileStatusResponse, summary="删除 MCP 通用配置")
async def delete_mcp_profile_endpoint():
    logger.info("删除 MCP 通用配置")
    try:
        success = delete_mcp_profile()
        return MCPProfileStatusResponse(
            success=success,
            message="MCP 通用配置已删除" if success else "删除 MCP 通用配置失败",
        )
    except Exception as e:
        logger.error(f"删除 MCP 通用配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_router.post("/", response_model=MCPConnectionResponse, summary="创建 MCP 连接")
async def create_mcp_connection(connection_data: MCPConnectionCreate):
    logger.info(f"创建 MCP 连接: {connection_data.server_name}")
    try:
        existing = get_mcp_connections_by_server_name(server_name=connection_data.server_name)
        if existing:
            raise HTTPException(status_code=400, detail=f"服务名 '{connection_data.server_name}' 已存在")

        connection_id = add_mcp_connection(
            server_name=connection_data.server_name,
            args=connection_data.args,
            env=connection_data.env,
            cwd=connection_data.cwd,
            transport=connection_data.transport,
            timeout=connection_data.timeout,
            enabled=connection_data.enabled,
            description=connection_data.description,
            config=connection_data.config,
        )
        connection = get_mcp_connection_by_id(connection_id)
        return _to_response(connection)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建 MCP 连接失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_router.get("/", response_model=MCPConnectionListResponse, summary="获取 MCP 连接列表")
async def list_mcp_connections(enabled_only: bool = Query(False, description="仅返回启用连接")):
    logger.info(f"获取 MCP 连接列表, enabled_only={enabled_only}")
    try:
        connections = get_enabled_mcp_connections() if enabled_only else get_all_mcp_connections()
        return _to_list_response(connections)
    except Exception as e:
        logger.error(f"获取 MCP 连接列表失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_router.post("/test", response_model=MCPConnectionTestResponse, summary="测试 MCP 连接")
async def test_mcp_connection(connection_data: MCPConnectionCreate):
    logger.info(f"测试 MCP 连接: {connection_data.server_name}")
    try:
        test_connections = _build_test_connection(connection_data)
        async with MultiServerMCPClient(test_connections) as client:
            tools = await client.get_tools_from_server(connection_data.server_name)
            tool_names = [tool.name for tool in tools]

        return MCPConnectionTestResponse(
            success=True,
            message=f"测试成功，发现 {len(tool_names)} 个工具" if tool_names else "连接成功，但未发现工具",
            server_name=connection_data.server_name,
            tool_names=tool_names,
            tool_count=len(tool_names),
        )
    except Exception as e:
        logger.error(f"MCP 连接测试失败: {connection_data.server_name}, error={str(e)}")
        return MCPConnectionTestResponse(
            success=False,
            message=str(e),
            server_name=connection_data.server_name,
            tool_names=[],
            tool_count=0,
        )


@mcp_router.get("/{connection_id}", response_model=MCPConnectionResponse, summary="获取 MCP 连接详情")
async def get_mcp_connection(connection_id: str):
    logger.info(f"获取 MCP 连接详情: {connection_id}")
    try:
        connection = get_mcp_connection_by_id(connection_id)
        if not connection:
            raise HTTPException(status_code=404, detail=f"连接 ID '{connection_id}' 不存在")
        return _to_response(connection)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取 MCP 连接详情失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_router.put("/{connection_id}", response_model=MCPConnectionStatusResponse, summary="更新 MCP 连接")
async def update_mcp_connection_by_id(connection_id: str, update_data: MCPConnectionUpdate):
    logger.info(f"更新 MCP 连接: {connection_id}")
    try:
        existing = get_mcp_connection_by_id(connection_id)
        if not existing:
            return MCPConnectionStatusResponse(
                connection_id=connection_id,
                success=False,
                message=f"连接 ID '{connection_id}' 不存在",
            )

        current_server_name = existing["server_name"]
        if update_data.server_name and update_data.server_name != current_server_name:
            same_name_connections = get_mcp_connections_by_server_name(server_name=update_data.server_name)
            conflict = next(
                (
                    connection
                    for connection in same_name_connections
                    if str(connection.get("id")) != connection_id
                ),
                None,
            )
            if conflict:
                return MCPConnectionStatusResponse(
                    connection_id=connection_id,
                    success=False,
                    message=f"服务名 '{update_data.server_name}' 已存在",
                )

        updated_id = update_mcp_connection(
            connection_id=connection_id,
            server_name=update_data.server_name,
            args=update_data.args,
            env=update_data.env,
            cwd=update_data.cwd,
            transport=update_data.transport,
            timeout=update_data.timeout,
            enabled=update_data.enabled,
            description=update_data.description,
            config=update_data.config,
        )

        if not updated_id:
            return MCPConnectionStatusResponse(
                connection_id=connection_id,
                success=False,
                message="更新 MCP 连接失败",
            )

        connection = get_mcp_connection_by_id(connection_id)
        return MCPConnectionStatusResponse(
            connection_id=connection["id"],
            success=True,
            message="成功更新",
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新 MCP 连接失败: {str(e)}")
        return MCPConnectionStatusResponse(
            connection_id=connection_id,
            success=False,
            message=f"更新 MCP 连接失败: {str(e)}",
        )


@mcp_router.delete("/{connection_id}", response_model=MCPConnectionStatusResponse, summary="删除 MCP 连接")
async def delete_mcp_connection_by_id(connection_id: str):
    logger.info(f"删除 MCP 连接: {connection_id}")
    try:
        connection = get_mcp_connection_by_id(connection_id)
        if not connection:
            raise HTTPException(status_code=404, detail=f"连接 ID '{connection_id}' 不存在")

        success = delete_mcp_connection(connection_id)
        return MCPConnectionStatusResponse(
            success=success,
            message="连接删除成功" if success else "连接删除失败",
            connection_id=connection_id,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除 MCP 连接失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_router.post("/{connection_id}/enable", response_model=MCPConnectionStatusResponse, summary="启用 MCP 连接")
async def enable_mcp_connection_endpoint(connection_id: str):
    logger.info(f"启用 MCP 连接: {connection_id}")
    try:
        connection = get_mcp_connection_by_id(connection_id)
        if not connection:
            raise HTTPException(status_code=404, detail=f"连接 ID '{connection_id}' 不存在")

        success = enable_mcp_connection(connection_id)
        return MCPConnectionStatusResponse(
            success=success,
            message="连接启用成功" if success else "连接启用失败",
            connection_id=connection_id,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启用 MCP 连接失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_router.post("/{connection_id}/disable", response_model=MCPConnectionStatusResponse, summary="禁用 MCP 连接")
async def disable_mcp_connection_endpoint(connection_id: str):
    logger.info(f"禁用 MCP 连接: {connection_id}")
    try:
        connection = get_mcp_connection_by_id(connection_id)
        if not connection:
            raise HTTPException(status_code=404, detail=f"连接 ID '{connection_id}' 不存在")

        success = disable_mcp_connection(connection_id)
        return MCPConnectionStatusResponse(
            success=success,
            message="连接禁用成功" if success else "连接禁用失败",
            connection_id=connection_id,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"禁用 MCP 连接失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_router.post("/search", response_model=MCPConnectionListResponse, summary="搜索 MCP 连接")
async def search_mcp_connections_endpoint(search_request: MCPConnectionSearchRequest):
    logger.info(
        "搜索 MCP 连接: keyword=%s, transport=%s, enabled=%s, limit=%s",
        search_request.keyword,
        search_request.transport,
        search_request.enabled,
        search_request.limit,
    )
    try:
        connections = search_mcp_connections(
            keyword=search_request.keyword,
            transport=search_request.transport,
            enabled=search_request.enabled,
            limit=search_request.limit,
        )
        return _to_list_response(connections)
    except Exception as e:
        logger.error(f"搜索 MCP 连接失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_router.get("/server/{server_name}", response_model=MCPConnectionListResponse, summary="按服务名获取连接")
async def get_connections_by_server_name(server_name: str):
    logger.info(f"按服务名获取 MCP 连接: {server_name}")
    try:
        connections = get_mcp_connections_by_server_name(server_name)
        return _to_list_response(connections)
    except Exception as e:
        logger.error(f"按服务名获取 MCP 连接失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_router.get("/enabled/list", response_model=MCPConnectionListResponse, summary="获取已启用 MCP 连接")
async def list_enabled_mcp_connections():
    logger.info("获取已启用的 MCP 连接")
    try:
        connections = get_enabled_mcp_connections()
        return _to_list_response(connections)
    except Exception as e:
        logger.error(f"获取已启用的 MCP 连接失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
