import React from 'react';
import { motion } from 'framer-motion';
import { ArrowRight, Wand2, Palette, ShoppingBag, Truck, Gift, Sparkles } from 'lucide-react';
import { Button } from '../components/ui/button';
import SEO from '../components/SEO';
import TiltCard from '../components/TiltCard';
import Magnetic from '../components/effects/Magnetic';
import RevealText from '../components/effects/RevealText';
import { LETTER_STUDIO_URL } from '../lib/cartItems';
import { deliveryWindow } from '../lib/delivery';
import { trackEvent } from '../lib/analytics';

const PAGE_URL = 'https://www.ved3dcreations.com/letter-studio';

const GALLERY = [
  { src: '/letter-studio/a-space.jpg', name: 'Aarav', theme: 'Space' },
  { src: '/letter-studio/d-unicorn.jpg', name: 'Diya', theme: 'Unicorn' },
  { src: '/letter-studio/k-web.jpg', name: 'Kabir', theme: 'Web' },
  { src: '/letter-studio/m-pastel.jpg', name: 'Meera', theme: 'Pastel' },
  { src: '/letter-studio/r-ck2.jpg', name: 'Rohan', theme: 'Cricket: blue & gold' },
  { src: '/letter-studio/s-night.jpg', name: 'Sara', theme: 'Night city' },
];

// Measured in the studio for letter "A" with the name "Riya", no theme.
const SIZES = [
  { size: 'S', cm: 10, price: 90 },
  { size: 'M', cm: 15, price: 201 },
  { size: 'L', cm: 20, price: 357 },
  { size: 'XL', cm: 25, price: 557 },
];

const STEPS = [
  { icon: Wand2, title: 'Design it', text: 'Pick a letter, type a name, and choose from 35+ themes, fonts and colours. See it live in 3D.' },
  { icon: ShoppingBag, title: 'Order it', text: 'The price is worked out from the weight of your design. Add a gift message and pay online or cash on delivery.' },
  { icon: Truck, title: 'We print & deliver', text: 'We 3D print it in multiple colours, finish it by hand and ship it anywhere in India.' },
];

const FAQ = [
  ['How is the price worked out?', 'By weight: ₹2.5 per gram of printed filament. Bigger letters and longer names use more material. You see the exact price in the studio before you order.'],
  ['When will it arrive?', `Each letter is printed to order. We dispatch in about 3 working days, then delivery takes 3–6 days. Order today for delivery around ${deliveryWindow(3)}.`],
  ['What is it made of?', 'Strong PLA plastic, printed in layers in the colours you choose and finished by hand.'],
  ['Can I add a gift message?', 'Yes. Add a note when you order and we will include it, or tell us about gift wrapping and delivery dates.'],
  ['Can I see it before ordering?', 'Yes. The studio shows a live 3D preview you can rotate, and you can download a picture to share with family on WhatsApp.'],
];

const fade = { initial: { opacity: 0, y: 30 }, whileInView: { opacity: 1, y: 0 }, viewport: { once: true, amount: 0.2 }, transition: { duration: 0.6 } };

