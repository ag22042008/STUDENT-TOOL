/* MinuteMind Console UI Controller */

(function () {
  const { apiFetch, escapeHtml, sanitizeContent, renderMarkdownSafe, showToast } = window.HubAPI;

  let mmState = null;
  let selectedFile = null;
  let pollTimer = null;

  function heroWaveformHtml(n = 26) {
    // Deterministic heights mirroring the original Random(7) look
    const heights = [42, 68, 85, 34, 72, 58, 89, 46, 63, 77, 30, 81, 52, 66, 40, 88, 60, 49, 75, 35, 84, 55, 70, 44, 79, 50];
    let bars = "";
    for (let i = 0; i < n; i++) {
      const h = heights[i % heights.length];
      const delay = ((i * 0.13) % 1.3).toFixed(2);
      const dur = (0.95 + ((i * 0.17) % 0.65)).toFixed(2);
      bars += `<span class="hbar" style="--h:${h}%; animation-delay:${delay}s; animation-duration:${dur}s;"></span>`;
    }
    return `<div class="hero-wave">${bars}</div>`;
  }

  function miniWaveHtml(status) {
    const heights = status === "done" ? [40, 70, 55, 85] : status === "active" ? [35, 75, 45, 85] : [20, 20, 20, 20];
    return `<div class="mini-wave">${heights
      .map((h) => `<span class="mbar ${status}" style="height:${h}%"></span>`)
      .join("")}</div>`;
  }

  function renderSidebar() {
    const container = document.getElementById("sidebar-minutemind");
    if (!container || !mmState) return;

    const steps = mmState.steps || [
      { num: "01", label: "Capture audio" },
      { num: "02", label: "Transcribe speech" },
      { num: "03", label: "Name session" },
      { num: "04", label: "Summarize" },
      { num: "05", label: "Extract insights" },
      { num: "06", label: "Index for chat" },
    ];

    const fileLabel = selectedFile
      ? `${escapeHtml(selectedFile.name)} (${(selectedFile.size / (1024 * 1024)).toFixed(1)} MB)`
      : "Drop audio or video here";

    const chainHtml = steps
      .map((s, idx) => {
        const stepNum = idx + 1;
        let status = "pending";
        if (mmState.processed) status = "done";
        else if (mmState.is_running) {
          if (stepNum < mmState.step_index) status = "done";
          else if (stepNum === mmState.step_index) status = "active";
        }
        return `
          <div class="chain-row">
            <span class="chain-num">${escapeHtml(s.num)}</span>
            <span class="chain-label ${status === "pending" ? "pending" : ""}">${escapeHtml(s.label)}</span>
            ${miniWaveHtml(status)}
          </div>
        `;
      })
      .join("");

    container.innerHTML = `
      <div class="eyebrow">Audio → Insight</div>
      <div class="brand-mark">MinuteMind</div>
      <div class="brand-sub">Meeting intelligence console</div>
      <hr class="divider" />

      <div class="mm-note-box">
        <strong>ℹ️ How to transcribe YouTube videos</strong><br/>
        YouTube blocks direct URL downloads on cloud hosts. Download locally using <b>yt-dlp</b> first, then upload below.
      </div>

      <input id="mm-file-input" type="file" accept=".mp3,.wav,.m4a,.mp4,.mov,.mkv" hidden />
      <div id="mm-dropzone" class="dropzone">
        <div class="dropzone-title">${fileLabel}</div>
        <div class="dropzone-sub">MP3, WAV, M4A, MP4, MOV, MKV</div>
      </div>

      <button id="mm-analyze-btn" class="btn btn-primary btn-block" ${!selectedFile || mmState.is_running ? "disabled" : ""}>
        ${mmState.is_running ? "⏳ Running signal chain…" : "▸ Analyze Video"}
      </button>
      <div style="height:0.5rem;"></div>
      <button id="mm-reset-btn" class="btn btn-secondary btn-block">Reset Console</button>

      <hr class="divider" />
      <div class="eyebrow sage">Signal chain</div>
      ${chainHtml}
    `;

    const fileInput = document.getElementById("mm-file-input");
    const dropzone = document.getElementById("mm-dropzone");

    dropzone.addEventListener("click", () => fileInput.click());
    dropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      if (e.dataTransfer.files && e.dataTransfer.files[0]) {
        selectedFile = e.dataTransfer.files[0];
        renderSidebar();
      }
    });

    fileInput.addEventListener("change", () => {
      if (fileInput.files && fileInput.files[0]) {
        selectedFile = fileInput.files[0];
        renderSidebar();
      }
    });

    document.getElementById("mm-analyze-btn").addEventListener("click", startAnalyze);
    document.getElementById("mm-reset-btn").addEventListener("click", resetConsole);
  }

  function renderMain() {
    const panel = document.getElementById("panel-minutemind");
    if (!panel || !mmState) return;

    const hero = `
      <div class="hero-banner">
        <div class="eyebrow terracotta">Signal from your meetings</div>
        <div class="hero-title">Minute<span>Mind</span></div>
        ${heroWaveformHtml()}
        <div class="hero-tagline">Turns any meeting recording into instant summaries, key decisions, action items, and a grounded Q&amp;A assistant.</div>
      </div>
    `;

    let body = "";
    if (mmState.is_running) {
      body = `
        <div class="status-banner">
          <div class="spinner"></div>
          <div>
            <strong>Running the signal chain…</strong>
            <div style="font-size:0.86rem; color:var(--cocoa); margin-top:0.15rem;">
              ${escapeHtml(mmState.step_message || "Processing…")}
            </div>
          </div>
        </div>
      `;
    } else if (mmState.error) {
      body = `
        <div class="channel" style="border-left:4px solid var(--terracotta);">
          <div class="channel-tag">Pipeline Error</div>
          <div class="channel-body">${escapeHtml(mmState.error)}</div>
        </div>
      `;
    } else if (!mmState.processed) {
      body = `
        <div class="empty-panel">
          <div class="brand-mark" style="font-size:1.35rem; margin-bottom:0.4rem;">Nothing to play back yet</div>
          <div style="max-width:440px; margin:0 auto; font-size:0.9rem;">
            Drop an audio or video recording into the console on the left, then hit <b>Analyze Video</b>.
          </div>
        </div>
      `;
    } else {
      const chatRows = (mmState.chat_history || [])
        .map((m) => {
          const isUser = m.role === "user";
          const label = isUser ? "You" : "MinuteMind";
          const content = isUser ? escapeHtml(m.content).replace(/\n/g, "<br>") : renderMarkdownSafe(m.content);
          return `
            <div class="msg ${isUser ? "user" : "assistant"}">
              <div class="msg-label">${label}</div>
              <div class="bubble">${content}</div>
            </div>
          `;
        })
        .join("");

      body = `
        <div class="channel-tag">Session</div>
        <div class="channel-title">${escapeHtml(sanitizeContent(mmState.title))}</div>

        <div class="channel">
          <div class="channel-tag">CH.01 — SUMMARY</div>
          <div class="channel-body">${renderMarkdownSafe(mmState.summary)}</div>
        </div>

        <div class="grid-3">
          <div class="channel accent-amber">
            <div class="channel-tag">CH.02 — ACTION ITEMS</div>
            <div class="channel-body">${renderMarkdownSafe(mmState.action_items)}</div>
          </div>
          <div class="channel accent-sage">
            <div class="channel-tag">CH.03 — KEY DECISIONS</div>
            <div class="channel-body">${renderMarkdownSafe(mmState.key_decisions)}</div>
          </div>
          <div class="channel">
            <div class="channel-tag">CH.04 — OPEN QUESTIONS</div>
            <div class="channel-body">${renderMarkdownSafe(mmState.open_questions)}</div>
          </div>
        </div>

        <details class="editorial-expander">
          <summary>CH.05 — TRANSCRIPT</summary>
          <div class="channel-body mono" style="max-height:340px; overflow-y:auto; white-space:pre-wrap; margin-top:0.75rem;">
            ${escapeHtml(sanitizeContent(mmState.transcript))}
          </div>
        </details>

        <hr class="divider" />
        <div class="channel-tag" style="color:var(--sage);"><span class="led"></span>CH.06 — ASK MINUTEMIND</div>

        ${chatRows ? `<div id="mm-chat-log" class="chat-log">${chatRows}</div>` : ""}

        <form id="mm-chat-form" class="chat-bar">
          <input id="mm-chat-input" class="input" type="text" placeholder="Ask something about this meeting..." />
          <button id="mm-send-btn" class="btn btn-primary" type="submit">Send</button>
        </form>
      `;
    }

    panel.innerHTML = hero + body;

    const chatForm = document.getElementById("mm-chat-form");
    if (chatForm) {
      chatForm.addEventListener("submit", sendChat);
      const log = document.getElementById("mm-chat-log");
      if (log) log.scrollTop = log.scrollHeight;
    }
  }

  async function startAnalyze() {
    if (!selectedFile) return;
    try {
      const fd = new FormData();
      fd.append("file", selectedFile);
      const res = await apiFetch("/api/minutemind/analyze", { method: "POST", body: fd });
      mmState = res.state;
      renderSidebar();
      renderMain();
      startPolling();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function startPolling() {
    stopPolling();
    pollTimer = setInterval(async () => {
      try {
        mmState = await apiFetch("/api/minutemind/state");
        renderSidebar();
        renderMain();
        if (!mmState.is_running) {
          stopPolling();
          if (mmState.processed) showToast("Signal locked. Meeting decoded.");
          if (mmState.error) showToast(mmState.error, "error");
        }
      } catch (err) {
        stopPolling();
      }
    }, 1500);
  }

  function stopPolling() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  async function sendChat(e) {
    e.preventDefault();
    const input = document.getElementById("mm-chat-input");
    const btn = document.getElementById("mm-send-btn");
    const question = (input.value || "").trim();
    if (!question) return;

    input.disabled = true;
    btn.disabled = true;
    btn.textContent = "Retrieving…";
    try {
      const res = await apiFetch("/api/minutemind/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      mmState.chat_history = res.chat_history;
      renderMain();
    } catch (err) {
      showToast(err.message, "error");
      input.disabled = false;
      btn.disabled = false;
      btn.textContent = "Send";
    }
  }

  async function resetConsole() {
    stopPolling();
    selectedFile = null;
    try {
      mmState = await apiFetch("/api/minutemind/reset", { method: "POST" });
      renderSidebar();
      renderMain();
      showToast("MinuteMind console reset.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function initMinuteMind() {
    try {
      mmState = await apiFetch("/api/minutemind/state");
      renderSidebar();
      renderMain();
      if (mmState.is_running) startPolling();
    } catch (err) {
      showToast("Failed to load MinuteMind: " + err.message, "error");
    }
  }

  window.MinuteMindConsole = { init: initMinuteMind };
})();
