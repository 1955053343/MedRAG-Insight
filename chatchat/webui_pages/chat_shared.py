from datetime import datetime
from typing import Callable

import streamlit as st
import streamlit_antd_components as sac
from streamlit_chatbox import ChatBox


def inject_session_manager_styles(prefix: str) -> None:
    st.markdown(
        f"""
<style>
[data-testid="stSidebar"] [data-testid="stExpander"] {{
    border: 0;
    background: transparent;
}}

[data-testid="stSidebar"] [data-testid="stPopover"] button {{
    border: 1px solid transparent;
    border-radius: 10px;
    background: transparent;
    box-shadow: none;
    color: transparent;
}}

[data-testid="stSidebar"] [data-testid="stPopover"] button:hover,
[data-testid="stSidebar"] [data-testid="stPopover"] button:focus {{
    border-color: transparent;
    background: rgba(128, 128, 128, 0.14);
    color: inherit;
}}

[class*="st-key-{prefix}_session_row_current_"] {{
    background: rgba(128, 128, 128, 0.22);
    border-radius: 10px;
}}

[class*="st-key-{prefix}_session_row_"] {{
    border-radius: 10px;
}}

[class*="st-key-{prefix}_session_menu_"] button,
[class*="st-key-{prefix}_session_download_"] button {{
    justify-content: flex-start;
    width: 100%;
    border-radius: 8px;
}}
</style>
        """,
        unsafe_allow_html=True,
    )


def export_conversation_markdown(chat_box: ChatBox, chat_name: str) -> str:
    return "".join(chat_box.export2md(chat_name=chat_name))


def render_session_manager(
    *,
    prefix: str,
    chat_box: ChatBox,
    current_name: str,
    add_conv: Callable[[], None],
    select_conv: Callable[[str], None],
    rename_conv: Callable[[str], None],
    delete_conv: Callable[[str], None],
    clear_conv: Callable[[str], None],
    export_file_prefix: str,
) -> None:
    inject_session_manager_styles(prefix)
    conv_names = chat_box.get_chat_names()

    new_session_key = f"{prefix}_new_session"
    new_session_handled_key = f"{prefix}_new_session_handled"
    st.session_state.setdefault(new_session_handled_key, None)

    new_session_value = sac.buttons(
        [sac.ButtonsItem(label="新建会话", icon="plus")],
        index=None,
        variant="text",
        size="md",
        radius="md",
        align="start",
        use_container_width=True,
        key=new_session_key,
    )
    if new_session_value and st.session_state[new_session_handled_key] != new_session_value:
        st.session_state[new_session_handled_key] = new_session_value
        add_conv()
    elif not new_session_value:
        st.session_state[new_session_handled_key] = None

    with st.expander("会话设置", expanded=True):
        for idx, name in enumerate(conv_names):
            is_current = name == current_name
            row_cols = st.columns([10, 1])
            row_key = f"{prefix}_session_row_current_{idx}" if is_current else f"{prefix}_session_row_{idx}"
            row_handled_key = f"{row_key}_handled"
            st.session_state.setdefault(row_handled_key, None)

            with row_cols[0]:
                clicked = sac.buttons(
                    [sac.ButtonsItem(label=name)],
                    index=0 if is_current else None,
                    variant="text",
                    size="md",
                    radius="md",
                    align="start",
                    use_container_width=True,
                    key=row_key,
                )
                if clicked and st.session_state[row_handled_key] != clicked:
                    st.session_state[row_handled_key] = clicked
                    select_conv(name)
                elif not clicked:
                    st.session_state[row_handled_key] = None

            with row_cols[1].popover(
                "...",
                help="会话操作",
                use_container_width=True,
            ):
                if st.button(
                    "重命名",
                    key=f"{prefix}_session_menu_rename_{idx}",
                    use_container_width=True,
                    type="secondary",
                ):
                    rename_conv(name)

                st.download_button(
                    "导出记录",
                    export_conversation_markdown(chat_box, name),
                    file_name=f"{datetime.now():%Y-%m-%d %H.%M}_{export_file_prefix}_{name}.md",
                    mime="text/markdown",
                    key=f"{prefix}_session_download_{idx}",
                    use_container_width=True,
                )

                if st.button(
                    "清空对话",
                    key=f"{prefix}_session_menu_clear_{idx}",
                    use_container_width=True,
                    type="secondary",
                ):
                    clear_conv(name)

                if st.button(
                    "删除记录",
                    key=f"{prefix}_session_menu_delete_{idx}",
                    use_container_width=True,
                    type="secondary",
                ):
                    delete_conv(name)
