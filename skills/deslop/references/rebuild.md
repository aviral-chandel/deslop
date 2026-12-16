# Rebuild

How Claude rebuilds the site once the owner has confirmed a direction (GATE 2), and how it proves the result (GATE 3). Inputs: `intake.json`, `taste.json`, `direction.json`, `audit.json`, `facts-before.json`, all in `<site>/.deslop/`.

`<skill>` is this skill's own folder and `<site>` is the folder being rebuilt. Use both as full paths, in quotes, so that a command works from any folder and nothing is ever written inside the skill. A bare `.deslop/` below means `<site>/.deslop/`.

## Order

1. Leftovers and broken items: placeholders, dead links, fake-success forms, leftover prompts and tool tags, missing descriptions.
2. Words, by `<skill>/references/copy.md`.
3. Structure, by `intake.structure`.
4. Look, from the confirmed direction.

Leave what the owner keeps alone throughout: the elements listed in `must_keep` in `intake.json`, the parts of the look in `keep_axes`, and the brand rules in `locks`. Text in `must_keep` stays word for word, and the comparison in Verify checks it.

## Structure

The rebuilt site follows `intake.structure` exactly: which sections exist, their order, what is on the first screen, and the one thing a visitor should do (`primary_action`).

- A section with status `cut` is removed.
- A section with status `new` and nothing to put in it is not built. List it in `.deslop/needs-you.md`.

## The owner's brief

The `brief` text and the reference notes are instructions from the owner. Where they conflict with the pool of options or with Claude's own preference, the owner wins. Where they conflict with a lock, a proof rule or the no-cloning rule (`<skill>/references/inspiration.md`), say so and ask the owner.

## Where to edit

- Always the source, never build output.
- Tailwind project: the config tokens and the classes.
- Component project: the components.
- Web address and no source: save it with `python3 "<skill>/scripts/snapshot.py" "<address>" "<new folder>" --max-pages 25`, rebuild inside that new folder, which is then `<site>`, and say so in the report. If step 1 saved it already, use that folder. The copy holds pages, styles and scripts only: fetch the site's own pictures, fonts and downloads to the same paths, or ask the owner for them, and list what is still missing in `.deslop/needs-you.md`.

## Scope on a large site

Site-wide tokens and styles, plus at most three page templates in one run, chosen with the owner. Every page not touched is listed in the report. Keep the styles and scripts that those pages still use: before deleting or rewriting a shared file, search every page left alone for its name, its classes and its functions.

## Rules for the build

- **Fonts:** at most two families, a mono face only where real code is shown, `font-display: swap`.
- **Motion:** content is readable with JavaScript off, reduced motion is respected (`prefers-reduced-motion`), and nothing loops (MO-03).
- **Forms:** send a real test message. If it does not arrive, replace the form with a mail link. Never show "sent" when nothing was sent.
- **Colour:** the hue of an accent or a ground has a named source in the owner's answers or references. With none, it is `accent_hue` from `direction.json` (`<skill>/references/directions.md`, Named colour roles).
- **Rounded corners, soft shadows and background gradients:** keep or use them as the confirmed direction says, and never remove them merely for looking AI-made; only pills on everything, coloured glows, blurred blobs and gradient text go.
- **The confirmed direction wins.** `direction.json` is what the owner agreed to, also where a reference or an old note points another way. When it rounds or lifts pictures or buttons and the page has none, give that to the boxes it does have: panels, fields, chart bars, the contact block.
- **Labels side by side:** put a real space between them in the HTML, or make them separate blocks. A gap made only in the stylesheet can run them together on a phone or when copied ("2022Game").
- **Head:** a title, a real description, a share image, alt text on every image.
- **A kept personal feature** (`must_keep`) never sits between a visitor and the content.

## When something is missing

Never invent it and never put in a stand-in. Leave it out, and add one line to `.deslop/needs-you.md` saying what is needed and where it goes.

