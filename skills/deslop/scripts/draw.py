#!/usr/bin/env python3
"""Draws search links, moodboards and the composed direction, weighted by the owner's taste.

    python3 draw.py queries --intake PATH --taste PATH --sources PATH [--n 8] [--seed N] --out PATH
    python3 draw.py cards --intake PATH --taste PATH --audit PATH [--candidates PATH] [--pools PATH]
                          [--second-order PATH] [--ledger PATH] [--n 3] [--seed N] [--exclude ID ...]
                          [--round 1] --out PATH
    python3 draw.py compose --cards PATH --picks PATH [--candidates PATH] [--pools PATH]
                            [--refused ID ...] --out PATH
    python3 draw.py confirm --dir PATH
    python3 draw.py commit --direction PATH [--ledger PATH] [--project NAME]

`cards` sets a direction.json beside its cards.json aside: it came from the
boards being replaced. `compose` works on the last round in the picks file, with
the candidates.json beside the cards unless --candidates names another, and what
the cards say was refused unless --refused does.
`confirm` is for a yes given in the chat; `commit` refuses a direction without
one. The ledger is ~/.claude/deslop/ledger.jsonl unless --ledger says otherwise.

Exit 0 on success, 2 on a usage or read error (including an input that fails
validation), 3 when the composed direction needs a redraw. Standard library only.
"""
from __future__ import annotations

import argparse
import functools
import itertools
import json
import math
import os
import random
import re
import secrets
import string
import sys
import urllib.parse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from shapes import (ACCENT_HUES, AXES, INTENSITIES, MAX_OVERRIDES, REF_AXES, ROUNDED, SITE_TYPES, TRAITS, surface_look,
                    validate_candidates, validate_cards, validate_direction, validate_intake, validate_picks, validate_taste)
from stage_base import forgiving_console, keep_private, write_json

LOW_CONFIDENCE_WEIGHT = 0.5
MAX_TRIES = 40
MIN_TERM = 3  # a private term with fewer letters ("C++") is only matched as written

ASSETS = Path(__file__).resolve().parent.parent / "assets"
DETECTORS = ASSETS / "detectors.json"
DEFAULT_LEDGER = "~/.claude/deslop/ledger.jsonl"
BUDGET = {"calm": (0, 2), "balanced": (1, 2), "bold": (2, 3)}  # loud and medium parts a board may hold
KEEP_PERCENT, KEEP_MIN = 60, 4   # the best-fitting share of an axis that stays in the draw
KEEP_SURFACES = 10               # at one intensity, the surfaces fit an owner about equally well, so all of them stay
RECENT_WEIGHT, LEDGER_WINDOW = 0.2, 5
FOUND_WEIGHT = 1.5               # a candidate Claude found itself
KEEP_MOST = 3              # parts of the first set that may stay on new boards
LOOKS = ("type", "palette", "layout")  # what people see first: one of them is always new on new boards
MAX_BOARD_TRIES = 200
DEAL_AGAIN_AFTER = 100           # tries before the loud and medium slots move away from where the scan put them
PULL_PER_TRY = 0.04              # how much harder each try pulls toward a leaning still missing
MIN_DIFFERENT = 4                # axes on which any two boards differ
NEVER_SHARED = ("type", "palette", "layout", "surface")
LOOKS_OWED = frozenset(("rounded", "depth"))  # rounded corners, and a soft shadow or a gradient: ordinary tools, so the owner always sees them
NO_SIGNATURE = "signature.none"
NO_MOTION = "motion.none"
FROM_POOL = "pool"               # `from` in a direction: a part none of the boards held
RETURNED = "returned"            # `from` in a direction: a part the owner refused, back for want of another
SET_ASIDE = "the direction made from the earlier boards is set aside as direction-previous.json"
FONT_SHORTLIST = "TY-01"
FAMILY_KEYS = ("family", "families", "font", "fonts")
NOTHING: frozenset = frozenset()
HUE_NAMES = list(ACCENT_HUES)
LABELS = {"references": "From your references", "wildcard": "A surprise",
          "pool": "Suggested by us"}
# the axis a scan rule speaks for; the id prefix decides when the category says nothing
CATEGORY_AXIS = {"typography": "type", "color": "palette", "layout": "layout", "components": "surface",
                 "motion": "motion", "imagery": "imagery", "iconography": "imagery"}
PREFIX_AXIS = {"TY": "type", "CL": "palette", "LA": "layout", "CO": "surface", "MO": "motion"}


def fit(traits: Dict[str, float], taste: Dict[str, Any]) -> float:
    """Weighted mean over the given traits of 1 - |value - score| / 4.

    A trait the owner scored with low confidence counts half. Traits missing
    from the taste are skipped; with nothing to compare the answer is 0.5.
    """
    known = taste.get("traits") or {}
    total = 0.0
    weight_sum = 0.0
    for name, value in traits.items():
        entry = known.get(name)
        if not isinstance(entry, dict) or "score" not in entry:
            continue
        w = LOW_CONFIDENCE_WEIGHT if entry.get("confidence") == "low" else 1.0
        total += w * (1 - abs(value - entry["score"]) / 4)
        weight_sum += w
    if weight_sum == 0:
        return 0.5
    return total / weight_sum


def _private_terms(intake: Dict[str, Any]) -> List[str]:
    """Private terms, stripped and casefolded once; empty ones are skipped."""
    terms = (t.strip().casefold() for t in intake.get("private_terms", []) if isinstance(t, str))
    return [t for t in terms if t]


def _has_private(text: str, private: List[str]) -> bool:
    """True when a term is in the text as written, or once spaces, hyphens and other signs count as the same."""
    folded, slug = text.casefold(), _slug(text)
    return any(t in folded or (len(_slug(t)) >= MIN_TERM and _slug(t) in slug) for t in private)


_NOT_A_NAME = frozenset("the and for with from von van der den ltd inc llc pvt".split())


def _name_words(intake: Dict[str, Any]) -> frozenset:
    """The single words of private names ("Kaveh Lindgren", a term with capitals), casefolded: one of them alone
    already says who it is. They are kept out of the owner's part of a search, and only as whole words."""
    return frozenset(w.casefold() for t in intake.get("private_terms", []) if isinstance(t, str)
                     for w in re.findall(r"[^\W\d_]+", t)
                     if len(w) >= MIN_TERM and w != w.lower() and w.casefold() not in _NOT_A_NAME)


def _names_somebody(text: str, names: frozenset) -> bool:
    return any(w.casefold() in names for w in re.findall(r"[^\W\d_]+", text))


def _usable_anchors(intake: Dict[str, Any], private: List[str]) -> List[str]:
    names = _name_words(intake)
    personal: List[str] = []
    domain: List[str] = []
    for a in intake.get("anchors", []):
        text = a["text"].strip()
        if text and not _has_private(text, private) and not _names_somebody(text, names):
            (domain if a.get("kind") == "domain" else personal).append(text)
    # a job title or industry is the weakest anchor: use it only when nothing else is left
    return personal or domain


# A search is short: one noun of the owner's and at most one thing more. Sites answer a sentence with nothing.
QUERY_WORDS = 4   # words in a whole search
NOUN_WORDS = 3    # words in the owner's part of it
PER_SOURCE = 2    # searches on one site in a draw
_ARTICLES = frozenset("a an the my our your his her their its some".split())
_SPEAKERS = frozenset("i we you he she they it there this that these those".split())
_NOUN_ENDS = re.compile(r"[,;:.!?()\n]|\s(?:in|on|at|of|for|from|with|without|that|which|who|where|when|while|and|or|by|to|near"
                        r"|after|before|because|since|is|was|are|were)\s", re.I)


def _short_noun(text: str) -> str:
    """A noun of at most three words out of what the owner wrote, or "" when it holds none.
    "a fountain pen that leaks" gives "fountain pen"; a sentence about somebody gives nothing."""
    def bare(part: str) -> List[str]:
        words = part.strip(" \"'.,;:!?").split()
        while words and words[0].casefold() in _ARTICLES:
            words = words[1:]
        return words

    words = bare(text)
    if len(words) > NOUN_WORDS:
        words = bare(_NOUN_ENDS.split(" ".join(words) + " ", maxsplit=1)[0])
    if not 1 <= len(words) <= NOUN_WORDS or words[0].casefold() in _SPEAKERS or re.search(r"['\u2019]s$", words[0]):
        return ""  # nothing left, still a sentence, or somebody's
    return " ".join(words)


def search_words(intake: Dict[str, Any]) -> Tuple[List[str], List[Dict[str, str]]]:
    """The owner's nouns for the searches, and what was left out: [{"text", "why": "private" or "long"}].
    They are `search_words` when the intake has any, otherwise the short nouns in the anchors."""
    private, names = _private_terms(intake), _name_words(intake)
    given = intake.get("search_words")
    given = [" ".join(w.split()) for w in given if isinstance(w, str) and w.strip()] if isinstance(given, list) else []
    words: List[str] = []
    left_out: List[Dict[str, str]] = []
    for text in given or [_short_noun(a) for a in _usable_anchors(intake, private)]:
        if not text or text.casefold() in (w.casefold() for w in words):
            continue
        if _has_private(text, private) or _names_somebody(text, names):
            left_out.append({"text": text, "why": "private"})
        elif len(text.split()) > NOUN_WORDS:
            left_out.append({"text": text, "why": "long"})
        else:
            words.append(text)
    return words, left_out


