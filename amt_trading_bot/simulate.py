#!/usr/bin/env python3
"""
Monte Carlo Simulator & Win-Rate Sweep (simulate.py)
- 30-Level Compounding System ($20 to $52,400+)
- 23% Risk / 30% Reward per trade
- Multi-win-rate sweep (default: 45%, 50%, 55%, 60%, 65%)
- Terminal summary table via tabulate
- Matplotlib visualizations saved to results_summary.png
"""

import argparse
import sys
import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

try:
    from tabulate import tabulate
except ImportError:
    print("tabulate package not found. Installing...")
    os.system(f"{sys.executable} -m pip install tabulate")
    from tabulate import tabulate

from strategy import StrategySignalGenerator


class CompoundingSimulator:
    def __init__(self, starting_balance=20.0, target_balance=52400.0, risk_pct=0.23, reward_pct=0.30, max_trades=3000):
        self.starting_balance = starting_balance
        self.target_balance = target_balance
        self.risk_pct = risk_pct
        self.reward_pct = reward_pct
        self.max_trades = max_trades
        self.thresholds = self._generate_levels()

    def _generate_levels(self):
        levels = [self.starting_balance]
        curr = self.starting_balance
        for _ in range(1, 30):
            curr *= (1.0 + self.reward_pct)
            levels.append(curr)
        return levels

    def run_single_bot(self, win_rate: float, signal_stream=None) -> dict:
        """
        Runs a single bot account through the 30-level compounding system.
        """
        balance = self.starting_balance
        trades_taken = 0
        current_level_idx = 0
        balance_history = [balance]

        # If signal stream is provided, use it; otherwise use synthetic random binomial trials
        use_signals = signal_stream is not None and len(signal_stream) > 0
        sig_idx = 0

        while balance >= 1.0 and balance < self.target_balance and trades_taken < self.max_trades:
            if use_signals:
                if sig_idx >= len(signal_stream):
                    break
                is_win = signal_stream[sig_idx] == 1
                sig_idx += 1
            else:
                is_win = np.random.rand() < win_rate

            if is_win:
                balance *= (1.0 + self.reward_pct)
            else:
                balance *= (1.0 - self.risk_pct)

            trades_taken += 1
            balance_history.append(balance)

            # Update level dynamically
            while current_level_idx < len(self.thresholds) - 1 and balance >= self.thresholds[current_level_idx + 1]:
                current_level_idx += 1
            while current_level_idx > 0 and balance < self.thresholds[current_level_idx]:
                current_level_idx -= 1

        status = "Stalled"
        if balance >= self.target_balance:
            status = "Success"
        elif balance < 1.0:
            status = "BlownUp"

        return {
            "status": status,
            "trades": trades_taken,
            "final_balance": balance,
            "history": balance_history
        }

    def run_monte_carlo(self, num_bots=1000, win_rates=[0.45, 0.50, 0.55, 0.60, 0.65], signal_stream=None) -> dict:
        sweep_results = {}

        for wr in win_rates:
            print(f"Running Monte Carlo simulation for Win Rate: {wr*100:.0f}% ({num_bots} bots)...")
            success_count = 0
            blowup_count = 0
            stalled_count = 0
            trade_counts_success = []
            trajectories = []

            for b in range(num_bots):
                res = self.run_single_bot(win_rate=wr, signal_stream=signal_stream)
                trajectories.append(res['history'])
                if res['status'] == 'Success':
                    success_count += 1
                    trade_counts_success.append(res['trades'])
                elif res['status'] == 'BlownUp':
                    blowup_count += 1
                else:
                    stalled_count += 1

            success_rate = (success_count / num_bots) * 100.0
            blowup_rate = (blowup_count / num_bots) * 100.0
            stalled_rate = (stalled_count / num_bots) * 100.0

            median_trades = float(np.median(trade_counts_success)) if trade_counts_success else 0.0
            mean_trades = float(np.mean(trade_counts_success)) if trade_counts_success else 0.0
            expectancy = ((1.0 + self.reward_pct) ** wr) * ((1.0 - self.risk_pct) ** (1.0 - wr)) - 1.0

            sweep_results[wr] = {
                "success_rate": success_rate,
                "blowup_rate": blowup_rate,
                "stalled_rate": stalled_rate,
                "median_trades": median_trades,
                "mean_trades": mean_trades,
                "expectancy": expectancy,
                "trajectories": trajectories
            }

        return sweep_results


