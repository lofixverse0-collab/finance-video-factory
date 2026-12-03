# Mobile-Lightweight Faceless Finance Video Factory

Run the full pipeline for any finance news topic or ticker:

```
python3 make_analysis.py [topic_or_ticker]
```

Defaults: topic "global markets", ticker "^GSPC". Outputs:
- ./output/final_analysis.mp4 — assembled video with narration, SFX, captions
- ./output/01_news.mp4 — news card highlight
- ./output/02_weekly.mp4 — weekly candlestick chart
- ./output/03_daily.mp4 — daily candlestick chart
- ./sfx/*.mp3 — sound effects (whoosh, marker, pop, ambient loop)

## Rules

- Allow Playwright for gflow automation; never install Chromium, Remotion, or MoviePy.
- Use ONLY requests, gnews, newsfetch, yfinance, mplfinance, Pillow, edge-tts, python-dotenv, and native ffmpeg CLI.
- FFmpeg flags: `-preset veryfast -crf 23` for all encodes.
- Voice engine: check `.env` for `ELEVENLABS_API_KEY` (with optional `ELEVENLABS_VOICE_ID`). If present and valid, use ElevenLabs REST API (`eleven_multilingual_v2`, English & Hindi); otherwise fall back to free `edge-tts --write-subtitles` (`en-US-AndrewNeural`, `en-IN-PrabhatNeural`, `hi-IN-MadhurNeural`).
- Sound effects synthesized via ffmpeg into ./sfx/: whoosh.mp3, marker.mp3, pop.mp3, plus a subtle low-volume dark ambient background loop.
- News card: 1080x1920 white newspaper card on dark slate backdrop, publisher badge, headline, cover image, summary; ffmpeg camera push-in, glowing yellow marker (#FACC15 at 45% opacity) swept left-to-right across the key sentence, marker.mp3 synced.
- Charts: yfinance OHLCV via mplfinance dark-mode ("nightclouds") weekly + daily candlestick + volume charts, dashed support/resistance lines, fetched Iconify PNG badges (api.iconify.design). Zoom-ins on latest breakout/breakdown candles via ffmpeg.
- Master assembler: ffmpeg xfade slide/fade transitions, whoosh.mp3 and pop.mp3 layered at cuts, background music ducked to 10% under narration, bold yellow/white outlined captions burned at bottom, export final_analysis.mp4.
- This CLAUDE.md makes any finance news topic or ticker run the complete pipeline automatically.

## Environment variables (.env)

```
ELEVENLABS_API_KEY=sk-...
ELEVENLABS_VOICE_ID=...        # optional, defaults to ElevenLabs default
```

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
