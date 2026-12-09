"""Player-name normalization and position helpers shared by Yahoo and FanGraphs joins."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

PITCHER_POSITIONS = frozenset({'SP', 'RP', 'P'})

_SUFFIX_RE = re.compile(r'\s*\((batter|pitcher)\)')
_GEN_RE = re.compile(r'\s+(jr|sr|ii|iii|iv)$')


def norm_name(name: Any) -> str:
    """Join key for player names across sources.

    Lowercases, strips accents, Yahoo's Ohtani ``(Batter)``/``(Pitcher)`` suffix,
    periods, and generational suffixes (Jr., II, ...).
    """
    s = _SUFFIX_RE.sub('', str(name).lower())
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r'\s+', ' ', s.replace('.', '')).strip()
    return _GEN_RE.sub('', s)


def position_set(positions: Any) -> set[str]:
    """``'SP,RP'`` → ``{'SP', 'RP'}``."""
    return {p.strip() for p in str(positions).split(',') if p.strip()}


def is_pitcher(positions: Any) -> bool:
    """True if any listed position is a pitching position."""
    return bool(position_set(positions) & PITCHER_POSITIONS)


def player_role(positions: Any) -> str:
    """``'sp'``, ``'rp'`` or ``'batter'`` — SPs and RPs are never compared against each other."""
    pos = position_set(positions)
    if 'SP' in pos:
        return 'sp'
    if pos & {'RP', 'P'}:
        return 'rp'
    return 'batter'
