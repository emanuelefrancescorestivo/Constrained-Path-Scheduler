// What the service worker does with a plan's screens (DECISIONS.md D325), played out in Node with a browser
// made of paper: a network that answers what each scene says, caches in memory, a clock that can be moved.
// Run by tests/test_fresh_pages.py; by hand, `node tests/worker_scenes.mjs`. Says each scene's name, and
// what was wrong, and ends with 1 if anything was.
import { readFileSync } from "node:fs";
import vm from "node:vm";

const ORIGIN = "https://repetita.test";
const PLAN = `${ORIGIN}/p/aplan`;
const source = readFileSync(new URL("../src/cps/web/static/sw.js", import.meta.url), "utf8");
const page = (says, name = says, release = "") => new Response(`<!doctype html><html lang="en" data-page="${name}">${says}</html>`, {
  headers: { "Content-Type": "text/html", ...(name ? { "X-Page": name } : {}), ...(release ? { "X-Release": release } : {}) },
});

function browser() {
  const heard = {};
  const asked = []; // every request that reached the network, as "GET /path [header]"
  const told = []; // what the worker said to the page open, unasked
  const numbers = []; // what it put on the app's icon (D427)
  // Its day begins at noon: a minute later is the same day whatever the machine's clock says (a run on
  // the stroke of midnight had copies of "yesterday", AUDIT 294).
  let shift = new Date().setHours(12, 0, 0, 0) - Date.now();
  class Clock extends Date {
    constructor(...given) { super(...(given.length ? given : [Date.now() + shift])); }
    static now() { return Date.now() + shift; }
  }
  const address = (request) => new URL(typeof request === "string" ? request : request.url, ORIGIN).href;
  const stores = new Map();
  const cache = () => {
    const kept = new Map();
    return {
      match: async (request) => kept.get(address(request))?.clone(),
      put: async (request, response) => void kept.set(address(request), response),
      delete: async (request) => kept.delete(address(request)),
      keys: async () => [...kept.keys()].map((url) => new Request(url)),
      addAll: async (list) => Promise.all(list.map(async (r) => kept.set(address(r), await world.fetch(r)))),
    };
  };
  const caches = {
    open: async (name) => stores.get(name) || stores.set(name, cache()).get(name),
    delete: async (name) => stores.delete(name),
    keys: async () => [...stores.keys()],
    match: async (request, { cacheName } = {}) => {
      for (const [name, one] of stores) {
        const found = !cacheName || cacheName === name ? await one.match(request) : null;
        if (found) return found;
      }
      return undefined;
    },
  };
  const world = {
    updates: 0, // how many times the worker asked for its next release
    answer: () => page("something"),
    fetch: async (request, options = {}) => {
      const url = new URL(address(request));
      const headers = new Headers(options.headers || request.headers || {});
      const more = ["X-Renew", "X-Ahead"].filter((h) => headers.has(h)).map((h) => ` ${h}=${headers.get(h)}`).join("");
      asked.push(`GET ${url.pathname}${more}`);
      const said = await world.answer(url.pathname, headers);
      if (said instanceof Error) throw said;
      return said;
    },
  };
  const self = {
    location: `${ORIGIN}/sw.js?lang=en`,
    addEventListener: (kind, what) => void (heard[kind] = what),
    skipWaiting: async () => {},
    clients: { claim: async () => {}, matchAll: async () => [{ postMessage: (what) => told.push(what) }] }, // one page open
    registration: { showNotification: async () => {}, update: async () => void (world.updates += 1) },
    navigator: { setAppBadge: async (n) => void numbers.push(n), clearAppBadge: async () => void numbers.push(0) },
  };
  self.location = new URL(self.location);
  // The browser stops a worker that has nothing to do, and starts it anew: only what is in the caches stays.
  const start = () =>
    vm.runInNewContext(source, {
      self, caches, fetch: world.fetch, Date: Clock, URL, Request, Response, Headers, Promise, Map, console,
      encodeURIComponent, setTimeout: (what, ms) => setTimeout(what, ms).unref(), Number, String, Math,
    });
  start();
  const happen = async (kind, event) => {
    const waits = [];
    event.waitUntil = (promise) => waits.push(promise);
    heard[kind](event);
    return { settled: async () => { while (waits.length) await waits.shift(); } };
  };
  return {
    asked, told, numbers, caches, world, start,
    later: (ms) => (shift += ms),
    // A request as the page or the student makes it: what is shown, and what goes on behind it.
    async open(path, { method = "GET", mode = "navigate", headers = {}, cache: how = "default" } = {}) {
      let shown;
      const request = { url: ORIGIN + path, method, mode, headers: new Headers(headers), cache: how };
      const { settled } = await happen("fetch", { request, respondWith: (promise) => (shown = promise) });
      const response = await shown;
      return { response, text: response ? await response.clone().text() : null, settled };
    },
    async tell(data) {
      let said;
      const { settled } = await happen("message", { data, ports: [{ postMessage: (what) => (said = what) }] });
      await settled();
      return said;
    },
    push: async (more = {}) => (await happen("push", { data: { json: () => ({ title: "x", ...more }) } })).settled(),
  };
}

