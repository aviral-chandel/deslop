# Deslop report: <site name>

Run mode: <full | audit only | directions only>
Site type: <personal | business | product | other>
Rebuilt in: <folder> (<say here if this is a new folder saved from a web address>)
Originals: `.deslop/before/` (<number> files, from the `backup` command; leave this line out when nothing was changed)
Before the craft step: `.deslop/before-craft/` (<number> files; full runs only)
Date: <date>
Business-specific checks: <business sites only: these rest on a sample of 8 test sites, so this run relies on the core rules>

## Removed

Findings taken out, by catalogue ID, with counts before and after.

| ID | Title | Tier | Before | After |
|---|---|---|---|---|
| <ID> | <title> | <tier> | <count> | <count> |

## Kept

Anything left that the scan flagged or that was the owner's own, and why.

- <ID or element>: <reason>. Owner override logged in `.deslop/decision-log.md`: <yes | no>.

## Needs you

Open facts and files the rebuild could not supply. Copied from `.deslop/needs-you.md`.

- <element> on <page>: needs <fact or file>.

## Direction

- Picks: <axis>: <pick> (from card <id>) for each axis
- Loud axes: <list or none>
- Locked axes: <list or none>
- Kept axes: <list or none>
- Seed: <seed>
- Accent: <hue>, from <the owner's answer or reference | `accent_hue`, drawn because no source was named>
- References used: <link or file>: <what was taken from it>

## Craft

Full runs only: what step 8 added on top of the rebuild, without asking the owner anything more.

- The idea: <label of the chosen big idea>, made from <the anchor, proof or reference it was filled with>. <One sentence on how it shows: the first screen, the section built around it, the thread through the rest.>
- Why it won: <the reviewer's reason from `concept_pick`>. Trials: <concept ids>. <Say if the third idea was tried, and if the review was Claude's own or made without screenshots.>
- Details:

| Detail | Where | Tied to | How it differs from the copy-paste version |
|---|---|---|---|
| <label> | <selector or plain place> | <anchor, proof or reference> | <differs_from_generic> |

- Not built: <detail: reason, and the spare that took its place | none>
- Reworked giveaways: <ID: how it differs from the generic version | none> (two at most)
- Review scores:

| Round | Design | Usability | Creativity | Content |
|---|---|---|---|---|
| 1 | <n> | <n> | <n> | <n> |
| 2 | <n> | <n> | <n> | <n> |

- Still under 7: <criterion: what the reviewer said would lift it | none>
- What you can say: "tone it down" takes the loud details out first, then the moving ones, and keeps the idea. "Undo the craft step" puts the site back as it was before this step, from `.deslop/before-craft/`.

## Before and after

| Tier | Before | After |
|---|---|---|
| broken | <count> | <count> |
| tell | <count> | <count> |
| soft | <count> | <count> |

Pages not touched: <list or none>
Checked at 390, 768 and 1440 px: <yes | no, with what failed>
Checked with scripts off and with reduced motion: <yes | no, with what failed>
`craft.py verify`: <exit 0 | the problems it printed>
Facts compared (`content-check.json`): <ok | what is not ok | each link, email or phone that went with a section the owner cut, by name, with the section>
Judgement patterns, one line each by ID: <ID: how it was checked>
