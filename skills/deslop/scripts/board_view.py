"""What the boards and the direction look like and say: parts, colours, fonts and sentences for the page.

boards.py serves them and keeps the owner's answers; everything here only reads.
The words are plain ones, for owners who do not build websites. Standard library
only.
"""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote_plus, urlsplit

from draw import FROM_POOL, NO_SIGNATURE, RETURNED, SwapRefused, compose, rule_axis
from shapes import AXES, HEX, ROUNDED, surface_look, validate_candidates, validate_intake, validate_taste
from stage_base import SetupError, as_dict, clean_text, image_kind, read_json, saved_picture

ASSETS = Path(__file__).resolve().parent.parent / "assets"
TOP_REMOVED = 10          # findings listed one by one under "what goes"

# Each font service, as the pools use it: where its stylesheets come from and where its font files do.
# These are the only addresses outside this machine the two screens may load from.
FONT_HOSTS = {"google": ("https://fonts.googleapis.com", "https://fonts.gstatic.com"),
              "fontshare": ("https://api.fontshare.com", "https://cdn.fontshare.com")}
STYLE_HOSTS = [style for style, _ in FONT_HOSTS.values()]
FONT_FILE_HOSTS = [files for _, files in FONT_HOSTS.values()]

NAMES = {"type": "Lettering", "palette": "Colour", "layout": "Layout", "surface": "Lines, boxes and corners",
         "imagery": "Pictures", "motion": "Movement", "signature": "Something only you would have"}
TOO_LOUD = {  # one strong part more than the mode allows
    "calm": "you told us you like things calm, and this would be one loud thing too many",
    "balanced": "this would be one loud thing too many for the balance you described",
    "bold": "even on a bold site this would be one loud thing too many"}
STAYS = {"type": "The type stays as it is now.", "palette": "The colours stay as they are now.",
         "layout": "The layout stays as it is now.", "surface": "Edges and corners stay as they are now.",
         "imagery": "The pictures stay as they are now.", "motion": "The movement stays as it is now.",
         "signature": "What only you would have stays as it is now."}
LIBRARY = "Suggested by us"
LABELS = {"references": "From your references", "wildcard": "A surprise", "pool": LIBRARY}
ON_THE_LIST = " on our list of things that make a site look AI-made."
CAME_BACK = "You turned this down, but nothing else fitted. Tell Claude in the notes if you want it changed."
IDEAS = {"structure": "In how one section is laid out", "illustration": "As one picture",
         "data": "In one chart or table", "type": "In the lettering of one heading"}
ROLE_NAMES = {"background": "background", "text": "text", "muted": "small text", "surface": "boxes", "accent": "highlight",
              "swap_ground": "second background"}
PLAIN = ("#ffffff", "#141414")  # a page with no colours of its own yet


# ----------------------------------------------------------------- colours

def _hex(v: Any) -> Optional[str]:
    if not (isinstance(v, str) and HEX.match(v.strip())):
        return None
    v = v.strip().lower()
    return v if len(v) == 7 else "#" + "".join(c * 2 for c in v[1:])


