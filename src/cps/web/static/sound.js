// What is heard in a place (DECISIONS.md D320): its own sound and, if the student likes, music under
// it. The page's table (`#sounds`, from service.focus_scene) says where each recording is and how long
// its loop; this module plays them and knows nothing of the page's buttons (focusstart.js, focus.js).
//
//   mix(place, music)   the sounds a place and a music make, in order
//   hear(keys)          from a tap: these are heard, those that were and are not among them fade out
//   greet(keys)         the same without a tap, for a page opened while a session runs: false if the
//                       browser asks for one first
//   hush(fade)          silence
//   louder(volume)      0 to 100; `settable` false where only the phone's own buttons set it
//   heard(), onHeard    whether something is heard, and a call each time that changes
//   onAir(how)          what the phone's own player says of the session, over any other app (D358)
//   bell(strokes)       a struck bowl over what is heard, or alone (D323)
//   arm()               in a tap, for a bell that is to ring though nothing is heard
//
// D210: every sound but binaural is a recording in the public domain (cps/focussounds.py), a
// loop of a minute or more fetched from the app's own files the first time it is played, then
// kept for the visit (and by the service worker). Each file carries a quarter of a second of
// its loop's other end on both sides (`data-pad`), so the loop runs between `pad` and
// `pad + data-loop` whatever a decoder adds at the start. An ambience starts anywhere in its
// loop; a piece of music at its beginning.
//
// D207's sounds made by the browser stay, for a device offline before a recording was fetched:
// nature, rain, sea, the fire and the café are noise shaped by filters with random events (a
// bird, a drop, a crackle, a cup); binaural is two tones 10 Hz apart, one in each ear; jazz and
// classical are generated notes: a soft swing on four chords, and an arpeggio on the chords of
// Pachelbel's Canon with its upper line. Lo-fi has none of its own and plays the jazz.
//
// D347: two of the files are not recordings but made by a rule (benchmarks/focus_sounds.py): the
// stars' long chords and the library's hush. The browser's own of each are plainer ones.
//
// D319 (AUDIT 237): on an iPhone or an iPad the ring switch on silent mutes what a page plays with
// Web Audio, and the screen going off stops it (WebKit bugs 237322 and 276016): a phone put face
// down, which is what these sounds are for, went quiet. An <audio> element does neither, as long as
// it goes on by itself, for nothing new may start there with the screen off. So on those devices a
// sound is one long file put together in the page's memory ("the phone's own player" below), one
// element for each of the two sounds heard at most. Everywhere else it stays Web Audio.

const box = document.getElementById("sounds");
const table = new Map(
  [...(box?.children || [])].map((row) => [row.dataset.soundKey, { src: row.dataset.src, loop: Number(row.dataset.loop), name: row.dataset.name }]),
);
const from = box?.dataset.from || "";
const PAD = Number(box?.dataset.pad || 0.25);
let volume = Number(box?.dataset.volume ?? 50);
let ctx = null;
let master = null;
let noises = null;
let reverb = null;

export const able = Boolean(box && (window.AudioContext || window.webkitAudioContext));

// -- the building blocks ---------------------------------------------------------------
const rand = (a, b) => a + Math.random() * (b - a);
const pick = (list) => list[Math.floor(Math.random() * list.length)];
const hz = (midi) => 440 * 2 ** ((midi - 69) / 12);

function noiseBuffers() {
  // Four seconds of white, pink and brown noise, the two ears apart, made once.
  const length = ctx.sampleRate * 4;
  const make = (shape) => {
    const buffer = ctx.createBuffer(2, length, ctx.sampleRate);
    for (let ch = 0; ch < 2; ch++) {
      const data = buffer.getChannelData(ch);
      let b0 = 0, b1 = 0, b2 = 0, b3 = 0, b4 = 0, b5 = 0, b6 = 0, last = 0;
      for (let i = 0; i < length; i++) {
        const white = Math.random() * 2 - 1;
        if (shape === "white") data[i] = white * 0.5;
        else if (shape === "pink") {
          // Paul Kellet's filter: -3 dB an octave.
          b0 = 0.99886 * b0 + white * 0.0555179;
          b1 = 0.99332 * b1 + white * 0.0750759;
          b2 = 0.969 * b2 + white * 0.153852;
          b3 = 0.8665 * b3 + white * 0.3104856;
          b4 = 0.55 * b4 + white * 0.5329522;
          b5 = -0.7616 * b5 - white * 0.016898;
          data[i] = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + white * 0.5362) * 0.11;
          b6 = white * 0.115926;
        } else {
          last = (last + 0.02 * white) / 1.02;
          data[i] = last * 3.5;
        }
      }
    }
    return buffer;
  };
  return { white: make("white"), pink: make("pink"), brown: make("brown") };
}

