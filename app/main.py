import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.rag.pdf_loader import (
    InvalidPDFError,
    PDFDocument,
    load_pdf,
    load_pdf_directory,
    load_pdf_from_bytes,
)
from app.rag.text_chunker import DocumentChunk, chunk_document_pages
from app.rag.vector_store import FAISSVectorStore
from app.services.llm_service import BaseLLMService, get_llm_service

logger = logging.getLogger("enterprise_qa")
logging.basicConfig(level=logging.INFO)

# Configuration & Paths
BASE_DIR = Path(__file__).resolve().parent.parent
PDF_STORAGE_DIR = BASE_DIR / "data" / "pdf"
STATIC_DIR = BASE_DIR / "app" / "static"

PDF_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR.mkdir(parents=True, exist_ok=True)

# Global Vector Store Instance
vector_store = FAISSVectorStore(dimension=384)


def rebuild_vector_index() -> int:
    """Loads all PDFs in data/pdf/, chunks them, and populates the vector store."""
    vector_store.clear()
    pages = load_pdf_directory(PDF_STORAGE_DIR)
    if not pages:
        logger.info("No PDF policy documents found in %s", PDF_STORAGE_DIR)
        return 0

    chunks = chunk_document_pages(pages, chunk_size=350, overlap=60)
    indexed_count = vector_store.add_documents(chunks)
    logger.info("Successfully indexed %d chunks across %d pages into vector store.", indexed_count, len(pages))
    return indexed_count


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager to index existing documents on startup."""
    rebuild_vector_index()
    yield


app = FastAPI(
    title="Enterprise Banking Document Q&A API",
    description=(
        "Production-grade Retrieval-Augmented Generation (RAG) backend for querying enterprise banking policy documents. "
        "Supports strict PDF-only ingestion, semantic FAISS vector search, and AI generation (Mock Claude / Ollama Llama 3.2)."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Enable CORS for local and enterprise web clients
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount Static Assets
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# --- Pydantic Schemas ---
class HealthResponse(BaseModel):
    status: str = Field(json_schema_extra={"example": "healthy"})
    pdf_count: int = Field(json_schema_extra={"example": 1})
    indexed_chunks: int = Field(json_schema_extra={"example": 3})
    llm_provider: str = Field(json_schema_extra={"example": "mock"})


class DocumentSummary(BaseModel):
    filename: str
    file_size_bytes: int
    total_pages: int


class DocumentUploadResponse(BaseModel):
    message: str
    filename: str
    file_size_bytes: int
    extracted_pages: int
    indexed_chunks: int


class QuestionRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=3,
        description="The natural language question to ask about banking policies",
        json_schema_extra={"example": "What is the maximum personal loan amount?"},
    )
    top_k: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Number of relevant document chunks/pages to retrieve",
    )
    llm_provider: Optional[str] = Field(
        default=None,
        description="Optional override for LLM backend ('mock' or 'llama3.2')",
    )


class SourceCitation(BaseModel):
    source_file: str
    page_number: int
    total_pages: int
    chunk_id: str
    similarity_score: float
    snippet: str


class AnswerResponse(BaseModel):
    question: str
    answer: str
    sources: List[SourceCitation]
    llm_provider: str


class SystemStatsResponse(BaseModel):
    total_documents: int
    total_chunks: int
    vector_dimension: int
    encoder_backend: str
    faiss_enabled: bool
    indexed_files: List[str]


# --- Endpoints ---
@app.get("/", include_in_schema=False)
def serve_ui():
    """Serves the interactive Enterprise Banking Q&A web interface."""
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"message": "Enterprise Document Q&A API is active. Visit /docs for Swagger UI."}


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health_check():
    """System health check returning vector index statistics and active LLM configuration."""
    pdf_files = list(PDF_STORAGE_DIR.glob("*.pdf"))
    provider = os.getenv("LLM_PROVIDER", "mock")
    stats = vector_store.get_stats()
    return HealthResponse(
        status="healthy",
        pdf_count=len(pdf_files),
        indexed_chunks=stats["total_chunks"],
        llm_provider=provider,
    )


@app.get("/api/stats", response_model=SystemStatsResponse, tags=["System"])
def get_system_stats():
    """Returns comprehensive metrics on document and vector store health."""
    stats = vector_store.get_stats()
    pdf_files = list(PDF_STORAGE_DIR.glob("*.pdf"))
    return SystemStatsResponse(
        total_documents=len(pdf_files),
        total_chunks=stats["total_chunks"],
        vector_dimension=stats["vector_dimension"],
        encoder_backend=stats["encoder_backend"],
        faiss_enabled=stats["faiss_enabled"],
        indexed_files=stats["indexed_files"],
    )


@app.get(
    "/api/documents",
    response_model=List[DocumentSummary],
    tags=["Document Ingestion"],
    summary="List all loaded banking policy PDFs",
)
def list_documents():
    """Returns a list of all validated PDF documents currently stored in the system."""
    summaries: List[DocumentSummary] = []
    for pdf_path in PDF_STORAGE_DIR.glob("*.pdf"):
        try:
            pages = load_pdf(pdf_path)
            summaries.append(
                DocumentSummary(
                    filename=pdf_path.name,
                    file_size_bytes=pdf_path.stat().st_size,
                    total_pages=len(pages),
                )
            )
        except Exception:
            continue
    return summaries


@app.post(
    "/api/documents/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Document Ingestion"],
    summary="Upload a new banking policy PDF",
)
async def upload_pdf_document(file: UploadFile = File(...)):
    """
    Accepts exclusively `.pdf` files.
    Validates extension, checks PDF magic bytes, saves to `data/pdf/`,
    extracts text, chunks content, and indexes into the vector store.
    """
    filename = file.filename or "document.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format: '{filename}'. Only .pdf files are accepted.",
        )

    try:
        content = await file.read()
        # Strictly validates header & structure
        documents = load_pdf_from_bytes(content, filename=filename)

        # Save to disk
        target_path = PDF_STORAGE_DIR / filename
        target_path.write_bytes(content)

        # Re-index all PDFs to maintain unified vector space
        rebuild_vector_index()

        chunks = chunk_document_pages(documents, chunk_size=350, overlap=60)

        return DocumentUploadResponse(
            message="PDF successfully uploaded, extracted, and indexed.",
            filename=filename,
            file_size_bytes=len(content),
            extracted_pages=len(documents),
            indexed_chunks=len(chunks),
        )
    except InvalidPDFError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process PDF upload: {str(e)}",
        )


@app.delete(
    "/api/documents/{filename}",
    tags=["Document Ingestion"],
    summary="Delete a policy PDF document",
)
def delete_document(filename: str):
    """Deletes a document from storage and refreshes the vector index."""
    target_path = PDF_STORAGE_DIR / filename
    if not target_path.exists() or not target_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{filename}' not found.",
        )

    target_path.unlink()
    rebuild_vector_index()
    return {"message": f"Document '{filename}' successfully deleted and index rebuilt."}


@app.post(
    "/api/documents/reindex",
    tags=["Document Ingestion"],
    summary="Rebuild vector index from all stored PDFs",
)
def trigger_reindex():
    """Forces a complete re-chunking and vector re-indexing of all stored PDF files."""
    chunk_count = rebuild_vector_index()
    return {"message": "Vector store successfully re-indexed.", "total_chunks": chunk_count}


@app.post(
    "/api/qa/ask",
    response_model=AnswerResponse,
    tags=["Q&A Inference"],
    summary="Ask a question about banking policy documents",
)
def ask_question(request: QuestionRequest):
    """
    RAG Q&A Pipeline:
    1. Embeds query and performs semantic search over the vector index.
    2. Retrieves top-K most relevant chunks with similarity scores.
    3. Assembles context and calls the active LLM service (Ollama Llama 3.2 / Mock Claude).
    4. Returns grounded answer with transparent citation metadata.
    """
    # Ensure documents exist
    if vector_store.get_stats()["total_chunks"] == 0:
        # Attempt auto-rebuild in case new files were placed directly in data/pdf
        rebuild_vector_index()

    if vector_store.get_stats()["total_chunks"] == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No indexed policy chunks available. Please upload at least one banking policy PDF.",
        )

    # Perform semantic similarity search
    results = vector_store.similarity_search(request.question, top_k=request.top_k)

    if not results:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No relevant passages could be retrieved for the query.",
        )

    # Format context & citations
    context_blocks: List[str] = []
    citations: List[SourceCitation] = []

    for chunk, score in results:
        context_blocks.append(
            f"[Document: {chunk.source_file}, Page {chunk.page_number}]\n{chunk.text}"
        )
        citations.append(
            SourceCitation(
                source_file=chunk.source_file,
                page_number=chunk.page_number,
                total_pages=chunk.total_pages,
                chunk_id=chunk.chunk_id,
                similarity_score=round(score, 4),
                snippet=chunk.text,
            )
        )

    full_context = "\n\n---\n\n".join(context_blocks)

    # Select LLM service
    service_type = request.llm_provider or os.getenv("LLM_PROVIDER", "mock")
    llm: BaseLLMService = get_llm_service(service_type=service_type)

    answer = llm.generate_answer(query=request.question, context=full_context)
    active_provider_name = "Ollama (Llama 3.2)" if service_type in ("llama3.2", "ollama", "ollama3.2") else "Mock Claude"

    return AnswerResponse(
        question=request.question,
        answer=answer,
        sources=citations,
        llm_provider=active_provider_name,
    )
