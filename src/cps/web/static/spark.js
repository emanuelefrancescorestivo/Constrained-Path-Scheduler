// A conversation with Spark (DECISIONS.md D374), in the sheet its button opens (_spark.html), from every page, or
// in the Studio of a session running (D416): `settle` says where.
//
// - The answer comes as it is written: the server sends it drawn (formulas, lists, programs), a paragraph again
//   each time it grows, over one request kept open (text/event-stream).
// - What Spark does comes with it: questions to tap one after the other, flashcards to add, a session moved or a
//   line written with its Undo, a page to open.
// - The conversation is this device's: kept in its storage, sent with the next message, and nowhere else.
// - Under the last answer: another one, or the question corrected (D384). An answer that stopped halfway, the line
//   lost or the page left, keeps what was said and is asked again in a tap.
import { t } from "./i18n.js";
import { toast } from "./ui.js";

const KEPT = 40; // turns kept on the device
const SENT = 12; // turns sent with a message

const here = () => location.pathname + location.search;

let sheet, log, chips, form, field, sendButton, stopButton, again, plan, KEY; // where it is (`settle`)
let turns = []; // {who: "me" | "spark", text, html}; an answer's `cut`, `did`, `rules` say how it went
let hello = null; // what the server says of this page
let ready = null; // settled once it has said it
let going = null; // the answer under way
let writing = null; // its turn and its place in the log, once it has begun
let mending = false; // the last question is in the field, to be corrected
let follow = true; // the log follows the answer while its end is in sight

function read() {
  try {
    const kept = JSON.parse(localStorage.getItem(KEY) || "[]");
    return Array.isArray(kept) ? kept : [];
  } catch {
    return [];
  }
}
function keep() {
  try {
    localStorage.setItem(KEY, JSON.stringify(turns.slice(-KEPT)));
  } catch {
    // A private window, or no room: the conversation lasts as long as the page.
  }
}

const make = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c != null));
  return node;
};
const drawn = (html, tag = "span", className = "") => Object.assign(document.createElement(tag), { innerHTML: html, className }); // the server's own markup

// Whoever has scrolled up to read is left there.
const down = (force = false) => {
  if (force || follow) log.scrollTop = log.scrollHeight;
};

function bubble(who, html = "") {
  const say = make("div", { className: "chat-say" });
  const turn = make("div", { className: `chat-turn is-${who}` }, say);
  if (who === "me") say.textContent = html;
  else say.innerHTML = html;
  log.append(turn);
  return say;
}

// -- after the last answer ------------------------------------------------------------------------------

const asked = () => turns.findLastIndex((turn) => turn.who === "me");

// Back to before the last question: its words, and the answer that is not wanted, to give another way.
function unask() {
  const at = asked();
  const [mine, answer] = turns.slice(at);
  [...log.querySelectorAll(".chat-turn")].slice(at).forEach((node) => node.remove());
  turns = turns.slice(0, at);
  return { words: mine.text, before: answer && !answer.cut && !answer.rules ? answer.text : "" };
}

async function afresh() {
  const kept = turns;
  const { words, before } = unask();
  await ask(words, before);
  if (!before || turns.at(-1)?.who !== "me") return;
  // No other answer came: the one there was stays.
  turns = kept;
  keep();
  draw();
  after();
  toast(t("No answer came."), { bad: true });
}

function correct() {
  mending = true;
  field.value = turns[asked()].text;
  size();
  after();
  suggest();
  field.focus();
}

// What did something (a session moved, a line written) is not asked again: it would be done twice.
function after(why) {
  log.querySelector(".chat-after")?.remove();
  const last = turns.at(-1);
  if (!last || going || mending || last.did) return;
  const missing = last.who === "me" || last.cut || last.rules;
  if (!hello || hello.ai !== "on" || (!hello.left && !(last.who === "me" || last.cut))) return;
  why ??= last.who === "me" ? t("No answer came.") : last.cut ? t("This answer stopped halfway.") : "";
  const tap = (words, onclick) => make("button", { type: "button", className: "btn btn-sm btn-plain", textContent: words, onclick });
  log.append(make(
    "div",
    { className: "chat-after" },
    why ? make("p", { className: "chat-why", textContent: why }) : null,
    make("p", { className: "chat-acts" }, tap(missing ? t("Try again") : t("Another answer"), afresh), tap(t("Correct the question"), correct)),
  ));
  down();
}

