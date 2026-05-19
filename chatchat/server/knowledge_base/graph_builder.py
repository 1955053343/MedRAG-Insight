from __future__ import annotations

import re
from collections import Counter, defaultdict, deque
from dataclasses import asdict, dataclass, field
from itertools import combinations
from typing import Dict, Iterable, List, Literal, Optional, Tuple

from chatchat.server.knowledge_base.kb_service.base import KBServiceFactory
from chatchat.server.knowledge_base.kb_service.faiss_kb_service import FaissKBService
from chatchat.server.knowledge_base.medical_graph import (
    DEFAULT_CBLUE_ROOT,
    DEFAULT_MEDICAL_BACKBONE_DIR,
    DEFAULT_MEDICAL_NER_MODEL_DIR,
    DEFAULT_MEDICAL_RELATION_MODEL_DIR,
    entity_mentions_payload,
    get_default_ner_extractor,
    get_default_relation_extractor,
    load_qa_dataset,
    normalize_entity_name,
    resolve_default_answer_csv,
    resolve_default_cmeie_schema,
    resolve_default_question_csv,
    split_text_for_graph,
)


DEFAULT_TEMPLATE_TERMS = [
    "患者提问",
    "医生解答",
    "医生回答",
    "问题描述",
    "病情描述",
    "解答1",
    "解答2",
    "解答3",
    "指导意见",
    "建议",
    "您好",
    "你好",
    "text",
]

DEFAULT_STOPWORDS = [
    "患者",
    "提问",
    "医生",
    "解答",
    "回答",
    "描述",
    "建议",
    "您好",
    "你好",
    "意见",
    "指导",
    "情况",
    "问题",
    "可能",
    "一般",
    "这种",
    "可以",
    "需要",
    "text",
]

SENTENCE_SPLIT_RE = re.compile(r"[。！？!?]|[\r\n]+")
SPACE_RE = re.compile(r"\s+")


@dataclass
class GraphBuildConfig:
    graph_mode: Literal["auto", "generic", "medical_qa"] = "auto"
    relation_extractor_mode: Literal["rule", "hybrid", "cblue"] = "rule"
    split_mode: Literal["sentence", "window"] = "window"
    graph_chunk_size: int = 120
    graph_chunk_overlap: int = 30
    min_unit_chars: int = 30
    top_entities_per_chunk: int = 4
    min_cooccur: int = 3
    relation_window: int = 1
    enable_global_entity_pruning: bool = True
    max_entity_unit_coverage_ratio: float = 0.08
    max_entity_unit_coverage_count: Optional[int] = None
    template_terms: List[str] = field(default_factory=lambda: list(DEFAULT_TEMPLATE_TERMS))
    stopwords: List[str] = field(default_factory=lambda: list(DEFAULT_STOPWORDS))
    clear_existing: bool = True
    max_source_chunks: Optional[int] = None
    question_csv_path: Optional[str] = None
    answer_csv_path: Optional[str] = None
    ner_model_path: str = str(DEFAULT_MEDICAL_NER_MODEL_DIR)
    backbone_model_path: str = str(DEFAULT_MEDICAL_BACKBONE_DIR)
    relation_model_path: Optional[str] = str(DEFAULT_MEDICAL_RELATION_MODEL_DIR)
    relation_schema_path: Optional[str] = None
    cblue_root_path: Optional[str] = str(DEFAULT_CBLUE_ROOT)
    relation_confidence_threshold: float = 0.55
    answer_sentence_max_chars: int = 120
    max_answers_per_question: Optional[int] = None


@dataclass
class Neo4jConfig:
    uri: str
    user: str
    password: str
    database: str = "neo4j"


def recommended_graph_config_for_medical_qa() -> Dict:
    cfg = GraphBuildConfig(
        graph_mode="medical_qa",
        relation_extractor_mode="rule",
        split_mode="sentence",
        graph_chunk_size=120,
        graph_chunk_overlap=20,
        min_unit_chars=10,
        top_entities_per_chunk=6,
        min_cooccur=2,
        relation_window=0,
        enable_global_entity_pruning=False,
        max_entity_unit_coverage_ratio=0.2,
        question_csv_path=str(resolve_default_question_csv() or ""),
        answer_csv_path=str(resolve_default_answer_csv() or ""),
        ner_model_path=str(DEFAULT_MEDICAL_NER_MODEL_DIR),
        backbone_model_path=str(DEFAULT_MEDICAL_BACKBONE_DIR),
        relation_model_path=str(DEFAULT_MEDICAL_RELATION_MODEL_DIR),
        relation_schema_path=str(resolve_default_cmeie_schema() or ""),
        cblue_root_path=str(DEFAULT_CBLUE_ROOT),
        relation_confidence_threshold=0.55,
        answer_sentence_max_chars=100,
    )
    return asdict(cfg)


def _normalize_text(text: str) -> str:
    return SPACE_RE.sub(" ", str(text or "").replace("\u3000", " ")).strip()


def _sanitize_text(text: str, template_terms: List[str]) -> str:
    cleaned = text or ""
    for term in template_terms:
        if not term:
            continue
        cleaned = cleaned.replace(f"{term}：", " ")
        cleaned = cleaned.replace(f"{term}:", " ")
        cleaned = cleaned.replace(term, " ")
    return _normalize_text(cleaned)


