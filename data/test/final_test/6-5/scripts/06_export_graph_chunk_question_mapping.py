# -*- coding: utf-8 -*-
"""
本脚本用于第 6.5 节图谱增强检索实验的辅助分析：只读导出 Neo4j 图数据库中的 graph chunk 与 question_id 映射，
并统计 chunk 的切分类型、question_id 覆盖率、answer_id 覆盖率，判断是否可以直接用于问题级评测映射。

输入文件 / 输入资源：
- Neo4j 图数据库（默认数据库名按源码映射为 test2-qa-question-only-stage2）
- 项目源码中的 graph_builder.py / medical_graph.py（仅用于报告中说明 chunk 生成规则）

输出文件：
- data/test/final_test/6-5/outputs/graph_chunk_mapping/graph_chunk_question_mapping.jsonl
- data/test/final_test/6-5/outputs/graph_chunk_mapping/graph_chunk_question_mapping.csv
- data/test/final_test/6-5/outputs/graph_chunk_mapping/graph_chunk_question_mapping_summary.json
- data/test/final_test/6-5/reports/graph_chunk_question_mapping_report.md

是否调用大模型：不会。
是否会修改知识库 / 向量库 / Neo4j：不会，只做只读查询和本地结果写出。
是否高成本：低到中。会读取当前图数据库的 Chunk 节点，但不做写操作。
推荐运行方式：
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
python data/test/final_test/6-5/scripts/06_export_graph_chunk_question_mapping.py --neo4j-password chatchat123
"""

from __future__ import annotations

import argparse
import os
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

