# -*- coding: utf-8 -*-
"""
本脚本用于运行第 6.5 节“图谱增强前后检索效果对比实验”的批量评测。

输入文件：
- configs/graph_eval_config.json
- 6-4 困难测试集（debug_20 / formal_200）
- 项目主链路中的 QA 检索接口和 retrieval_engine
- test2_qa_question_only 现有向量库
- 6-5 导出的 graph chunk -> question_id 映射文件（若存在）

输出文件：
- outputs/graph_eval/{run_time_xxx}/details.jsonl
- outputs/graph_eval/{run_time_xxx}/summary_by_group.csv
- outputs/graph_eval/{run_time_xxx}/summary_by_group.json
- outputs/graph_eval/{run_time_xxx}/trace_details.jsonl
- outputs/graph_eval/{run_time_xxx}/errors.jsonl
- outputs/graph_eval/{run_time_xxx}/run_config.json
- outputs/graph_eval/{run_time_xxx}/progress.log

是否调用大模型：不会。
是否会修改知识库 / 向量库 / Neo4j：不会；只读现有知识库和图数据库，不重建，不写入。
是否高成本：中等。会读取现有向量库，并在 hybrid_graph 模式下访问已有图数据库。
推荐运行方式：
1. 先 dry-run：
   python data/test/final_test/6-5/scripts/02_run_graph_eval.py --formal --limit 10 --groups hybrid_base --dry-run
2. 再小样本验证：
   python data/test/final_test/6-5/scripts/02_run_graph_eval.py --formal --limit 10 --groups hybrid_base,hybrid_graph
"""

from __future__ import annotations

import argparse
import asyncio
import json
import pickle
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from chatchat.server.knowledge_base import retrieval_engine as retrieval_engine_module
from chatchat.server.knowledge_base.kb_service.base import KBServiceFactory
from chatchat.server.knowledge_base.retrieval_engine import ScoredDocument, retrieve_documents

from common_graph import (
    ProgressLogger,
    build_top_k_results,
    compute_hit_metrics,
    ensure_dir,
    exp_path,
    load_json,
    load_jsonl,
    now_str,
    percentile,
    read_question_rows,
    save_csv,
    save_json,
    save_jsonl,
    safe_float,
    summarize_graph_trace,
)


@dataclass
class GroupConfig:
    group_name: str
    retrieval_mode: str
    enable_graph: bool


LEGACY_QA_INDEX_CACHE: Dict[str, Dict[str, Any]] = {}
GRAPH_CHUNK_MAPPING_CACHE: Dict[str, Dict[str, Dict[str, Any]]] = {}
QUESTION_TEXT_MAP_CACHE: Optional[Dict[str, str]] = None
ORIGINAL_MERGE_SCORES = retrieval_engine_module._merge_scores


def normalize_weight_config(weights: Dict[str, Any], required_keys: Sequence[str]) -> Dict[str, float]:
    normalized: Dict[str, float] = {}
    total = 0.0
    for key in required_keys:
        value = float(weights.get(key, 0.0))
        if value < 0:
            raise ValueError(f"权重不能为负数：{key}={value}")
        normalized[key] = value
        total += value
    if total <= 0:
        raise ValueError(f"权重总和必须大于 0：{normalized}")
    return {key: value / total for key, value in normalized.items()}


