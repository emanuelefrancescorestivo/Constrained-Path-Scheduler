// The service worker (DECISIONS.md D33, D325): what makes the app installable, lets it
// open without a network, and shows its screens at once. Served from /sw.js so that it may
// answer for the whole site. It decides nothing about a plan: it only keeps copies.
//
// - The app's own files are named under a version and never change under that name
//   (D106), so the copy kept is the file: nothing is asked for again, nor written again.
//   So are the live icon (/icon/..., D74) and the students' avatars (/face/..., D403). A file under its plain name is asked of the
//   server first, as an update must show on the first visit after it (AUDIT 67).
// - A screen of a plan the server says may be kept (its X-Page header names what it says)
//   is shown at once from the copy made earlier the same day, and asked for again behind
//   it; the page is told when what it shows has changed since, and shows the new one
//   (fresh.js). Whatever is sent from this device (a form, a tick) drops every such copy,
//   so a screen opened after a change is the server's. The screens a tab away are asked
//   for ahead, once the page shown is at rest.
// - A plan's other pages (/p/...) and the calendar's data are asked of the server first;
//   a copy of every page's last answer is kept, on this device only, and shown when there
//   is no network. The page then says it is offline (pwa.js). The owner's dashboard (D317)
//   is not a plan's page to study from, and no copy of it is kept.
// - Anything else (the home page, forms sent, the review page) goes to the network
//   as if this worker were not here; a page that cannot be reached and has no copy
//   is the offline page.
// - A reminder pushed by the server (D38) is shown as a notification; tapping it
//   opens the plan, in a window already open if there is one.

const VERSION = "v6";
// The offline page in the language of the page that registered this worker
// (pwa.js passes it); a new language registers the worker again.
const LANG = new URL(self.location).searchParams.get("lang") || "en";
const OFFLINE = `/offline?lang=${encodeURIComponent(LANG)}`;
const SHELL = `shell-${VERSION}-${LANG}`;
const READY = `ready-${VERSION}-${LANG}`; // the screens that may be shown at once, of this release
const PAGES = "pages";
const KEEP_PAGES = 60; // a plan's pages kept for offline, the oldest dropped first
const KEEP_READY = 40; // and those that may be shown at once
const UNKEPT = /^\/p\/[^/]+\/(dashboard|file)(\/|$)/;
const PATIENCE = 3000; // ms to wait for the server's copy of a file before the kept one
const YOUNG = 3000; // ms a copy is as good as the server's answer: just asked for, or just told to the page
const SETTLING = 1500; // ms after something was sent in which an answer may still be from before it
const ROUND = 60000; // ms between two rounds of asking for the screens a tab away
// Sent without changing what any screen says: an error's report, a running timer's heartbeat.
const SILENT = /^\/(errors|speed)$|\/focus\/beat$/;
// Of the garden only the seedling: what grows with a streak is fetched when it has grown (D394).
const SHELL_FILES = [
  OFFLINE,
  "/static/style.css",
  "/static/skies.css",
  "/static/errors.js",
  "/static/trail.js",
  "/static/motion.js",
  "/static/ui.js",
  "/static/app.js",
  "/static/calendar.js",
  "/static/i18n.js",
  "/static/pwa.js",
  "/static/fresh.js",
  "/static/keyboard.js",
  "/static/swipe.js",
  "/static/icons/icon.svg",
  "/static/icons/icon-192.png",
  "/static/fonts/plus-jakarta-sans-latin.woff2",
  "/static/garden/seedling.webp",
];

