"""Rate-limited, resumable Gemini embeddings helper for Chroma vector stores.

Protects against Gemini's 30,000 TPM free-tier cap by:
  1. Assigning stable deterministic IDs to every chunk so re-runs skip
     chunks that are already embedded in Chroma.
  2. Batching requests under ``EMBED_TOKENS_PER_MINUTE`` (default 24,000)
     using a rolling 60-second token budget window.
  3. Parsing Google's exact retry delay on HTTP 429 / ``RESOURCE_EXHAUSTED``
     responses and automatically retrying the failed batch.
"""

from collections import deque
import hashlib
import logging
import os
import re
import time
from typing import Iterable, List, Optional, Sequence, Tuple

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from shared.llm import get_secret_or_env

load_dotenv()

EMBED_MODEL = "models/gemini-embedding-001"
DEFAULT_EMBED_TPM = int(os.getenv("EMBED_TOKENS_PER_MINUTE", "24000"))

_RETRY_PATTERNS = (
    # e.g. "Please retry in 34.512s" or "retry in 12s"
    re.compile(r"retry\s+in\s+(\d+(?:\.\d+)?)\s*s", re.IGNORECASE),
    # e.g. "'retryDelay': '42s'" or "retryDelay: 42.5s"
    re.compile(r"retryDelay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s?", re.IGNORECASE),
    # e.g. "retry_delay { seconds: 42 }"
    re.compile(r"retry_delay\s*\{[^}]*seconds\s*:\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
    # e.g. "Retry-After: 30"
    re.compile(r"retry[- ]after['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)", re.IGNORECASE),
)


def get_embedding_model() -> GoogleGenerativeAIEmbeddings:
    """Return Google Gemini embeddings (used for vector store indexing)."""
    api_key = get_secret_or_env("GEMINI_API_KEY", "GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Missing Gemini API key. Set GEMINI_API_KEY in your "
            ".env file or host environment variables."
        )
    return GoogleGenerativeAIEmbeddings(model=EMBED_MODEL, google_api_key=api_key)


def stable_chunk_id(namespace: str, index: int, content: str) -> str:
    """Generate a deterministic chunk ID so re-runs resume without re-embedding."""
    digest = hashlib.sha256(f"{namespace}|{index}|{content}".encode("utf-8")).hexdigest()[:20]
    return f"{namespace}_{index:05d}_{digest}"


def estimate_tokens(text: str) -> int:
    """Conservative token estimate (~3 chars/token) to stay safely under TPM caps."""
    return max(1, (len(text) + 2) // 3)


def parse_google_retry_delay(error_msg: str, default_wait: float = 20.0) -> float:
    """Extract Google's recommended retry delay (seconds) from a 429 error string."""
    for pattern in _RETRY_PATTERNS:
        match = pattern.search(error_msg)
        if match:
            try:
                seconds = float(match.group(1))
                # Add a small cushion so the quota window has definitely rolled over.
                return min(max(seconds + 1.5, 1.0), 120.0)
            except ValueError:
                pass
    return default_wait


def _is_rate_limit_error(exc: Exception) -> bool:
    msg = str(exc)
    return any(
        kw in msg
        for kw in ("429", "RESOURCE_EXHAUSTED", "quota", "rate limit", "RateLimit")
    )


def _get_existing_ids(vector_store, candidate_ids: Sequence[str]) -> set:
    """Return the subset of candidate_ids already stored in the Chroma collection."""
    if not candidate_ids:
        return set()
    try:
        existing = set()
        # Query in chunks of 500 to keep SQLite parameter counts well within limits.
        for start in range(0, len(candidate_ids), 500):
            batch_ids = list(candidate_ids[start : start + 500])
            res = vector_store._collection.get(ids=batch_ids, include=[])
            if res and res.get("ids"):
                existing.update(res["ids"])
        return existing
    except Exception:
        return set()


def _plan_batches(
    docs_with_ids: List[Tuple[Document, str]],
    max_batch_tokens: int,
    max_batch_docs: int = 40,
) -> List[Tuple[List[Document], List[str], int]]:
    """Group (Document, id) pairs into token-bounded batches."""
    batches: List[Tuple[List[Document], List[str], int]] = []
    cur_docs: List[Document] = []
    cur_ids: List[str] = []
    cur_tokens = 0

    for doc, doc_id in docs_with_ids:
        tok = estimate_tokens(doc.page_content)
        if cur_docs and (cur_tokens + tok > max_batch_tokens or len(cur_docs) >= max_batch_docs):
            batches.append((cur_docs, cur_ids, cur_tokens))
            cur_docs, cur_ids, cur_tokens = [], [], 0
        cur_docs.append(doc)
        cur_ids.append(doc_id)
        cur_tokens += tok

    if cur_docs:
        batches.append((cur_docs, cur_ids, cur_tokens))
    return batches


def add_documents_batched(
    vector_store,
    documents: Iterable[Document],
    ids: Optional[Sequence[str]] = None,
    namespace: str = "doc",
    tokens_per_minute: Optional[int] = None,
    max_retries: int = 5,
) -> int:
    """Embed and insert documents into Chroma in TPM-safe, resumable batches.

    - Drops empty/whitespace-only chunks.
    - Assigns deterministic IDs when ``ids`` is not supplied.
    - Skips any chunk whose ID already exists in the collection.
    - Paces batches under ``EMBED_TOKENS_PER_MINUTE`` (default 24,000 TPM).
    - Auto-retries on 429 RESOURCE_EXHAUSTED using Google's retry delay.
    Returns the count of newly embedded documents.
    """
    tpm_budget = tokens_per_minute or int(
        os.getenv("EMBED_TOKENS_PER_MINUTE", str(DEFAULT_EMBED_TPM))
    )
    tpm_budget = max(2000, tpm_budget)
    # Keep each individual batch at most half the per-minute budget for smooth pacing.
    max_batch_tokens = max(1000, min(tpm_budget // 2, 12000))

    raw_docs = list(documents)
    if not raw_docs:
        return 0

    if ids is None:
        ids = [
            stable_chunk_id(namespace, idx, doc.page_content)
            for idx, doc in enumerate(raw_docs)
        ]

    # Filter out empty/whitespace chunks while keeping IDs aligned and deduplicated.
    filtered: List[Tuple[Document, str]] = []
    seen_ids = set()
    for doc, doc_id in zip(raw_docs, ids):
        if not doc.page_content or not doc.page_content.strip():
            continue
        if doc_id in seen_ids:
            continue
        seen_ids.add(doc_id)
        filtered.append((doc, doc_id))

    if not filtered:
        return 0

    # Resume support: skip chunks that are already present in Chroma.
    existing_ids = _get_existing_ids(vector_store, [doc_id for _, doc_id in filtered])
    pending = [(doc, doc_id) for doc, doc_id in filtered if doc_id not in existing_ids]
    if not pending:
        logging.info("All %d chunk(s) already embedded — skipping.", len(filtered))
        return 0

    batches = _plan_batches(pending, max_batch_tokens=max_batch_tokens)
    window: deque = deque()  # (timestamp, token_count) within the last 60 seconds
    window_tokens = 0
    embedded_count = 0

    for batch_idx, (batch_docs, batch_ids, batch_tokens) in enumerate(batches, 1):
        # Pace against rolling 60-second TPM window.
        while True:
            now = time.monotonic()
            while window and now - window[0][0] >= 60.0:
                _, expired_tok = window.popleft()
                window_tokens -= expired_tok
            if not window or window_tokens + batch_tokens <= tpm_budget:
                break
            sleep_for = max(0.5, 60.5 - (now - window[0][0]))
            logging.info(
                "Embedding TPM budget reached (%d/%d). Sleeping %.1fs before batch %d/%d...",
                window_tokens,
                tpm_budget,
                sleep_for,
                batch_idx,
                len(batches),
            )
            time.sleep(sleep_for)

        # Insert batch with automatic retry on 429 RESOURCE_EXHAUSTED.
        for attempt in range(max_retries):
            try:
                vector_store.add_documents(documents=batch_docs, ids=batch_ids)
                window.append((time.monotonic(), batch_tokens))
                window_tokens += batch_tokens
                embedded_count += len(batch_docs)
                break
            except Exception as exc:
                if _is_rate_limit_error(exc) and attempt < max_retries - 1:
                    delay = parse_google_retry_delay(str(exc), default_wait=20.0 * (attempt + 1))
                    logging.warning(
                        "Gemini embedding 429 on batch %d/%d (attempt %d/%d). Retrying in %.1fs...",
                        batch_idx,
                        len(batches),
                        attempt + 1,
                        max_retries,
                        delay,
                    )
                    time.sleep(delay)
                    continue
                raise

    return embedded_count
