import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    redirect: '/chat',
  },
  {
    path: '/chat',
    name: 'multi-chat',
    component: () => import('@/pages/chat/MultiChatPage.vue'),
    meta: {
      title: '多功能对话',
      description: '普通聊天、Agent 工具调用和多模态入口会统一收敛到这里。',
    },
  },
  {
    path: '/rag',
    name: 'rag-chat',
    component: () => import('@/pages/rag/RagChatPage.vue'),
    meta: {
      title: 'RAG 对话',
      description: '本地知识库、临时文件和搜索引擎模式共用这一条主链路。',
    },
  },
  {
    path: '/personalized-rag',
    name: 'personalized-rag',
    component: () => import('@/pages/personalized-rag/PersonalizedRagPage.vue'),
    meta: {
      title: '个性化 RAG 对话',
      description: '把画像、记忆、计划和工作日志纳入同一条问答链路。',
    },
  },
  {
    path: '/personalized-rag/profile',
    name: 'personalized-rag-profile',
    component: () => import('@/pages/personalized-rag/ProfilePage.vue'),
    meta: {
      title: '个性化画像',
      description: '管理用户画像、长期背景和表达偏好。',
    },
  },
  {
    path: '/personalized-rag/memory',
    name: 'personalized-rag-memory',
    component: () => import('@/pages/personalized-rag/MemoryPage.vue'),
    meta: {
      title: '个性化记忆',
      description: '管理候选记忆、正式记忆以及来源消息回溯。',
    },
  },
  {
    path: '/personalized-rag/history',
    name: 'personalized-rag-history',
    redirect: '/personalized-rag/memory',
    meta: {
      title: '个性化历史',
      description: '历史子页已并入记忆管理页。',
    },
  },
  {
    path: '/personalized-rag/plan',
    name: 'personalized-rag-plan',
    component: () => import('@/pages/personalized-rag/PlanPage.vue'),
    meta: {
      title: '个性化计划',
      description: '展示主计划、子任务和工作日志。',
    },
  },
  {
    path: '/personalized-rag/worklog',
    name: 'personalized-rag-worklog',
    component: () => import('@/pages/personalized-rag/WorklogPage.vue'),
    meta: {
      title: '个性化工作日志',
      description: '工作日志已并入计划管理页。',
    },
  },
  {
    path: '/knowledge-base',
    name: 'knowledge-base',
    component: () => import('@/pages/knowledge-base/KnowledgeBasePage.vue'),
    meta: {
      title: '知识库管理',
      description: '知识库、文档、向量重建和图谱能力会在这里集中管理。',
    },
  },
  {
    path: '/mcp',
    name: 'mcp',
    component: () => import('@/pages/mcp/McpManagementPage.vue'),
    meta: {
      title: 'MCP 管理',
      description: '管理 profile、连接、环境变量以及高级参数。',
    },
  },
  {
    path: '/history',
    name: 'conversation-history',
    component: () => import('@/pages/history/ConversationHistoryPage.vue'),
    meta: {
      title: '对话历史',
      description: '集中查看三类对话的全部历史记录，并支持双击跳转回对应会话。',
    },
  },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})
