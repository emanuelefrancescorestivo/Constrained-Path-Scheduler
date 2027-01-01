// The front page's screenshots (D188): the real app, on the demo's made-up class, in
// English, French, Italian and Spanish (D201), written to src/cps/web/static/landing/<lang>/.
//
//   node benchmarks/landing_shots.mjs            (Node + Playwright, not a dependency)
//   LANGS=es node benchmarks/landing_shots.mjs   (only these languages' pictures)
//   SHOTS=today-phone node benchmarks/landing_shots.mjs   (only these pictures)
//   SHOTS=link node benchmarks/landing_shots.mjs   (only link.jpg, below)
//   SHOTS=alive node benchmarks/landing_shots.mjs   (only the screens the page's phone goes through, D366; ffmpeg)
//   SHOTS=alive ONLY=focus node benchmarks/landing_shots.mjs   (one of them)
//
// It starts benchmarks/landing_server.py on an empty store with the app's clock held
// on a Tuesday morning (2026-11-24, 10:40 in Paris), so the pictures are the same
// whenever they are taken, waits for its students, and takes each screen as a student
// sees it: Spark's tours skipped and a badge's moment closed as a student would, the card
// offering to install the app put away, motion reduced so nothing is caught half way; each in
// light and in dark, the page showing the one the reader's device asks for. A phone's whole screen (an iPhone 13's, 390 × 844, since D205) at 1.5
// pixels to the point. JPEG at 78: what the page shows is a picture of the app, not
// its text, which stays on the page itself.
//
// `link` is the picture a chat app shows beside the address of the front page and of the first question
// (AUDIT 308): three exams typed on the real page, and the plan they make. 1200 × 630, the shape a chat gives
// the whole width of the message to; seen there at a quarter of its size, so nothing small has to be read.
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

const playwright = await import(process.env.PLAYWRIGHT || "playwright");
const { chromium, devices } = playwright.devices ? playwright : playwright.default;

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const OUT = join(ROOT, "src/cps/web/static/landing");
const PORT = Number(process.env.PORT || 8765);
const BASE = `http://127.0.0.1:${PORT}`;
const PYTHON = process.env.PYTHON || (process.platform === "win32" ? ".venv\\Scripts\\python" : ".venv/bin/python");

const wanted = (name) => !process.env.SHOTS || process.env.SHOTS.split(",").includes(name);
// Each picture: its name, the screen it is taken on, and the page of whose plan
// ("2" the second year's, "1" the first year's).
const SHOTS = [
  ["today-phone", "phone", "2", ""],
].filter(([name]) => wanted(name));
const SCREENS = {
  // D205: the whole screen, as the installed app fills it (the owner: "the phone can be taller").
  phone: { ...devices["iPhone 13"], viewport: { width: 390, height: 844 }, deviceScaleFactor: 1.5 },
};

const EXAMS = {
  en: ["Statistics", "Algebra", "Physics"],
  fr: ["Statistiques", "Algèbre", "Physique"],
  it: ["Statistica", "Algebra", "Fisica"],
  es: ["Estadística", "Álgebra", "Física"],
};
const EXAM_DAYS = ["2026-12-04", "2026-12-08", "2026-12-11"];

// What a session is for and its steps, the first one done (D416).
const STEPS = {
  en: ["Exercise sheet 7", "Read the two definitions", "Exercises 1 to 4", "Check with the solutions"],
  fr: ["Feuille d'exercices 7", "Relire les deux définitions", "Exercices 1 à 4", "Comparer au corrigé"],
  it: ["Foglio di esercizi 7", "Rileggere le due definizioni", "Esercizi da 1 a 4", "Confrontare con le soluzioni"],
  es: ["Hoja de ejercicios 7", "Releer las dos definiciones", "Ejercicios 1 a 4", "Comparar con las soluciones"],
};

