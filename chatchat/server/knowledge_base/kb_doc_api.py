import asyncio
import json
import os
import urllib
from pathlib import Path
from typing import Dict, List, Literal, Optional

from fastapi import Body, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from langchain.docstore.document import Document
from sse_starlette import EventSourceResponse

from chatchat.settings import Settings
from chatchat.server.db.repository.knowledge_base_repository import get_kb_detail
from chatchat.server.db.repository.knowledge_file_repository import get_file_detail
from chatchat.server.knowledge_base.graph_builder import (
    GraphBuildConfig,
    Neo4jConfig,
    build_graph_from_kb,
    preview_graph_data as preview_graph_data_impl,
    recommended_graph_config_for_medical_qa,
)
from chatchat.server.knowledge_base.graph_db_router import resolve_graph_database
from chatchat.server.knowledge_base.kb_cache.faiss_cache import memo_faiss_pool
from chatchat.server.knowledge_base.kb_service.base import (
    KBServiceFactory,
    get_kb_file_details,
)
from chatchat.server.knowledge_base.model.kb_document_model import DocumentWithVSId
from chatchat.server.knowledge_base.qa_kb import (
    ANSWER_FILE_NAME,
    DEFAULT_QA_ANSWERS_PER_QUESTION,
    FILE_ROLE_ANSWER,
    FILE_ROLE_QUESTION,
    KB_TYPE_QA,
    get_qa_file_name,
    load_answer_rows,
    load_question_rows,
    rebuild_qa_vector_store as rebuild_qa_vector_store_impl,
    resolve_qa_csv_paths,
    retrieve_qa_documents,
)
from chatchat.server.knowledge_base.retrieval_engine import retrieve_documents, warm_bm25_cache
from chatchat.server.knowledge_base.utils import (
    KnowledgeFile,
    files2docs_in_thread,
    get_file_path,
    list_files_from_folder,
    validate_kb_name,
)
from chatchat.server.utils import (
    BaseResponse,
    ListResponse,
    check_embed_model,
    get_default_embedding,
    run_in_thread_pool,
)
from chatchat.utils import build_logger


logger = build_logger()


def _warm_kb_sparse_cache(kb) -> None:
    if kb is None:
        return
    try:
        warm_bm25_cache(kb)
    except Exception as e:
        logger.warning(f"warm sparse cache skipped for kb={getattr(kb, 'kb_name', '')}: {e}")


def _get_kb_type(knowledge_base_name: str) -> str:
    detail = get_kb_detail(knowledge_base_name)
    return str(detail.get("kb_type") or "generic_file")


def _ensure_qa_kb(kb_name: str, kb=None):
    kb = kb or KBServiceFactory.get_service_by_name(kb_name)
    if kb is None:
        raise ValueError(f"knowledge base not found: {kb_name}")
    if _get_kb_type(kb_name) != KB_TYPE_QA:
        raise ValueError(f"knowledge base {kb_name} is not qa_separated")
    return kb


def _split_csv_words(text: str) -> List[str]:
    if not text:
        return []
    words = [x.strip() for x in text.replace("\n", ",").split(",")]
    return [x for x in words if x]


def _save_files_in_thread(
    files: List[UploadFile],
    knowledge_base_name: str,
    override: bool,
):
    def save_file(file: UploadFile, knowledge_base_name: str, override: bool) -> dict:
        filename = file.filename
        file_path = get_file_path(knowledge_base_name=knowledge_base_name, doc_name=filename)
        data = {"knowledge_base_name": knowledge_base_name, "file_name": filename}

        try:
            file_content = file.file.read()
            if os.path.isfile(file_path) and not override and os.path.getsize(file_path) == len(file_content):
                msg = f"file already exists: {filename}"
                logger.warning(msg)
                return dict(code=404, msg=msg, data=data)

            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            with open(file_path, "wb") as f:
                f.write(file_content)
            return dict(code=200, msg=f"uploaded file: {filename}", data=data)
        except Exception as e:
            msg = f"failed to upload file {filename}: {e}"
            logger.error(f"{e.__class__.__name__}: {msg}")
            return dict(code=500, msg=msg, data=data)

    params = [
        {"file": file, "knowledge_base_name": knowledge_base_name, "override": override}
        for file in files
    ]
    for result in run_in_thread_pool(save_file, params=params):
        yield result


