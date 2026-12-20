"""Scan a website for AI giveaways, and record an inventory of its design.

Usage:
  python3 slop_scan.py <folder-or-file-or-url> [--site-type T] [--rules PATH]
      [--locks PATH] [--out PATH] [--inventory PATH] [--max-pages 25]
      [--craft PATH] [--fail-on broken|tell]

The rules live in assets/detectors.json. Its "kinds" and "scopes" entries say exactly
what each kind of rule matches and on which text; this script implements them.
A web address is first saved to a temporary folder with snapshot.py (same-origin
pages, stylesheets and scripts), then scanned.

Without --out the audit is printed as JSON. --locks takes an intake.json and uses its
"locks": a typography finding whose matched families are all locked, or a colour
finding whose colours are all locked, stays in the findings with "locked": true and
is left out of the summary.

A local folder is read whole; --max-pages caps only the crawl of a web address. Files over
2 MB, unreadable files, and dist/ build/ out/ .next/ at the root of a folder that has src/
are listed in "skipped" with a reason, and the summary line always says what was skipped.

Exit 0 normally; 1 when --fail-on finds an unlocked finding at that tier or worse, or when
any file was skipped for a reason other than build output (it was never checked); 2 on a
usage or read error, including a target with nothing to scan.

--craft takes a craft.json. A finding whose id is in the "reworks" of a move with
"built": true gets "reworked": true and is left out of the summary, for the first two
distinct such ids in finding order. The audit lists them under "reworked". Only a
finding the reworked detail could cause on its own is excused: a tell or soft sign
whose rule fires on one hit (threshold 1). A rule that needs several hits (MO-01
fade-ups on five sections, CO-05 three stat boxes) fires only on the repeated
giveaway, which one detail never makes, so it always counts. A broken finding always
counts. craft.py verify checks the "reworks" against the library's own.
"""
from __future__ import annotations

import argparse
import bisect
import colorsys
import html
import json
import os
import re
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import snapshot as _snapshot  # noqa: E402  (the shipped crawler, same folder)
from stage_base import forgiving_console, keep_private  # noqa: E402

DEFAULT_RULES = HERE.parent / "assets" / "detectors.json"
TIERS = ("broken", "tell", "soft")
SITE_TYPES = ("personal", "business", "product", "other")
MAX_BYTES = 2 * 1024 * 1024        # larger files are skipped and listed
MAX_EVIDENCE = 5
EXCERPT_MAX = 160
SHELL_TEXT = 200                   # fewer visible characters than this: an app shell

HTML_EXT = frozenset({".html", ".htm"})
COMPONENT_EXT = frozenset({".jsx", ".tsx", ".vue", ".svelte", ".astro"})
MARKUP_EXT = frozenset({".vue", ".svelte", ".astro"})
READ_EXT = HTML_EXT | COMPONENT_EXT | frozenset({".css", ".js", ".ts"})
BUILD_DIRS = frozenset({"dist", "build", "out", ".next"})     # skipped at the root only when src/ is there
BUILD_REASON = "build output (src/ present)"
BUILD_SEGMENTS = frozenset({"_next", ".next", "dist", "build"})  # a script under these is build output
ARTICLE_SEGMENTS = frozenset({"blog", "posts", "post", "articles", "article", "news", "journal", "notes", "writing"})
VOID_TAGS = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
                       "source", "track", "wbr"})
HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
# Inline elements keep their text on the line of the block around them; every other tag ends the line.
INLINE_TAGS = frozenset({"a", "abbr", "b", "bdi", "bdo", "cite", "code", "data", "del", "dfn", "em", "font", "i",
                         "ins", "kbd", "label", "mark", "q", "s", "samp", "small", "span", "strong", "sub", "sup",
                         "time", "u", "var", "wbr"})
JS_SCRIPT_TYPES = frozenset({"", "text/javascript", "application/javascript", "application/x-javascript", "module",
                             "text/ecmascript", "application/ecmascript", "text/babel", "text/jsx"})

# Typographic characters, kept as escapes or chr() so this file stays ASCII.
RSQUO_RE = "\\u2019"
_PUNCT = ".,;:!?()[]\"'" + chr(0x2019) + chr(0x2018) + chr(0x201c) + chr(0x201d) + chr(0x2026)


class ScanError(Exception):
    """The target, the rules or the locks cannot be read."""


# ---------------------------------------------------------------- small helpers

_WS = re.compile(r"\s+")


def _collapse(s: str) -> str:
    return _WS.sub(" ", s).strip()


def _excerpt(text: str, a: int, b: int) -> str:
    """At most EXCERPT_MAX characters around text[a:b], whitespace collapsed.

    A long match (an anchored rule that fires once per piece) shows its end, where
    the deciding part is."""
    if b - a > EXCERPT_MAX:
        s = _collapse(text[max(a, b - 600):b])
        return s if len(s) <= EXCERPT_MAX else "..." + s[-(EXCERPT_MAX - 3):].lstrip()
    ls = text.rfind("\n", 0, a) + 1
    le = text.find("\n", b)
    le = len(text) if le < 0 else le
    pre = _WS.sub(" ", text[max(ls, a - 200):a]).lstrip()
    mid = _WS.sub(" ", text[a:b])
    post = _WS.sub(" ", text[b:min(le, b + 200)]).rstrip()
    room = EXCERPT_MAX - len(mid)
    if len(pre) + len(post) <= room:
        return (pre + mid + post).strip() or mid.strip()
    left = room // 2
    if len(post) < room - left:
        left = room - len(post)
    right = room - min(left, len(pre))
    if len(pre) > left:
        pre = "..." + pre[len(pre) - left + 3:] if left > 3 else ""
    if len(post) > right:
        post = post[:right - 3] + "..." if right > 3 else ""
    return (pre + mid + post).strip()[:EXCERPT_MAX]


def _end_quote(s: str, j: int, q: str) -> Tuple[int, int]:
    """s[j] is a quote; return (end of value, index after the string). Stops at a raw newline."""
    k = j + 1
    n = len(s)
    while k < n:
        c = s[k]
        if c == "\\":
            k += 2
            continue
        if c == q:
            return k, k + 1
        if c == "\n":
            return k, k
        k += 1
    return n, n


_BAL_STOP = re.compile(r"[{}()\[\]\"'`]")
_PAIRS = {"{": "}", "(": ")", "[": "]"}


def _balanced(s: str, i: int, limit: int = 60000) -> int:
    """s[i] opens a bracket; return the index just past its match (or the search limit)."""
    stack = [_PAIRS[s[i]]]
    k = i + 1
    end = min(len(s), i + limit)
    while k < end:
        m = _BAL_STOP.search(s, k, end)
        if not m:
            return end
        c, p = m.group(), m.start()
        if c in "\"'":
            k = _end_quote(s, p, c)[1]
            continue
        if c == "`":
            q = p + 1
            while q < end and s[q] != "`":
                q += 2 if s[q] == "\\" else 1
            k = q + 1
            continue
        if c in _PAIRS:
            stack.append(_PAIRS[c])
        elif c == stack[-1]:
            stack.pop()
            if not stack:
                return p + 1
        k = p + 1
    return end


_JS_ESC = re.compile(r"\\(?:u\{([0-9a-fA-F]{1,6})\}|u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|([nrtbfv])|(\r?\n)|(.))", re.S)


def _js_esc(m: "re.Match[str]") -> str:
    h = m.group(1) or m.group(2) or m.group(3)
    if h:
        try:
            return chr(int(h, 16))
        except ValueError:
            return ""
    if m.group(4):
        return " "
    if m.group(5) is not None:
        return m.group(5)
    return m.group(6)


def _js_unescape(s: str) -> str:
    return _JS_ESC.sub(_js_esc, s) if "\\" in s else s


# ---------------------------------------------------------------- files

_HEX_RUN = re.compile(r"[0-9a-f]*\d[0-9a-f]*")
_WORDLIKE = re.compile(r"(?:[A-Za-z][a-z]+(?:[A-Z][a-z]+)*|[a-z]+)\d{0,2}")


def _hash_like(part: str) -> bool:
    """A content hash a bundler adds (4f9c2a1b, BQFQsKi6, C0cfqFxg), not a word (heroSection1, animations2)."""
    if len(part) < 8 or not re.fullmatch(r"[A-Za-z0-9_]+", part):
        return False
    if _HEX_RUN.fullmatch(part):
        return True
    if _WORDLIKE.fullmatch(part):
        return False
    return any(c.isdigit() for c in part) or sum(c.isupper() for c in part) >= 2


def _hashed_name(stem: str) -> bool:
    """name.[hash] or name-[hash]: a hash after a separator, never the first part of the name."""
    return any(_hash_like(part) for part in re.split(r"[.-]", stem)[1:])


_JSX_HINT = re.compile(r"(?:\breturn\b|=>|[(,?:])\s*<(?:[A-Za-z][\w.]*(?:\s[^<>]*)?/?>|>)")
_NEWLINE = re.compile("\n")


class SourceFile:
    """One file of the site, read as text, with what kind of file it is."""

    def __init__(self, rel: str, text: str):
        self.rel = rel
        self.text = text
        name = rel.rsplit("/", 1)[-1].lower()
        stem, ext = os.path.splitext(name)
        self.ext = ext
        self.is_config = name.startswith("tailwind.config.")
        self.is_css = ext == ".css"
        self.is_html = ext in HTML_EXT
        script = ext in (".js", ".ts", ".mjs", ".cjs") and not self.is_config
        lines = text.count("\n") + 1
        in_build = any(seg in BUILD_SEGMENTS for seg in rel.lower().split("/")[:-1])
        self.is_bundle = script and (".min." in name or _hashed_name(stem) or in_build or len(text) / lines > 1000)
        self.is_component = ext in COMPONENT_EXT or (
            ext == ".js" and not self.is_bundle and not self.is_config
            and bool(_JSX_HINT.search(text)) and ("</" in text or "/>" in text))
        self.is_page = self.is_html or self.is_component
        self.is_module = script and not self.is_bundle and not self.is_component
        self.is_script = script or self.is_component or self.is_config
        self._nl: Optional[List[int]] = None

    def line_at(self, offset: int) -> int:
        if self._nl is None:
            self._nl = [m.start() for m in _NEWLINE.finditer(self.text)]
        return bisect.bisect_left(self._nl, offset) + 1


class Piece:
    """A run of text a rule is matched against, mapped back to lines of its file."""

    __slots__ = ("src", "text", "base", "marks", "offs")

    def __init__(self, src: SourceFile, text: str, base: int = 0,
                 marks: Optional[List[Tuple[int, int]]] = None):
        self.src = src
        self.text = text
        self.base = base
        self.marks = marks
        self.offs = [m[0] for m in marks] if marks else None

    def line_at(self, offset: int) -> int:
        if self.marks is None:
            return self.src.line_at(self.base + offset)
        if not self.marks:
            return 1
        i = bisect.bisect_right(self.offs, offset) - 1
        return self.marks[max(i, 0)][1]


def _page_order(rel: str) -> Tuple[int, int, str]:
    parts = rel.split("/")
    return (len(parts), 0 if parts[-1].lower().startswith("index.") else 1, rel)


