// "Your story" and its cards (DECISIONS.md D395): the small cards beside the moments, and one card large with what is
// chosen of it. The pictures are made here and sent nowhere; when one is shared or saved the server is told that a card
// of that kind was, and nothing of what is on it.
import { save, send, shares } from "./handover.js";
import { t } from "./i18n.js";
import { paint, ready } from "./storycards.js";

const KEPT = "cps-story";
export function choices(name) {
  let how = {};
  try {
    how = JSON.parse(localStorage.getItem(KEPT) || "{}");
  } catch {
    // Without storage each card starts as the page gives it.
  }
  const figures = how.figures && typeof how.figures === "object" ? how.figures : {}; // a course's own, by its card
  return { name: typeof how.name === "string" ? how.name : name, course: how.course !== false, hours: how.hours !== false, figures };
}
function keep({ name, course, hours, figures }) {
  try {
    localStorage.setItem(KEPT, JSON.stringify({ name, course, hours, figures }));
  } catch {
    // Not kept, then.
  }
}

// The card whole, on a canvas of its own.
export const whole = (card, how) => async () => {
  await ready(card, how.line);
  const canvas = document.createElement("canvas");
  paint(canvas, card, how);
  return canvas;
};
export const told = (address, kind) => fetch(address, { method: "POST", body: new URLSearchParams({ kind }), keepalive: true }).catch(() => {});

function small(list) {
  const cards = new Map(JSON.parse(list.dataset.cards).map((card) => [card.id, card]));
  const how = choices("");
  // Each is drawn when it comes near the screen, at twice the size it is shown at.
  const near = new IntersectionObserver(
    async (entries) => {
      for (const { target, isIntersecting } of entries) {
        if (!isIntersecting) continue;
        near.unobserve(target);
        const card = cards.get(target.dataset.small);
        await ready(card);
        paint(target, card, how, 0.2);
        target.setAttribute("aria-hidden", "true"); // its line says it
      }
    },
    { rootMargin: "300px" },
  );
  for (const canvas of list.querySelectorAll("canvas")) near.observe(canvas);
}

function large(root) {
  const cards = JSON.parse(root.dataset.cards);
  const canvas = root.querySelector("canvas");
  const said = root.querySelector(".story-said");
  const [name, line, figure] = ["name", "line", "figure"].map((id) => root.querySelector(`#story-${id}`));
  const how = choices(root.dataset.name);
  const lines = new Map();
  let card = cards.find((c) => c.id === root.dataset.storyCard) || cards[0];
  const now = () => ({ ...how, name: how.name.trim(), line: lines.get(card.id), said: figure.selectedOptions[0]?.dataset.said });
  let turn = 0;
  async function show() {
    const mine = ++turn;
    said.textContent = "";
    await ready(card, line.value);
    if (mine === turn) paint(canvas, card, now());
  }
  function choose(next) {
    card = next;
    for (const b of root.querySelectorAll("[data-card]")) {
      const chosen = b.dataset.card === card.id;
      b.setAttribute("aria-pressed", String(chosen));
      if (chosen) b.parentElement.scrollLeft = b.offsetLeft - (b.parentElement.clientWidth - b.offsetWidth) / 2;
    }
    for (const row of root.querySelectorAll("[data-for]")) {
      row.hidden = !(row.dataset.for === "line" ? card.gap || card.kind === "film" : row.dataset.for.split(" ").includes(card.kind));
    }
    line.value = lines.get(card.id) ?? card.note ?? "";
    if (card.figure) figure.value = how.figures[card.id] || card.figure;
    show();
  }
  name.value = how.name;
  name.addEventListener("input", () => {
    how.name = name.value;
    keep(how);
    show();
  });
  line.addEventListener("input", () => {
    lines.set(card.id, line.value);
    show();
  });
  figure.addEventListener("change", () => {
    how.figures = { ...how.figures, [card.id]: figure.value };
    keep(how);
    show();
  });
  for (const box of root.querySelectorAll("[data-switch]")) {
    box.checked = how[box.dataset.switch];
    box.addEventListener("change", () => {
      how[box.dataset.switch] = box.checked;
      keep(how);
      show();
    });
  }
  for (const b of root.querySelectorAll("[data-card]")) {
    b.addEventListener("click", () => {
      choose(cards.find((c) => c.id === b.dataset.card));
      history.replaceState(null, "", card.id);
    });
  }
  const [give, put] = [root.querySelector("[data-send]"), root.querySelector("[data-save]")];
  if (!shares()) {
    give.querySelector("span").textContent = t("Save the picture");
    put.hidden = true;
  }
  for (const [button, hand] of [
    [give, send],
    [put, save],
  ]) {
    button.addEventListener("click", async () => {
      button.disabled = true;
      said.textContent = await hand(whole(card, now()));
      button.disabled = false;
      told(root.dataset.count, card.kind);
    });
  }
  root.hidden = false; // first: what is chosen is brought to the middle of its row
  choose(card);
}

const list = document.querySelector("[data-story]");
if (list) small(list);
const root = document.querySelector("[data-story-card]");
if (root) large(root);
