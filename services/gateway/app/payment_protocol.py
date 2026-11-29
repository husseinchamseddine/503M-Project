"""Canonical JSON and domain-separated HMAC-SHA256 for the internal charge API."""
import hashlib
import hmac
import json
import re


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')


def fingerprint(data):
    return hashlib.sha256(canonical(data)).hexdigest()


def signature(key, purpose, data):
    if not isinstance(key, str) or len(key) < 32 or key.startswith('replace-'):
        raise ValueError('Payment signing key not configured')
    return hmac.new(key.encode(), purpose.encode('ascii') + b'\x00' + canonical(data), hashlib.sha256).hexdigest()


def valid_signature(key, purpose, data, supplied):
    return (isinstance(supplied, str) and re.fullmatch(r"[0-9a-f]{64}", supplied) is not None
            and hmac.compare_digest(signature(key, purpose, data), supplied))
