// The phone's bar and its keyboard (AUDIT 311). Since iOS 26 an iPhone may keep the keyboard's height taken off the
// screen once the keyboard is gone, on this page and on those opened after it (WebKit bug 297779, open again in iOS 27):
// what is fixed to the screen's bottom, the bar, then stands a keyboard above it while the page is scrolled. Nothing in
// a style sheet says so, and only reopening the app cured it. Three defences, each for when the one before was not enough:
//
// - while words are typed the bar is away: it is of no use there, and it is what was left behind;
// - once the keyboard has gone the page is scrolled by a pixel and back, and the bar laid out again, which makes the
//   phone measure its screen; and a page is left with no field open, so that the next one starts from a whole screen;
// - if the numbers still say that the bar is not at the screen's bottom, it is moved there by what is missing.
//
// The keyboard is told by what it covers: a field with the focus, and the part in view a good deal shorter than before.

const root = document.documentElement;
const view = window.visualViewport;
const bar = document.querySelector(".tabbar");
const COVERS = 120; // px: more than a browser's own bars take as they come and go, less than any keyboard
const FIELDS = 'input:not([type="checkbox"], [type="radio"], [type="range"], [type="file"], [type="button"], [type="submit"], [type="color"]), textarea, select, [contenteditable=""], [contenteditable="true"]';
const installed = matchMedia("(display-mode: standalone), (display-mode: fullscreen)").matches || navigator.standalone === true;

// How much too high something fixed at the bottom is drawn: `edge` is where its lower edge is, `gap` how far from the
// screen's bottom it belongs, `top` and `tall` the part in view, `whole` its height with no keyboard. A small distance
// counts only while a keyboard's height is missing: by itself it is a browser's own bar, or a page pulled past its end.
export function stranded({ edge, gap, top, tall, whole }) {
  const missing = Math.round(top + whole - gap - edge);
  return Math.abs(missing) < (whole - tall > COVERS ? 2 : COVERS) ? 0 : missing;
}

if (bar && view) {
  const writing = () => document.activeElement?.matches?.(FIELDS) === true;
  const zoomed = () => view.width < innerWidth - 2; // two fingers: the part in view is a part of the page
  // The screen's height at this width with nothing over it, as known since the app was opened: a page that starts
  // with a keyboard's height missing does not know better by itself.
  const key = () => `cps-whole:${innerWidth}`;
  let whole = 0;
  const learn = () => {
    let known = 0;
    try { known = Number(sessionStorage.getItem(key())) || 0; } catch { /* a private window: this page's own */ }
    whole = installed ? Math.max(known, innerHeight, view.height) : innerHeight;
    try { if (installed) sessionStorage.setItem(key(), String(whole)); } catch { /* as above */ }
  };

  let healed = false; // whether a keyboard's leaving has been seen to: this page's, or that of the one before
  let nudged = 0; // when the page was last scrolled from here: that scroll asks for nothing
  let settling = 0;

  const typed = () => {
    if (zoomed()) return;
    const open = writing() && Math.max(whole, innerHeight) - view.height > COVERS;
    if (open) healed = false;
    root.toggleAttribute("data-typing", open);
  };

  const place = () => {
    if (writing() || zoomed()) return;
    const down = Number.parseFloat(bar.style.getPropertyValue("--bar-down")) || 0;
    const style = getComputedStyle(bar);
    if (style.display === "none") return;
    const missing = stranded({
      edge: bar.getBoundingClientRect().bottom - down,
      gap: Number.parseFloat(style.bottom) || 0,
      top: view.offsetTop,
      tall: view.height,
      whole,
    });
    if (missing !== down) bar.style.setProperty("--bar-down", `${missing}px`);
  };

  const short = () => view.offsetTop > 2 || whole - view.height > 2;

  const heal = () => {
    if (writing() || zoomed()) return;
    if (!healed && short()) {
      nudged = Date.now();
      const step = scrollY > 0 ? -1 : 1;
      scrollBy({ top: step, behavior: "instant" });
      scrollBy({ top: -step, behavior: "instant" });
      bar.style.display = "none";
      void bar.offsetHeight;
      bar.style.display = "";
    }
    healed = true; // once a keyboard: what a pixel did not put right, `place` does, wherever the page goes
    requestAnimationFrame(place);
  };

  const settle = (wait = 160) => {
    clearTimeout(settling);
    settling = setTimeout(() => { typed(); heal(); }, wait);
  };

  let drawing = 0;
  const moved = () => {
    if (!short() && healed && !bar.style.getPropertyValue("--bar-down")) return; // a sound page is left alone
    if (!drawing) drawing = requestAnimationFrame(() => { drawing = 0; place(); });
    if (Date.now() - nudged > 300) settle();
  };

  learn();
  view.addEventListener("resize", () => { if (!writing()) learn(); typed(); settle(); });
  view.addEventListener("scroll", moved);
  addEventListener("scroll", moved, { passive: true });
  addEventListener("focusin", () => { typed(); setTimeout(typed, 350); });
  addEventListener("focusout", () => settle(260)); // from one field to the next the keyboard stays
  addEventListener("pageshow", () => { learn(); settle(); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden) settle(); });
  addEventListener("orientationchange", () => { bar.style.removeProperty("--bar-down"); settle(400); });
  // A link tapped with a field still open: the keyboard goes before the page does.
  document.addEventListener("click", (event) => {
    if (event.target.closest?.("a[href]") && writing()) document.activeElement.blur();
  });
  addEventListener("pagehide", () => { if (writing()) document.activeElement.blur(); });
  settle();
}
