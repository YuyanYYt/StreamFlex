// Canvas renderers from fo9c/fo9c.me/about.html at d2c06fd.
import { effectScope } from '../gallery/effectScope'

export function mountGuide(root, nodes, current, tasteState) {
  const scope = effectScope()
  const motion = matchMedia('(prefers-reduced-motion: reduce)')
  function animateVisible(element, draw) {
    let active = false, frame = 0
    function tick(now) {
      frame = 0
      if (!active || document.hidden) return
      draw(motion.matches ? 1000 : now)
      if (!motion.matches) frame = scope.frame(tick)
    }
    function refresh() {
      scope.stopFrame(frame)
      frame = scope.frame(tick)
    }
    scope.observe(IntersectionObserver, ([entry]) => { active = entry.isIntersecting; refresh() }).observe(element)
    scope.observe(ResizeObserver, refresh).observe(element)
    scope.listen(document, 'visibilitychange', refresh)
    scope.listen(motion, 'change', refresh)
    scope.listen(root, 'click', () => { if (motion.matches) refresh() })
    scope.listen(root, 'pointermove', () => { if (motion.matches) refresh() })
  }
  const coordCanvas = root.querySelector('#coord-canvas')
  let hoverNodeIdx = -1
  let coordCursor = { x: -1, y: -1, active: false }
  const cctx = coordCanvas.getContext('2d');

  function nodeToCanvas(n, w, h) {
    const padX = 64, padY = 54;
    const cx = w * 0.5 + n.x * (w * 0.5 - padX);
    const cy = h * 0.5 - n.y * (h * 0.5 - padY);
    return [cx, cy];
  }

  function findNearestNode(mx, my, w, h) {
    let best = -1, bestD = 34;
    nodes.forEach((n, i) => {
      const [nx, ny] = nodeToCanvas(n, w, h);
      const d = Math.hypot(mx - nx, my - ny);
      if (d < bestD) { bestD = d; best = i; }
    });
    return best;
  }

  scope.listen(coordCanvas, 'mousemove', e => {
    const r = coordCanvas.getBoundingClientRect();
    const mx = e.clientX - r.left, my = e.clientY - r.top;
    coordCursor = { x: mx, y: my, active: true };
    const hit = findNearestNode(mx, my, r.width, r.height);
    hoverNodeIdx = hit;
    coordCanvas.style.cursor = hit >= 0 ? 'pointer' : 'crosshair';
    if (hit >= 0 && hit !== current.value) {
      current.value = hit;
    }
  });
  scope.listen(coordCanvas, 'click', e => {
    const r = coordCanvas.getBoundingClientRect();
    const hit = findNearestNode(e.clientX - r.left, e.clientY - r.top, r.width, r.height);
    if (hit >= 0) current.value = hit;
  });
  scope.listen(coordCanvas, 'mouseleave', () => {
    coordCursor.active = false;
    hoverNodeIdx = -1;
  });

  function drawCoordPlane(now) {
    const t = now * 0.001;
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const w = coordCanvas.clientWidth || 620;
    const h = coordCanvas.clientHeight || 430;
    const pw = Math.round(w * dpr), ph = Math.round(h * dpr);
    if (coordCanvas.width !== pw || coordCanvas.height !== ph) {
      coordCanvas.width = pw;
      coordCanvas.height = ph;
    }

    cctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    cctx.fillStyle = '#FAF9F6';
    cctx.fillRect(0, 0, w, h);

    // Drafting minor grid
    const step = 36;
    cctx.strokeStyle = 'rgba(17, 18, 20, 0.055)';
    cctx.lineWidth = 1;
    cctx.beginPath();
    for (let x = (w * 0.5) % step; x < w; x += step) {
      cctx.moveTo(x, 0); cctx.lineTo(x, h);
    }
    for (let y = (h * 0.5) % step; y < h; y += step) {
      cctx.moveTo(0, y); cctx.lineTo(w, y);
    }
    cctx.stroke();

    // Concentric calibration rings around center of gravity
    const [coreX, coreY] = nodeToCanvas(nodes[0], w, h);
    cctx.strokeStyle = 'rgba(22, 163, 74, 0.14)';
    cctx.setLineDash([4, 5]);
    [68, 136].forEach(rad => {
      cctx.beginPath();
      cctx.arc(coreX, coreY, rad, 0, Math.PI * 2);
      cctx.stroke();
    });
    cctx.setLineDash([]);

    // Main X/Y axes
    cctx.strokeStyle = 'rgba(17, 18, 20, 0.2)';
    cctx.lineWidth = 1;
    cctx.beginPath();
    cctx.moveTo(0, h * 0.5); cctx.lineTo(w, h * 0.5);
    cctx.moveTo(w * 0.5, 0); cctx.lineTo(w * 0.5, h);
    cctx.stroke();

    // Subtle cursor crosshair
    if (coordCursor.active) {
      cctx.strokeStyle = 'rgba(17, 18, 20, 0.12)';
      cctx.setLineDash([3, 4]);
      cctx.beginPath();
      cctx.moveTo(coordCursor.x, 0); cctx.lineTo(coordCursor.x, h);
      cctx.moveTo(0, coordCursor.y); cctx.lineTo(w, coordCursor.y);
      cctx.stroke();
      cctx.setLineDash([]);
    }

    // Connecting lines from core to active node
    const [actX, actY] = nodeToCanvas(nodes[current.value], w, h);
    if (current.value !== 0) {
      cctx.strokeStyle = 'rgba(22, 163, 74, 0.45)';
      cctx.lineWidth = 1.25;
      cctx.beginPath();
      cctx.moveTo(coreX, coreY);
      cctx.lineTo(actX, actY);
      cctx.stroke();
    }

    // Nodes
    cctx.font = '600 10.5px "JetBrains Mono Variable", monospace';
    nodes.forEach((n, i) => {
      const [nx, ny] = nodeToCanvas(n, w, h);
      const isAct = i === current.value;
      const isHov = i === hoverNodeIdx;

      if (isAct || n.primary) {
        const pulse = isAct ? (16 + Math.sin(t * 3.2) * 3) : 13;
        cctx.strokeStyle = isAct ? 'rgba(22, 163, 74, 0.55)' : 'rgba(22, 163, 74, 0.25)';
        cctx.lineWidth = 1.2;
        cctx.beginPath();
        cctx.arc(nx, ny, pulse, 0, Math.PI * 2);
        cctx.stroke();
      }

      cctx.fillStyle = isAct ? '#16A34A' : (n.primary ? '#111214' : (isHov ? '#16A34A' : '#111214'));
      cctx.beginPath();
      cctx.arc(nx, ny, isAct ? 6.5 : 4.8, 0, Math.PI * 2);
      cctx.fill();

      cctx.fillStyle = isAct ? '#111214' : '#62605A';
      cctx.textAlign = nx > w * 0.72 ? 'right' : 'left';
      cctx.textBaseline = 'middle';
      const labelOffset = nx > w * 0.72 ? -13 : 13;
      cctx.fillText(n.short, nx + labelOffset, ny);
    });


  }
  if (cctx) animateVisible(coordCanvas, drawCoordPlane);
  const mcMotion = root.querySelector('#taste-canvas-motion');
  const motionSim = { tx: 0.76, x: 0.24, v: 0, a: 0, trail: [], autoTimer: 0 };
  if (mcMotion) {
    scope.listen(mcMotion, 'click', e => {
      const r = mcMotion.getBoundingClientRect();
      motionSim.tx = Math.max(0.14, Math.min(0.86, (e.clientX - r.left) / Math.max(1, r.width)));
      motionSim.autoTimer = 0;
    });
  }

  // Micro-Canvas 2: Signal Density
  const mcSignal = root.querySelector('#taste-canvas-signal');
  const sigPointer = { x: 0.5, y: 0.5, inside: false };
  if (mcSignal) {
    scope.listen(mcSignal, 'mousemove', e => {
      const r = mcSignal.getBoundingClientRect();
      sigPointer.x = (e.clientX - r.left) / Math.max(1, r.width);
      sigPointer.y = (e.clientY - r.top) / Math.max(1, r.height);
      sigPointer.inside = true;
    });
    scope.listen(mcSignal, 'mouseleave', () => { sigPointer.inside = false; });
  }

  // Micro-Canvas 3: Spatial AI vs Linear Chat
  const mcSpatial = root.querySelector('#taste-canvas-spatial');
  const spaPointer = { x: 0.5, y: 0.5, inside: false };
  if (mcSpatial) {
    scope.listen(mcSpatial, 'mousemove', e => {
      const r = mcSpatial.getBoundingClientRect();
      spaPointer.x = (e.clientX - r.left) / Math.max(1, r.width);
      spaPointer.y = (e.clientY - r.top) / Math.max(1, r.height);
      spaPointer.inside = true;
    });
    scope.listen(mcSpatial, 'mouseleave', () => { spaPointer.inside = false; });
  }

  function syncCanvas(c, dpr) {
    const w = c.clientWidth || 360, h = c.clientHeight || 210;
    const pw = Math.round(w * dpr), ph = Math.round(h * dpr);
    if (c.width !== pw || c.height !== ph) { c.width = pw; c.height = ph; }
    const ctx = c.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w, h };
  }

  let tasteLastT = performance.now();
  function tickTasteCanvases(now) {
    const dt = Math.min(0.032, Math.max(0.001, (now - tasteLastT) * 0.001));
    tasteLastT = now;
    const t = now * 0.001;
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);

    // 1. Motion Canvas
    if (mcMotion) {
      const { ctx, w, h } = syncCanvas(mcMotion, dpr);
      motionSim.autoTimer += dt;
      if (motionSim.autoTimer > 2.2) {
        motionSim.autoTimer = 0;
        motionSim.tx = motionSim.tx > 0.5 ? 0.22 : 0.78;
      }

      if (tasteState.motion === 'calibrated') {
        const omega = 11.5;
        const desA = (motionSim.tx - motionSim.x) * omega * omega - 2 * 0.92 * omega * motionSim.v;
        motionSim.a += (desA - motionSim.a) * Math.min(1, dt * 26);
        motionSim.v += motionSim.a * dt;
        motionSim.x += motionSim.v * dt;
      } else {
        const diff = motionSim.tx - motionSim.x;
        const step = Math.sign(diff) * Math.min(Math.abs(diff), dt * 0.95);
        motionSim.x += step;
        motionSim.v = 0;
        motionSim.a = 0;
      }
      motionSim.trail.push(motionSim.x);
      if (motionSim.trail.length > 72) motionSim.trail.shift();

      ctx.fillStyle = '#141518';
      ctx.fillRect(0, 0, w, h);

      // Track line
      const trackY = h * 0.38;
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.14)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(28, trackY); ctx.lineTo(w - 28, trackY);
      ctx.stroke();

      // Target marker
      const txPx = motionSim.tx * w;
      ctx.strokeStyle = 'rgba(34, 197, 94, 0.65)';
      ctx.beginPath();
      ctx.arc(txPx, trackY, 11, 0, Math.PI * 2);
      ctx.stroke();

      // Moving puck
      const px = motionSim.x * w;
      ctx.fillStyle = tasteState.motion === 'calibrated' ? '#22C55E' : '#F3F1EC';
      ctx.beginPath();
      ctx.arc(px, trackY, 7, 0, Math.PI * 2);
      ctx.fill();

      // Waveform curve underneath
      ctx.strokeStyle = tasteState.motion === 'calibrated' ? '#22C55E' : 'rgba(243, 241, 236, 0.52)';
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      for (let i = 0; i < motionSim.trail.length; i++) {
        const gx = 28 + (i / 71) * (w - 56);
        const gy = h * 0.78 - (motionSim.trail[i] - 0.5) * 44;
        if (i === 0) ctx.moveTo(gx, gy);
        else ctx.lineTo(gx, gy);
      }
      ctx.stroke();
    }

    // 2. Signal Density Canvas
    if (mcSignal) {
      const { ctx, w, h } = syncCanvas(mcSignal, dpr);
      ctx.fillStyle = '#141518';
      ctx.fillRect(0, 0, w, h);

      const px = (sigPointer.inside ? sigPointer.x : (0.5 + Math.cos(t * 0.8) * 0.25)) * w;
      const py = (sigPointer.inside ? sigPointer.y : (0.5 + Math.sin(t * 1.1) * 0.2)) * h;
      const step = 14;
      const noisyHues = ['#F43F5E', '#3B82F6', '#A855F7', '#F59E0B', '#06B6D4'];

      for (let y = 14; y < h - 20; y += step) {
        for (let x = 14; x < w - 10; x += step) {
          const d = Math.hypot(x - px, y - py);
          const wave = 0.5 + 0.5 * Math.sin(x * 0.04 + y * 0.03 - t * 2.2);
          const hval = Math.sin(x * 12.9898 + y * 78.233) * 43758.5453;
          const rnd = hval - Math.floor(hval);

          if (tasteState.signal === 'calibrated') {
            const isSignal = (d < 52 && rnd > 0.86) || rnd > 0.968;
            ctx.fillStyle = isSignal
              ? '#22C55E'
              : `rgba(243, 241, 236, ${(0.12 + wave * 0.34).toFixed(2)})`;
            const r = isSignal ? 2.5 : (1.1 + wave * 1.1);
            ctx.beginPath();
            ctx.arc(x, y, r, 0, Math.PI * 2);
            ctx.fill();
          } else {
            const col = noisyHues[Math.floor((rnd * 10 + t * 1.5)) % noisyHues.length];
            ctx.fillStyle = col;
            ctx.globalAlpha = 0.55 + wave * 0.35;
            ctx.beginPath();
            ctx.arc(x, y, 2.2 + wave * 1.4, 0, Math.PI * 2);
            ctx.fill();
            ctx.globalAlpha = 1;
          }
        }
      }
    }

    // 3. Spatial Canvas vs Linear Chat
    if (mcSpatial) {
      const { ctx, w, h } = syncCanvas(mcSpatial, dpr);
      ctx.fillStyle = '#141518';
      ctx.fillRect(0, 0, w, h);

      if (tasteState.spatial === 'calibrated') {
        // Spatial branching DAG
        const nodes = [
          { x: w * 0.2, y: h * 0.46, w: 68, h: 28, label: 'SEED' },
          { x: w * 0.5, y: h * 0.26, w: 72, h: 26, label: 'OPT A' },
          { x: w * 0.5, y: h * 0.64, w: 72, h: 26, label: 'OPT B' },
          { x: w * 0.81, y: h * 0.44, w: 68, h: 28, label: 'MERGE' }
        ];
        const edges = [[0, 1], [0, 2], [1, 3], [2, 3]];

        edges.forEach(([a, b], idx) => {
          const na = nodes[a], nb = nodes[b];
          const x0 = na.x + na.w * 0.5, y0 = na.y;
          const x3 = nb.x - nb.w * 0.5, y3 = nb.y;
          ctx.strokeStyle = 'rgba(243, 241, 236, 0.24)';
          ctx.lineWidth = 1.2;
          ctx.beginPath();
          ctx.moveTo(x0, y0);
          ctx.bezierCurveTo(x0 + 26, y0, x3 - 26, y3, x3, y3);
          ctx.stroke();

          const pt = (t * 0.55 + idx * 0.23) % 1;
          const u = 1 - pt;
          const bx = u*u*u*x0 + 3*u*u*pt*(x0+26) + 3*u*pt*pt*(x3-26) + pt*pt*pt*x3;
          const by = u*u*u*y0 + 3*u*u*pt*y0 + 3*u*pt*pt*y3 + pt*pt*pt*y3;
          ctx.fillStyle = '#22C55E';
          ctx.beginPath();
          ctx.arc(bx, by, 2.8, 0, Math.PI * 2);
          ctx.fill();
        });

        ctx.font = '600 9.5px "JetBrains Mono Variable", monospace';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        nodes.forEach((n, i) => {
          const dist = spaPointer.inside ? Math.hypot(spaPointer.x * w - n.x, spaPointer.y * h - n.y) : 999;
          const lit = dist < 44 || i === 3;
          ctx.fillStyle = '#1D1F24';
          ctx.strokeStyle = lit ? '#22C55E' : 'rgba(255,255,255,0.22)';
          ctx.lineWidth = 1.1;
          ctx.beginPath();
          ctx.roundRect(n.x - n.w * 0.5, n.y - n.h * 0.5, n.w, n.h, 6);
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = lit ? '#22C55E' : '#F3F1EC';
          ctx.fillText(n.label, n.x, n.y);
        });
      } else {
        // Linear scrolling chat stack
        const scrollY = (t * 18) % 34;
        const colW = Math.min(200, w * 0.6);
        const leftX = (w - colW) * 0.5;
        for (let i = 0; i < 6; i++) {
          const y = 18 + i * 34 - scrollY;
          if (y < -20 || y > h - 22) continue;
          const isUser = i % 2 === 0;
          const bw = isUser ? colW * 0.58 : colW * 0.85;
          const bx = isUser ? leftX + colW - bw : leftX;
          ctx.fillStyle = isUser ? 'rgba(243, 241, 236, 0.18)' : 'rgba(255, 255, 255, 0.07)';
          ctx.beginPath();
          ctx.roundRect(bx, y, bw, 22, 6);
          ctx.fill();
        }
      }
    }


  }
  animateVisible(root.querySelector('.taste-grid'), tickTasteCanvases);
  return scope.dispose
}
