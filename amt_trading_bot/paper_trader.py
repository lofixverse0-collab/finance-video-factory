#!/usr/bin/env python3
"""
Paper Trading Bot: Uses REAL Binance data, simulates trades
No API keys needed - perfect for learning and backtesting
Synchronous version for easier debugging
"""

import logging
import sys
import time
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import pandas as pd
import requests

# Import bot modules
from volume_profile import VolumeProfileEngine
from orderflow import OrderFlowEngine
from strategy import StrategyEngine, MarketSession
from risk_manager import RiskManager

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('paper_trading.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class SimplePaperBot:
    """Simple paper trading bot using real Binance data"""

    BINANCE_API = "https://fapi.binance.com"

    def __init__(self, pairs: List[str] = None, equity: float = 100.0):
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

        self.pair_data: Dict = {}
        self.trades_log: List = []
        self.iteration = 0

        logger.info(f"Paper Bot initialized | Equity: ${equity:.2f} | Pairs: {self.pairs}")

    def fetch_ohlcv(self, pair: str, interval: str = "3m", limit: int = 200) -> Optional[pd.DataFrame]:
        """Fetch OHLCV from Binance PUBLIC API"""
        try:
            url = f"{self.BINANCE_API}/fapi/v1/klines"
            params = {"symbol": pair, "interval": interval, "limit": min(limit, 1000)}

            response = requests.get(url, params=params, timeout=5)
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

            return df
        except Exception as e:
            logger.error(f"Error fetching OHLCV {pair}: {e}")
            return None

    def fetch_volume_24h(self, pair: str) -> Dict:
        """Fetch 24h stats"""
        try:
            url = f"{self.BINANCE_API}/fapi/v1/ticker/24hr"
            params = {"symbol": pair}

            response = requests.get(url, params=params, timeout=5)
            response.raise_for_status()

            data = response.json()
            return {
                "last_price": float(data.get("lastPrice", 0)),
                "24h_change": float(data.get("priceChangePercent", 0)),
                "quote_volume": float(data.get("quoteVolume", 0)),
            }
        except Exception as e:
            logger.error(f"Error fetching 24h stats for {pair}: {e}")
            return {"last_price": 0, "24h_change": 0, "quote_volume": 0}

    def fetch_trades(self, pair: str, limit: int = 100) -> Optional[pd.DataFrame]:
        """Fetch recent aggTrades"""
        try:
            url = f"{self.BINANCE_API}/fapi/v1/aggTrades"
            params = {"symbol": pair, "limit": min(limit, 1000)}

            response = requests.get(url, params=params, timeout=5)
            response.raise_for_status()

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

            return df
        except Exception as e:
            logger.error(f"Error fetching trades for {pair}: {e}")
            return None

    def fetch_pair_data(self, pair: str):
        """Fetch all data for a pair"""
        ohlcv = self.fetch_ohlcv(pair)
        stats = self.fetch_volume_24h(pair)
        trades = self.fetch_trades(pair)

        if ohlcv is None or ohlcv.empty:
            return False

        self.pair_data[pair] = {
            "ohlcv": ohlcv,
            "stats": stats,
            "trades": trades,
            "last_price": stats["last_price"],
        }
        return True

    def analyze_pair(self, pair: str) -> Optional[Dict]:
        """Analyze pair for signals"""
        if pair not in self.pair_data:
            return None

        data = self.pair_data[pair]
        ohlcv = data["ohlcv"]
        trades = data["trades"]
        volume_24h = data["stats"]["quote_volume"]

        # Compute volume profile
        profile = self.volume_engine.compute_profile(ohlcv)

        # Detect regime
        regime, regime_details = self.volume_engine.detect_regime(ohlcv, profile)

        # Order flow
        cvd = 0.0
        big_trades = []
        if trades is not None and not trades.empty:
            trades["is_buyer_maker"] = trades["is_buyer_maker"].astype(bool)
            buy_vol = trades[trades["is_buyer_maker"] == False]["quantity"].sum()
            sell_vol = trades[trades["is_buyer_maker"] == True]["quantity"].sum()
            total = buy_vol + sell_vol
            cvd = (buy_vol - sell_vol) / total if total > 0 else 0.0
            big_trades = self.orderflow_engine.detect_big_trades(trades, volume_24h) if volume_24h > 0 else []

        # Session & signal
        now = datetime.utcnow()
        session = self.strategy_engine.get_market_session(now.hour, now.minute, now.weekday())

        signal, details = self.strategy_engine.generate_signal(
            pair=pair,
            session=session,
            candle_df=ohlcv,
            volume_profile=profile,
            big_trades=big_trades,
            cvd_momentum=cvd,
            absorption=None,
            order_flow_signal={"signal": "NEUTRAL"},
        )

        return {
            "pair": pair,
            "signal": signal,
            "regime": regime,
            "cvd": cvd,
            "profile": profile,
            "price": float(ohlcv["close"].iloc[-1]),
            "session": session.value,
            "details": details,
        }

    def execute_signal(self, analysis: Dict):
        """Execute trade"""
        if not analysis["signal"]:
            return

        pair = analysis["pair"]
        if pair in self.risk_manager.open_positions:
            return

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
            return

        # Stops & targets
        stops = self.risk_manager.calculate_stops_and_targets(
            entry_price=price,
            absorption_point=None,
            lvn_price=profile["lvn"][0] if profile["lvn"] else None,
            poc=profile["poc"],
            pdh=None,
            pdl=None,
            side="LONG" if signal == "BUY" else "SHORT",
            model=analysis["details"].get("model", "TREND"),
        )

        if not stops.get("is_valid"):
            return

        # Create position
        pos = self.risk_manager.add_position(
            pair=pair,
            side="LONG" if signal == "BUY" else "SHORT",
            entry_price=price,
            quantity=qty,
            stop_loss=stops["stop_loss"],
            take_profit=stops["take_profit_1"],
            model=analysis["details"].get("model", "TREND"),
        )

        if pos:
            logger.info(f"✅ ENTRY {pair} {signal} @ ${price:.2f} x {qty:.4f}")

    def update_positions(self):
        """Check open positions against current prices"""
        pairs_to_close = []

        for pair, pos in list(self.risk_manager.open_positions.items()):
            if pair not in self.pair_data:
                continue

            price = self.pair_data[pair]["last_price"]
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
                logger.info(f"❌ EXIT {pair} {reason} @ ${price:.2f} | P&L: ${result['net_pnl']:.2f}")

    def print_status(self):
        """Print status"""
        pnl = self.equity - self.starting_equity
        pnl_pct = (pnl / self.starting_equity) * 100 if self.starting_equity > 0 else 0
        wr = (self.risk_manager.winning_trades / max(1, self.risk_manager.total_trades) * 100)

        print(f"\n{'─'*80}")
        print(f"⏱️  Iteration {self.iteration} | 💰 Equity: ${self.equity:.2f} ({pnl:+.2f} | {pnl_pct:+.2f}%)")
        print(f"📊 Trades: {self.risk_manager.total_trades} W/L | Win Rate: {wr:.1f}% | "
              f"Open: {len(self.risk_manager.open_positions)}")

        if self.risk_manager.open_positions:
            for p, pos in self.risk_manager.open_positions.items():
                curr = self.pair_data[p]["last_price"]
                pnl_trade = curr - pos.entry_price if pos.side == "LONG" else pos.entry_price - curr
                pnl_pct_trade = (pnl_trade / pos.entry_price) * 100
                print(f"   • {p} {pos.side} @ ${pos.entry_price:.2f} → ${curr:.2f} | P&L: {pnl_pct_trade:+.2f}%")
        print(f"{'─'*80}")

    def run(self, iterations: int = 5):
        """Main loop"""
        print(f"\n{'='*80}")
        print(f"🤖 PAPER TRADING BOT - REAL BINANCE DATA")
        print(f"{'='*80}")
        print(f"Starting Equity: ${self.starting_equity:.2f}")
        print(f"Pairs: {', '.join(self.pairs)}")
        print(f"Iterations: {iterations}")
        print(f"{'='*80}\n")

        try:
            for i in range(iterations):
                self.iteration = i + 1
                logger.info(f"\n========== ITERATION {self.iteration} ==========")

                # Fetch data
                logger.info("Fetching real data from Binance...")
                for pair in self.pairs:
                    if self.fetch_pair_data(pair):
                        price = self.pair_data[pair]["last_price"]
                        change = self.pair_data[pair]["stats"]["24h_change"]
                        logger.info(f"✅ {pair}: ${price:,.2f} ({change:+.2f}%)")

                # Analyze
                logger.info("Analyzing signals...")
                analyses = []
                for pair in self.pairs:
                    analysis = self.analyze_pair(pair)
                    if analysis:
                        analyses.append(analysis)
                        signal = analysis["signal"] or "NONE"
                        logger.info(f"{pair}: {analysis['regime']} | CVD: {analysis['cvd']:+.3f} | Signal: {signal}")

                # Execute
                logger.info("Executing signals...")
                for a in analyses:
                    self.execute_signal(a)

                # Update
                logger.info("Updating positions...")
                self.update_positions()

                # Status
                self.print_status()

                # Sleep before next iteration
                if i < iterations - 1:
                    logger.info(f"Waiting 30s for next iteration...")
                    time.sleep(30)

        except KeyboardInterrupt:
            logger.info("\n⏹️  Bot stopped by user")
        except Exception as e:
            logger.error(f"❌ Error: {e}", exc_info=True)

        # Final summary
        pnl = self.equity - self.starting_equity
        pnl_pct = (pnl / self.starting_equity) * 100
        wr = (self.risk_manager.winning_trades / max(1, self.risk_manager.total_trades) * 100)

        print(f"\n{'='*80}")
        print(f"📋 FINAL SUMMARY")
        print(f"{'='*80}")
        print(f"Starting Equity: ${self.starting_equity:.2f}")
        print(f"Final Equity:    ${self.equity:.2f}")
        print(f"P&L:             ${pnl:+.2f} ({pnl_pct:+.2f}%)")
        print(f"Total Trades:    {self.risk_manager.total_trades}")
        print(f"Win Rate:        {wr:.1f}%")
        print(f"{'='*80}\n")


def main():
    bot = SimplePaperBot(
        pairs=["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"],
        equity=100.0
    )
    bot.run(iterations=5)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
