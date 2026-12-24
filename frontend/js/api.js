/* Shared API client, session ID management, toast & safe markdown rendering */

(function () {
  const SESSION_KEY = "unified_ai_hub_session_id";

  function getSessionId() {
    let sid = localStorage.getItem(SESSION_KEY);
    if (!sid) {
      sid = (window.crypto && crypto.randomUUID)
        ? crypto.randomUUID()
        : "sess_" + Date.now() + "_" + Math.random().toString(36).slice(2, 10);
      localStorage.setItem(SESSION_KEY, sid);
    }
    return sid;
  }

  function apiUrl(path) {
    const base = (window.API_BASE_URL || "").replace(/\/+$/, "");
    return base + path;
  }

  async function apiFetch(path, options = {}) {
    const headers = Object.assign({}, options.headers || {}, {
      "X-Session-ID": getSessionId(),
    });
    const res = await fetch(apiUrl(path), Object.assign({}, options, { headers }));
    const contentType = res.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await res.json() : await res.text();
    if (!res.ok) {
      const msg = (data && data.detail) ? data.detail : (typeof data === "string" ? data : "Request failed");
      throw new Error(msg);
    }
    return data;
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function sanitizeContent(text) {
    let t = String(text ?? "").trim();
    t = t.replace(/^```[a-zA-Z]*\s*\n?/, "");
    t = t.replace(/\n?```\s*$/, "");
    t = t.replace(/<\/?div[^>]*>/gi, "").trim();
    const n = t.length;
    if (n > 1 && n % 2 === 0 && t.slice(0, n / 2) === t.slice(n / 2)) {
      t = t.slice(0, n / 2);
    }
    return t.trim();
  }

  function renderMarkdownSafe(text) {
    const safe = escapeHtml(sanitizeContent(text));
    if (!safe) return "—";

    const lines = safe.split(/\r?\n/);
    const out = [];
    let inList = false;

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (line.startsWith("* ") || line.startsWith("- ")) {
        if (!inList) {
          out.push("<ul>");
          inList = true;
        }
        out.push(`<li>${formatInline(line.slice(2).trim())}</li>`);
        continue;
      }
      if (inList) {
        out.push("</ul>");
        inList = false;
      }
      out.push(formatInline(line));
    }
    if (inList) out.push("</ul>");
    return out.join("<br>");
  }

  function formatInline(s) {
    return s
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
  }

  function showToast(message, type = "info") {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.remove();
    }, 4200);
  }

  window.HubAPI = {
    apiFetch,
    escapeHtml,
    sanitizeContent,
    renderMarkdownSafe,
    showToast,
  };
})();
