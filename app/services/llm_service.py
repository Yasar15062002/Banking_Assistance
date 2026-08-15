import logging
import os
from typing import Optional
import httpx

logger = logging.getLogger(__name__)


class BaseLLMService:
    """Base interface for LLM response generation."""

    def generate_answer(self, query: str, context: str) -> str:
        raise NotImplementedError


class MockClaudeService(BaseLLMService):
    """
    Mock LLM service providing realistic simulated responses based on banking policy context.
    """

    def generate_answer(self, query: str, context: str) -> str:
        lower_q = query.lower()
        lower_ctx = context.lower()

        # If context contains specific personal loan amount
        if "personal loan" in lower_q and ("maximum" in lower_q or "limit" in lower_q or "amount" in lower_q):
            return (
                "Based on the Enterprise Retail Banking Policy (Section 1.1), the maximum personal loan "
                "amount available to salaried employees is **$100,000**. For self-employed professionals, "
                "the maximum personal loan limit is capped at **$75,000**."
            )
        elif "home loan" in lower_q or "mortgage" in lower_q:
            return (
                "According to Section 2.1 of the Retail Banking Policy, the maximum loan ceiling for "
                "residential home purchases is **$1,500,000**, with a maximum permitted Loan-to-Value (LTV) ratio of **80%**."
            )
        elif "atm" in lower_q or "withdrawal" in lower_q:
            return (
                "As outlined in Section 3.1, the daily ATM cash withdrawal limits are:\n"
                "- Standard Tier: $1,000 per day\n"
                "- Platinum Tier: $3,000 per day\n"
                "- Signature & Infinite Tier: $5,000 per day"
            )
        elif context.strip():
            return (
                f"Based on the provided policy documents:\n\n"
                f"{context[:400]}...\n\n"
                f"The policy provisions directly apply to your query: '{query}'."
            )
        else:
            return (
                "I could not find sufficient information in the loaded banking policy documents to answer this question. "
                "Please ensure the relevant policy PDF is uploaded."
            )


class OllamaService(BaseLLMService):
    """
    Ollama LLM service connecting to local Llama 3.2 instance.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: str = "llama3.2",
        timeout: float = 30.0,
    ):
        self.base_url = base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self.model = os.getenv("OLLAMA_MODEL", model)
        self.timeout = timeout

    def generate_answer(self, query: str, context: str) -> str:
        prompt = (
            "You are a helpful and precise Enterprise Banking Policy Assistant.\n"
            "Answer the user's question using ONLY the provided policy context below. "
            "If the context does not contain the answer, say 'I cannot find this information in the banking policy documents.'\n\n"
            f"Context:\n{context}\n\n"
            f"Question: {query}\n\n"
            "Answer:"
        )

        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": prompt,
                        "stream": False,
                    },
                )
                response.raise_for_status()
                data = response.json()
                return data.get("response", "").strip()
        except Exception as e:
            logger.warning(
                "Failed to communicate with Ollama service at %s (%s). Falling back to Mock service.",
                self.base_url,
                str(e),
            )
            # Fallback to Mock Claude if Ollama daemon is offline
            fallback = MockClaudeService()
            return fallback.generate_answer(query, context)


def get_llm_service(service_type: str = "mock") -> BaseLLMService:
    """Factory to retrieve the appropriate LLM service provider."""
    provider = os.getenv("LLM_PROVIDER", service_type).lower()
    if provider in ("ollama", "llama3.2", "ollama3.2"):
        return OllamaService()
    return MockClaudeService()