def _collect(root: Path, only: Optional[Path]) -> Tuple[List[SourceFile], List[dict]]:
    """Every page, stylesheet and script under root (or the one file only), and what was not read and why.

    A local folder is read whole. node_modules and dot-folders are never site content. dist/, build/,
    out/ and .next/ at the root are skipped only when the root has src/ (the source is there), and each
    is listed in skipped."""
    skipped: List[dict] = []
    paths: List[Tuple[str, Path]] = []
    if only is not None:
        paths.append((only.name, only))
    else:
        has_src = (root / "src").is_dir()
        for dirpath, dirnames, filenames in os.walk(str(root)):
            here = Path(dirpath)
            keep = []
            for d in sorted(dirnames):
                if here == root and d in BUILD_DIRS:
                    if has_src:
                        skipped.append({"file": d + "/", "reason": BUILD_REASON})
                    else:
                        keep.append(d)
                elif d != "node_modules" and not d.startswith("."):
                    keep.append(d)
            dirnames[:] = keep
            for name in sorted(filenames):
                low = name.lower()
                if os.path.splitext(low)[1] in READ_EXT or low.startswith("tailwind.config."):
                    p = here / name
                    paths.append((p.relative_to(root).as_posix(), p))
    paths.sort(key=lambda x: _page_order(x[0]))
    files: List[SourceFile] = []
    for rel, p in paths:
        try:
            if p.stat().st_size > MAX_BYTES:
                skipped.append({"file": rel, "reason": "larger than 2 MB"})
                continue
            with open(p, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as e:
            skipped.append({"file": rel, "reason": "unreadable: %s" % e.strerror})
            continue
        if text.startswith("\ufeff"):
            text = text[1:]
        files.append(SourceFile(rel, text))
    return files, skipped


def _skip_note(skipped: List[dict], limit: int = 5) -> str:
    if not skipped:
        return "0 skipped"
    named = "; ".join("%s: %s" % (s["file"], s["reason"]) for s in skipped[:limit])
    return "%d skipped (%s%s)" % (len(skipped), named, "; ..." if len(skipped) > limit else "")


# ---------------------------------------------------------------- HTML text

class _HtmlText(HTMLParser):
    """Text nodes of an HTML page (script, style and comments dropped), plus what the inventory needs."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.nodes: List[List[Tuple[int, str]]] = []   # blocks of (line, text) segments
        self.scripts: List[Tuple[int, str]] = []        # inline JavaScript: (first line, code)
        self._open = False                              # the last block still takes inline text
        self._script = False
        self.skip = 0
        self.words = 0
        self.articles = 0
        self.article_depth = 0
        self.article_words = 0
        self.headings: List[str] = []
        self.buttons: List[str] = []
        self.links: List[Tuple[str, str]] = []
        self.parts: List[dict] = []                      # sections, footers and everything with an id, in page order
        self.menu: List[Tuple[str, str]] = []           # the links inside a nav or a header
        self._inside: List[dict] = []                   # the sections and footers open now
        self._untitled: List[dict] = []                 # parts still waiting for their first heading
        self._menu_depth = 0
        self._heading: Optional[List[str]] = None
        self._button: Optional[List[str]] = None
        self._link: Optional[Tuple[str, List[str]]] = None

    def _note_part(self, tag: str, a: Dict[str, str]) -> None:
        box = tag in ("section", "footer")
        if not box and not (a.get("id") or tag == "header"):
            return
        part = {"tag": tag, "id": a.get("id", ""), "class": a.get("class", ""), "label": a.get("aria-label", ""),
                "heading": "", "contact": False, "inside": self._inside[-1] if self._inside else None}
        if box:
            self._untitled = []  # a heading from here on belongs to this one
            self._inside.append(part)
        self._untitled.append(part)
        self.parts.append(part)

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        self._note_part(tag, a)
        if tag in ("nav", "header"):
            self._menu_depth += 1
        if tag not in INLINE_TAGS:
            self._open = False
        if tag in ("script", "style"):
            self.skip += 1
            if tag == "script" and self.skip == 1:
                self._script = "src" not in a and a.get("type", "").strip().lower() in JS_SCRIPT_TYPES
            return
        if tag == "article":
            self.articles += 1
            self.article_depth += 1
        elif tag in HEADINGS:
            self._heading = []
        elif tag == "button":
            self._button = []
        elif tag == "a":
            cls = a.get("class", "").lower()
            if re.search(r"(?<![\w-])(?:btn|button|cta)(?![\w])", cls):
                self._button = []
            if "href" in a:
                self._link = (a["href"].strip(), [])
                if re.match(r"(?:mailto|tel):", a["href"].strip(), re.I) and self._inside:
                    self._inside[-1]["contact"] = True
        elif tag == "input" and a.get("type", "").lower() in ("submit", "button") and a.get("value"):
            self.buttons.append(_collapse(a["value"]))
        if tag in VOID_TAGS and tag == "area" and "href" in a:
            self.links.append((a["href"].strip(), a.get("alt", "")))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag not in INLINE_TAGS:
            self._open = False
        if tag in ("script", "style"):
            if self.skip:
                self.skip -= 1
            if not self.skip:
                self._script = False
            return
        if tag == "article" and self.article_depth:
            self.article_depth -= 1
        elif tag in HEADINGS and self._heading is not None:
            text = _collapse(" ".join(self._heading))
            if text:
                self.headings.append(text)
                for part in self._untitled:
                    part["heading"] = text
                self._untitled = []
            self._heading = None
        elif tag in ("button", "a") and self._button is not None:
            text = _collapse(" ".join(self._button))
            if text:
                self.buttons.append(text)
            self._button = None
        if tag == "a" and self._link is not None:
            self.links.append((self._link[0], _collapse(" ".join(self._link[1]))))
            if self._menu_depth:
                self.menu.append(self.links[-1])
            self._link = None
        elif tag in ("section", "footer") and self._inside:
            self._inside.pop()
        elif tag in ("nav", "header") and self._menu_depth:
            self._menu_depth -= 1

    def handle_data(self, data):
        if self.skip:
            if self._script and data.strip():
                self.scripts.append((self.getpos()[0], data))
            return
        if self._heading is not None:
            self._heading.append(data)
        if self._button is not None:
            self._button.append(data)
        if self._link is not None:
            self._link[1].append(data)
        line = self.getpos()[0]
        if not data.strip():
            if self._open:
                self.nodes[-1].append((line, " "))
            return
        n = len(data.split())
        self.words += n
        if self.article_depth:
            self.article_words += n
        if self._open:
            self.nodes[-1].append((line, data))
        else:
            self.nodes.append([(line, data)])
            self._open = True


_SECTION_WORDS = re.compile(r"(?<![\w-])(hero|intro|about|work|projects?|portfolio|skills?|experience|services|"
                            r"testimonials?|pricing|faq|team|blog|writing|contact|clients|process|features?|"
                            r"case-studies|stack|tools|education|awards|press|gallery)(?![\w-])", re.I)


_OPENING = re.compile(r"(?:top|hero|home|header|banner|landing|start|masthead)(?![a-z])", re.I)
_WHOLE_PAGE = re.compile(r"(?:main|content|main-content|page|app|root|wrapper)$", re.I)
_PAGE_LINK = re.compile(r"(?:\.?/)?(?:index\.html?)?#([^/?&]+)$", re.I)
_SIGNS = re.compile(r"[^\w\s&'\u2019,.()/+-]")


def _short_title(text: str) -> str:
    """A menu word or a heading, without its arrows and emoji, when it is short enough to name a section."""
    text = _collapse(_SIGNS.sub(" ", text)).strip(" .,-/")
    return text if text and len(text) <= 32 and len(text.split()) <= 4 else ""


def _menu_names(links: Iterable[Tuple[str, str]]) -> Dict[str, str]:
    """What the menu calls each part of the page, by the id it links to."""
    names: Dict[str, str] = {}
    for href, text in links:
        m = _PAGE_LINK.match(href)
        if m and not re.match(r"\s*(?:skip|jump)\b", text, re.I):
            names.setdefault(m.group(1), _short_title(text))
    return names


def _section_name(sec: dict, menu: Dict[str, str]) -> str:
    """What an owner would call this part: the menu's word for it, else its short heading. Never a name from
    the code, and never a whole headline."""
    sid = sec.get("id") or ""
    opening = bool(_OPENING.match(sid))
    if re.match(r"(?:contact|kontakt)", sid, re.I) or re.match(r"contact\b", menu.get(sid, ""), re.I):
        return "Contact"
    if sid in menu and not (opening and sid.casefold() != "home"):  # a link to the top carries the site's name
        if menu[sid]:
            return menu[sid]
    if opening or (not sid and _OPENING.search(sec.get("class") or "")):
        return "Opening screen"
    for text in (sec.get("heading"), sec.get("label")):
        if _short_title(text or ""):
            return _short_title(text)
    if sec.get("first"):
        return "Opening screen"
    if re.fullmatch(r"[A-Za-z][A-Za-z_-]{2,30}", sid):
        words = re.sub(r"[-_]+", " ", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", sid)).strip()
        return words.upper() if words.lower() == "faq" else words[:1].upper() + words[1:].lower()
    m = _SECTION_WORDS.search(sec.get("class") or "")
    if m:
        w = m.group(1).replace("-", " ")
        return w.upper() if w.lower() == "faq" else w[:1].upper() + w[1:]
    head = _collapse(_SIGNS.sub(" ", sec.get("heading") or "")).split()
    return " ".join(head[:4]) + " ..." if head else ""


def _page_sections(parts: List[dict], menu: Dict[str, str], first_page: bool = True) -> List[str]:
    """The parts of one page in order: every section, and everything else the menu links to, the header and
    the footer included. A footer with a mail or phone link is Contact when nothing else is."""
    linked = {i for i in menu if not _WHOLE_PAGE.match(i)}
    for p in parts:  # an id inside a section that has no menu link of its own speaks for that section
        box = p["inside"]
        if p["tag"] not in ("section", "footer") and p["id"] in linked and box and box["id"] not in linked:
            box["id"], p["id"] = p["id"], ""
    names: List[str] = []
    for p in parts:
        hero = p["tag"] == "header" and p["inside"] is None and p["heading"]
        if p["tag"] != "section" and _OPENING.match(p["id"]) and not p["heading"]:
            continue  # the bar with the menu, or an empty mark for "back to top"
        if p["tag"] == "section" or p["id"] in linked or hero:
            name = _section_name(dict(p, first=first_page and not names, id=p["id"] or ("top" if hero else "")), menu)
            if name and name.casefold() not in (n.casefold() for n in names):
                names.append(name)
        elif p["tag"] == "footer" and p["contact"] and not any(re.search(r"contact", n, re.I) for n in names):
            names.append("Contact")
    return names


# ---------------------------------------------------------------- JSX and template text

_CODE_STOP = re.compile(r"[{}\"'`/<]")
_CHILD_STOP = re.compile(r"[<{]")
_TAG_START = re.compile(r"<(?:([A-Za-z][\w.:-]*)(?=[\s/>{])|>)")
_TAG_CLOSE = re.compile(r"</\s*([A-Za-z][\w.:-]*)?\s*>")
_ATTR_NAME = re.compile(r"[^\s=/>{}\"'<]+")
_SPACE = re.compile(r"\s*")
_SINGLE_LIT = re.compile(r"\{\s*([\"'`])((?:(?!\1)[^\\]|\\.)*)\1\s*\}", re.S)
_TEXT_PROP = re.compile(r"(?i)title|heading|headline|label|text|desc|caption|eyebrow|kicker|tagline|cta|children|"
                        r"content|quote|body|summary|intro|lead|message|blurb|copy")
_NOT_TEXT_PROP = re.compile(r"(?i)class|style|aria|^data-|^on[A-Z]|href|src|url|icon|variant|^id$|^key$")
_REGEX_PREV = frozenset("(,=:[!&|?{};+-*%<>~^")
_REGEX_WORDS = frozenset({"return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw",
                          "yield", "await"})
_NOT_COPY_BEFORE = re.compile(r"(?:\b(?:className|class|style|[A-Za-z]*Class(?:Name|es)?)\s*:\s*|"
                              r"\b(?:import|from|require\s*\(|import\s*\()\s*|"
                              r"\b(?:console\.\w+|Error|TypeError|RangeError|warn|invariant|assert)\s*\(\s*)$")
_TPL_STOP = re.compile(r"[\\`$]")


def _prev_char(s: str, j: int) -> Tuple[str, int]:
    k = j - 1
    stop = max(-1, j - 200)
    while k > stop and s[k] in " \t\r\n":
        k -= 1
    return (s[k], k) if k > stop else ("", k)


def _prev_word(s: str, k: int) -> str:
    e = k + 1
    while k >= 0 and (s[k].isalnum() or s[k] in "_$"):
        k -= 1
    return s[k + 1:e]


def _regex_ok(s: str, j: int) -> bool:
    c, k = _prev_char(s, j)
    if not c:
        return True
    if c in _REGEX_PREV:
        return True
    if c.isalnum() or c in "_$":
        return _prev_word(s, k) in _REGEX_WORDS
    return False


def _skip_slash(s: str, j: int) -> int:
    n = len(s)
    nx = s[j + 1:j + 2]
    if nx == "/":
        k = s.find("\n", j)
        return n if k < 0 else k
    if nx == "*":
        k = s.find("*/", j + 2)
        return n if k < 0 else k + 2
    if not _regex_ok(s, j):
        return j + 1
    k = j + 1
    in_class = False
    while k < n:
        c = s[k]
        if c == "\\":
            k += 2
            continue
        if c == "\n":
            return j + 1
        if in_class:
            if c == "]":
                in_class = False
        elif c == "[":
            in_class = True
        elif c == "/":
            k += 1
            while k < n and (s[k].isalnum() or s[k] == "_"):
                k += 1
            return k
        k += 1
    return j + 1


class _Markup:
    """Walks JS, JSX, Vue, Svelte or Astro source.

    Collects text between tags (runs) and string literals outside tags (lits), each
    with its offset, and counts words inside <article> elements."""

    def __init__(self, s: str, markup: bool):
        self.s = s
        self.n = len(s)
        self.markup = markup            # top level is markup (Vue, Svelte, Astro), not code
        self.runs: List[List[Tuple[int, str]]] = []    # blocks of (offset, text) segments
        self.lits: List[Tuple[int, str]] = []
        self._open = False
        self.articles = 0
        self.in_article = 0
        self.article_words = 0

    # code mode: strings, templates, comments, regexes, braces, and tags where JSX may start
    def code(self, i: int, stop: bool = False, in_tag: bool = False, end: Optional[int] = None) -> int:
        s = self.s
        end = self.n if end is None else end
        depth = 0
        while i < end:
            m = _CODE_STOP.search(s, i, end)
            if not m:
                return end
            j, c = m.start(), m.group()
            if c == "{":
                depth += 1
                i = j + 1
            elif c == "}":
                if depth == 0 and stop:
                    return j + 1
                depth = max(0, depth - 1)
                i = j + 1
            elif c in "\"'":
                ve, nxt = _end_quote(s, j, c)
                if not in_tag and not _NOT_COPY_BEFORE.search(s[max(0, j - 40):j]):
                    self.lits.append((j + 1, s[j + 1:ve]))
                i = nxt
            elif c == "`":
                i = self.template(j, in_tag or bool(_NOT_COPY_BEFORE.search(s[max(0, j - 40):j])))
            elif c == "/":
                i = _skip_slash(s, j)
            else:  # "<"
                if _TAG_START.match(s, j) and self._jsx_may_start(j):
                    self._open = False
                    i = self.element(j)
                    self._open = False
                else:
                    i = j + 1
        return end

    def _jsx_may_start(self, j: int) -> bool:
        c, k = _prev_char(self.s, j)
        if not c or c in "(=,?:&|[{}>;!":
            return True
        if c.isalnum() or c in "_$":
            return _prev_word(self.s, k) in ("return", "yield", "default")
        return False

    def template(self, j: int, in_tag: bool) -> int:
        s, n = self.s, self.n
        k = seg = j + 1
        while k < n:
            m = _TPL_STOP.search(s, k)
            if not m:
                return n
            p, c = m.start(), m.group()
            if c == "\\":
                k = p + 2
            elif c == "`":
                if not in_tag:
                    self.lits.append((seg, s[seg:p]))
                return p + 1
            elif s.startswith("${", p):
                if not in_tag:
                    self.lits.append((seg, s[seg:p]))
                k = seg = self.code(p + 2, stop=True, in_tag=in_tag)
            else:
                k = p + 1
        return n

    def element(self, i: int) -> int:
        """Parse a tag at s[i] == '<' and its children; return the index after it."""
        s, n = self.s, self.n
        if s.startswith("<>", i):
            return self.children(i + 2, "", i)[0]
        m = _TAG_START.match(s, i)
        name = m.group(1) if m else None
        if not name:
            return i + 1
        low = name.lower()
        component = name[:1].isupper()
        inline = low in INLINE_TAGS and not component
        if not inline:
            self._open = False
        nxt = self._tag(m.end(), name, low, component, i)
        if not inline:
            self._open = False
        return nxt

    def _tag(self, j: int, name: str, low: str, component: bool, i: int) -> int:
        """The rest of element(): attributes, then children; return the index after the element."""
        s, n = self.s, self.n
        while True:
            j = _SPACE.match(s, j).end()
            if j >= n:
                return n
            c = s[j]
            if c == ">":
                j += 1
                break
            if s.startswith("/>", j):
                return j + 2
            if c == "{":
                j = self.code(j + 1, stop=True, in_tag=True)
                continue
            am = _ATTR_NAME.match(s, j)
            if not am:
                j += 1
                continue
            aname = am.group()
            j = _SPACE.match(s, am.end()).end()
            if j < n and s[j] == "=":
                j = _SPACE.match(s, j + 1).end()
                if j >= n:
                    return n
                textual = component and bool(_TEXT_PROP.search(aname)) and not _NOT_TEXT_PROP.search(aname)
                if s[j] in "\"'":
                    k = s.find(s[j], j + 1)
                    k = n if k < 0 else k
                    if textual:
                        self.lits.append((j + 1, s[j + 1:k]))
                    j = k + 1
                elif s[j] == "{":
                    if textual:
                        sm = _SINGLE_LIT.match(s, j)
                        if sm:
                            self.lits.append((sm.start(2), sm.group(2)))
                    j = self.code(j + 1, stop=True, in_tag=True)
                else:
                    um = re.compile(r"[^\s>]*").match(s, j)
                    j = um.end() if um else j + 1
        if low in VOID_TAGS and (self.markup or not component):
            if self.markup or low in ("br", "hr", "img", "input", "meta", "link"):
                return j
        if low in ("script", "style"):
            close = re.compile(r"</\s*%s\s*>" % low, re.I).search(s, j)
            stop = close.start() if close else n
            if low == "script":
                self.code(j, end=stop)
            return close.end() if close else n
        if low == "article":
            self.articles += 1
            self.in_article += 1
        nxt, closed = self.children(j, name, i)
        if low == "article":
            self.in_article -= 1
        return nxt

    def children(self, i: int, name: Optional[str], tag_start: int) -> Tuple[int, bool]:
        """Children of an element named name ('' for a fragment, None for the top level of a markup file)."""
        s, n = self.s, self.n
        runs_mark, lits_mark = len(self.runs), len(self.lits)
        tail_mark, open_mark = (len(self.runs[-1]) if self.runs else 0), self._open
        start = i
        while i < n:
            m = _CHILD_STOP.search(s, i)
            if not m:
                break
            j = m.start()
            if s[j] == "{":
                self._run(start, j)
                i = start = self.code(j + 1, stop=True)
                continue
            if s.startswith("<!--", j):
                self._run(start, j)
                k = s.find("-->", j)
                i = start = n if k < 0 else k + 3
                continue
            if s.startswith("</", j):
                cm = _TAG_CLOSE.match(s, j)
                if cm:
                    self._run(start, j)
                    if name is None:
                        i = start = cm.end()
                        continue
                    if (cm.group(1) or "") == name:
                        return cm.end(), True
                    return j, True          # closes an ancestor: let it handle the tag
                i = j + 1
                continue
            if _TAG_START.match(s, j):
                self._run(start, j)
                i = start = self.element(j)
                continue
            i = j + 1
        self._run(start, n)
        if name is not None and not self.markup:
            # never closed: not JSX after all (a comparison or a generic); take nothing from it
            del self.runs[runs_mark:]
            if runs_mark:
                del self.runs[runs_mark - 1][tail_mark:]
            del self.lits[lits_mark:]
            self._open = open_mark
            return _TAG_START.match(s, tag_start).end() if _TAG_START.match(s, tag_start) else tag_start + 1, False
        return n, False

    def _run(self, a: int, b: int) -> None:
        if b <= a:
            return
        text = self.s[a:b]
        if not text.strip():
            if self._open:
                self.runs[-1].append((a, " "))
            return
        if self._open:
            self.runs[-1].append((a, text))
        else:
            self.runs.append([(a, text)])
            self._open = True
        if self.in_article:
            self.article_words += len(text.split())

    def walk(self) -> "_Markup":
        try:
            if self.markup:
                i = 0
                if self.s.startswith("---"):
                    fm = self.s.find("\n---", 3)
                    if fm > 0:
                        self.code(3, end=fm)
                        i = fm + 4
                self.children(i, None, i)
            else:
                self.code(0)
        except RecursionError:
            pass
        return self


# ---------------------------------------------------------------- copy filter for string literals

_PLAIN = re.compile("[^\\W\\d_]+(?:['" + RSQUO_RE + "-][^\\W\\d_]+)*")
_CODEY = re.compile(r"[{}<>=;\\|`]|\$\{|=>|\b(?:function|return|var|const|let|null|undefined)\b|\w\(|"
                    r"https?://|%[sdo]\b|\.\w+\(|^\s*[.#][\w-]+\s*$")
_MARKUP_IN_STRING = re.compile(r"<(?:[A-Za-z][\w-]*|/[A-Za-z][\w-]*)(?:\s[^<>]*)?>")
_MARKUP_TEXT = re.compile(r"(?:^|>)([^<>]+)(?=<|$)")


def _is_copy(s: str) -> bool:
    toks = s.split()
    if len(toks) < 3 or _CODEY.search(s):
        return False
    stripped = [t.strip(_PUNCT) for t in toks]
    plain = sum(1 for t in stripped if t and _PLAIN.fullmatch(t))
    if plain < 3 or plain * 2 < len(toks):
        return False
    joined = sum(1 for t in stripped if "-" in t or ":" in t or "/" in t)
    return joined * 3 < len(toks)


def _copy_parts(value: str) -> List[Tuple[int, str]]:
    """Parts of a decoded string literal that read as visible copy, with their offsets."""
    if "<" in value and _MARKUP_IN_STRING.search(value):
        out = []
        for m in _MARKUP_TEXT.finditer(value):
            t = html.unescape(m.group(1))
            if t.strip() and _PLAIN.search(t) and not re.search(r"[{}=;`]|\$\{", t):
                out.append((m.start(1), t))
        return out
    return [(0, value)] if _is_copy(value) else []


# ---------------------------------------------------------------- the site

_STYLE_BLOCK = re.compile(r"<style\b[^>]*>(.*?)</style\s*>", re.I | re.S)
_STYLE_ATTR = re.compile(r"""\bstyle\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I)
_CLASS_ATTR = re.compile(r"""\b(?:class|className)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_CLASS_EXPR = re.compile(r"\bclassName\s*=\s*(?=\{)")
_CLASS_PROP = re.compile(r"""\bclassName\s*:\s*(?:"((?:[^"\\\n]|\\.)*)"|'((?:[^'\\\n]|\\.)*)'|`([^`]*)`)""")
_LITERAL = re.compile(r""""((?:[^"\\\n]|\\.)*)"|'((?:[^'\\\n]|\\.)*)'|`((?:[^`\\]|\\.)*)`""", re.S)
_TPL_EXPR = re.compile(r"\$\{[^}]*\}")
_CSS_COMMENT = re.compile(r"/\*.*?\*/", re.S)


