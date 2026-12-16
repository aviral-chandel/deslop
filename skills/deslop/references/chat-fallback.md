# Chat fallback

How to take the owner through the five intake screens (Found, About, Taste, References, Structure) in the chat when the stepper page cannot do it. The answers end up in the same two files the page writes: `.deslop/intake.json` and `.deslop/taste.json`. The last section does the same for the two later screens, Moodboards and Direction.

Paths: `scripts/` and `assets/` are inside this skill's folder; `.deslop/` is inside the site's project.

## When to fall back

| What happened | What to do |
|---|---|
| `stepper.py` exited 3 | The page was closed without sending, nothing was heard from it for `--timeout` seconds, or the run reached its limit of three hours. Nothing is lost: the page autosaves to `.deslop/intake-progress.json` (the boards: `.deslop/picks-progress.json`). Ask the owner whether to open the stepper again (it picks up where they stopped) or carry on here. |
| No browser can be opened | `stepper.py` printed `could not open a browser`, or the machine has no screen. Give the owner the `DESLOP_URL` address once; if they cannot open it either, carry on here. |
| The owner would rather answer in chat | Carry on here. |
| `stepper.py` exited 2 | A setup problem, not a reason to fall back. Read its message, fix it, and start it again. |

Ask in small batches, in the order of the screens, and show what Claude already drafted so the owner can confirm or correct it instead of typing everything.

If `.deslop/intake-progress.json` exists, start from it instead of `intake-draft.json`: it holds the answers given on the page so far, in the intake's shape, plus `step` (where the owner stopped), `question` (the Taste question they were on) and `unsent` (a proof or a link typed but not yet added). Skip what it already answers and pick up at its `step`, with two exceptions the page also makes. If `quiz.json` was drawn again since (its `seed` or question ids differ from the file's `quiz_seed` and `quiz_questions`), ask the questions the owner has not seen before going on, and say why; for an owner who stopped in the middle of the quiz, every question after `question` counts as not seen. If the site was scanned again since, take the section list from the new `inventory.json` instead of the file's `structure.sections`, keep the other Structure answers, and say why.

## 1. Found

Read `.deslop/audit.json`. Say the counts in plain words, the way the page does: "3 things are broken, 7 things make the site look AI-made, and 2 smaller signs are worth a look." Then the five most serious findings, one line each: broken first, then tells, then soft signs, the most frequent first within a tier, and leave out any finding marked `locked`. Name each by its line under `findings` in `assets/plain-words.json`, never by its title or id, with one example from the site.

Then ask whose site it is with the question tool, four options: a person, a business, a product, something else. Say what the scan guessed. The answer is `site_type` (`personal`, `business`, `product`, `other`) and decides which About questions come next.

## 2. About

