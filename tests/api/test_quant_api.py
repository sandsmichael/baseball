import pandas as pd
from fastapi.testclient import TestClient

from api.main import app
from api.routers import quant
from api.cache import cache


def test_quant_api_validates_and_uses_only_local_store(data, monkeypatch):
    frame = pd.DataFrame({'IDfg': [1], 'Name': ['Test'], 'WAR': [1], 'PA': [500]})
    data.store.save('fangraphs', 'batting', 2015, frame)
    monkeypatch.setattr(quant, 'get_data', lambda: data)
    cache.clear()
    with TestClient(app) as client:
        response = client.get('/api/research/quant/breakout')
        assert response.status_code == 200
        body = response.json()
        assert body['base_season'] == 2015 and body['target_season'] == 2016
        assert body['status'] == 'insufficient_history'
        assert body['available_seasons'] == [2015]
        assert client.get('/api/research/quant/unknown').status_code == 422
        assert client.get('/api/research/quant/breakout?neighbors=0').status_code == 422
        assert client.get('/api/research/quant/breakout?season=2020').status_code == 422
        assert client.get('/api/research/quant/breakout?season=1800').status_code == 422
        assert client.get('/api/research/quant/breakout?season=2014').status_code == 404