def plot_results(sweep_results, thresholds):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 6))

    # Plot 1: Equity Trajectories for Primary Win Rate (60%)
    primary_wr = 0.60
    if primary_wr in sweep_results:
        trajectories = sweep_results[primary_wr]['trajectories']
        for traj in trajectories[:100]:  # Plot first 100 paths to keep clean
            ax1.plot(traj, color='dodgerblue', alpha=0.08, lw=0.8)

        # Plot level thresholds
        for idx, th in enumerate(thresholds):
            ax1.axhline(th, color='crimson', linestyle='--', alpha=0.3, lw=0.8)

        ax1.set_yscale('log')
        ax1.set_title(f"Bot Equity Trajectories (Win Rate: {primary_wr*100:.0f}%)", fontsize=12, fontweight='bold')
        ax1.set_xlabel("Trade Count", fontsize=10)
        ax1.set_ylabel("Account Balance ($ - Log Scale)", fontsize=10)
        ax1.grid(True, which="both", ls="--", alpha=0.3)

    # Plot 2: Win-Rate Survival & Completion Curves
    win_rates = sorted(sweep_results.keys())
    success_rates = [sweep_results[wr]['success_rate'] for wr in win_rates]
    blowup_rates = [sweep_results[wr]['blowup_rate'] for wr in win_rates]

    x = np.arange(len(win_rates))
    width = 0.35

    ax2.bar(x - width/2, success_rates, width, label='Success Rate ($52.4k+)', color='forestgreen', alpha=0.85)
    ax2.bar(x + width/2, blowup_rates, width, label='Blow-Up Rate (<$1)', color='crimson', alpha=0.85)

    ax2.set_ylabel('Percentage (%)', fontsize=10)
    ax2.set_title('Success vs. Blow-Up Rate Across Win Rates', fontsize=12, fontweight='bold')
    ax2.set_xticks(x)
    ax2.set_xticklabels([f"{wr*100:.0f}%" for wr in win_rates])
    ax2.legend(loc='upper right')
    ax2.grid(True, axis='y', linestyle='--', alpha=0.3)

    plt.tight_layout()
    output_path = "results_summary.png"
    plt.savefig(output_path, dpi=300)
    print(f"\n📊 Visualizations successfully saved to {output_path}")


def main():
    parser = argparse.ArgumentParser(description="30-Level Compounding Monte Carlo Simulator")
    parser.add_argument("--bots", type=int, default=1000, help="Number of Monte Carlo bots per win rate")
    parser.add_argument("--sweep", nargs="+", type=float, default=[0.45, 0.50, 0.55, 0.60, 0.65], help="Win rate sweep values")
    parser.add_argument("--max-trades", type=int, default=3000, help="Max trade cap per bot")
    parser.add_argument("--mode", type=str, default="montecarlo", choices=["montecarlo", "backtest"], help="Execution mode")
    parser.add_argument("--data", type=str, default="", help="Path to OHLCV CSV file for backtest mode")
    parser.add_argument("--strategy", type=str, default="macd", choices=["macd", "donchian"], help="Strategy signal method")
    args = parser.parse_args()

    signal_stream = None
    if args.mode == "backtest":
        if not args.data or not os.path.exists(args.data):
            print(f"Error: Data file '{args.data}' not found for backtest mode.")
            sys.exit(1)
        print(f"Loading historical data from {args.data}...")
        df = pd.read_csv(args.data)
        generator = StrategySignalGenerator(method=args.strategy)
        df_sig = generator.generate_signals(df)
        signal_stream = df_sig['signal'].values
        print(f"Generated {len(signal_stream)} signal bars from historical data.")

    simulator = CompoundingSimulator(starting_balance=20.0, target_balance=52400.0, max_trades=args.max_trades)

    sweep_results = simulator.run_monte_carlo(num_bots=args.bots, win_rates=args.sweep, signal_stream=signal_stream)

    # Print Summary Table
    table_data = []
    for wr in sorted(sweep_results.keys()):
        res = sweep_results[wr]
        table_data.append([
            f"{wr*100:.0f}%",
            f"{res['success_rate']:.1f}%",
            f"{res['blowup_rate']:.1f}%",
            f"{res['stalled_rate']:.1f}%",
            int(res['median_trades']),
            int(res['mean_trades']),
            f"{res['expectancy']:+.4f}"
        ])

    headers = ["Win Rate", "Success Rate (%)", "Blow-Up Rate (%)", "Stalled Rate (%)", "Median Trades to Win", "Mean Trades to Win", "Geometric Expectancy"]

    print("\n" + "="*90)
    print("🏆 30-LEVEL HIGH-RISK COMPOUNDING: MONTE CARLO SWEEP SUMMARY")
    print("="*90)
    print(tabulate(table_data, headers=headers, tablefmt="fancy_grid"))
    print("="*90)

    # Generate plots
    plot_results(sweep_results, simulator.thresholds)


if __name__ == "__main__":
    main()
