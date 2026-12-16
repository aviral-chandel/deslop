# Taste

The taste quiz runs on the Taste screen of the stepper, or in chat when there is no browser. It never asks "professional or casual?". It asks which door plate, which room, which way a page should arrive: everyday choices with no right answer. `scripts/taste.py` scores the answers on six traits plus an appetite for motion and writes `taste.json`, which `scripts/shapes.py` validates. Taste decides which design options the draw may choose from. It never decides the owner's structure, their locks or the catalogue.

## The six traits

Each trait is scored from -2 to +2.

| Trait | -2 | +2 | Where it moves the draw most |
|---|---|---|---|
| `formality` | casual | professional | type (handwriting to engraved serif), how strictly the layout lines up |
| `energy` | calm | lively | contrast, jumps in scale, colour strength; feeds the mode |
| `warmth` | cool | warm | palette temperature, surfaces and materials, imagery |
| `density` | airy | packed | spacing, how much sits on one screen, layout |
| `ornament` | plain | decorated | surface detail, borders, patterns, decorative type; feeds the mode |
| `tradition` | classic | experimental | classic forms against unusual type and layout |

Every option in the pools, and every quality tag used for search links, carries trait values. The draw scores each one with `fit`: the mean, over the option's traits, of `1 - |option value - owner score| / 4`. It keeps the best-fitting 60 percent of an axis's options (never fewer than four) and weights each by `0.5 + fit`. So no trait picks an option on its own. Each one shifts the odds on every axis where options lean its way.

## Mode

`m = energy + ornament + (appetite - 1.5)`. The mode is `calm` when `m <= -1.5`, `bold` when `m >= 2.5`, and `balanced` otherwise. The mode sets how many loud and medium options a board may hold:

| Mode | Loud | Medium |
|---|---|---|
| calm | 0 | 2 |
| balanced | 1 | 2 |
| bold | 2 | 3 |

Everything else on the board stays quiet.

## Low confidence

A trait is `low` when fewer than two answers touched it, or when the answers pointed both ways. It is `high` otherwise. With seven questions, about half of an owner's traits usually come out low. That is expected, and the quiz does not ask follow-up questions. Instead:

- A low trait counts half as much in `fit`, so it filters less.
- Between them, the three boards include one leaning each way on every low trait, as far as the options allow. The owner settles the trait by reacting to boards they can see. With four or more low traits, or in a calm mode, a trait can be left showing one side only. `cards.json` then lists it under `unspanned`.

## Motion

- **Appetite** is the mean of the chosen `appetite` values, rounded (a half rounds up). With no motion answer at all it is 1.
- **Appetite caps motion on the boards.** 0: no motion (`motion.none` only). 1: quiet motion only. 2: up to medium. 3: loud motion allowed.
- **Liked** holds the motion kinds of the options chosen in motion questions, `none` included when the owner chose stillness.
- **Disliked** holds the kind switched off in a question marked `"dislike": true`. Choosing "None, keep them all" switches nothing off and adds nothing. A kind that is both liked and switched off counts only as disliked.
- A disliked kind is never drawn. Appetite and disliked are the hard limits. Liked is recorded so the boards and Claude can see what the owner chose.

## What taste never overrides

- **Locks and keeps.** Brand fonts, colours and the logo in `locks`, and every axis in `keep_axes`, are out of the draw. Taste does not reach them.
- **The catalogue.** An option on the second-order list or in the most recent ledger entry is not drawn, however well it fits. Taste chooses among what is left.
- **The owner's own words.** Their references and brief outrank the quiz. When they hand over references, two of the three boards are built from them, and taste shapes the remaining axes and the third board. A part they liked in a reference stays even when it carries a counted giveaway. It gets a warning, and at most two such overrides are allowed.

## How a quiz is drawn

