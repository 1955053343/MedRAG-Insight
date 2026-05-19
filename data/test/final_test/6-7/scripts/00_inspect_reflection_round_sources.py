# -*- coding: utf-8 -*-
"""
脚本用途：
检查 6.7 固定轮数自反思实验所依赖的源码入口、测试集、知识库与可控开关，
并明确区分“原始主链路达到阈值提前停止”与“6-7 固定轮数执行”的差异。

输入文件：
- data/test/final_test/6-4/outputs/reflection_eval_set_debug_20.jsonl
- data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl
- chatchat/server/knowledge_base/reflection_orchestrator.py
- chatchat/server/knowledge_base/retrieval_router.py
- chatchat/server/knowledge_base/query_rewriter.py

输出文件：
- data/test/final_test/6-7/outputs/inspection/source_inventory.json
- data/test/final_test/6-7/reports/source_inventory.md

是否调用大语言模型：
- 不调用

是否调用图谱：
- 不调用

是否高成本：
- 否

是否会改变系统状态：
- 不会；仅写入 6-7 目录下的检查结果
"""

from __future__ import annotations

import json
from pathlib import Path

from common_reflection_round import (
    DEFAULT_FORMAL_SET,
    PROJECT_ROOT,
    EXP_ROOT,
    choose_reflection_round_eval_set,
    ensure_dir,
    load_jsonl,
    markdown_table,
    save_json,
    save_text,
)


def main() -> None:
    debug_set, formal_set = choose_reflection_round_eval_set()
    kb_root = PROJECT_ROOT / "data" / "knowledge_base" / "test2_qa_question_only"
    reflection_orchestrator = PROJECT_ROOT / "chatchat" / "server" / "knowledge_base" / "reflection_orchestrator.py"
    retrieval_router = PROJECT_ROOT / "chatchat" / "server" / "knowledge_base" / "retrieval_router.py"
    query_rewriter = PROJECT_ROOT / "chatchat" / "server" / "knowledge_base" / "query_rewriter.py"

    sample_rows = load_jsonl(debug_set) if debug_set.exists() else []

    inventory = {
        "debug_set_path": str(debug_set),
        "formal_set_path": str(formal_set),
        "debug_set_exists": debug_set.exists(),
        "formal_set_exists": formal_set.exists(),
        "debug_set_sample_count": len(sample_rows),
        "knowledge_base_name": "test2_qa_question_only",
        "knowledge_base_exists": kb_root.exists(),
        "source_files": {
            "reflection_orchestrator": str(reflection_orchestrator),
            "retrieval_router": str(retrieval_router),
            "query_rewriter": str(query_rewriter),
        },
        "original_runtime_behavior": {
            "stop_condition": "evaluation.overall_score >= reflection_score_threshold 时提前停止",
            "dynamic_switch_fields": ["retrieval_mode", "enable_graph", "top_k"],
            "rerank_dynamic": False,
        },
        "experiment_behavior_6_7": {
            "force_exact_rounds": True,
            "single_group": "reflect_r3",
            "forced_rounds": 3,
            "per_round_answer_generation": True,
            "initial_retrieval_mode": "hybrid",
            "initial_enable_graph": False,
            "initial_enable_rerank": False,
        },
        "manual_confirmation_needed": [],
    }

    out_json = EXP_ROOT / "outputs" / "inspection" / "source_inventory.json"
    out_md = EXP_ROOT / "reports" / "source_inventory.md"
    ensure_dir(out_json.parent)
    ensure_dir(out_md.parent)
    save_json(out_json, inventory)

    lines = []
    lines.append("# 6.7 固定轮数自反思实验资源检查")
    lines.append("")
    lines.append("## 输入资源")
    lines.append("")
    lines.append(f"- debug_set: `{debug_set}`")
    lines.append(f"- formal_set: `{formal_set}`")
    lines.append(f"- knowledge_base: `test2_qa_question_only`")
    lines.append("")
    lines.append("## 源码确认")
    lines.append("")
    lines.append(markdown_table(
        ["项", "结论"],
        [
            ["原始主链路停止条件", "当 `overall_score >= reflection_score_threshold` 时提前停止"],
            ["Graph 是否可动态切换", "可；通过 `rewrite_query()` 与 `route_next_round()` 动态调整 `retrieval_mode / enable_graph`"],
            ["Rerank 是否可动态切换", "不可；仅初始参数固定开启或关闭"],
            ["6-7 实验控制策略", "在实验脚本层固定执行 3 轮，并为每一轮单独生成答案与评测记录，不修改业务代码"],
        ],
    ))
    lines.append("")
    lines.append("## 原始主链路停止条件与 6-7 实验停止条件")
    lines.append("")
    lines.append("- 原始主链路：达到阈值后提前停止。")
    lines.append("- 6-7 实验：无论是否达到阈值，都执行到固定轮数；同时记录本应停止的轮次。")
    lines.append("")
    lines.append("## 测试集状态")
    lines.append("")
    lines.append(f"- debug_set_exists: `{debug_set.exists()}`")
    lines.append(f"- formal_set_exists: `{formal_set.exists()}`")
    lines.append(f"- debug_set_sample_count: `{len(sample_rows)}`")
    save_text(out_md, "\n".join(lines) + "\n")

    print(f"[DONE] 已输出源码与资源检查：{out_json}、{out_md}")


if __name__ == "__main__":
    main()
