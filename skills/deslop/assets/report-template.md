# Deslop report: <site name>

Run mode: <full | audit only | directions only>
Site type: <personal | business | product | other>
Rebuilt in: <folder> (<say here if this is a new folder saved from a web address>)
Originals: `.deslop/before/` (<number> files, from the `backup` command; leave this line out when nothing was changed)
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

## Before and after

| Tier | Before | After |
|---|---|---|
| broken | <count> | <count> |
| tell | <count> | <count> |
| soft | <count> | <count> |

Pages not touched: <list or none>
Checked at 390, 768 and 1440 px: <yes | no, with what failed>
Facts compared (`content-check.json`): <ok | what is not ok | each link, email or phone that went with a section the owner cut, by name, with the section>
Judgement patterns, one line each by ID: <ID: how it was checked>
