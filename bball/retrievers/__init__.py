"""Source retrievers. Each module fetches and normalizes one source; none of them cache."""
import pandas as pd


def coerce_numeric(df: pd.DataFrame) -> pd.DataFrame:
    """Convert object columns that hold only numbers/None into numeric dtypes."""
    for col in df.columns[df.dtypes == object]:
        try:
            df[col] = pd.to_numeric(df[col])
        except (ValueError, TypeError):
            pass
    return df


def nullable_id(s: pd.Series) -> pd.Series:
    """Parse an id column to nullable Int64, mapping blanks/0/-1 to NA."""
    ids = pd.to_numeric(s, errors='coerce').astype('Int64')
    return ids.where(ids > 0)
