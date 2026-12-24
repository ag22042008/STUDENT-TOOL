# import whisper
# import os
# WHISPER_MODEL=os.getenv("WHISPER_MODEL","medium")
# # if we are running second time we have to prevent reload of the model
# _model=None
# SARVAM_API_KEY=os.getenv("SARVAM_API_KEY")
# def load_model():
#     global _model
#     if _model is None:
#         print("loading model...")
#         _model=whisper.load_model(WHISPER_MODEL)
#         print("WHISPER MODEL LOADED SUCCESSFULLY")
#     return _model
# def transcribe_chunk(chunk_path: str,translate:bool=False)->str: # returns transcription text
#     model=load_model()
#     task="translate"if translate else "transcribe" # ternary if else
#     # Transcribe this audio chunk using the Whisper model
# # chunk_path: path to the audio file to transcribe
# # task: "transcribe" (same language) or "translate" (to English)
#     result=model.transcribe(chunk_path,task=task) 
#     return result['text']

# # if there is a error in any chunk all fn will stop and error will known to us and if we wrap all in a single it will make us we will not be able to know error

# def transcribe_all(chunks:list,translate:bool=False)->str:
#     full_transcript=""
#     for i,chunk in enumerate(chunks):# i->index chunk->values
#         print(f"Transcribing chunk {i+1}")
#         text=transcribe_chunk(chunk,translate=translate)

#         full_transcript+=text+" "
#     print("Transcription completed")
#     return full_transcript
# import whisper
# import os
# WHISPER_MODEL=os.getenv("WHISPER_MODEL","medium")
# # if we are running second time we have to prevent reload of the model
# _model=None
# SARVAM_API_KEY=os.getenv("SARVAM_API_KEY")
# def load_model():
#     global _model
#     if _model is None:
#         print("loading model...")
#         _model=whisper.load_model(WHISPER_MODEL)
#         print("WHISPER MODEL LOADED SUCCESSFULLY")
#     return _model
# def transcribe_chunk(chunk_path: str,translate:bool=False)->str: # returns transcription text
#     model=load_model()
#     task="translate"if translate else "transcribe" # ternary if else
#     # Transcribe this audio chunk using the Whisper model
# # chunk_path: path to the audio file to transcribe
# # task: "transcribe" (same language) or "translate" (to English)
#     result=model.transcribe(chunk_path,task=task) 
#     return result['text']

# # if there is a error in any chunk all fn will stop and error will known to us and if we wrap all in a single it will make us we will not be able to know error

# def transcribe_all(chunks:list,translate:bool=False)->str:
#     full_transcript=""
#     for i,chunk in enumerate(chunks):# i->index chunk->values
#         print(f"Transcribing chunk {i+1}")
#         text=transcribe_chunk(chunk,translate=translate)

#         full_transcript+=text+" "
#     print("Transcription completed")
#     return full_transcript

from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib  # ADDED: to name cached transcripts
import logging
import os
import re
import threading
import time

from dotenv import load_dotenv
from groq import Groq, RateLimitError  # CHANGED: handle 429 separately

from shared.llm import get_secret_or_env

# Ensure .env is prioritized over system variables.
load_dotenv(override=True)

CACHE_DIR = "transcript_cache"  # ADDED
# ADDED: tried in this order. Translation uses whisper-large-v3.
TRANSCRIBE_MODELS = ["whisper-large-v3-turbo", "whisper-large-v3"]
TRANSLATE_MODELS = ["whisper-large-v3"]

# Parallel worker count for chunk transcription (configurable via .env).
TRANSCRIBE_WORKERS = int(os.getenv("TRANSCRIBE_WORKERS", "3"))

_exhausted = {}                 # ADDED: model -> time until which we skip it
_exhausted_lock = threading.Lock()
_local_model = None             # ADDED: local Whisper is loaded only if needed
_local_model_lock = threading.Lock()
_cache_lock = threading.Lock()


def get_groq_client():
    key = get_secret_or_env("GROQ_API_KEY")
    if not key:
        raise ValueError("Cannot transcribe: GROQ_API_KEY is missing from environment variables / .env.")
    # max_retries=0 + timeout=60 so 429s fail fast to our retry-after / fallback logic
    return Groq(api_key=key, max_retries=0, timeout=60.0)  # CHANGED: we do the retries ourselves


def _parse_retry_after(err: RateLimitError, default_wait: float = 20.0) -> float:
    """Parse exact retry-after delay (seconds) from Groq 429 headers or message."""
    # 1. Check HTTP response headers (retry-after / x-ratelimit-reset-requests)
    response = getattr(err, "response", None)
    if response is not None and getattr(response, "headers", None):
        header_val = response.headers.get("retry-after") or response.headers.get("Retry-After")
        if header_val:
            try:
                return min(max(float(header_val) + 1.0, 1.0), 120.0)
            except ValueError:
                pass

    # 2. Parse human-readable durations in the Groq error message, e.g.:
    #    "Please try again in 1m23.4s" or "Please try again in 14.2s"
    msg = str(err)
    m_min_sec = re.search(r"try again in\s+(\d+)m(\d+(?:\.\d+)?)s", msg, re.IGNORECASE)
    if m_min_sec:
        total = int(m_min_sec.group(1)) * 60 + float(m_min_sec.group(2))
        return min(max(total + 1.0, 1.0), 120.0)

    m_sec = re.search(r"try again in\s+(\d+(?:\.\d+)?)s", msg, re.IGNORECASE)
    if m_sec:
        return min(max(float(m_sec.group(1)) + 1.0, 1.0), 120.0)

    return default_wait