self.addEventListener("install", (event) => {
  // Named under this release's version by the server (D106), so what the browser already has of them is
  // right: the page that brought this worker has just fetched most, and nothing is downloaded twice.
  event.waitUntil(caches.open(SHELL).then((cache) => cache.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  const old = (name) => /^(shell|ready)-/.test(name) && name !== SHELL && name !== READY;
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(names.filter(old).map((n) => caches.delete(n))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("message", (event) => {
  const { forget, ahead, beside, tap, renewed, again } = event.data || {};
  const port = event.ports && event.ports[0];
  if (forget) event.waitUntil(forgetPlan(forget)); // after "Delete my plan"
  if (tap) event.waitUntil(askAhead(tap, "tap")); // a tab touched, about to be opened
  if (ahead) event.waitUntil(round(ahead));
  // The places a finger away (D401), whenever there is no copy of them to show; and the page is told once there is.
  if (beside && port) event.waitUntil(Promise.all(beside.map((address) => askAhead(address, "1"))).then(() => port.postMessage("there")));
  // Whether a page shown from its copy has changed since; `again` asks for it anew (back on a page left open).
  if (renewed && port) event.waitUntil(changedSince(renewed).then((say) => port.postMessage(say)));
  if (again && port) event.waitUntil(renew(again.address, again.page).then((say) => port.postMessage(say)));
});

async function forgetPlan(token) {
  for (const name of [PAGES, READY]) {
    const cache = await caches.open(name);
    for (const request of await cache.keys()) {
      if (new URL(request.url).pathname.startsWith(`/p/${token}`)) await cache.delete(request);
    }
  }
}

// -- the screens shown at once (D325) ------------------------------------------------

let release = VERSION.slice(VERSION.indexOf("-") + 1); // the one whose screens are kept
let wrote = 0; // when something was last sent from this device
let clearing = Promise.resolve();
let lastRound = 0;
const renewing = new Map(); // address -> what asking again for it says: "same", "changed", "unknown"
const coming = new Map(); // address -> a screen being asked for ahead

function written() {
  wrote = Date.now();
  clearing = caches.delete(READY);
  // Whoever holds a page read from one (swipe.js) reads it again.
  self.clients.matchAll({ type: "window" }).then((pages) => pages.forEach((page) => page.postMessage({ written: true }))).catch(() => {});
  return clearing;
}

const today = (at) => new Date(at).toDateString() === new Date().toDateString();

// The copy of a screen that may be shown at once: made today, after the last change sent from here.
async function readyCopy(address) {
  await clearing;
  const copy = await (await caches.open(READY)).match(address);
  if (!copy) return null;
  const asked = Number(copy.headers.get("X-Kept"));
  return today(asked) && asked > wrote ? { copy, asked, page: copy.headers.get("X-Page") } : null;
}

// Keeps an answer as a screen's copy if the server says it may be, else drops the one there is.
async function makeReady(address, response, asked) {
  if (response.headers.get("X-Changed")) await written(); // opening it changed what the others say (D331)
  const theirs = response.headers.get("X-Release");
  if (theirs && theirs !== release) {
    // The app was updated (AUDIT 258): every copy shows it as it was. They go together, so that the next tab
    // opens as this screen will, and the new release's worker is asked for now, not at some later visit.
    release = theirs;
    await caches.delete(READY);
    self.registration.update().catch(() => {});
  }
  const cache = await caches.open(READY);
  const page = response.ok && !response.redirected && response.headers.get("X-Page");
  if (!page) return cache.delete(address);
  const text = await response.text();
  if (asked <= wrote + SETTLING) return cache.delete(address).then(() => false);
  const headers = new Headers();
  for (const [name, value] of response.headers) {
    if (!/^(content-(encoding|length)|transfer-encoding|set-cookie|vary|date)$/i.test(name)) headers.set(name, value);
  }
  headers.set("X-Kept", String(asked));
  // The page knows it is a copy, and of when; it has arrived already, so nothing makes an entrance (motion.js).
  await cache.put(address, new Response(text.replace("<html ", `<html class="settled" data-kept="${asked}" `), { headers }));
  await trim(cache, KEEP_READY);
  return true;
}

// Asks again for a screen shown from its copy, once at a time.
function renew(address, page) {
  if (renewing.has(address)) return renewing.get(address);
  const asked = Date.now();
  const job = (async () => {
    let response;
    try {
      response = await fetch(address, { headers: { "X-Renew": page || "" }, redirect: "manual", cache: "no-store" });
    } catch {
      return "offline";
    }
    if (response.status === 204) return "same";
    if (response.status >= 500 || response.status === 429) return "unknown";
    if (response.ok) keep(new Request(address), response.clone()).catch(() => {});
    await makeReady(address, response, asked);
    return "changed";
  })();
  renewing.set(address, job);
  const done = () => setTimeout(() => renewing.get(address) === job && renewing.delete(address), 2 * YOUNG);
  job.then(done, done);
  return job;
}

// Whether a page is still what the server says: by the copy kept since, which is there too for a worker
// started anew meanwhile; with none (nothing to keep any more), by what asking again said.
async function changedSince({ address, page }) {
  const said = await (renewing.get(address) || "same");
  if (said !== "same" && said !== "changed") return said;
  const kept = await readyCopy(address);
  return kept ? (kept.page === page ? "same" : "changed") : said;
}

// Asks for a screen before it is opened. `how` tells the server whether it surely will be ("tap").
function askAhead(address, how) {
  if (coming.has(address)) return coming.get(address);
  const job = (async () => {
    if (await readyCopy(address)) return true;
    const asked = Date.now();
    const response = await fetch(address, { headers: { "X-Ahead": how }, cache: "no-store" });
    if (response.status >= 400) return null; // a busy server says 503: the round ends
    if (response.headers.get("X-Page")) keep(new Request(address), response.clone()).catch(() => {}); // for offline too
    return makeReady(address, response, asked);
  })().catch(() => null).finally(() => coming.delete(address));
  coming.set(address, job);
  return job;
}

async function round(addresses) {
  if (Date.now() - lastRound < ROUND) return;
  lastRound = Date.now();
  for (const address of addresses) if ((await askAhead(address, "1")) === null) return;
}

async function openPage(event) {
  const { request } = event;
  const url = new URL(request.url);
  const address = url.origin + url.pathname + url.search;
  // The plan's front door is Today (D102, D124; `service.front_door`): no need to ask where it leads.
  const door = !url.search && url.pathname.match(/^(\/p\/[^/]+)\/open$/);
  if (door) return Response.redirect(url.origin + door[1], 303);
  const again = request.cache === "reload" || request.cache === "no-cache"; // asked for anew by the student
  if (coming.has(address)) await coming.get(address);
  const kept = await readyCopy(address);
  if (kept && (Date.now() - kept.asked < YOUNG || !again)) {
    if (Date.now() - kept.asked >= YOUNG) event.waitUntil(renew(address, kept.page));
    return kept.copy;
  }
  const asked = Date.now();
  const response = await networkFirst(request, true);
  if (!response.redirected && response.type !== "opaqueredirect") event.waitUntil(makeReady(address, response.clone(), asked));
  return response;
}

// -- copies for when there is no network -----------------------------------------------

async function keep(request, response) {
  const cache = await caches.open(PAGES);
  await cache.put(request, response);
  await trim(cache, KEEP_PAGES);
}

async function trim(cache, most) {
  const kept = await cache.keys();
  for (const old of kept.slice(0, Math.max(0, kept.length - most))) await cache.delete(old);
}

async function networkFirst(request, isPage) {
  try {
    const response = await fetch(request);
    if (response.ok) keep(request, response.clone()).catch(() => {});
    return response;
  } catch {
    const copy = await caches.match(request, { ignoreVary: true, cacheName: PAGES });
    if (copy) return copy;
    if (isPage) return (await caches.match(OFFLINE)) || Response.error();
    return Response.error();
  }
}

// A file whose name says its version: the copy kept is the file. A part of one (a sound's) is not kept.
async function keptFirst(request) {
  const cache = await caches.open(SHELL);
  const copy = await cache.match(request, { ignoreVary: true });
  if (copy) return copy;
  const response = await fetch(request);
  if (response.status === 200) cache.put(request, response.clone()).catch(() => {});
  return response;
}

// The server's copy if it answers within PATIENCE (and it is kept for next time),
// else the kept copy; the kept copy at once without a network.
async function freshFirst(request) {
  const cache = await caches.open(SHELL);
  const copy = await cache.match(request);
  const fresh = fetch(request).then((response) => {
    if (response.status === 200) cache.put(request, response.clone()).catch(() => {});
    return response;
  });
  if (!copy) return fresh;
  const slow = new Promise((resolve) => setTimeout(() => resolve(copy), PATIENCE));
  return Promise.race([fresh.catch(() => copy), slow]);
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (request.method !== "GET") {
    if (!SILENT.test(url.pathname)) event.waitUntil(written());
    return;
  }
  // A part of a file, as a player asks for a sound: the browser's own business, which a whole file would confuse.
  if (request.headers.has("range")) return;
  if (/^\/(static\/v|icon|face)\//.test(url.pathname)) {
    event.respondWith(keptFirst(request));
  } else if (["/static/", "/sky/"].some((part) => url.pathname.startsWith(part))) {
    event.respondWith(freshFirst(request));
  } else if (url.pathname.startsWith("/p/") && !UNKEPT.test(url.pathname)) {
    event.respondWith(request.mode === "navigate" ? openPage(event) : networkFirst(request, false));
  } else if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(async () => (await caches.match(OFFLINE)) || Response.error()));
  }
});

// -- reminders (D38) ---------------------------------------------------------------

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { body: event.data ? event.data.text() : "" };
  }
  event.waitUntil(written()); // something happened: the next screen opened is the server's
  if (self.navigator?.setAppBadge && Number.isInteger(data.left)) { // today's sessions still to do (D427)
    event.waitUntil((data.left ? self.navigator.setAppBadge(data.left) : self.navigator.clearAppBadge()).catch(() => {}));
  }
  event.waitUntil(
    self.registration.showNotification(data.title || "Repetita", {
      body: data.body || "",
      tag: data.tag || "",
      icon: "/static/icons/icon-192.png",
      data: { url: data.url || "/" },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  let url = new URL((event.notification.data && event.notification.data.url) || "/", self.location.origin);
  if (url.origin !== self.location.origin) url = new URL("/", self.location.origin); // only this site's pages
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
      const open = windows.find((w) => new URL(w.url).pathname.startsWith(url.pathname) && "focus" in w);
      return open ? open.focus() : self.clients.openWindow(url.href);
    }),
  );
});
