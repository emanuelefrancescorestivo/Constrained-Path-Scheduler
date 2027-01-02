// The app on a phone's home screen (DECISIONS.md D33), on every page:
// - registers the service worker (sw.js), which keeps the pages for offline use;
// - says when the network is gone, and that the page shown is the last copy;
// - offers to install the app: the browser's own prompt where there is one
//   (Chrome, Edge, Android), else, on an iPhone or iPad, how to do it from Safari's
//   Share menu. Elements marked data-install... stay hidden without this script;
//   the settings page says in words how to install from the browser's menu.
// - after "Delete my plan", asks the worker to forget that plan's copies;
// - remembers, on this device only, the plan last opened, so that an invitation
//   link can offer to join with it (D40); forgets it with the plan;
// - asks for the icon to install: graphite when the device is in dark mode (D74), in the
//   look's colour (D339), and the one this device has once it has the app;
// - puts on that icon the number of today's sessions still to do (D427).
import { t } from "./i18n.js";

const root = document.documentElement;
const standalone = window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
const apple = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

try {
  if (document.body.dataset.plan) localStorage.setItem("cps:plan", document.body.dataset.plan);
  const gone = document.body.dataset.forget;
  if (gone && localStorage.getItem("cps:plan") === gone) localStorage.removeItem("cps:plan");
} catch {
  /* storage blocked: an invitation link then says how to join from the plan */
}

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register(`/sw.js?lang=${encodeURIComponent(root.lang || "en")}`).catch(() => {
    /* a private window, an old browser: the site works as a site */
  });
  const forget = document.body.dataset.forget;
  if (forget) {
    navigator.serviceWorker.ready.then((worker) => worker.active && worker.active.postMessage({ forget })).catch(() => {});
  }
}

// -- offline ---------------------------------------------------------------------

let banner = null;
function showOffline() {
  root.classList.add("offline");
  if (banner) return;
  banner = document.createElement("p");
  banner.className = "offline-banner";
  banner.setAttribute("role", "status");
  banner.textContent = t("You are offline. This is your plan as it was when you last opened it; changes wait for the network.");
  document.body.prepend(banner);
}
function showOnline() {
  root.classList.remove("offline");
  if (banner) banner.remove();
  banner = null;
}
addEventListener("offline", showOffline);
addEventListener("online", showOnline);
if (!navigator.onLine) showOffline();

// -- install ---------------------------------------------------------------------

const DISMISSED = "cps:install-dismissed";
const dismissed = () => {
  try {
    return Boolean(localStorage.getItem(DISMISSED));
  } catch {
    return false;
  }
};
let prompt = null;

function reveal() {
  if (standalone) return;
  document.querySelectorAll("[data-install]").forEach((b) => { b.hidden = !prompt; });
  document.querySelectorAll("[data-install-ios]").forEach((p) => { p.hidden = !(apple && !prompt); });
  const card = document.querySelector("[data-install-card]");
  if (card) card.hidden = dismissed() || !(prompt || apple);
}

addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault(); // shown when the student asks, not by the browser at once
  prompt = event;
  keepIcon(null); // not on this device, or no longer
  reveal();
});
addEventListener("appinstalled", () => {
  prompt = null;
  keepIcon(lookIcon());
  document.querySelectorAll("[data-install-card]").forEach((c) => { c.hidden = true; });
});

document.addEventListener("click", async (event) => {
  if (event.target.closest("[data-install]") && prompt) {
    prompt.prompt();
    await prompt.userChoice.catch(() => null);
    prompt = null;
    reveal();
  } else if (event.target.closest("[data-install-dismiss]")) {
    try {
      localStorage.setItem(DISMISSED, "1");
    } catch {
      /* not kept: it shows again next time */
    }
    const card = document.querySelector("[data-install-card]");
    if (card) card.hidden = true;
  }
});

if (standalone) root.classList.add("standalone");
reveal();

// -- the icon a phone installs (D74, D339) -----------------------------------------
// White, or graphite in dark mode; in a colour chosen for the app, or drawn for this opening
// (D338), that colour's. The page asks for its plan's already; what only the device knows is
// added here: its dark mode, the look drawn. An iPhone keeps the icon an app is added with.
// Chrome may change an installed one, and asks first, in the app's menu: so once the app is
// installed another icon is asked for only when the student has chosen one, a colour or a side,
// never because night has come or another look was drawn.

