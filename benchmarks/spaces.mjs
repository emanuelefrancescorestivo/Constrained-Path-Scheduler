// The spaces of every page of the hosted app, measured in Chromium at a phone's size, as a touch
// screen draws it, and at a laptop's (AUDIT 227): what stands nearer to something than it should.
//
// Every kind of page the demo links to is found by following its links, then measured. What is folded
// away, hidden or on Spark's tour is left out. It says, by rule, the element, how many pages have it and
// where to see one:
// - sideways: a page wider than its screen;
// - edge: words nearer than 9 px to the screen's side (a card stands at 10 on a phone);
// - inside: words nearer than 7 px to the side of the card that holds them, or 5 to its top or foot;
// - under: a button, a field, a switch or a card less than 4 px under the words over it;
// - panes: two cards less than 6 px one under the other;
// - head: a title as near to what stands above it as to what it heads;
// - over: words written over other words;
// - title: a title or a back button running into the bar, the header's sprout or each other;
// - end: a page's last words under the phone's tab bar;
// - below: something to tap that stays under that bar, however far the page, or what scrolls in it, goes;
// - lands: a point of the page that a link of the app leads to, its head behind the bar at the top (AUDIT 264);
// - off: something to tap that goes past the side of the screen, where nothing scrolls to it (AUDIT 265).
// The calendar is measured in each of its four views, with the row of courses its button shows (AUDIT 255).
// A finding is something to look at, not always a defect: the chapters of What's new touch on purpose.
//
// Not part of the Python tests: it needs Node.js and Playwright with Chromium (not a dependency of this
// project) and a running demo. About a minute.
//
//   cps demo --store <folder> --port 8830     # prints @alex's link
//   TOKEN=<alex> DEMO=http://localhost:8830 node benchmarks/spaces.mjs
//
// ONLY=<a pattern> measures the pages whose address matches; LOCALE=fr-FR says the language of the front's.
// SIZE=large (or smallest) first gives the plan that size of text and icons (D329), SPEAK=fr that language; the
// demo's student keeps both. PHONE=360 measures a narrower phone than the usual 393 points.

const { chromium } = await import(process.env.PLAYWRIGHT || "playwright");
const DEMO = process.env.DEMO || "http://localhost:8830";
const TOKEN = process.env.TOKEN;
if (!TOKEN) throw new Error("TOKEN (@alex's plan in the demo) is required");
const ONLY = new RegExp(process.env.ONLY || "");
for (const [path, field, value] of [["size", "size", process.env.SIZE], ["language", "lang", process.env.SPEAK]])
  if (value) await fetch(`${DEMO}/p/${TOKEN}/${path}`, { method: "POST", body: new URLSearchParams({ [field]: value }), redirect: "manual" });

// ---------------------------------------------------------------- every kind of page, one address each
const kind = (u) =>
  u
    .replaceAll(TOKEN, "T")
    .replace(/\?.*$/, (q) => "?" + [...new URLSearchParams(q)].map(([k]) => k).join("&"))
    .replace(/\/u\/[^/?]+/, "/u/H")
    .replace(/\/(cards|post|groups|methods|s\/T)\/([A-Za-z0-9_-]{6,})(?=\/|\?|$)/g, "/$1/X")
    .replace(/\d+/g, "N");
