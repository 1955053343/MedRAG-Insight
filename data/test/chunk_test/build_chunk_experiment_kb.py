from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Dict, Iterable, List

PROJECT_ROOT = Path(__file__).resolve().parents[3]
VENV_SITE_PACKAGES = PROJECT_ROOT / ".venv" / "Lib" / "site-packages"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if VENV_SITE_PACKAGES.exists() and str(VENV_SITE_PACKAGES) not in sys.path:
    sys.path.insert(0, str(VENV_SITE_PACKAGES))

try:
    from langchain_core.documents import Document
except Exception:
    from langchain.docstore.document import Document

from chatchat.server.knowledge_base.kb_service.base import KBServiceFactory
from chatchat.server.knowledge_base.utils import KnowledgeFile, make_text_splitter
from chatchat.server.utils import get_default_embedding
from chatchat.settings import Settings


def resolve_path(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else PROJECT_ROOT / path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build an experiment knowledge base for CSV row/chunk tests."
    )
    parser.add_argument(
        "--input-dir",
        default="data/test/chunk_test/mini_corpus",
        help="Directory containing sampled CSV files.",
    )
    parser.add_argument(
        "--glob",
        default="part_*.csv",
        help="Glob pattern for sampled CSV files.",
    )
    parser.add_argument(
        "--kb-name",
        required=True,
        help="Experiment knowledge base name to create/rebuild.",
    )
    parser.add_argument(
        "--strategy",
        choices=["row", "row_window"],
        default="row",
        help="row: one csv row per document; row_window: split long rows with chunk window.",
    )
    parser.add_argument("--chunk-size", type=int, default=384)
    parser.add_argument("--chunk-overlap", type=int, default=64)
    parser.add_argument(
        "--text-splitter-name",
        default=Settings.kb_settings.TEXT_SPLITTER_NAME,
        help="Only used for row_window strategy.",
    )
    parser.add_argument(
        "--embed-model",
        default=get_default_embedding(),
    )
    parser.add_argument(
        "--vector-store-type",
        default=Settings.kb_settings.DEFAULT_VS_TYPE,
    )
    parser.add_argument(
        "--clear-existing",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Drop/recreate the experiment KB before import.",
    )
    parser.add_argument(
        "--output-dir",
        default="data/test/chunk_test/build_outputs",
        help="Directory for build manifest json.",
    )
    parser.add_argument(
        "--warm-bm25",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Optionally warm BM25 cache after building the experiment KB.",
    )
    return parser.parse_args()


