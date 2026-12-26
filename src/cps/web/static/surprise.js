// A look drawn at random each time the app is opened (DECISIONS.md D338), for whoever chose "Surprise me"
// in Appearance: light or dark, one of that side's themes, and a colour. It runs in the head, before the
// style sheet has painted anything, so a page never shows in one look and turns into another. What there is
// to draw from, and the colour each theme has at a page's very top (D315), are the server's, in `data-looks`.
// It is a deck, not a die: no look comes back on this device before all the others have come. The draw stays
// here: the pages a phone keeps (D325) are the same in every look, and the server hears of one only when it is
// chosen to stay.
//
// An opening is a new window or tab; the app on a phone's home screen, each time it is come back to; a tab,
// after half an hour away. Never while something is written or a sheet is open, nor on a page that is not
// kept: a game's round, a flashcard, a running session, which stay as they were left.
(() => {
  const { light, dark, accents, same, own } = JSON.parse(document.currentScript.dataset.looks);
  const root = document.documentElement;
  const NOW = "cps:look"; // this window's, until the next opening
  const DECK = "cps:look:deck"; // the last one drawn on this device, and those not seen yet
  const LEFT = "cps:look:left"; // when the app went out of sight in this window
  const AWAY = 30 * 60_000; // ms after which a tab come back to counts as opened

  let window_, device;
  try {
    window_ = window.sessionStorage;
    device = window.localStorage;
    window_.getItem(NOW);
  } catch {
    return; // nothing may be kept, so every page would be another look: the device's own light or dark, then
  }
  const kept = (store, key) => {
    try {
      return JSON.parse(store.getItem(key));
    } catch {
      return null;
    }
  };
  const keep = (store, key, value) => {
    try {
      store.setItem(key, JSON.stringify(value));
    } catch {
      /* full: drawn again at the next page */
    }
  };
  // Every look, "dark dim rose"; a theme whose own colour ("auto") is one of the others' has it once.
  const all = Object.entries({ light, dark }).flatMap(([mode, themes]) =>
    Object.keys(themes).flatMap((theme) =>
      accents.filter((accent) => accent !== "auto" || !same.includes(theme)).map((accent) => `${mode} ${theme} ${accent}`),
    ),
  );

  function draw() {
    const { last = "", left = [] } = kept(device, DECK) || {};
    let deck = left.filter((look) => all.includes(look)); // an update may have taken a theme away
    if (!deck.length) deck = all;
    const [, theme, accent] = last.split(" ");
    // Another theme and another colour than the last; near the end of the deck, whatever there is.
    const other = deck.filter((look) => !look.includes(` ${theme} `));
    const apart = other.filter((look) => !look.endsWith(` ${accent}`));
    const from = [apart, other, deck].find((some) => some.length);
    const drawn = from[Math.floor(Math.random() * from.length)];
    keep(device, DECK, { last: drawn, left: deck.filter((look) => look !== drawn) });
    keep(window_, NOW, drawn);
    return drawn;
  }

  function wear(drawn) {
    const [mode, theme, accent] = drawn.split(" ");
    const say = (name, value) => (value ? root.setAttribute(name, value) : root.removeAttribute(name));
    root.dataset.theme = mode;
    // The style sheet's own start, the sky, the night and the hour's accent, are no attribute at all.
    say("data-light", mode === "light" && theme !== "sky" && theme);
    say("data-dark", mode === "dark" && theme !== "night" && theme);
    say("data-accent", accent !== "auto" && accent);
    root.dataset.drawn = drawn;
    document.querySelector('meta[name="color-scheme"]').content = mode;
    for (const band of document.querySelectorAll('meta[name="theme-color"]')) band.content = { light, dark }[mode][theme];
    marks();
  }

  // The app's mark, on the page and on its tab, is the look's: for its side, and in its colour (D339) or, where
  // that follows the day, in the sky's of the hour. ui.js moves it on with the day, by what the body says; pwa.js
  // has the icon to install follow.
  function marks() {
    const [mode, theme, accent] = root.dataset.drawn.split(" ");
    const colour = accent === "auto" ? own[theme] || "" : accent;
    if (document.body) Object.assign(document.body.dataset, { iconMode: mode, iconLight: colour, iconDark: colour });
    for (const mark of document.querySelectorAll("[data-live-icon]")) {
      const name = mark.matches("link") ? "href" : "src";
      const drawn = mark
        .getAttribute(name)
        .replace(/([^-]+)-(?:auto|light|dark)\.svg$/, (_all, was) => `${colour || root.dataset.hour || was}-${mode}.svg`);
      if (drawn !== mark.getAttribute(name)) mark.setAttribute(name, drawn);
    }
  }

  const installed = () =>
    (navigator.standalone || matchMedia("(display-mode: standalone)").matches) && matchMedia("(pointer: coarse)").matches;
  const opened = (left) => Boolean(left) && (installed() || Date.now() - left > AWAY);
  const busy = () =>
    !root.dataset.page ||
    Boolean(document.querySelector("main.live, :popover-open, dialog[open]")) || // a session started in place, too
    Boolean(document.activeElement?.matches("input, textarea, select, [contenteditable]"));

  let look = kept(window_, NOW);
  if (!all.includes(look) || opened(kept(window_, LEFT))) look = draw();
  window_.removeItem(LEFT);
  wear(look);

  // The mark at the top of the page is there before the page is: in its colours as soon as it is.
  const coming = new MutationObserver(() => {
    marks();
    if (document.querySelector("img[data-live-icon]")) coming.disconnect();
  });
  coming.observe(root, { childList: true, subtree: true });
  document.addEventListener("DOMContentLoaded", () => {
    coming.disconnect();
    marks();
    tell();
  });

  function change() {
    look = draw();
    // What a script has drawn on a canvas, the garden or a card to share, is drawn anew with its page.
    if (document.querySelector("canvas")) return location.reload();
    wear(look);
    tell();
  }

  // Going to another page of the app also puts this one out of sight: the app is not left.
  let going = false;
  addEventListener("pagehide", () => {
    going = true;
    window_.removeItem(LEFT);
  });
  addEventListener("pageshow", (event) => {
    going = false;
    const now = kept(window_, NOW);
    if (event.persisted && all.includes(now)) wear((look = now)); // back to a page kept as it was, perhaps in the look before
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      if (!going) keep(window_, LEFT, Date.now());
      return;
    }
    const left = kept(window_, LEFT);
    window_.removeItem(LEFT);
    if (opened(left) && !busy()) change();
  });

  // Appearance: which look this is, among the swatches too, and what "Keep this one" and a tap on a swatch keep.
  function tell() {
    const card = document.querySelector("[data-drawn-look]");
    if (!card) return;
    const [, theme, accent] = look.split(" ");
    for (const button of document.querySelectorAll(".swatch-btn, .accent-btn")) {
      if ([theme, accent].includes(button.value)) button.setAttribute("aria-pressed", "true");
      else button.removeAttribute("aria-pressed");
    }
    const names = [`.swatch-btn[value="${theme}"] b`, `.accent-btn[value="${accent}"] small`];
    for (const [kind, name] of [["theme", theme], ["accent", accent]]) {
      document.querySelector(`[data-reel="${kind}"]`)?.replaceChildren(swatch(kind, name)); // the reel at rest
    }
    card.querySelector("b").textContent = names.map((name) => document.querySelector(name).textContent).join(" · ");
    for (const field of document.querySelectorAll('input[name="drawn"]')) field.value = look;
    card.hidden = false;
  }
  document.addEventListener("click", (event) => {
    const button = event.target.closest?.("[data-draw-look]"); // Appearance's, and nothing else's (AUDIT 301)
    if (button) roll(button);
  });

  // D349: another look is drawn as on a reel: themes and colours roll by in two small windows and stop on it,
  // then the page takes it, once. Only the windows move (a page that flashed through looks would hurt some
  // eyes), nothing is won or lost, and where motion is reduced the look is simply there.
  function roll(button) {
    const strips = [...document.querySelectorAll("[data-reel]")];
    const still = root.dataset.motion === "reduce" || matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (still || strips.length !== 2 || !strips[0].animate || document.querySelector("canvas")) return change();
    const before = look.split(" ");
    look = draw();
    const [, theme, accent] = look.split(" ");
    const names = { theme: [...Object.keys(light), ...Object.keys(dark)], accent: accents.filter((name) => name !== "auto") };
    const last = { theme: [before[1], theme], accent: [before[2], accent] };
    button.disabled = true;
    const rolling = strips.map((strip, i) => {
      const kind = strip.dataset.reel;
      const pool = names[kind].filter((name) => !last[kind].includes(name)).sort(() => Math.random() - 0.5);
      const shown = [last[kind][0], ...pool.slice(0, 6 + 2 * i), last[kind][1]];
      strip.replaceChildren(...shown.map((name) => swatch(kind, name)));
      const far = `translateY(-${(100 * (shown.length - 1)) / shown.length}%)`;
      return strip.animate([{ transform: "none" }, { transform: far }], { duration: 900 + 450 * i, easing: "cubic-bezier(.2, .7, .2, 1)", fill: "forwards" });
    });
    Promise.all(rolling.map((one) => one.finished))
      .catch(() => {})
      .then(() => {
        for (const one of rolling) one.cancel(); // `tell` leaves in each window what it stopped on
        button.disabled = false;
        navigator.vibrate?.(12);
        wear(look);
        tell();
      });
  }

  // A theme's swatch or a colour's dot; "auto" is the theme's own colour, or the hour's.
  function swatch(kind, name) {
    const cell = document.createElement("span");
    const mark = document.createElement("i");
    mark.className = kind === "theme" ? `swatch sw-${name}` : `accent-dot sw-${name === "auto" ? own[look.split(" ")[1]] || "auto" : name}`;
    cell.append(mark);
    return cell;
  }
})();
