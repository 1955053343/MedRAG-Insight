from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BASE_SCRIPT = PROJECT_ROOT / "data" / "test" / "qa_structure_test" / "build_question_answer_expansion_kb.py"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build the pure-question-only experiment KB for question + answers expansion."
    )
    parser.add_argument("--kb-name", default="test2_qa_question_only")
    parser.add_argument("--question-file", default="data/test/knowledge/question.csv")
    parser.add_argument("--answer-file", default="data/test/knowledge/answer.csv")
    parser.add_argument("--batch-size", type=int, default=4000)
    parser.add_argument("--limit-questions", type=int, default=0)
    parser.add_argument("--clear-existing", action=argparse.BooleanOptionalAction, default=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    command = [
        sys.executable,
        str(BASE_SCRIPT),
        "--kb-name",
        args.kb_name,
        "--question-file",
        args.question_file,
        "--answer-file",
        args.answer_file,
        "--batch-size",
        str(args.batch_size),
        "--limit-questions",
        str(args.limit_questions),
        "--doc-mode",
        "question_only",
    ]
    command.append("--clear-existing" if args.clear_existing else "--no-clear-existing")
    subprocess.run(command, check=True, cwd=PROJECT_ROOT)


if __name__ == "__main__":
    main()
