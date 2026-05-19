# -*- coding: utf-8 -*-
"""
本脚本用于构建 6.3 医疗 QA 检索效果实验的数据集。
输入文件：data/test/knowledge/question.csv，data/test/knowledge/answer.csv。
输出文件：outputs/eval_sets/qa_retrieval_debug_50.jsonl，outputs/eval_sets/qa_retrieval_formal_500.jsonl，reports/eval_set_report.md。
是否会构建知识库：不会。
是否会调用模型：不会。
是否会改变状态：不会，只在 6-3 目录下生成测试集文件和报告。
"""

from __future__ import annotations

import json
import random
import statistics
from collections import Counter
from typing import Any, Dict, List

from common import (
    DEFAULTS,
    ProgressLogger,
    build_answer_map,
    exp_path,
    markdown_table,
    read_answers,
    read_questions,
    save_jsonl,
    save_text,
)


def build_samples(
    question_rows: List[Dict[str, str]],
    answers_by_qid: Dict[str, List[Dict[str, str]]],
) -> List[Dict[str, Any]]:
    samples: List[Dict[str, Any]] = []
    progress = ProgressLogger(total=len(question_rows), label="build_samples", every=10000)
    for idx, row in enumerate(question_rows, start=1):
        qid = row["question_id"]
        answers = [item["content"] for item in answers_by_qid.get(qid, []) if str(item.get("content", "")).strip()]
        if not answers:
            continue
        samples.append(
            {
                "sample_id": f"qa-{qid}",
                "question_id": qid,
                "question": row["content"],
                "answers": answers,
                "answer_count": len(answers),
                "sample_source": "data/test/knowledge/question.csv + answer.csv",
            }
        )
        progress.tick(idx)
    return samples


def sample_rows(rows: List[Dict[str, Any]], size: int, seed: int) -> List[Dict[str, Any]]:
    if size >= len(rows):
        return list(rows)
    rnd = random.Random(seed)
    picked = rnd.sample(rows, size)
    picked.sort(key=lambda item: item["question_id"])
    return picked


def main() -> None:
    print("[START] 构建 6.3 QA 检索测试集")
    question_rows = read_questions()
    answer_rows = read_answers()
    answers_by_qid = build_answer_map(answer_rows)
    all_samples = build_samples(question_rows, answers_by_qid)

    seed = int(DEFAULTS["eval_sets"]["seed"])
    debug_size = int(DEFAULTS["eval_sets"]["debug_size"])
    formal_size = int(DEFAULTS["eval_sets"]["formal_size"])

    debug_samples = sample_rows(all_samples, debug_size, seed)
    formal_samples = sample_rows(all_samples, formal_size, seed)

    debug_path = exp_path("outputs", "eval_sets", "qa_retrieval_debug_50.jsonl")
    formal_path = exp_path("outputs", "eval_sets", "qa_retrieval_formal_500.jsonl")
    save_jsonl(debug_path, debug_samples)
    save_jsonl(formal_path, formal_samples)

    answer_counts = [row["answer_count"] for row in all_samples]
    question_lengths = [len(row["question"]) for row in all_samples]
    count_dist = Counter(answer_counts)
    dist_rows = [[k, v] for k, v in sorted(count_dist.items())[:10]]

    report = "\n".join(
        [
            "# 6.3 QA 检索测试集构建报告",
            "",
            "## 1. 抽样结果",
            "",
            markdown_table(
                ["数据集", "样本数", "输出文件"],
                [
                    ["debug", len(debug_samples), debug_path.relative_to(exp_path()).as_posix()],
                    ["formal", len(formal_samples), formal_path.relative_to(exp_path()).as_posix()],
                ],
            ),
            "",
            "## 2. 全量候选池统计",
            "",
            markdown_table(
                ["项目", "数值"],
                [
                    ["可用问题样本数", len(all_samples)],
                    ["平均问题长度", round(statistics.mean(question_lengths), 2)],
                    ["平均答案数量", round(statistics.mean(answer_counts), 2)],
                    ["答案数量中位数", round(statistics.median(answer_counts), 2)],
                    ["答案数量 P95", sorted(answer_counts)[int(len(answer_counts) * 0.95) - 1]],
                ],
            ),
            "",
            "## 3. 答案数量分布（前 10 项）",
            "",
            markdown_table(["answer_count", "question_num"], dist_rows),
            "",
            "## 4. 适用实验",
            "",
            "- 该测试集属于原始问题命中测试集，优先用于 Hit@K、MRR、Recall@K 等检索指标实验。",
            "- 由于每条样本保留了 `question_id` 与多答案列表，因此适合 QA 分离知识库和答案回填能力验证。",
            "- 该测试集不直接用于最终大模型回答评测，而是优先用于检索阶段效果对比。",
            "",
        ]
    )
    save_text(exp_path("reports", "eval_set_report.md"), report)
    print("[DONE] 已输出 debug/formal 检索测试集与报告")


if __name__ == "__main__":
    main()
