// What's new as one sky (DECISIONS.md D400). The year at the top is lit by fireworks: their sparks come to rest as its
// stars, and a tap on the sky sends up one more. Under it the page answers the finger: the glass between the app as it
// was and as it is, the looks, the weeks of a semester, a question from Spark. Each shows once by itself what it does,
// as it is reached, until it is touched. Nothing moves with motion reduced, out of sight, or once nobody touches the
// page (D93); without this script everything stands as it ends.
const root = document.documentElement;
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const still = () => reduced.matches || root.dataset.motion === "reduce";
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const all = (selector, within = document) => [...within.querySelectorAll(selector)];

/** Calls `then` the first time the element is well in sight. */
function reached(element, then, threshold = 0.45) {
  const seen = new IntersectionObserver(([now]) => {
    if (!now.isIntersecting) return;
    seen.disconnect();
    then();
  }, { threshold });
  seen.observe(element);
}

/** Goes through the values from one to the next in so many milliseconds each, until `stop()` says so. */
async function glide(through, ms, step, stop) {
  for (let i = 1; i < through.length; i++) {
    const [from, to] = [through[i - 1], through[i]];
    for (let start = performance.now(), k = 0; k < 1; ) {
      const now = await new Promise(requestAnimationFrame);
      if (stop()) return;
      k = Math.min(1, (now - start) / ms);
      step(from + (to - from) * (0.5 - Math.cos(k * Math.PI) / 2));
    }
  }
}

const door = document.querySelector("[data-door]");
if (door) {
  const year = door.querySelector("[data-year]");
  if (year && !still()) light(door, year);
  door.classList.add("is-ready");
  // Under a mouse the phones lean a little towards it.
  const fan = door.querySelector(".nw-fan");
  if (fan && matchMedia("(hover: hover)").matches) {
    door.addEventListener("pointermove", (e) => {
      if (still()) return;
      fan.style.setProperty("--px", ((e.clientX / innerWidth) * 2 - 1).toFixed(3));
      fan.style.setProperty("--py", ((e.clientY / innerHeight) * 2 - 1).toFixed(3));
    });
  }
}
for (const link of all('a[href="#changed"]')) {
  link.addEventListener("click", (e) => {
    e.preventDefault();
    document.getElementById("changed").scrollIntoView({ behavior: still() ? "auto" : "smooth" });
  });
}

