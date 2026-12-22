// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

// What the server's pages have in common, included in each page's own
// <script> by routes/landing.py.

// Vibe's button folds and unfolds its steps in place. Without script it
// stays a link to them (see .steps in the styles).
document.documentElement.classList.add("js");
(function () {
  var steps = document.getElementById("vibe");
  var button = document.querySelector('a[href="#vibe"]');
  function show(open) {
    steps.classList.toggle("open", open);
    button.setAttribute("aria-expanded", String(open));
  }
  show(location.hash === "#vibe");
  button.addEventListener("click", function (event) {
    event.preventDefault();
    show(!steps.classList.contains("open"));
  });
})();
// Copy buttons: shown only where the clipboard can be written, so a
// reader never meets a button that does nothing. The button itself says
// "Copied" for the eye, #copy-status says it to a screen reader.
if (navigator.clipboard && window.isSecureContext) {
  document.documentElement.classList.add("clip");
  document.querySelectorAll("button[data-copy]").forEach(function (button) {
    var status = document.getElementById("copy-status");
    var label = button.textContent;
    var timer;
    button.addEventListener("click", function () {
      var text = document.getElementById(button.dataset.copy).textContent.trim();
      navigator.clipboard.writeText(text).then(function () {
        // Kept at its width, so the text beside it does not move.
        button.style.minWidth = button.offsetWidth + "px";
        button.textContent = button.dataset.copied;
        status.textContent = button.dataset.copied;
        clearTimeout(timer);
        timer = setTimeout(function () {
          button.textContent = label;
          status.textContent = "";
        }, 2000);
      });
    });
  });
}
