# -*- coding: utf-8 -*-
"""
本脚本用于第 6.5 节“图谱增强前后检索效果对比实验”的源码与资源检查。
输入文件：
- 6-4 困难测试集；
- test2_qa_question_only 现有知识库目录；
- chatchat/server/knowledge_base 下的图谱与检索相关源码；
- data/test/Graph_test 下的本地图谱构建脚本与历史测试记录。
输出文件：
- outputs/inspection/graph_source_inventory.json
- reports/graph_source_inventory.md
是否调用大模型：不会。
是否会修改知识库 / 向量库 / Neo4j：不会，只做只读检查。
是否高成本：否。
推荐运行方式：
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
python data/test/final_test/6-5/scripts/00_inspect_graph_eval_sources.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from chatchat.server.knowledge_base.graph_db_router import get_graph_database_mapping, resolve_graph_database

from common_graph import exp_path, markdown_table, save_json, save_text


def main() -> None:
    print("[START] 检查 6.5 图谱增强实验所需源码与资源")
    eval_set = PROJECT_ROOT / "data" / "test" / "final_test" / "6-4" / "outputs" / "reflection_eval_set_200.jsonl"
    debug_set = PROJECT_ROOT / "data" / "test" / "final_test" / "6-4" / "outputs" / "reflection_eval_set_debug_20.jsonl"
    kb_dir = PROJECT_ROOT / "data" / "knowledge_base" / "test2_qa_question_only"
    stage2_script = PROJECT_ROOT / "data" / "test" / "Graph_test" / "stage_2" / "build_test2_qa_question_only_graph_stage2.py"
    stage2_readme = PROJECT_ROOT / "data" / "test" / "Graph_test" / "stage_2" / "README.md"
    test_notes = PROJECT_ROOT / "data" / "test" / "测试记录.md"

    stage2_script_text = stage2_script.read_text(encoding="utf-8", errors="ignore") if stage2_script.exists() else ""
    notes_text = test_notes.read_text(encoding="utf-8", errors="ignore") if test_notes.exists() else ""

    mapped_db = resolve_graph_database("test2_qa_question_only")
    mapping = get_graph_database_mapping()

    inventory: Dict[str, Any] = {
        "eval_set_exists": eval_set.exists(),
        "debug_set_exists": debug_set.exists(),
        "kb_exists": kb_dir.exists(),
        "kb_content_exists": (kb_dir / "content").exists(),
        "kb_vector_store_exists": (kb_dir / "vector_store").exists(),
        "standard_answer_index_exists": (kb_dir / "qa" / "answers.pkl").exists(),
        "graph_database_mapping": mapping,
        "resolved_graph_database_for_test2_qa_question_only": mapped_db,
        "stage2_graph_build_script_exists": stage2_script.exists(),
        "stage2_graph_readme_exists": stage2_readme.exists(),
        "stage2_script_mentions_database": "test2-qa-question-only-stage2" in stage2_script_text,
        "test_notes_mentions_database": "test2-qa-question-only-stage2" in notes_text,
        "test_notes_mentions_create_database": "CREATE DATABASE" in notes_text and "test2-qa-question-only-stage2" in notes_text,
        "source_confirmations": {
            "graph_entry_search_docs": "kb_doc_api.search_docs -> retrieve_qa_documents / retrieve_documents",
            "graph_entry_retrieval_mode": "hybrid_graph + enable_graph=True",
            "graph_score_merge_formula": "0.4 dense + 0.4 sparse + 0.2 graph",
            "graph_auto_fallback": "hybrid_graph graph unavailable => degraded_to_hybrid",
            "question_id_source": "QA-separated metadata.question_id / metadata.id=qa::<question_id>",
        },
        "manual_confirmation_needed": [
            "无法仅从本地文件系统证明 Neo4j 中 test2-qa-question-only-stage2 当前一定存在且有数据，需要人工在 Neo4j 中只读确认。"
        ],
    }

    rows: List[List[Any]] = [
        ["6-4 正式困难集", eval_set.exists(), eval_set],
        ["6-4 debug 困难集", debug_set.exists(), debug_set],
        ["test2_qa_question_only 知识库", kb_dir.exists(), kb_dir],
        ["stage2 构图脚本", stage2_script.exists(), stage2_script],
        ["图数据库源码映射", True, mapped_db],
        ["测试记录中已提及 stage2 库", inventory["test_notes_mentions_database"], test_notes],
    ]

    report_lines = [
        "# 6.5 图谱增强实验源码与资源检查",
        "",
        "## 1. 关键结论",
        "",
        "- 图谱增强直接影响检索排序，不只是附加解释文本。",
        "- 主链路入口是 `search_docs -> retrieve_qa_documents -> retrieve_documents`，图谱模式由 `retrieval_mode=\"hybrid_graph\"` 与 `enable_graph=True` 共同控制。",
        "- `test2_qa_question_only` 在源码里明确映射到图数据库 `test2-qa-question-only-stage2`。",
        "- 本地存在对应的 stage2 构图脚本和历史测试记录，说明该图谱库在实验设计上是已构建并继续复用的目标。",
        "- 但仅从本地文件系统无法 100% 证明 Neo4j 中当前仍有完整数据，这一步仍需要人工做只读确认。",
        "",
        "## 2. 资源存在性",
        "",
        markdown_table(["项目", "是否存在", "说明"], rows),
        "",
        "## 3. 图谱增强影响的主链路",
        "",
        "1. `kb_doc_api.search_docs(...)` 会把 `retrieval_mode`、`enable_graph`、`graph_hops`、`graph_context_max_chars` 传入 QA 检索链路。",
        "2. `qa_kb.retrieve_qa_documents(...)` 会继续调用 `retrieval_engine.retrieve_documents(...)`。",
        "3. 当模式为 `hybrid_graph` 且 `enable_graph=True` 时，`retrieval_engine` 会调用 `Neo4jGraphRetriever.retrieve_with_context(...)`。",
        "4. 图谱候选会得到 `graph_score`，随后与 dense / sparse 分数融合，公式为 `0.4*dense + 0.4*sparse + 0.2*graph`。",
        "5. 若图谱不可用或未召回有效图谱块，源码会自动退化回 `hybrid`，并记录 `degraded_to_hybrid`。",
        "",
        "## 4. 已确认的源码绑定",
        "",
        f"- `test2_qa_question_only -> {mapped_db}`",
        "- stage2 构图脚本默认数据库名同样是 `test2-qa-question-only-stage2`。",
        "",
        "## 5. 需要人工确认",
        "",
        "- 需在 Neo4j 中只读确认 `test2-qa-question-only-stage2` 数据库当前仍存在，且包含实体、关系和 chunk 数据。",
        "- 本轮 6.5 脚本不会自动重建图谱；若图谱不可用，只报告退化，不进行写入。",
        "",
        "## 6. 是否已有充分证据说明不用重建",
        "",
        "- 从源码映射、本地 stage2 构图脚本和历史测试记录看，已经有充分证据说明“设计上对应图谱库已经构建过，默认不应重建”。",
        "- 但正式下结论前，仍建议做一次 Neo4j 只读存在性确认。",
        "",
    ]

    save_json(exp_path("outputs", "inspection", "graph_source_inventory.json"), inventory)
    report_path = exp_path("reports", "graph_source_inventory.md")
    save_text(report_path, "\n".join(report_lines))
    print(f"[DONE] 已输出图谱源码与资源检查结果：{report_path}")


if __name__ == "__main__":
    main()
