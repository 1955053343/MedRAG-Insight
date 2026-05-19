# -*- coding: utf-8 -*-
"""
脚本用途：
按 round1/round2/round3 计算 6.7 单组固定三轮实验在最终回答上的自动质量指标。
输入文件：
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/trace_details.jsonl
- data/test/final_test/6-7/configs/reflection_round_eval_config.json
输出文件：
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/answer_quality_metrics_details.csv
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/answer_quality_metrics_details.jsonl
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/answer_quality_summary_by_round.csv
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/answer_quality_summary_by_round.json
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/answer_quality_summary_by_group.csv
- data/test/final_test/6-7/reports/reflection_round_answer_quality_report_{run_time}.md
是否调用大语言模型：
- 不调用；仅调用 embedding 模型计算语义相似度
是否调用图谱：
- 不直接调用；仅统计已有图谱字段
是否高成本：
- 中等；会调用 embedding 模型
是否会改变系统状态：
- 不会；仅在 6-7 目录下写分析结果
"""

from __future__ import annotations

import argparse
from typing import Any, Dict, List

from common_reflection_round import (
    EXP_ROOT,
    EmbeddingSimilarityScorer,
    ProgressLogger,
    char_f1,
    load_eval_rows,
    load_json,
    markdown_table,
    mean_or_zero,
    percentile,
    resolve_latest_reflection_round_run,
    rouge_l_char_f1,
    save_csv,
    save_json,
    save_jsonl,
    save_text,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="计算 6.7 固定三轮回答质量自动指标")
    parser.add_argument("--run-dir", type=str, default="", help="指定 reflection_round 输出目录")
    parser.add_argument("--latest", action="store_true", help="使用最新输出目录")
    return parser.parse_args()


def summarize_round(rows: List[Dict[str, Any]], round_index: int) -> Dict[str, Any]:
    round_rows = [r for r in rows if int(r.get("round_index") or 0) == round_index]
    latencies = [float(r.get("round_total_latency_sec") or 0.0) for r in round_rows if not r.get("error")]
    similarities = [float(r.get("answer_similarity") or 0.0) for r in round_rows]
    rouges = [float(r.get("rouge_l") or 0.0) for r in round_rows]
    f1s = [float(r.get("answer_char_f1") or 0.0) for r in round_rows]
    lengths = [int(r.get("answer_length") or 0) for r in round_rows]
    return {
        "round_index": round_index,
        "sample_count": len(round_rows),
        "success_rate": round(sum(1 for r in round_rows if not r.get("error")) / max(len(round_rows), 1), 6),
        "error_count": sum(1 for r in round_rows if r.get("error")),
        "empty_answer_count": sum(1 for r in round_rows if int(r.get("answer_length") or 0) == 0),
        "answer_similarity_mean": round(mean_or_zero(similarities), 6),
        "rouge_l_mean": round(mean_or_zero(rouges), 6),
        "answer_char_f1_mean": round(mean_or_zero(f1s), 6),
        "average_answer_length": round(mean_or_zero(lengths), 2),
        "latency_mean_sec": round(mean_or_zero(latencies), 6),
        "latency_p95_sec": round(percentile(latencies, 0.95), 6),
        "graph_applied_rate": round(sum(1 for r in round_rows if r.get("enable_graph")) / max(len(round_rows), 1), 6),
    }


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_reflection_round_run(args.run_dir if args.run_dir else None)
    config = load_json(EXP_ROOT / "configs" / "reflection_round_eval_config.json")
    trace_rows = load_eval_rows(run_dir / "trace_details.jsonl")
    scorer = EmbeddingSimilarityScorer(config["embedding_model"])
    progress = ProgressLogger(total=len(trace_rows), label="reflection_round_answer_quality", every=1)

    metric_rows: List[Dict[str, Any]] = []
    for idx, row in enumerate(trace_rows, start=1):
        refs = row.get("answers") or []
        answer = str(row.get("answer_clean") or "")
        best_sim = 0.0
        best_rouge = 0.0
        best_f1 = 0.0
        if refs and answer:
            best_sim = scorer.similarity(answer, refs)
            best_rouge = max((rouge_l_char_f1(answer, ref) for ref in refs), default=0.0)
            best_f1 = max((char_f1(answer, ref) for ref in refs), default=0.0)
        metric_row = dict(row)
        metric_row.update(
            {
                "answer_similarity": round(best_sim, 6),
                "rouge_l": round(best_rouge, 6),
                "answer_char_f1": round(best_f1, 6),
                "answer_length": len(answer),
            }
        )
        metric_rows.append(metric_row)
        progress.tick(idx, extra=f"round={row.get('round_index')} | sample={row.get('sample_id')}")

    round_rows = [summarize_round(metric_rows, idx) for idx in (1, 2, 3)]
    group_rows = [
        {
            "group_name": "reflect_r3",
            "sample_count": len({str(r.get('sample_id')) for r in metric_rows}),
            "avg_reflection_round_count": 3.0,
            "avg_rewrite_count": round(mean_or_zero([2.0 if int(r.get('round_index') or 0) == 3 else 0.0 for r in metric_rows]), 6),
        }
    ]

    details_csv = run_dir / "answer_quality_metrics_details.csv"
    details_jsonl = run_dir / "answer_quality_metrics_details.jsonl"
    round_csv = run_dir / "answer_quality_summary_by_round.csv"
    round_json = run_dir / "answer_quality_summary_by_round.json"
    group_csv = run_dir / "answer_quality_summary_by_group.csv"
    report_md = EXP_ROOT / "reports" / f"reflection_round_answer_quality_report_{run_dir.name}.md"

    save_jsonl(details_jsonl, metric_rows)
    save_csv(
        details_csv,
        metric_rows,
        [
            "sample_id",
            "round_index",
            "query",
            "gold_question_id",
            "answer_clean",
            "answer_similarity",
            "rouge_l",
            "answer_char_f1",
            "answer_length",
            "round_total_latency_sec",
            "eval_score",
            "error",
        ],
    )
    save_csv(round_csv, round_rows, round_rows[0].keys() if round_rows else [])
    save_json(round_json, round_rows)
    save_csv(group_csv, group_rows, group_rows[0].keys() if group_rows else [])

    lines = [
        "# 6.7 固定三轮回答质量自动指标报告",
        "",
        "## 按轮次结果",
        "",
        markdown_table(
            ["轮次", "Answer Similarity", "ROUGE-L", "Char-F1", "平均耗时(s)"],
            [
                [
                    row["round_index"],
                    row["answer_similarity_mean"],
                    row["rouge_l_mean"],
                    row["answer_char_f1_mean"],
                    row["latency_mean_sec"],
                ]
                for row in round_rows
            ],
        ),
        "",
        "## 说明",
        "",
        "- 本报告按每轮生成答案分别计算自动指标，因此可以直接观察第 1/2/3 轮是否带来回答质量变化。",
    ]
    save_text(report_md, "\n".join(lines) + "\n")
    print(f"[DONE] 已输出 6.7 自动回答质量指标：{details_csv}、{round_csv}、{report_md}")


if __name__ == "__main__":
    main()
