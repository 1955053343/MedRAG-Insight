from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from datetime import datetime

import requests


OPTION_KEYS = ["A", "B", "C", "D", "E"]


def normalize_for_match(text: str) -> str:
    text = str(text or "").lower()
    text = "".join(text.split())
    cleaned = []
    for ch in text:
        if ("a" <= ch <= "z") or ("0" <= ch <= "9") or ("\u4e00" <= ch <= "\u9fff"):
            cleaned.append(ch)
    return "".join(cleaned)


def char_f1(pred: str, gold: str) -> float:
    p = normalize_for_match(pred)
    g = normalize_for_match(gold)
    if not p or not g:
        return 0.0
    pc = Counter(p)
    gc = Counter(g)
    overlap = sum((pc & gc).values())
    if overlap <= 0:
        return 0.0
    precision = overlap / sum(pc.values())
    recall = overlap / sum(gc.values())
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def build_query(sample: Dict[str, Any]) -> str:
    question = str(sample.get("question", "")).strip()
    options = sample.get("options") or {}
    lines = [f"题目：{question}", "选项："]
    for key in OPTION_KEYS:
        if key in options:
            lines.append(f"{key}. {options[key]}")
    lines.append("请直接回答最可能的选项字母，并给出一句简短理由。")
    return "\n".join(lines)


def parse_json_maybe(payload: Any) -> Any:
    if isinstance(payload, str):
        try:
            return json.loads(payload)
        except Exception:
            return payload
    return payload


def extract_payload_fields(payload: Dict[str, Any]) -> Dict[str, Any]:
    payload = parse_json_maybe(payload)
    if not isinstance(payload, dict):
        return {
            "answer_piece": "",
            "message_content": "",
            "docs": [],
            "retrieval_trace": {},
            "graph_context": "",
            "graph_trace": {},
            "error": "",
        }

    choice = ((payload.get("choices") or [{}])[0]) if isinstance(payload.get("choices"), list) else {}
    delta = choice.get("delta") if isinstance(choice, dict) else {}
    message = choice.get("message") if isinstance(choice, dict) else {}
    answer_piece = ""
    message_content = ""
    if isinstance(delta, dict):
        answer_piece = str(delta.get("content") or "")
    if isinstance(message, dict):
        message_content = str(message.get("content") or "")

    return {
        "answer_piece": answer_piece,
        "message_content": message_content,
        "docs": payload.get("docs") or [],
        "retrieval_trace": payload.get("retrieval_trace") or {},
        "graph_context": str(payload.get("graph_context") or ""),
        "graph_trace": payload.get("graph_trace") or {},
        "error": str(payload.get("error") or ""),
    }


def parse_sse_response(resp: requests.Response) -> Dict[str, Any]:
    answer_parts: List[str] = []
    fallback_message = ""
    docs: List[Any] = []
    retrieval_trace: Dict[str, Any] = {}
    graph_context = ""
    graph_trace: Dict[str, Any] = {}
    error_msg = ""

    for raw_line in resp.iter_lines(decode_unicode=True):
        if not raw_line:
            continue
        line = raw_line.strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if not data or data == "[DONE]":
            continue
        try:
            payload = json.loads(data)
        except Exception:
            continue

        fields = extract_payload_fields(payload)
        if fields["error"]:
            error_msg = fields["error"]
        if fields["docs"] and not docs:
            docs = fields["docs"]
        if fields["retrieval_trace"] and not retrieval_trace:
            retrieval_trace = fields["retrieval_trace"]
        if fields["graph_context"] and not graph_context:
            graph_context = fields["graph_context"]
        if fields["graph_trace"] and not graph_trace:
            graph_trace = fields["graph_trace"]
        if fields["answer_piece"]:
            answer_parts.append(fields["answer_piece"])
        if fields["message_content"]:
            fallback_message = fields["message_content"]

    answer_text = "".join(answer_parts).strip() or fallback_message.strip()
    return {
        "answer_text": answer_text,
        "docs": docs,
        "retrieval_trace": retrieval_trace,
        "graph_context": graph_context,
        "graph_trace": graph_trace,
        "error": error_msg,
    }


