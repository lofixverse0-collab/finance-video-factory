# Getting Started: AMT Trading Bot

## Quick Summary

You've got a **production-ready Auction Market Theory (AMT) trading bot** for Binance Futures. It implements:

- ✅ **Dual-model strategy** (Trend Following + Mean Reversion)
- ✅ **Real-time order flow analysis** (CVD, big trades, absorption)
- ✅ **Volume profiling** (POC, VAH/VAL, LVN detection)
- ✅ **Dynamic position sizing** with leverage awareness
- ✅ **Multi-pair scaling** (up to 100 pairs simultaneously)
- ✅ **Live Rich dashboard** with pause/resume control
- ✅ **Full risk management** (stops, targets, circuit breakers)

---

## 5-Minute Setup

### Step 1: Get API Keys (Testnet First!)

**Testnet** (recommended for learning):
1. Go to: https://testnet.binancefuture.com
2. Account → API Management
3. Create new key (copy **API Key** and **Secret**)

**Live** (after proving profitability on testnet):
1. Go to: https://www.binance.com/en/account/api-management
2. Same steps (but uses real money!)

### Step 2: Configure Bot

Edit `config.yaml`:

```yaml
environment: "testnet"              # Start here!
api_key: "your_key_here"
api_secret: "your_secret_here"

equity: 100.00                      # $100 starting account
risk_per_trade_pct: 1.0            # Risk 1% = $1 per trade
max_daily_loss_pct: 3.0            # Stop after -3%
max_open_positions: 1              # One trade at a time

pairs:
  - "BTCUSDT"
  - "ETHUSDT"
  - "SOLUSDT"
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

**If you get permission errors:**
```bash
pip install --user -r requirements.txt
```

### Step 4: Run the Bot

```bash
python launcher.py
```

or directly:

```bash
python live_trader.py
```

**You'll see:**
- Live dashboard with pairs, signals, positions
- Real-time P&L tracking
- Press `p` to pause/resume
- Logs in `trading_bot.log`

---

## Understanding Your Strategy

### Two Trading Models

#### Model A: Trend Following (13:30-17:00 UTC)
**When:** US Equity Market Open (high liquidity)

**How it works:**
1. Price breaks outside Value Area (VAH/VAL)
2. Price pulls back into a Low Volume Node (LVN) 
3. Big aggressive trades fire in breakout direction
4. Order flow momentum (CVD) confirms
5. **Entry:** Full candle closes in trend direction

**Example:** 
```
Price breaks above VAH → pulls back to LVN → Big buyer cluster 
→ CVD goes positive → candle closes up → BUY!
```

**Exit:**
- Stop: 0.15% below absorption cluster
- Profit: 50% at 1R, 50% trail to 2.5R or prior high

#### Model B: Mean Reversion (00:00-07:00 UTC + Weekends)
**When:** Asian session, low volatility, or weekends

**How it works:**
1. Big aggressive push (e.g., heavy sellers) moves price outside Value Area
2. Price **fails to follow through** (closes back inside VA)
3. Trapped traders get squeezed back toward POC
4. Order flow reverses sharply

**Example:**
```
Heavy sell cluster pushes price down beyond VAL → absorption detected 
→ price reclaims back inside VA → trapped shorts squeezed → BUY!
```

**Exit:**
- Stop: 0.15% beyond absorption point
- Profit: 100% at POC (Point of Control)

---

## Configuration Deep Dive

### Account Settings

```yaml
equity: 100.00                    # Your starting balance
leverage: 5                       # 5x margin (testnet)
margin_type: "isolated"           # Isolated mode (per-pair)
```

### Risk Management

```yaml
risk_per_trade_pct: 1.0           # Risk % of equity per trade
# On $100 account: 1% = $1 risk per trade

max_daily_loss_pct: 3.0           # Daily stop-loss
# If you lose 3% ($3), bot auto-halts until next UTC day

