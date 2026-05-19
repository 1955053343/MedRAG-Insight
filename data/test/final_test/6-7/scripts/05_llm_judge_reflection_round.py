# -*- coding: utf-8 -*-
"""
脚本用途：
为 6.7 单组固定三轮实验导出网页端 LLM Judge 提示词，或导入网页端 Judge 结果并按轮次汇总。
输入文件：
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/answer_quality_metrics_details.jsonl（优先）或 trace_details.jsonl
- data/test/final_test/6-7/prompts/llm_judge_prompt.txt
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/llm_judge_result.jsonl（导入时）
输出文件：
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/llm_judge_requests.jsonl
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/llm_judge_prompt_bundle.md
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/llm_judge_prompt_bundle_parts/*.md
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/llm_judge_prompt_docs/*.md
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/llm_judge_details.jsonl/csv
- data/test/final_test/6-7/outputs/reflection_round/{run_time}/llm_judge_summary_by_round.csv/json
- data/test/final_test/6-7/reports/llm_judge_report_{run_time}.md
是否调用大语言模型：
- 不调用；仅导出或导入网页端 Judge 材料
是否调用图谱：
- 不直接调用；仅读取已有 graph_context 摘要
是否高成本：
- 否
是否会改变系统状态：
- 不会；仅在 6-7 目录下读写文件
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from common_reflection_round import (
    EXP_ROOT,
    ProgressLogger,
    ensure_dir,
    load_eval_rows,
    markdown_table,
    resolve_latest_reflection_round_run,
    save_csv,
    save_json,
    save_jsonl,
    save_text,
    safe_float,
    shorten,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="导出或导入 6.7 固定三轮 Judge 材料")
    parser.add_argument("--run-dir", type=str, default="", help="指定 reflection_round 输出目录")
    parser.add_argument("--latest", action="store_true", help="使用最新输出目录")
    parser.add_argument("--sample-size", type=int, default=20, help="最多导出多少条样本（每轮）")
    parser.add_argument("--resume", action="store_true", help="保留已有单样本 Markdown")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划")
    parser.add_argument("--mode", type=str, default="auto", choices=["auto", "export", "import"], help="导出或导入")
    parser.add_argument("--bundle-parts", type=int, default=3, help="大 bundle 拆成几份")
    parser.add_argument("--result-path", type=str, default="", help="手工 Judge 结果路径")
    return parser.parse_args()


def build_request_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "sample_id": row.get("sample_id"),
        "group_name": f"round_{row.get('round_index')}",
        "round_index": row.get("round_index"),
        "query": row.get("query"),
        "references": row.get("answers") or [],
        "answer": row.get("answer_clean") or "",
        "sources": (row.get("source_documents") or [])[:3],
        "graph_context": shorten(row.get("graph_context") or "", 800),
        "reflection_summary": shorten(json.dumps(row.get("reflection_trace") or {}, ensure_ascii=False), 1200),
    }


def render_prompt_markdown(prompt_template: str, req: Dict[str, Any]) -> str:
    text = str(prompt_template)
    replacements = {
        "{query}": str(req["query"]),
        "{references}": json.dumps(req["references"], ensure_ascii=False, indent=2),
        "{answer}": str(req["answer"]),
        "{sources}": json.dumps(req["sources"], ensure_ascii=False, indent=2),
        "{graph_context}": str(req["graph_context"]),
        "{reflection_summary}": str(req["reflection_summary"]),
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    return "\n".join(
        [
            f"# LLM Judge Request: round_{req['round_index']} / {req['sample_id']}",
            "",
            "## Prompt",
            "",
            "```text",
            text,
            "```",
            "",
        ]
    ) + "\n"


def normalize_judge_row(row: Dict[str, Any]) -> Dict[str, Any]:
    group_name = str(row.get("group_name") or row.get("judge_group") or "")
    return {
        "sample_id": str(row.get("sample_id") or ""),
        "group_name": group_name,
        "round_index": int(str(group_name).replace("round_", "") or row.get("round_index") or 0),
        "judge_label": str(row.get("label") or row.get("judge_label") or "uncertain"),
        "judge_score": safe_float(row.get("score") or row.get("judge_score"), 0.0),
        "evidence_supported": bool(row.get("evidence_supported")),
        "judge_reason": str(row.get("reason") or row.get("judge_reason") or ""),
        "main_error_type": str(row.get("main_error_type") or ""),
    }


def summarize_judge_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    summary_rows: List[Dict[str, Any]] = []
    for round_index in (1, 2, 3):
        round_rows = [row for row in rows if int(row.get("round_index") or 0) == round_index]
        sample_count = len(round_rows)
        summary = {
            "round_index": round_index,
            "sample_count": sample_count,
            "judge_score_mean": round(sum(safe_float(r.get("judge_score"), 0.0) for r in round_rows) / max(sample_count, 1), 6),
            "evidence_supported_rate": round(sum(1 for r in round_rows if r.get("evidence_supported")) / max(sample_count, 1), 6),
            "correct_count": sum(1 for r in round_rows if str(r.get("judge_label")) == "correct"),
            "partially_correct_count": sum(1 for r in round_rows if str(r.get("judge_label")) == "partially_correct"),
            "wrong_count": sum(1 for r in round_rows if str(r.get("judge_label")) == "wrong"),
            "unsupported_count": sum(1 for r in round_rows if str(r.get("judge_label")) == "unsupported"),
            "uncertain_count": sum(1 for r in round_rows if str(r.get("judge_label")) == "uncertain"),
        }
        summary_rows.append(summary)
    return summary_rows


def load_manual_judge_rows(path: Path) -> List[Dict[str, Any]]:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    if text.startswith("["):
        payload = json.loads(text)
        return [dict(item) for item in payload if isinstance(item, dict)]
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_reflection_round_run(args.run_dir if args.run_dir else None)
    result_path = Path(args.result_path) if args.result_path else (run_dir / "llm_judge_result.jsonl")
    if not result_path.is_absolute():
        result_path = run_dir / result_path
    mode = args.mode
    if mode == "auto":
        mode = "import" if result_path.exists() else "export"

    if mode == "import":
        raw_rows = load_manual_judge_rows(result_path)
        normalized_rows = [normalize_judge_row(row) for row in raw_rows]
        summary_rows = summarize_judge_rows(normalized_rows)
        details_path = run_dir / "llm_judge_details.jsonl"
        details_csv = run_dir / "llm_judge_details.csv"
        summary_csv = run_dir / "llm_judge_summary_by_round.csv"
        summary_json = run_dir / "llm_judge_summary_by_round.json"
        report_md = EXP_ROOT / "reports" / f"llm_judge_report_{run_dir.name}.md"
        save_jsonl(details_path, normalized_rows)
        if normalized_rows:
            save_csv(details_csv, normalized_rows, normalized_rows[0].keys())
        save_csv(summary_csv, summary_rows, summary_rows[0].keys() if summary_rows else [])
        save_json(summary_json, summary_rows)
        lines = [
            f"# 6.7 LLM Judge 导入报告（{run_dir.name}）",
            "",
            markdown_table(
                ["轮次", "Samples", "Judge Score", "Evidence Support", "Correct", "Partial", "Wrong"],
                [
                    [
                        row["round_index"],
                        row["sample_count"],
                        row["judge_score_mean"],
                        row["evidence_supported_rate"],
                        row["correct_count"],
                        row["partially_correct_count"],
                        row["wrong_count"],
                    ]
                    for row in summary_rows
                ],
            ) if summary_rows else "- 当前无可用 Judge 结果",
        ]
        save_text(report_md, "\n".join(lines) + "\n")
        print(f"[DONE] 已导入 6.7 LLM Judge 结果：{details_path}、{summary_csv}、{summary_json}、{report_md}")
        return

    metrics_path = run_dir / "answer_quality_metrics_details.jsonl"
    trace_path = run_dir / "trace_details.jsonl"
    base_rows = load_eval_rows(metrics_path if metrics_path.exists() else trace_path)
    requests_rows = [build_request_row(row) for row in base_rows[: max(1, int(args.sample_size) * 3)]]
    prompt_template = (EXP_ROOT / "prompts" / "llm_judge_prompt.txt").read_text(encoding="utf-8")

    requests_path = run_dir / "llm_judge_requests.jsonl"
    bundle_path = run_dir / "llm_judge_prompt_bundle.md"
    prompt_docs_dir = run_dir / "llm_judge_prompt_docs"
    report_md = EXP_ROOT / "reports" / f"llm_judge_report_{run_dir.name}.md"

    plan = {
        "run_dir": str(run_dir),
        "sample_size": int(args.sample_size),
        "planned_request_count": len(requests_rows),
        "requests_path": str(requests_path),
        "bundle_path": str(bundle_path),
        "prompt_docs_dir": str(prompt_docs_dir),
        "dry_run": bool(args.dry_run),
    }
    print("[PLAN] 6.7 LLM Judge Markdown 导出计划")
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    if args.dry_run:
        return

    ensure_dir(prompt_docs_dir)
    save_jsonl(requests_path, requests_rows)
    progress = ProgressLogger(total=max(len(requests_rows), 1), label="llm_judge_export", every=1)
    bundle_parts: List[str] = ["# 6.7 LLM Judge Prompt Bundle", ""]
    for idx, req in enumerate(requests_rows, start=1):
        file_name = f"round_{req['round_index']}__{req['sample_id']}.md"
        md_path = prompt_docs_dir / file_name
        md_text = render_prompt_markdown(prompt_template, req)
        if not (args.resume and md_path.exists()):
            save_text(md_path, md_text)
        bundle_parts.append("---\n")
        bundle_parts.append(md_text)
        progress.tick(idx, extra=f"round={req.get('round_index')} | sample={req.get('sample_id')}")
    save_text(bundle_path, "\n".join(bundle_parts).strip() + "\n")

    split_dir = run_dir / "llm_judge_prompt_bundle_parts"
    ensure_dir(split_dir)
    chunk_size = max(1, (len(requests_rows) + max(1, args.bundle_parts) - 1) // max(1, args.bundle_parts))
    for part_idx in range(max(1, args.bundle_parts)):
        start = part_idx * chunk_size
        end = min((part_idx + 1) * chunk_size, len(requests_rows))
        if start >= len(requests_rows):
            break
        part_reqs = requests_rows[start:end]
        part_lines = [f"# 6.7 LLM Judge Prompt Bundle Part {part_idx + 1}", ""]
        for req in part_reqs:
            part_lines.append("---\n")
            part_lines.append(render_prompt_markdown(prompt_template, req))
        save_text(split_dir / f"llm_judge_prompt_bundle_part{part_idx + 1:02d}.md", "\n".join(part_lines).strip() + "\n")

    save_text(report_md, f"# 6.7 LLM Judge 导出报告（{run_dir.name}）\n\n- request_count: `{len(requests_rows)}`\n")
    print(f"[DONE] 已导出 6.7 LLM Judge Prompt：{requests_path}、{bundle_path}、{prompt_docs_dir}")


if __name__ == "__main__":
    main()
