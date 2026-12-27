// The front page, alive (DECISIONS.md D366). One thread runs through it: a signal leaves the neurons of the first screen
// and goes down an axon beside the page; each band that is reached lights up and does what the app does, once, and then
// is the visitor's to touch. Everything is on the page before this script, complete and still: what
// is played starts from there and ends there, so with motion off, or without the script, nothing is missing.
// Nothing here follows the scroll or paints frame by frame: what moves is handed to the device whole (AUDIT 312).
import { celebrate as confetti, countUp, still } from "./motion.js";
import { buzz } from "./jingle.js";
import { net } from "./net.js";
import * as chime from "./chime.js";

const root = document.documentElement;
const $ = (selector, within = document) => within.querySelector(selector);
const $$ = (selector, within = document) => [...within.querySelectorAll(selector)];
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const SPRING = "cubic-bezier(0.3, 1.6, 0.5, 1)";
const move = (node, frames, how) => (still() || !node.animate ? null : node.animate(frames, { fill: "backwards", easing: "ease-out", ...how }));

// The first tap or key wakes what moves by itself (motion.js); here being read, scrolled, is being used too.
addEventListener("scroll", () => delete root.dataset.rest, { passive: true });

// -- sound -------------------------------------------------------------------------------------------

const speaker = $("[data-sound-toggle]");
if (speaker && chime.able) {
  speaker.hidden = false;
  speaker.addEventListener("click", () => {
    const on = !chime.audible();
    chime.turn(on);
    speaker.setAttribute("aria-pressed", String(on));
    if (on) nets.forEach((n) => n.all());
  });
}

// Confetti for what is in sight: what ends after the reader has gone on makes none.
const celebrate = (node) => {
  const box = node.getBoundingClientRect();
  if (box.bottom > 0 && box.top < innerHeight) confetti(node);
};

// -- what flies off a thing touched ----------------------------------------------------------------------

function sparks(x, y, many = 22, far = 130) {
  if (still()) return;
  for (let i = 0; i < many; i++) {
    const bit = document.createElement("i");
    bit.className = "fr-spark-bit";
    bit.style.left = `${x}px`;
    bit.style.top = `${y}px`;
    document.body.append(bit);
    const way = (Math.PI * 2 * i) / many + Math.random() * 0.4;
    const reach = far * (0.4 + Math.random() * 0.8);
    bit.animate([{ transform: "scale(1.5)", opacity: 1 }, { transform: `translate(${Math.cos(way) * reach}px, ${Math.sin(way) * reach + 24}px) scale(0.2)`, opacity: 0 }], { duration: 600 + Math.random() * 600, easing: "cubic-bezier(0.15, 0.8, 0.4, 1)" }).onfinish = () => bit.remove();
  }
}
const middle = (node) => {
  const box = node.getBoundingClientRect();
  return [box.left + box.width / 2, box.top + box.height / 2];
};
function floats(node, words, className = "fr-plus") {
  if (still()) return;
  const [x, y] = middle(node);
  const tag = document.createElement("b");
  tag.className = className;
  tag.textContent = words;
  tag.style.left = `${x - 20}px`;
  tag.style.top = `${y - 20}px`;
  document.body.append(tag);
  tag.animate([{ transform: "scale(0.4)", opacity: 0 }, { transform: "translateY(-26px) scale(1.15)", opacity: 1, offset: 0.25 }, { transform: "translateY(-110px)", opacity: 0 }], { duration: 1300, easing: "ease-out" }).onfinish = () => tag.remove();
}

// -- the neurons -------------------------------------------------------------------------------------------

