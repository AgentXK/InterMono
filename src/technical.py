"""Additional Inter Mono terminal symbols, operators and Braille patterns.

Draw at the origin, then place the finished sign on the common operator axis.
All styles use upright symbols. Inter's source contours supply the terminals,
waves, dots and status icons.
"""
from __future__ import annotations

from math import cos, hypot, sin, tau

import pathops

from arrows import extra_arrows
from box_drawing import _diff, _disk, _polygon, _rect, _union_all
from engine import MonospaceEngine, draw_glyph_recording, record_to_skia_path
from metrics import (BOX_MID_Y, CELL_HEIGHT, CELL_WIDTH, DELIMITER_HALF_HEIGHT,
                     HALF_CELL, OPERATOR_CENTER_Y, X_HEIGHT)
from repertoire import ADDITIONS, BRAILLE


def _place(shape, x=0, y=0, size=None):
    """Centre an outline, optionally fitting its long edge without distortion."""
    l, b, r, t = shape.bounds
    s = 1 if size is None else size / max(r-l, t-b)
    return shape.transform(s, 0, 0, s, x - s*(l+r)/2, y - s*(b+t)/2)


def _ring(radius, stroke):
    return _diff(_disk(0, 0, radius), _disk(0, 0, radius-stroke))


def _braille(dot: pathops.Path, bold: bool) -> dict[int, pathops.Path]:
    """A uniform lattice across cells, including the one-cell blank U+2800."""
    # Bits 0..5 are the six traditional dots. Bits 6 and 7 add the bottom row.
    pitch_x, pitch_y = CELL_WIDTH // 2, CELL_HEIGHT // 4
    dots = [_place(dot, HALF_CELL + col*pitch_x/2, BOX_MID_Y + row*pitch_y/2,
                   414 if bold else 358)
            for col, row in ((-1, 3), (-1, 1), (-1, -1), (1, 3), (1, 1), (1, -1),
                             (-1, -3), (1, -3))]
    result = {}
    for mask, cp in enumerate(BRAILLE):
        pattern = pathops.Path()
        for bit, part in enumerate(dots):
            if mask & (1 << bit):
                pattern.addPath(part)
        result[cp] = pattern
    return result


def _status(engine, dot):
    bold = engine.style.is_bold

    def source(name, weight):
        raw = draw_glyph_recording(engine.get_var_gset(weight), name)
        # The variable master's ballot X consists of two overlapping strokes.
        return pathops.simplify(record_to_skia_path(raw), fix_winding=True)

    # Broad, flat cuts distinguish the prompt from both > and ⟩.
    thick, half = (388, 418) if bold else (312, 389)
    prompt = _angle(half, 698, thick)
    out = {"❯": prompt, "❮": prompt.transform(-1, 0, 0, 1)}

    # Use real heavier instances of the check and ballot X. The mathematical
    # X has its own, slightly shorter arms.
    heavy = 900 if bold else 776
    out["✔"] = _place(source("dngb_check", heavy), size=1112)
    out["✘"] = _place(source("dngb_ballotx", heavy), size=1096)
    out["✕"] = _place(source("multiply", 560 if bold else 366), size=884)
    out["✖"] = _place(source("multiply", heavy), size=976)

    # Leave 104 units on each side for consecutive checkboxes. Keep the
    # frame stroke and use a heavier master to compensate for a shorter tick.
    check = source("dngb_check.squared", 885 if bold else 705)
    cross = source("dngb_ballotx.squared", 790 if bold else 612)
    outer, inner, tick = sorted(check.contours, key=lambda p: p.area, reverse=True)
    side, stroke = 1024, 136 if bold else 105
    frame = _diff(_place(outer, size=side), _place(inner, size=side - 2*stroke))
    out["☐"] = frame
    out["☑"] = _union_all([frame, _place(tick, size=600)])
    out["☒"] = _union_all([frame, _place(min(cross.contours, key=lambda p: p.area), size=552)])

    for right, left, name in (("▸", "◂", "triagrt"), ("▹", "◃", "uni25B7")):
        small = _place(source(name, 774 if bold else 574), size=834)
        out[right], out[left] = small, small.transform(-1, 0, 0, 1)

    rim = _ring(624, 148 if bold else 116)
    out["◉"] = _union_all([rim, _place(dot, size=568 if bold else 508)])
    out["◎"] = _union_all([rim, _ring(320, 136 if bold else 108)])

    # Keep the replacement sign visibly distinct from the hollow .notdef.
    diamond = _polygon((0, 816), (628, 0), (0, -816), (-628, 0))
    question = _place(source("question", 790 if bold else 690), size=906)
    out["\uFFFD"] = _diff(diamond, question)

    # U+25CC is a base for combining marks and follows the x-height.
    dotted = pathops.Path()
    for i in range(10):
        angle = i * tau / 10
        dotted.addPath(_place(dot, round(470*cos(angle)), round(470*sin(angle)),
                              216 if bold else 186))
    out["◌"] = dotted
    return out


