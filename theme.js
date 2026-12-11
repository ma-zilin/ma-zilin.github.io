(() => {
  const btn = document.querySelector(".theme-toggle");
  if (!btn) return;

  const root = document.documentElement;
  const syncLabel = () => {
    const isLight = root.getAttribute("data-theme") === "light";
    btn.setAttribute("aria-label", isLight ? "Switch to dark mode" : "Switch to light mode");
    btn.setAttribute("title", isLight ? "Switch to dark mode" : "Switch to light mode");
  };

  syncLabel();

  btn.addEventListener("click", () => {
    const next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
    root.setAttribute("data-theme", next);
    try {
      localStorage.setItem("theme", next);
    } catch (_) {}
    syncLabel();
  });
})();
