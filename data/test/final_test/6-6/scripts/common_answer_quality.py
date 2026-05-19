# -*- coding: utf-8 -*-
"""
脚本用途：
本文件用于第 6.6 节“不同增强模块对回答质量的影响”实验的公共工具函数，包括路径处理、
测试集读取、结果文件读写、进度输出、文本归一化、字符级指标、Embedding 相似度计算、
以及最新运行目录解析等。
输入文件：
- data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl
- data/test/final_test/6-4/outputs/reflection_eval_set_debug_20.jsonl
- data/test/final_test/6-6/outputs/answer_quality/* 下的实验结果
输出文件：
- 由调用脚本决定；本文件自身不直接产出实验报告
是否调用大语言模型：
- 不调用
是否调用图谱：
- 不调用
是否高成本：
- 否；仅在使用 Embedding 相似度时会调用 embedding 模型
是否会改变系统状态：
- 不会；仅在 6-6 目录下写入分析结果
"""

from __future__ import annotations

import csv
import json
import math
import random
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
FINAL_64_ROOT = PROJECT_ROOT / "data" / "test" / "final_test" / "6-4"

DEFAULT_EVAL_SET = FINAL_64_ROOT / "outputs" / "reflection_eval_set_200.jsonl"
DEFAULT_DEBUG_SET = FINAL_64_ROOT / "outputs" / "reflection_eval_set_debug_20.jsonl"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def now_str() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def json_fallback(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, set):
        return sorted(value)
    return str(value)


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


