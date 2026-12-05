"""The battle mark page in B/BF.BIN: where the field marks (the damage digits,
MISS, and the patch's WEAK and RESIST) are drawn from.

B/BF.BIN starts with a u16 sector table, one entry per field chunk and one for
the file's end. A chunk is loaded at 0x80140000 and starts with 22 pointers;
items 6 and 7 are packed TIMs (btlpack) that BTLP's entry uploads into texture
page 0x1F: item 6 at rows 0..127 with the seven palettes at CLUT slot 0x20,
item 7 at rows 128..255 (rev-1 entry.c, BtlUploadPackedTim). Every chunk
carries the same two images.

The marks are drawn with item 6's first palette (BtlSpawnHitNumber gives a
still number, and MISS, CLUT slot 0x20), so art placed on the page is mapped
to that palette. Item 6 is also the battle small-font page, which btlfont.py
owns and re-encodes in place; art goes on item 7's half only (rows 128..255).
Placing it re-encodes item 7 with the optimal encoder and moves it up to just
after item 6's stream as it stands: the retail item 7 stream is about 300
bytes longer than it needs to be, btlfont's item 6 frees about 230 more, and
that is the room the art takes. Item 8 and everything after it stay where
they are.
"""
from __future__ import annotations

from dataclasses import dataclass
import struct
from typing import Final

import btlpack

SECTOR: Final = 2048
LOAD: Final = 0x80140000
POINTERS: Final = 22
UPPER: Final = 6                 # rows 0..127 and the palettes
LOWER: Final = 7                 # rows 128..255
AFTER: Final = 8
HALF_ROWS: Final = 128
PAGE_WIDTH: Final = 256
MARK_PALETTE: Final = 0          # CLUT slot 0x20


@dataclass(frozen=True)
class Placement:
    """Art for the page: palette indices, row by row, at (u, v)."""
    u: int
    v: int
    width: int
    height: int
    indices: bytes


@dataclass(frozen=True)
class Sheet:
    upper: bytes                 # item 6, a whole TIM
    lower: bytes                 # item 7


def chunks(data: bytes) -> list[tuple[int, int]]:
    """(start, end) byte offsets of every chunk."""
    total = len(data) // SECTOR
    starts: list[int] = []
    for (value,) in struct.iter_unpack('<H', data[:SECTOR]):
        starts.append(value)
        if value == total:
            break
    else:
        raise ValueError('BF.BIN sector table has no end entry')
    return [(a * SECTOR, b * SECTOR) for a, b in zip(starts, starts[1:])]


def _items(chunk: bytes) -> tuple[int, ...]:
    return struct.unpack_from(f'<{POINTERS}I', chunk, 0)


def read(chunk: bytes) -> Sheet:
    p = _items(chunk)
    return Sheet(btlpack.decode(chunk, p[UPPER] - LOAD)[0],
                 btlpack.decode(chunk, p[LOWER] - LOAD)[0])


def read_all(data: bytes) -> Sheet:
    """The page every chunk carries; refuses a file whose chunks differ."""
    sheets = {read(data[a:b]) for a, b in chunks(data)}
    if len(sheets) != 1:
        raise ValueError(f'BF.BIN chunks carry {len(sheets)} different mark pages')
    return sheets.pop()


def _pixels_at(tim: bytes) -> tuple[int, int]:
    """(offset of the pixel rows, bytes per row) of a 4bpp TIM with a CLUT."""
    if struct.unpack_from('<II', tim, 0) != (0x10, 0x08):
        raise ValueError('mark page is not a 4bpp TIM with a palette')
    image = 8 + struct.unpack_from('<I', tim, 8)[0]
    width, height = struct.unpack_from('<2H', tim, image + 8)
    if width * 4 != PAGE_WIDTH or height != HALF_ROWS:
        raise ValueError('mark page half is not 256x128')
    return image + 12, width * 2


def palette(sheet: Sheet) -> tuple[int, ...]:
    """The 16 colours the marks are drawn with."""
    return struct.unpack_from('<16H', sheet.upper, 20 + 32 * MARK_PALETTE)


def region(sheet: Sheet, u: int, v: int, width: int, height: int) -> bytes:
    """Palette indices of a rectangle of the page, row by row."""
    out = bytearray()
    for y in range(v, v + height):
        tim = sheet.upper if y < HALF_ROWS else sheet.lower
        at, stride = _pixels_at(tim)
        row = at + (y % HALF_ROWS) * stride
        out += bytes((tim[row + x // 2] >> (4 * (x & 1))) & 15 for x in range(u, u + width))
    return bytes(out)


def place(sheet: Sheet, art: list[Placement]) -> Sheet:
    halves = [bytearray(sheet.upper), bytearray(sheet.lower)]
    for piece in art:
        if piece.u < 0 or piece.v < HALF_ROWS or piece.u + piece.width > PAGE_WIDTH \
                or piece.v + piece.height > 2 * HALF_ROWS:
            raise ValueError('mark art falls outside item 7 (rows 128..255 of the page)')
        if len(piece.indices) != piece.width * piece.height or max(piece.indices, default=0) > 15:
            raise ValueError('mark art is not 4bpp indices of its size')
        tim = halves[piece.v >= HALF_ROWS]
        at, stride = _pixels_at(bytes(tim))
        for y in range(piece.height):
            row = at + ((piece.v + y) % HALF_ROWS) * stride
            for x in range(piece.width):
                b = row + (piece.u + x) // 2
                shift = 4 * ((piece.u + x) & 1)
                tim[b] = (tim[b] & ~(15 << shift)) | piece.indices[y * piece.width + x] << shift
    return Sheet(bytes(halves[0]), bytes(halves[1]))


def _lower_room(chunk: bytes) -> tuple[int, int]:
    """Where item 7 can start (word aligned after item 6's stream as it
    stands) and where item 8 starts, as chunk offsets."""
    p = _items(chunk)
    upper = p[UPPER] - LOAD
    return (upper + btlpack.decode(chunk, upper)[1] + 3) & ~3, p[AFTER] - LOAD


def write(data: bytes, sheet: Sheet, packed_lower: bytes | None = None) -> bytes:
    """Every chunk with `sheet`'s lower half packed in place of its item 7;
    item 6 is left as it stands. `packed_lower` is that half already packed
    (a caller's cache of the optimal encoder, which takes seconds); it must
    unpack to the half."""
    lower = btlpack.encode(sheet.lower) if packed_lower is None else packed_lower
    if packed_lower is not None and btlpack.decode(packed_lower)[0] != sheet.lower:
        raise ValueError('the packed lower half does not unpack to the sheet\'s')
    out = bytearray(data)
    for a, b in chunks(data):
        first, end = _lower_room(data[a:b])
        if len(lower) > end - first:
            raise ValueError(f'battle mark art needs {len(lower) - (end - first)} more bytes '
                             'than item 7 of a BF.BIN chunk has')
        out[a + first:a + end] = lower + bytes(end - first - len(lower))
        p = list(_items(data[a:b]))
        p[LOWER] = LOAD + first
        struct.pack_into(f'<{POINTERS}I', out, a, *p)
    return bytes(out)
