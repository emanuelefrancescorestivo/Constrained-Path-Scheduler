// A session kept in sight over the other apps (DECISIONS.md D358; the owner: "can we allow repetita to be a
// pip when on focus in order to swap onto apps like chatgpt for studying and pdf readers?"): the place, the
// clock and the step to do, above every other window. It knows nothing of the session: it shows the words the
// page says (`say`), and what is tapped there presses the page's own keys (`acts`). A browser slows the timers
// of a page nobody sees down to one a minute, and this page is one as soon as the student goes to another:
// `moved` hands it others to go by while it is kept in sight, and null when it no longer is.
//
// - On a computer, a window (Document Picture-in-Picture: Chrome and Edge since 116, Firefox since 151): a page
//   of ours, made from the card the server wrote (`#float-card`) and dressed by the page's own stylesheets.
// - In Safari and on Android, a video (Picture-in-Picture): the same place and clock drawn on a canvas, which is
//   what the video shows. It has no keys but the browser's own: a tap on pause is a pause, another is back to work.
// - An app opened from an iPhone's home screen may have neither (WebKit bug 303885): there the time left is in
//   the phone's music controls (sound.js, `onAir`).
import { scenery, stage } from "./places.js";
import { PHONE } from "./sound.js"; // an iPhone or an iPad

const SIZE = { width: 392, height: 236 }; // asked for once: the browser keeps the size it is given after
const FILM = { width: 640, height: 360 };

export function floats(page) {
  const { key } = page;
  if ("documentPictureInPicture" in window) return window_(page);
  const films = HTMLCanvasElement.prototype.captureStream && (document.pictureInPictureEnabled || HTMLVideoElement.prototype.webkitSetPresentationMode);
  // Not tried yet on a real iPhone: there the key is its owner's alone (`data-try`), who asked for it.
  if (films && !navigator.standalone && (!PHONE || "try" in key.dataset)) return film(page);
  return { say() {}, close() {}, keep() {} };
}

// -- a window ---------------------------------------------------------------------------------------
function window_({ key, card, how, scene, acts, moved }) {
  let view = null;
  let place = null;
  let unwanted = false; // closed while the student was in another app: it comes back only if asked for

  async function open() {
    let made;
    try {
      made = await window.documentPictureInPicture.requestWindow(SIZE);
    } catch {
      return; // asked without a tap, or refused by whoever keeps this computer
    }
    const { document: page } = made;
    for (const { name, value } of document.documentElement.attributes) if (name !== "style") page.documentElement.setAttribute(name, value);
    page.title = card.dataset.title;
    page.body.className = "is-float";
    page.body.hidden = true; // until it is dressed
    const dressed = [...document.querySelectorAll('link[rel="stylesheet"]')].map((sheet) => new Promise((done) => {
      page.head.append(Object.assign(page.createElement("link"), { rel: "stylesheet", href: sheet.href, onload: done, onerror: done }));
    }));
    page.body.append(page.importNode(card.content, true));
    page.addEventListener("click", ({ target }) => acts[target.closest("[data-act]")?.dataset.act]?.());
    made.addEventListener("pagehide", () => {
      if (view !== made) return;
      view = place = null;
      key.setAttribute("aria-pressed", "false");
      moved(null);
      setTimeout(() => (unwanted = document.hidden), 500); // not when it was the way back to the page
    });
    await Promise.all(dressed);
    if (made.closed) return;
    page.body.hidden = false;
    const canvas = page.querySelector("canvas");
    canvas.dataset.scene = scene();
    view = made;
    place = stage(canvas, how, made);
    key.setAttribute("aria-pressed", "true");
    moved(made);
  }

  key.hidden = false;
  key.addEventListener("click", () => (view ? view.close() : open()));
  return {
    // What the page says now: the words of each place in the card, empty for one not to be seen, and what is so.
    say(words, is) {
      const root = view?.document.querySelector(".float");
      if (!root) return;
      root.dataset.scene = scene(); // the colours of the place (D416)
      for (const at of root.querySelectorAll("[data-says]")) {
        const said = words[at.dataset.says] || "";
        if (at.textContent !== said) at.textContent = said;
        (at.closest("[data-with]") || at).hidden = !said;
      }
      for (const [name, on] of Object.entries(is)) root.classList.toggle(`is-${name}`, on);
      root.querySelector('[data-act="sound"]').setAttribute("aria-pressed", String(is.heard));
      place.show(scene());
    },
    close: () => view?.close(),
    // In the tap that opens a link in another tab. A tap opens one window, unless the browser itself opens the other,
    // as it does with a link: so the link goes first, and this a moment after.
    keep: () => view || unwanted || setTimeout(open, 50),
  };
}

