// Original six lab experiments, fo9c/fo9c.me @ d2c06fd.
import { createExperiments, RENDERERS } from './experimentRenderers'

export function mountSandbox(scope) {
  const EXPERIMENTS = createExperiments();
  const elevation = document.getElementById('exp-06-elev-hint');
  EXPERIMENTS['exp-06'].onElevation = label => { if (elevation) elevation.textContent = label; };
      // =========================================================
      // ATTACH CANVAS INTERACTION HANDLERS (Shared Card & Modal)
      // =========================================================
      function bindCanvasEvents(canvas, getExpId) {
        canvas.addEventListener('mousemove', e => {
          const id = getExpId();
          const exp = EXPERIMENTS[id];
          if (!exp) return;
          const r = canvas.getBoundingClientRect();
          const nx = Math.max(0, Math.min(1, (e.clientX - r.left) / Math.max(1, r.width)));
          const ny = Math.max(0, Math.min(1, (e.clientY - r.top) / Math.max(1, r.height)));
          const st = exp.state;
          if (id === 'exp-01' || id === 'exp-06') {
            st.mx = nx; st.my = ny; st.inside = true;
          } else if (id === 'exp-02' || id === 'exp-05') {
            st.tx = nx; st.ty = ny; st.inside = true;
          } else if (id === 'exp-03' && st.dragging) {
            st.yaw += (e.clientX - st.lx) * 0.01;
            st.pitch = Math.max(-1.1, Math.min(1.1, st.pitch + (e.clientY - st.ly) * 0.01));
            st.lx = e.clientX;
            st.ly = e.clientY;
          }
        });

        canvas.addEventListener('mousedown', e => {
          const id = getExpId();
          const exp = EXPERIMENTS[id];
          if (!exp) return;
          const r = canvas.getBoundingClientRect();
          const nx = Math.max(0.06, Math.min(0.94, (e.clientX - r.left) / Math.max(1, r.width)));
          const ny = Math.max(0.12, Math.min(0.88, (e.clientY - r.top) / Math.max(1, r.height)));
          if (id === 'exp-03') {
            exp.state.dragging = true;
            exp.state.lx = e.clientX;
            exp.state.ly = e.clientY;
          } else if (id === 'exp-04') {
            exp.state.targetX = nx;
            exp.state.targetY = Math.max(0.15, Math.min(0.85, (e.clientY - r.top) / Math.max(1, r.height * 0.58)));
          }
        });

        canvas.addEventListener('mouseleave', () => {
          const id = getExpId();
          const exp = EXPERIMENTS[id];
          if (!exp) return;
          exp.state.inside = false;
        });
      }

      scope.listen(window, 'mouseup', () => {
        EXPERIMENTS['exp-03'].state.dragging = false;
      });

      Object.keys(EXPERIMENTS).forEach(id => {
        const c = document.getElementById(`canvas-${id}`);
        if (c) bindCanvasEvents(c, () => id);
      });

      // =========================================================
      // LIVE TAG FILTERING
      // =========================================================
      const tagPills = Array.from(document.querySelectorAll('.tag-pill'));
      const bentoGrid = document.getElementById('bento-grid');
      const expCards = Array.from(document.querySelectorAll('.exp-card'));
      const labStatus = document.getElementById('lab-filter-status');

      tagPills.forEach(pill => {
        pill.addEventListener('click', () => {
          const tag = pill.dataset.tag || 'all';
          tagPills.forEach(p => p.classList.toggle('is-active', p === pill));
          let visibleCount = 0;
          expCards.forEach(card => {
            const match = tag === 'all' || card.dataset.tag === tag;
            card.classList.toggle('is-hidden', !match);
            if (match) visibleCount++;
          });
          bentoGrid.classList.toggle('is-single-result', visibleCount === 1);
          if (labStatus) {
            labStatus.textContent = `${String(visibleCount).padStart(2, '0')} ACTIVE EXPERIMENTS // ${tag === 'all' ? 'REAL-TIME CANVAS2D' : tag.toUpperCase()}`;
          }
        });
      });

      // =========================================================
      // FULLSCREEN SANDBOX MODAL (#lab-modal)
      // =========================================================
      const modalBackdrop = document.getElementById('lab-modal');
      const modalCanvas = document.getElementById('modal-canvas');
      const modalEyebrow = document.getElementById('modal-exp-eyebrow');
      const modalTitle = document.getElementById('modal-exp-title');
      const modalCloseBtn = document.getElementById('modal-close-btn');
      const modalResetBtn = document.getElementById('modal-reset-btn');
      const sliderInputs = [0, 1, 2].map(i => document.getElementById(`slider-input-${i}`));
      const sliderLabels = [0, 1, 2].map(i => document.getElementById(`slider-label-${i}`));
      const sliderVals = [0, 1, 2].map(i => document.getElementById(`slider-val-${i}`));

      let activeModalId = null;

      if (modalCanvas) {
        bindCanvasEvents(modalCanvas, () => activeModalId);
      }

      function syncModalSliders(exp) {
        for (let i = 0; i < 3; i++) {
          sliderLabels[i].textContent = exp.labels[i];
          sliderInputs[i].value = exp.params[i].toFixed(2);
          sliderVals[i].textContent = exp.params[i].toFixed(2);
        }
      }

      function openLabModal(expId) {
        const exp = EXPERIMENTS[expId];
        if (!exp) return;
        activeModalId = expId;
        modalEyebrow.textContent = `${exp.code} // INTERACTIVE PARAMETER SANDBOX`;
        modalTitle.textContent = exp.title;
        syncModalSliders(exp);
        modalBackdrop.classList.add('is-open');
        modalBackdrop.setAttribute('aria-hidden', 'false');
      }

      function closeLabModal() {
        activeModalId = null;
        modalBackdrop.classList.remove('is-open');
        modalBackdrop.setAttribute('aria-hidden', 'true');
      }

      document.querySelectorAll('[data-tune]').forEach(btn => {
        btn.addEventListener('click', () => openLabModal(btn.getAttribute('data-tune')));
      });

      sliderInputs.forEach((input, idx) => {
        input.addEventListener('input', () => {
          if (!activeModalId) return;
          const val = parseFloat(input.value);
          EXPERIMENTS[activeModalId].params[idx] = val;
          sliderVals[idx].textContent = val.toFixed(2);
        });
      });

      modalResetBtn.addEventListener('click', () => {
        if (!activeModalId) return;
        const exp = EXPERIMENTS[activeModalId];
        exp.params = exp.defaults.slice();
        syncModalSliders(exp);
      });

      modalCloseBtn.addEventListener('click', closeLabModal);
      modalBackdrop.addEventListener('click', e => {
        if (e.target === modalBackdrop) closeLabModal();
      });
      scope.listen(window, 'keydown', e => {
        if (e.key === 'Escape' && modalBackdrop.classList.contains('is-open')) {
          closeLabModal();
        }
      });

      // =========================================================
      // UNIFIED 60FPS ANIMATION LOOP
      // =========================================================
      let lastTime = performance.now();
      let fpsSmooth = 60;
      let fpsTimer = 0;

      function tick(now) {
        const dt = Math.min(0.05, Math.max(0.001, (now - lastTime) * 0.001));
        lastTime = now;
        const t = now * 0.001;
        const dpr = Math.min(window.devicePixelRatio || 1, 1.5);

        fpsSmooth += ((1 / dt) - fpsSmooth) * 0.08;
        fpsTimer += dt;
        const updateFpsText = fpsTimer > 0.45;
        if (updateFpsText) fpsTimer = 0;

        const sandboxEl = document.getElementById('lab-sandbox');
        const sandboxInView = !sandboxEl || sandboxEl.getBoundingClientRect().top < window.innerHeight + 260;

        if (sandboxInView) {
          Object.keys(EXPERIMENTS).forEach(id => {
            const exp = EXPERIMENTS[id];
            const card = document.getElementById(id);
            const canvas = document.getElementById(`canvas-${id}`);
            if (!card || !canvas || card.classList.contains('is-hidden')) return;

            // Only render Bento canvas when modal isn't covering it or when it's not active modal
            const w = canvas.clientWidth || 360;
            const h = canvas.clientHeight || 310;
            const pw = Math.round(w * dpr), ph = Math.round(h * dpr);
            if (canvas.width !== pw || canvas.height !== ph) {
              canvas.width = pw;
              canvas.height = ph;
            }
            const ctx = canvas.getContext('2d');
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
            RENDERERS[id](ctx, w, h, t, dt, exp, false);

            if (updateFpsText) {
              const badge = document.querySelector(`[data-fps-for="${id}"]`);
              if (badge) badge.textContent = `${Math.min(120, Math.max(30, Math.round(fpsSmooth)))} FPS · INTERACTIVE`;
            }
          });
        }

        if (activeModalId && modalCanvas) {
          const mw = modalCanvas.clientWidth || 900;
          const mh = modalCanvas.clientHeight || 520;
          const mpw = Math.round(mw * dpr), mph = Math.round(mh * dpr);
          if (modalCanvas.width !== mpw || modalCanvas.height !== mph) {
            modalCanvas.width = mpw;
            modalCanvas.height = mph;
          }
          const mctx = modalCanvas.getContext('2d');
          mctx.setTransform(dpr, 0, 0, dpr, 0, 0);
          RENDERERS[activeModalId](mctx, mw, mh, t, dt, EXPERIMENTS[activeModalId], true);
        }

        scope.frame(tick);
      }
      scope.frame(tick);

}
