// Canvas2D experiments from fo9c/fo9c.me, shared by the lab and studio.
// =========================================================
// SHARED MATH & FBM HELPERS
// =========================================================
function hash2(x, y) {
  const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453123;
  return s - Math.floor(s);
}

function valueNoise(x, y) {
  const ix = Math.floor(x), iy = Math.floor(y);
  const fx = x - ix, fy = y - iy;
  const ux = fx * fx * (3 - 2 * fx);
  const uy = fy * fy * (3 - 2 * fy);
  const a = hash2(ix, iy);
  const b = hash2(ix + 1, iy);
  const c = hash2(ix, iy + 1);
  const d = hash2(ix + 1, iy + 1);
  return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
}

function fbm(x, y) {
  let v = 0, amp = 0.5, freq = 1;
  for (let i = 0; i < 4; i++) {
    v += amp * valueNoise(x * freq, y * freq);
    freq *= 2.02;
    amp *= 0.5;
  }
  return v;
}

// =========================================================
// EXPERIMENT REGISTRY & PARAMETER STATE
// =========================================================
const EXPERIMENTS = {
  'exp-01': {
    id: 'exp-01',
    code: 'EXP-01 // SHADERS',
    title: 'Karman Vortex Glyph Field',
    defaults: [0.55, 0.50, 0.58],
    params: [0.55, 0.50, 0.58],
    labels: ['Intensity / Speed', 'Scale / Density', 'Damping / Twist'],
    state: {
      mx: 0.45, my: 0.5, pmx: 0.45, pmy: 0.5, inside: false,
      vortices: []
    }
  },
  'exp-02': {
    id: 'exp-02',
    code: 'EXP-02 // SHADERS',
    title: 'Ferrofluid Magnetic Peaks',
    defaults: [0.60, 0.52, 0.45],
    params: [0.60, 0.52, 0.45],
    labels: ['Intensity / Speed', 'Scale / Density', 'Damping / Twist'],
    state: { mx: 0.5, my: 0.5, tx: 0.5, ty: 0.5, inside: false }
  },
  'exp-03': {
    id: 'exp-03',
    code: 'EXP-03 // 3D SPACE',
    title: 'Brutalist Megascaffold 3D',
    defaults: [0.40, 0.55, 0.25],
    params: [0.40, 0.55, 0.25],
    labels: ['Intensity / Speed', 'Scale / Density', 'Damping / Twist'],
    state: { yaw: 0.65, pitch: 0.34, dragging: false, lx: 0, ly: 0 }
  },
  'exp-04': {
    id: 'exp-04',
    code: 'EXP-04 // PHYSICS',
    title: 'Jerk-Limited C2 Spring Lab',
    defaults: [0.55, 0.50, 0.62],
    params: [0.55, 0.50, 0.62],
    labels: ['Intensity / Speed', 'Scale / Density', 'Damping / Twist'],
    state: {
      targetX: 0.74, targetY: 0.36,
      linX: 0.22, linY: 0.5,
      sprX: 0.22, sprY: 0.5, sprVx: 0, sprVy: 0,
      c2X: 0.22, c2Y: 0.5, c2Vx: 0, c2Vy: 0, c2Ax: 0, c2Ay: 0,
      history: []
    }
  },
  'exp-05': {
    id: 'exp-05',
    code: 'EXP-05 // TYPOGRAPHY',
    title: 'Optical Halftone Dispersion',
    defaults: [0.62, 0.48, 0.55],
    params: [0.62, 0.48, 0.55],
    labels: ['Intensity / Speed', 'Scale / Density', 'Damping / Twist'],
    state: { mx: 0.5, my: 0.5, tx: 0.5, ty: 0.5, inside: false }
  },
  'exp-06': {
    id: 'exp-06',
    code: 'EXP-06 // 3D SPACE',
    title: 'OASIS Topographic Isolines',
    defaults: [0.42, 0.54, 0.50],
    params: [0.42, 0.54, 0.50],
    labels: ['Intensity / Speed', 'Scale / Density', 'Damping / Twist'],
    state: { mx: 0.52, my: 0.48, inside: false }
  }
};

// =========================================================
// INDIVIDUAL RENDERERS (Used by both Bento Card & Modal)
// =========================================================
const GLYPHS = ['S', 'F', 'L', 'X', '+', ':', '█'];

