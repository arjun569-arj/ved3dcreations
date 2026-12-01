import React, { useEffect, useRef } from 'react';
import { animate, useInView, useReducedMotion } from 'framer-motion';

/** Counts from 0 to `value` once visible. Renders `fallback` when value isn't a number. */
export default function CountUp({ value, suffix = '', duration = 1.6, fallback = '--' }) {
  const ref = useRef(null);
  const inView = useInView(ref, { once: true });
  const reduce = useReducedMotion();
  const valid = typeof value === 'number' && value > 0;

  useEffect(() => {
    if (!valid || !inView || !ref.current) return undefined;
    if (reduce) {
      ref.current.textContent = `${value}${suffix}`;
      return undefined;
    }
    const controls = animate(0, value, {
      duration,
      ease: [0.22, 1, 0.36, 1],
      onUpdate: (v) => {
        if (ref.current) ref.current.textContent = `${Math.round(v)}${suffix}`;
      },
    });
    return () => controls.stop();
  }, [valid, inView, value, suffix, duration, reduce]);

  return <span ref={ref}>{valid ? `0${suffix}` : fallback}</span>;
}
