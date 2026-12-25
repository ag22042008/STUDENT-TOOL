# Study & Insight Suite — Full-Stack AI Student Assistant

**Study & Insight Suite** (Unified AI Hub) is a full-stack academic workspace built with a **FastAPI** backend and a **multi-window HTML / CSS / JavaScript** editorial studio frontend. It brings three specialized AI learning rooms together under one architecture:

1. **Room 01 · MinuteMind (Video & Audio Intelligence)** — Converts long lecture or meeting recordings into transcripts, structured summaries, action items, key decisions, open questions, and a grounded transcript Q&A chatbot.
2. **Room 02 · CourseMate (Documents & Web Grounding)** — Indexes course PDFs and live web URLs into ChromaDB for MMR-retrieved answers with page citations, expandable source passages, microphone voice queries, and Google TTS spoken playback.
3. **Room 03 · Socratic Tutor (Guided Reasoning & Mastery)** — Teaches academic concepts through strict **Level 0 → Level 4** Socratic hints without spoiling answers upfront, automatically classifying topics and aggregating weak/strong areas with Pandas.

---

## System Architecture Diagram

```mermaid
flowchart TD
    subgraph Client["Frontend Layer (HTML / CSS / Vanilla JS — Vercel)"]
        Home["Studio Home (index.html)<br/>Pre-warms /api/health on load"]
        MM_UI["Room 01 Window (minutemind.html)<br/>minutemind.js + 0ms instant render"]
        CM_UI["Room 02 Window (coursemate.html)<br/>coursemate.js + Mic & Audio Player"]
        SC_UI["Room 03 Window (socratic.html)<br/>socratic.js + Hint Bar & Progress"]
        API_JS["Shared API Client (config.js + api.js)<br/>X-Session-ID + Cold-Start Auto-Retry"]

        Home -->|"Opens new tab"| MM_UI
        Home -->|"Opens new tab"| CM_UI
        Home -->|"Opens new tab"| SC_UI
        MM_UI --> API_JS
        CM_UI --> API_JS
        SC_UI --> API_JS
    end

    subgraph Server["Backend Layer (FastAPI + Uvicorn + Docker — Render)"]
        Main["main.py<br/>CORS + GZip + /api/health"]
        State["backend/state.py<br/>Thread-Safe SessionStore & SHA-256 Upload Cache"]
        R_MM["backend/routes/minutemind.py<br/>Async Background Worker + Polling"]
        R_CM["backend/routes/coursemate.py<br/>Ingest + MMR Query + Voice Endpoints"]
        R_SC["backend/routes/socratic.py<br/>Parallel Topic & Hint Execution"]

        Main --> R_MM
        Main --> R_CM
        Main --> R_SC
        R_MM --> State
        R_CM --> State
        R_SC --> State
    end

    subgraph Shared["Shared Reliability Layer (shared/)"]
        LLM["shared/llm.py<br/>Fail-Fast Groq <-> Gemini Fallback<br/>(max_retries=0, timeout=60s)"]
        EMB["shared/embeddings.py<br/>24k TPM Rolling Window + 429 Delay Parser<br/>+ Deterministic Resume IDs"]
    end

    subgraph Engines["Domain Engines"]
        MM_Core["minutemind/<br/>audio_processor (FFmpeg 30-min MP3)<br/>transcriber (3 Parallel Workers + Cache)<br/>summarise + extractor + rag_engine"]
        CM_Core["coursemate/<br/>vector_store (PyPDF + WebBaseLoader)<br/>qa_engine (MMR Retriever)<br/>voice (FFmpeg WAV + SpeechRecognition + gTTS)"]
        SC_Core["socratic/<br/>hint_engine (Strict Levels 0-4)<br/>progress (Pandas Aggregation)"]
    end

    subgraph External["AI Providers & Local Persistence"]
        Groq["Groq Cloud API<br/>whisper-large-v3-turbo / v3<br/>openai/gpt-oss-120b"]
        Gemini["Google Gemini API<br/>gemini-3.1-flash-lite<br/>gemini-embedding-001"]
        Chroma[("ChromaDB Persistence<br/>vector_db/ & chroma_db/")]
        TCache[("SHA-256 Disk Cache<br/>transcript_cache/")]
    end

    API_JS <-->|"REST JSON / Multipart over HTTPS"| Main
    R_MM --> MM_Core
    R_CM --> CM_Core
    R_SC --> SC_Core

    MM_Core --> LLM
    MM_Core --> EMB
    CM_Core --> LLM
    CM_Core --> EMB
    SC_Core --> LLM

    MM_Core --> Groq
    MM_Core --> TCache
    LLM --> Groq
    LLM --> Gemini
    EMB --> Gemini
    EMB --> Chroma
```

