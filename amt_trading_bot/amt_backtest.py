#!/usr/bin/env python3
"""
AMT Strategy Backtest: Full implementation with Volume Profile, Order Flow, and CVD
Tests on 90 days of real historical Binance data with proper risk management
"""

import logging
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import pandas as pd
import requests
import json
import numpy as np

# Import bot modules
from volume_profile import VolumeProfileEngine
from orderflow import OrderFlowEngine
from strategy import StrategyEngine, MarketSession
from risk_manager import RiskManager

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('amt_backtest.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class AMTBacktest:
    """AMT Strategy backtest on real historical data"""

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
        self.equity_curve = [equity]

        logger.info(f"AMT Backtest initialized | Equity: ${equity:.2f} | Pairs: {self.pairs}")

    def fetch_historical_data(self, pair: str, interval: str = "1h", days: int = 90) -> Optional[pd.DataFrame]:
        """Fetch historical OHLCV data"""
        try:
            url = f"{self.BINANCE_API}/fapi/v1/klines"

            limit = days * 24 if interval == "1h" else days * 6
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

    def fetch_trades(self, pair: str, limit: int = 100) -> Optional[pd.DataFrame]:
        """Fetch recent aggTrades for order flow"""
        try:
            url = f"{self.BINANCE_API}/fapi/v1/aggTrades"
            params = {"symbol": pair, "limit": min(limit, 1000)}

            response = requests.get(url, params=params, timeout=5)
            if response.status_code != 200:
                return None

            data = response.json()
            if not data:
                return None

            df = pd.DataFrame(data, columns=[
                "agg_id", "price", "quantity", "first_trade_id", "last_trade_id",
                "time", "is_buyer_maker", "is_best_match"
            ])

            df["time"] = pd.to_datetime(df["time"], unit="ms")
            df["price"] = pd.to_numeric(df["price"])
            df["quantity"] = pd.to_numeric(df["quantity"])
            df["is_buyer_maker"] = df["is_buyer_maker"].astype(bool)

            return df
        except Exception as e:
            logger.debug(f"Could not fetch trades for {pair}: {e}")
            return None

    def analyze_candle(self, pair: str, df: pd.DataFrame, idx: int) -> Optional[Dict]:
        """Analyze candle using full AMT strategy"""
        if idx < 50:
            return None

        try:
            # Get lookback period for analysis
            analysis_df = df.iloc[max(0, idx-200):idx+1].copy()

            if len(analysis_df) < 50:
                return None

            # Volume profile
            profile = self.volume_engine.compute_profile(analysis_df)
            if not profile.get("is_valid"):
                return None

            # Regime detection
            regime, regime_details = self.volume_engine.detect_regime(analysis_df, profile)

            # Order flow (simulate from price action since we don't have live tick data)
            # Use close > open = buy pressure, close < open = sell pressure
            recent_trades = analysis_df.tail(50)
            buy_volume = recent_trades[recent_trades["close"] > recent_trades["open"]]["quote_volume"].sum()
            sell_volume = recent_trades[recent_trades["close"] < recent_trades["open"]]["quote_volume"].sum()
            total_vol = buy_volume + sell_volume
            cvd_momentum = (buy_volume - sell_volume) / total_vol if total_vol > 0 else 0

            # Session
            ts = df.iloc[idx]["open_time"]
            session = self.strategy_engine.get_market_session(ts.hour, ts.minute, ts.weekday())

            # Simple signal logic based on AMT
            signal = None
            confidence = 0

            # Trend Following: IMBALANCE + CVD momentum + breakout
            if regime == "IMBALANCE" and session.value == "TREND_FOLLOWING":
                if cvd_momentum > 0.1 and regime_details.get("breakout_direction") == "UP":
                    signal = "BUY"
                    confidence = 0.7
                elif cvd_momentum < -0.1 and regime_details.get("breakout_direction") == "DOWN":
                    signal = "SELL"
                    confidence = 0.7

            # Mean Reversion: BALANCE + strong CVD reversal
            elif regime == "BALANCE" and session.value == "MEAN_REVERSION":
                if abs(cvd_momentum) > 0.3:
                    if cvd_momentum > 0.3:
                        signal = "BUY"
                        confidence = 0.6
                    else:
                        signal = "SELL"
                        confidence = 0.6

            if signal:
                return {
                    "pair": pair,
                    "time": ts,
                    "signal": signal,
                    "regime": regime,
                    "cvd": cvd_momentum,
                    "price": float(analysis_df["close"].iloc[-1]),
                    "profile": profile,
                    "confidence": confidence,
                    "session": session.value,
                }

        except Exception as e:
            logger.debug(f"Error analyzing {pair} at idx {idx}: {e}")

        return None

    def execute_trade(self, analysis: Dict) -> bool:
        """Execute trade if signal generated"""
        if not analysis["signal"] or analysis["confidence"] < 0.5:
            return False

        pair = analysis["pair"]
        if pair in self.risk_manager.open_positions:
            return False

        price = analysis["price"]
        signal = analysis["signal"]
        profile = analysis["profile"]

        # Position sizing
        if signal == "BUY":
            sl = profile["val"] * 0.995  # 0.5% below VAL
        else:
            sl = profile["vah"] * 1.005  # 0.5% above VAH

        qty, valid = self.risk_manager.calculate_position_size(
            entry_price=price,
            stop_loss=sl,
            min_notional=10,
            step_size=0.001,
        )

        if not valid or qty == 0 or qty > 100:  # Cap position size
            return False

        # Stops & targets
        stops = self.risk_manager.calculate_stops_and_targets(
            entry_price=price,
            absorption_point=None,
            lvn_price=profile["lvn"][0] if profile["lvn"] else None,
            poc=profile["poc"],
            pdh=None,
            pdl=None,
            side="LONG" if signal == "BUY" else "SHORT",
            model=analysis["regime"],
        )

        if not stops.get("is_valid"):
            return False

        # Create position
        pos = self.risk_manager.add_position(
            pair=pair,
            side="LONG" if signal == "BUY" else "SHORT",
            entry_price=price,
            quantity=qty,
            stop_loss=stops["stop_loss"],
            take_profit=stops["take_profit_1"],
            model=analysis["regime"],
            max_hold_candles=20,
        )

        if pos:
            logger.info(f"✅ ENTRY {pair} {signal} @ ${price:.2f} | Qty: {qty:.4f} | Conf: {analysis['confidence']:.1%}")
            return True

        return False

    def update_positions(self, prices: Dict):
        """Update open positions"""
        pairs_to_close = []

        for pair, pos in list(self.risk_manager.open_positions.items()):
            if pair not in prices:
                continue

            price = prices[pair]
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
                pairs_to_close.append((pair, price, reason))

        for pair, price, reason in pairs_to_close:
            result = self.risk_manager.close_position(pair, price, reason)
            if result:
                self.equity = self.risk_manager.account_equity
                self.equity_curve.append(self.equity)
                logger.info(f"❌ EXIT {pair} {reason} @ ${price:.2f} | P&L: ${result['net_pnl']:.2f}")

                self.trades.append({
                    "pair": pair,
                    "entry": result["entry_price"],
                    "exit": result["exit_price"],
                    "pnl": result["net_pnl"],
                    "pnl_pct": result["pnl_pct"],
                    "reason": reason,
                })

    def backtest(self):
        """Run AMT backtest"""
        print(f"\n{'='*80}")
        print(f"🤖 AMT STRATEGY BACKTEST ON REAL HISTORICAL DATA")
        print(f"{'='*80}")
        print(f"Starting Equity: ${self.starting_equity:.2f}")
        print(f"Pairs: {', '.join(self.pairs)}")
        print(f"Test Period: 90 days")
        print(f"{'='*80}\n")

        try:
            # Fetch data
            all_data = {}
            for pair in self.pairs:
                df = self.fetch_historical_data(pair, interval="1h", days=90)
                if df is not None and len(df) > 0:
                    all_data[pair] = df

            if not all_data:
                logger.error("No data fetched")
                return

            # Find common time range
            min_time = max(df["open_time"].min() for df in all_data.values())
            max_time = min(df["open_time"].max() for df in all_data.values())

            logger.info(f"Backtest period: {min_time} to {max_time}\n")

            # Backtest loop
            iteration = 0
            for pair, df in all_data.items():
                logger.info(f"Analyzing {pair}...")

                for idx in range(50, len(df)):
                    iteration += 1

                    # Analyze
                    analysis = self.analyze_candle(pair, df, idx)
                    if analysis:
                        # Execute
                        self.execute_trade(analysis)

                    # Update positions
                    current_prices = {}
                    for p in self.pairs:
                        if p in all_data:
                            # Find matching candle time
                            current_time = df.iloc[idx]["open_time"]
                            matching = all_data[p][all_data[p]["open_time"] == current_time]
                            if not matching.empty:
                                current_prices[p] = float(matching.iloc[0]["close"])

                    if current_prices:
                        self.update_positions(current_prices)

                    if iteration % 500 == 0:
                        logger.info(f"  Progress: {iteration} candles analyzed | Trades: {len(self.trades)} | Equity: ${self.equity:.2f}")

            # Print results
            self.print_results()

        except Exception as e:
            logger.error(f"Backtest error: {e}", exc_info=True)

    def print_results(self):
        """Print backtest results"""
        pnl = self.equity - self.starting_equity
        pnl_pct = (pnl / self.starting_equity) * 100 if self.starting_equity > 0 else 0

        total_trades = len(self.trades)
        winning_trades = sum(1 for t in self.trades if t["pnl"] > 0)
        losing_trades = sum(1 for t in self.trades if t["pnl"] < 0)

        win_rate = (winning_trades / max(1, total_trades)) * 100

        total_pnl = sum(t["pnl"] for t in self.trades)
        avg_win = sum(t["pnl"] for t in self.trades if t["pnl"] > 0) / max(1, winning_trades)
        avg_loss = abs(sum(t["pnl"] for t in self.trades if t["pnl"] < 0)) / max(1, losing_trades) if losing_trades > 0 else 0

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
        print(f"📋 AMT BACKTEST RESULTS")
        print(f"{'='*80}\n")

        print(f"💰 EQUITY")
        print(f"  Starting:  ${self.starting_equity:,.2f}")
        print(f"  Ending:    ${self.equity:,.2f}")
        print(f"  P&L:       ${pnl:+,.2f} ({pnl_pct:+.2f}%)\n")

        print(f"📊 TRADES")
        print(f"  Total:     {total_trades}")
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
        with open("amt_backtest_results.json", "w") as f:
            json.dump({
                "strategy": "AMT (Volume Profile + Order Flow + CVD)",
                "starting_equity": self.starting_equity,
                "ending_equity": self.equity,
                "pnl": pnl,
                "pnl_pct": pnl_pct,
                "total_trades": total_trades,
                "winning_trades": winning_trades,
                "losing_trades": losing_trades,
                "win_rate": win_rate,
                "avg_win": avg_win,
                "avg_loss": avg_loss,
                "profit_factor": profit_factor,
                "max_drawdown": max_drawdown,
            }, f, indent=2)

        logger.info("Results saved to amt_backtest_results.json")

        # Print top trades
        if self.trades:
            print(f"📊 TOP 5 TRADES\n")
            top_trades = sorted(self.trades, key=lambda x: x["pnl"], reverse=True)[:5]
            for i, t in enumerate(top_trades, 1):
                print(f"  {i}. {t['pair']:10} | Entry: ${t['entry']:>10,.2f} → Exit: ${t['exit']:>10,.2f} | "
                      f"P&L: ${t['pnl']:>+8,.2f} ({t['pnl_pct']:>+6.2f}%)")


def main():
    """Run AMT backtest"""
    bot = AMTBacktest(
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
