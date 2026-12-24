"""Shared LLM clients with fail-fast timeouts and Groq <-> Gemini fallback.

All SDK clients set ``max_retries=0`` and ``timeout=60`` (configurable via
``LLM_TIMEOUT``) so HTTP 429 rate-limit errors fail fast to the fallback
provider instead of hanging inside silent SDK retry loops.
"""

import os
from typing import Optional

from dotenv import find_dotenv, load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

load_dotenv(find_dotenv(usecwd=True), override=True)

GROQ_MODEL = "openai/gpt-oss-120b"
GEMINI_MODEL = "gemini-3.1-flash-lite"
DEFAULT_LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "60"))

_PLACEHOLDERS = {
    "your-groq-api-key-here",
    "your-google-gemini-api-key-here",
}


def get_secret_or_env(*names: str) -> Optional[str]:
    """Read the first valid non-empty key from .env / environment variables."""
    # Re-read .env with override=True so edits saved to .env take effect immediately
    dotenv_path = find_dotenv(usecwd=True)
    if dotenv_path:
        load_dotenv(dotenv_path, override=True)

    for name in names:
        val = os.environ.get(name, "").strip().strip('"').strip("'").strip()
        if not val or val.lower() in _PLACEHOLDERS:
            if val.lower() in _PLACEHOLDERS:
                os.environ.pop(name, None)
            continue
        return val
    return None


def get_groq_llm(
    temperature: float = 0.2,
    max_tokens: Optional[int] = None,
    rate_limiter=None,
    timeout: Optional[int] = None,
    model: str = GROQ_MODEL,
) -> ChatGroq:
    """Return a fail-fast Groq chat client (max_retries=0, timeout=60)."""
    kwargs = {
        "model": model,
        "temperature": temperature,
        "max_retries": 0,
        "timeout": timeout if timeout is not None else DEFAULT_LLM_TIMEOUT,
    }
    api_key = get_secret_or_env("GROQ_API_KEY")
    if api_key:
        kwargs["groq_api_key"] = api_key
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    if rate_limiter is not None:
        kwargs["rate_limiter"] = rate_limiter
    return ChatGroq(**kwargs)


def get_gemini_llm(
    temperature: float = 0.2,
    max_output_tokens: Optional[int] = None,
    rate_limiter=None,
    timeout: Optional[int] = None,
    model: str = GEMINI_MODEL,
) -> ChatGoogleGenerativeAI:
    """Return a fail-fast Gemini chat client (max_retries=0, timeout=60)."""
    kwargs = {
        "model": model,
        "temperature": temperature,
        "max_retries": 0,
        "timeout": timeout if timeout is not None else DEFAULT_LLM_TIMEOUT,
    }
    api_key = get_secret_or_env("GEMINI_API_KEY", "GOOGLE_API_KEY")
    if api_key:
        kwargs["google_api_key"] = api_key
    if max_output_tokens is not None:
        kwargs["max_output_tokens"] = max_output_tokens
    if rate_limiter is not None:
        kwargs["rate_limiter"] = rate_limiter
    return ChatGoogleGenerativeAI(**kwargs)


def get_resilient_llm(
    primary: str = "gemini",
    temperature: float = 0.2,
    max_tokens: Optional[int] = None,
    timeout: Optional[int] = None,
):
    """Return an LLM runnable with automatic Groq <-> Gemini fallback.

    Because both clients use ``max_retries=0`` and ``timeout=60``, any 429 or
    transient outage immediately fails over to the backup provider.
    """
    gemini = get_gemini_llm(
        temperature=temperature,
        max_output_tokens=max_tokens,
        timeout=timeout,
    )
    groq = get_groq_llm(
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
    )
    if primary.lower() == "groq":
        return groq.with_fallbacks([gemini])
    return gemini.with_fallbacks([groq])


def extract_response_text(content) -> str:
    """Normalize an LLM response's .content into a plain string.

    Newer Gemini models (via langchain-google-genai) can return content as
    either a plain string or a list of content blocks, e.g.
    [{'type': 'text', 'text': '...', 'extras': {'signature': '...'}}].
    This pulls out just the human-readable text in either case.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                # Only surface actual text blocks; skip tool calls, signatures, etc.
                if block.get("type") in (None, "text") and "text" in block:
                    parts.append(block["text"])
        return "\n".join(p for p in parts if p).strip()
    return str(content)
