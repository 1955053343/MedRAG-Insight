from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from langchain_core.messages import HumanMessage

from chatchat.server.knowledge_base.medical_graph import get_default_ner_extractor
from chatchat.server.knowledge_base.reflection_schema import (
    ALLOWED_SUGGESTED_ACTIONS,
    RetrievalEvaluation,
    dumps_json,
)
from chatchat.server.utils import get_ChatOpenAI
from chatchat.settings import CHATCHAT_ROOT, Settings
from chatchat.utils import build_logger


logger = build_logger()

STRONG_GRAPH_RELATIONS = {
    "INDICATES_DISEASE",
    "RECOMMENDS_EXAM",
    "RECOMMENDS_DRUG",
    "TREATS",
    "BELONGS_TO_DEPARTMENT",
    "HAS_WARNING_SIGN",
    "CONTRAINDICATED_FOR",
    "LOCATED_IN",
    "HAS_SYMPTOM",
    "MAY_CAUSE",
    "AFFECTS_POPULATION",
    "HAS_HISTORY",
}
WEAK_GRAPH_RELATIONS = {"RELATED", "MENTIONS"}
ALL_GRAPH_RELATIONS = STRONG_GRAPH_RELATIONS | WEAK_GRAPH_RELATIONS
GRAPH_CONTEXT_BAD_HINTS = (
    "unavailable",
    "error",
    "failed",
    "empty",
    "不可用",
    "失败",
    "为空",
    "无图谱",
    "未连接",
)
ASPECT_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "症状": ("症状", "表现", "临床表现", "体征"),
    "病因": ("原因", "病因", "诱因"),
    "检查": ("检查", "诊断", "指标", "化验", "检验"),
    "治疗": ("治疗", "怎么治", "用药", "药物", "手术", "康复"),
    "预防护理": ("预防", "注意事项", "护理", "饮食", "生活方式"),
    "并发症": ("并发症", "危害", "后果", "风险"),
}

EVALUATION_SYSTEM_PROMPT = """你是一个 RAG 检索质量评估器。你的任务不是回答用户问题，而是判断当前检索到的证据是否足以支持后续回答。
请根据以下信息评价：
- 原始用户问题
- 当前检索问题
- 检索到的文档片段
- 图谱上下文
- 检索参数
- 已有反思历史
你必须严格输出 JSON，不要输出 Markdown，不要输出解释性文字。
JSON 字段如下：
{
  "overall_score": number,
  "relevance_score": number,
  "coverage_score": number,
  "support_score": number,
  "graph_match_score": number or null,
  "need_rewrite": boolean,
  "need_more_retrieval": boolean,
  "use_graph_context": boolean,
  "reason": string,
  "missing_aspects": string[],
  "suggested_actions": string[]
}

评分标准：
- 0.90-1.00：证据非常充分，可以直接回答。
- 0.75-0.89：证据基本充分，可以回答。
- 0.50-0.74：证据部分相关，但覆盖不足，建议改写或补充检索。
- 0.00-0.49：证据明显不足或偏离问题，必须重新检索。

suggested_actions 只能从以下值中选择：
- query_rewrite
- keyword_expansion
- enable_graph
- increase_top_k
- switch_to_hybrid_graph
- fallback_to_hybrid
- stop_and_answer
"""


def extract_json_from_text(text: str) -> Optional[Dict[str, Any]]:
    raw = str(text or "").strip()
    if not raw:
        return None
    try:
        payload = json.loads(raw)
        return payload if isinstance(payload, dict) else None
    except Exception:
        pass

    match = re.search(r"\{[\s\S]*\}", raw)
    if not match:
        return None
    candidate = match.group(0)
    try:
        payload = json.loads(candidate)
        return payload if isinstance(payload, dict) else None
    except Exception:
        logger.warning("reflection evaluator json parse failed on extracted block")
        return None


def _clip_score(value: Any, default: float = 0.0) -> float:
    try:
        score = float(value)
    except Exception:
        score = default
    if score < 0:
        return 0.0
    if score > 1:
        return 1.0
    return round(score, 4)


