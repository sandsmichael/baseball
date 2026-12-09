"""DataStore: a directory of pickled DataFrames laid out as ``<source>/<dataset>/<key>.pkl``."""
import json
import os
from datetime import datetime
from pathlib import Path

import pandas as pd

from bball import config


class DataStore:
    """Read/write DataFrames under ``root`` (defaults to ``config.DATA_DIR``).

    Each ``<key>.pkl`` has a ``<key>.json`` sidecar holding its shape so the
    manifest can be built without unpickling every file.
    """

    def __init__(self, root: Path | str | None = None):
        self.root = Path(root or config.DATA_DIR)

    def path(self, source: str, dataset: str, key: str | int) -> Path:
        """Location of the pickle for ``source/dataset/key``."""
        return self.root / source / dataset / f'{key}.pkl'

    def exists(self, source: str, dataset: str, key: str | int) -> bool:
        return self.path(source, dataset, key).exists()

    def load(self, source: str, dataset: str, key: str | int) -> pd.DataFrame | None:
        """Return the stored frame, or None if it has never been saved."""
        path = self.path(source, dataset, key)
        return pd.read_pickle(path) if path.exists() else None

    def save(self, source: str, dataset: str, key: str | int, df: pd.DataFrame) -> Path:
        """Atomically write ``df`` (safe against concurrent readers)."""
        path = self.path(source, dataset, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f'.tmp{os.getpid()}')
        df.to_pickle(tmp)
        os.replace(tmp, path)
        path.with_suffix('.json').write_text(json.dumps({'rows': len(df), 'cols': df.shape[1]}))
        return path

    def updated_at(self, source: str, dataset: str, key: str | int) -> datetime | None:
        """Modification time of the stored file, or None if missing."""
        path = self.path(source, dataset, key)
        return datetime.fromtimestamp(path.stat().st_mtime) if path.exists() else None

    def delete(self, source: str, dataset: str, key: str | int) -> bool:
        """Remove a stored frame; returns whether anything was deleted."""
        path = self.path(source, dataset, key)
        path.with_suffix('.json').unlink(missing_ok=True)
        if not path.exists():
            return False
        path.unlink()
        return True

    def keys(self, source: str, dataset: str) -> list[str]:
        """Sorted keys stored for one dataset."""
        return sorted(p.stem for p in (self.root / source / dataset).glob('*.pkl'))

    def manifest(self) -> pd.DataFrame:
        """One row per stored file: source, dataset, key, rows, cols, bytes, updated."""
        rows = []
        for path in sorted(self.root.glob('*/*/*.pkl')):
            meta = path.with_suffix('.json')
            if meta.exists():
                shape = json.loads(meta.read_text())
            else:
                df = pd.read_pickle(path)
                shape = {'rows': len(df), 'cols': df.shape[1]}
            stat = path.stat()
            rows.append({
                'source': path.parent.parent.name, 'dataset': path.parent.name, 'key': path.stem,
                **shape, 'bytes': stat.st_size, 'updated': datetime.fromtimestamp(stat.st_mtime),
            })
        cols = ['source', 'dataset', 'key', 'rows', 'cols', 'bytes', 'updated']
        return pd.DataFrame(rows, columns=cols)