function impulse(seconds) {
  // A room's tail for the instruments: decaying noise, a little different in each ear.
  const length = Math.floor(ctx.sampleRate * seconds);
  const buffer = ctx.createBuffer(2, length, ctx.sampleRate);
  for (let ch = 0; ch < 2; ch++) {
    const data = buffer.getChannelData(ch);
    for (let i = 0; i < length; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / length) ** 3;
  }
  return buffer;
}

function noise(kind, out, gain = 1) {
  const source = ctx.createBufferSource();
  source.buffer = noises[kind];
  source.loop = true;
  source.loopStart = rand(0, 1);
  const level = ctx.createGain();
  level.gain.value = gain;
  source.connect(level).connect(out);
  source.start(0, rand(0, 3));
  return { source, level };
}

function filter(type, frequency, q = 0.7) {
  const node = ctx.createBiquadFilter();
  node.type = type;
  node.frequency.value = frequency;
  node.Q.value = q;
  return node;
}

function lfo(rate, depth, param) {
  // A slow wave moving a parameter up and down around where it is.
  const osc = ctx.createOscillator();
  osc.frequency.value = rate;
  const amount = ctx.createGain();
  amount.gain.value = depth;
  osc.connect(amount).connect(param);
  osc.start();
  return osc;
}

function panned(out, pan) {
  if (!ctx.createStereoPanner) return out;
  const node = ctx.createStereoPanner();
  node.pan.value = pan;
  node.connect(out);
  return node;
}

function burst(out, at, { length = 0.01, freq = 3000, q = 1, gain = 0.3, pan = 0 } = {}) {
  // A short noise burst through a band: a raindrop, a crackle, a brush.
  const source = ctx.createBufferSource();
  source.buffer = noises.white;
  const band = filter("bandpass", freq, q);
  const env = ctx.createGain();
  env.gain.setValueAtTime(0, at);
  env.gain.linearRampToValueAtTime(gain, at + 0.002);
  env.gain.exponentialRampToValueAtTime(0.0001, at + length);
  source.connect(band).connect(env).connect(panned(out, pan));
  source.start(at, rand(0, 3), length + 0.05);
}

function tone(out, at, freq, { length = 1, gain = 0.2, type = "sine", attack = 0.005, harmonics = [], pan = 0 } = {}) {
  // A plucked or struck note: a sine (and its overtones) dying away.
  const env = ctx.createGain();
  env.gain.setValueAtTime(0, at);
  env.gain.linearRampToValueAtTime(gain, at + attack);
  env.gain.exponentialRampToValueAtTime(0.0001, at + length);
  env.connect(panned(out, pan));
  const parts = [[1, 1], ...harmonics];
  for (const [ratio, level] of parts) {
    const osc = ctx.createOscillator();
    osc.type = type;
    osc.frequency.value = freq * ratio;
    const g = ctx.createGain();
    g.gain.value = level;
    osc.connect(g).connect(env);
    osc.start(at);
    osc.stop(at + length + 0.05);
  }
}

function chirp(out, at, from, to, length, gain, pan) {
  // One note of a bird: a sine sweeping from one pitch to another.
  const osc = ctx.createOscillator();
  osc.frequency.setValueAtTime(from, at);
  osc.frequency.exponentialRampToValueAtTime(to, at + length);
  const env = ctx.createGain();
  env.gain.setValueAtTime(0, at);
  env.gain.linearRampToValueAtTime(gain, at + length * 0.2);
  env.gain.exponentialRampToValueAtTime(0.0001, at + length);
  osc.connect(env).connect(panned(out, pan));
  osc.start(at);
  osc.stop(at + length + 0.02);
}

// A scheduler a little ahead of time, as the Web Audio API asks for steady rhythms.
function every(ms, step) {
  let next = ctx.currentTime + 0.1;
  const id = setInterval(() => {
    while (next < ctx.currentTime + 1.2) next = step(next);  // ahead of a throttled timer
  }, ms);
  return () => clearInterval(id);
}

