import streamlit as st

from chatchat.webui_pages.personalized_rag.chat_view import personalized_chat_view
from chatchat.webui_pages.personalized_rag.memory_view import memory_view
from chatchat.webui_pages.personalized_rag.plan_view import plan_view
from chatchat.webui_pages.personalized_rag.profile_view import profile_view
from chatchat.webui_pages.utils import ApiRequest


VIEW_CHAT = "chat"
VIEW_PROFILE = "profile"
VIEW_MEMORY = "memory"
VIEW_PLAN = "plan"


def _switch_view(view: str):
    st.session_state["personalized_rag_view"] = view
    st.rerun()


def _render_sidebar_navigation():
    st.markdown("### 个性化RAG")
    if st.button("用户画像", use_container_width=True, key="prag_nav_profile"):
        _switch_view(VIEW_PROFILE)
    if st.button("记忆管理", use_container_width=True, key="prag_nav_memory"):
        _switch_view(VIEW_MEMORY)
    if st.button("计划管理", use_container_width=True, key="prag_nav_plan"):
        _switch_view(VIEW_PLAN)
    st.divider()


def _render_back_button():
    if st.button("← 返回对话", key="prag_back_to_chat"):
        _switch_view(VIEW_CHAT)


def _render_subview_header():
    # 主页面内容整体下移约 5mm
    st.markdown("<div style='height:5mm;'></div>", unsafe_allow_html=True)
    _render_back_button()


def personalized_rag_page(api: ApiRequest):
    st.session_state.setdefault("personalized_rag_view", VIEW_CHAT)

    with st.sidebar:
        _render_sidebar_navigation()

    view = st.session_state.get("personalized_rag_view", VIEW_CHAT)
    if view == VIEW_CHAT:
        personalized_chat_view(api)
    elif view == VIEW_PROFILE:
        _render_subview_header()
        profile_view(api)
    elif view == VIEW_MEMORY:
        _render_subview_header()
        memory_view(api)
    elif view == VIEW_PLAN:
        _render_subview_header()
        plan_view(api)
    else:
        st.session_state["personalized_rag_view"] = VIEW_CHAT
        st.rerun()
