// Ported from fo9c/fo9c.me @ d2c06fd.

export function mount(scope) {
// =========================================================================
// fo9c Lab — Electronic Pixel-Wave Optical Engine (5 Distinct Archetypes)
// Faithfully engineered for crisp ~4.5px square micro-LED mosaic tiles,
// dramatic red/green/blue chromatic lens tearing on UI typography,
// Bayer 4x4 ordered pixel spray, and ocean-wave border crash splash.
//
// 5 Distinct Interactive Styles:
//   01. Crashing Border Card      — Check-in / Pro card (exact ocean-crash border splash + crisp pill CTA on top)
//   02. Hardware Action Bar       — Wide horizontal tactile bar with colliding dual-edge & hover-crest pixel waves
//   03. Day & Night Rocker Switch — Polarity-inverting radial pixel tsunami flipping Dark <-> Light
//   04. AI Thinking Wave Console  — Continuous cursor-reactive crashing pixel ocean + click shockwave refraction
//   05. Circular Audio Deck       — Polar circular bezel pixel crash + click-anywhere off-center splash
// =========================================================================

type SpectrumKey = 'sunset' | 'classic' | 'cyan' | 'orchid' | 'acid';
type ArchetypeId = 'card' | 'bar' | 'switch' | 'console' | 'disc';

interface SpectrumDef {
  label: string;
  // Core colors [0..1] RGB: [deepTrail, midCrimson, hotAmber, foamWhite, accentEdge]
  deep: [number, number, number];
  mid: [number, number, number];
  hot: [number, number, number];
  foam: [number, number, number];
  edge: [number, number, number];
}

const SPECTRUMS: Record<SpectrumKey, SpectrumDef> = {
  // Exact screenshot fiery sunset-crimson-amber-cream palette
  sunset: {
    label: 'Sunset Fire',
    deep: [0.68, 0.11, 0.18],
    mid: [0.94, 0.22, 0.34],
    hot: [1.00, 0.56, 0.18],
    foam: [1.00, 0.91, 0.82],
    edge: [0.98, 0.68, 0.44]
  },
  classic: {
    label: 'Prism Amber',
    deep: [0.36, 0.22, 0.88],
    mid: [0.88, 0.28, 0.62],
    hot: [1.00, 0.68, 0.24],
    foam: [0.98, 0.96, 1.00],
    edge: [0.56, 0.84, 1.00]
  },
  cyan: {
    label: 'Electric Cyan',
    deep: [0.08, 0.26, 0.78],
    mid: [0.10, 0.66, 0.94],
    hot: [0.32, 0.96, 0.88],
    foam: [0.92, 1.00, 0.99],
    edge: [0.60, 0.88, 1.00]
  },
  orchid: {
    label: 'Ultraviolet',
    deep: [0.34, 0.10, 0.72],
    mid: [0.78, 0.22, 0.88],
    hot: [1.00, 0.46, 0.76],
    foam: [1.00, 0.92, 0.98],
    edge: [0.84, 0.64, 1.00]
  },
  acid: {
    label: 'Phosphor Lime',
    deep: [0.08, 0.44, 0.22],
    mid: [0.18, 0.82, 0.40],
    hot: [0.78, 0.98, 0.26],
    foam: [0.96, 1.00, 0.86],
    edge: [0.54, 0.96, 0.64]
  }
};

interface StudioState {
  spectrum: SpectrumKey;
  pixelSize: number; // 3.0 .. 7.0 px (default 4.6px matching screenshot)
  speed: number;     // 0.5 .. 1.8
  autoLoop: boolean;
  sound: boolean;
}

// =========================================================================
// OPTIONAL SUBTLE TACTILE WEB AUDIO FEEDBACK
// =========================================================================
function createWaveAudio() {
  let ctx: AudioContext | null = null;
  scope.disposers.push(() => { if (ctx && ctx.state !== 'closed') void ctx.close(); });
  let enabled = true;

  function ensure(): AudioContext | null {
    if (!enabled) return null;
    try {
      const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (!AC) return null;
      if (!ctx) ctx = new AC();
      if (ctx.state === 'suspended') ctx.resume().catch(() => {});
      return ctx;
    } catch {
      return null;
    }
  }

  return {
    get enabled() { return enabled; },
    setEnabled(v: boolean) { enabled = v; },
    splash(pitchScale = 1.0) {
      const ac = ensure();
      if (!ac) return;
      const t0 = ac.currentTime;
      // Soft filtered noise burst + harmonic shimmer mimicking wave wash
      const o1 = ac.createOscillator();
      const g1 = ac.createGain();
      o1.type = 'triangle';
      o1.frequency.setValueAtTime(190 * pitchScale, t0);
      o1.frequency.exponentialRampToValueAtTime(640 * pitchScale, t0 + 0.28);
      g1.gain.setValueAtTime(0.0001, t0);
      g1.gain.linearRampToValueAtTime(0.025, t0 + 0.03);
      g1.gain.exponentialRampToValueAtTime(0.0004, t0 + 0.45);
      o1.connect(g1);
      g1.connect(ac.destination);
      o1.start(t0);
      o1.stop(t0 + 0.48);

      const o2 = ac.createOscillator();
      const g2 = ac.createGain();
      o2.type = 'sine';
      o2.frequency.setValueAtTime(480 * pitchScale, t0 + 0.05);
      o2.frequency.exponentialRampToValueAtTime(920 * pitchScale, t0 + 0.55);
      g2.gain.setValueAtTime(0.0001, t0 + 0.05);
      g2.gain.linearRampToValueAtTime(0.016, t0 + 0.12);
      g2.gain.exponentialRampToValueAtTime(0.0004, t0 + 0.72);
      o2.connect(g2);
      g2.connect(ac.destination);
      o2.start(t0 + 0.05);
      o2.stop(t0 + 0.75);
    },
    click() {
      const ac = ensure();
      if (!ac) return;
      const t0 = ac.currentTime;
      const o = ac.createOscillator();
      const g = ac.createGain();
      o.type = 'sine';
      o.frequency.setValueAtTime(720, t0);
      g.gain.setValueAtTime(0.018, t0);
      g.gain.exponentialRampToValueAtTime(0.0004, t0 + 0.032);
      o.connect(g);
      g.connect(ac.destination);
      o.start(t0);
      o.stop(t0 + 0.036);
    }
  };
}

// =========================================================================
// SHARED WEBGL PIXEL-WAVE SHADER
// Supports 5 distinct wave topologies (uMode):
//   0 = Pill-Origin Ocean Crash Wave (rises from bottom pill, splashes hard on top/side rounded borders)
//   1 = Horizontal Colliding Dual-Crest Wave (sweeps across wide hardware action bar)
//   2 = Knob-Origin Radial Polarity Tsunami (expands from rocker knob, flips Dark <-> Light)
//   3 = Continuous Multi-Crest Ocean Console (living ambient border-crashing pixel waves + pointer reef + click burst)
//   4 = Circular Polar Bezel Crash Wave (concentric waves crashing symmetrically against a circular disc edge)
// =========================================================================
const VERT_SRC = `
attribute vec2 aPos;
void main() {
  gl_Position = vec4(aPos, 0.0, 1.0);
}
`;

const FRAG_SRC = `
precision highp float;

uniform sampler2D uPrev;
uniform sampler2D uNext;

uniform vec2 uSize;      // Logical CSS width, height
uniform float uDpr;      // Device pixel ratio
uniform float uRadius;   // Corner radius in CSS px (or width*0.5 for circle)
uniform float uPitch;    // Crisp square pixel cell pitch (3.0..7.0 px)
uniform float uMode;     // 0=card, 1=bar, 2=switch, 3=console, 4=disc

uniform float uActive;   // 1.0 during wave, 0.0 when settled (console stays 1.0)
uniform float uTime;     // Local animation time (s)
uniform float uClock;    // Continuous ambient time (s)
uniform float uProgress; // Normalized wave progress 0..1
uniform vec2 uOrigin;    // Wave origin in CSS px
uniform float uHalfW;    // Pill straight half-width (for mode 0)
uniform vec2 uPointer;   // Pointer in CSS px (for interactive hover/reef)
uniform float uHover;    // 0..1 hover energy
uniform float uSeed;

// 5-stop fiery / electronic spectrum
uniform vec3 uColDeep;
uniform vec3 uColMid;
uniform vec3 uColHot;
uniform vec3 uColFoam;
uniform vec3 uColEdge;

// Crisp 4x4 Bayer ordered dithering threshold (produces authentic checkerboard & stepped pixel spray!)
float bayer4(vec2 cell) {
  vec2 m = mod(floor(cell), 4.0);
  int x = int(m.x);
  int y = int(m.y);
  int idx = y * 4 + x;
  if (idx == 0)  return  0.0 / 16.0;
  if (idx == 1)  return  8.0 / 16.0;
  if (idx == 2)  return  2.0 / 16.0;
  if (idx == 3)  return 10.0 / 16.0;
  if (idx == 4)  return 12.0 / 16.0;
  if (idx == 5)  return  4.0 / 16.0;
  if (idx == 6)  return 14.0 / 16.0;
  if (idx == 7)  return  6.0 / 16.0;
  if (idx == 8)  return  3.0 / 16.0;
  if (idx == 9)  return 11.0 / 16.0;
  if (idx == 10) return  1.0 / 16.0;
  if (idx == 11) return  9.0 / 16.0;
  if (idx == 12) return 15.0 / 16.0;
  if (idx == 13) return  7.0 / 16.0;
  if (idx == 14) return 13.0 / 16.0;
  return 5.0 / 16.0;
}

float hash21(vec2 p) {
  p = fract(p * vec2(127.1, 311.7));
  p += dot(p, p + 34.53);
  return fract(p.x * p.y);
}

// Signed distance inside rounded box (0 at border, positive inward)
float insideBorder(vec2 p) {
  vec2 c = p - uSize * 0.5;
  float r = min(uRadius, min(uSize.x, uSize.y) * 0.5);
  vec2 q = abs(c) - (uSize * 0.5 - r);
  float sdf = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
  return max(-sdf, 0.0);
}

// Sample crisp UI texture in top-left CSS px coordinates
vec3 texAt(float nextSide, vec2 p) {
  vec2 uv = clamp(p, vec2(0.5), uSize - 0.5) / uSize;
  return nextSide > 0.5 ? texture2D(uNext, uv).rgb : texture2D(uPrev, uv).rgb;
}

// Heavy electronic RGB chromatic dispersion (vivid Red / Lime-Green / Cobalt-Blue prism tearing!)
vec3 rgbTear(float nextSide, vec2 p, vec2 shiftVec) {
  float mag = length(shiftVec);
  if (mag < 0.25) return texAt(nextSide, p);
  // Add subtle horizontal scanline prism shear so text splits into crisp R/G/B ghosts like the reference!
  vec2 spread = shiftVec + vec2(sign(shiftVec.x + 0.001) * mag * 0.45, 0.0);
  vec3 cR = texAt(nextSide, p - spread * 1.15);
  vec3 cG = texAt(nextSide, p + vec2(0.0, -spread.y * 0.25));
  vec3 cB = texAt(nextSide, p + spread * 1.15);
  // Mix slight cross-channel overlap so text glows vividly rather than clipping
  return vec3(
    cR.r * 0.90 + cG.r * 0.10,
    cG.g * 0.85 + cR.g * 0.08 + cB.g * 0.07,
    cB.b * 0.92 + cG.b * 0.08
  );
}

// Map 0..1 wave intensity + crest proximity to fiery/electronic multi-stop palette
vec3 sampleWaveColor(float energy, float crest, float edgeFactor, float shimmer) {
  vec3 col = mix(uColDeep, uColMid, smoothstep(0.08, 0.46, energy));
  col = mix(col, uColHot, smoothstep(0.42, 0.82, energy));
  // Bright cream/white foam along the breaking crest & top crash impact
  float foamAmt = clamp(crest * 0.85 + smoothstep(0.76, 1.0, energy) * 0.72, 0.0, 1.0);
  col = mix(col, uColFoam, foamAmt);
  // Warm/luminous rim tint on outer edge pixels
  col = mix(col, mix(uColEdge, uColFoam, 0.4 + 0.4 * shimmer), edgeFactor * 0.55);
  return col;
}

void main() {
  // CSS px coordinate (top-left origin)
  vec2 p = vec2(gl_FragCoord.x, uSize.y * uDpr - gl_FragCoord.y) / uDpr;

  // Fast crisp path when completely idle (and not ambient console/hover)
  if (uActive < 0.5 && uHover < 0.01 && uMode != 3.0) {
    gl_FragColor = vec4(texAt(0.0, p), 1.0);
    return;
  }

  // Discrete square pixel cell lattice (exact ~4.5px chunky LED cells with crisp 1px dark mortar!)
  vec2 cell = floor(p / uPitch);
  vec2 cellMid = (cell + 0.5) * uPitch;
  vec2 inCell = fract(p / uPitch);

  float mortar = clamp(1.0 / uPitch, 0.14, 0.28);
  float halfM = mortar * 0.5;
  float insideSquare = (inCell.x >= halfM && inCell.x <= 1.0 - halfM && inCell.y >= halfM && inCell.y <= 1.0 - halfM) ? 1.0 : 0.0;

  // Subtle 3D embossed micro-tile bevel visible in the dark mosaic interior (just like the reference screenshot!)
  float tileBevel = (inCell.x < halfM + 0.14 || inCell.y < halfM + 0.14) ? 0.032 : ((inCell.x > 1.0 - halfM - 0.14 || inCell.y > 1.0 - halfM - 0.14) ? -0.028 : 0.0);

  float bayer = bayer4(cell);
  float rnd = hash21(cell + uSeed * 13.7);
  // Blend crisp geometric Bayer checkerboard with slight organic sparkle jitter
  float threshold = mix(bayer, rnd, 0.14);

  float edgeDist = insideBorder(cellMid);
  vec2 fromCenter = cellMid - uSize * 0.5;
  float angle = atan(fromCenter.y, fromCenter.x);
  float shimmer = 0.5 + 0.5 * sin(uClock * 4.5 + angle * 3.0 + cell.x * 0.18);

  // Wave fields to compute per archetype mode
  float ahead = 999.0;          // Signed distance ahead of primary wave front
  vec2 outward = vec2(0.0, -1.0);
  float waveBand = 0.0;         // Primary breaking wave energy (0..1)
  float crest = 0.0;            // White-hot foam crest line (0..1)
  float borderSplash = 0.0;     // Ocean-wave border impact splash (0..1)
  float lensBulge = 0.0;        // Refractive bulge & RGB tear strength
  float mosaicZone = 0.0;       // Where dark card background turns into visible embossed pixel tiles
  float arriving = 0.0;         // 0 = prev screen, 1 = next screen

  // =========================================================================
  // MODE 0: CRASHING BORDER PIXEL WAVE CARD (EXACT SCREENSHOT EFFECT!)
  // =========================================================================
  if (uMode < 0.5) {
    float prog = uProgress;
    // Fast energetic surge up from bottom pill button, gracefully washing over top corners
    float eased = 1.0 - pow(1.0 - clamp(prog, 0.0, 1.0), 3.1);
    float maxReach = length(uSize) * 1.12;
    float front = 26.0 + eased * maxReach;

    // Pill/stadium wave shape starting from bottom CTA pill, rounding into a wide ocean arc
    float pillHW = uHalfW * max(0.15, 1.0 - eased * 0.78);
    vec2 rel = cellMid - uOrigin;
    vec2 past = vec2(max(abs(rel.x) - pillHW, 0.0), rel.y);
    float dist = max(length(past), 0.001);
    outward = normalize(vec2(past.x * sign(rel.x), past.y));

    // Organic ocean-wave sway along the arc
    float sway = (sin(rel.x * 0.026 + uTime * 3.2 + uSeed) * 0.6 + sin(rel.x * 0.052 - uTime * 4.1) * 0.4) * 11.0 * smoothstep(20.0, 90.0, front);
    ahead = dist - (front + sway);

    // Envelope: strong while sweeping, cleanly settles at end
    float fadeOut = 1.0 - smoothstep(0.68, 1.0, prog);
    float fadeIn = smoothstep(0.0, 0.06, prog);
    float env = fadeIn * fadeOut;

    // 1. Primary breaking arc wave (sharp leading foam crest + rich trailing red/orange body)
    if (ahead < 48.0) {
      if (ahead >= 0.0) {
        float k = 1.0 - ahead / 48.0;
        waveBand = k * k * (3.0 - 2.0 * k);
      } else {
        float lobe = 0.55 + 0.45 * sin(rel.x * 0.035 + uTime * 2.5) * cos(rel.y * 0.02 - uTime * 1.8);
        waveBand = pow(1.0 - clamp(-ahead / (118.0 * lobe), 0.0, 1.0), 1.9);
      }
    }
    waveBand *= env * 0.92;
    crest = exp(-pow((ahead + 4.0) / 14.0, 2.0)) * env;

    // 2. OCEAN-WAVE BORDER CRASH SPLASH!
    // When the wave hits the left, right, top corners, and perimeter, it splashes inward thickly!
    float topBias = smoothstep(uSize.y * 0.85, uSize.y * 0.05, cellMid.y); // thickest crash at top & upper sides
    float cornerBoost = 1.0 + 0.65 * smoothstep(0.45, 0.95, abs(fromCenter.x) / (uSize.x * 0.5)) * topBias;
    float waveHitBorder = 1.0 - smoothstep(-35.0, 55.0, ahead);
    float splashRelease = 1.0 - smoothstep(0.62, 0.98, prog);

    // Undulating splash depth along the bezel (thick 38-60px crash at top corners, 18-32px on sides!)
    float rippleDepth = (22.0 + 36.0 * topBias) * cornerBoost * (0.78 + 0.22 * sin(angle * 5.0 - uTime * 3.8 + uSeed));
    float splashFalloff = exp(-pow(edgeDist / max(rippleDepth, 1.0), 1.55));
    borderSplash = splashFalloff * waveHitBorder * splashRelease * 1.15;

    // Also light up the crisp 1-pixel bottom bezel rim under the white button!
    float bottomRim = smoothstep(uPitch * 1.55, 0.0, edgeDist) * smoothstep(0.02, 0.14, prog) * splashRelease;
    borderSplash = max(borderSplash, bottomRim * 0.85);

    // Extra foam brightness right where the arc slams into the top curved wall
    crest = max(crest, smoothstep(26.0, 0.0, edgeDist) * topBias * waveHitBorder * splashRelease * 0.72);

    // 3. Refractive Lens Bulge + Heavy RGB Chromatic Text Tear!
    float uL = ahead / (ahead > 0.0 ? 44.0 : 96.0);
    lensBulge = env * 1.0 / ((1.0 + uL * uL) * (1.0 + uL * uL));
    // Keep subtle chromatic refraction echoing inside the wake behind the crest!
    float wakeTear = smoothstep(-145.0, -10.0, ahead) * smoothstep(10.0, -25.0, ahead) * env * 0.52;
    lensBulge = max(lensBulge, wakeTear);

    // 4. Visible embossed pixel mosaic across the dark card interior during the wave!
    mosaicZone = clamp(max(exp(-pow(ahead / 85.0, 2.0)), wakeTear * 1.35) * env, 0.0, 1.0);

    // 5. Dithered cell-by-cell state flip behind the wave front
    float flipBand = smoothstep(-28.0, 28.0, ahead);
    arriving = (prog > 0.04 && flipBand <= threshold) ? 1.0 : 0.0;
  }

  // =========================================================================
  // MODE 1: HORIZONTAL HARDWARE ACTION BAR (DUAL-COLLIDING & HOVER-CREST WAVE)
  // =========================================================================
  else if (uMode < 1.5) {
    float prog = uProgress;
    float fade = smoothstep(0.0, 0.07, prog) * (1.0 - smoothstep(0.70, 1.0, prog));

    // Dual waves erupt from LEFT & RIGHT ends simultaneously and collide in the middle, then splash borders!
    float dCenter = abs(cellMid.x - uSize.x * 0.5);
    float frontDist = (1.0 - pow(1.0 - clamp(prog, 0.0, 1.0), 2.6)) * (uSize.x * 0.65);
    float waveFromCenter = dCenter - frontDist;
    float swayY = sin(cellMid.y * 0.12 + uTime * 5.0) * 6.0;
    ahead = waveFromCenter + swayY;
    outward = vec2(sign(cellMid.x - uSize.x * 0.5 + 0.001), (cellMid.y - uSize.y * 0.5) / uSize.y * 0.5);

    if (uActive > 0.5) {
      waveBand = exp(-pow(ahead / 36.0, 2.0)) * fade * 1.1;
      crest = exp(-pow(ahead / 10.0, 2.0)) * fade;
      float edgeHit = 1.0 - smoothstep(-30.0, 42.0, ahead);
      borderSplash = exp(-pow(edgeDist / 20.0, 1.5)) * edgeHit * fade * 1.1;
      lensBulge = exp(-pow(ahead / 38.0, 2.0)) * fade * 1.15;
      mosaicZone = clamp(exp(-pow(ahead / 65.0, 2.0)) * fade, 0.0, 1.0);
      arriving = (smoothstep(-22.0, 22.0, ahead) <= threshold) ? 1.0 : 0.0;
    }

    // Living hover crest that tracks pointer X horizontally along the bezel!
    if (uHover > 0.01) {
      float dx = abs(cellMid.x - uPointer.x);
      float hWave = exp(-pow(dx / 68.0, 2.0)) * uHover;
      float hRim = exp(-pow(edgeDist / (12.0 + 14.0 * hWave), 1.4)) * hWave;
      borderSplash = max(borderSplash, hRim * 0.95);
      crest = max(crest, exp(-pow(edgeDist / 4.5, 2.0)) * hWave * 0.65);
      mosaicZone = max(mosaicZone, hWave * 0.45);
      lensBulge = max(lensBulge, hWave * 0.28);
      outward = normalize(cellMid - uPointer + vec2(0.001));
    }
  }

  // =========================================================================
  // MODE 2: DAY & NIGHT ROCKER SWITCH (KNOB-ORIGIN POLARITY TSUNAMI)
  // =========================================================================
  else if (uMode < 2.5) {
    float prog = uProgress;
    float eased = 1.0 - pow(1.0 - clamp(prog, 0.0, 1.0), 3.0);
    float front = 14.0 + eased * (length(uSize) * 1.15);
    vec2 rel = cellMid - uOrigin;
    float dist = max(length(rel), 0.001);
    outward = rel / dist;
    float sway = sin(atan(rel.y, rel.x) * 4.0 + uTime * 3.5) * 9.0 * smoothstep(20.0, 100.0, front);
    ahead = dist - (front + sway);

    float env = smoothstep(0.0, 0.05, prog) * (1.0 - smoothstep(0.66, 1.0, prog));
    waveBand = exp(-pow((ahead + 8.0) / 38.0, 2.0)) * env * 1.1;
    crest = exp(-pow(ahead / 11.0, 2.0)) * env;

    float hit = 1.0 - smoothstep(-25.0, 48.0, ahead);
    borderSplash = exp(-pow(edgeDist / 26.0, 1.5)) * hit * env * 1.15;
    lensBulge = exp(-pow(ahead / 42.0, 2.0)) * env * 1.1;
    mosaicZone = clamp(exp(-pow(ahead / 78.0, 2.0)) * env, 0.0, 1.0);

    float flip = smoothstep(-24.0, 24.0, ahead);
    arriving = (prog > 0.03 && flip <= threshold) ? 1.0 : 0.0;
  }

  // =========================================================================
  // MODE 3: CONTINUOUS AI THINKING WAVE CONSOLE (LIVING OCEAN + CURSOR REEF)
  // =========================================================================
  else if (uMode < 3.5) {
    // Always-alive rolling pixel ocean waves crashing rhythmically against the top & side walls!
    float t = uClock;
    vec2 normP = cellMid / uSize;
    // Two interfering ocean swells travelling diagonally and crashing into edges
    float swell1 = sin(normP.x * 5.2 - t * 2.1 + sin(normP.y * 4.0 + t * 1.3) * 1.2);
    float swell2 = cos(normP.y * 4.8 + t * 1.7 - normP.x * 3.1);
    float ocean = (swell1 * 0.55 + swell2 * 0.45) * 0.5 + 0.5;

    // Border crash intensity breathes with ocean swell
    float edgeSurf = exp(-pow(edgeDist / (18.0 + 30.0 * ocean), 1.55)) * (0.55 + 0.55 * ocean);
    borderSplash = edgeSurf;
    waveBand = smoothstep(0.56, 0.96, ocean) * 0.48;
    crest = smoothstep(0.84, 0.99, ocean) * smoothstep(32.0, 0.0, edgeDist) * 0.72;
    mosaicZone = 0.42 + 0.35 * ocean;
    outward = normalize(vec2(cos(normP.y * 6.0 + t), sin(normP.x * 6.0 - t)));
    lensBulge = smoothstep(0.68, 0.98, ocean) * 0.26;

    // Cursor acts as an interactive magnetic wave reef!
    if (uHover > 0.01) {
      vec2 dPtr = cellMid - uPointer;
      float rPtr = length(dPtr);
      float reef = exp(-pow((rPtr - 32.0) / 24.0, 2.0)) * uHover;
      waveBand = max(waveBand, reef * 0.95);
      crest = max(crest, exp(-pow((rPtr - 32.0) / 8.0, 2.0)) * uHover * 0.85);
      lensBulge = max(lensBulge, reef * 0.72);
      outward = mix(outward, normalize(dPtr + vec2(0.001)), reef);
    }

    // Click shockwave burst that flips state!
    if (uActive > 0.5) {
      float prog = uProgress;
      float env = smoothstep(0.0, 0.06, prog) * (1.0 - smoothstep(0.68, 1.0, prog));
      float front = 16.0 + (1.0 - pow(1.0 - prog, 2.8)) * length(uSize) * 1.1;
      vec2 rel = cellMid - uOrigin;
      float dist = max(length(rel), 0.001);
      ahead = dist - front;
      float burst = exp(-pow(ahead / 32.0, 2.0)) * env;
      waveBand = max(waveBand, burst * 1.15);
      crest = max(crest, exp(-pow(ahead / 10.0, 2.0)) * env);
      borderSplash = max(borderSplash, exp(-pow(edgeDist / 34.0, 1.4)) * (1.0 - smoothstep(-25.0, 45.0, ahead)) * env * 1.1);
      lensBulge = max(lensBulge, burst * 1.15);
      outward = mix(outward, rel / dist, clamp(burst * 1.2, 0.0, 1.0));
      arriving = (smoothstep(-24.0, 24.0, ahead) <= threshold) ? 1.0 : 0.0;
    }
  }

  // =========================================================================
  // MODE 4: CIRCULAR ELECTRONIC AUDIO DISC (POLAR BEZEL CRASH + CLICK SPLASH)
  // =========================================================================
  else {
    vec2 rel = cellMid - uOrigin;
    float dist = max(length(rel), 0.001);
    outward = rel / dist;
    float env = 0.0;

    if (uActive > 0.5) {
      float prog = uProgress;
      env = smoothstep(0.0, 0.05, prog) * (1.0 - smoothstep(0.70, 1.0, prog));
      float front = 12.0 + (1.0 - pow(1.0 - prog, 2.9)) * (uSize.x * 0.92);
      float sway = sin(atan(rel.y, rel.x) * 6.0 - uTime * 4.8 + uSeed) * 8.0;
      ahead = dist - (front + sway);

      waveBand = exp(-pow((ahead + 6.0) / 34.0, 2.0)) * env * 1.15;
      crest = exp(-pow(ahead / 10.0, 2.0)) * env;

      float hit = 1.0 - smoothstep(-24.0, 42.0, ahead);
      // Crash splashes symmetrically around the circular glass rim!
      borderSplash = exp(-pow(edgeDist / (24.0 + 12.0 * sin(angle * 4.0 + uTime * 3.0)), 1.45)) * hit * env * 1.2;
      lensBulge = exp(-pow(ahead / 36.0, 2.0)) * env * 1.15;
      mosaicZone = clamp(exp(-pow(ahead / 72.0, 2.0)) * env, 0.0, 1.0);
      arriving = (smoothstep(-24.0, 24.0, ahead) <= threshold) ? 1.0 : 0.0;
    }
  }

  // =========================================================================
  // COMPOSITE: MOSAIC-QUANTIZED RGB-SPLIT UI + BAYER PIXEL WAVE & BORDER SPLASH
  // =========================================================================
  // 1. Sample UI: inside the wave/mosaic zone, snap sampling coordinates onto cellMid so UI pixelates!
  vec2 disp = outward * lensBulge * 13.5;
  vec2 sampleP = mix(p, cellMid, step(0.18, mosaicZone) * insideSquare);
  vec3 uiRgb = rgbTear(arriving, sampleP - disp, disp * 0.88);

  // Subtle embossed dark square pixel lattice inside the mosaic zone (matches dark gray tiled center in screenshot!)
  if (mosaicZone > 0.05) {
    vec3 mortarDark = uiRgb * 0.52;
    vec3 tiledUi = uiRgb + vec3(tileBevel * mosaicZone * 1.6);
    uiRgb = mix(uiRgb, mix(mortarDark, tiledUi, insideSquare), clamp(mosaicZone * 0.88, 0.0, 1.0));
  }

  // 2. Combine ocean border splash + primary wave arc into crisp Bayer-dithered square LED pixels!
  float totalEnergy = clamp(max(waveBand, borderSplash) + borderSplash * 0.35, 0.0, 1.0);

  // 1px outer perimeter sparkle rim
  float outerEdge = smoothstep(uPitch * 1.35, 0.0, edgeDist);
  vec3 waveCol = sampleWaveColor(totalEnergy, crest, outerEdge, shimmer);

  // Soft emissive halo spill behind the lit pixels (adds glowing electronic OLED bloom)
  vec3 outRgb = mix(uiRgb, waveCol, clamp(totalEnergy * 0.28, 0.0, 0.34));

  // Crisp ordered-dither square pixel spray!
  // Near full energy (>0.82) every square lights solidly; in the 0.10..0.82 transition zone,
  // Bayer 4x4 creates unmistakable geometric checkerboard & stepped pixel spray!
  float sprayGate = smoothstep(0.06, 0.86, totalEnergy);
  float isLitCell = (sprayGate > threshold * 0.94 + 0.02) ? 1.0 : 0.0;

  // Individual pixel brightness quantization (crisp electronic LED levels)
  float pixelAlpha = isLitCell * insideSquare * clamp(0.45 + 0.55 * totalEnergy, 0.0, 1.0);
  outRgb = mix(outRgb, waveCol, pixelAlpha);

  // Tiny sparse bright white-hot electronic sparks flickering along the breaking crest
  float sparkRoll = hash21(cell + floor(uClock * 14.0) * 0.23 + uSeed);
  if (totalEnergy > 0.38 && sparkRoll > 0.972 && insideSquare > 0.5) {
    outRgb = mix(outRgb, uColFoam, 0.92);
  }

  // Crisp 1-cell border pixel mortar darkening so outer rim squares stay individually separated
  if (totalEnergy > 0.14 && insideSquare < 0.5) {
    outRgb *= 0.42;
  }

  gl_FragColor = vec4(outRgb, 1.0);
}
`;

// =========================================================================
// HI-DPI UI TEXTURE BAKERS FOR ALL 5 DISTINCT ARCHETYPES
// =========================================================================
const TEX_DPR = 2;

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  const rr = Math.min(r, w * 0.5, h * 0.5);
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}

