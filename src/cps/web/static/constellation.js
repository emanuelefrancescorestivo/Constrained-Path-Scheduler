// A course as a constellation (DECISIONS.md D396). The page has its topics as a list, in the order they were taught;
// here each gets its place, the first at the foot, one to a row, so that no name lies on another. How far left or
// right it stands, and which side its name is on, are loosened until the names have room and the threads between them
// are slanted and cross no name. The same course has the same figure each time, at the same width.
// Once the class's threads are read (D399) a star is joined to the nearest it rests on, where that is among the three
// before it, and by dots to one of them where it is not; a star touched lights all it rests on and all that rest on it.
import { crossing, random } from "./storysky.js";

let box = globalThis.document?.querySelector("[data-constellation]");
const ROW = 32; // between two weeks
const NEAR = 25; // between two topics of one week
const EDGE = 16; // the least a star keeps from the sides
const GAP = 16; // from a star's middle to its name
const BACK = 3; // how many taught before it a star's own thread may go to

// How much of a thread lies on the name of `s`, a star between its two.
const over = (a, b, s) => {
  if (s === a || s === b) return 0;
  const [from, to] = s.side > 0 ? [s.x - 9, s.x + GAP + s.w] : [s.x - GAP - s.w, s.x + 9];
  const t = (s.y - a.y) / (b.y - a.y);
  const x = a.x + (b.x - a.x) * t;
  const lean = Math.abs((b.x - a.x) / (b.y - a.y)) * (s.h / 2 + 2);
  return t > 0 && t < 1 && x + lean > from && x - lean < to ? 1 : 0;
};

// The nearest a star rests on, of the three before it: -1 for none.
const own = (name, i) => Math.max(-1, ...(name.on || []).filter((j) => j < i && j >= i - BACK));

