# Vue 文件功能对照表

本文档用于说明 `langchain_chatRAG/src` 下各个 `.vue` 文件当前分别负责哪一部分页面、哪一类功能，以及出现问题时优先应查看哪些文件。

说明范围：

- 只重点覆盖 `.vue` 文件
- 但会补充少量强相关的 `router / stores / api / adapters`
- 以当前最新版本为准，已经同步到个性化 RAG、总历史页、知识库管理、MCP 管理的新结构

---

## 1. 总体分层

当前 Vue 前端大致分为 6 层：

1. 应用壳层：整体布局、全局左侧栏、顶部导航
2. 聊天共享层：消息区、输入区、会话管理、聊天页公共布局
3. 设置层：多功能对话 / RAG / 个性化 RAG 的左侧设置区
4. 个性化共享层：个性化子页公共布局、个性化上下文看板
5. 页面层：三类对话页、知识库管理、MCP 管理、总历史页、个性化子页
6. 数据支撑层：Pinia store、API 封装、SSE/流式适配器

---

## 2. 根组件与应用壳

### `src/App.vue`

作用：

- Vue 应用根组件
- 一般只负责承载全局壳层和路由视图

通常改这里的场景：

- 应用级容器
- 全局主题入口
- 全局弹层挂载点

---

### `src/components/layout/AppShell.vue`

作用：

- 整个前端的总外壳
- 统一组织：
  - 左侧边栏
  - 顶部导航
  - 主内容区域
- 区分“聊天页”和“管理页”的容器表现

当前重点职责：

- 控制主区域是否需要额外大白色外框
- 管理页面是否允许内容区纵向滚动
- 让知识库管理、MCP 管理、总历史页、个性化子页都能共享同一套基础壳

出现这些问题时优先看这里：

- 页面整体留白不一致
- 管理页滚不动
- 左侧栏和主内容区高度不协调
- 某些页面多了一层不该有的白色背景框

---

### `src/components/layout/AppHeader.vue`

作用：

- 顶部导航栏
- 当前统一显示右上角入口

当前主要负责：

- `MCP 管理`
- `知识库`
- `对话历史`
- 右上角头像/图标

出现这些问题时优先看这里：

- 右上角入口顺序
- 顶部导航图标/文字
- 某页是否要隐藏或保留顶部导航

---

### `src/components/layout/AppSidebar.vue`

作用：

- 全局左侧栏
- 管理主导航、最近会话、管理页摘要信息

当前主要负责：

- 三个主对话入口：
  - 多功能对话
  - RAG 对话
  - 个性化 RAG
- 在聊天页显示：
  - 新建对话
  - 最近对话
- 在管理页显示：
  - 只保留主导航
  - 展示汇总信息卡，而不是新建对话/最近对话

出现这些问题时优先看这里：

- 左侧栏按钮顺序
- 管理页左侧为空或信息不合理
- 某页不该出现新建对话却出现了
- 左侧栏不能滚动或内容被截断

---

## 3. 聊天共享组件

### `src/components/chat/ChatPageLayout.vue`

作用：

- 三类聊天页共用的核心布局组件
- 负责组织：
  - 左侧设置区
  - 主聊天区
  - 输入区
  - 空态首屏

当前重点职责：

- 控制聊天页首屏的空态展示位置
- 支持不同聊天页单独传入：
  - `heroOffsetClass`
  - `heroPanelClass`
- 提供页面插槽：
  - 内容顶部插槽
  - 空态插槽
  - 设置区插槽

出现这些问题时优先看这里：

- 输入框被挤到下面
- 聊天页首屏信息太低或太高
- 左侧设置区和主聊天区比例不对

---

### `src/components/chat/ChatMessageList.vue`

作用：

- 统一渲染消息列表
- 按顺序展示用户消息与 assistant 消息

通常改这里的场景：

- 消息列表滚动行为
- 消息之间的间距
- 是否自动滚到底部

---

### `src/components/chat/MessageItem.vue`

作用：

- 单条消息卡片的核心渲染组件

当前已承担的内容较多：

- 用户消息气泡
- assistant 消息卡片
- Markdown 渲染
- 代码块/公式显示
- 引用来源卡片
- Tool Call / Agent 事件展示
- 个性化来源展示
- 候选记忆提示

如果你要改下面这些内容，优先看它：

