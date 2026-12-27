// The front page's sounds (DECISIONS.md D366): made by the browser note by note, no recording, all in one scale so
// that whatever is touched, and in whatever order, sounds well together. Silent until the visitor turns them on.
const SCALE = [64, 66, 68, 71, 73, 76, 78, 80, 83, 85, 88, 90, 92, 95]; // E major without its two sharp corners
const hz = (midi) => 440 * 2 ** ((midi - 69) / 12);

export const able = Boolean(window.AudioContext || window.webkitAudioContext);
let ctx = null;
let out = null;
let room = null;
let on = false;

function ready() {
  if (!ctx) {
    ctx = new (window.AudioContext || window.webkitAudioContext)();
    out = ctx.createDynamicsCompressor();
    const level = ctx.createGain();
    level.gain.value = 0.5;
    out.connect(level).connect(ctx.destination);
    // A room of a second and a half, from noise that dies away.
    const length = Math.floor(ctx.sampleRate * 1.6);
    const wall = ctx.createBuffer(2, length, ctx.sampleRate);
    for (const side of [0, 1]) {
      const data = wall.getChannelData(side);
      for (let i = 0; i < length; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / length) ** 3;
    }
    room = ctx.createConvolver();
    room.buffer = wall;
    const wet = ctx.createGain();
    wet.gain.value = 0.32;
    room.connect(wet).connect(out);
  }
  if (ctx.state === "suspended") ctx.resume();
}

function note(freq, { at = 0, long = 0.6, level = 0.2, type = "triangle", to = 0, pan = 0 } = {}) {
  if (!on) return;
  const start = ctx.currentTime + at;
  const voice = ctx.createOscillator();
  const loud = ctx.createGain();
  voice.type = type;
  voice.frequency.setValueAtTime(freq, start);
  if (to) voice.frequency.exponentialRampToValueAtTime(to, start + long);
  loud.gain.setValueAtTime(0.0001, start);
  loud.gain.exponentialRampToValueAtTime(level, start + 0.012);
  loud.gain.exponentialRampToValueAtTime(0.0001, start + long);
  let end = loud;
  if (pan && ctx.createStereoPanner) {
    end = ctx.createStereoPanner();
    end.pan.value = pan;
    loud.connect(end);
  }
  voice.connect(loud);
  end.connect(out);
  end.connect(room);
  voice.start(start);
  voice.stop(start + long + 0.05);
}

function breath({ at = 0, long = 0.5, from = 400, to = 3000, level = 0.16 } = {}) {
  if (!on) return;
  const start = ctx.currentTime + at;
  const length = Math.floor(ctx.sampleRate * long);
  const air = ctx.createBuffer(1, length, ctx.sampleRate);
  const data = air.getChannelData(0);
  for (let i = 0; i < length; i++) data[i] = Math.random() * 2 - 1;
  const source = ctx.createBufferSource();
  source.buffer = air;
  const band = ctx.createBiquadFilter();
  band.type = "bandpass";
  band.Q.value = 1.4;
  band.frequency.setValueAtTime(from, start);
  band.frequency.exponentialRampToValueAtTime(to, start + long);
  const loud = ctx.createGain();
  loud.gain.setValueAtTime(0.0001, start);
  loud.gain.exponentialRampToValueAtTime(level, start + long * 0.4);
  loud.gain.exponentialRampToValueAtTime(0.0001, start + long);
  source.connect(band).connect(loud).connect(out);
  source.start(start);
}

const step = (n) => hz(SCALE[((n % SCALE.length) + SCALE.length) % SCALE.length]);

export const audible = () => on;
export function turn(yes) {
  on = yes && able;
  if (on) {
    ready();
    chord(0);
  } else if (ctx) ctx.suspend();
}

/** One neuron: a plucked string and its octave. */
export const pluck = (n, how = {}) => {
  note(step(n), { long: 0.9, level: 0.18, ...how });
  note(step(n) * 2, { long: 0.45, level: 0.05, type: "sine", ...how });
};
/** Something falls into its place. */
export const drop = (n) => {
  note(step(n), { long: 0.28, level: 0.16, type: "sine" });
  note(170, { long: 0.12, level: 0.2, type: "sine", to: 70 });
};
export const stamp = () => {
  note(130, { long: 0.3, level: 0.5, type: "sine", to: 42 });
  breath({ long: 0.12, from: 900, to: 200, level: 0.3 });
};
export const whoosh = () => breath({ long: 0.7, from: 260, to: 3600, level: 0.14 });
/** Right: three notes that climb, from higher up at each one in a row. */
export const right = (row = 0) => [0, 2, 4].forEach((k, i) => pluck(Math.min(row * 2, 6) + k + 3, { at: i * 0.075 }));
export const wrong = () => {
  note(196, { long: 0.28, level: 0.16, type: "sine", to: 175 });
  note(147, { at: 0.13, long: 0.4, level: 0.16, type: "sine", to: 131 });
};
export const chord = (n = 0) => [0, 2, 3, 5, 7].forEach((k, i) => pluck(n + k, { at: i * 0.055, long: 1.6, level: 0.1, pan: (i - 2) / 4 }));
document.addEventListener("visibilitychange", () => ctx && (document.hidden ? ctx.suspend() : on && ctx.resume()));
