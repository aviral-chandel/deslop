# deslop

A Claude Code skill for websites that look like every other AI-built site.

You point it at a site you already have. It counts the marks that give the site
away (the same fonts, the same glowing dark page, the same stock phrases), asks you a
short quiz about your taste, shows you a few directions to pick from, and then
rebuilds the look and the words around you. Then it adds the craft a plain
rebuild lacks: one big idea carried through the site and a handful of details,
chosen from your quiz answers and judged by a fresh reviewer, never the
award-site template. Facts and things that are really yours stay as they are. If it needs a fact you have not given it, it cuts the
element and lists the gap for you instead of making something up.

Rounded corners, soft shadows and background gradients are ordinary design tools,
so they are not treated as marks. Only the overdone versions are: pill shapes on
everything, coloured glows, blurred blobs and gradient text.

It is for an existing site. It does not build a new site from nothing, and it
is not for documents or slide decks.

## The three modes

| Mode | Say something like | What happens |
|---|---|---|
| Full | "De-slop my site" | Audit, questions, directions, rebuild, craft |
| Audit only | "What gives my site away? Do not change anything." | A report with file and line for each finding, nothing else touched |
| Directions only | "Show me options first." | Audit, questions and directions, no changes to the site |

## The questions

The skill opens pages in your browser, so you answer by clicking instead of
typing long replies. There are seven screens in all:

1. Found: what the skill already read from your site, for you to correct.
2. About: who the site is for and what must stay.
3. Taste: a quiz of everyday choices (which door plate, which wrapping paper)
   with no right answer. It sets which design options Claude may draw from.
4. References: sites you like, and what you like about them.
5. Structure: the sections of your site and their order.
6. Moodboards: three drawn boards to react to.
7. Direction: the look you confirm before anything is rebuilt.

Plan on about 15 to 20 minutes for these seven screens. Closing the page loses
nothing. Your answers so far are saved and a new start picks them up. If a
browser cannot open, Claude asks the same questions in the chat.

## The craft step

After the rebuild, the skill adds what makes a site memorable, without asking you
anything more. Your quiz answers already say how far to go: a calm result gets
three details, a balanced one five, a bold one seven, and someone who chose
stillness gets nothing that moves.

1. A script draws three big ideas and the details from a library, so you do not
   get the same ideas as the last person.
2. Claude builds the top of your home page with two of the ideas. A fresh
   reviewer picks the stronger.
3. Claude carries that idea through the site and builds the details.
4. The reviewer scores the page on design, ease of use, creativity and content,
   names the three weakest spots, and scores it again after Claude fixes them.

When it is done you can say "tone it down" or "undo the craft step". The site as
it was before this step is kept in `.deslop/before-craft/`.

## Install

You need Claude Code. Pick one of these routes, not several, or the skill shows
up twice.

### One command

In your terminal:

```bash
claude plugin install deslop --marketplace aviral-chandel/deslop
```

Then start a new Claude Code session. Run the skill with `/deslop:deslop`, or just
describe what you want in your own words. If Claude Code does not know
`--marketplace`, run `claude update` first.

### Updating from version 1

```bash
claude plugin marketplace update deslop
claude plugin update deslop@deslop
```

Then start a new Claude Code session.

### Inside a Claude Code session

```text
/plugin marketplace add aviral-chandel/deslop
/plugin install deslop@deslop
```

Then run `/reload-plugins`, or start a new session.

### With another skill installer

The skill sits in `skills/deslop`, where installers for agent skills look first.
Give yours the repo name, `aviral-chandel/deslop`.

### By hand (zip route)

1. On the GitHub page for this repo, choose Code, then Download ZIP, and unzip it.
2. Copy the folder `skills/deslop` into `~/.claude/skills/`, so
   that `~/.claude/skills/deslop/SKILL.md` exists.
3. Start a new Claude Code session. Run it with `/deslop`.

You can also try it for one session without installing it:
`claude --plugin-dir path/to/the/unzipped/folder`.

## What it needs

- Claude Code.
- Python 3.9 or later, on your path as `python3`, `python` or `py`. The skill's scripts use only
  the Python standard library.
- A web browser for the question pages (the chat route works without one).
- Chrome, Chromium or Edge, for the screenshots the craft step's reviewer judges and
  for the phone checks. Without one the review works from the code alone, and you
  are asked to look at the site yourself.

## What it writes, and where

- `.deslop/` inside the site folder: the audit, your answers, the boards, the
  chosen direction, a decision log, a list of facts it still needs from you,
  and a copy of your original files, so you can go back. Do not upload this
  folder with your site: it holds your private answers.
- `~/.claude/deslop/ledger.jsonl` and `~/.claude/deslop/craft-ledger.jsonl`: small
  logs of past draws, so a new run does not hand you the same options again.

Nothing else is written outside the site folder.

## What leaves your computer

- Nothing from the question pages. A small web server on your own computer
  (127.0.0.1) shows them, and only your browser can reach it.
- Font files for the previews. The boards load fonts from Google Fonts and
  Fontshare, so your browser contacts those two services.
- Links you open yourself. When Claude points you at a reference, the page is
  fetched by your browser, not by the skill.
- Web searches Claude makes during a run to find references. The skill tells
  Claude never to put private terms (your name, your clients, your unreleased
  work) in a search.

The scripts send nothing anywhere. If you give a web address instead of a
folder, one of them downloads that site's public pages. What Claude reads from your site
goes to Claude the way any file you work on in Claude Code does.

## Three sentences to start with

- "De-slop my portfolio site in this folder."
- "My landing page looks like a template. What gives it away? Do not change anything yet."
- "Show me three design directions for my company site before you touch the code."

## Limits

- It judges against a fixed, counted list of giveaways. The scan is
  rule-based, so it can miss one and can flag something that is fine. Read the
  report before you trust it.
- Fonts, colours and layouts come from drawn pools, not from open-ended
  invention. The options are varied but not unlimited.
- Claude still writes the new words and code. Read the result, check every
  fact, and keep the copies in `.deslop/` until you are happy.
- It cannot know facts you have not told it. Expect a list of gaps to fill.
- Nothing guarantees that a site stops looking generated. The aim is a site
  that looks like it belongs to you.
- The craft step's reviewer scores are an honest estimate, not a promise of an
  award. On its first real run it raised each score by about one point. It never
  merges or drops your sections, so a site with many sections that repeat the same
  facts stays long: trim those yourself first for the biggest lift.
- It has been checked against four test cases (a personal site, a locked-brand
  business site, a run with your own references and structure, and an audit
  only run). Other kinds of sites have had less testing.
- In our tests the rebuild itself took two to three minutes on small sites of one
  to six pages. Larger sites take longer.

## Licence

MIT. See `LICENSE`. Changes are listed in `CHANGELOG.md`.
