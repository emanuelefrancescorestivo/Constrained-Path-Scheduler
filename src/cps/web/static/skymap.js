// The map (DECISIONS.md D230, D396) pans and zooms within its square, from the whole of it to a sixth. A drag pans, a
// wheel or two fingers zoom, the buttons glide by steps and "See it all" goes back to the whole. The closer the view
// the more topics are named, the longest held first, each where it lies on no other name and no star; and the stars grow
// less than the sky does, so that they come apart. A tap that did not move still follows its link. Without this script
// the page shows the whole drawing and every link works. While decorating (D231) a tap places what was chosen.

const CLOSEST = 6; // the whole side over the smallest that shows
const STEP = 1.6; // one button's zoom
const MOVED = 6; // pixels a pointer moves before it pans instead of tapping
const NAMED = 18; // names on the whole sky, at most; closer, as many more as it is closer
const STILL = matchMedia("(prefers-reduced-motion: reduce)");

document.querySelectorAll("svg[data-pan]").forEach((svg) => {
  const size = Number(svg.dataset.size) || 1000;
  const box = { x: 0, y: 0, side: size };
  const pointers = new Map();
  let moved = 0;
  let spread = 0;
  let gliding = 0;
  let naming = 0;

  // -- the topics' names ------------------------------------------------------------------------------------------
  const layer = svg.querySelector(".sky-names");
  const stars = [...svg.querySelectorAll(".sky-star > g")].map((g) => {
    const [x, y] = g.getAttribute("transform").match(/-?[\d.]+/g).map(Number);
    const { name, size: bright } = g.parentNode.dataset;
    return { g, x, y, name, bright: Number(bright), hot: g.parentNode.matches(".is-fading") };
  });
  // D231: the places offered while decorating, and what is placed: a name is not written over a decoration, nor a
  // place offered under a name.
  const middles = (kind) =>
    [...svg.querySelectorAll(kind)].map((g) => [g, ...g.getAttribute("transform").match(/-?[\d.]+/g).slice(0, 2).map(Number)]);
  const spots = middles(".decor-spot");
  const decor = middles(".decor");
  const named = layer ? stars.filter((s) => s.name).sort((a, b) => a.bright - b.bright) : [];
  for (const s of named) {
    s.text = document.createElementNS("http://www.w3.org/2000/svg", "text");
    s.text.textContent = s.name.length > 34 ? `${s.name.slice(0, 33).trimEnd()}…` : s.name;
    if (s.hot) s.text.classList.add("is-hot");
  }
  // How wide each is, in the letters it is written in: measured once, all together, when they have come.
  const measure = () => {
    layer.replaceChildren(...named.map((s) => s.text));
    const unit = Number(getComputedStyle(layer).getPropertyValue("--unit")) || 1;
    for (const s of named) s.wide = s.text.getComputedTextLength() / unit;
  };
  const write = () => {
    naming = 0;
    const r = svg.getBoundingClientRect();
    const unit = box.side / (Math.min(r.width, r.height) || 1);
    const [w, h] = [r.width * unit, r.height * unit];
    const [x0, y0] = [box.x + box.side / 2 - w / 2 + 6 * unit, box.y + box.side / 2 - h / 2];
    const [x1, y1] = [x0 + w - 12 * unit, y0 + h];
    // Too far to be read apart, as on a phone that shows it all: none.
    let left = unit > 2 ? 0 : (NAMED * size) / box.side;
    const taken = stars.map((s) => [s.x - 9 * unit, s.y - 9 * unit, s.x + 9 * unit, s.y + 9 * unit]);
    for (const [, x, y] of decor) taken.push([x - 30, y - 26, x + 30, y + 26]);
    for (const s of named) {
      let at = null;
      // On the side it was on, if it still has room there: a name that jumps cannot be read.
      for (const side of left > 0 && s.y > y0 && s.y < y1 ? [s.side || 1, -(s.side || 1)] : []) {
        const from = side > 0 ? s.x + 14 * unit : s.x - (14 + s.wide) * unit;
        const b = [from, s.y - 8 * unit, from + s.wide * unit, s.y + 8 * unit];
        const out = b[0] < x0 || b[2] > x1 || [b[0], b[2]].some((x) => Math.hypot(x - size / 2, s.y - size / 2) > size * 0.44);
        if (out || taken.some((q) => b[0] < q[2] && b[2] > q[0] && b[1] < q[3] && b[3] > q[1])) continue;
        at = [from, b];
        s.side = side;
        break;
      }
      s.text.style.display = at ? "" : "none";
      if (!at) continue;
      left -= 1;
      taken.push(at[1]);
      s.text.setAttribute("x", at[0].toFixed(1));
      s.text.setAttribute("y", (s.y + 4.6 * unit).toFixed(1));
    }
    const names = taken.slice(stars.length + decor.length);
    for (const [g, x, y] of spots) {
      g.toggleAttribute("hidden", names.some((q) => x + 20 > q[0] && x - 20 < q[2] && y + 20 > q[1] && y - 20 < q[3]));
    }
  };

  const draw = () => {
    box.side = Math.min(Math.max(box.side, size / CLOSEST), size);
    box.x = Math.min(Math.max(box.x, 0), size - box.side);
    box.y = Math.min(Math.max(box.y, 0), size - box.side);
    svg.setAttribute("viewBox", `${box.x} ${box.y} ${box.side} ${box.side}`);
    const grown = ((box.side / size) ** 0.62).toFixed(3);
    for (const s of stars) s.g.setAttribute("transform", `translate(${s.x} ${s.y}) scale(${grown})`);
    if (!layer) return;
    const r = svg.getBoundingClientRect();
    layer.style.setProperty("--unit", box.side / (Math.min(r.width, r.height) || 1));
    naming ||= requestAnimationFrame(write);
  };

  // Where a point on the screen falls in the drawing, and how many units one pixel is: the drawing is a square drawn
  // whole in the middle of its box ("meet").
  const at = (clientX, clientY) => {
    const r = svg.getBoundingClientRect();
    const side = Math.min(r.width, r.height) || 1;
    const left = r.left + (r.width - side) / 2;
    const top = r.top + (r.height - side) / 2;
    const unit = box.side / side;
    return { x: box.x + (clientX - left) * unit, y: box.y + (clientY - top) * unit, unit };
  };

  const zoom = (factor, clientX, clientY) => {
    const p = at(clientX, clientY);
    const side = Math.min(Math.max(box.side * factor, size / CLOSEST), size);
    box.x = p.x - (p.x - box.x) * (side / box.side);
    box.y = p.y - (p.y - box.y) * (side / box.side);
    box.side = side;
    draw();
  };

  // To another view in a third of a second, slower as it arrives.
  const glide = (to) => {
    cancelAnimationFrame(gliding);
    const from = { ...box };
    const started = performance.now();
    const step = (now) => {
      const t = STILL.matches ? 1 : Math.min(1, Math.max(0, (now - started) / 340));
      const share = 1 - (1 - t) ** 3;
      for (const key of ["x", "y", "side"]) box[key] = from[key] + (to[key] - from[key]) * share;
      draw();
      if (t < 1) gliding = requestAnimationFrame(step);
    };
    gliding = requestAnimationFrame(step);
  };

  const apart = () => {
    const [a, b] = [...pointers.values()];
    return Math.hypot(a.x - b.x, a.y - b.y);
  };

  svg.classList.add("is-pannable");
  svg.addEventListener("pointerdown", (event) => {
    cancelAnimationFrame(gliding);
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (pointers.size === 1) moved = 0;
    if (pointers.size === 2) spread = apart();
  });
  svg.addEventListener("pointermove", (event) => {
    const last = pointers.get(event.pointerId);
    if (!last) return;
    const dx = event.clientX - last.x;
    const dy = event.clientY - last.y;
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (pointers.size === 2) {
      const now = apart();
      const [a, b] = [...pointers.values()];
      if (spread && now) zoom(spread / now, (a.x + b.x) / 2, (a.y + b.y) / 2);
      spread = now;
      moved = MOVED + 1;
      return;
    }
    moved += Math.abs(dx) + Math.abs(dy);
    if (moved <= MOVED) return;
    if (!svg.hasPointerCapture(event.pointerId)) svg.setPointerCapture(event.pointerId);
    const { unit } = at(event.clientX, event.clientY);
    box.x -= dx * unit;
    box.y -= dy * unit;
    draw();
  });
  const end = (event) => {
    pointers.delete(event.pointerId);
    if (pointers.size < 2) spread = 0;
  };
  svg.addEventListener("pointerup", end);
  svg.addEventListener("pointercancel", end);
  // A link dragged is not carried away as a link: the sky pans under it.
  svg.addEventListener("dragstart", (event) => event.preventDefault());
  // A drag that ends over a link does not follow it, nor places anything.
  svg.addEventListener(
    "click",
    (event) => {
      if (moved > MOVED) {
        event.preventDefault();
        event.stopImmediatePropagation();
      }
    },
    true,
  );
  // D231: while decorating, a tap puts the chosen decoration where it fell, in the drawing's units; the server says
  // whether the place is empty enough.
  const place = svg.dataset.place && document.getElementById(svg.dataset.place);
  if (place) {
    svg.addEventListener("click", (event) => {
      const p = at(event.clientX, event.clientY);
      place.elements.x.value = Math.round(p.x);
      place.elements.y.value = Math.round(p.y);
      place.requestSubmit();
    });
  }
  svg.addEventListener(
    "wheel",
    (event) => {
      event.preventDefault();
      cancelAnimationFrame(gliding);
      zoom(Math.exp(Math.max(-60, Math.min(60, event.deltaY)) / 400), event.clientX, event.clientY);
    },
    { passive: false },
  );

  document.querySelectorAll(`[data-zoom-for="${svg.id}"]`).forEach((tools) => {
    tools.hidden = false;
    tools.querySelectorAll("[data-zoom]").forEach((button) => {
      button.addEventListener("click", () => {
        const kind = button.dataset.zoom;
        const side = kind === "fit" ? size : Math.min(size, Math.max(size / CLOSEST, box.side * (kind === "in" ? 1 / STEP : STEP)));
        const most = size - side;
        const near = (from) => Math.min(Math.max(from + (box.side - side) / 2, 0), most);
        glide({ x: near(box.x), y: near(box.y), side });
      });
    });
  });

  if (layer) {
    // The letters first, so that the names are measured in them; not for long, on a slow line.
    const letters = document.fonts.load('italic 15px "Repetita Modern"', "aZ").catch(() => {});
    Promise.race([letters, new Promise((go) => setTimeout(go, 900))]).then(() => {
      draw();
      measure();
      write();
      new ResizeObserver(draw).observe(svg);
    });
  }
});