max_open_positions: 1             # Only 1 position at a time
# Prevents over-leveraging; safer for learning
```

### Volume Profile Thresholds

```yaml
volume_profile_window: "4h"       # Analyze last 4 hours
vah_val_percentile: 70            # Value Area = top 70% of volume
lvn_percentile: 20                # LVN = bottom 20% volume
```

### Order Flow Detection

```yaml
big_trade_threshold_pct: 0.05     # "Big" trade = 0.05% of 24h volume
# Example: If BTCUSDT 24h volume is $10B, big trade = $5M

min_big_trade_cluster_size: 2     # At least 2 big trades to form cluster
big_trade_cluster_window_sec: 5   # Within 5 seconds = one cluster
```

### Exit Rules

```yaml
stop_loss_buffer_pct: 0.15        # SL = 0.15% beyond absorption
max_stop_loss_pct: 0.6            # Cap max SL distance (keeps risk controlled)

break_even_buffer_pct: 0.10       # Move SL to entry + 0.10% (covers fees)

mean_reversion_exit: "POC"        # MR exits at POC
trend_following_rr_ratio: 2.5     # Trend targets 2.5R (risk:reward)

max_hold_candles: 15              # Close trade after 45 min (15 x 3m) if no movement
```

---

## Hot-Reloading Configuration

**Without restarting the bot**, you can edit `config.yaml` and changes apply on next candle:

1. **Add more pairs:**
   ```yaml
   pairs:
     - "BTCUSDT"
     - "ETHUSDT"
     - "SOLUSDT"
     - "ADAUSDT"    # ← Add here, bot scans immediately
   ```

2. **Adjust risk:**
   ```yaml
   risk_per_trade_pct: 0.5    # ← Change from 1% to 0.5%, next trade uses new size
   ```

3. **Change equity:**
   ```yaml
   equity: 500.00    # ← Increase budget, position sizes scale up
   ```

---

## Live Dashboard Explained

```
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ ● ON (ACTIVE)  Equity: $100.00  Daily P&L: $1.50 ┃
┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫
┃ Pair     Price      Regime     Signal   Position  ┃
┃ ───────────────────────────────────────────────── ┃
┃ BTCUSDT  41234.50   IMBALANCE  BUY      ✓         ┃
┃ ETHUSDT  2340.80    BALANCE    NONE              ┃
┃ SOLUSDT  98.45      IMBALANCE  SELL              ┃
┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫
┃ Scanning: 3/100 Pairs | Trades: 2 | Press P     ┃
┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛
```

**Column Meanings:**
- **Pair:** Trading symbol
- **Price:** Current 3m candle close
- **Regime:** BALANCE (consolidation) or IMBALANCE (trending)
- **Signal:** BUY / SELL / NONE
- **Position:** ✓ = open position, blank = none

**Keyboard Controls:**
- `p` → Pause/Resume trading
- `Ctrl+C` → Gracefully shutdown

---

## Reading the Logs

Check `trading_bot.log` for detailed activity:

```
2026-12-01 14:35:22 [INFO] Trade executed: BTCUSDT BUY @ 41234.50 x 0.0025
2026-12-01 14:38:45 [INFO] Position closed: BTCUSDT PROFIT_TARGET | Net P&L: +$1.23 (1.23%)
2026-12-01 14:40:10 [WARNING] Circuit breaker: Daily loss limit hit: -3.05%
```

**Log Levels:**
- `[INFO]` - Normal operations
- `[WARNING]` - Potential issues (circuit breaker, missed entries)
- `[ERROR]` - Problems (API errors, bad data)

---

## First 24 Hours Checklist

- [ ] **Install dependencies:** `pip install -r requirements.txt`
- [ ] **Get testnet API keys:** https://testnet.binancefuture.com
- [ ] **Configure config.yaml** with API keys and $100 equity
- [ ] **Run launcher:** `python launcher.py`
- [ ] **Watch dashboard** for 30+ minutes
- [ ] **Monitor logs** in `trading_bot.log`
- [ ] **Let 3-5 trades execute** (don't intervene)
- [ ] **Calculate win rate** = winning trades / total trades
- [ ] **Review each trade:** Did signal make sense? Was exit correct?
- [ ] **Adjust thresholds** if needed (e.g., more/fewer signals)

---

## Troubleshooting

### "WebSocket connection failed"
```
✗ Check: Internet connection stable?
✗ Check: Binance Testnet online? https://testnet.binancefuture.com
✗ Check: Firewall/proxy allowing WebSocket?
→ Solution: Restart bot after checking network
```

### "No signals generated"
```
✗ Check: Are you in a trading session window?
  - Trend: 13:30-17:00 UTC (weekdays only)
  - Mean Reversion: 00:00-07:00 UTC + weekends
