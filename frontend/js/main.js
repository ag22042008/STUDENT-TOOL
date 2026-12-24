/* Workspace page initializer (runs inside each room's dedicated window) */

(function () {
  document.addEventListener("DOMContentLoaded", () => {
    const mobileBtn = document.getElementById("mobile-menu-btn");
    const sidebar = document.getElementById("sidebar");
    if (mobileBtn && sidebar) {
      mobileBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
    }

    const activeRoom = document.body.dataset.activeRoom;
    if (activeRoom === "minutemind" && window.MinuteMindConsole) {
      window.MinuteMindConsole.init();
    } else if (activeRoom === "coursemate" && window.CourseMateConsole) {
      window.CourseMateConsole.init();
    } else if (activeRoom === "socratic" && window.SocraticConsole) {
      window.SocraticConsole.init();
    }
  });
})();
