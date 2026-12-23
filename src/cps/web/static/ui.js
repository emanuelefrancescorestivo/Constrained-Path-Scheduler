// What every page of a plan shares, on top of forms that work without it:
//
// - Forms marked data-async are sent in the background. The server answers as it
//   would a plain form (a redirect to the page), and the parts of that page this
//   one also has (#panel, #tasks, or the form's own data-region) are put in place;
//   its notice becomes a toast, unless the form is data-quiet (a kudos tap).
// - Ticking a task off says so at once, and offers to undo.
// - The new-task sheet gets one-tap due dates, and the N key opens it.
// - A "cps:changed" event tells the plan screen to redraw its calendar.
// - Forms marked data-autosave keep each change as it is made (D165): a switch flipped
//   is sent at once, in the background, one after another so the last one wins, and a
//   line says it is saved. Their button still sends them, and does without this script.
//
// Layout and input only: what a change means is decided by the server.

import { t } from "./i18n.js";
import { carryOver, transition } from "./motion.js";

const REGIONS = ["#panel", "#tasks"];
let toastTimer = null;

export function toast(text, { bad = false, action = null } = {}) {
  document.querySelectorAll(".toast").forEach((t) => t.remove());
  const node = document.createElement("div");
  node.className = `toast${bad ? " bad" : ""}`;
  node.setAttribute("role", bad ? "alert" : "status");
  const words = document.createElement("span");
  words.textContent = text ? text[0].toUpperCase() + text.slice(1) : "";
  node.append(words);
  if (action) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = action.label;
    button.addEventListener("click", () => {
      node.remove();
      action.run();
    });
    node.append(button);
  }
  document.body.append(node);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => leave(node), bad ? 6000 : action ? 6000 : 3500);
}

// The toast sinks away rather than vanishing (D30); without motion it just goes.
function leave(node) {
  node.classList.add("leaving");
  setTimeout(() => node.remove(), 200);
}

async function send(form, submitter, data = new FormData(form, submitter)) {
  const response = await fetch(form.action, { method: "POST", body: new URLSearchParams(data) });
  const page = new DOMParser().parseFromString(await response.text(), "text/html");
  const swaps = [];
  // A form's data-region names one part, or several with commas (AUDIT 132: a count in a
  // page's title, outside its list, is put in place with the list).
  const regions = form.dataset.region ? form.dataset.region.split(",").map((s) => s.trim()) : REGIONS;
  for (const selector of regions) {
    const here = document.querySelector(selector);
    const there = page.querySelector(selector);
    if (here && there) {
      there.querySelectorAll(".notice-ok").forEach((n) => n.remove()); // said by the toast
      // A menu whose choices are saved as they are made stays open for the next one (D304).
      here.querySelectorAll("details[data-keep][open]").forEach((d) => {
        const again = there.querySelector(`details[data-keep="${CSS.escape(d.dataset.keep)}"]`);
        if (again && d.contains(form)) again.open = true;
      });
      swaps.push([here, document.adoptNode(there)]);
    }
  }
  if (swaps.length) {
    // One movement: what stays slides to its place, rings and numbers move from their
    // old values, and the part that was tapped is marked so its icon can pop (D30).
    // A quiet form (a to-do line, a kudos) is put in place at once, without the movement:
    // typing line after line must not wait for an animation (the owner: "the notes page is
    // very slow", AUDIT 168).
    const quiet = "quiet" in form.dataset;
    const before = quiet ? [] : swaps.map(([here]) => here.cloneNode(true));
    const swap = () => swaps.forEach(([here, there]) => here.replaceWith(there));
    if (quiet) swap();
    else await transition(swap);
    swaps.forEach(([, there], i) => {
      if (!quiet) carryOver(before[i], there);
      if (form.dataset.region) there.classList.add("just");
    });
  }
  const alert = page.querySelector(".alert, .error");
  const notice = page.querySelector(".notice-ok");
  return { ok: response.ok, message: response.ok ? notice && notice.textContent.trim() : alert && alert.textContent.trim() };
}

// A card's menu opened low on a phone's screen comes up over the tab bar (D304).
document.addEventListener("toggle", (event) => {
  if (!(event.target instanceof HTMLElement) || !event.target.matches("details.menu[open]")) return;
  event.target.querySelector(".menu-items")?.scrollIntoView({ block: "nearest" });
}, true);

// A form of menus sent as one is changed (D304), its part of the page put in place.
document.addEventListener("change", async (event) => {
  const form = event.target.closest("form[data-on-change]");
  if (!form) return;
  const [keep, name] = [form.closest("[data-keep]")?.dataset.keep, event.target.name];
  form.addEventListener("cps:done", () => {
    const menu = keep && document.querySelector(`details[data-keep="${CSS.escape(keep)}"]`);
    menu?.querySelector(`[name="${name}"]`)?.focus({ preventScroll: true });
  }, { once: true });
  form.requestSubmit();
});

const saving = new WeakMap();
document.addEventListener("change", (event) => {
  const form = event.target.closest("form[data-autosave]");
  if (!form) return;
  const said = form.querySelector("[data-saved]");
  const save = async () => {
    try {
      // The server answers a saved form with a redirect, which is not followed here.
      const answer = await fetch(form.action, {
        method: "POST",
        body: new URLSearchParams(new FormData(form)),
        redirect: "manual",
      });
      if (answer.type !== "opaqueredirect" && !answer.ok) throw new Error(String(answer.status));
      if (said) {
        said.textContent = t("Saved.");
        said.hidden = false;
      }
    } catch {
      toast(t("That did not work. Try again."), { bad: true });
    }
  };
  saving.set(form, (saving.get(form) || Promise.resolve()).then(save));
});