def _blank_comments(css: str) -> str:
    """CSS with comments replaced by spaces, keeping every offset and line."""
    if "/*" not in css:
        return css
    return _CSS_COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), css)


class Site:
    """The files of one site and the scopes the rules read, built once and cached."""

    def __init__(self, target: str, files: List[SourceFile], skipped: List[dict]):
        self.target = target
        self.files = files
        self.skipped = skipped
        self.pages = sum(1 for f in files if f.is_html)
        self._scopes: Dict[str, List[Piece]] = {}
        self._class_pieces: Optional[List[Piece]] = None
        self._html: Dict[str, _HtmlText] = {}
        self._markup: Dict[str, _Markup] = {}
        self._ids: Optional[Set[str]] = None
        self._forms: Optional[list] = None

    # parsed pages
    def html_text(self, f: SourceFile) -> _HtmlText:
        p = self._html.get(f.rel)
        if p is None:
            p = _HtmlText()
            try:
                p.feed(f.text)
                p.close()
            except Exception:  # a page html.parser cannot read is read as far as it got
                pass
            self._html[f.rel] = p
        return p

    def markup(self, f: SourceFile) -> _Markup:
        m = self._markup.get(f.rel)
        if m is None:
            m = _Markup(f.text, f.ext in MARKUP_EXT).walk()
            self._markup[f.rel] = m
        return m

    # scopes
    def scope(self, where: str) -> List[Piece]:
        if where not in self._scopes:
            if where == "all":
                pieces = [Piece(f, f.text) for f in self.files]
            elif where == "html":
                pieces = [Piece(f, f.text) for f in self.files if f.is_page]
            elif where == "css":
                pieces = self._css()
            elif where == "visible-text":
                pieces = self._visible()
            else:
                raise ScanError("unknown scope %r in the rules" % where)
            self._scopes[where] = pieces
        return self._scopes[where]

    def class_pieces(self) -> List[Piece]:
        if self._class_pieces is None:
            out: List[Piece] = []
            for f in self.files:
                if f.is_css or f.is_config:
                    continue
                t = f.text
                for m in _CLASS_ATTR.finditer(t):
                    g = 1 if m.group(1) is not None else 2
                    out.append(Piece(f, m.group(g), m.start(g)))
                for m in _CLASS_EXPR.finditer(t):
                    a = m.end()
                    b = _balanced(t, a, 4000)
                    for lm in _LITERAL.finditer(t, a + 1, max(a + 1, b - 1)):
                        g = next(i for i in (1, 2, 3) if lm.group(i) is not None)
                        val, base = lm.group(g), lm.start(g)
                        if g == 3:
                            pos = 0
                            for em in _TPL_EXPR.finditer(val):
                                if em.start() > pos:
                                    out.append(Piece(f, val[pos:em.start()], base + pos))
                                pos = em.end()
                            if pos < len(val):
                                out.append(Piece(f, val[pos:], base + pos))
                        else:
                            out.append(Piece(f, val, base))
                if f.is_script:
                    for m in _CLASS_PROP.finditer(t):
                        g = next(i for i in (1, 2, 3) if m.group(i) is not None)
                        out.append(Piece(f, m.group(g), m.start(g)))
            self._class_pieces = [p for p in out if p.text.strip()]
        return self._class_pieces

    def _css(self) -> List[Piece]:
        out: List[Piece] = []
        for f in self.files:
            if f.is_css:
                out.append(Piece(f, _blank_comments(f.text)))
            elif f.is_config:
                out.append(Piece(f, f.text))
            if f.is_page:
                for m in _STYLE_BLOCK.finditer(f.text):
                    out.append(Piece(f, _blank_comments(m.group(1)), m.start(1)))
                for m in _STYLE_ATTR.finditer(f.text):
                    g = 1 if m.group(1) is not None else 2
                    if m.group(g).strip():
                        out.append(Piece(f, m.group(g), m.start(g)))
        return out + self.class_pieces()

    def _visible(self) -> List[Piece]:
        main: List[Piece] = []
        bundles: List[Piece] = []
        for f in self.files:
            if f.is_html:
                p = self.html_text(f)
                blocks = list(p.nodes)
                for first_line, code in p.scripts:     # an inline script reads like a source module
                    blocks += _script_blocks(code, first_line)
                blocks.sort(key=lambda b: b[0][0])
                article = p.articles == 1 and p.article_words * 2 >= max(1, p.words)
                main.append(_text_piece(f, blocks, article or _article_path(f.rel)))
            elif f.is_component:
                mk = self.markup(f)
                found = [[(off, html.unescape(raw)) for off, raw in blk] for blk in mk.runs]
                found += [[item] for item in _literal_items(mk.lits)]
                found.sort(key=lambda b: b[0][0])
                blocks = [[(f.line_at(off), text) for off, text in blk] for blk in found]
                words = sum(len(text.split()) for blk in blocks for _, text in blk)
                article = mk.articles == 1 and mk.article_words * 2 >= max(1, words)
                main.append(_text_piece(f, blocks, article or _article_path(f.rel)))
            elif f.is_module or f.is_bundle:
                items = _literal_items(self.markup(f).lits)
                blocks = [[(f.line_at(off), text)] for off, text in items]
                piece = _text_piece(f, blocks, _article_path(f.rel))
                (bundles if f.is_bundle else main).append(piece)
        visible_chars = sum(len(p.text.replace("[article]", "").replace(" ", "").replace("\n", "")) for p in main)
        if visible_chars < SHELL_TEXT:
            main += bundles
        return [p for p in main if p.text.strip()]

    # ids and names that same-page links can point at
    def ids(self) -> Set[str]:
        if self._ids is None:
            found: Set[str] = set()
            for f in self.files:
                for m in _ID_ATTR.finditer(f.text):
                    found.add(next(g for g in m.groups() if g is not None))
            self._ids = found
        return self._ids


