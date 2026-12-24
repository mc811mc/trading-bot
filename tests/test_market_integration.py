import json
from datetime import date,timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit,parse_qs
import pytest
from requests import Response
from requests.adapters import HTTPAdapter
from streamlit.testing.v1 import AppTest
from app.config import ConfigError
from app.market_data.provider import Provider
from app.market_data.cli import main,csv_text
from app.storage.db import initialize,connect
from test_market_data import T


def test_sdk_pagination_half_open_and_explicit_feed(monkeypatch,tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('APCA_API_KEY_ID','test-key')
    monkeypatch.setenv('APCA_API_SECRET_KEY','test-secret')
    calls=[]
    def send(adapter,request,**kwargs):
        fields=parse_qs(urlsplit(request.url).query);calls.append(fields)
        assert request.method=='GET'
        assert fields['feed']==['iex'] and fields['adjustment']==['raw'] and fields['asof']==['-']
        assert fields['end'][0].startswith('2026-11-25T15:01:59.999999')
        i=len(calls)-1
        payload={'bars':{'SPY':[{'t':(T+timedelta(minutes=i)).isoformat(),'o':100,'h':101,'l':99,'c':100,'v':10,'n':2,'vw':100}]},'next_page_token':'next' if i==0 else None}
        response=Response();response.status_code=200;response._content=json.dumps(payload).encode();response._content_consumed=True
        return response
    monkeypatch.setattr(HTTPAdapter,'send',send)
    provider=Provider();provider._adapter.wait=lambda _:None
    try: bars=provider.bars('SPY',T,T+timedelta(minutes=2),'iex','raw')
    finally: provider.close()
    assert len(bars)==2 and calls[1]['page_token']==['next']


def test_live_configuration_blocks_market_client(monkeypatch,tmp_path):
    monkeypatch.chdir(tmp_path);monkeypatch.setenv('APCA_API_BASE_URL','https://api.alpaca.markets')
    with patch('app.market_data.provider.StockHistoricalDataClient') as client:
        with pytest.raises(ConfigError): Provider()
        client.assert_not_called()


def test_offline_cli_and_csv(tmp_path,capsys):
    path=str(tmp_path/'db')
    assert main(['--db',path,'init'])==0
    assert main(['--db',path,'coverage'])==0
    assert '"coverage": []' in capsys.readouterr().out
    assert 'iex,raw' in csv_text([dict(feed='iex',adjustment='raw',complete=False)])


def test_market_dashboard_empty_and_network_failure(tmp_path,monkeypatch):
    monkeypatch.setenv('QUANTBOT_DATA_DB',str(tmp_path/'db'))
    file=Path(__file__).resolve().parents[1]/'dashboard'/'market_data.py'
    with patch('dashboard.market_data.Provider',side_effect=ConfigError('Missing credentials.')):
        app=AppTest.from_file(str(file),default_timeout=10).run()
        assert not app.exception
        assert any('No bars stored' in message.value for message in app.info)
        # AppTest executes the file under __main__, so patch the defining import too.
    with patch('app.market_data.provider.Provider',side_effect=ConfigError('Missing credentials.')):
        app=AppTest.from_file(str(file),default_timeout=10).run()
        next(b for b in app.button if b.label=='Download selected history').click().run()
        assert not app.exception and 'Missing credentials.' in app.error[0].value


def test_market_dashboard_stored_bars_and_export(tmp_path,monkeypatch):
    from datetime import datetime,UTC
    from alpaca.trading.models import Calendar
    from app.market_data.sessions import sync_calendar
    from app.storage.market import save_bars
    from test_market_data import bar
    p=tmp_path/'db';initialize(p)
    monkeypatch.setenv('QUANTBOT_DATA_DB',str(p))
    sync_calendar(p,SimpleNamespace(calendar=lambda *a:[Calendar(date='2026-11-25',open='09:30',close='16:00')]),date(2026,11,25),date(2026,11,25))
    with connect(p) as c:save_bars(c,[bar()])
    file=Path(__file__).resolve().parents[1]/'dashboard'/'market_data.py'
    app=AppTest.from_file(str(file),default_timeout=10).run()
    app.date_input[0].set_value(date(2026,11,25))
    app.date_input[1].set_value(date(2026,11,26)).run()
    assert not app.exception
    tables=[table.value for table in app.dataframe if 'New York' in table.value.columns]
    assert len(tables)==1 and tables[0].iloc[0]['Seoul'].endswith('+09:00')
    assert len(app.get('download_button'))==1
