"""
Risk Management & Position Sizing
Handles position sizing, stop-loss, break-even, and profit targets
"""

import logging
import numpy as np
from typing import Dict, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


@dataclass
class Position:
    """Active trading position"""
    pair: str
    side: str  # "LONG" or "SHORT"
    entry_price: float
    entry_quantity: float
    entry_time: datetime
    stop_loss: float
    take_profit: float
    initial_risk_pct: float
    model: str  # "TREND" or "MEAN_REVERSION"
    breakout_direction: Optional[str] = None
    max_hold_time: Optional[datetime] = None
    break_even_triggered: bool = False
    closed_at_tp_50pct: bool = False  # For trend: 50% closed at 1R

    @property
    def unrealized_pnl_pct(self) -> float:
        """Unrealized P&L as percentage"""
        if self.side == "LONG":
            return ((self.entry_price - self.entry_price) / self.entry_price) * 100  # Placeholder
        else:
            return ((self.entry_price - self.entry_price) / self.entry_price) * 100

    @property
    def risk_reward_ratio(self) -> float:
        """R:R ratio"""
        if self.side == "LONG":
            risk = abs(self.entry_price - self.stop_loss)
            reward = abs(self.take_profit - self.entry_price)
        else:
            risk = abs(self.stop_loss - self.entry_price)
            reward = abs(self.entry_price - self.take_profit)

        return reward / risk if risk > 0 else 0


