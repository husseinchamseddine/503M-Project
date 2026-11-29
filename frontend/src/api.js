export class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}
export async function api(path, { method = 'GET', body, csrf, signal } = {}) {
  const headers = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (csrf) headers['X-CSRF-Token'] = csrf;
  const response = await fetch(`/api${path}`, { method, headers, credentials: 'same-origin', cache: 'no-store', signal, ...(body !== undefined ? { body: JSON.stringify(body) } : {}) });
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(data?.error || `Request failed (${response.status})`, response.status);
  if (!data) throw new ApiError('Invalid server response', response.status);
  return data;
}
export const money = cents => new Intl.NumberFormat('en-US', {style:'currency',currency:'USD'}).format(cents / 100);
export const cartItems = cart => cart.map(({product, quantity}) => ({product_id:product.id,quantity})).sort((a,b)=>a.product_id-b.product_id);
export function addItem(cart, product, userId) {
  if (product.seller_id === userId) throw new Error('You cannot purchase your own products.');
  if (product.stock < 1) throw new Error('This product is out of stock.');
  if (cart.some(item=>item.product.seller_id !== product.seller_id)) throw new Error('Each order must contain products from one seller. Finish or clear your current bag first.');
  const existing = cart.find(item=>item.product.id===product.id);
  if (existing && existing.quantity >= Math.min(product.stock,100000)) throw new Error('No more stock available.');
  return existing ? cart.map(item=>item.product.id===product.id?{product,quantity:item.quantity+1}:item) : [...cart,{product,quantity:1}];
}
export function priceCents(value) {
  if (!/^\d+(\.\d{1,2})?$/.test(value)) throw new Error('Enter a non-negative USD price with at most two decimal places.');
  const [whole, frac=''] = value.split('.');
  const cents = Number(whole)*100 + Number(frac.padEnd(2,'0'));
  if (!Number.isSafeInteger(cents)||cents>1e12) throw new Error('Price is too large.');
  return cents;
}
