from __future__ import annotations

import csv
import json
import re
import sys
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MEDICAL_NER_MODEL_DIR = (
    PROJECT_ROOT / "models" / "medical_ie" / "ner" / "bert-base-chinese-medical-ner"
)
DEFAULT_MEDICAL_BACKBONE_DIR = (
    PROJECT_ROOT / "models" / "medical_ie" / "base" / "medbert-kd-chinese"
)
DEFAULT_QUESTION_CSV = PROJECT_ROOT / "data" / "test" / "knowledge" / "question.csv"
DEFAULT_ANSWER_CSV = PROJECT_ROOT / "data" / "test" / "knowledge" / "answer.csv"
DEFAULT_LINKING_DIR = PROJECT_ROOT / "models" / "medical_ie" / "linking"
DEFAULT_CBLUE_ROOT = PROJECT_ROOT / "models" / "medical_ie" / "datasets" / "CBLUE-main" / "CBLUE-main"
DEFAULT_CBLUE_DATASETS_DIR = DEFAULT_CBLUE_ROOT / "CBLUEDatasets"
DEFAULT_CBLUE_CMEIE_DIR = DEFAULT_CBLUE_DATASETS_DIR / "CMeIE"
DEFAULT_MEDICAL_RELATION_MODEL_DIR = (
    PROJECT_ROOT / "models" / "medical_ie" / "relation" / "finetuned" / "ie" / "medbert-kd-chinese"
)

SENTENCE_SPLIT_RE = re.compile(r"[。！？!?；;]\s*|[\r\n]+")
TOKEN_RE = re.compile(r"[A-Za-z0-9\u4e00-\u9fff\+\-]{2,32}")
SPACE_RE = re.compile(r"\s+")

ENTITY_STOPWORDS = {
    "医生",
    "建议",
    "情况",
    "问题",
    "怎么",
    "什么",
    "是否",
    "这个",
    "那个",
    "可以",
    "需要",
    "你好",
    "您好",
    "谢谢",
    "请问",
    "如果",
    "一般",
    "目前",
    "就是",
    "因为",
    "所以",
    "这种",
    "时候",
}

BODY_PART_TERMS = {
    "头",
    "头部",
    "颈部",
    "颈椎",
    "咽喉",
    "喉咙",
    "胸",
    "胸口",
    "心脏",
    "肺",
    "胃",
    "肠",
    "肚子",
    "腹部",
    "腹",
    "腰",
    "腰部",
    "腰椎",
    "腿",
    "小腿",
    "大腿",
    "脚",
    "脚踝",
    "膝盖",
    "关节",
    "手",
    "胳膊",
    "肩",
    "眼",
    "眼睛",
    "耳",
    "鼻",
    "口",
    "牙",
    "皮肤",
    "阴囊",
    "阴道",
    "子宫",
    "卵巢",
    "宫颈",
}

SYMPTOM_HINTS = {
    "疼",
    "痛",
    "酸",
    "胀",
    "痒",
    "麻",
    "肿",
    "热",
    "烧",
    "咳",
    "喘",
    "恶心",
    "呕吐",
    "腹泻",
    "便秘",
    "头晕",
    "头痛",
    "胸闷",
    "心慌",
    "发热",
    "发烧",
    "咳嗽",
    "乏力",
    "出血",
    "尿频",
    "尿痛",
    "失眠",
    "抽筋",
    "水肿",
    "包块",
}

DISEASE_SUFFIXES = (
    "病",
    "炎",
    "癌",
    "瘤",
    "综合征",
    "感染",
    "囊肿",
    "结石",
    "梗阻",
    "贫血",
    "高血压",
    "糖尿病",
)

EXAM_HINTS = {
    "检查",
    "化验",
    "彩超",
    "b超",
    "ct",
    "mri",
    "核磁",
    "x光",
    "拍片",
    "胃镜",
    "肠镜",
    "心电图",
    "超声",
}

LAB_HINTS = {
    "hcg",
    "血常规",
    "尿常规",
    "肝功能",
    "肾功能",
    "血糖",
    "血压",
    "指标",
}

DRUG_HINTS = {
    "药",
    "片",
    "胶囊",
    "颗粒",
    "丸",
    "散",
    "针",
    "口服液",
    "注射液",
    "阿莫西林",
    "头孢",
    "布洛芬",
    "甲硝唑",
}

TREATMENT_HINTS = {
    "治疗",
    "理疗",
    "手术",
    "牵引",
    "按摩",
    "热敷",
    "康复",
    "输液",
    "针灸",
}

POPULATION_HINTS = {
    "孕妇",
    "怀孕",
    "孕期",
    "胎儿",
    "宝宝",
    "婴儿",
    "儿童",
    "老人",
    "老年人",
    "男性",
    "女性",
    "男",
    "女",
}

DEPARTMENT_HINTS = {
    "内科",
    "外科",
    "妇科",
    "儿科",
    "骨科",
    "神经内科",
    "皮肤科",
    "眼科",
    "耳鼻喉科",
    "口腔科",
    "泌尿外科",
    "急诊科",
}

WARNING_HINTS = {
    "立即就医",
    "尽快就医",
    "及时就医",
    "急诊",
    "加重",
    "持续高热",
    "呼吸困难",
    "剧烈疼痛",
    "昏迷",
    "抽搐",
    "黑便",
    "便血",
}

NEGATION_HINTS = {"不", "无", "未", "否认", "没有", "暂不"}


