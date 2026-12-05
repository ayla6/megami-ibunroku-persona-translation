"""Report generated rows whose stored source does not say the row's Japanese.

`translation/generated/**` is DERIVED data: every row's `psp` names the
PSP-US unit its wording came from, and `port_lastresort.renorm_generated`
re-reads that unit on every run. That makes a row's provenance stable but not
CERTIFIED: the pointer is only ever re-read, never re-JUSTIFIED, so a row
written by an older pairing (a bank whose two builds order it differently,
paired one slot off) keeps its wording forever - a re-derivation from the same
pointer reproduces the same wrong line, and the porter that would have got it
right no longer claims the position, so nothing overwrites it.

This asks the pair map the other way round: the pointer's Japanese twin must
say what the row's Japanese says. Where it does not, the row is carrying a
neighbouring line's English.

Two pairings the twin text cannot judge are checked too:

  * a row taken from a BLOB (one PSP record packing short lines, each ended
    by <FFF5>) is judged by the piece it took, not the whole record: the
    piece whose English the row ships, against the same piece of the
    blob's Japanese twin (the one JP record with as many pieces that holds
    every such row's Japanese);
  * rows that say the SAME Japanese (every member's 'スペルカード！') all
    match any of their twins, so they are judged by ORDER: within one PSP
    file, a bank's rows run against the PSP in one direction, and a set of
    identical lines must take its sources in that direction too.

READ ONLY. It prints; it never writes a table. Withdrawing a row is a data
decision (`toolbelt.unport`) and belongs to whoever owns the wording.

usage: pair_audit.py [rel ...]        (default: every rel with a generated table)
"""
import difflib
import os
import re
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import toolpath  # noqa: E402,F401  (every tool folder on sys.path)
import toolbelt  # noqa: E402
import match_jp  # noqa: E402

CODE = re.compile(r'<FF[0-9A-Fa-f]{2,4}>')
LABEL = re.compile(r'^\s*(?:<FF1B>[^<]{1,24}<FF03>|[^<>：:<]{1,14}[：:])')
PUNCT = re.compile(r'[\s\u3000、。，．,.!?！？:：;；…‥・「」『』\u201c\u201d\u2019\'"'
                   r'()（）＞＜\[\]〜~ー\-－÷×※☆★◆◇○●△□♥♠♣]')
SAME = 0.7                      # a reworded line still shares this much kana


def core(text):
    """The line as comparable Japanese: no label, no codes, no punctuation.

    The two builds spell the same line differently on purpose (the PSP adds
    its own punctuation, wraps a name in <FF1B>..<FF03>, keeps a glitch cell
    before the wording), so what is compared is the CELLS, folded to one
    width, with everything the layout adds removed."""
    t = LABEL.sub('', text or '')
    t = CODE.sub('', t)
    t = unicodedata.normalize('NFKC', PUNCT.sub('', t))
    return PUNCT.sub('', t)


def same_line(ja, jp):
    """Do these two Japanese lines say the same thing (see SAME)?"""
    a, b = core(ja), core(jp)
    if not a or not b:
        return True                 # nothing to judge by
    if a in b or b in a:
        return True
    return difflib.SequenceMatcher(None, a, b).ratio() >= SAME


def audit(rel):
    """[(pos, psp, ja, twin, en)] - rows whose source says a different line."""
    ja_of = toolbelt.psx_text_of(rel)
    out = []
    for r in toolbelt.read_generated(rel, optional=True) or []:
        psp = (r.get('psp') or '').strip()
        ja = ja_of.get(r['pos'], '')
        if ':' not in psp or not ja.strip():
            continue
        name = psp.split(':', 1)[0]
        if not toolbelt.psp_rel(name):
            continue                # a family slot pointer, not a PSP unit
        if name == 'EBOOT' and PIECE in units('psp_us').get(first_offset(psp), ''):
            continue                # a blob row: blob_audit judges its piece
        twin = match_jp.jp_text_of_us(psp)
        if not twin.strip():
            continue                # no pair: nothing to judge by
        if same_line(ja, twin):
            continue
        out.append((r['pos'], psp, ja, twin, r.get('en') or ''))
    return out


PIECE = '<FFF5>'


def pieces(text):
    """A blob's pieces: every string its <FFF5> ends (what follows the last
    one belongs to the next record)."""
    return [p.strip() for p in (text or '').split(PIECE)[:-1]]


