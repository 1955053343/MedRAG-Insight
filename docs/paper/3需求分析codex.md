下面这份材料按“**第三章 系统需求分析**”来整理，只保留和当前项目**真实存在的功能、页面、接口、数据对象与业务流程**有关的信息，方便你后续写需求分析，而不是系统实现。

**一、系统建设目标材料**

`1. 系统总体定位`
- 系统定位不是单一聊天页面，而是一个面向医疗问答场景的 **RAG 应用系统**，核心目标是围绕本地知识库构建“可检索、可解释、可扩展”的问答能力。
- 后端以 FastAPI 服务方式提供问答、知识库管理、图谱构建、MCP 管理和个性化数据管理接口。
- 前端以 Vue 页面形式提供三类对话能力和两个管理页面。

`2. 三类对话模块分别解决什么问题`
- `RAG 对话`：解决“面向本地知识库的医疗问答”问题，是系统主线。支持本地知识库检索、QA 分离知识库、BM25、混合检索、图谱增强、重排序、自反思检索优化、检索过程展示。
- `多功能对话`：解决“通用 AI 工作台和 Agent 工具调用”问题。支持普通聊天、Agent 模式、工具注入、MCP 工具接入、工具调用过程展示。
- `个性化 RAG 对话`：解决“长期科研助手”问题。支持用户画像、长期记忆、计划、工作日志等个性化信息参与回答，并提供候选记忆机制。

`3. 两个管理页面分别服务于哪个对话模块`
- `知识库管理`：服务于 RAG 对话，是本地知识库、QA 分离知识库、向量库重建、图谱构建与预览的基础支撑页面。
- `MCP 管理`：服务于多功能对话，负责维护可注入 Agent 的外部 MCP 工具连接。

`4. 为什么 RAG 对话是主线，多功能对话和个性化 RAG 是辅助展示功能`
- RAG 对话对应的后端链路最长、二次开发最多，涉及 `qa_kb.py`、`retrieval_engine.py`、`graph_retriever.py`、`graph_builder.py`、`reflection_orchestrator.py` 等核心模块。
- 知识库管理页面也完全围绕 RAG 主线服务，说明系统建设重点是“知识驱动问答”。
- 多功能对话更偏通用能力集成，核心依赖现有 `/v1/chat/completions` 与 Agent 工具调用链，工程上更像扩展展示。
- 个性化 RAG 是面向长期科研助手场景的扩展，在主 RAG 基础上增加画像、记忆、计划等长期信息管理能力，更适合在论文中作为场景拓展与应用深化展示。

`5. 相较于普通 RAG 问答系统增加了哪些能力`
- 支持 `QA 分离知识库`，不是只支持普通文档型知识库。
- 支持 `dense + BM25 + hybrid + hybrid_graph` 多种检索方式。
- 支持 `reranker` 精排。
- 支持 `医疗知识图谱` 与 `Neo4j` 图数据库。
- 支持 `医学 NER` 与基于 `CMeIE` 的关系抽取驱动图谱构建。
- 支持 `GraphRAG`。
- 支持 `自反思多轮检索优化`。
- 支持 `流式检索状态展示`、`自反思过程面板` 和 `检索优化路径可视化`。
- 支持 `多功能对话 + MCP 工具扩展`。
- 支持 `个性化画像/记忆/计划/工作日志` 参与回答。

**二、功能需求总表**