let wrong = 0;
function expect(what, is, should) {
  if (JSON.stringify(is) === JSON.stringify(should)) return;
  wrong += 1;
  console.log(`  FAIL ${what}: ${JSON.stringify(is)}, not ${JSON.stringify(should)}`);
}
async function scene(name, play) {
  console.log(name);
  await play(browser());
}
const opened = async (b, path) => {
  const seen = await b.open(path);
  await seen.settled();
  return seen;
};

await scene("a screen is shown from its copy, and asked for again behind it", async (b) => {
  b.world.answer = () => page("one");
  expect("the first time", (await opened(b, "/p/aplan")).text.includes("data-kept"), false);
  b.later(60_000);
  b.world.answer = (_path, headers) => (headers.get("X-Renew") === "one" ? new Response(null, { status: 204 }) : page("one"));
  const again = await opened(b, "/p/aplan");
  expect("the second", [again.text.includes(">one<"), /<html class="settled" data-kept="\d+" lang/.test(again.text)], [true, true]);
  expect("asked", b.asked, ["GET /p/aplan", "GET /p/aplan X-Renew=one"]);
  expect("the page is told", await b.tell({ renewed: { address: PLAN, page: "one" } }), "same");
});

await scene("one that has changed is shown new when loaded again, with nothing more asked", async (b) => {
  b.world.answer = () => page("one");
  await opened(b, "/p/aplan");
  b.later(60_000);
  b.world.answer = () => page("two");
  expect("the copy first", (await opened(b, "/p/aplan")).text.includes(">one<"), true);
  expect("the page is told", await b.tell({ renewed: { address: PLAN, page: "one" } }), "changed");
  expect("loaded again", (await b.open("/p/aplan", { cache: "no-cache" })).text.includes(">two<"), true);
  expect("the new one is told it is the last", await b.tell({ renewed: { address: PLAN, page: "two" } }), "same");
  expect("asked", b.asked.length, 2);
  b.later(60_000);
  expect("the student's own reload asks the server", (await b.open("/p/aplan", { cache: "no-cache" })).text.includes("data-kept"), false);
});

await scene("what is sent from this device drops every copy", async (b) => {
  b.world.answer = (path) => page(path);
  await opened(b, "/p/aplan");
  await opened(b, "/p/aplan/you");
  b.later(60_000);
  await (await b.open("/p/aplan/tasks", { method: "POST", mode: "cors" })).settled();
  b.later(10_000);
  expect("the next is the server's", (await opened(b, "/p/aplan/you")).text.includes("data-kept"), false);
  b.later(10_000);
  await (await b.open("/p/aplan/focus/beat", { method: "POST", mode: "cors" })).settled();
  expect("a timer's heartbeat drops none", (await b.open("/p/aplan/you")).text.includes("data-kept"), true);
  await b.push();
  b.later(10_000);
  expect("a notification does", (await b.open("/p/aplan/you")).text.includes("data-kept"), false);
});

await scene("an answer asked for before something was sent is not kept after it", async (b) => {
  let arrive;
  b.world.answer = () => new Promise((resolve) => (arrive = () => resolve(page("before"))));
  const going = b.tell({ ahead: [`${PLAN}/week`] });
  await new Promise((r) => setTimeout(r, 10));
  await (await b.open("/p/aplan/tasks", { method: "POST", mode: "cors" })).settled();
  arrive();
  await going;
  b.start();
  b.world.answer = () => page("after");
  expect("shown", (await opened(b, "/p/aplan/week")).text.includes(">after<"), true);
});