def _save_single_upload(upload: UploadFile, target_path: str, override: bool) -> Dict:
    filename = Path(target_path).name
    data = {"file_name": filename}
    file_content = upload.file.read()
    target = Path(target_path)
    if target.exists() and not override and target.stat().st_size == len(file_content):
        return {"code": 404, "msg": f"file already exists: {filename}", "data": data}
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as f:
        f.write(file_content)
    return {"code": 200, "msg": f"uploaded file: {filename}", "data": data}


def search_temp_docs(
    knowledge_id: str = Body(..., description="temporary knowledge base id", examples=["example_id"]),
    query: str = Body("", description="user query", examples=["你好"]),
    top_k: int = Body(..., description="top k", examples=[5]),
    score_threshold: float = Body(..., description="score threshold", examples=[0.8]),
) -> List[Dict]:
    with memo_faiss_pool.acquire(knowledge_id) as vs:
        docs = vs.similarity_search_with_score(query, k=top_k, score_threshold=score_threshold)
        return [x[0].dict() for x in docs]


def search_docs(
    query: str = Body("", description="user query", examples=["你好"]),
    knowledge_base_name: str = Body(..., description="knowledge base name", examples=["samples"]),
    top_k: int = Body(Settings.kb_settings.VECTOR_SEARCH_TOP_K, description="top k"),
    score_threshold: float = Body(Settings.kb_settings.SCORE_THRESHOLD, ge=0.0, le=2.0),
    file_name: str = Body("", description="file name filter"),
    metadata: dict = Body({}, description="metadata filter"),
    retrieval_mode: Literal["dense", "hybrid", "hybrid_graph"] = Body("hybrid"),
    candidate_k: Optional[int] = Body(None, description="candidate count before rerank"),
    enable_graph: bool = Body(False),
    graph_hops: int = Body(2),
    graph_context_max_chars: int = Body(1800, ge=200, le=8000),
    answers_per_question: int = Body(DEFAULT_QA_ANSWERS_PER_QUESTION, ge=1, le=20),
    enable_rerank: bool = Body(False),
    rerank_top_n: Optional[int] = Body(None),
    reranker_model: str = Body("BAAI/bge-reranker-large"),
    reranker_max_length: int = Body(1024),
    rerank_doc_max_chars: Optional[int] = Body(None),
    return_retrieval_trace: bool = Body(False),
) -> List[Dict]:
    kb = KBServiceFactory.get_service_by_name(knowledge_base_name)
    data = []
    if kb is not None:
        if query:
            if _get_kb_type(knowledge_base_name) == KB_TYPE_QA:
                docs, trace = retrieve_qa_documents(
                    kb=kb,
                    query=query,
                    top_k=top_k,
                    score_threshold=score_threshold,
                    retrieval_mode=retrieval_mode,
                    candidate_k=candidate_k,
                    enable_graph=enable_graph,
                    graph_hops=graph_hops,
                    graph_context_max_chars=graph_context_max_chars,
                    enable_rerank=enable_rerank,
                    rerank_top_n=rerank_top_n,
                    reranker_model=reranker_model,
                    reranker_max_length=reranker_max_length,
                    rerank_doc_max_chars=rerank_doc_max_chars,
                    answers_per_question=answers_per_question,
                )
            else:
                docs, trace = retrieve_documents(
                    kb=kb,
                    query=query,
                    top_k=top_k,
                    score_threshold=score_threshold,
                    retrieval_mode=retrieval_mode,
                    candidate_k=candidate_k,
                    enable_graph=enable_graph,
                    graph_hops=graph_hops,
                    graph_context_max_chars=graph_context_max_chars,
                    enable_rerank=enable_rerank,
                    rerank_top_n=rerank_top_n,
                    reranker_model=reranker_model,
                    reranker_max_length=reranker_max_length,
                    rerank_doc_max_chars=rerank_doc_max_chars,
                )

            data = [DocumentWithVSId(**{"id": x.metadata.get("id"), **x.dict()}) for x in docs]
            if data:
                graph_meta = trace.get("graph") or {}
                graph_context = str(graph_meta.get("context") or "").strip()
                if graph_context:
                    data[0].metadata = dict(data[0].metadata or {})
                    data[0].metadata["graph_context"] = graph_context
                    data[0].metadata["graph_trace"] = graph_meta.get("trace") or {}
            if return_retrieval_trace and data:
                data[0].metadata = dict(data[0].metadata or {})
                data[0].metadata["retrieval_trace"] = trace
        elif file_name or metadata:
            data = kb.list_docs(file_name=file_name, metadata=metadata)
            for d in data:
                if "vector" in d.metadata:
                    del d.metadata["vector"]
    return [x.dict() for x in data]


