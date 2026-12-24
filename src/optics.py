"""Optical adjustments shared by the desktop and web builds."""
from __future__ import annotations

import unicodedata
from fontTools.otlLib.builder import (buildAnchor, buildLookup, buildMarkBasePosSubtable,
                                     buildPairPosGlyphs, buildValue)
from fontTools.pens.recordingPen import RecordingPen
from fontTools.ttLib import TTFont
import pathops

from arrows import ARROWS, ARROW_MARGINS, make_arrows
from engine import (BaseTransformRecord, MonospaceEngine, draw_glyph_recording,
                    record_to_skia_path, skia_bounds_unsheared)
from metrics import (ASCENDER, BOX_MID_Y, CAP_HEIGHT, CELL_WIDTH, DESCENDER, HALF_CELL, ITALIC_PIVOT_Y,
                     MIN_SIDE_BEARING, OPERATOR_CENTER_Y, X_HEIGHT)

CIRCLED_OPERATORS = "⊕⊖⊗⊘⨸"
OGONEK_INSET = 80
# Additional tones without a precomposed outline in the shipped repertoire.
CAP_TONES = {"\u0301": "ĀĪŪȲÁÉÍÓÚÝ", "\u0300": "ĀĪŪȲÀÈÌÒÙỲ", "\u0304": "ÁÉÍÓÚÝ"}
AXIS_SYMBOLS = "‐‑‒–—•‣▪◦∅∞∶⌘⌄⌅⎋⌧⌫⌦⌥⎇⏏⏎※¤∑∏∫○●◯▲△▶▷▼▽◀◁◆◇⚠" + CIRCLED_OPERATORS + ARROWS

# Only this subset is fitted directly from the proportional Inter masters.
# Other symbols are drawn separately, including arrows and terminal signs.
_SOURCE_MARGINS = {
    "⏎": (-28, 24), "⇧": (-16, -16), "⇪": (-16, -16),
    "⎋": (16, 16), "※": (-16, -16), "⌘": (16, 16),
    "∞": (16, 16), "⏏": (8, 8), "⚠": (-12, -12),
    "▶": (16, -8), "▷": (16, -8), "◀": (-8, 16), "◁": (-8, 16),
    **dict.fromkeys("○●▲△▼▽", (-8, -8)),
    **dict.fromkeys(CIRCLED_OPERATORS + "◯∅◆◇", (-12, -12)),
}

# Ink margins in the 1232-unit advance. Negative values are projections.
# Keep the flat sides of keys and pointers clear of adjacent verticals.
SYMBOL_MARGINS = {
    **_SOURCE_MARGINS, **ARROW_MARGINS,
    "⌫": (-28, 24), "⌦": (24, -28), "‾": (0, 0),
    "►": (16, -8), "▻": (16, -8), "◄": (-8, 16), "◅": (-8, 16),
    **dict.fromkeys("◉◎⋯⋰⋱", (-8, -8)),
    "�": (-12, -12),
}

# Symbols that should retain the source aspect ratio. Sizes are measured along
# the longer dimension, so rotating a triangle doesn't change its optical size.
_GEOMETRY = {
    1056: "filledbox uni25A1 uni25A2 uni2B12 uni2B13",
    1144: "uni2605 uni2606",
    1096: "diamondblack_x uni2600 sun uni2661 heart uni2764 uni2B06 copyright uni2117",
    1012: "dngb_check dngb_ballotx",
    1072: "currency spaceopenbox uni203F",
    1160: "uni2303 uni2304 uni2305",
    760: "bullet openbullet trianglebullet",
    680: "uni25AA",
    1168: "uni2236",
    1400: "uni21DE uni21DF",
    1220: "uni21BA uni21BB",
    1744: "summation product",
    938: "registered",
    1152: "uni2B1C uni2B24 uni20DD uni20DE",
}
_SYMBOL_SIZES = {n: size for size, group in _GEOMETRY.items() for n in group.split()}
# The proportional source has flat, wide keys. Specify their vertical
# dimensions independently so that the counters survive at text sizes.
_SYMBOL_HEIGHTS = {
    "⌥": 1192, "⎇": 1192, "⏏": 1112, "⏎": 1304, "∞": 704, "⚠": 1344,
    **dict.fromkeys("▲△▼▽", 1184), **dict.fromkeys("▶▷◀◁", 1256),
}
ENCLOSING_MARKS = {"uni20DD", "uni20DE"}


def _integral(engine: MonospaceEngine) -> BaseTransformRecord:
    """Spread the two hooks while preserving both edges of the straight stem."""
    src = draw_glyph_recording(engine.gs_base, "integral")
    l, _, r, _ = record_to_skia_path(src).bounds
    # The two vertical segments on either side of the stem are the only
    # segments taller than the x-height in the source drawing.
    edges = []
    prev = src[0][1][0]
    for op, pts in src[1:]:
        if op == "lineTo" and abs(pts[0][1] - prev[1]) > X_HEIGHT:
            edges.append(pts[0][0])
        if pts:
            prev = pts[-1]
    a, b = sorted(edges)
    half = 560 if engine.style.is_bold else 544
    shift = HALF_CELL - (a + b) / 2
    hook = half - (b-a) / 2

    def project(x):
        if x < a:
            return a + shift - (a-x) * hook / (a-l)
        if x > b:
            return b + shift + (x-b) * hook / (r-b)
        return x + shift

    return BaseTransformRecord(project, record_to_skia_path(src, lambda x, y: (project(x), y)))


