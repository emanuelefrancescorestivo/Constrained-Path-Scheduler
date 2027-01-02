// The focus page before a session (DECISIONS.md D320): the place chosen moves over the form, and "Let's go"
// starts its sound in the tap itself (a phone plays one only from a tap) and turns this page into the running
// one without leaving it, or the sound would stop as it starts. Without this script the form starts the
// session and its page opens. Layout and sound only: what a choice means is decided by the server.
import { t } from "./i18n.js";
import { resting, still, transition } from "./motion.js";
import { centre, stage } from "./places.js";
import { arm, hear, hush, mix } from "./sound.js";
import { offer, toast } from "./ui.js";

const form = document.querySelector("form.focus-start");
const canvas = document.getElementById("start-scene");
// Drawn as it is half way through, in its best light; at rest while the page is read (D93).
const place = canvas && stage(canvas, () => ({ p: 0.5, still: still() || resting() }));

centre(form?.querySelector(".place-tiles"));

const chosen = (name) => form.querySelector(`input[name="${name}"]:checked`);
form?.addEventListener("change", (event) => {
  if (event.target.name === "scene") place?.show(event.target.value);
});

form?.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (form.dataset.going) return;
  form.dataset.going = "1";
  const sound = chosen("sound")?.value ?? "off";
  if (sound !== "off") hear(mix(chosen("scene").dataset.sound, sound));
  else if (chosen("bell")?.value === "always") arm(); // D323: it rings in silence too
  const button = event.submitter ?? form.querySelector(".focus-go"); // on a phone, the bar's own (D331)
  const busy = setTimeout(() => button.classList.add("busy"), 150);
  try {
    const body = new URLSearchParams(new FormData(form));
    if (button.name) body.append(button.name, button.value); // D418: in a room, with its link to send
    const answer = await fetch(form.action, { method: "POST", body });
    const page = new DOMParser().parseFromString(await answer.text(), "text/html");
    if (!answer.ok || !page.querySelector("main.live")) {
      hush(0.2);
      toast(page.querySelector("main p")?.textContent.trim() || t("That did not work. Try again."), { bad: true });
      return;
    }
    await transition(() => {
      document.title = page.title;
      document.head.querySelectorAll('meta[name="theme-color"]').forEach((meta) => meta.remove());
      document.head.append(...page.head.querySelectorAll('meta[name="theme-color"]'));
      for (const { name } of [...document.body.attributes]) document.body.removeAttribute(name);
      for (const { name, value } of page.body.attributes) document.body.setAttribute(name, value);
      document.body.replaceChildren(...page.body.childNodes);
      history.replaceState(null, "", answer.url);
      scrollTo(0, 0);
    });
    offer(document);
    await import("./focus.js");
  } catch {
    hush(0.2);
    toast(t("No connection to the server. Try again."), { bad: true });
  } finally {
    clearTimeout(busy);
    button.classList.remove("busy");
    delete form.dataset.going;
  }
});