- assistant 消息长什么样
- “本轮参考了哪些画像/记忆/计划/日志”
- 候选记忆提示卡
- 引用来源折叠区
- Tool Calls 显示方式

---

### `src/components/chat/ChatComposer.vue`

作用：

- 底部输入区

当前主要负责：

- 文本输入
- 回车发送 / Shift+Enter 换行
- 图片上传
- 文档上传
- 发送按钮
- 模型配置按钮入口
- 多功能对话中的联网搜索等辅助开关

出现这些问题时优先看这里：

- 输入框样式
- 发送按钮
- 上传按钮
- 输入区布局被挤压

---

### `src/components/common/MarkdownRenderer.vue`

作用：

- assistant 消息内 Markdown 的实际渲染器
- 负责代码高亮、KaTeX 等

通常改这里的场景：

- Markdown 样式
- LaTeX 公式样式
- 代码块主题或按钮

---

## 4. 会话管理相关组件

### `src/components/session/SessionPanel.vue`

作用：

- 会话设置区域的外层容器

当前主要负责：

- 新建会话入口
- 历史会话折叠展示
- 与各聊天页的会话 store 绑定

---

### `src/components/session/SessionList.vue`

作用：

- 会话列表渲染

---

### `src/components/session/SessionItem.vue`

作用：

- 单条会话记录渲染
- 当前会话高亮
- 双击/点击切换

---

### `src/components/session/SessionActionMenu.vue`

作用：

- 单条会话右侧操作菜单

当前主要负责：

- 重命名
- 删除
- 导出
- 清空

---

## 5. 设置面板组件

### `src/components/settings/ToolSettingsPanel.vue`

作用：

- 多功能对话左侧设置区

当前主要负责：

- 工具设置折叠面板
- 工具列表
- Agent 相关设置
- 多功能对话的辅助说明

---

### `src/components/settings/RagSettingsPanel.vue`

作用：

- RAG 对话左侧设置区

当前主要负责：

- 检索参数
- 知识库选择
- 重排器/召回相关设置
- 生成参数展示

---

### `src/components/settings/PersonalizedSettingsPanel.vue`

作用：

- 个性化 RAG 主聊左侧设置区

当前主要负责：

- 最上方快捷入口：
  - 主聊
  - 画像
  - 记忆
  - 计划
- 个性化开关
- 当前画像摘要
- 已启用记忆数
- 活跃计划数
- 近期日志数
- 知识库选择
- 对个性化效果的摘要提示

出现这些问题时优先看这里：

- 为什么个性化子页按钮没显示
- 个性化左侧设置区不能滚动
- 个性化主聊左侧信息展示不对

---

### `src/components/settings/ModelConfigModal.vue`

作用：

- 模型配置弹窗

当前主要负责：

- 平台下拉
- 模型下拉
- 从后端配置读取平台/模型
- 模型参数输入

---

## 6. 个性化共享组件

### `src/components/personalized/PersonalizedSubpageLayout.vue`

作用：

- 个性化子页的共用布局组件
- 当前用于：
  - 用户画像
  - 记忆管理
  - 计划管理
  - 工作日志过渡页

当前最新结构：

- 左侧栏最上方放 4 个入口：
  - 主聊
  - 画像
  - 记忆
  - 计划
- 左侧栏有返回主页面按钮
- 左侧栏宽高与主聊天页对齐
- 没有右侧边栏
- 主内容区顶部没有额外标题卡

出现这些问题时优先看这里：

- 个性化子页左右布局不对
- 为什么还保留右侧边栏
- 为什么顶部还多出一块标题模块

---

### `src/components/personalized/PersonalizationContextBoard.vue`

作用：

- 个性化主聊天页中的“个性化上下文看板”

当前主要负责展示：

- 当前画像完整度
- 已启用记忆数量
- 活跃计划数量
- 最近日志数量
- 上一条回答本轮实际参考了哪些个性化来源

如果你要强化答辩展示效果，优先看这个组件。

---

## 7. 三类主聊天页

### `src/pages/chat/MultiChatPage.vue`

作用：

- 多功能对话主页

当前主要负责：

- 接普通 `/v1/chat/completions`
- 接 Agent `/chat/chat/completions`
- 展示工具设置
- 展示工具事件、图片输入、普通引用

强相关非 Vue 文件：