| 编号 | 功能需求 | 优先级 | 涉及页面/模块 | 需求说明 |
|---|---|---:|---|---|
| FR-01 | RAG 对话 | 高 | [RagChatPage.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\pages\rag\RagChatPage.vue)、[rag-chat.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\stores\chat\rag-chat.ts)、[kb_chat.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\chat\kb_chat.py) | 面向本地知识库进行检索增强问答，是系统主线功能 |
| FR-02 | 知识库管理 | 高 | [KnowledgeBasePage.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\pages\knowledge-base\KnowledgeBasePage.vue)、[kb_doc_api.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\knowledge_base\kb_doc_api.py) | 支持知识库创建、文件上传、向量库重建、图谱构建与预览 |
| FR-03 | 多功能对话 | 中 | [MultiChatPage.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\pages\chat\MultiChatPage.vue)、[multi-chat.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\stores\chat\multi-chat.ts)、[chat.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\chat\chat.py) | 支持普通聊天、Agent 模式、工具调用和过程展示 |
| FR-04 | MCP 管理 | 中 | [McpManagementPage.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\pages\mcp\McpManagementPage.vue)、[mcp_routes.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\api_server\mcp_routes.py) | 管理 MCP 连接器，为 Agent 工具调用提供外部扩展 |
| FR-05 | 个性化 RAG 对话 | 中 | [PersonalizedRagPage.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\pages\personalized-rag\PersonalizedRagPage.vue)、[personalized_kb_chat.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\personalized_rag\personalized_kb_chat.py) | 在问答中引入用户画像、记忆、计划、工作日志等长期信息 |
| FR-06 | 会话管理与过程可视化 | 中 | 三类对话页、公用 `ChatPageLayout`、[MessageItem.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\components\chat\MessageItem.vue) | 支持按会话组织消息，并展示检索状态、工具过程和自反思过程 |
| FR-07 | 图谱构建与图谱预览 | 中 | 知识库管理页、[graph_builder.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\knowledge_base\graph_builder.py)、[medical_graph.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\knowledge_base\medical_graph.py) | 面向医疗知识库构建图数据库，并支持预览三元组与图可视化 |

说明：
- 我额外加了 `FR-07 图谱构建与图谱预览`，因为它在你的项目里已经形成了相对独立的管理能力，单独列出来更有利于第三章结构清晰。

**三、各功能需求的详细说明与活动图素材**

**1. RAG 对话功能需求**

`功能定位`
- 面向本地知识库进行检索增强问答，是系统主线。

`用户可以完成哪些操作`
- 选择知识库类型与知识来源模式。
- 设置 top_k、score_threshold、answers_per_question、图谱上下文策略、自反思参数。
- 发起问答并查看流式答案。
- 查看知识匹配结果、证据映射、自反思过程与可视化路径。

`依赖的页面、接口或模块`
- 页面：[RagChatPage.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\pages\rag\RagChatPage.vue)
- 设置面板：[RagSettingsPanel.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\components\settings\RagSettingsPanel.vue)
- 前端状态：[rag-chat.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\stores\chat\rag-chat.ts)
- 前端接口：[knowledge-base.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\api\knowledge-base.ts)
- 流式解析：[multi-chat.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\adapters\stream\multi-chat.ts)
- 后端路由：[kb_routes.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\api_server\kb_routes.py)
- 后端主流程：[kb_chat.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\chat\kb_chat.py)
- 检索模块：[kb_doc_api.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\knowledge_base\kb_doc_api.py)、[qa_kb.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\knowledge_base\qa_kb.py)、[retrieval_engine.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\knowledge_base\retrieval_engine.py)
- 图谱增强：[graph_retriever.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\knowledge_base\graph_retriever.py)
- 自反思模块：[reflection_orchestrator.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\knowledge_base\reflection_orchestrator.py)

`正常业务流程`
- 用户进入 RAG 对话页。
- 选择知识来源模式和知识库。
- 设置检索参数。
- 输入问题并发送。
- 系统执行单轮或多轮检索。
- 系统组织证据上下文并调用 LLM 生成答案。
- 前端流式展示回答、证据和过程信息。

`异常或降级流程`
- 如果知识库无命中文档，则系统仍可能返回基于模型通用能力的回答，或在证据模式下拒答。
- 如果图谱不可用，则从 `hybrid_graph` 降级到 `hybrid`。
- 如果自反思评价器或改写器异常，则退回当前已有检索结果生成答案。
- 如果 QA 分离知识库索引不完整，可能无法正常扩答；这一点需要人工关注知识库是否按标准构建。

