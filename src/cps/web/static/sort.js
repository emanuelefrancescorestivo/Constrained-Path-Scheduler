// Things put in another order by hand (DECISIONS.md D410): the cards and the pieces of the headquarters, the
// lines of the to-do list.
//
// - What is lifted is drawn over the page and goes with the pointer; the place it would take is a gap that
//   moves among the others, which slide aside. By touch it is lifted by its grip, so that the rest of it still
//   scrolls the page; a mouse lifts it from anywhere that is not a button or a field, where a page says so.
// - The thing pressed stays where it was in the page until it is let go, out of sight: a phone may stop telling
//   where the finger is once what it pressed is taken out of the page.
// - Near the top or the bottom of the screen the page goes on by itself. Escape puts it back.
// - Every grip is beside a menu or is one, and takes the arrow keys there: nothing here is the only way.
import { still } from "./motion.js";

const FAR = 6; // pixels a press goes before it is a drag
const EDGE = 92; // pixels from the screen's top and bottom where the page goes on
const EASE = "cubic-bezier(0.22, 1, 0.36, 1)";

const kinds = [];
let held = null; // what is pressed; once it has gone far enough, what is lifted
export const lifting = () => Boolean(held && held.ghost);

// { name, item, zone, grip: selectors; grid: the zone has columns; anywhere: a mouse needs no grip;
//   into(node): the zone over which a node is; host(item): where the one lifted is drawn, the page if not said;
//   drop({ item, zone, before, after, home }): let go in another place, `undo` puts it back }
export function sortable(kind) {
  kinds.push(kind);
}

// A form like the page's own, sent in the background by ui.js.
export function send(action, fields, region, undo) {
  const form = document.createElement("form");
  form.method = "post";
  form.action = action;
  Object.assign(form.dataset, { async: "", quiet: "", region });
  form.hidden = true;
  for (const [name, value] of Object.entries(fields)) {
    const input = document.createElement("input");
    Object.assign(input, { type: "hidden", name, value });
    form.append(input);
  }
  let done = false;
  form.addEventListener("cps:done", () => (done = true));
  form.addEventListener("cps:settled", () => {
    if (!done && undo) undo();
    form.remove();
  });
  document.body.append(form);
  form.requestSubmit();
}

// Where something stands, without the slide it may be in the middle of.
function place(node) {
  const box = node.getBoundingClientRect();
  const at = new DOMMatrixReadOnly(getComputedStyle(node).transform);
  return { left: box.left - at.m41, right: box.right - at.m41, top: box.top - at.m42, bottom: box.bottom - at.m42 };
}

const next = (node, item) => {
  let beside = node.nextElementSibling;
  while (beside === item) beside = beside.nextElementSibling;
  return beside;
};

function slide(nodes, change) {
  const was = new Map(nodes.map((node) => [node, node.getBoundingClientRect()]));
  change();
  if (still()) return;
  for (const [node, from] of was) {
    node.getAnimations().forEach((one) => one.id === "sort" && one.cancel());
    const to = node.getBoundingClientRect();
    const [x, y] = [from.left - to.left, from.top - to.top];
    if (x || y) {
      const moved = node.animate([{ transform: `translate(${x}px, ${y}px)` }, { transform: "none" }], { duration: 240, easing: EASE });
      moved.id = "sort";
    }
  }
}

function lift() {
  const { kind, item } = held;
  const box = item.getBoundingClientRect();
  const zone = item.closest(kind.zone);
  const ghost = zone.cloneNode(false);
  const copy = item.cloneNode(true);
  copy.querySelectorAll("[id]").forEach((node) => node.removeAttribute("id"));
  for (const node of [ghost, copy]) node.removeAttribute("id");
  const fields = item.querySelectorAll("textarea");
  copy.querySelectorAll("textarea").forEach((field, i) => (field.value = fields[i].value));
  ghost.append(copy);
  ghost.classList.add("sort-lift");
  ghost.inert = true;
  ghost.style.width = `${box.width}px`;
  ghost.style.setProperty("--cc", getComputedStyle(item).getPropertyValue("--cc"));
  const gap = document.createElement(item.tagName);
  gap.className = "sort-gap";
  gap.style.height = `${box.height}px`;
  Object.assign(held, { ghost, gap, zone, home: next(item), dx: held.x - box.left, dy: held.y - box.top, off: [0, 0] });
  document.activeElement?.blur?.();
  getSelection()?.removeAllRanges();
  item.before(gap);
  item.classList.add("is-lifted");
  (kind.host?.(item) ?? document.body).append(ghost);
  document.documentElement.classList.add("is-sorting");
  document.documentElement.dataset.sorting = kind.name;
  held.creep = requestAnimationFrame(creep);
}

// The one lifted goes where the pointer is; drawn inside a part of the page with a frame of its own (glass, a
// container), its zero is that frame's, and is measured.
function carry(x, y) {
  const { ghost, dx, dy, off } = held;
  const to = [x - dx, y - dy];
  const put = () => (ghost.style.transform = `translate(${to[0] + off[0]}px, ${to[1] + off[1]}px)`);
  put();
  const box = ghost.getBoundingClientRect();
  const wrong = [to[0] - box.left, to[1] - box.top];
  if (Math.hypot(...wrong) < 0.5) return;
  off[0] += wrong[0];
  off[1] += wrong[1];
  put();
}

