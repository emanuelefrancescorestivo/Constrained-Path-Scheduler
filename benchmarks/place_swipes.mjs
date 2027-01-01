// The places side by side on a phone (DECISIONS.md D401, static/swipe.js): what a finger does, whether the page that
// comes in is the page that then arrives, and what the way costs a slow device.
//
//   TOKEN=<alex> node benchmarks/place_swipes.mjs     (Node + Playwright, not a dependency; the demo: `cps demo`)
//
// The touches are the browser's own (Chrome DevTools Protocol), at an iPhone 13's size; the pages are the demo's, once
// its service worker keeps them. A slow device is this one's processor held four times slower. Prints one line a check
// and ends with how many did not hold.
const playwright = await import(process.env.PLAYWRIGHT || "playwright");
const { chromium, devices } = playwright.devices ? playwright : playwright.default;

const BASE = `${process.env.DEMO || "http://127.0.0.1:8000"}/p/${process.env.TOKEN}`;
const [W, H] = [393, 852];
const PLACES = ["", "/week", "/focus", "/community", "/you"];
let wrong = 0;
const check = (what, holds, more = "") => {
  if (!holds) wrong += 1;
  console.log(`${holds ? "ok   " : "WRONG"} ${what}${more ? ` (${more})` : ""}`);
};

const browser = await chromium.launch();

async function phone(options = {}) {
  const context = await browser.newContext({ ...devices["iPhone 13"], viewport: { width: W, height: H }, deviceScaleFactor: 1, ...options });
  await context.addInitScript(() => {
    try {
      localStorage.setItem("cps:install-dismissed", "1");
    } catch {
      /* private browsing: the card may show */
    }
  });
  const page = await context.newPage();
  page.on("pageerror", (error) => check(`no error on ${page.url().split("/").pop()}`, false, error.message));
  const cdp = await context.newCDPSession(page);
  const touch = (type, x, y, timestamp, more = []) => cdp.send("Input.dispatchTouchEvent", { type, timestamp, touchPoints: type === "touchEnd" ? [] : [{ x, y, id: 1 }, ...more] });
  const at = () => new URL(page.url()).pathname.slice(new URL(BASE).pathname.length);
  // A finger from x, y by dx, dy in `ms`, kept down with `hold`. The touches say when they were, however long this
  // script takes to send them: a flick is a flick on a busy machine too.
  const draw = async (x, y, dx, dy, { ms = 180, steps = 10, hold = false } = {}) => {
    const began = Date.now() / 1000;
    await touch("touchStart", x, y, began);
    for (let i = 1; i <= steps; i++) {
      await touch("touchMove", x + (dx * i) / steps, y + (dy * i) / steps, began + (ms * i) / steps / 1000);
      await page.waitForTimeout(ms / steps);
    }
    if (!hold) await touch("touchEnd", x, y, began + ms / 1000 + 0.008);
  };
  const open = async (path, rest = 2900) => {
    await page.goto(BASE + path);
    await page.waitForTimeout(rest);
  };
  const lands = async (path) => {
    await page.waitForFunction((p) => location.pathname.endsWith(p), path || BASE.split("/").pop(), { timeout: 2500 }).catch(() => {});
    await page.waitForTimeout(450);
    return at() === path;
  };
  // Every place once, so that each is kept and no tour is in the way.
  for (const path of [...PLACES, "/courses", "/you/activities"]) {
    await page.goto(BASE + path);
    const skip = page.locator("[data-tour-skip]").first();
    await skip.waitFor({ timeout: 1500 }).catch(() => {});
    if (await skip.isVisible().catch(() => false)) await skip.click();
    await page.waitForTimeout(250);
  }
  await page.waitForTimeout(600);
  return { context, page, cdp, touch, draw, open, lands, at };
}

const middle = (page, selector) => page.locator(selector).first().evaluate((e) => {
  const box = e.getBoundingClientRect();
  return [box.left + box.width / 2, box.top + box.height / 2];
});

