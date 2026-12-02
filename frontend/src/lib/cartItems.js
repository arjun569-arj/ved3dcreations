import axios from 'axios';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/** Cart/order items are either catalogue products or custom letter designs. */
export const itemKey = (item) => (item.design_id ? `design:${item.design_id}` : item.product_id);

export const itemTarget = (item) =>
  item.design_id ? { design_id: item.design_id } : { product_id: item.product_id };

/**
 * Load display details (name, price, images) for every item, keyed by itemKey.
 * Items that can't be loaded (e.g. a deleted product) are skipped instead of
 * breaking the whole page.
 */
export async function fetchItemDetails(items = []) {
  const keys = [...new Set(items.map(itemKey))];
  const results = await Promise.all(
    keys.map(async (key) => {
      const url = key.startsWith('design:')
        ? `${API}/designs/${key.slice('design:'.length)}`
        : `${API}/products/${key}`;
      try {
        return [key, (await axios.get(url)).data];
      } catch {
        return [key, null];
      }
    })
  );
  return Object.fromEntries(results.filter(([, value]) => value));
}

export const LETTER_STUDIO_URL = 'https://lettercreation.ved3dcreations.com/';
