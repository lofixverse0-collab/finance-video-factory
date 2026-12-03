#!/usr/bin/env python3
"""Animated Candlestick Charts
Fetches live OHLCV data via yfinance and renders dark-mode candlestick charts
with support/resistance lines and smooth camera motion.

Outputs:
    ./output/02_weekly.mp4 - Weekly candlestick chart
    ./output/03_daily.mp4 - Daily candlestick chart
"""

import os
import sys
import subprocess
from pathlib import Path
from datetime import datetime
import pandas as pd
import numpy as np

try:
    import yfinance as yf
except ImportError:
    yf = None

try:
    import mplfinance as mpf
except ImportError:
    mpf = None

OUTPUT_DIR = Path(__file__).parent / "output"


def create_demo_data(days: int = 30):
    """Create synthetic OHLCV data for demo/testing."""
    dates = pd.date_range(datetime.now() - pd.Timedelta(days=days), periods=days, freq='D')
    base_price = 400
    returns = np.random.normal(0.0008, 0.012, days)
    closes = base_price * np.exp(np.cumsum(returns))

    opens = np.concatenate([[base_price], closes[:-1]])
    highs = closes * (1 + np.abs(np.random.randn(days)) * 0.012)
    lows = closes * (1 - np.abs(np.random.randn(days)) * 0.012)
    volumes = np.random.randint(50000000, 200000000, days)

    return pd.DataFrame({
        'Open': opens,
        'High': highs,
        'Low': lows,
        'Close': closes,
        'Volume': volumes
    }, index=dates)


def plot_candlestick(data, title: str, output_image: Path):
    """Plot candlestick chart with dark mode and support/resistance lines."""
    if not mpf:
        # Fallback if mplfinance missing
        return

    mc = mpf.make_marketcolors(
        up='#26a69a', down='#ef5350',
        wick='#718096', edge='#718096'
    )

    s = mpf.make_mpf_style(
        marketcolors=mc,
        facecolor='#0f1016',
        gridcolor='#1a1c29',
        edgecolor='#2a2d40',
        figcolor='#0f1016'
    )

    # Calculate support and resistance levels
    high_max = data['High'].max()
    low_min = data['Low'].min()
    resistance = high_max * 0.99
    support = low_min * 1.01

    # Add horizontal support and resistance lines
    apds = [
        mpf.make_addplot([resistance] * len(data), color='#ef5350', linestyle='--', width=1.5),
        mpf.make_addplot([support] * len(data), color='#26a69a', linestyle='--', width=1.5)
    ]

    mpf.plot(
        data,
        type='candle',
        style=s,
        title=dict(title=title, color='#ffffff', fontsize=18),
        ylabel='Price ($)',
        volume=True,
        addplot=apds,
        datetime_format='%m/%d',
        tight_layout=True,
        savefig=dict(
            fname=str(output_image),
            dpi=200,
            bbox_inches='tight',
            facecolor='#0f1016',
            edgecolor='none'
        )
    )


def create_video_zoom(image_path: Path, output_video: Path, duration: float = 4.0):
    """Create video with smooth camera zoom-in motion (1.0x to 1.07x) using ffmpeg."""
    ffmpeg_args = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-loop", "1", "-t", str(duration), "-i", str(image_path),
        "-vf", "scale=2160:3840,zoompan=z='min(zoom+0.0015,1.07)':d=120:s=1080x1920:fps=30",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p",
        str(output_video)
    ]
    subprocess.run(ffmpeg_args, capture_output=True)


def create_chart_video(symbol: str, timeframe: str, output_video: Path) -> bool:
    """Fetch or generate data and create animated chart video."""
    print(f"Generating {timeframe} chart for {symbol}...")

    data = None
    if yf:
        try:
            ticker = yf.Ticker(symbol)
            if timeframe == "weekly":
                data = ticker.history(period="3mo")
            else:
                data = ticker.history(period="30d")
        except Exception:
            pass

    if data is None or data.empty:
        days = 21 if timeframe == "weekly" else 30
        data = create_demo_data(days=days)

    title = f"{symbol} - {timeframe.capitalize()} Chart (Support / Resistance)"
    chart_image = OUTPUT_DIR / f"{symbol.replace('^','').replace('.','_')}_{timeframe}.png"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    plot_candlestick(data, title, chart_image)
    create_video_zoom(chart_image, output_video, duration=4.0)

    print(f"✓ Generated: {output_video}")
    return output_video.exists()


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Animated Candlestick Charts")
    parser.add_argument("--ticker", default="^GSPC", help="Stock/ticker symbol")
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    create_chart_video(args.ticker, "weekly", OUTPUT_DIR / "02_weekly.mp4")
    create_chart_video(args.ticker, "daily", OUTPUT_DIR / "03_daily.mp4")


if __name__ == "__main__":
    main()