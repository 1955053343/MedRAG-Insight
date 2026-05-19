from __future__ import annotations

import csv
import pickle
from pathlib import Path
from typing import Dict, List, Literal, Optional, Tuple

from langchain.docstore.document import Document

from chatchat.server.db.repository.knowledge_file_repository import add_file_to_db
from chatchat.server.knowledge_base.kb_service.base import KBServiceFactory
from chatchat.server.knowledge_base.retrieval_engine import retrieve_documents
from chatchat.server.knowledge_base.utils import KnowledgeFile, get_file_path, get_kb_path


KB_TYPE_GENERIC = "generic_file"
KB_TYPE_QA = "qa_separated"

FILE_ROLE_GENERIC = "generic"
FILE_ROLE_QUESTION = "question"
FILE_ROLE_ANSWER = "answer"

QUESTION_FILE_NAME = "question.csv"
ANSWER_FILE_NAME = "answer.csv"
ANSWER_INDEX_NAME = "answers.pkl"
DEFAULT_QA_ANSWERS_PER_QUESTION = 2


def get_qa_dir(kb_name: str) -> Path:
    return Path(get_kb_path(kb_name)) / "qa"


def get_answer_index_path(kb_name: str) -> Path:
    return get_qa_dir(kb_name) / ANSWER_INDEX_NAME


def get_qa_file_name(file_role: Literal["question", "answer"]) -> str:
    if file_role == FILE_ROLE_QUESTION:
        return QUESTION_FILE_NAME
    if file_role == FILE_ROLE_ANSWER:
        return ANSWER_FILE_NAME
    raise ValueError(f"unsupported qa file role: {file_role}")


def resolve_qa_csv_paths(kb_name: str) -> Tuple[Optional[str], Optional[str]]:
    question_path = get_file_path(kb_name, QUESTION_FILE_NAME)
    answer_path = get_file_path(kb_name, ANSWER_FILE_NAME)
    question = question_path if question_path and Path(question_path).exists() else None
    answer = answer_path if answer_path and Path(answer_path).exists() else None
    return question, answer


def _read_csv_rows(path: str) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    with Path(path).open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            rows.append({str(k or "").strip(): str(v or "").strip() for k, v in row.items()})
    return rows


def load_question_rows(question_csv_path: str) -> List[Dict[str, str]]:
    rows = _read_csv_rows(question_csv_path)
    question_rows: List[Dict[str, str]] = []
    for row in rows:
        question_id = row.get("question_id", "").strip()
        content = row.get("content", "").strip()
        if question_id and content:
            question_rows.append({"question_id": question_id, "content": content})
    if not question_rows:
        raise ValueError(f"no valid rows found in {question_csv_path}")
    return question_rows


def load_answer_rows(answer_csv_path: str) -> List[Dict[str, str]]:
    rows = _read_csv_rows(answer_csv_path)
    answer_rows: List[Dict[str, str]] = []
    for row in rows:
        ans_id = row.get("ans_id", "").strip()
        question_id = row.get("question_id", "").strip()
        content = row.get("content", "").strip()
        if question_id and content:
            answer_rows.append(
                {
                    "ans_id": ans_id,
                    "question_id": question_id,
                    "content": content,
                }
            )
    if not answer_rows:
        raise ValueError(f"no valid rows found in {answer_csv_path}")
    return answer_rows


def build_answer_index(answer_rows: List[Dict[str, str]]) -> Dict[str, List[Dict[str, str]]]:
    answers_by_question: Dict[str, List[Dict[str, str]]] = {}
    for row in answer_rows:
        answers_by_question.setdefault(row["question_id"], []).append(
            {
                "ans_id": row.get("ans_id", ""),
                "content": row["content"],
            }
        )
    return answers_by_question


def save_answer_index(kb_name: str, payload: Dict) -> str:
    qa_dir = get_qa_dir(kb_name)
    qa_dir.mkdir(parents=True, exist_ok=True)
    index_path = get_answer_index_path(kb_name)
    with index_path.open("wb") as f:
        pickle.dump(payload, f, protocol=pickle.HIGHEST_PROTOCOL)
    return str(index_path)


def load_answer_index(kb_name: str) -> Dict:
    index_path = get_answer_index_path(kb_name)
    if not index_path.exists():
        return {}
    with index_path.open("rb") as f:
        payload = pickle.load(f)
    return payload if isinstance(payload, dict) else {}


def build_question_documents(
    question_rows: List[Dict[str, str]],
    answers_by_question: Dict[str, List[Dict[str, str]]],
) -> List[Document]:
    docs: List[Document] = []
    for row in question_rows:
        question_id = row["question_id"]
        answer_count = len(answers_by_question.get(question_id, []))
        docs.append(
            Document(
                page_content=row["content"],
                metadata={
                    "question_id": question_id,
                    "doc_type": "question",
                    "source": QUESTION_FILE_NAME,
                    "source_file": QUESTION_FILE_NAME,
                    "answer_count": answer_count,
                    "kb_type": KB_TYPE_QA,
                },
            )
        )
    return docs


