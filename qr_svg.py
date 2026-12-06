"""
Pure-Python QR Code SVG generator (ISO/IEC 18004, Byte mode, ECC Level L, Versions 1..5).
Zero external dependencies — designed for local LAN mobile access URLs (up to 106 bytes).
"""

from __future__ import annotations

# Version specs for ECC Level L: (version, size, total_codewords, ec_codewords, align_centers)
_VERSIONS_L = [
    (1, 21, 26, 7, []),
    (2, 25, 44, 10, [6, 18]),
    (3, 29, 70, 15, [6, 22]),
    (4, 33, 100, 20, [6, 26]),
    (5, 37, 134, 26, [6, 30]),
]

# Precomputed GF(256) exp/log tables with primitive polynomial 0x11D
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        nxt = [0] * (len(poly) + 1)
        factor = _GF_EXP[i]
        for j, coeff in enumerate(poly):
            nxt[j] ^= coeff
            nxt[j + 1] ^= _gf_mul(coeff, factor)
        poly = nxt
    return poly


def _rs_remainder(data: list[int], ec_count: int) -> list[int]:
    gen = _rs_generator(ec_count)
    res = list(data) + [0] * ec_count
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(data):]


def _encode_data(payload: bytes) -> tuple[int, int, list[int], list[int]]:
    chosen = None
    for ver, size, total_cw, ec_cw, aligns in _VERSIONS_L:
        data_cw = total_cw - ec_cw
        # Mode (4 bits) + len (8 bits) + data + terminator
        if len(payload) + 2 <= data_cw:
            chosen = (ver, size, data_cw, ec_cw, aligns)
            break
    if chosen is None:
        raise ValueError("QR payload too long (max 106 bytes).")

    ver, size, data_cw, ec_cw, aligns = chosen
    bits: list[int] = []

    def push(val: int, width: int):
        for shift in range(width - 1, -1, -1):
            bits.append((val >> shift) & 1)

    push(0b0100, 4)  # Byte mode
    push(len(payload), 8)
    for b in payload:
        push(b, 8)
    # Terminator (up to 4 zeros)
    rem = data_cw * 8 - len(bits)
    push(0, min(4, rem))
    # Byte align
    while len(bits) % 8 != 0:
        bits.append(0)
    # Convert to bytes
    codewords = []
    for i in range(0, len(bits), 8):
        byte = 0
        for b in bits[i : i + 8]:
            byte = (byte << 1) | b
        codewords.append(byte)
    # Pad bytes 0xEC, 0x11
    pad = [0xEC, 0x11]
    pi = 0
    while len(codewords) < data_cw:
        codewords.append(pad[pi & 1])
        pi += 1

    ec = _rs_remainder(codewords, ec_cw)
    return ver, size, codewords + ec, aligns


def _format_bits(mask: int) -> int:
    # ECC Level L = 01
    data = (0b01 << 3) | mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ (0x537 if (rem >> 9) & 1 else 0)
    return ((data << 10) | rem) ^ 0x5412


def _build_matrix(text: str) -> list[list[bool]]:
    _, size, codewords, aligns = _encode_data(text.encode("utf-8"))
    mat = [[False] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def set_func(r: int, c: int, val: bool):
        mat[r][c] = val
        reserved[r][c] = True

    # Finder patterns + separators
    def finder(tr: int, tc: int):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = tr + dr, tc + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_center = 2 <= dr <= 4 and 2 <= dc <= 4
                    set_func(r, c, in_outer and (on_border or in_center))

    finder(0, 0)
    finder(0, size - 7)
    finder(size - 7, 0)

    # Timing patterns
    for i in range(8, size - 8):
        set_func(6, i, (i % 2) == 0)
        set_func(i, 6, (i % 2) == 0)

    # Alignment patterns
    for ar in aligns:
        for ac in aligns:
            if reserved[ar][ac]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    val = max(abs(dr), abs(dc)) != 1
                    set_func(ar + dr, ac + dc, val)

    # Dark module + reserve format info strips
    set_func(size - 8, 8, True)
    for i in range(9):
        if i != 6:
            reserved[8][i] = True
            reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
        reserved[size - 1 - i][8] = True

    # Place data bits in zigzag
    bit_stream = []
    for cw in codewords:
        for shift in range(7, -1, -1):
            bit_stream.append(bool((cw >> shift) & 1))

    bi = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not reserved[r][c]:
                    bit = bit_stream[bi] if bi < len(bit_stream) else False
                    bi += 1
                    # Apply Mask 0: (r + c) % 2 == 0
                    mat[r][c] = bit ^ (((r + c) & 1) == 0)
        col -= 2
        upward = not upward

    # Write format info for Mask 0
    fmt = _format_bits(0)
    for i in range(6):
        bit = bool((fmt >> i) & 1)
        mat[i][8] = bit
    mat[7][8] = bool((fmt >> 6) & 1)
    mat[8][8] = bool((fmt >> 7) & 1)
    mat[8][7] = bool((fmt >> 8) & 1)
    for i in range(9, 15):
        mat[8][14 - i] = bool((fmt >> i) & 1)

    for i in range(8):
        mat[8][size - 1 - i] = bool((fmt >> i) & 1)
    for i in range(8, 15):
        mat[size - 15 + i][8] = bool((fmt >> i) & 1)

    return mat


def make_qr_svg(text: str, module_px: int = 6, quiet: int = 4, dark: str = "#1e2024", light: str = "#ffffff") -> str:
    mat = _build_matrix(text)
    n = len(mat)
    total = (n + 2 * quiet) * module_px
    rects = []
    for r, row in enumerate(mat):
        y = (r + quiet) * module_px
        for c, on in enumerate(row):
            if on:
                x = (c + quiet) * module_px
                rects.append(f"M{x},{y}h{module_px}v{module_px}h-{module_px}z")
    path_d = "".join(rects)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {total}" '
        f'width="{total}" height="{total}" shape-rendering="crispEdges" role="img" aria-label="QR Kod">'
        f'<rect width="100%" height="100%" fill="{light}"/>'
        f'<path d="{path_d}" fill="{dark}"/>'
        f"</svg>"
    )
