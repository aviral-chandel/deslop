#!/usr/bin/env python3
"""Local stepper page: the owner answers the intake, and later picks a direction, in their own browser.

    python3 stepper.py --stage intake --dir .deslop [--port 0] [--no-browser] [--timeout 1800]
    python3 stepper.py --stage boards --dir .deslop [the same options]
    python3 stepper.py --stage boards --dir .deslop --html .deslop/boards.html [--round 2]

The first line printed is `DESLOP_URL http://127.0.0.1:<port>/?t=<token>`.
Exit 0 after a valid submit (intake.json and taste.json, or picks.json and
direction.json, written), 3 when the page is closed without a submit, nothing
is heard from it for --timeout seconds or the run reaches three hours, 2 on a
usage or read error. With --html nothing is served: the boards are written as
one page for an owner who answers in the chat, and --round 2 first draws the
second set from the reactions in picks.json.

The page autosaves the answers to intake-progress.json or picks-progress.json
(POST /draft), and a new run picks them up again, so closing the tab loses
nothing; a valid submit deletes that file.

The server binds 127.0.0.1 only, and every route, the page and its files
included, needs the one-time token (`?t=`). The intake page loads nothing from
elsewhere; the boards page loads the fonts it shows and nothing else.
Python 3.9+, standard library only.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import re
import secrets
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlsplit

from boards import BoardsStage, write_page
from draw import DEFAULT_LEDGER, draw_queries, search_words
from shapes import ANCHOR_KINDS, SITE_TYPES, validate_intake, validate_taste
from stage_base import (STAGE_STEPS, STEPS, Answer, Reply, Route, SetupError, as_dict, clean_text, finding_example,
                        forgiving_console, image_kind, keep_private, read_json, saved_picture, write_json)
from taste import draw_quiz, score

SKILL = Path(__file__).resolve().parent.parent
ASSETS = SKILL / "assets"
PAGE_DIR = ASSETS / "stepper"
BANK_PATH = ASSETS / "taste-questions.json"
SOURCES_PATH = ASSETS / "sources.json"
WORDS_PATH = ASSETS / "plain-words.json"
RULES_PATH = ASSETS / "detectors.json"

MAX_BODY = 15 * 1024 * 1024       # a request body above this is refused before it is read
MAX_REF_BYTES = 10 * 1024 * 1024  # one reference picture
MAX_REFS = 12                     # pictures one intake holds
MAX_DRAFT = 1024 * 1024           # an autosaved draft is text only
PROGRESS_FILE = "intake-progress.json"
# intake.json holds these keys and no others; a draft may also hold what the owner had half typed
INTAKE_KEYS = ("site_type", "subject", "brief", "anchors", "proof", "references", "structure", "must_keep",
               "keep_axes", "locks", "private_terms", "search_words", "quiz_answers", "pages")
DRAFT_KEYS = INTAKE_KEYS + ("unsent",)
INTAKE_STEPS = [n.lower() for n in STAGE_STEPS["intake"]]
QUERY_COUNT = 8                   # search links per draw
CLOSE_GRACE = 3.0                 # seconds a closed page has to come back (a reload) before the server gives up
MAX_RUN = 3 * 60 * 60             # no run lasts longer, even with a page left open; the answers are autosaved
EXIT_DONE, EXIT_USAGE, EXIT_GONE = 0, 2, 3

# The About questions, word for word from references/intake.md. "other" sites get
# the personal set; the fifth business question is the personal like and
# cannot-stand question, written out in full.
ABOUT_PERSONAL = [
    "What do you do, and for whom, in one plain sentence?",
    "One piece of work you are proud of, and one number or fact about it you can prove.",
    "Three things about you that have nothing to do with work, such as a place, an object, a habit or a sport.",
    "Is anything on the current site truly yours and must stay?",
    "Something whose look you like and something you cannot stand: a site, a magazine, a shop, a film.",
]
ABOUT_BUSINESS = [
    "What do you sell, and to whom?",
    "One good result for a customer, and where the number comes from.",
    "Where the business comes from: a place, a founder, a craft, a material.",
    "Brand rules that must stay: logo, colours, fonts.",
    ABOUT_PERSONAL[4],
]
ABOUT_QUESTIONS = {"personal": ABOUT_PERSONAL, "business": ABOUT_BUSINESS,
                   "product": ABOUT_BUSINESS, "other": ABOUT_PERSONAL}

TIER_ORDER = {"broken": 0, "tell": 1, "soft": 2}
TOP_FINDINGS = 5

SAFE_NAME = re.compile(r"[^A-Za-z0-9.-]")
STATIC_TYPES = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}
PAGE_CSP = {"default-src": "'none'", "script-src": "'self'", "style-src": "'self'", "img-src": "'self' data: blob:",
            "connect-src": "'self'", "base-uri": "'none'", "form-action": "'none'", "frame-ancestors": "'none'"}


def _csp(outside: Dict[str, List[str]]) -> str:
    """The page's content policy; `outside` adds the only other addresses a stage may load from."""
    rules = dict(PAGE_CSP)
    for rule, hosts in outside.items():
        rules[rule] = " ".join(([rules[rule]] if rule in rules else []) + hosts)
    return "; ".join("%s %s" % r for r in rules.items())