def _article_path(rel: str) -> bool:
    parts = [p.lower() for p in rel.split("/")]
    stem = os.path.splitext(parts[-1])[0]
    return bool(ARTICLE_SEGMENTS & set(parts[:-1])) or stem in ARTICLE_SEGMENTS


def _literal_items(lits: List[Tuple[int, str]]) -> List[Tuple[int, str]]:
    out = []
    for off, raw in lits:
        if len(raw) < 6:
            continue
        val = _js_unescape(raw)
        for rel, part in _copy_parts(val):
            out.append((off + rel, part))
    return out


def _script_blocks(code: str, first_line: int) -> List[List[Tuple[int, str]]]:
    """Copy-like string literals of an inline script, each a block on its line of the page."""
    out = []
    line, prev = first_line, 0
    for off, text in sorted(_literal_items(_Markup(code, False).walk().lits)):
        line += code.count("\n", prev, off)
        prev = off
        out.append([(line, text)])
    return out


_NONSPACE = re.compile(r"\S+")


def _text_piece(f: SourceFile, blocks: List[List[Tuple[int, str]]], article: bool) -> Piece:
    """One line per block (its segments joined as written), whitespace collapsed; keep a map back to source lines."""
    parts: List[str] = []
    marks: List[Tuple[int, int]] = []
    length = 0
    if article:
        parts.append("[article]")
        marks.append((0, 1))
        length = len("[article]")
    for segs in blocks:
        raw = "".join(text for _, text in segs)
        words = list(_NONSPACE.finditer(raw))
        if not words:
            continue
        starts = []
        pos = 0
        for _line, text in segs:
            starts.append(pos)
            pos += len(text)
        if parts:
            parts.append("\n")
            length += 1
        k, cur, prev = -1, 0, 0
        for i, w in enumerate(words):
            ws = w.start()
            nk = bisect.bisect_right(starts, ws) - 1
            if nk != k:
                k, cur, prev = nk, segs[nk][0], starts[nk]
            cur += raw.count("\n", prev, ws)
            prev = ws
            if i:
                parts.append(" ")
                length += 1
            if not marks or marks[-1][1] != cur:
                marks.append((length, cur))
            parts.append(w.group())
            length += len(w.group())
    return Piece(f, "".join(parts), 0, marks)


def _is_url(target: str) -> bool:
    return bool(re.match(r"(?i)https?://", target))


def _load(target: str, max_pages: int, workdir: Optional[str] = None) -> Tuple[Site, Optional[dict]]:
    """Read a folder, a file or a web address (saved into workdir first)."""
    crawl = None
    if _is_url(target):
        if workdir is None:
            raise ScanError("a web address needs a folder to save it into")
        meta = _snapshot.snapshot(target, Path(workdir), max_pages)    # max_pages caps only this crawl
        crawl = {"status": meta.get("status"), "needs_browser": bool(meta.get("needs_browser"))}
        if not meta.get("files"):
            raise ScanError("could not read %s: %s" % (target, meta.get("status")))
        files, skipped = _collect(Path(workdir), None)
    else:
        p = Path(target)
        if p.is_dir():
            files, skipped = _collect(p, None)
        elif p.is_file():
            low = p.name.lower()
            if os.path.splitext(low)[1] not in READ_EXT and not low.startswith("tailwind.config."):
                raise ScanError("not a page, stylesheet or script: %s" % target)
            files, skipped = _collect(p.parent, p)
        else:
            raise ScanError("no such file or folder: %s" % target)
    if not files:
        raise ScanError("nothing to scan in %s: no page, stylesheet or script was read%s"
                        % (target, ", " + _skip_note(skipped) if skipped else ""))
    return Site(target, files, skipped), crawl


# ---------------------------------------------------------------- matching

Hit = Tuple[Piece, int, int]


def _regex_hits(pieces: Iterable[Piece], rx: "re.Pattern[str]") -> List[Hit]:
    hits: List[Hit] = []
    for p in pieces:
        for m in rx.finditer(p.text):
            hits.append((p, m.start(), m.end()))
    return hits


# links

_LINK_TAG = re.compile(r"<(?:a|area|Link|NavLink|[A-Z]\w*Link)\b[^>]*>", re.I)
_LINK_TARGET = re.compile(r"""\b(href|to)\s*=\s*(?:"([^"]*)"|'([^']*)'|\{\s*(?:"([^"]*)"|'([^']*)'|`([^`$]*)`)\s*\}|([^\s"'>{}]+))""")
_ID_ATTR = re.compile(r"""\b(?:id|name)\s*=\s*(?:"([^"]+)"|'([^']+)'|\{\s*["'`]([^"'`]+)["'`]\s*\})|\bid\s*:\s*["'`]([^"'`]+)["'`]""")


def _links(site: Site) -> List[Tuple[Piece, int, int, str]]:
    """Literal link targets of a, area and JSX link components, with missing same-page fragments marked."""
    out = []
    ids = site.ids()
    for p in site.scope("html"):
        f = p.src
        for m in _LINK_TAG.finditer(p.text):
            tag = m.group(0)
            tm = None
            for cand in _LINK_TARGET.finditer(tag):
                if cand.group(1).lower() == "href" or not tag.lower().startswith(("<a", "<area")):
                    tm = cand
                    break
            if not tm:
                continue
            val = next((g for g in tm.groups()[1:] if g is not None), "")
            if f.is_html:
                val = html.unescape(val)
            val = val.strip()
            if val.startswith("#") and len(val) > 1 and val.lower() != "#top" and not val.startswith(("#/", "#!")):
                if val[1:] not in ids:
                    val = "missing:" + val
            out.append((p, m.start(), m.end(), val))
    return out


# fonts

GENERIC_FAMILIES = frozenset({"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui", "ui-serif",
                              "ui-sans-serif", "ui-monospace", "ui-rounded", "emoji", "math", "fangsong"})
SYSTEM_FAMILIES = frozenset({"system-ui", "-apple-system", "blinkmacsystemfont", "inherit", "initial", "unset",
                             "revert", "revert-layer"})
_GENERIC_ALT = "|".join(sorted((re.escape(g) for g in GENERIC_FAMILIES), key=len, reverse=True))
_FONT_DECL = re.compile(r"(?<![\w-])(?:font-family|fontFamily)\s*:\s*([^;{}<>\n]+)")
_FONT_SHORT = re.compile(r"(?<![\w-])font\s*:\s*([^;{}<>\n]+)")
_FONT_SIZE = re.compile(r"(?:^|\s)(?:\d*\.?\d+(?:px|r?em|%|pt|pc|vw|vh|vmin|vmax|ch|ex|q|mm|cm|in)|xx-small|x-small|"
                        r"small|medium|large|x-large|xx-large|xxx-large|smaller|larger|"
                        r"(?:var|calc|clamp|min|max)\([^()]*(?:\([^()]*\)[^()]*)*\))"
                        r"(?:\s*/\s*[^\s,]+)?\s+(.+)$", re.I)
# A list item never starts or ends with a space, so each separator splits one way only (no runaway backtracking).
_FONT_ITEM = (r"(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s,;:{}<>\"'()\[\]=!?|&*+/\\]+"
              r"(?:[ \t]+[^\s,;:{}<>\"'()\[\]=!?|&*+/\\]+)*)")
