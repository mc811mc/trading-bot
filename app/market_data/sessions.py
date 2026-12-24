"""Broker calendar cache. Unknown coverage is never inferred to be a session."""
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from app.market_data.models import stamp, utc
from app.storage.db import connect

NEW_YORK = ZoneInfo("America/New_York")
SEOUL = ZoneInfo("Asia/Seoul")


def calendar_time(value):
    # SDK Calendar open/close are deliberately naive exchange-local datetimes.
    return value.replace(tzinfo=NEW_YORK).astimezone(UTC) if value.tzinfo is None else utc(value)


def extended_time(day, value):
    if not value:
        return None
    parsed = datetime.strptime(value, "%H%M").time()
    return datetime.combine(day, parsed, NEW_YORK).astimezone(UTC)


def sync_calendar(path, provider, start: date, end: date):
    if start > end or (end-start).days > 366:
        raise ValueError("Calendar refresh must span at most 367 days.")
    records = provider.calendar(start, end)
    by_day = {}
    for record in records:
        if not start <= record.date <= end or record.date in by_day:
            raise ValueError("Invalid calendar date coverage.")
        opened, closed = calendar_time(record.open), calendar_time(record.close)
        early = extended_time(record.date, getattr(record, "session_open", None))
        late = extended_time(record.date, getattr(record, "session_close", None))
        if opened >= closed or (early is not None and early > opened) or (late is not None and late < closed):
            raise ValueError("Invalid calendar boundaries.")
        by_day[record.date] = (stamp(opened), stamp(closed), stamp(early) if early else None,
                              stamp(late) if late else None)
    rows=[]
    day=start
    while day <= end:
        rows.append((day.isoformat(), *by_day.get(day,(None,None,None,None)), stamp(datetime.now(UTC))))
        day += timedelta(days=1)
    with connect(path) as c:
        c.executemany("INSERT OR REPLACE INTO sessions VALUES (?,?,?,?,?,?)",rows)


def session_at(connection, instant):
    instant=utc(instant)
    day=instant.astimezone(NEW_YORK).date().isoformat()
    row=connection.execute("SELECT * FROM sessions WHERE day=?",(day,)).fetchone()
    if row is None:
        return "unknown"
    if row['open'] is None:
        return "closed"
    t=stamp(instant)
    if row['open'] <= t < row['close']:
        return "regular"
    if row['extended_open'] and row['extended_open'] <= t < row['open']:
        return "pre_market"
    if row['extended_close'] and row['close'] <= t < row['extended_close']:
        return "after_hours"
    # Overnight feed/instrument entitlement is not established by the regular calendar.
    return "unverified_extended"


def display_times(instant):
    instant=utc(instant)
    return {"UTC":instant.isoformat(), "New York":instant.astimezone(NEW_YORK).isoformat(),
            "Seoul":instant.astimezone(SEOUL).isoformat()}
