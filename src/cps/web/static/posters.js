// The posters for a story (DECISIONS.md D420), each one fact of the student's as a picture of 1080 by 1920, drawn on
// the device: a session's clock in the place it was spent in; the days in a row as a flame made of stars, one a day; how
// long the memory holds as a star on an astronomer's plate; the day as a till's receipt; the week as seven moons, lit as
// each day was; the league as its body rising; the hardest thing recalled, measured on squared paper; a month's gold card
// in front of its twelve (D425). They take the place
// of the cards of D221 and D224, which the server drew as SVG: a picture of one of those has no letters of ours and no
// light. The words are the server's, in the reader's language (`service.posters_view`); nothing drawn here is sent.
import { scenery } from "./places.js";
import { crossing, dot, dust, line, random, star } from "./storysky.js";

export const [W, H] = [1080, 1920];
const SANS = '"Plus Jakarta Sans", "Helvetica Neue", Arial, sans-serif';
const PLAIN = '"Repetita Modern", Georgia, "Times New Roman", serif';
const TITLE = '"Repetita Modern Display", "Repetita Modern", Georgia, serif';
const HAND = '"Caveat", cursive';
const TILL = 'ui-monospace, "SF Mono", Menlo, "Roboto Mono", Consolas, "DejaVu Sans Mono", monospace';
const SEEN = [0.12, 0.37, 0.7, 1]; // how far through its session a place is, by the moments seen (places.js)
// The light of each place, as the running page has it (style.css, D416).
const HUES = { sea: "#86e4dc", rain: "#a9cdf5", fire: "#ffb45e", forest: "#c3e88d", stars: "#c5bcff", cafe: "#f7d295", library: "#93e8b6" };
export const TILLS = { ember: ["#ff7a45", "#e2421b"], sky: ["#5aa2ff", "#1f5fd6"], leaf: ["#3fbf8c", "#0b7a5c"], night: ["#33407e", "#0e1433"] };

const font = (size, { face = SANS, weight = 500, style = "" } = {}) => `${style} ${weight} ${size}px ${face}`.trim();

// One line, made smaller until it fits `most`; how wide it came out.
function write(c, words, x, y, size, { colour = "#fff", alpha = 1, align = "center", most = 0, least = 22, tight = 0, ...how } = {}) {
  c.save();
  c.fillStyle = colour;
  c.globalAlpha *= alpha;
  c.textAlign = align;
  const set = () => {
    c.font = font(size, how);
    if ("letterSpacing" in c) c.letterSpacing = `${(tight * size).toFixed(2)}px`;
  };
  set();
  while (most && size > least && c.measureText(words).width > most) {
    size -= 1;
    set();
  }
  c.fillText(words, x, y);
  const wide = c.measureText(words).width;
  c.restore();
  return wide;
}

// Words on as many lines as they need, each as full as it can be; where the last one stands.
function lines(c, words, x, y, size, { width, leading = 1.24, ...how }) {
  c.save();
  c.font = font(size, how);
  const out = [""];
  for (const word of words.split(" ")) {
    const longer = `${out.at(-1)} ${word}`.trim();
    if (!out.at(-1) || c.measureText(longer).width <= width) out[out.length - 1] = longer;
    else out.push(word);
  }
  c.restore();
  out.forEach((text, i) => write(c, text, x, y + i * size * leading, size, { ...how, most: width }));
  return y + (out.length - 1) * size * leading;
}

function fade(c, x0, y0, x1, y1, stops) {
  const g = c.createLinearGradient(x0, y0, x1, y1);
  for (const [at, colour] of stops) g.addColorStop(at, colour);
  return g;
}
function glow(c, x, y, r, stops) {
  const g = c.createRadialGradient(x, y, 0, x, y, r);
  for (const [at, colour] of stops) g.addColorStop(at, colour);
  c.fillStyle = g;
  c.fillRect(x - r, y - r, 2 * r, 2 * r);
}
const fill = (c, paint) => {
  c.fillStyle = paint;
  c.fillRect(0, 0, W, H);
};

// The app's mark: a ring with a gap, and its point, then its name, or the address a picture is signed with.
function mark(c, x, y, size, colour, { alpha = 0.8, face = SANS, name = "Repetita" } = {}) {
  c.save();
  c.font = font(size, { weight: 700, face });
  const wide = c.measureText(name).width + size * 1.1;
  const [left, r] = [x - wide / 2, size * 0.36];
  c.globalAlpha = alpha;
  c.strokeStyle = c.fillStyle = colour;
  c.lineWidth = size * 0.13;
  c.lineCap = "round";
  c.beginPath();
  c.arc(left + r, y - size * 0.35, r, -Math.PI * 0.32, Math.PI * 1.34);
  c.stroke();
  dot(c, left + r, y - size * 0.35, size * 0.1, { fill: colour });
  c.restore();
  write(c, name, left + size * 1.1, y, size, { weight: 700, colour, alpha, align: "left", face });
}

