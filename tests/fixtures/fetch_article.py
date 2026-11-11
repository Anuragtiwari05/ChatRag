# tests/fixtures/fetch_article.py
# Saves a copy of the article used by the evaluation, so every run reads exactly the same page.
# Run it once from the project root:   python tests/fixtures/fetch_article.py
#
# Wikipedia asks scripts to identify themselves, which the app's own downloader does not do,
# so this uses its own request. The saved HTML is then read by the app's real extraction code.

import httpx

URL = "https://en.wikipedia.org/wiki/Chandrayaan-3"
OUT = "tests/fixtures/article.html"

res = httpx.get(
    URL,
    headers={"User-Agent": "ChatRag-evaluation/1.0 (https://github.com/Anuragtiwari05/ChatRag; saves one page for a test fixture)"},
    follow_redirects=True,
    timeout=30,
)
res.raise_for_status()
open(OUT, "wb").write(res.content)
print(f"saved {len(res.content):,} bytes to {OUT}")
