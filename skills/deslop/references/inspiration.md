# Inspiration: how references are found, read and used

This is how a working designer briefs an AI. You find references for what you have in mind, hand them over with clear instructions, and let your own taste decide. The skill helps the owner look, then reads what they bring back.

## Who looks

The owner, first. The skill gives them search links (`draw.py queries` writes them to a file), each a few short words: something personal to them (an anchor) and one kind of thing or style, for example `bookbinding timetable`. The owner opens the links in their own browser and browses. Claude searches on its own only to fill gaps (see Filling gaps).

Search text never contains the owner's name, employer, clients, email or phone. Anchors that contain a private term are skipped.

## What the owner hands over

- Three to eight references, as links or screenshots.
- For each one, the parts they like ticked (type, palette, layout, surface, imagery, motion) and a note.
- One paragraph in their own words on how the site should look and how things should be presented. It goes in `brief` in `intake.json`.

## Reading a reference

A screenshot can always be read directly. A link is opened with whatever tool exists; if it cannot be opened (login wall, bot check, script-only page), the owner is asked for a screenshot. Pinterest pins, Savee items and Are.na blocks usually need a screenshot.

For each reference, Claude records this in `.deslop/moodboard.md`:

1. What is notable.
2. The principle it teaches, in one line.
3. What will not be taken from it.
4. Any counted giveaway it carries (a catalogue ID such as `TY-04`).

## Candidates

What is taken from a reference becomes a draw candidate. `.deslop/candidates.json` is a list of them. This is a type candidate from the owner's reference `r1`, whose headings use gradient text:

```json
{"axis": "type", "id": "cand.r1.type", "label": "Spectral over Public Sans, from the museum site",
 "intensity": "quiet", "traits": {"formality": 1, "tradition": -1},
 "spec": {"heading": {"family": "Spectral", "source": "google", "license": "OFL", "class": "serif", "weight": 700},
          "body": {"family": "Public Sans", "source": "google", "license": "OFL", "class": "sans", "weight": 400},
          "note": "A bookish serif over a plain sans."},
 "origin": "owner", "refs": ["r1"], "carries": ["TY-04"]}
```

| Field | Holds |
|---|---|
| `id` | starts with `cand.` and is used once; from an owner's reference it is `cand.<reference id>.<axis>` |
| `axis`, `intensity`, `traits`, `spec` | as for a pool option (`directions.md`, Reading an option); traits run from -2 to 2 |
| `origin` | `owner` for what the owner liked, `claude` for what Claude found itself |
| `refs` | a list of reference ids; an owner's candidate needs at least one |
| `carries` | a list of the giveaways it brings, empty when there are none |
| `weight`, `avoid_with`, `site_types` | optional, as for a pool option |

- In `spec`, each `family` is one font name, not a CSS stack. Claude's own type candidates need both `heading.family` and `body.family`. A motion candidate needs `kind`. A layout says what it can carry in `fits`, when that is known.
- Every part on a board is drawn, so a layout needs `wire` and a surface needs `draw_as`. `wire` is a page of 12 columns: each box has `x`, `y`, `w`, `h` and a `role` (`nav`, `title`, `text`, `image`, `list`, `row`, `cell`, `rule`, `aside`, `action`, `contact`, `caption`, `footer`), top to bottom, and no two boxes cover each other. `draw_as` is the library treatment closest to it (`hairlines`, `outlines`, `heavy-borders` and so on: the surface ids in `pools.json` without `surface.`). Say its `radius_px`, `shadow` and `gradient` too (`directions.md`, Surface), as they are in the reference. Without `wire` or `draw_as` the check stops and says what is missing. The picture of the reference is shown small beside the board, as the reference, never in place of a drawing.

```json
[{"axis": "layout", "id": "cand.r1.layout", "label": "A column of dates beside the work", "intensity": "quiet",
  "traits": {"density": 1}, "origin": "owner", "refs": ["r1"], "carries": [],
  "spec": {"what": "The year stands in a narrow column on the left, the work beside it.",
           "wire": [{"x": 0, "y": 0, "w": 12, "h": 1, "role": "nav"}, {"x": 0, "y": 2, "w": 9, "h": 2, "role": "title"},
                    {"x": 0, "y": 5, "w": 2, "h": 3, "role": "cell"}, {"x": 3, "y": 5, "w": 9, "h": 3, "role": "text"},
                    {"x": 0, "y": 9, "w": 2, "h": 3, "role": "cell"}, {"x": 3, "y": 9, "w": 9, "h": 3, "role": "text"}]}},
 {"axis": "surface", "id": "cand.r1.surface", "label": "One thin line between the years", "intensity": "quiet",
  "traits": {"ornament": -1}, "origin": "owner", "refs": ["r1"], "carries": [],
  "spec": {"edges": "One thin line between the years, nothing else.", "draw_as": "hairlines", "radius_px": 0, "shadow": "None.", "gradient": "None."}}]
```

