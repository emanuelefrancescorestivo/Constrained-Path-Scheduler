// The review screen's keys (DECISIONS.md D29): space or Enter shows the answer, 1 to 4
// answer. Without this script the page works with taps: the answer is a <details>
// and each answer a submit button.
const answer = document.getElementById("flash-answer");

document.addEventListener("keydown", (event) => {
  if (!answer || event.altKey || event.ctrlKey || event.metaKey) return;
  if (event.target.closest("input, textarea, select")) return;
  if (!answer.open && (event.key === " " || event.key === "Enter")) {
    event.preventDefault();
    answer.open = true;
    return;
  }
  const button = answer.open && answer.querySelector(`[data-key="${event.key}"]`);
  if (button) {
    event.preventDefault();
    button.click();
  }
});

// D239: on a course's list, a box at each topic ticks all its cards, and the bar under the
// list says how many are ticked; it shows once one is. Without this script each card is
// ticked on its own and the bar stays in view.
const manage = document.getElementById("card-manage");
const bar = document.getElementById("manage-bar");
const count = document.getElementById("manage-count");

function ticked() {
  const n = manage.querySelectorAll(".card-tick:checked").length;
  bar.classList.toggle("is-idle", n === 0);
  if (n) count.textContent = (n === 1 ? bar.dataset.one : bar.dataset.many).replace("{n}", String(n));
  manage.querySelectorAll(".topic-all").forEach((all) => {
    const boxes = [...document.getElementById(all.dataset.all).querySelectorAll(".card-tick")];
    const on = boxes.filter((b) => b.checked).length;
    all.checked = on > 0 && on === boxes.length;
    all.indeterminate = on > 0 && on < boxes.length;
  });
}

if (manage && bar && count) {
  manage.querySelectorAll(".topic-all").forEach((all) => {
    all.hidden = false;
    all.addEventListener("change", () => {
      document.getElementById(all.dataset.all).querySelectorAll(".card-tick").forEach((b) => (b.checked = all.checked));
      ticked();
    });
  });
  manage.addEventListener("change", (event) => {
    if (event.target.classList.contains("card-tick")) ticked();
  });
  ticked();
}

// D258: an answer is felt as well as seen: a short buzz where the phone has one (two for
// "Again"), then the card leaves and the next comes in (the view transition, D141).
if (answer) {
  answer.addEventListener("click", (event) => {
    const grade = event.target.closest(".grade");
    if (!grade || !navigator.vibrate) return;
    try {
      navigator.vibrate(grade.value === "again" ? [18, 40, 18] : 12);
    } catch {
      // Some browsers refuse a buzz without a gesture they count; the answer goes on.
    }
  });
}