def _delete_keys(engine: MonospaceEngine) -> dict[str, pathops.Path]:
    """Share one frame thickness and an undistorted cross across ⌧ ⌫ ⌦."""
    bold = engine.style.is_bold
    weight = 670 if bold else 510
    src = record_to_skia_path(draw_glyph_recording(engine.get_var_gset(weight), "uni232B"))
    # Unite the intersecting diagonals before extracting the cross.
    cross = min(pathops.simplify(src, fix_winding=True).contours, key=lambda p: p.area)
    l, b, r, t = cross.bounds
    scale = (540 if bold else 556) / (r-l)
    cross = cross.transform(scale, 0, 0, scale, HALF_CELL - scale*(l+r)/2,
                            BOX_MID_Y - scale*(b+t)/2)

    # Inset the five edges by the same normal distance, including the diagonals.
    key = pathops.Path()
    clear = pathops.Path()
    pen = key.getPen()
    square = clear.getPen()
    slope = 0.68
    left, margin = SYMBOL_MARGINS["⌫"]
    for inset in (0, 142 if bold else 112):
        h = 596 - inset
        tip = left + inset * (1 + slope**2)**0.5
        shoulder = tip + slope*h
        right = CELL_WIDTH - margin - inset
        pen.moveTo((tip, BOX_MID_Y))
        pen.lineTo((shoulder, BOX_MID_Y+h))
        pen.lineTo((right, BOX_MID_Y+h))
        pen.lineTo((right, BOX_MID_Y-h))
        pen.lineTo((shoulder, BOX_MID_Y-h))
        pen.closePath()
        h = 572 - inset
        square.moveTo((HALF_CELL-h, BOX_MID_Y+h))
        square.lineTo((HALF_CELL+h, BOX_MID_Y+h))
        square.lineTo((HALF_CELL+h, BOX_MID_Y-h))
        square.lineTo((HALF_CELL-h, BOX_MID_Y-h))
        square.closePath()
    key.addPath(cross.transform(translateX=96))
    clear.addPath(cross)
    key.fillType = clear.fillType = pathops.FillType.EVEN_ODD
    back = pathops.simplify(key, fix_winding=True)
    return {"uni2327": pathops.simplify(clear, fix_winding=True),
            "uni232B": back, "uni2326": back.transform(-1, 0, 0, 1, CELL_WIDTH, 0)}


