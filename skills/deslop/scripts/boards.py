"""The second part of the stepper: three moodboards, the owner's reactions, one direction to confirm.

`stepper.py --stage boards` serves it, and `--html PATH` writes the same boards
as one file for an owner who answers in the chat. The boards are drawn by
draw.py (`draw_cards`) and the direction is put together there too (`compose`);
board_view.py says it in plain words, and this module keeps the owner's
reactions and draws the second set. It never writes the ledger.

Reads intake.json, taste.json and, when they are there, audit.json,
candidates.json, inventory.json and needs-you.md. Writes cards.json,
cards-round-1.json, picks-progress.json (deleted on confirm), picks.json and
direction.json. New boards set an earlier direction.json aside as
direction-previous.json. Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from board_view import ASSETS, FONT_FILE_HOSTS, NAMES, STYLE_HOSTS, BoardView, join_words
from draw import (BUDGET, DEFAULT_LEDGER, KEEP_MOST, NO_SIGNATURE, SET_ASIDE, SwapRefused, carry_over, draw_cards, draw_second_set,
                  keep_problem, looks_in_play, out_of_date, read_ledger, save_cards)
from shapes import MAX_OVERRIDES, validate_cards, validate_direction, validate_picks
from stage_base import STAGE_STEPS, STEPS, Answer, Reply, Route, SetupError, as_dict, read_json, write_json

PAGE_DIR = ASSETS / "stepper"
PROGRESS_FILE = "picks-progress.json"
MAX_BODY = 256 * 1024     # reactions and a note are text only
MAX_NOTES = 20000

DROPPED = "stepper.py: the picks saved for the old boards no longer fit them, so they are dropped"


def _fingerprint(cards: Dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(cards, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


class BoardsStage(BoardView):
    """Moodboards and Direction; writes picks.json and direction.json."""

    name = "boards"
    body_limits = {"/draft": MAX_BODY, "/react": MAX_BODY, "/submit": MAX_BODY}
    finishes = frozenset({"/submit"})
    outside = {"style-src": STYLE_HOSTS, "font-src": FONT_FILE_HOSTS}

    def __init__(self, d: Path, ledger: Optional[Path] = None):
        super().__init__(d)
        self.lock = threading.Lock()
        self.second_order = as_dict(read_json(ASSETS / "second-order.json", required=True))
        self.ledger = read_ledger(Path(DEFAULT_LEDGER).expanduser() if ledger is None else Path(ledger))

        self.boards_changed = False  # something was saved, but for other boards
        self.cards = self._load_cards()
        self.round = 2 if self.cards.get("round", 1) >= 2 else 1
        self.finished_rounds: List[Dict[str, Any]] = []  # the rounds before this one
        self.progress = self._load_progress()
        self.latest: Optional[Dict[str, Any]] = None  # the round the direction below was made from
        self.direction: Optional[Dict[str, Any]] = None
        self.sent = False
        self.posts: Dict[str, Route] = {"/react": self.react, "/submit": self.submit, "/draft": self.draft}

    # -- reading

    def _load_cards(self) -> Dict[str, Any]:
        """The boards already drawn, or new ones when there are none, they do not check out, or the owner has
        since changed what they were drawn for."""
        path = self.d / "cards.json"
        try:
            cards = read_json(path)
        except SetupError as exc:
            cards, problem = None, str(exc)
        else:
            problem = ""
            if cards is not None:
                problem = self._cards_problem(cards) or \
                    out_of_date(cards, self.intake, self.taste, self.pools, self.candidates)
        if cards is not None and not problem:
            return cards
        if problem:
            print("stepper.py: drawing the boards again, %s" % problem, file=sys.stderr)
        try:
            cards = draw_cards(self.intake, self.taste, self.audit, self.pools, self.second_order,
                               candidates=self.candidates, ledger=self.ledger)
            self._save_cards(cards)
            # these belonged to boards that are gone
            old = [f for f in (self.d / n for n in ("cards-round-1.json", PROGRESS_FILE, "picks.json")) if f.is_file()]
            for f in old:
                f.unlink()
            if any(f.name != "cards-round-1.json" for f in old):
                print(DROPPED, file=sys.stderr)
                self.boards_changed = True
        except (OSError, ValueError) as exc:
            raise SetupError("cannot draw the boards: %s" % exc)
        return cards

    def _save_cards(self, cards: Dict[str, Any]) -> None:
        if save_cards(self.d / "cards.json", cards):
            print("stepper.py: " + SET_ASIDE, file=sys.stderr)

    def _cards_problem(self, cards: Any) -> str:
        problems = validate_cards(cards)
        if problems:
            return "cards.json does not check out: " + "; ".join(problems[:3])
        if not cards["cards"] or cards.get("mode") not in BUDGET:
            return "cards.json holds no boards"
        for c in cards["cards"]:
            for ax, oid in c["picks"].items():
                known = self.options.get(oid, {}).get("axis") == ax or (ax, oid) == ("signature", NO_SIGNATURE)
                if not known:
                    return "cards.json names %s, which is not in the pools or candidates.json" % oid
        return ""

    def _load_progress(self) -> Optional[Dict[str, Any]]:
        try:
            data = read_json(self.d / PROGRESS_FILE)
        except SetupError as exc:
            print("stepper.py: starting fresh, %s" % exc, file=sys.stderr)
            return None
        if not isinstance(data, dict):
            return None
        if data.get("cards") != _fingerprint(self.cards):
            self.boards_changed = True
            return None
        rounds = data.get("rounds")
        if isinstance(rounds, list) and not validate_picks({"rounds": rounds}):
            self.finished_rounds = [r for r in rounds if r["round"] < self.round]
        return self._clean(data) if "reactions" in data else None

    # -- what the page gets

    def data(self) -> Dict[str, Any]:
        with self.lock:
            out = {"stage": self.name, "steps": list(STEPS), "active": list(STAGE_STEPS[self.name]),
                   "round": self.round, "sample": self._sample(),
                   "boards": self._boards(), "references": [self._reference(r, "") for r in self.references],
                   "stays": self._stays(), "progress": self.progress,
                   "missing": self._missing(), "gave_way": self._gave_way(self.cards, first_set=True),
                   "why_new": self._why_new(), "intensity": self.cards.get("mode")}
            if self.boards_changed:
                out["boards_changed"] = True
            return out

    # -- the owner's reactions

    def _card(self, board: Any) -> Dict[str, Any]:
        return next((c for c in self.cards["cards"] if c["id"] == board), {})

    def _warned(self, board: str) -> List[str]:
        return [w["axis"] for w in self._card(board).get("warnings") or [] if w["ids"]]

    def _clean(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """What the page can restore: reactions to parts on these boards, answers to their warnings, a note."""
        def kept(given: Any, values: Tuple[str, str], warned_only: bool) -> Dict[str, Dict[str, str]]:
            out = {}
            for c in self.cards["cards"]:
                said = as_dict(as_dict(given).get(c["id"]))
                axes = [ax for ax in c["picks"] if not warned_only or ax in self._warned(c["id"])]
                mine = {ax: said[ax] for ax in axes if said.get(ax) in values}
                if mine:
                    out[c["id"]] = mine
            return out

        favourite = body.get("favourite")
        notes = body.get("notes")
        use = {ax: b for ax, b in as_dict(body.get("use")).items() if ax in as_dict(self._card(b).get("picks"))}
        return {**({"use": use} if use else {}), **({"closest": True} if body.get("closest") is True else {}),
                "favourite": favourite if favourite == "none" or self._card(favourite) else "",
                "reactions": kept(body.get("reactions"), ("like", "dislike"), False),
                "warning_answers": kept(body.get("warning_answers"), ("keep", "leave"), True),
                "notes": notes[:MAX_NOTES] if isinstance(notes, str) else "",
                "step": "direction" if body.get("step") == "direction" else "moodboards"}

    def _save(self, state: Optional[Dict[str, Any]]) -> None:
        data = {"cards": _fingerprint(self.cards), "round": self.round, "rounds": self.finished_rounds, **(state or {})}
        try:
            write_json(self.d / PROGRESS_FILE, data)
        except OSError as exc:
            raise Reply(500, {"error": "could not save the reactions so far: %s" % exc})
        self.progress = state
        self.boards_changed = False

    def draft(self, body: Any) -> Answer:
        if not isinstance(body, dict):
            raise Reply(400, {"error": "send the reactions as a JSON object"})
        with self.lock:
            if self.sent:
                raise Reply(410, {"error": "the direction was already confirmed"})
            self._on_these_boards(body)
            self._save(self._clean(body))
        return 200, {"ok": True}

    def _on_these_boards(self, body: Dict[str, Any]) -> None:
        """A page left open on the first set must not answer for the second."""
        if body.get("round", self.round) != self.round:
            raise Reply(409, {"error": "These boards were replaced by a second set. Reload the page to see it.",
                              "round": self.round})

    def _read_round(self, body: Any) -> Dict[str, Any]:
        """One round of picks from the page, with each warning's answer folded into the reactions."""
        if not isinstance(body, dict):
            raise Reply(400, {"error": "send the picks as a JSON object"})
        self._on_these_boards(body)
        pick = body.get("pick")
        problems = validate_picks({"round": self.round, "pick": pick, "reactions": body.get("reactions") or {},
                                   "notes": body.get("notes") or "", "use": body.get("use") or {}})
        if pick is not None and not self._card(pick):
            problems.append("pick: there is no board %r" % (pick,))
        if problems:
            raise Reply(400, {"error": "Those picks do not match the boards.", "problems": problems})
        said = self._clean(dict(body, favourite=pick))
        reactions, answers = said["reactions"], said["warning_answers"]
        for ax in as_dict(self.cards.get("carried")):  # liked in the first round: it stays liked unless turned down now
            for c in self.cards["cards"]:
                if ax in self._warned(c["id"]):
                    down = reactions.get(c["id"], {}).get(ax) == "dislike"
                    answers.setdefault(c["id"], {}).setdefault(ax, "leave" if down else "keep")
        unanswered = []
        for c in self.cards["cards"]:
            board = c["id"]
            for ax in self._warned(board):
                reaction, answer = reactions.get(board, {}).get(ax), answers.get(board, {}).get(ax)
                if reaction == "dislike" or answer == "leave":
                    reactions.setdefault(board, {})[ax] = "dislike"
                elif answer == "keep":
                    reactions.setdefault(board, {})[ax] = "like"
                elif reaction == "like" or board == pick:  # it could end up on the site without a yes
                    unanswered.append({"board": board, "axis": ax})
        if unanswered:
            first = unanswered[0]
            text = "On board %s, %s carries something from our list. Choose whether to keep it or leave it out."
            raise Reply(400, {"error": text % (first["board"], NAMES[first["axis"]]), "unanswered": unanswered})
        out = {"round": self.round, "pick": pick, "reactions": reactions, "notes": said["notes"]}
        if answers:
            out["warning_answers"] = answers
        out.update({k: said[k] for k in ("use", "closest") if k in said})
        return out

    def react(self, body: Any) -> Answer:
        """One round of picks in; the direction, the second set of boards, or a question for the owner out.

        The second set is drawn once, so it is never drawn by surprise: the answer
        first asks what stays (`ask_keep`), or says what has no replacement and
        offers the closest fit (`needs_new`). Only a round with `keep` draws.
        """
        with self.lock:
            if self.sent:
                raise Reply(410, {"error": "the direction was already confirmed"})
            picks = self._read_round(body)
            other = body.get("other") is True
            if other and self.round == 2:
                raise Reply(409, {"round": 2, "error": "That was the second set, and there is no third. "
                                                       "Write in the notes what is wrong."})
            state = self._clean(dict(body, favourite=picks["pick"] or "none", reactions=picks["reactions"],
                                     warning_answers=picks.get("warning_answers")))
            if self.round == 1 and (other or picks["pick"] is None):
                if body.get("keep") is None:
                    self._save(dict(state, step="moodboards"))
                    return 200, {"ask_keep": self._liked_parts(picks), "most": KEEP_MOST, "looks": looks_in_play(self.cards)}
                self._second_set(dict(picks, keep=self._kept(body["keep"], picks)))
                return 200, {"round": 2, "boards": self._boards(), "missing": self._missing(),
                             "gave_way": self._gave_way(self.cards, first_set=True), "why_new": self._why_new()}
            plan = self._composed(picks)
            if plan["ask_overrides"]:
                self._save(dict(state, step="moodboards"))
                return 200, {"ask_overrides": [self._asked(ax, self._kept_on(ax, picks)) for ax in plan["ask_overrides"]],
                             "keep": MAX_OVERRIDES}
            if plan["redraw_axes"]:
                self._save(dict(state, step="moodboards"))
                return 200, self._needs_new(plan, picks)
            self.latest, self.direction = picks, plan
            self._save(dict(state, step="direction"))
            return 200, self._direction_view(plan, picks)

    def _composed(self, picks: Dict[str, Any]) -> Dict[str, Any]:
        """The direction these picks make, or an answer that says which rule a part they swap in would break."""
        try:
            return self.compose(picks)
        except SwapRefused as e:
            raise Reply(409, {"error": self._cannot_join(e), "swap": e.part})
        except ValueError:
            raise Reply(400, {"error": "Only a part you liked can be used instead. Go back to the boards and like it first."})

    def _liked_parts(self, picks: Dict[str, Any]) -> List[Dict[str, str]]:
        """Every part the owner liked, the favourite's first, for the question what stays. A shared one counts once."""
        seen, out = set(), []
        for c in sorted(self.cards["cards"], key=lambda c: c["id"] != picks["pick"]):
            for ax, oid in c["picks"].items():
                if picks["reactions"].get(c["id"], {}).get(ax) == "like" and oid not in seen:
                    seen.add(oid)
                    out.append({"board": c["id"], "axis": ax})
        return out

    def _kept(self, keep: Any, picks: Dict[str, Any]) -> Dict[str, str]:
        """What the owner ticked to stay on the new boards, or an answer that says why it cannot."""
        problems = validate_picks(dict(picks, keep=keep))
        problem = problems or any(picks["reactions"].get(b, {}).get(ax) != "like" for ax, b in keep.items())
        if problem:
            raise Reply(400, {"error": "Only parts you liked can stay. Go back to the boards and like them first.",
                              "problems": problems})
        looks = [NAMES[ax].lower() for ax in looks_in_play(self.cards)]
        said = {"too_many": "Keep up to three parts. Everything else is drawn again.",
                "same_look": "The %s cannot all stay, or the new boards would look like the first. Untick one." % join_words(looks)
                             if len(looks) > 1 else
                             "The %s is always drawn again, or the new boards would look like the first. Untick it." % "".join(looks),
                }.get(keep_problem(self.cards, keep))
        if not said and sum(ax in self._warned(b) for ax, b in keep.items()) > MAX_OVERRIDES:
            said = "A site can keep at most two things from our list of what makes a site look AI-made. Untick one."
        if said:
            raise Reply(400, {"error": said})
        return dict(keep)

    def _kept_on(self, axis: str, picks: Dict[str, Any]) -> str:
        """The board whose warned part of this axis the owner said yes to, the favourite first."""
        order = sorted(self.cards["cards"], key=lambda c: c["id"] != picks["pick"])
        return next(c["id"] for c in order if axis in self._warned(c["id"])
                    and picks["reactions"].get(c["id"], {}).get(axis) == "like")

    def _asked(self, axis: str, board: str) -> Dict[str, Any]:
        card = self._card(board)
        ids = next(w["ids"] for w in card["warnings"] if w["axis"] == axis)
        part = self.part(axis, card["picks"][axis], ids)
        return {"axis": axis, "name": part["name"], "board": board, "label": part["label"], "warnings": part["warnings"]}

    # -- the second set

    def _second_set(self, picks: Dict[str, Any]) -> None:
        """Three new boards around the parts that stay; the first set is kept beside them."""
        old = self.cards
        plan = carry_over(old, picks, self.pools, self.candidates)
        if not plan["redraw_axes"]:
            raise Reply(400, {"error": "That keeps every part, so there is nothing left to draw again. Untick one."})
        why = {"because": "none"}
        if picks["pick"] is not None:
            missing = self._composed(dict(picks, closest=False))["redraw_axes"]
            why = {"because": "turned_down", "axes": missing, "board": picks["pick"]} if missing else {"because": "asked"}
        new = draw_second_set(old, picks, plan, self.intake, self.taste, self.audit, self.pools, self.second_order,
                              candidates=self.candidates, ledger=self.ledger)
        new["why_new"] = why
        try:
            write_json(self.d / "cards-round-1.json", old)
            self._save_cards(new)
        except OSError as exc:
            raise Reply(500, {"error": "could not save the new boards: %s" % exc})
        first = {k: v for k, v in picks.items() if k not in ("use", "closest")}  # they were about a direction that is gone
        self.cards, self.round, self.finished_rounds = new, 2, [first]
        self.latest = self.direction = None
        self._save(None)

    # -- confirming

    def submit(self, body: Any) -> Answer:
        """The owner confirmed the direction on their page: write the picks of every round, then the direction.

        The page says which direction it shows. One that another tab has since
        replaced is not confirmed in its name.
        """
        body = as_dict(body)
        notes = body.get("notes")
        with self.lock:
            moved_on = "round" in body and body["round"] != self.round
            if not moved_on and (self.direction is None or self.latest is None):
                raise Reply(400, {"error": "There is no direction to confirm yet. Pick a board first.",
                                  "problems": ["no direction yet"]})
            if moved_on or body.get("round") != self.round or body.get("picks") != self.direction["picks"]:
                raise Reply(409, {"error": "This is no longer the latest direction: it was changed in another tab. "
                                           "Reload this page to see the latest one, then confirm it.", "round": self.round})
            if isinstance(notes, str):
                self.latest = dict(self.latest, notes=notes[:MAX_NOTES])
            picks = {"rounds": self.finished_rounds + [self.latest]}
            problems = validate_picks(picks) + validate_direction(self.direction)
            if problems:
                raise Reply(400, {"error": "The direction does not check out.", "problems": problems})
            try:
                write_json(self.d / "picks.json", picks)
                write_json(self.d / "direction.json", dict(self.direction, confirmed=True))
            except OSError as exc:
                raise Reply(500, {"error": "could not write the direction: %s" % exc})
            self.sent = True
            self.progress = None
            try:
                (self.d / PROGRESS_FILE).unlink()
            except FileNotFoundError:
                pass
            except OSError as exc:  # the direction is written; a stale file only means a later run offers it again
                print("stepper.py: could not delete %s: %s" % (self.d / PROGRESS_FILE, exc), file=sys.stderr)
        return 200, {"ok": True, "wrote": ["picks.json", "direction.json"]}

    # -- for the chat

    def second_set_from_file(self) -> None:
        """Draw the second set from the first round in picks.json, as the page does when it is asked to."""
        if self.round == 2:
            raise SetupError("the second set is already drawn (cards.json), and there is no third")
        rounds = as_dict(read_json(self.d / "picks.json")).get("rounds")
        rounds = rounds if isinstance(rounds, list) else []
        first = next((r for r in rounds if isinstance(r, dict) and r.get("round") == 1), None)
        if first is None and self.boards_changed:
            raise SetupError("the boards were drawn again, so nobody has reacted to them yet; write them out without "
                             "--round 2 and ask again")
        if first is None:
            raise SetupError("%s holds no first round; write it before drawing the second set" % (self.d / "picks.json"))
        said = as_dict(first.get("reactions"))
        answers = {b: {ax: "keep" for ax in self._warned(b) if as_dict(said.get(b)).get(ax) == "like"}
                   for b in (c["id"] for c in self.cards["cards"])}  # in the chat, a like on a warned part is the yes
        keep = first.get("keep")
        if keep is None:  # nobody was asked what stays: that is fine as long as all of it can
            keep = {ax: c["id"] for c in sorted(self.cards["cards"], key=lambda c: c["id"] == first.get("pick"))
                    for ax, v in as_dict(said.get(c["id"])).items() if v == "like"}
        try:
            self.react(dict(first, warning_answers=answers, other=True, keep=keep))
        except Reply as r:
            hint = "" if "keep" in first else (" Ask the owner which of the liked parts stay, write them in the round as "
                                               "\"keep\": {\"palette\": \"B\"}, and run this again.")
            raise SetupError((r.body.get("error") or "the picks do not match the boards") + hint)


