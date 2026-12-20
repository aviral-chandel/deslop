#!/usr/bin/env python3
"""Draws the craft step's big ideas and details, checks the crafted site, and records it in the craft ledger.

    python3 craft.py draw --dir PATH [--site PATH] [--out PATH] [--pool PATH] [--ledger PATH] [--seed N] [--again]
    python3 craft.py verify SITE --craft PATH [--before FOLDER] [--out PATH] [--pool PATH]
    python3 craft.py commit --craft PATH [--ledger PATH] [--project NAME]
    python3 craft.py show --craft PATH [--pool PATH]

`draw` reads intake.json, taste.json and direction.json in --dir (the site's
.deslop folder), the pool assets/craft.json and the craft ledger, and writes
--dir/craft.json unless --out names another file. --site is the folder that
holds --dir unless given. It will not draw over a craft file with work on it
(a picked big idea or a review) unless --again is given.
`verify` checks the crafted site against the rules of step 9; --before is the
before-craft folder beside the craft file unless given. Every drawn detail must be
in the library (--pool) and rework no giveaway its library entry does not. It judges only what the
craft step changed or added: a file the same as its copy in --before, and
third-party code (a vendor/ folder, a file that opens with a /*! licence banner),
still tell it which classes hold text but are not judged. Tailwind utilities,
cn()/clsx() strings, CSS modules and framer-motion props are read by pattern;
what is put together at run time is not, and a note says so. Lines starting
"note:" say what was left out; they are not problems.
`commit` adds the finished craft file to the ledger: the folder's name, the
seed, the picked big idea and the built details, nothing in the owner's words.
The ledger is ~/.claude/deslop/craft-ledger.jsonl unless --ledger says otherwise.
`show` prints the full library entries of what was drawn (big ideas, details
and spares), so the whole library never has to be read.

Exit 0 on success, 1 when verify finds a problem, 2 on a usage or read problem
(including a craft file with a field missing or mistyped). Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import secrets
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from content_check import BUILD_DIRS
from draw import NO_MOTION, _motion_allowed, _site_pages, fit
from shapes import (INTENSITIES, MOTION_KINDS, SITE_TYPES, TRAITS, validate_craft, validate_direction, validate_intake,
                    validate_taste)
from stage_base import forgiving_console, keep_private, write_json

ASSETS = Path(__file__).resolve().parent.parent / "assets"
DEFAULT_POOL = ASSETS / "craft.json"
DEFAULT_LEDGER = "~/.claude/deslop/craft-ledger.jsonl"
COUNT = {"calm": 3, "balanced": 5, "bold": 7}      # details to build
LOUD_MAX = {"calm": 0, "balanced": 1, "bold": 2}   # of them loud, spares counted
PER_AREA = 2                                       # details from one area, spares counted
SPARES = 2
LOUD_LEAN = 0.5  # a loud detail only for an owner whose energy or tradition score is at least this
CONCEPTS = 3                                       # big ideas, each from another family
LEDGER_WINDOW = 5                                  # projects whose details and big idea are not drawn again
NEEDS = ("photo", "figure", "multi")
GROWTH_LIMIT = 30 * 1024                           # bytes of script the craft step may add

HTML_SUFFIXES = {".html", ".htm"}
TEMPLATE_SUFFIXES = {".njk", ".liquid", ".hbs", ".handlebars", ".ejs", ".erb", ".twig", ".php"}
BLOCK_SUFFIXES = HTML_SUFFIXES | {".vue", ".svelte", ".astro"} | TEMPLATE_SUFFIXES   # markup with <style> and <script> blocks
CSS_SUFFIXES = {".css", ".scss", ".less"}
SCRIPT_SUFFIXES = {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx"}
GROWTH_SUFFIXES = {".js", ".mjs", ".jsx", ".ts", ".tsx"}
VENDOR_DIRS = {"vendor", "vendors", "third-party", "third_party"}
NOT_A_PAGE = re.compile(r"^(?:40\d|50\d)\.html?$", re.I)   # an error page does not make a site multi-page
# A file name starts where a run of name characters starts: linear time, also over a long base64 picture.
IMAGE_REF = re.compile(r"(?i)(?<![\w%@~+-])([\w%@~+-]+)\.(?:jpe?g|png|webp|avif)(?![\w-])")
NOT_A_PHOTO = re.compile(r"(?i)favicon|icon|logo|sprite|og[-_]?image|apple-touch|badge|noise|grain|pattern|texture|arrow")
PHOTO_HOST = re.compile(r"""(?i)<img\b[^>]*?\bsrc(?:set)?\s*=\s*["']?https?://(?:images\.unsplash\.com|images\.pexels\.com"""
                        r"""|res\.cloudinary\.com|[\w.-]+\.imgix\.net|images\.ctfassets\.net|cdn\.sanity\.io/images)""")
HEAD_TAGS = re.compile(r"(?is)<(?:link|meta)\b[^>]*>")
TRIAL = re.compile(r"(?i)craft-?trial")  # a framework trial route, craft-trial-a or CraftTrialA


# ------------------------------------------------------------------ the site

def site_files(site: Path) -> List[Path]:
    """Every file of the site's own, sorted: node_modules and dot folders (.deslop among them) are left out, and
    dist, build, out and .next beside a package.json or a src/ folder, the rule content_check.py backup follows."""
    found: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(str(site)):
        built = "package.json" in filenames or "src" in dirnames
        dirnames[:] = sorted(d for d in dirnames if d != "node_modules" and not d.startswith(".")
                             and not (built and d in BUILD_DIRS))
        found += [Path(dirpath) / name for name in sorted(filenames)]
    return found


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _path_of(text: str, m: "re.Match[str]") -> str:
    """The picture's address up to the file name: icons/arrow.png, not only arrow.png."""
    return re.split(r"[\s\"'()=,]", text[max(0, m.start() - 200):m.start()])[-1] + m.group(0)


def site_facts(site: Path, intake: Dict[str, Any]) -> Dict[str, bool]:
    """What a detail may need: a photograph on the site, a figure among the proof, more than one page."""
    photo, pages = False, 0
    for path in site_files(Path(site)):
        suffix = path.suffix.lower()
        if suffix in HTML_SUFFIXES and not NOT_A_PAGE.match(path.name):
            pages += 1
        if not photo and suffix in BLOCK_SUFFIXES | SCRIPT_SUFFIXES | CSS_SUFFIXES:
            text = HEAD_TAGS.sub(" ", _read(path))  # icons and share pictures are not photographs on the page
            photo = bool(PHOTO_HOST.search(text)) or any(not NOT_A_PHOTO.search(_path_of(text, m)) for m in IMAGE_REF.finditer(text))
    proof = intake.get("proof") if isinstance(intake.get("proof"), list) else []
    figure = any(isinstance(p, dict) and re.search(r"\d", str(p.get("claim", ""))) for p in proof)
    multi = intake.get("pages") == "multi" or _site_pages(intake) == "multi" or pages > 1
    return {"photo": photo, "figure": bool(figure), "multi": multi}


# ------------------------------------------------------------------ the draw

def read_craft_ledger(path: Path) -> List[Dict[str, Any]]:
    """The craft ledger's entries, oldest first. A line that is not an object with a list of moves is skipped."""
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    out = []
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and isinstance(e.get("moves"), list):
            out.append(dict(e, moves=[m for m in e["moves"] if isinstance(m, str)]))
    return out


def _recent(ledger: List[Dict[str, Any]]) -> Set[str]:
    ids: Set[str] = set()
    for e in ledger[-LEDGER_WINDOW:]:
        ids.update(e["moves"])
        if isinstance(e.get("concept"), str):
            ids.add(e["concept"])
    return ids


def _suits(option: Dict[str, Any], site_type: str, facts: Dict[str, bool]) -> bool:
    return site_type in (option.get("site_types") or SITE_TYPES) and all(facts.get(n) for n in option.get("needs") or [])


