"""Collect one /499 price observation per current top-100 prospect via the local API."""
import argparse
import logging

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def collect(base_url: str) -> int:
    log = logging.getLogger(__name__)
    failures = 0
    with requests.Session() as session:
        # The API process can still be starting after systemd marks it active.
        adapter = HTTPAdapter(max_retries=Retry(total=5, connect=5, read=0, status=0, backoff_factor=1))
        session.mount('http://', adapter)
        session.mount('https://', adapter)
        response = session.get(f'{base_url}/api/collectables/prospect-cards', timeout=180)
        response.raise_for_status()
        board = response.json()
        players = board['rows']
        for index, player in enumerate(players, 1):
            try:
                response = session.get(
                    f'{base_url}/api/collectables/prospect-cards/{requests.utils.quote(str(player["prospect_id"]), safe="")}',
                    params={'season': board['season']}, timeout=600)
                response.raise_for_status()
                snapshot = response.json()['median_499']
                log.info('%d/%d %s: raw=%s (%s listings), PSA9=%s (%s listings), PSA10=%s (%s listings)', index, len(players),
                         player['Name'], snapshot['raw']['median'], snapshot['raw']['count'],
                         snapshot['psa9']['median'], snapshot['psa9']['count'],
                         snapshot['psa10']['median'], snapshot['psa10']['count'])
            except (requests.RequestException, ValueError, KeyError):
                failures += 1
                log.exception('Collection failed for %s; continuing with remaining players', player['Name'])
    log.info('Collection finished: %d succeeded, %d failed', len(players) - failures, failures)
    return failures


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:8020')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    raise SystemExit(1 if collect(args.base_url.rstrip('/')) else 0)
