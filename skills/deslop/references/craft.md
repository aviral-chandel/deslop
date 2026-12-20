# Craft

Step 8 of a full run. The rebuilt site is clean; this step makes it crafted. A script draws one big idea and a few details from the owner's taste quiz, Claude builds them, and a reviewer who did not build them judges the result in place of the owner. The owner is asked nothing: their quiz, their answers and the confirmed direction already say enough.

Inputs, all in `<site>/.deslop/`: `intake.json`, `taste.json`, `direction.json`, `candidates.json` and `moodboard.md` when they exist, and the rebuilt site, which has passed the scan, the comparison and the look check of step 9 once. Outputs: `craft.json`, the crafted site, and `.deslop/before-craft/`, the site as it was before this step.

`<skill>` is this skill's own folder and `<site>` the folder being rebuilt, both as full paths in quotes. A bare `.deslop/` means `<site>/.deslop/`.

## Contents

- The bar
- Step 8 in order
- Reading the draw
- Filling a big idea
- Two first screens, one judge
- The reviewer prompts
- Building the idea and the details
- Build patterns
- Award clichés
- Reworked giveaways
- What Claude writes into craft.json
- Picking up a stopped run
- After the run: "tone it down" and "undo the craft step"

## The bar

Awwwards (awwwards.com, the web design awards) scores a site on four criteria, with these weights (awwwards.com/about-evaluation):

| Criterion | Weight | What it asks |
|---|---|---|
| Design | 40% | composition, scale, type, colour, spacing, the finish of small details |
| Usability | 30% | a visitor finds what they came for at once, reads it easily, on a phone too, without waiting |
| Creativity | 20% | an idea that is new, not a template and not the obvious one for the field |
| Content | 10% | words and pictures that are specific, true and worth reading |

Wow, in this skill, means four things a designer would notice:

1. **One idea carried through.** The site is organised by one idea taken from the owner's world, visible on the first screen, built out fully in one section and threaded lightly through the rest.
2. **Composition and scale.** Deliberate contrasts of size, a grid that is broken on purpose in one or two places, space used as a material.
3. **Motion with intent.** What moves explains something (an order, a change, a relation) and happens once. Nothing moves for decoration.
4. **Details that reward a second look.** Small, finished things: real quotation marks, a focus ring that belongs to the direction, a designed end of page.

It is not a gimmick salad (many effects, no idea), not the award template (see Award clichés), not the cliché of the owner's field (every developer as a terminal, every photographer as a viewfinder), and never anything that costs reading, speed, phones or reduced motion. Usability is 30% of the score: an effect that slows reading loses more than it wins.

## Step 8 in order

1. **8a. Keep the rebuilt site.** In a command of its own, before the first craft edit: `python3 "<skill>/scripts/content_check.py" backup "<site>" --to "<site>/.deslop/before-craft"`. It must exit 0. When it says a complete backup from an older, finished run is already there, give `--to` a new name such as `before-craft-2`, and pass the same folder to `craft.py verify` with `--before`.
2. **8b. Draw.** `python3 "<skill>/scripts/craft.py" draw --dir "<site>/.deslop" --site "<site>" --out "<site>/.deslop/craft.json"`. Exit 2 names the file and field to fix.
3. **8c. Two first screens, one judge.** Build the first screen of the first two big ideas, have them judged, record the pick.
4. **8d. Build.** Carry the chosen idea through the site and build every drawn detail.
5. **8e. Fresh-eyes review, twice.** Score, fix the three weakest spots, score again, record both rounds, set `status` to `"done"`.
6. **8f. What the owner can say afterwards.** Written into the report and the closing message, never asked.

## Reading the draw

`craft.json` as `draw` writes it:

```json
{"version": 1, "status": "drawn", "seed": 123, "mode": "balanced",
 "limits": {"count": 5, "loud_max": 1},
 "concepts": [{"id": "concept.x", "family": "event", "intensity": "medium"}],
 "moves": [{"id": "move.type.x", "area": "type", "intensity": "quiet", "motion": "none", "reworks": []}],
 "spares": [],
 "excluded_recent": [],
 "concept_pick": null, "review": []}
```

- `concepts`: three big ideas, ranked by fit, each from a different family. The first two become the trial first screens; the third is tried only when both trials read as generic.
- `moves`: the details to build, as many as `limits.count` (calm 3, balanced 5, bold 7), `limits.loud_max` of them loud (calm 0, balanced 1, bold 2), and then only when the owner's quiz leans lively or experimental (energy or tradition at 0.5 or more; otherwise `loud_max` is 0), at most two from one area. A retired library entry (it has a `retired` note) is never drawn. The areas are `type`, `layout`, `motion`, `interaction`, `imagery` and `finish`.
- `spares`: two details used only when a drawn one cannot be built for this site.
- `excluded_recent`: what the last five projects got, left out so sites do not repeat each other.

