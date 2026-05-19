# -*- coding: utf-8 -*-
"""
脚本用途：
按实验组批量运行 6.6 回答质量实验，直接复用项目真实 kb_chat 主链路生成答案，
比较 Basic RAG、RAG + Rerank、RAG + Graph、RAG + Reflection 以及可选 Full RAG
在相同测试集上的最终回答质量差异。
输入文件：
- data/test/final_test/6-6/configs/answer_quality_eval_config.json
- data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl
- data/test/final_test/6-4/outputs/reflection_eval_set_debug_20.jsonl
- 项目业务源码中的 kb_chat 主链路
输出文件：
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/details.jsonl
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/answers.csv
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/raw_responses.jsonl
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/errors.jsonl
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/run_config.json
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/progress.log
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/summary_by_group.csv
- data/test/final_test/6-6/outputs/answer_quality/{run_time}/summary_by_group.json
是否调用大语言模型：
- 会；用于生成最终回答
是否调用图谱：
- 视实验组而定；rag_graph / full_rag 会调用图谱检索链路
是否高成本：
- 是；会调用检索、可选图谱、可选 rerank、可选 reflection 以及答案生成模型
是否会改变系统状态：
- 不会；仅调用只读检索与推理链路，并在 6-6 目录下写结果
"""

from __future__ import annotations

import argparse
import asyncio
import json
import pickle
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[5]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from langchain.prompts.chat import ChatPromptTemplate

from chatchat.server.chat.kb_chat import (
    DEFAULT_LOCAL_RERANKER_MODEL,
    EVIDENCE_CONSTRAINT_APPEND_PROMPT,
    EVIDENCE_REFUSAL_MESSAGE,
    _append_graph_context,
    _build_evidence_catalog,
    _build_evidence_context,
    _extract_evidence_mapping,
    _sanitize_evidence_answer,
    api_address,
    build_knowledge_matches,
    format_reference,
    get_ChatOpenAI,
    get_prompt_template,
    kb_chat,
)
from chatchat.server.chat.utils import History
from chatchat.server.knowledge_base.reflection_orchestrator import run_reflection_rag
from chatchat.server.knowledge_base import qa_kb

from common_answer_quality import (
    EXP_ROOT,
    PROJECT_ROOT,
    ProgressLogger,
    build_group_specs,
    choose_eval_set,
    clean_answer_text,
    count_reflection_rewrites,
    detect_group_names,
    ensure_dir,
    extract_gold_question_id,
    extract_query,
    extract_reference_answers,
    extract_reflection_round_count,
    extract_sample_id,
    latest_subdir,
    load_eval_rows,
    load_json,
    mean_or_zero,
    now_str,
    parse_chat_output,
    percentile,
    save_csv,
    save_json,
    save_jsonl,
    save_text,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="运行 6.6 不同增强模块回答质量实验")
    parser.add_argument("--debug", action="store_true", help="使用 debug 测试集")
    parser.add_argument("--formal", action="store_true", help="使用正式测试集")
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 条样本")
    parser.add_argument("--sample-start", type=int, default=0, help="从指定样本位置开始")
    parser.add_argument("--sample-ids", type=str, default="", help="仅运行指定 sample_id，逗号分隔")
    parser.add_argument("--groups", type=str, default="", help="仅运行指定实验组，逗号分隔")
    parser.add_argument("--include-full", action="store_true", help="显式启用 full_rag")
    parser.add_argument("--resume", action="store_true", help="使用最新输出目录断点续跑")
    parser.add_argument("--dry-run", action="store_true", help="只打印运行计划，不真正执行")
    return parser.parse_args()


def load_config() -> Dict[str, Any]:
    config_path = EXP_ROOT / "configs" / "answer_quality_eval_config.json"
    if not config_path.exists():
        raise FileNotFoundError(f"未找到配置文件：{config_path}")
    return load_json(config_path)


def get_standard_answer_index_path(kb_name: str) -> Path:
    return PROJECT_ROOT / "data" / "knowledge_base" / kb_name / "qa" / "answers.pkl"


def get_legacy_answer_index_path(kb_name: str) -> Path:
    return PROJECT_ROOT / "data" / "test" / "qa_structure_test" / "index" / f"{kb_name}.answers.pkl"