def _normalize_actions(actions: Any) -> List[str]:
    result: List[str] = []
    if not isinstance(actions, list):
        return result
    for item in actions:
        action = str(item or "").strip()
        if action in ALLOWED_SUGGESTED_ACTIONS and action not in result:
            result.append(action)
    return result


def _dedupe_strings(values: Iterable[str], limit: Optional[int] = None) -> List[str]:
    result: List[str] = []
    seen = set()
    for value in values:
        item = str(value or "").strip()
        if not item or item in seen:
            continue
        seen.add(item)
        result.append(item)
        if limit and len(result) >= limit:
            break
    return result


def normalize_evaluation_payload(payload: Dict[str, Any]) -> RetrievalEvaluation:
    evaluation = RetrievalEvaluation(
        overall_score=_clip_score(payload.get("overall_score"), 0.6),
        relevance_score=_clip_score(payload.get("relevance_score"), 0.6),
        coverage_score=_clip_score(payload.get("coverage_score"), 0.6),
        support_score=_clip_score(payload.get("support_score"), 0.6),
        graph_match_score=(
            None
            if payload.get("graph_match_score") in (None, "")
            else _clip_score(payload.get("graph_match_score"), 0.5)
        ),
        need_rewrite=bool(payload.get("need_rewrite", False)),
        need_more_retrieval=bool(payload.get("need_more_retrieval", False)),
        use_graph_context=bool(payload.get("use_graph_context", False)),
        reason=str(payload.get("reason") or "").strip(),
        missing_aspects=[str(x).strip() for x in (payload.get("missing_aspects") or []) if str(x).strip()],
        suggested_actions=_normalize_actions(payload.get("suggested_actions")),
    )
    if not evaluation.reason:
        evaluation.reason = "未返回明确评价原因，已使用默认评价。"
    return evaluation


def fallback_evaluation(
    *,
    docs: List[Dict[str, Any]],
    top_doc_scores: Optional[List[float]] = None,
    graph_context: str = "",
) -> RetrievalEvaluation:
    doc_count = len(docs or [])
    scores = top_doc_scores or []
    avg_score = sum(scores[:3]) / max(1, min(3, len(scores))) if scores else 0.0
    relevance = min(1.0, 0.35 + avg_score * 0.7) if doc_count else 0.15
    coverage = min(1.0, 0.2 + min(doc_count, 5) * 0.12) if doc_count else 0.1
    support = min(1.0, 0.25 + min(doc_count, 4) * 0.13) if doc_count else 0.1
    graph_match = 0.65 if graph_context else None
    overall = round((relevance * 0.4) + (coverage * 0.3) + (support * 0.3), 4)
    need_more = overall < 0.75
    suggested_actions: List[str] = []
    if need_more:
        suggested_actions.append("query_rewrite")
        if doc_count < 3:
            suggested_actions.append("increase_top_k")
        if not graph_context:
            suggested_actions.append("enable_graph")
    else:
        suggested_actions.append("stop_and_answer")
    return RetrievalEvaluation(
        overall_score=_clip_score(overall, 0.6),
        relevance_score=_clip_score(relevance, 0.6),
        coverage_score=_clip_score(coverage, 0.6),
        support_score=_clip_score(support, 0.6),
        graph_match_score=graph_match,
        need_rewrite=need_more,
        need_more_retrieval=need_more,
        use_graph_context=bool(graph_context),
        reason=(
            "规则回退评价：当前证据基本足够。"
            if not need_more
            else "规则回退评价：当前证据覆盖不足，建议继续检索或改写问题。"
        ),
        missing_aspects=[],
        suggested_actions=suggested_actions,
    )


