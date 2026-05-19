from datetime import datetime
import uuid
from typing import Dict, List

import openai
import streamlit as st
import streamlit_antd_components as sac
from streamlit_chatbox import ChatBox, Markdown
from streamlit_extras.bottom_container import bottom

from chatchat.settings import Settings
from chatchat.server.knowledge_base.utils import LOADER_DICT
from chatchat.server.utils import api_address, get_config_models, get_config_platforms, get_default_llm
from chatchat.webui_pages.chat_shared import render_session_manager
from chatchat.webui_pages.dialogue.dialogue import upload_temp_docs
from chatchat.webui_pages.utils import ApiRequest, get_img_base64


chat_box = ChatBox(
    assistant_avatar=get_img_base64("chatchat_icon_blue_square_v2.png"),
    session_key="chat_history_personalized_rag",
)


_SESSION_EXCLUDE_KEYS = [
    "selected_page",
    "prag_prompt",
    "prag_cur_conv_name",
    "prag_nav_profile",
    "prag_nav_memory",
    "prag_nav_plan",
    "prag_nav_worklog",
    "prag_back_to_chat",
]


def _save_session(conv_name: str = None):
    chat_box.context_from_session(
        conv_name,
        exclude=_SESSION_EXCLUDE_KEYS,
    )


def _restore_session(conv_name: str = None):
    chat_box.context_to_session(
        conv_name,
        exclude=_SESSION_EXCLUDE_KEYS,
    )


def _rerun():
    _save_session()
    st.rerun()


def _add_conv(name: str = ""):
    conv_names = chat_box.get_chat_names()
    if not name:
        i = len(conv_names) + 1
        while True:
            name = f"会话{i}"
            if name not in conv_names:
                break
            i += 1
    if name in conv_names:
        sac.alert(
            "创建新会话出错",
            f"该会话名称 “{name}” 已存在",
            color="error",
            closable=True,
        )
    else:
        chat_box.use_chat_name(name)
        chat_box.context["uid"] = uuid.uuid4().hex
        st.session_state["prag_cur_conv_name"] = name
        st.session_state["prag_last_conv_name"] = name


def _del_conv(name: str = None):
    conv_names = chat_box.get_chat_names()
    name = name or chat_box.cur_chat_name
    if len(conv_names) == 1:
        sac.alert("删除会话出错", "这是最后一个会话，无法删除", color="error", closable=True)
        return
    if not name or name not in conv_names:
        sac.alert("删除会话出错", f"无效的会话名称：“{name}”", color="error", closable=True)
        return
    chat_box.del_chat_name(name)
    st.session_state["prag_cur_conv_name"] = chat_box.cur_chat_name
    st.session_state["prag_last_conv_name"] = chat_box.cur_chat_name


def _get_messages_history(history_len: int, content_in_expander: bool = False) -> List[Dict]:
    def _filter(msg):
        content = [x for x in msg["elements"] if x._output_method in ["markdown", "text"]]
        if not content_in_expander:
            content = [x for x in content if not x._in_expander]
        content = [x.content for x in content]
        return {"role": msg["role"], "content": "\n\n".join(content)}

    messages = chat_box.filter_history(history_len=history_len, filter=_filter)
    if sys_msg := st.session_state.get("prag_system_message"):
        messages = [{"role": "system", "content": sys_msg}] + messages
    return messages


def _format_personalization_refs(refs: Dict) -> str:
    if not refs:
        return "未启用个性化信息。"
    lines = ["### 个性化来源"]
    profile = refs.get("profile", {}) or {}
    memories = refs.get("memories", []) or []
    plans = refs.get("plans", []) or []
    logs = refs.get("work_logs", []) or []

    lines.append(f"- 画像字段: {len([k for k, v in profile.items() if v])}")
    lines.append(f"- 记忆条目: {len(memories)}")
    lines.append(f"- 计划条目: {len(plans)}")
    lines.append(f"- 日志条目: {len(logs)}")
    return "\n".join(lines)


def _init_state():
    st.session_state.setdefault("prag_history_len", Settings.model_settings.HISTORY_LEN)
    st.session_state.setdefault("prag_selected_kb", Settings.kb_settings.DEFAULT_KNOWLEDGE_BASE)
    st.session_state.setdefault("prag_kb_top_k", Settings.kb_settings.VECTOR_SEARCH_TOP_K)
    st.session_state.setdefault("prag_se_top_k", Settings.kb_settings.SEARCH_ENGINE_TOP_K)
    st.session_state.setdefault("prag_score_threshold", Settings.kb_settings.SCORE_THRESHOLD)
    st.session_state.setdefault("prag_search_engine", Settings.kb_settings.DEFAULT_SEARCH_ENGINE)
    st.session_state.setdefault("prag_return_direct", False)
    st.session_state.setdefault("prag_enable_personalization", True)
    st.session_state.setdefault("prag_auto_memory_candidate", True)
    st.session_state.setdefault("prag_dialogue_mode", "知识库问答")
    st.session_state.setdefault("prag_file_chat_id", None)
    st.session_state.setdefault("prag_llm_model", chat_box.context.get("llm_model", get_default_llm()))
    st.session_state.setdefault("prag_temperature", Settings.model_settings.TEMPERATURE)
    st.session_state.setdefault("prag_rename_target", chat_box.cur_chat_name)


