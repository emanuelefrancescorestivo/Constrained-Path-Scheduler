// How much each screen of the hosted app asks of a student, measured in Chromium at a
// phone's size (390 × 844): the words on it, the things to tap or fill in, how many
// screens of scrolling, the taps from the home page to a first plan, and since D107 to a
// first session done.
//
// Two walks:
// - a new student on an empty `cps web`: the home page, an exam typed and the plan it makes,
//   then an account (D357; before it an account first, D94, then a timetable imported), every
//   setup screen accepted as it comes (the defaults), up to Today; then each section once;
// - a student eight weeks in, @alex of `cps demo`: every page of the app.
//
// Counts are of what is visible: what a closed fold holds (its summary aside), a closed
// sheet or menu, a hidden field are not counted. "Controls" are links, buttons, fields and folds the student can
// reach on the page, the top bar and the tab bar included. "Tour" is the steps of
// Spark's tour that opened over the page on its first visit (0: none); "spark", whether
// Spark shows at all (its button or a tip card), "floating", whether its button floats.
//
// Not part of the Python tests: it needs Node.js and Playwright with Chromium (not a
// dependency of this project) and two running servers.
//
//   cps web --db <empty folder> --port 8831
//   cps demo --store <folder> --port 8830     # prints @alex's link
//   WEB=http://localhost:8831 DEMO=http://localhost:8830 TOKEN=<alex> \
//     ICS=<demo folder>/sample-semester.ics node benchmarks/screen_load.mjs [shots folder]
//
// ICS is a timetable whose weeks include today: the demo's copy of the sample semester. Only an app
// from before D357, which asks for one first, needs it: the same script measures both.
// Without TOKEN, only the new student is walked, and only as far as their first session.

const { chromium } = await import(process.env.PLAYWRIGHT || "playwright");
const WEB = process.env.WEB || "http://localhost:8831";
const DEMO = process.env.DEMO || "http://localhost:8830";
const TOKEN = process.env.TOKEN;
const ICS = process.env.ICS;
const SHOTS = process.argv[2];

const browser = await chromium.launch(process.env.CHROMIUM ? { executablePath: process.env.CHROMIUM } : {});
const context = await browser.newContext({
  viewport: { width: 390, height: 844 },
  deviceScaleFactor: 2,
  reducedMotion: "reduce",
  serviceWorkers: "block",
  locale: "en-GB",
  timezoneId: "Europe/Paris",
});
const page = await context.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));

async function measure(walk, name) {
  await page.waitForTimeout(1000);
  // Spark's tour of a section opens over it the first time (D77): counted, then closed
  // the way a student would, and the page under it measured.
  // Its steps are those shown on this screen ("1 of 3"), not all it could show.
  const open = page.locator(".tour:not([hidden])");
  let tour = 0;
  if (await open.count()) {
    await page.waitForFunction(() => document.querySelector("#tour-title")?.innerText, null, { timeout: 5000 }).catch(() => {});
    // A tour of one step shows no count.
    tour = Number(((await open.locator(".tour-count").innerText()).match(/\d+\D+(\d+)/) || [0, 1])[1]);
  }
  if (await open.count()) {
    await page.keyboard.press("Escape");
    await page.waitForTimeout(400);
  }
  if (SHOTS) {
    await page.screenshot({ path: `${SHOTS}/${walk}-${name}.png`, fullPage: true });
    await page.screenshot({ path: `${SHOTS}/${walk}-${name}-first.png` });
  }
  const row = await page.evaluate(() => {
    // Inside a closed fold, only its summary is on screen. Chromium still gives the rest
    // a box, so this is asked of the folds themselves (AUDIT 77: the first walk counted
    // what closed folds held).
    const folded = (el) => {
      for (let d = el.closest("details:not([open])"); d; d = d.parentElement?.closest("details:not([open])")) {
        const summary = d.querySelector(":scope > summary");
        if (!summary || !summary.contains(el)) return true;
      }
      return false;
    };
    const shown = (el) => {
      const box = el.getBoundingClientRect();
      const style = getComputedStyle(el);
      return box.width > 0 && box.height > 0 && style.visibility !== "hidden" && !el.closest("[inert]") && !folded(el);
    };
    const controls = [...document.querySelectorAll("a[href], button, input:not([type=hidden]), select, textarea, summary")].filter(shown);
    const fields = new Set(
      [...document.querySelectorAll("main input:not([type=hidden]):not([type=submit]), main select, main textarea")]
        .filter(shown)
        .map((f) => f.name || f.id),
    );
    const top = (el) => el.getBoundingClientRect().top + scrollY;
    const words = (text) => text.split(/\s+/).filter((w) => /\p{L}|\d/u.test(w)).length;
    const main = document.querySelector("main, .plan");
    const firstScreen = controls.filter((c) => top(c) < innerHeight);
    return {
      words: main ? words(main.innerText) : 0,
      controls: controls.length,
      first_screen: firstScreen.length,
      fields: fields.size,
      // Today and the calendar scroll inside their panel, not the page.
      screens: Math.round((Math.max(document.documentElement.scrollHeight, ...[...document.querySelectorAll(".panel")].filter(shown).map((p) => p.scrollHeight + p.getBoundingClientRect().top)) / innerHeight) * 10) / 10,
      sections: [...document.querySelectorAll("main h2, main h3, main summary")].filter(shown).length,
      spark: [...document.querySelectorAll(".spark-top, .spark-fab, .mascot-tip")].some(shown),
      // Spark's floating bubble, before D97 put it in the top bar: none since.
      floating: [...document.querySelectorAll(".spark-fab")].some(shown),
    };
  });
  row.tour = tour;
  row.walk = walk;
  row.page = name;
  rows.push(row);
  return row;
}