def _build_docs_digest(docs: List[Dict[str, Any]], max_docs: int = 6, max_chars: int = 180) -> str:
    lines: List[str] = []
    for index, doc in enumerate(docs[:max_docs], start=1):
        metadata = doc.get("metadata") or {}
        source = str(metadata.get("source") or metadata.get("source_file") or "")
        score = metadata.get("final_score", metadata.get("rerank_score", metadata.get("dense_score", "")))
        excerpt = str(doc.get("page_content") or "").strip().replace("\n", " ")
        if len(excerpt) > max_chars:
            excerpt = excerpt[:max_chars] + "..."
        lines.append(f"[{index}] source={source} score={score} content={excerpt}")
    return "\n".join(lines)


def _collect_docs_text(docs: Sequence[Dict[str, Any]], max_docs: int = 6, max_chars: int = 1600) -> str:
    fragments: List[str] = []
    total = 0
    for doc in docs[:max_docs]:
        text = str(doc.get("page_content") or "").strip()
        if not text:
            continue
        remaining = max_chars - total
        if remaining <= 0:
            break
        clipped = text[:remaining]
        fragments.append(clipped)
        total += len(clipped)
    return "\n".join(fragments)


def extract_doc_scores(
    docs: Sequence[Dict[str, Any]],
    retrieval_trace: Optional[Dict[str, Any]] = None,
) -> List[float]:
    def _to_float(value: Any) -> Optional[float]:
        try:
            if value is None:
                return None
            return float(value)
        except Exception:
            return None

    scores: List[float] = []
    for doc in docs or []:
        metadata = doc.get("metadata") or {}
        for key in ("score", "final_score", "rerank_score", "relevance_score", "dense_score"):
            value = _to_float(metadata.get(key, doc.get(key)))
            if value is not None:
                scores.append(round(value, 4))
                break

    if retrieval_trace:
        trace_scores = retrieval_trace.get("top_doc_scores") or retrieval_trace.get("scores")
        if isinstance(trace_scores, list):
            for value in trace_scores:
                numeric = _to_float(value)
                if numeric is not None:
                    scores.append(round(numeric, 4))

    return scores


def extract_query_aspects(query: str) -> List[str]:
    text = str(query or "").strip().lower()
    aspects: List[str] = []
    for aspect, keywords in ASPECT_KEYWORDS.items():
        if any(keyword.lower() in text for keyword in keywords):
            aspects.append(aspect)
    return aspects


def _find_covered_aspects(query_aspects: Sequence[str], docs_text: str, graph_context: str) -> Tuple[List[str], List[str]]:
    evidence_text = f"{docs_text}\n{graph_context}".lower()
    covered: List[str] = []
    missing: List[str] = []
    for aspect in query_aspects:
        keywords = ASPECT_KEYWORDS.get(aspect, ())
        if any(keyword.lower() in evidence_text for keyword in keywords):
            covered.append(aspect)
        else:
            missing.append(aspect)
    return covered, missing


def _append_actions(evaluation: RetrievalEvaluation, *actions: str) -> None:
    evaluation.suggested_actions = _dedupe_strings([*evaluation.suggested_actions, *actions])


def _append_notes(evaluation: RetrievalEvaluation, *notes: str) -> None:
    evaluation.calibration_notes = _dedupe_strings([*evaluation.calibration_notes, *notes])


def _resolve_reflection_ner_model_path() -> str:
    configured = str(Settings.kb_settings.REFLECTION_NER_MODEL_PATH or "").strip()
    if not configured:
        return ""
    path = Path(configured)
    if not path.is_absolute():
        path = CHATCHAT_ROOT / configured
    return str(path)


_REFLECTION_NER_EXTRACTOR: Dict[str, Any] = {"key": None, "value": None}


def get_reflection_ner_extractor():
    model_path = _resolve_reflection_ner_model_path()
    cache_key = model_path or "__default__"
    if _REFLECTION_NER_EXTRACTOR.get("key") == cache_key:
        return _REFLECTION_NER_EXTRACTOR.get("value")
    try:
        extractor = get_default_ner_extractor(model_path=model_path or None)
    except Exception as exc:
        logger.warning("reflection evaluator failed to load NER extractor: {}", exc)
        extractor = None
    _REFLECTION_NER_EXTRACTOR["key"] = cache_key
    _REFLECTION_NER_EXTRACTOR["value"] = extractor
    return extractor


