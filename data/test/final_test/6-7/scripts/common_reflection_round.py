# -*- coding: utf-8 -*-
"""
脚本用途：
本文件用于第 6.7 节“固定轮数自反思实验”的公共工具函数，统一管理路径、测试集选择、
结果读写、进度输出、自动指标与 Judge 结果相关的通用能力。

输入文件：
- data/test/final_test/6-4/outputs/reflection_eval_set_debug_20.jsonl
- data/test/final_test/6-4/outputs/reflection_eval_set_200.jsonl
- data/test/final_test/6-7/outputs/reflection_round/* 下的实验结果

输出文件：
- 由调用脚本决定；本文件自身不直接产出实验报告

是否调用大语言模型：
- 不调用

是否调用图谱：
- 不调用

是否高成本：
- 否

是否会改变系统状态：
- 不会；仅在 6-7 目录下读写分析结果
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
EXP_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_ROOT.parents[3]

FINAL_64_ROOT = PROJECT_ROOT / "data" / "test" / "final_test" / "6-4"
FINAL_66_SCRIPTS = PROJECT_ROOT / "data" / "test" / "final_test" / "6-6" / "scripts"
FINAL_64_SCRIPTS = PROJECT_ROOT / "data" / "test" / "final_test" / "6-4" / "scripts"

for path in (PROJECT_ROOT, FINAL_66_SCRIPTS, FINAL_64_SCRIPTS):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from common_answer_quality import (  # type: ignore  # noqa: E402
    EmbeddingSimilarityScorer,
    ProgressLogger,
    char_f1,
    choose_eval_set as choose_answer_quality_eval_set,
    clean_answer_text,
    count_reflection_rewrites,
    detect_group_names,
    ensure_dir,
    extract_gold_question_id,
    extract_query,
    extract_reference_answers,
    extract_sample_id,
    json_fallback,
    latest_subdir,
    load_eval_rows,
    load_json,
    load_jsonl,
    markdown_table,
    mean_or_zero,
    normalize_match_text,
    now_str,
    parse_chat_output,
    percentile,
    resolve_latest_answer_quality_run,
    rouge_l_char_f1,
    save_csv,
    save_json,
    save_jsonl,
    save_text,
    safe_float,
    shorten,
)
from common_reflection import (  # type: ignore  # noqa: E402
    actual_score_range,
    build_source_row_mapping,
    build_top_k_results,
    compute_hit_metrics,
    read_question_rows,
    build_question_lookup,
)


DEFAULT_DEBUG_SET = FINAL_64_ROOT / "outputs" / "reflection_eval_set_debug_20.jsonl"
DEFAULT_FORMAL_SET = FINAL_64_ROOT / "outputs" / "reflection_eval_set_200.jsonl"


@dataclass
class ReflectionRoundGroupSpec:
    name: str
    forced_rounds: int
    retrieval_mode: str = "hybrid"
    enable_graph: bool = False
    enable_rerank: bool = False


def build_group_specs() -> Dict[str, ReflectionRoundGroupSpec]:
    return {
        "reflect_r3": ReflectionRoundGroupSpec(name="reflect_r3", forced_rounds=3),
    }


def choose_reflection_round_eval_set() -> Tuple[Path, Path]:
    if DEFAULT_DEBUG_SET.exists():
        formal = DEFAULT_FORMAL_SET if DEFAULT_FORMAL_SET.exists() else DEFAULT_DEBUG_SET
        return DEFAULT_DEBUG_SET, formal
    formal, debug = choose_answer_quality_eval_set()
    debug_path = debug or formal
    return debug_path, formal


def resolve_latest_reflection_round_run(run_dir: Optional[str] = None) -> Path:
    if run_dir:
        path = Path(run_dir)
        if not path.is_absolute():
            path = PROJECT_ROOT / run_dir
        return path
    latest = latest_subdir(EXP_ROOT / "outputs" / "reflection_round")
    if latest is None:
        raise FileNotFoundError("未找到 6-7 reflection_round 输出目录。")
    return latest