const narrow = (w) => w < 861;
// Where the cells are: away from the words, round the phone and at the edges. x, y, how far their arms reach, how near.
const HERO = (w, h) =>
  narrow(w)
    ? [[w * 0.99, h * 0.045, 104, 0.85], [w * 0.98, h - 420, 170], [w * 0.02, h - 330, 140], [w * 0.92, h - 130, 130, 0.8], [w * 0.1, h - 70, 110, 0.8]]
    : [[w / 2 + 330, h * 0.36, 270], [w * 0.95, h * 0.2, 150, 0.8], [w * 0.05, h * 0.2, 170, 0.8], [w / 2 + 40, h * 0.13, 105, 0.6], [w * 0.03, h * 0.72, 180], [w * 0.94, h * 0.8, 200], [w / 2 - 90, h * 0.97, 130, 0.7], [w / 2 + 130, h * 0.72, 110, 0.6]];
const LAST = (w, h) => (narrow(w) ? [[w * 0.05, h * 0.12, 130], [w * 0.95, h * 0.3, 130], [w * 0.05, h * 0.85, 150], [w * 0.92, h * 0.95, 140]] : [[w * 0.1, h * 0.25, 210], [w * 0.3, h * 0.92, 180], [w * 0.88, h * 0.2, 220], [w * 0.7, h * 0.95, 190], [w * 0.98, h * 0.8, 150], [w * 0.02, h * 0.95, 150]]);
const nets = $$("[data-net]").map((host) => {
  const last = Boolean(host.dataset.net);
  const stage = host.parentElement;
  const live = net(host, last ? LAST : HERO, {
    still,
    fired: (k, on, x) => chime.pluck(k * 2 + on, { level: on ? 0.13 : 0.07, pan: x * 1.6 - 0.8 }),
    quiet: () => $$(last ? ":is(h2, p)" : ":is(h1, .lead)", stage), // nothing is drawn behind these words
    fade: (w) => (last ? 1 : narrow(w) ? 0.88 : 0.74),
  });
  host.classList.add("is-on");
  stage.addEventListener("pointerdown", (event) => {
    if (event.target.closest("a, button, input, label, form")) return;
    live.touch(event.clientX, event.clientY, 4);
    sparks(event.clientX, event.clientY, 12, 70);
  });
  let over = 0;
  stage.addEventListener("pointermove", (event) => {
    if (event.pointerType !== "mouse" || performance.now() - over < 220) return;
    over = performance.now();
    live.touch(event.clientX, event.clientY, 0, 130);
  }, { passive: true });
  return live;
});
addEventListener("scroll", () => nets.forEach((n) => n.awake()), { passive: true });

// -- the phone ------------------------------------------------------------------------------------------------

const tilt = $("[data-tilt]");
if (tilt && !still()) {
  const hero = $("[data-hero]");
  hero.classList.add("is-alive");
  hero.addEventListener("pointermove", (event) => {
    if (event.pointerType !== "mouse") return;
    const [x, y] = middle(tilt);
    tilt.style.setProperty("--ry", `${Math.max(-14, Math.min(14, (event.clientX - x) / 34))}deg`);
    tilt.style.setProperty("--rx", `${Math.max(-10, Math.min(10, (y - event.clientY) / 40))}deg`);
  }, { passive: true });
  const shots = $$(".fr-shot", tilt);
  const chips = $$(".fr-chip", tilt);
  const dark = () => (root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches);
  let at = 0;
  let seen = false;
  let turns = 18; // three times through them, then it holds still until it is touched
  const show = async (n) => {
    const shot = shots[n - 1];
    if (shot) {
      const from = dark() ? shot.dataset.night : shot.dataset.shot;
      if (!shot.src.endsWith(from)) shot.src = from;
      shot.hidden = false;
      try {
        await shot.decode();
      } catch {
        return; // offline: the screen before stays
      }
    }
    shots.forEach((s, i) => s.classList.toggle("is-shown", i === n - 1));
    chips.forEach((c, i) => c.classList.toggle("is-shown", i === n));
    at = n;
  };
  setTimeout(() => chips[0].classList.add("is-shown"), 900);
  setInterval(() => seen && !document.hidden && turns-- > 0 && show((at + 1) % (shots.length + 1)), 3200);
  new IntersectionObserver(([box]) => (seen = box.isIntersecting), { threshold: 0.35 }).observe(tilt);
  tilt.addEventListener("click", () => {
    show((at + 1) % (shots.length + 1));
    chime.pluck(at + 4);
  });
}

