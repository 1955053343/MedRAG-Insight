import streamlit as st

from chatchat.webui_pages.utils import ApiRequest, check_error_msg


def memory_view(api: ApiRequest):
    st.subheader("记忆管理")

    with st.expander("新增记忆", expanded=False):
        with st.form("memory_create_form", clear_on_submit=True):
            content = st.text_area("记忆内容", height=100)
            col1, col2, col3 = st.columns(3)
            category = col1.selectbox("类别", ["fact", "preference", "task", "conclusion"])
            importance = col2.slider("重要度", 1, 5, 2)
            confirmed = col3.checkbox("直接确认", value=False)
            enabled = st.checkbox("启用", value=True)
            submitted = st.form_submit_button("创建记忆", use_container_width=True)
        if submitted and content.strip():
            ret = api.create_memory(
                {
                    "content": content.strip(),
                    "category": category,
                    "importance": importance,
                    "confirmed": confirmed,
                    "enabled": enabled,
                    "source_type": "manual",
                }
            )
            if msg := check_error_msg(ret):
                st.error(msg)
            else:
                st.success("记忆已创建")
                st.rerun()

    c1, c2, c3 = st.columns(3)
    keyword = c1.text_input("搜索关键词", "")
    confirmed_filter = c2.selectbox("确认状态", ["全部", "已确认", "候选"])
    enabled_filter = c3.selectbox("启用状态", ["全部", "启用", "禁用"])

    confirmed = None
    if confirmed_filter == "已确认":
        confirmed = True
    elif confirmed_filter == "候选":
        confirmed = False

    enabled = None
    if enabled_filter == "启用":
        enabled = True
    elif enabled_filter == "禁用":
        enabled = False

    memories = api.list_memories(keyword=keyword, confirmed=confirmed, enabled=enabled)
    if not memories:
        st.info("暂无记忆数据")
        return

    for i, m in enumerate(memories):
        title = f"[{m.get('category', 'fact')}] {m.get('content', '')[:48]}"
        with st.expander(title, expanded=False):
            st.write(m.get("content", ""))
            st.caption(
                f"id={m.get('id')} | confirmed={m.get('confirmed')} | enabled={m.get('enabled')} | importance={m.get('importance')} | use_count={m.get('use_count')}"
            )
            col1, col2, col3, col4 = st.columns(4)
            if not m.get("confirmed") and col1.button("确认", key=f"confirm_mem_{m['id']}"):
                api.confirm_memory(m["id"])
                st.rerun()
            if col2.button("切换启用", key=f"toggle_mem_{m['id']}"):
                api.toggle_memory(m["id"], not bool(m.get("enabled")))
                st.rerun()
            if col3.button("置顶切换", key=f"pin_mem_{m['id']}"):
                api.update_memory(m["id"], {"pinned": not bool(m.get("pinned"))})
                st.rerun()
            if col4.button("删除", key=f"del_mem_{m['id']}"):
                api.delete_memory(m["id"])
                st.rerun()

            with st.form(f"edit_memory_{m['id']}"):
                new_content = st.text_area("编辑内容", value=m.get("content", ""), key=f"mem_content_{m['id']}")
                new_category = st.selectbox(
                    "编辑类别",
                    ["fact", "preference", "task", "conclusion"],
                    index=["fact", "preference", "task", "conclusion"].index(m.get("category", "fact")) if m.get("category", "fact") in ["fact", "preference", "task", "conclusion"] else 0,
                    key=f"mem_cat_{m['id']}",
                )
                new_importance = st.slider(
                    "编辑重要度",
                    1,
                    5,
                    int(m.get("importance", 2)),
                    key=f"mem_imp_{m['id']}",
                )
                if st.form_submit_button("保存修改", use_container_width=True):
                    api.update_memory(
                        m["id"],
                        {
                            "content": new_content,
                            "category": new_category,
                            "importance": new_importance,
                        },
                    )
                    st.rerun()
