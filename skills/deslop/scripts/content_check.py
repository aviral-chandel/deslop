#!/usr/bin/env python3
"""Honesty check for a rebuild: keep the originals, record the facts on a site, then
prove nothing real was lost and no number was invented.

  content_check.py backup SITE --to FOLDER
  content_check.py snapshot TARGET [--out PATH]
  content_check.py compare FACTS.json TARGET [--intake PATH] [--audit PATH] [--out PATH]
  content_check.py look DIRECTION.json SITE [--out PATH]

TARGET is a local folder or a single HTML file. `backup` copies the source of a site
and compares the copy file by file. It exits 0 only when FOLDER holds a complete copy;
one that is already complete is left alone, and one that is not (exit 2) is never
written over. What a full copy holds is kept beside it, in FOLDER-files.json. `look` exits 1 when the corners,
shadow or gradient of the confirmed direction are nowhere in the site's styles. Python 3.9+, standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from shapes import surface_look
from stage_base import forgiving_console, keep_private

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SKIP_DIRS = {"node_modules", ".git", ".deslop"}
BUILD_DIRS = {"dist", "build", "out", ".next"}
HTML_SUFFIXES = {".html", ".htm"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
KEYS = ("links", "emails", "phones", "headings", "images", "numbers")

_NUM = r"\d+(?:[,.]\d+)*"
# A number is a figure with a sign, symbol or suffix, or a figure followed by one word of letters.
NUMBER_RE = re.compile(
    r"(?<![\w.,])(?:"
    r"(?:Rs\.?|INR|EUR|USD|GBP|[$\u20ac\u00a3\u20b9\u00a5])\s?" + _NUM + r"(?:[kKmMbB](?![A-Za-z]))?"
    r"|(?P<word>(?P<fig>" + _NUM + r"[kKmMbB]?)\s+(?P<w>[^\W\d_]+))"
    r"|" + _NUM + r"[kKmMbB]?\+"
    r"|" + _NUM + r"\s?%"
    r"|" + _NUM + r"[kKmMbBxX](?![A-Za-z0-9])"
    r")"
)
PHONE_RE = re.compile(r"(?<![\w.+])\+?\(?\d[\d\s.()\-]{5,}\d(?![\w])")
_DATE_RE = re.compile(r"^(?:\d{4}[-./]\d{1,2}[-./]\d{1,2}|\d{1,2}[-./]\d{1,2}[-./]\d{2,4}|\d{4}\s?-\s?\d{4})$")


def norm_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    return ("+" if raw.strip().startswith("+") else "") + digits


def _is_list(raw: str) -> bool:
    """A run of years or short numbers ("2021 2022 2023", "1 2 3 4 5 6 7 8") and not a phone number. Groups of
    two or three digits are how many countries write a phone, so without one of these signs they stay one."""
    groups = re.findall(r"\d+", raw)
    if raw.startswith("+") or len(groups) < 2:
        return False
    years = [g for g in groups if re.fullmatch(r"(?:19|20)\d\d", g)]
    if years:
        return all(g in years or len(g) <= 2 for g in groups)
    short = all(len(g) <= 3 and g[0] != "0" for g in groups)
    return short and (any(len(g) == 1 for g in groups) or all(g.endswith("0") for g in groups))


def _phones_in(text: str) -> List[str]:
    found = []
    for m in PHONE_RE.finditer(text):
        raw = m.group(0).strip()
        n = len(re.sub(r"\D", "", raw))
        if n < 8 or n > 15 or _DATE_RE.match(raw):
            continue
        if re.fullmatch(r"\d+\.\d+", raw) or _is_list(raw):
            continue
        found.append(raw)
    return found


YEAR_RE = re.compile(r"(?<![\d.,])(?:19|20)\d\d(?![\d]|[.,]\d)")


def _key(m) -> str:
    """Match key: a sign form is the figure plus sign; a year before a word is the year alone."""
    if m.group("word"):
        fig = m.group("fig").lower().replace(",", "")
        if re.fullmatch(r"(?:19|20)\d\d", fig):
            return fig
        w = m.group("w").lower()
        if len(w) > 2 and w.endswith("s"):
            w = w[:-1]
        return fig + " " + w
    k = re.sub(r"[\s,]", "", m.group(0).lower())
    return re.sub(r"^rs\.", "rs", k)


def extract_numbers(text: str) -> List[tuple]:
    """Return (text as written, match key) for every number in visible text."""
    for raw in _phones_in(text):
        text = text.replace(raw, " ")
    return [(m.group(0).strip(), _key(m)) for m in NUMBER_RE.finditer(text)]


_WORD_OR_STOP = re.compile(r"[^\W\d_]+(?:[-'\u2019][^\W\d_]+)*|[^\s\w]|\d+")
_BEFORE_NOUN = frozenset("of the our my your their these".split())
_PHRASE_ENDS = frozenset(
    "a an the our my your his her its their this that these those who which where when while since in on at of for from with by "
    "to into over under across per every each and or but than as is are was were be been has have had so we i you they it he she "
    "worldwide globally today already served shipped delivered helped".split())
_PLURALS = frozenset("people men women children".split())


def _counted(rest: str) -> str:
    """What a figure counts, from the words after it: "happy customers trust us" gives "customers". It is the first
    plural in the phrase, or else the phrase's last word. "" when no noun follows."""
    phrase: List[str] = []
    for m in _WORD_OR_STOP.finditer(rest):
        word = m.group(0)
        low = word.casefold()
        if not phrase and low in _BEFORE_NOUN:
            continue
        starts_new = bool(phrase) and word[0].isupper() and phrase[-1][0].islower()  # the next heading or sentence
        if not word[0].isalpha() or low in _PHRASE_ENDS or starts_new or len(phrase) == 5:
            break
        phrase.append(word)
        if low in _PLURALS or re.search(r"[^sui]s$", low):
            return low
    return phrase[-1].casefold() if phrase else ""