// -- a session's clock in its place -------------------------------------------------------------------------------

function place(c, card) {
  const { a: dots } = c.getTransform(); // the scene is set up for the canvas as it is
  scenery(card.scene, W * dots, H * dots)(c, SEEN[card.seen]);
  fill(c, fade(c, 0, 0, 0, H, [[0, "rgb(6 8 20 / 0.5)"], [0.2, "rgb(6 8 20 / 0.1)"], [0.52, "rgb(6 8 20 / 0.12)"], [0.72, "rgb(6 8 20 / 0.56)"], [1, "rgb(6 8 20 / 0.8)"]]));
  const [x, y, r] = [W / 2, 770, 330];
  glow(c, x, y, r * 1.5, [[0, "rgb(6 8 20 / 0.44)"], [0.62, "rgb(6 8 20 / 0.34)"], [1, "rgb(6 8 20 / 0)"]]);
  const hue = HUES[card.scene];
  const turn = (share) => -Math.PI / 2 + 2 * Math.PI * share;
  c.lineCap = "round";
  c.lineWidth = 9;
  c.strokeStyle = "rgb(255 255 255 / 0.26)";
  c.beginPath();
  c.arc(x, y, r, 0, 7);
  c.stroke();
  c.save();
  c.shadowColor = hue;
  c.shadowBlur = 34;
  c.strokeStyle = hue;
  c.lineWidth = 13;
  c.beginPath();
  c.arc(x, y, r, turn(0), turn(Math.max(0.004, Math.min(1, card.share))));
  c.stroke();
  c.restore();
  for (const [i, third] of [1, 2, 3].entries()) {
    const at = turn(third / 3);
    dot(c, x + r * Math.cos(at), y + r * Math.sin(at), 21, { fill: i < card.seen ? "#fff" : "rgb(12 16 34)", ring: i < card.seen ? hue : "rgb(255 255 255 / 0.5)", thick: 6 });
  }
  write(c, card.big, x, y + 84, card.big.length > 4 ? 208 : 300, { weight: 300, tight: -0.04, most: 560 });
  if (card.unit) write(c, card.unit, x, y + 168, 46, { weight: 600, alpha: 0.86 });
  write(c, card.where, x, 1252, 74, { face: HAND, weight: 600, colour: hue, most: 900 });
  const end = lines(c, card.title, x, 1372, card.title.length > 22 ? 78 : 100, { width: 900, weight: 750, tight: -0.022, leading: 1.08 });
  write(c, [card.day, ...card.facts].join("  ·  "), x, Math.max(1454, end + 82), 38, { weight: 550, alpha: 0.86, most: 920 });
  mark(c, x, 1588, 36, "#fff", { name: card.by });
}

// -- the days in a row, a flame of stars --------------------------------------------------------------------------

const FLAME = "M104 0C112 48 166 84 176 148C184 208 146 258 98 258C50 258 18 218 24 166C28 132 48 114 60 86C64 110 74 122 88 126C76 82 84 34 104 0Z";
const HEART = "M100 118C106 146 134 160 134 198C134 226 118 244 98 244C76 244 62 226 64 202C66 184 76 176 82 160C86 172 90 178 98 180C94 158 94 136 100 118Z";

// The stars of a figure, each put where it is farthest from those before it, so that any number fills it evenly.
const probe = document.createElement("canvas").getContext("2d"); // asked in the figure's own units, whatever the picture's
function within(path, many, seed, box) {
  const rnd = random(seed);
  const at = [];
  for (let i = 0; i < many; i++) {
    let best = null;
    for (let tries = 0; tries < 26 + i; tries++) {
      const p = { x: box[0] + rnd() * box[2], y: box[1] + rnd() * box[3] };
      if (!probe.isPointInPath(path, p.x, p.y)) continue;
      p.far = at.reduce((least, q) => Math.min(least, Math.hypot(p.x - q.x, p.y - q.y)), 1e9);
      if (!best || p.far > best.far) best = p;
    }
    if (best) at.push(best);
  }
  return at;
}

// Each star joined to the nearest already joined: one figure, and no line across another.
function joined(at) {
  const [inside, rest, out] = [[at[0]], at.slice(1), []];
  while (rest.length) {
    let best = null;
    for (const p of rest) for (const q of inside) {
      const far = Math.hypot(p.x - q.x, p.y - q.y);
      if (!best || far < best.far) best = { p, q, far };
    }
    if (!out.some(([a, b]) => crossing(a, b, best.p, best.q))) out.push([best.p, best.q]);
    inside.push(best.p);
    rest.splice(rest.indexOf(best.p), 1);
  }
  return out;
}

