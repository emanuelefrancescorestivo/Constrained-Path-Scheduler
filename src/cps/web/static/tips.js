// The study tips as stories (DECISIONS.md D404). The row scrolls and stops on a tip by itself, and a tip has an address
// of its own; what is here is the arrows, the keys, the bars at the top that say where one is, and the two drawings that
// take their places as their tip arrives. Without it every tip is there, one beside the other.
const reel = document.querySelector(".tip-reel");
if (reel) {
  const root = document.documentElement;
  const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches || root.dataset.motion === "reduce";
  const tips = [...reel.children];
  const dots = [...document.querySelectorAll(".tip-dots a")];
  const [back, on] = document.querySelectorAll(".tip-go");
  let here = -1;

  const go = (i) => {
    const tip = tips[Math.max(0, Math.min(tips.length - 1, i))];
    reel.scrollTo({ left: tip.offsetLeft - (reel.clientWidth - tip.offsetWidth) / 2, behavior: still() ? "auto" : "smooth" });
  };
  const at = (i) => {
    if (i === here) return;
    here = i;
    tips.forEach((tip, k) => {
      tip.classList.toggle("is-here", k === i);
      if (k !== i) tip.querySelector("details[open]")?.removeAttribute("open"); // the next one is as tall as itself
    });
    dots.forEach((dot, k) => (k === i ? dot.setAttribute("aria-current", "true") : dot.removeAttribute("aria-current")));
    back.disabled = i === 0;
    on.disabled = i === tips.length - 1;
  };
  const watch = new IntersectionObserver((seen) => {
    for (const one of seen) if (one.isIntersecting) at(tips.indexOf(one.target));
  }, { root: reel, threshold: 0.6 });
  tips.forEach((tip) => watch.observe(tip));

  back.hidden = on.hidden = false;
  back.addEventListener("click", () => go(here - 1));
  on.addEventListener("click", () => go(here + 1));
  dots.forEach((dot, k) => dot.addEventListener("click", (event) => {
    event.preventDefault(); // its address would also bring the page up to the tip
    go(k);
  }));
  addEventListener("keydown", (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (event.target.closest?.("input, textarea, select, [popover]:popover-open")) return;
    if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      event.preventDefault();
      go(here + (event.key === "ArrowRight" ? 1 : -1));
    }
  });
  requestAnimationFrame(() => reel.classList.add("is-alive"));
}