function renderExp01(ctx, w, h, t, dt, exp) {
  const [pSpeed, pScale, pTwist] = exp.params;
  const st = exp.state;
  if (!st.inside) {
    st.pmx = st.mx;
    st.pmy = st.my;
    st.mx = 0.5 + Math.cos(t * (0.4 + pSpeed * 0.8)) * 0.28;
    st.my = 0.5 + Math.sin(t * (0.65 + pSpeed * 0.9)) * 0.22;
  }
  const vx = (st.mx - st.pmx) * w;
  const vy = (st.my - st.pmy) * h;
  const speedMag = Math.hypot(vx, vy);
  if (speedMag > 2.2 || (!st.inside && st.vortices.length < 6)) {
    const sign = st.vortices.length % 2 === 0 ? 1 : -1;
    st.vortices.push({
      x: st.mx * w,
      y: st.my * h,
      vx: vx * 0.28 + 38 * (0.4 + pSpeed),
      vy: vy * 0.28 + sign * 14,
      spin: sign * (1.2 + pTwist * 2.4),
      life: 1.0
    });
    if (st.vortices.length > 14) st.vortices.shift();
  }
  st.pmx = st.mx;
  st.pmy = st.my;

  for (let i = st.vortices.length - 1; i >= 0; i--) {
    const v = st.vortices[i];
    v.x += v.vx * dt;
    v.y += v.vy * dt;
    v.life -= dt * (0.42 + (1 - pTwist) * 0.35);
    if (v.life <= 0) st.vortices.splice(i, 1);
  }

  ctx.fillStyle = '#111214';
  ctx.fillRect(0, 0, w, h);

  const step = Math.round(22 - pScale * 10);
  ctx.font = `500 ${Math.max(9, step - 3)}px "JetBrains Mono", monospace`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';

  for (let y = step * 0.5; y < h; y += step) {
    for (let x = step * 0.5; x < w; x += step) {
      let curl = 0;
      let dxTotal = 0;
      let dyTotal = 0;
      for (let k = 0; k < st.vortices.length; k++) {
        const v = st.vortices[k];
        const dx = x - v.x;
        const dy = y - v.y;
        const r2 = dx * dx + dy * dy + 680;
        const strength = (v.life * v.spin * 1800) / r2;
        curl += Math.abs(strength);
        dxTotal += -dy * strength * 0.08;
        dyTotal += dx * strength * 0.08;
      }
      const baseWave = 0.22 + 0.16 * Math.sin(x * 0.024 - t * (1.4 + pSpeed * 2) + Math.cos(y * 0.03));
      const energy = Math.min(1, baseWave + curl * 0.58);
      const idx = Math.min(GLYPHS.length - 1, Math.floor(energy * GLYPHS.length));
      const ch = GLYPHS[idx];

      if (curl > 0.36) {
        ctx.fillStyle = `rgba(34, 197, 94, ${Math.min(1, 0.35 + curl * 0.65).toFixed(2)})`;
      } else {
        ctx.fillStyle = `rgba(243, 241, 236, ${(0.12 + energy * 0.45).toFixed(2)})`;
      }
      ctx.fillText(ch, x + Math.max(-5, Math.min(5, dxTotal)), y + Math.max(-5, Math.min(5, dyTotal)));
    }
  }
}

