# AMT Trading Bot - Fabio Valentini Auction Market Theory
## Binance Futures Algorithmic Trading System

Production-ready Python bot implementing **Auction Market Theory (AMT)** with regime-switching Trend Following + Mean Reversion models. Real-time tick-level order flow analysis, volume profiling, and dynamic position sizing on Binance Futures Testnet/Live.

---

## Features

✅ **Dual-Model Strategy Engine**
- **Model A (Trend Following)**: Breakout + LVN pullback + Big Trade confirmation (13:30-17:00 UTC)
- **Model B (Mean Reversion)**: Failed auction / absorption patterns (00:00-07:00 UTC + Weekends)
- Automatic session filtering & blackout windows (NY open, funding times)

✅ **Real-Time Order Flow Analysis**
- Tick-level aggTrade processing via Binance WebSocket
- Cumulative Volume Delta (CVD) momentum detection
- Big Trade / Aggression Bubble clustering (0.05% of 24h volume)
- Absorption pattern detection (failed breakouts)

✅ **Volume Profile Engine**
- Rolling 4-hour Volume Profiles
- POC (Point of Control), VAH/VAL (Value Area), LVN (Low Volume Nodes)
- Regime detection (BALANCE / IMBALANCE)

✅ **Risk Management**
- Dynamic position sizing (0.25-0.75% per trade, leverage-aware)
- Structural stop-loss placement with absorption cluster detection
- Break-even automation with CVD confirmation
- Profit targets: POC exit (Mean Reversion) or 2.5R trailing (Trend)
- Daily 2-3% loss circuit breaker

