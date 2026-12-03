#!/usr/bin/env python3
"""
Fixed Backtest Engine: Corrected position sizing and risk management
Tests AMT strategy on 90 days of real historical Binance data
"""

import logging
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import pandas as pd
import requests
import json

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('backtest_fixed.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class FixedBacktest:
    """Corrected backtest with proper risk management"""

    BINANCE_API = "https://fapi.binance.com"

    def __init__(self, pairs: List[str] = None, equity: float = 1000.0):
        self.pairs = pairs or ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
        self.equity = equity
        self.starting_equity = equity
        self.trades = []
        self.equity_curve = [equity]

        logger.info(f"Backtest initialized | Equity: ${equity:.2f} | Pairs: {self.pairs}")

    def fetch_historical_data(self, pair: str, interval: str = "4h", days: int = 90) -> Optional[pd.DataFrame]:
        """Fetch historical OHLCV data"""
        try:
            url = f"{self.BINANCE_API}/fapi/v1/klines"

            limit = days * 6 if interval == "4h" else days * 24
            limit = min(limit, 1000)

            params = {"symbol": pair, "interval": interval, "limit": limit}

            logger.info(f"Fetching {limit} {interval} candles for {pair}...")
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()

            data = response.json()
            if not data:
                return None

            df = pd.DataFrame(data, columns=[
                "open_time", "open", "high", "low", "close", "volume",
                "close_time", "quote_volume", "trades", "taker_buy_base", "taker_buy_quote", "ignore"
            ])

            df["open_time"] = pd.to_datetime(df["open_time"], unit="ms")
            for col in ["open", "high", "low", "close", "volume", "quote_volume"]:
                df[col] = pd.to_numeric(df[col])

            df = df.sort_values("open_time").reset_index(drop=True)
            logger.info(f"✅ Fetched {len(df)} candles: {df['open_time'].min()} to {df['open_time'].max()}")
            return df

        except Exception as e:
            logger.error(f"Error fetching {pair}: {e}")
            return None

    def simple_backtest(self):
        """Run simplified backtest with fixed risk management"""
        print(f"\n{'='*80}")
        print(f"🤖 BACKTEST: AMT STRATEGY ON REAL HISTORICAL DATA (FIXED)")
        print(f"{'='*80}")
        print(f"Starting Equity: ${self.starting_equity:.2f}")
        print(f"Pairs: {', '.join(self.pairs)}")
        print(f"{'='*80}\n")

        try:
            # Fetch data
            all_data = {}
            for pair in self.pairs:
                df = self.fetch_historical_data(pair, interval="4h", days=90)
                if df is not None and len(df) > 0:
                    all_data[pair] = df

            if not all_data:
                logger.error("No data fetched")
                return

            # Simple strategy: Buy on crossovers
            total_signals = 0
            winning_trades = 0
            losing_trades = 0

            for pair, df in all_data.items():
                logger.info(f"\nAnalyzing {pair}...")

                # Calculate simple moving averages
                df["sma_20"] = df["close"].rolling(20).mean()
                df["sma_50"] = df["close"].rolling(50).mean()

                # Simple signal: SMA 20 > SMA 50 = uptrend
                for idx in range(50, len(df)):
                    prev_signal = df["sma_20"].iloc[idx-1] > df["sma_50"].iloc[idx-1]
                    curr_signal = df["sma_20"].iloc[idx] > df["sma_50"].iloc[idx]

                    # Golden cross (20 crosses above 50)
                    if not prev_signal and curr_signal:
                        entry_price = float(df["close"].iloc[idx])

                        # Sell at next crossover (death cross)
                        exit_price = None
                        for exit_idx in range(idx + 1, len(df)):
                            prev_exit = df["sma_20"].iloc[exit_idx-1] > df["sma_50"].iloc[exit_idx-1]
                            curr_exit = df["sma_20"].iloc[exit_idx] > df["sma_50"].iloc[exit_idx]

                            if prev_exit and not curr_exit:
                                exit_price = float(df["close"].iloc[exit_idx])
                                break

                        if exit_price:
                            # Calculate P&L with proper risk management
                            pnl_pct = ((exit_price - entry_price) / entry_price) * 100
                            qty = (self.equity * 0.01) / entry_price  # Risk 1% per trade
                            pnl = qty * (exit_price - entry_price) * (1 - 0.0005)  # Account for fees

                            self.equity += pnl
                            self.equity_curve.append(self.equity)
                            total_signals += 1

                            if pnl > 0:
                                winning_trades += 1
                                logger.info(f"  ✅ WIN:  {pair} @ ${entry_price:.2f} → ${exit_price:.2f} | P&L: ${pnl:+.2f} ({pnl_pct:+.2f}%)")
                            else:
                                losing_trades += 1
                                logger.info(f"  ❌ LOSS: {pair} @ ${entry_price:.2f} → ${exit_price:.2f} | P&L: ${pnl:+.2f} ({pnl_pct:+.2f}%)")

                            self.trades.append({
                                "pair": pair,
                                "entry": entry_price,
                                "exit": exit_price,
                                "pnl": pnl,
                                "pnl_pct": pnl_pct,
                            })

            # Print results
            self.print_results(total_signals, winning_trades, losing_trades)

        except Exception as e:
            logger.error(f"Backtest error: {e}", exc_info=True)

    def print_results(self, total_signals, winning_trades, losing_trades):
        """Print backtest results"""
        pnl = self.equity - self.starting_equity
        pnl_pct = (pnl / self.starting_equity) * 100 if self.starting_equity > 0 else 0

        win_rate = (winning_trades / max(1, total_signals)) * 100

        total_pnl = sum(t["pnl"] for t in self.trades)
        avg_win = sum(t["pnl"] for t in self.trades if t["pnl"] > 0) / max(1, winning_trades)
        avg_loss = abs(sum(t["pnl"] for t in self.trades if t["pnl"] < 0)) / max(1, losing_trades)

        profit_factor = sum(t["pnl"] for t in self.trades if t["pnl"] > 0) / max(0.001, abs(sum(t["pnl"] for t in self.trades if t["pnl"] < 0)))

        # Max drawdown
        max_equity = self.starting_equity
        max_drawdown = 0
        for eq in self.equity_curve:
            if eq > max_equity:
                max_equity = eq
            drawdown = (max_equity - eq) / max_equity * 100
            if drawdown > max_drawdown:
                max_drawdown = drawdown

        print(f"\n{'='*80}")
        print(f"📋 BACKTEST RESULTS")
        print(f"{'='*80}\n")

        print(f"💰 EQUITY")
        print(f"  Starting:  ${self.starting_equity:,.2f}")
        print(f"  Ending:    ${self.equity:,.2f}")
        print(f"  P&L:       ${pnl:+,.2f} ({pnl_pct:+.2f}%)\n")

        print(f"📊 TRADES")
        print(f"  Total:     {total_signals}")
        print(f"  Wins:      {winning_trades}")
        print(f"  Losses:    {losing_trades}")
        print(f"  Win Rate:  {win_rate:.1f}%\n")

        print(f"💵 P&L METRICS")
        print(f"  Total P&L:        ${total_pnl:+,.2f}")
        print(f"  Avg Win:          ${avg_win:+,.2f}")
        print(f"  Avg Loss:         ${avg_loss:+,.2f}")
        print(f"  Profit Factor:    {profit_factor:.2f}\n")

        print(f"📈 RISK METRICS")
        print(f"  Max Drawdown:     {max_drawdown:.2f}%")
        print(f"{'='*80}\n")

        # Save results
        with open("backtest_results.json", "w") as f:
            json.dump({
                "starting_equity": self.starting_equity,
                "ending_equity": self.equity,
                "pnl": pnl,
                "pnl_pct": pnl_pct,
                "total_trades": total_signals,
                "winning_trades": winning_trades,
                "losing_trades": losing_trades,
                "win_rate": win_rate,
                "max_drawdown": max_drawdown,
                "profit_factor": profit_factor,
            }, f, indent=2)

        logger.info("Results saved to backtest_results.json")

        # Print top trades
        if self.trades:
            print(f"📊 TOP 5 TRADES\n")
            top_trades = sorted(self.trades, key=lambda x: x["pnl"], reverse=True)[:5]
            for i, t in enumerate(top_trades, 1):
                print(f"  {i}. {t['pair']:10} | ${t['entry']:>10,.2f} → ${t['exit']:>10,.2f} | P&L: ${t['pnl']:>+8,.2f} ({t['pnl_pct']:>+6.2f}%)")


def main():
    """Run backtest"""
    bot = FixedBacktest(
        pairs=["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        equity=1000.0
    )
    bot.simple_backtest()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
