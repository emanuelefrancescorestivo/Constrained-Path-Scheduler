// Motion (DECISIONS.md D30): movement that shows what changed, and a little joy when
// something is achieved. Everything here decorates pages that are complete without
// it: the numbers are already written, the rings already drawn, the page already
// changed. Nothing moves when the device asks for reduced motion, or when the plan's
// setting is "Reduced" (data-motion="reduce" on <html>).
//
// - Numbers marked data-count count up the first time they are seen.
// - After a part of a page is replaced (ui.js, app.js), its rings and numbers move
//   from their old values to the new ones instead of jumping (carryOver), and the
//   swap is one view transition, in which elements marked data-vt slide to their
//   new places (transition).
// - Something marked data-celebrate="key" sends up a burst of confetti, once per key
//   on this device.
// - The CSS's entrance animations run on a page's first paint only: the class
//   "settled" on <html> turns them off once the page has arrived.
// - A button that sent its form the ordinary way shows a spinner until the next page
//   arrives (D57); forms sent in the background mark their own button (ui.js).
// - Light on any device (D93): ambient motion rests six seconds after the page
//   arrives or after the last tap or key (data-rest on <html>, which the CSS pauses),
//   and the glass turns solid on a device that blurs it too slowly.

const root = document.documentElement;
const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
const EASE_OUT = "cubic-bezier(0.22, 1, 0.36, 1)";

export const still = () => reduce.matches || root.dataset.motion === "reduce";

// ----------------------------------------------------------------- numbers

const NUMBER = /-?\d+(?:[.,]\d+)?/;

function parse(text) {
  const found = text.match(NUMBER);
  if (!found) return null;
  const part = found[0].split(/[.,]/)[1] || "";
  return {
    value: Number(found[0].replace(",", ".")),
    start: found.index,
    length: found[0].length,
    separator: found[0].includes(",") ? "," : ".",
    decimals: part.length,
  };
}

// Counts the number in `node` from `from` to the number written, keeping the words
// around it and the page's decimal separator; ends on the text exactly as written.
export function countUp(node, from = 0, duration = 900) {
  if (still() || node.children.length) return;
  const text = node.textContent;
  const number = parse(text);
  if (!number || number.value === from) return;
  const before = text.slice(0, number.start);
  const after = text.slice(number.start + number.length);
  const began = performance.now();
  const frame = (now) => {
    const t = Math.min(1, (now - began) / duration);
    const eased = 1 - (1 - t) ** 3;
    const value = (from + (number.value - from) * eased).toFixed(number.decimals);
    node.textContent = before + value.replace(".", number.separator) + after;
    if (t < 1) requestAnimationFrame(frame);
    else node.textContent = text;
  };
  requestAnimationFrame(frame);
}

// ------------------------------------------------------- swaps, carried over

function pairs(before, after, selector) {
  const olds = [...before.querySelectorAll(selector)];
  const keyed = new Map(olds.filter((n) => n.dataset.key).map((n) => [n.dataset.key, n]));
  return [...after.querySelectorAll(selector)]
    .map((node, i) => [node.dataset.key ? keyed.get(node.dataset.key) : olds[i], node])
    .filter(([old]) => old);
}

// `before` is the old content (a copy is enough), `after` the new one in the page.
export function carryOver(before, after) {
  if (!before || !after || still()) return;
  for (const [old, now] of pairs(before, after, ".ring-arc")) {
    const from = old.getAttribute("stroke-dasharray");
    const to = now.getAttribute("stroke-dasharray");
    if (from && to && from !== to) {
      now.animate([{ strokeDasharray: from }, { strokeDasharray: to }], { duration: 700, easing: EASE_OUT });
    }
  }
  for (const [old, now] of pairs(before, after, "[data-count]")) {
    const from = parse(old.textContent);
    if (from && old.textContent !== now.textContent) countUp(now, from.value, 600);
  }
}

// View transitions need unique names; the elements to follow carry data-vt.
function nameAll(scope) {
  const seen = new Set();
  scope.querySelectorAll("[data-vt]").forEach((node) => {
    const name = `vt-${node.dataset.vt.replace(/[^\w-]/g, "")}`;
    node.style.viewTransitionName = seen.has(name) ? "none" : name;
    seen.add(name);
  });
}

const typed = typeof ViewTransition !== "undefined" && "types" in ViewTransition.prototype;