def _channels(code: str) -> List[float]:
    return [int(code[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def _luminance(code: str) -> float:
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in _channels(code)]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _mix(a: str, b: str, share: float) -> str:
    """The first colour with a share of the second in it: a panel for a palette that names none."""
    return "#" + "".join("%02x" % round(255 * (x + (y - x) * share)) for x, y in zip(_channels(a), _channels(b)))


def _readable(ground: str, *wanted: Optional[str]) -> str:
    """The first wanted colour that can be read on this ground, or black or white."""
    for c in wanted:
        if c and _contrast(c, ground) >= 4.5:
            return c
    return max(PLAIN, key=lambda c: _contrast(c, ground))


def _roles(colours: Iterable[Any]) -> Dict[str, str]:
    """Roles for a plain list of colours: the lightest behind, the darkest for words, the strongest as accent."""
    known = list(dict.fromkeys(c for c in map(_hex, colours) if c))
    if not known:
        return {}
    ground = max(known, key=_luminance)
    if len(known) == 1 and _luminance(ground) < 0.5:
        ground = PLAIN[0]
    text = _readable(ground, min(known, key=_luminance))
    left = [c for c in known if c not in (ground, text)]
    out = {"background": ground, "text": text}
    if left:
        out["accent"] = max(left, key=lambda c: max(_channels(c)) - min(_channels(c)))
    return out


def _palette_roles(spec: Dict[str, Any]) -> Dict[str, str]:
    """A palette option's colours by role, whatever way its spec writes them."""
    for key in ("example", "colors", "colours"):
        given = spec.get(key)
        if isinstance(given, dict):
            named = {k: _hex(v) for k, v in given.items()}
            named = {k: v for k, v in named.items() if v}
            if "background" in named and "text" in named:
                return named
            given = list(named.values())
        if isinstance(given, list) and _roles(given):
            return _roles(given)
    return {}


def _look(roles: Dict[str, str]) -> Dict[str, Any]:
    """The colours the samples of one board are painted in, each safe to read on what is behind it."""
    ground = roles.get("background", PLAIN[0])
    text = roles.get("text") or _readable(ground)
    extra = [k for k in roles if k.startswith(("block_", "item_", "tint_")) or k == "swap_ground"]
    accent = roles.get("accent") or (roles[extra[0]] if extra else text)
    blocks = [[roles[k], _readable(roles[k], roles.get("on_" + k), roles.get("on_item"), roles.get("swap_text"), text)]
              for k in extra]
    muted, on_accent = _readable(ground, roles.get("muted"), text), _readable(accent, roles.get("on_accent"), ground, text)
    deep = _mix(accent, PLAIN[1] if _luminance(on_accent) > _luminance(accent) else PLAIN[0], 0.28)
    return {"background": ground, "text": text, "muted": muted, "accent": accent,
            "on_accent": on_accent, "surface": roles.get("surface") or _mix(ground, text, 0.08), "blocks": blocks,
            # the far ends of the fades: two tints of the ground, a deeper accent, and another colour the palette has
            "tint": _toward(ground, accent, 0.2, text, muted), "tone": _toward(ground, accent, 0.55, text, muted),
            "deep": deep, "second": next((b[0] for b in blocks if b[0] != accent), deep)}


def _toward(ground: str, colour: str, most: float, *words: str) -> str:
    """The ground with as much of the colour in it as these words allow: they can still be read there."""
    for part in range(round(most * 100), 0, -2):
        mixed = _mix(ground, colour, part / 100)
        if all(_contrast(w, mixed) >= 4.5 for w in words):
            return mixed
    return ground


def _does(look: Dict[str, Any]) -> str:
    """What a surface does, in words anybody knows: "Rounded corners, soft shadow, no gradient"."""
    corners = "Rounded corners" if look["radius"] >= ROUNDED else "Slightly rounded corners" if look["radius"] else "Square corners"
    return "%s, %s, %s" % (corners, look["shadow"] + " shadow" if look["shadow"] else "no shadow",
                           "a gradient" if look["gradient"] else "no gradient")


def _role_name(role: str) -> str:
    if role in ROLE_NAMES:
        return ROLE_NAMES[role]
    kind, _, which = role.partition("_")
    if kind in ("block", "item") and len(which) == 1:
        return "extra colour %d" % (ord(which) - ord("a") + 1)
    return which or kind


def _swatches(roles: Dict[str, str]) -> List[Dict[str, str]]:
    order = [r for r in ("background", "text", "muted", "surface", "accent") if r in roles]
    order += [r for r in roles if r not in order and not r.startswith("on_") and r != "swap_text"]
    return [{"name": _role_name(r), "hex": roles[r]} for r in order]


# ------------------------------------------------------------------- fonts

def _face(v: Any, weight: int) -> Dict[str, Any]:
    face = as_dict(v)
    family = re.sub(r"[\"'\\]", "", clean_text(face.get("family")).split(",")[0]).strip()
    w = face.get("weight")
    known = isinstance(w, int) and not isinstance(w, bool) and 1 <= w <= 1000
    return {"family": family, "weight": w if known else weight, "class": clean_text(face.get("class")),
            "source": clean_text(face.get("source")).lower()}


def _slug(family: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", family.lower()).strip("-")


def _own_font_addresses(family: str, service: str) -> List[str]:
    """Made from the family name and nothing else. Bold is asked for on its own: not every font has it."""
    if service == "fontshare":
        return ["%s/v2/css?f[]=%s@400,700&display=swap" % (FONT_HOSTS[service][0], _slug(family))]
    return ["%s/css2?family=%s%s&display=swap" % (FONT_HOSTS[service][0], quote_plus(family), w) for w in ("", ":wght@700")]


def _font_addresses(spec: Dict[str, Any], faces: List[Dict[str, Any]]) -> List[str]:
    """The stylesheets that bring a type option's fonts, from the two font services and nowhere else.

    The names in them are the fonts' own; nothing of the owner's goes into an address.
    """
    given = spec.get("preview_css")
    try:
        if isinstance(given, str) and "%s://%s" % urlsplit(given)[:2] in STYLE_HOSTS:
            return [given]
    except ValueError:  # not an address at all; the fonts' own names still make one
        pass
    wanted: Dict[str, Dict[str, set]] = {}
    for f in faces:
        if f["family"] and f["source"] in FONT_HOSTS:
            wanted.setdefault(f["source"], {}).setdefault(f["family"], set()).add(f["weight"])
    out = []
    for source, families in wanted.items():
        if source == "google":
            parts = ["family=%s:wght@%s" % (quote_plus(name), ";".join(map(str, sorted(ws))))
                     for name, ws in sorted(families.items())]
            out.append("%s/css2?%s&display=swap" % (FONT_HOSTS[source][0], "&".join(parts)))
        else:
            parts = ["f[%d]=%s@%s" % (i, _slug(name), ",".join(map(str, sorted(ws))))
                     for i, (name, ws) in enumerate(sorted(families.items()))]
            out.append("%s/v2/css?%s&display=swap" % (FONT_HOSTS[source][0], "&".join(parts)))
    return out


# ------------------------------------------------------------------- words

def join_words(words: List[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1] if words else ""


def _sentence(text: str) -> str:
    text = text.strip()
    if text and text[0].islower():
        text = text[0].upper() + text[1:]
    return text if not text or text.rstrip("\"'”’)")[-1:] in (".", "!", "?") else text + "."


def _times(n: Any) -> str:
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        return ""
    return ", found once" if n == 1 else ", found %d times" % n


def _size(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < math.inf


def _list(v: Any) -> List[Any]:
    return v if isinstance(v, list) else []


def _needs_you_file(path: Path) -> List[str]:
    """The lines of needs-you.md as plain sentences, without its markup."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    out = []
    for line in lines:
        line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s*)?", "", line)
        line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)
        line = re.sub(r"[*_`]{1,3}(?=\S)|(?<=\S)[*_`]{1,3}", "", line).strip()
        if line and not line.startswith(("#", "<!--", "|", "---")):
            out.append(_sentence(line))
    return out

# -------------------------------------------------------------------- view

class BoardView:
    """One site's boards in plain words. `cards` and `round` are the boards on show."""

    cards: Dict[str, Any]
    round: int

    def __init__(self, d: Path):
        self.d = d
        self.intake = self._checked("intake.json", validate_intake)
        self.taste = self._checked("taste.json", validate_taste)
        self.audit = as_dict(read_json(d / "audit.json"))
        if not isinstance(self.audit.get("findings"), list):
            self.audit = dict(self.audit, findings=[])
        self.candidates = read_json(d / "candidates.json") or []
        self._stop_on("candidates.json", validate_candidates(self.candidates))
        self.inventory = as_dict(read_json(d / "inventory.json"))
        self.pools = as_dict(read_json(ASSETS / "pools.json", required=True))
        self.words = as_dict(read_json(ASSETS / "plain-words.json", required=True))
        self.titles = {r["id"]: r["title"] for r in as_dict(read_json(ASSETS / "detectors.json", required=True))["rules"]}
        self.options = {o["id"]: o for o in self.pools["options"] + self.candidates}
        self.anchors = {a["text"].strip().casefold(): a for a in self.intake.get("anchors") or []}
        self.references = {r["id"]: (i + 1, r) for i, r in enumerate(self.intake.get("references") or [])}

    # -- reading

    def _stop_on(self, name: str, problems: List[str]) -> None:
        if problems:
            raise SetupError("%s does not check out\n  %s" % (self.d / name, "\n  ".join(problems)))

    def _checked(self, name: str, validate: Any) -> Dict[str, Any]:
        if not (self.d / name).is_file():
            raise SetupError("missing %s: the first part of the stepper (--stage intake) writes it" % (self.d / name))
        data = read_json(self.d / name)
        self._stop_on(name, validate(data))
        return data

    def picture(self, name: str) -> Optional[Tuple[bytes, str]]:
        """A reference picture from refs/ and its content type, or None for anything else."""
        f = "refs/" + name
        if not saved_picture(self.d, f):
            return None
        raw = (self.d / f).read_bytes()
        kind = image_kind(raw)
        return (raw, kind[1]) if kind else None

    # -- parts

    def giveaway(self, oid: str) -> str:
        known = as_dict(self.words.get("giveaways")).get(oid)
        if known:
            return known + ON_THE_LIST
        if oid.startswith("second-order:font:"):
            return "The font %s is%s" % (oid.rsplit(":", 1)[-1], ON_THE_LIST)
        if oid in self.titles:
            return "%s: this is%s" % (self.titles[oid], ON_THE_LIST)
        return "Something in it is" + ON_THE_LIST

    def _reference_text(self, ids: Iterable[str]) -> str:
        numbers = [str(self.references[i][0]) for i in ids if i in self.references]
        return "your reference" + ("s " if len(numbers) > 1 else " ") + join_words(numbers) if numbers else "your references"

    def _source(self, axis: str, oid: str) -> Tuple[str, List[str]]:
        """Where a part came from, and the reference ids behind it."""
        if axis == "signature":
            said = as_dict(as_dict(self.options.get(oid)).get("spec")).get("from", "")
            if self.anchors.get(said.strip().casefold(), {}).get("source") == "site":
                return "From your current site", []
            return ("From what you said about yourself" if self.intake["site_type"] == "personal" else
                    "From what you told us"), []
        option = self.options[oid]
        refs = [r for r in option.get("refs") or [] if r in self.references]
        if option.get("origin") == "owner":
            return "From " + self._reference_text(refs), refs
        if option.get("origin") == "claude":
            return "Found by Claude for this site", []
        return LIBRARY, []

    def part(self, axis: str, oid: str, warnings: List[str] = ()) -> Dict[str, Any]:
        """One part of a board as the page shows it: its name, one line, where it came from and what to draw."""
        source, refs = self._source(axis, oid)
        out: Dict[str, Any] = {"id": oid, "axis": axis, "name": NAMES[axis], "source": source, "source_refs": refs,
                               "warnings": [self.giveaway(i) for i in warnings]}
        if axis == "signature":
            if oid == NO_SIGNATURE:
                out.update(label="Nothing personal on this board", line="", source="", none=True)
            else:
                spec = self.options[oid]["spec"]
                out.update(label=IDEAS[spec["form"]], line=_sentence(spec["text"]))
            return out
        option = self.options[oid]
        spec = as_dict(option.get("spec"))
        said = as_dict(self.words.get("options")).get(oid)
        if said:
            label, line = said
        else:  # a reference's part, in Claude's words
            label = clean_text(option.get("label")) or _sentence(source).rstrip(".")
            line = "" if axis == "type" and "origin" not in option else next(
                (clean_text(spec[k]) for k in ("derive", "what", "note", "edges") if clean_text(spec.get(k))), "")
        out.update(label=label, line=line)
        if axis == "type":
            heading, body = _face(spec.get("heading"), 700), _face(spec.get("body"), 400)
            out.update(fonts={"heading": heading, "body": body}, css=_font_addresses(spec, [heading, body]))
            if "origin" not in option:  # the pool's own label counts weights, which says nothing to most people
                one, two = heading["family"], body["family"]
                out["label"] = "%s throughout" % one if one == two else "%s for headings, %s for text" % (one, two)
        elif axis == "palette":
            origin = option.get("origin")
            roles = _palette_roles(spec)
            out.update(colours=_swatches(roles), colours_from="Example colours" if origin is None else
                       "Colours from %s" % (self._reference_text(refs) if origin == "owner" else "a reference Claude found"),
                       example=origin is None, pair=[_look(roles)["text"], _look(roles)["background"]] if roles else None)
        elif axis == "layout":
            out["wire"] = [b for b in _list(spec.get("wire"))
                           if isinstance(b, dict) and all(_size(b.get(k)) for k in "xywh")]
        elif axis == "surface":
            drawing = oid.split(".", 1)[1] if "origin" not in option else spec["draw_as"]
            drawn = as_dict(as_dict(self.options.get("surface." + drawing)).get("spec"))  # says what a reference's part leaves out
            spec = {k: spec.get(k, drawn.get(k)) for k in ("radius_px", "shadow", "gradient")}
            look, given = surface_look(spec), spec["radius_px"]
            small = [r for r in (given if isinstance(given, list) else [given]) if _size(r) and r]
            out.update(drawing=drawing, radius=look["radius"], radius_small=min(small, default=0), does=_does(look))
        elif axis == "motion":
            out["kind"] = spec.get("kind")
        return out

    def _reference(self, rid: str, note: str) -> Dict[str, Any]:
        number, r = self.references[rid]
        url = clean_text(r.get("url"))
        f = r.get("file")
        shown = saved_picture(self.d, f) and self.picture(f[len("refs/"):]) is not None
        if url:
            title = re.sub(r"^https?://(?:www\.)?", "", url).rstrip("/")
        else:
            title = re.sub(r"^\d+-", "", str(f).rsplit("/", 1)[-1])
        return {"id": rid, "number": number, "title": title, "url": url, "picture": f if shown else None, "note": note}

    # -- boards

    def _boards(self) -> List[Dict[str, Any]]:
        return [self._board(c) for c in self.cards["cards"]]

    def _board(self, card: Dict[str, Any]) -> Dict[str, Any]:
        warned = {w["axis"]: w["ids"] for w in card.get("warnings") or []}
        carried = as_dict(self.cards.get("carried"))
        seen_before = set(self.cards.get("excluded") or []) if self.round == 2 else set()
        parts = {}
        for ax in AXES:
            if ax in card["picks"] and (ax != "signature" or self._has_ideas()):
                oid = card["picks"][ax]
                parts[ax] = dict(self.part(ax, oid, warned.get(ax, [])), carried=carried.get(ax),
                                 seen=ax not in carried and oid in seen_before)
        refs = []
        for r in card.get("refs") or []:
            if r.get("id") in self.references:
                taken = [NAMES[ax].lower() for ax, p in parts.items() if r["id"] in p["source_refs"] and not p["carried"]]
                refs.append(self._reference(r["id"], "Taken from it: %s." % join_words(taken) if taken else ""))
        return {"id": card["id"], "label": LABELS.get(card.get("origin"), LIBRARY), "origin": card.get("origin", "pool"),
                "warnings": [w for w in card.get("warnings") or []], "parts": parts, "refs": refs,
                "look": self._board_look(card["picks"].get("palette"))}

    def _has_ideas(self) -> bool:
        """Whether any board holds a personal touch; with none written, the part is not shown at all."""
        return any(c["picks"].get("signature", NO_SIGNATURE) != NO_SIGNATURE for c in self.cards["cards"])

    def _board_look(self, palette: Optional[str]) -> Dict[str, Any]:
        """The board's own colours; with the palette out of play, the owner's brand or current ones."""
        if palette:
            return _look(_palette_roles(as_dict(self.options[palette].get("spec"))))
        return _look(_roles(self._own_colours()))

    def _own_colours(self) -> List[str]:
        locked = as_dict(as_dict(self.intake.get("locks")).get("palette")).get("colors")
        if locked:
            return list(locked)
        return [c["hex"] for c in self.inventory.get("colors") or [] if isinstance(c, dict) and _hex(c.get("hex"))][:5]

    def _own_fonts(self) -> List[str]:
        locked = as_dict(as_dict(self.intake.get("locks")).get("type")).get("families")
        if locked:
            return list(locked)
        return [f["family"] for f in self.inventory.get("fonts") or []
                if isinstance(f, dict) and clean_text(f.get("family"))][:2]

    def _font_service(self, family: str) -> str:
        """The font service that has this family: the site loads it from there already, or the library names it. Else ""."""
        for f in self.inventory.get("fonts") or []:
            address = clean_text(as_dict(f).get("source"))
            if clean_text(as_dict(f).get("family")).lower() != family.lower():
                continue
            for service, (host, _) in FONT_HOSTS.items():
                named = {"google": quote_plus(family), "fontshare": _slug(family)}[service]
                if address.startswith(host + "/") and named.lower() in address.lower():
                    return service
        for o in self.pools["options"]:
            for face in (o["spec"].get("heading"), o["spec"].get("body")) if o["axis"] == "type" else ():
                if as_dict(face).get("family", "").lower() == family.lower() and face.get("source") in FONT_HOSTS:
                    return face["source"]
        return ""

    def _stays(self) -> List[Dict[str, Any]]:
        """The parts no board touches, because the owner locked or kept them."""
        out = []
        locked = self.cards.get("locked_axes") or []
        for ax in AXES:
            if ax not in locked and ax not in (self.cards.get("kept_axes") or []):
                continue
            entry: Dict[str, Any] = {"axis": ax, "name": NAMES[ax], "text": STAYS[ax]}
            if ax == "palette":
                entry["colours"] = [c for c in map(_hex, self._own_colours()) if c]
                if ax in locked:
                    entry["text"] = "Your own colours stay."
            if ax == "type":
                fonts = entry["fonts"] = self._own_fonts()
                if ax in locked:
                    entry["text"] = "Your own fonts stay: %s." % join_words(fonts)
                found = {f: self._font_service(f) for f in fonts}
                entry["css"] = [a for f in fonts if found[f] for a in _own_font_addresses(f, found[f])]
                unknown = [f for f in fonts if not found[f]]
                if unknown:  # loaded from nowhere, so the samples may show something else
                    entry["note"] = "The samples here show %s only if this computer has %s." % (
                        join_words(unknown), "it" if len(unknown) == 1 else "them")
            out.append(entry)
        return out

    def _sample(self) -> Dict[str, Any]:
        """The words in the samples: the owner's own, nothing made up."""
        subject = self.intake["subject"]
        structure = self.intake["structure"]
        lines = []
        audience = clean_text(subject.get("audience")) or clean_text(structure.get("visitors"))
        if audience:
            lines.append(_sentence("For " + re.sub(r"^for\s+", "", audience, flags=re.I)))
        for p in (self.intake.get("proof") or [])[:1]:
            lines.append("%s (%s)." % (clean_text(p["claim"]).rstrip("."), clean_text(p["source"]).rstrip(".")))
        if not lines:
            lines.append(_sentence(clean_text(structure.get("goal"))))
        return {"headline": subject["one_line"], "paragraph": " ".join(lines), "name": subject["name"].strip(),
                "action": clean_text(structure.get("primary_action")) or "Get in touch",
                "sections": [s["name"].strip() for s in structure["sections"] if s["status"] != "cut"]}

    def _missing(self) -> List[str]:
        """Parts for which nothing in the library fits this site."""
        return ["%s: nothing in our library fits this site, so Claude will settle it with you." % NAMES[ax]
                for ax in self.cards.get("empty_axes") or []]

    def _gave_way(self, made: Dict[str, Any], first_set: bool) -> List[str]:
        """Each liked part that had to give way, why (one strong part too many, or it does not go with another
        part that stays), and what is there instead."""
        out = []
        for g in made.get("gave_way") or []:
            if g["id"] not in self.options:  # a candidate since taken out, so there is no name to give
                continue
            axis, instead = g["axis"], as_dict(made.get("carried" if first_set else "from")).get(g["axis"])
            against = g.get("clashes_with") or []
            why = self._no_match(against) if against else TOO_LOUD[self.cards["mode"]]
            still = "would rather have it" if against else "want it anyway"
            if not first_set:
                then = "Another one takes its place."
            elif instead:
                then = "The one you liked on board %s stays instead." % instead
            else:
                then = "The new boards show %s instead." % ("others" if against else "quieter ones")
            out.append("You liked %s, but %s. %s Tell Claude if you %s."
                       % (self._called(g, " of the first set" if first_set else ""), why, then, still))
        return out

    def _why_new(self) -> Optional[str]:
        """Why the second set was drawn, for the top of the page."""
        why = as_dict(self.cards.get("why_new"))
        if self.round != 2 or not why:
            return None
        because = {"none": "None of the first three was close enough",
                   "asked": "You asked for different boards"}.get(why["because"])
        if not because:
            because = "You turned down the %s of board %s, and no other board had one you liked that fits" % (
                join_words([NAMES[ax].lower() for ax in why["axes"]]), why["board"])
        return because + ", so these three are new."

    def _needs_new(self, plan: Dict[str, Any], picks: Dict[str, Any]) -> Dict[str, Any]:
        """What has no replacement on the first boards, why, and the closest fit the owner can go on with instead."""
        closest = self.compose(dict(picks, closest=True))
        board = picks["pick"]
        needs = []
        for ax in plan["redraw_axes"]:
            text = "You turned down the %s of board %s." % (NAMES[ax].lower(), board)
            lost = [g for g in plan["gave_way"] if g["axis"] == ax]
            for g in lost:
                why = self._no_match(g["clashes_with"]) if g.get("clashes_with") else TOO_LOUD[self.cards["mode"]]
                text += " You liked %s, but %s." % (self._called(g), why)
            needs.append({"axis": ax, "name": NAMES[ax],
                          "text": text if lost else text + " No other board has one you liked."})
        return {"needs_new": needs, "liked": ["%s, board %s: %s" % (NAMES[ax], c["id"], self.part(ax, c["picks"][ax])["label"])
                                              for c in self.cards["cards"] for ax in c["picks"]
                                              if picks["reactions"].get(c["id"], {}).get(ax) == "like"], "closest": [self.part(ax, closest["picks"][ax]) for ax in plan["redraw_axes"]],
                "look": self._board_look(closest["picks"].get("palette"))}

    def _no_match(self, against: List[Dict[str, Any]]) -> str:
        return "it does not work together with %s, which %s" % (
            join_words([self._called(o) for o in against]),
            "you also liked" if all(o["liked"] for o in against) else "stays" if len(against) == 1 else "stay")

    def _cannot_join(self, e: SwapRefused, name: str = "") -> str:
        """Why a part the owner asked for cannot be used, and what they can do about it."""
        beside = join_words([self._called(o) for o in e.against])
        if e.rule == "clash":
            why = self._no_match(e.against)
        elif e.rule == "giveaways":
            why = "it would be one thing more from our list of what makes a site look AI-made, beside " + beside
        else:
            why = "%s, beside %s" % (TOO_LOUD[self.cards["mode"]], beside)
        change = " To use it, mark %s “Not for me” on the boards." % ("that one" if len(e.against) == 1 else "one of those")
        return "%s cannot be used here: %s.%s" % (name or self._called(e.part), why, change if any(o["liked"] for o in e.against) else "")

    def _called(self, g: Dict[str, Any], of: str = "") -> str:
        """A part by its name, what it is and the board it was on."""
        return "\u201c%s\u201d (%s, board %s%s)" % (
            self.part(g["axis"], g["id"])["label"], NAMES[g["axis"]].lower(), g["board"], of)

    # -- the direction

    def compose(self, picks: Dict[str, Any]) -> Dict[str, Any]:
        return compose(self.cards, picks, self.pools, refused=self.cards.get("refused"), candidates=self.candidates)

    def _also(self, direction: Dict[str, Any], picks: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
        """Per axis the liked parts that are not used, each with what using it instead would do."""
        out: Dict[str, List[Dict[str, Any]]] = {}
        for g in direction["also_liked"]:
            ax, board = g["axis"], g["board"]
            text = "You also liked \u201c%s\u201d on board %s." % (self.part(ax, g["id"])["label"], board)
            can = True
            try:
                swapped = self.compose(dict(picks, use=self._swapped(picks, ax, board)))
                for other, oid in direction["picks"].items():
                    if other != ax and swapped["picks"].get(other, oid) != oid:
                        text += " With it, \u201c%s\u201d (%s) also makes way for \u201c%s\u201d." % (
                            self.part(other, oid)["label"], NAMES[other].lower(),
                            self.part(other, swapped["picks"][other])["label"])
            except SwapRefused as e:
                can = False
                text += " " + self._cannot_join(e, "It" if e.part["id"] == g["id"] else "")
            out.setdefault(ax, []).append(dict(g, text=text, can=can))
        return out

    @staticmethod
    def _swapped(picks: Dict[str, Any], axis: str, board: str) -> Dict[str, str]:
        """The parts to swap in with one more, the newest last."""
        return {**{ax: b for ax, b in (picks.get("use") or {}).items() if ax != axis}, axis: board}

    def _direction_view(self, direction: Dict[str, Any], picks: Dict[str, Any]) -> Dict[str, Any]:
        returned = {r["axis"] for r in direction.get("returned_axes") or []}
        carried = as_dict(self.cards.get("carried"))
        overrides = {o["axis"]: o["ids"] for o in direction["overrides"]}
        also = self._also(direction, picks)
        parts = []
        for ax, oid in direction["picks"].items():
            if ax == "signature" and not self._has_ideas():
                continue
            part = self.part(ax, oid, overrides.get(ax, []))
            where = direction["from"][ax]
            liked = as_dict(picks["reactions"].get(where)).get(ax) == "like"
            if part.get("none"):
                turned = any(as_dict(r).get(ax) == "dislike" for r in picks["reactions"].values())
                part["label"] = "Nothing personal in the look"
                part["line"] = ("You turned the idea down. " if turned else "") + "If you have one of your own, write it in the note."
                text = ""
            elif where == FROM_POOL:
                text = LIBRARY + ". It was not on the boards: it is the closest fit among the parts you have not turned down."
            elif where == RETURNED:
                text = part["source"] + "."
            elif ax in carried and oid == self._card(where).get("picks", {}).get(ax):
                text = "First round, board %s. %s." % (carried[ax], part["source"])
            elif liked and where != picks["pick"]:
                text = "Board %s, because you liked it there. %s." % (where, part["source"])
            else:
                text = "Board %s. %s." % (where, part["source"])
            hue = as_dict(direction.get("accent_hue")).get("name") if ax == "palette" and "accent" in as_dict(
                as_dict(self.options[oid].get("spec")).get("roles")) else None
            if hue:
                text += " Accent: %s %s, unless your answers name a colour." % ("an" if hue[0] in "aeiou" else "a", hue)
            parts.append(dict(part, **{"from": text, "returned": CAME_BACK if ax in returned else None,
                                       "also": also.get(ax, []), "swapped": ax in (picks.get("use") or {})}))
        structure = self.intake["structure"]
        facts = {k: structure.get(k) or "" for k in ("goal", "primary_action", "visitors", "first_screen")}
        return {"direction": direction, "summary": self._summary(direction), "parts": parts, "stays": self._stays(),
                "look": self._board_look(direction["picks"].get("palette")), "unplaced": self._unplaced(),
                "gave_way": self._gave_way(direction, first_set=False),
                "structure": dict(facts, sections=structure["sections"]),
                "more": self.round == 1}

    def _unplaced(self) -> List[str]:
        out = []
        for oid in self.cards.get("unplaced") or []:
            option = self.options.get(oid)
            if option:
                where = self._reference_text(option.get("refs") or [])[len("your "):]
                out.append("You liked the %s of %s, but it did not reach a board. Tell Claude in the notes if you want it."
                           % (NAMES[option["axis"]].lower(), where))
        return out

    def _summary(self, direction: Dict[str, Any]) -> Dict[str, List[str]]:
        """What goes, what stays and what the owner still has to bring, one plain sentence each."""
        stays = set(direction["locked_axes"]) | set(direction["kept_axes"])
        kept_ids = {i for o in direction["overrides"] for i in o["ids"]}
        going = [f for f in self.audit["findings"] if isinstance(f, dict) and f.get("tier") in ("broken", "tell")
                 and not f.get("locked") and f.get("id") not in kept_ids and rule_axis(f) not in stays
                 and clean_text(f.get("title"))]
        going.sort(key=lambda f: (f["tier"] != "broken", -(f.get("count") if isinstance(f.get("count"), int) else 0)))
        removed = ["%s%s." % (clean_text(f["title"]), _times(f.get("count"))) for f in going[:TOP_REMOVED]]
        if len(going) > TOP_REMOVED:
            removed.append("And %d more from the scan." % (len(going) - TOP_REMOVED))

        locks = as_dict(self.intake.get("locks"))
        kept = [_sentence(clean_text(k)) for k in self.intake.get("must_keep") or [] if clean_text(k)]
        if locks.get("logo"):
            kept.append("Your logo, exactly as it is.")
        for entry in self._stays():
            text = entry["text"].rstrip(".")
            if entry["axis"] in direction["locked_axes"] and entry.get("colours"):
                text += ": " + ", ".join(entry["colours"])
            kept.append(text + ".")
        for o in direction["overrides"]:
            for i in o["ids"]:
                kept.append("%s You chose to keep it." % self.giveaway(i))
        return {"removed": removed, "kept": kept, "needs_you": self._needs_you()}

    def _needs_you(self) -> List[str]:
        out = _needs_you_file(self.d / "needs-you.md")
        structure = self.intake["structure"]
        if not self.intake.get("proof"):
            out.append("One result or fact with a source. There is none yet, so the site will not claim one.")
        if not clean_text(structure.get("primary_action")):
            out.append("The one thing a visitor should do.")
        if not clean_text(self.intake["subject"].get("audience")) and not clean_text(structure.get("visitors")):
            out.append("Who the site is for.")
        if not self.intake.get("anchors"):
            out.append("Something that is only yours: a place, an object, a habit.")
        for s in structure["sections"]:
            if s["status"] == "new" and not clean_text(s.get("purpose")):
                out.append("The content of the new section, %s." % s["name"].strip())
        return list(dict.fromkeys(out))
