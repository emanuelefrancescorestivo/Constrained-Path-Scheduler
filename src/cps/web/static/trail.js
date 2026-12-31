// The way back (AUDIT 337): the arrow at a page's head leads to the page one came from, by that page's name.
//
// Every template names the place its page belongs to, and the arrow leads there for who opens the page from a
// message, a notification or a new tab, and without scripts. For who came from elsewhere in the app it was the
// wrong place: "The science behind it", opened from You, went back to Today. So a tab keeps the pages walked
// through since the last one with no arrow (Today, You, Courses, a session), and the arrow takes the one before:
//
// - a page met again cuts the trail there, so no two pages send one to each other for ever;
// - a page left by sending its form (a report, a method written), or that is over (data-way="over", a review
//   with no card left), is not one to go back to;
// - each page keeps its own trail in the tab's history: reloaded, or come back to by the browser's own Back, its
//   arrow leads where it did;
// - where the history has the page, the arrow goes back to it there, and finds it as it was left, at the same height.
//
// Kept in this tab alone, until it is closed, and without the plan's address.

const KEY = "cps:trail";
const ONCE = ["saved", "made", "left"]; // said by a page once: not part of its address
const MOST = 12; // pages kept
const LONG = 28; // letters of a page's name on an arrow

// The trail on reaching `here`: pages { at, query, name, key, arrow, over }, oldest first, `here` the last of them;
// `at` is the path after the plan's address.
export function walked(trail, here) {
  const last = trail[trail.length - 1];
  const kept = last?.over && last.arrow && last.at !== here.at ? trail.slice(0, -1) : trail;
  const met = kept.findIndex((page) => page.at === here.at);
  if (met >= 0) return [...kept.slice(0, met), here];
  return here.arrow ? [...kept, here].slice(-MOST) : [here];
}

export const short = (name) => ([...name].length > LONG ? `${[...name].slice(0, LONG - 1).join("").trimEnd()}…` : name);

function start(root) {
  const way = document.querySelector(".back a, a[data-way]");
  const entry = () => window.navigation?.currentEntry?.key;
  const called = () => document.title.split(" · ")[0].trim();
  const place = () => location.pathname.slice(root.length);
  const query = () => {
    const asked = new URLSearchParams(location.search);
    for (const word of ONCE) asked.delete(word);
    return String(asked) && `?${asked}`;
  };
  const kept = () => {
    try {
      return JSON.parse(sessionStorage.getItem(KEY)) || [];
    } catch {
      return []; // no storage, or not ours: the arrow stays the template's
    }
  };
  const keep = (trail) => {
    try {
      sessionStorage.setItem(KEY, JSON.stringify(trail));
    } catch {
      // the next page's arrow is its template's
    }
  };

  const here = { at: place(), query: query(), name: called(), key: entry(), arrow: Boolean(way), over: way?.dataset.way === "over" };
  const trail = [...(history.state?.trail || walked(kept(), here)).slice(0, -1), here];
  const hand = () => {
    keep(trail);
    if (!history.state?.trail) history.replaceState({ ...history.state, trail }, "");
  };
  hand();
  addEventListener("pageshow", (event) => event.persisted && hand());
  // The address changed in place: a filter, a part of the page, the next picture of a row.
  window.navigation?.addEventListener("currententrychange", () => {
    if (place() !== here.at) here.name = called();
    Object.assign(here, { at: place(), query: query(), key: entry() });
    hand();
  });
  // Heard last of all, so a form another script has sent in the background is not one that leaves the page.
  addEventListener("submit", (event) => {
    if (!event.defaultPrevented && event.target.method === "post") keep([...trail.slice(0, -1), { ...here, over: true }]);
  });

  const before = trail[trail.length - 2];
  if (!way || !before) return;
  const own = new URL(way.href);
  if (own.pathname === root + before.at) {
    if (before.query) own.search = before.query; // the page the template names, as it was: its words stay
    way.href = own.href;
  } else {
    way.href = root + before.at + before.query;
    if (way.matches(".back a")) way.textContent = short(before.name);
    else way.setAttribute("aria-label", before.name);
  }
  way.addEventListener("click", (event) => {
    if (event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (!before.key || !window.navigation?.entries().some((page) => page.key === before.key)) return;
    event.preventDefault();
    window.navigation.traverseTo(before.key).committed.catch(() => location.assign(way.href));
  });
}

// Not while setting up, which has steps of its own and no bar.
if (typeof document !== "undefined" && document.body.matches(".has-tabs[data-plan]")) start(`/p/${document.body.dataset.plan}`);
