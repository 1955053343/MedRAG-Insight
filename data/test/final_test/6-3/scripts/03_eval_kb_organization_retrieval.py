# -*- coding: utf-8 -*-
"""
本脚本用于比较不同知识库组织方式对医疗 QA 检索效果的影响。
输入文件：outputs/eval_sets/qa_retrieval_debug_50.jsonl 或 outputs/eval_sets/qa_retrieval_formal_500.jsonl，以及 data/knowledge_base 下的现有知识库。
输出文件：outputs/kb_organization/{run_time}/details.jsonl、summary.csv、summary.json，reports/kb_organization_report_{run_time}.md。
是否会构建知识库：不会。
是否会调用模型：不会调用大语言模型；不会重建知识库；仅做本地检索与可选本地 reranker 前的组织方式对比。
是否会改变状态：不会，只读取已有知识库并在 6-3 目录下写实验结果。
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any, Dict, List

from common import (
    DEFAULTS,
    EvalSummary,
    ProgressLogger,
    build_source_row_mapping,
    build_question_lookup,
    clean_query_for_retrieval,
    compute_hit_metrics,
    dense_search,
    exp_path,
    finalize_candidates,
    find_latest_output_dir,
    get_kb_folder,
    load_jsonl,
    markdown_table,
    merge_hybrid_candidates,
    bm25_search,
    project_path,
    read_questions,
    save_csv,
    save_json,
    save_jsonl,
    save_text,
    summarize_numeric,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate retrieval performance across different KB organization styles.")
    parser.add_argument(
        "--eval-set",
        default=str(exp_path("outputs", "eval_sets", "qa_retrieval_debug_50.jsonl")),
        help="Debug set by default. Formal set must be specified manually.",
    )
    parser.add_argument("--retrieval-mode", choices=["dense", "bm25", "hybrid"], default="hybrid")
    parser.add_argument("--top-k", type=int, default=int(DEFAULTS["retrieval"]["top_k"]))
    parser.add_argument("--candidate-k", type=int, default=int(DEFAULTS["retrieval"]["candidate_k"]))
    parser.add_argument("--score-threshold", type=float, default=float(DEFAULTS["retrieval"]["score_threshold"]))
    parser.add_argument(
        "--test2-mapping",
        default=str(exp_path("outputs", "test2_source_row_mapping", "test2_source_row_question_id_mapping.jsonl")),
        help="`test2` 的 source,row -> question_id 映射文件。若不存在，则退回旧的正文回推逻辑。",
    )
    return parser.parse_args()


def load_eval_set(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def run_group(
    kb_name: str,
    samples: List[Dict[str, Any]],
    question_lookup: Dict[str, List[str]],
    source_row_mapping: Dict[tuple, Dict[str, Any]],
    retrieval_mode: str,
    top_k: int,
    candidate_k: int,
    score_threshold: float,
) -> Dict[str, Any]:
    print(f"[GROUP] 开始评测知识库：{kb_name} | retrieval_mode={retrieval_mode}")
    detail_rows: List[Dict[str, Any]] = []
    latencies: List[float] = []
    hit1 = hit3 = hit5 = 0
    rr_sum = 0.0
    judgeable = 0
    resolved_any = 0
    progress = ProgressLogger(total=len(samples), label=f"eval_{kb_name}", every=5 if len(samples) <= 100 else 20)

    for idx, sample in enumerate(samples, start=1):
        query = clean_query_for_retrieval(sample["question"])
        begin = time.perf_counter()
        if retrieval_mode == "dense":
            merged = dense_search(kb_name, query, candidate_k=candidate_k, score_threshold=score_threshold)
        elif retrieval_mode == "bm25":
            merged = bm25_search(kb_name, query, candidate_k=candidate_k)
        else:
            dense_rows = dense_search(kb_name, query, candidate_k=candidate_k, score_threshold=score_threshold)
            sparse_rows = bm25_search(kb_name, query, candidate_k=candidate_k)
            merged = merge_hybrid_candidates(
                dense_rows,
                sparse_rows,
                dense_weight=float(DEFAULTS["retrieval"]["dense_weight"]),
                sparse_weight=float(DEFAULTS["retrieval"]["sparse_weight"]),
            )
        latency = time.perf_counter() - begin
        latencies.append(latency)

        mapping_for_group = source_row_mapping if kb_name == DEFAULTS["knowledge_bases"]["baseline"] else None
        top_results = finalize_candidates(
            merged,
            question_lookup,
            top_k=top_k,
            source_row_mapping=mapping_for_group,
        )
        if any(row.get("question_id") for row in top_results):
            resolved_any += 1
        if all(row.get("question_id") is not None for row in top_results) and top_results:
            judgeable += 1

        metrics = compute_hit_metrics(sample["question_id"], top_results)
        hit1 += metrics["hit_at_1"]
        hit3 += metrics["hit_at_3"]
        hit5 += metrics["hit_at_5"]
        rr_sum += metrics["rr"]

        detail_rows.append(
            {
                "sample_id": sample["sample_id"],
                "question_id": sample["question_id"],
                "query": sample["question"],
                "kb_name": kb_name,
                "retrieval_mode": retrieval_mode,
                "top_k_results": top_results,
                "hit_at_1": metrics["hit_at_1"],
                "hit_at_3": metrics["hit_at_3"],
                "hit_at_5": metrics["hit_at_5"],
                "rr": metrics["rr"],
                "latency_sec": round(latency, 6),
                "resolved_candidate_count": sum(1 for row in top_results if row.get("question_id")),
            }
        )
        progress.tick(idx, extra=f"latency={latency:.3f}s")

    stats = summarize_numeric(latencies)
    summary = EvalSummary(
        group_name=kb_name,
        sample_count=len(samples),
        judgeable_sample_count=judgeable,
        hit_at_1=round(hit1 / len(samples), 6) if samples else 0.0,
        hit_at_3=round(hit3 / len(samples), 6) if samples else 0.0,
        hit_at_5=round(hit5 / len(samples), 6) if samples else 0.0,
        mrr=round(rr_sum / len(samples), 6) if samples else 0.0,
        latency_mean_sec=stats["mean"],
        latency_p95_sec=stats["p95"],
    )
    return {
        "details": detail_rows,
        "summary": summary.to_dict(),
        "resolved_any_count": resolved_any,
    }


def main() -> None:
    args = parse_args()
    eval_path = Path(args.eval_set)
    if not eval_path.is_absolute():
        eval_path = project_path(str(eval_path))
    samples = load_eval_set(eval_path)
    question_lookup = build_question_lookup(read_questions())
    mapping_path = Path(args.test2_mapping)
    if not mapping_path.is_absolute():
        mapping_path = project_path(str(mapping_path))
    test2_source_row_mapping: Dict[tuple, Dict[str, Any]] = {}
    mapping_loaded = False
    if mapping_path.exists():
        test2_source_row_mapping = build_source_row_mapping(load_jsonl(mapping_path))
        mapping_loaded = True
        print(f"[MAPPING] 已加载 test2 source,row 映射：{mapping_path} | rows={len(test2_source_row_mapping)}")
    else:
        print(f"[MAPPING] 未找到 test2 映射文件：{mapping_path}，将退回正文内容回推 question_id。")
    run_time = time.strftime("%Y%m%d_%H%M%S")
    out_dir = exp_path("outputs", "kb_organization", run_time)
    out_dir.mkdir(parents=True, exist_ok=True)

    groups = [
        DEFAULTS["knowledge_bases"]["baseline"],
        DEFAULTS["knowledge_bases"]["question_only"],
        DEFAULTS["knowledge_bases"]["preview_target"],
    ]
    all_details: List[Dict[str, Any]] = []
    summary_rows: List[Dict[str, Any]] = []
    skipped: List[str] = []

    for kb_name in groups:
        if not get_kb_folder(kb_name).exists():
            skipped.append(kb_name)
            print(f"[SKIP] 知识库不存在：{kb_name}")
            continue
        result = run_group(
            kb_name=kb_name,
            samples=samples,
            question_lookup=question_lookup,
            source_row_mapping=test2_source_row_mapping,
            retrieval_mode=args.retrieval_mode,
            top_k=args.top_k,
            candidate_k=args.candidate_k,
            score_threshold=args.score_threshold,
        )
        all_details.extend(result["details"])
        row = dict(result["summary"])
        row["resolved_any_count"] = result["resolved_any_count"]
        summary_rows.append(row)

    details_path = out_dir / "details.jsonl"
    summary_csv_path = out_dir / "summary.csv"
    summary_json_path = out_dir / "summary.json"
    save_jsonl(details_path, all_details)
    save_csv(
        summary_csv_path,
        summary_rows,
        fieldnames=[
            "group_name",
            "sample_count",
            "judgeable_sample_count",
            "resolved_any_count",
            "hit_at_1",
            "hit_at_3",
            "hit_at_5",
            "mrr",
            "latency_mean_sec",
            "latency_p95_sec",
        ],
    )
    save_json(
        summary_json_path,
        {
            "run_time": run_time,
            "eval_set": str(eval_path),
            "test2_mapping_path": str(mapping_path),
            "test2_mapping_loaded": mapping_loaded,
            "retrieval_mode": args.retrieval_mode,
            "top_k": args.top_k,
            "candidate_k": args.candidate_k,
            "score_threshold": args.score_threshold,
            "groups": summary_rows,
            "skipped_groups": skipped,
        },
    )

    report_rows = [
        [
            row["group_name"],
            row["hit_at_1"],
            row["hit_at_3"],
            row["hit_at_5"],
            row["mrr"],
            row["latency_mean_sec"],
            row["latency_p95_sec"],
        ]
        for row in summary_rows
    ]
    report = "\n".join(
        [
            f"# 6.3 知识库组织方式检索对比报告（{run_time}）",
            "",
            "## 1. 实验目的",
            "",
            "比较普通文档切片 baseline、纯问题索引 QA 分离知识库，以及问题 + 答案预览索引知识库对医疗 QA 检索效果的影响。",
            "",
            "## 2. 测试集与参数",
            "",
            f"- 测试集：`{eval_path}`",
            f"- test2 映射文件：`{mapping_path}`",
            f"- test2 是否成功加载映射：`{mapping_loaded}`",
            f"- retrieval_mode：`{args.retrieval_mode}`",
            f"- top_k：{args.top_k}",
            f"- candidate_k：{args.candidate_k}",
            f"- score_threshold：{args.score_threshold}",
            "",
            "## 3. 结果汇总",
            "",
            markdown_table(
                ["知识库", "Hit@1", "Hit@3", "Hit@5", "MRR", "Latency Mean(s)", "Latency P95(s)"],
                report_rows if report_rows else [["无有效结果", "-", "-", "-", "-", "-", "-"]],
            ),
            "",
            "## 4. 说明",
            "",
            "- `test2` 代表普通文档切片 / 完整答案索引 baseline。若成功加载 `source,row -> question_id` 映射，则优先使用映射；否则退回正文内容回推。",
            "- `test2_qa_question_only` 代表纯问题索引 + 完整答案回填。",
            "- `test2_qa_question_preview` 若不存在则自动跳过。",
            "- 若某个知识库无法稳定解析 question_id，则对应 Hit@K / MRR 的解释需要在论文中单独注明。",
            "",
            f"## 5. 跳过的实验组\n\n{', '.join(skipped) if skipped else '无'}",
            "",
        ]
    )
    report_path = exp_path("reports", f"kb_organization_report_{run_time}.md")
    save_text(report_path, report)
    print(f"[DONE] 已输出：{details_path}、{summary_csv_path}、{summary_json_path}、{report_path}")


if __name__ == "__main__":
    main()
