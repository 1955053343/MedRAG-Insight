# WebUI Vue3 重写清单

## 1. 目标与边界

### 1.1 重写目标

- 用 `Vue 3` 重写当前 `Streamlit` WebUI，保留现有后端 API 能力。
- 优先保证三类核心对话可用：
  - 多功能对话
  - RAG 对话
  - 个性化 RAG 对话
- 在此基础上逐步覆盖：
  - 知识库管理
  - MCP 管理
  - 个性化 RAG 的历史、记忆、计划、画像、工作日志等子页面

### 1.2 预期还原度

- 如果目标是“用户可感知功能和主流程一致”，可按 `90% - 95%` 还原度规划。
- 如果目标是“连 Streamlit 的刷新机制、组件脾气、边角行为都一比一复刻”，不建议作为目标。
- Vue 重写应以“产品级替代”为目标，而不是“像素级照搬 Streamlit”。

### 1.3 本次清单的默认假设

- 后端继续保留现有 Python 服务，不重写业务后端。
- 前端只替换 WebUI，不动核心检索、推理、工具调用链路。
- OpenAI 兼容接口、知识库接口、MCP 管理接口继续沿用现有协议。

## 2. 当前 WebUI 结构梳理

当前入口在 [webui.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui.py:56)，侧边栏菜单包含以下页面：

1. 多功能对话
2. RAG 对话
3. 个性化RAG对话
4. 知识库管理
5. MCP 管理

对应主要页面模块：

- [dialogue.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/dialogue/dialogue.py:1)
- [kb_chat.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/kb_chat.py:1)
- [chat_view.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/personalized_rag/chat_view.py:1)
- [knowledge_base.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/knowledge_base/knowledge_base.py:1)
- [dialogue.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/mcp/dialogue.py:1)

个性化 RAG 还拆分了多个子页面：

- [history_view.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/personalized_rag/history_view.py:1)
- [memory_view.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/personalized_rag/memory_view.py:1)
- [plan_view.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/personalized_rag/plan_view.py:1)
- [profile_view.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/personalized_rag/profile_view.py:1)
- [worklog_view.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/personalized_rag/worklog_view.py:1)

共享 UI 逻辑在：

- [chat_shared.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/chat_shared.py:1)
- [model_config.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/model_config/model_config.py:1)

## 3. Vue 重写的总体技术方案

### 3.1 推荐技术栈

- `Vue 3`
- `TypeScript`
- `Vite`
- `Vue Router`
- `Pinia`
- `Axios` 或 `fetch` 封装 REST 请求
- `EventSource` / `fetch + ReadableStream` / OpenAI SDK 封装流式响应
- UI 组件库建议二选一：
  - `Ant Design Vue`
  - `Naive UI`

如果要更贴近当前 `streamlit_antd_components` 的观感，优先建议 `Ant Design Vue`。

### 3.2 前端目录建议

```text
src/
  app/
  router/
  stores/
  api/
  pages/
    chat/
    rag/
    personalized-rag/
    knowledge-base/
    mcp/
  components/
    layout/
    chat/
    session/
    model/
    uploader/
    common/
  composables/
  utils/
  types/
```

### 3.3 必须先抽象的基础能力

- `AppShell`：整体布局、侧边栏、顶部区域
- `ApiClient`：统一请求封装，对应现在的 `ApiRequest`
- `ChatStreamClient`：统一封装普通聊天、Agent 聊天、RAG 聊天流式协议
- `SessionStore`：会话列表、当前会话、草稿、清空、重命名、导出
- `ModelConfigStore`：模型配置弹窗和参数状态
- `UploadStore`：图片、附件、临时知识库文件上传

## 4. 页面重写优先级

### P0：必须先完成

1. 应用骨架
2. 多功能对话
3. RAG 对话
4. 个性化 RAG 对话主聊天页
5. 会话管理
6. 模型配置弹窗
7. 文件上传与图片上传
8. 流式输出渲染

