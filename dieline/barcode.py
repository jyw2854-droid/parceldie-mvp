"""ParcelDie — pure-Python EAN-13 & QR Code encoders + vector layout (no external libraries).

Used by
  * the Panel Editor artwork PDF (dieline.printkit) — per-panel vector barcode/QR, and
  * the SVG / PDF / AI dieline export (dieline.exporters) — optional 1:1 mm vector barcode/QR
    placed inside a panel face when the generator sends `?bc=...`.

Everything is standard, scannable output:
  * EAN-13: 95-module symbol (L/G/R code words + 11/7 module quiet zones = 113 modules wide),
    check digit computed or validated; guard bars extended, human-readable digits.
  * QR Code: byte mode, EC level M, versions 1–10 (up to 213 bytes of UTF-8 text), Reed–Solomon
    error correction, interleaved blocks, function patterns, BCH format/version info, all eight
    mask patterns evaluated with the standard four penalty rules.

The JavaScript twin lives in static/js/barcode.js and produces the exact same geometry so the
2D preview (SVG), the 3D canvas texture and the server exports all agree.
"""
from __future__ import annotations

import math

# --------------------------------------------------------------------------- errors


class BarcodeError(ValueError):
    """Invalid barcode input (bad EAN-13 check digit, empty text, text too long …)."""


# =========================================================================== EAN-13

_EAN_L = ["0001101", "0011001", "0010011", "0111101", "0100011",
          "0110001", "0101111", "0111011", "0110111", "0001011"]
_EAN_G = ["0100111", "0110011", "0011011", "0100001", "0011101",
          "0111001", "0000101", "0010001", "0001001", "0010111"]
_EAN_R = ["1110010", "1100110", "1101100", "1000010", "1011100",
          "1001110", "1010000", "1000100", "1001000", "1110100"]
_EAN_PARITY = ["LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG",
               "LGGLLG", "LGGGLL", "LGLGLG", "LGLGGL", "LGGLGL"]
EAN13_MODULES = 95
EAN13_QUIET_LEFT = 11
EAN13_QUIET_RIGHT = 7
EAN13_TOTAL_MODULES = EAN13_QUIET_LEFT + EAN13_MODULES + EAN13_QUIET_RIGHT   # 113
EAN13_HEIGHT_RATIO = 25.93 / 37.29        # full symbol incl. digits (standard 100 % size)
EAN13_BAR_HEIGHT_RATIO = 22.85 / 37.29    # bars only


def ean13_check_digit(d12: str) -> int:
    """Check digit for a 12-digit EAN-13 payload (left weights 1,3,1,3 … from the left)."""
    s = str(d12)
    if len(s) != 12 or not s.isdigit():
        raise BarcodeError("EAN-13 needs exactly 12 or 13 digits.")
    total = 0
    for i, ch in enumerate(s):
        total += int(ch) * (1 if i % 2 == 0 else 3)
    return (10 - total % 10) % 10


def normalize_ean13(raw: str) -> str:
    """Return a valid 13-digit EAN-13 string.

    * 12 digits  -> the check digit is appended automatically.
    * 13 digits  -> the check digit is verified (invalid raises BarcodeError).
    Spaces / dashes are ignored.
    """
    s = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if len(s) == 12:
        s = s + str(ean13_check_digit(s))
    elif len(s) == 13:
        if int(s[12]) != ean13_check_digit(s[:12]):
            raise BarcodeError("EAN-13 check digit should be %d (got %s)." % (
                ean13_check_digit(s[:12]), s[12]))
    else:
        raise BarcodeError("EAN-13 needs 12 digits (check digit is added) or 13 digits.")
    # GS1 prefix 000–019 is never a valid first digit combination for retail scanning; not enforced.
    return s


def ean13_modules(d13: str) -> list[int]:
    """95 module bits for a validated 13-digit EAN-13 (1 = bar, 0 = space)."""
    s = normalize_ean13(d13)
    first = int(s[0])
    parity = _EAN_PARITY[first]
    bits: list[int] = [1, 0, 1]                      # start guard
    for i, ch in enumerate(s[1:7]):
        table = _EAN_L if parity[i] == "L" else _EAN_G
        bits.extend(1 if b == "1" else 0 for b in table[int(ch)])
    bits.extend([0, 1, 0, 1, 0])                     # centre guard
    for ch in s[7:13]:
        bits.extend(1 if b == "1" else 0 for b in _EAN_R[int(ch)])
    bits.extend([1, 0, 1])                           # end guard
    assert len(bits) == EAN13_MODULES
    return bits