def _cup(width, height, stroke):
    """An open U with tangent joins and a slightly lighter horizontal turn."""
    path = pathops.Path()
    pen = path.getPen()
    r = width / 2
    inner = r - stroke
    rise = min(r, height * 0.69)
    inside = rise - 0.92 * stroke
    k = 0.58
    pen.moveTo((-r, height))
    pen.lineTo((-r, rise))
    pen.curveTo((-r, rise*(1-k)), (-k*r, 0), (0, 0))
    pen.curveTo((k*r, 0), (r, rise*(1-k)), (r, rise))
    pen.lineTo((r, height))
    pen.lineTo((inner, height))
    pen.lineTo((inner, rise))
    pen.curveTo((inner, rise-k*inside), (k*inner, rise-inside), (0, rise-inside))
    pen.curveTo((-k*inner, rise-inside), (-inner, rise-k*inside), (-inner, rise))
    pen.lineTo((-inner, height))
    pen.closePath()
    return path


def _angle(half, height, stroke):
    """Right-facing chevron with horizontal end cuts."""
    return _polygon((-half, height), (-half+stroke, height), (half, 0),
                    (-half+stroke, -height), (-half, -height), (half-stroke, 0))


def _math(bold, get):
    out = {}
    stem = 218 if bold else 158
    rule = 202 if bold else 146

    def bar(y, width=976, thickness=rule):
        return _rect(-width/2, y-thickness/2, width/2, y+thickness/2)

    def negate(shape, offset=0):
        # Match the slope and flat terminals of Inter's not-equal stroke.
        r = 96 if bold else 73
        slash = _polygon((-262-r, -681), (-262+r, -681), (262+r, 681), (262-r, 681))
        return _union_all([shape, slash.transform(translateX=offset)])

    out["∪"] = _cup(1080, 1112, stem)
    out["∩"] = out["∪"].transform(1, 0, 0, -1)
    subset = _place(_cup(1064, 1088, stem).transform(0, -1, 1, 0))
    out["⊂"], out["⊃"] = subset, subset.transform(-1, 0, 0, 1)
    out["∈"] = _union_all([subset, bar(0, 1088)])
    # Open the lower counter where the diagonal passes the curved left wall.
    negative = _place(_cup(1088, 1088, rule).transform(0, -1, 1, 0))
    out["∉"] = negate(_union_all([negative, bar(0, 1088, 176 if bold else 138)]), 76)
    short = _place(_cup(848, 1088, rule).transform(0, -1, 1, 0))
    under = _union_all([short, bar(-424-144-rule/2, 1088)])
    out["⊆"], out["⊇"] = under, under.transform(-1, 0, 0, 1)

    # The source capitals already have Inter Mono's stem compensation.
    out["∀"] = get("A").transform(1, 0, 0, -1)
    out["∃"] = get("E").transform(-1, 0, 0, 1)
    out["∇"] = get("∆").transform(1, 0, 0, -1)
    # A wider, lower vertex separates a logical OR from a capital V.
    foot, arm, notch = (109, 244, 340) if bold else (76, 178, 250)
    out["∨"] = _polygon((-514, 1060), (-514+arm, 1060), (0, notch),
                         (514-arm, 1060), (514, 1060), (foot, 0), (-foot, 0))
    out["∧"] = out["∨"].transform(1, 0, 0, -1)
    out["⊤"] = _union_all([bar(0, 1024, stem), _rect(-stem/2, -1060, stem/2, 0)])
    out["⊥"] = out["⊤"].transform(1, 0, 0, -1)

    # Cut the second lobe of infinity at the two horizontal tangents.
    infinity = _place(get("∞"))
    loop = _diff(infinity, _rect(300, -512, 800, 512))
    # Keep the loop close to the new infinity sign in height and stroke.
    out["∝"] = _place(loop, size=1088)
    out["∓"] = get("±").transform(1, 0, 0, -1)
    out["∘"] = _ring(318, 152 if bold else 118)
    out["⋅"] = _place(get("."), size=392 if bold else 320)
    out["∗"] = _place(get("*"), size=860)

    # More air between the three rules than a scaled equals sign provides.
    step = 378 if bold else 350
    out["≡"] = _union_all([bar(y) for y in (-step, 0, step)])
    out["≢"] = negate(out["≡"])
    wave = max(get("≈").contours, key=lambda c: c.bounds[1])
    for ch, count in (("≃", 1), ("≅", 2)):
        h = rule if count == 2 else stem
        top = _place(wave, size=976)
        lines = [bar(top.bounds[1] - 138 - h/2 - i*(h+156), thickness=h) for i in range(count)]
        out[ch] = _union_all([top, *lines])

    # Split the available width between two full-height relation signs.
    narrow = _polygon((297, 0), (-297, 540), (-297, 540-stem),
                      (297-stem, 0), (-297, stem-540), (-297, -540))
    out["≫"] = _union_all([narrow, narrow.transform(translateX=518)])
    out["≪"] = out["≫"].transform(-1, 0, 0, 1)

    # Use the actual bracket's vertical and horizontal dimensions.
    bracket = _place(get("["))
    l, b, r, t = bracket.bounds
    vertical = min(x for x, _ in bracket.points if x > l+1)
    foot = min(y for _, y in bracket.points if y > b+1)
    floor = _polygon((l, b), (r, b), (r, foot), (vertical, foot), (vertical, t), (l, t))
    out["⌊"], out["⌋"] = floor, floor.transform(-1, 0, 0, 1)
    out["⌈"], out["⌉"] = floor.transform(1, 0, 0, -1), floor.transform(-1, 0, 0, -1)
    out["⟩"] = _angle(366 if bold else 316, DELIMITER_HALF_HEIGHT, 280 if bold else 200)
    out["⟨"] = out["⟩"].transform(-1, 0, 0, 1)

    # Keep the three mathematical ellipses on a square lattice. Preserve
    # the dot weight and tighter spacing of the baseline punctuation.
    dot = next(iter(get("…").contours))
    dx = (1248 - (dot.bounds[2] - dot.bounds[0])) / 2
    for ch, x, y in (("⋯", dx, 0), ("⋮", 0, 532), ("⋰", dx, dx), ("⋱", dx, -dx)):
        out[ch] = _union_all([_place(dot, i*x, i*y) for i in (-1, 0, 1)])
    return out


