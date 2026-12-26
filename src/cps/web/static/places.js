// The places a focus session is studied in (DECISIONS.md D320): the sea, the rain on a city's window, a fire, a forest,
// the stars, a café and a library, each a picture that moves, drawn here on a canvas from nothing but shapes. Each changes
// as the session goes: at every third of the length chosen something happens in it (cps/focusplaces.py says what), so what
// a student sees at the end is what staying brought.
//
// `PLACES[key](w, h)` sets a scene up for a picture of w by h and returns its painter, `(c, t, p, lit)`: on the 2D context
// `c`, at `t` seconds of its own time and `p` of the way through the session (0 to 1); `lit`, in the library, is how many
// lamps are on (else as many as `p` says). Everything random comes from a seeded generator, so a scene is the same scene
// at every visit, on the page and in its postcards (benchmarks/place_pictures.mjs draws those with this file).

const TAU = Math.PI * 2,
  clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)),
  lerp = (a, b, k) => a + (b - a) * k;
const ramp = (p, a, b) => {
  const k = clamp((p - a) / (b - a));
  return k * k * (3 - 2 * k);
};
const rng = (s) => () => {
  s = (s * 16807) % 2147483647;
  return (s - 1) / 2147483646;
};
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const ink = (h, a = 1) => `rgba(${rgb(h).join(",")},${a})`;
const mix = (a, b, k, al = 1) => {
  const A = rgb(a),
    B = rgb(b);
  return `rgba(${A.map((v, i) => Math.round(lerp(v, B[i], k))).join(",")},${al})`;
};
const down = (c, y0, y1, stops) => {
  const g = c.createLinearGradient(0, y0, 0, y1);
  stops.forEach(([o, col]) => g.addColorStop(o, col));
  return g;
};
const glow = (c, x, y, r, col, a) => {
  if (a <= 0 || r <= 0) return;
  const g = c.createRadialGradient(x, y, 0, x, y, r);
  g.addColorStop(0, ink(col, a));
  g.addColorStop(1, ink(col, 0));
  c.fillStyle = g;
  c.fillRect(x - r, y - r, 2 * r, 2 * r);
};
const disc = (c, x, y, r, col) => {
  c.fillStyle = col;
  c.beginPath();
  c.arc(x, y, r, 0, TAU);
  c.fill();
};
const sheet = (w, h) => {
  const e = document.createElement("canvas");
  e.width = Math.max(1, Math.round(w));
  e.height = Math.max(1, Math.round(h));
  return { e, c: e.getContext("2d") };
};
const soft = (e, w, h, n) => {
  let a = e;
  for (let k = 2; k <= n; k *= 2) {
    const s = sheet(w / k, h / k);
    s.c.imageSmoothingQuality = "high";
    s.c.drawImage(a, 0, 0, s.e.width, s.e.height);
    a = s.e;
  }
  for (let k = n / 2; k >= 1; k /= 2) {
    const s = sheet(w / k, h / k);
    s.c.imageSmoothingQuality = "high";
    s.c.drawImage(a, 0, 0, s.e.width, s.e.height);
    a = s.e;
  }
  return a;
};
const bokeh = (c, x, y, r, col, a) => {
  const g = c.createRadialGradient(x, y, r * 0.2, x, y, r);
  g.addColorStop(0, ink(col, a * 0.75));
  g.addColorStop(0.82, ink(col, a));
  g.addColorStop(1, ink(col, 0));
  c.fillStyle = g;
  c.beginPath();
  c.arc(x, y, r, 0, TAU);
  c.fill();
};
const stars = (r, n, w, h) =>
  Array.from({ length: n }, () => ({ x: r() * w, y: r() * h, s: 0.5 + r() * 1.3, f: 0.6 + r() * 2, o: r() * TAU }));
const twinkle = (c, list, t, a) => {
  if (a <= 0) return;
  list.forEach((s) => disc(c, s.x, s.y, s.s, `rgba(255,255,255,${(a * (0.45 + 0.45 * Math.sin(t * s.f + s.o))).toFixed(3)})`));
};
const falling = (c, w, h, t, every, seed = 0) => {
  const k = ((t + seed) % every) / 1.1;
  if (k > 1) return;
  const n = Math.floor((t + seed) / every),
    r = rng(91 + n * 37),
    x0 = w * (0.25 + r() * 0.6),
    y0 = h * (0.05 + r() * 0.12),
    x = x0 - k * w * 0.42,
    y = y0 + k * h * 0.13;
  const g = c.createLinearGradient(x, y, x + 70, y - 22);
  g.addColorStop(0, `rgba(255,255,255,${(1 - k) * 0.95})`);
  g.addColorStop(1, "rgba(255,255,255,0)");
  c.strokeStyle = g;
  c.lineWidth = 2;
  c.beginPath();
  c.moveTo(x, y);
  c.lineTo(x + 70, y - 22);
  c.stroke();
};

// On a laptop the clock keeps to the left (style.css, D320): there, what a scene is about stands right of the middle.
const beside = (w, there, else_) => w * (w > 800 ? there : else_);