def make_symbols(engine: MonospaceEngine, cmap: dict[int, str]) -> dict[str, BaseTransformRecord]:
    """Fit symbols to the grid while preserving their proportions."""
    if engine.style.is_italic:
        return {}  # inherit the upright partner
    sizes = _SYMBOL_SIZES.copy()
    margins = {cmap[ord(ch)]: edges for ch, edges in _SOURCE_MARGINS.items()}
    heights = {cmap[ord(ch)]: height for ch, height in _SYMBOL_HEIGHTS.items()}
    for name in margins.keys() | heights.keys():
        sizes[name] = CELL_WIDTH - sum(margins.get(name, (40, 40)))
    rings = {cmap[ord(ch)] for ch in CIRCLED_OPERATORS + "◯"}
    for u, name in cmap.items():
        if 0x2460 <= u <= 0x24FF:
            sizes[name] = 1152
    for name in engine.static_tt.getGlyphOrder():
        if name.endswith((".squared", ".circled")):
            sizes[name] = 1152
    out = make_arrows(engine.style.is_bold, cmap)
    out["integral"] = _integral(engine)
    # Let successive overlines meet. Keep the heavier bar above capitals.
    overline = pathops.Path()
    pen = overline.getPen()
    top = 1600 + (232 if engine.style.is_bold else 166)
    pen.moveTo((0, 1600))
    pen.lineTo((0, top))
    pen.lineTo((CELL_WIDTH, top))
    pen.lineTo((CELL_WIDTH, 1600))
    pen.closePath()
    out[cmap[0x203E]] = BaseTransformRecord(lambda x: x, overline)
    for name, key in _delete_keys(engine).items():
        out[name] = BaseTransformRecord(lambda x: x, key)
    for name, target in sizes.items():
        if name not in engine.gs_base:
            continue
        # The small inner shapes need a little more weight, but enough white
        # around them even in Bold. Use a single source instance per drawing.
        if name in heights or name in margins or target in (1152, 1220):
            weight = 670 if engine.style.is_bold else 510
        else:
            weight = 720 if engine.style.is_bold else 470
        if name == "uni203B":
            # In the heaviest master the outer dots meet the cross.
            weight = 515 if engine.style.is_bold else 374
        if name == "infinity":
            weight = 668 if engine.style.is_bold else 470
        if name in ("bullet", "openbullet", "trianglebullet", "uni25AA", "uni2236"):
            weight = 700 if engine.style.is_bold else 400
        if name in rings:
            weight = 880 if engine.style.is_bold else 690
        path = record_to_skia_path(draw_glyph_recording(engine.get_var_gset(weight), name))
        x0, y0, x1, y1 = path.bounds
        scale = target / max(x1 - x0, y1 - y0)
        if name in margins or name in heights:
            scale = target / (x1 - x0)
        sy = heights[name] / (y1 - y0) if name in heights else scale
        if name in ("summation", "product"):
            scale = min(scale, 1144 / (x1 - x0))
        cx = -HALF_CELL if name in ENCLOSING_MARKS else HALF_CELL
        if name in margins:
            cx = margins[name][0] + target / 2
        cy = 1510 - target / 2 if name == "registered" else BOX_MID_Y
        if name == "uni2303":
            # Align the Control tip with capitals in ⌃t. An integer centre
            # preserves the existing chevron when its vertices are rounded.
            cy = CAP_HEIGHT - round((y1 - y0) * sy / 2)
        elif name in ("spaceopenbox", "uni203F"):
            cy = (y0 + y1) / 2
        tx = cx - (x1 + x0) * scale / 2
        ty = cy - (y1 + y0) * sy / 2
        shape = path.transform(scale, 0, 0, sy, tx, ty)
        if name == cmap[ord("⚠")]:
            # The triangle needs extra height, but the exclamation point's
            # dot must remain circular. Restore it around its optical centre.
            body, stem, dot = sorted(shape.contours, key=lambda p: p.area, reverse=True)
            ratio = (scale/sy)**0.5
            dx, dy = (sum(dot.bounds[i::2])/2 for i in (0, 1))
            shape = body.transform()
            shape.addPath(stem)
            shape.addPath(dot.transform(1/ratio, 0, 0, ratio, dx*(1-1/ratio), dy*(1-ratio)))
        if name in rings:
            # Inter's large circle loses much of its stroke when reduced to
            # one cell. Thicken the ring inwards, keeping the symbol clear.
            outer, inner, *sign = sorted(shape.contours, key=lambda p: p.area, reverse=True)
            stroke = 132 if engine.style.is_bold else 104
            ratio = (target - 2*stroke) / (inner.bounds[2] - inner.bounds[0])
            shape = pathops.Path()
            shape.addPath(outer)
            shape.addPath(inner.transform(ratio, 0, 0, ratio, cx*(1-ratio), cy*(1-ratio)))
            for part in sign:
                if name == "uni2A38":  # Keep both dots clear of the division bar.
                    _, b, _, t = part.bounds
                    offset = 48 if engine.style.is_bold else 32
                    if b > cy or t < cy:
                        part = part.transform(translateY=offset if b > cy else -offset)
                shape.addPath(part)
        out[name] = BaseTransformRecord(lambda x, a=scale, b=tx: a*x + b,
                                        pathops.simplify(shape, fix_winding=True))
    return out


def fit_italic(rec: BaseTransformRecord, shear: float, *, left_pad: int = MIN_SIDE_BEARING) -> BaseTransformRecord:
    """Keep ink within the cell when an italic run touches an upright one."""
    # Include off-curve points: TrueType uses them for its stored bearings.
    left, bottom, right, top = skia_bounds_unsheared(rec.path)
    limit = CELL_WIDTH - MIN_SIDE_BEARING
    if left >= left_pad - 0.001 and right <= limit + 0.001:
        return rec
    # Prefer translating the whole glyph. Compress only the excess width
    # in unslanted space, keeping the angle of the stems and anchor mapping.
    extra = max(0, right - left - (limit - left_pad))
    sx = 1 - extra / (right - left - shear * (top - bottom))
    path = rec.path.transform(sx, 0, shear * (1 - sx), 1)
    left, _, right, _ = skia_bounds_unsheared(path)
    dx = max(left_pad - left, min(0, limit - right))
    return BaseTransformRecord(lambda x: rec.map_x(x) * sx + dx, path.transform(translateX=dx))


def balance_letter_spacing(engine: MonospaceEngine, records: dict[str, BaseTransformRecord],
                           cmap: dict[int, str]) -> None:
    """Balance the facing strokes without changing the fixed advance."""
    bold, k = engine.style.is_bold, engine.shear

    def adjust(rec: BaseTransformRecord, offset: float, trim: int) -> BaseTransformRecord:
        # Work inside the fitted cell. Translate both edges of each stem
        # and terminal together, taking the extra space out of the middle.
        if k:
            rec = fit_italic(rec, k)
        left, _, right, _ = skia_bounds_unsheared(rec.path, k)
        inset = 310 if bold else 192
        start, end = left + inset, right - inset
        assert end - start > offset + trim

        def shift(x: float) -> float:
            t = max(0, min(1, (x - start) / (end - start)))
            return x + offset - (offset + trim) * t

        pen = RecordingPen()
        rec.path.draw(pen)
        path = record_to_skia_path(pen.value, lambda x, y: (shift(x - k*y) + k*y, y))
        return BaseTransformRecord(lambda x: shift(rec.map_x(x)), path)

    # Give a straight left stem more air opposite open arms or a short bowl.
    for chars, offset, trim in (
        ("kĸкϗ", 48 if bold else 56, 0),
        # The foot of upright K can touch a following italic stem at 12 px.
        ("KКϏ", 56 if bold else 64, 0 if k else 16),
        ("LΓГҐ", 36 if bold else 44, 0),
        ("гґ", 32, 0),
        ("FP", 24 if bold else 32, 0),
    ):
        for ch in chars:
            name = cmap[ord(ch)]
            records[name] = adjust(records[name], offset, trim)

    if k:
        # At 10–14 ppem the curve can meet a preceding arch in md, nd or
        # pU. Move the left stroke inward without thinning either stem.
        for name in ("d", "U"):
            rec = records[name]
            left = skia_bounds_unsheared(rec.path)[0]
            if left < 96:
                records[name] = adjust(rec, 96 - left, 0)

    # Inter uses single-component aliases here. Reuse the fitted shapes
    # before resolving the remaining composites, including accented K.
    for group in ("KΚ", "ĸκ", "PΡР"):
        for alias in group[1:]:
            records[cmap[ord(alias)]] = records[cmap[ord(group[0])]]


