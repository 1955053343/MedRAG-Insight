import {
  BookCopy,
  Boxes,
  BrainCircuit,
  LayoutGrid,
  MessageSquareText,
  Route,
  Sparkles,
  UserRound,
} from 'lucide-vue-next'
import type { Component } from 'vue'

export interface NavItem {
  label: string
  to: string
  description: string
  icon: Component
}

export interface SessionPreview {
  id: string
  title: string
  subtitle: string
}

export const primaryNavItems: NavItem[] = [
  {
    label: '多功能对话',
    to: '/chat',
    description: 'Agent / 工具 / 图片',
    icon: Sparkles,
  },
  {
    label: 'RAG 对话',
    to: '/rag',
    description: '知识库 / 临时文件 / 搜索',
    icon: MessageSquareText,
  },
  {
    label: '个性化 RAG 对话',
    to: '/personalized-rag',
    description: '画像 / 记忆 / 计划联动',
    icon: BrainCircuit,
  },
  {
    label: '知识库管理',
    to: '/knowledge-base',
    description: '文档、图谱与重建任务',
    icon: BookCopy,
  },
  {
    label: 'MCP 管理',
    to: '/mcp',
    description: 'Profile 与连接治理',
    icon: Boxes,
  },
]

export const personalizedNavItems: NavItem[] = [
  {
    label: '画像',
    to: '/personalized-rag/profile',
    description: '长期身份、目标与偏好',
    icon: UserRound,
  },
  {
    label: '记忆',
    to: '/personalized-rag/memory',
    description: '记忆列表与来源消息',
    icon: LayoutGrid,
  },
  {
    label: '计划',
    to: '/personalized-rag/plan',
    description: '计划、子任务与工作日志',
    icon: Route,
  },
]

export const sessionPreviewByRoute: Record<string, SessionPreview[]> = {
  '/chat': [
    { id: 'mc-1', title: '模型调试与工具选用', subtitle: '默认会话' },
    { id: 'mc-2', title: '查询 Git 提交记录', subtitle: '昨天更新' },
    { id: 'mc-3', title: '图片输入链路排查', subtitle: '保留草稿' },
  ],
  '/rag': [
    { id: 'rag-1', title: 'RAG 系统优化策略', subtitle: '知识库模式' },
    { id: 'rag-2', title: '临时文档证据链', subtitle: '上传文件' },
    { id: 'rag-3', title: '检索阈值实验', subtitle: '搜索引擎模式' },
  ],
  '/personalized-rag': [
    { id: 'pr-1', title: '个性化回答系统设计', subtitle: '主会话' },
    { id: 'pr-2', title: '用户画像补全方案', subtitle: '记忆候选' },
    { id: 'pr-3', title: '计划与工作日志联动', subtitle: '研发草案' },
  ],
}
