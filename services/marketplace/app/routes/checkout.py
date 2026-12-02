"""Server-calculated checkout; all inventory and coupon mutations in one transaction."""
import json
import re
import uuid
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from flask import Blueprint, abort, current_app, g, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .. import db
from ..models import Coupon, CouponRedemption, CheckoutRequest, Order, OrderItem, Payment, Product
from ..payment_protocol import canonical, fingerprint, signature, valid_signature
from ..security.auth import protected, audit, rate_limit, now, subject_for
from .accounts import lock_actor
from .catalog import pagination
from .orders import serialize

bp = Blueprint('checkout', __name__, url_prefix='/api')


def code(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', value):
        abort(400, 'Invalid coupon code')
    return value.upper()


def object_body(required, optional=()):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not set(required) <= set(data) or not set(data) <= set(required) | set(optional):
        abort(400, 'Invalid request fields')
    return data


def parse_date(value):
    try:
        result = datetime.fromisoformat(value)
        if result.utcoffset() is None:
            raise ValueError()
        return result
    except (TypeError, ValueError, OverflowError):
        abort(400, 'Timezone-aware date required')


@bp.post('/finance/coupons')
@protected('create_coupon')
def create_coupon():
    actor = lock_actor()
    data = object_body({'code','discount_type','valid_from','valid_until','max_uses'}, {'fixed_cents','percentage'})
    start, end = parse_date(data['valid_from']), parse_date(data['valid_until'])
    if end <= start or type(data['max_uses']) is not int or not 1 <= data['max_uses'] <= 2**31-1:
        abort(400, 'Invalid validity or use limit')
    kind = data['discount_type']
    fixed = percent = None
    if kind == 'FIXED' and 'percentage' not in data:
        fixed = data.get('fixed_cents')
        if type(fixed) is not int or not 0 < fixed <= 10**17:
            abort(400, 'Invalid fixed discount')
    elif kind == 'PERCENT' and 'fixed_cents' not in data:
        raw = data.get('percentage')
        # A decimal string or integer avoids binary floating point conversion.
        if not isinstance(raw, (str, int)) or isinstance(raw, bool) or not re.fullmatch(r'\d{1,3}(\.\d{1,4})?', str(raw)):
            abort(400, 'Invalid percentage')
        percent = Decimal(str(raw))
        if not 0 < percent <= 100:
            abort(400, 'Invalid percentage')
    else:
        abort(400, 'Invalid discount type or fields')
    c = Coupon(code=code(data['code']), discount_type=kind, fixed_cents=fixed, percentage=percent, valid_from=start, valid_until=end, max_uses=data['max_uses'], created_by=actor.id)
    db.session.add(c)
    try:
        db.session.flush(); result = {'id':c.id,'code':c.code}; db.session.commit()
    except IntegrityError:
        db.session.rollback(); abort(409, 'Coupon already exists')
    audit('coupon','create_coupon','allow','RBAC',actor.id,str(result['id']))
    return jsonify(coupon=result), 201


def parse_cart(paying):
    required = {'items','shipping_address','card_label','idempotency_key'} if paying else {'items','coupon_code'}
    data = object_body(required, {'coupon_code'} if paying else ())
    items = data['items']
    if not isinstance(items, list) or not 1 <= len(items) <= 100:
        abort(400, 'Invalid item list')
    quantities = {}
    for item in items:
        if not isinstance(item, dict) or set(item) != {'product_id','quantity'}:
            abort(400, 'Invalid item fields')
        pid, qty = item['product_id'], item['quantity']
        if type(pid) is not int or not 1 <= pid <= 2**63-1 or type(qty) is not int or not 1 <= qty <= 100000 or pid in quantities:
            abort(400, 'Invalid or duplicate item')
        quantities[pid] = qty
    coupon = data.get('coupon_code')
    data = dict(data, items=[{'product_id':p,'quantity':quantities[p]} for p in sorted(quantities)], coupon_code=code(coupon) if coupon is not None else None)
    if paying:
        address = data['shipping_address']; key = data['idempotency_key']
        if not isinstance(address, str) or not 1 <= len(address.strip()) <= 2000 or '\x00' in address:
            abort(400, 'Invalid shipping address')
        if data['card_label'] not in ('TEST-APPROVE','TEST-DECLINE') or not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',key):
            abort(400, 'Invalid card label or idempotency key')
        data['shipping_address'] = address.strip()
    elif data['coupon_code'] is None:
        abort(400, 'Coupon required')
    return data, quantities


def load_cart(paying):
    # Rate limit before acquiring any business locks. Serialize checkouts for this buyer,
    # then lock product rows in ascending ID order, then coupon row.
    rate_limit('checkout' if paying else 'coupon_validation', str(g.user.id), 30 if paying else 60)
    actor = lock_actor()
    g.subject = subject_for(actor)
    data, quantities = parse_cart(paying)
    g.checkout_data, g.quantities = data, quantities
    g.replay = None
    if paying:
        existing = db.session.scalar(select(CheckoutRequest).where(CheckoutRequest.buyer_id == actor.id, CheckoutRequest.idempotency_key == data['idempotency_key']))
        if existing:
            if existing.request_hash != fingerprint(data):
                abort(409, 'Idempotency key already used with different request')
            order = db.session.scalar(select(Order).where(Order.checkout_request_id == existing.id))
            if order is None:
                abort(409, 'Checkout record incomplete')
            g.replay = order
            return {'seller_id':order.seller_id}
    query = select(Product).where(Product.id.in_(quantities)).order_by(Product.id)
    if paying:
        query = query.with_for_update().execution_options(populate_existing=True)
    products = db.session.scalars(query).all()
    if len(products) != len(quantities) or any(p.status != 'PUBLISHED' for p in products):
        abort(404, 'Product unavailable')
    sellers = {p.seller_id for p in products}
    if len(sellers) != 1:
        audit('cart_validation', 'checkout' if paying else 'validate_coupon',
              'deny', actor=actor.id, reason='mixed_seller_cart')
        abort(400, 'An order must contain products from one seller')
    g.products = products
    return {'seller_id':next(iter(sellers))}


def checkout_resource():
    return load_cart(True)


def coupon_resource():
    return load_cart(False)


def totals(lock=False):
    if any(g.quantities[p.id] > p.stock for p in g.products):
        abort(409, 'Insufficient stock')
    subtotal = sum(p.price_cents * g.quantities[p.id] for p in g.products)
    if not 0 <= subtotal <= 10**17:
        abort(400, 'Order total exceeds limit')
    c, discount = None, 0
    if g.checkout_data['coupon_code'] is not None:
        q = select(Coupon).where(Coupon.code == g.checkout_data['coupon_code'])
        if lock:
            q = q.with_for_update().execution_options(populate_existing=True)
        c = db.session.scalar(q)
        timestamp = now()
        if not c or c.fixed_cents == 0 or c.percentage == 0 or not c.valid_from <= timestamp < c.valid_until or c.used_count >= c.max_uses or db.session.get(CouponRedemption, (c.id,g.user.id)):
            abort(409, 'Coupon unavailable')
        discount = c.fixed_cents if c.discount_type == 'FIXED' else int((Decimal(subtotal)*c.percentage/100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        discount = min(subtotal, discount)
    return c, subtotal, discount, subtotal-discount


@bp.post('/coupons/validate')
@protected('validate_coupon', coupon_resource)
def validate_coupon():
    _, sub, discount, total = totals()
    return jsonify(subtotal_cents=sub, discount_cents=discount, total_cents=total, currency='USD')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def gateway_transport(payload, signed):
    url = current_app.config['PAYMENT_GATEWAY_URL'].rstrip('/') + '/charge'
    req = Request(url, data=canonical(payload), headers={'Content-Type':'application/json','X-Payment-Signature':signed}, method='POST')
    with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=10) as response:
        raw = response.read(16385)
    if len(raw) > 16384:
        raise ValueError('Oversized response')
    return json.loads(raw)


def verified_charge(payload):
    try:
        key = current_app.config['PAYMENT_SIGNING_KEY']
        signed = signature(key, 'charge-request-v1', payload)
        envelope = gateway_transport(payload, signed)
        result = envelope['result']
        if set(envelope) != {'result','signature'} or set(result) != {'charge_id','idempotency_key','request_hash','amount_cents','currency','outcome'}:
            raise ValueError('Invalid gateway fields')
        if not valid_signature(key,'charge-response-v1',result,envelope['signature']):
            raise ValueError('Invalid gateway signature')
        if result['idempotency_key'] != payload['idempotency_key'] or result['request_hash'] != fingerprint(payload) or type(result['amount_cents']) is not int or result['amount_cents'] != payload['amount_cents'] or result['currency'] != payload['currency'] or result['outcome'] not in ('APPROVED','DECLINED'):
            raise ValueError('Gateway response does not match request')
        return uuid.UUID(result['charge_id']), result['outcome']
    except Exception:
        audit('payment','verify_response','deny','gateway_integrity',g.user.id)
        abort(502, 'Payment verification failed')


@bp.post('/checkout')
@protected('checkout', checkout_resource)
def checkout():
    if g.replay is not None:
        return jsonify(order=serialize(g.replay, detail=True), replayed=True)
    c, subtotal, discount, total = totals(lock=True)
    data = g.checkout_data
    # Stable across transaction rollback; scoped to buyer and key. A gateway retry
    # with different charge inputs is rejected, never charged a second time.
    gateway_key = uuid.uuid5(uuid.NAMESPACE_URL, f'marketplace-v1:{g.user.id}:{data["idempotency_key"]}')
    cr = CheckoutRequest(buyer_id=g.user.id, idempotency_key=data['idempotency_key'], request_hash=fingerprint(data), gateway_key=gateway_key)
    db.session.add(cr); db.session.flush()
    charge_id, outcome = verified_charge({'idempotency_key':str(gateway_key),'card_label':data['card_label'],'amount_cents':total,'currency':'USD'})
    if db.session.scalar(select(Payment).where(Payment.charge_id == charge_id)) is not None:
        audit('payment','charge_reuse','deny','unique_charge',g.user.id)
        abort(409, 'Charge already attached')
    approved = outcome == 'APPROVED'
    order = Order(checkout_request_id=cr.id,buyer_id=g.user.id,seller_id=g.products[0].seller_id,coupon_id=c.id if c else None,shipping_address=data['shipping_address'],subtotal_cents=subtotal,discount_cents=discount,total_cents=total,currency='USD',status='PAID' if approved else 'FAILED',payment_outcome=outcome)
    db.session.add(order); db.session.flush()
    for p in g.products:
        qty = g.quantities[p.id]
        db.session.add(OrderItem(order_id=order.id,product_id=p.id,seller_id=p.seller_id,product_name=p.name,unit_price_cents=p.price_cents,quantity=qty))
        if approved:
            p.stock -= qty
    db.session.add(Payment(order_id=order.id,charge_id=charge_id,amount_cents=total,currency='USD',outcome=outcome))
    if approved and c:
        c.used_count += 1
        db.session.add(CouponRedemption(coupon_id=c.id,buyer_id=g.user.id,order_id=order.id))
    try:
        db.session.flush()
        result = serialize(order, detail=True)
        db.session.commit()
    except IntegrityError:
        db.session.rollback(); abort(409, 'Conflicting checkout')
    audit('payment',outcome,'allow','gateway_verified',g.user.id,str(charge_id))
    audit('order_state','CHECKOUT->'+result['status'],'allow','gateway_verified',g.user.id,str(result['id']))
    return jsonify(order=result,replayed=False), 201


@bp.get('/finance/payments')
@protected('view_payments')
def payments():
    limit, offset = pagination()
    rows = db.session.scalars(select(Payment).order_by(Payment.order_id.desc()).offset(offset).limit(limit)).all()
    return jsonify(payments=[dict(order_id=p.order_id,charge_id=str(p.charge_id),amount_cents=p.amount_cents,currency=p.currency,outcome=p.outcome,verified_at=p.verified_at.isoformat()) for p in rows])
