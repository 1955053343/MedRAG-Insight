from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BASELINE_SCRIPT = PROJECT_ROOT / "data" / "test" / "eval_rag_medqa_baseline.py"
PREVIEW_SCRIPT = PROJECT_ROOT / "data" / "test" / "qa_structure_test" / "run_question_answers_expansion.py"
PURE_SCRIPT = PROJECT_ROOT / "data" / "test" / "qa_structure_test" / "run_pure_question_answers_expansion.py"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a three-way comparison: test2 baseline vs question+preview vs pure-question expansion."
    )
    parser.add_argument("--max-samples", type=int, default=50)
    parser.add_argument("--sample-offset", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--skip-build-preview", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--skip-build-pure", action=argparse.BooleanOptionalAction, default=False)
    return parser.parse_args()


def run_command(command: list[str]) -> None:
    print(f"[RUN] {' '.join(command)}")
    subprocess.run(command, check=True, cwd=PROJECT_ROOT)


def main() -> None:
    args = parse_args()
    run_command(
        [
            sys.executable,
            str(BASELINE_SCRIPT),
            "--kb-name",
            "test2",
            "--retrieval-mode",
            "hybrid",
            "--max-samples",
            str(args.max_samples),
            "--sample-offset",
            str(args.sample_offset),
            "--timeout",
            str(args.timeout),
        ]
    )
    preview_cmd = [
        sys.executable,
        str(PREVIEW_SCRIPT),
        "--kb-name",
        "test2_qa_question",
        "--max-samples",
        str(args.max_samples),
        "--sample-offset",
        str(args.sample_offset),
        "--timeout",
        str(args.timeout),
    ]
    if args.skip_build_preview:
        preview_cmd.append("--skip-build")
    run_command(preview_cmd)

    pure_cmd = [
        sys.executable,
        str(PURE_SCRIPT),
        "--kb-name",
        "test2_qa_question_only",
        "--max-samples",
        str(args.max_samples),
        "--sample-offset",
        str(args.sample_offset),
        "--timeout",
        str(args.timeout),
    ]
    if args.skip_build_pure:
        pure_cmd.append("--skip-build")
    run_command(pure_cmd)


if __name__ == "__main__":
    main()