const ICON = "cps:icon"; // the one this device installed: { dark, colour }
const darkMode = window.matchMedia("(prefers-color-scheme: dark)");

// The look's icon on a side: this page's, the device's where the plan follows it.
function lookIcon(dark = root.dataset.theme ? root.dataset.theme === "dark" : darkMode.matches) {
  return { dark, colour: document.body.dataset[dark ? "iconDark" : "iconLight"] || "" };
}

function keptIcon() {
  try {
    return JSON.parse(localStorage.getItem(ICON));
  } catch {
    return null; // nothing kept, or storage blocked: the look's
  }
}

function keepIcon(icon) {
  try {
    if (icon) localStorage.setItem(ICON, JSON.stringify(icon));
    else localStorage.removeItem(ICON);
  } catch {
    /* storage blocked: the browser may offer the look's icon now and then */
  }
  askForIcon();
}

function askForIcon() {
  const look = lookIcon();
  const kept = keptIcon();
  const { theme, drawn } = root.dataset;
  const { dark, colour } = !kept ? look : drawn ? kept : lookIcon(theme ? look.dark : kept.dark);
  const manifest = document.querySelector('link[rel="manifest"]');
  if (manifest) {
    const asked = new URLSearchParams([...(dark ? [["look", "dark"]] : []), ...(colour ? [["colour", colour]] : [])]).toString();
    const url = new URL(manifest.href).pathname + (asked && `?${asked}`);
    if (manifest.getAttribute("href") !== url) manifest.setAttribute("href", url);
  }
  // What is added by hand, on an iPhone, and what Appearance shows, is always the look's.
  const end = (look.colour && `-${look.colour}`) + (look.dark ? "-dark" : "");
  for (const element of document.querySelectorAll('link[rel="apple-touch-icon"], img[data-app-icon]')) {
    const name = element.matches("link") ? "href" : "src";
    element.setAttribute(name, element.getAttribute(name).replace(/(apple-touch-icon|icon-192)[^/]*$/, `$1${end}.png`));
  }
  // Appearance says what changes the one on this device.
  const how = kept || standalone ? ("onbeforeinstallprompt" in window ? (drawn ? "drawn" : "offer") : "again") : "add";
  for (const line of document.querySelectorAll("[data-icon-how]")) line.hidden = line.dataset.iconHow !== how;
}

// An app installed before its icon was kept has the white one, or the graphite one.
if (standalone && !keptIcon()) keepIcon({ dark: darkMode.matches, colour: "" });
else askForIcon();
darkMode.addEventListener("change", askForIcon);
new MutationObserver(askForIcon).observe(root, { attributes: true, attributeFilter: ["data-drawn"] });

// -- the number on the icon (D427) ---------------------------------------------------
// Today's study sessions still to do, as the page says them, "2026-10-14 2". Where the browser can: a computer's
// with the app installed, an iPhone's from the home screen with its notifications on. The newest thing the server
// said counts: a screen kept on this device (D325) may be older than the last session ticked off, or yesterday's.

const COUNTED = "cps:counted"; // when the number now on the icon was the server's

function countOnIcon(page, at) {
  const [day, number] = (page.body.dataset.onIcon || "").split(" ");
  if (!number || !navigator.setAppBadge) return;
  try {
    if (at < Number(localStorage.getItem(COUNTED))) return;
    localStorage.setItem(COUNTED, String(at));
  } catch {
    /* storage blocked: what this page says, then */
  }
  const now = new Date();
  const today = [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
  const left = day === today ? Number(number) : 0;
  (left ? navigator.setAppBadge(left) : navigator.clearAppBadge()).catch(() => {
    /* not installed here, or notifications are off: no number */
  });
}

countOnIcon(document, Number(root.dataset.kept) || Date.now());
document.addEventListener("cps:page", ({ detail }) => countOnIcon(detail.page, Date.now())); // an answer put in place (ui.js)
if (document.body.dataset.forget) navigator.clearAppBadge?.().catch(() => {}); // the plan is gone
