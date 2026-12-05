# Committed layers

`rev1-to-rev0.p1mod` turns a Rev 1 disc into the Rev 0 disc the translation
patches: it rewrites the files that differ and carries the Rev 0 layout
(every file's place, the name table and the sectors the layout itself
occupies), so the converted disc is the retail Rev 0 disc byte for byte. It
is built from the two retail discs, which never change, so it is the same file
every time and lives here instead of being rebuilt: the release copies it into
`dist/patches/` beside the mods, and the web patcher fetches it by name when
the disc is Rev 1. It is not a mod, so `manifest.tsv` has no row for it.

The conversion makes the disc longer, which a PPF cannot do, so a Rev 1 PPF is
built against the converted disc: the web patcher writes the un-modded Rev 0
disc (plain name and cue) and the PPF beside it.

Regenerate it (only if the discs or the layer format change):

    python tools/build_rev1_patch.py

Check that it still matches the two discs:

    python tools/build_rev1_patch.py --check
