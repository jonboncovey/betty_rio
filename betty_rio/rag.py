"""RAG pipeline: index documents, embed queries, retrieve context."""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class RagPipeline:
    """Retrieval-Augmented Generation pipeline using ChromaDB + sentence-transformers."""

    def __init__(self, db_path: str, embedding_model: str, top_k: int = 5):
        self._db_path = db_path
        self._model_name = embedding_model
        self._top_k = top_k
        self._collection = None
        self._embedder = None

    def initialize(self) -> None:
        """Load the embedding model and connect to ChromaDB."""
        import chromadb
        from sentence_transformers import SentenceTransformer

        logger.info("Loading embedding model: %s", self._model_name)
        self._embedder = SentenceTransformer(self._model_name)

        logger.info("Opening ChromaDB at: %s", self._db_path)
        client = chromadb.PersistentClient(path=self._db_path)
        self._collection = client.get_or_create_collection(
            name="z32_knowledge",
            metadata={"hnsw:space": "cosine"},
        )
        logger.info("RAG collection has %d documents", self._collection.count())

    def index_file(self, path: str | Path, source_label: str = "") -> int:
        """Split a text/markdown file into chunks, embed, and store."""
        if self._collection is None or self._embedder is None:
            raise RuntimeError("Call initialize() first")

        text = Path(path).read_text(encoding="utf-8")
        chunks = self._chunk_text(text)

        if not chunks:
            return 0

        ids = [f"{Path(path).stem}_{i}" for i in range(len(chunks))]
        metadatas = [{"source": source_label or str(path), "chunk": i} for i in range(len(chunks))]

        embeddings = self._embedder.encode(chunks, show_progress_bar=False).tolist()

        self._collection.upsert(
            ids=ids,
            documents=chunks,
            embeddings=embeddings,
            metadatas=metadatas,
        )

        logger.info("Indexed %d chunks from %s", len(chunks), path)
        return len(chunks)

    def query(self, question: str, n_results: int | None = None) -> list[str]:
        """Retrieve the most relevant chunks for a question."""
        if self._collection is None or self._embedder is None:
            raise RuntimeError("Call initialize() first")

        k = n_results or self._top_k
        embedding = self._embedder.encode([question]).tolist()

        results = self._collection.query(
            query_embeddings=embedding,
            n_results=k,
        )

        docs = results.get("documents", [[]])[0]
        return docs

    def _chunk_text(self, text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
        """Split text into overlapping chunks by approximate token count."""
        words = text.split()
        chunks = []
        start = 0

        while start < len(words):
            end = min(start + chunk_size, len(words))
            chunk = " ".join(words[start:end])
            if chunk.strip():
                chunks.append(chunk)
            start += chunk_size - overlap

        return chunks
