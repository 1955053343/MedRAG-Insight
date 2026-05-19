# -*- coding: utf-8 -*-
"""
本文件用于第 6.5 节“图谱增强前后检索效果对比实验”的公共工具函数。
输入文件：
- 6-4 困难测试集；
- 项目内 question.csv；
- test2_qa_question_only 现有知识库；
- 运行中生成的 6-5 检索实验结果文件。
输出文件：由调用脚本决定，本文件本身不直接输出实验报告。
是否调用大模型：不会。
是否会修改知识库 / 向量库 / Neo4j：不会，只做只读分析和结果文件写入。
运行风险：低。仅在 data/test/final_test/6-5 目录下写新文件。
推荐运行方式：
conda activate biyesheji
cd /d F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server
python data/test/final_test/6-5/scripts/xxx.py
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import math
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]
FINAL_64_ROOT = PROJECT_ROOT / "data" / "test" / "final_test" / "6-4"
QUESTION_CSV = PROJECT_ROOT / "data" / "test" / "knowledge" / "question.csv"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def exp_path(*parts: str) -> Path:
    return EXP_ROOT.joinpath(*parts)


def now_str() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def json_fallback(value: Any) -> Any:
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, set):
        return list(value)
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
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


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


def shorten(text: Any, limit: int = 140) -> str:
    value = normalize_space(text)
    return value if len(value) <= limit else value[:limit] + "..."


def normalize_match_text(text: Any) -> str:
    value = str(text or "").lower()
    value = "".join(value.split())
    cleaned = []
    for ch in value:
        if ("a" <= ch <= "z") or ("0" <= ch <= "9") or ("\u4e00" <= ch <= "\u9fff"):
            cleaned.append(ch)
    return "".join(cleaned)


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default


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
    return vals[min(len(vals) - 1, rank - 1)]


class ProgressLogger:
    def __init__(self, total: int, label: str, every: int = 1):
        self.total = max(1, int(total))
        self.label = label
        self.every = max(1, int(every))
        self.start = time.perf_counter()

    def tick(self, current: int, extra: str = "") -> str:
        current = int(current)
        if current % self.every != 0 and current != self.total:
            return ""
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
        return msg


def latest_subdir(base: Path) -> Optional[Path]:
    if not base.exists():
        return None
    dirs = [p for p in base.iterdir() if p.is_dir()]
    if not dirs:
        return None
    dirs.sort(key=lambda p: p.name)
    return dirs[-1]


def resolve_latest_graph_run(run_dir: Optional[str] = None) -> Path:
    if run_dir:
        path = Path(run_dir)
        if not path.is_absolute():
            path = PROJECT_ROOT / run_dir
        return path
    latest = latest_subdir(EXP_ROOT / "outputs" / "graph_eval")
    if latest is None:
        raise FileNotFoundError("未找到 6.5 graph_eval 输出目录。")
    return latest


def read_question_rows(path: Path = QUESTION_CSV) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            qid = str(row.get("question_id") or "").strip()
            content = str(row.get("content") or "").strip()
            if qid and content:
                rows.append({"question_id": qid, "content": content})
    return rows


def build_question_lookup(question_rows: Sequence[Dict[str, str]]) -> Dict[str, List[str]]:
    lookup: Dict[str, List[str]] = {}
    for row in question_rows:
        key = normalize_match_text(row["content"])
        if key:
            lookup.setdefault(key, []).append(row["question_id"])
    return lookup


def extract_doc_question_id(doc: Dict[str, Any]) -> Tuple[Optional[str], str]:
    metadata = dict(doc.get("metadata") or {})
    direct_qid = str(metadata.get("question_id") or "").strip()
    if direct_qid:
        return direct_qid, "metadata.question_id"
    direct_id = str(metadata.get("id") or "").strip()
    if direct_id.startswith("qa::"):
        return direct_id.split("qa::", 1)[1], "metadata.id_qa"
    return None, "unresolved"


def extract_doc_score(doc: Dict[str, Any]) -> float:
    metadata = dict(doc.get("metadata") or {})
    for key in ("final_score", "rerank_score", "graph_score", "dense_score", "score", "relevance_score"):
        value = metadata.get(key, doc.get(key))
        try:
            return float(value)
        except Exception:
            continue
    return 0.0


def build_top_k_results(docs: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for idx, doc in enumerate(docs, start=1):
        qid, parse_mode = extract_doc_question_id(doc)
        metadata = dict(doc.get("metadata") or {})
        results.append(
            {
                "rank": idx,
                "score": round(extract_doc_score(doc), 6),
                "question_id": qid,
                "question_id_parse_mode": parse_mode,
                "content_preview": shorten(doc.get("page_content") or "", 160),
                "metadata": serialize_metadata(metadata),
            }
        )
    return results


def serialize_metadata(metadata: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in (metadata or {}).items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            out[key] = value
        elif isinstance(value, list):
            out[key] = [
                x if isinstance(x, (str, int, float, bool)) or x is None else str(x)
                for x in value[:20]
            ]
        elif isinstance(value, dict):
            out[key] = {
                str(k): (v if isinstance(v, (str, int, float, bool)) or v is None else str(v))
                for k, v in list(value.items())[:30]
            }
        else:
            out[key] = str(value)
    return out


def compute_hit_metrics(gold_question_id: str, top_k_results: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    gold = str(gold_question_id or "").strip()
    rank: Optional[int] = None
    for item in top_k_results:
        if str(item.get("question_id") or "").strip() == gold:
            rank = safe_int(item.get("rank"), default=0)
            break
    hit1 = 1 if rank == 1 else 0
    hit3 = 1 if rank is not None and rank <= 3 else 0
    hit5 = 1 if rank is not None and rank <= 5 else 0
    rr = round(1.0 / rank, 6) if rank and rank > 0 else 0.0
    return {
        "hit_at_1": hit1,
        "hit_at_3": hit3,
        "hit_at_5": hit5,
        "rr": rr,
        "rank": rank,
    }


def subset_debug_rows(rows: Sequence[Dict[str, Any]], total: int = 20) -> List[Dict[str, Any]]:
    historical = [row for row in rows if str(row.get("subset") or "") == "historical_hard"]
    hard_rewrite = [row for row in rows if str(row.get("subset") or "") == "hard_rewrite"]
    target_hist = min(len(historical), total // 2)
    target_rewrite = min(len(hard_rewrite), total - target_hist)
    selected = historical[:target_hist] + hard_rewrite[:target_rewrite]
    if len(selected) < total:
        used = {str(row.get("sample_id") or "") for row in selected}
        for row in rows:
            sample_id = str(row.get("sample_id") or "")
            if sample_id and sample_id not in used:
                selected.append(row)
                used.add(sample_id)
            if len(selected) >= total:
                break
    return list(selected[:total])


def summarize_graph_trace(trace: Dict[str, Any]) -> Dict[str, Any]:
    graph_meta = dict((trace or {}).get("graph") or {})
    raw_trace = dict(graph_meta.get("trace") or {})
    return {
        "available": bool(graph_meta.get("available", False)),
        "degraded_to_hybrid": bool((trace or {}).get("degraded_to_hybrid", False)),
        "graph_context_chars": len(str(graph_meta.get("context") or "")),
        "matched_entities_count": len(raw_trace.get("matched_entities") or []),
        "expanded_entities_count": len(raw_trace.get("expanded_entities") or []),
        "relation_count": len(raw_trace.get("relations") or []),
        "chunk_count": len(raw_trace.get("chunks") or []),
    }