await scene("nor is one from before, by a worker started anew", async (b) => {
  b.world.answer = () => page("before");
  await opened(b, "/p/aplan");
  b.later(60_000);
  await (await b.open("/p/aplan/tasks", { method: "POST", mode: "cors" })).settled();
  b.start();
  b.world.answer = () => page("after");
  expect("shown", (await opened(b, "/p/aplan")).text.includes(">after<"), true);
  b.later(60_000);
  b.world.answer = () => page("later still");
  expect("its copy, asked for again", (await opened(b, "/p/aplan")).text.includes(">after<"), true);
  b.start();
  expect("the page is told all the same", await b.tell({ renewed: { address: PLAN, page: "after" } }), "changed");
});

// AUDIT 258: half an hour after a release a phone still showed the app as it was, tab after tab.
await scene("a new release drops every copy of the last one, and asks for its worker", async (b) => {
  b.world.answer = (path) => page(`${path} old`, `${path} old`, "v6");
  for (const place of ["", "/week", "/you"]) await opened(b, `/p/aplan${place}`);
  expect("nothing to ask for yet", b.world.updates, 0);
  b.later(60_000);
  b.world.answer = (path) => page(`${path} new`, `${path} new`, "abcdef0123");
  expect("the copy first", (await opened(b, "/p/aplan")).text.includes("/p/aplan old<"), true);
  expect("the page is told", await b.tell({ renewed: { address: PLAN, page: "/p/aplan old" } }), "changed");
  expect("loaded again", (await b.open("/p/aplan", { cache: "no-cache" })).text.includes("/p/aplan new<"), true);
  expect("another tab is the new one at once", (await opened(b, "/p/aplan/week")).text.includes("/week new<"), true);
  expect("its worker is asked for, once", b.world.updates, 1);
  b.later(60_000);
  expect("and its own copies are shown", (await opened(b, "/p/aplan/week")).text.includes("data-kept"), true);
});

// D331: Community said what was new, and every screen kept before it still counts it on its tab.
await scene("a page that changed what the others say as it opened drops their copies", async (b) => {
  b.world.answer = (path) => page(`${path} with a 3`);
  for (const place of ["", "/week"]) await opened(b, `/p/aplan${place}`);
  b.later(60_000);
  const seen = () => { const said = page("three new things", ""); said.headers.set("X-Changed", "1"); return said; };
  b.world.answer = (path) => (path.endsWith("/community") ? seen() : page(`${path} with none`));
  expect("asked of the server", (await opened(b, "/p/aplan/community")).text.includes("data-kept"), false);
  expect("Today, without the number", (await opened(b, "/p/aplan")).text.includes("/p/aplan with none<"), true);
  expect("the calendar too", (await opened(b, "/p/aplan/week")).text.includes("/week with none<"), true);
});

await scene("yesterday's copy is not shown", async (b) => {
  b.world.answer = () => page("yesterday");
  await opened(b, "/p/aplan");
  b.later(24 * 3600_000);
  b.world.answer = () => page("today");
  expect("shown", (await opened(b, "/p/aplan")).text.includes(">today<"), true);
});

await scene("the app's front door is Today, with nothing asked", async (b) => {
  const { response } = await b.open("/p/aplan/open");
  expect("goes", [response.status, response.headers.get("location"), b.asked.length], [303, PLAN, 0]);
});

await scene("a file named under a version is fetched once, a part of one is the browser's own", async (b) => {
  b.world.answer = () => new Response("body {}", { headers: { "Content-Type": "text/css" } });
  for (let i = 0; i < 3; i += 1) await b.open("/static/v/0123456789/style.css", { mode: "no-cors" });
  expect("asked", b.asked, ["GET /static/v/0123456789/style.css"]);
  const sound = await b.open("/static/v/0123456789/sounds/rain.mp3", { mode: "no-cors", headers: { range: "bytes=0-" } });
  expect("not taken", sound.response, undefined);
});