// Where each star stands, in `W` px: `names` are the sizes of what it is called, from the foot up, each with what it
// rests on (`on`, places in the list).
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
  // Each star's thread, to what it rests on or to the one before it, and which threads a star has to do with.
  const spans = stars.slice(1).map((s, k) => (own(s, k + 1) < 0 ? [k, k + 1] : [own(s, k + 1), k + 1]));
  const touched = stars.map((_, i) => spans.filter(([a, b]) => a <= i && i <= b));
  const cost = (i) => {
    let e = 1.5 * ((stars[i].x - rather[i]) / W) ** 2;
    for (const [a, b] of touched[i]) {
      e += thread(stars[a], stars[b]);
      for (let k = a + 1; k < b; k++) e += 0.6 * over(stars[a], stars[b], stars[k]);
    }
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

// Each joined to one of the three taught before it: the nearest it rests on, else the nearest whose thread lies on no
// name and crosses no other.
export function threads(stars) {
  const out = [];
  stars.forEach((s, i) => {
    if (!i) return;
    const to = own(s, i);
    if (to >= 0) {
      out.push([stars[to], s, true]);
      return;
    }
    const before = stars.slice(Math.max(0, i - BACK), i).reverse();
    const price = (o, k) =>
      Math.hypot(o.x - s.x, o.y - s.y) * (k ? 1 : 0.8) +
      400 * before.reduce((n, q) => n + over(o, s, q), 0) +
      400 * out.filter(([a, b]) => a !== o && b !== o && crossing(o, s, a, b)).length;
    out.push([before.map((o, k) => [price(o, k), o]).sort((p, q) => p[0] - q[0])[0][1], s, false]);
  });
  return out;
}

// The way between two stars that are not next to each other: bent to the side where it lies on the fewest names.
export function bend(stars, a, b, W) {
  const far = Math.hypot(b.x - a.x, b.y - a.y);
  const [nx, ny] = [-(b.y - a.y) / far, (b.x - a.x) / far];
  const names = stars.filter((s) => s !== a && s !== b);
  const at = (c, t) => [(1 - t) ** 2 * a.x + 2 * t * (1 - t) * c[0] + t * t * b.x, (1 - t) ** 2 * a.y + 2 * t * (1 - t) * c[1] + t * t * b.y];
  const price = (off) => {
    const c = [(a.x + b.x) / 2 + nx * off, (a.y + b.y) / 2 + ny * off];
    let e = Math.abs(off) / 400;
    for (let t = 0.04; t < 1; t += 0.04) {
      const [x, y] = at(c, t);
      if (x < 4 || x > W - 4) e += 2;
      for (const s of names) {
        const [from, to] = s.side > 0 ? [s.x - 8, s.x + GAP + s.w] : [s.x - GAP - s.w, s.x + 8];
        if (x > from && x < to && Math.abs(y - s.y) < s.h / 2 + 2) e += 1;
      }
    }
    return [e, c];
  };
  return [0, 0.12, -0.12, 0.26, -0.26, 0.42, -0.42, 0.6, -0.6, 0.8, -0.8, 1.05, -1.05].map((k) => price(k * far)).sort((p, q) => p[0] - q[0])[0][1];
}

const SVG = "http://www.w3.org/2000/svg";
const p = (n) => n.toFixed(1);
const lit = (li) => li.matches(".is-held, .is-fading");

let looking; // what follows the width of the constellation shown

async function draw(fresh = false) {
  const sky = box.querySelector(".cs-sky");
  const lines = box.querySelector(".cs-lines");
  const items = [...box.querySelectorAll(".cs-star")];
  // Its letters first, so that the names are measured in them; not for long, on a slow line.
  await Promise.race([document.fonts.load('italic 17px "Repetita Modern"', "aZ"), new Promise((go) => setTimeout(go, 900))]).catch(() => {});
  let wide = 0;
  let stars = [];
  let H = 0;
  const rests = (li) => (li.dataset.on || "").split(" ").filter(Boolean).map((n) => n - 1);

  const path = (d, name, n, whole = true) => {
    const line = document.createElementNS(SVG, "path");
    line.setAttribute("d", d);
    if (whole) line.setAttribute("pathLength", "1"); // drawn from one end to the other; dots keep their own size
    if (name) line.setAttribute("class", name);
    line.style.setProperty("--n", n);
    return line;
  };
  // Up to the edge of each star, not to its middle.
  const straight = (a, b) => {
    const d = Math.hypot(b.x - a.x, b.y - a.y);
    const [cx, cy] = [(b.x - a.x) / d, (b.y - a.y) / d];
    const off = (s) => (lit(s.li) ? 11 : 7);
    return `M${p(a.x + cx * off(a))} ${p(H - a.y - cy * off(a))}L${p(b.x - cx * off(b))} ${p(H - b.y + cy * off(b))}`;
  };

  // The threads: each star's own, then those of the star that is on.
  const join = () => {
    const joined = items.some((li) => li.dataset.on);
    const base = threads(stars);
    lines.replaceChildren(
      ...base.map(([a, b, rest]) => {
        const far = b.li.matches(".is-ahead");
        const name = joined && !rest ? "is-order" : far ? "is-far" : "";
        return path(straight(a, b), name, stars.indexOf(b), !name);
      }),
    );
    const at = items.findIndex((li) => li.matches(".is-on"));
    const s = stars[at];
    if (!s) return;
    const near = [...s.on.map((j) => [stars[j], s]), ...stars.filter((o) => o.on.includes(at)).map((o) => [s, o])].filter(([a, b]) => a && b);
    for (const li of items) li.classList.toggle("is-near", near.some(([a, b]) => a.li === li || b.li === li));
    sky.classList.toggle("has-near", near.length > 0);
    near.forEach(([a, b], k) => {
      const beside = base.some(([c, d]) => c === a && d === b);
      const [cx, cy] = beside ? [] : bend(stars, a, b, wide);
      const d = beside ? straight(a, b) : `M${p(a.x)} ${p(H - a.y)}Q${p(cx)} ${p(H - cy)} ${p(b.x)} ${p(H - b.y)}`;
      lines.append(path(d, b === s ? "is-lit" : "is-lit is-up", k));
    });
  };

  const place = () => {
    const W = sky.clientWidth;
    if (!W || W === wide) return;
    wide = W;
    box.classList.add("is-sky");
    const names = items.map((li) => {
      const name = li.querySelector("span").getBoundingClientRect();
      return { w: name.width, h: name.height, week: li.dataset.week, on: rests(li), li };
    });
    stars = layout(names, W, box.dataset.constellation);
    H = stars.at(-1).y + Math.max(24, stars.at(-1).h / 2 + 10);
    lines.setAttribute("height", H);
    stars.forEach((s, i) => {
      s.li.classList.toggle("is-left", s.side < 0);
      s.li.style.setProperty("--x", `${s.x.toFixed(1)}px`);
      s.li.style.setProperty("--y", `${(H - s.y).toFixed(1)}px`);
      s.li.style.setProperty("--n", i);
    });
    join();
  };
  if (fresh) box.classList.add("is-fresh");
  place();
  looking?.disconnect();
  looking = new ResizeObserver(place);
  looking.observe(sky);

  // A star touched has its card at once, in the place of the one before it, and lights its threads.
  const choose = (star) => {
    const card = box.querySelector(star.querySelector("a").hash);
    for (const on of box.querySelectorAll(".is-on")) on.classList.remove("is-on", "is-lit");
    star.classList.add("is-on");
    card.classList.add("is-on", "is-lit");
    sky.classList.add("is-touched");
    join();
    if (location.hash.startsWith("#t")) history.replaceState(history.state, "", location.pathname + location.search);
  };

  // What a topic rests on, put right in its card: each tap is saved as it is made, and its thread comes or goes.
  const mend = async (link) => {
    const card = link.closest(".cs-card");
    const open = card.querySelector(".cs-form");
    if (open) {
      open.remove();
      return;
    }
    let answer;
    try {
      answer = await fetch(link.href, { headers: { "X-Requested-With": "fetch" }, cache: "no-store" });
    } catch {
      /* offline: the link's own page says so */
    }
    if (!answer?.ok) {
      location.href = link.href;
      return;
    }
    (card.querySelector(".cs-why") || link.closest(".cs-rests")).insertAdjacentHTML("afterend", await answer.text());
    const form = card.querySelector(".cs-form");
    form.scrollIntoView({ block: "nearest" });
    const star = items.find((li) => li.querySelector("a").hash === `#${card.id}`);
    const save = async () => {
      const said = await fetch(form.action, { method: "POST", body: new FormData(form), headers: { "X-Requested-With": "fetch" }, keepalive: true }).catch(() => null);
      if (said?.ok) return;
      const [{ toast }, { t }] = await Promise.all([import("./ui.js"), import("./i18n.js")]);
      toast(t("That did not work. Try again."), { bad: true });
    };
    form.addEventListener("change", () => {
      save();
      const said = [...form.querySelectorAll("input:checked")].map((input) => items.findIndex((li) => li.dataset.id === input.value)).filter((i) => i >= 0);
      star.dataset.on = said.map((i) => i + 1).join(" ");
      stars[items.indexOf(star)].on = said;
      const rest = card.querySelector("[data-rests]");
      rest.hidden = !said.length;
      rest.querySelector("[data-names]").replaceChildren(
        ...said.flatMap((i, k) => {
          const name = document.createElement("a");
          name.href = `#t${i + 1}`;
          name.textContent = items[i].textContent.trim();
          return k ? [" · ", name] : [name];
        }),
      );
      card.querySelector(".cs-why")?.remove();
      sky.classList.add("is-touched");
      join();
    });
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      form.remove();
    });
  };

  box.addEventListener("click", (event) => {
    const link = event.target.closest("a");
    const star = link && (link.closest(".cs-star") || (/^#t\d+$/.test(link.getAttribute("href")) && items[link.hash.slice(2) - 1]));
    if (star) {
      event.preventDefault();
      choose(star);
    } else if (link?.matches(".cs-fix")) {
      event.preventDefault();
      mend(link);
    }
  });
}

// The class's threads, when nobody's page has had them read yet: asked for once the student looks at the sky.
async function ask(times = 0) {
  const from = box;
  const wait = box.querySelector(".cs-wait");
  if (wait) wait.hidden = false;
  let answer;
  try {
    answer = await fetch(box.dataset.threads, { method: "POST", headers: { "X-Requested-With": "fetch" } });
  } catch {
    /* offline: the sky stays as it is */
  }
  if (answer?.status === 202 && times < 6) {
    setTimeout(() => ask(times + 1), 4000);
    return;
  }
  const text = answer?.status === 200 ? await answer.text() : "";
  if (wait) wait.hidden = true;
  // Not under a student who has already begun to put something right.
  if (!text || box !== from || box.querySelector(".cs-form")) return;
  const on = box.querySelector(".cs-star.is-on a")?.hash;
  const part = new DOMParser().parseFromString(text, "text/html").querySelector("[data-constellation]");
  if (!part) return;
  if (on) {
    for (const was of part.querySelectorAll(".is-on")) was.classList.remove("is-on");
    part.querySelector(`.cs-star a[href="${on}"]`)?.closest(".cs-star").classList.add("is-on");
    part.querySelector(on)?.classList.add("is-on");
  }
  box.replaceWith(part);
  box = part;
  await draw(true);
}

if (box) {
  draw().then(() => {
    if (!box.dataset.threads) return;
    const seen = new IntersectionObserver((found) => {
      if (!found.some((f) => f.isIntersecting)) return;
      seen.disconnect();
      setTimeout(ask, 600);
    });
    seen.observe(box.querySelector(".cs-sky"));
  });
}
