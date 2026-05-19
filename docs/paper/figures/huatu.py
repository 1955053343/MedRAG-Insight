import os
import numpy as np
import matplotlib.pyplot as plt

# =========================
# 1. 数据
# =========================
experiments = ["basic_rag", "rag_rerank", "rag_graph", "rag_reflection"]

data = {
    "Answer Similarity": [0.7791, 0.7781, 0.7770, 0.7927],
    "LLM Judge": [3.64, 3.72, 3.62, 3.68],
    "Char-F1": [0.3313, 0.3194, 0.3309, 0.3217],
}

metrics = ["Answer Similarity", "LLM Judge", "Char-F1"]

# 每个指标单独设置 y 轴范围，让差距更直观
ylim_dict = {
    "Answer Similarity": (0.76, 0.81),
    "LLM Judge": (3.55, 3.78),
    "Char-F1": (0.30, 0.35),
}

colors = [
    "#F4A6A6",  # basic_rag
    "#A7CDE2",  # rag_rerank
    "#9BE39B",  # rag_graph
    "#D8D8D8",  # rag_reflection
]

# =========================
# 2. 绘图参数
# =========================
plt.rcParams["font.family"] = "Times New Roman"
plt.rcParams["axes.unicode_minus"] = False

fig, axes = plt.subplots(1, 3, figsize=(8.6, 2.8), dpi=300)

x = np.arange(len(experiments))
bar_width = 0.55

# =========================
# 3. 绘制三张小图
# =========================
for ax, metric in zip(axes, metrics):
    values = data[metric]

    bars = ax.bar(
        x,
        values,
        width=bar_width,
        color=colors,
        edgecolor="none",
    )

    ax.set_title(metric, fontsize=11, pad=6)
    ax.set_ylim(*ylim_dict[metric])

    # x轴不显示长标签，避免拥挤；用统一图例说明实验组
    ax.set_xticks([])

    ax.tick_params(axis="y", labelsize=8, length=3)
    ax.tick_params(axis="x", length=0)

    # 保持参考图的简洁边框风格
    ax.spines["top"].set_visible(True)
    ax.spines["right"].set_visible(True)
    ax.grid(False)

    # 给柱子上方添加数值标签
    ymin, ymax = ylim_dict[metric]
    offset = (ymax - ymin) * 0.02

    for bar, value in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            value + offset,
            f"{value:.4f}" if metric != "LLM Judge" else f"{value:.2f}",
            ha="center",
            va="bottom",
            fontsize=7,
        )

# =========================
# 4. 图例
# =========================
legend_handles = [
    plt.Rectangle((0, 0), 1, 1, color=colors[i])
    for i in range(len(experiments))
]

fig.legend(
    legend_handles,
    experiments,
    loc="upper center",
    bbox_to_anchor=(0.5, 0.95),
    ncol=4,
    fontsize=9,
    frameon=False,
    handlelength=2.0,
    handletextpad=0.4,
    columnspacing=1.8,
)

fig.suptitle("Answer Quality Evaluation", fontsize=13, y=1.02)

plt.tight_layout(rect=[0, 0, 1, 0.96])

# =========================
# 5. 保存图片
# =========================
output_dir = r"F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\docs\paper\figures"
os.makedirs(output_dir, exist_ok=True)

png_path = os.path.join(output_dir, "answer_quality_metrics_subplots.png")
svg_path = os.path.join(output_dir, "answer_quality_metrics_subplots.svg")
pdf_path = os.path.join(output_dir, "answer_quality_metrics_subplots.pdf")

plt.savefig(png_path, dpi=300, bbox_inches="tight")
plt.savefig(svg_path, bbox_inches="tight")
plt.savefig(pdf_path, bbox_inches="tight")

plt.show()

print(f"PNG saved to: {png_path}")
print(f"SVG saved to: {svg_path}")
print(f"PDF saved to: {pdf_path}")