export const PLACES = {
  rain(w, h) {
    const r = rng(7),
      city = sheet(w, h),
      c0 = city.c;
    [
      ["#29486a", "#9cc4e6", 0.5, 0.4],
      ["#1c3450", "#ffdc9f", 0.6, 0.5],
      ["#122338", "#ffc46b", 0.72, 0.55],
    ].forEach(([wall, win, y, den], k) => {
      for (let x = -20; x < w + 20; ) {
        const bw = (30 + r() * 44) * (1 + k * 0.3) * (w > h ? 1.5 : 1),
          top = h * (y - 0.02 - r() * 0.15);
        c0.fillStyle = wall;
        c0.fillRect(x, top, bw, h - top);
        for (let yy = top + 10; yy < h; yy += 15 + k * 4)
          for (let xx = x + 6; xx < x + bw - 8; xx += 12 + k * 3)
            if (r() < den * 0.55) {
              c0.fillStyle = ink(win, 0.35 + r() * 0.6);
              c0.fillRect(xx, yy, 5 + k, 7 + k * 2);
            }
        x += bw + 2 + r() * 8;
      }
    });
    const far = soft(city.e, w, h, 4),
      drop = sheet(64, 64),
      d = drop.c;
    for (let i = 0; i < 38; i++)
      bokeh(
        far.getContext("2d"),
        r() * w,
        h * (0.58 + r() * 0.4),
        10 + r() * 27,
        ["#ffb35c", "#ff7d6b", "#ffe2ad", "#7fc4ff", "#8fe0c0"][i % 5],
        0.2 + r() * 0.28,
      );
    let g = d.createRadialGradient(32, 24, 4, 32, 32, 30);
    g.addColorStop(0, "rgba(205,228,250,.10)");
    g.addColorStop(0.72, "rgba(14,28,46,.34)");
    g.addColorStop(1, "rgba(10,20,34,.05)");
    d.fillStyle = g;
    d.beginPath();
    d.arc(32, 32, 29, 0, TAU);
    d.fill();
    g = d.createLinearGradient(0, 34, 0, 60);
    g.addColorStop(0, "rgba(255,240,215,0)");
    g.addColorStop(1, "rgba(255,244,225,.75)");
    d.fillStyle = g;
    d.beginPath();
    d.arc(32, 32, 25, 0.25, Math.PI - 0.25);
    d.fill();
    disc(d, 22, 19, 4.5, "rgba(255,255,255,.9)");
    const wet = Array.from({ length: Math.round((w * h) / 2100) }, () => ({ x: r() * w, y: r() * h, s: 4 + r() ** 3 * 19 })),
      run = Array.from({ length: Math.round(w / 40) }, () => ({ x: r() * w, v: 26 + r() * 60, o: r() * 2000, s: 12 + r() * 10 }));
    const lines = Array.from({ length: 150 }, () => ({ x: r() * w * 1.2, v: 620 + r() * 420, o: r() * 3000, l: 14 + r() * 22 })),
      sky = stars(r, 70, w, h * 0.5);
    return (c, t, p) => {
      const calm = ramp(p, 0.29, 0.36),
        clear = ramp(p, 0.62, 0.69);
      c.fillStyle = down(c, 0, h * 0.75, [
        [0, mix("#0c1829", "#0a1638", clear)],
        [0.6, mix("#233a55", "#24407a", clear)],
        [1, mix("#3b5472", "#4a6596", clear)],
      ]);
      c.fillRect(0, 0, w, h);
      twinkle(c, sky, t, clear * 0.95);
      const mx = w * (h > w ? 0.9 : 0.79), // beside the clock on a phone, as the sea's
        my = h * lerp(0.24, 0.13, clear);
      glow(c, mx, my, 150, "#dfe9ff", 0.5 * clear);
      if (clear > 0) {
        c.globalAlpha = clear;
        disc(c, mx, my, 25, "#f7f3e6");
        disc(c, mx - 8, my - 5, 5, "#e6dfcd");
        disc(c, mx + 8, my + 7, 3.5, "#e6dfcd");
        c.globalAlpha = 1;
      }
      c.globalAlpha = 0.85 * (1 - clear);
      for (let i = 0; i < 5; i++) {
        const x = ((i * w * 0.31 + t * (5 + i)) % (w * 1.6)) - w * 0.3;
        glow(c, x, h * (0.06 + (i % 3) * 0.08), w * 0.42, "#5b7390", 0.35);
      }
      c.globalAlpha = 1;
      c.imageSmoothingEnabled = true;
      c.drawImage(far, 0, 0, w, h);
      if (p > 0.97) falling(c, w, h, t, 4.2);
      const a = 0.42 * (1 - calm * 0.65) * (1 - clear);
      if (a > 0.01) {
        c.strokeStyle = `rgba(205,226,250,${a})`;
        c.lineWidth = 1.1;
        c.beginPath();
        lines.forEach((q, i) => {
          if (i > 150 * (1 - calm * 0.7)) return;
          const y = ((t * q.v + q.o) % (h * 1.2)) - h * 0.1;
          c.moveTo(q.x - y * 0.1, y);
          c.lineTo(q.x - (y + q.l) * 0.1, y + q.l);
        });
        c.stroke();
      }
      c.globalAlpha = 0.9;
      wet.forEach((q) => c.drawImage(drop.e, q.x - q.s / 2, q.y - q.s / 2, q.s, q.s * 1.08));
      run.forEach((q) => {
        const y = ((t * q.v * (1 - clear * 0.8) + q.o) % (h * 1.25)) - 30,
          x = q.x + Math.sin(y * 0.03 + q.o) * 5;
        c.fillStyle = down(c, y - 120, y, [
          [0, "rgba(220,235,255,0)"],
          [1, "rgba(220,235,255,.17)"],
        ]);
        c.fillRect(x - q.s * 0.22, y - 120, q.s * 0.44, 120);
        c.drawImage(drop.e, x - q.s / 2, y - q.s * 0.6, q.s, q.s * 1.3);
      });
      c.globalAlpha = 1;
    };
  },

  sea(w, h) {
    const r = rng(21),
      sky = stars(r, 130, w, h * 0.52),
      hz = h * 0.55,
      glint = Array.from({ length: 90 }, () => ({ k: r(), x: r() * 2 - 1, f: 1 + r() * 2.4, o: r() * TAU }));
    return (c, t, p) => {
      const n = ramp(p, 0.1, 0.72);
      const via = (a, b, d) => (n < 0.5 ? mix(a, b, n * 2) : mix(b, d, n * 2 - 1));
      c.fillStyle = down(c, 0, hz, [
        [0, via("#4a3568", "#2a2560", "#0a1130")],
        [0.55, via("#c96a72", "#7a4a8c", "#1f2a5e")],
        [0.85, via("#f7a56a", "#e0769a", "#46508c")],
        [1, via("#ffd694", "#f7a08e", "#7a80b0")],
      ]);
      c.fillRect(0, 0, w, hz + 2);
      twinkle(c, sky, t, ramp(p, 0.4, 0.75) * 0.95);
      const sy = hz - 58 + ramp(p, 0, 0.5) * 118,
        sx = beside(w, 0.62, 0.5);
      c.save();
      c.beginPath();
      c.rect(0, 0, w, hz);
      c.clip();
      glow(c, sx, sy, 190, "#ffd089", 0.75 * (1 - n));
      disc(c, sx, sy, 34, mix("#fff0c4", "#ff9a6b", n));
      c.restore();
      const m = ramp(p, 0.42, 0.8),
        lx = h > w ? w * 0.9 : beside(w, 0.84, 0.74),
        ly = hz - m * h * 0.4;
      if (m > 0) {
        c.save();
        c.beginPath();
        c.rect(0, 0, w, hz);
        c.clip();
        glow(c, lx, ly, 150, "#dfe6ff", 0.45 * m);
        disc(c, lx, ly, 22, "#f6f1e2");
        disc(c, lx - 7, ly - 4, 4.5, "#e3dccb");
        c.restore();
      }
      c.fillStyle = mix("#5d3b62", "#161d44", n);
      c.beginPath();
      c.moveTo(0, hz);
      [
        [0.1, 16],
        [0.2, 28],
        [0.3, 12],
        [0.42, 0],
      ].forEach(([x, y]) => c.lineTo(w * x, hz - y));
      c.fill();
      c.fillStyle = down(c, hz, h, [
        [0, mix("#e08f72", "#38457e", n)],
        [0.25, mix("#8f5377", "#1b2a5e", n)],
        [1, mix("#2d2348", "#070d26", n)],
      ]);
      c.fillRect(0, hz, w, h - hz);
      const under = (x, col, a) => {
        if (a <= 0) return;
        glint.forEach((g) => {
          const y = hz + 4 + g.k ** 1.5 * (h - hz),
            d = (y - hz) / (h - hz),
            half = 14 + d * 70,
            l = 6 + d * 40;
          c.fillStyle = ink(col, clamp(a * (0.2 + 0.8 * Math.sin(t * g.f + g.o))));
          c.beginPath();
          c.ellipse(x + g.x * half, y, l / 2, 0.8 + d * 1.5, 0, 0, TAU);
          c.fill();
        });
      };
      const by = hz + 13,
        bx = ((t * 7 + w * 0.12) % (w * 1.5)) - w * 0.2,
        b = ramp(p, 0.3, 0.36) * (1 - ramp(p, 0.95, 1));
      if (b > 0) {
        c.save();
        c.globalAlpha = b;
        c.translate(bx, by + Math.sin(t * 1.3) * 1.5);
        c.rotate(Math.sin(t * 0.9) * 0.03);
        c.fillStyle = mix("#3a2036", "#0b1230", n);
        c.beginPath();
        c.moveTo(-24, -4);
        c.lineTo(26, -4);
        c.quadraticCurveTo(18, 8, 2, 8);
        c.quadraticCurveTo(-18, 8, -24, -4);
        c.fill();
        c.fillStyle = mix("#fff1dc", "#cdd4f0", n);
        c.beginPath();
        c.moveTo(1, -56);
        c.quadraticCurveTo(26, -30, 23, -8);
        c.lineTo(1, -8);
        c.fill();
        c.fillStyle = mix("#ffdcb8", "#a9b3dc", n);
        c.beginPath();
        c.moveTo(-2, -48);
        c.quadraticCurveTo(-18, -24, -21, -8);
        c.lineTo(-2, -8);
        c.fill();
        c.restore();
      }
      for (let i = 0; i < 7; i++) {
        const y0 = hz + 16 + (i / 6) ** 1.35 * (h - hz) * 0.86,
          A = 2.4 + i * 2.1,
          L = 46 + i * 26,
          s = 0.5 + i * 0.1;
        if (i === 3) {
          const cy = (t % 11) / 11,
            up = Math.sin(clamp(cy / 0.5) * Math.PI) * ramp(p, 0.62, 0.68);
          if (up > 0.02) {
            c.save();
            c.translate(beside(w, 0.7, 0.3), y0 + 50 - up * 62);
            c.scale(1.15, 1.15);
            c.rotate((cy - 0.25) * 0.5);
            c.fillStyle = mix("#2a1c3a", "#0c1433", n);
            c.beginPath();
            c.moveTo(-7, 44);
            c.bezierCurveTo(-5, 14, -8, 0, -44, -13);
            c.bezierCurveTo(-26, -24, -8, -18, 0, -6);
            c.bezierCurveTo(8, -18, 26, -24, 44, -13);
            c.bezierCurveTo(8, 0, 5, 14, 7, 44);
            c.fill();
            c.strokeStyle = "rgba(210,222,255,.35)";
            c.lineWidth = 1.4;
            c.stroke();
            c.restore();
          }
        }
        const wave = (x) => y0 + Math.sin(x / L + t * s + i) * A + Math.sin(x / (L * 0.43) - t * s * 0.7 + i * 2) * A * 0.4;
        c.beginPath();
        c.moveTo(0, h);
        for (let x = 0; x <= w + 8; x += 8) c.lineTo(x, wave(x));
        c.lineTo(w, h);
        c.closePath();
        c.fillStyle = mix(
          ["#c9788a", "#a8627f", "#864f74", "#683f66", "#4c3057", "#362548", "#251a38"][i],
          ["#33427c", "#2a386f", "#212e61", "#192552", "#121c43", "#0c1435", "#070d26"][i],
          n,
          0.86,
        );
        c.fill();
        const lit = ramp(p, 0.95, 1);
        c.strokeStyle =
          lit > 0 && i > 1
            ? `rgba(120,240,230,${0.2 + lit * 0.5 * (0.6 + 0.4 * Math.sin(t * 1.4 + i))})`
            : mix("#ffd9b0", "#9fb0ea", n, 0.26);
        c.lineWidth = lit > 0 && i > 1 ? 2.2 : 1.3;
        c.beginPath();
        for (let x = 0; x <= w + 8; x += 8) c[x ? "lineTo" : "moveTo"](x, wave(x));
        c.stroke();
      }
      under(sx, "#ffe3ab", 0.75 * (1 - n));
      under(lx, "#e8edff", 0.55 * m);
    };
  },

  fire(w, h) {
    const r = rng(5),
      room = sheet(w, h),
      c0 = room.c,
      wide = w > h,
      fw = Math.min(w * 0.8, 330),
      fx = beside(w, 0.64, 0.5),
      top = h * (wide ? 0.44 : 0.565),
      bot = h * (wide ? 0.95 : 0.775),
      half = fw * 0.36;
    c0.fillStyle = down(c0, 0, h, [
      [0, "#20161a"],
      [0.5, "#33201d"],
      [1, "#1b1110"],
    ]);
    c0.fillRect(0, 0, w, h);
    const X = fx - fw / 2;
    c0.save();
    c0.beginPath();
    c0.rect(X, top, fw, bot - top);
    c0.clip();
    for (let y = top, k = 0; y < bot; y += 17, k++)
      for (let x = X - (k % 2) * 19; x < X + fw; x += 38) {
        c0.fillStyle = mix("#6d3a2c", "#8a4a36", r());
        c0.fillRect(x + 1, y + 1, 36, 15);
        c0.fillStyle = "rgba(255,190,140,.07)";
        c0.fillRect(x + 1, y + 1, 36, 3);
      }
    c0.restore();
    c0.fillStyle = "#4a2c1f";
    c0.fillRect(X - 16, top - 20, fw + 32, 22);
    c0.fillStyle = "#6b4230";
    c0.fillRect(X - 16, top - 20, fw + 32, 6);
    [
      ["#b5563c", 26, 20],
      ["#d9a05a", 34, 14],
      ["#5f7f6d", 22, 17],
      ["#8c4d5f", 30, 15],
    ].forEach(([col, hh, ww], i) => {
      c0.fillStyle = col;
      c0.fillRect(X + 12 + i * 19, top - 20 - hh, ww, hh);
      c0.fillStyle = "rgba(255,235,200,.35)";
      c0.fillRect(X + 12 + i * 19 + 3, top - 20 - hh + 6, ww - 6, 2);
    });
    c0.fillStyle = "#e9dcc6";
    c0.fillRect(X + fw - 40, top - 52, 11, 32);
    c0.fillStyle = "#cbb896";
    c0.fillRect(X + fw - 46, top - 22, 23, 4);
    const hole = () => {
        const p = new Path2D();
        p.moveTo(fx - half, bot);
        p.lineTo(fx - half, top + 60);
        p.quadraticCurveTo(fx, top - 2, fx + half, top + 60);
        p.lineTo(fx + half, bot);
        p.closePath();
        return p;
      },
      inside = hole();
    c0.fillStyle = "#120a09";
    c0.fill(inside);
    c0.fillStyle = "#291a16";
    c0.fillRect(X - 26, bot, fw + 52, h - bot);
    const ww = wide ? fw * 0.36 : w * 0.8,
      wh = h * (wide ? 0.3 : 0.37),
      wx = w > 800 ? Math.min(fx + fw / 2 + 70, w - ww - 16) : wide ? w * 0.09 : fx - ww / 2,
      wy = h * (wide ? 0.1 : 0.145);
    const sparks = Array.from({ length: 22 }, () => ({ o: r(), x: r() * 2 - 1, f: 0.18 + r() * 0.24 })),
      snow = Array.from({ length: 60 }, () => ({ x: r(), o: r(), v: 0.08 + r() * 0.1, s: 0.8 + r() * 1.6 }));
    return (c, t, p) => {
      const k = 0.42 + 0.13 * ramp(p, 0, 0.29) + 0.45 * ramp(p, 0.29, 0.36),
        fl = 0.86 + 0.09 * Math.sin(t * 7.3) + 0.05 * Math.sin(t * 13.1);
      c.drawImage(room.e, 0, 0, w, h);
      const n = ramp(p, 0.9, 1);
      c.fillStyle = down(c, wy, wy + wh, [
        [0, "#101a36"],
        [1, "#2b3b63"],
      ]);
      c.fillRect(wx, wy, ww, wh);
      c.save();
      c.beginPath();
      c.rect(wx, wy, ww, wh);
      c.clip();
      c.fillStyle = mix("#1b2748", "#dfe8fa", n);
      c.beginPath();
      c.moveTo(wx, wy + wh);
      c.quadraticCurveTo(wx + ww * 0.3, wy + wh * 0.6, wx + ww * 0.6, wy + wh * 0.82);
      c.quadraticCurveTo(wx + ww * 0.85, wy + wh * 0.62, wx + ww, wy + wh * 0.85);
      c.lineTo(wx + ww, wy + wh);
      c.fill();
      if (n > 0)
        snow.forEach((s) =>
          disc(
            c,
            wx + ((s.x + Math.sin(t * 0.6 + s.o * 9) * 0.03) % 1) * ww,
            wy + ((s.o + t * s.v) % 1) * wh,
            s.s,
            `rgba(255,255,255,${0.85 * n})`,
          ),
        );
      c.restore();
      c.strokeStyle = "#5b3a2a";
      c.lineWidth = 6;
      c.strokeRect(wx, wy, ww, wh);
      c.lineWidth = 3;
      c.beginPath();
      c.moveTo(wx + ww / 2, wy);
      c.lineTo(wx + ww / 2, wy + wh);
      c.moveTo(wx, wy + wh / 2);
      c.lineTo(wx + ww, wy + wh / 2);
      c.stroke();
      c.save();
      c.clip(inside);
      glow(c, fx, bot - 20, half * 1.9, "#ff7a24", 0.75 * k * fl);
      const logs = () =>
        [
          [-0.72, -15, 1.3, 0.06],
          [-0.5, -26, 1.02, -0.09],
        ].forEach(([x, y, l, a]) => {
          c.save();
          c.fillStyle = "#4a2a1c";
          c.translate(fx + half * x, bot + y);
          c.rotate(a);
          c.beginPath();
          c.roundRect(0, 0, half * l * 1.1, 15, 7);
          c.fill();
          c.fillStyle = `rgba(255,120,40,${0.5 * k * fl})`;
          c.fillRect(8, 2, half * l * 0.9, 3);
          c.fillStyle = "#3a2017";
          c.restore();
        });
      const H = (bot - top) * 0.6 * k;
      [
        ["#c9330f", 1, 1.16, 0],
        ["#f2641c", 0.8, 0.98, 1],
        ["#ff9a2e", 0.6, 0.78, 2],
        ["#ffd25e", 0.4, 0.55, 3],
        ["#fff3c0", 0.2, 0.3, 4],
      ].forEach(([col, ww2, hh, z]) => {
        c.fillStyle = ink(col, 0.94);
        [-0.62, -0.32, 0.02, 0.36, 0.64].forEach((x, i) => {
          const tall = H * hh * [0.55, 0.86, 1.05, 0.8, 0.52][i] * (0.86 + 0.14 * Math.sin(t * (3.1 + i * 0.7) + z * 0.4 + i)),
            W = half * 0.34 * (0.55 + ww2 * 0.6),
            X0 = fx + x * half * (0.62 + ww2 * 0.24),
            sw = Math.sin(t * (2.2 + i * 0.4) + i * 2 + z * 0.3) * 9 * k,
            y0 = bot - 16;
          c.beginPath();
          c.moveTo(X0 - W, y0);
          c.bezierCurveTo(X0 - W * 1.15, y0 - tall * 0.42, X0 - W * 0.2 + sw * 0.4, y0 - tall * 0.62, X0 + sw, y0 - tall);
          c.bezierCurveTo(X0 + W * 0.34 + sw * 0.5, y0 - tall * 0.62, X0 + W * 1.15, y0 - tall * 0.42, X0 + W, y0);
          c.quadraticCurveTo(X0, y0 + 14, X0 - W, y0);
          c.fill();
        });
      });
      logs();
      c.globalCompositeOperation = "lighter";
      sparks.forEach((q, i) => {
        const a = (q.o + t * q.f) % 1;
        disc(
          c,
          fx + q.x * half * 0.6 + Math.sin(a * 9 + i) * 8,
          bot - 40 - a * (bot - top) * 0.9,
          1.3,
          `rgba(255,205,120,${(1 - a) * k})`,
        );
      });
      c.restore();
      c.globalCompositeOperation = "lighter";
      glow(c, fx, bot - 10, fw * 1.1, "#ff7a2a", 0.2 * k * fl);
      c.globalCompositeOperation = "source-over";
      const cat = ramp(p, 0.62, 0.68);
      if (cat > 0) {
        const q = 1 + Math.sin(t * 1.5) * 0.018;
        c.save();
        c.globalAlpha = cat;
        c.translate(fx + half * 0.55, bot + 16);
        c.scale(wide ? 1.05 : 1, wide ? 1.05 : 1);
        c.fillStyle = "rgba(0,0,0,.35)";
        c.beginPath();
        c.ellipse(0, 3, 52, 7, 0, 0, TAU);
        c.fill();
        c.fillStyle = "#3b2f35";
        c.beginPath();
        c.ellipse(0, -17 * q, 43, 20 * q, 0, 0, TAU);
        c.fill();
        c.beginPath();
        c.moveTo(-46, -20);
        c.lineTo(-43, -36);
        c.lineTo(-33, -28);
        c.lineTo(-25, -37);
        c.lineTo(-19, -21);
        c.arc(-32, -16, 15, -0.3, Math.PI + 0.3);
        c.fill();
        c.strokeStyle = "#3b2f35";
        c.lineWidth = 9;
        c.lineCap = "round";
        c.beginPath();
        c.moveTo(38, -10);
        c.quadraticCurveTo(26, 6, -12, -1);
        c.stroke();
        c.strokeStyle = "rgba(255,160,90,.55)";
        c.lineWidth = 2;
        c.beginPath();
        c.ellipse(0, -17 * q, 42, 19.5 * q, 0, Math.PI * 1.08, Math.PI * 1.8);
        c.stroke();
        c.strokeStyle = "#e8cdb8";
        c.lineWidth = 1.5;
        c.beginPath();
        c.arc(-37, -16, 3, 0.1, Math.PI - 0.1);
        c.moveTo(-24, -16);
        c.arc(-27, -16, 3, 0.1, Math.PI - 0.1);
        c.stroke();
        c.restore();
      }
    };
  },

  stars(w, h) {
    const r = rng(12),
      S = Math.hypot(w, h) * 1.5,
      way = sheet(S, S),
      c0 = way.c,
      gs = () => (r() + r() + r() - 1.5) / 1.5;
    for (let i = 0; i < 26; i++)
      glow(
        c0,
        S * r(),
        S / 2 + gs() * S * 0.12,
        S * (0.06 + r() * 0.1),
        ["#6b5bd6", "#3f7fd0", "#b05fb0", "#3fb7b0"][i % 4],
        0.2,
      );
    for (let i = 0; i < 2200; i++) {
      c0.fillStyle = `rgba(255,255,255,${0.2 + r() * 0.75})`;
      const s = r() ** 5 * 2 + 0.5;
      c0.fillRect(r() * S, S / 2 + gs() * S * 0.19, s, s);
    }
    for (let i = 0; i < 700; i++) {
      c0.fillStyle = `rgba(255,255,255,${0.15 + r() * 0.6})`;
      const s = r() ** 4 * 1.8 + 0.5;
      c0.fillRect(r() * S, r() * S, s, s);
    }
    const sky = stars(r, 90, w, h * 0.7),
      nodes = [
        [0, 0],
        [-62, -26],
        [-104, -8],
        [-74, 34],
        [30, -58],
        [66, -92],
        [104, -46],
        [78, 22],
        [36, 70],
        [92, 86],
      ],
      links = [
        [0, 1],
        [1, 2],
        [1, 3],
        [0, 4],
        [4, 5],
        [4, 6],
        [0, 7],
        [7, 8],
        [8, 9],
      ];
    return (c, t, p) => {
      c.fillStyle = down(c, 0, h, [
        [0, "#060919"],
        [0.6, "#121a44"],
        [0.85, "#372c63"],
        [1, "#6a4a78"],
      ]);
      c.fillRect(0, 0, w, h);
      c.save();
      c.globalAlpha = 0.3 + 0.7 * ramp(p, 0.29, 0.36);
      c.translate(w * 0.5, h * 0.42);
      c.rotate(-0.72 + t * 0.0035);
      c.drawImage(way.e, -S / 2, -S / 2);
      c.restore();
      twinkle(c, sky, t, 0.9);
      if (p > 0.64) {
        falling(c, w, h, t, 3.1);
        falling(c, w, h, t, 5.3, 2);
      }
      const cx = beside(w, 0.68, 0.5),
        cy = h * (w > h ? 0.44 : 0.68),
        z = w > h ? 1.1 : 1,
        on = (i) => clamp(p * nodes.length * 1.02 - i);
      links.forEach(([a, b], i) => {
        const k = on(i + 1);
        if (k <= 0) return;
        const A = nodes[a],
          B = nodes[b];
        c.strokeStyle = `rgba(190,215,255,${0.75 * k})`;
        c.lineWidth = 1.5;
        c.beginPath();
        c.moveTo(cx + A[0] * z, cy + A[1] * z);
        c.lineTo(cx + lerp(A[0], B[0], k) * z, cy + lerp(A[1], B[1], k) * z);
        c.stroke();
      });
      nodes.forEach(([x, y], i) => {
        const k = on(i),
          s = (i ? 3.1 : 5.4) * (0.6 + 0.4 * k);
        if (k > 0)
          glow(c, cx + x * z, cy + y * z, (i ? 19 : 34) * (0.8 + 0.2 * Math.sin(t * 2 + i)), i ? "#bcd6ff" : "#ffe7a6", 0.75 * k);
        disc(c, cx + x * z, cy + y * z, s, `rgba(255,255,255,${0.3 + 0.7 * k})`);
      });
      c.fillStyle = "#0a0d20";
      c.beginPath();
      c.moveTo(0, h);
      c.lineTo(0, h * 0.93);
      c.quadraticCurveTo(w * 0.25, h * 0.86, w * 0.55, h * 0.93);
      c.quadraticCurveTo(w * 0.8, h * 0.97, w, h * 0.9);
      c.lineTo(w, h);
      c.fill();
      c.save();
      c.translate(beside(w, 0.84, 0.24), h * (w > 800 ? 0.95 : 0.894));
      glow(c, 0, -10, 46, "#ffc873", 0.55);
      c.fillStyle = "#e79a4a";
      c.beginPath();
      c.moveTo(-26, 3);
      c.lineTo(0, -28);
      c.lineTo(26, 3);
      c.fill();
      c.fillStyle = "#ffdf9e";
      c.beginPath();
      c.moveTo(-8, 3);
      c.lineTo(0, -22);
      c.lineTo(8, 3);
      c.fill();
      c.restore();
    };
  },

  forest(w, h) {
    const r = rng(33),
      rows = [0, 1, 2, 3].map((k) => {
        const list = [];
        for (let x = -20; x < w + 40; x += (26 + k * 24) * (0.7 + r() * 0.9) * (w > h ? 1.4 : 1))
          list.push({ x, s: (5 + k * 6.5) * (0.7 + r() * 0.7), l: r() * 0.08 - 0.04 });
        return list;
      }),
      dust = Array.from({ length: 46 }, () => ({ x: r() * w, y: r() * h, v: 4 + r() * 9, o: r() * TAU, s: 0.8 + r() * 1.7 })),
      fly = Array.from({ length: 24 }, () => ({ x: r() * w, y: h * (0.52 + r() * 0.36), o: r() * TAU, f: 0.5 + r() })),
      ferns = Array.from({ length: Math.round(w / 22) }, () => ({ x: r() * w, s: 22 + r() * 30, y: h * (0.86 + r() * 0.12) }));
    return (c, t, p) => {
      const n = ramp(p, 0.5, 1);
      c.fillStyle = down(c, 0, h, [
        [0, mix("#3f6a58", "#101d2c", n)],
        [0.45, mix("#a9bf7c", "#2d4c50", n)],
        [0.72, mix("#ecd795", "#b9774f", n)],
        [1, mix("#6f8a4c", "#1f2f2b", n)],
      ]);
      c.fillRect(0, 0, w, h);
      glow(c, w * 0.78, h * 0.42, w * 0.7, "#fff1b8", 0.75 * (1 - n * 0.75));
      rows.forEach((row, k) => {
        const col = mix(["#8aa777", "#56795a", "#2f5342", "#17352c"][k], ["#3f5f63", "#294549", "#182f33", "#0b1a1d"][k], n);
        c.fillStyle = col;
        row.forEach((q) => {
          c.beginPath();
          c.moveTo(q.x - q.s * 0.5, -5);
          c.lineTo(q.x + q.s * 0.5, -5);
          c.lineTo(q.x + q.s * 0.62 + q.l * h, h * (0.78 + k * 0.06));
          c.lineTo(q.x - q.s * 0.62 + q.l * h, h * (0.78 + k * 0.06));
          c.fill();
          if (k > 0)
            for (let i = 0; i < 3; i++) {
              const y = h * (0.1 + i * 0.13) + q.s;
              c.beginPath();
              c.moveTo(q.x, y);
              c.quadraticCurveTo(
                q.x + (i % 2 ? 1 : -1) * q.s * 2.2,
                y - q.s * 1.1,
                q.x + (i % 2 ? 1 : -1) * q.s * 3.6,
                y - q.s * 2.6,
              );
              c.lineWidth = q.s * 0.16;
              c.strokeStyle = col;
              c.stroke();
            }
        });
        c.beginPath();
        c.moveTo(0, h);
        for (let x = 0; x <= w + 10; x += 10) c.lineTo(x, h * (0.745 + k * 0.055) + Math.sin(x / (50 + k * 13) + k * 2) * 8);
        c.lineTo(w, h);
        c.fill();
        if (k === (w > h ? 2 : 1)) {
          const a = ramp(p, 0.6, 0.68);
          if (a > 0) {
            const x = w * (w > h ? 0.6 : 0.5),
              y = h * (w > h ? 0.872 : 0.808),
              s = w > h ? 1.3 : 1.24,
              up = Math.sin(t * 0.5) > 0.2 ? 1 : 0.35;
            c.save();
            c.globalAlpha = a;
            c.translate(x, y);
            c.scale(s, s);
            c.fillStyle = c.strokeStyle = mix("#3a2a1c", "#120d10", n);
            c.lineCap = "round";
            c.beginPath();
            c.ellipse(0, -42, 27, 13.5, -0.05, 0, TAU);
            c.fill();
            c.lineWidth = 4.2;
            [
              [-19, -36, -21, 0],
              [-13, -34, -11, 0],
              [15, -36, 15, 0],
              [21, -36, 24, 0],
            ].forEach(([a1, b1, a2, b2]) => {
              c.beginPath();
              c.moveTo(a1, b1);
              c.lineTo((a1 + a2) / 2 + 1.5, (b1 + b2) / 2);
              c.lineTo(a2, b2);
              c.stroke();
            });
            c.lineWidth = 10;
            c.beginPath();
            c.moveTo(-19, -47);
            c.quadraticCurveTo(-31, -58, -34, -58 - 16 * up);
            c.stroke();
            const hx = -37,
              hy = -64 - 16 * up;
            c.beginPath();
            c.ellipse(hx - 4, hy, 11, 6, 0.25, 0, TAU);
            c.fill();
            c.lineWidth = 2.2;
            [
              [1, 1],
              [1.35, 0.82],
            ].forEach(([m, q]) => {
              c.beginPath();
              c.moveTo(hx + 4, hy - 4);
              c.quadraticCurveTo(hx + 16 * m, hy - 14 * q, hx + 9 * m, hy - 34 * q);
              c.moveTo(hx + 13 * m, hy - 17 * q);
              c.lineTo(hx + 23 * m, hy - 25 * q);
              c.moveTo(hx + 12.5 * m, hy - 25 * q);
              c.lineTo(hx + 1 * m, hy - 34 * q);
              c.stroke();
            });
            c.beginPath();
            c.moveTo(26, -48);
            c.quadraticCurveTo(33, -46, 31, -38);
            c.lineWidth = 5;
            c.stroke();
            c.restore();
          }
        }
      });
      c.save();
      c.globalCompositeOperation = "lighter";
      for (let i = 0; i < 6; i++) {
        const x = w * (0.2 + i * 0.2) + Math.sin(t * 0.2 + i) * 10;
        c.fillStyle = down(c, 0, h * 0.85, [
          [0, `rgba(255,240,180,${0.2 * (1 - n)})`],
          [1, "rgba(255,240,180,0)"],
        ]);
        c.beginPath();
        c.moveTo(x + w * 0.24, -10);
        c.lineTo(x + w * 0.33, -10);
        c.lineTo(x - w * 0.05, h * 0.85);
        c.lineTo(x - w * 0.24, h * 0.85);
        c.fill();
      }
      c.restore();
      dust.forEach((d) => {
        const y = h - ((d.y + t * d.v) % h);
        disc(c, d.x + Math.sin(t * 0.5 + d.o) * 12, y, d.s, `rgba(255,250,215,${0.55 * (1 - n * 0.7)})`);
      });
      const b = ramp(p, 0.3, 0.36) * (1 - n);
      if (b > 0) {
        c.strokeStyle = `rgba(28,46,40,${0.92 * b})`;
        c.lineWidth = 3;
        c.lineCap = "round";
        for (let i = 0; i < 6; i++) {
          const x = ((t * 26 + i * 40) % (w * 1.6)) - w * 0.2,
            y = h * 0.3 + Math.abs(i - 2.5) * 12 - x * 0.08,
            f = Math.sin(t * 7 + i) * 7;
          c.beginPath();
          c.moveTo(x - 14, y - f);
          c.quadraticCurveTo(x - 6, y - 5, x, y);
          c.quadraticCurveTo(x + 6, y - 5, x + 14, y - f);
          c.stroke();
        }
      }
      c.strokeStyle = mix("#274a34", "#0a1719", n);
      ferns.forEach((f, i) => {
        for (let j = -3; j <= 3; j++) {
          c.lineWidth = 2.6;
          c.beginPath();
          c.moveTo(f.x, f.y + 26);
          c.quadraticCurveTo(
            f.x + j * f.s * 0.2,
            f.y - f.s * 0.5,
            f.x + j * f.s * 0.42 + Math.sin(t * 0.8 + i) * 2,
            f.y - f.s * (0.75 - Math.abs(j) * 0.12),
          );
          c.stroke();
        }
      });
      const l = ramp(p, 0.93, 1);
      if (l > 0)
        fly.forEach((f) => {
          const a = clamp(Math.sin(t * f.f + f.o)) * l;
          if (a > 0.02) {
            const x = f.x + Math.sin(t * 0.4 + f.o) * 26,
              y = f.y + Math.cos(t * 0.5 + f.o * 2) * 18;
            glow(c, x, y, 17, "#e8ff9a", 0.8 * a);
            disc(c, x, y, 1.9, `rgba(250,255,210,${a})`);
          }
        });
    };
  },

  cafe(w, h) {
    const r = rng(77),
      back = sheet(w, h),
      c0 = back.c,
      wide = w > h;
    c0.fillStyle = down(c0, 0, h, [
      [0, "#3b2418"],
      [0.6, "#6d4327"],
      [1, "#2a1810"],
    ]);
    c0.fillRect(0, 0, w, h);
    c0.fillStyle = "#24364a";
    c0.fillRect(w * 0.08, h * (wide ? 0.32 : 0.2), w * 0.84, h * (wide ? 0.34 : 0.4));
    c0.fillStyle = "#1a2838";
    c0.fillRect(w * 0.08, h * (wide ? 0.56 : 0.5), w * 0.84, h * 0.1);
    const far = soft(back.e, w, h, 4),
      f0 = far.getContext("2d");
    f0.save();
    f0.beginPath();
    f0.rect(w * 0.08, h * (wide ? 0.32 : 0.2), w * 0.84, h * (wide ? 0.34 : 0.4));
    f0.clip();
    for (let i = 0; i < 44; i++)
      bokeh(
        f0,
        w * (0.08 + r() * 0.84),
        h * (wide ? 0.33 + r() * 0.31 : 0.27 + r() * 0.31),
        8 + r() * 21,
        ["#ffcf87", "#ff9d5c", "#fff0cf", "#8fc7f0", "#ff7f6e"][i % 5],
        0.22 + r() * 0.36,
      );
    f0.restore();
    f0.strokeStyle = "#2a170e";
    f0.lineWidth = 7;
    f0.strokeRect(w * 0.08, h * (wide ? 0.32 : 0.2), w * 0.84, h * (wide ? 0.34 : 0.4));
    f0.lineWidth = 4;
    f0.beginPath();
    [0.36, 0.64].forEach((x) => {
      f0.moveTo(w * x, h * (wide ? 0.32 : 0.2));
      f0.lineTo(w * x, h * (wide ? 0.66 : 0.6));
    });
    f0.stroke();
    [
      [0.2, 1, "#3a211a", "#1e120e"],
      [0.47, -1, "#46302a", "#2c1a12"],
    ].forEach(([x, m, coat, hair]) => {
      const X = w * x,
        Y = h * (wide ? 0.8 : 0.69),
        q = wide ? 1.35 : 1.15;
      f0.save();
      f0.translate(X, Y);
      f0.scale(q * m, q);
      f0.fillStyle = coat;
      f0.beginPath();
      f0.moveTo(-38, 4);
      f0.quadraticCurveTo(-37, -44, -4, -49);
      f0.quadraticCurveTo(28, -46, 33, 4);
      f0.fill();
      disc(f0, 2, -67, 17.5, "#8f5f44");
      f0.fillStyle = hair;
      f0.beginPath();
      f0.arc(-1, -70, 19, Math.PI * 0.72, Math.PI * 1.86);
      f0.fill();
      f0.restore();
    });
    const lamps = wide ? [0.2, 0.5, 0.8] : [0.17, 0.5, 0.83],
      ty = h * (wide ? 0.8 : 0.69);
    return (c, t, p) => {
      c.imageSmoothingEnabled = true;
      c.drawImage(far, 0, 0, w, h);
      const on = [1, ramp(p, 0.3, 0.35), ramp(p, 0.3, 0.37)],
        eve = ramp(p, 0.92, 1);
      if (eve > 0)
        for (let i = 0; i < 26; i++) {
          const x = (i / 25) * w,
            y = h * (wide ? 0.33 : 0.21) + Math.sin((i / 25) * Math.PI * 3) ** 2 * 26;
          glow(c, x, y, 17, ["#ffd27a", "#ff9d86", "#ffe9b8"][i % 3], eve * (0.55 + 0.35 * Math.sin(t * 2 + i)));
          disc(c, x, y, 2.6, `rgba(255,244,214,${eve})`);
        }
      lamps.forEach((x, i) => {
        const X = w * x + Math.sin(t * 0.5 + i) * 1.5,
          y = h * (0.09 + (i % 2) * 0.03);
        c.strokeStyle = "#1a0f0a";
        c.lineWidth = 2;
        c.beginPath();
        c.moveTo(w * x, 0);
        c.lineTo(X, y);
        c.stroke();
        glow(c, X, y + 22, 120, "#ffc46a", 0.55 * on[i]);
        c.fillStyle = "#23150f";
        c.beginPath();
        c.moveTo(X - 7, y);
        c.lineTo(X + 7, y);
        c.lineTo(X + 24, y + 22);
        c.lineTo(X - 24, y + 22);
        c.fill();
        disc(c, X, y + 24, 7.5, mix("#6b4a30", "#fff2c9", on[i]));
      });
      c.fillStyle = down(c, ty, h, [
        [0, "#9a6438"],
        [0.1, "#7c4d2a"],
        [1, "#3f2414"],
      ]);
      c.fillRect(0, ty, w, h - ty);
      c.fillStyle = "rgba(255,220,170,.4)";
      c.fillRect(0, ty, w, 2.5);
      const cx = beside(w, 0.74, 0.62),
        cy = ty + 34;
      c.fillStyle = "rgba(0,0,0,.28)";
      c.beginPath();
      c.ellipse(cx + 6, cy + 8, 58, 11, 0, 0, TAU);
      c.fill();
      c.fillStyle = "#f3e9da";
      c.beginPath();
      c.ellipse(cx, cy + 3, 54, 10, 0, 0, TAU);
      c.fill();
      c.fillStyle = "#fffaf0";
      c.beginPath();
      c.moveTo(cx - 33, cy - 44);
      c.lineTo(cx + 33, cy - 44);
      c.quadraticCurveTo(cx + 31, cy + 1, cx, cy + 1);
      c.quadraticCurveTo(cx - 31, cy + 1, cx - 33, cy - 44);
      c.fill();
      c.strokeStyle = "#fffaf0";
      c.lineWidth = 7;
      c.beginPath();
      c.arc(cx + 35, cy - 27, 11, -1.4, 1.5);
      c.stroke();
      c.fillStyle = "#e2d3bd";
      c.beginPath();
      c.moveTo(cx + 12, cy - 44);
      c.lineTo(cx + 33, cy - 44);
      c.quadraticCurveTo(cx + 31, cy + 1, cx + 2, cy + 1);
      c.quadraticCurveTo(cx + 18, cy - 10, cx + 12, cy - 44);
      c.fill();
      c.fillStyle = "#5a3018";
      c.beginPath();
      c.ellipse(cx, cy - 44, 31, 6.5, 0, 0, TAU);
      c.fill();
      c.fillStyle = "#c68a53";
      c.beginPath();
      c.ellipse(cx - 3, cy - 44, 17, 3.2, 0, 0, TAU);
      c.fill();
      c.lineCap = "round";
      for (let i = 0; i < 3; i++) {
        const g = down(c, cy - 170, cy - 50, [
          [0, "rgba(255,255,255,0)"],
          [0.6, "rgba(255,248,236,.28)"],
          [1, "rgba(255,255,255,0)"],
        ]);
        c.strokeStyle = g;
        c.lineWidth = 9 - i * 2;
        c.beginPath();
        for (let y = 0; y <= 120; y += 6)
          c[y ? "lineTo" : "moveTo"](cx - 13 + i * 13 + Math.sin(y * 0.05 - t * 1.6 + i * 1.7) * (3 + y * 0.09), cy - 50 - y);
        c.stroke();
      }
      const k = ramp(p, 0.62, 0.68);
      if (k > 0) {
        const x = beside(w, 0.58, 0.27),
          y = ty + 34;
        c.save();
        c.globalAlpha = k;
        c.translate(x, y);
        c.fillStyle = "rgba(0,0,0,.25)";
        c.beginPath();
        c.ellipse(4, 8, 52, 10, 0, 0, TAU);
        c.fill();
        c.fillStyle = "#f3e9da";
        c.beginPath();
        c.ellipse(0, 3, 50, 10, 0, 0, TAU);
        c.fill();
        [
          [-27, 0.6, 9],
          [-14, 0.3, 13],
          [2, 0, 15],
          [18, -0.3, 13],
          [30, -0.6, 9],
        ].forEach(([q, a, s], i) => {
          c.save();
          c.translate(q, -8 - s * 0.4);
          c.rotate(a * -0.6);
          c.fillStyle = i % 2 ? "#d18a3c" : "#e3a152";
          c.beginPath();
          c.ellipse(0, 0, 10.5, s, 0, 0, TAU);
          c.fill();
          c.fillStyle = "rgba(255,235,190,.35)";
          c.beginPath();
          c.ellipse(-2, -s * 0.4, 5, s * 0.35, 0, 0, TAU);
          c.fill();
          c.restore();
        });
        c.restore();
      }
    };
  },

  library(w, h) {
    const r = rng(41),
      sky = stars(r, 60, w, h * 0.42),
      wide = w > h,
      room = sheet(w, h),
      c0 = room.c,
      cols = wide ? 5 : 3,
      bw = w / cols;
    c0.fillStyle = down(c0, 0, h, [
      [0, "#2a1c16"],
      [0.55, "#3e2a1e"],
      [1, "#1a110d"],
    ]);
    c0.fillRect(0, 0, w, h);
    for (let i = 0; i <= cols; i++) {
      const x = i * bw - bw * 0.16;
      c0.fillStyle = "#4b3223";
      c0.fillRect(x, h * 0.05, bw * 0.32, h * 0.5);
      for (let y = 0; y < 8; y++)
        for (let k = 0, X = x + 5; X < x + bw * 0.32 - 8; k++) {
          const s = 4 + r() * 5,
            hh = h * 0.036 * (0.7 + r() * 0.3);
          c0.fillStyle = ["#7d3f33", "#8f6a3a", "#3f5c55", "#6a4a63", "#a4764a", "#39506e"][Math.floor(r() * 6)];
          c0.fillRect(X, h * 0.105 + y * h * 0.056 - hh, s, hh);
          X += s + 1;
        }
      for (let y = 0; y < 8; y++) {
        c0.fillStyle = "#2c1c14";
        c0.fillRect(x, h * 0.105 + y * h * 0.056, bw * 0.32, 3);
      }
    }
    c0.globalCompositeOperation = "destination-out";
    const win = [];
    for (let i = 0; i < cols; i++) {
      const x = i * bw + bw * 0.24,
        W = bw * 0.52,
        y = h * 0.09,
        H = h * 0.4;
      win.push([x, y, W, H]);
      c0.beginPath();
      c0.moveTo(x, y + H);
      c0.lineTo(x, y + W / 2);
      c0.arc(x + W / 2, y + W / 2, W / 2, Math.PI, 0);
      c0.lineTo(x + W, y + H);
      c0.fill();
    }
    c0.globalCompositeOperation = "source-over";
    c0.strokeStyle = "#5e4230";
    c0.lineWidth = 3;
    win.forEach(([x, y, W, H]) => {
      c0.beginPath();
      c0.moveTo(x + W / 2, y);
      c0.lineTo(x + W / 2, y + H);
      for (let k = 1; k < 4; k++) {
        c0.moveTo(x, y + H * k * 0.25 + 8);
        c0.lineTo(x + W, y + H * k * 0.25 + 8);
      }
      c0.stroke();
    });
    const seats = [];
    [
      [0.6, 0.62],
      [0.715, 0.82],
      [0.85, 1.06],
    ].forEach(([y, s], k) => {
      const n = wide ? 5 : [4, 3, 3][k];
      for (let i = 0; i < n; i++)
        seats.push({
          x: w * ((i + 0.5) / n),
          y: h * y,
          s: s * (wide ? 0.95 : 0.92),
          k,
          coat: ["#5a6f8f", "#9a5a50", "#5f7d62", "#7a5f8c", "#a07b46", "#4f7a80"][(i + k * 2) % 6],
          hair: ["#2a1c18", "#5b3b22", "#1b1b22", "#7c4e2a", "#3a2a2a"][(i * 2 + k) % 5],
        });
    });
    // Who sits down in what order: a few already there, then one, then the rest of the middle row, then all.
    const order = wide ? [1, 4, 8, 11, 13, 6, 5, 7, 9, 0, 14, 2, 12, 3, 10] : [1, 3, 8, 5, 4, 6, 0, 9, 2, 7],
      [few, more, row] = wide ? [5, 6, 9] : [3, 4, 6],
      lamps = (p) =>
        few +
        (more - few) * ramp(p, 0.29, 0.36) +
        (row - more) * ramp(p, 0.62, 0.69) +
        (seats.length - row) * ramp(p, 0.9, 1);
    return (c, t, p, lit = lamps(p)) => {
      c.fillStyle = down(c, 0, h * 0.55, [
        [0, "#0b1433"],
        [1, "#33437e"],
      ]);
      c.fillRect(0, 0, w, h * 0.6);
      twinkle(c, sky, t, 0.9);
      glow(c, w * 0.72, h * 0.17, 90, "#e6ecff", 0.4);
      disc(c, w * 0.72, h * 0.17, 15, "#f5f0e0");
      c.drawImage(room.e, 0, 0, w, h);
      seats.forEach((q, i) => {
        const rank = order.indexOf(i),
          a = clamp(lit - rank),
          s = q.s,
          f = a > 0 && a < 1 ? 0.6 + 0.4 * Math.sin(t * 30) : 1;
        c.save();
        c.translate(q.x, q.y);
        c.scale(s, s);
        if (a > 0) {
          c.globalAlpha = a;
          c.fillStyle = q.coat;
          c.beginPath();
          c.moveTo(-33, 2);
          c.quadraticCurveTo(-31, -34, -4, -36);
          c.quadraticCurveTo(26, -34, 28, 2);
          c.fill();
          disc(c, -3, -50, 14.5, "#d9a988");
          c.fillStyle = q.hair;
          c.beginPath();
          c.arc(-3, -53, 15.5, Math.PI * 0.98, Math.PI * 2.02);
          c.fill();
          c.globalAlpha = 1;
        }
        c.fillStyle = mix("#4a3021", "#8a5c38", a);
        c.fillRect(-60, 0, 120, 9);
        c.fillStyle = "#2b1a11";
        c.fillRect(-60, 9, 120, 20);
        if (a > 0) {
          c.fillStyle = "#f3ead8";
          c.beginPath();
          c.moveTo(-26, 0);
          c.lineTo(-4, -5);
          c.lineTo(18, 0);
          c.fill();
        }
        c.strokeStyle = "#b08a4a";
        c.lineWidth = 3;
        c.beginPath();
        c.moveTo(36, 0);
        c.lineTo(36, -20);
        c.stroke();
        c.fillStyle = mix("#28443a", "#35b377", a * f);
        c.beginPath();
        c.moveTo(18, -20);
        c.quadraticCurveTo(20, -33, 36, -33);
        c.quadraticCurveTo(52, -33, 54, -20);
        c.fill();
        c.restore();
        if (a > 0) {
          c.globalCompositeOperation = "lighter";
          glow(c, q.x + 36 * s, q.y - 14 * s, 84 * s, "#ffd58a", 0.5 * a * f);
          c.globalCompositeOperation = "source-over";
        }
      });
    };
  },
};

