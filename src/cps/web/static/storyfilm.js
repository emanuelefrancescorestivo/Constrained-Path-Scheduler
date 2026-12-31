// A photographer's contact sheet (DECISIONS.md D402), for storycards.js: strips of black and white film, a frame for each
// session in the place it was spent in, as it left it, and the grease pencil that circles the ones that count, which
// come out in colour. The photographs are the places' own postcards (static/places); nothing of the student's is in them.
import { random } from "./storysky.js";

const [FILM, HOLE, WAX] = ["#1b1a1c", "#f3f1ea", "#e5371b"];
const [WIDE, HIGH, GAP, FIRST, STEP] = [182, 122, 12, 60, 196]; // a frame of five on a strip, and from a strip to the next
const [LEFT, TALLEST, TOP] = [26, 7, 180];
const prints = new Map(); // a picture's name -> the frame in colour and in black and white

const sheet = (width, height) => Object.assign(document.createElement("canvas"), { width, height });

// The photographs of a sheet, printed before it is drawn. One that does not arrive leaves its frame dark.
export async function printed(frames) {
  const wanted = [...new Set(frames.map(([picture]) => picture))].filter((picture) => !prints.has(picture));
  await Promise.all(wanted.map(async (picture) => {
    const photo = new Image();
    photo.src = new URL(picture, import.meta.url).href;
    if (await photo.decode().then(() => false, () => true)) return;
    const [w, h] = [WIDE * 2, HIGH * 2];
    const colour = sheet(w, h);
    const scale = Math.max(w / photo.naturalWidth, h / photo.naturalHeight);
    const [across, down] = [photo.naturalWidth * scale, photo.naturalHeight * scale];
    colour.getContext("2d").drawImage(photo, (w - across) / 2, (h - down) / 2, across, down);
    prints.set(picture, [developed(colour), colour]);
  }));
}

// Black and white, from its darkest to its lightest: a library at night has blacks and whites as a beach does.
// (`filter` on a canvas is newer than some iPhones.)
function developed(colour) {
  const { width, height } = colour;
  const grey = sheet(width, height);
  const c = grey.getContext("2d");
  const picture = colour.getContext("2d").getImageData(0, 0, width, height);
  const dots = picture.data;
  const light = new Uint8ClampedArray(dots.length / 4);
  for (let i = 0; i < light.length; i++) light[i] = 0.3 * dots[4 * i] + 0.59 * dots[4 * i + 1] + 0.11 * dots[4 * i + 2];
  const sorted = Uint8ClampedArray.from(light).sort();
  const [dark, bright] = [0.03, 0.985].map((share) => sorted[Math.floor(share * (sorted.length - 1))]);
  for (let i = 0; i < light.length; i++) {
    const far = Math.min(1, Math.max(0, (light[i] - dark) / Math.max(1, bright - dark)));
    dots[4 * i] = dots[4 * i + 1] = dots[4 * i + 2] = 8 + 240 * far ** 0.92;
  }
  c.putImageData(picture, 0, 0);
  return grey;
}

// Wax on a glossy print: the mark is made of grains.
function grains(c, points, thick, rnd) {
  c.fillStyle = WAX;
  for (const [x, y] of points) {
    for (let k = 0; k < 5; k++) {
      const [angle, far] = [rnd() * Math.PI * 2, thick * 0.5 * Math.sqrt(rnd())];
      const size = 1 + 1.7 * rnd();
      c.globalAlpha = 0.45 + 0.55 * rnd();
      c.fillRect(x + far * Math.cos(angle), y + far * Math.sin(angle), size, size);
    }
  }
  c.globalAlpha = 1;
}

