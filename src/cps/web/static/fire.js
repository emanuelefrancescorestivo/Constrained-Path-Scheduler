// D309: the neuron that fades until it is tapped, and fires for longer each time. How long it
// takes to fade here grows with the days the memory model gives; the words are the page's.
const FADES = [3200, 4600, 6400, 9000, 0]; // milliseconds; the last stays lit
const LIT_FIRST = [1, 4, 2, 5, 0, 3]; // web/firing.py's order: a branch more at each tap
for (const fire of document.querySelectorAll("[data-fire]")) {
  const button = fire.querySelector("[data-fire-tap]");
  const arms = fire.querySelectorAll(".nrn-arm");
  const says = [...fire.querySelectorAll("[data-fire-say]")];
  const last = says.length - 1;
  let at = 0;
  let fading = null;
  const fade = () => {
    fading?.cancel();
    const still = document.documentElement.dataset.motion === "reduce" || matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (still || !FADES[at] || !button.animate) return;
    fading = button.firstElementChild.animate(
      [{ opacity: 1, filter: "none" }, { opacity: 0.28, filter: "grayscale(0.9)" }],
      { duration: FADES[at], easing: "ease-in", fill: "forwards" },
    );
  };
  button.addEventListener("click", () => {
    if (at === last) return;
    at += 1;
    if (navigator.vibrate) navigator.vibrate(12);
    LIT_FIRST.slice(0, at === last ? 6 : at + 1).forEach((i) => arms[i]?.classList.add("on"));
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
  // D313: over the holidays the neuron comes in a box. The lid off, the box goes back to being a
  // box and the neuron is what is tapped.
  const gift = fire.querySelector("[data-gift]");
  gift?.addEventListener("click", () => {
    fire.classList.remove("is-wrapped");
    gift.disabled = true;
    if (navigator.vibrate) navigator.vibrate([12, 40, 24]);
    fire.querySelector("[data-gift-say]").hidden = true;
    says[0].hidden = false;
    confetti(gift);
    button.focus({ preventScroll: true });
    if (at === 0) setTimeout(fade, 900);
  });
}

/** Paper bits thrown up from the box, once, and taken away; none where motion is reduced. */
function confetti(gift) {
  const still = document.documentElement.dataset.motion === "reduce" || matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (still || !gift.animate) return;
  for (let i = 0; i < 26; i++) {
    const bit = document.createElement("i");
    bit.className = `gift-bit gift-bit-${i % 4}`;
    gift.append(bit);
    const x = (Math.random() - 0.5) * 320;
    const up = -120 - Math.random() * 170;
    const turn = (Math.random() - 0.5) * 900;
    bit
      .animate(
        [
          { transform: "translate(0, 0) rotate(0)", opacity: 1 },
          { transform: `translate(${x * 0.7}px, ${up}px) rotate(${turn * 0.6}deg)`, opacity: 1, offset: 0.4, easing: "ease-in" },
          { transform: `translate(${x}px, ${up + 330}px) rotate(${turn}deg)`, opacity: 0 },
        ],
        { duration: 1500 + Math.random() * 900, easing: "ease-out" },
      )
      .finished.finally(() => bit.remove());
  }
}