def fit_high_accents(rec: BaseTransformRecord) -> BaseTransformRecord:
    """Bring detached, overhanging marks in without shifting the base letter."""
    limit = CELL_WIDTH - MIN_SIDE_BEARING
    if skia_bounds_unsheared(rec.path)[2] <= limit or rec.path.bounds[1] > X_HEIGHT:
        return rec
    # Move all contours of an accent together, including the inside of a ring.
    parts = list(rec.path.contours)
    high = [p for p in parts if p.bounds[1] > X_HEIGHT + 40]
    if not high:
        return rec
    # A caron alongside an ascender (ď, ľ, ť) needs to move with the stem.
    # Sliding it in separately can put it directly on top of the letter.
    body_top = max(p.bounds[3] for p in parts if p.bounds[1] <= X_HEIGHT + 40)
    if min(p.bounds[1] for p in high) <= body_top:
        return rec
    shift = limit - max(skia_bounds_unsheared(p)[2] for p in high)
    if shift >= 0 or min(p.bounds[0] for p in high) + shift < MIN_SIDE_BEARING:
        return rec
    path = pathops.Path()
    for part in parts:
        if part.bounds[1] > X_HEIGHT + 40:
            part = part.transform(translateX=shift)
        path.addPath(part)
    return BaseTransformRecord(rec.fn, path)


def match_accented_bases(records: dict[str, BaseTransformRecord]) -> None:
    """Keep the correct base when a source composite references Latin I."""
    # Greek iota and Ukrainian I have a plain stem in the default style.
    # The source uses Latin I as a component, which now has crossbars.
    for name, base in (("Iotadieresis", "IotaGreek"), ("uni0407", "uni0406")):
        if name in records:
            shape = records[base].path.transform()
            marks = [c for c in records[name].path.contours if c.bounds[1] > CAP_HEIGHT]
            assert len(marks) == 2, name
            for mark in marks:
                shape.addPath(mark)
            records[name] = BaseTransformRecord(records[base].fn, shape)


def fit_side_accents(engine: MonospaceEngine, records: dict[str, BaseTransformRecord],
                     cmap: dict[int, str]) -> None:
    """Fit a full-weight base and a separate side accent within one cell."""
    k = engine.shear
    # Use the same tonos on straight and round capitals. The left corner
    # of O and Omega is already open, so their bounding boxes can meet.
    tonos = min(records["Etatonos"].path.contours, key=lambda p: p.area)
    for ch in "ďΈΉΌΎΏ":
        name = cmap[ord(ch)]
        base = cmap[ord(unicodedata.normalize("NFD", ch)[0])]
        mark = min(records[name].path.contours, key=lambda p: p.area) if ch == "ď" else tonos
        mark = mark.transform(1, 0, -k, 1)
        gap = 0 if ch in "ΌΏ" else 80
        if k:
            # Fit the side mark separately so the new outer margins don't
            # take space out of the bowl of ď or the arms of accented Υ.
            if ch == "ď":
                mark = mark.transform(0.68 if engine.style.is_bold else 0.84, 0, 0, 1)
                gap = 76
            elif engine.style.is_bold:
                mark = mark.transform(0.86, 0, 0, 1)
        ml, _, mr, _ = mark.bounds
        # The right-hand caron is above the bowl, so italic slant costs
        # additional space on that side. The tonos sits on the left.
        # Reclaim the outer whitespace around a projecting tonos before
        # compressing a broad capital. Leave the caron its original clearance.
        inset = 40 if ch == "ď" else MIN_SIDE_BEARING
        width = CELL_WIDTH - 2*inset - (mr-ml) - gap
        if ch == "ď":
            width -= k * X_HEIGHT * 2/3
        body = engine.transform_general_glyph(
            base, engine.static_tt["hmtx"][base][0], forced_target_width=width,
            density_exponent=0.40 if ch == "ď" and engine.style.is_bold else 0.18,
        )
        left, _, right, _ = body.path.transform(1, 0, -k, 1).bounds
        shift = right + gap - ml if ch == "ď" else left - gap - mr
        shape = body.path.transform()
        shape.addPath(mark.transform(1, 0, k, 1, shift, 0))
        l, _, r, _ = shape.bounds
        dx = HALF_CELL - (l+r)/2
        records[name] = BaseTransformRecord(lambda x, f=body.fn, d=dx: f(x)+d,
                                             shape.transform(translateX=dx))

    # In ĿL and ŀl the dot belongs between the two stems. Keep the feet
    # unchanged, and allow for the italic stem at half cap height.
    for ch in ("Ŀ", "ŀ"):
        if ch == "ŀ" and engine.style.is_bold:
            continue
        name = cmap[ord(ch)]
        rec = records[name]
        body, dot = sorted(rec.path.contours, key=lambda p: p.area, reverse=True)
        if ch == "Ŀ":
            cx = 1024 if k else (1000 if engine.style.is_bold else 996)
        else:
            cx = 1064 if k else 1056
        l, b, r, t = dot.bounds
        shape = body.transform()
        shape.addPath(dot.transform(translateX=cx-(l+r)/2, translateY=(CAP_HEIGHT-b-t)/2))
        records[name] = BaseTransformRecord(rec.fn, shape)

    # Share the U's left-offset tilde across horned vowels. The centred
    # tilde nearly touches the horn on Ỡ, especially in Bold Italic.
    for chars, bases in (("ỠỮ", "ƠƯ"), ("ỡữ", "ơư")):
        mark = max(records[cmap[ord(chars[1])]].path.contours, key=lambda p: p.bounds[1])
        if engine.style.is_bold:
            mark = mark.transform(translateX=-20, translateY=32)
        for ch, letter in zip(chars, bases, strict=True):
            base = records[cmap[ord(letter)]]
            shape = base.path.transform()
            shape.addPath(mark)
            records[cmap[ord(ch)]] = BaseTransformRecord(base.fn, shape)