// -- a video ----------------------------------------------------------------------------------------
function film({ key, card, how, scene, acts, moved }) {
  const canvas = Object.assign(document.createElement("canvas"), FILM);
  const c = canvas.getContext("2d");
  const course = card.content.querySelector(".float-course").textContent;
  const video = Object.assign(document.createElement("video"), { muted: true, playsInline: true, className: "float-film" });
  const { fontFamily: font } = getComputedStyle(document.body);
  let paint = null;
  let painted = "";
  let on = false;
  let resting = false;
  let shown = 0;
  let timers = null;

  function draw(words, is) {
    if (painted !== scene()) paint = scenery((painted = scene()), canvas.width, canvas.height);
    const { width: w, height: h } = canvas;
    paint(c, how().p);
    // Dark on the side of the words, as the page's own place is on a wide screen.
    const shade = c.createLinearGradient(0, 0, w, 0);
    shade.addColorStop(0, `rgb(6 8 20 / ${is.pausing ? 72 : 66}%)`);
    shade.addColorStop(1, `rgb(6 8 20 / ${is.pausing ? 58 : 6}%)`);
    c.fillStyle = shade;
    c.fillRect(0, 0, w, h);
    c.fillStyle = "white";
    const line = (text, weight, size, y) => {
      c.font = `${weight} ${size}px ${font}`;
      c.fillText(text, 36, y, w - 72);
    };
    line(course, 700, 34, 92);
    line(words.clock, 300, 132, 222);
    line(words.next, 600, 28, 272);
    c.globalAlpha = 0.35;
    c.fillRect(36, h - 44, w - 72, 6);
    c.globalAlpha = 1;
    c.fillRect(36, h - 44, (w - 72) * how().p, 6);
  }

  // It plays already when it is asked for: an iPhone takes it out of the page only in the tap itself, and only
  // while it can be seen, so it is two pixels of the page.
  video.setAttribute("aria-hidden", "true");
  key.after(video);

  function change(now) {
    if (now === on) return;
    on = now;
    key.setAttribute("aria-pressed", String(on));
    if (on) moved((timers = timersOf()));
    else {
      moved(null);
      timers?.close();
    }
  }
  video.addEventListener("enterpictureinpicture", () => change(true));
  video.addEventListener("leavepictureinpicture", () => change(false));
  video.addEventListener("webkitpresentationmodechanged", () => change(video.webkitPresentationMode === "picture-in-picture"));
  // Its own pause key: the session's. It goes on being shown, with the pause counted down in it.
  video.addEventListener("pause", () => {
    if (!on) return;
    (resting ? acts.resume : acts.pause)();
    video.play().catch(() => {});
  });

  key.hidden = false;
  key.addEventListener("click", async () => {
    try {
      if (on) await (document.exitPictureInPicture ? document.exitPictureInPicture() : video.webkitSetPresentationMode("inline"));
      else if (PHONE && video.webkitSupportsPresentationMode?.("picture-in-picture")) video.webkitSetPresentationMode("picture-in-picture");
      else await video.requestPictureInPicture();
    } catch (error) {
      // Not begun yet: the next tap finds it ready. Refused, though the browser said it could: the key goes.
      if (error?.name !== "InvalidStateError") key.hidden = true;
    }
  });

  return {
    say(words, is) {
      resting = is.pausing;
      if (!on && shown > 3) return; // the first seconds, for a picture to show before it is asked for
      shown += 1;
      draw(words, is);
      if (video.srcObject) return;
      video.srcObject = canvas.captureStream();
      video.play().catch(() => {});
    },
    close: () => on && key.click(),
    keep() {}, // a tap that takes the student to another page may not ask for a video too
  };
}

// A worker's timers, asked as a window's are.
function timersOf() {
  const worker = new Worker(new URL("./ticker.js", import.meta.url));
  const calls = new Map();
  let last = 0;
  worker.onmessage = ({ data: id }) => {
    const call = calls.get(id);
    if (!call) return;
    if (!call.again) calls.delete(id);
    call.what();
  };
  const set = (again) => (what, ms) => {
    calls.set(++last, { what, again });
    worker.postMessage([last, ms, again]);
    return last;
  };
  const clear = (id) => calls.delete(id) && worker.postMessage([id]);
  return { navigator, setTimeout: set(false), setInterval: set(true), clearTimeout: clear, clearInterval: clear, close: () => worker.terminate() };
}
