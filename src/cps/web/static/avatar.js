// The avatar's maker (DECISIONS.md D115, D351, D403): one part at a time under the preview, as on a phone's own; and
// "Surprise me", which rolls through a few looks and stops on one, here, without another page. An avatar is a picture
// whose address says what it shows (faces.py), so the preview, and the choices of the part shown, ask for the picture
// of what is checked; nothing is kept until Save. Without this script every part is on the page, one after another,
// the drawings are of what was saved, and Surprise me is a page of its own.
const form = document.querySelector(".av-maker");
const tabs = form.querySelector("[data-tabs]");
const parts = [...form.querySelectorAll("[data-tab]")];
const preview = form.querySelector(".av-preview");
const order = form.dataset.parts.split(" ");
const hidden = JSON.parse(form.dataset.hidden); // left out of a choice's drawing, for the choice to be seen
const bare = JSON.parse(form.dataset.bare);
const folder = preview.querySelector(".av-drawn").getAttribute("src").replace(/[^/]+$/, "");

const still = () => document.documentElement.dataset.motion === "reduce" || matchMedia("(prefers-reduced-motion: reduce)").matches;
const checked = () => Object.fromEntries(order.map((part) => [part, form.elements[part].value]));
const address = (look) => `${folder}${order.map((part) => look[part]).join("-")}.svg`;

// A face shown as another look, once its picture is here: never a blank between the two.
const asked = new Map(); // the face -> the last picture asked for it
function wear(face, look) {
  const picture = address(look);
  const drawn = face.querySelector(".av-drawn");
  asked.set(face, picture);
  if (drawn.getAttribute("src") === picture) return Promise.resolve();
  const next = Object.assign(new Image(), { src: picture });
  return next.decode().catch(() => {}).then(() => {
    if (asked.get(face) !== picture) return;
    drawn.loading = "eager";
    drawn.src = picture;
    face.classList.toggle("is-look", look.bg === "b0");
  });
}

// The choices of the part shown, on the face as it is now.
function choices() {
  const look = { ...checked(), ...hidden };
  for (const part of parts) {
    if (part.hidden) continue;
    for (const tile of part.querySelectorAll(".av-tile")) {
      const field = document.getElementById(tile.htmlFor);
      wear(tile.querySelector(".av-face"), { ...look, ...bare[field.name], [field.name]: field.value });
    }
  }
}

function show(name) {
  for (const part of parts) part.hidden = part.dataset.tab !== name;
  for (const tab of tabs.children) tab.setAttribute("aria-pressed", String(tab.value === name));
  const now = tabs.querySelector('[aria-pressed="true"]');
  tabs.scrollTo({ left: now.offsetLeft - (tabs.clientWidth - now.offsetWidth) / 2, behavior: still() ? "auto" : "smooth" });
  choices();
}

// A link to one choice (the rewards page's) opens its part; so does what is being tried on.
const linked = location.hash.startsWith("#av-") ? document.getElementById(location.hash.slice(1)) : null;
const trying = new URLSearchParams(location.search).get("wear")?.split(":")[0];
tabs.hidden = false;
show(linked?.closest("[data-tab]")?.dataset.tab || (parts.some((part) => part.dataset.tab === trying) ? trying : "hair"));
if (linked) document.getElementById("maker").scrollIntoView();
tabs.addEventListener("click", (event) => {
  const tab = event.target.closest("button");
  if (tab) show(tab.value);
});

// The finger down on a choice already asks for its picture: it is here by the time the choice is made.
form.addEventListener("pointerdown", (event) => {
  const field = document.getElementById(event.target.closest("label.av-chip, label.av-tile")?.htmlFor);
  if (field && !field.disabled && order.includes(field.name)) new Image().src = address({ ...checked(), [field.name]: field.value });
});

// The flag over the preview, as it will be once saved; a country picked from the list comes before the one ticked.
function flag() {
  const code = form.elements.flag_other.value || form.elements.flag.value;
  let badge = preview.querySelector(".avatar-flag");
  if (code === "none") return badge?.remove();
  if (!badge) preview.append((badge = Object.assign(new Image(), { className: "avatar-flag", alt: "" })));
  badge.src = form.dataset.flags.replace(/[^/]+$/, `${code}.svg`);
}

let soon = 0;
form.addEventListener("change", (event) => {
  form.querySelector("[data-unsaved]").hidden = false;
  if (event.target.name.startsWith("flag")) {
    if (event.target.name === "flag") form.elements.flag_other.value = "";
    return flag();
  }
  wear(preview, checked());
  clearTimeout(soon);
  soon = setTimeout(choices, 120);
});

// A whole face at random among what the student has: what can be none is none half the time, so that a face is
// not all hat and glasses (as the server draws it). The flag stays theirs.
function draw() {
  const look = {};
  for (const part of order) {
    const open = [...form.querySelectorAll(`[name="${part}"]:enabled`)].map((field) => field.value);
    look[part] = open.includes("none") && Math.random() < 0.5 ? "none" : open[Math.floor(Math.random() * open.length)];
  }
  if (look.hair === "scarf") look.face = look.head = "none";
  return look;
}

const surprise = form.querySelector('a[href*="surprise=1"]');
surprise.addEventListener("click", async (event) => {
  event.preventDefault();
  if (surprise.ariaBusy === "true") return;
  surprise.ariaBusy = "true";
  // Slower and slower, as a reel does; one at once where motion is reduced. Every face is asked for first.
  const pauses = still() ? [0] : [90, 100, 120, 150, 190, 240, 310, 0];
  const reel = pauses.map(draw);
  for (const look of reel) new Image().src = address(look);
  for (const [turn, look] of reel.entries()) {
    await wear(preview, look);
    await new Promise((done) => setTimeout(done, pauses[turn]));
  }
  for (const [part, name] of Object.entries(reel.at(-1))) form.elements[part].value = name;
  choices();
  navigator.vibrate?.(12);
  surprise.ariaBusy = "false";
  form.querySelector("[data-unsaved]").hidden = false;
});
