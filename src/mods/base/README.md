# Base: battle mark art

`images.tsv` puts the WEAK and RESIST words on the battle mark page, the
texture the damage digits and MISS are drawn from (B/BF.BIN, item 7 of every
field chunk; `src/injection/formats/battlesheet.py`). The `affinity-marks`
option shows them over a hit's damage number
(`asm/slps_005.00/affinity_marks.asm`).

| file | slot on the page | drawn |
|---|---|---|
| `assets/weak.png` | 64x8 at u 0x80, v 0xF8 | over the number when a hit lands on a weakness |
| `assets/resist.png` | 64x8 at u 0xC0, v 0xF8 | over the number when a hit is resisted |

Each PNG is exactly 64x8 and is drawn centred over the digits, its top row 13
pixels above their centre. It is drawn with the digits' own palette, so every
pixel is either transparent or one of its colours (`assets/palette.png`,
left to right):

| colour | RGB |
|---|---|
| transparent | alpha 0 |
| white (the letters) | 255, 255, 255 |
| outline | 0, 0, 8 |
| orange | 255, 165, 0 |
| black | 0, 0, 0 |

Any other colour or partial alpha stops the build (the game keeps 5 bits a
channel, so 248 and 255 are the same white).

`assets/miss.png` (32x8) and `assets/digits.png` (0-9, 8x8 each) are the
retail MISS word and damage digits, cut from the same texture, to copy the
style from: white letters with the outline colour around them.

The art is packed into the page when the disc is built: item 7 is re-encoded
and moved up into room the retail streams waste. If the art needs more room
than a chunk has, the build stops and says how many bytes it is over.

`python src/pipeline/image_replacements.py export base --output DIR` writes
the two slots as they are on a disc.
