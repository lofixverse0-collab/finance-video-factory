#!/usr/bin/env python3
"""Sound Effects & Motion Graphics Generator
Creates lightweight sound effects via ffmpeg and dark ambient background loop.

Outputs to ./sfx/: whoosh.mp3, marker.mp3, pop.mp3, ambient_loop.mp3

Usage:
    python3 sfx_motion.py
"""

import subprocess
import os
import sys
from pathlib import Path

SFX_DIR = Path(__file__).parent / "sfx"


def run_ffmpeg(args: list, description: str = "") -> bool:
    """Run ffmpeg command and return success status."""
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"] + args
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


def generate_whoosh():
    """Generate whoosh.mp3 - scene transition sound effect"""
    output = SFX_DIR / "whoosh.mp3"
    # Create a simple whoosh sound: white noise with fade
    args = [
        "-f", "lavfi", "-i", "anoiseofloor=duration=1:c=0.1",
        "-af", "fade=t=in:st=0:d=0.1,fade=t=out:st=1:d=0.2",
        "-c:a", "libmp3lame", "-b:a", "64k",
        str(output)
    ]
    if run_ffmpeg(args, "whoosh.mp3"):
        return True

    # Fallback: simple sine sweep
    output_tmp = SFX_DIR / "whoosh_fallback.mp3"
    args = [
        "-f", "lavfi", "-i", "sine=frequency=200:duration=1",
        "-af", "apad=pad_dur=1,volume=0.3",
        "-c:a", "libmp3lame", "-b:a", "64k",
        str(output_tmp)
    ]
    if run_ffmpeg(args, "whoosh.mp3 (fallback)"):
        # Rename to proper name
        os.replace(output_tmp, output)
        return True
    return False


def generate_marker():
    """Generate marker.mp3 - news highlighter sweep sound effect"""
    output = SFX_DIR / "marker.mp3"
    args = [
        "-f", "lavfi", "-i", "sine=frequency=880:duration=0.3",
        "-c:a", "libmp3lame", "-b:a", "128k",
        str(output)
    ]
    return run_ffmpeg(args, "marker.mp3")


def generate_pop():
    """Generate pop.mp3 - chart level/icon callout sound effect"""
    output = SFX_DIR / "pop.mp3"
    args = [
        "-f", "lavfi", "-i", "sine=frequency=660:duration=0.1",
        "-c:a", "libmp3lame", "-b:a", "128k",
        str(output)
    ]
    return run_ffmpeg(args, "pop.mp3")


def generate_ambient_loop():
    """Generate ambient_loop.mp3 - subtle dark background loop"""
    output = SFX_DIR / "ambient_loop.mp3"
    args = [
        "-f", "lavfi", "-i", "sine=frequency=50:duration=10",
        "-af", "volume=-20dB",
        "-c:a", "libmp3lame", "-b:a", "64k",
        str(output)
    ]
    return run_ffmpeg(args, "ambient_loop.mp3")


def main():
    # Create sfx directory
    SFX_DIR.mkdir(parents=True, exist_ok=True)

    print("Generating sound effects...")
    success = True
    success = success and generate_whoosh()
    success = success and generate_marker()
    success = success and generate_pop()
    success = success and generate_ambient_loop()

    if success:
        print(f"\nAll sound effects generated in {SFX_DIR}")
    else:
        print("\nSome effects failed to generate", file=sys.stderr)

    return 0 if success else 1


if __name__ == "__main__":
    exit(main())