def _split_sentence_units(text: str, chunk_size: int) -> List[str]:
    sentences = [_normalize_text(x) for x in SENTENCE_SPLIT_RE.split(text) if _normalize_text(x)]
    units: List[str] = []
    for sentence in sentences:
        if len(sentence) <= chunk_size:
            units.append(sentence)
            continue
        start = 0
        while start < len(sentence):
            units.append(sentence[start : start + chunk_size].strip())
            start += chunk_size
    return [x for x in units if x]


def _split_sentences(text: str) -> List[str]:
    return [_normalize_text(x) for x in SENTENCE_SPLIT_RE.split(text or "") if _normalize_text(x)]


def _split_window_units(text: str, chunk_size: int, chunk_overlap: int) -> List[str]:
    sentence_units = _split_sentence_units(text, chunk_size)
    if not sentence_units:
        return []
    units: List[str] = []
    buffer = ""
    overlap = max(0, min(chunk_overlap, max(0, chunk_size - 1)))
    for sentence in sentence_units:
        if not buffer:
            buffer = sentence
            continue
        candidate = f"{buffer}。{sentence}"
        if len(candidate) <= chunk_size:
            buffer = candidate
            continue
        units.append(buffer.strip("。"))
        tail = buffer[-overlap:] if overlap > 0 else ""
        if tail:
            buffer = f"{tail}。{sentence}"
            if len(buffer) > chunk_size:
                buffer = sentence
        else:
            buffer = sentence
    if buffer:
        units.append(buffer.strip("。"))
    return [x for x in units if x]


def _split_graph_units(text: str, config: GraphBuildConfig) -> List[str]:
    clean_text = _sanitize_text(text, config.template_terms)
    if not clean_text:
        return []
    if config.split_mode == "sentence":
        units = _split_sentence_units(clean_text, config.graph_chunk_size)
    else:
        units = _split_window_units(clean_text, config.graph_chunk_size, config.graph_chunk_overlap)
    return [x for x in units if len(x) >= config.min_unit_chars]


def _normalize_entity(token: str, stopwords: List[str]) -> Optional[str]:
    token = (token or "").strip().lower()
    if len(token) < 2 or token.isdigit() or token in stopwords or token.startswith("http"):
        return None
    return token


def _extract_entities(text: str, top_k: int, stopwords: List[str]) -> List[str]:
    import jieba.analyse

    tags = jieba.analyse.extract_tags(text or "", topK=max(top_k * 2, 8), withWeight=False)
    result = []
    seen = set()
    for tag in tags:
        norm = _normalize_entity(tag, stopwords)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        result.append(norm)
        if len(result) >= top_k:
            break
    return result


def _dedup_keep_order(items: List[str]) -> List[str]:
    seen = set()
    result = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def _iter_kb_source_chunks(kb_name: str) -> Iterable[Tuple[str, str, str]]:
    kb = KBServiceFactory.get_service_by_name(kb_name)
    if kb is None:
        raise ValueError(f"knowledge base '{kb_name}' not found in database")

    if isinstance(kb, FaissKBService):
        with kb.load_vector_store().acquire() as vs:
            for doc_id, doc in vs.docstore._dict.items():
                metadata = doc.metadata or {}
                source = str(metadata.get("source", ""))
                yield str(doc_id), str(doc.page_content or ""), source
        return

    for d in kb.list_docs():
        metadata = d.metadata or {}
        source = str(metadata.get("source", ""))
        yield str(d.id), str(d.page_content or ""), source


def _batch_iter(rows: List[Dict], batch_size: int) -> Iterable[List[Dict]]:
    for i in range(0, len(rows), batch_size):
        yield rows[i : i + batch_size]


def _create_indexes(session):
    statements = [
        (
            "CREATE CONSTRAINT chunk_unique IF NOT EXISTS "
            "FOR (c:Chunk) REQUIRE (c.chunk_id, c.kb_name) IS UNIQUE"
        ),
        (
            "CREATE CONSTRAINT entity_unique IF NOT EXISTS "
            "FOR (e:Entity) REQUIRE (e.name, e.kb_name) IS UNIQUE"
        ),
        (
            "CREATE CONSTRAINT question_unique IF NOT EXISTS "
            "FOR (q:Question) REQUIRE (q.question_id, q.kb_name) IS UNIQUE"
        ),
        (
            "CREATE CONSTRAINT answer_unique IF NOT EXISTS "
            "FOR (a:Answer) REQUIRE (a.answer_id, a.kb_name) IS UNIQUE"
        ),
        "CREATE INDEX entity_name_idx IF NOT EXISTS FOR (e:Entity) ON (e.name)",
        "CREATE INDEX entity_type_idx IF NOT EXISTS FOR (e:Entity) ON (e.entity_type)",
        "CREATE INDEX chunk_id_idx IF NOT EXISTS FOR (c:Chunk) ON (c.chunk_id)",
        "CREATE INDEX chunk_kind_idx IF NOT EXISTS FOR (c:Chunk) ON (c.chunk_kind)",
    ]
    for statement in statements:
        try:
            session.run(statement)
        except Exception:
            pass


def _is_neo4j_memory_error(error: Exception) -> bool:
    message = str(error or "")
    markers = [
        "MemoryPoolOutOfMemoryError",
        "dbms.memory.transaction.total.max",
        "memory pool out of memory",
        "threshold reached",
    ]
    return any(marker.lower() in message.lower() for marker in markers)


