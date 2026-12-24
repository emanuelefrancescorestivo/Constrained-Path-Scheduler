// D198: on a page of the study plan, read until when a focus session runs (the page says it in
// `data-focus-until` on <body>, empty when none) and tell the extension. Nothing else is read:
// not the plan, not the page's words, not its address beyond this site's origin.
// Read when the page opens, and again when it changes there: a session starts without leaving the
// focus page (D320).
const tell = () => {
  const until = document.body && document.body.dataset.focusUntil;
  if (until === undefined) return;
  chrome.runtime.sendMessage({ kind: "focus", until, back: `${location.origin}${location.pathname.split("/").slice(0, 3).join("/")}/focus` });
};
tell();
if (document.body) new MutationObserver(tell).observe(document.body, { attributes: true, attributeFilter: ["data-focus-until"] });
