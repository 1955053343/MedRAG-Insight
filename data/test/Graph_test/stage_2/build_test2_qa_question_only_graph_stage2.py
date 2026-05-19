from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[4]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from chatchat.server.knowledge_base.graph_builder import (  # noqa: E402
    GraphBuildConfig,
    Neo4jConfig,
    build_graph_from_kb,
)


DEFAULT_KB_NAME = "test2_qa_question_only"
DEFAULT_NEO4J_URI = "bolt://127.0.0.1:7687"
DEFAULT_NEO4J_USER = "neo4j"
DEFAULT_NEO4J_PASSWORD = "chatchat123"
DEFAULT_NEO4J_DATABASE = "test2-qa-question-only-stage2"

DEFAULT_QUESTION_CSV = PROJECT_ROOT / "data" / "test" / "knowledge" / "question.csv"
DEFAULT_ANSWER_CSV = PROJECT_ROOT / "data" / "test" / "knowledge" / "answer.csv"
DEFAULT_NER_MODEL = (
    PROJECT_ROOT / "models" / "medical_ie" / "ner" / "bert-base-chinese-medical-ner"
)
DEFAULT_BACKBONE_MODEL = (
    PROJECT_ROOT / "models" / "medical_ie" / "base" / "medbert-kd-chinese"
)
DEFAULT_CBLUE_ROOT = PROJECT_ROOT / "models" / "medical_ie" / "datasets" / "CBLUE-main" / "CBLUE-main"
DEFAULT_RELATION_MODEL = (
    PROJECT_ROOT / "models" / "medical_ie" / "relation" / "finetuned" / "ie" / "medbert-kd-chinese"
)


def _resolve_default_relation_schema() -> Path:
    cmeie_dir = (
        PROJECT_ROOT
        / "models"
        / "medical_ie"
        / "datasets"
        / "CBLUE-main"
        / "CBLUE-main"
        / "CBLUEDatasets"
        / "CMeIE"
    )
    for candidate in ("53_schemas.json", "53_schema.jsonl", "schema.json"):
        path = cmeie_dir / candidate
        if path.exists():
            return path
    return cmeie_dir / "53_schemas.json"


DEFAULT_RELATION_SCHEMA = _resolve_default_relation_schema()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a stage-2 hybrid medical QA graph for the test2_qa_question_only knowledge base."
    )
    parser.add_argument("--kb-name", default=DEFAULT_KB_NAME)
    parser.add_argument("--neo4j-uri", default=DEFAULT_NEO4J_URI)
    parser.add_argument("--neo4j-user", default=DEFAULT_NEO4J_USER)
    parser.add_argument("--neo4j-password", default=DEFAULT_NEO4J_PASSWORD)
    parser.add_argument("--neo4j-database", default=DEFAULT_NEO4J_DATABASE)
    parser.add_argument("--question-csv", default=str(DEFAULT_QUESTION_CSV))
    parser.add_argument("--answer-csv", default=str(DEFAULT_ANSWER_CSV))
    parser.add_argument("--ner-model-path", default=str(DEFAULT_NER_MODEL))
    parser.add_argument("--backbone-model-path", default=str(DEFAULT_BACKBONE_MODEL))
    parser.add_argument("--relation-model-path", default=str(DEFAULT_RELATION_MODEL))
    parser.add_argument("--relation-schema-path", default=str(DEFAULT_RELATION_SCHEMA))
    parser.add_argument("--cblue-root-path", default=str(DEFAULT_CBLUE_ROOT))
    parser.add_argument("--relation-extractor-mode", choices=["hybrid", "cblue"], default="hybrid")
    parser.add_argument("--relation-confidence-threshold", type=float, default=0.60)
    parser.add_argument("--answer-sentence-max-chars", type=int, default=100)
    parser.add_argument("--top-entities-per-chunk", type=int, default=6)
    parser.add_argument("--max-answers-per-question", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--min-write-batch-size", type=int, default=10)
    parser.add_argument("--clear-batch-size", type=int, default=500)
    parser.add_argument("--max-source-chunks", type=int, default=None)
    parser.add_argument("--no-clear-existing", action="store_true")
    return parser.parse_args()


def validate_inputs(args: argparse.Namespace) -> None:
    required_paths = {
        "question_csv": Path(args.question_csv),
        "answer_csv": Path(args.answer_csv),
        "ner_model_path": Path(args.ner_model_path),
        "backbone_model_path": Path(args.backbone_model_path),
        "relation_model_path": Path(args.relation_model_path),
        "relation_schema_path": Path(args.relation_schema_path),
        "cblue_root_path": Path(args.cblue_root_path),
    }
    missing = [f"{name}={path}" for name, path in required_paths.items() if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing required stage-2 paths:\n- " + "\n- ".join(missing))


def main() -> int:
    args = parse_args()
    validate_inputs(args)

    graph_config = GraphBuildConfig(
        graph_mode="medical_qa",
        relation_extractor_mode=args.relation_extractor_mode,
        split_mode="sentence",
        graph_chunk_size=120,
        graph_chunk_overlap=20,
        min_unit_chars=10,
        top_entities_per_chunk=max(1, int(args.top_entities_per_chunk)),
        min_cooccur=2,
        relation_window=0,
        enable_global_entity_pruning=False,
        max_entity_unit_coverage_ratio=0.2,
        clear_existing=not bool(args.no_clear_existing),
        max_source_chunks=args.max_source_chunks,
        question_csv_path=str(Path(args.question_csv).resolve()),
        answer_csv_path=str(Path(args.answer_csv).resolve()),
        ner_model_path=str(Path(args.ner_model_path).resolve()),
        backbone_model_path=str(Path(args.backbone_model_path).resolve()),
        relation_model_path=str(Path(args.relation_model_path).resolve()),
        relation_schema_path=str(Path(args.relation_schema_path).resolve()),
        cblue_root_path=str(Path(args.cblue_root_path).resolve()),
        relation_confidence_threshold=float(args.relation_confidence_threshold),
        answer_sentence_max_chars=max(40, int(args.answer_sentence_max_chars)),
        max_answers_per_question=max(1, int(args.max_answers_per_question)),
    )

    neo4j_config = Neo4jConfig(
        uri=args.neo4j_uri,
        user=args.neo4j_user,
        password=args.neo4j_password,
        database=args.neo4j_database,
    )

    print("[stage-2] building hybrid medical QA graph...")
    print(f"[stage-2] kb_name={args.kb_name}")
    print(f"[stage-2] question_csv={graph_config.question_csv_path}")
    print(f"[stage-2] answer_csv={graph_config.answer_csv_path}")
    print(f"[stage-2] relation_model_path={graph_config.relation_model_path}")
    print(f"[stage-2] relation_schema_path={graph_config.relation_schema_path}")

    stats = build_graph_from_kb(
        kb_name=args.kb_name,
        neo4j_config=neo4j_config,
        graph_config=graph_config,
        batch_size=max(1, int(args.batch_size)),
        min_write_batch_size=max(1, int(args.min_write_batch_size)),
        clear_batch_size=max(1, int(args.clear_batch_size)),
    )

    print("[stage-2] build complete.")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\n[stage-2] build interrupted by user.")
        raise SystemExit(130)