function streak(c, card) {
  fill(c, fade(c, 0, 0, 0, H, [[0, "#060818"], [0.42, "#10123a"], [0.7, "#2d1540"], [0.88, "#6b2233"], [1, "#a83a22"]]));
  dust(c, `${card.seed}-sky`, 260, W, H * 0.8, () => true);
  const [s, x0, y0] = [3.5, W / 2 - 100 * 3.5, 246];
  glow(c, W / 2, 830, 700, [[0, "rgb(255 128 48 / 0.5)"], [0.45, "rgb(255 96 40 / 0.2)"], [1, "rgb(255 96 40 / 0)"]]);
  const shape = new DOMMatrix([s, 0, 0, s, x0, y0]);
  const [flame, heart] = [FLAME, HEART].map((d) => {
    const path = new Path2D();
    path.addPath(new Path2D(d), shape);
    return path;
  });
  // The figure behind the stars, as an atlas engraves it.
  c.save();
  c.fillStyle = fade(c, 0, y0, 0, y0 + 258 * s, [[0, "rgb(255 190 110 / 0.05)"], [1, "rgb(255 120 50 / 0.3)"]]);
  c.fill(flame);
  c.fillStyle = "rgb(255 205 130 / 0.16)";
  c.fill(heart);
  c.clip(flame);
  for (let i = 0; i < 46; i++) line(c, x0 - 40, y0 + 330 + i * 15, x0 + 760, y0 + 250 + i * 15, 1.4, "#ffc58a", 0.1 + i * 0.0026);
  c.restore();
  c.strokeStyle = "rgb(255 205 150 / 0.62)";
  c.lineWidth = 2.6;
  c.stroke(flame);
  c.strokeStyle = "rgb(255 225 170 / 0.4)";
  c.stroke(heart);
  const at = within(flame, card.stars, card.seed, [x0, y0, 200 * s, 260 * s]);
  if (at.length) {
    // The newest day is the star nearest the flame's tip.
    const tip = { x: x0 + 104 * s, y: y0 + 46 * s };
    at.sort((a, b) => Math.hypot(b.x - tip.x, b.y - tip.y) - Math.hypot(a.x - tip.x, a.y - tip.y));
    for (const [a, b] of joined(at)) line(c, a.x, a.y, b.x, b.y, 2.2, "#ffe3bd", 0.5);
    const rnd = random(`${card.seed}-size`);
    const grow = Math.max(0.9, Math.min(2, 9 / Math.sqrt(at.length)));
    at.forEach((p, i) => {
      const last = i === at.length - 1;
      const r = last ? 46 : (11 + rnd() * 13) * grow;
      c.save();
      c.globalCompositeOperation = "lighter";
      glow(c, p.x, p.y, r * (last ? 4.4 : 3), [[0, `rgb(255 214 150 / ${last ? 0.85 : 0.5})`], [0.35, "rgb(255 170 90 / 0.18)"], [1, "rgb(255 150 70 / 0)"]]);
      c.restore();
      c.fillStyle = last ? "#fffaf0" : "#fff1d8";
      c.fill(new Path2D(star(p.x, p.y, last ? 60 : 21, last ? 3.6 : r / 15)));
    });
  }
  const said = String(card.count);
  write(c, said, W / 2, 1446, said.length > 3 ? 240 : 316, { weight: 800, tight: -0.045, colour: fade(c, 0, 1210, 0, 1450, [[0, "#fffaf0"], [1, "#ffc98a"]]), most: 900 });
  write(c, card.says, W / 2, 1526, 58, { weight: 700, most: 900 });
  write(c, card.legend, W / 2, 1588, 40, { face: PLAIN, style: "italic", weight: 400, alpha: 0.84, most: 900 });
  mark(c, W / 2, 1670, 34, "#fff", { name: card.by });
}

// -- how long the memory holds, a star on a plate -----------------------------------------------------------------

function ray(c, x, y, angle, long, wide, alpha) {
  c.save();
  c.translate(x, y);
  c.rotate(angle);
  const g = c.createLinearGradient(0, 0, long, 0);
  g.addColorStop(0, `rgb(255 255 255 / ${alpha})`);
  g.addColorStop(0.3, `rgb(206 222 255 / ${alpha * 0.55})`);
  g.addColorStop(1, "rgb(170 198 255 / 0)");
  c.fillStyle = g;
  c.beginPath();
  c.moveTo(0, -wide);
  c.quadraticCurveTo(long * 0.16, -wide * 0.3, long, 0);
  c.quadraticCurveTo(long * 0.16, wide * 0.3, 0, wide);
  c.fill();
  c.restore();
}

