import math
import os
import httpx

class OllamaConfigError(ValueError):
    """Raised when Ollama environment configuration is invalid."""

def _get_config() -> tuple[str, str, float]:
    model = os.getenv("OLLAMA_MODEL", "llama3.2").strip()
    if not model:
        raise OllamaConfigError("OLLAMA_MODEL must not be empty")
    base_url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").strip().rstrip("/")
    if not base_url.startswith(("http://", "https://")):
        raise OllamaConfigError("OLLAMA_URL must start with http:// or https://")
    raw_timeout = os.getenv("OLLAMA_TIMEOUT", "120")
    try:
        timeout = float(raw_timeout)
    except ValueError as exc:
        raise OllamaConfigError("OLLAMA_TIMEOUT must be a positive number") from exc
    if not math.isfinite(timeout) or timeout <= 0:
        raise OllamaConfigError("OLLAMA_TIMEOUT must be a positive finite number")
    return model, base_url, timeout

async def ask_ollama(question: str) -> tuple[str, str]:
    model, base_url, timeout = _get_config()
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            f"{base_url}/api/generate",
            json={"model": model, "prompt": question, "stream": False},
        )
        response.raise_for_status()
        data = response.json()
    if not isinstance(data, dict):
        raise ValueError("Ollama returned a non-object JSON response")
    answer = data.get("response")
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("Ollama returned an empty or invalid answer")
    return answer.strip(), model
