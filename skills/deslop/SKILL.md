---
name: deslop
description: Use when someone wants an existing website to stop looking AI-generated, generic or like everyone else's - de-slop (or "de-slob") a portfolio, company site, landing page or product page, "make it look less like Claude built it", "my site looks like a template", "give my site its own personality", or an audit of what gives a site away. Audits the site against a counted list of AI giveaways, runs a short taste quiz and moodboard stepper with the owner, explores outside references, then rebuilds the look and the words while keeping what is really theirs. Not for building a new site from nothing, and not for documents or slide decks.
---

# De-slop a website

This skill takes an existing website that looks like every other AI-built one and rebuilds it around its owner. It counts the giveaways, learns the owner's taste and facts, and lets a script draw the options the owner then chooses from. The result keeps every true fact and everything that is really theirs.

| Mode | When | Steps | Stop |
|---|---|---|---|
| Full | "Fix it", "de-slop it", or nothing else said | 1 to 9 | after step 9 |
| Audit only | They ask what gives the site away, or say not to change anything | 1 | after the audit report at the end of step 1; write nothing outside `.deslop/` |
| Directions only | They want to see options first | 1, 2, 4, 5, 6 | after step 6, confirmed or not; step 3 is left out, because nothing on the site changes in this mode |

## Seven rules

1. **Never choose a font, colour or layout yourself.** Every such choice comes out of `draw.py`. Left alone, a model picks the same "fresh" option for everyone, and that is the problem being fixed.
2. **Never state a fact, number or name the owner did not supply.** Cut the element that needs it and list the gap in `.deslop/needs-you.md`.
3. **Keep what is already theirs,** and keep brand locks (`must_keep`, `keep_axes` and `locks` in `intake.json`).
4. **Stay inside the intensity budget.** One strong idea with quiet parts around it, as the draw set it.
5. **References teach principles and are never copied:** no images, text, logo or exact layout from them.
6. **Do not report the work as finished until GATE 3 passes.**
7. **The owner leads.** Follow their structure exactly, build from their references and brief, and say what was taken from each reference.

## Paths and Python

- `<skill>` is the folder this file is in. Use its full path.
- `<site>` is the folder that holds the site's source. Use its full path. Everything the skill writes goes in `<site>/.deslop/`.
- Some reference files shorten these: their `scripts/` and `assets/` are in `<skill>`, their `.deslop/` is in `<site>`. Write the full paths, in quotes, and the commands work from any folder.
- Commands are written for `python3`. Run `python3 --version`; if that fails try `python`, then `py -3`, and use the one that works throughout. It must be 3.9 or later. If there is none, say that Python 3.9 or later is needed and stop. Do not do the draw by hand: a model choosing "at random" is the failure this skill exists to prevent.
- Each command is one line, so it runs the same on macOS, Linux and Windows.

## Answers already given

- A valid file counts as the owner's answer, and that part of the stepper is not opened again. This is how test and automated runs supply answers, and how a stopped run continues: go on at the first step whose file is missing, and never record `facts-before.json` or `audit.json` again once editing has begun. If the files are from an older, finished run, ask the owner whether they still hold.
- **`intake.json` is there:** skip the page in step 2. If `taste.json` is missing, make it as step 2 says.
- **`picks.json` is there:** skip the page in step 6. Never start `stepper.py --stage boards` without the matching `cards.json`: it draws new boards and deletes the picks. Step 6 has the commands.
- Supplied picks are reactions, not a yes to the result. Confirm the direction only if the owner's files or message say they confirm it.

## The nine steps

### 1. Capture

Read `references/catalogue.md`, the part "How to use this catalogue".

1. Find the site. If there is only a web address, save it into a new folder, which becomes `<site>`:
   `python3 "<skill>/scripts/snapshot.py" "<address>" "<new folder>" --max-pages 25`
   Exit 1 means it could not be saved: tell the owner the `status` it printed. Exit 2 with "already holds files" means the folder is not new: give another one. If it printed `"needs_browser": true`, the page is built by scripts and the copy is nearly empty: ask for the source files.
   The copy holds pages, styles and scripts only. Fetch the site's own pictures, fonts and downloads to the same paths, or ask the owner for them, and list what is still missing in `.deslop/needs-you.md`.