### P1：第二阶段完成

1. 知识库管理
2. MCP 管理
3. 个性化 RAG 历史页
4. 个性化 RAG 记忆页
5. 个性化 RAG 画像页

### P2：第三阶段完成

1. 个性化 RAG 计划页
2. 个性化 RAG 工作日志页
3. 图谱预览与高级管理交互优化
4. 更完整的错误提示、空状态、权限提示

## 5. 页面级重写清单

### 5.1 应用骨架

- 重做左侧导航栏
- 路由替代当前 `selected_page`
- 支持页面级懒加载
- 提供统一主题、间距、图标和弹窗体系
- 提供全局通知、加载态、错误边界

### 5.2 多功能对话

当前页面在 [dialogue.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/dialogue/dialogue.py:1)。

必须覆盖：

- 会话切换、重命名、删除、导出、清空
- 工具设置折叠区
- 工具参数配置
- 图片上传和粘贴图片
- 输入框与发送逻辑
- 普通 `/v1/chat/completions` 与 `/chat/chat/completions` 分流
- 流式回复渲染
- Agent 工具调用状态渲染
- 引用资料与证据映射显示

### 5.3 RAG 对话

当前页面在 [kb_chat.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/kb_chat.py:1)。

必须覆盖：

- 本地知识库模式
- 临时文件知识库模式
- 搜索引擎模式
- RAG 配置区：
  - 历史轮数
  - 知识库选择
  - `top_k`
  - 评分阈值
  - 搜索引擎
  - 是否直接返回
  - 是否强制证据
- 文件上传到临时知识库
- 引用文档展示
- 会话管理全套功能

### 5.4 个性化 RAG 对话

当前主聊天页在 [chat_view.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/personalized_rag/chat_view.py:1)。

必须覆盖：

- 个性化 RAG 配置区
- 与知识库对话类似的文件上传、输入、流式输出
- 个性化开关
- 自动记忆候选开关
- 画像/记忆/计划相关结果的联动展示
- 文档引用和个性化引用渲染
- 独立会话管理

### 5.5 知识库管理

当前页面在 [knowledge_base.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/knowledge_base/knowledge_base.py:1)。

必须覆盖：

- 创建知识库
- 更新知识库说明
- 上传知识库文件
- 更新知识库文件
- 删除知识库文件
- 删除知识库
- 重建向量库
- 搜索知识库文档
- 图谱构建
- 图谱预览
- 图谱配置推荐

这是整个重写中状态和表格交互最复杂的页面之一，建议单独拆成模块：

- 知识库列表区
- 文档管理区
- 图谱配置区
- 图谱预览区
- 检索调试区

### 5.6 MCP 管理

当前页面在 [dialogue.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/mcp/dialogue.py:1)。

必须覆盖：

- MCP Profile 查看与更新
- Profile 重置
- 连接列表查询
- 新增连接
- 修改连接启用状态
- 删除连接
- 环境变量编辑
- 高级设置折叠区
- 使用说明展示

### 5.7 个性化 RAG 子页面

#### 历史页

- 列出历史会话
- 查看消息列表
- 删除会话
- 从消息中提取记忆

#### 记忆页

- 创建记忆
- 列表筛选
- 确认记忆
- 启停记忆
- 更新记忆
- 删除记忆
- 置顶状态切换

#### 画像页

- 获取画像
- 更新画像

#### 计划页

- 创建计划
- 更新计划
- 删除计划
- 子计划 CRUD
- 工作日志 CRUD

#### 工作日志页

- 计划选择
- 创建日志
- 查看日志

## 6. 接口迁移清单

当前前端与后端的主要边界在 [utils.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/utils.py:1) 的 `ApiRequest`。

Vue 重写时，建议将接口按模块拆分：

### 6.1 Chat API

- OpenAI 兼容聊天接口
- 多功能对话 Agent 接口
- 文件聊天接口
- 临时文件上传接口
- 工具列表接口

