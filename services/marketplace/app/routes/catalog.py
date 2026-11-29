"""Public catalog and seller-owned product management."""
from flask import Blueprint, abort, g, jsonify, request
from sqlalchemy import select, or_
from sqlalchemy.exc import IntegrityError
from .. import db
from ..models import Product
from ..security.auth import protected, subject_for
from .accounts import lock_actor

bp = Blueprint('catalog', __name__, url_prefix='/api')
PRODUCT_FIELDS = {'name', 'description', 'price_cents', 'stock', 'status'}
MAX_PRICE = 10**12  # cents; bounded well below the bigint limit


def body(partial=False):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data or not set(data) <= PRODUCT_FIELDS:
        abort(400, 'Invalid product fields')
    if not partial and not {'name', 'description', 'price_cents', 'stock'} <= set(data):
        abort(400, 'Missing product fields')
    data = dict(data)
    for key, limit in [('name', 200), ('description', 5000)]:
        if key in data:
            value = data[key]
            if not isinstance(value, str) or len(value) > limit or '\x00' in value:
                abort(400, 'Invalid product text')
            if key == 'name' and not value.strip():
                abort(400, 'Name required')
            data[key] = value.strip()
    for key, limit in [('price_cents', MAX_PRICE), ('stock', 2**31-1)]:
        if key in data and (type(data[key]) is not int or not 0 <= data[key] <= limit):
            abort(400, 'Invalid price or stock')
    if 'status' in data and data['status'] not in ('DRAFT', 'PUBLISHED'):
        abort(400, 'Invalid product status')
    if not partial:
        data.setdefault('status', 'DRAFT')
    return data


def serialize(p):
    return {key: getattr(p, key) for key in ('id','seller_id','name','description','price_cents','stock','status')}


def pagination():
    try:
        limit = int(request.args.get('limit', '50'))
        offset = int(request.args.get('offset', '0'))
    except ValueError:
        abort(400, 'Invalid pagination')
    if not 1 <= limit <= 100 or not 0 <= offset <= 100000:
        abort(400, 'Invalid pagination')
    return limit, offset


def product(product_id, locked=False):
    query = select(Product).where(Product.id == product_id)
    if locked:
        query = query.with_for_update().execution_options(populate_existing=True)
    p = db.session.execute(query).scalar_one_or_none()
    if p is None:
        abort(404)
    g.product = p
    return p


def create_resource():
    actor = lock_actor()
    g.subject = subject_for(actor)
    g.product_data = body()
    return {'target_status': g.product_data['status']}


def own_scope():
    return {"owner_id": g.user.id}


def own_resource(product_id):
    p = product(product_id)
    return {'owner_id': p.seller_id}


def update_resource(product_id):
    actor = lock_actor()
    g.subject = subject_for(actor)
    p = product(product_id, locked=True)
    g.product_data = body(partial=True)
    return {'owner_id': p.seller_id, 'target_status': g.product_data.get('status', p.status)}


def delete_resource(product_id):
    actor = lock_actor()
    g.subject = subject_for(actor)
    p = product(product_id, locked=True)
    return {'owner_id': p.seller_id}


@bp.get('/products')
@protected('browse')
def browse():
    limit, offset = pagination()
    q = request.args.get('q', '').strip()
    if len(q) > 200 or '\x00' in q:
        abort(400, 'Invalid search')
    query = select(Product).where(Product.status == 'PUBLISHED')
    if q:
        query = query.where(or_(Product.name.icontains(q, autoescape=True), Product.description.icontains(q, autoescape=True)))
    items = db.session.scalars(query.order_by(Product.id).offset(offset).limit(limit)).all()
    return jsonify(products=[serialize(p) for p in items])


@bp.get('/products/<int:product_id>')
@protected('browse')
def public_detail(product_id):
    p = db.session.scalar(select(Product).where(Product.id == product_id, Product.status == 'PUBLISHED'))
    if p is None:
        abort(404)
    return jsonify(product=serialize(p))


@bp.get('/seller/products')
@protected('list_own_products', own_scope)
def own_products():
    limit, offset = pagination()
    items = db.session.scalars(select(Product).where(Product.seller_id == g.user.id).order_by(Product.id).offset(offset).limit(limit)).all()
    return jsonify(products=[serialize(p) for p in items])


@bp.get('/seller/products/<int:product_id>')
@protected('view_product', own_resource)
def own_detail(product_id):
    return jsonify(product=serialize(g.product))


@bp.post('/seller/products')
@protected('create_product', create_resource)
def create():
    p = Product(seller_id=g.user.id, **g.product_data)
    db.session.add(p)
    db.session.flush()
    result = serialize(p)
    db.session.commit()
    return jsonify(product=result), 201


@bp.patch('/seller/products/<int:product_id>')
@protected('manage_product', update_resource)
def update(product_id):
    for key, value in g.product_data.items():
        setattr(g.product, key, value)
    db.session.flush()
    result = serialize(g.product)
    db.session.commit()
    return jsonify(product=result)


@bp.delete('/seller/products/<int:product_id>')
@protected('delete_product', delete_resource)
def delete(product_id):
    if request.get_json(silent=True) != {}:
        abort(400, 'Expected empty JSON object')
    db.session.delete(g.product)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409, 'Product has order history; unpublish it instead')
    return jsonify(message='Product deleted')
