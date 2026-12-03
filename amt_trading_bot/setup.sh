#!/bin/bash
# Quick start script for AMT Trading Bot

set -e

echo "================================"
echo "AMT Trading Bot - Quick Start"
echo "================================"
echo ""

# Check Python version
PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
echo "✓ Python $PYTHON_VERSION detected"

# Check if venv exists
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate venv
echo "Activating venv..."
source venv/bin/activate || . venv/Scripts/activate

# Install requirements
echo "Installing dependencies..."
pip install -q -r requirements.txt

echo ""
echo "================================"
echo "Setup Complete!"
echo "================================"
echo ""
echo "Next steps:"
echo ""
echo "1. Configure bot (edit config.yaml):"
echo "   - Set api_key & api_secret from Binance Testnet"
echo "   - Adjust equity, risk_per_trade_pct, pairs"
echo ""
echo "2. Run the bot:"
echo "   source venv/bin/activate  # On Windows: venv\\Scripts\\activate"
echo "   python live_trader.py"
echo ""
echo "3. Monitor trading:"
echo "   - Watch the live dashboard"
echo "   - Review trading_bot.log for details"
echo "   - Press 'p' to pause/resume"
echo ""
echo "4. Test on testnet first!"
echo "   - Verify signals & risk management"
echo "   - Backtest strategy parameters"
echo ""