def write_page(stage: BoardsStage, out: Path) -> None:
    """The boards as one file the owner can open without the stepper. It shows; the answers go in the chat."""
    if out.resolve().parent != stage.d.resolve():
        raise SetupError("write the page inside %s, beside the pictures it shows" % stage.d)
    data = dict(stage.data(), fixed=True, progress=None)
    html = (PAGE_DIR / "index.html").read_text(encoding="utf-8")
    style = "\n".join((PAGE_DIR / n).read_text(encoding="utf-8") for n in ("stepper.css", "boards.css"))
    script = "\n".join((PAGE_DIR / n).read_text(encoding="utf-8") for n in ("samples.js", "page.js", "boards.js"))
    policy = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline' %s; font-src %s; "
              "img-src file: data:; base-uri 'none'; form-action 'none'" % (" ".join(STYLE_HOSTS), " ".join(FONT_FILE_HOSTS)))
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    html = html.replace("{{stage}}", stage.name)
    html = re.sub(r"[ \t]*<link rel=\"stylesheet\"[^>]*>\n", "", html)
    html = re.sub(r"[ \t]*<script src=[^>]*></script>\n", "", html)
    viewport = '<meta name="viewport"'
    html = html.replace(viewport, '<meta http-equiv="Content-Security-Policy" content="%s">\n%s' % (policy, viewport))
    html = html.replace("</head>", "<style>\n%s</style>\n</head>" % style)
    html = html.replace("</body>", '<script type="application/json" id="deslop-data">%s</script>\n'
                                   '<script>\n%s</script>\n</body>' % (text, script))
    try:
        out.write_text(html, encoding="utf-8")
    except OSError as exc:
        raise SetupError("cannot write %s: %s" % (out, exc))
