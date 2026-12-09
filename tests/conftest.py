import pytest

from bball import BaseballData, DataStore


@pytest.fixture
def store(tmp_path) -> DataStore:
    return DataStore(tmp_path)


@pytest.fixture
def data(store) -> BaseballData:
    return BaseballData(store=store)
