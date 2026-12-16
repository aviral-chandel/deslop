#!/usr/bin/env python3
"""Taste quiz: draw a short quiz from the question bank, then score the answers
into taste.json (six traits, appetite for motion, liked and disliked motion
kinds, a mode, and the seed).

  taste.py draw --bank PATH --site-type T [--n 7] [--seed N] --out PATH
  taste.py score --quiz PATH --answers PATH --out PATH

--answers is an intake.json; its quiz_answers are read. Exit 0 on success, 2 on
a usage or read error. Python 3.9+, standard library only.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import random
import secrets
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from shapes import MOTION_KINDS, SITE_TYPES, TRAITS, validate_taste
from stage_base import forgiving_console, keep_private

BUSINESS_WORDING = ("business", "product")  # these site types get prompt_business
MOTION_PER_SEVEN = 2       # two motion questions in a quiz of seven
COVER_EACH_TRAIT = 2       # every trait touched by at least two drawn questions
MAX_TRIES = 200            # draw attempts before settling for the best one
DEFAULT_APPETITE = 1       # no motion answer at all: subtle until told otherwise


class ReadError(Exception):
    pass


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


# ------------------------------------------------------------------ draw

def _is_motion(q: Dict[str, Any]) -> bool:
    return q.get("kind") == "motion"


def _touches(q: Dict[str, Any], trait: str) -> bool:
    return any(isinstance(o, dict) and trait in (o.get("scores") or {}) for o in q.get("options") or [])


def _coverage(questions: List[Dict[str, Any]]) -> int:
    """How close a set of questions comes to touching every trait twice; the goal is 2 x 6."""
    return sum(min(COVER_EACH_TRAIT, sum(_touches(q, t) for q in questions)) for t in TRAITS)


def _motion_target(n: int) -> int:
    return int(n * MOTION_PER_SEVEN / 7 + 0.5)


def _attempt(rng: random.Random, always: List[dict], motion: List[dict], still: List[dict], n: int) -> List[dict]:
    chosen = list(always)
    want = _motion_target(n) - sum(_is_motion(q) for q in chosen)
    take = max(0, min(want, len(motion), n - len(chosen)))
    picked_motion = rng.sample(motion, take)
    chosen += picked_motion
    chosen += rng.sample(still, max(0, min(n - len(chosen), len(still))))
    short = n - len(chosen)
    if short > 0:  # the bank ran out of still questions: top up with motion ones
        spare = [q for q in motion if all(q is not p for p in picked_motion)]
        chosen += rng.sample(spare, min(short, len(spare)))
    return chosen


def _prepare(q: Dict[str, Any], business: bool, rng: random.Random) -> Dict[str, Any]:
    out = copy.deepcopy(q)
    alt = out.pop("prompt_business", None)
    if business and isinstance(alt, str) and alt.strip():
        out["prompt"] = alt
    if isinstance(out.get("options"), list):
        rng.shuffle(out["options"])  # position carries no meaning
    return out


def draw_quiz(bank: dict, site_type: str, n: int = 7, seed: Optional[int] = None) -> dict:
    """Draw n questions: every "always" question, two motion questions per seven,
    and still questions at random so that each trait is touched at least twice
    when the bank allows it. Never raises for a rule it cannot meet."""
    if seed is None:
        seed = secrets.randbits(32)
    rng = random.Random(seed)
    questions = [q for q in (bank.get("questions") or []) if isinstance(q, dict)]
    always = [q for q in questions if q.get("always")]
    motion = [q for q in questions if not q.get("always") and _is_motion(q)]
    still = [q for q in questions if not q.get("always") and not _is_motion(q)]

    goal = COVER_EACH_TRAIT * len(TRAITS)
    best: List[dict] = []
    best_cover = -1
    for _ in range(MAX_TRIES):
        picked = _attempt(rng, always, motion, still, n)
        cover = _coverage(picked)
        if cover > best_cover:
            best, best_cover = picked, cover
        if cover >= goal:
            break

    # still questions first, then motion, so the moving demos come together at the end
    ordered = [q for q in best if not _is_motion(q)] + [q for q in best if _is_motion(q)]
    business = site_type in BUSINESS_WORDING
    return {"seed": seed, "questions": [_prepare(q, business, rng) for q in ordered]}


# ----------------------------------------------------------------- score

def mode_for(energy: float, ornament: float, appetite: int) -> str:
    m = energy + ornament + (appetite - 1.5)
    if m <= -1.5:
        return "calm"
    if m >= 2.5:
        return "bold"
    return "balanced"


def _chosen(q: Dict[str, Any], answers: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    pick = answers.get(q.get("id"))
    if not isinstance(pick, str):
        return None
    for o in q.get("options") or []:
        if isinstance(o, dict) and o.get("id") == pick:
            return o
    return None


def _trait(values: List[float]) -> Dict[str, Any]:
    if not values:
        return {"score": 0.0, "confidence": "low"}
    mean = max(-2.0, min(2.0, sum(values) / len(values)))
    disagree = any(v > 0 for v in values) and any(v < 0 for v in values)
    return {"score": round(mean, 2) + 0.0, "confidence": "low" if len(values) < 2 or disagree else "high"}


def _appetite(values: List[float]) -> int:
    if not values:
        return DEFAULT_APPETITE
    return max(0, min(3, int(math.floor(sum(values) / len(values) + 0.5))))


def _add(items: List[str], kind: str) -> None:
    if kind not in items:
        items.append(kind)


def score(quiz: dict, answers: Dict[str, str]) -> dict:
    """Turn answers {question id: option id} into the taste.json shape."""
    answers = answers if isinstance(answers, dict) else {}
    values: Dict[str, List[float]] = {t: [] for t in TRAITS}
    appetite_values: List[float] = []
    liked: List[str] = []
    disliked: List[str] = []
    for q in quiz.get("questions") or []:
        if not isinstance(q, dict):
            continue
        o = _chosen(q, answers)
        if o is None:
            continue
        scores = o.get("scores") if isinstance(o.get("scores"), dict) else {}
        for t in TRAITS:
            if _is_num(scores.get(t)):
                values[t].append(float(scores[t]))
        if _is_num(scores.get("appetite")):
            appetite_values.append(float(scores["appetite"]))
        render = o.get("render") if isinstance(o.get("render"), dict) else {}
        kind = render.get("motion")
        if kind in MOTION_KINDS:
            if not q.get("dislike"):
                _add(liked, kind)
            elif kind != "none":  # "keep them all" switches nothing off
                _add(disliked, kind)
    liked = [k for k in liked if k not in disliked]  # switching a kind off outranks liking it elsewhere
    traits = {t: _trait(values[t]) for t in TRAITS}
    appetite = _appetite(appetite_values)
    seed = quiz.get("seed")
    return {
        "traits": traits,
        "motion": {"appetite": appetite, "liked": liked, "disliked": disliked},
        "mode": mode_for(traits["energy"]["score"], traits["ornament"]["score"], appetite),
        "seed": seed if _is_int(seed) else 0,
    }


def unmatched(quiz: dict, answers: Dict[str, str]) -> List[str]:
    """Problems worth a warning: answers that match no question or option, and unanswered questions."""
    qs = {q.get("id"): q for q in quiz.get("questions") or [] if isinstance(q, dict)}
    notes = []
    for qid, pick in answers.items():
        if qid not in qs:
            notes.append("answer for %r matches no question in the quiz" % (qid,))
        elif _chosen(qs[qid], answers) is None:
            notes.append("answer %r is not an option of %r" % (pick, qid))
    for qid in qs:
        if qid not in answers:
            notes.append("question %r was not answered" % (qid,))
    return notes


# ------------------------------------------------------------------- cli

def _read(path: str, what: str) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ReadError("cannot read %s %s: %s" % (what, path, exc))
    if not isinstance(data, dict):
        raise ReadError("%s %s is not a JSON object" % (what, path))
    return data


def _questions(d: dict, what: str, path: str) -> None:
    if not isinstance(d.get("questions"), list):
        raise ReadError("%s %s has no questions list" % (what, path))


def _write(path: str, data: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    keep_private(p)


def main(argv: Optional[List[str]] = None) -> int:
    forgiving_console()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("draw", help="draw a quiz from the bank")
    d.add_argument("--bank", required=True)
    d.add_argument("--site-type", required=True, choices=SITE_TYPES)
    d.add_argument("--n", type=int, default=7)
    d.add_argument("--seed", type=int)
    d.add_argument("--out", required=True)
    s = sub.add_parser("score", help="score the answers in an intake.json")
    s.add_argument("--quiz", required=True)
    s.add_argument("--answers", required=True, help="an intake.json; its quiz_answers are read")
    s.add_argument("--out", required=True)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        if args.cmd == "draw":
            if args.n < 1:
                print("error: --n must be at least 1", file=sys.stderr)
                return 2
            bank = _read(args.bank, "bank")
            _questions(bank, "bank", args.bank)
            quiz = draw_quiz(bank, args.site_type, n=args.n, seed=args.seed)
            _write(args.out, quiz)
            print("wrote %s: %d questions, seed %d" % (args.out, len(quiz["questions"]), quiz["seed"]))
            return 0
        quiz = _read(args.quiz, "quiz")
        _questions(quiz, "quiz", args.quiz)
        answers = _read(args.answers, "answers").get("quiz_answers", {})
        if not isinstance(answers, dict):
            raise ReadError("quiz_answers in %s is not an object" % args.answers)
        for note in unmatched(quiz, answers):
            print("warning: %s" % note, file=sys.stderr)
        taste = score(quiz, answers)
        problems = validate_taste(taste)
        if problems:
            print("error: scored taste does not match its shape: %s" % "; ".join(problems), file=sys.stderr)
            return 1
        _write(args.out, taste)
        print("wrote %s: mode %s, appetite %d" % (args.out, taste["mode"], taste["motion"]["appetite"]))
        return 0
    except ReadError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: cannot write: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