document.addEventListener("submit", async (event) => {
  const form = event.target.closest("form[data-async]");
  if (!form) return;
  event.preventDefault();
  if (event.submitter && event.submitter.hasAttribute("data-understand")) {
    await understand(form, event.submitter);
    return;
  }
  const task = form.closest(".task");
  const finishing = form.action.endsWith("/tasks/done") && form.elements.done && form.elements.done.value === "1";
  if (task && finishing) task.classList.add("ticking"); // the tick shows at once
  // The form's values before its buttons are disabled: a disabled button's name and
  // value are not sent, and a reaction is the button tapped (D108, AUDIT 91).
  const data = new FormData(form, event.submitter);
  form.querySelectorAll("button").forEach((b) => (b.disabled = true));
  // The button pressed shows a spinner if the answer takes more than a moment (D57).
  const pressed = event.submitter && event.submitter.classList.contains("btn") ? event.submitter : null;
  const busy = pressed && setTimeout(() => pressed.classList.add("busy"), 150);
  try {
    const answer = await send(form, event.submitter, data);
    if (!answer.ok) {
      form.dispatchEvent(new CustomEvent("cps:failed", { bubbles: true }));
      toast(answer.message || t("That did not work. Try again."), { bad: true });
      if (task) task.classList.remove("ticking");
      return;
    }
    const sheet = form.closest("[popover]");
    if (sheet) {
      sheet.hidePopover();
      form.reset();
    }
    const name = form.elements.name ? form.elements.name.value : "";
    if (finishing) {
      toast(t("Done: {name}. Its remaining sessions are free again.", { name }), {
        action: { label: t("Undo"), run: () => reopen(form, name) },
      });
    } else if (!("quiet" in form.dataset)) {
      toast(answer.message || t("Saved."));
    }
    document.dispatchEvent(new CustomEvent("cps:changed"));
    form.dispatchEvent(new CustomEvent("cps:done"));
  } catch {
    toast(t("No connection to the server. Try again."), { bad: true });
    if (task) task.classList.remove("ticking");
  } finally {
    clearTimeout(busy);
    if (pressed) pressed.classList.remove("busy");
    form.querySelectorAll("button").forEach((b) => (b.disabled = false));
  }
});

// A task typed in one line: the server reads it (rules, or the model when AI is
// on, D12) and the sheet's fields are filled in, to check before adding.
async function understand(form, button) {
  const words = form.elements.words.value.trim();
  if (!words) {
    form.elements.words.focus();
    return;
  }
  button.disabled = true;
  try {
    const answer = await fetch(button.formAction, {
      method: "POST",
      headers: { Accept: "application/json" },
      body: new URLSearchParams({ words }),
    });
    const read = await answer.json();
    if (!answer.ok) {
      toast(read.message || t("That did not work. Try again."), { bad: true });
      return;
    }
    form.elements.name.value = read.name;
    if (read.due) {
      form.elements.due.value = read.due;
      form.querySelectorAll("[data-due]").forEach((b) => b.setAttribute("aria-pressed", "false"));
    }
    if (read.hours) {
      const pill = [...form.querySelectorAll('input[name="hours"]')].find((r) => Number(r.value) === read.hours);
      form.querySelectorAll('input[name="hours"]').forEach((r) => (r.checked = r === pill));
      form.elements.hours_other.value = pill ? "" : String(read.hours);
    }
    if (read.course) pickCourse(form, read.course);
    if (read.every && form.elements.every) {
      form.elements.every.value = read.every; // "every Monday" (D304), shown for a look before adding
      form.querySelector(".sheet-extra")?.setAttribute("open", "");
    }
    const note = form.querySelector(".typed-note");
    note.textContent = read.note;
    note.hidden = false;
    (read.due ? form.elements.name : form.elements.due).focus();
  } catch {
    toast(t("No connection to the server. Try again."), { bad: true });
  } finally {
    button.disabled = false;
  }
}

// -- the sheet's day and time (D159) ----------------------------------------------
// The system's picker for a date and a time is grey and unlike the app (the owner's
// screenshot, 2026-11-19); this one draws the month in the app's look, with the usual
// times as chips. The field stays the form's own: it can still be typed in, and a phone's
// own wheel still opens on a tap. Layout and input only: the server reads the field.
const pad2 = (n) => String(n).padStart(2, "0");
const isoDay = (d) => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
const TIMES = ["09:00", "12:00", "14:00", "18:00", "23:59"];