async function gestures() {
  const { context, page, touch, draw, open, lands, at } = await phone();
  const moved = () => page.evaluate(() => new DOMMatrix(getComputedStyle(document.querySelector("body > main.site, body > .plan")).transform).m41);
  await open("");
  await draw(340, 300, -260, 14);
  check("from Today a finger to the left opens the calendar", await lands("/week"), at());
  await page.waitForTimeout(2600);
  await draw(60, 72, 260, 6);
  check("on the calendar's title, to the right, back to Today", await lands(""), at());
  await page.waitForTimeout(2600);
  await draw(340, 300, -70, 4, { ms: 60, steps: 4 });
  check("a flick is enough", await lands("/week"), at());
  await page.waitForTimeout(1500);
  await draw(300, 400, -200, 5);
  await page.waitForTimeout(700);
  check("on the calendar's hours a swipe turns its days, not the page", at() === "/week" && (await moved()) === 0, at());

  await open("");
  await draw(340, 300, -90, 6, { ms: 500 });
  await page.waitForTimeout(500);
  check("let go too soon, the page comes back", at() === "" && (await moved()) === 0 && !(await page.locator("body > .pane").count()), at());
  await draw(340, 300, -200, 6, { hold: true });
  await page.waitForTimeout(120);
  const beside = await page.evaluate(() => Math.round(document.querySelector("body > .pane")?.getBoundingClientRect().left));
  check("tried again, the next page is beside this one", Math.abs(beside - (W + (await moved()))) < 2, `${beside} px from the left, this one gone ${Math.round(await moved())}`);
  await touch("touchStart", 140, 306, undefined, [{ x: 200, y: 500, id: 2 }]);
  await touch("touchEnd");
  await page.waitForTimeout(500);
  check("a second finger down, the page goes back to its place", at() === "" && (await moved()) === 0 && (await page.evaluate(() => !("swipe" in document.documentElement.dataset))), at());
  await draw(200, 600, 12, -320);
  await page.waitForTimeout(250);
  check("up and down is the page's own scroll", at() === "" && (await page.evaluate(() => scrollY)) > 150, `scrolled ${await page.evaluate(() => Math.round(scrollY))}`);
  await draw(330, 300, -240, 90);
  check("half way down the page too, still gliding and a little slanted", await lands("/week"), at());
  await open("");
  await draw(60, 300, 200, 4, { hold: true });
  const gives = await moved();
  await touch("touchEnd");
  await page.waitForTimeout(450);
  check("with nothing beside it the page gives a little and comes back", gives > 20 && gives < 90 && at() === "" && (await moved()) === 0, `gave ${Math.round(gives)} px`);
  await draw(W - 8, 300, -260, 4);
  await page.waitForTimeout(400);
  check("the screen's edge is the phone's", at() === "", at());

  await open("/focus");
  const tiles = await middle(page, ".place-tiles");
  await draw(300, tiles[1], -200, 3);
  await page.waitForTimeout(500);
  const along = () => page.locator(".place-tiles").evaluate((e) => Math.round(e.scrollLeft));
  check("a row that moves sideways moves", at() === "/focus" && (await along()) > 40, `${at()} ${await along()} px along`);
  const was = await along();
  await draw(90, tiles[1], 120, 3);
  await page.waitForTimeout(500);
  check("and back, the page where it was", at() === "/focus" && (await along()) < was, `${at()} ${await along()} px along`);
  // The row is in the middle of the screen: where it has no more to show, the finger is the page's (AUDIT 342).
  const atEnd = async (end) => {
    await open("/focus");
    await page.locator(".place-tiles").evaluate((e, end) => e.scrollTo({ left: end ? e.scrollWidth : 0, behavior: "instant" }), end);
    await page.waitForTimeout(400);
  };
  await atEnd(false);
  await draw(90, tiles[1], 230, 3, { hold: true });
  const followed = await moved();
  await touch("touchEnd");
  check("at the row's start, to the right, the page follows the finger and the calendar opens", followed > 180 && (await lands("/week")), `${Math.round(followed)} px, ${at()}`);
  await atEnd(true);
  await draw(310, tiles[1], -230, 3);
  check("at its end, to the left, the Community opens", await lands("/community"), at());
  await open("/focus");
  const go = await middle(page, ".tab-focus");
  await draw(go[0], go[1], -72, 0, { ms: 260 });
  check("slid along the bar from Let's go, the calendar opens and no session starts", await lands("/week"), at());
  await open("/courses", 700);
  const you = await middle(page, ".tabbar a:last-of-type");
  const today = await middle(page, ".tabbar a:first-of-type");
  await draw(today[0], today[1], you[0] - today[0], 0, { ms: 420, steps: 20 });
  check("from any page, slid to the bar's end, You opens", await lands("/you"), at());
  await draw(you[0], you[1], -30, 0, { ms: 200 });
  await page.waitForTimeout(500);
  check("slid and let go on the place one is in, nothing opens", at() === "/you" && !(await page.locator(".tab-lens").count()), at());
  const calendar = await middle(page, '.tabbar a[href$="/week"]');
  await touch("touchStart", ...calendar);
  await touch("touchEnd");
  check("a tap on the bar is a tap", await lands("/week"), at());

  await open("/week", 3200);
  const sent = await page.evaluate(async (path) => {
    const at = Date.now();
    await fetch(`${path}/todo`, { method: "POST", body: new URLSearchParams({ line: "Bring the lab notes" }) });
    return at;
  }, new URL(BASE).pathname);
  await page.waitForTimeout(4200);
  await draw(60, 72, 250, 4, { hold: true });
  check("a line added a moment ago, the page coming in is of after it", await page.evaluate((at) => Number(document.querySelector("body > .pane")?.dataset.kept) > at, sent));
  await touch("touchEnd");
  await lands("");

  await open("/you", 2600);
  await draw(340, 700, -250, 5);
  check("You's pages are beside one another", await lands("/you/activities"), at());
  await page.goBack();
  await page.waitForTimeout(900);
  check("back, the page stands as it was", at() === "/you" && (await moved()) === 0 && !(await page.locator("body > .pane").count()), at());
  await open("");
  await page.locator(".topbar-add").click();
  await page.waitForTimeout(500);
  await draw(340, 200, -260, 4);
  await page.waitForTimeout(500);
  check("with a sheet open the page stays", at() === "", at());
  await context.close();
}

