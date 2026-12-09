"""Project-wide settings: paths, season, HTTP identity, cache freshness, secrets."""
import os
import re
from datetime import date, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get('BBALL_DATA_DIR', REPO_ROOT / 'data'))
SECRETS_DIR = Path(os.environ.get('BBALL_SECRETS_DIR', REPO_ROOT / 'secrets'))

CURRENT_SEASON = date.today().year

# FanGraphs sits behind Cloudflare, which challenges browser User-Agents sent from
# non-browser TLS clients. An honest library UA is served normally.
USER_AGENT = 'bball/0.1 (+python-requests)'

# Current-season data older than this is re-fetched on read.
STALE_AFTER = timedelta(hours=float(os.environ.get('BBALL_STALE_HOURS', 12)))


ENV_FILE = REPO_ROOT / '.env'
_ENV_LINE = re.compile(r'(\w+)\s*[:=]\s*"?([^"\n]+)"?')


def parse_env(text: str) -> dict[str, str]:
    """Parse ``Key: "Value"`` / ``KEY=value`` lines into a dict."""
    out = {}
    for line in text.splitlines():
        m = _ENV_LINE.match(line.strip())
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def secret(*names: str) -> str | None:
    """First of ``names`` set in the environment or the repo ``.env`` (case-insensitive), else None."""
    file_env = {k.lower(): v for k, v in parse_env(ENV_FILE.read_text()).items()} if ENV_FILE.exists() else {}
    for name in names:
        if value := os.environ.get(name) or file_env.get(name.lower()):
            return value
    return None
