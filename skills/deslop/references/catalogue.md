# Catalogue of AI giveaways

The patterns that make a site read as AI-built. Most were counted on AI-built portfolio sites and written up in 18 reports. The product patterns (CP-13, LA-07, CL-03) were counted on test sites, and IN-01 was added afterwards. Each pattern has an ID. The scanner (`assets/detectors.json`), the audit, the verify gate and the report all use these IDs.

Counts are out of the 16 independent reports: two of the 18 were compiled from the others and are left out so nothing is counted twice. "Highest count" is the largest share of sites any single report gave for the pattern.

## Contents

- How to use this catalogue
- Broken or left over: CN-01, FN-01, ME-01, ME-02, FN-02, FN-03, FN-04, ME-03, CN-02, CN-03, FN-05, FN-06, CN-04, FN-07, RS-01
- Tells: CP-01, CO-02, CO-03, CP-05, CP-07, CO-04, CO-05, LA-01, CL-01, CO-08, CP-06, TY-01, TY-04, CO-09, CP-02, CP-09, LA-02, MO-02, CN-05, CO-01, MO-01, CP-04, CP-08, TY-02, TY-03, CO-10, CP-03, CL-02, CP-10, CP-11, CP-12, CP-13, CO-06, LA-04, LA-05
- Soft signs: CO-14, CO-07, LA-03, CO-12, ME-04, MO-03, CO-11, CO-13, MO-04, CN-06, LA-06, LA-07, CL-03, IN-01
- Keep: KP-01 and the conventions that stay

## How to use this catalogue

**Tiers.** Every pattern sits in one of four tiers.

- **Broken or left over.** Placeholders, dead links, forms that send nothing, leftover prompts. Always fixed, and fixed first, because the fix does not depend on the design.
- **Tell.** Counted on three or more sites, so nobody chose it: it is what the model does when nobody said otherwise. The rebuilt site carries none. The owner may keep at most two tells on purpose, each with a written reason in the decision log. A pattern someone picks on purpose is a decision; the problem was only ever the patterns nobody picked.
- **Soft sign.** Fine alone, a problem when stacked. At most three may remain, each a recorded choice.
- **Keep.** Good practice the model happens to add. Never removed.