def _fallback_keyword_entities(text: str, limit: int = 10) -> List[Dict[str, Any]]:
    candidates = re.findall(r"[A-Za-z0-9\u4e00-\u9fff\+\-]{2,24}", str(text or ""))
    seen = set()
    items: List[Dict[str, Any]] = []
    for candidate in candidates:
        token = candidate.strip()
        if len(token) < 2 or token in seen:
            continue
        seen.add(token)
        items.append({"name": token, "canonical_name": token, "entity_type": "Entity"})
        if len(items) >= limit:
            break
    return items


def extract_medical_entities_safe(text: str, max_entities: int = 10) -> List[Dict[str, Any]]:
    content = str(text or "").strip()[:1200]
    if not content:
        return []
    extractor = get_reflection_ner_extractor()
    if extractor is None:
        return _fallback_keyword_entities(content, limit=max_entities)
    try:
        if getattr(extractor, "enabled", False):
            entities = extractor.extract(content, max_entities=max_entities)
            normalized = [
                {
                    "name": getattr(entity, "name", ""),
                    "canonical_name": getattr(entity, "canonical_name", "") or getattr(entity, "name", ""),
                    "entity_type": getattr(entity, "entity_type", "Entity"),
                }
                for entity in entities
                if getattr(entity, "canonical_name", "") or getattr(entity, "name", "")
            ]
            if normalized:
                return normalized
    except Exception as exc:
        logger.warning("reflection evaluator NER extraction failed: {}", exc)
    return _fallback_keyword_entities(content, limit=max_entities)


def _entity_match(left: str, right: str, threshold: float) -> bool:
    if not left or not right:
        return False
    if left == right:
        return True
    if left in right or right in left:
        return True
    return SequenceMatcher(None, left, right).ratio() >= threshold


def calculate_entity_coverage(
    query_entities: Sequence[Dict[str, Any]],
    docs_entities: Sequence[Dict[str, Any]],
    threshold: float,
) -> Dict[str, Any]:
    query_names = _dedupe_strings(
        [str(item.get("canonical_name") or item.get("name") or "").strip() for item in query_entities],
    )
    doc_names = _dedupe_strings(
        [str(item.get("canonical_name") or item.get("name") or "").strip() for item in docs_entities],
    )
    matched: List[str] = []
    missing: List[str] = []
    for query_name in query_names:
        if any(_entity_match(query_name, doc_name, threshold) for doc_name in doc_names):
            matched.append(query_name)
        else:
            missing.append(query_name)
    ratio = len(matched) / len(query_names) if query_names else 1.0
    return {
        "query_entities": query_names,
        "docs_entities": doc_names,
        "matched_entities": matched,
        "missing_entities": missing,
        "entity_coverage_ratio": round(ratio, 4),
    }


def extract_typed_relations_from_graph_context(
    graph_context: Optional[str] = None,
    retrieval_trace: Optional[Dict[str, Any]] = None,
    docs: Optional[Sequence[Dict[str, Any]]] = None,
) -> List[str]:
    relations: List[str] = []
    payloads: List[str] = []
    if graph_context:
        payloads.append(str(graph_context))
    if retrieval_trace:
        payloads.append(dumps_json(retrieval_trace))
    if docs:
        for doc in docs[:6]:
            metadata = doc.get("metadata") or {}
            for key in ("graph_relations", "relation_types", "predicate", "predicates"):
                value = metadata.get(key)
                if value:
                    payloads.append(dumps_json(value))
    for payload in payloads:
        for match in re.findall(r"\b[A-Z_]{4,}\b", payload):
            if match in ALL_GRAPH_RELATIONS:
                relations.append(match)
    return _dedupe_strings(relations)