function renderExp02(ctx, w, h, t, dt, exp) {
  const [pStrength, pFreq, pTwist] = exp.params;
  const st = exp.state;
  if (!st.inside) {
    st.tx = 0.5 + Math.cos(t * 0.7) * 0.22;
    st.ty = 0.5 + Math.sin(t * 0.9) * 0.18;
  }
  st.mx += (st.tx - st.mx) * 0.12;
  st.my += (st.ty - st.my) * 0.12;

  ctx.fillStyle = '#111214';
  ctx.fillRect(0, 0, w, h);

  const poleX = st.mx * w;
  const poleY = st.my * h;
  const step = 7;
  const freq = 0.045 + pFreq * 0.085;
  const amp = 0.45 + pStrength * 1.1;

  for (let y = step * 0.5; y < h; y += step) {
    for (let x = step * 0.5; x < w; x += step) {
      const dx = x - poleX;
      const dy = y - poleY;
      const d = Math.hypot(dx, dy);
      const ang = Math.atan2(dy, dx);
      const falloff = Math.exp(-d * 0.0055);
      const ridges = Math.sin(d * freq - t * (2.5 + pStrength * 3) + Math.sin(ang * (4 + Math.round(pTwist * 6)) + t) * (1.2 + pTwist * 2));
      const height = (0.5 + 0.5 * ridges) * falloff * amp + 0.12 * Math.sin(x * 0.02 + y * 0.02 + t);

      if (height > 0.18) {
        const r = Math.min(3.3, Math.max(0.6, height * 2.6));
        const spec = Math.pow(Math.min(1, height), 3.0);
        if (spec > 0.55) {
          ctx.fillStyle = `rgba(34, 197, 94, ${Math.min(1, spec).toFixed(2)})`;
        } else {
          const lum = Math.round(115 + Math.min(1, height) * 130);
          ctx.fillStyle = `rgba(${lum}, ${lum - 2}, ${lum - 5}, ${(0.25 + height * 0.65).toFixed(2)})`;
        }
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }

  // Magnetic pole ring
  ctx.strokeStyle = 'rgba(34, 197, 94, 0.55)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.arc(poleX, poleY, 16 + Math.sin(t * 4) * 2, 0, Math.PI * 2);
  ctx.stroke();
}

function renderExp03(ctx, w, h, t, dt, exp) {
  const [pSpin, pScale, pTwist] = exp.params;
  const st = exp.state;
  if (!st.dragging) {
    st.yaw += dt * (0.15 + pSpin * 0.9);
  }

  ctx.fillStyle = '#111214';
  ctx.fillRect(0, 0, w, h);

  // Background architectural elevation lines
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.05)';
  ctx.lineWidth = 1;
  for (let gy = 32; gy < h; gy += 32) {
    ctx.beginPath();
    ctx.moveTo(0, gy);
    ctx.lineTo(w, gy);
    ctx.stroke();
  }

  const fov = 260 + pScale * 260;
  const camZ = 4.2;
  const floors = 7 + Math.round(pScale * 6);
  const cy = Math.cos(st.yaw), sy = Math.sin(st.yaw);
  const cp = Math.cos(st.pitch), sp = Math.sin(st.pitch);

  function project(x, y, z) {
    const x1 = x * cy - z * sy;
    const z1 = x * sy + z * cy;
    const y2 = y * cp - z1 * sp;
    const z2 = y * sp + z1 * cp + camZ;
    const s = fov / Math.max(0.6, z2);
    return { x: w * 0.5 + x1 * s, y: h * 0.52 + y2 * s, z: z2 };
  }

  const rings = [];
  for (let i = 0; i <= floors; i++) {
    const f = i / floors;
    const y = (f - 0.5) * 2.4;
    const radius = (i % 3 === 0 ? 0.92 : 0.72) * (1.05 - f * 0.25);
    const twist = f * pTwist * 2.1;
    const pts = [];
    for (let c = 0; c < 4; c++) {
      const a = twist + (c * Math.PI) / 2 + Math.PI / 4;
      pts.push(project(Math.cos(a) * radius, y, Math.sin(a) * radius));
    }
    rings.push(pts);
  }

  // Draw vertical struts
  ctx.lineWidth = 1;
  for (let c = 0; c < 4; c++) {
    ctx.beginPath();
    for (let i = 0; i < rings.length; i++) {
      const p = rings[i][c];
      if (i === 0) ctx.moveTo(p.x, p.y);
      else ctx.lineTo(p.x, p.y);
    }
    ctx.strokeStyle = c % 2 === 0 ? 'rgba(34, 197, 94, 0.58)' : 'rgba(243, 241, 236, 0.34)';
    ctx.stroke();
  }

  // Draw horizontal slab rings + diagonal bracing
  for (let i = 0; i < rings.length; i++) {
    const r = rings[i];
    ctx.beginPath();
    for (let c = 0; c < 4; c++) {
      const p = r[c];
      if (c === 0) ctx.moveTo(p.x, p.y);
      else ctx.lineTo(p.x, p.y);
    }
    ctx.closePath();
    ctx.strokeStyle = i % 3 === 0 ? 'rgba(243, 241, 236, 0.72)' : 'rgba(243, 241, 236, 0.24)';
    ctx.stroke();

    if (i < rings.length - 1) {
      ctx.beginPath();
      ctx.moveTo(r[0].x, r[0].y);
      ctx.lineTo(rings[i + 1][1].x, rings[i + 1][1].y);
      ctx.moveTo(r[2].x, r[2].y);
      ctx.lineTo(rings[i + 1][3].x, rings[i + 1][3].y);
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.12)';
      ctx.stroke();
    }
  }

  // Elevation crosshair
  ctx.strokeStyle = 'rgba(34, 197, 94, 0.45)';
  ctx.setLineDash([3, 4]);
  ctx.beginPath();
  ctx.moveTo(w * 0.5 - 16, h * 0.52);
  ctx.lineTo(w * 0.5 + 16, h * 0.52);
  ctx.moveTo(w * 0.5, h * 0.52 - 16);
  ctx.lineTo(w * 0.5, h * 0.52 + 16);
  ctx.stroke();
  ctx.setLineDash([]);
}

