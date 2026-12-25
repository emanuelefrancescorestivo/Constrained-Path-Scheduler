// The What's new story's screens (D311): the real app, on the demo's made-up class, in English,
// French, Italian and Spanish, written to src/cps/web/static/news/<lang>/, and the picture a chat
// app shows beside the link to /new (cover.jpg).
//
//   node benchmarks/news_shots.mjs              (Node + Playwright, not a dependency; ffmpeg)
//   LANGS=es SHOTS=week,feed node benchmarks/news_shots.mjs   (only these)
//   GIFT=1 node benchmarks/news_shots.mjs       (only cover-gift.jpg, the page at Christmas, D313)
//
// Like landing_shots.mjs, whose server it starts: an empty store, the app's clock held on a Tuesday
// morning (2026-11-24, 10:40 in Paris), Spark's tours skipped, motion reduced. The Star look, on a
// phone's whole screen (390 x 844) at 1.5 pixels to the point, WebP at 80. `plan` is a new student's
// first run, with the example semester's timetable; `session` answers self-tests until one
// holds for a week; `focus` and `pause` are a session by the fire near its end and a pause by the sea,
// the clock moved on for them once the others are taken (D326). `gift` and `avatar` are of the avatar that
// landing_server.py gives each student, and the looks with a place of their own come last, on Today (D352).
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

const playwright = await import(process.env.PLAYWRIGHT || "playwright");
const { chromium, devices } = playwright.devices ? playwright : playwright.default;

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const OUT = join(ROOT, "src/cps/web/static/news");
const PORT = Number(process.env.PORT || 8766);
const BASE = `http://127.0.0.1:${PORT}`;
const PYTHON = process.env.PYTHON || (process.platform === "win32" ? ".venv\\Scripts\\python" : ".venv/bin/python");
const PHONE = { ...devices["iPhone 13"], viewport: { width: 390, height: 844 }, deviceScaleFactor: 1.5 };
const GIFT = Boolean(process.env.GIFT);
const WANTED = GIFT ? "cover" : process.env.SHOTS;
const only = (name) => !WANTED || WANTED.split(",").includes(name);

const temp = mkdtempSync(join(tmpdir(), "cps-news-"));
const later = join(temp, "later");
writeFileSync(later, "0");
const server = spawn(PYTHON, [join(ROOT, "benchmarks/landing_server.py"), join(temp, "store"), String(PORT)], {
  cwd: ROOT,
  stdio: ["ignore", "pipe", "inherit"],
  env: { ...process.env, CPS_SHOTS_LATER: later, ...(GIFT ? { CPS_SHOTS_AT: "2026-12-24T09:40:00+00:00" } : {}) },
});
const plans = await new Promise((done, fail) => {
  server.on("exit", (code) => fail(new Error(`the server stopped (${code})`)));
  createInterface({ input: server.stdout }).once("line", (line) => done(JSON.parse(line)));
});
for (let i = 0; i < 120; i++) {
  try {
    if ((await fetch(`${BASE}/health`)).ok) break;
  } catch {
    /* not listening yet */
  }
  await new Promise((r) => setTimeout(r, 500));
}

const browser = await chromium.launch();

/** A phone in this language, its page ready to be pictured. */
async function phone(lang, colorScheme = "light") {
  const context = await browser.newContext({ ...PHONE, reducedMotion: "reduce", locale: lang, colorScheme, timezoneId: "Europe/Paris", serviceWorkers: "block" });
  await context.addInitScript(() => {
    try {
      localStorage.setItem("cps:install-dismissed", "1");
    } catch {
      /* private browsing: the card may show */
    }
  });
  const page = await context.newPage();
  page.on("pageerror", (error) => console.log(lang, page.url(), error.message));
  return page;
}

/** Spark's tour and a badge's moment put away, as a student would. */
async function calm(page) {
  await page.waitForTimeout(1200);
  for (const [away, wait] of [["[data-tour-skip]", 300], ["[data-cheer-open]", 2600], ["[data-cheer-close]", 500]]) {
    const button = page.locator(away).first();
    if (await button.isVisible().catch(() => false)) {
      await button.click();
      await page.waitForTimeout(wait);
    }
  }
}

async function take(page, lang, name) {
  const png = join(temp, `${lang}-${name}.png`);
  await page.screenshot({ path: png });
  execFileSync("ffmpeg", ["-loglevel", "error", "-y", "-i", png, "-c:v", "libwebp", "-quality", "80", join(OUT, lang, `${name}.webp`)]);
}

