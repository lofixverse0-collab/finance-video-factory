#!/usr/bin/env python3
"""
Backtest Engine: Test AMT strategy on real historical Binance data
Downloads historical candles and runs full strategy simulation with P&L tracking
"""

import logging
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import pandas as pd
import requests
import json
from pathlib import Path

# Import bot modules
from volume_profile import VolumeProfileEngine
from orderflow import OrderFlowEngine
from strategy import StrategyEngine, MarketSession
from risk_manager import RiskManager

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('backtest.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class BacktestEngine:
    """Backtest AMT strategy on historical data"""

    BINANCE_API = "https://fapi.binance.com"

    def __init__(self, pairs: List[str] = None, equity: float = 1000.0):
        self.pairs = pairs or ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
        self.equity = equity
        self.starting_equity = equity

        # Initialize components
        self.volume_engine = VolumeProfileEngine(vah_val_percentile=70, lvn_percentile=20)
        self.orderflow_engine = OrderFlowEngine(big_trade_threshold_pct=0.05)
        self.strategy_engine = StrategyEngine()
        self.risk_manager = RiskManager(
            account_equity=equity,
            risk_per_trade_pct=1.0,
            max_daily_loss_pct=3.0,
            max_open_positions=1,
            leverage=5,
        )

        self.trades = []
        self.daily_pnl = []
        self.equity_curve = [equity]

        logger.info(f"Backtest initialized | Equity: ${equity:.2f} | Pairs: {self.pairs}")

    def fetch_historical_data(self, pair: str, interval: str = "1h", days: int = 30) -> Optional[pd.DataFrame]:
        """Fetch historical OHLCV data from Binance"""
        try:
            url = f"{self.BINANCE_API}/fapi/v1/klines"

            # Calculate how many candles we need
            if interval == "1h":
                limit = days * 24
            elif interval == "4h":
                limit = days * 6
            elif interval == "1d":
                limit = days
            else:
                limit = 1000

            limit = min(limit, 1000)  # Binance max

            params = {
                "symbol": pair,
                "interval": interval,
                "limit": limit,
            }

            logger.info(f"Fetching {limit} {interval} candles for {pair}...")
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()

            data = response.json()
            if not data:
                logger.warning(f"No data returned for {pair}")
                return None

            df = pd.DataFrame(data, columns=[
                "open_time", "open", "high", "low", "close", "volume",
                "close_time", "quote_volume", "trades", "taker_buy_base", "taker_buy_quote", "ignore"
            ])

            # Convert types
            df["open_time"] = pd.to_datetime(df["open_time"], unit="ms")
            for col in ["open", "high", "low", "close", "volume", "quote_volume"]:
                df[col] = pd.to_numeric(df[col])

            df = df.sort_values("open_time").reset_index(drop=True)

            logger.info(f"✅ Fetched {len(df)} candles for {pair} ({df['open_time'].min()} to {df['open_time'].max()})")
            return df

        except Exception as e:
            logger.error(f"Error fetching historical data for {pair}: {e}")
            return None

    def analyze_candle(self, pair: str, candles_df: pd.DataFrame, idx: int) -> Optional[Dict]:
        """Analyze a single candle and generate signal"""
        if idx < 50:  # Need enough history for volume profile
            return None

        # Use last 50 candles for analysis
        analysis_df = candles_df.iloc[max(0, idx-50):idx+1]

        try:
            # Volume profile
            profile = self.volume_engine.compute_profile(analysis_df)

            # Regime
            regime, regime_details = self.volume_engine.detect_regime(analysis_df, profile)

            # Simplified order flow (we don't have tick data in backtest)
            cvd_momentum = (analysis_df["close"].iloc[-1] - analysis_df["close"].iloc[-10]) / analysis_df["close"].iloc[-10]

            # Session
            ts = candles_df.iloc[idx]["open_time"]
            session = self.strategy_engine.get_market_session(ts.hour, ts.minute, ts.weekday())

            # Simple signal logic
            signal = None
            if regime == "IMBALANCE" and session.value == "TREND_FOLLOWING":
                if cvd_momentum > 0.01:
                    signal = "BUY"
                elif cvd_momentum < -0.01:
                    signal = "SELL"

            return {
                "pair": pair,
                "time": ts,
                "signal": signal,
                "regime": regime,
                "cvd": cvd_momentum,
                "price": float(analysis_df["close"].iloc[-1]),
                "profile": profile,
            }

        except Exception as e:
            logger.debug(f"Error analyzing candle for {pair}: {e}")
            return None

    def execute_trade(self, analysis: Dict, candles_df: pd.DataFrame, idx: int) -> Optional[Dict]:
        """Execute trade if signal generated"""
        if not analysis["signal"]:
            return None

        pair = analysis["pair"]
        if pair in self.risk_manager.open_positions:
            return None  # Only one position per pair

        price = analysis["price"]
        signal = analysis["signal"]
        profile = analysis["profile"]

        # Position sizing
        sl = profile["val"] if signal == "BUY" else profile["vah"]
        qty, valid = self.risk_manager.calculate_position_size(
            entry_price=price,
            stop_loss=sl,
            min_notional=10,
            step_size=0.001,
        )

        if not valid or qty == 0:
            return None

        # Stops & targets
        stops = self.risk_manager.calculate_stops_and_targets(
            entry_price=price,
            absorption_point=None,
            lvn_price=profile["lvn"][0] if profile["lvn"] else None,
            poc=profile["poc"],
            pdh=None,
            pdl=None,
            side="LONG" if signal == "BUY" else "SHORT",
            model="TREND",
        )

        if not stops.get("is_valid"):
            return None

        # Create position
        pos = self.risk_manager.add_position(
            pair=pair,
            side="LONG" if signal == "BUY" else "SHORT",
            entry_price=price,
            quantity=qty,
            stop_loss=stops["stop_loss"],
            take_profit=stops["take_profit_1"],
            model="TREND",
            max_hold_candles=20,
        )

        if pos:
            logger.info(f"ENTRY: {pair} {signal} @ ${price:.2f} | SL: ${stops['stop_loss']:.2f} | TP: ${stops['take_profit_1']:.2f}")
            return {
                "pair": pair,
                "time": analysis["time"],
                "side": signal,
                "entry_price": price,
                "quantity": qty,
                "stop_loss": stops["stop_loss"],
                "take_profit": stops["take_profit_1"],
            }

        return None

    def update_positions(self, candles_df: pd.DataFrame, idx: int):
        """Update open positions"""
        pairs_to_close = []

        current_prices = {}
        for pair in self.pairs:
            # Find pair in dataframe (this is simplified - assumes same index)
            if idx < len(candles_df):
                current_prices[pair] = float(candles_df.iloc[idx]["close"])

        for pair, pos in list(self.risk_manager.open_positions.items()):
            if pair not in current_prices:
                continue

            price = current_prices[pair]
            reason = None

            if pos.side == "LONG":
                if price <= pos.stop_loss:
                    reason = "STOP_LOSS"
                elif price >= pos.take_profit:
                    reason = "TAKE_PROFIT"
            else:
                if price >= pos.stop_loss:
                    reason = "STOP_LOSS"
                elif price <= pos.take_profit:
                    reason = "TAKE_PROFIT"

            if reason:
                pairs_to_close.append((pair, price, reason, candles_df.iloc[idx]["open_time"]))

        for pair, price, reason, ts in pairs_to_close:
            result = self.risk_manager.close_position(pair, price, reason)
            if result:
                self.equity = self.risk_manager.account_equity
                self.equity_curve.append(self.equity)
                logger.info(f"EXIT: {pair} {reason} @ ${price:.2f} | P&L: ${result['net_pnl']:.2f}")

                self.trades.append({
                    "pair": pair,
                    "entry_time": candles_df.iloc[0]["open_time"],
                    "exit_time": ts,
                    "side": result["side"],
                    "entry_price": result["entry_price"],
                    "exit_price": result["exit_price"],
                    "quantity": result["quantity"],
                    "pnl": result["net_pnl"],
                    "pnl_pct": result["pnl_pct"],
                    "reason": reason,
                })

    def backtest(self):
        """Run full backtest"""
        print(f"\n{'='*80}")
        print(f"🤖 BACKTEST: AMT STRATEGY ON REAL HISTORICAL DATA")
        print(f"{'='*80}")
        print(f"Starting Equity: ${self.starting_equity:.2f}")
        print(f"Pairs: {', '.join(self.pairs)}")
        print(f"{'='*80}\n")

        try:
            # Fetch historical data for each pair
            all_candles = {}
            for pair in self.pairs:
                df = self.fetch_historical_data(pair, interval="1h", days=90)
                if df is not None and len(df) > 0:
                    all_candles[pair] = df

            if not all_candles:
                logger.error("No historical data fetched")
                return

            # Find common time range
            min_time = max(df["open_time"].min() for df in all_candles.values())
            max_time = min(df["open_time"].max() for df in all_candles.values())

            logger.info(f"\nBacktest period: {min_time} to {max_time}")

            # Generate time series
            current_time = min_time
            iteration = 0

            while current_time <= max_time:
                iteration += 1

                if iteration % 100 == 0:
                    logger.info(f"Processing {current_time}... | Trades: {len(self.trades)} | Equity: ${self.equity:.2f}")

                # Analyze each pair
                for pair in self.pairs:
                    if pair not in all_candles:
                        continue

                    df = all_candles[pair]

                    # Find matching candle
                    matching = df[df["open_time"] == current_time]
                    if matching.empty:
                        continue

                    idx = matching.index[0]

                    # Analyze
                    analysis = self.analyze_candle(pair, df, idx)
                    if analysis:
                        # Execute
                        self.execute_trade(analysis, df, idx)

                # Update positions (simple version - just check all pairs at this time)
                for pair in self.pairs:
                    if pair in all_candles:
                        df = all_candles[pair]
                        matching = df[df["open_time"] == current_time]
                        if not matching.empty:
                            idx = matching.index[0]
                            self.update_positions(df, idx)

                # Move to next time
                current_time += timedelta(hours=1)

            # Print results
            self.print_results()

        except Exception as e:
            logger.error(f"Backtest error: {e}", exc_info=True)

    def print_results(self):
        """Print backtest results"""
        pnl = self.equity - self.starting_equity
        pnl_pct = (pnl / self.starting_equity) * 100 if self.starting_equity > 0 else 0

        winning_trades = sum(1 for t in self.trades if t["pnl"] > 0)
        losing_trades = sum(1 for t in self.trades if t["pnl"] < 0)
        total_trades = len(self.trades)

        win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0

        total_pnl = sum(t["pnl"] for t in self.trades)
        avg_win = sum(t["pnl"] for t in self.trades if t["pnl"] > 0) / max(1, winning_trades)
        avg_loss = sum(t["pnl"] for t in self.trades if t["pnl"] < 0) / max(1, losing_trades)

        profit_factor = abs(sum(t["pnl"] for t in self.trades if t["pnl"] > 0)) / max(0.001, abs(sum(t["pnl"] for t in self.trades if t["pnl"] < 0)))

        # Find max drawdown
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
        print(f"  Starting: ${self.starting_equity:,.2f}")
        print(f"  Ending:   ${self.equity:,.2f}")
        print(f"  P&L:      ${pnl:+,.2f} ({pnl_pct:+.2f}%)\n")

        print(f"📊 TRADES")
        print(f"  Total:    {total_trades}")
        print(f"  Winning:  {winning_trades}")
        print(f"  Losing:   {losing_trades}")
        print(f"  Win Rate: {win_rate:.1f}%\n")

        print(f"💵 P&L METRICS")
        print(f"  Total P&L:        ${total_pnl:+,.2f}")
        print(f"  Avg Win:          ${avg_win:+,.2f}")
        print(f"  Avg Loss:         ${avg_loss:+,.2f}")
        print(f"  Profit Factor:    {profit_factor:.2f}\n")

        print(f"📈 RISK METRICS")
        print(f"  Max Drawdown:     {max_drawdown:.2f}%")
        print(f"  Sharpe Ratio:     N/A (need daily returns)")
        print(f"{'='*80}\n")

        # Save trades
        trades_file = "backtest_trades.json"
        with open(trades_file, "w") as f:
            json.dump(self.trades, f, indent=2, default=str)
        logger.info(f"Trades saved to {trades_file}")

        # Print top trades
        if self.trades:
            print(f"📊 TOP 5 TRADES\n")
            top_trades = sorted(self.trades, key=lambda x: x["pnl"], reverse=True)[:5]
            for i, t in enumerate(top_trades, 1):
                print(f"  {i}. {t['pair']} {t['side']} | Entry: ${t['entry_price']:.2f} | "
                      f"Exit: ${t['exit_price']:.2f} | P&L: ${t['pnl']:+.2f} ({t['pnl_pct']:+.2f}%)")


def main():
    """Run backtest"""
    bot = BacktestEngine(
        pairs=["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        equity=1000.0
    )
    bot.backtest()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
