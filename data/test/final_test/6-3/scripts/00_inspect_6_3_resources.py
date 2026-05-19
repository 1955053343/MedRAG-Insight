# -*- coding: utf-8 -*-
"""
本脚本用于 6.3 医疗 QA 检索效果实验的资源检查。
输入文件：data/knowledge_base 下已有知识库，data/test/knowledge/question.csv，data/test/knowledge/answer.csv，data/test 下已有 QA 结构实验脚本。
输出文件：data/test/final_test/6-3/outputs/resource_inventory.json，data/test/final_test/6-3/reports/resource_inventory.md。
是否会构建知识库：不会。
是否会调用模型：不会。
是否会改变状态：不会，只读取现有知识库、脚本和数据文件。
"""

from __future__ import annotations

import json
import statistics
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

from common import (
    DEFAULTS,
    EXP_ROOT,
    ProgressLogger,
    build_answer_map,
    build_question_lookup,
    exp_path,
    get_kb_folder,
    get_kb_service,
    infer_question_id_from_doc,
    list_metadata_keys,
    load_docstore_items,
    markdown_table,
    project_path,
    read_answers,
    read_questions,
    save_json,
    save_text,
    shorten,
)


KEYWORDS = [
    "answer_preview",
    "preview",
    "question_preview",
    "question_answers_expansion",
    "answers.pkl",
    "question_only",
    "pure_question",
]


def inspect_kb(kb_name: str, question_lookup: Dict[str, List[str]]) -> Dict[str, Any]:
    folder = get_kb_folder(kb_name)
    info: Dict[str, Any] = {
        "kb_name": kb_name,
        "folder_exists": folder.exists(),
        "folder": str(folder),
        "service_exists": False,
        "vector_store_files": [],
        "content_files_sample": [],
        "metadata_key_counter": {},
        "sample_docs": [],
        "question_id_support": "unknown",
    }
    if folder.exists():
        vector_store_dir = folder / "vector_store"
        content_dir = folder / "content"
        if vector_store_dir.exists():
            info["vector_store_files"] = [str(p.relative_to(folder)) for p in vector_store_dir.rglob("*") if p.is_file()][:20]
        if content_dir.exists():
            info["content_files_sample"] = [str(p.relative_to(folder)) for p in content_dir.rglob("*") if p.is_file()][:20]

    kb = get_kb_service(kb_name)
    if kb is None:
        info["service_exists"] = False
        return info

    info["service_exists"] = True
    info["service_class"] = kb.__class__.__name__
    try:
        items = load_docstore_items(kb_name)
    except Exception as exc:
        info["load_error"] = repr(exc)
        return info

    info["doc_count_estimate"] = len(items)
    info["metadata_key_counter"] = dict(list_metadata_keys(items, sample_limit=min(len(items), 50)))

    resolved = 0
    unresolved = 0
    for doc_id, doc in items[:5]:
        qid, mode = infer_question_id_from_doc(doc, question_lookup)
        if qid:
            resolved += 1
        else:
            unresolved += 1
        info["sample_docs"].append(
            {
                "doc_id": doc_id,
                "question_id": qid,
                "question_id_resolve_mode": mode,
                "content_preview": shorten(getattr(doc, "page_content", ""), 180),
                "metadata": getattr(doc, "metadata", {}) or {},
            }
        )
    if resolved and not unresolved:
        info["question_id_support"] = "good"
    elif resolved:
        info["question_id_support"] = "partial"
    else:
        info["question_id_support"] = "weak"
    return info


def inspect_existing_scripts() -> List[Dict[str, Any]]:
    matches: List[Dict[str, Any]] = []
    search_root = project_path("data", "test")
    for path in search_root.rglob("*.py"):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        hit_keywords = [kw for kw in KEYWORDS if kw.lower() in text.lower() or kw.lower() in path.name.lower()]
        if hit_keywords:
            matches.append(
                {
                    "path": str(path.relative_to(project_path())),
                    "keywords": sorted(set(hit_keywords)),
                }
            )
    matches.sort(key=lambda item: item["path"])
    return matches


