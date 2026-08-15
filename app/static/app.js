/**
 * AURA Enterprise Banking Policy Q&A Frontend Logic
 */

document.addEventListener("DOMContentLoaded", () => {
  // Elements
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("pdf-file-input");
  const docList = document.getElementById("document-list");
  const docCountBadge = document.getElementById("doc-count-badge");
  const docAlert = document.getElementById("doc-alert");
  const queryForm = document.getElementById("query-form");
  const queryInput = document.getElementById("query-input");
  const chatThread = document.getElementById("chat-thread");
  const modelSelector = document.getElementById("model-selector");
  const topKSelect = document.getElementById("top-k-select");
  const inspectorContent = document.getElementById("inspector-content");
  const clearInspectorBtn = document.getElementById("clear-inspector-btn");
  const statChunks = document.getElementById("stat-chunks");
  const progressBar = document.getElementById("progress-bar-fill");
  const uploadProgress = document.getElementById("upload-progress");

  // State
  let currentDocuments = [];

  // --- Initial Load ---
  fetchDocuments();
  fetchSystemStats();

  // --- Quick Prompt Chips ---
  document.querySelectorAll(".prompt-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      const q = btn.getAttribute("data-query");
      if (q) {
        queryInput.value = q;
        submitQuery(q);
      }
    });
  });

  // --- Model Selector Sync ---
  modelSelector.addEventListener("change", (e) => {
    showAlert(`LLM engine switched to: ${e.target.value === "mock" ? "Mock Claude" : "Ollama Llama 3.2"}`, "success");
  });

  // --- Clear Inspector ---
  clearInspectorBtn.addEventListener("click", () => {
    resetInspector();
  });

  // --- Document Ingestion & Upload ---
  dropzone.addEventListener("click", () => fileInput.click());

  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });

  dropzone.addEventListener("dragleave", () => {
    dropzone.classList.remove("dragover");
  });

  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      handleFileUpload(e.dataTransfer.files[0]);
    }
  });

  fileInput.addEventListener("change", (e) => {
    if (e.target.files && e.target.files.length > 0) {
      handleFileUpload(e.target.files[0]);
    }
  });

  async function handleFileUpload(file) {
    if (!file) return;

    // Strict client-side PDF verification
    if (!file.name.toLowerCase().endsWith(".pdf") && file.type !== "application/pdf") {
      showAlert(`Rejected "${file.name}". Strictly .pdf files are accepted.`, "error");
      fileInput.value = "";
      return;
    }

    const formData = new FormData();
    formData.append("file", file);

    uploadProgress.style.display = "block";
    progressBar.style.width = "40%";

    try {
      progressBar.style.width = "70%";
      const res = await fetch("/api/documents/upload", {
        method: "POST",
        body: formData,
      });

      progressBar.style.width = "100%";

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Failed to upload document");
      }

      const data = await res.json();
      showAlert(`Uploaded "${data.filename}" (${data.extracted_pages} pages extracted)`, "success");
      
      // Refresh documents and stats
      await fetchDocuments();
      await fetchSystemStats();
    } catch (err) {
      showAlert(err.message, "error");
    } finally {
      setTimeout(() => {
        uploadProgress.style.display = "none";
        progressBar.style.width = "0%";
        fileInput.value = "";
      }, 600);
    }
  }

  async function fetchDocuments() {
    try {
      const res = await fetch("/api/documents");
      if (!res.ok) throw new Error("Failed to load documents");
      currentDocuments = await res.json();
      renderDocumentList(currentDocuments);
    } catch (err) {
      docList.innerHTML = `<div class="loading-state" style="color: #fb7185;">Error loading documents: ${err.message}</div>`;
    }
  }

  function renderDocumentList(docs) {
    docCountBadge.textContent = `${docs.length} PDF${docs.length === 1 ? "" : "s"}`;

    if (docs.length === 0) {
      docList.innerHTML = `
        <div class="loading-state">
          No PDFs found. Drop a banking policy PDF above to index.
        </div>
      `;
      return;
    }

    docList.innerHTML = docs
      .map(
        (doc) => `
      <div class="document-card">
        <div class="doc-info">
          <div class="doc-icon">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
              <polyline points="14 2 14 8 20 8"/>
              <line x1="16" y1="13" x2="8" y2="13"/>
              <line x1="16" y1="17" x2="8" y2="17"/>
            </svg>
          </div>
          <div class="doc-meta">
            <div class="doc-name" title="${escapeHtml(doc.filename)}">${escapeHtml(doc.filename)}</div>
            <div class="doc-sub">${doc.total_pages} Pages • ${(doc.file_size_bytes / 1024).toFixed(1)} KB</div>
          </div>
        </div>
        <button class="doc-delete-btn" title="Delete document" onclick="deleteDocument('${escapeHtml(doc.filename)}')">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <polyline points="3 6 5 6 21 6"/>
            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
          </svg>
        </button>
      </div>
    `
      )
      .join("");
  }

  window.deleteDocument = async function (filename) {
    if (!confirm(`Remove "${filename}" and rebuild the vector index?`)) return;

    try {
      const res = await fetch(`/api/documents/${encodeURIComponent(filename)}`, {
        method: "DELETE",
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Delete failed");
      }
      showAlert(`Removed "${filename}"`, "success");
      await fetchDocuments();
      await fetchSystemStats();
    } catch (err) {
      showAlert(err.message, "error");
    }
  };

  async function fetchSystemStats() {
    try {
      const res = await fetch("/api/stats");
      if (res.ok) {
        const stats = await res.json();
        statChunks.textContent = `${stats.total_chunks} Chunks`;
      }
    } catch (_) {}
  }

  // --- Q&A Query Submission ---
  queryForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const query = queryInput.value.trim();
    if (query) {
      submitQuery(query);
    }
  });

  async function submitQuery(query) {
    appendUserMessage(query);
    queryInput.value = "";

    const botMsgId = appendLoadingMessage();
    const topK = parseInt(topKSelect.value, 10) || 3;
    const provider = modelSelector.value;

    try {
      const res = await fetch("/api/qa/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: query,
          top_k: topK,
          llm_provider: provider,
        }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Failed to retrieve answer");
      }

      const data = await res.json();
      updateBotMessage(botMsgId, data);
    } catch (err) {
      updateBotMessageError(botMsgId, err.message);
    }
  }

  function appendUserMessage(text) {
    const card = document.createElement("div");
    card.className = "message-card user-msg";
    card.innerHTML = `
      <div class="msg-avatar user-avatar">👤</div>
      <div class="msg-body">
        <div class="msg-header">
          <strong>Employee</strong>
          <span class="msg-time">${getCurrentTime()}</span>
        </div>
        <p>${escapeHtml(text)}</p>
      </div>
    `;
    chatThread.appendChild(card);
    scrollToBottom();
  }

  function appendLoadingMessage() {
    const id = "msg-" + Date.now();
    const card = document.createElement("div");
    card.id = id;
    card.className = "message-card bot-msg";
    card.innerHTML = `
      <div class="msg-avatar bot-avatar">🤖</div>
      <div class="msg-body">
        <div class="msg-header">
          <strong>AURA Banking AI</strong>
          <span class="msg-time">${getCurrentTime()}</span>
        </div>
        <p class="loading-state" style="margin: 0; padding: 4px 0;">
          🔍 Searching FAISS semantic vector index & synthesizing policy context...
        </p>
      </div>
    `;
    chatThread.appendChild(card);
    scrollToBottom();
    return id;
  }

  function updateBotMessage(msgId, data) {
    const card = document.getElementById(msgId);
    if (!card) return;

    const sources = data.sources || [];
    const sourceChips = sources
      .map(
        (src, idx) => `
      <button 
        class="citation-chip" 
        onclick='inspectCitation(${JSON.stringify(src).replace(/'/g, "&apos;")})'
      >
        📄 ${escapeHtml(src.source_file)} (Page ${src.page_number})
      </button>
    `
      )
      .join("");

    card.querySelector(".msg-body").innerHTML = `
      <div class="msg-header">
        <strong>AURA Banking AI <span class="badge-tag" style="font-size:0.6rem;">${escapeHtml(data.llm_provider || "AI")}</span></strong>
        <span class="msg-time">${getCurrentTime()}</span>
      </div>
      <p>${formatMarkdown(data.answer)}</p>
      ${
        sources.length > 0
          ? `
        <div class="citations-container">
          <div class="citation-header">Grounded Sources & Citations</div>
          <div class="citation-chips">
            ${sourceChips}
          </div>
        </div>
      `
          : ""
      }
    `;

    // Auto-inspect the top source if available
    if (sources.length > 0) {
      inspectCitation(sources[0]);
    }

    scrollToBottom();
  }

  function updateBotMessageError(msgId, errorText) {
    const card = document.getElementById(msgId);
    if (!card) return;

    card.querySelector(".msg-body").innerHTML = `
      <div class="msg-header">
        <strong style="color: #fb7185;">Query Notice</strong>
        <span class="msg-time">${getCurrentTime()}</span>
      </div>
      <p style="color: #fb7185;">${escapeHtml(errorText)}</p>
    `;
    scrollToBottom();
  }

  // --- Inspector Logic ---
  window.inspectCitation = function (src) {
    inspectorContent.innerHTML = `
      <div class="active-citation-view">
        <div class="citation-card-meta">
          <div class="meta-item">
            <span class="meta-k">Source Document</span>
            <span class="meta-v">${escapeHtml(src.source_file)}</span>
          </div>
          <div class="meta-item">
            <span class="meta-k">Document Page</span>
            <span class="meta-v">Page ${src.page_number}</span>
          </div>
          <div class="meta-item">
            <span class="meta-k">Verification Status</span>
            <span class="meta-v" style="color: #34d399;">✓ Grounded Context</span>
          </div>
        </div>

        <div class="passage-box">
          <div class="passage-box-title">Extracted Policy Passage</div>
          <div class="passage-text">${escapeHtml(src.snippet || src.text || "")}</div>
        </div>
      </div>
    `;
  };

  function resetInspector() {
    inspectorContent.innerHTML = `
      <div class="empty-inspector">
        <div class="empty-icon">🔍</div>
        <h3>No Active Citation Selected</h3>
        <p>Ask a question or click on any source card in the chat to inspect the extracted passage, similarity score, and page metadata.</p>
      </div>
    `;
  }

  // --- Utilities ---
  function showAlert(msg, type = "success") {
    docAlert.className = `toast-alert ${type}`;
    docAlert.textContent = msg;
    docAlert.style.display = "block";
    setTimeout(() => {
      docAlert.style.display = "none";
    }, 4500);
  }

  function getCurrentTime() {
    const d = new Date();
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function scrollToBottom() {
    chatThread.scrollTop = chatThread.scrollHeight;
  }

  function escapeHtml(str) {
    if (!str) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function formatMarkdown(text) {
    if (!text) return "";
    let html = escapeHtml(text);
    // Bold **text**
    html = html.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
    // Bullet points
    html = html.replace(/^- (.*$)/gim, "• $1");
    // Newlines to linebreaks
    html = html.replace(/\n/g, "<br>");
    return html;
  }
});
