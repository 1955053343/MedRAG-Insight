# Medical RAG Upgrade Runbook医疗RAG升级操作手册

## 1) Message Table Migration消息表迁移

`message.query` and `message.response` are now `Text`.

Run once:

```bash
python -m chatchat.server.db.migrations.migrate_message_text_columns
```

The script is idempotent. If already migrated, it exits with skip info.
`message.query` 和 `message.response` 现在是 `Text` 类型。

运行一次：

```bash
python -m chatchat.server.db.migrations.migrate_message_text_columns
```

该脚本是幂等的。如果已经迁移，它会带着跳过信息退出。

## 2) Start Neo4j (Docker)

```bash
cd deploy/neo4j
docker compose up -d
```

Default account from compose:来自撰写的默认账户：

- user: `neo4j`
- password: `chatchat123`

## 3) Build Graph Data From Knowledge Base

Set environment variables first:

```bash
set NEO4J_URI=bolt://127.0.0.1:7687
set NEO4J_USER=neo4j
set NEO4J_PASSWORD=chatchat123
set NEO4J_DATABASE=neo4j
```

Then build:

```bash
python scripts/build_neo4j_graph.py --kb-name your_kb_name --clear-existing
```

## 4) Run Offline Evaluation

Prepare a JSONL evaluation set with fields:

- `question`
- `gold_answer`
- `gold_evidence_ids`
- `type`
## 4) 运行离线评估

准备一个包含以下字段的 JSONL 评估集：

- `question`（问题）
- `gold_answer`（标准答案）
- `gold_evidence_ids`（标准证据ID）
- `type`（类型）

运行：
Run:

```bash
python scripts/eval_rag_pipeline.py \
  --api-base http://127.0.0.1:7861 \
  --kb-name your_kb_name \
  --eval-set docs/eval/cmedqa2_eval_200.jsonl \
  --output-dir outputs/eval
```

Outputs:

- `outputs/eval/rag_eval_details.csv`
- `outputs/eval/rag_eval_summary.csv`
- `outputs/eval/rag_eval_report.md`



**今天改动总结（可直接写进开发日志）**