const rows = [];

// ---------------------------------------------------------------- a new student
// An account first (D94): the address, the password, the button; then the timetable,
// and setting up as it now goes (D98): the exams, the week with its plan, Today. From
// D107 to D188, a phone first saw three welcome cards ("Get started" is tapped if they
// are there); since D107 a new plan's first run goes: who is
// studying, the courses, Moodle (D216), the class, who sees the sessions, the pledge (D227),
// Today. Since D309: the exams, the plan itself, Moodle, the pledge, Today; who is studying,
// the class and who sees the sessions come once a session is done. Since D357 an exam and its day,
// the plan, and only then the account. Since D419 a face or a finger before the password where the
// device has one (FACE=1 gives this browser one), Today after Moodle, and the first session ends in a tap.
let taps = 0;
let toPlan = null; // when the plan itself is first on the screen
let plan = "";
await page.goto(`${WEB}/?lang=en`);
await measure("new", "home");
if (await page.locator(".welcome-actions a.btn-primary").isVisible()) {
  taps += 1; // "Get started"
  await page.click(".welcome-actions a.btn-primary");
}
let account = 0;
if (process.env.FACE) {
  const cdp = await context.newCDPSession(page);
  await cdp.send("WebAuthn.enable");
  const options = { protocol: "ctap2", transport: "internal", hasResidentKey: true, hasUserVerification: true, isUserVerified: true, automaticPresenceSimulation: true };
  await cdp.send("WebAuthn.addVirtualAuthenticator", { options });
}
async function makeAccount(then) {
  const face = page.locator("[data-passkey-first] [data-passkey-add]");
  if (process.env.FACE && (await face.count())) {
    account = 1;
    taps += account;
    await Promise.all([page.waitForURL(then, { timeout: 60_000 }), face.click()]);
    return;
  }
  await page.fill("form.signup input[name=email]", `walk${Date.now()}@example.org`);
  await page.fill("form.signup input[name=password]", "a long walk through the app");
  account = 3; // the two fields, then the button
  taps += account;
  await Promise.all([page.waitForURL(then, { timeout: 60_000 }), page.click("form.signup button[type=submit]")]);
}
if (await page.locator(".start-exams").count()) {
  // D357: an exam's name, its day, "See my plan".
  taps += 3;
  await page.fill(".start-exams [name=s0_name]", "Algebra 3");
  await page.fill(".start-exams [name=s0_exam]", new Date(Date.now() + 21 * 864e5).toISOString().slice(0, 10));
  await Promise.all([page.waitForURL(/\/p\//, { timeout: 120_000 }), page.click(".start-exams button[type=submit]")]);
  plan = new URL(page.url()).pathname.split("/")[2];
} else {
  if (!ICS) throw new Error("ICS (a timetable) is required: this app asks for one before the plan");
  if (await page.locator("form.signup").count()) await makeAccount(/made=/);
  await measure("new", "0-the-start");
  // Since D333 the file's field is under its answer, "I have its link or its file": a tap opens it.
  if (await page.locator("#way-have > summary").count()) {
    taps += 1;
    await page.locator("#way-have > summary").click();
  }
  // Since D309 the file chosen is sent by itself; before, a button sent it.
  const sends = (await page.locator("#file[data-send]").count()) > 0;
  taps += sends ? 1 : 2; // the file chooser, then the button if there is one to tap
  await Promise.all([
    page.waitForURL(/\/p\//, { timeout: 120_000 }),
    page.setInputFiles("#file", ICS).then(() => sends || page.click("form.way:not(.way-draw) button[type=submit]")),
  ]);
  plan = new URL(page.url()).pathname.split("/")[2];
  // D107's first run: who is studying (skipped, as accepting every default does), then the courses.
  if (/\/start\/you/.test(page.url())) {
    await measure("new", "1-who-is-studying");
    taps += 1;
    await Promise.all([page.waitForURL(/settings\?new=1/, { timeout: 120_000 }), page.click(".run-actions button[name=skip]")]);
  }
  await measure("new", "1-your-exams");
  taps += 1;
  await Promise.all([page.waitForURL(/\/(week|routine)\?new=1|\/start\/(plan|moodle|class)/, { timeout: 120_000 }), page.click("main .btn-primary:visible")]);
}
// D309: the plan itself, at the pace it has.
if (/\/start\/plan/.test(page.url())) {
  await measure("new", "1-your-plan");
  toPlan = taps;
  taps += 1;
  await Promise.all([page.waitForURL(/\/start\/(moodle|class|pledge)|\/save/, { timeout: 120_000 }), page.click("main .run-go .btn-primary")]);
}
// D357: the account, once the plan has been seen.
if (/\/save/.test(page.url())) {
  await measure("new", "1-save-your-plan");
  await makeAccount(/\/start\/(moodle|class|pledge)/);
}
// D216: Moodle after the courses; skipped, as the student without one would (its default is a
// key from a Moodle, which a walk has not got).
if (/\/start\/moodle/.test(page.url())) {
  await measure("new", "2-plan-from-your-moodle");
  taps += 1;
  await Promise.all([page.waitForURL(new RegExp(`/start/(class|pledge)|/p/${plan}$`), { timeout: 120_000 }), page.click("form.run-later button[name=skip]")]);
}
if (/\/start\/class/.test(page.url())) {
  await measure("new", "2-your-class");
  taps += 1;
  await Promise.all([page.waitForURL(/\/start\/sharing/, { timeout: 120_000 }), page.click("main .sticky-actions .btn-primary")]);
  await measure("new", "2-who-sees-your-sessions");
  taps += 1;
  await Promise.all([page.waitForURL(new RegExp(`/p/${plan}(/start/pledge)?$`), { timeout: 120_000 }), page.click("main .sticky-actions .btn-primary")]);
}
// D227: the pledge, when the plan has a session to promise; passed with "Not now", since
// signing it with its default start ("Start now") opens Focus rather than Today. Signing is
// one tap too, a hold.
if (/\/start\/pledge/.test(page.url())) {
  await measure("new", "2-your-pledge");
  taps += 1;
  await Promise.all([page.waitForURL(new RegExp(`/p/${plan}$`), { timeout: 120_000 }), page.click(".pledge-later")]);
}
// Before D98 the questions about the week came next, one card at a time (D70), and
// the calendar's links after the week: walked as they come, so that the same script
// measures the app before and after.
if (/routine/.test(page.url())) {
  for (let card = 1; card <= 12; card++) {
    await measure("new", `2-your-week-card-${card}`);
    const next = page.locator("main button.btn-primary:visible").first();
    const label = (await next.innerText()).trim();
    taps += 1;
    if (/see your week/i.test(label)) {
      await Promise.all([page.waitForURL(/\/week/, { timeout: 120_000 }), next.click()]);
      break;
    }
    await next.click();
  }
}
if (/\/week/.test(page.url())) {
  await measure("new", "2-your-week");
  taps += 1;
  await Promise.all([page.waitForURL(new RegExp(`/p/${plan}(/feed\\?new=1)?$`), { timeout: 120_000 }), page.click("[data-tour=setup-next]")]);
}
if (/\/feed/.test(page.url())) {
  await measure("new", "2-your-calendar");
  taps += 1;
  await Promise.all([page.waitForURL(new RegExp(`/p/${plan}$`), { timeout: 120_000 }), page.click(`main a.btn-primary[href="/p/${plan}"]`)]);
}
await measure("new", "3-today");
const toToday = taps;
// Then the first session (D107): Today's short one or its next session, timed and
// finished at once, its summary's two questions and Save, then "Not now" to reminders.
let toSession = null;
const go = page.locator(".first-day .nx-go, main .next-step button:has-text('Start focus')").first();
if (await go.count()) {
  taps += 1;
  await Promise.all([page.waitForURL(/\/focus$/, { timeout: 120_000 }), go.click()]);
  taps += 1;
  await Promise.all([page.waitForURL(/\/log$/, { timeout: 120_000 }), page.click("form[action$='/focus/finish'] button")]);
  await measure("new", "4-first-session-done");
  // Since D419 nothing is owed: a session finished at once is saved in a tap, and one of five minutes or more is
  // saved already, a tap from Today. Before, how hard, how far, then Save.
  const saves = page.locator('.run-short button[form="log-form"], .run-over a').first();
  if (await saves.count()) {
    taps += 1;
    await Promise.all([page.waitForURL(new RegExp(`/p/${plan}(\\?saved=logged)?$`), { timeout: 120_000 }), saves.click()]);
  } else {
    taps += 3;
    await page.click(".scale label.pill >> nth=4");
    await page.click("fieldset:has(legend:has-text('Progress')) label.pill >> nth=2");
    await Promise.all([page.waitForURL(/\/start\/remind|\/you\/activities/, { timeout: 120_000 }), page.click("#log-form .sticky-actions button")]);
  }
  if (/\/start\/remind/.test(page.url())) {
    await measure("new", "4-same-time-tomorrow");
    taps += 1;
    await Promise.all([page.waitForURL(new RegExp(`/p/${plan}(/start/you)?$`), { timeout: 120_000 }), page.click(".run-later button")]);
  }
  // D309: who is studying is asked now, once; passed, as a student who accepts nothing more does.
  if (/\/start\/you/.test(page.url())) {
    await measure("new", "4-who-is-studying");
    taps += 1;
    await Promise.all([page.waitForURL(new RegExp(`/p/${plan}$`), { timeout: 120_000 }), page.click(".run-actions button[name=skip]")]);
  }
  toSession = taps;
}
for (const [name, path] of !TOKEN ? [] : [["calendar", "/week"], ["courses", "/courses"], ["community", "/community"], ["you", "/you"], ["activities", "/you/activities"], ["focus", "/focus"], ["settings", "/settings"]]) {
  await page.goto(`${WEB}/p/${plan}${path}`);
  await measure("new", name);
}

// ---------------------------------------------------------- eight weeks in (@alex)
const PAGES = {
  today: "", calendar: "/week", tasks: "/tasks", courses: "/courses", course: "/courses/0",
  focus: "/focus", community: "/community", notes: "/notes", groups: "/groups",
  activities: "/you/activities", trends: "/trends", cards: "/cards", tips: "/tips", coach: "/coach",
  weekly: "/weekly", settings: "/settings", science: "/science", import: "/courses/import", you: "/you",
  // Settings' own pages (D103); before them, these addresses were not pages.
  "settings-week": "/settings/week", "settings-exams": "/settings/exams", "settings-account": "/settings/account",
  "settings-phone": "/settings/phone", "settings-look": "/settings/look", "settings-data": "/settings/data",
};
for (const [name, path] of TOKEN ? Object.entries(PAGES) : []) {
  await page.goto(`${DEMO}/p/${TOKEN}${path}`);
  await measure("alex", name);
}

console.table(rows.map(({ walk, page, words, controls, first_screen, fields, screens, sections, tour, spark, floating }) => ({ walk, page, words, controls, first_screen, fields, screens, sections, tour, spark, floating })));
if (toPlan !== null) console.log(`taps from the home page to the plan: ${toPlan}`);
console.log(`taps from the home page to Today, accepting every default: ${toToday} (${account} of them for the account)`);
if (toSession !== null) console.log(`taps from the home page to a first session done and saved (D107): ${toSession}`);
console.log(`pages with a script error: ${errors.length}`);
await browser.close();
