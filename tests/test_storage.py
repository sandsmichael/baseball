import pandas as pd


def test_roundtrip(store):
    df = pd.DataFrame({'a': [1, 2], 'b': ['x', 'y']})
    assert store.load('src', 'ds', 2024) is None
    assert not store.exists('src', 'ds', 2024)
    path = store.save('src', 'ds', 2024, df)
    assert path == store.root / 'src' / 'ds' / '2024.pkl'
    pd.testing.assert_frame_equal(store.load('src', 'ds', 2024), df)
    assert store.updated_at('src', 'ds', 2024) is not None
    assert store.keys('src', 'ds') == ['2024']


def test_manifest_and_delete(store):
    store.save('fangraphs', 'batting', 2023, pd.DataFrame({'a': range(5)}))
    store.save('savant', 'sprint_speed', 2024, pd.DataFrame({'a': [1], 'b': [2]}))
    m = store.manifest()
    assert list(m.columns) == ['source', 'dataset', 'key', 'rows', 'cols', 'bytes', 'updated']
    assert m.set_index('dataset').loc['batting', 'rows'] == 5
    assert m.set_index('dataset').loc['sprint_speed', 'cols'] == 2
    assert store.delete('fangraphs', 'batting', 2023)
    assert not store.delete('fangraphs', 'batting', 2023)
    assert len(store.manifest()) == 1


def test_empty_manifest(store):
    assert store.manifest().empty
