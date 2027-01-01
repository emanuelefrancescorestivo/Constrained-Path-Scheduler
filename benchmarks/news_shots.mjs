// The What's new story's screens (D311, D400): the real app, on the demo's made-up class, in English,
// French, Italian and Spanish, written to src/cps/web/static/news/<lang>/, and the picture a chat
// app shows beside the link to /new (cover.jpg) and to the year's own page (cover-year.jpg).
//
//   node benchmarks/news_shots.mjs              (Node + Playwright, not a dependency; ffmpeg)
//   LANGS=es SHOTS=day,look node benchmarks/news_shots.mjs   (only these; `look` and `is` are all of theirs)
//   OLD=<folder> node benchmarks/news_shots.mjs (the app as it was too, was-*.webp: a checkout of its first week online,
//                                                `git worktree add --detach <folder> 55e8760`)
//   SEASON=gift node benchmarks/news_shots.mjs  (only cover-gift.jpg, the page in December, D313; SEASON=year: cover-year.jpg)
//
// Each picture is taken once from benchmarks/landing_server.py's students, the clock held as for the front page's; the
// cards of a semester that is over (D395) are drawn by their own page for benchmarks/story_server.py's student. A phone's
// whole screen (390 x 844) at 1.5 pixels to the point, WebP at 80. The pages as they are wear the look a new plan begins
// with (D378), as the ones they were wear the look it began with then.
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
const PYTHON = process.env.PYTHON || (process.platform === "win32" ? ".venv\\Scripts\\python" : ".venv/bin/python");
const PHONE = { ...devices["iPhone 13"], viewport: { width: 390, height: 844 }, deviceScaleFactor: 1.5 };
const SEASON = process.env.SEASON; // "gift" or "year": the door of that season alone
const AT = { gift: "2026-12-24T09:40:00+00:00", year: "2026-12-31T09:40:00+00:00" }[SEASON];
const WANTED = SEASON ? "cover" : process.env.SHOTS;
const only = (...names) => !WANTED || WANTED.split(",").some((one) => names.some((name) => name === one || name.startsWith(`${one}-`)));
const LANGS = (process.env.LANGS || "en,fr,it,es").split(",");
const LIGHT = ["cafe", "sakura", "riviera", "matcha", "snow"]; // news.DRESSES, by day and by night
const DARK = ["starnight", "aurora"];

const temp = mkdtempSync(join(tmpdir(), "cps-news-"));
const later = join(temp, "later");
writeFileSync(later, "0");
const servers = [];