def pointers(bold: bool):
    """Give the low pointers their own drawings, distinct from ▶ and ▷."""
    left, tip, h = 16, CELL_WIDTH + 8, 366
    length = tip - left
    # Offset all three sides along their normals for a uniform open frame.
    def wedge(inset):
        x = left + inset
        r = tip - inset * hypot(length, h) / h
        y = (r - x) * h / length
        return _polygon((x, -y), (x, y), (r, 0))

    solid = wedge(0)
    open_pointer = _diff(solid, wedge(140 if bold else 108))
    out = {}
    for right, mirror, shape in (("►", "◄", solid), ("▻", "◅", open_pointer)):
        for ch, path in ((right, shape), (mirror, shape.transform(-1, 0, 0, 1, CELL_WIDTH, 0))):
            out[ord(ch)] = (f"uni{ord(ch):04X}", path.transform(translateY=OPERATOR_CENTER_Y))
    return out


def additional_glyphs(engine: MonospaceEngine, paths: dict[str, pathops.Path],
                      cmap: dict[int, str], partner: dict[str, pathops.Path] | None):
    """Return the new Unicode drawings without changing the source cmap."""
    # Inter names its unrelated U+0298 letter uni25CE. Keep that drawing
    # separate from our concentric circles at the actual U+25CE.
    names = {cp: "bullseye" if cp == 0x25CE else f"uni{cp:04X}" for cp in ADDITIONS}
    if engine.style.is_italic:
        assert partner is not None
        return {cp: (n, partner[n]) for cp, n in names.items()}

    def get(ch):
        return paths[cmap[ord(ch)]]

    bold = engine.style.is_bold
    signs = _status(engine, get("."))
    signs.update(extra_arrows(bold))
    signs.update(_math(bold, get))
    drawings = _braille(get("."), bold)
    for ch, shape in signs.items():
        bias = 44 if ch in "⌊⌈⟨" else -44 if ch in "⌋⌉⟩" else 0
        axis = X_HEIGHT / 2 if ch == "◌" else OPERATOR_CENTER_Y
        drawings[ord(ch)] = _place(shape, HALF_CELL + bias, axis)
    assert drawings.keys() == ADDITIONS
    return {cp: (names[cp], path) for cp, path in drawings.items()}
