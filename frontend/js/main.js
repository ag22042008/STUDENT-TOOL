/* Top-level editorial studio router & smooth scroll controller */

(function () {
  const CONSOLES = ["minutemind", "coursemate", "socratic"];
  const ROOM_TITLES = {
    minutemind: "01 / MinuteMind",
    coursemate: "02 / CourseMate-AI",
    socratic: "03 / Socratic Tutor",
  };
  const initialized = new Set();

  function activateConsole(name, scrollToStudio = false) {
    if (!CONSOLES.includes(name)) name = "minutemind";

    // Sync workspace tab pills
    document.querySelectorAll(".nav-pill").forEach((btn) => {
      const active = btn.dataset.console === name;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });

    // Sync editorial room cards (01 / 02 / 03)
    document.querySelectorAll(".room-card").forEach((card) => {
      card.classList.toggle("active", card.dataset.room === name);
    });

    // Update live studio header indicator
    const indicator = document.getElementById("active-room-indicator");
    if (indicator) {
      indicator.textContent = ROOM_TITLES[name] || name;
    }

    // Show matching sidebar & main stage panels
    CONSOLES.forEach((c) => {
      const sb = document.getElementById(`sidebar-${c}`);
      const pn = document.getElementById(`panel-${c}`);
      if (sb) sb.classList.toggle("active", c === name);
      if (pn) pn.classList.toggle("active", c === name);
    });

    if (!initialized.has(name)) {
      initialized.add(name);
      if (name === "minutemind" && window.MinuteMindConsole) window.MinuteMindConsole.init();
      if (name === "coursemate" && window.CourseMateConsole) window.CourseMateConsole.init();
      if (name === "socratic" && window.SocraticConsole) window.SocraticConsole.init();
    }

    if (scrollToStudio) {
      const studioEl = document.getElementById("live-studio");
      if (studioEl) studioEl.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    // Workspace switcher pills
    document.querySelectorAll(".nav-pill").forEach((btn) => {
      btn.addEventListener("click", () => activateConsole(btn.dataset.console, false));
    });

    // Architectural room cards (01, 02, 03)
    document.querySelectorAll(".room-card").forEach((card) => {
      card.addEventListener("click", () => activateConsole(card.dataset.room, true));
      card.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          activateConsole(card.dataset.room, true);
        }
      });
    });

    // Smooth-scroll buttons & topbar links
    document.querySelectorAll("[data-scroll]").forEach((el) => {
      el.addEventListener("click", (e) => {
        const selector = el.getAttribute("data-scroll");
        const target = selector ? document.querySelector(selector) : null;
        if (target) {
          e.preventDefault();
          target.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      });
    });

    // Mobile controls toggle
    const mobileBtn = document.getElementById("mobile-menu-btn");
    const sidebar = document.getElementById("sidebar");
    if (mobileBtn && sidebar) {
      mobileBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
    }

    activateConsole("minutemind", false);
  });
})();