---

## Processing Pipelines Across the Three Rooms

```mermaid
flowchart LR
    subgraph P1["Room 01: MinuteMind Signal Chain"]
        A1["Upload Audio/Video"] --> A2["FFmpeg 16kHz Mono<br/>30-min 64kbps MP3 Chunks"]
        A2 --> A3["3x Parallel Whisper<br/>+ SHA-256 Transcript Cache"]
        A3 --> A4["Map-Reduce Summary<br/>(<=3 Reduce Rounds)"]
        A3 --> A5["Combined JSON Extraction<br/>(Actions, Decisions, Questions)"]
        A3 --> A6["Concurrent Chroma Index<br/>for Transcript Q&A"]
    end

    subgraph P2["Room 02: CourseMate RAG Flow"]
        B1["PDFs & Web URLs"] --> B2["Recursive Text Splitter"]
        B2 --> B3["TPM-Paced Batched Embeddings<br/>(Skips Existing Chunk IDs)"]
        B3 --> B4["MMR Search (k, fetch_k, lambda)"]
        B4 --> B5["Cited Answer + Passages<br/>+ Optional gTTS Audio"]
    end

    subgraph P3["Room 03: Socratic Escalation"]
        C1["Student Question"] --> C2["Parallel Topic Label<br/>+ Level 0 Guiding Question"]
        C2 --> C3{"Student Explains<br/>in Own Words?"}
        C3 -->|"UNDERSTOOD: no"| C4["Escalate Hint<br/>Level 1 -> 2 -> 3 -> 4"]
        C3 -->|"UNDERSTOOD: yes or Level 4"| C5["Log to Pandas Session<br/>Weak vs Strong Areas"]
    end
```

---

## Complete Project Structure

