# Langchain ChatRAG Vue 重写实施计划

## 目标

将当前 `chatchat-server` 的 Streamlit WebUI 重写为 `Vue 3 + Tailwind CSS + Pinia + Vue Router` 的现代化前端，整体风格参考 `ChatGPT / Gemini`，仅实现 `Light Mode`。

设计方向：

- 侧边栏 + 主聊天区的清晰布局
- 轻量玻璃感、柔和阴影、浅色渐变
- 非盒状聊天气泡，强调留白与阅读感
- 底部智能输入条，支持文件/图片上传
- 支持 Markdown、LaTeX、代码高亮、流式输出
- 支持 RAG 来源卡片、Agent 工具状态、个性化 RAG 元信息

配套规划文档：

- [Vue重写清单](../docs/Vue重写清单.md)
- [对话接口与流式协议](../docs/对话接口与流式协议.md)
- [Vue前端模块拆分与目录设计](../docs/Vue前端模块拆分与目录设计.md)

## 当前项目现状

当前 `langchain_chatRAG` 还是 Vite 默认项目：

- 只有 `vue`
- 没有路由
- 没有状态管理
- 没有 Tailwind
- 没有 Markdown、LaTeX、代码高亮
- 没有图标库
- 没有任何业务目录结构

这意味着需要先做完整的前端底座，再逐步接入业务功能。

## 分模块实施顺序

### 模块 1：工程底座与设计系统

目标：

- 建立目录结构
- 接入 Router / Pinia / Tailwind
- 建立全局布局和主题变量
- 落地 Gemini 风格首页骨架

范围：

- `src/router`
- `src/stores`
- `src/components/layout`
- `src/components/common`
- `src/styles` 或 Tailwind 全局样式
- `App.vue`
- 主侧边栏导航
- 基础空页面占位

交付结果：

- 可运行的整体应用壳
- 左侧导航和主区域布局稳定
- 风格与概念图一致

完成后暂停，询问是否继续。

### 模块 2：聊天基础设施与共享组件

目标：

- 建立所有聊天页都复用的基础能力

范围：

- 会话管理组件
- 聊天消息列表
- 消息项渲染
- Markdown 渲染
- KaTeX 公式渲染
- 代码高亮
- 智能输入条
- 文件/图片上传 UI
- 模型配置弹窗壳
- SSE/流式适配基础层

交付结果：

- 在无真实业务联调前，先用 mock 数据跑通完整聊天体验

完成后暂停，询问是否继续。

### 模块 3：多功能对话重写

目标：

- 完整替换当前“多功能对话”页

范围：

- `/v1/chat/completions`
- `/chat/chat/completions`
- `/tools`
- 工具设置
- Agent 状态
- 工具调用卡片
- 图片输入/展示
- 引用资料与证据映射
- 会话管理

交付结果：

- 多功能对话可直接联调现有后端

完成后暂停，询问是否继续。

### 模块 4：RAG 对话重写

目标：

- 完整替换当前 RAG 对话页

范围：

- 知识库模式
- 临时文件模式
- 搜索引擎模式
- `upload_temp_docs`
- RAG 设置面板
- 来源引用卡片
- 证据映射表
- 会话管理

交付结果：

- RAG 主流程完全可用

完成后暂停，询问是否继续。

### 模块 5：个性化 RAG 重写

目标：

- 完整替换个性化 RAG 主聊天页和核心关联页

范围：

- 个性化主聊天页
- `personalization_refs`
- `memory_candidate_id`
- 历史会话
- 画像基础读取与更新

交付结果：

- 个性化 RAG 主路径可用

完成后暂停，询问是否继续。

### 模块 6：知识库管理重写

目标：

- 重写知识库管理页面

范围：

- 知识库 CRUD
- 文档上传/删除/更新
- 向量库重建
- 图谱配置与图谱预览

交付结果：

- 知识库管理主流程可用

完成后暂停，询问是否继续。

### 模块 7：MCP 管理与整体收尾

目标：

- 重写 MCP 管理页并补全全局体验

范围：

- MCP Profile
- Connections 管理
- 错误态
- 空态
- 加载态
- 响应式与细节动效
- 最终联调和构建检查

交付结果：

- Vue 前端达到可替代原 WebUI 的程度

完成后暂停，询问是否继续。

## 需要补装的依赖

你需要先在 `langchain_chatRAG` 项目里安装这些依赖，我再开始写模块 1。

### 运行时依赖

```bash
npm install vue-router pinia lucide-vue-next markdown-it markdown-it-attrs markdown-it-task-lists highlight.js katex markdown-it-katex @vueuse/core @vueuse/motion clsx
```

### 开发依赖

```bash
npm install -D tailwindcss @tailwindcss/vite
```

## 说明

这次不会一口气把整套前端全部推到底。  
按你的要求，我会严格按“大模块”推进：

1. 做完一个大模块
2. 告诉你已完成范围
3. 等你确认“继续”
4. 再进入下一个模块

这样即使额度中断，也不会影响整体连续性。
