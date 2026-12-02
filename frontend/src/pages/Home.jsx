import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence, useScroll, useTransform } from 'framer-motion';
import { ArrowRight, Box, Sparkles, PenTool, Layers, Gem } from 'lucide-react';
import { Button } from '../components/ui/button';
import { Skeleton } from '../components/ui/skeleton';
import { productApi } from '../lib/api';
import SEO from '../components/SEO';
import RecommendationList from '../components/RecommendationList';
import { useApp } from '../context/AppContext';
import TiltCard from '../components/TiltCard';
import Scene3D from '../components/Scene3D';
import Magnetic from '../components/effects/Magnetic';
import Marquee from '../components/effects/Marquee';
import RevealText from '../components/effects/RevealText';
import CountUp from '../components/effects/CountUp';
import VendorBadge from '../components/VendorBadge';
import LetterStudioPromo from '../components/LetterStudioPromo';

const HeroShapes3D = React.lazy(() => import('../components/three/HeroShapes3D'));
const PrintingVase3D = React.lazy(() => import('../components/three/PrintingVase3D'));

const MARQUEE_ITEMS = ['Custom designs', 'PLA & PETG', 'Hand-finished', 'Made in India', 'Gift-ready', 'Layer by layer'];

const PRINT_STEPS = [
  { icon: PenTool, title: 'Designed', text: 'Every piece starts as a precise 3D model, tuned for strength and detail.' },
  { icon: Layers, title: 'Printed layer by layer', text: 'Hundreds of fine layers of filament are fused to build your object from the ground up.' },
  { icon: Gem, title: 'Hand-finished', text: 'Each print is inspected, cleaned up and finished by hand before it ships.' },
];

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;

const getImageUrl = (url) => {
  if (!url) return null;
  if (url.startsWith('http')) return url;
  return `${BACKEND_URL}${url}`;
};