**Packs.** `core` applies to every site. `personal` applies to personal sites (portfolios, CVs, a person's own page). `product` applies to product sites (apps, tools, services with a pricing page); its patterns were counted on 8 test sites built from a thin prompt (CP-13, LA-07, CL-03). `business` applies to business sites and has no patterns of its own yet. On the 8 business test sites, the giveaways found on 3 or more were core ones (ME-03 on 8 sites, CP-07 on 7, CO-08 and FN-01 on 4 each), and nothing particular to business sites recurred strongly enough for a rule of its own. So business sites rely on the core rules.

**Check.** "Scanner" means a rule in `assets/detectors.json` finds it from the site's files, with the number of matches it needs. "Judgement" means a reader decides; each judgement pattern gets a line in the verify checklist.

**Reworked giveaways.** In step 8, the craft step (`references/craft.md`), a drawn detail may be built on the idea behind a counted giveaway, in a form that is the owner's and not the default: a running head that names the current section instead of a scroll progress bar (CO-11), one heading whose lines rise once instead of every section fading up (MO-01), a line of real names that moves only as you scroll instead of an endless ticker (CO-03), one sourced number counting once with its final value in the HTML (CO-05), a label beside the system cursor over chosen items instead of a custom cursor (CO-10). It counts only when `craft.py` drew the detail, the detail names the ID in its `reworks`, it was built, and its `differs_from_generic` says concretely how it differs. The scan run with `--craft` then marks that finding `reworked` and does not count it, for two distinct IDs at most; a third counts as usual. The report names each one. This is not an owner override: an override keeps a giveaway as it is, a rework remakes it, and the "instead" lines below still hold for anything not drawn.

**Principles for fixing:**

1. **Remove, then let the confirmed direction decide.** A ban list alone fails: told "don't do this", Claude picks the next most common option, which is again everyone's. So the "instead" line under each pattern never names a substitute font, colour or layout. The replacement comes from the owner's confirmed direction, never from Claude's own head.
2. **Conventions users expect stay.** Clear navigation, a readable text size, a contact route that works, rounded corners in moderation. Design is following a set of rules and deciding when to break them, and why.
3. **One loud tell gives a site away; soft signs only stacked.** A leftover prompt, a placeholder or a dead form is enough on its own. Dark mode, rounded corners or one mono label are not.
4. **The model assumes whatever nobody stated.** Responsiveness, a form that really sends, alt text: check each one, never assume it.
5. **Subjective choices belong to the owner.** Where taste decides, ask; do not fall back on the general consensus.
6. **Keep what is really theirs.** A pattern the owner chose, or that carries something true about them, is not slop. The count says where to look; the owner says what stays.

## Broken or left over

### CN-01 Placeholders left in

Tier: broken. Pack: core. Check: scanner, 1 match. Named by 10 of 16 reports; highest count 6 of 18 sites.

- Spot: "[Your Location]", `YOUR_...` keys, example.com addresses in links, email addresses or page text (a mention in a code comment does not count), "Lorem ipsum", "Project Title", "Coming soon" cards, template fields nobody filled.
- Why it reads as generated: the template shipped before anyone read the page. A visitor sees at once that nobody checked it.
- Instead: fill it from the owner's facts, or remove the element and list the missing fact under needs-you. Never invent the fact.

### FN-01 Contact form that says sent and sends nothing

Tier: broken. Pack: core. Check: scanner, 1 form. Named by 9 of 16 reports; highest count 4 of 11 sites.

- Spot: a form with a placeholder access key, a message form with no action and no handler, or a submit handler that stops the submit, shows "Message sent" and posts nothing. Search, filter and dialog forms, and forms that post to an address or a form service, are not checked. When the scanner cannot tell where a form sends (a handler in another file, an imported function), it reports nothing: send a test message by hand.
- Why it reads as generated: the model writes a success message without a working send. The visitor's message is lost and they never know.
- Instead: send a real test message. If it does not arrive, replace the form with a mail link. Never show "sent" when nothing was sent.

### ME-01 AI briefs and tool tags left in the code

Tier: broken. Pack: core. Check: scanner, 1 match. Named by 4 of 16 reports; highest count 8 of 12 sites.

- Spot: design briefs in HTML, CSS or JS comments ("Layout: ..." inside a comment; the same words in page copy do not count), boxed banner comments ("==== HERO ===="), grand section names in comments, a `claude:` meta tag, footers or comments crediting the tool.
- Why it reads as generated: anyone who opens the source sees the prompt. Reports found from dozens to over a hundred such notes per site.
- Instead: delete planning notes and tool tags before shipping.

### ME-02 Netlify badge or random Netlify address

Tier: broken. Pack: core. Check: scanner, 1 match. Named by 4 of 16 reports; no report counted sites.

- Spot: a "Powered by Netlify" badge or pop-up in a corner, or a generated address of two words and six hex characters (in the address bar, the canonical link or the share tags).
- Why it reads as generated: the host's default was never changed, so the site looks unfinished, and the pop-up can cover the site's own buttons.
- Instead: turn the badge off, give the site an address the owner chose, and point the canonical and share links at it.

### FN-02 Dead links and arrows

Tier: broken. Pack: core. Check: scanner, 1 link. Named by 3 of 16 reports; no report counted sites.

- Spot: `href="#"`, empty or `javascript:` links, in-page links to a section that does not exist, arrows and "View case study" buttons that open nothing.
- Why it reads as generated: the model draws the affordance before there is anything behind it.
- Instead: point every link at a real target or remove it. An arrow that leads nowhere is worse than no arrow. Click every button by hand as well; the scanner only sees links.

### FN-03 Counters stuck at 0

Tier: broken. Pack: core. Check: scanner, 1 match. Named by 3 of 16 reports; highest count 3 of 13 sites.

- Spot: "0+ years", "0 papers": a number that only counts up when a script runs, with 0 written in the page.
- Why it reads as generated: count-up animations are a default, and the real number is missing from the page itself, so crawlers, link previews and slow phones show 0.
- Instead: put the final number in the page itself, or remove the counter.

### FN-04 No content without JavaScript

Tier: broken. Pack: core. Check: scanner, 1 match. Named by 3 of 16 reports; no report counted sites.

- Spot: an empty mount point (`<div id="root"></div>`) and little or no text in the page as served.
- Why it reads as generated: the default app scaffold renders everything in the browser, so search results and link previews show nothing.
- Instead: render the words into the page itself so it reads with JavaScript off.

### ME-03 No share image, description or alt text

Tier: broken. Pack: core. Check: scanner, fires when no page has all three. Named by 3 of 16 reports; highest count 14 of 18 sites.

- Spot: no meta description, no share image, a title that is only the name, content images with no alt text. A value a template fills in (`content={description}`, `content="{{ description }}"`, `:content="description"`) counts as present.
- Why it reads as generated: the model builds what is seen on screen and skips what is seen when the link is shared.
- Instead: give every page a real description and a share image, and every content image alt text.

### CN-02 Profile links that open a home page

Tier: broken. Pack: core. Check: scanner, 1 link. Named by 2 of 16 reports; no report counted sites.

- Spot: LinkedIn, GitHub or other profile buttons that open the platform's home page instead of the owner's profile.
- Why it reads as generated: the model fills in the platform address because it does not know the profile.
- Instead: link the owner's own profile page, or remove the link and ask for it under needs-you.

### CN-03 Empty sections

Tier: broken. Pack: core. Check: scanner, 1 match. Named by 2 of 16 reports; no report counted sites.

- Spot: a section with a heading and nothing under it; empty skills, experience or project blocks; cards with no content.
- Why it reads as generated: the model builds the skeleton it expects every site to have, whether or not there is anything to put in it.
- Instead: fill the section from the owner's facts or remove it.

### FN-05 Admin or edit tools left public

Tier: broken. Pack: core. Check: scanner, 1 match. Named by 2 of 16 reports; highest count 1 of 14 sites.

- Spot: public "Admin", "Edit" or "Admin Mode" buttons, editable regions, config export or reset controls.
- Why it reads as generated: a build-time tool was shipped with the site, and any visitor can change the page.
- Instead: remove admin and edit controls from the public site.

### FN-06 Site locked behind a password or login

Tier: broken. Pack: core. Check: judgement. Named by 2 of 16 reports; no report counted sites.

- Spot: the address answers with a password prompt, a host login or "401 Unauthorized".
- Why it reads as generated: a host's protection setting was left on, so nobody the link is shared with can see the work.
- Instead: open the site to the public, or say plainly that it is private.

### CN-04 Dates and years that contradict each other

Tier: broken. Pack: core. Check: judgement. Named by 1 of 16 reports; no report counted sites.

- Spot: "4+ years" next to a 2023 start date; a role marked Present whose dates ended years ago.
- Why it reads as generated: the model rounds up experience and does not check it against the dates it also wrote.
- Instead: every year count matches the listed dates. Where the dates are unknown, ask the owner.

### FN-07 Hero name loses its spaces

Tier: broken. Pack: core. Check: judgement. Named by 1 of 16 reports; no report counted sites.

- Spot: the name or headline reads "FirstLast" or runs words together when copied, read aloud or shown in a preview, because each word sits in its own element with no space between.
- Why it reads as generated: split-letter and split-word animations break the text apart and nobody reads it back.
- Instead: the heading reads correctly as plain text, with real spaces.

### RS-01 Breaks on a phone at 390 px

Tier: broken. Pack: core. Check: judgement. Named by 1 of 16 reports; highest count 3 of 14 sites.

- Spot: at 390 px wide the menu or top bar runs off screen, text is cut, cards overflow, or alignment breaks.
- Why it reads as generated: the model does not make a site responsive unless asked, and when asked it can still break the alignment.
- Instead: check at 390, 768 and 1440 px and fix what breaks.

## Tells

### CP-01 "Let's build something" closing line

Tier: tell. Pack: core. Check: scanner, 1 match. Named by 15 of 16 reports; highest count 9 of 11 sites.

- Spot: "Let's build something.", "Let's build something meaningful together", "Let's make things happen", "Let's talk", "Have a project in mind?" Ordinary prose that happens to use "let's" does not count: "Let's start with the basics", "let's build a small API" in a tutorial, "Let's talk about lime first".
- Why it reads as generated: the most reported pattern in the whole catalogue. Almost every site ends on the same invitation.
- Instead: end with the owner's own line, or let the page end on the contact details.

### CO-02 Fake code editor, terminal or dashboard

Tier: tell. Pack: core. Check: scanner, 1 match. Named by 13 of 16 reports; highest count 9 of 14 sites.

- Spot: a window with three coloured dots, a terminal prompt, a code card, a console that "runs a query", a "Deploy succeeded" pop-up, a KPI dashboard with invented figures.
- Why it reads as generated: decoration standing in for proof. It looks technical and shows nothing the owner did.
- Instead: show one real artefact: a screenshot, a diagram or a link to the actual work.

### CO-03 Endless marquee or ticker

Tier: tell. Pack: core. Check: scanner, 1 match. Named by 13 of 16 reports; highest count 8 of 14 sites.

- Spot: a strip of tool names, keywords or stats that scrolls sideways forever, often doubled, often with star or sparkle separators.
- Why it reads as generated: the model's default way to show skills. It says nothing about what each tool was used for.
- Instead: name each tool inside the work where it was used, with what it did there.

### CP-05 Buzzwords

Tier: tell. Pack: core. Check: scanner, 3 matches. Named by 12 of 16 reports; highest count 11 of 11 sites.

- Spot: scalable, seamless, end-to-end, passionate, robust, cutting-edge, leverage, orchestrating, architecting, results-oriented, proven track record, high-impact.
- Why it reads as generated: corporate phrasing nobody uses in speech. It reads as written by no one in particular.
- Instead: say what was done, for whom, with what result, in plain words.

### CP-07 Em dashes in the copy

Tier: tell. Pack: core. Check: scanner, 1 match. Named by 12 of 16 reports; highest count 8 of 11 sites.

- Spot: long dashes in sentences and in date ranges.
- Why it reads as generated: a known AI writing habit. Nobody types one on a normal keyboard, and one report counted 42 on a single site.
- Instead: rewrite the sentence with a comma, a colon or a full stop. Ranges use "to" or a hyphen.

### CO-04 Frosted glass and glow blobs

Tier: tell. Pack: core. Check: scanner, 2 matches. Named by 11 of 16 reports; highest count 10 of 10 sites.

- Spot: translucent cards with a backdrop blur, large blurred colour blobs behind the content, glowing edges.
- Why it reads as generated: the model's default "modern" surface. One blurred bar alone is a convention; blur on cards and blobs everywhere is the tell.
- Instead: surfaces come from the confirmed direction. Group with spacing and headings, not with blur and glow.

### CO-05 Stat boxes and count-ups nobody can source

Tier: tell. Pack: core. Check: scanner, 3 matches. Named by 11 of 16 reports; highest count 11 of 18 sites.

- Spot: a row of big numbers with "+" or "%" and a small label; numbers that count up from 0; the same figures on two different sites.
- Why it reads as generated: a big number with a small label is the default treatment, and the numbers are often invented or impossible to check.
- Instead: keep a number only with its source in the same sentence; otherwise remove it. Never invent one.

### LA-01 Numbered section kickers

Tier: tell. Pack: core. Check: scanner, 2 matches. Named by 11 of 16 reports; highest count 9 of 11 sites.

- Spot: "01 / About", "02. Work", "03 // Contact", numbered menus and side rails.
- Why it reads as generated: a generic design marker the model adds to every section when nobody asked for numbering.
- Instead: plain section titles, or the question the section answers.

### CL-01 Near-black page with a neon accent and glow

Tier: tell. Pack: core. Check: scanner, 1 stylesheet. Named by 10 of 16 reports; highest count 11 of 14 sites.

- Spot: a near-black or navy page, one bright cyan, lime, violet or electric-blue accent, and coloured glows or blurred light behind it. A dark theme offered only for the visitor's dark-mode setting does not count, nor does a plain black or grey shadow, a see-through tint (black at under half opacity, such as a striped table row) or an inset shadow; a glow layer next to an inset layer in the same shadow still counts.
- Why it reads as generated: the colour scheme anyone gets who did not set one. Dark mode alone is fine; dark plus neon plus glow is the default.
- Instead: colour comes from the confirmed direction. No glow unless it shows something real.

### CO-08 Emoji or a stock icon set as decoration

Tier: tell. Pack: core. Check: scanner, 3 matches. Named by 9 of 16 reports; highest count 7 of 14 sites.

- Spot: an emoji on top of every card, then a title, then a description, in the same format each time; a stock icon on every item. Standard interface symbols (menu, close, check marks, rating stars, chevrons and arrows, mail and phone) do not count.
- Why it reads as generated: the model's habit of building every card the same way, with an icon that carries no meaning.
- Instead: icons only where they carry meaning, from the confirmed direction, or none.

### CP-06 Rule-of-three slogans and two-beat fragments

Tier: tell. Pack: core. Check: scanner, 2 matches. Named by 9 of 16 reports; highest count 12 of 18 sites.

- Spot: "Focused. Driven. Reliable.", "Two apps. Launched.", "Precise systems. Restless ideas.", "PLAN · BUILD · SHIP".
- Why it reads as generated: the rhythm of model copy. If a line fits everywhere, it says nothing.
- Instead: write full sentences that say something checkable about this owner.

### TY-01 The AI font shortlist

Tier: tell. Pack: core. Check: scanner, 1 family. Named by 9 of 16 reports; highest count 11 of 12 sites.

- Spot: Inter, Space Grotesk, Plus Jakarta Sans, JetBrains Mono, Manrope, Geist, DM Sans, DM Mono or Roboto as a face the site loads or names first. A fallback inside a system font stack (system-ui, "Segoe UI", Roboto, sans-serif) does not count.
- Why it reads as generated: the default the model reaches for when nobody names a font, so the same faces appear on site after site.
- Instead: type comes from the confirmed direction, never from this list. Do not swap in the next most common choice.

### TY-04 Gradient text

Tier: tell. Pack: core. Check: scanner, 1 match. Named by 9 of 16 reports; highest count 16 of 18 sites.

- Spot: the name, the surname or one headline word filled with a gradient.
- Why it reads as generated: the most widespread single visual tell in the reports.
- Instead: solid colour. Colour carries meaning, not decoration.

### CO-09 Gimmicks in front of the content

Tier: tell. Pack: core. Check: judgement. Named by 8 of 16 reports; highest count 6 of 10 sites.

- Spot: a sound gate or intro screen before anything shows, weather or mood modes, a mascot, a mini-game, a command palette, all standing between the visitor and the work.
- Why it reads as generated: features added to seem unique. Personal features are welcome; the problem is when a visitor has to get past them to read anything.
- Instead: the work and the contact route are one click away and readable at once. A personal feature stays only if it is really the owner's, and it sits beside the content, never in front of it.

### CP-02 "Turning X into Y" taglines

Tier: tell. Pack: core. Check: scanner, 1 match. Named by 8 of 16 reports; highest count 12 of 18 sites.

- Spot: "Turning ideas into meaningful products", "Turning complex problems into elegant solutions", "Bridging A and B", "Ideas into execution". A plain account of a real change, where neither side is an abstraction like ideas, data, solutions or impact, does not count: "We turned the old mill into a hotel".
- Why it reads as generated: a tagline formula that works for anyone in any field.
- Instead: say what the owner did and what changed because of it.

### CP-09 Slogan hero that still works with another name on it

Tier: tell. Pack: core. Check: judgement. Named by 8 of 16 reports; highest count 11 of 11 sites.

- Spot: a hero line or slogan that would read just as well on another person's or a competitor's site.
- Why it reads as generated: the name-swap test fails. One report rated 6 of 11 sites as slop on this test alone.
- Instead: run the swap test on every sentence; rewrite from the owner's proof or cut.

### LA-02 The same hero: pill, big name, one line, two buttons

Tier: tell. Pack: personal. Check: judgement. Named by 7 of 16 reports; highest count 12 of 12 sites.

- Spot: a small pill, a giant name, one line under it, a filled button next to an outlined one ("See my work", "Get in touch"), often a code window or glow on the right.
- Why it reads as generated: the same first screen on every site, so the first thing a visitor sees says "template".
- Instead: the first screen holds what the owner asked for on the Structure screen, presented the way the confirmed direction sets it.

### MO-02 Text that types itself out

Tier: tell. Pack: core. Check: scanner, 1 match. Named by 7 of 16 reports; highest count 10 of 11 sites.

- Spot: a subtitle or terminal line typed letter by letter, a blinking caret, words that delete and retype. Text cut once to a fixed length (a preview trimmed to 140 characters) does not count; the cut counts only when its length steps up or down as the text types.
- Why it reads as generated: a default effect. A screenshot or preview often catches it half typed or empty.
- Instead: show the line whole, at once.

### CN-05 Decoration posing as data

Tier: tell. Pack: core. Check: judgement. Named by 6 of 16 reports; highest count 12 of 18 sites.

- Spot: map coordinates, "FIG. 01" diagrams, "PORTFOLIO / 2026", "SYSTEM // ONLINE", fake query timings; no real photo, screenshot, repository or live link anywhere.
- Why it reads as generated: technical-looking detail invented to fill space, standing in for proof that is missing.
- Instead: one real artefact per piece of work, labelled honestly. If there is none, say less and list it under needs-you.

### CO-01 Status pill with a dot above the name

Tier: tell. Pack: personal. Check: scanner, 1 match. Named by 6 of 16 reports; highest count 15 of 18 sites.

- Spot: a small rounded tag with a glowing or pulsing dot ("Open to work", a job title or a city) sitting above the name.
- Why it reads as generated: one of the most repeated first-screen elements, on 15 of 18 sites in one count.
- Instead: say availability once, in plain words, next to the contact details.

### MO-01 Fade-up on every section

Tier: tell. Pack: core. Check: scanner, 5 matches. Named by 6 of 16 reports; highest count 13 of 14 sites.

- Spot: every section slides or fades in on scroll; content stays blank until the animation runs.
- Why it reads as generated: fade-and-slide entrances on each section are the generic default, and they hide the content from previews and slow devices.
- Instead: content is visible without waiting. At most one entrance, on the first screen, and reduced motion is respected.

### CP-04 "...that people actually use"

Tier: tell. Pack: core. Check: scanner, 1 match. Named by 5 of 16 reports; highest count 9 of 18 sites.

- Spot: "software people actually use", "tools that actually work", "products that actually deliver". Plain candour in ordinary prose does not count: "on a house like this it actually works", "how I actually work".
- Why it reads as generated: a filler intensifier the model adds to sound candid.
- Instead: cut the word and say who uses it and how you know.

### CP-08 Self-praise badges instead of proof

Tier: tell. Pack: personal. Check: scanner, 2 matches. Named by 5 of 16 reports; highest count 3 of 14 sites.

- Spot: badges or chips reading "Passionate", "Quick Learner", "Smart Worker", "Team player", "Result-Oriented".
- Why it reads as generated: adjectives anyone can claim, in place of facts.
- Instead: replace each adjective with one fact a stranger could check.

### TY-02 Tiny uppercase mono labels

Tier: tell. Pack: core. Check: scanner, 2 matches. Named by 5 of 16 reports; highest count 10 of 14 sites.

- Spot: small all-caps labels in a monospace face with wide letter spacing, used for eyebrows and captions rather than code ("PROFILE // ACTIVE").
- Why it reads as generated: a mono face added only for techy small labels, on 10 of 14 sites in one count. One label alone is not the problem; the habit is.
- Instead: labels in the body face at a readable size. A mono face only where real code is shown.

### TY-03 One accent word per headline

Tier: tell. Pack: core. Check: scanner, 3 matches. Named by 5 of 16 reports; highest count 14 of 18 sites.

- Spot: plain headline words, then one word in italic serif, an accent colour or a gradient, in every section title.
- Why it reads as generated: one site had the same accent treatment in 13 headlines. Once is a choice; on every headline it is a template.
- Instead: let the words carry the headline. Colour and italics only where they mean something.

### CO-10 Custom cursor and cursor-following effects

Tier: tell. Pack: core. Check: scanner, 1 match. Named by 4 of 16 reports; highest count 4 of 18 sites.

- Spot: a dot or ring that replaces or follows the cursor, glows or spotlights that track the mouse, cards that tilt toward it, magnetic buttons.
- Why it reads as generated: effects added to make a page feel crafted. They do nothing for the content and nothing on a phone.
- Instead: keep the visitor's own cursor and let the content stay still.

### CP-03 "Hi, I'm" opener

Tier: tell. Pack: personal. Check: scanner, 1 match. Named by 4 of 16 reports; highest count 10 of 14 sites.

- Spot: "Hi, I'm", "Hey, I'm", "Hello, I am" above or before the name, often with a waving hand.
- Why it reads as generated: the default opening line; it spends the first words on a greeting.
- Instead: open with what the owner does, for whom, with what result.

### CL-02 Exact Tailwind default colours

Tier: tell. Pack: core. Check: scanner, 4 different colours. Named by 3 of 16 reports; highest count 7 of 12 sites.

- Spot: four or more colours that are exact Tailwind default swatches, as colour utilities (bg-slate-900, text-sky-600, border-gray-200) or as their exact hex values. A site's own grey scale (`--gray-100`) or another framework's variables do not count.
- Why it reads as generated: stock values nobody picked; one site carried 24 of them.
- Instead: colour comes from the confirmed direction, derived from the owner's world.

### CP-10 The AI's own caution written onto the page

Tier: tell. Pack: core. Check: judgement. Named by 3 of 16 reports; no report counted sites.

- Spot: "Some details have been left out so as not to overstate the work", "exact figures are not given here", "an area still being developed rather than a proven strength".
- Why it reads as generated: the model's hedging about missing facts ends up as copy the owner never wrote.
- Instead: ask the owner for the detail. If there is none, cut the claim and list it under needs-you. Never write the caution onto the page.

### CP-11 One theme punned across every label

Tier: tell. Pack: core. Check: judgement. Named by 3 of 16 reports; highest count 5 of 12 sites.

- Spot: a hobby or favourite colour stretched over every heading, button and footer line, one pun per label.
- Why it reads as generated: the model takes one personal fact and applies it everywhere, down to the footer. One joke would do.
- Instead: a personal idea appears once or twice, where it helps the reader, and the labels say plainly what each section holds.

### CP-12 Boilerplate project bullets

Tier: tell. Pack: core. Check: judgement. Named by 3 of 16 reports; no report counted sites.

- Spot: the same bullets on every project, one template (problem, goals, solution, challenge) for all of them, tutorial clones presented as work, no numbers.
- Why it reads as generated: the model fills each project from one pattern when it has few facts.
- Instead: each project reads: the problem, what was built, the result, and one honest line about what was hard. One unique, sourced fact per project.

### CP-13 Stock product-page phrases

Tier: tell. Pack: product. Check: scanner, 2 different phrases. Counted on 8 test product sites built from a thin prompt: "Start free" on 5, "Simple pricing" on 4, "Everything you need" on 3, "See how it works" on 3.

- Spot: two or more different phrases from this family on one site: "Start free" or "Start for free", "Simple pricing" (also "Simple, transparent pricing"), "Everything you need" (also "..., nothing you don't"), "See how it works", "Up and running in minutes". One phrase alone is fine, and one phrase repeated does not count twice.
- Why it reads as generated: stock product-page phrases that fit any tool; swap the product name and nothing else changes.
- Instead: say what this product does, for whom and what it costs, in the product's own words.

### CO-06 Skill percentage bars

Tier: tell. Pack: personal. Check: scanner, 3 matches. Named by 2 of 16 reports; highest count 6 of 14 sites.

- Spot: bars or rings that score skills or projects in percent.
- Why it reads as generated: a number with no meaning. Nobody can say what 92 percent of a skill is.
- Instead: name what was built with each skill instead of scoring it.

### LA-04 Identical card grids, cards inside cards

Tier: tell. Pack: core. Check: scanner, 3 matches. Named by 2 of 16 reports; highest count 7 of 13 sites.

- Spot: rows of three boxes with the same shape, icon and text layout in section after section; bordered cards nested inside cards. A responsive grid that fits as many cards as the screen allows (auto-fit or auto-fill) does not count on its own.
- Why it reads as generated: the model's default container for any list.
- Instead: lay out each section for its own content, ordered by what matters most, as the confirmed direction sets it.

### LA-05 Too long and too wordy

Tier: tell. Pack: core. Check: scanner, a page over 1,300 words; article pages skipped. Named by 2 of 16 reports; highest count 5 of 14 sites.

- Spot: 1,000 words or more on one page, nine or more screens of scrolling, a CV pasted in whole, near-empty screens between sections.
- Why it reads as generated: the model fills every section it can think of and spaces each one out to a full screen.
- Instead: cut to what a visitor reads in two minutes. One idea per screen. An article page (its main content is a single `<article>`, or its address is a blog or post page) is skipped by the scanner; judge it as an article.

## Soft signs

### CO-14 Extras nobody asked for

Tier: soft. Pack: personal. Check: scanner, 1 match. Named by 7 of 16 reports; highest count 8 of 12 sites.

- Spot: a print CV button, a copy-email button, a theme toggle, an automatic light and dark switch, pop-ups, a second resume view.
- Why it reads as generated: the model adds features to seem thorough; each one is something more to maintain and to break.
- Instead: keep an extra only if the owner asked for it and it does not compete with the content.

### CO-07 Pill shapes on everything

Tier: soft. Pack: core. Check: scanner, 10 matches. Named by 5 of 16 reports; highest count 13 of 14 sites.

- Spot: every chip, button and tag is a pill; one radius on everything; dozens of fully rounded elements.
- Why it reads as generated: rounded corners are now a convention, but how round is a choice; the model makes the same one everywhere.
- Instead: take the radius scale from the confirmed direction; a pill shape only where it means something.

### LA-03 Same section order and page skeleton

Tier: soft. Pack: core. Check: judgement. Named by 5 of 16 reports; highest count 7 of 11 sites.

- Spot: Hero, About, Skills, Experience, Projects, Contact, Footer, in that order; a "Let's talk" button in the menu; "Scroll to explore"; the same mobile menu.
- Why it reads as generated: nobody asked for a different structure, so every site got the same one.
- Instead: the structure the owner set on the Structure screen, in their order, ordered by what is strongest about them.

### CO-12 Formula footer

Tier: soft. Pack: core. Check: scanner, 1 footer. Named by 3 of 16 reports; no report counted sites.

- Spot: "(c) 2026 Name · Role", "built with caffeine and code", "made with love and code", a punny sign-off line.
- Why it reads as generated: the model adds a footer line on its own, the same shape on every site.
- Instead: a plain footer: the owner's name and a way to reach them, or nothing.

### ME-04 Default AI web stack in one giant file

Tier: soft. Pack: core. Check: scanner, 2 different markers. Named by 3 of 16 reports; highest count 6 of 12 sites.

- Spot: React, Vite, Tailwind, Framer Motion and Lucide together; Next.js with Geist; a single HTML file with tens of kilobytes of inline CSS and JavaScript; colour tokens with model-style names.
- Why it reads as generated: the builder tools' default stack and file shape. Fine alone; it adds weight when other signs are present.
- Instead: keep the stack if the owner wants it. Split giant files, and take tokens and components from the confirmed direction.

### MO-03 Animations that loop forever

Tier: soft. Pack: core. Check: scanner, 3 matches. Named by 3 of 16 reports; highest count 5 of 13 sites.

- Spot: animated backgrounds, moving stars or particles, pulsing elements, dozens of animations that never stop.
- Why it reads as generated: the model adds motion to fill the page; some sites ran over a hundred loops.
- Instead: at most two animations loop, and none behind the text.

### CO-11 Scroll progress bar

Tier: soft. Pack: core. Check: scanner, 1 match. Named by 2 of 16 reports; highest count 8 of 18 sites.

- Spot: a thin bar at the top that fills as the page scrolls.
- Why it reads as generated: a default addition on long pages, rarely asked for.
- Instead: leave scroll position to the browser.

### CO-13 Monogram or .dev logo

Tier: soft. Pack: personal. Check: scanner, 1 match. Named by 2 of 16 reports; highest count 7 of 10 sites.

- Spot: initials in a badge as the logo, a "name.dev" wordmark, an initials favicon drawn as inline SVG.
- Why it reads as generated: the model's stand-in when there is no real mark.
- Instead: use the owner's name or real mark, set in the confirmed type.

### MO-04 Film grain or noise overlay

Tier: soft. Pack: core. Check: scanner, 1 match. Named by 2 of 16 reports; highest count 4 of 10 sites.

- Spot: a grain or noise texture laid over the whole page.
- Why it reads as generated: a stock way to add "texture" to a flat design.
- Instead: no texture unless it is part of the confirmed direction.

### CN-06 Hobbies outweigh the work, best content buried

Tier: soft. Pack: personal. Check: judgement. Named by 1 of 16 reports; no report counted sites.

- Spot: hobbies get more space than the work; the strongest project sits below the fold or at the end.
- Why it reads as generated: the model gives every section equal weight and follows its default order instead of the owner's priorities.
- Instead: order and size sections by what is strongest about the owner. Personal interests stay, after the work.

### LA-06 Graph-paper or dot-grid background

Tier: soft. Pack: core. Check: scanner, 1 match. Named by 1 of 16 reports; highest count 8 of 14 sites.

- Spot: faint grid lines or dots behind the whole page.
- Why it reads as generated: a stock "technical" backdrop, on 8 of 14 sites in one count.
- Instead: no background pattern unless it is part of the confirmed direction.

### LA-07 Template product-page order

Tier: soft. Pack: product. Check: scanner, 4 sections in order. On 8 test product sites, each neighbouring pair in this order was counted on 3 or 4.

- Spot: Features, then How it works, then Pricing, then FAQ, in that order, other sections allowed between. Section names are matched loosely ("How", "Plans", "Frequently asked questions", "Questions").
- Why it reads as generated: the model's default skeleton for any software product, ahead of what a visitor needs to decide.
- Instead: order the page by what a visitor needs to decide, not by the template.

### CL-03 Stock indigo as the brand colour

Tier: soft. Pack: product. Check: scanner, 1 match. Counted on 3 of 8 test product sites.

- Spot: #4f46e5 (Tailwind indigo-600) as the main brand colour: set as a primary, brand or accent custom property, used as a button or link colour or as bg-indigo-600 or text-indigo-600, or used 3 or more times in one stylesheet.
- Why it reads as generated: the default "product blue-violet" nobody picked.
- Instead: the brand colour comes from the confirmed direction, not from the default.

### IN-01 Same top navigation bar on every AI-built site

Tier: soft. Pack: core. Check: judgement. Added after the 16 reports, which do not name it.

- Spot: a bar fixed or stuck to the top of the screen, translucent with a backdrop blur and a hairline border under it, an initials badge at the left, section links, one call-to-action button at the right. In its loudest form it floats as a pill-shaped capsule with pill-shaped links inside, sometimes docked at the bottom of the screen instead.
- Why it reads as generated: of 20 AI-built sites we counted, 19 have a fixed or sticky top bar, 15 give it a translucent blurred background, 7 put an initials badge at its left, and 4 float it as a pill-shaped capsule with pill-shaped links inside. The same bar appears whichever AI tool built the site.
- Instead: keep navigation, because visitors expect it, but let the confirmed direction set how it looks and behaves. No scanner rule, because the look is assembled across several style rules and a plain sticky bar is a convention; its parts are caught by CO-04, CO-07 and CO-13, and a reader judges the whole.

## Keep

These stay. They are never reported as slop and never removed in a rebuild.

### KP-01 Accessibility basics

Tier: keep. Pack: core. Check: judgement. Named by 2 of 16 reports; highest count 10 of 10 sites.

- Spot: reduced-motion support, skip links, fluid type sizes with `clamp()`.
- Why it is common: the model adds these by default. Reports flagged them as AI-made, but they help real visitors and say nothing bad about the site.
- Instead: keep them, and keep them working after the rebuild.

**Conventions that stay**, because visitors expect them:

- **Accessibility basics:** reduced motion respected, skip links, readable sizes, alt text, visible focus, enough contrast.
- **A clear hero:** the first screen says who this is and what they do. Clear is kept; the formula in LA-02 is not.
- **Rounded corners, soft shadows and background gradients:** ordinary design tools, kept or used as the confirmed direction says and never removed merely for looking AI-made. Only the overdone forms are signs: pills on everything (CO-07), coloured glows and blurred blobs (CL-01, CO-04), and gradient text (TY-04).
- **A working contact route:** a mail link, or a form that really sends (FN-01).
- **Clear navigation:** visitors expect a way to move around; only its default look is a sign (IN-01).
- **One personal feature that is really the owner's** and does not stand in front of the content (CO-09).
