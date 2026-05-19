from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path
from typing import List

PROJECT_ROOT = Path(__file__).resolve().parents[3]



# **你现在直接这样跑**
#
# 1. 先做 mini 语料：
# ```bash
# python data/test/chunk_test/sample_mini_corpus.py --per-file 400 --seed 42
# ```
#
# 2. 构建 row-based 实验 KB：
# ```bash
# python data/test/chunk_test/build_chunk_experiment_kb.py --kb-name test2_chunk_row --strategy row
# ```
#
# 3. 评测 row-based：
# ```bash
# python data/test/chunk_test/eval_rag_medqa_chunk_runner.py --kb-name test2_chunk_row --max-samples 20 --sample-offset 0 --retrieval-mode hybrid
# ```
#
# 4. 构建 row-window 384/64：
# ```bash
# python data/test/chunk_test/build_chunk_experiment_kb.py --kb-name test2_chunk_rowwin_384_64 --strategy row_window --chunk-size 384 --chunk-overlap 64
# ```
#
# 5. 评测 row-window 384/64：
# ```bash
# python data/test/chunk_test/eval_rag_medqa_chunk_runner.py --kb-name test2_chunk_rowwin_384_64 --max-samples 20 --sample-offset 0 --retrieval-mode hybrid
# ```
#
# 如果你愿意，建议你再补一组：
# ```bash
# python data/test/chunk_test/build_chunk_experiment_kb.py --kb-name test2_chunk_rowwin_256_32 --strategy row_window --chunk-size 256 --chunk-overlap 32
# python data/test/chunk_test/eval_rag_medqa_chunk_runner.py --kb-name test2_chunk_rowwin_256_32 --max-samples 20 --sample-offset 0 --retrieval-mode hybrid
# ```
#
# 你先跑 `sample_mini_corpus.py`，如果还有报错，把输出贴给我，我继续处理。
def resolve_path(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else PROJECT_ROOT / path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a stratified mini corpus for chunk experiments."
    )
    parser.add_argument(
        "--input-dir",
        default="data/knowledge_base/test2/content",
        help="Directory containing source CSV files.",
    )
    parser.add_argument(
        "--glob",
        default="part_*.csv",
        help="Glob pattern for CSV files under input-dir.",
    )
    parser.add_argument(
        "--output-dir",
        default="data/test/chunk_test/mini_corpus",
        help="Directory where sampled CSVs and manifest will be written.",
    )
    parser.add_argument(
        "--per-file",
        type=int,
        default=400,
        help="Number of rows to sample from each CSV file.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducible sampling.",
    )
    return parser.parse_args()


def read_csv_rows(path: Path) -> List[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader)


def write_csv_rows(path: Path, rows: List[dict], fieldnames: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    args = parse_args()
    input_dir = resolve_path(args.input_dir)
    output_dir = resolve_path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(args.seed)
    csv_files = sorted(input_dir.glob(args.glob))
    if not csv_files:
        raise FileNotFoundError(f"no csv files matched: {input_dir / args.glob}")

    manifest = {
        "input_dir": str(input_dir),
        "glob": args.glob,
        "seed": int(args.seed),
        "per_file": int(args.per_file),
        "files": [],
    }

    for csv_path in csv_files:
        rows = read_csv_rows(csv_path)
        if not rows:
            continue
        sample_n = min(int(args.per_file), len(rows))
        picked = sorted(rng.sample(range(len(rows)), sample_n))
        sampled_rows = [rows[i] for i in picked]
        out_path = output_dir / csv_path.name
        write_csv_rows(out_path, sampled_rows, list(rows[0].keys()))
        manifest["files"].append(
            {
                "source_file": csv_path.name,
                "output_file": out_path.name,
                "source_rows": len(rows),
                "sample_rows": sample_n,
                "sampled_indices_preview": picked[:20],
            }
        )
        print(
            f"[OK] {csv_path.name}: source_rows={len(rows)} sample_rows={sample_n} -> {out_path}"
        )

    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] manifest={manifest_path}")


if __name__ == "__main__":
    main()
