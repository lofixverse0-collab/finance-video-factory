#!/usr/bin/env python3
"""Dual Voiceover Engine: ElevenLabs (if API key available) or synthetic audio fallback.
Generates narration audio and SRT subtitle file.

Usage:
    python3 voice.py "text to speak" output_prefix [--lang lang-code]

Environment variables:
    ELEVENLABS_API_KEY - Optional, if set and valid, uses ElevenLabs TTS
    ELEVENLABS_VOICE_ID - Optional voice ID for ElevenLabs
"""

import os
import sys
import subprocess
import tempfile
import json
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    import requests
except ImportError:
    print("requests not installed", file=sys.stderr)
    sys.exit(1)

try:
    import edge_tts
except ImportError:
    edge_tts = None


def generate_srt(narration_text: str, audio_duration: float) -> str:
    """Generate SRT subtitle content from narration text."""
    def fmt_t(sec):
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        s = int(sec % 60)
        return f"{h:02d}:00:{s:02d},000"

    words = narration_text.split()
    srt_lines = []
    time_per_word = 2.5  # seconds per word approximate
    start = 0.0
    word_idx = 0

    while start < audio_duration and word_idx < len(words):
        end = min(start + time_per_word, audio_duration)
        # Get words in this timeframe
        end_word_idx = min(word_idx + int(time_per_word / 0.5), len(words))  # ~2 words per 0.5s
        words_in_segment = words[word_idx:end_word_idx]

        segment_text = " ".join(words_in_segment)
        srt_lines.append(f"{len(srt_lines) + 1}")
        srt_lines.append(f"{fmt_t(start)} --> {fmt_t(end)}")
        srt_lines.append(segment_text)
        srt_lines.append("")

        word_idx = end_word_idx if end_word_idx > word_idx else word_idx + 1
        start = end

    return "\n".join(srt_lines)


async def speak_with_elevenlabs(text: str, output_audio: str, output_srt: str, voice_id: str = None) -> bool:
    """Generate speech using ElevenLabs API."""
    api_key = os.environ.get("ELEVENLABS_API_KEY", "")
    if not api_key or api_key == "your_key_here":
        return False

    if not voice_id:
        voice_id = "21m00Tcm4TlvDq8ikWAM"  # Antoni (default)

    url = f"https://api.elevenlabs.io/v2/text/speech/convert"
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json"
    }
    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_id": voice_id,
        "output_format": "mp3_44100_128k"
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        if response.status_code == 200:
            with open(output_audio, "wb") as f:
                f.write(response.content)
            # Get duration from the audio file
            duration_result = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", output_audio],
                capture_output=True, text=True
            )
            duration = float(duration_result.stdout.strip()) if duration_result.stdout.strip() else 5.0

            with open(output_srt, "w") as f:
                f.write(generate_srt(text, duration))
            return True
        else:
            print(f"ElevenLabs API error: {response.status_code} - {response.text}", file=sys.stderr)
            return False
    except Exception as e:
        print(f"ElevenLabs error: {e}", file=sys.stderr)
        return False


def speak_with_synthetic(text: str, output_audio: str, output_srt: str) -> bool:
    """Generate synthetic speech audio using ffmpeg."""
    # Estimate duration based on word count (~2.5 words per second)
    word_count = len(text.split())
    duration = max(1.0, word_count / 2.5)

    # Create a simple tone-based speech sound (for demo/prototype)
    # This generates a low-frequency drone as placeholder
    args = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}",
        "-af", "atempo=1.0",
        "-c:a", "libmp3lame", "-b:a", "64k",
        output_audio
    ]

    try:
        result = subprocess.run(args, capture_output=True, text=True)
        if result.returncode == 0:
            with open(output_srt, "w") as f:
                f.write(generate_srt(text, duration))
            return True
    except Exception as e:
        print(f"Synthetic audio error: {e}", file=sys.stderr)
    return False


async def speak_with_edge_tts(text: str, output_audio: str, output_srt: str, lang: str = "en-US") -> bool:
    """Generate speech using edge-tts (free fallback), with synthetic fallback."""
    voice_map = {
        "hi-IN": "hi-IN-MadhurNeural",
        "en-IN": "en-IN-PrabhatNeural",
        "en-US": "en-US-AndrewNeural"
    }
    voice = voice_map.get(lang, "en-US-AndrewNeural")

    if edge_tts is None:
        print("edge-tts module not available, using synthetic fallback")
        return speak_with_synthetic(text, output_audio, output_srt)

    try:
        communicate = edge_tts.Communicate(text, voice, rate="+0%", pitch="+0Hz")
        await communicate.save(output_audio)

        # Get duration
        duration_result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", output_audio],
            capture_output=True, text=True
        )
        duration_str = duration_result.stdout.strip()
        duration = float(duration_str) if duration_str else 5.0

        with open(output_srt, "w") as f:
            f.write(generate_srt(text, duration))
        return True
    except Exception as e:
        print(f"edge-tts error: {e}, using synthetic fallback", file=sys.stderr)
        return speak_with_synthetic(text, output_audio, output_srt)


async def main():
    if len(sys.argv) < 3:
        print("Usage: python3 voice.py 'text to speak' output_prefix [--lang lang-code]", file=sys.stderr)
        sys.exit(1)

    text = sys.argv[1]
    output_prefix = sys.argv[2]
    lang = "en-US"
    for i in range(3, len(sys.argv)):
        if sys.argv[i] == "--lang" and i + 1 < len(sys.argv):
            lang = sys.argv[i + 1]
            break

    output_audio = f"{output_prefix}.mp3"
    output_srt = f"{output_prefix}.srt"

    # Try ElevenLabs first if API key is available
    api_key = os.environ.get("ELEVENLABS_API_KEY", "")
    if api_key and api_key != "your_key_here":
        print(f"Checking ElevenLabs API key...")
        try:
            # Test key validity
            response = requests.get(
                "https://api.elevenlabs.io/v1/user",
                headers={"xi-api-key": api_key},
                timeout=10
            )
            if response.status_code == 200:
                print("ElevenLabs API key valid, using ElevenLabs TTS...")
                voice_id = os.environ.get("ELEVENLABS_VOICE_ID")
                if await speak_with_elevenlabs(text, output_audio, output_srt, voice_id):
                    print(f"Generated: {output_audio}")
                    print(f"Generated: {output_srt}")
                    return
                else:
                    print("ElevenLabs generation failed, falling back to edge-tts")
            else:
                print(f"ElevenLabs API key invalid: {response.status_code}")
        except Exception as e:
            print(f"ElevenLabs API check error: {e}")

    # Fall back to edge-tts
    print("Using edge-tts (free fallback)...")
    if await speak_with_edge_tts(text, output_audio, output_srt, lang):
        print(f"Generated: {output_audio}")
        print(f"Generated: {output_srt}")
    else:
        print("Failed to generate voice", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())