// -- a print of a place ------------------------------------------------------------------------------

const STAGES = [0.12, 0.37, 0.7, 1]; // how far through its session each postcard is, just past what it shows
const AT = { sea: 13.8, rain: 8.8 }; // seconds of the scene's own time at which what happens is in the picture
const WIDE = { library: 620 }; // how wide a scene each is a picture of, where 390 would crowd it

// A place with `seen` of its three moments, on a canvas of its own, `width` dots across and three quarters as tall:
// the pictures the app ships (benchmarks/place_pictures.mjs) and the postcard sent (postcard.js) are the same print.
export function print(key, seen, width) {
  const W = WIDE[key] || 390;
  const H = (W * 292) / 390;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = Math.round((width * H) / W);
  const c = canvas.getContext("2d");
  c.scale(width / W, width / W);
  PLACES[key](W, H)(c, AT[key] || 9.4, STAGES[seen]);
  return canvas;
}

// The row of places to choose among, brought to the one chosen: on a phone it is wider than the screen.
export function centre(row) {
  const tile = row?.querySelector("input:checked")?.closest("label");
  if (tile) row.scrollLeft = tile.offsetLeft - (row.clientWidth - tile.offsetWidth) / 2;
}

// -- a place on a page ------------------------------------------------------------------------------

const WAKE = 60_000; // ms after the last tap during which it is drawn at its best
const QUICK = 1000 / 30;
const CALM = 1000 / 10; // and after them: seen from the side of a book, at a third of the work
const SOFT = 1.25; // dots to a pixel then, where it had up to two
const SHADE = [6, 8, 20, 0.5]; // style.css darkens a running session's place this much at its top, for its words