def apply_merge_score_patch(config: Dict[str, Any]) -> Dict[str, Dict[str, float]]:
    if not bool(config.get("custom_merge_weights_enabled", False)):
        retrieval_engine_module._merge_scores = ORIGINAL_MERGE_SCORES
        return {}
    hybrid_weights = normalize_weight_config(
        dict(config.get("hybrid_weights") or {"dense": 0.5, "sparse": 0.5}),
        ("dense", "sparse"),
    )
    hybrid_graph_weights = normalize_weight_config(
        dict(config.get("hybrid_graph_weights") or {"dense": 0.4, "sparse": 0.4, "graph": 0.2}),
        ("dense", "sparse", "graph"),
    )

    def patched_merge_scores(
        mode: str,
        dense_map: Dict[str, ScoredDocument],
        sparse_map: Dict[str, ScoredDocument],
        graph_map: Dict[str, ScoredDocument],
    ) -> Dict[str, ScoredDocument]:
        if mode not in ("hybrid", "hybrid_graph"):
            return ORIGINAL_MERGE_SCORES(mode=mode, dense_map=dense_map, sparse_map=sparse_map, graph_map=graph_map)

        ids = set(dense_map.keys()) | set(sparse_map.keys()) | set(graph_map.keys())
        merged: Dict[str, ScoredDocument] = {}
        if mode == "hybrid":
            weights = hybrid_weights
        else:
            weights = hybrid_graph_weights

        for doc_id in ids:
            base = dense_map.get(doc_id) or sparse_map.get(doc_id) or graph_map.get(doc_id)
            if base is None:
                continue
            merged_doc = ScoredDocument(doc=base.doc)
            merged_doc.dense_score = dense_map.get(doc_id, ScoredDocument(base.doc)).dense_score
            merged_doc.sparse_score = sparse_map.get(doc_id, ScoredDocument(base.doc)).sparse_score
            merged_doc.graph_score = graph_map.get(doc_id, ScoredDocument(base.doc)).graph_score
            merged_doc.rerank_score = 0.0
            if mode == "hybrid":
                merged_doc.final_score = (
                    weights["dense"] * merged_doc.dense_score
                    + weights["sparse"] * merged_doc.sparse_score
                )
            else:
                merged_doc.final_score = (
                    weights["dense"] * merged_doc.dense_score
                    + weights["sparse"] * merged_doc.sparse_score
                    + weights["graph"] * merged_doc.graph_score
                )
            merged[doc_id] = merged_doc
        return merged

    retrieval_engine_module._merge_scores = patched_merge_scores
    return {"hybrid": hybrid_weights, "hybrid_graph": hybrid_graph_weights}


def get_standard_answer_index_path(kb_name: str) -> Path:
    return PROJECT_ROOT / "data" / "knowledge_base" / kb_name / "qa" / "answers.pkl"


def get_legacy_answer_index_path(kb_name: str) -> Path:
    return PROJECT_ROOT / "data" / "test" / "qa_structure_test" / "index" / f"{kb_name}.answers.pkl"


def get_graph_chunk_mapping_path() -> Path:
    return PROJECT_ROOT / "data" / "test" / "final_test" / "6-5" / "outputs" / "graph_chunk_mapping" / "graph_chunk_question_mapping.jsonl"


def load_legacy_answer_index(kb_name: str) -> Dict[str, Any]:
    if kb_name in LEGACY_QA_INDEX_CACHE:
        return LEGACY_QA_INDEX_CACHE[kb_name]
    path = get_legacy_answer_index_path(kb_name)
    if not path.exists():
        LEGACY_QA_INDEX_CACHE[kb_name] = {}
        return {}
    with path.open("rb") as f:
        payload = pickle.load(f)
    if not isinstance(payload, dict):
        payload = {}
    LEGACY_QA_INDEX_CACHE[kb_name] = payload
    return payload


def load_graph_chunk_mapping(kb_name: str) -> Dict[str, Dict[str, Any]]:
    if kb_name in GRAPH_CHUNK_MAPPING_CACHE:
        return GRAPH_CHUNK_MAPPING_CACHE[kb_name]
    mapping: Dict[str, Dict[str, Any]] = {}
    path = get_graph_chunk_mapping_path()
    if path.exists():
        for row in load_jsonl(path):
            chunk_id = str(row.get("chunk_id") or "").strip()
            if not chunk_id:
                continue
            mapping[chunk_id] = {
                "question_id": str(row.get("question_id") or "").strip(),
                "answer_id": str(row.get("answer_id") or "").strip(),
                "chunk_kind": str(row.get("chunk_kind") or "").strip(),
                "source": str(row.get("source") or "").strip(),
            }
    GRAPH_CHUNK_MAPPING_CACHE[kb_name] = mapping
    return mapping


