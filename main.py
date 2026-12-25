"""Unified AI Hub — FastAPI Backend + Static Frontend Server."""

import os

from dotenv import find_dotenv, load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

load_dotenv(find_dotenv(usecwd=True), override=True)
os.environ.setdefault("USER_AGENT", "unified-ai-hub/1.0")

from backend.routes.coursemate import router as coursemate_router  # noqa: E402
from backend.routes.minutemind import router as minutemind_router  # noqa: E402
from backend.routes.socratic import router as socratic_router  # noqa: E402

app = FastAPI(
    title="Unified AI Hub",
    description="MinuteMind, CourseMate-AI, and Socratic Tutor powered by FastAPI.",
    version="2.0.0",
)

# Allow CORS for optional split frontend hosting (e.g., Vercel / Netlify)
allowed_origins = [
    ("*" if o.strip() == "*" else o.strip().rstrip("/"))
    for o in os.getenv("CORS_ORIGINS", "*").split(",")
    if o.strip()
]
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(minutemind_router)
app.include_router(coursemate_router)
app.include_router(socratic_router)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "unified-ai-hub"}


FRONTEND_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend")

if os.path.isdir(FRONTEND_DIR):
    css_dir = os.path.join(FRONTEND_DIR, "css")
    js_dir = os.path.join(FRONTEND_DIR, "js")
    if os.path.isdir(css_dir):
        app.mount("/css", StaticFiles(directory=css_dir), name="css")
    if os.path.isdir(js_dir):
        app.mount("/js", StaticFiles(directory=js_dir), name="js")
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

    @app.api_route("/", methods=["GET", "HEAD"])
    def serve_index():
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))

    @app.get("/{page_name}.html")
    def serve_html_page(page_name: str):
        allowed = {"index", "minutemind", "coursemate", "socratic"}
        if page_name in allowed:
            target = os.path.join(FRONTEND_DIR, f"{page_name}.html")
            if os.path.isfile(target):
                return FileResponse(target)
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))