function duePicker(sheet, due) {
  const open = sheet.querySelector(".due-open");
  const panel = sheet.querySelector(".due-pick");
  if (!open || !panel) return;
  open.hidden = false;
  due.classList.add("has-pick");
  const lang = document.documentElement.lang || undefined;
  let shown = new Date();
  shown.setDate(1);
  const parts = () => {
    const [day, time] = (due.value || "").split("T");
    return { day: day || "", time: (time || "").slice(0, 5) };
  };
  const set = (day, time) => {
    due.value = `${day}T${time}`;
    due.dispatchEvent(new Event("input", { bubbles: true }));
    draw();
  };
  const button = (label, attrs, onclick) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = label;
    for (const [k, v] of Object.entries(attrs)) b.setAttribute(k, v);
    b.addEventListener("click", onclick);
    return b;
  };
  function draw() {
    const { day: chosen, time } = parts();
    const today = isoDay(new Date());
    const head = document.createElement("div");
    head.className = "due-month";
    const title = document.createElement("b");
    title.textContent = new Intl.DateTimeFormat(lang, { month: "long", year: "numeric" }).format(shown);
    const move = (n) => () => {
      shown = new Date(shown.getFullYear(), shown.getMonth() + n, 1);
      draw();
    };
    head.append(
      button("‹", { class: "btn btn-sm btn-icon", "aria-label": t("Previous month") }, move(-1)),
      title,
      button("›", { class: "btn btn-sm btn-icon", "aria-label": t("Next month") }, move(1)),
    );
    const grid = document.createElement("div");
    grid.className = "due-days";
    grid.setAttribute("role", "group");
    grid.setAttribute("aria-label", title.textContent);
    const monday = new Date(2024, 0, 1); // a Monday, for the weekdays' letters
    for (let k = 0; k < 7; k++) {
      const name = document.createElement("span");
      name.className = "due-wd";
      name.setAttribute("aria-hidden", "true");
      const d = new Date(monday);
      d.setDate(monday.getDate() + k);
      name.textContent = new Intl.DateTimeFormat(lang, { weekday: "narrow" }).format(d);
      grid.append(name);
    }
    const lead = (shown.getDay() + 6) % 7; // Monday first
    for (let k = 0; k < lead; k++) grid.append(document.createElement("span"));
    const last = new Date(shown.getFullYear(), shown.getMonth() + 1, 0).getDate();
    for (let n = 1; n <= last; n++) {
      const date = new Date(shown.getFullYear(), shown.getMonth(), n);
      const iso = isoDay(date);
      const b = button(String(n), {
        class: `due-day${iso === today ? " is-today" : ""}`,
        "aria-pressed": iso === chosen ? "true" : "false",
        "aria-label": new Intl.DateTimeFormat(lang, { weekday: "long", day: "numeric", month: "long" }).format(date),
      }, () => set(iso, time || "23:59"));
      if (iso < today) b.disabled = true; // a deadline is ahead
      grid.append(b);
    }
    const times = document.createElement("div");
    times.className = "due-times pills";
    times.setAttribute("role", "group");
    times.setAttribute("aria-label", t("Time"));
    for (const at of TIMES) {
      times.append(button(at, { class: "pill-btn", "aria-pressed": at === time ? "true" : "false" }, () => {
        set(chosen || today, at);
        close();
      }));
    }
    panel.replaceChildren(head, grid, times);
  }
  const close = () => {
    panel.hidden = true;
    open.setAttribute("aria-expanded", "false");
  };
  open.addEventListener("click", () => {
    if (!panel.hidden) return close();
    const { day } = parts();
    if (day) shown = new Date(`${day.slice(0, 7)}-01T12:00`);
    draw();
    panel.hidden = false;
    open.setAttribute("aria-expanded", "true");
  });
  sheet.addEventListener("toggle", (event) => {
    if (event.newState === "closed") close();
  });
}

// The course list's "Other…" (D159): its field shows when it is chosen, and is focused.
function courseOther(sheet) {
  const select = sheet.querySelector(".course-choice select");
  const other = sheet.querySelector(".course-choice .course-other");
  if (!select || !other) return;
  const show = () => {
    const on = select.value === select.options[select.options.length - 1].value;
    other.hidden = !on;
    if (!on) other.value = "";
    return on;
  };
  show();
  select.addEventListener("change", () => {
    if (show()) other.focus();
  });
  select.form.addEventListener("reset", () => setTimeout(show));
}

// A course read from the typed line: picked from the list when it is one of the plan's,
// else typed under "Other…".
function pickCourse(form, course) {
  const select = form.querySelector(".course-choice select");
  if (!select) {
    form.elements.course.value = course;
    return;
  }
  const found = [...select.options].find((o) => o.value.toLowerCase() === course.toLowerCase());
  const other = form.querySelector(".course-other");
  if (found && found !== select.options[select.options.length - 1]) {
    select.value = found.value;
    other.value = "";
    other.hidden = true;
  } else {
    select.value = select.options[select.options.length - 1].value;
    other.hidden = false;
    other.value = course;
  }
}

async function reopen(form, name) {
  const undo = document.createElement("form");
  undo.method = "post";
  undo.action = form.action;
  for (const [key, value] of [["name", name], ["done", "0"], ["back", form.elements.back ? form.elements.back.value : ""]]) {
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = key;
    input.value = value;
    undo.append(input);
  }
  // The undo puts back the same parts as the tick, as quietly.
  if (form.dataset.region) undo.dataset.region = form.dataset.region;
  if ("quiet" in form.dataset) undo.dataset.quiet = "";
  const answer = await send(undo, null);
  toast(answer.ok ? t("Reopened: {name}.", { name }) : answer.message || t("Could not reopen it."), { bad: !answer.ok });
  document.dispatchEvent(new CustomEvent("cps:changed"));
}

// -- Spark, floating (D71) --------------------------------------------------------
// The bubble is a link to the coach; where the browser knows popovers, it opens
// Spark's sheet instead.
const spark = document.querySelector("[data-spark]");
const sparkSheet = document.getElementById("spark-help");
if (spark && sparkSheet && "popover" in HTMLElement.prototype) {
  spark.addEventListener("click", (event) => {
    event.preventDefault();
    sparkSheet.showPopover();
  });
}

// -- the new-task sheet --------------------------------------------------------