const queue = ["/", `/p/${TOKEN}`, `/p/${TOKEN}/week`, `/p/${TOKEN}/you`, `/p/${TOKEN}/settings`, "/new", "/account/signin"];
const seen = new Set(queue.map(kind));
const pages = [];
const points = new Map(); // what the links with a "#" lead to, by kind of page
while (queue.length) {
  await Promise.all(
    queue.splice(0, 12).map(async (u) => {
      const answer = await fetch(DEMO + u, { redirect: "manual", headers: { "accept-language": "en" } });
      const next = answer.headers.get("location");
      const html = (answer.headers.get("content-type") || "").includes("text/html") ? await answer.text() : "";
      if (html && answer.status < 300) pages.push([kind(u), u]);
      if (answer.status >= 500) console.log("ERROR", answer.status, kind(u));
      for (const [, there, id] of html.matchAll(/href="([^"#]*)#([A-Za-z][\w-]*)"/g)) {
        const k = kind((there || u).replaceAll("&amp;", "&"));
        points.set(k, (points.get(k) || new Set()).add(id));
      }
      for (const href of [next, ...[...html.matchAll(/href="([^"#]+)/g)].map((m) => m[1].replaceAll("&amp;", "&"))]) {
        if (!href?.startsWith("/") || /^\/(static|\/)|\?lang|signout|\.(css|js|svg|png|webp|jpg|woff2|ics|csv|json|webmanifest)(\?|$)/.test(href)) continue;
        const k = kind(href);
        if (!seen.has(k)) {
          seen.add(k);
          queue.push(href);
        }
      }
    }),
  );
}

// ---------------------------------------------------------------- one page, in the browser
function measure(points) {
  const out = [];
  const W = document.documentElement.clientWidth;
  const main = document.querySelector("main, [role=main]") || document.body;
  const skip = ".tour, [popover], .map-stage, .landing-story, .hero, svg, canvas, .cal, .visually-hidden, .ns-lights, .gift-stage, .podium, .code-pin, .scroll-fig, .leaflet-container, .sem-scroll, select";
  const name = (e) => e.tagName.toLowerCase() + [...e.classList].slice(0, 2).map((c) => "." + c).join("");
  const vis = (e) => e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) && !e.closest(skip);
  const say = (rule, e, more) => out.push([rule, name(e), more]);
  const clear = (c) => c === "transparent" || /[,/]\s*0(\.0+)?\)$/.test(c);
  const cut = (e) => {
    for (let n = e; n && n !== main; n = n.parentElement) if (/auto|scroll|hidden|clip/.test(getComputedStyle(n).overflowX) && n.scrollWidth > n.clientWidth + 2) return true;
    return false;
  };
  // What can be seen of a line: a name cut short with "…", or a column that scrolls, goes on past its box.
  const shown = (r, e) => {
    let { left, right, top, bottom } = r;
    for (let n = e; n && n !== main; n = n.parentElement) {
      if (getComputedStyle(n).overflowX === "visible") continue;
      const q = n.getBoundingClientRect();
      [left, right, top, bottom] = [Math.max(left, q.left), Math.min(right, q.right), Math.max(top, q.top), Math.min(bottom, q.bottom)];
    }
    return { left, right, top, bottom };
  };
  if (document.documentElement.scrollWidth > W + 1) say("sideways", main, `${document.documentElement.scrollWidth} px in ${W}`);
  const words = [];
  for (const walk = document.createTreeWalker(main, NodeFilter.SHOW_TEXT); walk.nextNode(); ) {
    const t = walk.currentNode, e = t.parentElement;
    if (!t.data.trim() || !vis(e)) continue;
    const range = document.createRange();
    range.selectNodeContents(t);
    for (const r of range.getClientRects()) {
      const seen = shown(r, e);
      if (seen.right - seen.left > 2 && seen.bottom - seen.top > 6) words.push([seen, e, t.data.trim().slice(0, 28)]);
    }
  }
  const control = (e) => e.closest(".btn, .pill, input, textarea, select, button, summary, .badge, label.check, .act");
  const pane = (e) => e.closest(".card, fieldset:not(.bare)");
  for (const [r, e, t] of words) {
    if (cut(e)) continue;
    if (r.left < 9 && r.right > 0) say("edge", e, `"${t}" at ${r.left.toFixed(0)}`);
    const card = pane(e);
    if (!card || control(e)) continue;
    const q = card.getBoundingClientRect();
    const near = { left: r.left - q.left, right: q.right - r.right, top: r.top - q.top, foot: q.bottom - r.bottom };
    for (const [side, d] of Object.entries(near)) if (d < (side === "left" || side === "right" ? 7 : 5)) say("inside", e, `"${t}" ${d.toFixed(0)} px from the ${side} of ${name(card)}`);
  }
  for (let i = 0; i < words.length; i++)
    for (let j = i + 1; j < Math.min(words.length, i + 40); j++) {
      const [a, ea, ta] = words[i], [b, eb, tb] = words[j];
      if (ea === eb || ea.contains(eb) || eb.contains(ea)) continue;
      if (ea.closest("math") && ea.closest("math") === eb.closest("math")) continue; // a hat stands over its letter
      if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 4 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 8) say("over", eb, `"${tb}" over "${ta}"`);
    }
  const things = [...main.querySelectorAll(".btn, textarea, select, label.check, .pills, input:not([type=checkbox], [type=radio], [type=hidden]), .card, fieldset:not(.bare)")].filter(vis);
  for (const e of things) {
    const q = e.getBoundingClientRect();
    if (q.height < 8 || q.width < 20) continue;
    const over = words.filter(([r, w]) => !e.contains(w) && !control(w) && r.bottom <= q.top + 3 && r.right > q.left + 2 && r.left < q.right - 2).map(([r, w, t]) => [q.top - r.bottom, w, t]).sort((a, b) => a[0] - b[0])[0];
    if (over && over[0] < 4 && !over[1].closest("label, legend, h1, h2, h3")) say("under", e, `${over[0].toFixed(0)} px under "${over[2]}"`);
  }
  const cards = things.filter((e) => e.matches(".card, fieldset"));
  cards.forEach((a, i) =>
    cards.slice(i + 1, i + 4).forEach((b) => {
      const p = a.getBoundingClientRect(), q = b.getBoundingClientRect(), gap = q.top - p.bottom;
      if (!a.contains(b) && gap > -3 && gap < 6 && q.left < p.right && p.left < q.right) say("panes", b, `${gap.toFixed(0)} px under ${name(a)}`);
    }),
  );
  // A title stands nearer to what it heads than to what is above it.
  for (const h of main.querySelectorAll("h2, h3, .section-title, .w-head")) {
    if (!vis(h) || h.parentElement.closest(".section-title, .w-head, .post-head")) continue; // a post: who, then what
    if (cut(h) || h.previousElementSibling?.matches(".code-kicker, .sci-step, .strength")) continue; // the small line that opens it
    const q = h.getBoundingClientRect(), above = [...words].filter(([r, w]) => !h.contains(w) && r.bottom <= q.top + 2 && r.right > q.left && r.left < q.right).map(([r]) => r.bottom), below = words.filter(([r, w]) => !h.contains(w) && r.top >= q.bottom - 2 && r.right > q.left && r.left < q.right).map(([r]) => r.top);
    if (!above.length || !below.length) continue;
    const up = q.top - Math.max(...above), down = Math.min(...below) - q.bottom;
    if (up < 14 && up < down + 4) say("head", h, `"${h.textContent.trim().replace(/\s+/g, " ").slice(0, 28)}" ${up.toFixed(0)} px under what is above it, ${down.toFixed(0)} over its own`);
  }
  const box = (s) => [...document.querySelectorAll(s)].filter((e) => e.checkVisibility()).map((e) => e.getBoundingClientRect())[0];
  const back = box("main .back a, [role=main] .back a"), h1 = main.querySelector("h1:not(.visually-hidden)"), sprout = box(".g-sprout"), bar = box("body:not(.has-sidebar) .topbar, .tabbar + .topbar") || (W < 1100 ? box(".topbar") : null);
  if (h1?.checkVisibility() && !h1.closest(skip)) {
    const range = document.createRange();
    range.selectNodeContents(h1);
    const right = Math.max(...[...range.getClientRects()].map((r) => r.right)), q = h1.getBoundingClientRect();
    if (sprout && W < 900 && right > sprout.left && q.top < sprout.bottom && q.bottom > sprout.top) say("title", h1, "into the sprout");
    if (back && back.bottom > q.top && back.top < q.bottom) say("title", h1, "into the back button");
  }
  if (back && bar && back.top < bar.bottom + 4) say("title", h1 || main, "the back button at the bar");
  if (bar)
    for (const e of points.map((id) => document.getElementById(id))) {
      if (!e || !vis(e)) continue;
      e.scrollIntoView({ block: "start", behavior: "instant" }); // as a link to it does, margins and all
      const top = e.getBoundingClientRect().top;
      if (top < bar.height - 1) say("lands", e, `#${e.id} ${(bar.height - top).toFixed(0)} px behind the bar at the top`);
    }
  window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "instant" });
  const tab = box(".tabbar"), last = Math.max(0, ...[...document.querySelectorAll("main *, [role=main] *, footer *")].filter((e) => vis(e) && !e.children.length && e.textContent.trim()).map((e) => e.getBoundingClientRect().bottom));
  if (tab && last > tab.top - 4) say("end", main, `${(last - tab.top).toFixed(0)} px under the tab bar`);
  const scrolls = (e) => /auto|scroll/.test(getComputedStyle(e).overflowX) || (e.parentElement ? scrolls(e.parentElement) : false);
  for (const e of document.querySelectorAll("a[href], button, input:not([type=hidden]), select, textarea, summary")) {
    if (e.closest(".tour, [popover], svg, .visually-hidden") || !e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) || scrolls(e)) continue;
    const q = e.getBoundingClientRect(), past = Math.max(q.right - W, -q.left);
    if (q.height > 3 && q.width > 3 && past > 1 && past < q.width) say("off", e, `"${(e.textContent.trim() || e.getAttribute("aria-label") || e.name || "").slice(0, 28)}" ${past.toFixed(0)} px past the side`);
  }
  if (tab)
    for (const e of document.querySelectorAll("a[href], button, input:not([type=hidden]), select, textarea, summary, label")) {
      if (e.closest(".tabbar, .tour, [popover]") || !e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue;
      e.scrollIntoView({ block: "center", inline: "center", behavior: "instant" });
      const q = e.getBoundingClientRect();
      if (q.height > 3 && q.width > 3 && q.height < tab.top && q.bottom > tab.top + 2) say("below", e, `"${(e.textContent.trim() || e.getAttribute("aria-label") || e.name || "").slice(0, 28)}" ${(q.bottom - tab.top).toFixed(0)} px under the bar's top`);
    }
  return out;
}

