from pathlib import Path
import pytest

from app.rag.pdf_loader import PDFDocument, load_pdf
from app.rag.text_chunker import DocumentChunk, chunk_document_pages, split_text_into_chunks
from app.rag.vector_store import FAISSVectorStore, DenseSemanticVectorizer


@pytest.fixture
def sample_pages() -> list[PDFDocument]:
    path = Path("data/pdf/retail_banking_policy.pdf")
    if not path.exists():
        from data.generate_sample_policy_pdf import create_minimal_pdf
        create_minimal_pdf(path)
    return load_pdf(path)


def test_split_text_into_chunks():
    long_text = (
        "Enterprise Personal Loan Policy. "
        "The maximum personal loan amount is $100,000 for prime customers. "
        "Interest rate starts at 7.99% fixed per annum. "
        "Tenure ranges from 12 to 60 months."
    )
    chunks = split_text_into_chunks(long_text, chunk_size=100, overlap=20)
    assert len(chunks) >= 1
    assert all(len(c) > 0 for c in chunks)


def test_chunk_document_pages(sample_pages):
    chunks = chunk_document_pages(sample_pages, chunk_size=300, overlap=50)
    assert len(chunks) >= 3
    assert all(isinstance(c, DocumentChunk) for c in chunks)
    assert chunks[0].source_file == "retail_banking_policy.pdf"
    assert chunks[0].chunk_id.startswith("retail_banking_policy.pdf_p1_c")


def test_vector_store_indexing_and_search(sample_pages):
    chunks = chunk_document_pages(sample_pages, chunk_size=300, overlap=50)
    store = FAISSVectorStore(dimension=384)
    indexed_count = store.add_documents(chunks)
    assert indexed_count == len(chunks)

    stats = store.get_stats()
    assert stats["total_chunks"] == len(chunks)
    assert "retail_banking_policy.pdf" in stats["indexed_files"]

    # Search for personal loans
    results = store.similarity_search("What is the maximum personal loan amount?", top_k=2)
    assert len(results) == 2
    top_chunk, score = results[0]
    assert isinstance(top_chunk, DocumentChunk)
    assert score > 0
    # Must retrieve Personal Loans section
    assert "Personal Loan" in top_chunk.text or "100,000" in top_chunk.text or top_chunk.page_number == 1


def test_vector_store_search_empty():
    store = FAISSVectorStore()
    results = store.similarity_search("any query", top_k=3)
    assert results == []


def test_dense_semantic_vectorizer():
    vectorizer = DenseSemanticVectorizer(dimension=384)
    embs = vectorizer.encode(["Personal loan interest rate", "Daily ATM cash withdrawal limit"])
    assert len(embs) == 2
    assert len(embs[0]) == 384
    # Vectors should be L2 normalized (norm ~ 1.0)
    norm = sum(x * x for x in embs[0]) ** 0.5
    assert abs(norm - 1.0) < 1e-4