def calculate_graph_relation_quality(relations: Sequence[str]) -> Dict[str, Any]:
    relation_list = _dedupe_strings(relations)
    strong = [item for item in relation_list if item in STRONG_GRAPH_RELATIONS]
    weak = [item for item in relation_list if item in WEAK_GRAPH_RELATIONS]
    if strong:
        score = min(1.0, 0.55 + 0.12 * len(strong))
    elif weak:
        score = min(0.35, 0.12 + 0.08 * len(weak))
    else:
        score = 0.0
    return {
        "graph_relations": relation_list,
        "strong_graph_relations": strong,
        "weak_graph_relations": weak,
        "graph_relation_score": round(score, 4),
    }


def is_graph_context_useful(graph_context: Optional[str] = None) -> bool:
    content = str(graph_context or "").strip()
    if len(content) <= 20:
        return False
    lowered = content.lower()
    return not any(hint in lowered for hint in GRAPH_CONTEXT_BAD_HINTS)


def _clamp_all_scores(evaluation: RetrievalEvaluation) -> RetrievalEvaluation:
    evaluation.overall_score = _clip_score(evaluation.overall_score, 0.0)
    evaluation.relevance_score = _clip_score(evaluation.relevance_score, 0.0)
    evaluation.coverage_score = _clip_score(evaluation.coverage_score, 0.0)
    evaluation.support_score = _clip_score(evaluation.support_score, 0.0)
    if evaluation.graph_match_score is not None:
        evaluation.graph_match_score = _clip_score(evaluation.graph_match_score, 0.0)
    return evaluation


def _sync_post_calibration_flags(
    evaluation: RetrievalEvaluation,
    *,
    score_threshold: float,
    enable_graph: bool,
    graph_context_useful: bool,
) -> RetrievalEvaluation:
    if enable_graph and not graph_context_useful:
        evaluation.use_graph_context = False
        _append_actions(evaluation, "fallback_to_hybrid")
    if evaluation.overall_score < score_threshold:
        evaluation.need_more_retrieval = True
        evaluation.need_rewrite = True
        if "query_rewrite" not in evaluation.suggested_actions and "increase_top_k" not in evaluation.suggested_actions:
            _append_actions(evaluation, "query_rewrite")
    else:
        evaluation.need_more_retrieval = False
        evaluation.need_rewrite = False
        _append_actions(evaluation, "stop_and_answer")
    evaluation.suggested_actions = _normalize_actions(evaluation.suggested_actions)
    evaluation.missing_aspects = _dedupe_strings(evaluation.missing_aspects)
    evaluation.matched_entities = _dedupe_strings(evaluation.matched_entities, limit=5)
    evaluation.missing_entities = _dedupe_strings(evaluation.missing_entities, limit=5)
    evaluation.graph_relations = _dedupe_strings(evaluation.graph_relations, limit=5)
    evaluation.strong_graph_relations = _dedupe_strings(evaluation.strong_graph_relations, limit=5)
    return _clamp_all_scores(evaluation)


