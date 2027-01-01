// Every word of a plan's pages against what is really painted behind it, in every theme and, where a theme
// draws the sky of the hour, at eleven hours of the day (AUDIT 273). tests/test_palette.py works out the
// contrast of the themes' colours on their pages and cards; this looks at the pages: each is photographed at a
// phone's size without its letters, and each text's own colour is set against the pixels it stands on.
//
// It says, by theme, the kinds of text under what they need (WCAG 2: 4.5:1, or 3:1 when large), the lowest first:
// the ratio four fifths of the ground behind the words are over, at how many hours, the page, the element, its words.
// What is folded away, disabled, said only to a screen reader or covered by something else is left out. Ends with 1
// if anything is found.
//
// Not part of the Python tests: it needs Node.js and Playwright with Chromium (not a dependency of this project)
// and a running demo whose student wears a theme with a sky, as a new one does. Under two minutes.
//
//   cps demo --store <folder> --port 8830     # prints @alex's link
//   TOKEN=<alex> DEMO=http://localhost:8830 node benchmarks/legible.mjs
//
// THEMES="dark night,light sky" measures those only, ACCENT=blue in another colour than each theme's own,
// PAGES="/trends,/settings" other pages of the plan than these nine.

const { chromium } = await import(process.env.PLAYWRIGHT || "playwright");
const DEMO = process.env.DEMO || "http://localhost:8830";
const TOKEN = process.env.TOKEN;
if (!TOKEN) throw new Error("TOKEN (@alex's plan in the demo) is required");
const ACCENT = process.env.ACCENT || "auto";
const ALL = "light spark,light sky,light paper,light softday,light star,light sakura,light riviera,light matcha,light cafe,light snow,light neurons,dark evening,dark night,dark calm,dark graphite,dark dim,dark contrast,dark starnight,dark aurora,dark neuronsnight,dark sakuranight,dark rivieranight,dark matchanight,dark cafenight";
const THEMES = (process.env.THEMES || ALL).split(",").map((theme) => theme.trim().split(" "));
const PAGES = (process.env.PAGES ?? ",/week,/courses,/you,/cards,/community,/todo,/tips,/focus").split(",");
const HOURS = Array.from({ length: 11 }, (_x, n) => n * 36); // of the hundred skies in skies.css
const OF_THE_HOUR = ["spark", "sky", "evening", "night"];
const TOPS = [0, 700, 1400]; // how far down a page is scrolled for each picture

// The words on the screen: where each is, its colour, how large, what it is.
function words() {
  const colour = (said) => {
    const [, kind, numbers] = said.match(/^(rgba?|color\(srgb)[( ]([^)]+)\)/) || [];
    if (!kind) return null;
    const [r, g, b, a = 1] = numbers.split(/[ ,/]+/).filter(Boolean).map(Number);
    return kind.startsWith("rgb") ? [r, g, b, a] : [r * 255, g * 255, b * 255, a];
  };
  const found = [];
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const { currentNode: node } = walk;
    const element = node.parentElement;
    if (!node.textContent.trim() || element.closest("script, style, svg, math, [popover], .visually-hidden, .tour, .tabbar, :disabled, [aria-hidden=true]")) continue;
    if (!element.checkVisibility({ contentVisibilityAuto: true, visibilityProperty: true })) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    const box = range.getBoundingClientRect();
    if (box.width < 4 || box.height < 4 || box.top < 62 || box.bottom > innerHeight - 110 || box.left < 0 || box.right > innerWidth) continue;
    const seen = [0.1, 0.5, 0.9].every((x) => {
      const there = document.elementFromPoint(box.left + box.width * x, box.top + box.height / 2);
      return there && (element.contains(there) || there.contains(element));
    });
    const style = getComputedStyle(element);
    const ink = colour(style.color);
    if (!seen || !ink || style.clip !== "auto") continue; // clipped: a button's name, kept for a screen reader
    for (let up = element; up; up = up.parentElement) ink[3] *= Number(getComputedStyle(up).opacity);
    const size = parseFloat(style.fontSize);
    const what = `${element.tagName.toLowerCase()}${[...element.classList].slice(0, 2).map((c) => `.${c}`).join("")}`;
    const large = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700);
    found.push({ ink, box: [box.left, box.top, box.width, box.height].map(Math.round), large, what, says: node.textContent.trim().slice(0, 28) });
  }
  return found;
}

