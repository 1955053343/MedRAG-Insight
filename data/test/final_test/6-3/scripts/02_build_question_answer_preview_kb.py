# -*- coding: utf-8 -*-
"""
本脚本用于为论文第 6.3 节正式构建“问题 + 答案预览索引”知识库 `test2_qa_question_preview`。
输入文件：data/test/knowledge/question.csv，data/test/knowledge/answer.csv。
输出文件：outputs/build_preview_kb/build_log.txt，outputs/build_preview_kb/manifest.json，reports/build_preview_kb_report.md。
是否会构建知识库：会。在关闭 dry-run 后，会在 data/knowledge_base/<kb_name> 下创建正式 QA 分离知识库。
是否会调用模型：会。在正式构建时会调用 embedding 模型进行向量化；不会调用大语言模型。
是否会改变状态：会。正式构建会创建/覆盖目标知识库、写入向量库、复制 question.csv/answer.csv，并写入 qa/answers.pkl，属于高成本脚本，请谨慎运行。
"""

from __future__ import annotations

import argparse
import json
import pickle
import shutil
import sys
import time
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

from common import (
    DEFAULTS,
    ProgressLogger,
    exp_path,
    json_fallback,
    project_path,
    read_answers,
    read_questions,
    save_json,
    save_text,
    safe_int,
)

PROJECT_ROOT = project_path()
VENV_SITE_PACKAGES = PROJECT_ROOT / ".venv" / "Lib" / "site-packages"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if VENV_SITE_PACKAGES.exists() and str(VENV_SITE_PACKAGES) not in sys.path:
    sys.path.insert(0, str(VENV_SITE_PACKAGES))

try:
    from langchain_core.documents import Document
except Exception:  # pragma: no cover
    from langchain.docstore.document import Document

from chatchat.server.db.repository.knowledge_base_repository import get_kb_detail
from chatchat.server.db.repository.knowledge_file_repository import add_file_to_db
from chatchat.server.knowledge_base.kb_service.base import KBServiceFactory
from chatchat.server.knowledge_base.utils import KnowledgeFile, get_doc_path, get_kb_path
from chatchat.server.utils import get_default_embedding
from chatchat.settings import Settings


KB_TYPE_QA = "qa_separated"
FILE_ROLE_QUESTION = "question"
FILE_ROLE_ANSWER = "answer"
QUESTION_FILE_NAME = "question.csv"
ANSWER_FILE_NAME = "answer.csv"
ANSWER_INDEX_NAME = "answers.pkl"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build QA-separated preview knowledge base for 6.3 retrieval experiments."
    )
    parser.add_argument("--kb-name", default=DEFAULTS["knowledge_bases"]["preview_target"])
    parser.add_argument("--question-file", default=DEFAULTS["question_file"])
    parser.add_argument("--answer-file", default=DEFAULTS["answer_file"])
    parser.add_argument("--skip-if-exists", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--dry-run", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--batch-size", type=int, default=4000)
    parser.add_argument("--embed-model", default=get_default_embedding())
    parser.add_argument("--vector-store-type", default=Settings.kb_settings.DEFAULT_VS_TYPE)
    parser.add_argument("--clear-existing", action=argparse.BooleanOptionalAction, default=True)
    return parser.parse_args()


def normalize_text(text: str) -> str:
    return " ".join(str(text or "").strip().split())


def resolve_project_file(path_str: str) -> Path:
    path = Path(path_str)
    if path.is_absolute():
        return path
    return PROJECT_ROOT / Path(path_str.replace("/", "\\"))


def build_answer_map(answer_rows: List[Dict[str, str]]) -> Dict[str, List[Dict[str, str]]]:
    answers_by_qid: Dict[str, List[Dict[str, str]]] = {}
    for row in answer_rows:
        qid = str(row.get("question_id") or "").strip()
        if not qid:
            continue
        answers_by_qid.setdefault(qid, []).append(
            {
                "ans_id": str(row.get("ans_id") or "").strip(),
                "question_id": qid,
                "content": str(row.get("content") or "").strip(),
            }
        )
    for qid, rows in answers_by_qid.items():
        rows.sort(key=lambda item: (safe_int(item.get("ans_id")), str(item.get("ans_id") or "")))
    return answers_by_qid


