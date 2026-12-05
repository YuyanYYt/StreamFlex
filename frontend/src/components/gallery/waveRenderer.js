// F1 microdot transition, adapted from fo9c/fo9c.me at d2c06fd.
const WAVE_VS = `#version 300 es
in vec2 aPos;
out vec2 vUv;
void main() {
vUv = aPos * 0.5 + 0.5;
gl_Position = vec4(aPos, 0.0, 1.0);
}`;

const WAVE_FS = `#version 300 es
precision highp float;

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uTex;
uniform vec2 uRes;
uniform float uDpr;
uniform float uTime;
uniform float uProg;
uniform float uIsBoundary;
uniform vec3 uColorA;
uniform vec3 uColorB;
uniform float uSeed;

float hash2(vec2 p) {
p = fract(p * vec2(123.34, 456.21));
p += dot(p, p + 45.32);
return fract(p.x * p.y);
}

vec3 permute(vec3 x) { return mod(((x * 34.0) + 1.0) * x, 289.0); }

float snoise(vec2 v) {
const vec4 C = vec4(0.211324865405187, 0.366025403784439, -0.577350269189626, 0.024390243902439);
vec2 i  = floor(v + dot(v, C.yy));
vec2 x0 = v - i + dot(i, C.xx);
vec2 i1 = (x0.x > x0.y) ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
vec4 x12 = x0.xyxy + C.xxzz;
x12.xy -= i1;
i = mod(i, 289.0);
vec3 p = permute(permute(i.y + vec3(0.0, i1.y, 1.0)) + i.x + vec3(0.0, i1.x, 1.0));
vec3 m = max(0.5 - vec3(dot(x0, x0), dot(x12.xy, x12.xy), dot(x12.zw, x12.zw)), 0.0);
m = m * m;
m = m * m;
vec3 x = 2.0 * fract(p * C.www) - 1.0;
vec3 h = abs(x) - 0.5;
vec3 ox = floor(x + 0.5);
vec3 a0 = x - ox;
m *= 1.79284291400159 - 0.85373472095314 * (a0 * a0 + h * h);
vec3 g;
g.x  = a0.x  * x0.x  + h.x  * x0.y;
g.yz = a0.yz * x12.xz + h.yz * x12.yw;
return 130.0 * dot(m, g);
}

float fbm(vec2 p) {
float v = 0.0;
float a = 0.5;
mat2 rot = mat2(0.80, 0.60, -0.60, 0.80);
for (int i = 0; i < 4; i++) {
  v += a * snoise(p);
  p = rot * p * 2.02;
  a *= 0.5;
}
return v;
}

vec2 toTexUv(vec2 u) {
return clamp(vec2(u.x, 1.0 - u.y), 0.001, 0.999);
}

vec3 sampleSource(vec2 sUv) {
if (uIsBoundary < 0.5) {
  return texture(uTex, toTexUv(sUv)).rgb;
}
return uColorA;
}

void main() {
vec2 uv = vUv;
vec2 fragPx = gl_FragCoord.xy / max(0.5, uDpr);

vec2 q = vec2(
  fbm(uv * vec2(2.6, 1.8) + vec2(uTime * 0.16 + uSeed, -uTime * 0.22)),
  fbm(uv * vec2(2.6, 1.8) + vec2(-uTime * 0.14, uTime * 0.19 - uSeed) + 5.2)
);
float fluidWave = fbm(uv * vec2(3.2, 2.2) + 0.65 * q + vec2(uSeed * 0.7, -uTime * 0.28));

float frontY;
float waveOffset;
float bandHalf;
if (uIsBoundary < 0.5) {
  waveOffset = fluidWave * 0.15 + sin(uv.x * 5.5 + uTime * 0.7) * 0.035;
  bandHalf = 0.17;
  frontY = uProg - 0.34;
} else {
  frontY = 0.50;
  waveOffset = fluidWave * 0.16 + sin(uv.x * 5.2 + uTime * 0.55 + uSeed) * 0.04;
  bandHalf = 0.28;
}

float m = 1.0 - smoothstep(frontY - bandHalf, frontY + bandHalf, uv.y + waveOffset);

vec2 disp = (q - 0.5) * m * 0.032;
float chroma = 0.003 * sin(m * 3.14159);
vec3 texColor;
if (uIsBoundary < 0.5) {
  texColor = vec3(
    texture(uTex, toTexUv(uv + disp + vec2(chroma, 0.0))).r,
    texture(uTex, toTexUv(uv + disp)).g,
    texture(uTex, toTexUv(uv + disp - vec2(chroma, 0.0))).b
  );
} else {
  texColor = uColorA;
}

float pitch = 4.5;
vec2 cell = floor(fragPx / pitch);
vec2 local = fract(fragPx / pitch) - 0.5;
vec2 cellUv = ((cell + 0.5) * pitch) / max(vec2(1.0), uRes);
vec3 heroCell = sampleSource(cellUv + disp);
float heroLum = dot(heroCell, vec3(0.299, 0.587, 0.114));

float dotRadius = (1.0 - m) * (0.44 + 0.34 * heroLum);
float dist = length(local);
float dotMask = 1.0 - smoothstep(max(0.0, dotRadius - 0.12), dotRadius + 0.12, dist);
float sparkle = (hash2(cell + uSeed) > 0.968 && m > 0.25 && m < 0.75) ? 1.0 : 0.0;
vec3 dotTint = mix(heroCell, vec3(0.1333, 0.7725, 0.3686), sparkle);

float htBlend = smoothstep(0.02, 0.22, m);
vec3 outCol = mix(texColor, dotTint, htBlend);
float outAlpha = mix(1.0, dotMask, htBlend) * (1.0 - smoothstep(0.88, 0.995, m));

if (uIsBoundary < 0.5) {
  fragColor = vec4(outCol, outAlpha);
} else {
  fragColor = vec4(mix(uColorB, outCol, outAlpha), 1.0);
}
}`;

