// Loaded synchronously in <head> so the saved theme applies before first paint.
(function () {
  var root = document.documentElement, key = "dawai-theme";
  function preferred() {
    try { var saved = localStorage.getItem(key); if (saved === "dark" || saved === "light") return saved; } catch (_) {}
    return "dark"; // bold dark premium is the signature look; light stays one tap away
  }
  function apply(theme) {
    root.dataset.theme = theme;
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = theme === "dark" ? "#040706" : "#eef1ea";
    var toggle = document.getElementById("theme");
    if (toggle) {
      toggle.setAttribute("aria-pressed", String(theme === "dark"));
      toggle.setAttribute("aria-label", theme === "dark" ? "Switch to light theme" : "Switch to dark theme");
    }
  }
  apply(preferred());
  document.addEventListener("DOMContentLoaded", function () {
    apply(root.dataset.theme);
    var toggle = document.getElementById("theme");
    if (!toggle) return;
    toggle.addEventListener("click", function () {
      var next = root.dataset.theme === "dark" ? "light" : "dark";
      try { localStorage.setItem(key, next); } catch (_) {}
      root.classList.add("theme-shift");
      apply(next);
      setTimeout(function () { root.classList.remove("theme-shift"); }, 450);
    });
  });
})();
