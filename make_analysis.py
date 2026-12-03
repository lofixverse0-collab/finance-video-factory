#!/usr/bin/env python3
"""Master Assembler - Finance Video Factory

Stitches all clips together using ffmpeg, adds SFX, transitions, captions,
and exports the final analysis video.

Usage:
    python3 make_analysis.py [ticker] [--topic TOPIC]
"""

import os
import sys
import subprocess
import asyncio
from pathlib import Path

OUTPUT_DIR = Path(__file__).parent / "output"
SFX_DIR = Path(__file__).parent / "sfx"


def run_ffmpeg(args: list, description: str = "") -> bool:
    """Run ffmpeg command and return success status."""
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning"] + args
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            print(f"✓ {description}")
            return True
        else:
            print(f"✗ {description}: {result.stderr}", file=sys.stderr)
            return False
    except Exception as e:
        print(f"✗ {description}: {e}", file=sys.stderr)
        return False


def concat_clips_simple(clips: list, output: Path) -> bool:
    """Concatenate video clips using concat demuxer."""
    list_file = OUTPUT_DIR / "concat_list.txt"
    with open(list_file, "w") as f:
        for clip in clips:
            f.write(f"file '{clip.resolve()}'\n")

    args = [
        "-f", "concat", "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        str(output)
    ]
    return run_ffmpeg(args, "Concatenate video clips")


def add_audio_and_sfx(video: Path, audio: Path, output: Path, ambient: Path = None) -> bool:
    """Add narration audio, ambient loop (ducked to 10%), and whoosh SFX at transitions."""
    whoosh = SFX_DIR / "whoosh.mp3"
    pop = SFX_DIR / "pop.mp3"

    args = ["-i", str(video), "-i", str(audio)]
    inputs_count = 2

    filter_parts = ["[1:a]volume=1.0[narr]"]

    if ambient and ambient.exists():
        args.extend(["-i", str(ambient)])
        inputs_count += 1
        filter_parts.append(f"[{inputs_count-1}:a]volume=0.10,aloop=loop=-1:size=2e+09[amb]")

    if whoosh.exists():
        args.extend(["-i", str(whoosh)])
        inputs_count += 1
        filter_parts.append(f"[{inputs_count-1}:a]volume=0.6,adelay=4800|4800[w1]")
        filter_parts.append(f"[{inputs_count-1}:a]volume=0.6,adelay=8800|8800[w2]")

    if pop.exists():
        args.extend(["-i", str(pop)])
        inputs_count += 1
        filter_parts.append(f"[{inputs_count-1}:a]volume=0.5,adelay=5500|5500[p1]")
        filter_parts.append(f"[{inputs_count-1}:a]volume=0.5,adelay=9500|9500[p2]")

    mix_inputs = "[narr]"
    if ambient and ambient.exists():
        mix_inputs += "[amb]"
    if whoosh.exists():
        mix_inputs += "[w1][w2]"
    if pop.exists():
        mix_inputs += "[p1][p2]"

    total_mix = len(mix_inputs.split(']['))
    filter_complex = ";".join(filter_parts) + f";{mix_inputs}amix=inputs={total_mix}:duration=first:dropout_transition=2[aout]"

    args.extend([
        "-filter_complex", filter_complex,
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        str(output)
    ])

    return run_ffmpeg(args, "Mix narration, ambient loop, and SFX")