def list_files(knowledge_base_name: str) -> ListResponse:
    if not validate_kb_name(knowledge_base_name):
        return ListResponse(code=403, msg="Don't attack me", data=[])

    knowledge_base_name = urllib.parse.unquote(knowledge_base_name)
    kb = KBServiceFactory.get_service_by_name(knowledge_base_name)
    if kb is None:
        return ListResponse(code=404, msg=f"knowledge base not found: {knowledge_base_name}", data=[])
    return ListResponse(data=get_kb_file_details(knowledge_base_name))


def upload_docs(
    files: List[UploadFile] = File(..., description="upload files"),
    knowledge_base_name: str = Form(..., description="knowledge base name", examples=["samples"]),
    override: bool = Form(False, description="override existing files"),
    to_vector_store: bool = Form(True, description="vectorize after upload"),
    chunk_size: int = Form(Settings.kb_settings.CHUNK_SIZE),
    chunk_overlap: int = Form(Settings.kb_settings.OVERLAP_SIZE),
    zh_title_enhance: bool = Form(Settings.kb_settings.ZH_TITLE_ENHANCE),
    docs: str = Form("", description="custom docs json"),
    not_refresh_vs_cache: bool = Form(False),
) -> BaseResponse:
    if not validate_kb_name(knowledge_base_name):
        return BaseResponse(code=403, msg="Don't attack me")

    kb = KBServiceFactory.get_service_by_name(knowledge_base_name)
    if kb is None:
        return BaseResponse(code=404, msg=f"knowledge base not found: {knowledge_base_name}")
    if _get_kb_type(knowledge_base_name) == KB_TYPE_QA:
        return BaseResponse(code=400, msg="QA-separated knowledge bases must use the dedicated QA upload endpoint")

    docs = json.loads(docs) if docs else {}
    failed_files = {}
    file_names = list(docs.keys())

    for result in _save_files_in_thread(files, knowledge_base_name=knowledge_base_name, override=override):
        filename = result["data"]["file_name"]
        if result["code"] != 200:
            failed_files[filename] = result["msg"]
        if filename not in file_names:
            file_names.append(filename)

    if to_vector_store:
        result = update_docs(
            knowledge_base_name=knowledge_base_name,
            file_names=file_names,
            override_custom_docs=True,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            zh_title_enhance=zh_title_enhance,
            docs=docs,
            not_refresh_vs_cache=True,
        )
        failed_files.update(result.data["failed_files"])
        if not not_refresh_vs_cache:
            kb.save_vector_store()
            _warm_kb_sparse_cache(kb)

    return BaseResponse(code=200, msg="upload completed", data={"failed_files": failed_files})


