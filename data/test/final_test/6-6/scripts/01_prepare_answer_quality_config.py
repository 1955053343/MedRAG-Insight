# -*- coding: utf-8 -*-
"""
脚本用途：
生成 6.6 回答质量实验统一配置文件，固定测试集、知识库、模型、增强模块分组、
回答生成参数和 LLM Judge 抽样参数，便于后续所有脚本共用。
输入文件：
- data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl
- data/test/final_test/6-4/outputs/reflection_eval_set_debug_20.jsonl
- chatchat/server/utils.py 中的默认模型配置
输出文件：
- data/test/final_test/6-6/configs/answer_quality_eval_config.json
- data/test/final_test/6-6/reports/answer_quality_eval_config_report.md
是否调用大语言模型：
- 不调用
是否调用图谱：
- 不调用
是否高成本：
- 否
是否会改变系统状态：
- 不会；仅在 6-6 目录下生成配置文件
"""

from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[5]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from chatchat.server.utils import get_default_embedding, get_default_llm

from common_answer_quality import (
    EXP_ROOT,
    PROJECT_ROOT,
    choose_eval_set,
    ensure_dir,
    save_json,
    save_text,
)


def main() -> None:
    ensure_dir(EXP_ROOT / "configs")
    ensure_dir(EXP_ROOT / "reports")

    eval_set, debug_set = choose_eval_set()
    default_llm = get_default_llm()
    default_embedding = get_default_embedding()

    config = {
        "eval_set": str(eval_set.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "debug_set": str(debug_set.relative_to(PROJECT_ROOT)).replace("\\", "/") if debug_set else "",
        "output_root": "data/test/final_test/6-6",
        "kb_name": "test2_qa_question_only",
        "llm_model": default_llm,
        "embedding_model": default_embedding,
        "prompt_name": "default",
        "top_k": 5,
        "candidate_k": 20,
        "temperature": 0.2,
        "max_tokens": 1024,
        "score_threshold": 0.0,
        "reflection_score_threshold": 0.75,
        "reflection_max_round": 2,
        "answers_per_question": 3,
        "enforce_evidence": True,
        "return_evidence_mapping": True,
        "return_retrieval_trace": True,
        "return_reflection_trace": True,
        "graph_context_in_prompt": True,
        "groups": [
            "basic_rag",
            "rag_rerank",
            "rag_graph",
            "rag_reflection",
            "full_rag",
        ],
        "enable_full_rag": False,
        "llm_judge_sample_size": 50,
        "llm_judge_model": default_llm,
        "timeout_sec": 240,
        "max_retry": 1,
        "seed": 42,
        "field_mapping_notes": {
            "basic_rag": 'retrieval_mode="hybrid", enable_rerank=false, enable_graph=false, enable_reflection_rag=false',
            "rag_rerank": 'retrieval_mode="hybrid", enable_rerank=true, enable_graph=false, enable_reflection_rag=false',
            "rag_graph": 'retrieval_mode="hybrid_graph", enable_rerank=false, enable_graph=true, enable_reflection_rag=false',
            "rag_reflection": 'retrieval_mode="hybrid", enable_rerank=false, enable_graph=false, enable_reflection_rag=true, max_reflection_rounds=2',
            "full_rag": 'retrieval_mode="hybrid_graph", enable_rerank=true, enable_graph=true, enable_reflection_rag=true, max_reflection_rounds=2',
        },
    }

    out_json = EXP_ROOT / "configs" / "answer_quality_eval_config.json"
    out_md = EXP_ROOT / "reports" / "answer_quality_eval_config_report.md"
    save_json(out_json, config)

    md = []
    md.append("# 6.6 回答质量实验配置")
    md.append("")
    md.append(f"- 正式测试集：`{config['eval_set']}`")
    md.append(f"- Debug 测试集：`{config['debug_set']}`")
    md.append(f"- 知识库：`{config['kb_name']}`")
    md.append(f"- LLM：`{config['llm_model']}`")
    md.append(f"- Embedding：`{config['embedding_model']}`")
    md.append(f"- Prompt：`rag/{config['prompt_name']}`")
    md.append(f"- top_k：`{config['top_k']}`")
    md.append(f"- temperature：`{config['temperature']}`")
    md.append(f"- reflection_max_round：`{config['reflection_max_round']}`")
    md.append(f"- LLM Judge 抽样数：`{config['llm_judge_sample_size']}`")
    md.append("")
    md.append("## 实验组字段映射")
    md.append("")
    for key, value in config["field_mapping_notes"].items():
        md.append(f"- `{key}`: `{value}`")
    save_text(out_md, "\n".join(md) + "\n")

    print(f"[DONE] 已输出配置文件：{out_json}、{out_md}")


if __name__ == "__main__":
    main()