**1. 核心功能改动（后端）**
1. 统一检索引擎已落地：支持 `dense / hybrid / hybrid_graph`、BM25 缓存、重排、trace 输出。  
代码：[retrieval_engine.py](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/retrieval_engine.py#L23)、[retrieve_documents](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/retrieval_engine.py#L325)、[_get_cached_bm25_bundle](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/retrieval_engine.py#L103)、[_apply_rerank](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/retrieval_engine.py#L263)。
2. GraphRAG 在线检索已接入 Neo4j，且新增按 `kb_name` 过滤，避免跨库串检。  
代码：[graph_retriever.py](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/graph_retriever.py#L23)、[retrieve(..., kb_name)](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/graph_retriever.py#L81)。
3. 主检索 API 已扩参并走统一引擎。  
代码：[search_docs](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/kb_doc_api.py#L53)（`retrieval_mode/candidate_k/enable_graph/enable_rerank/return_retrieval_trace` 在 [L69-L110](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/kb_doc_api.py#L69)）。
4. 主聊天链路 `kb_chat` 已接入这些参数，并可回传 `retrieval_trace`。  
代码：[kb_chat](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/chat/kb_chat.py#L30)、参数 [L61-L79](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/chat/kb_chat.py#L61)、trace 注入输出 [L117-L119](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/chat/kb_chat.py#L117)。
5. OpenAI 兼容入口 `kb_routes` 已透传新增参数。  
代码：[kb_chat_endpoint](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/api_server/kb_routes.py#L38)、参数透传 [L64-L72](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/api_server/kb_routes.py#L64)。
6. 检索返回结构补充多路分数字段。  
代码：[kb_document_model.py](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/model/kb_document_model.py#L4)（`dense/sparse/graph/rerank/final` 在 [L11-L15](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/model/kb_document_model.py#L11)）。
7. 消息表字段从 `String(4096)` 升级到 `Text`。  
代码：[message_model.py](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/db/models/message_model.py#L1)、字段 [L15-L16](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/db/models/message_model.py#L15)。
8. 迁移脚本已支持独立运行（不再依赖 `chatchat.settings`），支持 `--db-uri`。  
代码：[migrate_message_text_columns.py](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/db/migrations/migrate_message_text_columns.py#L100)、参数 [L123-L141](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/db/migrations/migrate_message_text_columns.py#L123)。

**2. 工程脚本与文档**
1. Neo4j 离线构图脚本（实体抽取、Chunk/Entity/RELATED 写入）已新增。  
代码：[build_neo4j_graph.py](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/scripts/build_neo4j_graph.py#L126)。
2. 离线自动评测流水线已新增（四组对比 + CSV + Markdown 报告）。  
代码：[eval_rag_pipeline.py](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/scripts/eval_rag_pipeline.py#L18)、主流程 [L265](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/scripts/eval_rag_pipeline.py#L265)、输出文件 [L376-L378](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/scripts/eval_rag_pipeline.py#L376)。
3. Neo4j Docker 方案（可选）已给出。  
文件：[deploy/neo4j/docker-compose.yml](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/deploy/neo4j/docker-compose.yml#L1)。
4. 运行手册与评测集模板已新增。  
文件：[rag_medical_upgrade_runbook.md](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/docs/rag_medical_upgrade_runbook.md#L1)、[docs/eval/README.md](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/docs/eval/README.md#L1)、[cmedqa2_eval_template.jsonl](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/docs/eval/cmedqa2_eval_template.jsonl#L1)。

**3. 用户使用变化**
1. 你现在可在检索/聊天请求里直接控制：`retrieval_mode, candidate_k, enable_graph, graph_hops, enable_rerank, rerank_top_n, return_retrieval_trace`。  
2. DB 迁移命令变为可独立跑：  
`python -m chatchat.server.db.migrations.migrate_message_text_columns --db-uri "..."`
3. 新增构图命令：  
`poetry run python scripts/build_neo4j_graph.py --kb-name <已有KB名> --clear-existing`
4. 新增评测命令：  
`python scripts/eval_rag_pipeline.py --api-base ... --kb-name ... --eval-set ... --output-dir ...`

**4. 页面展示变化**
1. 今天没有改动页面布局/组件样式（无可见 UI 样式变化）。  
2. 交互层面的变化是：当你开启 `return_retrieval_trace=true` 时，接口响应会多 `retrieval_trace` 字段；默认不影响现有页面显示。

#  4.14
**今日优化总结（按当前工作区状态）**

1. 统一增强了 RAG 接口参数（检索/重排/图检索/证据约束）。
- 入口参数透传已在 [kb_routes.py:67](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/api_server/kb_routes.py:67)。
- `search_docs` 支持 `retrieval_mode/candidate_k/enable_graph/graph_hops/enable_rerank/rerank_top_n/return_retrieval_trace`，在 [kb_doc_api.py:67](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/kb_doc_api.py:67)。

2. 新增了统一检索引擎（Dense/Hybrid/Hybrid+Graph + Rerank）。
- 核心实现： [retrieval_engine.py](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/retrieval_engine.py)。
- 包含 BM25 缓存、分数归一与融合、重排接入。

3. 落地了 GraphRAG 的构建与检索能力。
- 构图与预览： [graph_builder.py](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/graph_builder.py)。
- 图检索器： [graph_retriever.py](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/graph_retriever.py)。
- API：图配置推荐/构建/预览在 [kb_doc_api.py:529](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/knowledge_base/kb_doc_api.py:529)。

4. 知识库页面新增“图谱处理配置 + 图谱预览”完整交互。
- 图谱切分、停用词/模板词、共现阈值、窗口、批大小等可配。
- “构建/更新图谱索引”“刷新图谱预览/三元组”已接入。
- 页面代码在 [knowledge_base.py:279](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/knowledge_base/knowledge_base.py:279)。

5. RAG 对话页侧边栏已按你要求调整。
- 顺序是：`请选择知识库 -> 仅返回检索结果/启用证据约束 -> 历史对话轮数`。
- 代码在 [kb_chat.py:109](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/webui_pages/kb_chat.py:109)。

6. 证据约束功能接入主链路（当前是你要求的“第一版风格”）。
- 提示词要求回答末尾附 `conclusion_evidence_map` JSON。
- 代码在 [server/chat/kb_chat.py:30](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/chat/kb_chat.py:30)。

7. 你刚才指定的运行策略已落实。
- `_format_answer_from_mapping` 保留但不在主链路调用（流式/非流式都不调用）。
- 全部回答强制走流式路径： [server/chat/kb_chat.py:294](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/chat/kb_chat.py:294)。

8. 数据库字段扩容与迁移已完成代码层改造。
- `query/response` 从长度受限改为 `Text`： [message_model.py:15](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/db/models/message_model.py:15)。
- 迁移脚本： [migrate_message_text_columns.py](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/chatchat/server/db/migrations/migrate_message_text_columns.py)。

9. 自动评测流水线已补齐脚本。
- 评测脚本： [eval_rag_pipeline.py](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/scripts/eval_rag_pipeline.py)。
- 指标含 `Recall@k / MRR / nDCG / evidence hit / hallucination / latency avg/P95`。

10. 依赖与工程配套已补充。
- 新增依赖如 `neo4j`、`jieba`： [pyproject.toml:33](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/pyproject.toml:33)。
- Neo4j 构图脚本： [build_neo4j_graph.py](F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/scripts/build_neo4j_graph.py)。

如果你要，我下一步可以给你一份“论文可直接引用”的版本：按“改动点 -> 实验指标 -> 页面截图点位 -> 验收结论”输出。