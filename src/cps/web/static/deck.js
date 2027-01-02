// The card of the day (DECISIONS.md D425): it leans under the finger, and its light with it; a round played on it
// says where the card went; a blank page has its three minutes. Turning it is a form (ui.js) and the sheet's.

// A card leans towards the finger or the mouse, as one held by its middle does.
const still = matchMedia("(prefers-reduced-motion: reduce)");
function lean({ target, clientX, clientY }) {
  const card = target.closest?.("[data-tilt]");
  if (!card || still.matches) return;
  const box = card.getBoundingClientRect();
  const [x, y] = [(clientX - box.left) / box.width - 0.5, (clientY - box.top) / box.height - 0.5];
  card.classList.add("is-held");
  for (const [name, value] of [["--lean-x", `${(-y * 16).toFixed(1)}deg`], ["--lean-y", `${(x * 20).toFixed(1)}deg`], ["--light", `${(x * 100 + 50).toFixed(0)}%`]]) {
    card.style.setProperty(name, value);
  }
  if (card.dataset.held) return;
  card.dataset.held = "1";
  const leave = () => {
    delete card.dataset.held;
    card.classList.remove("is-held");
    for (const name of ["--lean-x", "--lean-y", "--light"]) card.style.removeProperty(name);
  };
  card.addEventListener("pointerleave", leave, { once: true });
  card.addEventListener("pointercancel", leave, { once: true });
}
document.addEventListener("pointermove", lean, { passive: true });

// The round is over and the server has it: the card, and its place in the month.
document.addEventListener("cps:played", ({ detail: { result, again } }) => {
  const won = document.querySelector("[data-card-won]");
  const failed = document.querySelector("[data-card-failed]");
  if (!won) return;
  failed.hidden = Boolean(result);
  if (!result) {
    failed.querySelector("[data-card-again]").onclick = again;
    return;
  }
  if (!result.card) return; // taken already, on another device
  const { count, of, month, gold } = result.card;
  const said = won.querySelector("[data-card-count]");
  said.textContent = said.dataset.words.replace("{n}", count).replace("{of}", of).replace("{month}", month);
  [...won.querySelectorAll(".dk-pips i")].forEach((pip, i) => pip.classList.toggle("is-on", i < count || (i === of && count >= of)));
  won.querySelector(".dk-pips").children[count - 1]?.classList.add("is-new");
  won.querySelector("[data-card-gold]").hidden = !gold;
  won.classList.toggle("is-gold", gold);
  won.hidden = false;
});

// A blank page: the minutes start at the first key, or the first tap on it, and what was written is not sent.
const blank = document.querySelector("[data-blank]");
if (blank) {
  const whole = Number(blank.dataset.blank) * 1000;
  const page = blank.querySelector("[data-blank-page]");
  const left = blank.querySelector("[data-blank-left]");
  const ring = blank.querySelector("[data-blank-ring]");
  const after = document.querySelector("[data-blank-after]");
  let end = 0;
  const show = (ms) => {
    const s = Math.ceil(ms / 1000);
    left.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    ring.style.strokeDashoffset = String(100 * (1 - ms / whole));
  };
  const tick = () => {
    const ms = Math.max(0, end - Date.now());
    show(ms);
    if (ms && !after.open) return void setTimeout(tick, 250);
    blank.classList.add("is-over");
    if (!ms) after.querySelector("summary").focus({ preventScroll: false });
  };
  const begin = () => {
    if (end) return;
    end = Date.now() + whole;
    blank.classList.add("is-going");
    tick();
  };
  page.addEventListener("focus", begin);
  page.addEventListener("input", begin);
  after.addEventListener("toggle", () => {
    if (!after.open) return;
    page.readOnly = true; // what was remembered stays as it was, beside what there was
    after.scrollIntoView({ block: "start", behavior: still.matches ? "auto" : "smooth" });
  });
}
