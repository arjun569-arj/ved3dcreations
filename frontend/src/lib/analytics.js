/**
 * Google Analytics 4 helpers. Every call is a no-op if gtag isn't loaded
 * (ad blockers, local development), so tracking can never break the shop.
 */
const send = (...args) => {
  try {
    if (typeof window !== 'undefined' && typeof window.gtag === 'function') window.gtag(...args);
  } catch {
    /* ignore */
  }
};

export const trackPageView = (path) =>
  send('event', 'page_view', { page_path: path, page_location: window.location.href, page_title: document.title });

export const trackEvent = (name, params = {}) => send('event', name, params);

/** GA4 ecommerce item from a product (or custom letter design) object. */
export const gaItem = (product, quantity = 1, extra = {}) => ({
  item_id: product?.design_id ? `design-${product.design_id}` : product?.id,
  item_name: product?.name,
  item_category: product?.is_design ? 'Custom letter' : product?.category_name || undefined,
  price: Number(product?.price) || 0,
  quantity,
  ...extra,
});

export const trackViewItem = (product) =>
  trackEvent('view_item', { currency: 'INR', value: Number(product?.price) || 0, items: [gaItem(product)] });

export const trackAddToCart = (product, quantity = 1) =>
  trackEvent('add_to_cart', { currency: 'INR', value: (Number(product?.price) || 0) * quantity, items: [gaItem(product, quantity)] });

export const trackBeginCheckout = (items, value) =>
  trackEvent('begin_checkout', { currency: 'INR', value, items });

export const trackPurchase = (order, items, couponCode) =>
  trackEvent('purchase', {
    transaction_id: order.id,
    currency: 'INR',
    value: Number(order.total_amount) || 0,
    coupon: couponCode || undefined,
    items,
  });
