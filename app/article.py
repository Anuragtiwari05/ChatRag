# article.py
# Job of this file: turn an article link into a summary and searchable chunks.
#
#   1. download the page (only public web addresses, with a size limit)
#   2. trafilatura pulls out the clean article text
#   3. split the text into numbered sections, which are the citation locations
#   4. Gemini writes the summary
#
# Because the server downloads whatever address a visitor types, fetch_html
# refuses addresses that point inside our own network (localhost, 10.x.x.x ...).

import ipaddress
import logging
import re
import socket
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from langfuse import observe

from app.chunker import chunk_sections
from app.config import (
    FETCH_TIMEOUT_SECONDS,
    MAX_ARTICLE_CHARS,
    MAX_PAGE_BYTES,
    SUMMARY_INPUT_CHARS,
)
from app.errors import IngestError
from app.ingest import Ingested, with_summary_chunk
from app.summarizer import clean_summary, summarize_text

logger = logging.getLogger(__name__)

UNREADABLE = (
    "This article could not be read. The page may need a login, sit behind a paywall, "
    "or not be an article. Try another link."
)
BAD_LINK = "That is not a valid web address. Paste a full link that starts with https://."

MAX_REDIRECTS = 5
MIN_ARTICLE_CHARS = 300        # less than this is a menu or an error page, not an article
MIN_SECTION_WORDS = 40         # shorter sections are merged into their neighbour
MAX_SECTIONS = 30
BLOCK_WORDS = 350              # size of a section when the article has no headings
WORDS_PER_MINUTE = 220

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}

_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")


# ---------- Downloading ----------

def check_public_url(url: str) -> None:
    """Raises IngestError unless the address is a normal public web address."""
    try:
        parts = urlparse(url)
        port = parts.port
    except ValueError:
        raise IngestError(BAD_LINK, 400)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise IngestError(BAD_LINK, 400)
    if port not in (None, 80, 443):
        raise IngestError(BAD_LINK, 400)
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(parts.hostname, port or 443)}
    except socket.gaierror:
        raise IngestError("That website could not be found. Check the link and try again.", 400)
    for address in addresses:
        ip = ipaddress.ip_address(address.split("%")[0])
        if not ip.is_global:   # private, loopback, link-local, reserved ...
            raise IngestError(BAD_LINK, 400)


def fetch_html(url: str) -> bytes:
    """Downloads a page, following redirects by hand so every hop is checked."""
    current = url
    try:
        with httpx.Client(
            headers=_BROWSER_HEADERS, timeout=FETCH_TIMEOUT_SECONDS, follow_redirects=False
        ) as http:
            for _ in range(MAX_REDIRECTS + 1):
                check_public_url(current)
                with http.stream("GET", current) as res:
                    if res.is_redirect and res.headers.get("location"):
                        current = urljoin(current, res.headers["location"])
                        continue
                    if res.status_code in (401, 402, 403):
                        raise IngestError(
                            "This site blocks automated readers or needs a login. Try another article."
                        )
                    if res.status_code >= 400:
                        raise IngestError(
                            f"The page returned an error ({res.status_code}). "
                            "Check the link and try again."
                        )
                    kind = res.headers.get("content-type", "").lower()
                    if kind and "html" not in kind and "text/plain" not in kind:
                        raise IngestError(
                            "That link is not a web page. Paste the link to an article."
                        )
                    body = bytearray()
                    for block in res.iter_bytes():
                        body.extend(block)
                        if len(body) > MAX_PAGE_BYTES:
                            raise IngestError("That page is too large to read.")
                    return bytes(body)
    except httpx.TimeoutException:
        raise IngestError("The site took too long to respond. Try again in a moment.", 504)
    except httpx.HTTPError:
        raise IngestError("That site could not be reached. Check the link and try again.", 502)
    raise IngestError("That link redirects too many times. Try the final address.")


# ---------- Cleaning and splitting ----------

def _plain(line: str) -> str:
    """Strips Markdown marks from one line, so embeddings and prompts see plain text."""
    line = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", line)   # [text](url) -> text
    line = re.sub(r"\*{1,3}|`|__", "", line)                 # bold, italics, code
    line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", line)     # list bullets
    return line.strip()


def _words(text: str) -> int:
    return len(text.split())


