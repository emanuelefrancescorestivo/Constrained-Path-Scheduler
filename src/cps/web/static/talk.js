// What people say to each other (D409): "Answer" puts a comment under another from the one box on the page, and an
// "@" in a field that may name somebody offers who it can be. Who that is comes from the server (names.json), asked
// for at the first "@"; without this script "Answer" loads the page with the box ready, and a name is typed whole.
import { t } from "./i18n.js";

const token = location.pathname.split("/")[2];

// -- answering ------------------------------------------------------------------

document.addEventListener("click", (event) => {
  const answer = event.target.closest("[data-answer]");
  const off = event.target.closest("[data-answer-off]");
  const form = document.getElementById("comment-form");
  if (!form || (!answer && !off) || event.metaKey || event.ctrlKey) return;
  event.preventDefault();
  const said = form.querySelector("[data-answering]");
  const field = form.elements.body;
  form.elements.answers.value = answer ? answer.dataset.answer : "";
  said.hidden = !answer;
  if (answer) {
    said.querySelector("[data-to]").textContent = `@${answer.dataset.to}`;
    // An answer to an answer stands beside it: whom it is for is named, and told.
    const under = answer.closest(".said-under");
    if (under && !field.value.trim()) field.value = `@${answer.dataset.to} `;
  }
  field.focus({ preventScroll: true });
  field.setSelectionRange(field.value.length, field.value.length);
  form.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
});

// -- names ----------------------------------------------------------------------

const SHOWN = 5;
let people = null;
const everyone = () => (people ||= fetch(`/p/${token}/names.json`).then((answer) => (answer.ok ? answer.json() : [])).catch(() => []));

// The "@" being written where the cursor is: what is typed of it, and where it begins.
function writing(field) {
  const before = field.value.slice(0, field.selectionEnd);
  const found = /(?:^|[^\w@./-])@([A-Za-z0-9_.]{0,20})$/.exec(before);
  return found && { typed: found[1].toLowerCase(), from: before.length - found[1].length };
}

let list = null; // the one open, of the field being written in

function close() {
  list?.node.remove();
  list?.field.removeAttribute("aria-activedescendant");
  list = null;
}

function choose(handle) {
  const { field } = list;
  const at = writing(field);
  close();
  if (!at) return;
  const rest = field.value.slice(field.selectionEnd);
  field.value = `${field.value.slice(0, at.from)}${handle}${/^\s/.test(rest) ? "" : " "}${rest}`;
  const end = at.from + handle.length + 1;
  field.focus();
  field.setSelectionRange(end, end);
  field.dispatchEvent(new Event("input", { bubbles: true })); // a field as tall as its words
}

function mark(index) {
  const rows = [...list.node.children];
  list.index = (index + rows.length) % rows.length;
  rows.forEach((row, i) => row.setAttribute("aria-selected", String(i === list.index)));
  list.field.setAttribute("aria-activedescendant", rows[list.index].id);
}

async function offer(field) {
  const at = writing(field);
  if (!at) return close();
  const all = await everyone();
  const now = writing(field); // the next letters may have come meanwhile
  const found = now && all.filter((p) => p.handle.toLowerCase().startsWith(now.typed)).slice(0, SHOWN);
  const whole = found?.length === 1 && found[0].handle.toLowerCase() === now.typed;
  if (!found?.length || whole || document.activeElement !== field) return close();
  close();
  const node = document.createElement("ul");
  node.className = "names";
  node.setAttribute("role", "listbox");
  node.setAttribute("aria-label", t("People you can name"));
  found.forEach((person, i) => {
    const row = document.createElement("li");
    row.id = `name-${i}`;
    row.setAttribute("role", "option");
    const face = document.createElement("span");
    face.className = `avatar avatar-xs ${person.hue}`;
    face.setAttribute("aria-hidden", "true");
    face.textContent = person.initial;
    const words = document.createElement("span");
    const name = document.createElement("b");
    name.textContent = `@${person.handle}`;
    const where = document.createElement("small");
    where.textContent = person.university;
    words.append(name, where);
    row.append(face, words);
    // Pressed, not clicked: a click would take the field's cursor and the phone's keyboard first.
    row.addEventListener("pointerdown", (event) => {
      event.preventDefault();
      choose(person.handle);
    });
    node.append(row);
  });
  // On the field and not under it, where a phone's keyboard is.
  const box = field.offsetParent || document.body;
  box.append(node);
  node.style.left = `${field.offsetLeft}px`;
  node.style.bottom = `${box.clientHeight - field.offsetTop + 4}px`;
  list = { field, node, index: 0, found };
  mark(0);
}

const names = (target) => target instanceof Element && target.closest("textarea[data-names], input[data-names], .log-form textarea");
document.addEventListener("input", ({ target }) => names(target) && offer(target));
document.addEventListener("focusout", ({ target }) => list && target === list.field && close());
document.addEventListener("keydown", (event) => {
  if (!list || event.target !== list.field) return;
  if (event.key === "ArrowDown") mark(list.index + 1);
  else if (event.key === "ArrowUp") mark(list.index - 1);
  else if (event.key === "Enter" || event.key === "Tab") choose(list.found[list.index].handle);
  else if (event.key === "Escape") close();
  else return;
  event.preventDefault();
  event.stopPropagation();
}, true);
