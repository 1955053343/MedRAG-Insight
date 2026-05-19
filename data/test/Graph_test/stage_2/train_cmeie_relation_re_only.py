from __future__ import annotations

import argparse
import sys
from pathlib import Path
from types import SimpleNamespace


PROJECT_ROOT = Path(__file__).resolve().parents[4]
CBLUE_ROOT = PROJECT_ROOT / "models" / "medical_ie" / "datasets" / "CBLUE-main" / "CBLUE-main"
if str(CBLUE_ROOT) not in sys.path:
    sys.path.insert(0, str(CBLUE_ROOT))

from baselines.run_ie import MODEL_CLASS  # noqa: E402
from cblue.data import REDataProcessor, REDataset  # noqa: E402
from cblue.models import REModel  # noqa: E402
from cblue.trainer import RETrainer  # noqa: E402
from cblue.utils import init_logger, seed_everything  # noqa: E402


DEFAULT_DATA_ROOT = CBLUE_ROOT / "CBLUEDatasets"
DEFAULT_MODEL_DIR = PROJECT_ROOT / "models" / "medical_ie" / "base"
DEFAULT_MODEL_NAME = "medbert-kd-chinese"
DEFAULT_OUTPUT_ROOT = PROJECT_ROOT / "models" / "medical_ie" / "relation" / "finetuned"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Continue only the RE stage for CMeIE.")
    parser.add_argument("--data-root", default=str(DEFAULT_DATA_ROOT))
    parser.add_argument("--model-dir", default=str(DEFAULT_MODEL_DIR))
    parser.add_argument("--model-name", default=DEFAULT_MODEL_NAME)
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    parser.add_argument("--max-length", type=int, default=128)
    parser.add_argument("--train-batch-size", type=int, default=16)
    parser.add_argument("--eval-batch-size", type=int, default=32)
    parser.add_argument("--learning-rate", type=float, default=3e-5)
    parser.add_argument("--epochs", type=int, default=4)
    parser.add_argument("--warmup-proportion", type=float, default=0.1)
    parser.add_argument("--earlystop-patience", type=int, default=4)
    parser.add_argument("--logging-steps", type=int, default=200)
    parser.add_argument("--save-steps", type=int, default=200)
    parser.add_argument("--seed", type=int, default=2021)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = Path(args.output_root).resolve() / "ie" / args.model_name
    output_dir.mkdir(parents=True, exist_ok=True)

    logger = init_logger(str(output_dir / f"ie_{args.model_name}_re_only.log"))

    import torch

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    run_args = SimpleNamespace(
        data_dir=str(Path(args.data_root).resolve()),
        model_dir=str(Path(args.model_dir).resolve()),
        model_name=args.model_name,
        model_type="bert",
        task_name="ie",
        output_dir=str(output_dir),
        result_output_dir=str(output_dir / "result_output"),
        max_length=int(args.max_length),
        train_batch_size=int(args.train_batch_size),
        eval_batch_size=int(args.eval_batch_size),
        learning_rate=float(args.learning_rate),
        weight_decay=0.01,
        adam_epsilon=1e-8,
        max_grad_norm=1.0,
        epochs=int(args.epochs),
        warmup_proportion=float(args.warmup_proportion),
        earlystop_patience=int(args.earlystop_patience),
        logging_steps=int(args.logging_steps),
        save_steps=int(args.save_steps),
        seed=int(args.seed),
        device=device,
    )

    seed_everything(run_args.seed)
    tokenizer_class, model_class = MODEL_CLASS["bert"]
    tokenizer = tokenizer_class.from_pretrained(str(Path(run_args.model_dir) / run_args.model_name))
    tokenizer.add_special_tokens({"additional_special_tokens": ["<s>", "</s>", "<o>", "</o>"]})

    data_processor = REDataProcessor(root=run_args.data_dir)
    train_samples = data_processor.get_train_sample()
    eval_samples = data_processor.get_dev_sample()
    train_dataset = REDataset(
        train_samples,
        data_processor,
        tokenizer,
        mode="train",
        model_type="bert",
        max_length=run_args.max_length,
    )
    eval_dataset = REDataset(
        eval_samples,
        data_processor,
        tokenizer,
        mode="eval",
        model_type="bert",
        max_length=run_args.max_length,
    )

    model = REModel(
        tokenizer=tokenizer,
        encoder_class=model_class,
        encoder_path=str(Path(run_args.model_dir) / run_args.model_name),
        num_labels=data_processor.num_labels,
    )
    trainer = RETrainer(
        args=run_args,
        model=model,
        data_processor=data_processor,
        tokenizer=tokenizer,
        train_dataset=train_dataset,
        eval_dataset=eval_dataset,
        logger=logger,
        model_class=REModel,
        ngram_dict=None,
    )

    print("[stage-2] continue RE-only training...")
    print(f"[stage-2] output_dir={output_dir}")
    global_step, best_step = trainer.train()
    print(f"[stage-2] RE training finished at global_step={global_step}, best_step={best_step}")

    best_model = REModel(
        tokenizer=tokenizer,
        encoder_class=model_class,
        encoder_path=str(output_dir / f"checkpoint-{best_step}"),
        num_labels=data_processor.num_labels,
    )
    best_model.load_state_dict(torch.load(str(output_dir / f"checkpoint-{best_step}" / "pytorch_model.pt")))

    torch.save(best_model.state_dict(), str(output_dir / "pytorch_model_re.pt"))
    re_dir = output_dir / "re"
    re_dir.mkdir(exist_ok=True)
    best_model.encoder.save_pretrained(str(re_dir))
    tokenizer.save_vocabulary(save_directory=str(re_dir))
    print(f"[stage-2] saved final RE model to {re_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
