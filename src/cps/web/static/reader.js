// A course's file opened over the page it was asked from (DECISIONS.md D422). The owner, of the Studio's materials: "it
// sends me to Moodle, but I have to sign in? That is an annoying wall in between". The server asks Moodle for the file
// with the student's own key and hands it here: a PDF is drawn page by page by PDF.js, Mozilla's, which comes only with
// the first one; a picture is shown as it is; any other file by its words. The page underneath stays as it was: a
// session's clock goes on, and its sound. What cannot be opened here leads where it did before, to Moodle.
import { give } from "./handover.js";
import { t } from "./i18n.js";

const CLOSEST = 4; // times its own width a page is made, at most
const DOTS = 6e6; // of a page drawn, at most: past it a phone drops the picture
const KEPT = "cps-read"; // the page each file was left at, on this device
const KEPT_MOST = 40;

const reader = document.getElementById("reader");
const part = (name) => reader.querySelector(`[data-part="${name}"]`);
const key = (name) => reader.querySelector(`[data-read="${name}"]`);
const pages = part("pages");
let job = null; // the file open: its link, where it is asked for, its bytes, its pages, and what stops it
let zoom = 1;
let ticking = 0;

const make = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
};
const say = (words) => (part("said").textContent = words);

// -- opened, and shut ---------------------------------------------------------------------------------------------------

function open(link) {
  const sheet = link.closest("[popover]");
  if (sheet && !sheet.contains(reader)) sheet.append(reader); // a dialog from outside would shut the sheet
  const named = (link.querySelector("span, b") || link).cloneNode(true);
  named.querySelector("small")?.remove();
  job = { link, from: link.dataset.file, name: named.textContent.trim(), stop: new AbortController(), sheets: [] };
  document.getElementById("reader-name").textContent = job.name;
  const clock = document.getElementById("studio-clock"); // a session's own, as the page under this one shows it
  part("clock").hidden = !clock;
  const tell = () => (part("clock").textContent = clock.textContent);
  if (clock) {
    tell();
    ticking = setInterval(tell, 500);
  }
  reader.showModal();
  ask();
}

// What was open is let go: its bytes, its pictures, and what was still being asked.
function empty() {
  job.stop.abort();
  job.stop = new AbortController();
  job.seen?.disconnect();
  job.sheets.forEach(clear);
  job.work?.destroy();
  Object.assign(job, { sheets: [], seen: null, work: null, blob: null, called: "" });
  pages.replaceChildren();
  pages.scrollTo(0, 0);
  part("at").textContent = "";
  for (const node of [key("save"), key("files"), part("zoom")]) node.hidden = true;
  zoom = 1;
  pages.style.setProperty("--zoom", zoom);
}

reader.addEventListener("close", () => {
  clearInterval(ticking);
  reader.classList.remove("is-asking");
  if (!job) return;
  empty();
  job = null;
  say("");
});

// -- asked for ------------------------------------------------------------------------------------------------------------

async function ask(which = null) {
  empty();
  job.at = which === null ? job.from : `${job.from}?part=${which}`;
  reader.classList.add("is-asking");
  say(t("Asking Moodle for it…"));
  const mine = job.stop.signal;
  try {
    const answer = await fetch(job.at, { signal: mine });
    const type = answer.headers.get("content-type") || "";
    if (type.startsWith("application/json")) {
      const told = await answer.json();
      reader.classList.remove("is-asking");
      if (told.error) return no(told.error);
      if (told.to) return away(told);
      if (told.files) return choose(told.files);
      return words(told);
    }
    if (!answer.ok || answer.redirected) return no(); // to the sign-in, when this device's has run out
    const bytes = await whole(answer);
    job.blob = new Blob([bytes], { type });
    job.called = decodeURIComponent((answer.headers.get("content-disposition") || "").split("UTF-8''")[1] || "file");
    shown();
    if (type.startsWith("image/")) picture(answer.url);
    else await pdf(bytes);
  } catch {
    if (!mine.aborted) no();
  } finally {
    if (!mine.aborted) reader.classList.remove("is-asking");
  }
}

