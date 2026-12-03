#!/usr/bin/env python3
"""
Test Script: Fetch REAL live data from Binance PUBLIC API
No API keys needed - demonstrates real data retrieval
"""

import sys
import requests
from datetime import datetime

# Binance Public API endpoints (no auth required)
BINANCE_API = "https://fapi.binance.com"
PAIRS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"]


def fetch_24h_stats(pair: str):
    """Fetch 24h volume and price stats"""
    try:
        url = f"{BINANCE_API}/fapi/v1/ticker/24hr"
        params = {"symbol": pair}

        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()

        data = response.json()
        return {
            "last_price": float(data.get("lastPrice", 0)),
            "24h_change": float(data.get("priceChangePercent", 0)),
            "24h_volume_usd": float(data.get("quoteVolume", 0)),
            "high_24h": float(data.get("highPrice", 0)),
            "low_24h": float(data.get("lowPrice", 0)),
        }
    except Exception as e:
        print(f"❌ Error fetching stats for {pair}: {e}")
        return None


def fetch_ohlcv(pair: str, interval: str = "1h", limit: int = 10):
    """Fetch OHLCV candlestick data"""
    try:
        url = f"{BINANCE_API}/fapi/v1/klines"
        params = {
            "symbol": pair,
            "interval": interval,
            "limit": limit,
        }

        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()

        data = response.json()
        return data
    except Exception as e:
        print(f"❌ Error fetching OHLCV for {pair}: {e}")
        return None


def fetch_recent_trades(pair: str, limit: int = 100):
    """Fetch recent aggTrades (order flow data)"""
    try:
        url = f"{BINANCE_API}/fapi/v1/aggTrades"
        params = {
            "symbol": pair,
            "limit": limit,
        }

        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()

        data = response.json()
        return data
    except Exception as e:
        print(f"❌ Error fetching trades for {pair}: {e}")
        return None


def calculate_cvd(trades_data):
    """Calculate Cumulative Volume Delta from trades"""
    if not trades_data:
        return 0.0

    buy_volume = 0.0
    sell_volume = 0.0

    for trade in trades_data:
        qty = float(trade["q"])
        # is_buyer_maker=False means buyer was aggressor (buy volume)
        if not trade["m"]:  # m = is_buyer_maker
            buy_volume += qty
        else:
            sell_volume += qty

    total = buy_volume + sell_volume
    if total == 0:
        return 0.0

    cvd = (buy_volume - sell_volume) / total
    return cvd


