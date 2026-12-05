// Ported from fo9c/fo9c.me @ d2c06fd. DOM effects are disposed on Vue route changes.
import { effectScope } from './effectScope'
export function mountTypeWall(root) {
  const scope = effectScope();
  const MONOLOGUE_WALL_TEXT = ('LIGHT TRAVELS THROUGH THE PROJECTOR. THE IMAGE FORMS ON THE SCREEN. FRAME BY FRAME, THE SEQUENCE BECOMES A STORY. FROM THE FIRST CUT TO THE LAST CREDIT, THIS IS THE STREAMFLEX MOVING IMAGE ARCHIVE. ').repeat(5);
    // Bottom-anchored dark-room transition Easter egg — one continuous flush-justified paragraph + cursor spotlight
    try {
      root.querySelectorAll('.ambient-type-wall').forEach(el => {
        if (el.dataset.wallMounted === '1') return;
        el.dataset.wallMounted = '1';

        function buildLayer(cls, hidden) {
          const layer = document.createElement('div');
          layer.className = cls;
          if (hidden) layer.setAttribute('aria-hidden', 'true');
          const inner = document.createElement('div');
          inner.className = 'ambient-wall-inner';

          const body = document.createElement('div');
          body.className = 'ambient-wall-body';
          body.textContent = MONOLOGUE_WALL_TEXT;

          inner.appendChild(body);
          layer.appendChild(inner);
          return layer;
        }

        el.textContent = '';
        const base = buildLayer('ambient-wall-base', false);
        const lit = buildLayer('ambient-wall-lit', true);
        el.appendChild(base);
        el.appendChild(lit);

        // 2D adaptive typographic fit (font-size + letter-spacing) so that at EVERY screen width
        // (mobile, laptop, desktop, ultrawide) the final line naturally fills ~93%-99% of the width:
        // zero stretched word-spacing rivers, zero orphan wrap, flush bottom-right ending.
        const baseBody = base.querySelector('.ambient-wall-body');
        const litBody = lit.querySelector('.ambient-wall-body');
        let fitRaf = 0;

        function measureLastLineRatio(range, boxW) {
          range.selectNodeContents(baseBody.firstChild);
          const raw = Array.from(range.getClientRects()).filter(r => r.width > 0.5 && r.height > 1);
          if (!raw.length) return 0;
          // Group sub-rects by visual line top coordinate so kerning/ligature splits stay accurate
          let lastTop = raw[0].top;
          let lineLeft = raw[0].left;
          let lineRight = raw[0].right;
          for (let i = 1; i < raw.length; i++) {
            const r = raw[i];
            if (Math.abs(r.top - lastTop) > 4) {
              lastTop = r.top;
              lineLeft = r.left;
              lineRight = r.right;
            } else {
              if (r.left < lineLeft) lineLeft = r.left;
              if (r.right > lineRight) lineRight = r.right;
            }
          }
          return Math.min(1, Math.max(0, (lineRight - lineLeft) / boxW));
        }

        function fitWallLastLine() {
          if (!baseBody || !baseBody.firstChild || typeof document.createRange !== 'function') return;
          const boxW = baseBody.getBoundingClientRect().width;
          if (boxW < 240) return;

          const idealFs = boxW >= 1260 ? 11.4 : 10.6;
          const range = document.createRange();
          baseBody.style.textAlign = 'left';
          baseBody.style.textAlignLast = 'left';

          let bestFs = idealFs;
          let bestSp = 0.05;
          let bestRatio = 0;
          let bestScore = -999;

          function evalCandidate(fs, sp) {
            baseBody.style.fontSize = `${fs.toFixed(2)}px`;
            baseBody.style.letterSpacing = `${sp.toFixed(3)}em`;
            const ratio = measureLastLineRatio(range, boxW);
            // Strongly reward natural last-line fill in [0.90, 0.995] to eliminate rivers completely
            let score;
            if (ratio >= 0.90 && ratio <= 0.996) {
              score = 10 + (1 - Math.abs(ratio - 0.965) * 4);
            } else if (ratio >= 0.84) {
              score = 6 + ratio;
            } else {
              score = ratio;
            }
            score -= Math.abs(fs - idealFs) * 0.14 + Math.abs(sp - 0.05) * 4.5;
            if (score > bestScore) {
              bestScore = score;
              bestFs = fs;
              bestSp = sp;
              bestRatio = ratio;
            }
            return ratio;
          }

          // Pass 1: coarse sweep across responsive font-size [9.6px .. 13.6px]
          for (let fs = 9.6; fs <= 13.61; fs += 0.2) {
            evalCandidate(fs, 0.05);
          }

          // Pass 2: fine polish around winning font-size with subtle tracking [0.032em .. 0.068em]
          const seedFs = bestFs;
          const fsOffsets = [-0.15, -0.08, 0, 0.08, 0.15];
          const spList = [0.05, 0.046, 0.054, 0.042, 0.058, 0.038, 0.062, 0.034, 0.066];
          for (let i = 0; i < fsOffsets.length; i++) {
            const fs = Math.max(9.5, Math.min(13.8, seedFs + fsOffsets[i]));
            for (let j = 0; j < spList.length; j++) {
              const r = evalCandidate(fs, spList[j]);
              if (r >= 0.945 && r <= 0.992 && Math.abs(spList[j] - 0.05) <= 0.008) break;
            }
          }

          const finalFs = `${bestFs.toFixed(2)}px`;
          const finalSp = `${bestSp.toFixed(3)}em`;
          const finalAlignLast = bestRatio >= 0.86 ? 'justify' : 'right';

          baseBody.style.textAlign = '';
          baseBody.style.textAlignLast = finalAlignLast;
          baseBody.style.fontSize = finalFs;
          baseBody.style.letterSpacing = finalSp;

          if (litBody) {
            litBody.style.textAlignLast = finalAlignLast;
            litBody.style.fontSize = finalFs;
            litBody.style.letterSpacing = finalSp;
          }
        }

        function scheduleWallFit() {
          if (fitRaf) scope.stopFrame(fitRaf);
          fitRaf = scope.frame(() => {
            fitRaf = 0;
            try { fitWallLastLine(); } catch {}
          });
        }

        try {
          fitWallLastLine();
          if (document.fonts && document.fonts.ready) {
            document.fonts.ready.then(scheduleWallFit);
          }
          if (typeof ResizeObserver === 'function') {
            const wallRo = scope.observe(ResizeObserver, scheduleWallFit);
            wallRo.observe(el);
          }
          scope.listen(window, 'resize', scheduleWallFit, { passive: true });
        } catch {}

        const host = el.parentElement;
        if (host) {
          host.addEventListener('pointermove', e => {
            const r = el.getBoundingClientRect();
            const x = e.clientX - r.left;
            const y = e.clientY - r.top;
            if (y >= -40 && y <= r.height + 100) {
              lit.style.setProperty('--wx', `${x.toFixed(1)}px`);
              lit.style.setProperty('--wy', `${y.toFixed(1)}px`);
              el.classList.add('is-lit');
            } else {
              el.classList.remove('is-lit');
            }
          }, { passive: true });

          host.addEventListener('pointerleave', () => {
            el.classList.remove('is-lit');
          });
        }
      });
    } catch (err) {
      console.error('fo9c ambient wall mount failed:', err);
    }

return scope.dispose;
}
