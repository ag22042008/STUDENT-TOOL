# 🌅 Unified AI Hub (Full-Stack FastAPI + HTML/CSS/JS)

Welcome to the **Unified AI Hub**! A full-stack study & productivity web app with a **FastAPI** backend and a **Warm Sunrise Editorial HTML/CSS/JS** frontend, combining three AI consoles:
1. **MinuteMind** — Video/meeting audio chunking, parallel Whisper transcription, summaries, action items, key decisions, open questions, and RAG chat.
2. **CourseMate-AI** — Grounded PDF & Web URL Q&A with Chroma vector storage, cited passages, microphone voice input, and Google TTS read-aloud.
3. **Socratic Tutor** — Escalating 0–4 Socratic hints, automatic topic classification, and Pandas-powered weak/strong topic analytics.

## 📁 Project Structure

```text
AI-StudentAssistant/
├── main.py                         # FastAPI server (API + static frontend)
├── backend/
│   ├── state.py                    # Per-session state & upload file cache
│   └── routes/
│       ├── minutemind.py           # /api/minutemind/*
│       ├── coursemate.py           # /api/coursemate/*
│       └── socratic.py             # /api/socratic/*
├── frontend/
│   ├── index.html                  # Warm Sunrise Editorial SPA
│   ├── css/styles.css              # Peach-to-cream, terracotta, sage & amber theme
│   └── js/                         # api.js, minutemind.js, coursemate.js, socratic.js, main.js
├── shared/                         # Framework-agnostic LLM fallback & batched embeddings
│   ├── llm.py
│   └── embeddings.py
├── minutemind/                     # MinuteMind core pipelines & audio/Whisper utils
├── coursemate/                     # CourseMate-AI vector store, Q&A & voice utils
├── socratic/                       # Socratic hint engine & Pandas progress aggregation
├── scripts/create_db.py            # Standalone Chroma seed script
├── Dockerfile                      # Production container (Python 3.11 + ffmpeg + uvicorn)
├── render.yaml                     # Render Blueprint for one-click deployment
├── DEPLOYMENT.md                   # Step-by-step local & cloud deployment guide
├── CHANGES.md                      # Plain-language guide to all upgrades
├── .env.example                    # Environment variable template
└── requirements.txt                # FastAPI & AI dependencies
```

## 🚀 Quick Start (Local)

1. **Copy the environment template** and add your API keys:
   ```bash
   cp .env.example .env
   ```
   Fill in `GROQ_API_KEY` and `GEMINI_API_KEY`.

2. **Install dependencies** (requires `ffmpeg` installed on your system):
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the full-stack server**:
   ```bash
   uvicorn main:app --reload --port 8000
   ```
   Open **http://localhost:8000** in your browser.

For cloud deployment instructions (**Render**, **Railway**, **Docker**, or **Vercel/Netlify + Render**), see [DEPLOYMENT.md](DEPLOYMENT.md).
