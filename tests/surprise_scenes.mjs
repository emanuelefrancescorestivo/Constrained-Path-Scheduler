// What the script that draws a look does (DECISIONS.md D338), played out in Node with a browser made of paper: a
// window with its storage, pages opened one after another in it, a clock that can be moved, chance from a seed.
// Run by tests/test_surprise.py, which gives it the server's own `data-looks`. Says each scene's name, and what
// was wrong, and ends with 1 if anything was.
import { readFileSync } from "node:fs";
import vm from "node:vm";

const looks = process.argv[2];
const { light, dark, accents, same, own } = JSON.parse(looks);
const source = readFileSync(new URL("../src/cps/web/static/surprise.js", import.meta.url), "utf8");

// A device: what it keeps for all its windows, its clock, its chance (mulberry32, seeded).
function phone({ seed = 338, home = false, touch = home, blocked = false } = {}) {
  let shift = 0;
  let state = seed;
  const random = () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const store = () => {
    const kept = new Map();
    return { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => void kept.set(k, String(v)), removeItem: (k) => void kept.delete(k) };
  };
  const device = store();
  const now = () => 1_800_000_000_000 + shift;

  // A window: its own storage, and the pages opened in it.
  const window = () => {
    const own = store();
    const open = ({ kept = true, canvas = false, own_look = {} } = {}) => {
      const element = (attributes = {}) => {
        const has = new Map(Object.entries(attributes));
        const name = (key) => `data-${key.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`;
        return {
          setAttribute: (k, v) => void has.set(k, String(v)),
          getAttribute: (k) => has.get(k) ?? null,
          removeAttribute: (k) => void has.delete(k),
          matches: (what) => what === "link" && has.has("href"),
          get content() { return has.get("content"); },
          set content(v) { has.set("content", v); },
          dataset: new Proxy({}, {
            get: (_o, key) => has.get(name(key)),
            set: (_o, key, value) => (has.set(name(key), String(value)), true),
            deleteProperty: (_o, key) => (has.delete(name(key)), true),
          }),
        };
      };
      const root = element({ "data-hour": "100", ...own_look, ...(kept ? { "data-page": "0123" } : {}) });
      const parts = {
        scheme: element({ content: "light dark" }),
        bands: [element({ content: "#ffffff" }), element({ content: "#0e1013" })],
        marks: [element({ href: "/icon/week-3-100-auto.svg" }), element({ src: "/icon/week-3-100-auto.svg" })],
        body: element(),
      };
      const heard = {};
      const listen = (kind, what) => void (heard[kind] ??= []).push(what);
      const page = { reloads: 0, writing: false, sheet: false, running: false, hidden: false };
      const document = {
        currentScript: { dataset: { looks } },
        documentElement: root,
        body: parts.body,
        get hidden() { return page.hidden; },
        get activeElement() { return { matches: () => page.writing }; },
        addEventListener: listen,
        querySelector: (what) =>
          what.includes("color-scheme") ? parts.scheme : what.includes("popover-open") ? (page.sheet || (page.running && what.includes("main.live")) ? {} : null) : what === "canvas" ? (canvas ? {} : null)
            : what.startsWith("img") ? parts.marks[1] : null,
        querySelectorAll: (what) => (what.includes("theme-color") ? parts.bands : what.includes("live-icon") ? parts.marks : []),
      };
      const storage = (one) => ({ configurable: true, get: () => { if (blocked) throw new Error("blocked"); return one; } });
      const world = {
        document, JSON, Object, Math: Object.assign(Object.create(Math), { floor: Math.floor, random }), Number, String, Boolean, Date: { now }, console,
        MutationObserver: class { observe() {} disconnect() {} },
        matchMedia: (what) => ({ matches: what.includes("standalone") ? home : what.includes("coarse") ? touch : false }),
        navigator: { standalone: home }, addEventListener: listen, location: { reload: () => void (page.reloads += 1) },
      };
      world.window = Object.defineProperties({}, { sessionStorage: storage(own), localStorage: storage(device) });
      vm.runInNewContext(source, world);
      const happen = (kind, event = {}) => (heard[kind] || []).forEach((what) => what(event));
      happen("DOMContentLoaded");
      return Object.assign(page, {
        parts, root,
        look: () => root.dataset.drawn,
        leave: () => { page.hidden = true; happen("visibilitychange"); },
        back: () => { page.hidden = false; happen("visibilitychange"); },
        // Another page of the app opened: this one goes, and is out of sight, in the order browsers say it.
        go: () => { happen("pagehide"); page.hidden = true; happen("visibilitychange"); },
        again: () => { page.hidden = false; happen("pageshow", { persisted: true }); },
        // A tap on something that has these attributes, or stands in what has them.
        tap: (...names) => happen("click", { target: { closest: (what) => (names.some((name) => what === `[${name}]`) ? element() : null) } }),
      });
    };
    return { open, own };
  };
  return { window, device, later: (ms) => void (shift += ms) };
}

