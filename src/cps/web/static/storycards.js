// The cards of a finished course and of a semester (DECISIONS.md D395), drawn on the device on a page of 1080 by 1920:
// a theorem with its proof, a figure, the cover of a learned journal, a plate of an anatomy book. The words are the
// server's, in the reader's language (`service.story_cards`); the name on them is the device's. What is measured is
// drawn full; what is estimated says so. Nothing drawn here is sent.
//
// `how`: {name, course, hours, line}: whose it is ("" for nobody), whether the course is named and its hours told, and
// the line written by hand on the figure.
import { radius, semester, star } from "./storysky.js";
import { body, branches, grow } from "./trace.js";

const [W, H] = [1080, 1920];
const [INK, PAPER, RED, GREY] = ["#17181c", "#fdfdfb", "#a42e0c", "#5b5d66"];
const [EDGE, WIDE] = [104, 872];
const FACES = {
  text: '"Repetita Modern", Georgia, "Times New Roman", serif',
  display: '"Repetita Modern Display", "Repetita Modern", Georgia, serif',
  caps: '"Repetita Modern Caps", "Repetita Modern", Georgia, serif',
  dunhill: '"Repetita Modern Dunhill", "Repetita Modern Display", Georgia, serif',
  hand: '"Caveat", cursive',
};
const face = (size, { kind = "text", style = "" } = {}) => `${style} ${size}px ${FACES[kind]}`.trim();
const [ITALIC, BOLD] = ["italic", "700"];

// The faces a card is set in, asked for before it is drawn.
export async function ready(card, line = "") {
  const all = [face(40), face(40, { style: ITALIC }), face(40, { style: BOLD }), face(40, { kind: "display" })];
  if (card.kind === "annals") all.push(face(40, { kind: "caps" }), face(40, { kind: "dunhill" }));
  await Promise.all(all.map((font) => document.fonts.load(font))).catch(() => {});
  if (card.kind === "figure") await document.fonts.load(face(40, { kind: "hand", style: "600" }), line || "a").catch(() => {});
}

function shortened(c, words, most) {
  if (c.measureText(words).width <= most) return words;
  let end = words.length;
  while (end > 1 && c.measureText(`${words.slice(0, end).trimEnd()}…`).width > most) end--;
  return `${words.slice(0, end).trimEnd()}…`;
}

// One line, made smaller until it fits `most` and cut only under `least`; how wide it came out.
function write(c, words, x, y, size, { colour = INK, align = "left", most = 0, least = 24, tight = 0, ...how } = {}) {
  c.save();
  c.fillStyle = colour;
  c.textAlign = align;
  const set = () => {
    c.font = face(size, how);
    if ("letterSpacing" in c) c.letterSpacing = `${(tight * size).toFixed(2)}px`;
  };
  set();
  while (most && size > least && c.measureText(words).width > most) {
    size -= 1;
    set();
  }
  const said = most ? shortened(c, words, most) : words;
  c.fillText(said, x, y);
  const wide = c.measureText(said).width;
  c.restore();
  return wide;
}

// Words of more than one style in lines of one width, each filled but the last, as a page of mathematics is set; the
// height of the last line.
function paragraph(c, runs, x, y, size, { width = WIDE, leading = 1.32, colour = INK, filled = true } = {}) {
  c.save();
  c.fillStyle = colour;
  c.font = face(size);
  const space = c.measureText(" ").width;
  const lines = [[]];
  let far = 0;
  for (const { words, ...how } of runs) {
    for (const word of words.split(" ").filter(Boolean)) {
      c.font = face(size, how);
      const wide = c.measureText(word).width;
      if (lines.at(-1).length && far + space + wide > width) {
        lines.push([]);
        far = 0;
      }
      far += (lines.at(-1).length ? space : 0) + wide;
      lines.at(-1).push({ word, wide, how });
    }
  }
  lines.forEach((line, i) => {
    const full = line.reduce((sum, w) => sum + w.wide, 0);
    const even = (width - full) / Math.max(1, line.length - 1);
    const between = filled && i < lines.length - 1 && even < space * 2.6 ? even : space;
    let at = x;
    for (const { word, wide, how } of line) {
      c.font = face(size, how);
      c.fillText(word, at, y + i * size * leading);
      at += wide + between;
    }
  });
  c.restore();
  return y + (lines.length - 1) * size * leading;
}