// Each text's contrast against the picture of the page without letters: those under what they need.
async function low([picture, texts]) {
  const image = new Image();
  image.src = `data:image/png;base64,${picture}`;
  await image.decode();
  const canvas = Object.assign(document.createElement("canvas"), { width: image.width, height: image.height });
  const context = canvas.getContext("2d", { willReadFrequently: true });
  context.drawImage(image, 0, 0);
  const light = (colour) => {
    const [r, g, b] = colour.map((c) => (c / 255 <= 0.03928 ? c / 255 / 12.92 : ((c / 255 + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  return texts.flatMap(({ ink, box: [x, y, w, h], large, what, says }) => {
    const { data } = context.getImageData(x, y, w, h);
    const ratios = [];
    for (let i = 0; i < data.length; i += 28) {
      const ground = [data[i], data[i + 1], data[i + 2]];
      const [over, under] = [light(ground.map((g, n) => ink[n] * ink[3] + g * (1 - ink[3]))), light(ground)].sort((a, b) => b - a);
      ratios.push((over + 0.05) / (under + 0.05));
    }
    const ratio = ratios.sort((a, b) => a - b)[Math.floor(ratios.length / 5)];
    return ratio < (large ? 3 : 4.5) - 0.03 ? [{ ratio, what, says }] : []; // the pixels are whole numbers
  });
}

const browser = await chromium.launch();
const found = new Map();
let read = 0;
let pictures = 0;
async function measure([mode, theme], path) {
  const context = await browser.newContext({ viewport: { width: 393, height: 852 }, isMobile: true, hasTouch: true, reducedMotion: "reduce", bypassCSP: true, serviceWorkers: "block" });
  const page = await context.newPage();
  const answer = await page.goto(`${DEMO}/p/${TOKEN}${path}`);
  if (answer.status() !== 200) throw new Error(`${path}: ${answer.status()}`);
  await page.addStyleTag({
    content: `*, *::before, *::after { transition: none !important; animation: none !important } .tour { display: none !important }
      html.no-letters * { color: transparent !important; -webkit-text-fill-color: transparent !important; caret-color: transparent !important }`,
  });
  await page.waitForTimeout(500);
  for (const hour of OF_THE_HOUR.includes(theme) ? HOURS : [124])
    for (const top of TOPS) {
      const texts = await page.evaluate(
        ([wear, look]) => {
          const root = document.documentElement;
          for (const [name, value] of Object.entries(look.attributes)) value ? root.setAttribute(name, value) : root.removeAttribute(name);
          scrollTo(0, look.top);
          const texts = new Function(`return (${wear})()`)();
          root.classList.add("no-letters");
          return texts;
        },
        [
          words.toString(),
          {
            top,
            attributes: {
              "data-theme": mode,
              "data-light": mode === "light" && theme !== "sky" && theme,
              "data-dark": mode === "dark" && theme !== "night" && theme,
              "data-accent": ACCENT !== "auto" && ACCENT,
              "data-hour": String(hour),
            },
          },
        ],
      );
      const picture = await page.screenshot();
      // What has moved meanwhile, as something above it arrived, is not where it was read.
      const after = await page.evaluate((read) => {
        document.documentElement.classList.remove("no-letters");
        return new Function(`return (${read})()`)().map((text) => `${text.says}${text.box}`);
      }, words.toString());
      const still = texts.filter((text) => after.includes(`${text.says}${text.box}`));
      read += still.length;
      pictures += 1;
      for (const text of await page.evaluate(low, [picture.toString("base64"), still])) {
        const key = `${mode} ${theme} | ${path || "/"} ${text.what}`;
        const was = found.get(key) || { ...text, hours: new Set() };
        found.set(key, { ...(text.ratio < was.ratio ? text : was), hours: was.hours.add(hour) });
      }
    }
  await context.close();
}
const queue = THEMES.flatMap((theme) => PAGES.map((path) => [theme, path]));
await Promise.all(
  Array.from({ length: 5 }, async () => {
    while (queue.length) await measure(...queue.shift());
  }),
);
await browser.close();

console.log(`${read} texts in ${pictures} pictures of ${PAGES.length} pages, ${THEMES.length} themes`);
for (const [mode, theme] of THEMES) {
  const mine = [...found].filter(([key]) => key.startsWith(`${mode} ${theme} |`)).sort((a, b) => a[1].ratio - b[1].ratio);
  console.log(`${mode} ${theme}: ${mine.length || "nothing"} under what it needs`);
  for (const [key, { ratio, hours, says }] of mine) console.log(`  ${ratio.toFixed(2)}  ${String(hours.size).padStart(2)} h  ${key.split(" | ")[1]}  «${says}»`);
}
process.exit(found.size ? 1 : 0);