// A ring drawn by hand, whose two ends do not quite meet.
function ringed(c, x, y, rx, ry, colour, thick, seed) {
  const from = random(seed)() * 0.6;
  c.save();
  c.strokeStyle = colour;
  c.lineWidth = thick;
  c.lineCap = c.lineJoin = "round";
  c.beginPath();
  for (let i = 0; i <= 180; i++) {
    const a = -2.1 + (i / 180) * 6.62;
    const out = 1 + 0.035 * Math.sin(a * 2 + from) + 0.012 * Math.sin(a * 5 + from * 3) + i * 0.00032;
    c.lineTo(x + rx * out * Math.cos(a), y + ry * out * Math.sin(a));
  }
  c.stroke();
  c.restore();
}

const ROMAN = ["V", "IV", "III", "II", "I"];
const PENCIL = "#d2401f";

function rank(c, card) {
  fill(c, fade(c, 0, 0, W, H, [[0, "#f6f1e6"], [1, "#e9e1d0"]]));
  const [x0, y0, wide, high] = [90, 236, 900, 1000];
  c.save();
  c.shadowColor = "rgb(60 44 20 / 0.34)";
  c.shadowBlur = 50;
  c.shadowOffsetY = 20;
  c.fillStyle = "#090a10";
  c.beginPath();
  c.roundRect(x0, y0, wide, high, 12);
  c.fill();
  c.restore();
  c.save();
  c.beginPath();
  c.roundRect(x0, y0, wide, high, 12);
  c.clip();
  const [x, y] = [W / 2 - 24, y0 + high * 0.47];
  const big = 0.62 + card.step * 0.052;
  glow(c, x, y, 900, [[0, "rgb(70 88 150 / 0.5)"], [0.4, "rgb(34 42 84 / 0.4)"], [1, "rgb(9 10 16 / 0)"]]);
  c.translate(x0, y0);
  dust(c, card.seed, 420, wide, high, (a, b) => Math.hypot(a + x0 - x, b + y0 - y) > 120 * big);
  c.translate(-x0, -y0);
  c.globalCompositeOperation = "lighter";
  glow(c, x, y, 430 * big, [[0, "rgb(255 255 255 / 0.95)"], [0.12, "rgb(226 236 255 / 0.62)"], [0.34, "rgb(150 180 255 / 0.2)"], [1, "rgb(120 150 255 / 0)"]]);
  for (let i = 0; i < 4; i++) ray(c, x, y, (i * Math.PI) / 2 + 0.06, 560 * big, 17 * big, 0.95);
  for (let i = 0; i < 4; i++) ray(c, x, y, (i * Math.PI) / 2 + 0.06 + Math.PI / 4, 250 * big, 9 * big, 0.5);
  for (const [r, alpha] of [[92, 0.2], [132, 0.12], [176, 0.07]]) {
    c.strokeStyle = `rgb(200 216 255 / ${alpha})`;
    c.lineWidth = 6;
    c.beginPath();
    c.arc(x, y, r * big, 0, 7);
    c.stroke();
  }
  dot(c, x, y, 40 * big, { fill: "#fff" });
  c.globalCompositeOperation = "source-over";
  // The plate's own marks, and the edge its emulsion has worn.
  for (const [a, b] of [[60, 60], [wide - 60, 60], [60, high - 60], [wide - 60, high - 60]]) {
    line(c, x0 + a - 18, y0 + b, x0 + a + 18, y0 + b, 2, "#cfd9ff", 0.5);
    line(c, x0 + a, y0 + b - 18, x0 + a, y0 + b + 18, 2, "#cfd9ff", 0.5);
  }
  c.restore();
  write(c, card.day, x0 + 104, y0 + high - 50, 40, { face: HAND, weight: 600, colour: "#cfd9ff", alpha: 0.72, align: "left", most: 420 });
  // What an astronomer writes on the glass: this one, and what it is.
  ringed(c, x, y, 212 * Math.max(0.8, big), 204 * Math.max(0.8, big), PENCIL, 7, card.seed);
  const r = 212 * Math.max(0.8, big);
  c.save();
  c.strokeStyle = PENCIL;
  c.lineWidth = 6;
  c.lineCap = "round";
  c.beginPath();
  c.moveTo(x + r * 0.76, y + r * 0.78);
  c.quadraticCurveTo(x + r * 1.0, y + r * 1.24, x + r * 1.02, y + r * 1.44);
  c.stroke();
  c.restore();
  write(c, card.holds, Math.min(x + r * 1.02, x0 + wide - 250), Math.min(y + r * 1.44 + 74, y0 + high - 76), 92, { face: HAND, weight: 700, colour: "#ff8a66", most: 440 });
  const end = lines(c, card.title, W / 2, 1368, 112, { width: 900, face: TITLE, weight: 400, colour: "#1b1a17", tight: -0.01, leading: 1.02 });
  const under = lines(c, card.says, W / 2, end + 68, 42, { width: 820, face: PLAIN, style: "italic", weight: 400, colour: "#47423a", leading: 1.22 });
  // The five magnitudes, the faintest first, and the one reached.
  const row = Math.max(1560, under + 96);
  ROMAN.forEach((roman, i) => {
    const at = W / 2 + (i - 2) * 124;
    c.fillStyle = i <= card.tier ? "#1b1a17" : "rgb(27 26 23 / 0.28)";
    c.fill(new Path2D(star(at, row, i > 2 ? 60 : 21, 0.9 + i * 0.5)));
    write(c, roman, at, row + 62, 30, { face: PLAIN, weight: 400, colour: "#47423a" });
    if (i === card.tier) ringed(c, at, row + 14, 54, 70, PENCIL, 5, `${card.seed}-${i}`);
  });
  write(c, `${card.by} · ${card.note}`, W / 2, row + 146, 28, { face: PLAIN, weight: 400, colour: "#6b6457", most: 900 });
}

