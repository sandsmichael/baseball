"""Pydantic request bodies."""
from pydantic import BaseModel, Field


class AddRequest(BaseModel):
    player: str
    drop: str | None = None
    faab: int | None = None


class DropRequest(BaseModel):
    player: str


class PlayerRequest(BaseModel):
    player: str


class TradeRequest(BaseModel):
    give: list[str]
    receive: list[str]
    team: str


class MoveRequest(BaseModel):
    player: str
    position: str
    date: str | None = None


class SwapRequest(BaseModel):
    player1: str
    player2: str


class RefreshRequest(BaseModel):
    dataset: str = Field(description="A BaseballData dataset (e.g. 'batting', 'statcast_batting') or 'projections'")
    seasons: int | str | list[int] | None = Field(None, description="2024, '2020-2024' or [2022, 2024]")
    system: str | None = Field(None, description="Projection system when dataset='projections' (default: all)")
