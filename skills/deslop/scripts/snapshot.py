"""Save a local copy of a website: pages, same-origin CSS and JS, and meta.json.

Crawls breadth-first over same-origin links with plain GET requests, never follows a
redirect to another origin, and saves at most max_pages pages plus the stylesheets and
scripts they link on the same origin. slop_scan.py uses it for web-address targets, and
the skill uses it to save a site that only exists at a web address before a rebuild.
It saves no pictures, fonts or other downloads.
Usage: python3 snapshot.py <url> <out_dir> [--max-pages 5]
Exit 0 when the site was saved, 1 when it could not be, 2 when <out_dir> already holds files.
"""
import argparse
import json
import sys
from collections import deque
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urldefrag, urljoin, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

HERE = str(Path(__file__).resolve().parent)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from stage_base import forgiving_console  # noqa: E402

USER_AGENT = "deslop-research"
TIMEOUT = 15
MIN_VISIBLE_CHARS = 200
SKIP_TEXT_TAGS = {"script", "style", "noscript", "template", "head", "title"}


class PageParser(HTMLParser):
    """Collects links, linked assets, body text and whether a password field exists."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.assets = []
        self.body_text = []
        self.has_password_field = False
        self._in_body = False
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "body":
            self._in_body = True
        if tag in SKIP_TEXT_TAGS and tag != "head":
            self._skip += 1
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag == "link" and a.get("href") and "stylesheet" in (a.get("rel") or "").lower():
            self.assets.append(a["href"])
        elif tag == "script" and a.get("src"):
            self.assets.append(a["src"])
        elif tag == "input" and (a.get("type") or "").lower() == "password":
            self.has_password_field = True

    def handle_endtag(self, tag):
        if tag in SKIP_TEXT_TAGS and tag != "head" and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in_body and not self._skip:
            self.body_text.append(data)

    def visible_text(self) -> str:
        return " ".join("".join(self.body_text).split())


class SameOriginRedirects(HTTPRedirectHandler):
    """Refuse redirects that leave the origin, so nothing off-site is ever requested."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if origin_of(newurl) != origin_of(req.full_url):
            raise URLError("redirect to another origin: %s" % newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str):
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with build_opener(SameOriginRedirects).open(req, timeout=TIMEOUT) as resp:
        return resp.read(), resp.geturl()


def origin_of(url: str):
    u = urlparse(url)
    port = u.port or {"http": 80, "https": 443}.get(u.scheme)
    return (u.scheme, (u.hostname or "").lower(), port)


def local_path(url: str, is_page: bool) -> str:
    path = unquote(urlparse(url).path)
    parts = [p for p in path.split("/") if p and p not in (".", "..")]
    if is_page:
        if path.endswith("/") or not parts or "." not in parts[-1]:
            parts.append("index.html")
    elif not parts:
        parts = ["index.html"]
    return "/".join(parts)


def save(out: Path, rel: str, data: bytes) -> None:
    target = out / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def snapshot(url: str, out: Path, max_pages: int = 5) -> dict:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    origin = origin_of(url)
    meta = {"url": url, "status": "ok", "files": [], "needs_browser": False}
    start = urldefrag(url)[0]
    seen = {local_path(start, True)}
    queue = deque([start])
    pages = 0
    assets_done = set()

    while queue and pages < max_pages:
        page_url = queue.popleft()
        first = pages == 0
        try:
            body, final_url = fetch(page_url)
        except HTTPError as e:
            e.close()
            if first:
                meta["status"] = "http %d" % e.code
                break
            continue
        except (URLError, OSError, ValueError, HTTPException) as e:
            if first:
                meta["status"] = "error: %s" % getattr(e, "reason", e)
                break
            continue
        if origin_of(final_url) != origin:
            if first:
                meta["status"] = "redirected off-site"
                break
            continue
        page_url = final_url
        pages += 1
        text = body.decode("utf-8", errors="replace")
        parser = PageParser()
        parser.feed(text)
        rel = local_path(page_url, True)
        save(out, rel, body)
        if rel not in meta["files"]:
            meta["files"].append(rel)
        if first:
            meta["needs_browser"] = len(parser.visible_text()) < MIN_VISIBLE_CHARS
            if parser.has_password_field:
                meta["status"] = "password page"
        for href in parser.assets:
            asset = urldefrag(urljoin(page_url, href))[0]
            if origin_of(asset) != origin or asset in assets_done:
                continue
            if urlparse(asset).scheme not in ("http", "https"):
                continue
            assets_done.add(asset)
            try:
                data, asset_final = fetch(asset)
            except (HTTPError, URLError, OSError, ValueError, HTTPException):
                continue
            if origin_of(asset_final) != origin:
                continue
            arel = local_path(asset, False)
            if arel not in meta["files"]:
                save(out, arel, data)
                meta["files"].append(arel)
        for href in parser.links:
            link = urldefrag(urljoin(page_url, href))[0]
            parsed = urlparse(link)
            if parsed.scheme not in ("http", "https") or origin_of(link) != origin:
                continue
            last = parsed.path.rsplit("/", 1)[-1]
            if "." in last and not last.lower().endswith((".html", ".htm")):
                continue
            key = local_path(link, True)
            if key not in seen:
                seen.add(key)
                queue.append(link)

    (out / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def main(argv=None) -> int:
    forgiving_console()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("url")
    ap.add_argument("out_dir")
    ap.add_argument("--max-pages", type=int, default=5)
    args = ap.parse_args(argv)
    out = Path(args.out_dir)
    if out.exists() and (not out.is_dir() or any(p.name != ".DS_Store" for p in out.iterdir())):
        print("snapshot.py: %s already holds files, and saving the site there could overwrite them. "
              "Nothing was saved. Give a new folder." % out, file=sys.stderr)
        return 2
    meta = snapshot(args.url, Path(args.out_dir), args.max_pages)
    print(json.dumps(meta))
    return 0 if meta["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