`活动图节点建议`
- 开始 -> 进入 RAG 对话页面 -> 选择知识来源与知识库 -> 设置检索参数 -> 输入问题 -> 发送问答请求 -> 判断是否启用自反思检索 -> 执行单轮检索或多轮检索优化 -> 组织最终证据上下文 -> 调用大模型生成答案 -> 流式展示回答与过程信息 -> 结束

`活动图文字描述建议`
- 用户在 RAG 对话页面中输入问题后，系统根据当前知识库配置执行检索；若启用自反思优化，则系统会对当前检索结果进行评价并决定是否改写问题、切换检索策略或再次检索，最终基于最佳一轮证据生成答案。

**2. 知识库管理功能需求**

`功能定位`
- 为 RAG 对话提供知识源管理能力，是主线问答的基础支撑。

`用户可以完成哪些操作`
- 新建知识库。
- 选择知识库类型：通用文件或 QA 分离。
- 上传通用文档，或分别上传 `question.csv`、`answer.csv`。
- 重建向量库。
- 设置图谱构建参数并执行构图。
- 预览图谱统计、实体、关系、三元组和图可视化。
- 删除知识库文件或删除整个知识库。

`依赖的页面、接口或模块`
- 页面：[KnowledgeBasePage.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\pages\knowledge-base\KnowledgeBasePage.vue)
- 前端接口：[knowledge-base-admin.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\api\knowledge-base-admin.ts)
- 后端接口入口：[kb_doc_api.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\knowledge_base\kb_doc_api.py)
- QA 构建：[qa_kb.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\knowledge_base\qa_kb.py)
- 图谱构建：[graph_builder.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\knowledge_base\graph_builder.py)
- 医疗图谱抽取：[medical_graph.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\knowledge_base\medical_graph.py)

`正常业务流程`
- 用户进入知识库管理页。
- 新建或选择一个知识库。
- 上传文件。
- 触发向量库重建。
- 按需设置图谱参数并构建图数据库。
- 查看文件列表、图谱预览结果与构建状态。

`异常或降级流程`
- 上传文件格式不符合要求时，上传失败。
- QA 分离知识库若缺少问题文件或答案文件，重建或问答链路可能不完整。
- Neo4j 不可用时，图谱构建与预览失败，但不影响纯向量型 RAG。
- 图谱参数错误时，构图失败，前端显示错误信息。

`活动图节点建议`
- 开始 -> 进入知识库管理页面 -> 选择新建或已有知识库 -> 上传文件 -> 判断知识库类型 -> 重建向量库 -> 判断是否需要构建图谱 -> 设置图谱参数 -> 执行图谱构建 -> 预览图谱结果 -> 结束

`活动图文字描述建议`
- 用户在知识库管理页面中完成知识库创建、文件上传与向量库重建；若启用图谱构建，则系统进一步将文本知识转化为图数据库，并提供图谱预览能力。

**3. 多功能对话功能需求**

`功能定位`
- 提供通用 AI 工作台能力，重点展示 Agent 与工具调用扩展。

`用户可以完成哪些操作`
- 进行普通聊天。
- 切换 Agent 模式。
- 选择可用工具。
- 上传图片或文件进行辅助输入。
- 查看工具调用开始、执行与结束过程。

`依赖的页面、接口或模块`
- 页面：[MultiChatPage.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\pages\chat\MultiChatPage.vue)
- 设置面板：[ToolSettingsPanel.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\components\settings\ToolSettingsPanel.vue)
- 前端状态：[multi-chat.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\stores\chat\multi-chat.ts)
- 前端接口：[openai.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\api\openai.ts)、[tools.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\api\tools.ts)
- 后端普通聊天路由：[openai_routes.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\api_server\openai_routes.py)
- 后端 Agent 路由：[chat_routes.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\api_server\chat_routes.py)
- Agent 主实现：[chat.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\chat\chat.py)、[all_tools_agent.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatchat\agents\all_tools_agent.py)