def _counts(text: str) -> List[Tuple[str, str]]:
    """(match key, figure and what it counts) for every figure followed by a word."""
    for raw in _phones_in(text):
        text = text.replace(raw, " ")
    return [(_key(m), "%s %s" % (m.group("fig").lower().replace(",", ""), _counted(text[m.start("w"):m.start("w") + 120])))
            for m in NUMBER_RE.finditer(text) if m.group("word")]


def key_of(number: str) -> str:
    m = NUMBER_RE.match(number.strip())
    return _key(m) if m else _collapse(number).lower()


def _key_set(text: str) -> set:
    keys = {k for _, k in extract_numbers(text)}
    keys |= {m.group(0) for m in YEAR_RE.finditer(text)}
    return keys


EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
URL_RE = re.compile(r"""(?:https?://|mailto:|tel:)[^\s"'<>)\]]+""", re.IGNORECASE)
HREF_RE = re.compile(r"""href\s*=\s*(["'])(.*?)\1""", re.IGNORECASE | re.DOTALL)


def _collapse(s: str) -> str:
    return " ".join(s.split())


def _squash(s: str) -> str:
    return re.sub(r"\s+", "", s)


def _add(lst: List[str], value: str) -> None:
    if value and value not in lst:
        lst.append(value)


class _Scan(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: List[str] = []
        self.emails: List[str] = []
        self.phones: List[str] = []
        self.headings: List[str] = []
        self.images: List[str] = []
        self.chunks: List[str] = []
        self._hidden = 0
        self._head: Optional[List[str]] = None

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag in ("script", "style"):
            self._hidden += 1
        elif tag == "a" and "href" in a:
            self._link(a["href"].strip())
        elif tag == "img" and a.get("src", "").strip():
            _add(self.images, a["src"].strip())
        elif tag in HEADINGS:
            self._head = []

    def handle_startendtag(self, tag, attrs):
        if tag in ("script", "style"):
            return
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._hidden:
            self._hidden -= 1
        elif tag in HEADINGS and self._head is not None:
            _add(self.headings, _collapse(" ".join(self._head)))
            self._head = None

    def handle_data(self, data):
        if self._hidden:
            return
        self.chunks.append(data)
        if self._head is not None:
            self._head.append(data)

    def _link(self, href: str) -> None:
        low = href.lower()
        if not href or href.startswith("#") or low.startswith("javascript:"):
            return
        _add(self.links, href)
        if low.startswith("mailto:"):
            _add(self.emails, href[7:].split("?")[0].strip())
        elif low.startswith("tel:"):
            _add(self.phones, norm_phone(href[4:]))


def _html_files(target: Path) -> List[Path]:
    if target.is_file():
        return [target]
    skip = set(SKIP_DIRS)
    if (target / "src").is_dir():
        skip |= BUILD_DIRS
    found: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(str(target)):
        dirnames[:] = sorted(d for d in dirnames if d not in skip)
        for name in sorted(filenames):
            if Path(name).suffix.lower() in HTML_SUFFIXES:
                found.append(Path(dirpath) / name)
    return found


def facts(target: str) -> dict:
    """Record the links, emails, phones, headings, images, numbers and visible text."""
    path = Path(target)
    if not path.exists():
        raise FileNotFoundError("not found: %s" % target)
    out: Dict[str, list] = {k: [] for k in KEYS}
    texts: List[str] = []
    for f in _html_files(path):
        scan = _Scan()
        scan.feed(f.read_text(encoding="utf-8", errors="replace"))
        scan.close()
        text = _collapse(" ".join(scan.chunks))
        texts.append(text)
        for key in ("links", "emails", "phones", "headings", "images"):
            for v in getattr(scan, key):
                _add(out[key], v)
        for m in EMAIL_RE.findall(text):
            _add(out["emails"], m)
        for raw in _phones_in(text):
            _add(out["phones"], norm_phone(raw))
        for num, _k in extract_numbers(text):
            _add(out["numbers"], num)
    out["text"] = _collapse(" ".join(texts))  # type: ignore[assignment]
    return out


def compare(
    before: dict,
    after: dict,
    proof: Optional[List[dict]] = None,
    protected: Optional[List[str]] = None,
    allowed_lost: Optional[List[str]] = None,
) -> dict:
    """Report what was lost, which numbers are new and unbacked, and which protected text changed."""
    allowed = set(allowed_lost or [])
    allowed |= {a.split(":", 1)[1] for a in allowed if a.lower().startswith("mailto:")}
    allowed |= {norm_phone(a[4:]) for a in allowed if a.lower().startswith("tel:")}
    lost = {k: [v for v in before.get(k, []) if v not in after.get(k, [])] for k in KEYS if k != "numbers"}
    claims = " ".join(str(p.get("claim", "")) for p in (proof or []))
    known = _key_set(before.get("text", "")) | _key_set(claims) | {key_of(n) for n in before.get("numbers", [])}
    # "500 happy customers" may become "500 customers": the same figure, still about the same thing
    counted = {c for text in (before.get("text", ""), claims) for _, c in _counts(text) if not c.endswith(" ")}
    now: Dict[str, List[str]] = {}
    for key, count in _counts(after.get("text", "")):
        now.setdefault(key, []).append(count)

    def reworded(number: str) -> bool:
        counts = now.get(key_of(number))
        return bool(counts) and all(c in counted for c in counts)

    new_numbers = [n for n in after.get("numbers", []) if key_of(n) not in known and not reworded(n)]
    b_text, a_text = _squash(before.get("text", "")), _squash(after.get("text", ""))
    changed = []
    for p in protected or []:
        q = _squash(p)
        if q and q in b_text and q not in a_text:
            changed.append(p)
    hard_lost = [v for k in ("links", "emails", "phones") for v in lost[k] if v not in allowed]
    return {
        "lost": lost,
        "new_claims": {"numbers": new_numbers},
        "protected_changed": changed,
        "ok": not (hard_lost or new_numbers or changed),
    }


def _broken_links(audit: dict) -> List[str]:
    found: List[str] = []
    for finding in audit.get("findings", []):
        if finding.get("tier") != "broken":
            continue
        for ev in finding.get("evidence", []):
            ex = ev.get("excerpt", "") or ""
            for m in HREF_RE.findall(ex):
                _add(found, m[1].strip())
            for m in URL_RE.findall(ex):
                _add(found, m.rstrip(".,;"))
    return [x for x in found if x and not x.startswith("#") and not x.lower().startswith("javascript:")]


# ---------------------------------------------------------------- the originals

NEVER_COPIED = {"node_modules", ".git", ".deslop", ".claude", ".next"}  # made by a tool, or not the site


class BackupError(ValueError):
    """There is no complete backup."""


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _source_files(site: Path, own: List[Path]) -> Tuple[List[str], List[str]]:
    """The files of a site's source as relative paths, and what is left out. dist/, build/ and out/ are build output
    beside a src/ or a package.json; on a hand-made site they are pages like any other. `own` are the backup's paths."""
    files: List[str] = []
    left: List[str] = []

    def stop(exc: OSError) -> None:  # a folder that cannot be read would be missing from the copy without a word
        raise exc

    for dirpath, dirnames, filenames in os.walk(str(site), onerror=stop):
        here = Path(dirpath)
        built = "package.json" in filenames or "src" in dirnames
        keep = []
        for name in sorted(dirnames):
            p = here / name
            rel = p.relative_to(site).as_posix()
            if p in own or name == ".deslop":
                continue
            if name in NEVER_COPIED or (built and name in BUILD_DIRS):
                left.append(rel + "/")
            elif p.is_symlink():
                left.append(rel + "/ (a link)")
            else:
                keep.append(name)
        dirnames[:] = keep
        for name in sorted(filenames):
            p = here / name
            rel = p.relative_to(site).as_posix()
            if p in own or name in NEVER_COPIED:
                continue
            if p.is_symlink() and site not in p.resolve().parents:
                left.append(rel + " (a link that leads out of the site)")
            elif p.is_file():
                files.append(rel)
            elif p.is_symlink():
                left.append(rel + " (a link to nothing)")
    return files, left


def _some(names: List[str], most: int = 12) -> str:
    return ", ".join(names[:most]) + (" and %d more" % (len(names) - most) if len(names) > most else "")


def _check_backup(to: Path, want: Dict[str, str]) -> None:
    """Raise BackupError unless every file in `want` (path to digest) is in the backup, unchanged."""
    missing = [rel for rel in want if not (to / rel).is_file()]
    changed = [rel for rel in want if rel not in missing and _digest(to / rel) != want[rel]]
    if missing or changed:
        raise BackupError("%s is not a complete backup.%s%s Nothing was copied or overwritten. If the site has not been edited "
                          "yet, move that folder and %s-files.json away and run this again. If it has, stop and tell the owner."
                          % (to, " Missing: %s." % _some(missing) if missing else "",
                             " Not the same as the original: %s." % _some(changed) if changed else "", to.name))


def backup(site_folder: str, to_folder: str) -> str:
    """Copy the source of a site into a folder, once, and return what was done. Raises BackupError or OSError
    when there is no complete copy there at the end."""
    site, to = Path(site_folder).resolve(), Path(to_folder).resolve()
    if not site.is_dir():
        raise BackupError("no such folder: %s" % site_folder)
    if to == site or to in site.parents:
        raise BackupError("--to must be a folder of its own, such as %s" % (site / ".deslop" / "before"))
    record = to.with_name(to.name + "-files.json")
    if record.is_file():
        done = _load(str(record))
        _check_backup(to, done["files"])
        return "%s already holds a complete backup of %d files, made %s: left alone" % (to, len(done["files"]), done["made"])
    files, left = _source_files(site, [to, record])
    if not files:
        raise BackupError("there are no files to copy in %s" % site)
    held = to.exists() and (not to.is_dir() or any(to.iterdir()))
    want = {rel: _digest(site / rel) for rel in files}
    if not held:
        try:
            to.mkdir(parents=True, exist_ok=True)
            keep_private(to)
            for rel in files:
                (to / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(site / rel), str(to / rel))
            _check_backup(to, want)
        except (OSError, BackupError):
            shutil.rmtree(str(to), ignore_errors=True)  # half a copy must not pass for a backup
            raise
    _check_backup(to, want)
    record.write_text(json.dumps({"made": date.today().isoformat(), "files": want}, indent=1) + "\n", encoding="utf-8")
    keep_private(record)
    return "%s %d files %s %s and compared each one%s" % (
        "found" if held else "copied", len(files), "in" if held else "to", to, ". Left out: %s" % _some(left) if left else "")


CSS_SUFFIXES = {".css", ".scss", ".sass", ".less"}
STYLE_SUFFIXES = CSS_SUFFIXES | HTML_SUFFIXES | {".js", ".jsx", ".ts", ".tsx", ".mjs", ".vue", ".svelte", ".astro"}
# Every value is read up to a fixed length, so an odd file cannot make a pattern run for hours.
_VAR_DEF = re.compile(r"(?<![\w-])(--[\w-]+|\$[\w-]+)\s*:\s*([^;}]{1,600})|[\"'](--[\w-]+)[\"']\s*:\s*[\"'`]([^\"'`]{1,600})")
_VAR_USE = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,([^()]*(?:\([^()]*\)[^()]*)*))?\)|(\$[\w-]+)")
_RADIUS = re.compile(r"(?<![\w-])(border-(?:[a-z]+-){0,2}radius|border(?:[A-Z][a-z]+){0,2}Radius)\s*:\s*([^;}]{1,200})")
_SHADOW = re.compile(r"(?<![\w-])(box-shadow|boxShadow)\s*:\s*([^;}]{1,600})|drop-shadow(\()([^;}]{1,200})")
_BACKGROUND = re.compile(r"(?<![\w-])(background(?:-image|Image)?)\s*:\s*([^;}]{1,600})")
_LENGTH = re.compile(r"(?<![\w.#-])-?(\d*\.?\d+)(px|rem|em)?(?![\w.%])")
_COLOUR = re.compile(r"\b(?:rgba?|hsla?|color-mix|oklch|oklab|lab|lch|color)\([^()]*\)")
_GRADIENT = re.compile(r"(?<![\w-])(?:linear|radial|conic)-gradient\(")
_CLIPPED = re.compile(r"background-?clip\s*:\s*[\"']?text", re.I)
_CLASSES = re.compile(r"""(?:class|className)\s*=\s*\{?["'`]([^"'`]*)|@apply\s+([^;}@]+)""")
_TW_RADIUS = re.compile(r"(?<![\w-])rounded(?:-[a-z]{1,2})?-(?:lg|xl|[234]xl|\[\d+(?:px|rem)\])(?![\w-])")
_TW_SHADOW = re.compile(r"(?<![\w-])(?:drop-)?shadow-(?:sm|md|lg|xl|2xl|\[[^\]\s]{1,200}\])(?![\w-])")
_TW_GRADIENT = re.compile(r"(?<![\w-])bg-(?:gradient-to|linear|radial)-")
# A name of the project's own, such as rounded-card, is believed only inside a class attribute.
_OWN_RADIUS = re.compile(r"(?<![\w-])rounded-(?!(?:none|full|xs|sm|md|[a-z]{1,2})(?![\w-]))[a-z]{3,}(?![\w-])")
_OWN_SHADOW = re.compile(r"(?<![\w-])shadow(?:-(?!(?:none|inner|inset)(?![\w-]))[a-z][\w-]*)?(?![\w-])")