export default function Home() {
  const { user } = useApp();
  const [categories, setCategories] = useState([]);
  const [heroImages, setHeroImages] = useState([]);
  const [currentImageIndex, setCurrentImageIndex] = useState(0);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();
  const heroRef = useRef(null);
  const { scrollYProgress: heroProgress } = useScroll({ target: heroRef, offset: ['start start', 'end start'] });
  const heroTextY = useTransform(heroProgress, [0, 1], [0, 140]);
  const heroImageY = useTransform(heroProgress, [0, 1], [0, -70]);
  const heroFade = useTransform(heroProgress, [0, 0.75], [1, 0]);
  // Parallax only where the hero columns sit side by side (lg). When they're stacked
  // on phones/tablets, moving them in opposite directions makes them overlap.
  const [sideBySide, setSideBySide] = useState(() => typeof window !== 'undefined' && window.matchMedia('(min-width: 1024px)').matches);
  useEffect(() => {
    const mq = window.matchMedia('(min-width: 1024px)');
    const onChange = (e) => setSideBySide(e.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  useEffect(() => {
    const fetchData = async () => {
      setLoading(true);
      try {
        const [categoriesRes, heroRes] = await Promise.all([
          productApi.getCategories(),
          productApi.getHeroImages()
        ]);
        setCategories(categoriesRes.data);
        setHeroImages(heroRes.data);
      } catch (error) {
        console.error('Failed to fetch home data:', error);
      } finally {
        setLoading(false);
      }
    };
    fetchData();
  }, []);

  useEffect(() => {
    if (heroImages.length <= 1) return;
    const interval = setInterval(() => {
      setCurrentImageIndex((prev) => (prev + 1) % heroImages.length);
    }, 5000);
    return () => clearInterval(interval);
  }, [heroImages.length]);

  const categoryImages = {
    'keychains': 'https://images.unsplash.com/photo-1678081624272-f41898308070?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NDQ2NDN8MHwxfHNlYXJjaHwyfHxjdXRlJTIwM2QlMjBwcmludGVkJTIwa2V5Y2hhaW4lMjBjaGFyYWN0ZXJ8ZW58MHx8fHwxNzY3ODk2MTI4fDA&ixlib=rb-4.1.0&q=85',
    'toys': 'https://images.unsplash.com/photo-1620062110593-4b3c37545aff?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NDk1NzZ8MHwxfHNlYXJjaHwyfHwzZCUyMHByaW50ZWQlMjBhcnRpY3VsYXRlZCUyMGRyYWdvbiUyMHRveXxlbnwwfHx8fDE3Njc4OTYxMDd8MA&ixlib=rb-4.1.0&q=85',
    'mobile-stand': 'https://images.unsplash.com/photo-1601220363009-f7e66d095649?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2Nzh8MHwxfHNlYXJjaHwxfHxtb2Rlcm4lMjAzZCUyMHByaW50ZWQlMjBwaG9uZSUyMHN0YW5kfGVufDB8fHx8MTc2Nzg5NjExMXww&ixlib=rb-4.1.0&q=85',
    'laptop-stand': 'https://images.unsplash.com/photo-1658624234283-13d7d2ab76ed?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NDk1Nzd8MHwxfHNlYXJjaHwyfHxtb2Rlcm4lMjBsYXB0b3AlMjBzdGFuZCUyMG9uJTIwZGVza3xlbnwwfHx8fDE3Njc4OTYxMjl8MA&ixlib=rb-4.1.0&q=85',
    'vase': 'https://images.unsplash.com/photo-1767498051839-c7fba864e657?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2Nzd8MHwxfHNlYXJjaHwxfHxhcnRpc3RpYyUyMDNkJTIwcHJpbnRlZCUyMHZhc2UlMjBtb2Rlcm58ZW58MHx8fHwxNzY3ODk2MTAzfDA&ixlib=rb-4.1.0&q=85'
  };

  return (
    <div className="min-h-screen" data-testid="home-page">
      <SEO title="Home" description="Explore our curated collection of 3D printed masterpieces, from functional accessories to decorative marvels." />
      <section ref={heroRef} className="relative min-h-screen pt-28 md:pt-32 pb-16 flex items-center overflow-hidden" data-testid="hero-section">
        <div className="absolute inset-0 pointer-events-none" style={{ background: 'radial-gradient(circle at 10% 20%, rgba(236, 72, 153, 0.17), transparent 38%), radial-gradient(circle at 85% 30%, rgba(6, 182, 212, 0.16), transparent 42%), radial-gradient(circle at 50% 80%, rgba(139, 92, 246, 0.12), transparent 55%)' }} />
        <Scene3D component={HeroShapes3D} className="!absolute inset-0 pointer-events-none opacity-40 md:opacity-90" />
        
        <div className="max-w-7xl mx-auto px-6 md:px-12 w-full relative z-10">
          <div className="grid lg:grid-cols-2 gap-12 items-center">
            <motion.div style={sideBySide ? { y: heroTextY, opacity: heroFade } : undefined}>
            <motion.div
              initial={{ opacity: 0, x: -50 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.7 }}
              className="space-y-8 relative z-20"
            >
              <div className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-primary/10 border border-primary/30 text-primary text-sm font-mono tracking-wider uppercase" data-testid="hero-badge">
                <Sparkles className="h-4 w-4" />
                Crafted with Precision
              </div>
              
              <h1 className="text-5xl md:text-7xl font-bold tracking-tight leading-tight" data-testid="hero-title">
                <span className="animate-gradient-text">Ved3D</span>
                <span className="block mt-2 animate-gradient-text">
                  Creations
                </span>
              </h1>
              
              <p className="text-base md:text-xl leading-relaxed text-muted-foreground max-w-xl" data-testid="hero-description">
                Transform your imagination into tangible art. Explore our curated collection of 3D printed masterpieces, from functional accessories to decorative marvels.
              </p>

              <div className="flex flex-col sm:flex-row items-center gap-4 pt-4">
                <Magnetic className="w-full sm:w-auto">
                <Button 
                  onClick={() => navigate('/products')}
                  className="w-full sm:w-auto rounded-full bg-primary hover:bg-primary/90 text-white px-8 py-6 text-lg shadow-[0_0_20px_rgba(139,92,246,0.3)] hover:shadow-[0_0_30px_rgba(139,92,246,0.5)] hover:-translate-y-1 transition-all duration-300"
                  data-testid="explore-button"
                >
                  Explore Collections
                  <ArrowRight className="ml-2 h-5 w-5" />
                </Button>
                </Magnetic>
                <Magnetic className="w-full sm:w-auto" strength={0.2}>
                <Button
                  asChild
                  variant="outline"
                  className="w-full sm:w-auto rounded-full px-8 py-6 text-lg border-white/20 bg-white/5 hover:bg-white/10"
                >
                  <Link to="/contact">Custom Order Inquiry</Link>
                </Button>
                </Magnetic>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-3">
                <div className="glass-panel spotlight rounded-2xl px-4 py-3">
                  <p className="text-xs uppercase tracking-widest text-muted-foreground">Collections</p>
                  <p className="text-2xl font-bold"><CountUp value={categories.length} /></p>
                </div>
                <div className="glass-panel spotlight rounded-2xl px-4 py-3">
                  <p className="text-xs uppercase tracking-widest text-muted-foreground">Made in India</p>
                  <p className="text-2xl font-bold"><CountUp value={100} suffix="%" /></p>
                </div>
                <div className="glass-panel spotlight rounded-2xl px-4 py-3 col-span-2 sm:col-span-1">
                  <p className="text-xs uppercase tracking-widest text-muted-foreground">Design-first</p>
                  <p className="text-2xl font-bold">3D+</p>
                </div>
              </div>

              <VendorBadge className="mx-0 max-w-none" />
            </motion.div>
            </motion.div>

            <motion.div style={sideBySide ? { y: heroImageY } : undefined}>
            <motion.div
              initial={{ opacity: 0, scale: 0.8 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.7, delay: 0.2 }}
              className="relative"
            >
              <TiltCard maxTilt={8} innerClassName="rounded-3xl" className="relative z-10">
              <div className="relative aspect-square hero-shine rounded-3xl">
                <AnimatePresence mode="wait">
                  {heroImages.length > 0 && (
                    <motion.img
                      key={currentImageIndex}
                      src={getImageUrl(heroImages[currentImageIndex]?.url)}
                      alt={heroImages[currentImageIndex]?.title || "3D Printed Products"}
                      className="w-full h-full object-cover rounded-3xl neon-border"
                      initial={{ opacity: 0, scale: 0.95 }}
                      animate={{ opacity: 1, scale: 1 }}
                      exit={{ opacity: 0, scale: 0.95 }}
                      transition={{ duration: 0.5 }}
                      data-testid="hero-carousel-image"
                    />
                  )}
                </AnimatePresence>
                
                <div className="absolute bottom-4 left-1/2 -translate-x-1/2 flex gap-2 z-20" data-testid="carousel-indicators">
                  {heroImages.map((_, idx) => (
                    <button
                      key={idx}
                      onClick={() => setCurrentImageIndex(idx)}
                      className={`w-2 h-2 rounded-full transition-all duration-300 ${
                        currentImageIndex === idx 
                          ? 'bg-primary w-8' 
                          : 'bg-white/50 hover:bg-white/80'
                      }`}
                      data-testid={`carousel-indicator-${idx}`}
                    />
                  ))}
                </div>
              </div>
              </TiltCard>
              <div className="absolute -z-10 top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[120%] h-[120%] bg-primary/20 blur-[100px] rounded-full" />
            </motion.div>
            </motion.div>
          </div>
        </div>
      </section>

      <section className="relative isolate py-10 overflow-hidden" aria-label="Highlights" data-testid="marquee-band">
        <div className="-rotate-2 scale-105 bg-gradient-to-r from-primary via-secondary to-accent py-4 shadow-[0_10px_40px_-10px_rgba(139,92,246,0.6)]">
          <Marquee items={MARQUEE_ITEMS} className="text-xl md:text-2xl font-semibold uppercase tracking-widest text-white [&_.text-primary]:text-white/70" />
        </div>
        <div className="absolute inset-x-0 top-1/2 -translate-y-1/2 rotate-2 scale-105 -z-10 bg-white/5 border-y border-white/10 py-4 backdrop-blur">
          <Marquee items={MARQUEE_ITEMS} reverse speed={40} className="text-xl md:text-2xl font-semibold uppercase tracking-widest text-foreground/40" />
        </div>
      </section>

      <LetterStudioPromo />

      <section className="py-24 px-6 md:px-12" data-testid="printing-showcase">
        <div className="max-w-7xl mx-auto grid lg:grid-cols-2 gap-12 items-center">
          <motion.div
            initial={{ opacity: 0, scale: 0.92 }}
            whileInView={{ opacity: 1, scale: 1 }}
            viewport={{ once: true, amount: 0.3 }}
            transition={{ duration: 0.7 }}
            className="relative order-2 lg:order-1"
          >
            <div className="absolute inset-8 bg-primary/25 blur-[90px] rounded-full" />
            <Scene3D
              component={PrintingVase3D}
              className="aspect-square w-full max-w-[560px] mx-auto"
              fallback={<div className="absolute inset-0 rounded-full bg-gradient-to-br from-primary/20 via-secondary/10 to-accent/20 blur-2xl" />}
            />
          </motion.div>

          <div className="space-y-8 order-1 lg:order-2">
            <motion.div
              initial={{ opacity: 0, y: 30 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ duration: 0.6 }}
            >
              <p className="text-sm font-mono uppercase tracking-widest text-primary mb-3">From filament to form</p>
              <RevealText
                as="h2"
                className="block text-4xl md:text-5xl font-semibold tracking-tight"
                segments={[{ text: 'Built' }, { text: 'layer by layer', className: 'animate-gradient-text' }]}
              />
            </motion.div>
            <div className="space-y-4">
              {PRINT_STEPS.map(({ icon: Icon, title, text }, i) => (
                <motion.div
                  key={title}
                  initial={{ opacity: 0, x: 40, rotateY: -25 }}
                  whileInView={{ opacity: 1, x: 0, rotateY: 0 }}
                  viewport={{ once: true }}
                  transition={{ duration: 0.6, delay: 0.15 * i }}
                  style={{ transformPerspective: 900 }}
                >
                  <TiltCard maxTilt={6} innerClassName="rounded-2xl">
                    <div className="glass-panel spotlight rounded-2xl p-5 flex gap-4 items-start">
                      <div className="shrink-0 h-11 w-11 rounded-xl bg-primary/15 border border-primary/30 flex items-center justify-center text-primary">
                        <Icon className="h-5 w-5" />
                      </div>
                      <div>
                        <h3 className="text-lg font-semibold mb-1">{title}</h3>
                        <p className="text-sm text-muted-foreground">{text}</p>
                      </div>
                    </div>
                  </TiltCard>
                </motion.div>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section className="py-32 px-6 md:px-12" data-testid="categories-section">
        <div className="max-w-7xl mx-auto">
          <motion.div
            initial={{ opacity: 0, y: 30 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.6 }}
            className="text-center mb-16"
          >
            <RevealText as="h2" text="Explore Categories" className="block text-4xl md:text-5xl font-semibold tracking-tight mb-4" data-testid="categories-title" />
            <p className="text-base md:text-lg text-muted-foreground" data-testid="categories-subtitle">
              Discover unique 3D printed creations across various collections
            </p>
          </motion.div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-8">
            {loading ? (
              // Skeleton Loaders
              [...Array(6)].map((_, i) => (
                <div key={i} className="space-y-4">
                  <Skeleton className="aspect-square rounded-2xl w-full" />
                  <Skeleton className="h-8 w-3/4 mx-auto" />
                </div>
              ))
            ) : categories.length > 0 ? (
              categories.map((category, index) => (
                <motion.div
                  key={category.id}
                  initial={{ opacity: 0, y: 30 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true }}
                  transition={{ duration: 0.5, delay: index * 0.1 }}
                  data-testid={`category-card-${category.slug}`}
                >
                  <Link to={`/products?category=${category.slug || category.id}`}>
                    <TiltCard innerClassName="rounded-3xl">
                    <div className="group relative overflow-hidden rounded-3xl glass-panel hover:border-primary/30 hover:shadow-[0_20px_60px_-15px_rgba(139,92,246,0.45)] transition-[border-color,box-shadow] duration-500">
                      <div className="aspect-square overflow-hidden">
                        <img
                          src={getImageUrl(category.image || categoryImages[category.slug] || 'https://images.unsplash.com/photo-1620062110593-4b3c37545aff')}
                          alt={category.name}
                          className="w-full h-full object-cover group-hover:scale-110 transition-transform duration-700"
                          loading="lazy"
                        />
                      </div>
                      <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/40 to-transparent flex items-end p-6">
                        <div>
                          <h3 className="text-2xl md:text-3xl font-medium text-white mb-2">{category.name}</h3>
                          <p className="text-sm text-white/70">{category.description || 'Explore Collections'}</p>
                        </div>
                        <ArrowRight className="absolute top-6 right-6 h-6 w-6 text-white opacity-0 group-hover:opacity-100 group-hover:translate-x-1 transition-all duration-300" />
                      </div>
                    </div>
                    </TiltCard>
                  </Link>
                </motion.div>
              ))
            ) : (
              <div className="col-span-full text-center py-20" data-testid="no-categories">
                <Box className="h-16 w-16 mx-auto mb-4 text-muted-foreground" />
                <p className="text-xl text-muted-foreground">No categories available yet</p>
              </div>
            )}
          </div>
        </div>
      </section>

      <section className="px-6 md:px-12 pb-20">
        <div className="max-w-7xl mx-auto">
          {user && <RecommendationList type="personal" title="Personalized for You" />}
        </div>
      </section>

      {/* Newsletter Section */}
      <section className="py-20 px-6 md:px-12" data-testid="newsletter-section">
        <div className="max-w-4xl mx-auto text-center">
          <motion.div
            initial={{ opacity: 0, y: 30 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.6 }}
            className="surface-elevated spotlight rounded-3xl border border-white/10 px-6 py-14 md:px-12"
          >
            <RevealText as="h2" text="Stay Connected" className="block text-3xl md:text-4xl font-semibold tracking-tight mb-4" />
            <p className="text-base md:text-lg text-muted-foreground mb-8">
              Subscribe to our newsletter for exclusive updates, new products, and special offers
            </p>
            <Magnetic className="inline-block">
            <Button asChild className="rounded-full bg-primary hover:bg-primary/90 text-white px-8 py-6 text-lg shadow-[0_0_20px_rgba(139,92,246,0.3)] hover:shadow-[0_0_30px_rgba(139,92,246,0.5)] transition-all duration-300">
              <Link to="/contact">
                Subscribe Now
              </Link>
            </Button>
            </Magnetic>
          </motion.div>
        </div>
      </section>
    </div>
  );
}
