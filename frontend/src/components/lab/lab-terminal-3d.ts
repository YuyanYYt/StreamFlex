// Ported from fo9c/fo9c.me @ d2c06fd.
import * as THREE from 'three';
import terminalUrl from '@/assets/gallery/optical-terminal.png'

export function mount(scope) {

interface LabExpMeta {
  id: string;
  key: string;
  code: string;
  name: string;
  tag: string;
  descEn: string;
  descZh: string;
}

const LAB_EXPS: LabExpMeta[] = [
  {
    id: 'exp-01',
    key: '01',
    code: 'EXP-01',
    name: 'Karman Vortex Glyph Field',
    tag: 'SHADERS',
    descEn: 'Alternating vortex curl field illuminating high-shear typographic edges.',
    descZh: '卡门涡街旋度字符矩阵，高剪切边缘以翠绿荧光点亮。'
  },
  {
    id: 'exp-02',
    key: '02',
    code: 'EXP-02',
    name: 'Ferrofluid Magnetic Peaks',
    tag: 'SHADERS',
    descEn: 'Concentric magnetic fluid ridges pulling toward an interactive cursor pole.',
    descZh: '磁流体同心波峰与镜面高光，随指针磁极实时牵引。'
  },
  {
    id: 'exp-03',
    key: '03',
    code: 'EXP-03',
    name: 'Brutalist Megascaffold 3D',
    tag: '3D SPACE',
    descEn: 'Orthographic wireframe concrete monolith with live elevation reticle.',
    descZh: '粗野主义巨构塔楼三维线框与实时高程标尺准星。'
  },
  {
    id: 'exp-04',
    key: '04',
    code: 'EXP-04',
    name: 'Jerk-Limited C2 Spring Lab',
    tag: 'PHYSICS',
    descEn: 'Real-time phase waveform comparing linear, spring, and C2 jerk solvers.',
    descZh: '线性、二阶弹簧与 C2 加加速度受限曲线实时相位对比。'
  },
  {
    id: 'exp-05',
    key: '05',
    code: 'EXP-05',
    name: 'Optical Halftone Dispersion',
    tag: 'TYPOGRAPHY',
    descEn: 'Refractive glass lens splitting bold display glyphs into halftone dots.',
    descZh: '光学折射透镜扫过字形，解构为高反差半调微点与翠绿衍射边。'
  },
  {
    id: 'exp-06',
    key: '06',
    code: 'EXP-06',
    name: 'OASIS Topographic Isolines',
    tag: '3D SPACE',
    descEn: 'Procedural FBM permafrost elevation contours with real-time slope probe.',
    descZh: '极北冻土带 FBM 等高线地形场，悬停实时探测海拔与坡度。'
  }
];

type CameraPreset = 'macro' | 'studio' | 'keys';
type OpticalGrade = 'original' | 'modern' | 'amber';

interface PhysicalKeyZone {
  label: string;
  tipEn: string;
  tipZh: string;
  // Image-space normalized rectangle [u0, v0, u1, v1] where v=0 is top, v=1 is bottom
  rect: [number, number, number, number];
  action: () => void;
}

const GRADE_META: Record<OpticalGrade, {
  kickerEn: string;
  kickerZh: string;
  titleEn: string;
  titleZh: string;
  hintEn: string;
  hintZh: string;
  gradeIndex: number;
}> = {
  original: {
    kickerEn: '02 · OPTICAL CRT RIG · SYS-001',
    kickerZh: '02 · 8MM 鱼眼光学终端 · SYS-001',
    titleEn: 'Terminal Unit SYS-001',
    titleZh: '工业终端主机 SYS-001',
    hintEn: 'Move cursor for 3D glass parallax · Drag to orbit · Click keypad [01–06 / PWR / EXE]',
    hintZh: '移动光标感受 3D 曲面玻璃折射 · 拖拽透视检视 · 点击机身实体键 [01–06 / PWR / EXE]',
    gradeIndex: 0
  },
  modern: {
    kickerEn: '02 · TITANIUM MONOCHROME GRADE · SYS-001M',
    kickerZh: '02 · 现代冷钛高反差模式 · SYS-001M',
    titleEn: 'SYS-001M Monochrome',
    titleZh: 'SYS-001M 冷钛现代终端',
    hintEn: 'Photorealistic chassis re-graded to modern studio titanium & crisp monochrome OLED',
    hintZh: '在真实光学机身基础上切换为现代冷钛与纯净单色高锐度屏幕 UI',
    gradeIndex: 1
  },
  amber: {
    kickerEn: '02 · AMBER DARKROOM GRADE · SYS-001A',
    kickerZh: '02 · 琥珀暗房光学模式 · SYS-001A',
    titleEn: 'SYS-001A Amber Tube',
    titleZh: 'SYS-001A 琥珀荧光终端',
    hintEn: 'Warm tungsten studio darkroom grading with vintage P3 amber cathode phosphor',
    hintZh: '暖调钨丝暗房调色与经典 P3 琥珀色显像管荧光显示',
    gradeIndex: 2
  }
};

// Reusable math temporaries (zero per-frame GC allocations)
const _v2 = new THREE.Vector2();
const _raycaster = new THREE.Raycaster();
const _camTargetPos = new THREE.Vector3();
const _camTargetLook = new THREE.Vector3();
const _camCurrentLook = new THREE.Vector3(0, 0.0, 0);

function detectSoftwareWebGL(): boolean {
  try {
    const probe = document.createElement('canvas');
    const gl = probe.getContext('webgl2') || probe.getContext('webgl');
    if (!gl) return true;
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    const param = ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER;
    const gpu = String(gl.getParameter(param) || '');
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    return /SwiftShader|llvmpipe|softpipe|Software|Basic Render/i.test(gpu);
  } catch {
    return true;
  }
}

function getLang(): 'en' | 'zh' {
  return document.documentElement.dataset.lang === 'en' ? 'en' : 'zh';
}

// =========================================================================
// PROCEDURAL WEB AUDIO MECHANICAL SWITCH, CRT POWER & DEGAUSS COIL SYNTH
// =========================================================================
function createHardwareAudio() {
  let ctx: AudioContext | null = null;
  scope.disposers.push(() => { if (ctx && ctx.state !== 'closed') void ctx.close(); });
  function ensure(): AudioContext | null {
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
    keyClick() {
      const ac = ensure();
      if (!ac) return;
      const now = ac.currentTime;
      // Tactile low-thock + switch snap
      const osc = ac.createOscillator();
      const gain = ac.createGain();
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(560, now);
      osc.frequency.exponentialRampToValueAtTime(95, now + 0.036);
      gain.gain.setValueAtTime(0.085, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.044);
      osc.connect(gain);
      gain.connect(ac.destination);
      osc.start(now);
      osc.stop(now + 0.046);
    },
    powerSwitch(turningOn: boolean) {
      const ac = ensure();
      if (!ac) return;
      const now = ac.currentTime;
      const osc = ac.createOscillator();
      const gain = ac.createGain();
      osc.type = 'sine';
      if (turningOn) {
        osc.frequency.setValueAtTime(140, now);
        osc.frequency.exponentialRampToValueAtTime(3400, now + 0.28);
        gain.gain.setValueAtTime(0.001, now);
        gain.gain.linearRampToValueAtTime(0.04, now + 0.06);
        gain.gain.exponentialRampToValueAtTime(0.0008, now + 0.34);
      } else {
        osc.frequency.setValueAtTime(2200, now);
        osc.frequency.exponentialRampToValueAtTime(85, now + 0.32);
        gain.gain.setValueAtTime(0.05, now);
        gain.gain.exponentialRampToValueAtTime(0.0008, now + 0.36);
      }
      osc.connect(gain);
      gain.connect(ac.destination);
      osc.start(now);
      osc.stop(now + 0.38);
    },
    degauss() {
      const ac = ensure();
      if (!ac) return;
      const now = ac.currentTime;
      const osc = ac.createOscillator();
      const gain = ac.createGain();
      osc.type = 'sawtooth';
      osc.frequency.setValueAtTime(64, now);
      osc.frequency.exponentialRampToValueAtTime(46, now + 0.68);
      gain.gain.setValueAtTime(0.001, now);
      gain.gain.linearRampToValueAtTime(0.07, now + 0.04);
      gain.gain.exponentialRampToValueAtTime(0.0008, now + 0.76);
      const filter = ac.createBiquadFilter();
      filter.type = 'lowpass';
      filter.frequency.setValueAtTime(220, now);
      osc.connect(filter);
      filter.connect(gain);
      gain.connect(ac.destination);
      osc.start(now);
      osc.stop(now + 0.78);
    }
  };
}

// =========================================================================
// HIGH-RESOLUTION SCULPTED 3D FISHEYE DEPTH RELIEF MESH
// =========================================================================
function createSculptedTerminalGeometry(width: number, height: number, segX: number, segY: number): THREE.BufferGeometry {
  const geo = new THREE.PlaneGeometry(width, height, segX, segY);
  const pos = geo.attributes.position as THREE.BufferAttribute;
  const uv = geo.attributes.uv as THREE.BufferAttribute;
  const depthAttr = new Float32Array(pos.count);

  for (let i = 0; i < pos.count; i++) {
    const u = uv.getX(i);
    const vUv = uv.getY(i);
    const vImg = 1.0 - vUv; // 0 = top, 1 = bottom

    // 1. Wide-angle 8mm fisheye spherical dome curvature wrapping the whole chassis
    const cx = (u - 0.5) * 2.0;
    const cy = (vImg - 0.48) * 2.0;
    const r2 = cx * cx * 0.78 + cy * cy * 0.72;
    let z = -0.62 * r2;

    // 2. Sculpted CRT screen cavity & heavy proud chamfered metallic bezel
    const sx = (u - 0.493) / 0.284;
    const sy = (vImg - 0.456 - 0.014 * (1.0 - Math.min(1.0, sx * sx))) / 0.296;
    const sd = Math.pow(Math.pow(Math.abs(sx), 4.6) + Math.pow(Math.abs(sy), 4.6), 1.0 / 4.6);

    // Bezel ring sticks forward proudly around sd in [0.96 .. 1.24]
    const bezelRidge = Math.exp(-Math.pow((sd - 1.09) / 0.12, 2.0));
    z += bezelRidge * 0.34;

    // Inner recessed CRT shadow lip dips slightly, then convex glass tube bulges forward
    if (sd < 1.02) {
      const innerT = Math.max(0, 1.0 - sd);
      const recessDip = -0.14 * Math.exp(-Math.pow((sd - 0.94) / 0.09, 2.0));
      const tubeDome = 0.24 * Math.pow(Math.max(0, 1.0 - sd * sd * 0.85), 0.72);
      z += recessDip + tubeDome * Math.min(1.0, innerT * 4.5);
    }

    // 3. Lower angled chin control plate (-A1 / SYS-001) & protruding mechanical keypad
    const inChin = Math.exp(-Math.pow((vImg - 0.865) / 0.082, 2.0)) * Math.exp(-Math.pow((u - 0.49) / 0.32, 4.0));
    z += inChin * 0.28;

    // Mechanical keypad relief block on bottom-right chin
    const inKeys = Math.exp(-Math.pow((vImg - 0.875) / 0.052, 4.0)) * Math.exp(-Math.pow((u - 0.60) / 0.145, 4.0));
    z += inKeys * 0.065;

    // 4. Top-right diagnostic blue sensor pod protrusion
    const inPod = Math.exp(-Math.pow((u - 0.785) / 0.065, 2.0)) * Math.exp(-Math.pow((vImg - 0.145) / 0.065, 2.0));
    z += inPod * 0.18;

    // 5. Right "07" louvered rack bay & left curved metallic cowling
    const inRightRack = Math.exp(-Math.pow((u - 0.88) / 0.09, 2.0)) * Math.exp(-Math.pow((vImg - 0.56) / 0.26, 2.0));
    const inLeftCowl = Math.exp(-Math.pow((u - 0.11) / 0.09, 2.0)) * Math.exp(-Math.pow((vImg - 0.44) / 0.28, 2.0));
    z += inRightRack * 0.11 + inLeftCowl * 0.09;

    pos.setZ(i, z);
    depthAttr[i] = Math.max(0, Math.min(1, (z + 0.65) / 1.05));
  }

  geo.setAttribute('aDepth', new THREE.BufferAttribute(depthAttr, 1));
  geo.computeVertexNormals();
  return geo;
}

// =========================================================================
// LIVE INTERACTIVE CRT SCREEN CONTROLLER (1024 x 768 CanvasTexture)
// =========================================================================
class OpticalCRTScreenController {
  canvas: HTMLCanvasElement;
  ctx: CanvasRenderingContext2D;
  texture: THREE.CanvasTexture;
  grade: OpticalGrade = 'original';
  mode: 'status' | 'exp' | 'wave' = 'status';
  selectedExpIdx = 0;
  bootStartSec = 0;
  lastPaintSec = -1;
  coreTemp = 28.7;
  powerOn = true;
  commandLog: string[] = [];
  cursorU = 0.5;
  cursorV = 0.5;

  constructor(maxAniso: number) {
    this.canvas = document.createElement('canvas');
    this.canvas.width = 1024;
    this.canvas.height = 768;
    this.ctx = this.canvas.getContext('2d')!;
    this.texture = new THREE.CanvasTexture(this.canvas);
    this.texture.anisotropy = maxAniso;
    this.texture.minFilter = THREE.LinearFilter;
    this.texture.magFilter = THREE.LinearFilter;
  }

  setGrade(g: OpticalGrade) {
    this.grade = g;
    this.lastPaintSec = -1;
  }

  reboot(nowSec: number) {
    this.bootStartSec = nowSec;
    this.powerOn = true;
    this.mode = 'status';
    this.commandLog = [];
    this.lastPaintSec = -1;
  }

  selectExp(idx: number) {
    this.selectedExpIdx = ((idx % LAB_EXPS.length) + LAB_EXPS.length) % LAB_EXPS.length;
    this.mode = 'exp';
    this.powerOn = true;
    this.lastPaintSec = -1;
  }

  pushLog(msg: string) {
    this.commandLog.push(msg);
    if (this.commandLog.length > 3) this.commandLog.shift();
    this.lastPaintSec = -1;
  }

  private getPalette() {
    if (this.grade === 'modern') {
      return {
        bg0: '#070b10',
        bg1: '#04070b',
        primary: '#eef6ff',
        bright: '#ffffff',
        mid: '#a8cbe8',
        dim: 'rgba(168, 203, 232, 0.45)',
        accent: '#67e8f9',
        glow: 'rgba(130, 218, 255, 0.46)'
      };
    }
    if (this.grade === 'amber') {
      return {
        bg0: '#140c05',
        bg1: '#090502',
        primary: '#ffc870',
        bright: '#ffe4b0',
        mid: '#e5a44d',
        dim: 'rgba(235, 168, 78, 0.44)',
        accent: '#ffad42',
        glow: 'rgba(255, 174, 66, 0.50)'
      };
    }
    // Exact phosphor palette matching reference photo ___bec8d94b.png
    return {
      bg0: '#08130e',
      bg1: '#030806',
      primary: '#b9f3d4',
      bright: '#d8fce8',
      mid: '#97dfba',
      dim: 'rgba(148, 224, 184, 0.42)',
      accent: '#7eeec0',
      glow: 'rgba(104, 240, 172, 0.52)'
    };
  }

  paint(nowSec: number, force = false) {
    if (!force && nowSec - this.lastPaintSec < 0.042) return;
    this.lastPaintSec = nowSec;

    const ctx = this.ctx;
    const W = this.canvas.width;
    const H = this.canvas.height;
    const zh = getLang() === 'zh';
    const pal = this.getPalette();

    // Deep curved phosphor dark glass base
    const bg = ctx.createRadialGradient(W * 0.5, H * 0.48, 30, W * 0.5, H * 0.5, W * 0.65);
    bg.addColorStop(0, pal.bg0);
    bg.addColorStop(0.68, pal.bg1);
    bg.addColorStop(1, '#010202');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    const elapsedBoot = Math.max(0, nowSec - this.bootStartSec);
    this.coreTemp = 28.7 + Math.sin(nowSec * 0.42) * 0.25 + Math.cos(nowSec * 1.15) * 0.08;

    ctx.save();
    ctx.shadowColor = pal.glow;
    ctx.shadowBlur = 10;

    const leftX = 112;
    const rightX = 908;

    if (this.mode === 'status') {
      // Iconic layout faithful to reference photo [ SYSTEM STATUS ]
      ctx.fillStyle = pal.bright;
      ctx.font = '600 34px "JetBrains Mono", monospace';
      ctx.fillText('[  SYSTEM STATUS  ]', leftX, 132);

      ctx.fillStyle = pal.dim;
      ctx.fillRect(leftX, 152, rightX - leftX, 2);

      const cxStr = `${Math.round(this.cursorU * 100).toString().padStart(2, '0')},${Math.round(this.cursorV * 100).toString().padStart(2, '0')}`;
      const rows: [string, string, string][] = [
        ['POWER', 'ONLINE', pal.bright],
        ['MEMORY', '06 LAB MODULES', pal.primary],
        ['SHADERS', 'WEBGL2 ACTIVE', pal.primary],
        ['DISPLAY', this.grade === 'modern' ? 'MONO OLED 60HZ' : 'CRT PHOSPHOR', pal.primary],
        ['OPTICS', 'FISHEYE 8MM', pal.mid],
        ['SENSORS', `TRACK ${cxStr}`, pal.accent],
        ['CORE TEMP', `${this.coreTemp.toFixed(1)}°C`, pal.bright],
        ['USER', 'StreamFlex', pal.primary]
      ];

      ctx.font = '500 27px "JetBrains Mono", monospace';
      rows.forEach(([k, v, col], i) => {
        if (elapsedBoot <= i * 0.075) return;
        const y = 212 + i * 44;
        ctx.fillStyle = pal.mid;
        ctx.fillText(k, leftX, y);

        ctx.fillStyle = pal.dim;
        ctx.fillText('............', leftX + 194, y);

        ctx.fillStyle = col;
        ctx.fillText(v, leftX + 426, y);
      });

      ctx.fillStyle = pal.dim;
      ctx.fillRect(leftX, 574, rightX - leftX, 1.5);

      ctx.font = '400 21px "JetBrains Mono", monospace';
      ctx.fillStyle = pal.mid;
      const blink = Math.floor(nowSec * 2.2) % 2 === 0 ? '█' : ' ';
      const lines = this.commandLog.length
        ? this.commandLog
        : [
            '> BOOT SEQUENCE INITIATED...',
            '> SYSTEM CHECK...   OK',
            zh ? `> 点击右下实体按键 [01-06] 切换实验${blink}` : `> AWAITING INPUT... [KEYS 01-06]${blink}`
          ];
      lines.forEach((line, idx) => {
        if (elapsedBoot > 0.55 + idx * 0.14) {
          ctx.fillText(line, leftX + 6, 616 + idx * 32);
        }
      });
    } else if (this.mode === 'exp') {
      const exp = LAB_EXPS[this.selectedExpIdx];
      ctx.fillStyle = pal.bright;
      ctx.font = '600 30px "JetBrains Mono", monospace';
      ctx.fillText(`[  ${exp.code} // ${exp.tag}  ]`, leftX, 132);
      ctx.fillStyle = pal.dim;
      ctx.fillRect(leftX, 152, rightX - leftX, 2);

      ctx.fillStyle = pal.bright;
      ctx.font = '600 38px "Space Grotesk", "JetBrains Mono", sans-serif';
      ctx.fillText(exp.name, leftX, 218);

      // Live procedural cathode trace preview box
      const boxX = leftX;
      const boxY = 250;
      const boxW = rightX - leftX;
      const boxH = 224;
      ctx.strokeStyle = pal.dim;
      ctx.lineWidth = 1.5;
      ctx.strokeRect(boxX, boxY, boxW, boxH);

      ctx.strokeStyle = 'rgba(255,255,255,0.08)';
      for (let gx = boxX + 64; gx < boxX + boxW; gx += 64) {
        ctx.beginPath(); ctx.moveTo(gx, boxY); ctx.lineTo(gx, boxY + boxH); ctx.stroke();
      }
      ctx.beginPath();
      ctx.moveTo(boxX, boxY + boxH * 0.5);
      ctx.lineTo(boxX + boxW, boxY + boxH * 0.5);
      ctx.stroke();

      ctx.strokeStyle = pal.bright;
      ctx.lineWidth = 2.8;
      ctx.beginPath();
      const midY = boxY + boxH * 0.5;
      for (let i = 0; i <= 128; i++) {
        const u = i / 128;
        const px = boxX + 14 + u * (boxW - 28);
        let py = midY;
        if (this.selectedExpIdx === 0) {
          py = midY + Math.sin(u * 18 - nowSec * 4.2) * Math.sin(u * Math.PI) * 76;
        } else if (this.selectedExpIdx === 1) {
          py = midY + Math.sin(u * 26 + Math.sin(nowSec * 2) * 3) * Math.exp(-Math.pow((u - 0.5) * 3.1, 2)) * 86;
        } else if (this.selectedExpIdx === 2) {
          py = midY + (Math.round(Math.sin(u * 12 + nowSec * 2.2) * 3) / 3) * 68;
        } else if (this.selectedExpIdx === 3) {
          py = midY - Math.exp(-u * 2.4) * Math.cos(u * 20 - nowSec * 3.5) * 84;
        } else if (this.selectedExpIdx === 4) {
          py = midY + Math.sin(u * 30 - nowSec * 3) * Math.cos(u * 7 + nowSec) * 70;
        } else {
          py = midY + (Math.sin(u * 9 + nowSec * 1.4) * 0.6 + Math.cos(u * 21 - nowSec * 2.1) * 0.4) * 72;
        }
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.stroke();

      ctx.fillStyle = pal.primary;
      ctx.font = '400 22px "JetBrains Mono", "PingFang SC", sans-serif';
      const desc = zh ? exp.descZh : exp.descEn;
      ctx.fillText(desc.slice(0, 46), leftX, 526);
      if (desc.length > 46) ctx.fillText(desc.slice(46, 92), leftX, 558);

      ctx.fillStyle = pal.dim;
      ctx.fillRect(leftX, 586, rightX - leftX, 1.5);

      const blink = Math.floor(nowSec * 2.2) % 2 === 0 ? '█' : ' ';
      ctx.fillStyle = pal.bright;
      ctx.font = '500 21px "JetBrains Mono", monospace';
      ctx.fillText(
        zh ? `> 点击左下 [EXE] 跳转至 ${exp.code} 交互沙盒${blink}` : `> CLICK [EXE] TO LAUNCH ${exp.code} SANDBOX${blink}`,
        leftX + 6,
        630
      );
      ctx.fillStyle = pal.dim;
      ctx.fillText(
        zh ? '> 点击 [STS] 返回系统状态 · [OSC] 示波器' : '> [STS] SYSTEM STATUS · [OSC] HARMONIC SCOPE',
        leftX + 6,
        664
      );
    } else {
      // Live Lissajous Dual-Channel Cathode Oscilloscope
      ctx.fillStyle = pal.bright;
      ctx.font = '600 30px "JetBrains Mono", monospace';
      ctx.fillText('[  SIGNAL DIAGNOSTIC  ]', leftX, 132);
      ctx.fillStyle = pal.dim;
      ctx.fillRect(leftX, 152, rightX - leftX, 2);

      const cx = W * 0.5;
      const cy = H * 0.5;
      ctx.strokeStyle = pal.dim;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.arc(cx, cy, 178, 0, Math.PI * 2);
      ctx.moveTo(cx - 250, cy); ctx.lineTo(cx + 250, cy);
      ctx.moveTo(cx, cy - 196); ctx.lineTo(cx, cy + 196);
      ctx.stroke();

      ctx.strokeStyle = pal.bright;
      ctx.lineWidth = 2.8;
      ctx.beginPath();
      const freqShift = 2.0 + (this.cursorU - 0.5) * 2.4;
      for (let i = 0; i <= 220; i++) {
        const a = (i / 220) * Math.PI * 2;
        const x = cx + Math.sin(a * 3 + nowSec * 1.4) * 198;
        const y = cy + Math.sin(a * freqShift - nowSec * 0.95) * 150;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();

      ctx.fillStyle = pal.mid;
      ctx.font = '400 20px "JetBrains Mono", monospace';
      ctx.fillText(`> HARMONIC LOCK: 60.00 HZ // CURSOR MOD ${freqShift.toFixed(2)}`, leftX + 6, 650);
    }

    // Bottom-right build stamp matching reference photo
    ctx.shadowBlur = 5;
    ctx.fillStyle = pal.dim;
    ctx.font = '500 18px "JetBrains Mono", monospace';
    ctx.textAlign = 'right';
    ctx.fillText('SYS_VER 0.0.1', rightX - 2, 652);
    ctx.fillText('BUILD 2026-LAB', rightX - 2, 678);
    ctx.textAlign = 'left';
    ctx.restore();

    // Fine raster scanline texture (stronger in original/amber, ultra-clean in modern OLED)
    if (this.grade !== 'modern') {
      ctx.fillStyle = 'rgba(0, 0, 0, 0.20)';
      for (let y = 0; y < H; y += 4) {
        ctx.fillRect(0, y, W, 1.5);
      }
    }

    this.texture.needsUpdate = true;
  }
}

// =========================================================================
// MAIN PHOTOREALISTIC 3D OPTICAL CRT ENGINE INITIALIZER
// =========================================================================
function initLabTerminal3D() {
  const host = document.getElementById('lab-3d-canvas-host');
  const heroSection = document.getElementById('lab-terminal-hero');
  if (!host || !heroSection) return;
  const canvasHost: HTMLElement = host;

  const isSoftwareGl = detectSoftwareWebGL();
  const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const audio = createHardwareAudio();

  let renderer;
  try { renderer = new THREE.WebGLRenderer({
    antialias: !isSoftwareGl,
    powerPreference: 'high-performance',
    alpha: false
  }); } catch {
    heroSection.classList.add('is-static-crt');
    document.getElementById('js-jump-pixel-wave')?.addEventListener('click', () => document.getElementById('pixel-wave-lab')?.scrollIntoView());
    return;
  }
  renderer.setPixelRatio(isSoftwareGl ? 1 : Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0x000000, 1);

  const canvasEl = renderer.domElement;
  canvasEl.style.width = '100%';
  canvasEl.style.height = '100%';
  canvasEl.style.display = 'block';
  canvasHost.appendChild(canvasEl);

  const maxAniso = renderer.capabilities.getMaxAnisotropy();
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x000000);

  const camera = new THREE.PerspectiveCamera(42, 16 / 9, 0.1, 40);
  camera.position.set(0, 0, 5.25);

  // Load high-resolution reference photograph as raw sRGB for 1:1 cinema fidelity
  const texLoader = new THREE.TextureLoader();
  const photoTex = texLoader.load(terminalUrl, tex => {
    tex.anisotropy = maxAniso;
    tex.minFilter = THREE.LinearMipmapLinearFilter;
    tex.magFilter = THREE.LinearFilter;
    tex.needsUpdate = true;
  });

  const screenController = new OpticalCRTScreenController(maxAniso);

  // =========================================================================
  // 10 PHYSICAL MECHANICAL KEY ZONES MAPPED 1:1 TO REFERENCE PHOTO KEYPAD
  // =========================================================================
  let jumpToActiveExperiment = () => {};
  let togglePower = () => {};

  const PHYSICAL_KEYS: PhysicalKeyZone[] = [
    // Top Row
    {
      label: 'STS',
      tipEn: '[STS] System Status',
      tipZh: '[STS] 系统自检状态',
      rect: [0.456, 0.836, 0.558, 0.878],
      action: () => { screenController.mode = 'status'; screenController.powerOn = true; screenController.lastPaintSec = -1; }
    },
    {
      label: '01',
      tipEn: '[01] Karman Vortex',
      tipZh: '[01] 卡门涡街字符场',
      rect: [0.560, 0.834, 0.604, 0.876],
      action: () => screenController.selectExp(0)
    },
    {
      label: '02',
      tipEn: '[02] Ferrofluid Peaks',
      tipZh: '[02] 磁流体波峰',
      rect: [0.606, 0.830, 0.650, 0.872],
      action: () => screenController.selectExp(1)
    },
    {
      label: '03',
      tipEn: '[03] Megascaffold 3D',
      tipZh: '[03] 巨构塔楼线框',
      rect: [0.652, 0.824, 0.695, 0.866],
      action: () => screenController.selectExp(2)
    },
    {
      label: 'PWR',
      tipEn: '[PWR] CRT Power Collapse',
      tipZh: '[PWR] 显像管开关机',
      rect: [0.697, 0.818, 0.742, 0.860],
      action: () => togglePower()
    },
    // Bottom Row
    {
      label: 'EXE',
      tipEn: '[EXE] Launch Experiment ↓',
      tipZh: '[EXE] 启动当前实验 ↓',
      rect: [0.458, 0.882, 0.558, 0.926],
      action: () => jumpToActiveExperiment()
    },
    {
      label: '04',
      tipEn: '[04] C2 Jerk Spring',
      tipZh: '[04] C2 弹簧物理',
      rect: [0.560, 0.880, 0.604, 0.922],
      action: () => screenController.selectExp(3)
    },
    {
      label: '05',
      tipEn: '[05] Optical Halftone',
      tipZh: '[05] 光学半调折射',
      rect: [0.606, 0.876, 0.650, 0.918],
      action: () => screenController.selectExp(4)
    },
    {
      label: '06',
      tipEn: '[06] OASIS Isolines',
      tipZh: '[06] 极北等高线地形',
      rect: [0.652, 0.870, 0.695, 0.912],
      action: () => screenController.selectExp(5)
    },
    {
      label: 'OSC',
      tipEn: '[OSC] Lissajous Scope',
      tipZh: '[OSC] 谐波示波器',
      rect: [0.697, 0.863, 0.742, 0.906],
      action: () => { screenController.mode = 'wave'; screenController.powerOn = true; screenController.lastPaintSec = -1; }
    }
  ];

  // =========================================================================
  // PHOTOREALISTIC 3D OPTICAL RELIEF + LIVE CURVED CRT GLSL SHADER
  // =========================================================================
  const uniforms = {
    uPhoto: { value: photoTex },
    uScreen: { value: screenController.texture },
    uTime: { value: 0 },
    uDegauss: { value: 0 },
    uPowerAnim: { value: 1.0 },
    uGrade: { value: 0.0 }, // 0 = original, 1 = modern titanium, 2 = amber darkroom
    uPointer: { value: new THREE.Vector2(0.5, 0.5) },
    uHoverRect: { value: new THREE.Vector4(0, 0, 0, 0) },
    uHoverStrength: { value: 0.0 },
    uPressRect: { value: new THREE.Vector4(0, 0, 0, 0) },
    uPressStrength: { value: 0.0 },
    // Live user-tunable 3D relief & optical parameters
    uDepthScale: { value: 1.0 },
    uBarrel: { value: 0.088 },
    uGlassParallax: { value: 0.072 },
    uBloom: { value: 0.55 },
    uCrtGrain: { value: 1.0 },
    uSpecIntensity: { value: 0.26 }
  };

  const terminalShaderMat = new THREE.ShaderMaterial({
    uniforms,
    vertexShader: `
      attribute float aDepth;
      uniform float uDepthScale;
      varying vec2 vUv;
      varying vec3 vNormal;
      varying vec3 vViewDir;
      varying float vDepth;

      void main() {
        vUv = uv;
        vDepth = aDepth;
        vec3 displaced = vec3(position.x, position.y, position.z * uDepthScale);
        vec4 worldPos = modelMatrix * vec4(displaced, 1.0);
        vec3 scaledN = normalize(vec3(normal.xy * max(0.05, uDepthScale), normal.z));
        vNormal = normalize(mat3(modelMatrix) * scaledN);
        vViewDir = normalize(cameraPosition - worldPos.xyz);
        gl_Position = projectionMatrix * viewMatrix * worldPos;
      }
    `,
    fragmentShader: `
      precision highp float;

      uniform sampler2D uPhoto;
      uniform sampler2D uScreen;
      uniform float uTime;
      uniform float uDegauss;
      uniform float uPowerAnim;
      uniform float uGrade;
      uniform vec2 uPointer;
      uniform vec4 uHoverRect;
      uniform float uHoverStrength;
      uniform vec4 uPressRect;
      uniform float uPressStrength;
      uniform float uDepthScale;
      uniform float uBarrel;
      uniform float uGlassParallax;
      uniform float uBloom;
      uniform float uCrtGrain;
      uniform float uSpecIntensity;

      varying vec2 vUv;
      varying vec3 vNormal;
      varying vec3 vViewDir;
      varying float vDepth;

      float lum(vec3 c) {
        return dot(c, vec3(0.299, 0.587, 0.114));
      }

      float rectMask(vec2 imgUv, vec4 r, float feather) {
        if (r.z <= r.x) return 0.0;
        vec2 lo = smoothstep(r.xy - feather, r.xy + feather, imgUv);
        vec2 hi = 1.0 - smoothstep(r.zw - feather, r.zw + feather, imgUv);
        return lo.x * lo.y * hi.x * hi.y;
      }

      // Lightweight phosphor bloom tap around live curved screen UV
      vec3 sampleCRTPhosphor(vec2 suv, float split) {
        float r = texture2D(uScreen, suv + vec2(split, 0.0)).r;
        float g = texture2D(uScreen, suv).g;
        float b = texture2D(uScreen, suv - vec2(split, 0.0)).b;
        vec3 base = vec3(r, g, b);

        // 4-tap optical phosphor halation bloom
        vec2 off = vec2(0.0055, 0.0072);
        vec3 bloom =
          texture2D(uScreen, suv + vec2(off.x, off.y)).rgb +
          texture2D(uScreen, suv + vec2(-off.x, off.y)).rgb +
          texture2D(uScreen, suv + vec2(off.x, -off.y)).rgb +
          texture2D(uScreen, suv + vec2(-off.x, -off.y)).rgb;
        bloom *= 0.25;
        return base + max(bloom - 0.14, 0.0) * uBloom;
      }

      void main() {
        // Subtle parallax shift across the 3D sculpted depth surface
        vec2 parallax = vViewDir.xy * (vDepth - 0.5) * 0.018 * uDepthScale;
        vec2 uv = clamp(vUv + parallax * 0.35, 0.002, 0.998);
        vec2 imgUv = vec2(uv.x, 1.0 - uv.y);

        // 1. Sample base cinema photograph
        vec3 photoCol = texture2D(uPhoto, uv).rgb;

        // 2. Real-time Sobel micro-normal from high-res photo luminance for dynamic specular glints
        vec2 texel = vec2(1.0 / 1448.0, 1.0 / 1086.0) * 1.4;
        float lL = lum(texture2D(uPhoto, uv - vec2(texel.x, 0.0)).rgb);
        float lR = lum(texture2D(uPhoto, uv + vec2(texel.x, 0.0)).rgb);
        float lD = lum(texture2D(uPhoto, uv - vec2(0.0, texel.y)).rgb);
        float lU = lum(texture2D(uPhoto, uv + vec2(0.0, texel.y)).rgb);
        vec3 microN = normalize(vNormal + vec3((lL - lR) * 2.4, (lD - lU) * 2.4, 0.0));

        // 3. Exact fisheye curved CRT inner glass mask matching reference photo cavity
        vec2 cCenter = vec2(0.493, 0.456);
        vec2 cRad = vec2(0.282, 0.294);
        vec2 sp = (imgUv - cCenter) / cRad;
        // Fisheye top/bottom bow matching the real photo's wide-angle bezel curvature
        sp.y -= 0.044 * (1.0 - min(1.2, sp.x * sp.x));
        float superD = pow(pow(abs(sp.x), 4.6) + pow(abs(sp.y), 4.6), 1.0 / 4.6);
        float screenMask = 1.0 - smoothstep(0.90, 1.02, superD);

        // 4. Live Interactive Curved Phosphor CRT Layer (physically recessed behind thick glass!)
        vec3 crtFinal = vec3(0.0);
        if (screenMask > 0.001) {
          // Thick leaded CRT glass optical parallax shift
          vec2 glassParallax = vec2(-vViewDir.x, vViewDir.y) * uGlassParallax;
          vec2 p = sp + glassParallax;

          // Fisheye convex pillow warp matching reference text curvature
          float r2 = dot(p, p);
          vec2 warped = p * (0.93 + uBarrel * r2);

          // Magnetic degauss coil ripple distortion
          if (uDegauss > 0.001) {
            warped.x += sin(warped.y * 14.0 + uTime * 32.0) * 0.06 * uDegauss;
            warped.y += cos(warped.x * 11.0 - uTime * 26.0) * 0.035 * uDegauss;
          }

          // Authentic CRT cathode beam power-off vertical -> horizontal collapse
          float pwr = clamp(uPowerAnim, 0.0, 1.0);
          vec2 scrUv = vec2(warped.x * 0.5 + 0.5, 0.5 - warped.y * 0.5);
          float inBounds = step(0.0, scrUv.x) * step(scrUv.x, 1.0) * step(0.0, scrUv.y) * step(scrUv.y, 1.0);

          if (pwr > 0.35) {
            float yOpen = smoothstep(0.35, 1.0, pwr);
            vec2 beamUv = vec2(scrUv.x, 0.5 + (scrUv.y - 0.5) / max(0.015, yOpen));
            float beamIn = step(0.0, beamUv.y) * step(beamUv.y, 1.0) * inBounds;
            float rgbSplit = ((uGrade > 0.5 && uGrade < 1.5 ? 0.0008 : 0.0018) + r2 * 0.0032) * uCrtGrain + uDegauss * 0.025;
            vec3 phosphor = sampleCRTPhosphor(clamp(beamUv, 0.002, 0.998), rgbSplit) * beamIn;

            // Subtle rolling refresh band, scanlines & tube edge shadow vignette
            float scanline = mix(1.0, 0.90 + 0.10 * sin(scrUv.y * 560.0), clamp(uCrtGrain * 0.55, 0.0, 1.0));
            float roll = 1.0 + 0.045 * uCrtGrain * smoothstep(0.92, 1.0, sin(scrUv.y * 6.2831 - uTime * 1.35));
            float tubeVig = smoothstep(1.06, 0.32, superD);
            phosphor *= scanline * roll * mix(0.32, 1.12, tubeVig);

            // Bright horizontal collapse flare as power shuts off
            float collapseFlash = (1.0 - yOpen) * exp(-abs(scrUv.y - 0.5) * 42.0) * 1.45;
            vec3 flashTint = uGrade > 1.5 ? vec3(1.0, 0.78, 0.45) : (uGrade > 0.5 ? vec3(0.85, 0.96, 1.0) : vec3(0.76, 1.0, 0.88));
            crtFinal = phosphor + flashTint * collapseFlash;
          } else if (pwr > 0.01) {
            // Shrinking glowing cathode center dot
            float dotT = pwr / 0.35;
            float dx = abs(scrUv.x - 0.5) / max(0.02, dotT * 0.48);
            float dy = abs(scrUv.y - 0.5) / 0.016;
            float beamDot = exp(-(dx * dx * 1.4 + dy * dy)) * dotT * 1.8;
            vec3 flashTint = uGrade > 1.5 ? vec3(1.0, 0.78, 0.45) : (uGrade > 0.5 ? vec3(0.85, 0.96, 1.0) : vec3(0.76, 1.0, 0.88));
            crtFinal = vec3(0.01, 0.02, 0.015) + flashTint * beamDot;
          } else {
            crtFinal = vec3(0.010, 0.018, 0.014);
          }

          // Re-composite the REAL photographic upper-right optical glass specular glint [0.727, 0.303]!
          float spotDist = length((imgUv - vec2(0.727, 0.303)) * vec2(1.0, 0.85));
          float spotMask = 1.0 - smoothstep(0.018, 0.072, spotDist);
          float neutralSpec = max(0.0, min(photoCol.r, photoCol.b) - 0.06);
          crtFinal += photoCol * spotMask * smoothstep(0.02, 0.16, neutralSpec) * 0.95;

          // Subtle diagonal glass hairline scratch matching the photo (right-mid glass)
          vec2 scA = vec2(0.515, 0.565);
          vec2 scB = vec2(0.768, 0.415);
          vec2 scDir = scB - scA;
          float scT = clamp(dot(imgUv - scA, scDir) / dot(scDir, scDir), 0.0, 1.0);
          float scDist = length(imgUv - (scA + scDir * scT));
          float scratchLine = exp(-pow(scDist / 0.0014, 2.0)) * (0.45 + 0.55 * sin(scT * 18.0));
          crtFinal += vec3(0.18, 0.21, 0.20) * scratchLine * 0.45;

          // Live interactive cursor-tracking studio softbox sheen on the curved glass dome
          vec3 glassN = normalize(vec3(sp.x * 0.52, -sp.y * 0.52, 1.0));
          vec3 lightDir = normalize(vec3((uPointer.x - 0.5) * 2.4 + 0.45, (0.5 - uPointer.y) * 2.0 + 0.35, 1.45));
          vec3 halfV = normalize(lightDir + vViewDir);
          float glassSpec = pow(max(dot(glassN, halfV), 0.0), 42.0);
          float glassFresnel = pow(1.0 - max(dot(glassN, vViewDir), 0.0), 3.4);
          crtFinal += vec3(0.85, 0.92, 0.96) * glassSpec * (uSpecIntensity * 0.65);
          crtFinal += vec3(0.09, 0.14, 0.16) * glassFresnel * 0.55;
        }

        // 5. Dynamic 3D Specular Rim & Micro-Normal Glint on the Weathered Metal Chassis
        vec3 chassisCol = photoCol;
        vec3 cursorLight = normalize(vec3((uPointer.x - 0.5) * 2.6, (0.5 - uPointer.y) * 2.2 + 0.25, 1.35));
        vec3 H = normalize(cursorLight + vViewDir);
        float metalSpec = pow(max(dot(microN, H), 0.0), 26.0);
        float rimMask = (1.0 - screenMask) * smoothstep(0.04, 0.32, lum(photoCol));
        chassisCol += vec3(0.88, 0.92, 0.98) * metalSpec * rimMask * uSpecIntensity;

        // 6. Living Hardware LEDs (Ruby-Red LED at [0.706, 0.816] + Blue Top-Right Sensor Pod)
        float redDist = length((imgUv - vec2(0.706, 0.816)) * vec2(1.0, 0.78));
        float redPulse = mix(0.28, 1.0 + 0.24 * sin(uTime * 2.8), clamp(uPowerAnim, 0.0, 1.0));
        float redCore = exp(-pow(redDist / 0.011, 2.0)) * 0.55 * redPulse;
        float redHalo = exp(-pow(redDist / 0.042, 2.0)) * 0.22 * redPulse;
        chassisCol += vec3(1.0, 0.14, 0.18) * (redCore + redHalo) * (1.0 - screenMask);

        float blueDist = length((imgUv - vec2(0.752, 0.125)) * vec2(1.0, 0.82));
        float bluePulse = 0.65 + 0.35 * sin(uTime * 4.1 + 1.2);
        chassisCol += vec3(0.26, 0.62, 1.0) * exp(-pow(blueDist / 0.052, 2.0)) * 0.14 * bluePulse * (1.0 - screenMask);

        // 7. Interactive Physical Keycap Hover Glow & Depressed Shadow on Keypad
        if (uHoverStrength > 0.01) {
          float km = rectMask(imgUv, uHoverRect, 0.004);
          float kmInner = rectMask(imgUv, uHoverRect + vec4(0.004, 0.004, -0.004, -0.004), 0.003);
          float rim = max(0.0, km - kmInner);
          vec3 keyGlow = uGrade > 1.5 ? vec3(1.0, 0.70, 0.32) : (uGrade > 0.5 ? vec3(0.55, 0.88, 1.0) : vec3(0.38, 0.96, 0.68));
          chassisCol += keyGlow * (rim * 0.72 + km * 0.16) * uHoverStrength;
        }
        if (uPressStrength > 0.01) {
          float pm = rectMask(imgUv, uPressRect, 0.004);
          chassisCol *= (1.0 - pm * 0.42 * uPressStrength);
          vec3 flashCol = uGrade > 1.5 ? vec3(1.0, 0.76, 0.38) : (uGrade > 0.5 ? vec3(0.78, 0.95, 1.0) : vec3(0.45, 1.0, 0.72));
          chassisCol += flashCol * pm * 0.28 * uPressStrength;
        }

        // Composite seamlessly between sculpted photo chassis and recessed curved live CRT
        vec3 col = mix(chassisCol, crtFinal, screenMask);

        // 8. Real-Time Cinema Optical Grading Modes (Modern Titanium / Amber Darkroom)
        if (uGrade > 0.5 && uGrade < 1.5) {
          // Modern Monochrome Titanium Studio Grade
          float gLum = lum(chassisCol);
          vec3 titanium = mix(vec3(gLum * 0.92, gLum * 0.98, gLum * 1.08), chassisCol, 0.28);
          // Cool architectural rim lift
          titanium += vec3(0.015, 0.026, 0.042) * smoothstep(0.08, 0.5, gLum);
          col = mix(titanium, crtFinal, screenMask);
        } else if (uGrade > 1.5) {
          // Warm Tungsten Amber Darkroom Grade
          float gLum = lum(chassisCol);
          vec3 warmChassis = mix(vec3(gLum * 1.14, gLum * 0.90, gLum * 0.68), chassisCol, 0.42);
          col = mix(warmChassis, crtFinal, screenMask);
        }

        // Subtle fisheye outer vignette so the 3D mesh melts invisibly into the #000000 void
        vec2 edge = abs(vUv - 0.5) * 2.0;
        float frameFade = 1.0 - smoothstep(0.86, 1.0, max(edge.x, edge.y));
        col *= frameFade;

        gl_FragColor = vec4(col, 1.0);
      }
    `
  });

  // 4:3 Cinema Mesh matching 1448x1086 exactly
  const meshGeo = createSculptedTerminalGeometry(5.6, 4.2, 120, 90);
  const terminalMesh = new THREE.Mesh(meshGeo, terminalShaderMat);
  scene.add(terminalMesh);

  // =========================================================================
  // INTERACTIVE CAMERA FRAMING, ORBIT, RAYCAST KEYPAD & FLOATING KEY TOOLTIP
  // =========================================================================
  const CAMERA_PRESETS: Record<CameraPreset, { pos: [number, number, number]; look: [number, number, number]; fov: number }> = {
    macro: { pos: [0, 0.02, 4.92], look: [0, -0.02, 0.12], fov: 44 },
    studio: { pos: [-1.62, 0.44, 4.86], look: [0.06, -0.04, 0.08], fov: 43 },
    keys: { pos: [0.58, -1.26, 2.75], look: [0.46, -1.48, 0.18], fov: 40 }
  };

  let activeGrade: OpticalGrade = 'original';
  let activePreset: CameraPreset = 'macro';
  let userYaw = 0;
  let userPitch = 0;
  let targetYaw = 0;
  let targetPitch = 0;
  let pointerX = 0;
  let pointerY = 0;
  let smoothPtrU = 0.5;
  let smoothPtrV = 0.5;
  let dragging = false;
  let dragLastX = 0;
  let dragLastY = 0;
  let dragDist = 0;
  let degaussAmount = 0;
  let powerAnim = 1.0;
  let hoveredKeyIdx = -1;
  let pressStrength = 0;

  const keyTooltipEl = document.getElementById('js-crt-key-tip');

  jumpToActiveExperiment = () => {
    const exp = LAB_EXPS[screenController.selectedExpIdx];
    const targetEl = document.getElementById(exp.id);
    if (targetEl) {
      targetEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  };

  togglePower = () => {
    screenController.powerOn = !screenController.powerOn;
    audio.powerSwitch(screenController.powerOn);
    if (screenController.powerOn) {
      screenController.reboot(clock.getElapsedTime());
    }
  };

  function updateHeroCopy() {
    const m = GRADE_META[activeGrade];
    const zh = getLang() === 'zh';
    const kickerEl = document.getElementById('js-hw-kicker');
    const titleEl = document.getElementById('js-hw-title');
    const hintEl = document.getElementById('js-hw-hint');
    if (kickerEl) kickerEl.textContent = zh ? m.kickerZh : m.kickerEn;
    if (titleEl) titleEl.textContent = zh ? m.titleZh : m.titleEn;
    if (hintEl) hintEl.textContent = zh ? m.hintZh : m.hintEn;
  }

  function setGrade(grade: OpticalGrade, playSound = false) {
    activeGrade = grade;
    uniforms.uGrade.value = GRADE_META[grade].gradeIndex;
    screenController.setGrade(grade);
    degaussAmount = 0.24;

    document.querySelectorAll<HTMLButtonElement>('[data-hw-grade]').forEach(btn => {
      const on = btn.getAttribute('data-hw-grade') === grade;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });

    updateHeroCopy();
    if (playSound) audio.keyClick();
  }

  function setPreset(preset: CameraPreset) {
    activePreset = preset;
    targetYaw = 0;
    targetPitch = 0;
    document.querySelectorAll<HTMLButtonElement>('[data-cam-preset]').forEach(btn => {
      const on = btn.getAttribute('data-cam-preset') === preset;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  function triggerDegauss() {
    degaussAmount = 1.0;
    audio.degauss();
    screenController.pushLog('> DEGAUSS COIL DISCHARGED... OK');
  }

  function triggerKey(idx: number) {
    const k = PHYSICAL_KEYS[idx];
    if (!k) return;
    uniforms.uPressRect.value.set(k.rect[0], k.rect[1], k.rect[2], k.rect[3]);
    pressStrength = 1.0;
    if (k.label !== 'PWR') audio.keyClick();
    k.action();
  }

  function triggerKeyByLabel(label: string) {
    const idx = PHYSICAL_KEYS.findIndex(k => k.label === label);
    if (idx >= 0) triggerKey(idx);
  }

  function hitTestMeshUV(clientX: number, clientY: number): { u: number; vImg: number } | null {
    const rect = canvasEl.getBoundingClientRect();
    _v2.set(
      ((clientX - rect.left) / Math.max(1, rect.width)) * 2 - 1,
      -(((clientY - rect.top) / Math.max(1, rect.height)) * 2 - 1)
    );
    _raycaster.setFromCamera(_v2, camera);
    const hits = _raycaster.intersectObject(terminalMesh, false);
    if (!hits.length || !hits[0].uv) return null;
    return { u: hits[0].uv.x, vImg: 1.0 - hits[0].uv.y };
  }

  function findKeyAt(u: number, vImg: number): number {
    for (let i = 0; i < PHYSICAL_KEYS.length; i++) {
      const [x0, y0, x1, y1] = PHYSICAL_KEYS[i].rect;
      if (u >= x0 && u <= x1 && vImg >= y0 && vImg <= y1) return i;
    }
    return -1;
  }

  // Pointer interaction: drag to orbit 3D sculpted mesh + hover/click exact photo keycaps
  let lastRaycastMs = 0;
  canvasEl.addEventListener('pointerdown', e => {
    dragging = true;
    dragLastX = e.clientX;
    dragLastY = e.clientY;
    dragDist = 0;
    canvasEl.classList.add('is-grabbing');
    try { canvasEl.setPointerCapture(e.pointerId); } catch {}
  });

  canvasEl.addEventListener('pointermove', e => {
    const rect = canvasEl.getBoundingClientRect();
    pointerX = ((e.clientX - rect.left) / Math.max(1, rect.width)) * 2 - 1;
    pointerY = -(((e.clientY - rect.top) / Math.max(1, rect.height)) * 2 - 1);

    if (dragging) {
      const dx = e.clientX - dragLastX;
      const dy = e.clientY - dragLastY;
      dragLastX = e.clientX;
      dragLastY = e.clientY;
      dragDist += Math.hypot(dx, dy);
      targetYaw = THREE.MathUtils.clamp(targetYaw + dx * 0.0042, -0.44, 0.44);
      targetPitch = THREE.MathUtils.clamp(targetPitch + dy * 0.0036, -0.26, 0.28);
      if (keyTooltipEl) keyTooltipEl.classList.remove('is-visible');
      return;
    }

    const now = performance.now();
    if (now - lastRaycastMs > 32) {
      lastRaycastMs = now;
      const hit = hitTestMeshUV(e.clientX, e.clientY);
      if (hit) {
        screenController.cursorU = hit.u;
        screenController.cursorV = hit.vImg;
        const kIdx = findKeyAt(hit.u, hit.vImg);
        hoveredKeyIdx = kIdx;
        if (kIdx >= 0) {
          const k = PHYSICAL_KEYS[kIdx];
          uniforms.uHoverRect.value.set(k.rect[0], k.rect[1], k.rect[2], k.rect[3]);
          canvasEl.style.cursor = 'pointer';
          if (keyTooltipEl) {
            const zh = getLang() === 'zh';
            keyTooltipEl.textContent = zh ? k.tipZh : k.tipEn;
            keyTooltipEl.style.left = `${e.clientX - rect.left}px`;
            keyTooltipEl.style.top = `${e.clientY - rect.top - 16}px`;
            keyTooltipEl.classList.add('is-visible');
          }
        } else {
          canvasEl.style.cursor = 'grab';
          if (keyTooltipEl) keyTooltipEl.classList.remove('is-visible');
        }
      } else {
        hoveredKeyIdx = -1;
        canvasEl.style.cursor = 'grab';
        if (keyTooltipEl) keyTooltipEl.classList.remove('is-visible');
      }
    }
  });

  const endPointer = (e: PointerEvent) => {
    if (!dragging) return;
    dragging = false;
    canvasEl.classList.remove('is-grabbing');
    if (dragDist < 7) {
      const hit = hitTestMeshUV(e.clientX, e.clientY);
      if (hit) {
        const kIdx = findKeyAt(hit.u, hit.vImg);
        if (kIdx >= 0) triggerKey(kIdx);
      }
    }
  };
  canvasEl.addEventListener('pointerup', endPointer);
  canvasEl.addEventListener('pointercancel', endPointer);
  canvasEl.addEventListener('pointerleave', () => {
    pointerX = 0;
    pointerY = 0;
    hoveredKeyIdx = -1;
    if (keyTooltipEl) keyTooltipEl.classList.remove('is-visible');
  });

  // Keyboard shortcuts
  scope.listen(window, 'keydown', e => {
    const tag = (e.target as HTMLElement | null)?.tagName;
    if (document.querySelector('dialog[open]') || (e.target as Element)?.closest?.('input,textarea,button,a,select,[role=dialog],.floating-ai')) return;
    if (window.scrollY > window.innerHeight * 0.85) return;

    if (e.key >= '1' && e.key <= '6') {
      triggerKeyByLabel(`0${e.key}`);
    } else if (e.key === 'Enter' && screenController.mode === 'exp') {
      triggerKeyByLabel('EXE');
    } else if (e.key === 'p' || e.key === 'P') {
      triggerKeyByLabel('PWR');
    } else if (e.key === 'h' || e.key === 'H') {
      toggleHudCollapse();
    }
  });

  // Dock wiring
  document.querySelectorAll<HTMLButtonElement>('[data-hw-grade]').forEach(btn => {
    btn.addEventListener('click', () => {
      const g = btn.getAttribute('data-hw-grade') as OpticalGrade | null;
      if (g && GRADE_META[g]) setGrade(g, true);
    });
  });

  document.querySelectorAll<HTMLButtonElement>('[data-cam-preset]').forEach(btn => {
    btn.addEventListener('click', () => {
      const p = btn.getAttribute('data-cam-preset') as CameraPreset | null;
      if (p) setPreset(p);
    });
  });

  const degaussBtn = document.getElementById('js-crt-degauss');
  if (degaussBtn) degaussBtn.addEventListener('click', triggerDegauss);

  const powerBtn = document.getElementById('js-crt-power');
  if (powerBtn) powerBtn.addEventListener('click', () => triggerKeyByLabel('PWR'));

  const rebootBtn = document.getElementById('js-crt-reboot');
  if (rebootBtn) {
    rebootBtn.addEventListener('click', () => {
      audio.keyClick();
      screenController.reboot(clock.getElapsedTime());
    });
  }

  const scrollBtn = document.getElementById('js-crt-scroll-down');
  if (scrollBtn) {
    scrollBtn.addEventListener('click', () => {
      const target = document.getElementById('lab-sandbox');
      if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  }

  const hudDock = document.getElementById('js-crt-dock');
  const hudToggle = document.getElementById('js-crt-hud-toggle');
  const tunerDrawer = document.getElementById('js-crt-tuner');
  const tunerToggleBtn = document.getElementById('js-crt-tuner-btn');
  const tunerResetBtn = document.getElementById('js-crt-tuner-reset');

  const TUNER_DEFAULTS: Record<string, { uniform: 'uDepthScale' | 'uBarrel' | 'uGlassParallax' | 'uBloom' | 'uCrtGrain' | 'uSpecIntensity'; def: number; digits: number }> = {
    depth: { uniform: 'uDepthScale', def: 1.0, digits: 2 },
    barrel: { uniform: 'uBarrel', def: 0.09, digits: 2 },
    parallax: { uniform: 'uGlassParallax', def: 0.07, digits: 2 },
    bloom: { uniform: 'uBloom', def: 0.55, digits: 2 },
    grain: { uniform: 'uCrtGrain', def: 1.0, digits: 2 },
    spec: { uniform: 'uSpecIntensity', def: 0.26, digits: 2 }
  };

  function syncTunerSlider(key: string, val: number) {
    const cfg = TUNER_DEFAULTS[key];
    if (!cfg) return;
    uniforms[cfg.uniform].value = val;
    const out = document.querySelector<HTMLElement>(`[data-tuner-val="${key}"]`);
    if (out) out.textContent = val.toFixed(cfg.digits);
  }

  document.querySelectorAll<HTMLInputElement>('[data-tuner-param]').forEach(inp => {
    const key = inp.getAttribute('data-tuner-param') || '';
    inp.addEventListener('input', () => {
      syncTunerSlider(key, parseFloat(inp.value));
    });
  });

  if (tunerResetBtn) {
    tunerResetBtn.addEventListener('click', () => {
      audio.keyClick();
      Object.keys(TUNER_DEFAULTS).forEach(key => {
        const cfg = TUNER_DEFAULTS[key];
        const inp = document.querySelector<HTMLInputElement>(`[data-tuner-param="${key}"]`);
        if (inp) inp.value = String(cfg.def);
        syncTunerSlider(key, cfg.def);
      });
    });
  }

  let tunerOpen = false;
  if (tunerToggleBtn) {
    tunerToggleBtn.addEventListener('click', () => {
      tunerOpen = !tunerOpen;
      tunerToggleBtn.classList.toggle('is-active', tunerOpen);
      tunerToggleBtn.setAttribute('aria-pressed', tunerOpen ? 'true' : 'false');
      if (tunerDrawer) tunerDrawer.classList.toggle('is-open', tunerOpen);
      audio.keyClick();
    });
  }

  let hudCollapsed = false;
  function toggleHudCollapse() {
    hudCollapsed = !hudCollapsed;
    if (hudDock) hudDock.classList.toggle('is-collapsed', hudCollapsed);
    if (hudCollapsed && tunerOpen) {
      tunerOpen = false;
      if (tunerDrawer) tunerDrawer.classList.remove('is-open');
      if (tunerToggleBtn) {
        tunerToggleBtn.classList.remove('is-active');
        tunerToggleBtn.setAttribute('aria-pressed', 'false');
      }
    }
    if (hudToggle) {
      hudToggle.setAttribute('aria-expanded', hudCollapsed ? 'false' : 'true');
      const zh = getLang() === 'zh';
      hudToggle.textContent = hudCollapsed
        ? (zh ? '▴ 展开控制台' : '▴ Show Controls')
        : (zh ? '▾ 隐藏控制台' : '▾ Hide Controls');
    }
  }
  if (hudToggle) hudToggle.addEventListener('click', toggleHudCollapse);

  scope.listen(window, 'fo9c:langchange', () => {
    screenController.lastPaintSec = -1;
    updateHeroCopy();
    if (hudToggle) {
      const zh = getLang() === 'zh';
      hudToggle.textContent = hudCollapsed
        ? (zh ? '▴ 展开控制台' : '▴ Show Controls')
        : (zh ? '▾ 隐藏控制台' : '▾ Hide Controls');
    }
  });

  // WebGL context resilience
  let contextLost = false;
  canvasEl.addEventListener('webglcontextlost', e => {
    e.preventDefault();
    contextLost = true;
  });
  canvasEl.addEventListener('webglcontextrestored', () => {
    contextLost = false;
    screenController.lastPaintSec = -1;
  });

  function onResize() {
    const w = canvasHost.clientWidth || window.innerWidth;
    const h = canvasHost.clientHeight || window.innerHeight;
    camera.aspect = w / Math.max(1, h);
    const baseFov = CAMERA_PRESETS[activePreset].fov;
    // Adapt FOV smoothly for ultrawide vs mobile portrait so full fisheye bezel frames cleanly
    const aspectAdjust = camera.aspect < 1.15 ? 14 : (camera.aspect > 1.85 ? -3 : 0);
    camera.fov = baseFov + aspectAdjust;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
  }
  onResize();
  scope.listen(window, 'resize', onResize);

  let heroVisible = true;
  if ('IntersectionObserver' in window) {
    const io = scope.observe(IntersectionObserver, entries => {
      entries.forEach(entry => { heroVisible = entry.isIntersecting; });
    }, { rootMargin: '120px 0px' });
    io.observe(heroSection);
  }

  let frameId = 0;
  function afterDraw(cb: () => void) {
    const gl = renderer.getContext() as WebGL2RenderingContext;
    if (typeof gl.fenceSync === 'function') {
      const sync = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
      gl.flush();
      const poll = () => {
        const state = sync && gl.getSyncParameter(sync, gl.SYNC_STATUS);
        if (state === gl.UNSIGNALED) {
          frameId = scope.delay(poll, 5);
        } else {
          if (sync) gl.deleteSync(sync);
          frameId = scope.delay(cb, 75);
        }
      };
      frameId = scope.delay(poll, 5);
    } else {
      frameId = scope.delay(cb, 80);
    }
  }

  setGrade('original', false);
  const clock = new THREE.Clock();
  screenController.reboot(0);
  screenController.paint(0, true);

  function tick() {
    const dt = Math.min(0.05, clock.getDelta());
    const elapsed = clock.getElapsedTime();

    if (heroVisible && !contextLost) {
      screenController.paint(elapsed, false);

      uniforms.uTime.value = elapsed;

      // Degauss wave decay
      if (degaussAmount > 0.001) {
        degaussAmount = THREE.MathUtils.damp(degaussAmount, 0, 3.2, dt);
        if (degaussAmount < 0.002) degaussAmount = 0;
      }
      uniforms.uDegauss.value = degaussAmount;

      // Authentic CRT power collapse / warm-up curve
      const targetPwr = screenController.powerOn ? 1.0 : 0.0;
      powerAnim = THREE.MathUtils.damp(powerAnim, targetPwr, screenController.powerOn ? 6.5 : 8.5, dt);
      uniforms.uPowerAnim.value = powerAnim;

      // Key hover & press glow damping
      uniforms.uHoverStrength.value = THREE.MathUtils.damp(
        uniforms.uHoverStrength.value,
        hoveredKeyIdx >= 0 ? 1.0 : 0.0,
        14,
        dt
      );
      if (pressStrength > 0.001) {
        pressStrength = THREE.MathUtils.damp(pressStrength, 0, 10, dt);
      }
      uniforms.uPressStrength.value = pressStrength;

      // Smooth cursor light & glass reflection tracking
      smoothPtrU = THREE.MathUtils.damp(smoothPtrU, pointerX * 0.5 + 0.5, 7, dt);
      smoothPtrV = THREE.MathUtils.damp(smoothPtrV, 0.5 - pointerY * 0.5, 7, dt);
      uniforms.uPointer.value.set(smoothPtrU, smoothPtrV);

      // Smooth damped 3D perspective camera orbit over sculpted depth relief
      const preset = CAMERA_PRESETS[activePreset];
      const aspectAdjust = camera.aspect < 1.15 ? 14 : (camera.aspect > 1.85 ? -3 : 0);
      const desiredFov = preset.fov + aspectAdjust;
      if (Math.abs(camera.fov - desiredFov) > 0.05) {
        camera.fov = THREE.MathUtils.damp(camera.fov, desiredFov, 6, dt);
        camera.updateProjectionMatrix();
      }

      userYaw = THREE.MathUtils.damp(userYaw, targetYaw, 6.5, dt);
      userPitch = THREE.MathUtils.damp(userPitch, targetPitch, 6.5, dt);

      const parallaxYaw = reducedMotion ? 0 : pointerX * 0.14;
      const parallaxPitch = reducedMotion ? 0 : pointerY * 0.09;
      const idleBreath = reducedMotion ? 0 : Math.sin(elapsed * 0.55) * 0.025;

      const totalYaw = userYaw + parallaxYaw;
      const totalPitch = userPitch + parallaxPitch;

      const baseR = Math.hypot(preset.pos[0], preset.pos[2]);
      const baseAngle = Math.atan2(preset.pos[0], preset.pos[2]);
      const finalAngle = baseAngle + totalYaw;

      _camTargetPos.set(
        Math.sin(finalAngle) * baseR,
        preset.pos[1] + totalPitch * 1.15 + idleBreath,
        Math.cos(finalAngle) * baseR
      );
      _camTargetLook.set(preset.look[0], preset.look[1], preset.look[2]);

      camera.position.x = THREE.MathUtils.damp(camera.position.x, _camTargetPos.x, 5.8, dt);
      camera.position.y = THREE.MathUtils.damp(camera.position.y, _camTargetPos.y, 5.8, dt);
      camera.position.z = THREE.MathUtils.damp(camera.position.z, _camTargetPos.z, 5.8, dt);

      _camCurrentLook.x = THREE.MathUtils.damp(_camCurrentLook.x, _camTargetLook.x, 6.2, dt);
      _camCurrentLook.y = THREE.MathUtils.damp(_camCurrentLook.y, _camTargetLook.y, 6.2, dt);
      _camCurrentLook.z = THREE.MathUtils.damp(_camCurrentLook.z, _camTargetLook.z, 6.2, dt);
      camera.lookAt(_camCurrentLook);

      renderer.render(scene, camera);
    }

    if (isSoftwareGl) {
      afterDraw(tick);
    } else {
      frameId = scope.frame(tick);
    }
  }

  tick();

  scope.disposers.push(() => {
    scope.stopFrame(frameId);
    clearTimeout(frameId);
    photoTex.dispose();
    screenController.texture.dispose();
    meshGeo.dispose();
    terminalShaderMat.dispose();
    renderer.dispose();
    renderer.forceContextLoss();
  });
}


initLabTerminal3D();
}
