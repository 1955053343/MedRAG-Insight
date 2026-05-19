from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from chatchat.server.knowledge_base.medical_graph import (
    MedicalNERExtractor,
    get_default_ner_extractor,
    normalize_entity_name,
)
from chatchat.server.knowledge_base.graph_db_router import resolve_graph_database
from chatchat.utils import build_logger


logger = build_logger()


@dataclass
class GraphChunk:
    chunk_id: str
    content: str
    source: str
    graph_score: float
    question_id: str = ""
    answer_id: str = ""
    chunk_kind: str = "generic"
    parent_chunk_id: str = ""
    matched_entities: List[str] = field(default_factory=list)
    min_hop: int = 0
    support_chunk_ids: List[str] = field(default_factory=list)
    support_chunk_kinds: List[str] = field(default_factory=list)
    support_chunk_count: int = 0
    support_question_chunk_count: int = 0
    support_answer_chunk_count: int = 0


@dataclass
class GraphSearchOutput:
    chunks: List[GraphChunk] = field(default_factory=list)
    graph_context: str = ""
    trace: Dict = field(default_factory=dict)


class Neo4jGraphRetriever:
    ALLOWED_QUERY_ENTITY_TYPES = {
        "Disease",
        "Symptom",
        "Drug",
        "Exam",
        "Treatment",
        "Department",
        "Population",
        "BodyPart",
    }

    QUERY_PHRASE_BLACKLIST = (
        "什么原因",
        "是什么原因",
        "有没有办法",
        "有没有问题",
        "怎么回事",
        "怎么办",
        "如何治疗",
        "怎么治疗",
        "能不能",
        "会不会",
        "严重吗",
        "正常吗",
        "是什么病",
        "要不要",
        "该怎么办",
        "请问",
        "一般",
        "导致的",
        "引起的",
        "彻底治好",
        "可以治好",
        "是什么情况",
        "有办法",
        "这种情况",
        "是什么症状",
    )

    QUERY_VERB_HINTS = (
        "是",
        "有",
        "会",
        "能",
        "要",
        "该",
        "治",
        "做",
        "吃",
        "查",
        "看",
        "用",
        "导致",
        "引起",
        "需要",
        "建议",
    )

    MEDICAL_SUFFIX_HINTS = (
        "炎",
        "癌",
        "瘤",
        "症",
        "痛",
        "疼",
        "麻",
        "痒",
        "肿",
        "热",
        "烧",
        "血",
        "疹",
        "虚",
        "晕",
        "咳",
        "喘",
        "吐",
        "泻",
        "结石",
        "囊肿",
        "小三阳",
        "荨麻疹",
    )

    EXTRA_QUERY_STOPWORDS = {
        "题目",
        "选项",
        "字母",
        "理由",
        "答案",
        "直接",
        "回答",
        "简短",
        "最可能",
        "正确",
        "输出",
        "仅输出",
        "哪项",
    }

    QUERY_STOPWORDS = {
        "怎么",
        "什么",
        "如何",
        "请问",
        "这个",
        "那个",
        "这种",
        "情况",
        "原因",
        "问题",
        "可能",
        "是否",
        "有没有",
        "需要",
        "可以",
        "就是",
        "以及",
        "并且",
    }

    def __init__(
        self,
        uri: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
        database: Optional[str] = None,
        kb_name: Optional[str] = None,
        ner_model_path: Optional[str] = None,
    ):
        self.uri = uri or os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
        self.user = user or os.getenv("NEO4J_USER", "neo4j")
        self.password = password or os.getenv("NEO4J_PASSWORD", "")
        self.database = resolve_graph_database(kb_name, database)
        self.ner_extractor: MedicalNERExtractor = get_default_ner_extractor(ner_model_path)
        self._driver = None
        self._available = False
        self._init_driver()

    def _init_driver(self):
        if not self.password:
            return
        try:
            from neo4j import GraphDatabase

            self._driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password))
            self._driver.verify_connectivity()
            self._available = True
        except Exception as e:
            logger.warning(f"neo4j is unavailable, fallback to non-graph retrieval: {e}")
            self._driver = None
            self._available = False

    @property
    def available(self) -> bool:
        return self._available and self._driver is not None

    def close(self):
        if self._driver is not None:
            self._driver.close()

    @classmethod
    def _clean_query_for_entity_extraction(cls, query: str) -> str:
        if not query:
            return ""
        cleaned_lines: List[str] = []
        for raw_line in str(query).splitlines():
            line = str(raw_line or "").strip()
            if not line:
                continue
            if re.match(r"^[A-E][\.\u3001\uFF0E]\s*", line, flags=re.IGNORECASE):
                continue
            if "请直接回答" in line:
                continue
            cleaned_lines.append(line)
        return "\n".join(cleaned_lines).strip()

    @staticmethod
    def _is_memory_error(exc: Exception) -> bool:
        text = str(exc or "")
        return "MemoryPoolOutOfMemoryError" in text or "dbms.memory.transaction.total.max" in text

    @staticmethod
    def _contains_cjk(text: str) -> bool:
        return bool(re.search(r"[\u4e00-\u9fff]", text or ""))

    @classmethod
    def _is_short_medical_like(cls, text: str) -> bool:
        token = str(text or "").strip()
        if not token:
            return False
        if len(token) < 2 or len(token) > 8:
            return False
        if any(phrase in token for phrase in cls.QUERY_PHRASE_BLACKLIST):
            return False
        if token.endswith(("吗", "么", "呢", "的")):
            return False
        if not cls._contains_cjk(token):
            return False
        return any(token.endswith(suffix) or suffix in token for suffix in cls.MEDICAL_SUFFIX_HINTS)

    @classmethod
    def _is_query_entity_candidate(cls, normalized: str, entity_type: str) -> bool:
        text = str(normalized or "").strip()
        etype = str(entity_type or "Entity").strip()
        if not text:
            return False
        if len(text) < 2:
            return False
        if len(text) > 18:
            return False
        if any(ch in text for ch in "，。！？；：,.!?;:/\\()[]{}\"'“”‘’\n\t"):
            return False
        lower = text.lower()
        if lower in cls.QUERY_STOPWORDS or lower in cls.EXTRA_QUERY_STOPWORDS:
            return False
        if any(phrase in text for phrase in cls.QUERY_PHRASE_BLACKLIST):
            return False
        if text.endswith(("的", "吗", "么", "呢")):
            return False
        if cls._contains_cjk(text):
            if len(text) >= 6 and any(hint in text for hint in cls.QUERY_VERB_HINTS):
                return False
        if etype not in cls.ALLOWED_QUERY_ENTITY_TYPES:
            return False
        return True

    @classmethod
    def _is_relaxed_query_entity_candidate(cls, normalized: str, entity_type: str) -> bool:
        text = str(normalized or "").strip()
        etype = str(entity_type or "Entity").strip()
        if not text:
            return False
        if len(text) < 2 or len(text) > 12:
            return False
        if any(ch in text for ch in "，。！？；：,.!?;:/\\()[]{}\"'“”‘’\n\t"):
            return False
        lower = text.lower()
        if lower in cls.QUERY_STOPWORDS or lower in cls.EXTRA_QUERY_STOPWORDS:
            return False
        if any(phrase in text for phrase in cls.QUERY_PHRASE_BLACKLIST):
            return False
        if etype not in cls.ALLOWED_QUERY_ENTITY_TYPES:
            return False
        if cls._is_short_medical_like(text):
            return True
        if etype in {"Disease", "Symptom", "BodyPart"} and len(text) <= 6 and cls._contains_cjk(text):
            return True
        return False

    @classmethod
    def _extract_fallback_terms(cls, query: str, max_terms: int = 2) -> List[str]:
        text = cls._clean_query_for_entity_extraction(query)
        if not text:
            return []
        raw_tokens = re.findall(r"[\u4e00-\u9fff]{2,8}", text)
        result: List[str] = []
        seen = set()
        for token in raw_tokens:
            token = str(token or "").strip()
            if not token or token in seen:
                continue
            if not cls._is_short_medical_like(token):
                continue
            seen.add(token)
            result.append(token)
            if len(result) >= max_terms:
                break
        return result

    @staticmethod
    def _build_hop_queries(hops: int) -> tuple[str, str, str]:
        query_hop_chunks = f"""
        MATCH p=(s:Entity)-[rels*1..{hops}]-(e:Entity)-[:MENTIONS]->(c:Chunk)
        WHERE s.name IN $seed_entities
          AND ALL(rel IN rels WHERE type(rel) <> 'MENTIONS')
          AND ($kb_name = '' OR s.kb_name = $kb_name)
          AND ($kb_name = '' OR e.kb_name = $kb_name)
          AND ($kb_name = '' OR c.kb_name = $kb_name)
        WITH c,
             min(length(p)) AS min_hop,
             count(*) AS hit,
             collect(DISTINCT e.name)[0..8] AS via_entities
        RETURN c.chunk_id AS chunk_id,
               c.content AS content,
               c.source AS source,
               coalesce(c.question_id, '') AS question_id,
               coalesce(c.answer_id, '') AS answer_id,
               coalesce(c.chunk_kind, 'generic') AS chunk_kind,
               coalesce(c.parent_chunk_id, '') AS parent_chunk_id,
               hit,
               via_entities,
               min_hop
        ORDER BY hit DESC
        LIMIT $limit
        """

        query_expanded_entities = f"""
        MATCH p=(s:Entity)-[rels*1..{hops}]-(e:Entity)
        WHERE s.name IN $seed_entities
          AND ALL(rel IN rels WHERE type(rel) <> 'MENTIONS')
          AND ($kb_name = '' OR s.kb_name = $kb_name)
          AND ($kb_name = '' OR e.kb_name = $kb_name)
        RETURN e.name AS entity,
               coalesce(e.entity_type, 'Entity') AS entity_type,
               min(length(p)) AS hop
        ORDER BY hop ASC, entity ASC
        LIMIT $limit
        """

        query_relations = f"""
        MATCH p=(s:Entity)-[rels*1..{hops}]-(e:Entity)
        WHERE s.name IN $seed_entities
          AND ALL(rel IN rels WHERE type(rel) <> 'MENTIONS')
          AND ($kb_name = '' OR s.kb_name = $kb_name)
          AND ($kb_name = '' OR e.kb_name = $kb_name)
        UNWIND relationships(p) AS rel
        WITH startNode(rel).name AS subject,
             endNode(rel).name AS object,
             type(rel) AS predicate,
             max(coalesce(rel.weight, 1)) AS weight,
             max(coalesce(rel.confidence, 0.0)) AS confidence
        RETURN subject, object, predicate, weight, confidence
        ORDER BY weight DESC, confidence DESC
        LIMIT $limit
        """
        return query_hop_chunks, query_expanded_entities, query_relations

    def extract_entities(self, query: str, max_entities: int = 10) -> List[str]:
        if not query:
            return []
        cleaned_query = self._clean_query_for_entity_extraction(query)
        source_text = cleaned_query or query
        candidates = self.ner_extractor.extract(source_text, max_entities=max_entities * 2)
        primary_entities: List[str] = []
        backup_entities: List[str] = []
        seen = set()
        for candidate in candidates:
            normalized = normalize_entity_name(candidate.canonical_name)
            if not normalized or normalized in seen:
                continue
            if self._is_query_entity_candidate(normalized, candidate.entity_type):
                seen.add(normalized)
                primary_entities.append(normalized)
            elif self._is_relaxed_query_entity_candidate(normalized, candidate.entity_type):
                seen.add(normalized)
                backup_entities.append(normalized)
            if len(primary_entities) >= max_entities:
                break
        entities = list(primary_entities)
        for entity in backup_entities:
            if len(entities) >= max_entities:
                break
            if entity not in entities:
                entities.append(entity)
        if len(entities) < min(2, max_entities):
            for entity in self._extract_fallback_terms(source_text, max_terms=2):
                if len(entities) >= max_entities:
                    break
                if entity not in entities:
                    entities.append(entity)
        return entities

    def _map_to_graph_entities(
        self,
        session,
        extracted_entities: List[str],
        kb_name: Optional[str],
        max_entities: int,
    ) -> List[str]:
        if not extracted_entities:
            return []
        short_entities = [
            entity for entity in extracted_entities if self._is_short_medical_like(entity)
        ]

        exact_query = """
        UNWIND $entities AS name
        MATCH (e:Entity)
        WHERE (e.name = name OR coalesce(e.canonical_name, '') = name)
          AND ($kb_name = '' OR e.kb_name = $kb_name)
        RETURN e.name AS entity, 4 AS score
        LIMIT $limit
        """

        fuzzy_query = """
        UNWIND $entities AS name
        MATCH (e:Entity)
        WHERE ($kb_name = '' OR e.kb_name = $kb_name)
          AND size(name) >= 2
          AND (
            e.name STARTS WITH name
            OR e.name ENDS WITH name
            OR coalesce(e.canonical_name, '') STARTS WITH name
            OR coalesce(e.canonical_name, '') ENDS WITH name
            OR (
              size(name) >= 4
              AND size(e.name) >= 2
              AND abs(size(e.name) - size(name)) <= 4
              AND (e.name CONTAINS name OR coalesce(e.canonical_name, '') CONTAINS name)
            )
            OR (
              name IN $short_entities
              AND size(name) <= 5
              AND size(e.name) <= 8
              AND (
                e.name CONTAINS name
                OR coalesce(e.canonical_name, '') CONTAINS name
              )
            )
          )
        RETURN e.name AS entity,
               CASE
                   WHEN e.name = name THEN 4
                   WHEN coalesce(e.canonical_name, '') = name THEN 4
                   WHEN e.name STARTS WITH name THEN 3
                   WHEN coalesce(e.canonical_name, '') STARTS WITH name THEN 3
                   WHEN e.name ENDS WITH name THEN 2
                   WHEN coalesce(e.canonical_name, '') ENDS WITH name THEN 2
                   ELSE 1
               END AS score
        ORDER BY score DESC, abs(size(e.name) - size(name)) ASC, size(e.name) ASC
        LIMIT $limit
        """

        exact_rows = session.run(
            exact_query,
            entities=extracted_entities,
            kb_name=kb_name or "",
            limit=max_entities,
        ).data()

        scored: Dict[str, int] = {}
        for row in exact_rows:
            entity = str(row.get("entity", "")).strip()
            if entity:
                scored[entity] = max(scored.get(entity, 0), int(row.get("score", 0) or 0))

        if len(scored) < max_entities:
            fuzzy_rows = session.run(
                fuzzy_query,
                entities=extracted_entities,
                short_entities=short_entities,
                kb_name=kb_name or "",
                limit=max_entities * 4,
            ).data()
            for row in fuzzy_rows:
                entity = str(row.get("entity", "")).strip()
                if entity:
                    scored[entity] = max(scored.get(entity, 0), int(row.get("score", 0) or 0))

        ranked = sorted(scored.items(), key=lambda x: x[1], reverse=True)
        return [x[0] for x in ranked[:max_entities]]

    @staticmethod
    def _build_graph_context(
        query: str,
        seed_entities: List[str],
        expanded_entities: List[Dict],
        relation_rows: List[Dict],
        mention_rows: List[Dict],
        max_chars: int,
    ) -> str:
        if not seed_entities and not relation_rows and not mention_rows:
            return ""

        lines: List[str] = [f"[Graph Query] {query}"]

        if seed_entities:
            lines.append("[Seed Entities]")
            lines.append("- " + ", ".join(seed_entities[:20]))

        if expanded_entities:
            lines.append("[Expanded Entities]")
            for row in expanded_entities[:24]:
                entity = str(row.get("entity", ""))
                hop = int(row.get("hop", 0) or 0)
                entity_type = str(row.get("entity_type", "Entity") or "Entity")
                lines.append(f"- {entity} ({entity_type}, hop={hop})")

        if relation_rows:
            lines.append("[Medical Relations]")
            for row in relation_rows[:36]:
                subject = str(row.get("subject", ""))
                predicate = str(row.get("predicate", "RELATED"))
                obj = str(row.get("object", ""))
                weight = float(row.get("weight", 0.0) or 0.0)
                confidence = float(row.get("confidence", 0.0) or 0.0)
                if subject and obj:
                    lines.append(
                        f"- {subject} --{predicate}(w={weight:.1f}, c={confidence:.2f})--> {obj}"
                    )

        if mention_rows:
            lines.append("[Entity Mentions]")
            for row in mention_rows[:30]:
                entity = str(row.get("entity", ""))
                chunk_id = str(row.get("chunk_id", ""))
                source = str(row.get("source", ""))
                chunk_kind = str(row.get("chunk_kind", "") or "")
                meta = f"source={source}"
                if chunk_kind:
                    meta += f", kind={chunk_kind}"
                lines.append(f"- {entity} -> {chunk_id} ({meta})")

        context = "\n".join(lines).strip()
        if len(context) > max_chars:
            context = context[: max_chars - 3].rstrip() + "..."
        return context

    def retrieve_with_context(
        self,
        query: str,
        top_k: int = 10,
        graph_hops: int = 2,
        kb_name: Optional[str] = None,
        seed_entity_limit: int = 12,
        expanded_entity_limit: int = 24,
        relation_limit: int = 40,
        mention_limit: int = 40,
        graph_context_max_chars: int = 1800,
    ) -> GraphSearchOutput:
        return self.retrieve_questions_with_context(
            query=query,
            top_k=top_k,
            graph_hops=graph_hops,
            kb_name=kb_name,
            seed_entity_limit=seed_entity_limit,
            expanded_entity_limit=expanded_entity_limit,
            relation_limit=relation_limit,
            mention_limit=mention_limit,
            graph_context_max_chars=graph_context_max_chars,
        )

    def retrieve_questions_with_context(
        self,
        query: str,
        top_k: int = 10,
        graph_hops: int = 2,
        kb_name: Optional[str] = None,
        seed_entity_limit: int = 12,
        expanded_entity_limit: int = 24,
        relation_limit: int = 40,
        mention_limit: int = 40,
        graph_context_max_chars: int = 1800,
    ) -> GraphSearchOutput:
        if not self.available:
            return GraphSearchOutput(trace={"available": False})

        extracted_entities = self.extract_entities(query, max_entities=seed_entity_limit)
        if not extracted_entities:
            return GraphSearchOutput(trace={"available": True, "reason": "no_extracted_entities"})

        hops = max(1, min(int(graph_hops), 4))

        query_direct = """
        MATCH (e:Entity)-[:MENTIONS]->(c:Chunk)
        WHERE e.name IN $seed_entities
          AND ($kb_name = '' OR e.kb_name = $kb_name)
          AND ($kb_name = '' OR c.kb_name = $kb_name)
        WITH coalesce(c.question_id, '') AS question_id,
             count(DISTINCT e) AS hit,
             collect(DISTINCT e.name)[0..6] AS via_entities,
             collect(DISTINCT c.chunk_id)[0..12] AS support_chunk_ids,
             collect(DISTINCT coalesce(c.chunk_kind, 'generic')) AS support_chunk_kinds,
             count(DISTINCT CASE WHEN coalesce(c.chunk_kind, 'generic') = 'question' THEN c.chunk_id END) AS question_chunk_hits,
             count(DISTINCT CASE WHEN coalesce(c.chunk_kind, 'generic') = 'answer_sentence' THEN c.chunk_id END) AS answer_chunk_hits
        WHERE question_id <> ''
        MATCH (q:Question {question_id: question_id})
        OPTIONAL MATCH (q)-[:HAS_QUESTION_CHUNK]->(qc:Chunk)
        WITH question_id, hit, via_entities, support_chunk_ids, support_chunk_kinds,
             question_chunk_hits, answer_chunk_hits,
             head(collect(DISTINCT qc.content)) AS content,
             head(collect(DISTINCT qc.source)) AS source
        RETURN question_id,
               coalesce(content, '') AS content,
               coalesce(source, '') AS source,
               hit,
               via_entities,
               support_chunk_ids,
               support_chunk_kinds,
               question_chunk_hits,
               answer_chunk_hits,
               0 AS min_hop
        ORDER BY hit DESC, question_chunk_hits DESC, answer_chunk_hits DESC
        LIMIT $limit
        """

        query_mentions = """
        MATCH (e:Entity)-[:MENTIONS]->(c:Chunk)
        WHERE e.name IN $entities
          AND ($kb_name = '' OR e.kb_name = $kb_name)
          AND ($kb_name = '' OR c.kb_name = $kb_name)
        RETURN e.name AS entity,
               c.chunk_id AS chunk_id,
               c.source AS source,
               coalesce(c.chunk_kind, 'generic') AS chunk_kind
        LIMIT $limit
        """

        direct_rows: List[Dict] = []
        hop_rows: List[Dict] = []
        merged: Dict[str, Dict] = {}
        relation_rows: List[Dict] = []
        mention_rows: List[Dict] = []
        expanded_entities: List[Dict] = []
        seed_entities: List[str] = []
        used_hops = hops

        try:
            with self._driver.session(database=self.database) as session:
                seed_entities = self._map_to_graph_entities(
                    session,
                    extracted_entities=extracted_entities,
                    kb_name=kb_name,
                    max_entities=seed_entity_limit,
                )
                if not seed_entities:
                    return GraphSearchOutput(
                        trace={
                            "available": True,
                            "extracted_entities": extracted_entities,
                            "reason": "no_seed_entities_matched",
                        }
                    )

                direct_rows = session.run(
                    query_direct,
                    seed_entities=seed_entities,
                    kb_name=kb_name or "",
                    limit=max(1, top_k * 3),
                ).data()

                current_hops = hops
                while True:
                    query_hop_chunks, query_expanded_entities, query_relations = self._build_hop_queries(current_hops)
                    try:
                        hop_rows = session.run(
                            query_hop_chunks,
                            seed_entities=seed_entities,
                            kb_name=kb_name or "",
                            limit=max(1, top_k * 4),
                        ).data()
                        expanded_entities = session.run(
                            query_expanded_entities,
                            seed_entities=seed_entities,
                            kb_name=kb_name or "",
                            limit=max(1, expanded_entity_limit),
                        ).data()
                        relation_rows = session.run(
                            query_relations,
                            seed_entities=seed_entities,
                            kb_name=kb_name or "",
                            limit=max(1, relation_limit),
                        ).data()
                        used_hops = current_hops
                        break
                    except Exception as e:
                        if self._is_memory_error(e) and current_hops > 1:
                            logger.warning(
                                "neo4j multi-hop query OOM at hops=%s, retry with hops=%s: %s",
                                current_hops,
                                current_hops - 1,
                                e,
                            )
                            current_hops -= 1
                            continue
                        raise

                entities_for_mentions = [x.get("entity") for x in expanded_entities if x.get("entity")]
                if not entities_for_mentions:
                    entities_for_mentions = list(seed_entities)
                mention_rows = session.run(
                    query_mentions,
                    entities=entities_for_mentions,
                    kb_name=kb_name or "",
                    limit=max(1, mention_limit),
                ).data()
        except Exception as e:
            logger.warning(f"neo4j query failed, fallback to hybrid retrieval: {e}")
            return GraphSearchOutput(
                trace={
                    "available": True,
                    "extracted_entities": extracted_entities,
                    "seed_entities": seed_entities,
                    "requested_hops": hops,
                    "used_hops": used_hops,
                    "error": str(e),
                }
            )

        for row in direct_rows:
            question_id = str(row.get("question_id", "")).strip()
            content = str(row.get("content", "") or "")
            if not question_id or not content:
                continue
            hit = float(row.get("hit", 0.0) or 0.0)
            via_entities = [str(x) for x in row.get("via_entities", []) if str(x).strip()]
            merged[question_id] = {
                "question_id": question_id,
                "chunk_id": f"question:{question_id}",
                "content": content,
                "source": str(row.get("source", "") or ""),
                "answer_id": "",
                "chunk_kind": "question",
                "parent_chunk_id": "",
                "direct_hit": hit,
                "hop_hit": 0.0,
                "via_entities": via_entities,
                "support_chunk_ids": [str(x) for x in row.get("support_chunk_ids", []) if str(x).strip()],
                "support_chunk_kinds": [str(x) for x in row.get("support_chunk_kinds", []) if str(x).strip()],
                "question_chunk_hits": int(row.get("question_chunk_hits", 0) or 0),
                "answer_chunk_hits": int(row.get("answer_chunk_hits", 0) or 0),
                "min_hop": 0,
            }

        for row in hop_rows:
            question_id = str(row.get("question_id", "")).strip()
            content = str(row.get("content", "") or "")
            if not question_id or not content:
                continue
            hit = float(row.get("hit", 0.0) or 0.0)
            min_hop = int(row.get("min_hop", hops) or hops)
            via_entities = [str(x) for x in row.get("via_entities", []) if str(x).strip()]
            support_chunk_ids = [str(x) for x in row.get("support_chunk_ids", []) if str(x).strip()]
            support_chunk_kinds = [str(x) for x in row.get("support_chunk_kinds", []) if str(x).strip()]
            question_chunk_hits = int(row.get("question_chunk_hits", 0) or 0)
            answer_chunk_hits = int(row.get("answer_chunk_hits", 0) or 0)

            if question_id not in merged:
                merged[question_id] = {
                    "question_id": question_id,
                    "chunk_id": f"question:{question_id}",
                    "content": content,
                    "source": str(row.get("source", "") or ""),
                    "answer_id": "",
                    "chunk_kind": "question",
                    "parent_chunk_id": "",
                    "direct_hit": 0.0,
                    "hop_hit": 0.0,
                    "via_entities": via_entities,
                    "support_chunk_ids": support_chunk_ids,
                    "support_chunk_kinds": support_chunk_kinds,
                    "question_chunk_hits": question_chunk_hits,
                    "answer_chunk_hits": answer_chunk_hits,
                    "min_hop": min_hop,
                }
            merged[question_id]["hop_hit"] += hit / float(1 + max(min_hop, 0))
            existing_min_hop = int(merged[question_id]["min_hop"])
            if existing_min_hop <= 0:
                merged[question_id]["min_hop"] = min_hop
            else:
                merged[question_id]["min_hop"] = min(existing_min_hop, min_hop)
            merged[question_id]["via_entities"] = list(
                dict.fromkeys([*merged[question_id]["via_entities"], *via_entities])
            )
            merged[question_id]["support_chunk_ids"] = list(
                dict.fromkeys([*merged[question_id]["support_chunk_ids"], *support_chunk_ids])
            )
            merged[question_id]["support_chunk_kinds"] = list(
                dict.fromkeys([*merged[question_id]["support_chunk_kinds"], *support_chunk_kinds])
            )
            merged[question_id]["question_chunk_hits"] = max(
                int(merged[question_id]["question_chunk_hits"]),
                question_chunk_hits,
            )
            merged[question_id]["answer_chunk_hits"] = max(
                int(merged[question_id]["answer_chunk_hits"]),
                answer_chunk_hits,
            )

        if not merged:
            return GraphSearchOutput(
                trace={
                    "available": True,
                    "extracted_entities": extracted_entities,
                    "seed_entities": seed_entities,
                    "requested_hops": hops,
                    "used_hops": used_hops,
                    "expanded_entity_count": len(expanded_entities),
                    "chunk_count": 0,
                }
            )

        max_raw = 0.0
        typed_relation_bonus = 0.0
        for item in merged.values():
            relation_support = min(len(item["via_entities"]) / 8.0, 1.0)
            raw_score = (1.0 * item["direct_hit"]) + (0.75 * item["hop_hit"]) + (0.2 * relation_support)
            item["raw_score"] = raw_score
            max_raw = max(max_raw, raw_score)
        for row in relation_rows:
            if str(row.get("predicate", "RELATED")) != "RELATED":
                typed_relation_bonus += 1.0

        if max_raw <= 0:
            max_raw = 1.0

        chunks = [
            GraphChunk(
                chunk_id=item["chunk_id"],
                content=item["content"],
                source=item["source"],
                graph_score=float((item["raw_score"] / max_raw) + min(typed_relation_bonus / 100.0, 0.1)),
                question_id=str(item.get("question_id", "") or ""),
                answer_id=str(item.get("answer_id", "") or ""),
                chunk_kind=str(item.get("chunk_kind", "") or "generic"),
                parent_chunk_id=str(item.get("parent_chunk_id", "") or ""),
                matched_entities=item["via_entities"][:8],
                min_hop=int(item["min_hop"]),
                support_chunk_ids=list(item.get("support_chunk_ids", []))[:12],
                support_chunk_kinds=list(item.get("support_chunk_kinds", []))[:12],
                support_chunk_count=len(item.get("support_chunk_ids", [])),
                support_question_chunk_count=int(item.get("question_chunk_hits", 0) or 0),
                support_answer_chunk_count=int(item.get("answer_chunk_hits", 0) or 0),
            )
            for item in merged.values()
        ]
        chunks.sort(key=lambda x: x.graph_score, reverse=True)
        chunks = chunks[: max(1, int(top_k))]

        graph_context = self._build_graph_context(
            query=query,
            seed_entities=seed_entities,
            expanded_entities=expanded_entities,
            relation_rows=relation_rows,
            mention_rows=mention_rows,
            max_chars=max(300, int(graph_context_max_chars)),
        )

        trace = {
            "available": True,
            "extracted_entities": extracted_entities,
            "seed_entities": seed_entities,
            "expanded_entity_count": len(expanded_entities),
            "relation_count": len(relation_rows),
            "mention_count": len(mention_rows),
            "chunk_count": len(chunks),
            "requested_hops": hops,
            "used_hops": used_hops,
        }
        return GraphSearchOutput(chunks=chunks, graph_context=graph_context, trace=trace)

    def retrieve(
        self,
        query: str,
        top_k: int = 10,
        graph_hops: int = 2,
        kb_name: Optional[str] = None,
    ) -> List[GraphChunk]:
        return self.retrieve_with_context(
            query=query,
            top_k=top_k,
            graph_hops=graph_hops,
            kb_name=kb_name,
        ).chunks
