// The card of what was studied (DECISIONS.md D376), drawn on the device: the trace, a name, three figures. Nothing
// else, and nothing said about the student: what they did speaks for them.
//
// `data`: {title, day, note, stats: [{label, value}], trace}; `how`: {look, shape, colour, photo}. The words are the
// server's, in the page's own face, which a canvas has where an SVG drawn as a picture had not (D221).
import { body, branches, lights, mix } from "./trace.js";

export const SHAPES = { story: [1080, 1920], post: [1080, 1350], sticker: [1080, 1080] };
export const LOOKS = ["ink", "paper", "photo", "clear"];
export const COLOURS = { ember: "#ff6b35", sky: "#4d9dff", leaf: "#35c08a", violet: "#a183ff", bone: "#f1ece2" };

const FACE = '"Plus Jakarta Sans", "Helvetica Neue", Arial, sans-serif';
const EDGE = 84;
const GOLD = { ink: "#e9bd62", paper: "#96690c", photo: "#ffd98a", clear: "#ffd98a" };

function write(c, words, x, y, size, weight, { colour, alpha = 1, align = "left", most = 0, tight = 0 }) {
  c.save();
  c.fillStyle = colour;
  c.globalAlpha = alpha;
  c.textAlign = align;
  if ("letterSpacing" in c) c.letterSpacing = `${-size * tight}px`;
  c.font = `${weight} ${size}px ${FACE}`;
  while (most && size > 24 && c.measureText(words).width > most) c.font = `${weight} ${(size -= 2)}px ${FACE}`;
  c.fillText(words, x, y);
  const width = c.measureText(words).width;
  c.restore();
  return width;
}

// A name on one line, or on two when it is long, from its last line up; how tall it came out.
function name(c, words, x, y, size, most, style) {
  c.font = `700 ${size}px ${FACE}`;
  if (c.measureText(words).width <= most) {
    write(c, words, x, y, size, 700, { ...style, tight: 0.022 });
    return size;
  }
  const small = Math.round(size * 0.8);
  c.font = `700 ${small}px ${FACE}`;
  const all = words.split(" ");
  let first = all.shift();
  while (all.length && c.measureText(`${first} ${all[0]}`).width <= most) first += ` ${all.shift()}`;
  if (all.length) write(c, first, x, y - small * 1.14, small, 700, { ...style, tight: 0.022, most });
  write(c, all.join(" ") || first, x, y, small, 700, { ...style, tight: 0.022, most });
  return all.length ? small * 2.14 : small;
}

// The app's mark: a ring with a gap, and its point.
function mark(c, x, y, size, colour, alpha, align = "left") {
  c.font = `700 ${size}px ${FACE}`;
  const wide = c.measureText("Repetita").width + size * 1.2;
  const left = align === "center" ? x - wide / 2 : align === "right" ? x - wide : x;
  const r = size * 0.36;
  c.save();
  c.globalAlpha = alpha;
  c.strokeStyle = c.fillStyle = colour;
  c.lineWidth = size * 0.13;
  c.lineCap = "round";
  c.beginPath();
  c.arc(left + r, y - size * 0.35, r, -Math.PI * 0.32, Math.PI * 1.34);
  c.stroke();
  c.beginPath();
  c.arc(left + r, y - size * 0.35, size * 0.1, 0, 7);
  c.fill();
  c.restore();
  write(c, "Repetita", left + size * 1.1, y, size, 700, { colour, alpha });
}

// The words and figures of one row, all of one size: the largest at which each fits its place.
function fitted(c, all, size, weight, most) {
  c.font = `${weight} 100px ${FACE}`;
  const widest = Math.max(...all.map((words) => c.measureText(words).width));
  return Math.min(size, Math.floor((100 * most) / widest));
}

export const shapeOf = (how) => (how.look === "clear" ? "sticker" : how.shape);

function ground(c, how, W, H) {
  if (how.look === "clear") return;
  if (how.look === "paper") {
    c.fillStyle = "#f5f1e8";
    c.fillRect(0, 0, W, H);
  } else if (how.look === "photo" && how.photo) {
    const scale = Math.max(W / how.photo.width, H / how.photo.height);
    const [w, h] = [how.photo.width * scale, how.photo.height * scale];
    c.drawImage(how.photo, (W - w) / 2, (H - h) / 2, w, h);
    const shade = c.createLinearGradient(0, 0, 0, H);
    shade.addColorStop(0, "rgba(0, 0, 0, 0.28)");
    shade.addColorStop(0.35, "rgba(0, 0, 0, 0.18)");
    shade.addColorStop(1, "rgba(0, 0, 0, 0.78)");
    c.fillStyle = shade;
    c.fillRect(0, 0, W, H);
  } else {
    const shade = c.createRadialGradient(W / 2, H * 0.36, 0, W / 2, H * 0.36, H * 0.75);
    shade.addColorStop(0, "#191b21");
    shade.addColorStop(1, "#0a0b0d");
    c.fillStyle = shade;
    c.fillRect(0, 0, W, H);
  }
}

