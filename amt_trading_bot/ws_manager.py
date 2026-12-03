"""
WebSocket Manager for Binance Futures
Handles real-time streams with auto-reconnect and multi-pair support
"""

import asyncio
import json
import logging
import websocket
from typing import Dict, List, Callable, Optional
from datetime import datetime
from threading import Thread, Event
import queue

logger = logging.getLogger(__name__)


class BinanceFuturesWebSocket:
    """Real-time WebSocket stream manager"""

    WS_TESTNET = "wss://stream.binancefuture.com"
    WS_LIVE = "wss://fstream.binance.com"

    def __init__(
        self,
        pairs: List[str],
        testnet: bool = True,
        max_reconnect_attempts: int = 5,
        reconnect_delay_sec: int = 3,
    ):
        self.pairs = pairs
        self.base_url = self.WS_TESTNET if testnet else self.WS_LIVE
        self.max_reconnect_attempts = max_reconnect_attempts
        self.reconnect_delay_sec = reconnect_delay_sec

        self.ws = None
        self.reconnect_count = 0
        self.is_connected = False
        self.stream_names = self._build_stream_names()

        # Callbacks
        self.on_kline_callback: Optional[Callable] = None
        self.on_trade_callback: Optional[Callable] = None
        self.on_error_callback: Optional[Callable] = None

        # Threading
        self.stop_event = Event()
        self.ws_thread = None
        self.message_queue = queue.Queue()

    def _build_stream_names(self) -> str:
        """Build combined stream string (max 200 streams per connection)"""
        streams = []
        for pair in self.pairs[:100]:  # Limit to 100 pairs
            streams.append(f"{pair.lower()}@kline_3m")
            streams.append(f"{pair.lower()}@aggTrade")

        return "/".join(streams)

    def connect(self):
        """Start WebSocket connection in background thread"""
        if self.ws_thread is not None and self.ws_thread.is_alive():
            logger.warning("WebSocket already connected")
            return

        self.stop_event.clear()
        self.ws_thread = Thread(target=self._ws_loop, daemon=True)
        self.ws_thread.start()
        logger.info("WebSocket thread started")

    def _ws_loop(self):
        """Main WebSocket loop with reconnect logic"""
        while not self.stop_event.is_set():
            try:
                url = f"{self.base_url}/stream?streams={self.stream_names}"
                logger.info(f"Connecting to {url[:80]}...")

                self.ws = websocket.WebSocketApp(
                    url,
                    on_message=self._on_message,
                    on_error=self._on_error,
                    on_close=self._on_close,
                    on_open=self._on_open,
                )

                self.ws.run_forever()

            except Exception as e:
                logger.error(f"WebSocket error: {e}")
                self.is_connected = False

                if self.reconnect_count < self.max_reconnect_attempts:
                    self.reconnect_count += 1
                    logger.info(
                        f"Reconnecting ({self.reconnect_count}/{self.max_reconnect_attempts}) "
                        f"in {self.reconnect_delay_sec}s..."
                    )
                    asyncio.sleep(self.reconnect_delay_sec)
                else:
                    logger.error("Max reconnect attempts reached")
                    break

    def _on_open(self, ws):
        """WebSocket opened"""
        self.is_connected = True
        self.reconnect_count = 0
        logger.info("WebSocket connected")

    def _on_message(self, ws, message):
        """Handle incoming message"""
        try:
            data = json.loads(message)

            # Router for different stream types
            if "stream" in data:
                stream = data["stream"]
                payload = data.get("data", {})

                if "@kline_3m" in stream:
                    if self.on_kline_callback:
                        self.on_kline_callback(stream, payload)

                elif "@aggTrade" in stream:
                    if self.on_trade_callback:
                        self.on_trade_callback(stream, payload)

        except json.JSONDecodeError as e:
            logger.error(f"JSON decode error: {e}")
        except Exception as e:
            logger.error(f"Message handling error: {e}")

    def _on_error(self, ws, error):
        """WebSocket error"""
        logger.error(f"WebSocket error: {error}")
        self.is_connected = False
        if self.on_error_callback:
            self.on_error_callback(error)

    def _on_close(self, ws, close_status_code, close_msg):
        """WebSocket closed"""
        logger.warning(f"WebSocket closed: {close_status_code} {close_msg}")
        self.is_connected = False

    def disconnect(self):
        """Stop WebSocket"""
        self.stop_event.set()
        if self.ws:
            self.ws.close()
        if self.ws_thread:
            self.ws_thread.join(timeout=5)
        logger.info("WebSocket disconnected")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    ws = BinanceFuturesWebSocket(
        pairs=["BTCUSDT", "ETHUSDT"],
        testnet=True,
    )

    def on_kline(stream, data):
        print(f"Kline: {stream} -> {data.get('k', {}).get('c')}")

    def on_trade(stream, data):
        print(f"Trade: {stream} -> {data.get('p')} x {data.get('q')}")

    ws.on_kline_callback = on_kline
    ws.on_trade_callback = on_trade

    ws.connect()

    try:
        import time
        time.sleep(10)
    except KeyboardInterrupt:
        pass
    finally:
        ws.disconnect()
