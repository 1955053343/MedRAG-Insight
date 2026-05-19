import pandas as pd

# 读取 CSV 文件
# 把路径改成你的文件路径
file_path = r"F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\data\test\knowledge\answer.csv"

df = pd.read_csv(file_path)

# 去除空值，转成字符串
df["content"] = df["content"].fillna("").astype(str)

# 统计每条 content 的字符长度
df["content_length"] = df["content"].apply(len)

# 计算平均长度
average_length = df["content_length"].mean()

# 输出结果
print(f"content 平均字数: {average_length:.2f}")

# 可选：输出最大/最小长度
print(f"最长内容字数: {df['content_length'].max()}")
print(f"最短内容字数: {df['content_length'].min()}")

# 可选：输出总条数
print(f"总数据条数: {len(df)}")