// -- the browser's own versions --------------------------------------------------------------
const SOUNDS = {
  rain(out) {
    const hiss = filter("highpass", 500);
    const air = filter("lowpass", 7000);
    hiss.connect(air).connect(out);
    const bed = noise("pink", hiss, 0.9);
    const wash = filter("bandpass", 1200, 0.4);
    wash.connect(out);
    const low = noise("brown", wash, 0.6);
    const swell = lfo(0.07, 0.25, low.level.gain);
    const stop = every(60, (at) => {
      burst(out, at, { length: rand(0.01, 0.03), freq: rand(2500, 7000), q: 2, gain: rand(0.05, 0.18), pan: rand(-0.9, 0.9) });
      return at + rand(0.02, 0.12);
    });
    return () => { stop(); swell.stop(); bed.source.stop(); low.source.stop(); };
  },

  sea(out) {
    const body = filter("lowpass", 700, 0.5);
    body.connect(out);
    const waves = noise("brown", body, 1.1);
    const foamBand = filter("highpass", 1800);
    foamBand.connect(out);
    const foam = noise("pink", foamBand, 0.25);
    // Two slow waves together, so the breakers never repeat exactly.
    const a = lfo(0.09, 450, body.frequency);
    const b = lfo(0.13, 0.45, waves.level.gain);
    const c = lfo(0.09, 0.22, foam.level.gain);
    return () => { [a, b, c].forEach((o) => o.stop()); waves.source.stop(); foam.source.stop(); };
  },

  fireplace(out) {
    const roarBand = filter("lowpass", 420);
    roarBand.connect(out);
    const roar = noise("brown", roarBand, 1.2);
    const flicker = lfo(0.3, 0.3, roar.level.gain);
    const stop = every(60, (at) => {
      const pop = Math.random() < 0.08;
      burst(out, at, { length: pop ? 0.05 : rand(0.003, 0.012), freq: pop ? 900 : rand(1500, 5000), q: 1.5, gain: pop ? 0.5 : rand(0.08, 0.35), pan: rand(-0.4, 0.4) });
      return at + rand(0.03, 0.4);
    });
    return () => { stop(); flicker.stop(); roar.source.stop(); };
  },

  cafe(out) {
    // A room of voices: bands of noise that rise and fall at the pace of syllables.
    const room = ctx.createGain();
    room.gain.value = 0.9;
    room.connect(out);
    const stops = [];
    for (const [freq, rate] of [[350, 3.1], [600, 4.3], [900, 2.6], [1300, 3.7]]) {
      const band = filter("bandpass", freq, 1.2);
      band.connect(room);
      const voice = noise("pink", band, 0.5);
      stops.push(lfo(rate, 0.35, voice.level.gain), lfo(0.05, 0.2, voice.level.gain), voice.source);
    }
    const humBand = filter("lowpass", 250);
    humBand.connect(out);
    stops.push(noise("brown", humBand, 0.5).source);
    // Now and then a cup on a saucer: a bright note with inharmonic overtones.
    const stop = every(250, (at) => {
      tone(reverb.input, at, rand(2200, 3400), { length: 0.6, gain: rand(0.015, 0.04), harmonics: [[2.76, 0.4], [5.4, 0.2]], pan: rand(-0.8, 0.8) });
      return at + rand(2.5, 9);
    });
    return () => { stop(); stops.forEach((n) => n.stop()); };
  },

  nature(out) {
    const windBand = filter("bandpass", 700, 0.35);
    windBand.connect(out);
    const wind = noise("pink", windBand, 0.7);
    const gust = lfo(0.06, 0.35, wind.level.gain);
    const sweep = lfo(0.04, 250, windBand.frequency);
    const leavesBand = filter("highpass", 3500);
    leavesBand.connect(out);
    const leaves = noise("white", leavesBand, 0.03);
    const rustle = lfo(0.2, 0.02, leaves.level.gain);
    // Birds: a phrase of two to six chirps, far or near, every few seconds.
    const stop = every(250, (at) => {
      const base = rand(2200, 4200);
      const pan = rand(-0.9, 0.9);
      const near = rand(0.02, 0.07);
      let t = at;
      for (let i = 0, n = Math.floor(rand(2, 7)); i < n; i++) {
        const up = Math.random() < 0.6;
        chirp(out, t, base * (up ? 0.85 : 1.25), base * (up ? 1.25 : 0.85), rand(0.05, 0.14), near, pan);
        t += rand(0.08, 0.2);
      }
      return at + rand(1.5, 6);
    });
    return () => { stop(); [gust, sweep, rustle].forEach((o) => o.stop()); wind.source.stop(); leaves.source.stop(); };
  },

  binaural(out) {
    // 200 Hz in the left ear and 210 Hz in the right: the beat of 10 Hz is heard only with
    // headphones. A quiet bed of pink noise under it.
    const merger = ctx.createChannelMerger(2);
    merger.connect(out);
    const oscs = [200, 210].map((f, ear) => {
      const osc = ctx.createOscillator();
      osc.frequency.value = f;
      const g = ctx.createGain();
      g.gain.value = 0.18;
      osc.connect(g).connect(merger, 0, ear);
      osc.start();
      return osc;
    });
    const bedBand = filter("lowpass", 1200);
    bedBand.connect(out);
    const bed = noise("pink", bedBand, 0.15);
    return () => { oscs.forEach((o) => o.stop()); bed.source.stop(); };
  },

  pads(out) {
    // D347: one long chord that breathes, D with an E above it, and a little air under it.
    const soft = filter("lowpass", 900);
    soft.connect(out);
    soft.connect(reverb.input);
    const stops = [];
    [38, 45, 54, 57, 64].forEach((note, i) => {
      const g = ctx.createGain();
      g.gain.value = 0.08;
      g.connect(panned(soft, (i - 2) / 4));
      stops.push(lfo(0.02 + 0.007 * i, 0.03, g.gain));
      for (const cents of [-2, 2]) {
        const osc = ctx.createOscillator();
        osc.type = "triangle";
        osc.frequency.value = hz(note);
        osc.detune.value = cents;
        osc.connect(g);
        osc.start();
        stops.push(osc);
      }
    });
    const air = filter("lowpass", 700);
    air.connect(out);
    stops.push(noise("pink", air, 0.12).source);
    return () => stops.forEach((n) => n.stop());
  },

  hush(out) {
    // D347: brown noise, with a little pink so that a small speaker has something to say.
    const dark = filter("lowpass", 1500, 0.4);
    dark.connect(out);
    const deep = noise("brown", dark, 1);
    const over = noise("pink", dark, 0.3);
    return () => { deep.source.stop(); over.source.stop(); };
  },

  jazz(out) {
    // A slow swing at 84 beats a minute: Dm9, G13, Cmaj9, A7(b9), a soft piano's chords on the
    // first beat and the "and" of two, a walking bass, brushes on two and four, a ride.
    const beat = 60 / 84;
    const swing = beat * 0.66;
    const chords = [
      { bass: 38, notes: [53, 57, 60, 64] }, // Dm9: F A C E over D
      { bass: 43, notes: [53, 57, 59, 64] }, // G13: F A B E over G
      { bass: 36, notes: [52, 55, 59, 62] }, // Cmaj9: E G B D over C
      { bass: 45, notes: [55, 58, 61, 64] }, // A7(b9): G Bb C# E over A
    ];
    const keys = ctx.createGain();
    keys.gain.value = 0.9;
    keys.connect(out);
    keys.connect(reverb.input);
    let bar = 0;
    let step = 0;
    let bassNote = chords[0].bass;
    const stop = every(50, (at) => {
      const chord = chords[bar % chords.length];
      const next = chords[(bar + 1) % chords.length];
      const beatIn = step % 4;
      const t = at;
      // Bass: the root on one, then chord tones, and a step towards the next root on four.
      if (beatIn === 0) bassNote = chord.bass;
      else if (beatIn === 3) bassNote = next.bass + pick([-1, 1, 2]);
      else bassNote = chord.bass + pick([3, 4, 7, 10, 12]);
      tone(out, t, hz(bassNote), { length: beat * 0.95, gain: 0.22, type: "triangle", attack: 0.01 });
      // Piano: on one, and a short push on the "and" of two.
      if (beatIn === 0 || (beatIn === 1 && Math.random() < 0.7)) {
        const when = beatIn === 1 ? t + swing : t;
        for (const n of chord.notes) tone(keys, when + rand(0, 0.015), hz(n), { length: 1.8, gain: 0.045, harmonics: [[2, 0.25], [3, 0.08]] });
      }
      // Now and then a note of melody, from the chord, an octave up.
      if (Math.random() < 0.35) tone(keys, t + (Math.random() < 0.5 ? 0 : swing), hz(pick(chord.notes) + 12), { length: 1.2, gain: 0.04, harmonics: [[2, 0.2], [4, 0.05]], pan: 0.2 });
      // Brushes on two and four, the ride on every beat and its swung "and".
      if (beatIn === 1 || beatIn === 3) burst(out, t, { length: 0.18, freq: 4000, q: 0.5, gain: 0.05, pan: -0.2 });
      burst(out, t, { length: 0.25, freq: 9000, q: 3, gain: 0.03, pan: 0.3 });
      if (Math.random() < 0.6) burst(out, t + swing, { length: 0.15, freq: 9000, q: 3, gain: 0.02, pan: 0.3 });
      step += 1;
      if (step % 4 === 0) bar += 1;
      return at + beat;
    });
    return () => stop();
  },

  classical(out) {
    // Pachelbel's Canon in D (public domain): its eight chords, each arpeggiated by a piano
    // in sixteenths at 60 beats a minute, the upper line F#, E, D, C#, B, A, B, C# above.
    const sixteenth = 60 / 60 / 4;
    const chords = [
      [50, 57, 62, 66], // D
      [45, 52, 57, 61], // A
      [47, 54, 59, 62], // Bm
      [42, 49, 54, 57], // F#m
      [43, 50, 55, 59], // G
      [38, 45, 50, 54], // D
      [43, 50, 55, 59], // G
      [45, 52, 57, 61], // A
    ];
    const line = [78, 76, 74, 73, 71, 69, 71, 73];
    const pattern = [0, 1, 2, 3, 2, 1, 2, 3];
    const piano = ctx.createGain();
    piano.gain.value = 0.9;
    piano.connect(out);
    piano.connect(reverb.input);
    let step = 0;
    const stop = every(50, (at) => {
      const chord = Math.floor(step / 8) % chords.length;
      const notes = chords[chord];
      const i = step % 8;
      tone(piano, at, hz(notes[pattern[i]] + (i > 3 ? 12 : 0)), { length: 1.6, gain: 0.05, harmonics: [[2, 0.3], [3, 0.1], [4, 0.04]] });
      if (i === 0) {
        tone(piano, at, hz(notes[0] - 12), { length: 2.6, gain: 0.06, harmonics: [[2, 0.3]] });
        tone(piano, at, hz(line[chord]), { length: 2.2, gain: 0.05, harmonics: [[2, 0.2], [3, 0.05]], pan: 0.15 });
      }
      step += 1;
      return at + sixteenth;
    });
    return () => stop();
  },
};

