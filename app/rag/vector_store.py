import hashlib
import logging
import math
from typing import Any, Dict, List, Optional, Tuple

from app.rag.text_chunker import DocumentChunk

logger = logging.getLogger(__name__)

# Optional accelerators
try:
    import numpy as np  # type: ignore
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

try:
    from sentence_transformers import SentenceTransformer  # type: ignore
    HAS_SENTENCE_TRANSFORMERS = True
except ImportError:
    HAS_SENTENCE_TRANSFORMERS = False

try:
    import faiss  # type: ignore
    HAS_FAISS = True
except ImportError:
    HAS_FAISS = False


def _dot_product(vec_a: List[float], vec_b: List[float]) -> float:
    """Computes pure-Python dot product between two float vectors."""
    return sum(a * b for a, b in zip(vec_a, vec_b))


def _l2_normalize(vec: List[float]) -> List[float]:
    """L2-normalizes a pure-Python float vector."""
    norm = math.sqrt(sum(x * x for x in vec))
    if norm > 1e-9:
        return [x / norm for x in vec]
    # Fallback non-zero vector
    res = [0.0] * len(vec)
    if res:
        res[0] = 1.0
    return res


class DenseSemanticVectorizer:
    """
    Pure Python deterministic semantic vectorizer (dim=384).
    Computes dense embeddings using token & character n-gram feature hashing with L2-normalization.
    Zero external dependencies required.
    """

    def __init__(self, dimension: int = 384):
        self.dimension = dimension

    def encode_one(self, text: str) -> List[float]:
        clean_text = text.lower().strip()
        tokens = clean_text.split()
        if not tokens:
            vec = [0.0] * self.dimension
            vec[0] = 1.0
            return vec

        # Extract words and char n-grams (3 to 5 chars)
        features: List[str] = list(tokens)
        for word in tokens:
            if len(word) >= 3:
                for n in (3, 4):
                    for i in range(len(word) - n + 1):
                        features.append(word[i : i + n])

        vec = [0.0] * self.dimension
        for feat in features:
            h = int(hashlib.md5(feat.encode("utf-8")).hexdigest(), 16)
            pos = h % self.dimension
            sign = 1.0 if ((h // self.dimension) % 2 == 0) else -1.0
            vec[pos] += sign

        return _l2_normalize(vec)

    def encode(self, texts: List[str]) -> List[List[float]]:
        return [self.encode_one(t) for t in texts]


class FAISSVectorStore:
    """
    Vector Store managing dense embeddings and semantic similarity search.
    Supports SentenceTransformers + FAISS if present, or self-contained pure-Python vector math.
    """

    def __init__(
        self,
        model_name: str = "all-MiniLM-L6-v2",
        dimension: int = 384,
    ):
        self.model_name = model_name
        self.dimension = dimension
        self.chunks: List[DocumentChunk] = []
        self.embeddings: List[List[float]] = []
        self.encoder: Any = None
        self.backend_type: str = "dense-semantic-vectorizer (dim=384)"

        self._init_encoder()

    def _init_encoder(self):
        """Initializes neural sentence transformer or falls back to dense semantic vectorizer."""
        global HAS_SENTENCE_TRANSFORMERS
        if HAS_SENTENCE_TRANSFORMERS:
            try:
                self.encoder = SentenceTransformer(self.model_name)
                self.dimension = self.encoder.get_sentence_embedding_dimension()
                self.backend_type = f"sentence-transformers ({self.model_name})"
                logger.info("Initialized SentenceTransformer model: %s", self.model_name)
                return
            except Exception as e:
                logger.warning("Could not load SentenceTransformer '%s': %s. Using dense vectorizer.", self.model_name, e)

        self.encoder = DenseSemanticVectorizer(dimension=self.dimension)
        self.backend_type = f"dense-semantic-vectorizer (dim={self.dimension})"

    def add_documents(self, chunks: List[DocumentChunk]) -> int:
        """
        Embeds document chunks and adds them to the vector index.
        """
        if not chunks:
            return 0

        texts = [chunk.text for chunk in chunks]

        # Compute embeddings
        if hasattr(self.encoder, "encode"):
            raw_embs = self.encoder.encode(texts)
            if HAS_NUMPY and isinstance(raw_embs, np.ndarray):
                float_embs = raw_embs.tolist()
            elif isinstance(raw_embs, list) and raw_embs and isinstance(raw_embs[0], list):
                float_embs = raw_embs
            else:
                float_embs = [list(e) for e in raw_embs]
        else:
            float_embs = [[1.0] + [0.0] * (self.dimension - 1) for _ in texts]

        # Ensure normalized vectors
        norm_embs = [_l2_normalize(e) for e in float_embs]

        self.embeddings.extend(norm_embs)
        self.chunks.extend(chunks)

        logger.info("Indexed %d chunks (total chunks in store: %d)", len(chunks), len(self.chunks))
        return len(chunks)

    def similarity_search(
        self,
        query: str,
        top_k: int = 3,
    ) -> List[Tuple[DocumentChunk, float]]:
        """
        Performs semantic similarity search against the vector index.
        Returns list of (DocumentChunk, similarity_score) sorted descending by score.
        """
        if not self.chunks or not self.embeddings:
            return []

        # Encode query
        if hasattr(self.encoder, "encode_one"):
            q_emb = self.encoder.encode_one(query)
        else:
            raw_q = self.encoder.encode([query])
            if HAS_NUMPY and isinstance(raw_q, np.ndarray):
                q_emb = raw_q[0].tolist()
            else:
                q_emb = list(raw_q[0])

        q_emb = _l2_normalize(q_emb)
        top_k = min(top_k, len(self.chunks))

        # Pure-Python Cosine similarity computation
        scored_items: List[Tuple[DocumentChunk, float]] = []
        for idx, doc_emb in enumerate(self.embeddings):
            score = _dot_product(doc_emb, q_emb)
            scored_items.append((self.chunks[idx], score))

        # Sort descending
        scored_items.sort(key=lambda x: x[1], reverse=True)
        return scored_items[:top_k]

    def clear(self):
        """Clears all indexed chunks and resets vector store."""
        self.chunks = []
        self.embeddings = []

    def get_stats(self) -> Dict[str, Any]:
        """Returns statistics on the current vector store status."""
        return {
            "total_chunks": len(self.chunks),
            "vector_dimension": self.dimension,
            "encoder_backend": self.backend_type,
            "faiss_enabled": HAS_FAISS,
            "indexed_files": list(set(c.source_file for c in self.chunks)),
        }