`正常业务流程`
- 用户进入多功能对话页。
- 选择普通聊天或 Agent 模式。
- 若为 Agent 模式，则选择工具。
- 输入消息并发送。
- 系统调用普通模型接口或 Agent 接口。
- 若涉及工具调用，则返回工具调用过程。
- 前端展示回答和工具过程。

`异常或降级流程`
- Agent 模式下如果未选择工具，可能只能进行普通模型回答。
- 图片输入与 Agent 模式同时开启时，当前前端逻辑有限制；可视为功能边界。
- 工具调用失败时，前端仍能显示工具失败过程，而不是直接崩溃。

`活动图节点建议`
- 开始 -> 进入多功能对话页面 -> 选择普通聊天或 Agent 模式 -> 判断是否启用工具 -> 输入消息并发送 -> 调用普通聊天接口或 Agent 接口 -> 判断是否触发工具调用 -> 展示工具过程与回答 -> 结束

`活动图文字描述建议`
- 多功能对话支持普通模型对话与 Agent 工具调用两种模式，用户可根据需求动态切换，并通过工具过程展示理解系统的执行过程。

**4. MCP 管理功能需求**

`功能定位`
- 提供外部 MCP 工具连接器管理，为多功能对话中的 Agent 提供可注入工具来源。

`用户可以完成哪些操作`
- 查看 MCP 全局配置。
- 新建 MCP 连接器。
- 测试连接器。
- 启用或禁用连接器。
- 删除连接器。
- 基于预设模板快速填充连接器配置。
- 是否支持“真正更新已有连接器”前端直改，当前需要人工确认；页面更明确支持的是“复制预填表单再创建”。

`依赖的页面、接口或模块`
- 页面：[McpManagementPage.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\pages\mcp\McpManagementPage.vue)
- 前端接口：[mcp.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\api\mcp.ts)
- 预设配置：[mcp-presets.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\config\mcp-presets.ts)
- 后端接口：[mcp_routes.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\api_server\mcp_routes.py)
- 数据模型：[mcp_connection_model.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\db\models\mcp_connection_model.py)
- 仓储：[mcp_connection_repository.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\db\repository\mcp_connection_repository.py)
- MCP 客户端：[client.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatchat\agent_toolkits\mcp_kit\client.py)

`正常业务流程`
- 用户进入 MCP 管理页面。
- 查看已有连接器和全局配置。
- 新建或基于预设模板填充一个连接器。
- 测试连接器。
- 启用连接器。
- 多功能对话中的 Agent 自动可发现并注入这些工具。

`异常或降级流程`
- 连接测试失败时，连接器不能稳定提供工具。
- 已启用连接器若连接异常，Agent 工具调用可能失败，但不应影响普通聊天模式。

`活动图节点建议`
- 开始 -> 进入 MCP 管理页面 -> 查看连接器列表 -> 新建或选择预设模板 -> 填写连接参数 -> 测试连接 -> 判断是否成功 -> 启用连接器 -> 返回多功能对话页面使用 -> 结束

`活动图文字描述建议`
- MCP 管理页面用于维护 Agent 的外部工具接入能力，用户可通过新增、测试与启用连接器，扩展多功能对话的工具范围。

**5. 个性化 RAG 对话功能需求**

`功能定位`
- 提供面向长期科研助手场景的个性化知识问答能力。

`用户可以完成哪些操作`
- 发起个性化 RAG 问答。
- 查看和管理用户画像。
- 查看和管理长期记忆。
- 查看和管理计划、子计划与工作日志。
- 开启自动候选记忆抽取。
- 查看回答中产生的候选记忆。

