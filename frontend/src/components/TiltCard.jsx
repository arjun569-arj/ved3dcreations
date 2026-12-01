import React, { useRef } from 'react';
import { motion, useMotionValue, useSpring, useTransform, useMotionTemplate, useReducedMotion } from 'framer-motion';
import { cn } from '../lib/utils';

const canHover = () =>
  typeof window !== 'undefined' && window.matchMedia?.('(hover: hover) and (pointer: fine)').matches;

/**
 * Wraps children in a perspective container that tilts toward the cursor
 * and shows a soft moving glare. Disabled for touch devices and reduced motion.
 */
export default function TiltCard({
  children,
  className,
  innerClassName,
  maxTilt = 10,
  scale = 1.02,
  glare = true,
  ...rest
}) {
  const ref = useRef(null);
  const reduceMotion = useReducedMotion();
  const enabled = !reduceMotion && canHover();

  const px = useMotionValue(0.5);
  const py = useMotionValue(0.5);
  const spring = { stiffness: 220, damping: 20, mass: 0.6 };
  const rotateX = useSpring(useTransform(py, [0, 1], [maxTilt, -maxTilt]), spring);
  const rotateY = useSpring(useTransform(px, [0, 1], [-maxTilt, maxTilt]), spring);
  const s = useSpring(1, spring);
  const glareOpacity = useSpring(0, spring);
  const gx = useTransform(px, (v) => `${v * 100}%`);
  const gy = useTransform(py, (v) => `${v * 100}%`);
  const glareBg = useMotionTemplate`radial-gradient(circle at ${gx} ${gy}, rgba(255,255,255,0.28), transparent 55%)`;

  const handleMove = (e) => {
    if (!enabled || !ref.current) return;
    const rect = ref.current.getBoundingClientRect();
    px.set((e.clientX - rect.left) / rect.width);
    py.set((e.clientY - rect.top) / rect.height);
  };
  const handleEnter = () => {
    if (!enabled) return;
    s.set(scale);
    glareOpacity.set(1);
  };
  const handleLeave = () => {
    px.set(0.5);
    py.set(0.5);
    s.set(1);
    glareOpacity.set(0);
  };

  return (
    <div className={cn('[perspective:1000px]', className)} {...rest}>
      <motion.div
        ref={ref}
        onPointerMove={handleMove}
        onPointerEnter={handleEnter}
        onPointerLeave={handleLeave}
        style={enabled ? { rotateX, rotateY, scale: s, transformStyle: 'preserve-3d' } : undefined}
        className={cn('relative h-full will-change-transform', innerClassName)}
      >
        {children}
        {enabled && glare && (
          <motion.div
            aria-hidden
            className="pointer-events-none absolute inset-0 z-30 rounded-[inherit] mix-blend-overlay"
            style={{ background: glareBg, opacity: glareOpacity }}
          />
        )}
      </motion.div>
    </div>
  );
}