def load_question_text_map() -> Dict[str, str]:
    global QUESTION_TEXT_MAP_CACHE
    if QUESTION_TEXT_MAP_CACHE is not None:
        return QUESTION_TEXT_MAP_CACHE
    QUESTION_TEXT_MAP_CACHE = {
        str(row.get("question_id") or "").strip(): str(row.get("content") or "").strip()
        for row in read_question_rows()
        if str(row.get("question_id") or "").strip()
    }
    return QUESTION_TEXT_MAP_CACHE


def extract_doc_scoring_fields(doc: Any) -> Dict[str, float]:
    metadata = dict(getattr(doc, "metadata", None) or {})
    result: Dict[str, float] = {}
    for key in ("dense_score", "sparse_score", "graph_score", "rerank_score", "final_score", "score", "relevance_score"):
        value = metadata.get(key)
        try:
            result[key] = float(value)
        except Exception:
            continue
    return result


def extract_top_doc_scores_from_docs(docs: Sequence[Any]) -> List[float]:
    scores: List[float] = []
    for doc in docs[:10]:
        scoring = extract_doc_scoring_fields(doc)
        for key in ("final_score", "graph_score", "sparse_score", "dense_score", "score", "relevance_score"):
            if key in scoring:
                scores.append(round(float(scoring[key]), 4))
                break
    return scores


def resolve_doc_question_id(
    metadata: Dict[str, Any],
    chunk_mapping: Dict[str, Dict[str, Any]],
) -> Tuple[str, str]:
    question_id = str(metadata.get("question_id") or "").strip()
    if question_id:
        return question_id, "metadata.question_id"

    doc_id = str(metadata.get("id") or "").strip()
    if doc_id.startswith("question:"):
        parsed = doc_id.split("question:", 1)[1].strip()
        if parsed:
            return parsed, "doc_id.question_prefix"

    mapped = chunk_mapping.get(doc_id) or {}
    mapped_qid = str(mapped.get("question_id") or "").strip()
    if mapped_qid:
        return mapped_qid, "graph_chunk_mapping"
    return "", "unresolved"