// -- the axon ---------------------------------------------------------------------------------------------------

const SVG = "http://www.w3.org/2000/svg";
const drawn = (name, to, className) => {
  const node = document.createElementNS(SVG, name);
  if (className) node.setAttribute("class", className);
  to.append(node);
  return node;
};
const made = (name, to, className) => {
  const node = Object.assign(document.createElement(name), { className });
  to.append(node);
  return node;
};
const ARMS = [[0, -30, 6, -14], [27, -15, 14, -4], [30, 12, 12, 10], [2, 30, -6, 15], [-28, 15, -12, 12], [-27, -16, -14, -4]];
const STEPS = 40;
const bands = $$("[data-band]").map((band, n) => {
  const axon = document.createElement("div");
  axon.className = "fr-axon";
  axon.setAttribute("aria-hidden", "true");
  const svg = drawn("svg", axon);
  const paths = ["is-dim", "is-sheath"].map((name) => drawn("path", svg, name));
  const cell = drawn("g", svg, "fr-cell");
  for (const [x, y, a, b] of ARMS) drawn("path", cell).setAttribute("d", `M0 0Q${a} ${b} ${x} ${y}`);
  drawn("circle", cell).setAttribute("r", "9");
  const lit = made("div", axon, "fr-lit");
  const inner = drawn("svg", lit);
  paths.push(drawn("path", inner, "is-lit"));
  const ring = made("i", axon, "fr-ring");
  const heads = [2, 1, 0].map((k) => made("i", axon, `fr-head k${k}`));
  band.prepend(axon);
  const one = { band, paths, cell, lit, inner, ring, heads, n, going: [], reached: false, done: false };
  new ResizeObserver(() => lay(one)).observe(band);
  return one;
});

function lay(one) {
  const [w, h] = [one.band.clientWidth, one.band.clientHeight];
  if (!w || !h) return;
  const wide = !narrow(w);
  const edge = wide ? Math.max(34, w / 2 - 510) : 8;
  const x = one.n % 2 ? w - edge : edge;
  const cy = wide ? 50 : 42;
  const way = `M${w / 2} ${cy}C${w / 2 + (x - w / 2) * 0.55} ${cy + 6} ${x} ${cy + 12} ${x} ${cy + 130}L${x} ${h - 150}C${x} ${h - 44} ${w / 2} ${h - 70} ${w / 2} ${h}`;
  for (const path of one.paths) path.setAttribute("d", way);
  one.cell.setAttribute("transform", `translate(${w / 2} ${cy})`);
  one.ring.style.left = `${w / 2}px`;
  one.ring.style.top = `${cy}px`;
  // The lit axon is as wide as it needs to be: half the band, not all of it, is what the device has to keep.
  const left = Math.min(x, w / 2) - 14;
  one.lit.style.left = `${left}px`;
  one.lit.style.width = `${Math.abs(x - w / 2) + 28}px`;
  one.inner.style.left = `${-left}px`;
  one.inner.style.width = `${w}px`;
  one.height = h;
  one.points = null;
  if (one.going.length) {
    one.done = true; // laid out again under a signal on its way: it has arrived
    rest(one);
  }
}