- `src/stores/chat/multi-chat.ts`
- `src/api/openai.ts`
- `src/api/tools.ts`
- `src/adapters/stream/multi-chat.ts`

---

### `src/pages/rag/RagChatPage.vue`

作用：

- RAG 对话主页

当前主要负责：

- 知识库问答
- RAG 参数展示与配置
- 展示知识来源引用卡

强相关非 Vue 文件：

- `src/stores/chat/rag-chat.ts`
- `src/api/knowledge-base.ts`

---

### `src/pages/personalized-rag/PersonalizedRagPage.vue`

作用：

- 个性化 RAG 主聊天页

当前主要负责：

- 个性化主聊天对话
- 展示个性化能力概览
- 展示“本轮实际参考了哪些画像/记忆/计划/日志”
- 首屏信息位置上移，避免输入框被挤下去

它与普通 RAG 的最大区别：

- 不只是问答
- 还强调“个性化是否真的参与生成”

强相关非 Vue 文件：

- `src/stores/chat/personalized-rag-chat.ts`
- `src/api/personalized-rag.ts`
- `src/adapters/stream/chat-events.ts`
- `src/adapters/stream/openai-chunk.ts`

---

## 8. 个性化 RAG 子页

### `src/pages/personalized-rag/ProfilePage.vue`

作用：

- 用户画像页

当前主要负责：

- 结构化画像字段维护
- 自由文本补充
- 常用模板快速填充
- 画像完整度展示
- 对回答风格影响的预览说明

适合改这里的内容：

- “身份/专业/方向/目标/偏好”等画像字段
- 画像页的展示方式

---

### `src/pages/personalized-rag/MemoryPage.vue`

作用：

- 记忆管理页

当前最新职责：

- 候选记忆与正式记忆统一管理
- 按分类筛选
- 启用/停用
- 置顶
- 编辑 / 删除 / 确认
- 查看来源历史消息

注意：

- 原先“历史子页”的核心能力已经并入这里
- 现在是“记忆列表 + 对应来源回溯”一体化页面

当前页面可查看的来源信息包括：

- 来源会话
- 用户提问
- assistant 回答
- 同一来源消息提炼出的其他记忆

如果你要继续做“从消息提炼记忆”，这里也是最核心的改动位置。

---

### `src/pages/personalized-rag/PlanPage.vue`

作用：

- 计划管理页
- 已经把工作日志并入同页

当前最新结构是上下流程，不再左右分栏：

1. 计划列表
2. 任务建议与计划摘要（可折叠）
3. 编辑计划
4. 子任务拆解（可折叠）
5. 工作日志（可折叠）

适合改这里的内容：

- 计划卡片
- 子任务列表
- 日志录入
- 计划摘要和任务建议

---

### `src/pages/personalized-rag/HistoryPage.vue`

当前状态：

- 不再作为主要独立页面使用
- 路由层面已转向记忆页的整合方案

作用说明：

- 现在更多是兼容旧入口或过渡逻辑
- 主要历史回溯能力已经由 `MemoryPage.vue` 承接

---

### `src/pages/personalized-rag/WorklogPage.vue`

当前状态：

- 过渡页
- 工作日志主能力已经并入 `PlanPage.vue`

保留意义：

- 兼容旧路径
- 提示用户当前工作日志已迁入计划管理页

---

### `src/pages/personalized-rag/PlaceholderSubPage.vue`

作用：

- 占位页/过渡页

如果后续已经不再引用，可以考虑清理；如果仍保留，则主要用于未完成子页或路由占位。

---

## 9. 管理页面

### `src/pages/knowledge-base/KnowledgeBasePage.vue`

作用：

- 知识库管理页

当前主要负责：

- 选择或新建知识库
- 上传知识文件
- 编辑知识库介绍
- 文件处理配置（可折叠）
- 图谱处理配置（可折叠）
- 构建/更新图谱索引
- 刷新图谱预览/三元组
- 文件列表分页表格
- 双击文件查看“文件内文档列表”
- 文件内文档内容编辑/删除
- 图谱预览弹窗与交互式图可视化

如果知识库页有任何复杂交互问题，基本都优先看这个文件。

---

### `src/pages/mcp/McpManagementPage.vue`

作用：

- MCP 管理页

当前主要负责：

- 通用设置（可折叠）
- 使用说明（可折叠）
- 已启用连接器
- 未启用连接器
- 添加新连接器
- 空状态长条卡片