function drawPixelDisc(ctx: CanvasRenderingContext2D, cx: number, cy: number, glyph: 'plus' | 'tick' | 'plane' | 'moon' | 'sun' | 'wave', pitch: number, fg: string, bg: string) {
  const diam = 32;
  let n = Math.max(7, Math.min(13, Math.round(diam / Math.max(2.6, pitch * 0.72))));
  if (n % 2 === 0) n += 1;
  const step = diam / n;
  const sq = Math.max(1.6, step - 0.9);
  const half = (n - 1) * 0.5;
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      if (Math.hypot(x - half, y - half) > half + 0.35) continue;
      const nx = (x - half) / Math.max(1, half);
      const ny = (y - half) / Math.max(1, half);
      let cut = false;
      if (glyph === 'plus') cut = (Math.abs(nx) < 0.18 && Math.abs(ny) < 0.55) || (Math.abs(ny) < 0.18 && Math.abs(nx) < 0.55);
      else if (glyph === 'tick') {
        const s1 = nx >= -0.48 && nx <= -0.02 && Math.abs((ny - 0.08) - (nx + 0.18)) < 0.24;
        const s2 = nx >= -0.06 && nx <= 0.52 && Math.abs((ny + 0.16) + (nx - 0.06)) < 0.24;
        cut = s1 || s2;
      } else if (glyph === 'plane') {
        cut = (Math.abs(ny) < 0.16 && nx > -0.48 && nx < 0.54) || (Math.abs(nx) < 0.16 && Math.abs(ny) < 0.52);
      } else if (glyph === 'moon') {
        cut = Math.hypot(nx - 0.24, ny + 0.18) < 0.54;
      } else if (glyph === 'sun') {
        cut = Math.hypot(nx, ny) > 0.38 && Math.hypot(nx, ny) < 0.62;
      } else {
        cut = Math.abs(ny - Math.sin(nx * 3.14) * 0.36) < 0.2;
      }
      ctx.fillStyle = cut ? bg : fg;
      ctx.fillRect(Math.round(cx + (x - half) * step - sq * 0.5), Math.round(cy + (y - half) * step - sq * 0.5), sq, sq);
    }
  }
}

