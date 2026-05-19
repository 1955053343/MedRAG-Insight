# -*- coding: utf-8 -*-
"""
本脚本用于从 6.3 正式检索实验结果中筛选 6.4“自反思检索优化实验”所需的 historical_hard 历史困难样本。
输入文件：6.3 目录下的正式改写测试集、知识库组织方式 details.jsonl、检索策略 details.jsonl、rerank 排名变化文件、失败案例文件。
输出文件：data/test/final_test/6-4/outputs/historical_hard_cases_100.jsonl、historical_hard_cases_100.csv、reports/historical_hard_cases_report.md。
是否调用大模型：不会。
是否会改变知识库或向量库状态：不会，只读取已有实验输出。
运行风险：低风险；若 6.3 结果目录或字段结构变化，脚本会尽量自动适配，并在报告中说明无法恢复的字段。
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]
FINAL_63_ROOT = PROJECT_ROOT / "data" / "test" / "final_test" / "6-3"


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_text(path: Path, content: str) -> None:
    ensure_dir(path.parent)
    path.write_text(content, encoding="utf-8")


def save_json(path: Path, payload: Any) -> None:
    ensure_dir(path.parent)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def save_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def save_csv(path: Path, rows: Sequence[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def latest_subdir(base: Path) -> Optional[Path]:
    if not base.exists():
        return None
    dirs = [p for p in base.iterdir() if p.is_dir()]
    if not dirs:
        return None
    dirs.sort(key=lambda p: p.name)
    return dirs[-1]


def markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def shorten(text: Any, limit: int = 120) -> str:
    text = str(text or "").replace("\n", " ").strip()
    if len(text) <= limit:
        return text
    return text[:limit] + "..."


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Select historical hard cases from 6.3 retrieval experiment outputs.")
    parser.add_argument("--eval-set", default="")
    parser.add_argument("--kb-details", default="")
    parser.add_argument("--strategy-details", default="")
    parser.add_argument("--rerank-rank-changes", default="")
    parser.add_argument("--failure-cases", default="")
    parser.add_argument("--target-count", type=int, default=100)
    parser.add_argument("--quota-top5-hit-top1-wrong", type=int, default=50)
    parser.add_argument("--quota-top5-miss-related", type=int, default=30)
    parser.add_argument("--quota-strategy-disagreement", type=int, default=20)
    return parser.parse_args()


def resolve_path(arg_value: str, fallback: Path) -> Path:
    if arg_value:
        path = Path(arg_value)
        return path if path.is_absolute() else PROJECT_ROOT / path
    return fallback


def find_formal_rewritten_eval_set() -> Path:
    candidate = FINAL_63_ROOT / "outputs" / "eval_sets" / "qa_retrieval_formal_500_rewrite_rewritten.jsonl"
    if candidate.exists():
        return candidate
    eval_dir = FINAL_63_ROOT / "outputs" / "eval_sets"
    candidates = sorted(eval_dir.glob("*formal*rewritten*.jsonl"))
    if candidates:
        return candidates[-1]
    raise FileNotFoundError("未找到 6.3 的正式改写测试集。")


def find_latest_details(base_name: str, file_name: str) -> Path:
    base_dir = FINAL_63_ROOT / "outputs" / base_name
    latest = latest_subdir(base_dir)
    if latest is None:
        raise FileNotFoundError(f"未找到 {base_name} 的输出目录。")
    path = latest / file_name
    if not path.exists():
        raise FileNotFoundError(f"未找到文件：{path}")
    return path


def find_gold_rank(row: Dict[str, Any]) -> Optional[int]:
    gold_qid = str(row.get("question_id") or "")
    for item in row.get("top_k_results") or []:
        if str(item.get("question_id") or "") == gold_qid:
            return safe_int(item.get("rank"), default=0) or None
    return None


def top1_question_id(row: Dict[str, Any]) -> Optional[str]:
    top_results = row.get("top_k_results") or []
    if not top_results:
        return None
    qid = str(top_results[0].get("question_id") or "").strip()
    return qid or None


def top1_preview(row: Dict[str, Any]) -> str:
    top_results = row.get("top_k_results") or []
    if not top_results:
        return ""
    return shorten(top_results[0].get("content_preview", ""), 160)


def build_eval_lookup(rows: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {str(row["sample_id"]): row for row in rows}


def build_strategy_index(rows: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Dict[str, Any]]]:
    index: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(dict)
    for row in rows:
        sample_id = str(row.get("sample_id") or "")
        strategy = str(row.get("strategy") or "")
        if sample_id and strategy:
            index[sample_id][strategy] = row
    return index


def build_failure_map(rows: Sequence[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    mapping: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        sample_id = str(row.get("sample_id") or "")
        if sample_id:
            mapping[sample_id].append(row)
    return mapping


def choose_base_row(
    sample_id: str,
    strategy_rows: Dict[str, Dict[str, Dict[str, Any]]],
    preferred: Sequence[str],
) -> Optional[Tuple[str, Dict[str, Any]]]:
    rows = strategy_rows.get(sample_id, {})
    for name in preferred:
        if name in rows:
            return name, rows[name]
    if rows:
        name = sorted(rows.keys())[0]
        return name, rows[name]
    return None


def build_output_row(
    *,
    sample: Dict[str, Any],
    source_type: str,
    base_strategy: str,
    base_row: Dict[str, Any],
    source_detail_file: Path,
    notes: str,
) -> Dict[str, Any]:
    return {
        "sample_id": sample.get("sample_id"),
        "subset": "historical_hard",
        "source_type": source_type,
        "question_id": sample.get("question_id"),
        "query": sample.get("question") or sample.get("rewritten_question") or "",
        "original_question": sample.get("original_question", ""),
        "answers": sample.get("answers", []),
        "base_strategy": base_strategy,
        "base_hit_at_1": safe_int(base_row.get("hit_at_1"), 0),
        "base_hit_at_5": safe_int(base_row.get("hit_at_5"), 0),
        "base_rank": find_gold_rank(base_row),
        "base_top1_question_id": top1_question_id(base_row),
        "base_top1_content_preview": top1_preview(base_row),
        "source_detail_file": str(source_detail_file),
        "notes": notes,
    }


def main() -> None:
    args = parse_args()
    start = time.perf_counter()

    ensure_dir(EXP_ROOT / "scripts")
    ensure_dir(EXP_ROOT / "configs")
    ensure_dir(EXP_ROOT / "outputs")
    ensure_dir(EXP_ROOT / "reports")
    ensure_dir(EXP_ROOT / "figures")

    eval_set_path = resolve_path(args.eval_set, find_formal_rewritten_eval_set())
    kb_details_path = resolve_path(args.kb_details, find_latest_details("kb_organization", "details.jsonl"))
    strategy_details_path = resolve_path(args.strategy_details, find_latest_details("retrieval_strategies", "details.jsonl"))
    rerank_changes_path = resolve_path(args.rerank_rank_changes, find_latest_details("rerank_rank_changes", "rank_changes.jsonl"))
    failure_cases_path = resolve_path(args.failure_cases, find_latest_details("failure_analysis", "failure_cases.jsonl"))

    print("[START] 选择 6.4 historical_hard 历史困难样本")
    print(f"[INPUT] eval_set={eval_set_path}")
    print(f"[INPUT] kb_details={kb_details_path}")
    print(f"[INPUT] strategy_details={strategy_details_path}")
    print(f"[INPUT] rerank_rank_changes={rerank_changes_path}")
    print(f"[INPUT] failure_cases={failure_cases_path}")

    eval_rows = load_jsonl(eval_set_path)
    kb_rows = load_jsonl(kb_details_path)
    strategy_rows = load_jsonl(strategy_details_path)
    rerank_rows = load_jsonl(rerank_changes_path)
    failure_rows = load_jsonl(failure_cases_path)

    print(
        f"[LOAD] eval={len(eval_rows)} | kb_details={len(kb_rows)} | "
        f"strategy_details={len(strategy_rows)} | rerank_changes={len(rerank_rows)} | "
        f"failure_cases={len(failure_rows)}"
    )

    eval_lookup = build_eval_lookup(eval_rows)
    strategy_index = build_strategy_index(strategy_rows)
    failure_map = build_failure_map(failure_rows)
    rerank_map = {str(row.get("sample_id")): row for row in rerank_rows}
    kb_question_only_map = {
        str(row.get("sample_id")): row
        for row in kb_rows
        if str(row.get("kb_name") or "") == "test2_qa_question_only"
    }

    selected: List[Dict[str, Any]] = []
    selected_ids: set[str] = set()
    selected_counter: Counter = Counter()
    missing_field_counter: Counter = Counter()

    def add_sample(row: Dict[str, Any]) -> bool:
        sample_id = str(row.get("sample_id") or "")
        if not sample_id or sample_id in selected_ids:
            return False
        selected.append(row)
        selected_ids.add(sample_id)
        selected_counter[row["source_type"]] += 1
        if not row.get("original_question"):
            missing_field_counter["original_question"] += 1
        if not row.get("answers"):
            missing_field_counter["answers"] += 1
        return True

    # 1. Top5 命中但 Top1 错误
    top5_hit_top1_wrong_candidates: List[Tuple[int, str, Dict[str, Any], str]] = []
    strategy_priority = ["dense", "hybrid_rerank", "hybrid", "bm25"]
    for sample_id, by_strategy in strategy_index.items():
        sample = eval_lookup.get(sample_id)
        if not sample:
            continue
        for priority, strategy_name in enumerate(strategy_priority):
            row = by_strategy.get(strategy_name)
            if not row:
                continue
            if safe_int(row.get("hit_at_5"), 0) == 1 and safe_int(row.get("hit_at_1"), 0) == 0:
                rank = find_gold_rank(row) or 999
                notes = f"gold question 已进入 Top5，但 Top1 错误；{strategy_name} 下 gold rank={rank}。"
                top5_hit_top1_wrong_candidates.append((priority, sample_id, row, notes))
                break

    top5_hit_top1_wrong_candidates.sort(key=lambda x: (x[0], find_gold_rank(x[2]) or 999, x[1]))
    for idx, (_, sample_id, base_row, notes) in enumerate(top5_hit_top1_wrong_candidates, start=1):
        sample = eval_lookup[sample_id]
        strategy_name = str(base_row["strategy"])
        add_sample(
            build_output_row(
                sample=sample,
                source_type="top5_hit_top1_wrong",
                base_strategy=strategy_name,
                base_row=base_row,
                source_detail_file=strategy_details_path,
                notes=notes,
            )
        )
        if idx % 20 == 0 or idx == len(top5_hit_top1_wrong_candidates):
            elapsed = time.perf_counter() - start
            print(
                f"[PROGRESS] stage=top5_hit_top1_wrong | scanned={idx}/{len(top5_hit_top1_wrong_candidates)} "
                f"| selected={selected_counter['top5_hit_top1_wrong']} | elapsed={elapsed:.1f}s"
            )
        if selected_counter["top5_hit_top1_wrong"] >= args.quota_top5_hit_top1_wrong:
            break

    # 2. Top5 未命中但主题相关
    top5_miss_related_candidates: List[Tuple[int, str, Dict[str, Any], str]] = []
    miss_priority = ["dense", "hybrid", "hybrid_rerank", "bm25"]
    for sample_id, by_strategy in strategy_index.items():
        if sample_id in selected_ids:
            continue
        sample = eval_lookup.get(sample_id)
        if not sample:
            continue
        for priority, strategy_name in enumerate(miss_priority):
            base_row = by_strategy.get(strategy_name)
            if not base_row or safe_int(base_row.get("hit_at_5"), 0) == 1:
                continue
            recovery = [
                other_name
                for other_name, other_row in by_strategy.items()
                if other_name != strategy_name and safe_int(other_row.get("hit_at_5"), 0) == 1
            ]
            failure_types = [item.get("failure_type", "") for item in failure_map.get(sample_id, [])]
            if recovery or failure_types:
                reason = []
                if recovery:
                    reason.append(f"同一样本在 {', '.join(sorted(recovery))} 中 Top5 已命中")
                if failure_types:
                    reason.append(f"失败分析类型：{'/'.join(sorted(set(failure_types)))}")
                notes = f"{strategy_name} 下 Top5 未命中，但存在主题相关证据；" + "；".join(reason) + "。"
                top5_miss_related_candidates.append((priority, sample_id, base_row, notes))
                break

    top5_miss_related_candidates.sort(key=lambda x: (x[0], x[1]))
    for idx, (_, sample_id, base_row, notes) in enumerate(top5_miss_related_candidates, start=1):
        sample = eval_lookup[sample_id]
        add_sample(
            build_output_row(
                sample=sample,
                source_type="top5_miss_related",
                base_strategy=str(base_row["strategy"]),
                base_row=base_row,
                source_detail_file=strategy_details_path,
                notes=notes,
            )
        )
        if idx % 20 == 0 or idx == len(top5_miss_related_candidates):
            elapsed = time.perf_counter() - start
            print(
                f"[PROGRESS] stage=top5_miss_related | scanned={idx}/{len(top5_miss_related_candidates)} "
                f"| selected={selected_counter['top5_miss_related']} | elapsed={elapsed:.1f}s"
            )
        if selected_counter["top5_miss_related"] >= args.quota_top5_miss_related:
            break

    # 3. Dense / Hybrid / Rerank 结果不一致
    disagreement_candidates: List[Tuple[int, str, Dict[str, Any], str]] = []
    for sample_id, by_strategy in strategy_index.items():
        if sample_id in selected_ids:
            continue
        sample = eval_lookup.get(sample_id)
        if not sample:
            continue
        compare_names = [name for name in ["dense", "hybrid", "hybrid_rerank"] if name in by_strategy]
        if len(compare_names) < 2:
            continue
        top1_qids = {name: top1_question_id(by_strategy[name]) for name in compare_names}
        hit1_flags = {name: safe_int(by_strategy[name].get("hit_at_1"), 0) for name in compare_names}
        unique_top1 = {qid for qid in top1_qids.values() if qid}
        unique_hit1 = set(hit1_flags.values())
        if len(unique_top1) <= 1 and len(unique_hit1) <= 1:
            continue
        base_pick = choose_base_row(sample_id, strategy_index, ["dense", "hybrid_rerank", "hybrid"])
        if not base_pick:
            continue
        base_strategy_name, base_row = base_pick
        severity = len(unique_top1) * 10 + len(unique_hit1)
        notes = (
            "Dense / Hybrid / Rerank 结果不一致；"
            f"top1_qids={top1_qids}；hit_at_1={hit1_flags}。"
        )
        disagreement_candidates.append((severity * -1, sample_id, base_row, base_strategy_name, notes))

    disagreement_candidates.sort(key=lambda x: (x[0], x[1]))
    for idx, (_, sample_id, base_row, base_strategy_name, notes) in enumerate(disagreement_candidates, start=1):
        sample = eval_lookup[sample_id]
        add_sample(
            build_output_row(
                sample=sample,
                source_type="strategy_disagreement",
                base_strategy=base_strategy_name,
                base_row=base_row,
                source_detail_file=strategy_details_path,
                notes=notes,
            )
        )
        if idx % 20 == 0 or idx == len(disagreement_candidates):
            elapsed = time.perf_counter() - start
            print(
                f"[PROGRESS] stage=strategy_disagreement | scanned={idx}/{len(disagreement_candidates)} "
                f"| selected={selected_counter['strategy_disagreement']} | elapsed={elapsed:.1f}s"
            )
        if selected_counter["strategy_disagreement"] >= args.quota_strategy_disagreement:
            break

    # 4. 完全失败补充
    complete_failure_candidates: List[Tuple[str, Dict[str, Any], str, str]] = []
    for sample_id, by_strategy in strategy_index.items():
        if sample_id in selected_ids:
            continue
        sample = eval_lookup.get(sample_id)
        if not sample:
            continue
        if not by_strategy:
            continue
        if all(safe_int(row.get("hit_at_5"), 0) == 0 for row in by_strategy.values()):
            base_pick = choose_base_row(sample_id, strategy_index, ["dense", "hybrid", "hybrid_rerank", "bm25"])
            if not base_pick:
                continue
            base_strategy_name, base_row = base_pick
            failure_types = [item.get("failure_type", "") for item in failure_map.get(sample_id, [])]
            notes = "所有检索策略在 Top5 内均未命中；"
            if failure_types:
                notes += f"失败分析类型：{'/'.join(sorted(set(failure_types)))}。"
            complete_failure_candidates.append((sample_id, base_row, base_strategy_name, notes))

    # 若总数不足 100，用完整失败样本补齐
    for idx, (sample_id, base_row, base_strategy_name, notes) in enumerate(complete_failure_candidates, start=1):
        if len(selected) >= args.target_count:
            break
        sample = eval_lookup[sample_id]
        add_sample(
            build_output_row(
                sample=sample,
                source_type="complete_failure",
                base_strategy=base_strategy_name,
                base_row=base_row,
                source_detail_file=strategy_details_path,
                notes=notes,
            )
        )
        if idx % 10 == 0 or idx == len(complete_failure_candidates):
            elapsed = time.perf_counter() - start
            print(
                f"[PROGRESS] stage=complete_failure | scanned={idx}/{len(complete_failure_candidates)} "
                f"| selected={selected_counter['complete_failure']} | elapsed={elapsed:.1f}s"
            )

    # 最后兜底：从其余困难样本补齐
    if len(selected) < args.target_count:
        fallback_rows: List[Tuple[str, Dict[str, Any], str]] = []
        for sample_id, by_strategy in strategy_index.items():
            if sample_id in selected_ids:
                continue
            sample = eval_lookup.get(sample_id)
            if not sample:
                continue
            base_pick = choose_base_row(sample_id, strategy_index, ["dense", "hybrid_rerank", "hybrid", "bm25"])
            if not base_pick:
                continue
            base_strategy_name, base_row = base_pick
            if safe_int(base_row.get("hit_at_1"), 0) == 0 or safe_int(base_row.get("hit_at_5"), 0) == 0:
                fallback_rows.append((sample_id, base_row, base_strategy_name))

        for idx, (sample_id, base_row, base_strategy_name) in enumerate(fallback_rows, start=1):
            if len(selected) >= args.target_count:
                break
            sample = eval_lookup[sample_id]
            add_sample(
                build_output_row(
                    sample=sample,
                    source_type="fallback_hard",
                    base_strategy=base_strategy_name,
                    base_row=base_row,
                    source_detail_file=strategy_details_path,
                    notes="常规困难补齐样本：基础策略未能稳定命中 Top1 或 Top5。",
                )
            )
            if idx % 20 == 0 or idx == len(fallback_rows):
                elapsed = time.perf_counter() - start
                print(
                    f"[PROGRESS] stage=fallback_hard | scanned={idx}/{len(fallback_rows)} "
                    f"| selected={selected_counter['fallback_hard']} | elapsed={elapsed:.1f}s"
                )

    final_rows = selected[: args.target_count]

    # CSV 扁平化
    csv_rows: List[Dict[str, Any]] = []
    for row in final_rows:
        flat = dict(row)
        flat["answers"] = " || ".join(str(x) for x in row.get("answers", []))
        csv_rows.append(flat)

    output_jsonl = EXP_ROOT / "outputs" / "historical_hard_cases_100.jsonl"
    output_csv = EXP_ROOT / "outputs" / "historical_hard_cases_100.csv"
    report_path = EXP_ROOT / "reports" / "historical_hard_cases_report.md"

    save_jsonl(output_jsonl, final_rows)
    save_csv(
        output_csv,
        csv_rows,
        fieldnames=[
            "sample_id",
            "subset",
            "source_type",
            "question_id",
            "query",
            "original_question",
            "answers",
            "base_strategy",
            "base_hit_at_1",
            "base_hit_at_5",
            "base_rank",
            "base_top1_question_id",
            "base_top1_content_preview",
            "source_detail_file",
            "notes",
        ],
    )

    source_counter = Counter(row["source_type"] for row in final_rows)
    base_strategy_counter = Counter(row["base_strategy"] for row in final_rows)
    source_files = {
        "eval_set": str(eval_set_path),
        "kb_details": str(kb_details_path),
        "strategy_details": str(strategy_details_path),
        "rerank_rank_changes": str(rerank_changes_path),
        "failure_cases": str(failure_cases_path),
    }
    save_json(
        EXP_ROOT / "outputs" / "historical_hard_cases_summary.json",
        {
            "target_count": args.target_count,
            "selected_count": len(final_rows),
            "source_type_counts": dict(source_counter),
            "base_strategy_counts": dict(base_strategy_counter),
            "missing_field_counts": dict(missing_field_counter),
            "source_files": source_files,
        },
    )

    report = "\n".join(
        [
            "# 6.4 historical_hard 历史困难样本筛选报告",
            "",
            "## 1. 任务说明",
            "",
            "- 目标：从 6.3 正式检索实验结果中筛选用于 6.4 自反思检索优化实验的历史困难样本。",
            "- 本次仅构建测试集，不调用大模型，不重建知识库，不修改向量库状态。",
            "",
            "## 2. 输入来源",
            "",
            markdown_table(
                ["来源", "文件"],
                [[k, v] for k, v in source_files.items()],
            ),
            "",
            "## 3. 筛选结果概览",
            "",
            f"- 目标数量：{args.target_count}",
            f"- 实际筛选数量：{len(final_rows)}",
            f"- 是否满 100 条：{'是' if len(final_rows) >= args.target_count else '否'}",
            "",
            markdown_table(
                ["困难类型", "数量"],
                [[k, v] for k, v in source_counter.items()] if source_counter else [["无", 0]],
            ),
            "",
            "## 4. 基础策略分布",
            "",
            markdown_table(
                ["基础策略", "数量"],
                [[k, v] for k, v in base_strategy_counter.items()] if base_strategy_counter else [["无", 0]],
            ),
            "",
            "## 5. 字段恢复情况",
            "",
            markdown_table(
                ["字段", "无法恢复数量"],
                [[k, v] for k, v in sorted(missing_field_counter.items())] if missing_field_counter else [["无", 0]],
            ),
            "",
            "## 6. 这些样本为什么适合用于自反思实验",
            "",
            "- `top5_hit_top1_wrong`：正确问题已进入候选集，但未排到第一位，最适合测试自反思能否通过改写或策略调整把正确结果推到前面。",
            "- `top5_miss_related`：基础策略未命中 Top5，但其他策略或失败归因表明问题主题仍相关，适合测试自反思是否能改善召回。",
            "- `strategy_disagreement`：Dense / Hybrid / Rerank 结果不一致，说明问题对检索策略较敏感，适合观察自反思是否能稳定结果。",
            "- `complete_failure` / `fallback_hard`：保留少量全失败或常规困难样本，用于补充极端情形，但不会让测试集过度偏向“无解样本”。",
            "",
            "## 7. 说明",
            "",
            "- 若某类样本数量不足，脚本会自动从其他困难类型补齐。",
            "- 若 6.3 输出字段与当前脚本默认假设不完全一致，脚本优先按本地实际字段读取，并在上表中记录缺失字段情况。",
            "",
        ]
    )
    save_text(report_path, report)

    elapsed = time.perf_counter() - start
    print(
        f"[DONE] historical_hard 样本筛选完成 | final={len(final_rows)} | "
        f"elapsed={elapsed:.1f}s | jsonl={output_jsonl} | csv={output_csv} | report={report_path}"
    )


if __name__ == "__main__":
    main()
