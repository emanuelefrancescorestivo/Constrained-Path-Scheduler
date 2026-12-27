// The front page's living neurons (DECISIONS.md D366), drawn with a pen as the app's own are (D330, benchmarks/look_art.py):
// cells whose arms wander, thin out and fork, and axons from one to the next. A signal starts from the body, runs out along
// the arms in gold and goes down the axon to the next cell. They fire by themselves now and then, and where they are touched.
//
// What stands still is drawn once, on a sheet of its own; a frame paints only the signals. Thirty frames a second, only in
// view, and calm once nobody has moved for a while.
const TAU = Math.PI * 2;
const SPEED = 330; // pixels a second along an arm
const TRAIL = 120; // the length of the bright part
const GLOW = 1.5; // seconds an arm stays warm after it
const AWAKE = 25_000;

const rng = (seed) => () => {
  seed = (seed * 16807) % 2147483647;
  return (seed - 1) / 2147483646;
};

/** A cell's arms as short straight pieces, each knowing how far it is from the body along the arm. */
function grown(seed, reach) {
  const r = rng(seed);
  const pieces = [];
  const tips = [];
  const body = reach * 0.13;
  const arm = (x, y, way, long, wide, forks, far) => {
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
    }
    if (!forks) {
      tips.push([bx, by, far]);
      return;
    }
    const spread = 0.32 + r() * 0.34;
    arm(bx, by, way - spread, long * (0.6 + r() * 0.2), wide * 0.6, forks - 1, far);
    arm(bx, by, way + spread, long * (0.5 + r() * 0.24), wide * 0.6, forks - 1, far);
  };
  const arms = 6 + Math.floor(r() * 2);
  const roots = [];
  for (let k = 0; k < arms; k++) {
    const way = (TAU * (k + (r() - 0.5) * 0.45)) / arms;
    roots.push([way, body * (1.7 + r() * 0.7)]);
    arm(Math.cos(way) * body, Math.sin(way) * body, way, reach * (0.33 + r() * 0.1), reach * 0.024, 3, 0);
  }
  return { pieces, tips, roots, body, long: Math.max(...tips.map((t) => t[2])) };
}

