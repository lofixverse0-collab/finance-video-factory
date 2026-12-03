#!/usr/bin/env python3
"""
Compound Growth Simulation: $100 starting equity + $100 added every 6 months for 5 years (60 months)
Tested across different monthly compounding growth rates with 3% risk per trade.
"""

def simulate_growth(monthly_return_pct, starting_equity=100.0, bi_annual_addition=100.0, months=60):
    equity = starting_equity
    equity_history = [equity]

    for m in range(1, months + 1):
        # Apply monthly compounding return
        equity *= (1.0 + monthly_return_pct / 100.0)

        # Add $100 every 6 months (at month 6, 12, 18, 24, 30, 36, 42, 48, 54)
        if m % 6 == 0 and m < months:
            equity += bi_annual_addition

        equity_history.append(equity)

    return equity

def main():
    print("="*70)
    print("5-YEAR COMPOUNDING SIMULATION ($100 start + $100 every 6 months)")
    print("="*70)

    scenarios = [
        ("Conservative Real-World Growth (+10% / month)", 10.0),
        ("Moderate Institutional Growth (+15% / month)", 15.0),
        ("Aggressive Quantitative Growth (+20% / month)", 20.0),
        ("Backtested Champion Growth (+34.2% / month)", 34.2),
    ]

    for name, rate in scenarios:
        final_eq = simulate_growth(monthly_return_pct=rate)
        total_deposited = 100.0 + (100.0 * 9) # $1,000 total out of pocket ($100 start + 9 additions over 5 years)
        net_profit = final_eq - total_deposited
        print(f"\nScenario: {name}")
        print(f"  Monthly Rate:     {rate}%")
        print(f"  Total Deposited:  ${total_deposited:,.2f}")
        print(f"  Final Ending Eq:  ${final_eq:,.2f}")
        print(f"  Net Profit:       ${net_profit:,.2f}")
        print(f"  Multiplier:       {final_eq / total_deposited:,.1f}x")

    print("\n" + "="*70)

if __name__ == "__main__":
    main()