// One turn of the pencil and a little more, as a hand makes it: Bézier curves round nought, for a frame of five.
const TURN = [[-104, 8], [-112, -74, 70, -104, 108, -30], [136, 52, -10, 98, -88, 52], [-128, 22, -92, -44, -30, -70]];
function turned(x, y, size, rnd) {
  const wobble = () => (rnd() - 0.5) * 9;
  let [px, py] = TURN[0];
  const points = [];
  for (const curve of TURN.slice(1)) {
    const [ax, ay, bx, by, qx, qy] = curve.map((v) => v + wobble());
    for (let t = 0; t < 1; t += 0.0045) {
      const u = 1 - t;
      const at = (p, a, b, q) => u ** 3 * p + 3 * u * u * t * a + 3 * u * t * t * b + t ** 3 * q;
      points.push([x + size * at(px, ax, bx, qx), y + size * at(py, ay, by, qy)]);
    }
    [px, py] = [qx, qy];
  }
  return points;
}

// The strips, as many frames wide as fills the sheet; how far down they come.
export function strips(c, frames, seed) {
  const rnd = random(seed);
  const across = frames.length > 20 ? 5 : frames.length > 12 ? 4 : 3;
  const size = 5 / across;
  const rows = Math.ceil(frames.length / across);
  const step = STEP * size;
  const top = TOP + Math.max(0, (TALLEST * STEP - rows * step) / 2) + 32 * size;
  const circled = [];
  for (let r = 0; r < rows; r++) {
    const own = frames.slice(r * across, (r + 1) * across);
    const y = top + r * step;
    const [aside, tilt] = [(rnd() - 0.5) * 16, ((rnd() - 0.5) * 0.7 * Math.PI) / 180];
    const right = own.length === across ? 1080 - LEFT : FIRST + own.length * (WIDE + GAP) * size;
    c.save();
    c.translate(540 + aside, y);
    c.rotate(tilt);
    c.translate(-540, -y);
    c.fillStyle = FILM;
    c.fillRect(LEFT, y - 32 * size, right - LEFT, (HIGH + 64) * size);
    c.fillStyle = HOLE;
    for (let x = LEFT + 14 * size; x + 20 * size < right; x += 39.4 * size) {
      for (const hole of [y - 25 * size, y + (HIGH + 10) * size]) {
        c.beginPath();
        c.roundRect(x, hole, 20 * size, 15 * size, 3.5 * size);
        c.fill();
      }
    }
    own.forEach(([picture, counts], i) => {
      const [x, w, h] = [FIRST + i * (WIDE + GAP) * size, WIDE * size, HIGH * size];
      const print = prints.get(picture);
      const turnedRound = rnd() < 0.4; // the same place twice, from its other side
      if (print) {
        c.save();
        if (turnedRound) {
          c.translate(2 * x + w, 0);
          c.scale(-1, 1);
        }
        c.drawImage(print[counts], x, y, w, h);
        c.restore();
      }
      if (counts) circled.push([x + w / 2 + aside, y + h / 2]);
    });
    c.restore();
  }
  for (const [x, y] of circled) grains(c, turned(x, y, size, rnd), 9 * Math.sqrt(size), rnd);
  return top + rows * step - 32 * size;
}

// Words written with the same pencil, at most `most` wide: `font` says it at a size.
export function waxed(c, words, x, y, font, most, seed) {
  if (!words) return;
  const rnd = random(`${seed}${words}`);
  let size = 132;
  c.font = font(size);
  while (size > 52 && c.measureText(words).width > most) c.font = font((size -= 2));
  const wide = Math.min(most, c.measureText(words).width);
  const hand = sheet(Math.ceil(wide) + 60, Math.ceil(size * 1.7));
  const h = hand.getContext("2d");
  h.font = font(size);
  h.fillStyle = WAX;
  for (let k = 0; k < 3; k++) h.fillText(words, 30 + (rnd() - 0.5) * 3, size * 1.15 + (rnd() - 0.5) * 3, most);
  h.globalCompositeOperation = "destination-out"; // where the wax did not take
  for (let k = 0; k < hand.width * hand.height * 0.05; k++) {
    h.globalAlpha = 0.5 + 0.5 * rnd();
    h.fillRect(rnd() * hand.width, rnd() * hand.height, 1 + 1.6 * rnd(), 1 + 1.6 * rnd());
  }
  c.save();
  c.translate(x, y);
  c.rotate((-2 * Math.PI) / 180);
  c.drawImage(hand, -30, -size * 1.15);
  c.restore();
}
