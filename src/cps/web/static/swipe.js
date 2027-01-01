// The places side by side (DECISIONS.md D401; the owner: "to make it feel like an app we should have it scroll left and
// right to go from a page to the other"). On a phone a finger drawn across a place brings the next one in beside it, in
// the bar's order, and letting go opens it; the bar's drop goes along. A finger drawn along the bar itself carries the
// drop from place to place, on every page.
//
// - What moves is the page alone, by its transform: the sky behind it and the bars over it stay where they are.
// - What comes in is the place's own page, from the copy this device keeps to show it at once (sw.js), with its scripts
//   left out: it is what the student is about to see, not to use. What a script draws there, the calendar and the
//   place Focus is spent in, is drawn by it here too, once.
// - What moves sideways by itself (the calendar's days, a row of pills) keeps its own swipe; a row, for as long as it has
//   more to show that way (AUDIT 342). The screen's edges are the phone's, for its way back.
//
// Without this script, or on a wide screen, the bar and the sidebar lead everywhere as before.

const EDGE = 24; // px at the screen's sides left to the phone
const SLOP = 8; // px a finger goes before it is known where to
const FAR = 0.34; // of the screen's width: let go past here, the page goes on
const FLICK = 0.3; // px a ms: as fast as this, it goes on from anywhere
const GIVES = 0.26; // how much of the finger's way a page goes with nothing beside it
const AT_REST = 1400; // ms after a page's arrival at which the two beside it are read
const SENT = 2600; // and after something was sent: what the server says sooner may be from before it (sw.js)
const KEEPS = 10 * 60_000; // ms after which a page read is read again: the hour has gone on
const NEVER = 8000; // ms after which a page that has not opened will not: this one is given back

// What a finger gone `dx`, `dy` is doing: "across" turns the page, "along" reads on, "" is not known yet.
export function meant(dx, dy) {
  if (Math.hypot(dx, dy) < SLOP) return "";
  return Math.abs(dx) > 1.5 * Math.abs(dy) ? "across" : "along";
}

// Whether a page let go at `dx`, moving at `speed` px a ms, goes on to the one coming in.
export function goes(dx, speed, width) {
  const on = Math.sign(dx) * speed; // with what comes in, or back where it was
  return on > FLICK || (Math.abs(dx) > FAR * width && on > -FLICK / 3);
}

// Whether a row that scrolls sideways has more to show to a finger drawn to the right (`back`), and to the left (`on`).
export const shows = ({ scrollLeft, clientWidth, scrollWidth }) => ({ back: scrollLeft > 1, on: scrollLeft + clientWidth < scrollWidth - 1 });

// How long what is left of the way takes, at the speed the finger had: never a crawl, never a jump.
export const lasts = (left, speed) => Math.round(Math.min(300, Math.max(150, left / Math.max(Math.abs(speed), 1.1))));