async def compat_retrieve_qa_documents(
    *,
    query: str,
    knowledge_base_name: str,
    top_k: int,
    score_threshold: float,
    retrieval_mode: str,
    candidate_k: Optional[int],
    enable_graph: bool,
    graph_hops: int,
    graph_context_max_chars: int,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any], List[float]]:
    kb = KBServiceFactory.get_service_by_name(knowledge_base_name)
    if kb is None:
        raise ValueError(f"knowledge base not found: {knowledge_base_name}")

    raw_docs, trace = await asyncio.to_thread(
        retrieve_documents,
        kb=kb,
        query=query,
        top_k=top_k,
        score_threshold=score_threshold,
        retrieval_mode=retrieval_mode,
        candidate_k=candidate_k,
        enable_graph=enable_graph,
        graph_hops=graph_hops,
        enable_rerank=False,
        graph_context_max_chars=graph_context_max_chars,
    )

    answer_index_payload = load_legacy_answer_index(knowledge_base_name)
    answers_by_question = (
        answer_index_payload.get("answers_by_question", {}) if isinstance(answer_index_payload, dict) else {}
    )
    chunk_mapping = load_graph_chunk_mapping(knowledge_base_name)
    question_text_map = load_question_text_map()

    grouped: Dict[str, Dict[str, Any]] = {}
    expansion_stats: List[Dict[str, Any]] = []
    mapped_graph_chunk_count = 0

    for doc in raw_docs:
        metadata = dict(getattr(doc, "metadata", None) or {})
        question_id, parse_mode = resolve_doc_question_id(metadata, chunk_mapping)
        if not question_id:
            continue
        answers = list(answers_by_question.get(question_id, []))[:2]
        if not answers:
            continue

        scoring = extract_doc_scoring_fields(doc)
        final_score = float(scoring.get("final_score", scoring.get("score", scoring.get("relevance_score", 0.0))))
        graph_score = float(scoring.get("graph_score", 0.0))
        doc_id = str(metadata.get("id") or "").strip()
        is_graph_chunk = bool(metadata.get("is_graph_chunk"))
        mapped_chunk_kind = str((chunk_mapping.get(doc_id) or {}).get("chunk_kind") or "").strip()
        contribution = {
            "doc_id": doc_id,
            "content": str(getattr(doc, "page_content", "") or "").strip(),
            "chunk_kind": mapped_chunk_kind or ("graph_chunk" if is_graph_chunk else "question_doc"),
            "is_graph_chunk": is_graph_chunk,
            "parse_mode": parse_mode,
            "final_score": final_score,
            "graph_score": graph_score,
            "dense_score": float(scoring.get("dense_score", 0.0)),
            "sparse_score": float(scoring.get("sparse_score", 0.0)),
            "relevance_score": float(scoring.get("relevance_score", 0.0)),
        }

        if is_graph_chunk and parse_mode == "graph_chunk_mapping":
            mapped_graph_chunk_count += 1

        item = grouped.get(question_id)
        if item is None:
            grouped[question_id] = {
                "question_id": question_id,
                "question_text": question_text_map.get(question_id, ""),
                "answers": answers,
                "best_final_score": final_score,
                "best_graph_score": graph_score,
                "best_dense_score": float(scoring.get("dense_score", 0.0)),
                "best_sparse_score": float(scoring.get("sparse_score", 0.0)),
                "best_relevance_score": float(scoring.get("relevance_score", 0.0)),
                "best_parse_mode": parse_mode,
                "contributions": [contribution],
                "has_graph_mapped_chunk": bool(is_graph_chunk and parse_mode == "graph_chunk_mapping"),
            }
        else:
            item["contributions"].append(contribution)
            item["best_graph_score"] = max(float(item["best_graph_score"]), graph_score)
            item["best_dense_score"] = max(float(item["best_dense_score"]), float(scoring.get("dense_score", 0.0)))
            item["best_sparse_score"] = max(float(item["best_sparse_score"]), float(scoring.get("sparse_score", 0.0)))
            item["best_relevance_score"] = max(
                float(item["best_relevance_score"]), float(scoring.get("relevance_score", 0.0))
            )
            item["has_graph_mapped_chunk"] = bool(
                item["has_graph_mapped_chunk"] or (is_graph_chunk and parse_mode == "graph_chunk_mapping")
            )
            if final_score > float(item["best_final_score"]):
                item["best_final_score"] = final_score
                item["best_parse_mode"] = parse_mode

    expanded_docs: List[Dict[str, Any]] = []
    sorted_groups = sorted(
        grouped.values(),
        key=lambda item: (
            -float(item["best_final_score"]),
            -float(item["best_graph_score"]),
            str(item["question_id"]),
        ),
    )
    for item in sorted_groups[:top_k]:
        question_id = str(item["question_id"])
        question_text = str(item["question_text"] or "").strip() or str(item["contributions"][0]["content"] or "").strip()
        lines = [f"相似问题（question_id={question_id}）：{question_text}"]
        for idx, answer in enumerate(item["answers"], start=1):
            lines.append(f"参考回答{idx}：{str(answer.get('content') or '').strip()}")
        expanded_metadata = {
            "id": f"qa::{question_id}",
            "source": "answer.csv",
            "source_file": "answer.csv",
            "question_source": "question.csv",
            "question_id": question_id,
            "answer_count_used": len(item["answers"]),
            "kb_type": "qa_separated",
            "qa_index_source": "legacy_test_index",
            "final_score": round(float(item["best_final_score"]), 6),
            "graph_score": round(float(item["best_graph_score"]), 6),
            "dense_score": round(float(item["best_dense_score"]), 6),
            "sparse_score": round(float(item["best_sparse_score"]), 6),
            "relevance_score": round(float(item["best_relevance_score"]), 6),
            "graph_chunk_mapped": bool(item["has_graph_mapped_chunk"]),
            "contribution_count": len(item["contributions"]),
            "contributing_doc_ids": [x["doc_id"] for x in item["contributions"][:10]],
            "contributing_chunk_kinds": list(dict.fromkeys(x["chunk_kind"] for x in item["contributions"]))[:10],
            "question_id_parse_mode": str(item["best_parse_mode"]),
        }
        expanded_docs.append({"page_content": "\n".join(lines), "metadata": expanded_metadata})
        expansion_stats.append(
            {
                "question_id": question_id,
                "answer_count_used": len(item["answers"]),
                "best_final_score": round(float(item["best_final_score"]), 6),
                "best_graph_score": round(float(item["best_graph_score"]), 6),
                "contribution_count": len(item["contributions"]),
                "graph_chunk_mapped": bool(item["has_graph_mapped_chunk"]),
            }
        )

    trace = dict(trace or {})
    trace["qa_expansion"] = {
        "answers_per_question": 2,
        "expanded_question_count": len(expanded_docs),
        "grouped_question_count": len(grouped),
        "mapped_graph_chunk_count": int(mapped_graph_chunk_count),
        "graph_chunk_mapping_loaded": bool(chunk_mapping),
        "details": expansion_stats[:20],
        "index_source": "legacy_test_index",
        "standard_index_missing": not get_standard_answer_index_path(knowledge_base_name).exists(),
    }
    graph_meta = trace.get("graph") or {}
    if expanded_docs and str(graph_meta.get("context") or "").strip():
        expanded_docs[0]["metadata"] = dict(expanded_docs[0]["metadata"] or {})
        expanded_docs[0]["metadata"]["graph_context"] = str(graph_meta.get("context") or "")
        expanded_docs[0]["metadata"]["graph_trace"] = graph_meta.get("trace") or {}

    top_doc_scores = extract_top_doc_scores_from_docs(raw_docs)
    return expanded_docs, trace, top_doc_scores


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run 6.5 graph-enhanced retrieval evaluation.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--debug", action="store_true", help="Run on debug_20 set.")
    mode.add_argument("--formal", action="store_true", help="Run on formal_200 set.")
    parser.add_argument("--config", default="data/test/final_test/6-5/configs/graph_eval_config.json")
    parser.add_argument("--groups", default="", help="Comma separated group names.")
    parser.add_argument("--resume", action="store_true", help="Resume latest matching run directory.")
    parser.add_argument("--limit", type=int, default=0, help="Only evaluate first N filtered samples.")
    parser.add_argument("--sample-start", type=int, default=0, help="Start from sample index after filtering.")
    parser.add_argument("--sample-ids", default="", help="Only evaluate specific sample_id values, comma separated.")
    parser.add_argument("--dry-run", action="store_true", help="Only print plan and output dir, do not execute.")
    parser.add_argument("--output-dir", default="", help="Optional explicit output dir under outputs/graph_eval.")
    return parser.parse_args()


