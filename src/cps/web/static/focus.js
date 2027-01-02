// A focus session running (DECISIONS.md D320): the place it is spent in, its sound, the clock, a
// heartbeat, the screen kept awake, full screen. It is the page's script when the page is opened, and is
// brought in by focusstart.js when "Let's go" turns the page before into this one.
// The heartbeat is how the server knows the page is open and visible: browsers
// stop timers on a hidden page, so a gap between beats is time away from it
// (DECISIONS.md D17). This script measures nothing itself; the server decides.
import { floats } from "./float.js";
import { t } from "./i18n.js";
import { buzz, jingle } from "./jingle.js";
import { still } from "./motion.js";
import { along, stage } from "./places.js";
import { able, arm, bell, greet, hear, heard, hush, louder, mix, onAir, onHeard, PHONE, settable } from "./sound.js";
import { toast } from "./ui.js";

const section = document.querySelector("main.live");
const token = section.dataset.token;
const beatEvery = Number(section.dataset.beat || 30) * 1000;
const clock = document.getElementById("focus-timer");
let elapsed = Number(section.dataset.elapsed || 0);
let since = performance.now();
let beatTimer = null;
let ticking = 0;
let lock = null;
let finished = false; // Finish was tapped: no more heartbeats, unless it could not be sent
// Whose timers the clock and the heartbeats go by: this window's, or the small one's while a session is kept
// over the other apps (D358), since a browser slows a page nobody sees down to one a minute. With it in sight the
// student is here, whichever app they study with.
let clockwork = window;
const away = () => document.hidden && clockwork === window;

// The break nudge (D63), in a session without a rhythm: the server says after how long; it is in the page,
// hidden, and shown when the clock gets there. A tap takes the pause (D323).
const nudge = document.querySelector(".focus-break[data-break-at]");
const nudgeAfter = Number(nudge?.dataset.breakAt || 0);
const pad = (n) => String(n).padStart(2, "0");
// D236 (after D179): the clock goes on while the page is hidden, since a student leaves it
// to study with other tools; back on it, it shows the time since the start, less the pauses.
const focusedNow = () => Math.max(0, now());
const clockText = (s) =>
  s >= 3600 ? `${Math.floor(s / 3600)}:${pad(Math.floor((s % 3600) / 60))}:${pad(s % 60)}` : `${Math.floor(s / 60)}:${pad(s % 60)}`;

// The pauses (D178, the owner's 3A; D323): one by itself after each stretch of work, as long as the rhythm
// chosen says, but where the length chosen ends (AUDIT 244) and in the minutes more asked for past it; and one
// whenever the student taps for it. The clock stops while a pause counts down; at either edge the page tells
// the server at once (a heartbeat), which keeps the same rule (focusrhythm.py) and has the last word. Not a
// page out of sight, whose sound keeps its clock going: a heartbeat says that the student is here, and the
// server would keep back the notification that rings for them (service.focus_edge).
const atEdge = () => away() || beat();
const work = Number(section.dataset.work || 0); // seconds of a stretch; 0: no pause comes by itself
const goal = Number(section.dataset.goal || 0); // the length chosen, in seconds, or 0
const pause = Number(section.dataset.pause || 0); // seconds of a pause
const pausePanel = document.getElementById("focus-pause");
const pauseClock = document.getElementById("pause-clock");
let pausing = section.classList.contains("is-pausing");
let pauseEnds = performance.now() + Number(section.dataset.pauseLeft || 0) * 1000;
let begun = Number(section.dataset.begun || 0); // the seconds of work at which this stretch began
let more = Number(section.dataset.more || 0); // those at which the minutes more asked for end
let round = Number(section.dataset.round || 1);
let rounds = Number(section.dataset.rounds || 0);
// The clock: work only. While pausing it stands still at `elapsed`.
const now = () => (pausing ? elapsed : elapsed + (performance.now() - since) / 1000);

