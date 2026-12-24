// The places of a focus session on What's new (DECISIONS.md D326): the one chosen moves in its window, painted
// as the session's own page paints it (places.js), its sound is heard at a tap (sound.js), and the slider
// goes through a session, for what happens in it. Fetched only as the window comes near; it stands still
// when out of sight, when motion is reduced, and once nobody touches the page (D93) unless it is heard.
const show = document.querySelector("[data-window]");
const root = document.documentElement;
const reduced = matchMedia("(prefers-reduced-motion: reduce)");

async function open() {
  const [{ stage }, sound] = await Promise.all([import("./places.js"), import("./sound.js")]);
  const [canvas, listen, stay, say] = ["canvas", "[data-listen]", "[data-stay]", "[data-stay-say]"].map((s) => show.querySelector(s));
  const picks = [...show.querySelectorAll("[data-pick]")];
  let chosen = picks.find((pick) => pick.getAttribute("aria-pressed") === "true");
  let inSight = true;
  let heard = false;
  const still = () => reduced.matches || root.dataset.motion === "reduce";
  const place = stage(canvas, () => ({ p: stay.value / 100, still: !inSight || still() || ("rest" in root.dataset && !heard) }));

  const tell = () => {
    const share = stay.value / 100;
    say.textContent = JSON.parse(chosen.dataset.passes)[share > 0.96 ? 3 : share > 0.63 ? 2 : share > 0.3 ? 1 : 0];
  };
  const hear = (on) => {
    heard = on;
    listen.classList.toggle("is-on", on);
    [...listen.querySelectorAll("span")].forEach((word, i) => { word.hidden = on === (i === 0); });
    if (on) sound.hear([chosen.dataset.sound]);
    else sound.hush();
  };
  listen.hidden = !sound.able;
  listen.addEventListener("click", () => hear(!heard));
  stay.addEventListener("input", tell);
  for (const pick of picks) {
    pick.addEventListener("click", () => {
      chosen = pick;
      for (const one of picks) one.setAttribute("aria-pressed", String(one === pick));
      place.show(pick.dataset.pick);
      tell();
      if (heard) hear(true);
    });
  }
  tell();
  show.classList.add("is-alive");
  // Heard while it is seen: nothing goes on playing further down the page, nor behind another app.
  new IntersectionObserver(([seen]) => {
    inSight = seen.isIntersecting;
    if (!inSight && heard) hear(false);
  }).observe(show);
  document.addEventListener("visibilitychange", () => document.hidden && heard && hear(false));
}

if (show) {
  const near = new IntersectionObserver(([seen]) => {
    if (!seen.isIntersecting) return;
    near.disconnect();
    open().catch(() => {}); // offline: its postcard stays
  }, { rootMargin: "600px" });
  near.observe(show);
}