export function net(canvas, places, { still = () => false, fired = () => {} } = {}) {
  const pen = canvas.getContext("2d");
  const root = document.documentElement;
  let [W, H, dots] = [0, 0, 1];
  let cells = [];
  let links = [];
  let runs = []; // signals on their way along an axon
  let sheet = null;
  let ink = {};
  let seen = false;
  let next = 0;
  let touched = performance.now();
  let motes = [];

  const colours = () => {
    const style = getComputedStyle(canvas);
    ink = { line: style.getPropertyValue("--net-ink").trim(), fire: style.getPropertyValue("--net-fire").trim(), core: style.getPropertyValue("--net-core").trim(), seen: Number(style.getPropertyValue("--net-seen")) || 0.5 };
  };

  function draw() {
    colours();
    sheet = document.createElement("canvas");
    sheet.width = canvas.width;
    sheet.height = canvas.height;
    const c = sheet.getContext("2d");
    c.scale(dots, dots);
    c.lineCap = "round";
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
  }

  function set() {
    const box = canvas.getBoundingClientRect();
    if (!box.width || !box.height) return;
    if (Math.abs(box.width - W) < 1 && Math.abs(box.height - H) < 90 && sheet) return; // a phone's bar coming and going
    [W, H] = [box.width, box.height];
    dots = Math.min(1.6, devicePixelRatio || 1);
    canvas.width = Math.round(W * dots);
    canvas.height = Math.round(H * dots);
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
    const r = rng(5);
    motes = Array.from({ length: Math.round(W / 45) }, () => ({ x: r() * W, y: r() * H, s: 0.8 + r() * 1.6, vx: (r() - 0.5) * 9, vy: -3 - r() * 9, o: r() * TAU }));
    draw();
    paint(performance.now());
  }

  function fire(cell, on = 0) {
    const now = performance.now() / 1000;
    if (now - cell.at < 0.5) return;
    cell.at = now;
    fired(cell.k, on, cell.x / W);
    if (!on) return;
    for (const l of links) {
      if (l.a === cell || l.b === cell) runs.push({ l, back: l.b === cell, at: now + 0.12, on: on - 1 });
    }
  }

  function halo(x, y, r, much) {
    const g = pen.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, ink.fire);
    g.addColorStop(1, "transparent");
    pen.globalAlpha = much;
    pen.fillStyle = g;
    pen.fillRect(x - r, y - r, 2 * r, 2 * r);
  }

  function paint(ms) {
    const now = ms / 1000;
    pen.setTransform(1, 0, 0, 1, 0, 0);
    pen.clearRect(0, 0, canvas.width, canvas.height);
    if (sheet) pen.drawImage(sheet, 0, 0);
    pen.setTransform(dots, 0, 0, dots, 0, 0);
    pen.lineCap = "round";
    pen.fillStyle = ink.fire;
    for (const m of motes) {
      const y = (((m.y + m.vy * now) % H) + H) % H;
      const x = (((m.x + m.vx * now) % W) + W) % W;
      pen.globalAlpha = 0.18 + 0.22 * Math.sin(now * 1.3 + m.o);
      if (pen.globalAlpha <= 0) continue;
      pen.beginPath();
      pen.arc(x, y, m.s, 0, TAU);
      pen.fill();
    }
    for (const cell of cells) {
      const age = now - cell.at;
      const front = age * SPEED;
      if (age < 0 || age > cell.long / SPEED + GLOW) continue;
      halo(cell.x, cell.y, cell.reach * (0.35 + age * 0.5), Math.max(0, 0.75 - age * 0.9));
      pen.save();
      pen.translate(cell.x, cell.y);
      pen.strokeStyle = ink.fire;
      // Pieces of about the same brightness in one stroke: a few strokes a cell, not hundreds.
      const bands = [[], [], [], [], [], []];
      for (const piece of cell.pieces) {
        const behind = front - piece[4];
        if (behind < 0) continue;
        const bright = behind < TRAIL ? 1 : Math.max(0, 0.6 * (1 - (behind - TRAIL) / (SPEED * GLOW)));
        if (bright > 0.04) bands[Math.min(5, Math.floor(bright * 5.99))].push(piece);
      }
      bands.forEach((some, i) => {
        if (!some.length) return;
        for (const [more, much] of i > 4 ? [[5, 0.16], [1.1, 1]] : [[0.6, (i + 1) / 6]]) {
          pen.globalAlpha = much * Math.max(0.75, cell.near);
          pen.lineWidth = 1.6 + more;
          pen.beginPath();
          for (const p of some) {
            pen.moveTo(p[0], p[1]);
            pen.lineTo(p[2], p[3]);
          }
          pen.stroke();
        }
      });
      for (const [x, y, far] of cell.tips) {
        const late = (front - far) / SPEED;
        if (late > 0 && late < 0.7) halo(x, y, 9 + late * 16, 0.9 * (1 - late / 0.7));
      }
      pen.restore();
    }
    runs = runs.filter((run) => {
      const k = ((now - run.at) * 620) / run.l.long;
      if (k < 0) return true;
      const { l } = run;
      for (let i = 0; i < 9; i++) {
        const at = k - i * 0.018;
        if (at < 0 || at > 1) continue;
        const t = run.back ? 1 - at : at;
        const u = 1 - t;
        const x = u ** 3 * l.x0 + 3 * u * u * t * l.x1 + 3 * u * t * t * l.x2 + t ** 3 * l.x3;
        const y = u ** 3 * l.y0 + 3 * u * u * t * l.y1 + 3 * u * t * t * l.y2 + t ** 3 * l.y3;
        halo(x, y, 15 - i, 0.9 - i * 0.1);
      }
      if (k < 1) return true;
      fire(run.back ? l.a : l.b, run.on);
      return false;
    });
    pen.globalAlpha = 1;
  }

  function step(ms) {
    if (!seen || document.hidden) return;
    setTimeout(() => requestAnimationFrame(step), 22); // a frame asked for is a frame shown again: no more than thirty
    const calm = performance.now() - touched > AWAKE;
    if (!calm && ms > next && cells.length) {
      next = ms + 1500 + Math.random() * 1700;
      fire(cells[Math.floor(Math.random() * cells.length)], 1);
    }
    if (calm && !runs.length && cells.every((c) => ms / 1000 - c.at > 4)) return;
    paint(ms);
  }
  const go = () => {
    if (seen && !document.hidden && !still()) requestAnimationFrame(step);
  };

  new ResizeObserver(set).observe(canvas);
  new IntersectionObserver(([box]) => {
    if (seen === box.isIntersecting) return;
    seen = box.isIntersecting;
    if (seen) go();
  }).observe(canvas);
  document.addEventListener("visibilitychange", go);
  document.addEventListener("cps:look", () => {
    draw();
    paint(performance.now());
  });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => setTimeout(() => (draw(), paint(performance.now())), 60));
  new MutationObserver(() => (draw(), paint(performance.now()))).observe(root, { attributeFilter: ["data-theme"] });

  return {
    awake: () => (touched = performance.now()),
    /** Where the page was touched, as the screen counts: the nearest cell fires, and the signal goes three cells on. */
    touch(x, y, on = 3, within = 1e9) {
      touched = performance.now();
      if (still()) return;
      const box = canvas.getBoundingClientRect();
      const near = cells.map((c) => [Math.hypot(c.x + box.left - x, c.y + box.top - y), c]).sort((p, q) => p[0] - q[0])[0];
      if (near && near[0] < within) fire(near[1], on);
    },
    all() {
      touched = performance.now();
      if (!still()) cells.forEach((c, i) => setTimeout(() => fire(c, 1), i * 130));
    },
  };
}