function line(c, x0, y0, x1, y1, thick, colour, alpha = 1) {
  c.save();
  c.globalAlpha = alpha;
  c.strokeStyle = colour;
  c.lineWidth = thick;
  c.beginPath();
  c.moveTo(x0, y0);
  c.lineTo(x1, y1);
  c.stroke();
  c.restore();
}
function dot(c, x, y, r, { fill = "", ring = "", thick = 2.4 }) {
  c.beginPath();
  c.arc(x, y, r, 0, 7);
  if (fill) {
    c.fillStyle = fill;
    c.fill();
  }
  if (ring) {
    c.strokeStyle = ring;
    c.lineWidth = thick;
    c.stroke();
  }
}
function ground(c, colour, { grid = 0, ink = "", heavy = 0, from = 0 } = {}) {
  c.fillStyle = colour;
  c.fillRect(0, 0, W, H);
  if (!grid) return;
  for (let x = 0; x <= W; x += grid) line(c, x, 0, x, H, heavy && x % heavy === 0 ? 2 : 1, ink, 0.55);
  for (let y = from; y <= H; y += grid) line(c, 0, y, W, y, heavy && (y - from) % heavy === 0 ? 2 : 1, ink, 0.55);
}

// A course's name at the head of its theorem: on one line, or on two when it is long.
function heading(c, words, y) {
  const wide = (text, size) => {
    c.font = face(size, { kind: "display" });
    return c.measureText(text).width;
  };
  let size = 140;
  while (size > 96 && wide(words, size) > WIDE) size -= 4;
  if (wide(words, size) <= WIDE) {
    write(c, words, W / 2, y, size, { kind: "display", align: "center", tight: -0.007 });
    return y;
  }
  const all = words.split(" ");
  let best = null;
  for (let i = 1; i < all.length; i++) {
    const two = [all.slice(0, i).join(" "), all.slice(i).join(" ")];
    const longest = Math.max(...two.map((text) => wide(text, 100)));
    if (!best || longest < best.longest) best = { two, longest };
  }
  const two = best?.two || [words];
  size = Math.max(62, Math.min(100, (100 * WIDE) / (best?.longest || WIDE)));
  const top = y - 44;
  two.forEach((text, i) => write(c, text, W / 2, top + i * size * 1.1, size, { kind: "display", align: "center", most: WIDE }));
  return top + (two.length - 1) * size * 1.1;
}

// The months' names on an axis, each in full where there is room for it, else short, else left out.
function months(c, marks, X, end, size, put) {
  c.font = face(size, { style: ITALIC });
  marks.forEach(([day, long, short], i) => {
    const room = X(marks[i + 1]?.[0] ?? end) - X(day) - 14;
    const said = [long, short].find((name) => c.measureText(name).width <= room);
    put(X(day), said || "");
  });
}