CBLUE_PREDICATE_TO_CANONICAL = {
    "\u4e34\u5e8a\u8868\u73b0": "HAS_SYMPTOM",
    "\u76f8\u5173\uff08\u75c7\u72b6\uff09": "HAS_SYMPTOM",
    "\u6cbb\u7597\u540e\u75c7\u72b6": "HAS_SYMPTOM",
    "\u5b9e\u9a8c\u5ba4\u68c0\u67e5": "RECOMMENDS_EXAM",
    "\u5f71\u50cf\u5b66\u68c0\u67e5": "RECOMMENDS_EXAM",
    "\u8f85\u52a9\u68c0\u67e5": "RECOMMENDS_EXAM",
    "\u7ec4\u7ec7\u5b66\u68c0\u67e5": "RECOMMENDS_EXAM",
    "\u5185\u7aa5\u955c\u68c0\u67e5": "RECOMMENDS_EXAM",
    "\u7b5b\u67e5": "RECOMMENDS_EXAM",
    "\u836f\u7269\u6cbb\u7597": "RECOMMENDS_DRUG",
    "\u5c31\u8bca\u79d1\u5ba4": "BELONGS_TO_DEPARTMENT",
    "\u53d1\u75c5\u90e8\u4f4d": "LOCATED_IN",
    "\u5916\u4fb5\u90e8\u4f4d": "LOCATED_IN",
    "\u8f6c\u79fb\u90e8\u4f4d": "LOCATED_IN",
    "\u75c5\u56e0": "MAY_CAUSE",
    "\u9ad8\u5371\u56e0\u7d20": "MAY_CAUSE",
    "\u98ce\u9669\u8bc4\u4f30\u56e0\u7d20": "MAY_CAUSE",
    "\u53d1\u75c5\u673a\u5236": "MAY_CAUSE",
    "\u75c5\u7406\u751f\u7406": "MAY_CAUSE",
    "\u591a\u53d1\u7fa4\u4f53": "AFFECTS_POPULATION",
    "\u53d1\u75c5\u5e74\u9f84": "AFFECTS_POPULATION",
    "\u53d1\u75c5\u6027\u522b\u503e\u5411": "AFFECTS_POPULATION",
    "\u75c5\u53f2": "HAS_HISTORY",
}

COARSE_ENTITY_TYPE_ALIASES = {
    "LabTest": "Exam",
    "WarningSign": "Symptom",
}

ALLOWED_RELATION_TYPE_PAIRS = {
    "Symptom": {"Disease", "Exam", "Drug", "Treatment", "BodyPart", "Department", "Population", "Symptom"},
    "Disease": {"Disease", "Symptom", "Exam", "Drug", "Treatment", "BodyPart", "Department", "Population"},
    "Drug": {"Disease", "Symptom", "Population", "WarningSign", "Exam"},
    "Treatment": {"Disease", "Symptom", "Population"},
    "Exam": {"Disease", "Symptom", "BodyPart", "Population"},
    "BodyPart": {"Disease", "Symptom"},
    "Department": set(),
    "Population": {"Disease", "Symptom", "Drug", "Treatment"},
    "Entity": {"Disease", "Symptom", "Drug", "Exam", "Treatment", "BodyPart", "Population"},
}


@dataclass
class MedicalEntity:
    name: str
    canonical_name: str
    entity_type: str
    confidence: float
    source: str
    start: int = -1
    end: int = -1

    def to_mention(self, role: str) -> Dict:
        return {
            "name": self.canonical_name,
            "canonical_name": self.canonical_name,
            "entity_type": self.entity_type,
            "confidence": float(self.confidence),
            "role": role,
        }


def _normalize_space(text: str) -> str:
    return SPACE_RE.sub(" ", str(text or "").replace("\u3000", " ")).strip()


def _split_sentences(text: str) -> List[str]:
    return [_normalize_space(x) for x in SENTENCE_SPLIT_RE.split(text or "") if _normalize_space(x)]


def split_text_for_graph(text: str, max_chars: int = 120) -> List[str]:
    sentences = _split_sentences(text)
    if not sentences:
        return []
    units: List[str] = []
    buffer = ""
    for sentence in sentences:
        if len(sentence) <= max_chars:
            if not buffer:
                buffer = sentence
            elif len(buffer) + len(sentence) + 1 <= max_chars:
                buffer = f"{buffer} {sentence}"
            else:
                units.append(buffer)
                buffer = sentence
            continue
        if buffer:
            units.append(buffer)
            buffer = ""
        start = 0
        while start < len(sentence):
            units.append(sentence[start : start + max_chars].strip())
            start += max_chars
    if buffer:
        units.append(buffer)
    return [x for x in units if x]


def resolve_default_question_csv() -> Optional[Path]:
    return DEFAULT_QUESTION_CSV if DEFAULT_QUESTION_CSV.exists() else None


def resolve_default_answer_csv() -> Optional[Path]:
    return DEFAULT_ANSWER_CSV if DEFAULT_ANSWER_CSV.exists() else None


def resolve_default_cblue_root() -> Optional[Path]:
    return DEFAULT_CBLUE_ROOT if DEFAULT_CBLUE_ROOT.exists() else None