// The calendar's four views (Day, 3 Days, Week, Month) are one address.
const steps = pages.flatMap(([k, u]) => (k === "/p/T/week" ? ["1", "3", "7", "30"].map((view) => [`${k} (${view})`, u, view]) : [[k, u]]));

const browser = await chromium.launch(process.env.CHROMIUM ? { executablePath: process.env.CHROMIUM } : {});
for (const [size, options] of [
  ["phone", { viewport: { width: Number(process.env.PHONE || 393), height: 793 }, isMobile: true, hasTouch: true }],
  ["laptop", { viewport: { width: 1280, height: 800 } }],
]) {
  const context = await browser.newContext({ ...options, locale: process.env.LOCALE || "en-GB", serviceWorkers: "block" });
  const list = steps.filter(([k]) => ONLY.test(k)), found = new Map();
  let at = 0;
  await Promise.all(
    [...Array(6)].map(async () => {
      while (at < list.length) {
        const [k, u, view] = list[at++], page = await context.newPage();
        try {
          await page.goto(DEMO + u, { timeout: 15_000 });
          // What is far down a long feed is not laid out until it is near: laid out here.
          await page.evaluate(() => {
            const sheet = [...document.styleSheets].find((s) => s.href?.includes("style.css"));
            sheet?.insertRule("* { content-visibility: visible !important; }", sheet.cssRules.length);
          });
          await page.waitForTimeout(400); // Today packs its two columns again once the posts have their height
          if (view) {
            await page.evaluate((v) => {
              document.querySelector("[data-tour-skip]")?.click();
              const pick = document.querySelector(".board-bar select");
              pick.value = v;
              pick.dispatchEvent(new Event("change", { bubbles: true }));
            }, view);
            await page.waitForTimeout(700);
            await page.evaluate(() => {
              const courses = document.querySelector(".legend-toggle");
              if (courses?.checkVisibility() && courses.getAttribute("aria-pressed") === "false") courses.click();
            });
          }
          for (const [rule, who, more] of await page.evaluate(measure, [...(points.get(kind(u)) || [])])) {
            const key = `${rule} | ${who}`;
            if (!found.has(key)) found.set(key, { pages: new Set(), more });
            found.get(key).pages.add(k);
          }
        } catch (error) {
          console.log("not measured:", k, String(error).split("\n")[0]);
        }
        await page.close();
      }
    }),
  );
  console.log(`\n${size}: ${list.length} pages, ${found.size} things to look at`);
  for (const [key, { pages: where, more }] of [...found].sort()) console.log(`  ${key} | ${where.size} page${where.size > 1 ? "s" : ""}, ${[...where][0]} | ${more}`);
  await context.close();
}
await browser.close();
