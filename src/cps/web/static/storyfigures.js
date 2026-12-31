// The figure an old atlas drew behind a constellation (DECISIONS.md D398): here one for what a course is about, chosen by
// the server from its name (`story.figure_of`) or by the student. Each is a path in a square of 200, its middle at
// nought, to be stroked and never filled. Those that are a curve or a net are worked out; the others are drawn by hand.
const f = (n) => +n.toFixed(1);
const through = (points) => points.map(([x, y], i) => `${i ? "L" : "M"}${f(x)} ${f(y)}`).join("");
const steps = (n, make) => Array.from({ length: n + 1 }, (_, i) => make(i / n));
const ring = (x, y, r, s = r) => `M${f(x - r)} ${f(y)}a${f(r)} ${f(s)} 0 1 0 ${f(2 * r)} 0a${f(r)} ${f(s)} 0 1 0 ${f(-2 * r)} 0Z`;

// A ribbon along a line, `half(t)` wide on each side of it: a snake's back and belly.
function ribbon(at, half, n = 120) {
  const sides = [[], []];
  for (let i = 0; i <= n; i++) {
    const [a, b] = [at(Math.max(0, i / n - 0.004)), at(Math.min(1, i / n + 0.004))];
    const long = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    const [x, y] = at(i / n);
    const w = half(i / n) / long;
    sides[0].push([x - (b[1] - a[1]) * w, y + (b[0] - a[0]) * w]);
    sides[1].push([x + (b[1] - a[1]) * w, y - (b[0] - a[0]) * w]);
  }
  return sides;
}
function snake(at, thick) {
  // Thin at the tail; the head is wider than the neck and ends in a nose.
  const head = (t) => (t < 0.88 ? 1 : (1 + 0.75 * Math.sin((Math.PI * (t - 0.88)) / 0.12)) * (1 - 0.8 * ((t - 0.88) / 0.12) ** 3));
  const [left, right] = ribbon(at, (t) => thick * Math.min(1, 0.12 + 3.2 * t) * head(t));
  let d = through([...left, ...[...right].reverse()]) + "Z";
  for (let i = 6; i < left.length - 13; i += 4) d += through([left[i], right[i + 2]]);
  const [x, y] = at(1);
  const [px, py] = at(0.97);
  const [ux, uy] = [(x - px) / Math.hypot(x - px, y - py), (y - py) / Math.hypot(x - px, y - py)];
  const tip = (far, off) => [x + ux * far - uy * off, y + uy * far + ux * off];
  for (const off of [0.45, -0.45]) d += ring(...tip(-thick * 0.9, thick * off), thick * 0.14);
  return `${d}${through([tip(0, 0), tip(9, 0), tip(15, 3.4)])}${through([tip(9, 0), tip(15, -3.4)])}`;
}