// Runs `update` (a synchronous change of the page) as one view transition where the
// browser has them, so what stays slides to its new place and what goes fades.
export function transition(update) {
  if (still() || !document.startViewTransition) {
    update();
    return Promise.resolve();
  }
  nameAll(document);
  const run = () => {
    update();
    nameAll(document);
  };
  const moving = typed
    ? document.startViewTransition({ update: run, types: ["swap"] })
    : document.startViewTransition(run);
  moving.ready.catch(() => {}); // skipped (a name twice, a hidden page): the change is made anyway
  moving.finished.catch(() => {});
  return moving.updateCallbackDone.catch(() => {});
}

// ------------------------------------------------------------- celebrations

function firstTime(key) {
  try {
    const name = `cps:celebrated:${key}`;
    if (localStorage.getItem(name)) return false;
    localStorage.setItem(name, "1");
    return true;
  } catch {
    return false; // without storage, no celebration rather than one on every visit
  }
}

function colours() {
  const style = getComputedStyle(root);
  return ["--c0", "--c1", "--c2", "--c3", "--c4", "--c6", "--accent"]
    .map((name) => style.getPropertyValue(name).trim())
    .filter(Boolean);
}

// A burst of confetti from `node` (or the top of the screen), about a second and a
// half, on a canvas nobody can click or read.
export function celebrate(node) {
  if (still()) return;
  const canvas = document.createElement("canvas");
  canvas.className = "confetti";
  canvas.setAttribute("aria-hidden", "true");
  document.body.append(canvas);
  const ratio = window.devicePixelRatio || 1;
  canvas.width = innerWidth * ratio;
  canvas.height = innerHeight * ratio;
  const pen = canvas.getContext("2d");
  pen.scale(ratio, ratio);
  const box = node && node.getBoundingClientRect();
  const visible = box && box.bottom > 0 && box.top < innerHeight;
  const x = visible ? box.left + box.width / 2 : innerWidth / 2;
  const y = visible ? box.top + box.height / 2 : innerHeight / 3;
  const palette = colours();
  const bits = Array.from({ length: 90 }, (_, i) => {
    const angle = -Math.PI / 2 + (Math.random() - 0.5) * Math.PI * 0.9;
    const speed = 6 + Math.random() * 7;
    return {
      x,
      y,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      spin: (Math.random() - 0.5) * 0.4,
      turn: Math.random() * Math.PI,
      w: 5 + Math.random() * 4,
      h: 8 + Math.random() * 6,
      colour: palette[i % palette.length] || "#2a78d6",
    };
  });
  const began = performance.now();
  const LIFE = 1600;
  const frame = (now) => {
    const age = now - began;
    pen.clearRect(0, 0, innerWidth, innerHeight);
    pen.globalAlpha = Math.max(0, Math.min(1, (LIFE - age) / 400));
    for (const b of bits) {
      b.vx *= 0.985;
      b.vy = b.vy * 0.985 + 0.32;
      b.x += b.vx;
      b.y += b.vy;
      b.turn += b.spin;
      pen.save();
      pen.translate(b.x, b.y);
      pen.rotate(b.turn);
      pen.scale(1, Math.cos(b.turn * 2)); // the flutter of a piece of paper
      pen.fillStyle = b.colour;
      pen.fillRect(-b.w / 2, -b.h / 2, b.w, b.h);
      pen.restore();
    }
    if (age < LIFE) requestAnimationFrame(frame);
    else canvas.remove();
  };
  requestAnimationFrame(frame);
}

// Every new key is remembered; several at once (milestones reached together) make
// one burst, from the first.
function celebrateIn(scope) {
  const nodes = [...(scope.matches("[data-celebrate]") ? [scope] : []), ...scope.querySelectorAll("[data-celebrate]")];
  const fresh = nodes.filter((node) => firstTime(node.dataset.celebrate));
  if (fresh.length) celebrate(fresh[0]);
}

// ------------------------------------------------------------------ the page

// Numbers count up when they first come into view (a tile further down the page
// counts when it is scrolled to, not unseen at load); not on a screen shown at once
// from the phone's copy (D325), which is there to be read.
if (!still() && !("kept" in root.dataset) && "IntersectionObserver" in window) {
  const watcher = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      watcher.unobserve(entry.target);
      countUp(entry.target);
    }
  });
  document.querySelectorAll("[data-count]").forEach((node) => watcher.observe(node));
}

celebrateIn(document.documentElement);
// Parts of the page replaced later (a report that completes the week) can carry a
// celebration too.
new MutationObserver((changes) => {
  for (const change of changes) {
    change.addedNodes.forEach((node) => {
      if (node.nodeType === 1 && !node.classList.contains("confetti")) celebrateIn(node);
    });
  }
}).observe(document.body, { childList: true, subtree: true });

