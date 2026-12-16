# Intake

How Claude interviews the owner before touching the site. Everything the owner says lands in `intake.json`, which `scripts/shapes.py` validates.

## Site type

Guess it from the scan, then always have the owner confirm it on the Found screen.

- A person's name in the title and a resume-like section order: `personal`.
- Pricing, sign-up or app-store links: `product`.
- An address, services and opening hours: `business`.
- Anything else: `other`.

## About questions, personal

1. What do you do, and for whom, in one plain sentence?
2. One piece of work you are proud of, and one number or fact about it you can prove.
3. Three things about you that have nothing to do with work, such as a place, an object, a habit or a sport.
4. Is anything on the current site truly yours and must stay?
5. Something whose look you like and something you cannot stand: a site, a magazine, a shop, a film.

## About questions, business and product

1. What do you sell, and to whom?
2. One good result for a customer, and where the number comes from.
3. Where the business comes from: a place, a founder, a craft, a material.
4. Brand rules that must stay: logo, colours, fonts.
5. The same like and cannot-stand question.

## Anchors

Anchors come from the owner's answers first and the site's existing content second. They are never invented. Each has a `kind` (interest, place, object, story, craft, domain) and a `source` (owner or site).

A job title or industry alone is recorded as kind `domain` and is the weakest anchor: many people share one, so it cannot make a site personal.

## Proof

Every number the owner wants on the site is recorded with where it comes from, as a `claim` and a `source`. A number with no source does not go on the site.

## Locks and keeps

- Brand fonts, colours and logo become `locks` (`locks.type.families`, `locks.palette.colors`, `locks.logo`).
- An element the owner calls theirs goes in `must_keep`, and its axis in `keep_axes`.
- Keeping a giveaway on purpose is an override. A site may keep at most two.

## Private terms

List the full name, employer, client names, email and phone in `private_terms`, so they can be kept out of search queries.

## Search words

The References screen opens with a box of search words, and its links follow what the box says. A search is one word of the owner's plus one thing or style, four words at most, so a sentence finds nothing. Put five to eight of them in `search_words` in `intake-draft.json`: `["letterpress", "night trains", "enamel coffee pot"]`. Each is a thing, place or craft of the owner's own, one to three words, and never a name, an employer, a client or anything in `private_terms` (the page leaves those out as well). The short words in the owner's own answers are added on the page, and the owner can change the box.

`intake.json` keeps what was in the box as `search_words`, and `draw.py queries` uses it. When the intake is taken in the chat, write it there yourself and read the words to the owner once.

## The swap test

Read a line and ask whether it would still work with another person's name on it, or for a business, with a competitor's logo on it. If it would, rewrite it from the proof list or cut it.

## References (R16)

What the owner hands over on the References screen. Three to eight is the aim; none is allowed. Each is a link or a screenshot, with the parts they like ticked (type, palette, layout, surface, imagery, motion; the page calls them Lettering, Colour, Layout, "Lines, boxes and corners", Pictures and Movement, and so should you), any part they do not want, and a note.

The `brief` field holds, in the owner's own words, how the site should look and how things should be presented. The owner's references and brief outrank anything Claude finds itself.

## Structure (R17)

What the site is for, the one thing a visitor should do, who visits, what must be on the first screen, and the sections in order. It is prefilled from the current site, and the owner reorders, cuts and adds. Each section has a `name`, a `purpose` and a `status` (keep, new, cut).

This is the site's information architecture, and the rebuild follows it exactly.
