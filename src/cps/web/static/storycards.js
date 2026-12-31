// The cards of a finished course and of a semester (DECISIONS.md D395, D397), drawn on the device on a page of 1080 by
// 1920: a theorem with its proof, a figure, the cover of a learned journal, a plate of an anatomy book, the semester's
// sky, as it is and as it was, a course as a plate of a star atlas (D398), and the semester's contact sheet (D402). The
// words are the server's, in the reader's language (`service.story_cards`); the name on them is the device's. What is
// measured is drawn full; what is estimated says so. Nothing drawn here is sent.
//
// `how`: {name, course, hours, line}: whose it is ("" for nobody), whether the course is named and its hours told, and
// the line written by hand on the figure and on the contact sheet.
import { layout, threads } from "./constellation.js";
import { figure as drawing } from "./storyfigures.js";
import { printed, strips, waxed } from "./storyfilm.js";
import { DAY, dot, dust, faint, line, names, NIGHT, one, round, semester, star } from "./storysky.js";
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
  if (card.kind === "annals") all.push(face(40, { kind: "dunhill" }));
  if (card.sky || card.kind === "atlas") all.push(face(40, { kind: "caps" }));
  await Promise.all(all.map((font) => document.fonts.load(font))).catch(() => {});
  if (["figure", "film"].includes(card.kind)) await document.fonts.load(face(40, { kind: "hand", style: "600" }), line || "a").catch(() => {});
  if (card.kind === "film") await printed(card.frames);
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
  const navy = "#17243d";
  ground(c, "#cfe4f5", { grid: 30, ink: "#8fb9dc" });
  write(c, card.title, W / 2, 404, 210, { kind: "dunhill", align: "center", colour: navy, tight: 0.01, most: 940 });
  if (how.name) write(c, card.by.replace("{name}", how.name), W / 2, 484, 54, { style: ITALIC, align: "center", colour: navy, most: 800 });
  for (const y of [532, 538, 606]) line(c, 112, y, 968, y, 2.4, navy);
  const small = { kind: "caps", colour: navy, tight: 0.05 };
  write(c, card.volume, 112, 583, 36, { ...small, most: 260 });
  write(c, card.topics, W / 2 - 14, 583, 36, { ...small, align: "center", most: 290 });
  write(c, card.season, 968, 583, 36, { ...small, align: "right", most: 260 });

  dot(c, W / 2, 946, 315, { fill: "#eaf4fc" });
  semester(c, card, { x: W / 2, y: 946, r: 296, u: 1.1, look: DAY });

  write(c, card.index, 112, 1340, 42, { style: BOLD, colour: navy });
  const step = Math.min(53, 265 / card.courses.length);
  const size = Math.min(42, step * 0.8);
  card.courses.forEach((course, i) => {
    const y = 1410 + i * step;
    const right = write(c, how.hours ? course.hours : course.count, 968, y, size, { align: "right", colour: navy });
    const left = write(c, how.course ? course.name : course.number, 112, y, size, { colour: navy, most: 800 - right, least: size * 0.8 });
    c.save();
    c.lineCap = "round";
    line(c, 968 - right - 14, y - 4, 112 + left + 16, y - 4, 3.4, navy, 1, [0.1, 13]);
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

// -- the semester's sky (D397) -----------------------------------------------------------------------------------
const [CREAM, BLUE, FAINT] = ["#f4f1e6", "#b9c8f2", "#93a5d8"];

function evening(c, cy, free) {
  const g = c.createRadialGradient(W / 2, cy, 0, W / 2, cy, 1150);
  for (const [at, colour] of [[0, "#1c2c66"], [0.45, "#121c48"], [1, "#0a102b"]]) g.addColorStop(at, colour);
  c.fillStyle = g;
  c.fillRect(0, 0, W, H);
  dust(c, "card", 400, W, H, free);
}
function disc(c, x, y, r, alpha) {
  const g = c.createRadialGradient(x, y, 0, x, y, r);
  g.addColorStop(0, "#26397f");
  g.addColorStop(1, "#16225a");
  c.save();
  c.globalAlpha = alpha;
  dot(c, x, y, r, { fill: g });
  c.restore();
}

// As much of a name as there is room for, in whole words, where they are enough to tell it.
function rimmed(c, name, room) {
  const cut = shortened(c, name, room);
  const words = cut.replace(/\s+\S*…$/, "…");
  return cut === name || words.length < cut.length / 2 ? cut : words;
}

function sky(c, card, how) {
  const at = { x: W / 2, y: 958, r: 432, u: 1.55 };
  evening(c, at.y, (x, y) => Math.hypot(x - at.x, y - at.y) > 505);
  write(c, card.title, W / 2, 330, 92, { kind: "display", align: "center", colour: CREAM, most: 960 });
  write(c, card.span, W / 2, 394, 38, { style: ITALIC, align: "center", colour: BLUE, most: 900 });
  disc(c, at.x, at.y, at.r * 1.15, 0.75);
  dot(c, at.x, at.y, at.r * 1.135, { ring: NIGHT.ring, thick: 2.5 });
  dot(c, at.x, at.y, at.r * 1.15, { ring: NIGHT.ring, thick: 0.8 });
  const lit = semester(c, card, at);
  if (how.course) {
    c.save();
    c.fillStyle = NIGHT.text;
    card.chart.sides.forEach(({ from, to }, i) => {
      const room = Math.min(to - from, Math.PI) * at.r;
      let size = 27;
      const set = () => {
        c.font = face(size, { kind: "caps" });
        if ("letterSpacing" in c) c.letterSpacing = `${size * 0.1}px`;
      };
      set();
      while (size > 19 && c.measureText(card.sky[i].name).width > room) {
        size -= 1;
        set();
      }
      const low = Math.sin((from + to) / 2) > 0.25;
      round(c, rimmed(c, card.sky[i].name, room), { ...at, r: at.r * (low ? 1.114 : 1.07), from, to });
    });
    if ("letterSpacing" in c) c.letterSpacing = "0px";
    c.font = face(23, { style: ITALIC });
    c.strokeStyle = "#1a2862";
    c.lineWidth = 6;
    c.lineJoin = "round";
    for (const { name, x, y, align } of names(c, lit, { ...at, size: 23, most: 16 })) {
      c.textAlign = align;
      c.strokeText(name, x, y);
      c.fillText(name, x, y);
    }
    c.restore();
  }
  write(c, card.count, W / 2, 1558, 54, { kind: "display", align: "center", colour: CREAM, most: 960 });
  write(c, card.says, W / 2, 1614, 32, { style: ITALIC, align: "center", colour: BLUE, most: 940 });
  if (how.name) write(c, how.name, W / 2, 1722, 34, { kind: "caps", align: "center", colour: CREAM, tight: 0.12, most: 900 });
  write(c, card.made, W / 2, how.name ? 1764 : 1722, 25, { style: ITALIC, align: "center", colour: FAINT, most: 900 });
}

function skies(c, card, how) {
  const R = 212;
  const cells = card.moments.map((said, i) => ({ said, x: i % 2 ? 788 : 292, y: i < 2 ? 700 : 1258 }));
  evening(c, 980, (x, y) => cells.every((cell) => Math.hypot(x - cell.x, y - cell.y) > R * 1.08));
  write(c, card.title, W / 2, 336, 104, { kind: "display", align: "center", colour: CREAM, most: 960 });
  write(c, card.span, W / 2, 398, 36, { style: ITALIC, align: "center", colour: BLUE, most: 900 });
  cells.forEach(({ said: [count, day], x, y }, i) => {
    disc(c, x, y, R * 1.035, 0.8);
    semester(c, card, { x, y, r: R, u: 0.98, moment: i });
    write(c, count, x, y + R + 66, 48, { kind: "display", align: "center", colour: CREAM, most: 440 });
    write(c, day, x, y + R + 106, 30, { style: ITALIC, align: "center", colour: BLUE, most: 440 });
  });
  write(c, card.says, W / 2, 1692, 31, { style: ITALIC, align: "center", colour: FAINT, most: 940 });
  const left = how.name ? write(c, how.name, 86, 1786, 30, { kind: "caps", colour: CREAM, tight: 0.1, most: 480 }) : 0;
  write(c, card.made, left ? 994 : W / 2, 1786, 28, { style: ITALIC, align: left ? "right" : "center", colour: FAINT, most: 400 });
}

// A course as a plate of a star atlas (D398): its constellation as its page has it on a phone, in the frame and over
// the figure an engraver would have given it.
const [ACROSS, LETTERS] = [361, 17]; // the page's width there, and the size of its names

function frame(c, x0, y0, x1, y1) {
  c.save();
  c.strokeStyle = NIGHT.ring;
  c.lineWidth = 3;
  c.strokeRect(x0, y0, x1 - x0, y1 - y0);
  c.lineWidth = 1.6;
  c.strokeRect(x0 + 22, y0 + 22, x1 - x0 - 44, y1 - y0 - 44);
  c.fillStyle = NIGHT.ring;
  c.globalAlpha = 0.75;
  const [wide, high] = [(x1 - x0 - 44) / 14, (y1 - y0 - 44) / 22];
  for (let i = 1; i < 14; i += 2) {
    c.fillRect(x0 + 22 + i * wide, y0 + 6, wide, 10);
    c.fillRect(x0 + 22 + (i - 1) * wide, y1 - 16, wide, 10);
  }
  for (let i = 1; i < 22; i += 2) {
    c.fillRect(x0 + 6, y0 + 22 + i * high, 10, high);
    c.fillRect(x1 - 16, y0 + 22 + (i - 1) * high, 10, high);
  }
  // The lines of the sky behind it all.
  c.globalAlpha = 0.22;
  c.lineWidth = 1;
  c.beginPath();
  for (let i = 0; i < 9; i++) {
    c.moveTo(x0 + 22, 470 + i * 140);
    c.quadraticCurveTo(W / 2, 410 + i * 140, x1 - 22, 470 + i * 140);
  }
  for (let i = -4; i <= 4; i++) {
    c.moveTo(W / 2 + i * 96, 420);
    c.quadraticCurveTo(W / 2 + i * 118, 1000, W / 2 + i * 112, 1480);
  }
  c.stroke();
  c.restore();
}

// Where the stars stand: as on the page, then as large as the plate's room lets them be.
function placed(c, card) {
  let ahead = 0;
  const shown = card.topics.filter((t) => !t.ahead || ahead++ < 2);
  c.font = face(LETTERS, { style: ITALIC });
  const sizes = shown.map((t) => ({ w: c.measureText(t.name).width, h: 21, week: t.week }));
  const stars = layout(sizes, ACROSS, card.title);
  const [x0, y0, x1, y1] = [112, 458, 968, 1420];
  const across = (x1 - x0) / ACROSS;
  const [low, high] = [stars[0].y, stars.at(-1).y];
  const up = Math.min(across * 1.5, (y1 - y0) / Math.max(1, high - low));
  const foot = (y0 + y1 + (high - low) * up) / 2;
  const least = Math.min(...stars.slice(1).map((s, i) => s.y - stars[i].y), 60);
  const joined = threads(stars).map(([a, b]) => [stars.indexOf(a), stars.indexOf(b)]);
  return {
    stars: stars.map((s, i) => ({ ...shown[i], side: s.side, x: x0 + s.x * across, y: foot - (s.y - low) * up })),
    joined,
    size: Math.max(20, Math.min(33, least * up * 0.86)),
  };
}

function atlas(c, card, how) {
  const u = 1.7;
  evening(c, 960, (x, y) => y > 250 && y < 1690 && x > 90 && x < 990);
  const said = how.figures?.[card.id] || card.figure;
  c.save();
  c.translate(W / 2, 960);
  c.scale(4.1, 4.1);
  c.strokeStyle = "#a9bdf5";
  c.globalAlpha = 0.27;
  c.lineWidth = 0.52;
  c.lineJoin = c.lineCap = "round";
  c.stroke(new Path2D(drawing(said)));
  c.restore();
  frame(c, 64, 232, 1016, 1700);
  write(c, how.course ? card.title : card.plain, W / 2, 358, 104, { kind: "display", align: "center", colour: CREAM, most: 860, least: 46 });
  write(c, how.said || card.said, W / 2, 412, 34, { style: ITALIC, align: "center", colour: BLUE, most: 860 });

  const { stars, joined, size } = placed(c, card);
  for (const [a, b] of joined) {
    const both = stars[a].at && stars[b].at;
    line(c, stars[a].x, stars[a].y, stars[b].x, stars[b].y, (both ? 1.3 : 0.8) * u, NIGHT.thread, both ? 0.85 : 0.4, both ? [] : [3 * u, 3.4 * u]);
  }
  for (const s of stars) {
    if (s.at) one(c, s.x, s.y, s.at, u, NIGHT);
    else faint(c, s.x, s.y, s.ahead, u, NIGHT);
  }
  c.save();
  c.font = face(size, { style: ITALIC });
  c.lineJoin = "round";
  c.lineWidth = size * 0.26;
  c.strokeStyle = "#16225a";
  for (const s of how.course ? stars : []) {
    c.textAlign = s.side > 0 ? "left" : "right";
    c.fillStyle = !s.at ? NIGHT.soft : s.at[0] < 70 ? "#ffb797" : NIGHT.text;
    const x = s.x + s.side * 15 * u;
    const name = shortened(c, s.name, s.side > 0 ? 984 - x : x - 96);
    c.strokeText(name, x, s.y + size * 0.32);
    c.fillText(name, x, s.y + size * 0.32);
  }
  c.restore();

  line(c, 150, 1450, 930, 1450, 1.4, NIGHT.ring);
  write(c, how.hours && card.time ? `${card.count}, ${card.time}` : card.count, W / 2, 1522, 48, { kind: "display", align: "center", colour: CREAM, most: 860 });
  // The four sizes, from the smallest, each with how long it holds, in the middle whatever the language.
  let words = 27;
  const [mark, after, between] = [46, 12, 40];
  const wide = () => card.legend.map((text) => ((c.font = face(words, { style: ITALIC })), c.measureText(text).width));
  const whole = () => wide().reduce((sum, w) => sum + w + mark + after, between * 3);
  while (words > 18 && whole() > 872) words -= 1;
  let x = W / 2 - whole() / 2;
  const each = wide();
  card.legend.forEach((text, i) => {
    c.fillStyle = NIGHT.star;
    c.fill(new Path2D(star(x + mark / 2, 1586, [1, 7, 21, 60][i], u)));
    x += mark + after;
    write(c, text, x, 1595, words, { style: ITALIC, colour: BLUE });
    x += each[i] + between;
  });
  write(c, card.says, W / 2, 1652, 27, { style: ITALIC, align: "center", colour: FAINT, most: 860 });
  const left = how.name ? write(c, how.name, 86, 1756, 30, { kind: "caps", colour: CREAM, tight: 0.1, most: 460 }) : 0;
  write(c, card.made, left ? 994 : W / 2, 1756, 28, { style: ITALIC, align: left ? "right" : "center", colour: FAINT, most: left ? 900 - left : 860, least: 20 });
}

const byHand = (card, how) => (how.line ?? card.note).trim();
const timed = (card, how) => `${card.season}: ${how.hours ? card.total : card.days}.`;
function film(c, card, how) {
  ground(c, "#0b0b0d");
  strips(c, card.frames, card.id);
  waxed(c, byHand(card, how), 66, 1672, (size) => face(size, { kind: "hand", style: "600" }), 940, card.id);
  write(c, timed(card, how), 66, 1750, 37, { style: ITALIC, colour: "#f3f1ea", most: 948 });
  write(c, card.legend, 66, 1798, 27, { colour: "#a7a39a", most: 948, least: 20 });
  write(c, `${how.name ? `${how.name}, ` : ""}${card.made}`, 66, 1838, 27, { colour: "#a7a39a", most: 948 });
}

const DRAWN = { theorem, figure, atlas, annals, plate, sky, skies, film };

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
    atlas: () => [how.course && card.title, how.name, how.said || card.said, card.count, how.hours && card.time, card.says],
    annals: () => [card.title, how.name, card.volume, card.topics, card.season, how.hours && card.total],
    plate: () => [card.title, how.name, card.line],
    sky: () => [card.title, how.name, card.span, card.count, card.says],
    skies: () => [card.title, how.name, card.moments.map(([count, day]) => `${day}: ${count}`).join(", "), card.says],
    film: () => [card.label, how.name, byHand(card, how), timed(card, how), card.legend],
  }[card.kind]();
  return said.filter(Boolean).join(" ").replace(/\s+/g, " ");
}