const sheet = document.getElementById("quick-add");
// A browser without the popover attribute (before 2024) cannot open the sheet:
// the + buttons go to the deadlines in Settings instead.
if (sheet && !("popover" in HTMLElement.prototype)) {
  const plan = window.location.pathname.match(/^\/p\/[^/]+/);
  document.querySelectorAll("[popovertarget=quick-add]").forEach((button) =>
    button.addEventListener("click", () => {
      if (plan) window.location.assign(`${plan[0]}/settings/exams#deadlines`);
    }),
  );
} else if (sheet) {
  const due = sheet.querySelector('input[name="due"]');
  const shortcuts = sheet.querySelector(".quick-dates");
  shortcuts.hidden = false;
  shortcuts.addEventListener("click", (event) => {
    const button = event.target.closest("[data-due]");
    if (!button) return;
    const day = new Date();
    day.setDate(day.getDate() + Number(button.dataset.due));
    const pad = (n) => String(n).padStart(2, "0");
    // A deadline "on" a day is the end of it.
    due.value = `${day.getFullYear()}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}T23:59`;
    shortcuts.querySelectorAll("[data-due]").forEach((b) => b.setAttribute("aria-pressed", b === button ? "true" : "false"));
  });
  due.addEventListener("input", () => shortcuts.querySelectorAll("[data-due]").forEach((b) => b.setAttribute("aria-pressed", "false")));
  duePicker(sheet, due);
  courseOther(sheet);
  const other = sheet.querySelector('input[name="hours_other"]');
  other.addEventListener("input", () => {
    if (other.value) sheet.querySelectorAll('input[name="hours"]').forEach((r) => (r.checked = false));
  });
  sheet.querySelectorAll('input[name="hours"]').forEach((r) => r.addEventListener("change", () => (other.value = "")));
  // Return in the one-line field reads the line, rather than adding a task without a name.
  const words = sheet.querySelector('input[name="words"]');
  words.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      sheet.querySelector("[data-understand]").click();
    }
  });
  sheet.addEventListener("toggle", (event) => {
    // D195: the sheet opens on a to-do line; the deadline's name when that is unfolded.
    const first = sheet.querySelector(".sheet-more[open] input[name=\"name\"]") || sheet.querySelector("#qa-line");
    if (event.newState === "open" && first) setTimeout(() => first.focus(), 30);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "n" || event.metaKey || event.ctrlKey || event.altKey) return;
    const target = event.target;
    if (target.closest("input, textarea, select, [contenteditable], [popover]:popover-open")) return;
    event.preventDefault();
    sheet.showPopover();
  });
}

// Menus close when something else is clicked, as a menu does.
document.addEventListener("click", (event) => {
  document.querySelectorAll("details.menu[open]").forEach((menu) => {
    if (!menu.contains(event.target)) menu.open = false;
  });
});

// -- step 5 (D39, D40): suggestions as one types, copying and sharing a link ---------

// A field marked data-suggest asks the server for suggestions as the student types
// (universities, D39) and offers them through its <datalist>. Without this script
// the field is a plain text field.
for (const field of document.querySelectorAll("input[data-suggest]")) {
  const list = field.list;
  if (!list) continue;
  let timer = null;
  let asked = "";
  field.addEventListener("input", () => {
    clearTimeout(timer);
    const query = field.value.trim();
    if (query.length < 2 || query === asked) return;
    timer = setTimeout(async () => {
      asked = query;
      try {
        const answer = await fetch(`${field.dataset.suggest}?q=${encodeURIComponent(query)}`, { headers: { Accept: "application/json" } });
        if (!answer.ok) return;
        list.replaceChildren(
          ...(await answer.json()).map((u) => {
            const option = document.createElement("option");
            option.value = u.name;
            option.label = [u.flag, u.domain].filter(Boolean).join(" ");
            return option;
          }),
        );
      } catch {
        /* offline: the field still takes what is typed */
      }
    }, 160);
  });
}

// D154: setting up's sentence. A value closes once chosen, so the sentence reads again.
document.addEventListener("change", (event) => {
  const pick = event.target.closest("details.pick");
  if (pick && event.target.type === "radio") pick.open = false;
});

