"""Programmatic vector generator for all 160 Box Drawing (U+2500..U+257F)
and Block Elements (U+2580..U+259F) glyphs for Inter Mono.

All glyphs share the same terminal grid:
- Horizontal: [0, 1232] (center XM = 616), with slight overlap at solid joins
- Vertical: [DESCENDER, ASCENDER], centred on the terminal row
Always upright even in Italic / Bold Italic styles so TUI borders align without gaps.
"""

from __future__ import annotations
import math
import unicodedata
import pathops

from metrics import ASCENDER, BOX_MID_Y, CAP_HEIGHT, CELL_WIDTH, DESCENDER, HALF_CELL, UPM

X0 = 0.0
X1 = float(CELL_WIDTH)       # 1232.0
XM = float(HALF_CELL)        # 616.0
Y0 = float(DESCENDER)
Y1 = float(ASCENDER)
YM = float(BOX_MID_Y)
CELL_H = Y1 - Y0
# A pair of solid arms overlaps by 72 units to cover fractional pixel
# gaps when the terminal rounds cell origins. Keep the junction fixed.
BOX_OVERHANG = 36
POWERLINE_CPS = {0xE0A0, 0xE0A1, 0xE0A2, 0xE0B0, 0xE0B1, 0xE0B2, 0xE0B3}
# At 13 pt, iTerm2 rounds the 7.82 pt advance to 8 pt. Both triangles
# use that span for the diagonals, keeping their tips in place.
SEPARATOR_WIDTH = CELL_WIDTH + 28
# The widest rounded cell between 10 and 32 ppem is 7 px at 11 ppem.
# Extend the flat edge of solid fills to cover the last column. Keep the
# advance and all fractional block boundaries on the original grid.
SOLID_EDGE = math.ceil(7 * UPM / 11)
SEPARATOR_EXTENTS = {0xE0B0: SEPARATOR_WIDTH, 0xE0B2: SOLID_EDGE}


def _rect(xa: float, ya: float, xb: float, yb: float) -> pathops.Path:
    p = pathops.Path()
    if xb <= xa or yb <= ya:
        return p
    pen = p.getPen()
    pen.moveTo((xa, ya))
    pen.lineTo((xb, ya))
    pen.lineTo((xb, yb))
    pen.lineTo((xa, yb))
    pen.closePath()
    return p


def _union_all(paths: list[pathops.Path]) -> pathops.Path:
    acc = pathops.Path()
    for p in paths:
        if len(p) == 0:
            continue
        if len(acc) == 0:
            acc = p
        else:
            acc = pathops.op(acc, p, pathops.PathOp.UNION)
    return pathops.simplify(acc, fix_winding=True)


def _diff(a: pathops.Path, b: pathops.Path) -> pathops.Path:
    if len(b) == 0:
        return pathops.simplify(a, fix_winding=True)
    return pathops.simplify(pathops.op(a, b, pathops.PathOp.DIFFERENCE), fix_winding=True)


def _polygon(*points: tuple[float, float]) -> pathops.Path:
    path = pathops.Path()
    pen = path.getPen()
    pen.moveTo(points[0])
    for point in points[1:]:
        pen.lineTo(point)
    pen.closePath()
    return pathops.simplify(path, fix_winding=True)


def _disk(x: float, y: float, radius: float) -> pathops.Path:
    path = pathops.Path()
    pen = path.getPen()
    pen.moveTo((x + radius, y))
    k = 0.55228475
    for dx, dy in ((radius, 0), (0, radius), (-radius, 0), (0, -radius)):
        pen.curveTo((x + dx - k * dy, y + dy + k * dx),
                    (x - dy + k * dx, y + dx + k * dy), (x - dy, y + dx))
    pen.closePath()
    return path


