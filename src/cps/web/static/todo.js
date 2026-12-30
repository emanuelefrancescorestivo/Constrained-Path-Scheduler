// The to-do page written as a note is (D195, D355; the owner, 2026-12-26: "like Notion to-do lists or
// iPhone notes"). Without this script every form is sent as it is, and the page comes back.
//
// - Return in a line saves it and opens one under it, wherever the line is; the words after the caret go
//   down with it. Return in a new line that is empty ends the list, Backspace in an empty one takes it away
//   and goes up; Tab makes it a step of the line above, Shift+Tab or Backspace undoes that; the arrows go
//   from line to line.
// - A list copied from another app and pasted is written line by line, and one tap takes it back.
// - "/" in a new line offers the kinds (read from the line of keys under the list, so the words are the
//   page's own); Ctrl+Enter ticks the line being edited; Ctrl+B and Ctrl+I wrap the selection in ** and *.
// - A line half written is kept when a link is tapped, the page is closed or the phone is put away.
// - A line is dragged by its grip to another place, and a card on the board to another day's column (D202).
// - On a phone a line shows its box and its words; its day, the bin and the rest come under the line tapped.
//
// What a line means is read by the server. Its answers are put in place line by line (`put`), so the line
// being written keeps its field, its words and the keyboard whatever comes back in the meantime.
import { t } from "./i18n.js";
import { offer, toast } from "./ui.js";

const line = document.getElementById("todo-line");
const form = document.getElementById("todo-new");
const blank = document.getElementById("todo-blank");
const typing = matchMedia("(hover: hover)").matches; // a keyboard at hand, not one that comes up with a field
const list = () => document.getElementById("todo-rows");
const place = () => `/p/${document.getElementById("todo").dataset.token}/todo`;
// A page of the headquarters (D375) has a list of its own: what is sent says which, and where the answer is from.
const on = () => {
  const { back, page, course } = document.getElementById("todo").dataset;
  return Object.fromEntries(Object.entries({ back, page, course }).filter(([, value]) => value));
};
const field = (row) => row && row.querySelector("textarea.todo-words");

