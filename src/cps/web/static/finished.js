// The moment a course ends (DECISIONS.md D395): its topics are a constellation in the order they were taught, the first
// at the foot. All are lit but the last. A tap lights it, a light runs up the threads from the foot, and the course's
// theorem rises, drawn on the device, with its Q.E.D.
import { send, shares } from "./handover.js";
import { t } from "./i18n.js";
import { choices, told, whole } from "./story.js";
import { paint, ready } from "./storycards.js";
import { radius, random, star } from "./storysky.js";

const SVG = "http://www.w3.org/2000/svg";
const [W, TOP, FOOT] = [1080, 90, 80];
const RUN = 1500; // ms for the light to reach the top, however many the topics

const make = (name, attributes = {}, ...inside) => {
  const node = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  node.append(...inside);
  return node;
};

function drawn(stars, H) {
  const rnd = random(stars.map((s) => s.name).join());
  const step = (H - TOP - FOOT) / Math.max(1, stars.length - 1);
  // A name to a star while there is a line for each; the words are 12px at least on a phone.
  const size = step < 38 ? 0 : Math.max(34, Math.min(46, step * 0.72));
  const pen = document.createElement("canvas").getContext("2d");
  pen.font = `italic ${size}px "Repetita Modern", Georgia, serif`;
  let side = rnd() < 0.5 ? 1 : -1;
  const [edge, beside] = [30, 44]; // of the screen, and between a star and its name
  const places = stars.map((s, i) => {
    // From one side to the other, now and then twice on the same: a constellation has no pattern. A long name
    // brings its star nearer the middle, and is cut only when half the sky is too little for it.
    if (i && rnd() < 0.78) side = -side;
    let said = size ? s.name : "";
    const most = W / 2 - 24 - beside - edge;
    while (said.length > 4 && pen.measureText(said).width > most) said = `${said.slice(0, -2).trimEnd()}…`;
    const room = W / 2 - edge - beside - pen.measureText(said).width;
    return { ...s, said, side, x: W / 2 + side * Math.min(room, 56 + rnd() * 190), y: H - FOOT - i * step };
  });
  const svg = make("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": stars.map((s) => s.name).join(", ") });
  const glow = make("radialGradient", { id: "finish-glow" });
  for (const [at, much] of [
    [0, 0.8],
    [0.35, 0.22],
    [1, 0],
  ]) {
    glow.append(make("stop", { offset: at, "stop-color": "#ffd890", "stop-opacity": much }));
  }
  svg.append(make("defs", {}, glow));
  for (let i = 0; i < 90; i++) {
    svg.append(make("circle", { cx: (rnd() * W).toFixed(0), cy: (rnd() * H).toFixed(0), r: (0.8 + rnd() * 1.6).toFixed(1), fill: "#dfe8ff", opacity: (0.12 + rnd() * 0.3).toFixed(2) }));
  }
  const [threads, light] = [make("g"), make("g")];
  places.slice(1).forEach((p, i) => {
    const d = `M${places[i].x.toFixed(1)} ${places[i].y.toFixed(1)}L${p.x.toFixed(1)} ${p.y.toFixed(1)}`;
    const last = i === places.length - 2;
    threads.append(make("path", { d, class: "finish-thread", ...(last ? { "stroke-dasharray": "7 9" } : {}) }));
    const run = make("path", { d, class: "finish-pen", pathLength: 1 });
    run.style.setProperty("--i", i);
    light.append(run);
  });
  svg.append(threads, light);
  places.forEach((p, i) => {
    const last = i === places.length - 1;
    const u = 2.1;
    const shape = make("path", { d: star(p.x, p.y, Math.max(p.holds, last ? 60 : 0), u), class: "finish-star" });
    const halo = make("circle", { cx: p.x, cy: p.y, r: radius(p.holds) * u * (last ? 7 : 2.6), fill: "url(#finish-glow)", class: "finish-glow", opacity: last ? 1 : 0.6 });
    const g = make("g", { class: last ? "finish-last" : "" }, halo);
    if (last) g.append(make("circle", { cx: p.x, cy: p.y, r: 24, class: "finish-hole" }));
    g.append(shape);
    if (p.said) {
      g.append(make("text", { x: p.x + p.side * beside, y: p.y + size * 0.3, "font-size": size, "text-anchor": p.side > 0 ? "start" : "end", class: "finish-name" }, p.said));
    }
    if (last) g.append(make("circle", { cx: p.x, cy: p.y, r: 90, class: "finish-hit" }));
    svg.append(g);
  });
  return svg;
}

const root = document.querySelector("[data-finish]");
const done = JSON.parse(root.dataset.finish);
const place = root.querySelector(".finish-sky");
const [form, end] = [root.querySelector(".finish-foot"), root.querySelector(".finish-end")];
const line = root.querySelector("[data-finish-line]");
const how = { ...choices(root.dataset.name) };
how.name = how.name.trim();

await ready(done.card);
// As tall as its place is for its width, so that it fills it on a phone and on a laptop.
const box = place.getBoundingClientRect();
const wide = Math.min(box.width, box.height * 0.78);
const sky = drawn(done.stars, Math.round((W * box.height) / wide));
place.replaceChildren(sky);
paint(end.querySelector("canvas"), done.card, how, 0.6);

let lit = false;
function finish(event) {
  event.preventDefault();
  if (lit) return;
  lit = true;
  root.style.setProperty("--each", `${Math.round(RUN / Math.max(1, done.stars.length - 1))}ms`);
  root.classList.add("is-lit");
  line.textContent = line.dataset.lit;
  navigator.vibrate?.(12);
  fetch(form.action, { method: "POST", headers: { "X-Requested-With": "fetch" }, keepalive: true }).catch(() => {});
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.dataset.motion === "reduce";
  setTimeout(
    () => {
      root.classList.add("is-done");
      end.hidden = false;
      navigator.vibrate?.([14, 60, 22]);
    },
    still ? 0 : RUN + 900,
  );
}
form.addEventListener("submit", finish);
sky.querySelector(".finish-last").addEventListener("click", finish);

const give = root.querySelector("[data-send]");
if (!shares()) give.querySelector("span").textContent = t("Save the picture");
give.addEventListener("click", async () => {
  give.disabled = true;
  root.querySelector(".finish-said").textContent = await send(whole(done.card, how));
  give.disabled = false;
  told(root.dataset.count, done.card.kind);
});
