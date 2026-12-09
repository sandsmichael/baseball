"""Command line: ``python -m bball {status,fetch,backfill}``."""
import argparse
import logging

from bball import config
from bball.data import DATASETS, BaseballData, parse_seasons
from bball.retrievers.fangraphs import PROJECTION_SYSTEMS, STATS


def _status(data: BaseballData, _: argparse.Namespace) -> None:
    manifest = data.store.manifest()
    if manifest.empty:
        print(f'store at {data.store.root} is empty')
        return
    summary = manifest.groupby(['source', 'dataset']).agg(
        files=('key', 'size'), first=('key', 'min'), last=('key', 'max'),
        rows=('rows', 'sum'), mb=('bytes', lambda b: round(b.sum() / 1e6, 1)), updated=('updated', 'max'))
    print(summary.to_string())
    print(f'\n{len(manifest)} files, {manifest["bytes"].sum() / 1e9:.2f} GB in {data.store.root}')


def _fetch(data: BaseballData, args: argparse.Namespace) -> None:
    if args.dataset == 'player_ids':
        print(f'{len(data.player_ids(refresh=args.refresh))} players')
    elif args.dataset == 'projections':
        for system in PROJECTION_SYSTEMS:
            for kind in STATS:
                try:
                    print(f'{system} {kind}: {len(data.projections(kind, system, refresh=args.refresh))} rows')
                except Exception as exc:
                    print(f'{system} {kind}: failed ({exc})')
    else:
        seasons = parse_seasons(args.seasons, config.CURRENT_SEASON)
        result = data.backfill(seasons[0], seasons[-1], [args.dataset], sleep=0, refresh=args.refresh)
        print(result.to_string(index=False))


def _backfill(data: BaseballData, args: argparse.Namespace) -> None:
    result = data.backfill(args.start, args.end, args.datasets.split(','), sleep=args.sleep, refresh=args.refresh)
    errors = result[result['status'] != 'ok']
    print(f'{len(result)} dataset-seasons, {int(result["fetched"].sum())} fetched, {len(errors)} errors')
    if not errors.empty:
        print(errors.to_string(index=False))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog='bball', description='Baseball data store.')
    parser.add_argument('-v', '--verbose', action='store_true', help='debug logging')
    sub = parser.add_subparsers(dest='command', required=True)

    sub.add_parser('status', help='summarize the local store')

    fetch = sub.add_parser('fetch', help='fetch one dataset into the store')
    fetch.add_argument('dataset', metavar='DATASET', choices=[*DATASETS, 'player_ids', 'projections'],
                       help=f'one of: {", ".join([*DATASETS, "player_ids", "projections"])}')
    fetch.add_argument('--seasons', default=str(config.CURRENT_SEASON), help='e.g. 2024 or 2020-2024')
    fetch.add_argument('--refresh', action='store_true', help='re-fetch even if stored')

    backfill = sub.add_parser('backfill', help='bulk fill seasons for several datasets')
    backfill.add_argument('--start', type=int, required=True)
    backfill.add_argument('--end', type=int, default=config.CURRENT_SEASON)
    backfill.add_argument('--datasets', default='batting,pitching,team_batting,team_pitching',
                          help=f'comma separated: {",".join(DATASETS)}')
    backfill.add_argument('--sleep', type=float, default=2.0, help='seconds to pause after each fetch')
    backfill.add_argument('--refresh', action='store_true', help='re-fetch even if stored')

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    handlers = {'status': _status, 'fetch': _fetch, 'backfill': _backfill}
    handlers[args.command](BaseballData(), args)
