"""
Order Flow & Cumulative Volume Delta (CVD) Engine
Detects big trades, aggression bubbles, and absorption patterns
"""

import numpy as np
import pandas as pd
import logging
from typing import Dict, List, Tuple, Optional
from collections import defaultdict

logger = logging.getLogger(__name__)


class OrderFlowEngine:
    """Real-time order flow analysis using tick-level aggTrades"""

    def __init__(
        self,
        big_trade_threshold_pct: float = 0.05,
        min_cluster_size: int = 2,
        cluster_window_sec: int = 5,
    ):
        """
        Args:
            big_trade_threshold_pct: Big trade = top 0.05% of 24h quote volume
            min_cluster_size: Minimum trades to form an aggression bubble
            cluster_window_sec: Time window to cluster trades
        """
        self.big_trade_threshold_pct = big_trade_threshold_pct
        self.min_cluster_size = min_cluster_size
        self.cluster_window_sec = cluster_window_sec

    def calculate_cvd(self, trades_df: pd.DataFrame) -> pd.Series:
        """
        Calculate Cumulative Volume Delta from tick trades
        CVD = sum of (buy_volume - sell_volume) over time

        Args:
            trades_df: DataFrame with 'quantity', 'is_buyer_maker' columns

        Returns:
            CVD series indexed by trade time
        """
        if trades_df.empty:
            return pd.Series(dtype=float)

        # Mark direction: buyer aggression (seller initiated = is_buyer_maker=False) = +1, else -1
        # In Binance: is_buyer_maker=True means taker was buyer (seller initiated, aggressive sell)
        trades_df["direction"] = trades_df["is_buyer_maker"].apply(lambda x: -1 if x else 1)
        trades_df["volume_delta"] = trades_df["quantity"] * trades_df["direction"]

        cvd = trades_df["volume_delta"].cumsum()
        return cvd

    def detect_big_trades(
        self, trades_df: pd.DataFrame, volume_24h_usd: float
    ) -> List[Dict]:
        """
        Detect big trades / aggression bubbles

        Args:
            trades_df: aggTrades DataFrame
            volume_24h_usd: 24h quote volume in USD

        Returns:
            List of big trade events with metadata
        """
        if trades_df.empty or volume_24h_usd == 0:
            return []

        big_trade_threshold = volume_24h_usd * (self.big_trade_threshold_pct / 100.0)

        # Identify big trades
        trades_df["quote_volume"] = trades_df["price"] * trades_df["quantity"]
        trades_df["is_big_trade"] = trades_df["quote_volume"] > big_trade_threshold

        big_trades = trades_df[trades_df["is_big_trade"]].copy()

        if big_trades.empty:
            return []

        # Cluster by time window
        big_trades["time_group"] = (
            (big_trades["time"] - big_trades["time"].min()).dt.total_seconds()
            // self.cluster_window_sec
        )

        clusters = []
        for group_id, group in big_trades.groupby("time_group"):
            cluster_direction = "BUY" if not group["is_buyer_maker"].mode()[0] else "SELL"
            clusters.append(
                {
                    "time": group["time"].min(),
                    "direction": cluster_direction,
                    "num_trades": len(group),
                    "total_volume": group["quantity"].sum(),
                    "total_quote_volume": group["quote_volume"].sum(),
                    "avg_price": group["quote_volume"].sum() / group["quantity"].sum(),
                    "is_cluster": len(group) >= self.min_cluster_size,
                }
            )

        return clusters

    def detect_absorption(
        self,
        trades_df: pd.DataFrame,
        candle_df: pd.DataFrame,
        big_trades: List[Dict],
        breakout_direction: str,
    ) -> Optional[Dict]:
        """
        Detect failed breakout / absorption pattern
        (heavy aggression followed by price rejection back into VA)

        Args:
            trades_df: Tick trades
            candle_df: OHLCV candles
            big_trades: Detected big trade clusters
            breakout_direction: "UP" or "DOWN"

        Returns:
            Absorption event if detected, else None
        """
        if not big_trades or candle_df.empty:
            return None

        # Find most recent big trade cluster
        latest_big_trade = max(big_trades, key=lambda x: x["time"])

        # Check if it was in breakout direction and price failed to follow through
        if latest_big_trade["direction"] != breakout_direction:
            return None

        # Get last 2 candles
        if len(candle_df) < 2:
            return None

        prev_candle = candle_df.iloc[-2]
        curr_candle = candle_df.iloc[-1]

        # Absorption: aggressive push in one direction, then candle closes opposite
        # or significantly retraces
        if breakout_direction == "UP":
            # Big buy push, but current candle closes lower than open or retraces
            if curr_candle["close"] < prev_candle["close"]:
                return {
                    "pattern": "FAILED_BREAKOUT_UP",
                    "absorption_price": prev_candle["high"],
                    "big_trade_cluster": latest_big_trade,
                    "confidence": 0.7,
                }
        else:
            # Big sell push, but current candle closes higher than open or retraces
            if curr_candle["close"] > prev_candle["close"]:
                return {
                    "pattern": "FAILED_BREAKOUT_DOWN",
                    "absorption_price": prev_candle["low"],
                    "big_trade_cluster": latest_big_trade,
                    "confidence": 0.7,
                }

        return None

    def calculate_cvd_momentum(self, cvd: pd.Series, window: int = 10) -> float:
        """
        Calculate CVD momentum: rate of change over last N trades
        Returns normalized value -1.0 to +1.0
        """
        if len(cvd) < window:
            return 0.0

        recent_cvd = cvd.iloc[-window:]
        if recent_cvd.max() - recent_cvd.min() == 0:
            return 0.0

        momentum = (recent_cvd.iloc[-1] - recent_cvd.iloc[0]) / (
            recent_cvd.max() - recent_cvd.min()
        )
        return np.clip(momentum, -1.0, 1.0)

    def get_order_flow_signal(
        self, trades_df: pd.DataFrame, candle_df: pd.DataFrame, volume_24h: float
    ) -> Dict:
        """
        Composite order flow signal for entry confirmation
        Returns: {"signal": "BUY" | "SELL" | "NEUTRAL", "strength": 0.0-1.0, "details": {...}}
        """
        if trades_df.empty:
            return {"signal": "NEUTRAL", "strength": 0.0, "details": {}}

        cvd = self.calculate_cvd(trades_df)
        big_trades = self.detect_big_trades(trades_df, volume_24h)
        cvd_momentum = self.calculate_cvd_momentum(cvd)

        # Determine signal
        if big_trades and cvd_momentum > 0.3:
            signal = big_trades[0]["direction"]  # Strongest recent cluster direction
            strength = min(0.9, abs(cvd_momentum) + 0.3)
        elif cvd_momentum > 0.5:
            signal = "BUY"
            strength = abs(cvd_momentum)
        elif cvd_momentum < -0.5:
            signal = "SELL"
            strength = abs(cvd_momentum)
        else:
            signal = "NEUTRAL"
            strength = 0.0

        return {
            "signal": signal,
            "strength": strength,
            "cvd_momentum": cvd_momentum,
            "big_trades_detected": len(big_trades),
            "latest_big_trade": big_trades[0] if big_trades else None,
        }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    # Test with sample trades
    trades_data = {
        "time": pd.date_range("2024-01-01 12:00", periods=100, freq="1s"),
        "price": np.random.uniform(40000, 41000, 100),
        "quantity": np.random.uniform(0.1, 1.0, 100),
        "is_buyer_maker": np.random.choice([True, False], 100),
    }
    trades_df = pd.DataFrame(trades_data)

    engine = OrderFlowEngine()
    cvd = engine.calculate_cvd(trades_df)
    print(f"CVD range: {cvd.min():.2f} to {cvd.max():.2f}")

    big_trades = engine.detect_big_trades(trades_df, volume_24h_usd=1000000)
    print(f"Big trades detected: {len(big_trades)}")

    signal = engine.get_order_flow_signal(trades_df, None, 1000000)
    print(f"Order flow signal: {signal}")
