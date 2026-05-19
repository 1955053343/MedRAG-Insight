已做成独立实验脚本，不改主线默认流程。

**新增脚本**
- 建库脚本：[build_question_answer_expansion_kb.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/data/test/qa_structure_test/build_question_answer_expansion_kb.py)
- 评测脚本：[eval_medqa_question_answers_expansion.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/data/test/qa_structure_test/eval_medqa_question_answers_expansion.py)
- 一键流水线：[run_question_answers_expansion.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/data/test/qa_structure_test/run_question_answers_expansion.py)

**我准备的具体参数**
- 文档单元：`question-only`
- 建库批次：`batch_size=4000`
- 检索模式：`retrieval_mode=hybrid`
- 问题召回：`question_top_k=5`
- 粗召回候选：`candidate_k=20`
- 阈值：`score_threshold=0.5`
- 扩展问题数：`expand_top_questions=3`
- 每题扩展答案数：`answers_per_question=2`
- 单条答案最大长度：`answer_max_chars=220`
- 最终上下文最大长度：`context_max_chars=2200`
- 生成参数：`temperature=0.1`
- 生成长度：`max_tokens=128`

**为什么是这组参数**
- `question_top_k=5`：先保证召回不太窄。
- `expand_top_questions=3`：只扩前 3 个相似问题，避免噪声上升。
- `answers_per_question=2`：你的原始数据平均每题 `1.89` 个答案，取 2 条最自然。
- `answer_max_chars=220`：你的答案 `P95` 大约 `217`，基本覆盖主体，不额外拉长 prompt。
- `context_max_chars=2200`：足够放 `3` 个问题和 `6` 条短答案，还不会太重。
- `max_tokens=128`：医疗选择题足够了，不需要长生成。

**运行方式**
先建库：
```bash
python data/test/qa_structure_test/build_question_answer_expansion_kb.py --kb-name test2_qa_question
```

再评测：
```bash
python data/test/qa_structure_test/eval_medqa_question_answers_expansion.py --kb-name test2_qa_question --answer-index data/test/qa_structure_test/index/test2_qa_question.answers.pkl --max-samples 50 --sample-offset 0
```

或者一键：
```bash
python data/test/qa_structure_test/run_question_answers_expansion.py --kb-name test2_qa_question --max-samples 50 --sample-offset 0
```

**我已经确认的事**
- 3 个脚本都通过了 AST 语法检查。
- `--help` 参数解析正常。

**当前阻塞**
我本地做最小冒烟时，建实验 KB 卡在你的数据库环境：
- `sqlite3.OperationalError: disk I/O error`

所以我没法在这里完成端到端建库联调。  
这不是脚本逻辑报错，而是当前本机数据库写入环境问题。评测脚本本身已经能正常加载参数。

**建议你怎么跑**
最好直接用项目自己的 Python：
```bash
F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\.venv\Scripts\python.exe data/test/qa_structure_test/run_question_answers_expansion.py --kb-name test2_qa_question --max-samples 50
```

如果你跑的时候出现新的 traceback，把完整报错贴给我，我继续顺着修。

不是，我现在这版**不是纯 question**。

我当前脚本里，`question doc` 实际长这样：

```text
问题：……
参考回答预览：
1. …
2. …
```

也就是说：
- 主文档里还是混入了少量答案预览
- 只是没有把所有答案全文一起塞进去

对应代码在：
- [build_question_answer_expansion_kb.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/data/test/qa_structure_test/build_question_answer_expansion_kb.py)

里面 `question_to_document()` 现在会做：
1. 先写 `问题：...`
2. 再把前 2 条答案预览也拼进去

---

我刚才说的“完全不把答案预览放进 question 向量库”，意思是改成下面这样：

```text
问题：……
```

只保留：
- `question_text`

不保留：
- `参考回答预览`
- 任何答案内容

答案只存在：
- `answers.pkl`

只有在检索命中这个问题之后，才在第二阶段扩出来。

---

## 两者区别

### 现在这版
**主检索文档 = question + 少量 answer preview**

优点：
- 召回时能带一点答案语义
- 可能对某些表述不一致的问题更容易命中

缺点：
- question 检索不够纯
- answer 预览可能干扰问题相似度判断

### 我建议的更纯版本
**主检索文档 = pure question only**

优点：
- 更符合“先检问题，再扩答案”的设计
- 变量更干净
- 更容易分析到底是 question 召回问题，还是 answer 扩展问题

缺点：
- 如果用户 query 和历史问题字面差异较大，召回可能略弱一点

---

## 我的判断
如果你现在是做**结构验证实验**，我更建议用 **纯 question**。

因为你现在最想回答的是：
- “只靠问题召回，再补答案”这条路线行不行

那主索引就应该尽量纯，不要提前混入答案信息。

---

## 结论
所以：

- **现在这版不是纯 question**
- 现在这版是：
  - `question + 前2条答案预览`
- 我说的改法是：
  - **只保留 question_text**
  - 答案完全只在 expansion 阶段出现

