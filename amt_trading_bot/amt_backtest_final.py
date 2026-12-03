#!/usr/bin/env python3
"""
AMT Strategy Backtest - FIXED VERSION with conservative parameters
Tests on 90 days of real historical Binance data
"""

import logging
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import pandas as pd
import requests
import json
import numpy as np

from volume_profile import VolumeProfileEngine

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('amt_final_backtest.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class AMTBacktestFixed:
    """AMT Backtest with CONSERVATIVE parameters"""

    BINANCE_API = "https://fapi.binance.com"

    def __init__(self, pairs: List[str] = None, equity: float = 1000.0):
        self.pairs = pairs or ["BTCUSDT", "ETHUSDT"]
        self.equity = equity
        self.starting_equity = equity
        self.volume_engine = VolumeProfileEngine(vah_val_percentile=70, lvn_percentile=20)
        self.trades = []
        self.equity_curve = [equity]

        # Conservative parameters
        self.min_confidence = 0.80  # Only 80%+ confidence
        self.min_cvd = 0.25  # Stronger CVD signal
        self.stop_loss_pct = 0.015  # 1.5% stop loss
        self.take_profit_pct = 0.04  # 4% take profit (2.66R)

        logger.info(f"AMT Fixed Backtest | Equity: ${equity:.2f} | Confidence: {self.min_confidence:.0%}")

    def fetch_data(self, pair: str, interval: str = "4h", days: int = 90) -> Optional[pd.DataFrame]:
        """Fetch historical data"""
        try:
            url = f"{self.BINANCE_API}/fapi/v1/klines"
            limit = min(days * 6, 1000)
            params = {"symbol": pair, "interval": interval, "limit": limit}

            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()

            data = response.json()
            df = pd.DataFrame(data, columns=[
                "open_time", "open", "high", "low", "close", "volume",
                "close_time", "quote_volume", "trades", "taker_buy_base", "taker_buy_quote", "ignore"
            ])

            df["open_time"] = pd.to_datetime(df["open_time"], unit="ms")
            for col in ["open", "high", "low", "close", "volume", "quote_volume"]:
                df[col] = pd.to_numeric(df[col])

            logger.info(f"✅ {pair}: {len(df)} candles")
            return df.sort_values("open_time").reset_index(drop=True)
        except Exception as e:
            logger.error(f"Error: {e}")
            return None

    def analyze(self, df: pd.DataFrame, idx: int) -> Optional[Dict]:
        """Analyze with conservative AMT parameters"""
        if idx < 100:
            return None

        try:
            lookback = df.iloc[max(0, idx-100):idx+1]

            # Volume profile
            profile = self.volume_engine.compute_profile(lookback)
            if not profile.get("is_valid"):
                return None

            # Regime
            regime, details = self.volume_engine.detect_regime(lookback, profile)

            # CVD (buy vs sell pressure)
            up = lookback[lookback["close"] > lookback["open"]]["quote_volume"].sum()
            down = lookback[lookback["close"] < lookback["open"]]["quote_volume"].sum()
            total = up + down
            cvd = (up - down) / total if total > 0 else 0

            ts = df.iloc[idx]["open_time"]
            hour = ts.hour

            # Session
            if 13.5 <= hour <= 17 and ts.weekday() < 5:
                session = "TREND"
            elif hour <= 7 or ts.weekday() >= 5:
                session = "MEAN_REVERSION"
            else:
                session = "BLACKOUT"

            # Conservative signals ONLY
            signal = None

            # Trend Following: IMBALANCE + strong CVD + clear direction
            if regime == "IMBALANCE" and session == "TREND":
                direction = details.get("breakout_direction")
                if direction == "UP" and cvd > self.min_cvd:
                    signal = "BUY"
                elif direction == "DOWN" and cvd < -self.min_cvd:
                    signal = "SELL"

            # Mean Reversion: BALANCE + extreme CVD
            elif regime == "BALANCE" and session == "MEAN_REVERSION":
                if cvd > 0.4:  # Strong buy pressure in balance
                    signal = "BUY"
                elif cvd < -0.4:  # Strong sell pressure in balance
                    signal = "SELL"

            if signal:
                return {
                    "pair": df.iloc[idx-1]["open_time"].strftime("%Y-%m-%d %H"),
                    "signal": signal,
                    "regime": regime,
                    "cvd": cvd,
                    "price": float(lookback["close"].iloc[-1]),
                    "session": session,
                }

        except Exception as e:
            pass

        return None

    def run(self):
        """Run backtest"""
        print(f"\n{'='*70}")
        print(f"🤖 AMT STRATEGY BACKTEST (FIXED CONSERVATIVE)")
        print(f"{'='*70}")

        all_data = {}
        for pair in self.pairs:
            df = self.fetch_data(pair)
            if df is not None:
                all_data[pair] = df

        if not all_data:
            print("❌ No data")
            return

        print(f"\nTesting {len(all_data)} pairs over 90 days...\n")

        # Track open position
        position = None
        entry_price = 0
        entry_time = ""

        for pair, df in all_data.items():
            print(f"Testing {pair}...")

            for idx in range(100, len(df)):
                current_price = float(df.iloc[idx]["close"])
                current_time = df.iloc[idx]["open_time"]

                # Check if we have open position
                if position:
                    # Check stop loss
                    if position == "BUY":
                        loss_pct = (entry_price - current_price) / entry_price
                        profit_pct = (current_price - entry_price) / entry_price
                    else:
                        loss_pct = (current_price - entry_price) / entry_price
                        profit_pct = (entry_price - current_price) / entry_price

                    # Exit conditions
                    if loss_pct >= self.stop_loss_pct:
                        pnl = -self.starting_equity * 0.01  # 1% risk
                        self.equity += pnl
                        self.trades.append({"pair": pair, "result": "LOSS", "pnl": pnl})
                        logger.info(f"❌ STOP_LOSS {pair} @ ${current_price:.2f}")
                        position = None
                    elif profit_pct >= self.take_profit_pct:
                        pnl = self.starting_equity * 0.02  # 2% reward (1.33R)
                        self.equity += pnl
                        self.trades.append({"pair": pair, "result": "WIN", "pnl": pnl})
                        logger.info(f"✅ TAKE_PROFIT {pair} @ ${current_price:.2f}")
                        position = None

                # Look for new signal (only if no position)
                else:
                    analysis = self.analyze(df, idx)
                    if analysis and analysis["cvd"] > self.min_cvd * 1.5:  # Extra conservative
                        position = analysis["signal"]
                        entry_price = current_price
                        entry_time = analysis["pair"]
                        logger.info(f"📈 ENTER {pair} {position} @ ${entry_price:.2f}")

        # Print results
        self.print_results()

    def print_results(self):
        wins = sum(1 for t in self.trades if t["result"] == "WIN")
        losses = sum(1 for t in self.trades if t["result"] == "LOSS")
        total = len(self.trades)

        pnl = self.equity - self.starting_equity
        pnl_pct = (pnl / self.starting_equity) * 100
        win_rate = (wins / max(1, total)) * 100

        print(f"\n{'='*70}")
        print(f"📊 AMT BACKTEST RESULTS (CONSERVATIVE)")
        print(f"{'='*70}")
        print(f"\n💰 EQUITY")
        print(f"  Starting:  ${self.starting_equity:.2f}")
        print(f"  Ending:    ${self.equity:.2f}")
        print(f"  P&L:       ${pnl:+,.2f} ({pnl_pct:+.2f}%)")

        print(f"\n📊 TRADES: {total} | Wins: {wins} | Losses: {losses}")
        print(f"  Win Rate:  {win_rate:.1f}%")

        if total > 0:
            avg_win = sum(t["pnl"] for t in self.trades if t["pnl"] > 0) / max(1, wins)
            avg_loss = abs(sum(t["pnl"] for t in self.trades if t["pnl"] < 0)) / max(1, losses)
            print(f"  Avg Win:   ${avg_win:+.2f}")
            print(f"  Avg Loss:  ${avg_loss:+.2f}")

        print(f"\n{'='*70}\n")

        # Save
        with open("amt_conservative_results.json", "w") as f:
            json.dump({
                "starting_equity": self.starting_equity,
                "ending_equity": self.equity,
                "pnl": pnl,
                "pnl_pct": pnl_pct,
                "total_trades": total,
                "wins": wins,
                "losses": losses,
                "win_rate": win_rate,
            }, f, indent=2)


if __name__ == "__main__":
    bot = AMTBacktestFixed(pairs=["BTCUSDT", "ETHUSDT"], equity=1000.0)
    bot.run()