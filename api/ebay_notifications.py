"""Public eBay callback. Authenticated deletions await processing in a private inbox.

Run separately from the UI API so the public proxy exposes only this callback.
Signature protocol: eBay/event-notification-nodejs-sdk, lib/validator.js.
"""
import base64
import binascii
import hashlib
import json
import logging
import re
import sqlite3
import time
from functools import lru_cache

import requests
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from bball import config
from bball.collectables.ebay import Ebay, EbayError

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
PATH = '/api/ebay/account-deletion'
MAX_BODY = 64 * 1024
log = logging.getLogger(__name__)


def settings():
    endpoint = config.secret('EBAY_NOTIFICATION_ENDPOINT')
    token = config.secret('EBAY_VERIFICATION_TOKEN')
    if not endpoint or not token or not re.fullmatch(r'[A-Za-z0-9_-]{32,80}', token):
        raise HTTPException(503, 'Notification endpoint is not configured')
    return endpoint, token


@lru_cache(maxsize=32)
def public_key(kid: str, hour: int):
    # Fixed eBay host; a header cannot choose an arbitrary key URL.
    body = Ebay()._get('/commerce/notification/v1/public_key/' + kid)
    key = serialization.load_pem_public_key(body['key'].encode())
    if not isinstance(key, ec.EllipticCurvePublicKey):
        raise ValueError('Expected an elliptic curve public key')
    return key


def verify(body: bytes, header: str):
    try:
        if len(header) > 8192:
            raise ValueError()
        envelope = json.loads(base64.b64decode(header, validate=True))
        kid = envelope['kid']
        if not isinstance(kid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,256}', kid):
            raise ValueError()
        signature = base64.b64decode(envelope['signature'], validate=True)
    except (ValueError, KeyError, TypeError, binascii.Error):
        raise HTTPException(412, 'Invalid eBay signature') from None
    try:
        key = public_key(kid, int(time.time() // 3600))
    except (EbayError, requests.RequestException, ValueError, KeyError, TypeError):
        raise HTTPException(503, 'eBay verification key is unavailable; retry delivery') from None
    try:
        # eBay's notification SDK uses ECDSA/SHA-1, distinct from the SHA-256 challenge.
        key.verify(signature, body, ec.ECDSA(hashes.SHA1()))
    except InvalidSignature:
        raise HTTPException(412, 'Invalid eBay signature') from None


def inbox_path():
    return config.DATA_DIR / 'ebay-notifications' / 'inbox.sqlite3'


def enqueue(payload: dict):
    try:
        if payload['metadata']['topic'] != 'MARKETPLACE_ACCOUNT_DELETION':
            raise ValueError()
        event = payload['notification']
        notification_id = event['notificationId']
        data = event['data']
        if not isinstance(notification_id, str) or not 0 < len(notification_id) <= 256:
            raise ValueError()
        if not isinstance(data, dict) or not any(isinstance(data.get(k), str) and data[k]
                                                for k in ('userId', 'username', 'eiasToken')):
            raise ValueError()
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, 'Invalid account deletion notification') from None
    path = inbox_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with sqlite3.connect(path) as db:
        path.chmod(0o600)
        db.execute('''CREATE TABLE IF NOT EXISTS notifications (
            notification_id TEXT PRIMARY KEY, received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending')''')
        db.execute('INSERT OR IGNORE INTO notifications (notification_id, payload) VALUES (?, ?)',
                   (notification_id, json.dumps(payload)))
    log.warning('eBay account deletion received; private inbox requires processing')


@app.middleware('http')
async def private_response(request: Request, call_next):
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Robots-Tag'] = 'noindex, nofollow, noarchive'
    return response


@app.get(PATH, include_in_schema=False)
def challenge(challenge_code: str = Query(min_length=1, max_length=1024)):
    endpoint, token = settings()
    digest = hashlib.sha256((challenge_code + token + endpoint).encode()).hexdigest()
    return {'challengeResponse': digest}


@app.post(PATH, include_in_schema=False, status_code=202)
async def notification(request: Request):
    settings()
    chunks = bytearray()
    async for chunk in request.stream():
        chunks.extend(chunk)
        if len(chunks) > MAX_BODY:
            raise HTTPException(413, 'Notification too large')
    body = bytes(chunks)
    await run_in_threadpool(verify, body, request.headers.get('x-ebay-signature', ''))
    try:
        payload = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(400, 'Invalid JSON') from None
    await run_in_threadpool(enqueue, payload)
    return Response(status_code=202)
