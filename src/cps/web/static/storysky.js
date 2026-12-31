// A course as a constellation and a semester as a sky (DECISIONS.md D395, D397): each topic a star, as large as it
// holds long, joined to one taught before it. The shapes are SVG paths, drawn on a canvas by a card (storycards.js)
// and on the page by the moment a course ends (finished.js).
const f = (n) => n.toFixed(2);

function rays(x, y, points, reach) {
  let d = "";
  for (let i = 0; i < points; i++) {
    const angle = (2 * Math.PI * i) / points - Math.PI / 2;
    d += `${i ? "L" : "M"}${f(x + reach(i) * Math.cos(angle))} ${f(y + reach(i) * Math.sin(angle))}`;
  }
  return `${d}Z`;
}

// How bright, by the days it holds: 1 for two months, 2 for three weeks, 3 for one, 4 under it.
export const bright = (holds) => (holds >= 60 ? 1 : holds >= 21 ? 2 : holds >= 7 ? 3 : 4);
export const radius = (holds) => [13.5, 10, 7.4, 5.2][bright(holds) - 1];

// The brightest as an engraver cuts it, four long rays and four short; the others with six, five and four points.
export function star(x, y, holds, size = 1) {
  const [much, r] = [bright(holds), radius(holds) * size];
  if (much === 1) return rays(x, y, 16, (i) => r * (i % 4 === 0 ? 1 : i % 2 === 0 ? 0.56 : 0.27));
  return rays(x, y, [12, 10, 8][much - 2], (i) => r * (i % 2 ? 0.42 : 1));
}

