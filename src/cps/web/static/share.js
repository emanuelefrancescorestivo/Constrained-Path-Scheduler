// The card to share (DECISIONS.md D376): chosen, seen growing, handed to the device's own share sheet. Everything is
// drawn and kept here: no picture, photo or word of it is sent to the server. What a card says is the server's.
import { t } from "./i18n.js";
import { COLOURS, LOOKS, SHAPES, draw, growing, shapeOf } from "./sharecard.js";
import { grow } from "./trace.js";

const KEPT = "cps-share";
const TAKES = 1900; // ms for a card to grow, however long the session
const still = matchMedia("(prefers-reduced-motion: reduce)");

// How the last card was made: the next one starts so.
function kept() {
  let how = {};
  try {
    how = JSON.parse(localStorage.getItem(KEPT) || "{}");
  } catch {
    // Without storage, each card starts plain.
  }
  return {
    look: LOOKS.includes(how.look) && how.look !== "photo" ? how.look : "ink",
    colour: how.colour in COLOURS ? how.colour : "ember",
    shape: how.shape in SHAPES && how.shape !== "sticker" ? how.shape : "story",
  };
}
function keep({ look, colour, shape }) {
  try {
    localStorage.setItem(KEPT, JSON.stringify({ look, colour, shape }));
  } catch {
    // Not kept, then.
  }
}

const ready = Promise.all([500, 700].map((w) => document.fonts.load(`${w} 40px "Plus Jakarta Sans"`))).catch(() => {});

