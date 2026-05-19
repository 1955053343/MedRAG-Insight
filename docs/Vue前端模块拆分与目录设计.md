# Vue前端模块拆分与目录设计

## 1. 文档目的

这份文档承接前两份规划文档，目标是把 Vue 前端重写进一步拆到“可开发”的粒度：

- 工程目录怎么分
- 页面路由怎么切
- `store` 怎么拆
- API 模块怎么拆
- 聊天流适配层怎么放
- 哪些组件应该复用

配套文档：

- 总体迁移清单：[Vue重写清单.md](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/docs/Vue重写清单.md:1)
- 对话联调协议：[对话接口与流式协议.md](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/docs/对话接口与流式协议.md:1)

## 2. 设计原则

### 2.1 先稳定边界，再写页面

Vue 版不要先从某个页面直接开写，而要先定好 4 层边界：

1. 页面层
2. 业务状态层
3. API 层
4. 流式适配层

### 2.2 按“领域”拆，不按“控件”拆

建议优先按领域拆目录：

- chat
- rag
- personalized-rag
- knowledge-base
- mcp

而不是先按按钮、表格、弹窗到处散开。  
公共组件和公共逻辑再单独抽到 shared 层。

### 2.3 组件只负责渲染，不负责协议理解

例如聊天消息组件不应该直接解析 SSE chunk。  
它只应该接收已经标准化后的前端事件和消息对象。

## 3. 推荐目录结构

```text
src/
  main.ts
  App.vue

  app/
    providers/
    theme/
    guards/

  router/
    index.ts
    routes/
      chat.ts
      rag.ts
      personalized-rag.ts
      knowledge-base.ts
      mcp.ts

  stores/
    app.ts
    model-config.ts
    session-manager.ts
    chat/
      multi-chat.ts
      rag-chat.ts
      personalized-rag-chat.ts
    knowledge-base/
      kb-list.ts
      kb-docs.ts
      kb-graph.ts
    personalized-rag/
      profile.ts
      memory.ts
      history.ts
      plan.ts
      worklog.ts
    mcp/
      profile.ts
      connections.ts

  api/
    client.ts
    types.ts
    openai.ts
    tools.ts
    knowledge-base.ts
    personalized-rag.ts
    mcp.ts
    uploads.ts

  adapters/
    stream/
      sse.ts
      openai-chunk.ts
      chat-events.ts
      multi-chat.ts
      rag-chat.ts
      personalized-rag.ts

  pages/
    chat/
      MultiChatPage.vue
    rag/
      RagChatPage.vue
    personalized-rag/
      PersonalizedRagPage.vue
      ProfilePage.vue
      HistoryPage.vue
      MemoryPage.vue
      PlanPage.vue
      WorklogPage.vue
    knowledge-base/
      KnowledgeBasePage.vue
    mcp/
      McpManagementPage.vue

  components/
    layout/
      AppShell.vue
      AppSidebar.vue
      AppHeader.vue
    session/
      SessionPanel.vue
      SessionList.vue
      SessionItem.vue
      SessionActionMenu.vue
    chat/
      ChatPageLayout.vue
      ChatMessageList.vue
      ChatMessageItem.vue
      ChatComposer.vue
      ChatToolbar.vue
      ToolCallCard.vue
      ReferencePanel.vue
      EvidenceMappingPanel.vue
      PersonalizationPanel.vue
    settings/
      ModelConfigModal.vue
      ToolSettingsPanel.vue
      RagSettingsPanel.vue
      PersonalizedRagSettingsPanel.vue
    upload/
      FileUploadArea.vue
      ImageUploadArea.vue
    knowledge-base/
      KnowledgeBaseSelector.vue
      KnowledgeBaseTable.vue
      KnowledgeDocTable.vue
      GraphConfigPanel.vue
      GraphPreviewPanel.vue
    mcp/
      McpProfileForm.vue
      McpConnectionList.vue
      McpConnectionForm.vue
    common/
      MarkdownRenderer.vue
      CodeBlock.vue
      EmptyState.vue
      LoadingState.vue
      ConfirmDialog.vue

  composables/
    useChatStream.ts
    useSessionActions.ts
    useModelConfig.ts
    useFileUpload.ts
    usePopover.ts

  utils/
    markdown.ts
    download.ts
    ids.ts
    time.ts
    errors.ts

  types/
    chat.ts
    session.ts
    knowledge-base.ts
    personalized-rag.ts
    mcp.ts
```

