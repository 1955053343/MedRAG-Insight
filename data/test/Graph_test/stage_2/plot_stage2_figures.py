from __future__ import annotations

import argparse
import re
from pathlib import Path

import matplotlib.pyplot as plt


DEFAULT_LOG_PATH = Path(
    r"F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\models\medical_ie\relation\finetuned\ie\medbert-kd-chinese\ie_medbert-kd-chinese_re_only.log"
)
DEFAULT_OUTPUT_DIR = Path(
    r"F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\docs\paper\figures"
)


STAGE1_RELATIONS = {
    "TREATS": 10386,
    "RECOMMENDS_DRUG": 5632,
    "RECOMMENDS_EXAM": 2840,
    "INDICATES_DISEASE": 2347,
    "CONTRAINDICATED_FOR": 1444,
    "LOCATED_IN": 1130,
    "BELONGS_TO_DEPARTMENT": 725,
    "HAS_WARNING_SIGN": 564,
}

STAGE2_RELATIONS = {
    "TREATS": 6576,
    "RECOMMENDS_DRUG": 3835,
    "RECOMMENDS_EXAM": 2566,
    "CONTRAINDICATED_FOR": 1483,
    "HAS_SYMPTOM": 1403,
    "INDICATES_DISEASE": 959,
    "HAS_WARNING_SIGN": 396,
    "MAY_CAUSE": 246,
}


def configure_matplotlib() -> None:
    plt.rcParams["font.sans-serif"] = [
        "Microsoft YaHei",
        "SimHei",
        "Noto Sans CJK SC",
        "Arial Unicode MS",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False


def parse_eval_curve(log_path: Path) -> tuple[list[int], list[float]]:
    lines = log_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    steps: list[int] = []
    f1_values: list[float] = []
    pending_f1: float | None = None

    step_pattern = re.compile(r"checkpoint-(\d+)")
    f1_pattern = re.compile(r"f1 score:\s*([0-9.]+)")

    for line in lines:
        f1_match = f1_pattern.search(line)
        if f1_match:
            pending_f1 = float(f1_match.group(1))
            continue

        step_match = step_pattern.search(line)
        if not step_match or pending_f1 is None:
            continue

        steps.append(int(step_match.group(1)))
        f1_values.append(pending_f1)
        pending_f1 = None

    if not steps:
        raise RuntimeError(f"未能从日志中解析出 eval F1 曲线: {log_path}")

    return steps, f1_values


def plot_eval_f1_curve(log_path: Path, output_dir: Path) -> Path:
    steps, f1_values = parse_eval_curve(log_path)
    best_idx = max(range(len(f1_values)), key=lambda i: f1_values[i])
    best_step = steps[best_idx]
    best_f1 = f1_values[best_idx]

    fig, ax = plt.subplots(figsize=(9, 5.2), dpi=160)
    ax.plot(steps, f1_values, color="#2f6fed", linewidth=2.2, marker="o", markersize=3.5)
    ax.scatter([best_step], [best_f1], color="#e4572e", s=36, zorder=3)
    ax.annotate(
        f"Best F1={best_f1:.4f}\nStep={best_step}",
        xy=(best_step, best_f1),
        xytext=(18, -8),
        textcoords="offset points",
        fontsize=10,
        color="#1d2733",
        bbox={"boxstyle": "round,pad=0.25", "fc": "#f7f9fc", "ec": "#b9c7db"},
    )
    ax.set_title("图 6-x 医疗关系抽取模型验证集 F1 随训练步数变化曲线", fontsize=13, pad=12)
    ax.set_xlabel("训练步数 / step", fontsize=11)
    ax.set_ylabel("验证集 F1", fontsize=11)
    ax.grid(axis="y", linestyle="--", linewidth=0.8, alpha=0.35)
    ax.set_ylim(0, max(f1_values) + 0.06)
    fig.tight_layout()

    output_path = output_dir / "fig_6_x_re_eval_f1_curve.png"
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return output_path


def plot_relation_distribution(output_dir: Path) -> Path:
    relation_names = list(STAGE2_RELATIONS.keys())
    relation_names.sort(key=lambda key: STAGE2_RELATIONS[key], reverse=True)

    stage1_values = [STAGE1_RELATIONS.get(name, 0) for name in relation_names]
    stage2_values = [STAGE2_RELATIONS.get(name, 0) for name in relation_names]

    y_positions = list(range(len(relation_names)))
    bar_height = 0.36

    fig, ax = plt.subplots(figsize=(9.5, 5.8), dpi=160)
    ax.barh(
        [y - bar_height / 2 for y in y_positions],
        stage1_values,
        height=bar_height,
        color="#a7bddb",
        label="Stage1 规则图谱",
    )
    ax.barh(
        [y + bar_height / 2 for y in y_positions],
        stage2_values,
        height=bar_height,
        color="#2f6fed",
        label="Stage2 hybrid 图谱",
    )
    ax.set_yticks(y_positions)
    ax.set_yticklabels(relation_names, fontsize=10)
    ax.invert_yaxis()
    ax.set_xlabel("关系数量", fontsize=11)
    ax.set_title("图 6-x 两阶段图谱 typed relation 分布对比图", fontsize=13, pad=12)
    ax.grid(axis="x", linestyle="--", linewidth=0.8, alpha=0.35)
    ax.legend(frameon=False, fontsize=10)
    fig.tight_layout()

    output_path = output_dir / "fig_6_x_relation_distribution.png"
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate thesis figures for stage 2.")
    parser.add_argument("--log-path", type=Path, default=DEFAULT_LOG_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    configure_matplotlib()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    f1_curve_path = plot_eval_f1_curve(args.log_path, args.output_dir)
    relation_path = plot_relation_distribution(args.output_dir)

    print(f"[ok] eval F1 curve: {f1_curve_path}")
    print(f"[ok] relation distribution: {relation_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
