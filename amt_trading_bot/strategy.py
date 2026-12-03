#!/usr/bin/env python3
"""
Signal Integration Module (strategy.py)
Implements MACD Crossover and Donchian Channel Breakout signal generators
compatible with OHLCV pandas DataFrames.
"""

import pandas as pd
import numpy as np
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


class StrategySignalGenerator:
    def __init__(self, method='macd', **kwargs):
        self.method = method.lower()
        self.kwargs = kwargs

    def compute_macd(self, df: pd.DataFrame, fast=12, slow=26, signal=9) -> pd.DataFrame:
        close = df['close']
        ema_fast = close.ewm(span=fast, adjust=False).mean()
        ema_slow = close.ewm(span=slow, adjust=False).mean()
        df['macd_line'] = ema_fast - ema_slow
        df['signal_line'] = df['macd_line'].ewm(span=signal, adjust=False).mean()
        df['macd_hist'] = df['macd_line'] - df['signal_line']
        return df

    def compute_donchian(self, df: pd.DataFrame, entry_period=20, exit_period=10) -> pd.DataFrame:
        high = df['high']
        low = df['low']
        df['donchian_high'] = high.rolling(window=entry_period).max()
        df['donchian_low'] = low.rolling(window=exit_period).min()
        return df

    def generate_signals(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Generates trading signals (1 = Buy/Long, 0 = Flat)
        """
        df = df.copy()
        if 'close' not in df.columns or 'high' not in df.columns or 'low' not in df.columns:
            raise ValueError("DataFrame must contain 'close', 'high', 'low' columns.")

        df['signal'] = 0

        if self.method == 'macd':
            fast = self.kwargs.get('fast', 12)
            slow = self.kwargs.get('slow', 26)
            signal_period = self.kwargs.get('signal', 9)
            df = self.compute_macd(df, fast, slow, signal_period)

            # Signal: MACD line crosses above Signal line
            cross_above = (df['macd_line'] > df['signal_line']) & (df['macd_line'].shift(1) <= df['signal_line'].shift(1))
            cross_below = (df['macd_line'] < df['signal_line']) & (df['macd_line'].shift(1) >= df['signal_line'].shift(1))

            pos = 0
            signals = []
            for i in range(len(df)):
                if cross_above.iloc[i]:
                    pos = 1
                elif cross_below.iloc[i]:
                    pos = 0
                signals.append(pos)
            df['signal'] = signals

        elif self.method == 'donchian':
            entry_p = self.kwargs.get('entry_period', 20)
            exit_p = self.kwargs.get('exit_period', 10)
            df = self.compute_donchian(df, entry_p, exit_p)

            pos = 0
            signals = []
            for i in range(len(df)):
                if i > 0 and df['close'].iloc[i] >= df['donchian_high'].iloc[i-1]:
                    pos = 1
                elif i > 0 and df['close'].iloc[i] <= df['donchian_low'].iloc[i-1]:
                    pos = 0
                signals.append(pos)
            df['signal'] = signals
        else:
            raise ValueError(f"Unknown strategy method: {self.method}. Use 'macd' or 'donchian'.")

        return df


if __name__ == "__main__":
    # Test stub with synthetic data
    dates = pd.date_range("2025-01-01", periods=100, freq="1h")
    np.random.seed(42)
    prices = 100 + np.cumsum(np.random.randn(100))
    test_df = pd.DataFrame({
        'open': prices + np.random.randn(100)*0.1,
        'high': prices + abs(np.random.randn(100)*0.5),
        'low': prices - abs(np.random.randn(100)*0.5),
        'close': prices,
        'volume': np.random.randint(1000, 10000, 100)
    }, index=dates)

    strat = StrategySignalGenerator(method='macd')
    res_df = strat.generate_signals(test_df)
    print("Strategy test passed. Signal counts:", res_df['signal'].value_counts().to_dict())
