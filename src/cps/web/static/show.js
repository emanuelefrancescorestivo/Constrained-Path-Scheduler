// The posters for a story on the Share page, and the one on a session's own page (DECISIONS.md D420, D233). Each is
// drawn small as it comes near the screen, and whole, 1080 by 1920, when it is shared. Everything stays on the device:
// no picture is sent, nor the photo put under the receipt.
import { send, shares } from "./handover.js";
import { t } from "./i18n.js";
import { draw, ready } from "./posters.js";

const SMALL = 540; // dots across on the page

const near = new IntersectionObserver(
  (entries) => {
    for (const { isIntersecting, target } of entries) {
      if (!isIntersecting) continue;
      near.unobserve(target);
      target.dispatchEvent(new Event("near"));
    }
  },
  { rootMargin: "500px" },
);

function poster(item) {
  const { poster: facts, by, body } = item.dataset;
  const card = { ...JSON.parse(facts), by, body };
  const canvas = item.querySelector("canvas");
  const how = { till: "ember", photo: null };
  const ways = item.querySelector(".poster-ways");
  const said = item.querySelector(".poster-said");
  let parts;
  const paint = async (on, wide) => {
    draw(on, card, { ...(await (parts ||= ready(card))), ...how }, wide);
    return on;
  };
  const again = () => {
    for (const b of item.querySelectorAll("[data-scene]")) b.setAttribute("aria-pressed", String(b.dataset.scene === card.scene));
    for (const b of item.querySelectorAll("[data-till]")) b.setAttribute("aria-pressed", String(!how.photo && b.dataset.till === how.till));
    item.querySelector("[data-own]")?.setAttribute("aria-pressed", String(Boolean(how.photo)));
    canvas.setAttribute("aria-label", card.words || "");
    return paint(canvas, SMALL);
  };
  canvas.setAttribute("role", "img");
  canvas.hidden = false;
  canvas.addEventListener("near", again, { once: true });
  near.observe(canvas);

  const button = item.querySelector("[data-send]");
  if (!button) return;
  item.classList.add("is-drawn"); // its words are in the picture now
  button.hidden = false;
  if (!shares()) button.querySelector("span").textContent = t("Save the picture");
  button.addEventListener("click", async () => {
    button.disabled = true;
    said.textContent = await send(() => paint(document.createElement("canvas")));
    button.disabled = false;
  });
  if (!ways) return;
  ways.hidden = false;
  ways.addEventListener("click", ({ target }) => {
    const { scene, where, till, own } = target.closest("button")?.dataset || {};
    if (own !== undefined) return file.click(); // asked for again at each tap, to change it
    if (scene) {
      Object.assign(card, { scene, where, words: card.words.replace(card.where, where) });
      const link = document.querySelector("[data-link-scene]");
      if (link) link.value = scene; // the page a link shows is in the same place
    } else if (till) {
      how.photo?.close();
      Object.assign(how, { till, photo: null });
    } else return;
    again();
  });
  const file = item.querySelector("[data-photo]");
  file?.addEventListener("change", async () => {
    const [chosen] = file.files;
    file.value = "";
    if (!chosen) return;
    said.textContent = "";
    try {
      const photo = await createImageBitmap(chosen);
      how.photo?.close();
      how.photo = photo;
      again();
    } catch {
      said.textContent = t("This photo could not be read: try another.");
    }
  });
}

for (const item of document.querySelectorAll("[data-poster]")) poster(item);
// An address that names one (#day, #league) leads to it, now that each has its height.
if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView({ block: "center", inline: "center" });
