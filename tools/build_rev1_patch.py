"""Build the Rev 1 -> Rev 0 conversion layer, src/patches/rev1-to-rev0.p1mod.

    python tools/build_rev1_patch.py [--rev1 PATH] [--rev0 PATH]
                                     [--output PATH] [--no-verify] [--check]

The layer is made from the two retail discs themselves. Two things differ
between the pressings: 14 files hold other bytes, and the two discs lay every
file out somewhere else. The layer therefore has two halves:

  * the files that differ, as byte spans that check each Rev 1 file's SHA-1
    before they edit it (modpack.layer_from_discs);
  * the Rev 0 LAYOUT: where every file sits, the game's name table, and the
    sectors the layout itself occupies - volume descriptor, path tables,
    directory records, the padding after the volume (modpack.disc_layout).

The applier reconstructs the Rev 0 disc from the Rev 1 one: it copies every
file the layer does not edit from its Rev 1 extent to its Rev 0 extent
(restamping each sector's address), writes the edited files and the layout's
own sectors, and derives FSECT / FSIZE from the places. The result is the
retail Rev 0 disc byte for byte, which --check proves. Applied before the
translation layers in one persona-patch.py run, it turns a Rev 1 disc into a
patched disc:

    python persona-patch.py rev1.bin out.bin rev1-to-rev0.p1mod base.p1mod ...

The conversion makes the image longer (Rev 0 has 14 more sectors), which a
PPF cannot do, so a PPF is built from the converted disc instead:

    python persona-patch.py rev1.bin rev0.bin rev1-to-rev0.p1mod
    python persona-patch.py rev0.bin out.ppf base.p1mod ...

The two discs never change, so the layer never changes: the tree holds the
one file (src/patches/rev1-to-rev0.p1mod) and tools/build_patches.py copies
it into the release beside the mods. It is not a mod, so it has no manifest
row: the web patcher fetches it by name when the disc is Rev 1. --check
rebuilds it and says whether the committed copy still matches; without it the
file is written.

The build then applies the layer to the Rev 1 image with each applier the
release ships (modpack.py, persona_patch.py and the web patcher's modpack.js)
and checks that each result is the Rev 0 disc, byte for byte. The ISO tree,
FNAME.DAT, FSECT.DAT and FSIZE.DAT are checked too, so a failure says which
part disagrees. --no-verify skips those runs (and the 700 MB images).
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from typing import Final

ROOT: Final = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import toolpath  # noqa: E402,F401
import build_disc  # noqa: E402
import disc_data  # noqa: E402
import image_check  # noqa: E402
import modpack  # noqa: E402

TITLE: Final = 'Rev 1 to Rev 0'
DESCRIPTION: Final = ('Turns the Rev 1 disc into the Rev 0 disc the translation '
                      'patches, so both can be applied in one run.')


def disc(kind: str, explicit: str | None) -> Path:
    """The image to read: the given path, or the first one of `kind`."""
    if explicit:
        path = Path(explicit).resolve()
    else:
        found = disc_data.find(kind)
        if found is None:
            raise SystemExit(f'build_rev1_patch: no {kind} image under '
                             f'{disc_data._show(disc_data.DISCS)}')
        path = found.path
    (image_check.require_rev1 if kind == 'psx-rev1' else image_check.require)(str(path))
    return path


def build(rev1: Path, rev0: Path, output: Path) -> modpack.Layer:
    """The conversion layer, written to `output`."""
    before = modpack.Source(str(rev1))
    after = modpack.Source(str(rev0))
    try:
        layer = modpack.layer_from_discs('rev1-to-rev0', before, after,
                                         check_source=True)
        layer.title = TITLE
        layer.description = DESCRIPTION
        layer.twins = modpack.retail_twins(before)
        layer.layout = modpack.disc_layout(before, after)
    finally:
        before.close()
        after.close()
    output.parent.mkdir(parents=True, exist_ok=True)
    # written, not saved: save() stamps the checkout's commit, and this layer
    # is made from the discs alone - the same bytes on every checkout, so
    # --check does not depend on the tree's history
    modpack.write_layer(str(output), layer)
    return layer


def check_identical(image: Path, reference: Path) -> None:
    """The converted image is the Rev 0 disc, byte for byte."""
    if image.stat().st_size != reference.stat().st_size:
        raise SystemExit(f'build_rev1_patch: {image} is {image.stat().st_size} bytes,'
                         f' the Rev 0 disc {reference.stat().st_size}')
    with open(image, 'rb') as built, open(reference, 'rb') as wanted:
        offset = 0
        while True:
            a = built.read(1 << 24)
            b = wanted.read(1 << 24)
            if a != b:
                at = next(i for i in range(min(len(a), len(b))) if a[i] != b[i])
                raise SystemExit(f'build_rev1_patch: the converted disc differs from'
                                 f' the Rev 0 disc at byte {offset + at}')
            if not a:
                return
            offset += len(a)


def check_files(image: Path, reference: Path) -> None:
    """Every file of the converted disc is the Rev 0 disc's (the layout
    tables are the applier's own and are checked separately)."""
    built = modpack.Source(str(image))
    wanted = modpack.Source(str(reference))
    try:
        if set(built.entries) != set(wanted.entries):
            missing = sorted(set(wanted.entries) - set(built.entries))
            extra = sorted(set(built.entries) - set(wanted.entries))
            raise SystemExit(f'build_rev1_patch: file list differs: '
                             f'missing {missing[:3]}, extra {extra[:3]}')
        for path in sorted(set(wanted.entries) - modpack.LAYOUT_FILES):
            raw = path.endswith('.STR')
            if not modpack.same_file_data(built.read(path, raw),
                                          wanted.read(path, raw), raw):
                raise SystemExit(f'build_rev1_patch: {path} is not the Rev 0 file')
    finally:
        built.close()
        wanted.close()


