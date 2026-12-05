// Ported from fo9c/fo9c.me @ d2c06fd. DOM effects are disposed on Vue route changes.
import { effectScope } from './effectScope'
import { createWaveShaderRenderer } from './waveRenderer'
import handsUrl from '@/assets/gallery/creation-hands.jpg'
import oasisUrl from '@/assets/gallery/oasis.jpg'

export function mountOriginalHero(root) {
    const byId = id => root.querySelector('#' + id);
    const scope = effectScope();
    let heroFrame = 0;
    const motion = matchMedia('(prefers-reduced-motion: reduce)');
    const HERO_ENGINE_CONFIG = {
      cellWidth: 6,
      cellHeight: 8,
      accentRgb: '34, 197, 94',
      accentDeepRgb: '22, 163, 74',
      autoRotate: false,
      autoRotateIntervalSec: 10.0,
      crossfadeDurationSec: 0.9,
      waveFlowStyle: 'f1_lamalama'
    };

    const HERO_SCENES = [
      {
        id: 'creation-of-adam',
        kind: 'hands',
        title: 'first_contact',
        metricKey: 'gap',
        labHref: './lab.html#exp-01',
        src: handsUrl,
        params: {
          restScale: 1.28,
          restPosX: 0.55,
          restPosY: 0.48,
          peakZoom: 2.50,
          zoomTargetX: 0.50,
          zoomTargetY: 0.41,
          holdDuration: 2.00,
          launchEnd: 0.08,
          cruiseSpan: 0.20,
          decelPower: 3.3,
          tideWavelengthK: 0.038,
          tideOmega: 5.60,
          cursorBreathSec: 1.80
        }
      },
      {
        id: 'oasis-monolith',
        kind: 'monolith',
        title: 'oasis_monolith',
        metricKey: 'elev',
        labHref: './lab.html#exp-03',
        src: oasisUrl,
        params: {
          restScale: 1.06,
          restPosX: 0.50,
          restPosY: 0.46,
          peakZoom: 1.88,
          zoomTargetX: 0.50,
          zoomTargetY: 0.26,
          holdDuration: 1.85,
          launchEnd: 0.09,
          cruiseSpan: 0.22,
          decelPower: 3.0,
          tideWavelengthK: 0.034,
          tideOmega: 4.80,
          cursorBreathSec: 1.80
        }
      },
      {
        id: 'torus-field',
        kind: 'torus',
        title: 'torus_field',
        metricKey: 'phase',
        labHref: './lab.html#exp-02',
        src: null,
        params: {
          restScale: 1.00,
          restPosX: 0.52,
          restPosY: 0.47,
          peakZoom: 1.56,
          zoomTargetX: 0.50,
          zoomTargetY: 0.46,
          holdDuration: 1.80,
          launchEnd: 0.09,
          cruiseSpan: 0.22,
          decelPower: 3.0,
          tideWavelengthK: 0.042,
          tideOmega: 5.20,
          cursorBreathSec: 1.80
        }
      }
    ];

    // =========================================================
    // 1. PLUGGABLE HERO SCENE ENGINE + WEBGL2 F1 WAVE DISSOLVE
    // =========================================================
    const heroStage = byId('hero-fixed-stage');
    const heroSpacer = byId('hero-spacer');
    const heroDimVeil = byId('hero-dim-veil');
    const gCanvas = byId('genesis-canvas');
    const gctx = gCanvas.getContext('2d');
    const webglCanvas = byId('webgl-wave-canvas');
    const heroAnchor = byId('hero-anchor');
    const heroCaptionBr = byId('hero-caption-br');
    const heroColophonBtn = byId('hero-colophon-btn');
    const heroColophonTitle = byId('hero-colophon-title');
    if (!gctx) { heroStage.classList.add('static-art'); return scope.dispose; }
    let cursorClientX = window.innerWidth * 0.5;
    let cursorClientY = window.innerHeight * 0.5;

    // Scene 03 Procedural 3D Torus Offscreen Z-Buffer
    const TW = 148, TH = 88;
    const torusZBuf = new Float32Array(TW * TH);
    const torusLumBuf = new Float32Array(TW * TH);
    const torusEdgeBuf = new Float32Array(TW * TH);

    function rasterizeTorusField(tSec, approachVal, mxOff, myOff) {
      torusZBuf.fill(-1e9);
      torusLumBuf.fill(0);
      torusEdgeBuf.fill(0);

      const R = 1.18;
      const rTube = 0.44 + 0.06 * Math.sin(tSec * 1.4 + approachVal * 3.14);
      const rotA = tSec * 0.42 + myOff * 0.9 + approachVal * 1.15;
      const rotB = tSec * 0.28 + mxOff * 1.2;
      const cosA = Math.cos(rotA), sinA = Math.sin(rotA);
      const cosB = Math.cos(rotB), sinB = Math.sin(rotB);
      const K2 = 3.65;
      const K1x = TW * 0.62;
      const K1y = TH * 1.02;

      const uSteps = 78;
      const vSteps = 38;
      for (let iu = 0; iu < uSteps; iu++) {
        const theta = (iu / uSteps) * Math.PI * 2;
        const ct = Math.cos(theta), st = Math.sin(theta);
        for (let iv = 0; iv < vSteps; iv++) {
          const phi = (iv / vSteps) * Math.PI * 2;
          const cp = Math.cos(phi), sp = Math.sin(phi);
          const harmonic = 1.0 + approachVal * 0.14 * Math.sin(theta * 3.0 + phi * 2.0 - tSec * 3.5);
          const cx = (R + rTube * harmonic * cp) * ct;
          const cy = (R + rTube * harmonic * cp) * st;
          const cz = rTube * harmonic * sp;

          // Rotate around X (rotA) then Z/Y (rotB)
          const y1 = cy * cosA - cz * sinA;
          const z1 = cy * sinA + cz * cosA;
          const x2 = cx * cosB - z1 * sinB;
          const z2 = cx * sinB + z1 * cosB;
          const y2 = y1;

          const nx0 = cp * ct, ny0 = cp * st, nz0 = sp;
          const ny1 = ny0 * cosA - nz0 * sinA;
          const nz1 = ny0 * sinA + nz0 * cosA;
          const nx2 = nx0 * cosB - nz1 * sinB;
          const nz2 = nx0 * sinB + nz1 * cosB;
          const ny2 = ny1;

          const invZ = 1.0 / (K2 + z2);
          const sx = Math.round(TW * 0.5 + x2 * K1x * invZ);
          const sy = Math.round(TH * 0.5 - y2 * K1y * invZ);
          if (sx < 1 || sx >= TW - 1 || sy < 1 || sy >= TH - 1) continue;

          const idx = sy * TW + sx;
          if (invZ > torusZBuf[idx]) {
            torusZBuf[idx] = invZ;
            const light = nx2 * -0.45 + ny2 * 0.62 + nz2 * -0.64;
            const lum = Math.max(0.08, Math.min(1.0, 0.44 + light * 0.56));
            const rim = Math.pow(Math.max(0, 1.0 - Math.abs(nz2)), 1.9);
            torusLumBuf[idx] = lum;
            torusEdgeBuf[idx] = rim;
          }
        }
      }
    }

    let activeSceneIndex = 0;
    let activeScene = HERO_SCENES[activeSceneIndex];
    let sceneTimer = 0;
    let sceneMorph = 1.0;
    let sceneMorphDir = 1;

    // Scene 01 Offscreen Buffer (Creation of Adam)
    const SW = 688, SH = 384, SPLIT_X = 344;
    const L_TIP_U = 0.4927, L_TIP_V = 0.4974;
    const R_TIP_U = 0.5080, R_TIP_V = 0.4505;
    const lumBuf = new Float32Array(SW * SH);
    const edgeBuf = new Float32Array(SW * SH);
    const maskBuf = new Uint8Array(SW * SH);
    let handsReady = false;

    // Scene 02 Offscreen Buffer (OASIS Brutalist Monolith — upper canyon cropped clean of poster title)
    const OW = 560, OH = 340;
    const oasisLumBuf = new Float32Array(OW * OH);
    const oasisEdgeBuf = new Float32Array(OW * OH);
    let oasisReady = false;

    function processOffscreenOasis(off) {
      const octx = off.getContext('2d', { willReadFrequently: true });
      const data = octx.getImageData(0, 0, OW, OH).data;
      for (let i = 0; i < OW * OH; i++) {
        const p = i * 4;
        const gray = (data[p] * 0.299 + data[p + 1] * 0.587 + data[p + 2] * 0.114) / 255.0;
        oasisLumBuf[i] = gray;
      }
      for (let y = 1; y < OH - 1; y++) {
        for (let x = 1; x < OW - 1; x++) {
          const idx = y * OW + x;
          const tl = oasisLumBuf[(y - 1) * OW + (x - 1)], tc = oasisLumBuf[(y - 1) * OW + x], tr = oasisLumBuf[(y - 1) * OW + (x + 1)];
          const ml = oasisLumBuf[y * OW + (x - 1)],                                            mr = oasisLumBuf[y * OW + (x + 1)];
          const bl = oasisLumBuf[(y + 1) * OW + (x - 1)], bc = oasisLumBuf[(y + 1) * OW + x], br = oasisLumBuf[(y + 1) * OW + (x + 1)];
          const gx = -tl + tr - 2 * ml + 2 * mr - bl + br;
          const gy = -tl - 2 * tc - tr + bl + 2 * bc + br;
          oasisEdgeBuf[idx] = Math.min(1.0, Math.hypot(gx, gy) * 1.45);
        }
      }
      oasisReady = true; redrawStill();
    }

    function buildProceduralFallbackOasis() {
      const off = document.createElement('canvas');
      off.width = OW; off.height = OH;
      const octx = off.getContext('2d', { willReadFrequently: true });
      octx.fillStyle = '#E8E6E0';
      octx.fillRect(0, 0, OW, OH);
      octx.fillStyle = '#1C1E22';
      octx.fillRect(0, 0, OW * 0.34, OH);
      octx.fillRect(OW * 0.66, 0, OW * 0.34, OH);
      octx.fillStyle = '#2B2E34';
      octx.fillRect(OW * 0.41, OH * 0.12, OW * 0.18, OH * 0.88);
      octx.fillStyle = '#565A62';
      octx.fillRect(OW * 0.45, OH * 0.28, OW * 0.10, OH * 0.72);
      processOffscreenOasis(off);
    }

    const oasisImg = new Image();
    oasisImg.onload = () => {
      const off = document.createElement('canvas');
      off.width = OW; off.height = OH;
      const octx = off.getContext('2d', { willReadFrequently: true });
      // Sample top 76% of oasis.jpg so monumental towers fill cleanly without bottom poster typography
      octx.drawImage(oasisImg, 0, 0, oasisImg.naturalWidth, oasisImg.naturalHeight * 0.76, 0, 0, OW, OH);
      processOffscreenOasis(off);
    };
    oasisImg.onerror = () => buildProceduralFallbackOasis();
    const oasisSceneDef = HERO_SCENES.find(s => s.id === 'oasis-monolith');
    oasisImg.src = oasisSceneDef ? oasisSceneDef.src : oasisUrl;

    function processOffscreenHands(off) {
      const octx = off.getContext('2d', { willReadFrequently: true });
      const data = octx.getImageData(0, 0, SW, SH).data;
      for (let i = 0; i < SW * SH; i++) {
        const p = i * 4;
        const gray = data[p] * 0.299 + data[p + 1] * 0.587 + data[p + 2] * 0.114;
        if (gray > 18) {
          maskBuf[i] = 1;
          lumBuf[i] = gray / 255.0;
        }
      }
      for (let y = 1; y < SH - 1; y++) {
        for (let x = 1; x < SW - 1; x++) {
          const idx = y * SW + x;
          if (!maskBuf[idx]) continue;
          const tl = lumBuf[(y - 1) * SW + (x - 1)], tc = lumBuf[(y - 1) * SW + x], tr = lumBuf[(y - 1) * SW + (x + 1)];
          const ml = lumBuf[y * SW + (x - 1)],                                       mr = lumBuf[y * SW + (x + 1)];
          const bl = lumBuf[(y + 1) * SW + (x - 1)], bc = lumBuf[(y + 1) * SW + x], br = lumBuf[(y + 1) * SW + (x + 1)];
          const gx = -tl + tr - 2 * ml + 2 * mr - bl + br;
          const gy = -tl - 2 * tc - tr + bl + 2 * bc + br;
          const boundary = (!maskBuf[idx - 1] || !maskBuf[idx + 1] || !maskBuf[idx - SW] || !maskBuf[idx + SW]) ? 0.34 : 0.0;
          edgeBuf[idx] = Math.max(Math.min(1.0, Math.hypot(gx, gy) * 1.25), boundary);
        }
      }
      handsReady = true; redrawStill();
    }

    // Procedural chiaroscuro fallback used only if ./assets/creation-hands.jpg is not yet uploaded
    function buildProceduralFallbackHands() {
      const off = document.createElement('canvas');
      off.width = SW; off.height = SH;
      const octx = off.getContext('2d', { willReadFrequently: true });
      octx.fillStyle = '#000000';
      octx.fillRect(0, 0, SW, SH);

      function drawSculptedStroke(pts, widths, topLit) {
        for (let i = 0; i < pts.length - 1; i++) {
          const [x0, y0] = pts[i], [x1, y1] = pts[i + 1];
          const w0 = widths[i], w1 = widths[i + 1];
          const steps = Math.max(8, Math.ceil(Math.hypot(x1 - x0, y1 - y0) / 1.5));
          for (let s = 0; s <= steps; s++) {
            const t = s / steps;
            const cx = x0 + (x1 - x0) * t;
            const cy = y0 + (y1 - y0) * t;
            const r = w0 + (w1 - w0) * t;
            const gx = cx + (topLit ? -r * 0.2 : r * 0.2);
            const gy = cy - r * 0.38;
            const grad = octx.createRadialGradient(gx, gy, r * 0.08, cx, cy, r);
            grad.addColorStop(0.0, 'rgba(235, 235, 235, 0.96)');
            grad.addColorStop(0.42, 'rgba(148, 148, 148, 0.94)');
            grad.addColorStop(0.78, 'rgba(64, 64, 64, 0.92)');
            grad.addColorStop(1.0, 'rgba(26, 26, 26, 0.0)');
            octx.fillStyle = grad;
            octx.beginPath();
            octx.arc(cx, cy, r, 0, Math.PI * 2);
            octx.fill();
          }
        }
      }

      // Left arm & reaching hand (Adam / Physical Reality) -> tip at (339, 191)
      drawSculptedStroke([[0, 326], [85, 282], [176, 240], [238, 212]], [52, 42, 30, 22], true);
      drawSculptedStroke([[238, 212], [272, 198], [298, 196]], [22, 21, 15], true);
      drawSculptedStroke([[294, 193], [318, 191], [339, 191]], [9.5, 7.2, 4.6], true);
      drawSculptedStroke([[286, 206], [308, 213], [322, 224]], [8.5, 6.8, 4.5], true);
      drawSculptedStroke([[274, 216], [292, 228], [300, 240]], [8.0, 6.2, 4.2], true);
      drawSculptedStroke([[252, 218], [270, 235], [278, 248]], [8.5, 6.5, 4.2], true);

      // Right arm & reaching hand (Code / Syntax) -> tip at (349.5, 173)
      drawSculptedStroke([[688, 128], [596, 148], [504, 165], [442, 174]], [50, 40, 29, 21], false);
      drawSculptedStroke([[442, 174], [408, 176], [386, 174]], [21, 20, 14], false);
      drawSculptedStroke([[390, 172], [368, 172], [350, 173]], [9.5, 7.0, 4.6], false);
      drawSculptedStroke([[394, 186], [376, 196], [365, 208]], [8.5, 6.5, 4.4], false);
      drawSculptedStroke([[406, 196], [392, 210], [386, 222]], [8.0, 6.0, 4.2], false);
      drawSculptedStroke([[416, 164], [398, 152], [384, 152]], [8.5, 6.5, 4.5], false);

      // Guarantee clean separation at SPLIT_X = 344
      octx.fillStyle = '#000000';
      octx.fillRect(SPLIT_X - 2, 0, 5, SH);

      processOffscreenHands(off);
    }

    const srcImg = new Image();
    srcImg.onload = () => {
      const off = document.createElement('canvas');
      off.width = SW; off.height = SH;
      const octx = off.getContext('2d', { willReadFrequently: true });
      octx.drawImage(srcImg, 0, 0, SW, SH);
      processOffscreenHands(off);
    };
    srcImg.onerror = () => {
      buildProceduralFallbackHands();
    };
    srcImg.src = activeScene.src;

    // Build C1-Smooth 3-Phase Velocity Envelope LUT from activeScene.params
    const LUT_N = 512;
    const posLUT = new Float32Array(LUT_N + 1);
    function rebuildHoldLUT(P) {
      const q1 = P.launchEnd;
      const q2 = Math.min(0.85, q1 + P.cruiseSpan);
      let sum = 0, prevV = 0;
      posLUT[0] = 0;
      for (let i = 0; i <= LUT_N; i++) {
        const q = i / LUT_N;
        let v = 0;
        if (q <= q1) v = Math.sin((q / q1) * (Math.PI * 0.5));
        else if (q <= q2) v = 1.0;
        else v = Math.pow(1.0 - (q - q2) / (1.0 - q2), P.decelPower);
        if (i > 0) { sum += 0.5 * (prevV + v) / LUT_N; posLUT[i] = sum; }
        prevV = v;
      }
      for (let i = 0; i <= LUT_N; i++) posLUT[i] /= sum;
    }
    rebuildHoldLUT(activeScene.params);

    function sampleHoldCurve(q) {
      if (q <= 0) return 0;
      if (q >= 1) return 1;
      const f = q * LUT_N;
      const idx = Math.min(LUT_N - 1, f | 0);
      return posLUT[idx] + (posLUT[idx + 1] - posLUT[idx]) * (f - idx);
    }

    function invertHoldCurve(pos) {
      if (pos <= 0) return 0;
      if (pos >= 1) return 1;
      let lo = 0, hi = LUT_N;
      while (lo + 1 < hi) {
        const mid = (lo + hi) >> 1;
        if (posLUT[mid] <= pos) lo = mid;
        else hi = mid;
      }
      const span = Math.max(1e-6, posLUT[hi] - posLUT[lo]);
      return (lo + (pos - posLUT[lo]) / span) / LUT_N;
    }

    const FRAME_STREAM =
      "StreamFlex // Motion pictures and stories in light. Frame after frame. // ";
    const HEAVY_GLYPHS = ['█', '▓', '#', '@', '%', '&', '#', '▓'];
    const SYNTAX_CHARS = ['{', '}', '(', ')', ';', '=', '+', '*', '/', '0', '1', 'f', 'o', '9', 'c'];
    const LIGHT_TICKS = [':', '-', '~', '·', '.'];

    const CW = HERO_ENGINE_CONFIG.cellWidth;
    const CH = HERO_ENGINE_CONFIG.cellHeight;
    let vw = 0, vh = 0, cols = 0, rows = 0;

    // W2 Karman Vortex Wake Grid
    const FW = 96, FH = 60;
    const fluidVX = new Float32Array(FW * FH);
    const fluidVY = new Float32Array(FW * FH);
    const wakeHeat = new Float32Array(FW * FH);

    let heroWaveGL = null;

    function resizeStage() {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      vw = window.innerWidth;
      vh = window.innerHeight;
      gCanvas.width = Math.round(vw * dpr);
      gCanvas.height = Math.round(vh * dpr);
      gctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      webglCanvas.width = Math.round(vw * dpr);
      webglCanvas.height = Math.round(vh * dpr);
      cols = Math.ceil(vw / CW);
      rows = Math.ceil(vh / CH);
      heroWaveGL?.prewarm(gCanvas);
    }
    resizeStage();
    scope.listen(window, 'resize', resizeStage);

    // Interaction state (100% decoupled from page scroll!)
    let targetMX = 0.52, targetMY = 0.44;
    let smoothMX = 0.52, smoothMY = 0.44;
    let pointerActive = false;
    let vortexSign = 1;
    let isHolding = false;
    let wasHoldingActive = false;
    let releaseAge = 1.0;
    let holdCharge = 0;
    let holdApproachPos = 0;
    let holdApproachVel = 0;
    let contactEnv = 0;
    let metabPhase = 0;
    let lyricPhase = 0;
    let holdZoom = activeScene.params.restScale;
    let holdZoomVel = 0.0;
    let climaxLatched = false;
    let impactRings = [];
    let hasTriggeredWave = false;
    let contactDuration = 0;

    scope.listen(window, 'mousemove', e => {
      const nx = e.clientX / Math.max(1, vw);
      const ny = e.clientY / Math.max(1, vh);
      if (pointerActive && window.scrollY < vh) {
        const dx = (nx - targetMX) * vw;
        const dy = (ny - targetMY) * vh;
        const dist = Math.hypot(dx, dy);
        if (dist > 0.5) {
          const steps = Math.min(16, Math.max(1, Math.ceil(dist / 8)));
          const perpX = -dy / dist;
          const perpY = dx / dist;
          vortexSign = -vortexSign;
          for (let s = 1; s <= steps; s++) {
            const u = s / steps;
            const gx = Math.floor((targetMX + (nx - targetMX) * u) * FW);
            const gy = Math.floor((targetMY + (ny - targetMY) * u) * FH);
            for (let oy = -3; oy <= 3; oy++) {
              for (let ox = -3; ox <= 3; ox++) {
                const ix = gx + ox, iy = gy + oy;
                const r2 = ox * ox + oy * oy;
                if (ix >= 0 && ix < FW && iy >= 0 && iy < FH && r2 <= 10) {
                  const w = Math.exp(-r2 * 0.32) / steps;
                  const fIdx = iy * FW + ix;
                  const swirl = (ox * perpY - oy * perpX) * 0.55 + vortexSign * 0.6;
                  fluidVX[fIdx] += (dx * 0.35 - oy * swirl * 6.5) * w;
                  fluidVY[fIdx] += (dy * 0.35 + ox * swirl * 6.5) * w;
                  wakeHeat[fIdx] = Math.min(1.35, wakeHeat[fIdx] + Math.min(0.55, dist * 0.024) * Math.exp(-r2 * 0.38));
                }
              }
            }
          }
        }
      }
      targetMX = nx;
      targetMY = ny;
      pointerActive = true;
    });

    let autoPreviewActive = false;
    let autoPreviewClimaxElapsed = 0;
    let previewPressStart = 0;
    let previewHeldLong = false;

    const ARTWORK_TITLES = [
      'Creation of Adam',
      'OASIS Monolith',
      'Torus Field'
    ];
    const DENSITY_GLYPHS = ['·', ':', '+', '=', '#'];
    let colophonRafId = 0;
    let currentColophonText = ARTWORK_TITLES[0];

    function finishColophonTitle(targetText) {
      if (colophonRafId) {
        scope.stopFrame(colophonRafId);
        colophonRafId = 0;
      }
      currentColophonText = targetText;
      if (heroColophonTitle) heroColophonTitle.textContent = targetText;
      if (heroColophonBtn) heroColophonBtn.classList.remove('is-morphing');
    }

    // Locked M3: Slower, deliberate ASCII Density Crystallization (exact 14.5px, zero shrink)
    function morphColophonTitle(targetText, animate = true) {
      if (!heroColophonTitle) return;
      if (colophonRafId) {
        scope.stopFrame(colophonRafId);
        colophonRafId = 0;
      }
      if (!animate) {
        finishColophonTitle(targetText);
        return;
      }

      const fromText = currentColophonText || targetText;
      if (heroColophonBtn) heroColophonBtn.classList.add('is-morphing');

      const startTime = performance.now();
      const duration = 760;
      const maxLen = Math.max(fromText.length, targetText.length);
      const charSeeds = Array.from({ length: maxLen }, (_, idx) => {
        const wave = idx / Math.max(1, maxLen - 1);
        const jitter = ((idx * 37 + activeSceneIndex * 13) % 10) * 0.018;
        return wave * 0.44 + jitter;
      });

      function stepDensity(now) {
        const rawP = Math.min(1, (now - startTime) / duration);
        const curLen = Math.round(fromText.length + (targetText.length - fromText.length) * (1 - Math.pow(1 - rawP, 2)));
        const frag = document.createDocumentFragment();
        for (let i = 0; i < curLen; i++) {
          const localP = (rawP - (charSeeds[i] || 0)) / 0.48;
          const span = document.createElement('span');
          span.className = 'colophon-cell';
          const targetCh = targetText[i] || '';
          const oldCh = fromText[i] || '';
          if (localP <= 0) {
            span.classList.add('is-fading');
            span.textContent = oldCh === ' ' ? '\u00A0' : (oldCh || '\u00A0');
          } else if (localP < 1) {
            if (targetCh === ' ') {
              span.textContent = '\u00A0';
            } else {
              span.classList.add('is-glyph');
              const rampIdx = Math.min(DENSITY_GLYPHS.length - 1, Math.floor(localP * DENSITY_GLYPHS.length));
              span.textContent = DENSITY_GLYPHS[rampIdx];
            }
          } else {
            span.textContent = targetCh === ' ' ? '\u00A0' : targetCh;
          }
          frag.appendChild(span);
        }
        heroColophonTitle.textContent = '';
        heroColophonTitle.appendChild(frag);

        if (rawP < 1) {
          colophonRafId = scope.frame(stepDensity);
        } else {
          finishColophonTitle(targetText);
        }
      }
      colophonRafId = scope.frame(stepDensity);
    }

    function syncSceneDockUI(animate = false) {
      const nextTitle = ARTWORK_TITLES[activeSceneIndex] || ARTWORK_TITLES[0];
      morphColophonTitle(nextTitle, animate);
    }
    syncSceneDockUI(false);

    function selectHeroScene(nextIdx) {
      if (HERO_SCENES.length < 2) return;
      const clamped = ((nextIdx % HERO_SCENES.length) + HERO_SCENES.length) % HERO_SCENES.length;
      if (clamped === activeSceneIndex) return;
      sceneMorphDir = 1;
      activeSceneIndex = clamped;
      activeScene = HERO_SCENES[activeSceneIndex];
      rebuildHoldLUT(activeScene.params);
      sceneMorph = 0.0;
      autoPreviewActive = false;
      autoPreviewClimaxElapsed = 0;
      isHolding = false;
      heroStage.classList.remove('is-holding');
      holdCharge = 0;
      holdApproachPos = 0;
      holdApproachVel = 0;
      climaxLatched = false;
      hasTriggeredWave = false;
      contactEnv = 0;
      contactDuration = 0;
      holdZoom = activeScene.params.restScale;
      holdZoomVel = 0;
      if (motion.matches) sceneMorph = 1;
      syncSceneDockUI(!motion.matches); redrawStill();
    }

    function switchHeroScene(delta) {
      selectHeroScene(activeSceneIndex + delta);
    }

    if (heroColophonBtn) {
      heroColophonBtn.addEventListener('click', e => {
        e.stopPropagation();
        switchHeroScene(1);
      });
    }
    heroCaptionBr.addEventListener('mousedown', e => e.stopPropagation());
    heroCaptionBr.addEventListener('touchstart', e => e.stopPropagation(), { passive: true });

    function beginHold() {
      if (motion.matches) return;
      autoPreviewActive = false;
      autoPreviewClimaxElapsed = 0;
      isHolding = true;
      holdCharge = invertHoldCurve(holdApproachPos);
      if (holdApproachPos < 0.05) climaxLatched = false;
      heroStage.classList.add('is-holding');
    }
    function endHold() {
      if (isHolding) {
        isHolding = false;
        heroStage.classList.remove('is-holding');
      }
    }

    scope.listen(window, 'mousemove', e => {
      cursorClientX = e.clientX;
      cursorClientY = e.clientY;
    }, { passive: true });

    gCanvas.addEventListener('mousedown', e => {
      if (e.button !== 0) return;
      cursorClientX = e.clientX;
      cursorClientY = e.clientY;
      beginHold();
    });
    scope.listen(window, 'mouseup', () => {
      if (!autoPreviewActive) endHold();
    });
    gCanvas.addEventListener('touchstart', e => {
      if (e.touches && e.touches[0]) {
        cursorClientX = e.touches[0].clientX;
        cursorClientY = e.touches[0].clientY;
      }
      beginHold();
    }, { passive: true });
    gCanvas.addEventListener('touchend', () => {
      if (!autoPreviewActive) endHold();
    });

    // Keyboard Support when Hero is at Top (Space = hold, ArrowRight = next)
    scope.listen(window, 'keydown', e => {
      if (motion.matches || window.scrollY >= 15) return;
      if (e.target.closest?.('input, textarea, button, a, select, dialog, [contenteditable], .floating-ai') || document.querySelector('dialog[open]')) return;
      if (e.code === 'Space' && !e.repeat) {
        e.preventDefault();
        beginHold();
      } else if (e.code === 'ArrowRight' && !e.repeat) {
        switchHeroScene(1);
      }
    });
    scope.listen(window, 'keyup', e => {
      if (e.code === 'Space' && isHolding) endHold();
    });

    function smoothstep(x) {
      const c = Math.max(0, Math.min(1, x));
      return c * c * (3 - 2 * c);
    }

    heroWaveGL = createWaveShaderRenderer(webglCanvas);
    heroWaveGL?.prewarm(gCanvas);

    function sampleHandBuffer(u, v, side) {
      if (u <= 0.002 || u >= 0.998 || v <= 0.002 || v >= 0.998) return null;
      const ix = (u * SW) | 0;
      const iy = (v * SH) | 0;
      if (side === 0 && ix >= SPLIT_X) return null;
      if (side === 1 && ix < SPLIT_X) return null;
      const idx = iy * SW + ix;
      if (!maskBuf[idx]) return null;
      return idx;
    }

    function pseudo(n) {
      const x = Math.sin(n * 127.1 + 311.7) * 43758.5453;
      return x - Math.floor(x);
    }

    let prevTime = performance.now();
    let scrollClimaxWaveFired = false;

    function renderHeroStage(now) {
      const spacerH = Math.max(1, heroSpacer.offsetHeight);
      const sy = window.scrollY;
      const enterSy = Math.max(120, spacerH - vh);
      const waveScrollUv = (sy - enterSy) / Math.max(1, vh);

      // Once trailing crest of F1 micro-dot wave has scrolled 1:1 off the top of the viewport:
      if (waveScrollUv >= 1.72) {
        heroStage.style.visibility = 'hidden';
        gCanvas.style.visibility = 'hidden';
        heroStage.style.pointerEvents = 'none';
        webglCanvas.style.opacity = '0';
        prevTime = now;
        return;
      }

      heroStage.style.visibility = 'visible';
      heroStage.style.pointerEvents = sy < 12 ? 'auto' : 'none';

      if (!motion.matches && now - prevTime < 1000 / 32) {
        if (!motion.matches) scheduleHero();
        return;
      }
      const dt = Math.min(0.05, (now - prevTime) * 0.001);
      prevTime = now;
      const t = motion.matches ? 0 : now * 0.001;
      const P = activeScene.params;

      if (sceneMorph < 1.0) {
        sceneMorph = Math.min(1.0, sceneMorph + dt * 1.85);
      }
      if (HERO_ENGINE_CONFIG.autoRotate && HERO_SCENES.length > 1 && !isHolding && !autoPreviewActive && sy < 10) {
        sceneTimer += dt;
        if (sceneTimer >= HERO_ENGINE_CONFIG.autoRotateIntervalSec) {
          sceneTimer = 0;
          switchHeroScene(1);
        }
      }

      smoothMX += (targetMX - smoothMX) * 0.10;
      smoothMY += (targetMY - smoothMY) * 0.10;

      for (let i = 0; i < FW * FH; i++) {
        fluidVX[i] *= 0.925;
        fluidVY[i] *= 0.925;
        wakeHeat[i] *= 0.935;
      }

      // =======================================================================
      // 1) MOUSE PRESS & HOLD OR ONE-CLICK QUICK PREVIEW vs 2) 1:1 SCROLL F1 WAVE
      // =======================================================================
      if (sy >= 15 && autoPreviewActive) {
        autoPreviewActive = false;
        autoPreviewClimaxElapsed = 0;
        heroStage.classList.remove('is-holding');
      }
      const holdActiveNow = (isHolding || autoPreviewActive) && sy < 15;
      if (holdActiveNow) {
        const prevPos = holdApproachPos;
        releaseAge = 0.0;
        holdCharge = Math.min(1.0, holdCharge + dt / P.holdDuration);
        const lutPos = sampleHoldCurve(holdCharge);
        const trackAlpha = 1.0 - Math.exp(-dt * 28.0);
        holdApproachPos += (lutPos - holdApproachPos) * trackAlpha;
        if (holdCharge >= 0.996) {
          holdApproachPos = 1.0;
          holdApproachVel = 0.0;
          if (autoPreviewActive) {
            autoPreviewClimaxElapsed += dt;
            if (autoPreviewClimaxElapsed >= 1.65) {
              autoPreviewActive = false;
              autoPreviewClimaxElapsed = 0;
              heroStage.classList.remove('is-holding');
            }
          }
        } else if (dt > 1e-4) {
          holdApproachVel = (holdApproachPos - prevPos) / dt;
        }
      } else {
        if (wasHoldingActive) {
          releaseAge = 0.0;
          holdApproachVel = Math.min(holdApproachVel * 0.45, 0.85);
        }
        releaseAge = Math.min(2.0, releaseAge + dt);
        const releaseRamp = smoothstep(releaseAge / 0.24);
        const omegaRel = 3.25;
        const zetaRel = 1.05;
        const accel = -holdApproachPos * (omegaRel * omegaRel) * releaseRamp - 2.0 * zetaRel * omegaRel * holdApproachVel;
        holdApproachVel += accel * dt;
        holdApproachPos = Math.max(0.0, holdApproachPos + holdApproachVel * dt);
        if (holdApproachPos < 0.0004 && Math.abs(holdApproachVel) < 0.002) {
          holdApproachPos = 0.0;
          holdApproachVel = 0.0;
        }
        holdCharge = invertHoldCurve(holdApproachPos);
        if (holdApproachPos <= 0.015) climaxLatched = false;
      }
      wasHoldingActive = holdActiveNow;
      const holdApproach = holdApproachPos;

      const act1 = Math.max(0.0, Math.min(1.0, sy / enterSy));
      const scrollApproach = sampleHoldCurve(act1);

      if (act1 >= 0.985 && !scrollClimaxWaveFired) {
        scrollClimaxWaveFired = true;
        impactRings.push({ r: 3, speed: 620, amp: 1.0, width: 52 });
      } else if (act1 < 0.72) {
        scrollClimaxWaveFired = false;
      }

      const approach = Math.max(holdApproach, scrollApproach);
      const holdInContact = holdActiveNow && holdCharge >= 0.996;
      const scrollInContact = act1 >= 0.992;
      const inContact = holdInContact || scrollInContact;

      if (holdInContact && !hasTriggeredWave) {
        hasTriggeredWave = true;
        climaxLatched = true;
        contactDuration = 0;
        impactRings.push({ r: 3, speed: 560, amp: 1.0, width: 52 });
        holdZoomVel = Math.min(holdZoomVel, -(holdZoom - P.restScale) * 2.2);
      } else if (!holdInContact && holdApproach < 0.80) {
        hasTriggeredWave = false;
      }
      if (inContact) {
        contactDuration += dt;
        contactEnv += (1.0 - contactEnv) * (1.0 - Math.exp(-dt * 6.5));
      } else {
        contactDuration = Math.max(0, contactDuration - dt * 2.2);
        contactEnv *= Math.exp(-dt * 5.2);
        if (contactEnv < 0.002) contactEnv = 0;
      }

      const flowSpeed = 2.5 + 4.3 * Math.max(holdApproach, act1) + 6.2 * contactEnv;
      metabPhase = (metabPhase + dt * flowSpeed) % 100000;
      lyricPhase = (lyricPhase + dt * (13.0 * contactEnv)) % 100000;

      const targetHoldZoom = (!climaxLatched && sy < 15)
        ? (P.restScale + (P.peakZoom - P.restScale) * holdApproach)
        : P.restScale;
      holdZoomVel += ((targetHoldZoom - holdZoom) * (climaxLatched ? 42.0 : 48.0) - holdZoomVel * (climaxLatched ? 13.5 : 13.0)) * dt;
      holdZoom = Math.max(P.restScale * 0.95, holdZoom + holdZoomVel * dt);
      if (Math.abs(targetHoldZoom - holdZoom) < 0.0008 && Math.abs(holdZoomVel) < 0.005) {
        holdZoom = targetHoldZoom;
        holdZoomVel = 0.0;
      }

      const scrollZoomAct1 = P.restScale + (Math.min(2.18, P.peakZoom) - P.restScale) * scrollApproach;
      const effScale = Math.max(holdZoom, scrollZoomAct1);
      const targetZoomY = P.zoomTargetY;
      heroDimVeil.style.opacity = '0';

      const maxDiag = Math.hypot(vw, vh);
      for (let i = impactRings.length - 1; i >= 0; i--) {
        impactRings[i].r += impactRings[i].speed * dt;
        if (impactRings[i].r > maxDiag * 0.98) impactRings.splice(i, 1);
      }

      // Quiet Gallery Colophon Live Response
      const isEngaged = holdActiveNow || inContact || approach > 0.04;
      if (heroColophonBtn) heroColophonBtn.classList.toggle('is-live', isEngaged);

      const scrollTextFade = Math.max(0, 1.0 - act1 * 1.65);
      const zoomFade = Math.max(0.16, 1.0 - Math.max(0, holdZoom - P.restScale) * 0.72);
      const uiAlpha = Math.min(scrollTextFade, zoomFade);
      heroAnchor.style.opacity = uiAlpha.toFixed(3);
      heroCaptionBr.style.opacity = scrollTextFade.toFixed(3);
      heroCaptionBr.style.pointerEvents = scrollTextFade > 0.25 ? 'auto' : 'none';

      gctx.fillStyle = '#F3F1EC';
      gctx.fillRect(0, 0, vw, vh);

      const zoomBlend = Math.min(1.0, Math.max(0, (effScale - P.restScale) / Math.max(0.01, P.peakZoom - P.restScale)));
      const centerBlend = Math.max(zoomBlend, scrollApproach);
      const baseW = Math.max(vw * 1.03, vh * 1.70) * effScale;
      const baseH = baseW * (768 / 1376);

      const sharedBreathY = Math.sin(t * 1.65) * (waveScrollUv > 0.02 ? 0 : 2.2) * contactEnv;
      const rawFocalX = vw * (P.restPosX + (P.zoomTargetX - P.restPosX) * centerBlend);
      const rawFocalY = vh * (P.restPosY + (targetZoomY - P.restPosY) * centerBlend) + sharedBreathY;
      const nexusCol = Math.round(rawFocalX / CW);
      const liveNexusRow = Math.round(rawFocalY / CH);

      const gridFocalX = nexusCol * CW + CW * 0.5;
      const gridFocalY = liveNexusRow * CH + CH * 0.5;
      const focalX = rawFocalX + (gridFocalX - rawFocalX) * contactEnv;
      const focalY = rawFocalY + (gridFocalY - rawFocalY) * contactEnv;

      const rawMidU = (L_TIP_U + R_TIP_U) * 0.5;
      const rawMidV = (L_TIP_V + R_TIP_V) * 0.5;
      const originX = focalX - rawMidU * baseW;
      const originY = focalY - rawMidV * baseH;

      const rawLX = originX + L_TIP_U * baseW, rawLY = originY + L_TIP_V * baseH;
      const rawRX = originX + R_TIP_U * baseW, rawRY = originY + R_TIP_V * baseH;

      const parallaxScale = 1.0 - approach * 0.88;
      const pxNorm = (smoothMX - 0.5), pyNorm = (smoothMY - 0.5);
      const breathL = Math.sin(t * 1.35) * 2.6 * (1 - approach);
      const breathR = Math.cos(t * 1.35 + 0.6) * 3.0 * (1 - approach);

      const restSepX = Math.max(28, vw * 0.023) * effScale;
      const restSepY = Math.max(14, vh * 0.015) * effScale;

      const idleShiftLX = -restSepX - pxNorm * 16 * parallaxScale;
      const idleShiftLY = restSepY - pyNorm * 10 * parallaxScale + breathL;
      const idleShiftRX = restSepX - pxNorm * 30 * parallaxScale;
      const idleShiftRY = -restSepY - pyNorm * 18 * parallaxScale + breathR;

      const contactShiftLX = (focalX - CW * 0.95) - rawLX;
      const contactShiftLY = focalY - rawLY;
      const contactShiftRX = (focalX + CW * 0.95) - rawRX;
      const contactShiftRY = focalY - rawRY;

      const shiftLX = idleShiftLX + (contactShiftLX - idleShiftLX) * approach;
      const shiftLY = idleShiftLY + (contactShiftLY - idleShiftLY) * approach;
      const shiftRX = idleShiftRX + (contactShiftRX - idleShiftRX) * approach;
      const shiftRY = idleShiftRY + (contactShiftRY - idleShiftRY) * approach;

      const tipLX = rawLX + shiftLX, tipLY = rawLY + shiftLY;
      const tipRX = rawRX + shiftRX, tipRY = rawRY + shiftRY;
      const gapMidX = (tipLX + tipRX) * 0.5, gapMidY = (tipLY + tipRY) * 0.5;

      gctx.font = '600 7.6px "JetBrains Mono", monospace';
      gctx.textAlign = 'center';
      gctx.textBaseline = 'middle';

      const streamLen = FRAME_STREAM.length;
      const minVisibleUvY = (waveScrollUv - 0.34) - 0.17 - 0.18;
      const maxVisibleRow = waveScrollUv > 0.05
        ? Math.max(0, Math.min(rows, Math.ceil((1.0 - minVisibleUvY) * vh / CH) + 2))
        : rows;

      if (activeScene.kind === 'hands' && handsReady) {
        const idleTick = Math.floor(t * 3.2);
        const slowFlowTick = Math.floor(metabPhase);
        const lyricFlowTick = Math.floor(lyricPhase);
        const morphEdge = sceneMorph < 0.999 ? (sceneMorphDir > 0 ? sceneMorph : 1.0 - sceneMorph) : -1;

        for (let r = 0; r < maxVisibleRow; r++) {
          const py = r * CH + CH * 0.5;

          for (let c = 0; c < cols; c++) {
            if (contactEnv > 0.35 && c === nexusCol && r === liveNexusRow) continue;
            const px = c * CW + CW * 0.5;

            let morphAlpha = 1.0;
            let morphSpark = false;
            if (morphEdge >= 0) {
              const uNorm = px / Math.max(1, vw);
              const dMorph = sceneMorphDir > 0 ? (morphEdge - uNorm) : (uNorm - morphEdge);
              if (dMorph < -0.06) continue;
              if (dMorph < 0.08) {
                morphAlpha = Math.max(0.15, (dMorph + 0.06) / 0.14);
                morphSpark = Math.abs(dMorph) < 0.025;
              }
            }

            let anchorFade = 1.0;
            if (uiAlpha > 0.05 && px < 500 && py > vh - 345) {
              const nx = Math.max(0, (px - 44) / 456);
              const ny = Math.max(0, ((vh - 50) - py) / 295);
              const ellipDist = Math.hypot(nx, ny);
              if (ellipDist < 1.0) {
                anchorFade = 1.0 - (1.0 - Math.pow(ellipDist, 2.8)) * uiAlpha;
              }
            }
            if (anchorFade < 0.06) continue;

            const fx = Math.min(FW - 1, Math.max(0, (px / vw * FW) | 0));
            const fy = Math.min(FH - 1, Math.max(0, (py / vh * FH) | 0));
            const fIdx = fy * FW + fx;
            let dispX = fluidVX[fIdx] * 1.65;
            let dispY = fluidVY[fIdx] * 1.65;
            const heat = wakeHeat[fIdx];

            const cellJit = pseudo(c * 13.7 + r * 29.3);
            const distToGap = Math.hypot(px - gapMidX, py - gapMidY);
            const ang = Math.atan2(py - gapMidY, px - gapMidX);
            let waveCompression = 0;
            let waveEmerald = 0;

            for (let k = 0; k < impactRings.length; k++) {
              const rg = impactRings[k];
              if (rg.r <= 0) continue;
              const diff = distToGap - rg.r;
              if (Math.abs(diff) < rg.width) {
                const env = Math.cos((diff / rg.width) * Math.PI * 0.5) * rg.amp * Math.exp(-rg.r / (vw * 0.82));
                waveCompression += env * 0.42;
                waveEmerald = Math.max(waveEmerald, env);
                dispX += Math.cos(ang) * env * 11.0;
                dispY += Math.sin(ang) * env * 11.0;
              }
            }

            if (contactEnv > 0.01) {
              const sustainEnv = contactEnv * Math.min(1.0, (contactDuration + Math.max(0, waveScrollUv) * 0.8 + 0.35) * 2.0) * Math.exp(-distToGap / (vw * 0.68));
              const dirSign = px < gapMidX ? 1 : -1;
              const tide = Math.sin(distToGap * P.tideWavelengthK - t * P.tideOmega * dirSign);
              waveCompression += tide * 0.28 * sustainEnv;
              dispX += Math.cos(ang) * tide * 2.4 * sustainEnv;
              dispY += Math.sin(ang) * tide * 2.4 * sustainEnv;
            }

            if (contactEnv < 0.95 && (holdApproach > 0.02 || act1 > 0.05)) {
              const chg = Math.max(holdApproach, act1) * (1.0 - contactEnv);
              const preWave = Math.sin(t * 9.5 - distToGap * 0.045) * chg * Math.exp(-distToGap / ((90 + chg * 140) * effScale));
              waveCompression += preWave * 0.18;
            }

            const samplePX = px - dispX;
            const samplePY = py - dispY;

            let bIdx = sampleHandBuffer((samplePX - shiftLX - originX) / baseW, (samplePY - shiftLY - originY) / baseH, 0);
            let handSide = 0;
            if (bIdx === null) {
              bIdx = sampleHandBuffer((samplePX - shiftRX - originX) / baseW, (samplePY - shiftRY - originY) / baseH, 1);
              handSide = 1;
            }
            if (bIdx === null) continue;

            const L = lumBuf[bIdx];
            const E = edgeBuf[bIdx];
            const shadowWeight = 1.0 - Math.pow(Math.max(0, (L - 0.07) / 0.93), 0.78);
            let ink = Math.min(1.0, shadowWeight * 0.88 + E * (0.34 + shadowWeight * 0.36) + waveCompression);
            ink = Math.max(0.13, ink) * anchorFade * morphAlpha;
            if (ink < 0.10) continue;

            const nearTip = Math.exp(-distToGap / (165 * effScale));
            const metabRate = 0.085 + Math.max(holdApproach, act1) * nearTip * 0.36 + contactEnv * (0.215 + nearTip * 0.06);
            const isMetab = cellJit < metabRate;
            const dynIdx = isMetab ? ((c + r + slowFlowTick + (cellJit * 10 | 0)) % SYNTAX_CHARS.length) : -1;

            const lyricIdx = ((handSide === 0 ? c : (cols - c)) + r * 13 + lyricFlowTick) % streamLen;
            let lyricCh = FRAME_STREAM[lyricIdx];
            if (lyricCh === ' ') lyricCh = SYNTAX_CHARS[(c + r) % SYNTAX_CHARS.length];

            let ch;
            if (heat > 0.30 || morphSpark) {
              ch = SYNTAX_CHARS[(c + r + slowFlowTick) % SYNTAX_CHARS.length];
            } else if (ink > 0.76) {
              ch = ((c + r) % 4 === 0) ? lyricCh : HEAVY_GLYPHS[(c * 3 + r + (isMetab ? (idleTick % 2) : 0)) % HEAVY_GLYPHS.length];
            } else if (ink > 0.48) {
              ch = dynIdx >= 0 ? SYNTAX_CHARS[dynIdx] : (((c + r) % 2 === 0) ? lyricCh : SYNTAX_CHARS[(c + r * 5) % SYNTAX_CHARS.length]);
            } else if (ink > 0.26) {
              ch = dynIdx >= 0 ? LIGHT_TICKS[dynIdx % LIGHT_TICKS.length] : (((c + r) % 3 === 0) ? lyricCh : LIGHT_TICKS[(c + r) % LIGHT_TICKS.length]);
            } else {
              if (((c + r + (cellJit > 0.92 ? idleTick : 0)) % 2) !== 0) continue;
              ch = LIGHT_TICKS[3 + ((c + r) % 2)];
            }

            if (
              morphSpark ||
              (heat > 0.30 && E > 0.20) ||
              (waveEmerald > 0.42 && ((c + r) % 2 === 0))
            ) {
              gctx.fillStyle = `rgba(${HERO_ENGINE_CONFIG.accentDeepRgb}, 0.92)`;
            } else if (ink > 0.74) {
              gctx.fillStyle = `rgba(15, 16, 19, ${(0.82 + (ink - 0.74) * 0.62).toFixed(2)})`;
            } else if (ink > 0.45) {
              gctx.fillStyle = `rgba(22, 24, 28, ${(0.48 + (ink - 0.45) * 1.1).toFixed(2)})`;
            } else if (ink > 0.25) {
              gctx.fillStyle = `rgba(58, 56, 51, ${(0.28 + (ink - 0.25) * 0.95).toFixed(2)})`;
            } else {
              gctx.fillStyle = 'rgba(98, 95, 88, 0.26)';
            }

            gctx.fillText(ch, px, py);
          }
        }
      } else if (activeScene.kind === 'monolith' && oasisReady) {
        // Scene 02: Pure-Glyph OASIS Brutalist Megascaffold
        const idleTick = Math.floor(t * 3.0);
        const slowFlowTick = Math.floor(metabPhase);
        const lyricFlowTick = Math.floor(lyricPhase);
        const morphEdge = sceneMorph < 0.999 ? (sceneMorphDir > 0 ? sceneMorph : 1.0 - sceneMorph) : -1;

        const mBaseW = Math.max(vw * 1.02, vh * 1.62) * effScale;
        const mBaseH = mBaseW * (OH / OW);
        const mCenterX = vw * (0.50 - pxNorm * 0.022 * parallaxScale);
        const mCenterY = vh * (0.50 + (0.14 * approach) - pyNorm * 0.018 * parallaxScale);
        const mOriginX = mCenterX - mBaseW * 0.5;
        const mOriginY = mCenterY - mBaseH * 0.5;
        const spireX = gridFocalX;
        const spireY = gridFocalY;

        for (let r = 0; r < maxVisibleRow; r++) {
          const py = r * CH + CH * 0.5;
          for (let c = 0; c < cols; c++) {
            if (contactEnv > 0.35 && c === nexusCol && r === liveNexusRow) continue;
            const px = c * CW + CW * 0.5;

            let morphAlpha = 1.0;
            let morphSpark = false;
            if (morphEdge >= 0) {
              const uNorm = px / Math.max(1, vw);
              const dMorph = sceneMorphDir > 0 ? (morphEdge - uNorm) : (uNorm - morphEdge);
              if (dMorph < -0.06) continue;
              if (dMorph < 0.08) {
                morphAlpha = Math.max(0.15, (dMorph + 0.06) / 0.14);
                morphSpark = Math.abs(dMorph) < 0.025;
              }
            }

            // Protect bare bottom-left statement & bare bottom-right code lines on Warm Paper
            let clearFade = 1.0;
            if (uiAlpha > 0.05 && px < 530 && py > vh - 340) {
              const nx = Math.max(0, (px - 44) / 486);
              const ny = Math.max(0, ((vh - 46) - py) / 294);
              const d = Math.hypot(nx, ny);
              if (d < 1.0) clearFade = Math.min(clearFade, 1.0 - (1.0 - Math.pow(d, 2.4)) * uiAlpha);
            }
            if (scrollTextFade > 0.05 && px > vw - 390 && py > vh - 165) {
              const nx = Math.max(0, ((vw - 38) - px) / 352);
              const ny = Math.max(0, ((vh - 38) - py) / 127);
              const d = Math.hypot(nx, ny);
              if (d < 1.0) clearFade = Math.min(clearFade, 1.0 - (1.0 - Math.pow(d, 2.3)) * scrollTextFade);
            }
            if (clearFade < 0.06) continue;

            const fx = Math.min(FW - 1, Math.max(0, (px / vw * FW) | 0));
            const fy = Math.min(FH - 1, Math.max(0, (py / vh * FH) | 0));
            const fIdx = fy * FW + fx;
            let dispX = fluidVX[fIdx] * 1.5;
            let dispY = fluidVY[fIdx] * 1.5;
            const heat = wakeHeat[fIdx];

            const distToApex = Math.hypot(px - spireX, py - spireY);
            const ang = Math.atan2(py - spireY, px - spireX);
            let waveCompression = 0;
            let waveEmerald = 0;

            for (let k = 0; k < impactRings.length; k++) {
              const rg = impactRings[k];
              if (rg.r <= 0) continue;
              const diff = distToApex - rg.r;
              if (Math.abs(diff) < rg.width) {
                const env = Math.cos((diff / rg.width) * Math.PI * 0.5) * rg.amp * Math.exp(-rg.r / (vw * 0.85));
                waveCompression += env * 0.36;
                waveEmerald = Math.max(waveEmerald, env);
                dispX += Math.cos(ang) * env * 9.0;
                dispY += Math.sin(ang) * env * 9.0;
              }
            }

            if (contactEnv > 0.01) {
              const rise = Math.sin(py * P.tideWavelengthK + t * P.tideOmega) * 0.24 * contactEnv;
              waveCompression += rise;
            }

            const u = (px - dispX - mOriginX) / mBaseW;
            const v = (py - dispY - mOriginY) / mBaseH;
            if (u <= 0.002 || u >= 0.998 || v <= 0.002 || v >= 0.998) continue;

            const ix = (u * OW) | 0;
            const iy = (v * OH) | 0;
            const oIdx = iy * OW + ix;
            const L = oasisLumBuf[oIdx];
            const E = oasisEdgeBuf[oIdx];
            // Keep sky shaft crisp warm paper; render brutalist concrete in structured monochrome ink
            if (L > 0.72 && E < 0.14) continue;

            const shadowWeight = Math.max(0, 1.0 - L * 1.18);
            let ink = Math.min(1.0, shadowWeight * 0.78 + E * 0.52 + waveCompression);
            ink = ink * clearFade * morphAlpha;
            if (ink < 0.11) continue;

            const cellJit = pseudo(c * 17.3 + r * 31.1);
            const isMetab = cellJit < (0.06 + approach * 0.14 + contactEnv * 0.18);
            const lyricCh = FRAME_STREAM[(c + r * 11 + lyricFlowTick) % streamLen];

            let ch;
            if (heat > 0.28 || morphSpark) {
              ch = SYNTAX_CHARS[(c + r + slowFlowTick) % SYNTAX_CHARS.length];
            } else if (ink > 0.72) {
              ch = ((c + r) % 5 === 0) ? (lyricCh === ' ' ? '#' : lyricCh) : HEAVY_GLYPHS[(c * 2 + r + (isMetab ? idleTick : 0)) % HEAVY_GLYPHS.length];
            } else if (ink > 0.42) {
              ch = SYNTAX_CHARS[(c + r * 3 + (isMetab ? slowFlowTick : 0)) % SYNTAX_CHARS.length];
            } else {
              if (((c + r) % 2) !== 0 && E < 0.24) continue;
              ch = LIGHT_TICKS[(c + r) % LIGHT_TICKS.length];
            }

            if (
              morphSpark ||
              (heat > 0.28 && E > 0.18) ||
              (waveEmerald > 0.42 && ((c + r) % 2 === 0))
            ) {
              gctx.fillStyle = `rgba(${HERO_ENGINE_CONFIG.accentDeepRgb}, 0.92)`;
            } else if (ink > 0.70) {
              gctx.fillStyle = `rgba(15, 16, 19, ${(0.76 + (ink - 0.70) * 0.65).toFixed(2)})`;
            } else if (ink > 0.40) {
              gctx.fillStyle = `rgba(24, 26, 30, ${(0.40 + (ink - 0.40) * 1.05).toFixed(2)})`;
            } else {
              gctx.fillStyle = 'rgba(72, 70, 64, 0.28)';
            }

            gctx.fillText(ch, px, py);
          }
        }
      } else if (activeScene.kind === 'torus') {
        // Scene 03: Pure Procedural 3D Mathematical Torus Manifold
        rasterizeTorusField(t, approach, pxNorm * parallaxScale, pyNorm * parallaxScale);
        const idleTick = Math.floor(t * 3.2);
        const slowFlowTick = Math.floor(metabPhase);
        const lyricFlowTick = Math.floor(lyricPhase);
        const morphEdge = sceneMorph < 0.999 ? sceneMorph : -1;

        const tScale = Math.min(vw * 0.92, vh * 1.48) * effScale;
        const tBaseW = tScale;
        const tBaseH = tBaseW * (TH / TW);
        const tOriginX = vw * P.restPosX - tBaseW * 0.5;
        const tOriginY = vh * P.restPosY - tBaseH * 0.5;

        for (let r = 0; r < maxVisibleRow; r++) {
          const py = r * CH + CH * 0.5;
          for (let c = 0; c < cols; c++) {
            if (contactEnv > 0.35 && c === nexusCol && r === liveNexusRow) continue;
            const px = c * CW + CW * 0.5;

            let morphAlpha = 1.0;
            let morphSpark = false;
            if (morphEdge >= 0) {
              const uNorm = px / Math.max(1, vw);
              const dMorph = morphEdge - uNorm;
              if (dMorph < -0.06) continue;
              if (dMorph < 0.08) {
                morphAlpha = Math.max(0.15, (dMorph + 0.06) / 0.14);
                morphSpark = Math.abs(dMorph) < 0.025;
              }
            }

            let clearFade = 1.0;
            if (uiAlpha > 0.05 && px < 500 && py > vh - 330) {
              const nx = Math.max(0, (px - 44) / 456);
              const ny = Math.max(0, ((vh - 46) - py) / 284);
              const d = Math.hypot(nx, ny);
              if (d < 1.0) clearFade = Math.min(clearFade, 1.0 - (1.0 - Math.pow(d, 2.4)) * uiAlpha);
            }
            if (scrollTextFade > 0.05 && px > vw - 330 && py > vh - 135) {
              const nx = Math.max(0, ((vw - 38) - px) / 292);
              const ny = Math.max(0, ((vh - 38) - py) / 97);
              const d = Math.hypot(nx, ny);
              if (d < 1.0) clearFade = Math.min(clearFade, 1.0 - (1.0 - Math.pow(d, 2.3)) * scrollTextFade);
            }
            if (clearFade < 0.06) continue;

            const fx = Math.min(FW - 1, Math.max(0, (px / vw * FW) | 0));
            const fy = Math.min(FH - 1, Math.max(0, (py / vh * FH) | 0));
            const fIdx = fy * FW + fx;
            let dispX = fluidVX[fIdx] * 1.55;
            let dispY = fluidVY[fIdx] * 1.55;
            const heat = wakeHeat[fIdx];

            const distToCenter = Math.hypot(px - gridFocalX, py - gridFocalY);
            const ang = Math.atan2(py - gridFocalY, px - gridFocalX);
            let waveCompression = 0;
            let waveEmerald = 0;

            for (let k = 0; k < impactRings.length; k++) {
              const rg = impactRings[k];
              if (rg.r <= 0) continue;
              const diff = distToCenter - rg.r;
              if (Math.abs(diff) < rg.width) {
                const env = Math.cos((diff / rg.width) * Math.PI * 0.5) * rg.amp * Math.exp(-rg.r / (vw * 0.82));
                waveCompression += env * 0.40;
                waveEmerald = Math.max(waveEmerald, env);
                dispX += Math.cos(ang) * env * 10.0;
                dispY += Math.sin(ang) * env * 10.0;
              }
            }

            if (contactEnv > 0.01) {
              waveCompression += Math.sin(distToCenter * P.tideWavelengthK - t * P.tideOmega) * 0.26 * contactEnv;
            }

            const u = (px - dispX - tOriginX) / tBaseW;
            const v = (py - dispY - tOriginY) / tBaseH;
            if (u <= 0.002 || u >= 0.998 || v <= 0.002 || v >= 0.998) continue;

            const ix = (u * TW) | 0;
            const iy = (v * TH) | 0;
            const tIdx = iy * TW + ix;
            if (torusZBuf[tIdx] < -1e5) continue;

            const L = torusLumBuf[tIdx];
            const E = torusEdgeBuf[tIdx];
            const shadowWeight = 1.0 - Math.pow(L, 0.85);
            let ink = Math.min(1.0, shadowWeight * 0.85 + E * 0.42 + waveCompression);
            ink = Math.max(0.14, ink) * clearFade * morphAlpha;
            if (ink < 0.11) continue;

            const cellJit = pseudo(c * 19.1 + r * 23.7);
            const isMetab = cellJit < (0.08 + approach * 0.22 + contactEnv * 0.20);
            const lyricCh = FRAME_STREAM[(c + r * 9 + lyricFlowTick) % streamLen];

            let ch;
            if (heat > 0.28 || morphSpark) {
              ch = SYNTAX_CHARS[(c + r + slowFlowTick) % SYNTAX_CHARS.length];
            } else if (ink > 0.72) {
              ch = ((c + r) % 4 === 0) ? (lyricCh === ' ' ? '#' : lyricCh) : HEAVY_GLYPHS[(c * 3 + r + (isMetab ? idleTick : 0)) % HEAVY_GLYPHS.length];
            } else if (ink > 0.42) {
              ch = SYNTAX_CHARS[(c + r * 5 + (isMetab ? slowFlowTick : 0)) % SYNTAX_CHARS.length];
            } else {
              ch = LIGHT_TICKS[(c + r) % LIGHT_TICKS.length];
            }

            if (
              morphSpark ||
              (heat > 0.28 && E > 0.16) ||
              (waveEmerald > 0.42 && ((c + r) % 2 === 0))
            ) {
              gctx.fillStyle = `rgba(${HERO_ENGINE_CONFIG.accentDeepRgb}, 0.92)`;
            } else if (ink > 0.72) {
              gctx.fillStyle = `rgba(15, 16, 19, ${(0.80 + (ink - 0.72) * 0.65).toFixed(2)})`;
            } else if (ink > 0.42) {
              gctx.fillStyle = `rgba(22, 24, 28, ${(0.44 + (ink - 0.42) * 1.1).toFixed(2)})`;
            } else {
              gctx.fillStyle = 'rgba(72, 70, 64, 0.28)';
            }

            gctx.fillText(ch, px, py);
          }
        }
      }

      if (contactEnv > 0.02) {
        const breathAlpha = contactEnv * (0.32 + 0.68 * (0.5 + 0.5 * Math.cos((t / P.cursorBreathSec) * Math.PI * 2)));
        if (breathAlpha > 0.02) {
          const bw = 5.0, bh = 8.0;
          gctx.save();
          gctx.fillStyle = `rgba(${HERO_ENGINE_CONFIG.accentRgb}, ${breathAlpha.toFixed(2)})`;
          gctx.shadowColor = `rgba(${HERO_ENGINE_CONFIG.accentRgb}, ${(breathAlpha * 0.85).toFixed(2)})`;
          gctx.shadowBlur = 10;
          gctx.fillRect(gridFocalX - bw * 0.5, gridFocalY - bh * 0.5, bw, bh);
          gctx.restore();
        }
      }

      if (waveScrollUv > -0.02 && heroWaveGL) {
        const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
        heroStage.style.background = 'transparent';
        heroStage.style.opacity = '1';
        gCanvas.style.visibility = 'hidden';
        webglCanvas.style.opacity = '1';
        heroWaveGL.render({
          width: vw,
          height: vh,
          dpr,
          time: t,
          prog: waveScrollUv,
          isBoundary: 0.0,
          colorA: [0.9529, 0.9451, 0.9216],
          colorB: [0.0863, 0.0902, 0.1020],
          seed: 1.0,
          sourceCanvas: gCanvas
        });
      } else {
        heroStage.style.background = 'var(--paper)';
        gCanvas.style.visibility = 'visible';
        webglCanvas.style.opacity = '0';
        heroStage.style.opacity = heroWaveGL ? '1' : (1.0 - smoothstep(Math.max(0, Math.min(1, waveScrollUv)))).toFixed(3);
      }

      if (!motion.matches) scheduleHero();
    }
    function scheduleHero() {
      if (heroFrame || scope.signal.aborted || document.hidden) return;
      heroFrame = scope.frame(now => {
        heroFrame = 0;
        renderHeroStage(now);
      });
    }
    function redrawStill() { scheduleHero(); }
    scope.listen(window, 'scroll', scheduleHero, { passive: true });
    scope.listen(window, 'resize', scheduleHero);
    scope.listen(motion, 'change', scheduleHero);
    scope.listen(document, 'visibilitychange', scheduleHero);
    scheduleHero();
    return () => {
      scope.dispose();
      srcImg.onload = srcImg.onerror = oasisImg.onload = oasisImg.onerror = null;
      heroWaveGL?.dispose();
    }
}
