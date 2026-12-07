// Ported from fo9c/fo9c.me @ d2c06fd. DOM effects are disposed on Vue route changes.
import { effectScope } from './effectScope'
import handsUrl from '@/assets/gallery/creation-hands.jpg'
import oasisUrl from '@/assets/gallery/oasis.jpg'
import { isDemoPoster } from './posters'

function setChassisCaption(bar, item) {
  const title = document.createElement('span')
  title.className = 'lm-chassis-title'
  title.textContent = item.title
  const meta = document.createElement('span')
  meta.className = 'lm-chassis-meta'
  meta.textContent = item.num + ' · ' + item.scaleLabel
  bar.append(title, meta)
}
export function mountExhibits(root, films) {
  const scope = effectScope();
  const byId = id => root.querySelector('#' + id);
  const originalPlates = [
    { thumbSrc: oasisUrl, cropClass: 'is-crop-top' },
    { thumbSrc: handsUrl, cropClass: 'is-crop-mid' },
    { kind: 'workbench' }, { kind: 'shader' }, { kind: 'spring' }, { kind: 'space3d' }
  ];
  const LAB_ITEMS = films.map((film, index) => ({
    id: film.id, num: String(index + 1).padStart(2, '0'), scaleLabel: film.quality || film.type,
    mediumEn: (film.genres || []).join(' / '), mediumZh: (film.genres || []).join(' / '),
    year: film.year, size: index < 3 ? 'lg' : 'sm',
    ...(film.posterUrl && !isDemoPoster(film.posterUrl) ? { thumbSrc: film.posterUrl } : originalPlates[index % originalPlates.length]),
    title: film.title, descEn: film.description || film.subtitle, descZh: film.description || film.subtitle,
    href: '/Flex/watch/' + encodeURIComponent(film.id)
  }));
  if (!LAB_ITEMS.length) return scope.dispose;
  function isZh() { return document.documentElement.dataset.lang !== 'en'; }
      const MASTER_SPECS = {
        workbench: { w: 520, h: 400 },
        shader: { w: 460, h: 400 },
        spring: { w: 460, h: 400 },
        space3d: { w: 460, h: 400 }
      };
      const masters = {};
      Object.keys(MASTER_SPECS).forEach(kind => {
        const spec = MASTER_SPECS[kind];
        const c = document.createElement('canvas');
        c.width = spec.w;
        c.height = spec.h;
        masters[kind] = { canvas: c, ctx: c.getContext('2d'), w: spec.w, h: spec.h };
      });

      function fillStudioBackdrop(ctx, cw, ch, ax, ay) {
        const bg = ctx.createRadialGradient(cw * ax, ch * ay, 12, cw * 0.5, ch * 0.5, Math.max(cw, ch) * 0.78);
        bg.addColorStop(0, '#262930');
        bg.addColorStop(0.56, '#181A1E');
        bg.addColorStop(1, '#111215');
        ctx.fillStyle = bg;
        ctx.fillRect(0, 0, cw, ch);
      }

      function drawMaster(kind, t) {
        const buf = masters[kind];
        if (!buf || !buf.ctx) return;
        const ctx = buf.ctx;
        const cw = buf.w, ch = buf.h;

        if (kind === 'workbench') {
          fillStudioBackdrop(ctx, cw, ch, 0.52, 0.42);
          const glow = ctx.createRadialGradient(cw * 0.50, ch * 0.48, 8, cw * 0.50, ch * 0.48, cw * 0.36);
          glow.addColorStop(0, 'rgba(34, 197, 94, 0.18)');
          glow.addColorStop(1, 'rgba(34, 197, 94, 0)');
          ctx.fillStyle = glow;
          ctx.fillRect(0, 0, cw, ch);

          ctx.fillStyle = 'rgba(243, 241, 236, 0.08)';
          for (let y = 18; y < ch; y += 22) {
            for (let x = 18; x < cw; x += 22) ctx.fillRect(x, y, 1, 1);
          }

          const drift = Math.sin(t * 0.75) * 5;
          const nodes = [
            { x: cw * 0.07, y: ch * 0.34 + drift * 0.4, w: cw * 0.23, h: ch * 0.23, accent: false },
            { x: cw * 0.36, y: ch * 0.25 - drift * 0.35, w: cw * 0.28, h: ch * 0.37, accent: true },
            { x: cw * 0.71, y: ch * 0.23 + drift * 0.35, w: cw * 0.21, h: ch * 0.20, accent: false },
            { x: cw * 0.69, y: ch * 0.54 - drift * 0.3, w: cw * 0.23, h: ch * 0.21, accent: false }
          ];
          const links = [
            [nodes[0].x + nodes[0].w, nodes[0].y + nodes[0].h * 0.5, nodes[1].x, nodes[1].y + nodes[1].h * 0.38],
            [nodes[1].x + nodes[1].w, nodes[1].y + nodes[1].h * 0.34, nodes[2].x, nodes[2].y + nodes[2].h * 0.5],
            [nodes[1].x + nodes[1].w, nodes[1].y + nodes[1].h * 0.72, nodes[3].x, nodes[3].y + nodes[3].h * 0.5]
          ];
          links.forEach(([x1, y1, x2, y2], idx) => {
            const mx = (x1 + x2) * 0.5;
            ctx.beginPath();
            ctx.moveTo(x1, y1);
            ctx.bezierCurveTo(mx, y1, mx, y2, x2, y2);
            ctx.strokeStyle = idx === 1 ? 'rgba(52, 211, 153, 0.68)' : 'rgba(243, 241, 236, 0.26)';
            ctx.lineWidth = idx === 1 ? 1.6 : 1.05;
            ctx.stroke();

            const u = (t * 0.35 + idx * 0.33) % 1;
            const inv = 1 - u;
            const px = inv * inv * inv * x1 + 3 * inv * inv * u * mx + 3 * inv * u * u * mx + u * u * u * x2;
            const py = inv * inv * inv * y1 + 3 * inv * inv * u * y1 + 3 * inv * u * u * y2 + u * u * u * y2;
            ctx.beginPath();
            ctx.arc(px, py, 3.2, 0, Math.PI * 2);
            ctx.fillStyle = '#34D399';
            ctx.fill();
          });

          nodes.forEach(n => {
            ctx.fillStyle = n.accent ? 'rgba(27, 34, 30, 0.95)' : 'rgba(28, 30, 35, 0.90)';
            ctx.fillRect(n.x, n.y, n.w, n.h);
            ctx.strokeStyle = n.accent ? 'rgba(52, 211, 153, 0.62)' : 'rgba(255, 255, 255, 0.15)';
            ctx.lineWidth = 1;
            ctx.strokeRect(n.x + 0.5, n.y + 0.5, n.w - 1, n.h - 1);
            ctx.fillStyle = 'rgba(255, 255, 255, 0.16)';
            ctx.fillRect(n.x + 1, n.y + 1, n.w - 2, 1);
            ctx.fillStyle = n.accent ? 'rgba(52, 211, 153, 0.90)' : 'rgba(243, 241, 236, 0.42)';
            ctx.fillRect(n.x + 12, n.y + 14, n.w * 0.42, 3.5);
            ctx.fillStyle = 'rgba(243, 241, 236, 0.16)';
            ctx.fillRect(n.x + 12, n.y + 28, n.w - 24, 3);
            ctx.fillRect(n.x + 12, n.y + 39, n.w * 0.62, 3);
            if (n.h > 100) {
              ctx.fillStyle = 'rgba(34, 197, 94, 0.14)';
              ctx.fillRect(n.x + 12, n.y + 56, n.w - 24, n.h - 70);
            }
          });
        } else if (kind === 'shader') {
          fillStudioBackdrop(ctx, cw, ch, 0.48, 0.42);
          const cx = cw * (0.5 + Math.sin(t * 0.5) * 0.08);
          const cy = ch * (0.5 + Math.cos(t * 0.65) * 0.08);
          const halo = ctx.createRadialGradient(cx, cy, 4, cx, cy, Math.min(cw, ch) * 0.42);
          halo.addColorStop(0, 'rgba(243, 241, 236, 0.14)');
          halo.addColorStop(0.55, 'rgba(34, 197, 94, 0.09)');
          halo.addColorStop(1, 'rgba(0, 0, 0, 0)');
          ctx.fillStyle = halo;
          ctx.fillRect(0, 0, cw, ch);

          const maxR = Math.min(cw, ch) * 0.44;
          const rings = 13;
          for (let i = 1; i <= rings; i++) {
            const baseR = (i / rings) * maxR;
            ctx.beginPath();
            for (let s = 0; s <= 64; s++) {
              const a = (s / 64) * Math.PI * 2;
              const lobe = Math.sin(a * 5 + t * 1.15 + i * 0.42) * 9.5 + Math.cos(a * 3 - t * 0.85) * 4.2;
              const r = baseR + lobe * (i / rings);
              const px = cx + Math.cos(a) * r;
              const py = cy + Math.sin(a) * r;
              if (s === 0) ctx.moveTo(px, py);
              else ctx.lineTo(px, py);
            }
            ctx.closePath();
            const acc = i === 4 || i === 9;
            ctx.strokeStyle = acc
              ? `rgba(52, 211, 153, ${(0.38 + (1 - i / rings) * 0.52).toFixed(2)})`
              : `rgba(243, 241, 236, ${(0.14 + (1 - i / rings) * 0.40).toFixed(2)})`;
            ctx.lineWidth = acc ? 1.65 : 1.05;
            ctx.stroke();
          }
        } else if (kind === 'spring') {
          fillStudioBackdrop(ctx, cw, ch, 0.5, 0.45);
          const midY = ch * 0.5;
          ctx.strokeStyle = 'rgba(243, 241, 236, 0.07)';
          ctx.lineWidth = 1;
          for (let gx = 36; gx < cw; gx += 44) {
            ctx.beginPath(); ctx.moveTo(gx, 22); ctx.lineTo(gx, ch - 22); ctx.stroke();
          }
          ctx.beginPath();
          ctx.moveTo(24, midY);
          ctx.lineTo(cw - 24, midY);
          ctx.strokeStyle = 'rgba(243, 241, 236, 0.16)';
          ctx.stroke();

          for (let layer = 2; layer >= 0; layer--) {
            ctx.beginPath();
            const phase = t * (1.25 + layer * 0.22);
            for (let i = 0; i <= 76; i++) {
              const u = i / 76;
              const x = 24 + u * (cw - 48);
              const env = Math.exp(-u * (1.05 + layer * 0.42)) * Math.sin(u * Math.PI);
              const y = midY + Math.sin(u * Math.PI * 5.2 - phase) * env * (ch * 0.34);
              if (i === 0) ctx.moveTo(x, y);
              else ctx.lineTo(x, y);
            }
            ctx.strokeStyle = layer === 0 ? 'rgba(52, 211, 153, 0.94)' : `rgba(243, 241, 236, ${(0.32 - layer * 0.08).toFixed(2)})`;
            ctx.lineWidth = layer === 0 ? 2.1 : 1.1;
            ctx.stroke();
          }
          const uP = 0.28 + (Math.sin(t * 0.65) * 0.5 + 0.5) * 0.42;
          const px = 24 + uP * (cw - 48);
          const py = midY + Math.sin(uP * Math.PI * 5.2 - t * 1.25) * Math.exp(-uP * 1.05) * Math.sin(uP * Math.PI) * (ch * 0.34);
          const ptGlow = ctx.createRadialGradient(px, py, 1, px, py, 20);
          ptGlow.addColorStop(0, 'rgba(52, 211, 153, 0.68)');
          ptGlow.addColorStop(1, 'rgba(52, 211, 153, 0)');
          ctx.fillStyle = ptGlow;
          ctx.beginPath(); ctx.arc(px, py, 20, 0, Math.PI * 2); ctx.fill();
          ctx.beginPath(); ctx.arc(px, py, 4.5, 0, Math.PI * 2); ctx.fillStyle = '#34D399'; ctx.fill();
        } else {
          fillStudioBackdrop(ctx, cw, ch, 0.5, 0.34);
          const yaw = t * 0.45;
          const pitch = 0.40 + Math.sin(t * 0.4) * 0.11;
          const cosY = Math.cos(yaw), sinY = Math.sin(yaw);
          const cosP = Math.cos(pitch), sinP = Math.sin(pitch);
          const sc = Math.min(cw, ch) * 0.24;
          function proj(vx, vy, vz) {
            const rx = vx * cosY - vz * sinY;
            const rz = vx * sinY + vz * cosY;
            const ry = vy * cosP - rz * sinP;
            return [cw * 0.5 + rx * sc, ch * 0.58 - ry * sc];
          }
          function box(w, h, d, yOff, strokeCol, fillCol, lw) {
            const hw = w * 0.5, hd = d * 0.5;
            const pts = [
              proj(-hw, yOff, -hd), proj(hw, yOff, -hd), proj(hw, yOff, hd), proj(-hw, yOff, hd),
              proj(-hw, yOff + h, -hd), proj(hw, yOff + h, -hd), proj(hw, yOff + h, hd), proj(-hw, yOff + h, hd)
            ];
            if (fillCol) {
              ctx.beginPath();
              ctx.moveTo(pts[4][0], pts[4][1]);
              ctx.lineTo(pts[5][0], pts[5][1]);
              ctx.lineTo(pts[6][0], pts[6][1]);
              ctx.lineTo(pts[7][0], pts[7][1]);
              ctx.closePath();
              ctx.fillStyle = fillCol;
              ctx.fill();
            }
            const edges = [[0,1],[1,2],[2,3],[3,0],[4,5],[5,6],[6,7],[7,4],[0,4],[1,5],[2,6],[3,7]];
            ctx.beginPath();
            edges.forEach(([a, b]) => { ctx.moveTo(pts[a][0], pts[a][1]); ctx.lineTo(pts[b][0], pts[b][1]); });
            ctx.strokeStyle = strokeCol;
            ctx.lineWidth = lw;
            ctx.stroke();
          }
          box(2.2, 0.22, 2.2, -1.02, 'rgba(243, 241, 236, 0.24)', 'rgba(243, 241, 236, 0.05)', 1.15);
          box(1.32, 1.44, 1.06, -0.80, 'rgba(243, 241, 236, 0.58)', 'rgba(243, 241, 236, 0.07)', 1.3);
          box(0.50, 1.96, 0.50, -0.80, 'rgba(52, 211, 153, 0.90)', 'rgba(34, 197, 94, 0.16)', 1.55);
        }
      }

      const canvasBuckets = { aristide: [], aristideExpand: [], bezel: [], canvas: [], wheel: [] };
      function createMediaEl(bucketKey, item, extraClass) {
        const cls = extraClass || 'lm-media';
        if (item.thumbSrc) {
          const img = document.createElement('img');
          img.className = cls + ' ' + (item.cropClass || '');
          img.src = item.thumbSrc;
          img.alt = item.title;
          img.loading = 'lazy';
          img.decoding = 'async';
          img.draggable = false;
          return img;
        }
        const spec = MASTER_SPECS[item.kind];
        const c = document.createElement('canvas');
        c.className = cls;
        c.width = spec.w;
        c.height = spec.h;
        const ctx = c.getContext('2d');
        canvasBuckets[bucketKey].push({ ctx, kind: item.kind, w: spec.w, h: spec.h });
        return c;
      }

      // =====================================================
      // PARADIGM 01: 3D ORBITAL GALLERY STAGE
      // =====================================================
      const wheelStage = byId('js-lab-wheel-stage');
      const wheelDial = byId('js-wheel-dial');
      const wheelCodeEl = byId('js-wheel-code');
      const wheelTitleEl = byId('js-wheel-title');
      const wheelDescEl = byId('js-wheel-desc');
      const wheelOpenEl = byId('js-wheel-open');
      const wheelCards = [];
      const wheelTicks = [];
      let wheelPos = 0;
      let wheelTarget = 0;
      let wheelActiveIdx = 0;
      let wheelDragging = false;
      let wheelDragStartX = 0;
      let wheelDragStartTarget = 0;
      let wheelDragMoved = 0;
      let wheelLastX = 0;
      let wheelVelX = 0;

      function modIndex(i, n) {
        return ((i % n) + n) % n;
      }

      function syncWheelReadout(idx) {
        wheelActiveIdx = modIndex(idx, LAB_ITEMS.length);
        const item = LAB_ITEMS[wheelActiveIdx];
        if (wheelCodeEl) wheelCodeEl.textContent = `${item.num} · ${item.scaleLabel}`;
        if (wheelTitleEl) wheelTitleEl.textContent = item.title;
        if (wheelDescEl) wheelDescEl.textContent = isZh() ? item.descZh : item.descEn;
        if (wheelOpenEl) wheelOpenEl.href = item.href;
        wheelTicks.forEach((tk, i) => {
          const on = i === wheelActiveIdx;
          tk.classList.toggle('is-active', on);
          tk.setAttribute('aria-selected', on ? 'true' : 'false');
        });
      }

      function dialWheelTo(targetIdx) {
        const n = LAB_ITEMS.length;
        const currMod = modIndex(Math.round(wheelTarget), n);
        let diff = targetIdx - currMod;
        if (diff > n / 2) diff -= n;
        if (diff < -n / 2) diff += n;
        wheelTarget = Math.round(wheelTarget) + diff;
      }

      if (wheelStage && wheelDial) {
        LAB_ITEMS.forEach((item, idx) => {
          const card = document.createElement('a');
          card.className = 'lm-chassis lab-wheel-card';
          card.href = item.href;
          card.draggable = false;
          const glass = document.createElement('div');
          glass.className = 'lm-chassis-glass';
          glass.appendChild(createMediaEl('wheel', item));
          const bar = document.createElement('div');
          bar.className = 'lm-chassis-bar';
          setChassisCaption(bar, item);
          card.appendChild(glass);
          card.appendChild(bar);
          card.addEventListener('click', e => {
            if (wheelDragMoved > 8) {
              e.preventDefault();
              return;
            }
            if (idx !== wheelActiveIdx) {
              e.preventDefault();
              dialWheelTo(idx);
            }
          });
          wheelStage.appendChild(card);
          wheelCards.push(card);

          const tick = document.createElement('button');
          tick.type = 'button';
          tick.className = 'lab-dial-tick';
          tick.setAttribute('role', 'tab');
          tick.innerHTML = `<span>${item.num}</span>`;
          tick.addEventListener('click', () => dialWheelTo(idx));
          wheelDial.appendChild(tick);
          wheelTicks.push(tick);
        });

        wheelStage.addEventListener('pointerdown', e => {
          wheelDragging = true;
          wheelDragStartX = e.clientX;
          wheelLastX = e.clientX;
          wheelDragStartTarget = wheelTarget;
          wheelDragMoved = 0;
          wheelVelX = 0;
          wheelStage.classList.add('is-dragging');
          if (wheelStage.setPointerCapture) {
            try { wheelStage.setPointerCapture(e.pointerId); } catch {}
          }
        });
        wheelStage.addEventListener('pointermove', e => {
          if (!wheelDragging) return;
          const dx = e.clientX - wheelDragStartX;
          wheelDragMoved = Math.max(wheelDragMoved, Math.abs(dx));
          wheelVelX = e.clientX - wheelLastX;
          wheelLastX = e.clientX;
          wheelTarget = wheelDragStartTarget - dx / Math.max(240, window.innerWidth * 0.24);
        });
        const endWheelDrag = () => {
          if (!wheelDragging) return;
          wheelDragging = false;
          wheelStage.classList.remove('is-dragging');
          const fling = Math.max(-1.6, Math.min(1.6, -wheelVelX * 0.032));
          wheelTarget = Math.round(wheelTarget + fling);
        };
        wheelStage.addEventListener('pointerup', endWheelDrag);
        wheelStage.addEventListener('pointercancel', endWheelDrag);
        syncWheelReadout(0);
      }

      function stepWheel(dt) {
        if (!wheelCards.length) return;
        const damp = Math.min(1, dt * (wheelDragging ? 14 : 7.5));
        wheelPos += (wheelTarget - wheelPos) * damp;

        const n = LAB_ITEMS.length;
        const nearest = modIndex(Math.round(wheelPos), n);
        if (nearest !== wheelActiveIdx) syncWheelReadout(nearest);

        const spread = Math.min(window.innerWidth * 0.29, 385);
        for (let i = 0; i < n; i++) {
          let d = (i - wheelPos) % n;
          if (d > n / 2) d -= n;
          if (d < -n / 2) d += n;

          const absD = Math.abs(d);
          const tx = d * spread;
          const tz = -absD * 180 - d * d * 28;
          const ry = -d * 23;
          const sc = Math.max(0.72, 1.04 - absD * 0.13);
          const op = Math.max(0, 1 - Math.max(0, absD - 0.15) * 0.36);
          const card = wheelCards[i];
          card.style.transform = `translate3d(${tx.toFixed(1)}px, 0, ${tz.toFixed(1)}px) rotateY(${ry.toFixed(2)}deg) scale(${sc.toFixed(3)})`;
          card.style.opacity = op.toFixed(3);
          card.style.zIndex = String(20 - Math.round(absD * 5));
          card.classList.toggle('is-center', absD < 0.35);
          card.style.pointerEvents = op > 0.18 ? 'auto' : 'none';
        }
      }

      // =====================================================
      // PARADIGM 02: INFINITE 2D FREE-ROAM SPATIAL CANVAS
      // =====================================================
      const canvasStage = byId('js-lab-canvas-stage');
      const canvasWorld = byId('js-lab-canvas-world');
      const canvasDots = byId('js-lab-canvas-dots');
      const canvasCoordsEl = byId('js-lab-canvas-coords');
      const WORLD_W = 1560;
      const WORLD_H = 980;
      const canvasNodes = [];
      let camX = 0, camY = 0;
      let camVx = -10, camVy = -4;
      let camScale = 1;
      let canvasDragging = false;
      let canvasLastX = 0, canvasLastY = 0;
      let canvasDragDist = 0;
      let canvasInteracted = false;

      if (canvasStage && canvasWorld) {
        const LAYOUT = [
          { item: LAB_ITEMS[0], x: -420, y: -210 },
          { item: LAB_ITEMS[3], x: 30,   y: -250 },
          { item: LAB_ITEMS[1], x: 390,  y: -170 },
          { item: LAB_ITEMS[4], x: -530, y: 155 },
          { item: LAB_ITEMS[2], x: -95,  y: 70 },
          { item: LAB_ITEMS[5], x: 345,  y: 225 },
          { plaque: true, k: '01—06 · ARCHIVE', v: 'Moving\nPictures.', x: -45, y: 365 },
          { plaque: true, k: 'DRAG · INFINITE', v: 'Films &\nSeries.', x: 650, y: 40 }
        ];

        LAYOUT.forEach(entry => {
          if (entry.plaque) {
            const div = document.createElement('div');
            div.className = 'lab-canvas-plaque';
            div.innerHTML = `<small>${entry.k}</small><strong>${entry.v.replace('\n', '<br />')}</strong>`;
            canvasWorld.appendChild(div);
            canvasNodes.push({ el: div, x: entry.x, y: entry.y, hw: 110, hh: 82 });
            return;
          }
          const item = entry.item;
          if (!item) return;
          const a = document.createElement('a');
          a.className = 'lm-chassis lab-canvas-node ' + (item.size === 'lg' ? 'is-lg' : 'is-sm');
          a.href = item.href;
          a.draggable = false;
          const glass = document.createElement('div');
          glass.className = 'lm-chassis-glass';
          glass.appendChild(createMediaEl('canvas', item));
          const bar = document.createElement('div');
          bar.className = 'lm-chassis-bar';
          setChassisCaption(bar, item);
          a.appendChild(glass);
          a.appendChild(bar);
          a.addEventListener('click', e => {
            if (canvasDragDist > 6) e.preventDefault();
          });
          canvasWorld.appendChild(a);
          canvasNodes.push({ el: a, x: entry.x, y: entry.y, hw: item.size === 'lg' ? 174 : 110, hh: 108 });
        });

        canvasStage.addEventListener('pointerdown', e => {
          canvasDragging = true;
          canvasInteracted = true;
          canvasLastX = e.clientX;
          canvasLastY = e.clientY;
          canvasDragDist = 0;
          camVx = 0;
          camVy = 0;
          canvasStage.classList.add('is-dragging');
          if (canvasStage.setPointerCapture) {
            try { canvasStage.setPointerCapture(e.pointerId); } catch {}
          }
        });
        canvasStage.addEventListener('pointermove', e => {
          if (!canvasDragging) return;
          const dx = e.clientX - canvasLastX;
          const dy = e.clientY - canvasLastY;
          canvasLastX = e.clientX;
          canvasLastY = e.clientY;
          canvasDragDist += Math.hypot(dx, dy);
          camX += dx;
          camY += dy;
          camVx = dx * 28;
          camVy = dy * 28;
        });
        const endCanvasDrag = () => {
          if (!canvasDragging) return;
          canvasDragging = false;
          canvasStage.classList.remove('is-dragging');
        };
        canvasStage.addEventListener('pointerup', endCanvasDrag);
        canvasStage.addEventListener('pointercancel', endCanvasDrag);
      }

      function wrapCoord(v, span) {
        const half = span * 0.5;
        let r = ((v + half) % span + span) % span - half;
        return r;
      }

      function stepCanvas(dt, reduced) {
        if (!canvasNodes.length) return;
        if (!canvasDragging) {
          if (!reduced) {
            if (!canvasInteracted) {
              camX += -9 * dt;
              camY += -3.5 * dt;
            } else {
              camX += camVx * dt;
              camY += camVy * dt;
              const decay = Math.pow(0.04, dt);
              camVx *= decay;
              camVy *= decay;
            }
          }
        }
        const targetScale = canvasDragging ? 0.962 : 1;
        camScale += (targetScale - camScale) * Math.min(1, dt * 10);
        if (canvasWorld) {
          canvasWorld.style.transform = `scale(${camScale.toFixed(4)})`;
        }
        if (canvasDots) {
          canvasDots.style.backgroundPosition = `${(camX % 28).toFixed(1)}px ${(camY % 28).toFixed(1)}px`;
        }
        for (let i = 0; i < canvasNodes.length; i++) {
          const n = canvasNodes[i];
          const wx = wrapCoord(n.x + camX, WORLD_W) - n.hw;
          const wy = wrapCoord(n.y + camY, WORLD_H) - n.hh;
          n.el.style.transform = `translate3d(${wx.toFixed(1)}px, ${wy.toFixed(1)}px, 0)`;
        }
        if (canvasCoordsEl) {
          const sx = Math.round(-camX);
          const sy = Math.round(-camY);
          const fmt = v => (v >= 0 ? '+' : '-') + String(Math.abs(v)).padStart(3, '0');
          canvasCoordsEl.textContent = `X ${fmt(sx)} · Y ${fmt(sy)}`;
        }
      }

      // =====================================================
      // PARADIGM 01: ARISTIDE BENOIST OPTICAL SLIT FILMSTRIP
      // Infinite 18-slice wrap + continuous C1 aperture parting +
      // velocity skew + counter-parallax + click-to-expand showcase
      // =====================================================
      const abWrap = byId('js-ab-wrap');
      const abViewport = byId('js-ab-viewport');
      const abTicks = byId('js-ab-ticks');
      const abCountEl = byId('js-ab-count');
      const abCursorEl = byId('js-ab-cursor');
      const abCodeEl = byId('js-ab-code');
      const abMediumEl = byId('js-ab-medium');
      const abYearEl = byId('js-ab-year');
      const abTitleEl = byId('js-ab-title');
      const abDescEl = byId('js-ab-desc');
      const abOpenEl = byId('js-ab-open');
      const abPrevBtn = byId('js-ab-prev');
      const abNextBtn = byId('js-ab-next');
      const abInspectBtn = byId('js-ab-inspect');

      const abExpandEl = byId('js-ab-expand');
      const abExpandSlidesHost = byId('js-ab-expand-slides');
      const abCloseBtn = byId('js-ab-close');
      const abExBarTitle = byId('js-ab-ex-bar-title');
      const abExBarMeta = byId('js-ab-ex-bar-meta');
      const abExKicker = byId('js-ab-ex-kicker');
      const abExTitle = byId('js-ab-ex-title');
      const abExDesc = byId('js-ab-ex-desc');
      const abExScale = byId('js-ab-ex-scale');
      const abExMedium = byId('js-ab-ex-medium');
      const abExYear = byId('js-ab-ex-year');
      const abExOpen = byId('js-ab-ex-open');
      const abExPrev = byId('js-ab-ex-prev');
      const abExNext = byId('js-ab-ex-next');

      const AB_TOTAL = LAB_ITEMS.length * 3; // 18 continuous vertical optical slits
      const abSlices = [];
      const abExpandSlides = [];
      let abPos = 0;
      let abTarget = 0;
      let abVel = 0;
      let abSmoothVel = 0;
      let abActiveItemIdx = 0;
      let abExpanded = false;
      let abDragging = false;
      let abDragStartX = 0;
      let abDragStartTarget = 0;
      let abDragLastX = 0;
      let abDragVelX = 0;
      let abDragMoved = 0;
      let abHoveredSlot = -1;
      let abCursorOn = false;
      let abCurX = 0, abCurY = 0;
      let abTarX = 0, abTarY = 0;
      let abTitleTimer = 0;

      function syncAristideReadout(itemIdx, animateSwap) {
        abActiveItemIdx = modIndex(itemIdx, LAB_ITEMS.length);
        const item = LAB_ITEMS[abActiveItemIdx];
        const zh = isZh();
        const totalStr = String(LAB_ITEMS.length).padStart(2, '0');
        if (abCountEl) abCountEl.innerHTML = `${item.num} <span>/ ${totalStr}</span>`;
        if (abCodeEl) abCodeEl.textContent = `${item.num} · ${item.scaleLabel}`;
        if (abMediumEl) abMediumEl.textContent = zh ? item.mediumZh : item.mediumEn;
        if (abYearEl) abYearEl.textContent = item.year;
        if (abDescEl) abDescEl.textContent = zh ? item.descZh : item.descEn;
        if (abOpenEl) abOpenEl.href = item.href;

        if (abTitleEl) {
          if (animateSwap && abTitleEl.textContent !== item.title) {
            abTitleEl.classList.add('is-swap');
            scope.stopDelay(abTitleTimer);
            abTitleTimer = scope.delay(() => {
              abTitleEl.textContent = item.title;
              abTitleEl.classList.remove('is-swap');
            }, 95);
          } else {
            abTitleEl.textContent = item.title;
          }
        }

        // Sync expanded showcase dossier
        abExpandSlides.forEach((s, k) => s.classList.toggle('is-active', k === abActiveItemIdx));
        if (abExBarTitle) abExBarTitle.textContent = item.title;
        if (abExBarMeta) abExBarMeta.textContent = `${item.num} · ${item.scaleLabel}`;
        if (abExKicker) abExKicker.textContent = `${item.num} / ${totalStr} · ${item.scaleLabel}`;
        if (abExTitle) abExTitle.textContent = item.title;
        if (abExDesc) abExDesc.textContent = zh ? item.descZh : item.descEn;
        if (abExScale) abExScale.textContent = item.scaleLabel;
        if (abExMedium) abExMedium.textContent = zh ? item.mediumZh : item.mediumEn;
        if (abExYear) abExYear.textContent = item.year;
        if (abExOpen) abExOpen.href = item.href;
      }

      function setAristideExpanded(open) {
        abExpanded = !!open;
        if (abWrap) abWrap.classList.toggle('is-expanded', abExpanded);
        if (abExpandEl) abExpandEl.setAttribute('aria-hidden', abExpanded ? 'false' : 'true');
        if (abExpanded) {
          abTarget = Math.round(abTarget);
          syncAristideReadout(modIndex(Math.round(abTarget), LAB_ITEMS.length), false);
        }
      }

      function stepAristideBy(delta) {
        abTarget = Math.round(abTarget) + delta;
        if (abExpanded) {
          syncAristideReadout(modIndex(Math.round(abTarget), LAB_ITEMS.length), false);
        }
      }

      if (abViewport && abExpandSlidesHost) {
        // Build 6 expanded showcase slides
        LAB_ITEMS.forEach((item, idx) => {
          const slide = document.createElement('div');
          slide.className = 'ab-expand-slide' + (idx === 0 ? ' is-active' : '');
          slide.appendChild(createMediaEl('aristideExpand', item, 'lm-media'));
          abExpandSlidesHost.appendChild(slide);
          abExpandSlides.push(slide);
        });

        // Build 18 infinite vertical slit slices
        for (let slot = 0; slot < AB_TOTAL; slot++) {
          const item = LAB_ITEMS[slot % LAB_ITEMS.length];
          const el = document.createElement('div');
          el.className = 'ab-slice';
          el.setAttribute('role', 'button');
          el.setAttribute('tabindex', '-1');
          el.setAttribute('aria-label', `${item.num} ${item.title}`);

          const mask = document.createElement('div');
          mask.className = 'ab-slice-mask';
          const media = createMediaEl('aristide', item, 'ab-slice-media');
          mask.appendChild(media);

          const edgeL = document.createElement('div');
          edgeL.className = 'ab-edge';
          const edgeR = document.createElement('div');
          edgeR.className = 'ab-edge';
          const idxLabel = document.createElement('span');
          idxLabel.className = 'ab-slice-idx';
          idxLabel.textContent = item.num;

          el.appendChild(mask);
          el.appendChild(edgeL);
          el.appendChild(edgeR);
          el.appendChild(idxLabel);

          el.addEventListener('pointerenter', () => { abHoveredSlot = slot; });
          el.addEventListener('pointerleave', () => {
            if (abHoveredSlot === slot) abHoveredSlot = -1;
          });
          el.addEventListener('click', () => {
            if (abDragMoved > 7) return;
            const currMod = modIndex(Math.round(abTarget), AB_TOTAL);
            let diff = slot - currMod;
            if (diff > AB_TOTAL / 2) diff -= AB_TOTAL;
            if (diff < -AB_TOTAL / 2) diff += AB_TOTAL;
            if (Math.abs(diff) === 0 && Math.abs(abPos - Math.round(abPos)) < 0.25) {
              setAristideExpanded(true);
            } else {
              abTarget = Math.round(abTarget) + diff;
            }
          });

          abViewport.appendChild(el);
          abSlices.push({
            slot,
            itemIdx: slot % LAB_ITEMS.length,
            el,
            mask,
            media,
            edgeL,
            edgeR,
            hoverAmt: 0,
            visW: 80
          });
        }

        // Pointer drag + velocity fling
        abViewport.addEventListener('pointerdown', e => {
          if (abExpanded) return;
          abDragging = true;
          abDragStartX = e.clientX;
          abDragLastX = e.clientX;
          abDragStartTarget = abTarget;
          abDragVelX = 0;
          abDragMoved = 0;
          abViewport.classList.add('is-dragging');
          if (abViewport.setPointerCapture) {
            try { abViewport.setPointerCapture(e.pointerId); } catch {}
          }
        });
        abViewport.addEventListener('pointermove', e => {
          const rect = abViewport.getBoundingClientRect();
          abTarX = e.clientX - rect.left + 16;
          abTarY = e.clientY - rect.top - 12;
          if (!abCursorOn) {
            abCurX = abTarX;
            abCurY = abTarY;
            abCursorOn = true;
            if (abCursorEl) abCursorEl.classList.add('is-on');
          }
          if (!abDragging) return;
          const dx = e.clientX - abDragStartX;
          abDragMoved = Math.max(abDragMoved, Math.abs(dx));
          abDragVelX = e.clientX - abDragLastX;
          abDragLastX = e.clientX;
          abTarget = abDragStartTarget - dx / Math.max(125, window.innerWidth * 0.11);
        });
        const endAbDrag = () => {
          if (!abDragging) return;
          abDragging = false;
          abViewport.classList.remove('is-dragging');
          const fling = Math.max(-2.6, Math.min(2.6, -abDragVelX * 0.055));
          abTarget = Math.round(abTarget + fling);
        };
        abViewport.addEventListener('pointerup', endAbDrag);
        abViewport.addEventListener('pointercancel', endAbDrag);
        abViewport.addEventListener('pointerleave', () => {
          abCursorOn = false;
          abHoveredSlot = -1;
          if (abCursorEl) abCursorEl.classList.remove('is-on');
        });

        // Non-intrusive horizontal trackpad / shift-wheel glide
        let abWheelSnapTimer = 0;
        abViewport.addEventListener('wheel', e => {
          if (abExpanded) return;
          const isHorizontal = Math.abs(e.deltaX) > Math.abs(e.deltaY) * 1.15;
          if (!isHorizontal && !e.shiftKey) return;
          e.preventDefault();
          const delta = isHorizontal ? e.deltaX : e.deltaY;
          abTarget += delta * 0.0052;
          scope.stopDelay(abWheelSnapTimer);
          abWheelSnapTimer = scope.delay(() => {
            if (!abDragging) abTarget = Math.round(abTarget);
          }, 140);
        }, { passive: false });

        // Keyboard navigation
        abViewport.addEventListener('keydown', e => {
          if (e.key === 'ArrowRight') { e.preventDefault(); stepAristideBy(1); }
          else if (e.key === 'ArrowLeft') { e.preventDefault(); stepAristideBy(-1); }
          else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setAristideExpanded(true); }
        });

        scope.listen(window, 'keydown', e => {
          if (currentScheme !== 'aristide') return;
          if (abExpanded) {
            if (e.key === 'Escape') { e.preventDefault(); setAristideExpanded(false); }
            else if (e.key === 'ArrowRight') { e.preventDefault(); stepAristideBy(1); }
            else if (e.key === 'ArrowLeft') { e.preventDefault(); stepAristideBy(-1); }
          }
        });

        if (abPrevBtn) abPrevBtn.addEventListener('click', () => stepAristideBy(-1));
        if (abNextBtn) abNextBtn.addEventListener('click', () => stepAristideBy(1));
        if (abExPrev) abExPrev.addEventListener('click', () => stepAristideBy(-1));
        if (abExNext) abExNext.addEventListener('click', () => stepAristideBy(1));
        if (abInspectBtn) abInspectBtn.addEventListener('click', () => setAristideExpanded(true));
        if (abCloseBtn) abCloseBtn.addEventListener('click', () => setAristideExpanded(false));
        if (abExpandEl) {
          abExpandEl.addEventListener('click', e => {
            if (e.target === abExpandEl) setAristideExpanded(false);
          });
        }

        syncAristideReadout(0, false);
      }

      function stepAristide(dt, reduced) {
        if (!abSlices.length) return;

        // Smooth inertial position follow
        const prevPos = abPos;
        const damp = Math.min(1, dt * (abDragging ? 15 : 8.2));
        abPos += (abTarget - abPos) * damp;
        abVel = (abPos - prevPos) / Math.max(0.008, dt);
        abSmoothVel += (abVel - abSmoothVel) * Math.min(1, dt * 11);

        // Sync live readout when centered prototype changes
        const nearestItem = modIndex(Math.round(abPos), LAB_ITEMS.length);
        if (nearestItem !== abActiveItemIdx) {
          syncAristideReadout(nearestItem, true);
        }

        // Sync top Vernier millimeter tick ruler
        if (abTicks) {
          const tickShift = (-abPos * 96) % 48;
          abTicks.style.backgroundPosition = `${tickShift.toFixed(1)}px 100%, ${(tickShift % 12).toFixed(1)}px 100%`;
        }

        // Floating precision crosshair tag
        if (abCursorEl && abCursorOn && !abExpanded) {
          const cd = Math.min(1, dt * 16);
          abCurX += (abTarX - abCurX) * cd;
          abCurY += (abTarY - abCurY) * cd;
          abCursorEl.style.transform = `translate3d(${abCurX.toFixed(1)}px, ${abCurY.toFixed(1)}px, 0)`;
          const zh = isZh();
          const centeredSlot = modIndex(Math.round(abPos), AB_TOTAL);
          if (abDragging) {
            abCursorEl.textContent = zh ? '+ 滑动中' : '+ GLIDE';
          } else if (abHoveredSlot === centeredSlot) {
            abCursorEl.textContent = zh ? '+ 展开细看' : '+ EXPAND';
          } else if (abHoveredSlot >= 0) {
            abCursorEl.textContent = zh ? '+ 居中聚焦' : '+ FOCUS';
          } else {
            abCursorEl.textContent = zh ? '+ 拖拽胶片' : '+ DRAG';
          }
        }

        // Responsive slit & open aperture geometry
        const isNarrow = window.innerWidth <= 960;
        const maxW = isNarrow ? 268 : 404;
        const slitW = isNarrow ? 48 : 78;
        const openW = isNarrow ? 264 : 398;
        const gap = isNarrow ? 10 : 14;
        const hoverDamp = Math.min(1, dt * 10);

        // 1. Compute instantaneous optical aperture width for all 18 slices
        const dVals = new Float32Array(AB_TOTAL);
        const focusVals = new Float32Array(AB_TOTAL);
        const widthVals = new Float32Array(AB_TOTAL);
        for (let i = 0; i < AB_TOTAL; i++) {
          let d = (i - abPos) % AB_TOTAL;
          if (d > AB_TOTAL / 2) d -= AB_TOTAL;
          if (d < -AB_TOTAL / 2) d += AB_TOTAL;
          dVals[i] = d;

          const focus = Math.exp(-(d * d) * 2.35);
          focusVals[i] = focus;

          const s = abSlices[i];
          const targetHover = (!abDragging && !abExpanded && abHoveredSlot === i) ? 1 : 0;
          s.hoverAmt += (targetHover - s.hoverAmt) * hoverDamp;
          const hoverBoost = s.hoverAmt * (isNarrow ? 18 : 34) * (1 - focus);
          const vw = slitW + (openW - slitW) * focus + hoverBoost;
          widthVals[i] = vw;
          s.visW = vw;
        }

        // 2. C1-continuous cumulative X placement anchored at floor(abPos) & ceil(abPos)
        const xPos = new Float32Array(AB_TOTAL);
        const baseFloor = Math.floor(abPos);
        const frac = abPos - baseFloor;
        const i0 = modIndex(baseFloor, AB_TOTAL);
        const i1 = modIndex(baseFloor + 1, AB_TOTAL);
        const step01 = (widthVals[i0] + widthVals[i1]) * 0.5 + gap;
        xPos[i0] = -frac * step01;
        xPos[i1] = (1 - frac) * step01;

        const rightCount = Math.floor(AB_TOTAL / 2) - 1;
        let prevIdx = i1;
        for (let k = 0; k < rightCount; k++) {
          const currIdx = modIndex(prevIdx + 1, AB_TOTAL);
          xPos[currIdx] = xPos[prevIdx] + (widthVals[prevIdx] + widthVals[currIdx]) * 0.5 + gap;
          prevIdx = currIdx;
        }
        const leftCount = AB_TOTAL - 2 - rightCount;
        prevIdx = i0;
        for (let k = 0; k < leftCount; k++) {
          const currIdx = modIndex(prevIdx - 1, AB_TOTAL);
          xPos[currIdx] = xPos[prevIdx] - (widthVals[prevIdx] + widthVals[currIdx]) * 0.5 - gap;
          prevIdx = currIdx;
        }

        // 3. Apply GPU compositor transforms, optical aperture clip, counter-parallax, monochrome bloom & velocity skew
        const skewDeg = reduced ? 0 : Math.max(-6.2, Math.min(6.2, -abSmoothVel * 1.48));
        const halfVp = window.innerWidth * 0.5 + 260;

        for (let i = 0; i < AB_TOTAL; i++) {
          const s = abSlices[i];
          const cx = xPos[i];
          const d = dVals[i];
          const absD = Math.abs(d);
          const focus = focusVals[i];
          const vw = widthVals[i];

          if (Math.abs(cx) > halfVp) {
            s.el.style.visibility = 'hidden';
            continue;
          }
          s.el.style.visibility = 'visible';

          const liftY = Math.min(11, absD * 1.9);
          s.el.style.transform = `translate3d(${cx.toFixed(1)}px, ${liftY.toFixed(1)}px, 0) skewX(${skewDeg.toFixed(2)}deg)`;
          s.el.style.zIndex = String(10 + Math.round(focus * 6));
          s.el.classList.toggle('is-focused', focus > 0.68);

          const clipInset = Math.max(0, (maxW - vw) * 0.5);
          s.mask.style.clipPath = `inset(0 ${clipInset.toFixed(1)}px 0 ${clipInset.toFixed(1)}px round 4px)`;

          const halfW = vw * 0.5;
          s.edgeL.style.transform = `translate3d(${(-halfW).toFixed(1)}px, 0, 0)`;
          s.edgeR.style.transform = `translate3d(${(halfW - 1).toFixed(1)}px, 0, 0)`;

          // Counter-parallax & silver-gelatin monochrome -> full color bloom
          const colorMix = Math.min(1, focus * 1.24 + s.hoverAmt * 0.58);
          const gray = 1 - colorMix;
          const contrast = 1.12 - colorMix * 0.09;
          const bright = 0.85 + colorMix * 0.17;
          const paraX = reduced ? 0 : Math.max(-68, Math.min(68, -d * 24));
          const mediaScale = 1.13 - focus * 0.08 + s.hoverAmt * 0.03;
          s.media.style.transform = `translate3d(${paraX.toFixed(1)}px, 0, 0) scale(${mediaScale.toFixed(3)})`;
          s.media.style.filter = `grayscale(${gray.toFixed(3)}) contrast(${contrast.toFixed(3)}) brightness(${bright.toFixed(3)})`;
        }
      }

      // =====================================================
      // PARADIGM 02: ELEVATED MACHINED-BEZEL TILTED RIBBON
      // =====================================================
      const bezHost = byId('js-lm-bezel');
      const bezelLanes = [];
      const BEZ_GAP = 14;

      function measureBezelLanes() {
        bezelLanes.forEach(lane => {
          const span = lane.seqA.offsetWidth;
          if (span > 20) {
            lane.loopLen = span + BEZ_GAP;
            while (lane.pos <= -lane.loopLen) lane.pos += lane.loopLen;
            while (lane.pos > 0) lane.pos -= lane.loopLen;
          }
        });
      }

      if (bezHost) {
        const ROW_A = [LAB_ITEMS[0], LAB_ITEMS[3], LAB_ITEMS[1], LAB_ITEMS[4], LAB_ITEMS[2], LAB_ITEMS[5]];
        const ROW_B = [LAB_ITEMS[4], LAB_ITEMS[2], LAB_ITEMS[5], LAB_ITEMS[0], LAB_ITEMS[3], LAB_ITEMS[1]];
        const ROW_C = [LAB_ITEMS[1], LAB_ITEMS[5], LAB_ITEMS[2], LAB_ITEMS[3], LAB_ITEMS[0], LAB_ITEMS[4]];
        [
          { speed: -30, seq: ROW_A },
          { speed: 24, seq: ROW_B },
          { speed: -27, seq: ROW_C }
        ].forEach(cfg => {
          const laneEl = document.createElement('div');
          laneEl.className = 'lm-lane';
          const trackEl = document.createElement('div');
          trackEl.className = 'lm-track';
          const seqA = document.createElement('div');
          seqA.className = 'lm-seq';
          const seqB = document.createElement('div');
          seqB.className = 'lm-seq';

          const makeCard = item => {
            const a = document.createElement('a');
            a.className = 'lm-chassis lm-bez-card ' + (item.size === 'lg' ? 'is-lg' : 'is-sm');
            a.href = item.href;
            const glass = document.createElement('div');
            glass.className = 'lm-chassis-glass';
            glass.appendChild(createMediaEl('bezel', item));
            const bar = document.createElement('div');
            bar.className = 'lm-chassis-bar';
            setChassisCaption(bar, item);
            a.appendChild(glass);
            a.appendChild(bar);
            return a;
          };

          cfg.seq.forEach(item => {
            if (!item) return;
            seqA.appendChild(makeCard(item));
            seqB.appendChild(makeCard(item));
          });

          trackEl.appendChild(seqA);
          trackEl.appendChild(seqB);
          laneEl.appendChild(trackEl);
          bezHost.appendChild(laneEl);

          const laneState = {
            laneEl,
            trackEl,
            seqA,
            baseSpeed: cfg.speed,
            vel: cfg.speed,
            pos: cfg.speed > 0 ? -420 : 0,
            loopLen: 0,
            hovered: false
          };
          laneEl.addEventListener('pointerenter', () => {
            laneState.hovered = true;
            laneEl.classList.add('is-lane-hover');
          });
          laneEl.addEventListener('pointerleave', () => {
            laneState.hovered = false;
            laneEl.classList.remove('is-lane-hover');
          });
          bezelLanes.push(laneState);
        });
      }

      function stepBezel(dt, reduced) {
        if (reduced) return;
        const damp = Math.min(1, dt * 6.5);
        for (let i = 0; i < bezelLanes.length; i++) {
          const lane = bezelLanes[i];
          if (lane.loopLen < 20) {
            const span = lane.seqA.offsetWidth;
            if (span > 20) lane.loopLen = span + BEZ_GAP;
          }
          if (lane.loopLen < 20) continue;
          const targetVel = lane.hovered ? lane.baseSpeed * 0.14 : lane.baseSpeed;
          lane.vel += (targetVel - lane.vel) * damp;
          lane.pos += lane.vel * dt;
          while (lane.pos <= -lane.loopLen) lane.pos += lane.loopLen;
          while (lane.pos > 0) lane.pos -= lane.loopLen;
          lane.trackEl.style.transform = `translate3d(${lane.pos.toFixed(2)}px, 0, 0)`;
        }
      }

      // Scheme Persistence & Switching
      const SCHEME_KEY = 'fo9c-lab-paradigm-v4';
      const VALID_SCHEMES = ['aristide', 'bezel', 'canvas', 'wheel'];
      const schemeBtns = Array.from(root.querySelectorAll('[data-lab-opt]'));
      let currentScheme = root.getAttribute('data-lab-scheme') || 'bezel';
      if (schemeBtns.length) {
        try {
          const saved = localStorage.getItem(SCHEME_KEY);
          if (VALID_SCHEMES.includes(saved)) currentScheme = saved;
        } catch {}
      }

      function applyScheme(mode) {
        currentScheme = VALID_SCHEMES.includes(mode) ? mode : 'aristide';
        if (currentScheme !== 'aristide' && abExpanded) setAristideExpanded(false);
        root.setAttribute('data-lab-scheme', currentScheme);
        schemeBtns.forEach(btn => {
          const on = btn.getAttribute('data-lab-opt') === currentScheme;
          btn.classList.toggle('is-active', on);
          btn.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        scope.frame(() => {
          if (currentScheme === 'bezel') measureBezelLanes();
        });
      }

      schemeBtns.forEach(btn => {
        btn.addEventListener('click', () => {
          const next = btn.getAttribute('data-lab-opt');
          if (!VALID_SCHEMES.includes(next)) return;
          try { localStorage.setItem(SCHEME_KEY, next); } catch {}
          applyScheme(next);
        });
      });

      let isVisible = false;
      if ('IntersectionObserver' in window) {
        const io = scope.observe(IntersectionObserver, entries => {
          entries.forEach(entry => { isVisible = entry.isIntersecting; });
        }, { rootMargin: '220px 0px' });
        io.observe(root);
      } else {
        isVisible = true;
      }

      scope.listen(window, 'resize', () => {
        if (currentScheme === 'bezel') measureBezelLanes();
      });
      scope.listen(window, 'fo9c:langchange', () => {
        syncAristideReadout(abActiveItemIdx, false);
        syncWheelReadout(wheelActiveIdx);
      });

      applyScheme(currentScheme);

      const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      const activeKinds = [...new Set(LAB_ITEMS.map(item => item.kind).filter(Boolean))];
      let lastNow = performance.now();

      (function tickSignatureLab(now) {
        const dt = Math.min(0.05, Math.max(0.001, (now - lastNow) * 0.001));
        lastNow = now;

        if (isVisible) {
          const tSec = reducedMotion ? 0.5 : now * 0.001;

          for (let i = 0; i < activeKinds.length; i++) {
            drawMaster(activeKinds[i], tSec);
          }
          const activeBucketKey = (currentScheme === 'aristide' && abExpanded) ? 'aristideExpand' : currentScheme;
          const bucket = canvasBuckets[activeBucketKey];
          if (bucket) {
            for (let i = 0; i < bucket.length; i++) {
              const tc = bucket[i];
              if (tc.ctx) tc.ctx.drawImage(masters[tc.kind].canvas, 0, 0, tc.w, tc.h);
            }
          }

          if (currentScheme === 'aristide') stepAristide(dt, reducedMotion);
          else if (currentScheme === 'bezel') stepBezel(dt, reducedMotion);
          else if (currentScheme === 'canvas') stepCanvas(dt, reducedMotion);
          else if (currentScheme === 'wheel') stepWheel(dt);
        }
        scope.frame(tickSignatureLab);
      })(performance.now());

  return scope.dispose;
}
