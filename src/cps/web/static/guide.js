// A timetable's link, pasted on its guide (DECISIONS.md D390), becomes the tap that adds it: on an Apple device the
// address that Calendar opens (`webcal:`), on a computer the one Google Calendar adds from. The link never leaves
// this page but by that tap. Where neither works (Google's app on a phone adds no link) the field is not shown, and
// without this script neither is it: the steps below say the same.
const card = document.querySelector("#one-tap");
const apple = /iPhone|iPad|iPod|Mac/.test(navigator.platform || navigator.userAgent);
const computer = matchMedia("(pointer: fine)").matches;

if (card && (apple || computer)) {
  const field = card.querySelector("input");
  const paste = card.querySelector("[data-paste]");
  const says = card.querySelector("[role=status]");
  const [here, google] = ["here", "google"].map((to) => card.querySelector(`[data-to=${to}]`));
  here.hidden = !apple;
  google.hidden = !computer;
  if (!apple) google.classList.add("btn-primary");
  const read = () => {
    const link = field.value.trim();
    const good = /^(?:https?|webcal):\/\/\S+\.\S+$/i.test(link);
    says.textContent = link && !good ? field.dataset.wrong : "";
    const web = link.replace(/^\w+:/, "webcal:");
    for (const [a, to] of [[here, web], [google, `https://calendar.google.com/calendar/r?cid=${encodeURIComponent(web)}`]]) {
      if (good) a.href = to;
      else a.removeAttribute("href");
      a.setAttribute("aria-disabled", String(!good));
    }
  };
  field.addEventListener("input", read);
  field.addEventListener("paste", () => setTimeout(read));
  if (navigator.clipboard?.readText) {
    paste.hidden = false;
    paste.addEventListener("click", async () => {
      try {
        field.value = await navigator.clipboard.readText();
      } catch {
        field.focus(); // the browser said no: pasted by hand, in the field
      }
      read();
    });
  }
  read();
  card.hidden = false;
  document.querySelector("details[name=calendar][open]")?.removeAttribute("open"); // the steps are the other way now
}
