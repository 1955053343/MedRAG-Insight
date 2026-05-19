# -*- coding: utf-8 -*-
"""
脚本用途：
读取 6.6 回答生成实验明细，计算自动回答质量指标，包括 Answer Similarity、ROUGE-L、
字符级 F1、答案长度、成功率和耗时等，并输出样本级与分组级统计结果。
输入文件：
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/details.jsonl
- data/test/final_test/6-6/configs/answer_quality_eval_config.json
输出文件：
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/answer_quality_metrics_details.csv
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/answer_quality_metrics_details.jsonl
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/answer_quality_summary_by_group.csv
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/answer_quality_summary_by_group.json
- data/test/final_test/6-6/reports/answer_quality_metrics_report_{run_time}.md
是否调用大语言模型：
- 不调用
是否调用图谱：
- 不直接调用；仅统计已有图谱字段
是否高成本：
- 中等；会调用 embedding 模型计算语义相似度
是否会改变系统状态：
- 不会；仅在 6-6 目录下写评价结果
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict, List
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[5]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common_answer_quality import (
    EXP_ROOT,
    EmbeddingSimilarityScorer,
    ProgressLogger,
    char_f1,
    detect_group_names,
    load_eval_rows,
    load_json,
    markdown_table,
    mean_or_zero,
    now_str,
    percentile,
    resolve_latest_answer_quality_run,
    rouge_l_char_f1,
    save_csv,
    save_json,
    save_jsonl,
    save_text,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="计算 6.6 回答质量自动指标")
    parser.add_argument("--run-dir", type=str, default="", help="指定 answer_quality 输出目录")
    parser.add_argument("--latest", action="store_true", help="使用最新输出目录")
    return parser.parse_args()


def summarize_group(rows: List[Dict[str, Any]], group_name: str) -> Dict[str, Any]:
    group_rows = [r for r in rows if r.get("group_name") == group_name]
    latencies = [float(r.get("latency_sec") or 0.0) for r in group_rows if not r.get("error")]
    similarities = [float(r.get("answer_similarity") or 0.0) for r in group_rows]
    rouges = [float(r.get("rouge_l") or 0.0) for r in group_rows]
    f1s = [float(r.get("answer_char_f1") or 0.0) for r in group_rows]
    lengths = [int(r.get("answer_length") or 0) for r in group_rows]
    return {
        "group_name": group_name,
        "sample_count": len(group_rows),
        "success_rate": round(sum(1 for r in group_rows if not r.get("error")) / max(len(group_rows), 1), 6),
        "error_count": sum(1 for r in group_rows if r.get("error")),
        "empty_answer_count": sum(1 for r in group_rows if int(r.get("answer_length") or 0) == 0),
        "answer_similarity_mean": round(mean_or_zero(similarities), 6),
        "rouge_l_mean": round(mean_or_zero(rouges), 6),
        "answer_char_f1_mean": round(mean_or_zero(f1s), 6),
        "average_answer_length": round(mean_or_zero(lengths), 2),
        "latency_mean_sec": round(mean_or_zero(latencies), 6),
        "latency_p95_sec": round(percentile(latencies, 0.95), 6),
        "graph_applied_rate": round(sum(1 for r in group_rows if r.get("graph_context")) / max(len(group_rows), 1), 6),
        "reflection_applied_rate": round(sum(1 for r in group_rows if r.get("reflection_enabled")) / max(len(group_rows), 1), 6),
        "avg_reflection_round_count": round(mean_or_zero([float(r.get("reflection_round_count") or 0) for r in group_rows]), 6),
        "avg_rewrite_count": round(mean_or_zero([float(r.get("rewrite_count") or 0) for r in group_rows]), 6),
    }


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_answer_quality_run(args.run_dir if args.run_dir else None)
    details_path = run_dir / "details.jsonl"
    if not details_path.exists():
        raise FileNotFoundError(f"未找到实验明细：{details_path}")

    config = load_json(EXP_ROOT / "configs" / "answer_quality_eval_config.json")
    detail_rows = load_eval_rows(details_path)
    scorer = EmbeddingSimilarityScorer(config["embedding_model"])
    progress = ProgressLogger(total=len(detail_rows), label="answer_quality_metrics", every=1)

    metric_rows: List[Dict[str, Any]] = []
    for idx, row in enumerate(detail_rows, start=1):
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
        progress.tick(
            idx,
            extra=f"group={row.get('group_name')} | sample={row.get('sample_id')} | error={'yes' if row.get('error') else 'no'}",
        )

    summary_rows = [summarize_group(metric_rows, group_name) for group_name in detect_group_names(metric_rows)]

    details_csv = run_dir / "answer_quality_metrics_details.csv"
    details_jsonl = run_dir / "answer_quality_metrics_details.jsonl"
    summary_csv = run_dir / "answer_quality_summary_by_group.csv"
    summary_json = run_dir / "answer_quality_summary_by_group.json"
    report_md = EXP_ROOT / "reports" / f"answer_quality_metrics_report_{run_dir.name}.md"

    save_jsonl(details_jsonl, metric_rows)
    save_csv(
        details_csv,
        metric_rows,
        [
            "sample_id",
            "group_name",
            "subset",
            "query",
            "gold_question_id",
            "answer_clean",
            "answer_similarity",
            "rouge_l",
            "answer_char_f1",
            "answer_length",
            "latency_sec",
            "reflection_round_count",
            "rewrite_count",
            "error",
        ],
    )
    save_csv(
        summary_csv,
        summary_rows,
        [
            "group_name",
            "sample_count",
            "success_rate",
            "error_count",
            "empty_answer_count",
            "answer_similarity_mean",
            "rouge_l_mean",
            "answer_char_f1_mean",
            "average_answer_length",
            "latency_mean_sec",
            "latency_p95_sec",
            "graph_applied_rate",
            "reflection_applied_rate",
            "avg_reflection_round_count",
            "avg_rewrite_count",
        ],
    )
    save_json(summary_json, summary_rows)

    md = []
    md.append("# 6.6 自动回答质量指标报告")
    md.append("")
    md.append("## 分组结果")
    md.append("")
    md.append(markdown_table(
        ["组别", "样本数", "Answer Similarity", "ROUGE-L", "Char-F1", "平均耗时(s)", "错误数"],
        [
            [
                row["group_name"],
                row["sample_count"],
                row["answer_similarity_mean"],
                row["rouge_l_mean"],
                row["answer_char_f1_mean"],
                row["latency_mean_sec"],
                row["error_count"],
            ]
            for row in summary_rows
        ],
    ))
    md.append("")
    md.append("## 初步观察")
    md.append("")
    md.append("- 本报告按多参考答案中的最大匹配值计算 Answer Similarity、ROUGE-L 与字符级 F1。")
    md.append("- 中文 ROUGE-L 和字符级 F1 采用字符级实现，避免额外分词偏差。")
    md.append("- 图谱与自反思仅统计是否被应用，以及平均轮数、平均改写次数。")
    md.append("")
    md.append("## 需要人工确认")
    md.append("")
    md.append("- 若后续发现生成答案已被业务链路进一步后处理，请在论文中说明 answer_raw / answer_clean 的口径。")
    save_text(report_md, "\n".join(md) + "\n")

    print(f"[DONE] 已输出自动回答质量指标：{details_csv}、{summary_csv}、{report_md}")


if __name__ == "__main__":
    main()
