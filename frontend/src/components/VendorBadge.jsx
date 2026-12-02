import React from 'react';
import { motion } from 'framer-motion';
import { BadgeCheck, GraduationCap } from 'lucide-react';
import { cn } from '../lib/utils';

/**
 * Credential badge: Ved3dCreations is an authorized vendor of IIT Bombay.
 * Deliberately text-only (no institute logo/crest).
 */
export default function VendorBadge({ className }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 16, scale: 0.97 }}
      whileInView={{ opacity: 1, y: 0, scale: 1 }}
      viewport={{ once: true }}
      transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
      className={cn('relative mx-auto w-full max-w-xl overflow-hidden rounded-2xl p-[1.5px]', className)}
      data-testid="iitb-vendor-badge"
    >
      {/* Rotating gradient border. The outer span centres it; the inner one spins
          (the spin animation's transform would otherwise override the centring). */}
      <span aria-hidden className="absolute left-1/2 top-1/2 aspect-square w-[160%] -translate-x-1/2 -translate-y-1/2">
        <span
          className="block h-full w-full animate-[spin_6s_linear_infinite] motion-reduce:animate-none"
          style={{ background: 'conic-gradient(from 0deg, #8B5CF6, #EC4899, #F59E0B, #06B6D4, #8B5CF6)' }}
        />
      </span>
      <div className="hero-shine relative flex items-center gap-4 rounded-[calc(1rem-1px)] bg-background/95 px-5 py-4 text-left backdrop-blur-xl sm:gap-5 sm:px-6">
        <div className="relative shrink-0">
          <div className="absolute inset-0 rounded-full bg-primary/40 blur-lg" aria-hidden />
          <div className="relative flex h-12 w-12 items-center justify-center rounded-full bg-gradient-to-br from-primary to-secondary text-white shadow-lg sm:h-14 sm:w-14">
            <BadgeCheck className="h-6 w-6 sm:h-7 sm:w-7" />
          </div>
        </div>
        <div className="min-w-0">
          <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-widest text-primary">
            <GraduationCap className="h-3.5 w-3.5" />
            Institutional Vendor
          </p>
          <p className="mt-0.5 text-lg font-bold leading-snug text-foreground sm:text-xl">
            Authorized Vendor of <span className="animate-gradient-text whitespace-nowrap">IIT Bombay</span>
          </p>
          <p className="mt-1 text-sm text-muted-foreground">
            Ved3dCreations is an authorized vendor to the Indian Institute of Technology Bombay (IIT-B).
          </p>
        </div>
      </div>
    </motion.div>
  );
}
