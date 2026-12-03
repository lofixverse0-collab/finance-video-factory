#!/usr/bin/env python3
"""
Backtest Script: Test Champion RSI Momentum Strategy with 5% Risk per trade on 24-month BTC/USDT data
"""

import pandas as pd
import numpy as np
import os

def run_5pct_backtest():
    file_path = "./data_cache/BTC_USDT_24m.csv"
    if not os.path.exists(file_path):
        print("Dataset not found.")
        return

    df = pd.read_csv(file_path)
    close = df['close'].values
    open_p = df['open'].values
    high = df['high'].values
    low = df['low'].values
    n = len(close)

    # Compute RSI 14
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    rsi_vals = rsi.values

    sma = pd.Series(close).rolling(window=50).mean().values

    # Generate signals: buy when rsi < 35 and close > sma, sell when rsi > 65 or close < sma
    signals = np.zeros(n)
    pos = 0
    for i in range(50, n):
        if rsi_vals[i] < 35 and close[i] > sma[i]:
            pos = 1
        elif rsi_vals[i] > 65 or close[i] < sma[i]:
            pos = 0
        signals[i] = pos

    starting_equity = 100.0
    equity = starting_equity
    risk_pct = 0.05
    friction = 0.003

    position = 0
    entry_price = 0.0
    trades = []
    equity_curve = [starting_equity]

    for i in range(1, n - 1):
        target_pos = signals[i]
        exec_price = open_p[i+1]

        if position == 0 and target_pos == 1:
            position = 1
            entry_price = exec_price * (1.0 + friction / 2)
        elif position == 1 and target_pos == 0:
            exit_price = exec_price * (1.0 - friction / 2)
            trade_ret = (exit_price - entry_price) / entry_price

            dollar_risk = equity * risk_pct
            assumed_stop = 0.03
            pnl = dollar_risk * (trade_ret / assumed_stop)

            equity += pnl
            if equity < 5.0:
                equity = 5.0
                break

            trades.append(pnl)
            equity_curve.append(equity)
            position = 0

    total_return = (equity - starting_equity) / starting_equity
    wins = [t for t in trades if t > 0]
    win_rate = len(wins) / len(trades) if trades else 0.0

    peak = starting_equity
    max_dd = 0.0
    for eq in equity_curve:
        if eq > peak:
            peak = eq
        dd = (peak - eq) / peak
        if dd > max_dd:
            max_dd = dd

    print("="*60)
    print("RESULTS: CHAMPION STRATEGY WITH 5% RISK PER TRADE (24M BTC)")
    print("="*60)
    print(f"Starting Equity:     ${starting_equity:,.2f}")
    print(f"Ending Equity:       ${equity:,.2f}")
    print(f"Total Return:        {total_return*100:+,.2f}%")
    print(f"Total Trades:        {len(trades)}")
    print(f"Win Rate:            {win_rate*100:.1f}%")
    print(f"Max Drawdown:        {max_dd*100:.2f}%")
    print("="*60)

if __name__ == "__main__":
    run_5pct_backtest()
