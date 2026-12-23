// A card's form on a phone (DECISIONS.md D291): the keys that write mathematics, the preview
// that typesets a side as the review will, and a photo per side made smaller on the device.
//
// - "Formula" opens a row of keys under a side. A key writes its LaTeX where the cursor is, inside
//   `$…$` (opened for it when the cursor is outside one), and leaves the cursor where the next thing
//   goes (`|` in the key's text). The keys never take the focus, so the phone's keyboard stays up.
// - Once a side holds mathematics, the server draws it as the review will (`/cards/preview`),
//   a moment after the typing stops.
// - A photo chosen shows as a small picture, and the form sends it redrawn as a JPEG at most
//   1600 px on a side: smaller, and without its metadata (the phone's position among it), as the
//   session's photos (log.js, D18).
//
// Without this script the form sends the words, LaTeX typed by hand and the photos as they are.
import { t } from "./i18n.js";
import { toast } from "./ui.js";

const MAX_SIDE = 1600;
const THUMB = 160;
const MATHS = /[$\\^_]/;

for (const form of document.querySelectorAll("form[data-preview]")) {
  wire(form);
}

function wire(form) {
  for (const button of form.querySelectorAll("[data-math-open]")) {
    button.hidden = false;
    const keys = form.querySelector(`[data-math-keys="${button.dataset.mathOpen}"]`);
    button.addEventListener("click", () => {
      const open = keys.hidden;
      keys.hidden = !open;
      button.setAttribute("aria-expanded", String(open));
      document.getElementById(button.dataset.mathOpen).focus();
    });
  }

  for (const keys of form.querySelectorAll("[data-math-keys]")) {
    const field = document.getElementById(keys.dataset.mathKeys);
    // The key is pressed without taking the focus: the field keeps its cursor and its keyboard.
    keys.addEventListener("pointerdown", (event) => {
      if (event.target.closest(".math-key")) event.preventDefault();
    });
    keys.addEventListener("click", (event) => {
      const key = event.target.closest(".math-key");
      if (key) write(field, key.dataset.insert);
    });
  }

  for (const field of form.querySelectorAll("[data-card-side]")) {
    const preview = document.getElementById(`${field.id}-preview`);
    let timer = 0;
    let asked = 0;
    const draw = async () => {
      const text = field.value;
      if (!MATHS.test(text) || !form.dataset.preview) {
        preview.hidden = true;
        return;
      }
      const mine = ++asked;
      try {
        const answer = await fetch(form.dataset.preview, { method: "POST", body: new URLSearchParams({ text }) });
        if (!answer.ok || mine !== asked) return;
        preview.innerHTML = await answer.text(); // the server's own markup: the words escaped, MathML
        preview.hidden = false;
      } catch {
        preview.hidden = true;
      }
    };
    field.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(draw, 350);
    });
    if (field.value) draw();
  }

  for (const input of form.querySelectorAll(".photo-input")) {
    input.addEventListener("change", () => thumb(input));
  }

  form.addEventListener("submit", async (event) => {
    const inputs = [...form.querySelectorAll(".photo-input")].filter((i) => i.files.length);
    if (!inputs.length || !window.createImageBitmap) return; // the plain form sends them
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    button.disabled = true;
    try {
      const data = new FormData(form);
      for (const input of inputs) {
        data.set(input.name, await shrink(input.files[0]), "photo.jpg");
      }
      const answer = await fetch(form.action, { method: "POST", body: data });
      if (answer.redirected) {
        window.location.assign(answer.url);
        return;
      }
      const page = new DOMParser().parseFromString(await answer.text(), "text/html");
      const alert = page.querySelector(".alert");
      toast(alert ? alert.textContent.trim() : t("That did not work. Try again."), { bad: true });
    } catch {
      toast(t("A photo could not be read. Try a JPEG or a PNG."), { bad: true });
    } finally {
      button.disabled = false;
    }
  });
}

// The key's LaTeX where the cursor is, inside `$…$`; the cursor where the key's `|` was. `all`: the
// field holds mathematics alone (a gap's piece, D307), so no `$` is written.
export function write(field, snippet, all = false) {
  const start = field.selectionStart ?? field.value.length;
  const end = field.selectionEnd ?? start;
  const before = field.value.slice(0, start);
  const inside = all || (before.replace(/\\\$/g, "").match(/\$/g) || []).length % 2 === 1;
  let text = snippet;
  if (!inside && !snippet.startsWith("$")) text = `$${snippet.trimEnd()}$`;
  const at = text.indexOf("|");
  const caret = at >= 0 ? at : text.endsWith("$") && !inside ? text.length - 1 : text.length;
  text = text.replace("|", "");
  // The selected words go where the cursor was meant to be: a word selected and "√" gives √word.
  const chosen = field.value.slice(start, end);
  field.value = before + text.slice(0, caret) + chosen + text.slice(caret) + field.value.slice(end);
  const place = start + caret + chosen.length;
  field.setSelectionRange(place, place);
  field.dispatchEvent(new Event("input", { bubbles: true }));
}

async function shrink(file) {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
}

// A small picture of the photo chosen, drawn on a canvas: the page's rules let images come
// from this site only, so a picture of the file itself could not be shown.
async function thumb(input) {
  const canvas = document.getElementById(`${input.dataset.photoFor}-thumb`);
  if (!canvas || !input.files.length || !window.createImageBitmap) return;
  try {
    const bitmap = await createImageBitmap(input.files[0]);
    const scale = Math.min(1, THUMB / Math.max(bitmap.width, bitmap.height));
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    canvas.hidden = false;
  } catch {
    canvas.hidden = true;
    toast(t("A photo could not be read. Try a JPEG or a PNG."), { bad: true });
  }
}
