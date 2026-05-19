from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BUILD_SCRIPT = PROJECT_ROOT / "data" / "test" / "chunk_test" / "build_chunk_experiment_kb.py"
EVAL_SCRIPT = PROJECT_ROOT / "data" / "test" / "chunk_test" / "eval_rag_medqa_chunk_runner.py"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a focused chunk experiment grid on isolated chunk_test knowledge bases."
    )
    parser.add_argument(
        "--configs",
        nargs="+",
        default=["512:64", "384:32"],
        help="Chunk configs in chunk_size:chunk_overlap format.",
    )
    parser.add_argument("--kb-prefix", default="test2_chunk_rowwin")
    parser.add_argument("--max-samples", type=int, default=50)
    parser.add_argument("--sample-offset", type=int, default=0)
    parser.add_argument("--retrieval-mode", default="hybrid", choices=["dense", "hybrid", "hybrid_graph"])
    parser.add_argument("--top-k", type=int, default=6)
    parser.add_argument("--score-threshold", type=float, default=0.5)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--sleep-seconds", type=float, default=0.0)
    parser.add_argument("--skip-build", action=argparse.BooleanOptionalAction, default=False)
    return parser.parse_args()


def parse_config(config: str) -> tuple[int, int]:
    try:
        chunk_size_str, chunk_overlap_str = config.split(":", 1)
        return int(chunk_size_str), int(chunk_overlap_str)
    except Exception as exc:
        raise ValueError(f"invalid config '{config}', expected chunk_size:chunk_overlap") from exc


def run_command(command: list[str]) -> None:
    print(f"[RUN] {' '.join(command)}")
    subprocess.run(command, check=True, cwd=PROJECT_ROOT)


def main() -> None:
    args = parse_args()
    for config in args.configs:
        chunk_size, chunk_overlap = parse_config(config)
        kb_name = f"{args.kb_prefix}_{chunk_size}_{chunk_overlap}"
        if not args.skip_build:
            run_command(
                [
                    sys.executable,
                    str(BUILD_SCRIPT),
                    "--kb-name",
                    kb_name,
                    "--strategy",
                    "row_window",
                    "--chunk-size",
                    str(chunk_size),
                    "--chunk-overlap",
                    str(chunk_overlap),
                ]
            )
        run_command(
            [
                sys.executable,
                str(EVAL_SCRIPT),
                "--kb-name",
                kb_name,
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
        )


if __name__ == "__main__":
    main()
