from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from typing import Any, Dict, List, Literal, Optional

from chatchat.server.pydantic_v2 import BaseModel, Field


AllowedRetrievalMode = Literal["dense", "hybrid", "hybrid_graph"]
AllowedGraphContextMode = Literal["off", "on", "auto"]

ALLOWED_SUGGESTED_ACTIONS = {
    "query_rewrite",
    "keyword_expansion",
    "enable_graph",
    "increase_top_k",
    "switch_to_hybrid_graph",
    "fallback_to_hybrid",
    "stop_and_answer",
}

ALLOWED_STATUS_STAGES = {
    "started",
    "retrieving",
    "evaluating",
    "rewriting",
    "reretrieving",
    "accepted",
    "fallback",
    "generating",
    "error",
}


def to_jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_jsonable(item) for item in value]
    return value


def dumps_json(value: Any) -> str:
    return json.dumps(to_jsonable(value), ensure_ascii=False)


class RetrievalEvaluation(BaseModel):
    overall_score: float = 0.0
    relevance_score: float = 0.0
    coverage_score: float = 0.0
    support_score: float = 0.0
    graph_match_score: Optional[float] = None
    need_rewrite: bool = False
    need_more_retrieval: bool = False
    use_graph_context: bool = False
    reason: str = ""
    missing_aspects: List[str] = Field(default_factory=list)
    suggested_actions: List[str] = Field(default_factory=list)
    calibrated: bool = False
    calibration_notes: List[str] = Field(default_factory=list)
    matched_entities: List[str] = Field(default_factory=list)
    missing_entities: List[str] = Field(default_factory=list)
    graph_relations: List[str] = Field(default_factory=list)
    strong_graph_relations: List[str] = Field(default_factory=list)


class QueryRewriteResult(BaseModel):
    rewritten_query: str = ""
    expanded_keywords: List[str] = Field(default_factory=list)
    suggested_retrieval_mode: AllowedRetrievalMode = "hybrid"
    enable_graph: bool = False
    increase_top_k: bool = False
    reason: str = ""


class ReflectionRoundTrace(BaseModel):
    round_index: int
    original_query: str
    current_query: str
    retrieval_mode: AllowedRetrievalMode = "hybrid"
    enable_graph: bool = False
    top_k: int = 0
    score_threshold: float = 0.0
    doc_count: int = 0
    top_doc_scores: List[float] = Field(default_factory=list)
    evaluation: Dict[str, Any] = Field(default_factory=dict)
    rewrite: Optional[Dict[str, Any]] = None
    selected_as_final: bool = False
    error: Optional[str] = None
    graph_context_available: bool = False
    graph_context_used: bool = False
    query: str = ""
    reason: str = ""
    suggested_actions: List[str] = Field(default_factory=list)
    rewritten_query: Optional[str] = None
    overall_score: float = 0.0
    calibrated: bool = False
    calibration_notes: List[str] = Field(default_factory=list)
    matched_entities: List[str] = Field(default_factory=list)
    missing_entities: List[str] = Field(default_factory=list)
    graph_relations: List[str] = Field(default_factory=list)
    strong_graph_relations: List[str] = Field(default_factory=list)


class ReflectionStatus(BaseModel):
    stage: str = "started"
    round_index: Optional[int] = None
    message: str = ""
    query: Optional[str] = None
    retrieval_mode: Optional[str] = None
    enable_graph: Optional[bool] = None
    score: Optional[float] = None


class ReflectionTracePayload(BaseModel):
    best_round_index: Optional[int] = None
    best_score: float = 0.0
    total_rounds: int = 0
    use_graph_context: bool = False
    rounds: List[ReflectionRoundTrace] = Field(default_factory=list)


class ReflectionResultBundle(BaseModel):
    final_query: str = ""
    final_context: Optional[str] = None
    graph_context: Optional[str] = None
    reflection_trace: List[ReflectionRoundTrace] = Field(default_factory=list)
    best_round_index: int = 1
    best_score: float = 0.0
    total_rounds: int = 1
    use_graph_context: bool = False
    final_docs: List[Any] = Field(default_factory=list, exclude=True)
    final_retrieval_trace: Dict[str, Any] = Field(default_factory=dict, exclude=True)
    final_graph_trace: Dict[str, Any] = Field(default_factory=dict, exclude=True)
    final_knowledge_matches: List[Dict[str, Any]] = Field(default_factory=list, exclude=True)

    def to_frontend_payload(self) -> Dict[str, Any]:
        return ReflectionTracePayload(
            best_round_index=self.best_round_index,
            best_score=self.best_score,
            total_rounds=self.total_rounds,
            use_graph_context=self.use_graph_context,
            rounds=self.reflection_trace,
        ).model_dump()
