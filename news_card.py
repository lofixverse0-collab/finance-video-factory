#!/usr/bin/env python3
"""News Article Highlighter
Fetches top global/local finance article and renders as 1080x1920 news card video.

Usage:
    python3 news_card.py [--ticker TICKER] [--topic TOPIC]

Outputs: ./output/01_news.mp4
"""

import os
import sys
import subprocess
import textwrap
from pathlib import Path
from datetime import datetime

try:
    import requests
except ImportError:
    print("requests not installed", file=sys.stderr)
    sys.exit(1)

try:
    import gnews
except ImportError:
    print("gnews not installed", file=sys.stderr)
    sys.exit(1)

try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
except ImportError:
    print("Pillow not installed", file=sys.stderr)
    sys.exit(1)

OUTPUT_DIR = Path(__file__).parent / "output"
SFX_DIR = Path(__file__).parent / "sfx"


def fetch_news(ticker: str = None, topic: str = "finance global") -> dict:
    """Fetch news article using gnews."""
    try:
        search_query = topic if not ticker else f"{topic} {ticker}"
        gnews_client = gnews.GNews(language="en", country="us", max_results=3, period="7d")
        news = gnews_client.get_news(search_query)

        if news and len(news) > 0:
            article = news[0]
            return {
                "title": article.get("title", "Market Update"),
                "description": article.get("description", article.get("content", "")[:200] + "..."),
                "url": article.get("url", ""),
                "image_url": article.get("image"),
                "source": article.get("source", {}).get("name", "Financial Times"),
                "published_at": article.get("publishedAt", datetime.now().strftime("%b %d, %Y"))
            }
    except Exception as e:
        print(f"gnews error: {e}", file=sys.stderr)

    return {
        "title": "Global Markets Rally as Investors React to Key Economic Data",
        "description": "Markets saw significant movement overnight as traders digested the latest economic indicators and corporate earnings reports. Risk assets showed resilience with key indices posting gains across major exchanges.",
        "url": "https://example.com/news",
        "image_url": None,
        "source": "Financial Times",
        "published_at": datetime.now().strftime("%b %d, %Y")
    }


def download_cover_image(image_url: str) -> Image.Image:
    """Download cover image or return a fallback finance banner."""
    if image_url:
        try:
            resp = requests.get(image_url, timeout=5)
            if resp.status_code == 200:
                from io import BytesIO
                img = Image.open(BytesIO(resp.content)).convert("RGB")
                return img
        except Exception:
            pass

    # Fallback finance placeholder (dark teal gradient with grid)
    img = Image.new("RGB", (820, 360), color="#16213e")
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 800, 340], outline="#0f3460", width=4)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 36)
    except:
        font = ImageFont.load_default()
    draw.text((60, 150), "GLOBAL MARKETS INSIGHT", fill="#00adb5", font=font)
    return img


