import React from 'react';
import { cn } from '../../lib/utils';

/** Infinite scrolling band of items. Duplicates content so the loop is seamless. */
export default function Marquee({ items, reverse = false, className, speed = 32 }) {
  const row = (hidden) => (
    <div className="flex shrink-0 items-center gap-10 pr-10" aria-hidden={hidden || undefined}>
      {items.map((item, i) => (
        <span key={i} className="flex items-center gap-10 whitespace-nowrap">
          <span>{item}</span>
          <span className="text-primary">✦</span>
        </span>
      ))}
    </div>
  );
  return (
    <div className={cn('flex overflow-hidden select-none', className)}>
      <div
        className="flex marquee-track"
        style={{ animationDuration: `${speed}s`, animationDirection: reverse ? 'reverse' : 'normal' }}
      >
        {row(false)}
        {row(true)}
      </div>
    </div>
  );
}