export default function LetterStudio() {
  const open = (source) => trackEvent('open_letter_studio', { source });
  return (
    <div className="min-h-screen pt-28 md:pt-32 pb-20" data-testid="letter-studio-page">
      <SEO
        title="Personalised 3D Name Letters — Custom Initial Gifts"
        description="Design a personalised 3D printed name letter online: pick a letter, add a name, choose a theme. Priced by weight from about ₹90, printed and delivered across India."
        keywords="personalised name letter, custom initial gift, 3D printed name stand, name gift India, kids room decor letter"
        image="https://www.ved3dcreations.com/letter-studio/d-unicorn.jpg"
        url={PAGE_URL}
        jsonLd={{
          '@context': 'https://schema.org',
          '@type': 'FAQPage',
          mainEntity: FAQ.map(([q, a]) => ({ '@type': 'Question', name: q, acceptedAnswer: { '@type': 'Answer', text: a } })),
        }}
      />

      {/* Hero */}
      <section className="px-6 md:px-12">
        <div className="max-w-7xl mx-auto grid lg:grid-cols-2 gap-12 items-center">
          <motion.div initial={{ opacity: 0, x: -40 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.7 }} className="space-y-6">
            <span className="inline-flex items-center gap-2 rounded-full border border-primary/30 bg-primary/10 px-3 py-1 text-xs font-bold uppercase tracking-widest text-primary">
              <Sparkles className="h-3.5 w-3.5" /> Letter Studio
            </span>
            <h1 className="text-5xl md:text-6xl font-bold tracking-tight leading-tight">
              Personalised <span className="animate-gradient-text">3D name letters</span>
            </h1>
            <p className="text-lg text-muted-foreground max-w-xl">
              Design a standing initial with a name across the front, in your favourite theme and colours. A one-of-a-kind gift for
              birthdays, kids' rooms, desks and new homes.
            </p>
            <div className="flex flex-col sm:flex-row gap-4 sm:items-center">
              <Magnetic>
                <Button asChild className="rounded-full bg-primary px-8 py-6 text-lg text-white shadow-[0_0_30px_rgba(139,92,246,0.45)] hover:bg-primary/90">
                  <a href={LETTER_STUDIO_URL} onClick={() => open('hero')} data-testid="landing-open-studio">
                    Start designing <ArrowRight className="ml-2 h-5 w-5" />
                  </a>
                </Button>
              </Magnetic>
              <p className="text-sm text-muted-foreground">From about <b className="text-foreground">₹90</b> · delivery across India</p>
            </div>
          </motion.div>
          <motion.div initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.7, delay: 0.15 }} className="relative">
            <div className="absolute inset-10 rounded-full bg-primary/25 blur-[90px]" aria-hidden />
            <div className="relative grid grid-cols-2 gap-4">
              {GALLERY.slice(0, 4).map((g, i) => (
                <TiltCard key={g.src} innerClassName="rounded-3xl" maxTilt={8} className={i % 2 ? 'translate-y-8' : ''}>
                  <img src={g.src} alt={`Personalised 3D letter for ${g.name}, ${g.theme} theme`} className="rounded-3xl border border-white/10 shadow-2xl" width="600" height="600" />
                </TiltCard>
              ))}
            </div>
          </motion.div>
        </div>
      </section>

      {/* How it works */}
      <section className="px-6 md:px-12 py-24">
        <div className="max-w-6xl mx-auto">
          <RevealText as="h2" text="How it works" className="block text-center text-4xl md:text-5xl font-semibold tracking-tight mb-14" />
          <div className="grid md:grid-cols-3 gap-6">
            {STEPS.map(({ icon: Icon, title, text }, i) => (
              <motion.div key={title} {...fade} transition={{ duration: 0.6, delay: i * 0.12 }} className="glass-panel spotlight rounded-3xl p-7">
                <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-2xl bg-primary/15 text-primary">
                  <Icon className="h-6 w-6" />
                </div>
                <p className="text-xs font-mono uppercase tracking-widest text-primary mb-1">Step {i + 1}</p>
                <h3 className="text-xl font-semibold mb-2">{title}</h3>
                <p className="text-muted-foreground">{text}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* Gallery */}
      <section className="px-6 md:px-12 pb-24">
        <div className="max-w-7xl mx-auto">
          <RevealText as="h2" text="Made in our studio" className="block text-center text-4xl md:text-5xl font-semibold tracking-tight mb-3" />
          <p className="text-center text-muted-foreground mb-12">A few designs made with Letter Studio themes. Yours can be any letter, name and colours.</p>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-5">
            {GALLERY.map((g, i) => (
              <motion.figure key={g.src} {...fade} transition={{ duration: 0.5, delay: (i % 3) * 0.1 }}>
                <TiltCard innerClassName="rounded-3xl" maxTilt={7}>
                  <div className="overflow-hidden rounded-3xl border border-white/10">
                    <img src={g.src} alt={`3D printed letter ${g.name[0]} with the name ${g.name}, ${g.theme} theme`} loading="lazy" width="600" height="600" className="w-full transition-transform duration-700 hover:scale-105" />
                  </div>
                </TiltCard>
                <figcaption className="mt-3 text-center text-sm"><b>{g.name}</b> <span className="text-muted-foreground">· {g.theme}</span></figcaption>
              </motion.figure>
            ))}
          </div>
        </div>
      </section>

      {/* Pricing */}
      <section className="px-6 md:px-12 pb-24">
        <div className="max-w-5xl mx-auto">
          <RevealText as="h2" text="Simple, fair pricing" className="block text-center text-4xl md:text-5xl font-semibold tracking-tight mb-3" />
          <p className="text-center text-muted-foreground mb-12">₹2.5 per gram of printed filament. Example: the letter “A” with the name “Riya”.</p>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {SIZES.map((s, i) => (
              <motion.div key={s.size} {...fade} transition={{ duration: 0.5, delay: i * 0.08 }}
                className={`spotlight rounded-3xl border p-6 text-center ${s.size === 'M' ? 'border-primary/60 bg-primary/10' : 'border-white/10 glass-panel'}`}>
                {s.size === 'M' && <p className="mb-2 text-[10px] font-bold uppercase tracking-widest text-primary">Most popular</p>}
                <p className="text-3xl font-bold">{s.size}</p>
                <p className="text-sm text-muted-foreground mb-4">{s.cm} cm tall</p>
                <p className="text-2xl font-semibold">≈ ₹{s.price}</p>
              </motion.div>
            ))}
          </div>
          <p className="mt-6 text-center text-xs text-muted-foreground">Final price depends on your letter, name length and decorations, and is shown in the studio before you order.</p>
        </div>
      </section>

      {/* FAQ */}
      <section className="px-6 md:px-12 pb-24">
        <div className="max-w-3xl mx-auto">
          <RevealText as="h2" text="Questions" className="block text-center text-4xl md:text-5xl font-semibold tracking-tight mb-10" />
          <div className="space-y-3">
            {FAQ.map(([q, a]) => (
              <details key={q} className="group glass-panel rounded-2xl px-6 py-4 [&_summary::-webkit-details-marker]:hidden">
                <summary className="flex cursor-pointer items-center justify-between gap-4 font-medium">
                  {q}
                  <span className="text-primary transition-transform duration-300 group-open:rotate-45 text-xl leading-none">+</span>
                </summary>
                <p className="mt-3 text-muted-foreground">{a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      {/* Closing CTA */}
      <section className="px-6 md:px-12">
        <motion.div {...fade} className="max-w-5xl mx-auto surface-elevated spotlight rounded-[2rem] border border-white/10 px-8 py-14 text-center">
          <Gift className="h-10 w-10 mx-auto mb-4 text-primary" />
          <h2 className="text-3xl md:text-4xl font-semibold mb-3">Make someone smile</h2>
          <p className="text-muted-foreground mb-8 max-w-xl mx-auto">It takes about two minutes to design a letter. See it in 3D before you buy.</p>
          <Magnetic className="inline-block">
            <Button asChild className="rounded-full bg-primary px-8 py-6 text-lg text-white hover:bg-primary/90">
              <a href={LETTER_STUDIO_URL} onClick={() => open('footer')}>
                <Palette className="mr-2 h-5 w-5" /> Open Letter Studio
              </a>
            </Button>
          </Magnetic>
        </motion.div>
      </section>
    </div>
  );
}