// A field is as tall as its words: they are said again behind it (`data-words`).
function grow(words) {
  words.parentElement.dataset.words = words.value;
  const row = words.closest(".todo-row.is-new, .todo-new");
  if (!row) return;
  row.classList.toggle("is-head-line", /^#\s/.test(words.value));
  row.classList.toggle("is-note-line", /^>\s/.test(words.value));
}
document.addEventListener("input", (event) => {
  if (event.target.matches && event.target.matches(".todo-words")) grow(event.target);
});

function caret(words, at = words.value.length) {
  words.focus();
  words.setSelectionRange(at, at);
}

// -- the server's answers, put in place line by line --------------------------------------
const editing = (row) => row.contains(document.activeElement) && document.activeElement.matches("textarea");

function put(page, mine = null) {
  for (const id of ["todo-count", "todo-done", "todo-side", "hq-top"]) {
    const [here, there] = [document.getElementById(id), page.getElementById(id)];
    if (!here || !there) continue;
    const [open, again] = [here.querySelector(".todo-done[open]"), there.querySelector(".todo-done")];
    if (open && again) again.open = true;
    here.replaceWith(document.adoptNode(there));
    offer(there);
  }
  const [here, there] = [list(), page.getElementById("todo-rows")];
  if (!here || !there) {
    // The first line, the last one gone, or the board: the whole of it.
    const [old, now] = [document.getElementById("todo"), page.getElementById("todo")];
    if (old && now) old.replaceWith(document.adoptNode(now));
    seen();
    return;
  }
  const old = new Map([...here.children].filter((r) => r.dataset.id).map((r) => [r.dataset.id, r]));
  const said = new Set([...there.children].map((r) => r.dataset.id));
  const follows = (row) => {
    let next = row ? row.nextElementSibling : here.firstElementChild;
    while (next && !said.has(next.dataset.id)) next = next.nextElementSibling; // a line being written stays where it is
    return next;
  };
  let last = null;
  for (const row of [...there.children]) {
    let now = old.get(row.dataset.id);
    old.delete(row.dataset.id);
    if (!now && mine && mine.isConnected) {
      now = document.adoptNode(row);
      mine.replaceWith(now);
      mine = null;
    } else if (!now || (!editing(now) && now.outerHTML !== row.outerHTML)) {
      const fresh = document.adoptNode(row);
      if (now) {
        fresh.classList.toggle("is-open", now.classList.contains("is-open"));
        now.replaceWith(fresh);
      }
      now = fresh;
    }
    if (follows(last) !== now) last ? last.after(now) : here.prepend(now);
    last = now;
  }
  for (const gone of old.values()) {
    if (gone.classList.contains("ticking")) go(gone);
    else if (!editing(gone)) gone.remove();
  }
  if (mine) mine.remove();
  seen();
}

// A line ticked off stays where it was for a moment, struck through, and goes with those ticked after it: the
// next one to tick is still under the finger. Its box tapped again in the meantime opens it again.
let leaving = 0;
function go(row) {
  const done = row.querySelector(".todo-tick input[name=done]");
  if (done) done.value = "0";
  row.classList.add("is-gone");
  clearTimeout(leaving);
  leaving = setTimeout(() => {
    const all = [...document.querySelectorAll(".todo-row.is-gone")];
    all.forEach((r) => r.classList.add("is-left"));
    setTimeout(() => all.forEach((r) => r.classList.contains("is-left") && r.remove()), 220);
  }, 1500);
}

// The line being written stays in sight, over a phone's keyboard and the bar, as the list grows above it.
function seen() {
  const it = document.activeElement;
  if (!it || !it.matches("textarea.todo-words")) return;
  const view = window.visualViewport;
  let bottom = view ? view.offsetTop + view.height : innerHeight;
  const bar = document.querySelector("nav.tabbar")?.getBoundingClientRect();
  if (bar && bar.height && bar.top < bottom) bottom = bar.top;
  const over = it.getBoundingClientRect().bottom + 12 - bottom;
  if (over > 0) scrollBy({ top: over, behavior: "instant" });
}

// What ui.js sends (a tick, a line's menu, the new line at the end) comes back the same way.
document.addEventListener("cps:page", (event) => {
  const [here, there] = [document.getElementById("todo"), event.detail.page.getElementById("todo")];
  if (!here || !there || here.className !== there.className) return; // another page, or the other view of this one
  event.preventDefault();
  put(event.detail.page);
});

// One change after another, each made on the list the one before it left. `fields` is read when its turn
// comes: the line above may have had no name of its own when Return was pressed.
let queue = Promise.resolve();
function post(action, fields, { mine = null, then = null, undo = null } = {}) {
  queue = queue.then(async () => {
    try {
      if (mine && mine.classList.contains("is-left-behind")) return; // sent as the page was left
      if (mine) mine.classList.add("is-on-its-way");
      const answer = await fetch(action, { method: "POST", body: new URLSearchParams({ ...on(), ...fields() }) });
      const page = new DOMParser().parseFromString(await answer.text(), "text/html");
      if (!answer.ok) throw new Error(page.querySelector(".alert, .error")?.textContent.trim() || "");
      put(page, mine);
      if (then) then();
    } catch (error) {
      toast((!(error instanceof TypeError) && error.message) || t("That did not work. Try again."), { bad: true });
      if (undo) undo();
    }
  });
}

// -- a line's words ------------------------------------------------------------------------
const kept = new WeakMap(); // the words last sent for a field
function save(words) {
  if (words.value === (kept.get(words) ?? words.defaultValue)) return;
  kept.set(words, words.value);
  const text = words.value;
  post(`${place()}/${words.dataset.line}/edit`, () => ({ text }), { undo: () => kept.delete(words) });
}
// On leaving the field, and not only when it says it changed: what a lost connection did not take is tried again.
for (const when of ["change", "focusout"]) {
  document.addEventListener(when, (event) => {
    if (event.target.matches && event.target.matches("textarea[data-line]") && event.target.isConnected) save(event.target);
  });
}

// -- a new line, where it is wanted -----------------------------------------------------------
const above = (row) => {
  let up = row.previousElementSibling;
  while (up && !up.dataset.id) up = up.previousElementSibling;
  return up ? up.dataset.id : "top";
};
function open(row, { before = false, words = "", step = false, note = false } = {}) {
  const fresh = blank.content.firstElementChild.cloneNode(true);
  before ? row.before(fresh) : row.after(fresh);
  fresh.classList.toggle("is-step", step);
  const it = field(fresh);
  it.value = note ? `> ${words}` : words;
  grow(it);
  caret(it, note ? 2 : 0);
  return fresh;
}
const written = (row) => {
  const words = field(row).value;
  return (row.classList.contains("is-step") && !/\n|^\s*[-#>?*]\s/.test(words) ? "- " : "") + words;
};
const empty = (text) => !text.trim() || /^\s*(\/|[-#>?]\s*)$/.test(text);
function commit(row) {
  const it = field(row);
  if (row.classList.contains("is-sent")) return;
  if (empty(it.value)) {
    row.remove();
    return;
  }
  const text = written(row);
  row.classList.add("is-sent");
  it.readOnly = true;
  const known = names();
  post(place(), () => ({ line: text, after: above(row) }), {
    mine: row,
    then: () => /\n/.test(text.trim()) && said(known),
    undo: () => {
      row.classList.remove("is-sent", "is-on-its-way");
      it.readOnly = false;
    },
  });
}
document.addEventListener("focusout", (event) => {
  const row = event.target.closest && event.target.closest(".todo-row.is-new");
  // A tap on "/"'s choices leaves the field for a moment and comes back.
  if (row) setTimeout(() => row.isConnected && !row.contains(document.activeElement) && commit(row), 150);
});
// The page left, or the phone put away, with a line half written: it is sent at once, in a way that outlives the
// page (a fetch does not), and the list is asked again if the page comes back. The last first: each goes under
// the same line.
function leave() {
  const beacon = (action, fields) => navigator.sendBeacon(action, new URLSearchParams({ ...on(), ...fields }));
  for (const row of [...document.querySelectorAll(".todo-row.is-new:not(.is-on-its-way, .is-left-behind)")].reverse()) {
    if (!empty(field(row).value) && beacon(place(), { line: written(row), after: above(row) })) row.classList.add("is-left-behind");
  }
  const it = document.activeElement;
  if (it && it.matches("textarea[data-line]") && it.value !== (kept.get(it) ?? it.defaultValue)) {
    if (beacon(`${place()}/${it.dataset.line}/edit`, { text: it.value })) kept.set(it, it.value);
  }
}
async function back() {
  const behind = [...document.querySelectorAll(".todo-row.is-left-behind")];
  if (!behind.length) return;
  const answer = await fetch(document.getElementById("todo").dataset.here || place()).catch(() => null);
  if (!answer || !answer.ok) return;
  behind.forEach((row) => row.remove());
  put(new DOMParser().parseFromString(await answer.text(), "text/html"));
}
// A link tapped sends it before the page begins to go: what is sent at the very end may not arrive.
document.addEventListener("click", (event) => {
  if (!event.target.closest || !event.target.closest("a[href]") || !document.querySelector(".todo-row.is-new")) return;
  leave();
  setTimeout(back, 1500); // still here: the link opened something else
}, true);
addEventListener("beforeunload", leave);
addEventListener("pagehide", leave);
addEventListener("pageshow", back);
document.addEventListener("visibilitychange", () => (document.hidden ? leave() : back()));

function remove(row) {
  const [next, of] = [row.nextElementSibling, row.parentElement];
  const id = row.dataset.id;
  kept.set(field(row), field(row).value); // taken away, not rewritten
  row.remove();
  if (!id) return;
  post(`${place()}/${id}/change`, () => ({ how: "delete" }), { undo: () => (next ? next.before(row) : of.append(row)) });
}

// A list pasted: how many lines it made, and one tap to take them back.
const names = () => new Set([...document.querySelectorAll("#todo-rows > li, #todo-done li")].map((r) => r.dataset.id));
function said(known) {
  const made = [...names()].filter((id) => id && !known.has(id));
  if (!made.length) return;
  toast(t("{n} lines added.", { n: made.length }), {
    action: { label: t("Undo"), run: () => post(`${place()}/clear`, () => ({ lines: made.join(" ") })) },
  });
}
document.addEventListener("paste", (event) => {
  const it = event.target.closest && event.target.closest("textarea.todo-words");
  const text = (event.clipboardData && event.clipboardData.getData("text/plain")) || "";
  if (!it || !blank || !/\S[^\n]*\n\s*\S/.test(text)) return; // one line goes where the caret is
  const row = it.closest(".todo-row");
  if (it.id === "todo-line" && !it.value) {
    event.preventDefault();
    const known = names();
    post(place(), () => ({ line: text }), { then: () => said(known) });
  } else if (row && (it.dataset.line || !it.value)) {
    event.preventDefault();
    const fresh = row.classList.contains("is-new") ? row : open(row);
    field(fresh).value = text;
    commit(fresh);
  }
});

// -- the keys ---------------------------------------------------------------------------------
const STEP = /^[-*]\s/;
function ret(it, row) {
  const [from, to] = [it.value.slice(0, it.selectionStart), it.value.slice(it.selectionEnd)];
  const fresh = row.classList.contains("is-new");
  if (fresh && empty(it.value)) {
    // Return on an empty line ends what it began: the step, then the list; a phone puts its keyboard away.
    if (row.classList.contains("is-step")) row.classList.remove("is-step");
    else if (typing) line.focus();
    else it.blur();
    return;
  }
  const under = row.nextElementSibling;
  const step = row.classList.contains("is-step") || Boolean(under && under.classList.contains("is-step"));
  const note = row.classList.contains("is-note") || /^>\s/.test(it.value);
  if (!fresh && !from.trim() && to.trim()) {
    open(row, { before: true, step: row.classList.contains("is-step") }); // at the start of a line: one above it
    return;
  }
  if (to.trim()) {
    it.value = from.trimEnd();
    grow(it);
  }
  const next = open(row, { words: to.trim() ? to.trimStart() : "", step, note });
  if (fresh) commit(row);
  else save(it);
  return next;
}

document.addEventListener("keydown", (event) => {
  const it = event.target.closest && event.target.closest("textarea.todo-words");
  if (!it || event.isComposing || event.keyCode === 229) return;
  const row = it.closest(".todo-row");
  const mod = event.ctrlKey || event.metaKey;
  // Ctrl+B, Ctrl+I: the selection between ** or *.
  if (mod && (event.key === "b" || event.key === "i")) {
    event.preventDefault();
    const mark = event.key === "b" ? "**" : "*";
    const [a, z] = [it.selectionStart, it.selectionEnd];
    it.value = it.value.slice(0, a) + mark + it.value.slice(a, z) + mark + it.value.slice(z);
    it.setSelectionRange(a + mark.length, z + mark.length);
    grow(it);
    return;
  }
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    if (mod && row) row.querySelector(".todo-tick button")?.click(); // Ctrl+Enter: the line done
    else if (row) ret(it, row);
    else if (it.value.trim()) form.requestSubmit();
    else it.blur();
    return;
  }
  if (event.key === "Backspace" && it.selectionStart === 0 && it.selectionEnd === 0 && row) {
    if (row.classList.contains("is-step")) {
      event.preventDefault();
      level(row, false);
    } else if (!it.value) {
      event.preventDefault();
      const up = field(row.previousElementSibling);
      remove(row);
      if (up) caret(up);
      else line.focus();
    }
    return;
  }
  if (event.key === "Tab" && !row) {
    // In the last line a step is typed "- ": Tab writes it, Shift+Tab takes it away, and past that they go on.
    if (event.shiftKey ? !STEP.test(it.value) : STEP.test(it.value)) return;
    event.preventDefault();
    it.value = event.shiftKey ? it.value.slice(2) : `- ${it.value}`;
    grow(it);
    return;
  }
  if (event.key === "Tab" && row) {
    const [step, todo] = [row.classList.contains("is-step"), !row.matches(".is-heading, .is-note")];
    if (event.shiftKey ? !step : step || !todo || !row.previousElementSibling) return;
    event.preventDefault();
    level(row, !event.shiftKey);
    return;
  }
  if ((event.key === "ArrowUp" || event.key === "ArrowDown") && !mod && !event.shiftKey && !event.altKey) {
    const down = event.key === "ArrowDown";
    if (down && !menu.hidden && menu.contains(menu.firstElementChild)) {
      event.preventDefault();
      menu.querySelector("button").focus();
      return;
    }
    const one = it.clientHeight - 16 < 1.6 * parseFloat(getComputedStyle(it).lineHeight);
    if (!one && it.selectionStart !== (down ? it.value.length : 0)) return;
    const all = [...document.querySelectorAll("#todo-rows textarea.todo-words, #todo-line")];
    const to = all[all.indexOf(it) + (down ? 1 : -1)];
    if (!to) return;
    event.preventDefault();
    caret(to, Math.min(it.selectionStart, to.value.length));
  }
  if (event.key === "Escape") {
    if (menu.hidden) it.blur();
    menu.hidden = true;
  }
});

// A step of the line above, or a line of its own again: seen at once, then kept.
function level(row, step) {
  row.classList.toggle("is-step", step);
  if (!row.dataset.id) return;
  const [id, how] = [row.dataset.id, step ? "indent" : "outdent"];
  post(`${place()}/${id}/change`, () => ({ how }), { undo: () => row.classList.toggle("is-step", !step) });
}

// -- "/": the kinds, one button each -----------------------------------------------------------
const menu = document.createElement("div");
menu.className = "todo-slash";
menu.hidden = true;
menu.setAttribute("role", "listbox");
let asked = line; // the field "/" was typed in
for (const key of document.querySelectorAll("#todo-keys > span")) {
  const kbd = key.querySelector("kbd");
  const mark = kbd ? kbd.textContent.trim() : "";
  const prefix = { "#": "# ", ">": "> ", "?": "? ", "-": "- " }[mark];
  if (!prefix) continue;
  const b = document.createElement("button");
  b.type = "button";
  b.setAttribute("role", "option");
  const k = document.createElement("kbd");
  k.textContent = mark;
  b.append(k, document.createTextNode(" " + key.textContent.replace(mark, "").trim()));
  b.addEventListener("click", () => {
    const row = asked.closest(".todo-row");
    asked.value = row && prefix === "- " ? "" : prefix;
    if (row && prefix === "- ") row.classList.add("is-step");
    grow(asked);
    menu.hidden = true;
    caret(asked);
  });
  menu.append(b);
}
document.addEventListener("input", (event) => {
  const it = event.target;
  if (!it.matches || !it.matches("#todo-line, .is-new .todo-words")) return;
  menu.hidden = it.value !== "/";
  if (menu.hidden) return;
  asked = it;
  const body = it.closest(".todo-body");
  if (body) body.append(menu);
  else form.after(menu);
});
document.addEventListener("focusout", (event) => {
  if (event.target === asked) setTimeout(() => !menu.contains(document.activeElement) && (menu.hidden = true), 150);
});

// -- the line tapped: what it can do shows under it (style.css), until another is tapped ----------
let closing = 0;
function show(row) {
  clearTimeout(closing);
  document.querySelectorAll(".todo-row.is-open").forEach((r) => r !== row && r.classList.remove("is-open"));
  if (row) row.classList.add("is-open");
}
document.addEventListener("focusin", (event) => {
  const row = event.target.closest && event.target.closest(".todo-row[data-id]");
  if (row ? event.target.matches("textarea, summary") : event.target.matches("textarea")) show(row);
});
document.addEventListener("pointerup", (event) => {
  if (!document.querySelector(".todo-row.is-open") || event.target.closest?.(".todo-row.is-open, .toast")) return;
  // Not before the tap has done what it was for: the lines below would move from under the finger.
  clearTimeout(closing);
  closing = setTimeout(() => show(null), 400);
});

// Come from a line on Today: that line, open.
if (/^#t-\w+$/.test(location.hash)) show(document.getElementById(location.hash.slice(1)));

// A keyboard at hand starts on the new line, when it can be seen without moving the page.
if (line && typing && line.getBoundingClientRect().bottom < innerHeight && !location.hash) {
  line.focus({ preventScroll: true });
}

// -- dragging (D202) --------------------------------------------------------------------------------
function send(action, fields) {
  // A form like the page's own, sent in the background by ui.js.
  const f = document.createElement("form");
  f.method = "post";
  f.action = action;
  f.dataset.async = "";
  f.dataset.quiet = "";
  f.dataset.region = "#todo, #todo-count, #todo-done, #todo-side, #hq-top";
  f.hidden = true;
  for (const [name, value] of Object.entries({ ...on(), ...fields })) {
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = name;
    input.value = value;
    f.appendChild(input);
  }
  document.body.appendChild(f);
  f.requestSubmit();
  setTimeout(() => f.remove(), 4000);
}
let dragged = null;
document.addEventListener("pointerdown", (event) => {
  const grip = event.target.closest && event.target.closest(".todo-grip");
  if (grip && grip.closest(".todo-row[data-pos]")) grip.closest(".todo-row").draggable = true;
});
document.addEventListener("dragstart", (event) => {
  const item = event.target.closest && event.target.closest(".todo-row[data-pos], .todo-cardrow");
  if (!item) return;
  dragged = item;
  item.classList.add("is-dragging");
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", item.dataset.id);
});
document.addEventListener("dragend", () => {
  if (dragged) {
    dragged.classList.remove("is-dragging");
    if (dragged.classList.contains("todo-row")) dragged.draggable = false;
  }
  dragged = null;
  document.querySelectorAll(".is-drop-above, .todo-col.is-over").forEach((n) => n.classList.remove("is-drop-above", "is-over"));
});
document.addEventListener("dragover", (event) => {
  if (!dragged) return;
  const target = dragged.classList.contains("todo-row")
    ? event.target.closest && event.target.closest(".todo-row[data-pos]")
    : event.target.closest && event.target.closest(".todo-col[data-drop]");
  if (!target || target === dragged) return;
  if (target.classList.contains("todo-col") && !target.dataset.drop) return;
  event.preventDefault();
  document.querySelectorAll(".is-drop-above, .todo-col.is-over").forEach((n) => n.classList.remove("is-drop-above", "is-over"));
  target.classList.add(target.classList.contains("todo-col") ? "is-over" : "is-drop-above");
});
document.addEventListener("drop", (event) => {
  if (!dragged) return;
  const row = event.target.closest && event.target.closest(".todo-row[data-pos]");
  const col = event.target.closest && event.target.closest(".todo-col[data-drop]");
  event.preventDefault();
  if (dragged.classList.contains("todo-row") && row && row !== dragged) {
    const from = Number(dragged.dataset.pos);
    const at = Number(row.dataset.pos);
    // Before the line it is dropped on.
    send(`${place()}/${dragged.dataset.id}/change`, { how: "to", to: String(from < at ? at - 1 : at) });
  } else if (dragged.classList.contains("todo-cardrow") && col && col.dataset.drop) {
    send(`${place()}/${dragged.dataset.id}/day`, { day: col.dataset.drop, back: "board" });
  }
});
document.addEventListener("pointerdown", (event) => {
  const card = event.target.closest && event.target.closest(".todo-cardrow");
  if (card && !event.target.closest("button, a, input")) card.draggable = true;
});