function over(x, y) {
  const { kind, item, gap } = held;
  const under = document.elementFromPoint(x, y);
  const zone = (under && kind.into(under, item)) || gap.parentElement;
  const others = [...zone.children].filter((node) => node !== item && node.matches(kind.item));
  const stands = others.map((node) => [node, place(node)]);
  let before = null; // the last place
  if (kind.grid) {
    const [hit] = stands.find(([, b]) => x >= b.left && x < b.right && y >= b.top && y < b.bottom) ?? [];
    if (hit) before = gap.compareDocumentPosition(hit) & Node.DOCUMENT_POSITION_FOLLOWING ? next(hit, item) : hit;
    else {
      const [, last] = stands.at(-1) ?? [];
      if (!last || (y < last.bottom && (y < last.top || x < last.right))) return;
    }
  } else before = stands.find(([, b]) => y < (b.top + b.bottom) / 2)?.[0] ?? null;
  if (before === gap || (gap.parentElement === zone && next(gap, item) === before)) return;
  const beside = gap.parentElement === zone ? others : [...others, ...[...gap.parentElement.children].filter((node) => node !== item && node !== gap)];
  slide(beside, () => zone.insertBefore(gap, before));
}

function creep() {
  if (!lifting()) return;
  const { at } = held;
  const past = at ? Math.min(0, at.y - EDGE) + Math.max(0, at.y - (innerHeight - EDGE)) : 0;
  if (past) {
    scrollBy({ top: past / 6, behavior: "instant" });
    carry(at.x, at.y);
    over(at.x, at.y);
  }
  held.creep = requestAnimationFrame(creep);
}

function letGo(keep) {
  const one = held;
  held = null;
  const { kind, item, ghost, gap, zone, home } = one;
  if (!ghost) return;
  cancelAnimationFrame(one.creep);
  document.documentElement.classList.remove("is-sorting");
  delete document.documentElement.dataset.sorting;
  const moved = keep && (gap.parentElement !== zone || next(gap, item) !== home);
  if (!keep) zone.insertBefore(gap, home);
  const undo = () => zone.isConnected && zone.insertBefore(item, home?.parentElement === zone ? home : null);
  const [to, from] = [gap.getBoundingClientRect(), ghost.getBoundingClientRect()];
  const near = (node, way) => {
    let other = node[way];
    while (other && !other.matches(kind.item)) other = other[way];
    return other;
  };
  if (moved) gap.before(item);
  const end = () => {
    ghost.remove();
    gap.remove();
    item.classList.remove("is-lifted");
  };
  if (still()) end();
  else {
    const now = ghost.style.transform;
    const there = `translate(${to.left - from.left}px, ${to.top - from.top}px) ${now}`;
    ghost.classList.add("is-down");
    ghost.animate([{ transform: now }, { transform: there }], { duration: 200, easing: EASE, fill: "forwards" }).finished.then(end, end);
  }
  if (moved) {
    const way = { item, zone: item.parentElement, home: zone, undo };
    kind.drop({ ...way, before: near(item, "nextElementSibling"), after: near(item, "previousElementSibling") });
  }
}

document.addEventListener("pointerdown", (event) => {
  if (held || !event.isPrimary || event.button || !event.target.closest) return;
  for (const kind of kinds) {
    const item = event.target.closest(kind.item);
    if (!item || !item.closest(kind.zone)) continue;
    const grip = event.target.closest(kind.grip);
    const bare = kind.anywhere && event.pointerType === "mouse" && !event.target.closest("button, input, textarea, select, summary, .menu-items");
    if (grip || bare) held = { kind, item, pointer: event.pointerId, x: event.clientX, y: event.clientY };
    return;
  }
});
document.addEventListener("pointermove", (event) => {
  if (!held || event.pointerId !== held.pointer) return;
  const [x, y] = [event.clientX, event.clientY];
  if (!held.ghost) {
    if (Math.hypot(x - held.x, y - held.y) < FAR) return;
    if (!held.item.isConnected) return void (held = null);
    lift();
  }
  event.preventDefault();
  held.at = { x, y };
  carry(x, y);
  over(x, y);
}, { passive: false });
document.addEventListener("pointerup", (event) => {
  if (!held || event.pointerId !== held.pointer) return;
  if (held.ghost) {
    // The press that ends a drag opens nothing.
    const stop = (click) => (click.preventDefault(), click.stopImmediatePropagation());
    addEventListener("click", stop, { capture: true, once: true });
    setTimeout(() => removeEventListener("click", stop, { capture: true }), 80);
  }
  letGo(true);
});
document.addEventListener("pointercancel", (event) => held && event.pointerId === held.pointer && letGo(false));
document.addEventListener("keydown", (event) => event.key === "Escape" && lifting() && letGo(false));
// A link or a picture under the mouse would be dragged by the browser in its own way.
document.addEventListener("dragstart", (event) => held && event.preventDefault());
