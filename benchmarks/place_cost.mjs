// What a focus session's place costs a device while it moves (DECISIONS.md D320, after D93's page_cost.mjs):
// the whole browser's CPU, as a share of one core, on a running session's page at phone size, for each place in
// the minute after a tap, when it is drawn 30 times a second; and, for the one that costs most, once nobody has
// touched the page for a minute, when it is drawn 10 times and less sharply. Headless Chromium draws without a
// graphics chip, so the painting is all on the CPU: a phone or a laptop with one should pay less.
//
// Not part of the Python tests: it needs Node.js and Playwright with Chromium, a running `cps demo`, and Linux
// (it reads /proc). It starts a session on the demo's plan and stops it without saving.
//
//   TOKEN=<alex's token> node benchmarks/place_cost.mjs          # BASE, PLAYWRIGHT as in page_cost.mjs; two minutes

import fs from "node:fs";

const { chromium } = await import(process.env.PLAYWRIGHT || "playwright");
const BASE = process.env.BASE || "http://localhost:8000";
const TOKEN = process.env.TOKEN;
if (!TOKEN) throw new Error("TOKEN: a plan's token, e.g. @alex's from the demo's showcase.json");
const PLACES = ["sea", "rain", "fire", "forest", "stars", "cafe", "library"];
const HZ = 100; // clock ticks a second in /proc/<pid>/stat

function cpuTicks() {
  let ticks = 0;
  for (const pid of fs.readdirSync("/proc").filter((p) => /^\d+$/.test(p))) {
    try {
      if (!/chrom/i.test(fs.readFileSync(`/proc/${pid}/cmdline`, "utf8"))) continue;
      const fields = fs.readFileSync(`/proc/${pid}/stat`, "utf8").split(") ")[1].split(" ");
      ticks += Number(fields[11]) + Number(fields[12]); // user and system time
    } catch {
      /* the process ended while read */
    }
  }
  return ticks;
}

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, serviceWorkers: "block" });
const page = await context.newPage();
const plan = `${BASE}/p/${TOKEN}`;
const share = async (seconds) => {
  const before = cpuTicks();
  await page.waitForTimeout(seconds * 1000);
  return Math.round(((cpuTicks() - before) / HZ / seconds) * 100);
};
const open = async (place) => {
  await context.request.post(`${plan}/focus/cancel`);
  await context.request.post(`${plan}/focus/start`, { form: { course: "Algebra 3", goal: "45", ritual: "never", scene: place, sound: "off" } });
  await page.goto(`${plan}/focus`, { waitUntil: "load" });
  await page.waitForTimeout(2000);
};
const lively = {};
for (const place of PLACES) {
  await open(place);
  lively[place] = await share(5);
}
const [most] = Object.entries(lively).sort((a, b) => b[1] - a[1])[0];
await open(most);
await page.waitForTimeout(60_000);
const calm = await share(8);
await context.request.post(`${plan}/focus/cancel`);
await browser.close();
console.table(Object.fromEntries(Object.entries(lively).map(([place, cpu]) => [place, { "of a core, at 30 a second": `${cpu}%` }])));
console.log(`${most}, untouched for a minute, at 10 a second: ${calm}%`);