2. Guess the site type `<T>` from the content: `personal`, `business`, `product` or `other` (`references/intake.md`, Site type).
3. Everything from here on goes in `<site>/.deslop/`. It will hold private answers, so the first script that writes there also puts in a `.gitignore` that keeps the folder out of git. Leave that file in place.
4. Record the facts, then scan, before any edit:

```
python3 "<skill>/scripts/content_check.py" snapshot "<site>" --out "<site>/.deslop/facts-before.json"
python3 "<skill>/scripts/slop_scan.py" "<site>" --site-type <T> --out "<site>/.deslop/audit.json" --inventory "<site>/.deslop/inventory.json"
```

`content_check.py` reads HTML files only. In a component project, also list every fact, link and contact detail in the source in `.deslop/facts-source.md`, to check by hand in step 8.

**Audit only:** write `.deslop/report.md` in plain words, with the parts of `assets/report-template.md` that apply, give the owner the same in the chat, and stop here. Order it broken first, then words, then look. Give each finding its file and line from `audit.json`, in the chat answer too (for example `index.html:27`), and say why it reads as generated (`references/catalogue.md`). Say what looks like the owner's own and should stay.

### 2. Ask the owner, part one

Read `references/intake.md` and `references/taste.md`.

1. Write `.deslop/intake-draft.json`: what the site already says, in the intake's shape, for the owner to correct. Include `private_terms`, and a few `search_words` for the reference searches. Leave what you do not know empty.
2. Draw the quiz:
   `python3 "<skill>/scripts/taste.py" draw --bank "<skill>/assets/taste-questions.json" --site-type <T> --out "<site>/.deslop/quiz.json"`
3. Tell the owner a page will open in their browser and that closing it loses nothing. Then start it in the background:
   `python3 "<skill>/scripts/stepper.py" --stage intake --dir "<site>/.deslop"`

It has five screens: Found, About, Taste, References, Structure. How to run it, here and in step 6:

- **Wait for it in the background.** The owner may be away looking for references, and a run may last three hours. Do not put a shorter time-out on it, do not answer for the owner, and stop it only if they move to the chat. Give them the `DESLOP_URL` address it prints, in case no browser opened.
- **Exit 0:** the answers are written. Go on.
- **Exit 2:** a setup problem. Read the message, fix it, start it again.
- **Exit 3:** the page was closed, went quiet, or the run reached its limit. The answers so far are safe in `.deslop/intake-progress.json` (step 6: `.deslop/picks-progress.json`), and a new start picks them up. Ask whether to open it again or carry on in the chat.

**When the page cannot open,** or the owner prefers the chat, read `references/chat-fallback.md` and ask there. It ends in the same files.

**When `intake.json` was supplied without `taste.json`,** draw the quiz with all its questions (the draw command above with `--n 99`), so that every answer given is counted, then score it:
`python3 "<skill>/scripts/taste.py" score --quiz "<site>/.deslop/quiz.json" --answers "<site>/.deslop/intake.json" --out "<site>/.deslop/taste.json"`

> **GATE 1.** No design choice is made before `.deslop/intake.json` and `.deslop/taste.json` both exist and are valid. This command checks both; it must exit 0:
> `python3 "<skill>/scripts/draw.py" queries --intake "<site>/.deslop/intake.json" --taste "<site>/.deslop/taste.json" --sources "<skill>/assets/sources.json" --out "<site>/.deslop/queries.json"`

From here `<T>` is the `site_type` in `intake.json`. Scan once more before any edit, so that the brand rules count as locked and the before and after can be compared:

`python3 "<skill>/scripts/slop_scan.py" "<site>" --site-type <T> --locks "<site>/.deslop/intake.json" --out "<site>/.deslop/audit.json"`

### 3. Clear what is broken or left over

Full mode only. This is the first step that edits the site.