/** Down to an element, its top `gap` pixels under the top of the screen. */
const down = (locator, gap) => locator.evaluate((e, g) => scrollTo(0, e.getBoundingClientRect().top + scrollY - g), gap);
const star = (page) => page.evaluate(() => document.querySelector('button[name="preset"][value="star"]').click());

async function ofAPlan(lang, token) {
  const at = `${BASE}/p/${token}`;
  const page = await phone(lang);
  await page.goto(`${at}/settings/look`);
  await calm(page);
  await Promise.all([page.waitForNavigation(), star(page)]);
  if (only("session") || only("league")) {
    // Past self-tests answered, "Most", until one that the memory holds for a week or more: the
    // answers give the week's league its points too.
    const week = await (await page.request.get(`${at}/calendar.json?start=2026-11-15&days=10`)).json();
    const tests = week.items.filter((i) => i.kind === "study" && i.started && /review/.test(i.session_kind)).reverse();
    for (const test of tests.slice(0, 8)) {
      await page.goto(`${BASE}/s/${token}/${test.id}`);
      await calm(page);
      const most = page.locator('.sess-report button[value="most"]').first();
      if (!(await most.isVisible().catch(() => false))) continue;
      await Promise.all([page.waitForNavigation(), most.click()]);
      await page.waitForTimeout(1500);
      const said = await page.locator(".sess-report").first().innerText();
      if (Number(said.match(/\+(\d+)/)?.[1] || 0) >= 7) break;
    }
    await calm(page);
    await page.evaluate(() => scrollTo(0, 0));
    await page.waitForTimeout(400);
    if (only("session")) await take(page, lang, "session");
  }
  for (const [name, path, to, gap, until] of [
    ["figures", "/play/figures", "", 0, '.draw-card[data-key="dprojection"][data-tap]:not([hidden])'],
    ["words", "/play/gap?course=Algebra%203", "", 0, '.fig-card:not([hidden]) .fig-shown [aria-label*="notes"]'],
    ["gap", "/play/gap", "", 0, '.gap-card:not([hidden]) .gap-prompt:text-matches("Taylor|quotient")'],
    ["quiz", "/play/quiz"],
    ["week", "/week"],
    ["league", "/community", "#league", 66], // under what is new for the student (D331)
    ["feed", "", ".spark-tip", 90],
    ["path", "/courses/0", ".path-exam, #path, [class*=path]", 80],
    ["missed", "/missed", "details[open]", 150],
    ["gift", "/rewards?opened=1", "#gifts", 84],
    ["avatar", "/avatar#av-head-none", "#maker", 78],
  ]) {
    if (!only(name)) continue;
    await page.goto(at + path);
    await calm(page);
    // D327, D345: one of the course's lectures is chosen first, for the drawings of what it is about.
    const lecture = { figures: "orthogonality" }[name];
    if (lecture) await Promise.all([page.waitForNavigation(), page.locator(`.lecture-list a:has-text("${lecture}")`).click()]);
    if (lecture) await calm(page);
    if (name === "missed") {
      // The first course open, and what was missed ticked in it: every other lecture of the last six.
      await page.evaluate(() => {
        const course = document.querySelector("main details");
        course.open = true;
        for (const box of [...course.querySelectorAll('input[type="checkbox"]')].slice(-6).filter((_b, i) => i % 2 === 0)) box.checked = true;
      });
    }
    // A game draws its questions anew at each round: the kind that reads best on its own.
    for (let i = 0; until && i < 20 && !(await page.locator(until).first().isVisible()); i++) await page.reload();
    // Twice: what is under the screen is drawn, and takes its height, only as it is reached.
    for (let i = 0; to && i < 2; i++) {
      await down(page.locator(to).first(), gap);
      await page.waitForTimeout(400);
    }
    await take(page, lang, name);
  }
  await page.context().close();
}

/** Today in the looks with a place of their own (D352): a day's on a phone in light mode, a night's in dark.
    Chosen as a student does, one after another, so it comes after every picture in the Star look. */
async function dressed(lang, token) {
  for (const [name, mode] of [["snow", "light"], ["aurora", "dark"], ["sakura", "light"], ["riviera", "light"]]) {
    if (!only(name)) continue;
    const page = await phone(lang, mode);
    await page.request.post(`${BASE}/p/${token}/palette`, { form: { part: mode, value: name }, maxRedirects: 0 });
    await page.goto(`${BASE}/p/${token}`);
    await calm(page);
    await page.evaluate(() => scrollTo(0, 0));
    await take(page, lang, name);
    await page.context().close();
  }
}