function setPausing(on) {
  if (on && !pausing) {
    another(); // a new pause, another way to rest
    if (nudge) {
      nudge.hidden = true;
      nudge.dataset.breakAt = focusedNow() + nudgeAfter;
    }
  }
  pausing = on;
  section.classList.toggle("is-pausing", on);
  pausePanel.hidden = !on;
  sayRound();
  air();
}

// Which round it is, in the header and over a pause, within the length chosen; and over a pause past it, that
// it is reached. The page stays open from the first round to the last: what it said at first is not enough.
function sayRound() {
  const beyond = !rounds || round > rounds;
  document.querySelectorAll("#live-round, .pause-rounds [data-words]").forEach((words) => {
    words.textContent = words.dataset.words.replace("{n}", round).replace("{total}", rounds);
    (words.closest(".pause-rounds") || words).hidden = beyond;
  });
  const dots = document.querySelector(".pause-dots");
  dots.replaceChildren(...Array.from({ length: beyond ? 0 : rounds }, (_, i) => Object.assign(document.createElement("i"), { className: i < round ? "is-done" : "" })));
  const title = document.getElementById("pause-title");
  title.textContent = goal && focusedNow() >= goal ? title.dataset.done : title.dataset.pause;
}

// One way to rest at a time (D323): another at each pause, or at a tap.
const rests = [...document.querySelectorAll(".pause-rest")];
const other = document.getElementById("pause-other");
let resting = pausing ? 0 : -1;
function another() {
  resting = (resting + 1) % rests.length;
  rests.forEach((rest, i) => rest.classList.toggle("is-off", i !== resting));
  pausePanel.classList.toggle("is-breathing", rests[resting].dataset.rest === "breathe");
}
other.hidden = false;
other.addEventListener("click", another);

// The bell (D323), as a pause begins and ends and as the length is reached, if it has only just happened: with
// what is heard, always, or never, as chosen. A phone that can, shakes.
function ring(late, strokes) {
  const when = placeForm.querySelector('input[name="bell"]:checked').value;
  if (late > 3 || when === "never") return;
  if (when === "always" || heard()) bell(strokes);
  navigator.vibrate?.(strokes > 1 ? [60, 120, 60] : 60);
}

// What a tap asks of the server without leaving the page, or its sound would stop: a pause, back to work, ten
// minutes more. The heartbeat that follows brings the session as it is now.
document.querySelectorAll("form[data-does]").forEach((form) => form.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const answer = await fetch(form.action, { method: "POST", redirect: "manual" });
    if (answer.ok || answer.type === "opaqueredirect") {
      await beat();
      // What was tapped is out of sight now: a keyboard goes on from the key that answers it.
      return (pausing ? pausePanel.querySelector(".live-go") : section.querySelector(".live-keys [data-does] button")).focus({ preventScroll: true });
    }
  } catch { /* said below */ }
  toast(t("No connection to the server. Try again."), { bad: true });
}));

function pausesStep() {
  const at = performance.now();
  if (pausing) {
    const left = Math.max(0, Math.ceil((pauseEnds - at) / 1000));
    pauseClock.textContent = `${Math.floor(left / 60)}:${pad(left % 60)}`;
    if (left > 0) return;
    since = at;
    round += 1;
    setPausing(false);
    ring((at - pauseEnds) / 1000);
    return atEdge();
  }
  // The stretch ends after the rhythm's minutes, or with the length if less than a pause is left of it then.
  const left = goal - begun - work;
  const end = left > 0 && left < pause ? goal : begun + work;
  const over = work ? now() - end : -1;
  if (over < 0) return;
  begun = end;
  if (begun === goal || begun <= more) {
    round += 1; // no pause here: the next stretch goes on from it
    sayRound();
  } else {
    elapsed = begun;
    since = at;
    pauseEnds = at + (pause - over) * 1000;
    setPausing(true);
    ring(over);
  }
  atEdge();
}