如果你同意，我可以直接把脚本改成纯 question 版。

- data\test\qa_structure_test\eval_outputs\medqa_eval_20260421_163611是纯question的结果；
- medqa_eval_20260421_144641是question加一点点answers的结果；
- data\test\eval_outputs\medqa_eval_20260421_144740是原始的基准结果

结论先说：

**在这 50 条数据上，三组里当前最优的是 `pure question`。**

但要先说明一个关键点：

- 你给我的两个 `qa_structure_test` 结果文件里的 `summary` 是**失真的**
- 原因是实验评测脚本把 `sample["answer"]` 当成了选项字母，实际上正确字段是 `sample["answer_idx"]`
- 所以你看到的：
  - `option_accuracy = 0.0`
  - `wrong_case_count = 50`
  - `retrieval_hit_rate = 0.0`
- 这些对 `question+preview` 和 `pure question` 来说**都不能直接信**

我已经修了这个口径问题：
- [eval_medqa_question_answers_expansion.py](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/data/test/qa_structure_test/eval_medqa_question_answers_expansion.py)

所以这次分析，我是按明细重新核算后的结果来判断。

**纠正后的三组结果**

1. 原始基线 `test2`
- 结果目录：[medqa_eval_20260421_144740](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/data/test/eval_outputs/medqa_eval_20260421_144740)
- `accuracy = 0.68`
- `wrong = 16`
- `refusal = 10`
- `latency_mean = 20.17s`
- `context_chars_mean = 1913.66`

2. `question + 一点点 answers preview`
- 结果目录：[medqa_eval_20260421_144641](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/data/test/qa_structure_test/eval_outputs/medqa_eval_20260421_144641)
- **纠正后**
- `accuracy = 0.76`
- `wrong = 12`
- `refusal = 0`
- `latency_mean = 19.18s`
- `context_chars_mean = 792.62`

3. `pure question`
- 结果目录：[medqa_eval_20260421_163611](/F:/biyesheji/yuanma/Langchain-Chatchat/libs/chatchat-server/data/test/qa_structure_test/eval_outputs/medqa_eval_20260421_163611)
- **纠正后**
- `accuracy = 0.80`
- `wrong = 10`
- `refusal = 0`
- `latency_mean = 17.23s`
- `context_chars_mean = 736.2`

**这意味着什么**

1. `question + answers expansion` 这条路线是成立的
- 它不是失败了
- 只是之前报告统计口径错了

2. `pure question` 明显优于 `question + preview`
- `0.80 > 0.76`
- 更快：`17.23s < 19.18s`
- 上下文更短更干净：`736 < 793`

这说明：
- 在主检索文档里混入少量答案预览，并没有带来收益
- 反而让问题召回变得更脏一些

3. `pure question` 也优于原始 `test2`
- `0.80 > 0.68`
- `17.23s < 20.17s`
- 拒答从 `10` 降到 `0`

这个差距已经不是小波动了，是明确优势。

**样本级变化**

`pure question` 相比原始 `test2`，修好的题有：
- `4`
- `12`
- `15`
- `34`
- `36`
- `40`
- `42`
- `43`
- `48`

退化的题有：
- `23`
- `26`
- `45`

净收益是正的，而且幅度不小。

`pure question` 相比 `question + preview`：
- 修好：
  - `6`
  - `20`
  - `31`
- 退化：
  - `26`

所以 `pure question` 不是“侥幸多对一两题”，而是整体更稳。

**为什么 `pure question` 更好**
这和你原始数据结构完全一致：

- 原始数据天然是 `question` / `answer` 分离
- 用户 query 更像历史 `question`
- 用纯 question 做召回，更符合任务本质
- 命中问题后再扩答案，信息链路更清晰

而 `preview` 版的问题在于：
- 主检索文档提前混入了答案语义
- 这会污染问题相似度判断
- 尤其在医疗问答里，答案很容易带来很多泛化表述和噪声词

**当前最合理的结论**
如果你现在要选一个下一阶段主候选方案：

- **选 `pure question + answers expansion`**
- 不要再用 `question + preview`
- 也不建议回到原来的“每行问题+所有答案拼接”作为优化方向

**我建议下一步**
现在最值得做的不是继续试 chunk，而是：

1. 用修正后的脚本**重跑一次** `preview` 和 `pure question`
- 这样 summary/report 会和纠正后的结果一致
- 以后你引用报告不会混乱

2. 然后在 `pure question` 路线上继续做参数优化
我建议下一轮只动这几个：
- `question_top_k: 5 -> 3 / 5 / 7`
- `expand_top_questions: 3 -> 2 / 3`
- `answers_per_question: 2 -> 1 / 2 / 3`

其中我最先建议试：
- `question_top_k=5`
- `expand_top_questions=2`
- `answers_per_question=2`

因为现在已经没有拒答了，下一步更像是在压噪声、保住精度。

如果你愿意，我下一步可以直接帮你把 `pure question` 这条线再做一个小规模参数对比脚本。