def ean13_layout(text: str, width_mm: float) -> dict:
    """Vector layout of an EAN-13 symbol whose TOTAL width (incl. quiet zones) is width_mm.

    Coordinates are mm, origin at the top-left of the quiet-zone box, y down.
    Returns {"kind", "data", "width", "height", "module", "rects": [[x, y, w, h] …],
             "digits": [{"ch", "x", "y", "size"} …]}.
    """
    d13 = normalize_ean13(text)
    width_mm = float(width_mm)
    if not (math.isfinite(width_mm) and width_mm > 0):
        raise BarcodeError("Barcode size must be a positive number of millimetres.")
    module = width_mm / EAN13_TOTAL_MODULES
    bits = ean13_modules(d13)
    bar_h = width_mm * EAN13_BAR_HEIGHT_RATIO
    guard_extra = 5.0 * module
    guard_idx = set(range(0, 3)) | set(range(45, 50)) | set(range(92, 95))
    x_off = EAN13_QUIET_LEFT * module
    rects = []
    i = 0
    while i < EAN13_MODULES:
        if bits[i]:
            j = i
            while j < EAN13_MODULES and bits[j]:
                j += 1
            # split a run into guard-height and normal-height pieces
            if i in guard_idx and (j - 1) in guard_idx and i not in (range(3, 45)):
                h = bar_h + guard_extra
                rects.append([x_off + i * module, 0.0, (j - i) * module, h])
            else:
                rects.append([x_off + i * module, 0.0, (j - i) * module, bar_h])
            i = j
        else:
            i += 1
    # guard bars are always drawn full height even when adjacent data bars merge into them,
    # so draw every guard module as its own taller bar on top of the normal run
    for gi in sorted(guard_idx):
        if bits[gi]:
            rects.append([x_off + gi * module, 0.0, module, bar_h + guard_extra])
    height = width_mm * EAN13_HEIGHT_RATIO
    font = width_mm * 0.078
    baseline = bar_h + (height - bar_h) * 0.86
    digits = []
    digits.append({"ch": d13[0], "x": 6.4 * module, "y": baseline, "size": font})
    for k in range(6):
        center = 3.0 + (k + 0.5) * 7.0          # symbol module centre
        digits.append({"ch": d13[1 + k], "x": x_off + center * module, "y": baseline, "size": font})
    for k in range(6):
        center = 50.0 + (k + 0.5) * 7.0
        digits.append({"ch": d13[7 + k], "x": x_off + center * module, "y": baseline, "size": font})
    return {"kind": "ean13", "data": d13, "width": width_mm, "height": height,
            "module": module, "rects": rects, "digits": digits}


# =========================================================================== QR Code

# EC level M — versions 1–10: (ec codewords per block, [(block count, data codewords per block), …])
_QR_M_BLOCKS = {
    1: (10, [(1, 16)]),
    2: (16, [(1, 28)]),
    3: (26, [(1, 44)]),
    4: (18, [(2, 32)]),
    5: (24, [(2, 43)]),
    6: (16, [(4, 27)]),
    7: (18, [(4, 31)]),
    8: (22, [(2, 38), (2, 39)]),
    9: (22, [(3, 36), (2, 37)]),
    10: (26, [(4, 43), (1, 44)]),
}
_QR_ALIGN = {
    1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
    7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50],
}
_QR_REMAINDER = {1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7, 7: 0, 8: 0, 9: 0, 10: 0}
_QR_MAX_VERSION = 10
_QR_EC_LEVEL_M_BITS = 0b00   # L=01, M=00, Q=11, H=10


def _qr_data_capacity(version: int) -> int:
    ec, blocks = _QR_M_BLOCKS[version]
    return sum(n * d for n, d in blocks)


