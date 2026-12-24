/* Frontend <-> FastAPI Backend Connection Configuration */

(function () {
  // Live FastAPI Backend on Render
  const PRODUCTION_API_URL = "https://student-tool-9sv9.onrender.com";

  const isLocalFile = window.location.protocol === "file:";
  const isLocalHost =
    window.location.hostname === "localhost" ||
    window.location.hostname === "127.0.0.1";

  if (isLocalFile || (isLocalHost && window.location.port !== "8000")) {
    // Local split dev (e.g. Live Server :5500 or python -m http.server :3000 -> local FastAPI :8000)
    window.API_BASE_URL = "http://127.0.0.1:8000";
  } else if (isLocalHost && window.location.port === "8000") {
    // Local direct FastAPI URL
    window.API_BASE_URL = "";
  } else {
    // Deployed Frontend (Vercel / Netlify) -> Deployed Render FastAPI Backend
    window.API_BASE_URL = PRODUCTION_API_URL.replace(/\/+$/, "");
  }
})();
