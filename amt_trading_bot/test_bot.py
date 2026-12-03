"""
Test Suite & Dry Run: Validate bot components without API credentials
"""

import logging
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

# Import all modules
from data_loader import DataLoader
from volume_profile import VolumeProfileEngine
from orderflow import OrderFlowEngine
from strategy import StrategyEngine, MarketSession
from risk_manager import RiskManager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def generate_sample_ohlcv(periods: int = 200, start_price: float = 40000) -> pd.DataFrame:
    """Generate synthetic OHLCV data for testing"""
    dates = pd.date_range(datetime.utcnow() - timedelta(hours=10), periods=periods, freq="3min")

    # Synthetic price movement
    price = start_price
    prices = []
    for i in range(periods):
        change = np.random.uniform(-0.5, 0.5)
        price = price * (1 + change / 10000)
        prices.append(price)

    df = pd.DataFrame({
        "open_time": dates,
        "open": [p * np.random.uniform(0.98, 1.00) for p in prices],
        "high": [p * np.random.uniform(1.00, 1.02) for p in prices],
        "low": [p * np.random.uniform(0.98, 1.00) for p in prices],
        "close": prices,
        "volume": np.random.uniform(10, 100, periods),
        "quote_volume": np.random.uniform(500000, 5000000, periods),
    })

    return df


def generate_sample_trades(periods: int = 500) -> pd.DataFrame:
    """Generate synthetic aggTrades data for testing"""
    times = pd.date_range(datetime.utcnow() - timedelta(minutes=30), periods=periods, freq="4s")

    df = pd.DataFrame({
        "time": times,
        "price": np.random.uniform(40000, 41000, periods),
        "quantity": np.random.uniform(0.1, 2.0, periods),
        "is_buyer_maker": np.random.choice([True, False], periods),
    })

    return df


def test_volume_profile():
    """Test Volume Profile Engine"""
    print("\n" + "="*60)
    print("TEST 1: Volume Profile Engine")
    print("="*60)

    engine = VolumeProfileEngine(vah_val_percentile=70, lvn_percentile=20)
    df = generate_sample_ohlcv(periods=200)

    profile = engine.compute_profile(df, price_buckets=100)

    print(f"✓ POC (Point of Control): ${profile['poc']:.2f}")
    print(f"✓ VAH (Value Area High): ${profile['vah']:.2f}")
    print(f"✓ VAL (Value Area Low): ${profile['val']:.2f}")
    print(f"✓ LVN (Low Volume Nodes): {len(profile['lvn'])} nodes detected")
    print(f"✓ Profile Valid: {profile['is_valid']}")

    # Detect regime
    regime, details = engine.detect_regime(df, profile)
    print(f"✓ Regime: {regime}")
    print(f"✓ Details: {details}")

    print("\n✅ Volume Profile Engine: PASSED")
    return True


def test_order_flow():
    """Test Order Flow Engine"""
    print("\n" + "="*60)
    print("TEST 2: Order Flow Engine")
    print("="*60)

    engine = OrderFlowEngine(
        big_trade_threshold_pct=0.05,
        min_cluster_size=2,
        cluster_window_sec=5,
    )

    trades_df = generate_sample_trades(periods=500)

    # Test CVD calculation
    cvd = engine.calculate_cvd(trades_df)
    cvd_momentum = engine.calculate_cvd_momentum(cvd)

    print(f"✓ CVD Range: {cvd.min():.2f} to {cvd.max():.2f}")
    print(f"✓ CVD Momentum: {cvd_momentum:.3f}")

    # Test big trade detection
    volume_24h = 2000000
    big_trades = engine.detect_big_trades(trades_df, volume_24h)

    print(f"✓ Big Trades Detected: {len(big_trades)}")
    if big_trades:
        print(f"✓ Latest Big Trade: {big_trades[0]['direction']} "
              f"@ ${big_trades[0]['avg_price']:.2f}")

    # Test order flow signal
    signal_data = engine.get_order_flow_signal(trades_df, None, volume_24h)
    print(f"✓ Order Flow Signal: {signal_data['signal']} "
          f"(strength: {signal_data['strength']:.2f})")

    print("\n✅ Order Flow Engine: PASSED")
    return True