def center_symbols(records: dict[str, BaseTransformRecord], cmap: dict[int, str]) -> None:
    """Share the mathematical axis without changing text-baseline punctuation."""
    for ch in AXIS_SYMBOLS:
        name = cmap[ord(ch)]
        rec = records[name]
        _, lo, _, hi = rec.path.bounds
        dy = OPERATOR_CENTER_Y - (lo+hi) / 2
        shape = rec.path.transform(translateY=dy)
        records[name] = BaseTransformRecord(rec.fn, shape)


def remove_collapsed_contours(path: pathops.Path) -> pathops.Path:
    """Drop tiny overlap remnants that round to a point in the exported font."""
    cleaned = pathops.Path()
    for part in path.contours:
        l, b, r, t = part.bounds
        if round(l) != round(r) and round(b) != round(t):
            cleaned.addPath(part)
    return cleaned


def build_compact_signs(engine: MonospaceEngine, records: dict[str, BaseTransformRecord],
                        cmap: dict[int, str]) -> None:
    """Fit each component of №, ℃ and ℉ independently of its neighbours."""
    bold, k = engine.style.is_bold, engine.shear

    def component(name, weight, left, bottom, width, height, slope=0):
        src = record_to_skia_path(draw_glyph_recording(engine.get_var_gset(weight), name))
        src = src.transform(1, 0, -k, 1)
        l, b, r, t = src.bounds
        sx, sy = width / (r-l), height / (t-b)
        return src.transform(sx, 0, slope*sy, sy, left-sx*l-slope*sy*b, bottom-sy*b)

    # Make the small TM readable without pushing the M into the next cell.
    name = cmap[ord("™")]
    if not k:
        tm = component(name, 698 if bold else 474, 96, CAP_HEIGHT-644, 1040, 644)
        records[name] = BaseTransformRecord(lambda x: x, tm)

    # Use a distinct small o and a short rule. Pivot the italic N and the
    # raised o independently so the slant doesn't squeeze the o back down.
    cap = component("N", 754 if bold else 536, 34 if k else 54, 72,
                    570 if k else 644, 1346, k * 0.86)
    ring = component("o", 780 if bold else 620, 818 if k else 776, 955,
                     360 if k else 404, 462, k * 0.50)
    x0, x1 = (786, 1164) if k else (780, 1176)
    height = 146 if bold else 116
    bar = pathops.Path()
    pen = bar.getPen()
    pen.moveTo((x0, 836-height))
    pen.lineTo((x0+k*height, 836))
    pen.lineTo((x1+k*height, 836))
    pen.lineTo((x1, 836-height))
    pen.closePath()
    cap.addPath(ring)
    cap.addPath(bar)
    name = cmap[ord("№")]
    records[name] = BaseTransformRecord(records[name].fn, pathops.simplify(cap, fix_winding=True))

    # Celsius and Fahrenheit inherit their upright drawings in both italics.
    if k:
        return
    degree = component("degree", 696 if bold else 488, 42, 1130, 370, 370)
    for char, letter, left, bottom, width, height in (
        ("℃", "C", 322, -16, 862, 1266), ("℉", "F", 478, 0, 718, 1234)
    ):
        name = cmap[ord(char)]
        shape = component(letter, 744 if bold else 495, left, bottom, width, height)
        shape.addPath(degree)
        records[name] = BaseTransformRecord(records[name].fn, pathops.simplify(shape, fix_winding=True))


