/* Socratic Tutor Workspace Controller (Matches "4. Student tool workspace") */

(function () {
  const { apiFetch, syncStateWithWarmup, setWarmupBanner, escapeHtml, renderMarkdownSafe, showToast } = window.HubAPI;

  let scState = {
    subjects: ["Math", "Physics", "History", "Computer Science", "General"],
    current_subject: "General",
    messages: [],
    hint_level: 0,
    current_question: "",
    current_topic: "",
    completed: false,
    completion_message: "",
    history: [],
    progress: { total_attempted: 0, by_subject: {}, weak_areas: [], strong_areas: [] },
  };
  let isThinking = false;

  function stageCoralWaveHtml() {
    const heights = [10, 18, 28, 16, 34, 22, 14, 26, 18, 12];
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
    const container = document.getElementById("sidebar-socratic");
    if (!container || !scState) return;

    const subjects = scState.subjects || ["Math", "Physics", "History", "Computer Science", "General"];
    const progress = scState.progress || { total_attempted: 0, by_subject: {}, weak_areas: [], strong_areas: [] };

    let progressHtml = `<p class="sidebar-footnote" style="margin-top:0.2rem;">No questions attempted yet.</p>`;
    if (progress.total_attempted > 0) {
      const tablesHtml = Object.entries(progress.by_subject || {})
        .map(([sub, rows]) => {
          const trs = rows
            .map(
              (r) => `
              <tr>
                <td>${escapeHtml(r.topic)}</td>
                <td>${escapeHtml(r.hints_used)}</td>
                <td>${r.self_solved ? "Yes" : "No"}</td>
              </tr>`
            )
            .join("");
          return `
            <div style="font-weight:700; font-size:0.8rem; color:var(--cream-text); margin:0.55rem 0 0.25rem;">${escapeHtml(sub)}</div>
            <table class="progress-table">
              <thead><tr><th>Topic</th><th>Hints</th><th>Solved</th></tr></thead>
              <tbody>${trs}</tbody>
            </table>`;
        })
        .join("");

      const weakHtml = (progress.weak_areas || []).length
        ? `<div style="font-size:0.78rem; font-weight:700; color:var(--coral); margin-top:0.4rem;">Needs review</div>
           <ul class="area-list">${progress.weak_areas
             .map((w) => `<li>${escapeHtml(w.topic)} (${escapeHtml(w.subject)})</li>`)
             .join("")}</ul>`
        : "";

      const strongHtml = (progress.strong_areas || []).length
        ? `<div style="font-size:0.78rem; font-weight:700; color:var(--gold); margin-top:0.4rem;">Strong grip</div>
           <ul class="area-list">${progress.strong_areas
             .map((s) => `<li>${escapeHtml(s.topic)} (${escapeHtml(s.subject)})</li>`)
             .join("")}</ul>`
        : "";

      progressHtml = `
        <div style="font-size:0.8rem; color:var(--cream-muted); margin-bottom:0.5rem;">
          Attempted this session: <strong style="color:var(--cream-text);">${progress.total_attempted}</strong>
        </div>
        ${tablesHtml}
        ${weakHtml}
        ${strongHtml}
      `;
    }

    container.innerHTML = `
      <div class="field-group">
        <div class="field-label"><span>Subject</span></div>
        <select id="sc-subject-select" class="select">
          ${subjects
            .map((s) => `<option value="${escapeHtml(s)}" ${s === scState.current_subject ? "selected" : ""}>${escapeHtml(s)}</option>`)
            .join("")}
        </select>
      </div>

      <button id="sc-new-topic-btn" class="btn btn-secondary btn-block">Start new topic</button>

      <hr class="divider" />
      <div class="eyebrow">Your progress</div>
      ${progressHtml}
    `;

    document.getElementById("sc-subject-select").addEventListener("change", async (e) => {
      try {
        scState = await apiFetch("/api/socratic/subject", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ subject: e.target.value }),
        });
        renderSidebar();
        renderMain();
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    document.getElementById("sc-new-topic-btn").addEventListener("click", resetTopic);
  }

  function renderMain() {
    const panel = document.getElementById("panel-socratic");
    if (!panel || !scState) return;

    const topicPill = scState.current_topic
      ? `<span class="socratic-pill terracotta">Topic: ${escapeHtml(scState.current_topic)}</span>`
      : "";

    const metaPills = `
      <div class="socratic-meta-bar">
        <span class="socratic-pill amber">Subject: ${escapeHtml(scState.current_subject)}</span>
        <span class="socratic-pill sage">Levels 0 → 4</span>
        ${topicPill}
      </div>
    `;

    const hasMessages = (scState.messages || []).length > 0;

    const emptyIntro = !hasMessages
      ? `
        ${stageCoralWaveHtml()}
        <div class="stage-empty-title">No concept on the desk yet</div>
        <div class="stage-three-cols" style="margin-bottom:1.75rem;">
          <div class="stage-col-item">
            <div class="stage-col-title">Hints 0–3</div>
            <div class="stage-col-desc">Guiding questions without spoiling the answer.</div>
          </div>
          <div class="stage-col-item">
            <div class="stage-col-title">Reasoning</div>
            <div class="stage-col-desc">Explain the idea in your own words to advance.</div>
          </div>
          <div class="stage-col-item">
            <div class="stage-col-title">Recall</div>
            <div class="stage-col-desc">Tracks weak and strong topics automatically.</div>
          </div>
        </div>
      `
      : "";

    const progressBar =
      scState.current_question && !scState.completed
        ? `
        <div class="progress-wrap">
          <div class="progress-label">Hint Level ${scState.hint_level} of 4</div>
          <div class="progress-track">
            <div class="progress-fill" style="width:${(scState.hint_level / 4) * 100}%"></div>
          </div>
        </div>`
        : "";

    const messagesHtml = (scState.messages || [])
      .map((m) => {
        const isUser = m.role === "user";
        return `
          <div class="msg ${isUser ? "user" : "assistant"}">
            <div class="msg-label">${isUser ? "You" : "Socratic Tutor"}</div>
            <div class="bubble">${isUser ? escapeHtml(m.content) : renderMarkdownSafe(m.content)}</div>
          </div>`;
      })
      .join("");

    let controlsHtml = "";
    if (scState.completed) {
      controlsHtml = `
        <div class="success-banner">${escapeHtml(scState.completion_message)}</div>
        <button id="sc-ask-another-btn" class="btn btn-primary">Ask a new question</button>
      `;
    } else {
      const activeBtns = scState.current_question
        ? `
        <div class="btn-row" style="max-width:380px; margin-bottom:0.8rem;">
          <button id="sc-hint-btn" class="btn btn-primary" ${isThinking ? "disabled" : ""}>Give me a hint</button>
          <button id="sc-reveal-btn" class="btn btn-secondary" ${isThinking ? "disabled" : ""}>Reveal answer</button>
        </div>`
        : "";

      controlsHtml = `
        ${activeBtns}
        <form id="sc-chat-form" class="chat-bar">
          <input id="sc-chat-input" class="input" type="text" placeholder="Ask a question or reply to the hint..." ${isThinking ? "disabled" : ""} />
          <button id="sc-send-btn" class="btn btn-primary" type="submit" ${isThinking ? "disabled" : ""}>
            ${isThinking ? "Thinking…" : "Send"}
          </button>
        </form>
      `;
    }

    panel.innerHTML = `
      ${metaPills}
      ${emptyIntro}
      ${progressBar}
      ${messagesHtml ? `<div id="sc-chat-log" class="chat-log">${messagesHtml}</div>` : ""}
      ${controlsHtml}
    `;

    const askAnother = document.getElementById("sc-ask-another-btn");
    if (askAnother) askAnother.addEventListener("click", resetTopic);

    const hintBtn = document.getElementById("sc-hint-btn");
    if (hintBtn) hintBtn.addEventListener("click", () => sendTurn("hint", ""));

    const revealBtn = document.getElementById("sc-reveal-btn");
    if (revealBtn) revealBtn.addEventListener("click", () => sendTurn("reveal", ""));

    const form = document.getElementById("sc-chat-form");
    if (form) {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        const msg = (document.getElementById("sc-chat-input").value || "").trim();
        if (msg) sendTurn("chat", msg);
      });
    }

    const log = document.getElementById("sc-chat-log");
    if (log) log.scrollTop = log.scrollHeight;
  }

  async function sendTurn(action, message) {
    if (isThinking) return;
    isThinking = true;
    renderMain();

    try {
      scState = await apiFetch("/api/socratic/turn", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, message }),
      });
      isThinking = false;
      renderSidebar();
      renderMain();
    } catch (err) {
      isThinking = false;
      showToast(err.message, "error");
      renderMain();
    }
  }

  async function resetTopic() {
    try {
      scState = await apiFetch("/api/socratic/reset", { method: "POST" });
      renderSidebar();
      renderMain();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function initSocratic() {
    // Render UI in 0ms immediately before waiting for cloud backend
    renderSidebar();
    renderMain();

    try {
      scState = await syncStateWithWarmup("/api/socratic/state", setWarmupBanner);
      renderSidebar();
      renderMain();
    } catch (err) {
      showToast("Backend still waking up — try your action in a few seconds.", "warn");
    }
  }

  window.SocraticConsole = { init: initSocratic };
})();
