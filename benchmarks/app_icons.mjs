// The app's installed icons (DECISIONS.md D74, D339), src/cps/web/static/icons/*.png: the drawings of cps.web.icon,
// white, graphite and in the app's twelve colours, by day and by night, made into PNGs by Chromium at the sizes an
// iPhone, Android and a computer take. Draws the ones that are missing or whose drawing has changed, and says in
// tests/app_icons.json which drawing each was made from: tests/test_icon.py fails when a drawing has moved on without
// its picture.
//
//   node benchmarks/app_icons.mjs            # PYTHON: the interpreter with cps installed, the venv's unless said
//
// Each is drawn at four times its size and brought down: the browser's own grain in a tile's shades goes, and with it
// two fifths of the file (rose at 512 px: 92 KB for 143). 256 colours would halve that again, and show: rings around
// the gold light, its shine gone.
//
// Not part of the Python tests: it needs Node.js, Playwright with Chromium (PLAYWRIGHT: the module's path if it is not
// installed where Node finds it) and Pillow, which the app extra brings.

import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const icons = join(root, "src", "cps", "web", "static", "icons");
const record = join(root, "tests", "app_icons.json");
const venv = join(root, ".venv", ...(process.platform === "win32" ? ["Scripts", "python.exe"] : ["bin", "python"]));
const python = process.env.PYTHON || (existsSync(venv) ? venv : "python");
const { chromium } = await import(process.env.PLAYWRIGHT || "playwright");
const ask = (code, input) => execFileSync(python, ["-c", code], { cwd: root, input, maxBuffer: 1 << 26 });

const pictures = JSON.parse(ask("import json; from cps.web import icon; print(json.dumps(icon.pictures()))"));
const SMALLER = `
import io, sys
from PIL import Image
big = Image.open(io.BytesIO(sys.stdin.buffer.read()))
small = big.resize((big.width // 4, big.height // 4), Image.Resampling.BOX)
small.save(sys.stdout.buffer, "PNG", optimize=True)`;

const before = existsSync(record) ? JSON.parse(readFileSync(record, "utf8")) : {};
const made = {};
let drawn = 0;
let weight = 0;
const browser = await chromium.launch();
const page = await browser.newPage({ deviceScaleFactor: 4 });
for (const [name, [side, drawing]] of Object.entries(pictures)) {
  made[name] = createHash("sha256").update(drawing).digest("hex").slice(0, 16);
  if (before[name] !== made[name] || !existsSync(join(icons, name))) {
    await page.setViewportSize({ width: side, height: side });
    await page.setContent(`<style>body { margin: 0 } svg { display: block; width: ${side}px; height: ${side}px }</style>${drawing}`);
    writeFileSync(join(icons, name), ask(SMALLER, await page.screenshot({ omitBackground: true })));
    drawn += 1;
  }
  weight += readFileSync(join(icons, name)).length;
}
await browser.close();
writeFileSync(record, `${JSON.stringify(made, null, 1)}\n`);
console.log(`${drawn} drawn, ${Object.keys(made).length} in all, ${(weight / 1024).toFixed(0)} KB`);