def make_combining_marks(engine: MonospaceEngine, names: set[str]) -> dict[str, pathops.Path]:
    """Decompose before replacing any spacing components used by marks."""
    glyphs = engine.static_tt.getGlyphSet()
    marks = {}
    for name in names:
        raw = draw_glyph_recording(glyphs, name)
        if not raw:
            marks[name] = pathops.Path()
            continue
        # The free-standing triple/quadruple dots have no mark lookup in Inter.
        # Their origin is *after* the preceding cell, as for enclosing marks.
        base = name.split(".")[0]
        if base in {"uni20DB", "uni20DC", "uni20E8"}:
            count = 4 if base == "uni20DC" else 3
            y = -300 if base == "uni20E8" else 1740
            dot = "period.ss07" if name.endswith(".ss07") else "period"
            src = record_to_skia_path(draw_glyph_recording(glyphs, dot))
            x0, y0, x1, y1 = src.bounds
            step = 1120 / count
            size = step * (0.72 if engine.style.is_bold else 0.62)
            scale = size / max(x1-x0, y1-y0)
            path = pathops.Path()
            for i in range(count):
                x = -HALF_CELL + (i - (count - 1) / 2) * step
                path.addPath(src.transform(scale, 0, 0, scale,
                                           x - scale*(x0+x1)/2, y - scale*(y0+y1)/2))
        else:
            path = pathops.simplify(record_to_skia_path(raw), fix_winding=True)
        if name == "uni030A":
            # Fit a detached ring in the headroom above f. Keep both contours
            # concentric and the same optical centre as the other top accents.
            l, b, r, t = path.bounds
            scale = 394 / (t - b)
            path = path.transform(scale, 0, 0, scale, (l+r)*(1-scale)/2, (t+b)*(1-scale)/2)
        # Inter places the horn and overlay strokes relative to the end of
        # the previous advance. They have no mark-to-base positioning lookup.
        if name in {"uni031B", "uni0337", "uni0338"}:
            left, _, right, _ = skia_bounds_unsheared(path)
            scale = min(1, (CELL_WIDTH - 24) / (right - left))
            dx = max(-CELL_WIDTH + 12 - left*scale, min(0, -12 - right*scale))
            path = path.transform(scale, 0, 0, 1, dx, 0)
        marks[name] = fit_extreme_marks(BaseTransformRecord(lambda x: x, path), engine.shear).path
    return marks


def accepts_mark(ch: str) -> bool:
    return unicodedata.category(ch) in {"Ll", "Lu", "Lt", "Nd", "Sm"}


