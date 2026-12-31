// A course as a constellation (DECISIONS.md D396). The page has its topics as a list, in the order they were taught;
// here each gets its place, the first at the foot, one to a row, so that no name lies on another. How far left or
// right it stands, and which side its name is on, are loosened until the names have room and the threads between them
// are slanted and cross no name. The same course has the same figure each time, at the same width.
import { crossing, random } from "./storysky.js";

const box = globalThis.document?.querySelector("[data-constellation]");
const ROW = 32; // between two weeks
const NEAR = 25; // between two topics of one week
const EDGE = 16; // the least a star keeps from the sides
const GAP = 16; // from a star's middle to its name

// Where each star stands, in `W` px: `names` are the sizes of what it is called, from the foot up.
export function layout(names, W, seed) {
  const rnd = random(seed);
  let y = Math.max(22, (names[0]?.h || 0) / 2 + 6);
  const stars = names.map((name, i) => {
    const before = names[i - 1];
    if (before) y += Math.max(name.week === before.week ? NEAR : ROW, (name.h + before.h) / 2 + 5);
    return { ...name, x: 0, y, side: 1 };
  });
  const room = (s, side) => (side > 0 ? [EDGE, W - GAP - s.w - 10] : [GAP + s.w + 10, W - EDGE]);
  const put = (s, side, share) => {
    const [from, to] = room(s, side);
    s.side = side;
    s.x = from + Math.max(0, to - from) * share;
  };
  // Where it would rather be: a walk that crosses the sheet and comes back, never a straight column.
  let at = rnd();
  const rather = stars.map(() => (at = Math.min(0.94, Math.max(0.06, at + (rnd() < 0.24 ? 1 : -1) * (at > 0.5 ? 1 : -1) * (0.16 + 0.5 * rnd())))) * W);
  const thread = (a, b) => {
    const far = b.x - a.x;
    const d = Math.abs(far) / W;
    let e = 14 * Math.max(0, 0.1 - d) ** 2 + 3 * Math.max(0, d - 0.5) ** 2;
    // A thread leaves through a name on its own side: by how much of the name it lies on.
    const on = (s) => Math.max(0, Math.min(s.w, (Math.abs(far) * (s.h / 2 + 4)) / (b.y - a.y) - GAP)) / W;
    if (a.side === Math.sign(far)) e += 2.2 * on(a);
    if (b.side === -Math.sign(far)) e += 2.2 * on(b);
    return e;
  };
  const cost = (i) => {
    const s = stars[i];
    let e = 1.5 * ((s.x - rather[i]) / W) ** 2;
    if (i) e += thread(stars[i - 1], s);
    if (i + 1 < stars.length) e += thread(s, stars[i + 1]);
    return e;
  };
  for (const s of stars) put(s, rnd() < 0.5 ? 1 : -1, rnd());
  const steps = 260 * stars.length;
  for (let k = 0; k < steps; k++) {
    const heat = 0.05 * (1 - k / steps) ** 2 + 1e-7;
    const i = Math.floor(rnd() * stars.length);
    const [x, side, was] = [stars[i].x, stars[i].side, cost(i)];
    put(stars[i], rnd() < 0.3 ? -side : side, rnd());
    const now = cost(i);
    if (now > was && rnd() >= Math.exp((was - now) / heat)) Object.assign(stars[i], { x, side });
  }
  return stars;
}

// Each joined to one of the three taught before it: the nearest whose thread lies on no name and crosses no other.
export function threads(stars) {
  const out = [];
  const over = (a, b, s) => {
    if (s === a || s === b) return 0;
    const [from, to] = s.side > 0 ? [s.x - 9, s.x + GAP + s.w] : [s.x - GAP - s.w, s.x + 9];
    const t = (s.y - a.y) / (b.y - a.y);
    const x = a.x + (b.x - a.x) * t;
    const lean = Math.abs((b.x - a.x) / (b.y - a.y)) * (s.h / 2 + 2);
    return t > 0 && t < 1 && x + lean > from && x - lean < to ? 1 : 0;
  };
  stars.forEach((s, i) => {
    if (!i) return;
    const before = stars.slice(Math.max(0, i - 3), i).reverse();
    const price = (o, k) =>
      Math.hypot(o.x - s.x, o.y - s.y) * (k ? 1 : 0.8) +
      400 * stars.slice(Math.max(0, i - 3), i).reduce((n, q) => n + over(o, s, q), 0) +
      400 * out.filter(([a, b]) => a !== o && b !== o && crossing(o, s, a, b)).length;
    out.push([before.map((o, k) => [price(o, k), o]).sort((p, q) => p[0] - q[0])[0][1], s]);
  });
  return out;
}

async function draw() {
  const sky = box.querySelector(".cs-sky");
  const lines = box.querySelector(".cs-lines");
  const items = [...box.querySelectorAll(".cs-star")];
  // Its letters first, so that the names are measured in them; not for long, on a slow line.
  await Promise.race([document.fonts.load('italic 17px "Repetita Modern"', "aZ"), new Promise((go) => setTimeout(go, 900))]).catch(() => {});
  let wide = 0;
  const place = () => {
    const W = sky.clientWidth;
    if (!W || W === wide) return;
    wide = W;
    box.classList.add("is-sky");
    const names = items.map((li) => {
      const name = li.querySelector("span").getBoundingClientRect();
      return { w: name.width, h: name.height, week: li.dataset.week, li };
    });
    const stars = layout(names, W, box.dataset.constellation);
    const H = stars.at(-1).y + Math.max(24, stars.at(-1).h / 2 + 10);
    lines.setAttribute("height", H);
    stars.forEach((s, i) => {
      s.li.classList.toggle("is-left", s.side < 0);
      s.li.style.setProperty("--x", `${s.x.toFixed(1)}px`);
      s.li.style.setProperty("--y", `${(H - s.y).toFixed(1)}px`);
      s.li.style.setProperty("--n", i);
    });
    lines.replaceChildren(
      ...threads(stars).map(([a, b]) => {
        const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
        const d = Math.hypot(b.x - a.x, b.y - a.y);
        const [cx, cy] = [(b.x - a.x) / d, (b.y - a.y) / d];
        const off = (s) => (s.li.matches(".is-held, .is-fading") ? 11 : 7);
        const p = (n) => n.toFixed(1);
        path.setAttribute("d", `M${p(a.x + cx * off(a))} ${p(H - a.y - cy * off(a))}L${p(b.x - cx * off(b))} ${p(H - b.y + cy * off(b))}`);
        path.setAttribute("pathLength", "1");
        if (b.li.matches(".is-ahead")) path.classList.add("is-far");
        path.style.setProperty("--n", stars.indexOf(b));
        return path;
      }),
    );
  };
  place();
  new ResizeObserver(place).observe(sky);

  // A star touched has its card at once, in the place of the one before it.
  box.addEventListener("click", (event) => {
    const star = event.target.closest(".cs-star");
    if (!star) return;
    event.preventDefault();
    const card = box.querySelector(star.querySelector("a").hash);
    for (const on of box.querySelectorAll(".is-on")) on.classList.remove("is-on", "is-lit");
    star.classList.add("is-on");
    card.classList.add("is-on", "is-lit");
    if (location.hash.startsWith("#t")) history.replaceState(history.state, "", location.pathname + location.search);
  });
}
if (box) draw();
