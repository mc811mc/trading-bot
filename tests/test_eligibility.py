from types import SimpleNamespace
from datetime import timedelta
import pytest
from app.market_data.eligibility import evaluate,refresh_assets,require_eligible
from app.market_data.provider import DataError
from app.storage.db import initialize
from test_market_data import T


def asset(**changes):
    fields=dict(symbol='SPY',asset_class='us_equity',status='active',tradable=True,exchange='ARCA',name='SPDR S&P 500 ETF')
    fields.update(changes)
    return SimpleNamespace(**fields)


@pytest.mark.parametrize('changes',[{'symbol':'TQQQ'},{'asset_class':'crypto'},{'tradable':False},
                                   {'status':'inactive'},{'exchange':'OTC'},{'name':'3x leveraged fund'}])
def test_reject_ineligible(changes): assert not evaluate(asset(**changes))[0]


def test_validation_expires_and_missing_assets_fail(tmp_path):
    p=tmp_path/'db';initialize(p)
    refresh_assets(p,SimpleNamespace(assets=lambda:[asset()]),now=T)
    require_eligible(p,['SPY'],now=T)
    with pytest.raises(DataError): require_eligible(p,['SPY'],now=T+timedelta(hours=25))
    with pytest.raises(DataError): require_eligible(p,['AAPL'],now=T)
