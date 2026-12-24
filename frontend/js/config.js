/* Frontend <-> FastAPI Backend Connection Configuration */

(function () {
  // For separate frontend hosting (Vercel / Netlify / GitHub Pages):
  // Paste your deployed FastAPI Render URL here, e.g. "https://student-tool-api.onrender.com"
  const PRODUCTION_API_URL = "";

  const isLocalFile = window.location.protocol === "file:";
  const isLocalHost =
    window.location.hostname === "localhost" ||
    window.location.hostname === "127.0.0.1";

  if (PRODUCTION_API_URL) {
    window.API_BASE_URL = PRODUCTION_API_URL.replace(/\/+$/, "");
  } else if (isLocalFile || (isLocalHost && window.location.port !== "8000")) {
    // Running frontend on its own dev server (e.g. VS Code Live Server :5500 or python -m http.server :3000)
    window.API_BASE_URL = "http://127.0.0.1:8000";
  } else {
    // Same-origin fallback if opened directly via FastAPI
    window.API_BASE_URL = "";
  }
})();
