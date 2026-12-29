"""A QR code for the terminal, so that nobody types a long address on a phone. Sizes 1 to 6 with low error correction:
room for 134 bytes, which is plenty for one address on a screen."""

# size: (data bytes per block, blocks, error correction bytes per block)
_SIZES = {1: (19, 1, 7), 2: (34, 1, 10), 3: (55, 1, 15), 4: (80, 1, 20), 5: (108, 1, 26), 6: (68, 2, 18)}
LONGEST = 134
_MASKS = (lambda r, c: (r + c) % 2, lambda r, c: r % 2, lambda r, c: c % 3, lambda r, c: (r + c) % 3, lambda r, c: (r // 2 + c // 3) % 2,
          lambda r, c: r * c % 2 + r * c % 3, lambda r, c: (r * c % 2 + r * c % 3) % 2, lambda r, c: ((r + c) % 2 + r * c % 3) % 2)

_EXP = [1]
for _ in range(254):
    _EXP.append(_EXP[-1] << 1 ^ (0x11D if _EXP[-1] & 0x80 else 0))
_LOG = {v: i for i, v in enumerate(_EXP)}


def _times(a: int, b: int) -> int:
    return _EXP[(_LOG[a] + _LOG[b]) % 255] if a and b else 0


def _correction(data: list[int], n: int) -> list[int]:
    """The remainder of a Reed-Solomon division."""
    divisor = [1]
    for i in range(n):
        divisor = [a ^ _times(b, _EXP[i]) for a, b in zip([*divisor, 0], [0, *divisor])]
    rest = [*data, *[0] * n]
    for i in range(len(data)):
        rest[i:i + n + 1] = [a ^ _times(d, rest[i]) for a, d in zip(rest[i:], divisor)]
    return rest[-n:]


def _bits(text: bytes, size: int) -> str:
    per_block, blocks, extra = _SIZES[size]
    room = per_block * blocks
    bits = f"0100{len(text):08b}" + "".join(f"{b:08b}" for b in text) + "0000"
    data = [int(bits[i:i + 8].ljust(8, "0"), 2) for i in range(0, len(bits), 8)][:room]
    data += [(0xEC, 0x11)[i % 2] for i in range(room - len(data))]
    parts = [data[i:i + per_block] for i in range(0, room, per_block)]
    mixed = [b for group in (parts, [_correction(p, extra) for p in parts]) for column in zip(*group) for b in column]
    return "".join(f"{b:08b}" for b in mixed)


def _format(mask: int) -> list[int]:
    """Correction level L and the mask, protected by a code of their own."""
    value = rest = (0b01 << 3 | mask) << 10
    for i in range(14, 9, -1):
        if rest >> i & 1:
            rest ^= 0x537 << i - 10
    return [((value | rest) ^ 0x5412) >> i & 1 for i in range(14, -1, -1)]


def _penalty(m: list[list[int]]) -> int:
    """How hard this pattern is to read, by the rules of the standard."""
    n, total = len(m), 0
    for row in (*m, *map(list, zip(*m))):
        text = "".join(map(str, row))
        run = 1
        for a, b in zip(row, [*row[1:], None]):
            if a == b:
                run += 1
                continue
            total += run - 2 if run >= 5 else 0
            run = 1
        total += 40 * sum(text[i:i + 11] in ("10111010000", "00001011101") for i in range(n - 10))
    total += 3 * sum(m[r][c] == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1] for r in range(n - 1) for c in range(n - 1))
    return total + 10 * int(abs(sum(map(sum, m)) * 20 / n ** 2 - 10))


def matrix(text: str, mask: int | None = None) -> list[list[int]]:
    """Rows of 1 (dark) and 0. An empty list when the text is too long."""
    data = text.encode()
    size = next((s for s, (d, blocks, _) in _SIZES.items() if len(data) <= d * blocks - 2), None)
    if size is None:
        return []
    n = 17 + 4 * size
    fixed: dict[tuple[int, int], int] = {}
    for top, left in ((0, 0), (0, n - 7), (n - 7, 0)):                      # the three corners, with their light border
        for r in range(-1, 8):
            for c in range(-1, 8):
                if 0 <= top + r < n and 0 <= left + c < n:
                    fixed[top + r, left + c] = int(max(abs(r - 3), abs(c - 3)) in (0, 1, 3))
    if size > 1:
        for r in range(-2, 3):
            for c in range(-2, 3):
                fixed[n - 7 + r, n - 7 + c] = int(max(abs(r), abs(c)) != 1)
    for i in range(8, n - 8):
        fixed[6, i] = fixed[i, 6] = (i + 1) % 2
    fixed[n - 8, 8] = 1
    first = [(8, c) for c in (0, 1, 2, 3, 4, 5, 7, 8)] + [(r, 8) for r in (7, 5, 4, 3, 2, 1, 0)]
    second = [(n - 1 - i, 8) for i in range(7)] + [(8, n - 8 + i) for i in range(8)]
    fixed.update(dict.fromkeys(first + second, 0))
    free = [(r, c) for k, right in enumerate([*range(n - 1, 6, -2), 5, 3, 1])
            for r in (range(n) if k % 2 else range(n - 1, -1, -1)) for c in (right, right - 1) if (r, c) not in fixed]
    bits = _bits(data, size).ljust(len(free), "0")

    def drawn(k: int) -> list[list[int]]:
        m = [[0] * n for _ in range(n)]
        for (r, c), v in (fixed | {p: v for ps in (first, second) for p, v in zip(ps, _format(k))}).items():
            m[r][c] = v
        for (r, c), bit in zip(free, bits):
            m[r][c] = int(bit) ^ (not _MASKS[k](r, c))
        return m
    return drawn(mask) if mask is not None else min(map(drawn, range(8)), key=_penalty)


def text(address: str) -> str:
    """Two rows per line, black on white whatever the terminal's own colours are."""
    m = matrix(address)
    if not m:
        return ""
    blank, side = [0] * (len(m) + 8), [0] * 4
    rows = [*[blank] * 4, *[[*side, *row, *side] for row in m], *[blank] * 5]
    lines = ("".join(" ▄▀█"[2 * a + b] for a, b in zip(*pair)) for pair in zip(rows[::2], rows[1::2]))
    return "\n".join(f"\x1b[30;107m{line}\x1b[0m" for line in lines)