// The vine round the clock (D179, the owner's B; D178's stem before it): it grows with the minutes on
// the page; leaves come out and buds open as it passes them. A bud is a moment (D320): something happens
// in the place then, and the line under the clock says what comes next and when, or what has just come.
const horizon = Number(section.dataset.horizon || 3600);
const stemGrow = document.getElementById("vine-grow");
const next = document.getElementById("stem-next");
const moments = next.dataset.at.split(" ").map(Number);
const buds = [...document.querySelectorAll(".vine-bud[data-at]")];
const leaves = [...document.querySelectorAll(".vine-leaf[data-share]")];
const placeForm = document.getElementById("place-form");
const picked = (name) => placeForm.querySelector(`input[name="${name}"]:checked`);
let seen = moments.filter((at) => focusedNow() >= at).length;
let ended = Boolean(goal) && focusedNow() >= Math.max(goal, more);

function grow(focused) {
  const share = Math.min(1, focused / horizon);
  stemGrow.setAttribute("stroke-dasharray", `${(share * 100).toFixed(1)} 100`);
  leaves.forEach((leaf) => leaf.classList.toggle("is-out", share >= Number(leaf.dataset.share)));
  buds.forEach((bud) => bud.classList.toggle("is-open", focused >= Number(bud.dataset.at)));
  const what = JSON.parse(picked("scene").dataset.moments);
  const reached = moments.filter((at) => focused >= at).length;
  const { here, ahead, left, done, said } = next.dataset;
  const over = reached === moments.length && focused >= more;
  let words;
  if (reached && focused - moments[reached - 1] < Number(said)) words = here.replace("{what}", what[reached - 1]);
  else if (over) words = done;
  else if (reached === moments.length) words = left.replace("{n}", Math.ceil((more - focused) / 60));
  else words = ahead.replace("{n}", Math.ceil((moments[reached] - focused) / 60)).replace("{what}", what[reached]);
  if (next.textContent !== words) next.textContent = words;
  if (reached > seen) {
    place.wake(); // it is drawn at its best while it happens
    document.getElementById("live-say").textContent = words;
  }
  // The length is reached, or the minutes more asked for past it (D323): the bell, and ten more to ask for.
  if (goal && over && !ended) ring(focused - Math.max(goal, more), 2);
  ended = Boolean(goal) && over;
  section.classList.toggle("is-over", ended);
  document.getElementById("focus-more").hidden = !ended;
  seen = reached;
}

// The place: how far through it is, is how far through the session.
const canvas = document.getElementById("live-scene");
const place = stage(canvas, () => ({ p: along(focusedNow(), horizon), still: still() }));
const bands = [...document.querySelectorAll('meta[name="theme-color"]')];
function band() {
  // The band behind the phone's clock goes on with the place as it changes (D315).
  const colour = place.top();
  if (colour) bands.forEach((meta) => meta.setAttribute("content", colour));
}
setTimeout(band, 600);
setInterval(() => !document.hidden && band(), 20_000);

