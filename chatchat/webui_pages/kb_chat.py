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
from chatchat.webui_pages.utils import ApiRequest, get_img_base64


chat_box = ChatBox(
    assistant_avatar=get_img_base64("chatchat_icon_blue_square_v2.png"),
    session_key="chat_history_kb_rag",
)


_KB_SESSION_EXCLUDE_KEYS = [
    "selected_page",
    "kb_prompt",
    "kb_cur_conv_name",
]


def _save_session(conv_name: str = None):
    chat_box.context_from_session(conv_name, exclude=_KB_SESSION_EXCLUDE_KEYS)


def _restore_session(conv_name: str = None):
    chat_box.context_to_session(conv_name, exclude=_KB_SESSION_EXCLUDE_KEYS)


def _rerun():
    _save_session()
    st.rerun()


def _get_messages_history(history_len: int, content_in_expander: bool = False) -> List[Dict]:
    def _filter(msg):
        content = [x for x in msg["elements"] if x._output_method in ["markdown", "text"]]
        if not content_in_expander:
            content = [x for x in content if not x._in_expander]
        content = [x.content for x in content]
        return {"role": msg["role"], "content": "\n\n".join(content)}

    messages = chat_box.filter_history(history_len=history_len, filter=_filter)
    if sys_msg := st.session_state.get("kb_system_message"):
        messages = [{"role": "system", "content": sys_msg}] + messages
    return messages


@st.cache_data
def upload_temp_docs(files, _api: ApiRequest) -> str:
    return _api.upload_temp_docs(files).get("data", {}).get("id")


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
        sac.alert("创建新会话出错", f"该会话名称 “{name}” 已存在", color="error", closable=True)
    else:
        chat_box.use_chat_name(name)
        chat_box.context["uid"] = uuid.uuid4().hex
        st.session_state["kb_cur_conv_name"] = name
        st.session_state["kb_last_conv_name"] = name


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
    st.session_state["kb_cur_conv_name"] = chat_box.cur_chat_name
    st.session_state["kb_last_conv_name"] = chat_box.cur_chat_name


def init_widgets():
    st.session_state.setdefault("kb_history_len", Settings.model_settings.HISTORY_LEN)
    st.session_state.setdefault("kb_selected_kb", Settings.kb_settings.DEFAULT_KNOWLEDGE_BASE)
    st.session_state.setdefault("kb_kb_top_k", Settings.kb_settings.VECTOR_SEARCH_TOP_K)
    st.session_state.setdefault("kb_se_top_k", Settings.kb_settings.SEARCH_ENGINE_TOP_K)
    st.session_state.setdefault("kb_score_threshold", Settings.kb_settings.SCORE_THRESHOLD)
    st.session_state.setdefault("kb_search_engine", Settings.kb_settings.DEFAULT_SEARCH_ENGINE)
    st.session_state.setdefault("kb_return_direct", False)
    st.session_state.setdefault("kb_enforce_evidence", True)
    st.session_state.setdefault("kb_dialogue_mode", "知识库问答")
    st.session_state.setdefault("kb_file_chat_id", None)
    st.session_state.setdefault("kb_cur_conv_name", chat_box.cur_chat_name)
    st.session_state.setdefault("kb_last_conv_name", chat_box.cur_chat_name)
    st.session_state.setdefault("kb_rename_target", chat_box.cur_chat_name)


