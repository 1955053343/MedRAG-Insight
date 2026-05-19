from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SAMPLE_SCRIPT = PROJECT_ROOT / "data" / "test" / "chunk_test" / "sample_mini_corpus.py"
BUILD_SCRIPT = PROJECT_ROOT / "data" / "test" / "chunk_test" / "build_chunk_experiment_kb.py"
EVAL_SCRIPT = PROJECT_ROOT / "data" / "test" / "chunk_test" / "eval_rag_medqa_chunk_runner.py"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a 1200-per-file mid corpus and compare row-based vs row-window 384/32."
    )
    parser.add_argument("--per-file", type=int, default=1200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--sample-output-dir",
        default="data/test/chunk_test/mid_corpus_1200",
        help="Directory for sampled mid corpus csv files.",
    )
    parser.add_argument("--row-kb-name", default="test2_mid1200_row")
    parser.add_argument("--rowwin-kb-name", default="test2_mid1200_rowwin_384_32")
    parser.add_argument("--max-samples", type=int, default=50)
    parser.add_argument("--sample-offset", type=int, default=0)
    parser.add_argument("--retrieval-mode", default="hybrid", choices=["dense", "hybrid", "hybrid_graph"])
    parser.add_argument("--top-k", type=int, default=6)
    parser.add_argument("--score-threshold", type=float, default=0.5)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--sleep-seconds", type=float, default=0.0)
    parser.add_argument("--skip-sample", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--skip-build", action=argparse.BooleanOptionalAction, default=False)
    return parser.parse_args()


def run_command(command: list[str]) -> None:
    print(f"[RUN] {' '.join(command)}")
    subprocess.run(command, check=True, cwd=PROJECT_ROOT)


def main() -> None:
    args = parse_args()
    sample_output_dir = Path(args.sample_output_dir)

    if not args.skip_sample:
        run_command(
            [
                sys.executable,
                str(SAMPLE_SCRIPT),
                "--per-file",
                str(args.per_file),
                "--seed",
                str(args.seed),
                "--output-dir",
                str(sample_output_dir),
            ]
        )

    if not args.skip_build:
        run_command(
            [
                sys.executable,
                str(BUILD_SCRIPT),
                "--input-dir",
                str(sample_output_dir),
                "--kb-name",
                args.row_kb_name,
                "--strategy",
                "row",
            ]
        )
        run_command(
            [
                sys.executable,
                str(BUILD_SCRIPT),
                "--input-dir",
                str(sample_output_dir),
                "--kb-name",
                args.rowwin_kb_name,
                "--strategy",
                "row_window",
                "--chunk-size",
                "384",
                "--chunk-overlap",
                "32",
            ]
        )

    common_eval_args = [
        "--max-samples",
        str(args.max_samples),
        "--sample-offset",
        str(args.sample_offset),
        "--retrieval-mode",
        args.retrieval_mode,
        "--top-k",
        str(args.top_k),
        "--score-threshold",
        str(args.score_threshold),
        "--timeout",
        str(args.timeout),
        "--sleep-seconds",
        str(args.sleep_seconds),
    ]

    run_command(
        [
            sys.executable,
            str(EVAL_SCRIPT),
            "--kb-name",
            args.row_kb_name,
            *common_eval_args,
        ]
    )
    run_command(
        [
            sys.executable,
            str(EVAL_SCRIPT),
            "--kb-name",
            args.rowwin_kb_name,
            *common_eval_args,
        ]
    )


if __name__ == "__main__":
    main()
