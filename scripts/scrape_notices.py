"""Optional C-DAC ACTS notice fetcher; off by default, never needed by the app."""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

SOURCE_URL = "https://cdac.in/index.aspx?id=acts"
USER_AGENT = "ccatprep-notice-reader/0.1 (personal study tool; single page, 2s rate limit)"
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "content" / "research" / "notices.json"
TIMEOUT_SECONDS = 15
RATE_LIMIT_SECONDS = 2
MAX_PAGES = 1
KEYWORDS = ("c-cat", "ccat", "admission", "registration", "counselling", "pg certificate", "pg diploma", "batch")


class NoticeParser(HTMLParser):
    """Collects anchor text and href pairs."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            title = " ".join("".join(self._text).split())
            if title:
                self.links.append((title, self._href))
            self._href = None


def robots_allows(url: str) -> bool:
    parts = urllib.parse.urlsplit(url)
    parser = urllib.robotparser.RobotFileParser()
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    try:
        request = urllib.request.Request(robots_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            parser.parse(response.read().decode("utf-8", "replace").splitlines())
    except (urllib.error.URLError, TimeoutError, OSError):
        return True  # no readable robots.txt means no stated restriction
    return parser.can_fetch(USER_AGENT, url)


def extract_items(html: str) -> list[dict]:
    parser = NoticeParser()
    parser.feed(html)
    items, seen = [], set()
    for title, href in parser.links:
        if len(title) < 25 or not any(k in title.lower() for k in KEYWORDS):
            continue
        url = urllib.parse.urljoin(SOURCE_URL, href)
        if (title, url) in seen:
            continue
        seen.add((title, url))
        items.append({"title": title, "url": url, "date": None})
    return items


def write_output(items: list[dict], note: str | None) -> None:
    payload = {"fetched_on": date.today().isoformat(), "source_url": SOURCE_URL, "items": items}
    if note:
        payload["note"] = note
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run() -> int:
    if not robots_allows(SOURCE_URL):
        write_output([], "robots.txt disallows fetching this page; nothing fetched")
        print("robots.txt disallows the page; wrote empty notices.json")
        return 0
    time.sleep(RATE_LIMIT_SECONDS)
    try:
        request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            html = response.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        write_output([], f"fetch failed: {error}")
        print(f"fetch failed ({error}); wrote empty notices.json")
        return 0
    items = extract_items(html)
    write_output(items, None if items else "page fetched but no notice links matched")
    print(f"wrote {len(items)} notice(s) to {OUTPUT_PATH}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch C-DAC ACTS notices into content/research/notices.json (off by default).")
    parser.add_argument("--run", action="store_true", help="actually fetch (one page, robots.txt honoured, 2s rate limit)")
    parser.add_argument("--offline", action="store_true", help="print what would happen, no network I/O")
    args = parser.parse_args()
    if args.offline or not args.run:
        print(f"[dry run] would fetch {MAX_PAGES} page: {SOURCE_URL}")
        print(f"[dry run] user-agent: {USER_AGENT}")
        print(f"[dry run] checks robots.txt, waits {RATE_LIMIT_SECONDS}s, timeout {TIMEOUT_SECONDS}s")
        print(f"[dry run] would write: {OUTPUT_PATH}")
        if not args.offline:
            print("pass --run to fetch for real")
        return 0
    return run()


if __name__ == "__main__":
    sys.exit(main())
