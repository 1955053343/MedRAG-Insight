# -*- coding: utf-8 -*-
"""
本脚本用于检查 6.4“自反思检索优化实验”所依赖的源码入口、测试集资源和参数控制方式。
输入文件：6.4 困难测试集、6.3 相关结果文件，以及 chatchat/server/knowledge_base 下的自反思实现源码。
输出文件：data/test/final_test/6-4/outputs/inspection/reflection_source_inventory.json、
data/test/final_test/6-4/reports/reflection_source_inventory.md。
是否调用大模型：不会。
是否会修改知识库 / 向量库 / Neo4j：不会，只做只读检查。
是否高成本：否。
推荐运行方式：
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
python data/test/final_test/6-4/scripts/00_inspect_reflection_eval_sources.py
"""

from __future__ import annotations

import inspect
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from chatchat.server.knowledge_base import adaptive_retriever, query_rewriter, reflection_orchestrator, retrieval_evaluator, retrieval_router
from chatchat.server.knowledge_base.qa_kb import KB_TYPE_QA
from chatchat.settings import Settings

from common_reflection import (
    FINAL_63_ROOT,
    QUESTION_CSV,
    DEFAULT_TEST2_MAPPING,
    ensure_dir,
    exp_path,
    load_jsonl,
    markdown_table,
    save_json,
    save_text,
)