const turns = new WeakMap();
// The canvas drawn, growing or at once; a new drawing stops the one before it.
async function show(canvas, data, how, moving) {
  const turn = (turns.get(canvas) || 0) + 1;
  turns.set(canvas, turn);
  await ready;
  if (turns.get(canvas) !== turn) return;
  if (!moving || still.matches) return draw(canvas, data, how);
  const frame = growing(canvas, data, how);
  let from = 0;
  const step = (now) => {
    if (turns.get(canvas) !== turn) return;
    from ||= now;
    const far = Math.min(1, (now - from) / TAKES);
    frame(1 - (1 - far) ** 2);
    if (far < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

const traceOf = (card) => grow(card.seed, card.arms, card.lit);
const said = (card) => [card.title, card.day, card.note, ...card.stats.map((s) => `${s.label} ${s.value}`)].filter(Boolean).join(", ");

// The picture whole, on a canvas of its own: the one on the page may still be growing.
async function picture(data, how) {
  await ready;
  const canvas = document.createElement("canvas");
  draw(canvas, data, how);
  return new Promise((done, not) => canvas.toBlob((blob) => (blob ? done(blob) : not(new Error("no picture"))), "image/png"));
}
const named = (blob) => new File([blob], "repetita.png", { type: "image/png" });
const shares = () => {
  try {
    return Boolean(navigator.canShare && navigator.canShare({ files: [new File([""], "a.png", { type: "image/png" })] }));
  } catch {
    return false;
  }
};

// Shared with the device's sheet, or saved where there is none: what to say of it.
async function send(data, how) {
  try {
    const blob = await picture(data, how);
    if (shares()) {
      await navigator.share({ files: [named(blob)] });
      return "";
    }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "repetita.png";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 4000);
    return t("Saved: the picture is among your downloads.");
  } catch (error) {
    return error && error.name === "AbortError" ? "" : t("The picture could not be made. Try again.");
  }
}

function page(root) {
  const cards = JSON.parse(root.dataset.cards).map((card) => ({ ...card, trace: null, words: card.title }));
  for (const card of cards) card.picked = new Set(card.stats.slice(0, 3).map((s) => s.key));
  const how = { ...kept(), photo: null };
  let card = cards.find((c) => c.what === root.dataset.what) || cards[0];
  const canvas = root.querySelector("canvas");
  const status = root.querySelector(".share-said");
  const legend = root.querySelector("[data-legend]");
  const title = root.querySelector("#share-title");
  const figures = root.querySelector("[data-figures]");
  const file = root.querySelector("[data-photo]");
  const copy = root.querySelector("[data-copy-card]");
  const all = (what) => root.querySelectorAll(`button[data-${what}]`);
  const data = () => ({
    ...card,
    trace: (card.trace ||= traceOf(card)),
    title: card.words.trim(),
    stats: card.stats.filter((s) => card.picked.has(s.key)),
  });

  function pressed() {
    for (const b of all("what")) b.setAttribute("aria-pressed", String(b.dataset.what === card.what));
    for (const b of all("look")) b.setAttribute("aria-pressed", String(b.dataset.look === how.look));
    for (const b of all("colour")) b.setAttribute("aria-pressed", String(b.dataset.colour === how.colour));
    for (const b of all("shape")) b.setAttribute("aria-pressed", String(b.dataset.shape === how.shape));
    root.querySelector("[data-shapes]").classList.toggle("is-off", how.look === "clear");
    root.querySelector(".share-stage").dataset.on = how.look;
    canvas.dataset.shape = shapeOf(how);
  }
  function paint(moving = false) {
    pressed();
    status.textContent = "";
    const now = data();
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", said(now));
    show(canvas, now, how, moving);
  }
  function choose(next) {
    card = next;
    title.value = card.words;
    figures.querySelectorAll("label").forEach((l) => l.remove());
    for (const s of card.stats) {
      const label = document.createElement("label");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.checked = card.picked.has(s.key);
      box.addEventListener("change", () => {
        if (box.checked) card.picked.add(s.key);
        else card.picked.delete(s.key);
        limit();
        paint();
      });
      label.append(box, ` ${s.label} · ${s.value}`);
      figures.append(label);
    }
    limit();
    paint(true);
    const { each } = data().trace;
    legend.textContent =
      each > 1
        ? t("Each segment is {n} minutes of study, each light something you recalled. No one else's looks the same.", { n: each })
        : t("Each segment is a minute of study, each light something you recalled. No one else's looks the same.");
  }
  // Three at most: with three chosen, the others wait.
  function limit() {
    for (const box of figures.querySelectorAll("input")) box.disabled = !box.checked && card.picked.size >= 3;
  }

  for (const b of all("what")) b.addEventListener("click", () => choose(cards.find((c) => c.what === b.dataset.what)));
  for (const what of ["colour", "shape"]) {
    for (const b of all(what)) {
      b.addEventListener("click", () => {
        how[what] = b.dataset[what];
        keep(how);
        paint();
      });
    }
  }
  for (const b of all("look")) {
    b.addEventListener("click", () => {
      // The photo is asked for when there is none, and again when its own button is tapped twice.
      if (b.dataset.look === "photo" && (!how.photo || how.look === "photo")) return file.click();
      how.look = b.dataset.look;
      keep(how);
      paint();
    });
  }
  file.addEventListener("change", async () => {
    const [chosen] = file.files;
    file.value = "";
    if (!chosen) return;
    try {
      const photo = await createImageBitmap(chosen);
      how.photo?.close();
      Object.assign(how, { photo, look: "photo" });
      paint();
    } catch {
      status.textContent = t("This photo could not be read: try another.");
    }
  });
  title.addEventListener("input", () => {
    card.words = title.value;
    paint();
  });

  const button = root.querySelector("[data-send]");
  if (!shares()) button.querySelector("span").textContent = t("Save the picture");
  button.addEventListener("click", async () => {
    button.disabled = true;
    status.textContent = await send(data(), how);
    button.disabled = false;
  });
  if (window.ClipboardItem && navigator.clipboard?.write) {
    copy.hidden = false;
    copy.addEventListener("click", async () => {
      try {
        // The promise itself, not its picture: Safari asks for the copy to start within the tap.
        await navigator.clipboard.write([new ClipboardItem({ "image/png": picture(data(), how) })]);
        status.textContent = t("Copied: paste it in your story.");
      } catch {
        status.textContent = t("The picture could not be copied: share it instead.");
      }
    });
  }
  document.querySelector("[data-share-plain]")?.remove();
  root.hidden = false;
  choose(card);

  // An older address leads to one of the cards below (#sky, #league, #day): they are opened for it.
  const more = document.querySelector("[data-share-more]");
  const reveal = () => {
    const at = location.hash.length > 1 && document.getElementById(location.hash.slice(1));
    if (!at || !more.contains(at)) return;
    more.open = true;
    at.scrollIntoView();
  };
  addEventListener("hashchange", reveal);
  reveal();
}

// The end of a session: its card grows, and Share hands it over without another page.
function ending(figure) {
  const card = JSON.parse(figure.dataset.traceCard);
  const how = { ...kept(), shape: "post" };
  if (how.look === "clear") how.look = "ink";
  const data = { ...card, trace: traceOf(card), stats: card.stats.slice(0, 3) };
  const canvas = figure.querySelector("canvas");
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", said(data));
  [canvas.width, canvas.height] = SHAPES.post;
  figure.hidden = false;
  // It grows when it is seen, not under the fold.
  const seen = new IntersectionObserver(
    (entries) => {
      if (!entries.some((e) => e.isIntersecting)) return;
      seen.disconnect();
      show(canvas, data, how, true);
    },
    { threshold: 0.4 },
  );
  seen.observe(canvas);
  const link = document.querySelector("[data-trace-share]");
  if (!link || !shares()) return;
  link.addEventListener("click", async (event) => {
    if (event.metaKey || event.ctrlKey) return;
    event.preventDefault();
    if (await send(data, { ...how, shape: kept().shape })) location.assign(link.href);
  });
}

const root = document.querySelector("[data-share]");
if (root) page(root);
const figure = document.querySelector("[data-trace-card]");
if (figure) ending(figure);