// D154: the Moodle export page from its site's address as it is typed: every Moodle
// keeps it at <site>/calendar/export.php. Without this script the steps say where it
// is in Moodle's own words. D216 (AUDIT 146): the link added its page to whatever was
// pasted (`…/my/` gave `…/my/user/managetoken.php`, a page no Moodle has). At once it now
// opens on the host alone; where the page names the server's check (`data-moodle-where`),
// the server reads the site from any of its pages' addresses, asks the Moodle where it is
// and how it signs in, and the link and the line under the field follow its answer. With
// `data-moodle-guess` and an empty field, the usual addresses of the student's university
// are asked first. Without this script, "Find my Moodle" does the same on the server.
for (const field of document.querySelectorAll("input[data-moodle-site]")) {
  const box = field.closest("[data-moodle]");
  const open = box.querySelector("[data-moodle-open]");
  const says = box.querySelector("[data-moodle-says]");
  const find = box.querySelector("[data-moodle-find]");
  const where = field.dataset.moodleWhere;
  const page = open.dataset.moodlePage || "/calendar/export.php"; // or D211's keys
  box.hidden = false;
  if (find && where) find.hidden = true;
  let timer = 0;
  let asked = "";
  const say = (words, found) => {
    if (!says) return;
    says.textContent = words || "";
    says.classList.toggle("is-ok", found === true);
    says.classList.toggle("is-todo", found === false);
  };
  const answer = async (query, typed) => {
    try {
      const reply = await fetch(`${where}?${query}`, { headers: { Accept: "application/json" } });
      if (!reply.ok || field.value.trim() !== typed) return null;
      return await reply.json();
    } catch {
      return null; // offline: the host's own page stays
    }
  };
  const take = (found) => {
    if (!found) return;
    if (found.found) {
      field.value = found.site;
      asked = found.site;
      open.href = `${found.site}${page}`;
      open.hidden = false;
    }
    say(found.says, found.found);
  };
  const look = async () => {
    const typed = field.value.trim();
    const host = typed.replace(/^https?:\/\//i, "").split(/[/?#]/)[0];
    const fine = /^[a-z0-9.-]+\.[a-z]{2,}(:\d{2,5})?$/i.test(host);
    open.hidden = !fine;
    if (!fine) {
      say("", null);
      // D309: a university of the list, chosen by its name: its Moodle is looked for.
      const named = [...(field.list?.options || [])].some((o) => o.value === typed);
      if (where && named && typed !== asked) {
        asked = typed;
        take(await answer(`site=${encodeURIComponent(typed)}`, typed));
      }
      return;
    }
    const scheme = /^http:\/\//i.test(typed) ? "http" : "https";
    open.href = `${scheme}://${host.toLowerCase()}${page}`;
    if (!where || typed === asked) return;
    asked = typed;
    const found = await answer(`site=${encodeURIComponent(typed)}`, typed);
    if (!found) return;
    if (found.site) open.href = `${found.site}${page}`;
    say(found.says, found.found);
  };
  field.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(look, 450);
  });
  field.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || !where) return;
    event.preventDefault(); // the check, not "Find my Moodle", which the script hid
    clearTimeout(timer);
    look();
  });
  if (field.value.trim()) look();
  else if (where && "moodleGuess" in field.dataset) {
    answer("guess=1", "").then((found) => {
      if (found && found.found && !field.value.trim()) take(found);
    });
  }
}

// D211: a course's files read in the background. The page shows the plan made from their
// names and how far the reading is; this asks the server every few seconds, moves each
// course's meter and words, and loads the page again once a course is read (or stopped),
// so its fuller plan shows. Without it, the page's own link shows how far it is.
const readingBox = document.querySelector("[data-reading]");
if (readingBox) {
  const ask = async () => {
    if (document.hidden) return true;
    let now;
    try {
      const answer = await fetch(readingBox.dataset.reading, { cache: "no-store" });
      if (!answer.ok) return false;
      now = await answer.json();
    } catch {
      return true; // offline for a moment: ask again
    }
    // D213: every course's files together, on Courses' card.
    const sum = document.querySelector("[data-reading-sum]");
    if (sum && now.said) sum.textContent = now.said;
    const sumFill = document.querySelector("[data-reading-sum-fill]");
    if (sumFill) sumFill.className = `fill w${Math.floor((now.percent || 0) / 10) * 10}`;
    if (sum && !now.reading) {
      location.reload();
      return false;
    }
    for (const row of document.querySelectorAll("[data-reading-course]")) {
      const course = now.courses.find((c) => String(c.index) === row.dataset.readingCourse);
      if (!course || course.error || course.stopped) {
        location.reload();
        return false;
      }
      const said = row.querySelector("[data-said]");
      if (said) said.textContent = course.said;
      const fill = row.querySelector("[data-fill]");
      if (fill) fill.className = `fill w${Math.floor(course.percent / 10) * 10}`;
    }
    return now.reading;
  };
  const timer = setInterval(async () => {
    if (!(await ask())) clearInterval(timer);
  }, 3000);
}

// D154: a learning platform's link, pasted, shows the deadlines it brings before
// anything is saved; the server reads it and answers with the list.
for (const field of document.querySelectorAll("input[data-preview]")) {
  const out = document.getElementById(field.getAttribute("aria-describedby"));
  let timer = null;
  let asked = "";
  const ask = async () => {
    const url = field.value.trim();
    if (url === asked || !/^https?:\/\/\S+$/i.test(url)) return;
    asked = url;
    out.textContent = t("Reading the link…");
    try {
      const answer = await fetch(field.dataset.preview, { method: "POST", body: new URLSearchParams({ url }) });
      out.innerHTML = answer.ok ? await answer.text() : "";
    } catch {
      out.textContent = t("No connection to the server. Try again.");
    }
  };
  field.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(ask, 500);
  });
}

// Copy and Share buttons appear only where they work.
for (const button of document.querySelectorAll("[data-copy]")) button.hidden = !(navigator.clipboard && window.isSecureContext);
for (const button of document.querySelectorAll("[data-share]")) button.hidden = typeof navigator.share !== "function";

document.addEventListener("click", async (event) => {
  // An answer to "How did it go?" is felt too, where the phone can (D306).
  if (event.target.closest(".nrn-answer") && navigator.vibrate) navigator.vibrate(12);
  const copy = event.target.closest("[data-copy]");
  if (copy) {
    const source = document.querySelector(copy.dataset.copy);
    try {
      await navigator.clipboard.writeText(source.value || source.textContent);
      toast(t("Copied."));
    } catch {
      source.select && source.select();
    }
  }
  const share = event.target.closest("[data-share]");
  if (share) {
    try {
      await navigator.share({ text: share.dataset.shareText });
    } catch {
      /* the student closed the share sheet */
    }
  }
});

