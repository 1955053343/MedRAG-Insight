import json
import random

# 输入文件和输出文件
input_file = "questions/Mainland/test.jsonl"          # 原始题库文件
output_file = "medqa_sample_200.jsonl"  # 抽样后的文件

sample_size = 200

# 读取所有题目
data = []
with open(input_file, "r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if line:
            data.append(json.loads(line))

# 检查题目数量是否足够
if len(data) < sample_size:
    raise ValueError(f"题库只有 {len(data)} 条，不足 {sample_size} 条。")

# 随机抽样
sampled_data = random.sample(data, sample_size)

# 保存到新文件
with open(output_file, "w", encoding="utf-8") as f:
    for item in sampled_data:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")

print(f"已成功从 {len(data)} 条题目中随机抽取 {sample_size} 条，保存到 {output_file}")