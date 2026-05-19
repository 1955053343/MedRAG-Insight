from __future__ import annotations

import json
import os
from typing import Dict, Optional


DEFAULT_GRAPH_DB_BY_KB: Dict[str, str] = {
    "test2_qa_question_only": "test2-qa-question-only-stage2",
}


def _load_env_mapping() -> Dict[str, str]:
    raw = str(os.getenv("GRAPH_NEO4J_DATABASE_MAP", "") or "").strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return {
                str(k).strip(): str(v).strip()
                for k, v in parsed.items()
                if str(k).strip() and str(v).strip()
            }
    except Exception:
        return {}
    return {}


def get_graph_database_mapping() -> Dict[str, str]:
    mapping = dict(DEFAULT_GRAPH_DB_BY_KB)
    mapping.update(_load_env_mapping())
    return mapping


def resolve_graph_database(kb_name: Optional[str], requested_database: Optional[str] = None) -> str:
    requested = str(requested_database or "").strip()
    if requested and requested.lower() not in {"auto", "default"}:
        return requested
    mapping = get_graph_database_mapping()
    kb_key = str(kb_name or "").strip()
    if kb_key and kb_key in mapping:
        return mapping[kb_key]
    return str(os.getenv("NEO4J_DATABASE", "neo4j") or "neo4j").strip() or "neo4j"
