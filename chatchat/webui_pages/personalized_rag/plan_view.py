import json
from datetime import datetime

import streamlit as st

from chatchat.webui_pages.utils import ApiRequest, check_error_msg


PRIORITY_OPTIONS = [
    ("高", "high"),
    ("中", "medium"),
    ("低", "low"),
]
STATUS_OPTIONS = [
    ("待办", "todo"),
    ("进行中", "doing"),
    ("已完成", "done"),
    ("阻塞", "blocked"),
]

PRIORITY_LABELS = [x[0] for x in PRIORITY_OPTIONS]
STATUS_LABELS = [x[0] for x in STATUS_OPTIONS]
PRIORITY_LABEL_TO_CODE = {label: code for label, code in PRIORITY_OPTIONS}
STATUS_LABEL_TO_CODE = {label: code for label, code in STATUS_OPTIONS}
PRIORITY_CODE_TO_LABEL = {code: label for label, code in PRIORITY_OPTIONS}
STATUS_CODE_TO_LABEL = {code: label for label, code in STATUS_OPTIONS}

HOUR_OPTIONS = [f"{i:02d}" for i in range(24)]
MINUTE_OPTIONS = [f"{i:02d}" for i in range(60)]


def _priority_label(code: str) -> str:
    return PRIORITY_CODE_TO_LABEL.get(code, "中")


def _status_label(code: str) -> str:
    return STATUS_CODE_TO_LABEL.get(code, "待办")


def _pack_sub_plan_extra(description: str, note: str) -> str:
    return json.dumps({"description": description, "note": note}, ensure_ascii=False)


def _unpack_sub_plan_extra(raw_note: str):
    if not raw_note:
        return "", ""
    try:
        data = json.loads(raw_note)
        if isinstance(data, dict) and ("description" in data or "note" in data):
            return str(data.get("description", "")), str(data.get("note", ""))
    except Exception:
        ...
    return "", str(raw_note)


def _format_due_text(raw_due: str) -> str:
    if not raw_due:
        return "无"
    try:
        dt = datetime.fromisoformat(raw_due)
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(raw_due)


