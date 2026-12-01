import { useEffect } from 'react';

/**
 * One global pointer listener that feeds cursor coordinates to the nearest
 * `.spotlight` element, which draws a glow at that spot via CSS variables.
 */
export default function useSpotlight() {
  useEffect(() => {
    if (!window.matchMedia?.('(hover: hover)').matches) return undefined;
    let frame = 0;
    const onMove = (e) => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const el = e.target instanceof Element ? e.target.closest('.spotlight') : null;
        if (!el) return;
        const r = el.getBoundingClientRect();
        el.style.setProperty('--mx', `${e.clientX - r.left}px`);
        el.style.setProperty('--my', `${e.clientY - r.top}px`);
      });
    };
    window.addEventListener('pointermove', onMove, { passive: true });
    return () => {
      window.removeEventListener('pointermove', onMove);
      cancelAnimationFrame(frame);
    };
  }, []);
}