// The bytes as they come, so that a long wait says how far it is.
async function whole(answer) {
  const long = Number(answer.headers.get("content-length"));
  if (!long || !answer.body) return new Uint8Array(await answer.arrayBuffer());
  const all = [];
  let got = 0;
  for (const from = answer.body.getReader(); ; ) {
    const { done, value } = await from.read();
    if (done) return new Uint8Array(await new Blob(all).arrayBuffer());
    all.push(value);
    got += value.length;
    say(t("Opening it… {n} %", { n: Math.min(99, Math.round((100 * got) / long)) }));
  }
}

function shown() {
  say("");
  key("save").hidden = false;
  key("files").hidden = !job.files;
}

// Its own page on Moodle, after the last of it: there is what people say of it, and a course may ask that it be opened there.
const there = (look) => make("a", { className: look, href: job.link.href, rel: "noopener noreferrer", target: "_blank", textContent: t("Open it on Moodle") });
const end = () => make("p", { className: "reader-end" }, there(""));

// -- what is not a picture of pages ---------------------------------------------------------------------------------------

function no(why = t("This file could not be opened here.")) {
  reader.classList.remove("is-asking");
  say("");
  key("files").hidden = !job.files;
  const again = make("button", { type: "button", className: "btn btn-tinted", textContent: t("Try again") });
  again.addEventListener("click", () => ask(job.part ?? null));
  pages.replaceChildren(make("div", { className: "reader-note" }, make("p", { textContent: why }), again, there("btn")));
}

// A link of the course leads somewhere else: there, past Moodle's sign-in.
function away({ to, host }) {
  say("");
  const go = make("a", { className: "btn btn-primary", href: to, rel: "noopener noreferrer", target: "_blank", textContent: t("Open {host}", { host }) });
  pages.replaceChildren(make("div", { className: "reader-note" }, make("p", { textContent: t("This one is a link to another site.") }), go));
}

// A folder, or a book: its files, one of which is opened.
function choose(files) {
  say("");
  job.files = files;
  const list = files.map((name, i) => {
    const one = make("button", { type: "button", textContent: name });
    one.addEventListener("click", () => {
      job.part = i;
      document.getElementById("reader-name").textContent = name;
      ask(i);
    });
    return make("li", {}, one);
  });
  pages.replaceChildren(make("ul", { className: "reader-files" }, ...list));
  pages.querySelector("button")?.focus({ preventScroll: true });
}

function words({ called, html, cut }) {
  job.called = called;
  shown();
  const text = make("article", { className: "reader-words" });
  text.innerHTML = html; // the server's own, where all that the file says is escaped
  const note = html ? (cut ? t("It goes on: the rest, its pictures and its layout are in the file.") : t("These are its words: its pictures and its layout are in the file.")) : t("A page cannot show this kind of file.");
  const save = make("button", { type: "button", className: "btn btn-tinted", textContent: t("Share or save the file") });
  save.addEventListener("click", keep);
  pages.replaceChildren(text, make("div", { className: "reader-note" }, make("p", { textContent: note }), save, there("")));
}

function picture(src) {
  const image = make("img", { src, alt: job.name, className: "reader-picture" });
  pages.replaceChildren(make("div", { className: "reader-sheet" }, image), end());
  part("zoom").hidden = false;
}

// -- a PDF ----------------------------------------------------------------------------------------------------------------

