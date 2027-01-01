// The headquarters (DECISIONS.md D375): how far a piece is, tapped where it is.
//
// - A piece shows four quarters. The quarter tapped is how far it is, as the stars of a review are given; the one
//   it stands at already takes a quarter away. The last one ticks the piece. Seen at once, sent by ui.js as any
//   other form of the page. From a keyboard, and without this script, a press adds a quarter.
// - The notes of a page are kept while they are written, a moment after the typing stops, and when the page is
//   left or the phone put away.
// - An assignment is read as soon as its file is chosen (D385); the page says so while it is.
// - The cards and their pieces are put in another order by hand (D410): dragged, or by the arrow keys on a grip.
import { send, sortable } from "./sort.js";

const plan = location.pathname.split("/hq")[0];
const ALL = "#hq-cards, #todo-count, #hq-sort";
if (document.getElementById("hq-cards")) {
  const grip = ".hq-grip > summary";
  sortable({
    name: "piece",
    item: ".hq-piece",
    zone: ".hq-pieces",
    grip,
    anywhere: true,
    into: (node) => node.closest(".hq-pieces") || node.closest(".hq-card")?.querySelector(".hq-pieces"),
    drop({ item, zone, before, after, undo }) {
      const [from, to] = [item.dataset.page, zone.dataset.page];
      const place = before ? { how: "before", to: before.dataset.id } : after ? { how: "after", to: after.dataset.id } : { how: "onto" };
      // In the same card what is seen is how it is; onto another, both cards count their pieces again.
      send(`${plan}/todo/${item.dataset.id}/change`, { ...place, page: from, back: "hq", ...(from === to ? {} : { onto: to }) }, from === to ? "#todo-count" : ALL, undo);
    },
  });
  sortable({
    name: "card",
    item: ".hq-card",
    zone: ".hq-grid",
    grip,
    grid: true,
    anywhere: true,
    into: (node) => node.closest(".hq-grid"),
    drop: ({ item, before, after, undo }) =>
      send(`${plan}/hq/${item.dataset.id}`, before ? { move: "before", to: before.dataset.id } : { move: "after", to: after.dataset.id }, "#hq-sort", undo),
  });
  const ways = { ArrowUp: "up", ArrowLeft: "up", ArrowDown: "down", ArrowRight: "down" };
  document.addEventListener("keydown", (event) => {
    const at = event.target.closest?.(grip);
    if (!at || !ways[event.key] || at.parentElement.open) return;
    event.preventDefault();
    const button = at.parentElement.querySelector(`.hq-way button[value="${ways[event.key]}"]`);
    const { id } = at.closest(".hq-piece, .hq-card");
    button?.form.addEventListener("cps:done", () => document.getElementById(id)?.querySelector(grip)?.focus(), { once: true });
    button?.form.requestSubmit(button);
  });
}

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
