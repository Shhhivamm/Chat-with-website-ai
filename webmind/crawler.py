"""Bounded breadth-first discovery of public HTML pages."""
from collections import deque
from time import monotonic, sleep
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup
from langchain_core.documents import Document

AGENT = "WebMindAI"
BINARY = (".pdf", ".zip", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".mp4", ".mp3",
          ".doc", ".docx", ".xlsx", ".css", ".js", ".webp", ".xml", ".rss")


class CrawlError(Exception):
    pass


def normalize(base, href):
    try:
        parts = urlsplit(urljoin(base, href))
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
            return None
        if parts.path.lower().endswith(BINARY) or any(c.isspace() for c in parts.netloc):
            return None
        return parts._replace(fragment="", netloc=parts.netloc.lower(), path=parts.path or "/").geturl()
    except ValueError:
        return None


def read_body(response):
    data = bytearray()
    for chunk in response.iter_content(65536):
        data.extend(chunk)
        if len(data) > 3_000_000:
            raise ValueError("Page too large")
    return bytes(data)


def extract_page(url, soup):
    content = soup.find("main") or soup.find("article") or soup
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    return Document(page_content=content.get_text("\n", strip=True),
                    metadata={"source": url, "title": title})


def crawl(seed, limit=5, depth=2, progress=None):
    seed = normalize(seed, "")
    if not seed:
        raise CrawlError("Enter a public HTML page URL.")
    origin = urlsplit(seed)[:2]
    queue = deque([(seed, 0)])
    seen = {seed}
    pages = {}
    skipped = 0
    with requests.Session() as client:
        client.headers["User-Agent"] = AGENT + "/1.0"
        rules = RobotFileParser()
        try:
            with client.get(urljoin(seed, "/robots.txt"), timeout=10, stream=True,
                            allow_redirects=False) as response:
                if response.status_code in (404, 410):
                    rules.parse([])
                elif response.status_code == 200:
                    rules.parse(read_body(response).decode("utf8", "replace").splitlines())
                else:
                    raise CrawlError("Could not verify crawling permissions. Try single-page mode.")
        except (requests.RequestException, ValueError) as exc:
            raise CrawlError("Could not read robots.txt. Try single-page mode.") from exc

        delay = max(0.5, rules.crawl_delay(AGENT) or 0)
        last = 0
        attempts = 0
        while queue and len(pages) < limit and attempts < limit * 3:
            url, level = queue.popleft()
            attempts += 1
            if not rules.can_fetch(AGENT, url):
                skipped += 1
                continue
            if progress:
                progress(f"Reading page {len(pages) + 1} of up to {limit}…")
            sleep(max(0, last + delay - monotonic()))
            last = monotonic()
            try:
                with client.get(url, timeout=12, stream=True, allow_redirects=False) as response:
                    if response.status_code == 429:
                        skipped += 1
                        break
                    if response.is_redirect:
                        target = normalize(url, response.headers["Location"])
                        if target and urlsplit(target)[:2] == origin and target not in seen:
                            seen.add(target)
                            queue.appendleft((target, level))
                        else:
                            skipped += 1
                        continue
                    response.raise_for_status()
                    if "html" not in response.headers.get("Content-Type", "").lower():
                        skipped += 1
                        continue
                    soup = BeautifulSoup(read_body(response), "html.parser")
            except (requests.RequestException, ValueError):
                skipped += 1
                continue
            page = extract_page(url, soup)
            if page.page_content:
                pages[url] = page
            else:
                skipped += 1
            if level < depth:
                for link in soup.select("a[href]"):
                    if len(seen) >= limit * 5:
                        break
                    if "nofollow" in link.get("rel", []):
                        continue
                    target = normalize(url, link["href"])
                    if target and urlsplit(target)[:2] == origin and target not in seen:
                        seen.add(target)
                        queue.append((target, level + 1))
    if not pages:
        raise CrawlError("No accessible HTML pages found. Check the URL and crawling permissions.")
    return pages, skipped
