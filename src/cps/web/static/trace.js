// The trace of what was studied (DECISIONS.md D376): what a route is to a run. A neuron grown from the minutes
// themselves: a segment for each minute of focus, as many times longer or more branched as the session was long, a
// point lit for each thing recalled. The same session always grows the same neuron, and no two are alike.
//
// Nothing here knows the page: `grow` makes the shape from a seed and its minutes; `body`, `branches` and `lights`
// draw it on a canvas, so that what has grown can stay on a layer of its own while the rest grows.

const MOST = 520; // segments: past them, a segment stands for more minutes (`each`)

function random(seed) {
  let h = 1779033703;
  for (const c of String(seed)) h = Math.imul(h ^ c.charCodeAt(0), 3432918353) ^ (h >>> 13);
  return () => {
    h = (h + 0x6d2b79f5) | 0;
    let t = Math.imul(h ^ (h >>> 15), 1 | h);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// `arms`: the minutes of each part, a session's, a day's sessions or a week's days, each a side of it from the top
// round; one alone is a neuron of its own shape. `lit`: how many of its ends light.
export function grow(seed, arms, lit = 0) {
  const rnd = random(seed);
  const total = arms.reduce((a, b) => a + b, 0);
  const each = Math.max(1, Math.ceil(total / MOST));
  // The days studied share the whole round: a week of one has that day's shape, not a seventh of one.
  const some = arms.filter((m) => m > 0);
  const alone = some.length < 2;
  let parts = some.map((m) => Math.round(m / each));
  if (alone) {
    // One session: five to seven dendrites, uneven as a neuron's are.
    const n = 5 + Math.floor(rnd() * 3);
    const share = Array.from({ length: n }, () => 0.5 + rnd());
    const sum = share.reduce((a, b) => a + b, 0);
    let left = parts[0];
    parts = share.map((s, i) => {
      const own = i === n - 1 ? left : Math.min(left, Math.round((parts[0] * s) / sum));
      left -= own;
      return own;
    });
  }
  const turn = alone ? rnd() * Math.PI * 2 : -Math.PI / 2;
  const sector = (Math.PI * 2) / parts.length;
  const segments = []; // {a: [x, y], b: [x, y], up: the segment it goes on from, arm}
  const grid = new Map();
  const cell = (x, y) => `${Math.floor(x / 2)},${Math.floor(y / 2)}`;
  const put = (x, y) => {
    const k = cell(x, y);
    grid.set(k, [...(grid.get(k) || []), [x, y]]);
  };
  const room = (x, y) => {
    let best = 9;
    for (let i = -1; i <= 1; i++) {
      for (let j = -1; j <= 1; j++) {
        for (const [u, v] of grid.get(cell(x + 2 * i, y + 2 * j)) || []) best = Math.min(best, (u - x) ** 2 + (v - y) ** 2);
      }
    }
    return best;
  };
  const soma = Math.min(1.7, 0.75 + total / each / 160);
  const home = parts.map((_, i) => turn + sector * (i + (alone ? (rnd() - 0.5) * 0.5 : 0)));
  // A day of two sessions has two sides, not two lines: a part with room round it starts from more than one place.
  const roots = Math.max(1, Math.round(6 / parts.length));
  const tips = parts.map((_, i) =>
    Array.from({ length: roots }, (_, k) => {
      const angle = home[i] + (roots > 1 ? sector * 0.72 * (k / (roots - 1) - 0.5) + (rnd() - 0.5) * 0.2 : 0);
      return { x: soma * Math.cos(angle), y: soma * Math.sin(angle), angle, up: -1, run: 0, since: 0 };
    }),
  );
  const starts = tips.flatMap((own, i) => (parts[i] ? own.slice(0, Math.max(1, Math.min(roots, parts[i]))).map((tip) => tip.angle) : []));
  const steps = parts.flatMap((n, arm) => Array.from({ length: n }, (_, i) => [(i + 0.5) / n, arm])).sort((p, q) => p[0] - q[0]);
  for (const [, arm] of steps) {
    const mine = tips[arm];
    // The tips that have gone the least far go first, mostly: the branches come out even.
    const turns = mine.map((tip) => tip.run * (0.6 + rnd() * 0.8));
    const at = turns.indexOf(Math.min(...turns));
    const tip = mine[at];
    let [chosen, most] = [null, -Infinity];
    for (let k = 0; k < 6; k++) {
      const angle = tip.angle + (rnd() + rnd() + rnd() - 1.5) * 0.62;
      const [x, y] = [tip.x + Math.cos(angle), tip.y + Math.sin(angle)];
      const out = Math.atan2(y, x);
      const aside = Math.abs(Math.atan2(Math.sin(out - home[arm]), Math.cos(out - home[arm])));
      const score = Math.min(room(x, y), 4) + 0.9 * Math.cos(angle - out) - (aside > sector * 0.5 ? 3 * (aside - sector * 0.5) : 0) + rnd() * 0.3;
      if (score > most) [chosen, most] = [{ angle, x, y }, score];
    }
    segments.push({ a: [tip.x, tip.y], b: [chosen.x, chosen.y], up: tip.up, arm });
    put(chosen.x, chosen.y);
    const id = segments.length - 1;
    Object.assign(tip, chosen, { up: id, run: tip.run + 1, since: tip.since + 1 });
    if (tip.since > 2 && rnd() < 0.34 && mine.length < roots + 1 + Math.sqrt(parts[arm]) * 1.1) {
      const side = rnd() < 0.5 ? 1 : -1;
      mine.push({ ...tip, angle: tip.angle + side * (0.6 + rnd() * 0.45), since: 0 });
      tip.angle -= side * 0.25;
      tip.since = 0;
    }
  }
  // How much each segment carries: a branch is as thick as what grows from it.
  const load = segments.map(() => 1);
  for (let i = segments.length - 1; i >= 0; i--) if (segments[i].up >= 0) load[segments[i].up] += load[i];
  // The ends light first; when more was recalled than there are ends, the branches do too.
  const shuffled = (all) => {
    for (let i = all.length - 1; i > 0; i--) {
      const j = Math.floor(rnd() * (i + 1));
      [all[i], all[j]] = [all[j], all[i]];
    }
    return all;
  };
  const which = (is) => shuffled(segments.map((_, i) => i).filter((i) => (load[i] === 1) === is));
  const ends = [...which(true), ...which(false)];
  const reach = Math.max(4, ...segments.map(({ b }) => Math.hypot(...b)));
  // Its own middle, and half its longer side: drawn there, it fills its place however its branches went.
  const sides = [0, 1].map((k) => {
    const all = segments.map(({ b }) => b[k]);
    return [Math.min(-soma, ...all), Math.max(soma, ...all)];
  });
  const centre = sides.map(([least, most]) => (least + most) / 2);
  const half = Math.max(...sides.map(([least, most]) => (most - least) / 2));
  return { segments, load, lit: ends.slice(0, lit), soma, reach, each, starts, centre, half };
}

// One colour towards another, both #rrggbb: `color-mix` is newer than some phones' canvas.
export function mix(from, to, much) {
  const part = (c, i) => parseInt(c.slice(1 + 2 * i, 3 + 2 * i), 16);
  return `#${[0, 1, 2].map((i) => Math.round(part(from, i) * (1 - much) + part(to, i) * much).toString(16).padStart(2, "0")).join("")}`;
}

// How it is drawn: round (x, y), in a square of side twice `size`; `tip` the colour its ends turn to. A short session
// stays smaller than a long one.
const placed = (c, trace, look) => {
  const scale = look.size / Math.max(trace.half + 0.6, 8);
  c.save();
  c.translate(look.x, look.y);
  c.scale(scale, scale);
  c.translate(-trace.centre[0], -trace.centre[1]);
  c.lineCap = c.lineJoin = "round";
  if (look.glow) {
    c.shadowColor = look.colour;
    c.shadowBlur = look.glow;
  }
  return scale;
};
const middle = (s) => [(s.a[0] + s.b[0]) / 2, (s.a[1] + s.b[1]) / 2];
const thick = (load) => Math.min(0.8, 0.1 + 0.066 * load ** 0.52);

// The segments from `from` up to `to`, the last one only as far as it has grown when `to` is not whole.
export function branches(c, trace, look, from, to) {
  placed(c, trace, look);
  for (let i = Math.floor(from); i < Math.min(to, trace.segments.length); i++) {
    const s = trace.segments[i];
    const part = Math.min(1, to - i);
    const start = s.up >= 0 ? middle(trace.segments[s.up]) : [0, 0];
    const end = trace.load[i] === 1 ? s.b : middle(s);
    const between = (p, q) => [p[0] + (q[0] - p[0]) * part, p[1] + (q[1] - p[1]) * part];
    const turn = between(start, s.a);
    const far = Math.min(9, Math.floor((10 * Math.hypot(...s.b)) / trace.reach));
    c.lineWidth = thick(trace.load[i]);
    c.strokeStyle = mix(look.colour, look.tip || look.colour, far * 0.11);
    c.beginPath();
    c.moveTo(...start);
    c.quadraticCurveTo(...turn, ...between(turn, between(s.a, end)));
    c.stroke();
  }
  c.restore();
}

// The cell's body, drawn out a little towards each of its branches.
export function body(c, trace, look) {
  placed(c, trace, look);
  c.fillStyle = look.colour;
  c.beginPath();
  const round = 48;
  for (let k = 0; k <= round; k++) {
    const angle = (k / round) * Math.PI * 2;
    const near = Math.max(...trace.starts.map((h) => Math.cos(angle - h)));
    const r = trace.soma * (0.6 + 0.34 * Math.max(0, near) ** 9);
    c.lineTo(r * Math.cos(angle), r * Math.sin(angle));
  }
  c.fill();
  c.restore();
}

// The points recalled, each lit once its branch has grown to it.
export function lights(c, trace, look, upto) {
  const scale = placed(c, trace, { ...look, glow: 0 });
  const r = Math.min(0.34, 7 / scale);
  for (const i of trace.lit) {
    if (i + 1 > upto) continue;
    const [u, v] = trace.load[i] === 1 ? trace.segments[i].b : middle(trace.segments[i]);
    if (look.halo) {
      const round = c.createRadialGradient(u, v, 0, u, v, r * 4);
      round.addColorStop(0, look.light);
      round.addColorStop(1, `${look.light}00`);
      c.globalAlpha = look.halo;
      c.fillStyle = round;
      c.beginPath();
      c.arc(u, v, r * 4, 0, 7);
      c.fill();
    }
    c.globalAlpha = 1;
    c.fillStyle = look.light;
    c.beginPath();
    c.arc(u, v, r, 0, 7);
    c.fill();
  }
  c.restore();
}