// Each sound brought to about the same loudness, measured at its output in Chromium (D207),
// and since D210 by the ear's weighting (benchmarks/focus_loudness.mjs): D207's balance among
// them kept, all 2.5 dB down, so binaural meets the recordings.
const TRIM = { nature: 0.9, rain: 0.68, binaural: 0.68, sea: 0.38, cafe: 0.75, jazz: 2.4, classical: 2.85, fireplace: 0.45, pads: 0.64, hush: 0.48 };
// D210: the recordings are all at -20 LUFS (benchmarks/focus_sounds.py; -24 before D319), the fire
// at -24; this brings them to about -27 LUFS at the page's middle volume, as binaural.
const RECORDED_TRIM = 1.1;
const MUSIC = new Set(["pads", "lofi", "jazz", "classical", "binaural"]);
const TOGETHER = 0.7; // of each sound when two are heard: the two are as loud as one alone
const STAND_IN = { lofi: "jazz" }; // the browser's own version, offline before the first fetch
const RATE = 44100;
const live = new Map(); // what is heard: key -> { stop(fade), gain?, trim? }
const waiting = new Set(); // asked for and on its way
let asked = 0; // the last thing asked for: a recording that arrives late for another is not played

const told = new Set();
export const onHeard = (tell) => told.add(tell);
const tell = () => told.forEach((f) => f());
export const heard = () => live.size + waiting.size > 0;

