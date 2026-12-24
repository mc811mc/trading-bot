"""Bounded, read-only IEX subscription probe. No raw messages or credentials printed."""
import json
import logging
import threading
from app.market_data.collector import make_stream


def main():
    stream=make_stream()
    evidence={'authenticated':False,'subscribed':False,'bars_received':0}
    class Evidence(logging.Handler):
        def emit(self,record):
            # The pinned SDK emits these fixed messages after protocol acknowledgements.
            message=record.getMessage()
            if message=='connected to wss://stream.data.alpaca.markets/v2/iex':
                evidence['authenticated']=True
            if message.startswith('subscribed to ') and 'SPY' in message:
                evidence['subscribed']=True
    handler=Evidence()
    logger=logging.getLogger('alpaca.data.live.websocket')
    previous=logger.level
    logger.setLevel(logging.INFO);logger.addHandler(handler)
    async def receive(bar): evidence['bars_received']+=1
    stream.subscribe_bars(receive,'SPY')
    stream.subscribe_updated_bars(receive,'SPY')
    timer=threading.Timer(20,stream.stop)
    timer.start()
    try:
        stream.run()
    finally:
        timer.cancel();logger.removeHandler(handler);logger.setLevel(previous)
    print(json.dumps(evidence))


if __name__=='__main__':main()