// How far through its scene a session is after `seconds` of the `length` it is meant to last. What happens at each
// third is drawn a little before and after it (from 0.047 before to 0.03 after; over the last tenth for the last):
// however long the session, that passes in the half minute round the time the page gave.
export function along(seconds, length) {
  const near = Math.min(15 / length, 0.02);
  const knots = [[0, 0]];
  for (const third of [1 / 3, 2 / 3]) knots.push([third - near, third - 0.047], [third + near, third + 0.03]);
  knots.push([1 - 2 * near, 0.9], [1, 1]);
  const share = clamp(seconds / length);
  const i = Math.max(1, knots.findIndex(([at]) => share <= at));
  const [[a, from], [b, to]] = [knots[i - 1], knots[i]];
  return from + ((to - from) * (share - a)) / (b - a);
}

// How large a scene is set up for a box: as wide as a phone when upright, wider when it lies down.
const size = (box) => (box.width > box.height * 1.15 ? [(700 * box.width) / box.height, 700] : [390, (390 * box.height) / box.width]);

// A place on a canvas of any size, painted whenever it is asked, as far through as `p`: what the video over the other
// apps shows (float.js, D358), which is drawn once a second and so holds still.
export function scenery(key, w, h) {
  const [W, H] = size({ width: w, height: h });
  const painter = PLACES[key](W, H);
  return (c, p) => {
    c.save();
    c.setTransform(w / W, 0, 0, h / H, 0, 0);
    painter(c, AT[key] || 9.4, p);
    c.restore();
  };
}