// What is heard: the place's own sound, with music or without, or nothing, as last chosen. A phone starts
// a sound only from a tap: a page opened while the session runs waits for the first one, wherever it is.
const soundKey = document.getElementById("live-sound");
let music = placeForm.dataset.music || "";
const wanted = () => mix(picked("scene").dataset.sound, picked("sound").value);
let kept = Promise.resolve();
let unsaved = {};
const keep = (change) => {
  // Saved as it is chosen, one after another (D165); what a lost connection kept back goes with the next.
  Object.assign(unsaved, change);
  kept = kept.then(async () => {
    const sending = unsaved;
    if (!Object.keys(sending).length) return;
    unsaved = {};
    try {
      const answer = await fetch(placeForm.action, { method: "POST", body: new URLSearchParams(sending), redirect: "manual", keepalive: true });
      if (!answer.ok && answer.type !== "opaqueredirect") throw new Error(String(answer.status));
    } catch {
      unsaved = { ...sending, ...unsaved };
    }
  });
};
function sound(value) {
  placeForm.querySelector(`input[name="sound"][value="${value}"]`).checked = true;
  if (value === "off") hush();
  else {
    music = value;
    hear(wanted());
  }
}
// D416: said beside the place's name: the music chosen, the place's own sound if its name does not say it, or silence.
function sayHeard() {
  const [scene, music] = [picked("scene"), picked("sound")];
  document.getElementById("live-place").textContent = scene.closest("label").querySelector("span").textContent;
  document.getElementById("live-heard").textContent = music.value ? music.closest("label").textContent.trim() : scene.dataset.heard;
}
if (able) {
  soundKey.hidden = false;
  const show = () => soundKey.setAttribute("aria-pressed", String(heard()));
  onHeard(show);
  show();
  soundKey.addEventListener("click", () => {
    const value = heard() ? "off" : music;
    sound(value);
    sayHeard();
    keep({ sound: value });
  });
  if (picked("sound").value !== "off" && !heard()) {
    greet(wanted()).then((started) => {
      if (started) return;
      const first = (event) => {
        for (const kind of ["click", "keydown"]) document.removeEventListener(kind, first, true);
        if (heard() || picked("sound").value === "off" || event.target.closest?.("#live-sound, [data-finish]")) return;
        hear(wanted());
      };
      for (const kind of ["click", "keydown"]) document.addEventListener(kind, first, true);
    });
  }
  // A bell that rings in silence too (D323) waits for a tap as well: the first one, whatever it is for.
  const ready = () => picked("bell").value === "always" && arm();
  for (const kind of ["click", "keydown"]) document.addEventListener(kind, ready, { capture: true, once: true });
}
placeForm.addEventListener("change", ({ target }) => {
  if (target.name === "scene") {
    place.show(target.value);
    section.dataset.scene = target.value; // and its two colours with it (D416)
    if (heard()) hear(wanted());
    grow(focusedNow());
    setTimeout(band, 100);
  }
  if (target.name === "sound") sound(target.value);
  if (target.name === "bell" && target.value === "always") arm();
  // The whole app's own two settings, seen here at once (D416).
  if (target.name === "motion" || target.name === "glass") {
    if (target.value === "auto") delete document.documentElement.dataset[target.name];
    else document.documentElement.dataset[target.name] = target.value;
  }
  sayHeard();
  keep({ [target.name]: target.value });
});
const volume = document.getElementById("sound-volume");
volume.addEventListener("input", () => louder(volume.value));
if (!settable) volume.closest("label").hidden = true;
if (PHONE) document.getElementById("sound-air").hidden = false;

// D416: the Studio. A door opens it on its own part, or as it was left; Spark comes with the first look at his.
const studio = document.getElementById("live-studio");
const part = (key) => studio.querySelector(`input[name="studio"][value="${key}"]`);
const chatting = document.getElementById("studio-chat");
const studioClock = document.getElementById("studio-clock");
section.addEventListener("click", ({ target }) => {
  const door = target.closest("[data-studio]");
  if (door?.dataset.studio) part(door.dataset.studio).checked = true;
}, true);
const talk = () => part("spark").checked && studio.matches(":popover-open") && import(chatting.dataset.src).then((spark) => spark.settle(chatting));
studio.addEventListener("toggle", talk);
if (document.getElementById("reader")) import("./reader.js"); // D422: its materials, on a page focusstart.js turned into this one too
studio.addEventListener("change", (event) => event.target.name === "studio" && talk());