// Style 01: Check-In / Pricing Card (276 x 314) — exact layout from user screenshot!
// Note: bottom pill CTA is rendered as a crisp real HTML button ON TOP of canvas!
function bakeCard01(state: 0 | 1, pitch: number): HTMLCanvasElement {
  const W = 276, H = 314;
  const c = document.createElement('canvas');
  c.width = W * TEX_DPR;
  c.height = H * TEX_DPR;
  const ctx = c.getContext('2d')!;
  ctx.scale(TEX_DPR, TEX_DPR);

  const g = ctx.createLinearGradient(0, 0, 0, H);
  g.addColorStop(0, '#1D1E22');
  g.addColorStop(1, '#151619');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, W, H);

  drawPixelDisc(ctx, W * 0.5, 34, state === 0 ? 'plane' : 'tick', pitch, 'rgba(246,247,250,0.9)', '#1A1B1F');

  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.font = '500 13px -apple-system, BlinkMacSystemFont, "Plus Jakarta Sans", sans-serif';
  ctx.fillStyle = 'rgba(244,245,250,0.52)';
  ctx.fillText(state === 0 ? 'Boarding Pass · NH 008' : 'Checked In · Gate B14', W * 0.5, 68);

  ctx.font = '600 28px -apple-system, BlinkMacSystemFont, "Plus Jakarta Sans", sans-serif';
  ctx.fillStyle = 'rgba(248,249,252,0.95)';
  ctx.fillText(state === 0 ? 'NRT → SFO' : 'Seat 14A', W * 0.5, 102);

  const rows: [string, string][] = state === 0
    ? [
        ['Passenger', 'Alex Chen'],
        ['Seat', '14A · Window'],
        ['Bags', '1 cabin · 1 checked']
      ]
    : [
        ['Passenger', 'Alex Chen'],
        ['Boarding', '19:10 · Group 1'],
        ['Status', 'Pass in Wallet']
      ];

  rows.forEach(([k, v], i) => {
    const ry = 148 + i * 32;
    ctx.beginPath();
    ctx.moveTo(20, ry - 16);
    ctx.lineTo(W - 20, ry - 16);
    ctx.strokeStyle = 'rgba(255,255,255,0.08)';
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.font = '400 12.5px -apple-system, BlinkMacSystemFont, "Plus Jakarta Sans", sans-serif';
    ctx.textAlign = 'left';
    ctx.fillStyle = 'rgba(244,245,250,0.48)';
    ctx.fillText(k, 20, ry);

    ctx.font = '600 12.5px -apple-system, BlinkMacSystemFont, "Plus Jakarta Sans", sans-serif';
    ctx.textAlign = 'right';
    ctx.fillStyle = 'rgba(248,249,252,0.92)';
    ctx.fillText(v, W - 20, ry);
  });

  return c;
}