/** Where a signal is at each step of its way, a little slower as it leaves and as it arrives. */
function steps(one) {
  if (one.points) return one.points;
  const path = one.paths[2];
  const long = path.getTotalLength();
  one.time = Math.max(1300, Math.min(2600, long * 1.7));
  one.points = Array.from({ length: STEPS + 1 }, (_, i) => {
    const t = i / STEPS;
    return path.getPointAtLength(long * (0.5 * t + 0.5 * t * t * (3 - 2 * t)));
  });
  return one.points;
}
const rest = (one) => {
  for (const going of one.going) going.cancel();
  one.going = [];
};
/** The point of light goes down the axon, its tail after it; `share` of `time` is the way, and then nothing. */
function send(one, time, share = 1, how = {}) {
  const at = steps(one).map(({ x, y }, i) => ({ transform: `translate(${x}px, ${y}px)`, opacity: i % STEPS ? 1 : 0, offset: (i / STEPS) * share }));
  if (share < 1) at.push({ ...at.at(-1), offset: 1 });
  one.heads.forEach((head, i) => one.going.push(head.animate(at, { duration: time, delay: (how.delay || 0) + (2 - i) * 30, iterations: how.times || 1 })));
}

/** A band is reached: its cell takes light, and the signal goes down its axon, which stays lit behind it. */
function reach(one) {
  if (one.reached) return;
  one.reached = true;
  one.band.classList.add("is-reached");
  chime.pluck(one.n);
  if (still() || !one.band.animate || !one.height) return;
  const points = steps(one);
  const { time } = one;
  move(one.ring, [{ transform: "scale(0.15)", opacity: 1 }, { transform: "none", opacity: 0 }], { duration: 900 });
  // The lit axon comes out from behind an edge that goes down with the signal: a box that moves, and what is in it moved back.
  const how = { duration: time, fill: "backwards" };
  one.going.push(
    one.lit.animate(points.map(({ y }) => ({ transform: `translateY(${y - one.height}px)` })), how),
    one.inner.animate(points.map(({ y }) => ({ transform: `translateY(${one.height - y}px)` })), how),
  );
  send(one, time);
  one.going[0].onfinish = () => {
    one.done = true;
    const next = bands[one.n + 1];
    if (next && next.band.getBoundingClientRect().top < innerHeight - 60) reach(next);
    again(one);
  };
}
/** While a band is read, another signal goes by now and then: four times, then it rests until it is come back to. */
function again(one) {
  rest(one);
  if (one.done && one.near && !still()) send(one, one.time * 2.6, 1 / 2.6, { delay: 900, times: 4 });
}
const reading = new IntersectionObserver((seen) => {
  for (const { target, isIntersecting } of seen) {
    const one = bands.find((b) => b.band === target);
    one.near = isIntersecting;
    if (!isIntersecting) one.done && rest(one);
    else if (one.reached) one.done && again(one);
    else reach(one);
  }
}, { rootMargin: "0px 0px -38% 0px" });
for (const one of bands) reading.observe(one.band);

// -- what each band does ---------------------------------------------------------------------------------------------

/** Plays once, when a third of it is in sight. */
function whenSeen(node, play, share = 0.35) {
  if (!node) return;
  const eye = new IntersectionObserver(([box]) => {
    if (!box.isIntersecting) return;
    eye.disconnect();
    play();
  }, { threshold: share });
  eye.observe(node);
}

// Words and cards come up as they are reached.
if (!still()) {
  for (const part of $$(".fr-band:not(.is-place) :is(.fr-words > *, .fr-reasons li, .fr-proof .card, .fr-data > div, .fr-looks .swatch-btn, .fr-faces span)")) {
    if (part.getBoundingClientRect().top < innerHeight) continue;
    part.classList.add("is-waiting");
    const order = [...part.parentElement.children].indexOf(part);
    whenSeen(part, async () => {
      await wait(order * 90);
      part.classList.add("is-come");
      part.classList.remove("is-waiting");
      setTimeout(() => part.classList.remove("is-come"), 900);
    }, 0.1);
  }
}

// The neuron to tap (fire.js): at each tap sparks, and a chord from higher up.
const tap = $("[data-fire-tap]");
if (tap) {
  let taps = 0;
  tap.addEventListener("click", () => {
    const [x, y] = middle(tap);
    sparks(x, y, 26 + taps * 8, 150 + taps * 26);
    chime.chord(taps);
    if (tap.disabled) celebrate(tap);
    taps += 1;
  });
}

