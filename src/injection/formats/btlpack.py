"""The battle overlay's packed TIM stream (BTLP BtlUnpack, rev-0 0x8008F0xx;
decomp packedtim.c): decode, and an optimal encode.

One control byte per token, sometimes with a second:

    0x7F 0xFF          end of stream
    0nnnnndd dddddddd  copy nnnnn + 2 bytes from -1024..-1 back (dd dddddddd
                       is the distance + 0x400), a byte at a time, so an
                       overlapping copy repeats
    100nnnnn           nnnnn + 1 literal bytes follow
    101nnnnn           nnnnn + 1 bytes follow, each written after a zero
    110nnnnn bb        nnnnn + 2 copies of bb
    111nnnnn           nnnnn + 1 zeros (0xFF is not one of these)
    0xFF nn            nn + 0x20 zeros

The encoder finds the shortest stream for the bytes (a backward shortest-path
over every token at every position), so a re-encoded retail image comes out
smaller than the retail stream and an edited one can take the room back.
"""
from __future__ import annotations

from typing import Final

END: Final = b'\x7f\xff'
WINDOW: Final = 1024
REF_MIN: Final = 2
REF_MAX: Final = 33
SHORT_ZEROS: Final = 31          # 0xE0..0xFE; 0xFF starts the long form
LONG_ZEROS: Final = 0x20 + 0xFF


def decode(src: bytes, at: int = 0) -> tuple[bytes, int]:
    """(the bytes, the stream's length including its end marker)."""
    out = bytearray()
    pos = at
    while True:
        c = src[pos]
        pos += 1
        if c == 0x7F and src[pos] == 0xFF:
            return bytes(out), pos + 1 - at
        if c < 0x80:
            length = ((c & 0x7C) >> 2) + REF_MIN
            back = (((c & 3) << 8) | src[pos]) - WINDOW
            pos += 1
            for _ in range(length):
                out.append(out[back])
        elif c == 0xFF:
            out += bytes(src[pos] + 0x20)
            pos += 1
        else:
            kind, n = c & 0xE0, (c & 0x1F) + 1
            if kind == 0x80:
                out += src[pos:pos + n]
                pos += n
            elif kind == 0xA0:
                for b in src[pos:pos + n]:
                    out += bytes((0, b))
                pos += n
            elif kind == 0xC0:
                out += bytes((src[pos],)) * (n + 1)
                pos += 1
            else:
                out += bytes(n)


def _matches(data: bytes) -> tuple[list[int], list[int]]:
    """Per position: the longest back reference and a distance that gives it."""
    n = len(data)
    longest = [0] * n
    distance = [0] * n
    recent: dict[int, list[int]] = {}
    for i in range(n - 1):
        key = data[i] | data[i + 1] << 8
        limit = min(REF_MAX, n - i)
        best = 0
        for j in reversed(recent.get(key, ())):
            d = i - j
            if d > WINDOW:
                break
            length = 2
            while length < limit and data[j + length] == data[i + length]:
                length += 1
            # 0x7F 0xFF (33 bytes from one back) is the end marker
            if length == REF_MAX and d == 1:
                length -= 1
            if length > best:
                best, distance[i] = length, d
                if best >= limit - (d == 1):
                    break
        longest[i] = best
        recent.setdefault(key, []).append(i)
    return longest, distance


def encode(data: bytes) -> bytes:
    """The shortest stream decode() turns back into `data`."""
    n = len(data)
    longest, distance = _matches(data)
    same = [1] * n
    for i in range(n - 2, -1, -1):
        if data[i] == data[i + 1]:
            same[i] = same[i + 1] + 1
    pairs = [0] * (n + 2)          # zero-then-byte pairs starting here
    for i in range(n - 2, -1, -1):
        pairs[i] = pairs[i + 2] + 1 if data[i] == 0 else 0
    cost = [0] * (n + 1)
    step: list[tuple[str, int]] = [('', 0)] * n
    for i in range(n - 1, -1, -1):
        best, pick = 1 << 60, ('', 0)
        for length in range(REF_MIN, longest[i] + 1):
            c = 2 + cost[i + length]
            if c < best:
                best, pick = c, ('ref', length)
        for k in range(1, min(32, n - i) + 1):
            c = 1 + k + cost[i + k]
            if c < best:
                best, pick = c, ('lit', k)
        for k in range(1, min(32, pairs[i], (n - i) // 2) + 1):
            c = 1 + k + cost[i + 2 * k]
            if c < best:
                best, pick = c, ('pairs', k)
        run = same[i]
        if data[i] == 0:
            for length in range(1, min(SHORT_ZEROS, run) + 1):
                c = 1 + cost[i + length]
                if c < best:
                    best, pick = c, ('zeros', length)
            for length in range(32, min(LONG_ZEROS, run) + 1):
                c = 2 + cost[i + length]
                if c < best:
                    best, pick = c, ('long', length)
        else:
            for length in range(2, min(REF_MAX, run) + 1):
                c = 2 + cost[i + length]
                if c < best:
                    best, pick = c, ('run', length)
        cost[i], step[i] = best, pick
    out = bytearray()
    i = 0
    while i < n:
        kind, length = step[i]
        if kind == 'ref':
            v = WINDOW - distance[i]
            out += bytes((((length - REF_MIN) << 2) | v >> 8, v & 0xFF))
            i += length
        elif kind == 'lit':
            out += bytes((0x80 | (length - 1),)) + data[i:i + length]
            i += length
        elif kind == 'pairs':
            out += bytes((0xA0 | (length - 1),)) + data[i + 1:i + 2 * length:2]
            i += 2 * length
        elif kind == 'zeros':
            out.append(0xE0 | (length - 1))
            i += length
        elif kind == 'long':
            out += bytes((0xFF, length - 0x20))
            i += length
        else:
            out += bytes((0xC0 | (length - 2), data[i]))
            i += length
    out += END
    if decode(bytes(out))[0] != data:
        raise ValueError('packed TIM round trip failed')
    return bytes(out)