// The sky follows the sun (D73, D76): the server paints the sky of this moment in
// the plan's day; a page left open (a long focus session above all) asks the server
// every five minutes where the day is now, and moves the sky, the app's icon in the
// top bar and the tab (D74) and the day of the week on. Decoration: nothing waits on
// it, and without a network the page keeps the sky it has.
const plan = document.body.dataset.plan;
if (plan && document.body.dataset.sun) {
  setInterval(async () => {
    let now;
    try {
      const answer = await fetch(`/look/${plan}`, { cache: "no-store" });
      if (!answer.ok) return;
      now = await answer.json();
    } catch {
      return;
    }
    const body = document.body.dataset;
    if (String(now.sun) === body.sun && String(now.weekday) === body.day && now.sky === body.sky) return;
    body.sky = now.sky;
    body.day = String(now.weekday);
    body.sun = String(now.sun);
    // The new sky's sheet goes in beside the old one, which leaves once it has loaded:
    // changing the old one's address would show style.css's own sky for a moment.
    const sheet = document.querySelector("link[data-sky-sheet]");
    if (sheet instanceof HTMLLinkElement) {
      const next = /** @type {HTMLLinkElement} */ (sheet.cloneNode());
      next.href = `/sky/${now.sun}.css`;
      next.addEventListener("load", () => sheet.remove(), { once: true });
      next.addEventListener("error", () => next.remove(), { once: true });
      sheet.after(next);
    }
    const icon = `/icon/week-${now.weekday}-${now.sun}-${body.iconMode}.svg`;
    for (const element of document.querySelectorAll("[data-live-icon]")) {
      if (element instanceof HTMLLinkElement) element.href = icon;
      else element.src = icon;
    }
  }, 5 * 60 * 1000);
}

// -- Settings' old anchors (D103) -------------------------------------------------
// Settings was one page; a link or bookmark to one of its parts by its anchor (#ai,
// #reminders…) now lands on the list, and goes on to the part's own page. Without
// this, the list.

const anchored = window.location.hash.slice(1);
if (anchored) {
  const row = [...document.querySelectorAll(".settings-list a[data-anchors]")].find((a) =>
    a.dataset.anchors.split(" ").includes(anchored),
  );
  if (row) window.location.replace(`${row.getAttribute("href")}#${anchored}`);
}

// -- the app's own clock for a time of day (D172) -------------------------------------
// The system's list of times is grey and unlike the app (the owner's screenshot of
// setting up's busy times, 2026-11-20: "could be done better"). On a computer each time
// field marked data-clock becomes a text field with the day's hours and the quarters as
// chips under it, as the new-task sheet's times are (D159); typing still works, and the
// server reads "HH:MM" either way. A phone keeps its own wheel. Layout and input only.
const CLOCK_TIME = /^([01]?\d|2[0-3]):?([0-5]\d)$/;

export function clockField(input) {
  if (input.dataset.clockReady || !window.matchMedia("(pointer: fine)").matches) return;
  input.dataset.clockReady = "1";
  input.type = "text";
  input.inputMode = "numeric";
  input.autocomplete = "off";
  input.maxLength = 5;
  input.placeholder = input.placeholder || "18:00";
  input.parentElement.classList.add("clock-field");
  const panel = document.createElement("div");
  panel.className = "clock-pick";
  panel.hidden = true;
  input.setAttribute("aria-controls", (panel.id = `${input.id || input.name}-clock`));
  input.setAttribute("aria-expanded", "false");
  input.after(panel);
  // A tap on a chip keeps the field focused, so the panel stays until a quarter is chosen.
  panel.addEventListener("pointerdown", (event) => event.preventDefault());
  const now = () => {
    const found = CLOCK_TIME.exec(input.value.trim());
    return found ? { h: found[1].padStart(2, "0"), m: found[2] } : { h: "", m: "" };
  };
  const set = (h, m) => {
    input.value = `${h}:${m}`;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    draw();
  };
  const chip = (label, pressed, onclick) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "pill-btn";
    b.textContent = label;
    b.setAttribute("aria-pressed", pressed ? "true" : "false");
    b.addEventListener("click", onclick);
    return b;
  };
  function draw() {
    const { h, m } = now();
    const hours = document.createElement("div");
    hours.className = "clock-hours";
    hours.setAttribute("role", "group");
    hours.setAttribute("aria-label", t("Hour"));
    for (let n = 0; n < 24; n++) {
      const hh = String(n).padStart(2, "0");
      hours.append(chip(hh, hh === h, () => set(hh, m || "00")));
    }
    const quarters = document.createElement("div");
    quarters.className = "clock-minutes";
    quarters.setAttribute("role", "group");
    quarters.setAttribute("aria-label", t("Minutes"));
    for (const mm of ["00", "15", "30", "45"]) {
      quarters.append(chip(`:${mm}`, mm === m, () => {
        set(h || "09", mm);
        close();
        input.focus();
      }));
    }
    panel.replaceChildren(hours, quarters);
  }
  const open = () => {
    if (!panel.hidden) return;
    draw();
    panel.hidden = false;
    input.setAttribute("aria-expanded", "true");
    // Under a field low on the screen, brought up, once the browser has done its own
    // scrolling for the focused field (done at once, its smooth scroll was cut short).
    requestAnimationFrame(() => panel.scrollIntoView({ block: "nearest" }));
  };
  const close = () => {
    panel.hidden = true;
    input.setAttribute("aria-expanded", "false");
  };
  input.addEventListener("focus", open);
  input.addEventListener("click", open);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Escape") close();
  });
  input.addEventListener("blur", () => {
    // Typed as 1830 or 9:5: written the way the server reads it.
    const found = CLOCK_TIME.exec(input.value.trim());
    if (found) input.value = `${found[1].padStart(2, "0")}:${found[2]}`;
  });
  input.parentElement.addEventListener("focusout", (event) => {
    if (!input.parentElement.contains(event.relatedTarget)) close();
  });
}