def kb_chat(api: ApiRequest):
    ctx = chat_box.context
    ctx.setdefault("uid", uuid.uuid4().hex)
    ctx.setdefault("file_chat_id", None)
    ctx.setdefault("llm_model", get_default_llm())
    ctx.setdefault("temperature", Settings.model_settings.TEMPERATURE)
    init_widgets()

    if st.session_state["kb_cur_conv_name"] != st.session_state["kb_last_conv_name"]:
        _save_session(st.session_state["kb_last_conv_name"])
        _restore_session(st.session_state["kb_cur_conv_name"])
        st.session_state["kb_last_conv_name"] = st.session_state["kb_cur_conv_name"]

    @st.experimental_dialog("模型配置", width="large")
    def llm_model_setting():
        cols = st.columns(3)
        platforms = ["所有"] + list(get_config_platforms())
        platform = cols[0].selectbox("选择模型平台", platforms, key="kb_platform")
        llm_models = list(
            get_config_models(model_type="llm", platform_name=None if platform == "所有" else platform)
        )
        llm_models += list(
            get_config_models(model_type="image2text", platform_name=None if platform == "所有" else platform)
        )
        cols[1].selectbox("选择LLM模型", llm_models, key="kb_llm_model")
        cols[2].slider("Temperature", 0.0, 1.0, key="kb_temperature")
        st.text_area("System Message:", key="kb_system_message")
        if st.button("OK"):
            _rerun()

    @st.experimental_dialog("重命名会话")
    def rename_conversation():
        origin_name = st.session_state.get("kb_rename_target", chat_box.cur_chat_name)
        name = st.text_input("会话名称", value=origin_name, key="kb_rename_input")
        if st.button("OK"):
            chat_box.change_chat_name(name, origin_name=origin_name)
            if st.session_state["kb_cur_conv_name"] == origin_name:
                st.session_state["kb_cur_conv_name"] = name
            if st.session_state["kb_last_conv_name"] == origin_name:
                st.session_state["kb_last_conv_name"] = name
            _rerun()

    with st.sidebar:
        with st.expander("RAG 配置", expanded=True):
            dialogue_modes = ["知识库问答", "文件对话", "搜索引擎问答"]
            dialogue_mode = st.selectbox("请选择对话模式：", dialogue_modes, key="kb_dialogue_mode")
            placeholder = st.empty()
            st.divider()
            prompt_name = "default"

            def on_kb_change():
                st.toast(f"已加载知识库： {st.session_state.kb_selected_kb}")

            with placeholder.container():
                if dialogue_mode == "知识库问答":
                    kb_entries = api.list_knowledge_bases()
                    kb_detail_map = {x["kb_name"]: x for x in kb_entries}
                    kb_list = [x["kb_name"] for x in kb_entries]
                    selected_kb = st.selectbox(
                        "请选择知识库：",
                        kb_list,
                        on_change=on_kb_change,
                        key="kb_selected_kb",
                    )
                    selected_kb_type = str((kb_detail_map.get(selected_kb) or {}).get("kb_type") or "generic_file")
                    if selected_kb_type == "qa_separated":
                        st.caption("当前知识库类型：QA 分离。系统将先检索问题向量，再按 question_id 回填答案。")
                        st.number_input(
                            "每个命中问题扩展答案数",
                            min_value=1,
                            max_value=10,
                            value=2,
                            key="kb_answers_per_question",
                        )
                    else:
                        st.caption("当前知识库类型：通用文件。")
                elif dialogue_mode == "文件对话":
                    files = st.file_uploader(
                        "上传知识文件：",
                        [i for ls in LOADER_DICT.values() for i in ls],
                        accept_multiple_files=True,
                    )
                    if st.button("开始上传", disabled=len(files) == 0):
                        st.session_state["kb_file_chat_id"] = upload_temp_docs(files, api)
                else:
                    search_engine_list = list(Settings.tool_settings.search_internet["search_engine_config"])
                    search_engine = st.selectbox(
                        label="请选择搜索引擎",
                        options=search_engine_list,
                        key="kb_search_engine",
                    )

            return_direct = st.checkbox("仅返回检索结果", key="kb_return_direct")
            enforce_evidence = st.checkbox(
                "启用证据约束",
                key="kb_enforce_evidence",
                help="开启后回答需按证据编号给出结论，并附带结论-证据映射。",
            )
            history_len = st.number_input("历史对话轮数：", 0, 20, key="kb_history_len")
            kb_top_k = st.number_input("匹配知识条数：", 1, 20, key="kb_kb_top_k")
            score_threshold = st.slider("知识匹配分数阈值：", 0.0, 2.0, step=0.01, key="kb_score_threshold")

        conv_names = chat_box.get_chat_names()
        if not conv_names:
            _add_conv("会话1")
            conv_names = chat_box.get_chat_names()

        if st.session_state.get("kb_cur_conv_name") not in conv_names:
            fallback_conv = chat_box.cur_chat_name if chat_box.cur_chat_name in conv_names else conv_names[0]
            st.session_state["kb_cur_conv_name"] = fallback_conv
            st.session_state["kb_last_conv_name"] = fallback_conv

        def rename_kb_conv(name: str):
            st.session_state["kb_rename_target"] = name
            rename_conversation()

        render_session_manager(
            prefix="kb",
            chat_box=chat_box,
            current_name=st.session_state["kb_cur_conv_name"],
            add_conv=lambda: (_add_conv(), _rerun()),
            select_conv=lambda name: (st.session_state.__setitem__("kb_cur_conv_name", name), _rerun()),
            rename_conv=rename_kb_conv,
            delete_conv=lambda name: (_del_conv(name), _rerun()),
            clear_conv=lambda name: (chat_box.reset_history(name=name), _rerun()),
            export_file_prefix="RAG对话",
        )

    chat_box.output_messages()
    chat_input_placeholder = "请输入对话内容，换行请使用Shift+Enter。"

    llm_model = st.session_state.get("kb_llm_model", ctx.get("llm_model", get_default_llm()))

    with bottom():
        cols = st.columns([1, 0.2, 15, 1])
        if cols[0].button(":gear:", help="模型配置"):
            widget_keys = ["kb_platform", "kb_llm_model", "kb_temperature", "kb_system_message"]
            chat_box.context_to_session(include=widget_keys)
            llm_model_setting()
        if cols[-1].button(":wastebasket:", help="清空对话"):
            chat_box.reset_history()
            _rerun()
        prompt = cols[2].chat_input(chat_input_placeholder, key="kb_prompt")

    if prompt:
        history = _get_messages_history(st.session_state.get("kb_history_len", 0))
        messages = history + [{"role": "user", "content": prompt}]
        chat_box.user_say(prompt)

        extra_body = dict(
            top_k=kb_top_k,
            score_threshold=score_threshold,
            temperature=st.session_state.get("kb_temperature", ctx.get("temperature")),
            prompt_name=prompt_name,
            return_direct=return_direct,
            enforce_evidence=enforce_evidence,
            return_evidence_mapping=enforce_evidence,
            answers_per_question=st.session_state.get("kb_answers_per_question", 2),
        )

        api_url = api_address(is_public=True)
        if dialogue_mode == "知识库问答":
            client = openai.Client(base_url=f"{api_url}/knowledge_base/local_kb/{selected_kb}", api_key="NONE")
            chat_box.ai_say([
                Markdown("...", in_expander=True, title="知识库匹配结果", state="running", expanded=return_direct),
                f"正在查询知识库 `{selected_kb}` ...",
            ])
        elif dialogue_mode == "文件对话":
            if st.session_state.get("kb_file_chat_id") is None:
                st.error("请先上传文件再进行对话")
                st.stop()
            knowledge_id = st.session_state.get("kb_file_chat_id")
            client = openai.Client(base_url=f"{api_url}/knowledge_base/temp_kb/{knowledge_id}", api_key="NONE")
            chat_box.ai_say([
                Markdown("...", in_expander=True, title="知识库匹配结果", state="running", expanded=return_direct),
                f"正在查询文件 `{st.session_state.get('kb_file_chat_id')}` ...",
            ])
        else:
            client = openai.Client(base_url=f"{api_url}/knowledge_base/search_engine/{search_engine}", api_key="NONE")
            chat_box.ai_say([
                Markdown("...", in_expander=True, title="知识库匹配结果", state="running", expanded=return_direct),
                f"正在执行 `{search_engine}` 搜索...",
            ])

        text = ""
        first = True

        try:
            for d in client.chat.completions.create(messages=messages, model=llm_model, stream=True, extra_body=extra_body):
                if first:
                    chat_box.update_msg("\n\n".join(d.docs), element_index=0, streaming=False, state="complete")
                    chat_box.update_msg("", streaming=False)
                    first = False
                    continue
                text += d.choices[0].delta.content or ""
                chat_box.update_msg(text.replace("\n", "\n\n"), streaming=True)
            chat_box.update_msg(text, streaming=False)
        except Exception as e:
            st.error(getattr(e, "body", str(e)))

