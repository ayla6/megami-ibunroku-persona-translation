"""Build a patched disc image from build/ (armips output).

For every file in build/ that differs from the original disc file:
  - if it fits in the sectors the original occupied, it is written in place;
  - a file that grows keeps its place when the sectors right after it belong
    to files that move out anyway (their old extents are free);
  - otherwise it takes the first freed extent that holds it, or is appended
    after the end of the volume, and its ISO9660 directory record is pointed
    at the new extent.
Freed extents are those of files this build moves and, when that is not
enough, those of untouched files that duplicate another file sector for
sector: retail packs its files without gaps, and its duplicates (one movie is
stored twice, many sound banks several times) are shared instead, so the
image keeps retail's length. The volume grows only by what still does not fit.
A written file's directory record gets its exact byte length (untouched
files keep retail's records), FSIZE.DAT its whole-sector length (the game's
own convention), the PVD the new volume size; every written sector gets
fresh EDC/ECC, and a matching .cue is written. With a
placement path, a TSV of every written file (path, extent, size, SHA-1)
is written there, so the finished image can be audited without the tree
that produced it.

A movie (.STR) in build/ is raw 2352-byte sectors, as the extraction keeps
it - its XA audio sectors are Form 2, which 2048-byte data cannot carry. It
is written in place, sector for sector with each sector's own subheader
(Form 1 sectors get fresh EDC/ECC, Form 2 keep their EDC field), and must
have the extent's sector count. Its placement hash covers each sector from
the subheader on. Two movies written with the same bytes are written once:
the second points at the first's extent and its own extent is freed.

The game resolves file names through its own table: FNAME.DAT (NUL-separated
names) indexes FSECT.DAT (u32 LBA) and FSIZE.DAT (u32 size, whole sectors).
Those tables are themselves found through the ISO directory. Both the ISO
records and the game tables are updated for every relocated/resized file.

build_to also takes an in-memory {DISC/PATH: bytes} map in place of the
directory (modpack.py applies patch layers through it); either way files are
visited in path order. webpatcher/modpack.js is this layout in JavaScript.

A layer may carry a DISC LAYOUT (modpack.DiscLayout): the place every file of
the target disc has, the game's own name table, and the sectors the target's
layout occupies (volume descriptor, path tables, directory records). Building
on such a layer's disc first CONFORMS the source image to that layout - every
file is moved to its place and the layout's sectors are written - and then
lays the build's own files out on it. That is how a Rev 1 disc becomes the
Rev 0 disc: the two pressings lay the same files out differently, so no
in-place byte edit can turn one into the other. Conforming copies a file the
build does not write sector for sector from the source and restamps each
sector's address, which is what a moved file needs: EDC/ECC cover the
subheader and data, and a Form 1 address is not part of either.

Usage: python tools/build_disc.py <original.bin> <out.bin> [build_dir] [placement]
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import toolpath  # noqa: E402,F401  (every tool folder on sys.path)
from cdsector import SECTOR, make_form1, make_form1_many, msf, SYNC  # noqa: E402
from fileutil import clone_file  # noqa: E402
import toolbelt  # noqa: E402

SUB_DATA = b"\x00\x00\x08\x00"
SUB_LAST = b"\x00\x00\x89\x00"   # data | EOR | EOF
POSTGAP = 150
COPY_CHUNK = 256                 # sectors moved in one read/write when conforming
# The files that ARE the layout: a layer never carries them, the builder
# derives them from where it places the files (see modpack.LAYOUT_FILES).
TABLE_FILES = frozenset({"FNAME.DAT", "FSECT.DAT", "FSIZE.DAT"})

# CdInit's path-table cache uses 44-byte entries beginning at 0x80056A18.
# Use the lower base also used by the 1-based lookup as a conservative bound.
# The battle skill slots, decompressor and VWF compositor use the unused cache tail.
CD_PATH_CACHE_BASE = 0x800569F4
CD_PATH_CACHE_STRIDE = 44
RESIDENT_SCRATCH_START = toolbelt.asm_equ('RESIDENT_SCRATCH_ADDR')


def check_path_cache(disc, pvd):
    """Reject discs whose ISO path table would reach resident text scratch."""
    size = struct.unpack_from('<I', pvd, 132)[0]
    lba = struct.unpack_from('<I', pvd, 140)[0]
    if not size or not lba or size > 2048:
        raise ValueError('invalid or oversized ISO path table')
    data = disc.user(lba)[:size]
    pos = count = 0
    while pos < size:
        length = data[pos]
        end = pos + 8 + length + (length & 1)
        if not length or end > size:
            raise ValueError('malformed ISO path table')
        count += 1
        pos = end
    end = CD_PATH_CACHE_BASE + count * CD_PATH_CACHE_STRIDE
    if end > RESIDENT_SCRATCH_START:
        raise ValueError(f'ISO path table has {count} entries; CD cache reaches '
                         f'{end:#x}, overlapping text scratch at {RESIDENT_SCRATCH_START:#x}')
    return count


class Disc:
    def __init__(self, path, mode="r+b"):
        self.f = open(path, mode)
        self.f.seek(0, 2)
        self.sectors = self.f.tell() // SECTOR
        self.pending = {}

    def raw(self, lba):
        queued = self.pending.get(lba)
        if queued is not None:
            sub, data = queued
            return make_form1(lba, sub, data)
        self.f.seek(lba * SECTOR)
        return self.f.read(SECTOR)

    def user(self, lba):
        return self.raw(lba)[24:24 + 2048]

    def write_user(self, lba, data, sub=None):
        sub = sub if sub is not None else self.raw(lba)[16:20] if lba < self.sectors else SUB_DATA
        self.pending.pop(lba, None)
        self.f.seek(lba * SECTOR)
        self.f.write(make_form1(lba, sub, data.ljust(2048, b"\x00")))
        self.sectors = max(self.sectors, lba + 1)

    def write_raw(self, lba, data):
        """Write whole raw sectors as given from the subheader on (movie
        files: each sector keeps its own Form 1 / Form 2 subheader). The
        sync and address are this extent's; Form 1 sectors get fresh EDC/ECC,
        Form 2 sectors keep their own EDC field."""
        self.f.seek(lba * SECTOR)
        count = len(data) // SECTOR
        # Movies interleave Form 1 video and Form 2 audio. Batch the video
        # checksum work just like ordinary files, while retaining audio's EDC
        # verbatim. Bound the scratch arrays independently of movie length.
        for start in range(0, count, 4096):
            out = []
            entries = []
            positions = []
            for n in range(start, min(start + 4096, count)):
                sec = data[n * SECTOR:(n + 1) * SECTOR]
                self.pending.pop(lba + n, None)
                if sec[18] & 0x20:
                    out.append(SYNC + msf(lba + n) + b"\x02" + sec[16:])
                else:
                    positions.append(len(out))
                    entries.append((lba + n, sec[16:20], sec[24:24 + 2048]))
                    out.append(b"")
            for position, sector in zip(positions, make_form1_many(entries)):
                out[position] = sector
            self.f.write(b"".join(out))
        self.sectors = max(self.sectors, lba + count)

    def write_empty(self, lba):
        s = bytearray(SECTOR)
        s[0:12] = SYNC
        s[12:15] = msf(lba)
        s[15] = 2
        self.f.seek(lba * SECTOR)
        self.f.write(s)
        self.sectors = max(self.sectors, lba + 1)

    def write_sectors(self, lba, data):
        """Write whole raw sectors as given, EDC/ECC included: the sectors a
        layout owns, and the source's own sectors a conform moved."""
        self.f.seek(lba * SECTOR)
        self.f.write(data)
        self.sectors = max(self.sectors, lba + len(data) // SECTOR)

    def write_sector(self, lba, sector):
        self.write_sectors(lba, sector)

    def walk(self, lba, size, prefix=""):
        """Yield (path, extent_lba, size, record_lba, record_offset) for files."""
        for n in range((size + 2047) // 2048):
            sec = self.user(lba + n)
            pos = 0
            while pos < 2048:
                rec_len = sec[pos]
                if rec_len == 0:
                    break
                ext, = struct.unpack_from("<I", sec, pos + 2)
                ext_size, = struct.unpack_from("<I", sec, pos + 10)
                flags = sec[pos + 25]
                name = sec[pos + 33:pos + 33 + sec[pos + 32]]
                if name not in (b"\x00", b"\x01"):
                    name = name.decode("ascii").split(";")[0]
                    if flags & 2:
                        yield from self.walk(ext, ext_size, prefix + name + "/")
                    else:
                        yield prefix + name, ext, ext_size, lba + n, pos
                pos += rec_len

    def set_record(self, rec_lba, rec_off, ext, size):
        sec = bytearray(self.user(rec_lba))
        struct.pack_into("<I", sec, rec_off + 2, ext)
        struct.pack_into(">I", sec, rec_off + 6, ext)
        struct.pack_into("<I", sec, rec_off + 10, size)
        struct.pack_into(">I", sec, rec_off + 14, size)
        self.write_user(rec_lba, bytes(sec))

    def write_file(self, lba, data):
        """Queue a file's sectors; flush() generates and writes them in runs."""
        count = max(1, (len(data) + 2047) // 2048)
        for n in range(count):
            self.pending[lba + n] = (
                SUB_LAST if n == count - 1 else SUB_DATA,
                data[n * 2048:(n + 1) * 2048])
        self.sectors = max(self.sectors, lba + count)
        return count

    def flush(self):
        """Generate queued sectors in contiguous runs and write them out."""
        if not self.pending:
            return
        run = []
        for lba in sorted(self.pending):
            if run and lba != run[-1] + 1:
                self._write_pending(run)
                run = []
            run.append(lba)
        if run:
            self._write_pending(run)

    def _write_pending(self, lbas):
        entries = [(lba, *self.pending.pop(lba)) for lba in lbas]
        self.f.seek(lbas[0] * SECTOR)
        self.f.write(b"".join(make_form1_many(entries)))


def is_raw_file(disc_path, data):
    """A movie (.STR) in build/ is held as raw 2352-byte sectors, the way the
    extraction keeps it: its audio sectors are Form 2, which a 2048-byte file
    cannot carry."""
    return disc_path.endswith(".STR") and len(data) % SECTOR == 0


def raw_body(data):
    """A raw file's bytes from each sector's subheader on - what the build
    owns; sync and address belong to the extent."""
    return b"".join(data[n:n + SECTOR][16:] for n in range(0, len(data), SECTOR))


def sector_body(raw):
    """A raw sector without its address: subheader and data, plus the EDC for
    Form 2 (Form 1's EDC/ECC cover the header and so follow the address)."""
    return raw[16:2348] if raw[18] & 0x20 else raw[16:2072]


def duplicate_files(disc, entries, written):
    """(path, twin) for every file the build leaves alone that is, sector for
    sector, a copy of another such file at a lower extent - largest first.

    Only the sectors' addresses may differ, so the twin's sectors are what
    the game would read from the file's own extent."""
    by_length = {}
    for path, (ext, size, _, _) in sorted(entries.items(), key=lambda e: e[1][0]):
        if size and path not in written:
            by_length.setdefault((size + 2047) // 2048, []).append((ext, path))
    out = []
    for sectors, group in sorted(by_length.items(), reverse=True):
        exts = {}
        for ext, path in group:
            exts.setdefault(ext, path)
        if len(exts) < 2:
            continue
        firsts = {}
        for ext, path in sorted(exts.items()):
            firsts.setdefault(sector_body(disc.raw(ext)), []).append((ext, path))
        for candidates in firsts.values():
            kept = []
            for ext, path in candidates:
                body = [sector_body(disc.raw(ext + n)) for n in range(sectors)]
                twin = next((k for k in kept if k[2] == body), None)
                if twin is None:
                    kept.append((ext, path, body))
                else:
                    out.append((sectors, ext, path, twin[1]))
    out.sort(key=lambda d: (-d[0], d[1]))
    return [(path, twin) for _sectors, _ext, path, twin in out]


def tree_files(build, entries):
    """(DISC/PATH, bytes) of the disc files `build` holds, in path order.

    `build` is a directory laid out like the disc (build/) or a mapping
    {DISC/PATH: bytes} (a patch layer applied in memory, src/pipeline/
    modpack.py). Anything that is not a disc file is skipped. Path order makes
    the placement independent of how a directory lists its entries."""
    if isinstance(build, dict):
        items = ((path.upper(), data) for path, data in build.items())
    else:
        items = []
        for r, _, files in os.walk(build):
            for f in files:
                local = os.path.join(r, f)
                items.append((os.path.relpath(local, build).replace(os.sep, "/").upper(),
                              local))
    for disc_path, data in sorted(items):
        if disc_path not in entries:
            continue          # not a disc file (symbols, temp output, ...)
        if not isinstance(data, (bytes, bytearray)):
            data = open(data, "rb").read()
        yield disc_path, bytes(data)


def layout_tables(layout) -> dict[str, bytes]:
    """FSECT.DAT and FSIZE.DAT as the layout's places and its name order give
    them: the game finds a file by name in FNAME.DAT and reads its extent and
    whole-sector length from the two tables, so the layout derives both."""
    names = [name.decode("ascii") for name in layout.names.split(b"\0") if name]
    fsect = bytearray()
    fsize = bytearray()
    for name in names:
        path = name.replace("\\", "/").lstrip("/").upper()
        if path.endswith(";1"):
            path = path[:-2]
        place = layout.files.get(path)
        if place is None:
            raise ValueError(f"the name table holds {name!r}, "
                             f"which the layout does not place")
        fsect += struct.pack("<I", place.extent)
        fsize += struct.pack("<I", -(-place.size // 2048) * 2048)
    return {"FSECT.DAT": bytes(fsect), "FSIZE.DAT": bytes(fsize)}


def conform(disc, src, layout, base) -> None:
    """Turn the cloned `src` image into the disc `layout` describes.

    A file the build does not write is copied from the source's own extent,
    sector for sector, with its address restamped to where the layout puts it
    (EDC/ECC cover the subheader and the data, never the address). A file
    `base` holds is written from there: it is the result of the layers that
    brought the layout (the conversion's own files), and the build lays the
    rest out on top of it. The sectors the layout owns - volume descriptor,
    path tables, directory records - are written as the target disc has them,
    and the game's file tables are derived from the places."""
    source = Disc(src, "rb")
    try:
        pvd = source.user(16)
        root_lba, = struct.unpack_from("<I", pvd, 156 + 2)
        root_size, = struct.unpack_from("<I", pvd, 156 + 10)
        origin = {path.upper(): (ext, size)
                  for path, ext, size, _rl, _ro in source.walk(root_lba, root_size)}
        for lba in sorted(layout.sectors):
            disc.write_sector(lba, layout.sectors[lba])
        for path in sorted(layout.files):
            if path in TABLE_FILES:
                continue
            place = layout.files[path]
            if path in base:
                data = base[path]
                if is_raw_file(path, data):
                    disc.write_raw(place.extent, data)
                else:
                    disc.write_file(place.extent, data)
                continue
            ext, size = origin[path]
            if size != place.size:
                raise ValueError(f"{path}: the source holds {size} bytes, "
                                 f"the layout {place.size}")
            if ext == place.extent:
                continue          # the sectors are already the ones we want
            sectors = -(-place.size // 2048)
            for start in range(0, sectors, COPY_CHUNK):
                count = min(COPY_CHUNK, sectors - start)
                source.f.seek((ext + start) * SECTOR)
                blob = bytearray(source.f.read(count * SECTOR))
                for n in range(count):
                    at = n * SECTOR + 12
                    blob[at:at + 3] = msf(place.extent + start + n)
                disc.write_sectors(place.extent + start, bytes(blob))
        tables = layout_tables(layout)
        for name, table in (("FNAME.DAT", layout.names), *tables.items()):
            disc.write_file(layout.files[name].extent, table)
    finally:
        source.f.close()


def build_to(src, out, build, placement=None, layout=None, base=None):
    """Construct and flush the complete image at a private temporary path.

    `src` need not be the retail disc: a variant may be built on top of an
    already-built less-patched image. Cloning lets the filesystem share the
    unchanged sectors, so only the bytes this variant actually rewrites are
    copied or allocated. A layer that carries a disc layout (`layout`) first
    CONFORMS the clone to it, writing `base` - the content that layer leaves -
    for the files it edits."""
    clone_file(src, out)
    disc = Disc(out)
    try:
        if layout is not None:
            conform(disc, src, layout, base or {})
        pvd = bytearray(disc.user(16))
        check_path_cache(disc, pvd)
        volume = struct.unpack_from("<I", pvd, 80)[0]
        root_lba, = struct.unpack_from("<I", pvd, 156 + 2)
        root_size, = struct.unpack_from("<I", pvd, 156 + 10)
        entries = {p.upper(): e for p, *e in disc.walk(root_lba, root_size)}

        def read_file(path):
            ext, size, _, _ = entries[path]
            return b"".join(disc.user(ext + n) for n in range((size + 2047) // 2048))[:size]

        fnames = [n.decode("ascii") for n in read_file("FNAME.DAT").split(b"\x00") if n]
        fsect = bytearray(read_file("FSECT.DAT"))
        fsize = bytearray(read_file("FSIZE.DAT"))
        game_index = {n.lstrip("\\").split(";")[0].replace("\\", "/").upper(): i for i, n in enumerate(fnames)}
        tables_dirty = False

        orig_end = disc.sectors
        append_at = orig_end          # after the original volume + its padding
        changed = 0
        placed = []
        work = []
        raw_work = []
        for disc_path, data in tree_files(build, entries):
            ext, size, rec_lba, rec_off = entries[disc_path]
            old_sectors = (size + 2047) // 2048
            if is_raw_file(disc_path, data):
                if len(data) // SECTOR != old_sectors:
                    raise ValueError(f"{disc_path}: {len(data) // SECTOR} raw sectors, "
                                     f"the extent holds {old_sectors}; movies are "
                                     f"written in place only")
                orig = b"".join(disc.raw(ext + n) for n in range(old_sectors))
                if raw_body(orig) != raw_body(data):
                    raw_work.append((disc_path, ext, size, data))
                continue
            sectors = (len(data) + 2047) // 2048
            orig = b"".join(disc.user(ext + n) for n in range(old_sectors))
            padded = data.ljust(sectors * 2048, b"\x00")
            if sectors == old_sectors and padded == orig and len(data) == size:
                continue
            work.append((disc_path, ext, old_sectors, sectors, data, padded,
                         size, rec_lba, rec_off))

        # Placement plan. The files that outgrow their extent free it; a
        # growing file first tries to extend into freed sectors right after
        # itself, then the moving ones take the first freed gap that holds
        # them (largest first), and only the rest is appended. Retail packs
        # its files without gaps, so when something would still be appended,
        # the untouched files that duplicate another file sector for sector
        # are pointed at that copy (largest first) and their extents join the
        # freed ones, until everything fits inside the original volume.
        written = {w[0] for w in work} | {w[0] for w in raw_work}
        shared = {}
        for path, (ext, size, _, _) in entries.items():
            shared.setdefault(ext, []).append(path)
        # A shared extent (retail's duplicate movie, or one a less-patched
        # source image pointed at its twin) may be written only when every
        # file on it is written with the same sector bodies.
        raw_bodies = {p: raw_body(d) for p, _e, _s, d in raw_work}
        for path in written:
            sharers = shared[entries[path][0]]
            if len(sharers) > 1 and not (
                    all(p in raw_bodies for p in sharers)
                    and all(raw_bodies[p] == raw_bodies[sharers[0]] for p in sharers)):
                raise ValueError(f'{path} shares its extent with '
                                 f'{sharers}; it cannot be written in place')
        growing = [w for w in work if w[3] > w[2]]
        collapsed = {}
        twins = None
        # A movie written twice with the same bytes (the disc stores MV14 as
        # MVFF too) is written once: the copy points at the first extent and
        # its own is freed, as an untouched duplicate's would be.
        same_bytes = {}
        first_of = {}
        for disc_path, ext, size, data in list(raw_work):
            key = hashlib.sha1(data).digest()
            if key in first_of and entries[first_of[key]][1] == size:
                same_bytes[disc_path] = first_of[key]
                collapsed[disc_path] = first_of[key]
                raw_work.remove((disc_path, ext, size, data))
            else:
                first_of[key] = disc_path

        def plan():
            free = sorted([w[1], w[1] + w[2]] for w in growing)
            free += [[entries[p][0], entries[p][0] + (entries[p][1] + 2047) // 2048]
                     for p in collapsed]

            def take(lo, hi):
                """Claim [lo, hi) if it lies inside one free extent."""
                for k, (a, b) in enumerate(free):
                    if a <= lo and hi <= b:
                        free[k:k + 1] = [x for x in ([a, lo], [hi, b]) if x[0] < x[1]]
                        return True
                return False

            merged = []
            for a, b in sorted(free):
                if merged and a <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], b)
                else:
                    merged.append([a, b])
            free[:] = merged
            target = {}
            for w in sorted(growing, key=lambda w: w[1]):
                if take(w[1], w[1] + w[3]):
                    target[w[0]] = (w[1], "grown in place")
            for w in sorted((w for w in growing if w[0] not in target),
                            key=lambda w: -w[3]):
                for a, b in list(free):
                    if b - a >= w[3] and take(a, a + w[3]):
                        target[w[0]] = (a, "relocated into a freed extent")
                        break
            return target

        target = plan()
        while any(w[0] not in target for w in growing):
            if twins is None:
                twins = duplicate_files(disc, entries, written)
            if not twins:
                break
            path, twin = twins.pop(0)
            collapsed[path] = twin
            target = plan()

        for path, twin in collapsed.items():
            ext, size, rec_lba, rec_off = entries[path]
            disc.set_record(rec_lba, rec_off, entries[twin][0], size)
            if path in game_index:
                struct.pack_into("<I", fsect, game_index[path] * 4, entries[twin][0])
                tables_dirty = True
            print(f"{path:20} {size:>9} bytes  shares {twin} @ {entries[twin][0]}"
                  f" (freed {ext})")
            if path in same_bytes:
                twin_data = next(d for p, _e, _s, d in raw_work if p == twin)
                placed.append((path, entries[twin][0], size,
                               hashlib.sha1(raw_body(twin_data)).hexdigest()))

        for (disc_path, ext, old_sectors, sectors, data, padded,
             size, rec_lba, rec_off) in work:
            changed += 1
            if sectors <= old_sectors:
                disc.write_file(ext, data)
                where = f"in place @ {ext}"
            elif disc_path in target:
                ext, how = target[disc_path]
                disc.write_file(ext, data)
                where = f"{how} @ {ext}"
            else:
                ext = append_at
                append_at += disc.write_file(ext, data)
                where = f"relocated -> {ext}"
            disc.set_record(rec_lba, rec_off, ext, len(data))
            placed.append((disc_path, ext, len(data), hashlib.sha1(data).hexdigest()))
            if disc_path in game_index:
                i = game_index[disc_path]
                struct.pack_into("<I", fsect, i * 4, ext)
                struct.pack_into("<I", fsize, i * 4, (len(data) + 2047) // 2048 * 2048)
                tables_dirty = True
            print(f"{disc_path:20} {size:>9} -> {len(data):>9} bytes  {where}")

        for disc_path, ext, size, data in raw_work:
            changed += 1
            disc.write_raw(ext, data)
            placed.append((disc_path, ext, size, hashlib.sha1(raw_body(data)).hexdigest()))
            print(f"{disc_path:20} {size:>9} bytes  raw sectors in place @ {ext}")

        if tables_dirty:
            for name, table in (("FSECT.DAT", fsect), ("FSIZE.DAT", fsize)):
                ext, size, rec_lba, rec_off = entries[name]
                disc.write_file(ext, bytes(table))
                disc.set_record(rec_lba, rec_off, ext, len(table))
            print("updated game file tables FSECT.DAT / FSIZE.DAT")

        if append_at > orig_end:
            for lba in range(append_at, append_at + POSTGAP):
                disc.write_empty(lba)
            volume = append_at + POSTGAP
            struct.pack_into("<I", pvd, 80, volume)
            struct.pack_into(">I", pvd, 84, volume)
            disc.write_user(16, bytes(pvd))
        disc.flush()
        disc.f.flush()
        os.fsync(disc.f.fileno())
    finally:
        disc.f.close()
    if placement is not None:
        with open(placement, 'w', encoding='utf-8', newline='\n') as record:
            record.write('path\textent\tsize\tsha1\n')
            for path, ext, size, sha in placed:
                record.write(f'{path}\t{ext}\t{size}\t{sha}\n')
    return changed, volume


def main():
    src, out = sys.argv[1], sys.argv[2]
    build = sys.argv[3] if len(sys.argv) > 3 else "build"
    placement = sys.argv[4] if len(sys.argv) > 4 else None
    # A running emulator may hold the previous disc open. Construct a sibling
    # and replace the directory entry only after the entire image is complete;
    # existing file descriptors continue to see the previous immutable inode.
    import tempfile
    directory = os.path.dirname(os.path.abspath(out))
    fd, tmp = tempfile.mkstemp(prefix='.persona-disc-', suffix='.bin', dir=directory)
    os.close(fd)
    tmp_placement = placement and os.path.join(
        directory, os.path.basename(tmp) + '.placement.tsv')
    try:
        changed, volume = build_to(src, tmp, build, tmp_placement)
        mode = os.stat(out if os.path.exists(out) else src).st_mode & 0o777
        os.chmod(tmp, mode)
        os.replace(tmp, out)
        if tmp_placement:
            os.replace(tmp_placement, placement)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
        if tmp_placement and os.path.exists(tmp_placement):
            os.unlink(tmp_placement)
    cue = os.path.splitext(out)[0] + ".cue"
    with open(cue, "w", newline="\r\n") as c:
        c.write(f'FILE "{os.path.basename(out)}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')
    print(f"{changed} file(s) changed; volume {volume} sectors; wrote {out} + {os.path.basename(cue)}")

if __name__ == "__main__":
    main()