const store = mkdtempSync(join(tmpdir(), "cps-landing-"));
const beside = mkdtempSync(join(tmpdir(), "cps-clock-")); // the store has to begin empty
const later = join(beside, "later"); // by how many seconds the server's clock has moved on: for a session under way
writeFileSync(later, "0");
const server = spawn(PYTHON, [join(ROOT, "benchmarks/landing_server.py"), store, String(PORT)], {
  cwd: ROOT,
  stdio: ["ignore", "pipe", "inherit"],
  env: { ...process.env, CPS_SHOTS_LOOK: "neurons", CPS_SHOTS_CLOCK: later }, // D365: the look the front page wears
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

// D366: the screens the front page's phone goes through, each as a student finds it. A lecture's pictures are
// those of a lecture of the plan; the focus session is one under way by the sea, the same by day and by night.
const ALIVE = {
  week: async (page, at) => page.goto(`${at}/week`),
  session: async (page, at) => {
    const week = await (await page.request.get(`${at}/calendar.json?start=2026-11-24&days=5`)).json();
    const next = week.items.find((i) => i.kind === "study" && /review/.test(i.session_kind));
    await page.goto(`${at.replace("/p/", "/s/")}/${next.id}`);
  },
  game: async (page, at) => {
    await page.goto(`${at}/play/figures`);
    await calm(page);
    await Promise.all([page.waitForNavigation(), page.locator('.lecture-list a:has-text("orthogonality")').click()]);
    const wanted = '.draw-card[data-key="dprojection"]:not([hidden])';
    for (let i = 0; i < 20 && !(await page.locator(wanted).first().isVisible()); i++) await page.reload();
  },
  league: async (page, at) => {
    await page.goto(`${at}/community`);
    await calm(page);
    for (let i = 0; i < 2; i++) {
      await page.locator("#league").first().evaluate((e) => scrollTo(0, e.getBoundingClientRect().top + scrollY - 66));
      await page.waitForTimeout(400);
    }
  },
  focus: async (page, at, lang) => {
    const [aim, ...steps] = STEPS[lang];
    const post = (path, form) => page.request.post(`${at}/focus/${path}`, { form, maxRedirects: 0 });
    await post("start", { course: "Algebra 3", goal: "45", aim, ritual: "never", rhythm_set: "1", rhythm: "0", scene: "sea", sound: "lofi" });
    for (const step of steps) await post("step", { step });
    await post("step/0", { done: "1" });
    writeFileSync(later, String(25 * 60 + 8));
    await page.goto(`${at}/focus`);
    await page.locator("#live-sound").click();
  },
};

/** What a first opening shows once put away as a student would: Spark's tour, then a badge's moment. */
async function calm(page) {
  await page.waitForTimeout(700);
  for (const [away, wait] of [["[data-tour-skip]", 500], ["[data-cheer-open]", 2600], ["[data-cheer-close]", 500]]) {
    const button = page.locator(away).first();
    if (await button.isVisible().catch(() => false)) {
      await button.click();
      await page.waitForTimeout(wait);
    }
  }
}

async function alive(lang, token) {
  const at = `${BASE}/p/${token}`;
  for (const [name, go] of Object.entries(ALIVE).filter(([n]) => !process.env.ONLY || process.env.ONLY === n)) {
    for (const scheme of name === "focus" ? ["light"] : ["light", "dark"]) {
      const context = await browser.newContext({ ...SCREENS.phone, reducedMotion: "reduce", locale: lang, colorScheme: scheme, timezoneId: "Europe/Paris" });
      await context.addInitScript(() => {
        try {
          localStorage.setItem("cps:install-dismissed", "1");
        } catch {
          /* private browsing: the card may show */
        }
      });
      const page = await context.newPage();
      await go(page, at, lang);
      await calm(page);
      const png = join(store, `${lang}-${name}-${scheme}.png`);
      const file = `${name}${scheme === "dark" ? "-dark" : ""}.webp`;
      await page.screenshot({ path: png });
      execFileSync("ffmpeg", ["-loglevel", "error", "-y", "-i", png, "-vf", "scale=468:-2", "-c:v", "libwebp", "-quality", "74", join(OUT, lang, file)]);
      console.log(lang, file);
      if (name === "focus") {
        await page.request.post(`${at}/focus/cancel`, { maxRedirects: 0 });
        writeFileSync(later, "0");
      }
      await context.close();
    }
  }
}

/** What a link shows: the exams as they are typed, an arrow, and the plan's own card. */
async function link(lang) {
  const phone = await browser.newContext({ viewport: { width: 390, height: 1000 }, deviceScaleFactor: 3, reducedMotion: "reduce", locale: lang, colorScheme: "light", timezoneId: "Europe/Paris", bypassCSP: true });
  const page = await phone.newPage();
  await page.goto(`${BASE}/start?lang=${lang}`, { waitUntil: "networkidle" });
  for (const [i, name] of EXAMS[lang].entries()) {
    await page.fill(`[name="s${i}_name"]`, name);
    await page.fill(`[name="s${i}_exam"]`, EXAM_DAYS[i]);
  }
  await Promise.all([page.waitForURL(/start\/plan/), page.click(".start-exams button[type=submit]")]);
  // The week alone: what one would remember is an estimate, said on the page with what it rests on.
  await page.addStyleTag({ content: ".fp-recall, .fp-recall + .hint { display: none !important }" });
  await page.waitForTimeout(900);
  const card = page.locator(".fp-view:visible").first();
  const colours = await card.evaluate((view) => Object.fromEntries([...view.querySelectorAll(".fp-key li")].map((li) => {
    const drop = [...li.querySelectorAll("*")].map((e) => getComputedStyle(e)).find((s) => s.backgroundColor !== "rgba(0, 0, 0, 0)" || (s.fill && s.fill !== "none" && s.fill !== "rgb(0, 0, 0)"));
    return [li.innerText.trim(), drop && (drop.backgroundColor !== "rgba(0, 0, 0, 0)" ? drop.backgroundColor : drop.fill)];
  })));
  const plan = (await card.screenshot({ animations: "disabled" })).toString("base64");
  await phone.close();
  const wide = await browser.newContext({ viewport: { width: 1200, height: 630 }, bypassCSP: true });
  const sheet = await wide.newPage();
  await sheet.goto(`${BASE}/start?lang=${lang}`);
  const chips = EXAMS[lang].map((name, i) => `<li style="background:${colours[name]}"><b>${Number(EXAM_DAYS[i].slice(-2))}</b>${name}</li>`).join("");
  await sheet.setContent(`<!doctype html><style>
    @font-face { font-family: J; font-weight: 200 800; src: url(${BASE}/static/fonts/plus-jakarta-sans-latin.woff2) }
    * { box-sizing: border-box; margin: 0; padding: 0 }
    body { width: 1200px; height: 630px; overflow: hidden; font: 800 64px J; letter-spacing: -.035em; color: #fff;
      background: linear-gradient(rgb(70 130 190 / .13) 2px, transparent 2px) 0 0 / 60px 60px, linear-gradient(90deg, rgb(70 130 190 / .13) 2px, transparent 2px) 0 0 / 60px 60px, linear-gradient(150deg, #bfe0fb, #d6e9fd 50%, #cdf0ea) }
    ul { position: absolute; left: 44px; top: 0; height: 630px; display: grid; align-content: center; gap: 26px; justify-items: start; list-style: none }
    li { height: 132px; border-radius: 38px; padding: 0 34px 0 20px; display: flex; align-items: center; gap: 22px; white-space: nowrap; box-shadow: 0 14px 30px rgb(10 30 70 / .22) }
    li:nth-child(odd) { rotate: -2deg } li:nth-child(even) { rotate: 1.6deg; margin-left: 18px }
    b { width: 98px; height: 92px; display: grid; place-items: center; font-size: 54px; border-radius: 22px; background: rgb(255 255 255 / .24); border-top: 14px solid rgb(255 255 255 / .5) }
    svg { position: absolute; left: 520px; top: 262px }
    img { position: absolute; left: 650px; top: 31px; width: 520px; border-radius: 34px; box-shadow: 0 26px 60px rgb(20 50 100 / .28) }
  </style><ul>${chips}</ul>
  <svg width="104" height="106" viewBox="0 0 104 106" fill="none" stroke="#0058aa" stroke-width="15" stroke-linecap="round" stroke-linejoin="round"><path d="M10 58C34 44 60 42 90 50M62 20l30 30-34 32"/></svg>
  <img src="data:image/png;base64,${plan}" alt="">`, { waitUntil: "networkidle" });
  await sheet.evaluate(() => document.fonts.ready);
  await sheet.screenshot({ path: join(OUT, lang, "link.jpg"), type: "jpeg", quality: 86 });
  await wide.close();
  console.log(lang, "link.jpg", JSON.stringify(colours));
}

try {
  const only = process.env.LANGS ? process.env.LANGS.split(",") : null;
  for (const [lang, byYear] of Object.entries(plans)) {
    if (only && !only.includes(lang)) continue;
    mkdirSync(join(OUT, lang), { recursive: true });
    if (wanted("link")) await link(lang);
    if (wanted("alive")) await alive(lang, byYear["2"]);
    for (const [[name, screen, year, path], scheme] of SHOTS.flatMap((shot) => [[shot, "light"], [shot, "dark"]])) {
      const context = await browser.newContext({ ...SCREENS[screen], reducedMotion: "reduce", locale: lang, colorScheme: scheme });
      await context.addInitScript(() => {
        try {
          localStorage.setItem("cps:install-dismissed", "1");
        } catch {
          /* private browsing: the card may show */
        }
      });
      const page = await context.newPage();
      const url = `${BASE}/p/${byYear[year]}${path}`;
      // What a first opening shows once is put away as a student would: Spark's tour, then a badge's moment.
      for (let shown = true, i = 0; shown && i < 4; i++) {
        await page.goto(url, { waitUntil: "networkidle" });
        await page.waitForTimeout(600);
        shown = false;
        for (const [away, wait] of [["[data-tour-skip]", 500], ["[data-cheer-open]", 2600], ["[data-cheer-close]", 500]]) {
          const button = page.locator(away).first();
          if (!(await button.isVisible().catch(() => false))) continue;
          await button.click();
          await page.waitForTimeout(wait);
          shown = true;
        }
      }
      const file = `${name}${scheme === "dark" ? "-dark" : ""}.jpg`;
      await page.screenshot({ path: join(OUT, lang, file), type: "jpeg", quality: 78 });
      console.log(lang, file);
      await context.close();
    }
  }
} finally {
  await browser.close();
  server.kill();
  for (const folder of [store, beside]) rmSync(folder, { recursive: true, force: true });
}