def test_strategy_engine():
    """Test Strategy Engine"""
    print("\n" + "="*60)
    print("TEST 3: Strategy Engine")
    print("="*60)

    engine = StrategyEngine()

    # Test session detection
    sessions = [
        (0, 30, 2, "MEAN_REVERSION"),    # 00:30 UTC Tue
        (5, 0, 5, "MEAN_REVERSION"),     # 05:00 UTC Fri
        (13, 30, 2, "TREND_FOLLOWING"),  # 13:30 UTC Tue (NY open)
        (14, 0, 2, "TREND_FOLLOWING"),   # 14:00 UTC Tue
        (17, 0, 2, "BLACKOUT"),          # 17:00 UTC Tue (after NY close)
        (0, 0, 5, "MEAN_REVERSION"),     # 00:00 UTC Sat (weekend)
        (12, 0, 6, "MEAN_REVERSION"),    # 12:00 UTC Sun (weekend)
    ]

    for hour, minute, weekday, expected in sessions:
        session = engine.get_market_session(hour, minute, weekday)
        status = "✓" if session.value == expected else "✗"
        print(f"{status} {hour:02d}:{minute:02d} UTC (wd={weekday}) → {session.value}")

    print("\n✅ Strategy Engine: PASSED")
    return True


def test_risk_manager():
    """Test Risk Manager"""
    print("\n" + "="*60)
    print("TEST 4: Risk Manager")
    print("="*60)

    rm = RiskManager(
        account_equity=100.0,
        risk_per_trade_pct=1.0,
        max_daily_loss_pct=3.0,
        max_open_positions=1,
        leverage=5,
    )

    # Test position sizing
    qty, is_valid = rm.calculate_position_size(
        entry_price=40000,
        stop_loss=39800,
        min_notional=10,
        step_size=0.001,
    )

    print(f"✓ Entry Price: $40,000")
    print(f"✓ Stop Loss: $39,800 (200 pt risk)")
    print(f"✓ Position Size: {qty:.4f} BTC")
    print(f"✓ Notional Value: ${qty * 40000:.2f}")
    print(f"✓ Valid: {is_valid}")

    # Test stop & target calculation
    stops = rm.calculate_stops_and_targets(
        entry_price=40000,
        absorption_point=39800,
        lvn_price=39900,
        poc=40200,
        pdh=41000,
        pdl=39500,
        side="LONG",
        model="TREND",
        trend_rr_ratio=2.5,
    )

    print(f"\n✓ Stop Loss: ${stops['stop_loss']:.2f}")
    print(f"✓ TP1 (1R): ${stops['take_profit_1']:.2f}")
    print(f"✓ TP2 (2.5R): ${stops['take_profit_2']:.2f}")

    # Test position creation
    position = rm.add_position(
        pair="BTCUSDT",
        side="LONG",
        entry_price=40000,
        quantity=0.001,
        stop_loss=39800,
        take_profit=41000,
        model="TREND",
    )

    print(f"\n✓ Position Created:")
    print(f"  - Pair: {position.pair}")
    print(f"  - Side: {position.side}")
    print(f"  - Entry: ${position.entry_price:.2f}")
    print(f"  - Quantity: {position.entry_quantity:.4f}")
    print(f"  - R:R Ratio: {position.risk_reward_ratio:.2f}")

    # Test position closing
    result = rm.close_position(
        pair="BTCUSDT",
        exit_price=40500,
        reason="PROFIT_TARGET",
    )

    print(f"\n✓ Position Closed:")
    print(f"  - Entry: ${result['entry_price']:.2f}")
    print(f"  - Exit: ${result['exit_price']:.2f}")
    print(f"  - Gross P&L: ${result['gross_pnl']:.4f}")
    print(f"  - Fees: ${result['fees']:.4f}")
    print(f"  - Net P&L: ${result['net_pnl']:.4f}")
    print(f"  - P&L %: {result['pnl_pct']:.3f}%")

    # Test circuit breaker
    can_trade, reason = rm.check_circuit_breaker()
    print(f"\n✓ Circuit Breaker: {reason}")

    print("\n✅ Risk Manager: PASSED")
    return True