def build_preview_text(question: str, answers: List[Dict[str, str]]) -> str:
    strategy = DEFAULTS["preview_strategy"]
    joiner = str(strategy["joiner"])
    max_answers = int(strategy["max_answers"])
    answer_char_limit = int(strategy["answer_char_limit"])
    picked: List[str] = []
    for row in answers:
        content = normalize_text(row.get("content", ""))
        if not content:
            continue
        picked.append(content[:answer_char_limit])
        if len(picked) >= max_answers:
            break
    answer_preview = joiner.join(picked)
    return str(strategy["doc_format"]).format(question=question, answer_preview=answer_preview)


def question_to_document(question_row: Dict[str, str], answers: List[Dict[str, str]]) -> Document:
    text = build_preview_text(question_row["content"], answers)
    metadata = {
        "question_id": question_row["question_id"],
        "answer_count": len(answers),
        "preview_strategy": DEFAULTS["preview_strategy"]["name"],
        "kb_type": KB_TYPE_QA,
        "source": QUESTION_FILE_NAME,
        "source_file": QUESTION_FILE_NAME,
        "doc_type": "question",
        "doc_mode": "question_preview",
    }
    return Document(page_content=text, metadata=metadata)


def iter_batches(items: List[Document], batch_size: int) -> Iterable[Tuple[int, List[Document]]]:
    for start in range(0, len(items), batch_size):
        yield start // batch_size, items[start : start + batch_size]


def write_log(message: str, log_path: Path) -> None:
    now = time.strftime("%H:%M:%S")
    line = f"[{now}] {message}"
    print(line)
    with log_path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def get_qa_dir(kb_name: str) -> Path:
    return Path(get_kb_path(kb_name)) / "qa"


def get_answer_index_path(kb_name: str) -> Path:
    return get_qa_dir(kb_name) / ANSWER_INDEX_NAME


def save_answer_index(kb_name: str, payload: Dict[str, object]) -> str:
    qa_dir = get_qa_dir(kb_name)
    qa_dir.mkdir(parents=True, exist_ok=True)
    index_path = get_answer_index_path(kb_name)
    with index_path.open("wb") as f:
        pickle.dump(payload, f, protocol=pickle.HIGHEST_PROTOCOL)
    return str(index_path)


def inspect_existing_kb(kb_name: str) -> Dict[str, object]:
    detail = get_kb_detail(kb_name) or {}
    kb_root = project_path(*DEFAULTS["knowledge_base_root"].split("/")) / kb_name
    doc_dir = Path(get_doc_path(kb_name))
    qa_dir = get_qa_dir(kb_name)
    answer_index_path = get_answer_index_path(kb_name)
    return {
        "kb_exists_in_db": bool(detail),
        "kb_detail": detail,
        "kb_folder_exists": kb_root.exists(),
        "content_question_exists": (doc_dir / QUESTION_FILE_NAME).exists(),
        "content_answer_exists": (doc_dir / ANSWER_FILE_NAME).exists(),
        "qa_dir_exists": qa_dir.exists(),
        "answer_index_exists": answer_index_path.exists(),
        "answer_index_path": str(answer_index_path),
        "skip_safe": bool(
            detail
            and detail.get("kb_type") == KB_TYPE_QA
            and (doc_dir / QUESTION_FILE_NAME).exists()
            and (doc_dir / ANSWER_FILE_NAME).exists()
            and answer_index_path.exists()
        ),
    }


def recreate_qa_preview_kb(
    kb_name: str,
    vector_store_type: str,
    embed_model: str,
    clear_existing: bool,
):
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
            kb_info="qa-separated preview kb for 6.3 retrieval experiments",
            kb_type=KB_TYPE_QA,
        )
    created = kb.create_kb(kb_type=KB_TYPE_QA)
    if created is False:
        raise RuntimeError(f"failed to create knowledge base: {kb_name}")
    return kb


def copy_source_csvs(kb_name: str, question_file: Path, answer_file: Path, log_path: Path) -> Tuple[Path, Path]:
    doc_dir = Path(get_doc_path(kb_name))
    doc_dir.mkdir(parents=True, exist_ok=True)
    target_question = doc_dir / QUESTION_FILE_NAME
    target_answer = doc_dir / ANSWER_FILE_NAME
    shutil.copy2(question_file, target_question)
    shutil.copy2(answer_file, target_answer)
    write_log(f"[COPY] question.csv -> {target_question}", log_path)
    write_log(f"[COPY] answer.csv -> {target_answer}", log_path)
    return target_question, target_answer