/** One of the servers of made-up students, once it answers: its address, and the line it says of their plans. */
async function serve(script, port, root = ROOT) {
  const server = spawn(PYTHON, [join(root, "benchmarks", script), join(temp, `store-${port}`), String(port)], {
    cwd: ROOT,
    stdio: ["ignore", "pipe", "inherit"],
    env: { ...process.env, PYTHONPATH: join(root, "src"), CPS_SHOTS_LATER: later, ...(AT ? { CPS_SHOTS_AT: AT } : {}) },
  });
  servers.push(server);
  const plans = await new Promise((done, fail) => {
    server.on("exit", (code) => fail(new Error(`${script} stopped (${code})`)));
    createInterface({ input: server.stdout }).once("line", (line) => done(JSON.parse(line)));
  });
  const base = `http://127.0.0.1:${port}`;
  for (let i = 0; i < 240; i++) {
    try {
      if ((await fetch(`${base}/health`)).ok) break;
    } catch {
      /* not listening yet */
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  return { base, plans };
}

let browser;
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

function kept(png, lang, name, ...how) {
  execFileSync("ffmpeg", ["-loglevel", "error", "-y", "-i", png, ...how, "-c:v", "libwebp", "-quality", "80", join(OUT, lang, `${name}.webp`)]);
}
async function take(page, lang, name) {
  const png = join(temp, `${lang}-${name}.png`);
  await page.screenshot({ path: png });
  kept(png, lang, name);
}

/** A page as one opens it, not as the last of this script's pages led there: the arrow back says where one came from
    (AUDIT 337). */
async function open(page, url) {
  if (page.url().startsWith("http")) await page.evaluate(() => sessionStorage.clear());
  await page.goto(url);
  await calm(page);
}

/** Down to an element, its top `gap` pixels under the top of the screen. */
const down = (locator, gap) => locator.evaluate((e, g) => scrollTo(0, e.getBoundingClientRect().top + scrollY - g), gap);
const wear = (page, at, part, value) => page.request.post(`${at}/palette`, { form: { part, value }, maxRedirects: 0 });

// The pages shown as they were and as they are (news.SCREENS), and what is brought to the top of each.
// With an address of its own for the page as it was, where it stood elsewhere, and what is brought to the top.
const PAGES = [["today", ""], ["map", "/sky"], ["course", "/courses/0"], ["you", "/you"], ["league", "/community", "#league"], ["badges", "/you?more=1", "#badges", "/progress?more=1"], ["week", "/week"]];

async function pages(lang, at, which) {
  const page = await phone(lang);
  if (which === "is") await wear(page, at, "light", "neurons");
  for (const [name, path, to, before] of PAGES) {
    if (!only(`${which}-${name}`)) continue;
    await open(page, at + (which === "was" ? before || path : path));
    await page.evaluate(() => scrollTo(0, 0));
    // Twice: what is under the screen is drawn, and takes its height, only as it is reached.
    for (let i = 0; to && i < 2; i++) {
      await down(page.locator(to).first(), 66);
      await page.waitForTimeout(300);
    }
    await page.waitForTimeout(300);
    await take(page, lang, `${which}-${name}`);
  }
  await page.context().close();
}

/** The chapters' screens, in the same look by night: its violet and gold are the page's own (AUDIT 348). */
async function chapters(lang, at) {
  const page = await phone(lang, "dark");
  await wear(page, at, "dark", "neuronsnight");
  for (const [name, path, to, gap, until] of [
    ["figures", "/play/figures", "", 0, '.draw-card[data-key="dprojection"][data-tap]:not([hidden])'],
    ["day", "/play/day"],
    ["today", ""],
    ["league", "/community", "#league", 66], // under what is new for the student (D331)
    ["path", "/courses/0", ".path-exam, #path, [class*=path]", 80],
  ]) {
    if (!only(name)) continue;
    await open(page, at + path);
    // D327, D345: one of the course's lectures is chosen first, for the drawings of what it is about.
    const lecture = { figures: "orthogonality" }[name];
    if (lecture) await Promise.all([page.waitForNavigation(), page.locator(`.lecture-list a:has-text("${lecture}")`).click()]);
    if (lecture) await calm(page);
    // A game draws its questions anew at each round: the kind that reads best on its own.
    for (let i = 0; until && i < 20 && !(await page.locator(until).first().isVisible()); i++) await page.reload();
    if (name === "path") await page.evaluate(() => document.querySelectorAll("main details").forEach((d) => { if (d.querySelector(".path-exam, #path")) d.open = true; }));
    // Twice: what is under the screen is drawn, and takes its height, only as it is reached.
    for (let i = 0; to && i < 2; i++) {
      await down(page.locator(to).first(), gap);
      await page.waitForTimeout(400);
    }
    await take(page, lang, name);
  }
  if (only("paper") || only("marks")) {
    await open(page, `${at}/play/exam`);
    await page.locator('input[name="course"][value="Algebra 3"]').check({ force: true });
    await Promise.all([page.waitForURL(/paper/), page.locator("[data-mock-ask] button[type=submit]").click()]);
    await calm(page);
    // What a student would write, each under its own question: the paper has them in any order.
    for (const [asked, answer] of [
      ["nullity", "dim ker f + dim im f = 5, kernel and image. The map is onto, so the image has dimension 3."],
      ["injective", "If f(u) = f(v) then f(u - v) = 0: the difference is in the kernel."],
      ["basis changes", "It becomes the inverse of P, times A, times P. The determinant stays."],
    ]) {
      const mine = page.locator(".mock-q", { hasText: asked }).locator("textarea");
      if (await mine.count()) await mine.fill(answer);
    }
    await page.evaluate(() => { document.activeElement.blur(); scrollTo(0, 0); });
    await page.waitForTimeout(300);
    if (only("paper")) await take(page, lang, "paper");
    await Promise.all([page.waitForURL(/done/), page.locator('main form[action$="/done"] button[type=submit]').last().click()]);
    await calm(page);
    await page.evaluate(() => scrollTo(0, 0));
    if (only("marks")) await take(page, lang, "marks");
  }
  await page.context().close();
}

/** Today in the looks with a place of their own, a day's on a phone in light mode, a night's in dark; one after another,
    since a plan wears one. */
async function dressed(lang, at) {
  for (const [mode, looks] of [["light", LIGHT], ["dark", DARK]]) {
    for (const look of looks) {
      if (!only(`look-${look}`)) continue;
      const page = await phone(lang, mode);
      await wear(page, at, mode, look);
      await page.goto(at);
      await calm(page);
      await page.evaluate(() => scrollTo(0, 0));
      await take(page, lang, `look-${look}`);
      await page.context().close();
    }
  }
}

/** A session by the fire ten seconds from its end: the clock is the server's, so in every language at once. */
async function studying(plans) {
  const each = await Promise.all(LANGS.map(async (lang) => ({ lang, at: plans(lang), page: await phone(lang) })));
  await Promise.all(each.map(({ at, page }) =>
    page.request.post(`${at}/focus/start`, { form: { course: "Algebra 3", goal: "45", ritual: "never", rhythm_set: "1", rhythm: "0", scene: "fire", sound: "off" }, maxRedirects: 0 })));
  writeFileSync(later, String(44 * 60 + 50));
  await Promise.all(each.map(async ({ lang, at, page }) => {
    await page.goto(`${at}/focus`);
    await calm(page);
    await take(page, lang, "focus");
    await page.request.post(`${at}/focus/cancel`, { maxRedirects: 0 });
    await page.context().close();
  }));
  writeFileSync(later, "0");
}

async function ofANewStudent(lang, base) {
  const page = await phone(lang, "dark");
  await page.goto(`${base}/start?lang=${lang}`);
  await page.waitForTimeout(600);
  await Promise.all([page.waitForURL(/settings/), page.setInputFiles("#file", join(ROOT, "examples/sample-semester.ics"))]);
  await Promise.all([page.waitForURL(/start\/plan/), page.click(".run-go button")]);
  await page.waitForTimeout(900);
  await take(page, lang, "plan");
  await page.context().close();
}

/** The cards of a semester that is over, as the student's phone draws them, one language after another. */
async function cards({ base, plans: token }) {
  const at = `${base}/p/${token}`;
  for (const lang of LANGS) {
    const page = await phone(lang);
    await page.request.post(`${at}/language`, { form: { lang }, maxRedirects: 0 });
    await page.goto(`${at}/story`);
    const theorem = await page.locator('a[href*="/story/theorem"]').last().getAttribute("href");
    for (const [name, path] of [["theorem", base + theorem], ["atlas", (base + theorem).replace("theorem", "atlas")], ["sky", `${at}/story/sky`], ["plate", `${at}/story/plate`]]) {
      if (!only(`card-${name}`)) continue;
      await page.goto(path);
      await page.locator("[data-story-card] canvas").waitFor();
      await page.waitForTimeout(900);
      const drawn = await page.locator("[data-story-card] canvas").evaluate((canvas) => canvas.toDataURL("image/png"));
      const png = join(temp, `${lang}-${name}.png`);
      writeFileSync(png, Buffer.from(drawn.split(",")[1], "base64"));
      kept(png, lang, `card-${name}`, "-vf", "scale=540:-1:flags=lanczos");
    }
    await page.context().close();
  }
}

/** The link's picture: the page's own door on a wide, short screen, its words and its sky large enough for a chat. */
async function cover(lang, base) {
  const context = await browser.newContext({ viewport: { width: 1200, height: 630 }, reducedMotion: "reduce", locale: lang, colorScheme: "light", bypassCSP: true });
  const page = await context.newPage();
  await page.goto(`${base}/new?lang=${lang}`, { waitUntil: "networkidle" });
  if (SEASON === "gift") await page.click("[data-gift]");
  if (SEASON === "gift") await page.waitForTimeout(1200);
  await page.addStyleTag({ content: `
    .topbar, .nw-door .nw-words p, .nw-door .fire-say { display: none !important; } main.site.ns, body { overflow: hidden; }
    .nw-door { position: fixed !important; inset: 0; z-index: 99; min-height: 0 !important; margin: 0; padding: 30px 48px 0 !important; gap: 20px !important; background: linear-gradient(180deg, #060a20, #121b56 70%, #2b2a70); }
    .nw-door h1 { font-size: 80px !important; } .nw-door .nw-year { width: 640px; } .nw-door .nw-fan { height: 250px; } .nw-door .ns-show { zoom: 1.2; }
    .nw-door:not(:has(.nw-year)) { padding-top: 70px !important; } .nw-door:not(:has(.nw-year)) .nw-fan { height: 370px; }` });
  await page.evaluate(() => {
    const title = document.querySelector(".nw-door:has(.nw-year) h1");
    for (let size = 80; title && title.offsetHeight > size * 1.6; size -= 2) title.style.setProperty("font-size", `${size}px`, "important"); // on one line
  });
  await page.waitForTimeout(500);
  await page.screenshot({ path: join(OUT, lang, SEASON ? `cover-${SEASON}.jpg` : "cover.jpg"), type: "jpeg", quality: 84 });
  await context.close();
}

try {
  const story = !SEASON && only("card-theorem", "card-atlas", "card-sky", "card-plate");
  const [world, over, old] = await Promise.all([
    serve("landing_server.py", PORT),
    story && serve("story_server.py", PORT + 1),
    process.env.OLD && !SEASON && serve("landing_server.py", PORT + 2, resolve(process.env.OLD)),
  ]);
  browser = await chromium.launch();
  const plan = (lang, { base, plans } = world) => `${base}/p/${plans[lang]["2"]}`;
  for (const lang of LANGS) mkdirSync(join(OUT, lang), { recursive: true });
  // Two languages at a time: a laptop draws them faster than four at once.
  const inPairs = async (what) => {
    for (let i = 0; i < LANGS.length; i += 2) await Promise.all(LANGS.slice(i, i + 2).map(what));
  };
  if (!SEASON) {
    await Promise.all([
      inPairs(async (lang) => {
        await Promise.all([pages(lang, plan(lang), "is"), only("plan") && ofANewStudent(lang, world.base)]);
        await chapters(lang, plan(lang));
        await dressed(lang, plan(lang));
        console.log(lang, "done");
      }),
      over && cards(over),
      old && inPairs((lang) => pages(lang, plan(lang, old), "was")),
    ]);
    if (only("focus")) await studying(plan);
  }
  if (only("cover")) await inPairs((lang) => cover(lang, world.base));
} finally {
  await browser?.close();
  for (const server of servers) server.kill();
  rmSync(temp, { recursive: true, force: true, maxRetries: 5 });
}