// A place whose own sound is music (the stars') gives way to the music chosen; the library's hush,
// chosen there as music too, is one sound.
export const mix = (place, music) => (!music || music === place ? [place] : MUSIC.has(place) ? [music] : [place, music]);

const level = () => (volume / 100) ** 2 * 1.6; // the ear hears loudness as a square

const buffers = new Map(); // key -> a promise of the decoded recording, or of null

function recording(key) {
  if (!buffers.has(key)) {
    const loaded = fetch(table.get(key).src, { credentials: "same-origin" })
      .then((answer) => {
        if (!answer.ok) throw new Error(String(answer.status));
        return answer.arrayBuffer();
      })
      // The callback form: Safari before 14.1 has no promise from decodeAudioData.
      .then((data) => new Promise((done, fail) => ctx.decodeAudioData(data, done, fail)))
      .catch(() => {
        buffers.delete(key); // asked again next time, once the network is back
        return null;
      });
    buffers.set(key, loaded);
  }
  return buffers.get(key);
}

function looping(out, buffer, loop, music) {
  const source = ctx.createBufferSource();
  source.buffer = buffer;
  source.loop = true;
  source.loopStart = PAD;
  source.loopEnd = Math.min(PAD + loop, buffer.duration);
  source.connect(out);
  source.start(0, music ? PAD : PAD + Math.random() * loop);
  return () => {
    try { source.stop(); } catch { /* already stopped */ }
    source.disconnect();
  };
}

// -- the phone's own player (D319) -----------------------------------------------------------
// Told apart by what it is, not by its name: Apple's engine on a touch screen, whatever the browser.
export const PHONE = /^Apple/.test(navigator.vendor || "") && navigator.maxTouchPoints > 1;
const decks = able && PHONE ? { place: document.createElement("audio"), music: document.createElement("audio") } : null;
const LONG = 20 * 60; // seconds of sound before the file starts again, the one moment that can be heard
const files = new Map(); // key -> a promise of the address of its file, or of null

// A recording is an MP3 whose frames are each whole in themselves, and its loop a whole number of
// them (benchmarks/focus_sounds.py): the frame that follows a turn is, to the byte, the one that
// starts it. So turns put one after another are the loop going round, and no seam is there to hear.
const FRAME = 1152; // samples
const FIRST = 5; // the frame a turn starts from: past the file's header, inside the loop's margin
const KBPS = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320];

