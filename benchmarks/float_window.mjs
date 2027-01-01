// A session kept in sight over the other apps (DECISIONS.md D358), tried in Chromium: the small window opened, each of
// its keys pressed, its clock and the heartbeats while the page behind it is hidden, one tap on ChatGPT from the Studio;
// then the video that Safari and Android have in its place; then what an iPhone's player is told of the session. Says
// each thing it looked for, and ends with 1 if one is not so.
//
// Not part of the Python tests: it needs Node.js and Playwright with Chromium (not a dependency of this project) and a
// running server, on which it makes three students of its own by typing an exam (D357).
//
//   cps web --db <empty folder> --port 8831
//   WEB=http://localhost:8831 node benchmarks/float_window.mjs [pictures folder]
//
// The page is told that it is hidden, since a browser driven by a script never hides one, and it beats every second. A
// real iPhone, a real Safari and a real Android were not tried.
const { chromium } = await import(process.env.PLAYWRIGHT || "playwright");
const WEB = process.env.WEB || "http://localhost:8831";
const SHOTS = process.argv[2];
const browser = await chromium.launch({
  ...(process.env.CHROMIUM ? { executablePath: process.env.CHROMIUM } : {}),
  args: ["--autoplay-policy=no-user-gesture-required"],
  ignoreDefaultArgs: ["--disable-popup-blocking"], // one tap, one window: as in a student's own browser
});
let wrong = 0;
const so = (what, yes, seen = "") => {
  if (!yes) wrong += 1;
  console.log(`${yes ? "ok" : "NOT SO"}  ${what}${yes ? "" : `: ${JSON.stringify(seen)}`}`);
};