def repair_mark_anchors(font: TTFont, shear: float) -> None:
    """Complete Inter's partial GPOS base coverage for terminal text.

    In a font with a mark lookup, shaping engines may leave a mark at the
    next origin when the corresponding base is missing. Keep Inter's anchors
    where available and constrain each class to the final one-cell bounds.
    """
    glyf = font["glyf"]
    base_names = {n for cp, n in font.getBestCmap().items() if accepts_mark(chr(cp))}
    operators = {n for cp, n in font.getBestCmap().items() if unicodedata.category(chr(cp)) == "Sm"}
    # The dotted circle must also accept a mark on its own, in one cell.
    circle = font.getBestCmap()[0x25CC]
    base_names.add(circle)
    table = font["GPOS"].table
    font["GDEF"].table.GlyphClassDef.classDefs["uni030B"] = 3
    pairs = {}
    bold = font["OS/2"].usWeightClass >= 700
    glyph_ids = font.getReverseGlyphMap()
    lookups = table.LookupList.Lookup
    for index, lookup in enumerate(lookups):
        if lookup.LookupType != 4:
            continue
        for i, st in enumerate(lookup.SubTable):
            assert st.ClassCount == 1
            marks = {}
            limits = {}
            anchors = {n: r.MarkAnchor for n, r in zip(st.MarkCoverage.glyphs, st.MarkArray.MarkRecord)}
            if "uni030F" in anchors:
                # Mirror the double grave's optical offset about the stem.
                grave, acute = glyf["uni030F"], glyf["uni030B"]
                base = anchors["uni030F"]
                cx = (acute.xMin + acute.xMax + grave.xMin + grave.xMax) / 2
                anchors["uni030B"] = buildAnchor(round(cx - base.XCoordinate -
                                                      shear * (acute.yMax + acute.yMin - 2*X_HEIGHT)),
                                                X_HEIGHT)
            for name, ma in anchors.items():
                # The ring is tall and the double grave extends far to the
                # left. Give each independent bounds in the top-mark lookup.
                cls = {"uni030A": 1, "uni030F": 2, "uni030B": 3}.get(name, 0)
                marks[name] = (cls, ma)
                g = glyf[name]
                x, y = ma.XCoordinate, ma.YCoordinate
                l,b,r,t = limits.get(cls, (-32768, -32768, 32767, 32767))
                limits[cls] = (max(l, x - g.xMin + 10), max(b, y - g.yMin + DESCENDER + 8),
                               min(r, x - g.xMax + CELL_WIDTH - 10), min(t, y - g.yMax + ASCENDER - 8))
            existing = {n: rec.BaseAnchor[0] for n, rec in
                        zip(st.BaseCoverage.glyphs, st.BaseArray.BaseRecord)}
            # A mathematical sign remains upright in italic text. Centre
            # the mark's ink over the operator rather than a slanted stem.
            operator_x = HALF_CELL
            for dot in ("uni0307", "dotbelow"):
                if dot in anchors:
                    operator_x += anchors[dot].XCoordinate - (glyf[dot].xMin + glyf[dot].xMax) / 2
            bases = {}
            for n in existing.keys() | base_names:
                g = glyf[n]
                anchor = existing.get(n)
                if anchor is not None:
                    x, y = anchor.XCoordinate, anchor.YCoordinate
                else:
                    y = max(X_HEIGHT, g.yMax) if "acutecomb" in marks else 0
                    x = HALF_CELL if n == circle else HALF_CELL + shear * (y - ITALIC_PIVOT_Y)
                    if n in operators:
                        x = operator_x
                # The italic i now ends to the right of its original stem.
                # Attach the ogonek to the terminal, as on italic l.
                if "uni0328" in marks and (anchor is None or
                                           (shear and n in ("i", "dotlessi", "uni0456"))):
                    x = g.xMax - OGONEK_INSET
                if "acutecomb" in marks and n in ("b", "d", "dcroat", "Ldot", "uni0491", "uni04BA"):
                    # The original anchors sit below the top of the stem.
                    x += shear * (g.yMax - y)
                    y = g.yMax
                if "acutecomb" in marks and n == "uni0490":
                    # Fit between the top bar and the ascender, left of Ґ's hook.
                    hook = min(px for px, py in g.coordinates if py > CAP_HEIGHT)
                    x = hook / 2 - shear * 140
                    y = g.yMax
                # Place below-marks beside a descender, not underneath it.
                if "dotbelow" in marks and g.numberOfContours and g.yMin < -160:
                    tail = [px for px,py in g.coordinates if py < -90]
                    if tail:
                        if n in ("uni0414", "uni0434"):  # Д д have two feet.
                            x = HALF_CELL - shear * 320
                        elif n in ("uni03CF", "uni03D7"):  # Ϗ ϗ have a diagonal tail.
                            x = min(tail) / 2
                        else:
                            x = min(tail)/2 if min(tail) > CELL_WIDTH-max(tail) else (CELL_WIDTH+max(tail))/2
                        y = 0
                bases[n] = {cls: buildAnchor(round(max(l, min(x, r))), round(max(b, min(y, t))))
                            for cls,(l,b,r,t) in limits.items()}
            if "dotbelow" in marks:
                pairs.update(_position_below_marks(glyf, marks, bases, bold, shear))
            if "acutecomb" in marks:
                pairs.update(_position_stacked_accents(font, marks, bases))
                # The upper hook needs its full clearance. Lower the pair
                # only when the attached mark would cross the ascender.
                top = glyf["integral"].yMax
                for mark, (cls, anchor) in marks.items():
                    bases["integral"][cls].YCoordinate = top
                    shift = ASCENDER - 8 - (top + glyf[mark].yMax - anchor.YCoordinate)
                    if shift < 0:
                        pairs["integral", mark] = (buildValue({"YPlacement": shift}), None)
                top_lookup = index
            lookup.SubTable[i] = buildMarkBasePosSubtable(marks, bases, glyph_ids)

    # Explicitly attach the horn and overlays to the end of the cell. Without
    # anchors Core Text guesses placement and can expand the run's advance.
    overlays = buildMarkBasePosSubtable(
        {n: (0, buildAnchor(0, 0)) for n in ("uni031B", "uni0337", "uni0338")},
        {n: {0: buildAnchor(CELL_WIDTH, 0)} for n in base_names}, glyph_ids)
    # In Core Text the mark follows the base only if the pair placement
    # precedes top attachment. Leave the below-mark lookups ahead of it.
    lookups.insert(top_lookup, buildLookup(buildPairPosGlyphs(pairs, glyph_ids), table="GPOS"))
    lookups.append(buildLookup([overlays], table="GPOS"))
    for rec in table.FeatureList.FeatureRecord:
        ids = [i + 1 if i >= top_lookup else i for i in rec.Feature.LookupListIndex]
        if rec.FeatureTag == "mark":
            ids.extend([top_lookup, len(lookups) - 1])
        rec.Feature.LookupListIndex = sorted(ids)
        rec.Feature.LookupCount = len(ids)
    table.LookupList.LookupCount = len(lookups)


