from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def resolve_path(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else PROJECT_ROOT / path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run MEDQA eval for chunk experiments with outputs isolated under chunk_test."
    )
    parser.add_argument("--input-file", default="data/test/medqa_sample_200.jsonl")
    parser.add_argument("--output-dir", default="data/test/chunk_test/eval_outputs")
    parser.add_argument("--api-base", default="http://127.0.0.1:7861")
    parser.add_argument("--endpoint", default="/chat/kb_chat")
    parser.add_argument("--kb-name", default="test2")
    parser.add_argument("--model", default="")
    parser.add_argument("--max-samples", type=int, default=20)
    parser.add_argument("--sample-offset", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--sleep-seconds", type=float, default=0.0)
    parser.add_argument("--stream", action="store_true")
    parser.add_argument("--temperature", type=float, default=0.1)
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--top-k", type=int, default=6)
    parser.add_argument("--score-threshold", type=float, default=0.5)
    parser.add_argument(
        "--retrieval-mode",
        default="hybrid",
        choices=["dense", "hybrid", "hybrid_graph"],
    )
    parser.add_argument("--candidate-k", type=int, default=None)
    parser.add_argument("--enable-graph", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--graph-hops", type=int, default=2)
    parser.add_argument("--graph-context-in-prompt", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--graph-context-max-chars", type=int, default=1800)
    parser.add_argument("--enable-rerank", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--rerank-top-n", type=int, default=None)
    parser.add_argument("--reranker-model", default="")
    parser.add_argument("--reranker-max-length", type=int, default=512)
    parser.add_argument("--rerank-doc-max-chars", type=int, default=None)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    base_script = Path(__file__).resolve().parents[1] / "eval_rag_medqa.py"
    if not base_script.exists():
        raise FileNotFoundError(f"base eval script not found: {base_script}")

    command = [
        sys.executable,
        str(base_script),
        "--input-file",
        str(resolve_path(args.input_file)),
        "--output-dir",
        str(resolve_path(args.output_dir)),
        "--api-base",
        args.api_base,
        "--endpoint",
        args.endpoint,
        "--kb-name",
        args.kb_name,
        "--max-samples",
        str(args.max_samples),
        "--sample-offset",
        str(args.sample_offset),
        "--timeout",
        str(args.timeout),
        "--sleep-seconds",
        str(args.sleep_seconds),
        "--temperature",
        str(args.temperature),
        "--max-tokens",
        str(args.max_tokens),
        "--top-k",
        str(args.top_k),
        "--score-threshold",
        str(args.score_threshold),
        "--retrieval-mode",
        args.retrieval_mode,
    ]

    if args.model:
        command.extend(["--model", args.model])
    if args.stream:
        command.append("--stream")
    if args.candidate_k is not None:
        command.extend(["--candidate-k", str(args.candidate_k)])
    command.append("--enable-graph" if args.enable_graph else "--no-enable-graph")
    command.extend(["--graph-hops", str(args.graph_hops)])
    command.append(
        "--graph-context-in-prompt"
        if args.graph_context_in_prompt
        else "--no-graph-context-in-prompt"
    )
    command.extend(["--graph-context-max-chars", str(args.graph_context_max_chars)])
    command.append("--enable-rerank" if args.enable_rerank else "--no-enable-rerank")
    if args.rerank_top_n is not None:
        command.extend(["--rerank-top-n", str(args.rerank_top_n)])
    if args.reranker_model:
        command.extend(["--reranker-model", args.reranker_model])
    if args.reranker_max_length is not None:
        command.extend(["--reranker-max-length", str(args.reranker_max_length)])
    if args.rerank_doc_max_chars is not None:
        command.extend(["--rerank-doc-max-chars", str(args.rerank_doc_max_chars)])

    print("[INFO] Running chunk experiment eval")
    print(f"[INFO] output_dir={args.output_dir}")
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