def generate_powerline_glyphs(is_bold: bool) -> dict[int, tuple[str, pathops.Path]]:
    """Original single-cell Powerline symbols. Only the separators span the line."""
    w = 192 if is_bold else 154
    h = w / 2
    # A smooth fork with a round terminal for the version-control branch.
    fork = pathops.Path()
    pen = fork.getPen()
    pen.moveTo((256 - h, 220))
    pen.curveTo((256 - h, 820), (902 - h, 490), (902 - h, 1100))
    pen.lineTo((902 + h, 1100))
    pen.curveTo((902 + h, 354), (256 + h, 682), (256 + h, 220))
    pen.closePath()
    branch = _union_all([_rect(256 - h, 0, 256 + h, CAP_HEIGHT), fork,
                         _disk(902, 1210, 244 if is_bold else 220)])

    # These two small capitals need lighter strokes than the full-height
    # branch. Keep an open diagonal in N and a clear gap below the foot of L.
    stem = 164 if is_bold else 132
    left, right = 192, CELL_WIDTH - 192
    l_base, n_top = 836, 680
    n_left = right - 584
    line_number = _union_all([
        _rect(left, l_base, left + stem, CAP_HEIGHT),
        _rect(left, l_base, left + 492, l_base + stem - 10),
        _rect(n_left, 0, n_left + stem, n_top),
        _rect(right - stem, 0, right, n_top),
        _polygon((n_left, n_top), (n_left + stem, n_top), (right, 0), (right - stem, 0)),
    ])

    # Shackle above a solid lock with an inset keyhole.
    outer = _union_all([_disk(XM, 1100, 390), _rect(XM - 390, 720, XM + 390, 1100)])
    inner = _union_all([_disk(XM, 1100, 390 - w), _rect(XM - 390 + w, 700, XM + 390 - w, 1100)])
    body = _union_all([_diff(outer, inner), _rect(116, 0, 1116, 850)])
    keyhole = _union_all([_disk(XM, 536, 142), _rect(XM - 76, 184, XM + 76, 536)])
    lock = _diff(body, keyhole)

    paths = {0xE0A0: branch, 0xE0A1: line_number, 0xE0A2: lock}
    # Centre the tip between the two middle pixel rows with Core Text
    # smoothing. Clip the lower diagonal at the row edge to keep both
    # slopes equal without painting into the following line.
    tip = YM - 16
    foot = SEPARATOR_WIDTH * (1 - (tip - Y0) / (Y1 - tip))
    paths[0xE0B0] = _polygon((0, Y0), (foot, Y0), (SEPARATOR_WIDTH, tip), (0, Y1))
    paths[0xE0B2] = _polygon(
        (SOLID_EDGE, Y0), (SEPARATOR_WIDTH - foot, Y0), (0, tip),
        (SEPARATOR_WIDTH, Y1), (SOLID_EDGE, Y1),
    )
    for cp, start, end in ((0xE0B0, X0, X1), (0xE0B2, X1, X0)):
        inset = math.copysign(236 if is_bold else 180, end - start)
        paths[cp + 1] = _polygon(
            (start, Y0), (start + inset, Y0), (end, YM), (start + inset, Y1),
            (start, Y1), (end - inset, YM),
        )
    return {cp: (f"uni{cp:04X}", path) for cp, path in paths.items()}


def _stroke_params(is_bold: bool) -> tuple[float, float, float, float]:
    """Returns (h_light, h_heavy, dbl_outer_half, dbl_inner_half)."""
    if is_bold:
        # Light=212 (h=106), Heavy=384 (h=192), Double bar=156, gap=176 -> outer=244, inner=88
        return (106.0, 192.0, 244.0, 88.0)
    # Light=160 (h=80), Heavy=320 (h=160), Double bar=136, gap=168 -> outer=220, inner=84
    return (80.0, 160.0, 220.0, 84.0)


def _build_dashed(horizontal: bool, n_dashes: int, half_t: float) -> pathops.Path:
    # Balanced dash-to-gap rhythm within the cell so adjacent cells repeat seamlessly
    span = (X1 - X0) if horizontal else (Y1 - Y0)
    origin = X0 if horizontal else Y0
    step = span / n_dashes
    gap = step * 0.34
    dash_len = step - gap
    rects: list[pathops.Path] = []
    for i in range(n_dashes):
        start = origin + i * step + 0.5 * gap
        end = start + dash_len
        if horizontal:
            rects.append(_rect(start, YM - half_t, end, YM + half_t))
        else:
            rects.append(_rect(XM - half_t, start, XM + half_t, end))
    return _union_all(rects)