def _sizes(value: str) -> List[float]:
    return [float(n) * (16 if unit in ("rem", "em") else 1) for n, unit in _LENGTH.findall(value)]


def _without_comments(text: str) -> str:
    for start, end in (("/*", "*/"), ("<!--", "-->")):
        parts, at = [], 0
        while True:
            a = text.find(start, at)
            b = text.find(end, a + len(start)) if a >= 0 else -1
            if b < 0:
                break
            parts.append(text[at:a])
            at = b + len(end)
        text = " ".join(parts + [text[at:]])
    return re.sub(r"(?m)^[ \t]*//[^\n]*", "", text)


def _style_text(site: Path) -> Tuple[str, str]:
    """All the text that can style the site, and the part of it that is not a stylesheet."""
    every, markup = [], []
    for rel in _source_files(site, [])[0]:
        suffix = Path(rel).suffix.lower()
        if suffix in STYLE_SUFFIXES:
            text = _without_comments((site / rel).read_text(encoding="utf-8", errors="replace"))
            every.append(text)
            if suffix not in CSS_SUFFIXES:
                markup.append(text)
    return "\n".join(every), "\n".join(markup)


def _used_look(css: str, markup: str) -> dict:
    """What the styles do: the largest corner that is no circle and no pill, a blurred or a hard shadow, a fading background."""
    last = {a or c: b or d for a, b, c, d in _VAR_DEF.findall(css)}
    first = {a or c: b or d for a, b, c, d in reversed(_VAR_DEF.findall(css))}

    def plain(value: str) -> str:  # a theme or a narrow screen may set a variable again, so both ends are read
        return ", ".join(dict.fromkeys((filled(value, first), filled(value, last))))

    def filled(value: str, names: Dict[str, str]) -> str:  # with the variables, or else their fallbacks
        for _ in range(6):
            value, n = _VAR_USE.subn(lambda m: names.get(m.group(1) or m.group(3), m.group(2) or ""), value)
            value = value[:2000]
            if not n:
                break
        return value

    def given(name: str, value: str) -> str:  # in a script the value ends at its quote or at the comma
        if name in ("boxShadow",) or name.endswith("Radius"):
            quoted = re.match(r"([\"'`])(.*?)\1", value, re.S)
            value = quoted.group(2) if quoted else value.split(",")[0]
        return plain(value)

    radius = 0.0
    for name, raw in _RADIUS.findall(css):
        value = given(name, raw)
        known = [s for s in _sizes(value) if s < 100]
        set_elsewhere = "${" in raw or (name.endswith("Radius") and re.match(r"[A-Za-z_][\w.]*$", value.strip()))
        radius = max([radius, 8.0 if set_elsewhere else 0.0] + known)
    soft = solid = False
    for name, box, _, drop in _SHADOW.findall(css):
        for layer in re.split(r",(?![^()]*\))", _COLOUR.sub(" ", given(name, box or drop))):
            sizes = _sizes(layer)
            soft |= len(sizes) > 2 and sizes[2] > 0
            solid |= len(sizes) > 1 and any(sizes[:2]) and not any(sizes[2:3])

    def rule_at(at: int) -> Tuple[str, str]:  # the selector and the body around a position
        a, b = css.rfind("{", max(0, at - 4000), at), css.find("}", at, at + 4000)
        start = max(css.rfind(c, max(0, a - 300), max(a, 0)) for c in "{};")
        return css[start + 1:max(a, 0)].strip(), css[max(a, 0):b if b >= 0 else at + 4000]

    clipped = {rule_at(m.start())[0] for m in _CLIPPED.finditer(css)} - {""}
    fades = False
    for m in _BACKGROUND.finditer(css):
        if not fades and _GRADIENT.search(plain(m.group(2))):
            selector, body = rule_at(m.start())
            fades = selector not in clipped and not _CLIPPED.search(body)
    for m in _TW_GRADIENT.finditer(markup):
        a = max(markup.rfind(q, max(0, m.start() - 500), m.start()) for q in "\"'`")
        fades = fades or "bg-clip-text" not in re.split(r"[\"'`]", markup[a + 1:m.start() + 500])[0]
    classes = " ".join(a or b for a, b in _CLASSES.findall(css))
    words = markup + " " + classes
    if _TW_RADIUS.search(words) or _OWN_RADIUS.search(classes):
        radius = max(radius, 8.0)
    elif re.search(r"(?<![\w-])rounded-md(?![\w-])", words):
        radius = max(radius, 6.0)
    return {"radius": radius, "soft": soft or bool(_TW_SHADOW.search(words) or _OWN_SHADOW.search(classes)), "solid": solid, "gradient": fades}


