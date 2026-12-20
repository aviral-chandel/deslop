"""Validators for the JSON files the deslop scripts pass to each other.

Each validate_* function returns a list of human-readable problems, each
naming the field path. An empty list means the file matches its shape. None of
them raises on bad input, wrong types included.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List
from urllib.parse import urlsplit

SITE_TYPES = ("personal", "business", "product", "other")
AXES = ("type", "palette", "layout", "surface", "imagery", "motion", "signature")
REF_AXES = ("type", "palette", "layout", "surface", "imagery", "motion")
ANCHOR_KINDS = ("interest", "place", "object", "story", "craft", "domain")
ANCHOR_SOURCES = ("owner", "site")
MODES = ("calm", "balanced", "bold")
TRAITS = ("formality", "energy", "warmth", "density", "ornament", "tradition")
MOTION_KINDS = ("none", "fade", "slide-stagger", "spring", "scroll-linked",
                "hover-detail", "page-transition", "cinematic-intro")
SECTION_STATUS = ("keep", "new", "cut")
CARD_ORIGINS = ("references", "wildcard", "pool")
INTENSITIES = ("quiet", "medium", "loud")
SIGNATURE_FORMS = ("structure", "illustration", "data", "type")  # what a personal touch can be: see inspiration.md
MIN_IDEAS, SENTENCE = 3, (25, 240)  # personal touches to write, and the length of each
CANDIDATE_ORIGINS = ("owner", "claude")
# what the boards can draw: the boxes of a layout, and the library's treatments of lines, boxes and corners
WIRE_ROLES = ("nav", "title", "text", "image", "list", "row", "cell", "rule", "aside", "action", "contact", "caption", "footer")
TREATMENTS = ("hairlines", "plain-space", "small-radius-panels", "ruled-book", "outlines", "mounted-frame", "heavy-borders",
              "clipped-corners", "material-band", "generous-radius", "offset-print", "pinned-and-taped", "heavy-frame",
              "sharp-blocks", "thick-rules", "soft-cards", "lifted-paper", "rounded-pictures", "tonal-fade", "stacked-cards",
              "fading-band", "tinted-panels", "captioned-pictures", "raised-buttons", "gradient-ground", "floating-sections", "rounded-blocks")
ROUNDED = 8  # pixels: from here on anybody sees that a corner is round
SHADOWS = {"none": "", "soft": "soft", "solid": "solid"}  # the first word of a surface's `shadow`
PAGE_SETUPS = ("single", "multi", "both")
# Accent hues for an owner who named no source of their own, as degrees on the colour wheel (the H of HSL). Rust,
# terracotta and orange-red (5 to 35) and indigo to violet (235 to 290) are missing: generated sites reach for those.
ACCENT_HUES = {"ochre yellow": (42, 50), "olive": (65, 85), "deep green": (140, 165), "teal": (172, 188),
               "steel blue": (200, 215), "navy": (218, 232), "plum": (300, 320), "crimson-pink": (335, 350)}
MAX_OVERRIDES = 2  # the owner's ruling: a site may keep at most two giveaways on purpose

HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_size(v: Any) -> bool:
    return _is_num(v) and 0 <= v < math.inf


def _text(v: Any) -> bool:
    return isinstance(v, str) and v.strip() != ""


def _web_address(v: Any) -> bool:
    try:
        return isinstance(v, str) and urlsplit(v)[0] == "https" and bool(urlsplit(v).hostname)
    except ValueError:  # an address that cannot be taken apart, such as https://[fonts
        return False


def _oneof(path: str, v: Any, allowed, errs: List[str]) -> None:
    if not isinstance(v, str) or v not in allowed:
        errs.append("%s: %r is not one of %s" % (path, v, ", ".join(allowed)))


def _str_list(path: str, v: Any, errs: List[str], allowed=None) -> None:
    if not isinstance(v, list):
        errs.append("%s: must be a list" % path)
        return
    for i, item in enumerate(v):
        if not isinstance(item, str):
            errs.append("%s[%d]: must be a string" % (path, i))
        elif allowed is not None and item not in allowed:
            errs.append("%s[%d]: %r is not one of %s" % (path, i, item, ", ".join(allowed)))


def _dict(path: str, v: Any, errs: List[str]) -> bool:
    if isinstance(v, dict):
        return True
    errs.append("%s: must be an object" % path)
    return False


def _int_field(path: str, v: Any, errs: List[str], lo=None, hi=None) -> None:
    if not _is_int(v):
        errs.append("%s: must be an integer" % path)
    elif (lo is not None and v < lo) or (hi is not None and v > hi):
        errs.append("%s: %r is out of range" % (path, v))


def _ids_item(path: str, item: Any, errs: List[str]) -> None:
    if not _dict(path, item, errs):
        return
    if "axis" not in item:
        errs.append("%s.axis: required" % path)
    else:
        _oneof(path + ".axis", item["axis"], AXES, errs)
    if "ids" not in item:
        errs.append("%s.ids: required" % path)
    else:
        _str_list(path + ".ids", item["ids"], errs)


def _top(d: Any, errs: List[str]) -> bool:
    if isinstance(d, dict):
        return True
    errs.append("(file): must be a JSON object")
    return False


# ---------------------------------------------------------------- intake

def _check_reference(path: str, r: Any, errs: List[str]) -> None:
    if not _dict(path, r, errs):
        return
    if not _text(r.get("id")):
        errs.append("%s.id: required, non-empty string" % path)
    kind = r.get("kind")
    if kind not in ("link", "image"):
        errs.append("%s.kind: %r is not one of link, image" % (path, kind))
    elif kind == "link":
        url = r.get("url")
        if not (isinstance(url, str) and (url.startswith("http://") or url.startswith("https://"))):
            errs.append("%s.url: a link needs a url starting with http:// or https://" % path)
    else:
        f = r.get("file")
        if not (isinstance(f, str) and f.startswith("refs/") and len(f) > len("refs/")):
            errs.append("%s.file: an image needs a file under refs/" % path)
    for key in ("likes", "dislikes"):
        if key in r:
            _str_list("%s.%s" % (path, key), r[key], errs, REF_AXES)
    if "note" in r and not isinstance(r["note"], str):
        errs.append("%s.note: must be a string" % path)


def _check_structure(s: Any, errs: List[str]) -> None:
    if not _dict("structure", s, errs):
        return
    for key in ("goal", "primary_action", "visitors", "first_screen"):
        if key in s and not isinstance(s[key], str):
            errs.append("structure.%s: must be a string" % key)
    secs = s.get("sections")
    if not isinstance(secs, list):
        errs.append("structure.sections: required, must be a list")
        return
    for i, sec in enumerate(secs):
        p = "structure.sections[%d]" % i
        if not _dict(p, sec, errs):
            continue
        if not _text(sec.get("name")):
            errs.append("%s.name: required, non-empty string" % p)
        _oneof(p + ".status", sec.get("status"), SECTION_STATUS, errs)
        if "purpose" in sec and not isinstance(sec["purpose"], str):
            errs.append("%s.purpose: must be a string" % p)


def _check_locks(lk: Any, errs: List[str]) -> None:
    if not _dict("locks", lk, errs):
        return
    if "type" in lk:
        if _dict("locks.type", lk["type"], errs):
            _str_list("locks.type.families", lk["type"].get("families"), errs)
    if "palette" in lk:
        if _dict("locks.palette", lk["palette"], errs):
            colors = lk["palette"].get("colors")
            _str_list("locks.palette.colors", colors, errs)
            if isinstance(colors, list):
                for i, c in enumerate(colors):
                    if isinstance(c, str) and not HEX.match(c):
                        errs.append("locks.palette.colors[%d]: %r is not a #rgb or #rrggbb hex colour" % (i, c))
    if "logo" in lk and not isinstance(lk["logo"], bool):
        errs.append("locks.logo: must be true or false")


def validate_intake(d: Any) -> List[str]:
    errs: List[str] = []
    if not _top(d, errs):
        return errs
    try:
        if "site_type" not in d:
            errs.append("site_type: required")
        else:
            _oneof("site_type", d["site_type"], SITE_TYPES, errs)

        subj = d.get("subject")
        if subj is None:
            errs.append("subject: required")
        elif _dict("subject", subj, errs):
            for key in ("name", "one_line"):
                if not _text(subj.get(key)):
                    errs.append("subject.%s: required, non-empty string" % key)
            if "audience" in subj and not isinstance(subj["audience"], str):
                errs.append("subject.audience: must be a string")

        if "structure" not in d:
            errs.append("structure: required")
        else:
            _check_structure(d["structure"], errs)

        if "brief" in d and not isinstance(d["brief"], str):
            errs.append("brief: must be a string")

        if "anchors" in d:
            if not isinstance(d["anchors"], list):
                errs.append("anchors: must be a list")
            else:
                for i, a in enumerate(d["anchors"]):
                    p = "anchors[%d]" % i
                    if not _dict(p, a, errs):
                        continue
                    if not _text(a.get("text")):
                        errs.append("%s.text: required, non-empty string" % p)
                    _oneof(p + ".kind", a.get("kind"), ANCHOR_KINDS, errs)
                    _oneof(p + ".source", a.get("source"), ANCHOR_SOURCES, errs)

        if "proof" in d:
            if not isinstance(d["proof"], list):
                errs.append("proof: must be a list")
            else:
                for i, item in enumerate(d["proof"]):
                    p = "proof[%d]" % i
                    if not _dict(p, item, errs):
                        continue
                    for key in ("claim", "source"):
                        if not _text(item.get(key)):
                            errs.append("%s.%s: required, non-empty string" % (p, key))

        if "references" in d:
            if not isinstance(d["references"], list):
                errs.append("references: must be a list")
            else:
                for i, r in enumerate(d["references"]):
                    _check_reference("references[%d]" % i, r, errs)

        if "keep_axes" in d:
            _str_list("keep_axes", d["keep_axes"], errs, AXES)
        for key in ("must_keep", "private_terms", "pages"):
            if key in d:
                _str_list(key, d[key], errs)
        if "locks" in d:
            _check_locks(d["locks"], errs)
        if "quiz_answers" in d:
            qa = d["quiz_answers"]
            if _dict("quiz_answers", qa, errs):
                for k, v in qa.items():
                    if not isinstance(k, str) or not isinstance(v, str):
                        errs.append("quiz_answers[%r]: keys and values must be strings" % (k,))
    except Exception as exc:  # pragma: no cover - last-resort guard, never raise
        errs.append("(file): could not be checked: %s" % exc)
    return errs


# ----------------------------------------------------------------- taste

def validate_taste(d: Any) -> List[str]:
    errs: List[str] = []
    if not _top(d, errs):
        return errs
    try:
        traits = d.get("traits")
        if not isinstance(traits, dict):
            errs.append("traits: required, must be an object")
        else:
            for t in TRAITS:
                p = "traits.%s" % t
                v = traits.get(t)
                if v is None:
                    errs.append("%s: required" % p)
                    continue
                if not _dict(p, v, errs):
                    continue
                s = v.get("score")
                if not _is_num(s) or s < -2 or s > 2:
                    errs.append("%s.score: must be a number from -2 to 2" % p)
                _oneof(p + ".confidence", v.get("confidence"), ("high", "low"), errs)

        m = d.get("motion")
        if not isinstance(m, dict):
            errs.append("motion: required, must be an object")
        else:
            _int_field("motion.appetite", m.get("appetite"), errs, 0, 3)
            for key in ("liked", "disliked"):
                _str_list("motion." + key, m.get(key), errs, MOTION_KINDS)

        if "mode" not in d:
            errs.append("mode: required")
        else:
            _oneof("mode", d["mode"], MODES, errs)
        if "seed" not in d:
            errs.append("seed: required")
        else:
            _int_field("seed", d["seed"], errs)
    except Exception as exc:  # pragma: no cover
        errs.append("(file): could not be checked: %s" % exc)
    return errs


# ------------------------------------------------------------ candidates

def _check_idea(p: str, c: Any, errs: List[str]) -> None:
    """A personal touch: a form and one sentence about this site. Where it came from is optional."""
    spec = c.get("spec")
    if not _dict(p + ".spec", spec, errs):
        return
    _oneof(p + ".spec.form", spec.get("form"), SIGNATURE_FORMS, errs)
    text = spec.get("text")
    if not (_text(text) and SENTENCE[0] <= len(text.strip()) <= SENTENCE[1] and text.strip()[-1] in ".!?"):
        errs.append("%s.spec.text: one whole sentence about this site, %d to %d characters, as the owner will read it"
                    % ((p,) + SENTENCE))
    if "from" in spec and not _text(spec["from"]):
        errs.append("%s.spec.from: must be the owner's words it was made from" % p)
    if c.get("intensity", "quiet") != "quiet":
        errs.append("%s.intensity: a personal touch counts as quiet, so leave this out" % p)


def _check_candidate(p: str, c: Any, errs: List[str]) -> None:
    if not _dict(p, c, errs):
        return
    if not (_text(c.get("id")) and c["id"].startswith("cand.")):
        errs.append("%s.id: must be a string starting with cand." % p)
    if c.get("axis") == "signature":
        _check_idea(p, c, errs)
        return
    for key, allowed in (("axis", REF_AXES), ("intensity", INTENSITIES), ("origin", CANDIDATE_ORIGINS)):
        _oneof("%s.%s" % (p, key), c.get(key), allowed, errs)
    if "label" in c and not isinstance(c["label"], str):
        errs.append("%s.label: must be a string" % p)
    if _dict(p + ".traits", c.get("traits"), errs):
        for trait, value in c["traits"].items():
            _oneof("%s.traits.%s" % (p, trait), trait, TRAITS, errs)
            if not (_is_num(value) and -2 <= value <= 2):
                errs.append("%s.traits.%s: must be a number from -2 to 2" % (p, trait))
    if "weight" in c and not (_is_num(c["weight"]) and 0 < c["weight"] < math.inf):
        errs.append("%s.weight: must be a number above 0" % p)
    for key, allowed in (("carries", None), ("refs", None), ("avoid_with", None), ("site_types", SITE_TYPES)):
        if key in c:
            _str_list("%s.%s" % (p, key), c[key], errs, allowed)
    if c.get("origin") == "owner" and not c.get("refs"):
        errs.append("%s.refs: an owner's candidate names the reference it comes from" % p)
    if _dict(p + ".spec", c.get("spec"), errs):
        _check_candidate_spec(p + ".spec", c, c["spec"], errs)


def _first_word(v: Any) -> str:
    return (re.findall(r"[a-z]+", v.lower()) or [""])[0] if isinstance(v, str) else ""


def surface_look(spec: Dict[str, Any]) -> Dict[str, Any]:
    """What a surface does that anybody can see: its largest corner radius, its shadow ("", "soft" or "solid"), a gradient or not."""
    given = spec.get("radius_px")
    radii = [r for r in (given if isinstance(given, list) else [given]) if _is_size(r)]
    return {"radius": max(radii, default=0), "shadow": SHADOWS.get(_first_word(spec.get("shadow")), ""),
            "gradient": _first_word(spec.get("gradient")) not in ("", "none")}


def _check_candidate_spec(p: str, c: Any, spec: Any, errs: List[str]) -> None:
    claudes_type = c.get("axis") == "type" and c.get("origin") == "claude"
    for part in ("heading", "body"):
        face = spec.get(part, {} if claudes_type else None)
        if part not in spec and not claudes_type:
            continue
        if _dict("%s.%s" % (p, part), face, errs) and (claudes_type or "family" in face) and not _text(face.get("family")):
            errs.append("%s.%s.family: must name a font" % (p, part))
    if c.get("axis") == "motion":
        _oneof(p + ".kind", spec.get("kind"), MOTION_KINDS, errs)
    if "radius_px" in spec:
        radii = spec["radius_px"]
        if isinstance(radii, list):
            errs += ["%s.radius_px[%d]: must be a number, 0 or more" % (p, i)
                     for i, r in enumerate(radii) if not _is_size(r)]
        elif not _is_size(radii):
            errs.append("%s.radius_px: must be a number, 0 or more, or a list of them" % p)
    if c.get("axis") == "layout" or "wire" in spec:
        _check_wire(p + ".wire", spec.get("wire"), errs)
    if "shadow" in spec and _first_word(spec["shadow"]) not in SHADOWS:
        errs.append("%s.shadow: must start with None, Soft or Solid, then say what it is: \"Soft: one blurred neutral shadow under cards.\"" % p)
    if "gradient" in spec and not _text(spec["gradient"]):
        errs.append("%s.gradient: must be text: \"None.\", or which two palette colours it runs between and where" % p)
    if c.get("axis") == "surface" and spec.get("draw_as") not in TREATMENTS:
        errs.append("%s.draw_as: required, the library treatment closest to it, to draw it with: one of %s"
                    % (p, ", ".join(TREATMENTS)))
    if "preview_css" in spec and not _web_address(spec["preview_css"]):
        errs.append("%s.preview_css: must be one https:// address, the font service's stylesheet" % p)
    if "fits" in spec and _dict(p + ".fits", spec["fits"], errs):
        for key in ("min_sections", "max_sections"):
            if key in spec["fits"]:
                _int_field("%s.fits.%s" % (p, key), spec["fits"][key], errs, lo=0)
        if "pages" in spec["fits"]:
            _oneof(p + ".fits.pages", spec["fits"]["pages"], PAGE_SETUPS, errs)


def _check_wire(p: str, wire: Any, errs: List[str]) -> None:
    if not isinstance(wire, list) or not wire:
        errs.append("%s: required, a list of boxes to draw the layout with" % p)
        return
    for i, box in enumerate(wire):
        if _dict("%s[%d]" % (p, i), box, errs):
            errs += ["%s[%d].%s: must be a number, 0 or more" % (p, i, k) for k in "xywh" if not _is_size(box.get(k))]
            if _is_size(box.get("x")) and _is_size(box.get("w")) and box["x"] + box["w"] > 12:
                errs.append("%s[%d]: x and w together are more than the page's 12 columns" % (p, i))
            _oneof("%s[%d].role" % (p, i), box.get("role"), WIRE_ROLES, errs)


def validate_candidates(d: Any) -> List[str]:
    """Claude writes candidates.json by hand, so each problem names the candidate as well as the field."""
    if not isinstance(d, list):
        return ["candidates: must be a list"]
    errs: List[str] = []
    seen = set()
    for i, c in enumerate(d):
        p = "candidates[%d]" % i
        found: List[str] = []
        try:
            _check_candidate(p, c, found)
        except Exception as exc:  # pragma: no cover - last-resort guard, never raise
            found.append("%s: could not be checked: %s" % (p, exc))
        cid = c.get("id") if isinstance(c, dict) else None
        if _text(cid):
            if cid in seen:
                found.append("%s.id: used by an earlier candidate" % p)
            seen.add(cid)
            found = ["%s (%s)" % (e, cid) for e in found]
        errs += found
    ideas = [c["spec"].get("text") for c in d if isinstance(c, dict) and c.get("axis") == "signature" and isinstance(c.get("spec"), dict)]
    if 0 < len(ideas) < MIN_IDEAS:
        errs.append("candidates: %d personal touch%s written; write three or more, one for each board, or none"
                    % (len(ideas), "" if len(ideas) == 1 else "es"))
    if len(set(map(str, ideas))) < len(ideas):
        errs.append("candidates: two personal touches hold the same sentence")
    return errs


# ----------------------------------------------------------------- cards

def _check_card(p: str, c: Any, errs: List[str]) -> None:
    if not _dict(p, c, errs):
        return
    if not _text(c.get("id")):
        errs.append("%s.id: required, non-empty string" % p)
    if "label" in c and not isinstance(c["label"], str):
        errs.append("%s.label: must be a string" % p)
    picks = c.get("picks")
    if not isinstance(picks, dict):
        errs.append("%s.picks: required, must be an object" % p)
    else:
        for k, v in picks.items():
            if k not in AXES:
                errs.append("%s.picks: %r is not an axis" % (p, k))
            if not _text(v):
                errs.append("%s.picks.%s: must be a non-empty string" % (p, k))
    if "origin" in c:
        _oneof(p + ".origin", c["origin"], CARD_ORIGINS, errs)
    if "warnings" in c:
        if not isinstance(c["warnings"], list):
            errs.append("%s.warnings: must be a list" % p)
        else:
            for i, w in enumerate(c["warnings"]):
                _ids_item("%s.warnings[%d]" % (p, i), w, errs)
    if "loud_axes" in c:
        _str_list(p + ".loud_axes", c["loud_axes"], errs, AXES)
    if "levels" in c and _dict(p + ".levels", c["levels"], errs):
        for axis, level in c["levels"].items():
            _oneof(p + ".levels (axis)", axis, AXES, errs)
            _oneof("%s.levels.%s" % (p, axis), level, INTENSITIES, errs)
    if "refs" in c:
        if not isinstance(c["refs"], list):
            errs.append("%s.refs: must be a list" % p)
        else:
            for i, r in enumerate(c["refs"]):
                rp = "%s.refs[%d]" % (p, i)
                if not _dict(rp, r, errs):
                    continue
                if not (_text(r.get("url")) or _text(r.get("file"))):
                    errs.append("%s: needs a url or a file" % rp)
                if "id" in r and not isinstance(r["id"], str):
                    errs.append("%s.id: must be a string" % rp)
                if "note" in r and not isinstance(r["note"], str):
                    errs.append("%s.note: must be a string" % rp)
    if "why" in c:
        _str_list(p + ".why", c["why"], errs)


def _check_liked_parts(key: str, v: Any, errs: List[str]) -> None:
    """Liked parts that are not in use: `gave_way` in cards.json and a direction, `also_liked` in a direction."""
    if not isinstance(v, list):
        errs.append("%s: must be a list" % key)
        return
    for i, g in enumerate(v):
        p = "%s[%d]" % (key, i)
        if _dict(p, g, errs):
            _oneof(p + ".axis", g.get("axis"), AXES, errs)
            errs += ["%s.%s: required, non-empty string" % (p, k) for k in ("id", "board") if not _text(g.get(k))]
            if "clashes_with" in g:
                _check_clashes(p + ".clashes_with", g["clashes_with"], errs)


def _check_clashes(p: str, v: Any, errs: List[str]) -> None:
    """The parts that stay and that a liked part does not go with."""
    if not isinstance(v, list) or not v:
        errs.append("%s: must be a list with at least one part" % p)
        return
    for i, part in enumerate(v):
        q = "%s[%d]" % (p, i)
        if _dict(q, part, errs):
            _oneof(q + ".axis", part.get("axis"), AXES, errs)
            errs += ["%s.%s: required, non-empty string" % (q, k) for k in ("id", "board") if not _text(part.get(k))]
            if not isinstance(part.get("liked"), bool):
                errs.append("%s.liked: required, true or false" % q)


def validate_cards(d: Any) -> List[str]:
    errs: List[str] = []
    if not _top(d, errs):
        return errs
    try:
        cards = d.get("cards")
        if not isinstance(cards, list):
            errs.append("cards: required, must be a list")
        else:
            for i, c in enumerate(cards):
                _check_card("cards[%d]" % i, c, errs)
        if "seed" in d:
            _int_field("seed", d["seed"], errs)
        if "mode" in d:
            _oneof("mode", d["mode"], MODES, errs)
        if "round" in d:
            _int_field("round", d["round"], errs, lo=1)
        if "origin" in d:
            _oneof("origin", d["origin"], CARD_ORIGINS, errs)
        for key, allowed in (("locked_axes", AXES), ("kept_axes", AXES), ("empty_axes", AXES),
                             ("unspanned", TRAITS), ("unplaced", None), ("excluded", None)):
            if key in d:
                _str_list(key, d[key], errs, allowed)
        if "gave_way" in d:
            _check_liked_parts("gave_way", d["gave_way"], errs)
        if "why_new" in d and _dict("why_new", d["why_new"], errs):
            _oneof("why_new.because", d["why_new"].get("because"), ("asked", "none", "turned_down"), errs)
            for axis in d["why_new"].get("axes") or []:
                _oneof("why_new.axes", axis, AXES, errs)
        if "by_fit" in d and _dict("by_fit", d["by_fit"], errs):
            for axis, ids in d["by_fit"].items():
                _oneof("by_fit (axis)", axis, AXES, errs)
                _str_list("by_fit.%s" % axis, ids, errs)
    except Exception as exc:  # pragma: no cover
        errs.append("(file): could not be checked: %s" % exc)
    return errs


# ----------------------------------------------------------------- picks

def _check_round(p: str, r: Any, errs: List[str]) -> None:
    if not _dict(p, r, errs):
        return
    if "round" not in r:
        errs.append("%s.round: required" % p)
    else:
        _int_field(p + ".round", r["round"], errs, lo=1)
    if "pick" in r and r["pick"] is not None and not _text(r["pick"]):
        errs.append("%s.pick: must be a card id string or null" % p)
    if "reactions" in r:
        rx = r["reactions"]
        if _dict(p + ".reactions", rx, errs):
            for cid, axes in rx.items():
                cp = "%s.reactions[%r]" % (p, cid)
                if not isinstance(cid, str):
                    errs.append("%s: card id must be a string" % cp)
                if not _dict(cp, axes, errs):
                    continue
                for axis, val in axes.items():
                    if axis not in AXES:
                        errs.append("%s: %r is not an axis" % (cp, axis))
                    if val not in ("like", "dislike"):
                        errs.append("%s.%s: %r is not one of like, dislike" % (cp, axis, val))
    if "notes" in r and not isinstance(r["notes"], str):
        errs.append("%s.notes: must be a string" % p)
    for key in ("use", "keep"):  # parts to swap in, and parts to put on the new boards: axis to the board it was liked on
        if key in r and _dict("%s.%s" % (p, key), r[key], errs):
            for axis, cid in r[key].items():
                _oneof("%s.%s (axis)" % (p, key), axis, AXES, errs)
                if not _text(cid):
                    errs.append("%s.%s.%s: must be a card id string" % (p, key, axis))
    if "closest" in r and not isinstance(r["closest"], bool):
        errs.append("%s.closest: must be true or false" % p)


def validate_picks(d: Any) -> List[str]:
    """Accepts a whole picks file {"rounds": [...]} or a single round object."""
    errs: List[str] = []
    if not _top(d, errs):
        return errs
    try:
        if "rounds" in d:
            if not isinstance(d["rounds"], list):
                errs.append("rounds: must be a list")
            else:
                for i, r in enumerate(d["rounds"]):
                    _check_round("rounds[%d]" % i, r, errs)
        else:
            _check_round("(round)", d, errs)
    except Exception as exc:  # pragma: no cover
        errs.append("(file): could not be checked: %s" % exc)
    return errs


# ------------------------------------------------------------- direction

def validate_direction(d: Any) -> List[str]:
    errs: List[str] = []
    if not _top(d, errs):
        return errs
    try:
        if "status" not in d:
            errs.append("status: required")
        else:
            _oneof("status", d["status"], ("final", "redraw"), errs)
        picks = d.get("picks")
        if not isinstance(picks, dict):
            errs.append("picks: required, must be an object")
        else:
            for k, v in picks.items():
                if k not in AXES:
                    errs.append("picks: %r is not an axis" % (k,))
                if not _text(v):
                    errs.append("picks.%s: must be a non-empty string" % k)
        if "from" in d:
            fr = d["from"]
            if _dict("from", fr, errs):
                for k, v in fr.items():
                    if k not in AXES:
                        errs.append("from: %r is not an axis" % (k,))
                    if not _text(v):
                        errs.append("from.%s: must be a card id string" % k)
        for key in ("loud_axes", "locked_axes", "kept_axes", "redraw_axes", "redraw_quiet", "ask_overrides"):
            if key in d:
                _str_list(key, d[key], errs, AXES)
        if "accent_hue" in d:
            hue = d["accent_hue"]
            if _dict("accent_hue", hue, errs):
                _oneof("accent_hue.name", hue.get("name"), tuple(ACCENT_HUES), errs)
                deg = hue.get("degrees")
                if not (isinstance(deg, list) and len(deg) == 2 and all(_is_int(x) for x in deg) and 0 <= deg[0] < deg[1] <= 360):
                    errs.append("accent_hue.degrees: must be two whole numbers from 0 to 360, the lower one first")
        if "confirmed" in d and not isinstance(d["confirmed"], bool):
            errs.append("confirmed: must be true or false")
        if "signature_form" in d:
            _oneof("signature_form", d["signature_form"], SIGNATURE_FORMS + ("none",), errs)
        for key in ("gave_way", "also_liked"):
            if key in d:
                _check_liked_parts(key, d[key], errs)
        if "returned_axes" in d:
            if not isinstance(d["returned_axes"], list):
                errs.append("returned_axes: must be a list")
            else:
                for i, r in enumerate(d["returned_axes"]):
                    p = "returned_axes[%d]" % i
                    if _dict(p, r, errs):
                        _oneof(p + ".axis", r.get("axis"), AXES, errs)
                        if not _text(r.get("id")):
                            errs.append("%s.id: required, non-empty string" % p)
        if "overrides" in d:
            ov = d["overrides"]
            if not isinstance(ov, list):
                errs.append("overrides: must be a list")
            else:
                if len(ov) > MAX_OVERRIDES:
                    errs.append("overrides: at most %d allowed, found %d" % (MAX_OVERRIDES, len(ov)))
                for i, o in enumerate(ov):
                    p = "overrides[%d]" % i
                    _ids_item(p, o, errs)
                    if isinstance(o, dict) and "reason" in o and not isinstance(o["reason"], str):
                        errs.append("%s.reason: must be a string" % p)
        if "seed" in d:
            _int_field("seed", d["seed"], errs)
    except Exception as exc:  # pragma: no cover
        errs.append("(file): could not be checked: %s" % exc)
    return errs


# ----------------------------------------------------------------- craft

CRAFT_STAGES = ("drawn", "done")
CRAFT_CRITERIA = ("design", "usability", "creativity", "content")  # the Awwwards criteria, in their order of weight
CRAFT_ROUNDS = 2         # fresh-eyes reviews of the crafted page
CRAFT_WEAKEST = 3        # weakest spots a review names
CRAFT_PER_AREA = 2       # details from one area, spares counted with them
CRAFT_MIN_TRIALS = 2     # first screens built before the big idea is picked


def _craft_option(p: str, m: Any, errs: List[str], prefix: str, keys) -> None:
    if not _dict(p, m, errs):
        return
    if not (_text(m.get("id")) and m["id"].startswith(prefix)):
        errs.append("%s.id: must be a string starting with %s" % (p, prefix))
    for key, allowed in keys:
        if allowed is None:
            if not _text(m.get(key)):
                errs.append("%s.%s: required, non-empty string" % (p, key))
        else:
            _oneof("%s.%s" % (p, key), m.get(key), allowed, errs)


def _craft_move(p: str, m: Any, errs: List[str]) -> None:
    _craft_option(p, m, errs, "move.", (("area", None), ("intensity", INTENSITIES), ("motion", MOTION_KINDS)))
    if isinstance(m, dict):
        _str_list(p + ".reworks", m.get("reworks"), errs)


def _craft_built(p: str, m: Dict[str, Any], errs: List[str]) -> None:
    """What Claude records about a detail once the build is over."""
    built = m.get("built")
    if not isinstance(built, bool):
        errs.append("%s.built: required, true or false" % p)
    elif built:
        for key, what in (("where", "a CSS selector for where it shows"),
                          ("tied_to", "the anchor, proof or reference it comes from"),
                          ("differs_from_generic", "one sentence on how it differs from the copy-paste version")):
            if not _text(m.get(key)):
                errs.append("%s.%s: required when built is true, %s" % (p, key, what))
    elif not _text(m.get("skipped")):
        errs.append("%s.skipped: required when built is false, the reason it could not be built" % p)


def _craft_round(p: str, r: Any, number: int, errs: List[str]) -> None:
    if not _dict(p, r, errs):
        return
    if r.get("round") != number or not _is_int(r.get("round")):
        errs.append("%s.round: must be %d" % (p, number))
    for key, check, what in (("scores", lambda v: _is_num(v) and 1 <= v <= 10, "a number from 1 to 10"),
                             ("reasons", _text, "one line of reason")):
        given = r.get(key)
        if not _dict("%s.%s" % (p, key), given, errs):
            continue
        for name in CRAFT_CRITERIA:
            if name not in given:
                errs.append("%s.%s.%s: required, %s" % (p, key, name, what))
            elif not check(given[name]):
                errs.append("%s.%s.%s: must be %s" % (p, key, name, what))
        errs += ["%s.%s: %r is not one of %s" % (p, key, k, ", ".join(CRAFT_CRITERIA)) for k in given if k not in CRAFT_CRITERIA]
    weakest = r.get("weakest")
    if not (isinstance(weakest, list) and len(weakest) == CRAFT_WEAKEST and all(_text(w) for w in weakest)):
        errs.append("%s.weakest: must be a list of the %d weakest spots, each a non-empty string" % (p, CRAFT_WEAKEST))


def _craft_done(d: Dict[str, Any], moves: List[Any], errs: List[str]) -> None:
    if d.get("status") != "done":
        errs.append("status: must be \"done\" once the craft step is built and reviewed, found %r" % (d.get("status"),))
    concepts = [c.get("id") for c in d.get("concepts") or [] if isinstance(c, dict)] if isinstance(d.get("concepts"), list) else []
    pick = d.get("concept_pick")
    if not isinstance(pick, dict):
        errs.append("concept_pick: required, an object with the id of the big idea picked, the trials and the reason")
    else:
        if pick.get("id") not in concepts or not _text(pick.get("id")):
            errs.append("concept_pick.id: must be one of the drawn concepts: %s" % ", ".join(map(str, concepts)))
        trials = pick.get("trials")
        if not (isinstance(trials, list) and len(set(map(str, trials))) >= CRAFT_MIN_TRIALS
                and all(isinstance(t, str) and t in concepts for t in trials)):
            errs.append("concept_pick.trials: must be a list of the %d or more drawn concepts whose first screens were built"
                        % CRAFT_MIN_TRIALS)
        elif pick.get("id") not in trials:
            errs.append("concept_pick.trials: must hold concept_pick.id, the trial that was picked")
        if not _text(pick.get("reason")):
            errs.append("concept_pick.reason: required, why the reviewer picked it")
    for i, m in enumerate(moves):
        if isinstance(m, dict):
            _craft_built("moves[%d]" % i, m, errs)
    limits = d.get("limits")
    count = limits.get("count") if isinstance(limits, dict) else None
    if _is_int(count) and len(moves) < count:
        errs.append("moves: holds %d details and the draw gave %d. Keep every drawn detail and mark it built or skipped"
                    % (len(moves), count))
    review = d.get("review")
    if not isinstance(review, list) or len(review) != CRAFT_ROUNDS:
        errs.append("review: must be a list of exactly %d review rounds" % CRAFT_ROUNDS)
    else:
        for i, r in enumerate(review):
            _craft_round("review[%d]" % i, r, i + 1, errs)


def validate_craft(d: Any, stage: str) -> List[str]:
    """The craft file: as craft.py draw writes it (`drawn`), or as Claude leaves it once step 8 is over (`done`)."""
    errs: List[str] = []
    if not _top(d, errs):
        return errs
    try:
        if stage not in CRAFT_STAGES:
            return ["(stage): %r is not one of %s" % (stage, ", ".join(CRAFT_STAGES))]
        if d.get("version") != 1 or not _is_int(d.get("version")):
            errs.append("version: must be 1")
        _oneof("status", d.get("status"), CRAFT_STAGES, errs)
        _int_field("seed", d.get("seed"), errs)
        _oneof("mode", d.get("mode"), MODES, errs)
        limits = d.get("limits")
        if _dict("limits", limits, errs):
            _int_field("limits.count", limits.get("count"), errs, lo=1)
            _int_field("limits.loud_max", limits.get("loud_max"), errs, lo=0)
        concepts = d.get("concepts")
        if not isinstance(concepts, list) or not concepts:
            errs.append("concepts: required, a list of the drawn big ideas")
        else:
            for i, c in enumerate(concepts):
                _craft_option("concepts[%d]" % i, c, errs, "concept.", (("family", None), ("intensity", INTENSITIES)))
        lists = {}
        for key in ("moves", "spares"):
            lists[key] = d.get(key)
            if not isinstance(lists[key], list):
                errs.append("%s: required, must be a list" % key)
                lists[key] = []
            for i, m in enumerate(lists[key]):
                _craft_move("%s[%d]" % (key, i), m, errs)
        if not lists["moves"] and isinstance(d.get("moves"), list):
            errs.append("moves: the draw gave no details")
        every = [m for m in lists["moves"] + lists["spares"] if isinstance(m, dict)]
        seen = [m.get("id") for m in every]
        errs += ["moves: %s is listed twice" % i for i in sorted({i for i in seen if seen.count(i) > 1}, key=str)]
        loud_max = limits.get("loud_max") if isinstance(limits, dict) else None
        loud = sum(m.get("intensity") == "loud" for m in every)
        if _is_int(loud_max) and loud > loud_max:
            errs.append("moves: %d loud details with the spares; at most %d for this taste" % (loud, loud_max))
        areas: Dict[str, int] = {}
        for m in every:
            areas[str(m.get("area"))] = areas.get(str(m.get("area")), 0) + 1
        errs += ["moves: %d details from the %s area with the spares; at most %d" % (n, a, CRAFT_PER_AREA)
                 for a, n in sorted(areas.items()) if n > CRAFT_PER_AREA]
        _str_list("excluded_recent", d.get("excluded_recent"), errs)
        if stage == "drawn":
            if d.get("concept_pick") is not None and not isinstance(d.get("concept_pick"), dict):
                errs.append("concept_pick: must be null or an object")
            if not isinstance(d.get("review"), list):
                errs.append("review: must be a list")
        else:
            _craft_done(d, lists["moves"], errs)
    except Exception as exc:  # pragma: no cover - last-resort guard, never raise
        errs.append("(file): could not be checked: %s" % exc)
    return errs