let turned = Number(section.dataset.turned || 0);
// Cheers (D178, the owner's 4C): who cheered the student on, said once each as it comes.
const cheersLine = document.getElementById("focus-cheers");
const cheered = new Set((section.dataset.cheers || "").split(" ").filter(Boolean));
function sayCheers(handles) {
  if (!Array.isArray(handles) || !cheersLine) return;
  handles.filter((h) => !cheered.has(h)).forEach((h) => {
    cheered.add(h);
    toast(cheersLine.dataset.one.replace("{handle}", h));
  });
  if (!handles.length) return;
  const names = handles.map((h) => `@${h}`).join(", ");
  cheersLine.textContent =
    handles.length === 1
      ? cheersLine.dataset.one.replace("{handle}", handles[0])
      : cheersLine.dataset.many.replace("{names}", names);
  cheersLine.hidden = false;
}
// Before 2024 a browser may not know popovers: its sheets open by their class instead (style.css).
if (!("popover" in HTMLElement.prototype)) {
  document.addEventListener("click", ({ target }) => {
    const button = target.closest("[popovertarget]");
    const sheet = button && document.getElementById(button.getAttribute("popovertarget"));
    sheet?.classList.toggle("is-open", button.getAttribute("popovertargetaction") !== "hide");
  });
}
// Come back to from the page after it, as a phone keeps pages: the session may be over by now.
addEventListener("pageshow", (event) => event.persisted && location.reload());
// Without a network, said once: the line the app's other pages keep at the top (pwa.js) has no room here.
const alone = () => toast(t("You are offline: the clock goes on, and Finish waits for the network."));
if (navigator.onLine) addEventListener("offline", alone, { once: true });
else alone();

// The digits turn on the second itself, not up to a second late.
function tick() {
  draw();
  ticking = clockwork.setTimeout(tick, 1000 - (now() % 1) * 1000 + 5);
}
function draw() {
  pausesStep();
  const focused = Math.floor(focusedNow());
  clock.textContent = clockText(focused);
  clock.classList.toggle("is-hours", focused >= 3600);  // D207: longer digits, a smaller size
  studioClock.textContent = (pausing ? pauseClock : clock).textContent;
  if (nudge && nudge.hidden && Math.floor(now()) >= Number(nudge.dataset.breakAt)) nudge.hidden = false;
  grow(focused);
  small.say(
    {
      clock: (pausing ? pauseClock : clock).textContent,
      next: pausing ? document.getElementById("pause-title").textContent : next.textContent,
      step: (!pausing && document.querySelector("#live-step .live-tick") && document.querySelector("#live-step .live-step-words span").textContent) || "",
    },
    { pausing, over: ended && !pausing, heard: heard() },
  );
}

// D358: what the phone's own player says while a sound is heard. An iPhone keeps it over any other app, on the lock
// screen and in the island, where an app opened from the home screen may keep no window of its own. Its pause is the
// session's too: the time it shows would stand still over one that goes on.
const air = onAir(() => {
  const length = pausing ? pause : Math.max(goal, more);
  return {
    title: pausing ? document.getElementById("pause-title").textContent : section.querySelector(".focus-course").textContent,
    picture: picked("scene").closest("label").querySelector("img").src.replace(/\.webp$/, "-1.webp"), // the place, larger
    length,
    at: pausing ? length - (pauseEnds - performance.now()) / 1000 : focusedNow(),
    play: () => pausing && press('form[action$="/focus/resume"]'),
    pause: () => pausing || press('.live-keys form[action$="/focus/pause"]'),
  };
});

// D358: the session over the other apps. Its keys are the page's own, pressed from there; Finish brings the page
// back to the front, where the session is told.
const press = (what) => section.querySelector(what)?.requestSubmit();
const small = floats({
  key: document.getElementById("live-float"),
  card: document.getElementById("float-card"),
  how: () => ({ p: along(focusedNow(), horizon), still: still() }),
  scene: () => canvas.dataset.scene,
  acts: {
    sound: () => soundKey.click(),
    pause: () => press('.live-keys form[action$="/focus/pause"]'),
    resume: () => press('form[action$="/focus/resume"]'),
    more: () => press("#focus-more"),
    step: () => press("#live-step form"),
    finish() {
      window.focus();
      press(".live-keys form[data-finish]");
    },
  },
  moved(view) {
    clockwork.clearTimeout(ticking);
    clockwork.clearInterval(beatTimer);
    beatTimer = null;
    clockwork = view || window;
    tick();
    if (!away()) start();
  },
});