def _moves_allowed(move: Dict[str, Any], taste: Dict[str, Any], still: bool) -> bool:
    """A still detail always may; a moving one only within the owner's motion appetite, never a kind they disliked."""
    if move["motion"] == "none":
        return True
    return not still and _motion_allowed({"spec": {"kind": move["motion"]}, "intensity": move["intensity"]}, taste["motion"])


def _leans_loud(taste: Dict[str, Any]) -> bool:
    """The owner leans lively or experimental: energy or tradition at LOUD_LEAN or more."""
    traits = taste.get("traits") or {}
    return any(((traits.get(k) or {}).get("score") or 0) >= LOUD_LEAN for k in ("energy", "tradition"))


def _weight(option: Dict[str, Any], taste: Dict[str, Any]) -> float:
    return 0.5 + fit(option.get("traits") or {}, taste)


def _avoided(moves: List[Dict[str, Any]]) -> Dict[str, Set[str]]:
    """Pairs that never come together, both ways round even when the pool names them once."""
    avoid: Dict[str, Set[str]] = {}
    for m in moves:
        for other in m.get("avoid_with") or []:
            avoid.setdefault(m["id"], set()).add(other)
            avoid.setdefault(other, set()).add(m["id"])
    return avoid


def _pick_moves(rng: random.Random, options: List[Dict[str, Any]], taste: Dict[str, Any], want: int, loud_max: int,
                chosen: List[Dict[str, Any]], avoid: Dict[str, Set[str]]) -> List[Dict[str, Any]]:
    """Up to `want` more details, one at a time: a new area while one is left, never a third from one area, no loud
    one past the limit, no pair that avoids each other. `chosen` counts toward every limit."""
    out: List[Dict[str, Any]] = []
    areas = Counter(m["area"] for m in chosen)
    loud = sum(m["intensity"] == "loud" for m in chosen)
    taken = {m["id"] for m in chosen}
    while len(out) < want:
        ok = [m for m in options if m["id"] not in taken and areas[m["area"]] < PER_AREA
              and (m["intensity"] != "loud" or loud < loud_max) and not avoid.get(m["id"], set()) & taken]
        if not ok:
            break
        group = [m for m in ok if not areas[m["area"]]] or ok
        m = rng.choices(group, weights=[_weight(o, taste) for o in group])[0]
        out.append(m)
        taken.add(m["id"])
        areas[m["area"]] += 1
        loud += m["intensity"] == "loud"
    return out


def _pick_concepts(rng: random.Random, options: List[Dict[str, Any]], recent: Set[str],
                   taste: Dict[str, Any]) -> List[Dict[str, Any]]:
    picked: List[Dict[str, Any]] = []
    for group in ([c for c in options if c["id"] not in recent], options):  # the ledger gives way when it leaves too few
        while len(picked) < CONCEPTS:
            families = {c["family"] for c in picked}
            ok = [c for c in group if c["family"] not in families]
            if not ok:
                break
            picked.append(rng.choices(ok, weights=[_weight(c, taste) for c in ok])[0])
    return sorted(picked, key=lambda c: -fit(c.get("traits") or {}, taste))  # best fit first; ties keep the draw's order


def _entry(m: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": m["id"], "area": m["area"], "intensity": m["intensity"], "motion": m["motion"],
            "reworks": list(m.get("reworks") or [])}


def draw_craft(intake: Dict[str, Any], taste: Dict[str, Any], direction: Dict[str, Any], pool: Dict[str, Any],
               site_facts: Dict[str, bool], ledger: List[Dict[str, Any]], seed: int) -> Dict[str, Any]:
    """Three big ideas and the details to build, weighted by the owner's taste. The same seed gives the same draw."""
    rng = random.Random(seed)
    mode = taste["mode"]
    count, loud_max = COUNT[mode], LOUD_MAX[mode]
    if not _leans_loud(taste):
        loud_max = 0  # first real run: two reviewers read the loud details on a calm, classic owner as award template
    still = taste["motion"]["appetite"] == 0 or (direction.get("picks") or {}).get("motion") == NO_MOTION
    site_type = intake["site_type"]
    recent = _recent(ledger)

    eligible = [m for m in pool["moves"] if not m.get("retired") and _suits(m, site_type, site_facts)
                and _moves_allowed(m, taste, still)]
    fresh = [m for m in eligible if m["id"] not in recent]
    emptied = {m["area"] for m in eligible} - {m["area"] for m in fresh}
    first = [m for m in eligible if m["id"] not in recent or m["area"] in emptied]  # the ledger never empties an area
    avoid = _avoided(pool["moves"])
    # An owner who leans lively or experimental gets the loud slots filled first, as far as a loud detail fits.
    moves = _pick_moves(rng, [m for m in first if m["intensity"] == "loud"], taste, loud_max, loud_max, [], avoid)
    moves += _pick_moves(rng, first, taste, count - len(moves), loud_max, moves, avoid)
    moves += _pick_moves(rng, eligible, taste, count - len(moves), loud_max, moves, avoid)  # the count before the ledger
    spares = _pick_moves(rng, first, taste, SPARES, loud_max, moves, avoid)
    spares += _pick_moves(rng, eligible, taste, SPARES - len(spares), loud_max, moves + spares, avoid)

    intensities = ("medium",) if mode == "calm" else ("medium", "loud")
    concepts = _pick_concepts(rng, [c for c in pool["concepts"] if c["intensity"] in intensities
                                    and site_type in (c.get("site_types") or SITE_TYPES)], recent, taste)
    drawn = {m["id"] for m in moves + spares + concepts}
    in_pool = [o["id"] for o in pool["moves"] + pool["concepts"]]
    return {"version": 1, "status": "drawn", "seed": seed, "mode": mode,
            "limits": {"count": len(moves), "loud_max": loud_max},
            "concepts": [{"id": c["id"], "family": c["family"], "intensity": c["intensity"]} for c in concepts],
            "moves": [_entry(m) for m in moves], "spares": [_entry(m) for m in spares],
            "excluded_recent": [i for i in in_pool if i in recent and i not in drawn],
            "concept_pick": None, "review": []}


def check_pool(pool: Any) -> List[str]:
    """What draw needs of the pool, each problem naming the field. The pool's own lint test checks the rest."""
    if not isinstance(pool, dict):
        return ["(file): must be a JSON object"]
    errs: List[str] = []
    for key, prefix in (("concepts", "concept."), ("moves", "move.")):
        items = pool.get(key)
        if not isinstance(items, list) or not items:
            errs.append("%s: required, a list that is not empty" % key)
            continue
        for i, o in enumerate(items):
            p = "%s[%d]" % (key, i)
            if not isinstance(o, dict):
                errs.append("%s: must be an object" % p)
                continue
            if not (isinstance(o.get("id"), str) and o["id"].startswith(prefix)):
                errs.append("%s.id: must be a string starting with %s" % (p, prefix))
            if o.get("intensity") not in INTENSITIES:
                errs.append("%s.intensity: %r is not one of %s" % (p, o.get("intensity"), ", ".join(INTENSITIES)))
            traits = o.get("traits")
            if not isinstance(traits, dict) or not all(t in TRAITS and isinstance(v, (int, float)) and not isinstance(v, bool)
                                                       for t, v in traits.items()):
                errs.append("%s.traits: must map trait names to numbers from -2 to 2" % p)
            for field in ("site_types",) + (("needs", "avoid_with", "reworks") if key == "moves" else ()):
                if field in o and not (isinstance(o[field], list) and all(isinstance(x, str) for x in o[field])):
                    errs.append("%s.%s: must be a list of strings" % (p, field))
            if key == "concepts" and not isinstance(o.get("family"), str):
                errs.append("%s.family: required, a string" % p)
            if key == "moves":
                if not isinstance(o.get("area"), str):
                    errs.append("%s.area: required, a string" % p)
                if o.get("motion") not in MOTION_KINDS:
                    errs.append("%s.motion: %r is not one of %s" % (p, o.get("motion"), ", ".join(MOTION_KINDS)))
    return errs


