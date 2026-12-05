// Ported from fo9c.me/about.html — Split Identity Lens and Octahedral Glyph Matrix.
export function mountSplitLens(splitFrame, glyphCanvas, realityLayer, seamEl, getPosition) {
  const ctx = glyphCanvas.getContext('2d');
  const GLYPHS = [' ', '.', ':', '+', 'S', 'F', 'L', 'X', '#', '█'];
  const events = new AbortController();
  const pointer = { x: 0.72, y: 0.5, tx: 0.72, ty: 0.5, active: false };

  splitFrame.addEventListener('pointermove', e => {
    const r = splitFrame.getBoundingClientRect();
    pointer.tx = Math.max(0, Math.min(1, (e.clientX - r.left) / Math.max(1, r.width)));
    pointer.ty = Math.max(0, Math.min(1, (e.clientY - r.top) / Math.max(1, r.height)));
    pointer.active = true;
  }, { signal: events.signal });
  splitFrame.addEventListener('pointerleave', () => {
    pointer.tx = 0.72;
    pointer.ty = 0.5;
    pointer.active = false;
  }, { signal: events.signal });

  const VERTS = [
    [0, -1.25, 0], [1.0, 0, 0], [0, 0, 1.0],
    [-1.0, 0, 0], [0, 0, -1.0], [0, 1.25, 0]
  ];
  const EDGES = [
    [0, 1], [0, 2], [0, 3], [0, 4],
    [5, 1], [5, 2], [5, 3], [5, 4],
    [1, 2], [2, 3], [3, 4], [4, 1]
  ];
  const FACES = [
    [0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 1],
    [5, 2, 1], [5, 3, 2], [5, 4, 3], [5, 1, 4]
  ];

  function rotatePoint(p, rx, ry) {
    const cy = Math.cos(ry), sy = Math.sin(ry);
    const x1 = p[0] * cy - p[2] * sy;
    const z1 = p[0] * sy + p[2] * cy;
    const cx = Math.cos(rx), sx = Math.sin(rx);
    const y2 = p[1] * cx - z1 * sx;
    const z2 = p[1] * sx + z1 * cx;
    return [x1, y2, z2];
  }

  function distToSeg(px, py, ax, ay, bx, by) {
    const abx = bx - ax, aby = by - ay;
    const len2 = abx * abx + aby * aby || 1;
    const t = Math.max(0, Math.min(1, ((px - ax) * abx + (py - ay) * aby) / len2));
    return Math.hypot(px - (ax + abx * t), py - (ay + aby * t));
  }

  function inTri(px, py, a, b, c) {
    const d1 = (px - b[0]) * (a[1] - b[1]) - (a[0] - b[0]) * (py - b[1]);
    const d2 = (px - c[0]) * (b[1] - c[1]) - (b[0] - c[0]) * (py - c[1]);
    const d3 = (px - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (py - a[1]);
    return !(((d1 < 0) || (d2 < 0) || (d3 < 0)) && ((d1 > 0) || (d2 > 0) || (d3 > 0)));
  }

  let lastT = performance.now();
  let splitVel = 0, splitPos = getPosition(), animation = 0, visible = true;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  function renderSplitScene(now) {
    const dt = Math.min(0.032, Math.max(0.001, (now - lastT) * 0.001));
    lastT = now;
    const t = reducedMotion.matches ? 0.8 : now * 0.001;
    const splitTarget = getPosition();

    // Critically damped spring for split seam
    const omega = 13.5;
    splitVel += ((splitTarget - splitPos) * (omega * omega) - 2.0 * omega * splitVel) * dt;
    splitPos += splitVel * dt;
    if (reducedMotion.matches) { splitPos = splitTarget; splitVel = 0; }

    if (realityLayer && seamEl) {
      const rightInset = (100 - splitPos).toFixed(2);
      realityLayer.style.clipPath = `inset(0 ${rightInset}% 0 0)`;
      seamEl.style.left = `${splitPos.toFixed(2)}%`;
    }

    pointer.x += (pointer.tx - pointer.x) * 0.08;
    pointer.y += (pointer.ty - pointer.y) * 0.08;

    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const w = glyphCanvas.clientWidth || 1000;
    const h = glyphCanvas.clientHeight || 560;
    const pw = Math.round(w * dpr), ph = Math.round(h * dpr);
    if (glyphCanvas.width !== pw || glyphCanvas.height !== ph) {
      glyphCanvas.width = pw;
      glyphCanvas.height = ph;
    }

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = '#131417';
    ctx.fillRect(0, 0, w, h);

    // Center prism dynamically inside the exposed CODE region
    const seamX = (splitPos / 100) * w;
    const cx = seamX + (w - seamX) * 0.44;
    const cy = h * 0.52;
    const scale = Math.min(w * 0.34, h * 0.38);

    const rx = 0.38 + (pointer.y - 0.5) * 0.5 + Math.sin(t * 0.6) * 0.07;
    const ry = t * 0.36 + (pointer.x - 0.5) * 0.9;

    const proj = VERTS.map(v => {
      const r = rotatePoint(v, rx, ry);
      const persp = 3.2 / (3.2 - r[2] * 0.55);
      return [cx + r[0] * scale * persp, cy + r[1] * scale * persp, r[2], r];
    });

    const cellW = 13, cellH = 16;
    const startCol = Math.max(0, Math.floor((seamX - 24) / cellW));
    const cols = Math.ceil(w / cellW);
    const rows = Math.ceil(h / cellH);
    const mx = pointer.x * w, my = pointer.y * h;
    const logoTokens = ['S', 'F', 'L', 'X'];

    ctx.font = '500 10.5px "JetBrains Mono", monospace';
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'center';

    for (let r = 0; r < rows; r++) {
      const py = (r + 0.5) * cellH;
      for (let c = startCol; c < cols; c++) {
        const px = (c + 0.5) * cellW;
        let bestFace = 0;
        let bestEdge = 999;

        for (let fi = 0; fi < FACES.length; fi++) {
          const f = FACES[fi];
          const a = proj[f[0]], b = proj[f[1]], d = proj[f[2]];
          if (inTri(px, py, a, b, d)) {
            const ux = b[3][0] - a[3][0], uy = b[3][1] - a[3][1], uz = b[3][2] - a[3][2];
            const vx = d[3][0] - a[3][0], vy = d[3][1] - a[3][1], vz = d[3][2] - a[3][2];
            const nx = uy * vz - uz * vy;
            const ny = uz * vx - ux * vz;
            const nz = ux * vy - uy * vx;
            const nLen = Math.hypot(nx, ny, nz) || 1;
            const light = Math.max(0.14, (-nx * 0.45 - ny * 0.65 + nz * 0.6) / nLen);
            if (nz > -0.25) bestFace = Math.max(bestFace, light);
          }
        }

        for (let ei = 0; ei < EDGES.length; ei++) {
          const e = EDGES[ei];
          const ds = distToSeg(px, py, proj[e[0]][0], proj[e[0]][1], proj[e[1]][0], proj[e[1]][1]);
          if (ds < bestEdge) bestEdge = ds;
        }

        const cDist = Math.hypot(px - mx, py - my);
        const cPulse = Math.max(0, 1 - cDist / 90);
        const bgWave = 0.5 + 0.5 * Math.sin(c * 0.25 + r * 0.2 - t * 1.6);

        let lum = bestFace * 0.52;
        const isEdge = bestEdge < 6.5;
        if (isEdge) lum = Math.max(lum, 0.72);
        if (lum < 0.08 && bgWave > 0.76) lum = 0.12;
        lum = Math.min(1, lum + cPulse * 0.36);
        if (lum < 0.08) continue;

        const ch = (isEdge && (c + r) % 3 === 0)
          ? logoTokens[(c + r) % 4]
          : GLYPHS[Math.min(GLYPHS.length - 1, Math.floor(lum * (GLYPHS.length - 1)))];
        if (ch === ' ') continue;

        const isSpark = (pointer.active && cPulse > 0.35 && ((c * 13 + r * 7) % 6 === 0))
          || (isEdge && Math.sin(t * 2.6 + c * 0.7 + r * 0.9) > 0.88);

        ctx.fillStyle = isSpark
          ? `rgba(34, 197, 94, ${Math.min(0.95, 0.55 + cPulse * 0.4).toFixed(2)})`
          : `rgba(243, 241, 236, ${Math.min(0.68, 0.12 + lum * 0.54).toFixed(2)})`;
        ctx.fillText(ch, px, py);
      }
    }

    if (!reducedMotion.matches && !document.hidden && visible) animation = requestAnimationFrame(renderSplitScene);
  }


  function redraw() {
    cancelAnimationFrame(animation);
    if (visible && !document.hidden) animation = requestAnimationFrame(renderSplitScene);
  }
  const resize = new ResizeObserver(redraw);
  resize.observe(splitFrame);
  const visibility = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    redraw();
  });
  visibility.observe(splitFrame);
  reducedMotion.addEventListener('change', redraw, {signal: events.signal});
  document.addEventListener('visibilitychange', redraw, {signal: events.signal});
  redraw();
  return {
    redraw,
    dispose() {
      cancelAnimationFrame(animation);
      events.abort();
      resize.disconnect();
      visibility.disconnect();
    }
  };
}
