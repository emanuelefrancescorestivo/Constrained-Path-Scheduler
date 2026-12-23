// D313: over the holidays What's new opens on a box. The lid off, what was inside comes out and
// says what it is; the box goes back to being a box.
for (const gift of document.querySelectorAll("[data-gift]")) {
  const band = gift.closest(".is-wrapped");
  gift.addEventListener("click", () => {
    band.classList.remove("is-wrapped");
    gift.disabled = true;
    if (navigator.vibrate) navigator.vibrate([12, 40, 24]);
    band.querySelector("[data-gift-say]").hidden = true;
    band.querySelector("[data-gift-open]").hidden = false;
    confetti(gift);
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