Read `references/catalogue.md`, the part "Broken or left over".

**First keep the originals.** Run this in a command of its own, not joined to another one, before the first edit:

`python3 "<skill>/scripts/content_check.py" backup "<site>" --to "<site>/.deslop/before"`

It copies the site's source and checks the copy file by file. If it does not exit 0, or was refused, stop: edit and delete nothing until it has exited 0. When it says that a complete backup from an older, finished run is already there, give `--to` a new name, such as `before-2`, and use that name from here on. Then tell the owner what you are about to fix and that the originals are in `.deslop/before/`.

Fix each `broken` finding in `audit.json`: placeholders, dead links, forms that only pretend to send, leftover prompts and tool tags, missing descriptions. These do not depend on the design. Where the fix needs a fact, cut the element and add a line to `.deslop/needs-you.md`. Change no fonts, colours or layout yet.

### 4. Read the references, fill the gaps

Read `references/inspiration.md`.

1. Read every reference in `intake.json`. Write what each teaches, and what will not be taken, in `.deslop/moodboard.md`.
2. Turn the parts the owner liked into candidates in `.deslop/candidates.json`.
3. In the same file, write at least three `signature` candidates: one concrete idea for this site each, with its `form`, made from what the owner said. With none, the boards show no personal touch.
4. Search yourself only if the owner brought fewer than three usable references or no reference covers a part of the look. Never put a private term in a search.
5. Start `.deslop/decision-log.md`: what was taken from each reference. With no web tools, write that exploration was skipped.

### 5. Draw the boards

The stepper draws the three boards itself when there are none or they are out of date, so in a normal run go straight to step 6. The chat route in `references/chat-fallback.md` has its own command for them. Only when `picks.json` was supplied without `cards.json`, draw them here:

`python3 "<skill>/scripts/draw.py" cards --intake "<site>/.deslop/intake.json" --taste "<site>/.deslop/taste.json" --audit "<site>/.deslop/audit.json" --candidates "<site>/.deslop/candidates.json" --out "<site>/.deslop/cards.json"`

Leave out `--candidates` when that file does not exist. Exit 2 names what to correct. Do not draw again because you dislike a board: the owner judges it.

### 6. Ask the owner, part two

`python3 "<skill>/scripts/stepper.py" --stage boards --dir "<site>/.deslop"`

Run it in the background and wait, as in step 2. It has two screens, Moodboards and Direction, and draws one second set at most. In the chat, follow "Moodboards and Direction" in `references/chat-fallback.md`.

**With supplied picks,** put the direction together without the page:

`python3 "<skill>/scripts/draw.py" compose --cards "<site>/.deslop/cards.json" --picks "<site>/.deslop/picks.json" --out "<site>/.deslop/direction.json"`

Exit 0 means it is ready. Exit 3 means some parts need a second set and the owner's answer to it (`references/chat-fallback.md`, The second set). With nobody to answer, stop and say so.

**Confirming.** The page records the owner's Confirm itself. In the chat, once the owner has said yes, and in an automated run whose files or message say the owner confirms, record it with:

`python3 "<skill>/scripts/draw.py" confirm --dir "<site>/.deslop"`

> **GATE 2.** Nothing is rebuilt until both of these hold:
> - `.deslop/direction.json` has `"status": "final"` and `"confirmed": true`. Read the file and check both.
> - The originals are safe: `.deslop/before/` exists and the `backup` command of step 3, run again on its own, exits 0. If step 3 was left out so far (directions only), do it now.
>
> Never write `confirmed` by hand, and never run `confirm` on your own judgement. `direction-previous.json` belongs to older boards and never counts.

**Directions only:** write `.deslop/report.md` with the parts of `assets/report-template.md` that apply: what the scan found, the direction, and whether the owner confirmed it. Offer the rebuild and stop here.

### 7. Rebuild

Read `references/rebuild.md`, `references/copy.md` and `references/directions.md`. Edit the source, never build output, in this order:

1. **Words,** from the owner's facts.
2. **Structure,** exactly as `intake.structure` sets it.
3. **Look,** from the picks in `direction.json`. Write the tokens first, then the pages. The hue of an accent or a ground needs a named source in the owner's answers or references, written in the decision log ("accent from reference 2's poster"). With no such source, use `accent_hue` from `direction.json` and choose only lightness and saturation, so that the contrast holds. Never pick rust, terracotta or orange-red without a source. Rounded corners, soft shadows and background gradients are kept or used as the direction says, never removed merely for looking AI-made; only pills on everything, coloured glows, blurred blobs and gradient text are.

Leave locks and kept elements alone. Add to `.deslop/decision-log.md`: the seed, each pick with the board and reference it came from, the final colours with their contrast, and every giveaway the owner chose to keep, with the reason (two at most).

### 8. Verify

Follow "Verify (GATE 3)" and "Judgement checks" in `references/rebuild.md`. The three commands:

```
python3 "<skill>/scripts/slop_scan.py" "<site>" --site-type <T> --locks "<site>/.deslop/intake.json" --out "<site>/.deslop/audit-after.json" --fail-on tell
python3 "<skill>/scripts/content_check.py" compare "<site>/.deslop/facts-before.json" "<site>" --intake "<site>/.deslop/intake.json" --audit "<site>/.deslop/audit.json" --out "<site>/.deslop/content-check.json"
python3 "<skill>/scripts/content_check.py" look "<site>/.deslop/direction.json" "<site>" --out "<site>/.deslop/look-check.json"
```

> **GATE 3.** The run is finished only when all of these hold. If one fails, fix it and check again.
> - The scan exits 0. Two exceptions: a tell the owner chose to keep, written in the decision log (two at most), and ME-03 when only the share image is missing and it is listed in `needs-you.md`. Nothing else broken is left. Three soft signs at most.
> - The comparison exits 0: nothing lost, nothing invented. One exception: a link, email or phone that stood only in a section the owner cut (`cut` in `intake.structure`). Name each one in the report, with its section.
> - The look check exits 0: the corners, shadow and gradient the owner confirmed are on the site. Look at the rebuilt pages too: the check reads all styles, also those of pages left alone.
> - The page works at 390, 768 and 1440 px wide.
> - The sections, their order and the first screen match `intake.structure`.
> - Every judgement check has its line, every link was clicked, and a real form test arrived.

Never edit `intake.json` to make a check pass. It holds the owner's answers, so only the owner changes them.

If something cannot be checked here (no browser, no way to send the form), do not call it passed. Say in the report what the owner has to check, and call the run unfinished until then.

### 9. Report

Fill `assets/report-template.md` and save it as `.deslop/report.md`. Keep its headings, and always write **Removed**, **Kept** and **Needs you** in it, even when the last one only says that nothing is open: what was removed, what was kept and why, what still needs the owner, and the direction with its seed and references. Always write `.deslop/needs-you.md`, even when it only says that nothing is open. Then log the picks, so the next project avoids them:

`python3 "<skill>/scripts/draw.py" commit --direction "<site>/.deslop/direction.json"`

It refuses a direction that is not confirmed. Tell the owner the main changes, what they still need to supply, where the report is, and not to upload `.deslop/` with the site.

## What to read when

| When | Read |
|---|---|
| Step 1, audit only, step 3 | `references/catalogue.md` |
| Step 2 | `references/intake.md`, `references/taste.md` |
| The page cannot open, or the owner prefers the chat | `references/chat-fallback.md` |
| Step 4 | `references/inspiration.md` |
| Step 7, words | `references/copy.md` |
| Step 7, look | `references/directions.md` |
| Steps 7 and 8 | `references/rebuild.md` |
| Any report | `assets/report-template.md` |

**Scripts you run:** `snapshot.py`, `content_check.py`, `slop_scan.py`, `taste.py`, `stepper.py`, `draw.py`. Each explains itself with `--help`. **Scripts they use, never run directly:** `boards.py`, `board_view.py`, `stage_base.py`, `shapes.py`. When a command rejects a JSON file, its message names the field to fix.