def install_qa_answer_index_fallback() -> None:
    original_loader = qa_kb.load_answer_index

    def _compat_load_answer_index(kb_name: str) -> Dict[str, Any]:
        payload = original_loader(kb_name)
        if payload:
            return payload
        legacy_path = get_legacy_answer_index_path(kb_name)
        if not legacy_path.exists():
            return payload
        try:
            with legacy_path.open("rb") as f:
                loaded = pickle.load(f)
            return loaded if isinstance(loaded, dict) else {}
        except Exception:
            return {}

    qa_kb.load_answer_index = _compat_load_answer_index


def select_eval_path(config: Dict[str, Any], args: argparse.Namespace) -> Tuple[Path, str]:
    if args.formal:
        return PROJECT_ROOT / config["eval_set"], "formal"
    if args.debug:
        debug_set = config.get("debug_set") or config["eval_set"]
        return PROJECT_ROOT / debug_set, "debug"
    debug_set = config.get("debug_set") or config["eval_set"]
    return PROJECT_ROOT / debug_set, "debug"


def build_run_label(mode: str, actual_limit: int, total_samples: int) -> str:
    if mode == "formal" and actual_limit >= total_samples:
        return f"formal{total_samples}"
    if actual_limit > 0:
        return f"limit{actual_limit}"
    return mode


def resolve_output_dir(label: str, resume: bool) -> Path:
    base = EXP_ROOT / "outputs" / "answer_quality"
    ensure_dir(base)
    if resume:
        latest = latest_subdir(base)
        if latest is not None:
            return latest
    return base / f"{now_str()}_{label}"


def serialize_any_result(raw: Any) -> Any:
    if hasattr(raw, "model_dump_json"):
        try:
            return raw.model_dump_json()
        except Exception:
            pass
    if hasattr(raw, "model_dump"):
        try:
            return raw.model_dump()
        except Exception:
            pass
    return raw


def derive_error(parsed: Dict[str, Any], payload: Dict[str, Any]) -> str:
    if parsed.get("error"):
        return str(parsed["error"])
    if isinstance(payload, dict):
        if payload.get("code") and payload.get("msg"):
            return f"code={payload.get('code')}: {payload.get('msg')}"
        if payload.get("msg") and not payload.get("choices"):
            return str(payload.get("msg"))
    return ""


async def call_kb_chat(sample: Dict[str, Any], group_spec, config: Dict[str, Any]) -> Dict[str, Any]:
    query = extract_query(sample)
    result = await kb_chat(
        query=query,
        mode="local_kb",
        kb_name=config["kb_name"],
        top_k=int(config["top_k"]),
        score_threshold=float(config["score_threshold"]),
        history=[],
        stream=False,
        model=config["llm_model"],
        temperature=float(config["temperature"]),
        max_tokens=config["max_tokens"],
        prompt_name=config["prompt_name"],
        return_direct=False,
        retrieval_mode=group_spec.retrieval_mode,
        candidate_k=int(config.get("candidate_k") or max(int(config["top_k"]) * 4, 20)),
        enable_graph=group_spec.enable_graph,
        graph_hops=2,
        enable_rerank=group_spec.enable_rerank,
        rerank_top_n=int(config["top_k"]),
        reranker_model=str(config.get("reranker_model") or DEFAULT_LOCAL_RERANKER_MODEL),
        reranker_max_length=int(config.get("reranker_max_length") or 512),
        rerank_doc_max_chars=config.get("rerank_doc_max_chars"),
        return_retrieval_trace=True,
        graph_context_in_prompt=group_spec.graph_context_in_prompt,
        graph_context_max_chars=800,
        answers_per_question=int(config.get("answers_per_question", 3)),
        enforce_evidence=bool(config.get("enforce_evidence", True)),
        return_evidence_mapping=bool(config.get("return_evidence_mapping", True)),
        enable_reflection_rag=group_spec.enable_reflection_rag,
        max_reflection_rounds=group_spec.max_reflection_rounds,
        reflection_score_threshold=float(config["reflection_score_threshold"]),
        return_reflection_trace=bool(config.get("return_reflection_trace", True)),
        reflection_graph_context_mode="off" if not group_spec.enable_graph else "auto",
    )
    raw = serialize_any_result(result)
    parsed = parse_chat_output(raw)
    payload = parsed["payload"] if isinstance(parsed.get("payload"), dict) else {}
    parsed["error"] = derive_error(parsed, payload)
    return parsed


