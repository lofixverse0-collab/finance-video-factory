#!/usr/bin/env python3
"""
AMT Trading Bot Launcher
Simplified entry point with configuration validation
"""

import sys
import os
from pathlib import Path

def check_dependencies():
    """Check if required packages are installed"""
    required = {
        "pandas": "Data processing",
        "numpy": "Numerical computing",
        "requests": "HTTP requests",
        "yaml": "Config file parsing (pyyaml)",
        "websocket": "WebSocket streams (websocket-client)",
        "rich": "Terminal UI",
    }

    missing = []
    for package, description in required.items():
        try:
            __import__(package)
            print(f"✓ {package:20} - {description}")
        except ImportError:
            missing.append(f"  pip install {package if package != 'yaml' else 'pyyaml'} {package if package != 'websocket' else 'websocket-client'}")
            print(f"✗ {package:20} - {description} [MISSING]")

    return len(missing) == 0, missing


def check_config():
    """Validate config.yaml exists and has API keys"""
    config_file = Path("config.yaml")

    if not config_file.exists():
        print("✗ config.yaml not found!")
        return False

    with open(config_file, "r") as f:
        content = f.read()

    # Check for placeholder values
    if 'api_key: ""' in content or 'api_secret: ""' in content:
        print("⚠ Warning: API credentials are empty in config.yaml")
        print("  Set them before running: export BINANCE_API_KEY=... BINANCE_API_SECRET=...")
        return True  # Still allow run, will use env vars

    return True


def main():
    """Main launcher"""
    print("\n" + "="*70)
    print("🤖 AMT Trading Bot - Launcher")
    print("="*70 + "\n")

    # 1. Check dependencies
    print("Checking dependencies...")
    deps_ok, missing = check_dependencies()

    if not deps_ok:
        print("\n❌ Missing dependencies! Install with:")
        for cmd in missing:
            print(cmd)
        print("\nOr: pip install -r requirements.txt")
        sys.exit(1)

    print("\n✓ All dependencies installed\n")

    # 2. Check config
    print("Checking configuration...")
    if not check_config():
        sys.exit(1)

    print("✓ Configuration valid\n")

    # 3. Launch bot
    print("="*70)
    print("Launching AMT Trading Bot...")
    print("="*70 + "\n")

    try:
        from live_trader import LiveTradingBot
        import asyncio

        bot = LiveTradingBot("config.yaml")
        asyncio.run(bot.run())

    except KeyboardInterrupt:
        print("\n\nBot stopped by user")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
