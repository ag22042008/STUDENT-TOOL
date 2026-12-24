"""Server-side session state and upload path caching for FastAPI."""

from dataclasses import dataclass, field
import hashlib
import os
import tempfile
import threading
from typing import Any, Dict, List, Optional


@dataclass
class MinuteMindState:
    processed: bool = False
    is_running: bool = False
    job_id: Optional[str] = None
    step_index: int = 0
    step_message: str = ""
    error: Optional[str] = None
    last_source_id: Optional[str] = None
    title: str = ""
    transcript: str = ""
    summary: str = ""
    action_items: str = ""
    key_decisions: str = ""
    open_questions: str = ""
    rag_chain: Any = None
    chat_history: List[Dict[str, str]] = field(default_factory=list)


@dataclass
class CourseMateState:
    messages: List[Dict[str, Any]] = field(default_factory=list)
    processed_files: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class SocraticState:
    messages: List[Dict[str, str]] = field(default_factory=list)
    hint_level: int = 0
    current_question: str = ""
    current_topic: str = ""
    completed: bool = False
    completion_message: str = ""
    current_subject: str = "General"
    history: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class SessionData:
    session_id: str
    minutemind: MinuteMindState = field(default_factory=MinuteMindState)
    coursemate: CourseMateState = field(default_factory=CourseMateState)
    socratic: SocraticState = field(default_factory=SocraticState)


class SessionStore:
    """Thread-safe in-memory store for sessions, vectorstore handle, and upload cache."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._sessions: Dict[str, SessionData] = {}
        self._upload_cache: Dict[str, str] = {}
        self._cm_vectorstore: Any = None

    def get_session(self, session_id: str) -> SessionData:
        sid = (session_id or "default").strip() or "default"
        with self._lock:
            if sid not in self._sessions:
                self._sessions[sid] = SessionData(session_id=sid)
            return self._sessions[sid]

    def cache_upload(self, prefix: str, filename: str, content: bytes) -> tuple[str, str]:
        """Cache uploaded bytes to a temp path keyed by (prefix, filename, size, sha256)."""
        digest = hashlib.sha256(content).hexdigest()[:16]
        source_id = f"{prefix}:{filename}:{len(content)}:{digest}"
        with self._lock:
            cached = self._upload_cache.get(source_id)
            if cached and os.path.exists(cached):
                return source_id, cached

        safe_name = os.path.basename(filename) or "upload.bin"
        tmp_dir = tempfile.mkdtemp(prefix=f"{prefix}_")
        tmp_path = os.path.join(tmp_dir, safe_name)
        with open(tmp_path, "wb") as f:
            f.write(content)

        with self._lock:
            self._upload_cache[source_id] = tmp_path
        return source_id, tmp_path

    def get_cm_vectorstore(self):
        with self._lock:
            return self._cm_vectorstore

    def set_cm_vectorstore(self, vs: Any) -> None:
        with self._lock:
            self._cm_vectorstore = vs


store = SessionStore()