// The page coming in, at the end of its way, against the page itself: what differs is what one would see change.
async function same(colorScheme) {
  const { context, page, touch, draw, open } = await phone({ colorScheme });
  const eye = await (await browser.newContext()).newPage(); // a page of no app, whose rules would keep the pictures out
  for (const [from, y, side] of [["", 300, -1], ["/week", 72, -1], ["/focus", 240, -1], ["/community", 300, -1], ["/focus", 240, 1]]) {
    await open(from);
    await draw(side < 0 ? 360 : 33, y, side * 320, 5, { hold: true });
    await page.evaluate(([left, width]) => {
      for (const e of document.querySelectorAll("body > :is(main, .plan, .footer, .garden)")) e.style.transform = `translate3d(${left ? -width : width}px, 0, 0)`;
      document.querySelector("body > .pane").style.transform = "none";
    }, [side < 0, W]);
    await page.waitForTimeout(150);
    const clip = { x: 0, y: 48, width: W, height: H - 48 - 90 };
    const before = await page.screenshot({ clip });
    await touch("touchEnd");
    await page.waitForFunction((was) => location.pathname !== was, new URL(BASE + from).pathname, { timeout: 3000 });
    await page.waitForTimeout(900);
    const after = await page.screenshot({ clip });
    const share = await eye.evaluate(async ([a, b]) => {
      const read = async (data) => {
        const image = await createImageBitmap(await (await fetch(`data:image/png;base64,${data}`)).blob());
        const canvas = new OffscreenCanvas(image.width, image.height).getContext("2d");
        canvas.drawImage(image, 0, 0);
        return canvas.getImageData(0, 0, image.width, image.height).data;
      };
      const [x, z] = [await read(a), await read(b)];
      let many = 0;
      for (let i = 0; i < x.length; i += 4) if (Math.abs(x[i] - z[i]) + Math.abs(x[i + 1] - z[i + 1]) + Math.abs(x[i + 2] - z[i + 2]) > 72) many += 1;
      return (400 * many) / x.length;
    }, [before.toString("base64"), after.toString("base64")]).catch((error) => error.message);
    const to = new URL(page.url()).pathname.split("/").pop();
    check(`${colorScheme}: what comes in from ${from || "Today"} is the page that arrives, ${to === process.env.TOKEN ? "Today" : to}`, share < 2, `${typeof share === "number" ? share.toFixed(1) : share}% differs`);
  }
  await context.close();
}

async function cost() {
  const { context, page, cdp, draw, open } = await phone();
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
  const middleOf = (list) => [...list].sort((a, b) => a - b)[Math.floor(list.length / 2)];
  for (const [from, y] of [["", 300], ["/week", 72], ["/focus", 240], ["/community", 300]]) {
    await open(from, 4500);
    await page.evaluate(() => {
      window.gaps = [];
      let last = performance.now();
      const frame = (now) => {
        window.gaps.push(now - last);
        last = now;
        requestAnimationFrame(frame);
      };
      requestAnimationFrame(frame);
      window.left = 0;
      addEventListener("pagehide", () => sessionStorage.setItem("gaps", JSON.stringify([window.gaps, performance.timeOrigin + performance.now()])));
    });
    await draw(340, y, -240, 8, { ms: 320, steps: 20 });
    const ended = Date.now();
    await page.waitForFunction((was) => location.pathname !== was, new URL(BASE + from).pathname, { timeout: 5000 });
    await page.waitForTimeout(600);
    const [gaps] = await page.evaluate(() => JSON.parse(sessionStorage.getItem("gaps")));
    const painted = await page.evaluate(() => performance.timeOrigin + (performance.getEntriesByName("first-contentful-paint")[0]?.startTime || 0));
    const during = gaps.slice(2);
    console.log(`      four times slower, from ${from || "Today"}: a frame every ${middleOf(during).toFixed(0)} ms, the longest ${Math.max(...during).toFixed(0)} ms; the next page painted ${Math.round(painted - ended)} ms after the finger`);
  }
  await context.close();
}

try {
  if (process.env.ONLY !== "cost") await Promise.all([gestures(), same("dark"), same("light")]);
  if (process.env.ONLY !== "gestures") await cost();
} finally {
  await browser.close();
}
console.log(wrong ? `${wrong} did not hold` : "all held");
process.exitCode = wrong ? 1 : 0;
