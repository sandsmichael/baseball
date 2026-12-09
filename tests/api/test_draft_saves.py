from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.routers import draft
from bball.fantasy.draft_saves import list_saves, write_save
from bball.storage import DataStore


@pytest.fixture
def client(data, monkeypatch):
    monkeypatch.setattr(draft, 'get_data', lambda: data)
    with TestClient(app) as client:
        yield client


def payload(name='First version', context='bat:atc:2026'):
    return dict(name=name, context=context, order=['30', '10', '20'])


def test_create_multiple_versions_and_persist_pickle(client, data):
    first = client.post('/api/fantasy/draft/saves', json=payload())
    assert first.status_code == 201
    saved = first.json()
    assert saved['name'] == 'First version' and saved['revision'] == 1
    assert client.post('/api/fantasy/draft/saves', json=payload('Second version')).status_code == 201
    assert client.post('/api/fantasy/draft/saves', json=payload('Pitchers', 'pit:atc:2026')).status_code == 201
    result = client.get('/api/fantasy/draft/saves', params={'context': 'bat:atc:2026'}).json()['saves']
    assert {s['name'] for s in result} == {'First version', 'Second version'}
    frame = pd.read_pickle(data.store.path('fantasy', 'draft_orders', 'saves'))
    assert len(frame) == 3 and frame.loc[0, 'order'] == ['30', '10', '20']
    # A newly created store sees the same records (not an in-process cache).
    assert len(list_saves(DataStore(data.store.root), 'bat:atc:2026')) == 2


def test_update_rename_delete_and_conflicts(client):
    saved = client.post('/api/fantasy/draft/saves', json=payload()).json()
    url = f'/api/fantasy/draft/saves/{saved["id"]}'
    updated = client.put(url, json=dict(name=saved['name'], revision=1, order=['10', '20', '30']))
    assert updated.status_code == 200 and updated.json()['revision'] == 2
    assert updated.json()['created_at'] == saved['created_at']
    assert client.put(url, json=dict(name='Stale', revision=1)).status_code == 409
    assert client.delete(url, params={'revision': 1}).status_code == 409
    renamed = client.put(url, json=dict(name='  Renamed  ', revision=2)).json()
    assert renamed['name'] == 'Renamed' and renamed['order'] == ['10', '20', '30']
    assert client.post('/api/fantasy/draft/saves', json=payload('renamed')).status_code == 409
    assert client.delete(url, params={'revision': 3}).status_code == 204
    assert client.get('/api/fantasy/draft/saves', params={'context': 'bat:atc:2026'}).json() == {'saves': []}
    assert client.delete(url, params={'revision': 3}).status_code == 404
    assert client.put(url, json=dict(name='Gone', revision=3)).status_code == 404


@pytest.mark.parametrize('changes', [{'name': '  '}, {'name': 'x'*101}, {'order': []},
                                     {'order': ['1', '1']}, {'order': ['']}, {'context': ''}])
def test_invalid_save_requests(client, changes):
    assert client.post('/api/fantasy/draft/saves', json={**payload(), **changes}).status_code == 422


def test_names_and_context_are_data_not_paths(client, data):
    assert client.post('/api/fantasy/draft/saves', json=payload('../name', '../../elsewhere')).status_code == 201
    assert data.store.keys('fantasy', 'draft_orders') == ['saves']
    assert client.put('/api/fantasy/draft/saves/not-a-uuid', json=dict(name='x', revision=1)).status_code == 422


def test_concurrent_saves_do_not_lose_versions(data):
    def save(i):
        return write_save(DataStore(data.store.root), name=f'Version {i}', context='bat', order=[str(i)])
    with ThreadPoolExecutor(max_workers=5) as executor:
        list(executor.map(save, range(15)))
    assert len(list_saves(data.store, 'bat')) == 15