def _build_arc(corner: str, half_t: float) -> pathops.Path:
    """Rounded quarter-circle box corner (U+256D..U+2570) with cubic Bezier arc."""
    r = 460.0
    k_bez = 0.5522847498
    ro = r + half_t
    ri = max(40.0, r - half_t)

    # corner in {'DR' (╭), 'DL' (╮), 'UL' (╯), 'UR' (╰)}
    sx = 1.0 if "R" in corner else -1.0
    sy = -1.0 if "D" in corner else 1.0

    cx = XM + sx * r
    cy = YM + sy * r
    x_edge = X1 + BOX_OVERHANG if sx > 0 else X0 - BOX_OVERHANG
    y_edge = Y0 if sy < 0 else Y1

    p = pathops.Path()
    pen = p.getPen()
    # Trace annular ring + straight extensions to cell edges
    # Start at y_edge on outer vertical edge (XM - sx*half_t)
    x_vo = XM - sx * half_t
    x_vi = XM + sx * half_t
    y_ho = YM - sy * half_t
    y_hi = YM + sy * half_t

    pen.moveTo((x_vo, y_edge))
    pen.lineTo((x_vo, cy))
    # Outer quarter arc from (cx - sx*ro, cy) to (cx, cy - sy*ro) = (cx, y_ho)
    pen.curveTo(
        (cx - sx * ro, cy - sy * ro * k_bez),
        (cx - sx * ro * k_bez, cy - sy * ro),
        (cx, y_ho),
    )
    pen.lineTo((x_edge, y_ho))
    pen.lineTo((x_edge, y_hi))
    pen.lineTo((cx, y_hi))
    # Inner quarter arc back from (cx, cy - sy*ri) to (cx - sx*ri, cy) = (x_vi, cy)
    pen.curveTo(
        (cx - sx * ri * k_bez, cy - sy * ri),
        (cx - sx * ri, cy - sy * ri * k_bez),
        (x_vi, cy),
    )
    pen.lineTo((x_vi, y_edge))
    pen.closePath()
    return pathops.simplify(p, fix_winding=True)


def _build_diagonal(mode: str, half_t: float) -> pathops.Path:
    """Cell-clipped diagonal lines U+2571 (╱), U+2572 (╲), U+2573 (╳)."""
    cell_box = _rect(X0, Y0, X1, Y1)
    dx = X1 - X0
    dy = Y1 - Y0
    length = math.hypot(dx, dy)
    # Perpendicular normal vector scaled to half_t * 1.06 for visual weight parity
    ht = half_t * 1.06

    def _diag_strip(xa: float, ya: float, xb: float, yb: float) -> pathops.Path:
        vx, vy = xb - xa, yb - ya
        nx, ny = -vy / length * ht, vx / length * ht
        # Extend endpoints slightly outside cell before clipping to cell_box
        ex, ey = vx * 0.2, vy * 0.2
        p = pathops.Path()
        pen = p.getPen()
        pen.moveTo((xa - ex + nx, ya - ey + ny))
        pen.lineTo((xb + ex + nx, yb + ey + ny))
        pen.lineTo((xb + ex - nx, yb + ey - ny))
        pen.lineTo((xa - ex - nx, ya - ey - ny))
        pen.closePath()
        return pathops.op(p, cell_box, pathops.PathOp.INTERSECTION)

    parts: list[pathops.Path] = []
    if mode in ("slash", "cross"):
        parts.append(_diag_strip(X0, Y0, X1, Y1))
    if mode in ("backslash", "cross"):
        parts.append(_diag_strip(X0, Y1, X1, Y0))
    return _union_all(parts)


