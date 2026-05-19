import os
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

# =========================
# 0. 中文字体设置
# =========================
# 优先使用微软雅黑，如果没有则自动尝试黑体、宋体
font_candidates = [
    r"C:\Windows\Fonts\msyh.ttc",     # 微软雅黑
    r"C:\Windows\Fonts\simhei.ttf",   # 黑体
    r"C:\Windows\Fonts\simsun.ttc",   # 宋体
]

zh_font_path = None
for font_path in font_candidates:
    if os.path.exists(font_path):
        zh_font_path = font_path
        break

if zh_font_path is None:
    raise FileNotFoundError("未找到可用中文字体，请检查 C:\\Windows\\Fonts 中是否存在 msyh.ttc、simhei.ttf 或 simsun.ttc")

zh_font = fm.FontProperties(fname=zh_font_path)

# 英文字体仍使用 Times New Roman，中文标题单独指定 zh_font
plt.rcParams["font.family"] = "Times New Roman"
plt.rcParams["axes.unicode_minus"] = False

# 让 PDF / SVG 中字体更稳定
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["ps.fonttype"] = 42
plt.rcParams["svg.fonttype"] = "none"


# =========================
# 1. 数据
# =========================
rounds = ["Round 1", "Round 2", "Round 3"]
x = [1, 2, 3]

mrr = [0.649167, 0.814167, 0.754165]
answer_similarity = [0.743688, 0.768182, 0.751961]
avg_time = [49.9502, 49.5744, 53.4967]


# =========================
# 2. 配色
# =========================
color_pink = "#F4A6A6"
color_blue = "#A7CDE2"
color_green = "#9BE39B"
color_gray = "#D8D8D8"


# =========================
# 3. 创建画布
# =========================
fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.2), dpi=300)


# =========================
# 4. 左图：MRR + Answer Similarity
# =========================
ax1 = axes[0]

ax1.plot(
    x,
    mrr,
    marker="o",
    markersize=5,
    linewidth=1.8,
    color=color_blue,
    label="MRR"
)

ax1.plot(
    x,
    answer_similarity,
    marker="s",
    markersize=5,
    linewidth=1.8,
    color=color_green,
    label="Answer Similarity"
)

ax1.set_title(
    "检索与回答质量",
    fontsize=12,
    pad=8,
    fontproperties=zh_font
)

ax1.set_xticks(x)
ax1.set_xticklabels(rounds, fontsize=9)

ax1.set_ylim(0.60, 0.85)

ax1.tick_params(axis="y", labelsize=8)
ax1.tick_params(axis="x", labelsize=8)

# 数值标注：MRR
for xi, yi in zip(x, mrr):
    ax1.text(
        xi,
        yi + 0.008,
        f"{yi:.4f}",
        ha="center",
        va="bottom",
        fontsize=7
    )

# 数值标注：Answer Similarity
for xi, yi in zip(x, answer_similarity):
    ax1.text(
        xi,
        yi + 0.008,
        f"{yi:.4f}",
        ha="center",
        va="bottom",
        fontsize=7
    )

ax1.legend(
    loc="upper left",
    fontsize=8,
    frameon=False,
    handlelength=1.8,
    handletextpad=0.5,
    labelspacing=0.3
)

ax1.grid(False)
ax1.spines["top"].set_visible(True)
ax1.spines["right"].set_visible(True)


# =========================
# 5. 右图：平均耗时
# =========================
ax2 = axes[1]

ax2.plot(
    x,
    avg_time,
    marker="o",
    markersize=5,
    linewidth=1.8,
    color=color_pink,
    label="Average Time / s"
)

ax2.set_title(
    "平均每轮耗时",
    fontsize=12,
    pad=8,
    fontproperties=zh_font
)

ax2.set_xticks(x)
ax2.set_xticklabels(rounds, fontsize=9)

ax2.set_ylim(48, 55)

ax2.tick_params(axis="y", labelsize=8)
ax2.tick_params(axis="x", labelsize=8)

# 数值标注
for xi, yi in zip(x, avg_time):
    ax2.text(
        xi,
        yi + 0.15,
        f"{yi:.2f}",
        ha="center",
        va="bottom",
        fontsize=7
    )

ax2.legend(
    loc="upper left",
    fontsize=8,
    frameon=False,
    handlelength=1.8,
    handletextpad=0.5,
    labelspacing=0.3
)

ax2.grid(False)
ax2.spines["top"].set_visible(True)
ax2.spines["right"].set_visible(True)


# =========================
# 6. 总标题与布局
# =========================


plt.tight_layout(rect=[0, 0, 1, 0.96])


# =========================
# 7. 保存图片
# =========================
output_dir = r"F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\docs\paper\figures"
os.makedirs(output_dir, exist_ok=True)

png_path = os.path.join(output_dir, "reflection_round_metrics_linechart.png")
svg_path = os.path.join(output_dir, "reflection_round_metrics_linechart.svg")
pdf_path = os.path.join(output_dir, "reflection_round_metrics_linechart.pdf")

plt.savefig(png_path, dpi=300, bbox_inches="tight")
plt.savefig(svg_path, bbox_inches="tight")
plt.savefig(pdf_path, bbox_inches="tight")

plt.show()

print(f"PNG saved to: {png_path}")
print(f"SVG saved to: {svg_path}")
print(f"PDF saved to: {pdf_path}")