## 4. 顶层模块职责

### 4.1 `app/`

放全局运行时能力：

- 主题
- 全局配置
- 路由守卫
- 全局通知
- Provider 注册

### 4.2 `router/`

只放路由定义，不放业务逻辑。

建议每个领域单独一个路由文件，最后由 `router/index.ts` 汇总。

### 4.3 `stores/`

只放状态与状态驱动行为，不直接操作 DOM，不直接写渲染逻辑。

### 4.4 `api/`

只负责 HTTP 请求，不负责页面状态，不负责 UI 拼装。

### 4.5 `adapters/stream/`

这里是 Vue 版重写最关键的一层。  
职责是把后端原始 SSE chunk 解析成前端统一事件。

### 4.6 `pages/`

页面组件只做页面级组装：

- 布局
- 绑定 store
- 组合业务组件

### 4.7 `components/`

组件按领域拆分，尽量避免一个 `components/` 目录堆满所有文件。

## 5. 路由设计

建议路由：

```text
/
/chat
/rag
/personalized-rag
/personalized-rag/profile
/personalized-rag/history
/personalized-rag/memory
/personalized-rag/plan
/personalized-rag/worklog
/knowledge-base
/mcp
```

### 5.1 与当前 Streamlit 页面的对应关系

- 多功能对话 -> `/chat`
- RAG 对话 -> `/rag`
- 个性化RAG对话主页 -> `/personalized-rag`
- 个性化画像 -> `/personalized-rag/profile`
- 个性化历史 -> `/personalized-rag/history`
- 个性化记忆 -> `/personalized-rag/memory`
- 个性化计划 -> `/personalized-rag/plan`
- 个性化工作日志 -> `/personalized-rag/worklog`
- 知识库管理 -> `/knowledge-base`
- MCP 管理 -> `/mcp`

## 6. Store 拆分设计

## 6.1 全局 Store

### `stores/app.ts`

负责：

- 当前主题
- 全局 loading
- 全局通知
- 当前选中主菜单
- 全局错误提示

### `stores/model-config.ts`

负责：

- 模型配置弹窗开关
- 当前模型平台
- 模型名称
- 温度
- system prompt
- 其他 LLM 参数

这个 store 应被三类对话页共用。

### `stores/session-manager.ts`

负责：

- UI 会话列表的公共行为
- 新建会话
- 重命名会话
- 删除会话
- 清空会话
- 导出 Markdown

注意：

- 这里只放通用机制
- 每种对话的实际消息内容仍放各自 store

## 6.2 对话 Store

### `stores/chat/multi-chat.ts`

负责：

- 多功能对话的消息列表
- 当前输入草稿
- 当前是否启用 Agent
- 当前工具选择
- 当前工具参数
- 当前图片/附件状态
- 当前流式状态
- 当前会话与消息映射

### `stores/chat/rag-chat.ts`

负责：

- RAG 消息列表
- 当前对话模式
  - 本地知识库
  - 临时文件
  - 搜索引擎
- 当前知识库
- `top_k`
- `score_threshold`
- `return_direct`
- `enforce_evidence`
- 临时知识库 `knowledge_id`
- 当前会话与消息映射

### `stores/chat/personalized-rag-chat.ts`

负责：

- 个性化 RAG 消息列表
- 当前模式
- 当前知识库
- 个性化开关
- 自动候选记忆开关
- 后端 `conversation_id`
- 当前会话与消息映射
- 首包中的 `personalization_refs`
- 尾包中的 `memory_candidate_id`

## 6.3 知识库管理 Store

### `stores/knowledge-base/kb-list.ts`

负责：

- 知识库列表
- 当前选中知识库
- 创建/删除知识库
- 更新知识库简介

### `stores/knowledge-base/kb-docs.ts`

负责：

- 文档列表
- 上传文件
- 更新文档
- 删除文档
- 搜索文档
- 重建向量库

### `stores/knowledge-base/kb-graph.ts`

负责：

- 图谱推荐配置
- 图谱构建参数
- 图谱预览结果
- 图谱筛选条件
- 图谱构建进度

