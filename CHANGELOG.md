# Changelog

All notable changes to this project are listed here.

## 2.0.0

- A new step, Craft. After the rebuild, the skill draws one big idea and a set of
  details (lettering, layout, motion, hover, pictures, finishing touches) from a
  new library, by the answers you already gave in the taste quiz. It asks you
  nothing new. Claude builds the top of your home page two ways, a fresh reviewer
  picks the stronger, then Claude carries it through the site. The reviewer scores
  the page twice on design, ease of use, creativity and content, and Claude fixes
  the weakest spots in between.
- The award-site template is treated like the AI giveaways: no loading counter,
  no circle chasing the mouse, no letter-by-letter headings everywhere, no
  scrolling that fights the wheel.
- A counted giveaway may stay when it is reworked for you (a line of your real
  client names that moves only as you scroll, say), two at most.
- New checks: everything still shows with scripts off, motion respects reduced
  motion, nothing loops forever, the mouse pointer is never hidden, and the craft
  adds no more than 30 KB of script.
- The site as it was before the craft step is kept, so you can undo it.

## 1.0.0

First public release.

- The `deslop` skill: counts the marks that make a website look AI-built, runs a
  taste quiz and a moodboard stepper with the site owner, explores outside
  references, then rebuilds the look and the words.
- Three modes: full run, audit only, and directions only.
- Packaged as a Claude Code plugin and a one-plugin marketplace.
