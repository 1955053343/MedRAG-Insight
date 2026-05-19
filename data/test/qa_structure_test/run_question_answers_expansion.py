from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BUILD_SCRIPT = PROJECT_ROOT / "data" / "test" / "qa_structure_test" / "build_question_answer_expansion_kb.py"
EVAL_SCRIPT = PROJECT_ROOT / "data" / "test" / "qa_structure_test" / "eval_medqa_question_answers_expansion.py"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build and evaluate the question + answers expansion experiment."
    )
    parser.add_argument("--kb-name", default="test2_qa_question")
    parser.add_argument("--max-samples", type=int, default=50)
    parser.add_argument("--sample-offset", type=int, default=0)
    parser.add_argument("--skip-build", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--timeout", type=float, default=180.0)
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
        ]
    )


if __name__ == "__main__":
    main()