/** A session by the fire ten seconds from its end, then a pause by the sea, with the breath to follow. */
async function studying(tokens) {
  const pages = await Promise.all(tokens.map(async ([lang, token]) => ({ lang, at: `${BASE}/p/${token}`, page: await phone(lang) })));
  const all = (what) => Promise.all(pages.map(what));
  const start = (at, page, scene, rhythm) =>
    page.request.post(`${at}/focus/start`, { form: { course: "Algebra 3", goal: "45", rhythm_set: "1", rhythm, scene, sound: "off" }, maxRedirects: 0 });
  await all(({ at, page }) => start(at, page, "fire", "0"));
  writeFileSync(later, String(44 * 60 + 50));
  await all(async ({ lang, at, page }) => {
    await page.goto(`${at}/focus`);
    await calm(page);
    if (only("focus")) await take(page, lang, "focus");
    await page.request.post(`${at}/focus/cancel`, { maxRedirects: 0 });
    await start(at, page, "sea", "25");
  });
  writeFileSync(later, String(55 * 60));
  await all(async ({ lang, at, page }) => {
    await page.request.post(`${at}/focus/pause`, { maxRedirects: 0 });
    await page.goto(`${at}/focus`);
    await calm(page);
    for (let i = 0; i < 8 && !(await page.locator('.pause-rest:not(.is-off)[data-rest="breathe"]').count()); i++) await page.locator("#pause-other").click();
    await page.waitForTimeout(400);
    if (only("pause")) await take(page, lang, "pause");
    await page.context().close();
  });
}

async function ofANewStudent(lang) {
  const page = await phone(lang);
  await page.goto(`${BASE}/?lang=${lang}`);
  await page.fill("form.signup input[name=email]", `new-${lang}@example.org`);
  await page.fill("form.signup input[name=password]", "a long walk through the app");
  await Promise.all([page.waitForURL(/made=/), page.click("form.signup button[type=submit]")]);
  await page.waitForTimeout(600);
  await Promise.all([page.waitForURL(/settings/), page.setInputFiles("#file", join(ROOT, "examples/sample-semester.ics"))]);
  await Promise.all([page.waitForURL(/start\/plan/), page.click(".run-go button")]);
  const plan = `${BASE}/p/${new URL(page.url()).pathname.split("/")[2]}`;
  await page.goto(`${plan}/settings/look`);
  await Promise.all([page.waitForNavigation(), star(page)]);
  await page.goto(`${plan}/start/plan`);
  await page.waitForTimeout(900);
  await take(page, lang, "plan");
  await page.context().close();
}

/** The link's picture: the page's own door on a wide, short screen. */
async function cover(lang) {
  const context = await browser.newContext({ viewport: { width: 1200, height: 630 }, reducedMotion: "reduce", locale: lang, colorScheme: "light" });
  const page = await context.newPage();
  await page.goto(`${BASE}/new?lang=${lang}`, { waitUntil: "networkidle" });
  if (GIFT) await page.click("[data-gift]");
  if (GIFT) await page.waitForTimeout(1200);
  await page.evaluate(() => {
    const door = document.querySelector(".ns-door");
    Object.assign(door.style, { position: "fixed", inset: "0", zIndex: "99", margin: "0", borderRadius: "0", padding: "0 72px" });
    // A chat shows it small: the drawing and the words fill it, without the line that asks for a tap.
    door.querySelector(".fire-say")?.setAttribute("hidden", "");
    if (door.querySelector(".gift-stage")) door.querySelector(".ns-show").style.scale = "1.55";
    door.querySelector("h1").style.fontSize = "76px";
    for (const small of door.querySelectorAll(".ns-words > p:not(.ns-go)")) small.style.fontSize = "24px";
  });
  await page.waitForTimeout(500);
  await page.screenshot({ path: join(OUT, lang, GIFT ? "cover-gift.jpg" : "cover.jpg"), type: "jpeg", quality: 84 });
  await context.close();
}

try {
  const langs = Object.keys(plans).filter((l) => !process.env.LANGS || process.env.LANGS.split(",").includes(l));
  await Promise.all(langs.map(async (lang) => {
    mkdirSync(join(OUT, lang), { recursive: true });
    await Promise.all([!GIFT && ofAPlan(lang, plans[lang]["2"]), only("plan") && ofANewStudent(lang), only("cover") && cover(lang)]);
    console.log(lang, "done");
  }));
  if (only("focus") || only("pause")) await studying(langs.map((lang) => [lang, plans[lang]["2"]]));
  if (!GIFT) await Promise.all(langs.map((lang) => dressed(lang, plans[lang]["2"])));
} finally {
  await browser.close();
  server.kill();
  rmSync(temp, { recursive: true, force: true, maxRetries: 5 });
}
