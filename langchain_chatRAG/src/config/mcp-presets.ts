const WORKSPACE_ROOT = 'F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server'
const MATH_SERVER_PATH = `${WORKSPACE_ROOT}/tests/integration_tests/mcp_platform_tools/math_server.py`

export interface McpPreset {
  id: string
  title: string
  serverName: string
  category: string
  description: string
  transport: 'stdio' | 'sse'
  timeout: number
  cwd?: string | null
  command?: string
  args: string[]
  env: Record<string, string>
  config: Record<string, unknown>
  highlights: string[]
  recommended?: boolean
}

export const mcpPresets: McpPreset[] = [
  {
    id: 'math-local',
    title: 'Math Server（仓库内置）',
    serverName: 'math',
    category: '仓库自带示例',
    description: '直接复用项目内置的 MCP 数学服务脚本，适合先验证 MCP 注入、工具发现和 Agent 调用链路。',
    transport: 'stdio',
    timeout: 30,
    cwd: WORKSPACE_ROOT,
    command: 'python',
    args: [MATH_SERVER_PATH],
    env: {},
    config: {},
    highlights: ['仓库内已有脚本，无需另写服务', '可直接验证 add / multiply 两个工具', '最适合作为 MCP 联调基线'],
    recommended: true,
  },
  {
    id: 'weather',
    title: '天气查询（示例模板）',
    serverName: 'weather-server',
    category: '示例模板',
    description: '仅提供天气类 MCP 连接器配置示例。当前仓库内不包含对应 weather_server 实现，需要你自行提供可运行服务。',
    transport: 'stdio',
    timeout: 30,
    cwd: '',
    command: 'python',
    args: ['-m', 'weather_server'],
    env: {},
    config: {},
    highlights: ['仅作为模板示例', '需要你自己提供 weather_server 模块', '不建议拿它作为首个联调对象'],
  },
  {
    id: 'filesystem',
    title: '本地文件系统',
    serverName: 'filesystem-server',
    category: '文档与文件',
    description: '允许 Agent 读取指定工作目录下的文件，用于文档分析和项目检索。',
    transport: 'stdio',
    timeout: 45,
    cwd: WORKSPACE_ROOT,
    command: 'npx',
    args: ['-y', '@modelcontextprotocol/server-filesystem', '.'],
    env: {},
    config: {},
    highlights: ['适合项目分析', '便于知识文件浏览', '支持本地目录范围控制'],
    recommended: true,
  },
  {
    id: 'github',
    title: 'GitHub',
    serverName: 'github-server',
    category: '代码托管',
    description: '用于读取仓库、Issue、PR 与提交记录，适合开发协作场景。',
    transport: 'stdio',
    timeout: 45,
    cwd: '',
    command: 'npx',
    args: ['-y', '@modelcontextprotocol/server-github'],
    env: {
      GITHUB_TOKEN: '',
    },
    config: {},
    highlights: ['适合仓库问答', '支持 Issue / PR', '便于演示工程协作'],
  },
  {
    id: 'notion',
    title: 'Notion',
    serverName: 'notion-server',
    category: '知识协作',
    description: '用于读取和操作 Notion 文档，适合个人知识库和项目笔记场景。',
    transport: 'stdio',
    timeout: 45,
    cwd: '',
    command: 'npx',
    args: ['-y', '@modelcontextprotocol/server-notion'],
    env: {
      NOTION_API_KEY: '',
    },
    config: {},
    highlights: ['适合知识沉淀', '便于展示外部文档联动', '适合个性化知识接入'],
  },
  {
    id: 'slack',
    title: 'Slack',
    serverName: 'slack-server',
    category: '沟通协作',
    description: '用于读取频道消息与协作上下文，适合团队沟通分析。',
    transport: 'stdio',
    timeout: 45,
    cwd: '',
    command: 'npx',
    args: ['-y', '@modelcontextprotocol/server-slack'],
    env: {
      SLACK_BOT_TOKEN: '',
    },
    config: {},
    highlights: ['适合团队消息检索', '可结合任务计划', '适合展示跨平台协作'],
  },
  {
    id: 'sse-remote',
    title: '远程 SSE 服务',
    serverName: 'remote-mcp-server',
    category: '远程服务',
    description: '用于接入远程部署的 MCP SSE 服务，适合云端或网关场景。',
    transport: 'sse',
    timeout: 60,
    cwd: '',
    args: [],
    env: {},
    config: {
      url: 'http://127.0.0.1:8000/sse',
      headers: {},
    },
    highlights: ['适合远程网关', '支持云端部署', '更适合正式演示环境'],
  },
]
