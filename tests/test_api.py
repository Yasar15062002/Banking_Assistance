import io
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_serve_ui_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Enterprise Banking Policy Q&A" in response.text


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["pdf_count"] >= 1
    assert data["indexed_chunks"] >= 1


def test_system_stats(client):
    response = client.get("/api/stats")
    assert response.status_code == 200
    data = response.json()
    assert data["total_documents"] >= 1
    assert data["total_chunks"] >= 1
    assert data["vector_dimension"] == 384


def test_list_documents(client):
    response = client.get("/api/documents")
    assert response.status_code == 200
    docs = response.json()
    assert isinstance(docs, list)
    assert any(d["filename"] == "retail_banking_policy.pdf" for d in docs)


def test_ask_personal_loan_question(client):
    payload = {
        "question": "What is the maximum personal loan amount?",
        "top_k": 2,
    }
    response = client.post("/api/qa/ask", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["question"] == payload["question"]
    assert "100,000" in data["answer"]
    assert len(data["sources"]) > 0
    top_source = data["sources"][0]
    assert top_source["source_file"] == "retail_banking_policy.pdf"
    assert top_source["page_number"] == 1
    assert top_source["similarity_score"] > 0


def test_ask_mortgage_question(client):
    payload = {
        "question": "What is the maximum home loan ceiling?",
        "top_k": 2,
    }
    response = client.post("/api/qa/ask", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "1,500,000" in data["answer"] or "80%" in data["answer"]


def test_upload_non_pdf_file_rejected(client):
    file_payload = ("notes.docx", b"Invalid content", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    response = client.post(
        "/api/documents/upload",
        files={"file": file_payload},
    )
    assert response.status_code == 400
    assert "Only .pdf files are accepted" in response.json()["detail"]


def test_upload_valid_pdf_and_reindex(client):
    sample_pdf = Path("data/pdf/retail_banking_policy.pdf")
    content = sample_pdf.read_bytes()

    file_payload = ("integration_test_doc.pdf", content, "application/pdf")
    response = client.post(
        "/api/documents/upload",
        files={"file": file_payload},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["filename"] == "integration_test_doc.pdf"
    assert data["extracted_pages"] == 3

    # Clean up test file
    del_res = client.delete("/api/documents/integration_test_doc.pdf")
    assert del_res.status_code == 200


def test_trigger_reindex(client):
    response = client.post("/api/documents/reindex")
    assert response.status_code == 200
    data = response.json()
    assert data["total_chunks"] >= 1