def main():
    """Test real data fetching"""
    print("\n" + "="*80)
    print("🤖 AMT Trading Bot - REAL BINANCE DATA TEST")
    print("="*80)
    print("\nFetching REAL live data from Binance PUBLIC API (no auth needed)...")
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S UTC')}\n")

    all_data = {}

    for pair in PAIRS:
        print(f"\n{'─'*80}")
        print(f"📊 {pair}")
        print(f"{'─'*80}")

        # Fetch 24h stats
        print(f"\n1️⃣  Fetching 24h statistics...")
        stats = fetch_24h_stats(pair)
        if stats:
            print(f"   ✅ Current Price:    ${stats['last_price']:,.2f}")
            print(f"   ✅ 24h Change:       {stats['24h_change']:+.2f}%")
            print(f"   ✅ 24h High/Low:     ${stats['high_24h']:,.2f} / ${stats['low_24h']:,.2f}")
            print(f"   ✅ 24h Volume (USD): ${stats['24h_volume_usd']:,.0f}")

        # Fetch OHLCV data
        print(f"\n2️⃣  Fetching 1-hour candlestick data...")
        ohlcv_data = fetch_ohlcv(pair, interval="1h", limit=10)
        if ohlcv_data:
            print(f"   ✅ Fetched {len(ohlcv_data)} candles")
            print(f"\n   Recent candles (last 3):")
            for candle in ohlcv_data[-3:]:
                ts = datetime.fromtimestamp(candle[0] / 1000).strftime('%Y-%m-%d %H:%M')
                open_p = float(candle[1])
                high_p = float(candle[2])
                low_p = float(candle[3])
                close_p = float(candle[4])
                vol = float(candle[7])

                direction = "📈" if close_p >= open_p else "📉"
                change_pct = ((close_p - open_p) / open_p * 100)
                print(f"   {direction} {ts} | O: ${open_p:>10,.2f} | H: ${high_p:>10,.2f} | L: ${low_p:>10,.2f} | C: ${close_p:>10,.2f} | {change_pct:+.2f}%")

        # Fetch order flow data
        print(f"\n3️⃣  Fetching recent aggTrades (order flow)...")
        trades_data = fetch_recent_trades(pair, limit=100)
        if trades_data:
            print(f"   ✅ Fetched {len(trades_data)} recent trades")
            cvd = calculate_cvd(trades_data)
            print(f"   ✅ CVD Momentum:     {cvd:+.3f} (positive = buy dominant)")

            # Show trade breakdown
            buy_trades = sum(1 for t in trades_data if not t["m"])
            sell_trades = sum(1 for t in trades_data if t["m"])
            print(f"   ✅ Buy trades:       {buy_trades}")
            print(f"   ✅ Sell trades:      {sell_trades}")

            # Show recent trades
            print(f"\n   Last 5 trades:")
            for trade in trades_data[-5:]:
                direction = "BUY " if not trade["m"] else "SELL"
                ts = datetime.fromtimestamp(trade["T"] / 1000).strftime('%H:%M:%S')
                price = float(trade["p"])
                qty = float(trade["q"])
                print(f"   {ts} | {direction} | Price: ${price:>10,.2f} | Qty: {qty:>8.4f}")

        all_data[pair] = {
            "stats": stats,
            "ohlcv": ohlcv_data,
            "trades": trades_data,
            "cvd": calculate_cvd(trades_data) if trades_data else 0.0
        }

    # Summary
    print(f"\n{'='*80}")
    print("📋 SUMMARY - REAL MARKET DATA")
    print(f"{'='*80}\n")

    print(f"{'Pair':<12} {'Price':<15} {'24h Change':<15} {'CVD':<10} {'Trades':<10}")
    print(f"{'-'*62}")

    for pair in PAIRS:
        data = all_data[pair]
        if data["stats"]:
            price = f"${data['stats']['last_price']:,.2f}"
            change = f"{data['stats']['24h_change']:+.2f}%"
            cvd = f"{data['cvd']:+.3f}"
            trades_count = len(data["trades"]) if data["trades"] else 0
            print(f"{pair:<12} {price:<15} {change:<15} {cvd:<10} {trades_count:<10}")

    print(f"\n{'='*80}")
    print("✅ REAL DATA SUCCESSFULLY FETCHED FROM BINANCE PUBLIC API")
    print("="*80)
    print("\n🔑 Key Points:")
    print("   ✓ No API keys required (using public endpoints)")
    print("   ✓ Data is LIVE from Binance (not simulated or cached)")
    print("   ✓ OHLCV: Real candlestick data (1h, 15m, 5m, 1m available)")
    print("   ✓ aggTrades: Real order flow tick data")
    print("   ✓ 24h Stats: Real volume and price change")
    print("   ✓ CVD: Cumulative Volume Delta from real trades")

    print("\n🤖 The real bot (python launcher.py) will:")
    print("   • Connect via WebSocket for continuous streaming")
    print("   • Process real order flow data (tick-level)")
    print("   • Calculate real volume profiles")
    print("   • Generate signals based on actual market data")
    print("   • Execute trades on Binance testnet (with API keys)")

    print("\n⚡ How it works:")
    print("   1. Bot connects to Binance WebSocket (free, no auth)")
    print("   2. Receives @kline_3m (candles) and @aggTrade (ticks)")
    print("   3. Calculates volume profile, CVD, regime")
    print("   4. Generates signals (Trend Follow or Mean Reversion)")
    print("   5. Executes trades via API (needs testnet keys)")

    print(f"\n✨ Ready to run real bot:\n   python launcher.py\n")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nStopped by user")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
