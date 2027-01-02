// D346: on a phone the courses, and a course's weeks, are a row to slide: the chosen one in the middle.
for (const row of document.querySelectorAll(".course-chips")) {
  const on = row.querySelector('[aria-current="page"]');
  if (on) row.scrollLeft = on.offsetLeft - row.offsetLeft - (row.clientWidth - on.offsetWidth) / 2;
}

// AUDIT 307: a wrong answer is read under its question, with its "why" (D292, D360), so on a phone the button to
// go on was below the screen, or under the floating bar: it comes above it, and the next question stands where
// this one did.
function goOn(next, card, then) {
  const from = scrollY;
  next.onclick = () => {
    next.remove();
    then();
    scrollTo({ top: from, behavior: "instant" });
  };
  card.append(next);
  next.focus({ preventScroll: true });
  next.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

// D360: what a game is played on, a native list: chosen, the page goes there.
for (const list of document.querySelectorAll("select[data-go]")) {
  list.addEventListener("change", () => list.form.requestSubmit());
}

// D360: a lecture's questions are written by the model when somebody first plays on it. Asked for here, once
// the page is on screen, not by the page itself, which may be fetched ahead; then followed. They open the round
// in the game's place.
const lecture = document.querySelector("[data-write]");
if (lecture) followWriting(lecture);

async function followWriting(box) {
  const { write, writing, course, lecture: key } = box.dataset;
  const show = (part, on) => {
    const said = box.querySelector(`[data-write-${part}]`);
    if (said) said.hidden = !on;
  };
  const seen = () =>
    document.visibilityState === "visible"
      ? Promise.resolve()
      : new Promise((go) => document.addEventListener("visibilitychange", go, { once: true }));
  const asked = async (address, options) => {
    try {
      const answer = await fetch(address, { cache: "no-store", ...options });
      return answer.ok ? await answer.json() : null;
    } catch {
      return null; // offline for a moment
    }
  };
  await seen();
  let now = await asked(write, { method: "POST", body: new URLSearchParams({ course, lecture: key }) });
  while (!now || now.going) {
    await new Promise((go) => setTimeout(go, 3000));
    await seen();
    now = (await asked(`${writing}?lecture=${key}`)) || { going: true };
  }
  show("going", false);
  if (!now.there) show("failed", true);
  else location.reload();
}

// D308, AUDIT 250: the figures being cut out of the lectures: the page says how far, and becomes the game
// once there is a round to play.
const looking = document.querySelector("[data-looking]");
if (looking) {
  const timer = setInterval(async () => {
    if (document.hidden) return;
    let now;
    try {
      const answer = await fetch(looking.dataset.looking, { cache: "no-store" });
      if (!answer.ok) return;
      now = await answer.json();
    } catch {
      return; // offline for a moment: asked again
    }
    looking.querySelector("[data-looking-said]").textContent = now.said;
    // D327: with lectures already there to choose from, the list is not moved under a finger until all are.
    if (!now.going || (now.ready && !("lookingMore" in looking.dataset))) {
      clearInterval(timer);
      location.reload();
    }
  }, 3000);
}

// Seconds as the page's language writes them: "11.7" in English, "11,7" in Italian (AUDIT 286).
const inTenths = new Intl.NumberFormat(document.documentElement.lang || "en", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
const tenths = (seconds) => inTenths.format(Number(seconds));

// D257: Match, the first mini-game. Tap a question, then its answer (or the other way round); a right
// pair leaves the board, a wrong one shakes and adds the penalty to the score. The clock starts at
// the first tap. At the end the round is sent to the server, which keeps the best score; the words
// shown are the page's own, so the script needs no translations.
const board = document.querySelector("[data-match]");
if (board) {
  const clock = board.querySelector("[data-match-time]");
  const missed = board.querySelector("[data-match-mistakes]");
  const total = Number(board.dataset.pairs);
  const penalty = Number(board.dataset.penalty);
  let start = 0;
  let timer = 0;
  let mistakes = 0;
  let paired = 0;
  let picked = null;
  const elapsed = () => (performance.now() - start) / 1000;
  const tick = () => {
    clock.textContent = tenths(elapsed());
  };

  async function finish() {
    const seconds = elapsed();
    clearInterval(timer);
    clock.textContent = tenths(seconds);
    board.querySelector(".match-grid").hidden = true; // the pairs gone, the score in their place
    const end = board.querySelector("[data-match-end]");
    end.querySelector("[data-match-score]").textContent = tenths(seconds + mistakes * penalty);
    end.hidden = false;
    end.scrollIntoView({ block: "nearest", behavior: "smooth" });
    try {
      const answer = await fetch(board.dataset.post, {
        method: "POST",
        body: new URLSearchParams({
          course: board.dataset.course,
          seconds: seconds.toFixed(2),
          mistakes: String(mistakes),
          pairs: String(total),
        }),
      });
      if (!answer.ok) return;
      const result = await answer.json();
      if (result.new_best) {
        end.querySelector("[data-match-new]").hidden = false;
      } else {
        end.querySelector("[data-match-best]").textContent = tenths(result.best);
        end.querySelector("[data-match-before]").hidden = false;
      }
    } catch {
      // The round still shows its score; only the best is not kept.
    }
  }

  for (const tile of board.querySelectorAll(".match-tile")) {
    tile.addEventListener("click", () => {
      if (tile.disabled) return;
      if (!start) {
        start = performance.now();
        timer = setInterval(tick, 100);
      }
      if (!picked || picked.dataset.side === tile.dataset.side) {
        if (picked) picked.classList.remove("is-picked");
        picked = picked === tile ? null : tile;
        if (picked) picked.classList.add("is-picked");
        return;
      }
      const other = picked;
      picked = null;
      other.classList.remove("is-picked");
      if (other.dataset.pair === tile.dataset.pair) {
        for (const t of [other, tile]) {
          t.disabled = true;
          t.classList.add("is-done");
        }
        paired += 1;
        if (paired === total) finish();
      } else {
        mistakes += 1;
        missed.textContent = String(mistakes);
        for (const t of [other, tile]) {
          t.classList.remove("is-wrong");
          void t.offsetWidth; // restart the shake
          t.classList.add("is-wrong");
        }
      }
    });
  }
}

// D261: True or false. One statement at a time; a right answer turns the card green and counts the
// run, a wrong one shakes it and shows the true answer until Next (D292: it went on before it was
// read), the clock stopped meanwhile. The clock runs from the first statement shown to the last answer;
// the round goes to the server, which keeps the best.
const truth = document.querySelector("[data-truth]");
if (truth) {
  const cards = [...truth.querySelectorAll("[data-statement]")];
  const progress = truth.querySelector("[data-truth-progress]");
  const rightBox = truth.querySelector("[data-truth-right]");
  const combo = truth.querySelector("[data-truth-combo]");
  const buttons = truth.querySelector("[data-truth-buttons]");
  const start = performance.now();
  let at = 0;
  let right = 0;
  let run = 0;
  let waiting = false;
  let stopped = 0;
  const wrong = []; // back first in the next round (D292)
  const next = document.createElement("button");
  next.type = "button";
  next.className = "btn btn-primary btn-block quiz-next";
  next.textContent = truth.dataset.next || "Next";

  async function finish() {
    const seconds = (performance.now() - start - stopped) / 1000;
    buttons.hidden = true;
    cards.forEach((c) => (c.hidden = true));
    const end = truth.querySelector("[data-truth-end]");
    end.querySelector("[data-truth-score]").textContent = String(right);
    end.querySelector("[data-truth-time]").textContent = `${tenths(seconds)} s`;
    end.hidden = false;
    try {
      const answer = await fetch(truth.dataset.post, {
        method: "POST",
        body: new URLSearchParams({
          course: truth.dataset.course,
          right: String(right),
          rounds: String(cards.length),
          seconds: seconds.toFixed(2),
          missed: wrong.join(","),
        }),
      });
      if (!answer.ok) return;
      const result = await answer.json();
      if (result.new_best) {
        end.querySelector("[data-truth-new]").hidden = false;
      } else {
        end.querySelector("[data-truth-best]").textContent =
          `${result.best.right}/${result.best.of || 10} · ${tenths(result.best.time)} s`;
        end.querySelector("[data-truth-before]").hidden = false;
      }
    } catch {
      // The round still shows; only the best is not kept.
    }
  }

  function answer(said) {
    if (waiting || at >= cards.length) return;
    const card = cards[at];
    const good = (card.dataset.true === "1") === said;
    waiting = true;
    if (good) {
      right += 1;
      run += 1;
      card.classList.add("is-right");
    } else {
      run = 0;
      wrong.push(card.dataset.key || "");
      card.classList.add("is-wrong");
      card.querySelector(".truth-answer").hidden = false;
    }
    rightBox.textContent = String(right);
    progress.value = at + 1;
    combo.hidden = run < 2;
    combo.classList.toggle("is-milestone", run > 0 && run % 5 === 0);
    combo.querySelector("span").textContent = truth.dataset.row.replace("{n}", String(run));
    try {
      if (navigator.vibrate) navigator.vibrate(good ? 12 : [18, 40, 18]);
    } catch {
      // No buzz; the game goes on.
    }
    const advance = () => {
      card.hidden = true;
      at += 1;
      waiting = false;
      if (at < cards.length) cards[at].hidden = false;
      else finish();
    };
    if (good) {
      setTimeout(advance, 350);
      return;
    }
    const halted = performance.now();
    buttons.hidden = true; // True and False wait under the Next that takes their place
    goOn(next, card, () => {
      stopped += performance.now() - halted;
      buttons.hidden = false;
      advance();
    });
  }

  buttons.addEventListener("click", (event) => {
    const button = event.target.closest("[data-answer]");
    if (button) answer(button.dataset.answer === "1");
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "ArrowLeft") answer(false);
    if (event.key === "ArrowRight") answer(true);
  });
}

// D264: Quiz and Mix. Each round is a card whose buttons know whether they are right (data-right): a
// quiz question's four answers, or a statement's True and False. A right pick turns the card green; a
// wrong one marks the pick and shows the right answer and why. D292 (the owner: "after you answer wrong
// you don't have time to see the correction"): a wrong one waits for Next, the clock stopped meanwhile;
// at the end, what was missed, with its answer, and those questions come first in the next round.
// D423: an answer is given as known, or by its "?" as a guess; a wrong one that was sure comes back in a week.
const quiz = document.querySelector("[data-quiz]");
if (quiz) {
  const rounds = [...quiz.querySelectorAll("[data-round]")];
  const progress = quiz.querySelector("[data-quiz-progress]");
  const rightBox = quiz.querySelector("[data-quiz-right]");
  const combo = quiz.querySelector("[data-quiz-combo]");
  const start = performance.now();
  let at = 0;
  let right = 0;
  let run = 0;
  let waiting = false;
  let stopped = 0; // ms the clock stood while a correction was read
  const missed = [];
  const picks = []; // D379: the place of each answer chosen, for the server to judge
  const said = []; // D423: each question, whether its answer was sure, and right
  let guessed = "guessed" in quiz.dataset; // until the "?" is used once, a tap says nothing of how sure
  const next = document.createElement("button");
  next.type = "button";
  next.className = "btn btn-primary btn-block quiz-next";
  next.textContent = quiz.dataset.next || "Next";

  function advance() {
    const card = rounds[at];
    card.hidden = true;
    at += 1;
    waiting = false;
    if (at < rounds.length) {
      rounds[at].hidden = false;
      refit(rounds[at]);
      const input = quiz.dataset.mode === "type" && rounds[at].querySelector(".gap-type input");
      if (input) input.focus({ preventScroll: true });
    } else finish();
  }

  // A copy of what a card shows, without the size it was made to fit there.
  function copyOf(node) {
    const copy = document.createDocumentFragment();
    copy.append(...[...node.childNodes].map((n) => n.cloneNode(true)));
    copy.querySelectorAll("[style]").forEach((n) => n.removeAttribute("style"));
    return copy;
  }

  function showMissed() {
    const box = quiz.querySelector("[data-quiz-missed]");
    if (!box || !missed.length) return;
    const list = box.querySelector("[data-quiz-missed-list]");
    const listed = new Set();
    for (const card of missed) {
      const front = card.querySelector(".flash-front");
      const said = card.querySelector(".truth-shown, .gap-formula");
      // D345: the same question on another drawing is another question.
      const own = card.classList.contains("draw-card") ? rounds.indexOf(card) : "";
      const once = (front ? front.textContent : "") + "|" + (said ? said.textContent : "") + own;
      if (listed.has(once)) continue; // a short deck asks one twice: listed once
      listed.add(once);
      const item = document.createElement("li");
      const shown = card.querySelector(".truth-shown, .gap-formula");
      const drawing = card.querySelector(".draw");
      const good = card.querySelector(".gap") || "tap" in card.dataset ? [] : [...card.querySelectorAll('[data-pick][data-right="1"]')];
      const why = card.querySelector(".truth-answer");
      const q = document.createElement("b");
      if (front) q.append(copyOf(front));
      item.append(q);
      if (shown) {
        const said = document.createElement("span");
        said.className = "muted";
        said.append(copyOf(shown));
        item.append(said);
      }
      if (drawing) {
        // The drawing the question is on, where to tap in green, and no longer to be tapped (D345).
        const kept = drawing.cloneNode(true);
        kept.querySelectorAll(".spot").forEach((s) => ["role", "tabindex", "data-pick"].forEach((n) => s.removeAttribute(n)));
        kept.querySelectorAll(".is-picked-wrong").forEach((s) => s.classList.remove("is-picked-wrong"));
        item.append(kept);
      }
      for (const g of good) {
        const a = document.createElement("span");
        a.className = "quiz-missed-right";
        a.append(copyOf(g));
        item.append(a);
      }
      if (why) {
        const w = document.createElement("span");
        w.className = "muted";
        w.append(copyOf(why));
        item.append(w);
      }
      list.append(item);
    }
    box.hidden = false;
  }

  // D379, D380: a round with the class is judged and kept by the server, once; then its page says how it went.
  async function send(seconds) {
    const wait = quiz.querySelector("[data-with-class-end]");
    const failed = quiz.querySelector("[data-with-class-failed]");
    combo.hidden = true;
    failed.hidden = true;
    wait.hidden = false;
    try {
      const body = { round: quiz.dataset.withClass, picks: picks.join(","), seconds: seconds.toFixed(1) };
      const answer = await fetch(quiz.dataset.post, { method: "POST", body: new URLSearchParams(body) });
      if (!answer.ok) throw new Error(String(answer.status));
      location.reload(); // how it went; or the questions as they are now, had they changed
    } catch {
      wait.hidden = true;
      failed.hidden = false;
      failed.querySelector("[data-with-class-again]").onclick = () => send(seconds);
    }
  }

  async function finish() {
    const seconds = (performance.now() - start - stopped) / 1000;
    if (quiz.dataset.withClass) return void send(seconds);
    const end = quiz.querySelector("[data-quiz-end]");
    showMissed();
    end.querySelector("[data-quiz-score]").textContent = String(right);
    const clock = end.querySelector("[data-quiz-time]"); // none where nobody is timed (D425)
    if (clock) clock.textContent = `${tenths(seconds)} s`;
    end.hidden = false;
    combo.hidden = true;
    await keep(end, seconds);
  }

  // The round, kept by the server; what it says of it is shown, and told to who else shows it (deck.js, D425).
  async function keep(end, seconds) {
    const told = (result) => quiz.dispatchEvent(new CustomEvent("cps:played", { bubbles: true, detail: { result, again: () => keep(end, seconds) } }));
    try {
      const answer = await fetch(quiz.dataset.post, {
        method: "POST",
        body: new URLSearchParams({
          kind: quiz.dataset.kind,
          course: quiz.dataset.course,
          right: String(right),
          rounds: String(rounds.length),
          seconds: seconds.toFixed(2),
          missed: missed.map((card) => card.dataset.key || "").filter(Boolean).join(","),
          said: said.join(","),
        }),
      });
      if (!answer.ok) return void told(null);
      const result = await answer.json();
      told(result);
      const box = end.querySelector("[data-quiz-said]");
      if (box && result.said && result.said.length) {
        box.replaceChildren(...result.said.map((words) => Object.assign(document.createElement("p"), { textContent: words })));
        box.hidden = false;
      }
      if (!result.best) return; // a round with no best of its own
      if (result.new_best) {
        end.querySelector("[data-quiz-new]").hidden = false;
      } else {
        end.querySelector("[data-quiz-best]").textContent =
          `${result.best.right}/${result.best.of || 10} · ${tenths(result.best.time)} s`;
        end.querySelector("[data-quiz-before]").hidden = false;
      }
    } catch {
      told(null); // the round still shows; only the best is not kept
    }
  }

  function pick(button, sure = true) {
    if (waiting || at >= rounds.length) return;
    const card = rounds[at];
    if (!card.contains(button)) return;
    const good = button.dataset.right === "1";
    picks.push([...card.querySelectorAll("[data-pick]")].indexOf(button));
    if (card.querySelector("[data-maybe]")) {
      if (!sure) guessed = true;
      said.push(`${card.dataset.key}.${sure ? 1 : 0}${good ? 1 : 0}`);
      if (sure && guessed && !good) {
        const returns = Object.assign(document.createElement("p"), { className: "quiz-again", textContent: quiz.dataset.returns });
        card.append(returns);
      }
    }
    fill(card, button);
    settle(card, good, button);
  }

  // D307: what was chosen or typed, in the formula's gap.
  function fill(card, from) {
    const blank = card.querySelector("[data-blank]"); // D360: a piece of a sentence, in words
    if (blank) {
      blank.replaceChildren(...[...from.childNodes].map((n) => n.cloneNode(true)));
      blank.querySelectorAll("[style]").forEach((n) => n.removeAttribute("style"));
      blank.classList.add("is-filled");
      return;
    }
    const gap = card.querySelector(".gap");
    const drawn = from.querySelector("math");
    if (!gap || !drawn) return;
    gap.replaceChildren(...[...drawn.childNodes].map((n) => n.cloneNode(true)));
    gap.classList.add("is-filled");
    refit(card);
  }
  const refit = (card) => card.dispatchEvent(new CustomEvent("cps:refit", { bubbles: true }));

  // An answer given, by a button or typed (`button` absent): counted, shown, and the round goes on.
  function settle(card, good, button) {
    waiting = true;
    card.querySelectorAll("[data-pick], [data-maybe], .gap-type :is(input, button)").forEach((b) => (b.disabled = true));
    if (good) {
      right += 1;
      run += 1;
      card.classList.add("is-right");
      if (button) button.classList.add("is-picked-right");
    } else {
      run = 0;
      card.classList.add("is-wrong");
      if (button) button.classList.add("is-picked-wrong");
      card.querySelectorAll('[data-right="1"]').forEach((b) => {
        b.classList.add("is-picked-right");
        fill(card, b); // the formula as it is, to be read before Next
      });
      const shown = card.querySelector(button ? ".truth-answer" : "[data-gap-verdict]");
      if (shown) shown.hidden = false;
    }
    rightBox.textContent = String(right);
    progress.value = at + 1;
    combo.hidden = run < 2;
    combo.classList.toggle("is-milestone", run > 0 && run % 5 === 0);
    combo.querySelector("span").textContent = quiz.dataset.row.replace("{n}", String(run));
    try {
      if (navigator.vibrate) navigator.vibrate(good ? 12 : [18, 40, 18]);
    } catch {
      // No buzz; the game goes on.
    }
    if (good) {
      // The whole formula, seen once; a drawing, where the answer is and what shows with it (D345).
      setTimeout(advance, card.querySelector(".gap, .draw") ? (card.querySelector(".after") ? 1500 : 900) : 400);
      return;
    }
    missed.push(card);
    const mine = card.querySelector("[data-gap-mine]");
    if (mine && !button) {
      // D307: the check knows the usual ways to write a piece, not every one: the student has the last word.
      mine.hidden = false;
      mine.onclick = () => {
        missed.splice(missed.indexOf(card), 1);
        right += 1;
        rightBox.textContent = String(right);
        card.classList.replace("is-wrong", "is-right");
        next.click();
      };
    }
    const halted = performance.now();
    goOn(next, card, () => {
      stopped += performance.now() - halted;
      advance();
    });
  }

  quiz.addEventListener("click", (event) => {
    const button = event.target.closest("[data-pick], [data-maybe]");
    if (!button) return;
    if ("pick" in button.dataset) return void pick(button);
    button.classList.add("is-said");
    pick(button.previousElementSibling, false);
  });
  document.addEventListener("keydown", (event) => {
    const card = rounds[at];
    if (!card || waiting || event.target.closest("input")) return;
    const buttons = [...card.querySelectorAll("[data-pick]")];
    const spot = event.target.closest(".spot");
    if (spot && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault(); // a place in a drawing is no button of the browser's (D345)
      pick(spot);
      return;
    }
    if (quiz.dataset.mode === "type" && card.querySelector(".gap-type")) return;
    // The digits answer; "?" before one says it is a guess (D423).
    if (event.key === "?" && card.querySelector("[data-maybe]")) quiz.classList.toggle("is-guessing");
    const n = Number(event.key);
    if (!(n >= 1 && n <= buttons.length)) return;
    const maybe = quiz.classList.contains("is-guessing") && buttons[n - 1].nextElementSibling;
    quiz.classList.remove("is-guessing");
    if (maybe) maybe.click();
    else pick(buttons[n - 1]); // a place in a drawing has no click of its own
  });

  // D308: a figure that asks nothing (a logo, half a table) is left out: the round goes on as if it
  // had not been asked, and it does not come back.
  quiz.addEventListener("click", async (event) => {
    const flag = event.target.closest("[data-fig-flag]");
    if (!flag) return;
    flag.disabled = true;
    const card = flag.closest("[data-round]");
    try {
      await fetch(quiz.dataset.flag, { method: "POST", body: new URLSearchParams({ figure: flag.dataset.figFlag }) });
    } catch {
      // Not sent: it may come back another day.
    }
    if (card === rounds[at] && !waiting) advance();
  });

  // D307: Fill the gap, typed. The keys write LaTeX where the cursor is; what is typed shows typeset in
  // the gap a moment later; "Check" (or Enter) asks the server whether it is the missing piece.
  if ("gap" in quiz.dataset) wireGap();

  async function wireGap() {
    const { write } = await import("./cardedit.js");
    const modes = document.querySelector("[data-gap-modes]");
    const kept = "cps.gap-mode"; // this browser's habit, nothing more
    const show = (mode, focus) => {
      quiz.dataset.mode = mode;
      modes.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
      const input = rounds[at] && rounds[at].querySelector(".gap-type input");
      if (focus && mode === "type" && input) input.focus({ preventScroll: true });
    };
    modes.hidden = false;
    refit(rounds[0]);
    modes.addEventListener("click", (event) => {
      const button = event.target.closest("[data-mode]");
      if (!button) return;
      show(button.dataset.mode, true);
      try {
        localStorage.setItem(kept, button.dataset.mode);
      } catch {
        // Not kept; the choice holds for this round.
      }
    });
    try {
      if (localStorage.getItem(kept) === "type") show("type", false);
    } catch {
      // Nothing kept.
    }
    for (const card of rounds) {
      const form = card.querySelector("[data-gap-type]");
      if (!form) continue; // a definition's word is chosen, not typed (D345)
      const input = form.querySelector("input");
      const empty = card.querySelector(".gap").innerHTML;
      const ask = async (text) => {
        const answer = await fetch(quiz.dataset.check, {
          method: "POST",
          body: new URLSearchParams({ piece: card.dataset.piece, text }),
        });
        return answer.ok ? answer.json() : null;
      };
      const put = (html) => {
        const drawn = document.createElement("span");
        drawn.innerHTML = html; // the server's own markup: MathML, the words escaped
        if (drawn.querySelector("math")) fill(card, drawn);
      };
      let timer = 0;
      let asked = 0;
      input.addEventListener("input", () => {
        clearTimeout(timer);
        const mine = ++asked;
        timer = setTimeout(async () => {
          if (!input.value.trim()) {
            card.querySelector(".gap").innerHTML = empty;
            card.querySelector(".gap").classList.remove("is-filled");
            refit(card);
            return;
          }
          const said = await ask(input.value).catch(() => null);
          if (said && mine === asked && !input.disabled) put(said.html);
        }, 300);
      });
      const keys = form.querySelector("[data-math-keys]");
      keys.addEventListener("pointerdown", (event) => {
        if (event.target.closest(".math-key")) event.preventDefault(); // the phone's keyboard stays up
      });
      keys.addEventListener("click", (event) => {
        const key = event.target.closest(".math-key");
        if (key && !input.disabled) write(input, key.dataset.insert, true);
      });
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (waiting || !input.value.trim()) return;
        clearTimeout(timer);
        asked += 1;
        const said = await ask(input.value).catch(() => null);
        if (!said || waiting) return; // offline: the answer can be given again
        put(said.html);
        settle(card, said.right, null);
      });
    }
  }
}
