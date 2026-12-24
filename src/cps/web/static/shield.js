// The shield's page (DECISIONS.md D321): the address copied in the same tap that opens the shortcut, and
// the trial followed. The student leaves this page to open one of their apps, so the answer is asked for
// again as soon as they are back, and every few seconds while they are here.
import { offer } from "./ui.js";

document.addEventListener("click", (event) => {
  const link = event.target.closest("[data-copy-then]");
  if (!link || !navigator.clipboard) return; // without it the address below is copied by hand
  event.preventDefault();
  const go = () => window.location.assign(link.href);
  navigator.clipboard.writeText(document.querySelector(link.dataset.copyThen).value).then(go, go);
});

let asking = false;
async function look() {
  const step = document.querySelector("#shield-try[data-waiting]");
  if (!step || document.hidden || asking) return;
  asking = true;
  try {
    const state = await (await fetch(step.dataset.waiting)).json();
    if (state.proved || !state.trying) {
      const page = new DOMParser().parseFromString(await (await fetch(window.location.href)).text(), "text/html");
      const now = document.importNode(page.getElementById("shield-try"), true);
      step.replaceWith(now);
      offer(now);
    }
  } catch {
    /* offline for a moment: asked again */
  } finally {
    asking = false;
  }
}
setInterval(look, 2500);
document.addEventListener("visibilitychange", look);