await scene("the screens a tab away are asked for ahead, unless the server is busy", async (b) => {
  b.world.answer = (path) => (path.endsWith("/community") ? new Response(null, { status: 503 }) : page(path));
  const all = ["/week", "/courses", "/community", "/you"].map((place) => PLAN + place);
  await b.tell({ ahead: all });
  const some = ["GET /p/aplan/week X-Ahead=1", "GET /p/aplan/courses X-Ahead=1", "GET /p/aplan/community X-Ahead=1"];
  expect("asked", b.asked, some);
  await b.tell({ ahead: all });
  expect("not again at once", b.asked.length, 3);
  b.later(61_000);
  b.world.answer = (path) => page(path);
  await b.tell({ ahead: all });
  expect("later, those missing", b.asked.slice(3), ["GET /p/aplan/community X-Ahead=1", "GET /p/aplan/you X-Ahead=1"]);
  expect("shown", (await opened(b, "/p/aplan/you")).text.includes("data-kept"), true);
  b.later(24 * 3600_000);
  b.world.answer = () => new TypeError("no network");
  expect("there the day after with no network, never opened", (await opened(b, "/p/aplan/courses")).text.includes("/courses<"), true);
});

// D401: after a tick the place that came in beside this one was as it had been before it, for up to a minute.
await scene("the places beside a page are asked for again as soon as something was sent", async (b) => {
  b.world.answer = (path) => page(path);
  const two = [`${PLAN}/week`, `${PLAN}/focus`];
  expect("the page is told they are there", await b.tell({ beside: two }), "there");
  expect("asked", b.asked, ["GET /p/aplan/week X-Ahead=1", "GET /p/aplan/focus X-Ahead=1"]);
  expect("nothing asked while their copies are good", [await b.tell({ beside: two }), b.asked.length], ["there", 2]);
  await (await b.open("/p/aplan/todo", { method: "POST", mode: "cors" })).settled();
  expect("the page open hears that they are not", b.told, [{ written: true }]);
  b.later(2600);
  b.world.answer = (path) => page(`${path} after`);
  await b.tell({ beside: two });
  expect("so they are asked for anew", (await opened(b, "/p/aplan/week")).text.includes("/week after<"), true);
  await (await b.open("/p/aplan/focus/beat", { method: "POST", mode: "cors" })).settled();
  expect("a timer's heartbeat says nothing", b.told.length, 1);
});

await scene("a tab touched is asked for before the tap ends, once", async (b) => {
  b.world.answer = (path) => page(path);
  const going = b.tell({ tap: `${PLAN}/week` });
  const { text, settled } = await b.open("/p/aplan/week");
  await going;
  await settled();
  expect("shown", text.includes("data-kept"), true);
  expect("asked", b.asked, ["GET /p/aplan/week X-Ahead=tap"]);
});

await scene("a page the server does not name is never shown from a copy", async (b) => {
  b.world.answer = () => page("a round", "");
  await opened(b, "/p/aplan/play/quiz");
  b.later(60_000);
  b.world.answer = () => page("another round", "");
  expect("shown", (await opened(b, "/p/aplan/play/quiz")).text.includes(">another round<"), true);
});

await scene("with no network, the last copy of a page, and the page is told", async (b) => {
  b.world.answer = () => page("kept");
  await opened(b, "/p/aplan");
  await opened(b, "/p/aplan/news");
  b.later(60_000);
  b.world.answer = () => new TypeError("no network");
  expect("Today", (await opened(b, "/p/aplan")).text.includes(">kept<"), true);
  expect("told", await b.tell({ again: { address: PLAN, page: "kept" } }), "offline");
  expect("another page", (await opened(b, "/p/aplan/news")).text.includes(">kept<"), true);
});

await scene("a plan that is gone takes its copies with it", async (b) => {
  b.world.answer = (path) => page(path);
  await opened(b, "/p/aplan");
  await opened(b, "/p/another");
  await b.tell({ forget: "aplan" });
  const left = [];
  for (const name of await b.caches.keys()) for (const r of await (await b.caches.open(name)).keys()) left.push(new URL(r.url).pathname);
  expect("left", [...new Set(left)], ["/p/another"]);
  b.later(60_000);
  b.world.answer = () => new Response("no such plan", { status: 404 });
  expect("another, deleted elsewhere", (await opened(b, "/p/another")).text.includes("data-kept"), true);
  expect("told", await b.tell({ renewed: { address: `${ORIGIN}/p/another`, page: "/p/another" } }), "changed");
  expect("loaded again", (await b.open("/p/another", { cache: "no-cache" })).response.status, 404);
});

await scene("a notification brings the number for the icon, and one without it leaves the icon as it is", async (b) => {
  await b.push({ left: 2 });
  await b.push();
  await b.push({ left: 0 });
  expect("on the icon", b.numbers, [2, 0]);
});

console.log(wrong ? `${wrong} wrong` : "all as told");
process.exit(wrong ? 1 : 0);
