import json
import math
import os
import time
from collections import Counter
from typing import Dict, List, Literal, Tuple

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import streamlit_antd_components as sac
from st_aggrid import AgGrid, JsCode
from st_aggrid.grid_options_builder import GridOptionsBuilder
from streamlit_modal import Modal
from streamlit_antd_components.utils import ParseItems

from chatchat.settings import Settings
from chatchat.server.knowledge_base.medical_graph import (
    DEFAULT_CBLUE_ROOT,
    DEFAULT_MEDICAL_NER_MODEL_DIR,
    DEFAULT_MEDICAL_RELATION_MODEL_DIR,
    resolve_default_cmeie_schema,
)
from chatchat.server.knowledge_base.kb_service.base import (
    get_kb_details,
    get_kb_file_details,
)
from chatchat.server.knowledge_base.graph_db_router import resolve_graph_database
from chatchat.server.knowledge_base.utils import LOADER_DICT, get_file_path
from chatchat.server.utils import get_config_models, get_default_embedding

from chatchat.webui_pages.utils import *

# SENTENCE_SIZE = 100

cell_renderer = JsCode(
    """function(params) {if(params.value==true){return '✓'}else{return '×'}}"""
)


def config_aggrid(
    df: pd.DataFrame,
    columns: Dict[Tuple[str, str], Dict] = {},
    selection_mode: Literal["single", "multiple", "disabled"] = "single",
    use_checkbox: bool = False,
) -> GridOptionsBuilder:
    gb = GridOptionsBuilder.from_dataframe(df)
    gb.configure_column("No", width=40)
    for (col, header), kw in columns.items():
        gb.configure_column(col, header, wrapHeaderText=True, **kw)
    gb.configure_selection(
        selection_mode=selection_mode,
        use_checkbox=use_checkbox,
        pre_selected_rows=st.session_state.get("selected_rows", [0]),
    )
    gb.configure_pagination(
        enabled=True, paginationAutoPageSize=False, paginationPageSize=10
    )
    return gb


def file_exists(kb: str, selected_rows: List) -> Tuple[str, str]:
    """
    check whether a doc file exists in local knowledge base folder.
    return the file's name and path if it exists.
    """
    if selected_rows:
        file_name = selected_rows[0]["file_name"]
        file_path = get_file_path(kb, file_name)
        if os.path.isfile(file_path):
            return file_name, file_path
    return "", ""

def _normalize_inline_text(text: str) -> str:
    return " ".join(str(text or "").split())


def _truncate_text(text: str, max_len: int = 48) -> str:
    normalized = _normalize_inline_text(text)
    if len(normalized) <= max_len:
        return normalized
    return normalized[: max_len - 1] + "…"


def _safe_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _source_display_name(source: str) -> str:
    raw = str(source or "").strip()
    if not raw:
        return "未标注来源"
    normalized = raw.replace("\\", "/")
    return normalized.rsplit("/", 1)[-1] or normalized


def _build_chunk_lookup(chunks: List[Dict]) -> Dict[str, Dict]:
    lookup: Dict[str, Dict] = {}
    for idx, chunk in enumerate(chunks or []):
        chunk_id = str(chunk.get("chunk_id", "") or "")
        if not chunk_id:
            continue
        source_name = _source_display_name(chunk.get("source", ""))
        graph_unit_index = _safe_int(chunk.get("graph_unit_index"), idx)
        display_label = f"{source_name} · 片段 {graph_unit_index + 1}"
        lookup[chunk_id] = {
            "display_label": display_label,
            "source_name": source_name,
            "graph_unit_index": graph_unit_index + 1,
            "content_preview": _truncate_text(chunk.get("content", ""), 72),
            "content": str(chunk.get("content", "") or ""),
            "parent_chunk_id": str(chunk.get("parent_chunk_id", "") or ""),
        }
    return lookup


def _build_chunk_preview_df(chunks: List[Dict], show_internal_ids: bool = False) -> pd.DataFrame:
    rows = []
    for idx, chunk in enumerate(chunks or []):
        source_name = _source_display_name(chunk.get("source", ""))
        graph_unit_index = _safe_int(chunk.get("graph_unit_index"), idx) + 1
        row = {
            "文本块": f"{source_name} · 片段 {graph_unit_index}",
            "来源文件": source_name,
            "片段序号": graph_unit_index,
            "内容": str(chunk.get("content", "") or ""),
        }
        if show_internal_ids:
            row["内部ID"] = str(chunk.get("chunk_id", "") or "")
            row["父块ID"] = str(chunk.get("parent_chunk_id", "") or "")
        rows.append(row)
    return pd.DataFrame(rows)


def _build_entity_preview_df(entities: List[Dict]) -> pd.DataFrame:
    entity_names = [str(item.get("entity", "") or "") for item in entities or [] if item.get("entity")]
    return pd.DataFrame({"实体": entity_names})


def _extract_graph_summary(graph_data: Dict) -> Dict:
    summary = dict(graph_data.get("summary") or {})
    if summary:
        return summary
    return {
        "chunk_count": _safe_int(graph_data.get("chunks_count"), 0),
        "entity_count": _safe_int(graph_data.get("entities_count"), 0),
        "mentions_count": _safe_int(graph_data.get("mentions_count"), 0),
        "related_count": _safe_int(graph_data.get("related_count"), 0),
    }


def _build_relation_type_df(triples: List[Dict]) -> pd.DataFrame:
    counter = Counter()
    for row in triples or []:
        predicate = str(row.get("predicate", "") or "").strip()
        if predicate:
            counter[predicate] += 1
    total = sum(counter.values())
    rows = []
    for predicate, count in counter.most_common():
        ratio = f"{(count / total * 100):.1f}%" if total else "0.0%"
        rows.append({"关系类型": predicate, "数量": count, "占比": ratio})
    return pd.DataFrame(rows)


def _build_edge_preview_df(
    rows: List[Dict],
    chunk_lookup: Dict[str, Dict],
    show_internal_ids: bool = False,
) -> pd.DataFrame:
    display_rows = []
    for row in rows or []:
        predicate = str(row.get("predicate", "") or "")
        subject = str(row.get("subject", "") or "")
        object_raw = str(row.get("object", "") or "")
        weight = _safe_int(row.get("weight"), 1)

        if predicate == "MENTIONS":
            chunk_meta = chunk_lookup.get(object_raw, {})
            object_display = chunk_meta.get("display_label") or "文本块"
            object_type = "文本块"
            source_display = chunk_meta.get("source_name") or _source_display_name(row.get("object_source", ""))
            object_summary = chunk_meta.get("content_preview") or "-"
        else:
            object_display = object_raw
            object_type = "实体"
            source_display = _source_display_name(row.get("object_source", "")) if row.get("object_source") else "-"
            object_summary = "-"

        display_row = {
            "起点": subject,
            "关系": predicate,
            "终点": object_display,
            "终点类型": object_type,
            "来源文件": source_display,
            "终点摘要": object_summary,
            "权重": weight,
        }
        if show_internal_ids:
            display_row["内部终点ID"] = object_raw
        display_rows.append(display_row)
    return pd.DataFrame(display_rows)


def _list_focus_entities(triples: List[Dict]) -> List[str]:
    degree = Counter()
    for row in triples or []:
        predicate = str(row.get("predicate", "") or "")
        subject = str(row.get("subject", "") or "")
        obj = str(row.get("object", "") or "")
        if predicate == "MENTIONS":
            if subject:
                degree[subject] += 1
            continue
        if _is_entity_relation_predicate(predicate):
            if subject:
                degree[subject] += 1
            if obj:
                degree[obj] += 1
    return [name for name, _ in degree.most_common()]


def _is_entity_relation_predicate(predicate: str) -> bool:
    predicate = str(predicate or "").strip().upper()
    return bool(predicate) and predicate != "MENTIONS"


def _serialize_for_script(data: Dict) -> str:
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def _scroll_modal_to_anchor(anchor_id: str) -> None:
    components.html(
        f"""
        <script>
        const anchorId = {json.dumps(anchor_id, ensure_ascii=False)};
        const scrollToAnchor = () => {{
          const anchor = parent.document.getElementById(anchorId);
          if (anchor) {{
            anchor.scrollIntoView({{ behavior: "smooth", block: "start" }});
          }}
        }};
        setTimeout(scrollToAnchor, 80);
        </script>
        """,
        height=0,
        width=0,
    )