// Style 02: Wide Horizontal Hardware Action Bar (368 x 118)
function bakeBar02(state: 0 | 1, pitch: number): HTMLCanvasElement {
  const W = 368, H = 118;
  const c = document.createElement('canvas');
  c.width = W * TEX_DPR;
  c.height = H * TEX_DPR;
  const ctx = c.getContext('2d')!;
  ctx.scale(TEX_DPR, TEX_DPR);

  const g = ctx.createLinearGradient(0, 0, W, H);
  g.addColorStop(0, '#1B1C21');
  g.addColorStop(1, '#131418');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, W, H);

  drawPixelDisc(ctx, 38, H * 0.5, state === 0 ? 'plus' : 'tick', pitch, state === 0 ? '#F4F5F8' : '#8CF5C0', '#16171C');

  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.font = '600 16px -apple-system, BlinkMacSystemFont, "Plus Jakarta Sans", sans-serif';
  ctx.fillStyle = '#F7F8FC';
  ctx.fillText(state === 0 ? 'Deploy Release v2.4' : 'Production Live', 68, H * 0.5 - 10);

  ctx.font = '400 12px "JetBrains Mono", ui-monospace, monospace';
  ctx.fillStyle = 'rgba(244,245,250,0.52)';
  ctx.fillText(state === 0 ? 'hnd1 · 142 kB · 12 checks ok' : '38 edge nodes · 18 ms p95', 68, H * 0.5 + 12);

  return c;
}

