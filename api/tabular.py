"""Server-side filter / sort / paginate for browsing raw DataFrames.

Column filter syntax (one string per column):

- numeric columns: ``>5``, ``>=5``, ``<5``, ``<=5``, ``=5`` (or bare ``5``), ``!=5``, ``5..10`` (inclusive range)
- text columns: ``abc`` (contains, case-insensitive), ``=abc`` (exact), ``!abc`` (does not contain)
- boolean columns: ``true`` / ``false``

The global ``q`` search matches text columns (contains, case-insensitive).
"""
import re
from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import HTTPException

from .serializers import records

_COMPARE = re.compile(r'^(>=|<=|!=|>|<|=)?\s*(-?[\d.]+(?:e-?\d+)?)$', re.IGNORECASE)
_RANGE = re.compile(r'^(-?[\d.]+)\s*\.\.\s*(-?[\d.]+)$')


@lru_cache(maxsize=8)
def _read(path: str, mtime: float) -> pd.DataFrame:  # mtime keys the cache to the file version
    return pd.read_pickle(path)


def load(path: Path) -> pd.DataFrame:
    """Unpickle ``path``, reusing recently read files until they change on disk."""
    return _read(str(path), path.stat().st_mtime)


def dtype(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return 'bool'
    if pd.api.types.is_integer_dtype(series):
        return 'int'
    if pd.api.types.is_numeric_dtype(series):
        return 'float'
    if pd.api.types.is_datetime64_any_dtype(series):
        return 'datetime'
    return 'str'


def _text(series: pd.Series) -> pd.Series:
    return series.astype('string').str.lower()


def column_mask(series: pd.Series, expr: str) -> pd.Series:
    """Boolean mask for one column filter expression (see module docstring)."""
    expr = expr.strip()
    kind = dtype(series)
    if kind == 'bool':
        return series.astype('boolean') == (expr.lower() in ('true', '1', 'yes', 'y'))
    if kind in ('int', 'float'):
        if m := _RANGE.match(expr):
            return series.between(float(m.group(1)), float(m.group(2)))
        if m := _COMPARE.match(expr):
            op, value = m.group(1) or '=', float(m.group(2))
            ops = {'>': series.gt, '>=': series.ge, '<': series.lt, '<=': series.le, '=': series.eq, '!=': series.ne}
            return ops[op](value)
        raise HTTPException(422, f'{series.name}: use >, >=, <, <=, =, != or a..b with a number')
    text = _text(series)
    if expr.startswith('='):
        return text == expr[1:].strip().lower()
    if expr.startswith('!'):
        return ~text.str.contains(expr[1:].strip().lower(), regex=False).fillna(False)
    return text.str.contains(expr.lower(), regex=False).fillna(False)


def query(df: pd.DataFrame, *, q: str | None = None, filters: dict[str, str] | None = None,
          sort: str | None = None, desc: bool = False, page: int = 0, page_size: int = 25) -> dict:
    """Filter, sort and slice ``df``; returns columns (with dtypes), counts and one page of rows."""
    mask = pd.Series(True, index=df.index)
    if q:
        text_cols = [c for c in df.columns if dtype(df[c]) == 'str']
        hits = pd.Series(False, index=df.index)
        for c in text_cols:
            hits |= _text(df[c]).str.contains(q.lower(), regex=False).fillna(False)
        mask &= hits
    for column, expr in (filters or {}).items():
        if column not in df.columns:
            raise HTTPException(422, f'unknown column {column!r}')
        if expr.strip():
            mask &= column_mask(df[column], expr).fillna(False).astype(bool)
    out = df[mask]
    if sort:
        if sort not in df.columns:
            raise HTTPException(422, f'unknown sort column {sort!r}')
        out = out.sort_values(sort, ascending=not desc, na_position='last', kind='stable')
    start = page * page_size
    return {
        'columns': [{'key': str(c), 'dtype': dtype(df[c])} for c in df.columns],
        'total': len(df),
        'filtered': len(out),
        'page': page,
        'page_size': page_size,
        'rows': records(out.iloc[start:start + page_size].reset_index(drop=True)),
    }
