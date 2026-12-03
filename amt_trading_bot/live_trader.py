"""
Live Trading Bot: Main orchestrator with Rich dashboard
Binance Futures Testnet/Live with hot-reloadable config
"""

import asyncio
import logging
import yaml
import sys
import os
from datetime import datetime
from typing import Dict, List, Optional
from pathlib import Path
from collections import defaultdict
import pandas as pd
import numpy as np

# Rich dashboard
from rich.console import Console
from rich.table import Table
from rich.live import Live
from rich.panel import Panel
from rich.text import Text
from rich.layout import Layout

# Local modules
from data_loader import DataLoader
from volume_profile import VolumeProfileEngine
from orderflow import OrderFlowEngine
from strategy import StrategyEngine, MarketSession
from risk_manager import RiskManager
from ws_manager import BinanceFuturesWebSocket

logger = logging.getLogger(__name__)
console = Console()


class LiveTradingBot:
    """Main trading bot orchestrator"""

    def __init__(self, config_path: str = "config.yaml"):
        self.config_path = config_path
        self.config = self._load_config()

        # Initialize components
        self.data_loader = DataLoader(testnet=self.config["environment"] == "testnet")
        self.volume_engine = VolumeProfileEngine(
            vah_val_percentile=self.config["volume_profile_window"],
            lvn_percentile=self.config["lvn_percentile"],
        )
        self.orderflow_engine = OrderFlowEngine(
            big_trade_threshold_pct=self.config["big_trade_threshold_pct"],
            min_cluster_size=self.config["min_big_trade_cluster_size"],
            cluster_window_sec=self.config["big_trade_cluster_window_sec"],
        )
        self.strategy_engine = StrategyEngine()
        self.risk_manager = RiskManager(
            account_equity=self.config["equity"],
            risk_per_trade_pct=self.config["risk_per_trade_pct"],
            max_daily_loss_pct=self.config["max_daily_loss_pct"],
            max_open_positions=self.config["max_open_positions"],
            maker_fee_pct=self.config["maker_fee_pct"],
            taker_fee_pct=self.config["taker_fee_pct"],
            leverage=self.config["leverage"],
        )

        # Pair data tracking
        self.pair_candles: Dict[str, pd.DataFrame] = {}
        self.pair_trades: Dict[str, pd.DataFrame] = {}
        self.pair_volume_24h: Dict[str, Dict] = {}
        self.pair_exchange_info: Dict[str, Dict] = {}
        self.pair_profiles: Dict[str, Dict] = {}
        self.pair_signals: Dict[str, Dict] = {}

        # State
        self.is_running = True
        self.is_paused = False
        self.last_signal_time = {}

        # WebSocket
        self.ws = None

        # Logging
        self._setup_logging()

    def _load_config(self) -> Dict:
        """Load and validate config"""
        with open(self.config_path, "r") as f:
            config = yaml.safe_load(f)

        logger.info(f"Config loaded: {len(config.get('pairs', []))} pairs, "
                   f"${config['equity']:.2f} equity")
        return config

    def _setup_logging(self):
        """Setup logging"""
        log_format = "%(asctime)s [%(levelname)s] %(message)s"
        logging.basicConfig(
            level=getattr(logging, self.config["log_level"]),
            format=log_format,
            handlers=[
                logging.FileHandler(self.config["log_file"]),
                logging.StreamHandler(),
            ],
        )

    async def initialize(self):
        """Fetch initial data for all pairs"""
        console.print("[yellow]Initializing bot...[/yellow]")

        for pair in self.config["pairs"]:
            try:
                # Fetch OHLCV
                df = await self.data_loader.fetch_ohlcv(pair, interval="3m", limit=200)
                self.pair_candles[pair] = df

                # Fetch 24h volume
                vol = await self.data_loader.fetch_24h_volume(pair)
                self.pair_volume_24h[pair] = vol

                # Fetch exchange info
                info = await self.data_loader.fetch_exchange_info(pair)
                self.pair_exchange_info[pair] = info

                # Compute initial volume profile
                profile = self.volume_engine.compute_profile(df)
                self.pair_profiles[pair] = profile

                logger.info(f"Initialized {pair}")

            except Exception as e:
                logger.error(f"Failed to initialize {pair}: {e}")

        console.print("[green]Bot initialized successfully[/green]")

    def _create_dashboard(self) -> Panel:
        """Create live dashboard panel"""
        layout = Layout()
        layout.split_column(
            Layout(name="header", size=3),
            Layout(name="metrics", size=20),
            Layout(name="footer", size=2),
        )

        # Header
        status = Text("● ON (ACTIVE)", style="green bold") if self.is_running and not self.is_paused else Text("● PAUSED", style="yellow bold")
        equity_text = f"Equity: ${self.risk_manager.account_equity:.2f}"
        daily_pnl_color = "green" if self.risk_manager.daily_pnl >= 0 else "red"
        daily_pnl_text = f"Daily P&L: ${self.risk_manager.daily_pnl:.2f}"

        header_table = Table.grid(padding=1)
        header_table.add_row(status, f"[bold]{equity_text}[/bold]", f"[{daily_pnl_color}]{daily_pnl_text}[/{daily_pnl_color}]")
        layout["header"].update(Panel(header_table, title="[bold cyan]AMT Trading Bot[/bold cyan]"))

        # Metrics table
        metrics_table = Table(title="Live Pairs", show_header=True, header_style="bold magenta")
        metrics_table.add_column("Pair", style="cyan")
        metrics_table.add_column("Price", justify="right")
        metrics_table.add_column("Regime", justify="center")
        metrics_table.add_column("CVD", justify="right")
        metrics_table.add_column("Signal", justify="center")
        metrics_table.add_column("Position", justify="center")

        # Scanning indicator
        scanning_text = f"Scanning: {len(self.config['pairs'])} / {self.config['max_pairs']} Max Pairs"

        for pair in self.config["pairs"][:5]:  # Show first 5
            profile = self.pair_profiles.get(pair, {})
            signal_info = self.pair_signals.get(pair, {})

            if pair in self.pair_candles and not self.pair_candles[pair].empty:
                price = self.pair_candles[pair]["close"].iloc[-1]
                regime = "IMBALANCE" if profile.get("is_valid") else "?"
                cvd_text = "N/A"
                signal_text = signal_info.get("signal", "NONE")
                position_text = "✓" if pair in self.risk_manager.open_positions else " "

                metrics_table.add_row(
                    pair,
                    f"{price:.2f}",
                    regime,
                    cvd_text,
                    signal_text,
                    position_text,
                )

        layout["metrics"].update(Panel(metrics_table))

        # Footer
        footer_text = f"[dim]{scanning_text} | Press 'P' to pause/resume | Trades: {self.risk_manager.total_trades}[/dim]"
        layout["footer"].update(Text(footer_text))

        return Panel(layout, expand=False)

    async def process_candle(self, pair: str, candle_data: Dict):
        """Process incoming 3m candle"""
        try:
            kline = candle_data.get("k", {})

            # Only process closed candles
            if not kline.get("x"):
                return

            # Update candles DataFrame
            new_candle = {
                "open_time": pd.Timestamp(kline["t"], unit="ms"),
                "open": float(kline["o"]),
                "high": float(kline["h"]),
                "low": float(kline["l"]),
                "close": float(kline["c"]),
                "volume": float(kline["v"]),
                "quote_volume": float(kline["q"]),
            }

            if pair in self.pair_candles:
                self.pair_candles[pair] = pd.concat(
                    [
                        self.pair_candles[pair],
                        pd.DataFrame([new_candle]),
                    ],
                    ignore_index=True,
                ).tail(200)

            # Recompute volume profile
            profile = self.volume_engine.compute_profile(self.pair_candles[pair])
            self.pair_profiles[pair] = profile

            # Generate signal
            await self._generate_and_execute_signal(pair)

        except Exception as e:
            logger.error(f"Error processing candle {pair}: {e}")

    async def process_trade(self, pair: str, trade_data: Dict):
        """Process incoming aggTrade"""
        try:
            if pair not in self.pair_trades:
                self.pair_trades[pair] = pd.DataFrame()

            trade = {
                "time": pd.Timestamp(trade_data["T"], unit="ms"),
                "price": float(trade_data["p"]),
                "quantity": float(trade_data["q"]),
                "is_buyer_maker": trade_data.get("m", False),
            }

            self.pair_trades[pair] = pd.concat(
                [self.pair_trades[pair], pd.DataFrame([trade])],
                ignore_index=True,
            ).tail(1000)

        except Exception as e:
            logger.error(f"Error processing trade {pair}: {e}")

    async def _generate_and_execute_signal(self, pair: str):
        """Generate signal and execute trade if conditions met"""
        try:
            if pair not in self.pair_candles or self.pair_candles[pair].empty:
                return

            # Get market session
            now_utc = datetime.utcnow()
            session = self.strategy_engine.get_market_session(
                now_utc.hour, now_utc.minute, now_utc.weekday()
            )

            if session == MarketSession.BLACKOUT:
                return

            # Get volume profile
            profile = self.pair_profiles.get(pair, {})
            if not profile.get("is_valid"):
                return

            # Get order flow data
            trades_df = self.pair_trades.get(pair, pd.DataFrame())
            volume_24h = self.pair_volume_24h.get(pair, {}).get("quote_volume", 0)

            big_trades = self.orderflow_engine.detect_big_trades(trades_df, volume_24h)
            cvd = self.orderflow_engine.calculate_cvd(trades_df)
            cvd_momentum = self.orderflow_engine.calculate_cvd_momentum(cvd)

            absorption = None
            regime, regime_details = self.volume_engine.detect_regime(
                self.pair_candles[pair], profile
            )
            if regime == "IMBALANCE":
                absorption = self.orderflow_engine.detect_absorption(
                    trades_df,
                    self.pair_candles[pair],
                    big_trades,
                    regime_details.get("breakout_direction"),
                )

            # Generate signal
            signal, signal_details = self.strategy_engine.generate_signal(
                pair=pair,
                session=session,
                candle_df=self.pair_candles[pair],
                volume_profile=profile,
                big_trades=big_trades,
                cvd_momentum=cvd_momentum,
                absorption=absorption,
                order_flow_signal={"signal": "NEUTRAL"},  # Placeholder
            )

            self.pair_signals[pair] = {
                "signal": signal,
                "details": signal_details,
                "timestamp": now_utc,
            }

            if signal and not self.is_paused:
                await self._execute_trade(pair, signal, signal_details)

        except Exception as e:
            logger.error(f"Signal generation failed for {pair}: {e}")

    async def _execute_trade(self, pair: str, signal: str, signal_details: Dict):
        """Execute trade entry"""
        try:
            if pair in self.risk_manager.open_positions:
                logger.warning(f"Already have open position in {pair}")
                return

            # Get entry price
            entry_price = self.pair_candles[pair]["close"].iloc[-1]

            # Calculate position size
            # For now, use dummy stops for testing
            profile = self.pair_profiles[pair]
            stop_loss = profile["val"] if signal == "BUY" else profile["vah"]

            qty, is_valid = self.risk_manager.calculate_position_size(
                entry_price=entry_price,
                stop_loss=stop_loss,
                min_notional=self.pair_exchange_info[pair].get("min_notional", 10),
                step_size=self.pair_exchange_info[pair].get("step_size", 0.001),
            )

            if not is_valid or qty == 0:
                logger.warning(f"Invalid position size for {pair}: {qty}")
                return

            # Calculate stops & targets
            stops = self.risk_manager.calculate_stops_and_targets(
                entry_price=entry_price,
                absorption_point=None,
                lvn_price=profile["lvn"][0] if profile["lvn"] else None,
                poc=profile["poc"],
                pdh=None,
                pdl=None,
                side="LONG" if signal == "BUY" else "SHORT",
                model=signal_details.get("model", "TREND"),
            )

            if not stops.get("is_valid"):
                logger.warning(f"Invalid stops for {pair}")
                return

            # Add position to risk manager
            position = self.risk_manager.add_position(
                pair=pair,
                side="LONG" if signal == "BUY" else "SHORT",
                entry_price=entry_price,
                quantity=qty,
                stop_loss=stops["stop_loss"],
                take_profit=stops["take_profit_1"],
                model=signal_details.get("model", "TREND"),
                max_hold_candles=self.config["max_hold_candles"],
                breakout_direction=signal_details.get("breakout_direction"),
            )

            if position:
                logger.info(
                    f"Trade executed: {pair} {signal} @ {entry_price:.2f} "
                    f"x {qty:.4f} | SL: {stops['stop_loss']:.2f} | "
                    f"TP: {stops['take_profit_1']:.2f}"
                )

        except Exception as e:
            logger.error(f"Trade execution failed for {pair}: {e}")

    async def run(self):
        """Main bot loop"""
        console.print("[cyan]Starting bot...[/cyan]")

        await self.initialize()

        # Setup WebSocket
        self.ws = BinanceFuturesWebSocket(
            pairs=self.config["pairs"],
            testnet=self.config["environment"] == "testnet",
        )

        self.ws.on_kline_callback = lambda stream, data: asyncio.create_task(
            self.process_candle(stream.split("@")[0].upper() + "USDT", data)
        )
        self.ws.on_trade_callback = lambda stream, data: asyncio.create_task(
            self.process_trade(stream.split("@")[0].upper() + "USDT", data)
        )

        self.ws.connect()

        # Dashboard loop
        try:
            with Live(self._create_dashboard(), refresh_per_second=2, console=console) as live:
                while self.is_running:
                    # Update dashboard
                    live.update(self._create_dashboard())

                    # Check circuit breaker
                    can_trade, reason = self.risk_manager.check_circuit_breaker()
                    if not can_trade:
                        logger.warning(f"Circuit breaker: {reason}")
                        self.is_paused = True

                    await asyncio.sleep(0.5)

        except KeyboardInterrupt:
            logger.info("Shutting down...")
            self.is_running = False
        finally:
            self.ws.disconnect()
            self.data_loader.close()


async def main():
    """Entry point"""
    bot = LiveTradingBot("config.yaml")
    await bot.run()


if __name__ == "__main__":
    asyncio.run(main())