- The personal touch is written differently: see the next section.
- The owner reads `label` and the first of `derive`, `what`, `note` or `edges` in `spec` as they stand, under the sample on the Moodboards screen. Write both in plain words.
- `draw.py cards` checks the file first. It stops and names the candidate and the field when something is wrong.
- The draw looks up every font itself. One of Claude's own candidates is left out when it carries any giveaway or uses a font from the AI shortlist (TY-01) or the second-order list. An owner's candidate stays, with a warning.
- Only the parts the owner ticked as liked become candidates.
- A font is used only with an open licence. If a reference's font is not free to use, the nearest open one is proposed and the owner is told.

## The personal touch

The personal touch is one idea that only this owner could have, shown once on the site. Nobody but Claude can write it, because it comes from what the owner said: their anchors, their brief, the story on their current site. So in this step, write at least three into `candidates.json`, better six: each board shows one, none is shown twice, and a second set of boards needs new ones. These three are for a letterpress printer who said she collects tram timetables, keeps her grandfather's composing stick, and prints wedding cards in Porto:

```json
[{"axis": "signature", "id": "cand.signature.tram-rows",
  "spec": {"form": "structure", "from": "tram timetables",
           "text": "Your past jobs are listed like a tram timetable: one line each, with the year where the departure time would be."}},
 {"axis": "signature", "id": "cand.signature.composing-stick",
  "spec": {"form": "illustration", "from": "my grandfather's composing stick",
           "text": "A photograph of your grandfather's composing stick opens the page about you, with one line on who used it first."}},
 {"axis": "signature", "id": "cand.signature.paper-weights",
  "spec": {"form": "data", "from": "wedding cards",
           "text": "The price list is a row of drawn paper edges, each as thick as the paper it stands for."}}]
```

| Field | Holds |
|---|---|
| `id` | `cand.signature.` and a few words; used once |
| `spec.form` | `structure` (how one section is laid out), `illustration` (one drawing or photograph), `data` (the form of one chart or table), `type` (the lettering of one heading) |
| `spec.text` | one sentence, 25 to 240 characters, as the owner will read it on the board |
| `spec.from` | optional: the anchor it comes from, word for word, so the board can say whether it was on the current site |

- Say what a visitor would see and where on the site it is. The owner has to be able to picture it, and Claude has to be able to build it.
- Use what is theirs, not their job title: a place, an object, a habit, a story. For a business that is how the firm began, its street, its tools, a promise it keeps.
- Once, in one place. It is never a theme punned across headings and buttons (CP-11), and labels still say plainly what each section holds.
- Give the three different forms. Nothing made up: an object the owner never mentioned is not an idea.
- With nothing to go on, write none. The part is then left off the boards, which is better than an idea that fits anyone.

Good: "The opening hours are written the way they are painted on your shop door, with the half hour for lunch." "The map of your walks is drawn over the 1931 map you scanned."

Bad: "A nod to your love of trains appears throughout the site." (no one can picture it, and it is everywhere) "Your passion for detail shows in subtle touches." (true of anyone, and nothing to build)

## Giveaways inside a reference

Gallery sites are full of patterns that make a site look AI-made. A candidate that carries one is not dropped silently and not used silently. It is marked in `carries`, shown with a warning on the Moodboards screen, and kept only if the owner says so.

## Filling gaps

Claude searches itself only when the owner brought fewer than three usable references, or when no reference covers an axis.

- It uses only the four sources the spike cleared for gap-filling, by the `search` route (a web search restricted to the site): Dribbble, Behance, Fonts In Use and It's Nice That. They are the ones marked `claude_routes: ["search"]` in `assets/sources.json`. Their own pages mostly cannot be fetched, so Claude gets titles and snippets and asks the owner for a screenshot to read a result properly.
- The browser route (driving a real browser) is untested. Do not rely on it.
- With no web tools at all, the gap is filled from the bundled pool and the decision log says so.

## Pinterest

Pinterest is the owner's to browse. The skill gives them the search link; they bring back pins as links or screenshots. Claude never signs in to it and never scrapes it.

## No cloning

No direction is built from a single reference. A reference's images, text, logo and exact layout are never reused.