def parse_non_sse_response(resp: requests.Response) -> Dict[str, Any]:
    text = resp.text.strip()
    if not text:
        return {
            "answer_text": "",
            "docs": [],
            "retrieval_trace": {},
            "graph_context": "",
            "graph_trace": {},
            "error": "",
        }
    try:
        payload = resp.json()
    except Exception:
        try:
            payload = json.loads(text)
        except Exception:
            payload = text
    payload = parse_json_maybe(payload)

    fields = extract_payload_fields(payload if isinstance(payload, dict) else {})
    answer_text = fields["message_content"] or fields["answer_piece"]
    return {
        "answer_text": answer_text.strip(),
        "docs": fields["docs"],
        "retrieval_trace": fields["retrieval_trace"],
        "graph_context": fields["graph_context"],
        "graph_trace": fields["graph_trace"],
        "error": fields["error"],
    }


def parse_response(resp: requests.Response) -> Dict[str, Any]:
    content_type = resp.headers.get("content-type", "").lower()
    if "text/event-stream" in content_type:
        return parse_sse_response(resp)
    return parse_non_sse_response(resp)


def infer_pred_option(answer_text: str, options: Dict[str, str]) -> Optional[str]:
    if not options:
        return None

    text = str(answer_text or "")
    norm_answer = normalize_for_match(text)
    if not norm_answer:
        return None

    # Prefer an explicit option letter before matching option text in the rationale.
    patterns = [
        r"(?:答案|选项|应选|选择|正确(?:答案|选项)?|故选|推荐)(?:是|为|：|:)?\s*([A-E])\b",
        r"[（(]\s*([A-E])\s*[）)]",
        r"^\s*([A-E])(?:[\.\、:：\s]|$)",
        r"\b([A-E])\b",
    ]
    upper_text = text.upper()
    for pattern in patterns:
        match = re.search(pattern, upper_text)
        if not match:
            continue
        option = str(match.group(1) or "").upper()
        if option in options:
            return option

    text_hits: List[Tuple[int, str]] = []
    for key in OPTION_KEYS:
        option_text = options.get(key)
        if not option_text:
            continue
        norm_option = normalize_for_match(option_text)
        if norm_option and norm_option in norm_answer:
            text_hits.append((len(norm_option), key))
    text_hits.sort(reverse=True)
    if len(text_hits) == 1:
        return text_hits[0][1]
    if len(text_hits) >= 2 and text_hits[0][0] > text_hits[1][0]:
        return text_hits[0][1]
    return None


def retrieval_hit(gold_answer: str, docs: List[Any], retrieval_trace: Dict[str, Any]) -> int:
    target = normalize_for_match(gold_answer)
    if not target:
        return 0
    parts: List[str] = []
    if isinstance(docs, list):
        parts.extend([str(x) for x in docs])
    if retrieval_trace:
        parts.append(json.dumps(retrieval_trace, ensure_ascii=False))
    haystack = normalize_for_match("\n".join(parts))
    return int(bool(target and haystack and target in haystack))


def graph_trace_text(row: Dict[str, Any]) -> str:
    parts = [
        json.dumps(row.get("retrieval_trace") or {}, ensure_ascii=False),
        json.dumps(row.get("graph_trace") or {}, ensure_ascii=False),
    ]
    return "\n".join(parts)


def is_graph_fallback(row: Dict[str, Any]) -> bool:
    retrieval_trace = row.get("retrieval_trace") or {}
    return bool(retrieval_trace.get("degraded_to_hybrid"))


def is_graph_memory_error(row: Dict[str, Any]) -> bool:
    return "MemoryPoolOutOfMemoryError" in graph_trace_text(row)