### 6.2 RAG API

- 知识库列表
- 本地知识库聊天
- 临时知识库聊天
- 搜索引擎聊天

### 6.3 知识库管理 API

- `list_knowledge_bases`
- `create_knowledge_base`
- `update_kb_info`
- `upload_kb_docs`
- `update_kb_docs`
- `delete_kb_docs`
- `delete_knowledge_base`
- `recreate_vector_store`
- `search_kb_docs`
- `build_kb_graph`
- `preview_kb_graph`
- `get_graph_config_recommendation`

### 6.4 个性化 RAG API

- `get_profile`
- `update_profile`
- `list_conversations`
- `delete_conversation`
- `list_conversation_messages`
- `extract_memory_from_message`
- `create_memory`
- `list_memories`
- `confirm_memory`
- `toggle_memory`
- `update_memory`
- `delete_memory`
- `create_plan`
- `list_plans`
- `update_plan`
- `delete_plan`
- `create_sub_plan`
- `list_sub_plans`
- `update_sub_plan`
- `delete_sub_plan`
- `create_work_log`
- `list_work_logs`
- `update_work_log`
- `delete_work_log`

### 6.5 MCP API

- `get_mcp_profile`
- `update_mcp_profile`
- `reset_mcp_profile`
- `get_all_mcp_connections`
- `add_mcp_connection`
- `update_mcp_connection`
- `delete_mcp_connection`

## 7. 状态迁移清单

当前 WebUI 强依赖 `st.session_state` 和 `ChatBox`。Vue 重写时必须显式接管这些状态。

### 7.1 全局状态

- 当前页面路由
- 全局模型配置
- 当前用户配置
- 全局通知
- 全局加载状态

### 7.2 对话页状态

多功能对话当前至少包含：

- 当前会话名
- 上一个会话名
- 重命名目标
- 当前上传图片
- 当前工具配置
- 当前工具参数
- 当前消息流状态

RAG 对话当前至少包含：

- 当前会话名
- 上一个会话名
- 重命名目标
- 历史轮数
- 选中知识库
- `top_k`
- `score_threshold`
- 搜索引擎
- 是否直接返回
- 是否强制证据
- 对话模式
- 临时文件知识库 `knowledge_id`

个性化 RAG 对话当前至少包含：

- 当前会话名
- 上一个会话名
- 重命名目标
- 历史轮数
- 选中知识库
- `top_k`
- `score_threshold`
- 搜索引擎
- 是否直接返回
- 是否启用个性化
- 是否自动记忆候选
- 对话模式
- 临时文件知识库 `knowledge_id`
- 当前模型
- 当前温度

### 7.3 知识库管理状态

- 当前选中知识库
- 当前选中文档
- 表格选中行
- 图谱相关配置
- 图谱预览节点与边
- 图谱筛选条件
- Neo4j 连接配置

### 7.4 MCP 管理状态

- Profile 数据
- 连接列表
- 当前编辑中的连接
- 环境变量表单
- 高级设置折叠状态

## 8. 组件迁移清单

当前 Streamlit 组件需要逐项替代：

- `st.sidebar` -> `AppShell + Sider`
- `sac.menu` -> `Menu / Navigation`
- `st.expander` -> `Collapse / Accordion`
- `st.experimental_dialog` -> `Modal / Drawer`
- `st.file_uploader` -> `Upload`
- `chat_input` -> 自定义聊天输入框
- `ChatBox` -> 自研消息列表 + 会话管理容器
- `st.download_button` -> 浏览器下载逻辑
- `st.popover` -> `Popover / Dropdown`

建议优先抽出来的通用组件：

- `SessionManager`
- `ChatMessageList`
- `ChatComposer`
- `ModelConfigModal`
- `ToolSettingsPanel`
- `RagSettingsPanel`
- `CitationPanel`
- `UploadArea`
- `GraphPreviewPanel`
- `McpConnectionForm`
- `EditableDataTable`

