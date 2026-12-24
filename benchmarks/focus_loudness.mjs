// How loud each of the focus page's sounds is at the page's output (DECISIONS.md D207, D210),
// measured in Chromium: each sound is heard in turn at the page's middle volume, then a few places
// with music under them (D320), and eight seconds of the signal after the page's own limiter are
// recorded, from 4.5 s after it is asked for (past the fade in and a recording's download), and
// measured by ffmpeg's EBU R 128 meter. Prints each one's loudness and how many LU it sits from
// binaural, the one sound still made by the browser; sound.js's TRIM, RECORDED_TRIM and TOGETHER
// are set from it. Eight seconds of a piece of music are not the whole piece: within a couple of LU
// of it. Then the bell of the pauses (D323) is struck over each place's sound: its loudest 400 ms
// against the three seconds before it. Four pages at once, each with a part of the list: about a minute.
//
// Not part of the Python tests: it needs Node.js and Playwright with Chromium (not a
// dependency of this project), ffmpeg, and a running `cps demo`.
//
//   cps demo --port 8000          # in another terminal; showcase.json names @alex's plan
//   TOKEN=<alex's token> node benchmarks/focus_loudness.mjs
//
// Environment: BASE (default http://localhost:8000), TOKEN (required), PLAYWRIGHT (the
// module's path if not installed where Node finds it). With OFFLINE=1 the recordings are
// refused, so the browser's own versions play: what a device offline before a first fetch hears.

import { spawnSync } from "node:child_process";

function loudness(samples, rate) {
  // ffmpeg's EBU R 128 meter over interleaved stereo float samples: the integrated loudness.
  const run = spawnSync(
    "ffmpeg",
    ["-hide_banner", "-nostats", "-f", "f32le", "-ar", String(rate), "-ac", "2", "-i", "-", "-af", "ebur128", "-f", "null", "-"],
    { input: Buffer.from(samples.buffer) },
  );
  const summary = run.stderr.toString().split("Summary:").pop();
  return Number(summary.split("I:")[1].split("LUFS")[0]);
}

function momentary(samples, rate) {
  // The same meter's loudness of each 400 ms, ten times a second.
  const run = spawnSync(
    "ffmpeg",
    ["-hide_banner", "-nostats", "-f", "f32le", "-ar", String(rate), "-ac", "2", "-i", "-", "-af", "ebur128=metadata=1,ametadata=print:key=lavfi.r128.M:file=-", "-f", "null", "-"],
    { input: Buffer.from(samples.buffer), maxBuffer: 1 << 26 },
  );
  const lines = run.stdout.toString().split("\n").filter((line) => line.startsWith("lavfi.r128.M="));
  return lines.map((line) => Number(line.split("=")[1]));
}

const { chromium } = await import(process.env.PLAYWRIGHT || "playwright");
const base = process.env.BASE || "http://localhost:8000";
const token = process.env.TOKEN;
if (!token) throw new Error("TOKEN: a plan's token, @alex's in showcase.json");

const browser = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
const MIXES = [["sea", "lofi"], ["rain", "jazz"], ["cafe", "classical"]];

async function open() {
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 }, serviceWorkers: "block" })).newPage();
  await page.addInitScript(() => {
    // The page's limiter is the last node before the speakers: listen after it.
    const make = AudioContext.prototype.createDynamicsCompressor;
    AudioContext.prototype.createDynamicsCompressor = function () {
      const node = make.call(this);
      // A tap after it that keeps what it hears while asked to (ScriptProcessor: no file to load).
      const tap = this.createScriptProcessor(4096, 2, 2);
      window.__heard = null;
      tap.onaudioprocess = (event) => {
        if (window.__heard) for (let ch = 0; ch < 2; ch++) window.__heard[ch].push(...event.inputBuffer.getChannelData(ch));
      };
      const mute = this.createGain();
      mute.gain.value = 0;
      node.connect(tap).connect(mute).connect(this.destination);
      window.__rate = this.sampleRate;
      return node;
    };
  });
  if (process.env.OFFLINE) await page.route("**/sounds/*.mp3", (route) => route.abort());
  // The page before a session: it has the sounds and their script (sound.js), and starts none.
  await page.goto(`${base}/p/${token}/focus`);
  await page.evaluate(async () => {
    const script = document.querySelector('script[src*="/focus"]').src.replace(/focus\w*\.js/, "sound.js");
    window.__sound = await import(script);
    window.__sound.louder(50);
  });
  return page;
}

async function record(page, keys, seconds, bell = 0) {
  await page.evaluate((keys) => window.__sound.hear(keys), keys);
  await page.waitForTimeout(4500);
  const heard = await page.evaluate(async ({ seconds, bell }) => {
    const wait = (s) => new Promise((done) => setTimeout(done, 1000 * s));
    window.__heard = [[], []];
    await wait(bell || seconds);
    if (bell) {
      window.__sound.bell();
      await wait(seconds - bell);
    }
    const [left, right] = window.__heard;
    window.__heard = null;
    return { left, right, rate: window.__rate };
  }, { seconds, bell });
  const n = Math.min(heard.left.length, heard.right.length);
  const samples = new Float32Array(2 * n);
  for (let i = 0; i < n; i++) {
    samples[2 * i] = heard.left[i];
    samples[2 * i + 1] = heard.right[i];
  }
  return [samples, heard.rate];
}

const measure = async (page, keys) => loudness(...(await record(page, keys, 8)));

async function bellOver(page, keys) {
  const each = momentary(...(await record(page, keys, 6.5, 3)));
  const before = each.slice(5, 29); // past the meter's first 400 ms, up to the stroke
  const mean = 10 * Math.log10(before.reduce((sum, m) => sum + 10 ** (m / 10), 0) / before.length);
  return Math.max(...each.slice(30)) - mean;
}

const first = await open();
const sources = await first.$$eval("#sounds [data-sound-key]", (rows) => rows.map((r) => [r.dataset.soundKey, Boolean(r.dataset.src)]));
const wanted = [...sources.map(([key]) => [key]), ...MIXES];
const pages = [first, ...(await Promise.all([open(), open(), open()]))];
const measured = new Map();
const each = (list, what, into) =>
  Promise.all(
    pages.map(async (page, i) => {
      for (const keys of list.filter((_, k) => k % pages.length === i)) into.set(keys.join(" + "), await what(page, keys));
    }),
  );
await each(wanted, measure, measured);
const own = await first.$$eval('input[name="scene"]', (tiles) => [...new Set(tiles.map((tile) => tile.dataset.sound))]);
const struck = new Map();
const under = [...own.filter(Boolean).map((key) => [key]), ...MIXES];
await each(under, bellOver, struck);
const recorded = new Map(sources);
const binaural = measured.get("binaural");
for (const keys of wanted) {
  const name = keys.join(" + ");
  const kind = keys.every((key) => recorded.get(key)) && !process.env.OFFLINE ? "recording" : "browser";
  const lufs = measured.get(name);
  const lu = lufs - binaural;
  console.log(`${name.padEnd(17)} ${kind.padEnd(9)} ${lufs.toFixed(1)} LUFS  ${lu >= 0 ? "+" : ""}${lu.toFixed(1)} LU from binaural`);
}
for (const keys of under) console.log(`the bell over ${keys.join(" + ").padEnd(17)} +${struck.get(keys.join(" + ")).toFixed(1)} LU`);
await browser.close();