The draw already left out what does not fit: the wrong site type, a need the site does not meet (`photo`, `figure`, `multi`), motion above the owner's appetite or of a kind they switched off, a pair that clashes. So every drawn item is buildable in principle.

Print the full entries of what was drawn with `python3 "<skill>/scripts/craft.py" show --craft "<site>/.deslop/craft.json"`. Do not read `assets/craft.json` whole: it is large, and only the drawn entries matter. Each entry:

- **A concept** has `family` (`printed-format`, `object`, `place`, `process`, `event`, `game`, `collection`, `material`), `label`, `what` (how the archetype organises a site), `intensity`, `traits`, `site_types`, `generic` (the cliché version, which you must not build) and `clear_of`.
- **A move** has `area`, `label`, `what` (what to build), `intensity`, `motion` (one of the eight motion kinds, or `none`), `needs`, `avoid_with`, `generic` (the copy-paste version, which you must not build), `make_it_theirs` (the rule that ties it to this owner), `rules` (usability limits: reduced motion, scripts off, timing, phone), `reworks` (catalogue IDs it may rework) and `clear_of`.

Treat `make_it_theirs`, every line of `rules` and every `clear_of` line as build rules, and check them again in step 9. Never draw again because you dislike the draw, never reorder the concepts, and never build an idea or a detail that was not drawn. `draw` refuses to write over a file that holds a pick or a review; `--again` throws that progress away and is only for when the owner asks for a fresh craft step.

## Filling a big idea

A concept is an archetype, such as "the site as a printed programme". It becomes this owner's idea only when it is filled with their material:

- `anchors`, `proof`, `references` and `brief` in `intake.json`;
- what each reference teaches, in `moodboard.md`;
- the signature in `direction.json`, with its text in `candidates.json`.

How to fill one:

1. Read `what` and `generic`. Know the cliché before you start, so you can steer away from it.
2. Find the anchor or reference that gives the archetype its content. Prefer an interest, place, object, story or craft over a `domain` anchor: a job title is shared by thousands of people. An illustrator who restores old bicycles, given a printed-format concept, gets a workshop manual: each project an entry with what it needed and what was done, set with the manual's exploded drawings in mind. The same concept for a ceramicist who swims in the sea every morning might become a tide table, but only if their real dates and places fill it.
3. Write the idea in one sentence in `.deslop/decision-log.md`: the archetype, the anchor or reference it is made from, and what it organises ("a workshop manual, from their bicycle restoration, organising the work section").
4. **The swap test.** Put another person from the same field in the owner's place. If the idea still works, it is the `generic` version: fill it again from a less common anchor.

Inside the confirmed direction. Fonts, colours, the layout, surface, imagery and motion picks stay exactly as confirmed. The idea changes composition, scale, how pictures are cropped and framed, how sections are introduced and how motion is choreographed. It never brings a new font or colour, never changes a fact, and never changes the owner's sections, their order or what the first screen holds (`intake.structure`). Words change only for the small labels a detail needs, by `copy.md`, and labels say plainly what each section holds (CP-11). The signature stays one idea: the big idea either hosts it or keeps out of its way; the two never compete.

The traps each family falls into:

| Family | The trap | Catalogue |
|---|---|---|
| `printed-format` | numbered section kickers, tiny uppercase mono labels, a cream paper ground | LA-01, TY-02, `second-order:cream-paper-ink` |
| `place` | invented coordinates, map pins and distances | CN-05 |
| `process` | a fake terminal, code editor or dashboard | CO-02 |
| `game` | stat boxes, scores and skill bars nobody can source | CO-05, CO-06 |
| `event` | an intro screen or countdown before the content | CO-09, `second-order:award-loading-counter` |
| `collection` | identical card grids, cards inside cards | LA-04 |
| `object`, `material` | a texture or grain laid over the whole page | MO-04, `second-order:award-grain-overlay` |

Text from the site before the rebuild is not the owner's material: much of it was written by a model, and the rebuild cut what could not be proved. Never bring a cut claim back, struck through or not: it is still on the page (rule 2). Every number, date, time, coordinate or figure label that the format seems to need traces to `intake.proof` or a real artefact (CN-05). A timetable with invented times is decoration posing as data: leave the slot out and the idea still stands.

## Two first screens, one judge