```text
AI-StudentAssistant/
├── main.py                              # FastAPI entry point (CORS, GZip, routers, local HTML serving)
├── Dockerfile                           # Production container (Python 3.11-slim + ffmpeg + uvicorn)
├── render.yaml                          # Render Blueprint configuration
├── requirements.txt                     # Cloud-optimized Python dependencies
├── packages.txt                         # System binary declaration (ffmpeg)
├── .env.example                         # Environment variable template
├── .gitignore                           # Excludes .env, .venv, caches, media, and Chroma DB folders
│
├── backend/                             # FastAPI HTTP & session orchestration layer
│   ├── __init__.py
│   ├── state.py                         # Thread-safe per-session state + SHA-256 upload temp-path cache
│   └── routes/
│       ├── __init__.py
│       ├── minutemind.py                # /api/minutemind/* (background worker, status polling, RAG chat)
│       ├── coursemate.py                # /api/coursemate/* (PDF/URL indexing, MMR Q&A, voice STT/TTS)
│       └── socratic.py                  # /api/socratic/* (subject selection, parallel first turn, progress)
│
├── frontend/                            # Standalone Multi-Window Editorial Frontend (Deployable on Vercel)
│   ├── index.html                       # Studio Home landing page (pre-warms backend & launches rooms)
│   ├── minutemind.html                  # Dedicated Room 01 workspace window (Video & Audio)
│   ├── coursemate.html                  # Dedicated Room 02 workspace window (Documents & Web)
│   ├── socratic.html                    # Dedicated Room 03 workspace window (Guided Reasoning)
│   ├── css/
│   │   └── styles.css                   # Dark studio + warm parchment editorial design system
│   └── js/
│       ├── config.js                    # Auto-switches local (:8000) vs production Render API URL
│       ├── api.js                       # X-Session-ID client, cold-start warmup retry, XSS-safe Markdown
│       ├── minutemind.js                # Room 01 controller (0ms instant UI, upload, live 6-step polling)
│       ├── coursemate.js                # Room 02 controller (0ms instant UI, catalog, mic recorder, TTS)
│       ├── socratic.js                  # Room 03 controller (0ms instant UI, 0-4 hint bar, progress tables)
│       └── main.js                      # Per-window room initializer & mobile sidebar toggle
│
├── shared/                              # Framework-agnostic AI reliability primitives
│   ├── __init__.py
│   ├── llm.py                           # Fail-fast Groq (gpt-oss-120b) <-> Gemini (3.1-flash-lite) fallback
│   └── embeddings.py                    # 24k TPM rolling-window Gemini embeddings + 429 retry + resume IDs
│
├── minutemind/                          # Room 01 Domain Package
│   ├── __init__.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── summarise.py                 # 15k-char chunk map-reduce summarizer & title generator
│   │   ├── extractor.py                 # Single-pass JSON extractor (actions, decisions, open questions)
│   │   ├── vectore_store.py             # Content-hashed Chroma collection builder & MMR retriever
│   │   └── rag_engine.py                # LCEL transcript Q&A chain
│   └── utils/
│       ├── __init__.py
│       ├── audio_processor.py           # FFmpeg streaming conversion + discrete 30-min MP3 chunking
│       └── transcriber.py               # Parallel Groq Whisper + retry-after parser + local fallback
│
├── coursemate/                          # Room 02 Domain Package
│   ├── __init__.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── vector_store.py              # PyPDFLoader + WebBaseLoader + resumable Chroma indexing
│   │   └── qa_engine.py                 # Grounded MMR Q&A returning cited page labels & passages
│   └── utils/
│       ├── __init__.py
│       └── voice.py                     # Browser audio -> FFmpeg WAV -> SpeechRecognition & gTTS MP3
│
├── socratic/                            # Room 03 Domain Package
│   ├── __init__.py
│   ├── core/
│   │   ├── __init__.py
│   │   └── hint_engine.py               # Strict 0-4 Socratic pedagogical rules & topic classifier
│   └── utils/
│       ├── __init__.py
│       └── progress.py                  # Pandas groupby aggregation for Weak & Strong learning areas
│
├── scripts/
│   └── create_db.py                     # Optional standalone Chroma seeding script
├── DEPLOYMENT.md                        # Step-by-step local, Docker, Render, Railway & Vercel guide
└── CHANGES.md                           # Plain-language walkthrough of architectural & reliability upgrades
```

---

## Deep Dive into Each Study Room