`依赖的页面、接口或模块`
- 主页面：[PersonalizedRagPage.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\pages\personalized-rag\PersonalizedRagPage.vue)
- 辅助页面：[ProfilePage.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\pages\personalized-rag\ProfilePage.vue)、[MemoryPage.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\pages\personalized-rag\MemoryPage.vue)、[PlanPage.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\pages\personalized-rag\PlanPage.vue)、`WorklogPage.vue`、`HistoryPage.vue`
- 前端状态：[personalized-rag-chat.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\stores\chat\personalized-rag-chat.ts)
- 前端接口：[personalized-rag.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\api\personalized-rag.ts)、[personalized-admin.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\api\personalized-admin.ts)
- 后端接口：[personalized_rag_routes.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\api_server\personalized_rag_routes.py)
- 后端聊天主流程：[personalized_kb_chat.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\personalized_rag\personalized_kb_chat.py)
- 数据模型：[personalized_models.py](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\chatchat\server\db\models\personalized_models.py)

`正常业务流程`
- 用户进入个性化 RAG 页面。
- 系统加载画像、记忆、计划、工作日志。
- 用户输入问题并发送。
- 系统检索知识库证据并结合个性化上下文生成回答。
- 若启用自动候选记忆，则系统可根据对话生成候选记忆。
- 用户后续可在管理页面中确认或管理这些个性化信息。

`异常或降级流程`
- 若个性化信息为空，系统仍可作为普通知识问答运行。
- 若候选记忆提取失败，不应影响回答主流程。
- 若对话历史或会话记录异常，仍应能继续新对话。

`活动图节点建议`
- 开始 -> 进入个性化 RAG 页面 -> 加载画像与长期信息 -> 输入问题 -> 发送个性化问答请求 -> 检索知识证据并融合个性化上下文 -> 生成回答 -> 判断是否生成候选记忆 -> 展示回答与候选记忆 -> 结束

`活动图文字描述建议`
- 个性化 RAG 在普通知识检索的基础上叠加用户画像、长期记忆、计划与工作日志，使回答更符合长期科研助手场景。

**6. 会话管理与过程可视化需求**

`功能定位`
- 提供跨对话模块的一致会话组织方式，并提高系统过程可解释性。

`用户可以完成哪些操作`
- 按会话查看不同聊天模块的历史消息。
- 清空当前会话。
- 删除会话。
- 查看工具调用过程。
- 查看自反思检索状态与过程。
- 查看知识匹配和证据映射。
- 查看个性化候选记忆。

`依赖的页面、接口或模块`
- 前端 store：`rag-chat.ts`、`multi-chat.ts`、`personalized-rag-chat.ts`
- 会话管理依赖：`useSessionManagerStore` 被三类 store 共用
- 消息组件：[MessageItem.vue](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\components\chat\MessageItem.vue)
- SSE 解析：[multi-chat.ts](F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\langchain_chatRAG\src\adapters\stream\multi-chat.ts)

`正常业务流程`
- 用户进入任一对话页面。
- 系统按当前模块维护会话列表和消息历史。
- 用户发起问答。
- 系统流式返回内容及过程事件。
- 前端将过程信息绑定到当前 assistant 消息。

`异常或降级流程`
- 如果后端未返回过程事件，前端仍展示普通回答。
- 如果某类过程信息缺失，例如没有 `reflection_trace`，页面不应报错，只是不显示对应面板。

`活动图节点建议`
- 开始 -> 进入对话页面 -> 选择或创建会话 -> 发送消息 -> 接收流式事件 -> 判断是否有过程信息 -> 展示回答与过程卡片 -> 保存到当前会话 -> 结束

`活动图文字描述建议`
- 会话管理与过程可视化模块用于统一组织多类对话记录，并将检索、工具调用和个性化过程以结构化方式反馈给用户。

**四、用例分析材料**

