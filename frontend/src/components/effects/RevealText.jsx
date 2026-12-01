import React from 'react';
import { motion } from 'framer-motion';

const container = { hidden: {}, show: {} };
const word = {
  hidden: { y: '100%', rotateX: -80, opacity: 0 },
  show: (i) => ({
    y: '0%',
    rotateX: 0,
    opacity: 1,
    transition: { duration: 0.7, delay: i * 0.08, ease: [0.22, 1, 0.36, 1] },
  }),
};

/**
 * Heading text whose words flip up into place in 3D when scrolled into view.
 * Pass `segments` ([{ text, className }]) to style parts differently.
 * The in-view trigger lives on the outer element: the words start clipped,
 * so observing them directly would never fire.
 */
export default function RevealText({ text, segments, as = 'span', className, delay = 0, ...rest }) {
  const Tag = motion[as] || motion.span;
  const parts = segments || [{ text }];
  const words = parts.flatMap(({ text: t, className: c }) =>
    t.split(' ').filter(Boolean).map((w) => ({ w, c }))
  );
  return (
    <Tag
      {...rest}
      className={className}
      aria-label={words.map((x) => x.w).join(' ')}
      variants={container}
      initial="hidden"
      whileInView="show"
      viewport={{ once: true, amount: 0.5 }}
    >
      {words.map(({ w, c }, i) => (
        <span key={i} aria-hidden className="inline-block overflow-hidden align-bottom pb-[0.12em] -mb-[0.12em] [perspective:600px]">
          <motion.span className={`inline-block origin-bottom ${c || ''}`} variants={word} custom={i + delay / 0.08}>
            {w}
          </motion.span>
          {i < words.length - 1 && ' '}
        </span>
      ))}
    </Tag>
  );
}
