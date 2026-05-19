from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[4]

DEFAULT_CBLUE_ROOT = PROJECT_ROOT / "models" / "medical_ie" / "datasets" / "CBLUE-main" / "CBLUE-main"
DEFAULT_CBLUE_DATA_ROOT = DEFAULT_CBLUE_ROOT / "CBLUEDatasets"
DEFAULT_CMEIE_DIR = DEFAULT_CBLUE_DATA_ROOT / "CMeIE"
DEFAULT_MODEL_DIR = PROJECT_ROOT / "models" / "medical_ie" / "base"
DEFAULT_MODEL_NAME = "medbert-kd-chinese"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "models" / "medical_ie" / "relation" / "finetuned"
DEFAULT_RESULT_OUTPUT_DIR = PROJECT_ROOT / "models" / "medical_ie" / "relation" / "result_output"


def _resolve_cmeie_schema_path(data_root: Path) -> Path:
    cmeie_dir = data_root / "CMeIE"
    for candidate in ("53_schemas.json", "53_schema.jsonl", "schema.json"):
        path = cmeie_dir / candidate
        if path.exists():
            return path
    return cmeie_dir / "53_schemas.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train the stage-2 CMeIE relation extraction model with local CBLUE code and MedBERT."
    )
    parser.add_argument("--cblue-root", default=str(DEFAULT_CBLUE_ROOT), help="Path to CBLUE repo root")
    parser.add_argument("--data-root", default=str(DEFAULT_CBLUE_DATA_ROOT), help="Path to CBLUEDatasets root")
    parser.add_argument("--model-dir", default=str(DEFAULT_MODEL_DIR), help="Parent dir of base models")
    parser.add_argument("--model-name", default=DEFAULT_MODEL_NAME, help="Base model folder name")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Training output root dir")
    parser.add_argument(
        "--result-output-dir",
        default=str(DEFAULT_RESULT_OUTPUT_DIR),
        help="Prediction/result output root dir",
    )
    parser.add_argument("--max-length", type=int, default=256)
    parser.add_argument("--train-batch-size", type=int, default=16)
    parser.add_argument("--eval-batch-size", type=int, default=32)
    parser.add_argument("--learning-rate", type=float, default=3e-5)
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--warmup-proportion", type=float, default=0.1)
    parser.add_argument("--earlystop-patience", type=int, default=3)
    parser.add_argument("--logging-steps", type=int, default=50)
    parser.add_argument("--save-steps", type=int, default=200)
    parser.add_argument("--seed", type=int, default=2021)
    return parser.parse_args()


def validate_inputs(args: argparse.Namespace) -> None:
    cblue_root = Path(args.cblue_root)
    data_root = Path(args.data_root)
    model_root = Path(args.model_dir)
    required_paths = {
        "cblue_root": cblue_root,
        "run_ie.py": cblue_root / "baselines" / "run_ie.py",
        "CMeIE_train.json": data_root / "CMeIE" / "CMeIE_train.json",
        "CMeIE_dev.json": data_root / "CMeIE" / "CMeIE_dev.json",
        "schema": _resolve_cmeie_schema_path(data_root),
        "base_model": model_root / args.model_name,
    }
    missing = [f"{name}={path}" for name, path in required_paths.items() if not path.exists()]
    if missing:
        raise FileNotFoundError(
            "Missing required paths for stage-2 training:\n- "
            + "\n- ".join(missing)
            + "\n\n请先把 CBLUEDatasets 里的 CMeIE 数据放到默认结构下，或通过参数改路径。"
        )


def main() -> int:
    args = parse_args()
    validate_inputs(args)

    cblue_root = Path(args.cblue_root).resolve()
    output_dir = Path(args.output_dir).resolve()
    result_output_dir = Path(args.result_output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    result_output_dir.mkdir(parents=True, exist_ok=True)

    command = [
        sys.executable,
        str((cblue_root / "baselines" / "run_ie.py").resolve()),
        f"--data_dir={Path(args.data_root).resolve()}",
        "--model_type=bert",
        f"--model_dir={Path(args.model_dir).resolve()}",
        f"--model_name={args.model_name}",
        "--task_name=ie",
        f"--output_dir={output_dir}",
        f"--result_output_dir={result_output_dir}",
        "--do_train",
        f"--max_length={int(args.max_length)}",
        f"--train_batch_size={int(args.train_batch_size)}",
        f"--eval_batch_size={int(args.eval_batch_size)}",
        f"--learning_rate={float(args.learning_rate)}",
        f"--epochs={int(args.epochs)}",
        f"--warmup_proportion={float(args.warmup_proportion)}",
        f"--earlystop_patience={int(args.earlystop_patience)}",
        f"--logging_steps={int(args.logging_steps)}",
        f"--save_steps={int(args.save_steps)}",
        f"--seed={int(args.seed)}",
    ]

    print("[stage-2] training CMeIE relation model...")
    print(f"[stage-2] cblue_root={cblue_root}")
    print(f"[stage-2] data_root={Path(args.data_root).resolve()}")
    print(f"[stage-2] base_model={Path(args.model_dir).resolve() / args.model_name}")
    print(f"[stage-2] output_dir={output_dir}")
    print("[stage-2] final model dir will be:")
    print(f"[stage-2]   {output_dir / 'ie' / args.model_name}")

    completed = subprocess.run(command, cwd=str(cblue_root))
    if completed.returncode != 0:
        print(f"[stage-2] training failed with exit code {completed.returncode}")
        return int(completed.returncode)

    print("[stage-2] training complete.")
    print(f"[stage-2] use this relation model dir for graph build:")
    print(f"[stage-2]   {output_dir / 'ie' / args.model_name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