`参与者建议`
- 主要参与者：`系统使用者`
- 外部辅助系统可选：
  - `大语言模型服务`
  - `知识库 / 图数据库`
  - `MCP 工具服务`

`用例列表建议`
1. `UC-01 进行 RAG 对话`
2. `UC-02 开启自反思检索优化`
3. `UC-03 管理知识库`
4. `UC-04 构建与预览知识图谱`
5. `UC-05 进行多功能对话`
6. `UC-06 使用 Agent 工具调用`
7. `UC-07 管理 MCP 连接器`
8. `UC-08 进行个性化 RAG 对话`
9. `UC-09 管理画像、记忆和计划`
10. `UC-10 管理会话与查看过程`

`include / extend 关系建议`
- `UC-01 进行 RAG 对话` `include` `检索知识证据`
- `UC-02 开启自反思检索优化` `extend` `UC-01 进行 RAG 对话`
- `UC-04 构建与预览知识图谱` `extend` `UC-03 管理知识库`
- `UC-06 使用 Agent 工具调用` `extend` `UC-05 进行多功能对话`
- `UC-07 管理 MCP 连接器` 为 `UC-06` 的前置支撑用例
- `UC-09 管理画像、记忆和计划` 为 `UC-08` 的前置支撑用例
- `UC-10 管理会话与查看过程` 可被 `UC-01`、`UC-05`、`UC-08` `include`

**五、主要用例描述表素材**

| 项目 | 内容 |
|---|---|
| 用例编号 | UC-01 |
| 用例名称 | 进行 RAG 对话 |
| 参与者 | 系统使用者 |
| 前置条件 | 已存在可用知识库 |
| 基本流程 | 选择知识来源与知识库，输入问题，系统执行检索并生成回答，前端展示答案和证据 |
| 异常流程 | 检索为空、图谱不可用或部分过程失败时，系统降级回答或提示证据不足 |
| 后置条件 | 当前会话新增一轮问答记录 |

| 项目 | 内容 |
|---|---|
| 用例编号 | UC-02 |
| 用例名称 | 开启自反思检索优化 |
| 参与者 | 系统使用者 |
| 前置条件 | 进入 RAG 对话页面 |
| 基本流程 | 开启自反思开关，设置轮数和阈值，系统在问答时执行多轮检索优化 |
| 异常流程 | 评价或改写失败时，系统回退到已有检索结果继续回答 |
| 后置条件 | 当前消息可附带自反思过程与可视化信息 |

| 项目 | 内容 |
|---|---|
| 用例编号 | UC-03 |
| 用例名称 | 管理知识库 |
| 参与者 | 系统使用者 |
| 前置条件 | 进入知识库管理页面 |
| 基本流程 | 创建知识库、上传文件、重建向量库、查看文件列表 |
| 异常流程 | 文件格式错误或重建失败时，系统返回错误信息 |
| 后置条件 | 知识库内容被更新 |

| 项目 | 内容 |
|---|---|
| 用例编号 | UC-04 |
| 用例名称 | 构建与预览知识图谱 |
| 参与者 | 系统使用者 |
| 前置条件 | 知识库中已有可用文件 |
| 基本流程 | 设置图谱参数、执行构图、刷新图谱预览、查看实体和关系 |
| 异常流程 | Neo4j 不可用或参数错误导致构图失败 |
| 后置条件 | 图数据库被更新或图谱预览结果被刷新 |

| 项目 | 内容 |
|---|---|
| 用例编号 | UC-05 |
| 用例名称 | 进行多功能对话 |
| 参与者 | 系统使用者 |
| 前置条件 | 进入多功能对话页面 |
| 基本流程 | 输入消息，系统调用普通聊天或 Agent 接口并返回结果 |
| 异常流程 | 模型接口异常时返回错误；工具未启用时退回普通聊天 |
| 后置条件 | 当前会话新增一轮多功能对话记录 |

