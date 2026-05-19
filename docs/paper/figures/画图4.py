import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager

# =========================
# 中文字体设置（Windows）
# =========================
font_path = r'C:\Windows\Fonts\simsun.ttc'   # 宋体
my_font = font_manager.FontProperties(fname=font_path)

plt.rcParams['font.sans-serif'] = [my_font.get_name()]
plt.rcParams['axes.unicode_minus'] = False

# =========================
# 数据
# =========================
labels = ['普通文档切片', '纯问题索引', '答案预览索引']

colors = ['#f3a6a6', '#a9cfe5', '#9bdd9b']

data = {
    'Hit@1': [0.821, 0.923, 0.890],
    'Hit@5': [0.934, 0.991, 0.976],
    'MRR':   [0.868, 0.952, 0.927]
}

# =========================
# 每个子图单独设置 y 轴范围
# 让差异更明显（不是0-1）
# =========================
ylims = {
    'Hit@1': (0.78, 0.95),
    'Hit@5': (0.91, 1.00),
    'MRR':   (0.84, 0.97)
}

# =========================
# 创建画布
# =========================
fig, axes = plt.subplots(1, 3, figsize=(10, 3.2), dpi=300)

# =========================
# 绘制三个子图
# =========================
for ax, (metric, values) in zip(axes, data.items()):

    x = np.arange(len(labels))

    bars = ax.bar(
        x,
        values,
        width=0.55,
        color=colors,
        edgecolor='none'
    )

    # 子图标题
    ax.set_title(
        metric,
        fontsize=12,
        pad=6
    )

    # y轴范围
    ax.set_ylim(*ylims[metric])

    # 不显示x轴标签
    ax.set_xticks([])

    # 数值标签
    offset = (ylims[metric][1] - ylims[metric][0]) * 0.025

    for bar, value in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            value + offset,
            f'{value:.3f}',
            ha='center',
            va='bottom',
            fontsize=8
        )

    # 边框样式
    for spine in ax.spines.values():
        spine.set_linewidth(1.0)

    # 刻度样式
    ax.tick_params(
        axis='y',
        labelsize=8,
        width=1.0
    )

    ax.tick_params(
        axis='x',
        length=0
    )

# =========================
# 顶部图例
# =========================
handles = [
    plt.Rectangle((0, 0), 1, 1, color=c)
    for c in colors
]

fig.legend(
    handles,
    labels,
    loc='upper center',
    ncol=3,
    frameon=False,
    fontsize=9,
    prop=my_font,
    bbox_to_anchor=(0.5, 1.02)
)

# =========================
# 布局调整
# =========================
plt.subplots_adjust(
    top=0.78,
    wspace=0.28
)

# =========================
# 保存图片
# =========================
plt.savefig(
    'retrieval_metrics.png',
    dpi=300,
    bbox_inches='tight'
)

# =========================
# 显示图片
# =========================
plt.show()