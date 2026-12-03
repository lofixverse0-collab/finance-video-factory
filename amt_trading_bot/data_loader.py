"""
Data Loader: Binance Futures data fetcher using PUBLIC API (no auth needed)
Handles OHLCV, aggTrades, and 24h volume metrics via open endpoints
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional
import pandas as pd
import numpy as np
import requests
from pathlib import Path

logger = logging.getLogger(__name__)


class DataLoader:
    """Fetch and cache Binance Futures data using PUBLIC REST API"""

    # Public API endpoints (no authentication required)
    BASE_URL = "https://fapi.binance.com"

    # For spot data (alternative if futures unavailable)
    SPOT_URL = "https://api.binance.com"

    def __init__(self, testnet: bool = False, use_spot: bool = False):
        """
        Args:
            testnet: If True, attempts testnet (note: testnet may be less stable)
            use_spot: If True, uses spot market API instead of futures
        """
        self.base_url = self.BASE_URL if not use_spot else self.SPOT_URL
        self.use_spot = use_spot
        self.endpoint_prefix = "/api" if use_spot else "/fapi/v1"
        self.session = requests.Session()
        self.cache_dir = Path("./cache")
        self.cache_dir.mkdir(exist_ok=True)

        logger.info(f"DataLoader initialized: {'Spot' if use_spot else 'Futures'} API (PUBLIC, no auth needed)")

    def _cache_key(self, pair: str, interval: str, timeframe_hours: int) -> str:
        """Generate cache filename"""
        date_str = datetime.utcnow().strftime("%Y%m%d")
        return f"{self.cache_dir}/{pair}_{interval}_{date_str}_{timeframe_hours}h.parquet"

    async def fetch_ohlcv(
        self,
        pair: str,
        interval: str = "3m",
        limit: int = 500,
        use_cache: bool = True,
    ) -> pd.DataFrame:
        """
        Fetch OHLCV candles from Binance PUBLIC API (no auth needed)
        Args:
            pair: Trading pair (e.g., "BTCUSDT")
            interval: Candle interval (1m, 3m, 5m, 15m, 1h, etc.)
            limit: Number of candles to fetch (max 1000)
            use_cache: Use local cache if available
        """
        cache_file = self._cache_key(pair, interval, timeframe_hours=1)
        limit = min(limit, 1000)  # Binance limit

        # Try cache first
        if use_cache and Path(cache_file).exists():
            try:
                df = pd.read_parquet(cache_file)
                logger.debug(f"Loaded {pair} {interval} from cache: {len(df)} candles")
                return df
            except Exception as e:
                logger.warning(f"Cache read failed for {pair}: {e}")

        # Fetch from PUBLIC API (no authentication required)
        try:
            # Use Binance public futures API
            endpoint = f"{self.base_url}{self.endpoint_prefix}/klines"
            params = {
                "symbol": pair,
                "interval": interval,
                "limit": limit,
            }

            response = self.session.get(endpoint, params=params, timeout=10)
            response.raise_for_status()

            data = response.json()
            if not data:
                logger.warning(f"No data returned for {pair} {interval}")
                return pd.DataFrame()

            df = pd.DataFrame(
                data,
                columns=[
                    "open_time",
                    "open",
                    "high",
                    "low",
                    "close",
                    "volume",
                    "close_time",
                    "quote_volume",
                    "trades",
                    "taker_buy_base",
                    "taker_buy_quote",
                    "ignore",
                ],
            )

            # Convert to numeric and datetime
            df["open_time"] = pd.to_datetime(df["open_time"], unit="ms")
            for col in ["open", "high", "low", "close", "volume", "quote_volume"]:
                df[col] = pd.to_numeric(df[col])

            # Cache it
            try:
                df.to_parquet(cache_file)
            except:
                pass  # Cache is optional

            logger.info(f"Fetched {pair} {interval}: {len(df)} candles from PUBLIC API")
            return df

        except Exception as e:
            logger.error(f"Failed to fetch OHLCV for {pair}: {e}")
            return pd.DataFrame()

    async def fetch_24h_volume(self, pair: str) -> Dict[str, float]:
        """
        Fetch 24h trading volume stats for dynamic big-trade threshold
        Uses Binance PUBLIC API (no auth needed)
        Returns: {"quote_volume": float, "base_volume": float, "last_price": float}
        """
        try:
            endpoint = f"{self.base_url}{self.endpoint_prefix}/ticker/24hr"
            params = {"symbol": pair}
            response = self.session.get(endpoint, params=params, timeout=10)
            response.raise_for_status()

            data = response.json()
            return {
                "quote_volume": float(data.get("quoteVolume", 0)),
                "base_volume": float(data.get("volume", 0)),
                "last_price": float(data.get("lastPrice", 0)),
            }
        except Exception as e:
            logger.error(f"Failed to fetch 24h volume for {pair}: {e}")
            return {"quote_volume": 0, "base_volume": 0, "last_price": 0}

    async def fetch_exchange_info(self, pair: str) -> Dict:
        """
        Fetch symbol info (minNotional, stepSize, etc.)
        """
        try:
            url = f"{self.base_url}/fapi/v1/exchangeInfo"
            params = {"symbol": pair}
            response = self.session.get(url, params=params, timeout=10)
            response.raise_for_status()

            data = response.json()
            symbol_info = next(
                (s for s in data.get("symbols", []) if s["symbol"] == pair), {}
            )

            # Extract filter info
            filters = {f["filterType"]: f for f in symbol_info.get("filters", [])}

            return {
                "symbol": pair,
                "precision": symbol_info.get("quantityPrecision", 2),
                "min_notional": float(
                    filters.get("MIN_NOTIONAL", {}).get("notional", 10)
                ),
                "step_size": float(filters.get("MARKET_LOT_SIZE", {}).get("stepSize", 0.001)),
            }
        except Exception as e:
            logger.error(f"Failed to fetch exchange info for {pair}: {e}")
            return {
                "symbol": pair,
                "precision": 2,
                "min_notional": 10,
                "step_size": 0.001,
            }

    async def fetch_recent_trades(
        self, pair: str, limit: int = 100
    ) -> pd.DataFrame:
        """
        Fetch recent aggTrades for order flow analysis
        """
        try:
            url = f"{self.base_url}/fapi/v1/aggTrades"
            params = {"symbol": pair, "limit": limit}
            response = self.session.get(url, params=params, timeout=10)
            response.raise_for_status()

            data = response.json()
            df = pd.DataFrame(
                data,
                columns=[
                    "agg_id",
                    "price",
                    "quantity",
                    "first_trade_id",
                    "last_trade_id",
                    "time",
                    "is_buyer_maker",
                    "is_best_match",
                ],
            )

            df["time"] = pd.to_datetime(df["time"], unit="ms")
            df["price"] = pd.to_numeric(df["price"])
            df["quantity"] = pd.to_numeric(df["quantity"])

            return df
        except Exception as e:
            logger.error(f"Failed to fetch recent trades for {pair}: {e}")
            return pd.DataFrame()

    def close(self):
        """Close session"""
        self.session.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    async def test():
        loader = DataLoader(testnet=True)
        df = await loader.fetch_ohlcv("BTCUSDT", interval="3m", limit=100)
        print(f"Fetched {len(df)} candles")
        print(df.head())

        volume = await loader.fetch_24h_volume("BTCUSDT")
        print(f"24h Volume: {volume}")

        loader.close()

    asyncio.run(test())