def english_key(text):
    """English folded for comparing a shipped row with a source piece: the
    house style's spellings (curly quotes, the ellipsis character, spacing)
    folded, its punctuation kept ('I want a spell card!' is not '...card.')."""
    t = unicodedata.normalize('NFKC', CODE.sub(' ', text or ''))
    t = t.replace('\u2019', "'").replace('\u2018', "'").replace('\u201c', '"').replace('\u201d', '"')
    return re.sub(r'\s+', '', t).lower()


_units = {}


def units(region):
    """{offset: text} of a region's EBOOT records: PSP-US by the be_runs
    offsets the porters' pointers name (toolbelt.read_be), PSP-JP by its
    extract (a blob's twin is found by content, not offset)."""
    if region not in _units:
        _units[region] = dict(toolbelt.read_be() if region == 'psp_us'
                              else toolbelt.read_eboot(region))
    return _units[region]


def pos_key(pos):
    """A row's position in disc order: '0x6510c', or 'entry:0x1cf8'."""
    out = []
    for part in str(pos).split(':'):
        try:
            out.append(int(part, 16) if part.lower().startswith('0x') else int(part))
        except ValueError:
            out.append(0)
    return tuple(out)


def first_offset(psp):
    """The first EBOOT offset a pointer names ('EBOOT:2a55aa,EBOOT:...')."""
    try:
        return int(psp.split(':', 1)[1].split(',')[0], 16)
    except (IndexError, ValueError):
        return None


def blob_audit(rel):
    """[(pos, psp, ja, twin piece, en)] - blob rows whose piece says another
    line, and [(pos, psp, ja, why)] - blob rows that cannot be judged."""
    ja_of = toolbelt.psx_text_of(rel)
    us = units('psp_us')
    groups = {}
    for r in toolbelt.read_generated(rel, optional=True) or []:
        psp = (r.get('psp') or '').strip()
        if not psp.startswith('EBOOT:') or ',' in psp:
            continue
        offset = first_offset(psp)
        if PIECE not in us.get(offset, ''):
            continue
        groups.setdefault(offset, []).append(r)
    if not groups:
        return [], []
    jp_blobs = [pieces(t) for t in units('psp_jp').values() if PIECE in t]
    wrong, unjudged = [], []
    for offset, rows in groups.items():
        rows = sorted(rows, key=lambda r: pos_key(r['pos']))
        us_pieces = pieces(us[offset])
        cores = {core(ja_of.get(r['pos'], '')) for r in rows}
        placed = []                 # (row, the one piece its English is)
        twins = [b for b in jp_blobs if len(b) == len(us_pieces)
                 and cores <= {core(p) for p in b}]
        for r in rows:
            psp, ja, en = r['psp'], ja_of.get(r['pos'], ''), r.get('en') or ''
            if len(twins) != 1:
                unjudged.append((r['pos'], psp, ja, f'{len(twins)} Japanese twins'))
                continue
            took = [i for i, p in enumerate(us_pieces)
                    if english_key(p) and english_key(p) == english_key(en)]
            if not took:
                unjudged.append((r['pos'], psp, ja, 'the English is no piece'))
                continue
            # pieces with the same English: right when any of them says
            # the row's Japanese
            if not any(core(twins[0][i]) == core(ja) for i in took):
                wrong.append((r['pos'], psp, ja, twins[0][took[0]], en))
            elif len(took) == 1:
                placed.append((r, took[0]))
        # identical Japanese takes its pieces in the blob's own direction:
        # the k-th 'スペルカード！' on the disc is the k-th piece that says it
        steps = [b[1] - a[1] for a, b in zip(placed, placed[1:])]
        forward = sum(1 for d in steps if d > 0)
        backward = sum(1 for d in steps if d < 0)
        if forward != backward:
            sign = 1 if forward > backward else -1
            same = {}
            for r, piece in placed:
                same.setdefault(core(ja_of.get(r['pos'], '')), []).append((r, piece))
            for members in same.values():
                if len({english_key(r.get('en')) for r, _p in members}) < 2:
                    continue        # one English for all: no order to get wrong
                if all((b[1] - a[1]) * sign > 0 for a, b in zip(members, members[1:])):
                    continue
                for r, piece in members:
                    wrong.append((r['pos'], r['psp'], ja_of.get(r['pos'], ''),
                                  f'{twins[0][piece]} (piece {piece}, out of order)',
                                  r.get('en') or ''))
    return wrong, unjudged