function renderExp04(ctx, w, h, t, dt, exp) {
  const [pStiff, pWin, pDamp] = exp.params;
  const st = exp.state;
  const omega = 5 + pStiff * 14;
  const zeta = 0.28 + pDamp * 0.85;

  // 1. Linear follower
  const linSpeed = 1.6 + pStiff * 3.5;
  st.linX += (st.targetX - st.linX) * Math.min(1, dt * linSpeed);
  st.linY += (st.targetY - st.linY) * Math.min(1, dt * linSpeed);

  // 2. Standard 2nd-order Spring
  const ax = (st.targetX - st.sprX) * omega * omega - 2 * zeta * omega * st.sprVx;
  const ay = (st.targetY - st.sprY) * omega * omega - 2 * zeta * omega * st.sprVy;
  st.sprVx += ax * dt;
  st.sprVy += ay * dt;
  st.sprX += st.sprVx * dt;
  st.sprY += st.sprVy * dt;

  // 3. Jerk-Limited C2 Spring (3rd-order smoothed acceleration)
  const desiredAx = (st.targetX - st.c2X) * omega * omega - 2 * Math.max(0.7, zeta) * omega * st.c2Vx;
  const desiredAy = (st.targetY - st.c2Y) * omega * omega - 2 * Math.max(0.7, zeta) * omega * st.c2Vy;
  const jerkRate = 18 + pDamp * 28;
  st.c2Ax += (desiredAx - st.c2Ax) * Math.min(1, dt * jerkRate);
  st.c2Ay += (desiredAy - st.c2Ay) * Math.min(1, dt * jerkRate);
  st.c2Vx += st.c2Ax * dt;
  st.c2Vy += st.c2Ay * dt;
  st.c2X += st.c2Vx * dt;
  st.c2Y += st.c2Vy * dt;

  const maxHist = Math.round(70 + pWin * 120);
  st.history.push({ lin: st.linX, spr: st.sprX, c2: st.c2X, tgt: st.targetX });
  while (st.history.length > maxHist) st.history.shift();

  ctx.fillStyle = '#111214';
  ctx.fillRect(0, 0, w, h);

  // Top arena area (60% height)
  const arenaH = h * 0.58;
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.08)';
  ctx.beginPath();
  ctx.moveTo(0, arenaH);
  ctx.lineTo(w, arenaH);
  ctx.stroke();

  const tx = st.targetX * w;
  const ty = st.targetY * arenaH;

  // Target anchor crosshair
  ctx.strokeStyle = 'rgba(34, 197, 94, 0.75)';
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  ctx.arc(tx, ty, 12, 0, Math.PI * 2);
  ctx.moveTo(tx - 18, ty); ctx.lineTo(tx + 18, ty);
  ctx.moveTo(tx, ty - 18); ctx.lineTo(tx, ty + 18);
  ctx.stroke();

  // Draw 3 pucks
  const pucks = [
    { x: st.linX * w, y: st.linY * arenaH - 18, color: 'rgba(243, 241, 236, 0.42)', label: 'LINEAR' },
    { x: st.sprX * w, y: st.sprY * arenaH, color: '#F3F1EC', label: 'SPRING' },
    { x: st.c2X * w, y: st.c2Y * arenaH + 18, color: '#22C55E', label: 'C2 JERK' }
  ];
  pucks.forEach(p => {
    ctx.strokeStyle = p.color;
    ctx.beginPath();
    ctx.moveTo(p.x, p.y);
    ctx.lineTo(tx, ty);
    ctx.globalAlpha = 0.25;
    ctx.stroke();
    ctx.globalAlpha = 1;

    ctx.fillStyle = p.color;
    ctx.beginPath();
    ctx.arc(p.x, p.y, 6, 0, Math.PI * 2);
    ctx.fill();

    ctx.font = '500 9px "JetBrains Mono", monospace';
    ctx.fillText(p.label, p.x + 10, p.y + 3);
  });

  // Bottom live waveform comparator
  const waveTop = arenaH + 14;
  const waveH = h - waveTop - 28;
  if (st.history.length > 2 && waveH > 20) {
    const drawWave = (key, color, dashed) => {
      ctx.save();
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.5;
      if (dashed) ctx.setLineDash([4, 4]);
      ctx.beginPath();
      for (let i = 0; i < st.history.length; i++) {
        const px = (i / Math.max(1, maxHist - 1)) * (w - 32) + 16;
        const py = waveTop + (1 - st.history[i][key]) * waveH;
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.stroke();
      ctx.restore();
    };
    drawWave('tgt', 'rgba(255,255,255,0.16)', true);
    drawWave('lin', 'rgba(243, 241, 236, 0.4)', false);
    drawWave('spr', '#F3F1EC', false);
    drawWave('c2', '#22C55E', false);
  }
}