def _build_junction(L: int, R: int, U: int, D: int, is_bold: bool) -> pathops.Path:
    """Constructs any combination of arms L, R, U, D in {0=none, 1=light, 2=heavy, 3=double}."""
    h1, h2, do, di = _stroke_params(is_bold)
    left, right = X0 - BOX_OVERHANG, X1 + BOX_OVERHANG

    def outer_h(arm: int) -> float:
        return {0: 0.0, 1: h1, 2: h2, 3: do}[arm]

    # Step 1: Double arms body & inner open channels
    dbl_bodies: list[pathops.Path] = []
    dbl_cuts: list[pathops.Path] = []

    if L == 3:
        ext_r = do if (R == 3 or U == 3 or D == 3) else outer_h(max(U, D))
        dbl_bodies.append(_rect(left, YM - do, XM + ext_r, YM + do))
        cut_r = (XM + di) if (R == 3 or U == 3 or D == 3) else (XM - outer_h(max(U, D)))
        dbl_cuts.append(_rect(left - 10.0, YM - di, cut_r, YM + di))
    if R == 3:
        ext_l = do if (L == 3 or U == 3 or D == 3) else outer_h(max(U, D))
        dbl_bodies.append(_rect(XM - ext_l, YM - do, right, YM + do))
        cut_l = (XM - di) if (L == 3 or U == 3 or D == 3) else (XM + outer_h(max(U, D)))
        dbl_cuts.append(_rect(cut_l, YM - di, right + 10.0, YM + di))
    if U == 3:
        ext_d = do if (D == 3 or L == 3 or R == 3) else outer_h(max(L, R))
        dbl_bodies.append(_rect(XM - do, YM - ext_d, XM + do, Y1))
        cut_d = (YM - di) if (D == 3 or L == 3 or R == 3) else (YM + outer_h(max(L, R)))
        dbl_cuts.append(_rect(XM - di, cut_d, XM + di, Y1 + 10.0))
    if D == 3:
        ext_u = do if (U == 3 or L == 3 or R == 3) else outer_h(max(L, R))
        dbl_bodies.append(_rect(XM - do, Y0, XM + do, YM + ext_u))
        cut_u = (YM + di) if (U == 3 or L == 3 or R == 3) else (YM - outer_h(max(L, R)))
        dbl_cuts.append(_rect(XM - di, Y0 - 10.0, XM + di, cut_u))

    dbl_shape = _diff(_union_all(dbl_bodies), _union_all(dbl_cuts))

    # Step 2: Single / Heavy arms (1 or 2)
    s_bodies: list[pathops.Path] = []
    if L in (1, 2):
        hl = outer_h(L)
        if U == 3 and D == 3 and R == 0:
            # ╡: terminate against left bar of ║ so ║'s channel stays open!
            end_x = XM - di
        else:
            end_x = XM + max(outer_h(U) if U in (1, 2) else 0.0, outer_h(D) if D in (1, 2) else 0.0, hl if R in (1, 2) else 0.0)
            if R == 0 and (U == 3 or D == 3) and not (U == 3 and D == 3):
                end_x = XM + do
        s_bodies.append(_rect(left, YM - hl, end_x, YM + hl))

    if R in (1, 2):
        hr = outer_h(R)
        if U == 3 and D == 3 and L == 0:
            # ╟: terminate against right bar of ║
            start_x = XM + di
        else:
            start_x = XM - max(outer_h(U) if U in (1, 2) else 0.0, outer_h(D) if D in (1, 2) else 0.0, hr if L in (1, 2) else 0.0)
            if L == 0 and (U == 3 or D == 3) and not (U == 3 and D == 3):
                start_x = XM - do
        s_bodies.append(_rect(start_x, YM - hr, right, YM + hr))

    if U in (1, 2):
        hu = outer_h(U)
        if L == 3 and R == 3 and D == 0:
            # ╧: terminate against upper bar of ═
            start_y = YM + di
        else:
            start_y = YM - max(outer_h(L) if L in (1, 2) else 0.0, outer_h(R) if R in (1, 2) else 0.0, hu if D in (1, 2) else 0.0)
            if D == 0 and (L == 3 or R == 3) and not (L == 3 and R == 3):
                start_y = YM - do
        s_bodies.append(_rect(XM - hu, start_y, XM + hu, Y1))

    if D in (1, 2):
        hd = outer_h(D)
        if L == 3 and R == 3 and U == 0:
            # ╤: terminate against lower bar of ═
            end_y = YM - di
        else:
            end_y = YM + max(outer_h(L) if L in (1, 2) else 0.0, outer_h(R) if R in (1, 2) else 0.0, hd if U in (1, 2) else 0.0)
            if U == 0 and (L == 3 or R == 3) and not (L == 3 and R == 3):
                end_y = YM + do
        s_bodies.append(_rect(XM - hd, Y0, XM + hd, end_y))

    return _union_all([dbl_shape] + s_bodies)


