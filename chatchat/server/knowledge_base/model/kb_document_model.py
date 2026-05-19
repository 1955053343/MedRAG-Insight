from langchain.docstore.document import Document


class DocumentWithVSId(Document):
    """
    矢量化后的文档
    """

    id: str = None
    score: float = 3.0
    dense_score: float = 0.0
    sparse_score: float = 0.0
    graph_score: float = 0.0
    rerank_score: float = 0.0
    final_score: float = 0.0
