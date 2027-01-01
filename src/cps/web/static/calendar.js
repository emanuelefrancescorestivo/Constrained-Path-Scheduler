// The hosted app's calendar. Layout and input only: it draws what
// /p/<token>/calendar.json says, sends each change to the server, and draws the
// calendar the server answers with. What a change means for the plan is decided
// in Python (cps.service), never here.
//
// Mouse: drag on empty time to block it, drag anything to come to move it (a session, a
// busy time, lunch, and since D413 a class, a test or an exam), pull its lower edge to make
// it longer or shorter (D303), with Alt a busy time is copied; click anything for details.
// What is moved leaves the rest of the plan where it was, and is taken back in one tap or
// with Ctrl+Z (D412); Delete takes a busy time out. Above the hours, a row for what lasts
// the whole day, deadlines and pauses.
// While the week is set (D414) the sessions fade and stay where they are: what is picked in the
// bar above is put with one tap, or drawn to its length, and the plan is made when they say so.
// Touch, as Google Calendar does (D294): a tap on empty time puts a placeholder there and
// a tap on the placeholder opens the form, so a tap that only stops a scroll adds nothing;
// tap anything for details; a swipe scrolls, on a busy time or a session too; a finger
// held still for a moment lifts a busy time or a session to move it (AUDIT 175); a swipe
// across turns a page of days on a phone; two fingers pinch the hours taller or shorter;
// held by its lower edge, a box changes its length.

const SNAP = 15; // minutes
const narrow = () => window.matchMedia("(max-width: 900px)").matches;
// Pixels per minute: 54 px an hour; 42 on a phone, where the owner found the day too tall to
// see (2026-12-11, D250), so that most of a day's classes are on one screen. D294: times the
// zoom the viewer pinched (or ctrl+wheel on a laptop), kept on this device.
const ZOOM_KEY = "cps-cal-zoom";
const ZOOM_MIN = 0.6;
const ZOOM_MAX = 2.4;
const clampZoom = (z) => Math.min(Math.max(z, ZOOM_MIN), ZOOM_MAX);
function savedZoom() {
  try {
    const kept = Number(window.localStorage.getItem(`${ZOOM_KEY}-${narrow() ? "narrow" : "wide"}`));
    return kept ? clampZoom(kept) : 1;
  } catch {
    return 1;
  }
}
let zoom = savedZoom();
const px = () => (narrow() ? 0.7 : 0.9) * zoom;
// D294: a tap this soon after the calendar scrolled only stopped the scroll.
const SCROLL_CALM_MS = 250;
// The hours' column; narrower on a phone (D250), where its width is taken from the days. As wide as
// the label of now, which was cut at its side (AUDIT 255); the stylesheet's scroll-padding-left follows.
const gutterWidth = () => (narrow() ? 44 : 60);
// AUDIT 175: a finger held this long, and this still, on a busy time lifts it; sooner or
// further, it is a swipe and the page scrolls. 400 ms, as a long press reads elsewhere.
const HOLD_MS = 400;
const HOLD_SLOP = 8; // px
import { t } from "./i18n.js";
import { dimTop, still } from "./motion.js";
import { clockField } from "./ui.js";

const KIND_WORDS = { "first review": "Self-test", review: "Self-test", task: "Deadline work", practice: "Exam practice", learn: "Catch-up" };
const OUTCOMES = [["struggled", "Hard"], ["done", "Done"], ["skipped", "Skipped"]];
// A lecture missed is learned, or not yet (D343).
const LEARNED = [["struggled", "More to do"], ["done", "Learned"], ["skipped", "Skipped"]];
// A self-test asks how much was recalled instead (DECISIONS.md D25).
const RECALL = [["forgot", "Nothing"], ["some", "Some"], ["most", "Most"], ["all", "All"], ["skipped", "Skipped"]];
const SELF_TESTS = ["review", "first review"];
const TESTS = ["quiz", "mock", "partial"]; // classes that are tests (D61)
const STUDY = ["study", "studied"];
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]; // as the server names them
const MARKS = { done: "✓", skipped: "–", struggled: "!", forgot: "!", some: "~", most: "✓", all: "✓" };

