# Full fusion preview (`--mods=full-fusion-preview`)

The fusion result page shows the Persona as it will come out: the skill an
offered item or the fusion itself adds in the seventh row, and the stats and
magic with every bonus counted.

## What retail showed

The result page (`FusePersonaDraw`, ADV `0x8009F8E8`) draws the result's
definition: six skills, a rule in the seventh row, the definition's stats and
magic. What a fusion adds lands only when `FuseExecute` (`0x8009FFCC`) builds
the record:

- the pair's bonus (`FuseApplyBonus`, `0x800A0C5C`): by the two arcanas'
  groups, +20 magic attack and +5 on the highest stat, every stat a point up
  or down, and a skill inherited from a source in the seventh slot;
- an offered item's bonus (`FuseItemBonus`), when the fusion's flag is set:
  magic attack and defence, a stat, or a skill in the seventh slot (it
  replaces an inherited one).

## What the page does now

`adv.asm` runs those steps before the page is drawn. It borrows a free
Persona record (`PersonaFindFree`), saves it, fills it (`PersonaFill`), adds
the pair's bonus, adds the item's bonus exactly as `FuseExecute` does, and
clamps the stats the same way. The stats, magic and seventh skill go into a
copy of the definition, the record gets its saved bytes back, and the retail
page draws the copy with seven skill rows. `DrawSpellName` draws retail's rule
in the seventh row when it stays empty.

Not shown:

- a random item's bonus: it is rolled again when the fusion runs;
- accidents: they are decided when the fusion runs.

With no free record (`FuseExecute` would have none either), the page shows
the definition with an empty seventh row.

## Where it lives

Every caller passes `built = 0`, so the page's built-record half
(`0x8009FC74..0x8009FF80`) is never run. The preview's code takes its start,
up to latin-alphabet's `ADV_FUSE_SITE_B` (`0x8009FE38`), which stays
untouched. Its data (the definition copy and the saved record) takes the end,
from `0x8009FE84`.