def personalized_chat_view(api: ApiRequest):
    ctx = chat_box.context
    ctx.setdefault("uid", uuid.uuid4().hex)
    ctx.setdefault("file_chat_id", None)
    ctx.setdefault("llm_model", get_default_llm())
    ctx.setdefault("temperature", Settings.model_settings.TEMPERATURE)

    _init_state()
    st.session_state.setdefault("prag_cur_conv_name", chat_box.cur_chat_name)
    st.session_state.setdefault("prag_last_conv_name", chat_box.cur_chat_name)

    if st.session_state["prag_cur_conv_name"] != st.session_state["prag_last_conv_name"]:
        _save_session(st.session_state["prag_last_conv_name"])
        _restore_session(st.session_state["prag_cur_conv_name"])
        st.session_state["prag_last_conv_name"] = st.session_state["prag_cur_conv_name"]

    ctx = chat_box.context
    ctx.setdefault("uid", uuid.uuid4().hex)
    ctx.setdefault("file_chat_id", None)
    ctx.setdefault("llm_model", st.session_state.get("prag_llm_model", get_default_llm()))
    ctx.setdefault("temperature", st.session_state.get("prag_temperature", Settings.model_settings.TEMPERATURE))

    @st.experimental_dialog("模型配置", width="large")
    def llm_model_setting():
        cols = st.columns(3)
        platforms = ["全部"] + list(get_config_platforms())
        platform = cols[0].selectbox("选择模型平台", platforms, key="prag_platform")
        llm_models = list(
            get_config_models(model_type="llm", platform_name=None if platform == "全部" else platform)
        )
        llm_models += list(
            get_config_models(model_type="image2text", platform_name=None if platform == "全部" else platform)
        )
        cols[1].selectbox("选择LLM模型", llm_models, key="prag_llm_model")
        cols[2].slider("Temperature", 0.0, 1.0, key="prag_temperature")
        st.text_area("System Message", key="prag_system_message")
        if st.button("OK"):
            _rerun()

    @st.experimental_dialog("重命名会话")
    def rename_conversation():
        origin_name = st.session_state.get("prag_rename_target", chat_box.cur_chat_name)
        name = st.text_input("会话名称", value=origin_name, key="prag_rename_input")
        if st.button("OK"):
            chat_box.change_chat_name(name, origin_name=origin_name)
            if st.session_state["prag_cur_conv_name"] == origin_name:
                st.session_state["prag_cur_conv_name"] = name
            if st.session_state["prag_last_conv_name"] == origin_name:
                st.session_state["prag_last_conv_name"] = name
            _rerun()

    prompt_name = "default"
    with st.sidebar:
        with st.expander("个性化RAG配置", expanded=True):
            dialogue_modes = ["知识库问答", "文件对话", "搜索引擎问答"]
            dialogue_mode = st.selectbox(
                "请选择对话模式",
                dialogue_modes,
                key="prag_dialogue_mode",
            )
            placeholder = st.empty()
            st.divider()

            with placeholder.container():
                if dialogue_mode == "知识库问答":
                    kb_list = [x["kb_name"] for x in api.list_knowledge_bases()]
                    st.selectbox("请选择知识库", kb_list, key="prag_selected_kb")
                elif dialogue_mode == "文件对话":
                    files = st.file_uploader(
                        "上传知识文件",
                        [i for ls in LOADER_DICT.values() for i in ls],
                        accept_multiple_files=True,
                    )
                    if st.button("开始上传", disabled=not files):
                        st.session_state["prag_file_chat_id"] = upload_temp_docs(files, api)
                else:
                    se_list = list(Settings.tool_settings.search_internet["search_engine_config"])
                    st.selectbox("请选择搜索引擎", se_list, key="prag_search_engine")

            st.checkbox("仅返回检索结果", key="prag_return_direct")
            st.checkbox("启用个性化召回", key="prag_enable_personalization")
            st.checkbox("自动候选记忆提炼", key="prag_auto_memory_candidate")
            st.number_input("历史对话轮数", 0, 20, key="prag_history_len")
            st.number_input("匹配知识条数", 1, 20, key="prag_kb_top_k")
            st.slider("知识匹配分数阈值", 0.0, 2.0, step=0.01, key="prag_score_threshold")

        conv_names = chat_box.get_chat_names()
        if not conv_names:
            _add_conv("会话1")
            conv_names = chat_box.get_chat_names()

        current_conv = st.session_state.get("prag_cur_conv_name")
        if current_conv not in conv_names:
            fallback_conv = chat_box.cur_chat_name if chat_box.cur_chat_name in conv_names else conv_names[0]
            st.session_state["prag_cur_conv_name"] = fallback_conv
            st.session_state["prag_last_conv_name"] = fallback_conv

        def rename_prag_conv(name: str):
            st.session_state["prag_rename_target"] = name
            rename_conversation()

        render_session_manager(
            prefix="prag",
            chat_box=chat_box,
            current_name=st.session_state["prag_cur_conv_name"],
            add_conv=lambda: (_add_conv(), _rerun()),
            select_conv=lambda name: (st.session_state.__setitem__("prag_cur_conv_name", name), _rerun()),
            rename_conv=rename_prag_conv,
            delete_conv=lambda name: (_del_conv(name), _rerun()),
            clear_conv=lambda name: (chat_box.reset_history(name=name), _rerun()),
            export_file_prefix="个性化RAG对话",
        )

    chat_box.output_messages()
    chat_input_placeholder = "请输入对话内容，换行请使用Shift+Enter。"

    with bottom():
        cols = st.columns([1, 0.2, 15, 1])
        if cols[0].button(":gear:", help="模型配置"):
            llm_model_setting()
        if cols[-1].button(":wastebasket:", help="清空对话"):
            chat_box.reset_history()
            _rerun()
        prompt = cols[2].chat_input(chat_input_placeholder, key="prag_prompt")

    if prompt:
        conversation_id = chat_box.context.get("uid") or uuid.uuid4().hex
        chat_box.context["uid"] = conversation_id
        history = _get_messages_history(st.session_state.get("prag_history_len", 0))
        messages = history + [{"role": "user", "content": prompt}]
        chat_box.user_say(prompt)

        mode = "local_kb"
        kb_name = st.session_state["prag_selected_kb"]
        if st.session_state["prag_dialogue_mode"] == "文件对话":
            if st.session_state.get("prag_file_chat_id") is None:
                st.error("请先上传文件再进行对话")
                st.stop()
            mode = "temp_kb"
            kb_name = st.session_state["prag_file_chat_id"]
        elif st.session_state["prag_dialogue_mode"] == "搜索引擎问答":
            mode = "search_engine"
            kb_name = st.session_state["prag_search_engine"]

        extra_body = {
            "mode": mode,
            "kb_name": kb_name,
            "conversation_id": conversation_id,
            "top_k": st.session_state["prag_kb_top_k"],
            "score_threshold": st.session_state["prag_score_threshold"],
            "prompt_name": prompt_name,
            "return_direct": st.session_state["prag_return_direct"],
            "enable_personalization": st.session_state["prag_enable_personalization"],
            "auto_memory_candidate": st.session_state["prag_auto_memory_candidate"],
        }

        api_url = api_address(is_public=True)
        client = openai.Client(base_url=f"{api_url}/api/v1/personalized_rag", api_key="NONE")

        chat_box.ai_say(
            [
                Markdown("...", in_expander=True, title="知识匹配结果", state="running", expanded=False),
                Markdown("...", in_expander=True, title="个性化来源", state="running", expanded=False),
                "正在生成回答...",
            ]
        )

        text = ""
        first = True
        try:
            for d in client.chat.completions.create(
                messages=messages,
                model=st.session_state["prag_llm_model"],
                stream=True,
                temperature=st.session_state["prag_temperature"],
                extra_body=extra_body,
            ):
                if first:
                    docs = getattr(d, "docs", []) or []
                    refs = getattr(d, "personalization_refs", {}) or {}
                    conv_id = getattr(d, "conversation_id", "")
                    if conv_id:
                        chat_box.context["uid"] = conv_id
                    chat_box.update_msg("\n\n".join(docs), element_index=0, streaming=False, state="complete")
                    chat_box.update_msg(_format_personalization_refs(refs), element_index=1, streaming=False, state="complete")
                    chat_box.update_msg("", element_index=2, streaming=False)
                    first = False
                    continue

                token = d.choices[0].delta.content or ""
                if token:
                    text += token
                    chat_box.update_msg(text.replace("\n", "\n\n"), element_index=2, streaming=True)

            chat_box.update_msg(text, element_index=2, streaming=False)
        except Exception as e:
            st.error(str(e))