✗ Check: Is market in BALANCE or IMBALANCE regime?
  - Review dashboard "Regime" column
✗ Check: CVD momentum strong enough?
  - Review logs for CVD values
→ Solution: Adjust thresholds in config.yaml
```

### "Position size too small / rejected"
```
✗ Check: Entry price × quantity ≥ Binance min notional ($10)
✗ Check: Quantity rounds to exchange stepSize (usually 0.001)
→ Solution: Increase equity or decrease leverage cap
```

### "Bot pauses after 1-2 trades"
```
✗ Check: Hit daily loss limit?
✗ Check: Exceeded max_daily_loss_pct (default 3%)?
→ Solution: Review P&L, adjust risk_per_trade_pct lower
```

---

## Optimization Path

### Week 1: Learn the System
- Run on testnet with default config
- Let 10-20 trades execute
- Record win rate, average R:R
- Read logs to understand signals

### Week 2: Tune Parameters
- If too many false signals → increase `big_trade_threshold_pct`
- If missing entries → decrease `cvd_confirmation_threshold`
- If holding losers too long → decrease `max_hold_candles`
- If stops too tight → increase `stop_loss_buffer_pct`

### Week 3: Add Pairs
- Start with 2-3 liquid pairs (BTC, ETH)
- Scan more if win rate stays > 55%
- Monitor correlations (avoid trading same news on 5 pairs)

### Week 4: Move to Live (Optional)
- **Only if** consistent +5-10% monthly on testnet
- Start with **1% account size** (e.g., $100 testnet → $1000 live)
- Scale up slowly (double every profitable month)

---

## Expected Performance

### Testnet Benchmarks (hypothetical)
| Metric | Poor | Average | Good |
|--------|------|---------|------|
| Win Rate | <40% | 50-55% | >60% |
| Avg R:R | <1.5 | 1.8-2.2 | >2.5 |
| Monthly Return | -5% | +10-15% | +20%+ |
| Max Drawdown | >20% | 10-15% | <10% |

**Note:** These are *targets*, not guarantees. Crypto is volatile.

---

## Safety Reminders

🚨 **Capital at Risk:** Starting with $100 means you can lose $100 (100% loss possible)

🚨 **Automation Risk:** Bugs, market gaps, liquidations can cause rapid losses

🚨 **Market Risk:** Crypto doesn't sleep; trades happen 24/7

🚨 **Tax Liability:** Crypto gains are taxable in most jurisdictions (file your taxes!)

---

## Next Steps

1. **Copy API keys** from Binance Testnet
2. **Edit config.yaml** with your credentials
3. **Run:** `python launcher.py`
4. **Watch dashboard** and monitor logs
5. **Review first 5 trades** manually
6. **Optimize parameters** based on signal quality
7. **Document results** in a trading journal
8. **Only go live** after consistent testnet profits

---

## Questions?

- 📖 **Full docs:** `README.md`
- 🔧 **Strategy details:** See `strategy.py` comments
- 📊 **Volume Profile:** See `volume_profile.py` for math
- 💰 **Risk math:** See `risk_manager.py` for position sizing

---

**Good luck! Start small, test thoroughly, scale slowly.** 🚀