| 项目 | 内容 |
|---|---|
| 用例编号 | UC-06 |
| 用例名称 | 使用 Agent 工具调用 |
| 参与者 | 系统使用者 |
| 前置条件 | 已启用 Agent 模式，且至少存在可用工具 |
| 基本流程 | 选择工具并发送请求，系统触发 Agent 推理与工具调用，前端展示工具过程 |
| 异常流程 | 工具调用失败时展示失败状态，不中断整个对话流程 |
| 后置条件 | 当前消息包含工具过程记录 |

| 项目 | 内容 |
|---|---|
| 用例编号 | UC-07 |
| 用例名称 | 管理 MCP 连接器 |
| 参与者 | 系统使用者 |
| 前置条件 | 进入 MCP 管理页面 |
| 基本流程 | 新建、测试、启用、禁用或删除连接器 |
| 异常流程 | 测试连接失败时连接器不可用 |
| 后置条件 | MCP 连接配置被更新 |

| 项目 | 内容 |
|---|---|
| 用例编号 | UC-08 |
| 用例名称 | 进行个性化 RAG 对话 |
| 参与者 | 系统使用者 |
| 前置条件 | 进入个性化 RAG 页面 |
| 基本流程 | 输入问题，系统结合知识证据与个性化信息生成回答 |
| 异常流程 | 个性化信息缺失时退化为普通知识问答 |
| 后置条件 | 当前会话新增个性化问答记录 |

| 项目 | 内容 |
|---|---|
| 用例编号 | UC-09 |
| 用例名称 | 管理画像、记忆和计划 |
| 参与者 | 系统使用者 |
| 前置条件 | 进入个性化管理相关页面 |
| 基本流程 | 查看和维护画像、记忆、计划、子计划和工作日志 |
| 异常流程 | 新增或修改失败时返回错误信息 |
| 后置条件 | 个性化长期信息被更新 |

| 项目 | 内容 |
|---|---|
| 用例编号 | UC-10 |
| 用例名称 | 管理会话与查看过程 |
| 参与者 | 系统使用者 |
| 前置条件 | 已进行过至少一次对话 |
| 基本流程 | 切换会话、查看历史消息、查看检索或工具过程、删除会话 |
| 异常流程 | 过程信息缺失时仅展示普通回答，不报错 |
| 后置条件 | 会话状态或显示状态被更新 |

**六、可行性分析素材**

`1. 经济可行性`
- 使用了大量开源框架和本地组件：
  - FastAPI
  - Vue 3
  - TypeScript
  - Pinia
  - FAISS
  - rank_bm25
  - jieba
  - sentence-transformers
  - Neo4j
- 已使用本地医学模型与本地图数据库，不一定强制依赖商业 API。
- 是否完全不依赖商业模型服务，需要人工根据你的实际部署方式确认；代码层面支持本地或兼容 OpenAI 协议的模型服务。
- 开发成本主要体现在：
  - QA 分离知识库组织
  - 检索链路融合
  - 医疗图谱构建
  - 自反思多轮检索优化
  - 前端过程可视化

`2. 技术可行性`
- Langchain-Chatchat 原项目已提供：
  - 基础聊天接口
  - 知识库检索能力
  - OpenAI 兼容接口
  - Agent 基础能力
- 当前二次开发项目已完成：
  - QA 分离知识库
  - dense/BM25/hybrid/hybrid_graph 检索
  - reranker
  - 医疗知识图谱构建与预览
  - Neo4j 图检索
  - 医学 NER 与 CMeIE 构图流程
  - 自反思检索优化模块
  - 前端自反思状态与可视化
  - MCP 管理
  - 个性化 RAG 对话
- 说明项目不是停留在设计层，而是已有较完整实现基础。

`3. 操作可行性`
- 主要功能都通过前端页面可直接完成：
  - RAG 对话页
  - 多功能对话页
  - 个性化 RAG 页
  - 知识库管理页
  - MCP 管理页
