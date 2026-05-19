from datetime import datetime
from typing import Optional

from pydantic import BaseModel
from sqlalchemy import Column, DateTime, Integer, String, func

from chatchat.server.db.base import Base


class KnowledgeBaseModel(Base):
    __tablename__ = "knowledge_base"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="knowledge base id")
    kb_name = Column(String(50), comment="knowledge base name")
    kb_info = Column(String(200), comment="knowledge base description")
    vs_type = Column(String(50), comment="vector store type")
    embed_model = Column(String(50), comment="embedding model name")
    kb_type = Column(String(32), default="generic_file", comment="knowledge base type")
    file_count = Column(Integer, default=0, comment="file count")
    create_time = Column(DateTime, default=func.now(), comment="create time")

    def __repr__(self):
        return (
            f"<KnowledgeBase(id='{self.id}', kb_name='{self.kb_name}', "
            f"kb_info='{self.kb_info}', vs_type='{self.vs_type}', "
            f"embed_model='{self.embed_model}', kb_type='{self.kb_type}', "
            f"file_count='{self.file_count}', create_time='{self.create_time}')>"
        )


class KnowledgeBaseSchema(BaseModel):
    id: int
    kb_name: str
    kb_info: Optional[str]
    vs_type: Optional[str]
    embed_model: Optional[str]
    kb_type: Optional[str]
    file_count: Optional[int]
    create_time: Optional[datetime]

    class Config:
        from_attributes = True
