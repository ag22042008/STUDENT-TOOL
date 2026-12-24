"""CourseMate-AI Chroma vector store & document/URL ingestion."""

from collections import defaultdict
from functools import lru_cache
import hashlib
import os
import shutil
import tempfile
from typing import Optional

import chromadb
from langchain_chroma import Chroma
from langchain_community.document_loaders import PyPDFLoader, WebBaseLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from shared.embeddings import add_documents_batched, get_embedding_model, stable_chunk_id

PERSIST_DIR = "chroma_db"
COLLECTION_NAME = "rag_collection"


@lru_cache(maxsize=1)
def cm_get_embedding_model():
    """Return Google Gemini embeddings (used for vector store indexing)."""
    return get_embedding_model()


def cm_clear_chroma_system_cache():
    try:
        chromadb.api.client.SharedSystemClient.clear_system_cache()
    except Exception:
        pass


def cm_load_existing_vectorstore():
    if os.path.isdir(PERSIST_DIR) and os.listdir(PERSIST_DIR):
        cm_clear_chroma_system_cache()
        try:
            return Chroma(
                persist_directory=PERSIST_DIR,
                embedding_function=cm_get_embedding_model(),
                collection_name=COLLECTION_NAME,
            )
        except Exception:
            return None
    return None


def cm_get_or_create_vectorstore():
    """Load existing Chroma collection or create a fresh persisted one."""
    cm_clear_chroma_system_cache()
    return Chroma(
        persist_directory=PERSIST_DIR,
        embedding_function=cm_get_embedding_model(),
        collection_name=COLLECTION_NAME,
    )


def cm_add_chunks_to_store(chunks, vectorstore: Optional[Chroma] = None, namespace: str = "cm"):
    """Embed and add chunks to the vector store in TPM-safe, resumable batches.

    Raises a clear, actionable error instead of letting the raw
    GoogleGenerativeAIError/other SDK exception bubble up unformatted.
    """
    if not chunks:
        return vectorstore

    # Drop chunks with empty/whitespace-only content - some embedding
    # APIs reject the entire batch if any text is empty.
    chunks = [c for c in chunks if c.page_content and c.page_content.strip()]
    if not chunks:
        return vectorstore

    cm_clear_chroma_system_cache()
    try:
        if vectorstore is None:
            vectorstore = cm_get_or_create_vectorstore()

        ids = [
            stable_chunk_id(
                hashlib.md5(f"{namespace}:{c.metadata.get('source', '')}".encode("utf-8")).hexdigest()[:12],
                i,
                c.page_content,
            )
            for i, c in enumerate(chunks)
        ]
        add_documents_batched(
            vectorstore,
            chunks,
            ids=ids,
            namespace=namespace,
        )
        return vectorstore
    except Exception as e:
        msg = str(e)
        if any(
            kw in msg for kw in ("API key", "API_KEY", "PERMISSION_DENIED", "403", "UNAUTHENTICATED")
        ):
            raise RuntimeError(
                "Embedding request rejected — this is almost always an invalid or "
                "missing API key. Check GEMINI_API_KEY in your .env file or host environment. "
                f"Raw error: {msg}"
            ) from e
        if any(kw in msg for kw in ("404", "not found", "NOT_FOUND")):
            raise RuntimeError(
                "Embedding model not found — it may have been deprecated or "
                f"unavailable for your API key/project. Raw error: {msg}"
            ) from e
        if any(kw in msg for kw in ("429", "RESOURCE_EXHAUSTED", "quota", "rate limit")):
            raise RuntimeError(
                f"Rate limit / quota exceeded while embedding documents. Try again shortly, "
                f"or reduce the number/size of documents indexed at once. Raw error: {msg}"
            ) from e
        raise RuntimeError(f"Embedding failed ({type(e).__name__}): {msg}") from e


def cm_process_documents(pdf_files, urls, chunk_size: int, chunk_overlap: int, vectorstore: Optional[Chroma] = None):
    """Ingest PDF files (list of (filename, file_path) tuples) and URLs into Chroma."""
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    added, skipped = [], []

    for filename, tmp_path in pdf_files or []:
        try:
            loader = PyPDFLoader(tmp_path)
            docs = loader.load()
        except Exception as e:
            skipped.append({"name": filename, "reason": f"Read failed: {e}"})
            continue
        if not docs or sum(len(d.page_content.strip()) for d in docs) == 0:
            skipped.append({"name": filename, "reason": "No text (needs OCR)"})
            continue
        chunks = splitter.split_documents(docs)
        for c in chunks:
            c.metadata["source"] = filename
            c.metadata["doc_type"] = "pdf"
        if chunks:
            try:
                vectorstore = cm_add_chunks_to_store(
                    chunks, vectorstore=vectorstore, namespace=f"pdf_{filename}"
                )
                added.append({"name": filename, "type": "pdf", "chunks": len(chunks)})
            except Exception as e:
                skipped.append({"name": filename, "reason": str(e)})
        else:
            skipped.append({"name": filename, "reason": "No chunks generated"})

    if urls:
        try:
            loader = WebBaseLoader(urls)
            web_docs = loader.load()
        except Exception as e:
            skipped.append({"name": ", ".join(urls), "reason": f"URL load error: {e}"})
            web_docs = []
        if web_docs:
            chunks = splitter.split_documents(web_docs)
            for c in chunks:
                c.metadata["doc_type"] = "url"
            if chunks:
                try:
                    vectorstore = cm_add_chunks_to_store(
                        chunks, vectorstore=vectorstore, namespace="url"
                    )
                    counts = defaultdict(int)
                    for c in chunks:
                        counts[c.metadata.get("source", "unknown")] += 1
                    for src, count in counts.items():
                        added.append({"name": src, "type": "url", "chunks": count})
                except Exception as e:
                    skipped.append({"name": ", ".join(urls), "reason": str(e)})
            else:
                skipped.append({"name": ", ".join(urls), "reason": "No text generated"})
    return added, skipped, vectorstore


def cm_clear_database(vectorstore: Optional[Chroma] = None):
    if vectorstore is not None:
        try:
            vectorstore.delete_collection()
        except Exception:
            pass
    cm_clear_chroma_system_cache()
    if os.path.isdir(PERSIST_DIR):
        shutil.rmtree(PERSIST_DIR, ignore_errors=True)
    cm_clear_chroma_system_cache()
