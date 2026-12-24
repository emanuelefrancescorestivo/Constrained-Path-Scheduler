// D207: sounds to concentrate by, on the focus page. The page lists the sounds and the
// student's last choice (service.focus_sound); this script plays and stops them, and saves the
// choice and the volume as they change. Nothing here loops visibly on the page (D93).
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
// D319 (AUDIT 237): on an iPhone or an iPad the ring switch on silent mutes what a page plays with
// Web Audio, and the screen going off stops it (WebKit bugs 237322 and 276016): a phone put face
// down, which is what these sounds are for, went quiet. An <audio> element does neither, as long as
// it goes on by itself, for nothing new may start there with the screen off. So on those devices a
// sound is one long file put together in the page's memory ("the phone's own player" below).
// Everywhere else it stays Web Audio.

const box = document.getElementById("focus-sound");
if (box && (window.AudioContext || window.webkitAudioContext)) {
  box.hidden = false;
  const toggle = document.getElementById("sound-toggle");
  const nameEl = document.getElementById("sound-name");
  const volume = document.getElementById("sound-volume");
  const chips = [...box.querySelectorAll("[data-sound-key]")];
  let chosen = box.dataset.sound || "";
  let ctx = null;
  let master = null;
  let playing = null; // { key, stop(fade) }
  let noises = null;
  let reverb = null;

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

  // -- the eight sounds ----------------------------------------------------------------------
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
  const TRIM = { nature: 0.9, rain: 0.68, binaural: 0.68, sea: 0.38, cafe: 0.75, jazz: 2.4, classical: 2.85, fireplace: 0.45 };
  // D210: the recordings are all at -20 LUFS (benchmarks/focus_sounds.py; -24 before D319), the fire
  // at -24; this brings them to about -27 LUFS at the page's middle volume, as binaural.
  const RECORDED_TRIM = 1.1;
  const MUSIC = new Set(["lofi", "jazz", "classical"]);
  const STAND_IN = { lofi: "jazz" }; // the browser's own version, offline before the first fetch
  const PAD = Number(box.dataset.pad || 0.25);
  const RATE = 44100;
  const buffers = new Map(); // key -> a promise of the decoded recording, or of null

  function recording(chip) {
    const key = chip.dataset.soundKey;
    if (!buffers.has(key)) {
      const loaded = fetch(chip.dataset.src, { credentials: "same-origin" })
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
  const PHONE = /^Apple/.test(navigator.vendor || "") && navigator.maxTouchPoints > 1;
  const deck = PHONE ? document.createElement("audio") : null;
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

  function file(key, chip) {
    if (!files.has(key)) {
      for (const [other, address] of files) {
        address.then((old) => old && URL.revokeObjectURL(old)); // one at a time: twenty megabytes or so
        files.delete(other);
      }
      const made = chip.dataset.src
        ? fetch(chip.dataset.src, { credentials: "same-origin" })
          .then((answer) => (answer.ok ? answer.arrayBuffer() : Promise.reject(new Error(String(answer.status)))))
          .then((data) => longer(new Uint8Array(data), Number(chip.dataset.loop)))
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
  const deckLevel = () => Math.min(1, level() * RECORDED_TRIM);
  if (deck) {
    deck.loop = true;
    deck.volume = 0.5;
    if (deck.volume !== 0.5 && volume) volume.closest("label").hidden = true;
    deck.addEventListener("pause", () => {
      // Stopped by the phone (a call, another app's sound): the page says so, and a tap starts it again.
      if (playing && playing.deck && deck.paused) {
        playing = null;
        show();
      }
    });
  }

  function wake() {
    // Only a tap may start an element for the first time, and a sound may take a moment to arrive: at
    // the tap it plays silence, after which the page may start it itself.
    if (deck.src) return;
    deck.src = URL.createObjectURL(wave(8000, new Int16Array(4000), 1));
    deck.play().catch(() => {});
  }

  function onLockScreen(name) {
    // The phone's lock screen names what plays and can pause it.
    if (!("mediaSession" in navigator) || !window.MediaMetadata) return;
    const icon = document.querySelector('link[rel="apple-touch-icon"]');
    try {
      navigator.mediaSession.metadata = new MediaMetadata({
        title: name,
        artist: box.dataset.from || "",
        artwork: icon ? [{ src: icon.href, sizes: "180x180", type: "image/png" }] : [],
      });
      navigator.mediaSession.setActionHandler("play", () => play(chosen).then(show));
      navigator.mediaSession.setActionHandler("pause", () => { stopSound(); show(); });
    } catch { /* named or not, it plays */ }
  }

  async function playFile(key, chip, ticket) {
    // Whether the phone's own player took it: not a sound asked for offline before its first fetch.
    wake();
    const address = await file(key, chip);
    if (ticket !== asked) return true;
    if (!address) {
      deck.pause();
      return false;
    }
    if (deck.src !== address) deck.src = address;
    deck.volume = deckLevel();
    playing = { key, deck: true, stop: () => deck.pause() };
    onLockScreen(chip.dataset.name);
    try {
      await deck.play();
    } catch {
      if (ticket === asked) playing = null; // refused: the next tap starts it, its file is ready
    }
    return true;
  }

  // -- playing, stopping, saving --------------------------------------------------------------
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

  const level = () => (Number(volume?.value ?? 50) / 100) ** 2 * 1.6; // the ear hears loudness as a square

  function stopSound(fade = 0.8) {
    if (!playing) return;
    const { gain, stop } = playing;
    playing = null;
    if (!gain) return void stop(); // the phone's own player
    gain.gain.cancelScheduledValues(ctx.currentTime);
    gain.gain.setValueAtTime(gain.gain.value, ctx.currentTime);
    gain.gain.linearRampToValueAtTime(0, ctx.currentTime + fade);
    setTimeout(() => { stop(); gain.disconnect(); }, fade * 1000 + 100);
  }

  let asked = 0; // the last sound asked for: a recording that arrives late for another is not played

  async function play(key) {
    const chip = chips.find((c) => c.dataset.soundKey === key);
    // Only a tap may start Web Audio too: on a phone, where a stand-in may be needed, offline.
    if (!PHONE || !navigator.onLine) await ready();
    stopSound();
    const ticket = ++asked;
    const busy = (on) => {
      box.classList.toggle("is-loading", on);
      if (on) chip.setAttribute("aria-busy", "true");
      else chip.removeAttribute("aria-busy");
    };
    if (PHONE) {
      busy(true);
      const taken = await playFile(key, chip, ticket);
      busy(false);
      if (taken || ticket !== asked) return;
      await ready();
    }
    let buffer = null;
    if (!PHONE && chip && chip.dataset.src) {
      busy(true);
      buffer = await recording(chip);
      busy(false);
      if (ticket !== asked) return;
    }
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0, ctx.currentTime);
    const loud = buffer ? RECORDED_TRIM : TRIM[key in SOUNDS ? key : STAND_IN[key]] || 1;
    gain.gain.linearRampToValueAtTime(loud, ctx.currentTime + 1.5);
    gain.connect(master);
    const stop = buffer
      ? looping(gain, buffer, Number(chip.dataset.loop), MUSIC.has(key))
      : (SOUNDS[key] || SOUNDS[STAND_IN[key]])(gain);
    playing = { key, gain, stop };
  }

  function show() {
    const on = Boolean(playing);
    box.classList.toggle("is-playing", on);
    toggle.hidden = !chosen;
    toggle.setAttribute("aria-pressed", String(on));
    for (const chip of chips) {
      chip.classList.toggle("is-chosen", chip.dataset.soundKey === chosen);
      chip.setAttribute("aria-pressed", String(on && chip.dataset.soundKey === chosen));
    }
    const chip = chips.find((c) => c.dataset.soundKey === chosen);
    if (chip) nameEl.textContent = chip.dataset.name;
  }

  let saving = null;
  function save() {
    clearTimeout(saving);
    saving = setTimeout(() => {
      const body = new FormData();
      body.set("key", chosen);
      body.set("volume", volume ? volume.value : "50");
      fetch(box.dataset.save, { method: "POST", body, credentials: "same-origin" }).catch(() => {});
    }, 400);
  }

  for (const chip of chips) {
    chip.addEventListener("click", async () => {
      const key = chip.dataset.soundKey;
      if (playing && playing.key === key) stopSound();
      else {
        chosen = key;
        await play(key);
        save();
      }
      show();
    });
  }
  toggle.addEventListener("click", async () => {
    if (box.classList.contains("is-loading")) {
      asked += 1; // a recording still on its way: not played when it arrives
      box.classList.remove("is-loading");
      if (deck) deck.pause();
    } else if (playing) stopSound();
    else if (chosen) await play(chosen);
    show();
  });
  volume?.addEventListener("input", () => {
    if (master) master.gain.setTargetAtTime(level(), ctx.currentTime, 0.05);
    if (deck) deck.volume = deckLevel();
  });
  volume?.addEventListener("change", save);
  // Back on the page, a sound the browser had suspended meanwhile goes on.
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && playing && playing.gain && ctx.state !== "running") ctx.resume();
  });
  show();
}
