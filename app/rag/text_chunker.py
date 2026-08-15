import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.rag.pdf_loader import PDFDocument


class DocumentChunk(BaseModel):
    """Represents a discrete semantic chunk of text from a PDF document."""

    chunk_id: str = Field(description="Unique deterministic identifier for the chunk")
    source_file: str = Field(description="Originating PDF filename")
    page_number: int = Field(description="1-indexed page number where chunk resides")
    total_pages: int = Field(description="Total pages in the source PDF")
    chunk_index: int = Field(description="Sequential index of this chunk within the page")
    text: str = Field(description="Cleaned text content of the chunk")
    char_count: int = Field(description="Length of chunk in characters")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional contextual metadata")


def split_text_into_chunks(
    text: str,
    chunk_size: int = 400,
    overlap: int = 80,
) -> List[str]:
    """
    Recursively splits text into overlapping chunks, attempting to break at paragraphs,
    sentences, or spaces rather than arbitrary character boundaries.
    """
    cleaned = text.strip()
    if not cleaned:
        return []

    if len(cleaned) <= chunk_size:
        return [cleaned]

    # Split into paragraphs or line breaks first
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    if not paragraphs:
        paragraphs = [cleaned]

    chunks: List[str] = []
    current_buffer = ""

    for para in paragraphs:
        # If single paragraph is longer than chunk_size, split by sentences
        if len(para) > chunk_size:
            sentences = re.split(r"(?<=[.?!])\s+", para)
            for sent in sentences:
                sent = sent.strip()
                if not sent:
                    continue
                if len(current_buffer) + len(sent) + 1 <= chunk_size:
                    current_buffer = f"{current_buffer} {sent}".strip()
                else:
                    if current_buffer:
                        chunks.append(current_buffer)
                        # Retain overlap from end of buffer
                        overlap_text = current_buffer[-overlap:] if len(current_buffer) > overlap else ""
                        current_buffer = f"{overlap_text} {sent}".strip()
                    else:
                        # Sentence itself is gigantic, slice it
                        for i in range(0, len(sent), chunk_size - overlap):
                            sub_chunk = sent[i : i + chunk_size].strip()
                            if sub_chunk:
                                chunks.append(sub_chunk)
                        current_buffer = ""
        else:
            if len(current_buffer) + len(para) + 2 <= chunk_size:
                current_buffer = f"{current_buffer}\n\n{para}".strip()
            else:
                if current_buffer:
                    chunks.append(current_buffer)
                    overlap_text = current_buffer[-overlap:] if len(current_buffer) > overlap else ""
                    current_buffer = f"{overlap_text}\n\n{para}".strip()
                else:
                    chunks.append(para)
                    current_buffer = ""

    if current_buffer and current_buffer not in chunks:
        chunks.append(current_buffer)

    return chunks


def chunk_document_pages(
    pages: List[PDFDocument],
    chunk_size: int = 400,
    overlap: int = 150,
) -> List[DocumentChunk]:
    """
    Transforms a list of PDFDocument pages into indexed DocumentChunks.
    """
    all_chunks: List[DocumentChunk] = []

    for page in pages:
        raw_text = page.text.strip()
        if not raw_text:
            continue

        text_pieces = split_text_into_chunks(raw_text, chunk_size=chunk_size, overlap=overlap)

        for idx, piece in enumerate(text_pieces):
            chunk_id = f"{page.source_file}_p{page.page_number}_c{idx + 1}"
            doc_chunk = DocumentChunk(
                chunk_id=chunk_id,
                source_file=page.source_file,
                page_number=page.page_number,
                total_pages=page.total_pages,
                chunk_index=idx + 1,
                text=piece,
                char_count=len(piece),
                metadata={
                    "source_file": page.source_file,
                    "page_number": page.page_number,
                    "chunk_id": chunk_id,
                    "total_pages": page.total_pages,
                },
            )
            all_chunks.append(doc_chunk)

    return all_chunks
