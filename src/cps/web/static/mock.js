// A mock exam (DECISIONS.md D387).
//
// - The paper: the clock counts down from when it is opened, and what is written stays on this device until it is
//   handed in, also if the page is lost. At the end of the time nothing is taken away: the clock says it is over.
// - The answers looked at: by the model inside the browser, where there is one (Chrome's `LanguageModel`, on a
//   computer that can run it). It is free, and what was written does not leave the computer. Or by Claude, on
//   request. Each proposes the ticks and says a sentence; the student has the last word.
import { t } from "./i18n.js";
import { toast } from "./ui.js";

const ask = document.querySelector("[data-mock-ask]");
if (ask) {
  const wait = (on) => {
    ask.querySelector("[data-mock-wait]").hidden = !on;
    ask.querySelector("button").disabled = on;
  };
  ask.addEventListener("submit", () => setTimeout(() => wait(true)));
  addEventListener("pageshow", (event) => event.persisted && wait(false));
}

// -- the paper ------------------------------------------------------------------------------------------

const paper = document.querySelector("[data-mock-paper]");
if (paper) {
  const KEY = `cps-mock:${location.pathname}${location.search}`;
  const fields = [...paper.querySelectorAll('textarea[name^="a-"]')];
  let kept = {};
  try {
    kept = JSON.parse(localStorage.getItem(KEY) || "{}");
  } catch {
    // A private window: the answers last as long as the page.
  }
  kept.from ||= Date.now();
  const keep = () => {
    kept.answers = Object.fromEntries(fields.map((f) => [f.name, f.value]));
    try {
      localStorage.setItem(KEY, JSON.stringify(kept));
    } catch {
      // No room, or a private window.
    }
  };
  for (const f of fields) {
    if (kept.answers?.[f.name] && !f.value) {
      f.value = kept.answers[f.name];
      f.dispatchEvent(new Event("input", { bubbles: true }));
    }
    f.addEventListener("input", keep);
  }
  keep();
  const clock = paper.querySelector("[data-mock-clock]");
  const tick = () => {
    const left = Math.ceil(Number(paper.dataset.minutes) * 60 - (Date.now() - kept.from) / 1000);
    clock.hidden = false;
    clock.textContent = left > 0 ? `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}` : t("Time is over: finish your sentence and hand it in.");
    clock.classList.toggle("is-over", left <= 0);
    if (left > 0) setTimeout(tick, 1000);
  };
  tick();
  paper.addEventListener("submit", () => {
    try {
      localStorage.removeItem(KEY);
    } catch {
      // Nothing was kept.
    }
  });
}

// -- the answers looked at -------------------------------------------------------------------------------

