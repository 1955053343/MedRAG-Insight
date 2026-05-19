from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from chatchat.server.knowledge_base.graph_builder import (
    GraphBuildConfig,
    Neo4jConfig,
    build_graph_from_kb,
)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Build Neo4j graph from a knowledge base"
    )
    parser.add_argument("--kb-name", required=True, help="Knowledge base name")
    parser.add_argument(
        "--neo4j-uri",
        default=os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687"),
        help="Neo4j URI",
    )
    parser.add_argument(
        "--neo4j-user",
        default=os.getenv("NEO4J_USER", "neo4j"),
        help="Neo4j username",
    )
    parser.add_argument(
        "--neo4j-password",
        default=os.getenv("NEO4J_PASSWORD", ""),
        help="Neo4j password (or set NEO4J_PASSWORD)",
    )
    parser.add_argument(
        "--neo4j-database",
        default=os.getenv("NEO4J_DATABASE", "neo4j"),
        help="Neo4j database",
    )
    parser.add_argument(
        "--split-mode",
        choices=["sentence", "window"],
        default="window",
        help="Graph-only split mode",
    )
    parser.add_argument(
        "--graph-chunk-size",
        type=int,
        default=120,
        help="Graph chunk size (recommended 80-150)",
    )
    parser.add_argument(
        "--graph-chunk-overlap",
        type=int,
        default=30,
        help="Graph chunk overlap",
    )
    parser.add_argument(
        "--min-unit-chars",
        type=int,
        default=30,
        help="Drop graph units shorter than this",
    )
    parser.add_argument(
        "--top-entities-per-chunk",
        type=int,
        default=4,
        help="Max entities extracted per chunk",
    )
    parser.add_argument("--batch-size", type=int, default=200, help="Write batch size")
    parser.add_argument(
        "--min-cooccur",
        type=int,
        default=3,
        help="Minimum co-occurrence to create RELATED edge",
    )
    parser.add_argument(
        "--relation-window",
        type=int,
        default=1,
        help="Build related edges across adjacent graph units within this window",
    )
    parser.add_argument(
        "--template-terms",
        default="",
        help="Comma separated template terms to strip from graph text",
    )
    parser.add_argument(
        "--stopwords",
        default="",
        help="Comma separated stopwords for entity extraction",
    )
    parser.add_argument(
        "--clear-existing",
        action="store_true",
        help="Clear existing graph data for this knowledge base before rebuild",
    )
    parser.add_argument(
        "--max-source-chunks",
        type=int,
        default=None,
        help="Debug option: only process first N chunks",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    template_terms = [x.strip() for x in (args.template_terms or "").split(",") if x.strip()]
    stopwords = [x.strip() for x in (args.stopwords or "").split(",") if x.strip()]

    graph_config = GraphBuildConfig(
        split_mode=args.split_mode,
        graph_chunk_size=max(40, int(args.graph_chunk_size)),
        graph_chunk_overlap=max(0, int(args.graph_chunk_overlap)),
        min_unit_chars=max(5, int(args.min_unit_chars)),
        top_entities_per_chunk=max(1, int(args.top_entities_per_chunk)),
        min_cooccur=max(1, int(args.min_cooccur)),
        relation_window=max(0, int(args.relation_window)),
        template_terms=template_terms or None,
        stopwords=stopwords or None,
        clear_existing=bool(args.clear_existing),
        max_source_chunks=args.max_source_chunks,
    )
    if graph_config.template_terms is None:
        graph_config.template_terms = GraphBuildConfig().template_terms
    if graph_config.stopwords is None:
        graph_config.stopwords = GraphBuildConfig().stopwords

    neo4j_config = Neo4jConfig(
        uri=args.neo4j_uri,
        user=args.neo4j_user,
        password=args.neo4j_password,
        database=args.neo4j_database,
    )
    stats = build_graph_from_kb(
        kb_name=args.kb_name,
        neo4j_config=neo4j_config,
        graph_config=graph_config,
        batch_size=max(1, args.batch_size),
    )
    print(f"[ok] {stats}")