def split_sections(markdown: str) -> list[dict[str, Any]]:
    """
    Cuts article Markdown into numbered sections: [{"number", "heading", "text"}].

    Uses the article's own headings. Tiny sections are merged into a neighbour.
    An article with no headings (or an absurd number of them) is cut into blocks of
    about 350 words instead, with heading None, and Gemini names those later.
    """
    drafts: list[dict[str, Any]] = [{"heading": None, "paras": []}]
    for line in markdown.splitlines():
        heading = _HEADING.match(line)
        if heading:
            drafts.append({"heading": _plain(heading.group(1)), "paras": []})
        elif line.strip():
            drafts[-1]["paras"].append(_plain(line))

    all_paragraphs = [p for d in drafts for p in d["paras"] if p]

    sections: list[dict[str, Any]] = []
    for draft in drafts:
        text = "\n".join(draft["paras"]).strip()
        if not text:
            continue   # a heading with nothing under it, usually the article title
        if sections and _words(text) < MIN_SECTION_WORDS:
            lead = f"{draft['heading']}. " if draft["heading"] else ""
            sections[-1]["text"] += f"\n{lead}{text}"
        else:
            sections.append({"heading": draft["heading"], "text": text})
    # A short first section had nothing before it to merge into: join it to the next.
    if len(sections) > 1 and _words(sections[0]["text"]) < MIN_SECTION_WORDS:
        first = sections.pop(0)
        lead = f"{first['heading']}. " if first["heading"] else ""
        sections[0]["text"] = f"{lead}{first['text']}\n{sections[0]['text']}"

    if len(sections) < 2 or len(sections) > MAX_SECTIONS:
        sections = _blocks(all_paragraphs)

    for number, section in enumerate(sections, start=1):
        section["number"] = number
    return sections


def _blocks(paragraphs: list[str]) -> list[dict[str, Any]]:
    """Groups paragraphs into sections of about BLOCK_WORDS words, without headings."""
    blocks: list[dict[str, Any]] = []
    current: list[str] = []
    count = 0
    for para in paragraphs:
        current.append(para)
        count += _words(para)
        if count >= BLOCK_WORDS:
            blocks.append({"heading": None, "text": "\n".join(current)})
            current, count = [], 0
    if current:
        if blocks and count < MIN_SECTION_WORDS:
            blocks[-1]["text"] += "\n" + "\n".join(current)
        else:
            blocks.append({"heading": None, "text": "\n".join(current)})
    return blocks


def sections_for_prompt(sections: list[dict[str, Any]]) -> str:
    """Numbered sections as one text for Gemini, shortened to fit the input budget."""
    total = sum(len(s["text"]) for s in sections)
    keep = min(1.0, SUMMARY_INPUT_CHARS / total) if total else 1.0
    parts = []
    for s in sections:
        heading = s["heading"] or "(no heading)"
        parts.append(f"[Section {s['number']}: {heading}]\n{s['text'][:int(len(s['text']) * keep)]}")
    return "\n\n".join(parts)


# ---------- The whole job ----------

def read_article(html: bytes, url: str) -> tuple[str, str | None, str | None]:
    """Returns (markdown text, title, site name). Raises IngestError if no article is found."""
    import trafilatura   # imported here: it is heavy, and only article requests need it

    text = trafilatura.extract(
        html,
        url=url,
        output_format="markdown",
        include_comments=False,
        include_tables=False,
        favor_precision=True,
    )
    if not text or len(text) < MIN_ARTICLE_CHARS:
        raise IngestError(UNREADABLE)
    meta = trafilatura.extract_metadata(html, default_url=url)
    title = getattr(meta, "title", None)
    site = getattr(meta, "sitename", None)
    return text[:MAX_ARTICLE_CHARS], title, site


@observe(name="ingest-article", capture_input=False, capture_output=False)
def ingest_article(url: str, language: str = "auto") -> Ingested:
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    check_public_url(url)
    return build_article(fetch_html(url), url, language)


def build_article(html: bytes, url: str, language: str = "auto") -> Ingested:
    """
    Everything after the download: extract the text, split it into sections, summarize,
    chunk. Separate from ingest_article so the evaluation can run the exact same steps on a
    saved copy of a page, which does not change from one run to the next.
    """
    markdown, page_title, site = read_article(html, url)
    sections = split_sections(markdown)
    if not sections:
        raise IngestError(UNREADABLE)

    words = sum(_words(s["text"]) for s in sections)
    minutes = max(1, round(words / WORDS_PER_MINUTE))
    host = (urlparse(url).hostname or "").removeprefix("www.")
    meta = " · ".join([site or host, f"{minutes} min read"])

    raw = summarize_text(
        "article", sections_for_prompt(sections), page_title, section_count=len(sections),
        language=language,
    )
    summary = clean_summary(
        raw,
        source="article",
        language=language,
        title=page_title,
        meta=meta,
        headings=[s["heading"] for s in sections],
    )
    return with_summary_chunk(summary, chunk_sections(sections), url)
