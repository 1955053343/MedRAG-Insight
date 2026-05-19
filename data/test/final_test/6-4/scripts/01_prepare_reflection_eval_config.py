# -*- coding: utf-8 -*-
"""
本脚本用于为 6.4“自反思检索优化实验”生成统一配置文件，并准备规范化测试集入口文件。
输入文件：6.4 已构建完成的 reflection_hard_complete_200.jsonl，以及其中拆分出的 historical_hard / hard_rewrite 子集。
输出文件：configs/reflection_eval_config.json、outputs/reflection_eval_set_200.jsonl、outputs/reflection_eval_set_debug_20.jsonl 及对应 CSV。
是否调用大模型：不会。
是否会修改知识库 / 向量库 / Neo4j：不会，只复制/整理 6.4 目录下的测试集文件。
是否高成本：否。
推荐运行方式：
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
python data/test/final_test/6-4/scripts/01_prepare_reflection_eval_config.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from chatchat.settings import Settings

from common_reflection import (
    exp_path,
    load_jsonl,
    save_csv,
    save_json,
    save_jsonl,
    save_text,
    subset_debug_rows,
)


def resolve_reranker_model() -> str:
    local_base = PROJECT_ROOT / "models" / "BAAI" / "bge-reranker-base"
    local_large = PROJECT_ROOT / "models" / "BAAI" / "bge-reranker-large"
    if local_base.exists():
        return str(local_base)
    if local_large.exists():
        return str(local_large)
    return str(getattr(Settings.kb_settings, "DEFAULT_RERANKER_MODEL", "BAAI/bge-reranker-large"))


def main() -> None:
    start = time.perf_counter()
    print("[START] 生成 6.4 自反思实验统一配置")

    complete_path = exp_path("outputs", "reflection_hard_complete_200.jsonl")
    if not complete_path.exists():
        raise FileNotFoundError(f"未找到完整 6.4 测试集：{complete_path}")

    rows = load_jsonl(complete_path)
    debug_rows = subset_debug_rows(rows, total=20, seed=42)

    eval_jsonl = exp_path("outputs", "reflection_eval_set_200.jsonl")
    eval_csv = exp_path("outputs", "reflection_eval_set_200.csv")
    debug_jsonl = exp_path("outputs", "reflection_eval_set_debug_20.jsonl")
    debug_csv = exp_path("outputs", "reflection_eval_set_debug_20.csv")

    fieldnames = [
        "sample_id",
        "subset",
        "source_type",
        "question_id",
        "query",
        "original_question",
        "answers",
        "notes",
    ]

    save_jsonl(eval_jsonl, rows)
    save_csv(eval_csv, rows, fieldnames)
    save_jsonl(debug_jsonl, debug_rows)
    save_csv(debug_csv, debug_rows, fieldnames)

    default_llm_model = getattr(Settings.model_settings, "DEFAULT_LLM_MODEL", "qwen2.5:7b-instruct")
    reranker_model = resolve_reranker_model()

    config: Dict[str, Any] = {
        "eval_set": "data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl",
        "debug_set": "data/test/final_test/6-4/outputs/reflection_eval_set_debug_20.jsonl",
        "default_kb_name": "test2_qa_question_only",
        "top_k": 5,
        "candidate_k": 20,
        "score_threshold": 0.0,
        "max_rounds_formal": [2, 3],
        "max_rounds_debug": [1, 2, 3],
        "base_strategies": ["dense", "hybrid_rerank"],
        "disable_graph": True,
        "disable_mcp": True,
        "disable_tools": True,
        "disable_personalized": True,
        "disable_web_search": True,
        "disable_temp_kb": True,
        "disable_multimodal": True,
        "save_trace": True,
        "extract_base_from_initial_round": True,
        "timeout_sec": 180,
        "max_retry": 1,
        "seed": 42,
        "llm_model_name": default_llm_model,
        "temperature": 0.1,
        "reflection_score_threshold": 0.75,
        "return_reflection_trace": True,
        "reflection_graph_context_mode": "off",
        "enable_query_rewrite": True,
        "enable_retrieval_evaluation": True,
        "answers_per_question": 2,
        "reranker_model": reranker_model,
        "reranker_max_length": 1024,
        "rerank_top_n": 5,
        "rerank_doc_max_chars": 400,
        "param_mapping_notes": {
            "base_retrieval_metrics": "由第 1 轮 initial_result 提取，不再单独运行 base 组。",
            "final_result": "与源码 run_reflection_rag 一致，使用 best_round 对应结果，而不是最后一轮结果。",
            "fixed_strategy_rule": "每轮都调用真实 adaptive_retrieve / evaluate_retrieval / rewrite_query，但会在路由后重新锁定 retrieval_mode、enable_rerank、enable_graph。",
            "question_id": "默认从 QA-separated 文档 metadata.question_id 读取；test2 baseline 需要 source,row 映射恢复。",
        },
    }

    config_path = exp_path("configs", "reflection_eval_config.json")
    save_json(config_path, config)

    report_lines: List[str] = []
    report_lines.append("# 6.4 自反思实验配置生成报告")
    report_lines.append("")
    report_lines.append(f"- 完整测试集：`{eval_jsonl}`，样本数 `{len(rows)}`。")
    report_lines.append(f"- debug 测试集：`{debug_jsonl}`，样本数 `{len(debug_rows)}`。")
    report_lines.append("- debug 集采用固定随机种子 42，从完整 200 条中按 subset 尽量均衡抽取 20 条。")
    report_lines.append("")
    report_lines.append("## 配置文件")
    report_lines.append("")
    report_lines.append(f"- `configs/reflection_eval_config.json`")
    report_lines.append("")
    report_lines.append("```json")
    report_lines.append(json.dumps(config, ensure_ascii=False, indent=2))
    report_lines.append("```")
    report_lines.append("")
    report_lines.append(f"_处理耗时：{time.perf_counter() - start:.2f}s_")
    save_text(exp_path("reports", "reflection_eval_config_report.md"), "\n".join(report_lines))

    print(
        f"[DONE] 已生成配置与规范化测试集 | eval={len(rows)} | debug={len(debug_rows)} | "
        f"config={config_path}"
    )


if __name__ == "__main__":
    main()