- **No share image:** leave the share image tag out. Do not point it at a file that does not exist, a stock picture or one made up for the purpose. The scan then still reports ME-03, which GATE 3 allows for this reason alone.
- **No mail address:** a form that does not deliver still goes, but put no mail link in its place. Keep the contact routes the owner did supply, such as a phone number or their own profile. If there are none, the page has no contact route until the owner gives one: say so first in the report.
- **No alt text facts:** describe what the picture shows. Do not guess a name, a place or a date.

## Verify (GATE 3)

`<T>` is the confirmed site type, `site_type` in `intake.json`. The run is not finished until every item passes. Never edit `intake.json` to make a check pass: it holds the owner's answers, so only the owner changes them.

1. `python3 "<skill>/scripts/slop_scan.py" "<site>" --site-type <T> --locks "<site>/.deslop/intake.json" --out "<site>/.deslop/audit-after.json" --fail-on tell` exits 0. Two exceptions: a tell that is an owner override, written in `.deslop/decision-log.md` with its reason (two at most), and ME-03 when only the share image is missing and `.deslop/needs-you.md` lists it. Nothing else broken is left. Soft findings number three or fewer.
2. `python3 "<skill>/scripts/content_check.py" compare "<site>/.deslop/facts-before.json" "<site>" --intake "<site>/.deslop/intake.json" --audit "<site>/.deslop/audit.json" --out "<site>/.deslop/content-check.json"` exits 0. One exception: a link, email or phone that stood only in a section the owner cut (status `cut` in `intake.structure`); name each one in `report.md`, with its section. Anything else it lists as lost goes back on the site. It reads HTML files only: in a component project, also check `.deslop/facts-source.md` by hand, line by line.
3. `python3 "<skill>/scripts/content_check.py" look "<site>/.deslop/direction.json" "<site>" --out "<site>/.deslop/look-check.json"` exits 0. It fails when the corners, shadow or gradient of the confirmed direction are nowhere in the styles. Pages left alone share those styles, so also look at the rebuilt pages themselves.
4. The page is checked at 390, 768 and 1440 px wide.
5. One line per judgement pattern below, by ID, saying how it was checked (write the lines into `report.md`).
6. The sections on the page match `intake.structure`, in order, and the first screen holds what the owner asked for.

## Judgement checks

The scanner cannot see these. Read the rebuilt page and record the result per ID.

- **LA-02** Same hero: look at the first screen. It holds what `structure.first_screen` asks for, not pill, giant name, one line and two buttons.
- **LA-03** Same skeleton: compare section names and order with `structure.sections`; none added from habit (Skills bars, "Scroll to explore").
- **CO-09** Gimmicks in front: open the page cold. Work and contact are one click away and readable at once; no intro screen, sound gate or mode picker blocks them.
- **CP-09** Name-swap hero: put another name on the hero line. If it still works, rewrite it.
- **CP-10** Caution on the page: search the visible text for hedges about missing facts ("not disclosed", "not included here"). None remain; each gap is in `needs-you.md`.
- **CP-11** One pun everywhere: list the labels that carry the personal theme. One or two at most.
- **CP-12** Boilerplate bullets: read two projects side by side. Different facts, no shared bullet text, each with problem, built, result, hard line.
- **CN-04** Dates: every "N years" matches the listed dates; no past role marked Present.
- **CN-05** Decoration as data: each number, coordinate, figure label and timing traces to `intake.proof` or a real artefact.
- **CN-06** Hobbies outweigh work: the work section comes first and is larger than personal interests.
- **FN-06** Locked site: load the address in a private window. No password prompt or 401.
- **FN-07** Hero name spacing: select and copy the heading; it pastes with real spaces and reads correctly.
- **RS-01** Phone break: at 390 px no menu, text or card runs off screen; check 768 and 1440 px too.
- **IN-01** Same top bar: the navigation's look and behaviour come from the confirmed direction, not blur plus hairline plus initials badge plus one button.

Also click every link and send a form test before ticking the gate.
