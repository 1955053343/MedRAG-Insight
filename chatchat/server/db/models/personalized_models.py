import uuid

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text, func

from chatchat.server.db.base import Base


def _gen_id() -> str:
    return uuid.uuid4().hex


class ProfileModel(Base):
    __tablename__ = "profile"

    id = Column(Integer, primary_key=True, default=1, comment="single user profile id")
    identity = Column(String(50), default="", comment="user identity")
    major = Column(String(100), default="", comment="major")
    research_interest = Column(String(255), default="", comment="research interest")
    language_preference = Column(String(50), default="zh", comment="language preference")
    answer_style = Column(String(50), default="structured", comment="answer style")
    coding_preference = Column(Boolean, default=True, comment="prefer code examples")
    point_preference = Column(Boolean, default=True, comment="prefer bullet answers")
    long_term_goal = Column(Text, default="", comment="long term goal")
    extra_info = Column(Text, default="", comment="extra profile information")
    created_at = Column(DateTime, default=func.now(), comment="created time")
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), comment="updated time")


class MemoryModel(Base):
    __tablename__ = "memory"

    id = Column(String(32), primary_key=True, default=_gen_id, comment="memory id")
    content = Column(Text, nullable=False, comment="memory content")
    category = Column(String(50), default="fact", index=True, comment="memory category")
    source_type = Column(String(50), default="manual", comment="source type")
    source_ref = Column(String(255), default="", comment="source reference")
    importance = Column(Integer, default=1, comment="importance score")
    confirmed = Column(Boolean, default=False, index=True, comment="confirmed flag")
    enabled = Column(Boolean, default=True, index=True, comment="enabled flag")
    pinned = Column(Boolean, default=False, index=True, comment="pinned flag")
    use_count = Column(Integer, default=0, comment="memory use count")
    created_at = Column(DateTime, default=func.now(), comment="created time")
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), comment="updated time")


class PlanModel(Base):
    __tablename__ = "plan"

    id = Column(String(32), primary_key=True, default=_gen_id, comment="plan id")
    title = Column(String(255), nullable=False, comment="plan title")
    project = Column(String(255), default="", comment="project name")
    description = Column(Text, default="", comment="plan description")
    priority = Column(String(20), default="medium", index=True, comment="priority")
    status = Column(String(20), default="todo", index=True, comment="status")
    start_time = Column(DateTime, nullable=True, comment="start time")
    due_date = Column(DateTime, nullable=True, index=True, comment="due date")
    created_at = Column(DateTime, default=func.now(), comment="created time")
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), comment="updated time")


class SubPlanModel(Base):
    __tablename__ = "sub_plan"

    id = Column(String(32), primary_key=True, default=_gen_id, comment="sub plan id")
    plan_id = Column(String(32), nullable=False, index=True, comment="parent plan id")
    title = Column(String(255), nullable=False, comment="sub plan title")
    status = Column(String(20), default="todo", index=True, comment="status")
    note = Column(Text, default="", comment="sub plan note")
    created_at = Column(DateTime, default=func.now(), comment="created time")
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), comment="updated time")


class WorkLogModel(Base):
    __tablename__ = "work_log"

    id = Column(String(32), primary_key=True, default=_gen_id, comment="work log id")
    plan_id = Column(String(32), nullable=False, index=True, comment="parent plan id")
    content = Column(Text, default="", comment="log content")
    progress = Column(Text, default="", comment="progress description")
    problem = Column(Text, default="", comment="problem description")
    next_step = Column(Text, default="", comment="next step description")
    created_at = Column(DateTime, default=func.now(), index=True, comment="created time")