// Entrance animations are for a page's arrival only.
const settle = () => setTimeout(() => root.classList.add("settled"), 1400);
if (document.readyState === "complete") settle();
else addEventListener("load", settle, { once: true });

// A form sent the ordinary way, to a page that can take a moment (making a plan takes
// a second or two): the button pressed shows it is working. Not for forms a script
// sends itself (it prevents the default), and not for answers quicker than 150 ms.
document.addEventListener("submit", (event) => {
  const button = event.submitter;
  if (!button || !button.classList.contains("btn")) return;
  setTimeout(() => {
    if (!event.defaultPrevented) button.classList.add("busy");
  }, 150);
});
// Back on a page the browser kept: nothing is being sent any more.
addEventListener("pageshow", (event) => {
  if (event.persisted) document.querySelectorAll(".btn.busy").forEach((b) => b.classList.remove("busy"));
});

// ------------------------------------------------------------ light on any device (D93)

// Ambient motion (Spark, the garden, the home page's lights) rests while the page is
// read: behind the glass, anything that moves makes every pane blur again on every
// frame, which kept a slow device busy while nothing happened. A tap or a key wakes
// it; scrolling and the pointer passing do not, or it would never rest.
const REST_AFTER = 6_000;
let restTimer = 0;
export const resting = () => "rest" in root.dataset;
function rest() {
  root.dataset.rest = "";
  document.dispatchEvent(new Event("cps:rest"));
}
function wake() {
  clearTimeout(restTimer);
  if (resting()) {
    delete root.dataset.rest;
    document.dispatchEvent(new Event("cps:wake"));
  }
  restTimer = setTimeout(rest, REST_AFTER);
}
for (const kind of ["pointerdown", "keydown"]) addEventListener(kind, wake, { capture: true, passive: true });
wake();

// The glass: the plan's setting decides ("clear" or "solid" on <html>, from the server);
// on "Automatic", a device that drew fewer than 30 frames a second while this page
// arrived gets solid panes, now and on its next pages (remembered here, on this
// device only). A device that asks for less transparency is the CSS's to answer.
const GLASS = "cps-glass-light"; // AUDIT 330: a device that found the first glass too heavy measures this one afresh
function remembered() {
  try {
    return localStorage.getItem(GLASS);
  } catch {
    return null; // storage refused: measured again on each page
  }
}
function solid() {
  root.dataset.glass = "solid";
  try {
    localStorage.setItem(GLASS, "solid");
  } catch {
    /* kept for this page only */
  }
}
// Turned on by hand (Settings): this device is measured again.
addEventListener("submit", (event) => {
  if (event.submitter?.name !== "glass") return;
  try {
    localStorage.removeItem(GLASS);
  } catch {
    /* nothing was kept */
  }
});
if (!root.dataset.glass) {
  if (remembered() === "solid") root.dataset.glass = "solid";
  else {
    const measure = () => {
      if (document.hidden) return; // a page loaded in the background draws no frames
      const gaps = [];
      let last = performance.now();
      const frame = (now) => {
        gaps.push(now - last);
        last = now;
        if (gaps.length < 45) return requestAnimationFrame(frame);
        gaps.sort((a, b) => a - b);
        if (gaps[Math.floor(gaps.length / 2)] > 1000 / 30) solid();
      };
      requestAnimationFrame(frame);
    };
    // After the page's own arrival (its first frames are slow everywhere).
    if (document.readyState === "complete") setTimeout(measure, 500);
    else addEventListener("load", () => setTimeout(measure, 500), { once: true });
  }
}

// AUDIT 202: the top bar over a sky takes its glass as the page moves under it, by a scroll-linked
// animation (D255). On an iPhone it stayed at its start, clear, and what scrolled under it was read
// through "Repetita". Once the page has moved past the bar's range with the bar still clear, the
// page's own scroll drives it instead (style.css, :root[data-bar="js"]). On wide screens only: a narrow
// one's bar wears its page's top colour and never clears (D315); and not beside a sidebar, whose head it is
// there (AUDIT 330). How far the page has gone is said to the bar alone: on the page it restyled all of it.
{
  const bar = document.querySelector("body[data-sky]:not(.has-sidebar) .topbar");
  if (bar) {
    const root = document.documentElement;
    const RANGE = 96;
    let pending = false;
    const update = () => {
      pending = false;
      if (innerWidth < 1100) return;
      const room = root.scrollHeight - innerHeight;
      bar.style.setProperty("--bar", room <= 0 ? "1" : Math.min(1, scrollY / RANGE).toFixed(3));
      if (!root.dataset.bar && scrollY > RANGE) {
        const colour = getComputedStyle(bar).backgroundColor;
        if (colour === "transparent" || /[,/]\s*0\)$/.test(colour)) root.dataset.bar = "js";
      }
    };
    const soon = () => {
      if (!pending) {
        pending = true;
        requestAnimationFrame(update);
      }
    };
    addEventListener("scroll", soon, { passive: true });
    addEventListener("resize", soon, { passive: true });
    update();
  }
}

