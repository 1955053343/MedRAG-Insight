# -*- coding: utf-8 -*-
"""
本脚本用于生成 6.5“图谱增强前后检索效果对比实验”的统一配置文件。
输入文件：
- 6-4 已构建完成的困难测试集：reflection_eval_set_200.jsonl 与 reflection_eval_set_debug_20.jsonl。
输出文件：
- configs/graph_eval_config.json
是否调用大模型：不会。
是否会修改知识库 / 向量库 / Neo4j：不会。
是否高成本：否。
推荐运行方式：
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
python data/test/final_test/6-5/scripts/01_prepare_graph_eval_config.py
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

from chatchat.server.knowledge_base.graph_db_router import resolve_graph_database

from common_graph import exp_path, save_json, save_text


def main() -> None:
    start = time.perf_counter()
    print("[START] 生成 6.5 图谱增强实验配置")
    eval_set = PROJECT_ROOT / "data" / "test" / "final_test" / "6-4" / "outputs" / "reflection_eval_set_200.jsonl"
    debug_set = PROJECT_ROOT / "data" / "test" / "final_test" / "6-4" / "outputs" / "reflection_eval_set_debug_20.jsonl"
    if not eval_set.exists():
        raise FileNotFoundError(f"未找到正式测试集：{eval_set}")
    if not debug_set.exists():
        raise FileNotFoundError(f"未找到 debug 测试集：{debug_set}")

    kb_name = "test2_qa_question_only"
    graph_database = resolve_graph_database(kb_name)
    config: Dict[str, Any] = {
        "eval_set": "data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl",
        "debug_set": "data/test/final_test/6-4/outputs/reflection_eval_set_debug_20.jsonl",
        "kb_name": kb_name,
        "graph_database": graph_database,
        "top_k": 5,
        "candidate_k": 20,
        "score_threshold": 0.0,
        "graph_hops": 2,
        "graph_context_max_chars": 1800,
        "custom_merge_weights_enabled": False,
        "hybrid_weights": {"dense": 0.5, "sparse": 0.5},
        "hybrid_graph_weights": {"dense": 0.2, "sparse": 0.2, "graph": 0.6},
        "enable_rerank": False,
        "disable_reflection": True,
        "disable_mcp": True,
        "disable_tools": True,
        "disable_personalized": True,
        "disable_web_search": True,
        "groups": ["hybrid_base", "hybrid_graph"],
        "seed": 42,
        "field_mapping_notes": {
            "hybrid_base": {"retrieval_mode": "hybrid", "enable_graph": False},
            "hybrid_graph": {"retrieval_mode": "hybrid_graph", "enable_graph": True},
        },
    }
    config_path = exp_path("configs", "graph_eval_config.json")
    save_json(config_path, config)
    report_lines: List[str] = [
        "# 6.5 图谱增强实验配置报告",
        "",
        f"- 正式测试集：`{eval_set}`",
        f"- debug 测试集：`{debug_set}`",
        f"- 主知识库：`{kb_name}`",
        f"- 图数据库映射：`{graph_database}`",
        "- 融合权重：",
        "  - 默认不覆写业务 `_merge_scores`，`custom_merge_weights_enabled=false`",
        "  - hybrid = dense 0.5 + sparse 0.5",
        "  - hybrid_graph = dense 0.2 + sparse 0.2 + graph 0.6",
        "",
        "```json",
        json.dumps(config, ensure_ascii=False, indent=2),
        "```",
        "",
        f"_处理耗时：{time.perf_counter() - start:.2f}s_",
    ]
    report_path = exp_path("reports", "graph_eval_config_report.md")
    save_text(report_path, "\n".join(report_lines))
    print(f"[DONE] 已生成 6.5 配置：{config_path}")


if __name__ == "__main__":
    main()
