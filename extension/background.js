// D198: while a focus session runs, the distracting sites are sent to a calm page instead.
// The study plan's pages say until when (content.js); the block ends then, or as soon as a page
// of the plan says no session runs. Rules are the browser's own (declarativeNetRequest): the
// extension never sees what is browsed.
const SITES = ["instagram.com", "tiktok.com", "facebook.com", "messenger.com", "web.whatsapp.com"];
// D321: more, each chosen in the popup, where the browser asks for that site alone.
const MORE = { youtube: ["youtube.com"], x: ["x.com", "twitter.com"], reddit: ["reddit.com"] };
const IDS = Array.from({ length: SITES.length + Object.values(MORE).flat().length }, (_, i) => i + 1);

async function chosen() {
  const { more = [] } = await chrome.storage.local.get("more");
  return [...SITES, ...more.flatMap((key) => MORE[key] || [])];
}

async function block(until, back) {
  const sites = await chosen();
  const addRules = sites.map((domain, i) => ({
    id: i + 1,
    priority: 1,
    action: { type: "redirect", redirect: { extensionPath: "/blocked.html" } },
    condition: { requestDomains: [domain], resourceTypes: ["main_frame"] },
  }));
  await chrome.declarativeNetRequest.updateDynamicRules({ removeRuleIds: IDS, addRules });
  await chrome.storage.local.set({ until, back });
  chrome.alarms.create("focus-end", { when: Date.parse(until) });
  // Tabs already open on those sites go to the calm page too.
  const tabs = await chrome.tabs.query({ url: sites.map((domain) => `*://*.${domain}/*`) });
  for (const tab of tabs) chrome.tabs.update(tab.id, { url: chrome.runtime.getURL("/blocked.html") });
}

async function unblock() {
  await chrome.declarativeNetRequest.updateDynamicRules({ removeRuleIds: IDS });
  await chrome.storage.local.remove(["until"]);
  chrome.alarms.clear("focus-end");
}

const running = (until) => Boolean(until) && Date.parse(until) > Date.now();

chrome.runtime.onMessage.addListener((message) => {
  if (message?.kind === "focus") {
    const until = String(message.until || "");
    if (running(until)) block(until, String(message.back || ""));
    else unblock();
  }
  // The sites were changed in the popup, in the middle of a session too.
  if (message?.kind === "sites") {
    chrome.storage.local.get(["until", "back"]).then(({ until, back }) => running(until) && block(until, back || ""));
  }
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "focus-end") unblock();
});

// After the browser restarts: a block whose time has passed is lifted.
chrome.runtime.onStartup.addListener(async () => {
  const { until } = await chrome.storage.local.get("until");
  if (!running(until)) unblock();
});
