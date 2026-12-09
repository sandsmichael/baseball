import base64
import hashlib
import json
import sqlite3

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from api import ebay_notifications as callback


@pytest.fixture
def setup(monkeypatch, tmp_path):
    monkeypatch.setenv('EBAY_NOTIFICATION_ENDPOINT', 'https://accessioniq.com/api/ebay/account-deletion')
    monkeypatch.setenv('EBAY_VERIFICATION_TOKEN', 'x' * 48)
    monkeypatch.setattr(callback.config, 'DATA_DIR', tmp_path)
    private_key = ec.generate_private_key(ec.SECP256R1())
    monkeypatch.setattr(callback, 'public_key', lambda *args: private_key.public_key())
    return TestClient(callback.app), private_key


def signed(key, body):
    signature = key.sign(body, ec.ECDSA(hashes.SHA1()))
    return {'x-ebay-signature': base64.b64encode(json.dumps({
        'kid': 'test-key', 'signature': base64.b64encode(signature).decode(),
    }).encode()).decode()}


def test_challenge_and_visibility(setup):
    client, _ = setup
    response = client.get(callback.PATH, params={'challenge_code': 'abc'})
    expected = hashlib.sha256(('abc' + 'x' * 48 + 'https://accessioniq.com/api/ebay/account-deletion').encode()).hexdigest()
    assert response.json() == {'challengeResponse': expected}
    assert response.headers['cache-control'] == 'no-store'
    assert 'noindex' in response.headers['x-robots-tag']
    assert client.get('/docs').status_code == 404
    assert client.get('/openapi.json').status_code == 404


def test_signed_delivery_durable_and_idempotent(setup):
    client, key = setup
    payload = {'metadata': {'topic': 'MARKETPLACE_ACCOUNT_DELETION'},
               'notification': {'notificationId': 'test-event', 'data': {'userId': 'test-user'}}}
    body = json.dumps(payload, separators=(',', ':')).encode()
    for _ in range(2):
        assert client.post(callback.PATH, content=body, headers=signed(key, body)).status_code == 202
    with sqlite3.connect(callback.inbox_path()) as db:
        rows = db.execute('SELECT payload, status FROM notifications').fetchall()
    assert len(rows) == 1
    assert json.loads(rows[0][0]) == payload
    assert rows[0][1] == 'pending'
    assert callback.inbox_path().stat().st_mode & 0o777 == 0o600


def test_unsigned_tampered_invalid_and_oversized_rejected(setup):
    client, key = setup
    assert client.post(callback.PATH, json={}).status_code == 412
    assert client.post(callback.PATH, content=b'{} ', headers=signed(key, b'{}')).status_code == 412
    assert client.post(callback.PATH, content=b'{}', headers=signed(key, b'{}')).status_code == 400
    assert client.post(callback.PATH, content=b'x' * (callback.MAX_BODY + 1)).status_code == 413
    assert not callback.inbox_path().exists()


def test_key_outage_requests_redelivery(setup, monkeypatch):
    client, key = setup
    def unavailable(*args):
        raise callback.EbayError('private upstream information')
    monkeypatch.setattr(callback, 'public_key', unavailable)
    response = client.post(callback.PATH, content=b'{}', headers=signed(key, b'{}'))
    assert response.status_code == 503
    assert 'private upstream' not in response.text
    assert not callback.inbox_path().exists()