// The week fills itself: the classes, then each session into its gap; then the day off, and its sessions fly to others.
const week = $(".landing-week");
if (week) {
  const off = $("#lw-off", week);
  const pairs = $$(".lw-sess.from.moves", week).map((from) => [from, from.nextElementSibling?.matches(".lw-sess.to") ? from.nextElementSibling : null]);
  let mine = false;
  const fly = () => {
    if (!off.checked) {
      chime.whoosh();
      return;
    }
    chime.stamp();
    buzz([20]);
    move($(".lw-offcol b", week), [{ transform: "scale(3)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 260, easing: "cubic-bezier(0.5, 0, 0.9, 0.4)" });
    move(week, [{ transform: "none" }, { transform: "translateY(5px)" }, { transform: "none" }], { duration: 240, delay: 250 });
    pairs.forEach(([from, to], i) => {
      if (!to || still()) return;
      const [a, b] = [from.getBoundingClientRect(), to.getBoundingClientRect()];
      // `to` stands a little to the left until its place is taken (front.css): its own box, without that.
      const [dx, dy] = [a.left - (b.left + b.width * 0.31), a.top - b.top];
      to.animate([{ transform: `translate(${dx}px, ${dy}px)`, opacity: 1, zIndex: 9 }, { transform: `translate(${dx * 0.5}px, ${dy * 0.5 - 46}px) scale(1.16) rotate(4deg)`, opacity: 1, zIndex: 9, offset: 0.5 }, { transform: "none", opacity: 1, zIndex: 9 }], { duration: 760, delay: 420 + i * 170, easing: "cubic-bezier(0.4, 0, 0.2, 1)" });
      setTimeout(() => chime.drop(i + 5), 1130 + i * 170);
    });
  };
  off.addEventListener("change", fly);
  week.addEventListener("pointerdown", () => (mine = true), { once: true });
  if (!still()) {
    week.classList.add("is-armed");
    whenSeen(week, async () => {
      week.classList.remove("is-armed");
      $$(".lw-busy", week).forEach((b, i) => move(b, [{ opacity: 0, transform: "scale(0.7)" }, { opacity: 1, transform: "none" }], { duration: 320, delay: i * 45, easing: SPRING }));
      const sessions = $$(".lw-sess.from", week);
      sessions.forEach((s, i) => {
        const at = 760 + i * 150;
        move(s, [{ opacity: 0, transform: `translateY(-190px) rotate(${i % 2 ? 9 : -9}deg)` }, { opacity: 1, transform: "translateY(7px)", offset: 0.72 }, { opacity: 1, transform: "none" }], { duration: 560, delay: at });
        setTimeout(() => chime.drop(i), at + 400);
      });
      await wait(760 + sessions.length * 150 + 1300);
      if (mine || off.checked) return;
      off.checked = true;
      fly();
    }, 0.45);
  }
}

// A round of the games: one question at a time, points, and what comes in a row climbs.
const arcade = $("[data-arcade]");
if (arcade) {
  const rounds = $$("[data-round]", arcade);
  const [hud, score, next, over, total] = ["hud", "score", "next", "over", "total"].map((name) => $(`[data-${name}]`, arcade));
  const pips = $$(".fr-pips i", arcade);
  let [at, won, row] = [0, 0, 0];
  const show = (n) => {
    at = n;
    next.hidden = true;
    rounds.forEach((r, i) => (r.hidden = i !== n));
    if (n < rounds.length) {
      if (n) move(rounds[n], [{ opacity: 0, transform: "translateX(60px) rotate(3deg)" }, { opacity: 1, transform: "none" }], { duration: 420, easing: SPRING });
      return;
    }
    over.hidden = false;
    total.textContent = `${won}/${rounds.length}`;
    move(over, [{ opacity: 0, transform: "scale(0.8)" }, { opacity: 1, transform: "none" }], { duration: 480, easing: SPRING });
    if (won > 1) celebrate(total);
    chime.chord(won);
  };
  const again = () => {
    [won, row] = [0, 0];
    score.textContent = "0";
    over.hidden = true;
    pips.forEach((p) => (p.className = ""));
    for (const r of rounds) for (const input of $$("input", r)) [input.checked, input.disabled] = [false, false];
    show(0);
  };
  rounds.forEach((round, n) =>
    round.addEventListener("change", async (event) => {
      const chose = event.target;
      const good = chose.classList.contains("is-right");
      for (const input of $$("input", round)) input.disabled = true;
      pips[n].className = good ? "is-won" : "is-lost";
      if (good) {
        row += 1;
        won += 1;
        chime.right(row);
        buzz([14]);
        const label = chose.nextElementSibling;
        const gain = 10 * row;
        floats(label, `+${gain}`);
        sparks(...middle(label), 24, 140);
        score.textContent = String(Number(score.textContent) + gain);
        move(score, [{ transform: "scale(1.7)" }, { transform: "none" }], { duration: 420, easing: SPRING });
        await wait(1500);
        if (at === n) show(n + 1);
      } else {
        row = 0;
        chime.wrong();
        move(round, [0, -9, 8, -6, 4, 0].map((x) => ({ transform: `translateX(${x}px)` })), { duration: 380 });
        next.hidden = false; // the reason is there to be read, for as long as it takes
      }
    }),
  );
  $("button", next).addEventListener("click", () => show(at + 1));
  $("[data-again]", arcade).addEventListener("click", again);
  hud.hidden = false;
  again();
}

// The place: once it is seen its time goes by, from the sunset to the night, until the visitor takes the slider.
const stay = $("[data-window] [data-stay]");
if (stay && !still()) {
  let mine = false;
  for (const kind of ["pointerdown", "keydown"]) stay.addEventListener(kind, () => (mine = true));
  const at = (value) => {
    stay.value = String(value);
    stay.dispatchEvent(new Event("input"));
  };
  at(0);
  whenSeen($("[data-window]"), () => {
    const began = performance.now();
    const go = (now) => {
      const share = Math.min(1, Math.max(0, now - began - 900) / 15_000);
      if (mine) return;
      at(Math.round(share * 100));
      if (share < 1) requestAnimationFrame(go);
    };
    requestAnimationFrame(go);
  }, 0.4);
}

// The class: join one who is studying, a cheer, the session's points, and up the league.
const live = $("[data-live]");
if (live) {
  const [me, league, mine, points] = ["me", "league", "mine", "points"].map((name) => $(`[data-${name}]`, live));
  const first = Number(points.textContent);
  let joined = false;
  me.hidden = true;
  const gain = (n) => {
    const now = Number(points.textContent) + n;
    points.textContent = String(now);
    floats(points, `+${n}`);
    move(points, [{ transform: "scale(1.8)" }, { transform: "none" }], { duration: 400, easing: SPRING });
    const above = mine.previousElementSibling;
    if (!above || Number(above.lastElementChild.textContent) >= now) return false;
    const [a, b] = [mine.getBoundingClientRect().top, above.getBoundingClientRect().top];
    above.before(mine);
    move(mine, [{ transform: `translateY(${a - b}px) scale(1.04)`, zIndex: 2 }, { transform: "none", zIndex: 2 }], { duration: 620, easing: SPRING });
    move(above, [{ transform: `translateY(${b - a}px)` }, { transform: "none" }], { duration: 620 });
    return true;
  };
  const join = async (button) => {
    if (joined) return;
    joined = true;
    for (const one of $$("[data-join]", live)) one.disabled = true;
    button.closest("li").after(me);
    me.hidden = false;
    move(me, [{ opacity: 0, transform: "translateX(-30px)" }, { opacity: 1, transform: "none" }], { duration: 420, easing: SPRING });
    chime.right(0);
    buzz([14]);
    for (const [i, cheer] of ["👏", "🔥", "💪", "👏", "✨"].entries()) {
      if (still()) break;
      const up = Object.assign(document.createElement("span"), { className: "fr-cheer", textContent: cheer });
      up.style.left = `${18 + i * 16}%`;
      up.style.top = "34%";
      live.append(up);
      up.animate([{ transform: "translateY(20px) scale(0.3)", opacity: 0 }, { transform: "translateY(-30px) scale(1.2)", opacity: 1, offset: 0.3 }, { transform: `translate(${(i - 2) * 16}px, -190px) rotate(${(i - 2) * 14}deg)`, opacity: 0 }], { duration: 1800, delay: 300 + i * 140, fill: "backwards", easing: "ease-out" }).onfinish = () => up.remove();
    }
    await wait(1300);
    gain(Number(live.dataset.done));
    chime.pluck(5);
    await wait(900);
    if (gain(Number(live.dataset.proof))) celebrate(mine);
    chime.chord(2);
  };
  // The page shows how it ends; here it starts, a session and a classmate's word before that, one place down.
  points.textContent = String(first - Number(live.dataset.done) - Number(live.dataset.proof));
  league.append(mine);
  for (const button of $$("[data-join]", live)) button.addEventListener("click", () => join(button));
  whenSeen(live, async () => {
    const button = $("[data-join]", live);
    for (let i = 0; i < 3 && !joined; i++) {
      move(button, [{ transform: "none" }, { transform: "scale(1.16)" }, { transform: "none" }], { duration: 480 });
      await wait(1500);
    }
    if (!joined) join(button);
  }, 0.6);
}

// The streak: a day at a time, one missed, and repaired. Each day sends its light to the fire, which grows with it; the
// number grows with the fire, inside it. Then the badge comes.
const streak = $("[data-streak]");
if (streak && !still()) {
  const days = $$(".fr-days li", streak);
  const [blaze, count, prize] = [$(".fr-blaze", streak), $("[data-days]", streak), $(".fr-won", streak)];
  const set = (n) => {
    count.textContent = String(n);
    blaze.style.transform = `scale(${0.6 + (0.4 * n) / days.length})`;
    blaze.classList.toggle("is-out", !n);
  };
  const swell = (much, how) => move($(".fr-breath", blaze), [{ transform: "none" }, { transform: `scale(${much})`, offset: 0.35 }, { transform: "none" }], { duration: 460, ...how });
  /** A day's light goes up to the fire, in an arc. */
  const give = async (day) => {
    const [[x0, y0], [x1, y1], box] = [middle(day.firstElementChild), middle(count), streak.getBoundingClientRect()];
    const spark = made("i", streak, "fr-give");
    const at = (k) => `translate(${x0 - box.left + (x1 - x0) * k}px, ${y0 - box.top + (y1 - y0) * k - Math.sin(Math.PI * k) * 40}px)`;
    await spark.animate(Array.from({ length: 13 }, (_, i) => ({ transform: at(i / 12), opacity: i < 11 ? 1 : 0.3 })), { duration: 360, easing: "linear" }).finished.catch(() => {});
    spark.remove();
  };
  days.forEach((d) => d.classList.add("is-off"));
  set(0);
  prize.classList.add("is-waiting");
  whenSeen(streak, async () => {
    // The tongues sway, each at its own pace, and embers go up; for a minute, then the fire stands still.
    $$(".fr-tongue", blaze).forEach((tongue, i) => {
      const [lean, tall] = [[1.6, 1.02], [-2.4, 1.05], [3, 1.08]][i];
      move(tongue, [{ transform: `skewX(${-lean}deg) scaleY(${2 - tall})` }, { transform: `skewX(${lean}deg) scaleY(${tall})` }], { duration: 1150 - i * 240, iterations: 54, direction: "alternate", easing: "ease-in-out" });
    });
    for (let i = 0; i < 6; i++) {
      const ember = made("i", blaze.parentElement, "fr-ember");
      const [x, drift] = [-52 + i * 21, i % 2 ? 16 : -16];
      move(ember, [{ transform: `translate(${x}px, 0) scale(1)`, opacity: 0 }, { transform: `translate(${x + drift}px, -90px) scale(0.8)`, opacity: 1, offset: 0.4 }, { transform: `translate(${x - drift}px, -210px) scale(0.2)`, opacity: 0 }], { duration: 2100 + i * 230, delay: 1400 + i * 420, iterations: 24 }).onfinish = () => ember.remove();
    }
    await wait(300);
    let lit = 0;
    for (const day of days) {
      day.classList.remove("is-off");
      move(day.firstElementChild, [{ transform: "scale(0.3)" }, { transform: "none" }], { duration: 420, easing: SPRING });
      if (day.classList.contains("is-fixed")) {
        day.classList.add("is-lost");
        chime.wrong();
        swell(0.8);
        await wait(420);
      } else {
        await give(day);
        set(++lit);
        swell(1.09);
        chime.pluck(lit + 1);
      }
      await wait(110);
    }
    await wait(500);
    const missed = days.find((d) => d.classList.contains("is-lost"));
    missed.classList.remove("is-lost");
    move(missed.firstElementChild, [{ transform: "scale(2) rotate(-200deg)" }, { transform: "none" }], { duration: 640, easing: SPRING });
    chime.right(2);
    await wait(420);
    await give(missed);
    set(days.length);
    swell(1.22, { duration: 620 });
    await wait(500);
    prize.classList.add("is-come");
    prize.classList.remove("is-waiting");
    celebrate(prize);
    chime.chord(3);
  }, 0.55);
}

// A look tried: the page puts it on in a circle from the tap, and the plan made here starts with it.
const looks = $$("[data-look]");
for (const look of looks) {
  look.addEventListener("click", async () => {
    const [x, y] = middle(look);
    const wear = () => {
      root.dataset.light = look.dataset.light;
      root.dataset.dark = look.dataset.dark;
      for (const one of looks) one.setAttribute("aria-pressed", String(one === look));
    };
    chime.whoosh();
    chime.chord(looks.indexOf(look));
    for (const form of $$('form[action="/start"]')) {
      let kept = $('input[name="look"]', form);
      if (!kept) {
        kept = Object.assign(document.createElement("input"), { type: "hidden", name: "look" });
        form.prepend(kept);
      }
      kept.value = look.dataset.look;
    }
    if (still() || !document.startViewTransition) wear();
    else {
      const change = document.startViewTransition(wear);
      await change.ready.catch(() => {});
      const far = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
      root.animate({ clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${far}px at ${x}px ${y}px)`] }, { duration: 720, easing: "cubic-bezier(0.4, 0, 0.2, 1)", pseudoElement: "::view-transition-new(root)" });
      await change.finished.catch(() => {});
    }
    document.dispatchEvent(new Event("cps:look"));
  });
}
for (const [i, someone] of $$("[data-faces] span").entries()) {
  someone.addEventListener("click", () => {
    move(someone, [{ transform: "none" }, { transform: "translateY(-46px) rotate(-14deg) scale(1.14)" }, { transform: "none" }], { duration: 620, easing: SPRING });
    chime.pluck(i + 3);
  });
}

// The numbers of the session explained count up, its bar fills.
const why = $("[data-why]");
if (why && !still()) {
  whenSeen(why, () => {
    for (const number of $$("[data-up]", why)) countUp(number, 0, 1300);
    move($(".fr-bar i", why), [{ transform: "translateX(-100%)" }, { transform: "none" }], { duration: 1300 });
  });
}

// The last words lead back to the first field, ready to type in.
$("[data-go]")?.addEventListener("click", () => {
  nets.forEach((n) => n.all());
  chime.chord(4);
  setTimeout(() => $('#exams [name="s0_name"]')?.focus({ preventScroll: true }), 900);
});