# ---------------------------------------------------------------- payload

def _found(audit: Dict[str, Any]) -> Dict[str, Any]:
    plain = as_dict(as_dict(read_json(WORDS_PATH, required=True)).get("findings"))
    rules = as_dict(read_json(RULES_PATH, required=True)).get("rules") or []
    fonts = next((clean_text(r.get("pattern")).split("|") for r in rules if r.get("id") == "TY-01"), [])
    findings = [f for f in audit.get("findings") or [] if isinstance(f, dict)]
    summary = as_dict(audit.get("summary"))
    counts = {}
    for tier in TIER_ORDER:
        n = summary.get(tier)
        if not (isinstance(n, int) and not isinstance(n, bool) and n >= 0):
            n = sum(1 for f in findings if f.get("tier") == tier)
        counts[tier] = n

    def count(f: Dict[str, Any]) -> int:
        c = f.get("count")
        return c if isinstance(c, int) and not isinstance(c, bool) else 0

    serious = sorted((f for f in findings if f.get("tier") in TIER_ORDER and not f.get("locked")),
                     key=lambda f: (TIER_ORDER[f["tier"]], -count(f)))
    top = [{"id": clean_text(f.get("id")), "tier": f["tier"], "title": clean_text(f.get("title")), "count": count(f),
            "says": plain.get(f.get("id")) or clean_text(f.get("title")),
            "example": finding_example(clean_text(f.get("id")), f.get("evidence"), fonts)}
           for f in serious[:TOP_FINDINGS]]
    return {"target": clean_text(audit.get("target")), "pages": audit.get("pages"),
            "site_type": audit.get("site_type") if audit.get("site_type") in SITE_TYPES else None,
            "summary": counts, "top": top, "scanned": bool(audit)}


def _structure(inventory: Dict[str, Any], draft: Dict[str, Any]) -> Dict[str, Any]:
    ds = as_dict(draft.get("structure"))
    drafted = [s for s in ds.get("sections") or [] if isinstance(s, dict) and clean_text(s.get("name"))]
    purposes = {clean_text(s["name"]): clean_text(s.get("purpose")) for s in drafted}
    names = [clean_text(n) for n in inventory.get("sections") or [] if clean_text(n)]
    if names:
        sections = [{"name": n, "purpose": purposes.get(n, ""), "status": "keep"} for n in names]
    else:  # no scan of the sections: fall back to what Claude drafted
        sections = [{"name": clean_text(s["name"]), "purpose": clean_text(s.get("purpose")),
                     "status": s.get("status") if s.get("status") in ("keep", "new", "cut") else "keep"}
                    for s in drafted]
    out = {k: clean_text(ds.get(k)) for k in ("goal", "primary_action", "visitors", "first_screen")}
    out["sections"] = sections
    return out


def _load_quiz(d: Path, bank: Dict[str, Any], site_type: str) -> Dict[str, Any]:
    path = d / "quiz.json"
    quiz = read_json(path)
    if quiz is None:  # Claude normally draws it first; draw and keep one so scoring sees the same quiz
        quiz = draw_quiz(bank, site_type)
        try:
            write_json(path, quiz)
        except OSError as exc:
            raise SetupError("cannot write %s: %s" % (path, exc))
    if not isinstance(quiz, dict) or not isinstance(quiz.get("questions"), list):
        raise SetupError("%s has no questions list" % path)
    return quiz


def _page_quiz(quiz: Dict[str, Any], bank: Dict[str, Any]) -> Dict[str, Any]:
    """The quiz as the page needs it: no scores, and both wordings so a changed site type reads right."""
    by_id = {q.get("id"): q for q in bank.get("questions") or [] if isinstance(q, dict)}
    out = []
    for q in quiz["questions"]:
        if not isinstance(q, dict):
            continue
        b = as_dict(by_id.get(q.get("id")))
        personal = clean_text(b.get("prompt")) or clean_text(q.get("prompt"))
        business = clean_text(b.get("prompt_business")) or personal
        options = [{"id": o.get("id"), "label": o.get("label"),
                    "render": {"words": "line"} if b.get("words_only") or o.get("words_only") else as_dict(o.get("render"))}
                   for o in q.get("options") or [] if isinstance(o, dict)]
        out.append({"id": q.get("id"), "kind": q.get("kind"), "dislike": bool(q.get("dislike")),
                    "prompt": clean_text(q.get("prompt")) or personal, "options": options,
                    "prompts": {"personal": personal, "other": personal, "business": business, "product": business}})
    return {"seed": quiz.get("seed"), "questions": out}