let wrong = 0;
let current = "";
const expect = (what, got, wanted) => {
  if (JSON.stringify(got) === JSON.stringify(wanted)) return;
  wrong += 1;
  console.log(`  ✗ ${current}: ${what}: ${JSON.stringify(got)}, not ${JSON.stringify(wanted)}`);
};
const scene = (name, play) => {
  current = name;
  console.log(name);
  play();
};
const MINUTE = 60_000;
const side = (mode) => (mode === "dark" ? dark : light);
// The app's mark in the look's colour, or in the sky's of the hour where the look's follows it (D339).
const marks = (page) => page.parts.marks.map((m) => m.getAttribute("href") ?? m.getAttribute("src"));
const colour = (look) => {
  const [, theme, accent] = look.split(" ");
  return accent === "auto" ? own[theme] || "" : accent;
};
const marked = (look) => Array(2).fill(`/icon/week-3-${colour(look) || 100}-${look.split(" ")[0]}.svg`);

scene("each opening is another look, and none comes back before all the others have come", () => {
  const all = (Object.keys(light).length + Object.keys(dark).length) * accents.length - same.length;
  let near = 0;
  for (let seed = 1; seed <= 20; seed++) {
    const p = phone({ seed });
    let before = "";
    for (let deck = 0; deck < 3; deck++) {
      const seen = new Set();
      for (let n = 0; n < all; n++) {
        const drawn = p.window().open().look();
        const [mode, theme, accent] = drawn.split(" ");
        const there = Object.hasOwn(side(mode), theme) && accents.includes(accent) && !(accent === "auto" && same.includes(theme));
        if (!there) expect(`opening ${n}`, drawn, "a look there is, by its one name");
        if (drawn === before) expect(`opening ${n}`, drawn, "another look");
        if (theme === before.split(" ")[1] || accent === before.split(" ")[2]) near += 1;
        seen.add(drawn);
        before = drawn;
      }
      expect(`deck ${deck} of phone ${seed}`, seen.size, all);
    }
  }
  const openings = 20 * 3 * all;
  expect("nearly always another theme and another colour", near < openings / 50, true);
  console.log(`  ${all} looks; the same theme or colour twice in a row ${near} times in ${openings} openings`);
});

scene("a window keeps its look from page to page, and says it all over the page", () => {
  const w = phone().window();
  const first = w.open();
  const [mode, theme, accent] = first.look().split(" ");
  expect("the side", first.root.dataset.theme, mode);
  const plain = { light: "sky", dark: "night" }[mode];
  expect("the theme", first.root.dataset[mode] ?? plain, theme);
  expect("none of the other side's", first.root.dataset[mode === "dark" ? "light" : "dark"], undefined);
  expect("the colour", first.root.dataset.accent ?? "auto", accent);
  expect("what the browser draws itself", first.parts.scheme.content, mode);
  for (const band of first.parts.bands) expect("the band behind the clock", band.content, side(mode)[theme]);
  expect("the marks", marks(first), marked(first.look()));
  const { iconMode, iconLight, iconDark } = first.parts.body.dataset;
  expect("and those to come", [iconMode, iconLight, iconDark], [mode, colour(first.look()), colour(first.look())]);
  first.go();
  const second = w.open({ own_look: { "data-light": "star", "data-dark": "starnight", "data-accent": "teal" } });
  expect("the next page", second.look(), first.look());
  expect("whatever the student's own", second.root.dataset[mode] ?? plain, theme);
});

