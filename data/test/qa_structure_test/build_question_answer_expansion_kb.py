from __future__ import annotations

import argparse
import csv
import json
import pickle
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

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
from chatchat.server.knowledge_base.utils import KnowledgeFile
from chatchat.server.utils import get_default_embedding
from chatchat.settings import Settings


def resolve_path(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else PROJECT_ROOT / path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a question-only experiment KB and answer expansion index from question.csv + answer.csv."
    )
    parser.add_argument("--question-file", default="data/test/knowledge/question.csv")
    parser.add_argument("--answer-file", default="data/test/knowledge/answer.csv")
    parser.add_argument("--kb-name", default="test2_qa_question")
    parser.add_argument("--batch-size", type=int, default=4000)
    parser.add_argument("--limit-questions", type=int, default=0)
    parser.add_argument(
        "--doc-mode",
        default="question_preview",
        choices=["question_preview", "question_only"],
        help="question_preview: question text plus 2 answer previews; question_only: pure question text only.",
    )
    parser.add_argument("--embed-model", default=get_default_embedding())
    parser.add_argument("--vector-store-type", default=Settings.kb_settings.DEFAULT_VS_TYPE)
    parser.add_argument("--clear-existing", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--index-output-dir", default="data/test/qa_structure_test/index")
    parser.add_argument("--build-output-dir", default="data/test/qa_structure_test/build_outputs")
    return parser.parse_args()


def normalize_text(text: str) -> str:
    return "".join(str(text or "").strip().split())


def read_questions(path: Path, limit_questions: int) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            qid = str(row.get("question_id") or "").strip()
            content = str(row.get("content") or "").strip()
            if not qid or not content:
                continue
            rows.append({"question_id": qid, "content": content})
            if limit_questions and len(rows) >= limit_questions:
                break
    if not rows:
        raise RuntimeError(f"no valid questions found in {path}")
    return rows


def build_answer_index(path: Path, keep_question_ids: set[str]) -> Dict[str, List[Dict[str, str]]]:
    answers: Dict[str, List[Dict[str, str]]] = {}
    seen_norm: Dict[str, set[str]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            qid = str(row.get("question_id") or "").strip()
            if not qid or qid not in keep_question_ids:
                continue
            ans_id = str(row.get("ans_id") or "").strip()
            content = str(row.get("content") or "").strip()
            if not content:
                continue
            norm = normalize_text(content)
            if not norm:
                continue
            bucket_seen = seen_norm.setdefault(qid, set())
            if norm in bucket_seen:
                continue
            bucket_seen.add(norm)
            answers.setdefault(qid, []).append(
                {
                    "ans_id": ans_id,
                    "content": content,
                    "char_len": len(content),
                }
            )
    return answers


def question_to_document(
    question: Dict[str, str],
    answers: List[Dict[str, str]],
    doc_mode: str,
) -> Document:
    qid = question["question_id"]
    qtext = question["content"].strip()
    page_lines = [f"问题：{qtext}"]
    preview_answers = [a["content"].strip() for a in answers[:2] if a["content"].strip()]
    if doc_mode == "question_preview" and preview_answers:
        page_lines.append("参考回答预览：")
        for idx, answer in enumerate(preview_answers, start=1):
            page_lines.append(f"{idx}. {answer}")
    page_content = "\n".join(page_lines)
    metadata = {
        "question_id": qid,
        "doc_type": "question",
        "source_file": "question.csv",
        "answer_count": len(answers),
        "doc_mode": doc_mode,
    }
    return Document(page_content=page_content, metadata=metadata)


def ensure_placeholder_file(kb_file: KnowledgeFile, docs: List[Document]) -> None:
    file_path = Path(kb_file.filepath)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    preview = "\n\n".join(doc.page_content for doc in docs[:5]).strip()
    if not preview:
        preview = f"qa expansion placeholder for {kb_file.filename}"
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
            kb_info="question-only kb for question + answers expansion experiments",
        )
        created = kb.create_kb()
        if not created:
            raise RuntimeError(f"failed to create knowledge base: {kb_name}")
    return kb


def iter_batches(items: List[Document], batch_size: int) -> Iterable[Tuple[int, List[Document]]]:
    for start in range(0, len(items), batch_size):
        batch_index = start // batch_size
        yield batch_index, items[start : start + batch_size]


def main() -> None:
    args = parse_args()
    question_file = resolve_path(args.question_file)
    answer_file = resolve_path(args.answer_file)
    index_output_dir = resolve_path(args.index_output_dir)
    build_output_dir = resolve_path(args.build_output_dir)
    index_output_dir.mkdir(parents=True, exist_ok=True)
    build_output_dir.mkdir(parents=True, exist_ok=True)

    questions = read_questions(question_file, int(args.limit_questions or 0))
    keep_question_ids = {row["question_id"] for row in questions}
    answers_by_question = build_answer_index(answer_file, keep_question_ids)

    documents = [
        question_to_document(
            question,
            answers_by_question.get(question["question_id"], []),
            doc_mode=args.doc_mode,
        )
        for question in questions
    ]
    kb = recreate_kb(
        kb_name=args.kb_name,
        vector_store_type=args.vector_store_type,
        embed_model=args.embed_model,
        clear_existing=bool(args.clear_existing),
    )

    added_docs = 0
    batch_manifest = []
    for batch_index, batch_docs in iter_batches(documents, max(1, int(args.batch_size))):
        synthetic_name = f"question.batch_{batch_index:04d}.txt"
        kb_file = KnowledgeFile(filename=synthetic_name, knowledge_base_name=args.kb_name)
        ensure_placeholder_file(kb_file, batch_docs)
        ok = kb.add_doc(kb_file, docs=batch_docs, not_refresh_vs_cache=True)
        if not ok:
            raise RuntimeError(f"failed to add docs for batch {batch_index}")
        added_docs += len(batch_docs)
        batch_manifest.append({"batch": batch_index, "synthetic_file": synthetic_name, "docs": len(batch_docs)})
        print(f"[OK] batch={batch_index} docs={len(batch_docs)} synthetic={synthetic_name}")

    kb.save_vector_store()

    answer_index_payload = {
        "kb_name": args.kb_name,
        "question_count": len(questions),
        "answer_question_count": len(answers_by_question),
        "answers_by_question": answers_by_question,
    }
    answer_index_path = index_output_dir / f"{args.kb_name}.answers.pkl"
    with answer_index_path.open("wb") as f:
        pickle.dump(answer_index_payload, f, protocol=pickle.HIGHEST_PROTOCOL)

    manifest = {
        "kb_name": args.kb_name,
        "question_file": str(question_file),
        "answer_file": str(answer_file),
        "question_count": len(questions),
        "question_with_answers": len(answers_by_question),
        "total_answers_kept": int(sum(len(v) for v in answers_by_question.values())),
        "batch_size": int(args.batch_size),
        "batches": batch_manifest,
        "answer_index_path": str(answer_index_path),
        "embed_model": args.embed_model,
        "vector_store_type": args.vector_store_type,
        "doc_unit": "question_only",
        "doc_mode": args.doc_mode,
        "expansion_strategy": "retrieve questions first, then expand answers by question_id",
    }
    manifest_path = build_output_dir / f"{args.kb_name}.manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] kb={args.kb_name} docs={added_docs} answer_index={answer_index_path}")
    print(f"[DONE] manifest={manifest_path}")


if __name__ == "__main__":
    main()