def calibrate_evaluation_score(
    evaluation: RetrievalEvaluation,
    docs: Sequence[Dict[str, Any]],
    retrieval_trace: Optional[Dict[str, Any]] = None,
    graph_context: Optional[str] = None,
    original_query: str = "",
    current_query: str = "",
    retrieval_mode: str = "",
    enable_graph: bool = False,
    score_threshold: float = 0.75,
) -> RetrievalEvaluation:
    evaluation.calibrated = True
    doc_count = len(docs or [])
    top_scores = extract_doc_scores(docs, retrieval_trace)
    graph_context_useful = is_graph_context_useful(graph_context)

    if doc_count == 0:
        evaluation.overall_score = min(evaluation.overall_score, 0.20)
        evaluation.relevance_score = min(evaluation.relevance_score, 0.20)
        evaluation.coverage_score = min(evaluation.coverage_score, 0.20)
        evaluation.support_score = min(evaluation.support_score, 0.20)
        evaluation.need_rewrite = True
        evaluation.need_more_retrieval = True
        _append_actions(evaluation, "query_rewrite", "increase_top_k")
        _append_notes(evaluation, "检索文档为空，整体评分强制降至低分区间。")
    elif doc_count == 1:
        evaluation.overall_score = min(evaluation.overall_score, 0.60)
        evaluation.coverage_score = min(evaluation.coverage_score, 0.60)
        evaluation.support_score = min(evaluation.support_score, 0.60)
        _append_notes(evaluation, "仅命中 1 条文档，覆盖度和支持度按单证据情形保守处理。")
    elif doc_count < 3 and evaluation.overall_score > 0.75:
        evaluation.overall_score = min(evaluation.overall_score, 0.70)
        _append_notes(evaluation, "命中文档少于 3 条，综合评分收紧到 0.70 附近。")

    if top_scores:
        top_score = max(top_scores)
        avg_top3_score = sum(top_scores[:3]) / min(3, len(top_scores))
        if top_score < 0.40:
            evaluation.overall_score = min(evaluation.overall_score, 0.50)
            evaluation.relevance_score = min(evaluation.relevance_score, 0.55)
            _append_notes(evaluation, "最高文档分数偏低，相关性评分下调。")
        if avg_top3_score < 0.50:
            evaluation.overall_score = min(evaluation.overall_score, 0.65)
            evaluation.support_score = min(evaluation.support_score, 0.65)
            _append_notes(evaluation, "前 3 条文档平均分偏低，支持度评分下调。")

    query_aspects = _dedupe_strings(
        [*extract_query_aspects(original_query), *extract_query_aspects(current_query)],
    )
    docs_text = _collect_docs_text(docs)
    _, missing_aspects = _find_covered_aspects(query_aspects, docs_text, graph_context or "")
    if query_aspects and missing_aspects:
        evaluation.missing_aspects = _dedupe_strings([*evaluation.missing_aspects, *missing_aspects])
        missing_ratio = len(missing_aspects) / max(1, len(query_aspects))
        if missing_ratio >= 0.5:
            evaluation.coverage_score = min(evaluation.coverage_score, 0.58)
            evaluation.overall_score = min(evaluation.overall_score, 0.72)
        else:
            evaluation.coverage_score = min(evaluation.coverage_score, 0.68)
        _append_actions(evaluation, "query_rewrite", "keyword_expansion", "increase_top_k")
        _append_notes(
            evaluation,
            f"问题关键方面未完全覆盖：{'、'.join(missing_aspects[:4])}。",
        )

    return _sync_post_calibration_flags(
        evaluation,
        score_threshold=score_threshold,
        enable_graph=enable_graph,
        graph_context_useful=graph_context_useful,
    )


def calibrate_by_medical_entities(
    evaluation: RetrievalEvaluation,
    *,
    original_query: str,
    current_query: str,
    docs: Sequence[Dict[str, Any]],
    threshold: float,
    score_threshold: float,
    enable_graph: bool,
    graph_context: str,
) -> RetrievalEvaluation:
    query_entities = extract_medical_entities_safe(f"{original_query} {current_query}", max_entities=8)
    docs_entities = extract_medical_entities_safe(_collect_docs_text(docs, max_chars=1400), max_entities=14)
    coverage = calculate_entity_coverage(query_entities, docs_entities, threshold)
    matched_entities = coverage["matched_entities"]
    missing_entities = coverage["missing_entities"]
    ratio = float(coverage["entity_coverage_ratio"])

    evaluation.matched_entities = _dedupe_strings([*evaluation.matched_entities, *matched_entities], limit=5)
    evaluation.missing_entities = _dedupe_strings([*evaluation.missing_entities, *missing_entities], limit=5)

    if coverage["query_entities"] and ratio < threshold:
        if not matched_entities:
            evaluation.relevance_score = min(evaluation.relevance_score, 0.60)
            evaluation.coverage_score = min(evaluation.coverage_score, 0.60)
            evaluation.overall_score = min(evaluation.overall_score, 0.70)
        else:
            evaluation.coverage_score = min(evaluation.coverage_score, 0.68)
            evaluation.overall_score = min(evaluation.overall_score, 0.74)
        evaluation.missing_aspects = _dedupe_strings([*evaluation.missing_aspects, "医学实体覆盖不足"])
        _append_actions(evaluation, "query_rewrite", "keyword_expansion")
        _append_notes(
            evaluation,
            f"医学实体覆盖率偏低：{ratio:.2f}，缺失实体 {', '.join(missing_entities[:3]) or '无'}。",
        )

    logger.info(
        "retrieval evaluation entity coverage query_entities={} matched_entities={} missing_entities={} ratio={:.4f}",
        len(coverage["query_entities"]),
        len(matched_entities),
        len(missing_entities),
        ratio,
    )

    return _sync_post_calibration_flags(
        evaluation,
        score_threshold=score_threshold,
        enable_graph=enable_graph,
        graph_context_useful=is_graph_context_useful(graph_context),
    )