def upload_qa_docs(
    file: UploadFile = File(..., description="upload a question.csv or answer.csv file"),
    knowledge_base_name: str = Form(..., description="knowledge base name"),
    file_role: Literal["question", "answer"] = Form(..., description="qa file role"),
    override: bool = Form(True),
    to_vector_store: bool = Form(True, description="rebuild question-only vector store when both files exist"),
    not_refresh_vs_cache: bool = Form(False),
) -> BaseResponse:
    if not validate_kb_name(knowledge_base_name):
        return BaseResponse(code=403, msg="Don't attack me")

    try:
        kb = _ensure_qa_kb(knowledge_base_name)
    except Exception as e:
        return BaseResponse(code=400, msg=str(e))

    canonical_name = get_qa_file_name(file_role)
    target_path = get_file_path(knowledge_base_name, canonical_name)
    try:
        save_result = _save_single_upload(file, target_path, override=override)
        if save_result["code"] not in {200, 404}:
            return BaseResponse(code=500, msg=save_result["msg"])

        if file_role == FILE_ROLE_QUESTION:
            docs_count = len(load_question_rows(target_path))
        else:
            docs_count = len(load_answer_rows(target_path))

        kb_file = KnowledgeFile(filename=canonical_name, knowledge_base_name=knowledge_base_name)
        from chatchat.server.db.repository.knowledge_file_repository import add_file_to_db

        add_file_to_db(
            kb_file,
            docs_count=docs_count,
            custom_docs=True,
            doc_infos=[],
            file_role=file_role,
        )

        question_csv_path, answer_csv_path = resolve_qa_csv_paths(knowledge_base_name)
        build_stats = None
        if to_vector_store and question_csv_path and answer_csv_path:
            build_stats = rebuild_qa_vector_store_impl(
                kb_name=knowledge_base_name,
                question_csv_path=question_csv_path,
                answer_csv_path=answer_csv_path,
                not_refresh_vs_cache=not_refresh_vs_cache,
            )
            if not not_refresh_vs_cache:
                _warm_kb_sparse_cache(kb)

        return BaseResponse(
            code=200,
            msg=f"uploaded {canonical_name}",
            data={
                "file_role": file_role,
                "file_name": canonical_name,
                "docs_count": docs_count,
                "question_csv_ready": bool(question_csv_path),
                "answer_csv_ready": bool(answer_csv_path),
                "build_stats": build_stats,
            },
        )
    except Exception as e:
        logger.error(f"upload_qa_docs failed: {e}")
        return BaseResponse(code=500, msg=f"failed to upload qa file: {e}")


def delete_docs(
    knowledge_base_name: str = Body(..., examples=["samples"]),
    file_names: List[str] = Body(..., examples=[["file_name.md", "test.txt"]]),
    delete_content: bool = Body(False),
    not_refresh_vs_cache: bool = Body(False),
) -> BaseResponse:
    if not validate_kb_name(knowledge_base_name):
        return BaseResponse(code=403, msg="Don't attack me")

    knowledge_base_name = urllib.parse.unquote(knowledge_base_name)
    kb = KBServiceFactory.get_service_by_name(knowledge_base_name)
    if kb is None:
        return BaseResponse(code=404, msg=f"knowledge base not found: {knowledge_base_name}")

    failed_files = {}
    for file_name in file_names:
        if not kb.exist_doc(file_name):
            failed_files[file_name] = f"file not found: {file_name}"
            continue

        try:
            kb_file = KnowledgeFile(filename=file_name, knowledge_base_name=knowledge_base_name)
            kb.delete_doc(kb_file, delete_content, not_refresh_vs_cache=True)
        except Exception as e:
            msg = f"failed to delete file {file_name}: {e}"
            logger.error(f"{e.__class__.__name__}: {msg}")
            failed_files[file_name] = msg

    if not not_refresh_vs_cache:
        kb.save_vector_store()
        _warm_kb_sparse_cache(kb)

    return BaseResponse(code=200, msg="delete completed", data={"failed_files": failed_files})