---

### `src/pages/history/ConversationHistoryPage.vue`

作用：

- 总历史记录页

当前主要负责：

- 汇总三种对话的所有历史会话
- 分成三个可折叠区块：
  - 多功能对话
  - RAG 对话
  - 个性化 RAG
- 双击会话跳回对应对话页
- 搜索、展开/收起、重命名、删除、复制标题等常用历史管理功能

---

## 10. 出问题时先看哪个文件

### 10.1 整体布局问题

优先看：

- `src/components/layout/AppShell.vue`
- `src/components/layout/AppSidebar.vue`
- `src/components/layout/AppHeader.vue`

---

### 10.2 聊天消息样式问题

优先看：

- `src/components/chat/ChatPageLayout.vue`
- `src/components/chat/MessageItem.vue`
- `src/components/chat/ChatComposer.vue`
- `src/components/common/MarkdownRenderer.vue`

---

### 10.3 个性化主聊展示问题

优先看：

- `src/pages/personalized-rag/PersonalizedRagPage.vue`
- `src/components/settings/PersonalizedSettingsPanel.vue`
- `src/components/personalized/PersonalizationContextBoard.vue`
- `src/stores/chat/personalized-rag-chat.ts`

---

### 10.4 个性化子页布局问题

优先看：

- `src/components/personalized/PersonalizedSubpageLayout.vue`

---

### 10.5 记忆与来源回溯问题

优先看：

- `src/pages/personalized-rag/MemoryPage.vue`
- `src/api/personalized-admin.ts`

---

### 10.6 计划、子任务、工作日志问题

优先看：

- `src/pages/personalized-rag/PlanPage.vue`
- `src/api/personalized-admin.ts`

---

### 10.7 知识库页文件表、图谱预览、图可视化问题

优先看：

- `src/pages/knowledge-base/KnowledgeBasePage.vue`
- `src/api/knowledge-base-admin.ts`

---

### 10.8 MCP 管理页连接器问题

优先看：

- `src/pages/mcp/McpManagementPage.vue`
- `src/api/mcp-admin.ts`

---

## 11. 强相关但不是 Vue 的文件

下面这些虽然不是 `.vue`，但与页面绑定很紧：

### 路由

- `src/router/index.ts`

作用：

- 管理所有页面入口
- 个性化历史页是否重定向到记忆页，也在这里定义

---

### 导航配置

- `src/config/navigation.ts`

作用：

- 左侧主导航与个性化子导航配置

---

### 聊天 store

- `src/stores/chat/multi-chat.ts`
- `src/stores/chat/rag-chat.ts`
- `src/stores/chat/personalized-rag-chat.ts`

作用：

- 各聊天页的消息状态、发送逻辑、流式更新、引用数据处理

---

### 个性化管理 API

- `src/api/personalized-admin.ts`
- `src/api/personalized-rag.ts`

作用：

- 画像、记忆、计划、子任务、日志、来源回溯、个性化问答

---

### 知识库管理 API

- `src/api/knowledge-base-admin.ts`

作用：

- 知识库文件列表、文档列表、图谱预览、更新、删除等

---

### 流式适配层

- `src/adapters/stream/multi-chat.ts`
- `src/adapters/stream/chat-events.ts`
- `src/adapters/stream/openai-chunk.ts`

作用：

- 解析后端流式 chunk
- 将 tool events、personalization refs、candidate memories 等信息映射到前端消息结构

---

## 12. 当前个性化 RAG 的最终理解

如果只看页面职责，当前个性化 RAG 已经可以理解为 4 个核心页面：

1. `主聊`
   - `PersonalizedRagPage.vue`
   - 展示回答时到底参考了哪些个性化信息

2. `画像`
   - `ProfilePage.vue`
   - 管理长期稳定背景与偏好

3. `记忆`
   - `MemoryPage.vue`
   - 管理已提炼的高价值记忆，并查看其历史来源

4. `计划`
   - `PlanPage.vue`
   - 管理当前任务、子任务、工作日志与任务建议

这也是后续继续优化个性化模块时，最值得优先维护的四个页面。