def build_report_lines(
    *,
    kb_name: str,
    dry_run: bool,
    skipped: bool,
    reason: str,
    question_count: int,
    answer_question_count: int,
    total_answers: int,
    sample_docs: List[Dict[str, object]],
    manifest: Dict[str, object],
) -> str:
    manifest_json = json.dumps(manifest, ensure_ascii=False, indent=2, default=json_fallback)
    sample_docs_json = json.dumps(sample_docs, ensure_ascii=False, indent=2, default=json_fallback)
    lines = [
        "# build_preview_kb 报告",
        "",
        f"- 目标知识库：`{kb_name}`",
        f"- 是否 dry-run：`{dry_run}`",
        f"- 是否跳过正式构建：`{skipped}`",
        f"- 说明：{reason}",
        f"- 问题数：{question_count}",
        f"- 有答案的问题数：{answer_question_count}",
        f"- 答案总数：{total_answers}",
        f"- 预览策略：`{DEFAULTS['preview_strategy']['name']}`",
        "",
        "## 构建清单摘要",
        "",
        "```json",
        manifest_json,
        "```",
        "",
        "## 前 5 条索引样例",
        "",
        "```json",
        sample_docs_json,
        "```",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    args = parse_args()
    output_dir = exp_path("outputs", "build_preview_kb")
    output_dir.mkdir(parents=True, exist_ok=True)
    log_path = output_dir / "build_log.txt"
    log_path.write_text("", encoding="utf-8")

    question_file = resolve_project_file(args.question_file)
    answer_file = resolve_project_file(args.answer_file)
    write_log("[START] 检查 preview QA 分离知识库构建资源", log_path)
    write_log(f"[INPUT] question_file={question_file}", log_path)
    write_log(f"[INPUT] answer_file={answer_file}", log_path)

    if not question_file.exists():
        raise FileNotFoundError(f"question file not found: {question_file}")
    if not answer_file.exists():
        raise FileNotFoundError(f"answer file not found: {answer_file}")

    existing = inspect_existing_kb(args.kb_name)
    if args.skip_if_exists and existing["skip_safe"]:
        manifest = {
            "kb_name": args.kb_name,
            "skipped": True,
            "reason": "目标知识库已存在，且已满足 qa_separated + 标准 question/answer 文件 + qa/answers.pkl 条件。",
            "dry_run": bool(args.dry_run),
            "existing": existing,
        }
        save_json(output_dir / "manifest.json", manifest)
        save_text(
            exp_path("reports", "build_preview_kb_report.md"),
            build_report_lines(
                kb_name=args.kb_name,
                dry_run=bool(args.dry_run),
                skipped=True,
                reason=manifest["reason"],
                question_count=0,
                answer_question_count=0,
                total_answers=0,
                sample_docs=[],
                manifest=manifest,
            ),
        )
        write_log("[SKIP] 目标知识库已满足正式 QA 分离结构，已跳过构建。", log_path)
        return

    question_rows = read_questions(question_file)
    answer_rows = read_answers(answer_file)
    answers_by_qid = build_answer_map(answer_rows)

    docs: List[Document] = []
    progress = ProgressLogger(total=len(question_rows), label="prepare_preview_docs", every=1000)
    for idx, row in enumerate(question_rows, start=1):
        docs.append(question_to_document(row, answers_by_qid.get(row["question_id"], [])))
        progress.tick(idx)

    sample_docs = [
        {
            "question_id": doc.metadata.get("question_id"),
            "answer_count": doc.metadata.get("answer_count"),
            "metadata": doc.metadata,
            "page_content": doc.page_content,
        }
        for doc in docs[:5]
    ]

    manifest: Dict[str, object] = {
        "kb_name": args.kb_name,
        "kb_type": KB_TYPE_QA,
        "question_file": str(question_file),
        "answer_file": str(answer_file),
        "question_count": len(question_rows),
        "answer_question_count": len(answers_by_qid),
        "total_answers": len(answer_rows),
        "preview_strategy": DEFAULTS["preview_strategy"]["name"],
        "embed_model": args.embed_model,
        "vector_store_type": args.vector_store_type,
        "dry_run": bool(args.dry_run),
        "existing_before_build": existing,
        "sample_docs": sample_docs,
        "doc_mode": "question_preview",
        "qa_alignment": {
            "register_kb_type": KB_TYPE_QA,
            "store_question_csv_in_content": True,
            "store_answer_csv_in_content": True,
            "store_answers_pkl_in_qa_dir": True,
        },
    }

    if args.dry_run:
        save_json(output_dir / "manifest.json", manifest)
        save_json(output_dir / "dry_run_samples.json", sample_docs)
        save_text(
            exp_path("reports", "build_preview_kb_report.md"),
            build_report_lines(
                kb_name=args.kb_name,
                dry_run=True,
                skipped=False,
                reason="当前为 dry-run，仅生成样例与构建清单，不写入正式知识库。",
                question_count=len(question_rows),
                answer_question_count=len(answers_by_qid),
                total_answers=len(answer_rows),
                sample_docs=sample_docs,
                manifest=manifest,
            ),
        )
        write_log("[DONE] dry-run 完成，未写入知识库。", log_path)
        return

    write_log("[WARN] 即将正式构建知识库：会写入 data/knowledge_base，并重建向量库。", log_path)
    kb = recreate_qa_preview_kb(args.kb_name, args.vector_store_type, args.embed_model, bool(args.clear_existing))
    target_question, target_answer = copy_source_csvs(args.kb_name, question_file, answer_file, log_path)

    aggregated_doc_infos: List[Dict[str, object]] = []
    build_progress = ProgressLogger(total=len(docs), label="build_preview_kb", every=1000)
    added = 0
    batch_manifest = []
    for batch_index, batch_docs in iter_batches(docs, max(1, int(args.batch_size))):
        doc_infos = kb.do_add_doc(batch_docs, not_refresh_vs_cache=True) or []
        aggregated_doc_infos.extend(doc_infos)
        added += len(batch_docs)
        build_progress.tick(added, extra=f"batch={batch_index}")
        batch_manifest.append({"batch": batch_index, "docs": len(batch_docs), "doc_infos": len(doc_infos)})

    index_payload = {
        "kb_name": args.kb_name,
        "kb_type": KB_TYPE_QA,
        "preview_strategy": DEFAULTS["preview_strategy"]["name"],
        "question_count": len(question_rows),
        "answer_count": len(answer_rows),
        "answers_by_question": answers_by_qid,
    }
    answer_index_path = save_answer_index(args.kb_name, index_payload)
    kb.save_vector_store()

    question_kb_file = KnowledgeFile(filename=QUESTION_FILE_NAME, knowledge_base_name=args.kb_name)
    answer_kb_file = KnowledgeFile(filename=ANSWER_FILE_NAME, knowledge_base_name=args.kb_name)
    add_file_to_db(
        question_kb_file,
        docs_count=len(docs),
        custom_docs=True,
        doc_infos=aggregated_doc_infos,
        file_role=FILE_ROLE_QUESTION,
    )
    add_file_to_db(
        answer_kb_file,
        docs_count=len(answer_rows),
        custom_docs=True,
        doc_infos=[],
        file_role=FILE_ROLE_ANSWER,
    )

    manifest.update(
        {
            "dry_run": False,
            "added_docs": added,
            "batches": batch_manifest,
            "doc_infos_count": len(aggregated_doc_infos),
            "content_question_path": str(target_question),
            "content_answer_path": str(target_answer),
            "qa_dir": str(get_qa_dir(args.kb_name)),
            "answer_index_path": str(answer_index_path),
            "existing_after_build": inspect_existing_kb(args.kb_name),
        }
    )
    save_json(output_dir / "manifest.json", manifest)
    save_text(
        exp_path("reports", "build_preview_kb_report.md"),
        build_report_lines(
            kb_name=args.kb_name,
            dry_run=False,
            skipped=False,
            reason="已按 qa_separated 正式链路完成 preview 知识库构建。",
            question_count=len(question_rows),
            answer_question_count=len(answers_by_qid),
            total_answers=len(answer_rows),
            sample_docs=sample_docs,
            manifest=manifest,
        ),
    )
    write_log(f"[DONE] 正式构建完成，answer_index={answer_index_path}", log_path)


if __name__ == "__main__":
    main()