class RiskManager:
    """Position sizing, risk control, and exit management"""

    def __init__(
        self,
        account_equity: float,
        risk_per_trade_pct: float = 1.0,
        max_daily_loss_pct: float = 3.0,
        max_open_positions: int = 1,
        maker_fee_pct: float = 0.02,
        taker_fee_pct: float = 0.05,
        leverage: int = 5,
    ):
        self.account_equity = account_equity
        self.starting_equity = account_equity
        self.risk_per_trade_pct = risk_per_trade_pct
        self.max_daily_loss_pct = max_daily_loss_pct
        self.max_open_positions = max_open_positions
        self.maker_fee_pct = maker_fee_pct
        self.taker_fee_pct = taker_fee_pct
        self.leverage = leverage

        self.open_positions: Dict[str, Position] = {}
        self.daily_pnl = 0.0
        self.daily_loss_reset_time = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        self.total_trades = 0
        self.winning_trades = 0

    def reset_daily_pnl(self):
        """Reset daily P&L at UTC midnight"""
        now = datetime.utcnow()
        new_reset_time = now.replace(hour=0, minute=0, second=0, microsecond=0)

        if new_reset_time > self.daily_loss_reset_time:
            self.daily_pnl = 0.0
            self.daily_loss_reset_time = new_reset_time
            logger.info("Daily P&L reset at UTC midnight")

    def calculate_position_size(
        self,
        entry_price: float,
        stop_loss: float,
        min_notional: float,
        step_size: float,
    ) -> Tuple[float, bool]:
        """
        Calculate position size based on risk per trade

        Args:
            entry_price: Entry price
            stop_loss: Stop loss price
            min_notional: Minimum notional value (from exchange)
            step_size: Minimum quantity step

        Returns:
            (quantity, is_valid)
        """
        # Calculate risk amount
        risk_amount = self.account_equity * (self.risk_per_trade_pct / 100.0)

        # Distance to stop loss
        risk_distance = abs(entry_price - stop_loss)
        if risk_distance == 0:
            logger.warning("Stop loss distance is 0, cannot size position")
            return 0.0, False

        # Base quantity
        quantity = risk_amount / risk_distance

        # Apply leverage
        quantity *= self.leverage

        # Round to step size
        quantity = np.floor(quantity / step_size) * step_size

        # Validate minimum notional
        notional_value = quantity * entry_price
        if notional_value < min_notional:
            logger.warning(
                f"Position notional {notional_value:.2f} < min {min_notional:.2f}"
            )
            return 0.0, False

        return quantity, True

    def calculate_stops_and_targets(
        self,
        entry_price: float,
        absorption_point: Optional[float],
        lvn_price: Optional[float],
        poc: float,
        pdh: Optional[float],
        pdl: Optional[float],
        side: str,
        model: str,
        stop_loss_buffer_pct: float = 0.15,
        max_stop_loss_pct: float = 0.6,
        trend_rr_ratio: float = 2.5,
    ) -> Dict:
        """
        Calculate stop-loss and profit target placement

        Args:
            entry_price: Entry price
            absorption_point: Absorption cluster location
            lvn_price: Low Volume Node price
            poc: Point of Control
            pdh/pdl: Prior Day High/Low
            side: "LONG" or "SHORT"
            model: "TREND" or "MEAN_REVERSION"
            stop_loss_buffer_pct: Buffer beyond absorption (0.15%)
            max_stop_loss_pct: Cap max SL distance (0.6%)
            trend_rr_ratio: Target R:R for trend (2.5R)

        Returns:
            {
                "stop_loss": float,
                "take_profit_1": float,  # First target (50% scale for trend)
                "take_profit_2": float,  # Second target (or 100% for MR)
                "is_valid": bool,
            }
        """
        stops = {}

        # Stop Loss placement
        if side == "LONG":
            # Place SL below absorption or LVN with buffer
            if absorption_point:
                sl_candidate = absorption_point * (1 - stop_loss_buffer_pct / 100.0)
            elif lvn_price:
                sl_candidate = lvn_price * (1 - stop_loss_buffer_pct / 100.0)
            else:
                # Fallback: 0.6% below entry
                sl_candidate = entry_price * (1 - max_stop_loss_pct / 100.0)

            # Cap SL distance
            sl_distance_pct = ((entry_price - sl_candidate) / entry_price) * 100
            if sl_distance_pct > max_stop_loss_pct:
                sl_candidate = entry_price * (1 - max_stop_loss_pct / 100.0)

            stops["stop_loss"] = sl_candidate

            # Profit targets
            if model == "MEAN_REVERSION":
                # MR: Close at POC
                stops["take_profit_1"] = poc
                stops["take_profit_2"] = poc
            else:  # TREND
                # Trend: 50% at 1R, 50% at 2.5R or PDH
                risk_distance = entry_price - stops["stop_loss"]
                tp1 = entry_price + risk_distance  # 1R
                tp2 = entry_price + (risk_distance * trend_rr_ratio)  # 2.5R

                # Optionally replace TP2 with PDH
                if pdh and pdh > tp2:
                    tp2 = pdh

                stops["take_profit_1"] = tp1
                stops["take_profit_2"] = tp2

        else:  # SHORT
            # Place SL above absorption or LVN with buffer
            if absorption_point:
                sl_candidate = absorption_point * (1 + stop_loss_buffer_pct / 100.0)
            elif lvn_price:
                sl_candidate = lvn_price * (1 + stop_loss_buffer_pct / 100.0)
            else:
                sl_candidate = entry_price * (1 + max_stop_loss_pct / 100.0)

            sl_distance_pct = ((sl_candidate - entry_price) / entry_price) * 100
            if sl_distance_pct > max_stop_loss_pct:
                sl_candidate = entry_price * (1 + max_stop_loss_pct / 100.0)

            stops["stop_loss"] = sl_candidate

            if model == "MEAN_REVERSION":
                stops["take_profit_1"] = poc
                stops["take_profit_2"] = poc
            else:
                risk_distance = stops["stop_loss"] - entry_price
                tp1 = entry_price - risk_distance
                tp2 = entry_price - (risk_distance * trend_rr_ratio)

                if pdl and pdl < tp2:
                    tp2 = pdl

                stops["take_profit_1"] = tp1
                stops["take_profit_2"] = tp2

        stops["is_valid"] = True
        return stops

    def add_position(
        self,
        pair: str,
        side: str,
        entry_price: float,
        quantity: float,
        stop_loss: float,
        take_profit: float,
        model: str,
        max_hold_candles: int = 15,
        breakout_direction: Optional[str] = None,
    ) -> Position:
        """Create and track a new position"""

        # Check if we're at max positions
        if len(self.open_positions) >= self.max_open_positions:
            logger.warning(
                f"Max open positions ({self.max_open_positions}) reached, cannot add {pair}"
            )
            return None

        position = Position(
            pair=pair,
            side=side,
            entry_price=entry_price,
            entry_quantity=quantity,
            entry_time=datetime.utcnow(),
            stop_loss=stop_loss,
            take_profit=take_profit,
            initial_risk_pct=self.risk_per_trade_pct,
            model=model,
            breakout_direction=breakout_direction,
            max_hold_time=datetime.utcnow() + timedelta(minutes=max_hold_candles * 3),  # 3m candles
        )

        self.open_positions[pair] = position
        self.total_trades += 1
        logger.info(
            f"Position opened: {pair} {side} @ {entry_price:.2f}, "
            f"SL: {stop_loss:.2f}, TP: {take_profit:.2f}, R:R: {position.risk_reward_ratio:.2f}"
        )
        return position

    def close_position(
        self,
        pair: str,
        exit_price: float,
        reason: str = "MANUAL",
    ) -> Optional[Dict]:
        """Close a position and calculate P&L"""

        if pair not in self.open_positions:
            logger.warning(f"No position found for {pair}")
            return None

        position = self.open_positions[pair]

        # Calculate P&L (accounting for fees)
        entry_notional = position.entry_price * position.entry_quantity
        entry_fee = entry_notional * (self.taker_fee_pct / 100.0)

        exit_notional = exit_price * position.entry_quantity
        exit_fee = exit_notional * (self.taker_fee_pct / 100.0)

        if position.side == "LONG":
            gross_pnl = exit_notional - entry_notional
            net_pnl = gross_pnl - entry_fee - exit_fee
        else:
            gross_pnl = entry_notional - exit_notional
            net_pnl = gross_pnl - entry_fee - exit_fee

        pnl_pct = (net_pnl / self.account_equity) * 100

        # Update account
        self.account_equity += net_pnl
        self.daily_pnl += net_pnl

        if net_pnl > 0:
            self.winning_trades += 1

        result = {
            "pair": pair,
            "side": position.side,
            "entry_price": position.entry_price,
            "exit_price": exit_price,
            "quantity": position.entry_quantity,
            "gross_pnl": gross_pnl,
            "fees": entry_fee + exit_fee,
            "net_pnl": net_pnl,
            "pnl_pct": pnl_pct,
            "reason": reason,
            "hold_time_min": (datetime.utcnow() - position.entry_time).total_seconds() / 60,
        }

        del self.open_positions[pair]
        logger.info(
            f"Position closed: {pair} {reason} | "
            f"Net P&L: {net_pnl:.2f} USDT ({pnl_pct:.2f}%)"
        )
        return result

    def check_circuit_breaker(self) -> Tuple[bool, str]:
        """Check if daily loss limit hit"""
        self.reset_daily_pnl()

        daily_loss_pct = (self.daily_pnl / self.starting_equity) * 100

        if daily_loss_pct <= -(self.max_daily_loss_pct):
            return False, f"Daily loss limit hit: {daily_loss_pct:.2f}% / -{self.max_daily_loss_pct}%"

        return True, "OK"

    def update_break_even(
        self,
        pair: str,
        current_price: float,
        cvd_momentum: float,
        break_even_buffer_pct: float = 0.10,
    ) -> bool:
        """
        Move stop-loss to break-even if price breaks local swing
        Returns: True if SL was updated
        """
        if pair not in self.open_positions:
            return False

        position = self.open_positions[pair]

        # Only move SL if we haven't already and CVD confirms momentum
        if position.break_even_triggered or cvd_momentum < 0.2:
            return False

        if position.side == "LONG":
            # Check if price broke local swing high with confirming CVD
            if current_price > position.entry_price * 1.001 and cvd_momentum > 0.3:
                new_sl = position.entry_price * (1 + break_even_buffer_pct / 100.0)
                position.stop_loss = new_sl
                position.break_even_triggered = True
                logger.info(f"{pair} SL moved to break-even + {break_even_buffer_pct}%")
                return True

        return False


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    rm = RiskManager(account_equity=100.0)

    qty, valid = rm.calculate_position_size(
        entry_price=40000,
        stop_loss=39800,
        min_notional=10,
        step_size=0.001,
    )
    print(f"Position size: {qty}, Valid: {valid}")

    stops = rm.calculate_stops_and_targets(
        entry_price=40000,
        absorption_point=39800,
        lvn_price=39900,
        poc=40200,
        pdh=41000,
        pdl=39500,
        side="LONG",
        model="TREND",
    )
    print(f"Stops & Targets: {stops}")