A trial is the **first screen** of the home page, built around one big idea, at 1440 and 390 px wide. Build trial A from the first concept and trial B from the second, each filled as above. Both use the same facts and the confirmed direction; only the idea differs. A short line a concept needs (an exhibition's title, the years it covers) is taken word for word from the owner's answers, never invented. The name keeps the size the direction gave it: the giant-name cliché is a name that is the whole first screen with one line and two buttons under it (LA-02), not a display heading inside a composed screen.

**Be brave in the trials.** A trial is the strongest version of the idea the confirmed direction allows, not a safe one. On the first real run both careful trials were scored 5 and 6 and called generic. Before you shoot a trial, check it against these:

- **The idea reads in one second.** Someone who sees the screen for a moment can say what it is (a poster for a show, a page of a comic, a sample card). If the judge could not name it, it is not there yet.
- **Composed, not arranged.** Decide where the eye lands first, second and third. Use real contrast of scale (the largest element several times the size of the next), one strong diagonal or asymmetry, and empty space held on purpose. No dead gap that reads as missing content, and no picture that is only a box beside the text.
- **The owner's own material carries it.** Their words, their facts, their signature, set so that another person's name would break it (the swap test).
- **It moves when the owner asked for motion.** With a motion appetite of 1 or more, the trial has the first-screen movement the idea implies: inside the confirmed motion pick and the kinds the owner liked, under 900 ms, once, by the build patterns below. A still trial for an owner who asked for motion reads as unfinished. Describe the movement in the "what moves" line.
- **Nothing from the award template or the AI defaults**, however bold it gets.

**A static site.** Copy the home page to `.deslop/craft-trials/a.html` and `b.html`. Put `<base href="../../">` in each head right after `<meta charset>`, so the site's own styles, fonts and pictures load from two folders up. After the site's stylesheet, link the trial's own: `<link rel="stylesheet" href=".deslop/craft-trials/a.css">` (the base makes that path start at the site folder). Change only the first screen. Edit no file of the site itself for a trial.

**A framework project** (React, Vue, Svelte, Next.js, Nuxt, Astro). The first screen needs the site's build to render, so each trial is a temporary route or story beside the home page:

- a component `CraftTrialA` that renders the home page's first screen with the trial's changes, with its styles in `craft-trial-a.css` next to it;
- a route for it: a React Router or Vue Router entry `/craft-trial-a`, a Next.js `app/craft-trial-a/page.tsx`, a Nuxt `pages/craft-trial-a.vue`, an Astro `src/pages/craft-trial-a.astro`; or a story when the project already has Storybook.

Write every file you add or change for a trial into `.deslop/craft-trials/files.txt`, one path per line, and shoot the trials from the running development server. After the pick, take the trial files out again and search the source for `craft-trial`: nothing may be left.

**Screenshots.** Name them `a-1440.png`, `a-390.png`, `b-1440.png`, `b-390.png` in `.deslop/craft-trials/`.

Serve the site in the background (`python3 -m http.server 8123 --bind 127.0.0.1 --directory "<site>"`; in a framework project, its development server), then one line per trial:

`python3 "<skill>/scripts/screens.py" "http://127.0.0.1:8123/.deslop/craft-trials/a.html" --out "<site>/.deslop/craft-trials" --name a --widths 390,1440`

It writes `a-390.png` and `a-1440.png`, the first screen at a real phone width and a laptop width, about 1.5 seconds after the page loads, so an opening of 900 ms or less has finished. Look at each shot: a moving trial caught halfway is shot again. It needs Chrome, Chromium or Edge, and drives it itself: a window-less Chrome given `--window-size=390,844` on its own does not go below 500 px wide on every system, so never take the phone shot that way. Stop the server when done.

- With a browser tool and no Chrome, set the width (1440 by 900, then 390 by 844), open the trial, and take a screenshot of the window.
- With no browser at all, see "With no subagent, or no screenshots" below.

**The judge.** Send the trial prompt below, with the four screenshots, to a reviewer who did not build them: a subagent when the tool allows one. Record the answer in `concept_pick` (see Recording the answers). If the reply says both are generic, build trial C from the third concept, once, and send the same prompt with the stronger of A and B as A and the new trial as B. If both still read as generic, keep the reviewer's pick and say so in `reason` and in the report. There is no fourth trial.

Then carry the winner into the real home page, take out every trial file (framework: everything in `files.txt` and the route entries), and keep `.deslop/craft-trials/` only until the build is done.

## The reviewer prompts

Fill the parts in angle brackets, and send the rest as written. When the answer a part needs is empty (no `structure.visitors`, say), leave out that part with the words around it rather than guessing. Give the reviewer the screenshots and this prompt only: not the build notes, not the concept names, not your own opinion.

### The taste summary

Write it from `taste.json`, in this shape:

```
Taste of the owner, from a short quiz they took. Judge against this, not against your own taste.
- How loud the site may be: <mode> (calm, balanced or bold).
- Six traits, each from -2 to +2, and how sure the quiz is of each (low means a guess: weigh it lightly):
  formality <score> (<high|low>): -2 casual, +2 professional
  energy <score> (<high|low>): -2 calm, +2 lively
  warmth <score> (<high|low>): -2 cool, +2 warm
  density <score> (<high|low>): -2 airy, +2 packed
  ornament <score> (<high|low>): -2 plain, +2 decorated
  tradition <score> (<high|low>): -2 classic, +2 experimental
- Appetite for motion: <appetite> of 3 (0 nothing moves, 1 quiet motion only, 2 up to medium, 3 anything).
- Motion they liked: <liked, in plain words, or none>. Motion they switched off: <disliked, in plain words, or none>.
```

The motion kinds in plain words: `none` stillness; `fade` things fade in; `slide-stagger` items slide in one after another; `spring` things settle with a slight bounce; `scroll-linked` things move as you scroll; `hover-detail` details answer the pointer; `page-transition` one page hands over to the next; `cinematic-intro` an opening sequence.

### Prompt 1: pick a first screen

```
You are judging two versions of the first screen of a website. You did not make either. Be a hard, fair judge: the bar is a site that could win on Awwwards, the web design awards. A tidy page that looks like many others is not good enough.

The site: a <site type> site, for <structure.visitors>. Its goal: <structure.goal>. The one thing a visitor should do: <structure.primary_action>. The first screen must hold: <structure.first_screen>.

<taste summary>

What moves on each version (the screenshots are still): <one line per version: what moves, when, for how long; or "nothing moves">

<only when a picture is a stand-in the owner has not replaced yet: "The photograph is a stand-in until the owner sends their own: judge how it is used, not what it shows.">

Screenshots:
- <path>/a-1440.png and <path>/a-390.png: version A at 1440 px wide (a laptop) and 390 px wide (a phone).
- <path>/b-1440.png and <path>/b-390.png: version B at the same two widths.

Judge each version on the four Awwwards criteria:
- Design (40%): composition, scale, type, colour, spacing, the finish of small details.
- Usability (30%): you can tell at once who this is, what they do and what to click; the text is easy to read; the phone version works.
- Creativity (20%): one clear idea you have not seen on a hundred other sites; not a template and not the obvious idea for this field.
- Content (10%): the words and pictures are specific to this person or business, not filler.
Then judge fit: does it feel like the taste above (how loud, how warm, how much it moves)?

Scores from 1 to 10: 9 to 10 award level, it would stand next to the best sites of the year; 7 to 8 crafted, a designer would see the care and the idea; 5 to 6 tidy but plain, nothing wrong and nothing to remember; under 5 broken or generic.

Generic means: it would work just as well with another person's name on it, or it uses the stock award-site look (a loading counter, a giant name with one line and two buttons under it, letters flying in one by one, a ring following the cursor, film grain, a bouncing "scroll" arrow).

Reply in exactly this format and nothing else:
PICK: <A or B>
BOTH GENERIC: <yes or no>
A: design <n>, usability <n>, creativity <n>, content <n>, fit <n>
B: design <n>, usability <n>, creativity <n>, content <n>, fit <n>
REASON: <at most two sentences, naming what on the screen decided it>
```

### Prompt 2: review the page

Shots of the first screen and of the whole page, each at 1440 and 390 px, in `.deslop/craft-review/round-<n>/`. The reviewer looks closely at two sections: the one built fully around the idea, and the one that holds the primary action (or the next one down when that is the same section). Take the shots with `python3 "<skill>/scripts/screens.py" "<address of the home page>" --out "<site>/.deslop/craft-review/round-<n>" --name page --widths 390,1440 --full`: it writes the first screens (`page-390.png`, `page-1440.png`) and the whole page (`page-390-full.png`, `page-1440-full.png`). Give the reviewer those four, and say in the prompt which two sections to look at and roughly where on the page each starts (a third of the way down, say). A whole-page image is shrunk when it is opened, so add to the prompt, before the reply format, how to cut out a part: on macOS `sips -c <height> <width> --cropOffset <y> 0 <file> --out <new file>`; elsewhere a short Python script, or take extra shots with `--scroll 0.3,0.9` at the sections' places and name those instead.

```
You are reviewing a finished website from screenshots. You did not make it. Be a hard, fair judge: the bar is a site that could win on Awwwards, the web design awards. Do not be kind; the scores are used to decide what to fix.

The site: a <site type> site, for <structure.visitors>. Its goal: <structure.goal>. The one thing a visitor should do: <structure.primary_action>.

<taste summary>

What moves on the page (the screenshots are still): <one line per moving detail: what moves, when, for how long, and what a visitor who asked for reduced motion sees>

<only when a picture is a stand-in the owner has not replaced yet: "The photograph is a stand-in until the owner sends their own: judge how it is used, not what it shows.">

Screenshots, each at 1440 px wide (a laptop) and 390 px wide (a phone):
- <path>/page-1440.png, <path>/page-390.png: the first screen.
- <path>/page-1440-full.png, <path>/page-390-full.png: the whole page. Look closely at the section "<name>" (<where it starts>) and the section "<name>" (<where it starts>).

Score the four Awwwards criteria:
- Design (40%): composition, scale, type, colour, spacing, the finish of small details.
- Usability (30%): a visitor finds what they came for at once, reads it easily, on the phone too, and nothing waits or gets in the way.
- Creativity (20%): one clear idea carried through the page, not seen on a hundred other sites; not a template and not the obvious idea for this field.
- Content (10%): the words and pictures are specific to this person or business, not filler.

Scores from 1 to 10: 9 to 10 award level, it would stand next to the best sites of the year; 7 to 8 crafted, a designer would see the care and the idea; 5 to 6 tidy but plain, nothing wrong and nothing to remember; under 5 broken or generic.

Also look for anything that reads as made by AI by default (a pill above the name, glowing blobs, gradient text, stat boxes, an endless ticker, every section fading up) or as the stock award-site look (a loading counter, a ring following the cursor, magnetic buttons, letters flying in one by one, a giant name in the footer, film grain, a bouncing "scroll" arrow, a local clock).

Reply in exactly this format and nothing else:
DESIGN: <n> | <one line: why>
USABILITY: <n> | <one line: why>
CREATIVITY: <n> | <one line: why>
CONTENT: <n> | <one line: why>
IDEA: <the one idea you see running through the page, in one line, or "none">
WEAKEST:
1. <where on the page> - <what is weak> - <what would lift it>
2. <where on the page> - <what is weak> - <what would lift it>
3. <where on the page> - <what is weak> - <what would lift it>
SLOP: <each part that reads as AI default or award template, with where it is, or "none">
```

### Recording the answers

- **Prompt 1** goes into `concept_pick`: `{"id": "<concept id of the picked trial>", "trials": ["<concept id of A>", "<concept id of B>"], "reason": "<REASON, word for word>"}`. When trial C was built, `trials` lists the three in the order they were built. Copy the whole reply into the decision log.
- **Prompt 2** adds one entry to `review` per round: `{"round": 1, "scores": {"design": 6, "usability": 8, "creativity": 5, "content": 7}, "reasons": {"design": "...", "usability": "...", "creativity": "...", "content": "..."}, "weakest": ["...", "...", "..."]}`. The reasons and the three weakest lines are the reviewer's words. Copy IDEA and SLOP into the decision log.
- A reply out of format is sent back once with "Reply only in the format given." Never fill in a score yourself, and never change one.

### The review, round by round

1. Round 1: shots, prompt 2, record.
2. Fix the three weakest spots, inside the drawn idea and details: composition, scale, crop, spacing, timing and the wording of a label. No new detail, font or colour. A weakness only something undrawn would fix is left, and the report says so.
3. Fix every SLOP item as well: the step adds no slop. When IDEA does not name the chosen idea in other words, the idea does not read yet; make it clearer while fixing.

   The reviewer's "what would lift it" is advice, not an order. Take what it is after, inside the rules: a suggested line the owner never said ("I reply the same day") or a detail that was not drawn (a copy button) is never built; find the fix the drawn idea and details allow. When a SLOP item is a confirmed pick of the owner's (a gradient surface they chose, their signature), the pick stays and only the way it is used changes, away from the cliché (the gradient leaves the full call-to-action card; the signature takes the page's own colours). A drawn detail the reviewer wants gone stays and is fixed by its own `rules`; it is skipped only for a reason the rules accept.
4. Round 2: new shots, and a new reviewer with the same prompt, not told the first scores. Record.
5. Set `status` to `"done"`. The target is 7 or more on each criterion. A criterion still under 7 is flagged in the report with what the reviewer said would lift it. There is no third round: the scores are an honest estimate, not a pass mark.

### With no subagent, or no screenshots

- **No subagent tool:** take the shots first, then answer the prompt yourself looking only at the screenshots, the taste summary and the criteria, before you read your build notes again. The report says the review was Claude's own.
- **No browser that can take a screenshot** (no browser tool, no Chrome, Chromium or Edge): the reviewer gets the trial's or the page's HTML and CSS instead, and every reason starts with "From the code:". The report says the craft step was judged without seeing the page, and that the owner should look at it at 390, 768 and 1440 px. GATE 3 is not passed until someone has.

## Building the idea and the details

**The idea.** Port the winning first screen into the real home page, and fix there what the judge's REASON held against it (a collision, an idea that does not explain itself, a stock arrangement) before anything else. When the judge called the trials generic, the port is where the screen is lifted: hold it to "Be brave in the trials" again. Build one section fully around the idea: the one where it helps a visitor most, usually the work. Carry a light thread through the rest: one or two recurring devices of composition (a margin, a way of cropping, how a section opens), never a label or a pun on every heading.

**Rhythm.** Look at the whole page as one long shot before the review. A page where every section has the same shape (heading on the left, rows on the right, the same size, all the way down) reads as a résumé however good each part is. Within the layout pick, change at least scale and density between neighbours: one section set wide and large (the one built around the idea), one dense and small, one with a single thing in a lot of space. No more than two sections in a row share one arrangement. The owner's sections and their order never change.

**The details,** in the drawn order. For each:

1. Read its `what`, `generic`, `make_it_theirs`, `rules` and `clear_of`.
2. Tie it to something real of the owner's (an anchor, a proof item, a reference, the signature) as `make_it_theirs` says.
3. Build it, clear of its `generic` form, following every line of `rules`.
4. Record `built: true`, `where` (a CSS selector for where it shows), `tied_to` (the anchor, proof or reference it comes from) and `differs_from_generic` (one sentence on how it differs from the copy-paste version).

A detail cannot be built only when the site gives it nothing to work on (a project row preview with no project pictures), or when it would break a lock, a kept element, the confirmed direction or a rule in this file. Then set `built: false` and `skipped` to the reason, and take the first spare that can be built: move it from `spares` into `moves` and build it the same way. Disliking a detail, or the work it takes, is not a reason.

A detail may add what it needs beyond the direction's tokens, such as one larger type step for a word set at extreme scale or one more duration for the opening, named as a token and used only where the detail is. Everything else stays on the direction's tokens.

List every file the craft step adds (a script, a 404 page, a print stylesheet) under "Craft" in the decision log: "undo the craft step" needs that list. When everything is built, delete `.deslop/craft-trials/`.

## Build patterns

Plain CSS and small plain JavaScript; no animation or scroll library. The site works fully with scripts off and with reduced motion on; the craft only adds to a page that is already finished.

**Content first, the `js` class.** Anything that starts hidden so a script can show it is hidden only when scripts run. Set the class with one line at the top of the head, before the stylesheets, so the page never flashes:

```html
<head>
  <script>document.documentElement.classList.add("js")</script>
  <link rel="stylesheet" href="styles.css">
```

Then hide only under `.js`, and only for visitors who accept motion. Nothing on the first screen is hidden this way, so a slow or failed script never leaves the opening blank:

```css
@media (prefers-reduced-motion: no-preference) {
  .js [data-arrive] { opacity: 0; translate: 0 0.75rem; }
  .js [data-arrive].is-in {
    opacity: 1; translate: 0 0;
    transition: opacity 400ms var(--ease-out), translate 400ms var(--ease-out);
    transition-delay: calc(var(--i, 0) * 60ms);
  }
}
```

```js
const arriving = document.querySelectorAll("[data-arrive]");
const moving = matchMedia("(prefers-reduced-motion: no-preference)").matches;
if (moving && "IntersectionObserver" in window) {
  const watch = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add("is-in");
      watch.unobserve(entry.target); // once, never again on the way back up
    }
  }, { rootMargin: "0px 0px -10% 0px" });
  arriving.forEach((el) => watch.observe(el));
} else {
  arriving.forEach((el) => el.classList.add("is-in"));
}
```

One list or group arrives this way, never every section (MO-01).

**All movement inside the reduced-motion wrapper.** Every animation, and every transition that moves, grows or fades something, sits inside `@media (prefers-reduced-motion: no-preference)`. Outside it is the finished, still page. A transition of colour alone may stay outside. `scroll-behavior: smooth` goes inside too, and a script that calls `scrollIntoView({ behavior: "smooth" })` checks the setting first. Nothing repeats forever. The opening of the first screen composes the page in 900 ms at most while the content is already there to read:

```css
.opening h1 .line { display: block; }

@media (prefers-reduced-motion: no-preference) {
  .opening h1 .line { animation: line-rise 700ms var(--ease-out) both; }
  .opening h1 .line + .line { animation-delay: 90ms; }
  @keyframes line-rise { from { translate: 0 0.5em; clip-path: inset(0 0 100% 0); } }
}
```

A script that moves something checks the same setting in the same file:

```js
if (matchMedia("(prefers-reduced-motion: no-preference)").matches) {
  button.animate([{ scale: 0.97 }, { scale: 1 }], { duration: 180, easing: "ease-out" });
}
```

**`@supports` fallbacks.** A newer feature is used only inside `@supports`, so a browser without it shows a finished still page:

```css
@media (prefers-reduced-motion: no-preference) {
  @supports (animation-timeline: view()) {
    .crop-shift img {
      animation: crop-shift linear both;
      animation-timeline: view();
      animation-range: cover 0% cover 100%;
    }
    @keyframes crop-shift { from { object-position: 50% 20%; } to { object-position: 50% 80%; } }
  }
}
```

Scroll-driven animation (CSS `animation-timeline`) follows the visitor's own scrolling, so it never fights the wheel. Page transitions on a site of several pages use cross-document View Transitions (the CSS View Transitions specification), which a browser without them simply skips:

```css
@media (prefers-reduced-motion: no-preference) {
  @view-transition { navigation: auto; }
}
```

`text-wrap: balance` and `hanging-punctuation: first last` need no fallback: a browser that does not know them ignores them.

**Hover only where there is hover.** A preview, a label beside the cursor or a pointer effect lives inside `@media (hover: hover) and (pointer: fine)`. On touch the still version shows in its place. The system cursor is never hidden on `html`, `body` or everything (`cursor: none`); a label sits beside it, over chosen items only.

**Scrolling stays the visitor's.** No smooth-scroll library (Lenis, Locomotive Scroll, Smooth Scrollbar, GSAP ScrollSmoother), no `preventDefault` on `wheel` or `touchmove`, no section pinned while it scrolls sideways. A sideways strip scrolls natively, with `overflow-x: auto` and `scroll-snap-type: x proximity`.

**Phones.** At 390 px nothing runs off the screen. A word set at extreme scale uses `clamp()` and, when it is meant to be cropped at the edge, its section gets `overflow-x: clip` (not `hidden`, which breaks sticky elements inside it). In the browser console, `document.documentElement.scrollWidth <= innerWidth` must be true at every width. Controls are at least 24 by 24 px (WCAG 2.2, success criterion 2.5.8). A closed phone menu is `hidden` or `display: none`, or is named by its button's `aria-controls` with `aria-expanded="false"`; a "Copied" line has `role="status"`. `screens.py --checks` passes text closed that way and counts any other hidden text.

**Small.** The site's own scripts grow by at most 30 KB over `.deslop/before-craft/`. Put the craft's script in one small file loaded with `defer`, or in the site's existing script.

**Framework projects.** The same patterns, placed where the framework expects them:

- The `js` line goes in the HTML the server sends first: `index.html` in a Vite project (React, Vue, Svelte); `src/app.html` in SvelteKit; a `<script is:inline>` in the head of the Astro layout; in Nuxt, `app.head.script` in `nuxt.config` with `innerHTML` set to the same line. In Next.js it goes in the root layout, with `suppressHydrationWarning` on `<html>` because the class differs between server and browser:

```jsx
import Script from "next/script";
// inside <html suppressHydrationWarning> ... in the root layout:
<Script id="js-class" strategy="beforeInteractive">{'document.documentElement.classList.add("js")'}</Script>
```

- In a client-only app (no server rendering) the words wait for the script anyway (FN-04): use the class all the same, so the styles read the same everywhere and nothing stays hidden when a script fails.
- Styles go in the project's global stylesheet or the component's own, inside the same wrapper. A script effect runs in `useEffect` or `onMounted` and checks `prefers-reduced-motion` in the same file.
- Add no animation package (Framer Motion, GSAP, anime.js). One the rebuild left in place stays, and the craft step builds without it. A smooth-scroll package fails step 9 and goes.
- With Tailwind, a moving utility carries `motion-safe:` (`motion-safe:animate-...`, `motion-safe:transition`) or a `motion-reduce:` partner; with Framer Motion left in place, the app sits inside `<MotionConfig reducedMotion="user">`. `verify` reads class strings, `cn()` and `clsx()` calls, CSS modules and Framer Motion props by pattern only, and says so in a `note:` line: classes put together at run time, variants and styles written in scripts are checked only by `screens.py --checks`.

## Award clichés

The stock look of award-site templates, kept in `assets/second-order.json` as motifs. None is ever built, whatever a detail seems to ask for; an option that comes close names the motif in `clear_of` with what keeps it clear.

| Motif id | What it is | What to do instead |
|---|---|---|
| `award-loading-counter` | a counter from 0 to 100 or an intro screen before the site | an opening of 900 ms at most on a page already readable |
| `award-trailing-cursor` | a dot or ring following the mouse | the system cursor; at most a label beside it over chosen items |
| `award-magnetic-buttons` | buttons pulled toward the pointer | a button that answers a press |
| `award-letter-reveals` | every heading revealed letter by letter | one heading, by lines, once |
| `award-scroll-hijack` | smooth scrolling that takes over the wheel | native scrolling; motion may follow it, never lead it |
| `award-giant-footer-name` | the owner's name filling the footer | a designed end of page that closes the idea |
| `award-grain-overlay` | film grain over the whole page | texture on photographs only, and only when drawn |
| `award-pinned-sideways` | a section pinned while it scrolls sideways | a strip the visitor scrolls sideways themselves |
| `award-image-trail` | pictures trailing behind the cursor | one preview on hover, a still picture on touch |
| `award-scroll-cue` | "scroll to explore" with a bouncing arrow | a first screen whose composition leads the eye down |
| `award-local-clock` | the owner's local time in the header | the place, if it matters, in the words where it belongs |

## Reworked giveaways

Some details are built on the idea behind a counted giveaway, made in a form that is this owner's and not the default. The scan with `--craft` then marks that finding `reworked` and does not count it.

| ID | The default | The reworked form |
|---|---|---|
| CO-11 | a bar filling at the top as you scroll | a running head that names the section you are in |
| MO-01 | every section fades up | one heading whose lines rise into place, once |
| CO-03 | an endless ticker of tool names | a line of real names that moves only as you scroll |
| CO-05 | a count-up nobody can source | one sourced number counting once, its final value in the HTML |
| CO-10 | a custom cursor | a label beside the system cursor, over chosen items only |

- Only a detail that was drawn, built (`built: true`) and names the ID in its `reworks` can rework it.
- Two distinct IDs at most. The scan counts a third as usual.
- `differs_from_generic` says concretely how it differs ("names the section from its own heading, no bar").
- The report names each reworked giveaway with that sentence.

These are separate from the owner's own overrides in the decision log: those keep a giveaway, these remake one.

## What Claude writes into craft.json

| When | Field | What |
|---|---|---|
| 8c | `concept_pick` | `id` (one of `concepts`), `trials` (the concept ids built as trials), `reason` (the reviewer's) |
| 8d | each entry of `moves` | `built`; when built, `where`, `tied_to`, `differs_from_generic`; when not, `skipped` |
| 8d | a spare used | moved from `spares` into `moves`, with the same fields |
| 8e | `review` | two rounds, each `round`, `scores`, `reasons`, `weakest` (three) |
| end of 8e | `status` | `"done"` |

A used spare is moved, not copied: an id listed twice fails `verify`. Leave everything else as `draw` wrote it: `seed`, `mode`, `limits`, `concepts`, the order of `moves`, `excluded_recent`. `craft.py verify` and `craft.py commit` name any field that is missing or of the wrong type.

## Picking up a stopped run

- No `craft.json`: start at 8a.
- `concept_pick` is `null`: continue at 8c. Trials already in `.deslop/craft-trials/` can be shot and judged as they are.
- A move without `built`: continue at 8d with that move.
- Fewer than two rounds in `review`: continue at 8e with the next round.
- `status` is `"done"`: step 8 is done; go on at step 9.

## After the run: "tone it down" and "undo the craft step"

Nothing is asked. The report's Craft section and the closing message say what the craft step added, and that the owner can say either phrase in the chat.

**"Tone it down."** Take out the loud details first. If the owner asks again, take out the details that move. The idea stays. For each detail taken out, set `built: false` and `skipped: "owner asked to tone it down"`, then run step 9 again and update the report's Craft section. The ledger line stays as it is.

**"Undo the craft step."** Copy every file listed in the backup's `-files.json` from the folder 8a made (`.deslop/before-craft/`, or the name given with `--to`, such as `before-craft-2`, with `before-craft-2-files.json`) back to the same place in `<site>`, then delete the files the craft step added (the decision log lists them under Craft). Touch nothing in `.deslop/`. Run step 9 again without `--craft` and without `craft.py verify`, and write in the report's Craft section that it was undone at the owner's request.