def _qr_choose_version(n_bytes: int) -> int:
    for v in range(1, _QR_MAX_VERSION + 1):
        cc_bits = 8 if v <= 9 else 16
        need_bits = 4 + cc_bits + 8 * n_bytes
        if need_bits <= _qr_data_capacity(v) * 8:
            return v
    raise BarcodeError("QR text is too long (%d bytes) — the built-in encoder supports up to %d bytes." % (
        n_bytes, _qr_data_capacity(_QR_MAX_VERSION) - 3))


def _qr_bits_to_codewords(version: int, payload: bytes) -> list[int]:
    cap = _qr_data_capacity(version)
    bits: list[int] = []

    def push(val: int, n: int) -> None:
        for i in range(n - 1, -1, -1):
            bits.append((val >> i) & 1)

    push(0b0100, 4)                               # byte mode
    push(len(payload), 8 if version <= 9 else 16)  # character count
    for b in payload:
        push(b, 8)
    # terminator (up to 4 zero bits)
    n_zeros = min(4, cap * 8 - len(bits))
    bits.extend([0] * n_zeros)
    # pad to a byte boundary
    while len(bits) % 8:
        bits.append(0)
    words = []
    for i in range(0, len(bits), 8):
        w = 0
        for b in bits[i:i + 8]:
            w = (w << 1) | b
        words.append(w)
    pad = (0xEC, 0x11)
    k = 0
    while len(words) < cap:
        words.append(pad[k % 2])
        k += 1
    return words


# ---- GF(256) Reed–Solomon
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256


def _gf_init() -> None:
    x = 1
    for i in range(255):
        _GF_EXP[i] = x
        _GF_LOG[x] = i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        _GF_EXP[i] = _GF_EXP[i - 255]


_gf_init()


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    """Generator polynomial coefficients (highest power first, leading 1 omitted)."""
    poly = [1]
    for i in range(degree):
        # multiply poly by (x - α^i)
        nxt = [0] * (len(poly) + 1)
        for j, c in enumerate(poly):
            nxt[j] ^= c
            nxt[j + 1] ^= _gf_mul(c, _GF_EXP[i])
        poly = nxt
    return poly[1:]