def order_audit(rel):
    """[(file, [(pos, psp, ja, en)])] - sets of identical Japanese lines
    that take their PSP sources against their bank's direction."""
    ja_of = toolbelt.psx_text_of(rel)
    rows = []
    for r in toolbelt.read_generated(rel, optional=True) or []:
        psp = (r.get('psp') or '').strip()
        if ':' not in psp or not ja_of.get(r['pos'], '').strip():
            continue
        name, loc = psp.split(':', 1)
        try:
            at = int(loc.split(',')[0], 16)
        except ValueError:
            continue
        rows.append((name, pos_key(r['pos']), at, r))
    out = []
    for name in sorted({row[0] for row in rows}):
        bank = sorted((pos, at, r) for n, pos, at, r in rows if n == name)
        same = {}
        for pos, at, r in bank:
            same.setdefault(core(ja_of[r['pos']]), []).append((pos, at, r))
        for key, members in same.items():
            ats = [at for _pos, at, _r in members]
            if len(set(ats)) < 2 or not key:
                continue
            if len({english_key(r.get('en')) for _p, _a, r in members}) < 2:
                continue            # one English for all: no order to get wrong
            # a blob is ordered by its pieces (blob_audit), not its offset
            if len(set(ats)) != len(ats):
                continue
            # the direction of the run these lines sit in: the bank's rows
            # between the set's first and last, and their sources
            lo, hi = members[0][0], members[-1][0]
            run = [at for pos, at, _r in bank if lo <= pos <= hi]
            steps = [b - a for a, b in zip(run, run[1:]) if b != a]
            forward = sum(1 for d in steps if d > 0)
            backward = len(steps) - forward
            if forward == backward or min(forward, backward) * 4 > len(steps):
                continue            # no clear direction to hold the set to
            sign = 1 if forward > backward else -1
            if all((b - a) * sign > 0 for a, b in zip(ats, ats[1:])):
                continue
            out.append((name, [(r['pos'], r['psp'], ja_of[r['pos']], r.get('en') or '')
                               for _pos, _at, r in members]))
    return out


def main():
    rels = sys.argv[1:]
    if not rels:
        rels = []
        for root, _dirs, files in os.walk(os.path.join(ROOT, 'translation', 'generated')):
            for fn in sorted(files):
                if fn.endswith('.tsv'):
                    rels.append(os.path.relpath(os.path.join(root, fn),
                                                os.path.join(ROOT, 'translation', 'generated'))[:-4])
    total = 0
    for rel in sorted(rels):
        try:
            rows = audit(rel)
        except SystemExit:
            continue
        flat = lambda s: re.sub(r'\s+', ' ', s).strip()
        if rows:
            total += len(rows)
            print(f'pair_audit: {rel}: {len(rows)} row(s) whose source says another line')
        for pos, psp, ja, twin, en in rows:
            print(f'  {pos}  {psp}')
            print(f'    row says   {flat(ja)[:70]}')
            print(f'    source says {flat(twin)[:70]}')
            print(f'    shipping   {flat(en)[:70]}')
        try:
            wrong, unjudged = blob_audit(rel)
            disorder = order_audit(rel)
        except SystemExit:
            continue
        if wrong:
            total += len(wrong)
            print(f'pair_audit: {rel}: {len(wrong)} blob row(s) whose piece says another line')
            for pos, psp, ja, twin, en in wrong:
                print(f'  {pos}  {psp}  row says {flat(ja)[:30]}  piece says {flat(twin)[:60]}'
                      f'  shipping {flat(en)[:40]}')
        if unjudged:
            print(f'pair_audit: {rel}: {len(unjudged)} blob row(s) not judged')
            for pos, psp, ja, why in unjudged:
                print(f'  {pos}  {psp}  {flat(ja)[:30]}  ({why})')
        for name, members in disorder:
            total += len(members)
            print(f'pair_audit: {rel}: {len(members)} identical line(s) out of the'
                  f' {name} bank\'s order')
            for pos, psp, ja, en in members:
                print(f'  {pos}  {psp}  {flat(ja)[:30]}  shipping {flat(en)[:40]}')
    print(f'pair_audit: {total} row(s) to review')


if __name__ == '__main__':
    main()