def _call_groq(client, chunk_path: str, model: str, translate: bool) -> str:
    endpoint = client.audio.translations if translate else client.audio.transcriptions
    with open(chunk_path, "rb") as file:
        response = endpoint.create(file=file, model=model, response_format="text")
    return (response if isinstance(response, str) else response.text).strip()


# ADDED: free fallback that runs on your own machine (lazy-imported & thread-safe)
def _transcribe_local(chunk_path: str, translate: bool) -> str:
    global _local_model
    # Serialize model initialization and CPU inference across worker threads
    # so parallel workers never double-load faster-whisper or thrash CPU cores.
    with _local_model_lock:
        if _local_model is None:
            try:
                from faster_whisper import WhisperModel  # pip install faster-whisper
            except ImportError as exc:
                raise RuntimeError(
                    "Groq Whisper is currently unavailable and local 'faster-whisper' is not installed. "
                    "Wait for Groq quota to reset, or install faster-whisper locally."
                ) from exc
            _local_model = WhisperModel(
                os.getenv("WHISPER_MODEL", "small"),
                device="cpu",
                compute_type="int8",
            )
        segments, _ = _local_model.transcribe(
            chunk_path,
            task="translate" if translate else "transcribe",
            vad_filter=True,
        )
        return " ".join(s.text.strip() for s in segments)


# CHANGED: try each Groq model, then local Whisper
def _transcribe_uncached(chunk_path: str, translate: bool) -> str:
    size_mb = os.path.getsize(chunk_path) / (1024 * 1024)
    client = get_groq_client() if size_mb <= 24 else None

    models = TRANSLATE_MODELS if translate else TRANSCRIBE_MODELS
    for model in models if client else []:
        with _exhausted_lock:
            skip_until = _exhausted.get(model, 0)
        if time.time() < skip_until:
            continue
        for attempt in range(3):
            try:
                return _call_groq(client, chunk_path, model, translate)
            except RateLimitError as e:
                message = str(e)
                # daily or hourly limit: waiting a few seconds is useless
                if any(x in message.lower() for x in ("per day", "per hour", "asph", "aspd")):
                    logging.warning("%s quota used up, switching", model)
                    with _exhausted_lock:
                        _exhausted[model] = time.time() + 15 * 60
                    break
                if attempt < 2:
                    wait_secs = _parse_retry_after(e, default_wait=20.0)
                    logging.warning(
                        "%s per-minute limit hit; waiting %.1fs before retry %d/3",
                        model, wait_secs, attempt + 2,
                    )
                    time.sleep(wait_secs)  # per-minute limit: wait exact retry-after and retry
            except Exception as e:
                logging.warning("Groq attempt %d failed: %s", attempt + 1, e)
                if attempt < 2:
                    time.sleep(2 ** attempt)

    logging.warning("Groq unavailable for this chunk, using local Whisper")
    return _transcribe_local(chunk_path, translate)


def transcribe_chunk(chunk_path: str, translate: bool = False) -> str:
    # ADDED: cache by audio content, so reruns cost no requests
    with open(chunk_path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    suffix = "en" if translate else "orig"
    cache_file = os.path.join(CACHE_DIR, f"{digest}_{suffix}.txt")
    if os.path.exists(cache_file):
        with open(cache_file, encoding="utf-8") as f:
            return f.read()

    text = _transcribe_uncached(chunk_path, translate)

    with _cache_lock:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(cache_file, "w", encoding="utf-8") as f:
            f.write(text)
    return text


def transcribe_all(chunks: list, translate: bool = False) -> str:
    """Processes chunks in parallel (TRANSCRIBE_WORKERS) while preserving original order."""
    if not chunks:
        return ""

    workers = max(1, min(int(os.getenv("TRANSCRIBE_WORKERS", str(TRANSCRIBE_WORKERS))), len(chunks)))
    if workers == 1:
        texts = []
        for i, chunk in enumerate(chunks):
            print(f"Transcribing chunk {i + 1}/{len(chunks)}")
            texts.append(transcribe_chunk(chunk, translate=translate))
        return " ".join(texts)

    results = [""] * len(chunks)
    with ThreadPoolExecutor(max_workers=workers) as executor:
        future_to_idx = {
            executor.submit(transcribe_chunk, chunk, translate): idx
            for idx, chunk in enumerate(chunks)
        }
        for future in as_completed(future_to_idx):
            idx = future_to_idx[future]
            print(f"Transcribed chunk {idx + 1}/{len(chunks)}")
            results[idx] = future.result()

    return " ".join(results)