def resolve_default_cmeie_schema() -> Optional[Path]:
    candidates = [
        DEFAULT_CBLUE_CMEIE_DIR / "53_schemas.json",
        DEFAULT_CBLUE_CMEIE_DIR / "53_schema.jsonl",
        DEFAULT_CBLUE_CMEIE_DIR / "schema.json",
    ]
    for schema_path in candidates:
        if schema_path.exists():
            return schema_path
    return None


def _load_json_dicts(folder: Path) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    if not folder.exists():
        return mapping
    for path in folder.glob("*.json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(payload, dict):
            for key, value in payload.items():
                normalized_key = normalize_entity_name(str(key or ""))
                normalized_value = _normalize_space(str(value or ""))
                if normalized_key and normalized_value:
                    mapping[normalized_key] = normalized_value
    return mapping


@lru_cache(maxsize=1)
def load_alias_map() -> Dict[str, str]:
    alias_dir = DEFAULT_LINKING_DIR / "alias_dict"
    canonical_dir = DEFAULT_LINKING_DIR / "canonical_map"
    mapping = {}
    mapping.update(_load_json_dicts(alias_dir))
    mapping.update(_load_json_dicts(canonical_dir))
    return mapping


def normalize_entity_name(text: str, alias_map: Optional[Dict[str, str]] = None) -> str:
    normalized = _normalize_space(text).strip("，。；：、,.!?！？()（）[]【】\"' ")
    normalized = normalized.replace(" ", "")
    if not normalized:
        return ""
    key = normalized.lower()
    alias_map = alias_map or load_alias_map()
    if key in alias_map:
        return alias_map[key]
    return normalized


def infer_entity_type(text: str, context: str = "") -> str:
    token = _normalize_space(text).lower()
    if not token:
        return "Entity"
    if token in {x.lower() for x in DEPARTMENT_HINTS} or token.endswith("科"):
        return "Department"
    if any(h in token for h in {x.lower() for x in POPULATION_HINTS}) or re.search(r"\d+岁", token):
        return "Population"
    if any(h in token for h in {x.lower() for x in LAB_HINTS}):
        return "LabTest"
    if any(h in token for h in {x.lower() for x in EXAM_HINTS}):
        return "Exam"
    if any(h in token for h in {x.lower() for x in DRUG_HINTS}) or re.search(
        r"(片|胶囊|颗粒|丸|散|口服液|注射液)$", token
    ):
        return "Drug"
    if any(h in token for h in {x.lower() for x in TREATMENT_HINTS}):
        return "Treatment"
    if token in {x.lower() for x in BODY_PART_TERMS}:
        return "BodyPart"
    if any(h in token for h in {x.lower() for x in WARNING_HINTS}):
        return "WarningSign"
    if any(h in token for h in {x.lower() for x in SYMPTOM_HINTS}):
        return "Symptom"
    if token.endswith(DISEASE_SUFFIXES) or any(x in token for x in ("癌", "瘤", "炎", "病", "综合征")):
        return "Disease"
    if "治疗" in context and "药" in context:
        return "Drug"
    return "Entity"


def _read_csv_rows(path: Path) -> List[Dict[str, str]]:
    last_error: Optional[Exception] = None
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            with path.open("r", encoding=encoding, newline="") as f:
                reader = csv.DictReader(f)
                return [{str(k): str(v or "") for k, v in row.items()} for row in reader]
        except Exception as error:
            last_error = error
    if last_error is not None:
        raise last_error
    return []


def load_qa_dataset(
    question_csv_path: Optional[str] = None,
    answer_csv_path: Optional[str] = None,
    max_questions: Optional[int] = None,
    max_answers_per_question: Optional[int] = None,
) -> List[Dict]:
    question_path = Path(question_csv_path) if question_csv_path else resolve_default_question_csv()
    answer_path = Path(answer_csv_path) if answer_csv_path else resolve_default_answer_csv()
    if not question_path or not question_path.exists():
        raise FileNotFoundError("question.csv not found")
    if not answer_path or not answer_path.exists():
        raise FileNotFoundError("answer.csv not found")

    question_rows = _read_csv_rows(question_path)
    answer_rows = _read_csv_rows(answer_path)

    questions: List[Dict] = []
    answers_by_qid: Dict[str, List[Dict]] = {}
    for row in answer_rows:
        qid = _normalize_space(row.get("question_id", ""))
        if not qid:
            continue
        answers_by_qid.setdefault(qid, []).append(
            {
                "answer_id": _normalize_space(row.get("ans_id", "")),
                "text": _normalize_space(row.get("content", "")),
            }
        )

    for row in question_rows:
        qid = _normalize_space(row.get("question_id", ""))
        text = _normalize_space(row.get("content", ""))
        if not qid or not text:
            continue
        answers = list(answers_by_qid.get(qid, []))
        if max_answers_per_question:
            answers = answers[: max(1, int(max_answers_per_question))]
        questions.append(
            {
                "question_id": qid,
                "text": text,
                "answers": answers,
            }
        )
        if max_questions and len(questions) >= int(max_questions):
            break
    return questions


def _segment_text_for_ner(text: str, max_chars: int = 220) -> List[Tuple[int, str]]:
    text = _normalize_space(text)
    if not text:
        return []
    if len(text) <= max_chars:
        return [(0, text)]
    parts: List[Tuple[int, str]] = []
    start = 0
    while start < len(text):
        parts.append((start, text[start : start + max_chars]))
        start += max_chars
    return parts


@lru_cache(maxsize=2)
def _load_token_classifier(model_path: str):
    from transformers import AutoModelForTokenClassification, AutoTokenizer
    import torch

    tokenizer = AutoTokenizer.from_pretrained(model_path)
    model = AutoModelForTokenClassification.from_pretrained(model_path)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    model.eval()
    label2id = getattr(model.config, "label2id", {}) or {}
    o_id = label2id.get("O", 4)
    return tokenizer, model, device, int(o_id)


class MedicalNERExtractor:
    def __init__(self, model_path: Optional[str] = None):
        self.model_path = str(model_path or DEFAULT_MEDICAL_NER_MODEL_DIR)
        self.alias_map = load_alias_map()
        self._enabled = Path(self.model_path).exists()

    @property
    def enabled(self) -> bool:
        return self._enabled

    def _predict_spans(self, text: str) -> List[Tuple[str, int, int, float]]:
        if not self.enabled:
            return []
        try:
            tokenizer, model, device, o_id = _load_token_classifier(self.model_path)
            import torch
        except Exception:
            self._enabled = False
            return []

        spans: List[Tuple[str, int, int, float]] = []
        for offset_base, segment in _segment_text_for_ner(text):
            encoded = tokenizer(
                segment,
                return_offsets_mapping=True,
                truncation=True,
                max_length=256,
                return_tensors="pt",
            )
            offset_mapping = encoded.pop("offset_mapping")[0].tolist()
            encoded = {k: v.to(device) for k, v in encoded.items()}
            with torch.no_grad():
                probs = model(**encoded).logits.softmax(dim=-1)[0]
            pred_ids = probs.argmax(dim=-1).tolist()

            current_start: Optional[int] = None
            current_end: Optional[int] = None
            current_scores: List[float] = []
            for token_idx, (pred_id, (start, end)) in enumerate(zip(pred_ids, offset_mapping)):
                if end <= start:
                    pred_id = o_id
                if pred_id == o_id:
                    if current_start is not None and current_end is not None:
                        span = segment[current_start:current_end].strip()
                        if span:
                            spans.append(
                                (
                                    span,
                                    offset_base + current_start,
                                    offset_base + current_end,
                                    sum(current_scores) / max(len(current_scores), 1),
                                )
                            )
                    current_start = None
                    current_end = None
                    current_scores = []
                    continue
                score = float(probs[token_idx][pred_id].item())
                if current_start is None:
                    current_start = start
                    current_end = end
                    current_scores = [score]
                elif start <= (current_end or start):
                    current_end = max(current_end or end, end)
                    current_scores.append(score)
                else:
                    span = segment[current_start:current_end].strip()
                    if span:
                        spans.append(
                            (
                                span,
                                offset_base + current_start,
                                offset_base + current_end,
                                sum(current_scores) / max(len(current_scores), 1),
                            )
                        )
                    current_start = start
                    current_end = end
                    current_scores = [score]

            if current_start is not None and current_end is not None:
                span = segment[current_start:current_end].strip()
                if span:
                    spans.append(
                        (
                            span,
                            offset_base + current_start,
                            offset_base + current_end,
                            sum(current_scores) / max(len(current_scores), 1),
                        )
                    )
        return spans

    def _fallback_spans(self, text: str) -> List[Tuple[str, int, int, float]]:
        results: List[Tuple[str, int, int, float]] = []
        seen = set()
        for match in TOKEN_RE.finditer(text or ""):
            token = match.group(0)
            normalized = normalize_entity_name(token, self.alias_map)
            if (
                not normalized
                or len(normalized) < 2
                or normalized.lower() in ENTITY_STOPWORDS
                or normalized in seen
            ):
                continue
            seen.add(normalized)
            results.append((normalized, match.start(), match.end(), 0.45))
        return results

    def extract(self, text: str, max_entities: int = 8) -> List[MedicalEntity]:
        content = _normalize_space(text)
        if not content:
            return []

        candidates = [*self._predict_spans(content), *self._fallback_spans(content)]
        dedup: Dict[str, MedicalEntity] = {}
        for raw_text, start, end, confidence in candidates:
            canonical = normalize_entity_name(raw_text, self.alias_map)
            if (
                not canonical
                or len(canonical) < 2
                or canonical.lower() in ENTITY_STOPWORDS
                or canonical.isdigit()
            ):
                continue
            entity = MedicalEntity(
                name=raw_text,
                canonical_name=canonical,
                entity_type=infer_entity_type(canonical, content),
                confidence=float(confidence),
                source="model" if confidence >= 0.5 else "fallback",
                start=int(start),
                end=int(end),
            )
            existing = dedup.get(entity.canonical_name)
            if existing is None or entity.confidence > existing.confidence:
                dedup[entity.canonical_name] = entity

        entities = sorted(
            dedup.values(),
            key=lambda item: (item.confidence, len(item.canonical_name)),
            reverse=True,
        )
        return entities[: max(1, int(max_entities))]


@lru_cache(maxsize=1)
def get_default_ner_extractor(model_path: Optional[str] = None) -> MedicalNERExtractor:
    return MedicalNERExtractor(model_path=model_path)


def _merge_relation_rows(*relation_groups: Sequence[Dict]) -> List[Dict]:
    merged: Dict[Tuple[str, str, str], Dict] = {}
    for group in relation_groups:
        for relation in group:
            predicate = str(relation.get("predicate", "") or "").strip()
            subject = normalize_entity_name(str(relation.get("subject", "") or ""))
            obj = normalize_entity_name(str(relation.get("object", "") or ""))
            if not predicate or not subject or not obj or subject == obj:
                continue
            key = (predicate, subject, obj)
            row = merged.get(key)
            if row is None:
                merged[key] = {
                    "predicate": predicate,
                    "subject": subject,
                    "object": obj,
                    "weight": int(relation.get("weight", 1) or 1),
                    "confidence": float(relation.get("confidence", 0.0) or 0.0),
                    "evidence_chunk_id": relation.get("evidence_chunk_id", ""),
                    "evidence_text": relation.get("evidence_text", ""),
                    "source": relation.get("source", ""),
                }
                continue
            row["weight"] = int(row.get("weight", 1) or 1) + int(relation.get("weight", 1) or 1)
            row["confidence"] = max(
                float(row.get("confidence", 0.0) or 0.0),
                float(relation.get("confidence", 0.0) or 0.0),
            )
            if not row.get("evidence_text") and relation.get("evidence_text"):
                row["evidence_text"] = relation.get("evidence_text", "")
            if not row.get("source") and relation.get("source"):
                row["source"] = relation.get("source", "")
    return list(merged.values())


def _ensure_cblue_repo_on_path(cblue_root_path: Optional[str] = None) -> Optional[Path]:
    root = Path(cblue_root_path) if cblue_root_path else resolve_default_cblue_root()
    if not root or not root.exists():
        return None
    root_str = str(root)
    if root_str not in sys.path:
        sys.path.append(root_str)
    return root


@lru_cache(maxsize=4)
def _load_cblue_relation_labels(schema_path: str) -> Dict[int, str]:
    path = Path(schema_path)
    if not path.exists():
        raise FileNotFoundError(f"CMeIE schema not found: {path}")
    labels = ["\u65e0\u5173\u7cfb"]
    with path.open("r", encoding="utf-8") as f:
        for raw_line in f:
            line = str(raw_line or "").strip()
            if not line:
                continue
            data = json.loads(line)
            predicate = _normalize_space(str(data.get("predicate", "") or ""))
            object_type = _normalize_space(str(data.get("object_type", "") or ""))
            if predicate and object_type:
                labels.append(f"{predicate}|{object_type}")
    return {idx: label for idx, label in enumerate(labels)}


@lru_cache(maxsize=2)
def _load_cblue_re_model(
    model_path: str,
    schema_path: str,
    cblue_root_path: Optional[str] = None,
):
    _ensure_cblue_repo_on_path(cblue_root_path)
    from transformers import AutoModel, AutoTokenizer
    from cblue.models import REModel
    import torch

    model_dir = Path(model_path)
    encoder_dir = model_dir / "re"
    state_dict_path = model_dir / "pytorch_model_re.pt"
    if not encoder_dir.exists():
        raise FileNotFoundError(f"Stage-2 relation encoder dir not found: {encoder_dir}")
    if not state_dict_path.exists():
        raise FileNotFoundError(f"Stage-2 relation weights not found: {state_dict_path}")

    id2predicate = _load_cblue_relation_labels(schema_path)
    tokenizer = AutoTokenizer.from_pretrained(str(encoder_dir))
    tokenizer.add_special_tokens({"additional_special_tokens": ["<s>", "</s>", "<o>", "</o>"]})
    model = REModel(
        tokenizer=tokenizer,
        encoder_class=AutoModel,
        encoder_path=str(encoder_dir),
        num_labels=len(id2predicate),
    )
    state_dict = _load_state_dict_from_path(torch, state_dict_path)
    model.load_state_dict(state_dict, strict=False)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    model.eval()
    return tokenizer, model, device, id2predicate


def _find_text_span(text: str, pattern: str) -> Optional[Tuple[int, int]]:
    text = str(text or "")
    pattern = str(pattern or "")
    if not text or not pattern:
        return None
    start = text.find(pattern)
    if start < 0:
        return None
    return start, start + len(pattern)


def _insert_marker(text: str, span: Tuple[int, int], start_token: str, end_token: str) -> str:
    start, end = span
    return f"{text[:start]}{start_token}{text[start:end]}{end_token}{text[end:]}"


def _build_marked_relation_text(text: str, subject: str, obj: str) -> Optional[str]:
    subject_span = _find_text_span(text, subject)
    object_span = _find_text_span(text, obj)
    if subject_span is None or object_span is None:
        return None
    if subject_span[0] <= object_span[0]:
        marked = _insert_marker(text, object_span, "<o>", "</o>")
        subject_span = _find_text_span(marked, subject)
        if subject_span is None:
            return None
        return _insert_marker(marked, subject_span, "<s>", "</s>")
    marked = _insert_marker(text, subject_span, "<s>", "</s>")
    object_span = _find_text_span(marked, obj)
    if object_span is None:
        return None
    return _insert_marker(marked, object_span, "<o>", "</o>")


def _map_cblue_predicate(raw_predicate: str) -> Optional[str]:
    normalized = _normalize_space(raw_predicate)
    if not normalized:
        return None
    if normalized.isascii() and normalized.replace("_", "").isalnum():
        return normalized.upper()
    return CBLUE_PREDICATE_TO_CANONICAL.get(normalized)


def _coarse_entity_type(entity_type: str) -> str:
    normalized = _normalize_space(entity_type) or "Entity"
    return COARSE_ENTITY_TYPE_ALIASES.get(normalized, normalized)


def _is_allowed_relation_candidate(subject: MedicalEntity, obj: MedicalEntity) -> bool:
    if subject.canonical_name == obj.canonical_name:
        return False
    subject_type = _coarse_entity_type(subject.entity_type)
    object_type = _coarse_entity_type(obj.entity_type)
    allowed_targets = ALLOWED_RELATION_TYPE_PAIRS.get(subject_type)
    if allowed_targets is None:
        return True
    return object_type in allowed_targets


def _build_relation_candidate_pairs(
    entities: Sequence[MedicalEntity],
) -> Tuple[List[Tuple[MedicalEntity, MedicalEntity]], int]:
    pairs: List[Tuple[MedicalEntity, MedicalEntity]] = []
    raw_pair_count = 0
    for subject in entities:
        for obj in entities:
            if subject.canonical_name == obj.canonical_name:
                continue
            raw_pair_count += 1
            if not _is_allowed_relation_candidate(subject, obj):
                continue
            pairs.append((subject, obj))
    return pairs, raw_pair_count


def _load_state_dict_from_path(torch_module, state_dict_path: Path):
    try:
        return torch_module.load(str(state_dict_path), map_location="cpu", weights_only=True)
    except TypeError:
        return torch_module.load(str(state_dict_path), map_location="cpu")


class CBLUERelationExtractor:
    def __init__(
        self,
        model_path: Optional[str] = None,
        schema_path: Optional[str] = None,
        confidence_threshold: float = 0.55,
        cblue_root_path: Optional[str] = None,
        batch_size: int = 32,
    ):
        self.model_path = str(model_path or DEFAULT_MEDICAL_RELATION_MODEL_DIR)
        self.schema_path = str(schema_path or resolve_default_cmeie_schema() or "")
        self.confidence_threshold = float(confidence_threshold)
        self.cblue_root_path = str(cblue_root_path or resolve_default_cblue_root() or "")
        self.batch_size = max(1, int(batch_size))
        self._enabled = Path(self.model_path).exists() and Path(self.schema_path).exists()
        self.reset_stats()

    @property
    def enabled(self) -> bool:
        return self._enabled

    def reset_stats(self) -> None:
        self._stats = {
            "raw_candidate_pairs": 0,
            "filtered_candidate_pairs": 0,
            "encoded_candidate_pairs": 0,
            "skipped_missing_markers": 0,
            "model_batches": 0,
            "predicted_relations": 0,
        }

    def get_stats(self) -> Dict[str, int]:
        return dict(self._stats)

    def extract(
        self,
        sentence_entities: Sequence[MedicalEntity],
        sentence_text: str,
        evidence_chunk_id: str,
    ) -> List[Dict]:
        if not self.enabled:
            return []
        try:
            tokenizer, model, device, id2predicate = _load_cblue_re_model(
                self.model_path,
                self.schema_path,
                self.cblue_root_path or None,
            )
            import torch
        except Exception:
            self._enabled = False
            return []

        unique_entities: List[MedicalEntity] = []
        seen = set()
        for entity in sentence_entities:
            key = (entity.canonical_name, entity.entity_type)
            if key in seen:
                continue
            seen.add(key)
            unique_entities.append(entity)

        sub_id = tokenizer.convert_tokens_to_ids("<s>")
        obj_id = tokenizer.convert_tokens_to_ids("<o>")
        if sub_id is None or obj_id is None or sub_id < 0 or obj_id < 0:
            return []

        text = _normalize_space(sentence_text)
        candidate_pairs, raw_pair_count = _build_relation_candidate_pairs(unique_entities)
        self._stats["raw_candidate_pairs"] += raw_pair_count
        self._stats["filtered_candidate_pairs"] += len(candidate_pairs)
        if not candidate_pairs:
            return []

        pair_text_cache: Dict[Tuple[str, str, str, str], Optional[str]] = {}
        examples: List[Tuple[MedicalEntity, MedicalEntity, str]] = []
        for subject, obj in candidate_pairs:
            cache_key = (
                subject.name,
                subject.canonical_name,
                obj.name,
                obj.canonical_name,
            )
            if cache_key not in pair_text_cache:
                pair_text_cache[cache_key] = (
                    _build_marked_relation_text(text, subject.name, obj.name)
                    or _build_marked_relation_text(text, subject.canonical_name, obj.canonical_name)
                )
            marked_text = pair_text_cache[cache_key]
            if not marked_text:
                self._stats["skipped_missing_markers"] += 1
                continue
            examples.append((subject, obj, marked_text))

        if not examples:
            return []

        rows: List[Dict] = []
        for batch_start in range(0, len(examples), self.batch_size):
            batch_examples = examples[batch_start : batch_start + self.batch_size]
            batch_texts = [item[2] for item in batch_examples]
            encoded = tokenizer(
                batch_texts,
                truncation=True,
                padding=True,
                max_length=256,
                return_tensors="pt",
            )
            input_ids = encoded["input_ids"].to(device)
            token_type_ids = encoded.get("token_type_ids")
            if token_type_ids is None:
                token_type_ids = torch.zeros_like(input_ids)
            else:
                token_type_ids = token_type_ids.to(device)
            attention_mask = encoded["attention_mask"].to(device)

            valid_indices: List[int] = []
            flags_data: List[List[int]] = []
            for idx, token_row in enumerate(input_ids.tolist()):
                if sub_id not in token_row or obj_id not in token_row:
                    self._stats["skipped_missing_markers"] += 1
                    continue
                flags_data.append([token_row.index(sub_id), token_row.index(obj_id)])
                valid_indices.append(idx)

            if not valid_indices:
                continue

            valid_input_ids = input_ids[valid_indices]
            valid_token_type_ids = token_type_ids[valid_indices]
            valid_attention_mask = attention_mask[valid_indices]
            flag = torch.tensor(flags_data, dtype=torch.long, device=device)

            with torch.no_grad():
                logits = model(
                    input_ids=valid_input_ids,
                    token_type_ids=valid_token_type_ids,
                    attention_mask=valid_attention_mask,
                    flag=flag,
                )
                probs = logits.softmax(dim=-1)

            self._stats["model_batches"] += 1
            self._stats["encoded_candidate_pairs"] += len(valid_indices)

            for batch_row_idx, original_idx in enumerate(valid_indices):
                subject, obj, _ = batch_examples[original_idx]
                pred_id = int(probs[batch_row_idx].argmax(dim=-1).item())
                confidence = float(probs[batch_row_idx][pred_id].item())
                if pred_id <= 0 or confidence < self.confidence_threshold:
                    continue
                raw_label = str(id2predicate.get(pred_id, "") or "")
                raw_predicate = raw_label.split("|", 1)[0]
                predicate = _map_cblue_predicate(raw_predicate)
                if not predicate:
                    continue
                self._stats["predicted_relations"] += 1
                rows.append(
                    {
                        "predicate": predicate,
                        "subject": subject.canonical_name,
                        "object": obj.canonical_name,
                        "weight": 1,
                        "confidence": confidence,
                        "evidence_chunk_id": evidence_chunk_id,
                        "evidence_text": text,
                        "source": "cblue_re",
                    }
                )
        return _merge_relation_rows(rows)


class MedicalRelationExtractor:
    def __init__(
        self,
        mode: str = "rule",
        relation_model_path: Optional[str] = None,
        relation_schema_path: Optional[str] = None,
        relation_confidence_threshold: float = 0.55,
        cblue_root_path: Optional[str] = None,
    ):
        self.mode = str(mode or "rule").lower()
        self.model_extractor: Optional[CBLUERelationExtractor] = None
        if self.mode in {"hybrid", "cblue"}:
            self.model_extractor = CBLUERelationExtractor(
                model_path=relation_model_path,
                schema_path=relation_schema_path,
                confidence_threshold=relation_confidence_threshold,
                cblue_root_path=cblue_root_path,
            )

    def extract(
        self,
        question_entities: Sequence[MedicalEntity],
        sentence_entities: Sequence[MedicalEntity],
        sentence_text: str,
        evidence_chunk_id: str,
    ) -> List[Dict]:
        rule_relations = extract_medical_relations(
            question_entities=question_entities,
            sentence_entities=sentence_entities,
            sentence_text=sentence_text,
            evidence_chunk_id=evidence_chunk_id,
        )
        if self.model_extractor is None or not self.model_extractor.enabled:
            return rule_relations
        model_relations = self.model_extractor.extract(
            sentence_entities=sentence_entities,
            sentence_text=sentence_text,
            evidence_chunk_id=evidence_chunk_id,
        )
        if self.mode == "cblue" and model_relations:
            return model_relations
        return _merge_relation_rows(rule_relations, model_relations)

    def reset_stats(self) -> None:
        if self.model_extractor is not None:
            self.model_extractor.reset_stats()

    def get_stats(self) -> Dict:
        if self.model_extractor is None:
            return {"mode": self.mode}
        return {
            "mode": self.mode,
            "model_enabled": bool(self.model_extractor.enabled),
            **self.model_extractor.get_stats(),
        }


@lru_cache(maxsize=4)
def get_default_relation_extractor(
    mode: str = "rule",
    relation_model_path: Optional[str] = None,
    relation_schema_path: Optional[str] = None,
    relation_confidence_threshold: float = 0.55,
    cblue_root_path: Optional[str] = None,
) -> MedicalRelationExtractor:
    return MedicalRelationExtractor(
        mode=mode,
        relation_model_path=relation_model_path,
        relation_schema_path=relation_schema_path,
        relation_confidence_threshold=relation_confidence_threshold,
        cblue_root_path=cblue_root_path,
    )


def entity_mentions_payload(entities: Sequence[MedicalEntity], role: str) -> List[Dict]:
    return [entity.to_mention(role=role) for entity in entities]


def _unique_entities_by_type(entities: Sequence[MedicalEntity], *entity_types: str) -> List[MedicalEntity]:
    wanted = set(entity_types)
    result: List[MedicalEntity] = []
    seen = set()
    for entity in entities:
        if entity.entity_type not in wanted:
            continue
        if entity.canonical_name in seen:
            continue
        seen.add(entity.canonical_name)
        result.append(entity)
    return result


def _add_relation(
    rows: Dict[Tuple[str, str, str], Dict],
    predicate: str,
    subject: str,
    obj: str,
    evidence_chunk_id: str,
    evidence_text: str,
    confidence: float,
):
    subject = normalize_entity_name(subject)
    obj = normalize_entity_name(obj)
    if not subject or not obj or subject == obj:
        return
    key = (predicate, subject, obj)
    existing = rows.get(key)
    if existing is None:
        rows[key] = {
            "predicate": predicate,
            "subject": subject,
            "object": obj,
            "weight": 1,
            "confidence": float(confidence),
            "evidence_chunk_id": evidence_chunk_id,
            "evidence_text": evidence_text,
        }
        return
    existing["weight"] += 1
    existing["confidence"] = max(float(existing["confidence"]), float(confidence))


def extract_medical_relations(
    question_entities: Sequence[MedicalEntity],
    sentence_entities: Sequence[MedicalEntity],
    sentence_text: str,
    evidence_chunk_id: str,
) -> List[Dict]:
    relation_rows: Dict[Tuple[str, str, str], Dict] = {}
    text = _normalize_space(sentence_text)
    if not text:
        return []

    q_symptoms = _unique_entities_by_type(question_entities, "Symptom", "WarningSign")
    q_diseases = _unique_entities_by_type(question_entities, "Disease")
    q_body_parts = _unique_entities_by_type(question_entities, "BodyPart")
    q_populations = _unique_entities_by_type(question_entities, "Population")

    s_diseases = _unique_entities_by_type(sentence_entities, "Disease")
    s_exams = _unique_entities_by_type(sentence_entities, "Exam", "LabTest")
    s_drugs = _unique_entities_by_type(sentence_entities, "Drug")
    s_treatments = _unique_entities_by_type(sentence_entities, "Treatment")
    s_departments = _unique_entities_by_type(sentence_entities, "Department")
    s_body_parts = _unique_entities_by_type(sentence_entities, "BodyPart")
    s_warning = _unique_entities_by_type(sentence_entities, "WarningSign", "Symptom")
    s_populations = _unique_entities_by_type(sentence_entities, "Population")

    location_subjects = [*q_symptoms, *q_diseases, *s_diseases]
    for subject in location_subjects:
        for body_part in [*q_body_parts, *s_body_parts]:
            _add_relation(
                relation_rows,
                "LOCATED_IN",
                subject.canonical_name,
                body_part.canonical_name,
                evidence_chunk_id,
                text,
                0.72,
            )

    if any(marker in text for marker in ("考虑", "可能", "提示", "不排除", "倾向于", "多见于")):
        for symptom in q_symptoms:
            for disease in s_diseases:
                _add_relation(
                    relation_rows,
                    "INDICATES_DISEASE",
                    symptom.canonical_name,
                    disease.canonical_name,
                    evidence_chunk_id,
                    text,
                    0.82,
                )

    if any(marker in text for marker in ("建议", "检查", "化验", "复查", "完善", "监测")):
        anchors = q_symptoms or q_diseases or s_diseases
        for anchor in anchors:
            for exam in s_exams:
                _add_relation(
                    relation_rows,
                    "RECOMMENDS_EXAM",
                    anchor.canonical_name,
                    exam.canonical_name,
                    evidence_chunk_id,
                    text,
                    0.78,
                )

    if any(marker in text for marker in ("服用", "口服", "使用", "应用", "吃", "可用", "可以用")):
        anchors = q_diseases or q_symptoms or s_diseases
        for anchor in anchors:
            for drug in s_drugs:
                _add_relation(
                    relation_rows,
                    "RECOMMENDS_DRUG",
                    anchor.canonical_name,
                    drug.canonical_name,
                    evidence_chunk_id,
                    text,
                    0.8,
                )

    if any(marker in text for marker in ("治疗", "缓解", "改善", "处理")):
        anchors = q_diseases or q_symptoms or s_diseases
        for anchor in anchors:
            for treatment in [*s_treatments, *s_drugs]:
                _add_relation(
                    relation_rows,
                    "TREATS",
                    treatment.canonical_name,
                    anchor.canonical_name,
                    evidence_chunk_id,
                    text,
                    0.74,
                )

    if any(marker in text for marker in ("就诊", "挂", "科")):
        anchors = q_diseases or q_symptoms or s_diseases
        for anchor in anchors:
            for department in s_departments:
                _add_relation(
                    relation_rows,
                    "BELONGS_TO_DEPARTMENT",
                    anchor.canonical_name,
                    department.canonical_name,
                    evidence_chunk_id,
                    text,
                    0.76,
                )

    if any(marker in text for marker in WARNING_HINTS):
        anchors = q_diseases or q_symptoms or s_diseases
        for anchor in anchors:
            for warning in s_warning:
                _add_relation(
                    relation_rows,
                    "HAS_WARNING_SIGN",
                    anchor.canonical_name,
                    warning.canonical_name,
                    evidence_chunk_id,
                    text,
                    0.77,
                )

    if any(marker in text for marker in NEGATION_HINTS):
        populations = q_populations or s_populations
        for population in populations:
            for treatment in [*s_drugs, *s_treatments]:
                _add_relation(
                    relation_rows,
                    "CONTRAINDICATED_FOR",
                    treatment.canonical_name,
                    population.canonical_name,
                    evidence_chunk_id,
                    text,
                    0.68,
                )

    sentence_entity_names = sorted(
        {
            normalize_entity_name(entity.canonical_name)
            for entity in [*question_entities, *sentence_entities]
            if normalize_entity_name(entity.canonical_name)
        }
    )
    for idx, subject in enumerate(sentence_entity_names):
        for obj in sentence_entity_names[idx + 1 :]:
            _add_relation(
                relation_rows,
                "RELATED",
                subject,
                obj,
                evidence_chunk_id,
                text,
                0.35,
            )

    return list(relation_rows.values())


def entities_to_payload(entities: Iterable[MedicalEntity]) -> List[Dict]:
    return [asdict(entity) for entity in entities]