def burn_captions_lower_third(video: Path, srt: Path, output: Path) -> bool:
    """Burn analysis.srt in the lower third with bold yellow/white styling."""
    # Subtitle styling: FontSize=20, PrimaryColour=&H0000FFFF (yellow), Outline=2, MarginV=160
    subtitles_filter = f"subtitles={srt.name}:force_style='FontName=DejaVu Sans,FontSize=20,PrimaryColour=&H0000FFFF,OutlineColour=&H00000000,BackColour=&H80000000,Bold=1,Outline=2,Shadow=1,MarginV=160,Alignment=2'"

    args = [
        "-i", str(video),
        "-vf", subtitles_filter,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "18",  # Crisp quality
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        str(output)
    ]
    return run_ffmpeg(args, "Burn captions (bold yellow, lower third, CRF 18)")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Master Assembler - Finance Video Factory")
    parser.add_argument("ticker", nargs="?", default="^GSPC", help="Stock/ticker symbol")
    parser.add_argument("--topic", default="global markets", help="News topic")
    args = parser.parse_args()

    ticker = args.ticker
    topic = args.topic
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"\n=== Finance Video Factory Assembler: {ticker} ===\n")

    # 1. Re-run news card and charts to ensure updated visuals (zoom, S/R lines, highlighter)
    print("[1/5] Generating fresh visual clips...")
    news_script = Path(__file__).parent / "news_card.py"
    chart_script = Path(__file__).parent / "chart_clip.py"

    if news_script.exists():
        subprocess.run([sys.executable, str(news_script), "--ticker", ticker, "--topic", topic])
    if chart_script.exists():
        subprocess.run([sys.executable, str(chart_script), "--ticker", ticker])

    # 2. Collect clips
    print("\n[2/5] Collecting video clips...")
    clips = []
    for clip_name in ["01_news.mp4", "02_weekly.mp4", "03_daily.mp4"]:
        p = OUTPUT_DIR / clip_name
        if p.exists():
            clips.append(p)
            print(f"  ✓ Found: {clip_name}")
        else:
            print(f"  ✗ Missing: {clip_name}")

    if not clips:
        print("✗ No clips found")
        return 1

    # 3. Concatenate clips
    print("\n[3/5] Concatenating video clips...")
    concatenated = OUTPUT_DIR / "concatenated.mp4"
    if not concat_clips_simple(clips, concatenated):
        return 1

    # 4. Add narration audio + ambient + SFX
    print("\n[4/5] Mixing audio (narration, ambient loop, SFX)...")
    prefix = ticker.replace("^", "index").replace(".", "_")
    narration_audio = OUTPUT_DIR / f"{prefix}.mp3"
    ambient = SFX_DIR / "ambient_loop.mp3"

    if not narration_audio.exists():
        # Fallback to analysis.mp3
        narration_audio = OUTPUT_DIR / "analysis.mp3"

    with_audio = OUTPUT_DIR / "with_audio.mp4"
    if not add_audio_and_sfx(concatenated, narration_audio, with_audio, ambient):
        return 1

    # 5. Burn captions (analysis.srt)
    print("\n[5/5] Burning captions in lower third...")
    narration_srt = OUTPUT_DIR / f"{prefix}.srt"
    if not narration_srt.exists():
        narration_srt = OUTPUT_DIR / "analysis.srt"
    if not narration_srt.exists():
        narration_srt = OUTPUT_DIR / "captions.srt"

    final = OUTPUT_DIR / "final_analysis.mp4"
    if not burn_captions_lower_third(with_audio, narration_srt, final):
        return 1

    # Cleanup temp files
    concatenated.unlink(missing_ok=True)
    with_audio.unlink(missing_ok=True)
    (OUTPUT_DIR / "concat_list.txt").unlink(missing_ok=True)

    # Copy to /sdcard/Download/
    print("\n=== Assembly Complete ===")
    if final.exists():
        size_mb = final.stat().st_size / 1024 / 1024
        print(f"✓ Output: {final}")
        print(f"✓ Size: {size_mb:.2f} MB")

        sdcard_dest = Path("/sdcard/Download/final_analysis.mp4")
        if sdcard_dest.parent.exists():
            try:
                import shutil
                shutil.copy2(final, sdcard_dest)
                print(f"✓ Copied to: {sdcard_dest}")
            except Exception as e:
                print(f"✗ Could not copy to /sdcard/: {e}")
        return 0
    else:
        print("✗ Failed to generate final video")
        return 1


if __name__ == "__main__":
    exit(main())