function cube() {
  const p = (a, b, c) => [(a - b) * 46 * 0.866, (a + b) * 46 * 0.5 - c * 46];
  let d = "";
  for (let i = 0; i <= 2; i++) {
    for (let j = 0; j <= 2; j++) {
      for (const pair of [[p(i, j, 0), p(i, j, 2)], [p(i, 0, j), p(i, 2, j)], [p(0, i, j), p(2, i, j)]]) d += through(pair);
    }
  }
  return d;
}
function saddle() {
  const p = (r, turn) => {
    const [x, y] = [r * Math.cos(turn), r * Math.sin(turn)];
    return [(x * 0.88 - y * 0.47) * 86, (x * 0.47 + y * 0.88) * 40 - (x * x - y * y) * 46 + 4];
  };
  let d = "";
  for (let r = 1; r <= 5; r++) d += through(steps(72, (t) => p(r / 5, 2 * Math.PI * t))) + "Z";
  for (let i = 0; i < 24; i++) d += through(steps(8, (t) => p(t, (i * Math.PI) / 12)));
  return d;
}
function helix() {
  const at = (t, turn) => [34 * Math.sin(t * Math.PI * 3.6 + turn), 88 - 176 * t];
  let d = through(steps(80, (t) => at(t, 0))) + through(steps(80, (t) => at(t, Math.PI)));
  for (let i = 1; i < 30; i++) {
    const [a, b] = [at(i / 30, 0), at(i / 30, Math.PI)];
    if (Math.abs(a[0] - b[0]) > 9) d += through([a, b]);
  }
  return d;
}
function globe() {
  let d = ring(0, -12, 62);
  for (const wide of [0.36, 0.74]) d += ring(0, -12, 62 * wide, 62);
  d += "M0 -74V50";
  for (const up of [-0.62, -0.3, 0, 0.3, 0.62]) {
    const half = 62 * Math.sqrt(1 - up * up);
    d += `M${f(-half)} ${f(-12 + 62 * up)}Q0 ${f(-12 + 62 * up + 13)} ${f(half)} ${f(-12 + 62 * up)}`;
  }
  return `${d}M0 -88V-74M44 -76A78 78 0 0 1 32 60M0 50V76M-34 88Q0 72 34 88ZM10 66Q0 70 -10 66`;
}
function quill() {
  const spine = (t) => [-62 + 118 * t + 14 * Math.sin(t * Math.PI), 88 - 172 * t - 18 * Math.sin(t * Math.PI * 0.9)];
  let d = through(steps(40, spine));
  const edges = [[], []];
  for (let i = 0; i <= 26; i++) {
    const t = 0.26 + (0.74 * i) / 26;
    const [x, y] = spine(t);
    const wide = 30 * Math.sin(Math.PI * Math.min(1, ((t - 0.26) / 0.74) ** 0.72)) + 1;
    const [a, b] = [[x - wide * 0.92, y - wide * 0.52], [x + wide * 0.42, y + wide * 0.98]];
    edges[0].push(a);
    edges[1].push(b);
    d += through([a, [x, y], b]);
  }
  return `${d}${through(edges[0])}${through(edges[1])}M-62 88L-70 98L-56 92`;
}
function neuron() {
  let d = "";
  const grow = (x, y, angle, long, deep, seed) => {
    const [ex, ey] = [x + long * Math.cos(angle), y + long * Math.sin(angle)];
    const bend = angle + (seed % 2 ? 0.5 : -0.5);
    d += `M${f(x)} ${f(y)}Q${f(x + long * 0.55 * Math.cos(bend))} ${f(y + long * 0.55 * Math.sin(bend))} ${f(ex)} ${f(ey)}`;
    if (!deep) d += ring(ex, ey, 2.2);
    else for (const [k, turn] of [[1, 0.5], [2, -0.46]]) grow(ex, ey, angle + turn, long * (0.62 + 0.06 * k), deep - 1, seed + k);
  };
  for (let i = 0; i < 5; i++) grow(-26 + 15 * Math.cos(1.9 + i * 0.95), -26 + 15 * Math.sin(1.9 + i * 0.95), 1.9 + i * 0.95, 30, 2, i);
  d += ring(-26, -26, 15) + ring(-24, -28, 5);
  // The long arm, in its sheath, to the next one.
  const arm = (t) => [-14 + 82 * t, -16 + 78 * t + 12 * Math.sin(t * Math.PI * 1.4)];
  d += through(steps(30, arm));
  for (let i = 0; i < 4; i++) {
    const [left, right] = ribbon((t) => arm(0.1 + i * 0.21 + t * 0.16), (t) => 5.4 * Math.sin(Math.PI * t) ** 0.4, 14);
    d += through([...left, ...right.reverse()]) + "Z";
  }
  for (const turn of [0.1, 0.8, 1.5]) grow(68, 60, turn, 17, 1, 1);
  return d;
}
function gear() {
  const teeth = 14;
  const rim = [];
  for (let i = 0; i < teeth; i++) {
    for (const [share, r] of [[0, 62], [0.2, 80], [0.5, 80], [0.7, 62]]) {
      const a = ((i + share) * 2 * Math.PI) / teeth;
      rim.push([r * Math.cos(a), r * Math.sin(a)]);
    }
  }
  let d = through(rim) + "Z" + ring(0, 0, 50) + ring(0, 0, 17) + ring(0, 0, 7);
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI) / 3;
    for (const off of [-0.12, 0.12]) d += `M${f(17 * Math.cos(a + off * 2.6))} ${f(17 * Math.sin(a + off * 2.6))}L${f(50 * Math.cos(a + off))} ${f(50 * Math.sin(a + off))}`;
  }
  return d;
}

