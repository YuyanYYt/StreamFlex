// Native laser slicer, spatial node graph and optical glyph kernel from works.html.
import { effectScope } from '../gallery/effectScope'
export function mountWorksEffects(root, meta) {
  const scope = effectScope()
  const visible = new Set()
  const waiting = new Map()
  const targets = new Set()
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  const observer = scope.observe(IntersectionObserver, changes => {
    for (const entry of changes) {
      if (entry.isIntersecting) { visible.add(entry.target); wake(entry.target) }
      else visible.delete(entry.target)
    }
  })
  function wake(element) {
    const callback = waiting.get(element)
    if (!callback || !visible.has(element) || document.hidden) return
    waiting.delete(element)
    scope.frame(callback)
  }
  function schedule(element, callback) {
    waiting.set(element, callback)
    if (!targets.has(element)) {
      targets.add(element)
      observer.observe(element)
      for (const type of ['pointermove','pointerdown','pointerup','keyup']) scope.listen(element,type,() => { if (reduced.matches) wake(element) })
    } else if (!reduced.matches) wake(element)
  }
  scope.listen(document,'visibilitychange',() => visible.forEach(wake))
  scope.listen(reduced,'change',() => visible.forEach(wake))
  const arena = root.querySelector('#slicer-arena');
  const reality = root.querySelector('#arena-reality');
  const laser = root.querySelector('#arena-laser');
  const lctx = laser ? laser.getContext('2d') : null;
  const rlPct = root.querySelector('#rl-pct');

  if (arena && reality && lctx) {
    let sx = 0.54, tx = 0.54, shw = 0.16, thw = 0.16;

    scope.listen(arena, 'mousemove', e => {
      const rect = arena.getBoundingClientRect();
      tx = Math.max(0.05, Math.min(0.95, (e.clientX - rect.left) / Math.max(1, rect.width)));
      wake(arena);
    });
    scope.listen(arena, 'mousedown', () => { thw = 1.15; wake(arena); });
    scope.listen(window, 'mouseup', () => { if (thw !== 0.16) { thw = 0.16; wake(arena); } });
    scope.listen(arena, 'touchstart', e => {
      if (e.touches[0]) {
        const rect = arena.getBoundingClientRect();
        tx = Math.max(0.05, Math.min(0.95, (e.touches[0].clientX - rect.left) / Math.max(1, rect.width)));
      }
      thw = 1.15;
      wake(arena);
    }, { passive: true });
    scope.listen(arena, 'touchmove', e => {
      if (e.touches[0]) {
        const rect = arena.getBoundingClientRect();
        tx = Math.max(0.05, Math.min(0.95, (e.touches[0].clientX - rect.left) / Math.max(1, rect.width)));
        wake(arena);
      }
    }, { passive: true });
    scope.listen(arena, 'touchend', () => { thw = 0.16; wake(arena); });
    scope.listen(arena, 'touchcancel', () => { thw = 0.16; wake(arena); });
    scope.listen(arena, 'keydown', event => {
      if (!['ArrowLeft','ArrowRight','Home','End','Enter',' '].includes(event.key)) return;
      event.preventDefault();
      if (event.key === 'Home') tx = 0.05;
      else if (event.key === 'End') tx = 0.95;
      else if (event.key === 'ArrowLeft') tx = Math.max(0.05, tx - 0.06);
      else if (event.key === 'ArrowRight') tx = Math.min(0.95, tx + 0.06);
      else thw = 1.15;
      wake(arena);
    });
    const resetWidth = () => { thw = 0.16; wake(arena); };
    scope.listen(arena, 'keyup', event => { if (['Enter',' '].includes(event.key)) resetWidth(); });
    scope.listen(arena, 'blur', resetWidth);

    (function drawSlicer() {
      sx += (tx - sx) * (reduced.matches ? 1 : 0.12);
      shw += (thw - shw) * (reduced.matches ? 1 : 0.1);
      const position = String(Math.round(sx * 100));
      if (arena.getAttribute('aria-valuenow') !== position) arena.setAttribute('aria-valuenow', position);
      const sl = 0.09;
      const tl = (sx - shw + sl) * 100;
      const tr = (sx + shw + sl) * 100;
      const br = (sx + shw - sl) * 100;
      const bl = (sx - shw - sl) * 100;

      reality.style.clipPath = `polygon(${tl}% 0%, ${tr}% 0%, ${br}% 100%, ${bl}% 100%)`;
      if (rlPct) rlPct.textContent = `${Math.min(100, Math.round(shw * 200))}%`;

      const w = arena.clientWidth, h = arena.clientHeight;
      if (laser.width !== w) laser.width = w;
      if (laser.height !== h) laser.height = h;
      lctx.clearRect(0, 0, w, h);

      if (shw < 0.95 && w > 0 && h > 0) {
        lctx.save();
        lctx.strokeStyle = '#22C55E';
        lctx.lineWidth = 1.8;
        lctx.shadowColor = 'rgba(34, 197, 94, 0.7)';
        lctx.shadowBlur = 10;
        lctx.beginPath();
        lctx.moveTo((tl / 100) * w, 0);
        lctx.lineTo((bl / 100) * w, h);
        lctx.moveTo((tr / 100) * w, 0);
        lctx.lineTo((br / 100) * w, h);
        lctx.stroke();

        // Subtle coordinate ticks along laser edge
        lctx.fillStyle = '#22C55E';
        for (let k = 1; k < 5; k++) {
          const t = k / 5;
          const lx = ((tl + (bl - tl) * t) / 100) * w;
          const rx = ((tr + (br - tr) * t) / 100) * w;
          const y = t * h;
          lctx.fillRect(lx - 4, y - 0.5, 8, 1);
          lctx.fillRect(rx - 4, y - 0.5, 8, 1);
        }
        lctx.restore();
      }
      const settled = Math.abs(tx - sx) <= 0.0005 && Math.abs(thw - shw) <= 0.0005;
      if (settled) {
        sx = tx;
        shw = thw;
        waiting.set(arena, drawSlicer);
        if (!targets.has(arena)) {
          targets.add(arena);
          observer.observe(arena);
        }
      } else {
        schedule(arena, drawSlicer);
      }
    })();
  }

  // =========================================================
  // 4. CASE 02 LIVE CANVAS: SPATIAL AI WORKBENCH NODE GRAPH
  // =========================================================
  const spatialCanvas = root.querySelector('#spatial-preview-canvas');
  const spatialHud = root.querySelector('#spatial-hud-coord');
  if (spatialCanvas?.getContext('2d')) {
    const sctx = spatialCanvas.getContext('2d');
    const nodes = [
      { id: 'N-01', title: 'TITLE', sub: meta.title, x: -165, y: -70, w: 126, h: 48, active: true },
      { id: 'N-02', title: 'GENRE', sub: meta.genres?.[0] || '—', x: -10, y: -110, w: 132, h: 48, active: true },
      { id: 'N-03', title: 'RELEASE', sub: String(meta.year || '—'), x: -12, y: 12, w: 132, h: 48, active: false },
      { id: 'N-04', title: 'FORMAT', sub: meta.quality || '—', x: 158, y: -56, w: 132, h: 48, active: true },
      { id: 'N-05', title: 'RUNTIME', sub: meta.duration || '—', x: 158, y: 58, w: 132, h: 48, active: false }
    ];
    const edges = [
      [0, 1, 0.0],
      [0, 2, 0.35],
      [1, 3, 0.15],
      [2, 3, 0.6],
      [2, 4, 0.25],
      [3, 4, 0.75]
    ];

    let panX = 0, panY = 0;
    let hoverIdx = -1;
    let dragMode = null; // 'pan' | number (node index)
    let lastMx = 0, lastMy = 0;
    let mx = -9999, my = -9999;

    function getSpatialOrigin(w, h) {
      return { ox: w * 0.44 + panX, oy: h * 0.52 + panY };
    }

    scope.listen(spatialCanvas, 'pointermove', e => {
      const r = spatialCanvas.getBoundingClientRect();
      mx = e.clientX - r.left;
      my = e.clientY - r.top;

      if (dragMode === 'pan') {
        panX += mx - lastMx;
        panY += my - lastMy;
        lastMx = mx;
        lastMy = my;
      } else if (typeof dragMode === 'number') {
        nodes[dragMode].x += mx - lastMx;
        nodes[dragMode].y += my - lastMy;
        lastMx = mx;
        lastMy = my;
      } else {
        const { ox, oy } = getSpatialOrigin(r.width, r.height);
        hoverIdx = -1;
        for (let i = nodes.length - 1; i >= 0; i--) {
          const n = nodes[i];
          const nx = ox + n.x - n.w * 0.5;
          const ny = oy + n.y - n.h * 0.5;
          if (mx >= nx && mx <= nx + n.w && my >= ny && my <= ny + n.h) {
            hoverIdx = i;
            break;
          }
        }
      }
      spatialCanvas.style.cursor = dragMode !== null ? 'grabbing' : (hoverIdx >= 0 ? 'grab' : 'move');
      if (spatialHud) {
        spatialHud.textContent = `PAN (${Math.round(panX)}, ${Math.round(panY)}) · ${hoverIdx >= 0 ? nodes[hoverIdx].id : '5 FILM FIELDS'}`;
      }
    });

    scope.listen(spatialCanvas, 'pointerdown', e => {
      if (e.button !== 0) return;
      spatialCanvas.setPointerCapture(e.pointerId);
      const r = spatialCanvas.getBoundingClientRect();
      mx = e.clientX - r.left;
      my = e.clientY - r.top;
      lastMx = mx;
      lastMy = my;
      const { ox, oy } = getSpatialOrigin(r.width, r.height);
      dragMode = 'pan';
      for (let i = nodes.length - 1; i >= 0; i--) {
        const n = nodes[i];
        const nx = ox + n.x - n.w * 0.5;
        const ny = oy + n.y - n.h * 0.5;
        if (mx >= nx && mx <= nx + n.w && my >= ny && my <= ny + n.h) {
          dragMode = i;
          hoverIdx = i;
          break;
        }
      }
      spatialCanvas.style.cursor = 'grabbing';
    });

    scope.listen(spatialCanvas, 'lostpointercapture', () => {
      if (dragMode !== null) {
        dragMode = null;
        spatialCanvas.style.cursor = hoverIdx >= 0 ? 'grab' : 'move';
      }
    });

    scope.listen(spatialCanvas, 'pointerleave', () => {
      if (dragMode === null) hoverIdx = -1;
    });

    function cubicAt(p0, p1, p2, p3, t) {
      const u = 1 - t;
      return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3;
    }

    (function renderSpatial(now) {
      const t = now * 0.001;
      const w = spatialCanvas.clientWidth || 500;
      const h = spatialCanvas.clientHeight || 340;
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      const pw = Math.round(w * dpr), ph = Math.round(h * dpr);
      if (spatialCanvas.width !== pw || spatialCanvas.height !== ph) {
        spatialCanvas.width = pw;
        spatialCanvas.height = ph;
      }

      sctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      sctx.fillStyle = '#16171A';
      sctx.fillRect(0, 0, w, h);

      // Infinite spatial dot grid
      const { ox, oy } = getSpatialOrigin(w, h);
      const step = 28;
      const startX = ((ox % step) + step) % step;
      const startY = ((oy % step) + step) % step;
      sctx.fillStyle = 'rgba(255, 255, 255, 0.12)';
      for (let gx = startX; gx < w; gx += step) {
        for (let gy = startY; gy < h; gy += step) {
          sctx.fillRect(gx - 0.5, gy - 0.5, 1.2, 1.2);
        }
      }

      // Smooth cubic bezier wires + pulsing #22C55E data packets
      edges.forEach(([aIdx, bIdx, phase]) => {
        const a = nodes[aIdx];
        const b = nodes[bIdx];
        const x0 = ox + a.x + a.w * 0.5;
        const y0 = oy + a.y;
        const x3 = ox + b.x - b.w * 0.5;
        const y3 = oy + b.y;
        const dx = Math.max(48, Math.abs(x3 - x0) * 0.55);
        const x1 = x0 + dx, y1 = y0;
        const x2 = x3 - dx, y2 = y3;

        const isHighlighted = hoverIdx === aIdx || hoverIdx === bIdx;
        sctx.beginPath();
        sctx.moveTo(x0, y0);
        sctx.bezierCurveTo(x1, y1, x2, y2, x3, y3);
        sctx.strokeStyle = isHighlighted ? 'rgba(34, 197, 94, 0.72)' : 'rgba(255, 255, 255, 0.18)';
        sctx.lineWidth = isHighlighted ? 1.8 : 1.2;
        sctx.stroke();

        // Data packet pulse
        const pt = (t * 0.42 + phase) % 1;
        const px = cubicAt(x0, x1, x2, x3, pt);
        const py = cubicAt(y0, y1, y2, y3, pt);

        sctx.save();
        sctx.fillStyle = '#22C55E';
        sctx.shadowColor = 'rgba(34, 197, 94, 0.9)';
        sctx.shadowBlur = 10;
        sctx.beginPath();
        sctx.arc(px, py, isHighlighted ? 3.8 : 2.8, 0, Math.PI * 2);
        sctx.fill();
        sctx.restore();
      });

      // Draw Spatial Nodes
      nodes.forEach((n, idx) => {
        const x = ox + n.x - n.w * 0.5;
        const y = oy + n.y - n.h * 0.5;
        const isHover = hoverIdx === idx || dragMode === idx;

        sctx.fillStyle = isHover ? '#23262D' : '#1B1D22';
        sctx.strokeStyle = isHover ? '#22C55E' : (n.active ? 'rgba(34, 197, 94, 0.36)' : 'rgba(255, 255, 255, 0.16)');
        sctx.lineWidth = isHover ? 1.5 : 1;

        sctx.beginPath();
        sctx.roundRect(x, y, n.w, n.h, 8);
        sctx.fill();
        sctx.stroke();

        // Input / output port pins
        sctx.fillStyle = isHover || n.active ? '#22C55E' : 'rgba(255, 255, 255, 0.4)';
        sctx.beginPath();
        sctx.arc(x, y + n.h * 0.5, 3, 0, Math.PI * 2);
        sctx.arc(x + n.w, y + n.h * 0.5, 3, 0, Math.PI * 2);
        sctx.fill();

        sctx.save();
        sctx.beginPath();
        sctx.roundRect(x + 4, y, n.w - 10, n.h, 6);
        sctx.clip();

        sctx.fillStyle = '#F4F2EE';
        sctx.font = '600 10.5px "JetBrains Mono", monospace';
        sctx.fillText(n.title, x + 12, y + 20);

        sctx.fillStyle = 'rgba(244, 242, 238, 0.5)';
        sctx.font = '400 9.5px "JetBrains Mono", monospace';
        sctx.fillText(n.sub, x + 12, y + 35);
        sctx.restore();
      });

      schedule(spatialCanvas, renderSpatial);
    })(performance.now());
  }

  // =========================================================
  // 5. CASE 03 LIVE CANVAS: GLYPH & HALFTONE OPTICAL KERNEL
  // =========================================================
  const glyphCanvas = root.querySelector('#glyph-preview-canvas');
  const glyphHud = root.querySelector('#glyph-hud-readout');
  if (glyphCanvas?.getContext('2d')) {
    const gctx = glyphCanvas.getContext('2d');
    const glyphs = [' ', '.', ':', '+', 'S', 'F', 'L', 'X', '█'];
    let gx = 0.55, gy = 0.48;
    let tgx = 0.55, tgy = 0.48;
    let isInside = false;

    scope.listen(glyphCanvas, 'pointermove', e => {
      const r = glyphCanvas.getBoundingClientRect();
      tgx = Math.max(0, Math.min(1, (e.clientX - r.left) / Math.max(1, r.width)));
      tgy = Math.max(0, Math.min(1, (e.clientY - r.top) / Math.max(1, r.height)));
      isInside = true;
    });
    scope.listen(glyphCanvas, 'pointerleave', () => { isInside = false; });

    function torusLuminance(u, v, t) {
      // 2D signed projection of rotating torus + central sphere lighting field
      const px = u * 2.1;
      const py = v * 2.1;
      const r = Math.hypot(px, py);
      const ang = Math.atan2(py, px) + t * 0.35;
      const major = 0.72;
      const minor = 0.28 + 0.03 * Math.sin(ang * 3.0 - t);
      const dTorus = Math.abs(r - major) / minor;
      if (dTorus > 1.25) return { lum: 0.04, edge: 0 };
      const profile = Math.max(0, 1.0 - dTorus * dTorus);
      const nz = Math.sqrt(Math.max(0, 1.0 - Math.min(1, dTorus * dTorus)));
      const nx = ((r - major) / minor) * Math.cos(ang - t * 0.35);
      const ny = ((r - major) / minor) * Math.sin(ang - t * 0.35);
      const light = Math.max(0, nx * -0.45 + ny * -0.58 + nz * 0.68);
      const edge = Math.exp(-Math.pow(dTorus - 0.88, 2) * 26.0);
      return { lum: Math.min(1, 0.1 + light * 0.88 * profile), edge };
    }

    (function renderGlyphKernel(now) {
      const t = now * 0.001;
      if (!isInside) {
        tgx = 0.5 + Math.cos(t * 0.55) * 0.2;
        tgy = 0.5 + Math.sin(t * 0.72) * 0.16;
      }
      gx += (tgx - gx) * 0.12;
      gy += (tgy - gy) * 0.12;

      const w = glyphCanvas.clientWidth || 500;
      const h = glyphCanvas.clientHeight || 340;
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      const pw = Math.round(w * dpr), ph = Math.round(h * dpr);
      if (glyphCanvas.width !== pw || glyphCanvas.height !== ph) {
        glyphCanvas.width = pw;
        glyphCanvas.height = ph;
      }

      gctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      gctx.fillStyle = '#16171A';
      gctx.fillRect(0, 0, w, h);

      const lensX = gx * w;
      const lensY = gy * h;
      const lensR = Math.min(w, h) * 0.28;
      const cellW = 10;
      const cellH = 12;
      const aspect = w / Math.max(1, h);

      gctx.textAlign = 'center';
      gctx.textBaseline = 'middle';
      gctx.font = '500 10px "JetBrains Mono", monospace';

      let peakEdge = 0;

      for (let y = cellH * 0.5; y < h; y += cellH) {
        for (let x = cellW * 0.5; x < w; x += cellW) {
          const u = ((x / w) - 0.5) * aspect;
          const v = (y / h) - 0.5;
          const res = torusLuminance(u, v, t);
          const dLens = Math.hypot(x - lensX, y - lensY);
          const inLens = dLens < lensR;

          if (inLens) {
            const factor = 1 - dLens / lensR;
            const val = Math.min(1, res.lum + res.edge * 0.45);
            const gIdx = Math.min(glyphs.length - 1, Math.floor(val * (glyphs.length - 1)));
            const ch = glyphs[gIdx];
            if (ch !== ' ') {
              if (res.edge > 0.32) {
                gctx.fillStyle = `rgba(34, 197, 94, ${(0.55 + factor * 0.45).toFixed(2)})`;
                if (res.edge > peakEdge) peakEdge = res.edge;
              } else {
                gctx.fillStyle = `rgba(243, 241, 236, ${(0.25 + val * 0.72).toFixed(2)})`;
              }
              gctx.fillText(ch, x, y);
            }
          } else {
            // Smooth halftone micro-dot field outside optical lens
            const radius = Math.max(0.45, res.lum * 3.6);
            if (radius > 0.55) {
              gctx.fillStyle = res.edge > 0.45
                ? 'rgba(34, 197, 94, 0.45)'
                : `rgba(243, 241, 236, ${(0.12 + res.lum * 0.62).toFixed(2)})`;
              gctx.beginPath();
              gctx.arc(x, y, radius, 0, Math.PI * 2);
              gctx.fill();
            }
          }
        }
      }

      // Optical lens ring & crosshairs
      gctx.save();
      gctx.strokeStyle = 'rgba(34, 197, 94, 0.8)';
      gctx.lineWidth = 1.25;
      gctx.beginPath();
      gctx.arc(lensX, lensY, lensR, 0, Math.PI * 2);
      gctx.stroke();

      gctx.strokeStyle = 'rgba(243, 241, 236, 0.25)';
      gctx.setLineDash([4, 4]);
      gctx.beginPath();
      gctx.moveTo(lensX - lensR - 14, lensY);
      gctx.lineTo(lensX + lensR + 14, lensY);
      gctx.moveTo(lensX, lensY - lensR - 14);
      gctx.lineTo(lensX, lensY + lensR + 14);
      gctx.stroke();
      gctx.restore();

      if (glyphHud) {
        glyphHud.textContent = `SOBEL WEIGHT: ${peakEdge.toFixed(2)} · LENS R: ${Math.round(lensR)}PX`;
      }

      schedule(glyphCanvas, renderGlyphKernel);
    })(performance.now());
  }

  return scope.dispose
}