const toMin = (clock) => {
  const [h, m] = String(clock || "0:0").split(":").map(Number);
  return h * 60 + (m || 0);
};
const toClock = (minutes) => {
  const m = Math.max(0, Math.min(1440, Math.round(minutes)));
  return m === 1440 ? "24:00" : `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
};
const snap = (minutes) => Math.round(minutes / SNAP) * SNAP;
const shiftDate = (iso, days) => {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
};
// A month (D79): its number among the views, and its six weeks, from the Monday on
// or before its first day.
const MONTH = 30;
const monthGridStart = (iso) => {
  const first = `${iso.slice(0, 7)}-01`;
  return shiftDate(first, -((new Date(`${first}T12:00:00Z`).getUTCDay() + 6) % 7));
};
const shiftMonth = (iso, months) => {
  const d = new Date(`${iso.slice(0, 7)}-01T12:00:00Z`);
  d.setUTCMonth(d.getUTCMonth() + months);
  return d.toISOString().slice(0, 10);
};
// In a month's day, what tells most comes first: exams and tests, study, then classes.
const MONTH_RANK = { exam: 0, partial: 0, quiz: 1, mock: 1, study: 2, calendar: 3 };
const MONTH_LOOK = { exam: "exam", partial: "exam", quiz: "test", mock: "test", study: "study", studied: "study", calendar: "class" };
// D192: calm colours unless the student asked for the courses' on this device.
const COLOUR_KEY = "cps-cal-colour";
function savedColour() {
  try {
    return window.localStorage.getItem(COLOUR_KEY) === "course";
  } catch {
    return false;
  }
}
function showColour(byCourse) {
  if (byCourse) document.documentElement.dataset.calColour = "course";
  else delete document.documentElement.dataset.calColour;
}
// The week's number, as ISO 8601 counts it (Monday first; week 1 holds the year's
// first Thursday), for the header (D157).
const isoWeek = (iso) => {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7) + 3);
  const jan4 = new Date(Date.UTC(d.getUTCFullYear(), 0, 4));
  return 1 + Math.round((d - jan4) / 86400000 / 7 - 3 / 7 + ((jan4.getUTCDay() + 6) % 7) / 7);
};
// A small mark before a session's title says its kind at a glance (D157): a topic
// coming back, a first self-test, deadline work, exam practice; done once reported so.
const GLYPHS = { review: "↻", "first review": "?", task: "✎", practice: "◆", learn: "＋" };
const DONE = ["done", "most", "all"];
// D303: the lengths a session's sheet offers, in quarters of an hour to four hours.
const LENGTHS = Array.from({ length: 16 }, (_, k) => (k + 1) * SNAP);
const lasts = (minutes) => {
  const [hours, rest] = [Math.floor(minutes / 60), minutes % 60];
  if (!hours) return `${rest} min`;
  return rest ? `${hours} h ${String(rest).padStart(2, "0")}` : `${hours} h`;
};
// The rows of the all-day row shown before its button opens the rest.
const allDayRows = () => (narrow() ? 2 : 3);

function h(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function pinIcon() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("class", "pin");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", "M10.5 1.5 14.5 5.5 12 6.5 9.5 9 10 12.5 8.5 14 5.8 11.3 2.5 14.5 1.5 13.5 4.7 10.2 2 7.5 3.5 6 7 6.5 9.5 4Z");
  svg.append(path);
  return svg;
}

// A class the student skips keeps its place, but behind what is there instead, which leaves only its edge
// to be seen and tapped (AUDIT 350: beside an exam it took half of the day).
// While the week is set, so do the sessions, which wait behind what is put in (D414).
function lanes(boxes, setting = false) {
  const waits = (box) => setting && STUDY.includes(box.kind);
  const waiting = sideBySide(boxes.filter(waits));
  const skipped = sideBySide(boxes.filter((box) => box.kind === "skipped"));
  const there = sideBySide(boxes.filter((box) => box.kind !== "skipped" && !waits(box)));
  for (const box of there) box.over = skipped.some((s) => s.start < box.end && box.start < s.end);
  // Covered where its title is, it shows none: the first letters alone stuck out.
  for (const box of skipped) box.under = there.some((b) => b.start < box.start + 30 && box.start < b.end);
  return [...waiting, ...skipped, ...there];
}

// The lines that words as wide as these take in `room`, one wider than it going on with the next line.
function linesOf(words, space, room) {
  let lines = 1;
  let x = 0;
  for (const word of words) {
    const end = x ? x + space + word : word;
    if (end <= room) {
      x = end;
      continue;
    }
    if (x) lines += 1;
    lines += Math.max(Math.ceil(word / room) - 1, 0);
    x = word % room;
  }
  return lines;
}

// Side-by-side lanes for boxes that overlap in one day.
function sideBySide(boxes) {
  boxes.sort((a, b) => a.start - b.start || b.end - a.end);
  let group = [];
  let groupEnd = -1;
  const flush = () => {
    const ends = [];
    for (const box of group) {
      let lane = ends.findIndex((end) => end <= box.start);
      if (lane < 0) {
        lane = ends.length;
        ends.push(0);
      }
      ends[lane] = box.end;
      box.lane = lane;
    }
    for (const box of group) box.lanes = ends.length;
    group = [];
  };
  for (const box of boxes) {
    if (box.start >= groupEnd && group.length) flush();
    group.push(box);
    groupEnd = Math.max(groupEnd, box.end);
  }
  if (group.length) flush();
  return boxes;
}

export class Calendar {
  constructor(root, { token, first, today, onChanged, toast, onRange, onLegend, onStays, onWeek, setup = false, picture = false }) {
    this.root = root;
    // D401: a picture of itself, on the page beside this one (swipe.js): drawn once from the days it came with,
    // and nothing listened to.
    this.picture = picture;
    this.token = token;
    this.first = first;
    // Drawing a week by hand (D32): what is drawn is a class unless said otherwise.
    this.setup = setup;
    // A strip of days that scrolls sideways, a day at a time, as Google Calendar and
    // Notion Calendar do (D68): the days shown, and a few more on each side drawn
    // ahead; near either end it is drawn again around the day shown first. Drawing
    // a week by hand shows its week alone.
    this.strip = !setup;
    this.settling = null;
    // The day the calendar opens on may be a day of the sidebar's month (D136); "Today"
    // still goes to today.
    this.today = today || first;
    this.onChanged = onChanged || (() => {});
    this.toast = toast || (() => {});
    this.onRange = onRange || (() => {});
    this.onLegend = onLegend || (() => {});
    this.onStays = onStays || (() => {}); // whether the plan is kept where it is (D412), and whether there is one
    this.onWeek = onWeek || (() => {});
    this.week = false; // the week is being set, and the plan waits (D414)
    this.brush = null; // what a tap puts in, while it is: {label, kind}
    this.undoable = false; // the last change can be taken back
    this.hidden = this.savedHidden();
    this.byCourse = savedColour();
    showColour(this.byCourse);
    this.data = null;
    this.scrolled = null;
    this.pop = null;
    this.loadedAt = Date.now();
    this.view = this.savedView();
    this.scrolledAt = 0;
    if (picture) return;
    window.matchMedia("(max-width: 900px)").addEventListener("change", () => {
      this.view = this.savedView();
      zoom = savedZoom();
      this.load();
    });
    let resized = null;
    window.addEventListener("resize", () => {
      clearTimeout(resized);
      // A column is a share of the width: drawn again when the width changes.
      resized = setTimeout(() => (this.strip && this.data ? this.draw(this.data) : this.fitLabels()), 120);
    });
    setInterval(() => this.placeNow(), 60 * 1000);
  }

  // Day, 3 days, a week or a month: the viewer's last choice on this device, else what
  // the screen suits. Kept in the browser only; an unavailable storage just forgets.
  savedView() {
    try {
      const kept = Number(window.localStorage.getItem(`cps-view-${narrow() ? "narrow" : "wide"}`));
      if ([1, 3, 7, MONTH].includes(kept)) return kept;
    } catch {
      /* private browsing, blocked storage: use the default */
    }
    return narrow() ? 3 : 7;
  }

  setView(days) {
    this.view = days;
    try {
      window.localStorage.setItem(`cps-view-${narrow() ? "narrow" : "wide"}`, String(days));
    } catch {
      /* not kept; the choice still applies now */
    }
    this.scrolled = null;
    this.load();
  }

  get month() {
    return this.view === MONTH;
  }

  // The courses hidden (D157), by name in lower case, on this device: a switch in the
  // legend or the sidebar. Kept in the browser only, as the view is.
  savedHidden() {
    try {
      const kept = JSON.parse(window.localStorage.getItem(`cps-hidden-${this.token}`) || "[]");
      if (Array.isArray(kept)) return new Set(kept.filter((x) => typeof x === "string"));
    } catch {
      /* private browsing, blocked storage, a bad value: every course shown */
    }
    return new Set();
  }

  toggleCourse(course) {
    const key = course.toLowerCase();
    if (this.hidden.has(key)) this.hidden.delete(key);
    else this.hidden.add(key);
    try {
      window.localStorage.setItem(`cps-hidden-${this.token}`, JSON.stringify([...this.hidden]));
    } catch {
      /* not kept; the choice still applies now */
    }
    if (this.data) this.draw(this.data);
  }

  // Calm colours or the courses' (D192): on this device, for every plan opened on it.
  toggleColour() {
    this.byCourse = !this.byCourse;
    try {
      window.localStorage.setItem(COLOUR_KEY, this.byCourse ? "course" : "calm");
    } catch {
      /* not kept; the choice still applies now */
    }
    showColour(this.byCourse);
    if (this.data) this.draw(this.data);
  }

  // A thing's course: a drawn class is named after it (D32); the rest carry it. Practice
  // for a partial exam is "Course, partial 1" (D61) and goes with its course.
  courseOf(box) {
    const name = box.kind === "own" ? (box.own === "class" ? box.label : "") : box.course;
    return String(name || "").toLowerCase();
  }

  isHidden(box) {
    const course = this.courseOf(box);
    if (!course) return false;
    for (const name of this.hidden) if (course === name || course.startsWith(`${name},`)) return true;
    return false;
  }

  // The legend: the courses that have something in the days drawn, each a switch.
  legend(boxes) {
    const courses = new Set(boxes.map((b) => this.courseOf(b)).filter(Boolean));
    const has = (name) => [...courses].some((c) => c === name || c.startsWith(`${name},`));
    const rows = this.data.legend
      .filter((l) => has(l.course.toLowerCase()))
      .map((l) => ({ ...l, shown: !this.hidden.has(l.course.toLowerCase()) }));
    this.onLegend(rows);
    // D303: on a phone the bar has no room for "Your day"; it waits with the courses.
    const day = this.setup ? null : h("button", {
      type: "button",
      class: "legend-chip legend-day",
      onclick: (event) => this.openRoutine(event.currentTarget),
    }, t("Your day"));
    const again = this.data.stays && !this.week ? h("button", { type: "button", class: "legend-chip legend-day", onclick: () => this.again() }, t("Make the plan again")) : null;
    if (!rows.length) return narrow() && day ? h("div", { class: "legend" }, again, day) : null;
    return h("div", { class: "legend", role: "group", "aria-label": t("Courses shown") }, again,
      rows.map((l) => h("button", {
        type: "button",
        class: `legend-chip ${l.color === null || l.color === undefined ? "cn" : `c${l.color}`}`,
        "aria-pressed": l.shown ? "true" : "false",
        onclick: () => this.toggleCourse(l.course),
      }, h("span", { class: "dot" }), l.course)),
      h("button", {
        type: "button",
        class: "legend-chip colour-switch",
        "aria-pressed": this.byCourse ? "true" : "false",
        onclick: () => this.toggleColour(),
      }, h("span", { class: "dot" }), t("Colour by course")), day);
  }

  get count() {
    return this.month ? 42 : this.view;
  }

  // Days drawn on each side of those shown: a week, room for a long swipe.
  get buffer() {
    return this.strip && !this.month ? 7 : 0;
  }

  query() {
    if (this.month) return `start=${monthGridStart(this.first)}&days=42`;
    return `start=${shiftDate(this.first, -this.buffer)}&days=${this.count + 2 * this.buffer}`;
  }

  async request(path, body) {
    const waits = this.week && body !== undefined ? "&waits=1" : ""; // saved, and the plan left as it is (D414)
    const response = await fetch(`/p/${this.token}/${path}?${this.query()}${waits}`, {
      method: body === undefined ? "GET" : "POST",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    let answer = {};
    try {
      answer = await response.json();
    } catch {
      /* said below */
    }
    if (!response.ok) throw new Error(answer.message || t("The server answered {status}.", { status: response.status }));
    return answer;
  }

  // The days the page came with (D325), once: those of them this screen shows first, if it shows days.
  given() {
    const holder = (this.picture ? this.root.closest(".plan") : document).querySelector("#calendar-days");
    holder?.remove();
    if (!holder || this.month) return null;
    const data = JSON.parse(holder.textContent);
    const asked = new URLSearchParams(this.query());
    const from = data.days.findIndex((day) => day.date === asked.get("start"));
    const until = from + Number(asked.get("days"));
    if (from < 0 || until > data.days.length) return null;
    const items = data.items.filter((x) => x.day >= from && x.day < until).map((x) => ({ ...x, day: x.day - from }));
    const whole = data.all_day
      .map((x) => ({ ...x, day: Math.max(x.day, from) - from, days: Math.min(x.day + x.days, until) - Math.max(x.day, from) }))
      .filter((x) => x.days > 0);
    // On a page kept on the phone (sw.js), the present has gone on since: it is drawn from when it was made.
    return { ...data, days: data.days.slice(from, until), items, all_day: whole, at: Number(this.root.closest("[data-kept]")?.dataset.kept) };
  }

  // `moving`: after a change elsewhere on the page (a task added), the sessions the
  // plan moved slide to their new places; a new week or day is just drawn.
  async load(moving = false) {
    if (this.picture) {
      const given = this.given();
      if (given) this.draw(given);
      return;
    }
    try {
      this.draw(this.given() || (await this.request("calendar.json")), moving);
    } catch (error) {
      this.toast(error.message, true);
    }
  }

  go(where) {
    if (this.month) {
      this.first = where === "today" ? this.today : shiftMonth(this.first, where === "back" ? -1 : 1);
      this.load();
      return;
    }
    const target = where === "today" ? this.today : shiftDate(this.first, where === "back" ? -this.count : this.count);
    const index = this.data && this.strip ? this.data.days.findIndex((day) => day.date === target) : -1;
    const scroller = this.root.querySelector(".cal-scroll");
    // Within the days drawn, the strip slides there; further, it is drawn there.
    if (index >= 0 && scroller && index + this.count <= this.data.days.length) {
      this.first = target;
      scroller.scrollTo({ left: index * this.column, behavior: still() ? "auto" : "smooth" });
      return;
    }
    this.first = target;
    this.load();
  }

  // Where the strip came to rest: its first whole day is the first shown. Near
  // either end of what is drawn, the strip is drawn again around it.
  settle(scroller) {
    if (!this.data || !this.column) return;
    const days = this.data.days;
    const index = Math.min(Math.max(Math.round(scroller.scrollLeft / this.column), 0), days.length - this.count);
    if (index === this.shown) return; // where it was drawn: the page set it there
    this.shown = index;
    this.first = days[index].date;
    this.announce(index);
    this.arrangeWhole(index);
    if (index < 2 || index > days.length - this.count - 2) {
      this.scrolled = scroller.scrollTop;
      this.load();
    }
  }

  // The range in the bar: the days shown, not all those drawn.
  announce(index) {
    // On a phone a month of this year says its name alone: "Novembre 2026" was cut at "20" beside the view and
    // Today (AUDIT 257); and so do the two at the turn of this year (AUDIT 340).
    const phone = window.innerWidth <= 640;
    const ours = (iso) => iso.slice(0, 4) === this.today.slice(0, 4);
    const year = (iso) => (phone && ours(iso) ? {} : { year: "numeric" });
    if (this.month) {
      const title = new Intl.DateTimeFormat(document.documentElement.lang || undefined, {
        month: "long", ...year(this.first), timeZone: "UTC",
      }).format(new Date(`${this.first.slice(0, 7)}-01T12:00:00Z`));
      this.onRange(title.charAt(0).toUpperCase() + title.slice(1), this.view);
      return;
    }
    // D157: the month and the year of the days shown, and the week's number, as Notion
    // Calendar heads its grid; D59 to D156 named the first and last day.
    const days = this.data.days;
    const first = days[index].date;
    const last = days[Math.min(index + this.count, days.length) - 1].date;
    const lang = document.documentElement.lang || undefined;
    const name = (iso, options) => new Intl.DateTimeFormat(lang, { ...options, timeZone: "UTC" }).format(new Date(`${iso}T12:00:00Z`));
    let title = name(first, { month: "long", ...year(first) });
    if (first.slice(0, 7) !== last.slice(0, 7)) {
      title = first.slice(0, 4) === last.slice(0, 4)
        ? `${name(first, { month: "short" })} – ${name(last, { month: "short", ...year(last) })}`
        : phone
          ? `${name(first, { month: "short" })} – ${name(last, { month: "short", ...(ours(first) ? {} : year(last)) })}`
          : `${name(first, { month: "short", year: "numeric" })} – ${name(last, { month: "short", year: "numeric" })}`;
    }
    this.onRange(title.charAt(0).toUpperCase() + title.slice(1), this.view, t("Week {n}", { n: isoWeek(first) }));
  }

  // A change sent to the server; the calendar it answers with is drawn. `done` is what to say, or works it out
  // from the answer.
  async change(path, body, done, action = null) {
    this.closePop();
    try {
      const answer = await this.request(path, body);
      this.undoable = Boolean(answer.undo);
      this.draw(answer, true);
      if (done) this.toast(typeof done === "function" ? done(answer) : done, false, action);
      this.onChanged();
    } catch (error) {
      this.toast(error.message, true);
      if (this.data) this.draw(this.data);
    }
  }

  // D412: something put elsewhere by hand. The plan of the next two weeks stays where it was, but for what had
  // no place left: the message says how much of it went elsewhere, and one tap takes the whole change back.
  byHand(path, body, done, more = null) {
    const said = (answer) => {
      if (!answer.planned || answer.waits) return done;
      const n = answer.made_room || 0;
      const rest = !answer.stays
        ? t("The plan has moved around it.")
        : !n
          ? t("The rest of the next two weeks stays as it was.")
          : n === 1 ? t("Another session made room for it.") : t("{n} other sessions made room for it.", { n });
      return `${done} ${rest}`;
    };
    return this.change(path, body, said, [more, this.undoing].filter(Boolean));
  }

  get undoing() {
    return { label: t("Undo"), run: () => this.undo() };
  }

  undo() {
    if (!this.undoable) return;
    this.undoable = false;
    this.change("undo.json", {}, t("Back as it was."));
  }

  // The whole plan made again around what is on the calendar, where it was kept in its place.
  again() {
    this.change("again.json", {}, t("Planned again, around what is on your calendar."), this.undoing);
  }

  saveActivities(rows, done, more = null) {
    const clean = rows.map(({ label, kind, weekday, date, start, end }) => ({
      label, kind, weekday: weekday || null, date: date || null, start, end,
    }));
    return this.byHand("activities", clean, done, more);
  }

  removeActivity(index) {
    this.saveActivities(this.data.activities.filter((_, i) => i !== index), t("Removed."));
  }

  // -- the week set before the plan (DECISIONS.md D414) --------------------------------

  // In and out of it. Each change is saved as it is made; only the plan waits, here and on the server.
  setWeek(on) {
    if (this.week === on || this.setup || this.picture) return;
    this.closePop();
    this.week = on;
    this.brush = null;
    if (on && this.month) this.view = narrow() ? 3 : 7; // a month has no hours to put anything at
    this.onWeek(on);
    if (!this.data) return;
    if (on && this.data.days.length > 21) this.load(); // the month's days
    else this.draw(this.data);
  }

  // Out of it with the calendar the server answers: what is drawn now still waits, and would open it again.
  leaveWeek(answer) {
    this.week = false;
    this.brush = null;
    this.onWeek(false);
    this.draw(answer, true);
  }

  // What can be put in with a tap: what they have put in before, by its name, then the kinds; the last asks
  // for a name.
  get brushes() {
    const named = new Map();
    for (const { label, kind } of this.data.activities) if (kind !== "class" && !named.has(label.toLowerCase())) named.set(label.toLowerCase(), { label, kind });
    const kinds = this.data.kinds.filter((k) => !["class", "other"].includes(k.id) && !named.has(k.label.toLowerCase())).map((k) => ({ label: k.label, kind: k.id }));
    return [...[...named.values()].slice(0, 6), ...kinds, { label: "", kind: "other" }];
  }

  drawBrushes() {
    const row = document.getElementById("week-brush");
    if (!row || !this.week) return;
    const all = this.brushes;
    const same = (a, b) => a.label.toLowerCase() === b.label.toLowerCase() && (a.label || a.kind === b.kind);
    this.brush = (this.brush && all.find((x) => same(x, this.brush))) || all[0];
    row.replaceChildren(...all.map((x) => h("button", {
      type: "button",
      class: "btn btn-sm",
      "aria-pressed": x === this.brush ? "true" : "false",
      onclick: () => {
        this.brush = x;
        this.drawBrushes();
      },
    }, x.label || t("Something else…"))));
    row.querySelector("[aria-pressed=true]")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }

  // What is picked, put where it was drawn, on that day alone; every week with one more tap. What has no name
  // yet asks for it.
  dab(d, from, to, ghost) {
    if (!this.brush || !this.brush.label) {
      this.openCreate(d, from, to, ghost);
      return;
    }
    const day = this.data.days[d];
    const row = { ...this.brush, weekday: null, date: day.date, start: toClock(from), end: toClock(to) };
    const words = { what: row.label, day: day.label, start: row.start, end: row.end };
    this.saveActivities([...this.data.activities, row], t("{what}: {day}, {start}–{end}.", words), {
      label: t("Every week"),
      run: () => {
        const rows = this.data.activities.map((r) => ({ ...r }));
        const mine = rows.find((r) => r.date === row.date && r.start === row.start && r.label === row.label);
        if (!mine) return;
        [mine.weekday, mine.date] = [day.weekday, null];
        this.saveActivities(rows, t("{what}: every {day}, {start}–{end}.", { ...words, day: day.label.split(" ")[0] }));
      },
    });
  }

  // It is set: the plan is made round all of it, and each session goes to its new place.
  async weekDone() {
    this.closePop();
    try {
      const answer = await this.request("again.json", { week: true });
      this.undoable = Boolean(answer.undo);
      this.leaveWeek(answer);
      const n = answer.moved || 0;
      const moved = !n ? t("Every session stays where it was.") : n === 1 ? t("One session has changed place.") : t("{n} sessions have changed place.", { n });
      this.toast(`${t("Your plan is made around your week.")} ${moved}`, false, this.undoing);
      this.onChanged();
    } catch (error) {
      this.toast(error.message, true);
    }
  }

  // Out of it as it was before: what was put in goes, all of it.
  async weekBack() {
    this.closePop();
    if (!this.data || !this.data.waits) {
      this.setWeek(false);
      return;
    }
    try {
      const answer = await this.request("week/back.json", {});
      this.undoable = false;
      this.leaveWeek(answer);
      this.toast(t("Back as it was."));
    } catch (error) {
      this.toast(error.message, true);
    }
  }

  // -- drawing ---------------------------------------------------------------

  draw(data, moving = false) {
    if (data.waits && !this.week && !this.setup && !this.picture) { // left open, or its plan taken back
      this.data = data;
      this.setWeek(true);
      return;
    }
    if (this.month) {
      this.drawMonth(data);
      return;
    }
    const scroller = this.root.querySelector(".cal-scroll");
    if (scroller && this.data) this.scrolled = scroller.scrollTop;
    const before = moving ? this.positions() : null;
    this.data = data;
    this.onStays(Boolean(data.stays), Boolean(data.planned));
    this.drawBrushes();
    this.loadedAt = data.at ||= Date.now(); // drawn again (a turned phone), the same present
    const days = data.days;
    // The whole day, midnight to midnight, as Apple Calendar draws it (D59): an
    // early class, a late shift or a night out is on the grid like the rest. It
    // still opens at the study window, or near now on today (below), and the hours
    // outside the window are shaded.
    this.top = 0;
    this.bottom = 24 * 60;
    const height = (this.bottom - this.top) * px();
    // In the strip a column is a share of the width (the days shown share it);
    // the days drawn ahead lie beyond the edges. The width is the calendar's box,
    // which its days cannot widen (CSS: min-width 0, overflow hidden).
    const width = (this.root.getBoundingClientRect().width || window.innerWidth) - gutterWidth();
    this.column = this.strip ? Math.max(width / this.count, 40) : 0;
    const track = this.strip ? `${this.column}px` : "minmax(0, 1fr)";
    const columns = `${gutterWidth()}px repeat(${days.length}, ${track})`;

    const head = h("div", { class: "cal-head" }, h("div"));
    head.style.gridTemplateColumns = columns;
    days.forEach((day) => {
      const [wd, dn] = [day.label.slice(0, 3), day.date.slice(8, 10).replace(/^0/, "")];
      const weekend = day.weekday === "Sat" || day.weekday === "Sun";
      head.append(
        h("div", {
          class: `cal-day${day.date === data.now.date ? " today" : ""}${day.in_horizon ? "" : " out"}${weekend ? " weekend" : ""}`,
        }, h("span", { class: "cal-day-in" }, h("span", { class: "wd" }, wd), " ", h("span", { class: "dn" }, dn)),
        this.dayPoints(day.points)),
      );
    });

    const whole = (data.all_day || []).filter((item) => !this.isHidden(item));
    this.allDay(head, whole);

    const body = h("div", { class: "cal-body" });
    body.style.gridTemplateColumns = columns;
    body.style.height = `${height}px`;
    const gutter = h("div", { class: "cal-gutter" });
    this.gutter = gutter;
    // C's sun ribbon (D157): beside the hours, the sky's colour at each hour of today,
    // gold at sunrise, the day's blue, orange then violet at sunset, night. One gradient
    // for light pages and one for dark; the stylesheet picks.
    if (data.sun && data.sun.length > 1) {
      const ribbon = h("div", { class: "cal-ribbon", "aria-hidden": "true" });
      const stops = (mode) => data.sun.map((hour, k) => `${hour[mode]} ${((100 * k) / (data.sun.length - 1)).toFixed(2)}%`).join(", ");
      ribbon.style.setProperty("--ribbon-light", `linear-gradient(to bottom, ${stops("sky_light")})`);
      ribbon.style.setProperty("--ribbon-dark", `linear-gradient(to bottom, ${stops("sky_dark")})`);
      gutter.append(ribbon);
    }
    for (let m = this.top; m < this.bottom; m += 60) {
      // Midnight is named too, set under the top edge rather than across it.
      const label = h("div", { class: `cal-hour${m === this.top ? " first" : ""}` }, toClock(m));
      label.style.top = `${(m - this.top) * px()}px`;
      gutter.append(label);
    }
    body.append(gutter);

    const [earliest, latest] = data.window.map((x) => x * 60);
    // D294: on a phone a swipe turns a page of the days shown, as Google Calendar's does, and
    // one swipe never runs past more than one; on a laptop the strip still rests on any day (D68).
    const firstShown = Math.max(days.findIndex((day) => day.date === this.first), 0);
    const paged = this.strip && narrow();
    this.columns = days.map((day, d) => {
      const column = h("div", {
        class: `cal-col${day.date === data.now.date ? " today" : ""}${day.in_horizon ? " can-add" : ""}`,
        "data-day": String(d),
      });
      if (paged) column.classList.add((d - firstShown) % this.count === 0 ? "page-start" : "page-in");
      // An hour's line; the half hours' were drawn and never shown (AUDIT.md item 169).
      for (let m = this.top; m < this.bottom; m += 60) {
        const line = h("div", { class: "cal-line" });
        line.style.top = `${(m - this.top) * px()}px`;
        column.append(line);
      }
      const shade = (from, to, more = "") => {
        if (to <= from) return;
        const block = h("div", { class: `cal-closed${more}` });
        block.style.top = `${(from - this.top) * px()}px`;
        block.style.height = `${(to - from) * px()}px`;
        column.append(block);
      };
      shade(this.top, Math.min(earliest, this.bottom));
      shade(Math.max(latest, this.top), this.bottom, " end");
      // A day taken whole (a family visit, an exam's day): nothing is planned on it.
      const taken = (x) => ["calendar", "exam", "personal"].includes(x.kind) && !x.free && x.day <= d && d < x.day + x.days;
      if (whole.some(taken)) shade(Math.max(earliest, this.top), Math.min(latest, this.bottom));
      // The study window's end, with a moon: no session is planned after it (D157).
      if (latest < this.bottom) column.querySelector(".cal-closed.end").classList.add("late");
      if (day.in_horizon) this.wireColumn(column, d);
      body.append(column);
      return column;
    });

    // Boxes: the timetable, exams and sessions from the server, and the
    // student's own busy times expanded on the days they fall on.
    const boxes = data.items.map((item) => ({ ...item }));
    data.activities.forEach((row, index) => {
      days.forEach((day, d) => {
        const applies = row.date ? row.date === day.date : row.weekday === day.weekday;
        if (!applies) return;
        const start = toMin(row.start);
        const end = toMin(row.end) > start ? toMin(row.end) : 1440;
        boxes.push({ day: d, start, end, label: row.label, kind: "own", row: index, color: row.color, own: row.kind });
      });
    });
    const byDay = days.map(() => []);
    for (const box of boxes) if (byDay[box.day] && !this.isHidden(box)) byDay[box.day].push(box);
    byDay.forEach((list, d) => {
      for (const box of lanes(list, this.week)) this.columns[d].append(this.box(box, d));
    });

    // The day names ride along with the columns, held at the top; the hours, at the
    // left (CSS: sticky).
    const scroll = h("div", { class: `cal-scroll${this.strip ? " days-strip" : ""}${paged ? " paged" : ""}` }, head, body);
    scroll.addEventListener("scroll", () => (this.scrolledAt = performance.now()), { passive: true });
    this.wireZoom(scroll, body);
    this.arrangeWhole(firstShown); // before the hours are scrolled to their place, below
    const legend = this.legend(boxes);
    // An empty week to draw on says how, until the first class is in (D32).
    const empty = this.setup && !data.activities.length
      ? h("div", { class: "cal-empty", "aria-hidden": "true" },
        h("div", { class: "cal-empty-card" },
          h("b", {}, t("Drag on the calendar to add your first class")),
          h("span", {}, narrow() ? t("Tap the hour it starts; you can change it after.") : t("From its start to its end, on its day; you can change it after."))))
      : null;
    // D250: a week on a phone is dense: its day names stacked, its titles wrapped, not cut.
    const dense = narrow() && this.count >= 5;
    this.root.replaceChildren(this.frame(dense ? " dense" : "", legend, scroll, empty));
    this.placeNow();
    this.fitLabels();

    if (this.scrolled !== null) scroll.scrollTop = this.scrolled;
    else {
      // Drawing a week starts where classes do, in the morning; a plan, at now.
      const focus = !this.setup && days.some((d) => d.date === data.now.date) ? Math.max(data.now.minute - 90, earliest) : earliest;
      scroll.scrollTop = Math.max((focus - this.top) * px(), 0);
    }
    let shown = 0;
    if (this.strip) {
      shown = Math.max(days.findIndex((day) => day.date === this.first), 0);
      this.shown = shown;
      scroll.scrollLeft = shown * this.column;
    }
    if (this.strip && !this.picture) {
      const rest = () => this.settle(scroll);
      // Where `scrollend` is known it says when the strip rests; elsewhere, a pause.
      if ("onscrollend" in window) scroll.addEventListener("scrollend", rest);
      else scroll.addEventListener("scroll", () => {
        clearTimeout(this.settling);
        this.settling = setTimeout(rest, 160);
      });
    }
    this.announce(shown);
    if (before) this.slide(before);
  }

  // -- the all-day row (DECISIONS.md D303) ------------------------------------------
  // Under the day names, held with them: what lasts whole days (a holiday, a week of
  // exams, a pause) as a bar over its days, and the tasks due on theirs. Until D303 a
  // whole-day event filled its column from midnight to midnight, over the day's sessions.
  allDay(head, items) {
    this.whole = [];
    if (!items.length) return;
    this.wholeMore = h("button", {
      type: "button",
      class: "ad-more",
      hidden: true,
      onclick: () => {
        this.allDayOpen = !this.allDayOpen;
        this.arrangeWhole(this.shown || 0);
      },
    });
    head.append(h("div", { class: "ad-gutter" }, this.wholeMore));
    for (const item of items) {
      const colour = item.color === null || item.color === undefined ? "" : ` c${item.color}`;
      const state = item.done ? " done" : item.late ? " late" : "";
      const from = this.data.days[item.day].label;
      const until = this.data.days[item.day + item.days - 1].label;
      const time = item.kind === "due" && item.time !== "23:59" ? item.time : "";
      const name = item.kind === "due" ? t("{name}, due {when}", { name: item.label, when: `${from} ${item.time}` }) : item.label;
      const chip = h("button", {
        type: "button",
        class: `ad ev-${item.kind === "partial" ? "exam" : item.kind}${colour}${state}`,
        title: name,
        "aria-label": item.days > 1 ? t("{name}, {from} to {until}", { name, from, until }) : item.kind === "due" ? name : `${name}, ${from}`,
        onclick: () => this.openWhole(item, chip),
      }, h("span", { class: "l" }, item.kind === "due" ? h("i", { "aria-hidden": "true" }, item.done ? "✓" : "") : null,
        time ? h("b", {}, time) : null, item.label));
      chip.style.gridColumn = `${item.day + 2} / span ${item.days}`;
      head.append(chip);
      this.whole.push({ item, chip });
    }
  }

  // Which rows, for the days in sight from `index`: the days drawn ahead hold no empty rows
  // open. More rows than fit wait behind the button beside them.
  arrangeWhole(index) {
    if (!this.whole || !this.whole.length) return;
    const head = this.wholeMore.closest(".cal-head");
    const scroller = head.closest(".cal-scroll");
    const drawn = scroller && scroller.isConnected;
    const [before, top] = drawn ? [head.offsetHeight, scroller.scrollTop] : [0, 0];
    const most = allDayRows();
    const ends = [];
    const seen = this.whole.filter(({ item }) => item.day < index + this.count && item.day + item.days > index);
    for (const one of seen) {
      let lane = ends.findIndex((end) => end <= one.item.day);
      if (lane < 0) lane = ends.push(0) - 1;
      ends[lane] = one.item.day + one.item.days;
      one.lane = lane;
    }
    const rows = this.allDayOpen ? ends.length : Math.min(ends.length, most);
    for (const one of this.whole) one.chip.hidden = !seen.includes(one) || one.lane >= rows;
    for (const { chip, lane } of seen) chip.style.gridRow = String(lane + 2);
    const more = this.wholeMore;
    more.hidden = ends.length <= most;
    more.textContent = this.allDayOpen ? "−" : "+";
    more.setAttribute("aria-expanded", this.allDayOpen ? "true" : "false");
    more.setAttribute("aria-label", this.allDayOpen ? t("Show fewer all-day events") : t("Show every all-day event"));
    more.parentElement.style.gridRow = `2 / span ${Math.max(rows, 1)}`;
    head.classList.toggle("has-whole", rows > 0);
    // The hours stay where they are on the screen as the row above them opens or closes
    // (Safari does not keep them by itself; the stylesheet asks the others not to), counted
    // from where they were: near the last hour the browser moves them as the row closes.
    if (drawn) scroller.scrollTop = top + head.offsetHeight - before;
  }

  // Tapped: a task due can be ticked off here; a pause is changed where the streak is; the
  // timetable's whole day says what any class of it says.
  openWhole(item, anchor) {
    if (item.page) { // D375: a project's day opens its page
      location.assign(`/p/${this.token}/hq/${item.page}`);
      return;
    }
    if (!["due", "pause"].includes(item.kind)) {
      this.openInfo(item, item.day, anchor);
      return;
    }
    const day = this.data.days[item.day].label;
    const until = this.data.days[item.day + item.days - 1].label;
    const head = (kicker, title) => h("div", { class: `pop-head ${item.color === null || item.color === undefined ? "cn" : `c${item.color}`}` },
      h("span", { class: "colour-bar" }),
      h("div", { class: "grow" }, h("p", { class: "kicker" }, kicker), h("h3", {}, title)));
    if (item.kind === "pause") {
      this.openPop(anchor, [
        head(item.days > 1 ? `${day} – ${until}` : day, item.label),
        h("p", { class: "muted" }, t("Nothing is planned on these days, and your streak waits.")),
        h("div", { class: "pop-actions" }, h("a", { class: "btn btn-sm", href: `/p/${this.token}/you` }, t("Change the pause"))),
      ], item.label);
      return;
    }
    const tick = () => this.change("task.json", { name: item.label, done: !item.done },
      item.done ? t("Reopened. The plan makes room for it.") : t("Done. Its time is free again."));
    this.openPop(anchor, [
      head(`${item.late ? t("Past due") : t("Due")} · ${day} · ${item.time}`, item.label),
      item.course ? h("p", { class: "muted" }, item.course) : null,
      h("div", { class: "pop-actions" },
        h("a", { class: "btn btn-sm btn-ghost left", href: `/p/${this.token}/tasks` }, t("Open your tasks")),
        h("button", { type: "button", class: "btn btn-sm btn-primary", onclick: tick }, item.done ? t("Reopen") : t("Done"))),
    ], item.label);
  }

  // How much of the day is done (D158), C's bar under the day's name: the points its
  // sessions gave against what they can give; none on a day without sessions.
  dayPoints(points) {
    if (!points || !points.possible) return null;
    const said = t("{earned} of {possible} points", points);
    const fill = h("i");
    fill.style.width = `${Math.round((100 * points.earned) / points.possible)}%`;
    return h("span", { class: `cal-day-pts${points.earned ? " has" : ""}`, role: "img", "aria-label": said, title: said }, fill);
  }

  // -- a month (DECISIONS.md D79) ---------------------------------------------------
  // Six weeks, Monday first, around the month shown. Each day lists what tells most
  // first (exams and tests, then study sessions, then classes), as many as fit, and
  // how many more; the student's own busy times, the same every week, are left to
  // the views with hours. A day opens in the Day view, where things are moved.
  drawMonth(data) {
    this.data = data;
    this.loadedAt = data.at ||= Date.now();
    this.columns = null; // no hours here: nothing for the line of now or the labels
    const days = data.days;
    const month = this.first.slice(0, 7);
    const room = narrow() ? 4 : 3;
    const byDay = days.map(() => []);
    for (const item of data.items) if (byDay[item.day] && item.kind in MONTH_RANK && !this.isHidden(item)) byDay[item.day].push(item);
    // D303: whole days and deadlines, without an hour, before the day's hours.
    const wholes = days.map((_, d) => (data.all_day || []).filter((x) => !this.isHidden(x) && x.day <= d && d < x.day + x.days));
    const name = (item) => item.course || item.title || item.label;
    const head = h("div", { class: "month-head", "aria-hidden": "true" }, days.slice(0, 7).map((day) => h("span", {}, day.label.slice(0, 3))));
    const grid = h("div", { class: "month-grid" });
    days.forEach((day, d) => {
      const list = byDay[d].sort((a, b) => MONTH_RANK[a.kind] - MONTH_RANK[b.kind] || a.start - b.start);
      const words = [
        ...wholes[d].map((item) => (item.kind === "due" ? t("{name}, due {when}", { name: item.label, when: item.time }) : item.label)),
        ...list.map((item) => `${toClock(item.start)} ${item.label}`),
      ].join(", ");
      const tint = (item) => (item.color === null || item.color === undefined ? " cn" : ` c${item.color}`);
      const total = wholes[d].length + list.length;
      const chips = [
        ...wholes[d].map((item) => h("span", { class: `m-ev m-${item.kind === "due" ? "due" : MONTH_LOOK[item.kind] || "class"}${tint(item)}${item.done ? " done" : ""}` }, item.label)),
        ...list.map((item) => h("span", { class: `m-ev m-${MONTH_LOOK[item.kind]}${tint(item)}` },
          h("span", { class: "m-time" }, toClock(item.start)), " ", name(item))),
      ].slice(0, room);
      grid.append(h("button", {
        type: "button",
        class: `m-day${day.date.slice(0, 7) === month ? "" : " out"}${day.date === data.now.date ? " today" : ""}`,
        "aria-label": total ? t("{day}: {list}", { day: day.label, list: words }) : t("{day}: nothing on the calendar", { day: day.label }),
        onclick: () => {
          this.first = day.date;
          this.setView(1);
        },
      },
      h("span", { class: "m-dn" }, day.date.slice(8, 10).replace(/^0/, "")),
      h("span", { class: "m-evs", "aria-hidden": "true" }, chips),
      total > room ? h("span", { class: "m-more", "aria-hidden": "true" }, t("{n} more", { n: total - room })) : null));
    });
    const legend = this.legend(data.items);
    this.root.replaceChildren(this.frame(" cal-month", legend, head, grid));
    this.announce(0);
  }

  // -- motion (DECISIONS.md D30) -------------------------------------------------
  // After a change the plan may move sessions. A session's id changes with its time,
  // so blocks are paired by title, in order: the k-th "Self-test: Algebra 3" before
  // is the k-th after. Each slides from where it was to where it is (FLIP); a block
  // that was not there grows in. Layout only: the server has already decided.

  positions() {
    const found = new Map();
    this.root.querySelectorAll(".ev-study[data-key]").forEach((node) => {
      const list = found.get(node.dataset.key) || [];
      list.push(node.getBoundingClientRect());
      found.set(node.dataset.key, list);
    });
    return found;
  }

  slide(before) {
    if (still()) return;
    const ease = "cubic-bezier(0.22, 1, 0.36, 1)";
    this.root.querySelectorAll(".ev-study[data-key]").forEach((node) => {
      const was = (before.get(node.dataset.key) || []).shift();
      const now = node.getBoundingClientRect();
      if (!was) {
        node.animate([{ opacity: 0, transform: "scale(0.9)" }, { opacity: 1, transform: "none" }], { duration: 320, easing: ease });
        return;
      }
      const dx = was.left - now.left;
      const dy = was.top - now.top;
      if (Math.abs(dx) < 1 && Math.abs(dy) < 1 && Math.abs(was.height - now.height) < 1) return;
      node.animate(
        [{ transform: `translate(${dx}px, ${dy}px)`, zIndex: 5 }, { transform: "none", zIndex: 5 }],
        { duration: 560, easing: ease },
      );
    });
  }

  placeNow() {
    if (!this.data || !this.columns) return;
    this.root.querySelectorAll(".cal-now, .cal-now-label").forEach((n) => n.remove());
    const d = this.data.days.findIndex((day) => day.date === this.data.now.date);
    const minute = this.data.now.minute + (Date.now() - this.loadedAt) / 60000;
    if (d < 0 || minute < this.top || minute > this.bottom) return;
    // D157: the hour's colour from the sun ribbon, a sun while it is up and a moon after;
    // the line runs faintly across the other days, as Notion Calendar's does.
    const hour = (this.data.sun || [])[Math.min(Math.floor(minute / 60), 24)];
    const colour = (node) => {
      if (!hour) return node;
      node.style.setProperty("--hour-light", hour.light);
      node.style.setProperty("--hour-dark", hour.dark);
      return node;
    };
    this.columns.forEach((column, k) => {
      const line = colour(h("div", { class: `cal-now${k === d ? "" : " faint"}`, "aria-hidden": "true" }));
      line.style.top = `${(minute - this.top) * px()}px`;
      column.append(line);
    });
    // As Apple Calendar does: the time itself in the hour gutter, here in the hour's colour.
    const label = colour(h("div", { class: `cal-now-label${hour ? " sun" : ""}`, "aria-hidden": "true" },
      hour ? h("span", { class: "sunmark" }, hour.up ? "☀\ufe0e" : "☾") : null, toClock(Math.floor(minute))));
    label.style.top = `${(minute - this.top) * px()}px`;
    this.gutter.append(label);
    this.root.querySelectorAll(".cal-hour").forEach((hour) => {
      // Half of the label's height and half of the hour's: nearer, one would be written over the other (AUDIT 273).
      const near = Math.abs(parseFloat(hour.style.top) - (minute - this.top) * px()) < 18;
      hour.style.visibility = near ? "hidden" : "";
    });
  }

  // What a block shows when its title does not fit (AUDIT.md item 39): in a narrow
  // column the short name (the course, not "Self-test: …" or the room); lines
  // clamped to the block's height, the last one ending in an ellipsis. The full title
  // is in the popover and the tooltip.
  //
  // AUDIT.md item 350: a narrow block gives its room to the title first. Its points go,
  // then its hours, which its place on the grid says too; and a word wider than the block
  // goes on with the next line where there is one, where "Comput…" stood alone on a class
  // an hour and a half tall.
  //
  // AUDIT.md item 169: the writes first, then every measure, then the writes they call
  // for. Writing and measuring box by box made the browser work out the whole page's
  // styles again for each box: about 0.8 s of a week's 1.4 s on a slow laptop.
  fitLabels() {
    if (!this.columns || !this.columns.length) return;
    const narrowColumns = this.columns[0].clientWidth < 120;
    const dense = Boolean(this.root.querySelector(".cal.dense")); // D250: a phone's week
    const ruler = (this.ruler = this.ruler || document.createElement("canvas").getContext("2d"));
    const wide = (text) => ruler.measureText(text).width;
    const boxes = [];
    this.root.querySelectorAll(".ev:not(.ghost)").forEach((node) => {
      const label = node.querySelector(".l");
      if (!label) return;
      label.textContent = (dense && node.dataset.dense) || (narrowColumns && node.dataset.short) || node.dataset.full;
      node.classList.remove("tight", "slim", "no-points", "no-hours");
      boxes.push({ node, label });
    });
    let font = "";
    for (const box of boxes) {
      const { node, label } = box;
      const style = getComputedStyle(label);
      const its = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
      if (its !== font) ruler.font = font = its;
      const outer = getComputedStyle(node);
      const room = node.clientWidth - parseFloat(outer.paddingLeft) - parseFloat(outer.paddingRight);
      const words = `${label.dataset.glyph ? `${label.dataset.glyph}\u00a0` : ""}${label.textContent}`.split(/\s+/);
      const line = parseFloat(style.lineHeight) || parseFloat(style.fontSize) * 1.25;
      const tall = node.clientHeight - 6;
      const time = node.querySelector(".t");
      const hours = time && getComputedStyle(time).display !== "none" ? time.offsetHeight : 0;
      const few = Math.max(1, Math.floor((tall - hours) / line));
      const breaks = !node.classList.contains("short") && (dense || Math.floor(tall / line) > 2);
      box.tight = breaks ? room < 20 : Math.max(...words.map(wide)) > room + 0.5;
      box.slim = hours > 0 && wide("00:00–00:00") > room;
      box.lines = few;
      if (box.tight || !hours || node.clientWidth >= 120) continue;
      const needed = linesOf(words.map(wide), wide(" "), room);
      if (needed <= few) continue;
      box.pointless = true;
      box.hourless = Math.floor((tall - line - 1) / line) < needed; // nor do the hours fit under it
      box.lines = Math.max(1, Math.floor((tall - (box.hourless ? 0 : line + 1)) / line));
    }
    for (const { node, label, tight, slim, lines, pointless, hourless } of boxes) {
      node.classList.toggle("tight", tight);
      node.classList.toggle("slim", slim);
      node.classList.toggle("no-points", Boolean(pointless));
      node.classList.toggle("no-hours", Boolean(hourless));
      label.style.webkitLineClamp = tight ? "" : String(lines);
    }
  }

  box(box, d) {
    const from = Math.max(box.start, this.top);
    const to = Math.min(box.end, this.bottom);
    const colour = box.color === null || box.color === undefined ? "" : ` c${box.color}`;
    let cls = `ev ev-${box.kind}`;
    if (box.kind === "study") {
      cls += colour || " cn";
      if (box.done) cls += " past";
      if (box.reported) cls += ` reported-${box.reported}`;
    } else if (["calendar", "skipped", "quiz", "mock"].includes(box.kind)) cls += colour;
    else if (box.kind === "studied") cls += colour || " cn";
    else if (box.kind === "partial") cls += ` ev-exam${colour}`;
    // What is over fades, as in Notion Calendar (D157): a class once it began, a session
    // once it ended (above).
    if (box.kind !== "study" && box.past) cls += " past";
    else if (box.kind === "own" && box.own === "class") cls += ` ev-class${colour}`;
    const waits = this.week && STUDY.includes(box.kind); // behind what is put in, and not to be touched (D414)
    if (waits) cls += " waiting";
    else if (box.movable) cls += " movable";
    const tall = (to - from) * px();
    if (tall < 34) cls += " short";
    if (box.under) cls += " under";
    let label = box.label;
    let short = "";
    if (box.kind === "own") {
      const kind = this.kindLabel(this.data.activities[box.row].kind);
      // A class is its course, as in a timetable; other busy times say what they are.
      if (box.own !== "class" && kind.toLowerCase() !== label.toLowerCase()) label = `${label} · ${kind}`;
      short = box.label;
    } else if (box.kind === "study") {
      short = box.session_kind === "task" ? box.title : box.course || box.title;
    } else if (["calendar", "skipped", "quiz", "mock", "partial", "studied"].includes(box.kind) && box.course) {
      short = box.course;
    }
    const span = `${toClock(box.start)}–${toClock(box.end)}`;
    const node = h("div", {
      class: cls,
      tabindex: waits ? "-1" : "0",
      role: "button",
      "aria-disabled": waits ? "true" : null,
      title: `${label}\n${span}`,
      "data-full": label,
      "data-short": short || null,
      "data-dense": box.kind === "exam" ? box.course || null : null, // red says the rest
      "data-key": box.kind === "study" ? `${box.session_kind || ""}|${box.title || label}` : null,
      "aria-label": t("{label}, {day}, {start} to {end}", { label, day: this.data.days[d].label, start: toClock(box.start), end: toClock(box.end) })
        + (box.points ? `, ${t("{earned} of {possible} points", box.points)}` : ""),
    },
    // D157: the title first, the time under it, smaller; D59 to D156 had the time first.
    h("span", {
      class: "l",
      "data-glyph": box.kind === "study" ? (DONE.includes(box.reported) ? "✓" : GLYPHS[box.session_kind] || null) : box.kind === "studied" ? "✓" : null,
    }, label),
    h("span", { class: "t" }, h("span", { class: "tm" }, toClock(box.start), h("span", { class: "to" }, `–${toClock(box.end)}`)), this.pointsMark(box.points)));
    node.style.top = `${(from - this.top) * px()}px`;
    node.style.height = `${Math.max(tall - 2, 16)}px`;
    const inset = box.over ? (narrow() && this.count > 3 ? 6 : 14) : 0; // the skipped class's edge, behind
    node.style.left = `calc(${inset + 2}px + (100% - ${inset}px) * ${box.lane / box.lanes})`;
    node.style.width = `calc((100% - ${inset}px) * ${1 / box.lanes} - 4px)`;
    if (box.pinned || box.put) node.append(pinIcon());
    // Done is the ✓ before the title (D157); the other answers keep their mark in the corner.
    if (box.reported && !DONE.includes(box.reported)) node.append(h("span", { class: "mark", "aria-hidden": "true" }, MARKS[box.reported] || ""));
    if (waits) return node;
    // D413: a class, a test and an exam whose day the student gave are moved like the rest. An exam lasts what
    // it lasts: it has no edge to pull.
    const draggable = box.kind === "own" || box.kind === "lunch" || Boolean(box.movable);
    if (draggable && box.kind !== "exam" && (!this.setup || box.kind === "own")) node.append(h("div", { class: "grip", "aria-hidden": "true" }));

    const open = () => {
      if (box.kind === "study") this.openSession(box, node);
      else if (box.kind === "own") this.openActivity(box.row, d, node);
      else this.openInfo(box, d, node);
    };
    node.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        open();
      } else if (box.kind === "own" && (event.key === "Delete" || event.key === "Backspace")) {
        event.preventDefault();
        this.removeActivity(box.row);
      }
    });
    node.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      event.stopPropagation();
      // A finger on the timetable scrolls; a busy time, or a session the student may move
      // (D294: the owner could not move one by touch), is lifted once held still (AUDIT 175:
      // a swipe over one moved it).
      const touchDrag = draggable;
      if (draggable && touchDrag && event.pointerType === "touch") {
        this.holdOrSwipe(event, node, () => open(), () => {
          node.classList.add("lifted");
          if (navigator.vibrate) navigator.vibrate(10);
          this.drag(event, node, box, d, open, () => node.classList.remove("lifted"));
        });
        return;
      }
      if (!draggable || event.pointerType === "touch") {
        const x0 = event.clientX;
        const y0 = event.clientY;
        const up = (e) => {
          node.removeEventListener("pointerup", up);
          if (Math.abs(e.clientX - x0) + Math.abs(e.clientY - y0) < 8) open();
        };
        node.addEventListener("pointerup", up);
        return;
      }
      this.drag(event, node, box, d, open);
    });
    return node;
  }

  // A session's points beside its time (D158): what doing it gives, then what it gave.
  pointsMark(points) {
    if (!points || points.state === "skipped") return null;
    const text = points.state === "to do" ? `+${this.data.points_rule.done}` : String(points.earned);
    return h("span", { class: `pts is-${points.state.replace(" ", "-")}` }, " · ", text);
  }

  kindLabel(kind) {
    return (this.data.kinds.find((k) => k.id === kind) || { label: t("Busy") }).label;
  }

  // -- dragging ----------------------------------------------------------------

  // AUDIT 175: a finger on a busy time. Its box takes the touch (touch-action: none, or
  // the browser cancels the pointer the moment a held box starts to move), so a swipe
  // is scrolled here, the calendar following the finger and gliding on after it; a
  // finger held still for HOLD_MS lifts the box (`lift`); a tap opens it (`tap`).
  holdOrSwipe(event, node, tap, lift) {
    const scroller = this.root.querySelector(".cal-scroll");
    const id = event.pointerId;
    const x0 = event.clientX;
    const y0 = event.clientY;
    const top0 = scroller.scrollTop;
    const left0 = scroller.scrollLeft;
    const track = [{ x: x0, y: y0, t: performance.now() }];
    let swiping = false;
    const quit = () => {
      clearTimeout(hold);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
    };
    const move = (e) => {
      if (e.pointerId !== id) return;
      const dx = e.clientX - x0;
      const dy = e.clientY - y0;
      if (!swiping && Math.abs(dx) + Math.abs(dy) > HOLD_SLOP) {
        swiping = true;
        clearTimeout(hold);
        scroller.classList.add("dragging"); // the days' snapping waits for the end
      }
      if (!swiping) return;
      scroller.scrollTop = top0 - dy;
      scroller.scrollLeft = left0 - dx;
      track.push({ x: e.clientX, y: e.clientY, t: performance.now() });
      if (track.length > 5) track.shift();
    };
    const up = (e) => {
      if (e.pointerId !== id) return;
      quit();
      if (!swiping) {
        if (e.type === "pointerup") tap();
        return;
      }
      this.glide(scroller, track);
    };
    const hold = setTimeout(() => {
      quit();
      lift();
    }, HOLD_MS);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
  }

  // A swipe scrolled by hand glides on at the finger's last speed, slowing down, as the
  // browser's own scrolling does; with motion reduced it stops where the finger left.
  glide(scroller, track) {
    const a = track[0];
    const b = track[track.length - 1];
    const ms = Math.max(b.t - a.t, 1);
    let vx = (b.x - a.x) / ms;
    let vy = (b.y - a.y) / ms;
    let prev = performance.now();
    const step = (now) => {
      const dt = now - prev;
      prev = now;
      scroller.scrollTop -= vy * dt;
      scroller.scrollLeft -= vx * dt;
      const slow = 0.996 ** dt;
      vx *= slow;
      vy *= slow;
      if (Math.abs(vx) + Math.abs(vy) > 0.02) requestAnimationFrame(step);
      else scroller.classList.remove("dragging");
    };
    if (still()) scroller.classList.remove("dragging");
    else requestAnimationFrame(step);
  }

  minuteAt(column, clientY) {
    return this.top + (clientY - column.getBoundingClientRect().top) / px();
  }

  dayAt(clientX) {
    for (let d = 0; d < this.columns.length; d++) {
      const rect = this.columns[d].getBoundingClientRect();
      if (clientX >= rect.left && clientX < rect.right) return d;
    }
    return null;
  }

  autoscroll(clientY, clientX = null, sideways = Infinity) {
    const scroller = this.root.querySelector(".cal-scroll");
    const rect = scroller.getBoundingClientRect();
    const head = scroller.querySelector(".cal-head");
    if (clientY < rect.top + (head ? head.offsetHeight : 36)) scroller.scrollTop -= 12;
    else if (clientY > rect.bottom - 36 - parseFloat(getComputedStyle(scroller).paddingBottom)) scroller.scrollTop += 12; // over the tab bar (D315)
    // A block dragged to the strip's edge carries it along, a few pixels at a time
    // (snapping is off meanwhile, or the strip would spring back). D294: only once it has
    // been carried sideways, and on a phone only over the hours or the right edge: a session
    // grabbed in the first column, by its left side, was carried into the day before.
    if (!this.strip || clientX === null || sideways < 24) return;
    const edge = narrow() ? 4 : 28;
    if (clientX < rect.left + gutterWidth() + edge) {
      scroller.classList.add("dragging");
      scroller.scrollLeft -= 10;
    } else if (clientX > rect.right - edge - 12) {
      scroller.classList.add("dragging");
      scroller.scrollLeft += 10;
    }
  }

  endDrag() {
    const scroller = this.root.querySelector(".cal-scroll");
    if (scroller) scroller.classList.remove("dragging");
  }

  drag(event, node, box, d0, open, done = () => {}) {
    event.preventDefault();
    const resizing = event.target.classList.contains("grip");
    const length = box.end - box.start;
    const grab = this.minuteAt(this.columns[d0], event.clientY) - box.start;
    const x0 = event.clientX;
    const y0 = event.clientY;
    let moved = false;
    let d = d0;
    let start = box.start;
    let end = box.end;
    // Listened to on the window, not the box: moving the box to another day's
    // column takes it out of the page for an instant, and the browser then drops
    // its pointer capture, so the release would never reach it.
    const pointer = event.pointerId;
    const move = (e) => {
      if (e.pointerId !== pointer) return;
      if (!moved && Math.abs(e.clientX - x0) + Math.abs(e.clientY - y0) < 5) return;
      moved = true;
      this.closePop();
      node.classList.add("dragging");
      this.autoscroll(e.clientY, resizing ? null : e.clientX, Math.abs(e.clientX - x0));
      if (resizing) {
        end = Math.min(Math.max(snap(this.minuteAt(this.columns[d], e.clientY)), start + SNAP), 1440);
      } else {
        const over = box.kind === "lunch" ? null : this.dayAt(e.clientX); // the same every day
        if (over !== null && this.data.days[over].in_horizon) d = over;
        const at = snap(this.minuteAt(this.columns[d], e.clientY) - grab);
        // Carried to another day at its own hour, a class of 8:35 stays at 8:35.
        start = Math.min(Math.max(at === snap(box.start) ? box.start : at, 0), 1440 - length);
        end = start + length;
        if (node.parentElement !== this.columns[d]) this.columns[d].append(node);
        node.style.left = "2px";
        node.style.width = "calc(100% - 4px)";
      }
      node.style.top = `${(start - this.top) * px()}px`;
      node.style.height = `${(end - start) * px() - 2}px`;
      node.querySelector(".t").textContent = `${toClock(start)}–${toClock(end)}`;
    };
    const stop = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", cancel);
      this.endDrag();
      done();
    };
    const up = (e) => {
      if (e.pointerId !== pointer) return;
      stop();
      if (!moved) {
        open();
        return;
      }
      node.classList.remove("dragging");
      if (d === d0 && start === box.start && end === box.end) return;
      node.classList.add("saving");
      const day = this.data.days[d];
      const to = `${day.date}T${toClock(start)}`;
      const done = resizing ? t("It lasts {length} now.", { length: lasts(end - start) }) : t("Moved.");
      if (box.kind === "study" && resizing) {
        this.byHand(`sessions/${box.id}/move`, { to: box.at.slice(0, 16), minutes: end - start }, done);
      } else if (box.kind === "study") {
        this.byHand(`sessions/${box.id}/move`, { to }, done);
      } else if (box.kind === "calendar") {
        this.byHand("lecture/move.json", { at: box.at, ref: box.ref, to, minutes: end - start }, done);
      } else if (TESTS.includes(box.kind)) {
        this.byHand("test/move.json", { at: box.at, ref: box.ref, day: day.date, start: toClock(start), end: toClock(end) }, done);
      } else if (box.kind === "exam") {
        this.byHand("exam/move.json", { course: box.course, to }, done);
      } else if (box.kind === "lunch") {
        // D371: that day's lunch alone, as one time of a repeated event; every day in a tap more.
        const hours = { lunch: "free", lunch_start: toClock(start), lunch_end: toClock(end) };
        const said = { start: toClock(start), end: toClock(end), day: day.label };
        this.byHand("routine.json", { ...hours, on: day.date }, t("Lunch is {start}–{end} on {day}.", said), {
          label: t("Every day"),
          run: () => this.byHand("routine.json", { ...hours, on: "" }, t("Lunch is {start}–{end} every day now.", said)),
        });
      } else {
        const rows = this.data.activities.map((r) => ({ ...r }));
        // With Alt, as in other calendars, it stays and a copy of it is put there.
        const copied = e.altKey && !resizing;
        const row = copied ? { ...rows[box.row] } : rows[box.row];
        if (copied) rows.push(row);
        row.start = toClock(start);
        row.end = toClock(end);
        if (row.date) row.date = day.date;
        else row.weekday = day.weekday;
        this.saveActivities(rows, copied ? t("Copied.") : done);
      }
    };
    const cancel = (e) => {
      if (e.pointerId !== pointer) return;
      stop();
      this.draw(this.data);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", cancel);
  }

  wireColumn(column, d) {
    column.addEventListener("pointerdown", (event) => {
      if (event.button !== 0 || event.target !== column) return;
      const origin = snap(this.minuteAt(column, event.clientY));
      if (this.week && this.pop) { // a click beside an open sheet closes it, and puts nothing in
        this.closePop();
        return;
      }
      if (event.pointerType === "touch") {
        // D294, as Google Calendar does: a tap puts a placeholder of an hour there, and a tap on
        // the placeholder opens the form; a tap that only stopped a scroll, or a swipe (up and
        // down or across the days, which the browser then cancels), adds nothing.
        const x0 = event.clientX;
        const y0 = event.clientY;
        const calm = performance.now() - this.scrolledAt > SCROLL_CALM_MS;
        const up = (e) => {
          column.removeEventListener("pointerup", up);
          column.removeEventListener("pointercancel", off);
          if (!calm || Math.abs(e.clientY - y0) >= 10 || Math.abs(e.clientX - x0) >= 10) return;
          if (this.week && this.brush?.label) this.dab(d, Math.min(origin, 1440 - 60), Math.min(origin + 60, 1440));
          else this.placeholder(d, origin);
        };
        const off = () => {
          column.removeEventListener("pointerup", up);
          column.removeEventListener("pointercancel", off);
        };
        column.addEventListener("pointerup", up);
        column.addEventListener("pointercancel", off);
        return;
      }
      event.preventDefault();
      this.closePop();
      const ghost = h("div", { class: "ev ghost" }, h("span", { class: "t" }));
      column.append(ghost);
      let from = origin;
      let to = origin + SNAP;
      const drawGhost = () => {
        ghost.style.top = `${(from - this.top) * px()}px`;
        ghost.style.height = `${(to - from) * px()}px`;
        ghost.style.left = "2px";
        ghost.style.width = "calc(100% - 4px)";
        ghost.firstChild.textContent = `${toClock(from)}–${toClock(to)}`;
      };
      drawGhost();
      column.setPointerCapture(event.pointerId);
      const move = (e) => {
        this.autoscroll(e.clientY);
        const here = Math.min(Math.max(snap(this.minuteAt(column, e.clientY)), this.top), this.bottom);
        from = Math.min(origin, here);
        to = Math.max(origin, here);
        if (to - from < SNAP) to = from + SNAP;
        drawGhost();
      };
      const stop = () => {
        column.removeEventListener("pointermove", move);
        column.removeEventListener("pointerup", up);
        column.removeEventListener("pointercancel", stop);
      };
      const up = () => {
        stop();
        if (to - from <= SNAP) to = Math.min(from + 60, 1440);
        drawGhost();
        if (this.week) this.dab(d, from, to, ghost);
        else this.openCreate(d, from, to, ghost);
      };
      column.addEventListener("pointermove", move);
      column.addEventListener("pointerup", up);
      column.addEventListener("pointercancel", () => {
        stop();
        ghost.remove();
      });
    });
  }

  // D294: the placeholder a tap leaves on empty time, an hour from the quarter tapped; a tap on
  // it opens the form for that hour, a tap elsewhere moves it there.
  placeholder(d, origin) {
    this.root.querySelectorAll(".ev.ghost").forEach((g) => g.remove());
    const from = Math.min(origin, 1440 - 60);
    const to = from + 60;
    const ghost = h("div", { class: "ev ghost placeholder", role: "button", tabindex: "0", "aria-label": t("Block this time") },
      h("span", { class: "t" }, `${toClock(from)}–${toClock(to)}`));
    ghost.style.top = `${(from - this.top) * px()}px`;
    ghost.style.height = `${(to - from) * px()}px`;
    ghost.style.left = "2px";
    ghost.style.width = "calc(100% - 4px)";
    // The tap that placed it ends in a click on it, under the same finger: only a later tap opens.
    const born = performance.now();
    const open = (event) => {
      event.stopPropagation();
      if (event.type === "click" && performance.now() - born < 400) return;
      this.openCreate(d, from, to, ghost);
    };
    ghost.addEventListener("click", open);
    ghost.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") open(event);
    });
    this.columns[d].append(ghost);
    if (navigator.vibrate) navigator.vibrate(8);
  }

  // D294: the hours taller or shorter, as a pinch does in Google and Apple Calendar: two fingers
  // on a phone, ctrl and the wheel (a laptop's pinch) elsewhere. While the fingers move the grid is
  // stretched; when they lift it is drawn again at the new size, the hour between them kept where
  // it was. The size is kept on this device.
  wireZoom(scroll, body) {
    let pinch = null;
    const distance = (a, b) => Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
    const anchorAt = (clientY) => {
      const top = body.getBoundingClientRect().top;
      return { clientY, minute: (clientY - top) / px() };
    };
    const settle = (factor, anchor) => {
      const next = clampZoom(zoom * factor);
      if (Math.abs(next - zoom) < 0.01) return;
      zoom = next;
      try {
        window.localStorage.setItem(`${ZOOM_KEY}-${narrow() ? "narrow" : "wide"}`, String(zoom));
      } catch {
        /* not kept; the size still applies now */
      }
      const offset = anchor.clientY - scroll.getBoundingClientRect().top - (body.offsetTop || 0);
      this.draw(this.data);
      const again = this.root.querySelector(".cal-scroll");
      if (again) again.scrollTop = Math.max(anchor.minute * px() - offset, 0);
    };
    scroll.addEventListener("touchstart", (event) => {
      if (event.touches.length !== 2) return;
      const [a, b] = event.touches;
      pinch = { d0: distance(a, b), anchor: anchorAt((a.clientY + b.clientY) / 2), factor: 1 };
      body.style.transformOrigin = `0 ${pinch.anchor.minute * px()}px`;
    }, { passive: true });
    scroll.addEventListener("touchmove", (event) => {
      if (!pinch || event.touches.length !== 2) return;
      event.preventDefault(); // the fingers zoom the hours, not the page
      const [a, b] = event.touches;
      const factor = clampZoom(zoom * (distance(a, b) / pinch.d0)) / zoom;
      pinch.factor = factor;
      body.style.transform = `scaleY(${factor})`;
    }, { passive: false });
    const end = (event) => {
      if (!pinch || event.touches.length >= 2) return;
      const { factor, anchor } = pinch;
      pinch = null;
      body.style.transform = "";
      settle(factor, anchor);
    };
    scroll.addEventListener("touchend", end);
    scroll.addEventListener("touchcancel", end);
    // AUDIT 207: Safari zooms the whole page on a pinch through its own gesture events, which
    // come before the second finger's touchmove; refused here, the pinch is the hours' alone.
    // Only Safari sends them; elsewhere these do nothing.
    for (const kind of ["gesturestart", "gesturechange"]) {
      scroll.addEventListener(kind, (event) => event.preventDefault(), { passive: false });
    }
    let wheel = null;
    let gathered = 1; // the wheel's steps since the last drawing, multiplied
    scroll.addEventListener("wheel", (event) => {
      if (!event.ctrlKey) return;
      event.preventDefault();
      const anchor = anchorAt(event.clientY);
      gathered *= Math.exp(-event.deltaY * 0.01);
      clearTimeout(wheel);
      wheel = setTimeout(() => {
        const factor = gathered;
        gathered = 1;
        settle(factor, anchor);
      }, 60);
    }, { passive: false });
  }

  // D294: the courses' switches, shown on a phone only when asked for (the button in the bar), so
  // the grid has the screen. The hours stay where they were on it.
  toggleLegend() {
    this.legendShown = !this.legendShown;
    const cal = this.root.querySelector(".cal");
    if (!cal) return this.legendShown;
    const hours = cal.querySelector(".cal-scroll");
    const before = hours && hours.scrollTop - hours.getBoundingClientRect().top;
    cal.classList.toggle("show-legend", this.legendShown);
    if (hours) hours.scrollTop = before + hours.getBoundingClientRect().top;
    return this.legendShown;
  }

  // The calendar and its courses' switches: under the button that shows them on a phone, where at
  // the foot they lay under the floating tab bar (AUDIT 255); under the calendar on a laptop.
  frame(kind, legend, ...rest) {
    return h("div", { class: `cal${kind}${this.legendShown ? " show-legend" : ""}` }, narrow() ? [legend, ...rest] : [...rest, legend]);
  }

  // -- popovers ----------------------------------------------------------------

  closePop() {
    if (!this.pop) return;
    const { node, backdrop, cleanup } = this.pop;
    this.pop = null;
    cleanup();
    node.remove();
    if (backdrop) {
      backdrop.remove();
      dimTop(0);
    }
    this.root.querySelectorAll(".ev.ghost").forEach((g) => g.remove());
  }

  openPop(anchor, content, label) {
    this.closePop();
    const sheet = narrow();
    if (sheet) document.querySelectorAll(".toast").forEach((said) => said.remove()); // it lay over the sheet's fields
    const node = h("div", { class: `pop${sheet ? " sheet" : ""}`, role: "dialog", "aria-label": label }, content);
    const backdrop = sheet ? h("div", { class: "backdrop" }) : null;
    if (backdrop) {
      document.body.append(backdrop);
      dimTop(0.3);
    }
    document.body.append(node);
    node.querySelectorAll("input[data-clock]").forEach(clockField); // the app's clock on a computer (D172)
    // AUDIT 200: placed again whenever it grows (a fold opened, "Move it"), so its
    // bottom never leaves the screen; placed once, a fold opened near the bottom ran
    // past it and its button could not be reached.
    let watch = null;
    if (!sheet && anchor) {
      const place = () => {
        const rect = anchor.getBoundingClientRect();
        const width = node.offsetWidth;
        const heightPx = node.offsetHeight;
        let left = rect.right + 8;
        if (left + width > window.innerWidth - 8) left = rect.left - width - 8;
        if (left < 8) left = Math.min(Math.max(rect.left, 8), window.innerWidth - width - 8);
        const top = Math.max(Math.min(Math.max(rect.top, 8), window.innerHeight - heightPx - 8), 8);
        node.style.left = `${left}px`;
        node.style.top = `${top}px`;
      };
      place();
      if ("ResizeObserver" in window) {
        watch = new ResizeObserver(place);
        watch.observe(node);
      }
    }
    const keys = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        this.closePop();
        if (anchor && anchor.focus) anchor.focus();
      }
    };
    const outside = (event) => {
      if (!node.contains(event.target)) this.closePop();
    };
    document.addEventListener("keydown", keys);
    setTimeout(() => document.addEventListener("pointerdown", outside), 0);
    this.pop = {
      node,
      backdrop,
      cleanup: () => {
        document.removeEventListener("keydown", keys);
        document.removeEventListener("pointerdown", outside);
        if (watch) watch.disconnect();
      },
    };
    // A sheet of times opens with none of them open: the sheet itself is focused.
    const times = node.querySelector("input[data-clock]");
    if (times) node.tabIndex = -1;
    // Nor does a session's sheet with one of its answers ringed, as if it were chosen (D306).
    const answers = node.querySelector(".nrn-answer");
    if (answers) node.tabIndex = -1;
    const focus = times || answers ? node : node.querySelector("input, button");
    if (focus && !sheet) focus.focus();
    return node;
  }

  openInfo(box, d, anchor) {
    if (box.kind === "lunch" || box.kind === "commute") {
      this.openRoutine(anchor, box.kind, box.kind === "lunch" ? { ...box, date: this.data.days[d].date, day: this.data.days[d].label } : null);
      return;
    }
    const day = this.data.days[d];
    const until = box.all_day && box.days > 1 ? ` – ${this.data.days[d + box.days - 1].label}` : "";
    const colour = box.color === null || box.color === undefined ? "" : `c${box.color}`;
    this.openPop(anchor, [
      h("div", { class: `pop-head ${colour}` },
        h("span", { class: "colour-bar" }),
        h("div", { class: "grow" },
          h("p", { class: "kicker" }, box.all_day ? `${day.label}${until} · ${t("All day")}` : `${day.label} · ${toClock(box.start)}–${toClock(box.end)}`),
          h("h3", {}, box.label))),
      h("p", { class: "muted" }, box.kind === "studied"
        ? t("Studied with the timer, {length}: your own choice, beside the plan.", { length: lasts(box.minutes) })
        : box.kind === "personal"
        ? t("You are busy in your own calendar. What it is stays there: only the time is read.")
        : box.all_day && box.kind === "calendar"
        ? (box.free ? t("From your timetable, marked as free: sessions can be planned on it.") : t("From your timetable. Nothing is planned on it."))
        : box.kind === "exam"
        ? (box.given ? t("You gave its date. Practice sessions are planned in the two weeks before it.") : t("An exam from your timetable. Practice sessions are planned in the two weeks before it."))
          : box.kind === "skipped" && box.all_day
            ? t("From your timetable. You study on it: its hours are free for the plan.")
          : box.missed
            ? this.missedWords(box)
          : box.kind === "skipped" && box.busy
            ? (box.weekly ? t("You skip this class every week: its time stays busy.") : t("You skip this class: its time stays busy."))
          : box.kind === "skipped"
            ? (box.weekly ? t("You skip this class every week: its time is free for the plan.") : t("You skip this class: its time is free for the plan."))
            : box.kind === "quiz"
              ? t("A quiz in class. An hour to prepare for it is in your tasks.")
              : box.kind === "mock"
                ? t("A mock exam in class: it counts as exam practice for its course.")
                : box.kind === "partial"
                  ? `${t("A partial exam: practice is planned in the days before it.")} ${box.exempt ? t("Its material leaves the final exam.") : t("Its material stays for the final exam.")}`
                  : t("From your timetable. Nothing is planned at the same time.")),
      box.catch_up && box.kind === "skipped" ? h("p", { class: "hint" }, t("Its catch-up is in your tasks: {name}.", { name: box.catch_up })) : null,
      box.put && box.kind === "calendar" ? h("p", { class: "hint" }, t("You put it here, this time only."), " ",
        h("button", { type: "button", class: "btn btn-sm btn-plain", onclick: () => this.change("lecture.json", { at: box.at, ref: box.ref, action: "restore" }, t("Back where your timetable has it."), this.undoing) }, t("Put it back"))) : null,
      ...(box.kind === "exam" && box.movable ? [h("hr"), ...this.elsewhere(box)] : []),
      box.missed?.sid ? h("p", { class: "hint" }, h("a", { href: `/s/${this.token}/${box.missed.sid}` }, t("Open its session"))) : null,
      ...this.lectureActions(box),
      box.kind === "studied" ? h("div", { class: "pop-actions" }, h("a", { class: "btn btn-sm", href: `/p/${this.token}/post/${box.post}` }, t("Open it in your diary"))) : null,
      box.kind === "personal" ? h("div", { class: "pop-actions" }, h("a", { class: "btn btn-sm", href: `/p/${this.token}/connections#cx-calendar` }, t("Connections"))) : null,
    ], box.label);
  }

  // D343: a class the student missed, or will: when the plan has it learned.
  missedWords(box) {
    const { says, learned } = box.missed;
    if (learned) return t("You missed this class, and learned it on {day}.", { day: says });
    if (says) return t("You learn this class on your own: {when}.", { when: says });
    return t("You study this class on your own: it does not fit before the exam yet.");
  }

  // What dragging does, with its day and its hours to fill in: a test (D277), a class and an exam the student
  // gave the day of (D413), put where they are this time.
  elsewhere(box) {
    const field = (id, type, value, label) => h("input", { id, type, value, "aria-label": label, required: true });
    const day = field("move-day", "date", box.at?.slice(0, 10) || this.data.days[box.day].date, t("Day"));
    const from = field("move-from", "time", toClock(box.start), t("Starts"));
    const to = box.kind === "exam" ? null : field("move-to", "time", toClock(box.end), t("Ends"));
    [from, to].forEach((input) => input?.setAttribute("data-clock", ""));
    const move = () => {
      const at = `${day.value}T${from.value}`;
      if (box.kind === "exam") this.byHand("exam/move.json", { course: box.course, to: at }, t("Moved."));
      else if (TESTS.includes(box.kind)) this.byHand("test/move.json", { at: box.at, ref: box.ref, day: day.value, start: from.value, end: to.value }, t("Moved."));
      else this.byHand("lecture/move.json", { at: box.at, ref: box.ref, to: at, minutes: toMin(to.value) - toMin(from.value) }, t("Moved."));
    };
    const fields = [
      h("div", { class: "row two when" }, h("div", {}, day), h("div", {}, from), to && h("div", {}, to)),
      h("p", { class: "hint" }, narrow() ? t("Or hold it on the calendar, then drag it.") : t("Or drag it on the calendar.")),
      h("div", { class: "pop-actions" }, h("button", { type: "button", class: "btn btn-primary", onclick: move }, t("Move it"))),
    ];
    if (box.kind !== "calendar") return [h("p", { class: "label" }, t("Is it at another time?")), ...fields];
    return [h("details", { class: "pop-more" }, h("summary", {}, t("Is it at another time?")), ...fields)];
  }

  // A class of the timetable is the student's to skip, once or every week, and to
  // catch up on alone (D60); the server decides, the calendar asks.
  lectureActions(box) {
    if (!["calendar", "skipped", ...TESTS].includes(box.kind) || !box.at) return [];
    const send = (action, every_week, done, exempt = false, free = false) => () =>
      this.change("lecture.json", { at: box.at, ref: box.ref, action, every_week, exempt, free }, done, this.undoing);
    if (box.kind === "skipped") {
      return [h("div", { class: "pop-actions" }, h("button", {
        type: "button",
        class: "btn btn-sm btn-tinted",
        onclick: send("restore", false, box.all_day ? t("Kept clear again.") : t("Back in your week.")),
      }, box.all_day ? t("Keep it clear") : box.weekly ? t("Restore every week") : box.missed && box.past ? t("I was there after all") : t("Restore")))];
    }
    // D303: a whole day is no class to skip nor a test: it is given to the plan, or not.
    if (box.all_day && box.kind === "calendar") {
      if (box.past || box.free) return [];
      return [h("div", { class: "pop-actions" }, h("button", {
        type: "button",
        class: "btn btn-sm btn-tinted",
        onclick: send("skip", false, t("The plan can use it now."), false, true),
      }, box.days > 1 ? t("Study on these days anyway") : t("Study on this day anyway")))];
    }
    if (TESTS.includes(box.kind)) {
      if (box.past || box.all_day) return [];
      return [
        h("hr"),
        ...this.elsewhere(box),
        h("div", { class: "pop-actions" }, h("button", {
          type: "button",
          class: "btn btn-sm",
          onclick: send("restore", false, t("Back to an ordinary class.")),
        }, t("It's an ordinary class"))),
      ];
    }
    // D343: one behind the student was not at: learned before it is tested.
    if (box.past) {
      return box.catchable ? [h("div", { class: "pop-actions" }, h("button", {
        type: "button",
        class: "btn btn-sm btn-tinted",
        onclick: send("self", false, t("You learn it first, then the plan tests you on it.")),
      }, t("I missed this lecture")))] : [];
    }
    // A test announced in class (D61): the plan prepares for it.
    const exempt = h("input", { type: "checkbox" });
    const test = [
      h("hr"),
      h("p", { class: "label" }, t("Is it a test?")),
      h("div", { class: "pop-actions stacked" },
        h("button", { type: "button", class: "btn btn-sm", onclick: send("quiz", false, t("Marked as a quiz. An hour to prepare is in your tasks.")) },
          t("Pop-up quiz")),
        h("button", { type: "button", class: "btn btn-sm", onclick: send("mock", false, t("Marked as a mock exam. It counts as exam practice.")) },
          t("Mock exam")),
        h("button", { type: "button", class: "btn btn-sm", onclick: () => send("partial", false, t("Marked as a partial exam. Practice is planned before it."), exempt.checked)() },
          t("Partial exam"))),
      h("label", { class: "check check-long" }, exempt, ` ${t("Passing it takes its material off the final exam")}`),
    ];
    // D275: a class skipped stays busy (an interview, a doctor), unless its time is given to the plan.
    const free = h("input", { type: "checkbox" });
    const skip = (weekly) => () => send("skip", weekly,
      free.checked ? t("Skipped. Its time is free for the plan.") : weekly ? t("Skipped every week from this one on.") : t("Skipped. Its time stays busy."),
      false, free.checked)();
    return [
      h("hr"),
      h("p", { class: "label" }, t("Can't go?")),
      h("div", { class: "pop-actions stacked" },
        h("button", { type: "button", class: "btn btn-sm btn-tinted", onclick: send("self", false, t("Skipped. A catch-up as long as the class is in your plan.")) },
          t("Skip it and study it on my own")),
        h("button", { type: "button", class: "btn btn-sm", onclick: skip(false) }, t("Skip this one")),
        h("button", { type: "button", class: "btn btn-sm btn-ghost", onclick: skip(true) }, t("Skip it every week"))),
      h("label", { class: "check check-long" }, free, ` ${t("Use its time to study")}`),
      h("hr"),
      ...this.elsewhere(box),
      ...test,
    ];
  }

  // D343: a self-test on lectures the student was not at, said in one tap; or one being learned that
  // they were at after all. Of what was taught before the plan, which ones is asked on the course's page.
  missedAsk(box) {
    const say = (there, words, done) => h("button", {
      type: "button",
      class: `btn btn-sm${there ? " btn-plain" : ""}`,
      onclick: () => this.change(`sessions/${box.id}/missed`, { there }, done),
    }, words);
    if (box.session_kind === "learn" && !box.reported) return h("p", {}, say(true, t("I was there after all"), t("Back to a self-test.")));
    const m = box.missable;
    if (!m || m.some) return null;
    return h("p", {}, say(false, t(m.n === 1 ? "I missed this lecture" : "I missed these lectures"), t("You learn it first, then the plan tests you on it.")));
  }

  // D341: why a self-test now, in figures and not in sentences, as `_why_now.html` draws them on Today.
  whyNow(box) {
    const f = box.figures;
    if (!f) return [];
    const stat = (value, said) => h("p", { class: "nx-stat" }, h("b", {}, value), h("span", {}, said));
    const exam = !f.days ? t("Exam today.") : t(f.days === 1 ? "Exam in {n} day." : "Exam in {n} days.", { n: f.days });
    return [
      h("div", { class: "nx-stakes why-now" },
        box.started ? null : stat(`${f.now}\u00a0%`, t("recalled now")),
        stat(`${f.without} → ${f.with}\u00a0%`, t("on exam day, if you do it")),
        stat(f.holds || t("Exam day"), t("above 90 % until then"))),
      h("p", { class: "nx-note" }, `${exam} ${t("The memory model's estimate.")}`),
    ];
  }

  openSession(box, anchor) {
    const colour = box.color === null || box.color === undefined ? "cn" : `c${box.color}`;
    const d = this.data.days.findIndex((day) => day.date === box.at.slice(0, 10));
    const day = d >= 0 ? this.data.days[d].label : box.at.slice(0, 10);
    const kind = t(KIND_WORDS[box.session_kind] || "Study");
    const parts = [
      h("div", { class: `pop-head ${colour}` },
        h("span", { class: "colour-bar" }),
        h("div", { class: "grow" },
          h("p", { class: "kicker" }, `${kind} · ${day} · ${toClock(box.start)}–${toClock(box.end)}`),
          h("h3", {}, box.label),
          box.about ? h("p", { class: "pop-about" }, box.about) : null,
          box.title && !box.label.endsWith(box.title) ? h("p", { class: "muted" }, box.title) : null,
          box.pinned ? h("span", { class: "badge badge-accent" }, t("Placed by you")) : null)),
    ];
    // D245 (the owner: "too much text for a student who surely does not want to read all
    // that"): what the session is and what it gives show; how to do it, why now, and
    // moving it are a tap away, folded.
    if (box.points) parts.push(this.pointsPart(box));
    if (box.started) {
      const recall = SELF_TESTS.includes(box.session_kind);
      parts.push(h("hr"), h("p", { class: "label" }, recall ? t("How much could you recall, without your notes?") : t("How did it go?")),
        h("div", { class: "outcomes", ...(recall ? { "data-recall": "" } : {}) }, (recall ? RECALL : box.session_kind === "learn" ? LEARNED : OUTCOMES).map(([value, word]) => {
          // D306: the same neurons as the session's page, drawn by the server in a template.
          const art = document.getElementById("nrn-art")?.content.querySelector(`[data-value="${value}"] .nrn`);
          return h("button", {
            type: "button",
            class: value === "skipped" ? "nrn-skip" : "nrn-answer",
            "aria-pressed": box.reported === value ? "true" : "false",
            onclick: () => this.change(`sessions/${box.id}/report`, { outcome: value },
              recall && value !== "skipped"
                ? t("Recorded. Your exam forecast now uses what you recalled.")
                : t("Recorded: {word}. The plan has adjusted.", { word: t(word).toLowerCase() })),
          }, art && value !== "skipped" ? art.cloneNode(true) : null, h("span", {}, t(word)));
        })));
    }
    const how = [
      box.todo?.length && !box.reported ? h("ol", { class: "do-list" }, box.todo.map((step) => h("li", {}, step))) : null,
      ...this.whyNow(box),
      box.reason && !box.reported ? h("p", { class: "hint" }, box.reason) : null,
      this.missedAsk(box),
      box.points && box.points.state === "to do" ? h("p", { class: "hint" }, t("{done} points for doing it, {proof} more once a classmate vouches for what you share of it.", this.data.points_rule)) : null,
    ].filter(Boolean);
    if (how.length) parts.push(h("details", { class: "pop-more" }, h("summary", {}, t("How, and why now")), ...how));
    if (box.movable) {
      const date = h("input", { type: "date", value: box.at.slice(0, 10), "aria-label": t("Date") });
      const time = h("input", { type: "time", step: "900", value: toClock(box.start), "aria-label": t("Start") });
      const minutes = Math.round((new Date(box.until) - new Date(box.at)) / 60000);
      const length = h("select", { "aria-label": t("Length") }, [...new Set([...LENGTHS, minutes])].sort((a, b) => a - b)
        .map((m) => h("option", { value: String(m), selected: m === minutes }, lasts(m))));
      parts.push(h("details", { class: "pop-more" }, h("summary", {}, t("Move it, or change its length")),
        h("div", { class: "row two when" }, h("div", {}, date), h("div", {}, time), h("div", {}, length)),
        h("p", { class: "hint" }, narrow() ? t("Or hold it on the calendar, then drag it, or its lower edge.") : t("Or drag it on the calendar, or its lower edge. It stays where you put it.")),
        h("div", { class: "pop-actions" },
          box.pinned ? h("button", {
            type: "button",
            class: "btn btn-ghost left",
            onclick: () => this.change(`sessions/${box.id}/unpin`, {}, t("The plan chooses its time again.")),
          }, t("Let the plan choose")) : null,
          h("button", {
            type: "button",
            class: "btn btn-primary",
            onclick: () => {
              const body = { to: `${date.value}T${time.value}` };
              if (Number(length.value) !== minutes) body.minutes = Number(length.value);
              this.byHand(`sessions/${box.id}/move`, body, t("Saved."));
            },
          }, t("Save")))));
    }
    // AUDIT 193 (the owner: "I cannot drag and draw a new commitment where a study session is already
    // scheduled"): busy at the session's time (an exam, an interview), one tap blocks that time, on that
    // day only, and the plan moves the session around it.
    if (!box.started) {
      parts.push(h("p", {}, h("button", {
        type: "button",
        class: "btn btn-sm btn-tinted",
        onclick: () => {
          // The day by its date, found when tapped: the calendar loads other days as it scrolls.
          const date = box.at.slice(0, 10);
          let at = this.data.days.findIndex((x) => x.date === date);
          if (at < 0) at = Math.max(this.data.days.findIndex((x) => x.date === this.data.now.date), 0);
          this.activityForm({ kind: "other", start: toClock(box.start), end: toClock(box.end), weekly: false }, at, true, anchor);
        },
      }, t("Busy then? Block this time"))));
    }
    parts.push(h("p", { class: "hint" }, h("a", { href: `/s/${this.token}/${box.id}` }, t("Open this session's page"))));
    this.openPop(anchor, parts, box.label);
  }

  // What a session gives (D158): points for doing it, on the student's word, and more
  // once a classmate vouches for a post that says or shows what was done.
  pointsPart(box) {
    const p = box.points;
    const rule = this.data.points_rule;
    const lines = {
      "to do": "", // D245: the rule is told in the fold, "How, and why now"
      done: t("Done: {done} points. Share what you did: {proof} more once a classmate vouches for it.", rule),
      proven: t("Done, and a classmate vouched for what you shared."),
      skipped: t("Skipped: no points."),
    };
    const share = box.started && (p.state === "to do" || p.state === "done");
    return h("div", { class: "pop-points" },
      h("p", { class: "label" }, t("{earned} of {possible} points", p)),
      lines[p.state] ? h("p", { class: "hint" }, lines[p.state]) : null,
      share ? h("a", { class: "btn btn-sm btn-tinted", href: `/p/${this.token}/log?sid=${encodeURIComponent(box.id)}` }, t("Share what you did")) : null);
  }

  activityForm(row, d, isNew, anchor) {
    const day = this.data.days[d];
    let kind = row.kind || "other";
    const hint = (k) => (k === "class" ? t("Course, e.g. Algebra") : this.kindLabel(k));
    // The courses already drawn or planned, to pick again for a second class.
    const courses = h("datalist", { id: "cal-courses" }, this.data.legend.map((l) => h("option", { value: l.course })));
    const name = h("input", { type: "text", value: isNew ? "" : row.label, placeholder: hint(kind), "aria-label": t("Name"), list: "cal-courses", autocomplete: "off" });
    const title = h("h3", {}, isNew ? (kind === "class" ? t("Add a class") : t("Block this time")) : kind === "class" ? t("Class") : t("Busy time"));
    const chips = this.data.kinds.map((k) => h("button", {
      type: "button",
      class: "btn btn-sm",
      "aria-pressed": k.id === kind ? "true" : "false",
      onclick: (event) => {
        kind = k.id;
        name.placeholder = hint(k.id);
        if (isNew) title.textContent = kind === "class" ? t("Add a class") : t("Block this time");
        event.currentTarget.parentElement.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === event.currentTarget ? "true" : "false"));
      },
    }, k.label));
    // Which day: the one drawn on, or any of the three weeks from today (from the day drawn on, if
    // earlier). AUDIT 193 (the owner: "the block time panel does not let me choose days properly"):
    // the seven days from the first day loaded were last week's, the calendar loading one before the
    // week shown, and the day drawn on was not among them.
    const lang = document.documentElement.lang || "en";
    const first = day.date < this.data.now.date ? day.date : this.data.now.date;
    const week = Array.from({ length: 21 }, (_, i) => {
      const date = shiftDate(first, i);
      const shown = this.data.days.find((x) => x.date === date);
      if (shown) return { ...shown, short: shown.label.split(" ")[0] };
      const at = new Date(`${date}T12:00:00Z`);
      return {
        date,
        weekday: WEEKDAYS[at.getUTCDay()],
        label: at.toLocaleDateString(lang, { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }),
        short: at.toLocaleDateString(lang, { weekday: "short", timeZone: "UTC" }),
      };
    });
    const here = Math.max(week.findIndex((x) => x.date === day.date), 0);
    const dayPick = h("select", { id: "busy-day", "aria-label": t("Day") },
      week.map((x, i) => h("option", { value: String(i), selected: i === here }, x.label)));
    const chosen = () => week[Number(dayPick.value)] || week[here];
    const from = h("input", { type: "time", step: "900", value: row.start, "aria-label": t("From") });
    const to = h("input", { type: "time", step: "900", value: row.end === "24:00" ? "23:59" : row.end, "aria-label": t("To") });
    const weekly = h("input", { type: "checkbox", id: "weekly", checked: isNew ? row.weekly !== false : !row.date });
    const every = h("span", {}, t("Every {day}", { day: day.label.split(" ")[0] }));
    const kicker = h("p", { class: "kicker" }, day.label);
    dayPick.addEventListener("change", () => {
      every.textContent = t("Every {day}", { day: chosen().short });
      kicker.textContent = chosen().label;
    });
    const save = () => {
      const when = chosen();
      const rows = this.data.activities.map((r) => ({ ...r }));
      const edited = {
        label: name.value.trim() || this.kindLabel(kind),
        kind,
        start: from.value || row.start,
        end: to.value === "23:59" ? "24:00" : to.value || row.end,
        weekday: weekly.checked ? when.weekday : null,
        date: weekly.checked ? null : when.date,
      };
      if (isNew) rows.push(edited);
      else rows[row.index] = edited;
      const weekday = when.short;
      let said = isNew ? t("Blocked.") : t("Saved.");
      if (this.setup && isNew) said = edited.weekday ? t("Added. It comes back every {day}.", { day: weekday }) : t("Added, on this day only.");
      this.saveActivities(rows, said);
    };
    const form = h("form", { onsubmit: (event) => { event.preventDefault(); save(); } },
      h("div", { class: "pop-head" }, h("div", { class: "grow" },
        kicker,
        title)),
      h("label", { for: "busy-name" }, t("What")), Object.assign(name, { id: "busy-name" }), courses,
      h("div", { class: "kinds", role: "group", "aria-label": t("Kind") }, chips),
      h("label", { for: "busy-day" }, t("Day")), dayPick,
      h("div", { class: "row" }, h("div", {}, h("label", {}, t("From")), from), h("div", {}, h("label", {}, t("To")), to)),
      h("label", { class: "check", for: "weekly" }, weekly, every),
      h("div", { class: "pop-actions" },
        isNew ? null : h("button", {
          type: "button",
          class: "btn btn-ghost left",
          onclick: () => this.removeActivity(row.index),
        }, t("Delete")),
        h("button", { type: "button", class: "btn", onclick: () => this.closePop() }, t("Cancel")),
        h("button", { type: "submit", class: "btn btn-primary" }, isNew ? (this.setup ? t("Add") : t("Block it")) : t("Save"))));
    this.openPop(anchor, form, title.textContent);
    if ((this.setup || this.week) && isNew) name.focus();
  }

  // The student's day and trip, where they are drawn (D303): lunch or the trip alone when
  // tapped, all of it from "Your day". Only what the sheet shows is sent.
  openRoutine(anchor, only = "", box = null) {
    const now = box ? { ...this.data.routine, lunch: "free", lunch_start: toClock(box.start), lunch_end: toClock(box.end) } : this.data.routine;
    const time = (id, value, label) => {
      const input = h("input", { id, type: "time", step: "900", value: value === "24:00" ? "00:00" : value, "aria-label": label, required: true });
      input.setAttribute("data-clock", "");
      return input;
    };
    const pair = (a, one, b, two) => h("div", { class: "row two" }, h("div", {}, h("label", { for: one.id }, a), one), h("div", {}, h("label", { for: two.id }, b), two));
    const pick = (id, label, options, value) => [
      h("label", { for: id }, label),
      h("select", { id }, options.map(([v, words]) => h("option", { value: String(v), selected: String(v) === String(value) }, words))),
    ];
    const read = {};
    const parts = [];
    if (!only) {
      const [wake, bed] = [time("day-wake", now.wake, t("Get up")), time("day-bed", now.bed, t("Go to bed"))];
      Object.assign(read, { wake: () => wake.value, bed: () => bed.value });
      parts.push(pair(t("Get up"), wake, t("Go to bed"), bed));
    }
    if (only !== "commute") {
      const [from, to] = [time("day-lunch-from", now.lunch_start, t("Lunch from")), time("day-lunch-to", now.lunch_end, t("Lunch to"))];
      const free = h("input", { type: "checkbox", checked: now.lunch === "free" });
      Object.assign(read, { lunch_start: () => from.value, lunch_end: () => to.value, lunch: () => (free.checked ? "free" : "study") });
      parts.push(pair(t("Lunch from"), from, t("Lunch to"), to));
      if (box) {
        // D371: for that day, up to another, or every day; and no lunch at all, from the same sheet.
        const when = h("select", { id: "day-lunch-when" }, [["day", t("Only {day}", { day: box.day })], ["until", t("From {day} until…", { day: box.day })], ["every", t("Every day")]]
          .map(([value, words]) => h("option", { value }, words)));
        const last = new Date(`${box.date}T12:00`);
        last.setDate(last.getDate() + 6);
        const pad = (n) => String(n).padStart(2, "0");
        const until = h("input", { id: "day-lunch-until", type: "date", min: box.date, value: `${last.getFullYear()}-${pad(last.getMonth() + 1)}-${pad(last.getDate())}`, "aria-label": t("The last day") });
        until.hidden = true;
        when.addEventListener("change", () => (until.hidden = when.value !== "until"));
        read.on = () => (when.value === "every" ? "" : box.date);
        read.until = () => (when.value === "until" ? until.value : "");
        parts.push(h("label", { for: "day-lunch-when", class: "lunch-when" }, t("For which days")), when, until);
      } else {
        parts.push(h("label", { class: "check" }, free, ` ${t("Keep it free every day")}`));
        if (now.lunch_apart) {
          parts.push(h("p", { class: "hint" }, t("Another lunch, or none, on {n} days to come.", { n: now.lunch_apart }), " ",
            h("button", { type: "button", class: "btn btn-sm btn-plain", onclick: () => this.byHand("routine.json", { lunch_back: true }, t("Saved.")) }, t("Put them back"))));
        }
      }
    }
    if (only !== "lunch") {
      const trip = pick("day-trip", t("Your trip to university, one way"),
        now.commutes.map((m) => [m, m ? lasts(m) : t("No trip")]), now.commute);
      const way = h("input", { type: "checkbox", checked: now.on_the_way });
      Object.assign(read, { commute: () => Number(trip[1].value), on_the_way: () => way.checked });
      parts.push(...trip, h("label", { class: "check" }, way, ` ${t("I can study on the way (train, bus)")}`));
    }
    if (!only) {
      const best = pick("day-best", t("When do you study best?"), now.study_times.map((x) => [x.id, x.label]), now.study_time);
      read.study_time = () => best[1].value;
      parts.push(...best);
    }
    const title = only === "lunch" ? t("Lunch") : only === "commute" ? t("Your trip") : t("Your day");
    const send = (more = {}) => this.byHand("routine.json", { ...Object.fromEntries(Object.entries(read).map(([key, value]) => [key, value()])), ...more }, t("Saved."));
    const save = (event) => {
      event.preventDefault();
      send();
    };
    this.openPop(anchor, h("form", { onsubmit: save },
      h("div", { class: "pop-head" }, h("div", { class: "grow" }, h("h3", {}, title))),
      ...parts,
      h("div", { class: "pop-actions" },
        only ? h("button", { type: "button", class: "btn btn-ghost left", onclick: () => this.openRoutine(anchor) }, t("Your whole day")) : null,
        box ? h("button", { type: "button", class: "btn btn-ghost", onclick: () => send({ lunch: "study" }) }, t("No lunch")) : null,
        box ? null : h("button", { type: "button", class: "btn", onclick: () => this.closePop() }, t("Cancel")),
        h("button", { type: "submit", class: "btn btn-primary" }, t("Save")))), title);
  }

  // What a new busy time is at first: a class while drawing a week, else training; while the week is set,
  // what the chips do not name.
  get newKind() {
    return this.setup ? "class" : this.week ? "other" : "training";
  }

  openCreate(d, from, to, anchor) {
    this.activityForm({ kind: this.newKind, start: toClock(from), end: toClock(to), weekly: !this.week }, d, true, anchor || this.columns[d]);
  }

  openActivity(index, d, anchor) {
    this.activityForm({ ...this.data.activities[index], index }, d, false, anchor);
  }

  addBusy(anchor) {
    if (!this.data) return;
    const d = Math.max(this.data.days.findIndex((day) => day.date === this.data.now.date), 0);
    const [start, end] = this.setup ? ["09:00", "11:00"] : ["18:00", "19:00"];
    this.activityForm({ kind: this.newKind, start, end }, d, true, anchor);
  }
}
