import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager

# =========================
# 中文字体设置
# =========================
font_path = r'C:\Windows\Fonts\simsun.ttc'   # 宋体
my_font = font_manager.FontProperties(fname=font_path)

plt.rcParams['font.sans-serif'] = [my_font.get_name()]
plt.rcParams['axes.unicode_minus'] = False

# =========================
# 数据
# =========================
labels = ['Dense', 'BM25', 'Hybrid', 'Rerank']

colors = [
    '#f3a6a6',   # 浅红
    '#a9cfe5',   # 浅蓝
    '#9bdd9b',   # 浅绿
    '#d9d9d9'    # 浅灰
]

data = {
    'Hit@1': [0.947, 0.748, 0.923, 0.932],
    'Hit@5': [0.991, 0.874, 0.991, 0.991],
    'MRR':   [0.966, 0.801, 0.952, 0.956]
}

# =========================
# y轴范围（突出差异）
# =========================
ylims = {
    'Hit@1': (0.70, 0.98),
    'Hit@5': (0.84, 1.00),
    'MRR':   (0.78, 0.98)
}

# =========================
# 创建画布
# =========================
fig, axes = plt.subplots(1, 3, figsize=(11, 3.5), dpi=300)

# =========================
# 绘制三个子图
# =========================
for ax, (metric, values) in zip(axes, data.items()):

    x = np.arange(len(labels))

    bars = ax.bar(
        x,
        values,
        width=0.6,
        color=colors,
        edgecolor='none'
    )

    # 子图标题
    ax.set_title(
        metric,
        fontsize=13,
        pad=8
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

    # 坐标轴边框
    for spine in ax.spines.values():
        spine.set_linewidth(1.1)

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
    ncol=4,
    frameon=False,
    fontsize=9,
    bbox_to_anchor=(0.5, 1.02)
)

# =========================
# 调整布局
# =========================
plt.subplots_adjust(
    top=0.78,
    wspace=0.30
)

# =========================
# 保存图片
# =========================
plt.savefig(
    'retrieval_strategy_compare.png',
    dpi=300,
    bbox_inches='tight'
)

# =========================
# 显示图片
# =========================
plt.show()