// Style 03: Day & Night Hardware Switch Slab (336 x 196)
function bakeSwitch03(isLight: 0 | 1, pitch: number): HTMLCanvasElement {
  const W = 336, H = 196;
  const c = document.createElement('canvas');
  c.width = W * TEX_DPR;
  c.height = H * TEX_DPR;
  const ctx = c.getContext('2d')!;
  ctx.scale(TEX_DPR, TEX_DPR);

  ctx.fillStyle = isLight ? '#F4F3EE' : '#16171B';
  ctx.fillRect(0, 0, W, H);

  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.font = '600 18px -apple-system, BlinkMacSystemFont, "Plus Jakarta Sans", sans-serif';
  ctx.fillStyle = isLight ? '#14151A' : '#F6F7FB';
  ctx.fillText(isLight ? 'Daylight Paper' : 'Obsidian Dark', 26, 44);

  ctx.font = '400 12.5px -apple-system, BlinkMacSystemFont, "Plus Jakarta Sans", sans-serif';
  ctx.fillStyle = isLight ? 'rgba(20,21,26,0.55)' : 'rgba(246,247,251,0.50)';
  ctx.fillText(isLight ? 'High-key matte optical surface' : 'Low-glare emissive LED matrix', 26, 68);

  // Pixel sun/moon emblem on top right
  drawPixelDisc(
    ctx,
    W - 42,
    52,
    isLight ? 'sun' : 'moon',
    pitch,
    isLight ? '#181920' : '#F4F5F8',
    isLight ? '#F4F3EE' : '#16171B'
  );

  // Subtle divider
  ctx.beginPath();
  ctx.moveTo(26, 98);
  ctx.lineTo(W - 26, 98);
  ctx.strokeStyle = isLight ? 'rgba(20,21,26,0.09)' : 'rgba(255,255,255,0.08)';
  ctx.stroke();

  ctx.font = '500 12px "JetBrains Mono", ui-monospace, monospace';
  ctx.fillStyle = isLight ? 'rgba(20,21,26,0.58)' : 'rgba(246,247,251,0.55)';
  ctx.fillText(isLight ? 'POLARITY · LIGHT 6500K' : 'POLARITY · DARK OLED', 26, 146);

  return c;
}

