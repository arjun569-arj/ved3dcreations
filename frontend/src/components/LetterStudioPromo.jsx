import React, { useEffect, useState } from 'react';
import { motion, AnimatePresence, useReducedMotion } from 'framer-motion';
import { ArrowRight, Palette, Type, Weight, Wand2 } from 'lucide-react';
import { Button } from './ui/button';
import TiltCard from './TiltCard';
import Magnetic from './effects/Magnetic';
import { LETTER_STUDIO_URL } from '../lib/cartItems';
import { useApp } from '../context/AppContext';

const LETTERS = ['A', 'V', 'R', 'M', 'S'];
const COLORS = ['#8B5CF6', '#EC4899', '#06B6D4', '#F59E0B', '#10B981'];

// Stacked shadows read as an extruded, layer-by-layer printed letter.
const extrude = (color) =>
  Array.from({ length: 14 }, (_, i) => `${i + 1}px ${i + 1}px 0 color-mix(in srgb, ${color} ${78 - i * 3}%, black)`).join(', ') +
  `, 18px 22px 30px rgba(0,0,0,0.45)`;

const FEATURES = [
  { icon: Type, text: 'Pick a letter and add a name' },
  { icon: Palette, text: 'Choose themes, badges and colours' },
  { icon: Weight, text: 'Priced by weight: ₹2.5 per gram' },
];

export default function LetterStudioPromo() {
  const { user } = useApp();
  const reduceMotion = useReducedMotion();
  const [index, setIndex] = useState(0);

  useEffect(() => {
    if (reduceMotion) return undefined;
    const id = setInterval(() => setIndex((i) => (i + 1) % LETTERS.length), 2400);
    return () => clearInterval(id);
  }, [reduceMotion]);

  const color = COLORS[index];

  return (
    <section className="px-6 md:px-12 py-16" data-testid="letter-studio-promo">
      <motion.div
        initial={{ opacity: 0, y: 40 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true, amount: 0.3 }}
        transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
        className="max-w-7xl mx-auto"
      >
        <TiltCard maxTilt={4} innerClassName="rounded-[2rem]">
          <div className="spotlight relative overflow-hidden rounded-[2rem] border border-white/10 bg-gradient-to-br from-primary/25 via-secondary/15 to-accent/20 p-8 md:p-12">
            <div className="absolute -top-24 -right-24 h-72 w-72 rounded-full bg-secondary/30 blur-[90px]" aria-hidden />
            <div className="absolute -bottom-24 -left-24 h-72 w-72 rounded-full bg-accent/25 blur-[90px]" aria-hidden />
            <div className="absolute inset-0 bg-dot-pattern opacity-40" aria-hidden />

            <div className="relative grid items-center gap-10 md:grid-cols-[1fr_auto]">
              <div className="space-y-6">
                <span className="inline-flex items-center gap-2 rounded-full border border-primary/30 bg-background/60 px-3 py-1 text-xs font-bold uppercase tracking-widest text-primary backdrop-blur">
                  <Wand2 className="h-3.5 w-3.5" /> New · Letter Studio
                </span>
                <h2 className="text-4xl md:text-5xl font-bold tracking-tight">
                  Design your own <span className="animate-gradient-text">3D letter</span>
                </h2>
                <p className="max-w-xl text-base md:text-lg text-muted-foreground">
                  Create a personalised standing letter in our studio, see it in 3D, and order it printed. The price is worked out
                  from the weight of your design.
                </p>
                <ul className="grid gap-3 sm:grid-cols-3">
                  {FEATURES.map(({ icon: Icon, text }) => (
                    <li key={text} className="flex items-center gap-2.5 rounded-2xl border border-white/10 bg-background/50 px-3 py-2.5 text-sm backdrop-blur">
                      <Icon className="h-4 w-4 shrink-0 text-primary" />
                      {text}
                    </li>
                  ))}
                </ul>
                <div className="flex flex-col items-start gap-3 sm:flex-row sm:items-center">
                  <Magnetic>
                    <Button
                      asChild
                      className="rounded-full bg-primary px-8 py-6 text-lg text-white shadow-[0_0_30px_rgba(139,92,246,0.45)] hover:bg-primary/90 hover:shadow-[0_0_40px_rgba(139,92,246,0.6)]"
                    >
                      <a href={LETTER_STUDIO_URL} data-testid="open-letter-studio">
                        Open Letter Studio <ArrowRight className="ml-2 h-5 w-5" />
                      </a>
                    </Button>
                  </Magnetic>
                  {!user && <span className="text-sm text-muted-foreground">Free account needed — you'll be asked to log in.</span>}
                </div>
              </div>

              <a
                href={LETTER_STUDIO_URL}
                aria-label="Open Letter Studio"
                className="relative mx-auto flex h-56 w-56 items-center justify-center md:h-72 md:w-72 [perspective:900px]"
              >
                <div className="absolute inset-6 rounded-full blur-3xl transition-colors duration-700" style={{ backgroundColor: `${color}55` }} aria-hidden />
                <AnimatePresence mode="wait">
                  <motion.span
                    key={LETTERS[index]}
                    initial={{ rotateY: -90, opacity: 0, y: 20 }}
                    animate={{ rotateY: 0, opacity: 1, y: 0 }}
                    exit={{ rotateY: 90, opacity: 0, y: -20 }}
                    transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
                    className="relative select-none font-black leading-none text-[10rem] md:text-[13rem]"
                    style={{ color, textShadow: extrude(color), fontFamily: 'Outfit, sans-serif' }}
                  >
                    {LETTERS[index]}
                  </motion.span>
                </AnimatePresence>
                <div className="absolute bottom-2 h-4 w-40 rounded-[50%] bg-black/30 blur-md" aria-hidden />
              </a>
            </div>
          </div>
        </TiltCard>
      </motion.div>
    </section>
  );
}
