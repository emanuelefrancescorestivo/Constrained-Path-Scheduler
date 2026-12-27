// The timetable's address and Moodle's key, pasted (DECISIONS.md D333): one tap pastes what was copied, and
// what is pasted is the answer, sent at once, as a file chosen is (D309). While the server reads it the
// button says so: a university's timetable can take a while. Without this script the field is pasted into
// by hand and its button pressed.

// An answer named in the address opens: /guide#way-ade, sent to a class on ADE.
const asked = /^#way-[a-z]+$/.test(location.hash) && document.querySelector(location.hash);
if (asked) asked.open = true;

// D363: a device whose clock is Italy's finds Italy's universities first, whatever its language; another's,
// after the French ones.
const italy = document.querySelector("#way-italy");
if (italy) {
  const home = Intl.DateTimeFormat().resolvedOptions().timeZone === "Europe/Rome";
  const before = document.querySelector(home ? ".bring-way:not(#way-italy)" : "#way-google");
  if (before) before.before(italy);
}

const SHAPES = { address: /^(?:https?|webcal):\/\/\S+$/i, key: /^[0-9a-f]{32}$/i };

for (const field of document.querySelectorAll("input[data-paste-send]")) {
  const shape = SHAPES[field.dataset.pasteSend];
  const button = field.parentElement.querySelector("[data-paste]");
  const says = Object.assign(document.createElement("small"), { className: "paste-says" });
  says.setAttribute("role", "status");
  field.parentElement.after(says);
  const take = () => {
    const value = field.value.trim();
    says.textContent = value && !shape.test(value) ? field.dataset.wrong : "";
    if (shape.test(value) && field.form.requestSubmit && field.form.checkValidity()) field.form.requestSubmit();
  };
  field.addEventListener("paste", () => setTimeout(take));
  field.addEventListener("input", () => {
    says.textContent = "";
  });
  if (!button || !navigator.clipboard || !navigator.clipboard.readText) continue;
  button.hidden = false;
  button.addEventListener("click", async () => {
    try {
      field.value = (await navigator.clipboard.readText()).trim();
    } catch {
      field.focus(); // the browser said no: pasted by hand, in the field
      return;
    }
    take();
  });
}

for (const button of document.querySelectorAll("button[data-while]")) {
  const said = button.textContent;
  button.form.addEventListener("submit", () => {
    button.textContent = button.dataset.while;
    button.setAttribute("aria-busy", "true");
  });
  // Back from the next page, as it was.
  window.addEventListener("pageshow", () => {
    button.textContent = said;
    button.removeAttribute("aria-busy");
  });
}
