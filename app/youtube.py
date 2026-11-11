# youtube.py
# Job of this file: turn a YouTube link into a summary and searchable chunks.
#
#   1. check the link and the video (public? how long?)
#   2. ask Gemini to watch the video and write a timestamped transcript
#   3. ask Gemini for the summary, from that transcript (text only, so it is quick and cheap)
#   4. cut the transcript into chunks located by timestamp
#
# Gemini reads the video straight from its YouTube address, so nothing is
# downloaded here and no transcript library is needed.

import logging
import re
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
from google.genai import types
from langfuse import observe

from app.chunker import chunk_transcript
from app.config import MAX_VIDEO_SECONDS
from app.errors import IngestError
from app.ingest import Ingested, with_summary_chunk
from app.locations import time_label
from app.summarizer import clean_summary, generate, summarize_text

logger = logging.getLogger(__name__)

_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_TRANSCRIPT_LINE = re.compile(r"^\[(\d{1,2}):(\d{2})(?::(\d{2}))?\]\s*(.*)$")
_LENGTH = re.compile(r'"lengthSeconds":"(\d+)"')

# Looks like a browser, because YouTube serves a consent page to unknown clients.
_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

NOT_A_VIDEO = "That is not a YouTube video link. Paste a youtube.com/watch, youtu.be or Shorts link."
PRIVATE_VIDEO = "This video is private, removed or restricted. Use a public or unlisted link."
TOO_LONG = "This video is longer than 60 minutes. Choose a shorter one."

TRANSCRIPT_PROMPT = """Write a timestamped transcript of this video.

Rules:
- One line for every 10 to 20 seconds of speech, in exactly this format: [MM:SS] text
- After the first hour use [H:MM:SS].
- Write what is said, in the language that is spoken. Do not summarise and do not comment.
- If there is little or no speech, describe what is shown and any text on screen instead.
- Output the transcript lines and nothing else."""


def parse_video_id(url: str) -> str | None:
    """Finds the 11 character video id in a watch, youtu.be, Shorts or embed link."""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    try:
        parts = urlparse(url)
    except ValueError:
        return None
    host = (parts.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    segments = [s for s in parts.path.split("/") if s]

    candidate = None
    if host == "youtu.be":
        candidate = segments[0] if segments else None
    elif host in ("youtube.com", "music.youtube.com", "youtube-nocookie.com"):
        if parts.path.rstrip("/") == "/watch":
            candidate = (parse_qs(parts.query).get("v") or [None])[0]
        elif len(segments) >= 2 and segments[0] in ("shorts", "embed", "live"):
            candidate = segments[1]
    if candidate and _VIDEO_ID.fullmatch(candidate):
        return candidate
    return None


def canonical_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def fetch_video_info(video_id: str) -> dict[str, Any]:
    """
    Asks YouTube for the title, channel and length, before spending any Gemini
    quota. A private or removed video fails here with a clear message.
    Everything except "private or removed" is best effort: if YouTube cannot be
    reached we carry on and let Gemini try.
    """
    url = canonical_url(video_id)
    info: dict[str, Any] = {"title": None, "channel": None, "duration_seconds": None}

    try:
        res = httpx.get(
            "https://www.youtube.com/oembed",
            params={"url": url, "format": "json"},
            timeout=10,
            follow_redirects=True,
        )
    except httpx.HTTPError:
        return info
    if res.status_code in (401, 403, 404):
        raise IngestError(PRIVATE_VIDEO)
    if res.status_code == 200:
        try:
            data = res.json()
            info["title"] = data.get("title")
            info["channel"] = data.get("author_name")
        except ValueError:
            pass

    # The watch page includes the length. Scraping it is fragile, so a failure just
    # means the length check happens later, on the transcript.
    try:
        page = httpx.get(
            url, headers=_BROWSER_HEADERS, cookies={"CONSENT": "YES+1"},
            timeout=10, follow_redirects=True,
        )
        match = _LENGTH.search(page.text)
        if match and int(match.group(1)) > 0:
            info["duration_seconds"] = int(match.group(1))
    except httpx.HTTPError:
        pass
    return info


def parse_transcript(text: str) -> list[tuple[int, str]]:
    """
    "[01:05] hello there" lines -> [(65, "hello there"), ...]
    A line without a timestamp is treated as the continuation of the line before it.
    """
    lines: list[tuple[int, str]] = []
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        match = _TRANSCRIPT_LINE.match(raw)
        if match:
            first, second, third, spoken = match.groups()
            if third is None:
                seconds = int(first) * 60 + int(second)
            else:
                seconds = int(first) * 3600 + int(second) * 60 + int(third)
            if spoken:
                lines.append((seconds, spoken))
        elif lines:
            seconds, previous = lines[-1]
            lines[-1] = (seconds, f"{previous} {raw}")
    return lines


@observe(name="ingest-youtube", capture_input=False, capture_output=False)
def ingest_youtube(url: str, language: str = "auto") -> Ingested:
    video_id = parse_video_id(url)
    if not video_id:
        raise IngestError(NOT_A_VIDEO, 400)
    video_url = canonical_url(video_id)

    info = fetch_video_info(video_id)
    duration = info["duration_seconds"]
    if duration is not None and duration > MAX_VIDEO_SECONDS:
        raise IngestError(TOO_LONG)

    # Step 1: Gemini watches the video. Low resolution keeps a long video inside
    # the model's input limit, and speech is what we need, not picture detail.
    # end_offset is a safety net: even if the length check above was skipped,
    # nothing past 60 minutes is processed.
    video = types.Part(
        file_data=types.FileData(file_uri=video_url),
        video_metadata=types.VideoMetadata(end_offset=f"{MAX_VIDEO_SECONDS}s"),
    )
    transcript_text = generate(
        types.Content(parts=[video, types.Part(text=TRANSCRIPT_PROMPT)]),
        types.GenerateContentConfig(media_resolution=types.MediaResolution.MEDIA_RESOLUTION_LOW),
        bad_request_message=(
            "Gemini could not open this video. Check that it is public or unlisted, "
            "then try again."
        ),
        attempts=1,   # a failed video call may already have used quota, do not repeat it
    )
    lines = parse_transcript(transcript_text)
    if not lines:
        raise IngestError(
            "No speech or text could be read from this video. Try a video with spoken audio."
        )

    last = lines[-1][0]
    if duration is None and last > MAX_VIDEO_SECONDS:
        raise IngestError(TOO_LONG)
    length = duration if duration is not None else last

    # Step 2: the summary, written from the transcript text.
    transcript_for_summary = "\n".join(f"[{time_label(s)}] {t}" for s, t in lines)
    raw = summarize_text("youtube", transcript_for_summary, info["title"], language=language)

    channel = info["channel"]
    meta = " · ".join(p for p in (channel, time_label(length)) if p)
    summary = clean_summary(
        raw, source="youtube", title=info["title"], meta=meta, max_seconds=length + 30,
        language=language,
    )
    if info["title"]:
        summary["title"] = info["title"]   # YouTube's own title beats a rewritten one

    return with_summary_chunk(summary, chunk_transcript(lines), video_url)