let textMask;
let fontLoadRequested = false;
function ensureTextMask() {
  if (textMask) return textMask;
  const mw = 220, mh = 120;
  const canvas = document.createElement('canvas');
  canvas.width = mw;
  canvas.height = mh;
  const mctx = canvas.getContext('2d');
  const font = '700 66px "Space Grotesk Variable", sans-serif';
  mctx.fillStyle = '#FFFFFF';
  mctx.font = font;
  mctx.textAlign = 'center';
  mctx.textBaseline = 'middle';
  mctx.fillText('FLEX', mw * 0.5, mh * 0.52);
  textMask = mctx.getImageData(0, 0, mw, mh);
  if (!fontLoadRequested && document.fonts && !document.fonts.check(font, 'FLEX')) {
    fontLoadRequested = true;
    document.fonts.load(font, 'FLEX').then(() => { textMask = null; }).catch(() => {});
  }
  return textMask;
}

function renderExp05(ctx, w, h, t, dt, exp) {
  const [pPower, pPitch, pSplit] = exp.params;
  const st = exp.state;
  if (!st.inside) {
    st.tx = 0.5 + Math.cos(t * 0.65) * 0.24;
    st.ty = 0.5 + Math.sin(t * 0.85) * 0.16;
  }
  st.mx += (st.tx - st.mx) * 0.14;
  st.my += (st.ty - st.my) * 0.14;

  ctx.fillStyle = '#111214';
  ctx.fillRect(0, 0, w, h);

  const img = ensureTextMask();
  const mw = img.width, mh = img.height, data = img.data;
  const lx = st.mx * w, ly = st.my * h;
  const lensR = Math.min(w, h) * (0.24 + pPower * 0.18);
  const step = Math.max(5, Math.round(10 - pPitch * 4));

  for (let y = step * 0.5; y < h; y += step) {
    for (let x = step * 0.5; x < w; x += step) {
      const dx = x - lx, dy = y - ly;
      const d = Math.hypot(dx, dy);
      const inLens = d < lensR;
      const disp = inLens ? (1 - d / lensR) * (12 + pSplit * 22) : 0;
      const ang = Math.atan2(dy, dx);

      const sampleAt = (ox, oy) => {
        const sx = Math.floor(((x + ox) / w) * mw);
        const sy = Math.floor(((y + oy) / h) * mh);
        if (sx < 0 || sx >= mw || sy < 0 || sy >= mh) return 0;
        return data[(sy * mw + sx) * 4 + 3] / 255;
      };

      const aBase = sampleAt(0, 0);
      if (inLens) {
        const shiftX = Math.cos(ang) * disp;
        const shiftY = Math.sin(ang) * disp;
        const aPaper = sampleAt(shiftX * 0.55, shiftY * 0.55);
        const aGreen = sampleAt(-shiftX * 0.85, -shiftY * 0.85);
        if (aPaper > 0.2) {
          ctx.fillStyle = 'rgba(243, 241, 236, 0.9)';
          ctx.beginPath();
          ctx.arc(x, y, step * 0.36 * aPaper, 0, Math.PI * 2);
          ctx.fill();
        }
        if (aGreen > 0.2) {
          ctx.fillStyle = 'rgba(34, 197, 94, 0.85)';
          ctx.beginPath();
          ctx.arc(x + 1.8, y - 1.2, step * 0.3 * aGreen, 0, Math.PI * 2);
          ctx.fill();
        }
      } else if (aBase > 0.2) {
        ctx.fillStyle = 'rgba(243, 241, 236, 0.86)';
        ctx.beginPath();
        ctx.arc(x, y, step * 0.34 * aBase, 0, Math.PI * 2);
        ctx.fill();
      } else if ((Math.round(x / step) + Math.round(y / step)) % 4 === 0) {
        ctx.fillStyle = 'rgba(255, 255, 255, 0.08)';
        ctx.fillRect(x - 0.5, y - 0.5, 1, 1);
      }
    }
  }

  // Optical lens ring
  ctx.strokeStyle = 'rgba(34, 197, 94, 0.72)';
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  ctx.arc(lx, ly, lensR, 0, Math.PI * 2);
  ctx.stroke();
}

