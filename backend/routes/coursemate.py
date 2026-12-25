"""FastAPI routes for the CourseMate-AI (Document & Web Grounding) console."""

import base64
import json
import os
from typing import List, Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel

from backend.state import store

router = APIRouter(prefix="/api/coursemate", tags=["CourseMate"])

PERSIST_DIR = "chroma_db"
DEFAULT_MODEL_NAME = "openai/gpt-oss-120b"
VOICE_MODE_LABELS = {
    "auto": "Auto-detect",
    "indian_english": "Indian English",
    "hindi": "Hindi",
}

SUGGESTED_QUESTIONS = [
    "Summarize this document.",
    "What are the key takeaways?",
    "Explain the main topic simply.",
    "List the most important points.",
    "What questions does this raise?",
    "Are there any limitations or gaps?",
    "Give me a quick overview.",
    "Explain like I'm new to this.",
    "What should I remember most?",
]


class QueryRequest(BaseModel):
    query: str
    k: int = 10
    fetch_k: int = 100
    lambda_mult: float = 0.5
    temperature: float = 0.2
    voice_answers: bool = False
    voice_mode: str = "auto"


def _has_stored_vectors() -> bool:
    if store.get_cm_vectorstore() is not None:
        return True
    return os.path.isdir(PERSIST_DIR) and bool(os.listdir(PERSIST_DIR))


def _ensure_vectorstore():
    from coursemate.core.vector_store import cm_load_existing_vectorstore

    vs = store.get_cm_vectorstore()
    if vs is None:
        vs = cm_load_existing_vectorstore()
        if vs is not None:
            store.set_cm_vectorstore(vs)
    return vs


@router.get("/state")
def get_state(x_session_id: str = Header(default="default")):
    # Instant (<1ms) state check — avoids booting ChromaDB on page load
    session = store.get_session(x_session_id)
    return {
        "has_vectorstore": _has_stored_vectors(),
        "processed_files": session.coursemate.processed_files,
        "messages": session.coursemate.messages,
        "suggested_questions": SUGGESTED_QUESTIONS,
        "model_name": DEFAULT_MODEL_NAME,
        "persist_dir": PERSIST_DIR,
        "voice_mode_labels": VOICE_MODE_LABELS,
    }


@router.post("/index")
async def index_documents(
    files: Optional[List[UploadFile]] = File(default=None),
    urls_json: str = Form(default="[]"),
    chunk_size: int = Form(default=1000),
    chunk_overlap: int = Form(default=200),
    x_session_id: str = Header(default="default"),
):
    from coursemate.core.vector_store import cm_process_documents

    session = store.get_session(x_session_id)
    try:
        urls = [u.strip() for u in json.loads(urls_json) if isinstance(u, str) and u.strip()]
    except Exception:
        urls = [u.strip() for u in urls_json.splitlines() if u.strip()]

    pdf_files = []
    for f in files or []:
        content = await f.read()
        if not content:
            continue
        _, tmp_path = store.cache_upload("coursemate", f.filename or "document.pdf", content)
        pdf_files.append((f.filename or "document.pdf", tmp_path))

    if not pdf_files and not urls:
        raise HTTPException(status_code=400, detail="Please add a PDF or a URL first.")

    vs = _ensure_vectorstore()
    added, skipped, vs = cm_process_documents(
        pdf_files=pdf_files,
        urls=urls,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        vectorstore=vs,
    )
    if vs is not None:
        store.set_cm_vectorstore(vs)

    session.coursemate.processed_files.extend(added)
    return {
        "added": added,
        "skipped": skipped,
        "has_vectorstore": store.get_cm_vectorstore() is not None,
        "processed_files": session.coursemate.processed_files,
    }


@router.post("/query")
def query_documents(
    req: QueryRequest,
    x_session_id: str = Header(default="default"),
):
    from coursemate.core.qa_engine import cm_answer_question
    from coursemate.utils.voice import cm_synthesize_speech

    query = req.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    session = store.get_session(x_session_id)
    vs = _ensure_vectorstore()

    session.coursemate.messages.append({"role": "user", "content": query})

    audio_b64 = None
    if vs is None:
        answer, sources, passages = "Add a source to the archive first.", [], []
    else:
        try:
            answer, sources, passages = cm_answer_question(
                query=query,
                k=req.k,
                fetch_k=req.fetch_k,
                lambda_mult=req.lambda_mult,
                model_name=DEFAULT_MODEL_NAME,
                temperature=req.temperature,
                vectorstore=vs,
            )
        except Exception as exc:
            answer, sources, passages = f"Error: {exc}", [], []

        if req.voice_answers and answer:
            try:
                mp3_bytes = cm_synthesize_speech(answer, req.voice_mode)
                audio_b64 = base64.b64encode(mp3_bytes).decode("ascii")
            except Exception:
                audio_b64 = None

    assistant_msg = {
        "role": "assistant",
        "content": answer,
        "sources": sources,
        "passages": passages,
    }
    session.coursemate.messages.append(assistant_msg)
    return {
        **assistant_msg,
        "audio_base64": audio_b64,
        "messages": session.coursemate.messages,
    }


@router.post("/voice-transcribe")
async def voice_transcribe(audio: UploadFile = File(...)):
    from coursemate.utils.voice import cm_transcribe_audio

    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="No audio received.")
    transcript = cm_transcribe_audio(audio_bytes)
    if not transcript:
        return {"transcript": None, "warning": "Unrecognized audio input. Speak closer to the microphone."}
    return {"transcript": transcript}


@router.post("/clear-chat")
def clear_chat(x_session_id: str = Header(default="default")):
    session = store.get_session(x_session_id)
    session.coursemate.messages = []
    return {"messages": []}


@router.post("/reset")
def reset_archive(x_session_id: str = Header(default="default")):
    from coursemate.core.vector_store import cm_clear_database

    session = store.get_session(x_session_id)
    vs = store.get_cm_vectorstore()
    cm_clear_database(vs)
    store.set_cm_vectorstore(None)
    session.coursemate.messages = []
    session.coursemate.processed_files = []
    return {
        "has_vectorstore": False,
        "processed_files": [],
        "messages": [],
    }