function start(bar, page) {
  const root = document.documentElement;
  const worker = navigator.serviceWorker;
  const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches || root.dataset.motion === "reduce";
  const narrow = () => getComputedStyle(bar).display !== "none";
  const plan = `/p/${document.body.dataset.plan}`;
  const here = location.pathname.replace(/\/+$/, "");
  // Focus's own page has a button in its place, which starts the session.
  const tabs = [...bar.querySelectorAll("a, button")];
  const places = tabs.map((tab) => tab.pathname || `${plan}/focus`);
  // You is several pages (D332), one beside the other.
  const yours = [...document.querySelectorAll(".you-tabs a")].map((tab) => tab.pathname);
  const row = [...places.slice(0, -1), ...(yours.length ? yours : places.slice(-1))];
  const own = page ? row.indexOf(here) : -1;
  const tabOf = (i) => Math.min(i, tabs.length - 1);
  let leaving = false;
  let given = 0; // the timer that gives this page back

  const tell = (address) => worker?.controller?.postMessage({ tap: location.origin + address }); // about to be opened

  // -- the drop ---------------------------------------------------------------------------

  const current = tabs.findIndex((tab) => tab.matches('[aria-current="page"], .is-go'));
  const lens = Object.assign(document.createElement("i"), { className: "tab-lens" });
  let spots = null;
  let near = -1;
  // Where the drop is over each place; none over Focus, whose disc takes it in.
  const measure = () => tabs.map((tab) => ({ x: tab.offsetLeft, w: tab.offsetWidth, y: tab.offsetTop, h: tab.offsetHeight, disc: tab.matches(".tab-focus") }));
  let landing = 0;
  function lift() {
    clearTimeout(landing);
    spots = measure();
    const drop = spots.find((spot) => !spot.disc);
    lens.style.width = `${drop.w}px`;
    lens.style.height = `${drop.h}px`;
    lens.style.top = `${drop.y}px`;
    bar.prepend(lens);
    bar.classList.add("is-sliding");
  }
  // `at`: a place's number, or between two of them.
  function drop(at) {
    const i = Math.max(0, Math.min(tabs.length - 1, Math.floor(at)));
    const j = Math.min(tabs.length - 1, i + 1);
    const p = Math.max(0, Math.min(1, at - i));
    const there = (spot) => (spot.disc ? 0 : 1);
    const x = spots[i].x + (spots[j].x - spots[i].x) * p;
    const seen = there(spots[i]) * (1 - p) + there(spots[j]) * p;
    lens.style.transform = `translate3d(${x}px, 0, 0) scale(${1 + 0.2 * Math.sin(Math.PI * p) - 0.35 * (1 - seen)}, ${1 - 0.35 * (1 - seen)})`;
    lens.style.opacity = Math.min(1, seen * 1.3).toFixed(3);
    const now = Math.round(at);
    if (now === near) return;
    near = now;
    tabs.forEach((tab, k) => tab.classList.toggle("is-near", k === near));
  }
  function land() {
    lens.remove();
    bar.classList.remove("is-sliding", "is-landing");
    tabs.forEach((tab) => tab.classList.remove("is-near"));
    near = -1;
  }

  // -- along the bar ------------------------------------------------------------------------

  let held = null;
  let slid = false;
  bar.addEventListener("pointerdown", (event) => {
    slid = false;
    held = event.isPrimary && event.button === 0 && !leaving ? { id: event.pointerId, x: event.clientX } : null;
  });
  bar.addEventListener("pointermove", (event) => {
    if (held?.id !== event.pointerId) return;
    if (!slid) {
      if (Math.abs(event.clientX - held.x) < SLOP) return;
      slid = true;
      bar.setPointerCapture(event.pointerId);
      lift();
      held.left = bar.getBoundingClientRect().left + bar.clientLeft;
    }
    const middle = (spot) => spot.x + spot.w / 2;
    const x = event.clientX - held.left;
    let i = spots.findIndex((spot) => middle(spot) > x);
    if (i < 0) i = spots.length;
    const was = near;
    if (i === 0 || i === spots.length) drop(i === 0 ? 0 : spots.length - 1);
    else drop(i - 1 + (x - middle(spots[i - 1])) / (middle(spots[i]) - middle(spots[i - 1])));
    if (near !== was && places[near] !== here) {
      tell(places[near]);
      navigator.vibrate?.(8);
    }
  });
  const letGo = (event) => {
    if (held?.id !== event.pointerId) return;
    held = null;
    if (!slid) return;
    const to = event.type === "pointerup" ? near : -1;
    bar.classList.add("is-landing");
    drop(to >= 0 ? to : Math.max(0, current));
    if (to >= 0 && places[to] !== here) {
      leaving = true;
      slid = false;
      tabs[to].click(); // a tap on it, which is what it means
      given = setTimeout(home, NEVER);
    } else {
      landing = setTimeout(land, 200);
    }
  };
  bar.addEventListener("pointerup", letGo);
  bar.addEventListener("pointercancel", letGo);
  // The click that follows a finger let go is not a tap on what was under it: least of all "Let's go".
  bar.addEventListener("click", (event) => {
    if (!slid || !event.isTrusted) return;
    slid = false;
    event.preventDefault();
    event.stopImmediatePropagation();
  }, true);

  addEventListener("pageshow", (event) => {
    if (event.persisted) home();
  });

  // -- the page beside ------------------------------------------------------------------------

  const moving = [page, ...document.querySelectorAll("body > .footer, body > .garden")].filter(Boolean);
  const panes = new Map(); // a place's number -> its page, ready to come in
  let shown = -1;

  async function copy(address) {
    if (!("caches" in globalThis)) return "";
    // The one shown at once first, then the one kept for when there is no network.
    for (const name of (await caches.keys()).filter((n) => /^(ready-|pages$)/.test(n)).sort().reverse()) {
      const kept = await (await caches.open(name)).match(location.origin + address, { ignoreVary: true });
      if (kept) return kept.text();
    }
    return "";
  }

  // While a session runs Focus is the place it is spent in, drawn here: the copy this device has may be of before.
  const running = bar.querySelector(".tab-focus.is-running");
  async function spent(node) {
    const { along, scenery } = await import("./places.js");
    const [since, until] = [running.dataset.since, running.dataset.until].map(Date.parse);
    const dots = Math.min(2, devicePixelRatio || 1);
    const [width, height] = [innerWidth, innerHeight].map((side) => Math.round(side * dots));
    const canvas = Object.assign(document.createElement("canvas"), { className: "is-drawn", width, height });
    const far = along((Date.now() - since) / 1000, (until ? until - since : 3_600_000) / 1000);
    scenery(running.dataset.scene, width, height)(canvas.getContext("2d"), far);
    const place = Object.assign(document.createElement("div"), { className: "live-scene" });
    place.append(canvas);
    node.replaceChildren(place);
    return true;
  }

  // Its page, with nothing in it that runs, opens or answers, nor what it told once (`data-once`) and will not tell
  // again; false when this device has none.
  async function fill(node, i) {
    if (running && tabs[tabOf(i)] === running) return spent(node);
    const text = await copy(row[i]).catch(() => "");
    if (!text) return false;
    const from = new DOMParser().parseFromString(text, "text/html");
    const parts = [...from.body.children].filter((part) => part.matches(".garden, main.site, .plan"));
    for (const part of parts) {
      part.querySelectorAll("[data-once], script:not(#calendar-days), template, iframe, audio, video, [popover], dialog").forEach((e) => e.remove());
      part.querySelectorAll("[name]").forEach((e) => e.removeAttribute("name")); // a choice in it would undo one here
    }
    node.dataset.kept = from.documentElement.dataset.kept || Date.now();
    node.replaceChildren(...parts.map((part) => document.adoptNode(part)));
    await draws(node).catch(() => {});
    return parts.length > 0;
  }

  // Out of sight, once: what a script draws on that page is drawn, and what lies under the screen's foot taken away. Of
  // Community's sixteen hundred pieces three hundred are seen, and the first step of a swipe waits for all there are.
  async function draws(node) {
    const days = node.querySelector("#calendar");
    const place = node.querySelector("#start-scene");
    const { Calendar } = days ? await import("./calendar.js") : {};
    const { scenery, centre } = place ? await import("./places.js") : {};
    const waiting = !node.isConnected;
    node.classList.toggle("is-waiting", waiting);
    if (waiting) document.body.append(node);
    if (days) {
      const { token, first, today } = node.querySelector(".plan").dataset;
      node.querySelector("#calendar-bar").hidden = false; // first: it takes its height from the hours
      const onRange = (text, view) => {
        node.querySelector("#calendar-range").textContent = text;
        node.querySelector("#calendar-view").value = String(view);
      };
      new Calendar(days, { token, first, today, onRange, picture: true }).load();
    }
    if (place) {
      const box = place.getBoundingClientRect();
      const dots = Math.min(2, devicePixelRatio || 1);
      Object.assign(place, { width: Math.round(box.width * dots), height: Math.round(box.height * dots) });
      scenery(place.dataset.scene, place.width, place.height)(place.getContext("2d"), 0.5); // as focusstart.js does
      place.classList.add("is-drawn");
      centre(node.querySelector(".place-tiles"));
    }
    trim(node);
    node.querySelectorAll(".cal-scroll").forEach(trimDays);
    // Where what scrolls stands: it goes back to its start each time it is put in a page.
    for (const row of node.querySelectorAll(".cal-scroll, .place-tiles")) row.dataset.at = `${row.scrollLeft} ${row.scrollTop}`;
    if (waiting) node.remove();
    node.classList.remove("is-waiting");
  }

  function trim(part) {
    for (const child of [...part.children]) {
      const { top, bottom, height } = child.getBoundingClientRect();
      if (bottom <= innerHeight || child.matches("svg, table")) continue;
      if (top > innerHeight && height) child.remove();
      else trim(child);
    }
  }
  // Of the days drawn ahead and the hours scrolled past, the empty columns alone: they hold the others' places.
  function trimDays(days) {
    const seen = days.getBoundingClientRect();
    const out = (box) => box.right <= seen.left || box.left >= seen.right || box.bottom <= seen.top || box.top >= seen.bottom;
    for (const column of days.querySelectorAll(".cal-col")) {
      if (out(column.getBoundingClientRect())) column.replaceChildren();
      else for (const block of [...column.children]) if (out(block.getBoundingClientRect())) block.remove();
    }
  }

  async function pane(i) {
    const node = Object.assign(document.createElement("div"), { className: "pane", inert: true });
    node.setAttribute("aria-hidden", "true");
    if (await fill(node, i)) return node;
    panes.delete(i); // read again the next time
    const main = Object.assign(document.createElement("main"), { className: "site" });
    main.append(Object.assign(document.createElement("h1"), { textContent: tabs[tabOf(i)].textContent.trim() }));
    node.append(main);
    node.dataset.blank = "";
    return node;
  }
  const readAt = new Map();
  const ready = (i) => {
    if (!row[i] || (panes.has(i) && Date.now() - readAt.get(i) < KEEPS)) return;
    readAt.set(i, Date.now());
    panes.set(i, pane(i));
  };

  // Puts the page at `i` beside this one, once it is there.
  function show(i) {
    if (shown === i) return;
    if (shown >= 0) document.querySelector("body > .pane")?.remove();
    shown = i;
    if (!row[i]) return;
    ready(i);
    panes.get(i).then(async (node) => {
      if (shown !== i) return;
      document.body.append(node);
      put();
      rest(node);
      // Asked for a moment ago (`tell`): its name alone until it is here.
      for (let k = 0; k < 40 && "blank" in node.dataset && node.isConnected; k++) {
        await new Promise((done) => setTimeout(done, 90));
        if (await fill(node, i)) delete node.dataset.blank;
      }
    });
  }
  function rest(node) {
    for (const row of node.querySelectorAll("[data-at]")) {
      const [left, top] = row.dataset.at.split(" ").map(Number);
      row.scrollTo({ left, top, behavior: "instant" });
    }
  }

  let shift = 0;
  function put() {
    const width = root.clientWidth;
    for (const part of moving) part.style.transform = `translate3d(${shift}px, 0, 0)`;
    const node = document.querySelector("body > .pane");
    if (node) node.style.transform = `translate3d(${shift + (shown > own ? width : -width)}px, 0, 0)`;
    if (spots) drop(tabOf(own) + (tabOf(shown) - tabOf(own)) * Math.min(1, Math.abs(shift) / width) * (row[shown] ? 1 : 0));
  }

  // As it was before a finger touched it, the page beside too: it is kept for the next time.
  function home() {
    clearTimeout(given);
    const node = document.querySelector("body > .pane");
    for (const part of node ? [...moving, node] : moving) {
      part.getAnimations().forEach((a) => a.id === "swipe" && a.cancel());
      part.style.transform = "";
    }
    node?.remove();
    leaving = false;
    shown = -1;
    shift = 0;
    root.removeAttribute("data-swipe");
    spots = null;
    land();
  }

  // -- the finger ---------------------------------------------------------------------------------

  const FIELDS = 'textarea, select, [contenteditable=""], [contenteditable="true"], input:not([type="checkbox"], [type="radio"], [type="button"], [type="submit"])';
  // Whether a finger down here may turn the page, and which ways what lies under it still scrolls: null over what is moved
  // by hand, over the calendar's days, which never end, and over words being written.
  function under(target) {
    if (leaving || !narrow() || document.querySelector(":popover-open, dialog[open]")) return null;
    if (document.activeElement?.matches(FIELDS) || !getSelection()?.isCollapsed) return null;
    const ways = { back: false, on: false };
    for (let e = target; e && e !== document.body; e = e.parentElement) {
      if (e.matches('input[type="range"], textarea, select, [contenteditable]')) return null;
      const { overflowX, touchAction } = getComputedStyle(e);
      if (touchAction === "none") return null;
      if (!/auto|scroll/.test(overflowX) || e.scrollWidth <= e.clientWidth + 1) continue;
      if (e.matches(".cal-scroll")) return null;
      const { back, on } = shows(e);
      ways.back ||= back;
      ways.on ||= on;
    }
    return ways;
  }

  let finger = null;
  let frame = 0;
  const soon = () => {
    frame ||= requestAnimationFrame(() => {
      frame = 0;
      if (finger?.across) put();
    });
  };

  function begin(event) {
    if (finger?.across) return end(event); // a second finger: back
    if ("swipe" in root.dataset && !leaving) home(); // one whose end was never heard: what it touched is gone
    finger = null;
    const touch = event.touches[0];
    if (event.touches.length > 1 || touch.clientX < EDGE || touch.clientX > root.clientWidth - EDGE) return;
    const ways = under(event.target);
    if (ways) finger = { id: touch.identifier, x: touch.clientX, y: touch.clientY, across: false, dx: 0, went: [], ways };
  }

  function move(event) {
    if (!finger) return;
    const touch = event.touches.length === 1 && event.touches[0].identifier === finger.id ? event.touches[0] : null;
    if (!touch) return end(event);
    if (!finger.across) {
      const doing = meant(touch.clientX - finger.x, touch.clientY - finger.y);
      if (!doing) return;
      if (doing === "along" || (touch.clientX > finger.x ? finger.ways.back : finger.ways.on)) {
        finger = null;
        return;
      }
      finger.across = true;
      finger.x = touch.clientX; // from here, or the page would jump by what it took to know
      lift();
      root.dataset.swipe = "";
    }
    finger.dx = touch.clientX - finger.x;
    finger.went.push([event.timeStamp, touch.clientX]);
    if (finger.went.length > 6) finger.went.shift();
    const to = own + (finger.dx < 0 ? 1 : -1);
    if (finger.dx && to !== shown) {
      show(to);
      if (row[to]) tell(row[to]);
    }
    shift = row[to] ? finger.dx : finger.dx * GIVES;
    soon();
  }

  function end(event) {
    const last = finger;
    finger = null;
    if (!last?.across) return;
    const recent = last.went.filter(([at]) => event.timeStamp - at < 100);
    const [first, final] = [recent[0], recent[recent.length - 1]];
    const speed = first && final[0] > first[0] ? (final[1] - first[1]) / (final[0] - first[0]) : 0;
    const on = event.type === "touchend" && Boolean(row[shown]) && goes(last.dx, speed, root.clientWidth);
    settle(on, speed);
  }

  // The rest of the way, by itself: on to the place coming in, or back.
  function settle(on, speed) {
    const width = root.clientWidth;
    const side = shown > own ? -1 : 1;
    const target = on ? side * width : 0;
    const to = shown;
    leaving = true;
    const timing = { id: "swipe", duration: still() ? 1 : lasts(Math.abs(target - shift), speed), easing: "cubic-bezier(0.22, 1, 0.36, 1)", fill: "forwards" };
    const glide = (node, from, end) => node.animate([{ transform: `translate3d(${from}px, 0, 0)` }, { transform: `translate3d(${end}px, 0, 0)` }], timing);
    const node = document.querySelector("body > .pane");
    if (node) glide(node, shift - side * width, target - side * width);
    const [first] = moving.map((part) => glide(part, shift, target));
    bar.classList.add("is-landing");
    drop(tabOf(on ? to : own));
    if (on) {
      // Asked for a little before the page is there: what is left of the way is less than one can see.
      setTimeout(() => location.assign(row[to]), timing.duration * 0.75);
      given = setTimeout(home, NEVER);
      return;
    }
    first.finished.then(home, () => {});
  }

  if (own < 0) return;
  // style.css: up and down is the browser's, across is ours; and once across (`data-swipe`) nothing scrolls. No listener
  // holds the finger back, so that a page alone scrolls as freely as ever, whatever its scripts are at.
  page.dataset.across = "";
  for (const [kind, does] of [["touchstart", begin], ["touchmove", move], ["touchend", end], ["touchcancel", end]]) {
    page.addEventListener(kind, does, { passive: true });
  }

  // The two beside it are read once this one is at rest, so that they are there as the finger moves; and again once
  // something was sent from this device, which they do not say yet: the worker asks the server for them first.
  let resting = 0;
  async function readThem() {
    if (document.hidden || !narrow() || leaving) return;
    if (finger || shown >= 0) return rested(AT_REST);
    const two = [own + 1, own - 1].filter((i) => row[i]);
    const { ask } = await import("./fresh.js");
    if (!navigator.connection?.saveData) await ask({ beside: two.map((i) => location.origin + row[i]) });
    for (const i of two) {
      ready(i);
      await panes.get(i);
    }
  }
  function rested(after) {
    clearTimeout(resting);
    resting = setTimeout(readThem, after);
  }
  rested(AT_REST);
  worker?.addEventListener("message", ({ data }) => {
    if (!data?.written) return;
    panes.clear();
    rested(SENT);
  });
}

if (typeof document !== "undefined") {
  const bar = document.querySelector("nav.tabbar");
  if (bar && document.body.dataset.plan) start(bar, document.querySelector("body > main.site, body > .plan"));
}
