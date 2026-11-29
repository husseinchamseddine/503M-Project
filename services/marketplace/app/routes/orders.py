"""Role-specific order access and locked, policy-controlled state transitions."""
from flask import Blueprint, abort, g, jsonify, request
from sqlalchemy import select
from .. import db
from ..models import Order, OrderItem
from ..security.auth import protected, audit, subject_for
from ..security.policy import decide
from .accounts import lock_actor, clean, fields
from .catalog import pagination, own_scope

bp = Blueprint('orders', __name__, url_prefix='/api')


def load(order_id, side, locked=False):
    if locked:
        actor = lock_actor()
        g.subject = subject_for(actor)
    query = select(Order).where(Order.id == order_id)
    if locked:
        query = query.with_for_update().execution_options(populate_existing=True)
    order = db.session.scalar(query)
    if order is None:
        abort(404)
    g.order = order
    return {'owner_id': getattr(order, side + '_id'), 'status': order.status}


def buyer_resource(order_id):
    return load(order_id, 'buyer')


def seller_resource(order_id):
    return load(order_id, 'seller')


def ship_resource(order_id):
    return load(order_id, 'seller', locked=True)


def delivery_resource(order_id):
    return load(order_id, 'buyer', locked=True)


def serialize(order, detail=False):
    data = {k: getattr(order, k) for k in ('id','buyer_id','seller_id','shipping_address','subtotal_cents','discount_cents','total_cents','currency','status','tracking_number')}
    data['created_at'] = order.created_at.isoformat()
    if detail:
        items = db.session.scalars(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.product_id)).all()
        data['items'] = [{k: getattr(item, k) for k in ('product_id','product_name','unit_price_cents','quantity')} for item in items]
    return data


def list_orders(side):
    limit, offset = pagination()
    column = getattr(Order, side + '_id')
    rows = db.session.scalars(select(Order).where(column == g.user.id).order_by(Order.id.desc()).offset(offset).limit(limit)).all()
    result = []
    for order in rows:
        action = side + '_order'
        allowed, policy = decide(subject=g.subject, action=action, resource={'owner_id': getattr(order, side + '_id'), 'status': order.status})
        audit('authorization', action, 'allow' if allowed else 'deny', policy, g.user.id, str(order.id))
        if not allowed:
            abort(403)
        result.append(serialize(order))
    return jsonify(orders=result)


@bp.get('/buyer/orders')
@protected('list_buyer_orders', own_scope)
def buyer_list():
    return list_orders('buyer')


@bp.get('/seller/orders')
@protected('list_seller_orders', own_scope)
def seller_list():
    return list_orders('seller')


@bp.get('/buyer/orders/<int:order_id>')
@protected('buyer_order', buyer_resource)
def buyer_detail(order_id):
    return jsonify(order=serialize(g.order, detail=True))


@bp.get('/seller/orders/<int:order_id>')
@protected('seller_order', seller_resource)
def seller_detail(order_id):
    return jsonify(order=serialize(g.order, detail=True))


@bp.post('/seller/orders/<int:order_id>/ship')
@protected('ship_order', ship_resource)
def ship(order_id):
    tracking = clean(fields({'tracking_number'})['tracking_number'], 128)
    g.order.tracking_number = tracking
    g.order.status = 'SHIPPED'
    db.session.flush()
    result = serialize(g.order)
    db.session.commit()
    audit('order_state', 'PAID->SHIPPED', 'allow', 'P4', g.user.id, str(order_id))
    return jsonify(order=result)


@bp.post('/buyer/orders/<int:order_id>/deliver')
@protected('deliver_order', delivery_resource)
def deliver(order_id):
    fields(set())
    g.order.status = 'DELIVERED'
    db.session.flush()
    result = serialize(g.order)
    db.session.commit()
    audit('order_state', 'SHIPPED->DELIVERED', 'allow', 'P4', g.user.id, str(order_id))
    return jsonify(order=result)