def save_csv(path: Path, rows: Sequence[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def normalize_space(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def shorten(text: Any, limit: int = 160) -> str:
    value = normalize_space(text)
    if len(value) <= limit:
        return value
    return value[:limit] + "..."


def normalize_match_text(text: Any) -> str:
    value = str(text or "").lower()
    value = "".join(value.split())
    chars: List[str] = []
    for ch in value:
        if ("a" <= ch <= "z") or ("0" <= ch <= "9") or ("\u4e00" <= ch <= "\u9fff"):
            chars.append(ch)
    return "".join(chars)


def clean_answer_text(text: Any) -> str:
    value = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def percentile(values: Sequence[float], p: float) -> float:
    if not values:
        return 0.0
    vals = sorted(float(v) for v in values)
    if len(vals) == 1:
        return vals[0]
    rank = max(1, int(math.ceil(len(vals) * p)))
    return vals[min(rank - 1, len(vals) - 1)]


class ProgressLogger:
    def __init__(self, total: int, label: str, every: int = 1):
        self.total = max(int(total), 1)
        self.label = label
        self.every = max(int(every), 1)
        self.start = time.perf_counter()

    def tick(self, current: int, extra: str = "") -> str:
        current = int(current)
        if current % self.every != 0 and current != self.total:
            return ""
        elapsed = time.perf_counter() - self.start
        avg = elapsed / max(current, 1)
        remain = max(self.total - current, 0)
        eta = avg * remain
        msg = (
            f"[{self.label}] {current}/{self.total} | "
            f"elapsed={elapsed:.1f}s | avg={avg:.2f}s | eta={eta:.1f}s"
        )
        if extra:
            msg += f" | {extra}"
        print(msg)
        return msg


def latest_subdir(base: Path) -> Optional[Path]:
    if not base.exists():
        return None
    dirs = [p for p in base.iterdir() if p.is_dir()]
    if not dirs:
        return None
    dirs.sort(key=lambda p: p.name)
    return dirs[-1]


def resolve_latest_answer_quality_run(run_dir: Optional[str] = None) -> Path:
    if run_dir:
        path = Path(run_dir)
        if not path.is_absolute():
            path = PROJECT_ROOT / run_dir
        return path
    latest = latest_subdir(EXP_ROOT / "outputs" / "answer_quality")
    if latest is None:
        raise FileNotFoundError("未找到 6-6 answer_quality 输出目录。")
    return latest


def choose_eval_set() -> Tuple[Path, Optional[Path]]:
    if DEFAULT_EVAL_SET.exists():
        debug = DEFAULT_DEBUG_SET if DEFAULT_DEBUG_SET.exists() else None
        return DEFAULT_EVAL_SET, debug
    if DEFAULT_DEBUG_SET.exists():
        return DEFAULT_DEBUG_SET, DEFAULT_DEBUG_SET
    fallback = sorted((FINAL_64_ROOT / "outputs").glob("reflection_eval_set*.jsonl"))
    if not fallback:
        raise FileNotFoundError("未找到 6-4 自反思困难测试集。")
    formal = fallback[0]
    debug = fallback[0]
    return formal, debug


def load_eval_rows(path: Path) -> List[Dict[str, Any]]:
    return load_jsonl(path)


def extract_sample_id(row: Dict[str, Any]) -> str:
    for key in ("reflection_eval_id", "sample_id", "id"):
        value = str(row.get(key) or "").strip()
        if value:
            return value
    qid = str(row.get("gold_question_id") or row.get("question_id") or "").strip()
    subset = str(row.get("subset") or "sample").strip()
    if qid:
        return f"{subset}::{qid}"
    return f"{subset}::row_{abs(hash(json.dumps(row, ensure_ascii=False, sort_keys=True))) % 10**10}"


def extract_gold_question_id(row: Dict[str, Any]) -> str:
    for key in ("gold_question_id", "question_id"):
        value = str(row.get(key) or "").strip()
        if value:
            return value
    return ""


def extract_reference_answers(row: Dict[str, Any]) -> List[str]:
    values = row.get("answers")
    answers: List[str] = []
    if isinstance(values, list):
        for item in values:
            text = normalize_space(item)
            if text:
                answers.append(text)
    elif isinstance(values, str):
        text = normalize_space(values)
        if text:
            answers.append(text)
    for key in ("answer", "reference_answer", "gold_answer"):
        text = normalize_space(row.get(key))
        if text:
            answers.append(text)
    dedup: List[str] = []
    seen = set()
    for item in answers:
        if item not in seen:
            seen.add(item)
            dedup.append(item)
    return dedup


def extract_query(row: Dict[str, Any]) -> str:
    for key in ("query", "question", "user_query"):
        value = normalize_space(row.get(key))
        if value:
            return value
    return ""


def summarize_source_docs(source_documents: Any, limit: int = 3) -> List[str]:
    if not isinstance(source_documents, list):
        return []
    previews: List[str] = []
    for item in source_documents[:limit]:
        previews.append(shorten(item, 180))
    return previews


def count_reflection_rewrites(reflection_trace: Any) -> int:
    if not isinstance(reflection_trace, dict):
        return 0
    rounds = reflection_trace.get("rounds") or []
    count = 0
    for item in rounds:
        if not isinstance(item, dict):
            continue
        rewrite_payload = item.get("rewrite")
        rewritten_query = normalize_space(item.get("rewritten_query"))
        legacy_rewrite_query = normalize_space(item.get("rewrite_query"))
        if (
            item.get("should_rewrite")
            or legacy_rewrite_query
            or rewritten_query
            or (isinstance(rewrite_payload, dict) and normalize_space(rewrite_payload.get("rewritten_query")))
        ):
            count += 1
    return count


def extract_reflection_round_count(reflection_trace: Any) -> int:
    if not isinstance(reflection_trace, dict):
        return 0
    rounds = reflection_trace.get("rounds")
    if isinstance(rounds, list):
        return len(rounds)
    total = reflection_trace.get("total_rounds")
    try:
        return int(total)
    except Exception:
        return 0


def parse_chat_output(raw_response: Any) -> Dict[str, Any]:
    if isinstance(raw_response, str):
        try:
            payload = json.loads(raw_response)
        except Exception:
            payload = {"choices": [{"message": {"content": str(raw_response)}}]}
    elif isinstance(raw_response, dict):
        payload = raw_response
    else:
        payload = {"choices": [{"message": {"content": str(raw_response)}}]}

    choices = payload.get("choices") or [{}]
    choice = choices[0] if choices else {}
    message = choice.get("message") or {}
    content = str(message.get("content") or payload.get("content") or "")
    return {
        "payload": payload,
        "answer_raw": content,
        "answer_clean": clean_answer_text(content),
        "source_documents": payload.get("docs") or [],
        "knowledge_matches": payload.get("knowledge_matches") or [],
        "retrieval_trace": payload.get("retrieval_trace") or {},
        "reflection_trace": payload.get("reflection_trace") or {},
        "graph_context": str(payload.get("graph_context") or ""),
        "graph_trace": payload.get("graph_trace") or {},
        "evidence_mapping": payload.get("evidence_mapping") or [],
        "error": str(payload.get("error") or ""),
    }


def lcs_length(a: str, b: str) -> int:
    if not a or not b:
        return 0
    m = len(b)
    dp = [0] * (m + 1)
    for ch_a in a:
        prev = 0
        for j, ch_b in enumerate(b, start=1):
            temp = dp[j]
            if ch_a == ch_b:
                dp[j] = prev + 1
            else:
                dp[j] = max(dp[j], dp[j - 1])
            prev = temp
    return dp[m]


def rouge_l_char_f1(pred: str, gold: str) -> float:
    p = normalize_match_text(pred)
    g = normalize_match_text(gold)
    if not p or not g:
        return 0.0
    lcs = lcs_length(p, g)
    if lcs <= 0:
        return 0.0
    precision = lcs / len(p)
    recall = lcs / len(g)
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def char_f1(pred: str, gold: str) -> float:
    p = normalize_match_text(pred)
    g = normalize_match_text(gold)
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


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(float(x) * float(y) for x, y in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(float(x) * float(x) for x in vec_a))
    norm_b = math.sqrt(sum(float(y) * float(y) for y in vec_b))
    if norm_a <= 0 or norm_b <= 0:
        return 0.0
    return dot / (norm_a * norm_b)


@dataclass
class GroupSpec:
    name: str
    retrieval_mode: str
    enable_rerank: bool
    enable_graph: bool
    enable_reflection_rag: bool
    max_reflection_rounds: int
    graph_context_in_prompt: bool


def build_group_specs(reflection_max_round: int = 2) -> Dict[str, GroupSpec]:
    return {
        "basic_rag": GroupSpec(
            name="basic_rag",
            retrieval_mode="hybrid",
            enable_rerank=False,
            enable_graph=False,
            enable_reflection_rag=False,
            max_reflection_rounds=1,
            graph_context_in_prompt=False,
        ),
        "rag_rerank": GroupSpec(
            name="rag_rerank",
            retrieval_mode="hybrid",
            enable_rerank=True,
            enable_graph=False,
            enable_reflection_rag=False,
            max_reflection_rounds=1,
            graph_context_in_prompt=False,
        ),
        "rag_graph": GroupSpec(
            name="rag_graph",
            retrieval_mode="hybrid_graph",
            enable_rerank=False,
            enable_graph=True,
            enable_reflection_rag=False,
            max_reflection_rounds=1,
            graph_context_in_prompt=True,
        ),
        "rag_reflection": GroupSpec(
            name="rag_reflection",
            retrieval_mode="hybrid",
            enable_rerank=False,
            enable_graph=False,
            enable_reflection_rag=True,
            max_reflection_rounds=reflection_max_round,
            graph_context_in_prompt=False,
        ),
        "full_rag": GroupSpec(
            name="full_rag",
            retrieval_mode="hybrid_graph",
            enable_rerank=True,
            enable_graph=True,
            enable_reflection_rag=True,
            max_reflection_rounds=reflection_max_round,
            graph_context_in_prompt=True,
        ),
    }


class EmbeddingSimilarityScorer:
    def __init__(self, embed_model: str):
        from chatchat.server.utils import get_Embeddings

        self.embed_model = embed_model
        self.embeddings = get_Embeddings(embed_model=embed_model)
        self.cache: Dict[str, List[float]] = {}

    def encode_texts(self, texts: Sequence[str]) -> None:
        missing = [t for t in texts if t not in self.cache and normalize_space(t)]
        if not missing:
            return
        vectors = self.embeddings.embed_documents(list(missing))
        for text, vec in zip(missing, vectors):
            self.cache[text] = list(vec)

    def similarity(self, text: str, references: Sequence[str]) -> float:
        text = normalize_space(text)
        refs = [normalize_space(x) for x in references if normalize_space(x)]
        if not text or not refs:
            return 0.0
        self.encode_texts([text, *refs])
        answer_vec = self.cache.get(text)
        if not answer_vec:
            return 0.0
        best = 0.0
        for ref in refs:
            ref_vec = self.cache.get(ref)
            if not ref_vec:
                continue
            best = max(best, cosine_similarity(answer_vec, ref_vec))
        return best


def mean_or_zero(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return float(statistics.mean(values))


def median_or_zero(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return float(statistics.median(values))


def detect_group_names(rows: Sequence[Dict[str, Any]]) -> List[str]:
    names = sorted({str(r.get("group_name") or "").strip() for r in rows if str(r.get("group_name") or "").strip()})
    return names


def maybe_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    return text in {"1", "true", "yes", "y", "on"}
