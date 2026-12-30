// The browser extension's pictures for the Chrome Web Store (DECISIONS.md D321), written to extension/store/:
// the calm page a paused site gives way to, the session beside it, and the small tile of the listing.
//
// Not part of the Python tests: it needs Node.js and Playwright with Chromium, and a running `cps demo`. It
// loads the extension, starts a session on the demo's plan and stops it without saving.
//
//   TOKEN=<alex's token> node benchmarks/extension_shots.mjs      # BASE, PLAYWRIGHT as in page_cost.mjs
import { mkdirSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const { chromium } = await import(process.env.PLAYWRIGHT || "playwright");
const BASE = process.env.BASE || "http://127.0.0.1:8000"; // the extension's own list has no other port-less host
const TOKEN = process.env.TOKEN;
if (!TOKEN) throw new Error("TOKEN: a plan's token, e.g. @alex's from the demo's showcase.json");
const EXT = resolve(dirname(fileURLToPath(import.meta.url)), "../extension");
const OUT = join(EXT, "store");
mkdirSync(OUT, { recursive: true });
const plan = `${BASE}/p/${TOKEN}`;
const home = mkdtempSync(join(tmpdir(), "cps-extension-"));
const browser = await chromium.launchPersistentContext(home, {
  channel: "chromium",
  headless: true,
  viewport: { width: 1280, height: 800 },
  locale: "en",
  args: [`--disable-extensions-except=${EXT}`, `--load-extension=${EXT}`, "--lang=en"],
});
const take = (page, name) => page.screenshot({ path: join(OUT, `${name}.jpg`), type: "jpeg", quality: 88 });
try {
  if (!browser.serviceWorkers().length) await browser.waitForEvent("serviceworker");
  const page = await browser.newPage();
  await page.request.post(`${plan}/focus/cancel`);
  await page.goto(`${plan}/focus`);
  await page.click('.place-tile:has(input[value="sea"])');
  await page.click('.pill:has(input[name="sound"][value="off"])');
  await page.click(".focus-go");
  await page.waitForSelector("main.live");
  await page.locator("[data-arrive-start]").click({ timeout: 2000 }).catch(() => {}); // what comes before the timer (D377)
  await page.waitForTimeout(2000);
  await take(page, "2-session");
  const paused = await browser.newPage();
  await paused.goto("https://www.instagram.com/").catch(() => {});
  await paused.waitForSelector("#until:not([hidden])");
  await take(paused, "1-paused");
  await page.request.post(`${plan}/focus/cancel`);
  const tile = await browser.newPage();
  await tile.setViewportSize({ width: 440, height: 280 });
  const file = (name, type) => `data:image/${type};base64,${readFileSync(join(EXT, name)).toString("base64")}`;
  await tile.setContent(`<style>body{margin:0;height:280px;display:grid;place-content:center;justify-items:center;gap:14px;color:#fff;
    background:linear-gradient(rgb(6 8 20/20%),rgb(6 8 20/50%)),url(${file("sea.webp", "webp")}) center/cover;font:700 30px/1.1 system-ui}
    img{width:76px;border-radius:18px}</style><img src="${file("icons/icon-128.png", "png")}">Repetita: Focus`);
  await tile.waitForTimeout(300);
  await take(tile, "tile-440x280");
} finally {
  await browser.close();
  rmSync(home, { recursive: true, force: true });
}
