"""FastAPI routes for the MinuteMind (Video & Meeting Intelligence) console."""

from concurrent.futures import ThreadPoolExecutor
import os
import shutil
import threading
import uuid

from fastapi import APIRouter, File, Header, HTTPException, UploadFile
from pydantic import BaseModel

from backend.state import MinuteMindState, store

router = APIRouter(prefix="/api/minutemind", tags=["MinuteMind"])

SIGNAL_STEPS = [
    ("01", "Capture audio"),
    ("02", "Transcribe speech"),
    ("03", "Name session"),
    ("04", "Summarize"),
    ("05", "Extract insights"),
    ("06", "Index for chat"),
]


class ChatRequest(BaseModel):
    question: str


def _serialize_state(mm: MinuteMindState) -> dict:
    return {
        "processed": mm.processed,
        "is_running": mm.is_running,
        "job_id": mm.job_id,
        "step_index": mm.step_index,
        "step_message": mm.step_message,
        "error": mm.error,
        "last_source_id": mm.last_source_id,
        "title": mm.title,
        "transcript": mm.transcript,
        "summary": mm.summary,
        "action_items": mm.action_items,
        "key_decisions": mm.key_decisions,
        "open_questions": mm.open_questions,
        "chat_history": mm.chat_history,
        "steps": [{"num": n, "label": lbl} for n, lbl in SIGNAL_STEPS],
    }


def _run_pipeline_worker(session_id: str, job_id: str, source_path: str) -> None:
    # Lazy-import heavy media/LLM/Chroma modules so Uvicorn cold-starts in ~1s on Render
    from minutemind.core.extractor import actionable_items, extract_questions, key_decisions
    from minutemind.core.rag_engine import build_rag_chain
    from minutemind.core.summarise import generate_title, summarize
    from minutemind.utils.audio_processor import process_input
    from minutemind.utils.transcriber import transcribe_all

    session = store.get_session(session_id)
    mm = session.minutemind
    try:
        mm.step_index = 1
        mm.step_message = "01 · Capturing audio…"
        chunks = process_input(source_path)

        mm.step_index = 2
        mm.step_message = "02 · Transcribing speech…"
        transcription = transcribe_all(chunks)

        # Build Chroma vector store concurrently (uses embedding API quota, separate from chat LLMs)
        with ThreadPoolExecutor(max_workers=1) as rag_pool:
            rag_future = rag_pool.submit(build_rag_chain, transcription)

            mm.step_index = 3
            mm.step_message = "03 · Naming the session…"
            title = generate_title(transcription)

            mm.step_index = 4
            mm.step_message = "04 · Summarizing…"
            summary = summarize(transcription)

            mm.step_index = 5
            mm.step_message = "05 · Extracting action items, decisions & questions…"
            actions = actionable_items(transcription)
            decisions = key_decisions(transcription)
            questions = extract_questions(transcription)

            mm.step_index = 6
            mm.step_message = "06 · Indexing for chat…"
            rag_chain = rag_future.result()

        # Only apply if this job is still the active job for the session
        if mm.job_id == job_id:
            mm.title = title
            mm.transcript = transcription
            mm.summary = summary
            mm.action_items = actions
            mm.key_decisions = decisions
            mm.open_questions = questions
            mm.rag_chain = rag_chain
            mm.chat_history = []
            mm.processed = True
            mm.step_index = 6
            mm.step_message = "Signal locked. Meeting decoded."
            mm.error = None
    except Exception as exc:
        if mm.job_id == job_id:
            mm.processed = False
            mm.error = str(exc)
            mm.step_message = "Pipeline failed"
    finally:
        if mm.job_id == job_id:
            mm.is_running = False


@router.get("/state")
def get_state(x_session_id: str = Header(default="default")):
    session = store.get_session(x_session_id)
    return _serialize_state(session.minutemind)


@router.post("/analyze")
async def analyze_media(
    file: UploadFile = File(...),
    x_session_id: str = Header(default="default"),
):
    session = store.get_session(x_session_id)
    mm = session.minutemind
    if mm.is_running:
        raise HTTPException(status_code=409, detail="A MinuteMind job is already running for this session.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    source_id, tmp_path = store.cache_upload("minutemind", file.filename or "audio.mp3", content)

    job_id = str(uuid.uuid4())
    session.minutemind = MinuteMindState(
        processed=False,
        is_running=True,
        job_id=job_id,
        step_index=1,
        step_message="01 · Queuing pipeline…",
        last_source_id=source_id,
    )

    worker = threading.Thread(
        target=_run_pipeline_worker,
        args=(session.session_id, job_id, tmp_path),
        daemon=True,
    )
    worker.start()

    return {"job_id": job_id, "state": _serialize_state(session.minutemind)}


@router.post("/chat")
def chat_minutemind(
    req: ChatRequest,
    x_session_id: str = Header(default="default"),
):
    from minutemind.core.rag_engine import ask_questions

    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    session = store.get_session(x_session_id)
    mm = session.minutemind
    if not mm.processed or mm.rag_chain is None:
        raise HTTPException(status_code=400, detail="Please analyze a recording before asking questions.")

    try:
        answer = ask_questions(mm.rag_chain, question)
    except Exception as exc:
        answer = f"Error: {exc}"

    mm.chat_history.append({"role": "user", "content": question})
    mm.chat_history.append({"role": "assistant", "content": answer})
    return {"answer": answer, "chat_history": mm.chat_history}


@router.post("/reset")
def reset_minutemind(x_session_id: str = Header(default="default")):
    session = store.get_session(x_session_id)
    session.minutemind = MinuteMindState()
    if os.path.exists("downloades"):
        try:
            shutil.rmtree("downloades")
        except Exception:
            pass
    return _serialize_state(session.minutemind)