// Paints the place named on a canvas (`data-scene`) and goes on painting it. `how()` says how far through
// the session it is (`p`, 0 to 1), and whether it holds `still`. It is drawn only while it can be seen, less
// often and less sharply once nobody has touched the page for a while, and so from the start on a device that
// cannot keep up. `view` is the window it is seen in: the page's, or the small one over the other apps (D358).
export function stage(canvas, how, view = window) {
  let painter = null;
  let set = "";
  let t = 9; // a scene starts with things already in it
  let last = 0;
  let dots = Math.min(2, view.devicePixelRatio || 1);
  let slow = 0;
  let touched = performance.now();
  let drawn = "";
  let dot = null;
  const awake = () => performance.now() - touched < WAKE;

  function paint() {
    const box = canvas.getBoundingClientRect();
    if (!box.width || !box.height) return false;
    const sharp = awake() ? dots : Math.min(dots, SOFT);
    const [w, h] = [Math.round(box.width * sharp), Math.round(box.height * sharp)];
    const [W, H] = size(box);
    const now = `${canvas.dataset.scene} ${w} ${h}`;
    if (set !== now) {
      set = now;
      canvas.width = w;
      canvas.height = h;
      painter = PLACES[canvas.dataset.scene](W, H);
    }
    const c = canvas.getContext("2d");
    c.setTransform(w / W, 0, 0, h / H, 0, 0);
    painter(c, t, how().p);
    canvas.classList.add("is-drawn");
    return true;
  }

  function step(now) {
    view.requestAnimationFrame(step);
    const { p, still } = how();
    if (still) {
      // One picture, drawn again only when something in it has changed: a hundredth of the way, a new size.
      const same = `${canvas.dataset.scene} ${Math.round(p * 100)} ${view.innerWidth} ${view.innerHeight}`;
      if (same !== drawn && paint()) drawn = same;
      last = now;
      return;
    }
    drawn = "";
    const every = awake() ? QUICK : CALM;
    if (now - last < every - 4) return;
    const gap = now - last;
    last = now;
    t += Math.min(0.1, gap / 1000);
    paint();
    // Two seconds of frames that came late: fewer dots, once.
    slow = gap > every * 1.6 && gap < 1000 ? slow + 1 : Math.max(0, slow - 1);
    if (slow > 30 && dots > 1) {
      dots = 1;
      slow = 0;
    }
  }
  view.requestAnimationFrame(step);
  for (const kind of ["pointerdown", "keydown"]) view.addEventListener(kind, () => (touched = performance.now()), { passive: true });

  return {
    // Another place takes this one's, fading in over it.
    show(key) {
      if (key === canvas.dataset.scene) return;
      const was = canvas.cloneNode();
      was.removeAttribute("id");
      if (canvas.width) was.getContext("2d").drawImage(canvas, 0, 0);
      canvas.before(was);
      canvas.classList.remove("is-drawn");
      canvas.dataset.scene = key;
      paint();
      setTimeout(() => was.remove(), 900);
    },
    wake: () => (touched = performance.now()),
    // The colour at the very top of the page, for the band behind the phone's clock (D315).
    top() {
      if (!canvas.width) return "";
      // Read from a dot of its own: a browser draws a canvas that is read back more slowly from then on.
      dot ||= Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext("2d", { willReadFrequently: true });
      dot.drawImage(canvas, 0, 0, canvas.width, 2, 0, 0, 1, 1);
      const seen = dot.getImageData(0, 0, 1, 1).data;
      const share = SHADE[3];
      return `#${[0, 1, 2].map((k) => Math.round(seen[k] * (1 - share) + SHADE[k] * share).toString(16).padStart(2, "0")).join("")}`;
    },
  };
}
