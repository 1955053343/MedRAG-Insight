# Evaluation Dataset Format

Use JSONL. One sample per line with fixed fields:

```json
{"question":"...", "gold_answer":"...", "gold_evidence_ids":["..."], "type":"..."}
```

- `question`: user question.
- `gold_answer`: reference answer.
- `gold_evidence_ids`: gold chunk ids in vector store.
- `type`: question type label (for later error analysis).

Recommended size for thesis experiments: `200` samples.

Run evaluation:

```bash
python scripts/eval_rag_pipeline.py \
  --api-base http://127.0.0.1:7861 \
  --kb-name your_kb_name \
  --eval-set docs/eval/cmedqa2_eval_200.jsonl \
  --output-dir outputs/eval
```

If your set is not exactly 200:

```bash
python scripts/eval_rag_pipeline.py \
  --api-base http://127.0.0.1:7861 \
  --kb-name your_kb_name \
  --eval-set docs/eval/cmedqa2_eval_small.jsonl \
  --allow-size-mismatch
```