function longer(bytes, loop) {
  const at = [];
  for (let i = 0; i + 4 <= bytes.length;) {
    if (bytes[i] !== 0xff || (bytes[i + 1] & 0xfe) !== 0xfa) throw new Error("not a frame");
    at.push(i);
    i += Math.floor((144000 * KBPS[bytes[i + 2] >> 4]) / RATE) + ((bytes[i + 2] >> 1) & 1);
  }
  const frames = Math.round((loop * RATE) / FRAME);
  const turn = bytes.subarray(at[FIRST], at[FIRST + frames]);
  const turns = Math.ceil(LONG / loop);
  // The header says how long the file is, for a phone that shows it: this one's own.
  const head = bytes.slice(0, at[1]);
  const said = new DataView(head.buffer);
  if (said.getUint32(36) === 0x58696e67) { // "Xing"
    said.setUint32(44, frames * turns);
    said.setUint32(48, head.length + turn.length * turns);
    for (let i = 0; i < 100; i++) head[52 + i] = Math.floor((i * 256) / 100);
  }
  return new Blob([head, ...Array(turns).fill(turn)], { type: "audio/mpeg" });
}

function wave(rate, turn, turns) {
  // Plain 16-bit sound, the two ears side by side, `turn` over and over.
  const size = turn.byteLength * turns;
  const head = new DataView(new ArrayBuffer(44));
  const word = (at, letters) => [...letters].forEach((c, i) => head.setUint8(at + i, c.charCodeAt(0)));
  word(0, "RIFF");
  head.setUint32(4, 36 + size, true);
  word(8, "WAVEfmt ");
  head.setUint32(16, 16, true);
  head.setUint16(20, 1, true); // as it is, not compressed
  head.setUint16(22, 2, true);
  head.setUint32(24, rate, true);
  head.setUint32(28, rate * 4, true);
  head.setUint16(32, 4, true);
  head.setUint16(34, 16, true);
  word(36, "data");
  head.setUint32(40, size, true);
  return new Blob([head, ...Array(turns).fill(turn)], { type: "audio/wav" });
}

async function onPaper(key) {
  // A sound without a recording (binaural), drawn ahead: a minute whose end, a second more of it,
  // is mixed into its start. Its tones are whole there, and nothing of it is above 1,200 Hz.
  const rate = 8000, seconds = 60, over = rate;
  const paper = new OfflineAudioContext(2, rate * seconds + over, rate);
  const gain = paper.createGain();
  gain.gain.value = TRIM[key] / RECORDED_TRIM;
  gain.connect(paper.destination);
  const live = [ctx, noises];
  ctx = paper;
  noises = noiseBuffers();
  SOUNDS[key](gain);
  [ctx, noises] = live;
  const drawn = await paper.startRendering();
  const turn = new Int16Array(rate * seconds * 2);
  for (let ear = 0; ear < 2; ear++) {
    const heard = drawn.getChannelData(ear);
    for (let i = 0; i < rate * seconds; i++) {
      const share = Math.min(1, i / over);
      const now = share < 1 ? heard[i] * share + heard[rate * seconds + i] * (1 - share) : heard[i];
      turn[2 * i + ear] = Math.max(-1, Math.min(1, now)) * 32767;
    }
  }
  return wave(rate, turn, LONG / 2 / seconds);
}

function file(key) {
  if (!files.has(key)) {
    const { src, loop } = table.get(key);
    const made = src
      ? fetch(src, { credentials: "same-origin" })
        .then((answer) => (answer.ok ? answer.arrayBuffer() : Promise.reject(new Error(String(answer.status)))))
        .then((data) => longer(new Uint8Array(data), loop))
      : onPaper(key);
    files.set(key, made.then((blob) => URL.createObjectURL(blob)).catch(() => {
      files.delete(key); // asked again next time, once the network is back
      return null;
    }));
  }
  return files.get(key);
}

// An iPhone keeps an element's volume to itself, the phone's buttons set it (Apple's guide to HTML5
// audio): no slider that does nothing. Asked of the element, so where it can be set the slider stays.
export const settable = (() => {
  if (!decks) return true;
  decks.place.volume = 0.5;
  return decks.place.volume === 0.5;
})();
const deckLevel = () => Math.min(1, level() * RECORDED_TRIM);
for (const deck of Object.values(decks || {})) {
  deck.loop = true;
  deck.addEventListener("pause", () => {
    // Stopped by the phone (a call, another app's sound): the page says so, and a tap starts it again.
    const key = deck.dataset.key;
    if (key && deck.paused && live.get(key)?.deck === deck) {
      live.delete(key);
      tell();
    }
  });
}

const bowl = decks && document.createElement("audio"); // the bell's own, beside the two that loop
let silence = "";
function wake() {
  // Only a tap may start an element for the first time, and a sound may take a moment to arrive: at
  // the tap they all play silence, after which the page may start them itself.
  silence ||= URL.createObjectURL(wave(8000, new Int16Array(4000), 1));
  return Promise.all([...Object.values(decks), bowl].filter((deck) => !deck.src).map((deck) => {
    deck.src = silence;
    return deck.play().catch(() => {});
  }));
}
// Once nothing is to be heard, silence is not played either: the phone would take the page for a player.
const quiet = () => Object.values(decks || {}).forEach((deck) => silence && deck.src === silence && deck.pause());

