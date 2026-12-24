// D309: the neuron that fades until it is tapped, and fires for longer each time. How long it
// takes to fade here grows with the days the memory model gives; the words are the page's.
const FADES = [3200, 4600, 6400, 9000, 0]; // milliseconds; the last stays lit
const STRIP = [0, 1, 2, 3, 4, 6]; // web/firing.py's pictures: how many of its arms are in ink in each
for (const fire of document.querySelectorAll("[data-fire]")) {
  const button = fire.querySelector("[data-fire-tap]");
  const cell = button.querySelector(".nrn");
  const says = [...fire.querySelectorAll("[data-fire-say]")];
  const bar = fire.querySelector("[data-fire-bar]"); // how much of it is left (D314)
  const last = says.length - 1;
  let at = 0;
  let lit = 1;
  let fading = [];
  const fade = () => {
    for (const going of fading) going.cancel();
    fading = [];
    const still = document.documentElement.dataset.motion === "reduce" || matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (still || !FADES[at] || !button.animate) return;
    fading.push(
      button.firstElementChild.animate(
        [{ opacity: 1, filter: "none" }, { opacity: 0.28, filter: "grayscale(0.9)" }],
        { duration: FADES[at], easing: "ease-in", fill: "forwards" },
      ),
    );
    if (bar) fading.push(bar.animate([{ transform: "none" }, { transform: "scaleX(0.12)" }], { duration: FADES[at], easing: "ease-in", fill: "forwards" }));
  };
  button.addEventListener("click", () => {
    if (at === last) return;
    at += 1;
    if (navigator.vibrate) navigator.vibrate(12);
    // An arm more at each tap, all of them at the last: the ink runs out along it from the body (D330, style.css).
    const next = at === last ? 6 : at + 1;
    cell.style.setProperty("--was", STRIP.indexOf(lit));
    cell.classList.replace(`nrn-${lit}`, `nrn-${next}`);
    lit = next;
    says.forEach((words, i) => (words.hidden = i !== at));
    fire.dataset.at = String(at);
    fire.classList.remove("is-firing");
    void fire.offsetWidth; // the burst again, from its start
    fire.classList.add("is-firing");
    if (at === last) button.disabled = true;
    fade();
  });
  // It starts to fade once it is seen.
  if ("IntersectionObserver" in window) {
    const seen = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) {
        seen.disconnect();
        if (at === 0) fade();
      }
    }, { threshold: 0.6 });
    seen.observe(button);
  }
}