def _intake_payload(d: Path, quiz: Dict[str, Any], bank: Dict[str, Any], sources: Dict[str, Any],
                    audit: Dict[str, Any], inventory: Dict[str, Any], draft: Dict[str, Any],
                    site_type: str) -> Dict[str, Any]:
    fonts = [clean_text(f.get("family")) for f in inventory.get("fonts") or []
             if isinstance(f, dict) and clean_text(f.get("family"))]
    colors = [clean_text(c.get("hex")) for c in inventory.get("colors") or []
              if isinstance(c, dict) and clean_text(c.get("hex"))]
    return {
        "stage": "intake",
        "steps": list(STEPS),
        "active": list(STAGE_STEPS["intake"]),
        "site_types": list(SITE_TYPES),
        "site_type": site_type,
        "found": _found(audit),
        "about": {"questions": ABOUT_QUESTIONS, "anchor_kinds": list(ANCHOR_KINDS)},
        "draft": draft,
        "quiz": _page_quiz(quiz, bank),
        "renderers": as_dict(bank.get("renderers")),
        "sources": [{"id": s["id"], "name": s["name"], "signs_in": bool(s["needs_login"])} for s in sources["sources"]],
        "browse": [{k: b[k] for k in ("id", "name", "url", "what")} for b in sources["browse"]],
        "structure": _structure(inventory, draft),
        "inventory": {"fonts": fonts, "colors": colors[:8]},
        "limits": {"ref_bytes": MAX_REF_BYTES, "refs": MAX_REFS},
    }


# ------------------------------------------------------------------ stages

def _clean_name(name: str, suffixes: Tuple[str, ...]) -> str:
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    clean = re.sub(r"\.{2,}", ".", SAFE_NAME.sub("", base)).lstrip(".-")[-80:].lstrip(".-")
    if not clean:
        clean = "picture"
    if not clean.lower().endswith(suffixes):
        clean += suffixes[0]
    return clean


def _private_terms(body: Dict[str, Any]) -> List[str]:
    terms = [t.strip() for t in body.get("private_terms") or [] if isinstance(t, str) and t.strip()]
    name = clean_text(as_dict(body.get("subject")).get("name"))
    if name and name.casefold() not in (t.casefold() for t in terms):
        terms.append(name)  # the owner's or company's own name never goes into a search
    return terms


def _clean_draft(body: Dict[str, Any], d: Path, quiz: Dict[str, Any]) -> Dict[str, Any]:
    """Keep what the page can restore: known keys, answers to this quiz, pictures that exist, a real step."""
    out = {k: body[k] for k in DRAFT_KEYS if k in body}
    qa = out.get("quiz_answers")
    if isinstance(qa, dict):
        options = {q.get("id"): {o.get("id") for o in q.get("options") or [] if isinstance(o, dict)}
                   for q in quiz["questions"] if isinstance(q, dict)}
        out["quiz_answers"] = {k: v for k, v in qa.items() if k in options and v in options[k]}
    refs = out.get("references")
    if isinstance(refs, list):
        out["references"] = [r for r in refs if isinstance(r, dict)
                             and (r.get("kind") != "image" or saved_picture(d, r.get("file")))]
    step = body.get("step")
    if step in INTAKE_STEPS:
        out["step"] = step
        q = body.get("question")
        if isinstance(q, int) and not isinstance(q, bool) and q >= 1:
            out["question"] = q
    return out


def _count(v: Any) -> int:
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def _half_filled(body: Any) -> List[str]:
    """Rows the owner began and did not finish. The page stops Send on them; nothing typed is dropped in silence."""
    body = as_dict(body)
    unsent = as_dict(body.get("unsent"))
    claim, source = clean_text(unsent.get("proof_claim")), clean_text(unsent.get("proof_source"))
    problems = []
    if claim or source:
        problems.append("proof: a claim and its source were typed but not added" if claim and source
                        else "proof: a claim was typed with no source" if claim else "proof: a source was typed with no claim")
    if clean_text(unsent.get("link")):
        problems.append("references: a link was typed but not added")
    sections = as_dict(body.get("structure")).get("sections")
    for i, s in enumerate(sections if isinstance(sections, list) else []):
        if isinstance(s, dict) and clean_text(s.get("purpose")) and not clean_text(s.get("name")):
            problems.append("structure.sections[%d].name: this section has a description and no name" % i)
    return problems