def update_info(
    knowledge_base_name: str = Body(..., description="knowledge base name", examples=["samples"]),
    kb_info: str = Body(..., description="knowledge base description", examples=["this is a knowledge base"]),
):
    if not validate_kb_name(knowledge_base_name):
        return BaseResponse(code=403, msg="Don't attack me")

    kb = KBServiceFactory.get_service_by_name(knowledge_base_name)
    if kb is None:
        return BaseResponse(code=404, msg=f"knowledge base not found: {knowledge_base_name}")
    kb.update_info(kb_info)
    return BaseResponse(code=200, msg="knowledge base info updated", data={"kb_info": kb_info})


def update_docs(
    knowledge_base_name: str = Body(..., description="knowledge base name", examples=["samples"]),
    file_names: List[str] = Body(..., description="file names", examples=[["file_name1", "text.txt"]]),
    chunk_size: int = Body(Settings.kb_settings.CHUNK_SIZE),
    chunk_overlap: int = Body(Settings.kb_settings.OVERLAP_SIZE),
    zh_title_enhance: bool = Body(Settings.kb_settings.ZH_TITLE_ENHANCE),
    override_custom_docs: bool = Body(False),
    docs: str = Body("", description="custom docs json"),
    not_refresh_vs_cache: bool = Body(False),
) -> BaseResponse:
    if not validate_kb_name(knowledge_base_name):
        return BaseResponse(code=403, msg="Don't attack me")

    kb = KBServiceFactory.get_service_by_name(knowledge_base_name)
    if kb is None:
        return BaseResponse(code=404, msg=f"knowledge base not found: {knowledge_base_name}")
    if _get_kb_type(knowledge_base_name) == KB_TYPE_QA:
        return BaseResponse(code=400, msg="QA-separated knowledge bases must use the dedicated QA rebuild endpoint")

    failed_files = {}
    kb_files = []
    docs = json.loads(docs) if docs else {}

    for file_name in file_names:
        file_detail = get_file_detail(kb_name=knowledge_base_name, filename=file_name)
        if file_detail.get("custom_docs") and not override_custom_docs:
            continue
        if file_name not in docs:
            try:
                kb_files.append(KnowledgeFile(filename=file_name, knowledge_base_name=knowledge_base_name))
            except Exception as e:
                msg = f"failed to load file {file_name}: {e}"
                logger.error(f"{e.__class__.__name__}: {msg}")
                failed_files[file_name] = msg

    for status, result in files2docs_in_thread(
        kb_files,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        zh_title_enhance=zh_title_enhance,
    ):
        if status:
            kb_name, file_name, new_docs = result
            kb_file = KnowledgeFile(filename=file_name, knowledge_base_name=knowledge_base_name)
            kb_file.splited_docs = new_docs
            kb.update_doc(kb_file, not_refresh_vs_cache=True)
        else:
            kb_name, file_name, error = result
            failed_files[file_name] = error

    for file_name, v in docs.items():
        try:
            v = [x if isinstance(x, Document) else Document(**x) for x in v]
            kb_file = KnowledgeFile(filename=file_name, knowledge_base_name=knowledge_base_name)
            kb.update_doc(kb_file, docs=v, not_refresh_vs_cache=True)
        except Exception as e:
            msg = f"failed to add custom docs for {file_name}: {e}"
            logger.error(f"{e.__class__.__name__}: {msg}")
            failed_files[file_name] = msg

    if not not_refresh_vs_cache:
        kb.save_vector_store()
        _warm_kb_sparse_cache(kb)

    return BaseResponse(code=200, msg="update completed", data={"failed_files": failed_files})