const serpent = () => snake((t) => [44 * Math.sin(t * Math.PI * 3.1) * (1 - 0.35 * t), 86 - 160 * t], 9);
const staff = () =>
  `M-3.5 92V-84a3.5 3.5 0 0 1 7 0V92Z${ring(0, -93, 5.5)}${snake((t) => [27 * Math.sin(t * Math.PI * 4.4 + 0.3) * (1.05 - 0.3 * t), 80 - 146 * t], 6)}`;

const DRAWN = {
  cube,
  saddle,
  helix,
  globe,
  quill,
  neuron,
  gear,
  serpent,
  staff,
  bell: () =>
    `M-9 -80a9.5 9.5 0 1 1 18 0M-14 -72H14M-14 -72C-46 -66 -46 -22 -50 8C-53 32 -66 46 -78 56Q0 74 78 56C66 46 53 32 50 8C46 -22 46 -66 14 -72M-44 -34Q0 -24 44 -34M-46 -28Q0 -18 46 -28M-51 14Q0 26 51 14M-70 48Q0 65 70 48M-11 66a11 11 0 1 0 22 0`,
  scales: () =>
    `${ring(0, -88, 6)}M-3 -82V72M3 -82V72M-26 72H26L34 86H-34ZM-40 92H40M-76 -56Q-38 -70 0 -62Q38 -70 76 -56M0 -72Q-40 -78 -76 -56M0 -72Q40 -78 76 -56M-76 -56L-100 14M-76 -56L-52 14M-76 -56V14M76 -56L100 14M76 -56L52 14M76 -56V14M-104 14H-48Q-52 38 -76 38Q-100 38 -104 14ZM104 14H48Q52 38 76 38Q100 38 104 14Z`,
  pendulum: () =>
    `M-70 -88H70M-70 -82H70M-60 -82V88M60 -82V88M-78 88H78M0 -82L52 34M0 -82V46M0 -82L-52 34M-62 26Q0 74 62 26${ring(56, 44, 15)}${ring(0, 60, 15)}${ring(-56, 44, 15)}${ring(0, -82, 4)}`,
  flask: () =>
    `M-19 -88H19M-14 -88V-34L-62 62Q-68 80 -48 82H48Q68 80 62 62L14 -34V-88M-14 -78H14M-14 -68H14M-39 18Q-20 9 0 18T39 18M-46 32H-34M-51 42H-34M-56 52H-34${ring(6, 38, 5)}${ring(22, 54, 7.5)}${ring(-10, 60, 4)}${ring(8, 2, 3.4)}${ring(-3, -14, 2.4)}`,
  column: () =>
    `M-54 -90H54V-80H-54ZM-48 -80Q-46 -66 -34 -64H34Q46 -66 48 -80M-34 -64V-58H34V-64M-32 -58L-37 66M32 -58L37 66M-22 -58V66M-11 -58V66M0 -58V66M11 -58V66M22 -58V66M-37 66H37M-42 66Q-48 72 -42 78H42Q48 72 42 66M-54 78H54V90H-54Z`,
  compasses: () =>
    `M-5 -92H5V-80H-5Z${ring(0, -70, 11)}${ring(0, -70, 3.5)}M-8 -62L-50 66L-54 90L-40 70L2 -58M8 -62L50 66L54 90L40 70L-2 -58M-33 14Q0 32 33 14M-35 20Q0 38 35 20M-86 58Q0 116 86 58`,
  key: () =>
    `${ring(0, -58, 30)}${ring(0, -58, 19)}M-7 -30H7M-9 -25H9M-5 -25V84M5 -25V84M-5 84Q0 92 5 84M5 42H28V50H20V58H28V66H5M-5 -4H5M-5 2H5${ring(0, -92, 4)}`,
  lyre: () =>
    `M-22 72C-70 56 -64 14 -46 -14C-30 -40 -38 -66 -58 -80M22 72C70 56 64 14 46 -14C30 -40 38 -66 58 -80M-14 62C-52 50 -50 16 -34 -10C-18 -38 -24 -70 -52 -90M14 62C52 50 50 16 34 -10C18 -38 24 -70 52 -90M-44 -62H44M-44 -55H44M-22 72H22M-26 80H26M-18 44H18M-15 -55V44M-7.5 -55V44M0 -55V44M7.5 -55V44M15 -55V44`,
};

export const FIGURES = Object.keys(DRAWN);
const made = new Map();
export function figure(key) {
  const name = key in DRAWN ? key : "key";
  if (!made.has(name)) made.set(name, DRAWN[name]());
  return made.get(name);
}