def check_tables(image: Path) -> None:
    """The ISO records and the game's FNAME / FSECT / FSIZE tables agree."""
    disc_file = build_disc.Disc(str(image))
    try:
        pvd = disc_file.user(16)
        root_lba = struct.unpack_from('<I', pvd, 158)[0]
        root_size = struct.unpack_from('<I', pvd, 166)[0]
        iso = {path.upper(): (extent, size)
               for path, extent, size, *_rest
               in disc_file.walk(root_lba, root_size)}
        def table(name: str) -> bytes:
            extent, size = iso[name]
            return disc_file.user(extent)[:size]
        names = [n.decode('ascii') for n in table('FNAME.DAT').split(b'\0') if n]
        fsect = table('FSECT.DAT')
        fsize = table('FSIZE.DAT')
        for index, name in enumerate(names):
            path = name.replace('\\', '/').lstrip('/').upper()
            if path.endswith(';1'):
                path = path[:-2]
            if not path:          # the table ends with the root directory's '\'
                continue
            if path not in iso:
                raise SystemExit(f'build_rev1_patch: FNAME.DAT names {name!r},'
                                 ' which the ISO tree does not hold')
            extent = struct.unpack_from('<I', fsect, index * 4)[0]
            size = struct.unpack_from('<I', fsize, index * 4)[0]
            if extent != iso[path][0] or size != -(-iso[path][1] // 2048) * 2048:
                raise SystemExit(f'build_rev1_patch: {name!r} disagrees with the'
                                 ' ISO record')
    finally:
        disc_file.f.close()


def work_root() -> Path:
    """Scratch for the converted disc: the repo's build/ (local, untracked)
    rather than the tree the layer is committed in."""
    work = ROOT / 'build'
    work.mkdir(parents=True, exist_ok=True)
    return work


def verify(rev1: Path, rev0: Path, layer: modpack.Layer, layer_path: Path) -> None:
    """Apply the layer to the Rev 1 image with every applier the release
    ships and check the disc a player gets: the Rev 0 disc, byte for byte."""
    with tempfile.TemporaryDirectory(prefix='rev1-to-rev0-',
                                     dir=str(work_root())) as work:
        image = Path(work) / 'converted.bin'
        modpack.apply(str(image), [layer], image=str(rev1))
        check_identical(image, rev0)
        print('build_rev1_patch: modpack.py gives the Rev 0 disc, byte for byte',
              flush=True)
        standalone = Path(work) / 'standalone.bin'
        subprocess.run([sys.executable, str(ROOT / 'src/pipeline/persona_patch.py'),
                        str(rev1), str(standalone), str(layer_path)], check=True)
        check_identical(standalone, rev0)
        print('build_rev1_patch: persona_patch.py gives the Rev 0 disc, byte for byte',
              flush=True)
        if shutil.which('node'):
            subprocess.run(['node', '--max-old-space-size=4096',
                            str(ROOT / 'tools/tests/webpatcher_modpack.js'),
                            str(ROOT / 'webpatcher/modpack.js'), str(rev1), str(rev0),
                            '--compare', str(layer_path)], check=True)
            print('build_rev1_patch: the web patcher gives the Rev 0 disc, byte for byte',
                  flush=True)
        else:
            print('build_rev1_patch: node is missing - the web patcher was not checked',
                  flush=True)
        check_files(image, rev0)
        check_tables(image)


def check_committed(rev1: Path, rev0: Path, output: Path) -> modpack.Layer:
    """Build the layer into a scratch file and compare it with `output`."""
    if not output.is_file():
        raise SystemExit(f'build_rev1_patch: {output} is missing - run this tool'
                         ' without --check to build it')
    with tempfile.TemporaryDirectory(prefix='rev1-to-rev0-',
                                     dir=str(work_root())) as work:
        fresh = Path(work) / disc_data.REV1_LAYER
        layer = build(rev1, rev0, fresh)
        if output.read_bytes() != fresh.read_bytes():
            raise SystemExit(f'build_rev1_patch: {output} is not what the two discs'
                             ' give - run this tool without --check to rebuild it')
    return layer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rev1', help='Rev 1 BIN (default: the one under data/discs)')
    parser.add_argument('--rev0', help='Rev 0 BIN (default: the one under data/discs)')
    parser.add_argument('--output', default=str(disc_data.REV1_LAYER_SOURCE),
                        help='the committed layer (default: src/patches/)')
    parser.add_argument('--no-verify', action='store_true',
                        help='skip applying the layer and checking the disc')
    parser.add_argument('--check', action='store_true',
                        help='only check that --output is what the discs give')
    args = parser.parse_args(argv)
    rev1 = disc('psx-rev1', args.rev1)
    rev0 = disc('psx', args.rev0)
    output = Path(args.output).resolve()
    if args.check:
        layer = check_committed(rev1, rev0, output)
    else:
        layer = build(rev1, rev0, output)
    if not args.no_verify:
        verify(rev1, rev0, layer, output)
        print('build_rev1_patch: every applier leaves the Rev 0 disc, byte for byte')
    if args.check:
        print(f'build_rev1_patch: {output} matches the two discs')
    else:
        print(f'build_rev1_patch: {len(layer.files)} file(s) -> {output}'
              f' ({os.path.getsize(output)} bytes)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