def parse_box_drawing_arms(uname: str) -> tuple[int, int, int, int]:
    """Parses official Unicode BOX DRAWINGS name into exact (L, R, U, D) arm weights
    in {0=none, 1=light/single, 2=heavy, 3=double}."""
    spec = uname.replace("BOX DRAWINGS ", "")
    wmap = {"LIGHT": 1, "SINGLE": 1, "HEAVY": 2, "DOUBLE": 3}

    L = R = U = D = 0
    clauses = spec.split(" AND ")

    current_w = 0
    # Note: In Unicode names, weight can precede directions ("LIGHT DOWN AND RIGHT",
    # "HEAVY UP AND LIGHT HORIZONTAL") or follow directions ("DOWN SINGLE AND RIGHT DOUBLE",
    # "VERTICAL LIGHT AND HORIZONTAL HEAVY").
    for clause in clauses:
        tokens = clause.split()
        clause_w = 0
        dirs: list[str] = []
        for tok in tokens:
            if tok in wmap:
                clause_w = wmap[tok]
                current_w = clause_w
            elif tok in ("LEFT", "RIGHT", "UP", "DOWN", "HORIZONTAL", "VERTICAL"):
                dirs.append(tok)
        w = clause_w if clause_w != 0 else current_w
        for d in dirs:
            if d == "LEFT":
                L = w
            elif d == "RIGHT":
                R = w
            elif d == "UP":
                U = w
            elif d == "DOWN":
                D = w
            elif d == "HORIZONTAL":
                L = R = w
            elif d == "VERTICAL":
                U = D = w
    return (L, R, U, D)


def box_overhang(cp: int) -> tuple[int, int]:
    """Return positive left and right extensions for solid horizontal box arms."""
    if not 0x2500 <= cp < 0x2580:
        return 0, 0
    name = unicodedata.name(chr(cp))
    if "DASH" in name or "DIAGONAL" in name:
        return 0, 0
    left, right, _, _ = parse_box_drawing_arms(name)
    return (BOX_OVERHANG if left else 0, BOX_OVERHANG if right else 0)


def _build_shade(density: str) -> pathops.Path:
    """Seamless tiling shade blocks: U+2591 (░ 25%), U+2592 (▒ 50%), U+2593 (▓ 75%)."""
    cols = 4
    rows = 8
    cw = (X1 - X0) / cols  # 308.0 exact
    rh = CELL_H / rows

    if density == "medium":
        # 50% crisp checkerboard
        rects = []
        for r in range(rows):
            for c in range(cols):
                if (r + c) % 2 == 0:
                    rects.append(_rect(X0 + c * cw, Y0 + r * rh, X0 + (c + 1) * cw, Y0 + (r + 1) * rh))
        return _union_all(rects)

    # Only half the tiles carry a dot, so each square must cover half
    # its tile. Keep the same checkerboard phase across all three levels.
    radius = round(math.sqrt(cw * rh / 2) / 2)
    dark = density == "dark"
    dots = []
    for r in range(rows):
        for c in range(cols):
            if (r + c) % 2 == int(dark):
                cx = X0 + (c + 0.5) * cw
                cy = Y0 + (r + 0.5) * rh
                dots.append(_rect(cx - radius, cy - radius, cx + radius, cy + radius))
    pattern = _union_all(dots)
    return _diff(_rect(X0, Y0, X1, Y1), pattern) if dark else pattern