// -- the day, a till's receipt ------------------------------------------------------------------------------------

function receipt(c, card, { till = "ember", photo = null } = {}) {
  if (photo) {
    const scale = Math.max(W / photo.width, H / photo.height);
    c.drawImage(photo, (W - photo.width * scale) / 2, (H - photo.height * scale) / 2, photo.width * scale, photo.height * scale);
    fill(c, "rgb(0 0 0 / 0.16)");
  } else {
    const [light, deep] = TILLS[till] || TILLS.ember;
    fill(c, deep);
    glow(c, W * 0.3, H * 0.18, 1500, [[0, light], [1, `${deep}00`]]);
  }
  const [wide, pad, size] = [724, 54, 33];
  const mono = { face: TILL, colour: "#22211f" };
  const rows = card.rows.length;
  const high = 862 + rows * 56 + (card.hard ? 62 : 0);
  c.save();
  c.translate(W / 2, 236 + high / 2 + Math.max(0, (1310 - high) / 2));
  c.rotate(-0.032);
  c.translate(-wide / 2, -high / 2);
  // Torn off at both ends.
  const paper = new Path2D();
  const teeth = 32;
  paper.moveTo(0, 0);
  for (let i = 0; i < teeth; i++) paper.lineTo(((i + 0.5) * wide) / teeth, i % 2 ? 9 : 13), paper.lineTo(((i + 1) * wide) / teeth, 0);
  for (let i = teeth; i > 0; i--) paper.lineTo(((i - 0.5) * wide) / teeth, high - 13), paper.lineTo(((i - 1) * wide) / teeth, high);
  paper.closePath();
  c.save();
  c.shadowColor = "rgb(0 0 0 / 0.42)";
  c.shadowBlur = 70;
  c.shadowOffsetX = 14;
  c.shadowOffsetY = 40;
  c.fillStyle = "#fbfaf5";
  c.fill(paper);
  c.restore();
  c.save();
  c.clip(paper);
  // Two folds, and the roll it still remembers.
  for (const at of [284, high - 362]) {
    c.fillStyle = fade(c, 0, at - 90, 0, at + 70, [[0, "rgb(90 80 60 / 0)"], [0.56, "rgb(90 80 60 / 0.11)"], [0.565, "rgb(255 255 255 / 0.9)"], [1, "rgb(255 255 255 / 0)"]]);
    c.fillRect(0, at - 90, wide, 160);
  }
  c.fillStyle = fade(c, 0, 0, wide, 0, [[0, "rgb(90 80 60 / 0.12)"], [0.1, "rgb(90 80 60 / 0)"], [0.9, "rgb(90 80 60 / 0)"], [1, "rgb(90 80 60 / 0.14)"]]);
  c.fillRect(0, 0, wide, high);
  c.restore();
  const dashes = (y) => line(c, pad, y, wide - pad, y, 2.6, "#22211f", 0.72, [11, 9]);
  const pair = (left, right, y, big = size, weight = 500) => {
    const much = write(c, right, wide - pad, y, big, { ...mono, weight, align: "right" });
    write(c, left, pad, y, big, { ...mono, weight, align: "left", most: wide - 2 * pad - much - 26 });
  };
  let y = 112;
  mark(c, wide / 2, y, 60, "#22211f", { alpha: 1, face: TILL });
  write(c, card.title, wide / 2, (y += 62), 34, { ...mono, weight: 600, most: wide - 2 * pad });
  write(c, card.day, wide / 2, (y += 44), 28, { ...mono, alpha: 0.76, most: wide - 2 * pad });
  dashes((y += 42));
  y += 14;
  for (const [left, right] of card.rows) pair(left, right, (y += 56));
  dashes((y += 42));
  pair(card.total[0], card.total[1], (y += 84), 54, 800);
  write(c, card.of, wide - pad, (y += 44), 27, { ...mono, alpha: 0.76, align: "right", most: wide - 2 * pad });
  if (card.hard) pair(card.hard[0], card.hard[1], (y += 62));
  dashes((y += 42));
  // The code under it is the day's own: a bar an answer, wide when it was recalled.
  const bars = card.marks.length ? card.marks : [1];
  const unit = Math.min(9, (wide - 2 * pad) / bars.reduce((sum, m) => sum + (m ? 3.4 : 1.9), 0));
  const long = bars.reduce((sum, m) => sum + (m ? 3.4 : 1.9) * unit, 0) - unit;
  let at = (wide - long) / 2;
  c.fillStyle = "#22211f";
  for (const m of bars) {
    c.fillRect(at, y + 44, (m ? 2.4 : 0.9) * unit, 128);
    at += (m ? 3.4 : 1.9) * unit;
  }
  write(c, card.legend, wide / 2, y + 212, 25, { ...mono, alpha: 0.76, most: wide - 2 * pad });
  write(c, card.thanks, wide / 2, y + 276, 36, { ...mono, weight: 700, most: wide - 2 * pad });
  write(c, card.by, wide / 2, y + 320, 27, { ...mono, alpha: 0.76, most: wide - 2 * pad });
  c.restore();
}