let aired = []; // what is heard, as the phone's player has it
let own = null; // what the page says of its session there (`onAir`)
function onLockScreen(keys) {
  // The phone's lock screen names what plays and can pause it. A session running says more (D358): its course,
  // its place and how far through it is, which the phone counts on by itself, over any other app.
  aired = keys;
  if (!("mediaSession" in navigator) || !window.MediaMetadata) return;
  const icon = document.querySelector('link[rel="apple-touch-icon"]');
  const names = keys.map((key) => table.get(key).name).join(" + ");
  const { title, picture, length, at = 0, play, pause } = own?.() || {};
  try {
    navigator.mediaSession.metadata = new MediaMetadata({
      title: title || names,
      artist: title ? `${names} · ${from}` : from,
      artwork: picture ? [{ src: picture, type: "image/webp" }] : icon ? [{ src: icon.href, sizes: "180x180", type: "image/png" }] : [],
    });
    navigator.mediaSession.setActionHandler("play", () => (hear(keys), play?.()));
    navigator.mediaSession.setActionHandler("pause", () => (hush(), onLockScreen(keys), pause?.()));
    navigator.mediaSession.playbackState = live.size || waiting.size ? "playing" : "paused";
    if (length) navigator.mediaSession.setPositionState({ duration: length, position: Math.min(length, Math.max(0, at)), playbackRate: 1 });
    else navigator.mediaSession.setPositionState();
  } catch { /* named or not, it plays */ }
}
// What a page says of its session in the phone's own player, asked each time it may have changed: call what this
// returns when it has.
export function onAir(how) {
  own = how;
  const again = () => PHONE && live.size && onLockScreen(aired);
  again();
  return again;
}

async function playFile(key, ticket) {
  // Whether the phone's own player took it: not a sound asked for offline before its first fetch.
  const address = await file(key);
  if (ticket !== asked) return true;
  if (!address) return false;
  // Whichever of the two is free: a hush is a place's own sound or what is heard under another's (D347).
  const taken = [...live.values()].map((it) => it.deck);
  const deck = Object.values(decks).find((d) => !taken.includes(d)) || decks.place;
  if (deck.src !== address) deck.src = address;
  deck.dataset.key = key;
  deck.volume = deckLevel();
  live.set(key, { deck, stop: () => deck.pause() });
  try {
    await deck.play();
  } catch {
    if (live.get(key)?.deck === deck) live.delete(key); // refused: the next tap starts it, its file is ready
  }
  return true;
}

// -- playing and stopping ----------------------------------------------------------------------
function ready() {
  if (ctx) return ctx.resume();
  try {
    // Where iOS can be asked (17 and later), what a page makes itself is heard with the ring switch
    // on silent too: a sound made offline, the only one still made live there.
    if (PHONE && navigator.audioSession) navigator.audioSession.type = "playback";
  } catch { /* heard with the ring on */ }
  ctx = new (window.AudioContext || window.webkitAudioContext)();
  master = ctx.createGain();
  master.gain.value = level();
  // A limiter at the end, so no sound at full volume ever clips.
  const limiter = ctx.createDynamicsCompressor();
  limiter.threshold.value = -6;
  limiter.ratio.value = 12;
  master.connect(limiter).connect(ctx.destination);
  noises = noiseBuffers();
  const convolver = ctx.createConvolver();
  convolver.buffer = impulse(2.2);
  const wet = ctx.createGain();
  wet.gain.value = 0.35;
  convolver.connect(wet).connect(master);
  reverb = { input: convolver };
  return ctx.resume();
}

function drop(key, fade) {
  const it = live.get(key);
  live.delete(key);
  if (!it) return;
  if (!it.gain) return void it.stop(); // the phone's own player
  const g = it.gain.gain;
  g.cancelScheduledValues(ctx.currentTime);
  g.setValueAtTime(g.value, ctx.currentTime);
  g.linearRampToValueAtTime(0, ctx.currentTime + fade);
  setTimeout(() => { it.stop(); it.gain.disconnect(); }, fade * 1000 + 100);
}

async function begin(key, share, ticket) {
  if (PHONE) {
    if ((await playFile(key, ticket)) || ticket !== asked) return;
    await ready();
  }
  const { src, loop } = table.get(key);
  const buffer = !PHONE && src ? await recording(key) : null;
  if (ticket !== asked) return;
  const gain = ctx.createGain();
  const trim = buffer ? RECORDED_TRIM : TRIM[key in SOUNDS ? key : STAND_IN[key]] || 1;
  gain.gain.setValueAtTime(0, ctx.currentTime);
  gain.gain.linearRampToValueAtTime(trim * share, ctx.currentTime + 1.5);
  gain.connect(master);
  const stop = buffer ? looping(gain, buffer, loop, MUSIC.has(key)) : (SOUNDS[key] || SOUNDS[STAND_IN[key]])(gain);
  live.set(key, { gain, trim, stop });
}

