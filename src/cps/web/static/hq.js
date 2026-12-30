// The headquarters (DECISIONS.md D375): how far a piece is, tapped where it is.
//
// - A piece shows four quarters. The quarter tapped is how far it is, as the stars of a review are given; the one
//   it stands at already takes a quarter away. The last one ticks the piece. Seen at once, sent by ui.js as any
//   other form of the page. From a keyboard, and without this script, a press adds a quarter.
// - The notes of a page are kept while they are written, a moment after the typing stops, and when the page is
//   left or the phone put away.
// - An assignment is read as soon as its file is chosen (D385); the page says so while it is.
const paint = (button, far) => button.querySelectorAll("i").forEach((bar, i) => bar.classList.toggle("on", far >= 25 * (i + 1)));

document.addEventListener("click", (event) => {
  const button = event.target.closest && event.target.closest(".far button");
  if (!button) return;
  const bars = [...button.querySelectorAll("i")];
  const now = 25 * bars.filter((bar) => bar.classList.contains("on")).length;
  let far = Number(button.value);
  if (event.detail) {
    // Which quarter the finger is on: the last one that begins before it.
    const at = Math.max(1, bars.filter((bar) => bar.getBoundingClientRect().left - 3 <= event.clientX).length);
    far = 25 * at === now ? now - 25 : 25 * at;
    button.value = String(far);
  }
  paint(button, far);
  if (far === 100) button.closest(".todo-row, .hq-piece")?.classList.add("ticking");
}, true);

// The name is as tall as its words; Return keeps it.
const name = document.querySelector(".hq-title textarea");
if (name) {
  name.addEventListener("input", () => (name.parentElement.dataset.words = name.value));
  name.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.isComposing) return;
    event.preventDefault();
    name.blur();
  });
}

const notes = document.querySelector("form.hq-notes");
if (notes) {
  const field = notes.querySelector("textarea");
  let [kept, timer] = [field.value, 0];
  const keep = () => {
    clearTimeout(timer);
    if (field.value === kept) return;
    kept = field.value;
    navigator.sendBeacon(notes.action, new URLSearchParams({ note: kept }));
  };
  field.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(keep, 1200);
  });
  field.addEventListener("blur", keep);
  addEventListener("pagehide", keep);
  document.addEventListener("visibilitychange", () => document.hidden && keep());
}

const brief = document.querySelector("form[data-brief]");
if (brief) {
  const file = brief.querySelector('input[type="file"]');
  const wait = (on) => {
    brief.querySelector("[data-brief-wait]").hidden = !on;
    brief.classList.toggle("is-busy", on);
  };
  file.addEventListener("change", () => file.files.length && brief.requestSubmit());
  brief.addEventListener("submit", () => wait(true));
  // Back from the proposal: the form as it was, ready for another file.
  addEventListener("pageshow", (event) => {
    if (!event.persisted) return;
    file.value = "";
    wait(false);
  });
}
