# Directions: from a drawn direction to a design system

A direction is one option per axis, drawn by `scripts/draw.py` from `assets/pools.json` (and from the owner's reference candidates in `.deslop/candidates.json`), shown on three boards, and confirmed by the owner in `.deslop/direction.json`. This file says what each axis covers, how loud a direction may be, how a personal signature is used, and how the confirmed picks become tokens and pages. The design comes from the picks. Where a pick leaves a choice open, take the plainest choice that serves the owner's content, never a favourite of your own.

## Contents

- The seven axes
- Where the options come from
- Reading an option
- Intensity and the budget per mode
- The signature
- From direction to tokens
- Conventions that always stay
- Before building
- Changing the pools

## The seven axes

| Axis | Covers | Does not cover |
|---|---|---|
| `type` | the heading face, the body face, their weights, the type scale | the words themselves (see `copy.md`) |
| `palette` | where the colours come from, their roles, contrast | how much of the page is coloured beyond what the strategy says |
| `layout` | the page structure: how sections sit, what the first screen holds, one page or several | the owner's sections and their order, which come from the Structure screen and are never changed |
| `surface` | edges, corners, borders, shadows and texture | colour |
| `imagery` | what stands in for pictures: the owner's photographs, diagrams of real work, type only, drawing | icons for interface controls |
| `motion` | what moves, when, for how long, and what happens with reduced motion | anything that loops forever (never allowed, MO-03) |
| `signature` | how one personal anchor appears, if at all | labels, buttons and footers (never punned, CP-11) |

Locked axes (brand fonts, brand colours, the logo in `locks`) and kept axes (`keep_axes`) are not drawn. Their tokens come from the lock or from the current site, and they still meet the contrast and size rules below.

## Where the options come from

The pools exist so the direction is not Claude's own taste. Every option is either taken from public catalogues or seen in real references, and the draw weights it by the owner's taste.

- **Type** pairings are formed by rule from fonts sampled at random from the most-used families of the Google Fonts and Fontshare catalogues, after removing the AI font shortlist (TY-01) and the second-order list (`assets/second-order.json`, what Claude reaches for when the shortlist is banned). Every family was rendered and checked. Licences are OFL, Apache-2.0 or the ITF Free Font Licence (ITF-FFL), all free to use on a website. A pairing's two faces differ in class (serif, sans, display, mono), or are one family at weights at least 300 apart. Display faces are for headings only. A body face has regular, italic and bold.
- **Palette** options are strategies, not colour lists. Each says where the actual colours come from in the owner's world.
- **Layout** options are structures, named for what they do. Some were seen in the reference galleries (index list, long read, ledger, Swiss grid, timeline, gallery wall, case file, shop and booking, specimen sheet). The rest come from print and editorial conventions (the newspaper front page, the printed letter, the sale catalogue, the reference manual, sidenotes, the museum label, the art monograph, the Swiss poster), and `spec.seen_in` says so.
- **Surface**, **imagery** and **motion** options each sit clear of the counted giveaways; where one comes close, its `clear_of` says how.
- Every axis but motion has loud options with a formal, classic side (a carved-capital heading, a Swiss poster grid, a heavy frame, measured drawings), so loud does not always mean casual.

An option taken from one of the owner's references (`cand.r1.type`) has the same shape as a pool option and is read the same way. A font from a reference is used only with an open licence; otherwise propose the nearest open face from the type pool and tell the owner.

## Reading an option

Every option has `id`, `axis`, `label`, `intensity`, `traits` (two or more of the six traits, each -2 to +2), `site_types`, `weight`, `avoid_with` (option ids it must not share a board with) and `spec`. Any `spec` may hold `clear_of`: catalogue IDs, or second-order motif ids, mapped to what keeps this option clear of that giveaway. A second-order motif id is `second-order:` followed by the motif's name: `second-order:cream-paper-ink` (a cream, ivory or beige ground with near-black ink and beige rules) or `second-order:italic-serif-accent` (one italic serif word in a heading). These are looks that generated sites reach for once the usual giveaways are banned (`assets/second-order.json`). Treat each `clear_of` line as a build rule, and check it again at verify.

**type.** `spec.heading` and `spec.body` each give `family`, `source` (`google` or `fontshare`), `license`, `class` and `weight`. The body is always set at 400, with its italic 400 and bold 700 for emphasis. `spec.preview_css` is the provider's stylesheet address with both families and exactly those weights; use it for the boards and as the starting point for the site's font loading. A Fontshare address that loads two families uses indexed keys (`f[0]=`, `f[1]=`), because the service reads only the first of repeated `f[]=` keys. `spec.note` says in one line what the pairing is like.

**palette.** `spec.derive` is the rule for taking the colours from the owner's world: a material, a place, a photograph, an object, something they belong to. `spec.contrast` says how body text reaches 4.5:1. `spec.roles` names the colour roles. `spec.example` is one worked set of colours for the boards only, checked against its own `spec.pairs` (each pair a text colour and the colour behind it). The site's colours come from `derive`, never from `example`. No ground is cream, ivory or beige: when `derive` would give one, it says what happens instead, and for `palette.paper-ink-accent` a cream sheet means another palette is drawn.

**layout.** `spec.what` describes the structure. `spec.fits` says what it can carry: `min_sections` to `max_sections` sections, on `single`, `multi` or `both` page setups. `spec.wire` is the small wireframe the stepper draws: a list of boxes `{"x", "y", "w", "h", "role"}` on a 12-column grid, where `x` and `w` count columns (`x + w` is at most 12) and `y` and `h` count rows of one arbitrary unit from the top. Roles are `nav`, `title`, `text`, `image`, `list`, `row`, `cell`, `rule`, `aside`, `action`, `contact`, `caption` and `footer`. The wire shows the idea of the structure; the real page follows the owner's sections. `spec.seen_in` names the gallery where the structure was seen, or reads `unsourced: ` and the print or editorial convention it comes from.

**surface.** `spec` gives `edges`, `corners`, `radius_px` (the radius scale in pixels), `borders`, `texture`, `shadow` and `gradient`. No set of three boards is all square and flat: unless the owner settled this part, at least one board has corners of 8 px or more, and at least one a soft shadow or a gradient.

A **soft shadow** is neutral (black at low opacity), blurred, and at one height for the whole site; never coloured, never a glow. A **gradient** is a background, a band, a panel or a fade over a picture. It runs between two neighbouring tones of the palette, or between two colours the palette already has. Check the text on it at both ends. It is never inside letters (TY-04), never a blurred blob or a glow (CL-01), and never indigo to violet by default.

These fields are checked in `candidates.json`, because the draw and the stepper read them.

| Field | Type |
|---|---|
| `radius_px` | a list of numbers, 0 or more: `[0, 4]`. One number alone counts as a list of one |
| `shadow` | text that starts with `None`, `Soft` or `Solid`: "Soft: one blurred neutral shadow under cards." May be left out |
| `gradient` | text: "None.", or which two palette colours it runs between, and where. May be left out |
| `wire` | a list of boxes; `x`, `y`, `w` and `h` are numbers, 0 or more, and `role` is text |
| `preview_css` | one `https://` address as text. Only an address of Google Fonts or Fontshare is loaded; for any other, the boards use the address the font names give |

**imagery.** `spec.what` says what fills the picture slots. When the owner has no material for it, the slot is listed under needs-you; nothing is invented or taken from stock.

**motion.** `spec.kind` is one of the eight motion kinds. `spec.what` says what moves, `spec.max_duration_ms` how long it may take (`null` when the movement follows scrolling), and `spec.reduced_motion` what happens when the visitor's system asks for reduced motion. A motion that needs more than one page carries `spec.fits` as `{"pages": "multi"}` (the page transitions do); the draw leaves it out for a one-page site.

## Intensity and the budget per mode

Every option is `quiet`, `medium` or `loud`. The owner's mode (`taste.md`) sets how many medium and loud parts one direction may hold:

| Mode | Loud | Medium | Everything else |
|---|---|---|---|
| calm | 0 | 2 | quiet |
| balanced | 1 | 2 | quiet |
| bold | 2 | 3 | quiet |

- The loud and medium slots go to the axes where the largest share of the scan's rules fired, so the strongest change lands where the old site was weakest. Typography rules count for `type`, colour for `palette`, layout for `layout`, components for `surface`, motion for `motion`. No rule covers `imagery` yet. Chance settles ties. An axis with no option at that level for this owner (a locked font, loud motion for someone who wants little of it, a layout that cannot carry the sections) passes the slot to the next axis. Every slot is used unless no axis can take it. Each slot chooses from at least four options where the pool has them, so a part that fits the owner's taste less well can turn up, though less often than one that fits better.
- A part the owner liked in a reference takes up its slot first. It is placed even when the mode allows no loud part, and the board says so.
- When a board cannot show a side of the owner's taste that the quiz left open (`taste.md`, Low confidence), its loud and medium slots move to other axes. There are never more of them.
- The signature sits outside the budget and counts as quiet.
- A loud part is the one strong idea of the page. The quiet parts are there to let it be seen: do not turn them up while building.
- Composing a direction never exceeds the budget. The favourite is the base, and as many liked parts of the other boards as the rules allow take the place of parts nobody liked. A liked part that is not used is listed in `also_liked`; the owner can ask for it, and is told the reason when a rule stands in the way.
- The second set of boards holds to the same budget (`carry_over` in `draw.py`). The owner says which liked parts stay (`keep`: three at most, never fonts, colours and layout together), and they stay up to the limit: the favourite's first, then those of the other boards in order. An axis whose liked part did not fit is redrawn quiet, and the owner is told which part gave way (`gave_way` in `cards.json` and in the direction). The one exception is a loud part from the owner's own reference, liked on their favourite board: it stays.
- A liked part that clashes with one that stays (`avoid_with`) gives way too, in the second set and in a direction. The owner is told which part it does not go with (`clashes_with` in its `gave_way` entry). Its axis may come back at any intensity the budget leaves room for.

## What rules an option out

Besides the site type, sections and pages, two keys in `pools.json` keep a board from contradicting the owner: `needs: "figure"` (there must be a number among the proof) and `unless_kept` (words such as drawing or photograph; when what must stay or a section names one, the option is not drawn). A layout whose drawing has pictures in it never shares a board with the option without pictures (`avoid_with`).

## The signature

A signature is one personal idea, carried by the structure, in one or two places. It is never a theme punned across headings, buttons and the footer (CP-11). One idea, placed where it helps the reader, does more than ten small jokes.

Claude writes the ideas, at least three, into `candidates.json` in the references step (`inspiration.md`, The personal touch). The draw puts a different one on each board. Each has one form:

| Form | How the anchor appears |
|---|---|
| `structure` | it decides how one part of the site is organised (a work history laid out like a scorecard) |
| `illustration` | once, as a drawing or photograph beside the text it belongs to |
| `data` | as the form of one chart, table or diagram |
| `type` | as one type treatment in one place (the name set like a station sign) |

The pick id is the candidate's (`cand.signature.tram-rows`); build exactly its `spec.text`. With no idea written, or the idea turned down, it is `signature.none` and nothing personal goes into the look. The ledger keeps only the form (`signature.structure`), never the owner's words. Labels still say plainly what each section holds.

## From direction to tokens

Write the tokens once, as CSS custom properties (or the framework's theme file), before touching any page. Name tokens by role (`--color-text`, `--space-3`), never by hue or by mood. Every page then uses only tokens.

**One type scale.**
- Body size 16 to 19 px: about 17 px for a sans body, 18 px for a serif with a small x-height, 16 to 17 px for a mono body.
- Ratio from the type option's intensity: quiet about 1.2, medium about 1.25, loud about 1.333. A loud display heading may take one larger step on the first screen only.
- At most six named steps: small, body, three heading levels and display. Small text is never below 14 px.
- Line height 1.5 to 1.65 for body text, 1.05 to 1.25 for headings. Body lines hold 60 to 75 characters.
- Headings use the heading face at its `spec.heading.weight`, upright. Emphasis in body text uses the body face's real italic and bold; italic never picks out a word in a heading.
- No gradient text (TY-04), no one accent word per headline (TY-03), no small tracked uppercase mono labels (TY-02).

**One spacing scale.** A 4 px base with about seven steps (for example 4, 8, 12, 16, 24, 32, 48, 64, 96, pick seven). The owner's density trait sets the gap between sections: packed about 48 px, middle about 64 px, airy about 96 px. One maximum content width, taken from the layout.

**One radius scale.** The surface option's `radius_px`, at most two values plus 0. Buttons, inputs, tags and panels share it. A fully rounded shape only where the shape means something (CO-07).

**Named colour roles.**
- At least `background`, `text`, `muted` and `focus`, plus the palette's own roles (`surface`, `accent`, `on_accent`, tints, item or block colours) and a `border` or rule colour.
- Take every colour from `spec.derive`: sample it from the owner's photograph, material or reference, then adjust lightness until the contrast holds. Keep the hue; change only lightness and a little saturation.
- The hue of an accent or a ground needs a named source in the owner's answers or references. Write it in the decision log: "accent from reference 2's poster", "ground from the harbour greys they named". With no such source, use `accent_hue` in `direction.json`: a name and a range of degrees on the colour wheel (the H of HSL), drawn by `draw.py` from the seed and never the one the last project got. Stay inside the range and choose only lightness and saturation, so that the contrast holds. It is missing when the palette is locked, kept or from the owner's own reference, because then the source is there.
- Never pick rust, terracotta or orange-red without a source. Left to choose, a model lands there, or on indigo and violet, for everybody.
- Check every text pair with a small script and record the ratios in the decision log. Text, including muted text and link text, reaches 4.5:1 against what sits behind it (Web Content Accessibility Guidelines (WCAG) 2.2, success criterion 1.4.3, level AA); aim for 7:1 for long reading. Large text (24 px, or 18.66 px bold) reaches at least 3:1. Borders that mark controls and the focus indicator reach 3:1 against their neighbours (WCAG 2.2, 1.4.11).
- No exact framework default swatches (CL-02). No near-black page with a neon accent and glow (CL-01). No cream, ivory or beige ground and no beige rules (`second-order:cream-paper-ink`).

**Motion tokens.** One or two durations and one easing, from the motion option's `max_duration_ms`. Wrap all movement in `@media (prefers-reduced-motion: no-preference)` so it is off by default for visitors who asked for less motion. Nothing loops (MO-03), and content never waits for an animation (MO-01).

**Fonts.** Load only the faces and weights in the type option. Use `font-display: swap`, and give each face a fallback stack of the same class.

## Conventions that always stay

Whatever the direction, these stay. They are what visitors expect (catalogue, Conventions that stay):

- **Clear navigation.** A visitor can always see where they are and get to every section. Only the default look of the bar is a giveaway (IN-01), not the bar.
- **Body text of 16 to 19 px.**
- **Visible focus.** Every link and control shows a focus indicator that meets 3:1 and is never hidden behind sticky elements (WCAG 2.2, 2.4.7 and 2.4.11).
- **A contact route that works.** A mail link, or a form that really sends (FN-01).
- **Reduced motion respected.** With reduced motion set, everything appears in its final state at once.
- **Rounded corners, soft shadows and background gradients.** Keep or use them as the confirmed direction says, and never remove them merely for looking AI-made; only pills on everything, coloured glows, blurred blobs and gradient text are giveaways.

A direction that seems to require breaking one of these is misread: keep the convention and let the direction shape how it looks.

## Before building

- Read every picked option from `pools.json` (or `candidates.json`) by id and write the tokens from them.
- Check the picks against each other's `avoid_with`; a pair listed there should never have been composed, so redraw that axis.
- Carry every `clear_of` line into the build and the verify checklist.
- Check the layout's `fits` against the owner's number of sections and pages, and the motion's `fits` against the number of pages.
- Record the direction in the decision log: each pick, which board and which reference it came from, the derived colours with their contrast ratios, and the type scale.

## Changing the pools

The pools are built by a workspace tool from the public catalogues, not from memory, and `tests/test_data_lint.py` checks them. When adding or changing an option:

- A type option uses only families that were sampled and passed the specimen check, from one source, with an open licence and an address that loads both families.
- Traits use the six trait names, at least two per option, values -2 to +2.
- Every `avoid_with` id exists, and every `clear_of` key is a catalogue ID or a second-order motif id.
- Palette examples meet 4.5:1 for every listed pair, use no framework default swatch, and never put the page on a near-black ground or a cream, ivory or beige one (hue 25 to 60 degrees, saturation 10 to 70%, lightness 80 to 96%, or close to `#d9d0bf`). A palette taken from paper, print or a natural material names `second-order:cream-paper-ink` in `clear_of`.
- Type headings never load an italic, and a serif heading names `second-order:italic-serif-accent` in `clear_of`. At most three loud type options use a mono face.
- Every layout has `seen_in`; a layout that fits on one screen names LA-02 in `clear_of`. A page transition carries `fits` `{"pages": "multi"}`.
- Each axis keeps quiet, medium and loud options, and the motion pool keeps `motion.none`. Type, palette, layout, surface and imagery each keep at least two loud options with formality +1 or more, so a formal owner's best loud option fits about as well as a casual owner's.
- When the second-order list grows, any pooled family on it leaves the type pool, and the lint fails until it has.