def read_csv_rows(path: Path) -> List[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def row_to_text(row: Dict[str, str]) -> str:
    items = [(str(k), str(v).strip()) for k, v in row.items() if str(v).strip()]
    if not items:
        return ""
    if len(items) == 1 and items[0][0].lower() == "text":
        return items[0][1]
    return "\n".join(f"{k}: {v}" for k, v in items)


def build_row_documents(rows: Iterable[dict], source_name: str) -> List[Document]:
    docs: List[Document] = []
    for idx, row in enumerate(rows):
        text = row_to_text(row)
        if not text:
            continue
        docs.append(
            Document(
                page_content=text,
                metadata={
                    "source_file": source_name,
                    "row": idx,
                    "chunk_strategy": "row",
                },
            )
        )
    return docs


def build_row_window_documents(
    rows: Iterable[dict],
    source_name: str,
    chunk_size: int,
    chunk_overlap: int,
    splitter_name: str,
) -> List[Document]:
    base_docs = build_row_documents(rows, source_name)
    if not base_docs:
        return []
    splitter = make_text_splitter(splitter_name, int(chunk_size), int(chunk_overlap))
    split_docs = splitter.split_documents(base_docs)
    for idx, doc in enumerate(split_docs):
        doc.metadata = dict(doc.metadata or {})
        doc.metadata["chunk_strategy"] = "row_window"
        doc.metadata["chunk_index"] = idx
        doc.metadata["chunk_size"] = int(chunk_size)
        doc.metadata["chunk_overlap"] = int(chunk_overlap)
    return split_docs


def prepare_documents(
    csv_path: Path,
    strategy: str,
    chunk_size: int,
    chunk_overlap: int,
    splitter_name: str,
) -> List[Document]:
    rows = read_csv_rows(csv_path)
    if strategy == "row":
        return build_row_documents(rows, csv_path.name)
    return build_row_window_documents(
        rows=rows,
        source_name=csv_path.name,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        splitter_name=splitter_name,
    )


def ensure_placeholder_file(kb_file: KnowledgeFile, docs: List[Document]) -> None:
    file_path = Path(kb_file.filepath)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    preview_lines = [doc.page_content for doc in docs[:5] if doc.page_content]
    preview = "\n\n".join(preview_lines).strip()
    if not preview:
        preview = f"chunk experiment placeholder for {kb_file.filename}"
    file_path.write_text(preview, encoding="utf-8")


def recreate_kb(kb_name: str, vector_store_type: str, embed_model: str, clear_existing: bool):
    kb = KBServiceFactory.get_service_by_name(kb_name)
    if kb is not None and clear_existing:
        kb.clear_vs()
        kb.drop_kb()
        kb = None
    if kb is None:
        kb = KBServiceFactory.get_service(
            kb_name,
            vector_store_type,
            embed_model,
            kb_info="chunk experiment knowledge base",
        )
        created = kb.create_kb()
        if not created:
            raise RuntimeError(f"failed to create knowledge base: {kb_name}")
    return kb


def main() -> None:
    args = parse_args()
    input_dir = resolve_path(args.input_dir)
    csv_files = sorted(input_dir.glob(args.glob))
    if not csv_files:
        raise FileNotFoundError(f"no csv files matched: {input_dir / args.glob}")

    kb = recreate_kb(
        kb_name=args.kb_name,
        vector_store_type=args.vector_store_type,
        embed_model=args.embed_model,
        clear_existing=bool(args.clear_existing),
    )

    manifest = {
        "kb_name": args.kb_name,
        "strategy": args.strategy,
        "chunk_size": int(args.chunk_size),
        "chunk_overlap": int(args.chunk_overlap),
        "text_splitter_name": args.text_splitter_name,
        "embed_model": args.embed_model,
        "vector_store_type": args.vector_store_type,
        "files": [],
    }

    for csv_path in csv_files:
        docs = prepare_documents(
            csv_path=csv_path,
            strategy=args.strategy,
            chunk_size=args.chunk_size,
            chunk_overlap=args.chunk_overlap,
            splitter_name=args.text_splitter_name,
        )
        synthetic_name = (
            f"{csv_path.stem}.{args.strategy}"
            if args.strategy == "row"
            else f"{csv_path.stem}.{args.strategy}.{args.chunk_size}_{args.chunk_overlap}"
        ) + ".txt"
        kb_file = KnowledgeFile(filename=synthetic_name, knowledge_base_name=args.kb_name)
        ensure_placeholder_file(kb_file, docs)
        ok = kb.add_doc(kb_file, docs=docs, not_refresh_vs_cache=True)
        if not ok:
            raise RuntimeError(f"failed to add docs for {csv_path.name}")
        manifest["files"].append(
            {
                "source_file": csv_path.name,
                "synthetic_file": synthetic_name,
                "docs_count": len(docs),
                "avg_chars": round(
                    sum(len(doc.page_content or "") for doc in docs) / max(1, len(docs)),
                    2,
                ),
            }
        )
        print(
            f"[OK] {csv_path.name}: docs={len(docs)} synthetic={synthetic_name}"
        )

    kb.save_vector_store()
    bm25_warmed = False
    bm25_warm_error = ""
    if args.warm_bm25:
        try:
            from chatchat.server.knowledge_base.retrieval_engine import warm_bm25_cache

            bm25_warmed = bool(warm_bm25_cache(kb))
        except Exception as e:
            bm25_warm_error = str(e)
            print(f"[WARN] warm_bm25 skipped: {e}")

    output_dir = resolve_path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest["warm_bm25"] = bool(args.warm_bm25)
    manifest["bm25_warmed"] = bm25_warmed
    manifest["bm25_warm_error"] = bm25_warm_error
    manifest_path = output_dir / (
        f"{args.kb_name}.{args.strategy}"
        + (
            ""
            if args.strategy == "row"
            else f".{args.chunk_size}_{args.chunk_overlap}"
        )
        + ".json"
    )
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] manifest={manifest_path}")


if __name__ == "__main__":
    main()
