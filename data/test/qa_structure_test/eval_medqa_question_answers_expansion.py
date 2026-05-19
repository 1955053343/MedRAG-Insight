from __future__ import annotations

import argparse
import json
import math
import pickle
import re
import statistics
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[3]
VENV_SITE_PACKAGES = PROJECT_ROOT / ".venv" / "Lib" / "site-packages"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if VENV_SITE_PACKAGES.exists() and str(VENV_SITE_PACKAGES) not in sys.path:
    sys.path.insert(0, str(VENV_SITE_PACKAGES))

import jieba
import requests
from rank_bm25 import BM25Okapi

from chatchat.server.knowledge_base.kb_service.base import KBServiceFactory
from chatchat.server.utils import get_default_llm


OPTION_KEYS = ["A", "B", "C", "D", "E"]
_BM25_CACHE: Dict[str, Dict[str, Any]] = {}


def resolve_path(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else PROJECT_ROOT / path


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


def build_mcq_query(sample: Dict[str, Any]) -> str:
    question = str(sample.get("question", "")).strip()
    options = sample.get("options") or {}
    lines = [f"题目：{question}", "选项："]
    for key in OPTION_KEYS:
        if key in options:
            lines.append(f"{key}. {options[key]}")
    return "\n".join(lines)


def build_llm_messages(sample: Dict[str, Any], expanded_context: str) -> List[Dict[str, str]]:
    question = str(sample.get("question", "")).strip()
    options = sample.get("options") or {}
    option_lines = [f"{key}. {options[key]}" for key in OPTION_KEYS if key in options]
    system_prompt = (
        "你是医学选择题助手。请结合参考历史问答与题干做出最佳判断。"
        "即使参考信息不完整，也要给出最可能的选项，不要只回答信息不足。"
        "输出格式固定为两行：\n答案：<A-E>\n理由：<一句话>"
    )
    user_prompt = (
        f"参考历史问答：\n{expanded_context}\n\n"
        f"现在的问题：\n{question}\n"
        f"{chr(10).join(option_lines)}\n\n"
        "请只输出：\n答案：<A-E>\n理由：<一句话>"
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def infer_pred_option(answer_text: str, options: Dict[str, str]) -> Optional[str]:
    if not options:
        return None
    text = str(answer_text or "")
    norm_answer = normalize_for_match(text)
    if not norm_answer:
        return None
    patterns = [
        r"(?:答案|选项|应选|选择|正确(?:答案|选项)?|故选|推荐)(?:是|为|：|:)?\s*([A-E])\b",
        r"^\s*([A-E])(?:[\.\、。:：\s]|$)",
        r"\b([A-E])\b",
    ]
    upper_text = text.upper()
    for pattern in patterns:
        match = re.search(pattern, upper_text)
        if match:
            option = str(match.group(1) or "").upper()
            if option in options:
                return option
    hits: List[Tuple[int, str]] = []
    for key in OPTION_KEYS:
        option_text = options.get(key)
        if not option_text:
            continue
        norm_option = normalize_for_match(option_text)
        if norm_option and norm_option in norm_answer:
            hits.append((len(norm_option), key))
    hits.sort(reverse=True)
    if len(hits) == 1:
        return hits[0][1]
    if len(hits) >= 2 and hits[0][0] > hits[1][0]:
        return hits[0][1]
    return None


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


def load_answer_index(path: Path) -> Dict[str, Any]:
    with path.open("rb") as f:
        payload = pickle.load(f)
    answers_by_question = payload.get("answers_by_question")
    if not isinstance(answers_by_question, dict):
        raise RuntimeError(f"invalid answer index payload: {path}")
    return payload


def normalize_scores(items: Dict[str, float]) -> Dict[str, float]:
    if not items:
        return {}
    values = list(items.values())
    v_min = min(values)
    v_max = max(values)
    if math.isclose(v_min, v_max):
        return {k: (1.0 if v_max > 0 else 0.0) for k in items}
    scale = v_max - v_min
    return {k: (v - v_min) / scale for k, v in items.items()}


def distance_to_relevance(distance: float) -> float:
    return float(1.0 / (1.0 + max(distance, 0.0)))


def clean_query_for_retrieval(query: str) -> str:
    text = str(query or "").strip()
    if not text:
        return ""
    lines = [str(raw_line or "").strip() for raw_line in text.splitlines()]
    kept: List[str] = []
    for line in lines:
        if not line:
            continue
        line = re.sub(r"^题目[:：]\s*", "", line)
        if re.match(r"^选项[:：]?\s*$", line):
            continue
        if re.match(r"^[A-E][\.\u3001\uFF0E]\s*", line, flags=re.IGNORECASE):
            continue
        kept.append(line)
    cleaned = "\n".join(kept).strip()
    return cleaned or text


def load_docstore_items(kb) -> List[Tuple[str, Any]]:
    with kb.load_vector_store().acquire() as vs:
        return list(vs.docstore._dict.items())


def get_bm25_bundle(kb) -> Dict[str, Any]:
    cache_key = str(kb.kb_name)
    items = load_docstore_items(kb)
    signature = tuple(sorted(doc_id for doc_id, _ in items))
    cached = _BM25_CACHE.get(cache_key)
    if cached and cached.get("signature") == signature:
        return cached

    doc_ids = [doc_id for doc_id, _ in items]
    docs = [doc for _, doc in items]
    tokenized_corpus = [jieba.lcut_for_search(str(doc.page_content or "").strip()) for doc in docs]
    index = BM25Okapi(tokenized_corpus) if tokenized_corpus else BM25Okapi([[""]])
    bundle = {
        "signature": signature,
        "doc_ids": doc_ids,
        "docs": docs,
        "index": index,
    }
    _BM25_CACHE[cache_key] = bundle
    return bundle


def retrieve_question_docs(
    kb,
    query: str,
    top_k: int,
    candidate_k: int,
    score_threshold: float,
    retrieval_mode: str,
) -> Tuple[List[Any], Dict[str, Any]]:
    normalized_query = clean_query_for_retrieval(query)
    trace = {
        "mode": retrieval_mode,
        "normalized_query": normalized_query,
        "top_k": int(top_k),
        "candidate_k": int(candidate_k),
        "score_threshold": float(score_threshold),
        "stages": {},
        "top_candidates": [],
    }

    dense_begin = time.perf_counter()
    with kb.load_vector_store().acquire() as vs:
        dense_results = vs.similarity_search_with_score(normalized_query, k=candidate_k)
    dense_sec = time.perf_counter() - dense_begin

    dense_map: Dict[str, Dict[str, Any]] = {}
    threshold = score_threshold if score_threshold < 1.0 else None
    for doc, distance in dense_results:
        score = distance_to_relevance(float(distance))
        if threshold is not None and score < threshold:
            continue
        meta = dict(doc.metadata or {})
        doc_id = str(meta.get("id") or meta.get("question_id") or "")
        if not doc_id:
            continue
        meta["id"] = doc_id
        doc.metadata = meta
        dense_map[doc_id] = {"doc": doc, "dense_score": score, "sparse_score": 0.0}

    sparse_begin = time.perf_counter()
    sparse_map: Dict[str, float] = {}
    if retrieval_mode in ("hybrid", "hybrid_graph"):
        bundle = get_bm25_bundle(kb)
        tokens = jieba.lcut_for_search(normalized_query)
        raw_scores = bundle["index"].get_scores(tokens)
        safe_len = min(len(bundle["doc_ids"]), len(raw_scores))
        ranked = sorted(
            ((idx, raw_scores[idx]) for idx in range(safe_len)),
            key=lambda x: float(x[1]),
            reverse=True,
        )[:candidate_k]
        sparse_raw = {bundle["doc_ids"][idx]: float(score) for idx, score in ranked}
        sparse_map = normalize_scores(sparse_raw)
        for idx, _ in ranked:
            doc = bundle["docs"][idx]
            meta = dict(doc.metadata or {})
            doc_id = str(meta.get("id") or meta.get("question_id") or bundle["doc_ids"][idx])
            meta["id"] = doc_id
            doc.metadata = meta
            if doc_id not in dense_map:
                dense_map[doc_id] = {"doc": doc, "dense_score": 0.0, "sparse_score": 0.0}
            dense_map[doc_id]["sparse_score"] = sparse_map.get(doc_id, 0.0)
    sparse_sec = time.perf_counter() - sparse_begin

    merged: List[Dict[str, Any]] = []
    for doc_id, item in dense_map.items():
        dense_score = float(item.get("dense_score", 0.0))
        sparse_score = float(item.get("sparse_score", 0.0))
        final_score = dense_score if retrieval_mode == "dense" else 0.5 * dense_score + 0.5 * sparse_score
        doc = item["doc"]
        meta = dict(doc.metadata or {})
        meta.update(
            {
                "dense_score": dense_score,
                "sparse_score": sparse_score,
                "final_score": final_score,
                "id": doc_id,
            }
        )
        doc.metadata = meta
        merged.append({"doc": doc, "dense_score": dense_score, "sparse_score": sparse_score, "final_score": final_score})

    merged.sort(key=lambda x: float(x["final_score"]), reverse=True)
    final_docs = [item["doc"] for item in merged[:top_k]]
    trace["stages"]["dense_sec"] = round(dense_sec, 4)
    trace["stages"]["sparse_sec"] = round(sparse_sec, 4)
    trace["stages"]["final_count"] = len(final_docs)
    trace["top_candidates"] = [
        {
            "question_id": str((item["doc"].metadata or {}).get("question_id") or ""),
            "dense_score": round(float(item["dense_score"]), 6),
            "sparse_score": round(float(item["sparse_score"]), 6),
            "final_score": round(float(item["final_score"]), 6),
        }
        for item in merged[:top_k]
    ]
    return final_docs, trace


def select_answers(
    answer_items: List[Dict[str, Any]],
    answers_per_question: int,
    answer_max_chars: int,
) -> List[str]:
    picked: List[str] = []
    for item in answer_items[: max(1, answers_per_question)]:
        text = str(item.get("content") or "").strip()
        if not text:
            continue
        if answer_max_chars > 0 and len(text) > answer_max_chars:
            text = text[:answer_max_chars].rstrip() + "..."
        picked.append(text)
    return picked


def expand_answers_context(
    retrieved_docs: List[Any],
    answers_by_question: Dict[str, List[Dict[str, Any]]],
    expand_top_questions: int,
    answers_per_question: int,
    answer_max_chars: int,
    context_max_chars: int,
) -> Tuple[str, List[Dict[str, Any]]]:
    sections: List[str] = []
    expanded_items: List[Dict[str, Any]] = []
    for doc in retrieved_docs[: max(1, expand_top_questions)]:
        meta = dict(doc.metadata or {})
        question_id = str(meta.get("question_id") or "").strip()
        question_text = str(doc.page_content or "").strip()
        if question_text.startswith("问题："):
            question_text = question_text.split("\n", 1)[0].replace("问题：", "", 1).strip()
        answers = select_answers(
            answers_by_question.get(question_id, []),
            answers_per_question=answers_per_question,
            answer_max_chars=answer_max_chars,
        )
        section_lines = [f"相似问题（question_id={question_id}）：{question_text}"]
        for idx, answer in enumerate(answers, start=1):
            section_lines.append(f"参考回答{idx}：{answer}")
        section = "\n".join(section_lines).strip()
        if not section:
            continue
        if context_max_chars > 0 and sections:
            joined = "\n\n".join(sections + [section])
            if len(joined) > context_max_chars:
                break
        sections.append(section)
        expanded_items.append(
            {
                "question_id": question_id,
                "question_text": question_text,
                "answers": answers,
            }
        )
    context = "\n\n".join(sections).strip()
    if context_max_chars > 0 and len(context) > context_max_chars:
        context = context[:context_max_chars].rstrip() + "..."
    return context, expanded_items


def call_chat_completions(
    session: requests.Session,
    endpoint: str,
    model: str,
    messages: List[Dict[str, str]],
    temperature: float,
    max_tokens: int,
    timeout: float,
) -> str:
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    resp = session.post(endpoint, json=payload, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    return str((((data.get("choices") or [{}])[0]).get("message") or {}).get("content") or "").strip()


def retrieval_hit(gold_answer: str, expanded_items: List[Dict[str, Any]], retrieved_docs: List[Any]) -> int:
    target = normalize_for_match(gold_answer)
    if not target:
        return 0
    parts: List[str] = []
    for item in expanded_items:
        parts.append(str(item.get("question_text") or ""))
        parts.extend([str(x) for x in item.get("answers") or []])
    parts.extend([str(getattr(doc, "page_content", "") or "") for doc in retrieved_docs])
    haystack = normalize_for_match("\n".join(parts))
    return int(bool(target and haystack and target in haystack))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate question + answers expansion: retrieve similar questions, then expand answers by question_id."
    )
    parser.add_argument("--input-file", default="data/test/medqa_sample_200.jsonl")
    parser.add_argument("--output-dir", default="data/test/qa_structure_test/eval_outputs")
    parser.add_argument("--api-base", default="http://127.0.0.1:7861")
    parser.add_argument("--chat-endpoint", default="/v1/chat/completions")
    parser.add_argument("--kb-name", default="test2_qa_question")
    parser.add_argument("--answer-index", default="data/test/qa_structure_test/index/test2_qa_question.answers.pkl")
    parser.add_argument("--model", default=get_default_llm())
    parser.add_argument("--max-samples", type=int, default=50)
    parser.add_argument("--sample-offset", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--sleep-seconds", type=float, default=0.0)
    parser.add_argument("--temperature", type=float, default=0.1)
    parser.add_argument("--max-tokens", type=int, default=128)
    parser.add_argument("--retrieval-mode", default="hybrid", choices=["dense", "hybrid", "hybrid_graph"])
    parser.add_argument("--question-top-k", type=int, default=5)
    parser.add_argument("--candidate-k", type=int, default=20)
    parser.add_argument("--score-threshold", type=float, default=0.5)
    parser.add_argument("--expand-top-questions", type=int, default=3)
    parser.add_argument("--answers-per-question", type=int, default=2)
    parser.add_argument("--answer-max-chars", type=int, default=220)
    parser.add_argument("--context-max-chars", type=int, default=2200)
    return parser.parse_args()


def evaluate_one(
    session: requests.Session,
    chat_endpoint: str,
    kb,
    answers_by_question: Dict[str, List[Dict[str, Any]]],
    sample: Dict[str, Any],
    args: argparse.Namespace,
) -> Dict[str, Any]:
    query = build_mcq_query(sample)
    retrieval_begin = time.perf_counter()
    retrieved_docs, retrieval_trace = retrieve_question_docs(
        kb=kb,
        query=query,
        top_k=args.question_top_k,
        score_threshold=args.score_threshold,
        retrieval_mode=args.retrieval_mode,
        candidate_k=args.candidate_k,
    )
    retrieval_sec = time.perf_counter() - retrieval_begin
    expanded_context, expanded_items = expand_answers_context(
        retrieved_docs=retrieved_docs,
        answers_by_question=answers_by_question,
        expand_top_questions=args.expand_top_questions,
        answers_per_question=args.answers_per_question,
        answer_max_chars=args.answer_max_chars,
        context_max_chars=args.context_max_chars,
    )
    messages = build_llm_messages(sample, expanded_context)
    llm_begin = time.perf_counter()
    answer_text = call_chat_completions(
        session=session,
        endpoint=chat_endpoint,
        model=args.model,
        messages=messages,
        temperature=args.temperature,
        max_tokens=args.max_tokens,
        timeout=args.timeout,
    )
    llm_sec = time.perf_counter() - llm_begin

    pred_option = infer_pred_option(answer_text, sample.get("options") or {})
    gold_option = str(sample.get("answer_idx") or sample.get("answer") or "").strip().upper()
    gold_answer = str(sample.get("answer") or "").strip()
    pred_answer = str((sample.get("options") or {}).get(pred_option, "")).strip() if pred_option else ""
    hit = retrieval_hit(gold_answer, expanded_items, retrieved_docs)
    return {
        "question": str(sample.get("question") or ""),
        "meta_info": str(sample.get("meta_info") or ""),
        "gold_option": gold_option,
        "gold_answer": gold_answer,
        "pred_option": pred_option,
        "pred_answer": pred_answer,
        "answer_text": answer_text,
        "success": 1,
        "error": "",
        "option_correct": int(bool(pred_option and pred_option == gold_option)),
        "answer_em": int(normalize_for_match(pred_answer) == normalize_for_match(gold_answer) and bool(pred_answer)),
        "answer_char_f1": round(char_f1(pred_answer, gold_answer), 6),
        "retrieval_hit": hit,
        "latency_sec": round(retrieval_sec + llm_sec, 4),
        "retrieval_sec": round(retrieval_sec, 4),
        "llm_sec": round(llm_sec, 4),
        "docs_count": len(retrieved_docs),
        "context_chars": len(expanded_context),
        "retrieved_questions": [
            {
                "question_id": str((doc.metadata or {}).get("question_id") or ""),
                "source": str((doc.metadata or {}).get("source") or (doc.metadata or {}).get("source_file") or ""),
                "page_content": str(doc.page_content or "")[:240],
                "dense_score": float((doc.metadata or {}).get("dense_score") or 0.0),
                "sparse_score": float((doc.metadata or {}).get("sparse_score") or 0.0),
                "final_score": float((doc.metadata or {}).get("final_score") or 0.0),
            }
            for doc in retrieved_docs
        ],
        "expanded_items": expanded_items,
        "retrieval_trace": retrieval_trace,
    }


def summarize(rows: List[Dict[str, Any]], config: Dict[str, Any]) -> Dict[str, Any]:
    success_rows = [r for r in rows if int(r.get("success", 0)) == 1]
    latencies = [float(r.get("latency_sec", 0.0)) for r in success_rows]
    retrieval_secs = [float(r.get("retrieval_sec", 0.0)) for r in success_rows]
    llm_secs = [float(r.get("llm_sec", 0.0)) for r in success_rows]
    context_chars = [int(r.get("context_chars", 0)) for r in success_rows]
    summary = {
        "total": len(rows),
        "success": len(success_rows),
        "errors": len(rows) - len(success_rows),
        "wrong_case_count": sum(1 for r in success_rows if int(r.get("option_correct", 0)) != 1),
        "refusal_count": sum(1 for r in success_rows if not r.get("pred_option")),
        "success_rate": round(len(success_rows) / max(1, len(rows)), 6),
        "option_accuracy": round(sum(int(r.get("option_correct", 0)) for r in success_rows) / max(1, len(success_rows)), 6),
        "answer_em": round(sum(int(r.get("answer_em", 0)) for r in success_rows) / max(1, len(success_rows)), 6),
        "answer_char_f1": round(sum(float(r.get("answer_char_f1", 0.0)) for r in success_rows) / max(1, len(success_rows)), 6),
        "retrieval_hit_rate": round(sum(int(r.get("retrieval_hit", 0)) for r in success_rows) / max(1, len(success_rows)), 6),
        "latency_mean_sec": round(statistics.mean(latencies), 4) if latencies else 0.0,
        "latency_median_sec": round(statistics.median(latencies), 4) if latencies else 0.0,
        "latency_p95_sec": round(percentile(latencies, 0.95), 4) if latencies else 0.0,
        "retrieval_mean_sec": round(statistics.mean(retrieval_secs), 4) if retrieval_secs else 0.0,
        "llm_mean_sec": round(statistics.mean(llm_secs), 4) if llm_secs else 0.0,
        "context_chars_mean": round(statistics.mean(context_chars), 2) if context_chars else 0.0,
    }
    return {"config": config, "summary": summary}


def write_outputs(rows: List[Dict[str, Any]], payload: Dict[str, Any], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    details_path = out_dir / "medqa_eval_details.jsonl"
    with details_path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    summary_path = out_dir / "medqa_eval_summary.json"
    summary_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    wrong_rows = [r for r in rows if int(r.get("success", 0)) == 1 and int(r.get("option_correct", 0)) != 1][:20]
    report_lines = [
        "# MEDQA QA-Expansion Eval Report",
        "",
        "## Config",
    ]
    for key, value in payload["config"].items():
        report_lines.append(f"- {key}: {value}")
    report_lines += [
        "",
        "## Summary",
    ]
    for key, value in payload["summary"].items():
        report_lines.append(f"- {key}: {value}")
    report_lines += [
        "",
        "## Wrong Cases (Top 20)",
        "| # | gold | pred | question | answer_text |",
        "|---|---|---|---|---|",
    ]
    if wrong_rows:
        for idx, row in enumerate(wrong_rows, start=1):
            question = str(row.get("question") or "").replace("\n", " ").replace("|", "\\|")
            answer_text = str(row.get("answer_text") or "").replace("\n", " ").replace("|", "\\|")
            report_lines.append(
                f"| {idx} | {row.get('gold_option','')} | {row.get('pred_option') or 'None'} | {question[:120]} | {answer_text[:160]} |"
            )
    else:
        report_lines.append("| - | - | - | None | None |")

    report_path = out_dir / "medqa_eval_report.md"
    report_path.write_text("\n".join(report_lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    input_file = resolve_path(args.input_file)
    output_root = resolve_path(args.output_dir)
    answer_index_path = resolve_path(args.answer_index)
    chat_endpoint = args.api_base.rstrip("/") + args.chat_endpoint

    kb = KBServiceFactory.get_service_by_name(args.kb_name)
    if kb is None:
        raise RuntimeError(f"knowledge base not found: {args.kb_name}")

    answer_index_payload = load_answer_index(answer_index_path)
    answers_by_question = answer_index_payload["answers_by_question"]
    samples = load_samples(input_file, args.max_samples, args.sample_offset)
    session = requests.Session()

    rows: List[Dict[str, Any]] = []
    for idx, sample in enumerate(samples, start=1):
        try:
            row = evaluate_one(session, chat_endpoint, kb, answers_by_question, sample, args)
        except Exception as e:
            row = {
                "question": str(sample.get("question") or ""),
                "meta_info": str(sample.get("meta_info") or ""),
                "gold_option": str(sample.get("answer") or "").strip().upper(),
                "gold_answer": "",
                "pred_option": None,
                "pred_answer": "",
                "answer_text": "",
                "success": 0,
                "error": str(e),
                "option_correct": 0,
                "answer_em": 0,
                "answer_char_f1": 0.0,
                "retrieval_hit": 0,
                "latency_sec": 0.0,
                "retrieval_sec": 0.0,
                "llm_sec": 0.0,
                "docs_count": 0,
                "context_chars": 0,
                "retrieved_questions": [],
                "expanded_items": [],
                "retrieval_trace": {},
            }
        row["sample_index"] = idx + max(0, int(args.sample_offset or 0))
        rows.append(row)
        if args.sleep_seconds > 0:
            time.sleep(args.sleep_seconds)

    run_time = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = output_root / f"medqa_eval_{run_time}"
    config = {
        "run_time": run_time,
        "chat_endpoint": chat_endpoint,
        "kb_name": args.kb_name,
        "answer_index": str(answer_index_path),
        "input_file": str(input_file),
        "model": args.model,
        "retrieval_mode": args.retrieval_mode,
        "question_top_k": args.question_top_k,
        "candidate_k": args.candidate_k,
        "score_threshold": args.score_threshold,
        "expand_top_questions": args.expand_top_questions,
        "answers_per_question": args.answers_per_question,
        "answer_max_chars": args.answer_max_chars,
        "context_max_chars": args.context_max_chars,
        "max_samples": args.max_samples,
        "sample_offset": args.sample_offset,
        "sample_range": f"{max(1, args.sample_offset + 1)}-{args.sample_offset + len(samples)}",
    }
    payload = summarize(rows, config)
    write_outputs(rows, payload, out_dir)
    print(f"[DONE] output_dir={out_dir}")


if __name__ == "__main__":
    main()