def is_refusal_answer(row: Dict[str, Any]) -> bool:
    answer_text = str(row.get("answer_text") or "")
    if not answer_text:
        return True
    markers = [
        "\u65e0\u6cd5\u56de\u7b54",
        "\u4fe1\u606f\u4e0d\u8db3",
        "\u6839\u636e\u5df2\u77e5\u4fe1\u606f\u65e0\u6cd5",
        "\u672a\u63d0\u4f9b",
        "\u6ca1\u6709\u63d0\u5230",
    ]
    return any(marker in answer_text for marker in markers)


def percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return float(values[0])
    rank = max(1, int(math.ceil(len(values) * p)))
    idx = min(len(values) - 1, rank - 1)
    return float(sorted(values)[idx])


def load_samples(path: Path, max_samples: int = 0, sample_offset: int = 0) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    sample_offset = max(0, int(sample_offset or 0))
    if sample_offset:
        rows = rows[sample_offset:]
    if max_samples and max_samples > 0:
        return rows[:max_samples]
    return rows


def evaluate_one(
    session: requests.Session,
    endpoint: str,
    sample: Dict[str, Any],
    args: argparse.Namespace,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "query": build_query(sample),
        "mode": "local_kb",
        "kb_name": args.kb_name,
        "top_k": args.top_k,
        "score_threshold": args.score_threshold,
        "history": [],
        "stream": args.stream,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "return_direct": False,
        "retrieval_mode": args.retrieval_mode,
        "enable_graph": args.enable_graph,
        "graph_hops": args.graph_hops,
        "enable_rerank": args.enable_rerank,
        "return_retrieval_trace": True,
        "graph_context_in_prompt": args.graph_context_in_prompt,
        "graph_context_max_chars": args.graph_context_max_chars,
        "enforce_evidence": False,
        "return_evidence_mapping": False,
    }
    if args.model:
        payload["model"] = args.model
    if args.candidate_k is not None:
        payload["candidate_k"] = args.candidate_k
    if args.rerank_top_n is not None:
        payload["rerank_top_n"] = args.rerank_top_n
    if args.reranker_model:
        payload["reranker_model"] = args.reranker_model
    if args.reranker_max_length is not None:
        payload["reranker_max_length"] = args.reranker_max_length
    if args.rerank_doc_max_chars is not None:
        payload["rerank_doc_max_chars"] = args.rerank_doc_max_chars

    begin = time.perf_counter()
    http_status = -1
    response_payload: Dict[str, Any] = {}
    error_msg = ""
    try:
        with session.post(endpoint, json=payload, timeout=args.timeout, stream=True) as resp:
            http_status = resp.status_code
            response_payload = parse_response(resp)
            if http_status != 200 and not response_payload.get("error"):
                body = resp.text[:500]
                response_payload["error"] = f"HTTP {http_status}: {body}"
    except Exception as e:
        error_msg = f"{type(e).__name__}: {e}"
    latency_sec = time.perf_counter() - begin

    if error_msg:
        response_payload = {
            "answer_text": "",
            "docs": [],
            "retrieval_trace": {},
            "graph_context": "",
            "graph_trace": {},
            "error": error_msg,
        }

    answer_text = str(response_payload.get("answer_text") or "").strip()
    docs = response_payload.get("docs") or []
    retrieval_trace = response_payload.get("retrieval_trace") or {}
    graph_context = str(response_payload.get("graph_context") or "")
    graph_trace = response_payload.get("graph_trace") or {}
    error = str(response_payload.get("error") or "").strip()

    options = sample.get("options") or {}
    gold_option = str(sample.get("answer_idx") or "").strip().upper()
    gold_answer = str(sample.get("answer") or "").strip()
    pred_option = infer_pred_option(answer_text, options)
    pred_answer = str(options.get(pred_option, "") if pred_option else answer_text).strip()

    option_correct = int(bool(pred_option and gold_option and pred_option == gold_option))
    answer_em = int(bool(pred_answer and normalize_for_match(pred_answer) == normalize_for_match(gold_answer)))
    answer_f1 = char_f1(pred_answer, gold_answer) if pred_answer else 0.0
    retrieval_hit_flag = retrieval_hit(gold_answer, docs, retrieval_trace)
    graph_used = int(bool(graph_context.strip()))
    empty_answer = int(not answer_text)

    success = int(http_status == 200 and not error)
    if not success:
        option_correct = 0
        answer_em = 0
        answer_f1 = 0.0
        retrieval_hit_flag = 0
        graph_used = 0

    return {
        "question": sample.get("question", ""),
        "meta_info": sample.get("meta_info", ""),
        "gold_option": gold_option,
        "gold_answer": gold_answer,
        "pred_option": pred_option,
        "pred_answer": pred_answer,
        "answer_text": answer_text,
        "http_status": http_status,
        "success": success,
        "error": error,
        "latency_sec": round(latency_sec, 4),
        "option_correct": option_correct,
        "answer_em": answer_em,
        "answer_char_f1": round(answer_f1, 6),
        "retrieval_hit": retrieval_hit_flag,
        "graph_used": graph_used,
        "empty_answer": empty_answer,
        "docs_count": len(docs) if isinstance(docs, list) else 0,
        "docs": docs,
        "retrieval_trace": retrieval_trace,
        "graph_context": graph_context,
        "graph_trace": graph_trace,
    }


