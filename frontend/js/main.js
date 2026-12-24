/* Top-level navigation router for Unified AI Hub */

(function () {
  const CONSOLES = ["minutemind", "coursemate", "socratic"];
  const initialized = new Set();

  function activateConsole(name) {
    if (!CONSOLES.includes(name)) name = "minutemind";

    document.querySelectorAll(".nav-pill").forEach((btn) => {
      const active = btn.dataset.console === name;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });

    CONSOLES.forEach((c) => {
      document.getElementById(`sidebar-${c}`).classList.toggle("active", c === name);
      document.getElementById(`panel-${c}`).classList.toggle("active", c === name);
    });

    if (!initialized.has(name)) {
      initialized.add(name);
      if (name === "minutemind") window.MinuteMindConsole.init();
      if (name === "coursemate") window.CourseMateConsole.init();
      if (name === "socratic") window.SocraticConsole.init();
    }

    // Close mobile drawer after selection
    const sidebar = document.getElementById("sidebar");
    if (sidebar) sidebar.classList.remove("open");
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".nav-pill").forEach((btn) => {
      btn.addEventListener("click", () => activateConsole(btn.dataset.console));
    });

    const mobileBtn = document.getElementById("mobile-menu-btn");
    const sidebar = document.getElementById("sidebar");
    if (mobileBtn && sidebar) {
      mobileBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
    }

    activateConsole("minutemind");
  });
})();