function theorem(c, card, how) {
  const rows = card.rows;
  // Drawn once to know how much is left under a short proof, then again in the middle of its page.
  const set = (down) => {
    ground(c, PAPER);
    let y = heading(c, how.course ? card.title : card.plain, 372 + down);
    if (how.name) write(c, how.name, W / 2, (y += 75), 46, { align: "center", most: WIDE });
    write(c, card.date, W / 2, (y += how.name ? 54 : 66), 36, { align: "center" });
    y = paragraph(c, [{ words: card.number, style: BOLD }, { words: card.claim, style: ITALIC }], EDGE, y + 119, 51);
    y = paragraph(c, [{ words: card.proof, style: ITALIC }, { words: card.by }], EDGE, y + 76, 51);
    const top = y + 99;
    const step = Math.min(62, (1507 - top) / rows.length);
    const size = Math.min(30, step * 0.7);
    const named = size >= 17;
    c.font = face(size, { style: ITALIC });
    const widest = named ? Math.min(420, Math.max(...rows.map((r) => c.measureText(r.name).width))) : 0;
    const [x0, x1] = [named ? Math.max(300, EDGE + widest + 24) : EDGE + 12, EDGE + WIDE];
    const X = (day) => x0 + ((x1 - x0) * Math.min(day, card.span)) / card.span;
    const bottom = top + rows.length * step - step / 3;
    c.font = face(25, { style: ITALIC });
    const clear = card.span - ((c.measureText(card.exam).width + 8) * card.span) / (x1 - x0);
    months(c, card.months, X, clear, 25, (x, said) => {
      line(c, x, top - 44, x, bottom, 1, INK, 0.28);
      if (said) write(c, said, x + 7, top - 34, 25, { style: ITALIC, colour: GREY });
    });
    rows.forEach((row, i) => {
      const at = top + i * step;
      if (named) write(c, row.name, x0 - 24, at + size * 0.27, size, { style: ITALIC, align: "right", most: widest, least: size });
      line(c, X(row.from), at, x1, at, 1.2, INK, 0.5);
      const r = Math.min(10, step * 0.3);
      for (const [day, recalled] of row.log) dot(c, X(day), at, recalled ? r : r - 1, recalled ? { fill: INK } : { fill: PAPER, ring: INK });
    });
    line(c, x1, top - 44, x1, bottom, 4, RED);
    write(c, card.exam, x1, top - 54, 25, { style: ITALIC, align: "right", colour: RED });
    const end = bottom + 60;
    write(c, card.qed, x1 - 72, end, 44, { style: ITALIC, align: "right" });
    c.fillStyle = RED;
    c.fillRect(x1 - 58, end - 32, 46, 46);
    return 1553 - end;
  };
  const left = set(0);
  if (left > 40) set(Math.min(150, left * 0.4));
  line(c, EDGE, 1613, EDGE + 330, 1613, 2, INK);
  paragraph(c, [{ words: how.hours ? `${card.legend} ${card.time} ${card.made}` : `${card.legend} ${card.made}` }], EDGE, 1657, 27, { leading: 1.4, colour: "#2b2c31", filled: false });
}

function figure(c, card, how) {
  const [ink, pen] = ["#1f1e1c", "#27406e"];
  ground(c, "#fbfdff", { grid: 36, ink: "#a9cdea", heavy: 180, from: 12 });
  write(c, card.label, 72, 262, 44, { style: BOLD, colour: ink });
  if (how.course) write(c, card.title, 1008, 262, 40, { style: ITALIC, align: "right", most: 660, colour: ink });
  const wide = write(c, String(card.value), 44, 826, 720, { kind: "display", tight: -0.03, most: 690, least: 300, colour: ink });
  const beside = Math.max(776, 44 + wide + 40);
  write(c, card.of, beside, 822, 84, { style: ITALIC, most: 1010 - beside, colour: ink });

  const last = card.curve.length - 1;
  const [x0, x1, foot] = [72, 1008, 1500];
  const X = (day) => x0 + ((x1 - x0) * day) / Math.max(1, last);
  const Y = (held) => foot - held * 5.3;
  const thick = Math.max(1.6, Math.min(14, ((x1 - x0) / Math.max(1, last)) * 0.43));
  const [from, to] = card.gap || [1, 0];
  card.curve.forEach((held, day) => {
    if (!held) return;
    const empty = day >= from && day <= to;
    if (day === last) line(c, X(day), foot, X(day), Y(held), Math.max(9, thick * 1.4), RED);
    else line(c, X(day), foot, X(day), Y(held), thick, empty ? ink : RED, empty ? 0.9 : 0.82);
  });
  line(c, x0 - 20, foot, x1 + 20, foot, 2.4, ink);
  c.font = face(29, { style: ITALIC });
  const end = last - ((c.measureText(card.exam).width + 20) * last) / (x1 - x0);
  months(c, card.months, X, end, 29, (x, said) => {
    line(c, x, foot, x, foot + 16, 2.4, ink);
    if (said) write(c, said, x, 1548, 29, { style: ITALIC, colour: ink });
  });
  write(c, card.exam, x1, 1548, 29, { style: ITALIC, align: "right", colour: RED });

  const note = card.gap ? (how.line ?? card.note).trim() : "";
  if (note) {
    let size = 56;
    const hand = { kind: "hand", style: "600" };
    c.font = face(size, hand);
    while (size > 34 && c.measureText(note).width > 900) c.font = face((size -= 2), hand);
    const long = Math.min(900, c.measureText(note).width);
    const middle = (from + to) / 2;
    const left = Math.max(72, Math.min(1000 - long, X(middle) - long * 0.62));
    // Over the bars it stands on, and under the figure, its far end too, which is the higher.
    const slope = 0.05;
    const under = card.curve.filter((_, day) => X(day) > left - 10 && X(day) < left + long + 10);
    const y = Math.max(852 + size * 0.7 + long * slope, Y(Math.max(...under)) - 78);
    c.save();
    c.translate(left, y);
    c.rotate(-slope);
    write(c, note, 0, 0, size, { ...hand, colour: pen, most: 900 });
    c.restore();
    const [ax, ay] = [Math.max(left + 24, Math.min(left + long - 40, X(middle) - 44)), y + 14];
    const [bx, by] = [X(middle) - 2, Y(card.curve[Math.round(middle)]) - 20];
    // With no room for its arrow, the dark bars say which days it means.
    if (by - ay > 44) {
      c.save();
      c.strokeStyle = pen;
      c.lineWidth = 4;
      c.lineCap = c.lineJoin = "round";
      c.beginPath();
      c.moveTo(ax, ay);
      c.bezierCurveTo(ax + 24, ay + (by - ay) * 0.3, bx, ay + (by - ay) * 0.55, bx, by);
      c.moveTo(bx - 22, by - 14);
      c.lineTo(bx, by);
      c.lineTo(bx + 9, by - 26);
      c.stroke();
      c.restore();
    }
  }
  paragraph(c, [{ words: card.caption, style: ITALIC }], 72, 1632, 40, { width: 936, leading: 1.36, colour: ink, filled: false });
  paragraph(c, [{ words: `${how.name ? `${how.name}, ` : ""}${card.date}. ${card.foot}` }], 72, 1764, 28, { width: 936, colour: "#4c5666", filled: false });
}