def _render_modal_overrides(modal_key: str, max_width: int = 920) -> None:
    st.markdown(
        f"""
        <style>
        section[data-testid="stSidebar"],
        div[data-testid="stSidebar"],
        header[data-testid="stHeader"] {{
            z-index: 1 !important;
        }}

        div[data-modal-container='true'][key='{modal_key}'] {{
            z-index: 300000 !important;
        }}

        div[data-modal-container='true'][key='{modal_key}']::before {{
            z-index: 299999 !important;
            background: rgba(15, 23, 42, 0.18) !important;
            pointer-events: none !important;
        }}

        div[data-modal-container='true'][key='{modal_key}'] > div:first-child {{
            width: min(82vw, {max_width}px) !important;
            max-width: min(82vw, {max_width}px) !important;
            position: relative;
            z-index: 300001 !important;
        }}

        div[data-modal-container='true'][key='{modal_key}'] > div:first-child > div:first-child {{
            max-height: 83vh;
            overflow-y: auto;
            position: relative;
            z-index: 300002 !important;
            pointer-events: auto !important;
            border-radius: 16px;
            border: 1px solid rgba(148, 163, 184, 0.35);
            box-shadow:
                0 18px 48px rgba(15, 23, 42, 0.18),
                0 2px 8px rgba(15, 23, 42, 0.08),
                inset 0 1px 0 rgba(255, 255, 255, 0.65);
            background:
                linear-gradient(180deg, rgba(255,255,255,0.98), rgba(248,250,252,0.98));
        }}

        div[data-modal-container='true'][key='{modal_key}'] > div > div:nth-child(2) {{
            display: none !important;
        }}

        div[data-modal-container='true'][key='{modal_key}'] .graph-preview-title {{
            font-size: 1.7rem;
            font-weight: 700;
            line-height: 1.15;
            letter-spacing: -0.02em;
            margin: 0;
            color: #0f172a;
        }}

        div[data-modal-container='true'][key='{modal_key}'] .graph-preview-section-title {{
            font-size: 1.15rem;
            font-weight: 600;
            line-height: 1.3;
            margin-top: 0.15rem;
            margin-bottom: 0;
            color: #111827;
        }}

        div[data-modal-container='true'][key='{modal_key}'] div[data-testid="stRadio"] {{
            margin-top: -0.55rem;
            margin-bottom: 0.1rem;
        }}

        div[data-modal-container='true'][key='{modal_key}'] div[data-testid="stRadio"] > div {{
            gap: 0.35rem;
        }}

        div[data-modal-container='true'][key='{modal_key}'] div[data-testid="stSlider"] {{
            margin-bottom: -0.45rem;
        }}

        div[data-modal-container='true'][key='{modal_key}'] button[kind="primary"] {{
            min-height: 2.2rem;
            height: 2.2rem;
            width: 2.2rem;
            border-radius: 999px;
            padding: 0;
            font-size: 1.05rem;
            font-weight: 700;
            background: linear-gradient(180deg, #ffffff, #f1f5f9);
            color: #334155;
            border: 1px solid rgba(148, 163, 184, 0.55);
            box-shadow: 0 4px 14px rgba(15, 23, 42, 0.12);
        }}

        div[data-modal-container='true'][key='{modal_key}'] button[kind="primary"]:hover {{
            border-color: rgba(100, 116, 139, 0.8);
            color: #0f172a;
        }}

        div[data-modal-container='true'][key='{modal_key}'] .graph-disabled-slider {{
            opacity: 0.75;
            margin-top: 0.25rem;
        }}

        div[data-modal-container='true'][key='{modal_key}'] .graph-disabled-slider-label {{
            font-size: 0.95rem;
            color: #6b7280;
            margin-bottom: 0.35rem;
        }}

        div[data-modal-container='true'][key='{modal_key}'] .graph-disabled-slider-track {{
            height: 6px;
            border-radius: 999px;
            background: linear-gradient(90deg, #e5e7eb, #d1d5db);
        }}

        div[data-modal-container='true'][key='{modal_key}'] .graph-disabled-slider-scale {{
            display: flex;
            justify-content: space-between;
            font-size: 0.85rem;
            color: #9ca3af;
            margin-top: 0.15rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def _build_force_graph_html(
    triples: List[Dict],
    chunk_lookup: Dict[str, Dict],
    focus_entity: str,
    related_limit: int,
    mention_limit: int,
) -> str:
    focus_entity = str(focus_entity or "").strip()
    if not focus_entity:
        return "<div style='padding:24px;color:#666;'>暂无可视化实体。</div>"
    chunk_payload = {
        chunk_id: {
            "display_label": meta.get("display_label", ""),
            "source_name": meta.get("source_name", ""),
            "content_preview": meta.get("content_preview", ""),
        }
        for chunk_id, meta in (chunk_lookup or {}).items()
    }
    payload = _serialize_for_script(
        {
            "triples": triples or [],
            "chunks": chunk_payload,
            "initial_center": focus_entity,
            "initial_related_limit": max(0, int(related_limit)),
            "initial_mention_limit": max(0, int(mention_limit)),
        }
    )

    return f"""
    <div id="kg-force-shell" style="font-family:Microsoft YaHei,sans-serif;margin-top:-8px;overflow:visible;">
      <div id="kg-force-controls" style="display:grid;grid-template-columns:1.15fr 1fr 1fr;gap:14px;align-items:start;margin-bottom:6px;padding-top:8px;overflow:visible;">
        <label style="display:flex;flex-direction:column;gap:6px;padding-top:0;overflow:visible;">
          <span style="display:block;min-height:20px;font-size:13px;font-weight:600;line-height:1.2;color:#334155;opacity:1;white-space:nowrap;">中心实体</span>
          <select id="kg-center-select" style="height:38px;border:1px solid #cbd5e1;border-radius:10px;padding:0 10px;background:#fff;color:#0f172a;font-size:14px;box-sizing:border-box;"></select>
        </label>
        <label style="display:flex;flex-direction:column;gap:3px;padding-top:0;overflow:visible;">
          <span id="kg-related-label" style="display:block;min-height:20px;font-size:13px;font-weight:600;line-height:1.2;color:#334155;opacity:1;white-space:nowrap;">显示关联实体数</span>
          <input id="kg-related-range" type="range" min="0" max="0" value="0" step="1" style="width:100%;margin-top:11px;accent-color:#2563eb;" />
          <div style="display:flex;justify-content:space-between;font-size:12px;line-height:1;color:#94a3b8;margin-top:1px;"><span id="kg-related-min">0</span><span id="kg-related-max">0</span></div>
        </label>
        <label style="display:flex;flex-direction:column;gap:3px;padding-top:0;overflow:visible;">
          <span id="kg-mention-label" style="display:block;min-height:20px;font-size:13px;font-weight:600;line-height:1.2;color:#334155;opacity:1;white-space:nowrap;">显示关联文本块数</span>
          <input id="kg-mention-range" type="range" min="0" max="0" value="0" step="1" style="width:100%;margin-top:11px;accent-color:#2563eb;" />
          <div style="display:flex;justify-content:space-between;font-size:12px;line-height:1;color:#94a3af;margin-top:1px;"><span id="kg-mention-min">0</span><span id="kg-mention-max">0</span></div>
        </label>
      </div>
      <div id="kg-force-root" style="width:100%;height:610px;background:#fafaf8;border:1px solid #e5e7eb;border-radius:14px;overflow:hidden;"></div>
    </div>
    <script src="https://cdn.jsdelivr.net/npm/d3@7"></script>
    <script>
    const payload = {payload};
    const root = document.getElementById("kg-force-root");
    const selectEl = document.getElementById("kg-center-select");
    const relatedRange = document.getElementById("kg-related-range");
    const mentionRange = document.getElementById("kg-mention-range");
    const relatedLabel = document.getElementById("kg-related-label");
    const mentionLabel = document.getElementById("kg-mention-label");
    const relatedMin = document.getElementById("kg-related-min");
    const relatedMax = document.getElementById("kg-related-max");
    const mentionMin = document.getElementById("kg-mention-min");
    const mentionMax = document.getElementById("kg-mention-max");

    const width = root.clientWidth || 920;
    const height = root.clientHeight || 610;
    const centerX = width / 2;
    const centerY = height / 2;
    const chunkLookup = payload.chunks || {{}};

    const relatedMap = new Map();
    const mentionsMap = new Map();
    const entityDegree = new Map();

    const pushMap = (map, key, value) => {{
      if (!map.has(key)) {{
        map.set(key, []);
      }}
      map.get(key).push(value);
    }};

    const bumpDegree = (entity, amount) => {{
      entityDegree.set(entity, Number(entityDegree.get(entity) || 0) + amount);
    }};

    (payload.triples || []).forEach((row) => {{
      const predicate = String(row.predicate || "");
      const subject = String(row.subject || "");
      const objectValue = String(row.object || "");
      const weight = Number(row.weight || 1);
      if (predicate !== "MENTIONS" && subject && objectValue) {{
        const relationLabel = predicate || "RELATED";
        pushMap(relatedMap, subject, {{ entity: objectValue, weight, predicate: relationLabel }});
        pushMap(relatedMap, objectValue, {{ entity: subject, weight, predicate: relationLabel }});
        bumpDegree(subject, weight);
        bumpDegree(objectValue, weight);
      }} else if (predicate === "MENTIONS" && subject && objectValue) {{
        const chunkMeta = chunkLookup[objectValue] || {{}};
        pushMap(mentionsMap, subject, {{
          chunkId: objectValue,
          display_label: chunkMeta.display_label || objectValue,
          source_name: chunkMeta.source_name || "",
          content_preview: chunkMeta.content_preview || "",
        }});
        bumpDegree(subject, 1);
      }}
    }});

    const entityOptions = Array.from(new Set([
      payload.initial_center || "",
      ...Array.from(relatedMap.keys()),
      ...Array.from(mentionsMap.keys()),
    ].filter(Boolean))).sort((a, b) => {{
      const degreeDiff = Number(entityDegree.get(b) || 0) - Number(entityDegree.get(a) || 0);
      return degreeDiff || a.localeCompare(b);
    }});

    entityOptions.forEach((entity) => {{
      const option = document.createElement("option");
      option.value = entity;
      option.textContent = entity;
      selectEl.appendChild(option);
    }});

    const dedupeEntities = (items) => {{
      const byName = new Map();
      (items || []).forEach((item) => {{
        const key = item.entity;
        const prev = byName.get(key);
        if (!prev || Number(item.weight || 1) > Number(prev.weight || 1)) {{
          byName.set(key, item);
        }}
      }});
      return Array.from(byName.values()).sort((a, b) => Number(b.weight || 1) - Number(a.weight || 1) || a.entity.localeCompare(b.entity));
    }};

    const dedupeChunks = (items) => {{
      const byId = new Map();
      (items || []).forEach((item) => {{
        if (!byId.has(item.chunkId)) {{
          byId.set(item.chunkId, item);
        }}
      }});
      return Array.from(byId.values());
    }};

    const currentStats = (center) => ({{
      relatedMax: dedupeEntities(relatedMap.get(center) || []).length,
      mentionMax: dedupeChunks(mentionsMap.get(center) || []).length,
    }});

    const setSliderVisualState = (rangeEl, minEl, maxEl, labelEl, maxValue, currentValue) => {{
      rangeEl.min = 0;
      rangeEl.max = Math.max(0, maxValue);
      rangeEl.value = Math.max(0, Math.min(currentValue, maxValue));
      rangeEl.disabled = maxValue === 0;
      minEl.textContent = "0";
      maxEl.textContent = String(maxValue);
      const muted = maxValue === 0;
      labelEl.style.color = muted ? "#94a3b8" : "#475569";
      labelEl.style.fontSize = "13px";
      rangeEl.style.opacity = muted ? "0.45" : "1";
      rangeEl.style.cursor = muted ? "not-allowed" : "pointer";
      rangeEl.style.accentColor = muted ? "#cbd5e1" : "#2563eb";
    }};

    const makeNodeTitle = (node) => {{
      if (node.kind.startsWith("chunk")) {{
        return ["文本块：" + node.fullLabel, node.source ? "来源：" + node.source : "", node.preview ? "摘要：" + node.preview : ""]
          .filter(Boolean)
          .join("\\n");
      }}
      return node.kind === "focus"
        ? "中心实体：" + node.fullLabel + "\\n双击实体可切换为中心"
        : "实体：" + node.fullLabel + "\\n双击可切换为中心实体";
    }};

    const buildGraph = (centerEntity, relatedLimit, mentionLimit) => {{
      const center = String(centerEntity || payload.initial_center || "").trim();
      if (!center) {{
        return {{ nodes: [], links: [], center }};
      }}

      const secondaryRelatedPerEntity = relatedLimit > 0 ? Math.max(1, Math.min(3, Math.ceil(relatedLimit / 3))) : 0;
      const secondaryMentionsPerEntity = mentionLimit > 0 ? Math.max(1, Math.min(2, mentionLimit)) : 0;

      const nodes = [];
      const links = [];
      const nodeMap = new Map();
      const linkSeen = new Set();
      const usedEntityNames = new Set([center]);

      const ensureNode = (node) => {{
        if (!nodeMap.has(node.id)) {{
          node.title = makeNodeTitle(node);
          nodeMap.set(node.id, node);
          nodes.push(node);
        }}
      }};

      const ensureLink = (source, target, label, linkType) => {{
        const key = [source, target, label, linkType].join("|");
        if (!linkSeen.has(key)) {{
          linkSeen.add(key);
          links.push({{ source, target, label, type: linkType }});
        }}
      }};

      ensureNode({{
        id: `entity::${{center}}`,
        fullLabel: center,
        label: center,
        kind: "focus",
      }});

      const primaryRelated = dedupeEntities(relatedMap.get(center) || []).slice(0, relatedLimit);
      primaryRelated.forEach((item) => {{
        const id = `entity::${{item.entity}}`;
        ensureNode({{
          id,
          fullLabel: item.entity,
          label: item.entity,
          kind: "entity-primary",
          weight: item.weight,
        }});
        usedEntityNames.add(item.entity);
        const primaryRelationLabel = item.predicate || "RELATED";
        ensureLink(`entity::${{center}}`, id, item.weight > 1 ? `${{primaryRelationLabel}} (${{item.weight}})` : primaryRelationLabel, "related-primary");
      }});

      primaryRelated.forEach((item) => {{
        const secondaries = dedupeEntities(relatedMap.get(item.entity) || [])
          .filter((candidate) => candidate.entity !== center)
          .slice(0, secondaryRelatedPerEntity);
        secondaries.forEach((candidate) => {{
          const id = `entity::${{candidate.entity}}`;
          const kind = usedEntityNames.has(candidate.entity) ? "entity-primary" : "entity-secondary";
          ensureNode({{
            id,
            fullLabel: candidate.entity,
            label: candidate.entity,
            kind,
            weight: candidate.weight,
          }});
          usedEntityNames.add(candidate.entity);
          const secondaryRelationLabel = candidate.predicate || "RELATED";
          ensureLink(`entity::${{item.entity}}`, id, candidate.weight > 1 ? `${{secondaryRelationLabel}} (${{candidate.weight}})` : secondaryRelationLabel, "related-secondary");
        }});
      }});

      const addChunkNodes = (entityName, chunkItems, kind, prefix) => {{
        dedupeChunks(chunkItems).forEach((chunk) => {{
          const id = `chunk::${{chunk.chunkId}}`;
          ensureNode({{
            id,
            fullLabel: chunk.display_label || chunk.chunkId,
            label: chunk.display_label || chunk.chunkId,
            source: chunk.source_name || "",
            preview: chunk.content_preview || "",
            kind,
          }});
          ensureLink(`entity::${{entityName}}`, id, "MENTIONS", prefix);
        }});
      }};

      addChunkNodes(center, (mentionsMap.get(center) || []).slice(0, mentionLimit), "chunk-primary", "mentions-primary");
      primaryRelated.forEach((item) => {{
        addChunkNodes(
          item.entity,
          (mentionsMap.get(item.entity) || []).slice(0, secondaryMentionsPerEntity),
          "chunk-secondary",
          "mentions-secondary"
        );
      }});

      const assignRing = (items, radius) => {{
        items.forEach((node, index) => {{
          const angle = (2 * Math.PI * index) / Math.max(1, items.length);
          node.targetX = centerX + radius * Math.cos(angle);
          node.targetY = centerY + radius * Math.sin(angle);
        }});
      }};

      const buckets = {{
        "entity-primary": [],
        "entity-secondary": [],
        "chunk-primary": [],
        "chunk-secondary": [],
      }};

      nodes.forEach((node) => {{
        if (node.kind === "focus") {{
          node.targetX = centerX;
          node.targetY = centerY;
        }} else if (buckets[node.kind]) {{
          buckets[node.kind].push(node);
        }}
      }});

      assignRing(buckets["entity-primary"], 150);
      assignRing(buckets["chunk-primary"], 230);
      assignRing(buckets["entity-secondary"], 300);
      assignRing(buckets["chunk-secondary"], 370);

      return {{ nodes, links, center }};
    }};

    let simulation = null;
    let currentCenter = payload.initial_center || entityOptions[0] || "";
    let currentRelatedLimit = payload.initial_related_limit || 0;
    let currentMentionLimit = payload.initial_mention_limit || 0;

    const svg = d3.select(root).append("svg")
      .attr("width", width)
      .attr("height", height)
      .style("font-family", "Microsoft YaHei, sans-serif");

    const viewport = svg.append("g");
    svg.call(d3.zoom().scaleExtent([0.5, 2.5]).on("zoom", (event) => {{
      viewport.attr("transform", event.transform);
    }}));

    const defs = svg.append("defs");
    const shadow = defs.append("filter").attr("id", "node-shadow");
    shadow.append("feDropShadow")
      .attr("dx", 0)
      .attr("dy", 6)
      .attr("stdDeviation", 6)
      .attr("flood-color", "rgba(15, 23, 42, 0.18)");

    const colorMap = {{
      focus: "#e76f51",
      "entity-primary": "#f28482",
      "entity-secondary": "#f8ad9d",
      "chunk-primary": "#90e0ef",
      "chunk-secondary": "#c7f9ff",
    }};

    const radiusMap = {{
      focus: 28,
      "entity-primary": 21,
      "entity-secondary": 18,
      "chunk-primary": 17,
      "chunk-secondary": 15,
    }};

    const syncControls = (centerEntity, keepValues = true) => {{
      currentCenter = centerEntity;
      selectEl.value = centerEntity;
      const stats = currentStats(centerEntity);
      currentRelatedLimit = keepValues ? Math.min(currentRelatedLimit, stats.relatedMax) : Math.min(payload.initial_related_limit || 0, stats.relatedMax);
      currentMentionLimit = keepValues ? Math.min(currentMentionLimit, stats.mentionMax) : Math.min(payload.initial_mention_limit || 0, stats.mentionMax);
      setSliderVisualState(relatedRange, relatedMin, relatedMax, relatedLabel, stats.relatedMax, currentRelatedLimit);
      setSliderVisualState(mentionRange, mentionMin, mentionMax, mentionLabel, stats.mentionMax, currentMentionLimit);
      currentRelatedLimit = Number(relatedRange.value || 0);
      currentMentionLimit = Number(mentionRange.value || 0);
    }};

    const renderGraph = () => {{
      const graph = buildGraph(currentCenter, currentRelatedLimit, currentMentionLimit);
      viewport.selectAll("*").remove();
      if (simulation) {{
        simulation.stop();
      }}

      const nodes = graph.nodes.map((node) => ({{
        ...node,
        x: node.targetX || centerX,
        y: node.targetY || centerY,
        radius: radiusMap[node.kind] || 16,
      }}));
      const links = graph.links.map((link) => ({{ ...link }}));

      simulation = d3.forceSimulation(nodes)
        .force("link", d3.forceLink(links).id((d) => d.id).distance((d) => d.type.includes("mentions") ? 160 : 132).strength(0.82))
        .force("charge", d3.forceManyBody().strength((d) => d.kind === "focus" ? -1350 : d.kind.includes("entity") ? -850 : -420))
        .force("collision", d3.forceCollide().radius((d) => d.radius + 16))
        .force("x", d3.forceX((d) => d.targetX || centerX).strength((d) => d.kind === "focus" ? 0.6 : 0.14))
        .force("y", d3.forceY((d) => d.targetY || centerY).strength((d) => d.kind === "focus" ? 0.6 : 0.14));

      const link = viewport.append("g")
        .attr("stroke-linecap", "round")
        .selectAll("line")
        .data(links)
        .join("line")
        .attr("stroke", (d) => d.type.includes("mentions") ? "#94a3b8" : "#ef4444")
        .attr("stroke-width", (d) => d.type === "related-primary" ? 2.8 : 1.8)
        .attr("opacity", 0.88);

      link.append("title").text((d) => d.label);

      const linkLabel = viewport.append("g")
        .selectAll("text")
        .data(links)
        .join("text")
        .text((d) => d.label)
        .attr("font-size", 10)
        .attr("fill", (d) => d.type.includes("mentions") ? "#64748b" : "#b91c1c")
        .attr("text-anchor", "middle")
        .attr("dominant-baseline", "central")
        .attr("paint-order", "stroke")
        .attr("stroke", "#ffffff")
        .attr("stroke-width", 3)
        .attr("stroke-linejoin", "round")
        .attr("pointer-events", "none")
        .attr("opacity", 0.92);

      const label = viewport.append("g")
        .selectAll("text")
        .data(nodes)
        .join("text")
        .text((d) => d.kind.startsWith("chunk") ? (d.label.length > 14 ? d.label.slice(0, 13) + "…" : d.label) : d.label)
        .attr("font-size", (d) => d.kind === "focus" ? 14 : 12)
        .attr("fill", "#1f2937")
        .attr("text-anchor", "middle")
        .attr("dominant-baseline", "middle")
        .attr("pointer-events", "none");

      const node = viewport.append("g")
        .selectAll("circle")
        .data(nodes)
        .join("circle")
        .attr("r", (d) => d.radius)
        .attr("fill", (d) => colorMap[d.kind] || "#cbd5f5")
        .attr("stroke", "#ffffff")
        .attr("stroke-width", 2)
        .attr("filter", "url(#node-shadow)")
        .style("cursor", (d) => d.kind.startsWith("entity") || d.kind === "focus" ? "pointer" : "grab");

      node.append("title").text((d) => d.title);

      const drag = d3.drag()
        .on("start", (event, d) => {{
          if (!event.active) simulation.alphaTarget(0.3).restart();
          d.fx = d.x;
          d.fy = d.y;
        }})
        .on("drag", (event, d) => {{
          d.fx = event.x;
          d.fy = event.y;
        }})
        .on("end", (event, d) => {{
          if (!event.active) simulation.alphaTarget(0.06);
          d.fx = null;
          d.fy = null;
        }});

      node.call(drag);
      node.on("dblclick", (event, d) => {{
        if (d.kind.startsWith("entity") && d.fullLabel) {{
          event.stopPropagation();
          syncControls(d.fullLabel, false);
          renderGraph();
        }}
      }});

      simulation.on("tick", () => {{
        link
          .attr("x1", (d) => d.source.x)
          .attr("y1", (d) => d.source.y)
          .attr("x2", (d) => d.target.x)
          .attr("y2", (d) => d.target.y);

        linkLabel
          .attr("x", (d) => (d.source.x + d.target.x) / 2)
          .attr("y", (d) => (d.source.y + d.target.y) / 2 - 6);

        node
          .attr("cx", (d) => d.x)
          .attr("cy", (d) => d.y);

        label
          .attr("x", (d) => d.x)
          .attr("y", (d) => d.y + d.radius + 14);
      }});
    }};

    selectEl.addEventListener("change", (event) => {{
      syncControls(event.target.value, false);
      renderGraph();
    }});

    relatedRange.addEventListener("input", (event) => {{
      currentRelatedLimit = Number(event.target.value || 0);
      renderGraph();
    }});

    mentionRange.addEventListener("input", (event) => {{
      currentMentionLimit = Number(event.target.value || 0);
      renderGraph();
    }});

    syncControls(currentCenter, false);
    renderGraph();
    </script>
    """


def knowledge_base_page(api: ApiRequest, is_lite: bool = None):
    try:
        kb_list = {x["kb_name"]: x for x in get_kb_details()}
    except Exception as e:
        st.error(
            "获取知识库信息错误，请检查是否已按照 `README.md` 中 `4 知识库初始化与迁移` 步骤完成初始化或迁移，或是否为数据库连接错误。"
        )
        st.stop()
    kb_names = list(kb_list.keys())

    if (
        "selected_kb_name" in st.session_state
        and st.session_state["selected_kb_name"] in kb_names
    ):
        selected_kb_index = kb_names.index(st.session_state["selected_kb_name"])
    else:
        selected_kb_index = 0

    if "selected_kb_info" not in st.session_state:
        st.session_state["selected_kb_info"] = ""

    def format_selected_kb(kb_name: str) -> str:
        if kb := kb_list.get(kb_name):
            return f"{kb_name} ({kb['vs_type']} @ {kb['embed_model']})"
        else:
            return kb_name

    selected_kb = st.selectbox(
        "请选择或新建知识库：",
        kb_names + ["新建知识库"],
        format_func=format_selected_kb,
        index=selected_kb_index,
    )

    if selected_kb == "新建知识库":
        with st.form("新建知识库"):
            kb_name = st.text_input(
                "知识库名称",
                placeholder="请输入新的知识库名称",
                key="kb_name",
            )
            kb_info = st.text_input(
                "知识库简介",
                placeholder="用于描述知识库内容，便于后续 Agent 识别",
                key="kb_info",
            )
            kb_type = st.selectbox(
                "知识库类型",
                ["generic_file", "qa_separated"],
                format_func=lambda x: "通用文件" if x == "generic_file" else "QA分离",
                key="kb_type",
            )

            col0, _ = st.columns([3, 1])
            vs_types = list(Settings.kb_settings.kbs_config.keys())
            vs_type = col0.selectbox(
                "向量库类型",
                vs_types,
                index=vs_types.index(Settings.kb_settings.DEFAULT_VS_TYPE),
                key="vs_type",
            )

            col1, _ = st.columns([3, 1])
            with col1:
                embed_models = list(get_config_models(model_type="embed"))
                index = 0
                if get_default_embedding() in embed_models:
                    index = embed_models.index(get_default_embedding())
                embed_model = st.selectbox("Embeddings 模型", embed_models, index)

            if kb_type == "qa_separated":
                st.info(
                    "QA 分离知识库要求上传固定格式的 question.csv 与 answer.csv。"
                    "向量化默认仅针对 question.csv，答案文件将在问答阶段按 question_id 回填。"
                )

            submit_create_kb = st.form_submit_button(
                "新建",
                use_container_width=True,
            )

        if submit_create_kb:
            if not kb_name or not kb_name.strip():
                st.error("知识库名称不能为空")
            elif kb_name in kb_list:
                st.error(f"名为 {kb_name} 的知识库已存在")
            elif embed_model is None:
                st.error("请选择 Embedding 模型")
            else:
                ret = api.create_knowledge_base(
                    knowledge_base_name=kb_name,
                    vector_store_type=vs_type,
                    embed_model=embed_model,
                    kb_info=kb_info,
                    kb_type=kb_type,
                )
                st.toast(ret.get("msg", " "))
                st.session_state["selected_kb_name"] = kb_name
                st.session_state["selected_kb_info"] = kb_info
                st.rerun()

    elif selected_kb:
        kb = selected_kb
        kb_type = str((kb_list.get(kb) or {}).get("kb_type") or "generic_file")
        st.session_state["selected_kb_info"] = kb_list[kb]["kb_info"]
        files = []
        qa_question_file = None
        qa_answer_file = None

        kb_info = st.text_area(
            "知识库介绍：",
            value=st.session_state["selected_kb_info"],
            max_chars=None,
            key=None,
            help=None,
            on_change=None,
            args=None,
            kwargs=None,
        )

        if kb_info != st.session_state["selected_kb_info"]:
            st.session_state["selected_kb_info"] = kb_info
            api.update_kb_info(kb, kb_info)

        if kb_type == "qa_separated":
            st.info(
                "当前知识库类型为 QA 分离。请分别上传 question.csv 与 answer.csv；"
                "系统将默认只向量化问题文件，图谱构建仍会同时使用问题与答案文件。"
            )
            qa_upload_cols = st.columns(2)
            qa_question_file = qa_upload_cols[0].file_uploader(
                "上传问题文件 question.csv",
                ["csv"],
                accept_multiple_files=False,
                key=f"{kb}_qa_question_upload",
            )
            qa_answer_file = qa_upload_cols[1].file_uploader(
                "上传答案文件 answer.csv",
                ["csv"],
                accept_multiple_files=False,
                key=f"{kb}_qa_answer_upload",
            )
            with st.expander("文件处理配置", expanded=True):
                st.caption(
                    "QA 分离知识库会固定使用问题文件进行向量化，并在问答时按 question_id "
                    "回填答案；答案文件同时参与医疗图谱构建。"
                )
                qa_cfg_cols = st.columns(3)
                qa_cfg_cols[0].text_input("问题文件", value="question.csv", disabled=True)
                qa_cfg_cols[1].text_input("答案文件", value="answer.csv", disabled=True)
                qa_cfg_cols[2].number_input(
                    "默认回填答案数",
                    min_value=1,
                    max_value=10,
                    value=2,
                    key=f"{kb}_qa_default_answers",
                    disabled=True,
                )
            chunk_size = Settings.kb_settings.CHUNK_SIZE
            chunk_overlap = Settings.kb_settings.OVERLAP_SIZE
            zh_title_enhance = Settings.kb_settings.ZH_TITLE_ENHANCE
        else:
            files = st.file_uploader(
                "上传知识文件：",
                [i for ls in LOADER_DICT.values() for i in ls],
                accept_multiple_files=True,
            )
            with st.expander(
                "文件处理配置",
                expanded=True,
            ):
                cols = st.columns(3)
                chunk_size = cols[0].number_input("文本切片长度", 1, 1000, Settings.kb_settings.CHUNK_SIZE)
                chunk_overlap = cols[1].number_input(
                    "切片重叠长度", 0, chunk_size, Settings.kb_settings.OVERLAP_SIZE
                )
                cols[2].write("")
                cols[2].write("")
                zh_title_enhance = cols[2].checkbox("启用中文标题增强", Settings.kb_settings.ZH_TITLE_ENHANCE)

        upload_button_slot = st.container()

        graph_defaults = api.get_graph_config_recommendation() or {}
        if not graph_defaults:
            graph_defaults = {
                "split_mode": "window",
                "graph_chunk_size": 100,
                "graph_chunk_overlap": 20,
                "min_unit_chars": 20,
                "top_entities_per_chunk": 4,
                "min_cooccur": 4,
                "relation_window": 1,
                "template_terms": [
                    "患者提问",
                    "医生解答",
                    "医生回答",
                    "问题描述",
                    "病情描述",
                    "解答1",
                    "解答2",
                    "解答3",
                    "指导意见",
                    "建议",
                    "您好",
                    "你好",
                    "text",
                ],
                "stopwords": [
                    "患者",
                    "提问",
                    "医生",
                    "解答",
                    "回答",
                    "描述",
                    "建议",
                    "您好",
                    "你好",
                    "意见",
                    "指导",
                    "情况",
                    "问题",
                    "可能",
                    "一般",
                    "这种",
                    "可以",
                    "需要",
                    "text",
                ],
            }

        graph_state_key = f"graph_preview_{kb}"
        graph_modal_key = f"{graph_state_key}_modal"
        graph_modal = Modal("", key=graph_modal_key, max_width=840, padding=14)
        with st.expander("图谱处理配置", expanded=False):
            gcols = st.columns(4)
            auto_build_graph = gcols[0].checkbox("向量化完成后自动构建图谱", value=True)
            graph_split_mode = gcols[1].selectbox(
                "图谱切分模式",
                options=["window", "sentence"],
                index=0 if graph_defaults.get("split_mode", "window") == "window" else 1,
                format_func=lambda x: "窗口切分（80-150字）" if x == "window" else "按句切分",
            )
            graph_chunk_size = gcols[2].number_input(
                "图谱切片长度",
                min_value=40,
                max_value=400,
                value=int(graph_defaults.get("graph_chunk_size", 120)),
                step=10,
            )
            graph_chunk_overlap = gcols[3].number_input(
                "图谱切片重叠长度",
                min_value=0,
                max_value=int(graph_chunk_size - 1),
                value=min(int(graph_defaults.get("graph_chunk_overlap", 30)), int(graph_chunk_size - 1)),
                step=5,
            )

            gcols2 = st.columns(4)
            min_unit_chars = gcols2[0].number_input(
                "最小图谱单元字数",
                min_value=5,
                max_value=200,
                value=int(graph_defaults.get("min_unit_chars", 30)),
                step=5,
            )
            top_entities_per_chunk = gcols2[1].number_input(
                "每个单元最多实体数",
                min_value=1,
                max_value=10,
                value=int(graph_defaults.get("top_entities_per_chunk", 4)),
                step=1,
            )
            min_cooccur = gcols2[2].number_input(
                "RELATED 最小共现次数",
                min_value=1,
                max_value=20,
                value=int(graph_defaults.get("min_cooccur", 3)),
                step=1,
            )
            relation_window = gcols2[3].number_input(
                "相邻单元窗口",
                min_value=0,
                max_value=5,
                value=int(graph_defaults.get("relation_window", 1)),
                step=1,
                help="0：仅句内/单元内关系；1：包含相邻单元关系",
            )

            default_template_terms = ", ".join(graph_defaults.get("template_terms", []))
            default_stopwords = ", ".join(graph_defaults.get("stopwords", []))
            template_terms = st.text_area("模板词过滤（逗号分隔）", value=default_template_terms, height=70)
            stopwords = st.text_area("停用词过滤（逗号分隔）", value=default_stopwords, height=70)
            relation_extractor_mode = "rule"
            relation_confidence_threshold = 0.60
            answer_sentence_max_chars = 140
            graph_answers_per_question = 2
            relation_model_path = str(DEFAULT_MEDICAL_RELATION_MODEL_DIR)
            relation_schema_path = str(resolve_default_cmeie_schema() or "")
            cblue_root_path = str(DEFAULT_CBLUE_ROOT)
            ner_model_path = str(DEFAULT_MEDICAL_NER_MODEL_DIR)

            if kb_type == "qa_separated":
                st.caption(
                    "QA 分离知识库图谱会自动读取 question.csv 与 answer.csv；"
                    "图模式固定为 medical_qa，并优先使用第二阶段医疗关系抽取模型。"
                )
                qa_graph_cols_1 = st.columns(4)
                relation_extractor_mode = qa_graph_cols_1[0].selectbox(
                    "关系抽取模式",
                    options=["rule", "hybrid", "cblue"],
                    index=1,
                    format_func=lambda x: {
                        "rule": "规则版",
                        "hybrid": "混合版",
                        "cblue": "监督模型优先",
                    }[x],
                )
                relation_confidence_threshold = qa_graph_cols_1[1].slider(
                    "关系置信度阈值",
                    min_value=0.0,
                    max_value=1.0,
                    value=0.60,
                    step=0.01,
                )
                answer_sentence_max_chars = qa_graph_cols_1[2].number_input(
                    "答案句最大字符数",
                    min_value=40,
                    max_value=400,
                    value=140,
                    step=10,
                )
                graph_answers_per_question = qa_graph_cols_1[3].number_input(
                    "图谱使用答案上限",
                    min_value=1,
                    max_value=10,
                    value=2,
                    step=1,
                )
                qa_graph_cols_2 = st.columns(4)
                qa_graph_cols_2[0].text_input("图谱模式", value="medical_qa", disabled=True)
                qa_graph_cols_2[1].text_input("NER 模型路径", value=ner_model_path, disabled=True)
                qa_graph_cols_2[2].text_input("关系模型路径", value=relation_model_path, disabled=True)
                qa_graph_cols_2[3].text_input("Schema 路径", value=relation_schema_path, disabled=True)
                st.text_input("CBLUE 根目录", value=cblue_root_path, disabled=True)

            gcols3 = st.columns(4)
            neo4j_uri = gcols3[0].text_input("Neo4j 地址", value=os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687"))
            neo4j_user = gcols3[1].text_input("Neo4j 用户名", value=os.getenv("NEO4J_USER", "neo4j"))
            neo4j_database = gcols3[2].text_input(
                "Neo4j 数据库名",
                value=resolve_graph_database(kb, os.getenv("NEO4J_DATABASE", "neo4j")),
            )
            neo4j_password = gcols3[3].text_input(
                "Neo4j 密码",
                value=st.session_state.get("neo4j_password", os.getenv("NEO4J_PASSWORD", "")),
                type="password",
            )
            st.session_state["neo4j_password"] = neo4j_password

            gcols4 = st.columns(3)
            clear_existing_graph = gcols4[0].checkbox("构建前清空当前知识库图谱", value=True)
            graph_batch_size = gcols4[1].number_input("图谱写入批大小", min_value=10, max_value=1000, value=200, step=10)
            max_source_chunks = gcols4[2].number_input("最大源切片数（0 表示全部）", min_value=0, max_value=1000000, value=0, step=100)

        # Place graph action buttons right below graph config.
        graph_action_slot = st.container()

        with upload_button_slot:
            if kb_type == "qa_separated":
                qa_btn_cols = st.columns(2)
                if qa_btn_cols[0].button("上传问题文件", disabled=qa_question_file is None, use_container_width=True):
                    ret = api.upload_qa_kb_docs(
                        qa_question_file,
                        knowledge_base_name=kb,
                        file_role="question",
                        override=True,
                        to_vector_store=True,
                    )
                    if msg := check_success_msg(ret):
                        st.toast(msg)
                    elif msg := check_error_msg(ret):
                        st.toast(msg)
                    st.rerun()
                if qa_btn_cols[1].button("上传答案文件", disabled=qa_answer_file is None, use_container_width=True):
                    ret = api.upload_qa_kb_docs(
                        qa_answer_file,
                        knowledge_base_name=kb,
                        file_role="answer",
                        override=True,
                        to_vector_store=True,
                    )
                    if msg := check_success_msg(ret):
                        st.toast(msg)
                    elif msg := check_error_msg(ret):
                        st.toast(msg)
                    st.rerun()
            else:
                if st.button(
                    "添加文件到知识库",
                    disabled=len(files) == 0,
                ):
                    ret = api.upload_kb_docs(
                        files,
                        knowledge_base_name=kb,
                        override=True,
                        chunk_size=chunk_size,
                        chunk_overlap=chunk_overlap,
                        zh_title_enhance=zh_title_enhance,
                    )
                    if msg := check_success_msg(ret):
                        st.toast(msg)
                        if auto_build_graph:
                            graph_ret = api.build_kb_graph(
                                knowledge_base_name=kb,
                                neo4j_uri=neo4j_uri,
                                neo4j_user=neo4j_user,
                                neo4j_password=neo4j_password,
                                neo4j_database=neo4j_database,
                                graph_mode="generic",
                                split_mode=graph_split_mode,
                                graph_chunk_size=int(graph_chunk_size),
                                graph_chunk_overlap=int(graph_chunk_overlap),
                                min_unit_chars=int(min_unit_chars),
                                top_entities_per_chunk=int(top_entities_per_chunk),
                                min_cooccur=int(min_cooccur),
                                relation_window=int(relation_window),
                                template_terms=template_terms,
                                stopwords=stopwords,
                                clear_existing=clear_existing_graph,
                                max_source_chunks=int(max_source_chunks) if max_source_chunks > 0 else None,
                                batch_size=int(graph_batch_size),
                            )
                            if gmsg := check_success_msg(graph_ret):
                                st.toast(gmsg)
                            elif gmsg := check_error_msg(graph_ret):
                                st.toast(gmsg)
                    elif msg := check_error_msg(ret):
                        st.toast(msg)

        st.divider()

        # 知识库详情
        # st.info("请选择文件，点击按钮进行操作。")
        doc_details = pd.DataFrame(get_kb_file_details(kb))
        selected_rows = []
        if not len(doc_details):
            st.info(f"知识库 `{kb}` 中暂无文件")
        else:
            st.write(f"知识库 `{kb}` 中已有文件:")
            st.info("知识库中包含源文件与向量库，请从下表中选择文件后操作")
            doc_details.drop(columns=["kb_name"], inplace=True)
            display_columns = [
                "No",
                "file_name",
                "document_loader",
                "text_splitter",
                "docs_count",
                "in_folder",
                "in_db",
            ]
            if "file_role" in doc_details.columns:
                display_columns.insert(2, "file_role")
            doc_details = doc_details[display_columns]
            doc_details["in_folder"] = (
                doc_details["in_folder"].replace(True, "✓").replace(False, "×")
            )
            doc_details["in_db"] = (
                doc_details["in_db"].replace(True, "✓").replace(False, "×")
            )
            display_headers = {
                ("No", "序号"): {},
                ("file_name", "文档名称"): {},
                ("document_loader", "文档加载器"): {},
                ("docs_count", "文档数量"): {},
                ("text_splitter", "分词器"): {},
                ("in_folder", "源文件"): {},
                ("in_db", "向量库"): {},
            }
            if "file_role" in doc_details.columns:
                display_headers[("file_role", "文件角色")] = {}
            gb = config_aggrid(doc_details, display_headers, "multiple")

            doc_grid = AgGrid(
                doc_details,
                gb.build(),
                columns_auto_size_mode="FIT_CONTENTS",
                theme="alpine",
                custom_css={
                    "#gridToolBar": {"display": "none"},
                },
                allow_unsafe_jscode=True,
                enable_enterprise_modules=False,
            )

            selected_rows = doc_grid.get("selected_rows")
            if selected_rows is None:
                selected_rows = []
            else:
                selected_rows = selected_rows.to_dict("records")
            cols = st.columns(4)
            file_name, file_path = file_exists(kb, selected_rows)
            if file_path:
                with open(file_path, "rb") as fp:
                    cols[0].download_button(
                        "下载选中文档",
                        fp,
                        file_name=file_name,
                        use_container_width=True,
                    )
            else:
                cols[0].download_button(
                    "下载选中文档",
                    "",
                    disabled=True,
                    use_container_width=True,
                )

            st.write()
            # 将文件分词并加载到向量库中
            if cols[1].button(
                "重新添加至向量库"
                if selected_rows and (pd.DataFrame(selected_rows)["in_db"]).any()
                else "添加至向量库",
                disabled=not file_exists(kb, selected_rows)[0],
                use_container_width=True,
            ):
                file_names = [row["file_name"] for row in selected_rows]
                api.update_kb_docs(
                    kb,
                    file_names=file_names,
                    chunk_size=chunk_size,
                    chunk_overlap=chunk_overlap,
                    zh_title_enhance=zh_title_enhance,
                )
                st.rerun()

            # 将文件从向量库中删除，但不删除文件本身。
            if cols[2].button(
                "从向量库删除",
                disabled=not (selected_rows and selected_rows[0]["in_db"]),
                use_container_width=True,
            ):
                file_names = [row["file_name"] for row in selected_rows]
                api.delete_kb_docs(kb, file_names=file_names)
                st.rerun()

            if cols[3].button(
                "从知识库中删除",
                type="primary",
                use_container_width=True,
            ):
                file_names = [row["file_name"] for row in selected_rows]
                api.delete_kb_docs(kb, file_names=file_names, delete_content=True)
                st.rerun()

        st.divider()

        cols = st.columns(3)

        if cols[0].button(
            "重建向量库",
            help="通用文件知识库会重建原有文件向量；QA 分离知识库会重建 question.csv 的 question-only 向量索引。",
            use_container_width=True,
            type="primary",
        ):
            with st.spinner("正在重建向量库，请稍候..."):
                if kb_type == "qa_separated":
                    ret = api.recreate_qa_vector_store(kb)
                    if msg := check_success_msg(ret):
                        st.toast(msg)
                    elif msg := check_error_msg(ret):
                        st.toast(msg)
                else:
                    empty = st.empty()
                    empty.progress(0.0, "")
                    for d in api.recreate_vector_store(
                        kb,
                        chunk_size=chunk_size,
                        chunk_overlap=chunk_overlap,
                        zh_title_enhance=zh_title_enhance,
                    ):
                        if msg := check_error_msg(d):
                            st.toast(msg)
                        else:
                            empty.progress(d["finished"] / d["total"], d["msg"])
                if auto_build_graph:
                    graph_ret = api.build_kb_graph(
                        knowledge_base_name=kb,
                        neo4j_uri=neo4j_uri,
                        neo4j_user=neo4j_user,
                        neo4j_password=neo4j_password,
                        neo4j_database=neo4j_database,
                        graph_mode="medical_qa" if kb_type == "qa_separated" else "generic",
                        split_mode=graph_split_mode,
                        graph_chunk_size=int(graph_chunk_size),
                        graph_chunk_overlap=int(graph_chunk_overlap),
                        min_unit_chars=int(min_unit_chars),
                        top_entities_per_chunk=int(top_entities_per_chunk),
                        min_cooccur=int(min_cooccur),
                        relation_window=int(relation_window),
                        template_terms=template_terms,
                        stopwords=stopwords,
                        clear_existing=clear_existing_graph,
                        max_source_chunks=int(max_source_chunks) if max_source_chunks > 0 else None,
                        batch_size=int(graph_batch_size),
                        relation_extractor_mode=relation_extractor_mode,
                        relation_confidence_threshold=float(relation_confidence_threshold),
                        answer_sentence_max_chars=int(answer_sentence_max_chars),
                        max_answers_per_question=int(graph_answers_per_question),
                        relation_model_path=relation_model_path,
                        relation_schema_path=relation_schema_path,
                        cblue_root_path=cblue_root_path,
                        ner_model_path=ner_model_path,
                    )
                    if gmsg := check_success_msg(graph_ret):
                        st.toast(gmsg)
                    elif gmsg := check_error_msg(graph_ret):
                        st.toast(gmsg)
                st.rerun()

        with graph_action_slot:
            graph_cols = st.columns(2)
            if graph_cols[0].button(
                "构建/更新图谱索引",
                use_container_width=True,
                type="primary",
            ):
                graph_ret = api.build_kb_graph(
                    knowledge_base_name=kb,
                    neo4j_uri=neo4j_uri,
                    neo4j_user=neo4j_user,
                    neo4j_password=neo4j_password,
                    neo4j_database=neo4j_database,
                    graph_mode="medical_qa" if kb_type == "qa_separated" else "generic",
                    split_mode=graph_split_mode,
                    graph_chunk_size=int(graph_chunk_size),
                    graph_chunk_overlap=int(graph_chunk_overlap),
                    min_unit_chars=int(min_unit_chars),
                    top_entities_per_chunk=int(top_entities_per_chunk),
                    min_cooccur=int(min_cooccur),
                    relation_window=int(relation_window),
                    template_terms=template_terms,
                    stopwords=stopwords,
                    clear_existing=clear_existing_graph,
                    max_source_chunks=int(max_source_chunks) if max_source_chunks > 0 else None,
                    batch_size=int(graph_batch_size),
                    relation_extractor_mode=relation_extractor_mode,
                    relation_confidence_threshold=float(relation_confidence_threshold),
                    answer_sentence_max_chars=int(answer_sentence_max_chars),
                    max_answers_per_question=int(graph_answers_per_question),
                    relation_model_path=relation_model_path,
                    relation_schema_path=relation_schema_path,
                    cblue_root_path=cblue_root_path,
                    ner_model_path=ner_model_path,
                )
                if msg := check_success_msg(graph_ret):
                    st.toast(msg)
                    st.session_state[graph_state_key] = None
                elif msg := check_error_msg(graph_ret):
                    st.toast(msg)

            if graph_cols[1].button(
                "刷新图谱预览/三元组",
                use_container_width=True,
            ):
                preview_ret = api.preview_kb_graph(
                    knowledge_base_name=kb,
                    neo4j_uri=neo4j_uri,
                    neo4j_user=neo4j_user,
                    neo4j_password=neo4j_password,
                    neo4j_database=neo4j_database,
                    chunk_limit=50,
                    entity_limit=50,
                    relation_limit=100,
                    triple_limit=200,
                )
                if check_error_msg(preview_ret):
                    st.toast(check_error_msg(preview_ret))
                else:
                    st.session_state[graph_state_key] = preview_ret.get("data", {})
                    graph_modal.open()

        graph_data = st.session_state.get(graph_state_key)
        if graph_data and graph_modal.is_open():
            with graph_modal.container():
                _render_modal_overrides(graph_modal_key, max_width=840)
                chunk_lookup = _build_chunk_lookup(graph_data.get("chunks", []))
                header_cols = st.columns([12, 1])
                header_cols[0].markdown(
                    '<div class="graph-preview-title">图谱预览 / 三元组</div>',
                    unsafe_allow_html=True,
                )
                if header_cols[1].button("×", key=f"{graph_state_key}_close_button", type="primary", use_container_width=True):
                    graph_modal.close()

                toolbar_cols = st.columns([8, 3])
                toolbar_cols[0].markdown(
                    '<div class="graph-preview-section-title">图谱数据预览</div>',
                    unsafe_allow_html=True,
                )
                show_internal_ids = toolbar_cols[1].toggle(
                    "显示内部 ID",
                    value=st.session_state.get(f"{graph_state_key}_show_internal_ids", False),
                    key=f"{graph_state_key}_show_internal_ids",
                )
                summary = _extract_graph_summary(graph_data)
                mc = st.columns(4)
                mc[0].metric("文本块节点数", summary.get("chunk_count", 0))
                mc[1].metric("实体节点数", summary.get("entity_count", 0))
                mc[2].metric("提及关系边数", summary.get("mentions_count", 0))
                mc[3].metric("关联关系边数", summary.get("related_count", 0))

                preview_views = ["文本块示例", "实体示例", "关系边", "三元组", "图可视化"]
                nav_anchor_id = f"{graph_state_key}_nav_anchor"
                st.markdown(f'<div id="{nav_anchor_id}"></div>', unsafe_allow_html=True)
                selected_preview_view = st.radio(
                    "预览视图",
                    options=preview_views,
                    horizontal=True,
                    label_visibility="collapsed",
                    key=f"{graph_state_key}_preview_view",
                )

                if selected_preview_view == "文本块示例":
                    chunk_df = _build_chunk_preview_df(
                        graph_data.get("chunks", []),
                        show_internal_ids=show_internal_ids,
                    )
                    st.dataframe(chunk_df, use_container_width=True, hide_index=True)
                elif selected_preview_view == "实体示例":
                    entity_df = _build_entity_preview_df(graph_data.get("entities", []))
                    st.dataframe(entity_df, use_container_width=True, hide_index=True)
                elif selected_preview_view == "关系边":
                    relation_type_df = _build_relation_type_df(graph_data.get("triples", []))
                    if not relation_type_df.empty:
                        st.caption("关系类型分布")
                        st.dataframe(
                            relation_type_df,
                            use_container_width=True,
                            hide_index=True,
                            height=min(240, 36 * (len(relation_type_df) + 1)),
                        )
                    rel_df = _build_edge_preview_df(
                        list(graph_data.get("mentions", [])) + list(graph_data.get("related", [])),
                        chunk_lookup,
                        show_internal_ids=show_internal_ids,
                    )
                    st.dataframe(rel_df, use_container_width=True, hide_index=True)
                elif selected_preview_view == "三元组":
                    triples_df = _build_edge_preview_df(
                        graph_data.get("triples", []),
                        chunk_lookup,
                        show_internal_ids=show_internal_ids,
                    )
                    st.dataframe(triples_df, use_container_width=True, hide_index=True)
                    if not triples_df.empty:
                        st.download_button(
                            "下载三元组 CSV",
                            data=triples_df.to_csv(index=False).encode("utf-8-sig"),
                            file_name=f"{kb}_图谱三元组.csv",
                            mime="text/csv",
                            use_container_width=False,
                        )
                else:
                    _scroll_modal_to_anchor(nav_anchor_id)
                    raw_triples = list(graph_data.get("triples", []))
                    focus_entities = _list_focus_entities(raw_triples)
                    if not focus_entities:
                        st.info("当前没有可视化的图谱数据。")
                    else:
                        default_focus = st.session_state.get(
                            f"{graph_state_key}_focus_entity",
                            focus_entities[0],
                        )
                        if default_focus not in focus_entities:
                            default_focus = focus_entities[0]
                        components.html(
                            _build_force_graph_html(
                                raw_triples,
                                chunk_lookup,
                                focus_entity=default_focus,
                                related_limit=st.session_state.get(f"{graph_state_key}_related_limit", 8),
                                mention_limit=st.session_state.get(f"{graph_state_key}_mention_limit", 10),
                            ),
                            height=680,
                            scrolling=False,
                        )
                        st.caption(
                            "中心实体默认位于中间；节点支持拖拽，拖拽后相连节点会按力导向布局重新适配位置。"
                        )
                        st.caption(
                            "红色为中心实体，粉色系为多层关联实体，蓝色系为实体提及的文本块；双击实体节点可切换为新的中心实体。"
                        )

        if cols[2].button(
            "删除知识库",
            use_container_width=True,
        ):
            ret = api.delete_knowledge_base(kb)
            st.toast(ret.get("msg", " "))
            time.sleep(1)
            st.rerun()

        with st.sidebar:
            keyword = st.text_input("查询关键字")
            top_k = st.slider("匹配条数", 1, 100, 3)

        st.write("文件内文档列表。双击进行修改，在删除列填入 Y 可删除对应行。")
        docs = []
        df = pd.DataFrame([], columns=["seq", "id", "content", "source"])
        if selected_rows:
            file_name = selected_rows[0]["file_name"]
            docs = api.search_kb_docs(
                knowledge_base_name=selected_kb, file_name=file_name
            )

            data = [
                {
                    "seq": i + 1,
                    "id": x["id"],
                    "page_content": x["page_content"],
                    "source": x["metadata"].get("source"),
                    "type": x["type"],
                    "metadata": json.dumps(x["metadata"], ensure_ascii=False),
                    "to_del": "",
                }
                for i, x in enumerate(docs)
            ]
            df = pd.DataFrame(data)

            gb = GridOptionsBuilder.from_dataframe(df)
            gb.configure_columns(["id", "source", "type", "metadata"], hide=True)
            gb.configure_column("seq", "No.", width=50)
            gb.configure_column(
                "page_content",
                "内容",
                editable=True,
                autoHeight=True,
                wrapText=True,
                flex=1,
                cellEditor="agLargeTextCellEditor",
                cellEditorPopup=True,
            )
            gb.configure_column(
                "to_del",
                "删除",
                editable=True,
                width=50,
                wrapHeaderText=True,
                cellEditor="agCheckboxCellEditor",
                cellRender="agCheckboxCellRenderer",
            )
            # 启用分页
            gb.configure_pagination(
                enabled=True, paginationAutoPageSize=False, paginationPageSize=10
            )
            gb.configure_selection()
            edit_docs = AgGrid(df, gb.build(), fit_columns_on_grid_load=True)

            if st.button("保存更改"):
                origin_docs = {
                    x["id"]: {
                        "page_content": x["page_content"],
                        "type": x["type"],
                        "metadata": x["metadata"],
                    }
                    for x in docs
                }
                changed_docs = []
                for index, row in edit_docs.data.iterrows():
                    origin_doc = origin_docs[row["id"]]
                    if row["page_content"] != origin_doc["page_content"]:
                        if row["to_del"] not in ["Y", "y", 1]:
                            changed_docs.append(
                                {
                                    "page_content": row["page_content"],
                                    "type": row["type"],
                                    "metadata": json.loads(row["metadata"]),
                                }
                            )

                if changed_docs:
                    if api.update_kb_docs(
                        knowledge_base_name=selected_kb,
                        file_names=[file_name],
                        docs={file_name: changed_docs},
                    ):
                        st.toast("更新文档成功")
                    else:
                        st.toast("更新文档失败")
