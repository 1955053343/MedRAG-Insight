# -*- coding: utf-8 -*-
"""
脚本用途：
生成 6.7 固定轮数自反思实验统一配置文件。

输入文件：
- data/test/final_test/6-4/outputs/reflection_eval_set_debug_20.jsonl
- data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl

输出文件：
- data/test/final_test/6-7/configs/reflection_round_eval_config.json
- data/test/final_test/6-7/reports/reflection_round_eval_config_report.md

是否调用大语言模型：
- 不调用

是否调用图谱：
- 不调用

是否高成本：
- 否

是否会改变系统状态：
- 不会；仅在 6-7 目录下写配置文件
"""

from __future__ import annotations

from common_reflection_round import (
    EXP_ROOT,
    PROJECT_ROOT,
    build_group_specs,
    choose_reflection_round_eval_set,
    save_json,
    save_text,
)


def main() -> None:
    debug_set, formal_set = choose_reflection_round_eval_set()
    config = {
        "eval_set": str(formal_set.relative_to(PROJECT_ROOT)),
        "fallback_eval_set": str(debug_set.relative_to(PROJECT_ROOT)),
        "default_sample_count": 20,
        "kb_name": "test2_qa_question_only",
        "llm_model": "qwen2.5:7b-instruct",
        "embedding_model": "quentinz/bge-large-zh-v1.5",
        "top_k": 5,
        "candidate_k": 20,
        "score_threshold": 0.0,
        "reflection_score_threshold": 0.75,
        "temperature": 0.2,
        "max_tokens": 512,
        "graph_context_max_chars": 800,
        "answers_per_question": 3,
        "enforce_evidence": False,
        "return_evidence_mapping": False,
        "groups": ["reflect_r3"],
        "force_exact_rounds": True,
        "forced_rounds": 3,
        "per_round_answer_generation": True,
        "llm_judge_sample_size": 20,
        "seed": 42,
        "field_mapping_notes": {
            "reflect_r3": {"forced_rounds": 3},
        },
    }
    out_json = EXP_ROOT / "configs" / "reflection_round_eval_config.json"
    out_md = EXP_ROOT / "reports" / "reflection_round_eval_config_report.md"
    save_json(out_json, config)
    lines = []
    lines.append("# 6.7 固定轮数自反思实验配置")
    lines.append("")
    lines.append(f"- eval_set: `{config['eval_set']}`")
    lines.append(f"- fallback_eval_set: `{config['fallback_eval_set']}`")
    lines.append(f"- default_sample_count: `{config['default_sample_count']}`")
    lines.append(f"- kb_name: `{config['kb_name']}`")
    lines.append(f"- llm_model: `{config['llm_model']}`")
    lines.append(f"- groups: `{', '.join(config['groups'])}`")
    lines.append("")
    lines.append("## 固定轮数映射")
    lines.append("")
    for name, payload in config["field_mapping_notes"].items():
        lines.append(f"- `{name}` -> `forced_rounds={payload['forced_rounds']}`")
    lines.append("")
    lines.append("- 每条样本仅运行一次 `reflect_r3`，但内部会记录第 1/2/3 轮各自的检索与答案结果。")
    save_text(out_md, "\n".join(lines) + "\n")
    print(f"[DONE] 已输出 6.7 配置：{out_json}、{out_md}")


if __name__ == "__main__":
    main()