## 9. 流式协议与高风险点

这是重写最容易踩坑的部分。

### 9.1 多功能对话不是单纯文本流

除了回答文本，还可能出现：

- Agent 状态
- 工具调用动作
- 工具输入参数
- 中间日志
- 引用文档
- 证据映射

因此前端不能只按“文本增量流”设计，必须定义统一消息事件模型，例如：

- `answer_delta`
- `tool_call`
- `tool_result`
- `agent_status`
- `citations`
- `evidence_map`
- `error`
- `done`

### 9.2 RAG 对话有多种后端路径

RAG 页面至少有三条聊天链路：

- 本地知识库
- 临时知识库
- 搜索引擎

前端路由可以不分，但 API client 必须分。

### 9.3 个性化 RAG 有额外结果结构

除了普通回答，个性化 RAG 还会返回：

- 文档引用
- 个性化引用
- 记忆/画像相关结果

需要单独定义渲染协议。

### 9.4 Streamlit 原有“隐式状态”需要显式补全

当前很多行为是 Streamlit 自动帮忙兜底的：

- rerun
- 组件选中态保存
- 表单值保留
- 弹窗关闭后的状态恢复

Vue 里都要自己定义，不然功能看似能跑，但边界行为会不稳定。

## 10. 分阶段实施清单

### 阶段 1：打底

- 建 Vue3 工程
- 接入路由、状态管理、请求层
- 重做基础布局
- 建立统一主题和图标规范
- 接入登录态或基础服务配置

### 阶段 2：核心对话上线

- 完成多功能对话
- 完成 RAG 对话
- 完成个性化 RAG 主聊天页
- 完成模型配置弹窗
- 完成会话管理
- 完成文件/图片上传

### 阶段 3：管理页迁移

- 完成知识库管理
- 完成 MCP 管理
- 完成个性化 RAG 的历史/记忆/画像页

### 阶段 4：高级能力补齐

- 完成计划页和工作日志页
- 完成图谱预览优化
- 完成细节交互和异常处理
- 完成联调和性能优化

## 11. 验收清单

### 11.1 功能验收

- 三大对话页都能独立创建、切换、删除、导出会话
- 普通聊天和 Agent 聊天都能正确流式输出
- RAG 三种模式都能跑通
- 个性化 RAG 的引用、记忆、画像相关信息能正确展示
- 知识库 CRUD 可用
- MCP 连接管理可用

### 11.2 交互验收

- 页面切换无整页闪烁
- 折叠区、弹窗、下拉、Popover 行为稳定
- 长文本、代码块、Markdown、引用卡片显示稳定
- 空状态、错误态、加载态清晰

### 11.3 工程验收

- API 层模块化
- 组件复用良好
- 状态命名统一
- 关键页面有基础测试
- 构建与部署流程明确

## 12. 建议的首批拆分任务

如果正式开始 Vue 重写，建议先按下面顺序开工：

1. 输出接口文档和流式事件协议
2. 建立 Vue 工程骨架和路由
3. 先完成多功能对话
4. 复用其消息流和会话管理能力完成 RAG 对话
5. 再扩展到个性化 RAG
6. 最后再处理知识库管理和 MCP 管理

这样做的原因很简单：

- 三类对话页共享度最高
- 会话管理、模型配置、输入区、消息流可以先抽成通用能力
- 知识库管理和 MCP 管理页面复杂，但不在用户主路径最前面

## 13. 结论

这次 Vue 重写是可行的，且应当按“先对话、后管理；先协议、后样式；先主流程、后边角”的顺序推进。

真正需要优先解决的不是 UI 代码怎么写，而是三件事：

1. 把当前 Streamlit 的隐式状态显式化
2. 把聊天流式协议整理清楚
3. 把共享组件边界先设计好

如果这三步先做对，后面的 Vue 重写会顺很多。