// D377: what comes before the timer. Starting hides it at the tap and turns the clock from zero; the server's own
// comes with the next heartbeat. The minute of breath: four seconds in, six out, as the pause's circle is led.
const arrive = document.getElementById("live-arrive");
if (arrive) {
  const air = arrive.querySelector(".arrive-air");
  const breathe = arrive.querySelector("[data-arrive-breathe]");
  const go = arrive.querySelector("[data-arrive-start]");
  const ideas = arrive.querySelector(".arrive-ideas");
  let breath = 0;
  breathe.hidden = ideas.hidden = false;
  // An idea tapped fills the field, and brings no keyboard up.
  ideas.addEventListener("click", ({ target }) => target.dataset.fill && (arrive.elements.aim.value = target.dataset.fill));
  breathe.addEventListener("click", () => {
    const began = performance.now();
    arrive.elements.breathed.value = "1";
    arrive.querySelector(".arrive-aim").hidden = breathe.hidden = true;
    arrive.querySelector('[name="never"]').hidden = true;
    air.hidden = false;
    arrive.classList.add("is-breathing");
    air.querySelector(".arrive-said").textContent = arrive.elements.aim.value.trim();
    go.textContent = go.dataset.ready;
    go.focus({ preventScroll: true });
    const now = air.querySelector(".arrive-now");
    let said = "";
    const step = () => {
      const gone = (performance.now() - began) / 1000;
      if (gone >= Number(air.dataset.breath)) {
        ring(0, 1);
        return arrive.requestSubmit(go);
      }
      const words = gone % 10 < 4 ? air.dataset.in : air.dataset.out;
      if (words !== said) {
        now.textContent = said = words;
        navigator.vibrate?.(words === air.dataset.in ? 25 : 12);
      }
    };
    step();
    breath = setInterval(step, 200);
  });
  arrive.addEventListener("submit", () => {
    clearInterval(breath);
    document.activeElement?.blur();
    arrive.hidden = true;
    section.classList.remove("is-arriving");
    elapsed = 0;
    since = performance.now();
    draw();
    document.addEventListener("cps:changed", () => beat(), { once: true });
  });
}

document.addEventListener("cps:changed", draw); // a step ticked, there or here, is seen there at once
// What the Studio opens to study with, a file of the course or one's own AI, keeps the session in sight in the same tap.
studio.addEventListener("click", ({ target }) => target.closest('a[target="_blank"]') && small.keep());

// D418: started with somebody: the room's link is what comes next.
if (section.dataset.calls !== undefined) document.getElementById("live-people")?.showPopover?.();

// D241: who is in the study room now, and its minutes left, as the heartbeat says; who comes in is said (D418).
let inRoom = Number(document.getElementById("room-count")?.textContent || 0);
function sayRoom(room) {
  document.dispatchEvent(new CustomEvent("cps:room", { detail: room })); // D428: what it has been asked (ask.js)
  const count = document.getElementById("room-count");
  const now = room?.people.length ?? 0;
  if (now > inRoom && inRoom) toast(t("You are {n} in the room now.", { n: now }));
  if (count) Object.assign(count, { textContent: now || "", hidden: now < 2 });
  inRoom = now;
  const roomWho = document.getElementById("room-who"); // opened or left meanwhile: looked for each time
  const roomLeft = document.getElementById("room-left");
  if (!room || !roomWho) return;
  roomWho.textContent = room.people.map((h) => (h ? `@${h}` : roomWho.dataset.someone)).join(", ");
  if (roomLeft) roomLeft.textContent = roomLeft.dataset.words.replace("{n}", String(room.left));
}