def _rs_remainder(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_generator(ec_len)
    rem = [0] * ec_len
    for d in data:
        factor = d ^ rem[0]
        rem = rem[1:] + [0]
        if factor:
            for i, g in enumerate(gen):
                rem[i] ^= _gf_mul(g, factor)
    return rem


def _qr_interleave(version: int, data_words: list[int]) -> list[int]:
    ec_len, groups = _QR_M_BLOCKS[version]
    blocks: list[list[int]] = []
    pos = 0
    for count, dlen in groups:
        for _ in range(count):
            blocks.append(data_words[pos:pos + dlen])
            pos += dlen
    ec_blocks = [_rs_remainder(b, ec_len) for b in blocks]
    out: list[int] = []
    max_d = max(len(b) for b in blocks)
    for i in range(max_d):
        for b in blocks:
            if i < len(b):
                out.append(b[i])
    for i in range(ec_len):
        for e in ec_blocks:
            out.append(e[i])
    return out


def _qr_format_bits(mask: int) -> int:
    data = (_QR_EC_LEVEL_M_BITS << 3) | mask
    rem = data << 10
    for i in range(4, -1, -1):
        if rem & (1 << (i + 10)):
            rem ^= 0x537 << i
    return ((data << 10) | rem) ^ 0x5412


def _qr_version_bits(version: int) -> int:
    rem = version << 12
    for i in range(5, -1, -1):
        if rem & (1 << (i + 12)):
            rem ^= 0x1F25 << i
    return (version << 12) | rem


def _qr_function_modules(version: int) -> tuple[list[list[bool]], list[list[bool]]]:
    n = 17 + 4 * version
    func = [[False] * n for _ in range(n)]
    dark = [[False] * n for _ in range(n)]

    def set_fn(r: int, c: int, v: bool) -> None:
        if 0 <= r < n and 0 <= c < n:
            func[r][c] = True
            dark[r][c] = v

    # finders + separators
    for (fr, fc) in ((0, 0), (0, n - 7), (n - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = fr + dr, fc + dc
                if not (0 <= r < n and 0 <= c < n):
                    continue
                in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                if not in_outer:
                    set_fn(r, c, False)                        # separator
                else:
                    ring = dr in (0, 6) or dc in (0, 6)
                    core = 2 <= dr <= 4 and 2 <= dc <= 4
                    set_fn(r, c, ring or core)
    # timing patterns
    for i in range(8, n - 8):
        if not func[6][i]:
            set_fn(6, i, i % 2 == 0)
        if not func[i][6]:
            set_fn(i, 6, i % 2 == 0)
    # alignment patterns
    centers = _QR_ALIGN[version]
    for r in centers:
        for c in centers:
            if (r < 9 and c < 9) or (r < 9 and c > n - 10) or (r > n - 10 and c < 9):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    rr, cc = r + dr, c + dc
                    if 0 <= rr < n and 0 <= cc < n and not func[rr][cc]:
                        set_fn(rr, cc, max(abs(dr), abs(dc)) != 1)
    # dark module + reserve format areas
    set_fn(4 * version + 9, 8, True)
    for i in range(9):
        if not func[8][i]:
            set_fn(8, i, False)
        if not func[i][8]:
            set_fn(i, 8, False)
    for i in range(8):
        if not func[8][n - 1 - i]:
            set_fn(8, n - 1 - i, False)
        if not func[n - 1 - i][8]:
            set_fn(n - 1 - i, 8, False)
    # version info areas (v >= 7)
    if version >= 7:
        for i in range(6):
            for j in range(3):
                set_fn(n - 11 + j, i, False)
                set_fn(i, n - 11 + j, False)
    return func, dark


def _qr_place_format(dark: list[list[bool]], mask: int) -> None:
    n = len(dark)
    bits = _qr_format_bits(mask)
    # bit 14 = MSB
    def bit(i: int) -> bool:
        return bool((bits >> i) & 1)

    # around top-left finder
    coords_a = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
                (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
    for idx, (r, c) in enumerate(coords_a):
        dark[r][c] = bit(14 - idx)
    # second copy: bottom-left column 8 and top-right row 8
    coords_b = [(n - 1, 8), (n - 2, 8), (n - 3, 8), (n - 4, 8), (n - 5, 8), (n - 6, 8), (n - 7, 8),
                (8, n - 8), (8, n - 7), (8, n - 6), (8, n - 5), (8, n - 4), (8, n - 3), (8, n - 2), (8, n - 1)]
    for idx, (r, c) in enumerate(coords_b):
        dark[r][c] = bit(14 - idx)


def _qr_place_version(dark: list[list[bool]], version: int) -> None:
    if version < 7:
        return
    n = len(dark)
    bits = _qr_version_bits(version)
    for i in range(18):
        b = bool((bits >> i) & 1)
        r = i // 3
        c = n - 11 + (i % 3)
        dark[r][c] = b
        dark[c][r] = b


def _qr_mask_cond(mask: int, r: int, c: int) -> bool:
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return (r // 2 + c // 3) % 2 == 0
    if mask == 5:
        return (r * c) % 2 + (r * c) % 3 == 0
    if mask == 6:
        return ((r * c) % 2 + (r * c) % 3) % 2 == 0
    return ((r + c) % 2 + (r * c) % 3) % 2 == 0


def _qr_penalty(m: list[list[bool]]) -> int:
    n = len(m)
    score = 0
    # Rule 1: runs of 5+ same colour in rows/cols
    for line in [m[r] for r in range(n)] + [[m[r][c] for r in range(n)] for c in range(n)]:
        run = 1
        for i in range(1, n):
            if line[i] == line[i - 1]:
                run += 1
            else:
                if run >= 5:
                    score += run - 2
                run = 1
        if run >= 5:
            score += run - 2
    # Rule 2: 2×2 blocks of same colour
    for r in range(n - 1):
        for c in range(n - 1):
            v = m[r][c]
            if v == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1]:
                score += 3
    # Rule 3: finder-like 1:1:3:1:1 patterns with 4-module light margin
    pat1 = [True, False, True, True, True, False, True, False, False, False, False]
    pat2 = [False, False, False, False, True, False, True, True, True, False, True]

    def check_line(line: list[bool]) -> int:
        cnt = 0
        for i in range(len(line) - 10):
            seg = line[i:i + 11]
            if seg == pat1 or seg == pat2:
                cnt += 40
        return cnt

    for r in range(n):
        score += check_line(m[r])
        score += check_line([m[rr][r] for rr in range(n)])
    # Rule 4: balance
    dark_n = sum(1 for row in m for v in row if v)
    percent = dark_n * 100.0 / (n * n)
    score += int(abs(percent - 50) // 5) * 10
    return score


def qr_matrix(text: str, ecl: str = "M") -> dict:
    """Encode text as a QR Code (byte mode, EC level M, versions 1–10).

    Returns {"version", "size", "mask", "modules": [[bool …] …]} — no quiet zone included.
    """
    if ecl.upper() != "M":
        raise BarcodeError("Only EC level M is supported by the built-in encoder.")
    if text is None or str(text) == "":
        raise BarcodeError("QR text is empty.")
    payload = str(text).encode("utf-8")
    if len(payload) > 213:
        raise BarcodeError("QR text is too long — up to 213 bytes (UTF-8).")
    version = _qr_choose_version(len(payload))
    data_words = _qr_bits_to_codewords(version, payload)
    codewords = _qr_interleave(version, data_words)
    n = 17 + 4 * version
    func, fn_dark = _qr_function_modules(version)
    total_bits = len(codewords) * 8 + _QR_REMAINDER[version]
    bitstream = []
    for w in codewords:
        for i in range(7, -1, -1):
            bitstream.append((w >> i) & 1)
    bitstream.extend([0] * _QR_REMAINDER[version])
    assert len(bitstream) == total_bits

    # base matrix: function patterns (finders, timing, alignment, dark module) + data bits
    dark_base = [row[:] for row in fn_dark]
    _qr_place_version(dark_base, version)
    # data placement — zigzag pairs of columns right-to-left, skipping the vertical timing column
    bit_idx = 0
    col = n - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(n - 1, -1, -1) if upward else range(n)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if c < 0 or func[r][c]:
                    continue
                v = bool(bitstream[bit_idx]) if bit_idx < len(bitstream) else False
                bit_idx += 1
                dark_base[r][c] = v
        col -= 2
        upward = not upward

    best = None
    for mask in range(8):
        m = [[False] * n for _ in range(n)]
        for r in range(n):
            for c in range(n):
                v = dark_base[r][c]
                if not func[r][c] and _qr_mask_cond(mask, r, c):
                    v = not v
                m[r][c] = v
        _qr_place_format(m, mask)   # format modules are always rendered unmasked
        # dark module must stay dark after format placement
        m[4 * version + 9][8] = True
        pen = _qr_penalty(m)
        if best is None or pen < best[0]:
            best = (pen, mask, m)
    return {"version": version, "size": n, "mask": best[1], "modules": best[2]}


def qr_layout(text: str, size_mm: float) -> dict:
    """Vector layout of a QR Code whose TOTAL width (incl. 4-module quiet zone) is size_mm."""
    size_mm = float(size_mm)
    if not (math.isfinite(size_mm) and size_mm > 0):
        raise BarcodeError("QR size must be a positive number of millimetres.")
    qr = qr_matrix(text)
    n = qr["size"]
    total = n + 8
    module = size_mm / total
    rects = []
    rows = qr["modules"]
    for y in range(n):
        x = 0
        while x < n:
            if rows[y][x]:
                x0 = x
                while x < n and rows[y][x]:
                    x += 1
                rects.append([(x0 + 4) * module, (y + 4) * module, (x - x0) * module, module])
            else:
                x += 1
    return {"kind": "qr", "data": str(text), "width": size_mm, "height": size_mm,
            "module": module, "version": qr["version"], "mask": qr["mask"],
            "rects": rects, "digits": []}


# =========================================================================== specs

MAX_QR_BYTES = 213
MAX_BARCODE_SIZE = 200.0
MIN_BARCODE_SIZE = 8.0


def make_spec(face: str, btype: str, data: str, size_mm: float) -> dict | None:
    """Validate one barcode spec. Returns None when disabled/invalid (never raises)."""
    t = str(btype or "").strip().lower()
    if t in ("", "none", "off"):
        return None
    if t in ("ean13", "ean-13", "ean_13", "ean"):
        try:
            d13 = normalize_ean13(data)
        except BarcodeError:
            return None
        size = _clamp_size(size_mm, 37.0)
        return {"face": str(face or ""), "type": "ean13", "data": d13, "size": size}
    if t == "qr":
        txt = str(data or "")
        if not txt.strip() or len(txt.encode("utf-8")) > MAX_QR_BYTES:
            return None
        size = _clamp_size(size_mm, 25.0)
        return {"face": str(face or ""), "type": "qr", "data": txt, "size": size}
    return None


def _clamp_size(v, default: float) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(f):
        return default
    return max(MIN_BARCODE_SIZE, min(MAX_BARCODE_SIZE, f))


def layout_for(spec: dict) -> dict | None:
    """Layout for a validated spec dict (None when invalid)."""
    if not isinstance(spec, dict):
        return None
    t = spec.get("type")
    try:
        if t == "ean13":
            return ean13_layout(spec.get("data"), spec.get("size") or 37.0)
        if t == "qr":
            return qr_layout(spec.get("data"), spec.get("size") or 25.0)
    except BarcodeError:
        return None
    return None


def face_bboxes(doc: dict) -> dict:
    """Panel face bounding boxes in flat-sheet coordinates (y down), keyed by face id.

    Mirrors printkit.doc_faces() for both rig models (model faces with y-up polys) and the
    curved pillow box (model panels front/back).
    """
    out: dict = {}
    model = doc.get("model") or {}
    if model.get("type") == "rig":
        for f in model.get("faces") or []:
            poly = f.get("poly") or []
            if len(poly) < 3:
                continue
            xs = [p[0] for p in poly]
            ys = [-p[1] for p in poly]
            out[str(f.get("id"))] = (min(xs), min(ys), max(xs), max(ys))
    elif model.get("type") == "pillow":
        for fid in ("front", "back"):
            poly = (model.get("panels") or {}).get(fid)
            if not poly or len(poly) < 3:
                continue
            xs = [p[0] for p in poly]
            ys = [min(p[1] for p in poly), max(p[1] for p in poly)]
            out[fid] = (min(xs), min(ys), max(xs), max(ys))
    return out


def place_in_face(bbox: tuple, spec: dict) -> dict | None:
    """Place one barcode layout at the bottom-centre of a face bbox (sheet mm, y down).

    Returns {"layout", "x", "y", "w", "h"} where x/y is the top-left of the barcode box
    (already scaled down when the requested size does not fit the face).
    """
    x0, y0, x1, y1 = bbox
    fw, fh = x1 - x0, y1 - y0
    if fw < 12 or fh < 12:
        return None
    size = float(spec.get("size") or 0)
    kind = spec.get("type")
    ratio = EAN13_HEIGHT_RATIO if kind == "ean13" else 1.0
    max_w = fw * 0.86
    max_h = fh * 0.5
    w = min(size, max_w, max_h / ratio)
    if w < MIN_BARCODE_SIZE:
        return None
    lay = layout_for({**spec, "size": w})
    if not lay:
        return None
    h = lay["height"]
    bx = (x0 + x1) / 2.0 - w / 2.0
    margin = max(2.0, min(6.0, fh * 0.08))
    by = y1 - margin - h
    if by < y0 + 1.0:
        by = y0 + 1.0
    return {"layout": lay, "x": bx, "y": by, "w": w, "h": h}


def normalize_specs(raw_list, bboxes: dict) -> list[dict]:
    """Normalise a client-supplied list of barcode specs against the doc's faces."""
    out = []
    if not isinstance(raw_list, list):
        return out
    for it in raw_list[:8]:
        if not isinstance(it, dict):
            continue
        face = str(it.get("f") or it.get("face") or "")
        if face not in bboxes:
            continue
        spec = make_spec(face, it.get("t") or it.get("type"), it.get("d") if it.get("d") is not None else it.get("data"), it.get("s") if it.get("s") is not None else it.get("size"))
        if spec:
            spec["face"] = face
            out.append(spec)
    return out