scene("the app on a phone's home screen is another look each time it is come back to", () => {
  const p = phone({ home: true });
  const page = p.window().open();
  const seen = [page.look()];
  for (let n = 0; n < 5; n++) {
    page.leave();
    p.later(3000);
    page.back();
    seen.push(page.look());
    expect("its mark", marks(page), marked(page.look()));
  }
  expect("six looks", new Set(seen).size, 6);
});

scene("a page of it opened from another is not an opening", () => {
  const p = phone({ home: true });
  const w = p.window();
  const first = w.open();
  first.go();
  p.later(4000); // a slow network
  const second = w.open();
  expect("the same look", second.look(), first.look());
  second.leave();
  p.later(5000);
  second.back();
  const now = second.look();
  expect("come back to: another", now !== first.look(), true);
  second.go();
  first.again();
  expect("the browser's Back, to a page kept in the look before", first.look(), now);
});

scene("closed by the phone while out of sight, it opens in another look", () => {
  const p = phone({ home: true });
  const w = p.window();
  const first = w.open();
  first.leave();
  p.later(MINUTE);
  expect("another", w.open().look() !== first.look(), true);
});

scene("a tab is another look after half an hour away, not before", () => {
  for (const touch of [false, true]) {
    const p = phone({ touch });
    const page = p.window().open();
    const first = page.look();
    page.leave();
    p.later(29 * MINUTE);
    page.back();
    expect("after 29 minutes", page.look(), first);
    page.leave();
    p.later(31 * MINUTE);
    page.back();
    expect("after 31", page.look() !== first, true);
  }
});

scene("an app installed on a computer is a window among others: half an hour too", () => {
  const p = phone({ home: true, touch: false });
  const page = p.window().open();
  const first = page.look();
  page.leave();
  p.later(5 * MINUTE);
  page.back();
  expect("covered by another window", page.look(), first);
});

scene("nothing changes under what is being done", () => {
  const p = phone({ home: true });
  const round = p.window().open({ kept: false });
  const first = round.look();
  round.leave();
  round.back();
  expect("a game's round, a card, a running session", round.look(), first);
  const page = p.window().open();
  for (const doing of ["writing", "sheet", "running"]) { // a session is started in place, on a page that is kept
    const was = page.look();
    page[doing] = true;
    page.leave();
    page.back();
    expect(doing, page.look(), was);
    page[doing] = false;
  }
  page.leave();
  page.back();
  expect("then it does", page.reloads, 0);
});

scene("a tap draws another look on Appearance's own button, and nowhere else", () => {
  const page = phone().window().open({ kept: false });
  const first = page.look();
  // What the games, the cards and the lists carry: a round of Fill the gap was "data-draw" once (AUDIT 301).
  for (const names of [["data-draw", "data-quiz", "data-gap"], ["data-pick"], ["data-round"], ["data-answer"], ["data-drawn-look"], []]) {
    page.tap(...names);
    expect(`a tap on ${names.join(", ") || "the page"}`, page.look(), first);
  }
  page.tap("data-draw-look");
  expect("Draw another", page.look() !== first, true);
});

scene("what a script has drawn is drawn anew with its page", () => {
  const p = phone({ home: true });
  const w = p.window();
  const garden = w.open({ canvas: true });
  const first = garden.look();
  garden.leave();
  garden.back();
  expect("the page is loaded again", garden.reloads, 1);
  expect("in another look", w.open({ canvas: true }).look() !== first, true);
});

scene("a look there is no more is drawn anew; with nothing to keep one in, the device's own stays", () => {
  const w = phone().window();
  for (const old of ['"dark plaid rose"', '"light dim rose"', '"light toString rose"', '{"mode":"dark"}', "nonsense", "7"]) {
    w.own.setItem("cps:look", old);
    const [mode, theme] = w.open().look().split(" ");
    expect(old, Object.keys(side(mode)).includes(theme), true);
  }
  const page = phone({ blocked: true }).window().open();
  expect("blocked", [page.look(), page.root.dataset.theme], [undefined, undefined]);
});

process.exit(wrong ? 1 : 0);