function annals(c, card, how) {
  const [navy, ring, thread] = ["#17243d", "#7e9cc4", "#33425f"];
  ground(c, "#cfe4f5", { grid: 30, ink: "#8fb9dc" });
  write(c, card.title, W / 2, 404, 210, { kind: "dunhill", align: "center", colour: navy, tight: 0.01, most: 940 });
  if (how.name) write(c, card.by.replace("{name}", how.name), W / 2, 484, 54, { style: ITALIC, align: "center", colour: navy, most: 800 });
  for (const y of [532, 538, 606]) line(c, 112, y, 968, y, 2.4, navy);
  const small = { kind: "caps", colour: navy, tight: 0.05 };
  write(c, card.volume, 112, 583, 36, { ...small, most: 260 });
  write(c, card.topics, W / 2 - 14, 583, 36, { ...small, align: "center", most: 290 });
  write(c, card.season, 968, 583, 36, { ...small, align: "right", most: 260 });

  const R = 296;
  const sky = semester(card.courses);
  dot(c, W / 2, 946, 315, { fill: "#eaf4fc" });
  c.save();
  c.translate(W / 2, 946);
  for (let week = 0; week < sky.weeks; week++) {
    c.globalAlpha = week % 4 ? 0.3 : 0.55;
    dot(c, 0, 0, R * (0.235 + (0.725 * week) / (sky.weeks - 1)), { ring, thick: week % 4 ? 0.45 : 0.8 });
  }
  c.globalAlpha = 1;
  dot(c, 0, 0, R * 1.035, { ring, thick: 1.2 });
  dot(c, 0, 0, R * 0.075, { ring, thick: 0.8 });
  for (let i = 0; i < 120; i++) {
    const [cos, sin] = [Math.cos((i / 60) * Math.PI), Math.sin((i / 60) * Math.PI)];
    const [a, b] = [R * 1.035, R * (i % 5 ? 1.047 : 1.06)];
    line(c, a * cos, a * sin, b * cos, b * sin, 0.7, ring);
  }
  for (const { from, threads } of sky.sides) {
    if (sky.sides.length > 1) {
      const [cos, sin] = [Math.cos(from - 0.08), Math.sin(from - 0.08)];
      c.setLineDash([1.1, 3.4]);
      line(c, 0.12 * R * cos, 0.12 * R * sin, 1.035 * R * cos, 1.035 * R * sin, 0.7, ring, 0.6);
      c.setLineDash([]);
    }
    for (const [a, b] of threads) line(c, a.x * R, a.y * R, b.x * R, b.y * R, 1.3, thread, 0.85);
  }
  for (const { stars } of sky.sides) {
    for (const s of stars) {
      const fading = s.held < 70;
      c.fillStyle = fading ? RED : "#1f2b45";
      c.fill(new Path2D(star(s.x * R, s.y * R, s.holds, 1.12)));
      if (!fading) continue;
      c.setLineDash([1.8, 2.7]);
      dot(c, s.x * R, s.y * R, (radius(s.holds) + 4) * 1.12, { ring: RED, thick: 1 });
      c.setLineDash([]);
    }
  }
  c.restore();

  write(c, card.index, 112, 1340, 42, { style: BOLD, colour: navy });
  const step = Math.min(53, 265 / card.courses.length);
  const size = Math.min(42, step * 0.8);
  card.courses.forEach((course, i) => {
    const y = 1410 + i * step;
    const right = write(c, how.hours ? course.hours : course.count, 968, y, size, { align: "right", colour: navy });
    const left = write(c, how.course ? course.name : course.number, 112, y, size, { colour: navy, most: 800 - right, least: size * 0.8 });
    c.save();
    c.setLineDash([0.1, 13]);
    c.lineCap = "round";
    line(c, 968 - right - 14, y - 4, 112 + left + 16, y - 4, 3.4, navy);
    c.restore();
  });
  const foot = 1410 + card.courses.length * step - 13;
  line(c, 112, foot, 968, foot, 2.4, navy);
  write(c, how.hours ? card.total : card.days, W / 2, foot + 60, 38, { align: "center", colour: navy, most: 850 });
  write(c, card.publisher, W / 2, foot + 110, 30, { ...small, align: "center", tight: 0.1 });
}