function compileShader(gl, type, src) {
  const sh = gl.createShader(type);
  gl.shaderSource(sh, src);
  gl.compileShader(sh);
  if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
    console.error('WebGL2 compile error:', gl.getShaderInfoLog(sh));
    gl.deleteShader(sh);
    return null;
  }
  return sh;
}

export function createWaveShaderRenderer(targetCanvas) {
  const gl = targetCanvas.getContext('webgl2', {
    alpha: true,
    premultipliedAlpha: false,
    antialias: false,
    depth: false,
    stencil: false
  });
  if (!gl) return null;

  const vs = compileShader(gl, gl.VERTEX_SHADER, WAVE_VS);
  const fs = compileShader(gl, gl.FRAGMENT_SHADER, WAVE_FS);
  if (!vs || !fs) return null;

  const prog = gl.createProgram();
  gl.attachShader(prog, vs);
  gl.attachShader(prog, fs);
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return null;

  const vao = gl.createVertexArray();
  gl.bindVertexArray(vao);
  const vbo = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const locPos = gl.getAttribLocation(prog, 'aPos');
  gl.enableVertexAttribArray(locPos);
  gl.vertexAttribPointer(locPos, 2, gl.FLOAT, false, 0, 0);

  const tex = gl.createTexture();
  gl.activeTexture(gl.TEXTURE0);
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([243, 241, 236, 255]));
  let texW = 0, texH = 0;

  const u = {
    uTex: gl.getUniformLocation(prog, 'uTex'),
    uRes: gl.getUniformLocation(prog, 'uRes'),
    uDpr: gl.getUniformLocation(prog, 'uDpr'),
    uTime: gl.getUniformLocation(prog, 'uTime'),
    uProg: gl.getUniformLocation(prog, 'uProg'),
    uIsBoundary: gl.getUniformLocation(prog, 'uIsBoundary'),
    uColorA: gl.getUniformLocation(prog, 'uColorA'),
    uColorB: gl.getUniformLocation(prog, 'uColorB'),
    uSeed: gl.getUniformLocation(prog, 'uSeed')
  };

  return {
    dispose() {
      gl.deleteTexture(tex);
      gl.deleteBuffer(vbo);
      gl.deleteVertexArray(vao);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
      gl.deleteProgram(prog);
      gl.getExtension('WEBGL_lose_context')?.loseContext();
    },
    prewarm(sourceCanvas) {
      if (!sourceCanvas || sourceCanvas.width <= 0 || sourceCanvas.height <= 0) return;
      const sw = sourceCanvas.width, sh = sourceCanvas.height;
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, tex);
      if (texW !== sw || texH !== sh) {
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, sourceCanvas);
        texW = sw;
        texH = sh;
      }
    },
    render(opts) {
      const pw = Math.max(1, Math.round(opts.width * opts.dpr));
      const ph = Math.max(1, Math.round(opts.height * opts.dpr));
      if (targetCanvas.width !== pw || targetCanvas.height !== ph) {
        targetCanvas.width = pw;
        targetCanvas.height = ph;
      }
      gl.viewport(0, 0, pw, ph);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.useProgram(prog);
      gl.bindVertexArray(vao);

      if (opts.sourceCanvas) {
        const sw = opts.sourceCanvas.width, sh = opts.sourceCanvas.height;
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, tex);
        if (texW !== sw || texH !== sh) {
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, opts.sourceCanvas);
          texW = sw;
          texH = sh;
        } else {
          gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, gl.RGBA, gl.UNSIGNED_BYTE, opts.sourceCanvas);
        }
      }

      gl.uniform1i(u.uTex, 0);
      gl.uniform2f(u.uRes, opts.width, opts.height);
      gl.uniform1f(u.uDpr, opts.dpr);
      gl.uniform1f(u.uTime, opts.time);
      gl.uniform1f(u.uProg, opts.prog);
      gl.uniform1f(u.uIsBoundary, opts.isBoundary);
      gl.uniform3fv(u.uColorA, opts.colorA);
      gl.uniform3fv(u.uColorB, opts.colorB);
      gl.uniform1f(u.uSeed, opts.seed);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
  };
}
