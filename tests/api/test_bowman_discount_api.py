from api.routers import bowman_discounts as router


def test_full_war_universe_no_playing_time_cutoff(monkeypatch):
    calls = []
    def leaderboard(kind, **kwargs):
        calls.append(kwargs)
        offset = 0 if kind == 'batting' else 1000
        return {'season': 2026, 'rows': [{'IDfg': offset+i, 'Name': f'Player {offset+i}', 'Team': 'X', 'WAR': i/10} for i in range(1, 301)]}
    monkeypatch.setattr(router, 'leaderboard', leaderboard)
    season, players = router.players(2026)
    assert season == 2026 and len(players) == 275
    assert sum(p['leaderboard_kind'] == 'batting' for p in players) == 200
    assert sum(p['leaderboard_kind'] == 'pitching' for p in players) == 75
    assert players[0]['WAR'] == 30
    assert all(c['min_pa'] == c['min_ip'] == 0 for c in calls)


def test_ended_auctions_are_not_visible():
    snapshot = {'rows': [dict(format='auction', end_time='2020-01-01T00:00:00+00:00')], 'valuations': []}
    assert router.visible(snapshot, 0)['rows'] == []


def test_two_way_player_preserves_both_war_ranks(monkeypatch):
    monkeypatch.setattr(router, 'leaderboard', lambda kind, **kwargs: {'season': 2026, 'rows': [{'IDfg': 1, 'Name': 'Two Way', 'WAR': 6 if kind == 'batting' else 4}]})
    _, players = router.players(2026)
    assert len(players) == 1
    assert players[0]['batting_rank'] == players[0]['pitching_rank'] == 1


def test_logo_confirmation_persists_and_requires_current_image(tmp_path, monkeypatch):
    from datetime import datetime, UTC
    from types import SimpleNamespace
    from fastapi import HTTPException
    from bball.storage import DataStore
    import pytest
    store = DataStore(tmp_path)
    monkeypatch.setattr(router, 'get_data', lambda: SimpleNamespace(store=store))
    row = dict(item_id='card', card_type='topps-rookie', title='2025 Topps Jane Doe RC Auto /499 PSA 9',
               image_url='https://example.com/card.jpg', card_review={'expected_year': 2024}, format='auction', end_time='2099-01-01T00:00:00+00:00')
    snapshot = dict(fetched_at=datetime.now(UTC).isoformat(), rows=[row], valuations=[])
    router.market.save(store, '1', 2026, snapshot, [])
    confirm = router.LogoConfirmation(item_id='card', image_url=row['image_url'], confirmed=True)
    result = router.confirm_logo('1', confirm, 2026)
    assert result['rows'][0]['card_review']['rc_logo_verified']
    assert router.market.read_all(store, 2026)['1']['rows'][0]['card_review']['rc_logo_verified']
    # Concurrent/new snapshots cannot discard the separately saved confirmation.
    router.market.save(store, '1', 2026, snapshot, [])
    assert router.market.read_all(store, 2026)['1']['rows'][0]['card_review']['rc_logo_verified']
    confirm.confirmed = False
    assert not router.confirm_logo('1', confirm, 2026)['rows'][0]['card_review']['rc_logo_verified']
    confirm.image_url = 'https://example.com/other.jpg'
    with pytest.raises(HTTPException) as exc:
        router.confirm_logo('1', confirm, 2026)
    assert exc.value.status_code == 409


def test_board_uses_durable_history_and_filters_without_provider_calls(tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta
    from types import SimpleNamespace
    from bball.storage import DataStore
    from bball.collectables import market_history as history
    store=DataStore(tmp_path);now=datetime.now(UTC)
    player=dict(prospect_id='1',Name='Jane Doe',WAR=5,leaderboard_kind='batting',overall_rank=1)
    monkeypatch.setattr(router,'get_data',lambda:SimpleNamespace(store=store))
    monkeypatch.setattr(router,'players',lambda season=None:(2026,[player]))
    row=dict(item_id='a',title='2024 Topps Chrome Jane Doe RC Auto /499 PSA 9 #RA-JD',format='auction',price=10,shipping=None,currency='USD',end_time=(now+timedelta(hours=2)).isoformat())
    snapshot=dict(player=player,rows=[row],valuations=[],fetched_at=now.isoformat())
    router.market.save(store,'1',2026,snapshot,[])
    ident=dict(card_type='topps-rookie',set_name='Topps Chrome',parallel='refractor',year=2024,grade=9,issue='RAJD')
    sales=[dict(source_provider='ebay_marketplace_insights',observation_kind='confirmed_sale',item_id=str(i),sold_price=i*10,currency='USD',sold_at=(now-timedelta(days=i)).isoformat(),verified_identity=ident) for i in range(1,17)]
    history.import_sales(store,'1',sales)
    board=router.board(2026,12,30,0,'database')
    assert board['rows'][0]['scan']['valuations'][0]['count']==16
    assert board['rows'][0]['scan']['rows'][0]['candidate']
    filtered=router.board(2026,12,30,5,'database')['rows'][0]['scan']
    assert filtered['valuations'][0]['count']==5
    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        router.board(2026,12,30,5,'psa')