## 6.4 个性化 RAG 管理 Store

### `stores/personalized-rag/profile.ts`

负责：

- 用户画像查询
- 用户画像更新

### `stores/personalized-rag/history.ts`

负责：

- 历史会话列表
- 历史消息列表
- 删除历史会话
- 从消息提取记忆

### `stores/personalized-rag/memory.ts`

负责：

- 记忆列表
- 记忆筛选
- 创建/更新/删除记忆
- 确认记忆
- 启停记忆

### `stores/personalized-rag/plan.ts`

负责：

- 计划列表
- 子计划列表
- 计划 CRUD
- 子计划 CRUD

### `stores/personalized-rag/worklog.ts`

负责：

- 工作日志列表
- 创建/编辑/删除工作日志
- 计划关联查询

## 6.5 MCP Store

### `stores/mcp/profile.ts`

负责：

- MCP profile 查询
- MCP profile 更新
- MCP profile 重置

### `stores/mcp/connections.ts`

负责：

- MCP 连接列表
- 新增连接
- 更新连接
- 删除连接
- 启停连接

## 7. API 模块拆分

## 7.1 `api/client.ts`

负责：

- `baseURL`
- 请求拦截
- 错误统一处理
- 超时
- 上传下载配置

## 7.2 `api/openai.ts`

负责：

- `/v1/chat/completions`
- `/chat/chat/completions`

## 7.3 `api/tools.ts`

负责：

- `GET /tools`
- `POST /tools/call`

## 7.4 `api/knowledge-base.ts`

负责：

- 知识库列表
- 知识库 CRUD
- 文档 CRUD
- 图谱构建与预览
- `/knowledge_base/*/chat/completions`

## 7.5 `api/personalized-rag.ts`

负责：

- 个性化 RAG 主聊天
- 画像
- 历史会话
- 记忆
- 计划
- 工作日志

## 7.6 `api/mcp.ts`

负责：

- profile
- connections

## 7.7 `api/uploads.ts`

负责：

- 临时文件上传
- 图片上传

## 8. 流式适配层拆分

## 8.1 为什么必须单独有 `adapters/stream/`

因为三类聊天虽然外层都像 OpenAI chunk，但内部事件完全不一样：

- 多功能对话：`status + tool_calls`
- RAG：`docs + evidence_mapping`
- 个性化 RAG：`personalization_refs + memory_candidate_id`

如果不单独抽适配层，后面页面组件会被协议细节污染。

## 8.2 推荐文件职责

### `adapters/stream/sse.ts`

负责：

- 建立 SSE 连接
- 读取 chunk
- 处理断流
- 处理取消

### `adapters/stream/openai-chunk.ts`

负责：

- 把原始 JSON 解析成基础 chunk 类型
- 处理异常包

### `adapters/stream/chat-events.ts`

负责：

- 定义统一前端事件类型
- 定义类型守卫

### `adapters/stream/multi-chat.ts`

负责：

- 多功能对话 chunk -> 前端事件

### `adapters/stream/rag-chat.ts`

负责：

- RAG chunk -> 前端事件

### `adapters/stream/personalized-rag.ts`

负责：

- 个性化 RAG chunk -> 前端事件

## 9. 聊天组件拆分

## 9.1 页面骨架组件

### `ChatPageLayout.vue`

负责：

- 左侧会话区
- 中间消息区
- 底部输入区
- 右侧设置区或折叠设置区

这个组件应让：

- 多功能对话
- RAG 对话
- 个性化 RAG 对话

都能复用。

## 9.2 会话管理组件

### `SessionPanel.vue`

负责：

- 整个“会话设置”折叠区
- 新建会话入口
- 会话列表

### `SessionList.vue`

负责：

- 渲染会话列表

### `SessionItem.vue`

负责：

- 单个会话项
- 当前会话高亮
- 悬浮操作区

### `SessionActionMenu.vue`

负责：

- 重命名
- 删除
- 导出
- 清空

## 9.3 消息组件

### `ChatMessageList.vue`

负责：

- 按时间顺序渲染所有消息

### `ChatMessageItem.vue`

负责：

- 用户消息
- 助手消息
- markdown
- 代码块
- 图片
- 状态态样式

### `ToolCallCard.vue`

负责：