def _clear_nodes_by_label(session, label: str, kb_name: str, clear_batch_size: int) -> int:
    deleted_total = 0
    batch = clear_batch_size
    while True:
        try:
            result = session.run(
                f"""
                MATCH (n:{label} {{kb_name: $kb_name}})
                WITH n LIMIT $limit
                DETACH DELETE n
                RETURN count(*) AS deleted
                """,
                kb_name=kb_name,
                limit=batch,
            ).single()
        except Exception as error:
            if _is_neo4j_memory_error(error) and batch > 1:
                batch = max(1, batch // 2)
                continue
            raise
        deleted = int((result or {}).get("deleted", 0))
        if deleted <= 0:
            break
        deleted_total += deleted
    return deleted_total


def _clear_kb_graph(session, kb_name: str, clear_batch_size: int = 1000) -> Dict[str, int]:
    clear_batch_size = max(1, int(clear_batch_size))
    deleted_questions = _clear_nodes_by_label(session, "Question", kb_name, clear_batch_size)
    deleted_answers = _clear_nodes_by_label(session, "Answer", kb_name, clear_batch_size)
    deleted_chunks = _clear_nodes_by_label(session, "Chunk", kb_name, clear_batch_size)
    deleted_entities = _clear_nodes_by_label(session, "Entity", kb_name, clear_batch_size)
    return {
        "deleted_questions": deleted_questions,
        "deleted_answers": deleted_answers,
        "deleted_chunks": deleted_chunks,
        "deleted_entities": deleted_entities,
        "chunk_clear_batch_final": int(clear_batch_size),
        "entity_clear_batch_final": int(clear_batch_size),
    }


def _write_chunk_rows(session, rows: List[Dict]):
    query = """
    UNWIND $rows AS row
    MERGE (c:Chunk {chunk_id: row.chunk_id, kb_name: row.kb_name})
    SET c.content = row.content,
        c.source = row.source,
        c.parent_chunk_id = row.parent_chunk_id,
        c.graph_unit_index = row.graph_unit_index,
        c.chunk_kind = coalesce(row.chunk_kind, 'generic'),
        c.question_id = row.question_id,
        c.answer_id = row.answer_id,
        c.sentence_index = row.sentence_index,
        c.updated_at = datetime()
    WITH row, c
    UNWIND coalesce(row.entity_mentions, []) AS mention
    MERGE (e:Entity {name: mention.name, kb_name: row.kb_name})
    SET e.canonical_name = coalesce(mention.canonical_name, mention.name),
        e.entity_type = coalesce(e.entity_type, mention.entity_type, 'Entity'),
        e.updated_at = datetime()
    MERGE (e)-[m:MENTIONS]->(c)
    SET m.role = coalesce(mention.role, row.chunk_kind, 'chunk'),
        m.confidence = coalesce(mention.confidence, 0.5),
        m.updated_at = datetime()
    """
    session.run(query, rows=rows)


def _write_question_rows(session, rows: List[Dict]):
    if not rows:
        return
    query = """
    UNWIND $rows AS row
    MERGE (q:Question {question_id: row.question_id, kb_name: row.kb_name})
    SET q.text = row.text,
        q.source = row.source,
        q.updated_at = datetime()
    WITH q, row
    MATCH (c:Chunk {chunk_id: row.chunk_id, kb_name: row.kb_name})
    MERGE (q)-[:HAS_QUESTION_CHUNK]->(c)
    """
    session.run(query, rows=rows)


def _write_answer_rows(session, rows: List[Dict]):
    if not rows:
        return
    query = """
    UNWIND $rows AS row
    MERGE (a:Answer {answer_id: row.answer_id, kb_name: row.kb_name})
    SET a.question_id = row.question_id,
        a.text = row.text,
        a.source = row.source,
        a.updated_at = datetime()
    WITH a, row
    MATCH (q:Question {question_id: row.question_id, kb_name: row.kb_name})
    MERGE (q)-[:HAS_ANSWER]->(a)
    """
    session.run(query, rows=rows)


def _write_sentence_link_rows(session, rows: List[Dict]):
    if not rows:
        return
    query = """
    UNWIND $rows AS row
    MATCH (a:Answer {answer_id: row.answer_id, kb_name: row.kb_name})
    MATCH (c:Chunk {chunk_id: row.chunk_id, kb_name: row.kb_name})
    MERGE (a)-[:HAS_SENTENCE]->(c)
    """
    session.run(query, rows=rows)


def _write_relation_rows(session, rows: List[Dict]):
    if not rows:
        return
    rows_by_predicate: Dict[str, List[Dict]] = defaultdict(list)
    for row in rows:
        predicate = str(row.get("predicate", "")).strip().upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", predicate):
            continue
        rows_by_predicate[predicate].append(row)

    for predicate, predicate_rows in rows_by_predicate.items():
        query = f"""
        UNWIND $rows AS row
        MERGE (e1:Entity {{name: row.subject, kb_name: row.kb_name}})
        MERGE (e2:Entity {{name: row.object, kb_name: row.kb_name}})
        MERGE (e1)-[r:{predicate}]->(e2)
        SET r.weight = row.weight,
            r.confidence = row.confidence,
            r.evidence_chunk_id = row.evidence_chunk_id,
            r.evidence_text = row.evidence_text,
            r.updated_at = datetime()
        """
        session.run(query, rows=predicate_rows)


def _write_rows_adaptive(
    session,
    rows: List[Dict],
    write_fn,
    batch_size: int,
    min_batch_size: int,
) -> Dict[str, int]:
    if not rows:
        return {
            "rows_total": 0,
            "rows_written": 0,
            "split_retries": 0,
            "smallest_batch_used": 0,
            "largest_batch_used": 0,
        }

    batch_size = max(1, int(batch_size))
    min_batch_size = max(1, int(min_batch_size))
    min_batch_size = min(min_batch_size, batch_size)

    queue = deque(_batch_iter(rows, batch_size))
    rows_written = 0
    split_retries = 0
    smallest_batch = batch_size
    largest_batch = 0

    while queue:
        batch = queue.popleft()
        if not batch:
            continue
        batch_len = len(batch)
        largest_batch = max(largest_batch, batch_len)
        smallest_batch = min(smallest_batch, batch_len)
        try:
            write_fn(session, batch)
            rows_written += batch_len
        except Exception as error:
            if not _is_neo4j_memory_error(error) or batch_len <= min_batch_size:
                raise
            split_retries += 1
            split_at = max(min_batch_size, batch_len // 2)
            if split_at >= batch_len:
                split_at = batch_len - 1
            if split_at <= 0:
                raise
            queue.appendleft(batch[split_at:])
            queue.appendleft(batch[:split_at])

    return {
        "rows_total": len(rows),
        "rows_written": rows_written,
        "split_retries": split_retries,
        "smallest_batch_used": int(smallest_batch),
        "largest_batch_used": int(largest_batch),
    }


def _resolve_graph_mode(kb_name: str, config: GraphBuildConfig) -> str:
    if config.graph_mode != "auto":
        return config.graph_mode
    if config.question_csv_path or config.answer_csv_path:
        return "medical_qa"
    question_csv = resolve_default_question_csv()
    answer_csv = resolve_default_answer_csv()
    if question_csv and answer_csv and "qa" in str(kb_name).lower():
        return "medical_qa"
    return "generic"


def _build_generic_bundle(kb_name: str, config: GraphBuildConfig) -> Dict:
    chunk_rows: List[Dict] = []
    relation_rows: List[Dict] = []
    entity_cooccur: Dict[Tuple[str, str], int] = defaultdict(int)
    unit_rows: List[Dict] = []
    source_chunks = 0
    graph_units = 0

    stopwords = {x.strip().lower() for x in config.stopwords if x and x.strip()}
    stopword_list = list(stopwords)
    max_source = max(0, int(config.max_source_chunks)) if config.max_source_chunks else None

    for source_idx, (doc_id, content, source) in enumerate(_iter_kb_source_chunks(kb_name)):
        if max_source is not None and source_idx >= max_source:
            break
        source_chunks += 1
        units = _split_graph_units(content, config)
        if not units:
            continue

        for unit_idx, unit in enumerate(units):
            entities = _extract_entities(unit, config.top_entities_per_chunk, stopword_list)
            if not entities:
                continue

            sentence_scopes = _split_sentences(unit)
            scoped_entities = []
            for sentence in sentence_scopes:
                sentence_entities = _extract_entities(sentence, config.top_entities_per_chunk, stopword_list)
                if sentence_entities:
                    scoped_entities.append(sorted(set(sentence_entities)))

            if not scoped_entities:
                scoped_entities = [sorted(set(entities))]

            unit_rows.append(
                {
                    "chunk_id": f"{doc_id}#g{unit_idx}",
                    "kb_name": kb_name,
                    "content": unit,
                    "source": source,
                    "parent_chunk_id": doc_id,
                    "source_index": int(source_idx),
                    "graph_unit_index": int(unit_idx),
                    "entities": _dedup_keep_order(entities),
                    "relation_scopes": [_dedup_keep_order(scope) for scope in scoped_entities],
                }
            )

    dropped_entities: set[str] = set()
    dropped_entity_candidates = 0
    max_entity_unit_coverage = len(unit_rows)
    if unit_rows:
        entity_coverage = Counter()
        for row in unit_rows:
            entity_coverage.update(set(row["entities"]))

        if config.enable_global_entity_pruning:
            ratio = max(0.0, min(float(config.max_entity_unit_coverage_ratio), 1.0))
            ratio_limit = max(1, int(len(unit_rows) * ratio))
            max_entity_unit_coverage = min(max_entity_unit_coverage, ratio_limit)
            if config.max_entity_unit_coverage_count is not None:
                max_entity_unit_coverage = min(
                    max_entity_unit_coverage,
                    max(1, int(config.max_entity_unit_coverage_count)),
                )

        for row in unit_rows:
            original_entities = list(row["entities"])
            filtered_entities = [
                e for e in original_entities if entity_coverage.get(e, 0) <= max_entity_unit_coverage
            ]
            if not filtered_entities and original_entities:
                filtered_entities = [min(original_entities, key=lambda x: (entity_coverage.get(x, 0), x))]
            filtered_entities = _dedup_keep_order(filtered_entities)
            dropped_entity_candidates += max(0, len(original_entities) - len(filtered_entities))
            dropped_entities.update(set(original_entities) - set(filtered_entities))
            row["entities"] = filtered_entities

            filtered_scopes = []
            for scope in row["relation_scopes"]:
                filtered_scope = [
                    e for e in scope if e in row["entities"] and entity_coverage.get(e, 0) <= max_entity_unit_coverage
                ]
                filtered_scope = _dedup_keep_order(filtered_scope)
                if filtered_scope:
                    filtered_scopes.append(filtered_scope)
            if not filtered_scopes and row["entities"]:
                filtered_scopes = [list(row["entities"])]
            row["relation_scopes"] = filtered_scopes

    relation_units_by_source: Dict[int, List[List[str]]] = defaultdict(list)
    for row in unit_rows:
        entities = row["entities"]
        if not entities:
            continue
        chunk_rows.append(
            {
                "chunk_id": row["chunk_id"],
                "kb_name": row["kb_name"],
                "content": row["content"],
                "source": row["source"],
                "parent_chunk_id": row["parent_chunk_id"],
                "graph_unit_index": row["graph_unit_index"],
                "chunk_kind": "generic",
                "question_id": None,
                "answer_id": None,
                "sentence_index": None,
                "entity_mentions": [
                    {
                        "name": entity,
                        "canonical_name": entity,
                        "entity_type": "Entity",
                        "confidence": 0.5,
                        "role": "generic_chunk",
                    }
                    for entity in entities
                ],
            }
        )
        graph_units += 1
        relation_units_by_source[row["source_index"]].extend(row["relation_scopes"])

    for relation_units in relation_units_by_source.values():
        for local_entities in relation_units:
            for e1, e2 in combinations(local_entities, 2):
                entity_cooccur[tuple(sorted((e1, e2)))] += 1

        relation_window = max(0, int(config.relation_window))
        if relation_window <= 0:
            continue
        for i in range(len(relation_units)):
            left = relation_units[i]
            if not left:
                continue
            for hop in range(1, relation_window + 1):
                j = i + hop
                if j >= len(relation_units):
                    break
                right = relation_units[j]
                if not right:
                    continue
                for e1 in left:
                    for e2 in right:
                        if e1 == e2:
                            continue
                        entity_cooccur[tuple(sorted((e1, e2)))] += 1

    relation_rows = [
        {
            "kb_name": kb_name,
            "predicate": "RELATED",
            "subject": e1,
            "object": e2,
            "weight": int(weight),
            "confidence": 0.3,
            "evidence_chunk_id": "",
            "evidence_text": "",
        }
        for (e1, e2), weight in entity_cooccur.items()
        if weight >= config.min_cooccur
    ]
    stats = {
        "mode": "generic",
        "source_chunks": source_chunks,
        "graph_units": graph_units,
        "question_count": 0,
        "answer_count": 0,
        "sentence_chunk_count": graph_units,
        "prepared_relation_edges": len(relation_rows),
        "entity_unit_candidates": sum(len(x["entities"]) for x in unit_rows),
        "dropped_entity_candidates": int(dropped_entity_candidates),
        "max_entity_unit_coverage": int(max_entity_unit_coverage),
        "dropped_entity_count": len(dropped_entities),
        "dropped_entities_sample": sorted(dropped_entities)[:20],
        "relation_types": {"RELATED": len(relation_rows)},
    }
    return {
        "chunk_rows": chunk_rows,
        "question_rows": [],
        "answer_rows": [],
        "sentence_link_rows": [],
        "relation_rows": relation_rows,
        "stats": stats,
    }


def _build_medical_qa_bundle(kb_name: str, config: GraphBuildConfig) -> Dict:
    extractor = get_default_ner_extractor(config.ner_model_path or None)
    relation_extractor = get_default_relation_extractor(
        mode=config.relation_extractor_mode,
        relation_model_path=config.relation_model_path or None,
        relation_schema_path=config.relation_schema_path or None,
        relation_confidence_threshold=config.relation_confidence_threshold,
        cblue_root_path=config.cblue_root_path or None,
    )
    if hasattr(relation_extractor, "reset_stats"):
        relation_extractor.reset_stats()
    dataset = load_qa_dataset(
        question_csv_path=config.question_csv_path,
        answer_csv_path=config.answer_csv_path,
        max_questions=config.max_source_chunks,
        max_answers_per_question=config.max_answers_per_question,
    )

    chunk_rows: List[Dict] = []
    question_rows: List[Dict] = []
    answer_rows: List[Dict] = []
    sentence_link_rows: List[Dict] = []
    relation_accumulator: Dict[Tuple[str, str, str], Dict] = {}

    answer_count = 0
    sentence_chunk_count = 0
    relation_type_counter: Counter = Counter()

    for question_idx, item in enumerate(dataset):
        question_id = str(item["question_id"])
        question_text = _normalize_text(item["text"])
        question_chunk_id = f"question:{question_id}"
        question_entities = extractor.extract(
            question_text,
            max_entities=max(1, int(config.top_entities_per_chunk)),
        )

        chunk_rows.append(
            {
                "chunk_id": question_chunk_id,
                "kb_name": kb_name,
                "content": question_text,
                "source": "question.csv",
                "parent_chunk_id": question_id,
                "graph_unit_index": 0,
                "chunk_kind": "question",
                "question_id": question_id,
                "answer_id": None,
                "sentence_index": 0,
                "entity_mentions": entity_mentions_payload(question_entities, role="question"),
            }
        )
        question_rows.append(
            {
                "kb_name": kb_name,
                "question_id": question_id,
                "text": question_text,
                "source": "question.csv",
                "chunk_id": question_chunk_id,
            }
        )

        for answer_idx, answer in enumerate(item.get("answers", [])):
            answer_id = str(answer.get("answer_id") or f"{question_id}_a{answer_idx}")
            answer_text = _normalize_text(answer.get("text", ""))
            if not answer_text:
                continue
            answer_count += 1
            answer_rows.append(
                {
                    "kb_name": kb_name,
                    "answer_id": answer_id,
                    "question_id": question_id,
                    "text": answer_text,
                    "source": "answer.csv",
                }
            )

            sentence_units = split_text_for_graph(
                answer_text,
                max_chars=max(40, int(config.answer_sentence_max_chars)),
            )
            if not sentence_units:
                sentence_units = [answer_text]

            for sent_idx, sentence in enumerate(sentence_units):
                chunk_id = f"answer:{answer_id}#s{sent_idx}"
                sentence_entities = extractor.extract(
                    sentence,
                    max_entities=max(1, int(config.top_entities_per_chunk)),
                )
                chunk_rows.append(
                    {
                        "chunk_id": chunk_id,
                        "kb_name": kb_name,
                        "content": sentence,
                        "source": "answer.csv",
                        "parent_chunk_id": answer_id,
                        "graph_unit_index": int(sent_idx),
                        "chunk_kind": "answer_sentence",
                        "question_id": question_id,
                        "answer_id": answer_id,
                        "sentence_index": int(sent_idx),
                        "entity_mentions": entity_mentions_payload(
                            sentence_entities,
                            role="answer_sentence",
                        ),
                    }
                )
                sentence_link_rows.append(
                    {
                        "kb_name": kb_name,
                        "answer_id": answer_id,
                        "chunk_id": chunk_id,
                    }
                )
                sentence_chunk_count += 1

                for relation in relation_extractor.extract(
                    question_entities=question_entities,
                    sentence_entities=sentence_entities,
                    sentence_text=sentence,
                    evidence_chunk_id=chunk_id,
                ):
                    key = (
                        relation["predicate"],
                        normalize_entity_name(relation["subject"]),
                        normalize_entity_name(relation["object"]),
                    )
                    if key not in relation_accumulator:
                        relation_accumulator[key] = {
                            "kb_name": kb_name,
                            **relation,
                        }
                    else:
                        relation_accumulator[key]["weight"] = int(relation_accumulator[key]["weight"]) + int(
                            relation.get("weight", 1)
                        )
                        relation_accumulator[key]["confidence"] = max(
                            float(relation_accumulator[key].get("confidence", 0.0)),
                            float(relation.get("confidence", 0.0)),
                        )
                    relation_type_counter[relation["predicate"]] += 1

    relation_rows = list(relation_accumulator.values())
    relation_extractor_stats = (
        relation_extractor.get_stats() if hasattr(relation_extractor, "get_stats") else {}
    )
    stats = {
        "mode": "medical_qa",
        "relation_extractor_mode": config.relation_extractor_mode,
        "source_chunks": len(dataset),
        "graph_units": len(chunk_rows),
        "question_count": len(question_rows),
        "answer_count": answer_count,
        "sentence_chunk_count": sentence_chunk_count,
        "prepared_relation_edges": len(relation_rows),
        "entity_unit_candidates": sum(len(row.get("entity_mentions", [])) for row in chunk_rows),
        "dropped_entity_candidates": 0,
        "max_entity_unit_coverage": 0,
        "dropped_entity_count": 0,
        "dropped_entities_sample": [],
        "relation_types": dict(sorted(relation_type_counter.items())),
        "question_csv_path": config.question_csv_path or str(resolve_default_question_csv() or ""),
        "answer_csv_path": config.answer_csv_path or str(resolve_default_answer_csv() or ""),
        "ner_model_path": config.ner_model_path,
        "backbone_model_path": config.backbone_model_path,
        "relation_extractor_stats": relation_extractor_stats,
    }
    return {
        "chunk_rows": chunk_rows,
        "question_rows": question_rows,
        "answer_rows": answer_rows,
        "sentence_link_rows": sentence_link_rows,
        "relation_rows": relation_rows,
        "stats": stats,
    }


def build_graph_from_kb(
    kb_name: str,
    neo4j_config: Neo4jConfig,
    graph_config: GraphBuildConfig,
    batch_size: int = 200,
    min_write_batch_size: int = 20,
    clear_batch_size: int = 1000,
) -> Dict:
    if not neo4j_config.password:
        raise ValueError("Neo4j password is required")

    try:
        from neo4j import GraphDatabase
    except ImportError as e:
        raise ImportError("neo4j driver is required. Install with: pip install neo4j") from e

    graph_mode = _resolve_graph_mode(kb_name, graph_config)
    if graph_mode == "medical_qa":
        bundle = _build_medical_qa_bundle(kb_name=kb_name, config=graph_config)
    else:
        bundle = _build_generic_bundle(kb_name=kb_name, config=graph_config)

    chunk_rows = bundle["chunk_rows"]
    question_rows = bundle["question_rows"]
    answer_rows = bundle["answer_rows"]
    sentence_link_rows = bundle["sentence_link_rows"]
    relation_rows = bundle["relation_rows"]
    stats = bundle["stats"]

    driver = GraphDatabase.driver(neo4j_config.uri, auth=(neo4j_config.user, neo4j_config.password))
    driver.verify_connectivity()

    with driver.session(database=neo4j_config.database) as session:
        _create_indexes(session)
        clear_stats = {
            "deleted_questions": 0,
            "deleted_answers": 0,
            "deleted_chunks": 0,
            "deleted_entities": 0,
        }
        if graph_config.clear_existing:
            clear_stats = _clear_kb_graph(session, kb_name, clear_batch_size=max(1, int(clear_batch_size)))

        chunk_write_stats = _write_rows_adaptive(
            session=session,
            rows=chunk_rows,
            write_fn=_write_chunk_rows,
            batch_size=max(1, int(batch_size)),
            min_batch_size=max(1, int(min_write_batch_size)),
        )
        question_write_stats = _write_rows_adaptive(
            session=session,
            rows=question_rows,
            write_fn=_write_question_rows,
            batch_size=max(1, int(batch_size)),
            min_batch_size=max(1, int(min_write_batch_size)),
        )
        answer_write_stats = _write_rows_adaptive(
            session=session,
            rows=answer_rows,
            write_fn=_write_answer_rows,
            batch_size=max(1, int(batch_size)),
            min_batch_size=max(1, int(min_write_batch_size)),
        )
        sentence_link_write_stats = _write_rows_adaptive(
            session=session,
            rows=sentence_link_rows,
            write_fn=_write_sentence_link_rows,
            batch_size=max(1, int(batch_size)),
            min_batch_size=max(1, int(min_write_batch_size)),
        )
        relation_write_stats = _write_rows_adaptive(
            session=session,
            rows=relation_rows,
            write_fn=_write_relation_rows,
            batch_size=max(1, int(batch_size)),
            min_batch_size=max(1, int(min_write_batch_size)),
        )

        summary = session.run(
            """
            OPTIONAL MATCH (c:Chunk {kb_name:$kb_name})
            WITH count(c) AS chunk_count
            OPTIONAL MATCH (e:Entity {kb_name:$kb_name})
            WITH chunk_count, count(e) AS entity_count
            OPTIONAL MATCH (:Entity {kb_name:$kb_name})-[m:MENTIONS]->(:Chunk {kb_name:$kb_name})
            WITH chunk_count, entity_count, count(m) AS mentions_count
            OPTIONAL MATCH (:Entity {kb_name:$kb_name})-[r]->(:Entity {kb_name:$kb_name})
            RETURN chunk_count, entity_count, mentions_count, count(r) AS relation_count
            """,
            kb_name=kb_name,
        ).single()
    driver.close()

    return {
        "kb_name": kb_name,
        "mode": stats.get("mode"),
        "source_chunks": stats["source_chunks"],
        "graph_units": stats["graph_units"],
        "question_count": stats.get("question_count", 0),
        "answer_count": stats.get("answer_count", 0),
        "sentence_chunk_count": stats.get("sentence_chunk_count", 0),
        "prepared_relation_edges": stats["prepared_relation_edges"],
        "entity_unit_candidates": stats["entity_unit_candidates"],
        "dropped_entity_candidates": stats["dropped_entity_candidates"],
        "max_entity_unit_coverage": stats["max_entity_unit_coverage"],
        "dropped_entity_count": stats["dropped_entity_count"],
        "dropped_entities_sample": stats["dropped_entities_sample"],
        "relation_types": stats.get("relation_types", {}),
        "question_csv_path": stats.get("question_csv_path", ""),
        "answer_csv_path": stats.get("answer_csv_path", ""),
        "ner_model_path": stats.get("ner_model_path", graph_config.ner_model_path),
        "backbone_model_path": stats.get("backbone_model_path", graph_config.backbone_model_path),
        "cleared_questions": int(clear_stats.get("deleted_questions", 0)),
        "cleared_answers": int(clear_stats.get("deleted_answers", 0)),
        "cleared_chunks": int(clear_stats["deleted_chunks"]),
        "cleared_entities": int(clear_stats["deleted_entities"]),
        "chunk_clear_batch_final": int(clear_stats.get("chunk_clear_batch_final", 0)),
        "entity_clear_batch_final": int(clear_stats.get("entity_clear_batch_final", 0)),
        "chunk_write_stats": chunk_write_stats,
        "question_write_stats": question_write_stats,
        "answer_write_stats": answer_write_stats,
        "sentence_link_write_stats": sentence_link_write_stats,
        "relation_write_stats": relation_write_stats,
        "db_chunk_count": int(summary["chunk_count"] if summary else 0),
        "db_entity_count": int(summary["entity_count"] if summary else 0),
        "db_mentions_count": int(summary["mentions_count"] if summary else 0),
        "db_related_count": int(summary["relation_count"] if summary else 0),
        "db_relation_count": int(summary["relation_count"] if summary else 0),
        "config": graph_config.__dict__,
    }


def preview_graph_data(
    kb_name: str,
    neo4j_config: Neo4jConfig,
    chunk_limit: int = 30,
    entity_limit: int = 30,
    relation_limit: int = 80,
    triple_limit: int = 120,
) -> Dict:
    try:
        from neo4j import GraphDatabase
    except ImportError as e:
        raise ImportError("neo4j driver is required. Install with: pip install neo4j") from e

    driver = GraphDatabase.driver(neo4j_config.uri, auth=(neo4j_config.user, neo4j_config.password))
    driver.verify_connectivity()

    with driver.session(database=neo4j_config.database) as session:
        summary = session.run(
            """
            OPTIONAL MATCH (c:Chunk {kb_name:$kb_name})
            WITH count(c) AS chunk_count
            OPTIONAL MATCH (e:Entity {kb_name:$kb_name})
            WITH chunk_count, count(e) AS entity_count
            OPTIONAL MATCH (:Entity {kb_name:$kb_name})-[m:MENTIONS]->(:Chunk {kb_name:$kb_name})
            WITH chunk_count, entity_count, count(m) AS mentions_count
            OPTIONAL MATCH (:Entity {kb_name:$kb_name})-[r]->(:Entity {kb_name:$kb_name})
            RETURN chunk_count, entity_count, mentions_count, count(r) AS related_count
            """,
            kb_name=kb_name,
        ).single()

        chunks = session.run(
            """
            MATCH (c:Chunk {kb_name:$kb_name})
            RETURN c.chunk_id AS chunk_id,
                   c.parent_chunk_id AS parent_chunk_id,
                   c.source AS source,
                   c.graph_unit_index AS graph_unit_index,
                   c.chunk_kind AS chunk_kind,
                   c.content AS content
            LIMIT $limit
            """,
            kb_name=kb_name,
            limit=max(1, int(chunk_limit)),
        ).data()

        entities = session.run(
            """
            MATCH (e:Entity {kb_name:$kb_name})
            RETURN e.name AS entity,
                   coalesce(e.entity_type, 'Entity') AS entity_type
            LIMIT $limit
            """,
            kb_name=kb_name,
            limit=max(1, int(entity_limit)),
        ).data()

        mentions = session.run(
            """
            MATCH (e:Entity {kb_name:$kb_name})-[m:MENTIONS]->(c:Chunk {kb_name:$kb_name})
            RETURN e.name AS subject,
                   type(m) AS predicate,
                   c.chunk_id AS object,
                   c.source AS object_source,
                   coalesce(m.confidence, 1.0) AS confidence,
                   1 AS weight
            LIMIT $limit
            """,
            kb_name=kb_name,
            limit=max(1, int(relation_limit)),
        ).data()

        related = session.run(
            """
            MATCH (e1:Entity {kb_name:$kb_name})-[r]->(e2:Entity {kb_name:$kb_name})
            RETURN e1.name AS subject,
                   type(r) AS predicate,
                   e2.name AS object,
                   '' AS object_source,
                   coalesce(r.confidence, 0.0) AS confidence,
                   coalesce(r.weight, 1) AS weight
            ORDER BY CASE WHEN type(r) = 'RELATED' THEN 1 ELSE 0 END ASC,
                     weight DESC,
                     confidence DESC,
                     predicate ASC
            LIMIT $limit
            """,
            kb_name=kb_name,
            limit=max(1, int(relation_limit)),
        ).data()

        triple_limit_safe = max(1, int(triple_limit))
        mentions_triples = session.run(
            """
            MATCH (e:Entity {kb_name:$kb_name})-[m:MENTIONS]->(c:Chunk {kb_name:$kb_name})
            RETURN e.name AS subject,
                   'MENTIONS' AS predicate,
                   c.chunk_id AS object,
                   c.source AS object_source,
                   coalesce(m.confidence, 1.0) AS confidence,
                   1 AS weight
            LIMIT $limit
            """,
            kb_name=kb_name,
            limit=triple_limit_safe,
        ).data()
        entity_triples = session.run(
            """
            MATCH (e1:Entity {kb_name:$kb_name})-[r]->(e2:Entity {kb_name:$kb_name})
            RETURN e1.name AS subject,
                   type(r) AS predicate,
                   e2.name AS object,
                   '' AS object_source,
                   coalesce(r.confidence, 0.0) AS confidence,
                   coalesce(r.weight, 1) AS weight
            ORDER BY CASE WHEN type(r) = 'RELATED' THEN 1 ELSE 0 END ASC,
                     weight DESC,
                     confidence DESC,
                     predicate ASC
            LIMIT $limit
            """,
            kb_name=kb_name,
            limit=triple_limit_safe,
        ).data()
        chunk_ids_in_relations = {
            str(row.get("object", "") or "")
            for row in mentions
            if str(row.get("object", "") or "").strip()
        }
        existing_chunk_ids = {
            str(row.get("chunk_id", "") or "")
            for row in chunks
            if str(row.get("chunk_id", "") or "").strip()
        }
        missing_chunk_ids = sorted(chunk_ids_in_relations - existing_chunk_ids)
        if missing_chunk_ids:
            extra_chunks = session.run(
                """
                UNWIND $chunk_ids AS chunk_id
                MATCH (c:Chunk {kb_name:$kb_name, chunk_id: chunk_id})
                RETURN c.chunk_id AS chunk_id,
                       c.parent_chunk_id AS parent_chunk_id,
                       c.source AS source,
                       c.graph_unit_index AS graph_unit_index,
                       c.chunk_kind AS chunk_kind,
                       c.content AS content
                """,
                kb_name=kb_name,
                chunk_ids=missing_chunk_ids,
            ).data()
            chunks.extend(extra_chunks)
        triples = mentions_triples + entity_triples
    driver.close()

    return {
        "chunks_count": int(summary["chunk_count"] if summary else 0),
        "entities_count": int(summary["entity_count"] if summary else 0),
        "mentions_count": int(summary["mentions_count"] if summary else 0),
        "related_count": int(summary["related_count"] if summary else 0),
        "chunks": chunks,
        "entities": entities,
        "mentions": mentions,
        "related": related,
        "triples": triples,
    }
