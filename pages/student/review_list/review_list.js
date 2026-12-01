document.addEventListener("DOMContentLoaded", function () {
  const trigger = document.getElementById("review-sort-trigger");
  const sheet = document.getElementById("review-sort-sheet");
  const backdrop = document.getElementById("review-sort-backdrop");
  const close = document.getElementById("review-sort-close");
  if (!trigger || !sheet || !backdrop || !close) return;

  const focusable = Array.from(sheet.querySelectorAll("button, a[href]"));
  function closeSheet() {
    sheet.hidden = true;
    document.body.classList.remove("review-sort-open");
    trigger.setAttribute("aria-expanded", "false");
    trigger.focus();
  }
  trigger.addEventListener("click", function () {
    sheet.hidden = false;
    document.body.classList.add("review-sort-open");
    trigger.setAttribute("aria-expanded", "true");
    close.focus();
  });
  close.addEventListener("click", closeSheet);
  backdrop.addEventListener("click", closeSheet);
  document.addEventListener("keydown", function (event) {
    if (sheet.hidden) return;
    if (event.key === "Escape") {
      event.preventDefault();
      closeSheet();
    } else if (event.key === "Tab" && focusable.length) {
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
  });
});