async function pdf(bytes) {
  const mine = job;
  const signal = job.stop.signal;
  const lib = await import("./vendor/pdfjs/pdf.min.js");
  lib.GlobalWorkerOptions.workerSrc ||= new URL("./vendor/pdfjs/pdf.worker.min.js", import.meta.url).href;
  if (signal.aborted) return;
  mine.work = lib.getDocument({ data: bytes, isEvalSupported: false, verbosity: lib.VerbosityLevel.ERRORS });
  const doc = await mine.work.promise;
  const first = (await doc.getPage(1)).getViewport({ scale: 1 });
  if (signal.aborted) return;
  mine.sheets = Array.from({ length: doc.numPages }, (_, i) => {
    const sheet = make("div", { className: "reader-sheet" });
    sheet.dataset.n = i + 1;
    shape(sheet, first);
    return sheet;
  });
  pages.replaceChildren(...mine.sheets, end());
  part("zoom").hidden = false;
  const left = Math.min(left_at()[mine.at] || 1, doc.numPages);
  if (left > 1) mine.sheets[left - 1].scrollIntoView();
  where();
  Object.assign(mine, { lib, doc });
  // Drawn as it comes near, and let go when it is far: a phone holds few pictures this large.
  mine.seen = new IntersectionObserver(
    (entries) => entries.forEach(({ target, isIntersecting }) => (isIntersecting ? paint(target) : clear(target))),
    { root: pages, rootMargin: "120% 0px" },
  );
  mine.sheets.forEach((sheet) => mine.seen.observe(sheet));
}

function shape(sheet, { width, height }) {
  sheet.wide = width;
  sheet.style.aspectRatio = `${width} / ${height}`;
}

async function paint(sheet) {
  const { doc, lib } = job;
  const turn = (sheet.turn = (sheet.turn || 0) + 1);
  const gone = () => sheet.turn !== turn;
  try {
    const page = await doc.getPage(Number(sheet.dataset.n));
    if (gone()) return;
    const plain = page.getViewport({ scale: 1 });
    shape(sheet, plain);
    const wide = sheet.clientWidth;
    const scale = Math.min((wide * Math.min(devicePixelRatio || 1, 3)) / plain.width, Math.sqrt(DOTS / (plain.width * plain.height)));
    if (sheet.drawn === scale) return;
    const view = page.getViewport({ scale });
    const canvas = make("canvas", { width: Math.round(view.width), height: Math.round(view.height) });
    canvas.setAttribute("aria-hidden", "true"); // its words are beside it
    sheet.task = page.render({ canvasContext: canvas.getContext("2d"), viewport: view });
    await sheet.task.promise;
    if (gone()) return;
    const before = sheet.querySelector("canvas");
    if (before) before.replaceWith(canvas);
    else sheet.prepend(canvas);
    sheet.drawn = scale;
    fit(sheet);
    if (sheet.querySelector(".reader-text")) return;
    // The page's words over its picture, seen only as they are chosen: to copy one, or to have them read aloud.
    const over = make("div", { className: "reader-text" });
    sheet.append(over);
    await new lib.TextLayer({ textContentSource: page.streamTextContent(), container: over, viewport: plain }).render();
  } catch {
    // Let go while it was being drawn, or a page that cannot be: it stays white, and the others go on.
  }
}
const fit = (sheet) => sheet.style.setProperty("--scale-factor", sheet.clientWidth / sheet.wide);

function clear(sheet) {
  sheet.turn = (sheet.turn || 0) + 1;
  sheet.task?.cancel();
  const canvas = sheet.querySelector("canvas");
  if (canvas) canvas.width = canvas.height = 0; // a phone gives the room back at once
  sheet.task = sheet.drawn = null;
  sheet.replaceChildren();
}

// -- where one is in it, kept for the next time -----------------------------------------------------------------------------

function left_at() {
  try {
    return JSON.parse(localStorage.getItem(KEPT)) || {};
  } catch {
    return {};
  }
}
// The page being read is the one in the middle; the one a file opens at again is the first in sight, under the bar.
function where() {
  if (!job?.sheets.length) return;
  const above = (line) => Math.max(1, job.sheets.filter((sheet) => sheet.offsetTop <= pages.scrollTop + line).length);
  job.top = above(job.sheets[0].offsetHeight / 2 + 70);
  job.page = pages.scrollTop + pages.clientHeight >= pages.scrollHeight - 2 ? job.sheets.length : Math.max(job.top, above(pages.clientHeight / 2));
  part("at").textContent = t("{n} of {total}", { n: job.page, total: job.sheets.length });
}
let resting = 0;
pages.addEventListener("scroll", () => {
  where();
  clearTimeout(resting);
  resting = setTimeout(() => {
    if (!job?.sheets.length) return;
    const { [job.at]: _, ...others } = left_at();
    const kept = Object.entries(others).slice(1 - KEPT_MOST);
    try {
      localStorage.setItem(KEPT, JSON.stringify(Object.fromEntries([...kept, [job.at, job.top]])));
    } catch {
      // Without storage a file opens from its first page.
    }
  }, 400);
}, { passive: true });