async function studying(as) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, locale: "en", timezoneId: "Europe/Paris", serviceWorkers: "block" });
  await context.addInitScript((as) => {
    const every = window.setInterval;
    window.setInterval = (what, ms, ...rest) => every(what, ms === 30000 ? 1000 : ms, ...rest);
    window.away = false;
    Object.defineProperty(Document.prototype, "hidden", { configurable: true, get() { return this === document && window.away; } });
    if (as !== "computer") delete window.documentPictureInPicture;
    if (as !== "iphone") return;
    for (const [name, value] of Object.entries({ vendor: "Apple Computer, Inc.", maxTouchPoints: 5, standalone: true })) Object.defineProperty(navigator, name, { value });
    const { mediaSession: player } = navigator;
    const [told, asked] = [player.setPositionState.bind(player), player.setActionHandler.bind(player)];
    window.keys = {};
    player.setPositionState = (state) => (window.told = state, told(state));
    player.setActionHandler = (key, does) => (window.keys[key] = does, asked(key, does));
  }, as);
  const page = await context.newPage();
  page.setDefaultTimeout(15_000);
  const [errors, beats] = [[], { n: 0 }];
  page.on("pageerror", (error) => errors.push(String(error)));
  page.on("request", (request) => /\/focus\/beat$/.test(request.url()) && (beats.n += 1));
  await page.goto(`${WEB}/start?lang=en`);
  await page.fill("[name=s0_name]", "Statistics");
  await page.fill("[name=s0_exam]", new Date(Date.now() + 12 * 864e5).toISOString().slice(0, 10));
  await Promise.all([page.waitForURL(/\/p\//), page.click(".start-exams button[type=submit]")]);
  const plan = page.url().match(/^.*\/p\/[^/?]+/)[0];
  await page.goto(`${plan}/focus`);
  await page.locator("button:visible", { hasText: "Let's go" }).first().click();
  await page.waitForSelector("main.live");
  await page.evaluate((at) => fetch(at, { method: "POST", body: new URLSearchParams({ step: "Redo exercise 3" }) }), `${plan}/focus/step`);
  await page.reload();
  await page.waitForTimeout(900);
  const hide = (yes) => page.evaluate((yes) => { window.away = yes; document.dispatchEvent(new Event("visibilitychange")); }, yes);
  const beating = async () => { beats.n = 0; await page.waitForTimeout(2300); return beats.n; };
  const is = () => page.evaluate(() => document.querySelector("main.live").className);
  return { context, page, errors, hide, beating, is };
}

async function aWindow() {
  const { context, page, errors, hide, beating, is } = await studying("computer");
  const opens = async (tap) => { const next = context.waitForEvent("page"); await tap(); const small = await next; await small.waitForTimeout(900); return small; };
  const words = (small) => small.evaluate(() => Object.fromEntries([...document.querySelectorAll("[data-says]")].map((at) => [at.dataset.says, at.textContent])));
  const press = async (small, key) => { await small.locator(`[data-act="${key}"]`).click(); await page.waitForTimeout(900); };
  const shot = async (small, name) => SHOTS && small.screenshot({ path: `${SHOTS}/float-${name}.png` });
  let small = await opens(() => page.click("#live-float"));
  await small.setViewportSize({ width: 392, height: 236 });
  const first = await words(small);
  so("the window says the clock, what comes next and the step", /^\d+:\d\d$/.test(first.clock) && first.next && first.step === "Redo exercise 3", first);
  await shot(small, "open");
  await press(small, "step");
  so("its step is ticked in the session", (await words(small)).step === "", await words(small));
  await press(small, "pause");
  so("its pause is the session's", /is-pausing/.test(await is()) && (await words(small)).next === "Pause", await words(small));
  await shot(small, "pause");
  await press(small, "resume");
  so("and so is going back to work", !/is-pausing/.test(await is()), await is());
  for (const [width, height, keys] of [[392, 236, 3], [300, 140, 3], [260, 100, 1], [560, 340, 3], [240, 300, 3]]) {
    await small.setViewportSize({ width, height });
    await small.waitForTimeout(250);
    const seen = await small.evaluate(() => ({ keys: [...document.querySelectorAll(".float-keys button")].filter((key) => key.offsetParent).length, over: [document.documentElement.scrollWidth - innerWidth, document.documentElement.scrollHeight - innerHeight] }));
    so(`at ${width} × ${height} it holds together, ${keys} keys in sight`, seen.keys === keys && seen.over.every((by) => by <= 0), seen);
  }
  await hide(true);
  const [then, there] = [(await words(small)).clock, await beating()];
  const now = (await words(small)).clock;
  so("the page hidden, its clock goes on and the student is here", now > then && there > 0, { then, now, there });
  await small.close();
  await page.waitForTimeout(700);
  so("closed while elsewhere, the student is away", (await beating()) === 0);
  await hide(false);
  so("back on the page, here again", (await beating()) > 0);
  const tap = async () => {
    const tabs = context.pages().length;
    const link = page.locator(".elsewhere-links a").first();
    if (!(await link.isVisible())) {
      await page.click('.live-keys [popovertarget="live-studio"]'); // the Studio (D416), on Spark's part
      await page.click('.studio-tabs [for="studio-spark"]');
    }
    if (!(await link.isVisible())) await page.click(".elsewhere > summary");
    await link.click();
    await page.waitForTimeout(1200);
    return context.pages().length - tabs;
  };
  so("closed while elsewhere, a tap on ChatGPT opens ChatGPT alone", (await tap()) === 1);
  await page.keyboard.press("Escape");
  await opens(() => page.click("#live-float"));
  await page.click("#live-float");
  await page.waitForTimeout(900);
  so("put away from the page, a tap on ChatGPT opens it and the window", (await tap()) === 2);
  small = context.pages().find((other) => other.url() === "about:blank");
  await small.locator('[data-act="finish"]').click();
  await page.waitForURL(/\/log$/);
  so("its Finish ends the session, and it goes", small.isClosed());
  so("no script error", !errors.length, errors);
}

async function aVideo() {
  const { page, errors, is } = await studying("safari");
  await page.waitForTimeout(1500);
  await page.click("#live-float");
  await page.waitForTimeout(1200);
  const seen = () => page.evaluate(() => {
    const film = document.querySelector(".float-film");
    const paper = Object.assign(document.createElement("canvas"), { width: film.videoWidth, height: film.videoHeight }).getContext("2d", { willReadFrequently: true });
    paper.drawImage(film, 0, 0);
    const { data } = paper.getImageData(36, 100, 360, 130);
    let white = 0;
    for (let i = 0; i < data.length; i += 4) white += data[i] > 240 && data[i + 1] > 240 && data[i + 2] > 240;
    return { over: document.pictureInPictureElement === film, plays: !film.paused, white };
  });
  const open = await seen();
  so("the video is over the other apps, playing, with the clock in it", open.over && open.plays && open.white > 500, open);
  const pause = () => page.evaluate(() => document.querySelector(".float-film").pause()).then(() => page.waitForTimeout(900));
  await pause();
  so("its pause key is the session's, and it goes on being shown", /is-pausing/.test(await is()) && (await seen()).plays, await is());
  await pause();
  so("and again, back to work", !/is-pausing/.test(await is()), await is());
  await page.click("#live-float");
  await page.waitForTimeout(500);
  so("put away", !(await seen()).over);
  so("no script error", !errors.length, errors);
}

async function aPlayer() {
  const { page, errors, is } = await studying("iphone");
  await page.click("#live-sound");
  await page.waitForTimeout(1500);
  if (!(await page.evaluate(() => window.told))) await page.click("#live-sound").then(() => page.waitForTimeout(1500));
  const told = () => page.evaluate(() => ({ title: navigator.mediaSession.metadata?.title, picture: navigator.mediaSession.metadata?.artwork[0]?.src, ...window.told }));
  const playing = await told();
  so("an iPhone opened from its home screen offers no window", !(await page.locator("#live-float").isVisible()));
  so("its player has the course, the place and how long", playing.title === "Statistics" && /places\/\w+-1\.webp$/.test(playing.picture) && playing.duration > 600 && playing.position < 60, playing);
  so("where a sound is chosen it says so", await page.evaluate(() => !document.getElementById("sound-air").hidden));
  await page.evaluate(() => window.keys.pause());
  await page.waitForTimeout(1200);
  so("its pause key is the session's", /is-pausing/.test(await is()), await is());
  await page.evaluate(() => window.keys.play());
  await page.waitForTimeout(1500);
  so("and its play key, back to work", !/is-pausing/.test(await is()), await is());
  so("no script error", !errors.length, errors);
}

try {
  for (const [name, trial] of Object.entries({ "a computer": aWindow, "Safari and Android": aVideo, "an iPhone's home screen": aPlayer })) {
    console.log(`\n${name}`);
    await trial();
  }
} finally {
  await browser.close();
}
console.log(wrong ? `\n${wrong} not so` : "\nall so");
process.exit(wrong ? 1 : 0);
