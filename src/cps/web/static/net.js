// The front page's living neurons (DECISIONS.md D366, D367), drawn with a pen as the app's own are (D330,
// benchmarks/look_art.py): cells whose arms wander, thin out and fork, and axons from one to the next. A signal starts from
// the body, runs out along the arms in gold and goes down the axon to the next cell. They fire by themselves now and then,
// and where they are touched.
//
// Nothing is painted frame by frame (AUDIT 312): a phone that saves power gives a script half its frames or fewer. What
// stands still is one sheet; the gold of a cell is the same arms in six rings, painted once, that come on one after the
// other; a signal is a few points of light. Rings and points only change opacity and transform, which the device moves by
// itself, at its own pace, whatever the page is doing.
const TAU = Math.PI * 2;
const SPEED = 330; // pixels a second along an arm
const ALONG = 620; // and along an axon
const TRAIL = 0.36; // seconds the bright part takes to go by
const GLOW = 1.3; // seconds an arm stays warm after it
const RINGS = 6;
const AWAKE = 25_000;

const rng = (seed) => () => {
  seed = (seed * 16807) % 2147483647;
  return (seed - 1) / 2147483646;
};

/** A cell's arms as short straight pieces, each knowing how far it is from the body along the arm, and the way
 *  from the body to every tip. */
function grown(seed, reach) {
  const r = rng(seed);
  const pieces = [];
  const tips = [];
  const body = reach * 0.13;
  const arm = (x, y, way, long, wide, forks, far, path) => {
    const bend = (r() - 0.5) * 1.1;
    const [ax, ay] = [x + Math.cos(way + bend) * long * 0.45, y + Math.sin(way + bend) * long * 0.45];
    way += (r() - 0.5) * 0.5;
    const [bx, by] = [x + Math.cos(way) * long, y + Math.sin(way) * long];
    let [px, py] = [x, y];
    for (let i = 1; i <= 7; i++) {
      const k = i / 7;
      const nx = (1 - k) ** 2 * x + 2 * k * (1 - k) * ax + k * k * bx;
      const ny = (1 - k) ** 2 * y + 2 * k * (1 - k) * ay + k * k * by;
      const next = far + Math.hypot(nx - px, ny - py);
      pieces.push([px, py, nx, ny, next, Math.max(0.6, wide * (1 - 0.35 * k))]);
      [px, py, far] = [nx, ny, next];
      path = [...path, [nx, ny, next]];
    }
    if (!forks) {
      tips.push(path);
      return;
    }
    const spread = 0.32 + r() * 0.34;
    arm(bx, by, way - spread, long * (0.6 + r() * 0.2), wide * 0.6, forks - 1, far, path);
    arm(bx, by, way + spread, long * (0.5 + r() * 0.24), wide * 0.6, forks - 1, far, path);
  };
  const arms = 6 + Math.floor(r() * 2);
  const roots = [];
  for (let k = 0; k < arms; k++) {
    const way = (TAU * (k + (r() - 0.5) * 0.45)) / arms;
    roots.push([way, body * (1.7 + r() * 0.7)]);
    const [x, y] = [Math.cos(way) * body, Math.sin(way) * body];
    arm(x, y, way, reach * (0.33 + r() * 0.1), reach * 0.024, 3, 0, [[x, y, 0]]);
  }
  return { pieces, tips, roots, body, long: Math.max(...tips.map((t) => t.at(-1)[2])) };
}

