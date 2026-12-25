/* Shared API client, cold-start retry, session ID, toast & safe markdown rendering */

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

  /**
   * Non-blocking state sync with automatic retry when Render free-tier is waking up.
   */
  async function syncStateWithWarmup(path, onWarming) {
    let slowTimer = setTimeout(() => {
      if (onWarming) onWarming(true);
    }, 1400);

    const maxAttempts = 4;
    let lastErr = null;
    try {
      for (let attempt = 1; attempt <= maxAttempts; attempt++) {
        try {
          const data = await apiFetch(path);
          clearTimeout(slowTimer);
          if (onWarming) onWarming(false);
          return data;
        } catch (err) {
          lastErr = err;
          if (attempt < maxAttempts) {
            if (onWarming) onWarming(true);
            await new Promise((r) => setTimeout(r, 2500));
          }
        }
      }
      throw lastErr;
    } finally {
      clearTimeout(slowTimer);
      if (onWarming) onWarming(false);
    }
  }

  function setWarmupBanner(isWarming) {
    let banner = document.getElementById("cloud-warmup-pill");
    if (!isWarming) {
      if (banner) banner.remove();
      return;
    }
    if (!banner) {
      banner = document.createElement("div");
      banner.id = "cloud-warmup-pill";
      banner.className = "toast warn";
      banner.style.position = "fixed";
      banner.style.top = "1rem";
      banner.style.right = "1.25rem";
      banner.style.zIndex = "130";
      banner.textContent = "Waking up cloud backend (Render free tier)… UI is ready.";
      document.body.appendChild(banner);
    }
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
    syncStateWithWarmup,
    setWarmupBanner,
    escapeHtml,
    sanitizeContent,
    renderMarkdownSafe,
    showToast,
  };
})();