def download_doc(
    knowledge_base_name: str = Query(..., description="knowledge base name", examples=["samples"]),
    file_name: str = Query(..., description="file name", examples=["test.txt"]),
    preview: bool = Query(False, description="preview inline instead of attachment"),
):
    if not validate_kb_name(knowledge_base_name):
        return BaseResponse(code=403, msg="Don't attack me")

    kb = KBServiceFactory.get_service_by_name(knowledge_base_name)
    if kb is None:
        return BaseResponse(code=404, msg=f"knowledge base not found: {knowledge_base_name}")

    content_disposition_type = "inline" if preview else None
    try:
        kb_file = KnowledgeFile(filename=file_name, knowledge_base_name=knowledge_base_name)
        if os.path.exists(kb_file.filepath):
            return FileResponse(
                path=kb_file.filepath,
                filename=kb_file.filename,
                media_type="multipart/form-data",
                content_disposition_type=content_disposition_type,
            )
    except Exception as e:
        msg = f"failed to read file {file_name}: {e}"
        logger.error(f"{e.__class__.__name__}: {msg}")
        return BaseResponse(code=500, msg=msg)
    return BaseResponse(code=500, msg=f"failed to read file {file_name}")


def recreate_vector_store(
    knowledge_base_name: str = Body(..., examples=["samples"]),
    allow_empty_kb: bool = Body(True),
    vs_type: str = Body(Settings.kb_settings.DEFAULT_VS_TYPE),
    embed_model: str = Body(get_default_embedding()),
    chunk_size: int = Body(Settings.kb_settings.CHUNK_SIZE),
    chunk_overlap: int = Body(Settings.kb_settings.OVERLAP_SIZE),
    zh_title_enhance: bool = Body(Settings.kb_settings.ZH_TITLE_ENHANCE),
    not_refresh_vs_cache: bool = Body(False),
):
    def output():
        try:
            kb = KBServiceFactory.get_service_by_name(knowledge_base_name)
            if kb is None:
                kb = KBServiceFactory.get_service(knowledge_base_name, vs_type, embed_model)
            if not kb.exists() and not allow_empty_kb:
                yield {"code": 404, "msg": f"knowledge base not found: {knowledge_base_name}"}
                return

            ok, msg = kb.check_embed_model()
            if not ok:
                yield {"code": 404, "msg": msg}
                return

            if _get_kb_type(knowledge_base_name) == KB_TYPE_QA:
                raise ValueError("QA-separated knowledge bases must use recreate_qa_vector_store")

            if kb.exists():
                kb.clear_vs()
            kb.create_kb()
            files = list_files_from_folder(knowledge_base_name)
            kb_files = [(file, knowledge_base_name) for file in files]
            for i, (status, result) in enumerate(
                files2docs_in_thread(
                    kb_files,
                    chunk_size=chunk_size,
                    chunk_overlap=chunk_overlap,
                    zh_title_enhance=zh_title_enhance,
                ),
                start=1,
            ):
                if status:
                    kb_name, file_name, docs = result
                    kb_file = KnowledgeFile(filename=file_name, knowledge_base_name=kb_name)
                    kb_file.splited_docs = docs
                    yield json.dumps(
                        {
                            "code": 200,
                            "msg": f"({i} / {len(files)}): {file_name}",
                            "total": len(files),
                            "finished": i,
                            "doc": file_name,
                        },
                        ensure_ascii=False,
                    )
                    kb.add_doc(kb_file, not_refresh_vs_cache=True)
                else:
                    kb_name, file_name, error = result
                    msg = f"failed to add file {file_name} to knowledge base {knowledge_base_name}: {error}"
                    logger.error(msg)
                    yield json.dumps({"code": 500, "msg": msg}, ensure_ascii=False)

            if not not_refresh_vs_cache:
                kb.save_vector_store()
                _warm_kb_sparse_cache(kb)
        except asyncio.exceptions.CancelledError:
            logger.warning("streaming progress has been interrupted by user.")
            return
        except Exception as e:
            logger.error(f"recreate_vector_store failed: {e}")
            yield json.dumps({"code": 500, "msg": str(e)}, ensure_ascii=False)

    return EventSourceResponse(output())


