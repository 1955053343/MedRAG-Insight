import os
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

# =========================
# 0. 中文字体设置
# =========================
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
    raise FileNotFoundError(
        "未找到可用中文字体，请检查 C:\\Windows\\Fonts 中是否存在 msyh.ttc、simhei.ttf 或 simsun.ttc"
    )

zh_font = fm.FontProperties(fname=zh_font_path)

plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["ps.fonttype"] = 42
plt.rcParams["svg.fonttype"] = "none"


# =========================
# 1. 数据：剔除“排名不变”
# =========================
labels = [
    "排名提前但未到Top1",
    "提升到Top1",
    "排名下降",
    "始终未命中",
    "命中丢失",
    "原未命中，重排后命中",
]

counts = [5, 17, 15, 2, 2, 2]


# =========================
# 2. 配色：低饱和度论文风
# =========================
colors = [
    "#A7CDE2",  # 浅蓝
    "#9BE39B",  # 浅绿
    "#F4A6A6",  # 浅红
    "#D8D8D8",  # 浅灰
    "#F6C89F",  # 浅橙
    "#C9B6E4",  # 浅紫
]


# =========================
# 3. 绘图
# =========================
fig, ax = plt.subplots(figsize=(6.4, 4.2), dpi=300)

wedges, texts, autotexts = ax.pie(
    counts,
    labels=None,                  # 不在饼图上显示类别
    colors=colors,
    autopct=lambda pct: f"{pct:.1f}%",
    startangle=90,
    counterclock=False,
    pctdistance=0.70,
    wedgeprops={
        "linewidth": 0.8,
        "edgecolor": "white"
    },
    textprops={
        "fontsize": 8,
        "fontproperties": zh_font,
        "color": "#253648"
    }
)

# 百分比文字样式
for autotext in autotexts:
    autotext.set_fontsize(8)
    autotext.set_fontproperties(zh_font)
    autotext.set_color("#253648")

ax.axis("equal")  # 保证饼图为正圆


# =========================
# 4. 图例：右侧放置，底部与饼图底部尽量对齐
# =========================
legend_labels = [
    f"{label}（{count}）"
    for label, count in zip(labels, counts)
]

ax.legend(
    wedges,
    legend_labels,
    loc="lower left",              # 图例左下角作为锚点
    bbox_to_anchor=(1.02, 0.00),   # x控制左右，y=0.00表示和坐标区域底部对齐
    fontsize=8,
    frameon=False,
    prop=zh_font,
    handlelength=1.2,
    handletextpad=0.5,
    labelspacing=0.6,
    borderaxespad=0
)

plt.tight_layout()


# =========================
# 5. 保存图片
# =========================
output_dir = r"F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\docs\paper\figures"
os.makedirs(output_dir, exist_ok=True)

png_path = os.path.join(output_dir, "rerank_rank_change_pie.png")
svg_path = os.path.join(output_dir, "rerank_rank_change_pie.svg")
pdf_path = os.path.join(output_dir, "rerank_rank_change_pie.pdf")

plt.savefig(png_path, dpi=300, bbox_inches="tight")
plt.savefig(svg_path, bbox_inches="tight")
plt.savefig(pdf_path, bbox_inches="tight")

plt.show()

print(f"PNG saved to: {png_path}")
print(f"SVG saved to: {svg_path}")
print(f"PDF saved to: {pdf_path}")