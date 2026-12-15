"""Decode the optional build's native Telegram application configuration."""

import base64
import hashlib
import hmac
import struct


def decode_app_keys(encoded):
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) != 52 or not hmac.compare_digest(hashlib.sha256(raw[:20]).digest(), raw[20:]):
        raise ValueError("Invalid application configuration")
    api_id, api_hash = struct.unpack(">I16s", raw[:20])
    if not 0 < api_id < 2**31:
        raise ValueError("Invalid application identifier")
    return {"apiId": str(api_id), "apiHash": api_hash.hex()}