// -- the week, seven moons ----------------------------------------------------------------------------------------

const SEAS = [[-0.3, -0.34, 0.27], [0.14, -0.42, 0.2], [0.36, -0.1, 0.22], [-0.12, 0.02, 0.17], [-0.44, 0.14, 0.15], [0.12, 0.38, 0.12], [0.48, 0.32, 0.09]];

// A moon lit by `share` of its face, from the right, as it grows.
function moon(c, x, y, r, share) {
  dot(c, x, y, r, { fill: "#1a2350", ring: "rgb(190 206 255 / 0.3)", thick: 2.4 });
  if (share <= 0) return;
  c.save();
  const lit = new Path2D();
  const bulge = r * (2 * share - 1);
  lit.arc(x, y, r, -Math.PI / 2, Math.PI / 2);
  lit.ellipse(x, y, Math.abs(bulge), r, 0, Math.PI / 2, -Math.PI / 2, bulge < 0);
  c.shadowColor = "rgb(255 232 180 / 0.55)";
  c.shadowBlur = r * 0.5 * share + 8;
  c.fillStyle = "#f7edd3";
  c.fill(lit);
  c.restore();
  c.save();
  c.clip(lit);
  glow(c, x - r * 0.1, y - r * 0.2, r * 1.3, [[0, "#fffaf0"], [0.6, "#f4e7c8"], [1, "#d9c69c"]]);
  c.fillStyle = "rgb(160 138 98 / 0.3)";
  for (const [a, b, s] of SEAS) {
    c.beginPath();
    c.ellipse(x + a * r, y + b * r, s * r, s * r * 0.84, 0.5, 0, 7);
    c.fill();
  }
  c.restore();
}

function week(c, card) {
  fill(c, fade(c, 0, 0, 0, H, [[0, "#070b22"], [0.5, "#121b4a"], [1, "#2a2f74"]]));
  const [x, y, far, r] = [W / 2, 806, 322, 107];
  dust(c, card.seed, 340, W, H, () => true);
  glow(c, x, y, 620, [[0, "rgb(112 138 255 / 0.26)"], [1, "rgb(112 138 255 / 0)"]]);
  c.strokeStyle = "rgb(190 206 255 / 0.2)";
  c.lineWidth = 2;
  c.beginPath();
  c.arc(x, y, far, 0, 7);
  c.stroke();
  card.days.forEach((d, i) => {
    const a = -Math.PI / 2 + (2 * Math.PI * i) / 7;
    const [mx, my] = [x + far * Math.cos(a), y + far * Math.sin(a)];
    moon(c, mx, my, r, d.share);
    write(c, d.name, x + (far + 156) * Math.cos(a), y + (far + 156) * Math.sin(a) + 12, 36, { face: PLAIN, style: "italic", weight: 400, colour: "#dfe8ff", alpha: d.share ? 0.95 : 0.55 });
  });
  write(c, card.big, x, y + 34, 128, { weight: 750, tight: -0.035, most: 380 });
  write(c, card.says, x, y + 92, 34, { weight: 600, alpha: 0.8, most: 380 });
  write(c, card.title, x, 1446, 116, { face: TITLE, weight: 400, most: 920 });
  write(c, card.legend, x, 1514, 42, { face: PLAIN, style: "italic", weight: 400, colour: "#dfe8ff", alpha: 0.9, most: 900 });
  write(c, card.facts.join("  ·  "), x, 1584, 38, { weight: 600, alpha: 0.9, most: 920 });
  mark(c, x, 1664, 34, "#fff", { name: card.by });
}

// -- the league, its body rising ----------------------------------------------------------------------------------