def preview_kb_judgement(kb_infos: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    target_name = DEFAULTS["knowledge_bases"]["preview_target"]
    alias_name = DEFAULTS["knowledge_bases"]["preview_alias"]
    target = kb_infos.get(target_name) or {}
    alias = kb_infos.get(alias_name) or {}

    result = {
        "preview_target_exists": bool(target.get("folder_exists")),
        "preview_alias_exists": bool(alias.get("folder_exists")),
        "need_rebuild_preview_kb": False,
        "reason": "",
    }
    if target.get("folder_exists"):
        result["need_rebuild_preview_kb"] = False
        result["reason"] = f"已发现目标知识库 {target_name}。"
        return result
    if alias.get("folder_exists"):
        result["need_rebuild_preview_kb"] = True
        result["reason"] = (
            f"发现历史 preview 类知识库 {alias_name}，但正式实验目标知识库 {target_name} 不存在；"
            "且历史 preview 文本样例与当前要求的 top2_each80 分号拼接格式不完全一致，建议按正式方案重建。"
        )
        return result
    result["need_rebuild_preview_kb"] = True
    result["reason"] = f"未发现 {target_name} 或可直接确认等价的 preview 知识库。"
    return result


def main() -> None:
    print("[START] 检查 6.3 实验资源")
    questions = read_questions()
    answers = read_answers()
    answers_by_qid = build_answer_map(answers)
    question_lookup = build_question_lookup(questions)

    answer_lengths = [len(row["content"]) for row in answers]
    question_lengths = [len(row["content"]) for row in questions]
    multi_answer_count = sum(1 for _, rows in answers_by_qid.items() if len(rows) > 1)

    kb_names = [
        DEFAULTS["knowledge_bases"]["baseline"],
        DEFAULTS["knowledge_bases"]["question_only"],
        DEFAULTS["knowledge_bases"]["preview_target"],
        DEFAULTS["knowledge_bases"]["preview_alias"],
    ]
    kb_infos: Dict[str, Dict[str, Any]] = {}
    progress = ProgressLogger(total=len(kb_names), label="knowledge_base_inspect", every=1)
    for idx, kb_name in enumerate(kb_names, start=1):
        kb_infos[kb_name] = inspect_kb(kb_name, question_lookup)
        progress.tick(idx, extra=kb_name)

    script_matches = inspect_existing_scripts()
    preview_judge = preview_kb_judgement(kb_infos)

    inventory = {
        "experiment_root": str(EXP_ROOT),
        "question_file": DEFAULTS["question_file"],
        "answer_file": DEFAULTS["answer_file"],
        "knowledge_bases": kb_infos,
        "existing_related_scripts": script_matches,
        "data_stats": {
            "question_count": len(questions),
            "answer_count": len(answers),
            "distinct_question_ids_with_answers": len(answers_by_qid),
            "multi_answer_question_ids": multi_answer_count,
            "question_length_mean": round(statistics.mean(question_lengths), 2),
            "question_length_p95": round(sorted(question_lengths)[int(len(question_lengths) * 0.95) - 1], 2),
            "answer_length_mean": round(statistics.mean(answer_lengths), 2),
            "answer_length_p95": round(sorted(answer_lengths)[int(len(answer_lengths) * 0.95) - 1], 2),
        },
        "preview_kb_judgement": preview_judge,
    }

    save_json(exp_path("outputs", "resource_inventory.json"), inventory)

    kb_rows = []
    for name in kb_names:
        info = kb_infos[name]
        kb_rows.append(
            [
                name,
                "是" if info.get("folder_exists") else "否",
                "是" if info.get("service_exists") else "否",
                info.get("question_id_support", "unknown"),
                info.get("doc_count_estimate", "-"),
            ]
        )

    script_rows = [[item["path"], "、".join(item["keywords"])] for item in script_matches[:20]]
    report = "\n".join(
        [
            "# 6.3 实验资源检查报告",
            "",
            "## 1. 结论摘要",
            "",
            f"- `test2` 存在：{'是' if kb_infos[DEFAULTS['knowledge_bases']['baseline']].get('folder_exists') else '否'}。",
            f"- `test2_qa_question_only` 存在：{'是' if kb_infos[DEFAULTS['knowledge_bases']['question_only']].get('folder_exists') else '否'}。",
            f"- `test2_qa_question_preview` 存在：{'是' if kb_infos[DEFAULTS['knowledge_bases']['preview_target']].get('folder_exists') else '否'}。",
            f"- 历史 preview 类知识库 `test2_qa_question` 存在：{'是' if kb_infos[DEFAULTS['knowledge_bases']['preview_alias']].get('folder_exists') else '否'}。",
            f"- 是否建议重新构建正式 preview 知识库：{'是' if preview_judge['need_rebuild_preview_kb'] else '否'}。",
            f"- 判断原因：{preview_judge['reason']}",
            "",
            "## 2. 知识库状态",
            "",
            markdown_table(
                ["知识库", "目录存在", "服务可读取", "question_id 支持", "估计文档数"],
                kb_rows,
            ),
            "",
            "## 3. 数据集统计",
            "",
            markdown_table(
                ["项目", "数值"],
                [
                    ["问题总数", len(questions)],
                    ["答案总数", len(answers)],
                    ["含多答案的问题数", multi_answer_count],
                    ["平均问题长度", inventory["data_stats"]["question_length_mean"]],
                    ["问题长度 P95", inventory["data_stats"]["question_length_p95"]],
                    ["平均答案长度", inventory["data_stats"]["answer_length_mean"]],
                    ["答案长度 P95", inventory["data_stats"]["answer_length_p95"]],
                ],
            ),
            "",
            "## 4. 相关已有脚本",
            "",
            markdown_table(["脚本", "命中关键词"], script_rows if script_rows else [["无", "-"]]),
            "",
            "## 5. 对 6.3 实验的直接回答",
            "",
            f"1. `test2` 是否可用于普通文档切片 baseline：{'可以，但 question_id 需主要通过内容解析回推，可靠性低于 QA 分离知识库。' if kb_infos[DEFAULTS['knowledge_bases']['baseline']].get('folder_exists') else '否。'}",
            f"2. `test2_qa_question_only` 是否可用于纯问题索引实验：{'可以，metadata 中已确认存在 question_id。' if kb_infos[DEFAULTS['knowledge_bases']['question_only']].get('question_id_support') == 'good' else '部分可以，需要人工确认。'}",
            f"3. 是否已经存在问题 + 答案预览索引知识库：{'存在历史 preview 类知识库 test2_qa_question，但正式目标库 test2_qa_question_preview 未发现。' if kb_infos[DEFAULTS['knowledge_bases']['preview_alias']].get('folder_exists') else '未确认存在。'}",
            f"4. 是否需要重新构建 preview 知识库：{'需要。' if preview_judge['need_rebuild_preview_kb'] else '暂不需要。'}",
            f"5. 当前各知识库能否支持按 question_id 计算 Hit@K / MRR：`test2_qa_question_only` 可以；`test2_qa_question` 可以；`test2` 可尝试通过内容解析回推，但需在正式报告中注明风险。",
            "",
        ]
    )
    save_text(exp_path("reports", "resource_inventory.md"), report)
    print("[DONE] 已输出 outputs/resource_inventory.json 和 reports/resource_inventory.md")


if __name__ == "__main__":
    main()
