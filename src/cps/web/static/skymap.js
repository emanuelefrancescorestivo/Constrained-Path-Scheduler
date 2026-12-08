// D230: the map's galaxy and a course's system pan and zoom within their rim. The universe is
// bounded: the view never leaves the drawing, and zooms from the whole of it to a fifth of it.
// A drag pans, a wheel or two fingers zoom, the buttons zoom by steps and "See it all" goes back
// to the whole. A tap that did not move still follows its link (an arm to its system, a planet to
// its numbers). Without this script the page shows the whole drawing and every link works.
// D231: while decorating, a tap places the chosen decoration where it fell.

const LEAST = 5; // the closest zoom: a fifth of the universe's side
const STEP = 1.4; // one button's zoom
const MOVED = 6; // pixels a pointer moves before it pans instead of tapping

document.querySelectorAll("svg[data-pan]").forEach((svg) => {
  const size = Number(svg.dataset.size) || 1000;
  const box = { x: 0, y: 0, side: size };
  const pointers = new Map();
  let moved = 0;
  let spread = 0;

  const draw = () => {
    box.side = Math.min(Math.max(box.side, size / LEAST), size);
    box.x = Math.min(Math.max(box.x, 0), size - box.side);
    box.y = Math.min(Math.max(box.y, 0), size - box.side);
    svg.setAttribute("viewBox", `${box.x} ${box.y} ${box.side} ${box.side}`);
  };

  // Where a point on the screen falls in the drawing, and how many units one pixel is: the
  // drawing is a square drawn whole in the middle of its box ("meet").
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
    const side = Math.min(Math.max(box.side * factor, size / LEAST), size);
    box.x = p.x - (p.x - box.x) * (side / box.side);
    box.y = p.y - (p.y - box.y) * (side / box.side);
    box.side = side;
    draw();
  };

  const middle = () => {
    const r = svg.getBoundingClientRect();
    return [r.left + r.width / 2, r.top + r.height / 2];
  };

  const apart = () => {
    const [a, b] = [...pointers.values()];
    return Math.hypot(a.x - b.x, a.y - b.y);
  };

  svg.classList.add("is-pannable");
  svg.addEventListener("pointerdown", (event) => {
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
  // D231: while decorating, a tap puts the chosen decoration where it fell, in the galaxy's
  // units; the server says whether the place is empty enough.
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
      zoom(event.deltaY > 0 ? 1.15 : 1 / 1.15, event.clientX, event.clientY);
    },
    { passive: false },
  );

  document.querySelectorAll(`[data-zoom-for="${svg.id}"]`).forEach((tools) => {
    tools.hidden = false;
    tools.querySelectorAll("[data-zoom]").forEach((button) => {
      button.addEventListener("click", () => {
        const kind = button.dataset.zoom;
        if (kind === "fit") {
          box.x = 0;
          box.y = 0;
          box.side = size;
          draw();
        } else {
          zoom(kind === "in" ? 1 / STEP : STEP, ...middle());
        }
      });
    });
  });
});
