# Enterprise Document Q&A POC

A Retrieval-Augmented Generation (RAG) proof of concept designed for enterprise banking environments. This system allows employees to query internal banking policy documents and receive accurate, context-grounded answers.

---

## 📌 Business Overview

### Objective
Enable employees to query internal policy documents using natural language (e.g., *"What is the maximum personal loan amount?"*) and receive accurate, concise answers retrieved directly from authoritative policy documentation.

### Expected Flow
$$\text{User Question} \longrightarrow \text{Retrieve Relevant PDF Chunks (FAISS)} \longrightarrow \text{Generate Answer (Ollama / Llama 3.2)} \longrightarrow \text{Return Response}$$

---

## 🛠️ Tech Stack

- **Language:** Python 3.10+
- **API Framework:** FastAPI (with Swagger/OpenAPI docs & multipart PDF upload support)
- **Document Parser:** PyPDF (Strict PDF-only ingestion; ignores non-PDF formats)
- **Embeddings:** Sentence Transformers (`all-MiniLM-L6-v2` or enterprise-selected model)
- **Vector Database:** FAISS (Facebook AI Similarity Search)
- **LLM / Generation:** Mock Claude service (initial phase) $\rightarrow$ Ollama (Llama 3.2)
- **Testing:** Pytest & HTTPX
- **Version Control:** Git & GitHub

---

## 📁 Project Structure

```text
enterprise-document-qa/
├── app/
│   ├── __init__.py
│   ├── rag/              # PDF document extraction, chunking, embeddings, and FAISS retriever
│   │   └── __init__.py
│   └── services/         # LLM service integrations (Mock Claude / Ollama Llama 3.2)
│       └── __init__.py
├── data/
│   └── pdf/              # Dedicated directory for banking policy PDFs (PDFs only)
│       └── .gitkeep
├── tests/                # Automated unit and integration tests
│   └── __init__.py
├── .gitignore            # Git exclusion rules
├── README.md             # Project documentation and setup guide
└── requirements.txt      # Project dependencies
```

---

## 🚀 Getting Started

### 1. Clone the repository & set up environment
```bash
# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Run the application (Available in subsequent tasks)
```bash
uvicorn app.main:app --reload --port 8000
```
Swagger UI will be available at: `http://localhost:8000/docs`

---