export async function hear(keys) {
  if (!able) return;
  keys = keys.filter((key) => table.has(key));
  const ticket = ++asked;
  const share = keys.length > 1 ? TOGETHER : 1;
  if (PHONE) {
    if (keys.length) passing(false);
    wake(); // in the tap itself
  }
  waiting.clear();
  for (const key of [...live.keys()]) if (!keys.includes(key)) drop(key, 0.8);
  for (const { gain, trim } of live.values()) gain?.gain.setTargetAtTime(trim * share, ctx.currentTime, 0.4);
  for (const [key, address] of files) {
    if (keys.includes(key)) continue; // only what is heard stays in memory: twenty megabytes or so each
    files.delete(key);
    address.then((old) => old && URL.revokeObjectURL(old));
  }
  for (const key of keys) if (!live.has(key)) waiting.add(key);
  tell();
  // Only a tap may start Web Audio too: on a phone, where a stand-in may be needed, offline.
  if (!PHONE || !navigator.onLine) await ready();
  if (PHONE) onLockScreen(keys);
  await Promise.all([...waiting].map(async (key) => {
    await begin(key, share, ticket);
    if (ticket === asked) waiting.delete(key);
  }));
  if (ticket === asked) tell();
}

export async function greet(keys) {
  if (!able) return true;
  if (PHONE) {
    if (!navigator.userActivation?.isActive) return false;
  } else {
    const allowed = ready();
    await Promise.race([allowed, new Promise((done) => setTimeout(done, 400))]);
    if (ctx.state !== "running") return false;
  }
  await hear(keys);
  return heard();
}

// -- the bell (D323) ----------------------------------------------------------------------------
// The app's own, made by the browser: a bowl struck once, its note and one a hair above it, which beat
// slowly together, and the uneven overtones of metal that die first.
function strike(out, at) {
  tone(out, at, 392, { length: 4.4, gain: 0.26 });
  tone(out, at, 393.1, { length: 4.4, gain: 0.2 });
  tone(out, at, 392 * 2.71, { length: 2.2, gain: 0.13 });
  tone(out, at, 392 * 5.15, { length: 0.9, gain: 0.05 });
}

const struck = new Map(); // strokes -> a promise of the address of their file, for the phone's own player
function strokesFile(strokes) {
  if (!struck.has(strokes)) {
    const rate = 22050, length = Math.ceil(rate * (4.6 + 0.9 * (strokes - 1)));
    const paper = new OfflineAudioContext(2, length, rate);
    const live = ctx;
    ctx = paper; // what `tone` draws with
    for (let k = 0; k < strokes; k++) strike(paper.destination, 0.9 * k);
    ctx = live;
    struck.set(strokes, paper.startRendering().then((drawn) => {
      const both = new Int16Array(length * 2);
      for (let ear = 0; ear < 2; ear++) drawn.getChannelData(ear).forEach((v, i) => { both[2 * i + ear] = v * 32767; });
      return URL.createObjectURL(wave(rate, both, 1));
    }));
  }
  return struck.get(strokes);
}

// Who studies in silence here may have music of their own: where iOS can be asked (16.4 and later), a bell
// alone is a sound that passes over it, not one that stops it.
function passing(yes) {
  try {
    if (navigator.audioSession) navigator.audioSession.type = yes ? "transient" : ctx ? "playback" : "auto";
  } catch { /* the phone decides */ }
}

export function arm() {
  if (!able || heard()) return;
  if (!PHONE) return void ready().catch(() => {});
  passing(true);
  wake().then(() => heard() || quiet());
}

export async function bell(strokes = 1) {
  if (!able) return;
  const now = performance.now();
  try {
    if (bowl) {
      if (!heard()) passing(true);
      bowl.src = await strokesFile(strokes);
      bowl.volume = level();
      return void (await bowl.play());
    }
    await ready();
    if (performance.now() - now > 2000) return; // the browser waited for a tap: too late to say it
    for (let k = 0; k < strokes; k++) strike(master, ctx.currentTime + 0.05 + 0.9 * k);
  } catch { /* a phone with its screen off starts nothing new: the notification says it */ }
}

export function hush(fade = 0.8) {
  asked += 1; // a recording still on its way is not played when it arrives
  waiting.clear();
  quiet();
  for (const key of [...live.keys()]) drop(key, fade);
  tell();
}

export function louder(now) {
  volume = Math.max(0, Math.min(100, Number(now)));
  if (master) master.gain.setTargetAtTime(level(), ctx.currentTime, 0.05);
  if (decks) for (const deck of Object.values(decks)) deck.volume = deckLevel();
}

// Back on the page, a sound the browser had suspended meanwhile goes on.
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && live.size && ctx && ctx.state !== "running") ctx.resume();
});
