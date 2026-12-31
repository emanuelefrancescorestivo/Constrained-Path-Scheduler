// A course as a constellation and a semester as a sky (DECISIONS.md D395): each topic a star, as large as it holds
// long, joined to the one taught before it. The shapes are SVG paths, drawn on a canvas by a card (storycards.js) and
// on the page by the moment a course ends (finished.js).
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
function apart(p, a, b) {
  const [dx, dy] = [b.x - a.x, b.y - a.y];
  const t = Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / (dx * dx + dy * dy || 1e-9)));
  return Math.hypot(p.x - a.x - t * dx, p.y - a.y - t * dy);
}

// Where a semester's stars stand, in a circle of radius one: a course is a side of it, a week a ring, the first in the
// middle. Within its side each course is loosened until its threads are short and do not cross.
export function semester(courses) {
  const weeks = Math.max(6, ...courses.flatMap((c) => c.topics.map((t) => t.week + 1)));
  const rnd = random(courses.map((c) => c.name).join());
  const all = courses.reduce((sum, c) => sum + 7 + c.topics.length, 0);
  const gap = courses.length > 1 ? 0.16 : 0;
  let at = -Math.PI / 2 - (Math.PI * (7 + (courses[0]?.topics.length || 0))) / all;
  const sides = courses.map((course) => {
    const wide = (2 * Math.PI * (7 + course.topics.length)) / all;
    const [from, to] = [at + gap / 2, at + wide - gap / 2];
    at += wide;
    return { from, to, ...placed(course.topics, from, to, weeks, rnd) };
  });
  return { weeks, sides };
}

function placed(topics, from, to, weeks, rnd) {
  const taught = [...topics].sort((a, b) => a.week - b.week);
  const same = new Map();
  for (const t of taught) same.set(t.week, (same.get(t.week) || 0) + 1);
  // A plan begun after the lectures has them all in its first week: then their order is their ring.
  const crowded = Math.max(0, ...same.values()) > 3;
  const seen = new Map();
  const stars = taught.map((t, i) => {
    const turn = seen.get(t.week) || 0;
    seen.set(t.week, turn + 1);
    const far = crowded ? (i / Math.max(1, taught.length - 1)) * (weeks - 1) : t.week + turn * 0.5;
    const r = Math.min(0.97, 0.235 + (0.725 * far) / (weeks - 1));
    return { r, a: 0, x: 0, y: 0, held: t.held, holds: t.holds };
  });
  let threads = stars.slice(1).map((s, i) => [stars[i], s]);
  const put = (s, a) => {
    const edge = 0.055 / s.r;
    s.a = Math.max(from + edge, Math.min(to - edge, a));
    [s.x, s.y] = [s.r * Math.cos(s.a), s.r * Math.sin(s.a)];
  };
  const cost = () => {
    let e = 0;
    let [low, high, sum] = [Infinity, -Infinity, 0];
    stars.forEach((s, i) => {
      [low, high, sum] = [Math.min(low, s.a), Math.max(high, s.a), sum + s.a];
      for (let j = i + 1; j < stars.length; j++) {
        const near = 0.17 - Math.hypot(s.x - stars[j].x, s.y - stars[j].y);
        if (near > 0) e += 36 * near * near;
      }
    });
    threads.forEach(([a, b], i) => {
      e += 1.1 * ((a.x - b.x) ** 2 + (a.y - b.y) ** 2);
      for (let j = i + 1; j < threads.length; j++) if (crossing(a, b, ...threads[j])) e += 0.35;
      for (const s of stars) {
        const near = s === a || s === b ? 0 : 0.06 - apart(s, a, b);
        if (near > 0) e += 120 * near * near;
      }
    });
    return e + 0.6 * (sum / stars.length - (from + to) / 2) ** 2 + 0.5 * (to - from - (high - low)) ** 2;
  };
  for (const s of stars) put(s, from + rnd() * (to - from));
  let now = cost();
  const steps = Math.min(4000, Math.round(60000 / Math.max(1, stars.length)));
  for (let i = 0; stars.length && i < steps; i++) {
    const cool = 1 - i / steps;
    const s = stars[Math.floor(rnd() * stars.length)];
    const was = s.a;
    put(s, was + (rnd() - 0.5) * (to - from) * (0.15 + 0.7 * cool));
    const next = cost();
    if (next < now || rnd() < Math.exp((now - next) / (0.12 * cool * cool + 1e-6))) now = next;
    else put(s, was);
  }
  // Each joined to the nearest of the three taught before it, where that crosses nothing: it branches, as they do.
  threads = [];
  stars.forEach((s, i) => {
    const far = (o) => Math.hypot(o.x - s.x, o.y - s.y) * (o === stars[i - 1] ? 0.8 : 1);
    const before = stars.slice(Math.max(0, i - 3), i).sort((a, b) => far(a) - far(b));
    const to = before.find((o) => !threads.some(([a, b]) => crossing(o, s, a, b))) || before[0];
    if (to) threads.push([to, s]);
  });
  return { stars, threads };
}