function plate(c, card, how) {
  ground(c, PAPER);
  const neuron = grow(card.seed, [card.minutes], card.lit);
  const look = { x: W / 2, y: 800, size: 430, colour: INK, tip: INK, glow: 0 };
  branches(c, neuron, look, 0, neuron.segments.length);
  body(c, neuron, look);
  const scale = look.size / Math.max(neuron.half + 0.6, 8);
  for (const i of neuron.lit) {
    const { a, b } = neuron.segments[i];
    const [u, v] = neuron.load[i] === 1 ? b : [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    dot(c, look.x + (u - neuron.centre[0]) * scale, look.y + (v - neuron.centre[1]) * scale, 13, { fill: RED });
  }
  write(c, card.label, 84, 262, 44, { style: BOLD });
  if (how.name) write(c, how.name, 996, 262, 40, { style: ITALIC, align: "right", most: 640 });
  write(c, card.title, W / 2, 1510, 250, { kind: "display", align: "center", tight: -0.016, most: 940 });
  write(c, card.line, W / 2, 1592, 42, { style: ITALIC, align: "center", most: 940 });
  write(c, card.foot, W / 2, 1690, 28, { align: "center", colour: GREY, most: 960 });
}

const DRAWN = { theorem, figure, annals, plate };

// The card on the canvas, `scale` times its page: a third of it is enough for a small one.
export function paint(canvas, card, how, scale = 1) {
  canvas.width = Math.round(W * scale);
  canvas.height = Math.round(H * scale);
  const c = canvas.getContext("2d");
  c.scale(scale, scale);
  DRAWN[card.kind](c, card, how);
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", told(card, how));
}

// What a card says, for who does not see it.
export function told(card, how) {
  const said = {
    theorem: () => [how.course && card.title, how.name, card.date, card.number, card.claim, card.qed, how.hours && card.time],
    figure: () => [how.course && card.title, how.name, `${card.value} ${card.of}`, card.caption, card.foot],
    annals: () => [card.title, how.name, card.volume, card.topics, card.season, how.hours && card.total],
    plate: () => [card.title, how.name, card.line],
  }[card.kind]();
  return said.filter(Boolean).join(" ").replace(/\s+/g, " ");
}