<div class="overflow-hidden rounded-[22px] border border-slate-200 bg-gradient-to-br from-slate-50 to-white">
                      <svg
                        ref="graphSvgRef"
                        viewBox="0 0 800 560"
                        class="h-[34rem] w-full touch-none"
                        @pointerdown.self="startGraphPan($event)"
                        @pointermove="moveGraphDrag"
                        @pointerup="endGraphDrag"
                        @pointerleave="endGraphDrag"
                        @pointercancel="endGraphDrag"
                      >
                        <g :transform="graphViewportTransform">
                          <line
                            v-for="(link, index) in graphViewData.links"
                            :key="`${link.sourceX}-${link.targetX}-${index}`"
                            :x1="link.sourceX"
                            :y1="link.sourceY"
                            :x2="link.targetX"
                            :y2="link.targetY"
                            stroke="#cbd5e1"
                            stroke-width="2"
                          />
                          <text
                            v-for="(link, index) in graphViewData.links"
                            :key="`label-${index}`"
                            :x="(link.sourceX + link.targetX) / 2"
                            :y="(link.sourceY + link.targetY) / 2 - 6"
                            text-anchor="middle"
                            font-size="11"
                            fill="#64748b"
                          >
                            {{ link.predicate }}
                          </text>
                          <g
                            v-for="node in graphViewData.nodes"
                            :key="node.id"
                            class="cursor-grab active:cursor-grabbing"
                            @pointerdown.stop.prevent="startGraphDrag(node.id, $event)"
                            @dblclick.stop="handleGraphNodeDoubleClick(node)"
                          >
                            <circle
                              :cx="node.x"
                              :cy="node.y"
                              :r="node.type === 'center' ? 42 : node.type === 'entity' ? (node.order === 2 ? 24 : 28) : 18"
                              :fill="node.type === 'center' ? '#f87171' : node.type === 'entity' ? '#f9a8d4' : '#93c5fd'"
                              :stroke="node.type === 'center' ? '#ef4444' : node.type === 'entity' ? '#ec4899' : '#3b82f6'"
                              stroke-width="2"
                            />
                            <text :x="node.x" :y="node.y + (node.type === 'chunk' ? 28 : 48)" text-anchor="middle" font-size="12" fill="#0f172a">
                              {{ node.label }}
                            </text>
                            <text v-if="node.subtitle && node.type !== 'chunk'" :x="node.x" :y="node.y + 44" text-anchor="middle" font-size="10" fill="#64748b">
                              {{ node.subtitle }}
                            </text>
                          </g>
                        </g>
                      </svg>
                    </div>
const graphSvgRef = ref<SVGSVGElement | null>(null)
const graphPreviewOpen = ref(false)
const graphPreviewView = ref<'chunks' | 'entities' | 'relations' | 'triples' | 'graph'>('chunks')
const graphPreviewShowInternalIds = ref(false)
const graphFocusEntity = ref('')
const graphRelatedLimit = ref(8)
const graphMentionLimit = ref(10)
const graphLayoutNodes = ref<GraphLayoutNode[]>([])
const graphLayoutLinks = ref<GraphLayoutLink[]>([])
const graphDraggingNodeId = ref('')
const graphPanDragging = ref(false)
const graphPendingNodeId = ref('')
const graphPointerMoved = ref(false)
const graphCenterAnchor = reactive({ x: 400, y: 220 })
const graphViewport = reactive({ x: 0, y: 0 })
const graphPointerStart = reactive({ x: 0, y: 0 })
const graphNodeDragOffset = reactive({ x: 0, y: 0 })
const graphViewportDragStart = reactive({ x: 0, y: 0 })

interface GraphLinkView {
  sourceX: number
  sourceY: number
  targetX: number
  targetY: number
  predicate: string
}

interface GraphLayoutNode extends GraphNodeView {
  vx: number
  vy: number
  fx: number | null
  fy: number | null
}

const graphSimulationFrame = ref<number | null>(null)

const stopGraphSimulation = () => {
  if (graphSimulationFrame.value !== null) {
    cancelAnimationFrame(graphSimulationFrame.value)
    graphSimulationFrame.value = null
  }
}

const graphViewportTransform = computed(() => `translate(${graphViewport.x} ${graphViewport.y})`)

