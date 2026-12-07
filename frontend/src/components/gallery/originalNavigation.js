// Ported from fo9c/fo9c.me @ d2c06fd. DOM effects are disposed on Vue route changes.
import { effectScope } from './effectScope'
export function mountNavigation(header, mode) {
 const scope = effectScope();
    const hShellEl = header.querySelector('.h-shell');
    const barLineEl = header.querySelector('.h-bar-line');
    const pillRingEl = header.querySelector('.h-pill-ring');
    const pillShadowEl = header.querySelector('.h-pill-shadow');
    const centerSlotEl = header.querySelector('.header-center-slot');
    const tickerEl = header.querySelector('#h-ticker');
    const links = header.querySelector('#h-links');
    const brandEl = header.querySelector('.nav-brand');
    const rightEl = header.querySelector('.nav-right');

    const hdrGeom = { insetX: 400, shiftL: 280, shiftR: -280, shiftC: 0, clipL: 280, clipR: 280 };
    let headerP = mode === 'pill' ? 1 : 0;
    let headerVel = 0;
    let headerTargetP = headerP;
    let headerAnimId = 0;
    let headerLastT = 0;

    function applyHeaderFrame(p) {
      const c = Math.max(0, Math.min(1, p));
      const topI = 16 * c;
      const sideI = hdrGeom.insetX * c;
      const botI = 26 * (1 - c);
      const rad = Math.max(0.01, 23 * c);
      const yShift = 21 * c;

      hShellEl.style.clipPath = `inset(${topI.toFixed(2)}px ${sideI.toFixed(2)}px ${botI.toFixed(2)}px ${sideI.toFixed(2)}px round ${rad.toFixed(2)}px)`;
      brandEl.style.transform = `translate3d(${(hdrGeom.shiftL * c).toFixed(2)}px, ${yShift.toFixed(2)}px, 0)`;
      centerSlotEl.style.transform = `translate3d(${(hdrGeom.shiftC * c).toFixed(2)}px, ${yShift.toFixed(2)}px, 0)`;
      rightEl.style.transform = `translate3d(${(hdrGeom.shiftR * c).toFixed(2)}px, ${yShift.toFixed(2)}px, 0)`;

      if (tickerEl) {
        const tickerAlpha = Math.max(0, 1 - c * 3.2);
        tickerEl.style.opacity = tickerAlpha.toFixed(3);
        tickerEl.style.transform = `translate3d(0, ${(-6 * Math.min(1, c * 2.2)).toFixed(2)}px, 0)`;
        tickerEl.style.clipPath = `inset(0px ${(hdrGeom.clipR * c).toFixed(1)}px 0px ${(hdrGeom.clipL * c).toFixed(1)}px)`;
      }

      const linksAlpha = Math.max(0, Math.min(1, (c - 0.30) / 0.58));
      links.style.opacity = linksAlpha.toFixed(3);
      links.style.transform = `translate3d(0, ${((1 - linksAlpha) * 6).toFixed(2)}px, 0)`;
      links.style.pointerEvents = c > 0.65 ? 'auto' : 'none';
      links.inert = c <= 0.65 || window.innerWidth <= 680;

      barLineEl.style.opacity = Math.max(0, 1 - c * 2.8).toFixed(3);
      const settleAlpha = Math.max(0, Math.min(1, (c - 0.78) / 0.22));
      pillRingEl.style.opacity = settleAlpha.toFixed(3);
      pillShadowEl.style.opacity = settleAlpha.toFixed(3);
    }

    function stepHeaderMorph(now) {
      const dt = Math.min(0.032, Math.max(0.001, (now - headerLastT) * 0.001));
      headerLastT = now;
      const omega = 15.5;
      headerVel += ((headerTargetP - headerP) * (omega * omega) - 2.0 * omega * headerVel) * dt;
      headerP += headerVel * dt;

      if (Math.abs(headerTargetP - headerP) < 0.0008 && Math.abs(headerVel) < 0.005) {
        headerP = headerTargetP;
        headerVel = 0;
        applyHeaderFrame(headerP);
        headerAnimId = 0;
        return;
      }
      applyHeaderFrame(headerP);
      headerAnimId = scope.frame(stepHeaderMorph);
    }

    function measureHeaderPill() {
      const vwWin = window.innerWidth;
      const brandW = brandEl.offsetWidth;
      const linksW = vwWin <= 680
        ? 0
        : Math.max(
            links.scrollWidth || 0,
            links.offsetWidth || 0,
            Array.from(links.children).reduce((s, el) => s + el.offsetWidth, 0) + Math.max(0, links.children.length - 1) * 16
          );
      const rightW = rightEl.offsetWidth;
      const pillW = Math.min(Math.ceil(brandW + linksW + rightW + 88), Math.floor(vwWin * 0.96));
      const insetX = Math.max(12, (vwWin - pillW) * 0.5);
      const barPad = vwWin <= 680 ? 16 : 28;
      const shiftL = Math.max(0, (insetX + 18) - barPad);
      const shiftR = Math.min(0, (vwWin - insetX - 14) - (vwWin - barPad));
      const pillLinksCenter = ((insetX + 18 + brandW) + (vwWin - insetX - 14 - rightW)) * 0.5;
      const barSlotCenter = ((28 + brandW + 24) + (vwWin - 28 - rightW - 24)) * 0.5;
      const shiftC = pillLinksCenter - barSlotCenter;

      hdrGeom.insetX = insetX;
      hdrGeom.shiftL = shiftL;
      hdrGeom.shiftR = shiftR;
      hdrGeom.shiftC = shiftC;
      hdrGeom.clipL = Math.max(0, shiftL - shiftC);
      hdrGeom.clipR = Math.max(0, -shiftR + shiftC);

      header.style.setProperty('--pill-w', `${pillW}px`);
      header.style.setProperty('--pill-inset-x', `${insetX.toFixed(1)}px`);
      applyHeaderFrame(headerP);
    }

    function updateHeaderState(immediate) {
      const m = mode === 'pill' ? 1 : (window.scrollY > 150 ? 1 : 0);
      if (immediate === true) {
        headerTargetP = m;
        headerP = m;
        headerVel = 0;
        header.classList.toggle('is-pill', m === 1);
        applyHeaderFrame(headerP);
        return;
      }
      if (m !== headerTargetP) {
        headerTargetP = m;
        header.classList.toggle('is-pill', m === 1);
        if (!headerAnimId) {
          headerLastT = performance.now();
          headerAnimId = scope.frame(stepHeaderMorph);
        }
      }
    }

    measureHeaderPill();
    updateHeaderState(true);
    document.fonts?.ready?.then(() => { if (!scope.signal.aborted) measureHeaderPill(); });
    scope.listen(window, 'resize', measureHeaderPill);
    if (typeof ResizeObserver !== 'undefined') {
      const ro = new ResizeObserver(() => {
        if (!scope.signal.aborted) measureHeaderPill();
      });
      ro.observe(brandEl);
      ro.observe(links);
      ro.observe(rightEl);
      scope.signal.addEventListener('abort', () => ro.disconnect(), { once: true });
    }
    if (mode === 'morph') {
      scope.listen(window, 'scroll', updateHeaderState, { passive: true });
    }

  return scope.dispose;
}