def recreate_qa_vector_store(
    knowledge_base_name: str = Body(..., examples=["samples"]),
    not_refresh_vs_cache: bool = Body(False),
):
    if not validate_kb_name(knowledge_base_name):
        return BaseResponse(code=403, msg="Don't attack me")

    try:
        kb = _ensure_qa_kb(knowledge_base_name)
        question_csv_path, answer_csv_path = resolve_qa_csv_paths(knowledge_base_name)
        if not question_csv_path or not answer_csv_path:
            return BaseResponse(code=400, msg="question.csv and answer.csv are both required")
        stats = rebuild_qa_vector_store_impl(
            kb_name=knowledge_base_name,
            question_csv_path=question_csv_path,
            answer_csv_path=answer_csv_path,
            not_refresh_vs_cache=not_refresh_vs_cache,
        )
        if not not_refresh_vs_cache:
            _warm_kb_sparse_cache(kb)
        return BaseResponse(code=200, msg="qa vector store rebuilt", data=stats)
    except Exception as e:
        logger.error(f"recreate_qa_vector_store failed: {e}")
        return BaseResponse(code=500, msg=f"failed to rebuild qa vector store: {e}")


def graph_config_recommendation() -> BaseResponse:
    return BaseResponse(code=200, msg="ok", data=recommended_graph_config_for_medical_qa())


def build_graph_index(
    knowledge_base_name: str = Body(..., examples=["samples"]),
    neo4j_uri: str = Body("bolt://127.0.0.1:7687"),
    neo4j_user: str = Body("neo4j"),
    neo4j_password: str = Body("", description="Neo4j password"),
    neo4j_database: str = Body("neo4j"),
    graph_mode: Literal["auto", "generic", "medical_qa"] = Body("auto"),
    split_mode: Literal["sentence", "window"] = Body("window"),
    relation_extractor_mode: Literal["rule", "hybrid", "cblue"] = Body("rule"),
    graph_chunk_size: int = Body(90, ge=40, le=400),
    graph_chunk_overlap: int = Body(25, ge=0, le=200),
    min_unit_chars: int = Body(20, ge=5, le=200),
    top_entities_per_chunk: int = Body(5, ge=1, le=10),
    min_cooccur: int = Body(3, ge=1, le=20),
    relation_window: int = Body(2, ge=0, le=5),
    enable_global_entity_pruning: bool = Body(True),
    max_entity_unit_coverage_ratio: float = Body(0.08, ge=0.0, le=1.0),
    max_entity_unit_coverage_count: Optional[int] = Body(None, ge=1),
    template_terms: str = Body(""),
    stopwords: str = Body(""),
    question_csv_path: Optional[str] = Body(None),
    answer_csv_path: Optional[str] = Body(None),
    ner_model_path: Optional[str] = Body(None),
    backbone_model_path: Optional[str] = Body(None),
    relation_model_path: Optional[str] = Body(None),
    relation_schema_path: Optional[str] = Body(None),
    cblue_root_path: Optional[str] = Body(None),
    relation_confidence_threshold: float = Body(0.55, ge=0.0, le=1.0),
    answer_sentence_max_chars: int = Body(100, ge=40, le=300),
    max_answers_per_question: Optional[int] = Body(None, ge=1, le=20),
    clear_existing: bool = Body(True),
    max_source_chunks: Optional[int] = Body(None, ge=1),
    batch_size: int = Body(200, ge=10, le=1000),
    min_write_batch_size: int = Body(20, ge=1, le=500),
    clear_batch_size: int = Body(1000, ge=50, le=5000),
) -> BaseResponse:
    kb = KBServiceFactory.get_service_by_name(knowledge_base_name)
    if kb is None:
        return BaseResponse(code=404, msg=f"knowledge base not found: {knowledge_base_name}")

    if _get_kb_type(knowledge_base_name) == KB_TYPE_QA:
        question_csv_path = question_csv_path or resolve_qa_csv_paths(knowledge_base_name)[0]
        answer_csv_path = answer_csv_path or resolve_qa_csv_paths(knowledge_base_name)[1]
        if graph_mode == "auto":
            graph_mode = "medical_qa"

    config = GraphBuildConfig(
        graph_mode=graph_mode,
        relation_extractor_mode=relation_extractor_mode,
        split_mode=split_mode,
        graph_chunk_size=graph_chunk_size,
        graph_chunk_overlap=graph_chunk_overlap,
        min_unit_chars=min_unit_chars,
        top_entities_per_chunk=top_entities_per_chunk,
        min_cooccur=min_cooccur,
        relation_window=relation_window,
        enable_global_entity_pruning=enable_global_entity_pruning,
        max_entity_unit_coverage_ratio=max_entity_unit_coverage_ratio,
        max_entity_unit_coverage_count=max_entity_unit_coverage_count,
        template_terms=_split_csv_words(template_terms) or GraphBuildConfig().template_terms,
        stopwords=_split_csv_words(stopwords) or GraphBuildConfig().stopwords,
        question_csv_path=question_csv_path,
        answer_csv_path=answer_csv_path,
        ner_model_path=ner_model_path or GraphBuildConfig().ner_model_path,
        backbone_model_path=backbone_model_path or GraphBuildConfig().backbone_model_path,
        relation_model_path=relation_model_path or GraphBuildConfig().relation_model_path,
        relation_schema_path=relation_schema_path or GraphBuildConfig().relation_schema_path,
        cblue_root_path=cblue_root_path or GraphBuildConfig().cblue_root_path,
        relation_confidence_threshold=relation_confidence_threshold,
        answer_sentence_max_chars=answer_sentence_max_chars,
        max_answers_per_question=max_answers_per_question,
        clear_existing=clear_existing,
        max_source_chunks=max_source_chunks,
    )
    resolved_graph_database = resolve_graph_database(knowledge_base_name, neo4j_database)
    neo4j_cfg = Neo4jConfig(
        uri=neo4j_uri,
        user=neo4j_user,
        password=neo4j_password,
        database=resolved_graph_database,
    )
    try:
        stats = build_graph_from_kb(
            kb_name=knowledge_base_name,
            neo4j_config=neo4j_cfg,
            graph_config=config,
            batch_size=batch_size,
            min_write_batch_size=min_write_batch_size,
            clear_batch_size=clear_batch_size,
        )
        return BaseResponse(code=200, msg="graph build completed", data=stats)
    except Exception as e:
        logger.error(f"build_graph_index failed: {e}")
        return BaseResponse(code=500, msg=f"failed to build graph index: {e}")


