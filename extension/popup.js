// The extension's button: whether a session runs, and the sites one can add. Each is asked of the
// browser when it is ticked, and given back when it is not (D321).
const ORIGINS = {
  youtube: ["*://*.youtube.com/*"],
  x: ["*://*.x.com/*", "*://*.twitter.com/*"],
  reddit: ["*://*.reddit.com/*"],
};
for (const node of document.querySelectorAll("[data-i18n]")) {
  const words = chrome.i18n.getMessage(node.dataset.i18n);
  if (words) node.textContent = words;
}
const boxes = [...document.querySelectorAll('input[type="checkbox"]')];
chrome.storage.local.get(["until", "more"]).then(({ until, more = [] }) => {
  for (const box of boxes) box.checked = more.includes(box.value);
  if (until && Date.parse(until) > Date.now()) {
    const time = new Date(until).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    document.getElementById("now").textContent = chrome.i18n.getMessage("popupRunning", [time]);
  }
});
for (const box of boxes) {
  box.addEventListener("change", async () => {
    const origins = ORIGINS[box.value];
    // Asked first, in the tap itself: the browser refuses a question that comes later.
    if (box.checked && !(await chrome.permissions.request({ origins }))) box.checked = false;
    if (!box.checked) await chrome.permissions.remove({ origins });
    await chrome.storage.local.set({ more: boxes.filter((b) => b.checked).map((b) => b.value) });
    chrome.runtime.sendMessage({ kind: "sites" });
  });
}
