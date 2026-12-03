"""
Volume Profile & Market Structure Engine
Computes POC, VAH/VAL, LVN for regime detection and entry signals
"""

import numpy as np
import pandas as pd
import logging
from typing import Dict, Tuple, List, Optional

logger = logging.getLogger(__name__)


class VolumeProfileEngine:
    """Fast NumPy-based volume profile computation"""

    def __init__(
        self,
        price_precision: int = 2,
        vah_val_percentile: float = 70.0,
        lvn_percentile: float = 20.0,
    ):
        self.price_precision = price_precision
        self.vah_val_percentile = vah_val_percentile
        self.lvn_percentile = lvn_percentile

    def compute_profile(
        self, df: pd.DataFrame, price_buckets: int = 100
    ) -> Dict[str, any]:
        """
        Compute Volume Profile for a price range
        Args:
            df: OHLCV DataFrame with 'high', 'low', 'close', 'volume', 'quote_volume'
            price_buckets: Number of price levels to bucket volume into

        Returns:
            {
                "poc": float,
                "vah": float,
                "val": float,
                "lvn": List[float],
                "profile": Dict[float, float],  # {price_level: volume}
            }
        """
        if df.empty or len(df) < 2:
            return {
                "poc": 0,
                "vah": 0,
                "val": 0,
                "lvn": [],
                "profile": {},
                "is_valid": False,
            }

        # Use high/low to determine price range, volume for aggregation
        price_min = df["low"].min()
        price_max = df["high"].max()
        price_range = price_max - price_min

        if price_range == 0:
            return {
                "poc": price_min,
                "vah": price_min,
                "val": price_min,
                "lvn": [],
                "profile": {},
                "is_valid": False,
            }

        # Create price buckets
        bucket_edges = np.linspace(price_min, price_max, price_buckets + 1)
        bucket_centers = (bucket_edges[:-1] + bucket_edges[1:]) / 2
        volume_profile = np.zeros(price_buckets)

        # Distribute volume across price buckets based on OHLC
        for idx, row in df.iterrows():
            high = row["high"]
            low = row["low"]
            quote_vol = row["quote_volume"]

            # Find buckets that overlap with this candle's high/low
            bucket_indices = np.where((bucket_edges[:-1] < high) & (bucket_edges[1:] > low))[0]
            if len(bucket_indices) > 0:
                # Distribute volume evenly across overlapping buckets
                vol_per_bucket = quote_vol / len(bucket_indices)
                volume_profile[bucket_indices] += vol_per_bucket

        # Find POC (max volume bucket)
        poc_idx = np.argmax(volume_profile)
        poc = bucket_centers[poc_idx]

        # Sort by volume to compute VAH/VAL
        sorted_indices = np.argsort(volume_profile)[::-1]  # Descending
        cumsum_volume = np.cumsum(volume_profile[sorted_indices])
        total_volume = cumsum_volume[-1]

        # VAH/VAL: price range containing vah_val_percentile of volume
        target_volume = total_volume * (self.vah_val_percentile / 100.0)
        vah_val_indices = sorted_indices[cumsum_volume <= target_volume]
        vah = bucket_centers[vah_val_indices].max()
        val = bucket_centers[vah_val_indices].min()

        # LVN: Low Volume Nodes (bottom lvn_percentile% volume)
        lvn_threshold = np.percentile(volume_profile, self.lvn_percentile)
        lvn_indices = np.where(volume_profile < lvn_threshold)[0]
        lvn_prices = bucket_centers[lvn_indices].tolist()

        profile_dict = {float(price): float(vol) for price, vol in zip(bucket_centers, volume_profile)}

        return {
            "poc": float(poc),
            "vah": float(vah),
            "val": float(val),
            "lvn": lvn_prices,
            "profile": profile_dict,
            "is_valid": True,
        }

    def detect_regime(
        self, df: pd.DataFrame, profile: Dict
    ) -> Tuple[str, Dict]:
        """
        Classify market regime: BALANCE (consolidation) or IMBALANCE (expansion)

        Rules:
        - IMBALANCE: Price breaks VAH/VAL and closes outside on 3m candle
        - BALANCE: Price oscillates within VAH/VAL
        """
        if not profile.get("is_valid"):
            return "UNKNOWN", {}

        vah = profile["vah"]
        val = profile["val"]
        last_close = df["close"].iloc[-1]
        last_high = df["high"].iloc[-1]
        last_low = df["low"].iloc[-1]

        # Check if price is outside Value Area
        if last_close > vah or last_close < val:
            regime = "IMBALANCE"
            breakout_direction = "UP" if last_close > vah else "DOWN"
            breakout_distance_pct = (
                abs(last_close - vah if breakout_direction == "UP" else last_close - val)
                / vah
                * 100
            )
        else:
            regime = "BALANCE"
            breakout_direction = None
            breakout_distance_pct = 0

        return regime, {
            "regime": regime,
            "breakout_direction": breakout_direction,
            "breakout_distance_pct": breakout_distance_pct,
            "price_vs_vah": ((last_close - vah) / vah * 100) if vah > 0 else 0,
            "price_vs_val": ((last_close - val) / val * 100) if val > 0 else 0,
        }

    def find_absorption_point(
        self, df: pd.DataFrame, profile: Dict, breakout_direction: str
    ) -> Optional[float]:
        """
        Find where aggressive market orders were absorbed
        (failed breakout = price closes back inside VA after big move)
        """
        if not profile.get("is_valid"):
            return None

        vah = profile["vah"]
        val = profile["val"]

        # Scan last 3 candles for absorption (price re-enters Value Area after leaving)
        for i in range(len(df) - 1, max(0, len(df) - 3), -1):
            candle = df.iloc[i]
            prev_candle = df.iloc[i - 1] if i > 0 else None

            if prev_candle is None:
                continue

            # Check if previous candle was outside VA and current closed back inside
            if breakout_direction == "UP":
                if prev_candle["close"] > vah and candle["close"] < vah:
                    return prev_candle["high"]  # Absorption at previous high
            else:
                if prev_candle["close"] < val and candle["close"] > val:
                    return prev_candle["low"]  # Absorption at previous low

        return None

    def get_nearest_lvn(self, current_price: float, lvn_prices: List[float]) -> Optional[float]:
        """Find nearest LVN below/above current price"""
        if not lvn_prices:
            return None

        lvn_array = np.array(lvn_prices)
        below = lvn_array[lvn_array < current_price]
        above = lvn_array[lvn_array > current_price]

        nearest = None
        if len(below) > 0:
            nearest = below[-1]  # Highest LVN below price
        elif len(above) > 0:
            nearest = above[0]  # Lowest LVN above price

        return float(nearest) if nearest is not None else None


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    # Test with sample data
    dates = pd.date_range("2024-01-01", periods=100, freq="3min")
    prices = np.random.uniform(40000, 42000, 100)
    df = pd.DataFrame(
        {
            "open_time": dates,
            "open": prices,
            "high": prices + np.random.uniform(0, 100, 100),
            "low": prices - np.random.uniform(0, 100, 100),
            "close": prices + np.random.uniform(-50, 50, 100),
            "volume": np.random.uniform(10, 100, 100),
            "quote_volume": np.random.uniform(1000, 5000, 100),
        }
    )

    engine = VolumeProfileEngine()
    profile = engine.compute_profile(df)
    print(f"POC: {profile['poc']}, VAH: {profile['vah']}, VAL: {profile['val']}")
    print(f"LVN count: {len(profile['lvn'])}")

    regime, details = engine.detect_regime(df, profile)
    print(f"Regime: {regime}, Details: {details}")
