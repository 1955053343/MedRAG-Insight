# -*- coding: utf-8 -*-
"""
脚本用途：
检查 6.6 回答质量实验所依赖的源码入口、测试集、知识库、模型配置与模块开关可控性，
确认不同增强模块能否在不修改业务代码的前提下被实验脚本控制。
输入文件：
- data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl
- data/test/final_test/6-4/outputs/reflection_eval_set_debug_20.jsonl
- chatchat/server/chat/kb_chat.py
- chatchat/server/knowledge_base/reflection_orchestrator.py
- chatchat/server/utils.py
- data/knowledge_base/test2_qa_question_only
输出文件：
- data/test/final_test/6-6/outputs/inspection/source_inventory.json
- data/test/final_test/6-6/reports/source_inventory.md
是否调用大语言模型：
- 不调用
是否调用图谱：
- 不调用
是否高成本：
- 否
是否会改变系统状态：
- 不会；仅在 6-6 目录下写检查结果
"""

from __future__ import annotations

import inspect
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[5]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from chatchat.server.chat.kb_chat import kb_chat
from chatchat.server.knowledge_base.reflection_orchestrator import run_reflection_rag
from chatchat.server.utils import (
    check_embed_model,
    get_ChatOpenAI,
    get_default_embedding,
    get_default_llm,
    get_prompt_template,
)

from common_answer_quality import (
    DEFAULT_DEBUG_SET,
    DEFAULT_EVAL_SET,
    EXP_ROOT,
    PROJECT_ROOT,
    choose_eval_set,
    ensure_dir,
    load_eval_rows,
    markdown_table,
    now_str,
    save_json,
    save_text,
)


