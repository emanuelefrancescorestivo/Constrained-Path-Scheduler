// D244: point at something on the page and say what about it. "Point at something" (the footer) or
// the "." key starts it; the part under the pointer is outlined; a tap chooses it and the sheet
// (#point-sheet in base.html) opens, saying what was chosen. The hint at the top stays while one
// points and stops it when tapped (a phone has no Esc key); Esc stops it too. What is sent with the words:
// where the part is on the page (a short CSS path), its words, the screen's size and theme. Without
// this script the footer's "Send feedback" still writes to the owner.
const sheet = document.getElementById("point-sheet");
let picking = false;
let outlined = null;
let hint = null;

function pathOf(element) {
  const parts = [];
  for (let el = element; el && el !== document.body && parts.length < 6; el = el.parentElement) {
    let part = el.tagName.toLowerCase();
    if (el.id) {
      parts.unshift(`${part}#${el.id}`);
      break;
    }
    const classes = [...el.classList].filter((c) => !c.startsWith("point-")).slice(0, 2);
    if (classes.length) part += `.${classes.join(".")}`;
    const twins = el.parentElement ? [...el.parentElement.children].filter((c) => c.tagName === el.tagName) : [];
    if (twins.length > 1) part += `:nth-of-type(${twins.indexOf(el) + 1})`;
    parts.unshift(part);
  }
  return parts.join(" > ");
}

function wordsOf(element) {
  const said = element.innerText || element.getAttribute("aria-label") || element.getAttribute("alt") || element.value || "";
  return said.replace(/\s+/g, " ").trim().slice(0, 200);
}

function outline(element) {
  if (outlined) outlined.classList.remove("point-outline");
  outlined = element;
  if (outlined) outlined.classList.add("point-outline");
}

function stop() {
  picking = false;
  outline(null);
  hint?.remove();
  hint = null;
  document.documentElement.classList.remove("is-pointing");
}

function start() {
  if (!sheet) return;
  picking = true;
  document.documentElement.classList.add("is-pointing");
  hint = document.createElement("button");
  hint.type = "button";
  hint.className = "point-hint";
  hint.textContent = sheet.dataset.picking;
  document.body.append(hint);
}

function choose(element) {
  stop();
  const form = sheet.querySelector("form");
  const dark = matchMedia("(prefers-color-scheme: dark)").matches;
  const theme = document.documentElement.dataset.theme || (dark ? "dark" : "light");
  const target = { path: pathOf(element), text: wordsOf(element), size: `${innerWidth}×${innerHeight}`, theme };
  form.elements.target.value = JSON.stringify(target);
  form.elements.from.value = location.pathname;
  document.getElementById("point-what").textContent = target.text ? `«${target.text}»` : target.path;
  sheet.showPopover();
  form.elements.body.focus();
}

if (sheet) {
  // The links to start show once this script runs (a class, not `hidden`: Today's panel is swapped in place).
  document.documentElement.classList.add("can-point");
  document.addEventListener("click", (event) => {
    const starter = event.target.closest("[data-point]");
    if (starter && !picking) {
      event.preventDefault();
      start();
      return;
    }
    if (!picking || sheet.contains(event.target)) return;
    event.preventDefault();
    event.stopPropagation();
    if (event.target.closest(".point-hint")) stop();
    else choose(event.target);
  }, true);
  document.addEventListener("pointerover", (event) => {
    if (picking && !sheet.contains(event.target) && !event.target.closest(".point-hint")) outline(event.target);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && picking) stop();
    const typing = event.target.closest("input, textarea, select, [contenteditable]");
    if (event.key === "." && !typing && !event.metaKey && !event.ctrlKey && !event.altKey && !picking) start();
  });
}

// The owner's inbox (D244): "Copy for Claude" copies the unread messages as one text, to paste into
// a conversation with Claude Code. Without a clipboard the text stays selectable in its box.
for (const button of document.querySelectorAll("[data-copy-from]")) {
  button.hidden = !(navigator.clipboard && window.isSecureContext);
  button.addEventListener("click", async () => {
    const source = document.querySelector(button.dataset.copyFrom);
    try {
      await navigator.clipboard.writeText(source.value);
      button.textContent = button.dataset.copied;
    } catch {
      source.select();
    }
  });
}