function renderExp06(ctx, w, h, t, dt, exp, isModal) {
  const [pDrift, pScale, pRelief] = exp.params;
  const st = exp.state;
  const drift = t * (0.06 + pDrift * 0.25);
  const scale = 2.2 + pScale * 3.8;
  const levels = 7 + Math.round(pRelief * 9);

  ctx.fillStyle = '#111214';
  ctx.fillRect(0, 0, w, h);

  const cell = 10;
  const cols = Math.ceil(w / cell) + 1;
  const rows = Math.ceil(h / cell) + 1;
  const grid = new Float32Array(cols * rows);

  for (let j = 0; j < rows; j++) {
    for (let i = 0; i < cols; i++) {
      const nx = (i / cols) * scale + drift;
      const ny = (j / rows) * (scale * (h / Math.max(1, w))) + drift * 0.45;
      grid[j * cols + i] = fbm(nx, ny);
    }
  }

  // Draw marching-contour line segments (clean crisp isolines)
  for (let lv = 1; lv < levels; lv++) {
    const threshold = lv / levels;
    const isMajor = lv % 3 === 0;
    ctx.strokeStyle = isMajor ? 'rgba(34, 197, 94, 0.62)' : 'rgba(243, 241, 236, 0.2)';
    ctx.lineWidth = isMajor ? 1.35 : 0.85;
    ctx.beginPath();

    for (let j = 0; j < rows - 1; j++) {
      for (let i = 0; i < cols - 1; i++) {
        const v0 = grid[j * cols + i];
        const v1 = grid[j * cols + i + 1];
        const v2 = grid[(j + 1) * cols + i + 1];
        const v3 = grid[(j + 1) * cols + i];

        const pts = [];
        if ((v0 < threshold) !== (v1 < threshold)) {
          const f = (threshold - v0) / (v1 - v0 || 1e-5);
          pts.push([(i + f) * cell, j * cell]);
        }
        if ((v1 < threshold) !== (v2 < threshold)) {
          const f = (threshold - v1) / (v2 - v1 || 1e-5);
          pts.push([(i + 1) * cell, (j + f) * cell]);
        }
        if ((v2 < threshold) !== (v3 < threshold)) {
          const f = (threshold - v2) / (v3 - v2 || 1e-5);
          pts.push([(i + 1 - f) * cell, (j + 1) * cell]);
        }
        if ((v3 < threshold) !== (v0 < threshold)) {
          const f = (threshold - v3) / (v0 - v3 || 1e-5);
          pts.push([i * cell, (j + 1 - f) * cell]);
        }
        if (pts.length >= 2) {
          ctx.moveTo(pts[0][0], pts[0][1]);
          ctx.lineTo(pts[1][0], pts[1][1]);
        }
      }
    }
    ctx.stroke();
  }

  // Cursor altitude & gradient probe
  const px = st.mx * w;
  const py = st.my * h;
  const nx = st.mx * scale + drift;
  const ny = st.my * (scale * (h / Math.max(1, w))) + drift * 0.45;
  const elevVal = fbm(nx, ny);
  const gradX = (fbm(nx + 0.05, ny) - elevVal) / 0.05;
  const gradY = (fbm(nx, ny + 0.05) - elevVal) / 0.05;
  const gradMag = Math.hypot(gradX, gradY);
  const meters = Math.round(400 + elevVal * 2200);

  ctx.save();
  ctx.strokeStyle = 'rgba(34, 197, 94, 0.78)';
  ctx.lineWidth = 1;
  ctx.setLineDash([4, 4]);
  ctx.beginPath();
  ctx.moveTo(px, 0); ctx.lineTo(px, h);
  ctx.moveTo(0, py); ctx.lineTo(w, py);
  ctx.stroke();
  ctx.setLineDash([]);

  ctx.fillStyle = '#22C55E';
  ctx.beginPath();
  ctx.arc(px, py, 4, 0, Math.PI * 2);
  ctx.fill();

  const label = `ELEV: ${meters.toLocaleString()}M · GRAD: ${gradMag.toFixed(2)}`;
  ctx.fillStyle = 'rgba(11, 12, 14, 0.84)';
  ctx.fillRect(Math.min(w - 196, px + 10), Math.max(12, py - 26), 184, 20);
  ctx.fillStyle = '#22C55E';
  ctx.font = '500 10px "JetBrains Mono", monospace';
  ctx.fillText(label, Math.min(w - 190, px + 16), Math.max(25, py - 13));
  ctx.restore();

  if (!isModal) exp.onElevation?.(label);
}

