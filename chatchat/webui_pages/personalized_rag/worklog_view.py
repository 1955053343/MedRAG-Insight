import streamlit as st

from chatchat.webui_pages.utils import ApiRequest, check_error_msg


def worklog_view(api: ApiRequest):
    st.subheader("工作日志")

    plans = api.list_plans()
    if not plans:
        st.info("请先在计划管理页创建计划")
        return

    plan_options = {f"{p.get('title')} ({p.get('status')})": p.get("id") for p in plans}
    selected_label = st.selectbox("选择计划", list(plan_options.keys()))
    selected_plan_id = plan_options[selected_label]

    with st.form("create_worklog_form", clear_on_submit=True):
        content = st.text_area("日志内容", height=90)
        progress = st.text_area("当前进展", height=80)
        problem = st.text_area("遇到的问题", height=80)
        next_step = st.text_area("下一步计划", height=80)
        submitted = st.form_submit_button("新增日志", use_container_width=True)
    if submitted:
        ret = api.create_work_log(
            {
                "plan_id": selected_plan_id,
                "content": content,
                "progress": progress,
                "problem": problem,
                "next_step": next_step,
            }
        )
        if msg := check_error_msg(ret):
            st.error(msg)
        else:
            st.success("日志已新增")
            st.rerun()

    st.divider()
    logs = api.list_work_logs(plan_id=selected_plan_id)
    if not logs:
        st.info("该计划暂无日志")
        return

    for idx, l in enumerate(logs, 1):
        with st.expander(f"日志{idx} · {l.get('created_at')}"):
            st.markdown("**内容**")
            st.write(l.get("content", ""))
            st.markdown("**进展**")
            st.write(l.get("progress", ""))
            st.markdown("**问题**")
            st.write(l.get("problem", ""))
            st.markdown("**下一步**")
            st.write(l.get("next_step", ""))