// -- closer ---------------------------------------------------------------------------------------------------------------

// The point under the fingers, or the middle of what is seen, stays where it is.
function scaled(to, x = pages.clientWidth / 2, y = pages.clientHeight / 2) {
  const next = Math.min(CLOSEST, Math.max(1, to));
  const by = next / zoom;
  const [left, top] = [(pages.scrollLeft + x) * by - x, (pages.scrollTop + y) * by - y];
  zoom = next;
  pages.style.setProperty("--zoom", zoom);
  pages.scrollTo(left, top);
}
let settling = 0;
function settle() {
  clearTimeout(settling);
  settling = setTimeout(() => job?.sheets.forEach((sheet) => {
    if (!sheet.drawn) return;
    fit(sheet);
    paint(sheet);
  }), 120);
}
addEventListener("resize", () => job && settle());

let pinch = null;
const spread = ({ touches: [a, b] }) => Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
pages.addEventListener("touchstart", (event) => (pinch = event.touches.length === 2 ? { from: spread(event), zoom } : null), { passive: true });
pages.addEventListener("touchmove", (event) => {
  if (!pinch || event.touches.length !== 2) return;
  event.preventDefault();
  const { left, top } = pages.getBoundingClientRect();
  const [a, b] = event.touches;
  scaled((pinch.zoom * spread(event)) / pinch.from, (a.clientX + b.clientX) / 2 - left, (a.clientY + b.clientY) / 2 - top);
}, { passive: false });
pages.addEventListener("touchend", () => {
  if (pinch) settle();
  pinch = null;
});
pages.addEventListener("wheel", (event) => {
  if (!event.ctrlKey) return; // a trackpad's pinch
  event.preventDefault();
  const { left, top } = pages.getBoundingClientRect();
  scaled(zoom * Math.exp(-event.deltaY / 120), event.clientX - left, event.clientY - top);
  settle();
}, { passive: false });

// -- its keys ---------------------------------------------------------------------------------------------------------------

async function keep() {
  const { stop } = job;
  say(job.blob ? "" : t("Asking Moodle for it…"));
  try {
    job.blob ||= await fetch(`${job.at}${job.at.includes("?") ? "&" : "?"}save=1`, { signal: stop.signal }).then((answer) => {
      if (!answer.ok) throw new Error(String(answer.status));
      return answer.blob();
    });
    say(await give(job.blob, job.called));
  } catch {
    if (!stop.signal.aborted) say(t("This file could not be opened here."));
  }
}
const does = {
  shut: () => reader.close(),
  files() {
    document.getElementById("reader-name").textContent = job.name;
    job.part = null;
    const { files } = job;
    empty();
    choose(files);
  },
  save: keep,
  in() {
    scaled(zoom * 1.4);
    settle();
  },
  out() {
    scaled(zoom / 1.4);
    settle();
  },
};
reader.addEventListener("click", ({ target }) => does[target.closest("[data-read]")?.dataset.read]?.());
reader.addEventListener("keydown", (event) => {
  event.stopPropagation(); // the page under it has keys of its own
  if (event.target.closest("button, a") && !/^Arrow/.test(event.key)) return;
  const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
  if (by && job?.sheets.length && zoom === 1) {
    event.preventDefault();
    job.sheets[job.top - 1 + by]?.scrollIntoView();
  } else if (event.key === "+" || event.key === "=") does.in();
  else if (event.key === "-") does.out();
});

document.addEventListener("click", (event) => {
  const link = event.target.closest?.("a[data-file]");
  if (!link || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  open(link);
});
