import tempfile
from pathlib import Path
import pytest

from app.rag.pdf_loader import (
    PDFDocument,
    InvalidPDFError,
    load_pdf,
    load_pdf_from_bytes,
    load_pdf_directory,
    is_valid_pdf_content,
)


@pytest.fixture
def sample_pdf_path() -> Path:
    """Returns path to the pre-generated sample retail banking policy PDF."""
    path = Path("data/pdf/retail_banking_policy.pdf")
    if not path.exists():
        from data.generate_sample_policy_pdf import create_minimal_pdf
        create_minimal_pdf(path)
    return path


def test_is_valid_pdf_content():
    """Verify magic header validation."""
    assert is_valid_pdf_content(b"%PDF-1.4 header") is True
    assert is_valid_pdf_content(b"NOT A PDF") is False
    assert is_valid_pdf_content(b"") is False


def test_load_sample_banking_policy_pdf(sample_pdf_path: Path):
    """Test loading a multi-page banking policy PDF."""
    documents = load_pdf(sample_pdf_path)

    assert len(documents) == 3

    # Check page 1 - Personal Loans
    doc1 = documents[0]
    assert isinstance(doc1, PDFDocument)
    assert doc1.page_number == 1
    assert doc1.total_pages == 3
    assert doc1.source_file == sample_pdf_path.name
    assert "Maximum Personal Loan Amount" in doc1.text
    assert "$100,000" in doc1.text
    assert doc1.metadata["char_count"] > 0

    # Check page 2 - Mortgages
    doc2 = documents[1]
    assert doc2.page_number == 2
    assert "MORTGAGES & HOME LOANS" in doc2.text
    assert "$1,500,000" in doc2.text

    # Check page 3 - Cards
    doc3 = documents[2]
    assert doc3.page_number == 3
    assert "CREDIT CARDS & DAILY LIMITS" in doc3.text
    assert "$1,000" in doc3.text


def test_load_pdf_from_bytes(sample_pdf_path: Path):
    """Test loading PDF directly from byte streams (upload simulation)."""
    raw_bytes = sample_pdf_path.read_bytes()
    docs = load_pdf_from_bytes(raw_bytes, filename="uploaded_policy.pdf")

    assert len(docs) == 3
    assert docs[0].source_file == "uploaded_policy.pdf"
    assert "Maximum Personal Loan Amount" in docs[0].text


def test_load_pdf_from_bytes_invalid_extension():
    """Verify error when filename is not .pdf."""
    with pytest.raises(InvalidPDFError, match="does not have a .pdf extension"):
        load_pdf_from_bytes(b"%PDF-1.4 dummy", filename="document.docx")


def test_load_pdf_from_bytes_corrupted_header():
    """Verify error when byte stream lacks %PDF header."""
    with pytest.raises(InvalidPDFError, match="valid PDF header"):
        load_pdf_from_bytes(b"Plain text content", filename="fake.pdf")


def test_load_pdf_file_not_found():
    """Verify FileNotFoundError on non-existent path."""
    with pytest.raises(FileNotFoundError):
        load_pdf("data/pdf/non_existent_file.pdf")


def test_load_pdf_invalid_extension():
    """Verify InvalidPDFError when loading a non-pdf file path."""
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tmp:
        tmp.write(b"Hello world")
        tmp_path = Path(tmp.name)

    try:
        with pytest.raises(InvalidPDFError, match="Expected a PDF file with .pdf extension"):
            load_pdf(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)


def test_load_pdf_directory_strict_pdf_only(sample_pdf_path: Path):
    """Verify directory loader processes ONLY .pdf files and safely ignores other files."""
    with tempfile.TemporaryDirectory() as temp_dir:
        dir_path = Path(temp_dir)

        # Copy valid PDF into temp dir
        valid_pdf = dir_path / "policy_doc.pdf"
        valid_pdf.write_bytes(sample_pdf_path.read_bytes())

        # Create non-PDF files that should be ignored
        (dir_path / "notes.txt").write_text("Should be ignored")
        (dir_path / "data.csv").write_text("col1,col2\nval1,val2")
        (dir_path / "policy.docx").write_text("Fake docx")
        (dir_path / ".hidden_file").write_text("hidden")

        # Execute directory loader
        loaded_docs = load_pdf_directory(dir_path)

        # Ensure only the PDF was loaded
        assert len(loaded_docs) == 3
        for doc in loaded_docs:
            assert doc.source_file == "policy_doc.pdf"
