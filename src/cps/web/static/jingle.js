// D296: Spark's moment of joy, as a game's mascot has one: a short tune and a buzz when something is
// achieved. The tune is the app's own (an E major arpeggio climbing to a bell, a sparkle of high notes
// over it), made by the browser, never a recording of anyone's. It plays only from a tap (browsers allow
// sound after one), quietly, and is silent under the phone's silent switch where the phone silences web
// pages (an iPhone does). The buzz is a phone's vibration, or on an iPhone the tick of a switch (buzz below).

let ctx = null;

export function jingle() {
  const Audio = window.AudioContext || window.webkitAudioContext;
  if (!Audio) return;
  try {
    ctx = ctx || new Audio();
    if (ctx.state === "suspended") ctx.resume();
    const out = ctx.createGain();
    out.gain.value = 0.16;
    out.connect(ctx.destination);
    const echo = ctx.createDelay();
    echo.delayTime.value = 0.11;
    const back = ctx.createGain();
    back.gain.value = 0.25;
    echo.connect(back).connect(out);
    const hz = (midi) => 440 * 2 ** ((midi - 69) / 12);
    const note = (midi, at, length, type = "triangle", level = 1) => {
      const start = ctx.currentTime + at;
      const osc = ctx.createOscillator();
      const amp = ctx.createGain();
      osc.type = type;
      osc.frequency.value = hz(midi);
      amp.gain.setValueAtTime(0.0001, start);
      amp.gain.exponentialRampToValueAtTime(level, start + 0.012);
      amp.gain.exponentialRampToValueAtTime(0.0001, start + length);
      osc.connect(amp);
      amp.connect(out);
      amp.connect(echo);
      osc.start(start);
      osc.stop(start + length + 0.05);
    };
    // E5, G#5, B5, then E6 held as a bell (a sine an octave over it), and three sparkles.
    [76, 80, 83].forEach((m, k) => note(m, k * 0.085, 0.22));
    note(88, 0.26, 0.9);
    note(100, 0.26, 0.6, "sine", 0.35);
    note(83, 0.26, 0.8, "sine", 0.4);
    [95, 99, 102].forEach((m, k) => note(m, 0.42 + k * 0.07, 0.18, "sine", 0.3));
  } catch {
    // No sound; the moment still shows.
  }
}

// A buzz where the browser can: Android's vibration; an iPhone gives web pages none, but Safari 18
// and later make a switch toggled by a tap felt as a tick (as cheer.js does for a badge). Called from
// the tap itself; neither, and the moment goes on without it (AUDIT 207: unverified on an iPhone here).
export function buzz(pattern = [18, 50, 18, 50, 70]) {
  try {
    if (navigator.vibrate) {
      navigator.vibrate(pattern);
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