- RAG 对话页支持：
  - 检索参数设置
  - 自反思开关
  - 检索过程展示
- 多功能对话页支持：
  - Agent 模式切换
  - 工具选择
  - 工具调用过程展示
- 个性化 RAG 页面支持：
  - 画像、记忆、计划和工作日志的结合使用
- 因为前端提供了过程可视化和来源展示，用户更容易理解系统行为。

**七、非功能需求分析材料**

| 非功能需求 | 需求说明 | 项目中对应体现 |
|---|---|---|
| 可用性 | 页面应尽量提供可视化配置和反馈，降低使用门槛 | RAG 设置面板、知识库管理页、MCP 管理页、自反思状态展示 |
| 可扩展性 | 系统应支持新增检索策略、知识库类型、工具连接器和个性化模块 | `retrieval_engine.py` 多模式检索、MCP 连接器、个性化模型与路由分离 |
| 可靠性 | 某一子模块失败时，不应导致整个问答链路中断 | 图谱检索失败可回退、反思失败可回退、工具失败不必中断回答 |
| 可解释性 | 用户应能看到检索结果、工具过程和优化过程，而不是只看最终答案 | `knowledge_matches`、`evidence_map`、`reflection_status`、`reflection_trace`、工具调用卡片 |
| 性能要求 | 问答应支持流式返回，避免长时间无反馈；检索与图谱增强不能无限扩大延迟 | SSE 流式返回、自反思轮数上限、图谱与 rerank 可配置 |
| 可维护性 | 前后端模块应相对解耦，便于后续继续扩展 | `qa_kb.py`、`retrieval_engine.py`、`graph_retriever.py`、`reflection_*` 模块拆分清晰 |

**八、主次关系说明**

`1. RAG 对话为什么是论文主线`
- 它对应系统的核心目标：面向本地医疗知识库进行高质量问答。
- 最主要的二次开发内容都围绕它展开，包括 QA 分离知识库、混合检索、GraphRAG、自反思优化和过程可视化。
- 知识库管理页面也完全服务于它，说明它是系统主线而不是附属功能。

`2. 多功能对话和 MCP 管理如何作为系统扩展能力展示`
- 多功能对话展示系统具备从“知识驱动问答”向“通用智能工作台”扩展的能力。
- MCP 管理说明系统可以接入外部工具生态，使 Agent 能力具有开放性和可扩展性。
- 在论文中更适合作为“扩展能力展示”而非主研究对象。

`3. 个性化 RAG 如何作为长期科研助手场景展示`
- 个性化 RAG 体现系统不仅能回答单轮问题，还能结合长期信息提供连续支持。
- 画像、记忆、计划、工作日志共同构成了科研助手场景中的个性化上下文。
- 它更适合作为应用场景深化，而不是替代主线 RAG。

`4. 知识库管理为什么是 RAG 主线的基础支撑`
- 没有知识库管理，就没有知识源接入、QA 分离知识库构建、向量库重建和图谱构建。
- 它是把“数据资源”转化为“可问答能力”的基础环节，因此在第三章中应作为主线支撑功能写清楚。

`5. 第三章需求分析中应如何控制篇幅，避免辅助功能抢走主线`
- 重点篇幅放在：
  - RAG 对话
  - 知识库管理
  - 图谱构建与检索优化
- 多功能对话、MCP 管理、个性化 RAG 可写，但应控制在“扩展模块”定位，不要超过主线篇幅。
- 一个比较稳妥的写法是：
  - RAG 对话 + 知识库管理占第三章主要篇幅
  - 其余模块以补充用例和扩展能力方式呈现

如果你愿意，我下一步可以继续把这份材料**压缩成适合直接写第三章的目录提纲版**，也就是按“3.1 建设目标、3.2 功能需求、3.3 用例分析、3.4 非功能需求、3.5 可行性分析”这种论文结构直接整理。