// The words, and where they leave the trace: {x, y, size}.
function sticker(c, data, W, shown) {
  const step = Math.min(330, (W - 2 * 60) / Math.max(1, data.stats.length));
  const size = fitted(c, data.stats.map((s) => s.value), 70, 800, step - 24);
  c.save();
  c.shadowColor = "rgba(0, 0, 0, 0.45)";
  c.shadowBlur = 18;
  data.stats.forEach((s, i) => {
    const x = W / 2 + (i - (data.stats.length - 1) / 2) * step;
    write(c, s.label, x, 868, 30, 600, { colour: "#ffffff", alpha: 0.9 * shown, align: "center", most: step - 24 });
    write(c, s.value, x, 942, size, 800, { colour: "#ffffff", alpha: shown, align: "center", tight: 0.02 });
  });
  mark(c, W / 2, 1030, 34, "#ffffff", 0.95 * shown, "center");
  c.restore();
  return { x: W / 2, y: 400, size: 370 };
}

function card(c, data, how, W, H, shown) {
  const words = how.look === "paper" ? "#1c1a17" : "#ffffff";
  const gold = GOLD[how.look];
  const quiet = (how.look === "photo" ? 0.88 : 0.66) * shown;
  const wide = W - 2 * EDGE;
  // Within what a story's own buttons leave free, at the top and at the bottom.
  const [head, foot] = how.shape === "story" ? [230, 1590] : [70, 1270];
  mark(c, EDGE, foot, 34, words, 0.8 * shown);
  let y = foot - 112;
  if (data.stats.length) {
    const step = wide / 3;
    const size = fitted(c, data.stats.map((s) => s.value), 74, 700, step - 26);
    data.stats.forEach((s, i) => {
      write(c, s.label, EDGE + i * step, y - 78, 31, 500, { colour: words, alpha: quiet, most: step - 26 });
      write(c, s.value, EDGE + i * step, y, size, 700, { colour: words, alpha: shown, tight: 0.02 });
    });
    y -= 172;
  }
  write(c, data.day, EDGE, y, 34, 500, { colour: words, alpha: quiet, most: wide });
  y -= 56;
  y -= data.title ? name(c, data.title, EDGE, y, 82, wide, { colour: words, alpha: shown }) : -10;
  if (data.note) {
    y -= 26;
    c.save();
    c.globalAlpha = shown;
    c.fillStyle = gold;
    c.beginPath();
    c.arc(EDGE + 9, y - 11, 9, 0, 7);
    c.fill();
    c.restore();
    write(c, data.note, EDGE + 34, y, 34, 650, { colour: gold, alpha: shown, most: wide - 34 });
    y -= 34;
  }
  const size = Math.min(440, (y - 40 - head) / 2);
  return { x: W / 2, y: (head + y - 40) / 2, size };
}

// A card ready to grow: called with 0 to 1, it draws itself so far; what has grown stays on a layer of its own, so
// a long session costs a slow phone no more at its end than at its start.
export function growing(canvas, data, how) {
  const [W, H] = SHAPES[shapeOf(how)];
  if (canvas.width !== W || canvas.height !== H) [canvas.width, canvas.height] = [W, H];
  const c = canvas.getContext("2d");
  const base = COLOURS[how.colour] || COLOURS.ember;
  const over = how.look === "photo" || how.look === "clear";
  const paper = how.look === "paper";
  const bone = how.colour === "bone";
  const ink = {
    colour: paper ? (bone ? "#1c1a17" : mix("#1c1a17", base, 0.82)) : over && bone ? "#ffffff" : base,
    tip: paper ? undefined : mix("#ffffff", base, 0.55),
    light: paper ? "#1c1a17" : "#ffffff",
    glow: how.look === "ink" || (how.look === "photo" && !how.photo) ? 22 : over ? 10 : 0,
    halo: paper ? 0 : 0.38,
  };
  const layer = document.createElement("canvas");
  [layer.width, layer.height] = [W, H];
  const grown = layer.getContext("2d");
  let at = -1;
  return (done) => {
    const shown = Math.max(0, Math.min(1, (done - 0.55) / 0.35));
    c.clearRect(0, 0, W, H);
    ground(c, how, W, H);
    const place = shapeOf(how) === "sticker" ? sticker(c, data, W, shown) : card(c, data, how, W, H, shown);
    const look = { ...ink, ...place };
    const upto = done * data.trace.segments.length;
    if (at < 0 || upto < at) {
      grown.clearRect(0, 0, W, H);
      body(grown, data.trace, look);
      at = 0;
    }
    branches(grown, data.trace, look, at, Math.floor(upto + 1e-6));
    at = Math.floor(upto + 1e-6);
    c.drawImage(layer, 0, 0);
    if (upto > at) branches(c, data.trace, look, at, upto);
    lights(c, data.trace, look, upto + 1e-6);
  };
}

export const draw = (canvas, data, how) => growing(canvas, data, how)(1);