/** The fireworks, on a canvas behind the words, and the year their sparks make. */
function light(sky, year) {
  const COLOURS = ["#ffd98a", "#fff3d2", "#a9c4ff", "#ffb7cb", "#a4f2dd"];
  const canvas = sky.insertBefore(document.createElement("canvas"), sky.firstChild);
  canvas.setAttribute("aria-hidden", "true");
  const pen = canvas.getContext("2d");
  const stars = all(".nw-of", year);
  const threads = all(".nw-thread", year);
  let [wide, high, sparks, before, inSight] = [0, 0, [], 0, true];
  sky.classList.add("is-playing");

  const size = () => {
    const scale = Math.min(devicePixelRatio || 1, 2);
    [wide, high] = [sky.clientWidth, sky.clientHeight];
    [canvas.width, canvas.height] = [wide * scale, high * scale];
    pen.setTransform(scale, 0, 0, scale, 0, 0);
  };
  const place = (star) => {
    const [box, at] = [sky.getBoundingClientRect(), star.parentNode.getScreenCTM()];
    return [at.e - box.left, at.f - box.top];
  };
  const go = () => {
    if (before) return;
    before = performance.now();
    requestAnimationFrame(frame);
  };
  const add = (...more) => {
    sparks.push(...more);
    go();
  };

  /** A rocket to a place, which opens there; what it leaves are sparks, and those with a star to go to. */
  function rocket(x, y, seeds = [], small = 1) {
    const from = [x + (Math.random() - 0.5) * 70, high + 8];
    add({ at: from, was: from, age: 0, life: 0.62 + 0.3 * small, colour: "#ffe9c2", wide: 1.8, move: (s, k) => [from[0] + (x - from[0]) * k, from[1] + (y - from[1]) * (1 - (1 - k) ** 2)], end: () => open(x, y, seeds, small) });
  }
  function open(x, y, seeds, small) {
    const colour = COLOURS[Math.floor(Math.random() * COLOURS.length)];
    const reach = Math.min(wide, 760) * 0.27 * small;
    const out = (angle, far) => (age) => [x + Math.cos(angle) * far * (1 - Math.exp(-2.9 * age)), y + Math.sin(angle) * far * (1 - Math.exp(-2.9 * age)) + 34 * age * age];
    const many = Math.round((seeds.length ? 46 : 38) * (0.6 + 0.4 * small));
    for (let i = 0; i < many; i++) {
      const path = out((i / many) * 2 * Math.PI + Math.random() * 0.2, reach * (0.45 + Math.random() * 0.75));
      add({ at: [x, y], was: [x, y], age: 0, life: 0.9 + Math.random() * 0.8, colour: i % 5 ? colour : "#ffffff", wide: 1.9, move: (s) => path(s.age) });
    }
    for (const star of seeds) {
      const goal = place(star);
      const path = out(Math.atan2(goal[1] - y, goal[0] - x) + (Math.random() - 0.5), reach);
      add({
        at: [x, y], was: [x, y], age: 0, life: 1.15 + Math.random() * 0.5, colour: "#fff3d2", wide: 2.6, keeps: true,
        move: (s, k) => { const [e, p] = [k * k * (3 - 2 * k), path(s.age)]; return [p[0] + (goal[0] - p[0]) * e, p[1] + (goal[1] - p[1]) * e]; },
        end: () => star.classList.add("is-lit"),
      });
    }
  }
  function frame(now) {
    const dt = Math.min(0.05, (now - before) / 1000);
    before = now;
    pen.clearRect(0, 0, wide, high);
    pen.globalCompositeOperation = "lighter";
    pen.lineCap = "round";
    const over = [];
    for (const s of sparks) {
      s.age += dt;
      const k = Math.min(1, s.age / s.life);
      s.was = s.at;
      s.at = s.move(s, k);
      pen.globalAlpha = s.keeps ? 1 : Math.max(0, 1 - k ** 2.2);
      pen.strokeStyle = s.colour;
      pen.lineWidth = s.wide * (s.keeps ? 1 : 1.15 - k * 0.7);
      pen.beginPath();
      pen.moveTo(s.was[0] - (s.at[0] - s.was[0]) * 1.6, s.was[1] - (s.at[1] - s.was[1]) * 1.6);
      pen.lineTo(s.at[0] + 0.01, s.at[1]);
      pen.stroke();
      if (k >= 1) over.push(s);
    }
    if (over.length) {
      sparks = sparks.filter((s) => !over.includes(s));
      for (const s of over) s.end?.();
    }
    if (sparks.length) requestAnimationFrame(frame);
    else {
      pen.clearRect(0, 0, wide, high);
      before = 0;
    }
  }

  async function play() {
    size();
    const digits = Math.max(...stars.map((star) => Number(star.dataset.digit))) + 1;
    for (let d = 0; d < digits; d++) {
      const mine = stars.filter((star) => Number(star.dataset.digit) === d);
      const [xs, ys] = [0, 1].map((axis) => mine.map((star) => place(star)[axis]));
      rocket((Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2, mine);
      await wait(330);
    }
    await wait(2350);
    for (const star of stars) star.classList.add("is-lit"); // whatever a busy phone left out
    for (const thread of threads) {
      thread.classList.add("is-drawn");
      await wait(24);
    }
    // A few more, further away, then the sky is quiet until it is touched.
    for (let i = 0; i < 5; i++) {
      await wait(900 + Math.random() * 1500);
      if (inSight && !document.hidden && !("rest" in root.dataset)) rocket(wide * (0.08 + Math.random() * 0.84), high * (0.08 + Math.random() * 0.4), [], 0.55);
    }
  }
  new IntersectionObserver(([seen]) => { inSight = seen.isIntersecting; }).observe(sky);
  addEventListener("resize", size);
  sky.addEventListener("click", (e) => {
    if (e.target.closest("a, button") || still()) return;
    const box = sky.getBoundingClientRect();
    navigator.vibrate?.(10);
    open(e.clientX - box.left, e.clientY - box.top, [], 0.8);
  });
  document.fonts.ready.then(play); // the words above it in place, so the stars are where they stay
}

// The star at the head of each chapter is lit as one comes to it.
if (!still()) {
  for (const mark of all(".nw-mark")) {
    if (mark.getBoundingClientRect().top < innerHeight) continue;
    mark.classList.add("is-dim");
    reached(mark, () => mark.classList.remove("is-dim"), 1);
  }
}

// The app as it was and as it is, a pane of glass between the two.
for (const then of all("[data-then]")) {
  const cut = then.querySelector("[data-cut]");
  const range = cut.querySelector("input");
  const [was, now] = ["[data-old]", "[data-new]"].map((s) => cut.querySelector(s));
  const picks = all(".nw-pick", then);
  const told = all(".nw-told p", then);
  let touched = false;
  let [held, from] = [false, 0];
  const at = (share) => {
    const c = Math.max(0, Math.min(1, share));
    range.value = c * 100;
    cut.style.setProperty("--c", c.toFixed(4));
  };
  const under = (e) => {
    const box = cut.getBoundingClientRect();
    return (e.clientX - box.left) / box.width;
  };
  const hold = (e) => {
    held = touched = true;
    cut.classList.add("is-held");
    cut.setPointerCapture(e.pointerId);
  };
  const free = () => {
    held = false;
    cut.classList.remove("is-held");
  };
  range.addEventListener("input", () => { touched = true; at(range.value / 100); });
  cut.addEventListener("pointerdown", (e) => {
    if (e.button) return;
    from = e.clientX;
    if (e.pointerType === "mouse") { hold(e); at(under(e)); }
  });
  cut.addEventListener("pointermove", (e) => {
    // A finger that goes up or down scrolls the page; one that goes across takes the glass.
    if (!held && e.pointerType !== "mouse" && Math.abs(e.clientX - from) > 5) hold(e);
    if (held) at(under(e));
  });
  cut.addEventListener("pointerup", (e) => {
    if (!held) {
      touched = true;
      const to = under(e);
      if (still()) at(to);
      else glide([range.value / 100, to], 320, at, () => held);
    }
    free();
  });
  cut.addEventListener("pointercancel", free);

  picks.forEach((pick, i) => pick.addEventListener("click", async () => {
    for (const one of picks) one.setAttribute("aria-pressed", String(one === pick));
    told.forEach((p, n) => { p.hidden = n !== i; });
    const row = pick.parentElement; // along the row alone: the page stays where it is
    const [mine, its] = [pick.getBoundingClientRect(), row.getBoundingClientRect()];
    row.scrollBy({ left: mine.left - its.left - (its.width - mine.width) / 2, behavior: still() ? "auto" : "smooth" });
    const next = [pick.dataset.was, pick.dataset.is].map((src) => Object.assign(new Image(), { src }));
    await Promise.all(next.map((image) => image.decode().catch(() => {})));
    if (pick.getAttribute("aria-pressed") !== "true") return; // another was tapped meanwhile
    [was.src, now.src] = next.map((image) => image.src);
    cut.classList.add("is-turning");
    setTimeout(() => cut.classList.remove("is-turning"), 460);
    if (!still() && !held) glide([range.value / 100, 0.86, 0.3], 620, at, () => held);
  }));
  if (!still()) reached(cut, () => glide([0.5, 0.88, 0.14, 0.5], 760, at, () => touched), 0.6);
}

// Today in the look one touches; until then it goes once through them.
for (const dress of all("[data-dress]")) {
  const screen = dress.querySelector(".nw-phone img");
  const beads = all("[data-look]", dress);
  let [touched, latest, inSight] = [false, null, false];
  const wear = async (bead) => {
    latest = bead;
    const next = Object.assign(new Image(), { src: bead.dataset.src });
    await next.decode().catch(() => {});
    if (latest !== bead) return;
    screen.src = next.src;
    for (const one of beads) one.setAttribute("aria-pressed", String(one === bead));
    dress.className = `nw-dress is-${bead.dataset.look} is-turning`;
    setTimeout(() => dress.classList.remove("is-turning"), 420);
  };
  for (const bead of beads) bead.addEventListener("click", () => { touched = true; wear(bead); });
  new IntersectionObserver(([seen]) => { inSight = seen.isIntersecting; }, { threshold: 0.3 }).observe(dress);
  if (!still()) {
    reached(dress, async () => {
      for (const bead of [...beads.slice(1), beads[0]]) {
        await wait(1900);
        if (touched || "rest" in root.dataset) return;
        if (inSight && !document.hidden) await wear(bead);
      }
    }, 0.4);
  }
}

// The levels, one constellation after another: each lights its stars as it comes.
for (const levels of all("[data-levels]")) {
  const range = levels.querySelector("input");
  const say = levels.querySelector("[data-level-say]");
  const figures = all(".nw-level", levels);
  let touched = false;
  const show = (n) => {
    range.value = n;
    say.textContent = say.dataset.said.replace("{n}", n);
    figures.forEach((figure, i) => { figure.hidden = i !== n - 1; });
  };
  range.addEventListener("input", () => { touched = true; show(Number(range.value)); });
  if (!still()) {
    reached(levels, async () => {
      for (let n = 1; n <= 8 && !touched; n++) {
        show(n);
        await wait(620);
      }
    }, 0.5);
  }
}

// A face touched is the one shown large.
for (const faces of all("[data-faces]")) {
  const shown = faces.querySelector("[data-face]");
  const heads = all(".nw-head", faces);
  for (const head of heads) {
    head.addEventListener("click", () => {
      for (const one of heads) one.setAttribute("aria-pressed", String(one === head));
      shown.src = head.querySelector("img").src;
      if (!still()) shown.animate([{ transform: "scale(0.9) rotate(-3deg)" }, { transform: "none" }], { duration: 520, easing: "cubic-bezier(0.3, 1.7, 0.5, 1)" });
    });
  }
}

// A semester's sky, week by week: a topic lights when it is tested, grows as it holds, reddens when left too long.
for (const semester of all("[data-semester]")) {
  const range = semester.querySelector("input");
  const say = semester.querySelector("[data-week-say]");
  const topics = all(".nw-topic", semester);
  const threads = all(".sky-thread", semester);
  let [touched, shown] = [false, 0];
  const show = (week) => {
    if (week === shown) return;
    shown = week;
    range.value = week;
    say.textContent = say.dataset.said.replace("{n}", week);
    topics.forEach((topic, i) => {
      const age = week - 1 - Number(topic.dataset.week);
      const red = i % 6 === 4 && age === 4;
      topic.classList.toggle("is-ahead", age < 0);
      topic.classList.toggle("is-young", age === 0 || red);
      topic.classList.toggle("is-grown", (age === 1 || age === 2) && !red);
      topic.classList.toggle("is-red", red);
    });
    for (const thread of threads) thread.classList.toggle("is-ahead", Number(thread.dataset.week) > week - 1);
  };
  range.addEventListener("input", () => { touched = true; show(Number(range.value)); });
  show(Number(range.max));
  if (!still()) {
    reached(semester, async () => {
      for (let week = 1; week <= Number(range.max) && !touched; week++) {
        show(week);
        await wait(300);
      }
    }, 0.5);
  }
}

// The tips, one after another until one is touched; then a tap on the right goes on, on the left back, and the row is
// drawn sideways with a finger as it is in the app.
for (const stories of all("[data-stories]")) {
  const reel = stories.querySelector(".nw-reel");
  const tips = all(".nw-tip", reel);
  const bars = all(".nw-bars i", stories);
  let [now, touched, inSight, from] = [0, false, false, 0];
  const mark = (n) => {
    now = n;
    bars.forEach((bar, i) => { bar.className = i < n ? "is-past" : i === n ? "is-now" : ""; });
    tips.forEach((tip, i) => tip.classList.toggle("is-here", i === n));
  };
  const go = (n) => reel.scrollTo({ left: tips[n].offsetLeft - tips[0].offsetLeft, behavior: still() ? "auto" : "smooth" });
  const touch = () => {
    touched = true;
    stories.classList.remove("is-going");
  };
  if (!still()) reel.classList.add("is-alive");
  mark(0);
  const seen = new IntersectionObserver((entries) => {
    for (const entry of entries) if (entry.isIntersecting) mark(tips.indexOf(entry.target));
  }, { root: reel, threshold: 0.6 });
  for (const tip of tips) seen.observe(tip);
  reel.addEventListener("pointerdown", (e) => { from = e.clientX; touch(); });
  reel.addEventListener("keydown", touch);
  reel.addEventListener("click", (e) => {
    if (Math.abs(e.clientX - from) > 8) return;
    const box = reel.getBoundingClientRect();
    go((now + (e.clientX - box.left < box.width * 0.34 ? tips.length - 1 : 1)) % tips.length);
  });
  new IntersectionObserver(([it]) => { inSight = it.isIntersecting; }, { threshold: 0.3 }).observe(stories);
  if (!still()) {
    reached(stories, async () => {
      stories.classList.add("is-going");
      while (!touched && now < tips.length - 1) {
        await wait(3600);
        if (touched || "rest" in root.dataset) break;
        if (inSight && !document.hidden) go(now + 1);
      }
      stories.classList.remove("is-going");
    }, 0.5);
  }
}

// A day to pour: a part's layer is as tall as its share of the day; what is touched rises. A whole day stands a little
// under the brim, and more than one (each answer at its most is twenty-five hours) makes every layer a little thinner
// and is said. It fills by itself once, as one comes to it.
for (const pour of all("[data-pour]")) {
  const glass = pour.querySelector(".nw-vial");
  const full = 24 * 60;
  const held = new Map();
  const [fits, over] = ["[data-pour-fits]", "[data-pour-over]"].map((s) => pour.querySelector(s));
  const level = (part, minutes) => {
    held.set(part, minutes);
    const sum = [...held.values()].reduce((a, b) => a + b, 0);
    for (const [name, m] of held) glass.querySelector(`[data-layer="${name}"]`).style.setProperty("--h", ((94 * m) / Math.max(full, sum)).toFixed(2));
    fits.hidden = sum > full;
    over.hidden = sum <= full;
  };
  const slosh = () => {
    glass.classList.remove("is-slosh");
    void glass.offsetWidth; // so that the same movement begins again
    glass.classList.add("is-slosh");
  };
  let touched = false;
  const layers = all("[data-layer]", glass).reverse();
  for (const row of all("[data-part]", pour)) {
    for (const answer of all("button", row)) {
      answer.addEventListener("click", () => {
        touched = true;
        for (const one of all("button", row)) one.setAttribute("aria-pressed", String(one === answer));
        level(row.dataset.part, Number(answer.dataset.minutes));
        slosh();
        navigator.vibrate?.(8);
      });
    }
  }
  const fill = (layer) => level(layer.dataset.layer, Number(pour.querySelector(`[data-part="${layer.dataset.layer}"] [aria-pressed="true"]`)?.dataset.minutes ?? layer.dataset.minutes));
  if (still()) layers.forEach(fill);
  else {
    for (const layer of layers) level(layer.dataset.layer, 0);
    reached(glass, async () => {
      for (const layer of layers) {
        fill(layer);
        slosh();
        if (!touched) await wait(420);
      }
    }, 0.5);
  }
}

// The made-up exchange with Spark: one more question, and its answer to yours.
for (const talk of all("[data-talk]")) {
  const come = (element) => {
    element.hidden = false;
    for (const said of [element, ...all(".nw-said", element)]) if (said.matches(".nw-said") && !said.hidden) said.classList.add("is-new");
  };
  const more = talk.querySelector("[data-more]");
  more.addEventListener("click", () => {
    more.parentElement.hidden = true;
    come(talk.querySelector("[data-round]"));
  });
  for (const answer of all("[data-answer]", talk)) {
    answer.addEventListener("click", () => {
      const right = answer.dataset.answer === "1";
      for (const one of all("[data-answer]", talk)) one.setAttribute("aria-pressed", String(one === answer));
      talk.querySelector("[data-right]").hidden = !right;
      talk.querySelector("[data-wrong]").hidden = right;
      come(talk.querySelector("[data-reply]"));
    });
  }
}