### 01 · MinuteMind (Video & Audio Room)
* **Streaming FFmpeg Conversion & 30-Minute Chunking:** Converts uploaded `.mp3`, `.wav`, `.m4a`, `.mp4`, `.mov`, or `.mkv` files into 16 kHz mono WAV on disk without loading full files into Python RAM, then extracts independent **64 kbps MP3 chunks** (`CHUNK_MINUTES=30`, ~14.4 MB each — well under Groq's 25 MB upload limit).
* **Parallel Whisper Transcription + Caching:** Transcribes chunks concurrently (`TRANSCRIBE_WORKERS=3`), parses exact `Retry-After` headers/messages on Groq `429` responses, caches every chunk by SHA-256 content digest in `transcript_cache/`, and provides an optional thread-safe local `faster-whisper` fallback.
* **Single-Pass Structured Extraction:** Extracts **Action Items** (task, owner, deadline), **Key Decisions**, and **Open Questions** in a single combined JSON prompt per chunk (~3× lower token usage), rotating chunks across resilient Groq and Gemini chains (`max_concurrency=2`).
* **Concurrent RAG Indexing:** Builds the ChromaDB vector store concurrently while summaries and extractions run, cutting end-to-end processing time.

### 02 · CourseMate (Documents & Web Room)
* **Multi-Source Ingestion:** Upload multiple PDFs or paste multiple web URLs with configurable `chunk_size` and `chunk_overlap`.
* **Maximum Marginal Relevance (MMR) Retrieval:** Tune `k` (chunks returned), `fetch_k` (candidate pool), `lambda_mult` (relevance vs. diversity), and LLM `temperature` live from the sidebar.
* **Verifiable Citations:** Every answer lists exact source filenames and 1-indexed PDF page numbers (`document.pdf — p.12`) alongside expandable raw source passages.
* **Bidirectional Voice Support:** Record spoken questions directly in the browser (normalized to 16 kHz PCM WAV via `ffmpeg` for Google SpeechRecognition) and listen to answers read aloud via `gTTS` (`Auto-detect`, `Indian English`, or `Hindi`).

### 03 · Socratic Tutor (Guided Reasoning Room)
* **Strict 5-Stage Pedagogical Ladder:**
  * **Level 0:** Asks one diagnostic question about the student's current approach without naming formulas or concepts.
  * **Level 1:** Points out one gap or flawed assumption in vague terms without giving away the method.
  * **Level 2:** Names the relevant concept or theorem without worked steps.
  * **Level 3:** Provides a structural scaffold or pseudocode without the final result.
  * **Level 4:** Reveals the complete answer and step-by-step explanation.
* **Substantive Understanding Gate:** Generic replies like *"got it"* or *"okay"* do not advance completion — the student must restate the reasoning in their own words (`UNDERSTOOD: yes`) or reach Level 4.
* **Pandas Mastery Analytics:** Aggregates session history by `(subject, topic)` to surface **Needs Review / Weak Areas** (`mean hints_used >= 3`) and **Strong Areas** (`mean hints_used <= 1` and `self_solved == True`).

---

## Reliability, Rate-Limit & Latency Engineering

| Bottleneck Solved | Engineering Pattern Implemented |
| :--- | :--- |
| **Groq Whisper Daily Quota (RPD)** | Increased chunk duration to 30-min 64 kbps MP3 (`~14.4 MB`), reducing a 2-hour lecture from ~15 API calls down to **4 calls**, plus SHA-256 disk caching so reruns cost **0 calls**. |
| **Gemini 30,000 TPM Embedding Cap** | `shared/embeddings.py` estimates tokens conservatively, paces batches inside a rolling 60-second `24,000` TPM budget, parses Google's exact `retryDelay` on `429 RESOURCE_EXHAUSTED`, and assigns deterministic chunk IDs so interrupted runs resume without re-embedding. |
| **LLM Hanging on 429 Rate Limits** | Removed Mistral; standardized all consoles on **Groq (`openai/gpt-oss-120b`) + Gemini (`gemini-3.1-flash-lite`)** with `max_retries=0` and `timeout=60` so `429` errors fail over to the backup provider in `<1s` instead of hanging inside SDK retry loops. |
| **Reverse-Proxy Timeouts on Long Videos** | `POST /api/minutemind/analyze` dispatches a background thread and returns a `job_id` immediately while the frontend polls `GET /api/minutemind/state` every `1.5s`. |
| **Cold-Start & Blank-Screen Latency** | All 3 room windows render their full UI in **`0 ms`** client-side before syncing state; `index.html` pre-warms `/api/health` in the background; backend routes lazy-import heavy packages (`chromadb`, `pandas`, `yt-dlp`, `langchain`) only when an action runs; Socratic Turn 1 runs topic extraction and Level-0 hint generation in parallel. |

---

## REST API Reference

All session-scoped endpoints accept an `X-Session-ID` header (automatically generated and persisted in `localStorage` by `frontend/js/api.js`).

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Lightweight health & wake-up probe (`{"status": "ok"}`) |
| `GET` | `/api/minutemind/state` | Current 6-step job progress, summary, extractions, transcript & chat history |
| `POST` | `/api/minutemind/analyze` | Upload media file (`multipart/form-data`) and launch background signal chain |
| `POST` | `/api/minutemind/chat` | Ask a RAG question against the indexed meeting/lecture transcript |
| `POST` | `/api/minutemind/reset` | Clear session state and temporary downloads |
| `GET` | `/api/coursemate/state` | Instant (`<1 ms`) archive status, catalog, chat history & suggested questions |
| `POST` | `/api/coursemate/index` | Upload PDFs and/or `urls_json` with `chunk_size` & `chunk_overlap` |
| `POST` | `/api/coursemate/query` | Run MMR retrieval + LLM Q&A (+ optional base64 MP3 TTS synthesis) |
| `POST` | `/api/coursemate/voice-transcribe` | Convert recorded browser audio via `ffmpeg` and transcribe to text |
| `POST` | `/api/coursemate/clear-chat` | Clear CourseMate conversation history while keeping indexed documents |
| `POST` | `/api/coursemate/reset` | Wipe ChromaDB persistence directory and reset catalog |
| `GET` | `/api/socratic/state` | Current subject, active question, hint level (0–4), messages & Pandas analytics |
| `POST` | `/api/socratic/subject` | Switch academic subject (`Math`, `Physics`, `History`, `Computer Science`, `General`) |
| `POST` | `/api/socratic/turn` | Submit a student reply (`chat`), request next hint (`hint`), or reveal (`reveal`) |
| `POST` | `/api/socratic/reset` | Reset active question while preserving session progress history |

---

## Environment Variables

Copy `.env.example` to `.env` for local development, or configure these in Render's **Environment** tab:

| Variable | Required | Default | Purpose |
| :--- | :---: | :---: | :--- |
| `GROQ_API_KEY` | Yes | — | Groq Whisper transcription & `openai/gpt-oss-120b` chat model |
| `GEMINI_API_KEY` | Yes | — | `gemini-3.1-flash-lite` chat model & `gemini-embedding-001` embeddings |
| `CHUNK_MINUTES` | No | `30` | MP3 chunk duration in minutes for MinuteMind |
| `TRANSCRIBE_WORKERS` | No | `3` | Concurrent worker threads for Groq Whisper chunk transcription |
| `WHISPER_MODEL` | No | `small` | Local `faster-whisper` model size (only if installed locally) |
| `EMBED_TOKENS_PER_MINUTE` | No | `24000` | Rolling 60s token budget under Gemini's 30k TPM free-tier limit |
| `LLM_TIMEOUT` | No | `60` | Fail-fast request timeout (seconds) before switching providers |
| `CORS_ORIGINS` | No | `*` | Allowed frontend origin(s), e.g. `https://student-tool-frontend.vercel.app` |
| `USER_AGENT` | No | `unified-ai-hub/1.0` | HTTP User-Agent used by `WebBaseLoader` when scraping URLs |

---

## Local Setup & Cloud Deployment

### 1. Run Locally
Ensure **Python 3.11+** and **`ffmpeg`** (`winget install Gyan.FFmpeg` on Windows / `brew install ffmpeg` on macOS) are installed:

```powershell
# 1. Create & activate virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install dependencies (if project is inside OneDrive and using uv, add --link-mode=copy)
pip install -r requirements.txt

# 3. Configure environment keys
Copy-Item .env.example .env
# Edit .env and paste GROQ_API_KEY and GEMINI_API_KEY

# 4. Start FastAPI server
uvicorn main:app --reload --port 8000
```

* **Single-port mode:** Open `http://localhost:8000` (FastAPI serves both API and `frontend/` pages).
* **Split frontend/backend dev mode:** Keep `uvicorn` on `:8000` and serve `frontend/` separately (`cd frontend && python -m http.server 3000`); `frontend/js/config.js` automatically points local requests to `http://127.0.0.1:8000`.
* **Interactive Swagger API Docs:** `http://localhost:8000/docs`

### 2. Production Deployment (Render + Vercel)
* **Backend (Render — Docker Runtime):** Deploy repository as a Docker Web Service using `Dockerfile` / `render.yaml` so `ffmpeg` is installed inside the container, and add `GROQ_API_KEY`, `GEMINI_API_KEY`, and `CORS_ORIGINS`.
* **Frontend (Vercel — Static Hosting):** Import the same repository on Vercel with **Root Directory** set to `frontend` and **Application Preset** set to `Other`, with `PRODUCTION_API_URL` in `frontend/js/config.js` pointing to your Render service URL.

See [DEPLOYMENT.md](DEPLOYMENT.md) for full step-by-step cloud deployment instructions and [CHANGES.md](CHANGES.md) for a plain-language summary of every architectural upgrade.