def _position_stacked_accents(font: TTFont, marks, bases) -> dict:
    """Fit extra tones on capitals such as Ā + acute without changing the advance."""
    cmap, glyf, glyphs = font.getBestCmap(), font["glyf"], font.getGlyphSet()
    pairs = {}
    for accent, letters in CAP_TONES.items():
        mark = cmap[ord(accent)]
        original, anchor = marks[mark]
        cls = max(c for c, _ in marks.values()) + 1
        marks[mark] = (cls, anchor)
        for positions in bases.values():
            positions[cls] = positions[original]
        # There is not enough room for two full-height accents in the
        # ascender. Tuck the second beside the first, keeping the cap on
        # the baseline. Measure the actual sloping edges of the accents.
        shape = record_to_skia_path(draw_glyph_recording(glyphs, mark))
        dy = ASCENDER - 8 - glyf[mark].yMax
        for ch in letters:
            name = cmap[ord(ch)]
            base = record_to_skia_path(draw_glyph_recording(glyphs, name))
            halo = base.transform()
            halo.stroke(56, pathops.LineCap.BUTT_CAP, pathops.LineJoin.MITER_JOIN, 2)
            halo = pathops.op(base, halo, pathops.PathOp.UNION)
            origin = bases[name][cls].XCoordinate - anchor.XCoordinate
            candidates = []
            for direction in (-1, 1):
                for offset in range(0, CELL_WIDTH, 8):
                    dx = origin + direction * offset
                    part = shape.transform(translateX=dx, translateY=dy)
                    left, _, right, _ = part.bounds
                    shift = round(max(12-left, min(0, CELL_WIDTH-12-right)))
                    if glyf[name].xMin + shift < 12 or glyf[name].xMax + shift > CELL_WIDTH-12:
                        break
                    if pathops.op(halo, part, pathops.PathOp.INTERSECTION).area == 0:
                        candidates.append((abs(shift), offset, dx, shift))
                        break
            if not candidates:
                raise ValueError(f"Cannot fit accents on {ch + accent}")
            _, _, dx, shift = min(candidates)
            bases[name][cls] = buildAnchor(anchor.XCoordinate + dx, anchor.YCoordinate + dy)
            if shift:
                pairs[name, mark] = (buildValue({"XPlacement": shift}), None)
    return pairs


def _position_below_marks(glyf, marks, bases, bold: bool, shear: float) -> dict:
    """Attach both marks explicitly. Pair adjustments move only the base."""
    # Preserve the common anchor on ordinary letters. Long descenders need
    # independent anchors for the dot and the taller comma.
    marks["commabelowcmb"] = (1, marks["commabelowcmb"][1])
    for anchors in bases.values():
        anchors[1] = anchors[0]
    pairs = {}
    dx = -min(60, glyf["g"].xMin - 16)
    lifts = ((48, 150) if bold else (0, 0)) if shear else ((150, 270) if bold else (40, 240))
    for i, mark in enumerate(("dotbelow", "commabelowcmb")):
        g = glyf[mark]
        cls, anchor = marks[mark]
        # Keep large operators centred and lift only the marked pair if
        # the dot or comma needs more room than the descender allows.
        for name in ("integral", "summation", "product"):
            dy = glyf[name].yMin - 80 - g.yMax
            lift = max(0, DESCENDER + 16 - (g.yMin + dy))
            bases[name][cls] = buildAnchor(HALF_CELL - (g.xMin + g.xMax)//2 + anchor.XCoordinate,
                                           anchor.YCoordinate + dy + lift)
            if lift:
                pairs[name, mark] = (buildValue({"YPlacement": lift}), None)
        right = CELL_WIDTH - 22 - g.xMax
        # The comma leans into the right stroke of χ. Bias its centre left.
        middle = (624, 575)[i] - round(shear * (770, 860)[i])
        for name, shift, lift, origin in (
            ("g", dx, lifts[i], right),
            ("uni04B1", 0, (8, 116)[i] if bold and not shear else 0, right),
            ("chi", 0, ((110, 252) if bold else (0, 100))[i], middle - (g.xMin + g.xMax)//2),
        ):
            bases[name][cls] = buildAnchor(origin + anchor.XCoordinate,
                                           DESCENDER + 16 - g.yMin + anchor.YCoordinate)
            if shift or lift:
                pairs[name, mark] = (buildValue({"XPlacement": shift, "YPlacement": lift}), None)
    return pairs


def fit_extreme_marks(rec: BaseTransformRecord, shear: float, *, round_ring: bool = False) -> BaseTransformRecord:
    """Fit tall stacked accents without shortening the letters underneath."""
    _, lo, _, hi = rec.path.bounds
    if lo >= DESCENDER and hi <= ASCENDER:
        return rec
    top, bottom = ASCENDER - 8, DESCENDER + 8
    if round_ring:
        # Scale the ring and acute together around the ring's slant axis.
        # Compressing only their height turns the ring into a flat oval.
        ring = max((c for c in rec.path.contours if c.bounds[1] > 1510), key=lambda c: c.area)
        left, _, right, _ = skia_bounds_unsheared(ring, shear)
        cx = (left + right) / 2

    def project(x, y):
        if hi > ASCENDER and y > 1510:
            scale = (top - 1510) / (hi - 1510)
            ny = 1510 + (y - 1510) * scale
            if round_ring:
                x += (scale - 1) * (x - shear*y - cx)
        elif lo < DESCENDER and y < 0:
            ny = y * bottom / lo
        else:
            return x, y
        return x + shear * (ny - y), ny

    pen = RecordingPen()
    rec.path.draw(pen)
    return BaseTransformRecord(rec.fn, record_to_skia_path(pen.value, project))
