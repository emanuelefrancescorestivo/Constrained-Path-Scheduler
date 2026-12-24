// The pictures of the focus page's places (DECISIONS.md D320), drawn by the page's own scenes (places.js) in Chromium:
// for each place the postcard at each of its four moments (none seen yet, then one, two and all three), and the small
// square it is chosen by. The app shows them where nothing needs to move: the choice before a session, its postcard at
// the end, in the diary and in the album. Run when a scene changes:
//
//   node benchmarks/place_pictures.mjs        # writes src/cps/web/static/places/*.webp, and says how heavy each is
//
// Not part of the Python tests: it needs Node.js and Playwright with Chromium (PLAYWRIGHT: the module's path if it is not
// installed where Node finds it).

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const statics = join(here, "..", "src", "cps", "web", "static");
const { chromium } = await import(process.env.PLAYWRIGHT || "playwright");

// The square each place is chosen by: how far through, and from where down the upright picture it is cut.
const SQUARE = { sea: [0.2, 300], rain: [0.75, 20], fire: [0.7, 380], forest: [0.72, 330], stars: [1, 330], cafe: [0.7, 260], library: [1, 400] };

const browser = await chromium.launch();
const page = await browser.newPage();
await page.addScriptTag({ type: "module", content: `${readFileSync(join(statics, "places.js"), "utf8")}\nwindow.PLACES = PLACES;\nwindow.printed = print;` });
await page.waitForFunction(() => window.printed);

const postcard = (key, seen) =>
  page.evaluate(([key, seen]) => window.printed(key, seen, 624).toDataURL("image/webp", 0.8).split(",")[1], [key, seen]);
const square = (key, p, cut) =>
  page.evaluate(
    ([key, p, cut]) => {
      const [whole, out] = [390, 192].map((width) => Object.assign(document.createElement("canvas"), { width, height: width }));
      whole.height = 844;
      window.PLACES[key](390, 844)(whole.getContext("2d"), 12, p);
      const c = out.getContext("2d");
      c.imageSmoothingQuality = "high";
      c.drawImage(whole, 0, cut, 390, 390, 0, 0, 192, 192);
      return out.toDataURL("image/webp", 0.8).split(",")[1];
    },
    [key, p, cut],
  );

mkdirSync(join(statics, "places"), { recursive: true });
let total = 0;
const keep = (name, data) => {
  const bytes = Buffer.from(data, "base64");
  total += bytes.length;
  writeFileSync(join(statics, "places", name), bytes);
  return `${name} ${(bytes.length / 1024).toFixed(1)} KB`;
};
for (const [key, [p, cut]] of Object.entries(SQUARE)) {
  const said = [keep(`${key}.webp`, await square(key, p, cut))];
  for (const seen of [0, 1, 2, 3]) said.push(keep(`${key}-${seen}.webp`, await postcard(key, seen)));
  console.log(said.join("  "));
}
console.log(`total ${(total / 1024).toFixed(0)} KB`);
await browser.close();