def summarize(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    total = len(results)
    success_rows = [x for x in results if x["success"] == 1]
    api_error_rows = [x for x in results if x["success"] != 1]
    wrong_rows = [x for x in success_rows if x["option_correct"] == 0]
    refusal_rows = [x for x in wrong_rows if (not x.get("pred_option")) or is_refusal_answer(x)]
    graph_fallback_rows = [x for x in success_rows if is_graph_fallback(x)]
    graph_memory_error_rows = [x for x in success_rows if is_graph_memory_error(x)]
    success = len(success_rows)
    errors = len(api_error_rows)
    latencies = [float(x["latency_sec"]) for x in success_rows]

    def mean_of(key: str) -> float:
        if not success_rows:
            return 0.0
        return float(sum(float(x[key]) for x in success_rows) / len(success_rows))

    def stage_values(key: str) -> List[float]:
        values: List[float] = []
        for row in success_rows:
            stages = (row.get("retrieval_trace") or {}).get("stages") or {}
            value = stages.get(key)
            if isinstance(value, (int, float)):
                values.append(float(value))
        return values

    def stage_mean(key: str) -> float:
        values = stage_values(key)
        return round(float(sum(values) / len(values)), 4) if values else 0.0

    def stage_p95(key: str) -> float:
        values = stage_values(key)
        return round(percentile(values, 0.95), 4) if values else 0.0

    summary = {
        "total": total,
        "success": success,
        "errors": errors,
        "api_error_count": errors,
        "wrong_case_count": len(wrong_rows),
        "refusal_count": len(refusal_rows),
        "graph_fallback_count": len(graph_fallback_rows),
        "graph_memory_error_count": len(graph_memory_error_rows),
        "success_rate": round(success / total, 6) if total else 0.0,
        "option_accuracy": round(mean_of("option_correct"), 6),
        "answer_em": round(mean_of("answer_em"), 6),
        "answer_char_f1": round(mean_of("answer_char_f1"), 6),
        "retrieval_hit_rate": round(mean_of("retrieval_hit"), 6),
        "graph_used_rate": round(mean_of("graph_used"), 6),
        "empty_answer_rate": round(mean_of("empty_answer"), 6),
        "latency_mean_sec": round(statistics.mean(latencies), 4) if latencies else 0.0,
        "latency_median_sec": round(statistics.median(latencies), 4) if latencies else 0.0,
        "latency_p95_sec": round(percentile(latencies, 0.95), 4) if latencies else 0.0,
        "retrieval_mean_sec": stage_mean("total_retrieval_sec"),
        "retrieval_p95_sec": stage_p95("total_retrieval_sec"),
        "dense_mean_sec": stage_mean("dense_sec"),
        "sparse_mean_sec": stage_mean("sparse_sec"),
        "llm_mean_sec": stage_mean("llm_total_sec"),
        "llm_first_token_mean_sec": stage_mean("llm_first_token_sec"),
        "context_chars_mean": stage_mean("context_chars"),
    }
    return summary


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_markdown_report(path: Path, summary: Dict[str, Any], config: Dict[str, Any], results: List[Dict[str, Any]]) -> None:
    bad_cases = [x for x in results if x["success"] == 1 and x["option_correct"] == 0][:20]
    api_errors = [x for x in results if x["success"] != 1][:20]
    config_labels = {
        "run_time": "运行时间",
        "endpoint": "接口地址",
        "kb_name": "知识库名称",
        "input_file": "输入数据文件",
        "retrieval_mode": "检索模式",
        "enable_graph": "是否启用图检索",
        "graph_hops": "图检索跳数",
        "top_k": "召回文档数",
        "score_threshold": "相似度阈值",
        "stream": "是否流式返回",
    }
    summary_labels = {
        "total": "总样本数",
        "success": "成功请求数",
        "errors": "接口错误数",
        "api_error_count": "接口错误数",
        "wrong_case_count": "答错样本数",
        "refusal_count": "拒答或未解析选项数",
        "graph_fallback_count": "图检索降级次数",
        "graph_memory_error_count": "图检索内存错误次数",
        "success_rate": "请求成功率",
        "option_accuracy": "选项准确率",
        "answer_em": "答案完全匹配率",
        "answer_char_f1": "字符级F1",
        "retrieval_hit_rate": "检索命中率",
        "graph_used_rate": "图上下文使用率",
        "empty_answer_rate": "空回答率",
        "latency_mean_sec": "平均耗时(秒)",
        "latency_median_sec": "中位耗时(秒)",
        "latency_p95_sec": "P95耗时(秒)",
    }
    lines = [
        "# MEDQA RAG Eval Report",
        "",
        "## Config",
        f"- run_time ({config_labels['run_time']}): {config['run_time']}",
        f"- endpoint ({config_labels['endpoint']}): {config['endpoint']}",
        f"- kb_name ({config_labels['kb_name']}): {config['kb_name']}",
        f"- input_file ({config_labels['input_file']}): {config['input_file']}",
        f"- retrieval_mode ({config_labels['retrieval_mode']}): {config['retrieval_mode']}",
        f"- enable_graph ({config_labels['enable_graph']}): {config['enable_graph']}",
        f"- graph_hops ({config_labels['graph_hops']}): {config['graph_hops']}",
        f"- top_k ({config_labels['top_k']}): {config['top_k']}",
        f"- score_threshold ({config_labels['score_threshold']}): {config['score_threshold']}",
        f"- stream ({config_labels['stream']}): {config['stream']}",
        f"- max_samples: {config.get('max_samples')}",
        f"- sample_offset: {config.get('sample_offset', 0)}",
        f"- sample_strategy: {config.get('sample_strategy', 'head')}",
        f"- sample_range: {config.get('sample_range', '')}",
        "",
        "## Summary",
        f"- total ({summary_labels['total']}): {summary['total']}",
        f"- success ({summary_labels['success']}): {summary['success']}",
        f"- errors ({summary_labels['errors']}): {summary['errors']}",
        f"- api_error_count ({summary_labels['api_error_count']}): {summary['api_error_count']}",
        f"- wrong_case_count ({summary_labels['wrong_case_count']}): {summary['wrong_case_count']}",
        f"- refusal_count ({summary_labels['refusal_count']}): {summary['refusal_count']}",
        f"- graph_fallback_count ({summary_labels['graph_fallback_count']}): {summary['graph_fallback_count']}",
        f"- graph_memory_error_count ({summary_labels['graph_memory_error_count']}): {summary['graph_memory_error_count']}",
        f"- success_rate ({summary_labels['success_rate']}): {summary['success_rate']}",
        f"- option_accuracy ({summary_labels['option_accuracy']}): {summary['option_accuracy']}",
        f"- answer_em ({summary_labels['answer_em']}): {summary['answer_em']}",
        f"- answer_char_f1 ({summary_labels['answer_char_f1']}): {summary['answer_char_f1']}",
        f"- retrieval_hit_rate ({summary_labels['retrieval_hit_rate']}): {summary['retrieval_hit_rate']}",
        f"- graph_used_rate ({summary_labels['graph_used_rate']}): {summary['graph_used_rate']}",
        f"- empty_answer_rate ({summary_labels['empty_answer_rate']}): {summary['empty_answer_rate']}",
        f"- latency_mean_sec ({summary_labels['latency_mean_sec']}): {summary['latency_mean_sec']}",
        f"- latency_median_sec ({summary_labels['latency_median_sec']}): {summary['latency_median_sec']}",
        f"- latency_p95_sec ({summary_labels['latency_p95_sec']}): {summary['latency_p95_sec']}",
        f"- retrieval_mean_sec: {summary.get('retrieval_mean_sec', 0.0)}",
        f"- retrieval_p95_sec: {summary.get('retrieval_p95_sec', 0.0)}",
        f"- dense_mean_sec: {summary.get('dense_mean_sec', 0.0)}",
        f"- sparse_mean_sec: {summary.get('sparse_mean_sec', 0.0)}",
        f"- llm_mean_sec: {summary.get('llm_mean_sec', 0.0)}",
        f"- llm_first_token_mean_sec: {summary.get('llm_first_token_mean_sec', 0.0)}",
        f"- context_chars_mean: {summary.get('context_chars_mean', 0.0)}",
        "",
        "## Notes",
        "- `errors` / `api_error_count` count only request-level failures such as timeout or HTTP error.",
        "- `wrong_case_count` counts successful responses whose final option is wrong or cannot be parsed.",
        "- `refusal_count` is a subset of wrong cases where the model refused or returned no option.",
        "- `graph_fallback_count` means GraphRAG was requested but degraded to hybrid retrieval.",
        "",
        "## API Errors (Top 20)",
        "| # | sample_index | http_status | error |",
        "|---|---|---|---|",
    ]
    if not api_errors:
        lines.append("| - | - | - | None |")
    else:
        for idx, row in enumerate(api_errors, start=1):
            err = str(row.get("error", "")).replace("\n", " ").strip()
            if len(err) > 120:
                err = err[:120] + "..."
            lines.append(
                f"| {idx} | {row.get('sample_index')} | {row.get('http_status')} | {err} |"
            )

    lines.extend([
        "",
        "## Wrong Cases (Top 20)",
        "| # | gold | pred | question | answer_text |",
        "|---|---|---|---|---|",
    ])
    if not bad_cases:
        lines.append("| - | - | - | None | None |")
    else:
        for idx, row in enumerate(bad_cases, start=1):
            q = str(row.get("question", "")).replace("\n", " ").strip()
            a = str(row.get("answer_text", "")).replace("\n", " ").strip()
            if len(q) > 50:
                q = q[:50] + "..."
            if len(a) > 80:
                a = a[:80] + "..."
            lines.append(f"| {idx} | {row.get('gold_option')} | {row.get('pred_option')} | {q} | {a} |")

    path.write_text("\n".join(lines), encoding="utf-8")
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate ChatChat RAG on MEDQA jsonl.")
    parser.add_argument("--input-file", default="data/test/medqa_sample_200.jsonl")
    parser.add_argument("--output-dir", default="data/test/eval_outputs")
    parser.add_argument("--api-base", default="http://127.0.0.1:7861")
    parser.add_argument("--endpoint", default="/chat/kb_chat")
    parser.add_argument("--kb-name", default="test2")
    parser.add_argument("--model", default="")
    parser.add_argument("--max-samples", type=int, default=100, help="0 means all samples")
    parser.add_argument("--sample-offset", type=int, default=0, help="0-based offset into the dataset")
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--sleep-seconds", type=float, default=0.0)
    parser.add_argument("--stream", action="store_true", help="Call API with stream=true")
    parser.add_argument("--temperature", type=float, default=0.1)
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--top-k", type=int, default=6)
    parser.add_argument("--score-threshold", type=float, default=0.5)
    parser.add_argument(
        "--retrieval-mode",
        default="hybrid_graph",
        choices=["dense", "hybrid", "hybrid_graph"],
    )
    parser.add_argument("--candidate-k", type=int, default=None)
    parser.add_argument("--enable-graph", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--graph-hops", type=int, default=2)
    parser.add_argument("--graph-context-in-prompt", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--graph-context-max-chars", type=int, default=1800)
    parser.add_argument("--enable-rerank", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--rerank-top-n", type=int, default=None)
    parser.add_argument("--reranker-model", default="")
    parser.add_argument("--reranker-max-length", type=int, default=512)
    parser.add_argument("--rerank-doc-max-chars", type=int, default=None)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    input_path = Path(args.input_file)
    if not input_path.exists():
        raise FileNotFoundError(f"input file not found: {input_path}")

    endpoint = args.api_base.rstrip("/") + "/" + args.endpoint.lstrip("/")
    now = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = Path(args.output_dir) / f"medqa_eval_{now}"
    run_dir.mkdir(parents=True, exist_ok=True)

    samples = load_samples(input_path, args.max_samples, args.sample_offset)
    if not samples:
        raise ValueError("no samples loaded")

    sample_start = int(args.sample_offset) + 1
    sample_end = int(args.sample_offset) + len(samples)

    print(f"[INFO] endpoint={endpoint}")
    print(f"[INFO] kb_name={args.kb_name}")
    print(f"[INFO] samples={len(samples)}")
    print(f"[INFO] sample_range={sample_start}-{sample_end}")
    print(f"[INFO] output_dir={run_dir}")

    results: List[Dict[str, Any]] = []
    with requests.Session() as session:
        for idx, sample in enumerate(samples, start=1):
            print(f"当前运行至第{idx}条问题")
            row = evaluate_one(session=session, endpoint=endpoint, sample=sample, args=args)
            row["sample_index"] = int(args.sample_offset) + idx
            results.append(row)

            if idx % 10 == 0 or idx == len(samples):
                print(
                    f"[PROGRESS] {idx}/{len(samples)} "
                    f"success={sum(x['success'] for x in results)} "
                    f"acc={round(sum(x['option_correct'] for x in results) / max(1, idx), 4)}"
                )
            if args.sleep_seconds > 0:
                time.sleep(args.sleep_seconds)

    summary = summarize(results)
    config = {
        "run_time": now,
        "endpoint": endpoint,
        "kb_name": args.kb_name,
        "input_file": str(input_path),
        "retrieval_mode": args.retrieval_mode,
        "enable_graph": args.enable_graph,
        "graph_hops": args.graph_hops,
        "top_k": args.top_k,
        "candidate_k": args.candidate_k,
        "score_threshold": args.score_threshold,
        "stream": args.stream,
        "enable_rerank": args.enable_rerank,
        "rerank_top_n": args.rerank_top_n,
        "reranker_model": args.reranker_model,
        "reranker_max_length": args.reranker_max_length,
        "rerank_doc_max_chars": args.rerank_doc_max_chars,
        "max_samples": args.max_samples,
        "sample_offset": args.sample_offset,
        "sample_strategy": "head",
        "sample_range": f"{sample_start}-{sample_end}",
    }

    details_path = run_dir / "medqa_eval_details.jsonl"
    summary_path = run_dir / "medqa_eval_summary.json"
    report_path = run_dir / "medqa_eval_report.md"

    write_jsonl(details_path, results)
    summary_path.write_text(
        json.dumps({"config": config, "summary": summary}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_markdown_report(report_path, summary, config, results)

    print("[DONE] summary:")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"[DONE] details: {details_path}")
    print(f"[DONE] summary: {summary_path}")
    print(f"[DONE] report: {report_path}")

    print(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


if __name__ == "__main__":
    main()
