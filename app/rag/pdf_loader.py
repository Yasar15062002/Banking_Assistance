import io
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
import pypdf

logger = logging.getLogger(__name__)


class PDFDocument(BaseModel):
    """Represents an extracted page from a PDF document."""

    source_file: str = Field(description="Name or path of the source PDF document")
    page_number: int = Field(description="1-indexed page number within the document")
    total_pages: int = Field(description="Total number of pages in the source document")
    text: str = Field(description="Extracted and cleaned textual content of the page")
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Arbitrary additional metadata (e.g. char count, file size)",
    )


class InvalidPDFError(Exception):
    """Raised when an uploaded or read file is not a valid PDF."""

    pass


def is_valid_pdf_content(content: bytes) -> bool:
    """Verifies that byte stream starts with the PDF magic header."""
    if len(content) < 4:
        return False
    return content.startswith(b"%PDF")


def clean_extracted_text(text: Optional[str]) -> str:
    """Normalizes whitespace and cleans extracted text."""
    if not text:
        return ""
    # Normalize carriage returns and clean extra blank lines
    lines = [line.strip() for line in text.splitlines()]
    # Rejoin lines while collapsing excessive empty lines
    cleaned = "\n".join(line for line in lines if line)
    return cleaned.strip()


def load_pdf_from_bytes(
    file_bytes: bytes, filename: str = "uploaded_document.pdf"
) -> List[PDFDocument]:
    """
    Extracts text and metadata page-by-page from raw PDF bytes.

    Args:
        file_bytes: Raw binary content of the PDF.
        filename: Name identifier of the PDF file.

    Returns:
        List of PDFDocument objects, one per page.

    Raises:
        InvalidPDFError: If file_bytes is not a valid PDF.
    """
    if not filename.lower().endswith(".pdf"):
        raise InvalidPDFError(
            f"File '{filename}' does not have a .pdf extension. Only PDF documents are allowed."
        )

    if not is_valid_pdf_content(file_bytes):
        raise InvalidPDFError(
            f"File '{filename}' does not have a valid PDF header (%PDF-)."
        )

    try:
        reader = pypdf.PdfReader(io.BytesIO(file_bytes))
    except Exception as e:
        raise InvalidPDFError(f"Failed to parse PDF '{filename}': {str(e)}") from e

    total_pages = len(reader.pages)
    if total_pages == 0:
        logger.warning("PDF '%s' has 0 pages.", filename)
        return []

    documents: List[PDFDocument] = []
    for idx, page in enumerate(reader.pages):
        page_num = idx + 1
        raw_text = page.extract_text() or ""
        cleaned_text = clean_extracted_text(raw_text)

        doc = PDFDocument(
            source_file=filename,
            page_number=page_num,
            total_pages=total_pages,
            text=cleaned_text,
            metadata={
                "source_file": filename,
                "page": page_num,
                "total_pages": total_pages,
                "char_count": len(cleaned_text),
            },
        )
        documents.append(doc)

    return documents


def load_pdf(file_path: str | Path) -> List[PDFDocument]:
    """
    Loads and extracts text from a local PDF file path.

    Args:
        file_path: Absolute or relative Path to the PDF file.

    Returns:
        List of PDFDocument objects.

    Raises:
        FileNotFoundError: If the path does not exist.
        InvalidPDFError: If the file is not a valid PDF.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found at: {path}")

    if not path.is_file():
        raise InvalidPDFError(f"Path is not a regular file: {path}")

    if path.suffix.lower() != ".pdf":
        raise InvalidPDFError(
            f"Expected a PDF file with .pdf extension, got: {path.name}"
        )

    content = path.read_bytes()
    return load_pdf_from_bytes(content, filename=path.name)


def load_pdf_directory(
    directory_path: str | Path = "data/pdf",
) -> List[PDFDocument]:
    """
    Scans a directory, strictly filters for .pdf files, ignores all non-PDF files,
    and extracts text from all valid PDFs.

    Args:
        directory_path: Path to the directory containing PDF files.

    Returns:
        Consolidated list of PDFDocument objects across all processed PDFs.
    """
    dir_path = Path(directory_path)
    if not dir_path.exists() or not dir_path.is_dir():
        logger.warning("Directory '%s' does not exist or is not a directory.", dir_path)
        return []

    all_documents: List[PDFDocument] = []

    for item in dir_path.iterdir():
        # Ignore hidden files, directories, and non-pdf files
        if item.is_dir() or item.name.startswith("."):
            continue

        if item.suffix.lower() != ".pdf":
            logger.info("Ignoring non-PDF file: %s", item.name)
            continue

        try:
            docs = load_pdf(item)
            all_documents.extend(docs)
            logger.info("Successfully loaded %d pages from '%s'", len(docs), item.name)
        except Exception as err:
            logger.error("Error processing PDF file '%s': %s", item.name, err)

    return all_documents