async function beat() {
  try {
    const answer = await fetch(`/p/${token}/focus/beat`, { method: "POST", keepalive: true });
    if (!answer.ok) return stop();
    const state = await answer.json();
    elapsed = state.elapsed;
    since = performance.now();
    // The server's word on the pauses is the last one (D178).
    ({ begun, more, round, rounds } = state);
    next.dataset.done = state.done_words;
    if (state.pausing) pauseEnds = since + state.pause_left * 1000;
    setPausing(state.pausing);
    sayCheers(state.cheers);
    // The browser's extension reads there until when the session runs (D198).
    const { body } = document;
    if (body.dataset.focusUntil !== state.until) body.dataset.focusUntil = state.until;
    // D321: an app was opened meanwhile, and the phone went back: said once the student is here again.
    if (state.turned > turned) toast(state.turned_words);
    turned = Number(state.turned || 0);
    sayRoom(state.room);
    draw();
    air();
    if (state.interruptions) {
      document.getElementById("focus-away").textContent = ` · ${t(state.interruptions === 1 ? "left the app {n} time ({minutes} min)" : "left the app {n} times ({minutes} min)", { n: state.interruptions, minutes: state.away_minutes })}`;
    }
  } catch {
    /* offline: the gap is counted when the connection comes back */
  }
}

function start() {
  if (finished) return;
  if (beatTimer === null) beatTimer = clockwork.setInterval(beat, beatEvery);
  beat();
  keepAwake();
}

function stop() {
  clockwork.clearInterval(beatTimer);
  beatTimer = null;
}

async function keepAwake() {
  try {
    if ("wakeLock" in navigator && !lock) {
      lock = await clockwork.navigator.wakeLock.request("screen");
      lock.addEventListener("release", () => (lock = null));
    }
  } catch {
    /* not allowed here: the screen may sleep, which the beats will show */
  }
}

document.addEventListener("visibilitychange", () => {
  if (away()) return stop();
  draw();
  start();  // the beat's answer brings the server's clock, which went on meanwhile
});
tick();
start();

const full = document.getElementById("focus-full");
if (document.fullscreenEnabled) {
  full.hidden = false;
  // The whole page, so that its sheets and what it says are seen there too.
  full.addEventListener("click", () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen().catch(() => {});
  });
}

// D296 (the owner: "Spark like a game's mascot, with an animation at the end of focus, a buzz and a
// tune of achievement"): the tap on Finish shows Spark cheering over a burst, the time focused, a tune
// and a buzz, then goes on to the session's page. A tap on the moment goes on at once.
// D318 (AUDIT 236): Finish is sent at the tap, before the moment, and goes through even if the page
// is left: a phone locked while Spark cheered had left the session running. Refused, the form itself
// goes and the server's page says why; without a network the page stays, and says to finish again.
const finish = document.getElementById("spark-finish");
const finishForms = document.querySelectorAll("form[data-finish]"); // the page's, and the pause's own
if (finishForms.length && finish) {
  const finishForm = finishForms[0];
  let going = false;
  let sent = null;
  const go = async () => {
    if (going) return;
    going = true;
    const how = await sent;
    if (how === "kept") return window.location.assign(`/p/${token}/log`);
    if (how === "refused") return finishForm.submit();
    finish.hidden = true;
    going = finished = false;
    sent = null;
    start();
    toast(t("No connection: the session is still running. Tap Finish again once you are online."), { bad: true });
  };
  const ended = (event) => {
    event.preventDefault();
    if (going || sent) return;
    finished = true;
    stop();
    small.close();
    // After a place chosen just now, if it is still on its way: the postcard is of the last one.
    keep({});
    sent = kept.then(() => fetch(finishForm.action, { method: "POST", keepalive: true, redirect: "manual" })).then(
      (answer) => (answer.ok || answer.type === "opaqueredirect" ? "kept" : "refused"),
      () => "offline",
    );
    if (focusedNow() < 60) return go(); // started by mistake: "0:05 of focus" is nothing to cheer (AUDIT 341)
    const time = document.getElementById("spark-finish-time");
    if (time) time.textContent = finish.dataset.words.replace("{time}", clockText(Math.floor(focusedNow())));
    finish.hidden = false;
    hush(1.2);
    jingle();
    buzz();
    finish.addEventListener("click", go);
    setTimeout(go, still() ? 1200 : 2600);
  };
  finishForms.forEach((form) => form.addEventListener("submit", ended));
}