async def call_reflection_answer_chain(
    sample: Dict[str, Any], group_spec, config: Dict[str, Any]
) -> Dict[str, Any]:
    query = extract_query(sample)
    top_k = int(config["top_k"])
    score_threshold = float(config["score_threshold"])
    rerank_top_n = top_k
    candidate_k = int(config.get("candidate_k") or max(top_k * 4, 20))

    bundle = await run_reflection_rag(
        original_query=query,
        knowledge_base_name=config["kb_name"],
        top_k=top_k,
        score_threshold=score_threshold,
        retrieval_mode=group_spec.retrieval_mode,
        enable_graph=group_spec.enable_graph,
        candidate_k=candidate_k,
        graph_hops=2,
        graph_context_max_chars=800,
        enable_rerank=group_spec.enable_rerank,
        rerank_top_n=rerank_top_n,
        reranker_model=str(config.get("reranker_model") or DEFAULT_LOCAL_RERANKER_MODEL),
        reranker_max_length=int(config.get("reranker_max_length") or 512),
        rerank_doc_max_chars=config.get("rerank_doc_max_chars"),
        answers_per_question=int(config.get("answers_per_question", 3)),
        model_name=config["llm_model"],
        temperature=float(config["temperature"]),
        max_reflection_rounds=group_spec.max_reflection_rounds,
        reflection_score_threshold=float(config["reflection_score_threshold"]),
        enable_query_rewrite=True,
        enable_retrieval_evaluation=True,
        reflection_graph_context_mode="off" if not group_spec.enable_graph else "auto",
        status_callback=None,
    )

    docs = bundle.final_docs or []
    retrieval_trace = dict(bundle.final_retrieval_trace or {})
    graph_context = (
        str(bundle.graph_context or "").strip() if bundle.use_graph_context else ""
    )
    graph_trace = dict(bundle.final_graph_trace or {})
    reflection_trace_payload = bundle.to_frontend_payload()

    kb_name = str(config["kb_name"])
    source_documents = format_reference(kb_name, docs, api_address(is_public=True))
    knowledge_matches = build_knowledge_matches(kb_name, docs, api_address(is_public=True))

    enforce_evidence = bool(config.get("enforce_evidence", True))
    evidence_catalog = _build_evidence_catalog(docs) if enforce_evidence else []
    if enforce_evidence:
        context = _build_evidence_context(evidence_catalog)
    else:
        context = "\n\n".join([str(doc.get("page_content") or "") for doc in docs])

    if graph_context:
        context = _append_graph_context(context, graph_context)

    retrieval_trace.setdefault("stages", {})
    retrieval_trace["stages"]["docs_count"] = len(docs)
    retrieval_trace["stages"]["context_chars"] = len(context)
    retrieval_trace["stages"]["graph_context_chars"] = len(graph_context or "")

    if len(docs) == 0:
        prompt_name = "empty"
    else:
        prompt_name = str(config["prompt_name"])

    if len(source_documents) == 0:
        source_documents.append(
            "<span style='color:red'>未找到相关文档，该回答为大模型自身能力解答！</span>"
        )

    if len(docs) == 0 and enforce_evidence:
        payload = {
            "content": EVIDENCE_REFUSAL_MESSAGE,
            "docs": source_documents,
            "knowledge_matches": knowledge_matches,
            "retrieval_trace": retrieval_trace,
            "reflection_trace": reflection_trace_payload,
            "evidence_catalog": evidence_catalog,
            "graph_context": graph_context or None,
            "graph_trace": graph_trace or None,
            "evidence_mapping": [],
        }
        return {
            "payload": payload,
            "answer_raw": EVIDENCE_REFUSAL_MESSAGE,
            "answer_clean": EVIDENCE_REFUSAL_MESSAGE,
            "source_documents": source_documents,
            "knowledge_matches": knowledge_matches,
            "retrieval_trace": retrieval_trace,
            "reflection_trace": reflection_trace_payload,
            "graph_context": graph_context,
            "graph_trace": graph_trace,
            "evidence_mapping": [],
            "error": "",
        }

    prompt_template = get_prompt_template("rag", prompt_name)
    if enforce_evidence and prompt_name != "empty":
        prompt_template = f"{prompt_template.rstrip()}\n{EVIDENCE_CONSTRAINT_APPEND_PROMPT}"
    input_msg = History(role="user", content=prompt_template).to_msg_template(False)
    chat_prompt = ChatPromptTemplate.from_messages([input_msg])

    llm_begin = time.perf_counter()
    llm = get_ChatOpenAI(
        model_name=config["llm_model"],
        temperature=float(config["temperature"]),
        max_tokens=config["max_tokens"],
        callbacks=[],
    )
    chain = chat_prompt | llm
    llm_result = await chain.ainvoke({"context": context, "question": query})
    answer_raw = str(getattr(llm_result, "content", llm_result) or "")
    retrieval_trace["stages"]["llm_total_sec"] = round(time.perf_counter() - llm_begin, 4)
    retrieval_trace["stages"]["llm_first_token_sec"] = None

    evidence_mapping = (
        _extract_evidence_mapping(answer_raw)
        if (enforce_evidence and bool(config.get("return_evidence_mapping", True)))
        else []
    )
    answer_clean = answer_raw
    if enforce_evidence:
        rendered_answer = _sanitize_evidence_answer(answer_raw)
        answer_clean = rendered_answer or EVIDENCE_REFUSAL_MESSAGE

    payload = {
        "content": answer_clean,
        "docs": source_documents,
        "knowledge_matches": knowledge_matches,
        "retrieval_trace": retrieval_trace,
        "reflection_trace": reflection_trace_payload,
        "evidence_catalog": evidence_catalog if enforce_evidence else None,
        "graph_context": graph_context or None,
        "graph_trace": graph_trace or None,
        "evidence_mapping": evidence_mapping,
    }
    return {
        "payload": payload,
        "answer_raw": answer_raw,
        "answer_clean": answer_clean,
        "source_documents": source_documents,
        "knowledge_matches": knowledge_matches,
        "retrieval_trace": retrieval_trace,
        "reflection_trace": reflection_trace_payload,
        "graph_context": graph_context,
        "graph_trace": graph_trace,
        "evidence_mapping": evidence_mapping,
        "error": "",
    }