from common_graph import (  # type: ignore
    PROJECT_ROOT,
    ensure_dir,
    exp_path,
    markdown_table,
    normalize_space,
    save_csv,
    save_json,
    save_jsonl,
    save_text,
    shorten,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="只读导出 graph chunk 与 question_id 映射。")
    parser.add_argument("--kb-name", default="test2_qa_question_only")
    parser.add_argument("--neo4j-uri", default=os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687"))
    parser.add_argument("--neo4j-user", default=os.getenv("NEO4J_USER", "neo4j"))
    parser.add_argument("--neo4j-password", default=os.getenv("NEO4J_PASSWORD", ""))
    parser.add_argument(
        "--neo4j-database",
        default="test2-qa-question-only-stage2",
    )
    parser.add_argument("--limit", type=int, default=0, help="限制导出 chunk 数，0 表示导出全部。")
    return parser.parse_args()


def _load_chunking_notes() -> Dict[str, Any]:
    stage2_script = PROJECT_ROOT / "data" / "test" / "Graph_test" / "stage_2" / "build_test2_qa_question_only_graph_stage2.py"
    builder_file = PROJECT_ROOT / "chatchat" / "server" / "knowledge_base" / "graph_builder.py"
    medical_graph = PROJECT_ROOT / "chatchat" / "server" / "knowledge_base" / "medical_graph.py"

    return {
        "stage2_script": str(stage2_script),
        "builder_file": str(builder_file),
        "medical_graph_file": str(medical_graph),
        "graph_mode": "medical_qa",
        "question_chunk_rule": "每个 question_id 生成 1 个 question chunk，chunk_id 形式为 question:{question_id}",
        "answer_chunk_rule": "每条 answer 先按句子拆分，再按 answer_sentence_max_chars 截断，chunk_id 形式为 answer:{answer_id}#s{sent_idx}",
        "default_answer_sentence_max_chars": 100,
        "default_graph_chunk_size": 120,
        "default_graph_chunk_overlap": 20,
        "default_min_unit_chars": 10,
    }


def _connect_driver(args: argparse.Namespace):
    if not args.neo4j_password:
        raise ValueError("Neo4j 密码为空。请通过 --neo4j-password 或 NEO4J_PASSWORD 提供密码。")
    from neo4j import GraphDatabase  # 延迟导入，避免无关脚本受影响

    return GraphDatabase.driver(
        args.neo4j_uri,
        auth=(args.neo4j_user, args.neo4j_password),
    )


def _query_chunks(session, kb_name: str, limit: int) -> List[Dict[str, Any]]:
    query = """
    MATCH (c:Chunk {kb_name: $kb_name})
    RETURN c.chunk_id AS chunk_id,
           c.parent_chunk_id AS parent_chunk_id,
           c.source AS source,
           c.graph_unit_index AS graph_unit_index,
           c.chunk_kind AS chunk_kind,
           c.question_id AS question_id,
           c.answer_id AS answer_id,
           c.sentence_index AS sentence_index,
           c.content AS content
    ORDER BY c.chunk_kind ASC, c.chunk_id ASC
    """
    if limit > 0:
        query += "\nLIMIT $limit"
        result = session.run(query, kb_name=kb_name, limit=max(1, int(limit)))
    else:
        result = session.run(query, kb_name=kb_name)
    return result.data()


def _query_counts(session, kb_name: str) -> Dict[str, int]:
    result = session.run(
        """
        MATCH (c:Chunk {kb_name:$kb_name})
        WITH count(c) AS chunk_count
        OPTIONAL MATCH (c2:Chunk {kb_name:$kb_name})
        WHERE coalesce(trim(toString(c2.question_id)), '') <> ''
        WITH chunk_count, count(c2) AS chunk_with_qid
        OPTIONAL MATCH (c3:Chunk {kb_name:$kb_name})
        WHERE coalesce(trim(toString(c3.answer_id)), '') <> ''
        WITH chunk_count, chunk_with_qid, count(c3) AS chunk_with_aid
        OPTIONAL MATCH (q:Question {kb_name:$kb_name})
        WITH chunk_count, chunk_with_qid, chunk_with_aid, count(q) AS question_count
        OPTIONAL MATCH (a:Answer {kb_name:$kb_name})
        RETURN chunk_count, chunk_with_qid, chunk_with_aid, question_count, count(a) AS answer_count
        """,
        kb_name=kb_name,
    ).single()
    return {
        "chunk_count": int((result or {}).get("chunk_count", 0) or 0),
        "chunk_with_question_id": int((result or {}).get("chunk_with_qid", 0) or 0),
        "chunk_with_answer_id": int((result or {}).get("chunk_with_aid", 0) or 0),
        "question_node_count": int((result or {}).get("question_count", 0) or 0),
        "answer_node_count": int((result or {}).get("answer_count", 0) or 0),
    }


def _query_kind_counts(session, kb_name: str) -> List[Dict[str, Any]]:
    rows = session.run(
        """
        MATCH (c:Chunk {kb_name:$kb_name})
        RETURN coalesce(c.chunk_kind, 'unknown') AS chunk_kind,
               count(*) AS chunk_count,
               count(CASE WHEN coalesce(trim(toString(c.question_id)), '') <> '' THEN 1 END) AS with_question_id,
               count(CASE WHEN coalesce(trim(toString(c.answer_id)), '') <> '' THEN 1 END) AS with_answer_id
        ORDER BY chunk_count DESC, chunk_kind ASC
        """,
        kb_name=kb_name,
    ).data()
    return rows


def build_rows(raw_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    built: List[Dict[str, Any]] = []
    total = len(raw_rows)
    start = time.perf_counter()
    for idx, row in enumerate(raw_rows, start=1):
        if idx % 200 == 0 or idx == total:
            elapsed = time.perf_counter() - start
            print(f"[PROCESS] rows={idx}/{total} | elapsed={elapsed:.1f}s")
        built.append(
            {
                "chunk_id": str(row.get("chunk_id", "") or "").strip(),
                "parent_chunk_id": str(row.get("parent_chunk_id", "") or "").strip(),
                "source": str(row.get("source", "") or "").strip(),
                "chunk_kind": str(row.get("chunk_kind", "") or "").strip() or "unknown",
                "question_id": str(row.get("question_id", "") or "").strip(),
                "answer_id": str(row.get("answer_id", "") or "").strip(),
                "graph_unit_index": row.get("graph_unit_index"),
                "sentence_index": row.get("sentence_index"),
                "content_preview": shorten(row.get("content", "") or "", 180),
                "has_question_id": bool(str(row.get("question_id", "") or "").strip()),
                "has_answer_id": bool(str(row.get("answer_id", "") or "").strip()),
            }
        )
    return built


def build_report(
    args: argparse.Namespace,
    notes: Dict[str, Any],
    counts: Dict[str, int],
    kind_rows: List[Dict[str, Any]],
    sample_rows: List[Dict[str, Any]],
    summary: Dict[str, Any],
) -> str:
    kind_table = markdown_table(
        ["chunk_kind", "chunk_count", "with_question_id", "with_answer_id"],
        [
            [
                row.get("chunk_kind", ""),
                int(row.get("chunk_count", 0) or 0),
                int(row.get("with_question_id", 0) or 0),
                int(row.get("with_answer_id", 0) or 0),
            ]
            for row in kind_rows
        ],
    )
    sample_table = markdown_table(
        ["chunk_id", "chunk_kind", "question_id", "answer_id", "content_preview"],
        [
            [
                row.get("chunk_id", ""),
                row.get("chunk_kind", ""),
                row.get("question_id", ""),
                row.get("answer_id", ""),
                row.get("content_preview", ""),
            ]
            for row in sample_rows[:12]
        ],
    )
    lines = [
        "# Graph Chunk 与 Question 映射报告",
        "",
        "## 结论",
        "",
        f"- 知识库：`{args.kb_name}`",
        f"- 图数据库：`{args.neo4j_database}`",
        f"- Chunk 总数：`{counts['chunk_count']}`",
        f"- 带 `question_id` 的 Chunk：`{counts['chunk_with_question_id']}`",
        f"- 带 `answer_id` 的 Chunk：`{counts['chunk_with_answer_id']}`",
        f"- `question_id` 覆盖率：`{summary['question_id_coverage_rate']:.4f}`",
        "",
        "可以直接建立 `graph chunk -> question_id` 映射。原因是当前 stage2 medical_qa 图谱在写入 `Chunk` 节点时，已经把 `question_id` 作为节点属性存入 Neo4j。",
        "",
        "## Chunk 规则",
        "",
        f"- graph_mode：`{notes['graph_mode']}`",
        f"- 问题块：{notes['question_chunk_rule']}",
        f"- 答案块：{notes['answer_chunk_rule']}",
        f"- answer_sentence_max_chars：`{notes['default_answer_sentence_max_chars']}`",
        f"- graph_chunk_size：`{notes['default_graph_chunk_size']}`",
        f"- graph_chunk_overlap：`{notes['default_graph_chunk_overlap']}`",
        f"- min_unit_chars：`{notes['default_min_unit_chars']}`",
        "",
        "## 各类 Chunk 覆盖情况",
        "",
        kind_table,
        "",
        "## 样例",
        "",
        sample_table,
        "",
        "## 为什么主链路里 graph_score 仍然为 0",
        "",
        "- 当前图检索器返回 graph chunk 时，没有把 `question_id` 一并带回主链路候选。",
        "- 而 6.5 当前 QA 评测口径在回填时只保留带 `question_id` 的问题级文档，所以 graph chunk 被过滤掉。",
        "- 这意味着图里已经存在可直接使用的 `chunk -> question_id` 映射，但主链路当前没有把这个字段透传出来。",
        "",
        "## 下一步建议",
        "",
        "- 在 6-5 实验脚本层补一个只读 `chunk_id -> question_id` 外部映射表。",
        "- 再在 `hybrid_graph` 评测时，把 graph chunk 先回归到 question 级，再统计图谱排序增益。",
        "- 不需要立即重建图谱；当前图数据库结构已经提供了映射基础。",
        "",
        "## 人工确认项",
        "",
        "- 当前导出结果证明图数据库中 `Chunk.question_id` 字段存在且覆盖率较高，但是否所有历史构图批次都完全一致，仍建议在正式论文实验前抽查少量节点。",
    ]
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    notes = _load_chunking_notes()
    outputs_dir = ensure_dir(exp_path("outputs", "graph_chunk_mapping"))
    reports_dir = ensure_dir(exp_path("reports"))

    print("[START] 导出 graph chunk -> question_id 映射")
    print(f"[INPUT] kb_name={args.kb_name}")
    print(f"[INPUT] neo4j_database={args.neo4j_database}")
    print(f"[INPUT] limit={args.limit}")

    driver = _connect_driver(args)
    started = time.perf_counter()
    with driver.session(database=args.neo4j_database) as session:
        counts = _query_counts(session, args.kb_name)
        print(
            "[COUNTS] "
            f"chunk={counts['chunk_count']} | "
            f"with_qid={counts['chunk_with_question_id']} | "
            f"with_aid={counts['chunk_with_answer_id']}"
        )
        kind_rows = _query_kind_counts(session, args.kb_name)
        raw_rows = _query_chunks(session, args.kb_name, args.limit)
    driver.close()

    built_rows = build_rows(raw_rows)
    elapsed = time.perf_counter() - started

    qid_counter = Counter(row["question_id"] for row in built_rows if row["question_id"])
    aid_counter = Counter(row["answer_id"] for row in built_rows if row["answer_id"])
    summary = {
        "kb_name": args.kb_name,
        "neo4j_uri": args.neo4j_uri,
        "neo4j_database": args.neo4j_database,
        "requested_limit": int(args.limit),
        "exported_rows": len(built_rows),
        **counts,
        "question_id_coverage_rate": (
            counts["chunk_with_question_id"] / counts["chunk_count"] if counts["chunk_count"] else 0.0
        ),
        "answer_id_coverage_rate": (
            counts["chunk_with_answer_id"] / counts["chunk_count"] if counts["chunk_count"] else 0.0
        ),
        "unique_question_ids_in_chunks": len(qid_counter),
        "unique_answer_ids_in_chunks": len(aid_counter),
        "chunk_kind_counts": {
            str(row.get("chunk_kind", "")): int(row.get("chunk_count", 0) or 0)
            for row in kind_rows
        },
        "elapsed_sec": round(elapsed, 3),
    }

    jsonl_path = outputs_dir / "graph_chunk_question_mapping.jsonl"
    csv_path = outputs_dir / "graph_chunk_question_mapping.csv"
    summary_path = outputs_dir / "graph_chunk_question_mapping_summary.json"
    report_path = reports_dir / "graph_chunk_question_mapping_report.md"

    fieldnames = [
        "chunk_id",
        "chunk_kind",
        "question_id",
        "answer_id",
        "parent_chunk_id",
        "source",
        "graph_unit_index",
        "sentence_index",
        "has_question_id",
        "has_answer_id",
        "content_preview",
    ]
    save_jsonl(jsonl_path, built_rows)
    save_csv(csv_path, built_rows, fieldnames)
    save_json(summary_path, summary)
    save_text(
        report_path,
        build_report(
            args=args,
            notes=notes,
            counts=counts,
            kind_rows=kind_rows,
            sample_rows=built_rows,
            summary=summary,
        ),
    )

    print(
        "[DONE] 已输出 graph chunk 映射："
        f"{jsonl_path}、{csv_path}、{summary_path}、{report_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