const createGraphInitialPosition = (node: GraphNodeView, index: number, total: number) => {
  if (node.type === 'center') return { x: graphCenterAnchor.x, y: graphCenterAnchor.y }
  if (node.type === 'entity') {
    const radius = node.order === 2 ? 280 : 190
    const angle = (Math.PI * 2 * index) / Math.max(total, 1) - Math.PI / 2
    return {
      x: graphCenterAnchor.x + Math.cos(angle) * radius,
      y: graphCenterAnchor.y + 20 + Math.sin(angle) * (node.order === 2 ? 160 : 120),
    }
  }
  const chunkIndex = index
  const column = chunkIndex % 3
  const row = Math.floor(chunkIndex / 3)
  return { x: 190 + column * 210, y: graphCenterAnchor.y + 185 + row * 92 }
}

const rebuildGraphLayout = () => {
  stopGraphSimulation()
  const structure = graphStructure.value
  const entityNodes = structure.nodes.filter((node) => node.type === 'entity')
  const chunkNodes = structure.nodes.filter((node) => node.type === 'chunk')
  graphLayoutNodes.value = structure.nodes.map((node) => {
    const pool = node.type === 'entity' ? entityNodes : node.type === 'chunk' ? chunkNodes : [node]
    const index = pool.findIndex((item) => item.id === node.id)
    const { x, y } = createGraphInitialPosition(node, Math.max(index, 0), pool.length)
    return {
      ...node,
      x,
      y,
      vx: 0,
      vy: 0,
      fx: node.type === 'center' ? graphCenterAnchor.x : null,
      fy: node.type === 'center' ? graphCenterAnchor.y : null,
    }
  })
  graphLayoutLinks.value = structure.links
  startGraphSimulation(0.9)
}

const startGraphSimulation = (initialAlpha = 0.8) => {
  stopGraphSimulation()
  let alpha = initialAlpha

  const tick = () => {
    const nodes = graphLayoutNodes.value
    if (!nodes.length) {
      stopGraphSimulation()
      return
    }

    const nodeMap = new Map(nodes.map((node) => [node.id, node]))
    const centerNode = nodes.find((node) => node.type === 'center')

    for (let i = 0; i < nodes.length; i += 1) {
      const a = nodes[i]
      for (let j = i + 1; j < nodes.length; j += 1) {
        const b = nodes[j]
        let dx = b.x - a.x
        let dy = b.y - a.y
        let dist2 = dx * dx + dy * dy
        if (dist2 < 0.01) {
          dx = (Math.random() - 0.5) * 2
          dy = (Math.random() - 0.5) * 2
          dist2 = dx * dx + dy * dy
        }
        const force = (a.type === 'chunk' || b.type === 'chunk' ? 2800 : 6800) / dist2
        const dist = Math.sqrt(dist2)
        const fx = (dx / dist) * force
        const fy = (dy / dist) * force
        if (a.fx === null) {
          a.vx -= fx
          a.vy -= fy
        }
        if (b.fx === null) {
          b.vx += fx
          b.vy += fy
        }
      }
    }

    graphLayoutLinks.value.forEach((link) => {
      const source = nodeMap.get(link.sourceId)
      const target = nodeMap.get(link.targetId)
      if (!source || !target) return
      const dx = target.x - source.x
      const dy = target.y - source.y
      const dist = Math.max(1, Math.sqrt(dx * dx + dy * dy))
      const desired = target.type === 'chunk' ? 155 : target.order === 2 ? 170 : 135
      const spring = (dist - desired) * 0.012 * alpha
      const fx = (dx / dist) * spring
      const fy = (dy / dist) * spring
      if (source.fx === null) {
        source.vx += fx
        source.vy += fy
      }
      if (target.fx === null) {
        target.vx -= fx
        target.vy -= fy
      }
    })

    nodes.forEach((node) => {
      if (node.type === 'center' && centerNode) {
        node.fx = graphCenterAnchor.x
        node.fy = graphCenterAnchor.y
      }
      if (node.fx === null) {
        const targetY =
          node.type === 'chunk'
            ? graphCenterAnchor.y + 165
            : node.order === 2
              ? graphCenterAnchor.y + 5
              : graphCenterAnchor.y - 25
        node.vx += (graphCenterAnchor.x - node.x) * (node.type === 'chunk' ? 0.0008 : 0.0015) * alpha
        node.vy += (targetY - node.y) * 0.002 * alpha
      }
    })

    nodes.forEach((node) => {
      if (node.fx !== null && node.fy !== null) {
        node.x = node.fx
        node.y = node.fy
        node.vx = 0
        node.vy = 0
        return
      }
      node.vx *= 0.84
      node.vy *= 0.84
      node.x = Math.min(760, Math.max(40, node.x + node.vx))
      node.y = Math.min(520, Math.max(40, node.y + node.vy))
    })

    alpha *= 0.97
    if (alpha > 0.025 || graphDraggingNodeId.value) {
      graphSimulationFrame.value = requestAnimationFrame(tick)
    } else {
      graphSimulationFrame.value = null
    }
  }

  graphSimulationFrame.value = requestAnimationFrame(tick)
}

