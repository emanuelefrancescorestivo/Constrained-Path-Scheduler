// "Ask each other" (DECISIONS.md D428): the questions those in a study room answer and then compare, in a running
// session's page (_asks.html). focus.js says what the heartbeat heard of the room (`cps:room`): when somebody has asked
// or answered, the parts of the page that say so are put in place. The heart beats every half a minute: in a pause, and
// while the sheet is open, the page looks by itself every few seconds. The questions come one at a time, the next as
// soon as one is tapped; without this script they are one under the other, and a button sends them.
import { buzz } from "./jingle.js";

const PARTS = ["asks-pause", "asks-call", "asks-room", "room-asks"];
const EVERY = 4000; // ms between two looks of the page's own
const section = document.querySelector("main.live");
const sheet = document.getElementById("live-asks");
const body = () => document.getElementById("room-asks");
const opened = () => sheet.matches(CSS.supports("selector(:popover-open)") ? ":popover-open" : ".is-open");
let heard = Number(body().dataset.n);
let asking = false;

// The questions one at a time. A tap goes on by itself; with the keyboard the arrows only choose, and a button goes on.
function oneByOne() {
  const form = body().querySelector(".asks-form");
  if (!form || "stepped" in form.dataset) return;
  form.dataset.stepped = "";
  const all = [...form.querySelectorAll(".asks-one")];
  const button = form.querySelector("[data-asks-send]");
  const left = () => all.findIndex((one) => !one.querySelector(":checked"));
  const show = (at) => all.forEach((one, i) => (one.hidden = i !== at));
  let keys = false;
  show(Math.max(0, left()));
  button.hidden = true;
  form.addEventListener("pointerdown", () => (keys = false));
  form.addEventListener("keydown", () => {
    keys = true;
    button.hidden = false;
  });
  const go = () => {
    const at = left();
    if (at < 0) return form.requestSubmit();
    show(at);
    if (keys) all[at].querySelector("input").focus();
  };
  form.addEventListener("change", () => !keys && setTimeout(go, 240)); // long enough to see what was chosen
  button.addEventListener("click", (event) => {
    if (left() < 0) return;
    event.preventDefault();
    go();
  });
}

function put(page) {
  const fresh = page.getElementById("room-asks");
  const now = body();
  if (!fresh || fresh.dataset.state === now.dataset.state) return;
  for (const id of PARTS) {
    const here = document.getElementById(id);
    const there = page.getElementById(id);
    if (!here || !there) continue;
    // Questions half answered stay as they are: only who is in has changed.
    if (here === now && now.querySelector(":checked") && fresh.dataset.n === now.dataset.n && fresh.querySelector(".asks-form")) {
      now.dataset.state = fresh.dataset.state;
      continue;
    }
    const open = new Set([...here.querySelectorAll("details[open]")].map((d) => d.dataset.key));
    here.replaceWith(document.adoptNode(there));
    there.querySelectorAll("details").forEach((d) => (d.open = open.has(d.dataset.key)));
  }
}

async function look() {
  if (asking) return;
  asking = true;
  try {
    const answer = await fetch(`/p/${section.dataset.token}/focus/room/asks`);
    if (answer.ok) put(new DOMParser().parseFromString(await answer.text(), "text/html"));
  } catch {
    /* offline: the next look, or the next heartbeat */
  } finally {
    asking = false;
  }
}

// What is in the sheet has changed, by this script or by ui.js: its questions one at a time, and somebody else's felt,
// and read aloud, once.
function settle() {
  oneByOne();
  const n = Number(body().dataset.n);
  const call = document.querySelector("#asks-call .asks-key b");
  if (n > heard && call && !opened()) {
    document.getElementById("live-say").textContent = call.textContent;
    buzz();
  }
  heard = Math.max(heard, n);
}

new MutationObserver(settle).observe(sheet, { childList: true });
// Alone in a room, or in none, there is nobody to hear from.
setInterval(() => {
  const people = parseInt(body().dataset.state || "0", 10);
  if (people > 1 && !document.hidden && (opened() || section.classList.contains("is-pausing"))) look();
}, EVERY);
document.addEventListener("cps:room", ({ detail }) => {
  if (detail && detail.asks !== body().dataset.state) look();
});
document.addEventListener("submit", ({ target }) => {
  if (!target.matches("form[data-asks]")) return;
  if (!opened()) sheet.showPopover?.(); // the questions come in it
  target.addEventListener("cps:settled", () => !body().querySelector(".asks-form, .asks-told") && sheet.hidePopover?.(), { once: true });
});
settle();