# ------------------------------------------------------------------ the ledger

def commit_craft(craft: Dict[str, Any], ledger_path: Path, project: str) -> None:
    """Append a finished craft file to the ledger: the folder's name without its path, the seed, the big idea and
    the details that were built. Nothing in the owner's words."""
    problems = validate_craft(craft, "done")
    if problems:
        raise ValueError("the craft file is not finished\n  " + "\n  ".join(problems))
    line = {"project": Path(project).name, "seed": craft["seed"], "concept": craft["concept_pick"]["id"],
            "moves": [m["id"] for m in craft["moves"] if m["built"] is True]}
    path = Path(ledger_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cut_short = path.exists() and path.read_bytes()[-1:] not in (b"", b"\n")
    with path.open("a", encoding="utf-8") as f:
        f.write(("\n" if cut_short else "") + json.dumps(line, ensure_ascii=False) + "\n")
    keep_private(path)


# ------------------------------------------------------------------ verify

SAY = {
    "craft-file": "The craft file is not finished: %s.",
    "trials-left": "The trial first screens are still in .deslop/craft-trials/. Delete that folder once the build is done.",
    "trial-route": "A craft trial is still in the source (%s). Delete the trial route and everything that loads it.",
    "animation": "This animation also runs for visitors who asked for reduced motion. Put it inside "
                 "@media (prefers-reduced-motion: no-preference), or switch it off inside @media (prefers-reduced-motion: reduce).",
    "transition": "This transition moves things for visitors who asked for reduced motion. Put it inside "
                  "@media (prefers-reduced-motion: no-preference), or switch it off inside @media (prefers-reduced-motion: reduce).",
    "scroll": "Smooth scrolling also runs for visitors who asked for reduced motion. Set it inside "
              "@media (prefers-reduced-motion: no-preference).",
    "view": "Page transitions also run for visitors who asked for reduced motion. Put @view-transition inside "
            "@media (prefers-reduced-motion: no-preference).",
    "script-motion": "This script animates or scrolls smoothly without asking for prefers-reduced-motion anywhere in the file. "
                     "Check matchMedia(\"(prefers-reduced-motion: reduce)\") first and stay still when it matches.",
    "loops": "This animation repeats forever. Give it an end: a number of runs, or play it once.",
    "library": "A scroll library is loaded (%s). Leave scrolling to the browser.",
    "wheel": "A wheel or touch listener calls preventDefault, which takes the scroll away from the visitor. "
             "Leave scrolling to the browser.",
    "cursor-hidden": "This hides the system cursor on the whole page. Keep the cursor: a label beside it over chosen items is fine.",
    "hidden-without-js": "Text here starts hidden (%s), and with scripts off nothing shows it. "
                         "Scope the rule under .js, a class a script in the head sets, or show it again in a <noscript> style.",
    "tw-animation": "This Tailwind animation also runs for visitors who asked for reduced motion. Write it "
                    "motion-safe:animate-..., or add motion-reduce:animate-none.",
    "tw-transition": "This element moves on a Tailwind transition for visitors who asked for reduced motion. Write the "
                     "transition motion-safe:transition..., or add motion-reduce:transition-none.",
    "framer": "framer-motion moves things here and nothing asks for reduced motion. Wrap the app in "
              "<MotionConfig reducedMotion=\"user\">, or check useReducedMotion() and stay still when it is true.",
    "script-growth": "The site's own scripts grew by %d KB over .deslop/before-craft, most of it in %s; the limit is %d KB. "
                     "Cut what the details do not need.",
}
TEXT_TAGS = set("h1 h2 h3 h4 h5 h6 p li a span blockquote figcaption dt dd td th label button q cite small strong em b i "
                "time address caption legend summary pre code mark abbr".split())
NOT_TEXT_TAGS = set("img svg video canvas picture iframe source path use audio object embed".split())
VOID_TAGS = set("area base br col embed hr img input link meta source track wbr".split())
MOVING = re.compile(r"(?i)(?<![\w-])(?:transform|translate|top|left|opacity|scale|rotate)(?![\w-])")
ZERO = re.compile(r"^0*\.?0+%?$")
TIME = re.compile(r"(-?\d*\.?\d+)(ms|s)(?![\w-])")
EASINGS = set("ease ease-in ease-out ease-in-out linear step-start step-end allow-discrete normal".split())
SCOPED = re.compile(r"\.(?:js|has-js|js-on)(?![\w-])|\[\s*data-js(?![\w-])")
IGNORED = re.compile(r"\[\s*hidden\b|\[\s*aria-hidden|\.(?:sr-only|visually-hidden)(?![\w-])|:(?:hover|focus|active)"
                     r"|::|:(?:before|after|first-line|first-letter)(?![\w-])")
PAGE_WIDE = re.compile(r"^(?:\*|html|body|:root)(?![\w-])")
RESHOWN = re.compile(r":(?:focus-visible|focus-within|focus|hover|checked|target)(?![\w-])")
ATTR_SELECTOR = re.compile(r"""\[\s*([\w-]+)\s*(?:(\W?=)\s*["']?([^"'\]]*))?""")
LIBRARY = re.compile(r"(?i)(?<![\w-])(?:lenis|locomotive-scroll|smooth-scrollbar|scrollsmoother)(?![\w-])")
LIBRARY_IN_SCRIPT = re.compile(r"""(?i)(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\s*\(\s*)["'`]([^"'`]*?(?:lenis|locomotive-scroll"""
                               r"""|smooth-scrollbar)[^"'`]*)["'`]|\bnew\s+(Lenis|LocomotiveScroll)\b|\b(ScrollSmoother)\b""")
SCRIPT_MOTION = re.compile(r"""\.animate\s*\(|\bbehavior\s*:\s*["'`]smooth""")
SCRIPT_LOOPS = re.compile(r"""\b(?:iterations|repeat)\s*[:=]\s*Infinity\b|\banimation(?:IterationCount)?\s*:\s*["'`][^"'`\n]*\binfinite\b""")
SCRIPT_CURSOR = re.compile(r"""\b(?:body|documentElement)\.style\.cursor\s*=\s*["'`]none""")
LISTENER = re.compile(r"""addEventListener\s*\(\s*["'`](?:wheel|mousewheel|DOMMouseScroll|touchmove)["'`]\s*,\s*"""
                      r"""|(?i:\bon(?:wheel|mousewheel|touchmove))\s*=\s*""")
HANDLER_NAME = re.compile(r"""["'`]?\{?\s*(?:this\.)?([A-Za-z_$][\w$]*)\s*["'`]?\s*[,)}]""")
CLASS_START = re.compile(r"""(?<![.\w$-])(:class|class(?:Name)?)\s*=\s*(?=["'`{])""")
CLASS_CALL = re.compile(r"""(?<![.\w$])(?:cn|clsx|classnames|classNames|cx|twMerge|twJoin)\s*(?=\()""")
STRING_LIT = re.compile(r""""[^"\n]*"|'[^'\n]*'|`[^`]*`""")
MODULE_IMPORT = re.compile(r"""\bimport\s+([A-Za-z_$][\w$]*)\s+from\s*["'][^"'\n]+\.module\.(?:css|scss|sass|less)["']"""
                           r"""|\b([A-Za-z_$][\w$]*)\s*=\s*require\s*\(\s*["'][^"'\n]+\.module\.(?:css|scss|sass|less)["']""")
TW_LOOP = re.compile(r"^animate-(?:spin|ping|pulse|bounce)$|^animate-\[.*(?<![a-z-])infinite(?![a-z-])")
TW_ANIMATE = re.compile(r"^animate-(?!none$)")
TW_TRANSITION = re.compile(r"^transition(?:-all|-transform|-opacity|-\[[^\]]*(?:all|transform|translate|scale|rotate|opacity)[^\]]*\])?$")
TW_MOVES = re.compile(r"^-?(?:translate|scale|rotate|skew|opacity)-")
JSX_HIDDEN = re.compile(r"""\b(?:style|initial)\s*=\s*\{\{[^{}]*?(?<![\w-])(?:opacity\s*:\s*["'`]?0*\.?0+["'`]?\s*[,}]"""
                        r"""|visibility\s*:\s*["'`]hidden)""")
MOTION_IMPORT = re.compile(r"""(?:\bfrom\s*|\brequire\s*\(\s*)["'](?:framer-motion|motion|motion/react(?:-client)?)["']""")
MOTION_CALM = re.compile(r"""\breducedMotion\s*=\s*\{?\s*["'](?:user|always)["']|\buseReducedMotion\b""")


class _Source:
    """One file of the site as the checks read it. Every text has the file's length and lines: what a check does
    not read (comments, the other language) is blanked to spaces, so a position is a position in the file."""

    def __init__(self, rel: str, text: str, css: str = "", quiet_css: str = "", js: str = "", markup: str = "",
                 page: bool = False):
        self.rel, self.text, self.css, self.quiet_css, self.js, self.markup = rel, text, css, quiet_css, js, markup
        self.page = page  # markup of its own, beside its scripts
        self.judged = True  # False: not the craft step's (unchanged, or third-party), read only for what holds text

    def line(self, pos: int) -> int:
        return self.text.count("\n", 0, pos) + 1


def _spaces(text: str) -> str:
    return re.sub(r"[^\n]", " ", text)


def _blank(text: str, spans: Iterable[Tuple[int, int]]) -> str:
    out, at = [], 0
    for a, b in sorted(spans):
        if a < at:
            continue
        out += [text[at:a], _spaces(text[a:b])]
        at = b
    return "".join(out + [text[at:]])


def _only(text: str, spans: Iterable[Tuple[int, int]]) -> str:
    out, at = [], 0
    for a, b in sorted(spans):
        out += [_spaces(text[at:a]), text[a:b]]
        at = b
    return "".join(out + [_spaces(text[at:])])


def _css_comments(text: str, line_comments: bool) -> str:
    spans = [m.span() for m in re.finditer(r"(?s)/\*.*?(?:\*/|$)", text)]
    if line_comments:  # Sass and Less; a // after a colon or a bracket is part of an address
        spans += [m.span() for m in re.finditer(r"(?m)(?<![:\"'(])//[^\n]*", _blank(text, spans))]
    return _blank(text, spans)


def _js_comments(text: str) -> str:
    spans, i, n, quote = [], 0, len(text), ""
    while i < n:
        c = text[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote or (c == "\n" and quote != "`"):
                quote = ""
        elif c in "\"'`":
            quote = c
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            spans.append((i, end))
            i = end
            continue
        elif text.startswith("//", i):
            end = text.find("\n", i)
            end = n if end < 0 else end
            spans.append((i, end))
            i = end
            continue
        i += 1
    return _blank(text, spans)


def _source(path: Path, rel: str) -> Optional[_Source]:
    suffix = path.suffix.lower()
    if suffix not in CSS_SUFFIXES | SCRIPT_SUFFIXES | BLOCK_SUFFIXES:
        return None
    text = _read(path)
    if suffix in CSS_SUFFIXES:
        return _Source(rel, text, css=_css_comments(text, suffix != ".css"))
    if suffix in SCRIPT_SUFFIXES:
        js = _js_comments(text)
        return _Source(rel, text, js=js, markup=js)
    page = _blank(text, [m.span() for m in re.finditer(r"(?s)<!--.*?(?:-->|$)", text)])
    quiet = [m.span() for m in re.finditer(r"(?is)<noscript\b.*?(?:</noscript\s*>|$)", page)]
    styles, hushed, scripts = [], [], []
    for m in re.finditer(r"(?is)<style\b[^>]*>(.*?)(?:</style\s*>|$)", page):
        (hushed if any(a <= m.start() < b for a, b in quiet) else styles).append(m.span(1))
    for m in re.finditer(r"(?is)<script\b([^>]*)>(.*?)(?:</script\s*>|$)", page):
        kind = re.search(r"""(?i)\btype\s*=\s*["']?([^"'\s>]+)""", m.group(1))
        if not kind or re.search(r"(?i)javascript|ecmascript|module|babel|jsx", kind.group(1)):
            scripts.append(m.span(2))
    return _Source(rel, text, css=_css_comments(_only(page, styles), suffix not in HTML_SUFFIXES),
                   quiet_css=_css_comments(_only(page, hushed), False), js=_js_comments(_only(page, scripts)),
                   markup=_blank(page, styles + hushed + scripts), page=True)


class _Decl:
    __slots__ = ("prop", "value", "pos", "chain")

    def __init__(self, prop: str, value: str, pos: int, chain: Tuple[str, ...]):
        self.prop, self.value, self.pos, self.chain = prop, value, pos, chain

    def media(self, pattern: str) -> bool:
        return any(p.lower().startswith("@media") and re.search(pattern, p, re.I) for p in self.chain)

    @property
    def in_keyframes(self) -> bool:
        return any(re.match(r"@(?:-\w+-)?keyframes\b", p, re.I) for p in self.chain)

    @property
    def calm_only(self) -> bool:
        """Inside a block that only visitors who did not ask for reduced motion get. `not (prefers-reduced-motion)`,
        the boolean form, means the same as no-preference."""
        return any(p.lower().startswith("@media") and (re.search(r"prefers-reduced-motion\s*:\s*no-preference", p, re.I)
                   or re.search(r"\bnot\b[^,{]*prefers-reduced-motion\s*(?::\s*reduce|\))", p, re.I)) for p in self.chain)

    @property
    def reduce_only(self) -> bool:
        """Inside a block for visitors who asked for reduced motion: `: reduce`, or the boolean `(prefers-reduced-motion)`."""
        return any(p.lower().startswith("@media") and re.search(r"prefers-reduced-motion\s*(?::\s*reduce|\))", p, re.I)
                   and not re.search(r"\bnot\b", p, re.I) for p in self.chain)


def _declarations(css: str) -> List[_Decl]:
    """Every declaration, with the selectors and at-rules around it, outermost first. Brace depth gives the nesting."""
    out: List[_Decl] = []
    stack: List[str] = []
    start, i, n, paren, quote = 0, 0, len(css), 0, ""
    while i < n:
        c = css[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote or c == "\n":
                quote = ""
        elif c in "\"'":
            quote = c
        elif c == "(":
            paren += 1
        elif c == ")":
            paren = max(0, paren - 1)
        elif c in "{};" and (paren == 0 or c != ";"):
            paren = 0
            segment = css[start:i]
            if c == "{":
                stack.append(" ".join(segment.split()))
            else:
                m = re.match(r"\s*(-?[A-Za-z][\w-]*)\s*:(.*)$", segment, re.S)
                if m and stack:
                    value = re.sub(r"\s*!\s*important\s*$", "", " ".join(m.group(2).split()), flags=re.I)
                    out.append(_Decl(m.group(1).lower(), value, start + m.start(1), tuple(stack)))
                if c == "}" and stack:
                    stack.pop()
            start = i + 1
        i += 1
    return out


def _split(selector: str, at: str = ",") -> List[str]:
    """Split on `at` outside brackets and parentheses."""
    parts, depth, cur = [], 0, []
    for c in selector:
        depth += c in "([" and 1 or (c in ")]" and -1 or 0)
        if c == at and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(c)
    return [p.strip() for p in parts + ["".join(cur)] if p.strip()]


def _norm(part: str) -> str:
    return " ".join(re.sub(r"\s*([>+~])\s*", r" \1 ", part).split())


def _parts(chain: Tuple[str, ...]) -> List[str]:
    """The full selectors a declaration applies to, nesting resolved (& or a descendant)."""
    full = [""]
    for prelude in chain:
        if prelude.startswith("@"):
            continue
        full = [(p.replace("&", prev) if "&" in p else (prev + " " + p)).strip()
                for prev in full for p in _split(prelude)][:64]
    return [_norm(p) for p in full if p]


def _compounds(part: str) -> List[str]:
    out, depth, cur = [], 0, ""
    for c in part:
        depth += c in "([" and 1 or (c in ")]" and -1 or 0)
        if depth == 0 and c in " >+~":
            if cur:
                out.append(cur)
            cur = ""
        else:
            cur += c
    return out + ([cur] if cur else [])


def _subject(part: str) -> str:
    """The last compound, without what is inside :not(...) and other brackets of pseudo-classes."""
    last = (_compounds(part) or [""])[-1]
    while re.search(r"\([^()]*\)", last):
        last = re.sub(r"\([^()]*\)", "", last)
    return last


def _universal(part: str) -> bool:
    return re.sub(r"::?[\w-]+$", "", _subject(part)) in ("*", "")


def _tiny(value: str) -> bool:
    times = TIME.findall(value)
    return bool(times) and all(float(n) * (1 if u == "ms" else 1000) <= 10 for n, u in times)


def _moves_all(prop: str, value: str) -> bool:
    """A transition of every property: `all`, or a shorthand item with no property name (only times and easings).
    An item with var() may name anything, so it is left alone."""
    for item in _split(value):
        words = re.sub(r"[\w-]+\([^()]*\)", " ", item).split()  # cubic-bezier(...), steps(...), linear(...)
        if "all" in words or ("var(" not in item and prop == "transition"
                              and all(TIME.fullmatch(w) or w in EASINGS for w in words)):
            return True
    return False


def _motion_kind(d: _Decl) -> str:
    v = d.value.lower()
    if d.prop in ("animation", "animation-name") and v not in ("none", "initial", "inherit", "unset", "revert", ""):
        return "animation"
    if d.prop in ("transition", "transition-property") and v != "none" and (MOVING.search(v) or _moves_all(d.prop, v)):
        return "transition"
    return "scroll" if d.prop == "scroll-behavior" and v == "smooth" else ""


def _switched_off(d: _Decl) -> str:
    """What a declaration in a reduce block turns off: none, or a duration of 10 ms or less."""
    v = d.value.lower()
    for kind in ("animation", "transition"):
        if (d.prop in (kind, kind + ("-name" if kind == "animation" else "-property")) and v == "none") or \
                (d.prop in (kind, kind + "-duration") and _tiny(v)):
            return kind
    return "scroll" if d.prop == "scroll-behavior" and v == "auto" else ""


def _page_wide(part: str) -> bool:
    """html, body, :root or *, alone or one inside another: the whole page."""
    return all(PAGE_WIDE.match(re.sub(r"::?[\w-]+$", "", c) or "*") for c in _compounds(part))


class _Markup(HTMLParser):
    """Which tags, classes, ids and attributes hold text the visitor reads, and elements hidden inline that hold some."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: List[list] = []
        self.tags: Set[str] = set()
        self.classes: Set[str] = set()
        self.ids: Set[str] = set()
        self.attrs: Set[str] = set()
        self.attr_values: Set[Tuple[str, str]] = set()
        self.hidden: List[int] = []  # lines

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if tag in VOID_TAGS:
            return
        a = {k: v or "" for k, v in attrs}
        classes = set((a.get("class") or a.get("classname") or "").split())
        style = a.get("style", "").lower()
        reshown = any(re.search(r":(?:opacity-(?!0(?![\w.]))\S+|visible)$", c) for c in classes)  # group-hover:opacity-100
        hidden = bool(re.search(r"opacity\s*:\s*0*\.?0+%?(?![\d.])", style) or re.search(r"visibility\s*:\s*hidden", style)
                      or (classes & {"opacity-0", "invisible"} and not reshown)) and "hidden" not in a
        # closed on purpose: a status or live region, inert or hidden from assistive technology
        quiet = "inert" in a or a.get("aria-hidden") == "true" or a.get("role") in ("status", "alert") \
            or a.get("aria-live", "off") != "off"
        self.stack.append([tag, classes, a.get("id"), a, hidden, self.getpos()[0], quiet])

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data: str) -> None:
        if not data.strip() or not self.stack or self.stack[-1][0] in ("script", "style", "noscript", "template") \
                or any(el[6] for el in self.stack):
            return
        for el in self.stack:
            self.tags.add(el[0])
            self.classes |= el[1]
            self.ids.add(el[2])
            self.attrs |= set(el[3])
            self.attr_values |= {(k, v.lower()) for k, v in el[3].items()}
            if el[4]:
                self.hidden.append(el[5])
                el[4] = False


def _texty(part: str, seen: _Markup) -> bool:
    """A selector whose element holds text on the site. A class that no markup holds is added by a script, so it
    hides nothing when scripts are off."""
    subject = _subject(part)
    tag = re.match(r"[A-Za-z][\w-]*", subject)
    named = (re.findall(r"\.([\w-]+)", subject), re.findall(r"#([\w-]+)", subject), ATTR_SELECTOR.findall(subject))
    if tag and tag.group(0).lower() in NOT_TEXT_TAGS | VOID_TAGS:
        return False
    if any(named):
        return bool(set(named[0]) & seen.classes or set(named[1]) & seen.ids or any(
            (name.lower(), value.lower()) in seen.attr_values if op == "=" else name.lower() in seen.attrs
            for name, op, value in named[2]))
    if tag:
        return tag.group(0).lower() in TEXT_TAGS | seen.tags
    return True


def _statement(js: str, start: int) -> str:
    """From `start` to the end of the expression or statement there, brackets balanced."""
    depth = 0
    for i in range(start, len(js)):
        c = js[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if depth < 0:
                return js[start:i]
        elif c in ";\n" and depth == 0 and js[start:i].strip():
            return js[start:i]
    return js[start:]


def _handler(js: str, start: int) -> str:
    m = HANDLER_NAME.match(js, start)
    if m and m.group(1) not in ("function", "async"):
        name = re.escape(m.group(1))
        found = re.search(r"\bfunction\s+%s\s*\(|(?<![\w$.])%s\s*[:=](?!=)" % (name, name), js)
        return _statement(js, found.start()) if found else ""
    return _statement(js, start)


def _css_problems(src: _Source, decls: List[_Decl], covered: Dict[str, Set[str]], shown: Set[str],
                  seen: _Markup) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []

    def add(rule: str, d: _Decl, say: str) -> None:
        out.append({"rule": rule, "file": src.rel, "line": src.line(d.pos), "say": say})

    for d in decls:
        if d.in_keyframes:
            continue
        parts = _parts(d.chain)
        v = d.value.lower()
        if any(p.lower().startswith("@view-transition") for p in d.chain) and d.prop == "navigation" and v != "none" \
                and not d.calm_only:
            add("reduced-motion", d, SAY["view"])
        kind = _motion_kind(d)
        if kind and parts and not d.calm_only and not d.reduce_only \
                and not ("*" in covered[kind] or all(p in covered[kind] for p in parts)):
            add("reduced-motion", d, SAY[kind])
        if d.prop in ("animation", "animation-iteration-count") and re.search(r"(?<![\w-])infinite(?![\w-])", v):
            add("loops", d, SAY["loops"])
        if d.prop == "cursor" and v == "none" and any(_page_wide(p) for p in parts):
            add("cursor-hidden", d, SAY["cursor-hidden"])
        hides = (d.prop == "opacity" and ZERO.match(v)) or (d.prop == "visibility" and v == "hidden")
        if hides and not d.media(r"scripting\s*:\s*enabled") and not d.media(r"(?<![\w-])print(?![\w-])") and \
                any(not (IGNORED.search(p) or SCOPED.search(p) or p in shown) and _texty(p, seen) for p in parts):
            add("hidden-without-js", d, SAY["hidden-without-js"] % ("%s: %s" % (d.prop, v)))
    return out


def _script_problems(src: _Source) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []

    def add(rule: str, pos: int, say: str) -> None:
        out.append({"rule": rule, "file": src.rel, "line": src.line(pos), "say": say})

    js = src.js
    m = SCRIPT_MOTION.search(js)
    if m and "prefers-reduced-motion" not in js:
        add("reduced-motion", m.start(), SAY["script-motion"])
    for m in SCRIPT_LOOPS.finditer(js):
        add("loops", m.start(), SAY["loops"])
    for m in LIBRARY_IN_SCRIPT.finditer(js):
        add("scroll-hijack", m.start(), SAY["library"] % next(g for g in m.groups() if g))
    for m in re.finditer(r"(?is)<(?:script|link)\b[^>]*>", src.markup if src.page else ""):
        lib = LIBRARY.search(m.group(0))
        if lib:
            add("scroll-hijack", m.start(), SAY["library"] % lib.group(0))
    for text in {js, src.markup}:
        for m in LISTENER.finditer(text):
            if "preventDefault" in _handler(text, m.end()):
                add("scroll-hijack", m.start(), SAY["wheel"])
    for m in SCRIPT_CURSOR.finditer(js):
        add("cursor-hidden", m.start(), SAY["cursor-hidden"])
    return out


def _balanced(text: str, i: int, most: int = 4000) -> str:
    """From the bracket at i to the one that closes it."""
    depth, end = 0, min(len(text), i + most)
    for j in range(i, end):
        if text[j] in "({[":
            depth += 1
        elif text[j] in ")}]":
            depth -= 1
            if depth <= 0:
                return text[i:j + 1]
    return text[i:end]


def _class_strings(text: str) -> List[Tuple[int, str]]:
    """Every class list written in the source, with its position: class="...", className={...} (the strings in
    it, a template literal without its ${...}), :class in Vue, and the strings passed to cn(), clsx() and the like."""
    out: List[Tuple[int, str]] = []
    spans: List[Tuple[int, int]] = []
    for rx in (CLASS_START, CLASS_CALL):
        for m in rx.finditer(text):
            i = m.end()
            if any(a <= m.start() < b for a, b in spans):
                continue  # a cn() inside a className already read
            quote = text[i] if text[i] in "\"'`" else ""
            if quote:
                end = text.find(quote, i + 1)
                expr = text[i:end + 1] if end > 0 else text[i:i + 1]
                strings = STRING_LIT.findall(expr[1:-1]) if m.group(0).startswith(":") else [expr]
            else:
                expr = _balanced(text, i)
                strings = STRING_LIT.findall(expr)
            spans.append((m.start(), i + len(expr)))
            out.append((m.start(), " ".join(re.sub(r"\$\{[^}]*\}", " ", x[1:-1]) for x in strings)))
    return out


def _utility(token: str) -> Tuple[List[str], str]:
    """A Tailwind class as its variants and its utility: md:hover:-translate-y-1 is (["md", "hover"], "-translate-y-1")."""
    parts, depth, cur = [], 0, ""
    for c in token:
        depth += 1 if c in "[(" else (-1 if c in "])" else 0)
        if c == ":" and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += c
    return parts, cur.strip("!")


def _tailwind_problems(src: _Source) -> List[Dict[str, Any]]:
    """Tailwind animations and moving transitions in one element's classes, and JSX styles that start hidden."""
    out: List[Dict[str, Any]] = []
    for text in {src.markup, src.js}:
        for pos, classes in _class_strings(text):
            tokens = [_utility(t) for t in classes.split()]
            calm = {u for v, u in tokens if "motion-reduce" in v}
            if any(TW_LOOP.match(u) for v, u in tokens):
                out.append({"rule": "loops", "file": src.rel, "line": src.line(pos), "say": SAY["loops"]})
            if any(TW_ANIMATE.match(u) and "motion-safe" not in v for v, u in tokens) and "animate-none" not in calm:
                out.append({"rule": "reduced-motion", "file": src.rel, "line": src.line(pos), "say": SAY["tw-animation"]})
            elif any(TW_TRANSITION.match(u) and "motion-safe" not in v for v, u in tokens) \
                    and any(TW_MOVES.match(u) for v, u in tokens) and not calm & {"transition-none", "transform-none"}:
                out.append({"rule": "reduced-motion", "file": src.rel, "line": src.line(pos), "say": SAY["tw-transition"]})
    for m in JSX_HIDDEN.finditer(src.js):
        out.append({"rule": "hidden-without-js", "file": src.rel, "line": src.line(m.start()),
                    "say": SAY["hidden-without-js"] % "opacity or visibility in its style or initial props"})
    return out


def _framework_note(site: Path, sources: List[_Source]) -> str:
    """What verify reads only by pattern on this site, or an empty string."""
    pkg = _read(site / "package.json") if (site / "package.json").is_file() else ""
    found = []
    if re.search(r'"(?:tailwindcss|@tailwindcss/[\w-]+)"', pkg) or list(site.glob("tailwind.config.*")) or any(
            re.search(r"""@tailwind\b|@import\s+["']tailwindcss""", s.css) or "tailwindcss" in s.markup for s in sources):
        found.append("Tailwind")
    if re.search(r'"(?:framer-motion|motion)"', pkg) or any(MOTION_IMPORT.search(s.js) for s in sources):
        found.append("framer-motion")
    if re.search(r'"(?:styled-components|@emotion/[\w-]+|@stitches/react|@vanilla-extract/css)"', pkg):
        found.append("styles written in scripts")
    if not found:
        return ""
    return ("The site uses %s. verify reads utility classes, cn() and clsx() strings, CSS modules and framer-motion props "
            "in the source by pattern; classes put together at run time, framer-motion variants and styles written in "
            "scripts are not seen, so screens.py --checks is the check for those." % " and ".join(found))


def _package_problems(path: Path) -> List[Dict[str, Any]]:
    """A scroll library among the project's dependencies."""
    text = _read(path) if path.is_file() else ""
    try:
        data = json.loads(text) if text else {}
    except ValueError:
        return []
    out = []
    for key in ("dependencies", "devDependencies"):
        for name in (data.get(key) or {}) if isinstance(data, dict) and isinstance(data.get(key), dict) else {}:
            if LIBRARY.search(name):
                at = text.find('"%s"' % name)
                out.append({"rule": "scroll-hijack", "file": "package.json", "line": text.count("\n", 0, max(at, 0)) + 1,
                            "say": SAY["library"] % name})
    return out


def _script_bytes(folder: Path) -> Dict[str, int]:
    sizes: Dict[str, int] = {}
    for path in site_files(folder):
        rel, suffix = path.relative_to(folder).as_posix(), path.suffix.lower()
        if suffix in GROWTH_SUFFIXES:
            try:
                sizes[rel] = path.stat().st_size
            except OSError:  # a link to nothing
                continue
        elif suffix in HTML_SUFFIXES:  # a page's own <script> blocks are the site's scripts as much as a file
            sizes[rel] = sum(len(m.group(1).encode("utf-8"))
                             for m in re.finditer(r"(?is)<script\b[^>]*>(.*?)</script\s*>", _read(path)))
    return sizes


def _same(path: Path, other: Path) -> bool:
    try:
        return other.is_file() and path.stat().st_size == other.stat().st_size and path.read_bytes() == other.read_bytes()
    except OSError:
        return False


def _third_party(rel: str, text: str) -> bool:
    """A library shipped with the site: in a vendor folder, or opening with a /*! licence banner."""
    return bool(set(rel.lower().split("/")[:-1]) & VENDOR_DIRS) or text.lstrip().startswith("/*!")


def _some(names: List[str], most: int = 8) -> str:
    return ", ".join(names[:most]) + (" and %d more" % (len(names) - most) if len(names) > most else "")


def library_problems(craft: Any, pool: Dict[str, Any]) -> List[str]:
    """Each drawn detail is in the library and reworks only what its library entry reworks: a giveaway added to
    `reworks` by hand would be excused by slop_scan --craft."""
    lib = {o["id"]: o for o in pool.get("moves", []) if isinstance(o, dict) and isinstance(o.get("id"), str)}
    errs: List[str] = []
    for key in ("moves", "spares"):
        items = craft.get(key) if isinstance(craft, dict) and isinstance(craft.get(key), list) else []
        for i, m in enumerate(items):
            if not (isinstance(m, dict) and isinstance(m.get("id"), str)):
                continue
            if m["id"] not in lib:
                errs.append("%s[%d].id: %s is not in the library" % (key, i, m["id"]))
                continue
            extra = [x for x in m.get("reworks") or [] if x not in (lib[m["id"]].get("reworks") or [])] \
                if isinstance(m.get("reworks"), list) else []
            if extra:
                errs.append("%s[%d].reworks: %s is not in the library's reworks for %s"
                            % (key, i, ", ".join(map(str, extra)), m["id"]))
    return errs


def verify_site(site: Path, craft: Dict[str, Any], before: Path, craft_file: str = ".deslop/craft.json",
                notes: Optional[List[str]] = None, pool: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """What is wrong with the crafted site, as {rule, file, line, say}. An empty list: it passes. What was left out
    unjudged is added to `notes` when a list is given. With a pool, the drawn details are checked against it."""
    site, before = Path(site), Path(before)
    notes = [] if notes is None else notes
    out = [{"rule": "craft-file", "file": craft_file, "line": 0, "say": SAY["craft-file"] % e}
           for e in validate_craft(craft, "done") + (library_problems(craft, pool) if pool is not None else [])]
    if (site / ".deslop" / "craft-trials").exists():
        out.append({"rule": "trials-left", "file": ".deslop/craft-trials/", "line": 0, "say": SAY["trials-left"]})
    sources: List[_Source] = []
    unchanged: List[str] = []
    vendored: List[str] = []
    for path in site_files(site):
        rel = path.relative_to(site).as_posix()
        if TRIAL.search(rel):
            out.append({"rule": "trials-left", "file": rel, "line": 0, "say": SAY["trial-route"] % rel})
        src = _source(path, rel)
        if src is None:
            continue
        if _same(path, before / rel):
            src.judged = False
            unchanged.append(rel)
        elif _third_party(rel, src.text):
            src.judged = False
            vendored.append(rel)
        sources.append(src)
    if unchanged:
        notes.append("%d files are the same as in %s and were not judged: the craft step did not touch them."
                     % (len(unchanged), before.name))
    if vendored:
        notes.append("Third-party code was not judged: %s." % _some(vendored))
    seen = _Markup()
    for s in sources:
        if s.markup:  # a component's classes: what holds text is not known before it runs
            for _, classes in _class_strings(s.js):
                seen.classes.update(classes.split())
            names = {"styles", "classes"} | {g for m in MODULE_IMPORT.finditer(s.js) for g in m.groups() if g}
            module = re.compile(r"""(?<![.\w$])(?:%s)(?:\.([A-Za-z_]\w*)|\[\s*["']([\w-]+))""" % "|".join(map(re.escape, sorted(names))))
            for m in module.finditer(s.js):  # a CSS module's class under the name it was imported as
                seen.classes.update(g for g in m.groups() if g)
    found: List[Dict[str, Any]] = []
    for s in sources:
        if s.markup:
            marks = _Markup()
            try:
                marks.feed(s.markup)
                marks.close()
            except Exception:  # pragma: no cover - html.parser is forgiving, a broken file must not stop the check
                pass
            for part in ("tags", "classes", "ids", "attrs", "attr_values"):
                getattr(seen, part).update(getattr(marks, part))
            found += [{"rule": "hidden-without-js", "file": s.rel, "line": line,
                       "say": SAY["hidden-without-js"] % "hidden by its style or class"}
                      for line in (marks.hidden if s.judged else [])]
    decls = {s.rel: _declarations(s.css) for s in sources if s.css.strip()}
    covered: Dict[str, Set[str]] = {"animation": set(), "transition": set(), "scroll": set()}
    for d in (d for ds in decls.values() for d in ds if d.reduce_only):
        kind = _switched_off(d)
        if kind:
            covered[kind].update("*" if _universal(p) else p for p in _parts(d.chain))
    shown: Set[str] = set()
    for s in sources:
        quiet = [d for d in _declarations(s.quiet_css)] + [d for d in decls.get(s.rel, []) if d.media(r"scripting\s*:\s*none")]
        shown.update(p for d in quiet if (d.prop == "opacity" and not ZERO.match(d.value)) or
                     (d.prop == "visibility" and d.value.lower() == "visible") for p in _parts(d.chain))
        # shown again on focus, hover or a checked box: .skip-link:focus shows what .skip-link hides
        shown.update(_norm(RESHOWN.sub("", p)) for d in decls.get(s.rel, []) if (d.prop == "opacity" and not ZERO.match(d.value))
                     or (d.prop == "visibility" and d.value.lower() == "visible") for p in _parts(d.chain) if RESHOWN.search(p))
    calm_motion = any(MOTION_CALM.search(s.js) for s in sources)
    for s in (s for s in sources if s.judged):
        found += _css_problems(s, decls.get(s.rel, []), covered, shown, seen)
        if s.js.strip() or s.markup.strip():
            found += _script_problems(s) + _tailwind_problems(s)
        trial = TRIAL.search(s.text)
        if trial:
            found.append({"rule": "trials-left", "file": s.rel, "line": s.line(trial.start()),
                          "say": SAY["trial-route"] % trial.group(0)})
        uses = MOTION_IMPORT.search(s.js)
        if uses and not calm_motion:
            found.append({"rule": "reduced-motion", "file": s.rel, "line": s.line(uses.start()), "say": SAY["framer"]})
    note = _framework_note(site, sources)
    if note:
        notes.append(note)
    if not _same(site / "package.json", before / "package.json"):
        found += _package_problems(site / "package.json")
    now, then = _script_bytes(site), _script_bytes(before) if before.is_dir() else {}
    grown = sum(now.values()) - sum(then.values())
    if grown > GROWTH_LIMIT:
        most = max(now, key=lambda rel: now[rel] - then.get(rel, 0))
        found.append({"rule": "script-growth", "file": most, "line": 0,
                      "say": SAY["script-growth"] % (round(grown / 1024), most, GROWTH_LIMIT // 1024)})
    unique = {(p["rule"], p["file"], p["line"]): p for p in found}
    return out + sorted(unique.values(), key=lambda p: (p["file"], p["line"], p["rule"]))


# --------------------------------------------------------------------- CLI

class _Unusable(Exception):
    """A usage or read problem: exit 2 with this message."""


def _fail(message: str) -> int:
    sys.stdout.flush()  # problem lines printed before the message stay before it
    print("craft.py: " + message, file=sys.stderr)
    return 2


def _load(path: Path, label: str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise _Unusable("cannot read %s %s: %s" % (label, path, e))


def _checked(path: Path, label: str, check) -> Any:
    data = _load(path, label)
    problems = check(data)
    if problems:
        raise _Unusable("%s does not have the right shape\n  %s" % (path, "\n  ".join(problems)))
    return data


def _has_work(path: Path) -> bool:
    """A craft file that holds what Claude did after the draw: a picked big idea, a review, a built detail."""
    try:
        old = _load(path, "craft file")
    except _Unusable as e:
        raise _Unusable("%s. Move it away, or pass --again to draw over it" % e)
    if not isinstance(old, dict):
        return False
    moves = old.get("moves") if isinstance(old.get("moves"), list) else []
    return bool(old.get("concept_pick") or old.get("review") or old.get("status") == "done"
                or any(isinstance(m, dict) and "built" in m for m in moves))


def _cmd_draw(args: argparse.Namespace) -> int:
    folder = Path(args.dir)
    site = Path(args.site) if args.site else folder.resolve().parent
    out = Path(args.out) if args.out else folder / "craft.json"
    if not folder.is_dir():
        raise _Unusable("--dir: no such folder: %s" % folder)
    if not site.is_dir():
        raise _Unusable("--site: no such folder: %s" % site)
    intake = _checked(folder / "intake.json", "intake", validate_intake)
    taste = _checked(folder / "taste.json", "taste", validate_taste)
    direction = _checked(folder / "direction.json", "direction", validate_direction)
    pool = _checked(Path(args.pool), "pool", check_pool)
    if out.exists() and not args.again and _has_work(out):
        raise _Unusable("%s holds work done after the draw (a picked big idea, a review or a built detail). "
                        "Drawing again throws it away: pass --again only if that is what you mean" % out)
    seed = args.seed if args.seed is not None else secrets.randbelow(2 ** 31)
    craft = draw_craft(intake, taste, direction, pool, site_facts(site, intake),
                       read_craft_ledger(Path(args.ledger).expanduser()), seed)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        write_json(out, craft)
    except OSError as e:
        raise _Unusable("cannot write %s: %s" % (out, e))
    print("craft.py: drew %d big ideas, %d details and %d spares into %s"
          % (len(craft["concepts"]), len(craft["moves"]), len(craft["spares"]), out))
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    site, path = Path(args.site), Path(args.craft)
    before = Path(args.before) if args.before else path.parent / "before-craft"
    if not site.is_dir():
        raise _Unusable("no such site folder: %s" % site)
    craft = _load(path, "craft file")
    pool = _checked(Path(args.pool), "pool", check_pool)
    if not before.is_dir():
        raise _Unusable("no copy of the site from before the craft step at %s. Make it with content_check.py backup "
                        "before the first craft edit, or name it with --before" % before)
    try:
        name = path.resolve().relative_to(site.resolve()).as_posix()
    except ValueError:
        name = str(path)
    notes: List[str] = []
    problems = verify_site(site, craft, before, craft_file=name, notes=notes, pool=pool)
    for p in problems:
        print("%s:%d %s: %s" % (p["file"], p["line"], p["rule"], p["say"]))
    for n in notes:
        print("note: " + n)
    if args.out:
        try:
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            write_json(out, {"ok": not problems, "problems": problems, "notes": notes})
        except OSError as e:
            raise _Unusable("cannot write %s: %s" % (args.out, e))
    if any(p["rule"] == "craft-file" for p in problems):
        return _fail("%s is not finished: fix the craft-file lines above, then run verify again" % path)
    return 1 if problems else 0


def _cmd_commit(args: argparse.Namespace) -> int:
    path = Path(args.craft)
    craft = _load(path, "craft file")
    problems = validate_craft(craft, "done")
    if problems:
        raise _Unusable("%s is not finished, so it does not go in the ledger\n  %s" % (path, "\n  ".join(problems)))
    folder = path.resolve().parent  # normally <site>/.deslop
    project = args.project or (folder.parent if folder.name == ".deslop" else folder).name
    try:
        commit_craft(craft, Path(args.ledger).expanduser(), project)
    except (OSError, ValueError) as e:
        raise _Unusable("cannot commit: %s" % e)
    return 0


def drawn_entries(craft: Dict[str, Any], pool: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """The library entries of the drawn big ideas, details and spares, in the order of the craft file."""
    by_id = {o["id"]: o for o in pool.get("concepts", []) + pool.get("moves", []) if isinstance(o, dict) and "id" in o}
    out: Dict[str, List[Dict[str, Any]]] = {}
    for key in ("concepts", "moves", "spares"):
        items = craft.get(key) if isinstance(craft.get(key), list) else []
        ids = [x.get("id") for x in items if isinstance(x, dict)]
        mistyped = ["%s[%d].id" % (key, n) for n, i in enumerate(ids) if not isinstance(i, str)]
        if mistyped:
            raise _Unusable("%s: must be a string, the id of a library entry" % ", ".join(mistyped))
        missing = [i for i in ids if i not in by_id]
        if missing:
            raise _Unusable("%s in the craft file are not in the library: %s" % (key, ", ".join(map(str, missing))))
        out[key] = [by_id[i] for i in ids]
    return out


def _cmd_show(args: argparse.Namespace) -> int:
    craft = _load(Path(args.craft), "craft file")
    if not isinstance(craft, dict):
        raise _Unusable("%s is not a craft file" % args.craft)
    pool = _checked(Path(args.pool), "pool", check_pool)
    print(json.dumps(drawn_entries(craft, pool), indent=1, ensure_ascii=False))
    return 0


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # usage errors exit 2 (argparse default, kept explicit)
        self.print_usage(sys.stderr)
        self.exit(2, "craft.py: %s\n" % message)


def main(argv: Optional[List[str]] = None) -> int:
    forgiving_console()
    parser = _Parser(prog="craft.py", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    d = sub.add_parser("draw", help="draw the big ideas and the details to build")
    d.add_argument("--dir", required=True, help="the site's .deslop folder, with intake, taste and direction")
    d.add_argument("--site", default=None, help="the site folder (default: the folder that holds --dir)")
    d.add_argument("--out", default=None, help="where to write the craft file (default: --dir/craft.json)")
    d.add_argument("--pool", default=str(DEFAULT_POOL), help="the library of big ideas and details (default: assets/craft.json)")
    d.add_argument("--ledger", default=DEFAULT_LEDGER, help="the craft ledger (default: %(default)s)")
    d.add_argument("--seed", type=int, default=None, help="the same seed gives the same draw (default: a new one)")
    d.add_argument("--again", action="store_true", help="draw over a craft file that holds work")
    d.set_defaults(func=_cmd_draw)

    v = sub.add_parser("verify", help="check the crafted site: reduced motion, loops, scroll, cursor, hidden text, script size")
    v.add_argument("site", help="the site folder")
    v.add_argument("--craft", required=True, help="the craft file, normally SITE/.deslop/craft.json")
    v.add_argument("--before", default=None, help="the site as it was before the craft step (default: before-craft beside --craft)")
    v.add_argument("--out", default=None, help="also write the problems here as JSON")
    v.add_argument("--pool", default=str(DEFAULT_POOL), help="the library the details were drawn from (default: assets/craft.json)")
    v.set_defaults(func=_cmd_verify)

    c = sub.add_parser("commit", help="record a finished craft file in the craft ledger")
    c.add_argument("--craft", required=True, help="the finished craft file, normally SITE/.deslop/craft.json")
    c.add_argument("--ledger", default=DEFAULT_LEDGER, help="the craft ledger (default: %(default)s)")
    c.add_argument("--project", default=None, help="the project's name (default: the folder that holds .deslop)")
    c.set_defaults(func=_cmd_commit)

    s = sub.add_parser("show", help="print the full library entries of what was drawn")
    s.add_argument("--craft", required=True, help="the craft file, normally SITE/.deslop/craft.json")
    s.add_argument("--pool", default=str(DEFAULT_POOL), help="the library (default: assets/craft.json)")
    s.set_defaults(func=_cmd_show)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except _Unusable as e:
        return _fail(str(e))


if __name__ == "__main__":
    sys.exit(main())
