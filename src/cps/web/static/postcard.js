// D320: a session's postcard sent as a picture. The print is drawn again on this device by the place's own
// scene (places.js), sharper than the picture the page shows, on its paper with the words the page has under
// it; then handed to the device's share sheet, or saved where there is none. It is made as the page opens,
// so that the tap finds it ready: a phone opens its share sheet only at once after a tap. Nothing is sent
// anywhere by the app. Without this script the button is not shown.
import { t } from "./i18n.js";
import { print } from "./places.js";
import { toast } from "./ui.js";

const card = document.getElementById("postcard");
const button = document.getElementById("send-postcard");
const W = 1080;
const EDGE = 44;

function lines(c, words, width) {
  const out = [""];
  for (const word of words.split(" ")) {
    const longer = `${out.at(-1)} ${word}`.trim();
    if (c.measureText(longer).width <= width || !out.at(-1)) out[out.length - 1] = longer;
    else out.push(word);
  }
  return out;
}

async function make() {
  const hand = getComputedStyle(card.querySelector("figcaption"));
  const plain = getComputedStyle(card.querySelector("small"));
  const words = card.querySelector("figcaption").textContent.trim();
  const when = card.querySelector("small").textContent.trim();
  const writing = `${hand.fontWeight} 78px ${hand.fontFamily}`;
  await document.fonts.load(writing, words).catch(() => {}); // else the next hand of the list
  const picture = print(button.dataset.scene, Number(button.dataset.seen), W - 2 * EDGE);
  const canvas = document.createElement("canvas");
  const c = canvas.getContext("2d");
  c.font = writing;
  const said = lines(c, words, W - 2 * EDGE - 24);
  canvas.width = W;
  canvas.height = EDGE + picture.height + 40 + said.length * 82 + 24 + 34 + EDGE;
  c.fillStyle = getComputedStyle(card).backgroundColor;
  c.fillRect(0, 0, W, canvas.height);
  c.drawImage(picture, EDGE, EDGE);
  c.fillStyle = hand.color;
  c.font = writing;
  c.textBaseline = "top";
  let y = EDGE + picture.height + 40;
  for (const line of said) {
    c.fillText(line, EDGE + 12, y);
    y += 82;
  }
  c.fillStyle = plain.color;
  c.font = `500 30px ${plain.fontFamily}`;
  c.fillText(when, EDGE + 12, y + 16);
  const blob = await new Promise((done, fail) => canvas.toBlob((b) => (b ? done(b) : fail(new Error("no picture"))), "image/png"));
  return new File([blob], button.dataset.name, { type: "image/png" });
}

if (card && button) {
  const ready = make();
  ready.then(() => (button.hidden = false), () => {}); // no picture, no button
  button.addEventListener("click", async () => {
    try {
      const file = await ready;
      if (navigator.canShare?.({ files: [file] })) return void (await navigator.share({ files: [file] }));
      const link = document.createElement("a");
      link.href = URL.createObjectURL(file);
      link.download = file.name;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 4000);
      toast(t("Saved: your postcard is among your downloads."));
    } catch (error) {
      if (error?.name !== "AbortError") toast(t("That did not work. Try again."), { bad: true }); // else the sheet was closed
    }
  });
}
