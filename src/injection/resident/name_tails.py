"""Full-length item/demon names: record heads and per-overlay tail banks.

The ten-byte record field holds the head; longer names continue in tail
bank entries ordered by id (pack_bank: a literal [len][glyphs...], or a
two-byte reference to glyphs an earlier literal holds). A has-tail bitmap
determines which ids consume entries. Each overlay carries its own banks and copy helpers.
The helpers produce an FF-terminated name in the shared 21-byte scratch:
at most 20 glyphs plus the terminator. Assembly placement guards bound the
bank and helper block in each overlay.

Names come only from canonical SLPS_005.00 rows. Family capacities are
shared with their builders; this module never truncates wording.
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
import toolpath  # noqa: E402,F401  (every tool folder on sys.path)
import toolbelt  # noqa: E402
import items     # noqa: E402
import demons     # noqa: E402
import skills     # noqa: E402
import slps       # noqa: E402

ROOT = toolbelt.ROOT
REL = 'SLPS_005.00'
NL = chr(10)

ITEM_MAXLEN = items.MAXLEN
DEMON_MAXLEN = demons.MAXLEN


def item_rows():
    """[(id, en)] in id order (id 1-based: the record the game draws)."""
    out = []
    it0 = slps.IT_FIRST - slps.BASE
    for r in toolbelt.merged_rows(REL):
        pos = int(r['pos'], 16)
        if not (it0 <= pos < it0 + slps.IT_STRIDE * slps.IT_COUNT):
            continue
        if (pos - it0) % slps.IT_STRIDE:
            continue
        t = (r.get('en') or '').strip()
        if t:
            out.append(((pos - it0) // slps.IT_STRIDE + 1, t))
    return sorted(out)


def demon_rows():
    """[(id, en)] in id order (id 1-based)."""
    out = []
    for k, a, _ja in demons.records():
        for r in toolbelt.merged_rows(REL):
            if int(r['pos'], 16) == a - slps.BASE:
                t = (r.get('en') or '').strip()
                if t:
                    out.append((k, t))
                break
    return sorted(out)


REF_FLAG = 0x80
REF_MAX_LEN = 15          # four bits of the reference's first byte
REF_MAX_DIST = 0x7FF      # its other three bits and the second byte
LITERAL_MAX = 0x7F


def pack_bank(tails: list[bytes]) -> bytes:
    """The tail bank for `tails` (one per has-tail record, in id order).

    A tail whose glyphs an earlier literal already holds becomes a two-byte
    reference, 1 LLLL DDD / DDDDDDDD: L glyphs starting D bytes back from the
    reference's second byte (item_names.asm walks and copies it); any other
    tail is a literal, its length then its glyphs. Many tails repeat
    (-nk, -ad, -ll), so the bank is about a fifth smaller."""
    out = bytearray()
    literals: list[tuple[int, int]] = []      # glyph runs of the literals so far
    for tail in tails:
        target = None
        if 2 <= len(tail) <= REF_MAX_LEN:
            for start, end in reversed(literals):       # nearest first
                hit = bytes(out[start:end]).rfind(tail)
                if hit >= 0:
                    target = start + hit
                    break
        distance = len(out) + 1 - target if target is not None else None
        if distance is not None and distance <= REF_MAX_DIST:
            out += bytes((REF_FLAG | len(tail) << 3 | distance >> 8, distance & 0xFF))
            continue
        if not 1 <= len(tail) <= LITERAL_MAX:
            toolbelt.fail(f'name_tails: a {len(tail)}-glyph tail does not fit a bank entry')
        out.append(len(tail))
        literals.append((len(out), len(out) + len(tail)))
        out += tail
    if unpack_bank(bytes(out), len(tails)) != tails:
        toolbelt.fail('name_tails: tail bank does not read back')
    return bytes(out)


def unpack_bank(bank: bytes, count: int) -> list[bytes]:
    """The tails a bank holds, read the way item_names.asm reads them."""
    out = []
    at = 0
    for _ in range(count):
        head = bank[at]
        if head & REF_FLAG:
            back = (head & 7) << 8 | bank[at + 1]
            start = at + 1 - back
            out.append(bytes(bank[start:start + (head >> 3 & 15)]))
            at += 2
        else:
            out.append(bytes(bank[at + 1:at + 1 + head]))
            at += 1 + head
    return out


def split(name, field, maxlen, what):
    """(head glyphs, tail glyphs) - the record's 10 + the rest. Refuses
    only what the destination truly cannot hold."""
    b = items.encode(name)            # the small-font glyphs, no length cap
    if len(b) > maxlen:
        toolbelt.fail(f'name_tails: {what} {name!r} is {len(b)} glyphs '
                      f'(max {maxlen})')
    return b[:field], b[field:]


def build_battle_data():
    """The same item tail format and helper, in the battle-owned data gap."""
    import etext
    rows = item_rows()
    bits = bytearray((slps.IT_COUNT + 7) // 8)
    english = bytearray((slps.IT_COUNT + 8) // 8)
    tails = []
    for ident, text in rows:
        english[ident // 8] |= 1 << (ident % 8)
        _, tail = split(text, items.FIELD, ITEM_MAXLEN, f'item {ident}')
        if tail:
            bits[(ident - 1) // 8] |= 1 << ((ident - 1) % 8)
            tails.append(tail)
    bank = pack_bank(tails)
    def byte_lines(blob):
        return '\n'.join('    .byte ' + ', '.join(f'0x{x:02x}' for x in blob[i:i + 16])
                         for i in range(0, len(blob), 16))
    data = (' .org BTLP_NAME_DATA_ADDR\nitem_tail_bank_btlp:\n' + byte_lines(bank)
            + '\nitem_tail_bits_btlp:\n' + byte_lines(bits)
            + '\nbtl_result_item_english:\n' + byte_lines(english)
            + '\nbtl_name_data_end:\n.if . > BTLP_NAME_DATA_END\n'
              '    .error "battle name data reaches sound-work buffer"\n.endif\n')
    toolbelt.write_asm(os.path.join(ROOT, 'build', 'name_data_btlp.asm'), 'name_tails', data)
    source = open(os.path.join(ROOT, 'src/mods/latin-alphabet/asm/slps_005.00/item_names.asm')).read()
    source = source[source.index('item_name_copy:'):source.index(';; a0 = destination (21 bytes), a1 = demon')]
    # The three battle callers have no live t0-t3 across this call. Remove
    # only the shared helper's callee-preservation frame; its copy and tail
    # traversal remain the same. Guard the transformation against source drift.
    prologue = source[source.index('    addiu   sp, sp, -0x10'):source.index('    move    t0, a0')]
    epilogue = source[source.index('    lw      t0, 0x0C(sp)'):source.index('    jr      ra')]
    if prologue.count('\n') != 5 or epilogue.count('\n') != 4:
        toolbelt.fail('battle item helper: unexpected shared register-save frame')
    source = source.replace(prologue, '', 1).replace(epilogue, '', 1)
    source = source.replace('    addiu   sp, sp, 0x10', '    nop', 1)
    for label in ('item_name_copy', 'name_copy_body', 'item_tail_bank', 'item_tail_bits'):
        source = re.sub(rf'\b{label}\b', label + '_btlp', source)
    toolbelt.write_asm(os.path.join(ROOT, 'build', 'item_name_copy_btlp.asm'), 'name_tails', source)


def build():
    items_ = item_rows()
    dems = demon_rows()
    item_entries, item_map = [], {}
    for i, t in items_:
        head, tail = split(t, items.FIELD, ITEM_MAXLEN, f'item {i}')
        if not tail and len(head) < items.FIELD:
            continue                    # its own field holds it (FF-terminated)
        item_map[i] = (head, tail)
        if tail:
            item_entries.append((i, len(tail)))
    dem_entries = []
    for k, t in dems:
        head, tail = split(t, demons.FIELD, DEMON_MAXLEN, f'demon {k}')
        if tail:
            dem_entries.append((k, len(tail)))
    # the bitmaps: one bit per id, set when the name has a tail
    ibits = bytearray((slps.IT_COUNT + 7) // 8)
    for i, _ln in item_entries:
        ibits[(i - 1) // 8] |= 1 << ((i - 1) % 8)
    dbits = bytearray((demons.COUNT + 7) // 8)
    for k, _ln in dem_entries:
        dbits[(k - 1) // 8] |= 1 << ((k - 1) % 8)

    item_bytes = pack_bank([item_map[i][1] for i, _ln in item_entries])
    dem_map = dict(dems)
    dem_bytes = pack_bank([split(dem_map[k], demons.FIELD, DEMON_MAXLEN, f'demon {k}')[1]
                           for k, _ln in dem_entries])
    out = []
    out.append(';; generated by tools/name_tails.py build - do not edit')
    out.append(';; tails of over-10-glyph item/demon names (pack_bank), id order,')
    out.append(';; each id in its family\'s has-tail bitmap')
    out.append('item_tail_bank:')
    for j in range(0, len(item_bytes), 16):
        out.append('    .byte ' + ', '.join(f'0x{x:02X}' for x in item_bytes[j:j + 16]))
    out.append('demon_tail_bank:')
    for j in range(0, len(dem_bytes), 16):
        out.append('    .byte ' + ', '.join(f'0x{x:02X}' for x in dem_bytes[j:j + 16]))
    out.append('item_tail_bits:')
    for j in range(0, len(ibits), 16):
        out.append('    .byte ' + ', '.join(f'0x{x:02X}' for x in ibits[j:j + 16]))
    out.append('demon_tail_bits:')
    for j in range(0, len(dbits), 16):
        out.append('    .byte ' + ', '.join(f'0x{x:02X}' for x in dbits[j:j + 16]))
    body = NL.join(out) + NL
    # one copy per overlay: the full-name block rides each overlay's
    # extension (read only while that overlay is the live one; the game's
    # BSS above the main image is wiped at boot, so nothing build-time can
    # be resident any more)
    item_src = open(os.path.join(ROOT, 'src', 'mods', 'latin-alphabet', 'asm', 'slps_005.00', 'item_names.asm')).read()
    # Each overlay owns its scratch: replace the resident helper's buffer
    # label and let the overlay wrapper place the zero-filled storage.
    item_src = item_src.split('\nname_scratch:')[0]
    labels = ('item_tail_bank', 'demon_tail_bank', 'item_tail_bits',
              'demon_tail_bits', 'item_name_copy', 'demon_name_copy', 'name_copy_body')
    for ovl in ('adv', 'dng', 's2d'):
        asm = body
        for label in labels:
            asm = re.sub(rf'\b{label}\b', f'{label}_{ovl}', asm)
        toolbelt.write_asm(os.path.join(ROOT, 'build', f'name_tails_{ovl}.asm'),
                           f'name_tails_{ovl}', asm)
        # the copy helpers read this overlay's own banks
        item_asm = re.sub(r'\b(name_scratch)\b', f'sf_name_scratch_{ovl}', item_src)
        for label in labels:
            item_asm = re.sub(rf'\b{label}\b', f'{label}_{ovl}', item_asm)
        toolbelt.write_asm(os.path.join(ROOT, 'build', f'item_names_{ovl}.asm'),
                           f'item_names_{ovl}', item_asm)
    used = len(item_bytes) + len(dem_bytes) + len(ibits) + len(dbits)
    print(f'name_tails: {len(item_entries)} item tails ({len(item_bytes)} B), '
          f'{len(dem_entries)} demon tails ({len(dem_bytes)} B), '
          f'{used} B x 3 overlay copies')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    {'build': build}[sys.argv[1] if sys.argv[1:] else 'build']()