export function net(host, places, { still = () => false, fired = () => {}, quiet = () => [], fade = () => 1 } = {}) {
  const root = document.documentElement;
  let [W, H, dots] = [0, 0, 1];
  let cells = [];
  let links = [];
  let motes = [];
  let ink = {};
  let lines = []; // where the words are that nothing is drawn behind
  let [seen, beating] = [false, 0];
  let touched = performance.now();

  const calm = () => performance.now() - touched > AWAKE;
  const made = (name, className) => {
    const node = document.createElement(name);
    node.className = className;
    host.append(node);
    return node;
  };
  /** A sheet to draw on, `w` by `h` with its corner at `x`, `y` of the page's part. */
  const sheet = (className, x, y, w, h) => {
    const canvas = made("canvas", className);
    canvas.width = Math.ceil(w * dots);
    canvas.height = Math.ceil(h * dots);
    for (const [name, value] of Object.entries({ left: x, top: y, width: w, height: h })) canvas.style[name] = `${value}px`;
    const c = canvas.getContext("2d");
    c.scale(dots, dots);
    c.translate(-x, -y);
    c.lineCap = "round";
    return [canvas, c];
  };

  const colours = () => {
    const style = getComputedStyle(host);
    ink = { line: style.getPropertyValue("--net-ink").trim(), fire: style.getPropertyValue("--net-fire").trim(), core: style.getPropertyValue("--net-core").trim(), seen: Number(style.getPropertyValue("--net-seen")) || 0.5 };
  };

  /** Rubs out what would stand behind the words, softly, and what comes near the lower edge. */
  function clear(c) {
    c.globalAlpha = 1;
    c.globalCompositeOperation = "destination-out";
    const from = H * fade(W);
    if (from < H) {
      const down = c.createLinearGradient(0, from, 0, H);
      down.addColorStop(0, "transparent");
      down.addColorStop(1, "#000");
      c.fillStyle = down;
      c.fillRect(-W, from, 3 * W, H);
    }
    c.fillStyle = "rgb(0 0 0 / 17%)";
    for (const [x, y, w, h] of lines) {
      for (let out = 22; out >= -6; out -= 3.5) {
        c.beginPath();
        c.roundRect(x - out, y - out, w + 2 * out, h + 2 * out, 24);
        c.fill();
      }
    }
    c.globalCompositeOperation = "source-over";
  }

  function draw() {
    colours();
    const box = host.getBoundingClientRect();
    const words = document.createRange();
    lines = quiet().flatMap((node) => {
      words.selectNodeContents(node);
      return [...words.getClientRects()].map((line) => [line.left - box.left, line.top - box.top, line.width, line.height]);
    });
    for (const canvas of host.querySelectorAll("canvas")) canvas.remove();
    for (const cell of cells) cell.rings = null;
    const [, c] = sheet("fr-sheet", 0, 0, W, H);
    c.strokeStyle = c.fillStyle = ink.line;
    for (const l of links) {
      c.globalAlpha = ink.seen * 0.5;
      for (const [wide, dash] of [[1.2, []], [4, [15, 7]]]) {
        c.lineWidth = wide;
        c.setLineDash(dash);
        c.beginPath();
        c.moveTo(l.x0, l.y0);
        c.bezierCurveTo(l.x1, l.y1, l.x2, l.y2, l.x3, l.y3);
        c.stroke();
      }
      c.setLineDash([]);
    }
    for (const cell of cells) {
      c.save();
      c.translate(cell.x, cell.y);
      c.globalAlpha = ink.seen * cell.near;
      for (const [x0, y0, x1, y1, , wide] of cell.pieces) {
        c.lineWidth = wide;
        c.beginPath();
        c.moveTo(x0, y0);
        c.lineTo(x1, y1);
        c.stroke();
      }
      const { roots, body } = cell;
      c.beginPath();
      roots.forEach(([way, far], k) => {
        const [after, reach] = roots[(k + 1) % roots.length];
        const to = after + (k === roots.length - 1 ? TAU : 0);
        if (!k) c.moveTo(Math.cos(way) * far, Math.sin(way) * far);
        c.quadraticCurveTo(Math.cos((way + to) / 2) * body * 0.8, Math.sin((way + to) / 2) * body * 0.8, Math.cos(to) * reach, Math.sin(to) * reach);
      });
      c.fill();
      c.globalAlpha = cell.near;
      c.fillStyle = ink.core;
      c.beginPath();
      c.arc(0, 0, body * 0.4, 0, TAU);
      c.fill();
      c.fillStyle = ink.line;
      c.restore();
    }
    clear(c);
  }

  /** The cell's arms in gold, those nearest to the body in the first ring; painted the first time it fires. */
  function rings(cell) {
    const some = Array.from({ length: RINGS }, () => []);
    for (const piece of cell.pieces) some[Math.min(RINGS - 1, Math.floor((piece[4] / cell.long) * RINGS))].push(piece);
    cell.rings = some.filter((r) => r.length).map((ring) => {
      const [xs, ys] = [ring.flatMap((p) => [p[0], p[2]]), ring.flatMap((p) => [p[1], p[3]])];
      const [left, top] = [Math.min(...xs) - 6, Math.min(...ys) - 6];
      const [canvas, c] = sheet("fr-gold", cell.x + left, cell.y + top, Math.max(...xs) + 6 - left, Math.max(...ys) + 6 - top);
      c.strokeStyle = ink.fire;
      c.save();
      c.translate(cell.x, cell.y);
      for (const [wide, much] of [[6.6, 0.16], [2.6, 1]]) {
        c.globalAlpha = much * Math.max(0.75, cell.near);
        c.lineWidth = wide;
        c.beginPath();
        for (const [x0, y0, x1, y1] of ring) {
          c.moveTo(x0, y0);
          c.lineTo(x1, y1);
        }
        c.stroke();
      }
      c.restore();
      clear(c);
      return canvas;
    });
  }

  function set(again) {
    const box = host.getBoundingClientRect();
    if (!box.width || !box.height) return;
    if (again !== true && Math.abs(box.width - W) < 1 && Math.abs(box.height - H) < 90) return; // a phone's bar coming and going
    [W, H] = [box.width, box.height];
    dots = Math.min(1.6, devicePixelRatio || 1);
    host.replaceChildren();
    cells = places(W, H).map(([x, y, reach, near = 1], k) => ({ x, y, near, reach, k, at: -9, ...grown(k * 97 + 11, reach) }));
    links = [];
    cells.forEach((a, i) => {
      // An axon to the nearest cell after it, and back from the last to the first.
      const others = cells.filter((_, j) => j > i).sort((p, q) => Math.hypot(p.x - a.x, p.y - a.y) - Math.hypot(q.x - a.x, q.y - a.y));
      const b = others[0];
      if (!b) return;
      const [dx, dy] = [b.x - a.x, b.y - a.y];
      const bow = 0.22 * (i % 2 ? 1 : -1);
      links.push({ a, b, x0: a.x, y0: a.y, x1: a.x + dx * 0.3 - dy * bow, y1: a.y + dy * 0.3 + dx * bow, x2: a.x + dx * 0.7 + dy * bow, y2: a.y + dy * 0.7 - dx * bow, x3: b.x, y3: b.y, long: Math.hypot(dx, dy) * 1.1 });
    });
    draw();
    drift();
  }

  /** Dust in the light, going up slowly. */
  function drift() {
    motes = [];
    if (still()) return;
    const r = rng(5);
    for (let i = 0; i < Math.min(18, Math.round(W / 45)); i++) {
      const [x, y, big] = [r() * W, H * (0.1 + r() * 0.9), 0.3 + r() * 0.5];
      const [dx, dy] = [(r() - 0.5) * 90, -40 - r() * 100];
      const at = (k) => `translate(${x + dx * k}px, ${y + dy * k}px) scale(${big})`;
      const mote = made("i", "fr-dot").animate([{ transform: at(0), opacity: 0 }, { transform: at(0.5), opacity: 0.55 }, { transform: at(1), opacity: 0 }], { duration: 9000 + r() * 7000, delay: -r() * 9000, iterations: Infinity });
      if (!seen) mote.pause();
      motes.push(mote);
    }
  }

  /** A point of light along `way`, points with how far along they are; smaller ones after it make its tail. */
  function light(way, speed, { big = 1, tail = 0, much = 1, late = 0, done } = {}) {
    const all = way.at(-1)[2] || 1;
    for (let i = 0; i <= tail; i++) {
      const dot = made("i", "fr-dot");
      const size = big * (1 - i * 0.16);
      const frames = way.map(([x, y, far]) => ({ transform: `translate(${x}px, ${y}px) scale(${size})`, opacity: much * (1 - i * 0.18), offset: (far / all) * 0.86 }));
      const [x, y] = way.at(-1);
      frames.push({ transform: `translate(${x}px, ${y}px) scale(${size * 2})`, opacity: 0, offset: 1 });
      dot.animate(frames, { duration: ((all / speed) * 1000) / 0.86, delay: late * 1000 + i * 30, fill: "backwards" }).onfinish = () => {
        dot.remove();
        if (!i) done?.();
      };
    }
  }

  function fire(cell, on = 0) {
    const now = performance.now() / 1000;
    if (still() || now - cell.at < 0.5) return;
    cell.at = now;
    fired(cell.k, on, cell.x / W);
    if (!cell.rings) rings(cell);
    const each = cell.long / RINGS / SPEED;
    const long = each + TRAIL + GLOW;
    cell.rings.forEach((ring, k) => {
      for (const going of ring.getAnimations()) going.cancel();
      ring.animate([{ opacity: 0 }, { opacity: 1, offset: each / long }, { opacity: 0.6, offset: (each + TRAIL) / long }, { opacity: 0 }], { duration: long * 1000, delay: k * each * 1000 });
    });
    const far = Math.max(0, 1 - Math.max(0, cell.y / H - fade(W)) / (1.001 - fade(W)));
    const halo = made("i", "fr-halo");
    const at = `translate(${cell.x}px, ${cell.y}px)`;
    halo.animate([{ transform: `${at} scale(${cell.reach / 170})`, opacity: 0.75 * far }, { transform: `${at} scale(${cell.reach / 75})`, opacity: 0 }], { duration: 900, easing: "ease-out" }).onfinish = () => halo.remove();
    // One tip in eight has a point of light running to it.
    cell.tips.forEach((tip, i) => {
      if (i % 8 === cell.k % 8) light(tip.map(([x, y, l]) => [x + cell.x, y + cell.y, l]), SPEED, { big: 0.8, much: far });
    });
    if (!on) return;
    for (const l of links) {
      if (l.a !== cell && l.b !== cell) continue;
      const way = Array.from({ length: 19 }, (_, i) => {
        const t = l.b === cell ? 1 - i / 18 : i / 18;
        const u = 1 - t;
        return [u ** 3 * l.x0 + 3 * u * u * t * l.x1 + 3 * u * t * t * l.x2 + t ** 3 * l.x3, u ** 3 * l.y0 + 3 * u * u * t * l.y1 + 3 * u * t * t * l.y2 + t ** 3 * l.y3, (i / 18) * l.long];
      });
      light(way, ALONG, { big: 1.5, tail: 4, late: 0.12, done: () => fire(l.a === cell ? l.b : l.a, on - 1) });
    }
  }

  function beat() {
    beating = 0;
    if (!seen || document.hidden || still()) return;
    if (calm()) {
      for (const mote of motes) mote.pause();
      return;
    }
    if (cells.length) fire(cells[Math.floor(Math.random() * cells.length)], 1);
    beating = setTimeout(beat, 1500 + Math.random() * 1700);
  }
  const go = () => {
    const on = seen && !document.hidden && !still();
    for (const mote of motes) on ? mote.play() : mote.pause();
    if (on && !beating) beating = setTimeout(beat, 300);
  };
  const awake = () => {
    const slept = calm();
    touched = performance.now();
    if (slept) go();
  };
  const again = () => W && draw();

  new ResizeObserver(set).observe(host);
  new IntersectionObserver(([box]) => {
    if (seen === box.isIntersecting) return;
    seen = box.isIntersecting;
    go();
  }).observe(host);
  document.fonts?.ready.then(() => W && draw()); // the words have their own width now
  document.addEventListener("visibilitychange", go);
  document.addEventListener("cps:look", again);
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => setTimeout(again, 60));
  new MutationObserver(again).observe(root, { attributeFilter: ["data-theme"] });

  return {
    awake,
    /** Where the page was touched, as the screen counts: the nearest cell fires, and the signal goes three cells on. */
    touch(x, y, on = 3, within = 1e9) {
      awake();
      const box = host.getBoundingClientRect();
      const near = cells.map((c) => [Math.hypot(c.x + box.left - x, c.y + box.top - y), c]).sort((p, q) => p[0] - q[0])[0];
      if (near && near[0] < within) fire(near[1], on);
    },
    all() {
      awake();
      cells.forEach((c, i) => setTimeout(() => fire(c, 1), i * 130));
    },
  };
}
