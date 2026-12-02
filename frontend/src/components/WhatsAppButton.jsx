import React, { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { trackEvent } from '../lib/analytics';

const WHATSAPP_NUMBER = '918553552031'; // +91 85535 52031

function messageFor(pathname) {
  const page = window.location.href;
  if (pathname.startsWith('/products/')) return `Hi Ved3D Creations! I have a question about this product: ${page}`;
  if (pathname.startsWith('/letter-studio')) return 'Hi Ved3D Creations! I have a question about a personalised 3D letter.';
  if (pathname.startsWith('/cart') || pathname.startsWith('/checkout')) return 'Hi Ved3D Creations! I need help with my order.';
  return 'Hi Ved3D Creations! I have a question.';
}

/** Floating "Chat on WhatsApp" button (bottom-left; the site chat sits bottom-right). */
export default function WhatsAppButton() {
  const { pathname } = useLocation();
  const [hint, setHint] = useState(false);

  // A one-time nudge a few seconds after the first visit.
  useEffect(() => {
    let seen = false;
    try { seen = localStorage.getItem('ved3d-wa-hint') === '1'; } catch { /* ignore */ }
    if (seen) return undefined;
    const show = setTimeout(() => setHint(true), 6000);
    const hide = setTimeout(() => setHint(false), 14000);
    try { localStorage.setItem('ved3d-wa-hint', '1'); } catch { /* ignore */ }
    return () => { clearTimeout(show); clearTimeout(hide); };
  }, []);

  if (pathname.startsWith('/admin')) return null;

  const href = `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(messageFor(pathname))}`;
  return (
    <div className="fixed bottom-6 left-6 z-50 flex items-center gap-3">
      <motion.a
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        aria-label="Chat with us on WhatsApp"
        data-testid="whatsapp-button"
        onClick={() => trackEvent('whatsapp_click', { page_path: pathname })}
        initial={{ scale: 0, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        transition={{ type: 'spring', stiffness: 260, damping: 18, delay: 1 }}
        whileHover={{ scale: 1.08 }}
        whileTap={{ scale: 0.95 }}
        className="relative flex h-14 w-14 items-center justify-center rounded-full bg-[#25D366] text-white shadow-[0_8px_30px_rgba(37,211,102,0.45)]"
      >
        <span className="absolute inset-0 rounded-full bg-[#25D366] opacity-40 animate-ping motion-reduce:animate-none" aria-hidden />
        <svg viewBox="0 0 32 32" className="relative h-7 w-7" fill="currentColor" aria-hidden>
          <path d="M16.04 3C9.4 3 4 8.36 4 14.97c0 2.33.67 4.5 1.84 6.35L4 29l7.9-1.8a12.1 12.1 0 0 0 4.14.73C22.68 27.93 28 22.57 28 15.96S22.68 3 16.04 3Zm0 22.73c-1.3 0-2.58-.23-3.77-.68l-.27-.1-4.69 1.07 1.1-4.53-.18-.29a10.7 10.7 0 0 1-1.73-5.23c0-5.9 4.83-10.72 10.77-10.72 5.93 0 10.76 4.82 10.76 10.72 0 5.9-4.83 9.76-10.76 9.76Zm5.9-7.98c-.32-.16-1.9-.94-2.2-1.04-.29-.11-.5-.16-.72.16-.21.32-.83 1.04-1.02 1.25-.19.21-.38.24-.7.08-.32-.16-1.36-.5-2.59-1.6-.96-.85-1.6-1.9-1.79-2.22-.19-.32-.02-.49.14-.65.14-.14.32-.37.48-.56.16-.19.21-.32.32-.53.11-.21.05-.4-.03-.56-.08-.16-.72-1.73-.99-2.37-.26-.62-.52-.53-.72-.54h-.61c-.21 0-.56.08-.85.4-.29.32-1.12 1.09-1.12 2.66 0 1.57 1.15 3.09 1.31 3.3.16.21 2.26 3.44 5.47 4.83.77.33 1.36.52 1.83.67.77.24 1.47.21 2.02.13.62-.09 1.9-.78 2.17-1.53.27-.75.27-1.39.19-1.53-.08-.13-.29-.21-.61-.37Z" />
        </svg>
      </motion.a>
      <AnimatePresence>
        {hint && (
          <motion.a
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            onClick={() => trackEvent('whatsapp_click', { page_path: pathname, source: 'hint' })}
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -10 }}
            className="hidden sm:block rounded-2xl bg-background/95 border border-white/10 px-4 py-2.5 text-sm shadow-xl backdrop-blur"
          >
            Questions? <span className="font-semibold text-[#25D366]">Chat with us on WhatsApp</span>
          </motion.a>
        )}
      </AnimatePresence>
    </div>
  );
}