Ask for the name first (the person's for a personal site, the company's or product's otherwise), then the five questions for the confirmed site type from `intake.md`, word for word. An `other` site gets the personal questions. Where each answer goes:

| Question | Goes to |
|---|---|
| The name | `subject.name` |
| 1 (what you do, or what you sell) | `subject.one_line` |
| 2 (one number or fact, or one customer result) | `proof`, as `{"claim", "source"}` |
| 3 (three things about you, or where the business comes from) | `anchors`, each with a `kind` and `"source": "owner"` |
| 4, personal (what is truly yours) | `must_keep`, and `keep_axes` for any part of the look they name |
| 4, business and product (brand rules) | `locks`: `logo`, `palette.colors` as `#rrggbb`, `type.families`; anything else that must stay goes to `must_keep` |
| 5 (a look you like, one you cannot stand) | two lines at the end of `brief`: `Looks I like: ...` and `Looks I cannot stand: ...` |

- **Proof.** Every claim needs a source before it is recorded. A number with no source is not written down; tell the owner it will not go on the site.
- **Brand rules for personal sites.** Ask once whether they have a logo, fonts or colours that must stay. Most do not.
- **Anchors from the site.** Show the ones in `intake-draft.json` with `"source": "site"` and ask which are not really theirs.
- **Private terms.** Show the drafted `private_terms` (full name, employer, clients, email, phone) and ask what to add. The name is always on the list, because search links must never carry it.

## 3. Taste

Use the quiz in `.deslop/quiz.json`, so the answers score against the same questions. If it is missing, draw it first:

```
python3 scripts/taste.py draw --bank assets/taste-questions.json --site-type <site type> --out .deslop/quiz.json
```

Ask with the question tool: four questions per call, four options per question, in the quiz's order (seven questions make two calls). Use each question's prompt as written. If the site type changed to business or product after the quiz was drawn, use that question's `prompt_business` from `assets/taste-questions.json` where it has one.

- **Options.** Use each option's label as it is. Do not add words that name a trait (professional, casual, minimal and the rest), and do not reorder the options to suggest a right answer.
- **Motion options.** The page shows these moving; here, add one sentence saying what moves. Take it from that kind's line under `renderers.motion` in `assets/taste-questions.json`, for example "A small card that bounces into place and settles".
- **The switch-off question** (marked `"dislike": true`) asks which one they would turn off, not which they like. Say so.

Record the answers as `quiz_answers`: `{"<question id>": "<option id>"}`.

## 4. References

The search links need a valid intake and a taste file first. Write a provisional `.deslop/intake.json` with what you have so far, and `structure.sections` copied from `inventory.json` with `"status": "keep"`. Then:

```
python3 scripts/taste.py score --quiz .deslop/quiz.json --answers .deslop/intake.json --out .deslop/taste.json
python3 scripts/draw.py queries --intake .deslop/intake.json --taste .deslop/taste.json --sources assets/sources.json --out .deslop/queries.json
```

Open with the same line as the page: "Find a few things that look the way you have in mind. Anywhere is fine." Then print the links from `queries.json` grouped by site, using each source's `name` from `assets/sources.json`, as clickable links with the search text as the link text. Say that Pinterest asks them to sign in. Add the galleries under `browse` in the same file as plain links.

Ask the owner to send back links or screenshots, three to eight is plenty and none is fine, each with a line on what they like in it (lettering, colour, layout, lines and boxes, pictures, movement) and any part they do not want.

- A **link** becomes `{"id": "r1", "kind": "link", "url": "https://..."}`.
- A **screenshot** has to be a file under `.deslop/refs/`. If the owner pasted it into the chat and it is not on disk, ask them to save it into that folder or give its path, then copy it there. Name it as the page does: a two-digit counter, a hyphen, and the original name with everything but letters, digits, dots and hyphens removed, for example `refs/03-shotone.png`. PNG, JPEG, WebP or GIF only, at most 10 MB each and twelve in all.
- `likes` and `dislikes` use the part names `type`, `palette` (colour), `layout`, `surface`, `imagery` and `motion`. The owner's line goes in `note`.

Then ask: "In your own words: how should it look, and how should things be presented?" That answer opens `brief`, above the two `Looks I` lines from About. If the owner would rather Claude looked for them, leave `references` empty and move on.

## 5. Structure

Ask the three questions as one batch: What is this site for? What is the one thing a visitor should do? Who visits? They go to `structure.goal`, `structure.primary_action` and `structure.visitors`.

Show the current sections from `inventory.json` as a numbered list in page order. Ask for the order they want, what to cut, what to rename, what to add, and one line on what each section is for. Record every section in the new order:

- kept: `"status": "keep"`; renamed ones also get `"was": "<old name>"`.
- added: `"status": "new"`.
- cut: stays in the list with `"status": "cut"`, so the rebuild knows to remove it.

Last, ask what must be visible without scrolling, for `structure.first_screen`.

## 6. Write and check

Write the final `.deslop/intake.json`, UTF-8 with two-space indentation, in the shape `scripts/shapes.py` checks (see `intake.md`). Copy `pages` from `intake-draft.json`, and if `subject.audience` is empty use the answer to "Who visits?". Then score the taste file again and let `draw.py` check both files:

```
python3 scripts/taste.py score --quiz .deslop/quiz.json --answers .deslop/intake.json --out .deslop/taste.json
python3 scripts/draw.py queries --intake .deslop/intake.json --taste .deslop/taste.json --sources assets/sources.json --out .deslop/queries.json
```

`draw.py` exits 2 and lists the problems when `intake.json` or `taste.json` does not match its shape. Fix them and run both commands again. When both exit 0, delete `.deslop/intake-progress.json` if it is there (the page does this on Send), and the intake is done, exactly as if the owner had pressed Send on the page.

## Moodboards and Direction

The boards are drawn and worded by the same code as the page; only the answers move to the chat. They end up in `.deslop/picks.json` and `.deslop/direction.json`.

### Show the boards

```
python3 scripts/stepper.py --stage boards --dir .deslop --html .deslop/boards.html
```

It draws the three boards (`.deslop/cards.json`, or the ones already there) and writes them as one page. If the owner has since changed what stays, how bold the site may be, how much or what may move, or the site's sections or pages, it draws new ones, drops the picks saved for the old ones and says so; tell the owner. New boards, the second set included, also set an earlier `direction.json` aside as `direction-previous.json`. Never rebuild from that one: the owner has to confirm a direction made from the new boards. Give the owner the file's full path to open; it needs no server, loads only the fonts it shows, and stays inside `.deslop/` because it shows the pictures in `refs/`. Exit 2 is a setup problem: read the message.

If the owner had started on the page, `.deslop/picks-progress.json` holds what they said so far: `favourite`, `reactions`, `warning_answers`, `notes`, and in `rounds` a first round that is already finished. Start from it. If `cards.json` says `"round": 2`, they are on the second set: put that finished round first in `picks.json` and go on from "The second set".

Then describe each board in four lines, with the names the page uses (`assets/plain-words.json` has the options; the parts are called lettering, colour, layout, lines boxes and corners, pictures, movement, and something only you would have):

1. Where it comes from: which references and what was taken from each, "a surprise", or "suggested by us". A board with `"origin": "pool"` is never called theirs.
2. Lettering and colour. Colours from the library are example colours; add the one line that says where the real ones come from.
3. Layout, lines, boxes and corners (say whether the corners are rounded, and whether there is a soft shadow or a gradient), and pictures.
4. Movement, and the idea only this owner would have (leave it out when the board has none), and any warning on the board, in full: "Gradient text is on our list of things that make a site look AI-made."

### Ask

Use the question tool, four questions a call:

- One question for each part on the boards, with more than one answer allowed: "Colour: which of these do you like?", options A, B, C and "None of them".
- "Which board is closest?", options A, B, C and "None of these".
- "Is there any part you would turn down?", in their own words.
- One question for each warning on the favourite or on a part they liked: "Keep it anyway" or "Leave it out". Do not go on without an answer. If more than two are kept, ask which two stay; the others are left out.

Write `.deslop/picks.json`. "Leave it out" is a dislike. A like on a part with a warning means keep it, so write one only after that question is answered. "None of these" is `"pick": null`.

```
{"rounds": [{"round": 1, "pick": "A", "reactions": {"A": {"palette": "dislike"}, "B": {"palette": "like"}}, "notes": "their own words"}]}
```

### Put it together

```
python3 scripts/draw.py compose --cards .deslop/cards.json --picks .deslop/picks.json --out .deslop/direction.json
```

Their favourite is the base, and a liked part wins: what they liked on another board takes the place of a part of the favourite they turned down or said nothing about. `also_liked` in the direction lists the liked parts that are not used; name each one and offer to use it instead. To do so, add `"use": {"palette": "B"}` to the round and run the command again. Exit 2 then means the swap breaks a rule, and the message says which.

Exit 0 means the direction is ready. Exit 3 means a part they turned down has no replacement (`redraw_axes`). Do not draw anything yet. Say which part, and that there are two ways on: the closest fit, or three new boards, which can be drawn once. For the closest fit, add `"closest": true` to the round and run the command again. Skip this command when the owner picked none of the boards, and go to the second set. If the direction lists more than two parts in `ask_overrides`, ask which two stay and write the rest as dislikes first.

### The second set

```
python3 scripts/stepper.py --stage boards --dir .deslop --html .deslop/boards.html --round 2
```

Before you run it, name the parts they liked and ask which stay: three at most, and not fonts, colours and layout together. Write the answer in the round as `"keep": {"palette": "B"}` (`{}` for nothing). The command keeps those, draws everything else again and rewrites `boards.html`. Start by saying why the boards are new (`why_new` in `cards.json`). Show and ask as before, about the new parts only. If `cards.json` has anything in `gave_way`, say it first: which liked part (its name and the board it was on) is not there, and why. With `clashes_with`, it does not work together with the parts named there, which they also liked (`"liked": true`) or which stay, and others are shown instead. Without it, it would have been one strong part more than their taste asks for, and quieter ones are shown instead. There is one second set and no third. Add the answers to `picks.json` as a second entry in `rounds`, with `"round": 2` and one of the three boards as `pick`, then put it together again. The parts they turned down in the first round are in `cards.json` (`refused`), and the command reads them from there.

```
python3 scripts/draw.py compose --cards .deslop/cards.json --picks .deslop/picks.json --out .deslop/direction.json
```

### Show the direction

Say it part by part: what it is, which board it came from and which reference, or the design library. Then be as open as the page is:

- A part in `returned_axes`: "You turned this down, but nothing else fitted. Tell me if you want it changed."
- A part whose `from` is `pool` was on no board. Say it comes from our design library.
- A part in `gave_way`: they liked it, but it does not work together with the parts in its `clashes_with`, or, without that, it would have been one strong part more than their taste asks for. Say which and why, and that they can still ask for it.
- An id in `unplaced` in `cards.json`: say which part of which reference they liked that reached no board.

Then the sections as they set them, and three short lists: what goes (the broken and tell findings in `audit.json`, by title), what stays (`must_keep`, `locks`, `keep_axes` and any warning they chose to keep) and what is still needed from them (`.deslop/needs-you.md` if it is there, and gaps in the intake such as no proof or no main action).

Ask them to confirm, and offer other options once: that is the second set above, if it was not drawn yet. Only on a clear yes, run this; `draw.py commit` refuses a direction without it:

```
python3 scripts/draw.py confirm --dir .deslop
```

Then delete `.deslop/picks-progress.json` if it is there, and the stage is done, exactly as if they had pressed Confirm on the page. Do not write to the ledger here; that comes with the report.
