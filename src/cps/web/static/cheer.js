// D267: a badge earned, announced once (_cheer.html). The emblem waits for a tap, which is what lets a
// phone play a sound and buzz; then it spins, lands with a ring and a burst of confetti (motion.js), and
// the words say what was earned. Reduced motion: no spin, no confetti; the sound and the buzz stay, short.
// A climb in the league is a scene of the sky (D403): one body sets, the other rises, and a second tap ends it.
import { celebrate, still } from "./motion.js";

const box = document.querySelector("[data-cheer]");

// A short synthesised fanfare: a rising sweep while it spins, a low thump as it lands, then four notes
// up. No recording is fetched; Web Audio makes it in the browser. In the league's scene, the notes alone, as the
// body comes up.
function fanfare(rising) {
  const Context = window.AudioContext || window.webkitAudioContext;
  if (!Context) return;
  const sound = new Context();
  const t = sound.currentTime;
  const out = sound.createGain();
  out.gain.value = 0.5;
  out.connect(sound.destination);
  const note = (frequency, at, length, type = "triangle", loud = 0.35, to = null) => {
    const wave = sound.createOscillator();
    const level = sound.createGain();
    wave.type = type;
    wave.frequency.setValueAtTime(frequency, t + at);
    if (to) wave.frequency.exponentialRampToValueAtTime(to, t + at + length);
    level.gain.setValueAtTime(0.0001, t + at);
    level.gain.exponentialRampToValueAtTime(loud, t + at + 0.02);
    level.gain.exponentialRampToValueAtTime(0.0001, t + at + length);
    wave.connect(level).connect(out);
    wave.start(t + at);
    wave.stop(t + at + length + 0.05);
  };
  if (!still() && !rising) note(320, 0, 0.55, "sine", 0.12, 960); // the spin
  if (!rising) note(140, still() ? 0 : 0.58, 0.35, "sine", 0.6, 45); // the landing
  const first = still() ? 0.1 : rising ? 0.9 : 0.66;
  [523.25, 659.25, 783.99, 1046.5].forEach((f, i) => note(f, first + i * (rising ? 0.16 : 0.09), rising ? 0.6 : 0.32));
  setTimeout(() => sound.close().catch(() => {}), 3200);
}

// A buzz where the browser can: Android's vibration; on an iPhone (Safari 18 and later) a switch toggled
// by the tap is felt as a tick. Neither, and the moment goes on without it.
function buzz() {
  try {
    if (navigator.vibrate) {
      navigator.vibrate([12, 70, 45]);
      return;
    }
    const label = document.createElement("label");
    label.className = "visually-hidden";
    label.setAttribute("aria-hidden", "true");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.setAttribute("switch", "");
    input.tabIndex = -1;
    label.append(input);
    document.body.append(label);
    label.click();
    setTimeout(() => label.remove(), 400);
  } catch {
    // No buzz.
  }
}

if (box) {
  const seal = box.querySelector("[data-cheer-open]");
  const after = box.querySelector("[data-cheer-after]");
  const league = box.classList.contains("is-league");
  let open = false;
  box.hidden = false;
  requestAnimationFrame(() => box.classList.add("is-in"));
  seal.focus({ preventScroll: true });

  const reveal = () => {
    if (open) {
      if (league) box.getAnimations({ subtree: true }).forEach((move) => move.finish());
      return;
    }
    open = true;
    try {
      fanfare(league);
    } catch {
      // No sound.
    }
    buzz();
    box.classList.add("is-open");
    box.querySelectorAll("[data-cheer-before]").forEach((node) => (node.hidden = true));
    setTimeout(
      () => {
        if (!league) celebrate(seal);
        after.hidden = false;
        box.querySelector("[data-cheer-close]").focus({ preventScroll: true });
      },
      still() ? 0 : league ? 1400 : 640,
    );
  };
  const close = () => {
    box.classList.add("is-out");
    setTimeout(() => box.remove(), 250);
  };
  seal.addEventListener("click", reveal);
  box.querySelector("[data-cheer-close]").addEventListener("click", close);
  box.addEventListener("click", (event) => {
    if (open && event.target === box) close();
  });
  document.addEventListener("keydown", (event) => {
    if (!box.isConnected) return;
    if (event.key === "Escape") close();
    else if (!open && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      reveal();
    }
  });
}
