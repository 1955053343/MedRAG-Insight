# -*- coding: utf-8 -*-
"""
本脚本用于导出“人工/半人工改写检索测试集”的待改写批次文件，供 Codex 或网页版 ChatGPT
逐批改写医疗问题，不调用任何大模型接口。

输入文件：
1. outputs/eval_sets/qa_retrieval_debug_50.jsonl
2. outputs/eval_sets/qa_retrieval_formal_500.jsonl

输出文件：
1. outputs/rewrite_batches/<dataset_name>/batch_XXX_input.json
2. outputs/rewrite_batches/<dataset_name>/batch_XXX_prompt.md
3. outputs/rewrite_batches/<dataset_name>/batch_XXX_response_template.json
4. reports/rewrite_batch_export_<dataset_name>.md

是否会构建知识库：不会。
是否会调用模型：不会。
是否会改变状态：不会修改业务代码、不会重建知识库；只会在 data/test/final_test/6-3 下导出待改写批次与提示模板。
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Dict, List

from common import exp_path, load_jsonl, markdown_table, save_json, save_text


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export rewrite batches for manual / ChatGPT-assisted question rewriting.")
    parser.add_argument(
        "--eval-set",
        default=str(exp_path("outputs", "eval_sets", "qa_retrieval_formal_500.jsonl")),
        help="默认导出 formal_500；如需 debug 集请手工指定。",
    )
    parser.add_argument("--batch-size", type=int, default=20, help="每个批次包含的样本数，正式集建议 20。")
    parser.add_argument(
        "--dataset-tag",
        default="",
        help="可选标签；为空时自动根据 eval_set 文件名生成。",
    )
    return parser.parse_args()


def build_prompt(batch_rows: List[Dict[str, Any]], batch_id: int, total_batches: int) -> str:
    payload = [
        {
            "sample_id": row["sample_id"],
            "original_question_id": row["question_id"],
            "original_question": row["question"],
        }
        for row in batch_rows
    ]

    example_payload = [
        {
            "sample_id": "qa-123",
            "original_question_id": "123",
            "original_question": "原始问题文本",
            "rewritten_question": "改写后的问题文本",
            "rewrite_type": "colloquial",
            "rewrite_source": "codex",
        }
    ]

    return "\n".join(
        [
            f"# 医疗 QA 检索测试集改写任务（批次 {batch_id}/{total_batches}）",
            "",
            "请将下面的医疗问题逐条改写，要求如下：",
            "1. 保持原始医学含义不变。",
            "2. 不新增疾病、症状、检查、药物、年龄、性别、孕周等信息。",
            "3. 不删除核心症状和关键信息。",
            "4. 允许进行中等偏难的改写，可以同时改变语序、句法结构、提问方式和表达风格，但必须保持语义守恒。",
            "5. 可以采用但不限于以下风格：",
            "   - colloquial：口语化改写",
            "   - concise：简洁压缩改写",
            "   - reordered：语序调整改写",
            "   - multi_clause_rewrite：多分句重组改写",
            "   - implicit_context_rewrite：更自然、更间接的提问方式",
            "   - mixed：混合型改写",
            "6. 不要回答问题，不要解释，只输出 JSON 数组。",
            "7. 每条样本只保留 1 条最终改写。",
            "8. 输出字段必须严格包含：sample_id、original_question_id、original_question、rewritten_question、rewrite_type、rewrite_source。",
            "9. rewrite_source 固定填写为 codex 或 chatgpt_web。",
            "10. 如果原题已经很口语化，也不要照抄原句，应适当改变结构和说法。",
            "",
            "输出 JSON 示例：",
            "```json",
            json.dumps(example_payload, ensure_ascii=False, indent=2),
            "```",
            "",
            "待改写样本：",
            "```json",
            json.dumps(payload, ensure_ascii=False, indent=2),
            "```",
            "",
        ]
    )


def main() -> None:
    args = parse_args()
    eval_path = Path(args.eval_set)
    if not eval_path.is_absolute():
        eval_path = eval_path.resolve()
    rows = load_jsonl(eval_path)
    if not rows:
        raise RuntimeError(f"empty eval set: {eval_path}")

    dataset_tag = args.dataset_tag.strip() or eval_path.stem
    out_dir = exp_path("outputs", "rewrite_batches", dataset_tag)
    out_dir.mkdir(parents=True, exist_ok=True)

    batch_size = max(1, int(args.batch_size))
    total_batches = int(math.ceil(len(rows) / batch_size))
    print(f"[START] 导出改写批次 | dataset={dataset_tag} | samples={len(rows)} | batch_size={batch_size} | total_batches={total_batches}")

    batch_rows_for_report: List[List[Any]] = []
    for batch_idx in range(total_batches):
        start = batch_idx * batch_size
        end = min(len(rows), start + batch_size)
        batch_rows = rows[start:end]
        batch_no = batch_idx + 1
        batch_name = f"batch_{batch_no:03d}"
        input_path = out_dir / f"{batch_name}_input.json"
        prompt_path = out_dir / f"{batch_name}_prompt.md"
        template_path = out_dir / f"{batch_name}_response_template.json"

        input_payload = [
            {
                "sample_id": row["sample_id"],
                "original_question_id": row["question_id"],
                "original_question": row["question"],
                "answers": row.get("answers", []),
                "answer_count": row.get("answer_count", 0),
            }
            for row in batch_rows
        ]

        response_template = [
            {
                "sample_id": row["sample_id"],
                "original_question_id": row["question_id"],
                "original_question": row["question"],
                "rewritten_question": "",
                "rewrite_type": "",
                "rewrite_source": "",
            }
            for row in batch_rows
        ]

        save_json(input_path, input_payload)
        save_text(prompt_path, build_prompt(batch_rows, batch_no, total_batches))
        save_json(template_path, response_template)

        batch_rows_for_report.append([batch_name, len(batch_rows), input_path.name, prompt_path.name, template_path.name])
        print(f"[BATCH] {batch_name} | samples={len(batch_rows)} | start={start} | end={end - 1}")

    report = "\n".join(
        [
            f"# 改写批次导出报告：{dataset_tag}",
            "",
            f"- 输入测试集：`{eval_path}`",
            f"- 样本总数：{len(rows)}",
            f"- 批大小：{batch_size}",
            f"- 批次数量：{total_batches}",
            "",
            "## 输出文件",
            "",
            markdown_table(
                ["批次", "样本数", "输入文件", "提示词文件", "响应模板文件"],
                batch_rows_for_report,
            ),
            "",
            "## 推荐人工工作流",
            "",
            "1. 打开每个 `batch_XXX_prompt.md`。",
            "2. 复制到 Codex 或网页版 ChatGPT。",
            "3. 将模型返回的 JSON 结果保存到 `outputs/rewrite_results/raw/` 对应子目录下。",
            "4. 后续运行 `09_validate_rewrite_results.py` 做规则校验。",
            "",
        ]
    )
    save_text(exp_path("reports", f"rewrite_batch_export_{dataset_tag}.md"), report)
    print(f"[DONE] 已导出改写批次：{out_dir}")


if __name__ == "__main__":
    main()
