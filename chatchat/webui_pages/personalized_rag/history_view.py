import streamlit as st

from chatchat.webui_pages.utils import ApiRequest, check_error_msg


def history_view(api: ApiRequest):
    st.subheader("历史会话")
    conversations = api.list_conversations()

    if not conversations:
        st.info("暂无个性化RAG会话记录")
        return

    st.session_state.setdefault("prag_history_selected_conv", "")

    for conv in conversations:
        cols = st.columns([6, 2, 2])
        cols[0].markdown(
            f"**{conv.get('name') or '未命名会话'}**  \n`{conv.get('id')}` · 消息数: {conv.get('message_count', 0)}"
        )
        if cols[1].button("查看", key=f"view_conv_{conv['id']}"):
            st.session_state["prag_history_selected_conv"] = conv["id"]
            st.rerun()
        if cols[2].button("删除", key=f"delete_conv_{conv['id']}"):
            api.delete_conversation(conv["id"])
            if st.session_state.get("prag_history_selected_conv") == conv["id"]:
                st.session_state["prag_history_selected_conv"] = ""
            st.rerun()

    selected_conv = st.session_state.get("prag_history_selected_conv", "")
    if not selected_conv:
        return

    st.divider()
    st.markdown(f"### 会话详情：`{selected_conv}`")
    messages = api.list_conversation_messages(selected_conv)
    if not messages:
        st.info("该会话暂无消息")
        return

    for idx, m in enumerate(messages, 1):
        with st.expander(f"第{idx}轮 · message_id={m.get('id')}"):
            st.markdown("**用户问题**")
            st.write(m.get("query", ""))
            st.markdown("**系统回答**")
            st.write(m.get("response", ""))
            meta = m.get("meta_data", {}) or {}
            st.caption(f"时间: {m.get('create_time')} | 提炼标记: {meta.get('is_memory_extracted', False)}")
            if st.button("提炼为记忆", key=f"extract_mem_{m['id']}"):
                ret = api.extract_memory_from_message(m["id"], category="fact")
                if msg := check_error_msg(ret):
                    st.error(msg)
                else:
                    st.success("已提炼为正式记忆")
                    st.rerun()