// Style 04: Continuous AI Thinking Wave Console (368 x 232)
function bakeConsole04(state: 0 | 1, pitch: number): HTMLCanvasElement {
  const W = 368, H = 232;
  const c = document.createElement('canvas');
  c.width = W * TEX_DPR;
  c.height = H * TEX_DPR;
  const ctx = c.getContext('2d')!;
  ctx.scale(TEX_DPR, TEX_DPR);

  const g = ctx.createLinearGradient(0, 0, 0, H);
  g.addColorStop(0, '#14151A');
  g.addColorStop(1, '#0F1014');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, W, H);

  drawPixelDisc(ctx, 40, 44, state === 0 ? 'wave' : 'tick', pitch, '#F6F7FA', '#14151A');

  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.font = '600 16px -apple-system, BlinkMacSystemFont, "Plus Jakarta Sans", sans-serif';
  ctx.fillStyle = '#F7F8FC';
  ctx.fillText(state === 0 ? 'Reasoning · Deep Synthesis' : 'Synthesis Complete', 68, 36);

  ctx.font = '400 12px "JetBrains Mono", ui-monospace, monospace';
  ctx.fillStyle = 'rgba(244,245,250,0.54)';
  ctx.fillText(state === 0 ? 'Move cursor to bend wave reef' : '4,096 tokens · 0.84s elapsed', 68, 56);

  const lines = state === 0
    ? [
        '01  Sampling Oklab chromatic gradient',
        '02  Solving Bayer 4x4 border splash',
        '03  Aligning optical Fresnel bulge'
      ]
    : [
        '01  Lattice matrix calibrated (OK)',
        '02  RGB prism channels locked (OK)',
        '03  Ready for next prompt cycle'
      ];

  ctx.font = '400 12px "JetBrains Mono", ui-monospace, monospace';
  lines.forEach((ln, idx) => {
    ctx.fillStyle = idx === 2 ? 'rgba(248,249,252,0.88)' : 'rgba(244,245,250,0.56)';
    ctx.fillText(ln, 24, 98 + idx * 24);
  });

  return c;
}

// Style 05: Circular Electronic Audio Deck (264 x 264 circle!)
function bakeDisc05(state: 0 | 1): HTMLCanvasElement {
  const S = 264;
  const c = document.createElement('canvas');
  c.width = S * TEX_DPR;
  c.height = S * TEX_DPR;
  const ctx = c.getContext('2d')!;
  ctx.scale(TEX_DPR, TEX_DPR);

  const g = ctx.createRadialGradient(S * 0.5, S * 0.42, 14, S * 0.5, S * 0.5, S * 0.5);
  g.addColorStop(0, '#22242B');
  g.addColorStop(1, '#121317');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, S, S);

  // Concentric vinyl/radar precision rings
  [54, 78, 102].forEach(r => {
    ctx.beginPath();
    ctx.arc(S * 0.5, S * 0.5, r, 0, Math.PI * 2);
    ctx.strokeStyle = 'rgba(255,255,255,0.08)';
    ctx.lineWidth = 1;
    ctx.stroke();
  });

  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.font = '500 11px "JetBrains Mono", ui-monospace, monospace';
  ctx.fillStyle = 'rgba(244,245,250,0.55)';
  ctx.fillText(state === 0 ? 'FLEX.FM · TRACK 04' : 'PLAYING · 124 BPM', S * 0.5, 58);

  ctx.font = '600 14px -apple-system, BlinkMacSystemFont, "Plus Jakarta Sans", sans-serif';
  ctx.fillStyle = 'rgba(248,249,252,0.92)';
  ctx.fillText(state === 0 ? 'Tap Disc or Play' : 'Polar Wave Active', S * 0.5, S - 56);

  return c;
}

// =========================================================================
// REUSABLE WEBGL PIXEL-WAVE SURFACE CONTROLLER
// =========================================================================
interface ArchetypeConfig {
  id: ArchetypeId;
  mode: number;
  width: number;
  height: number;
  radius: number;
  canvasId: string;
  shellId: string;
  btnId: string;
  halfW: number;
  defaultOrigin: [number, number];
  labels: [string, string];
  bake: (state: 0 | 1, pitch: number) => HTMLCanvasElement;
}

class PixelWaveSurface {
  cfg: ArchetypeConfig;
  canvas: HTMLCanvasElement;
  shell: HTMLElement;
  btn: HTMLButtonElement;
  studio: StudioState;
  audio: ReturnType<typeof createWaveAudio>;

  gl: WebGLRenderingContext | null = null;
  prog: WebGLProgram | null = null;
  u: Record<string, WebGLUniformLocation | null> = {};
  texPrev: WebGLTexture | null = null;
  texNext: WebGLTexture | null = null;

  uiState: 0 | 1 = 0;
  fromState: 0 | 1 = 0;
  toState: 0 | 1 = 1;

  active = false;
  startSec = 0;
  seed = 1.7;
  origin: [number, number];
  pointer: [number, number];
  hoverTarget = 0;
  hoverCur = 0;
  dirtyTex = true;
  needsStatic = true;

  // Disc rhythmic repeat while playing
  discPlaying = false;
  lastBeatSec = 0;

  constructor(
    cfg: ArchetypeConfig,
    canvas: HTMLCanvasElement,
    shell: HTMLElement,
    btn: HTMLButtonElement,
    studio: StudioState,
    audio: ReturnType<typeof createWaveAudio>
  ) {
    this.cfg = cfg;
    this.canvas = canvas;
    this.shell = shell;
    this.btn = btn;
    this.studio = studio;
    this.audio = audio;
    this.origin = [...cfg.defaultOrigin];
    this.pointer = [cfg.width * 0.5, cfg.height * 0.5];

    this.initGL();
    this.bindUI();
    this.uploadTextures();
  }