_FONT_LIST = re.compile(r"(?<![\w-])(--[\w-]+|[A-Za-z][\w-]*)[ \t]*:[ \t]*(" + _FONT_ITEM + r"(?:[ \t]*,[ \t]*"
                        + _FONT_ITEM + r")*?[ \t]*,[ \t]*[\"']?(?:" + _GENERIC_ALT + r")[\"']?)[ \t]*(?=[;}\n!]|$)",
                        re.I)
_FONT_VAR = re.compile(r"(?<![\w-])(--font(?:-[\w-]+)?)\s*:\s*([^;{}<>\n]+)")
_FONT_VAR_NOT = re.compile(r"(?i)^--font-(?:size|weight|style|stretch|variant|feature|optical|kerning|synthesis|"
                           r"smoothing|variation|display-size|scale|leading|tracking)")
_TW_FAMILY = re.compile(r"\bfontFamily\s*:\s*(?=\{)")
_TW_ENTRY = re.compile(r"""(["']?)([\w-]+)\1\s*:\s*(\[[^\]]*\]|"[^"]*"|'[^']*'|`[^`]*`)""")
_FAMILY_PARAM = re.compile(r"[?&;]family=([^&\"'\s)<>]+)")
_FONTSHARE = re.compile(r"[?&;]f\[\]=([\w-]+)")
_NEXT_FONT = re.compile(r"""import\s*\{([^}]*)\}\s*from\s*["'](next/font/(?:google|local)|geist/font/[\w-]+)["']""")
_FONTSOURCE = re.compile(r"""["']@fontsource(?:-variable)?/([\w-]+)""")
_VARIABLE_SUFFIX = re.compile(r"(?i)\s+(?:variable|var|vf)$")


def _first_family(value: str) -> Optional[str]:
    first = value.split(",")[0].strip().strip("\"'`[] ").strip()
    return first or None


def _clean_family(name: str) -> str:
    name = _collapse(name.strip().strip("\"'`[] "))
    return _VARIABLE_SUFFIX.sub("", name)


def _skip_family(name: str) -> bool:
    low = name.lower()
    return (not low or low.startswith("var(") or low in GENERIC_FAMILIES or low in SYSTEM_FAMILIES
            or low.startswith("ui-") or low.startswith("$") or low.startswith("theme("))


FontHit = Tuple[Piece, int, int, str, str, str]   # piece, start, end, family, source, role hint


def _font_hits(pieces: Iterable[Piece], include_system: bool = False) -> List[FontHit]:
    """The primary family of each font setting, as the font kind documents it."""
    out: List[FontHit] = []

    def add(p: Piece, a: int, b: int, fam: Optional[str], source: str, hint: str) -> None:
        if not fam:
            return
        fam = _clean_family(fam)
        if not fam:
            return
        if _skip_family(fam):
            if include_system and fam.lower() in ("system-ui", "-apple-system", "blinkmacsystemfont", "serif",
                                                  "sans-serif", "monospace", "ui-sans-serif", "ui-serif",
                                                  "ui-monospace"):
                out.append((p, a, b, fam, "system", hint))
            return
        out.append((p, a, b, fam, source, hint))

    for p in pieces:
        t = _blank_comments(p.text) if p.src.is_css else p.text
        declared: Set[int] = set()
        for m in _FONT_DECL.finditer(t):
            declared.add(m.start())
            sel = _selector_before(t, m.start())
            if sel.lower().startswith("@font-face"):
                add(p, m.start(), m.end(), _first_family(m.group(1)), "@font-face", "")
            else:
                add(p, m.start(), m.end(), _first_family(m.group(1)), "css", sel)
        for m in _FONT_SHORT.finditer(t):
            sm = _FONT_SIZE.search(m.group(1).strip())
            if sm:
                add(p, m.start(), m.end(), _first_family(sm.group(1)), "css", _selector_before(t, m.start()))
        for m in _FONT_LIST.finditer(t):
            prop = m.group(1).lower()
            if prop in ("font-family", "fontfamily", "font") or m.start() in declared:
                continue
            add(p, m.start(), m.end(), _first_family(m.group(2)), "css", prop)
        for m in _FONT_VAR.finditer(t):
            if _FONT_VAR_NOT.match(m.group(1)) or _FONT_LIST.match(t, m.start()):
                continue
            val = m.group(2).strip()
            if re.match(r"[\d.]|var\(|calc\(", val):
                continue
            add(p, m.start(), m.end(), _first_family(val), "css", m.group(1))
        for m in _TW_FAMILY.finditer(t):
            a = m.end()
            b = _balanced(t, a, 4000)
            for em in _TW_ENTRY.finditer(t, a + 1, b):
                val = em.group(3)
                lm = _LITERAL.search(val)
                first = next((g for g in lm.groups() if g is not None), None) if lm else None
                if val[0] != "[" and first:
                    first = _first_family(first)
                add(p, em.start(), em.end(), first, "tailwind", em.group(2))
        for m in _FAMILY_PARAM.finditer(t):
            for fam in m.group(1).split("|"):
                fam = fam.split(":")[0].replace("+", " ").replace("%20", " ")
                add(p, m.start(), m.end(), fam, _url_around(t, m.start()), "")
        for m in _FONTSHARE.finditer(t):
            add(p, m.start(), m.end(), m.group(1).replace("-", " "), _url_around(t, m.start()), "")
        for m in _NEXT_FONT.finditer(t):
            src = m.group(2)
            for name in m.group(1).split(","):
                name = name.strip().split(" as ")[0].strip()
                if not name:
                    continue
                if src.startswith("geist"):
                    rest = name[5:] if name.lower().startswith("geist") else name
                    fam = "Geist" if rest in ("", "Sans", "_Sans") else "Geist " + rest.strip("_")
                else:
                    fam = name.replace("_", " ")
                add(p, m.start(), m.end(), fam, src, "")
        for m in _FONTSOURCE.finditer(t):
            add(p, m.start(), m.end(), m.group(1).replace("-", " "), "@fontsource/" + m.group(1), "")
    return out


def _selector_before(t: str, pos: int) -> str:
    a = t.rfind("{", max(0, pos - 3000), pos)
    if a < 0:
        return ""
    b = max(t.rfind("}", 0, a), t.rfind(";", 0, a), t.rfind("{", 0, a))
    return _collapse(t[b + 1:a])[-120:]


def _url_around(t: str, pos: int) -> str:
    a = max(t.rfind('"', 0, pos), t.rfind("'", 0, pos), t.rfind("(", 0, pos))
    rest = re.match(r"[^\"')\s]*", t[a + 1:]) if a >= 0 else None
    url = rest.group(0) if rest else ""
    return html.unescape(url) if url.startswith(("http", "//")) else "link"


# colours (for locks and the inventory)

_HEX = re.compile(r"(?<![\w&])#([0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})(?![0-9a-zA-Z_-])")
_RGB = re.compile(r"rgba?\(\s*([\d.]+%?)\s*[, ]\s*([\d.]+%?)\s*[, ]\s*([\d.]+%?)(?:\s*[,/]\s*[\d.]+%?)?\s*\)", re.I)
_HSL = re.compile(r"hsla?\(\s*(-?[\d.]+)(?:deg)?\s*[, ]\s*([\d.]+)%\s*[, ]\s*([\d.]+)%(?:\s*[,/]\s*[\d.]+%?)?\s*\)",
                  re.I)
_COLOR_ANY = re.compile(_HEX.pattern + "|" + _RGB.pattern + "|" + _HSL.pattern, re.I)
_VAR_REF = re.compile(r"var\(\s*(--[\w-]+)")


def _norm_hex(h: str) -> Optional[str]:
    h = h.lower().lstrip("#")
    if len(h) in (3, 4):
        h = "".join(c * 2 for c in h[:3])
    elif len(h) in (6, 8):
        h = h[:6]
    else:
        return None
    return "#" + h


def _channel(v: str) -> int:
    x = float(v[:-1]) * 2.55 if v.endswith("%") else float(v)
    return max(0, min(255, int(round(x))))


def _colors_in(s: str) -> List[str]:
    out = []
    for m in _COLOR_ANY.finditer(s):
        g = m.groups()
        try:
            if g[0]:
                c = _norm_hex(g[0])
            elif g[1]:
                c = "#%02x%02x%02x" % (_channel(g[1]), _channel(g[2]), _channel(g[3]))
            else:
                r, gg, b = colorsys.hls_to_rgb((float(g[4]) % 360) / 360, float(g[6]) / 100, float(g[5]) / 100)
                c = "#%02x%02x%02x" % (int(round(r * 255)), int(round(gg * 255)), int(round(b * 255)))
        except (ValueError, IndexError):
            c = None
        if c:
            out.append(c)
    return out


def _hit_colors(p: Piece, a: int, b: int) -> List[str]:
    """Colours in the deciding part of a match: its last declaration, var() references resolved in the same piece."""
    seg = p.text[a:b]
    cut = max(seg.rfind(";"), seg.rfind("{"), seg.rfind("}"))
    tail = seg[cut + 1:] if cut >= 0 else seg
    found = _colors_in(tail)
    for name in _VAR_REF.findall(tail):
        dm = re.search(r"(?<![\w-])" + re.escape(name) + r"\s*:\s*([^;{}]+)", p.text)
        if dm:
            found += _colors_in(dm.group(1))
    return found


# forms

_FORM_TAG = re.compile(r"<form\b([^>]*)>", re.I)
_FORM_END = re.compile(r"</form\s*>", re.I)
_COMPILED_FORM = re.compile(r"""\b(?:createElement|jsxs?|jsxDEV|_jsxs?|_jsxDEV)\)?\s*\(\s*["'`]form["'`]\s*,""")
_ANY_HANDLER = re.compile(r"""\bon[sS]ubmit\b\s*[=:]|@submit\b|\bv-on:submit\b|\bon:submit\b|"""
                          r"""addEventListener\(\s*["']submit["']|\.onsubmit\s*=|\.on\(\s*["']submit["']|\.submit\(""")
_SEND = re.compile(r"""\bfetch\s*\(|\bXMLHttpRequest\b|\baxios\b|\$\.(?:ajax|post|getJSON)\b|\bjQuery\.(?:ajax|post)\b|"""
                   r"""\bsendBeacon\b|\bemailjs\b|\bsupabase\b|\bfirebase\b|\bfirestore\b|\baddDoc\s*\(|\bsetDoc\s*\(|"""
                   r"""\bpush\s*\(\s*ref\s*\(|\.(?:submit|requestSubmit)\(\s*\)|mailto:""", re.I)
_PROVIDER = re.compile(r"data-formspree|data-static-form|formspree\.io|getform\.io|formsubmit\.co|web3forms\.com|"
                       r"usebasin\.com|formcarry\.com|hsforms|hs-form|list-manage\.com|docs\.google\.com/forms", re.I)
_TEMPLATE_MARK = re.compile(r"csrf|\{%|<\?php", re.I)
_INPUT_MARKUP = re.compile(r"<input\b([^>]*)>", re.I)
_INPUT_COMPILED = re.compile(r"""["']input["']\s*,\s*(\{[^{}]*\}|null)""")
_TEXTAREA = re.compile(r"""<textarea\b|["']textarea["']""", re.I)
_TYPE = re.compile(r"""\btype\s*[=:]\s*["'{]?\s*["']?([\w-]+)""", re.I)
_TEXT_LIKE = frozenset({"text", "search", "email", "url", "tel"})
_CALL = re.compile(r"(?<![\w$.])(new\s+)?([A-Za-z_$][\w$]*(?:\s*\??\.\s*[A-Za-z_$][\w$]*)*)\s*\(")
_JS_KEYWORDS = frozenset({"if", "for", "while", "switch", "catch", "function", "return", "typeof", "await", "async",
                          "do", "else", "try", "with", "void", "delete", "in", "of", "case", "throw", "yield",
                          "super", "import"})