const LIGHTS = { bronze: "#f0b184", silver: "#b9cdf2", gold: "#ffd98a", ice: "#a9ecf5", aurora: "#9df0c4" };
function league(c, card, { body } = {}) {
  const light = LIGHTS[card.league];
  fill(c, fade(c, 0, 0, 0, H, [[0, "#04050e"], [0.55, "#0a1030"], [1, "#1a1e52"]]));
  dust(c, card.seed, 420, W, H, () => true);
  const size = 1780;
  glow(c, W / 2, 1830, 1150, [[0, `${light}aa`], [0.6, `${light}33`], [1, `${light}00`]]);
  if (body) c.drawImage(body, W / 2 - size / 2, 1830 - size / 2, size, size);
  fill(c, fade(c, 0, 1380, 0, H, [[0, "rgb(4 5 14 / 0)"], [1, "rgb(4 5 14 / 0.5)"]]));
  write(c, card.place, W / 2, 660, card.place.length > 3 ? 360 : 460, { weight: 800, tight: -0.05, most: 900, colour: fade(c, 0, 320, 0, 680, [[0, "#ffffff"], [1, light]]) });
  write(c, card.of, W / 2, 752, 50, { weight: 650, alpha: 0.9, most: 900 });
  const end = lines(c, card.title, W / 2, 884, 104, { width: 940, face: TITLE, weight: 400, leading: 1.02 });
  write(c, card.when, W / 2, end + 62, 42, { face: PLAIN, style: "italic", weight: 400, alpha: 0.84, most: 900 });
  mark(c, W / 2, end + 146, 34, "#fff", { name: card.by });
}

// -- the hardest thing recalled, measured -------------------------------------------------------------------------

function hardest(c, card) {
  const ink = "#1f1e1c";
  fill(c, "#fbfdff");
  for (let x = 0; x <= W; x += 36) line(c, x, 0, x, H, x % 180 ? 1 : 2, "#a9cdea", 0.55);
  for (let y = 12; y <= H; y += 36) line(c, 0, y, W, y, (y - 12) % 180 ? 1 : 2, "#a9cdea", 0.55);
  write(c, card.label, 84, 330, 46, { face: PLAIN, weight: 700, colour: ink, align: "left" });
  const wide = write(c, String(card.chance), 118, 888, 640, { face: TITLE, weight: 400, colour: ink, align: "left", tight: -0.03, most: 640 });
  const all = wide + 20 + write(c, "%", 118 + wide + 20, 888, 226, { face: TITLE, weight: 400, colour: ink, align: "left" });
  const end = lines(c, card.says, 84, 1030, 58, { width: 900, face: PLAIN, weight: 400, colour: ink, align: "left", leading: 1.24 });
  // And then, in pencil, what happened.
  ringed(c, 118 + all / 2, 676, all / 2 + 78, 290, PENCIL, 9, card.seed);
  c.save();
  c.strokeStyle = PENCIL;
  c.lineWidth = 15;
  c.lineCap = c.lineJoin = "round";
  c.beginPath();
  c.moveTo(108, end + 164);
  c.quadraticCurveTo(140, end + 200, 160, end + 222);
  c.quadraticCurveTo(206, end + 126, 278, end + 74);
  c.stroke();
  c.restore();
  const then = lines(c, card.then, 316, end + 198, 112, { width: 690, face: HAND, weight: 700, colour: PENCIL, align: "left", leading: 0.92 });
  const foot = lines(c, card.what, 84, Math.max(1480, then + 130), 42, { width: 900, face: PLAIN, style: "italic", weight: 400, colour: "#4a4740", align: "left", leading: 1.24 });
  write(c, `${card.by} · ${card.note}`, 84, foot + 74, 32, { face: PLAIN, weight: 400, colour: "#6b6457", align: "left", most: 900 });
}

// -- the thirteenth card, in front of its twelve ------------------------------------------------------------------