def build_group_row(detail_rows: List[Dict[str, Any]], group_name: str) -> Dict[str, Any]:
    rows = [r for r in detail_rows if r.get("group_name") == group_name]
    latencies = [float(r.get("latency_sec") or 0.0) for r in rows if not r.get("error")]
    answer_lengths = [len(str(r.get("answer_clean") or "")) for r in rows]
    return {
        "group_name": group_name,
        "sample_count": len(rows),
        "success_count": sum(1 for r in rows if not r.get("error")),
        "error_count": sum(1 for r in rows if r.get("error")),
        "empty_answer_count": sum(1 for r in rows if not str(r.get("answer_clean") or "").strip()),
        "success_rate": round(sum(1 for r in rows if not r.get("error")) / max(len(rows), 1), 6),
        "average_answer_length": round(mean_or_zero(answer_lengths), 2),
        "latency_mean_sec": round(mean_or_zero(latencies), 6),
        "latency_p95_sec": round(percentile(latencies, 0.95), 6),
        "graph_applied_rate": round(
            sum(1 for r in rows if r.get("graph_context")) / max(len(rows), 1), 6
        ),
        "reflection_applied_rate": round(
            sum(1 for r in rows if r.get("reflection_enabled")) / max(len(rows), 1), 6
        ),
        "avg_reflection_round_count": round(
            mean_or_zero([float(r.get("reflection_round_count") or 0) for r in rows]), 6
        ),
        "avg_rewrite_count": round(
            mean_or_zero([float(r.get("rewrite_count") or 0) for r in rows]), 6
        ),
    }


