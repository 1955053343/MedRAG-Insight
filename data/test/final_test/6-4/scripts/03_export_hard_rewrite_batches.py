# -*- coding: utf-8 -*-
"""
本脚本用于导出 6.4 hard_rewrite 高难改写批次文件，供 Codex 或网页版 ChatGPT 逐批改写医疗问题。
输入文件：data/test/final_test/6-4/outputs/hard_rewrite_seed_140.jsonl。
输出文件：outputs/rewrite_batches/hard_rewrite_seed_140/batch_XXX_input.json、batch_XXX_prompt.md、batch_XXX_response_template.json，以及 reports/hard_rewrite_batch_export_report.md。
是否调用大模型：不会。脚本只生成待改写批次与 prompt。
是否会改变知识库或向量库状态：不会。
运行风险：低风险；只在 6-4 目录下生成批次文件。
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Sequence


SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_text(path: Path, content: str) -> None:
    ensure_dir(path.parent)
    path.write_text(content, encoding="utf-8")


def save_json(path: Path, payload: Any) -> None:
    ensure_dir(path.parent)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export hard rewrite batches for 6.4.")
    parser.add_argument(
        "--seed-set",
        default=str(EXP_ROOT / "outputs" / "hard_rewrite_seed_140.jsonl"),
    )
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--dataset-tag", default="hard_rewrite_seed_140")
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
            "original_question": "原始医疗问题文本",
            "rewritten_question": "更自然、更隐含、更难检索但语义不变的改写问题",
            "rewrite_type": "mixed_hard",
            "rewrite_source": "codex",
        }
    ]
    return "\n".join(
        [
            f"# 6.4 hard_rewrite 高难改写任务（批次 {batch_id}/{total_batches}）",
            "",
            "请将下面的医疗问题逐条改写，目标是生成比 6.3 更难的检索表达变体，但必须保持医学语义严格不变。",
            "",
            "要求如下：",
            "1. 不新增疾病、症状、检查、药物、年龄、性别、孕周、病程等任何医学事实；",
            "2. 不删除核心症状、病史线索和真正的提问目标；",
            "3. 与一般轻度改写相比，本次应明显提高表达复杂度：",
            "   - 尽量改变原句的词序和分句结构；",
            "   - 可以把原本直接提问改成更自然、更间接、更接近日常叙述的问法；",
            "   - 可以把症状、背景、担忧点重新组织为不同叙述顺序；",
            "   - 可以合并、拆分或重组从句，但不能改变含义；",
            "4. 不要把问题改写成答案，不要加入治疗建议，不要解释原因；",
            "5. 每条样本只输出 1 条最终改写；",
            "6. rewrite_type 推荐使用以下类型之一：",
            "   - hard_semantic_paraphrase",
            "   - multi_clause_rewrite",
            "   - implicit_context_rewrite",
            "   - mixed_hard",
            "7. rewrite_source 固定填写 codex 或 chatgpt_web；",
            "8. 输出必须是 JSON 数组，且每条记录严格包含：sample_id、original_question_id、original_question、rewritten_question、rewrite_type、rewrite_source。",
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
    seed_set_path = Path(args.seed_set)
    if not seed_set_path.is_absolute():
        seed_set_path = PROJECT_ROOT / seed_set_path

    rows = load_jsonl(seed_set_path)
    if not rows:
        raise RuntimeError(f"empty seed set: {seed_set_path}")

    dataset_tag = args.dataset_tag.strip() or seed_set_path.stem
    out_dir = EXP_ROOT / "outputs" / "rewrite_batches" / dataset_tag
    ensure_dir(out_dir)

    batch_size = max(1, int(args.batch_size))
    total_batches = int(math.ceil(len(rows) / batch_size))
    print(
        f"[START] 导出 6.4 hard_rewrite 批次 | dataset={dataset_tag} | "
        f"samples={len(rows)} | batch_size={batch_size} | total_batches={total_batches}"
    )

    report_rows: List[List[Any]] = []
    for batch_idx in range(total_batches):
        start = batch_idx * batch_size
        end = min(len(rows), start + batch_size)
        batch_rows = rows[start:end]
        batch_no = batch_idx + 1
        batch_name = f"batch_{batch_no:03d}"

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

        input_path = out_dir / f"{batch_name}_input.json"
        prompt_path = out_dir / f"{batch_name}_prompt.md"
        template_path = out_dir / f"{batch_name}_response_template.json"

        save_json(input_path, input_payload)
        save_text(prompt_path, build_prompt(batch_rows, batch_no, total_batches))
        save_json(template_path, response_template)
        report_rows.append([batch_name, len(batch_rows), input_path.name, prompt_path.name, template_path.name])

        print(f"[BATCH] {batch_name} | samples={len(batch_rows)} | start={start} | end={end - 1}")

    report = "\n".join(
        [
            "# 6.4 hard_rewrite 高难改写批次导出报告",
            "",
            f"- 输入候选集：`{seed_set_path}`",
            f"- 总样本数：{len(rows)}",
            f"- 批大小：{batch_size}",
            f"- 批次数：{total_batches}",
            "",
            "## 输出文件",
            "",
            markdown_table(
                ["批次", "样本数", "输入文件", "Prompt 文件", "响应模板文件"],
                report_rows,
            ),
            "",
            "## 工作建议",
            "",
            "1. 每次打开一个 `batch_XXX_prompt.md`；",
            "2. 将内容发给 Codex 或网页版 ChatGPT；",
            "3. 将返回 JSON 保存到 `data/test/final_test/6-4/outputs/rewrite_results/raw/` 对应目录；",
            "4. 后续再补 6.4 的校验与最终组装脚本。",
            "",
        ]
    )
    save_text(EXP_ROOT / "reports" / "hard_rewrite_batch_export_report.md", report)
    print(f"[DONE] 6.4 hard_rewrite 批次已导出：{out_dir}")


if __name__ == "__main__":
    main()