def create_news_card(article: dict, output_video: Path) -> bool:
    """Create news card video with white newspaper card and animated highlighter."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    WIDTH, HEIGHT = 1080, 1920

    # Dark slate background
    bg = Image.new("RGB", (WIDTH, HEIGHT), color="#0f1016")
    draw = ImageDraw.Draw(bg)

    # Newspaper card dimensions: 940x1150 centered vertically
    card_w, card_h = 940, 1150
    card_x = (WIDTH - card_w) // 2
    card_y = (HEIGHT - card_h) // 2

    # Draw white rounded newspaper card
    # We simulate rounded corners with a rectangle + arcs or simple filled box with subtle border
    draw.rounded_rectangle([card_x, card_y, card_x + card_w, card_y + card_h], radius=24, fill="#ffffff", outline="#e2e8f0", width=2)

    # Load fonts
    try:
        font_title = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 40)
        font_desc = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 26)
        font_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
        font_meta = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20)
    except:
        font_title = font_desc = font_badge = font_meta = ImageFont.load_default()

    # Publisher badge (top left inside card)
    badge_x = card_x + 50
    badge_y = card_y + 50
    source_text = article.get("source", "Financial News")[:25].upper()
    draw.rounded_rectangle([badge_x, badge_y, badge_x + len(source_text) * 12 + 30, badge_y + 40], radius=8, fill="#0f3460")
    draw.text((badge_x + 15, badge_y + 10), source_text, fill="#ffffff", font=font_badge)

    # Date (top right inside card)
    date_text = article.get("published_at", "Today")
    draw.text((card_x + card_w - 200, badge_y + 12), date_text, fill="#718096", font=font_meta)

    # Title (wrapped)
    title_y = badge_y + 75
    wrapped_title = textwrap.wrap(article.get("title", ""), width=36)
    for line in wrapped_title[:3]:
        draw.text((badge_x, title_y), line, fill="#1a202c", font=font_title)
        title_y += 50

    # Cover image inside card
    img_x = badge_x
    img_y = title_y + 20
    cover_img = download_cover_image(article.get("image_url"))
    cover_img = cover_img.resize((840, 320))
    bg.paste(cover_img, (img_x, img_y))

    # Key Summary (wrapped)
    desc_y = img_y + 350
    desc_text = article.get("description", "")[:220]
    wrapped_desc = textwrap.wrap(desc_text, width=48)
    for line in wrapped_desc[:4]:
        draw.text((badge_x, desc_y), line, fill="#4a5568", font=font_desc)
        desc_y += 38

    # Save static card image
    card_image_path = OUTPUT_DIR / "news_card_static.png"
    bg.save(card_image_path, quality=95)

    # Create video with smooth camera motion (zoom 1.0x to 1.07x) and yellow highlighter sweep from 0.8s to 2.2s
    marker_audio = SFX_DIR / "marker.mp3"

    # FFmpeg filter:
    # 1. zoompan for smooth camera motion (1.0 to 1.07 over 5s)
    # 2. drawbox for yellow highlighter (#FACC15 at 45% opacity i.e. alpha=0.45) sweeping left-to-right from t=0.8 to t=2.2
    # Key summary area to highlight: around y = desc_y - 150
    hl_y = desc_y - 150

    ffmpeg_args = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-loop", "1", "-t", "5", "-i", str(card_image_path),
    ]

    if marker_audio.exists():
        ffmpeg_args.extend(["-i", str(marker_audio)])

    filter_complex = (
        f"[0:v]scale=2160:3840,zoompan=z='min(zoom+0.0012,1.07)':d=150:s=1080x1920:fps=30[z];"
        f"[z]drawbox=x='if(between(t,0.8,2.2), (t-0.8)/1.4*800 + 120, -200)':y={hl_y}:w=420:h=40:color=yellow@0.45:t=fill[vid]"
    )

    ffmpeg_args.extend(["-filter_complex", filter_complex, "-map", "[vid]"])

    if marker_audio.exists():
        ffmpeg_args.extend(["-map", "1:a", "-shortest", "-c:a", "libmp3lame", "-b:a", "128k"])

    ffmpeg_args.extend([
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p",
        str(output_video)
    ])

    res = subprocess.run(ffmpeg_args, capture_output=True, text=True)
    if res.returncode == 0:
        print(f"✓ Generated news card video: {output_video}")
        return True
    else:
        print(f"✗ News card video generation failed: {res.stderr}", file=sys.stderr)
        # Fallback without marker audio if needed
        return False


def main():
    import argparse
    parser = argparse.ArgumentParser(description="News Article Highlighter")
    parser.add_argument("--ticker", default=None, help="Stock ticker symbol")
    parser.add_argument("--topic", default="global markets", help="News topic")
    args = parser.parse_args()

    print(f"Fetching news about: {args.topic} {args.ticker or ''}")
    article = fetch_news(args.ticker, args.topic)
    create_news_card(article, OUTPUT_DIR / "01_news.mp4")


if __name__ == "__main__":
    main()