function draw() {
  log.querySelectorAll(".chat-turn, .chat-after").forEach((node) => node.remove());
  for (const turn of turns) bubble(turn.who, turn.who === "me" ? turn.text : turn.html || "");
  log.classList.toggle("has-turns", turns.length > 0);
  again.hidden = !turns.length;
  down(true);
}

function suggest() {
  chips.replaceChildren();
  if (mending) {
    chips.append(make("button", {
      type: "button",
      className: "chat-chip",
      textContent: t("Leave it as it was"),
      onclick: () => {
        mending = false;
        field.value = "";
        size();
        suggest();
        after();
      },
    }));
    return;
  }
  if (going || turns.length || !hello || hello.ai !== "on") return;
  for (const words of hello.chips) {
    chips.append(make("button", { type: "button", className: "chat-chip", textContent: words, onclick: () => ask(words) }));
  }
}

function askLeave(then) {
  const node = sheet.querySelector("[data-chat-ask]").content.cloneNode(true).firstElementChild;
  log.append(node);
  log.classList.add("has-turns");
  node.querySelector("[data-chat-yes]").onclick = async (event) => {
    event.target.disabled = true;
    try {
      const answer = await fetch(`${plan}/ai`, { method: "POST", body: new URLSearchParams({ on: "1" }) });
      if (!answer.ok) throw new Error();
      hello.ai = "on";
      node.remove();
      then();
    } catch {
      event.target.disabled = false;
      toast(t("That did not work. Try again."), { bad: true });
    }
  };
  down(true);
}

const busy = (on) => {
  sendButton.hidden = on;
  stopButton.hidden = !on;
  sheet.classList.toggle("is-busy", on);
};

export async function ask(words, before = "") {
  words = words.trim();
  if (!words || going) return;
  await ready;
  if (hello && hello.ai === "off") {
    field.value = words;
    size();
    askLeave(() => {
      field.value = "";
      size();
      ask(words);
    });
    return;
  }
  if (mending) {
    mending = false;
    unask();
  }
  log.querySelector(".chat-after")?.remove();
  field.value = "";
  size();
  turns.push({ who: "me", text: words });
  const talk = turns; // a new chat begun meanwhile is not given this answer
  bubble("me", words);
  log.classList.add("has-turns");
  again.hidden = false;
  const thinking = sheet.querySelector("[data-chat-think]").content.cloneNode(true).firstElementChild;
  log.append(thinking);
  going = new AbortController();
  busy(true);
  suggest();
  keep();
  follow = true;
  down(true);
  const turn = { who: "spark", text: "", html: "" };
  let [say, why] = [null, undefined];
  const open = () => {
    if (!say) {
      say = bubble("spark");
      writing = { turn, say };
    }
    log.append(thinking); // still at work, under what is said
    return say;
  };
  const paragraphs = [];
  const add = (node) => {
    open().append(node);
    down();
  };
  const on = {
    text: ({ text, from, html }) => {
      turn.text = text;
      const box = open();
      html.forEach((part, i) => {
        const n = from + i;
        if (!paragraphs[n]) {
          paragraphs[n] = make("div", { className: "chat-part" });
          box.append(paragraphs[n]);
        }
        paragraphs[n].innerHTML = part;
      });
      thinking.classList.add("is-writing");
      down();
    },
    begun: ({ words: what }) => {
      thinking.classList.remove("is-writing");
      thinking.querySelector(".chat-doing")?.remove();
      if (what) thinking.append(make("span", { className: "chat-doing", textContent: what }));
      down();
    },
    quiz: ({ questions }) => {
      turn.text += `\n[${questions.map((q) => q.plain).join(" | ")}]`;
      add(round(questions));
    },
    cards: ({ course, cards }) => {
      turn.text += `\n[${t("{n} flashcards", { n: cards.length })}]`;
      add(deck(course, cards));
    },
    open: (page) => add(link(page)),
    did: ({ words: what, undo, see }) => {
      turn.did = true;
      turn.text += `\n[${what}]`;
      add(done(what, undo));
      if (see) add(link(see));
    },
    failed: ({ words: what }) => {
      turn.text += `\n[${what}]`;
      add(make("p", { className: "chat-did is-bad", textContent: what }));
    },
    tips: ({ html }) => {
      turn.rules = true;
      add(drawn(html, "div", "chat-tips"));
    },
    end: ({ left, why, part }) => {
      if (hello) hello.left = left;
      if (why) add(make("p", { className: "chat-why", textContent: why }));
      if (part) add(make("p", { className: "chat-why", textContent: part }));
    },
  };
  try {
    const answer = await fetch(`${plan}/spark/talk`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ turns: turns.slice(-SENT).map(({ who, text }) => ({ who, text })), at: here(), before }),
      signal: going.signal,
    });
    if (!answer.ok || !answer.body) throw new Error(String(answer.status));
    const reader = answer.body.pipeThrough(new TextDecoderStream()).getReader();
    let rest = "";
    for (;;) {
      const { value, done: over } = await reader.read();
      if (over) break;
      rest += value;
      const events = rest.split("\n\n");
      rest = events.pop();
      for (const event of events) {
        const { kind, ...what } = JSON.parse(event.slice(6)); // "data: {…}"
        on[kind]?.(what);
      }
    }
  } catch (error) {
    if (error.name === "AbortError") why = "";
    else {
      if (!navigator.onLine) why = t("You are offline. Spark answers when you are back.");
      turn.cut = true;
    }
  }
  thinking.remove();
  going = null;
  writing = null;
  busy(false);
  if (turns !== talk) return;
  if (say) {
    turn.html = still(say);
    turns.push(turn);
    keep();
  }
  left();
  after(why);
  down();
}