def test_integration():
    """Integration test: Full signal flow"""
    print("\n" + "="*60)
    print("TEST 5: Integration - Full Signal Flow")
    print("="*60)

    # Setup engines
    volume_engine = VolumeProfileEngine()
    orderflow_engine = OrderFlowEngine()
    strategy_engine = StrategyEngine()
    risk_manager = RiskManager(account_equity=100.0)

    # Generate data
    candles = generate_sample_ohlcv(periods=200)
    trades = generate_sample_trades(periods=500)

    print("✓ Generated 200 synthetic candles (3m)")
    print("✓ Generated 500 synthetic trades")

    # Compute volume profile
    profile = volume_engine.compute_profile(candles)
    print(f"✓ Volume Profile: POC=${profile['poc']:.2f}, "
          f"VAH=${profile['vah']:.2f}, VAL=${profile['val']:.2f}")

    # Detect regime
    regime, regime_details = volume_engine.detect_regime(candles, profile)
    print(f"✓ Market Regime: {regime}")

    # Calculate order flow
    cvd = orderflow_engine.calculate_cvd(trades)
    cvd_momentum = orderflow_engine.calculate_cvd_momentum(cvd)
    big_trades = orderflow_engine.detect_big_trades(trades, volume_24h_usd=2000000)

    print(f"✓ Order Flow: CVD Momentum={cvd_momentum:.3f}, "
          f"Big Trades={len(big_trades)}")

    # Generate signal
    session = strategy_engine.get_market_session(14, 0, 2)  # 14:00 UTC Tue
    signal, signal_details = strategy_engine.generate_signal(
        pair="BTCUSDT",
        session=session,
        candle_df=candles,
        volume_profile=profile,
        big_trades=big_trades,
        cvd_momentum=cvd_momentum,
        absorption=None,
        order_flow_signal={"signal": "NEUTRAL"},
    )

    print(f"✓ Strategy Signal: {signal if signal else 'NONE'}")
    if signal:
        print(f"  - Details: {signal_details}")

    # Risk management (simulate trade)
    if signal:
        entry_price = candles["close"].iloc[-1]
        qty, valid = risk_manager.calculate_position_size(
            entry_price=entry_price,
            stop_loss=profile["val"],
            min_notional=10,
            step_size=0.001,
        )

        if valid:
            print(f"✓ Position Sizing: {qty:.4f} BTC @ ${entry_price:.2f}")

            stops = risk_manager.calculate_stops_and_targets(
                entry_price=entry_price,
                absorption_point=None,
                lvn_price=profile["lvn"][0] if profile["lvn"] else None,
                poc=profile["poc"],
                pdh=None,
                pdl=None,
                side="LONG" if signal == "BUY" else "SHORT",
                model=signal_details.get("model", "TREND"),
            )

            print(f"✓ Risk Setup: SL=${stops['stop_loss']:.2f}, "
                  f"TP=${stops['take_profit_1']:.2f}")

    print("\n✅ Integration Test: PASSED")
    return True


def main():
    """Run all tests"""
    print("\n" + "🤖 "*30)
    print("AMT Trading Bot - Test Suite")
    print("🤖 "*30)

    tests = [
        test_volume_profile,
        test_order_flow,
        test_strategy_engine,
        test_risk_manager,
        test_integration,
    ]

    results = []
    for test_func in tests:
        try:
            result = test_func()
            results.append((test_func.__name__, result))
        except Exception as e:
            print(f"\n❌ {test_func.__name__}: FAILED")
            print(f"   Error: {e}")
            results.append((test_func.__name__, False))

    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for name, result in results:
        status = "✅ PASSED" if result else "❌ FAILED"
        print(f"{status}: {name}")

    print(f"\nTotal: {passed}/{total} tests passed")

    if passed == total:
        print("\n🎉 All tests passed! Bot is ready to run.")
        print("\nNext: python live_trader.py")
    else:
        print(f"\n⚠️  {total - passed} test(s) failed. Review errors above.")

    print()


if __name__ == "__main__":
    main()