✅ **Multi-Pair Scaling**
- Up to 100 pairs simultaneously (200 WebSocket streams)
- Hot-reloadable config (add/remove pairs without restart)
- Per-pair dynamic big-trade threshold (0.05% of pair's 24h volume)

✅ **Live Rich Dashboard**
- Real-time equity, daily P&L, pair status
- Regime, CVD, signal display
- Keyboard toggle: `p` = pause/resume bot

✅ **Production-Ready**
- Modular architecture (data_loader, volume_profile, orderflow, strategy, risk_manager, ws_manager)
- Realistic fee accounting (maker 0.02%, taker 0.05%)
- Extensive logging to file + console
- Testnet/Live toggle in config

---

## Project Structure

```
amt_trading_bot/
├── config.yaml                # Strategy & account parameters (edit here)
├── requirements.txt           # Python dependencies
├── live_trader.py            # Main bot orchestrator + Rich dashboard
├── data_loader.py            # Binance API data fetcher with caching
├── volume_profile.py         # Volume Profile, VAH/VAL, LVN computation
├── orderflow.py              # CVD, Big Trade detection, absorption
├── strategy.py               # Regime-switching signal engine
├── risk_manager.py           # Position sizing, stops, P&L tracking
├── ws_manager.py             # Binance Futures WebSocket manager
├── trading_bot.log           # Daily trading logs
└── cache/                    # Parquet cache for OHLCV data
```

---

## Installation & Setup

### 1. Clone & Install Dependencies

```bash
cd amt_trading_bot
pip install -r requirements.txt
```

### 2. Set Up Binance Testnet API (Recommended First)

Go to **https://testnet.binancefuture.com** and create an API key:
1. Account → API Management
2. Create new key (IP whitelist optional for testnet)
3. Copy **API Key** and **Secret**

### 3. Configure Bot

Edit `config.yaml`:

```yaml
environment: "testnet"              # or "live"
api_key: "YOUR_API_KEY"
api_secret: "YOUR_API_SECRET"

equity: 100.00                      # Starting account equity
risk_per_trade_pct: 1.0            # Risk 1% per trade ($1 on $100)
max_daily_loss_pct: 3.0            # Stop trading after -3% daily loss
max_open_positions: 1              # Max 1 position at a time

pairs:
  - "BTCUSDT"
  - "ETHUSDT"
  - "SOLUSDT"
  - "BNBUSDT"
  - "XRPUSDT"

leverage: 5                         # 5x leverage (testnet)
```

### 4. Run the Bot

```bash
python live_trader.py
```

You'll see:
- Real-time dashboard with pairs, regime, signals
- Live trading log in `trading_bot.log`
- Press `p` to pause/resume

---

## Strategy Rules & Signal Generation

### Session Windows (UTC)

| Window | Time | Model | Use Case |
|--------|------|-------|----------|
| **Trend Following** | 13:30-17:00 UTC | Model A | US Equity open (high liquidity) |
| **Mean Reversion** | 00:00-07:00 UTC + Weekends | Model B | Asian session, low volatility |
| **Blackout** | ±15min NY open, ±5min funding | None | High slippage, whipsaws |

### Model A: Trend Following (Breakout + LVN Pullback)

**Entry Conditions:**
1. Price breaks & closes a full 3m candle **outside VAH/VAL**
2. Price pulls back into an **LVN (Low Volume Node)**
3. **Big Trade aggression cluster** fires in breakout direction
4. **CVD momentum** confirms (> ±30%)
5. Candle closes **in trend direction**

**Example:** 
- Price breaks above VAH → pulls back to LVN → big buyer cluster appears → CVD positive → candle closes up → **BUY**

**Exit:**
- **Stop:** 0.15% below absorption cluster
- **Profit:** 50% at 1R, 50% at 2.5R or Prior Day High

### Model B: Mean Reversion (Failed Auction / Squeeze)

**Entry Conditions:**
1. **Big Trade aggression** pushes price outside VAH/VAL (e.g., heavy sellers push price down)
2. Price **fails to follow through** (closes back inside Value Area next candle)
3. **CVD collapses** (momentum reverses)
4. **Trapped traders are squeezed** back toward POC

**Example:**
- Heavy sell cluster pushes price below VAL → absorption detected → price reclaims above VAL on next candle → CVD positive → **BUY** (shorts trapped)

**Exit:**
- **Stop:** 0.15% beyond absorption point
- **Profit:** 100% at POC (Point of Control)

---

## Configuration Reference

### Account & Risk

```yaml
equity: 100.00                    # Starting balance ($100 testnet)
risk_per_trade_pct: 1.0          # Risk % per trade (1% = $1 on $100)
max_daily_loss_pct: 3.0          # Daily loss limit before halt
max_open_positions: 1            # Max concurrent positions
leverage: 5                       # Leverage multiplier
```

### Volume Profile & Detection

```yaml
volume_profile_window: "4h"      # Rolling VP time range
vah_val_percentile: 70           # Value Area = top 70% volume
lvn_percentile: 20               # LVN = bottom 20% volume buckets

big_trade_threshold_pct: 0.05    # Big trade = 0.05% of 24h volume
min_big_trade_cluster_size: 2    # Min trades to form cluster
big_trade_cluster_window_sec: 5  # Cluster time window (seconds)
```

### Exit & Risk Rules

```yaml
stop_loss_buffer_pct: 0.15       # SL = 0.15% beyond absorption
max_stop_loss_pct: 0.6           # Cap max SL distance (0.6%)
break_even_buffer_pct: 0.10      # Move SL to BE + 0.10%
mean_reversion_exit: "POC"       # MR closes at POC
trend_following_rr_ratio: 2.5    # Trend targets 2.5R
max_hold_candles: 15             # Close trade after 45min (15 x 3m)
```

### Fees (Binance Futures)

```yaml
maker_fee_pct: 0.02              # Maker fee (0.02%)
taker_fee_pct: 0.05              # Taker fee (0.05%)
```

---

## Hot-Reload Configuration

**Without restarting the bot**, you can:

1. **Add/remove pairs**: Edit `config.yaml` → `pairs` list → WebSocket reconnects automatically
2. **Adjust equity**: Edit `config.yaml` → `equity` → position sizing updates
3. **Change risk per trade**: Edit `config.yaml` → `risk_per_trade_pct` → next trade uses new size

The bot watches `config.yaml` for changes and applies them on the next candle close.

---

## Live Dashboard

```
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃  ● ON (ACTIVE)  Equity: $100.00  Daily P&L: $0.50     ┃
┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫
┃  Pair     Price      Regime      CVD    Signal  Pos     ┃
┃  ─────────────────────────────────────────────────────  ┃
┃  BTCUSDT  41234.50   IMBALANCE   +0.4   BUY    ✓       ┃
┃  ETHUSDT  2340.80    BALANCE     -0.1   NONE           ┃
┃  SOLUSDT  98.45      IMBALANCE   +0.2   NEUTRAL        ┃
┃  BNBUSDT  612.30     BALANCE     +0.0   NONE           ┃
┃  XRPUSDT  2.45       IMBALANCE   -0.3   SELL           ┃
┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫
┃  Scanning: 5/100 Pairs | Trades: 3 | Press 'P' pause   ┃
┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛
```

**Keyboard Controls:**
- `P` → Pause/Resume trading
- `Ctrl+C` → Gracefully shutdown

---

## Logging & Trade History

All trades logged to `trading_bot.log`:

```
2026-12-01 14:35:22 [INFO] Trade executed: BTCUSDT BUY @ 41234.50 x 0.0012 | SL: 41100.00 | TP: 41500.00
2026-12-01 14:38:45 [INFO] Position closed: BTCUSDT PROFIT_TARGET | Net P&L: +$1.23 (1.23%)
2026-12-01 14:40:10 [WARNING] Circuit breaker: Daily loss limit hit: -3.05% / -3.0%
```

---

## Backtest Mode (Coming Soon)

```python
python backtest.py --pair BTCUSDT --start 2024-01-01 --end 2024-01-31
```

Will output:
- Win Rate, Profit Factor, Sharpe Ratio, Max Drawdown
- Trade-by-trade P&L log

---

## Risk & Disclaimers

⚠️ **This bot is designed for educational & research purposes.**

1. **Testnet First**: Always test thoroughly on Binance Futures Testnet before live trading
2. **Capital Risk**: Starting with $100 means you can lose the entire amount
3. **Market Risk**: Crypto is volatile; slippage, liquidations, and gaps can occur
4. **Automation Risk**: Bugs or unexpected market conditions can trigger losses
5. **Tax Liability**: Crypto trading profits are taxable in most jurisdictions

**Start with:**
- Testnet trading (fake money)
- Small account ($100-$1000)
- Monitor the bot daily
- Understand each trade before it executes

---

## Troubleshooting

### "WebSocket connection failed"
- Check internet connection
- Verify Binance Futures testnet is online: https://testnet.binancefuture.com
- Check firewall/proxy settings

### "Position size too small"
- Increase `equity` in config.yaml
- Decrease `risk_per_trade_pct` below 1%
- Check pair's `minNotional` filter (minimum order size)

### "No signals generated"
- Verify pair has 4+ hours of data (volume profile needs history)
- Check market session (some pairs trade outside US/Asian hours)
- Review `trading_bot.log` for regime/CVD details

### "Bot pauses suddenly"
- Daily loss limit hit: Check `max_daily_loss_pct` in config
- Review `trading_bot.log` for circuit breaker triggers

---

## Next Steps

1. **Start on Testnet** with `environment: "testnet"` in `config.yaml`
2. **Monitor 5-10 trades** to understand signal quality
3. **Adjust thresholds** based on win rate & R:R ratio:
   - Increase `big_trade_threshold_pct` if too many false signals
   - Adjust `breakout_buffer_candles` for more/fewer entries
4. **Scale pairs** as confidence grows (add more to `pairs` list)
5. **Move to Live** only after consistent profitability on testnet

---

## Support & References

- **Fabio Valentini** - Market Profile & Order Flow principles
- **Binance API Docs** - https://binance-docs.github.io/apidocs/futures/
- **Volume Profile** - https://en.wikipedia.org/wiki/Market_profile

---

## License

Educational use only. Not financial advice. Always backtest & risk-manage.