const graphViewData = computed(() => {
  const nodeMap = new Map(graphLayoutNodes.value.map((node) => [node.id, node]))
  const links: GraphLinkView[] = graphLayoutLinks.value
    .map((link) => {
      const source = nodeMap.get(link.sourceId)
      const target = nodeMap.get(link.targetId)
      if (!source || !target) return null
      return {
        sourceX: source.x,
        sourceY: source.y,
        targetX: target.x,
        targetY: target.y,
        predicate: link.predicate,
      }
    })
    .filter((item): item is GraphLinkView => Boolean(item))

  return { nodes: graphLayoutNodes.value, links }
})

const resolveSvgPoint = (event: PointerEvent) => {
  const svg = graphSvgRef.value
  if (!svg) return { x: 0, y: 0 }
  const rect = svg.getBoundingClientRect()
  const x = ((event.clientX - rect.left) / rect.width) * 800 - graphViewport.x
  const y = ((event.clientY - rect.top) / rect.height) * 560 - graphViewport.y
  return { x, y }
}

const startGraphDrag = (nodeId: string, event: PointerEvent) => {
  const node = graphLayoutNodes.value.find((item) => item.id === nodeId)
  if (!node) return
  const point = resolveSvgPoint(event)
  graphPendingNodeId.value = nodeId
  graphPointerMoved.value = false
  graphPointerStart.x = point.x
  graphPointerStart.y = point.y
  graphNodeDragOffset.x = node.x - point.x
  graphNodeDragOffset.y = node.y - point.y
}

const startGraphPan = (event: PointerEvent) => {
  graphPanDragging.value = true
  graphPointerMoved.value = false
  graphPointerStart.x = event.clientX
  graphPointerStart.y = event.clientY
  graphViewportDragStart.x = graphViewport.x
  graphViewportDragStart.y = graphViewport.y
}

const moveGraphDrag = (event: PointerEvent) => {
  if (graphPanDragging.value) {
    const dx = event.clientX - graphPointerStart.x
    const dy = event.clientY - graphPointerStart.y
    if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
      graphPointerMoved.value = true
    }
    graphViewport.x = graphViewportDragStart.x + dx
    graphViewport.y = graphViewportDragStart.y + dy
    return
  }

  const activeNodeId = graphDraggingNodeId.value || graphPendingNodeId.value
  if (!activeNodeId) return
  const node = graphLayoutNodes.value.find((item) => item.id === activeNodeId)
  if (!node) return
  const point = resolveSvgPoint(event)

  if (!graphDraggingNodeId.value) {
    const distance = Math.hypot(point.x - graphPointerStart.x, point.y - graphPointerStart.y)
    if (distance < 6) return
    graphDraggingNodeId.value = activeNodeId
    graphPendingNodeId.value = ''
    graphPointerMoved.value = true
    startGraphSimulation(0.22)
  }

  const nextX = point.x + graphNodeDragOffset.x
  const nextY = point.y + graphNodeDragOffset.y
  node.fx = nextX
  node.fy = nextY
  node.x = nextX
  node.y = nextY
  node.vx = 0
  node.vy = 0
  if (node.type === 'center') {
    graphCenterAnchor.x = nextX
    graphCenterAnchor.y = nextY
  }
  if (graphSimulationFrame.value === null) {
    startGraphSimulation(0.12)
  }
}

const endGraphDrag = () => {
  if (graphPanDragging.value) {
    graphPanDragging.value = false
  }
  if (graphDraggingNodeId.value) {
    const node = graphLayoutNodes.value.find((item) => item.id === graphDraggingNodeId.value)
    if (node && node.type !== 'center') {
      node.fx = null
      node.fy = null
    }
    graphDraggingNodeId.value = ''
    startGraphSimulation(0.45)
  }
  graphPendingNodeId.value = ''
  graphPointerMoved.value = false
}

