"""What the scripts share: the private folder, the console, and for the two stages of the stepper replies,
errors, JSON files and the pictures in refs/."""
from __future__ import annotations

import html
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Optional, Tuple

Answer = Tuple[int, Dict[str, Any]]  # what a route returns: a status and a JSON body
Route = Callable[[Any], Answer]

STEPS = ["Found", "About", "Taste", "References", "Structure", "Moodboards", "Direction"]
STAGE_STEPS = {"intake": STEPS[:5], "boards": STEPS[5:]}

IMAGE_KINDS = (  # (magic test, suffixes the saved name may end with, content type)
    (lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"), (".png",), "image/png"),
    (lambda b: b.startswith(b"\xff\xd8\xff"), (".jpg", ".jpeg"), "image/jpeg"),
    (lambda b: len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP", (".webp",), "image/webp"),
    (lambda b: b[:6] in (b"GIF87a", b"GIF89a"), (".gif",), "image/gif"),
)
REF_FILE = re.compile(r"^refs/[A-Za-z0-9][A-Za-z0-9.-]*$")


PRIVATE_FOLDER = ".deslop"


def keep_private(path: Path) -> None:
    """Call it when something was or will be written at `path`. A .deslop folder there holds the owner's private
    answers, so it gets a .gitignore that keeps all of it out of git, unless it has one."""
    path = Path(os.path.abspath(str(path)))
    for folder in (path, *path.parents):
        if folder.name == PRIVATE_FOLDER:
            ignore = folder / ".gitignore"
            if folder.is_dir() and not ignore.exists():
                ignore.write_text("*\n", encoding="utf-8")
            return


def forgiving_console() -> None:
    """A name the console cannot print ("\u0141ukasz" on many Windows ones) comes out as "?", not as a crash."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")


class SetupError(Exception):
    """The stepper cannot start: a usage or read problem (exit 2)."""


class Reply(Exception):
    """Ends a request early with a status and a JSON body."""

    def __init__(self, code: int, body: Dict[str, Any]):
        super().__init__(code)
        self.code = code
        self.body = body


def as_dict(v: Any) -> Dict[str, Any]:
    return v if isinstance(v, dict) else {}


def clean_text(v: Any) -> str:
    return v.strip() if isinstance(v, str) else ""


def read_json(path: Path, required: bool = False) -> Any:
    if not path.is_file():
        if required:
            raise SetupError("missing %s" % path)
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise SetupError("cannot read %s: %s" % (path, exc))


def write_json(path: Path, data: Any) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(path))
    keep_private(path)


def _quoted(text: str) -> str:
    if len(text) > 90:
        text = text[:90].rsplit(" ", 1)[0].rstrip(" .,;:") + "..."
    return "\u201c%s\u201d" % text


def finding_example(rule: str, evidence: Any, fonts: Iterable[str] = ()) -> str:
    """One thing from the owner's own site that a finding is about, in words they can recognise: the text or
    the link on the page, a font (of `fonts`, the ones the rule is about), a colour, what the code calls that part,
    or else the file and the line. "" without evidence."""
    first = as_dict(evidence[0]) if isinstance(evidence, list) and evidence else {}
    excerpt = " ".join(clean_text(first.get("excerpt")).split())
    if not excerpt:
        return ""
    if excerpt == "not found in this file":
        return "on the page %s" % clean_text(first.get("file"))
    if rule == "TY-01":
        named = [m.replace("+", " ").strip() for m in re.findall(r"(?:family=|font-family\s*:\s*[\"']?)([A-Za-z][A-Za-z0-9+ -]*)", excerpt)]
        if named:
            return next((f for f in named if f.casefold() in (x.casefold() for x in fonts)), named[0])
    if rule == "FN-02":
        m = re.search(r"<a\b[^>]*href=[\"']?#[^>]*>(.*?)(?:</a>|$)", excerpt)
        words = _page_text(m.group(1)) if m else ""
        if words:
            return "the link " + _quoted(words)
    if rule.startswith("CL-"):
        m = re.search(r"#[0-9a-fA-F]{3,6}\b", excerpt)
        if m:
            return "the colour " + m.group(0)
    markup = "<" in excerpt or clean_text(first.get("file")).endswith((".css", ".js")) or "{" in excerpt
    if not markup:
        return _quoted(excerpt)
    words = _page_text(excerpt) if "<" in excerpt else ""
    if words:
        return _quoted(words)
    m = re.search(r"(?:class|className|id)=[\"']([\w-]+)", excerpt) or re.search(r"@keyframes\s+([\w-]+)", excerpt) \
        or re.search(r"[.#]([A-Za-z][\w-]*)[^{};]*\{", excerpt)
    called = re.sub(r"(?<=[a-z])(?=[A-Z])|[-_]+", " ", m.group(1)).strip().lower() if m else ""
    if re.fullmatch(r"[a-z ]{4,}", called):
        return "the part called " + _quoted(called)
    return "on line %s of %s" % (first.get("line"), clean_text(first.get("file")))


def _page_text(markup: str) -> str:
    """The words a visitor reads in a piece of a page."""
    text = re.sub(r"<[^>]*(?:>|$)", " ", markup.partition(">")[2] if markup.find(">") < markup.find("<") else markup)
    return " ".join(html.unescape(text).split())


def image_kind(raw: bytes) -> Optional[Tuple[Tuple[str, ...], str]]:
    """The suffixes and the content type of a picture, or None for anything that is not one."""
    for test, suffixes, ctype in IMAGE_KINDS:
        if test(raw):
            return suffixes, ctype
    return None


def saved_picture(d: Path, f: Any) -> bool:
    """True for a file inside refs/ with the kind of name the stepper gives pictures."""
    if not (isinstance(f, str) and REF_FILE.match(f)):
        return False
    path = d / f
    return path.resolve().parent == (d / "refs").resolve() and path.is_file()