def look(direction_file: str, site_folder: str) -> dict:
    """Is the surface the owner confirmed on the built site? Only what is missing is reported, never what is extra."""
    path, site = Path(direction_file), Path(site_folder)
    if not site.is_dir():
        raise FileNotFoundError("not a folder: %s" % site_folder)
    pick = (_load(str(path)).get("picks") or {}).get("surface")
    if not pick:
        return {"ok": True, "surface": None, "missing": []}  # locked or kept: the owner's own stays
    beside = path.with_name("candidates.json")
    options = {o["id"]: o for o in _load(str(ASSETS / "pools.json"))["options"] + (_load(str(beside)) if beside.is_file() else [])}
    if pick not in options:
        raise ValueError("%s names %s, which is not in the pools or candidates.json" % (path.name, pick))
    spec = dict(options[pick]["spec"])
    drawn = options.get("surface.%s" % spec.get("draw_as"), {}).get("spec", {})  # the board filled the gaps of a reference from it
    asked = surface_look({k: spec.get(k, drawn.get(k)) for k in ("radius_px", "shadow", "gradient")})
    used = _used_look(*_style_text(site.resolve()))
    where = " Give it to something the page does have: a panel, a field, a chart bar, the contact block."
    missing = []
    if asked["radius"] >= 6 and used["radius"] < min(asked["radius"], 8):
        missing.append("rounded corners: the direction has %g px and nothing on the site is rounded like that.%s" % (asked["radius"], where))
    if asked["shadow"] and not used[asked["shadow"]]:
        missing.append("%s shadow: the direction has one and nothing on the site casts it.%s" % (asked["shadow"], where))
    if asked["gradient"] and not used["gradient"]:
        missing.append("gradient: the direction has one and no background on the site fades.%s" % where)
    return {"ok": not missing, "surface": pick, "missing": missing}