// The page is left while Spark writes: what it has said waits on the device, and says that it stopped.
addEventListener("pagehide", () => {
  if (!writing) return;
  const said = turns;
  turns = [...said, { ...writing.turn, html: still(writing.say), cut: true }];
  keep();
  turns = said;
});

// What stays of an answer once it is over: its words. A round played or cards added are not to be played again from
// the device's storage, whose buttons no script holds.
function still(say) {
  const copy = say.cloneNode(true);
  copy.querySelectorAll(".chat-quiz, .chat-cards").forEach((node) => node.replaceWith(make("p", { className: "chat-did", textContent: node.dataset.said })));
  copy.querySelectorAll("button").forEach((node) => node.remove());
  return copy.innerHTML;
}

function left() {
  const note = sheet.querySelector("[data-chat-note]");
  if (hello && hello.ai === "on" && hello.left <= 5) {
    note.textContent = hello.left ? t("{n} answers left today.", { n: hello.left }) : t("Today's answers are used: until midnight I answer from the study tips.");
  }
}

// Questions, one after the other: a tap answers, the reason follows, and the next one.
function round(questions) {
  const box = make("div", { className: "chat-quiz" });
  box.dataset.said = t("{n} questions", { n: questions.length });
  let right = 0;
  const put = (n) => {
    const q = questions[n];
    const card = make("div", { className: "chat-card" }, make("small", { textContent: `${n + 1}/${questions.length}` }), drawn(q.question, "p", "chat-ask"));
    const buttons = q.options.map((html, i) => {
      const button = drawn(html, "button", "chat-option");
      button.type = "button";
      button.onclick = () => {
        buttons.forEach((b) => (b.disabled = true));
        buttons[q.right].classList.add("is-right");
        if (i === q.right) right += 1;
        else button.classList.add("is-wrong");
        if (navigator.vibrate) navigator.vibrate(i === q.right ? 12 : [12, 60, 12]);
        if (q.why) card.append(drawn(q.why, "p", "chat-because"));
        if (n + 1 < questions.length) {
          card.append(make("button", {
            type: "button",
            className: "btn btn-sm btn-primary",
            textContent: t("Next"),
            onclick: (event) => {
              event.target.remove();
              put(n + 1);
            },
          }));
        } else {
          box.dataset.said = t("{right} of {n} right", { right, n: questions.length });
          box.append(make("p", { className: "chat-score", textContent: box.dataset.said }));
        }
        follow = true;
        requestAnimationFrame(() => card.lastElementChild.scrollIntoView({ block: "nearest", behavior: "smooth" }));
      };
      return button;
    });
    card.append(...buttons);
    box.append(card);
    down();
  };
  put(0);
  return box;
}

function deck(course, cards) {
  const box = make("div", { className: "chat-cards" });
  box.dataset.said = t("{n} flashcards", { n: cards.length });
  const add = make("button", { type: "button", className: "btn btn-sm btn-primary", textContent: t("Add to my deck") });
  add.onclick = async () => {
    add.disabled = true;
    try {
      const answer = await fetch(`${plan}/spark/cards`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ course, cards: cards.map((c) => [c.plain_front, c.plain_back]) }),
      });
      const said = await answer.json();
      if (!answer.ok) throw new Error(said.message);
      add.replaceWith(make("p", { className: "chat-did", textContent: said.words }));
      box.dataset.said = said.words;
      saveLast();
    } catch (error) {
      add.disabled = false;
      toast(error.message || t("That did not work. Try again."), { bad: true });
    }
  };
  box.append(...cards.map((c) => make("details", { className: "coach-check" }, drawn(c.front, "summary"), drawn(c.back, "p"))), add);
  return box;
}

