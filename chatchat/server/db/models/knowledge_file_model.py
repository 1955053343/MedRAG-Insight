from sqlalchemy import JSON, Boolean, Column, DateTime, Float, Integer, String, func

from chatchat.server.db.base import Base


class KnowledgeFileModel(Base):
    __tablename__ = "knowledge_file"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="knowledge file id")
    file_name = Column(String(255), comment="file name")
    file_ext = Column(String(10), comment="file extension")
    kb_name = Column(String(50), comment="knowledge base name")
    document_loader_name = Column(String(50), comment="document loader name")
    text_splitter_name = Column(String(50), comment="text splitter name")
    file_version = Column(Integer, default=1, comment="file version")
    file_mtime = Column(Float, default=0.0, comment="file modified time")
    file_size = Column(Integer, default=0, comment="file size")
    custom_docs = Column(Boolean, default=False, comment="whether custom docs are used")
    docs_count = Column(Integer, default=0, comment="document count")
    file_role = Column(String(32), default="generic", comment="file role")
    create_time = Column(DateTime, default=func.now(), comment="create time")

    def __repr__(self):
        return (
            f"<KnowledgeFile(id='{self.id}', file_name='{self.file_name}', "
            f"file_ext='{self.file_ext}', kb_name='{self.kb_name}', "
            f"document_loader_name='{self.document_loader_name}', "
            f"text_splitter_name='{self.text_splitter_name}', "
            f"file_version='{self.file_version}', file_role='{self.file_role}', "
            f"create_time='{self.create_time}')>"
        )


class FileDocModel(Base):
    __tablename__ = "file_doc"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="id")
    kb_name = Column(String(50), comment="knowledge base name")
    file_name = Column(String(255), comment="file name")
    doc_id = Column(String(50), comment="vector store doc id")
    meta_data = Column(JSON, default={})

    def __repr__(self):
        return (
            f"<FileDoc(id='{self.id}', kb_name='{self.kb_name}', "
            f"file_name='{self.file_name}', doc_id='{self.doc_id}', "
            f"metadata='{self.meta_data}')>"
        )