const TRIALS = { cold: "#bfe3ff", faint: "#3a3e96", mix: "#ffd45e", blank: "#e9e2ff", explain: "#ffb59a", sure: "#b2e6cb", clean: "#f59a7e", back: "#6a57cf" };
function gold(c, card) {
  fill(c, fade(c, 0, 0, 0, H, [[0, "#070919"], [0.5, "#15163d"], [1, "#2b1c4c"]]));
  dust(c, card.seed, 380, W, H, () => true);
  glow(c, W / 2, 830, 820, [[0, "rgb(255 196 84 / 0.5)"], [0.5, "rgb(255 168 60 / 0.15)"], [1, "rgb(255 168 60 / 0)"]]);
  const sheet = (wide, high, round) => {
    c.beginPath();
    c.roundRect(-wide / 2, -high / 2, wide, high, round);
  };
  const shade = (colour, blur, down) => Object.assign(c, { shadowColor: colour, shadowBlur: blur, shadowOffsetY: down });
  // The twelve, held like a hand of cards.
  card.cards.forEach((kind, i) => {
    c.save();
    c.translate(W / 2, 1720);
    c.rotate(((i - (card.cards.length - 1) / 2) * 5.1 * Math.PI) / 180);
    c.translate(0, -1160);
    shade("rgb(4 5 20 / 0.5)", 26, 8);
    sheet(330, 462, 30);
    c.fillStyle = TRIALS[kind];
    c.fill();
    shade("transparent", 0, 0);
    c.strokeStyle = "rgb(255 255 255 / 0.5)";
    c.lineWidth = 3;
    c.stroke();
    c.restore();
  });
  c.save();
  c.translate(W / 2, 880);
  c.rotate(-0.045);
  shade("rgb(4 5 20 / 0.72)", 70, 34);
  sheet(640, 896, 52);
  c.fillStyle = "#12142f";
  c.fill();
  shade("transparent", 0, 0);
  c.save();
  c.clip();
  glow(c, 0, -60, 420, [[0, "rgb(96 104 210 / 0.5)"], [1, "rgb(96 104 210 / 0)"]]);
  c.fillStyle = "#1d2150";
  c.beginPath();
  c.ellipse(-120, 560, 620, 320, -0.06, 0, 7);
  c.fill();
  c.restore();
  const foil = c.createLinearGradient(-320, -448, 320, 448);
  for (const [at, colour] of [[0, "#fff0bf"], [0.3, "#e0ae45"], [0.52, "#fff3cf"], [0.72, "#c9922e"], [1, "#ffe7a3"]]) foil.addColorStop(at, colour);
  c.strokeStyle = foil;
  c.lineWidth = 13;
  sheet(592, 848, 36);
  c.stroke();
  c.lineWidth = 3;
  sheet(556, 812, 24);
  c.stroke();
  // Its stars, where they are in the sky (web/monthsky.py), in a square of 120.
  c.scale(5.3, 5.3);
  c.translate(-60, -64);
  c.strokeStyle = "#e0ae45";
  c.lineWidth = 1.1;
  c.lineCap = "round";
  c.stroke(new Path2D(card.figure.threads.join(" ")));
  for (const s of card.figure.stars) {
    const [x, y, r] = [Number(s.x), Number(s.y), Number(s.r)];
    glow(c, x, y, Number(s.glow) * 1.5, [[0, "rgb(255 214 120 / 0.6)"], [1, "rgb(255 214 120 / 0)"]]);
    c.fillStyle = "#fff6dc";
    if (s.ray) c.fill(new Path2D(s.ray));
    else dot(c, x, y, r, { fill: "#ffe9b0" });
  }
  c.restore();
  write(c, card.title, W / 2, 1484, 138, { face: TITLE, weight: 400, colour: "#ffe7a3", most: 940 });
  write(c, card.day, W / 2, 1550, 46, { weight: 650, alpha: 0.92, most: 900 });
  write(c, card.says, W / 2, 1608, 40, { face: PLAIN, style: "italic", weight: 400, alpha: 0.84, most: 900 });
  mark(c, W / 2, 1684, 34, "#fff", { name: card.by });
}

export const POSTERS = { place, streak, rank, receipt, week, league, hardest, gold };

// What a poster is drawn with, asked for before it is: its letters, and a league's body, a file of the app's own.
export async function ready(card) {
  const faces = { place: [[SANS, 300], [SANS, 700], [HAND, 600]], streak: [[SANS, 700], [PLAIN, 400, "italic"]], rank: [[TITLE, 400], [PLAIN, 400], [PLAIN, 400, "italic"], [HAND, 700]], receipt: [], week: [[SANS, 700], [TITLE, 400], [PLAIN, 400, "italic"]], league: [[SANS, 800], [TITLE, 400], [PLAIN, 400, "italic"]], hardest: [[TITLE, 400], [PLAIN, 400], [PLAIN, 700], [PLAIN, 400, "italic"], [HAND, 700]], gold: [[SANS, 700], [TITLE, 400], [PLAIN, 400, "italic"]] };
  await Promise.all(faces[card.kind].map(([face, weight, style]) => document.fonts.load(font(40, { face, weight, style }), card.says || "a"))).catch(() => {});
  if (card.kind !== "league") return {};
  const body = new Image();
  body.src = card.body;
  await body.decode().catch(() => {});
  return { body: body.naturalWidth ? body : null };
}

// A poster on a canvas, `wide` dots across: small for the page, whole for the picture that is shared.
export function draw(canvas, card, how = {}, wide = W) {
  const scale = wide / W;
  [canvas.width, canvas.height] = [wide, Math.round(H * scale)];
  const c = canvas.getContext("2d");
  c.setTransform(scale, 0, 0, scale, 0, 0);
  POSTERS[card.kind](c, card, how);
}