// Cards added after the answer was kept: said in what the device holds too.
function saveLast() {
  const last = [...log.querySelectorAll(".chat-turn.is-spark .chat-say")].pop();
  if (last && turns.length && !going) {
    turns[turns.length - 1].html = still(last);
    keep();
  }
}

const link = ({ label, url }) => make("p", { className: "chat-acts" }, make("a", { className: "btn btn-sm btn-tinted", href: url, textContent: `${label} ›` }));

function done(words, undo) {
  const line = make("p", { className: "chat-did", textContent: words });
  document.dispatchEvent(new CustomEvent("cps:changed"));
  if (undo) {
    const back = make("button", { type: "button", className: "btn btn-sm btn-plain", textContent: t("Undo") });
    back.onclick = async () => {
      back.disabled = true;
      try {
        const answer = await fetch(undo.url, undo.form
          ? { method: "POST", body: new URLSearchParams(undo.form) }
          : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(undo.json) });
        if (!answer.ok) throw new Error((await answer.json().catch(() => ({}))).message);
        line.classList.add("is-undone");
        back.remove();
        saveLast();
        document.dispatchEvent(new CustomEvent("cps:changed"));
      } catch (error) {
        back.disabled = false;
        toast(error.message || t("That did not work. Try again."), { bad: true });
      }
    };
    line.append(" ", back);
  }
  return line;
}

// -- the field ------------------------------------------------------------------------------------------

function size() {
  field.style.height = "auto";
  field.style.height = `${Math.min(field.scrollHeight + 2, 140)}px`;
}

// A phone's keyboard covers the page's bottom without moving it: the sheet keeps to what is in view.
const view = window.visualViewport;
if (view) {
  const fit = () => {
    const over = sheet?.closest("[popover]");
    if (!over?.matches(":popover-open")) return;
    const covered = innerHeight - view.height > 120;
    over.style.setProperty("--chat-tall", covered ? `${Math.round(view.height)}px` : "");
    over.style.setProperty("--chat-up", covered ? `${Math.max(0, Math.round(innerHeight - view.offsetTop - view.height))}px` : "");
    down();
  };
  view.addEventListener("resize", fit);
  view.addEventListener("scroll", fit);
}

async function greet() {
  const place = sheet;
  let said = null;
  try {
    const answer = await fetch(`${plan}/spark/hello?at=${encodeURIComponent(here())}`, { cache: "no-store" });
    if (answer.ok) said = await answer.json();
  } catch {
    // Offline: the sheet says so when something is asked.
  }
  if (place !== sheet) return;
  hello = said;
  if (hello) sheet.querySelector("[data-chat-hello]").textContent = hello.words;
  suggest();
  left();
  after();
  if (hello && hello.ai === "off" && !turns.length) askLeave(suggest);
}

// Where the conversation goes on: the page's own sheet, or the Studio of a session, whose page takes the place of
// the one before it without being opened (D320), so that there may be another after the first.
export function settle(place) {
  if (place === sheet) return;
  going?.abort();
  sheet = place;
  log = sheet.querySelector("[data-chat-log]");
  chips = sheet.querySelector("[data-chat-chips]");
  form = sheet.querySelector("[data-chat-bar]");
  field = form.querySelector("textarea");
  [sendButton, stopButton] = [form.querySelector('[type="submit"]'), form.querySelector("[data-chat-stop]")];
  again = sheet.querySelector("[data-chat-new]");
  plan = `/p/${sheet.dataset.plan}`;
  KEY = `cps-spark:${sheet.dataset.plan}`;
  turns = read();
  [hello, mending, follow] = [null, false, true];
  field.addEventListener("input", size);
  field.addEventListener("keydown", (event) => {
    // Return sends, as in every chat; with Shift, and while a word is being composed, it is a new line.
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      ask(field.value);
    }
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    ask(field.value);
  });
  stopButton.addEventListener("click", () => going?.abort());
  again.addEventListener("click", () => {
    going?.abort();
    turns = [];
    mending = false;
    try {
      localStorage.removeItem(KEY);
    } catch {
      // Nothing was kept.
    }
    draw();
    suggest();
    field.focus();
  });
  log.addEventListener("scroll", () => (follow = log.scrollHeight - log.scrollTop - log.clientHeight < 60), { passive: true });
  ready = greet();
  draw();
  if (matchMedia("(pointer: fine)").matches) field.focus();
}