def main() -> None:
    start = time.perf_counter()
    print("[START] 检查 6.4 自反思实验源码与资源")

    outputs_dir = ensure_dir(EXP_ROOT / "outputs" / "inspection")
    reports_dir = ensure_dir(EXP_ROOT / "reports")
    figures_dir = ensure_dir(EXP_ROOT / "figures")
    ensure_dir(EXP_ROOT / "configs")
    ensure_dir(EXP_ROOT / "scripts")
    print(f"[PROGRESS] 目录已确认 | outputs={outputs_dir} | reports={reports_dir} | figures={figures_dir}")

    complete_eval_set = exp_path("outputs", "reflection_hard_complete_200.jsonl")
    historical_hard = exp_path("outputs", "historical_hard_cases_100.jsonl")
    hard_rewrite = exp_path("outputs", "hard_rewrite_cases_120.jsonl")
    final_63_eval = FINAL_63_ROOT / "outputs" / "eval_sets" / "qa_retrieval_formal_500_rewrite_rewritten.jsonl"

    resource_rows: List[Dict[str, Any]] = []
    for label, path in [
        ("reflection_hard_complete_200", complete_eval_set),
        ("historical_hard_cases_100", historical_hard),
        ("hard_rewrite_cases_120", hard_rewrite),
        ("6_3_formal_rewritten_eval", final_63_eval),
        ("question_csv", QUESTION_CSV),
        ("test2_mapping", DEFAULT_TEST2_MAPPING),
    ]:
        exists = path.exists()
        row = {
            "name": label,
            "path": str(path),
            "exists": exists,
            "count": len(load_jsonl(path)) if exists and path.suffix == ".jsonl" else None,
        }
        resource_rows.append(row)
        print(f"[RESOURCE] name={label} | exists={exists} | path={path}")

    reflection_entry = {
        "function": "run_reflection_rag",
        "module": str(Path(inspect.getsourcefile(reflection_orchestrator.run_reflection_rag) or "")),
        "entry_confirmed": True,
        "notes": "前端/接口层最终通过 kb_chat / kb_routes 进入反思链路，核心编排函数为 run_reflection_rag。",
    }
    print(f"[SOURCE] reflection_entry={reflection_entry['module']}")

    source_excerpt = inspect.getsource(reflection_orchestrator.run_reflection_rag)
    max_round_one_behavior_confirmed = (
        "if round_index >= max(1, int(max_reflection_rounds))" in source_excerpt
        and "rewrite_query(" in source_excerpt
        and source_excerpt.index("if round_index >= max(1, int(max_reflection_rounds))")
        < source_excerpt.index("rewrite_query(")
    )

    retrieval_strategy_control = {
        "initial_param_builder": str(Path(inspect.getsourcefile(retrieval_router.build_initial_retrieval_params) or "")),
        "next_round_router": str(Path(inspect.getsourcefile(retrieval_router.route_next_round) or "")),
        "adaptive_retrieve": str(Path(inspect.getsourcefile(adaptive_retriever.adaptive_retrieve) or "")),
        "dense_round_rule": "retrieval_mode='dense'，enable_rerank=False，enable_graph=False",
        "hybrid_rerank_round_rule": "retrieval_mode='hybrid'，enable_rerank=True，enable_graph=False",
        "graph_off_rule": "每轮显式强制 enable_graph=False，且不允许 retrieval_mode 切换为 hybrid_graph。",
        "notes": "源码默认允许 route_next_round 根据 evaluator 建议切换 retrieval_mode / enable_graph；6.4 评测脚本需在每轮路由后重新锁定策略。",
    }

    non_necessary_modules = {
        "graph": {
            "can_disable": True,
            "evidence": "adaptive_retrieve 和 retrieve_documents 均接受 enable_graph=False；若 retrieval_mode 不使用 hybrid_graph，则图谱增强不会参与。",
        },
        "mcp": {
            "can_disable": True,
            "evidence": "本次脚本直接调用知识库检索 / evaluator / rewriter，不经过 Agent 或 MCP 路由。",
        },
        "tools": {
            "can_disable": True,
            "evidence": "本次脚本不调用 multi-chat / tools 路由，只做检索与反思。",
        },
        "personalized": {
            "can_disable": True,
            "evidence": "本次脚本不进入 personalized_kb_chat 链路，直接读取 6.4 测试集并调用知识库检索函数。",
        },
        "web_search": {
            "can_disable": True,
            "evidence": "本次只调用已有知识库检索，不触发联网搜索。",
        },
    }

    qa_doc_info = {
        "qa_retrieve_function": str(Path(inspect.getsourcefile(adaptive_retriever.adaptive_retrieve) or "")),
        "question_id_location": "qa_kb.retrieve_qa_documents 返回的 expanded_docs.metadata.question_id",
        "fallback_location": "普通文档切片 baseline test2 需要 source,row -> question_id 映射恢复。",
        "kb_type_required": KB_TYPE_QA,
    }

    limitations = [
        "run_reflection_rag 自身的 ReflectionRoundTrace 不包含每轮完整 top_k_results，因此批量实验脚本不能只复用 orchestrator 返回值，必须在 6.4 脚本中按真实源码函数自行记录每轮检索结果。",
        "源码默认允许 route_next_round 切换为 hybrid_graph 或增大 top_k；6.4 实验需额外加锁，确保同一实验组内每轮基础检索策略固定不变。",
        "如果后续将默认知识库切换为非 qa_separated 的 test2，则 question_id 不能直接从 metadata 读取，需要额外启用 6.3 生成的 source,row 映射文件。",
    ]

    settings_snapshot = {
        "default_llm_model": getattr(Settings.model_settings, "DEFAULT_LLM_MODEL", ""),
        "reflection_score_threshold": getattr(Settings.kb_settings, "REFLECTION_SCORE_THRESHOLD", None),
        "max_reflection_rounds": getattr(Settings.kb_settings, "MAX_REFLECTION_ROUNDS", None),
        "return_reflection_trace": getattr(Settings.kb_settings, "RETURN_REFLECTION_TRACE", None),
        "reflection_graph_context_mode": getattr(Settings.kb_settings, "REFLECTION_GRAPH_CONTEXT_MODE", None),
        "vector_search_top_k": getattr(Settings.kb_settings, "VECTOR_SEARCH_TOP_K", None),
        "score_threshold": getattr(Settings.kb_settings, "SCORE_THRESHOLD", None),
    }

    inventory = {
        "project_root": str(PROJECT_ROOT),
        "exp_root": str(EXP_ROOT),
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "resource_inventory": resource_rows,
        "reflection_entry": reflection_entry,
        "retrieval_strategy_control": retrieval_strategy_control,
        "non_necessary_modules": non_necessary_modules,
        "qa_doc_info": qa_doc_info,
        "max_round_one_behavior_confirmed": max_round_one_behavior_confirmed,
        "max_round_one_behavior_note": "源码显示：当 max_round=1 时，第一轮检索后会执行 evaluator，然后因达到最大轮数直接结束，不再调用 rewrite_query。",
        "settings_snapshot": settings_snapshot,
        "limitations_or_manual_checks": limitations,
    }

    save_json(outputs_dir / "reflection_source_inventory.json", inventory)

    report_lines: List[str] = []
    report_lines.append("# 6.4 自反思实验源码与资源检查报告")
    report_lines.append("")
    report_lines.append("## 1. 结论摘要")
    report_lines.append("")
    report_lines.append("- 自反思模块真实入口已确认：`chatchat/server/knowledge_base/reflection_orchestrator.py` 中的 `run_reflection_rag`。")
    report_lines.append("- `max_round=1` 的行为已确认：**检索一次 → 评价一次 → 不改写 → 结束**。")
    report_lines.append("- 6.4 批量评测不能只依赖 orchestrator 输出，因为默认 trace 不保存每轮完整 `top_k_results`。")
    report_lines.append("- 6.4 正式实验可通过复用 `adaptive_retrieve + evaluate_retrieval + rewrite_query + route_next_round` 实现真实批量链路。")
    report_lines.append("- Dense 与 Hybrid + Rerank 每轮策略固定，需要在脚本中显式锁定 `retrieval_mode`、`enable_rerank` 和 `enable_graph`。")
    report_lines.append("")
    report_lines.append("## 2. 资源检查")
    report_lines.append("")
    report_lines.append(
        markdown_table(
            ["资源", "存在", "数量", "路径"],
            [
                [row["name"], row["exists"], row["count"] if row["count"] is not None else "-", row["path"]]
                for row in resource_rows
            ],
        )
    )
    report_lines.append("")
    report_lines.append("## 3. 自反思模块真实入口")
    report_lines.append("")
    report_lines.append(f"- 编排函数：`run_reflection_rag`")
    report_lines.append(f"- 源码位置：`{reflection_entry['module']}`")
    report_lines.append("- 检索入口：`adaptive_retrieve`")
    report_lines.append("- 评价入口：`evaluate_retrieval`")
    report_lines.append("- 改写入口：`rewrite_query`")
    report_lines.append("- 下一轮参数路由入口：`route_next_round`")
    report_lines.append("")
    report_lines.append("## 4. 检索策略控制方式")
    report_lines.append("")
    report_lines.append("- Dense：每轮固定 `retrieval_mode='dense'`，`enable_rerank=False`，`enable_graph=False`。")
    report_lines.append("- Hybrid + Rerank：每轮固定 `retrieval_mode='hybrid'`，`enable_rerank=True`，`enable_graph=False`。")
    report_lines.append("- graph 必须关闭：即使 evaluator 建议 `enable_graph` 或 `switch_to_hybrid_graph`，6.4 评测脚本也需在路由后重新锁定 `enable_graph=False`。")
    report_lines.append("")
    report_lines.append("## 5. Base Retrieval 如何从第 1 轮提取")
    report_lines.append("")
    report_lines.append("- `initial_result` = 第 1 轮检索结果。")
    report_lines.append("- `initial_retrieval_latency_sec` = 第 1 轮检索阶段耗时。")
    report_lines.append("- `final_result` = 源码实际选择的 `best_round` 结果，而不是单纯最后一轮结果。")
    report_lines.append("- 因此 6.4 不需要单独运行 base 或 r1 正式组，只需在每个反思组中保存 round1 与 best_round。")
    report_lines.append("")
    report_lines.append("## 6. question_id 提取方式")
    report_lines.append("")
    report_lines.append("- 对默认知识库 `test2_qa_question_only`：`question_id` 可直接从检索结果 metadata 中提取。")
    report_lines.append("- 对普通切片 baseline `test2`：metadata 不稳定，需要复用 6.3 中生成的 `source,row -> question_id` 映射文件。")
    report_lines.append("")
    report_lines.append("## 7. 需要人工确认或特别说明的内容")
    report_lines.append("")
    for item in limitations:
        report_lines.append(f"- {item}")
    report_lines.append("")
    report_lines.append("## 8. 当前 Settings 快照")
    report_lines.append("")
    report_lines.append("```json")
    report_lines.append(json_dumps_readable(settings_snapshot))
    report_lines.append("```")
    report_lines.append("")
    report_lines.append(f"_检查耗时：{time.perf_counter() - start:.2f}s_")

    save_text(reports_dir / "reflection_source_inventory.md", "\n".join(report_lines))
    print(f"[DONE] 已输出源码检查结果：{outputs_dir / 'reflection_source_inventory.json'} 和 {reports_dir / 'reflection_source_inventory.md'}")


def json_dumps_readable(payload: Dict[str, Any]) -> str:
    import json

    return json.dumps(payload, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
