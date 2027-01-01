# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""A QR code as SVG, for the setup of two-step sign-in (ISO/IEC 18004).

Bytes only, error correction level M, versions 1 to 10 (up to 213 bytes): what an otpauth:// address
needs. Drawn here so that the secret is not handed to a library or a web service.
"""
from __future__ import annotations

# level M: version -> (error correction codewords per block, data codewords of each block)
_BLOCKS = {1: (10, [16]), 2: (16, [28]), 3: (26, [44]), 4: (18, [32] * 2), 5: (24, [43] * 2), 6: (16, [27] * 4),
           7: (18, [31] * 4), 8: (22, [38] * 2 + [39] * 2), 9: (22, [36] * 3 + [37] * 2), 10: (26, [43] * 4 + [44])}
_ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42],
          9: [6, 26, 46], 10: [6, 28, 50]}
_MASKS = [lambda r, c: (r + c) % 2 == 0, lambda r, c: r % 2 == 0, lambda r, c: c % 3 == 0, lambda r, c: (r + c) % 3 == 0,
          lambda r, c: (r // 2 + c // 3) % 2 == 0, lambda r, c: r * c % 2 + r * c % 3 == 0,
          lambda r, c: (r * c % 2 + r * c % 3) % 2 == 0, lambda r, c: ((r + c) % 2 + r * c % 3) % 2 == 0]

_EXP, _LOG = [0] * 512, [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i], _LOG[_x] = _x, _i
    _x = (_x << 1) ^ (0x11D if _x & 0x80 else 0)
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _mul(a: int, b: int) -> int:
    return _EXP[_LOG[a] + _LOG[b]] if a and b else 0


def _ecc(data: list[int], n: int) -> list[int]:
    gen = [1]
    for i in range(n):              # the product of (x - 2^i)
        gen = [a ^ _mul(b, _EXP[i]) for a, b in zip(gen + [0], [0] + gen)]
    rest = list(data) + [0] * n
    for i in range(len(data)):
        f = rest[i]
        for j, g in enumerate(gen):
            rest[i + j] ^= _mul(g, f)
    return rest[-n:]


def _codewords(data: bytes, ver: int) -> list[int]:
    n_ecc, sizes = _BLOCKS[ver]
    total = sum(sizes)
    bits = "0100" + format(len(data), "08b" if ver < 10 else "016b") + "".join(format(b, "08b") for b in data)
    bits += "0" * min(4, total * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    words += [(0xEC, 0x11)[i % 2] for i in range(total - len(words))]
    blocks, at = [], 0
    for s in sizes:
        blocks.append(words[at:at + s])
        at += s
    ecc = [_ecc(b, n_ecc) for b in blocks]
    return [b[i] for i in range(max(sizes)) for b in blocks if i < len(b)] + [e[i] for i in range(n_ecc) for e in ecc]


def _bch(value: int, poly: int, n: int) -> int:
    rest = value << n
    while rest.bit_length() > n:
        rest ^= poly << (rest.bit_length() - n - 1)
    return value << n | rest


def _penalty(m: list[list[bool]]) -> int:
    n, score = len(m), 0
    for lines in (m, [list(c) for c in zip(*m)]):
        for line in lines:
            run = 1
            for i in range(1, n + 1):
                if i < n and line[i] == line[i - 1]:
                    run += 1
                    continue
                score += run - 2 if run >= 5 else 0
                run = 1
            s = "".join("1" if v else "0" for v in line)
            score += 40 * sum(s[i:i + 11] in ("10111010000", "00001011101") for i in range(n - 10))
    score += 3 * sum(m[r][c] == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1] for r in range(n - 1) for c in range(n - 1))
    dark = sum(map(sum, m)) * 100 / (n * n)
    return score + 10 * int(abs(dark - 50) // 5)


def matrix(data: bytes, mask: int | None = None) -> list[list[bool]]:
    """Rows of modules, True = dark, without the quiet zone. ValueError when it does not fit."""
    ver = next((v for v, (_, s) in _BLOCKS.items() if len(data) + (2 if v < 10 else 3) <= sum(s)), 0)
    if not ver:
        raise ValueError("too long for a QR code")
    n = 17 + 4 * ver
    m = [[False] * n for _ in range(n)]
    fixed = [[False] * n for _ in range(n)]

    def put(r, c, dark):
        if 0 <= r < n and 0 <= c < n:
            m[r][c], fixed[r][c] = bool(dark), True

    for r0, c0 in ((0, 0), (0, n - 7), (n - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                edge = max(abs(r - 3), abs(c - 3))
                put(r0 + r, c0 + c, edge in (0, 1, 3))
    for i in range(8, n - 8):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    last = n - 7
    for r0 in _ALIGN[ver]:
        for c0 in _ALIGN[ver]:
            if (r0, c0) in ((6, 6), (6, last), (last, 6)):
                continue            # a finder pattern is there
            for r in range(-2, 3):
                for c in range(-2, 3):
                    put(r0 + r, c0 + c, max(abs(r), abs(c)) != 1)
    if ver >= 7:
        v = _bch(ver, 0x1F25, 12)
        for i in range(18):
            put(i // 3, n - 11 + i % 3, v >> i & 1)
            put(n - 11 + i % 3, i // 3, v >> i & 1)

    def put_format(k):
        f = _bch(k, 0x537, 10) ^ 0x5412          # level M is 00, so the five bits are the mask alone
        for i in range(15):
            b = f >> i & 1
            put(i if i < 6 else i + 1 if i < 8 else n - 15 + i, 8, b)
            put(8, n - 1 - i if i < 8 else 7 if i == 8 else 14 - i, b)
        put(n - 8, 8, True)

    put_format(0)
    bits = [w >> (7 - i) & 1 for w in _codewords(data, ver) for i in range(8)]
    at, up = 0, True
    for right in range(n - 1, 0, -2):
        right -= right <= 6                      # the timing column is skipped
        for r in (range(n - 1, -1, -1) if up else range(n)):
            for c in (right, right - 1):
                if not fixed[r][c]:
                    m[r][c] = bool(at < len(bits) and bits[at])
                    at += 1
        up = not up

    plain, best = m, None
    for k in range(8) if mask is None else (mask,):
        m = [[v != (not fixed[r][c] and _MASKS[k](r, c)) for c, v in enumerate(row)] for r, row in enumerate(plain)]
        put_format(k)
        score = _penalty(m)
        if best is None or score < best[0]:
            best = (score, m)
    return best[1]


def svg(text: str, size: int = 200) -> str:
    """Black on white in any theme: a scanner needs the contrast and the white edge of 4 modules."""
    m = matrix(text.encode())
    n = len(m) + 8
    d = "".join(f"M{c + 4} {r + 4}h1v1h-1z" for r, row in enumerate(m) for c, v in enumerate(row) if v)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
            f'<rect width="{n}" height="{n}" fill="#fff"/><path d="{d}" fill="#000"/></svg>')