document.querySelectorAll("input[data-clock]").forEach(clockField);
document.addEventListener("focusin", (event) => {
  if (event.target instanceof HTMLInputElement && event.target.matches("input[data-clock]")) clockField(event.target);
});

// D178: ideas to tap that fill a field (the focus page's aim): shown with this script only,
// the field itself works without it.
document.querySelectorAll("[data-fills]").forEach((group) => {
  const field = document.getElementById(group.dataset.fills);
  if (!field) return;
  group.hidden = false;
  group.addEventListener("click", (event) => {
    const chip = event.target.closest("[data-fill]");
    if (!chip) return;
    field.value = chip.dataset.fill;
    field.focus();
  });
});

// D214: the semester's grid opens on this week, scrolled into view sideways on a narrow screen.
const semesterNow = document.querySelector(".sem-grid thead th.is-now");
const semesterScroll = semesterNow && semesterNow.closest(".sem-scroll");
if (semesterNow && semesterScroll && semesterScroll.scrollWidth > semesterScroll.clientWidth) {
  semesterScroll.scrollLeft = Math.max(0, semesterNow.offsetLeft - semesterScroll.clientWidth / 2 + semesterNow.offsetWidth / 2);
}

// D309: the button of the first run's exams says how many go into the plan: those ticked, and
// those with a name and a day. Without this script it says "Go on".
document.querySelectorAll("[data-count-in]").forEach((button) => {
  const form = button.closest("form");
  const plain = button.textContent;
  const taken = (field) => {
    if (field.type === "checkbox") return field.checked;
    const name = form.elements[field.name.replace(/_exam$/, "_name")];
    return Boolean(field.value && name && name.value.trim());
  };
  const say = () => {
    const n = [...form.querySelectorAll("[data-count]")].filter(taken).length;
    button.textContent = n > 1 ? t("Go on with {n} exams", { n }) : n ? t("Go on with one exam") : plain;
  };
  form.addEventListener("input", say);
  say();
});

// D309: the pace chosen on the first plan is the sentence's sessions a day too, under it, so that
// planning again from there keeps it.
document.addEventListener("change", (event) => {
  const blocks = event.target.name === "pace" && event.target.dataset.blocks;
  const same = blocks && document.querySelector(`.fp-adjust input[name="blocks_per_day"][value="${blocks}"]`);
  if (same) same.checked = true;
});

// D227: the pledge is signed by holding its circle (data-hold, in milliseconds), after
// Symmetry's. Without this script the button is a plain "Sign". A press shorter than the hold
// signs nothing; Space or Enter held does the same as a finger. The ring fills by CSS while
// held, and the signature draws itself before the form is sent.
document.querySelectorAll("[data-hold]").forEach((button) => {
  const form = button.closest("form");
  if (!form) return;
  const hold = Number(button.dataset.hold) || 1500;
  form.querySelectorAll("[data-hold-on]").forEach((el) => (el.hidden = false));
  form.querySelectorAll("[data-hold-off]").forEach((el) => (el.hidden = true));
  let timer = null;
  let signed = false;
  const stop = () => {
    if (signed) return;
    clearTimeout(timer);
    timer = null;
    form.classList.remove("is-holding");
  };
  const start = () => {
    if (signed || timer) return;
    form.classList.add("is-holding");
    timer = setTimeout(() => {
      signed = true;
      form.classList.remove("is-holding");
      form.classList.add("is-signed");
      setTimeout(() => form.requestSubmit(button), 600);
    }, hold);
  };
  button.addEventListener("click", (event) => {
    if (!signed) event.preventDefault(); // a tap alone does not sign
  });
  button.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    button.setPointerCapture(event.pointerId);
    start();
  });
  ["pointerup", "pointercancel", "lostpointercapture"].forEach((name) => button.addEventListener(name, stop));
  button.addEventListener("contextmenu", (event) => event.preventDefault()); // a long press opens no menu
  button.addEventListener("keydown", (event) => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    if (!event.repeat) start();
  });
  button.addEventListener("keyup", (event) => {
    if (event.key === " " || event.key === "Enter") stop();
  });
});

// D250: the phone's status bar in the colour of the top bar under it, so that the app reads as
// the whole screen (the owner, 2026-12-11: "why does it not take the whole screen?"); the page
// said one grey (#f2f2f7) for every theme. The bar's colour over the page's, drawn once on a
// canvas, gives one opaque colour every browser reads; a change of light or dark draws it again.
function matchStatusBar() {
  const bar = document.querySelector(".topbar");
  const metas = document.querySelectorAll('meta[name="theme-color"]');
  if (!bar || !metas.length) return;
  const paint = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  if (!paint) return;
  paint.canvas.width = paint.canvas.height = 1;
  const clear = (colour) => !colour || colour === "transparent" || /^rgba\(.*,\s*0\)$/.test(colour);
  const under = [document.body, document.documentElement]
    .map((node) => getComputedStyle(node).backgroundColor)
    .find((colour) => !clear(colour));
  paint.fillStyle = under || "white";
  paint.fillRect(0, 0, 1, 1);
  paint.fillStyle = getComputedStyle(bar).backgroundColor;
  paint.fillRect(0, 0, 1, 1);
  const [r, g, b] = paint.getImageData(0, 0, 1, 1).data;
  metas.forEach((meta) => meta.setAttribute("content", `rgb(${r}, ${g}, ${b})`));
}
matchStatusBar();
window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => matchStatusBar());

