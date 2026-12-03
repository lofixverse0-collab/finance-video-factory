#!/usr/bin/env python3
"""
Winning Strategy Exported from Institutional Backtester
Strategy Name: RSI_MeanRev
Parameters: {"period": 21, "oversold": 26, "overbought": 60}
"""

import numpy as np
import pandas as pd

class WinningStrategy:
    def __init__(self):
        self.params = {"period": 21, "oversold": 26, "overbought": 60}
        self.family = "RSI_MeanRev"

    def generate_signal(self, df: pd.DataFrame) -> int:
        close = df['close'].values
        high = df['high'].values
        low = df['low'].values
        n = len(close)
        if n < 50:
            return 0

        # Strategy implementation logic for live execution
        if self.family == 'EMA_Cross':
            fast_ema = pd.Series(close).ewm(span=self.params['fast'], adjust=False).mean().values
            slow_ema = pd.Series(close).ewm(span=self.params['slow'], adjust=False).mean().values
            return 1 if fast_ema[-1] > slow_ema[-1] else 0

        elif self.family == 'RSI_MeanRev':
            delta = pd.Series(close).diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=self.params['period']).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=self.params['period']).mean()
            rsi = 100 - (100 / (1 + (gain / loss)))
            if rsi.iloc[-1] < self.params['oversold']: return 1
            if rsi.iloc[-1] > self.params['overbought']: return 0
            return 0

        return 0