def main() -> None:
    ensure_dir(EXP_ROOT / "outputs" / "inspection")
    ensure_dir(EXP_ROOT / "reports")

    eval_set, debug_set = choose_eval_set()
    rows = load_eval_rows(eval_set)
    debug_rows = load_eval_rows(debug_set) if debug_set and debug_set.exists() else []

    kb_name = "test2_qa_question_only"
    kb_dir = PROJECT_ROOT / "data" / "knowledge_base" / kb_name

    default_llm = get_default_llm()
    default_embedding = get_default_embedding()
    llm_obj = get_ChatOpenAI(model_name=default_llm, streaming=False, temperature=0.0)
    llm_constructable = llm_obj is not None
    embed_ok, embed_msg = check_embed_model(default_embedding)

    kb_sig = inspect.signature(kb_chat)
    reflection_sig = inspect.signature(run_reflection_rag)
    kb_params = set(kb_sig.parameters.keys())
    reflection_params = set(reflection_sig.parameters.keys())

    prompt_default = get_prompt_template("rag", "default")

    inventory = {
        "generated_at": now_str(),
        "eval_set_path": str(eval_set),
        "eval_sample_count": len(rows),
        "debug_set_path": str(debug_set) if debug_set else "",
        "debug_sample_count": len(debug_rows),
        "kb_name": kb_name,
        "kb_path": str(kb_dir),
        "kb_exists": kb_dir.exists(),
        "llm_model": default_llm,
        "llm_constructable": llm_constructable,
        "embedding_model": default_embedding,
        "embedding_available": embed_ok,
        "embedding_check_message": embed_msg,
        "rag_prompt_default_exists": bool(prompt_default),
        "source_entrypoints": {
            "kb_chat": "chatchat/server/chat/kb_chat.py::kb_chat",
            "reflection_orchestrator": "chatchat/server/knowledge_base/reflection_orchestrator.py::run_reflection_rag",
            "api_route": "chatchat/server/api_server/kb_routes.py::kb_chat_endpoint",
        },
        "module_switches": {
            "rerank_controllable": {"ok": "enable_rerank" in kb_params, "source": "kb_chat.enable_rerank"},
            "graph_controllable": {"ok": "enable_graph" in kb_params, "source": "kb_chat.enable_graph"},
            "graph_mode_controllable": {"ok": "retrieval_mode" in kb_params, "source": "kb_chat.retrieval_mode=hybrid_graph"},
            "reflection_controllable": {"ok": "enable_reflection_rag" in kb_params, "source": "kb_chat.enable_reflection_rag"},
            "reflection_round_controllable": {"ok": "max_reflection_rounds" in kb_params, "source": "kb_chat.max_reflection_rounds"},
            "reflection_threshold_controllable": {"ok": "reflection_score_threshold" in kb_params, "source": "kb_chat.reflection_score_threshold"},
            "return_reflection_trace": {"ok": "return_reflection_trace" in kb_params, "source": "kb_chat.return_reflection_trace"},
            "graph_context_in_prompt": {"ok": "graph_context_in_prompt" in kb_params, "source": "kb_chat.graph_context_in_prompt"},
            "return_retrieval_trace": {"ok": "return_retrieval_trace" in kb_params, "source": "kb_chat.return_retrieval_trace"},
            "return_evidence_mapping": {"ok": "return_evidence_mapping" in kb_params, "source": "kb_chat.return_evidence_mapping"},
        },
        "answer_outputs": {
            "answer": "OpenAIChatOutput.content",
            "source_documents": "OpenAIChatOutput.docs",
            "knowledge_matches": "OpenAIChatOutput.knowledge_matches",
            "retrieval_trace": "OpenAIChatOutput.retrieval_trace",
            "graph_context": "OpenAIChatOutput.graph_context",
            "reflection_trace": "OpenAIChatOutput.reflection_trace",
            "evidence_mapping": "OpenAIChatOutput.evidence_mapping",
        },
        "module_disable_strategy": {
            "mcp": "不调用 agent / MCP 相关路由，直接调用 kb_chat 本地知识库链路",
            "tools": "不传 tools，不走 agent 路由",
            "personalized": "不调用 personalized_kb_chat",
            "web_search": "mode 固定为 local_kb，不走 search_engine",
        },
        "notes": [
            "当前 LLM 可构造性检查仅验证 ChatOpenAI 对象能否创建，不等同于已完成一次真实推理调用。",
            "Embedding 可用性检查会调用一次 embed_query 测试。",
            "反思链路可通过 kb_chat 非流式返回直接拿到 reflection_trace，无需额外改业务代码。",
        ],
        "needs_manual_confirmation": [],
    }

    if not llm_constructable:
        inventory["needs_manual_confirmation"].append("默认 LLM 对象无法构造，请人工确认模型平台配置。")
    if not embed_ok:
        inventory["needs_manual_confirmation"].append("默认 Embedding 模型测试失败，请人工确认 embedding 服务。")
    if not kb_dir.exists():
        inventory["needs_manual_confirmation"].append("默认知识库目录不存在，请人工确认 test2_qa_question_only。")
    if not prompt_default:
        inventory["needs_manual_confirmation"].append("rag/default Prompt 模板不存在，请人工确认 Prompt 配置。")

    out_json = EXP_ROOT / "outputs" / "inspection" / "source_inventory.json"
    out_md = EXP_ROOT / "reports" / "source_inventory.md"
    save_json(out_json, inventory)

    switch_rows = []
    for key, meta in inventory["module_switches"].items():
        switch_rows.append([key, meta["ok"], meta["source"]])

    md = []
    md.append("# 6.6 回答质量实验资源检查")
    md.append("")
    md.append("## 基本信息")
    md.append("")
    md.append(markdown_table(
        ["字段", "值"],
        [
            ["测试集路径", inventory["eval_set_path"]],
            ["测试集样本数", inventory["eval_sample_count"]],
            ["Debug 测试集路径", inventory["debug_set_path"]],
            ["Debug 样本数", inventory["debug_sample_count"]],
            ["知识库", inventory["kb_name"]],
            ["知识库目录存在", inventory["kb_exists"]],
            ["默认 LLM", inventory["llm_model"]],
            ["LLM 对象可构造", inventory["llm_constructable"]],
            ["默认 Embedding", inventory["embedding_model"]],
            ["Embedding 可用", inventory["embedding_available"]],
        ],
    ))
    md.append("")
    md.append("## 源码入口")
    md.append("")
    md.append("- 主问答链路：`chatchat/server/chat/kb_chat.py::kb_chat`")
    md.append("- 自反思检索链路：`chatchat/server/knowledge_base/reflection_orchestrator.py::run_reflection_rag`")
    md.append("- OpenAI 兼容接口路由：`chatchat/server/api_server/kb_routes.py::kb_chat_endpoint`")
    md.append("")
    md.append("## 模块开关可控性")
    md.append("")
    md.append(markdown_table(["开关", "可控", "源码位置"], switch_rows))
    md.append("")
    md.append("## 回答输出可获取字段")
    md.append("")
    for key, value in inventory["answer_outputs"].items():
        md.append(f"- `{key}`: `{value}`")
    md.append("")
    md.append("## 关闭非必要模块的方式")
    md.append("")
    for key, value in inventory["module_disable_strategy"].items():
        md.append(f"- `{key}`: {value}")
    md.append("")
    md.append("## 需要人工确认")
    md.append("")
    if inventory["needs_manual_confirmation"]:
        for item in inventory["needs_manual_confirmation"]:
            md.append(f"- {item}")
    else:
        md.append("- 当前检查范围内未发现必须人工确认的阻塞项。")
    md.append("")
    md.append("## 备注")
    md.append("")
    for item in inventory["notes"]:
        md.append(f"- {item}")
    save_text(out_md, "\n".join(md) + "\n")

    print(f"[DONE] 已输出资源检查结果：{out_json}、{out_md}")


if __name__ == "__main__":
    main()