def _dump(data: dict, out: Optional[str]) -> None:
    text = json.dumps(data, indent=2, ensure_ascii=False)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text + "\n", encoding="utf-8")
        keep_private(Path(out))
    else:
        print(text)


def _load(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv: Optional[List[str]] = None) -> int:
    forgiving_console()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backup", help="copy the site's source before the first edit, and check the copy")
    b.add_argument("site")
    b.add_argument("--to", required=True, help="where the originals go, normally SITE/.deslop/before")
    s = sub.add_parser("snapshot")
    s.add_argument("target")
    s.add_argument("--out")
    c = sub.add_parser("compare")
    c.add_argument("facts")
    c.add_argument("target")
    c.add_argument("--intake")
    c.add_argument("--audit")
    c.add_argument("--out")
    k = sub.add_parser("look", help="check that the confirmed corners, shadow and gradient are on the site")
    k.add_argument("direction")
    k.add_argument("site")
    k.add_argument("--out")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        if args.cmd == "backup":
            print(backup(args.site, args.to))
            return 0
        if args.cmd == "snapshot":
            _dump(facts(args.target), args.out)
            return 0
        if args.cmd == "look":
            result = look(args.direction, args.site)
            _dump(result, args.out)
            for line in result["missing"]:
                print(line, file=sys.stderr)
            return 0 if result["ok"] else 1
        before = _load(args.facts)
        after = facts(args.target)
        proof = protected = allowed = None
        if args.intake:
            intake = _load(args.intake)
            proof, protected = intake.get("proof"), intake.get("must_keep")
        if args.audit:
            allowed = _broken_links(_load(args.audit))
        result = compare(before, after, proof=proof, protected=protected, allowed_lost=allowed)
        _dump(result, args.out)
        return 0 if result["ok"] else 1
    except (OSError, ValueError, AttributeError, TypeError, KeyError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