// D251: the sidebar's folds as the student left them, on this device: the place a page is in
// opens by itself (the server marks it), and a fold opened or closed by hand stays so.
function keepFolds() {
  const key = "cps-side-folds";
  let kept = {};
  try {
    kept = JSON.parse(window.localStorage.getItem(key) || "{}") || {};
  } catch {
    kept = {};
  }
  // AUDIT 194 (the owner: "every time I make an action the whole sidebar restarts the animation"):
  // the folds the student keep open are put back still, without the opening movement, and the
  // sidebar scrolled where it was; only a fold opened by hand moves.
  const side = document.querySelector(".sidebar");
  if (side) side.classList.add("is-restoring");
  document.querySelectorAll("details.side-group[data-side]").forEach((fold) => {
    const name = fold.dataset.side;
    if (typeof kept[name] === "boolean") fold.open = kept[name];
  });
  if (side) {
    try {
      const was = Number(window.sessionStorage.getItem("cps-side-scroll"));
      if (was > 0) side.scrollTop = was;
    } catch {
      /* from the top, as before */
    }
    requestAnimationFrame(() => requestAnimationFrame(() => side.classList.remove("is-restoring")));
    window.addEventListener("pagehide", () => {
      try {
        window.sessionStorage.setItem("cps-side-scroll", String(side.scrollTop));
      } catch {
        /* not kept */
      }
    });
  }
  document.querySelectorAll("details.side-group[data-side]").forEach((fold) => {
    const name = fold.dataset.side;
    fold.addEventListener("toggle", () => {
      kept[name] = fold.open;
      try {
        window.localStorage.setItem(key, JSON.stringify(kept));
      } catch {
        /* not kept; the fold still opens now */
      }
    });
  });
}
keepFolds();

// AUDIT 188: a formula set apart that is wider than its card is made smaller to fit, down to two
// thirds of its size; past that it scrolls in its strip, whose right edge fades to say so. It is
// measured when the strip is first drawn and whenever its width changes (an answer shown, the
// phone turned), never in a loop on its own height.
const widths = new WeakMap();
function fitFormula(strip) {
  const math = strip.firstElementChild;
  if (!math || !strip.clientWidth || widths.get(strip) === strip.clientWidth) return;
  widths.set(strip, strip.clientWidth);
  math.style.removeProperty("font-size");
  const over = strip.scrollWidth / strip.clientWidth;
  if (over > 1.01) {
    const size = parseFloat(getComputedStyle(math).fontSize);
    const least = strip.closest(".gap-formula") ? 0.5 : 2 / 3; // a gap scrolled out of sight asks nothing (D307)
    math.style.fontSize = `${(size * Math.max(least, 1 / over)).toFixed(2)}px`;
  }
  strip.classList.toggle("is-wide", strip.scrollWidth > strip.clientWidth + 1);
}
// AUDIT 191: the same for a formula inside a line, in a box marked data-fit-math (a game's tile, a
// quiz's answer): each formula wider than the box's room is made smaller, down to a little over half
// its size; past that the box cuts it rather than the page growing sideways.
function fitInline(box) {
  if (!box.clientWidth || widths.get(box) === box.clientWidth) return;
  widths.set(box, box.clientWidth);
  const style = getComputedStyle(box);
  const room = box.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
  box.querySelectorAll("math").forEach((math) => {
    math.style.removeProperty("font-size");
    const wide = math.getBoundingClientRect().width;
    if (room > 0 && wide > room) {
      const size = parseFloat(getComputedStyle(math).fontSize);
      math.style.fontSize = `${(size * Math.max(0.55, room / wide)).toFixed(2)}px`;
    }
  });
}
const strips = document.querySelectorAll(".math-wide");
const boxes = document.querySelectorAll("[data-fit-math]");
if ((strips.length || boxes.length) && "ResizeObserver" in window) {
  const watch = new ResizeObserver((entries) =>
    entries.forEach((entry) => (entry.target.matches("[data-fit-math]") ? fitInline : fitFormula)(entry.target)),
  );
  strips.forEach((strip) => watch.observe(strip));
  boxes.forEach((box) => { if (box.querySelector("math")) watch.observe(box); });
  // Measured again once the mathematics font is there: a strip measured in another, before it came,
  // was thought to fit and then cut its formula (AUDIT 215).
  if (document.fonts && document.fonts.status !== "loaded") {
    document.fonts.ready.then(() => {
      strips.forEach((strip) => { widths.delete(strip); fitFormula(strip); });
      boxes.forEach((box) => { widths.delete(box); fitInline(box); });
    });
  }
}
// D307: a formula whose gap was filled is measured again (play.js says when).
document.addEventListener("cps:refit", (event) => {
  const box = event.target.querySelector(".gap-formula");
  if (!box) return;
  const strip = box.querySelector(".math-wide");
  widths.delete(strip || box);
  if (strip) fitFormula(strip);
  else fitInline(box);
});

// A row of emoji under a comment's field (the owner: "I cannot comment with an emoji!"): a tap puts one
// where the cursor is, and the field keeps the focus.
document.querySelectorAll("[data-emoji-for]").forEach((row) => {
  const field = document.getElementById(row.dataset.emojiFor);
  if (!field) return;
  row.hidden = false;
  row.addEventListener("click", (event) => {
    const button = event.target.closest("[data-emoji]");
    if (!button) return;
    const at = field.selectionStart ?? field.value.length;
    const end = field.selectionEnd ?? at;
    const emoji = button.dataset.emoji;
    if (field.value.length - (end - at) + emoji.length > field.maxLength && field.maxLength > 0) return;
    field.setRangeText(emoji, at, end, "end");
    field.focus();
    field.dispatchEvent(new Event("input", { bubbles: true }));
  });
});