// D315: what dims the page, a sheet or Spark's tour, dims the band behind the phone's clock by as much, or it
// would stay lit above a dark page. `share` is the shade's own (style.css), 0 once it is gone.
export function dimTop(share) {
  for (const meta of document.querySelectorAll('meta[name="theme-color"]')) {
    if (share) meta.dataset.lit ??= meta.content;
    const lit = meta.dataset.lit;
    if (!lit) continue;
    const dim = (pair) => Math.round(parseInt(pair, 16) * (1 - share)).toString(16).padStart(2, "0");
    meta.setAttribute("content", share ? lit.replace(/[0-9a-f]{2}/gi, dim) : lit);
    if (!share) delete meta.dataset.lit;
  }
}
document.addEventListener(
  "beforetoggle",
  (event) => {
    if (event.target.matches?.(".sheet[popover]:not(.live-sheet)")) dimTop(event.newState === "open" ? 0.35 : 0);
  },
  true,
);

// AUDIT 334: a finger on an open sheet moves what is in it, never the page under it. `overscroll-behavior` asks for
// that, but Safari heeds it only where there is something to scroll: on a short conversation with Spark, on a sheet's
// title or beside it, the finger went to the page. A move is waited for only while a sheet is open, so that a page
// alone scrolls as freely as ever. Wide enough for the sheet to stand at its side, the page is still there to scroll.
{
  let sheet = null;
  let from = null;
  const began = ({ touches: [touch] }) => {
    from = [touch.clientX, touch.clientY];
  };
  const moved = (event) => {
    const [touch, second] = event.touches;
    if (!from || second || !event.cancelable) return;
    const down = Math.abs(touch.clientY - from[1]) >= Math.abs(touch.clientX - from[0]);
    const within = sheet.contains(event.target);
    if (!within && innerWidth > 820) return;
    if (event.target.matches?.('input[type="range"]')) return;
    for (let el = within ? event.target : null; el && el !== sheet.parentElement; el = el.parentElement) {
      if (down ? el.scrollHeight <= el.clientHeight + 1 : el.scrollWidth <= el.clientWidth + 1) continue;
      const { overflowX, overflowY } = getComputedStyle(el);
      if (/auto|scroll/.test(down ? overflowY : overflowX)) return; // it moves, and keeps the finger to itself
    }
    event.preventDefault();
  };
  document.addEventListener(
    "toggle",
    ({ target, newState }) => {
      if (!target.matches?.(".sheet[popover], .size-sheet")) return;
      if (newState !== "open" && sheet !== target) return; // another has taken its place
      sheet = newState === "open" ? target : null;
      const listen = sheet ? document.addEventListener : document.removeEventListener;
      listen.call(document, "touchstart", began, { passive: true });
      listen.call(document, "touchmove", moved, { passive: false });
    },
    true,
  );
}

// D315: behind the page is the colour of its top (style.css, --top), so that a page pulled down shows the
// sky it starts with; near the page's end it is the page's own, so that one pulled up does not.
{
  const root = document.documentElement;
  let low = false;
  addEventListener(
    "scroll",
    () => {
      const now = scrollY > 0 && scrollY + innerHeight * 1.5 > root.scrollHeight;
      if (now !== low) root.toggleAttribute("data-low", (low = now));
    },
    { passive: true },
  );
}

// D394: light gathers behind the glass where it is touched or clicked, and goes out. AUDIT 330: one drop of light
// behind every pane, put in its place by its transform; it was each pane's own background, painted again at every step
// of the mouse. It does not follow the mouse: that kept a laptop drawing for as long as a hand moved.
if (document.body?.dataset.sky && !still()) {
  let beam = null;
  addEventListener(
    "pointerdown",
    (event) => {
      if (root.dataset.glass === "solid") return;
      beam ??= document.body.appendChild(Object.assign(document.createElement("i"), { className: "beam", ariaHidden: "true" }));
      beam.style.transform = `translate3d(${event.clientX}px, ${event.clientY}px, 0)`;
      requestAnimationFrame(() => beam.classList.add("is-on"));
      setTimeout(() => beam.classList.remove("is-on"), 260);
    },
    { passive: true },
  );
}