def _fingerprint(names: List[str]) -> str:
    return hashlib.sha256(json.dumps(names, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


class IntakeStage:
    """Found, About, Taste, References and Structure; writes intake.json and taste.json."""

    name = "intake"
    body_limits = {"/draft": MAX_DRAFT, "/unref": MAX_DRAFT}
    finishes = frozenset({"/submit"})  # the routes that end the run when they succeed

    def __init__(self, d: Path):
        self.d = d
        self.lock = threading.Lock()
        bank = as_dict(read_json(BANK_PATH, required=True))
        self.sources = as_dict(read_json(SOURCES_PATH, required=True))
        audit = as_dict(read_json(d / "audit.json"))
        inventory = as_dict(read_json(d / "inventory.json"))
        draft = as_dict(read_json(d / "intake-draft.json"))
        site_type = next((t for t in (draft.get("site_type"), audit.get("site_type")) if t in SITE_TYPES), "personal")
        self.quiz = _load_quiz(d, bank, site_type)
        # what a draft was answered against, so a later run can tell when the quiz or the site changed
        self.basis = {
            "quiz_seed": self.quiz.get("seed"),
            "quiz_questions": [q.get("id") for q in self.quiz["questions"] if isinstance(q, dict)],
            "sections_fingerprint": _fingerprint([clean_text(n) for n in inventory.get("sections") or [] if clean_text(n)]),
        }
        self.payload = _intake_payload(d, self.quiz, bank, self.sources, audit, inventory, draft, site_type)
        self.refs = d / "refs"
        self.counter = self._highest_saved()
        self.saved: List[str] = []  # the pictures this stepper put in refs/, this run and earlier ones
        self.drafted = draft  # the references to count while nothing is autosaved yet
        self.progress_path = d / PROGRESS_FILE
        self.progress = self._load_progress()
        self.sent = False  # set once the answers are written; no draft is kept after that
        self.revision = 0  # goes up with every save of this run; a page that has not seen the latest may not save
        self.saved_by: Dict[str, Any] = {}  # the page behind the latest save, and that page's own count of its saves
        self.posts: Dict[str, Route] = {"/queries": self.queries, "/ref": self.ref, "/unref": self.unref,
                                        "/submit": self.submit, "/draft": self.draft}

    def _load_progress(self) -> Optional[Dict[str, Any]]:
        """Answers autosaved by an earlier run. A damaged file is set aside rather than blocking the start."""
        try:
            data = read_json(self.progress_path)
        except SetupError as exc:
            print("stepper.py: starting fresh, %s" % exc, file=sys.stderr)
            return None
        if not isinstance(data, dict):
            return None
        saved = data.get("saved_pictures")
        self.saved = [f for f in saved if saved_picture(self.d, f)] if isinstance(saved, list) else []
        progress = _clean_draft(data, self.d, self.quiz)
        resume: Dict[str, Any] = {}
        unseen, on_screen = self._open_questions(data, progress)
        step = progress.get("step")
        past_about = step in INTAKE_STEPS and INTAKE_STEPS.index(step) >= INTAKE_STEPS.index("taste")
        if past_about and (unseen or on_screen):
            # the quiz was drawn again: the first open question comes next, even if the owner had moved past it
            at = min(unseen + on_screen)
            progress["step"] = "taste"
            progress["question"] = at + 1
            if unseen:
                resume["new_questions"] = len(unseen)
                if at not in unseen:
                    resume["from_here"] = False
        structure = progress.get("structure")
        if data.get("sections_fingerprint") != self.basis["sections_fingerprint"] and isinstance(structure, dict):
            # the site was scanned again: its sections replace the old list; the owner's answers stay
            progress["structure"] = dict(structure, sections=[dict(x) for x in self.payload["structure"]["sections"]])
            resume["sections_changed"] = True
        if resume:
            progress["resume"] = resume
        return progress

    def _open_questions(self, data: Dict[str, Any], progress: Dict[str, Any]) -> Tuple[List[int], List[int]]:
        """Positions of the questions still open when the quiz changed since the draft: those the owner never
        saw, and the one that was on screen when they stopped. A question they skipped on purpose stays skipped."""
        old_ids = data.get("quiz_questions")
        if data.get("quiz_seed") == self.basis["quiz_seed"] and old_ids == self.basis["quiz_questions"]:
            return [], []
        shown = [x for x in old_ids if isinstance(x, str)] if isinstance(old_ids, list) else []
        stopped_on = None
        if progress.get("step") == "taste":  # mid-quiz: the questions after this one were never reached
            shown = shown[:progress.get("question", 1)]
            stopped_on = shown[-1] if shown else None
        answered = as_dict(progress.get("quiz_answers"))
        still_open = [(i, q) for i, q in enumerate(self.basis["quiz_questions"]) if q not in answered]
        return [i for i, q in still_open if q not in shown], [i for i, q in still_open if q == stopped_on]

    def data(self) -> Dict[str, Any]:
        """What GET /data returns: the payload with the latest autosaved answers."""
        with self.lock:
            return dict(self.payload, progress=self.progress, revision=self.revision, saved_by=self.saved_by)

    def _refuse_older(self, body: Dict[str, Any]) -> None:
        """409 for a page that has not seen the latest answers. Its own earlier saves do not count against it,
        nor do those of the page it was reloaded from (`after`): they may have crossed on the way."""
        save = as_dict(body.get("save"))

        def seen(who: Dict[str, Any]) -> bool:
            return bool(self.saved_by) and who.get("page") == self.saved_by["page"] and _count(who.get("n")) >= self.saved_by["n"]

        if _count(body.get("revision")) != self.revision and not seen(save) and not seen(as_dict(save.get("after"))):
            raise Reply(409, {"error": "Your answers were changed in another tab. Reload this page to see them.",
                              "revision": self.revision})

    def _highest_saved(self) -> int:
        """Numbering continues after pictures from an earlier run, so nothing is overwritten."""
        if not self.refs.is_dir():
            return 0
        nums = [int(m.group(1)) for p in self.refs.iterdir() for m in [re.match(r"^(\d+)-", p.name)] if m]
        return max(nums, default=0)

    def queries(self, body: Any) -> Answer:
        kinds = {"anchors": list, "private_terms": list, "search_words": list, "quiz_answers": dict, "subject": dict, "round": int}
        if not isinstance(body, dict):
            raise Reply(400, {"error": "send one JSON object"})
        wrong = [k for k, kind in kinds.items() if body.get(k) is not None and not isinstance(body[k], kind)]
        if wrong:
            raise Reply(400, {"error": "wrong type: %s" % ", ".join(wrong)})
        anchors = []
        for a in body.get("anchors") or []:
            if isinstance(a, dict) and clean_text(a.get("text")):
                anchors.append({"text": clean_text(a["text"]),
                                "kind": a.get("kind") if a.get("kind") in ANCHOR_KINDS else "interest",
                                "source": "site" if a.get("source") == "site" else "owner"})
        answers = {k: v for k, v in as_dict(body.get("quiz_answers")).items() if isinstance(k, str) and isinstance(v, str)}
        taste = score(self.quiz, answers)
        rnd = body.get("round")
        rnd = rnd if isinstance(rnd, int) and not isinstance(rnd, bool) and rnd >= 0 else 0
        intake = {"anchors": anchors, "private_terms": _private_terms(body), "search_words": self._box(body, anchors)}
        words, left_out = search_words(intake) if intake["search_words"] else ([], [])
        drawn = draw_queries(intake, taste, self.sources, n=QUERY_COUNT, seed=taste["seed"] + rnd) if words else {"queries": []}
        return 200, {"queries": drawn["queries"], "words": words, "left_out": left_out}

    def _box(self, body: Dict[str, Any], anchors: List[Dict[str, Any]]) -> List[str]:
        """What is in the search words box: the owner's own words once they have edited it, and before that
        the words Claude put in the draft and the short nouns in the owner's answers."""
        mine = body.get("search_words")
        if isinstance(mine, list):
            return [w for w in mine if isinstance(w, str) and w.strip()]
        private = {"private_terms": _private_terms(body)}
        drafted = self.drafted.get("search_words")
        out = search_words({**private, "search_words": drafted})[0] if isinstance(drafted, list) else []
        out += search_words({**private, "anchors": anchors})[0]
        return list({w.casefold(): w for w in reversed(out)}.values())[::-1]

    def _pictures(self) -> int:
        """Pictures in use: every file in refs/ and every one the intake names, each counted once."""
        there = {"refs/" + p.name for p in self.refs.iterdir()
                 if p.is_file() and not p.name.startswith(".")} if self.refs.is_dir() else set()
        refs = (self.progress if self.progress is not None else self.drafted).get("references")
        named = {r["file"] for r in (refs if isinstance(refs, list) else [])
                 if isinstance(r, dict) and r.get("kind") == "image" and isinstance(r.get("file"), str)}
        return len(there | named)

    def ref(self, body: Any) -> Answer:
        body = as_dict(body)
        name, data = body.get("name"), body.get("data_base64")
        if not isinstance(name, str) or not isinstance(data, str):
            raise Reply(400, {"error": "send a name and data_base64"})
        try:
            raw = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            raise Reply(400, {"error": "the picture did not arrive whole; try again"})
        if len(raw) > MAX_REF_BYTES:
            raise Reply(400, {"error": "that picture is larger than 10 MB; send a smaller one"})
        kind = image_kind(raw)
        if kind is None:
            raise Reply(400, {"error": "only pictures are accepted: PNG, JPEG, WebP or GIF"})
        with self.lock:
            if self._pictures() >= MAX_REFS:
                raise Reply(400, {"error": "that is %d pictures already, the most there is room for; remove one first" % MAX_REFS})
            self.refs.mkdir(parents=True, exist_ok=True)
            fname = "%02d-%s" % (self.counter + 1, _clean_name(name, kind[0]))
            target = self.refs / fname
            if target.resolve().parent != self.refs.resolve():
                raise Reply(400, {"error": "bad file name"})
            target.write_bytes(raw)
            self.counter += 1
            self.saved.append("refs/" + fname)
        return 200, {"file": "refs/" + fname}

    def unref(self, body: Any) -> Answer:
        """The owner removed a picture: delete its file, but only one this stepper saved."""
        f = as_dict(body).get("file")
        with self.lock:
            mine = isinstance(f, str) and f in self.saved and saved_picture(self.d, f)
            if mine:
                try:
                    (self.d / f).unlink()
                except OSError as exc:
                    raise Reply(500, {"error": "could not delete that picture: %s" % exc})
                self.saved.remove(f)
                if self.progress is not None:  # its card is gone too: the next autosave says so, this counts until then
                    refs = self.progress.get("references")
                    if isinstance(refs, list):
                        self.progress = dict(self.progress, references=[r for r in refs if r.get("file") != f])
        return 200, {"ok": True, "deleted": mine}

    def draft(self, body: Any) -> Answer:
        if not isinstance(body, dict):
            raise Reply(400, {"error": "send the answers as a JSON object"})
        clean = _clean_draft(body, self.d, self.quiz)
        with self.lock:  # never write a draft after the answers were sent and the file deleted
            if self.sent:
                raise Reply(410, {"error": "the answers were already sent"})
            self._refuse_older(body)
            try:
                write_json(self.progress_path, dict(clean, saved_pictures=self.saved, **self.basis))
            except OSError as exc:
                raise Reply(500, {"error": "could not save the answers so far: %s" % exc})
            self.progress = clean
            self.revision += 1
            save = as_dict(body.get("save"))
            self.saved_by = {"page": save["page"], "n": _count(save.get("n"))} if isinstance(save.get("page"), str) else {}
            return 200, {"ok": True, "revision": self.revision}

    def _ref_problems(self, intake: Dict[str, Any]) -> List[str]:
        problems = []
        for i, r in enumerate(intake.get("references") or []):
            if isinstance(r, dict) and r.get("kind") == "image" and not saved_picture(self.d, r.get("file")):
                problems.append("references[%d].file: %r is not a picture added on this page" % (i, r.get("file")))
        return problems

    def submit(self, body: Any) -> Answer:
        with self.lock:
            self._refuse_older(as_dict(body))
        problems = _half_filled(body) + validate_intake(body)
        if not problems:
            problems = self._ref_problems(body)
        if problems:
            raise Reply(400, {"problems": problems})
        intake = {k: body[k] for k in INTAKE_KEYS if k in body}
        intake["private_terms"] = _private_terms(intake)
        if isinstance(intake.get("search_words"), list):  # what may be searched for, and nothing else
            intake["search_words"] = search_words({**intake, "anchors": []})[0]
        taste = score(self.quiz, as_dict(intake.get("quiz_answers")))
        problems = ["taste: " + p for p in validate_taste(taste)]
        if problems:
            raise Reply(400, {"problems": problems})
        try:
            write_json(self.d / "intake.json", intake)
            write_json(self.d / "taste.json", taste)
        except OSError as exc:
            raise Reply(500, {"error": "could not write the answers: %s" % exc})
        with self.lock:
            self.sent = True
            self.progress = None
            try:
                self.progress_path.unlink()
            except FileNotFoundError:
                pass
            except OSError as exc:  # the answers are written; a stale draft only means a later run offers them again
                print("stepper.py: could not delete %s: %s" % (self.progress_path, exc), file=sys.stderr)
        return 200, {"ok": True, "wrote": ["intake.json", "taste.json"]}


STAGES: Dict[str, Callable[..., Any]] = {"intake": IntakeStage, "boards": BoardsStage}


def _stage(stage: str, d: Path, **options: Any) -> Any:
    if stage not in STAGES:
        raise SetupError("unknown stage %r" % stage)
    if not d.is_dir():
        raise SetupError("no such folder: %s" % d)
    try:
        keep_private(d)
    except OSError as exc:
        raise SetupError("cannot write in %s: %s" % (d, exc))
    return STAGES[stage](d, **options)


def build_payload(stage: str, d: Path, **options: Any) -> Dict[str, Any]:
    """What GET /data returns for a stage. Raises SetupError when the stage cannot start."""
    return _stage(stage, Path(d), **options).data()


# ------------------------------------------------------------------ server

class _App:
    """State shared by the request threads and the waiting main thread."""

    def __init__(self, stage: Any, token: str, port: int):
        self.stage = stage
        self.token = token.encode("ascii")
        self.hosts = {"127.0.0.1:%d" % port, "localhost:%d" % port}
        self.lock = threading.Lock()
        self.done = threading.Event()
        self.result = (EXIT_GONE, "")
        self.finished = False
        self.pages: set = set()
        self.closing_since: Optional[float] = None
        self.started = self.last_seen = time.monotonic()
        html = (PAGE_DIR / "index.html").read_text(encoding="utf-8")
        self.page = html.replace("{{token}}", token).replace("{{stage}}", stage.name).encode("utf-8")

    def allowed(self, host: Optional[str], token: str) -> bool:
        return host in self.hosts and secrets.compare_digest(token.encode("utf-8"), self.token)

    def seen(self, page: str, opened: bool) -> None:
        with self.lock:
            self.last_seen = time.monotonic()
            if opened and page:
                self.pages.add(page)
                self.closing_since = None

    def closed(self, page: str) -> None:
        with self.lock:
            self.pages.discard(page)
            if not self.pages:
                self.closing_since = time.monotonic()

    def finish(self, code: int, why: str) -> None:
        self.result = (code, why)
        self.done.set()

    def wait(self, timeout: float) -> Tuple[int, str]:
        while not self.done.wait(0.1):
            now = time.monotonic()
            with self.lock:
                if self.closing_since is not None and not self.pages and now - self.closing_since >= CLOSE_GRACE:
                    return EXIT_GONE, "the page was closed without sending the answers"
                if now - self.last_seen >= timeout:
                    return EXIT_GONE, "nothing heard from the page for %d seconds" % timeout
                if now - self.started >= MAX_RUN:
                    return EXIT_GONE, "the run reached its limit of 3 hours; the answers so far are saved"
        return self.result


class _Handler(BaseHTTPRequestHandler):
    server_version = "deslop-stepper"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - the base class's name
        pass

    def do_GET(self) -> None:  # noqa: N802
        self._handle("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._handle("POST")

    # -- plumbing

    def _send(self, code: int, body: bytes = b"", ctype: str = "application/json; charset=utf-8",
              extra: Optional[Dict[str, str]] = None) -> None:
        self.send_response(code)
        if code != 204:
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-DNS-Prefetch-Control", "off")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body and code != 204:
            self.wfile.write(body)

    def _json(self, code: int, obj: Dict[str, Any]) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _body(self, limit: int = MAX_BODY) -> bytes:
        length = self.headers.get("Content-Length")
        if length is None:
            raise Reply(411, {"error": "send a Content-Length"})
        try:
            n = int(length)
        except ValueError:
            raise Reply(400, {"error": "bad Content-Length"})
        if n < 0:
            raise Reply(400, {"error": "bad Content-Length"})
        if n > min(limit, MAX_BODY):
            self.close_connection = True
            raise Reply(413, {"error": "that is too large to send"})
        return self.rfile.read(n) if n else b""

    def _handle(self, method: str) -> None:
        app: _App = self.server.app  # type: ignore[attr-defined]
        try:
            parts = urlsplit(self.path)
            query = parse_qs(parts.query)
            if not app.allowed(self.headers.get("Host"), (query.get("t") or [""])[0]):
                raise Reply(403, {"error": "forbidden"})
            if app.finished:
                raise Reply(410, {"error": "the answers were already sent"})
            page = (query.get("p") or [""])[0][:64]
            path = parts.path
            if method == "GET":
                app.seen(page, opened=path == "/data")
                self._get(app, path)
                return
            raw = self._body(getattr(app.stage, "body_limits", {}).get(path, MAX_BODY))
            if path == "/closed":
                app.closed(page)
                self._send(204)
                return
            app.seen(page, opened=path == "/ping")
            if path == "/ping":
                self._send(204)
                return
            route = app.stage.posts.get(path)
            if route is None:
                raise Reply(404, {"error": "not found"})
            try:
                body = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                raise Reply(400, {"error": "send JSON"})
            if path in app.stage.finishes:
                self._finish(app, route, body)
                return
            self._json(*route(body))
        except Reply as r:
            self._json(r.code, r.body)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # a bug must not take the owner's answers down with it
            print("stepper.py: %s %s failed: %s" % (method, self.path.split("?")[0], exc), file=sys.stderr)
            try:
                self._json(500, {"error": "something went wrong: %s" % exc})
            except OSError:
                pass

    def _finish(self, app: _App, route: Route, body: Any) -> None:
        """Run a route that ends the stepper when it succeeds."""
        with app.lock:
            if app.finished:
                raise Reply(410, {"error": "the answers were already sent"})
            app.finished = True  # one at a time; a second click waits and then gets 410
            try:
                code, obj = route(body)
            except BaseException:
                app.finished = False
                raise
        self._json(code, obj)
        app.finish(EXIT_DONE, "answers written")

    def _get(self, app: _App, path: str) -> None:
        if path in ("/", "/index.html"):
            policy = _csp(getattr(app.stage, "outside", {}))
            self._send(200, app.page, "text/html; charset=utf-8", {"Content-Security-Policy": policy})
            return
        if path == "/data":
            self._json(200, app.stage.data())
            return
        if path.startswith("/refs/"):
            found = app.stage.picture(unquote(path[len("/refs/"):])) if hasattr(app.stage, "picture") else None
            if found is None:
                raise Reply(404, {"error": "not found"})
            self._send(200, *found)
            return
        name = unquote(path[1:]) if path.startswith("/") else ""
        target = PAGE_DIR / name
        if (not name or any(c in name for c in "/\\:\0") or name.startswith(".")
                or target.suffix not in STATIC_TYPES or target.resolve().parent != PAGE_DIR.resolve()
                or not target.is_file()):
            raise Reply(404, {"error": "not found"})
        self._send(200, target.read_bytes(), STATIC_TYPES[target.suffix])


class _Server(ThreadingHTTPServer):
    daemon_threads = True


def serve(stage: str, d: Path, port: int = 0, open_browser: bool = True, timeout: int = 1800,
          **options: Any) -> int:
    """Run the stepper until the owner submits (0), or closes the page or goes quiet (3). 2 if it cannot start."""
    try:
        st = _stage(stage, Path(d), **options)
    except SetupError as exc:
        print("stepper.py: %s" % exc, file=sys.stderr)
        return EXIT_USAGE
    try:
        server = _Server(("127.0.0.1", port), _Handler)
    except OSError as exc:
        print("stepper.py: cannot listen on 127.0.0.1:%d: %s" % (port, exc), file=sys.stderr)
        return EXIT_USAGE
    token = secrets.token_urlsafe(24)
    app = _App(st, token, server.server_address[1])
    server.app = app  # type: ignore[attr-defined]
    url = "http://127.0.0.1:%d/?t=%s" % (server.server_address[1], token)
    print("DESLOP_URL " + url, flush=True)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
    thread.start()
    if open_browser:
        try:
            opened = webbrowser.open(url)
        except Exception:
            opened = False
        if not opened:
            print("stepper.py: could not open a browser; open the address above", file=sys.stderr)
    try:
        code, why = app.wait(timeout)
    except KeyboardInterrupt:
        code, why = EXIT_GONE, "stopped"
    finally:
        server.shutdown()
        server.server_close()
    print("stepper.py: %s" % why, file=sys.stderr, flush=True)
    return code


def _write_boards(d: Path, out: Path, round_no: int, **options: Any) -> int:
    """The boards as one file, for an owner who answers in the chat."""
    try:
        st = _stage("boards", d, **options)
        if round_no == 2:
            st.second_set_from_file()
        write_page(st, out)
    except (SetupError, OSError) as exc:
        print("stepper.py: %s" % exc, file=sys.stderr)
        return EXIT_USAGE
    print("wrote %s" % out)
    return EXIT_DONE


def main(argv: Optional[List[str]] = None) -> int:
    forgiving_console()
    ap = argparse.ArgumentParser(prog="stepper.py", description=__doc__.splitlines()[0])
    ap.add_argument("--stage", required=True, choices=tuple(STAGES))
    ap.add_argument("--dir", required=True, help="the .deslop folder")
    ap.add_argument("--port", type=int, default=0, help="0 picks a free port")
    ap.add_argument("--no-browser", action="store_true", help="print the address only")
    ap.add_argument("--timeout", type=int, default=1800, help="seconds without a word from the page before giving up")
    ap.add_argument("--ledger", default=None,
                    help="boards: the file of past picks, read and never written (default %s)" % DEFAULT_LEDGER)
    ap.add_argument("--html", default=None, metavar="PATH",
                    help="boards: write them as one page in the .deslop folder instead of serving them")
    ap.add_argument("--round", type=int, choices=(1, 2), default=1,
                    help="with --html: 2 draws the second set from picks.json first")
    args = ap.parse_args(argv)
    if args.timeout < 1 or not 0 <= args.port <= 65535:
        print("stepper.py: --timeout must be at least 1 and --port between 0 and 65535", file=sys.stderr)
        return EXIT_USAGE
    if args.stage != "boards" and (args.html or args.ledger or args.round != 1) or args.round != 1 and not args.html:
        print("stepper.py: --html and --ledger go with --stage boards, and --round with --html", file=sys.stderr)
        return EXIT_USAGE
    options = {"ledger": Path(args.ledger).expanduser()} if args.ledger else {}
    if args.html:
        return _write_boards(Path(args.dir), Path(args.html), args.round, **options)
    return serve(args.stage, Path(args.dir), port=args.port, open_browser=not args.no_browser, timeout=args.timeout,
                 **options)


if __name__ == "__main__":
    sys.exit(main())
