"""CourseMate-AI voice transcription and text-to-speech helpers."""

import io
import os
import re
import shutil
import subprocess
import tempfile
from typing import Optional

from gtts import gTTS
import speech_recognition as sr

VOICE_MODE_LABELS = {
    "auto": "Auto-detect",
    "indian_english": "Indian English",
    "hindi": "Hindi",
}


def _to_wav_bytes(audio_bytes: bytes) -> bytes:
    """Ensure uploaded browser audio (webm/ogg/mp4/wav) is PCM WAV for SpeechRecognition."""
    if audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
        return audio_bytes

    ffmpeg_bin = shutil.which("ffmpeg") or "ffmpeg"
    with tempfile.NamedTemporaryFile(delete=False, suffix=".input") as src_tmp:
        src_tmp.write(audio_bytes)
        src_path = src_tmp.name
    dst_path = src_path + ".wav"
    try:
        res = subprocess.run(
            [ffmpeg_bin, "-y", "-i", src_path, "-ar", "16000", "-ac", "1", "-f", "wav", dst_path],
            capture_output=True,
        )
        if res.returncode != 0:
            return audio_bytes
        with open(dst_path, "rb") as f:
            return f.read()
    finally:
        for p in (src_path, dst_path):
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass


def cm_transcribe_audio(audio_bytes: bytes) -> Optional[str]:
    recognizer = sr.Recognizer()
    try:
        wav_bytes = _to_wav_bytes(audio_bytes)
        with sr.AudioFile(io.BytesIO(wav_bytes)) as source:
            audio_data = recognizer.record(source)
        return recognizer.recognize_google(audio_data)
    except Exception:
        return None


def cm_synthesize_speech(text: str, voice_mode: str) -> bytes:
    clean = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    clean = re.sub(r"[*_`#>-]+", " ", clean)
    clean = re.sub(r"\[(.*?)\]\(.*?\)", r"\1", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    lang = "hi" if voice_mode == "hindi" or (voice_mode == "auto" and re.search(r"[\u0900-\u097F]", clean)) else "en"
    buf = io.BytesIO()
    gTTS(text=clean or text, lang=lang, tld="co.in").write_to_fp(buf)
    buf.seek(0)
    return buf.read()
