/* CourseMate Workspace Controller (Matches "4. Student tool workspace") */

(function () {
  const { apiFetch, syncStateWithWarmup, setWarmupBanner, escapeHtml, renderMarkdownSafe, showToast } = window.HubAPI;

  let cmState = {
    has_vectorstore: false,
    processed_files: [],
    messages: [],
    suggested_questions: [
      "Summarize this document.",
      "What are the key takeaways?",
      "Explain the main topic simply.",
      "List the most important points.",
      "What questions does this raise?",
      "Are there any limitations or gaps?",
      "Give me a quick overview.",
      "Explain like I'm new to this.",
      "What should I remember most?",
    ],
    model_name: "openai/gpt-oss-120b",
    persist_dir: "chroma_db",
    voice_mode_labels: {
      auto: "Auto-detect",
      indian_english: "Indian English",
      hindi: "Hindi",
    },
  };
  let selectedPdfs = [];
  let activeSourceTab = "pdf";
  let isQuerying = false;
  let isRecording = false;
  let mediaRecorder = null;
  let audioChunks = [];

  const settings = {
    chunk_size: 1000,
    chunk_overlap: 200,
    temperature: 0.2,
    voice_answers: false,
    voice_mode: "auto",
    k: 10,
    fetch_k: 100,
    lambda_mult: 0.5,
  };

  function stageCoralWaveHtml() {
    const heights = [12, 24, 16, 32, 14, 28, 20, 34, 14, 20, 12];
    return `
      <div class="stage-empty-wave-row" aria-hidden="true">
        <div class="stage-coral-bars">
          ${heights.map((h) => `<span style="height:${h}px"></span>`).join("")}
        </div>
        <div class="stage-wave-rule"></div>
      </div>
    `;
  }

  function renderSidebar() {
    const container = document.getElementById("sidebar-coursemate");
    if (!container || !cmState) return;

    const catalogHtml = (cmState.processed_files || [])
      .map((f, i) => {
        const tag = f.type === "url" ? "URL" : "PDF";
        return `
          <div class="idx-card">
            <span class="idx-card-stamp">indexed</span>
            <span class="idx-card-num">${String(i + 1).padStart(3, "0")} · ${tag}</span>
            <div class="idx-card-name">${escapeHtml(f.name)}</div>
            <div class="idx-card-meta">${f.chunks} passages</div>
          </div>
        `;
      })
      .join("");

    const pdfChips = selectedPdfs
      .map((f) => `<div class="file-chip"><span>${escapeHtml(f.name)}</span><span class="mono">${(f.size / 1024).toFixed(0)} KB</span></div>`)
      .join("");

    const voiceLabels = cmState.voice_mode_labels || {
      auto: "Auto-detect",
      indian_english: "Indian English",
      hindi: "Hindi",
    };

    container.innerHTML = `
      <div class="tab-strip">
        <button class="tab-btn ${activeSourceTab === "pdf" ? "active" : ""}" data-tab="pdf">PDF Files</button>
        <button class="tab-btn ${activeSourceTab === "url" ? "active" : ""}" data-tab="url">Web URLs</button>
      </div>

      <div class="tab-pane ${activeSourceTab === "pdf" ? "active" : ""}" id="cm-tab-pdf">
        <input id="cm-pdf-input" type="file" accept=".pdf" multiple hidden />
        <div id="cm-pdf-dropzone" class="dropzone">
          <div class="dropzone-title">${selectedPdfs.length ? `${selectedPdfs.length} PDF(s) queued` : "Drop course PDF(s)"}</div>
          <div class="dropzone-sub">Click or drag &amp; drop</div>
        </div>
        ${pdfChips ? `<div class="file-chip-list">${pdfChips}</div>` : ""}
      </div>

      <div class="tab-pane ${activeSourceTab === "url" ? "active" : ""}" id="cm-tab-url">
        <textarea id="cm-url-input" class="textarea" placeholder="One URL per line&#10;https://..."></textarea>
        <div style="height:0.55rem;"></div>
      </div>

      <div class="btn-row" style="margin-bottom:0.7rem;">
        <div class="field-group" style="margin:0;">
          <div class="field-label"><span>Chunk size</span></div>
          <input id="cm-chunk-size" class="input" type="number" min="200" max="4000" step="100" value="${settings.chunk_size}" />
        </div>
        <div class="field-group" style="margin:0;">
          <div class="field-label"><span>Overlap</span></div>
          <input id="cm-chunk-overlap" class="input" type="number" min="0" max="1000" step="50" value="${settings.chunk_overlap}" />
        </div>
      </div>

      <button id="cm-index-btn" class="btn btn-primary btn-block">Index documents</button>

      ${catalogHtml ? `<div style="margin-top:1rem;"><div class="eyebrow">Catalog</div>${catalogHtml}</div>` : ""}

      <hr class="divider" />
      <div class="eyebrow">Analysis settings</div>
      <div class="idx-tag">Model: ${escapeHtml(cmState.model_name || "openai/gpt-oss-120b")}</div>

      <div class="field-group">
        <div class="field-label"><span>Temperature</span><span id="cm-temp-val">${settings.temperature.toFixed(2)}</span></div>
        <input id="cm-temp" type="range" min="0" max="1" step="0.05" value="${settings.temperature}" />
      </div>

      <label class="checkbox-row">
        <input id="cm-voice-toggle" type="checkbox" ${settings.voice_answers ? "checked" : ""} />
        <span>Read answers aloud</span>
      </label>

      ${
        settings.voice_answers
          ? `
        <div class="field-group">
          <div class="field-label"><span>Voice style</span></div>
          <select id="cm-voice-mode" class="select">
            ${Object.entries(voiceLabels)
              .map(([k, lbl]) => `<option value="${k}" ${settings.voice_mode === k ? "selected" : ""}>${escapeHtml(lbl)}</option>`)
              .join("")}
          </select>
        </div>`
          : ""
      }

      <div class="field-group">
        <div class="field-label"><span>Chunks returned (k)</span><span id="cm-k-val">${settings.k}</span></div>
        <input id="cm-k" type="range" min="1" max="30" step="1" value="${settings.k}" />
      </div>

      <div class="field-group">
        <div class="field-label"><span>Candidates (fetch_k)</span><span id="cm-fk-val">${settings.fetch_k}</span></div>
        <input id="cm-fk" type="range" min="10" max="200" step="10" value="${settings.fetch_k}" />
      </div>

      <div class="field-group">
        <div class="field-label"><span>Relevance ↔ Diversity</span><span id="cm-lm-val">${settings.lambda_mult.toFixed(2)}</span></div>
        <input id="cm-lm" type="range" min="0" max="1" step="0.05" value="${settings.lambda_mult}" />
      </div>

      <div class="btn-row" style="margin-top:0.45rem;">
        <button id="cm-reset-btn" class="btn btn-secondary">Reset</button>
        <button id="cm-clear-btn" class="btn btn-secondary">Clear Chat</button>
      </div>
    `;

    container.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeSourceTab = btn.dataset.tab;
        renderSidebar();
      });
    });

    const pdfInput = document.getElementById("cm-pdf-input");
    const pdfDrop = document.getElementById("cm-pdf-dropzone");
    pdfDrop.addEventListener("click", () => pdfInput.click());
    pdfDrop.addEventListener("dragover", (e) => {
      e.preventDefault();
      pdfDrop.classList.add("dragover");
    });
    pdfDrop.addEventListener("dragleave", () => pdfDrop.classList.remove("dragover"));
    pdfDrop.addEventListener("drop", (e) => {
      e.preventDefault();
      pdfDrop.classList.remove("dragover");
      if (e.dataTransfer.files && e.dataTransfer.files.length) {
        selectedPdfs = Array.from(e.dataTransfer.files);
        renderSidebar();
      }
    });
    pdfInput.addEventListener("change", () => {
      if (pdfInput.files && pdfInput.files.length) {
        selectedPdfs = Array.from(pdfInput.files);
        renderSidebar();
      }
    });

    document.getElementById("cm-chunk-size").addEventListener("change", (e) => {
      settings.chunk_size = Number(e.target.value) || 1000;
    });
    document.getElementById("cm-chunk-overlap").addEventListener("change", (e) => {
      settings.chunk_overlap = Number(e.target.value) || 200;
    });

    document.getElementById("cm-temp").addEventListener("input", (e) => {
      settings.temperature = Number(e.target.value);
      document.getElementById("cm-temp-val").textContent = settings.temperature.toFixed(2);
    });
    document.getElementById("cm-k").addEventListener("input", (e) => {
      settings.k = Number(e.target.value);
      document.getElementById("cm-k-val").textContent = settings.k;
    });
    document.getElementById("cm-fk").addEventListener("input", (e) => {
      settings.fetch_k = Number(e.target.value);
      document.getElementById("cm-fk-val").textContent = settings.fetch_k;
    });
    document.getElementById("cm-lm").addEventListener("input", (e) => {
      settings.lambda_mult = Number(e.target.value);
      document.getElementById("cm-lm-val").textContent = settings.lambda_mult.toFixed(2);
    });

    document.getElementById("cm-voice-toggle").addEventListener("change", (e) => {
      settings.voice_answers = e.target.checked;
      renderSidebar();
    });
    const vmSel = document.getElementById("cm-voice-mode");
    if (vmSel) {
      vmSel.addEventListener("change", (e) => {
        settings.voice_mode = e.target.value;
      });
    }

    document.getElementById("cm-index-btn").addEventListener("click", indexDocuments);
    document.getElementById("cm-reset-btn").addEventListener("click", resetArchive);
    document.getElementById("cm-clear-btn").addEventListener("click", clearChat);
  }

  function renderMain(latestAudioB64 = null) {
    const panel = document.getElementById("panel-coursemate");
    if (!panel || !cmState) return;

    const files = cmState.processed_files || [];
    const pdfCount = files.filter((f) => f.type !== "url").length;
    const urlCount = files.filter((f) => f.type === "url").length;
    const chunkCount = files.reduce((acc, f) => acc + (f.chunks || 0), 0);

    const statsHtml = files.length
      ? `
      <div class="idx-stats">
        <div class="idx-stat"><div class="idx-stat-num">${pdfCount}</div><div class="idx-stat-label">PDFs</div></div>
        <div class="idx-stat"><div class="idx-stat-num">${urlCount}</div><div class="idx-stat-label">URLs</div></div>
        <div class="idx-stat"><div class="idx-stat-num">${chunkCount}</div><div class="idx-stat-label">Indexed Passages</div></div>
      </div>`
      : "";

    if (!cmState.has_vectorstore) {
      panel.innerHTML = `
        ${stageCoralWaveHtml()}
        <div class="stage-empty-title">No course files indexed yet</div>
        <div class="stage-three-cols">
          <div class="stage-col-item">
            <div class="stage-col-title">Sources</div>
            <div class="stage-col-desc">Drop PDFs or paste web links on the left.</div>
          </div>
          <div class="stage-col-item">
            <div class="stage-col-title">Citations</div>
            <div class="stage-col-desc">Every answer points to the exact passage.</div>
          </div>
          <div class="stage-col-item">
            <div class="stage-col-title">Voice</div>
            <div class="stage-col-desc">Ask with your microphone or listen back aloud.</div>
          </div>
        </div>
      `;
      return;
    }

    const suggestions = (cmState.suggested_questions || [])
      .map(
        (q) => `<button type="button" class="btn btn-secondary cm-suggest-btn" data-q="${escapeHtml(q)}">${escapeHtml(q)}</button>`
      )
      .join("");

    const messagesHtml = (cmState.messages || [])
      .map((m) => {
        const isUser = m.role === "user";
        const sourcesHtml = m.sources && m.sources.length
          ? `<div class="cm-sources">Sources: ${escapeHtml(m.sources.join(", "))}</div>`
          : "";
        const passagesHtml = m.passages && m.passages.length
          ? `
            <details class="editorial-expander" style="margin-top:0.6rem; margin-bottom:0;">
              <summary>View source passages (${m.passages.length})</summary>
              ${m.passages
                .map(
                  (p) => `
                <div class="passage-card">
                  <strong>${escapeHtml(p.label)}</strong><br/>${escapeHtml(p.text)}
                </div>`
                )
                .join("")}
            </details>`
          : "";

        return `
          <div class="msg ${isUser ? "user" : "assistant"}">
            <div class="msg-label">${isUser ? "You" : "CourseMate"}</div>
            <div class="bubble">
              ${isUser ? escapeHtml(m.content) : renderMarkdownSafe(m.content)}
              ${sourcesHtml}
              ${passagesHtml}
            </div>
          </div>`;
      })
      .join("");

    panel.innerHTML = `
      ${statsHtml}
      <details class="editorial-expander" ${!(cmState.messages || []).length ? "open" : ""}>
        <summary>Suggested questions</summary>
        <div class="suggest-grid">${suggestions}</div>
      </details>

      ${messagesHtml ? `<div id="cm-chat-log" class="chat-log">${messagesHtml}</div>` : ""}

      ${
        latestAudioB64
          ? `<div style="margin-bottom:0.8rem;"><audio controls autoplay src="data:audio/mp3;base64,${latestAudioB64}" style="width:100%;"></audio></div>`
          : ""
      }

      <div class="voice-bar">
        <button id="cm-mic-btn" type="button" class="btn ${isRecording ? "btn-recording" : "btn-secondary"}">
          ${isRecording ? "⏹ Stop Voice Query" : "🎤 Query by voice"}
        </button>
        <span style="font-size:0.8rem; color:var(--ink-muted);">Speak your question and click stop to transcribe &amp; ask.</span>
      </div>

      <form id="cm-chat-form" class="chat-bar">
        <input id="cm-chat-input" class="input" type="text" placeholder="Ask something about your indexed documents..." ${isQuerying ? "disabled" : ""} />
        <button id="cm-send-btn" class="btn btn-primary" type="submit" ${isQuerying ? "disabled" : ""}>
          ${isQuerying ? "Turning pages…" : "Ask"}
        </button>
      </form>
    `;

    panel.querySelectorAll(".cm-suggest-btn").forEach((btn) => {
      btn.addEventListener("click", () => askCourseMate(btn.dataset.q));
    });

    const micBtn = document.getElementById("cm-mic-btn");
    if (micBtn) micBtn.addEventListener("click", toggleMic);

    const form = document.getElementById("cm-chat-form");
    if (form) {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        const q = (document.getElementById("cm-chat-input").value || "").trim();
        if (q) askCourseMate(q);
      });
    }

    const log = document.getElementById("cm-chat-log");
    if (log) log.scrollTop = log.scrollHeight;
  }

  async function indexDocuments() {
    const urlText = (document.getElementById("cm-url-input")?.value || "").trim();
    const urls = urlText.split(/\r?\n/).map((u) => u.trim()).filter(Boolean);
    if (!selectedPdfs.length && !urls.length) {
      showToast("Please add a PDF or a URL first.", "warn");
      return;
    }

    const btn = document.getElementById("cm-index-btn");
    btn.disabled = true;
    btn.textContent = "Reading & Indexing…";

    try {
      const fd = new FormData();
      selectedPdfs.forEach((f) => fd.append("files", f));
      fd.append("urls_json", JSON.stringify(urls));
      fd.append("chunk_size", String(settings.chunk_size));
      fd.append("chunk_overlap", String(settings.chunk_overlap));

      const res = await apiFetch("/api/coursemate/index", { method: "POST", body: fd });
      cmState.has_vectorstore = res.has_vectorstore;
      cmState.processed_files = res.processed_files;
      selectedPdfs = [];

      if (res.added && res.added.length) {
        showToast(`Indexed ${res.added.length} item(s).`);
      }
      if (res.skipped && res.skipped.length) {
        res.skipped.forEach((s) => showToast(`${s.name}: ${s.reason}`, "error"));
      }
      renderSidebar();
      renderMain();
    } catch (err) {
      showToast(err.message, "error");
      btn.disabled = false;
      btn.textContent = "Index documents";
    }
  }

  async function askCourseMate(query) {
    if (!query || isQuerying) return;
    isQuerying = true;
    renderMain();

    try {
      const res = await apiFetch("/api/coursemate/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query,
          k: settings.k,
          fetch_k: settings.fetch_k,
          lambda_mult: settings.lambda_mult,
          temperature: settings.temperature,
          voice_answers: settings.voice_answers,
          voice_mode: settings.voice_mode,
        }),
      });
      cmState.messages = res.messages;
      isQuerying = false;
      renderMain(res.audio_base64 || null);
    } catch (err) {
      isQuerying = false;
      showToast(err.message, "error");
      renderMain();
    }
  }

  async function toggleMic() {
    if (!isRecording) {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        showToast("Microphone access is not supported in this browser.", "error");
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        audioChunks = [];
        mediaRecorder = new MediaRecorder(stream);
        mediaRecorder.ondataavailable = (e) => {
          if (e.data && e.data.size > 0) audioChunks.push(e.data);
        };
        mediaRecorder.onstop = async () => {
          stream.getTracks().forEach((t) => t.stop());
          const blob = new Blob(audioChunks, { type: mediaRecorder.mimeType || "audio/webm" });
          const fd = new FormData();
          fd.append("audio", blob, "voice_query.webm");
          try {
            showToast("Transcribing voice query…");
            const res = await apiFetch("/api/coursemate/voice-transcribe", { method: "POST", body: fd });
            if (res.transcript) {
              await askCourseMate(res.transcript);
            } else {
              showToast(res.warning || "Could not recognize speech.", "warn");
            }
          } catch (err) {
            showToast("Voice transcription error: " + err.message, "error");
          }
        };
        mediaRecorder.start();
        isRecording = true;
        renderMain();
      } catch (err) {
        showToast("Microphone permission denied: " + err.message, "error");
      }
    } else {
      isRecording = false;
      if (mediaRecorder && mediaRecorder.state !== "inactive") {
        mediaRecorder.stop();
      }
      renderMain();
    }
  }

  async function clearChat() {
    try {
      await apiFetch("/api/coursemate/clear-chat", { method: "POST" });
      cmState.messages = [];
      renderMain();
      showToast("Chat cleared.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function resetArchive() {
    try {
      const res = await apiFetch("/api/coursemate/reset", { method: "POST" });
      cmState.has_vectorstore = res.has_vectorstore;
      cmState.processed_files = res.processed_files;
      cmState.messages = res.messages;
      renderSidebar();
      renderMain();
      showToast("CourseMate archive reset.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function initCourseMate() {
    // Render UI in 0ms immediately before waiting for cloud backend
    renderSidebar();
    renderMain();

    try {
      cmState = await syncStateWithWarmup("/api/coursemate/state", setWarmupBanner);
      renderSidebar();
      renderMain();
    } catch (err) {
      showToast("Backend still waking up — try your action in a few seconds.", "warn");
    }
  }

  window.CourseMateConsole = { init: initCourseMate };
})();