def plan_view(api: ApiRequest):
    st.subheader("计划管理")

    @st.experimental_dialog("添加子任务", width="large")
    def add_sub_plan_dialog(plan_id: str):
        title = st.text_input("子任务名称", key=f"sub_add_title_{plan_id}")
        col1, col2 = st.columns(2)
        status_label = col1.selectbox("子任务状态", STATUS_LABELS, index=0, key=f"sub_add_status_{plan_id}")
        description = st.text_area("子任务描述", height=120, key=f"sub_add_desc_{plan_id}")
        note = st.text_area("备注", height=100, key=f"sub_add_note_{plan_id}")
        if col2.button("保存", use_container_width=True, key=f"sub_add_submit_{plan_id}"):
            if not title.strip():
                st.warning("子任务名称不能为空")
                return
            ret = api.create_sub_plan(
                plan_id,
                {
                    "title": title.strip(),
                    "status": STATUS_LABEL_TO_CODE[status_label],
                    "note": _pack_sub_plan_extra(description.strip(), note.strip()),
                },
            )
            if msg := check_error_msg(ret):
                st.error(msg)
            else:
                st.success("子任务已创建")
                st.rerun()

    @st.experimental_dialog("修改子任务", width="large")
    def edit_sub_plan_dialog(sub_plan: dict):
        sp_id = sub_plan.get("id")
        old_title = sub_plan.get("title", "")
        old_status = _status_label(sub_plan.get("status", "todo"))
        old_desc, old_note = _unpack_sub_plan_extra(sub_plan.get("note", ""))

        title = st.text_input("子任务名称", value="", placeholder=old_title, key=f"sub_edit_title_{sp_id}")
        status_label = st.selectbox(
            "子任务状态",
            STATUS_LABELS,
            index=STATUS_LABELS.index(old_status) if old_status in STATUS_LABELS else 0,
            key=f"sub_edit_status_{sp_id}",
        )
        description = st.text_area("子任务描述", value="", placeholder=old_desc, height=120, key=f"sub_edit_desc_{sp_id}")
        note = st.text_area("备注", value="", placeholder=old_note, height=100, key=f"sub_edit_note_{sp_id}")
        if st.button("保存修改", use_container_width=True, key=f"sub_edit_submit_{sp_id}"):
            new_title = title.strip() or old_title
            new_desc = description.strip() or old_desc
            new_note = note.strip() or old_note
            ret = api.update_sub_plan(
                sp_id,
                {
                    "title": new_title,
                    "status": STATUS_LABEL_TO_CODE[status_label],
                    "note": _pack_sub_plan_extra(new_desc, new_note),
                },
            )
            if msg := check_error_msg(ret):
                st.error(msg)
            else:
                st.success("子任务已更新")
                st.rerun()

    @st.experimental_dialog("添加工作日志", width="large")
    def add_work_log_dialog(plan_id: str):
        content = st.text_area("日志内容", height=100, key=f"log_add_content_{plan_id}")
        progress = st.text_area("当前进展", height=90, key=f"log_add_progress_{plan_id}")
        problem = st.text_area("遇到的问题", height=90, key=f"log_add_problem_{plan_id}")
        next_step = st.text_area("下一步计划", height=90, key=f"log_add_next_{plan_id}")
        if st.button("保存", use_container_width=True, key=f"log_add_submit_{plan_id}"):
            ret = api.create_work_log(
                {
                    "plan_id": plan_id,
                    "content": content,
                    "progress": progress,
                    "problem": problem,
                    "next_step": next_step,
                }
            )
            if msg := check_error_msg(ret):
                st.error(msg)
            else:
                st.success("工作日志已创建")
                st.rerun()

    @st.experimental_dialog("修改工作日志", width="large")
    def edit_work_log_dialog(log_item: dict):
        log_id = log_item.get("id")
        old_content = log_item.get("content", "")
        old_progress = log_item.get("progress", "")
        old_problem = log_item.get("problem", "")
        old_next = log_item.get("next_step", "")

        content = st.text_area("日志内容", value="", placeholder=old_content, height=100, key=f"log_edit_content_{log_id}")
        progress = st.text_area("当前进展", value="", placeholder=old_progress, height=90, key=f"log_edit_progress_{log_id}")
        problem = st.text_area("遇到的问题", value="", placeholder=old_problem, height=90, key=f"log_edit_problem_{log_id}")
        next_step = st.text_area("下一步计划", value="", placeholder=old_next, height=90, key=f"log_edit_next_{log_id}")
        if st.button("保存修改", use_container_width=True, key=f"log_edit_submit_{log_id}"):
            ret = api.update_work_log(
                log_id,
                {
                    "content": content.strip() or old_content,
                    "progress": progress.strip() or old_progress,
                    "problem": problem.strip() or old_problem,
                    "next_step": next_step.strip() or old_next,
                },
            )
            if msg := check_error_msg(ret):
                st.error(msg)
            else:
                st.success("工作日志已更新")
                st.rerun()

    with st.expander("新建计划", expanded=False):
        title = st.text_input("计划名称", key="prag_plan_create_title")
        project = st.text_input("所属项目", key="prag_plan_create_project")
        description = st.text_area("任务描述", height=80, key="prag_plan_create_description")
        col1, col2 = st.columns(2)
        priority_label = col1.selectbox("优先级", PRIORITY_LABELS, index=1, key="prag_plan_create_priority")
        status_label = col2.selectbox("状态", STATUS_LABELS, index=0, key="prag_plan_create_status")

        due_enabled = st.checkbox("设置截止时间", value=True, key="prag_plan_due_enabled")
        due_col1, due_col2, due_col3 = st.columns([2, 1, 1])
        due_date = due_col1.date_input("截止日期", key="prag_plan_due_date")
        due_hour = due_col2.selectbox("小时", HOUR_OPTIONS, index=18, key="prag_plan_due_hour")
        due_minute = due_col3.selectbox("分钟", MINUTE_OPTIONS, index=0, key="prag_plan_due_minute")

        if st.button("创建计划", use_container_width=True, key="prag_plan_create_submit"):
            if not title.strip():
                st.warning("计划名称不能为空")
            else:
                due_date_value = None
                if due_enabled:
                    due_date_value = datetime(
                        due_date.year,
                        due_date.month,
                        due_date.day,
                        int(due_hour),
                        int(due_minute),
                    ).isoformat()
                ret = api.create_plan(
                    {
                        "title": title.strip(),
                        "project": project.strip(),
                        "description": description,
                        "priority": PRIORITY_LABEL_TO_CODE[priority_label],
                        "status": STATUS_LABEL_TO_CODE[status_label],
                        "due_date": due_date_value,
                    }
                )
                if msg := check_error_msg(ret):
                    st.error(msg)
                else:
                    st.success("计划已创建")
                    st.rerun()

    status_filter_label = st.selectbox("按状态筛选", ["全部"] + STATUS_LABELS, index=0)
    status_filter_code = "" if status_filter_label == "全部" else STATUS_LABEL_TO_CODE[status_filter_label]
    plans = api.list_plans(status_filter_code)
    if not plans:
        st.info("暂无计划")
        return

    for p in plans:
        status_text = _status_label(p.get("status", "todo"))
        priority_text = _priority_label(p.get("priority", "medium"))
        header = f"{p.get('title')} · {status_text} · {priority_text}"

        with st.expander(header, expanded=False):
            st.caption(f"id={p.get('id')} | project={p.get('project', '')} | due={_format_due_text(p.get('due_date'))}")
            st.write(p.get("description", ""))

            col1, col2, col3 = st.columns(3)
            current_status_label = _status_label(p.get("status", "todo"))
            current_priority_label = _priority_label(p.get("priority", "medium"))

            new_status_label = col1.selectbox(
                "更新状态",
                STATUS_LABELS,
                index=STATUS_LABELS.index(current_status_label),
                key=f"plan_status_{p['id']}",
            )
            new_priority_label = col2.selectbox(
                "更新优先级",
                PRIORITY_LABELS,
                index=PRIORITY_LABELS.index(current_priority_label),
                key=f"plan_priority_{p['id']}",
            )
            if col3.button("保存计划", key=f"save_plan_{p['id']}"):
                ret = api.update_plan(
                    p["id"],
                    {
                        "status": STATUS_LABEL_TO_CODE[new_status_label],
                        "priority": PRIORITY_LABEL_TO_CODE[new_priority_label],
                    },
                )
                if msg := check_error_msg(ret):
                    st.error(msg)
                else:
                    st.success("计划已更新")
                    st.rerun()

            action_cols = st.columns(3)
            if action_cols[0].button("管理子任务", key=f"open_sub_add_{p['id']}"):
                add_sub_plan_dialog(p["id"])
            if action_cols[1].button("添加工作日志", key=f"open_log_add_{p['id']}"):
                add_work_log_dialog(p["id"])
            if action_cols[2].button("删除计划", key=f"del_plan_{p['id']}"):
                ret = api.delete_plan(p["id"])
                if msg := check_error_msg(ret):
                    st.error(msg)
                else:
                    st.success("计划已删除")
                    st.rerun()

            sub_plans = api.list_sub_plans(p["id"])
            st.markdown("#### 子任务")
            if not sub_plans:
                st.caption("暂无子任务")
            else:
                for idx, s in enumerate(sub_plans, 1):
                    s_desc, s_note = _unpack_sub_plan_extra(s.get("note", ""))
                    s_status = _status_label(s.get("status", "todo"))
                    fold_key = f"sub_fold_{s['id']}"
                    opened = st.toggle(
                        f"子任务{idx} · {s.get('title', '')} · {s_status}",
                        value=False,
                        key=fold_key,
                    )
                    if opened:
                        st.markdown("**子任务描述**")
                        st.write(s_desc or "—")
                        st.markdown("**备注**")
                        st.write(s_note or "—")
                        sub_cols = st.columns(2)
                        if sub_cols[0].button("更新", key=f"edit_sub_{s['id']}"):
                            edit_sub_plan_dialog(s)
                        if sub_cols[1].button("删除", key=f"del_sub_{s['id']}"):
                            ret = api.delete_sub_plan(s["id"])
                            if msg := check_error_msg(ret):
                                st.error(msg)
                            else:
                                st.success("子任务已删除")
                                st.rerun()
                    st.divider()

            logs = api.list_work_logs(plan_id=p["id"])
            st.markdown("#### 工作日志")
            if not logs:
                st.caption("暂无工作日志")
            else:
                for idx, l in enumerate(logs, 1):
                    log_title = f"日志{idx} · {l.get('created_at') or ''}"
                    fold_key = f"log_fold_{l['id']}"
                    opened = st.toggle(log_title, value=False, key=fold_key)
                    if opened:
                        st.markdown("**内容**")
                        st.write(l.get("content", "") or "—")
                        st.markdown("**进展**")
                        st.write(l.get("progress", "") or "—")
                        st.markdown("**问题**")
                        st.write(l.get("problem", "") or "—")
                        st.markdown("**下一步**")
                        st.write(l.get("next_step", "") or "—")
                        log_cols = st.columns(2)
                        if log_cols[0].button("更新", key=f"edit_log_{l['id']}"):
                            edit_work_log_dialog(l)
                        if log_cols[1].button("删除", key=f"del_log_{l['id']}"):
                            ret = api.delete_work_log(l["id"])
                            if msg := check_error_msg(ret):
                                st.error(msg)
                            else:
                                st.success("工作日志已删除")
                                st.rerun()
                    st.divider()
