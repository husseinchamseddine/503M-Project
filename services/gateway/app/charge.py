import uuid
from flask import Blueprint, abort, current_app, jsonify, request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from . import db
from .models import Charge
from .payment_protocol import fingerprint, signature, valid_signature

bp = Blueprint('charge', __name__)


@bp.post('/charge')
def charge():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) != {'idempotency_key','card_label','amount_cents','currency'}:
        abort(400)
    key = current_app.config['PAYMENT_SIGNING_KEY']
    try:
        verified = valid_signature(key, 'charge-request-v1', data, request.headers.get('X-Payment-Signature'))
    except (ValueError, TypeError):
        abort(503)
    if not verified:
        abort(403)
    try:
        idem = uuid.UUID(data['idempotency_key'])
        if str(idem) != data['idempotency_key']:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        abort(400)
    if data['card_label'] not in ('TEST-APPROVE','TEST-DECLINE') or data['currency'] != 'USD' or type(data['amount_cents']) is not int or not 0 <= data['amount_cents'] <= 10**17:
        abort(400)
    outcome = 'APPROVED' if data['card_label'] == 'TEST-APPROVE' else 'DECLINED'
    digest = fingerprint(data)
    db.session.execute(insert(Charge).values(id=uuid.uuid4(), idempotency_key=idem, request_hash=digest, card_label=data['card_label'], amount_cents=data['amount_cents'], currency='USD', outcome=outcome).on_conflict_do_nothing(index_elements=['idempotency_key']))
    row = db.session.scalar(select(Charge).where(Charge.idempotency_key == idem))
    if row.request_hash != digest:
        abort(409)
    result = {'charge_id':str(row.id), 'idempotency_key':str(row.idempotency_key), 'request_hash':row.request_hash, 'amount_cents':row.amount_cents, 'currency':row.currency, 'outcome':row.outcome}
    signed = signature(key, 'charge-response-v1', result)
    db.session.commit()
    current_app.logger.info('charge result id=%s outcome=%s', result['charge_id'], result['outcome'])
    return jsonify(result=result, signature=signed)