_BUILTIN_CALLS = frozenset({"alert", "confirm", "prompt", "setTimeout", "setInterval", "clearTimeout", "clearInterval",
                            "requestAnimationFrame", "cancelAnimationFrame", "queueMicrotask", "structuredClone",
                            "Promise", "JSON", "FormData", "URLSearchParams", "URL", "Object", "Array", "String",
                            "Number", "Boolean", "Date", "Math", "parseInt", "parseFloat", "isNaN", "isFinite",
                            "encodeURIComponent", "decodeURIComponent", "encodeURI", "decodeURI", "Error", "Set",
                            "Map", "WeakMap", "RegExp", "Symbol", "Event", "CustomEvent", "console", "document",
                            "window", "localStorage", "sessionStorage", "Intl"})
_DOM_METHODS = frozenset({
    "preventDefault", "stopPropagation", "stopImmediatePropagation", "getElementById", "querySelector",
    "querySelectorAll", "getElementsByClassName", "getElementsByTagName", "getElementsByName", "closest", "matches",
    "add", "remove", "toggle", "contains", "replace", "setAttribute", "getAttribute", "removeAttribute",
    "hasAttribute", "toggleAttribute", "reset", "focus", "blur", "click", "scrollIntoView", "scrollTo", "scrollBy",
    "appendChild", "removeChild", "replaceChild", "insertBefore", "append", "prepend", "after", "before",
    "replaceWith", "insertAdjacentHTML", "insertAdjacentText", "insertAdjacentElement", "createElement",
    "createTextNode", "cloneNode", "log", "warn", "error", "info", "debug", "trim", "trimStart", "trimEnd",
    "toLowerCase", "toUpperCase", "includes", "indexOf", "lastIndexOf", "startsWith", "endsWith", "split", "join",
    "slice", "substring", "substr", "padStart", "padEnd", "repeat", "map", "filter", "forEach", "reduce", "some",
    "every", "find", "findIndex", "push", "pop", "shift", "unshift", "concat", "splice", "sort", "reverse", "keys",
    "values", "entries", "get", "getAll", "set", "has", "delete", "test", "match", "matchAll", "exec", "stringify",
    "parse", "toString", "toFixed", "toLocaleString", "toISOString", "now", "floor", "round", "ceil", "min", "max",
    "random", "abs", "assign", "freeze", "from", "isArray", "fromEntries", "checkValidity", "reportValidity",
    "setCustomValidity", "show", "showModal", "close", "setState", "setProperty", "getPropertyValue",
    "removeProperty", "setItem", "getItem", "removeItem", "addEventListener", "removeEventListener",
    "dispatchEvent", "resolve", "reject", "then", "catch", "finally", "all", "trim", "select", "getFullYear",
    "getTime", "requestAnimationFrame", "animate", "hide", "fadeIn", "fadeOut", "text", "html", "val", "addClass",
    "removeClass", "toggleClass", "attr", "css", "find"})
_IMPORTS = re.compile(r"""\bimport\s+([\w$]+)\s*(?:,|from)|\bimport\s*\*\s*as\s+([\w$]+)|"""
                      r"""\b(?:const|let|var)\s+([\w$]+)\s*=\s*require\s*\(""")
_IMPORT_GROUP = re.compile(r"""\bimport\s*(?:[\w$]+\s*,\s*)?\{([^}]*)\}\s*from|"""
                           r"""\b(?:const|let|var)\s*\{([^}]*)\}\s*=\s*require\s*\(""")
_SETTER = re.compile(r"\[\s*[\w$]+\s*,\s*([\w$]+)\s*\]\s*=\s*[^;\n]{0,40}?useState\b")
_PARAMS = re.compile(r"function\s*[\w$]*\s*\(([^)]*)\)|\(([^()]*)\)\s*=>|([\w$]+)\s*=>")


class _Form:
    __slots__ = ("src", "start", "end", "attrs", "whole", "compiled", "tie", "handler_at")

    def __init__(self, src: SourceFile, start: int, end: int, attrs: str, whole: str, compiled: bool):
        self.src = src
        self.start = start
        self.end = end
        self.attrs = attrs
        self.whole = whole
        self.compiled = compiled
        self.tie: Optional[Tuple[SourceFile, Optional[str], bool]] = None   # (file, body, prevent flag)
        self.handler_at = ""

    def attr(self, name: str) -> Optional[str]:
        if self.compiled:
            m = re.search(r"""(?:^|[{,\s])["']?%s["']?\s*:\s*(?:"([^"]*)"|'([^']*)'|`([^`]*)`|([\w$.]+))""" %
                          re.escape(name), self.attrs)
        else:
            m = re.search(r"""(?<![\w:@.-])%s\s*=\s*(?:"([^"]*)"|'([^']*)'|\{([^}]*)\}|([^\s>]+))""" %
                          re.escape(name), self.attrs, re.I)
        if not m:
            return None
        return next((g for g in m.groups() if g is not None), "")


def _find_forms(site: Site) -> List[_Form]:
    if site._forms is not None:
        return site._forms
    forms: List[_Form] = []
    for f in site.files:
        t = f.text
        if f.is_page:
            for m in _FORM_TAG.finditer(t):
                e = _FORM_END.search(t, m.end())
                whole = t[m.start():e.end() if e else min(len(t), m.end() + 20000)]
                forms.append(_Form(f, m.start(), m.end(), m.group(1), whole, False))
        if f.is_script and not f.is_component:
            for m in _COMPILED_FORM.finditer(t):
                b = _balanced(t, t.find("(", m.start(), m.end()), 30000)
                whole = t[m.start():b]
                om = re.compile(r"\s*\{").match(t, m.end())
                attrs = t[om.end() - 1:_balanced(t, om.end() - 1, 30000)] if om else ""
                forms.append(_Form(f, m.start(), m.end(), attrs, whole, True))
    for form in forms:
        _tie_handler(site, form, forms)
    site._forms = forms
    return forms


def _form_ids(form: _Form) -> Tuple[str, str, List[str]]:
    fid = (form.attr("id") or "").strip()
    name = (form.attr("name") or "").strip()
    cls = (form.attr("className") if form.compiled else (form.attr("class") or form.attr("className"))) or ""
    return fid, name, cls.split()


def _tie_handler(site: Site, form: _Form, forms: List[_Form]) -> None:
    """Tie the form to its own submit handler, or to a listener on an element that is this form."""
    f, attrs = form.src, form.attrs
    prevent = bool(re.search(r"(?:@submit|v-on:submit)\.prevent|on:submit\|preventDefault", attrs))
    own = re.search(r"""(?:\bon[sS]ubmit|@submit(?:\.[\w.]+)?|\bv-on:submit(?:\.[\w.]+)?|\bon:submit(?:\|[\w|]+)?)"""
                    r"""\s*([=:])\s*""", attrs)
    if own:
        v = attrs[own.end():]
        body: Optional[str]
        if v.startswith("{"):
            inner = v[1:_balanced(v, 0) - 1].strip()
        elif v[:1] in "\"'":
            q = v.find(v[0], 1)
            inner = v[1:q if q > 0 else len(v)].strip()
        else:
            inner = v[:_expr_end(v)].strip()
        quoted = v[:1] in "\"'" and not form.compiled
        if re.fullmatch(r"[A-Za-z_$][\w$.]*", inner or ""):
            name = inner.split(".")[-1]
            body = _function_body(f.text, name)
        elif quoted or re.match(r"(?:async\b|function\b|\(|[\w$]+\s*=>)", inner) or "=>" in inner[:80]:
            body = inner or None    # inline code (an HTML attribute) or a function expression
        else:
            body = None             # an expression that returns the handler: unknown
        form.tie = (f, body, prevent)
        form.handler_at = "%s:%d" % (f.rel, f.line_at(form.start))
        return
    fid, fname, classes = _form_ids(form)
    for s in site.files:
        if not (s.is_script or s.is_html):
            continue
        t = s.text
        for m in _LISTENER.finditer(t):
            receiver = _receiver(t, m.start())
            if not receiver or not _receiver_is(receiver, t, form, forms, fid, fname, classes):
                continue
            arg_start = m.end()
            handler = t[arg_start:_expr_end(t, arg_start)]
            h = handler.strip()
            if re.fullmatch(r"[A-Za-z_$][\w$.]*", h):
                body = _function_body(t, h.split(".")[-1])
            else:
                body = h or None
            form.tie = (s, body, False)
            form.handler_at = "%s:%d" % (s.rel, s.line_at(m.start()))
            return


_LISTENER = re.compile(r"""\.addEventListener\(\s*["']submit["']\s*,\s*|\.onsubmit\s*=\s*|"""
                       r"""\.on\(\s*["']submit["']\s*,\s*|\.submit\(\s*(?=function|\(|async|[A-Za-z_$][\w$]*\s*\))""")


def _expr_end(t: str, i: int = 0) -> int:
    """End of the expression starting at t[i]: a balanced run up to a top-level , ) ; or }."""
    k = i
    n = len(t)
    end = min(n, i + 30000)
    while k < end:
        c = t[k]
        if c in "({[":
            k = _balanced(t, k)
            continue
        if c in "\"'":
            k = _end_quote(t, k, c)[1]
            continue
        if c == "`":
            q = k + 1
            while q < end and t[q] != "`":
                q += 2 if t[q] == "\\" else 1
            k = q + 1
            continue
        if c in ",);}":
            return k
        k += 1
    return end


def _receiver(t: str, pos: int) -> str:
    """The expression a listener is attached to: text back to the start of its statement."""
    k = pos
    depth = 0
    stop = max(0, pos - 300)
    while k > stop:
        c = t[k - 1]
        if c in ")]":
            depth += 1
        elif c in "([":
            if depth == 0:
                break
            depth -= 1
        elif depth == 0 and (c in ";{}\n,=" or c.isspace() and t[k - 2:k - 1] not in ".("):
            break
        k -= 1
    return t[k:pos].strip().rstrip("?")


def _receiver_is(expr: str, t: str, form: _Form, forms: List[_Form], fid: str, fname: str,
                 classes: List[str], depth: int = 0) -> bool:
    m = re.search(r"""getElementById\(\s*["']([^"']+)["']""", expr)
    if m:
        return bool(fid) and m.group(1) == fid
    m = re.search(r"""document\.forms(?:\.([\w$]+)|\[\s*["']([^"']+)["']\s*\])""", expr)
    if m:
        want = m.group(1) or m.group(2)
        return want in (fname, fid) and bool(want)
    m = re.search(r"""(?:querySelector|[\w$]+)\(\s*["'`]([^"'`]+)["'`]\s*\)""", expr)
    if m:   # querySelector, jQuery or a helper such as qs("#contact")
        return _selector_is(m.group(1).strip(), form, forms, fid, fname, classes)
    if re.fullmatch(r"[A-Za-z_$][\w$]*", expr) and expr not in ("document", "window", "this") and depth < 2:
        dm = re.search(r"(?:\b(?:const|let|var)\s+|^|[;\n]\s*)" + re.escape(expr) + r"\s*=\s*([^;\n]+)", t)
        if dm:
            return _receiver_is(dm.group(1), t, form, forms, fid, fname, classes, depth + 1)
    return False


def _selector_is(sel: str, form: _Form, forms: List[_Form], fid: str, fname: str, classes: List[str]) -> bool:
    m = re.fullmatch(r"(form)?#([\w-]+)", sel)
    if m:
        return m.group(2) == fid
    if sel == "form":
        return len(forms) == 1
    m = re.fullmatch(r"form\[name=[\"']?([\w-]+)[\"']?\]", sel)
    if m:
        return m.group(1) == fname
    m = re.fullmatch(r"(form)?\.([\w-]+)", sel)
    if m:
        c = m.group(2)
        holders = [x for x in forms if c in _form_ids(x)[2]]
        return c in classes and len(holders) == 1
    return False


_FN_DEF = (r"\bfunction\s+{n}\s*\(|\b(?:const|let|var)\s+{n}\s*=\s*(?:async\s+)?(?:function\b[^{{(]*\(|"
           r"\([^)]*\)\s*=>|[\w$]+\s*=>)|(?:^|[\s,{{;])(?:async\s+)?{n}\s*\([^)]*\)\s*\{{|"
           r"(?:^|[\s,{{;]){n}\s*:\s*(?:async\s+)?(?:function\b|\([^)]*\)\s*=>|[\w$]+\s*=>)")


