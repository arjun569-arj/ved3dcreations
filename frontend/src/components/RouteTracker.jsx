import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { trackPageView } from '../lib/analytics';

/** Reports a GA4 page_view whenever the route changes. */
export default function RouteTracker() {
  const { pathname, search } = useLocation();
  // Promo links like ved3dcreations.com/?coupon=DIWALI20 remember the code for checkout.
  useEffect(() => {
    const code = new URLSearchParams(search).get('coupon');
    if (code && /^[A-Za-z0-9_-]{3,32}$/.test(code)) {
      try { sessionStorage.setItem('ved3d-coupon', code.toUpperCase()); } catch { /* ignore */ }
    }
  }, [search]);

  useEffect(() => {
    // let page components set document.title first
    const id = setTimeout(() => trackPageView(pathname + search), 0);
    return () => clearTimeout(id);
  }, [pathname, search]);
  return null;
}