  private initGL() {
    const gl = this.canvas.getContext('webgl', {
      alpha: false,
      antialias: false,
      preserveDrawingBuffer: true,
      powerPreference: 'high-performance'
    });
    if (!gl) return;
    this.gl = gl;
    scope.disposers.push(() => gl?.getExtension('WEBGL_lose_context')?.loseContext());

    const comp = (type: number, src: string) => {
      const s = gl.createShader(type)!;
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
        console.error('PixelWave GLSL:', gl.getShaderInfoLog(s));
      }
      return s;
    };
    const p = gl.createProgram()!;
    gl.attachShader(p, comp(gl.VERTEX_SHADER, VERT_SRC));
    gl.attachShader(p, comp(gl.FRAGMENT_SHADER, FRAG_SRC));
    gl.linkProgram(p);
    this.prog = p;

    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const aPos = gl.getAttribLocation(p, 'aPos');
    gl.enableVertexAttribArray(aPos);
    gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);

    const names = [
      'uPrev', 'uNext', 'uSize', 'uDpr', 'uRadius', 'uPitch', 'uMode',
      'uActive', 'uTime', 'uClock', 'uProgress', 'uOrigin', 'uHalfW',
      'uPointer', 'uHover', 'uSeed',
      'uColDeep', 'uColMid', 'uColHot', 'uColFoam', 'uColEdge'
    ];
    for (const n of names) {
      this.u[n] = gl.getUniformLocation(p, n);
    }

    const mkTex = () => {
      const t = gl.createTexture()!;
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      return t;
    };
    this.texPrev = mkTex();
    this.texNext = mkTex();
  }

  private upload(tex: WebGLTexture | null, c: HTMLCanvasElement) {
    if (!this.gl || !tex) return;
    const gl = this.gl;
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, 0);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, c);
  }

  uploadTextures() {
    this.dirtyTex = false;
    const s0 = this.active ? this.fromState : this.uiState;
    const s1 = this.active ? this.toState : (this.uiState === 0 ? 1 : 0);
    this.upload(this.texPrev, this.cfg.bake(s0, this.studio.pixelSize));
    this.upload(this.texNext, this.cfg.bake(s1, this.studio.pixelSize));
    this.needsStatic = true;
  }

  private bindUI() {
    this.btn.addEventListener('pointerdown', () => {
      this.shell.setAttribute('data-press', '1');
    });
    scope.listen(window, 'pointerup', () => {
      this.shell.removeAttribute('data-press');
    });
    this.btn.addEventListener('click', e => {
      e.stopPropagation();
      const now = performance.now() * 0.001;
      if (this.cfg.id === 'switch') {
        // Wave originates directly from the rocker knob's current position!
        const ox = this.uiState === 0 ? this.cfg.width - 78 : this.cfg.width - 42;
        this.trigger(now, [ox, 146]);
      } else if (this.cfg.id === 'disc') {
        this.discPlaying = !this.discPlaying;
        this.lastBeatSec = now;
        this.trigger(now, [this.cfg.width * 0.5, this.cfg.height * 0.5]);
      } else {
        this.trigger(now);
      }
    });

    // Interactive pointer tracking for Mode 1 (Bar hover crest), Mode 3 (Console reef), and Mode 4 (Click-anywhere disc)
    this.shell.addEventListener('pointermove', e => {
      const r = this.shell.getBoundingClientRect();
      this.pointer = [
        ((e.clientX - r.left) / Math.max(1, r.width)) * this.cfg.width,
        ((e.clientY - r.top) / Math.max(1, r.height)) * this.cfg.height
      ];
      this.hoverTarget = 1;
    });
    this.shell.addEventListener('pointerleave', () => {
      this.hoverTarget = 0;
    });

    // Click anywhere on Disc (Mode 4) or Console (Mode 3) to fire a wave from exact click point!
    if (this.cfg.id === 'disc' || this.cfg.id === 'console') {
      this.shell.addEventListener('click', e => {
        const r = this.shell.getBoundingClientRect();
        const cx = ((e.clientX - r.left) / Math.max(1, r.width)) * this.cfg.width;
        const cy = ((e.clientY - r.top) / Math.max(1, r.height)) * this.cfg.height;
        this.trigger(performance.now() * 0.001, [cx, cy], false);
      });
    }
  }

  markDirty() {
    this.dirtyTex = true;
    this.needsStatic = true;
  }

  trigger(nowSec: number, customOrigin?: [number, number], flipState = true) {
    const next: 0 | 1 = flipState ? (this.uiState === 0 ? 1 : 0) : this.uiState;
    this.fromState = this.uiState;
    this.toState = next;
    this.uiState = next;
    this.origin = customOrigin ? customOrigin : [...this.cfg.defaultOrigin];
    this.active = true;
    this.startSec = nowSec;
    this.seed = Math.random() * 83 + 1.1;

    this.shell.setAttribute('data-press', '1');
    scope.delay(() => this.shell.removeAttribute('data-press'), 110);

    // Sync crisp HTML overlay button state & label cleanly
    this.shell.setAttribute('data-state', String(this.uiState));
    const labelSpan = this.btn.querySelector('.pw-btn-label');
    if (labelSpan) {
      labelSpan.textContent = this.cfg.labels[this.uiState];
    } else if (this.cfg.id !== 'switch') {
      this.btn.textContent = this.cfg.labels[this.uiState];
    }
    this.btn.setAttribute('aria-pressed', this.uiState === 1 ? 'true' : 'false');

    // Mode 2 Day/Night switch flips its parent stage container polarity!
    if (this.cfg.id === 'switch') {
      const stage = this.shell.closest('.pw-stage');
      if (stage) stage.setAttribute('data-polarity', this.uiState === 1 ? 'light' : 'dark');
    }

    this.dirtyTex = true;
    this.uploadTextures();
    this.audio.splash(this.cfg.mode === 4 ? 1.25 : (this.cfg.mode === 2 ? 0.92 : 1.0));
  }

  exportPNG(): string {
    return this.canvas.toDataURL('image/png');
  }

  render(nowSec: number, dt: number) {
    if (this.dirtyTex) this.uploadTextures();
    if (!this.gl || !this.prog) return;

    // Smooth hover energy
    const prevHover = this.hoverCur;
    this.hoverCur += (this.hoverTarget - this.hoverCur) * Math.min(1, dt * 8.5);
    if (Math.abs(this.hoverCur) < 0.004) this.hoverCur = 0;

    // Disc auto-beats while playing
    if (this.cfg.id === 'disc' && this.discPlaying && nowSec - this.lastBeatSec > (1.35 / this.studio.speed)) {
      this.lastBeatSec = nowSec;
      this.trigger(nowSec, [this.cfg.width * 0.5, this.cfg.height * 0.5], false);
    }

    const isContinuous = this.cfg.mode === 3 || this.hoverCur > 0.005 || prevHover > 0.005;
    if (!this.active && !this.needsStatic && !isContinuous) return;

    const gl = this.gl;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const pw = Math.round(this.cfg.width * dpr);
    const ph = Math.round(this.cfg.height * dpr);
    if (this.canvas.width !== pw || this.canvas.height !== ph) {
      this.canvas.width = pw;
      this.canvas.height = ph;
    }

    const dur = (this.cfg.mode === 1 ? 1.35 : 1.75) / this.studio.speed;
    const elapsed = Math.max(0, nowSec - this.startSec);
    let progress = Math.min(1, elapsed / dur);

    if (this.active && elapsed >= dur) {
      this.active = false;
      this.fromState = this.uiState;
      this.uploadTextures();
      progress = 0;
    }

    gl.viewport(0, 0, pw, ph);
    gl.useProgram(this.prog);

    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.texPrev);
    gl.uniform1i(this.u.uPrev, 0);

    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.texNext);
    gl.uniform1i(this.u.uNext, 1);

    gl.uniform2f(this.u.uSize, this.cfg.width, this.cfg.height);
    gl.uniform1f(this.u.uDpr, dpr);
    gl.uniform1f(this.u.uRadius, this.cfg.radius);
    gl.uniform1f(this.u.uPitch, this.studio.pixelSize);
    gl.uniform1f(this.u.uMode, this.cfg.mode);

    gl.uniform1f(this.u.uActive, this.active ? 1.0 : 0.0);
    gl.uniform1f(this.u.uTime, elapsed * this.studio.speed);
    gl.uniform1f(this.u.uClock, nowSec * this.studio.speed);
    gl.uniform1f(this.u.uProgress, progress);
    gl.uniform2f(this.u.uOrigin, this.origin[0], this.origin[1]);
    gl.uniform1f(this.u.uHalfW, this.cfg.halfW);
    gl.uniform2f(this.u.uPointer, this.pointer[0], this.pointer[1]);
    gl.uniform1f(this.u.uHover, this.hoverCur);
    gl.uniform1f(this.u.uSeed, this.seed);

    const sp = SPECTRUMS[this.studio.spectrum];
    gl.uniform3fv(this.u.uColDeep, sp.deep);
    gl.uniform3fv(this.u.uColMid, sp.mid);
    gl.uniform3fv(this.u.uColHot, sp.hot);
    gl.uniform3fv(this.u.uColFoam, sp.foam);
    gl.uniform3fv(this.u.uColEdge, sp.edge);

    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    this.needsStatic = false;
  }
}

