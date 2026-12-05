// Ported from fo9c/fo9c.me @ d2c06fd. DOM effects are disposed on Vue route changes.
  const FT_FLUID_DEFAULTS = {
    pattern: 0,   // locked: 0=液膜
    palette: 0,   // locked: 0=棱镜
    intensity: 38,// locked: 38%
    fade: 30,     // locked: 30%
    trail: 50,    // locked: 50%
    curl: 10,     // locked: 10%
    prism: 50     // locked: 50%
  };

  function deriveFluidPhysics(cfg) {
    const f = cfg.fade / 100;  // 0=slowest fade (0.993), 1=fastest fade (0.946)
    const t = cfg.trail / 100; // 0=razor thin, 1=wide silk wave
    const c = cfg.curl / 100;  // 0=laminar, 1=turbulent eddies
    const p = cfg.prism / 100; // 0=clean edge, 1=intense RGB split
    const g = cfg.intensity / 100;
    return {
      dyeDissip: 0.993 - f * 0.047,
      velDissip: 0.993 - f * 0.041,
      radiusMin: 0.00035 + t * 0.00185,
      radiusMax: 0.00100 + t * 0.00380,
      curl: 4.0 + c * 40.0,
      forceScale: 17.5 + t * 10.5,
      prismGain: p * 1.85,
      intensityGain: 0.14 + g * 0.96
    };
  }

  const FT_QUAD_VERT = `
    attribute vec2 aPos;
    varying vec2 vUv;
    void main() {
      vUv = aPos * 0.5 + 0.5;
      gl_Position = vec4(aPos, 0.0, 1.0);
    }
  `;

  // Inject tight, velocity-aligned directional jet along segment uPrev -> uPoint (never a huge circular puff)
  const FT_NS_SPLAT_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uTarget;
    uniform float uAspect;
    uniform vec2 uPrev;
    uniform vec2 uPoint;
    uniform vec3 uValue;
    uniform float uRadius;
    uniform float uPacked;

    vec4 unpackState(vec4 s) {
      return uPacked > 0.5 ? (s * 2.0 - 1.0) : s;
    }
    vec4 packState(vec4 s) {
      return uPacked > 0.5 ? clamp(s * 0.5 + 0.5, 0.0, 1.0) : s;
    }

    void main() {
      vec2 asp = vec2(uAspect, 1.0);
      vec2 a = uPrev * asp;
      vec2 b = uPoint * asp;
      vec2 p = vUv * asp;
      vec2 ba = b - a;
      float ba2 = dot(ba, ba);
      float t = ba2 > 0.0000001 ? clamp(dot(p - a, ba) / ba2, 0.0, 1.0) : 0.0;
      vec2 diff = p - (a + ba * t);
      float d2 = dot(diff, diff);
      float splat = exp(-d2 / max(uRadius, 0.00008));

      vec4 base = unpackState(texture2D(uTarget, vUv));
      vec4 next = base + vec4(uValue * splat, 0.0);
      if (uPacked > 0.5) {
        next.xyz = clamp(next.xyz, vec3(-1.0), vec3(1.0));
      }
      gl_FragColor = packState(next);
    }
  `;

  // Scalar vorticity (curl) of the velocity field
  const FT_NS_CURL_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uVelocity;
    uniform vec2 uTexel;
    uniform float uPacked;

    vec2 sampleVel(vec2 uv) {
      vec2 v = texture2D(uVelocity, uv).xy;
      return uPacked > 0.5 ? (v * 2.0 - 1.0) : v;
    }

    void main() {
      float L = sampleVel(vUv - vec2(uTexel.x, 0.0)).y;
      float R = sampleVel(vUv + vec2(uTexel.x, 0.0)).y;
      float T = sampleVel(vUv + vec2(0.0, uTexel.y)).x;
      float B = sampleVel(vUv - vec2(0.0, uTexel.y)).x;
      float vort = 0.5 * ((R - L) - (T - B));
      float outV = uPacked > 0.5 ? clamp(vort * 0.5 + 0.5, 0.0, 1.0) : vort;
      gl_FragColor = vec4(outV, 0.0, 0.0, 1.0);
    }
  `;

  // Vorticity confinement: curls fluid jets into silky Lusion-style liquid tendrils & folded eddies
  const FT_NS_VORTICITY_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uVelocity;
    uniform sampler2D uCurl;
    uniform vec2 uTexel;
    uniform float uCurlStrength;
    uniform float uDt;
    uniform float uPacked;

    float sampleCurl(vec2 uv) {
      float c = texture2D(uCurl, uv).x;
      return uPacked > 0.5 ? (c * 2.0 - 1.0) : c;
    }

    void main() {
      float L = sampleCurl(vUv - vec2(uTexel.x, 0.0));
      float R = sampleCurl(vUv + vec2(uTexel.x, 0.0));
      float T = sampleCurl(vUv + vec2(0.0, uTexel.y));
      float B = sampleCurl(vUv - vec2(0.0, uTexel.y));
      float C = sampleCurl(vUv);

      vec2 force = 0.5 * vec2(abs(T) - abs(B), abs(L) - abs(R));
      force /= (length(force) + 0.0001);
      force *= uCurlStrength * C;
      force.y *= -1.0;

      vec2 vel = texture2D(uVelocity, vUv).xy;
      if (uPacked > 0.5) vel = vel * 2.0 - 1.0;
      vel += force * uDt;
      vel = clamp(vel, vec2(-3.0), vec2(3.0));
      if (uPacked > 0.5) vel = clamp(vel * 0.5 + 0.5, 0.0, 1.0);
      gl_FragColor = vec4(vel, 0.0, 1.0);
    }
  `;

  // Divergence of velocity field with soft reflective walls
  const FT_NS_DIVERGENCE_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uVelocity;
    uniform vec2 uTexel;
    uniform float uPacked;

    vec2 sampleVel(vec2 uv) {
      vec2 v = texture2D(uVelocity, uv).xy;
      return uPacked > 0.5 ? (v * 2.0 - 1.0) : v;
    }

    void main() {
      vec2 uvL = vUv - vec2(uTexel.x, 0.0);
      vec2 uvR = vUv + vec2(uTexel.x, 0.0);
      vec2 uvT = vUv + vec2(0.0, uTexel.y);
      vec2 uvB = vUv - vec2(0.0, uTexel.y);

      vec2 C = sampleVel(vUv);
      float L = uvL.x < 0.0 ? -C.x : sampleVel(uvL).x;
      float R = uvR.x > 1.0 ? -C.x : sampleVel(uvR).x;
      float T = uvT.y > 1.0 ? -C.y : sampleVel(uvT).y;
      float B = uvB.y < 0.0 ? -C.y : sampleVel(uvB).y;

      float div = 0.5 * (R - L + T - B);
      float outD = uPacked > 0.5 ? clamp(div * 0.5 + 0.5, 0.0, 1.0) : div;
      gl_FragColor = vec4(outD, 0.0, 0.0, 1.0);
    }
  `;

  // Warm-start pressure damping
  const FT_NS_CLEAR_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uTexture;
    uniform float uValue;
    uniform float uPacked;

    void main() {
      float p = texture2D(uTexture, vUv).x;
      if (uPacked > 0.5) p = p * 2.0 - 1.0;
      p *= uValue;
      if (uPacked > 0.5) p = clamp(p * 0.5 + 0.5, 0.0, 1.0);
      gl_FragColor = vec4(p, 0.0, 0.0, 1.0);
    }
  `;

  // Jacobi iterative pressure Poisson solver
  const FT_NS_PRESSURE_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uPressure;
    uniform sampler2D uDivergence;
    uniform vec2 uTexel;
    uniform float uPacked;

    float sampleP(vec2 uv) {
      float p = texture2D(uPressure, uv).x;
      return uPacked > 0.5 ? (p * 2.0 - 1.0) : p;
    }

    void main() {
      float L = sampleP(vUv - vec2(uTexel.x, 0.0));
      float R = sampleP(vUv + vec2(uTexel.x, 0.0));
      float T = sampleP(vUv + vec2(0.0, uTexel.y));
      float B = sampleP(vUv - vec2(0.0, uTexel.y));
      float div = texture2D(uDivergence, vUv).x;
      if (uPacked > 0.5) div = div * 2.0 - 1.0;

      float pressure = (L + R + B + T - div) * 0.25;
      if (uPacked > 0.5) pressure = clamp(pressure * 0.5 + 0.5, 0.0, 1.0);
      gl_FragColor = vec4(pressure, 0.0, 0.0, 1.0);
    }
  `;

  // Subtract pressure gradient -> guarantees divergence-free incompressible swirling fluid!
  const FT_NS_GRAD_SUB_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uPressure;
    uniform sampler2D uVelocity;
    uniform vec2 uTexel;
    uniform float uPacked;

    float sampleP(vec2 uv) {
      float p = texture2D(uPressure, uv).x;
      return uPacked > 0.5 ? (p * 2.0 - 1.0) : p;
    }

    void main() {
      float L = sampleP(vUv - vec2(uTexel.x, 0.0));
      float R = sampleP(vUv + vec2(uTexel.x, 0.0));
      float T = sampleP(vUv + vec2(0.0, uTexel.y));
      float B = sampleP(vUv - vec2(0.0, uTexel.y));
      vec2 vel = texture2D(uVelocity, vUv).xy;
      if (uPacked > 0.5) vel = vel * 2.0 - 1.0;

      vel -= vec2(R - L, T - B) * 0.5;
      if (uPacked > 0.5) vel = clamp(vel * 0.5 + 0.5, 0.0, 1.0);
      gl_FragColor = vec4(vel, 0.0, 1.0);
    }
  `;

  // Semi-Lagrangian backward advection (velocity in UV/sec -> 1:1 identical transport for vel & high-res dye!)
  const FT_NS_ADVECT_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uVelocity;
    uniform sampler2D uSource;
    uniform float uDt;
    uniform float uDissipation;
    uniform float uVelPacked;
    uniform float uSrcPacked;
    uniform float uDecayBias;

    void main() {
      vec2 vel = texture2D(uVelocity, vUv).xy;
      if (uVelPacked > 0.5) vel = vel * 2.0 - 1.0;

      vec2 coord = clamp(vUv - uDt * vel, vec2(0.001), vec2(0.999));
      vec4 src = texture2D(uSource, coord);
      if (uSrcPacked > 0.5) {
        vec4 s = (src * 2.0 - 1.0) * uDissipation;
        if (length(s.xy) < 0.008) s.xy = vec2(0.0);
        gl_FragColor = vec4(clamp(s.xyz * 0.5 + 0.5, 0.0, 1.0), 1.0);
      } else {
        vec3 s = max(vec3(0.0), src.rgb * uDissipation - vec3(uDecayBias));
        gl_FragColor = vec4(s, 1.0);
      }
    }
  `;

  // Full-DPR Display Pass: Strictly Inside-Letter Lusion Fluid (Mode 02) + Code-Style Shaders & Theme Spectra
  // - 100% hard-clipped inside hollow letterforms & refracted RGB-split outlines (zero exterior spill)
  // - 6 patterns: 0=Lusion液膜, 1=点阵码(Live Code Matrix), 2=电路迹(PCB Bus Traces),
  //               3=扫描线(CRT Terminal Scanlines), 4=等高线(CAD Contours), 5=丝纹(Silk Marbling)
  // - 6 spectra:  0=棱镜, 1=终端绿, 2=暖纸墨, 3=银盐, 4=蓝图青, 5=琥珀屏
  // - Interleaved Gradient Noise (IGN) dithering eliminates 8-bit dark-gradient banding
  const FT_NS_DISPLAY_FRAG = `
    precision highp float;
    varying vec2 vUv;

    uniform sampler2D uDye;
    uniform sampler2D uVelocity;
    uniform sampler2D uMask;
    uniform vec2 uDyeTexel;
    uniform float uTime;
    uniform int uPattern;
    uniform int uPalette;
    uniform float uPrism;
    uniform float uIntensity;
    uniform float uAmpVis;
    uniform float uVelPacked;

    float hash21(vec2 p) {
      return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
    }

    vec3 sampleSpectrum(float t, int pal) {
      float p = fract(t) * 4.0;
      vec3 c0; vec3 c1; vec3 c2; vec3 c3;
      if (pal == 0) {
        // 棱镜 (Lusion Optical Prism: Royal Cobalt -> Ice Cyan -> Fiery Amber -> Crimson)
        c0 = vec3(0.05, 0.24, 1.00);
        c1 = vec3(0.02, 0.85, 0.99);
        c2 = vec3(1.00, 0.42, 0.09);
        c3 = vec3(0.98, 0.12, 0.24);
      } else if (pal == 1) {
        // 终端绿 (Terminal Phosphor Emerald: Forest Dark -> #22C55E -> Crisp Mint -> Warm Bone)
        c0 = vec3(0.05, 0.36, 0.20);
        c1 = vec3(0.13, 0.77, 0.37);
        c2 = vec3(0.54, 0.94, 0.68);
        c3 = vec3(0.92, 0.94, 0.90);
      } else if (pal == 2) {
        // 暖纸墨 (Warm Editorial Paper & Brass: Charcoal -> Olive Ash -> Champagne Brass -> #F4F2EE)
        c0 = vec3(0.28, 0.31, 0.27);
        c1 = vec3(0.76, 0.68, 0.54);
        c2 = vec3(0.95, 0.93, 0.89);
        c3 = vec3(0.46, 0.53, 0.47);
      } else if (pal == 3) {
        // 银盐 (Darkroom Silver Halide: Obsidian Slate -> Brushed Silver -> Platinum -> Cool Steel)
        c0 = vec3(0.26, 0.28, 0.32);
        c1 = vec3(0.78, 0.80, 0.84);
        c2 = vec3(0.96, 0.95, 0.93);
        c3 = vec3(0.44, 0.49, 0.57);
      } else if (pal == 4) {
        // 蓝图青 (CAD Blueprint: Deep Navy -> Engineering Cobalt -> Ice Cyan -> Frost White)
        c0 = vec3(0.08, 0.24, 0.62);
        c1 = vec3(0.16, 0.52, 0.96);
        c2 = vec3(0.24, 0.82, 0.98);
        c3 = vec3(0.88, 0.93, 0.98);
      } else {
        // 琥珀屏 (CRT Amber Terminal: Deep Umber -> Burnt Amber -> CRT Gold -> Soft Ivory)
        c0 = vec3(0.56, 0.22, 0.05);
        c1 = vec3(0.92, 0.48, 0.08);
        c2 = vec3(1.00, 0.78, 0.28);
        c3 = vec3(0.99, 0.94, 0.80);
      }
      if (p < 1.0) return mix(c0, c1, smoothstep(0.0, 1.0, p));
      if (p < 2.0) return mix(c1, c2, smoothstep(0.0, 1.0, p - 1.0));
      if (p < 3.0) return mix(c2, c3, smoothstep(0.0, 1.0, p - 2.0));
      return mix(c3, c0, smoothstep(0.0, 1.0, p - 3.0));
    }

    void main() {
      vec2 maskUv = vec2(vUv.x, 1.0 - vUv.y);

      // Sample Navier-Stokes velocity & high-res fluid dye
      vec2 vel = texture2D(uVelocity, vUv).xy;
      if (uVelPacked > 0.5) vel = vel * 2.0 - 1.0;
      float speed = length(vel);

      vec3 dyeC = texture2D(uDye, vUv).rgb;
      float dens = clamp(dyeC.r, 0.0, 1.8);
      float flowPhase = dyeC.g;

      // Wide 9-tap Sobel surface normal on fluid heightfield
      vec2 tx = uDyeTexel * 2.2;
      float dTL = texture2D(uDye, vUv + vec2(-tx.x,  tx.y)).r;
      float dT  = texture2D(uDye, vUv + vec2( 0.0,   tx.y)).r;
      float dTR = texture2D(uDye, vUv + vec2( tx.x,  tx.y)).r;
      float dL  = texture2D(uDye, vUv + vec2(-tx.x,  0.0 )).r;
      float dR  = texture2D(uDye, vUv + vec2( tx.x,  0.0 )).r;
      float dBL = texture2D(uDye, vUv + vec2(-tx.x, -tx.y)).r;
      float dB  = texture2D(uDye, vUv + vec2( 0.0,  -tx.y)).r;
      float dBR = texture2D(uDye, vUv + vec2( tx.x, -tx.y)).r;

      float gx = (dTR + 2.0 * dR + dBR) - (dTL + 2.0 * dL + dBL);
      float gy = (dTL + 2.0 * dT + dTR) - (dBL + 2.0 * dB + dBR);
      vec2 grad = vec2(gx, gy) * 0.25;
      float slope = length(grad);

      // Screen-space UV refraction & RGB chromatic prism split on letter outlines (y flipped for maskUv)
      float fluidEnergy = smoothstep(0.015, 0.36, dens * 0.8 + slope * 2.4 + speed * 0.14);
      float pScale = clamp(uPrism, 0.0, 2.0);
      vec2 dispMask = vec2(grad.x * 0.0068 + vel.x * 0.0022, -(grad.y * 0.0068 + vel.y * 0.0022)) * fluidEnergy * (0.35 + 0.65 * pScale);
      float dLen = length(dispMask);
      if (dLen > 0.0052) dispMask *= (0.0052 / dLen);

      vec2 chromaShift = vec2(grad.x * 0.0048 + vel.x * 0.0018, -(grad.y * 0.0048 + vel.y * 0.0018)) * fluidEnergy * pScale;
      float cLen = length(chromaShift);
      if (cLen > 0.0048) chromaShift *= (0.0048 / cLen);

      vec2 refractUv = clamp(maskUv - dispMask, vec2(0.001), vec2(0.999));

      // Base unrefracted mask + 3-channel RGB-split stroke samples
      vec3 baseMask = texture2D(uMask, maskUv).rgb;
      float fillM = max(baseMask.r, texture2D(uMask, refractUv).r * fluidEnergy * 0.92);
      float restStrokeM = baseMask.g;
      float accentM = baseMask.b;

      float sR = texture2D(uMask, clamp(refractUv + chromaShift, vec2(0.001), vec2(0.999))).g;
      float sG = texture2D(uMask, refractUv).g;
      float sB = texture2D(uMask, clamp(refractUv - chromaShift, vec2(0.001), vec2(0.999))).g;
      float strokeAny = max(restStrokeM, max(sR, max(sG, sB)));

      // Mode 02: strictly hard-clipped 100% inside hollow letterforms & refracted strokes
      if (fillM < 0.004 && strokeAny < 0.004) {
        gl_FragColor = vec4(0.0);
        return;
      }

      // 3D liquid surface normal, Fresnel grazing reflection & dual specular highlights
      vec3 N = normalize(vec3(-grad * 22.0, 1.0));
      float fresnel = pow(max(1.0 - max(N.z, 0.0), 0.0), 1.8);
      float spec1 = pow(max(dot(N, normalize(vec3(0.35, 0.58, 0.74))), 0.0), 28.0);
      float spec2 = pow(max(dot(N, normalize(vec3(-0.48, -0.34, 0.81))), 0.0), 18.0);
      float spec = (spec1 * 0.95 + spec2 * 0.45) * smoothstep(0.014, 0.16, slope);

      // RGB dispersion across the fluid volume itself
      vec2 dyeDisp = (grad * 0.022 + vel * 0.009) * (0.4 + 0.6 * pScale);
      float dyR = clamp(texture2D(uDye, clamp(vUv + dyeDisp * 1.15, 0.001, 0.999)).r, 0.0, 1.5);
      float dyB = clamp(texture2D(uDye, clamp(vUv - dyeDisp * 1.15, 0.001, 0.999)).r, 0.0, 1.5);
      float chromaEdge = abs(dyR - dyB);

      // Continuous directional optical phase along liquid curls
      float ang = atan(grad.y, grad.x) * 0.15915;
      float phase = flowPhase * 0.58 + dens * 0.55 + slope * 1.9 + ang * 0.85 - uTime * 0.04;

      // Pattern modulation strictly driven by Navier-Stokes fluid flow
      float oilBody = smoothstep(0.04, 0.42, dens);
      float ridgeMask = smoothstep(0.012, 0.24, fresnel * 0.95 + slope * 1.65 + chromaEdge * 0.95) * smoothstep(0.015, 0.18, dens);
      float coreBlack = smoothstep(0.32, 0.98, dens) * (1.0 - clamp(fresnel * 1.25, 0.0, 1.0));
      float patternBoost = 0.0;

      if (uPattern == 1) {
        // 点阵码 (Code Matrix): procedural 3x4 micro-bitmap terminal glyphs woken by the fluid wave
        vec2 cellSize = vec2(10.0, 13.0);
        vec2 cellId = floor(gl_FragCoord.xy / cellSize);
        vec2 cellUv = fract(gl_FragCoord.xy / cellSize);
        float cellRand = hash21(cellId);
        // Quantized live code flip driven by fluid motion & density
        float flipTick = floor(uTime * 4.5 + cellRand * 9.0 + dens * 6.5);
        vec2 subPx = floor(cellUv * vec2(3.0, 4.0));
        float bitOn = step(0.42 - min(0.24, dens * 0.22), hash21(cellId * 1.37 + subPx * 19.3 + vec2(flipTick * 0.73, flipTick * 1.19)));
        float gutter = step(0.14, cellUv.x) * step(cellUv.x, 0.86) * step(0.12, cellUv.y) * step(cellUv.y, 0.88);
        float subGap = step(0.16, fract(cellUv.x * 3.0)) * step(0.16, fract(cellUv.y * 4.0));
        float glyph = bitOn * gutter * subGap;
        float active = smoothstep(0.03, 0.24, dens);
        ridgeMask = clamp(ridgeMask * 0.22 + glyph * active * (0.72 + 0.55 * dens), 0.0, 1.0);
        coreBlack = coreBlack * (1.0 - glyph * 0.92);
        phase += cellRand * 0.22;
        patternBoost = glyph * active * 0.42;
      } else if (uPattern == 2) {
        // 电路迹 (PCB Circuit Traces): crisp 90deg/45deg copper bus lines + solder-pad vias pulsing with flow
        vec2 tileCoord = gl_FragCoord.xy / 22.0;
        vec2 tileId = floor(tileCoord);
        vec2 tileUv = fract(tileCoord) - 0.5;
        float h = hash21(tileId);
        float dLine = 1.0;
        if (h < 0.34) {
          dLine = min(abs(tileUv.x), abs(tileUv.y));
        } else if (h < 0.68) {
          float diag = h < 0.51 ? (tileUv.x + tileUv.y) : (tileUv.x - tileUv.y);
          dLine = min(abs(diag) * 0.7071, abs(tileUv.x) + step(0.0, tileUv.y) * 0.5);
        } else {
          float padRing = abs(length(tileUv) - 0.23);
          float bus = min(abs(tileUv.x), abs(tileUv.y));
          dLine = min(padRing, max(bus, 0.22 - length(tileUv)));
        }
        float trace = 1.0 - smoothstep(0.042, 0.092, dLine);
        float pulse = 0.55 + 0.45 * sin((tileId.x * 0.65 - tileId.y * 0.55) - uTime * 5.0 + flowPhase * 9.0 + dens * 5.0);
        float active = smoothstep(0.03, 0.24, dens);
        float circuit = trace * pulse * active;
        ridgeMask = clamp(ridgeMask * 0.26 + circuit * 1.15, 0.0, 1.0);
        coreBlack = coreBlack * (1.0 - circuit * 0.90);
        patternBoost = circuit * 0.44;
      } else if (uPattern == 3) {
        // 扫描线 (CRT Terminal Scanlines + Velocity Data-Bar Slip)
        float scanLine = 0.55 + 0.45 * sin(gl_FragCoord.y * 1.5708);
        float grille = 0.80 + 0.20 * sin(gl_FragCoord.x * 2.0944);
        float bandId = floor(gl_FragCoord.y / 14.0);
        float bandHash = hash21(vec2(bandId, floor(uTime * 6.0 + dens * 4.0)));
        float dataBar = step(0.76, bandHash) * smoothstep(0.05, 0.32, dens + speed * 0.25);
        float active = smoothstep(0.03, 0.24, dens);
        float crt = (scanLine * grille * (0.48 + 0.68 * ridgeMask) + dataBar * 0.72) * active;
        ridgeMask = clamp(crt, 0.0, 1.0);
        coreBlack = coreBlack * (1.0 - dataBar * 0.80) * (0.45 + 0.55 * scanLine);
        phase += dataBar * 0.16;
        patternBoost = (dataBar * 0.38 + scanLine * active * 0.14);
      } else if (uPattern == 4) {
        // 等高线 (CAD Topographic Flow Contours): crisp luminous iso-lines carved through obsidian ink
        float contourVal = dens * 7.5 + slope * 2.6 + flowPhase * 1.4;
        float band = abs(fract(contourVal) - 0.5);
        float isoLine = (1.0 - smoothstep(0.02, 0.14, band)) * smoothstep(0.04, 0.22, dens);
        ridgeMask = clamp(ridgeMask * 0.35 + isoLine * 1.05, 0.0, 1.0);
        coreBlack = coreBlack * (1.0 - isoLine * 0.85);
        patternBoost = isoLine * 0.36;
      } else if (uPattern == 5) {
        // 丝纹 (Liquid Silk Marbling): fine interference ribbons flowing with fluid curls
        float waveA = 0.5 + 0.5 * sin(phase * 18.85 + dens * 12.0 + (vUv.x * 16.0 - vUv.y * 12.0));
        float waveB = 0.5 + 0.5 * sin(flowPhase * 22.0 - slope * 28.0 + ang * 12.56);
        float silk = pow(waveA * waveB, 1.35) * smoothstep(0.03, 0.24, dens);
        ridgeMask = clamp(ridgeMask * 0.72 + silk * 0.92, 0.0, 1.0);
        phase += silk * 0.26;
        patternBoost = silk * 0.22;
      }

      vec3 obsidian = vec3(0.008, 0.009, 0.013);
      vec3 prism = sampleSpectrum(phase, uPalette);
      vec3 prismWarm = sampleSpectrum(phase + 0.18, uPalette);
      vec3 edgeA = sampleSpectrum(0.56, uPalette); // warm/bright split edge
      vec3 edgeB = sampleSpectrum(0.20, uPalette); // cool/deep split edge

      // Anti-aliasing invariant role decoding from Canvas2D 'lighten' B-channel:
      // stem=0.00, ext=0.25, amp=0.55, dot=1.00
      float cov = max(baseMask.r, baseMask.g);
      float role = cov > 0.004 ? clamp(accentM / cov, 0.0, 1.0) : 0.0;
      float isDot = smoothstep(0.78, 0.92, role);
      float isAmp = smoothstep(0.42, 0.52, role) * (1.0 - isDot);
      float isExt = smoothstep(0.14, 0.24, role) * (1.0 - smoothstep(0.42, 0.52, role));

      float ampFactor = mix(1.0, clamp(uAmpVis, 0.18, 1.0), isAmp);
      float vis = clamp(uIntensity, 0.10, 1.25);

      // Finalized typography aesthetic: ultra-fine hollow wireframe (极细线雕) + solid emerald circle (翡翠实圆)
      vec3 restStrokeCol = mix(vec3(0.957, 0.949, 0.933), vec3(0.133, 0.773, 0.369), isAmp * 0.34);
      float restStrokeAlpha = mix(mix(0.25, 0.14, isExt), 0.17 * ampFactor, isAmp);

      vec3 outCol = vec3(0.0);
      float outAlpha = 0.0;

      // 1) Solid emerald punctuation circle (.) with tactile phosphor flare on hover/click sweep
      if (isDot > 0.5 && (fillM > 0.004 || strokeAny > 0.004)) {
        float dotReact = smoothstep(0.014, 0.26, dens * 1.15 + slope * 2.8 + speed * 0.22);
        vec3 emeraldBase = vec3(0.133, 0.773, 0.369);
        vec3 emeraldFlare = mix(vec3(0.46, 0.96, 0.66), vec3(0.94, 1.00, 0.96), dotReact * 0.72);
        vec3 dotCol = mix(emeraldBase, emeraldFlare, dotReact);
        dotCol = mix(dotCol, clamp(emeraldFlare + prism * 0.35, 0.0, 1.2), dotReact * strokeAny * 0.45);
        float dotCov = max(baseMask.r, strokeAny * (0.45 + 0.55 * dotReact));
        outCol = dotCol;
        outAlpha = clamp(mix(0.86, 1.0, dotReact) * dotCov, 0.0, 1.0);
      } else {
        // 2) Letter interior: darkroom obsidian fluid + optical folds (100% hollow at rest)
        if (fillM > 0.004) {
          float innerFold = clamp(ridgeMask * (1.0 - coreBlack * 0.66) * 1.12, 0.0, 1.0);
          vec3 fluidCol = mix(obsidian, prism * (0.74 + patternBoost) * vis + vec3(0.24, 0.28, 0.36) * spec * vis, innerFold);
          fluidCol += (edgeA * dyR * 0.14 + edgeB * dyB * 0.18) * innerFold * clamp(pScale, 0.2, 1.4) * vis;
          float fluidA = clamp((oilBody * 0.72 + innerFold * 0.46) * (0.42 + 0.58 * vis), 0.0, 0.90) * fillM * ampFactor;
          outCol = fluidCol;
          outAlpha = fluidA;
        }

        // 3) Velocity-displaced RGB chromatic-split hairline border
        if (strokeAny > 0.004) {
          float borderReact = smoothstep(0.018, 0.35, dens * 0.82 + slope * 2.6 + fresnel * 1.05 + chromaEdge * 1.3);
          vec3 splitEdge = edgeA * sR * 1.08
                         + mix(prismWarm, vec3(0.95, 0.97, 1.0), 0.32) * sG * 0.86
                         + edgeB * sB * 1.08;
          vec3 activeStrokeCol = clamp((splitEdge * (0.78 + 0.18 * pScale) + prism * 0.30 * strokeAny + vec3(0.55) * spec * strokeAny) * (0.42 + 0.68 * vis), 0.0, 1.25);

          float splitAlpha = clamp(max(sR, max(sG, sB)), 0.0, 1.0);
          float targetBorderA = splitAlpha * clamp(0.36 + 0.60 * vis, 0.0, 0.96) * ampFactor;
          float activeA = mix(restStrokeAlpha * restStrokeM, targetBorderA, borderReact);
          vec3 finalStrokeCol = mix(restStrokeCol, activeStrokeCol, borderReact);

          float nextA = activeA + outAlpha * (1.0 - activeA);
          outCol = nextA > 0.0001 ? (finalStrokeCol * activeA + outCol * outAlpha * (1.0 - activeA)) / nextA : finalStrokeCol;
          outAlpha = nextA;
        }
      }

      // Interleaved Gradient Noise (IGN) dither eliminates dark-gradient 8-bit banding
      if (outAlpha > 0.002) {
        float ign = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
        outCol = clamp(outCol + (ign - 0.5) * (1.8 / 255.0), 0.0, 1.0);
      }

      gl_FragColor = vec4(outCol, clamp(outAlpha, 0.0, 1.0));
    }
  `;

  export function mountFooterSignatures(footer, scope) {
    const stage = footer.querySelector('[data-ft-stage]');
    if (!stage) return;

    const canvas = stage.querySelector('[data-ft-fluid]');
    const poleL = stage.querySelector('[data-ft-pole-l]');
    const poleR = stage.querySelector('[data-ft-pole-r]');
    const ampBtn = stage.querySelector('[data-ft-amp]');
    if (!canvas || !canvas.getContext || !poleL || !poleR || !ampBtn) return;

    const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const ctxOpts = { alpha: true, premultipliedAlpha: false, antialias: true, powerPreference: 'high-performance' };
    let gl = canvas.getContext('webgl2', ctxOpts);
    const isWebGL2 = !!gl;
    if (!gl) {
      gl = canvas.getContext('webgl', ctxOpts) || canvas.getContext('experimental-webgl', ctxOpts);
    }
    if (!gl) return;
    scope.disposers.push(() => gl.getExtension('WEBGL_lose_context')?.loseContext());

    // Resolve best renderable float/half-float FBO format (falls back cleanly to packed 8-bit if needed)
    let fboInternalFmt = gl.RGBA;
    let fboTexType = gl.UNSIGNED_BYTE;
    let isFloatFbo = false;

    if (isWebGL2) {
      const floatExt = gl.getExtension('EXT_color_buffer_float');
      const halfFloatExt = gl.getExtension('EXT_color_buffer_half_float');
      if (floatExt || halfFloatExt) {
        fboInternalFmt = gl.RGBA16F;
        fboTexType = gl.HALF_FLOAT;
        isFloatFbo = true;
      }
    } else {
      const halfExt = gl.getExtension('OES_texture_half_float');
      const halfLinExt = gl.getExtension('OES_texture_half_float_linear');
      if (halfExt && halfLinExt) {
        fboInternalFmt = gl.RGBA;
        fboTexType = halfExt.HALF_FLOAT_OES;
        isFloatFbo = true;
      }
    }

    function compileShader(type, src) {
      const sh = gl.createShader(type);
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
        gl.deleteShader(sh);
        return null;
      }
      return sh;
    }

    function createProg(fSrc, uniformNames) {
      const vs = compileShader(gl.VERTEX_SHADER, FT_QUAD_VERT);
      const fs = compileShader(gl.FRAGMENT_SHADER, fSrc);
      if (!vs || !fs) return null;
      const prog = gl.createProgram();
      gl.attachShader(prog, vs);
      gl.attachShader(prog, fs);
      gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
        gl.deleteProgram(prog);
        return null;
      }
      const uniforms = {};
      uniformNames.forEach(n => { uniforms[n] = gl.getUniformLocation(prog, n); });
      return { prog, aPos: gl.getAttribLocation(prog, 'aPos'), u: uniforms };
    }

    const progs = {
      splat: createProg(FT_NS_SPLAT_FRAG, ['uTarget', 'uAspect', 'uPrev', 'uPoint', 'uValue', 'uRadius', 'uPacked']),
      curl: createProg(FT_NS_CURL_FRAG, ['uVelocity', 'uTexel', 'uPacked']),
      vort: createProg(FT_NS_VORTICITY_FRAG, ['uVelocity', 'uCurl', 'uTexel', 'uCurlStrength', 'uDt', 'uPacked']),
      div: createProg(FT_NS_DIVERGENCE_FRAG, ['uVelocity', 'uTexel', 'uPacked']),
      clear: createProg(FT_NS_CLEAR_FRAG, ['uTexture', 'uValue', 'uPacked']),
      press: createProg(FT_NS_PRESSURE_FRAG, ['uPressure', 'uDivergence', 'uTexel', 'uPacked']),
      grad: createProg(FT_NS_GRAD_SUB_FRAG, ['uPressure', 'uVelocity', 'uTexel', 'uPacked']),
      advect: createProg(FT_NS_ADVECT_FRAG, ['uVelocity', 'uSource', 'uDt', 'uDissipation', 'uVelPacked', 'uSrcPacked', 'uDecayBias']),
      display: createProg(FT_NS_DISPLAY_FRAG, ['uDye', 'uVelocity', 'uMask', 'uDyeTexel', 'uTime', 'uPattern', 'uPalette', 'uPrism', 'uIntensity', 'uAmpVis', 'uVelPacked'])
    };
    if (Object.values(progs).some(p => !p)) return;

    const maskCanvas = document.createElement('canvas');
    const maskCtx = maskCanvas.getContext('2d');
    if (!maskCtx) return;

    const quadBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, quadBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);

    const SIM_W = 256;
    const SIM_H = 128;
    const DYE_W = 512;
    const DYE_H = 256;

    function createFBO(w, h, internalFmt, type) {
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texImage2D(gl.TEXTURE_2D, 0, internalFmt, w, h, 0, gl.RGBA, type, null);

      const fbo = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
      const ok = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      if (!ok) {
        gl.deleteTexture(tex);
        gl.deleteFramebuffer(fbo);
        return null;
      }
      return { tex, fbo, w, h, texelX: 1 / w, texelY: 1 / h };
    }

    function createDoubleFBO(w, h, internalFmt, type) {
      const a = createFBO(w, h, internalFmt, type);
      const b = a ? createFBO(w, h, internalFmt, type) : null;
      if (!a || !b) return null;
      return {
        read: a,
        write: b,
        w,
        h,
        texelX: 1 / w,
        texelY: 1 / h,
        swap() {
          const t = this.read;
          this.read = this.write;
          this.write = t;
        }
      };
    }

    // Verify float FBO renderability; fall back cleanly to UNSIGNED_BYTE if driver rejects half-float FBO
    if (isFloatFbo) {
      const probe = createFBO(16, 16, fboInternalFmt, fboTexType);
      if (probe) {
        gl.deleteTexture(probe.tex);
        gl.deleteFramebuffer(probe.fbo);
      } else {
        fboInternalFmt = gl.RGBA;
        fboTexType = gl.UNSIGNED_BYTE;
        isFloatFbo = false;
      }
    }

    const packedSigned = isFloatFbo ? 0.0 : 1.0;
    const velocity = createDoubleFBO(SIM_W, SIM_H, fboInternalFmt, fboTexType);
    const pressure = createDoubleFBO(SIM_W, SIM_H, fboInternalFmt, fboTexType);
    const curlFbo = createFBO(SIM_W, SIM_H, fboInternalFmt, fboTexType);
    const divFbo = createFBO(SIM_W, SIM_H, fboInternalFmt, fboTexType);
    const dye = createDoubleFBO(DYE_W, DYE_H, fboInternalFmt, fboTexType);
    if (!velocity || !pressure || !curlFbo || !divFbo || !dye) return;

    function clearFluidBuffers() {
      const neutral = isFloatFbo ? 0.0 : 0.5;
      [velocity.read, velocity.write, pressure.read, pressure.write, curlFbo, divFbo].forEach(t => {
        gl.bindFramebuffer(gl.FRAMEBUFFER, t.fbo);
        gl.viewport(0, 0, t.w, t.h);
        gl.clearColor(neutral, neutral, 0.0, 1.0);
        gl.clear(gl.COLOR_BUFFER_BIT);
      });
      [dye.read, dye.write].forEach(t => {
        gl.bindFramebuffer(gl.FRAMEBUFFER, t.fbo);
        gl.viewport(0, 0, t.w, t.h);
        gl.clearColor(0.0, 0.0, 0.0, 1.0);
        gl.clear(gl.COLOR_BUFFER_BIT);
      });
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    }
    clearFluidBuffers();

    function createMaskTexture() {
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return tex;
    }

    const maskTex = createMaskTexture();

    function blit(target, progObj) {
      if (target) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, target.fbo);
        gl.viewport(0, 0, target.w, target.h);
      } else {
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        gl.viewport(0, 0, canvas.width, canvas.height);
      }
      gl.useProgram(progObj.prog);
      gl.bindBuffer(gl.ARRAY_BUFFER, quadBuf);
      gl.enableVertexAttribArray(progObj.aPos);
      gl.vertexAttribPointer(progObj.aPos, 2, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }

    function bindTex(unit, tex) {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, tex);
    }

    stage.classList.add('is-fluid-ready');

    function word(el, align) {
      const chars = [...el.childNodes].flatMap(node => {
        const kind = node.nodeType === Node.TEXT_NODE ? 'stem' :
          node.classList.contains('ft-pole-dot') ? 'dot' : 'ext';
        return Array.from(node.textContent.trim(), ch => ({ ch, kind }));
      });
      return { el, align, chars, slots: [] };
    }

    const WORDS = {
      l: word(poleL, 'left'),
      r: word(poleR, 'right'),
      amp: {
        el: ampBtn,
        align: 'center',
        chars: [{ ch: '&', kind: 'amp' }],
        slots: []
      }
    };

    let stageW = 1;
    let stageH = 1;
    let dpr = 1;
    let masksDirty = true;
    let rafId = 0;

    const fluidCfg = { ...FT_FLUID_DEFAULTS };
    const fluidPhys = deriveFluidPhysics(fluidCfg);

    // Queued pointer & concurrent click-sweep splats (consumed inside the simulation step)
    const splatQueue = [];
    const activeSweeps = [];
    let sweepSeq = 0;
    let simEnergy = 0;
    let lastClientX = 0;
    let lastClientY = 0;
    let hasLastPointer = false;
    let lastFrameTime = performance.now();
    let ampVis = 0.56;
    let isStageVisible = true;

    function getMode() {
      return fluidPhys;
    }

    function enqueueFluidJet(prevU, prevV, u, v, speedPx, gain) {
      const mode = getMode();
      const speedNorm = Math.min(1, Math.max(0, (speedPx - 1.5) / 36));
      const radius = mode.radiusMin + (mode.radiusMax - mode.radiusMin) * Math.pow(speedNorm, 0.78);
      const scale = (gain || 1) * (0.48 + 0.52 * Math.pow(speedNorm, 0.70));
      const du = u - prevU;
      const dv = v - prevV;
      const maxVel = isFloatFbo ? 2.8 : 0.96;
      const forceGain = isFloatFbo ? mode.forceScale : mode.forceScale * 0.65;
      const vx = Math.max(-maxVel, Math.min(maxVel, du * forceGain * scale));
      const vy = Math.max(-maxVel, Math.min(maxVel, dv * forceGain * scale));
      const phaseSeed = (Math.atan2(dv, du) / (Math.PI * 2) + 0.5 + performance.now() * 0.00016) % 1;

      splatQueue.push({
        prevU,
        prevV,
        u,
        v,
        vx,
        vy,
        density: 0.96 * scale,
        phase: phaseSeed * 0.85 * scale,
        radius
      });
      if (splatQueue.length > 36) splatQueue.shift();
      simEnergy = 1.0;
      ensureLoop();
    }

    function fontStr(size, weight, isMono) {
      return isMono
        ? `${weight} ${size}px "JetBrains Mono Variable", ui-monospace, monospace`
        : `${weight} ${size}px "Space Grotesk Variable", -apple-system, BlinkMacSystemFont, sans-serif`;
    }

    function computeSlots() {
      const stageRect = stage.getBoundingClientRect();
      stageW = Math.max(1, stageRect.width);
      stageH = Math.max(1, stageRect.height);
      dpr = Math.min(window.devicePixelRatio || 1, 2);

      const cw = Math.round(stageW * dpr);
      const ch = Math.round(stageH * dpr);
      [canvas, maskCanvas].forEach(c => {
        if (c.width !== cw || c.height !== ch) {
          c.width = cw;
          c.height = ch;
        }
      });

      maskCtx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const poleBounds = {};
      ['l', 'r'].forEach(key => {
        const w = WORDS[key];
        const rect = w.el.getBoundingClientRect();
        const cs = window.getComputedStyle ? window.getComputedStyle(w.el) : null;
        let baseSize = parseFloat(cs && cs.fontSize) || Math.min(220, Math.max(46, stageW * 0.13));

        function measureAt(sz) {
          const items = [];
          let cursor = 0;
          for (let i = 0; i < w.chars.length; i++) {
            const c = w.chars[i];
            const isExt = c.kind === 'ext';
            const fSize = isExt ? sz * 0.70 : sz;
            const weight = isExt ? 600 : 700;
            const track = isExt ? fSize * -0.018 : (c.kind === 'dot' ? sz * 0.01 : sz * -0.052);
            maskCtx.font = fontStr(fSize, weight, false);
            const adv = maskCtx.measureText(c.ch).width;
            items.push({
              ch: c.ch,
              kind: c.kind,
              fSize,
              weight,
              offsetX: cursor + adv * 0.5
            });
            cursor += adv + (i < w.chars.length - 1 ? track : 0);
          }
          return { items, totalW: Math.max(1, cursor) };
        }

        let measured = measureAt(baseSize);
        const maxAllowedW = Math.max(120, stageW - 4);
        if (measured.totalW > maxAllowedW) {
          baseSize = baseSize * (maxAllowedW / measured.totalW);
          measured = measureAt(baseSize);
        }

        maskCtx.font = fontStr(baseSize, 700, false);
        const metrics = maskCtx.measureText('Film');
        const ascent = metrics.actualBoundingBoxAscent || baseSize * 0.72;
        const descent = metrics.actualBoundingBoxDescent || baseSize * 0.08;

        const boxLeft = rect.left - stageRect.left;
        const boxRight = rect.right - stageRect.left;
        const boxTop = rect.top - stageRect.top;
        const boxH = rect.height || baseSize * 0.86;
        const baselineY = boxTop + (boxH + ascent - descent) * 0.5;
        const startX = w.align === 'right'
          ? Math.max(2, Math.min(stageW - measured.totalW - 2, boxRight - measured.totalW))
          : Math.max(2, boxLeft);

        w.slots = measured.items.map(it => ({
          ch: it.ch,
          kind: it.kind,
          fSize: it.fSize,
          weight: it.weight,
          cx: startX + it.offsetX,
          baselineY
        }));

        poleBounds[key] = {
          left: startX,
          right: startX + measured.totalW,
          top: baselineY - ascent,
          bottom: baselineY + descent
        };
      });

      const ampW = WORDS.amp;
      const ampCs = window.getComputedStyle ? window.getComputedStyle(ampBtn) : null;
      const ampSize = parseFloat(ampCs && ampCs.fontSize) || Math.min(440, Math.max(120, stageW * 0.30));
      maskCtx.font = fontStr(ampSize, 700, false);
      const ampMetrics = maskCtx.measureText('&');
      const ampAscent = ampMetrics.actualBoundingBoxAscent || ampSize * 0.72;
      const ampDescent = ampMetrics.actualBoundingBoxDescent || ampSize * 0.06;

      const midX = stageW * 0.5;
      const midY = (poleBounds.l.top + poleBounds.r.bottom) * 0.5;
      const ampBaselineY = midY + (ampAscent - ampDescent) * 0.5;
      ampW.slots = [{
        ch: '&',
        kind: 'amp',
        fSize: ampSize,
        weight: 700,
        cx: midX,
        baselineY: ampBaselineY
      }];

      masksDirty = true;
    }

    function uploadMaskTextures() {
      if (!masksDirty) return;
      maskCtx.globalCompositeOperation = 'source-over';
      maskCtx.fillStyle = '#000000';
      maskCtx.fillRect(0, 0, stageW, stageH);
      maskCtx.globalCompositeOperation = 'lighten';
      maskCtx.textAlign = 'center';
      maskCtx.textBaseline = 'alphabetic';
      maskCtx.lineJoin = 'round';
      maskCtx.lineCap = 'round';

      const drawDotMark = (s, isPunch) => {
        const x = s.cx;
        const r = Math.max(3.2, s.fSize * 0.088);
        const cy = s.baselineY - r * 0.96;
        maskCtx.beginPath();
        maskCtx.arc(x, cy, r, 0, Math.PI * 2);
        maskCtx.fillStyle = isPunch ? '#000000' : '#FF00FF';
        maskCtx.fill();
        maskCtx.strokeStyle = isPunch ? '#000000' : '#00FFFF';
        maskCtx.lineWidth = isPunch ? 2.8 : 1.3;
        maskCtx.stroke();
      };

      const drawMaskWord = (word, punchFirst) => {
        if (punchFirst) {
          // Punch out background & wherever foreground letters overlap on compact viewports
          maskCtx.globalCompositeOperation = 'source-over';
          maskCtx.fillStyle = '#000000';
          maskCtx.strokeStyle = '#000000';
          for (let i = 0; i < word.slots.length; i++) {
            const s = word.slots[i];
            if (s.kind === 'dot') {
              drawDotMark(s, true);
            } else {
              maskCtx.font = fontStr(s.fSize, s.weight, false);
              maskCtx.lineWidth = s.kind === 'ext' ? 2.2 : 2.6;
              maskCtx.fillText(s.ch, s.cx, s.baselineY);
              maskCtx.strokeText(s.ch, s.cx, s.baselineY);
            }
          }
          maskCtx.globalCompositeOperation = 'lighten';
        }

        for (let i = 0; i < word.slots.length; i++) {
          const s = word.slots[i];
          if (s.kind === 'dot') {
            drawDotMark(s, false);
            continue;
          }
          maskCtx.font = fontStr(s.fSize, s.weight, false);
          const x = s.cx;
          const y = s.baselineY;

          // Component-wise max ('lighten') encodes role cleanly in B without fill+stroke doubling:
          // stem=00, ext=40 (0.25), amp=8C (0.55), dot=FF (1.00)
          const roleHex = s.kind === 'amp' ? '8C' : (s.kind === 'ext' ? '40' : '00');
          maskCtx.fillStyle = `#FF00${roleHex}`;
          maskCtx.fillText(s.ch, x, y);

          maskCtx.strokeStyle = `#00FF${roleHex}`;
          maskCtx.lineWidth = s.kind === 'amp' ? 1.65 : (s.kind === 'ext' ? 1.5 : 1.75);
          maskCtx.strokeText(s.ch, x, y);
        }
      };

      drawMaskWord(WORDS.amp, false);
      drawMaskWord(WORDS.l, true);
      drawMaskWord(WORDS.r, true);
      maskCtx.globalCompositeOperation = 'source-over';

      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.bindTexture(gl.TEXTURE_2D, maskTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, maskCanvas);
      masksDirty = false;
    }

    function stepNavierStokes(dt) {
      const mode = getMode();
      const aspect = stageW / Math.max(1, stageH);
      gl.disable(gl.BLEND);

      // 1) Inject queued directional momentum + dye jets
      while (splatQueue.length > 0) {
        const sp = splatQueue.shift();

        gl.useProgram(progs.splat.prog);
        bindTex(0, velocity.read.tex);
        gl.uniform1i(progs.splat.u.uTarget, 0);
        gl.uniform1f(progs.splat.u.uAspect, aspect);
        gl.uniform2f(progs.splat.u.uPrev, sp.prevU, sp.prevV);
        gl.uniform2f(progs.splat.u.uPoint, sp.u, sp.v);
        gl.uniform3f(progs.splat.u.uValue, sp.vx, sp.vy, 0.0);
        gl.uniform1f(progs.splat.u.uRadius, sp.radius);
        gl.uniform1f(progs.splat.u.uPacked, packedSigned);
        blit(velocity.write, progs.splat);
        velocity.swap();

        gl.useProgram(progs.splat.prog);
        bindTex(0, dye.read.tex);
        gl.uniform1i(progs.splat.u.uTarget, 0);
        gl.uniform1f(progs.splat.u.uAspect, aspect);
        gl.uniform2f(progs.splat.u.uPrev, sp.prevU, sp.prevV);
        gl.uniform2f(progs.splat.u.uPoint, sp.u, sp.v);
        gl.uniform3f(progs.splat.u.uValue, sp.density, sp.phase, 0.0);
        gl.uniform1f(progs.splat.u.uRadius, sp.radius * 1.12);
        gl.uniform1f(progs.splat.u.uPacked, 0.0);
        blit(dye.write, progs.splat);
        dye.swap();
      }

      // 2) Curl (vorticity)
      gl.useProgram(progs.curl.prog);
      bindTex(0, velocity.read.tex);
      gl.uniform1i(progs.curl.u.uVelocity, 0);
      gl.uniform2f(progs.curl.u.uTexel, velocity.texelX, velocity.texelY);
      gl.uniform1f(progs.curl.u.uPacked, packedSigned);
      blit(curlFbo, progs.curl);

      // 3) Vorticity confinement (creates silky liquid folds & rolling eddies)
      gl.useProgram(progs.vort.prog);
      bindTex(0, velocity.read.tex);
      bindTex(1, curlFbo.tex);
      gl.uniform1i(progs.vort.u.uVelocity, 0);
      gl.uniform1i(progs.vort.u.uCurl, 1);
      gl.uniform2f(progs.vort.u.uTexel, velocity.texelX, velocity.texelY);
      gl.uniform1f(progs.vort.u.uCurlStrength, isFloatFbo ? mode.curl : mode.curl * 0.25);
      gl.uniform1f(progs.vort.u.uDt, dt);
      gl.uniform1f(progs.vort.u.uPacked, packedSigned);
      blit(velocity.write, progs.vort);
      velocity.swap();

      // 4) Divergence
      gl.useProgram(progs.div.prog);
      bindTex(0, velocity.read.tex);
      gl.uniform1i(progs.div.u.uVelocity, 0);
      gl.uniform2f(progs.div.u.uTexel, velocity.texelX, velocity.texelY);
      gl.uniform1f(progs.div.u.uPacked, packedSigned);
      blit(divFbo, progs.div);

      // 5) Warm-start pressure clear
      gl.useProgram(progs.clear.prog);
      bindTex(0, pressure.read.tex);
      gl.uniform1i(progs.clear.u.uTexture, 0);
      gl.uniform1f(progs.clear.u.uValue, 0.8);
      gl.uniform1f(progs.clear.u.uPacked, packedSigned);
      blit(pressure.write, progs.clear);
      pressure.swap();

      // 6) 16x Jacobi pressure projection iterations
      gl.useProgram(progs.press.prog);
      bindTex(1, divFbo.tex);
      gl.uniform1i(progs.press.u.uDivergence, 1);
      gl.uniform2f(progs.press.u.uTexel, velocity.texelX, velocity.texelY);
      gl.uniform1f(progs.press.u.uPacked, packedSigned);
      for (let i = 0; i < 16; i++) {
        bindTex(0, pressure.read.tex);
        gl.uniform1i(progs.press.u.uPressure, 0);
        blit(pressure.write, progs.press);
        pressure.swap();
      }

      // 7) Gradient subtraction (incompressibility)
      gl.useProgram(progs.grad.prog);
      bindTex(0, pressure.read.tex);
      bindTex(1, velocity.read.tex);
      gl.uniform1i(progs.grad.u.uPressure, 0);
      gl.uniform1i(progs.grad.u.uVelocity, 1);
      gl.uniform2f(progs.grad.u.uTexel, velocity.texelX, velocity.texelY);
      gl.uniform1f(progs.grad.u.uPacked, packedSigned);
      blit(velocity.write, progs.grad);
      velocity.swap();

      // 8) Semi-Lagrangian advection of velocity (UV/sec)
      gl.useProgram(progs.advect.prog);
      bindTex(0, velocity.read.tex);
      bindTex(1, velocity.read.tex);
      gl.uniform1i(progs.advect.u.uVelocity, 0);
      gl.uniform1i(progs.advect.u.uSource, 1);
      gl.uniform1f(progs.advect.u.uDt, dt);
      gl.uniform1f(progs.advect.u.uDissipation, mode.velDissip);
      gl.uniform1f(progs.advect.u.uVelPacked, packedSigned);
      gl.uniform1f(progs.advect.u.uSrcPacked, packedSigned);
      gl.uniform1f(progs.advect.u.uDecayBias, 0.0);
      blit(velocity.write, progs.advect);
      velocity.swap();

      // 9) Semi-Lagrangian advection of high-res dye (512x256, identical UV/sec transport)
      gl.useProgram(progs.advect.prog);
      bindTex(0, velocity.read.tex);
      bindTex(1, dye.read.tex);
      gl.uniform1i(progs.advect.u.uVelocity, 0);
      gl.uniform1i(progs.advect.u.uSource, 1);
      gl.uniform1f(progs.advect.u.uDt, dt);
      gl.uniform1f(progs.advect.u.uDissipation, mode.dyeDissip);
      gl.uniform1f(progs.advect.u.uVelPacked, packedSigned);
      gl.uniform1f(progs.advect.u.uSrcPacked, 0.0);
      gl.uniform1f(progs.advect.u.uDecayBias, isFloatFbo ? 0.0004 : 0.0032);
      blit(dye.write, progs.advect);
      dye.swap();
    }

    // Continuous 3-segment parallel fluid-sweep trajectory:
    // Row 1 (fo9c.us left -> right) -> seamless Bezier bridge through center (&) -> Row 2 (alstarg.3a left -> right).
    // Every click spawns an independent concurrent sweep in `activeSweeps` without resetting previous sweeps.
    function getSweepWaypoints() {
      const clamp01 = (val, lo, hi) => Math.max(lo, Math.min(hi, val));
      const lSlots = WORDS.l.slots;
      const rSlots = WORDS.r.slots;
      const aSlots = WORDS.amp.slots;

      let uL0 = 0.04, uL1 = 0.56, vL = 0.72;
      if (lSlots.length) {
        const s0 = lSlots[0];
        const s1 = lSlots[lSlots.length - 1];
        uL0 = clamp01((s0.cx - s0.fSize * 0.42) / Math.max(1, stageW), 0.02, 0.96);
        uL1 = clamp01((s1.cx + s1.fSize * 0.42) / Math.max(1, stageW), 0.04, 0.98);
        vL = clamp01(1 - (s0.baselineY - s0.fSize * 0.34) / Math.max(1, stageH), 0.08, 0.94);
      }

      let uR0 = 0.34, uR1 = 0.96, vR = 0.28;
      if (rSlots.length) {
        const s0 = rSlots[0];
        const s1 = rSlots[rSlots.length - 1];
        uR0 = clamp01((s0.cx - s0.fSize * 0.42) / Math.max(1, stageW), 0.02, 0.96);
        uR1 = clamp01((s1.cx + s1.fSize * 0.42) / Math.max(1, stageW), 0.04, 0.98);
        vR = clamp01(1 - (s0.baselineY - s0.fSize * 0.34) / Math.max(1, stageH), 0.06, 0.92);
      }

      let uAmp = 0.50, vAmp = (vL + vR) * 0.5;
      if (aSlots.length) {
        const a0 = aSlots[0];
        uAmp = clamp01(a0.cx / Math.max(1, stageW), 0.12, 0.88);
        vAmp = clamp01(1 - (a0.baselineY - a0.fSize * 0.34) / Math.max(1, stageH), 0.12, 0.88);
      }

      return { uL0, uL1, vL, uAmp, vAmp, uR0, uR1, vR };
    }

    function evalSweepPoint(t, wp, yJitter) {
      const clampedT = Math.max(0, Math.min(1, t));
      const vTop = Math.max(0.05, Math.min(0.95, wp.vL + yJitter));
      const vBot = Math.max(0.05, Math.min(0.95, wp.vR + yJitter));

      if (clampedT <= 0.37) {
        // Segment 1: parallel left-to-right glide across Row 1 (fo9c.us)
        const s = clampedT / 0.37;
        return {
          u: wp.uL0 + (wp.uL1 - wp.uL0) * s,
          v: vTop + Math.sin(s * Math.PI) * 0.011
        };
      }

      if (clampedT <= 0.56) {
        // Segment 2: continuous quadratic Bezier passing directly through center `&`
        const s = (clampedT - 0.37) / 0.19;
        const inv = 1 - s;
        const p0u = wp.uL1;
        const p0v = vTop;
        const p2u = wp.uR0;
        const p2v = vBot;
        const pcu = 2 * wp.uAmp - 0.5 * (p0u + p2u);
        const pcv = 2 * wp.vAmp - 0.5 * (p0v + p2v);
        return {
          u: inv * inv * p0u + 2 * inv * s * pcu + s * s * p2u,
          v: inv * inv * p0v + 2 * inv * s * pcv + s * s * p2v
        };
      }

      // Segment 3: parallel left-to-right glide across Row 2 (alstarg.3a)
      const s = (clampedT - 0.56) / 0.44;
      return {
        u: wp.uR0 + (wp.uR1 - wp.uR0) * s,
        v: vBot - Math.sin(s * Math.PI) * 0.011
      };
    }

    function spawnClickSweep(gainOverride) {
      if (reduced) return;
      const wp = getSweepWaypoints();
      const yJitter = ((sweepSeq % 3) - 1) * 0.015;
      sweepSeq += 1;
      const startPt = evalSweepPoint(0, wp, yJitter);
      activeSweeps.push({
        startTime: performance.now(),
        duration: 1220,
        lastT: 0,
        lastU: startPt.u,
        lastV: startPt.v,
        yJitter,
        gain: typeof gainOverride === 'number' ? gainOverride : 0.92
      });
      if (activeSweeps.length > 12) activeSweeps.shift();
      ensureLoop();
    }

    function stepActiveSweeps(now) {
      if (!activeSweeps.length) return false;
      const wp = getSweepWaypoints();
      for (let i = activeSweeps.length - 1; i >= 0; i--) {
        const sw = activeSweeps[i];
        const nextT = Math.min(1, Math.max(sw.lastT, (now - sw.startTime) / sw.duration));
        const deltaT = nextT - sw.lastT;
        if (deltaT > 0.0005) {
          const subSteps = Math.max(1, Math.min(4, Math.ceil(deltaT / 0.014)));
          for (let k = 1; k <= subSteps; k++) {
            const subT = sw.lastT + (deltaT * k) / subSteps;
            const pt = evalSweepPoint(subT, wp, sw.yJitter);
            const distPx = Math.hypot((pt.u - sw.lastU) * stageW, (pt.v - sw.lastV) * stageH);
            enqueueFluidJet(sw.lastU, sw.lastV, pt.u, pt.v, Math.max(12, distPx), sw.gain);
            sw.lastU = pt.u;
            sw.lastV = pt.v;
          }
          sw.lastT = nextT;
        }
        if (nextT >= 1) {
          activeSweeps.splice(i, 1);
        }
      }
      return activeSweeps.length > 0;
    }

    function renderFrame(now) {
      const dt = Math.min(0.033, Math.max(0.008, (now - lastFrameTime) * 0.001));
      lastFrameTime = now;

      const sweepsActive = stepActiveSweeps(now);
      const tSec = now * 0.001;

      // Centered `&` permanently uses calm 9-second breathing (zero mouse parallax)
      let ampBreathing = false;
      if (!reduced) {
        ampVis = 0.56 + 0.24 * Math.sin(tSec * 0.7);
        if (isStageVisible) ampBreathing = true;
      }

      uploadMaskTextures();

      if (!reduced && (simEnergy > 0.003 || splatQueue.length > 0)) {
        stepNavierStokes(dt);
        simEnergy *= 0.985;
        if (simEnergy < 0.003 && splatQueue.length === 0) simEnergy = 0;
      }

      // Full-DPR Display Pass
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.disable(gl.BLEND);

      gl.useProgram(progs.display.prog);
      bindTex(0, dye.read.tex);
      bindTex(1, velocity.read.tex);
      bindTex(2, maskTex);
      gl.uniform1i(progs.display.u.uDye, 0);
      gl.uniform1i(progs.display.u.uVelocity, 1);
      gl.uniform1i(progs.display.u.uMask, 2);
      gl.uniform2f(progs.display.u.uDyeTexel, dye.texelX, dye.texelY);
      gl.uniform1f(progs.display.u.uTime, tSec);
      gl.uniform1i(progs.display.u.uPattern, fluidCfg.pattern);
      gl.uniform1i(progs.display.u.uPalette, fluidCfg.palette);
      gl.uniform1f(progs.display.u.uPrism, fluidPhys.prismGain);
      gl.uniform1f(progs.display.u.uIntensity, fluidPhys.intensityGain);
      gl.uniform1f(progs.display.u.uAmpVis, ampVis);
      gl.uniform1f(progs.display.u.uVelPacked, packedSigned);
      blit(null, progs.display);

      if (sweepsActive || simEnergy > 0.003 || splatQueue.length > 0 || ampBreathing) {
        rafId = scope.frame(renderFrame);
      } else {
        rafId = 0;
      }
    }

    function ensureLoop() {
      if (!rafId) {
        lastFrameTime = performance.now();
        rafId = scope.frame(renderFrame);
      }
    }

    // Every click on the signature stage stacks a fresh continuous Row 1 -> & -> Row 2 fluid sweep
    // without cancelling or resetting any sweep already in motion.
    stage.addEventListener('click', e => {
      if (e.target && e.target.closest && e.target.closest('a, [data-ft-copy]')) return;
      spawnClickSweep();
    });

    // Bind continuous velocity-gated Navier-Stokes fluid jet (coexists seamlessly with click sweeps)
    stage.addEventListener('pointermove', e => {
      if (reduced) return;
      const rect = stage.getBoundingClientRect();
      const u = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
      const v = Math.max(0, Math.min(1, 1 - (e.clientY - rect.top) / Math.max(1, rect.height)));

      if (!hasLastPointer) {
        lastClientX = e.clientX;
        lastClientY = e.clientY;
        hasLastPointer = true;
      } else {
        const dx = e.clientX - lastClientX;
        const dy = e.clientY - lastClientY;
        const distPx = Math.hypot(dx, dy);

        // Low startup activation: ignore tiny <3px jiggle; scale jet width & force smoothly with glide speed
        if (distPx >= 3) {
          const prevU = Math.max(0, Math.min(1, (lastClientX - rect.left) / Math.max(1, rect.width)));
          const prevV = Math.max(0, Math.min(1, 1 - (lastClientY - rect.top) / Math.max(1, rect.height)));
          enqueueFluidJet(prevU, prevV, u, v, distPx, 1.0);
          lastClientX = e.clientX;
          lastClientY = e.clientY;
        }
      }

      ensureLoop();
    });

    stage.addEventListener('pointerleave', () => {
      hasLastPointer = false;
    });

    // Runtime helper


    function syncAndDraw() {
      computeSlots();
      renderFrame(performance.now());
    }

    syncAndDraw();

    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(syncAndDraw);
    }

    if (typeof ResizeObserver !== 'undefined') {
      const ro = scope.observe(ResizeObserver, syncAndDraw);
      ro.observe(stage);
    } else {
      scope.listen(window, 'resize', syncAndDraw, { passive: true });
    }

    if (typeof IntersectionObserver !== 'undefined') {
      let didIntro = false;
      const io = scope.observe(IntersectionObserver, entries => {
        const vis = entries.some(en => en.isIntersecting);
        isStageVisible = vis;
        if (vis) {
          if (!didIntro) {
            didIntro = true;
            spawnClickSweep(0.76);
          } else {
            ensureLoop();
          }
        }
      }, { threshold: 0.15 });
      io.observe(stage);
    }
  }

