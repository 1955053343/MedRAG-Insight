# -*- coding: utf-8 -*-
"""
脚本用途：
为 6.6 回答质量实验导出可直接提交给 ChatGPT 网页端的 LLM Judge 评审材料，
并支持将网页端人工评审后保存回来的结果文件导入为后续汇总脚本可直接使用的结构化结果。

输入文件：
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/details.jsonl
- data/test/final_test/6-6/prompts/llm_judge_prompt.txt
- data/test/final_test/6-6/configs/answer_quality_eval_config.json
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/llm_judge_result.jsonl（若存在）

输出文件：
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/llm_judge_requests.jsonl
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/llm_judge_prompt_bundle.md
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/llm_judge_prompt_docs/*.md
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/llm_judge_details.jsonl（导入结果时）
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/llm_judge_details.csv（导入结果时）
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/llm_judge_summary_by_group.csv（导入结果时）
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/llm_judge_summary_by_group.json（导入结果时）
- data/test/final_test/6-6/reports/llm_judge_report_{run_time}.md

是否调用大语言模型：
- 不调用；仅导出网页端 Judge Prompt，或导入人工 Judge 结果

是否调用图谱：
- 不直接调用；只读取已有 graph_context 摘要作为评审输入

是否高成本：
- 否；主要是文件整理、Markdown 生成和结果汇总

是否会改变系统状态：
- 不会；仅在 6-6 目录下写入导出文件和汇总结果
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parents[5]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common_answer_quality import (
    EXP_ROOT,
    ProgressLogger,
    detect_group_names,
    ensure_dir,
    load_eval_rows,
    load_json,
    markdown_table,
    resolve_latest_answer_quality_run,
    save_csv,
    save_json,
    save_jsonl,
    save_text,
    safe_float,
    shorten,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="导出或导入 6.6 LLM Judge 材料")
    parser.add_argument("--run-dir", type=str, default="", help="指定 answer_quality 输出目录")
    parser.add_argument("--latest", action="store_true", help="使用最新输出目录")
    parser.add_argument("--sample-size", type=int, default=50, help="每组最多抽样数量")
    parser.add_argument("--groups", type=str, default="", help="只处理指定实验组，逗号分隔")
    parser.add_argument("--resume", action="store_true", help="保留已有单样本 Markdown，不重复覆盖")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不写文件")
    parser.add_argument(
        "--mode",
        type=str,
        default="auto",
        choices=["auto", "export", "import"],
        help="auto=存在结果则导入，否则导出；export=只导出 Prompt；import=只导入手工结果",
    )
    parser.add_argument(
        "--bundle-parts",
        type=int,
        default=1,
        help="将合并 Prompt 额外拆分成多少个 Markdown 分卷，默认 1 表示不拆分",
    )
    parser.add_argument(
        "--result-path",
        type=str,
        default="",
        help="手工 Judge 结果文件路径；不传时默认读取 run_dir/llm_judge_result.jsonl",
    )
    return parser.parse_args()


def build_request_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "sample_id": row.get("sample_id"),
        "group_name": row.get("group_name"),
        "query": row.get("query"),
        "references": row.get("answers") or [],
        "answer": row.get("answer_clean") or "",
        "sources": (row.get("source_documents") or [])[:3],
        "graph_context": shorten(row.get("graph_context") or "", 800),
        "reflection_summary": shorten(
            json.dumps(row.get("reflection_trace") or {}, ensure_ascii=False),
            1200,
        ),
    }


def render_prompt_markdown(*, prompt_template: str, req: Dict[str, Any]) -> str:
    filled_prompt = str(prompt_template)
    replacements = {
        "{query}": str(req["query"]),
        "{references}": json.dumps(req["references"], ensure_ascii=False, indent=2),
        "{answer}": str(req["answer"]),
        "{sources}": json.dumps(req["sources"], ensure_ascii=False, indent=2),
        "{graph_context}": str(req["graph_context"]),
        "{reflection_summary}": str(req["reflection_summary"]),
    }
    for key, value in replacements.items():
        filled_prompt = filled_prompt.replace(key, value)

    lines: List[str] = []
    lines.append(f"# LLM Judge Request: {req['group_name']} / {req['sample_id']}")
    lines.append("")
    lines.append("## Metadata")
    lines.append("")
    lines.append(f"- group_name: `{req['group_name']}`")
    lines.append(f"- sample_id: `{req['sample_id']}`")
    lines.append("")
    lines.append("## Prompt")
    lines.append("")
    lines.append("```text")
    lines.append(filled_prompt)
    lines.append("```")
    lines.append("")
    lines.append("## Quick Preview")
    lines.append("")
    lines.append(f"- query: {req['query']}")
    lines.append(f"- reference_count: {len(req['references'])}")
    lines.append(f"- source_count: {len(req['sources'])}")
    lines.append(f"- has_graph_context: {'yes' if req['graph_context'] else 'no'}")
    lines.append(
        f"- has_reflection_summary: {'yes' if req['reflection_summary'] and req['reflection_summary'] != '{}' else 'no'}"
    )
    lines.append("")
    return "\n".join(lines) + "\n"


def load_manual_judge_rows(path: Path) -> List[Dict[str, Any]]:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    if text.startswith("["):
        payload = json.loads(text)
        if not isinstance(payload, list):
            raise ValueError(f"Judge 结果不是 JSON 数组：{path}")
        return [dict(item) for item in payload if isinstance(item, dict)]
    rows: List[Dict[str, Any]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def normalize_judge_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "sample_id": str(row.get("sample_id") or ""),
        "group_name": str(row.get("group_name") or ""),
        "judge_label": str(row.get("label") or row.get("judge_label") or "uncertain"),
        "judge_score": safe_float(row.get("score") or row.get("judge_score"), 0.0),
        "evidence_supported": bool(row.get("evidence_supported")),
        "judge_reason": str(row.get("reason") or row.get("judge_reason") or ""),
        "main_error_type": str(row.get("main_error_type") or ""),
    }


def summarize_judge_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_group: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        by_group.setdefault(str(row.get("group_name") or ""), []).append(row)

    label_order = ["correct", "partially_correct", "wrong", "unsupported", "uncertain"]
    summary_rows: List[Dict[str, Any]] = []
    for group_name, group_rows in sorted(by_group.items()):
        sample_count = len(group_rows)
        score_mean = sum(safe_float(r.get("judge_score"), 0.0) for r in group_rows) / max(sample_count, 1)
        support_rate = sum(1 for r in group_rows if r.get("evidence_supported")) / max(sample_count, 1)
        summary: Dict[str, Any] = {
            "group_name": group_name,
            "sample_count": sample_count,
            "judge_score_mean": round(score_mean, 6),
            "evidence_supported_rate": round(support_rate, 6),
        }
        for label in label_order:
            summary[f"{label}_count"] = sum(1 for r in group_rows if str(r.get("judge_label")) == label)
        summary_rows.append(summary)
    return summary_rows


def write_manual_judge_outputs(*, run_dir: Path, result_path: Path, report_out: Path) -> bool:
    if not result_path.exists():
        return False

    raw_rows = load_manual_judge_rows(result_path)
    normalized_rows = [normalize_judge_row(row) for row in raw_rows]
    summary_rows = summarize_judge_rows(normalized_rows)

    details_path = run_dir / "llm_judge_details.jsonl"
    details_csv = run_dir / "llm_judge_details.csv"
    summary_csv = run_dir / "llm_judge_summary_by_group.csv"
    summary_json = run_dir / "llm_judge_summary_by_group.json"

    save_jsonl(details_path, normalized_rows)
    if normalized_rows:
        save_csv(details_csv, normalized_rows, normalized_rows[0].keys())
    if summary_rows:
        save_csv(summary_csv, summary_rows, summary_rows[0].keys())
    save_json(summary_json, summary_rows)

    lines: List[str] = []
    lines.append(f"# 6.6 LLM Judge 导入报告（{run_dir.name}）")
    lines.append("")
    lines.append("## 输入文件")
    lines.append("")
    lines.append(f"- run_dir: `{run_dir}`")
    lines.append(f"- result_path: `{result_path}`")
    lines.append("")
    lines.append("## 汇总结果")
    lines.append("")
    if summary_rows:
        lines.append(
            markdown_table(
                ["Group", "Samples", "Judge Score", "Evidence Support", "Correct", "Partial", "Wrong", "Unsupported", "Uncertain"],
                [
                    [
                        row["group_name"],
                        row["sample_count"],
                        row["judge_score_mean"],
                        row["evidence_supported_rate"],
                        row["correct_count"],
                        row["partially_correct_count"],
                        row["wrong_count"],
                        row["unsupported_count"],
                        row["uncertain_count"],
                    ]
                    for row in summary_rows
                ],
            )
        )
    else:
        lines.append("- 未解析到可用 Judge 结果。")
    lines.append("")
    lines.append("## 输出文件")
    lines.append("")
    lines.append(f"- details: `{details_path}`")
    lines.append(f"- details_csv: `{details_csv}`")
    lines.append(f"- summary_csv: `{summary_csv}`")
    lines.append(f"- summary_json: `{summary_json}`")
    save_text(report_out, "\n".join(lines) + "\n")

    print(
        f"[DONE] 已导入 LLM Judge 结果：{details_path}、{summary_csv}、{summary_json}、{report_out}"
    )
    return True


def export_prompt_materials(
    *,
    run_dir: Path,
    selected_groups: List[str],
    sample_size: int,
    requests_rows: List[Dict[str, Any]],
    prompt_template: str,
    requests_path: Path,
    bundle_path: Path,
    prompt_docs_dir: Path,
    report_out: Path,
    resume: bool,
    bundle_parts_count: int,
) -> None:
    ensure_dir(prompt_docs_dir)
    save_jsonl(requests_path, requests_rows)

    progress = ProgressLogger(total=max(len(requests_rows), 1), label="llm_judge_export", every=1)
    bundle_parts: List[str] = []
    bundle_parts.append("# 6.6 LLM Judge Prompt Bundle")
    bundle_parts.append("")
    bundle_parts.append("该文件用于手动复制到 ChatGPT 网页端进行 Judge 评审。")
    bundle_parts.append("")
    bundle_parts.append("## Summary")
    bundle_parts.append("")
    bundle_parts.append(
        markdown_table(
            ["Group", "Sample Count"],
            [
                [group_name, sum(1 for r in requests_rows if r.get("group_name") == group_name)]
                for group_name in selected_groups
            ],
        )
    )
    bundle_parts.append("")

    for idx, req in enumerate(requests_rows, start=1):
        file_name = f"{req['group_name']}__{req['sample_id']}.md"
        md_path = prompt_docs_dir / file_name
        md_text = render_prompt_markdown(prompt_template=prompt_template, req=req)
        if not (resume and md_path.exists()):
            save_text(md_path, md_text)
        bundle_parts.append("---\n")
        bundle_parts.append(md_text)
        progress.tick(
            idx,
            extra=f"group={req.get('group_name')} | sample={req.get('sample_id')} | file={file_name}",
        )

    save_text(bundle_path, "\n".join(bundle_parts).strip() + "\n")

    bundle_parts_count = max(1, int(bundle_parts_count))
    split_dir = run_dir / "llm_judge_prompt_bundle_parts"
    ensure_dir(split_dir)
    if requests_rows:
        chunk_size = (len(requests_rows) + bundle_parts_count - 1) // bundle_parts_count
        for part_idx in range(bundle_parts_count):
            start = part_idx * chunk_size
            end = min((part_idx + 1) * chunk_size, len(requests_rows))
            if start >= len(requests_rows):
                break
            part_rows = requests_rows[start:end]
            part_lines: List[str] = []
            part_lines.append(f"# 6.6 LLM Judge Prompt Bundle Part {part_idx + 1}")
            part_lines.append("")
            part_lines.append(f"- requests: `{len(part_rows)}`")
            part_lines.append(f"- range: `{start + 1}-{end}` / `{len(requests_rows)}`")
            part_lines.append("")
            for req in part_rows:
                part_lines.append("---\n")
                part_lines.append(render_prompt_markdown(prompt_template=prompt_template, req=req))
            save_text(split_dir / f"llm_judge_prompt_bundle_part{part_idx + 1:02d}.md", "\n".join(part_lines).strip() + "\n")

    report_lines: List[str] = []
    report_lines.append(f"# 6.6 LLM Judge 导出报告（{run_dir.name}）")
    report_lines.append("")
    report_lines.append("## 导出结果")
    report_lines.append("")
    report_lines.append(f"- 运行目录：`{run_dir}`")
    report_lines.append(f"- 抽样实验组：`{', '.join(selected_groups)}`")
    report_lines.append(f"- 每组最多抽样：`{sample_size}`")
    report_lines.append(f"- 实际导出条数：`{len(requests_rows)}`")
    report_lines.append(f"- 请求清单：`{requests_path}`")
    report_lines.append(f"- 合并 Prompt 文档：`{bundle_path}`")
    report_lines.append(f"- 分卷 Prompt 目录：`{split_dir}`")
    report_lines.append(f"- 单样本 Prompt 目录：`{prompt_docs_dir}`")
    report_lines.append("")
    report_lines.append("## 说明")
    report_lines.append("")
    report_lines.append("- 本脚本不调用本地大语言模型。")
    report_lines.append("- 导出的 Markdown 已包含完整 Judge 提示词，可直接复制到 ChatGPT 网页端。")
    report_lines.append("- 网页端返回结果建议另存为 `llm_judge_result.jsonl`，再重新运行本脚本导入。")
    save_text(report_out, "\n".join(report_lines) + "\n")

    print(
        f"[DONE] 已导出 LLM Judge Markdown 材料：{requests_path}、{bundle_path}、{prompt_docs_dir}、{report_out}"
    )


def main() -> None:
    args = parse_args()
    run_dir = resolve_latest_answer_quality_run(args.run_dir if args.run_dir else None)
    details_path = run_dir / "details.jsonl"
    if not details_path.exists():
        raise FileNotFoundError(f"未找到实验明细：{details_path}")

    result_path = Path(args.result_path) if args.result_path else (run_dir / "llm_judge_result.jsonl")
    if not result_path.is_absolute():
        result_path = PROJECT_ROOT / result_path

    report_out = EXP_ROOT / "reports" / f"llm_judge_report_{run_dir.name}.md"

    plan = {
        "run_dir": str(run_dir),
        "sample_size_per_group": int(args.sample_size),
        "result_path": str(result_path),
        "mode": args.mode,
        "bundle_parts": int(args.bundle_parts),
        "dry_run": bool(args.dry_run),
    }
    print("[PLAN] 6.6 LLM Judge 处理计划")
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    if args.dry_run:
        return

    if args.mode in ("auto", "import"):
        imported = write_manual_judge_outputs(run_dir=run_dir, result_path=result_path, report_out=report_out)
        if imported:
            return
        if args.mode == "import":
            raise FileNotFoundError(f"未找到可导入的 Judge 结果文件：{result_path}")

    config = load_json(EXP_ROOT / "configs" / "answer_quality_eval_config.json")
    prompt_path = EXP_ROOT / "prompts" / "llm_judge_prompt.txt"
    prompt_template = prompt_path.read_text(encoding="utf-8")
    detail_rows = load_eval_rows(details_path)
    selected_groups = detect_group_names(detail_rows)
    if args.groups:
        allow = {g.strip() for g in args.groups.split(",") if g.strip()}
        selected_groups = [g for g in selected_groups if g in allow]

    rng = random.Random(int(config.get("seed", 42)))
    sample_rows: List[Dict[str, Any]] = []
    for group_name in selected_groups:
        group_rows = [r for r in detail_rows if r.get("group_name") == group_name]
        rng.shuffle(group_rows)
        sample_rows.extend(group_rows[: max(int(args.sample_size), 0)])

    requests_rows = [build_request_row(row) for row in sample_rows]
    requests_path = run_dir / "llm_judge_requests.jsonl"
    bundle_path = run_dir / "llm_judge_prompt_bundle.md"
    prompt_docs_dir = run_dir / "llm_judge_prompt_docs"

    export_prompt_materials(
        run_dir=run_dir,
        selected_groups=selected_groups,
        sample_size=int(args.sample_size),
        requests_rows=requests_rows,
        prompt_template=prompt_template,
        requests_path=requests_path,
        bundle_path=bundle_path,
        prompt_docs_dir=prompt_docs_dir,
        report_out=report_out,
        resume=bool(args.resume),
        bundle_parts_count=int(args.bundle_parts),
    )


if __name__ == "__main__":
    main()
