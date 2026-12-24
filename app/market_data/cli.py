"""Run with python -m app.market_data.cli --help. No order endpoints exist here."""
import argparse
import csv
from datetime import UTC,date,datetime,timedelta
import io
import json
import logging
from pathlib import Path
import signal
import sqlite3
import threading

from app.config import ConfigError
from app.logging_setup import configure_logging
from app.market_data.analysis import aggregate,quality,TIMEFRAMES
from app.market_data.collector import Collector
from app.market_data.download import download
from app.market_data.eligibility import refresh_assets,require_eligible
from app.market_data.models import utc
from app.market_data.provider import Provider,DataError
from app.market_data.sessions import sync_calendar,NEW_YORK
from app.storage.db import initialize,connect,set_symbol,watchlist,DEFAULT_SYMBOLS
from app.storage.market import coverage,read_bars

DEFAULT_DB='data/market.sqlite3'


def instant(value):
    try: return utc(datetime.fromisoformat(value.replace('Z','+00:00')))
    except ValueError: raise argparse.ArgumentTypeError('Use an ISO timestamp with timezone, such as 2026-11-27T14:30:00Z.') from None


def csv_text(rows):
    if not rows: return ''
    output=io.StringIO(newline='')
    writer=csv.DictWriter(output,fieldnames=list(rows[0]))
    writer.writeheader();writer.writerows(rows)
    return output.getvalue()


def calendars_for_range(path,provider,start,end):
    day=start.astimezone(NEW_YORK).date()
    last=(end-timedelta(microseconds=1)).astimezone(NEW_YORK).date()
    while day<=last:
        stop=min(last,day+timedelta(days=366))
        sync_calendar(path,provider,day,stop)
        day=stop+timedelta(days=1)


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',default=DEFAULT_DB)
    sub=p.add_subparsers(dest='command',required=True)
    for command in ('init','coverage','validate-assets','backup'):
        sub.add_parser(command)
    collector=sub.add_parser('collect')
    collector.add_argument('--duration',type=int,help='Stop after this many seconds (bounded verification run).')
    w=sub.add_parser('watchlist');w.add_argument('--symbol',choices=DEFAULT_SYMBOLS);w.add_argument('--disable',action='store_true')
    cal=sub.add_parser('calendar');cal.add_argument('--start',type=date.fromisoformat,required=True);cal.add_argument('--end',type=date.fromisoformat,required=True)
    for command in ('download','quality','export'):
        item=sub.add_parser(command)
        item.add_argument('--symbol',choices=DEFAULT_SYMBOLS,required=True)
        item.add_argument('--start',type=instant,required=True);item.add_argument('--end',type=instant,required=True)
        item.add_argument('--feed',choices=['iex','sip'],default='iex')
        item.add_argument('--adjustment',choices=['raw','split','dividend','all'],default='raw')
        if command=='download': item.add_argument('--refresh',action='store_true')
        if command=='export':
            item.add_argument('--timeframe',choices=list(TIMEFRAMES),default='1Min')
            item.add_argument('--session',choices=['regular','pre_market','after_hours'],default='regular')
    return p


def main(argv=None):
    args=parser().parse_args(argv)
    configure_logging()
    provider=None
    try:
        initialize(args.db)
        if args.command=='init': print('Database initialized. No network requests made.');return 0
        if args.command=='coverage':
            with connect(args.db,readonly=True) as c:
                print(json.dumps({'coverage':coverage(c),'downloads':[dict(r) for r in c.execute('SELECT * FROM downloads')],
                                  'worker':[dict(r) for r in c.execute('SELECT * FROM worker')]},indent=2))
            return 0
        if args.command=='backup':
            target=Path('data/backups')/('market-'+datetime.now(UTC).strftime('%Y%m%dT%H%M%S%f')+'.sqlite3')
            target.parent.mkdir(parents=True,exist_ok=True)
            with connect(args.db,readonly=True) as source,sqlite3.connect(target) as dest: source.backup(dest)
            print(str(target));return 0
        if args.command in {'quality','export'}:
            with connect(args.db,readonly=True) as c:
                rows=read_bars(c,args.symbol,args.start,args.end,args.feed,args.adjustment)
                if args.command=='quality': print(json.dumps(quality(c,rows,args.start,args.end),indent=2));return 0
                rows=aggregate(c,rows,args.timeframe,args.session)
            target=Path('data/exports')/f'{args.symbol}-{args.feed}-{args.adjustment}-{args.timeframe}-{datetime.now(UTC):%Y%m%dT%H%M%S%f}.csv'
            target.parent.mkdir(parents=True,exist_ok=True);target.write_text(csv_text(rows),encoding='utf-8')
            print(f'Exported {len(rows)} bars to {target}');return 0
        if args.command=='watchlist' and (not args.symbol or args.disable):
            with connect(args.db) as c:
                if args.symbol: set_symbol(c,args.symbol,False)
                print(json.dumps(watchlist(c),indent=2))
            return 0
        provider=Provider()
        if args.command=='validate-assets': print(json.dumps(refresh_assets(args.db,provider),indent=2))
        elif args.command=='calendar': sync_calendar(args.db,provider,args.start,args.end);print('Calendar cached.')
        elif args.command=='watchlist':
            refresh_assets(args.db,provider);require_eligible(args.db,[args.symbol])
            with connect(args.db) as c: set_symbol(c,args.symbol,True)
            print('Research monitoring enabled.')
        elif args.command=='download':
            refresh_assets(args.db,provider);require_eligible(args.db,[args.symbol])
            calendars_for_range(args.db,provider,args.start,args.end)
            job=download(args.db,provider,args.symbol,args.start,args.end,args.feed,args.adjustment,refresh=args.refresh)
            print(f'Download job complete: {job}. Inspect coverage and quality separately.')
        elif args.command=='collect':
            stop=threading.Event()
            for signum in (signal.SIGINT,signal.SIGTERM): signal.signal(signum,lambda *_:stop.set())
            if args.duration is not None and args.duration<=0:
                raise ValueError('Duration must be positive.')
            timer=threading.Timer(args.duration,stop.set) if args.duration else None
            if timer:timer.start()
            try: Collector(args.db,provider).run(stop)
            finally:
                if timer:timer.cancel()
        return 0
    except (ConfigError,DataError) as error:
        print(str(error));return 1
    except Exception:
        # SQLite, SDK and validation exceptions can contain payloads or local paths.
        logging.getLogger(__name__).error('market_data_operation_failed')
        print('Operation failed. Check inputs, database permissions and configuration. No credentials were logged.')
        return 1
    finally:
        if provider: provider.close()


if __name__=='__main__':
    raise SystemExit(main())