def _function_body(t: str, name: str) -> Optional[str]:
    """The body of the one function called name in this file; None when absent or defined twice."""
    rx = re.compile(_FN_DEF.format(n=re.escape(name)))
    found = list(rx.finditer(t))
    if len(found) != 1:
        return None
    m = found[0]
    k = m.end()
    if t[k - 1:k] == "{":
        return t[k:_balanced(t, k - 1) - 1]
    # skip the parameter list, then take the block or the expression
    if t[k - 1:k] == "(":
        k = _balanced(t, k - 1)
    rest = re.compile(r"\s*(?:=>\s*)?").match(t, k).end()
    if t[rest:rest + 1] == "{":
        return t[rest + 1:_balanced(t, rest) - 1]
    return t[rest:_expr_end(t, rest)]


def _analyse(t: str, body: str, depth: int, seen: Set[str], ctx: dict) -> str:
    """'sends', 'silent' (sends nothing and every call is known) or 'unknown'."""
    if _SEND.search(body):
        return "sends"
    params: Set[str] = set()
    for pm in _PARAMS.finditer(body):
        for g in pm.groups():
            if g:
                params |= {x.strip().split("=")[0].strip(" .{}[]") for x in g.split(",")}
    verdict = "silent"
    for cm in _CALL.finditer(body):
        is_new, dotted = cm.group(1), re.sub(r"\s|\?", "", cm.group(2))
        parts = dotted.split(".")
        root, last = parts[0], parts[-1]
        if len(parts) == 1:
            if root in _JS_KEYWORDS or root in params:
                continue
            if root in _BUILTIN_CALLS or root in ctx["setters"]:
                continue
            if root in ctx["imported"]:
                return "unknown"
            if is_new:
                return "unknown"
            if root in seen:
                continue
            if depth >= 3:
                return "unknown"
            sub = _function_body(t, root)
            if sub is None:
                return "unknown"
            seen.add(root)
            r = _analyse(t, sub, depth + 1, seen, ctx)
            if r != "silent":
                return r
            continue
        if root in ctx["imported"]:
            return "unknown"
        if last in _DOM_METHODS or root in ("console", "JSON", "Math", "Object", "Array", "Date", "Number",
                                             "String", "Promise", "Intl"):
            continue
        if root == "this" and depth < 3 and last not in seen:
            sub = _function_body(t, last)
            if sub is not None:
                seen.add(last)
                r = _analyse(t, sub, depth + 1, seen, ctx)
                if r != "silent":
                    return r
                continue
        return "unknown"
    return verdict


def _imports(t: str) -> Set[str]:
    names: Set[str] = set()
    for m in _IMPORTS.finditer(t):
        names |= {g for g in m.groups() if g}
    for m in _IMPORT_GROUP.finditer(t):
        group = m.group(1) or m.group(2) or ""
        for item in group.split(","):
            item = item.strip()
            if item:
                names.add(re.split(r"\s+as\s+|\s*:\s*", item)[-1].strip())
    return names


def _form_counts(site: Site, form: _Form, rx: "re.Pattern[str]", any_handler: bool) -> bool:
    """Whether a form counts for a form rule, as the form kind documents it."""
    attrs, whole = form.attrs, form.whole
    tied_body = form.tie[1] if form.tie else None
    # never counted
    if re.search(r"""\brole\s*[=:]\s*["']search""", attrs, re.I):
        return False
    method = (form.attr("method") or "").strip().lower()
    if method in ("get", "dialog"):
        return False
    if re.search(r"\bhx-(?:post|put|get)\b", attrs) or re.search(r"(?<![\w-])(?:data-)?netlify\b", attrs):
        return False
    action = form.attr("action")
    if action is not None and action.strip() not in ("", "#"):
        return False
    if _PROVIDER.search(whole) or (tied_body and _PROVIDER.search(tied_body)):
        return False
    if form.compiled:
        inputs = [m.group(1) for m in _INPUT_COMPILED.finditer(whole)]
    else:
        inputs = [m.group(1) for m in _INPUT_MARKUP.finditer(whole)]
    types = []
    for i in inputs:
        tm = _TYPE.search(i)
        types.append(tm.group(1).lower() if tm else "text")
    has_textarea = bool(_TEXTAREA.search(whole))
    if "search" in types:
        return False
    text_like = [x for x in types if x in _TEXT_LIKE]
    if len(text_like) == 1 and not has_textarea:
        return False
    # (a) a placeholder key in the markup or the tied handler
    if rx.search(whole) or (tied_body and rx.search(tied_body)):
        return True
    # (b) a message form with nowhere to go and no handler anywhere
    if (has_textarea or "email" in types) and not _TEMPLATE_MARK.search(whole) and not any_handler:
        return True
    # (c) a readable handler that stops the submit and sends nothing
    if form.tie and tied_body is not None:
        src, body, prevent = form.tie
        if not (prevent or "preventDefault" in body):
            return False
        ctx = {"imported": _imports(src.text), "setters": set(_SETTER.findall(src.text))}
        return _analyse(src.text, body, 0, set(), ctx) == "silent"
    return False


# ---------------------------------------------------------------- running the rules

def _rule_hits(site: Site, rule: dict) -> Tuple[int, bool, List[Hit], Set[str], Optional[str]]:
    """count, fired, evidence hits, matched families, and the note an absent rule shows."""
    kind, where = rule["kind"], rule["where"]
    rx = re.compile(rule["pattern"])
    th = int(rule["threshold"])
    families: Set[str] = set()
    if kind in ("text-regex", "css-regex", "html-regex"):
        hits = _regex_hits(site.scope(where), rx)
        return len(hits), len(hits) >= th, hits, families, None
    if kind == "absent":
        pieces = site.scope(where)
        hits = _regex_hits(pieces, rx)
        fired = bool(pieces) and len(hits) < th
        return len(hits), fired, [(p, 0, 0) for p in pieces], families, "not found in this file"
    if kind == "class-regex":
        values = site.class_pieces() if where in ("css", "all", "html") else []
        hits = [(p, 0, len(p.text)) for p in values if rx.search(p.text)]
        return len(hits), len(hits) >= th, hits, families, None
    if kind == "count":
        hits = _regex_hits(site.scope(where), rx)
        first: Dict[str, Hit] = {}
        for h in hits:
            key = h[0].text[h[1]:h[2]].casefold()
            first.setdefault(key, h)
        return len(hits), len(first) >= th, list(first.values()), families, None
    if kind == "font":
        hits = []
        for p, a, b, fam, _src, _hint in _font_hits(site.scope(where)):
            if re.fullmatch(rule["pattern"], fam, re.IGNORECASE):
                hits.append((p, a, b))
                families.add(fam)
        distinct = {x.casefold() for x in families}
        return len(hits), len(distinct) >= th, hits, families, None
    if kind == "link":
        hits = [(p, a, b) for p, a, b, target in _links(site) if rx.search(target)]
        return len(hits), len(hits) >= th, hits, families, None
    if kind == "form":
        forms = _find_forms(site)
        any_handler = any(_ANY_HANDLER.search(f.text) for f in site.files)
        hits = []
        for form in forms:
            if _form_counts(site, form, rx, any_handler):
                p = Piece(form.src, form.src.text)
                hits.append((p, form.start, form.end))
        return len(hits), len(hits) >= th, hits, families, None
    raise ScanError("unknown rule kind %r in %s" % (kind, rule.get("id")))


def _evidence(hits: List[Hit], note: Optional[str]) -> List[dict]:
    out: List[dict] = []
    seen = set()
    for p, a, b in hits:
        if note is not None:
            item = {"file": p.src.rel, "line": 1, "excerpt": note}
        else:
            line = p.line_at(a if b - a <= EXCERPT_MAX else max(a, b - 1))
            item = {"file": p.src.rel, "line": line, "excerpt": _excerpt(p.text, a, b) or "(empty)"}
        key = (item["file"], item["line"], item["excerpt"])
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
        if len(out) >= MAX_EVIDENCE:
            break
    return out


def _match_colors(p: Piece, m: "re.Match[str]") -> List[str]:
    """Every colour a match decided on: what its groups captured (CL-01's page background) and its last declaration."""
    found: List[str] = []
    for g in m.groups():
        if g:
            found += _colors_in(g)
    return found + _hit_colors(p, m.start(), m.end())


def _is_locked(rule: dict, site: "Site", families: Set[str], locks: Optional[dict]) -> bool:
    if not locks:
        return False
    if rule.get("category") == "typography" and families:
        want = {str(x).strip().casefold() for x in ((locks.get("type") or {}).get("families") or [])}
        return bool(want) and all(f.casefold() in want for f in families)
    if rule.get("id", "").startswith("CL-") or rule.get("category") == "color":
        want = {c for c in (_norm_hex(str(x)) for x in ((locks.get("palette") or {}).get("colors") or [])) if c}
        if not want or rule["kind"] not in ("text-regex", "css-regex", "html-regex", "count"):
            return False
        rx = re.compile(rule["pattern"])
        seen = False
        for p in site.scope(rule["where"]):        # every match, not only the evidence shown
            for m in rx.finditer(p.text):
                seen = True
                cs = _match_colors(p, m)
                if not cs or not all(c in want for c in cs):
                    return False
        return seen
    return False


def _packs(site_type: str) -> Set[str]:
    if site_type not in SITE_TYPES:
        raise ValueError("site_type must be one of %s" % ", ".join(SITE_TYPES))
    return {"core"} | ({site_type} if site_type != "other" else set())


MAX_REWORKED = 2


def _read_reworks(path: str) -> Set[str]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError) as e:
        raise ScanError("cannot read craft %s: %s" % (path, e))
    moves = d.get("moves") if isinstance(d, dict) else None
    if not isinstance(moves, list):
        raise ScanError("cannot read craft %s: moves is not a list" % path)
    out: Set[str] = set()
    for m in moves:
        if isinstance(m, dict) and m.get("built") is True and isinstance(m.get("reworks"), list):
            out.update(x for x in m["reworks"] if isinstance(x, str))
    return out


def _audit(site: Site, rules: dict, site_type: str, locks: Optional[dict], crawl: Optional[dict],
           reworks: Optional[Set[str]] = None) -> dict:
    packs = _packs(site_type)
    findings = []
    reworked: List[str] = []
    summary = {t: 0 for t in TIERS}
    for rule in rules.get("rules", []):
        if rule.get("pack") not in packs:
            continue
        count, fired, hits, families, note = _rule_hits(site, rule)
        if not fired:
            continue
        locked = _is_locked(rule, site, families, locks)
        findings.append({"id": rule["id"], "tier": rule["tier"], "category": rule.get("category", ""),
                         "title": rule.get("title", ""), "count": count, "locked": locked,
                         "evidence": _evidence(hits, note)})
        excusable = rule["tier"] != "broken" and int(rule.get("threshold", 1)) <= 1  # see --craft in the docstring
        if (not locked and excusable and reworks and rule["id"] in reworks and len(reworked) < MAX_REWORKED):
            findings[-1]["reworked"] = True
            reworked.append(rule["id"])
            continue
        if not locked and rule["tier"] in summary:
            summary[rule["tier"]] += 1
    audit = {"target": site.target, "site_type": site_type, "pages": site.pages,
             "files": [f.rel for f in site.files], "skipped": site.skipped,
             "summary": summary, "reworked": reworked, "findings": findings}
    if crawl is not None:
        audit["crawl"] = crawl
    return audit


# ---------------------------------------------------------------- inventory

_DECL = re.compile(r"(?<![\w-])([\w-]+)\s*:\s*([^;{}]+)")
_ARBITRARY_COLOR = re.compile(r"\[(#[0-9a-fA-F]{3,8})\]")
_RADIUS = re.compile(r"(?<![\w-])border(?:-(?:top|bottom)-(?:left|right))?-radius\s*:\s*([^;{}]+)", re.I)
_TW_RADIUS = re.compile(r"(?<![\w-])(?:[\w-]+:){0,6}(rounded(?:-[trblse]{1,2})?(?:-(?:none|sm|md|lg|xl|2xl|3xl|full|"
                        r"\[[^\]]+\]))?)(?![\w-])")