- 工具调用开始/结束
- 输入参数
- 输出结果
- 运行状态

### `ReferencePanel.vue`

负责：

- 参考资料展开区
- 检索元数据

### `EvidenceMappingPanel.vue`

负责：

- 结论-证据映射表

### `PersonalizationPanel.vue`

负责：

- 个性化来源
- 记忆/画像/计划来源展示

## 9.4 输入组件

### `ChatComposer.vue`

负责：

- 输入框
- 发送按钮
- Enter / Shift+Enter
- 禁用状态
- 发送中状态

### `ChatToolbar.vue`

负责：

- 模型配置入口
- 清空按钮
- 上传入口
- 其他局部操作

## 10. 页面与模块映射表

## 10.1 多功能对话页

依赖模块：

- `pages/chat/MultiChatPage.vue`
- `stores/chat/multi-chat.ts`
- `stores/model-config.ts`
- `stores/session-manager.ts`
- `api/openai.ts`
- `api/tools.ts`
- `adapters/stream/multi-chat.ts`
- `components/session/*`
- `components/chat/*`
- `components/settings/ToolSettingsPanel.vue`

## 10.2 RAG 对话页

依赖模块：

- `pages/rag/RagChatPage.vue`
- `stores/chat/rag-chat.ts`
- `stores/model-config.ts`
- `stores/session-manager.ts`
- `api/knowledge-base.ts`
- `api/uploads.ts`
- `adapters/stream/rag-chat.ts`
- `components/chat/*`
- `components/settings/RagSettingsPanel.vue`
- `components/knowledge-base/KnowledgeBaseSelector.vue`

## 10.3 个性化 RAG 主页

依赖模块：

- `pages/personalized-rag/PersonalizedRagPage.vue`
- `stores/chat/personalized-rag-chat.ts`
- `stores/model-config.ts`
- `stores/session-manager.ts`
- `api/personalized-rag.ts`
- `api/uploads.ts`
- `adapters/stream/personalized-rag.ts`
- `components/chat/*`
- `components/settings/PersonalizedRagSettingsPanel.vue`

## 10.4 知识库管理页

依赖模块：

- `pages/knowledge-base/KnowledgeBasePage.vue`
- `stores/knowledge-base/kb-list.ts`
- `stores/knowledge-base/kb-docs.ts`
- `stores/knowledge-base/kb-graph.ts`
- `api/knowledge-base.ts`
- `components/knowledge-base/*`

## 10.5 MCP 管理页

依赖模块：

- `pages/mcp/McpManagementPage.vue`
- `stores/mcp/profile.ts`
- `stores/mcp/connections.ts`
- `api/mcp.ts`
- `components/mcp/*`

## 11. 建议的开发拆包顺序

### 阶段 1：工程底座

1. 搭 Vue3 + TS + Router + Pinia
2. 实现 `api/client.ts`
3. 实现 `AppShell.vue`
4. 实现主路由和侧边栏

### 阶段 2：聊天基础设施

1. 实现 `types/chat.ts`
2. 实现 `adapters/stream/*`
3. 实现 `ChatMessageList.vue`
4. 实现 `ChatComposer.vue`
5. 实现 `SessionPanel.vue`
6. 实现 `ModelConfigModal.vue`

### 阶段 3：三类对话页

1. 先做多功能对话
2. 再做 RAG 对话
3. 最后做个性化 RAG 对话

### 阶段 4：管理页

1. 知识库管理
2. MCP 管理
3. 个性化画像/历史/记忆/计划/工作日志

## 12. 最小可交付版本

如果要尽快出一个能跑的 Vue 版本，建议第一版只做：

- `AppShell`
- `/chat`
- `/rag`
- `/personalized-rag`
- 会话管理
- 模型配置
- SSE 消息流

先不做：

- 知识库管理
- MCP 管理
- 个性化 RAG 子页面
- 图谱复杂交互

这样第一版就能覆盖用户主路径。

## 13. 结论

Vue 重写不应该按“一个页面一个大文件”去做，而应该先把 5 个核心模块立起来：

1. `router`
2. `stores`
3. `api`
4. `adapters/stream`
5. `components/chat + components/session`

只要这几个边界先设计清楚，三类对话页就不会写成三套彼此割裂的实现，后面再接知识库管理和 MCP 管理也会顺很多。
