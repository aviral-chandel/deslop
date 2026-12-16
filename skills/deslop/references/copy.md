# Copy

How Claude rewrites the words of the site. Words come first: rewrite them before the look is touched, from the owner's facts in `intake.json` (`subject`, `proof`, `anchors`, `brief`).

## The method

1. **Swap test, every sentence.** Ask whether the line would still work with another person's name on it (for a business, a competitor's logo). If it would, rewrite it from the proof list or cut it.
2. **Hero, one checkable sentence.** It says what the owner does, for whom, and with what result. A stranger could check each part. Take the parts from `subject.one_line`, `subject.audience` and one `proof` entry.
3. **Each project or service, four parts in this order.** The problem, what was built (or done), the result, and one honest line about what was hard. Every project carries at least one fact with a source in `proof`. Two projects never share the same bullets.
4. **Adjectives become facts or go.** Replace each adjective with a number, a name, a date or a place the owner gave. If there is no fact, delete the adjective and keep the plain noun.
5. **The closing line is the owner's own, or nothing.** Use a line the owner wrote or approved. Otherwise the page ends on the contact details.
6. **Personal anchors appear once or twice**, where they help the reader. Labels say plainly what each section holds.
7. **Hyphens only.** No em dashes and no en dashes. Ranges use "to" or a hyphen; sentences use a comma, a colon or a full stop.
8. **Keep the owner's voice.** Where the current copy is plainly the owner's own, leave it. Check `intake.must_keep` and the `brief` before cutting.

## When a fact is missing

- Cut the element that needs it (the claim, the stat, the project line, the testimonial).
- Add one line to `.deslop/needs-you.md` naming the element, the page and the fact needed.
- Never invent the fact. Never leave a placeholder such as "Lorem ipsum", "TBD" or "[your result here]". Never write the skill's own caution onto the page (CP-10).
- A number with no `source` in `proof` does not go on the site.

## Phrase families

Each family is rewritten by the method above. Examples quote the giveaway only.

| ID | Family | Giveaway | Instead |
|---|---|---|---|
| CP-01 | Closing invitation | "Let's build something", "Have a project in mind?" | The owner's own line, or end on contact details. |
| CP-02 | "Turning X into Y" tagline | "Turning ideas into meaningful products" | What the owner did and what changed because of it. |
| CP-03 | Greeting opener | "Hi, I'm" before the name | Open with what the owner does, for whom, with what result. |
| CP-04 | Candid intensifier | "tools that actually work" | Cut the word; say who uses it and how it is known. |
| CP-05 | Buzzwords | scalable, seamless, end-to-end, passionate, robust, cutting-edge, leverage, proven track record | What was done, for whom, with what result, in plain words. |
| CP-06 | Rule-of-three slogans, two-beat fragments | "Focused. Driven. Reliable.", "Two apps. Launched." | Full sentences that say something checkable. |
| CP-07 | Em dashes | long dashes in sentences and date ranges | Comma, colon, full stop; ranges with "to" or a hyphen. |
| CP-08 | Self-praise badges | "Quick Learner", "Team player" | One checkable fact per adjective. |
| CP-09 | Slogan hero that survives a name swap | a hero line that fits any other person or competitor | Rewrite from proof or cut. |
| CP-10 | The AI's own caution on the page | "exact figures are not given here" | Ask the owner. If no fact, cut the claim and list it in `needs-you.md`. |
| CP-11 | One theme punned on every label | a hobby joke on each heading and the footer | One or two uses; plain labels elsewhere. |
| CP-12 | Boilerplate project bullets | the same problem / goals / solution / challenge on every project, no numbers | Problem, what was built, result, one honest hard line, one sourced fact. |

Related, outside the CP family:

- **LA-05 Too long.** Cut to what a visitor reads in two minutes: under 1,300 words a page, one idea per screen. A whole CV pasted in is cut to the strongest items.
- **CN-04 Dates that contradict.** Every year count matches the dates listed. Where dates are unknown, ask the owner.
- **CN-05 Decoration posing as data.** Coordinates, "FIG. 01", fake timings go. One real artefact per piece of work, labelled honestly, or say less and list it in `needs-you.md`.

## Before writing, check

- [ ] Every sentence passed the swap test, or was rewritten from `proof`, or was cut.
- [ ] The hero names what, for whom and the result.
- [ ] Each project has problem, built, result, one hard line.
- [ ] No adjective stands without a fact.
- [ ] The page ends on the owner's line or the contact details.
- [ ] Every cut for a missing fact has a line in `.deslop/needs-you.md`.
