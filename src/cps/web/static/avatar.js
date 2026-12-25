// The avatar's maker (DECISIONS.md D115, D351): one part at a time under the preview, as on a phone's own; and
// "Surprise me", which rolls through a few looks and stops on one, here, without another page. The preview follows
// what is checked by the style sheet alone, and nothing is kept until Save. Without this script every part is on
// the page, one after another, and Surprise me is a page of its own.
const form = document.querySelector(".av-maker");
const tabs = form.querySelector("[data-tabs]");
const parts = [...form.querySelectorAll("[data-tab]")];

function show(name) {
  for (const part of parts) part.hidden = part.dataset.tab !== name;
  for (const tab of tabs.children) tab.setAttribute("aria-pressed", String(tab.value === name));
  const now = tabs.querySelector('[aria-pressed="true"]');
  tabs.scrollTo({ left: now.offsetLeft - (tabs.clientWidth - now.offsetWidth) / 2, behavior: still() ? "auto" : "smooth" });
}

const still = () => document.documentElement.dataset.motion === "reduce" || matchMedia("(prefers-reduced-motion: reduce)").matches;

// A link to one choice (the rewards page's) opens its part; so does what is being tried on.
const asked = location.hash.startsWith("#av-") ? document.getElementById(location.hash.slice(1)) : null;
const trying = new URLSearchParams(location.search).get("wear")?.split(":")[0];
tabs.hidden = false;
show(asked?.closest("[data-tab]")?.dataset.tab || (parts.some((part) => part.dataset.tab === trying) ? trying : "hair"));
if (asked) document.getElementById("maker").scrollIntoView();
tabs.addEventListener("click", (event) => {
  const tab = event.target.closest("button");
  if (tab) show(tab.value);
});

// A whole face at random among what the student has: what can be none is none half the time, so that a face is
// not all hat and glasses (as the server draws it). The flag stays theirs.
function draw() {
  for (const { dataset, elements } of form.querySelectorAll("fieldset.av-part")) {
    if (dataset.tab === "flag") continue;
    const open = [...elements].filter((field) => field.type === "radio" && !field.disabled);
    const none = open.find((field) => field.value === "none");
    const one = none && Math.random() < 0.5 ? none : open[Math.floor(Math.random() * open.length)];
    if (one) one.checked = true;
  }
  if (form.elements.hair.value === "scarf") {
    for (const part of ["face", "head"]) document.getElementById(`av-${part}-none`).checked = true;
  }
}

const surprise = form.querySelector('a[href*="surprise=1"]');
surprise.addEventListener("click", async (event) => {
  event.preventDefault();
  if (surprise.ariaBusy === "true") return;
  surprise.ariaBusy = "true";
  // Slower and slower, as a reel does; one at once where motion is reduced.
  for (const pause of still() ? [] : [90, 100, 120, 150, 190, 240, 310]) {
    draw();
    await new Promise((done) => setTimeout(done, pause));
  }
  draw();
  navigator.vibrate?.(12);
  surprise.ariaBusy = "false";
  form.querySelector("[data-unsaved]").hidden = false;
});
