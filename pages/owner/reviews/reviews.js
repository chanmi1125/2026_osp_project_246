document.addEventListener("DOMContentLoaded", function () {
  const page = document.querySelector(".received-reviews");
  if (!page) return;

  const buttons = page.querySelectorAll(".review-filter");
  const cards = page.querySelectorAll(".review-card");
  const empty = page.querySelector("#pending-empty");

  buttons.forEach(function (button) {
    button.addEventListener("click", function () {
      const pendingOnly = button.dataset.status === "pending";
      let visible = 0;
      cards.forEach(function (card) {
        card.hidden = pendingOnly && card.dataset.replied === "true";
        if (!card.hidden) visible++;
      });
      if (empty) empty.hidden = !pendingOnly || visible > 0;
      buttons.forEach(function (other) {
        const active = other === button;
        other.classList.toggle("active", active);
        other.setAttribute("aria-pressed", String(active));
      });
    });
  });
});