def _fill(source: Dict[str, Any], text: str) -> str:
    return source["search_url"].replace("{q}", urllib.parse.quote(text, safe=""))


def draw_queries(intake: Dict[str, Any], taste: Dict[str, Any], sources: Dict[str, Any],
                 n: int = 8, seed: Optional[int] = None) -> Dict[str, Any]:
    """Draw n searches, each with a link for the owner: one of their nouns plus one kind of thing or one style,
    as the source's `adds` allows ("web" and "print" things, "style"). A source that adds nothing gets the noun."""
    if seed is None:
        seed = secrets.randbits(32)
    rng = random.Random(seed)
    private = _private_terms(intake)
    nouns, _ = search_words(intake)
    # drop any medium or tag whose own text carries a private term
    clean_tags = [t for t in sources["quality_tags"] if not _has_private(t["text"], private)]
    mediums = [m for m in sources["mediums"] if not _has_private(m["text"], private)]
    if not nouns or n <= 0:
        return {"seed": seed, "queries": []}

    ranked = sorted(clean_tags, key=lambda t: -fit(t["traits"], taste))
    extras = {  # what can follow the noun; of the styles, the half that best fits the taste
        "web": [("medium", m["text"]) for m in mediums if m["web"]],
        "print": [("medium", m["text"]) for m in mediums if not m["web"]],
        "style": [("tag", t["text"]) for t in ranked[:max(1, (len(ranked) + 1) // 2)]],
    }
    srcs = sources["sources"]
    in_print = [s for s in srcs if "print" in s["adds"]] if extras["print"] else []
    forced = rng.randrange(n) if in_print else -1  # this one always asks for a thing that is not a website

    picked: List[Dict[str, Any]] = []
    seen = set()
    for i in range(n):
        used = [q["source"] for q in picked]
        free = [s for s in (in_print if i == forced else srcs) if used.count(s["id"]) < PER_SOURCE]
        for _ in range(MAX_TRIES if free else 0):
            source = rng.choices(free, weights=[s["weight"] for s in free])[0]
            kinds = ["print"] if i == forced else [k for k in source["adds"] if extras[k]]
            noun = rng.choice(nouns)
            key, extra = rng.choice(extras[rng.choice(kinds)]) if kinds else ("", "")
            text = (noun + " " + extra).strip()
            # a term can also span the join, so check the assembled text
            if text not in seen and len(text.split()) <= QUERY_WORDS and not _has_private(text, private):
                break
        else:
            continue
        seen.add(text)
        picked.append({"source": source["id"], "text": text, "url": _fill(source, text), "anchor": noun,
                       "medium": extra if key == "medium" else "", "tag": extra if key == "tag" else ""})
    return {"seed": seed, "queries": picked}


# ------------------------------------------------------------------ boards

def rule_axis(rule: Dict[str, Any]) -> Optional[str]:
    """The axis a scan rule, or a finding made by it, speaks for."""
    return CATEGORY_AXIS.get(rule.get("category")) or PREFIX_AXIS.get(str(rule.get("id"))[:2])


@functools.lru_cache(maxsize=None)
def _scan_rules(path: Path) -> List[Dict[str, Any]]:
    """The scanner's rules, read once; empty when the file cannot be read."""
    try:
        return [r for r in json.loads(path.read_text(encoding="utf-8"))["rules"] if isinstance(r, dict)]
    except (OSError, ValueError, KeyError, TypeError):
        return []


@functools.lru_cache(maxsize=None)
def _shortlist(path: Path) -> frozenset:
    """The AI font shortlist: the names in rule TY-01, as _family_name writes them."""
    return frozenset(_family_name(name) for r in _scan_rules(path) if r.get("id") == FONT_SHORTLIST
                     for name in str(r.get("pattern", "")).split("|"))


def _rank_axes(axes: List[str], audit: Dict[str, Any], rng: random.Random) -> Tuple[List[str], Dict[str, int]]:
    """The axes, worst first, and how many rules fired on each; the seed settles ties.

    Worst means the largest share of the axis's rules that fired, so an axis
    with many rules does not win on numbers alone. Without the rule file the
    number that fired decides.
    """
    fired: Dict[str, set] = {ax: set() for ax in axes}
    for f in audit.get("findings") or []:
        if not f.get("locked") and rule_axis(f) in fired:
            fired[rule_axis(f)].add(f["id"])
    counts = {ax: len(ids) for ax, ids in fired.items()}
    rules = Counter(rule_axis(r) for r in _scan_rules(DETECTORS)
                    if r.get("pack") in ("core", audit.get("site_type")))
    if rules:
        shares = {ax: counts[ax] / rules[ax] if rules.get(ax) else 0.0 for ax in axes}
    else:
        shares = {ax: float(n) for ax, n in counts.items()}
    order = list(axes)
    rng.shuffle(order)
    order.sort(key=lambda ax: -shares[ax])  # stable, so tied axes stay in shuffled order
    return order, counts


def _locked_axes(intake: Dict[str, Any]) -> List[str]:
    locks = intake.get("locks") or {}
    return [ax for ax, key in (("type", "families"), ("palette", "colors")) if (locks.get(ax) or {}).get(key)]


def _site_pages(intake: Dict[str, Any]) -> str:
    """Says multi or single. The stepper keeps the page list beside the structure; unknown counts as single."""
    pages = (intake.get("structure") or {}).get("pages", intake.get("pages"))
    count = len(pages) if isinstance(pages, list) else pages if isinstance(pages, int) else 1
    return "multi" if count > 1 else "single"


def _fits_site(option: Dict[str, Any], intake: Dict[str, Any]) -> bool:
    fits = option["spec"].get("fits") or {}
    if fits.get("pages", "both") not in ("both", _site_pages(intake)):
        return False
    sections = sum(s["status"] != "cut" for s in intake["structure"]["sections"])
    if not sections:  # the owner's sections are not known yet
        return True
    return fits.get("min_sections", 0) <= sections <= fits.get("max_sections", sections)


def _suits_site(option: Dict[str, Any], intake: Dict[str, Any]) -> bool:
    """Meant for this type of site, able to carry its sections and pages, and at odds with nothing the owner said."""
    return (intake["site_type"] in option.get("site_types", SITE_TYPES) and _fits_site(option, intake)
            and not _contradicts(option, intake))


def _contradicts(option: Dict[str, Any], intake: Dict[str, Any]) -> bool:
    """`needs` a figure and there is none among the proof, or the owner keeps what its `unless_kept` words name."""
    if option.get("needs") == "figure" and not any(re.search(r"\d", p["claim"]) for p in intake.get("proof") or []):
        return True
    words = option.get("unless_kept")
    if not words:
        return False
    structure = intake["structure"]
    said = list(intake.get("must_keep") or []) + [structure.get("first_screen")]
    said += [s.get(k) for s in structure["sections"] if s["status"] != "cut" for k in ("name", "purpose")]
    return bool(re.search(r"(?i)\b(?:%s)" % "|".join(map(re.escape, words)), "\n".join(t for t in said if isinstance(t, str))))


def out_of_date(cards: Dict[str, Any], intake: Dict[str, Any], taste: Dict[str, Any], pools: Dict[str, Any],
                candidates: Optional[List[dict]] = None) -> str:
    """Why boards drawn earlier no longer answer what the owner says now, or "" when they still do.

    They answer it while the locked and kept axes and the mode are the ones they
    were drawn for, and every part on them could still be drawn: it suits the
    site (its type, its sections, its pages and what the owner keeps) and the taste allows it. How well
    a part fits the taste does not count, so new scores alone change nothing.
    """
    if set(cards.get("locked_axes") or []) != set(_locked_axes(intake)):
        return "the brand fonts or colours to keep have changed since cards.json was drawn"
    if set(cards.get("kept_axes") or []) != set(intake.get("keep_axes") or []):
        return "the parts of the look to keep have changed since cards.json was drawn"
    if cards.get("mode") != taste["mode"]:
        return "cards.json was drawn for a %s taste, and it is %s now" % (cards.get("mode"), taste["mode"])
    options = {o["id"]: o for o in pools["options"] + (candidates or [])}
    if cards.get("round", 1) == 1 and any(c["axis"] == "signature" for c in candidates or []) and \
            all(c["picks"].get("signature") == NO_SIGNATURE for c in cards["cards"]):
        return "the personal touches in candidates.json were written after cards.json was drawn"
    for c in cards["cards"]:
        for ax, oid in c["picks"].items():
            if oid not in options or ax == "signature":
                continue
            if not _suits_site(options[oid], intake):
                return "the %s on board %s no longer suits the site, its structure or what has to stay" % (ax, c["id"])
            if not _taste_allows(options[oid], taste):
                return "the %s on board %s is of a kind or a strength the owner no longer wants" % (ax, c["id"])
    return ""


def _taste_allows(option: Dict[str, Any], taste: Dict[str, Any]) -> bool:
    """Nothing the owner turned down and no more movement than they want: a limit, where `fit` is a preference."""
    return option["axis"] != "motion" or _motion_allowed(option, taste["motion"])


def _motion_allowed(option: Dict[str, Any], motion: Dict[str, Any]) -> bool:
    kind = option["spec"].get("kind")
    if kind in motion["disliked"]:
        return False
    if motion["appetite"] == 0:
        return kind == "none"
    return INTENSITIES.index(option["intensity"]) < motion["appetite"]


def _is_owners(option: Dict[str, Any]) -> bool:
    return option.get("origin") == "owner"


@functools.lru_cache(maxsize=None)
def _family_name(value: str) -> str:
    """One font name to compare by: the first of a stack, without quotes, spare spaces or a Variable suffix."""
    name = " ".join(value.split(",")[0].strip(" \t\n\"'`").split()).casefold()
    return re.sub(r" (?:variable|var|vf)$", "", name)


def _families(spec: Any, named: bool = False) -> Iterable[str]:
    """Every font name in a spec, at any depth, under a key that holds font names."""
    if isinstance(spec, str) and named:
        yield _family_name(spec)
    elif isinstance(spec, list):
        for item in spec:
            yield from _families(item, named)
    elif isinstance(spec, dict):
        for key, value in spec.items():
            yield from _families(value, named or key in FAMILY_KEYS)


def _carried(option: Dict[str, Any], second_order: Dict[str, Any]) -> List[str]:
    """Every giveaway and second-order item an option brings with it: those it names, and those its fonts are."""
    fonts = set(_families(option["spec"]))
    ids = list(option.get("carries") or [])
    if fonts & _shortlist(DETECTORS):
        ids.append(FONT_SHORTLIST)
    if fonts:
        ids += ["second-order:font:" + f for f in second_order.get("fonts") or [] if _family_name(f) in fonts]
    return list(dict.fromkeys(ids))


def eligible_options(axis: str, intake: Dict[str, Any], taste: Dict[str, Any], pools: Dict[str, Any],
                     second_order: Dict[str, Any], candidates: Optional[List[dict]] = None,
                     ledger: Optional[List[dict]] = None, exclude: Optional[List[str]] = None) -> List[dict]:
    """The options and candidates that may be drawn for an axis, before taste is considered.

    What the owner took from a reference is exempt from the second-order list
    and the ledger: they chose it, so it gets a warning instead.
    """
    latest = set(ledger[-1]["picks"].values()) if ledger else set()
    out = []
    for o in pools["options"] + (candidates or []):
        if o["axis"] != axis or o["id"] in (exclude or []):
            continue
        if not _suits_site(o, intake):
            continue
        if not _taste_allows(o, taste):
            continue
        if not _is_owners(o) and (o["id"] in latest or _carried(o, second_order)):
            continue
        out.append(o)
    return out


class _Field:
    """What each axis may draw from and at what weight, worked out once per call."""

    def __init__(self, intake: Dict[str, Any], taste: Dict[str, Any], pools: Dict[str, Any],
                 second_order: Dict[str, Any], candidates: List[dict], ledger: List[dict], exclude: List[str],
                 axes: List[str]) -> None:
        self.options = {o["id"]: o for o in pools["options"] + candidates}
        self.fits = {oid: fit(o.get("traits") or {}, taste) for oid, o in self.options.items()}
        self.recent = {oid for e in ledger[-LEDGER_WINDOW:] for oid in e["picks"].values()}
        self.latest = set(ledger[-1]["picks"].values()) if ledger else set()
        self.clashes = _clashes(self.options)
        # An exclusion gives way only when an axis would be left with nothing: first the ledger, then
        # what the owner was already shown. The site, the taste and the giveaways never give way.
        self.eligible: Dict[str, List[List[dict]]] = {}
        for ax in axes:
            self.eligible[ax] = [
                sorted(eligible_options(ax, intake, taste, pools, second_order, candidates, led, exc),
                       key=lambda o: -self.fits[o["id"]])
                for led, exc in ((ledger, exclude), ([], exclude), ([], []))]
        self._slots: Dict[Tuple[str, str, bool], Tuple[List[str], List[float]]] = {}

    def owners(self, axis: str) -> List[str]:
        return [o["id"] for o in self.eligible[axis][0] if _is_owners(o)]

    def _weight(self, o: Dict[str, Any]) -> float:
        w = o.get("weight", 1.0) * (0.5 + self.fits[o["id"]])
        if o["id"] in self.recent:
            w *= RECENT_WEIGHT
        if o.get("origin") == "claude":
            w *= FOUND_WEIGHT
        return w

    def slot(self, axis: str, level: str, found: bool) -> Tuple[List[str], List[float]]:
        """Ids and weights of the options at one intensity; empty when the axis has none for this owner.

        `found` says whether Claude's own candidates may be drawn too.
        """
        key = (axis, level, found)
        if key not in self._slots:
            self._slots[key] = ([], [])
            # only a quiet part may bring back an excluded option: a loud or medium slot moves on instead
            for ranked in self.eligible[axis] if level == "quiet" else self.eligible[axis][:1]:
                ranked = [o for o in ranked if not _is_owners(o)]
                kept = {o["id"] for o in ranked[:max(KEEP_MIN, -(-len(ranked) * KEEP_PERCENT // 100))]}
                usable = [o for o in ranked if o["intensity"] == level and (found or "origin" not in o)]
                # A level with fewer than four of the axis's best fits is filled up with the next best. Those fit
                # less well, and their weight says so; without them, owners with similar scans see the same boards.
                best = [o for o in usable if o["id"] in kept]
                best += [o for o in usable if o["id"] not in kept][:max(0, (KEEP_SURFACES if axis == "surface" else KEEP_MIN) - len(best))]
                if best:
                    self._slots[key] = ([o["id"] for o in best], [self._weight(o) for o in best])
                    break
        return self._slots[key]

    def fresh(self, axis: str, level: str, found: bool, earlier: List[Dict[str, str]]) -> Tuple[List[str], List[float]]:
        """The slot's options, without the fonts, colours, layout or surface an earlier board already has."""
        ids, weights = self.slot(axis, level, found)
        used = {e.get(axis) for e in earlier} if axis in NEVER_SHARED else NOTHING
        left = [(i, w) for i, w in zip(ids, weights) if i not in used]
        return [i for i, _ in left], [w for _, w in left]

    def looks(self, oid: Optional[str]) -> set:
        """Which of the two looks every set of boards has to show this surface has: rounded corners, and depth."""
        look = surface_look(self.options[oid].get("spec") or {}) if oid in self.options else {}
        return ({"rounded"} if look.get("radius", 0) >= ROUNDED else set()) | (
            {"depth"} if look.get("shadow") == "soft" or look.get("gradient") else set())

    def showing(self, level: str, found: bool, owed: set, used: set) -> Tuple[List[str], List[float]]:
        """The surfaces with every look still owed: at this intensity, or else quiet ones, which fit any budget.

        The best fits come first, as in `slot`; when none of them has the looks, any surface this owner may have does.
        """
        for lv in dict.fromkeys((level, "quiet")):
            ids, weights = self.slot("surface", lv, found)
            able = [(i, w) for i, w in zip(ids, weights) if i not in used and owed <= self.looks(i)]
            for tier in () if able else self.eligible["surface"]:
                able = able or [(o["id"], self._weight(o)) for o in tier if o["intensity"] == lv and not _is_owners(o)
                                and o["id"] not in used and (found or "origin" not in o) and owed <= self.looks(o["id"])]
            if able:
                return [i for i, _ in able], [w for _, w in able]
        return [], []

    def lean(self, ids: Iterable[str], trait: str) -> int:
        """-1 or 1 for the way these options lean together on a trait, 0 for neither."""
        total = sum((self.options[i].get("traits") or {}).get(trait, 0) for i in ids if i in self.options)
        return (total > 0) - (total < 0)

    def toward(self, oid: str, wanted: Dict[str, int]) -> float:
        """How far an option leans the wanted way, summed over the wanted traits."""
        return sum(self.options[oid]["traits"].get(t, 0) * sign for t, sign in wanted.items())

    def level(self, oid: str) -> str:
        return self.options.get(oid, {}).get("intensity", "quiet")  # a signature is quiet


def _clashes(options: Dict[str, dict]) -> Dict[str, set]:
    """Option id to the ids it must not share a board with, read both ways."""
    out: Dict[str, set] = {}
    for oid, o in options.items():
        for other in o.get("avoid_with") or []:
            out.setdefault(oid, set()).add(other)
            out.setdefault(other, set()).add(oid)
    return out


def _slug(text: str) -> str:
    return re.sub(r"[\W_]+", "-", text.casefold()).strip("-")


def _signature_form(pick: str) -> str:
    """`signature.<form>`: what an old ledger line may keep of a signature. The owner's words in it are theirs alone."""
    return "signature." + pick.rsplit(".", 1)[-1]


def _deal_ideas(candidates: List[dict], boards: int, ledger: List[dict], exclude: List[str], refused: List[str],
                rng: random.Random) -> List[str]:
    """One written personal touch per board, none twice and none that was refused; NO_SIGNATURE where none is left.

    An idea not shown yet comes before one that was, and the form the last
    project used comes after the others. Forms used before that only get rarer.
    """
    ideas = [c for c in candidates if c["axis"] == "signature" and c["id"] not in refused]
    used = [e["picks"].get("signature") for e in ledger[-LEDGER_WINDOW:]] or [None]

    def turn(c: Dict[str, Any]) -> Tuple[bool, bool, float]:
        form = "signature." + c["spec"]["form"]
        weight = RECENT_WEIGHT if form in used else 1.0
        return c["id"] in exclude, form == used[-1], -rng.random() ** (1 / weight)

    return ([c["id"] for c in sorted(ideas, key=turn)] + [NO_SIGNATURE] * boards)[:boards]


def _place_references(field: _Field, axes: List[str], boards: int, budget: Tuple[int, int],
                      rng: random.Random) -> List[Dict[str, str]]:
    """Put the parts the owner liked on the reference boards: {axis: candidate id} per board.

    Of all the ways to place them, take one where no board holds everything from
    one reference and, with two parts or more, none is left without any; then the
    one closest to the mode's budget, then the most even.
    """
    ways = []
    for ax in axes:
        ids = field.owners(ax)
        if ids:
            ids = rng.sample(ids, min(len(ids), boards))
            ways.append([(ax, dict(zip(ids, order))) for order in itertools.permutations(range(boards), len(ids))])
    best: List[List[Dict[str, str]]] = []
    best_cost = None
    for combo in itertools.product(*ways):
        placed: List[Dict[str, str]] = [{} for _ in range(boards)]
        shares: Dict[str, List[int]] = {}
        for ax, where in combo:
            for oid, b in where.items():
                placed[b][ax] = oid
                for ref in field.options[oid].get("refs") or []:
                    shares.setdefault(ref, [0] * boards)[b] += 1
        whole = sum(sum(s) > 1 and max(s) == sum(s) for s in shares.values())
        over = sum(max(0, -left) for p in placed for left in _left(field, p, budget))
        uneven = sum(max(s) - min(s) for s in shares.values())
        held = [len(p) for p in placed]
        cost = (whole, sum(held) > 1 and min(held) == 0, over, max(held) - min(held), uneven)
        if best_cost is None or cost < best_cost:
            best, best_cost = [], cost
        if cost == best_cost:
            best.append(placed)
    return rng.choice(best)


def _left(field: _Field, placed: Dict[str, str], budget: Tuple[int, int]) -> Tuple[int, int]:
    """Loud and medium parts a board may still take; negative when the placed parts are already over."""
    levels = [field.level(oid) for oid in placed.values()]
    return budget[0] - levels.count("loud"), budget[1] - levels.count("medium")


def _slots_for(field: _Field, ranking: List[str], placed: Dict[str, str], budget: Tuple[int, int], found: bool,
               earlier: List[Dict[str, str]]) -> Dict[str, str]:
    """The intensity of each free axis: loud slots first, then medium, down the ranking.

    An axis with nothing to draw at that level passes the slot to the next one.
    """
    slots = {ax: "quiet" for ax in ranking if ax not in placed}
    for level, left in zip(("loud", "medium"), _left(field, placed, budget)):
        able = [ax for ax in slots if slots[ax] == "quiet" and field.fresh(ax, level, found, earlier)[0]]
        slots.update((ax, level) for ax in able[:max(0, left)])
    return slots


def _draw_board(rng: random.Random, field: _Field, ranking: List[str], budget: Tuple[int, int], placed: Dict[str, str],
                found: bool, earlier: List[Dict[str, str]], missing: Dict[str, set],
                owed: Iterable[str] = ()) -> Tuple[Dict[str, str], Dict[str, str], bool, int]:
    """Draw one board, up to MAX_BOARD_TRIES times. Returns the best try, its slots, whether they were
    dealt again, and how many of the draw's rules it still breaks.

    `missing` holds, per low-confidence trait, the leanings no earlier board has. The longer a board
    fails to show one, the harder the draw pulls toward it. After DEAL_AGAIN_AFTER tries the loud and
    medium slots are dealt at random instead of by the scan: as many as before, in other places.
    `owed` are the looks of a surface that no other board shows or can still show, so this one must.
    """
    axes = [ax for ax in REF_AXES if ax in ranking]
    wanted = {t: next(iter(signs)) for t, signs in missing.items() if len(signs) == 1}
    slots = _slots_for(field, ranking, placed, budget, found, earlier)
    best = None
    for attempt in range(MAX_BOARD_TRIES):
        if attempt >= DEAL_AGAIN_AFTER:
            slots = _slots_for(field, rng.sample(ranking, len(ranking)), placed, budget, found, earlier)
        chosen: Dict[str, str] = {}
        for ax in axes:
            if ax in placed:
                chosen[ax] = placed[ax]
                continue
            ids, weights = field.showing(slots[ax], found, set(owed), {e.get(ax) for e in earlier}) if ax == "surface" and owed else ([], [])
            if not ids:
                ids, weights = field.fresh(ax, slots[ax], found, earlier)
            if not ids:  # every quiet one is taken: sharing one beats having none
                ids, weights = field.slot(ax, slots[ax], found)
            if wanted and attempt:
                pull = PULL_PER_TRY * attempt
                weights = [w * math.exp(pull * field.toward(i, wanted)) for i, w in zip(ids, weights)]
            if ids:
                chosen[ax] = rng.choices(ids, weights)[0]
        cost = (_broken_rules(field, chosen, earlier),
                sum(bool(signs) and field.lean(chosen.values(), t) not in signs for t, signs in missing.items()))
        if best is None or cost < best[0]:
            best = (cost, chosen, slots, attempt >= DEAL_AGAIN_AFTER)
        if cost == (0, 0):
            break
    cost, chosen, slots, dealt_again = best
    return chosen, slots, dealt_again, cost[0]


def _broken_rules(field: _Field, chosen: Dict[str, str], earlier: List[Dict[str, str]]) -> int:
    """How often a board repeats an earlier one's type, colours, layout or surface, sits too close to one, or pairs parts that clash."""
    ids = set(chosen.values())
    broken = sum(bool(field.clashes.get(oid, NOTHING) & ids) for oid in ids)
    for e in earlier:  # the personal touch is not in this yet: it is always another one, and says little about the look
        broken += sum(chosen[ax] == e.get(ax) for ax in NEVER_SHARED if ax in chosen)
        broken += sum(chosen[ax] != e.get(ax) for ax in chosen) < min(MIN_DIFFERENT, len(chosen))
    return broken


def draw_cards(intake: Dict[str, Any], taste: Dict[str, Any], audit: Dict[str, Any], pools: Dict[str, Any],
               second_order: Dict[str, Any], candidates: Optional[List[dict]] = None,
               ledger: Optional[List[dict]] = None, n: int = 3, seed: Optional[int] = None,
               exclude: Optional[List[str]] = None, round_no: int = 1,
               refused: Optional[List[str]] = None) -> Dict[str, Any]:
    """Draw n moodboards in the cards.json shape: one option per axis the owner has not locked or kept.

    `exclude` holds what comes back only for want of anything else, `refused` the
    personal touches that never do.
    """
    candidates, ledger, exclude = candidates or [], ledger or [], exclude or []
    problems = validate_candidates(candidates)
    if problems:
        raise ValueError("\n  ".join(problems))
    if seed is None:
        seed = secrets.randbits(32)
    rng = random.Random(seed)
    locked = _locked_axes(intake)
    kept = [ax for ax in AXES if ax in (intake.get("keep_axes") or [])]
    in_play = [ax for ax in AXES if ax not in locked and ax not in kept]
    axes = [ax for ax in in_play if ax != "signature"]
    budget = BUDGET[taste["mode"]]

    field = _Field(intake, taste, pools, second_order, candidates, ledger, exclude, axes)
    ranking, counts = _rank_axes(axes, audit, rng)
    ideas = _deal_ideas(candidates, n, ledger, exclude, refused or [], rng) if "signature" in in_play else []
    from_owner = any(field.owners(ax) for ax in axes)
    reference_boards = min(2, max(1, n - 1)) if from_owner else 0
    placed = _place_references(field, axes, reference_boards, budget, rng) if from_owner else []
    missing = {t: {-1, 1} for t in TRAITS if taste["traits"][t]["confidence"] == "low"}

    cards: List[Dict[str, Any]] = []
    for i in range(n):
        mine = placed[i] if i < reference_boards else {}
        origin = "references" if mine else "wildcard" if from_owner and i >= reference_boards else "pool"
        owed = set()
        if i == n - 1 and "surface" in axes and "surface" not in mine:  # the last board makes up for what the others lack
            owed = LOOKS_OWED - set().union(*(field.looks(c["picks"].get("surface")) for c in cards))
        picks, slots, dealt_again, broken = _draw_board(
            rng, field, ranking, budget, mine, origin != "wildcard", [c["picks"] for c in cards], missing, owed)
        if ideas:
            picks["signature"] = ideas[i]
        for t in missing:
            missing[t].discard(field.lean(picks.values(), t))
        levels = {ax: field.level(oid) for ax, oid in picks.items()}
        warnings = [{"axis": ax, "ids": _carried(field.options[oid], second_order)} for ax, oid in mine.items()]
        cards.append({
            "id": string.ascii_uppercase[i], "label": LABELS[origin], "picks": picks, "origin": origin,
            "warnings": [w for w in warnings if w["ids"]],
            "loud_axes": [ax for ax, level in levels.items() if level == "loud"],
            "levels": levels, "refs": _card_refs(intake, field, mine),
            "why": _why(field, picks, mine, slots, dealt_again, counts, budget, exclude, broken, origin),
        })

    on_boards = {oid for c in cards for oid in c["picks"].values()}
    last_hue = next((e["accent_hue"] for e in reversed(ledger) if e.get("accent_hue") in HUE_NAMES), None)
    return {
        **({"last_hue": last_hue} if last_hue else {}),  # the direction made from these boards gets another one
        "seed": seed, "mode": taste["mode"], "round": round_no, "locked_axes": locked, "kept_axes": kept,
        "cards": cards,
        "unspanned": [t for t, signs in missing.items() if signs],
        "unplaced": [c["id"] for c in candidates
                     if _is_owners(c) and c["id"] not in on_boards and c["id"] not in exclude],
        "empty_axes": [ax for ax in axes if any(ax not in c["picks"] for c in cards)],
        "by_fit": _by_fit(field, axes, bool(ideas)),
        "excluded": exclude,
    }


def _by_fit(field: _Field, axes: List[str], signature: bool) -> Dict[str, List[str]]:
    """Per axis, every pool option this owner may have: what compose falls back on in round 2.

    Best fit first, with the last project's part at the end. What earlier boards
    showed is in it too, since only compose knows what was refused.
    """
    out = {ax: [o["id"] for o in sorted(field.eligible[ax][-1], key=lambda o: o["id"] in field.latest)
                if "origin" not in o] for ax in axes}
    if signature:
        out["signature"] = [NO_SIGNATURE]
    return out


def _card_refs(intake: Dict[str, Any], field: _Field, placed: Dict[str, str]) -> List[Dict[str, str]]:
    """The owner's references a board was built from, each saying which parts came from it."""
    out = []
    for r in intake.get("references") or []:
        parts = [ax for ax, oid in placed.items() if r["id"] in (field.options[oid].get("refs") or [])]
        if parts:
            where = {k: r[k] for k in ("url", "file") if r.get(k)}
            out.append({"id": r["id"], **where, "note": "Taken from it: %s." % ", ".join(parts)})
    return out


def _why(field: _Field, picks: Dict[str, str], placed: Dict[str, str], slots: Dict[str, str],
         dealt_again: bool, counts: Dict[str, int], budget: Tuple[int, int], exclude: List[str], broken: int,
         origin: str) -> List[str]:
    """Plain reasons for a board, for the owner and the decision log."""
    out = ["%s: you liked it in %s." % (ax, ", ".join(field.options[oid].get("refs") or ["a reference"]))
           for ax, oid in placed.items()]
    if origin == "wildcard":
        out.append("Drawn from the pools within your taste, with nothing from your references.")
    for ax, level in slots.items():
        if level != "quiet" and ax in picks and field.level(picks[ax]) == level:
            reason = "by the luck of the draw"
            if dealt_again:
                reason = "to show you a side the quiz left open"
            elif counts[ax]:
                reason = "because the scan found %d giveaway%s there" % (counts[ax], "" if counts[ax] == 1 else "s")
            out.append("%s: %s, %s." % (ax, level, reason))
    if min(_left(field, placed, budget)) < 0:
        out.append("Holds more strong parts than your taste usually asks for, because you liked them.")
    again = [ax for ax, oid in picks.items() if ax not in placed and oid in exclude]
    if again:
        out.append("Shown again because nothing else is left: %s." % ", ".join(again))
    if broken:
        out.append("Shares more with another board than it should, or pairs two parts that clash: "
                   "too few options are left.")
    return out


# ----------------------------------------------------------------- compose

class SwapRefused(ValueError):
    """A part the owner asked to swap in breaks a rule: `rule` is clash, budget or giveaways, `part` the one asked
    for and `against` what it breaks the rule with."""

    def __init__(self, rule: str, part: Dict[str, Any], against: List[Dict[str, Any]]):
        super().__init__("%s cannot be used: %s, with %s" % (part["id"], rule, ", ".join(a["id"] for a in against)))
        self.rule, self.part, self.against = rule, part, against


def _accent_hue(cards: Dict[str, Any], palette: Optional[dict]) -> Dict[str, Any]:
    """The hue for an accent the owner named no source for, drawn from the seed so that nobody picks a favourite.
    Nothing when the colours are locked, kept or out of the owner's own reference: those bring their hue."""
    if palette is None or _is_owners(palette) or "palette" in {*(cards.get("locked_axes") or []), *(cards.get("kept_axes") or [])}:
        return {}
    name = random.Random("accent %s" % cards["seed"]).choice([h for h in HUE_NAMES if h != cards.get("last_hue")])
    return {"accent_hue": {"name": name, "degrees": list(ACCENT_HUES[name])}}


def compose(cards: Dict[str, Any], picks: Dict[str, Any], pools: Dict[str, Any],
            refused: Optional[List[str]] = None, candidates: Optional[List[dict]] = None) -> Dict[str, Any]:
    """Turn one round of reactions into a direction in the direction.json shape.

    The picked board is the base and a liked part wins: what the owner liked on
    another board takes the place of a base part they turned down (disliked, or
    carrying a giveaway without a yes) or said nothing about. The mix that uses
    the most liked parts is taken; ties go by axis and then by board order. A
    part from another board never clashes with the rest or goes over the budget.
    `use` in the round names parts the owner asked to swap in, axis to board;
    one that breaks a rule raises `SwapRefused`.

    What cannot be filled is marked for redraw in round 1. In round 2, or when
    the round says `closest` because the owner would rather go on than see new
    boards, it takes the best option the owner has not refused, and a refused one
    only when nothing else is left, listed in `returned_axes`. `gave_way` lists each liked
    part that a rule kept out, `also_liked` every liked part that is not used.

    `refused` holds the ids the owner turned down in an earlier round. Left out,
    everything that round showed counts as refused.
    """
    boards = {c["id"]: c for c in cards["cards"]}
    reactions = picks.get("reactions") or {}
    last_round = max(cards.get("round", 1), picks.get("round", 1)) >= 2 or bool(picks.get("closest"))
    options = {o["id"]: o for o in pools["options"] + (candidates or [])}
    clashes = _clashes(options)
    budget = BUDGET[cards["mode"]]

    def said(cid: str, axis: str) -> Optional[str]:
        return (reactions.get(cid) or {}).get(axis)

    def warned(cid: str, axis: str) -> List[str]:
        return [i for w in boards[cid].get("warnings") or [] if w["axis"] == axis for i in w["ids"]]

    def turned_down(cid: str, axis: str) -> bool:
        """Disliked, or carrying a giveaway without a yes."""
        return said(cid, axis) == "dislike" or (bool(warned(cid, axis)) and said(cid, axis) != "like")

    base = picks.get("pick")
    if base is None:
        base = max(boards, key=lambda cid: sum(v == "like" for v in (reactions.get(cid) or {}).values()))
    elif base not in boards:
        raise ValueError("picks name board %r, which is not in the cards" % base)

    axes = [ax for ax in AXES if ax in boards[base]["picks"]]
    liked = {ax: [cid for cid, c in boards.items() if ax in c["picks"] and said(cid, ax) == "like"] for ax in axes}
    use = picks.get("use") or {}
    for ax, cid in use.items():
        if cid not in liked.get(ax, []) and (cid != base or ax not in axes or turned_down(base, ax)):
            raise ValueError("picks swap in the %s of board %r, which was not liked there" % (ax, cid))

    choices = {}  # per axis the boards its part may come from, best first; None leaves it open
    for ax in axes:
        mine = {boards[cid]["picks"][ax]: cid for cid in reversed(liked[ax])}
        others = [cid for cid in liked[ax] if mine[boards[cid]["picks"][ax]] == cid]
        if ax in use:
            choices[ax] = [use[ax]]
        elif turned_down(base, ax):
            choices[ax] = [cid for cid in others if cid != base] + [None]
        elif said(base, ax) == "like" or boards[base]["picks"][ax] in mine:
            choices[ax] = [base]
        else:
            choices[ax] = others + [base]
    mix = _best_mix(choices, boards, base, clashes, budget, options, reactions)
    if mix is None:
        raise SwapRefused(*_why_not(use, choices, boards, clashes, budget, options, reactions))
    source = {ax: cid for ax, cid in mix.items() if cid is not None}
    chosen = {ax: boards[cid]["picks"][ax] for ax, cid in source.items()}
    levels = {ax: _level_on(boards[cid], ax, options) for ax, cid in source.items()}
    unfilled = [ax for ax in axes if ax not in source and ax != "signature"]

    staying = {ax: boards[cid] for ax, cid in source.items()}
    gave_way = []
    for ax in axes:  # a liked part the rules let in would have been used, so these broke one
        for cid in itertools.takewhile(lambda cid: cid != mix[ax], choices[ax]):
            rest = {a: c for a, c in staying.items() if a != ax}
            gave_way.append(_lost(boards[cid], ax, _against(boards[cid]["picks"][ax], clashes, rest, reactions)))
    redraw_quiet = [ax for ax in unfilled if any(g["axis"] == ax and "clashes_with" not in g for g in gave_way)]

    asked = [ax for ax in AXES if ax in chosen and warned(source[ax], ax)]
    if len(asked) > MAX_OVERRIDES:
        for ax in reversed([ax for ax in use if ax in asked]):
            others = {a: staying[a] for a in asked if a != ax}
            raise SwapRefused("giveaways", _lost(boards[use[ax]], ax, []), [_held(a, c, reactions) for a, c in others.items()])
    overrides = [{"axis": ax, "ids": warned(source[ax], ax), "reason": "liked on board %s" % source[ax]}
                 for ax in asked[:MAX_OVERRIDES]]
    for ax in asked[MAX_OVERRIDES:]:
        unfilled.append(ax)
        del chosen[ax], source[ax], levels[ax]
    if "signature" in axes and "signature" not in source:  # nobody needs new boards for that: it is simply left out
        chosen["signature"], source["signature"], levels["signature"] = NO_SIGNATURE, FROM_POOL, "quiet"

    def clash(oid: str) -> bool:
        return bool(clashes.get(oid, NOTHING) & set(chosen.values()))

    def over_budget(lv: str) -> bool:
        return lv != "quiet" and list(levels.values()).count(lv) >= budget[lv == "medium"]

    returned = []
    if last_round:
        before = set(cards.get("excluded") or [] if refused is None else refused)
        for ax in unfilled:
            holders = {c["picks"][ax]: cid for cid, c in reversed(list(boards.items())) if ax in c["picks"]}
            no = before | {oid for oid, cid in holders.items() if turned_down(cid, ax)}

            def strength(oid: str) -> str:
                if oid in holders:
                    return _level_on(boards[holders[oid]], ax, options)
                return options.get(oid, {}).get("intensity", "quiet")

            ranked = (cards.get("by_fit") or {}).get(ax) or []
            free = [oid for oid in ranked if oid not in no and not clash(oid)]
            best = [oid for oid in free if strength(oid) == "quiet"]
            if ax == "motion" and NO_MOTION not in no:
                best.append(NO_MOTION)
            best += [oid for oid in free if not over_budget(strength(oid))]
            if best:
                chosen[ax], source[ax] = best[0], holders.get(best[0], FROM_POOL)
            else:  # last resort: what was refused, best fit first and a giveaway last
                back = [oid for oid in ranked if oid in no]
                back += sorted(holders, key=lambda oid: (oid not in no, bool(warned(holders[oid], ax))))
                able = [oid for oid in back if not clash(oid) and not over_budget(strength(oid))]
                chosen[ax], source[ax] = (able or back)[0], RETURNED
                returned.append({"axis": ax, "id": chosen[ax]})
            levels[ax] = strength(chosen[ax])
        unfilled, redraw_quiet = [], []

    order = [ax for ax in AXES if ax in chosen]
    unused = [_lost(boards[cid], ax, []) for ax in axes for cid in liked[ax] if boards[cid]["picks"][ax] != chosen.get(ax)]
    idea = options.get(chosen.get("signature", ""))
    form = idea["spec"]["form"] if idea else "none" if chosen.get("signature") == NO_SIGNATURE else None
    return {
        **({"signature_form": form} if form else {}),  # all the ledger may know of it
        "status": "redraw" if unfilled else "final",
        "picks": {ax: chosen[ax] for ax in order},
        "from": {ax: source[ax] for ax in order},
        "loud_axes": [ax for ax in order if levels[ax] == "loud"],
        "locked_axes": cards.get("locked_axes") or [], "kept_axes": cards.get("kept_axes") or [],
        "redraw_axes": [ax for ax in AXES if ax in unfilled],
        "redraw_quiet": redraw_quiet,
        "overrides": overrides,
        "ask_overrides": asked if len(asked) > MAX_OVERRIDES else [],
        "returned_axes": returned,
        "gave_way": _once(g for g in gave_way if chosen.get(g["axis"]) != g["id"]),
        "also_liked": _once(unused),
        **_accent_hue(cards, options.get(chosen.get("palette", ""))),
        "seed": cards["seed"],
    }


def _best_mix(choices: Dict[str, List[Optional[str]]], boards: Dict[str, Dict[str, Any]], base: str,
              clashes: Dict[str, set], budget: Tuple[int, int], options: Dict[str, dict],
              reactions: Dict[str, Any]) -> Optional[Dict[str, Optional[str]]]:
    """The board each axis takes its part from: as many liked parts as the rules allow, or None when no mix does.

    The base's own parts were drawn together, so only a part from another board
    has to fit. At most two other boards were liked per axis, so every mix is
    tried.
    """
    def fits(mix: Dict[str, Optional[str]]) -> bool:
        held = {ax: boards[cid] for ax, cid in mix.items() if cid is not None}
        levels = [_level_on(c, ax, options) for ax, c in held.items()]
        for ax, c in held.items():
            if c["id"] == base:
                continue
            lv = _level_on(c, ax, options)
            if lv != "quiet" and levels.count(lv) > budget[lv == "medium"]:
                return False
            if clashes.get(c["picks"][ax], NOTHING) & {o["picks"][a] for a, o in held.items() if a != ax}:
                return False
        return True

    def worth(mix: Dict[str, Optional[str]]) -> Tuple[int, int, List[int]]:
        good = [ax for ax, cid in mix.items() if cid and (reactions.get(cid) or {}).get(ax) == "like"]
        return len(good), sum(None in choices[ax] for ax in good), [-choices[ax].index(cid) for ax, cid in mix.items()]

    mixes = (dict(zip(choices, boards_of)) for boards_of in itertools.product(*choices.values()))
    return max((m for m in mixes if fits(m)), key=worth, default=None)


def _why_not(use: Dict[str, str], choices: Dict[str, List[Optional[str]]], boards: Dict[str, Dict[str, Any]],
             clashes: Dict[str, set], budget: Tuple[int, int], options: Dict[str, dict],
             reactions: Dict[str, Any]) -> Tuple[str, Dict[str, Any], List[Dict[str, Any]]]:
    """The rule a swap breaks, the part that breaks it (the last one asked for, when several do) and what with."""
    firm = {ax: boards[cids[0]] for ax, cids in choices.items() if len(cids) == 1 and cids[0]}
    loose = {ax: boards[cids[-1]] for ax, cids in choices.items() if cids[-1]}  # with nothing liked to dodge into
    for held in (firm, loose):
        for ax in reversed(list(use)):
            card = boards[use[ax]]
            rest = {a: c for a, c in held.items() if a != ax}
            against = _against(card["picks"][ax], clashes, rest, reactions)
            if against:
                return "clash", _lost(card, ax, []), against
            lv = _level_on(card, ax, options)
            same = [_held(a, c, reactions) for a, c in rest.items() if _level_on(c, a, options) == lv]
            if lv != "quiet" and len(same) >= budget[lv == "medium"]:
                return "budget", _lost(card, ax, []), same
    raise AssertionError("a swap was refused without a reason")


def _level_on(card: Dict[str, Any], axis: str, options: Dict[str, dict]) -> str:
    """The intensity of a board's part: what the board says, else what the option says; a signature is quiet."""
    return (card.get("levels") or {}).get(axis) or options.get(card["picks"][axis], {}).get("intensity", "quiet")


def _against(oid: str, clashes: Dict[str, set], staying: Dict[str, Dict[str, Any]],
             reactions: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The parts that stay, given as axis to board, that an option must not share a board with."""
    return [_held(ax, c, reactions) for ax, c in staying.items() if c["picks"][ax] in clashes.get(oid, NOTHING)]


def _held(axis: str, card: Dict[str, Any], reactions: Dict[str, Any]) -> Dict[str, Any]:
    """A part that stays, for a message: where it is from and whether the owner liked it."""
    return {"axis": axis, "id": card["picks"][axis], "board": card["id"],
            "liked": (reactions.get(card["id"]) or {}).get(axis) == "like"}


def _lost(card: Dict[str, Any], axis: str, against: List[Dict[str, Any]]) -> Dict[str, Any]:
    """A liked part that had to give way and the board it was liked on; without `clashes_with`, to the budget."""
    lost = {"axis": axis, "id": card["picks"][axis], "board": card["id"]}
    return dict(lost, clashes_with=against) if against else lost


def _once(lost: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The same list without the part two boards shared named twice."""
    return list({g["id"]: g for g in reversed(list(lost))}.values())[::-1]


# -------------------------------------------------------------- second set

def keep_problem(cards: Dict[str, Any], keep: Dict[str, str]) -> str:
    """Why these parts cannot all stay on new boards: too_many, same_look, or nothing.

    Three at most, and one of fonts, colours and layout is always drawn again
    (of those the owner has not locked), or the new boards look like the old.
    """
    if len(keep) > KEEP_MOST:
        return "too_many"
    looks = looks_in_play(cards)
    return "same_look" if looks and all(ax in keep for ax in looks) else ""


def looks_in_play(cards: Dict[str, Any]) -> List[str]:
    return [ax for ax in LOOKS if any(ax in c["picks"] for c in cards["cards"])]


def carry_over(cards: Dict[str, Any], picks: Dict[str, Any], pools: Dict[str, Any],
               candidates: Optional[List[dict]] = None) -> Dict[str, Any]:
    """What stays from the first set when new boards are drawn: the liked parts in `keep`, up to the budget.

    `keep` in the round holds what the owner ticked, axis to the board they liked
    it on; without it every liked part counts. One part per axis stays: the
    favourite's first, then those of the other boards in order, and none that
    clashes with one already kept or would be one loud or medium part too many
    for the mode.

    The one exception: a loud part from the owner's own reference, liked on
    their favourite board, stays even over the budget. They chose it twice.

    The answer uses the keys `compose` does. `picks` and `from` hold what stays
    and the board it was liked on, `redraw_axes` the axes left open,
    `redraw_quiet` those where the budget turned a liked part away, and
    `gave_way` each liked part turned away by the budget or a clash, so the
    owner can be told.
    """
    options = {o["id"]: o for o in pools["options"] + (candidates or [])}
    clashes = _clashes(options)
    budget = dict(zip(("loud", "medium"), BUDGET[cards["mode"]]))
    favourite = picks.get("pick")
    reactions = picks.get("reactions") or {}

    def exempt(card: Dict[str, Any], axis: str) -> bool:
        return (card["id"] == favourite and _level_on(card, axis, options) == "loud"
                and _is_owners(options.get(card["picks"][axis], {})))

    liked = [(c, ax) for c in sorted(cards["cards"], key=lambda c: c["id"] != favourite) for ax in AXES
             if ax in c["picks"] and (reactions.get(c["id"]) or {}).get(ax) == "like"]
    if "keep" in picks:
        wanted = set(picks["keep"].items())
        strange = wanted - {(ax, c["id"]) for c, ax in liked}
        if strange:
            raise ValueError("picks keep the %s of board %r, which was not liked there" % min(strange))
        liked = [(c, ax) for c, ax in liked if (ax, c["id"]) in wanted]
    liked.sort(key=lambda part: not exempt(*part))  # stable; what stays in any case uses up its slot first
    stays: Dict[str, Dict[str, Any]] = {}
    levels: List[str] = []
    gave_way = []
    for card, ax in liked:
        if ax in stays:
            continue
        against = _against(card["picks"][ax], clashes, stays, reactions)
        level = _level_on(card, ax, options)
        if against or (level in budget and levels.count(level) >= budget[level] and not exempt(card, ax)):
            gave_way.append(_lost(card, ax, against))
            continue
        stays[ax] = card
        levels.append(level)

    open_axes = [ax for ax in AXES if ax not in stays and any(ax in c["picks"] for c in cards["cards"])]
    lost = _once(gave_way)
    return {
        "picks": {ax: stays[ax]["picks"][ax] for ax in AXES if ax in stays},
        "from": {ax: stays[ax]["id"] for ax in AXES if ax in stays},
        "redraw_axes": open_axes,
        "redraw_quiet": [ax for ax in open_axes if any(g["axis"] == ax and "clashes_with" not in g for g in lost)],
        "gave_way": lost,
    }


def draw_second_set(cards: Dict[str, Any], picks: Dict[str, Any], plan: Dict[str, Any], intake: Dict[str, Any],
                    taste: Dict[str, Any], audit: Dict[str, Any], pools: Dict[str, Any], second_order: Dict[str, Any],
                    candidates: Optional[List[dict]] = None, ledger: Optional[List[dict]] = None) -> Dict[str, Any]:
    """Draw the open parts again and put them with the ones that stay on three new boards: cards.json, round 2.

    `plan` is what `carry_over` says stays and is open. Everything the first set
    showed is left out of the draw, apart from the parts that stay.
    The parts that stay are out of the draw, as if the owner had kept them, and
    the pools are first cut to what goes with them: nothing that clashes, no more
    loud and medium parts than they leave room for, only quiet ones on an axis in
    `redraw_quiet`.

    Besides the keys of `draw_cards`, the answer holds `carried` (the axes that
    stay, each with its first-round board), `refused` (the ids the owner turned
    down, for `compose`) and `gave_way` from the plan, without a part that is on
    a board after all because its axis had nothing else.
    """
    candidates, ledger = candidates or [], ledger or []
    options = {o["id"]: o for o in pools["options"] + candidates}
    first = {c["id"]: c for c in cards["cards"]}
    reactions = picks.get("reactions") or {}
    said = {v: {c["picks"][ax] for c in cards["cards"] for ax, r in (reactions.get(c["id"]) or {}).items()
                if r == v and ax in c["picks"]} for v in ("like", "dislike")}
    shown = list(dict.fromkeys(oid for c in cards["cards"] for oid in c["picks"].values()))
    exclude = [oid for oid in shown if oid not in plan["picks"].values()]
    seed = cards["seed"] + 1 if isinstance(cards.get("seed"), int) else None
    stays, home = plan["picks"], {ax: first[cid] for ax, cid in plan["from"].items()}
    levels = {ax: _level_on(home[ax], ax, options) for ax in stays}

    joining = _joining(plan, list(levels.values()), BUDGET[cards["mode"]], intake, taste, audit, pools, second_order,
                       candidates, ledger, exclude, random.Random(seed))
    new = draw_cards(dict(intake, keep_axes=list(intake.get("keep_axes") or []) + list(stays)), taste, audit,
                     dict(pools, options=[o for o in pools["options"] if o["id"] in joining]), second_order,
                     candidates=[c for c in candidates if c["id"] in joining], refused=list(said["dislike"]), ledger=ledger, seed=seed,
                     exclude=exclude, round_no=2)
    for card in new["cards"]:
        both = {**card["picks"], **stays}
        card["picks"] = {ax: both[ax] for ax in AXES if ax in both}
        card["levels"].update(levels)
        card["warnings"] += [w for ax in stays for w in home[ax].get("warnings") or [] if w["axis"] == ax]
        card["loud_axes"] = [ax for ax in card["picks"] if card["levels"].get(ax) == "loud"]
        card["why"] += ["%s: carried over from the first round, board %s." % (ax, home[ax]["id"]) for ax in stays]
    on_boards = {oid for c in new["cards"] for oid in c["picks"].values()}
    new.update(
        locked_axes=cards.get("locked_axes") or [], kept_axes=cards.get("kept_axes") or [],
        by_fit=cards.get("by_fit") or new["by_fit"],  # the whole pool: the draw above saw only a part of it
        unplaced=[i for i in cards.get("unplaced") or [] if i not in on_boards],
        empty_axes=[ax for ax in plan["redraw_axes"] if any(ax not in c["picks"] for c in new["cards"])],
        carried=dict(plan["from"]), gave_way=[g for g in plan["gave_way"] if g["id"] not in on_boards],
        refused=[oid for oid in shown if oid in said["dislike"] and oid not in said["like"]])
    return new


def _joining(plan: Dict[str, Any], held: List[str], budget: Tuple[int, int], intake: Dict[str, Any], taste: Dict[str, Any],
             audit: Dict[str, Any], pools: Dict[str, Any], second_order: Dict[str, Any], candidates: List[dict],
             ledger: List[dict], exclude: List[str], rng: random.Random) -> set:
    """The ids that may join the parts that stay, whose intensities are `held`."""
    options = {o["id"]: o for o in pools["options"] + candidates}
    clashes = _clashes(options)
    staying = set(plan["picks"].values())
    redraw, quiet = plan["redraw_axes"], plan["redraw_quiet"]
    usable = {oid: o for oid, o in options.items() if o["axis"] in redraw and not clashes.get(oid, NOTHING) & staying}

    def eligible(axis: str, led: List[dict], without: List[str]) -> List[dict]:
        own = dict(pools, options=[o for o in pools["options"] if o["id"] in usable])
        mine = [c for c in candidates if c["id"] in usable]
        return eligible_options(axis, intake, taste, own, second_order, mine, led, without)

    for ax in redraw:  # a clash gives way only when the axis would be left with nothing
        if ax != "signature" and not eligible(ax, [], []):
            usable.update((oid, o) for oid, o in options.items() if o["axis"] == ax)
    left = {lv: max(0, most - held.count(lv)) for lv, most in zip(("loud", "medium"), budget)}
    if not quiet and tuple(left.values()) == budget:
        return set(usable)  # nothing strong stays, so the draw's own budget is enough
    allowed = {ax: "quiet" for ax in redraw}
    for ax in _rank_axes([ax for ax in redraw if ax not in quiet and ax != "signature"], audit, rng)[0]:
        there = {o["intensity"] for o in eligible(ax, ledger, exclude)}
        level = next((lv for lv in ("loud", "medium") if left[lv] and lv in there), None)
        if level:  # the axes where the scan found most come first
            allowed[ax] = level
            left[level] -= 1
    return {oid for oid, o in usable.items() if o.get("intensity", "quiet") in ("quiet", allowed[o["axis"]])}


# ------------------------------------------------------------------ ledger

def _ledger_picks(picks: Dict[str, str], form: Optional[str] = None) -> Dict[str, str]:
    """The picks as the ledger keeps them: it outlives the project, so of the personal touch only its form goes in."""
    out = dict(picks)
    idea = out.pop("signature", "")
    if idea.startswith("signature."):  # none, or a line from before the ideas were written out
        out["signature"] = _signature_form(idea)
    elif idea and form:
        out["signature"] = "signature." + form
    return out


def read_ledger(path: Path) -> List[Dict[str, Any]]:
    """The ledger's entries, oldest first. No file, or one that cannot be read, is an empty ledger."""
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
        if isinstance(e, dict) and isinstance(e.get("picks"), dict) \
                and all(isinstance(v, str) for v in e["picks"].values()):
            out.append({**e, "picks": _ledger_picks(e["picks"])})
    return out


def commit(direction: Dict[str, Any], ledger_path: Path, project: Optional[str] = None) -> None:
    """Append a confirmed direction to the ledger: the folder's name without its path, nothing in the owner's words."""
    if direction.get("status") != "final":
        raise ValueError("only a final direction goes in the ledger")
    if direction.get("confirmed") is not True:
        raise ValueError("the direction is not confirmed yet. The owner confirms it on the page, or says yes in the chat "
                         "and then you run draw.py confirm")
    line = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "project": Path(project or Path.cwd()).name,
            "seed": direction.get("seed"), "picks": _ledger_picks(direction["picks"], direction.get("signature_form"))}
    hue = (direction.get("accent_hue") or {}).get("name")
    if hue:
        line["accent_hue"] = hue
    path = Path(ledger_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cut_short = path.exists() and path.read_bytes()[-1:] not in (b"", b"\n")
    with path.open("a", encoding="utf-8") as f:
        f.write(("\n" if cut_short else "") + json.dumps(line, ensure_ascii=False) + "\n")


# --------------------------------------------------------------------- CLI

def _read_json(path: str, label: str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit(_fail("cannot read %s %s: %s" % (label, path, e)))


def _fail(message: str) -> int:
    print("draw.py: " + message, file=sys.stderr)
    return 2


def _cmd_queries(args: argparse.Namespace) -> int:
    intake = _read_json(args.intake, "intake")
    taste = _read_json(args.taste, "taste")
    sources = _read_json(args.sources, "sources")
    problems = ["intake: " + p for p in validate_intake(intake)]
    problems += ["taste: " + p for p in validate_taste(taste)]
    if problems:
        return _fail("invalid input\n  " + "\n  ".join(problems))
    if not isinstance(sources, dict) or not all(k in sources for k in ("sources", "quality_tags", "mediums")):
        return _fail("sources file must hold sources, quality_tags and mediums")
    result = draw_queries(intake, taste, sources, n=args.n, seed=args.seed)
    try:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        keep_private(out)
    except OSError as e:
        return _fail("cannot write %s: %s" % (args.out, e))
    return 0


def _write_json(path: str, data: Any) -> int:
    try:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        keep_private(out)
    except OSError as e:
        return _fail("cannot write %s: %s" % (path, e))
    return 0


def save_cards(path: Path, cards: Dict[str, Any]) -> bool:
    """Save drawn boards; True when a direction had to be set aside for them.

    The rebuild starts from direction.json, and only from one the owner confirmed
    on the boards they have. So before cards.json changes, the direction beside
    it becomes direction-previous.json. Every caller that draws boards saves them
    here.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    direction = path.with_name("direction.json")
    earlier = path.name == "cards.json" and direction.is_file()
    if earlier:
        os.replace(str(direction), str(path.with_name("direction-previous.json")))
    write_json(path, cards)
    return earlier


def _cmd_cards(args: argparse.Namespace) -> int:
    intake = _read_json(args.intake, "intake")
    taste = _read_json(args.taste, "taste")
    audit = _read_json(args.audit, "audit")
    pools = _read_json(args.pools, "pools")
    second_order = _read_json(args.second_order, "second-order list")
    candidates = _read_json(args.candidates, "candidates") if args.candidates else []
    problems = ["intake: " + p for p in validate_intake(intake)]
    problems += ["taste: " + p for p in validate_taste(taste)]
    if not isinstance(audit, dict) or not isinstance(audit.get("findings"), list):
        problems.append("audit: must hold a findings list")
    if not isinstance(pools, dict) or not all(isinstance(pools.get(k), list) for k in ("options", "signature_forms")):
        problems.append("pools: must hold options and signature_forms")
    problems += validate_candidates(candidates)
    if not isinstance(second_order, dict):
        problems.append("second-order list: must be an object")
    if not 1 <= args.n <= len(string.ascii_uppercase):
        problems.append("--n: must be from 1 to %d" % len(string.ascii_uppercase))
    if problems:
        return _fail("invalid input\n  " + "\n  ".join(problems))
    for c in candidates:
        found = [] if _is_owners(c) else _carried(c, second_order)
        if found:
            print("draw.py: %s is left out: it carries %s" % (c["id"], ", ".join(found)), file=sys.stderr)
    cards = draw_cards(
        intake, taste, audit, pools, second_order, candidates=candidates,
        ledger=read_ledger(Path(args.ledger).expanduser()), n=args.n, seed=args.seed,
        exclude=args.exclude, round_no=args.round)
    try:
        if save_cards(Path(args.out), cards):
            print("draw.py: " + SET_ASIDE, file=sys.stderr)
    except OSError as e:
        return _fail("cannot write %s: %s" % (args.out, e))
    return 0


def _cmd_compose(args: argparse.Namespace) -> int:
    cards = _read_json(args.cards, "cards")
    picks = _read_json(args.picks, "picks")
    pools = _read_json(args.pools, "pools")
    beside = Path(args.cards).with_name("candidates.json")  # the boards were drawn from it, so it is never left out by accident
    given = args.candidates or (str(beside) if beside.is_file() else None)
    candidates = _read_json(given, "candidates") if given else []
    problems = ["cards: " + p for p in validate_cards(cards)] + ["picks: " + p for p in validate_picks(picks)]
    problems += validate_candidates(candidates)
    if problems:
        return _fail("invalid input\n  " + "\n  ".join(problems))
    rounds = picks.get("rounds", [picks])
    if not rounds:
        return _fail("the picks file holds no round")
    try:
        direction = compose(cards, rounds[-1], pools, candidates=candidates,
                            refused=cards.get("refused") if args.refused is None else args.refused)
    except (KeyError, TypeError, ValueError) as e:
        return _fail("cannot compose: %s" % e)
    return _write_json(args.out, direction) or (3 if direction["status"] == "redraw" else 0)


def _cmd_commit(args: argparse.Namespace) -> int:
    direction = _read_json(args.direction, "direction")
    problems = validate_direction(direction)
    if problems:
        return _fail("invalid direction\n  " + "\n  ".join(problems))
    folder = Path(args.direction).resolve().parent  # normally <site>/.deslop
    project = args.project or (folder.parent if folder.name == ".deslop" else folder).name
    try:
        commit(direction, Path(args.ledger).expanduser(), project=project)
    except (OSError, ValueError) as e:
        return _fail("cannot commit: %s" % e)
    return 0


def _cmd_confirm(args: argparse.Namespace) -> int:
    """The owner said yes in the chat. On the page the Confirm button writes the same."""
    path = Path(args.dir) / "direction.json"
    direction = _read_json(str(path), "direction")
    problems = validate_direction(direction)
    if not problems and direction["status"] != "final":
        problems = ["only a final direction can be confirmed: this one still needs new boards"]
    if problems:
        return _fail("cannot confirm the direction\n  " + "\n  ".join(problems))
    return _write_json(str(path), dict(direction, confirmed=True))


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # usage errors exit 2 (argparse default, kept explicit)
        self.print_usage(sys.stderr)
        self.exit(2, "draw.py: %s\n" % message)


def main(argv: Optional[List[str]] = None) -> int:
    forgiving_console()
    parser = _Parser(prog="draw.py", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    q = sub.add_parser("queries", help="draw search links for the owner's reference hunt")
    q.add_argument("--intake", required=True)
    q.add_argument("--taste", required=True)
    q.add_argument("--sources", required=True)
    q.add_argument("--n", type=int, default=8)
    q.add_argument("--seed", type=int, default=None)
    q.add_argument("--out", required=True)
    q.set_defaults(func=_cmd_queries)

    c = sub.add_parser("cards", help="draw the moodboards")
    c.add_argument("--intake", required=True)
    c.add_argument("--taste", required=True)
    c.add_argument("--audit", required=True)
    c.add_argument("--pools", default=str(ASSETS / "pools.json"))
    c.add_argument("--second-order", default=str(ASSETS / "second-order.json"))
    c.add_argument("--candidates", default=None)
    c.add_argument("--ledger", default=DEFAULT_LEDGER)
    c.add_argument("--n", type=int, default=3)
    c.add_argument("--seed", type=int, default=None)
    c.add_argument("--exclude", nargs="+", action="extend", default=[], metavar="ID")
    c.add_argument("--round", type=int, default=1)
    c.add_argument("--out", required=True)
    c.set_defaults(func=_cmd_cards)

    m = sub.add_parser("compose", help="turn the owner's reactions into a direction")
    m.add_argument("--cards", required=True)
    m.add_argument("--picks", required=True)
    m.add_argument("--pools", default=str(ASSETS / "pools.json"))
    m.add_argument("--candidates", default=None)
    m.add_argument("--refused", nargs="*", action="extend", default=None, metavar="ID")
    m.add_argument("--out", required=True)
    m.set_defaults(func=_cmd_compose)

    y = sub.add_parser("confirm", help="record that the owner said yes to the direction in the chat")
    y.add_argument("--dir", required=True)
    y.set_defaults(func=_cmd_confirm)

    w = sub.add_parser("commit", help="record a confirmed direction in the ledger")
    w.add_argument("--direction", required=True)
    w.add_argument("--ledger", default=DEFAULT_LEDGER)
    w.add_argument("--project", default=None)
    w.set_defaults(func=_cmd_commit)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