// =========================================================================
// STUDIO ORCHESTRATOR (WIRES ALL 5 DISTINCT ARCHETYPES + CONTROLS)
// =========================================================================
function initPixelWaveShowcase() {
  const section = document.getElementById('pixel-wave-lab');
  if (!section) return;

  const studio: StudioState = {
    spectrum: 'sunset',
    pixelSize: 4.6,
    speed: 1.0,
    autoLoop: false,
    sound: true
  };

  const audio = createWaveAudio();

  const configs: ArchetypeConfig[] = [
    {
      id: 'card',
      mode: 0,
      width: 276,
      height: 314,
      radius: 24,
      canvasId: 'pw-canvas-card',
      shellId: 'pw-shell-card',
      btnId: 'pw-btn-card',
      halfW: 100,
      defaultOrigin: [138, 276],
      labels: ['Confirm check-in', 'Done'],
      bake: bakeCard01
    },
    {
      id: 'bar',
      mode: 1,
      width: 368,
      height: 118,
      radius: 22,
      canvasId: 'pw-canvas-bar',
      shellId: 'pw-shell-bar',
      btnId: 'pw-btn-bar',
      halfW: 0,
      defaultOrigin: [184, 59],
      labels: ['Ship Now', 'Rollback'],
      bake: bakeBar02
    },
    {
      id: 'switch',
      mode: 2,
      width: 336,
      height: 196,
      radius: 24,
      canvasId: 'pw-canvas-switch',
      shellId: 'pw-shell-switch',
      btnId: 'pw-btn-switch',
      halfW: 0,
      defaultOrigin: [262, 146],
      labels: ['Dark', 'Light'],
      bake: bakeSwitch03
    },
    {
      id: 'console',
      mode: 3,
      width: 368,
      height: 232,
      radius: 22,
      canvasId: 'pw-canvas-console',
      shellId: 'pw-shell-console',
      btnId: 'pw-btn-console',
      halfW: 0,
      defaultOrigin: [184, 194],
      labels: ['Run Synthesis Wave', 'Reset Cycle'],
      bake: bakeConsole04
    },
    {
      id: 'disc',
      mode: 4,
      width: 264,
      height: 264,
      radius: 132,
      canvasId: 'pw-canvas-disc',
      shellId: 'pw-shell-disc',
      btnId: 'pw-btn-disc',
      halfW: 0,
      defaultOrigin: [132, 132],
      labels: ['▶', '❚❚'],
      bake: bakeDisc05
    }
  ];

  const surfaces: PixelWaveSurface[] = [];
  for (const cfg of configs) {
    const canvas = document.getElementById(cfg.canvasId) as HTMLCanvasElement | null;
    const shell = document.getElementById(cfg.shellId);
    const btn = document.getElementById(cfg.btnId) as HTMLButtonElement | null;
    if (canvas && shell && btn) {
      surfaces.push(new PixelWaveSurface(cfg, canvas, shell, btn, studio, audio));
    }
  }
  if (!surfaces.length) return;

  // Spectrum switcher
  document.querySelectorAll<HTMLButtonElement>('[data-pw-spectrum]').forEach(btn => {
    btn.addEventListener('click', () => {
      const sp = btn.getAttribute('data-pw-spectrum') as SpectrumKey | null;
      if (!sp || !SPECTRUMS[sp]) return;
      studio.spectrum = sp;
      document.querySelectorAll<HTMLButtonElement>('[data-pw-spectrum]').forEach(b => {
        const on = b.getAttribute('data-pw-spectrum') === sp;
        b.classList.toggle('is-active', on);
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      // Immediately fire a preview splash on Style 01 so user sees the new spectrum crash on the borders!
      surfaces[0]?.trigger(performance.now() * 0.001);
    });
  });

  // Pixel Size slider (3.0 .. 7.0 px, default 4.6px)
  const pxInp = document.getElementById('pw-px-input') as HTMLInputElement | null;
  const pxVal = document.getElementById('pw-px-val');
  if (pxInp) {
    pxInp.addEventListener('input', () => {
      studio.pixelSize = parseFloat(pxInp.value);
      if (pxVal) pxVal.textContent = `${studio.pixelSize.toFixed(1)}px`;
      surfaces.forEach(s => s.markDirty());
    });
  }

  // Wave Speed slider
  const speedInp = document.getElementById('pw-speed-input') as HTMLInputElement | null;
  const speedVal = document.getElementById('pw-speed-val');
  if (speedInp) {
    speedInp.addEventListener('input', () => {
      studio.speed = parseFloat(speedInp.value);
      if (speedVal) speedVal.textContent = `${studio.speed.toFixed(1)}×`;
    });
  }

  // Cascade All button
  const cascadeBtn = document.getElementById('pw-trigger-all');
  if (cascadeBtn) {
    cascadeBtn.addEventListener('click', () => {
      surfaces.forEach((s, i) => {
        scope.delay(() => s.trigger(performance.now() * 0.001), i * 190);
      });
    });
  }

  // Auto-Loop Demo toggle (cycles waves smoothly so user can inspect all 5 styles hands-free)
  const loopBtn = document.getElementById('pw-loop-toggle');
  if (loopBtn) {
    loopBtn.addEventListener('click', () => {
      studio.autoLoop = !studio.autoLoop;
      loopBtn.classList.toggle('is-active', studio.autoLoop);
      loopBtn.setAttribute('aria-pressed', studio.autoLoop ? 'true' : 'false');
      loopBtn.textContent = studio.autoLoop ? 'Loop: ON' : 'Loop: OFF';
      audio.click();
    });
  }

  // Sound toggle
  const soundBtn = document.getElementById('pw-sound-toggle');
  if (soundBtn) {
    soundBtn.addEventListener('click', () => {
      studio.sound = !studio.sound;
      audio.setEnabled(studio.sound);
      soundBtn.classList.toggle('is-active', studio.sound);
      soundBtn.setAttribute('aria-pressed', studio.sound ? 'true' : 'false');
      soundBtn.textContent = studio.sound ? 'SFX: ON' : 'SFX: OFF';
      if (studio.sound) audio.click();
    });
  }

  // Per-card quick actions (Trigger, PNG, JSON)
  document.querySelectorAll<HTMLButtonElement>('[data-pw-action]').forEach(btn => {
    btn.addEventListener('click', () => {
      const action = btn.getAttribute('data-pw-action');
      const target = btn.getAttribute('data-pw-target') as ArchetypeId | null;
      const surf = surfaces.find(s => s.cfg.id === target);
      if (!surf) return;

      if (action === 'trigger') {
        surf.trigger(performance.now() * 0.001);
      } else if (action === 'png') {
        const a = document.createElement('a');
        a.download = `streamflex-pixel-wave-${surf.cfg.id}-${studio.spectrum}.png`;
        a.href = surf.exportPNG();
        a.click();
        audio.click();
      } else if (action === 'json') {
        const payload = JSON.stringify({
          archetype: surf.cfg.id,
          spectrum: studio.spectrum,
          pixelSizePx: studio.pixelSize,
          waveSpeed: studio.speed,
          dimensions: { width: surf.cfg.width, height: surf.cfg.height, radius: surf.cfg.radius }
        }, null, 2);
        const orig = btn.textContent || 'JSON';
        navigator.clipboard?.writeText(payload).catch(() => {});
        btn.textContent = 'COPIED';
        audio.click();
        scope.delay(() => { btn.textContent = orig; }, 1300);
      }
    });
  });

  // Hero dock shortcut
  const jumpBtn = document.getElementById('js-jump-pixel-wave');
  if (jumpBtn) {
    jumpBtn.addEventListener('click', () => {
      section.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  }

  // IntersectionObserver visibility gating + opening crash demo on Style 01
  let inView = true;
  let hasIntroPlayed = false;
  if ('IntersectionObserver' in window) {
    const io = scope.observe(IntersectionObserver, entries => {
      entries.forEach(entry => {
        inView = entry.isIntersecting;
        if (inView && !hasIntroPlayed && entry.intersectionRatio > 0.15) {
          hasIntroPlayed = true;
          scope.delay(() => {
            if (!surfaces[0].active) surfaces[0].trigger(performance.now() * 0.001);
          }, 360);
        }
      });
    }, { threshold: [0, 0.2] });
    io.observe(section);
  }

  let lastMs = performance.now();
  let autoLoopAccum = 0;
  let autoLoopIdx = 0;

  function raf(nowMs: number) {
    const dt = Math.min(0.05, Math.max(0.001, (nowMs - lastMs) * 0.001));
    lastMs = nowMs;
    const nowSec = nowMs * 0.001;

    if (inView) {
      if (studio.autoLoop) {
        autoLoopAccum += dt;
        if (autoLoopAccum >= 1.45) {
          autoLoopAccum = 0;
          surfaces[autoLoopIdx % surfaces.length].trigger(nowSec);
          autoLoopIdx += 1;
        }
      }
      for (let i = 0; i < surfaces.length; i++) {
        surfaces[i].render(nowSec, dt);
      }
    }
    scope.frame(raf);
  }
  scope.frame(raf);
}


initPixelWaveShowcase();
}
