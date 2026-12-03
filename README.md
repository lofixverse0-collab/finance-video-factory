# Mobile-Lightweight Faceless Finance Video Factory

Automated finance news video generation pipeline that creates professional videos with narration, sound effects, and candlestick charts.

## Quick Start

Run the full pipeline for any finance news topic or ticker:

```bash
python3 make_analysis.py [ticker] [--topic TOPIC]
```

**Defaults:**
- Ticker: `^GSPC` (S&P 500)
- Topic: `global markets`

## Pipeline Outputs

- `./output/final_analysis.mp4` — Assembled video with narration, SFX, captions
- `./output/01_news.mp4` — News card highlight
- `./output/02_weekly.mp4` — Weekly candlestick chart
- `./output/03_daily.mp4` — Daily candlestick chart
- `./sfx/*.mp3` — Sound effects (whoosh, marker, pop, ambient loop)

## Features

### Voice Engine
- **ElevenLabs API** (primary) - If `ELEVENLABS_API_KEY` is set in `.env`
- **edge-tts** (fallback) - Free text-to-speech with English, Hindi voices

### News Card
- 1080x1920 white newspaper card on dark slate backdrop
- Glowing yellow marker (#FACC15 at 45% opacity) swept across key sentences
- Publisher badge and cover image

### Charts
- yfinance OHLCV data via mplfinance
- Dark-mode "nightclouds" candlestick + volume charts
- Dashed support/resistance lines
- Iconify PNG badges

## Rules

- Uses ONLY: requests, gnews, newsfetch, yfinance, mplfinance, Pillow, edge-tts, python-dotenv
- FFmpeg flags: `-preset veryfast -crf 23` for all encodes
- No Chromium, Remotion, or MoviePy installations

## Setup

1. Create `.env` file (optional - for ElevenLabs):
```env
ELEVENLABS_API_KEY=sk-...
ELEVENLABS_VOICE_ID=...        # optional
```

2. Install dependencies:
```bash
pip install yfinance mplfinance gnews newsfetch python-dotenv python-edge-tts Pillow
```

3. Run the pipeline:
```bash
python3 make_analysis.py "^GSPC" --topic "global markets"
```

## Architecture

The pipeline consists of these core scripts:

- `make_analysis.py` - Master assembler (main entry point)
- `news_card.py` - News card generator with marker highlight
- `chart_clip.py` - Candlestick chart generator
- `sfx_motion.py` - Sound effect synthesis
- `voice.py` - Text-to-speech narration

MIT License