def generate_box_and_block_glyphs(is_bold: bool) -> dict[int, tuple[str, pathops.Path]]:
    """Generates all 160 glyphs in U+2500..U+259F mapped as {codepoint: (glyph_name, path)}."""
    h1, h2, _, _ = _stroke_params(is_bold)
    glyphs: dict[int, tuple[str, pathops.Path]] = {}

    # 1. Box Drawing U+2500..U+257F (128 glyphs)
    for cp in range(0x2500, 0x2580):
        gname = f"uni{cp:04X}"
        uname = unicodedata.name(chr(cp))

        if "DASH" in uname:
            ht = h2 if "HEAVY" in uname else h1
            horiz = "HORIZONTAL" in uname
            n_d = 2 if "DOUBLE DASH" in uname else (3 if "TRIPLE DASH" in uname else 4)
            path = _build_dashed(horiz, n_d, ht)
        elif "ARC" in uname:
            corner = (
                "DR" if "DOWN AND RIGHT" in uname else
                "DL" if "DOWN AND LEFT" in uname else
                "UL" if "UP AND LEFT" in uname else "UR"
            )
            path = _build_arc(corner, h1)
        elif "DIAGONAL" in uname:
            mode = (
                "cross" if "CROSS" in uname else
                "slash" if "UPPER RIGHT TO LOWER LEFT" in uname else "backslash"
            )
            path = _build_diagonal(mode, h1)
        else:
            L, R, U, D = parse_box_drawing_arms(uname)
            path = _build_junction(L, R, U, D, is_bold)

        assert len(path) > 0, f"Empty Box Drawing path for U+{cp:04X} ({uname})"
        glyphs[cp] = (gname, path)

    # 2. Block Elements U+2580..U+259F (32 glyphs)
    eighths_map = {
        "ONE EIGHTH": 1,
        "ONE QUARTER": 2,
        "THREE EIGHTHS": 3,
        "HALF": 4,
        "FIVE EIGHTHS": 5,
        "THREE QUARTERS": 6,
        "SEVEN EIGHTHS": 7,
    }

    for cp in range(0x2580, 0x25A0):
        gname = f"uni{cp:04X}"
        uname = unicodedata.name(chr(cp))

        if cp == 0x2580:  # UPPER HALF BLOCK
            path = _rect(X0, YM, X1, Y1)
        elif 0x2581 <= cp <= 0x2587:  # LOWER k/8 BLOCK
            k = cp - 0x2580
            path = _rect(X0, Y0, X1, Y0 + CELL_H * (k / 8.0))
        elif cp == 0x2588:  # FULL BLOCK
            path = _rect(X0, Y0, SOLID_EDGE, Y1)
        elif 0x2589 <= cp <= 0x258F:  # LEFT (8-k)/8 BLOCK
            k = 0x2590 - cp  # 2589 -> 7/8 ... 258F -> 1/8
            path = _rect(X0, Y0, X0 + (X1 - X0) * (k / 8.0), Y1)
        elif cp == 0x2590:  # RIGHT HALF BLOCK
            path = _rect(XM, Y0, X1, Y1)
        elif cp == 0x2591:
            path = _build_shade("light")
        elif cp == 0x2592:
            path = _build_shade("medium")
        elif cp == 0x2593:
            path = _build_shade("dark")
        elif cp == 0x2594:  # UPPER ONE EIGHTH BLOCK
            path = _rect(X0, Y1 - CELL_H / 8.0, X1, Y1)
        elif cp == 0x2595:  # RIGHT ONE EIGHTH BLOCK
            path = _rect(X1 - (X1 - X0) / 8.0, Y0, X1, Y1)
        else:
            # U+2596..U+259F Quadrant combinations
            q_parts: list[pathops.Path] = []
            if "UPPER LEFT" in uname:
                q_parts.append(_rect(X0, YM, XM, Y1))
            if "UPPER RIGHT" in uname:
                q_parts.append(_rect(XM, YM, X1, Y1))
            if "LOWER LEFT" in uname:
                q_parts.append(_rect(X0, Y0, XM, YM))
            if "LOWER RIGHT" in uname:
                q_parts.append(_rect(XM, Y0, X1, YM))
            path = _union_all(q_parts)

        assert len(path) > 0, f"Empty Block Element path for U+{cp:04X} ({uname}) {eighths_map}"
        glyphs[cp] = (gname, path)

    return glyphs
