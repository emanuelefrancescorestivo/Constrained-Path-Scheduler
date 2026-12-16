// D221: a share card made into a picture on the device. The card is the server's own SVG (the
// page's Content-Security-Policy allows images from here only), drawn on a canvas as a PNG of
// 1080 by 1920, then handed to the device's share sheet with the picture, or saved when there
// is none. Layout only: what a card says comes from the server. Without this script, the page's
// links open each card as its image.
// D224: "Your photo": the student's picture, read from the file they pick (createImageBitmap,
// no address, nothing sent), drawn to fill the card, the server's words laid over it.
import { t } from "./i18n.js";

const W = 1080;
const H = 1920;

async function picture(src) {
  const image = new Image();
  image.src = src;
  await image.decode();
  return image;
}

// The picture fills the card as a photo fills a story: scaled to cover, centred, cropped.
function cover(context, bitmap) {
  const scale = Math.max(W / bitmap.width, H / bitmap.height);
  const width = bitmap.width * scale;
  const height = bitmap.height * scale;
  context.drawImage(bitmap, (W - width) / 2, (H - height) / 2, width, height);
}

const photo = document.querySelector("[data-show-photo]");
let photoChosen = false;
if (photo) {
  const canvas = photo.querySelector("[data-show-canvas]");
  const context = canvas.getContext("2d");
  const overlay = picture(photo.dataset.overlay);
  const paint = async (bitmap) => {
    context.fillStyle = "#6f5e4c"; // a desk's brown under the words until a photo is chosen
    context.fillRect(0, 0, W, H);
    if (bitmap) cover(context, bitmap);
    context.drawImage(await overlay, 0, 0, W, H);
  };
  photo.hidden = false;
  document.querySelector("[data-show-nophoto]")?.remove();
  paint(null).catch(() => {});
  photo.querySelector("[data-show-pick]").addEventListener("change", async (event) => {
    const file = event.target.files && event.target.files[0];
    if (!file) return;
    try {
      const bitmap = await createImageBitmap(file);
      await paint(bitmap);
      bitmap.close();
      photoChosen = true;
    } catch {
      const status = photo.closest("figure").querySelector("[data-show-status]");
      if (status) status.textContent = t("This photo could not be read: try another.");
    }
  });
}

// D254 (the owner, on the day's recap: "one should be able to upload an image if they wish"): one
// photo behind every recap card, read from the file picked (nothing sent), each card's words drawn
// over it from its sticker ground ("clear"), whichever ground the page shows.
const recapPhoto = document.querySelector("[data-recap-photo]");
if (recapPhoto) {
  recapPhoto.hidden = false;
  recapPhoto.querySelector("[data-recap-pick]").addEventListener("change", async (event) => {
    const file = event.target.files && event.target.files[0];
    if (!file) return;
    const status = recapPhoto.querySelector("[data-show-status]");
    try {
      const bitmap = await createImageBitmap(file);
      for (const figure of document.querySelectorAll(".recap-card")) {
        const image = figure.querySelector("img");
        const button = figure.querySelector("[data-show-src]");
        if (!image || !button) continue;
        const words = await picture(button.dataset.showSrc.replace(/([?&]bg=)[a-z]+/, "$1clear"));
        let canvas = figure.querySelector("[data-show-canvas]");
        if (!canvas) {
          canvas = document.createElement("canvas");
          canvas.width = W;
          canvas.height = H;
          canvas.className = "show-canvas";
          canvas.dataset.showCanvas = "";
          canvas.setAttribute("aria-label", image.alt);
          image.after(canvas);
          image.hidden = true;
        }
        const context = canvas.getContext("2d");
        cover(context, bitmap);
        context.drawImage(words, 0, 0, W, H);
      }
      bitmap.close();
      if (status) status.textContent = "";
    } catch {
      if (status) status.textContent = t("This photo could not be read: try another.");
    }
  });
}

for (const button of document.querySelectorAll("[data-show-src]")) {
  const status = button.closest("figcaption").querySelector("[data-show-status]");
  button.hidden = false;
  button.addEventListener("click", async () => {
    // Looked for at the click: a recap card gets its canvas once a photo is chosen (D254).
    const own = button.closest("figure").querySelector("[data-show-canvas]");
    if (own && photo && photo.contains(own) && !photoChosen) {
      if (status) status.textContent = t("Choose a photo first.");
      return;
    }
    button.disabled = true;
    try {
      let canvas = own;
      if (!canvas) {
        canvas = document.createElement("canvas");
        canvas.width = W;
        canvas.height = H;
        canvas.getContext("2d").drawImage(await picture(button.dataset.showSrc), 0, 0, W, H);
      }
      const blob = await new Promise((done) => canvas.toBlob(done, "image/png"));
      const file = new File([blob], button.dataset.showName, { type: "image/png" });
      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        await navigator.share({ files: [file] });
      } else {
        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download = button.dataset.showName;
        document.body.append(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(link.href), 4000);
      }
      if (status) status.textContent = "";
    } catch (error) {
      if (error && error.name === "AbortError") return; // the share sheet was closed
      if (status) status.textContent = t("The picture could not be made: open the image instead.");
    } finally {
      button.disabled = false;
    }
  });
}