const check = document.querySelector("[data-mock-check]");
if (check) {
  const rows = [...document.querySelectorAll("[data-mock-q]")].map((node) => ({
    node,
    id: node.dataset.mockQ,
    question: node.dataset.question,
    text: node.querySelector("[data-mock-text]").content.textContent.trim(),
    ticks: [...node.querySelectorAll("[data-point]")],
  }));
  const written = rows.filter((row) => row.text);
  const [here, claude] = [check.querySelector("[data-mock-here]"), check.querySelector("[data-mock-claude]")];
  const says = check.querySelector("[data-mock-says]");
  const say = (words) => {
    says.textContent = words;
    says.hidden = !words;
  };
  // Counted for the owner as a total alone: how many computers have a free model, and whether it is used.
  const saw = (way) => navigator.sendBeacon(check.dataset.saw, new URLSearchParams({ way }));
  const busy = (on) => [here, claude].forEach((b) => b && (b.disabled = on));
  const show = (row, said, by) => {
    row.ticks.forEach((box, i) => (box.checked = Boolean(said.points[i])));
    const words = [said.wrong, said.next].filter(Boolean).join(" ");
    const line = row.node.querySelector("[data-mock-said]");
    line.textContent = words ? `${by}: ${words}` : "";
    line.hidden = !words;
  };

  // What Chrome's model is asked: one answer at a time, for it is small; and its words only in a language it
  // says it knows. In another (Italian, in December 2026) it proposes the ticks alone.
  const lang = check.dataset.lang;
  let speaks = true;
  let setup = null;
  const spoken = (own) => ({
    expectedInputs: [{ type: "text", languages: [...new Set(["en", own])] }],
    expectedOutputs: [{ type: "text", languages: [own] }],
  });
  const ready = async () => {
    for (const own of new Set([lang, "en"])) {
      const state = await LanguageModel.availability(spoken(own)).catch(() => "unavailable");
      if (state !== "unavailable") {
        setup = spoken(own);
        speaks = own === lang;
        return true;
      }
    }
    return false;
  };
  const shape = (n) => ({
    type: "object",
    properties: {
      points: { type: "array", items: { type: "boolean" }, minItems: n, maxItems: n },
      ...(speaks ? { wrong: { type: "string" }, next: { type: "string" } } : {}),
    },
    required: speaks ? ["points", "wrong", "next"] : ["points"],
    additionalProperties: false,
  });

  const inside = async () => {
    busy(true);
    let session = null;
    let done = 0;
    try {
      say(t("Waking up this computer's AI…"));
      session = await LanguageModel.create({
        ...setup,
        initialPrompts: [{ role: "system", content: check.dataset.rules }],
        monitor(m) {
          m.addEventListener("downloadprogress", (e) => say(t("Chrome is downloading its model: {n} %", { n: Math.round(e.loaded * 100) })));
        },
      });
      for (const row of written) {
        say(t("Checking {n} of {of}…", { n: done + 1, of: written.length }));
        const one = await session.clone(); // each answer on its own, so that the conversation does not fill up
        try {
          const given = JSON.stringify({ question: row.question, points: row.ticks.map((b) => b.dataset.point), answer: row.text });
          const said = JSON.parse(await one.prompt(given, { responseConstraint: shape(row.ticks.length) }));
          if (Array.isArray(said.points) && said.points.length === row.ticks.length) {
            show(row, said, t("This computer's AI"));
            done += 1;
          }
        } catch {
          // An answer too long for it, or words that are not what was asked: the ticks stay as they were.
        } finally {
          one.destroy();
        }
      }
      if (done) saw("model-used");
      say(done ? t("{n} of {of} checked on this computer. It is a small model: read its ticks again.", { n: done, of: written.length }) : t("This computer's AI could not check them. The ticks are as they were."));
    } catch {
      say(t("This computer's AI could not start. The ticks are as they were."));
    }
    session?.destroy();
    busy(false);
  };

  const byClaude = async () => {
    busy(true);
    say(t("Claude is reading your answers…"));
    try {
      const answer = await fetch(check.dataset.post, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ course: document.querySelector('[data-mock-ticks] [name="course"]').value, answers: Object.fromEntries(written.map((r) => [r.id, r.text])) }),
      });
      const said = await answer.json();
      if (!answer.ok) throw new Error(said.message || "");
      for (const row of written) if (said.answers[row.id]) show(row, said.answers[row.id], "Claude");
      say(t("Checked. Claude can be wrong: the last word is yours."));
      claude.remove();
      saw("claude-used");
    } catch (error) {
      say("");
      toast(error.message || t("That did not work. Try again."), { bad: true });
    }
    busy(false);
  };

  if (written.length) {
    claude?.addEventListener("click", byClaude);
    check.hidden = !claude;
    const looked = "LanguageModel" in window ? ready() : Promise.resolve(false);
    looked.then((can) => {
      saw(can ? "model" : "no-model");
      if (!can) return;
      here.hidden = false;
      check.querySelector("[data-mock-here-hint]").hidden = false;
      check.hidden = false;
      here.addEventListener("click", inside);
    });
  }
}