def calibrate_by_graph_relations(
    evaluation: RetrievalEvaluation,
    *,
    graph_context: str,
    retrieval_trace: Optional[Dict[str, Any]],
    docs: Sequence[Dict[str, Any]],
    original_query: str,
    current_query: str,
    enable_graph: bool,
    score_threshold: float,
) -> RetrievalEvaluation:
    graph_context_useful = is_graph_context_useful(graph_context)
    relations = extract_typed_relations_from_graph_context(
        graph_context=graph_context,
        retrieval_trace=retrieval_trace,
        docs=docs,
    )
    quality = calculate_graph_relation_quality(relations)
    graph_relations = quality["graph_relations"]
    strong_relations = quality["strong_graph_relations"]
    graph_score = float(quality["graph_relation_score"])

    evaluation.graph_relations = _dedupe_strings([*evaluation.graph_relations, *graph_relations], limit=5)
    evaluation.strong_graph_relations = _dedupe_strings([*evaluation.strong_graph_relations, *strong_relations], limit=5)

    if enable_graph and not graph_context_useful:
        evaluation.graph_match_score = 0.0
        evaluation.use_graph_context = False
        evaluation.overall_score = min(evaluation.overall_score, 0.65)
        _append_actions(evaluation, "fallback_to_hybrid")
        _append_notes(evaluation, "图谱检索已启用，但图谱上下文为空或不可用。")
    else:
        if not graph_relations:
            evaluation.graph_match_score = min(evaluation.graph_match_score or 0.20, 0.20)
            evaluation.use_graph_context = False
        elif strong_relations:
            evaluation.graph_match_score = max(evaluation.graph_match_score or 0.0, graph_score)
            evaluation.use_graph_context = bool(graph_context_useful)
        else:
            evaluation.graph_match_score = min(evaluation.graph_match_score or 0.35, 0.35)
            if not strong_relations:
                evaluation.use_graph_context = False

    query_text = f"{original_query} {current_query}"
    aspect_relation_map = {
        "检查": "RECOMMENDS_EXAM",
        "治疗": "TREATS",
        "药物": "RECOMMENDS_DRUG",
        "症状": "HAS_SYMPTOM",
        "病因": "INDICATES_DISEASE",
        "预防护理": "CONTRAINDICATED_FOR",
    }
    aspects = _dedupe_strings([*extract_query_aspects(original_query), *extract_query_aspects(current_query)])
    matched_aspect_relations = [
        relation
        for aspect, relation in aspect_relation_map.items()
        if aspect in aspects and relation in strong_relations
    ]
    if matched_aspect_relations:
        _append_notes(
            evaluation,
            f"图谱 typed relation 命中关键问题方面：{'、'.join(matched_aspect_relations[:3])}。",
        )
    elif enable_graph and graph_context_useful and graph_relations and not strong_relations:
        _append_notes(evaluation, "图谱仅提供 RELATED / MENTIONS，图谱证据强度较弱。")

    logger.info(
        "retrieval evaluation graph relations total={} strong={} graph_score={:.4f}",
        len(graph_relations),
        len(strong_relations),
        evaluation.graph_match_score or 0.0,
    )

    return _sync_post_calibration_flags(
        evaluation,
        score_threshold=score_threshold,
        enable_graph=enable_graph,
        graph_context_useful=graph_context_useful,
    )


