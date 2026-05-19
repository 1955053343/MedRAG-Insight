from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BUILD_SCRIPT = PROJECT_ROOT / "data" / "test" / "qa_structure_test" / "build_pure_question_expansion_kb.py"
EVAL_SCRIPT = PROJECT_ROOT / "data" / "test" / "qa_structure_test" / "eval_medqa_question_answers_expansion.py"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build and evaluate the pure-question question + answers expansion experiment."
    )
    parser.add_argument("--kb-name", default="test2_qa_question_only")
    parser.add_argument("--max-samples", type=int, default=50)
    parser.add_argument("--sample-offset", type=int, default=0)
    parser.add_argument("--skip-build", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--model", default="")
    parser.add_argument("--temperature", type=float, default=0.1)
    parser.add_argument("--max-tokens", type=int, default=128)
    parser.add_argument(
        "--retrieval-mode",
        default="hybrid",
        choices=["dense", "hybrid", "hybrid_graph"],
    )
    parser.add_argument("--question-top-k", type=int, default=5)
    parser.add_argument("--candidate-k", type=int, default=20)
    parser.add_argument("--score-threshold", type=float, default=0.5)
    parser.add_argument("--expand-top-questions", type=int, default=3)
    parser.add_argument("--answers-per-question", type=int, default=2)
    parser.add_argument("--answer-max-chars", type=int, default=220)
    parser.add_argument("--context-max-chars", type=int, default=2200)
    return parser.parse_args()


def run_command(command: list[str]) -> None:
    print(f"[RUN] {' '.join(command)}")
    subprocess.run(command, check=True, cwd=PROJECT_ROOT)


def main() -> None:
    args = parse_args()
    if not args.skip_build:
        run_command([sys.executable, str(BUILD_SCRIPT), "--kb-name", args.kb_name])
    run_command(
        [
            sys.executable,
            str(EVAL_SCRIPT),
            "--kb-name",
            args.kb_name,
            "--answer-index",
            f"data/test/qa_structure_test/index/{args.kb_name}.answers.pkl",
            "--max-samples",
            str(args.max_samples),
            "--sample-offset",
            str(args.sample_offset),
            "--timeout",
            str(args.timeout),
            "--temperature",
            str(args.temperature),
            "--max-tokens",
            str(args.max_tokens),
            "--retrieval-mode",
            args.retrieval_mode,
            "--question-top-k",
            str(args.question_top_k),
            "--candidate-k",
            str(args.candidate_k),
            "--score-threshold",
            str(args.score_threshold),
            "--expand-top-questions",
            str(args.expand_top_questions),
            "--answers-per-question",
            str(args.answers_per_question),
            "--answer-max-chars",
            str(args.answer_max_chars),
            "--context-max-chars",
            str(args.context_max_chars),
        ]
        + (["--model", args.model] if args.model else [])
    )


if __name__ == "__main__":
    main()
