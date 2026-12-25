// Which icon a phone or a computer is given to install (DECISIONS.md D74, D339), played out in Node with a browser made
// of paper: pages opened one after another on a device that keeps what it keeps, is dark or not, and has the app or not.
// Run by tests/test_icon.py. Says each scene's name, and what was wrong, and ends with 1 if anything was.
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync(new URL("../src/cps/web/static/pwa.js", import.meta.url), "utf8").replace(/^import .*$/m, "const t = (words) => words;");

const worn = (look) => {
  const colour = look.split(" ")[2].replace("auto", "");
  return { iconLight: colour, iconDark: colour };
};

// A device: Chrome or not, light or dark, with what it keeps.
function phone({ chrome = true, apple = false, blocked = false } = {}) {
  const kept = new Map();
  const device = { dark: false, kept };
  const store = { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => void kept.set(k, String(v)), removeItem: (k) => void kept.delete(k) };

  // A page opened on it, in the browser or, `home`, from the app's icon: the plan's side and its colour, by day and by
  // night where they differ, as the server wrote them, or the look drawn for this opening, as surprise.js does.
  device.open = ({ theme, colour, by = [colour, colour], drawn, home = false } = {}) => {
    const element = (attributes) => ({
      hidden: false,
      dataset: { iconHow: attributes["data-icon-how"] },
      getAttribute: (k) => attributes[k] ?? null,
      setAttribute: (k, v) => void (attributes[k] = v),
      matches: (what) => what === "link" && "href" in attributes,
      get href() { return new URL(attributes.href, "https://app.example").href; },
    });
    const manifest = element({ href: "/p/abc/manifest.webmanifest" });
    const touch = element({ href: "/static/v/0123456789/icons/apple-touch-icon.png" });
    const picture = element({ src: "/static/v/0123456789/icons/icon-192.png" });
    const lines = ["add", "again", "offer", "drawn"].map((how) => element({ "data-icon-how": how }));
    const root = { lang: "en", dataset: { ...(theme && { theme }), ...(drawn && { drawn, theme: drawn.split(" ")[0] }) }, classList: { add() {}, remove() {} } };
    const heard = {};
    const listen = (kind, what) => void (heard[kind] ??= []).push(what);
    const document = {
      documentElement: root,
      body: { dataset: { plan: "abc", ...(by[0] && { iconLight: by[0] }), ...(by[1] && { iconDark: by[1] }), ...(drawn && worn(drawn)) } },
      addEventListener() {},
      querySelector: (what) => (what.includes("manifest") ? manifest : null),
      querySelectorAll: (what) => (what.includes("apple-touch-icon") ? [touch, picture] : what.includes("data-icon-how") ? lines : []),
    };
    const world = {
      document, JSON, Object, Boolean, URL, URLSearchParams, console, encodeURIComponent,
      navigator: { onLine: true, userAgent: apple ? "iPhone" : "", platform: "", maxTouchPoints: 0, standalone: home && apple },
      addEventListener: listen,
      MutationObserver: class {
        constructor(what) { this.what = what; }
        observe(of, { attributeFilter }) { if (of === root && attributeFilter.includes("data-drawn")) heard.look = [this.what]; }
      },
    };
    world.window = {
      ...(chrome && { onbeforeinstallprompt: null }),
      matchMedia: (what) => ({ get matches() { return what.includes("standalone") ? home : device.dark; }, addEventListener: (_kind, change) => listen("dark", change) }),
    };
    Object.defineProperty(world, "localStorage", { get: () => { if (blocked) throw new Error("blocked"); return store; } });
    vm.runInNewContext(source, world);
    const happen = (kind) => (heard[kind] || []).forEach((what) => what({ preventDefault() {} }));
    return {
      // What the browser is asked to install or to change to; what is added by hand and shown; the line in Appearance.
      asked: () => manifest.getAttribute("href").split("?")[1] ?? "",
      added: () => [touch.getAttribute("href"), picture.getAttribute("src")].map((to) => to.match(/^\/static\/v\/0123456789\/icons\/(?:apple-touch-icon|icon-192)(.*)\.png$/)?.[1]),
      says: () => lines.filter((line) => !line.hidden).map((line) => line.dataset.iconHow).join(" "),
      offered: () => happen("beforeinstallprompt"),
      installed: () => happen("appinstalled"),
      draw: (look) => { Object.assign(root.dataset, { drawn: look, theme: look.split(" ")[0] }); Object.assign(document.body.dataset, worn(look)); happen("look"); },
      night: () => { device.dark = !device.dark; happen("dark"); },
    };
  };
  return device;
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
const both = (end) => [end, end];

scene("the icon to add is the look's: its side, or the device's, and the colour chosen", () => {
  const p = phone();
  for (const [page, asked, end] of [
    [{}, "", ""],
    [{ theme: "dark" }, "look=dark", "-dark"],
    [{ colour: "rose" }, "colour=rose", "-rose"],
    [{ theme: "dark", colour: "rose" }, "look=dark&colour=rose", "-rose-dark"],
  ]) {
    const opened = p.open(page);
    expect(`asked for ${JSON.stringify(page)}`, opened.asked(), asked);
    expect("and added by hand", opened.added(), both(end));
    expect("Appearance says how to add it", opened.says(), "add");
  }
  // The Dim theme's own is amber, Star's is blue.
  expect("a colour by day", p.open({ by: ["blue", "amber"] }).asked(), "colour=blue");
  p.dark = true;
  expect("another by night", p.open({ by: ["blue", "amber"] }).asked(), "look=dark&colour=amber");
  expect("on a dark device", p.open({ colour: "teal" }).asked(), "look=dark&colour=teal");
  expect("a light plan stays light", p.open({ theme: "light", colour: "teal" }).asked(), "colour=teal");
});

scene("a drawn look's icon is the one to add, and another's once another is drawn", () => {
  const page = phone().open({ drawn: "dark dim violet" });
  expect("the drawn one", [page.asked(), page.added()], ["look=dark&colour=violet", both("-violet-dark")]);
  page.draw("light paper amber");
  expect("the next", [page.asked(), page.added()], ["colour=amber", both("-amber")]);
  page.draw("light sky auto");
  expect("the accent of the hour has no icon of its own", [page.asked(), page.added()], ["", both("")]);
});

scene("once installed, no look drawn after it asks the browser to change it", () => {
  const p = phone();
  const page = p.open({ drawn: "dark dim violet" });
  page.offered();
  page.installed();
  for (const home of [true, false]) {
    const later = p.open({ drawn: "light paper rose", home });
    expect("asked for", later.asked(), "look=dark&colour=violet");
    expect("shown", later.added(), both("-rose"));
    expect("said", later.says(), "drawn");
  }
});

scene("nor does the night; a colour chosen, or a side, does", () => {
  const p = phone();
  p.open().installed();
  const page = p.open({ home: true });
  page.night();
  expect("at night", [page.asked(), page.added()], ["", both("-dark")]);
  expect("a colour", p.open({ home: true, colour: "green" }).asked(), "colour=green");
  expect("a theme's, on the side the app has", p.open({ home: true, by: ["blue", "amber"] }).asked(), "colour=blue");
  expect("a side", p.open({ home: true, theme: "dark" }).asked(), "look=dark");
  expect("said", page.says(), "offer");
});

scene("removed from the device, the icon to add is the look's again", () => {
  const p = phone();
  p.open({ drawn: "dark dim violet" }).installed();
  const page = p.open({ drawn: "light paper rose" });
  page.offered(); // Chrome offers to install only what is not there
  expect("asked for", page.asked(), "colour=rose");
  expect("said on the next page", p.open({ drawn: "light paper rose" }).says(), "add");
});

scene("an app installed before its icon was kept has the white one, or the graphite one", () => {
  const p = phone();
  p.dark = true;
  expect("drawn", p.open({ home: true, drawn: "light paper rose" }).asked(), "look=dark");
  p.dark = false;
  expect("by day", p.open({ home: true }).asked(), "look=dark");
});

scene("an iPhone keeps the icon the app was added with, and Appearance says so", () => {
  const p = phone({ chrome: false, apple: true });
  expect("in Safari", p.open({ drawn: "light paper rose" }).says(), "add");
  const app = p.open({ home: true, drawn: "light paper rose" });
  expect("in the app", [app.says(), app.added()], ["again", both("-rose")]);
});

scene("with nothing to keep it in, the icon is the look's", () => {
  const page = phone({ blocked: true }).open({ drawn: "dark dim violet" });
  page.installed();
  expect("asked for", page.asked(), "look=dark&colour=violet");
});

process.exit(wrong ? 1 : 0);