def load_config(path_str: str) -> Dict[str, Any]:
    path = Path(path_str)
    if not path.is_absolute():
        path = Path.cwd() / path
    if not path.exists():
        raise FileNotFoundError(f"未找到配置文件：{path}")
    return load_json(path)


def resolve_group_list(args: argparse.Namespace) -> List[GroupConfig]:
    catalog = {
        "hybrid_base": GroupConfig("hybrid_base", "hybrid", False),
        "hybrid_graph": GroupConfig("hybrid_graph", "hybrid_graph", True),
    }
    if args.groups:
        names = [x.strip() for x in args.groups.split(",") if x.strip()]
        return [catalog[name] for name in names if name in catalog]
    return [catalog["hybrid_base"], catalog["hybrid_graph"]]


def resolve_eval_rows(args: argparse.Namespace, config: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str, int]:
    eval_path_str = config["debug_set"] if args.debug else config["eval_set"]
    eval_path = Path(eval_path_str)
    if not eval_path.is_absolute():
        eval_path = Path.cwd() / eval_path
    all_rows = load_jsonl(eval_path)
    rows = list(all_rows)
    sample_ids = {x.strip() for x in args.sample_ids.split(",") if x.strip()}
    if sample_ids:
        rows = [row for row in rows if str(row.get("sample_id") or "") in sample_ids]
    if args.sample_start:
        rows = rows[max(0, args.sample_start):]
    if args.limit and args.limit > 0:
        rows = rows[:args.limit]
    return rows, str(eval_path), len(all_rows)