- Seven questions. Every question marked `"always": true` is in (today that is `arrival`), and two of the seven are motion questions.
- The rest are still questions drawn at random, so that every trait is touched by at least two of the drawn questions. The draw retries up to 200 times with the same seeded random generator. If the bank cannot meet the rule (a very short quiz, a thin bank), it returns its best attempt rather than failing.
- Still questions come first, motion questions last, so the moving demos sit together.
- The order of the four options is shuffled, so position means nothing.
- `business` and `product` sites get each question's `prompt_business` where it has one.
- The same seed gives the same quiz. The seed is copied into `taste.json`.

## The bank

`assets/taste-questions.json` holds `renderers` and `questions`. A question is:

```json
{"id": "door", "kind": "specimen",
 "prompt": "Your name goes on an office door. Which plate do you pick?",
 "prompt_business": "The company name goes on the front door. Which plate do you pick?",
 "options": [{"id": "engraved", "label": "Wide capital letters, well spaced",
              "render": {"specimen": "serif-caps"},
              "scores": {"formality": 2, "tradition": -1, "ornament": 1}}]}
```

A question has four options. `always` and `dislike` are optional flags, and `prompt_business` is optional. `words_only` on a question or an option shows its label alone; its `render` still says which kind of movement it stands for.

**Renderers** tell the stepper what to draw for an option, in plain HTML and CSS with no images and no network requests. Each option's `render` has one key, the question's `kind`, and one value from that kind's list in `renderers`. Each value comes with a line saying what to draw.

| Kind | What the stepper shows |
|---|---|
| `specimen` | the site's name (the owner's or the company's, from About; a sample word if there is none) set in a style: wide spaced capitals, small lowercase, tall condensed bold, handwriting. A long name goes on to several lines |
| `swatch` | a colour or texture field: parcel brown, black and gold, newsprint, bright confetti |
| `wire` | a small layout of boxes: an overlapping collage, one box in space, one big box, packed columns |
| `words` | no picture, the label alone |
| `motion` | a live demo of one motion kind. With reduced motion set on the system, the demo waits for a Play button. |

The motion renderer values are exactly the eight motion kinds.

A picture shows what its caption says, or the option is `words`. Each picture belongs to one question, so none comes up twice in a quiz.

## Writing a question

`tests/test_bank_lint.py` checks the rules marked (lint).

- Four everyday things with no better answer: a door plate, a room to work in, gift wrap, a notebook page, a shop front, a bag, a poster, a dinner table. Each option must be something a reasonable person would pick.
- No label or prompt contains professional, casual, formal, playful, modern, minimal, corporate, fun, serious or animated, even inside a longer word, so "function" and "informal" are out too (lint).
- Options spread across traits instead of lining up from most to least of one thing. Each option leans on two to four traits, no trait is carried by all four options, and a question reaches at least four traits (lint).
- Trait scores are -2, -1, 1 or 2, never 0 (lint). Motion options carry `appetite` from 0 to 3 and no trait scores. In a dislike question only the "keep them all" option carries appetite.
- Give `prompt_business` whenever the personal prompt would not fit a company.
- Keep the wording plain and short, and name no brands.
- Keep the bank balanced. Each trait should have about as many negative values as positive ones, and no two traits should always move together. Otherwise the quiz cannot tell, for example, a formal owner from a classic one.
- At least 14 questions and at least three motion questions, and every trait reached by at least three questions (lint).

## Running it

```
python3 scripts/taste.py draw --bank assets/taste-questions.json --site-type personal --out .deslop/quiz.json
python3 scripts/taste.py score --quiz .deslop/quiz.json --answers .deslop/intake.json --out .deslop/taste.json
```

`--answers` is the intake file. Its `quiz_answers` map question ids to option ids, for example `{"door": "engraved"}`. `score` warns on stderr about answers that match no question or option, and about unanswered questions. It still writes `taste.json`, and every trait without answers comes out at 0 with low confidence. Exit codes: 0 done, 2 usage or read error, 1 the file could not be written.

**In chat** (no browser): ask the same drawn quiz with the question tool, four options per question, and describe each motion option in one sentence instead of showing it. Write the answers into `quiz_answers` in `intake.json`, then run `score`.