def main() -> None:
    args = parse_args()
    config = load_config()
    install_qa_answer_index_fallback()
    group_specs = build_group_specs(int(config["reflection_max_round"]))

    eval_path, mode = select_eval_path(config, args)
    rows = load_eval_rows(eval_path)
    sample_ids_filter = {
        x.strip() for x in str(args.sample_ids or "").split(",") if x.strip()
    }
    if sample_ids_filter:
        rows = [r for r in rows if extract_sample_id(r) in sample_ids_filter]
    if args.sample_start > 0:
        rows = rows[args.sample_start :]
    if args.limit and args.limit > 0:
        rows = rows[: args.limit]

    selected_groups = [g for g in (args.groups.split(",") if args.groups else config["groups"]) if g]
    selected_groups = [g.strip() for g in selected_groups if g.strip()]
    if not args.include_full and not bool(config.get("enable_full_rag", False)):
        selected_groups = [g for g in selected_groups if g != "full_rag"]

    for name in selected_groups:
        if name not in group_specs:
            raise ValueError(f"未知实验组：{name}")

    label = build_run_label(mode, len(rows), len(load_eval_rows(eval_path)))
    out_dir = resolve_output_dir(label, args.resume)
    ensure_dir(out_dir)

    plan = {
        "mode": mode,
        "run_label": label,
        "eval_set_path": str(eval_path),
        "planned_sample_count": len(rows),
        "sample_start": int(args.sample_start),
        "limit": int(args.limit or 0),
        "sample_ids": sorted(sample_ids_filter),
        "group_names": selected_groups,
        "output_dir": str(out_dir),
        "dry_run": bool(args.dry_run),
        "include_full": bool(args.include_full),
        "module_off_guarantees": {
            "tools": True,
            "mcp": True,
            "personalized": True,
            "web_search": True,
        },
    }
    print("[PLAN] 6.6 回答质量实验运行计划")
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    save_json(out_dir / "run_config.json", {**config, **plan})

    if args.dry_run:
        return

    details_path = out_dir / "details.jsonl"
    raw_path = out_dir / "raw_responses.jsonl"
    answers_path = out_dir / "answers.csv"
    errors_path = out_dir / "errors.jsonl"
    progress_path = out_dir / "progress.log"

    existing_details = []
    existing_raw_rows: List[Dict[str, Any]] = []
    existing_error_rows: List[Dict[str, Any]] = []
    done_keys = set()
    if args.resume and details_path.exists():
        existing_details = load_eval_rows(details_path)
        for row in existing_details:
            done_keys.add((str(row.get("group_name")), str(row.get("sample_id"))))
        if raw_path.exists():
            existing_raw_rows = load_eval_rows(raw_path)
        if errors_path.exists():
            existing_error_rows = load_eval_rows(errors_path)

    detail_rows: List[Dict[str, Any]] = list(existing_details)
    raw_rows: List[Dict[str, Any]] = list(existing_raw_rows)
    error_rows: List[Dict[str, Any]] = list(existing_error_rows)
    progress_lines: List[str] = []

    global_start = time.perf_counter()
    total_jobs = len(rows) * len(selected_groups)
    progress = ProgressLogger(total=total_jobs, label="answer_quality", every=1)
    job_index = 0

    for group_name in selected_groups:
        group_spec = group_specs[group_name]
        print(f"[GROUP] {group_name} | sample_count={len(rows)}")
        group_start = time.perf_counter()
        for idx, sample in enumerate(rows, start=1):
            sample_id = extract_sample_id(sample)
            if (group_name, sample_id) in done_keys:
                job_index += 1
                msg = progress.tick(job_index, extra=f"group={group_name} | sample={sample_id} | skipped=resume")
                if msg:
                    progress_lines.append(msg)
                continue

            query = extract_query(sample)
            gold_qid = extract_gold_question_id(sample)
            refs = extract_reference_answers(sample)
            subset = str(sample.get("subset") or "")

            started = time.perf_counter()
            parsed: Dict[str, Any] = {}
            error_msg = ""
            try:
                if group_spec.enable_reflection_rag:
                    parsed = asyncio.run(call_reflection_answer_chain(sample, group_spec, config))
                else:
                    parsed = asyncio.run(call_kb_chat(sample, group_spec, config))
            except Exception as e:
                error_msg = f"{e.__class__.__name__}: {e}"

            latency = round(time.perf_counter() - started, 4)
            if not error_msg:
                error_msg = str(parsed.get("error") or "")

            reflection_trace = parsed.get("reflection_trace") or {}
            reflection_round_count = extract_reflection_round_count(reflection_trace)
            rewrite_count = count_reflection_rewrites(reflection_trace)

            detail = {
                "sample_id": sample_id,
                "reflection_eval_id": str(sample.get("reflection_eval_id") or sample_id),
                "subset": subset,
                "query": query,
                "gold_question_id": gold_qid,
                "answers": refs,
                "group_name": group_name,
                "answer_raw": str(parsed.get("answer_raw") or ""),
                "answer_clean": clean_answer_text(parsed.get("answer_clean") or ""),
                "source_documents": parsed.get("source_documents") or [],
                "graph_context": str(parsed.get("graph_context") or ""),
                "reflection_trace": reflection_trace,
                "retrieval_trace": parsed.get("retrieval_trace") or {},
                "retrieval_used": {
                    "retrieval_mode": group_spec.retrieval_mode,
                    "rerank_enabled": group_spec.enable_rerank,
                    "graph_enabled": group_spec.enable_graph,
                    "reflection_enabled": group_spec.enable_reflection_rag,
                },
                "rerank_enabled": group_spec.enable_rerank,
                "graph_enabled": group_spec.enable_graph,
                "reflection_enabled": group_spec.enable_reflection_rag,
                "reflection_round_count": reflection_round_count,
                "rewrite_count": rewrite_count,
                "latency_sec": latency,
                "knowledge_matches": parsed.get("knowledge_matches") or [],
                "evidence_mapping": parsed.get("evidence_mapping") or [],
                "error": error_msg,
            }
            detail_rows.append(detail)
            raw_rows.append(
                {
                    "sample_id": sample_id,
                    "group_name": group_name,
                    "payload": parsed.get("payload") or {},
                }
            )
            if error_msg:
                error_rows.append(
                    {
                        "sample_id": sample_id,
                        "group_name": group_name,
                        "query": query,
                        "error": error_msg,
                    }
                )

            job_index += 1
            msg = progress.tick(
                job_index,
                extra=(
                    f"group={group_name} | sample={idx}/{len(rows)} | "
                    f"latency={latency:.2f}s | error={'yes' if error_msg else 'no'}"
                ),
            )
            if msg:
                progress_lines.append(msg)

        group_elapsed = time.perf_counter() - group_start
        print(f"[GROUP DONE] {group_name} | elapsed={group_elapsed:.1f}s")

    # Save all outputs after run.
    detail_rows.sort(key=lambda r: (str(r.get("group_name")), str(r.get("sample_id"))))
    save_jsonl(details_path, detail_rows)
    save_jsonl(raw_path, raw_rows)
    save_jsonl(errors_path, error_rows)
    save_text(progress_path, "\n".join(progress_lines) + ("\n" if progress_lines else ""))

    answer_rows = [
        {
            "sample_id": row["sample_id"],
            "group_name": row["group_name"],
            "subset": row["subset"],
            "query": row["query"],
            "answer_clean": row["answer_clean"],
            "latency_sec": row["latency_sec"],
            "error": row["error"],
        }
        for row in detail_rows
    ]
    save_csv(
        answers_path,
        answer_rows,
        ["sample_id", "group_name", "subset", "query", "answer_clean", "latency_sec", "error"],
    )

    summary_rows = [build_group_row(detail_rows, group_name) for group_name in selected_groups]
    save_csv(
        out_dir / "summary_by_group.csv",
        summary_rows,
        [
            "group_name",
            "sample_count",
            "success_count",
            "error_count",
            "empty_answer_count",
            "success_rate",
            "average_answer_length",
            "latency_mean_sec",
            "latency_p95_sec",
            "graph_applied_rate",
            "reflection_applied_rate",
            "avg_reflection_round_count",
            "avg_rewrite_count",
        ],
    )
    save_json(out_dir / "summary_by_group.json", summary_rows)

    total_elapsed = time.perf_counter() - global_start
    print(
        f"[DONE] 已输出回答质量实验结果：{details_path}、"
        f"{out_dir / 'summary_by_group.csv'}、{out_dir / 'summary_by_group.json'} | "
        f"elapsed={total_elapsed:.1f}s"
    )


if __name__ == "__main__":
    main()
