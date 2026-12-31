// A plan's screens at once (DECISIONS.md D325), with the service worker (sw.js):
//
// - A screen shown from the copy kept on this device asks the worker whether the server's has
//   changed since. If it has, the page is loaded again, from the answer the worker already
//   has, so in a blink; not while something is being pressed, typed or read in a sheet.
// - An app left open and come back to asks the same, so that this morning's Today is not
//   what the afternoon starts from.
// - A tab lights up as it is touched, and what it opens is asked for then, before the tap
//   ends; the other tabs' screens are asked for once this one is at rest.
//
// Without a service worker (a private window, an old browser) every page is the server's.

const root = document.documentElement;
const worker = navigator.serviceWorker;
const address = location.origin + location.pathname + location.search;
const LEFT = 5 * 60_000; // ms after which a page come back to is asked for again
const AT_REST = 1500; // ms after a page's arrival at which the others are asked for
let made = Number(root.dataset.kept) || Date.now(); // when what the page says was the server's answer
let pressed = 0;

for (const kind of ["pointerdown", "keydown"]) {
  addEventListener(kind, (event) => {
    if (kind === "keydown" || event.target.closest("a, button, input, select, textarea, summary, label, [role=button], .cal-col, .cal-block")) pressed = Date.now();
  }, { capture: true, passive: true });
}

// Whether loading the page again would take something away from whoever is on it.
function busy() {
  if (Date.now() - pressed < 20_000 || document.hidden || "swipe" in root.dataset) return true; // or on its way to the next (D401)
  if (document.querySelector(":popover-open, dialog[open]")) return true;
  if (document.activeElement?.matches("input, textarea, select, [contenteditable]")) return true;
  return [...document.querySelectorAll("input, textarea")].some((f) =>
    f.type === "checkbox" || f.type === "radio" ? f.checked !== f.defaultChecked : f.type !== "hidden" && f.value !== f.defaultValue,
  );
}

// At most one in ten seconds for a page, whatever the worker says: a page that changed at every answer
// would otherwise load again for ever.
function loadAgain() {
  const mark = `cps:again:${address}`;
  try {
    if (Date.now() - Number(sessionStorage.getItem(mark)) < 10_000) return;
    sessionStorage.setItem(mark, String(Date.now()));
  } catch {
    return;
  }
  location.reload();
}

export function ask(message) {
  if (!worker?.controller) return Promise.resolve("unknown");
  return new Promise((resolve) => {
    const line = new MessageChannel();
    line.port1.onmessage = (event) => resolve(event.data);
    worker.controller.postMessage(message, [line.port2]);
  });
}

async function heard(answer) {
  const said = await answer;
  if (said === "offline") dispatchEvent(new Event("offline")); // the network's gone, whatever the device believes
  if (said === "same") made = Date.now();
  if (said === "changed" && !busy()) loadAgain();
}

if (root.dataset.kept) heard(ask({ renewed: { address, page: root.dataset.page } }));

// Today's line at now (D171), moved on from where it was when the page was made, by the hours under it.
let moved = Date.now();
function moveNow(since) {
  const line = document.querySelector(".dl-now");
  const at = (node) => Number(node.className.match(/dl-x(\d+)/)?.[1]);
  const hours = line ? [...line.parentElement.querySelectorAll(".dl-hours span")] : [];
  if (hours.length < 2) return;
  const [first, last] = [hours[0], hours[hours.length - 1]];
  const perMinute = (at(last) - at(first)) / ((Number(last.textContent) - Number(first.textContent)) * 60);
  const x = Math.min(100, Math.round(at(line) + (perMinute * (Date.now() - since)) / 60_000));
  line.className = `dl-now dl-x${x}`;
  moved = Date.now();
}
if (root.dataset.kept) moveNow(made);

// Come back to, after a while or by the browser's own Back: asked for again.
function backTo() {
  if (document.hidden || !root.dataset.page) return;
  if (Date.now() - moved > LEFT) moveNow(moved);
  heard(ask({ again: { address, page: root.dataset.page } }));
}
document.addEventListener("visibilitychange", () => {
  const another = new Date(made).toDateString() !== new Date().toDateString();
  if (another || Date.now() - made > LEFT) backTo();
});
addEventListener("pageshow", (event) => event.persisted && backTo());

// -- the tabs --------------------------------------------------------------------------

const tabs = [...document.querySelectorAll(".tabbar a, .topbar-courses")]; // and the courses, in the top bar (D331)
const beside = [...document.querySelectorAll(".you-tabs a:not([aria-current])")]; // You's other page (D332)

for (const tab of [...tabs, ...beside])
  tab.addEventListener("pointerdown", (event) => {
    if (event.isPrimary && event.button === 0) worker?.controller?.postMessage({ tap: tab.href });
  }, { passive: true });
for (const tab of tabs) {
  tab.addEventListener("click", (event) => {
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey) return;
    for (const other of tabs) other.removeAttribute("aria-current");
    tab.setAttribute("aria-current", "page");
  });
}
// Back on a page the browser kept as it was left: its own tab again.
const own = tabs.findIndex((tab) => tab.hasAttribute("aria-current"));
addEventListener("pageshow", (event) => {
  if (!event.persisted) return;
  tabs.forEach((tab, i) => (i === own ? tab.setAttribute("aria-current", "page") : tab.removeAttribute("aria-current")));
});

// This one's too, last: the first page of all was shown before there was a worker to keep it.
function askForThem() {
  if (document.hidden || navigator.connection?.saveData || !tabs.length) return;
  const all = [...new Set([...beside, ...tabs].map((tab) => tab.href))];
  worker?.controller?.postMessage({ ahead: [...all.filter((href) => href !== address), ...all.filter((href) => href === address)] });
}
const rested = () => setTimeout(askForThem, AT_REST);
if (document.readyState === "complete") rested();
else addEventListener("load", rested, { once: true });