async def evaluate_retrieval(
    *,
    original_query: str,
    current_query: str,
    docs: List[Dict[str, Any]],
    retrieval_trace: Optional[Dict[str, Any]],
    graph_context: str,
    retrieval_mode: str,
    enable_graph: bool,
    top_k: int,
    previous_trace: Optional[List[Dict[str, Any]]] = None,
    model_name: str,
    temperature: float = 0.0,
    enable_retrieval_evaluation: bool = True,
    top_doc_scores: Optional[List[float]] = None,
    reflection_score_threshold: Optional[float] = None,
) -> RetrievalEvaluation:
    if not enable_retrieval_evaluation:
        return fallback_evaluation(docs=docs, top_doc_scores=top_doc_scores, graph_context=graph_context)

    docs_digest = _build_docs_digest(docs)
    graph_digest = (graph_context or "")[:1200]
    history_digest = dumps_json(previous_trace[-2:] if previous_trace else [])
    retrieval_trace_digest = dumps_json(retrieval_trace or {})[:1500]
    human_prompt = f"""原始用户问题：
{original_query}

当前检索问题：
{current_query}

检索模式：{retrieval_mode}
是否启用图谱：{enable_graph}
top_k：{top_k}

检索到的文档片段：
{docs_digest or "无"}

图谱上下文：
{graph_digest or "无"}

检索过程摘要：
{retrieval_trace_digest or "无"}

已有反思历史：
{history_digest or "无"}
"""
    try:
        llm = get_ChatOpenAI(
            model_name=model_name,
            temperature=temperature,
            streaming=False,
            callbacks=[],
        )
        if llm is None:
            raise ValueError("failed to initialize evaluator llm")
        prompt_text = f"{EVALUATION_SYSTEM_PROMPT}\n\n{human_prompt}"
        response = await llm.ainvoke([HumanMessage(content=prompt_text)])
        payload = extract_json_from_text(getattr(response, "content", response))
        if not payload:
            raise ValueError("evaluator returned non-json payload")
        evaluation = normalize_evaluation_payload(payload)
    except Exception as e:
        logger.warning("retrieval evaluator fallback triggered: {}", e)
        evaluation = fallback_evaluation(docs=docs, top_doc_scores=top_doc_scores, graph_context=graph_context)

    raw_score = evaluation.overall_score
    score_threshold = float(reflection_score_threshold or Settings.kb_settings.REFLECTION_SCORE_THRESHOLD or 0.75)

    if Settings.kb_settings.ENABLE_REFLECTION_SCORE_CALIBRATION:
        evaluation = calibrate_evaluation_score(
            evaluation,
            docs=docs,
            retrieval_trace=retrieval_trace,
            graph_context=graph_context,
            original_query=original_query,
            current_query=current_query,
            retrieval_mode=retrieval_mode,
            enable_graph=enable_graph,
            score_threshold=score_threshold,
        )

    if Settings.kb_settings.ENABLE_REFLECTION_MEDICAL_ENTITY_CALIBRATION:
        evaluation = calibrate_by_medical_entities(
            evaluation,
            original_query=original_query,
            current_query=current_query,
            docs=docs,
            threshold=float(Settings.kb_settings.REFLECTION_MEDICAL_ENTITY_MATCH_THRESHOLD or 0.70),
            score_threshold=score_threshold,
            enable_graph=enable_graph,
            graph_context=graph_context,
        )

    if Settings.kb_settings.ENABLE_REFLECTION_GRAPH_RELATION_CALIBRATION:
        evaluation = calibrate_by_graph_relations(
            evaluation,
            graph_context=graph_context,
            retrieval_trace=retrieval_trace,
            docs=docs,
            original_query=original_query,
            current_query=current_query,
            enable_graph=enable_graph,
            score_threshold=score_threshold,
        )

    logger.info(
        "retrieval evaluation calibrated raw_score={:.4f} calibrated_score={:.4f} doc_count={} actions={}",
        raw_score,
        evaluation.overall_score,
        len(docs),
        evaluation.suggested_actions,
    )
    return evaluation