export function random(seed) {
  let h = 2166136261;
  for (const c of String(seed)) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return () => {
    h = (h + 0x6d2b79f5) | 0;
    let t = Math.imul(h ^ (h >>> 15), 1 | h);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export const crossing = (a, b, c, d) => {
  const side = (p, q, r) => (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x);
  return side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0;
};

// -- a semester's sky on a card (D395, D397) ----------------------------------------------------------------------
// Where its stars stand is the server's (`web/starchart.py`), as on the map, in a circle of radius one. A star is a
// topic put to the test, as large as it holds long, red under 70 %; one not tested yet is a ring, one to come a dot.
export const DAY = { ring: "#7e9cc4", thread: "#33425f", star: "#1f2b45", hot: "#a42e0c", soft: "#5f7392", far: "#9db4d2" };
export const NIGHT = { ring: "#8fa6e6", thread: "#c9d8ff", star: "#fff6df", hot: "#ff9a6b", soft: "#b9c8f2", far: "#7d90cf", text: "#dfe8ff" };
const LIGHT = { [NIGHT.star]: "255 224 160", [NIGHT.hot]: "255 138 90" };
const FEWEST = 6; // rings, as the server's

export function line(c, x0, y0, x1, y1, thick, colour, alpha = 1, dash = []) {
  c.save();
  c.globalAlpha *= alpha;
  c.strokeStyle = colour;
  c.lineWidth = thick;
  c.setLineDash(dash);
  c.beginPath();
  c.moveTo(x0, y0);
  c.lineTo(x1, y1);
  c.stroke();
  c.restore();
}
export function dot(c, x, y, r, { fill = "", ring = "", thick = 2.4, dash = [] }) {
  c.beginPath();
  c.arc(x, y, r, 0, 7);
  if (fill) {
    c.fillStyle = fill;
    c.fill();
  }
  if (ring) {
    c.strokeStyle = ring;
    c.lineWidth = thick;
    c.setLineDash(dash);
    c.stroke();
    c.setLineDash([]);
  }
}

// The faint stars of a night, where `free` lets them be.
export function dust(c, seed, many, wide, high, free) {
  const rnd = random(seed);
  for (let i = 0; i < many; i++) {
    const [x, y, r, alpha] = [rnd() * wide, rnd() * high, rnd() ** 3 * 2.1 + 0.5, 0.12 + rnd() * 0.5];
    if (free(x, y)) dot(c, x, y, r, { fill: `rgb(223 232 255 / ${f(alpha)})` });
  }
}

function light(c, x, y, r, colour, alpha) {
  const g = c.createRadialGradient(x, y, 0, x, y, r);
  for (const [at, much] of [[0, 0.75], [0.35, 0.22], [1, 0]]) g.addColorStop(at, `rgb(${LIGHT[colour]} / ${f(much * alpha)})`);
  c.fillStyle = g;
  c.beginPath();
  c.arc(x, y, r, 0, 7);
  c.fill();
}

// A star with its light, `[held, holds]` as it is; and one there is nothing of yet, a ring, or a dot while it is to come.
export function one(c, x, y, [held, holds], u, look) {
  const colour = held < 70 ? look.hot : look.star;
  if (LIGHT[colour]) light(c, x, y, radius(holds) * 2.6 * u, colour, [0.95, 0.7, 0.5, 0.36][bright(holds) - 1]);
  c.fillStyle = colour;
  c.fill(new Path2D(star(x, y, holds, u)));
  if (held < 70) dot(c, x, y, (radius(holds) + 4) * u, { ring: colour, thick: 0.9 * u, dash: [1.6 * u, 2.4 * u] });
}
export function faint(c, x, y, ahead, u, look) {
  if (ahead) dot(c, x, y, 1.4 * u, { fill: look.far });
  else dot(c, x, y, 3 * u, { ring: look.soft, thick: 0.9 * u });
}

// A semester round (x, y): its weeks, its courses' sides, their threads and their stars, as they were at a moment
// (the last, unless said). `u` is how large the stars are drawn, `rim` leaves the scale of ticks out. Gives back where
// each lit star came to stand, for its name.
export function semester(c, { chart, sky }, { x, y, r: R, u = 1, look = NIGHT, moment = -1, rim = true }) {
  const lit = [];
  const last = Math.max(FEWEST, chart.weeks) - 1;
  c.save();
  c.translate(x, y);
  for (let week = 0; week <= last; week++) {
    c.globalAlpha = week % 4 ? 0.3 : 0.55;
    dot(c, 0, 0, R * (0.235 + (0.725 * week) / last), { ring: look.ring, thick: (week % 4 ? 0.42 : 0.75) * u });
  }
  c.globalAlpha = 1;
  dot(c, 0, 0, R * 1.035, { ring: look.ring, thick: 1.1 * u });
  dot(c, 0, 0, R * 0.075, { ring: look.ring, thick: 0.75 * u });
  for (let i = 0; rim && i < 120; i++) {
    const [cos, sin] = [Math.cos((i / 60) * Math.PI), Math.sin((i / 60) * Math.PI)];
    const [a, b] = [R * 1.035, R * (i % 5 ? 1.047 : 1.06)];
    line(c, a * cos, a * sin, b * cos, b * sin, 0.65 * u, look.ring);
  }
  chart.sides.forEach(({ from, stars, threads }, i) => {
    if (chart.sides.length > 1) {
      const [cos, sin] = [Math.cos(from - 0.08), Math.sin(from - 0.08)];
      line(c, 0.12 * R * cos, 0.12 * R * sin, 1.035 * R * cos, 1.035 * R * sin, 0.65 * u, look.ring, 0.6, [u, 3.1 * u]);
    }
    const topics = sky[i].topics;
    const on = (n) => topics[n].then.at(moment);
    for (const [a, b] of threads) {
      const both = on(a) && on(b);
      const ends = [...stars[a], ...stars[b]].map((n) => n * R);
      line(c, ...ends, (both ? 1.2 : 0.7) * u, look.thread, both ? 0.85 : 0.34, both ? [] : [2.6 * u, 3 * u]);
    }
  });
  chart.sides.forEach(({ stars }, i) => {
    sky[i].topics.forEach((topic, n) => {
      const [sx, sy] = [stars[n][0] * R, stars[n][1] * R];
      const at = topic.then.at(moment);
      if (!at) return faint(c, sx, sy, topic.ahead || moment !== -1, u, look);
      one(c, sx, sy, at, u, look);
      lit.push({ x: sx + x, y: sy + y, holds: at[1], name: topic.name });
    });
  });
  c.restore();
  return lit;
}

// The words round a circle, in the middle of an arc of it: read from inside, and at the foot from outside, as the
// course's names round the map. The letters are measured where they are set, so that they keep their distance.
export function round(c, words, { x, y, r, from, to }) {
  const low = Math.sin((from + to) / 2) > 0.25;
  const all = [...words];
  const wide = all.map((_, i) => c.measureText(all.slice(0, i + 1).join("")).width);
  const whole = wide.at(-1);
  c.save();
  c.textAlign = "center";
  all.forEach((letter, i) => {
    const before = i ? wide[i - 1] : 0;
    const along = ((before + wide[i]) / 2 - whole / 2) / r;
    const angle = (from + to) / 2 + (low ? -along : along);
    c.save();
    c.translate(x + r * Math.cos(angle), y + r * Math.sin(angle));
    c.rotate(angle + (low ? -Math.PI / 2 : Math.PI / 2));
    c.fillText(letter, 0, 0);
    c.restore();
  });
  c.restore();
}

// The names of the stars that hold longest, `most` of them, each beside, under or over its star where it covers no
// other name and no star, inside the circle: [{name, x, y, align}].
export function names(c, stars, { x, y, r: R, u, size, most }) {
  const taken = stars.map((s) => [s.x - 9 * u, s.y - 9 * u, s.x + 9 * u, s.y + 9 * u, s]);
  const out = [];
  const inside = (px, py) => Math.hypot(px - x, py - y) < R;
  for (const s of stars.filter((s) => s.name).sort((a, b) => b.holds - a.holds)) {
    if (out.length >= most) break;
    const wide = c.measureText(s.name).width;
    const places = [
      [s.x + 11 * u, s.y + size * 0.3, "left"],
      [s.x - 11 * u, s.y + size * 0.3, "right"],
      [s.x, s.y + 11 * u + size * 0.7, "center"],
      [s.x, s.y - 11 * u, "center"],
    ];
    for (const [px, py, align] of places) {
      const left = align === "left" ? px : align === "right" ? px - wide : px - wide / 2;
      const b = [left, py - size * 0.75, left + wide, py + size * 0.25];
      const middle = Math.hypot(Math.max(b[0], Math.min(x, b[2])) - x, Math.max(b[1], Math.min(y, b[3])) - y) < R * 0.09;
      if (middle || ![[b[0], b[1]], [b[2], b[1]], [b[0], b[3]], [b[2], b[3]]].every(([px2, py2]) => inside(px2, py2))) continue;
      if (taken.some((q) => q[4] !== s && b[0] < q[2] && b[2] > q[0] && b[1] < q[3] && b[3] > q[1])) continue;
      taken.push(b);
      out.push({ name: s.name, x: px, y: py, align });
      break;
    }
  }
  return out;
}