export const RENDERERS = {
  'exp-01': renderExp01,
  'exp-02': renderExp02,
  'exp-03': renderExp03,
  'exp-04': renderExp04,
  'exp-05': renderExp05,
  'exp-06': renderExp06
};

export function createExperiments() { return structuredClone(EXPERIMENTS) }
export function experimentDefaults(id) {
  return [...EXPERIMENTS[id].defaults]
}

export function mountExperiment(canvas, id, parameters, paused) {
  const state = structuredClone(EXPERIMENTS[id].state)
  const experiment = { state, params: parameters() }
  const ctx = canvas.getContext('2d')
  const events = new AbortController()
  const listener = { signal: events.signal }
  let visible = true
  let animation = 0
  let previous = 0
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)')

  function frame(now) {
    if (document.hidden || !visible) return
    const delta = Math.min(.05, Math.max(.001, (now - previous) / 1000))
    // Bound the original six canvases' work while retaining pointer physics.
    if (!previous || now - previous >= 40 || motion.matches) {
      previous = now
      const w = canvas.clientWidth, h = canvas.clientHeight
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5)
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr)
        canvas.height = Math.round(h * dpr)
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      experiment.params = parameters()
      if (w && h) RENDERERS[id](ctx, w, h, motion.matches ? 1 : now / 1000, delta, experiment)
    }
    if (!paused() && !motion.matches) animation = requestAnimationFrame(frame)
  }

  function redraw() {
    cancelAnimationFrame(animation)
    previous = 0
    animation = requestAnimationFrame(frame)
  }
  function pointer(event) {
    const r = canvas.getBoundingClientRect()
    const nx = Math.min(1, Math.max(0, (event.clientX - r.left) / r.width))
    const ny = Math.min(1, Math.max(0, (event.clientY - r.top) / r.height))
    if (id === 'exp-03' && state.dragging) {
      state.yaw += (event.clientX - state.lx) * .01
      state.pitch = Math.max(-1.1, Math.min(1.1, state.pitch + (event.clientY - state.ly) * .01))
    }
    Object.assign(state, { lx: event.clientX, ly: event.clientY, inside: true })
    if (id === 'exp-01' || id === 'exp-06') Object.assign(state, { mx: nx, my: ny })
    else Object.assign(state, { tx: nx, ty: ny })
    if (event.type === 'pointerdown') {
      if (id === 'exp-03') { state.dragging = true; canvas.setPointerCapture(event.pointerId) }
      if (id === 'exp-04') { state.targetX = nx; state.targetY = Math.min(.85, Math.max(.15, ny / .58)) }
    }
    if (motion.matches) redraw()
  }
  canvas.addEventListener('pointermove', pointer, listener)
  canvas.addEventListener('pointerdown', pointer, listener)
  canvas.addEventListener('pointerleave', () => { state.inside = false }, listener)
  canvas.addEventListener('lostpointercapture', () => { state.dragging = false }, listener)
  const observer = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; redraw() })
  observer.observe(canvas)
  const resize = new ResizeObserver(redraw)
  resize.observe(canvas)
  motion.addEventListener('change', redraw, listener)
  document.addEventListener('visibilitychange', redraw, listener)
  redraw()
  return {redraw, dispose() { cancelAnimationFrame(animation); events.abort(); observer.disconnect(); resize.disconnect() }}
}