_KEYFRAMES = re.compile(r"@keyframes\s+[\w-]+", re.I)
_INFINITE = re.compile(r"(?i)\banimation(?:-iteration-count)?\s*:[^;{}]*\binfinite\b|(?<![\w-])(?:[\w-]+:){0,6}"
                       r"animate-(?:spin|ping|pulse|bounce)(?![\w-])|\brepeat\s*:\s*Infinity\b")
_REVEAL = re.compile(r"(?i)\bclass(?:Name)?\s*[=:]\s*[\"'`][^\"'`]*(?<![\w-])(?:reveal|fade-?up|fade-?in(?:-?up)?|"
                     r"slide-?up|animate-on-scroll|scroll-?reveal|aos-animate|in-?view)(?![\w-])|"
                     r"\bdata-(?:aos|reveal|animate|sr)\s*=|\bwhileInView\b")
_WORD = re.compile("[^\\W_]+(?:['" + RSQUO_RE + "-][^\\W_]+)*")
_JSX_HEADING = re.compile(r"<(h[1-6])\b[^>]*>(.*?)</\1\s*>", re.S | re.I)
_JSX_BUTTON = re.compile(r"<button\b[^>]*>(.*?)</button\s*>", re.S | re.I)
_JSX_PART = re.compile(r"<(section|footer|main|div|article|form|header|h[1-3])\b([^>]*)>", re.I)
_JSX_LINK = re.compile(r"<(a|Link|NavLink)\b([^>]*)>(.*?)</\1\s*>", re.S)
_ROLE_HINTS = (("heading", re.compile(r"(?i)\bh[1-6]\b|head|display|title|hero|serif")),
               ("code", re.compile(r"(?i)\bcode\b|\bpre\b|\bkbd\b|mono")),
               ("label", re.compile(r"(?i)label|eyebrow|kicker|tag|badge|caption|small|nav|button|btn")),
               ("body", re.compile(r"(?i)\bbody\b|\bhtml\b|:root|^\*$|sans|text|base|copy|main")))


def _plain_markup_text(s: str) -> str:
    return _collapse(html.unescape(re.sub(r"\{[^{}]*\}", " ", re.sub(r"<[^>]*>", " ", s))))


def _role(hint: str) -> str:
    for role, rx in _ROLE_HINTS:
        if rx.search(hint or ""):
            return role
    return "other"


def _add_unique(seq: List[str], value: str, limit: int = 300) -> None:
    if value and value not in seq and len(seq) < limit:
        seq.append(value)


def _inventory(site: Site) -> dict:
    # fonts
    fonts: Dict[str, dict] = {}
    for p, a, b, fam, src, hint in _font_hits(site.scope("all"), include_system=True):
        key = fam.casefold()
        entry = fonts.setdefault(key, {"family": fam, "roles": [], "source": ""})
        if src not in ("css", "tailwind") and not (entry["source"] and entry["source"] != "css"):
            entry["source"] = src
        elif not entry["source"]:
            entry["source"] = src
        if hint:
            role = _role(hint)
            if role not in entry["roles"]:
                entry["roles"].append(role)
    # colours and radii
    colors: Dict[str, int] = {}
    radii: Dict[str, int] = {}
    keyframes = infinite = 0
    class_ids = {id(p) for p in site.class_pieces()}
    for p in site.scope("css"):
        t = p.text
        if id(p) in class_ids:
            for m in _ARBITRARY_COLOR.finditer(t):
                c = _norm_hex(m.group(1))
                if c:
                    colors[c] = colors.get(c, 0) + 1
            for m in _TW_RADIUS.finditer(t):
                radii[m.group(1)] = radii.get(m.group(1), 0) + 1
        else:
            for m in _DECL.finditer(t):
                for c in _colors_in(m.group(2)):
                    colors[c] = colors.get(c, 0) + 1
            for m in _RADIUS.finditer(t):
                v = re.sub(r"\s*!\s*important\s*$", "", _collapse(m.group(1)), flags=re.I)
                radii[v] = radii.get(v, 0) + 1
            keyframes += len(_KEYFRAMES.findall(t))
        infinite += len(_INFINITE.findall(t))
    reveal = sum(len(_REVEAL.findall(f.text)) for f in site.files if not f.is_css)
    # words, headings, buttons, links, sections
    headings: List[str] = []
    buttons: List[str] = []
    sections: List[str] = []
    parts: List[dict] = []
    links: List[dict] = []
    seen_links = set()
    for f in site.files:
        if f.is_html:
            p = site.html_text(f)
            for h in p.headings:
                _add_unique(headings, h)
            for b in p.buttons:
                _add_unique(buttons, b)
            for s in _page_sections(p.parts, _menu_names(p.menu + p.links), first_page=not sections):
                _add_unique(sections, s, 60)
            for href, text in p.links:
                if (href, text) not in seen_links:
                    seen_links.add((href, text))
                    links.append({"href": href, "text": text})
        elif f.is_component:
            t = f.text
            for m in _JSX_HEADING.finditer(t):
                _add_unique(headings, _plain_markup_text(m.group(2)))
            for m in _JSX_BUTTON.finditer(t):
                _add_unique(buttons, _plain_markup_text(m.group(1)))
            for m in _JSX_PART.finditer(t):
                attrs = m.group(2)
                hm = _JSX_HEADING.search(t, m.end(), m.end() + 3000)
                parts.append({"tag": m.group(1), "label": _attr_value(attrs, "aria-label"), "id": _attr_value(attrs, "id"),
                              "class": _attr_value(attrs, "className") or _attr_value(attrs, "class"), "inside": None,
                              "heading": _plain_markup_text(hm.group(2)) if hm else "",
                              "contact": m.group(1) == "footer" and bool(re.search(r"mailto:|tel:", t[m.end():]))})
            for m in _JSX_LINK.finditer(t):
                tm = _LINK_TARGET.search(m.group(2))
                if not tm:
                    continue
                href = next((g for g in tm.groups()[1:] if g is not None), "").strip()
                text = _plain_markup_text(m.group(3))
                if (href, text) not in seen_links:
                    seen_links.add((href, text))
                    links.append({"href": href, "text": text})
    # the parts of components are named once every component is read: the menu is often in a file of its own
    for s in _page_sections([p for p in parts if p["tag"] in ("section", "footer") or p["id"]],
                            _menu_names((x["href"], x["text"]) for x in links), first_page=not sections):
        _add_unique(sections, s, 60)
    words = 0
    for p in site.scope("visible-text"):
        t = p.text[len("[article]"):] if p.text.startswith("[article]\n") else p.text
        words += len(_WORD.findall(t))
    forms = []
    for form in _find_forms(site):
        forms.append({"action": (form.attr("action") or "").strip(), "handler": form.handler_at})
    return {
        "fonts": list(fonts.values()),
        "colors": [{"hex": c, "uses": n} for c, n in sorted(colors.items(), key=lambda x: (-x[1], x[0]))],
        "radii": [{"value": v, "uses": n} for v, n in sorted(radii.items(), key=lambda x: (-x[1], x[0]))],
        "sections": sections,
        "headings": headings,
        "buttons": buttons,
        "word_count": words,
        "animations": {"keyframes": keyframes, "infinite": infinite, "reveal": reveal},
        "links": links[:500],
        "forms": forms,
    }


def _attr_value(attrs: str, name: str) -> str:
    m = re.search(r"""(?<![\w:@.-])%s\s*=\s*(?:"([^"]*)"|'([^']*)'|\{\s*["'`]([^"'`]*)["'`]\s*\})""" %
                  re.escape(name), attrs)
    return next((g for g in m.groups() if g is not None), "") if m else ""


# ---------------------------------------------------------------- public interface

def load_rules(path: str) -> dict:
    """Read detectors.json (or another rules file of the same shape)."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as e:
        raise ScanError("cannot read rules %s: %s" % (path, e))
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        raise ScanError("no rules list in %s" % path)
    return data


def _with_site(target: str, max_pages: int, use: Any) -> Any:
    """Load the site (a web address into a temporary folder, removed afterwards) and pass it to use."""
    target = str(target)
    if _is_url(target):
        # The crawl goes to a system temporary folder that is deleted after the scan: nothing stays outside the project.
        with tempfile.TemporaryDirectory(prefix="deslop-scan-") as work:
            return use(*_load(target, max_pages, work))
    return use(*_load(target, max_pages, None))


def scan(target: str, rules: dict, site_type: str = "other", locks: Optional[dict] = None,
         max_pages: int = 25) -> dict:
    """Audit a folder, a file or a web address against the rules; returns the audit.json shape.

    Raises ScanError when the target cannot be read or holds no page, stylesheet or script."""
    _packs(site_type)
    return _with_site(target, max_pages, lambda site, crawl: _audit(site, rules, site_type, locks, crawl))


def inventory(target: str, max_pages: int = 25) -> dict:
    """Fonts, colours, radii, sections, headings, buttons, words, animations, links and forms of a site."""
    return _with_site(target, max_pages, lambda site, _crawl: _inventory(site))


def _write_json(path: str, data: Any) -> None:
    out = Path(path)
    if out.parent and not out.parent.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    keep_private(out)


def main(argv: Optional[List[str]] = None) -> int:
    forgiving_console()
    ap = argparse.ArgumentParser(description="Scan a website for AI giveaways and record an inventory of its design.")
    ap.add_argument("target", help="a folder, a file, or a web address")
    ap.add_argument("--site-type", default="other", choices=SITE_TYPES)
    ap.add_argument("--rules", default=str(DEFAULT_RULES))
    ap.add_argument("--locks", help="an intake.json whose locks are kept")
    ap.add_argument("--out", help="write the audit here instead of printing it")
    ap.add_argument("--inventory", help="also write the inventory here")
    ap.add_argument("--max-pages", type=int, default=25)
    ap.add_argument("--craft", help="a craft.json whose built reworks are accepted, two at most")
    ap.add_argument("--fail-on", choices=("broken", "tell"))
    args = ap.parse_args(argv)
    try:
        rules = load_rules(args.rules)
        locks = None
        if args.locks:
            try:
                with open(args.locks, "r", encoding="utf-8") as fh:
                    intake = json.load(fh)
            except (OSError, ValueError) as e:
                raise ScanError("cannot read locks %s: %s" % (args.locks, e))
            locks = intake.get("locks") if isinstance(intake, dict) else None
            if locks is not None and not isinstance(locks, dict):
                raise ScanError("locks in %s is not an object" % args.locks)
        reworks = _read_reworks(args.craft) if args.craft else None

        def both(site: Site, crawl: Optional[dict]) -> Tuple[dict, Optional[dict]]:
            return _audit(site, rules, args.site_type, locks, crawl, reworks), (_inventory(site) if args.inventory else None)
        audit, inv = _with_site(args.target, args.max_pages, both)
        if args.out:
            _write_json(args.out, audit)
        if inv is not None:
            _write_json(args.inventory, inv)
    except (ScanError, OSError) as e:
        print("slop_scan: %s" % e, file=sys.stderr)
        return 2
    s = audit["summary"]
    line = "audit: %d broken, %d tell, %d soft, %d pages, %d files, %s" % (
        s["broken"], s["tell"], s["soft"], audit["pages"], len(audit["files"]), _skip_note(audit["skipped"]))
    if args.out:
        print(line + " -> " + args.out)
    else:
        print(json.dumps(audit, indent=2, ensure_ascii=True))
        print(line, file=sys.stderr)         # stdout stays one JSON document
    if args.fail_on:
        unread = [x for x in audit["skipped"] if x["reason"] != BUILD_REASON]
        if unread:
            print("slop_scan: --fail-on %s: not read, so not checked: %s" % (
                args.fail_on, "; ".join("%s (%s)" % (x["file"], x["reason"]) for x in unread)), file=sys.stderr)
            return 1
        worst = {"broken": ("broken",), "tell": ("broken", "tell")}[args.fail_on]
        if any(s[t] for t in worst):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
