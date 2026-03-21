#!/usr/bin/env python3
import argparse
import re
import subprocess
import sys
from textwrap import shorten

try:
    from youtube_transcript_api import YouTubeTranscriptApi
    from youtube_transcript_api._errors import (
        NoTranscriptFound,
        TranscriptsDisabled,
        VideoUnavailable,
    )
except Exception:
    print("Missing dependency: youtube-transcript-api\nInstall: python3 -m pip install --user youtube-transcript-api", file=sys.stderr)
    sys.exit(2)


def extract_video_id(url_or_id: str) -> str:
    s = url_or_id.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", s):
        return s

    patterns = [
        r"v=([A-Za-z0-9_-]{11})",
        r"youtu\.be/([A-Za-z0-9_-]{11})",
        r"shorts/([A-Za-z0-9_-]{11})",
        r"embed/([A-Za-z0-9_-]{11})",
    ]
    for p in patterns:
        m = re.search(p, s)
        if m:
            return m.group(1)

    raise ValueError("Could not parse YouTube video id")


def fetch_transcript(video_id: str, preferred_langs: list[str]) -> str:
    ytt = YouTubeTranscriptApi()
    # Try preferred languages first
    try:
        t = ytt.fetch(video_id, languages=preferred_langs)
        return " ".join(chunk.text.strip() for chunk in t if chunk.text.strip())
    except Exception:
        pass

    # Fallback: list available and pick first transcript/translated
    transcript_list = ytt.list(video_id)
    for tr in transcript_list:
        try:
            fetched = tr.fetch()
            text = " ".join(chunk.text.strip() for chunk in fetched if chunk.text.strip())
            if text:
                return text
        except Exception:
            continue

    raise NoTranscriptFound(video_id, preferred_langs, None)


from typing import Optional

def run_gemini_summary(transcript_text: str, video_id: str, model: Optional[str] = None) -> str:
    prompt = f"""
Ты — аккуратный саммаризатор YouTube-видео.

Задача:
1) Дай короткий обзор видео (1-2 предложения).
2) Дай 7-10 ключевых тезисов/подтем (нумерованным списком).
3) Дай вердикт: "Смотреть/Не смотреть/Смотреть выборочно" и почему (1-2 предложения).

Требования:
- Пиши по-русски.
- Без воды и общих фраз.
- Не выдумывай факты, которых нет в тексте.
- Если контент рекламный/поверхностный — прямо укажи.

Видео ID: {video_id}

Транскрипт:
{transcript_text}
""".strip()

    cmd = ["gemini"]
    if model:
        cmd += ["--model", model]
    cmd.append(prompt)

    p = subprocess.run(cmd, text=True, capture_output=True)
    if p.returncode != 0:
        err = p.stderr.strip() or p.stdout.strip() or "Unknown gemini error"
        raise RuntimeError(err)

    return p.stdout.strip()


def main():
    ap = argparse.ArgumentParser(description="YouTube summarizer: 7-10 тезисов + вердикт")
    ap.add_argument("url", help="YouTube URL or video id")
    ap.add_argument("--langs", default="ru,en,uk,pl", help="Preferred transcript languages, comma-separated")
    ap.add_argument("--model", default=None, help="Gemini model name (optional)")
    ap.add_argument("--max-chars", type=int, default=120000, help="Max transcript chars sent to model")
    args = ap.parse_args()

    try:
        vid = extract_video_id(args.url)
    except Exception as e:
        print(f"❌ Bad URL/ID: {e}", file=sys.stderr)
        sys.exit(1)

    langs = [x.strip() for x in args.langs.split(",") if x.strip()]

    try:
        transcript = fetch_transcript(vid, langs)
    except (TranscriptsDisabled, NoTranscriptFound, VideoUnavailable) as e:
        print(f"❌ Could not fetch transcript: {e}", file=sys.stderr)
        print("Tip: this video may have no captions/transcript.", file=sys.stderr)
        sys.exit(3)
    except Exception as e:
        print(f"❌ Transcript error: {e}", file=sys.stderr)
        sys.exit(3)

    transcript = transcript.strip()
    if not transcript:
        print("❌ Empty transcript", file=sys.stderr)
        sys.exit(3)

    if len(transcript) > args.max_chars:
        transcript = transcript[: args.max_chars]

    try:
        summary = run_gemini_summary(transcript, vid, model=args.model)
    except Exception as e:
        print(f"❌ Gemini summary failed: {e}", file=sys.stderr)
        snippet = shorten(transcript, width=300, placeholder="...")
        print("\n--- Transcript snippet ---\n" + snippet, file=sys.stderr)
        sys.exit(4)

    print(summary)


if __name__ == "__main__":
    main()
