import streamlit as st

from chatchat.webui_pages.utils import ApiRequest, check_error_msg, check_success_msg


ANSWER_STYLE_OPTIONS = [
    ("结构化", "structured"),
    ("简洁", "concise"),
    ("详细", "detailed"),
    ("学术化", "academic"),
    ("工程化", "engineering"),
]


STYLE_LABEL_TO_CODE = {label: code for label, code in ANSWER_STYLE_OPTIONS}
STYLE_CODE_TO_LABEL = {code: label for label, code in ANSWER_STYLE_OPTIONS}


def profile_view(api: ApiRequest):
    st.subheader("用户画像")
    data = api.get_profile() or {}
    raw_style = data.get("answer_style", "structured")
    normalized_style_code = STYLE_LABEL_TO_CODE.get(raw_style, raw_style)
    if normalized_style_code not in STYLE_CODE_TO_LABEL:
        normalized_style_code = "structured"
    current_style_label = STYLE_CODE_TO_LABEL[normalized_style_code]

    with st.form("profile_form", clear_on_submit=False):
        identity = st.text_input("用户身份", value=data.get("identity", ""))
        major = st.text_input("所属专业", value=data.get("major", ""))
        research_interest = st.text_input("研究方向", value=data.get("research_interest", ""))
        language_preference = st.text_input("常用语言", value=data.get("language_preference", "zh"))
        answer_style_label = st.selectbox(
            "回答风格",
            [x[0] for x in ANSWER_STYLE_OPTIONS],
            index=[x[0] for x in ANSWER_STYLE_OPTIONS].index(current_style_label),
        )
        coding_preference = st.checkbox("偏好代码示例", value=bool(data.get("coding_preference", True)))
        point_preference = st.checkbox("偏好分点回答", value=bool(data.get("point_preference", True)))
        long_term_goal = st.text_area("长期目标", value=data.get("long_term_goal", ""), height=100)
        extra_info = st.text_area("补充说明", value=data.get("extra_info", ""), height=160)
        submitted = st.form_submit_button("保存画像", use_container_width=True)

    if submitted:
        payload = {
            "identity": identity,
            "major": major,
            "research_interest": research_interest,
            "language_preference": language_preference,
            "answer_style": STYLE_LABEL_TO_CODE[answer_style_label],
            "coding_preference": coding_preference,
            "point_preference": point_preference,
            "long_term_goal": long_term_goal,
            "extra_info": extra_info,
        }
        ret = api.update_profile(payload)
        if msg := check_error_msg(ret):
            st.error(msg)
        else:
            st.success(check_success_msg(ret) or "画像已更新")