def build_run_label(args: argparse.Namespace, sample_count: int, full_count: int) -> str:
    if args.limit and args.limit > 0:
        return f"limit{sample_count}"
    if args.sample_ids:
        return f"custom{sample_count}"
    if args.sample_start:
        return f"start{args.sample_start}_{sample_count}"
    if args.formal:
        return f"formal{sample_count}" if sample_count == full_count else f"formal{sample_count}"
    return f"debug{sample_count}"


def resolve_output_dir(args: argparse.Namespace, run_label: str) -> Path:
    base_dir = exp_path("outputs", "graph_eval")
    ensure_dir(base_dir)
    if args.output_dir:
        path = Path(args.output_dir)
        if not path.is_absolute():
            path = Path.cwd() / path
        return path
    if args.resume:
        candidates = [p for p in base_dir.iterdir() if p.is_dir() and p.name.endswith(f"_{run_label}")]
        if candidates:
            candidates.sort(key=lambda p: p.name)
            return candidates[-1]
    return base_dir / f"{now_str()}_{run_label}"


def log_progress(path: Path, message: str) -> None:
    ensure_dir(path.parent)
    with path.open("a", encoding="utf-8") as f:
        f.write(message + "\n")


async def run_one_group(
    *,
    group: GroupConfig,
    rows: Sequence[Dict[str, Any]],
    config: Dict[str, Any],
    output_dir: Path,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    details: List[Dict[str, Any]] = []
    traces: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    progress = ProgressLogger(total=len(rows), label=group.group_name, every=1)
    progress_log_path = output_dir / "progress.log"

    for idx, sample in enumerate(rows, start=1):
        sample_begin = time.perf_counter()
        sample_id = str(sample.get("sample_id") or "")
        subset = str(sample.get("subset") or "")
        query = str(
            sample.get("query")
            or sample.get("question")
            or sample.get("rewritten_question")
            or sample.get("original_question")
            or ""
        ).strip()
        gold_qid = str(sample.get("question_id") or "").strip()
        if not query or not gold_qid:
            detail = {
                "graph_eval_id": sample_id,
                "sample_id": sample_id,
                "subset": subset,
                "query": query,
                "gold_question_id": gold_qid,
                "group_name": group.group_name,
                "retrieval_mode": group.retrieval_mode,
                "enable_graph": group.enable_graph,
                "planned_sample_count": len(rows),
                "actual_sample_count": 0,
                "skipped": True,
                "error": "missing_query_or_gold_question_id",
            }
            details.append(detail)
            errors.append({"graph_eval_id": sample_id, "group_name": group.group_name, "error": detail["error"]})
            msg = progress.tick(idx, extra="skipped=missing_query_or_gold_question_id")
            if msg:
                log_progress(progress_log_path, msg)
            continue

        try:
            docs, trace, top_doc_scores = await compat_retrieve_qa_documents(
                query=query,
                knowledge_base_name=str(config["kb_name"]),
                top_k=int(config["top_k"]),
                score_threshold=float(config["score_threshold"]),
                retrieval_mode=group.retrieval_mode,
                candidate_k=int(config["candidate_k"]),
                enable_graph=group.enable_graph,
                graph_hops=int(config["graph_hops"]),
                graph_context_max_chars=int(config["graph_context_max_chars"]),
            )
            top_k_results = build_top_k_results(docs)
            metrics = compute_hit_metrics(gold_qid, top_k_results)
            graph_summary = summarize_graph_trace(trace)
            graph_context = str(((trace.get("graph") or {}).get("context")) or "")
            latency_sec = round(time.perf_counter() - sample_begin, 6)
            top1 = top_k_results[0] if top_k_results else {}
            detail = {
                "graph_eval_id": sample_id,
                "sample_id": sample_id,
                "subset": subset,
                "query": query,
                "gold_question_id": gold_qid,
                "group_name": group.group_name,
                "retrieval_mode": group.retrieval_mode,
                "enable_graph": group.enable_graph,
                "planned_sample_count": len(rows),
                "actual_sample_count": 1,
                "skipped": False,
                "hit_at_1": metrics["hit_at_1"],
                "hit_at_3": metrics["hit_at_3"],
                "hit_at_5": metrics["hit_at_5"],
                "rr": metrics["rr"],
                "rank": metrics["rank"],
                "latency_sec": latency_sec,
                "top_k_results": top_k_results,
                "top1_question_id": top1.get("question_id"),
                "top1_content_preview": top1.get("content_preview"),
                "question_id_parse_mode": top1.get("question_id_parse_mode", "unresolved"),
                "graph_applied": bool(group.enable_graph and graph_summary["available"] and not graph_summary["degraded_to_hybrid"]),
                "graph_degraded_to_hybrid": bool(graph_summary["degraded_to_hybrid"]),
                "graph_context_available": bool(graph_context),
                "graph_context_chars": len(graph_context),
                "graph_trace_summary": graph_summary,
                "top_doc_scores": top_doc_scores,
                "error": "",
            }
            details.append(detail)
            traces.append(
                {
                    "graph_eval_id": sample_id,
                    "sample_id": sample_id,
                    "subset": subset,
                    "group_name": group.group_name,
                    "query": query,
                    "gold_question_id": gold_qid,
                    "retrieval_mode": group.retrieval_mode,
                    "enable_graph": group.enable_graph,
                    "candidate_k": int(config["candidate_k"]),
                    "score_threshold": float(config["score_threshold"]),
                    "graph_hops": int(config["graph_hops"]),
                    "graph_context_max_chars": int(config["graph_context_max_chars"]),
                    "top_candidates": trace.get("top_candidates") or [],
                    "degraded_to_hybrid": bool(trace.get("degraded_to_hybrid", False)),
                    "graph_context": graph_context,
                    "graph_trace": ((trace.get("graph") or {}).get("trace")) or {},
                    "retrieval_trace": trace,
                }
            )
            msg = progress.tick(
                idx,
                extra=(
                    f"hit1={detail['hit_at_1']} "
                    f"hit5={detail['hit_at_5']} "
                    f"graph_applied={detail['graph_applied']} "
                    f"degraded={detail['graph_degraded_to_hybrid']}"
                ),
            )
            if msg:
                log_progress(progress_log_path, msg)
        except Exception as e:
            latency_sec = round(time.perf_counter() - sample_begin, 6)
            detail = {
                "graph_eval_id": sample_id,
                "sample_id": sample_id,
                "subset": subset,
                "query": query,
                "gold_question_id": gold_qid,
                "group_name": group.group_name,
                "retrieval_mode": group.retrieval_mode,
                "enable_graph": group.enable_graph,
                "planned_sample_count": len(rows),
                "actual_sample_count": 0,
                "skipped": False,
                "hit_at_1": 0,
                "hit_at_3": 0,
                "hit_at_5": 0,
                "rr": 0.0,
                "rank": None,
                "latency_sec": latency_sec,
                "top_k_results": [],
                "top1_question_id": None,
                "top1_content_preview": "",
                "question_id_parse_mode": "error",
                "graph_applied": False,
                "graph_degraded_to_hybrid": False,
                "graph_context_available": False,
                "graph_context_chars": 0,
                "graph_trace_summary": {},
                "top_doc_scores": [],
                "error": f"{type(e).__name__}: {e}",
            }
            details.append(detail)
            errors.append(
                {
                    "graph_eval_id": sample_id,
                    "sample_id": sample_id,
                    "group_name": group.group_name,
                    "subset": subset,
                    "error": detail["error"],
                }
            )
            msg = progress.tick(idx, extra=f"error={detail['error']}")
            if msg:
                log_progress(progress_log_path, msg)

    return details, traces, errors


def serialize_group_summary(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    if not rows:
        return {
            "planned_sample_count": 0,
            "actual_sample_count": 0,
            "skipped_sample_count": 0,
            "error_sample_count": 0,
        }
    hit1 = [safe_float(x.get("hit_at_1")) for x in rows]
    hit3 = [safe_float(x.get("hit_at_3")) for x in rows]
    hit5 = [safe_float(x.get("hit_at_5")) for x in rows]
    rr = [safe_float(x.get("rr")) for x in rows]
    latency = [safe_float(x.get("latency_sec")) for x in rows if safe_float(x.get("latency_sec")) > 0]
    return {
        "planned_sample_count": int(rows[0].get("planned_sample_count") or len(rows)),
        "actual_sample_count": len(rows),
        "skipped_sample_count": sum(1 for x in rows if x.get("skipped")),
        "error_sample_count": sum(1 for x in rows if x.get("error")),
        "hit_at_1_mean": round(sum(hit1) / max(1, len(hit1)), 6),
        "hit_at_3_mean": round(sum(hit3) / max(1, len(hit3)), 6),
        "hit_at_5_mean": round(sum(hit5) / max(1, len(hit5)), 6),
        "mrr_mean": round(sum(rr) / max(1, len(rr)), 6),
        "avg_latency_sec": round(sum(latency) / max(1, len(latency)), 6),
        "p95_latency_sec": round(percentile(latency, 0.95), 6),
        "graph_applied_rate": round(sum(1 for x in rows if x.get("graph_applied")) / max(1, len(rows)), 6),
        "graph_degrade_rate": round(sum(1 for x in rows if x.get("graph_degraded_to_hybrid")) / max(1, len(rows)), 6),
    }


def group_rows_by_name(rows: Sequence[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row.get("group_name") or "unknown"), []).append(row)
    return grouped


async def main_async() -> None:
    args = parse_args()
    config = load_config(args.config)
    effective_weights = apply_merge_score_patch(config)
    groups = resolve_group_list(args)
    rows, eval_path_str, full_count = resolve_eval_rows(args, config)
    run_label = build_run_label(args, len(rows), full_count)
    output_dir = resolve_output_dir(args, run_label)

    run_config = {
        "mode": "formal" if args.formal else "debug",
        "run_label": run_label,
        "eval_set_path": eval_path_str,
        "group_names": [g.group_name for g in groups],
        "planned_sample_count": len(rows),
        "sample_start": int(args.sample_start or 0),
        "limit": int(args.limit or 0),
        "sample_ids": [x.strip() for x in args.sample_ids.split(",") if x.strip()],
        "output_dir": str(output_dir),
        "dry_run": bool(args.dry_run),
        "effective_weights": effective_weights,
    }
    print("[PLAN] 6.5 图谱增强实验运行计划")
    print(json.dumps(run_config, ensure_ascii=False, indent=2))
    if args.dry_run:
        return

    ensure_dir(output_dir)
    save_json(output_dir / "run_config.json", run_config)

    all_details: List[Dict[str, Any]] = []
    all_traces: List[Dict[str, Any]] = []
    all_errors: List[Dict[str, Any]] = []

    for group in groups:
        print(f"[GROUP] {group.group_name} | sample_count={len(rows)} | mode={group.retrieval_mode} | enable_graph={group.enable_graph}")
        details, traces, errors = await run_one_group(
            group=group,
            rows=rows,
            config=config,
            output_dir=output_dir,
        )
        all_details.extend(details)
        all_traces.extend(traces)
        all_errors.extend(errors)

    summary_rows: List[Dict[str, Any]] = []
    summary_by_group: Dict[str, Any] = {
        "run_config": run_config,
        "groups": [],
    }
    for group_name, group_rows in group_rows_by_name(all_details).items():
        summary = {"group_name": group_name, **serialize_group_summary(group_rows)}
        summary_rows.append(summary)
        summary_by_group["groups"].append(summary)

    details_path = output_dir / "details.jsonl"
    traces_path = output_dir / "trace_details.jsonl"
    errors_path = output_dir / "errors.jsonl"
    summary_csv_path = output_dir / "summary_by_group.csv"
    summary_json_path = output_dir / "summary_by_group.json"

    save_jsonl(details_path, all_details)
    save_jsonl(traces_path, all_traces)
    save_jsonl(errors_path, all_errors)
    if summary_rows:
        save_csv(summary_csv_path, summary_rows, fieldnames=list(summary_rows[0].keys()))
    else:
        save_csv(summary_csv_path, [], fieldnames=["group_name"])
    save_json(summary_json_path, summary_by_group)
    print(f"[DONE] 已输出图谱增强实验结果：{details_path}、{summary_csv_path}、{summary_json_path}")


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