def rebuild_qa_vector_store(
    kb_name: str,
    question_csv_path: Optional[str] = None,
    answer_csv_path: Optional[str] = None,
    not_refresh_vs_cache: bool = False,
) -> Dict:
    question_csv_path = question_csv_path or resolve_qa_csv_paths(kb_name)[0]
    answer_csv_path = answer_csv_path or resolve_qa_csv_paths(kb_name)[1]
    if not question_csv_path or not answer_csv_path:
        raise ValueError("question.csv and answer.csv are both required for QA-separated knowledge bases")

    kb = KBServiceFactory.get_service_by_name(kb_name)
    if kb is None:
        raise ValueError(f"knowledge base not found: {kb_name}")

    question_rows = load_question_rows(question_csv_path)
    answer_rows = load_answer_rows(answer_csv_path)
    answers_by_question = build_answer_index(answer_rows)
    question_docs = build_question_documents(question_rows, answers_by_question)

    kb.clear_vs()
    kb.create_kb(kb_type=KB_TYPE_QA)

    doc_infos = kb.do_add_doc(question_docs, not_refresh_vs_cache=True) or []

    question_kb_file = KnowledgeFile(filename=QUESTION_FILE_NAME, knowledge_base_name=kb_name)
    answer_kb_file = KnowledgeFile(filename=ANSWER_FILE_NAME, knowledge_base_name=kb_name)
    add_file_to_db(
        question_kb_file,
        docs_count=len(question_docs),
        custom_docs=True,
        doc_infos=doc_infos,
        file_role=FILE_ROLE_QUESTION,
    )
    add_file_to_db(
        answer_kb_file,
        docs_count=len(answer_rows),
        custom_docs=True,
        doc_infos=[],
        file_role=FILE_ROLE_ANSWER,
    )

    index_payload = {
        "kb_name": kb_name,
        "question_count": len(question_rows),
        "answer_count": len(answer_rows),
        "answers_by_question": answers_by_question,
    }
    index_path = save_answer_index(kb_name, index_payload)
    if not not_refresh_vs_cache:
        kb.save_vector_store()

    return {
        "kb_name": kb_name,
        "kb_type": KB_TYPE_QA,
        "question_csv_path": question_csv_path,
        "answer_csv_path": answer_csv_path,
        "question_count": len(question_rows),
        "answer_count": len(answer_rows),
        "vector_doc_count": len(question_docs),
        "answer_index_path": index_path,
    }


def retrieve_qa_documents(
    kb,
    query: str,
    top_k: int,
    score_threshold: float,
    retrieval_mode: str = "hybrid",
    candidate_k: Optional[int] = None,
    enable_graph: bool = False,
    graph_hops: int = 2,
    enable_rerank: bool = False,
    rerank_top_n: Optional[int] = None,
    reranker_model: str = "",
    reranker_max_length: int = 512,
    rerank_doc_max_chars: Optional[int] = None,
    graph_context_max_chars: int = 1800,
    answers_per_question: int = DEFAULT_QA_ANSWERS_PER_QUESTION,
) -> Tuple[List[Document], Dict]:
    question_docs, trace = retrieve_documents(
        kb=kb,
        query=query,
        top_k=top_k,
        score_threshold=score_threshold,
        retrieval_mode=retrieval_mode,
        candidate_k=candidate_k,
        enable_graph=enable_graph,
        graph_hops=graph_hops,
        enable_rerank=enable_rerank,
        rerank_top_n=rerank_top_n,
        reranker_model=reranker_model,
        reranker_max_length=reranker_max_length,
        rerank_doc_max_chars=rerank_doc_max_chars,
        graph_context_max_chars=graph_context_max_chars,
    )
    answer_index = load_answer_index(kb.kb_name)
    answers_by_question = answer_index.get("answers_by_question", {})
    expanded_docs: List[Document] = []
    expansion_stats = []
    for doc in question_docs:
        metadata = dict(doc.metadata or {})
        question_id = str(metadata.get("question_id") or "").strip()
        if not question_id:
            continue
        answers = list(answers_by_question.get(question_id, []))[: max(1, int(answers_per_question or 1))]
        if not answers:
            continue
        lines = [f"相似问题（question_id={question_id}）：{doc.page_content.strip()}"]
        for idx, answer in enumerate(answers, start=1):
            lines.append(f"参考回答{idx}：{str(answer.get('content') or '').strip()}")
        expanded_metadata = dict(metadata)
        expanded_metadata.update(
            {
                "id": f"qa::{question_id}",
                "source": ANSWER_FILE_NAME,
                "source_file": ANSWER_FILE_NAME,
                "question_source": QUESTION_FILE_NAME,
                "question_id": question_id,
                "answer_count_used": len(answers),
                "kb_type": KB_TYPE_QA,
            }
        )
        expanded_docs.append(Document(page_content="\n".join(lines), metadata=expanded_metadata))
        expansion_stats.append({"question_id": question_id, "answer_count_used": len(answers)})

    trace = dict(trace or {})
    trace["qa_expansion"] = {
        "answers_per_question": int(answers_per_question or DEFAULT_QA_ANSWERS_PER_QUESTION),
        "expanded_question_count": len(expanded_docs),
        "details": expansion_stats[:20],
    }
    return expanded_docs, trace
