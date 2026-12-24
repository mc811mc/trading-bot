"""Research eligibility only. This never authorizes trading or settled-cash use."""
from datetime import UTC,datetime,timedelta
import re
from app.storage.db import DEFAULT_SYMBOLS,connect,validate_symbol
from app.market_data.models import stamp
from app.market_data.provider import DataError


def evaluate(asset):
    def value(name):
        v=getattr(asset,name,None)
        return getattr(v,'value',v)
    if value('symbol') not in DEFAULT_SYMBOLS:
        return False,'not_in_reviewed_research_universe'
    if value('asset_class')!='us_equity' or value('status')!='active' or value('tradable') is not True:
        return False,'provider_ineligible'
    if value('exchange') not in {'NYSE','NASDAQ','ARCA','AMEX','BATS'}:
        return False,'unsupported_exchange'
    name=value('name')
    if not name or re.search(r'\b(leveraged|inverse|ultra|ultrapro|short|[2-9]x)\b',name,re.I):
        return False,'unverified_or_prohibited_product'
    return True,'provider_active_reviewed_universe'


def refresh_assets(path,provider,*,now=None):
    checked=stamp(now or datetime.now(UTC))
    records=provider.assets()
    results={symbol:(False,'provider_asset_missing') for symbol in DEFAULT_SYMBOLS}
    seen=set()
    for asset in records:
        if asset.symbol in results:
            if asset.symbol in seen: raise DataError('Duplicate provider asset identity.')
            seen.add(asset.symbol)
            results[asset.symbol]=evaluate(asset)
    with connect(path) as c:
        c.execute('DELETE FROM assets')
        c.executemany('INSERT INTO assets VALUES (?,?,?,?)',
                      [(s,int(ok),reason,checked) for s,(ok,reason) in results.items()])
    return results


def require_eligible(path,symbols,*,now=None):
    now=now or datetime.now(UTC)
    with connect(path,readonly=True) as c:
        for symbol in symbols:
            symbol=validate_symbol(symbol)
            row=c.execute('SELECT * FROM assets WHERE symbol=?',(symbol,)).fetchone()
            if (row is None or not row['eligible'] or
                not timedelta(0)<=now-datetime.fromisoformat(row['checked_at'])<=timedelta(hours=24)):
                raise DataError('Research asset eligibility missing, denied or stale. Refresh asset validation.')
