# -*- coding: utf-8 -*-
"""
本文件用于 6.3 医疗 QA 检索效果实验的公共工具函数。
输入文件：data/test/knowledge/question.csv、data/test/knowledge/answer.csv、data/knowledge_base 下的已有知识库。
输出文件：由调用脚本决定，本文件本身不直接生成最终实验报告。
是否会构建知识库：不会。
是否会调用模型：仅在启用 rerank 的脚本中会加载本地 reranker 模型，不调用大语言模型。
是否会改变状态：不会修改业务代码；不重建知识库；只读已有数据。
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import math
import re
import statistics
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]
VENV_SITE_PACKAGES = PROJECT_ROOT / ".venv" / "Lib" / "site-packages"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if VENV_SITE_PACKAGES.exists() and str(VENV_SITE_PACKAGES) not in sys.path:
    sys.path.insert(0, str(VENV_SITE_PACKAGES))

try:
    from langchain_core.documents import Document
except Exception:  # pragma: no cover
    from langchain.docstore.document import Document

import jieba
from rank_bm25 import BM25Okapi

from chatchat.server.knowledge_base.kb_service.base import KBServiceFactory


OPTION_KEYS = ["A", "B", "C", "D", "E"]
DEFAULTS_PATH = EXP_ROOT / "configs" / "defaults.json"
_BM25_CACHE: Dict[str, Dict[str, Any]] = {}


def load_defaults() -> Dict[str, Any]:
    return json.loads(DEFAULTS_PATH.read_text(encoding="utf-8"))


DEFAULTS = load_defaults()


def project_path(*parts: str) -> Path:
    return PROJECT_ROOT.joinpath(*parts)


def exp_path(*parts: str) -> Path:
    return EXP_ROOT.joinpath(*parts)


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def now_str() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def save_json(path: Path, payload: Any) -> None:
    ensure_dir(path.parent)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=json_fallback),
        encoding="utf-8",
    )


def save_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, default=json_fallback) + "\n")


def save_text(path: Path, content: str) -> None:
    ensure_dir(path.parent)
    path.write_text(content, encoding="utf-8")


def json_fallback(value: Any) -> Any:
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, set):
        return list(value)
    return str(value)


def save_csv(path: Path, rows: Sequence[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def shorten(text: str, limit: int = 120) -> str:
    text = str(text or "").strip().replace("\n", " ")
    if len(text) <= limit:
        return text
    return text[:limit] + "..."


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def normalize_match_text(text: str) -> str:
    text = str(text or "").lower()
    text = "".join(text.split())
    cleaned = []
    for ch in text:
        if ("a" <= ch <= "z") or ("0" <= ch <= "9") or ("\u4e00" <= ch <= "\u9fff"):
            cleaned.append(ch)
    return "".join(cleaned)


def percentile(values: Sequence[float], p: float) -> float:
    if not values:
        return 0.0
    vals = sorted(float(v) for v in values)
    if len(vals) == 1:
        return vals[0]
    rank = max(1, int(math.ceil(len(vals) * p)))
    return vals[min(len(vals) - 1, rank - 1)]


class ProgressLogger:
    def __init__(self, total: int, label: str, every: int = 10):
        self.total = max(1, int(total))
        self.label = label
        self.every = max(1, int(every))
        self.start = time.perf_counter()

    def tick(self, current: int, extra: str = "") -> None:
        current = int(current)
        if current % self.every != 0 and current != self.total:
            return
        elapsed = time.perf_counter() - self.start
        speed = current / elapsed if elapsed > 0 else 0.0
        remain = max(self.total - current, 0)
        eta = remain / speed if speed > 0 else 0.0
        msg = (
            f"[{self.label}] {current}/{self.total} | "
            f"elapsed={elapsed:.1f}s | eta={eta:.1f}s"
        )
        if extra:
            msg += f" | {extra}"
        print(msg)


def read_questions(question_file: Optional[Path] = None) -> List[Dict[str, str]]:
    path = question_file or project_path(*DEFAULTS["question_file"].split("/"))
    rows: List[Dict[str, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            qid = str(row.get("question_id") or "").strip()
            content = str(row.get("content") or "").strip()
            if qid and content:
                rows.append({"question_id": qid, "content": content})
    return rows


def read_answers(answer_file: Optional[Path] = None) -> List[Dict[str, str]]:
    path = answer_file or project_path(*DEFAULTS["answer_file"].split("/"))
    rows: List[Dict[str, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            ans_id = str(row.get("ans_id") or "").strip()
            qid = str(row.get("question_id") or "").strip()
            content = str(row.get("content") or "").strip()
            if qid and content:
                rows.append({"ans_id": ans_id, "question_id": qid, "content": content})
    return rows


def build_answer_map(answer_rows: Sequence[Dict[str, str]]) -> Dict[str, List[Dict[str, str]]]:
    answers_by_qid: Dict[str, List[Dict[str, str]]] = {}
    for row in answer_rows:
        answers_by_qid.setdefault(row["question_id"], []).append(row)
    for qid, rows in answers_by_qid.items():
        rows.sort(key=lambda x: (safe_int(x.get("ans_id")), str(x.get("ans_id", ""))))
    return answers_by_qid


def build_question_lookup(question_rows: Sequence[Dict[str, str]]) -> Dict[str, List[str]]:
    lookup: Dict[str, List[str]] = {}
    for row in question_rows:
        key = normalize_match_text(row["content"])
        if not key:
            continue
        lookup.setdefault(key, []).append(row["question_id"])
    return lookup


def build_source_row_mapping(mapping_rows: Sequence[Dict[str, Any]]) -> Dict[Tuple[str, int], Dict[str, Any]]:
    mapping: Dict[Tuple[str, int], Dict[str, Any]] = {}
    for row in mapping_rows:
        source = str(row.get("source") or "").strip()
        if not source:
            continue
        row_no = safe_int(row.get("row"), default=-1)
        if row_no < 0:
            continue
        mapping[(source, row_no)] = dict(row)
    return mapping


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default


def get_kb_service(kb_name: str):
    return KBServiceFactory.get_service_by_name(kb_name)


def get_kb_folder(kb_name: str) -> Path:
    root = project_path(*DEFAULTS["knowledge_base_root"].split("/"))
    return root / kb_name


def load_docstore_items(kb_name: str) -> List[Tuple[str, Document]]:
    kb = get_kb_service(kb_name)
    if kb is None:
        raise RuntimeError(f"knowledge base not found: {kb_name}")
    with kb.load_vector_store().acquire() as vs:
        return list(vs.docstore._dict.items())


def list_metadata_keys(items: Sequence[Tuple[str, Document]], sample_limit: int = 20) -> Counter:
    counter: Counter = Counter()
    for _, doc in items[:sample_limit]:
        for key in (getattr(doc, "metadata", {}) or {}).keys():
            counter[key] += 1
    return counter


def extract_question_text_from_test2_content(content: str) -> Optional[str]:
    text = str(content or "")
    patterns = [
        r"患者提问[:：](.+?)(?:\n|医生解答[:：])",
        r"问题[:：](.+?)(?:\n|答案[:：]|答案预览[:：])",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.S)
        if match:
            value = normalize_space(match.group(1))
            if value:
                return value
    return None


def infer_question_id_from_doc(
    doc: Document,
    question_lookup: Dict[str, List[str]],
    source_row_mapping: Optional[Dict[Tuple[str, int], Dict[str, Any]]] = None,
) -> Tuple[Optional[str], str]:
    metadata = getattr(doc, "metadata", {}) or {}
    if metadata.get("question_id"):
        return str(metadata.get("question_id")), "metadata.question_id"

    source = str(metadata.get("source") or metadata.get("source_file") or "").strip()
    row_no = metadata.get("row")
    if source_row_mapping and source and row_no is not None:
        mapping_row = source_row_mapping.get((source, safe_int(row_no, default=-1)))
        if mapping_row:
            status = str(mapping_row.get("match_status") or "")
            if status == "matched_unique" and mapping_row.get("question_id"):
                return str(mapping_row.get("question_id")), "mapping.source_row_unique"
            if status == "matched_ambiguous":
                return None, "mapping.source_row_ambiguous"
            if status == "unmatched":
                return None, "mapping.source_row_unmatched"

    content = str(getattr(doc, "page_content", "") or "")
    parsed_question = extract_question_text_from_test2_content(content)
    if parsed_question:
        norm = normalize_match_text(parsed_question)
        qids = question_lookup.get(norm) or []
        if len(qids) == 1:
            return qids[0], "content.question_text_exact"
        if len(qids) > 1:
            return qids[0], "content.question_text_ambiguous"
    return None, "unresolved"


def serialize_metadata(metadata: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in (metadata or {}).items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            out[key] = value
        else:
            out[key] = str(value)
    return out


def distance_to_relevance(distance: float) -> float:
    return float(1.0 / (1.0 + max(float(distance), 0.0)))


def clean_query_for_retrieval(query: str) -> str:
    text = str(query or "").strip()
    if not text:
        return ""
    lines = [str(raw or "").strip() for raw in text.splitlines()]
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
    return "\n".join(kept).strip() or text


def normalize_scores(items: Dict[str, float]) -> Dict[str, float]:
    if not items:
        return {}
    values = list(items.values())
    min_v, max_v = min(values), max(values)
    if math.isclose(min_v, max_v):
        return {k: (1.0 if max_v > 0 else 0.0) for k in items}
    scale = max_v - min_v
    return {k: (v - min_v) / scale for k, v in items.items()}


def get_bm25_bundle(kb_name: str) -> Dict[str, Any]:
    if kb_name in _BM25_CACHE:
        return _BM25_CACHE[kb_name]
    items = load_docstore_items(kb_name)
    doc_ids = [doc_id for doc_id, _ in items]
    docs = [doc for _, doc in items]
    tokenized_corpus = [jieba.lcut_for_search(str(doc.page_content or "").strip()) for doc in docs]
    index = BM25Okapi(tokenized_corpus if tokenized_corpus else [[""]])
    bundle = {"doc_ids": doc_ids, "docs": docs, "index": index}
    _BM25_CACHE[kb_name] = bundle
    return bundle


def dense_search(
    kb_name: str,
    query: str,
    candidate_k: int = 20,
    score_threshold: float = 0.0,
) -> List[Dict[str, Any]]:
    kb = get_kb_service(kb_name)
    if kb is None:
        raise RuntimeError(f"knowledge base not found: {kb_name}")
    begin = time.perf_counter()
    with kb.load_vector_store().acquire() as vs:
        dense_results = vs.similarity_search_with_score(clean_query_for_retrieval(query), k=candidate_k)
    _ = time.perf_counter() - begin

    rows: List[Dict[str, Any]] = []
    for doc, distance in dense_results:
        score = distance_to_relevance(float(distance))
        if score < float(score_threshold):
            continue
        rows.append(
            {
                "doc": doc,
                "dense_score": score,
                "score": score,
                "distance": float(distance),
            }
        )
    return rows


def bm25_search(kb_name: str, query: str, candidate_k: int = 20) -> List[Dict[str, Any]]:
    bundle = get_bm25_bundle(kb_name)
    tokenized = jieba.lcut_for_search(clean_query_for_retrieval(query))
    scores = bundle["index"].get_scores(tokenized)
    paired = list(zip(bundle["doc_ids"], bundle["docs"], scores))
    paired.sort(key=lambda item: float(item[2]), reverse=True)
    rows: List[Dict[str, Any]] = []
    for doc_id, doc, score in paired[:candidate_k]:
        rows.append(
            {
                "doc_id": doc_id,
                "doc": doc,
                "bm25_score": float(score),
                "score": float(score),
            }
        )
    return rows


def merge_hybrid_candidates(
    dense_rows: Sequence[Dict[str, Any]],
    bm25_rows: Sequence[Dict[str, Any]],
    dense_weight: float = 0.5,
    sparse_weight: float = 0.5,
) -> List[Dict[str, Any]]:
    dense_map: Dict[str, Dict[str, Any]] = {}
    for row in dense_rows:
        doc = row["doc"]
        dense_map[str(id(doc))] = {"doc": doc, "dense_score": float(row.get("dense_score", 0.0))}
    sparse_map: Dict[str, Dict[str, Any]] = {}
    for row in bm25_rows:
        doc = row["doc"]
        sparse_map[str(id(doc))] = {"doc": doc, "bm25_score": float(row.get("bm25_score", 0.0))}

    dense_norm = normalize_scores({k: v["dense_score"] for k, v in dense_map.items()})
    sparse_norm = normalize_scores({k: v["bm25_score"] for k, v in sparse_map.items()})
    merged_keys = list(dict.fromkeys(list(dense_map.keys()) + list(sparse_map.keys())))

    merged: List[Dict[str, Any]] = []
    for key in merged_keys:
        doc = dense_map.get(key, {}).get("doc") or sparse_map.get(key, {}).get("doc")
        dense_score = float(dense_norm.get(key, 0.0))
        bm25_score = float(sparse_norm.get(key, 0.0))
        final_score = dense_weight * dense_score + sparse_weight * bm25_score
        merged.append(
            {
                "doc": doc,
                "dense_score": dense_score,
                "bm25_score": bm25_score,
                "score": final_score,
            }
        )
    merged.sort(key=lambda item: float(item.get("score", 0.0)), reverse=True)
    return merged


def rerank_candidates(
    query: str,
    candidates: Sequence[Dict[str, Any]],
    top_k: int,
    model_name_or_path: str,
    max_length: int = 512,
    device: str = "cpu",
) -> List[Dict[str, Any]]:
    from chatchat.server.reranker.reranker import LangchainReranker

    docs = [row["doc"] for row in candidates]
    if not docs:
        return []
    reranker = LangchainReranker(
        model_name_or_path=str(model_name_or_path),
        top_n=max(int(top_k), 1),
        device=str(device),
        max_length=int(max_length),
    )
    ranked_docs = list(reranker.compress_documents(docs, query))
    score_by_doc = {id(doc): float(doc.metadata.get("relevance_score", 0.0)) for doc in ranked_docs}
    row_by_doc = {id(row["doc"]): row for row in candidates}
    out: List[Dict[str, Any]] = []
    for doc in ranked_docs:
        base = dict(row_by_doc.get(id(doc), {}))
        base["doc"] = doc
        base["rerank_score"] = score_by_doc.get(id(doc), 0.0)
        base["score"] = base["rerank_score"]
        out.append(base)
    out.sort(key=lambda item: float(item.get("score", 0.0)), reverse=True)
    return out[:top_k]


def finalize_candidates(
    candidates: Sequence[Dict[str, Any]],
    question_lookup: Dict[str, List[str]],
    top_k: int,
    source_row_mapping: Optional[Dict[Tuple[str, int], Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for rank, row in enumerate(list(candidates)[:top_k], start=1):
        doc = row["doc"]
        metadata = serialize_metadata(getattr(doc, "metadata", {}) or {})
        question_id, resolve_mode = infer_question_id_from_doc(doc, question_lookup, source_row_mapping=source_row_mapping)
        rows.append(
            {
                "rank": rank,
                "score": float(row.get("score", 0.0)),
                "dense_score": float(row.get("dense_score", 0.0)),
                "bm25_score": float(row.get("bm25_score", 0.0)),
                "rerank_score": float(row.get("rerank_score", 0.0)),
                "question_id": question_id,
                "question_id_resolve_mode": resolve_mode,
                "content_preview": shorten(str(getattr(doc, "page_content", "") or ""), 180),
                "metadata": metadata,
            }
        )
    return rows


def compute_hit_metrics(gold_question_id: str, top_results: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    def hit_at(k: int) -> int:
        return int(any(row.get("question_id") == gold_question_id for row in top_results[:k]))

    rr = 0.0
    for row in top_results:
        if row.get("question_id") == gold_question_id:
            rr = 1.0 / float(row.get("rank") or 1)
            break
    return {
        "hit_at_1": hit_at(1),
        "hit_at_3": hit_at(3),
        "hit_at_5": hit_at(5),
        "rr": rr,
    }


def summarize_numeric(values: Sequence[float]) -> Dict[str, float]:
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return {"mean": 0.0, "median": 0.0, "p95": 0.0}
    return {
        "mean": round(statistics.mean(vals), 6),
        "median": round(statistics.median(vals), 6),
        "p95": round(percentile(vals, 0.95), 6),
    }


def markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(str(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    return "\n".join(lines)


def find_latest_output_dir(base_dir: Path) -> Optional[Path]:
    if not base_dir.exists():
        return None
    dirs = [p for p in base_dir.iterdir() if p.is_dir()]
    if not dirs:
        return None
    return max(dirs, key=lambda p: p.stat().st_mtime)


def safe_ratio(num: float, den: float) -> float:
    return float(num) / float(den) if den else 0.0


@dataclass
class EvalSummary:
    group_name: str
    sample_count: int
    judgeable_sample_count: int
    hit_at_1: float
    hit_at_3: float
    hit_at_5: float
    mrr: float
    latency_mean_sec: float
    latency_p95_sec: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "group_name": self.group_name,
            "sample_count": self.sample_count,
            "judgeable_sample_count": self.judgeable_sample_count,
            "hit_at_1": self.hit_at_1,
            "hit_at_3": self.hit_at_3,
            "hit_at_5": self.hit_at_5,
            "mrr": self.mrr,
            "latency_mean_sec": self.latency_mean_sec,
            "latency_p95_sec": self.latency_p95_sec,
        }