def preview_graph_data(
    knowledge_base_name: str = Body(..., examples=["samples"]),
    neo4j_uri: str = Body("bolt://127.0.0.1:7687"),
    neo4j_user: str = Body("neo4j"),
    neo4j_password: str = Body("", description="Neo4j password"),
    neo4j_database: str = Body("neo4j"),
    chunk_limit: int = Body(30, ge=1, le=200),
    entity_limit: int = Body(30, ge=1, le=200),
    relation_limit: int = Body(80, ge=1, le=500),
    triple_limit: int = Body(120, ge=1, le=1000),
) -> BaseResponse:
    resolved_graph_database = resolve_graph_database(knowledge_base_name, neo4j_database)
    neo4j_cfg = Neo4jConfig(
        uri=neo4j_uri,
        user=neo4j_user,
        password=neo4j_password,
        database=resolved_graph_database,
    )
    try:
        data = preview_graph_data_impl(
            kb_name=knowledge_base_name,
            neo4j_config=neo4j_cfg,
            chunk_limit=chunk_limit,
            entity_limit=entity_limit,
            relation_limit=relation_limit,
            triple_limit=triple_limit,
        )
        return BaseResponse(code=200, msg="ok", data=data)
    except Exception as e:
        logger.error(f"preview_graph_data failed: {e}")
        return BaseResponse(code=500, msg=f"failed to preview graph data: {e}")
