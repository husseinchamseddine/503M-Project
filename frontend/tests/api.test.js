import test from 'node:test';
import assert from 'node:assert/strict';
import {api, addItem, cartItems, priceCents, money} from '../src/api.js';
const product = {id:2,seller_id:8,stock:2,price_cents:4999};
test('cart is single-seller, excludes own goods, and enforces visible stock',()=>{
  let cart=addItem([],product,7);cart=addItem(cart,product,7);
  assert.deepEqual(cartItems(cart),[{product_id:2,quantity:2}]);
  assert.throws(()=>addItem(cart,product,7),/stock/);
  assert.throws(()=>addItem(cart,{...product,id:3,seller_id:9},7),/one seller/);
  assert.throws(()=>addItem([],product,8),/own products/);
  assert.throws(()=>addItem([],{...product,stock:0},7),/out of stock/);
});
test('seller price parsing does not use binary fractional multiplication',()=>{
  assert.equal(priceCents('49.99'),4999);assert.equal(priceCents('0.1'),10);assert.equal(priceCents('0'),0);
  for (const invalid of ['-1','1.001','1e3','NaN','10000000001']) assert.throws(()=>priceCents(invalid));
  assert.equal(money(4999),'$49.99');
});
test('API client sends cookie and CSRF via same-origin relative URL',async t=>{
  t.mock.method(globalThis,'fetch',async (url,options)=>{
    assert.equal(url,'/api/checkout');assert.equal(options.credentials,'same-origin');assert.equal(options.headers['X-CSRF-Token'],'csrf-demo');
    assert.deepEqual(JSON.parse(options.body),{idempotency_key:'same-key',items:[{product_id:2,quantity:1}]});
    return new Response(JSON.stringify({order:{status:'PAID'}}),{status:201});
  });
  assert.equal((await api('/checkout',{method:'POST',csrf:'csrf-demo',body:{idempotency_key:'same-key',items:[{product_id:2,quantity:1}]}})).order.status,'PAID');
});
test('API client propagates status and server error',async t=>{
  t.mock.method(globalThis,'fetch',async()=>new Response(JSON.stringify({error:'Insufficient stock'}),{status:409}));
  await assert.rejects(api('/checkout',{method:'POST',body:{}}),e=>e.status===409&&e.message==='Insufficient stock');
});
