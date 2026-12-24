"""Local market data management, separate from the paper account snapshot."""
from datetime import UTC,datetime,timedelta
import json
import os
from pathlib import Path
import pandas as pd
import streamlit as st
from app.config import ConfigError
from app.market_data.analysis import TIMEFRAMES,aggregate,quality
from app.market_data.cli import DEFAULT_DB,calendars_for_range,csv_text
from app.market_data.download import download,historical_cutoff
from app.market_data.eligibility import refresh_assets,require_eligible
from app.market_data.provider import Provider,DataError
from app.market_data.sessions import NEW_YORK,SEOUL
from app.storage.db import initialize,connect,watchlist,set_symbol,DEFAULT_SYMBOLS
from app.storage.market import coverage,read_bars


def main():
    st.set_page_config(page_title='Market data',layout='wide')
    st.title('Market data')
    st.caption('Read-only research · Basic IEX coverage is one exchange · No execution approval')
    path=os.environ.get('QUANTBOT_DATA_DB',DEFAULT_DB)
    initialize(path)
    with connect(path,readonly=True) as c:
        inventory=coverage(c)
        watches=watchlist(c)
        workers=[dict(r) for r in c.execute('SELECT * FROM worker')]
        assets=[dict(r) for r in c.execute('SELECT * FROM assets ORDER BY symbol')]
        jobs=[dict(r) for r in c.execute('SELECT symbol,feed,adjustment,start,end,cursor,status FROM downloads ORDER BY updated_at DESC LIMIT 50')]
    st.button('Refresh local data')
    st.subheader('Stored coverage')
    if inventory: st.dataframe(inventory,hide_index=True)
    else: st.info('No bars stored. Download history below or start the independent collector.')
    if workers:
        st.dataframe(workers,hide_index=True)
        heartbeat=datetime.fromisoformat(workers[0]['heartbeat'])
        if datetime.now(UTC)-heartbeat>timedelta(minutes=3): st.warning('Collector heartbeat is old; check the worker terminal.')
    else: st.caption('No collector heartbeat recorded.')
    with st.expander('Watchlist and provider validation'):
        st.dataframe(watches,hide_index=True)
        st.dataframe(assets,hide_index=True)
        symbol_manage=st.selectbox('Monitoring symbol',DEFAULT_SYMBOLS)
        enabled=st.checkbox('Enable monitoring',value=True)
        if st.button('Save monitoring state'):
            provider=None
            try:
                if enabled:
                    provider=Provider();refresh_assets(path,provider);require_eligible(path,[symbol_manage])
                with connect(path) as c: set_symbol(c,symbol_manage,enabled)
                st.success('Saved. The independent collector reloads this list on its next cycle.')
            except (DataError,ConfigError,ValueError) as error: st.error(str(error))
            finally:
                if provider:provider.close()
        if st.button('Refresh provider eligibility'):
            provider=None
            try:
                provider=Provider();refresh_assets(path,provider);st.success('Eligibility refreshed. Refresh local data to view it.')
            except (DataError,ConfigError) as error: st.error(str(error))
            finally:
                if provider:provider.close()
    st.subheader('Inspect or download a range')
    symbol=st.selectbox('Symbol',DEFAULT_SYMBOLS)
    feed=st.selectbox('Feed',['iex','sip'])
    adjustment=st.selectbox('Adjustment',['raw','split','dividend','all'])
    start_date=st.date_input('Start date (UTC)',value=(datetime.now(UTC)-timedelta(days=7)).date())
    end_date=st.date_input('End date, exclusive (UTC)',value=datetime.now(UTC).date())
    start=datetime.combine(start_date,datetime.min.time(),UTC)
    end=datetime.combine(end_date,datetime.min.time(),UTC)
    if start>=end:
        st.warning('End must be later than start.');return
    st.caption('Ranges are UTC, end exclusive. Historical requests must end at least 16 minutes ago. SIP history stays separate from IEX.')
    refresh=st.checkbox('Refresh completed download chunks',value=False)
    if st.button('Download selected history'):
        provider=None
        try:
            if end>historical_cutoff(): raise ValueError('Choose an earlier end date.')
            if (end-start).days>31: raise ValueError('Use the CLI for ranges longer than 31 days.')
            provider=Provider();refresh_assets(path,provider);require_eligible(path,[symbol])
            calendars_for_range(path,provider,start,end)
            with st.spinner('Downloading resumable daily chunks…'):
                download(path,provider,symbol,start,end,feed,adjustment,refresh=refresh)
            st.success('Requested range checked. Coverage can still contain missing minutes or no bars.')
        except (DataError,ConfigError,ValueError) as error: st.error(str(error))
        finally:
            if provider:provider.close()
    timeframe=st.selectbox('Timeframe',list(TIMEFRAMES))
    session=st.selectbox('Session',['regular','pre_market','after_hours'])
    with connect(path,readonly=True) as c:
        rows=read_bars(c,symbol,start,end,feed,adjustment)
        report=quality(c,rows,start,end)
        result=aggregate(c,rows,timeframe,session)
    st.subheader('Data quality')
    st.json(report)
    if result:
        table=pd.DataFrame(result)
        times=pd.to_datetime(table['timestamp'],utc=True)
        table['New York']=times.dt.tz_convert(NEW_YORK).astype(str)
        table['Seoul']=times.dt.tz_convert(SEOUL).astype(str)
        st.line_chart(table.set_index('timestamp')['close'])
        st.dataframe(table,hide_index=True)
        st.download_button('Export selected bars as CSV',csv_text(table.to_dict('records')),
                           file_name=f'{symbol}-{feed}-{adjustment}-{timeframe}.csv',mime='text/csv')
    else: st.info('No bars for this dataset and session. Unknown calendar dates cannot be aggregated.')
    with st.expander('Recent download jobs'): st.dataframe(jobs,hide_index=True)
    st.caption('Collector runs separately: python -m app.market_data.cli collect. Closing this dashboard does not stop it.')


if __name__=='__main__':main()
