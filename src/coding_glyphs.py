"""Custom Inter-styled high-disambiguation coding glyphs, M/@ redesigns,
and enlarged punctuation/operators for Inter Mono.

Includes:
- Dotted zero (`0`)
- Base-slab digit one (`1`) with Inter's crisp angled top flag
- Crossbar capital `I` balanced for the 1232-unit monospace cell
- Wider DejaVu-proportioned Inter-style `i` (`dotlessi`), `l` (& `lslash`), and `j` (`dotlessj`)
- Long crossbars on `f` and `t`, a flagged and footed `r`, and a solid-dot percent sign
- Uppercase `M` with suspended middle V vertex (lifted clearly off baseline y=0)
- DejaVu Sans Mono 3-wall topology `@` crafted with Inter's superelliptical curves & flat terminals
- Optically enlarged, weight-compensated punctuation & operators (`* ~ - _ : ; . , ' " ` ^ ! ? + = < > | / \\`)
"""

from __future__ import annotations
import math
import pathops
from fontTools.pens.recordingPen import RecordingPen

from engine import (
    BaseTransformRecord,
    MonospaceEngine,
    draw_glyph_recording,
    rec_bounds_unsheared,
    record_to_skia_path,
    skia_bounds_unsheared,
)
from metrics import (CAP_HEIGHT, CELL_WIDTH, DELIMITER_HALF_HEIGHT, HALF_CELL,
                     ITALIC_PIVOT_Y, MIN_SIDE_BEARING, OPERATOR_CENTER_Y, X_HEIGHT)
from repertoire import RESTORED, SCRIPT_LETTERS


def _rect_unsheared(x0: float, y0: float, x1: float, y1: float, shear: float) -> pathops.Path:
    p = pathops.Path()
    pen = p.getPen()
    pen.moveTo((x0 + shear * y0, y0))
    pen.lineTo((x1 + shear * y0, y0))
    pen.lineTo((x1 + shear * y1, y1))
    pen.lineTo((x0 + shear * y1, y1))
    pen.closePath()
    return p


def _split_contours(rec: list[tuple[str, tuple]]) -> list[list[tuple[str, tuple]]]:
    contours: list[list[tuple[str, tuple]]] = []
    cur: list[tuple[str, tuple]] = []
    for op, pts in rec:
        if op == "moveTo" and cur:
            contours.append(cur)
            cur = []
        cur.append((op, pts))
        if op in ("closePath", "endPath"):
            contours.append(cur)
            cur = []
    if cur:
        contours.append(cur)
    return contours


def _scale_contour_unsheared(
    contour: list[tuple[str, tuple]],
    shear: float,
    sx: float,
    sy: float,
    target_cx_u: float,
    target_cy: float | None = None,
    anchor_ymin: float | None = None,
    anchor_ymax: float | None = None,
) -> pathops.Path:
    b = rec_bounds_unsheared(contour, shear)
    if b is None:
        return pathops.Path()
    xmin, ymin, xmax, ymax = b
    cx0 = 0.5 * (xmin + xmax)
    cy0 = 0.5 * (ymin + ymax)

    def _map(x: float, y: float) -> tuple[float, float]:
        xu = x - shear * y
        nx_u = (xu - cx0) * sx + target_cx_u
        if anchor_ymin is not None:
            ny = anchor_ymin + (y - ymin) * sy
        elif anchor_ymax is not None:
            ny = anchor_ymax - (ymax - y) * sy
        elif target_cy is not None:
            ny = (y - cy0) * sy + target_cy
        else:
            ny = (y - cy0) * sy + cy0
        return (nx_u + shear * ny, ny)

    return record_to_skia_path(contour, _map)


def build_dotted_zero(engine: MonospaceEngine, orig_adv: int) -> BaseTransformRecord:
    """Build the dotted zero."""
    bold = engine.style.is_bold
    shear = engine.shear
    cx_u = engine.target_center_unsheared()

    target_w = 1020.0 if bold else 992.0
    # Keep the outside width in rhythm with the other figures.
    plain_rec = engine.transform_general_glyph(
        "zero", orig_adv, forced_target_width=target_w,
        extra_weight_boost=-90 if bold else 0,
    )

    period_raw = draw_glyph_recording(engine.gs_base, "period")
    bowl = plain_rec.path
    if bold:
        # Leave daylight on either side of the dot. Only open the counter,
        # keeping the outer curve, cap overshoot and slant of the digit.
        outer, inner = sorted(bowl.contours, key=lambda p: p.area, reverse=True)
        left, _, right, _ = skia_bounds_unsheared(inner, shear)
        sx = 540 / (right - left)
        bowl = pathops.Path()
        bowl.addPath(outer)
        bowl.addPath(inner.transform(sx, 0, shear*(1-sx), 1, (1-sx)*(left+right)/2, 0))
    dot_diam = 252.0 if bold else 248.0
    pb = rec_bounds_unsheared(period_raw, shear)
    assert pb is not None
    pw = pb[2] - pb[0]
    ph = pb[3] - pb[1]
    dot_path = _scale_contour_unsheared(
        period_raw,
        shear=shear,
        sx=dot_diam / pw,
        sy=dot_diam / ph,
        target_cx_u=cx_u,
        target_cy=CAP_HEIGHT * 0.5,
    )

    dotted_raw = pathops.op(bowl, dot_path, pathops.PathOp.UNION)
    dotted_clean = pathops.simplify(dotted_raw, fix_winding=True)

    return BaseTransformRecord(fn=plain_rec.fn, path=dotted_clean)


def build_coding_one(engine: MonospaceEngine, small: bool = False) -> BaseTransformRecord:
    """Builds `one` with Inter's crisp angled top flag and flat horizontal base slab."""
    bold = engine.style.is_bold
    shear = engine.shear
    # Balance the left-facing flag in runs such as 010 and 141.
    cx_u = engine.target_center_unsheared() + 24

    grade = (50 if bold else 110) if small else 0
    raw = draw_glyph_recording(engine.get_var_gset(engine.style.base_weight + grade), "one")
    y0_xs = sorted(
        pt[0] - shear * pt[1]
        for _, pts in raw
        for pt in pts
        if pt is not None and abs(pt[1]) < 3.0
    )
    orig_stem_cx = 0.5 * (y0_xs[0] + y0_xs[-1]) if len(y0_xs) >= 2 else 559.5

    new_stem_cx = cx_u + (36.0 if not bold else 40.0)
    dx_u = new_stem_cx - orig_stem_cx

    one_body = record_to_skia_path(raw, lambda x, y: (x + dx_u, y))
    slab_h = 242.0 if bold else 168.0
    if small:
        slab_h = 296.0 if bold else 222.0
    slab_half_w = 424.0 if bold else 402.0
    slab_cx = cx_u + 8.0
    slab = _rect_unsheared(slab_cx - slab_half_w, 0.0, slab_cx + slab_half_w, slab_h, shear)

    merged = pathops.op(one_body, slab, pathops.PathOp.UNION)
    clean = pathops.simplify(merged, fix_winding=True)
    return BaseTransformRecord(fn=lambda x, _d=dx_u: x + _d, path=clean)


DIGITS = "zero one two three four five six seven eight nine".split()
SCRIPT_ROLES = ("sups", "subs")
FRACTIONS = dict(zip("¼½¾⅓⅔⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞",
                     "14 12 34 13 23 15 25 35 45 16 56 18 38 58 78".split(), strict=True))
FRACTION_RUN = 956
UNIT_FRACTIONS = [ch for ch, pair in FRACTIONS.items() if pair[0] == "1"]


def _fit_script_letter(rec: BaseTransformRecord, letter: str, cx: float,
                       shear: float) -> BaseTransformRecord:
    """Narrow the finished small forms around the same slant axis as the digits."""
    # The widest diagonals and the two arches of m need more correction.
    # Keep a little extra room in the already narrow a, s and z.
    sx = 0.84 if letter in "mvwxy" else 0.91 if letter in "asz" else 0.89
    dx = cx * (1 - sx)
    if letter == "k":
        # Inter's separate script k needs the same optical correction.
        dx += 32 if shear else 20
    shape = rec.path.transform(sx, 0, shear*(1-sx), 1, dx, 0)
    if letter in ("i", "j"):
        # The dot was scaled along with the bars. Round it about its own
        # centre so the optical offset from the stem survives in italics.
        stem, dot = sorted(shape.contours, key=lambda c: c.bounds[1])
        l, b, r, t = dot.transform(1, 0, -shear, 1).bounds
        scale = (t-b) / (r-l)
        shape = pathops.Path()
        shape.addPath(stem)
        shape.addPath(dot.transform(scale, 0, shear*(1-scale), 1, (l+r)/2*(1-scale), 0))
    return BaseTransformRecord(lambda x: rec.map_x(x) * sx + dx, shape)


def build_small_forms(engine: MonospaceEngine, records: dict[str, BaseTransformRecord],
                      cmap: dict[int, str]) -> None:
    """Build the directly encoded Unicode superscripts and subscripts."""
    bold, k = engine.style.is_bold, engine.shear
    cx = engine.target_center_unsheared()
    # Use Inter's actual script baselines (including the weight-dependent shift).
    baselines = {role: records["one." + role].path.bounds[1] for role in SCRIPT_ROLES}
    sy = (records["one.sups"].path.bounds[3] - baselines["sups"]) / CAP_HEIGHT

    def grade(name, boost):
        # Interpolate a heavier master *before* reducing the size. Thin strokes
        # otherwise disappear in the small counters of 6, 8 and 9.
        x0, _, x1, _ = skia_bounds_unsheared(records[name].path, k)
        return engine.transform_general_glyph(name, engine.static_tt["hmtx"][name][0],
                                             forced_target_width=x1-x0,
                                             extra_weight_boost=boost).path

    figures = {name: grade(name, 35 if bold else 100) for name in DIGITS[2:]}
    figures["one"] = build_coding_one(engine, small=True).path
    figures["zero"] = grade("zero", -30 if bold else 55)
    dot = draw_glyph_recording(engine.gs_base, "period")
    x0, y0, x1, y1 = rec_bounds_unsheared(dot, k)
    dot_width, dot_height = x1 - x0, y1 - y0
    # Leave room for the counters in small figures. Scale before slanting.
    digit_sx = 0.64 if bold else 0.625
    letter_sx = 0.72 if bold else 0.70
    for role, base in baselines.items():
        for name, src in figures.items():
            target = name + "." + role
            path = src.transform(digit_sx, 0, k*(sy-digit_sx), sy, cx*(1-digit_sx) + k*base, base)
            if name == "zero":
                size = 144 if bold else 160
                point = _scale_contour_unsheared(
                    dot, k, size/dot_width, size/dot_height, cx, base+CAP_HEIGHT*sy/2)
                path = pathops.op(path, point, pathops.PathOp.UNION)
                assert len(list(path.contours)) == 3, target
            records[target] = BaseTransformRecord(records[target].fn, path)

        axis = base + CAP_HEIGHT * sy/2
        # Trim only the ends of the horizontal bars. The plus is nearly
        # square and its stem keeps its weight, even in the upright italic set.
        half = 302 if bold else 280
        strip = _rect_unsheared(HALF_CELL-half, base, HALF_CELL+half, base+CAP_HEIGHT*sy, 0)
        for symbol in ("plus", "minus", "equal", "parenleft", "parenright"):
            name = symbol + "." + role
            rec = records[name]
            _, lo, _, hi = rec.path.bounds
            path = rec.path.transform(translateY=axis-(lo+hi)/2)
            if symbol in ("plus", "minus", "equal"):
                path = pathops.op(path, strip, pathops.PathOp.INTERSECTION)
            records[name] = BaseTransformRecord(rec.fn, path)

        # Restore the small coding letters with their identifying bars,
        # hooks and feet. Add a little ink to the hand-drawn outlines.
        for letter in "fijlrtw":
            target = letter + "." + role
            if target not in records:
                continue
            outline = records[letter].path
            width = 20 if bold else 34
            yscale = sy - width / CAP_HEIGHT
            offset = base + width/2
            # Small w needs more room for its four diagonal strokes.
            if letter == "w":
                scale = 0.85
                tx = cx - scale * (HALF_CELL - k*X_HEIGHT) + k*offset
                path = outline.transform(scale, 0, k*(yscale-scale), yscale, tx, offset)
            else:
                path = outline.transform(letter_sx, 0, k*(yscale-letter_sx), yscale,
                                         cx*(1-letter_sx)+k*offset, offset)
            stroke = path.transform()
            stroke.stroke(width, pathops.LineCap.BUTT_CAP, pathops.LineJoin.MITER_JOIN, 2)
            shape = pathops.op(path, stroke, pathops.PathOp.UNION)
            records[target] = BaseTransformRecord(records[target].fn, shape)

    # ₔ is a turned e. Give it the x-height and baseline of the other subscripts.
    e = records["e.subs"].path
    l, b, r, t = e.bounds
    records["uni2094"] = BaseTransformRecord(records["uni2094"].fn, e.transform(-1, 0, 0, -1, l+r, b+t))

    # Apply the same fit to Inter's small forms and the custom coding letters.
    for ch in SCRIPT_LETTERS:
        name = cmap[ord(ch)]
        records[name] = _fit_script_letter(records[name], name.split(".")[0], cx, k)

    # Centre each small alphabet at its own height. Tilting about the main
    # x-height would push exponents right and indices left of their operators.
    if k:
        for role, chars in (
            ("sups", RESTORED["Superscript letters"] + "⁰¹²³⁴⁵⁶⁷⁸⁹⁽⁾"),
            ("subs", RESTORED["Subscript letters"] + "₀₁₂₃₄₅₆₇₈₉₍₎"),
        ):
            base = baselines[role]
            dx = k * (ITALIC_PIVOT_Y - (base + CAP_HEIGHT * sy / 2))
            for ch in chars:
                name = cmap[ord(ch)]
                rec = records[name]
                records[name] = BaseTransformRecord(lambda x, f=rec.fn, d=dx: f(x)+d,
                                                     rec.path.transform(translateX=dx))

    # Keep numerator and denominator at opposite corners. Shortening the
    # figures leaves room for full bowls and a common slash in every fraction.
    fraction_digits = dict(figures)
    for digit in DIGITS[2:9]:
        fraction_digits[digit] = grade(digit, 80 if bold else 172)
    def slash(half):
        # Keep the same angle in ⁄ and the built-up fractions. The standalone
        # stroke has a little more weight than the one between the figures.
        path = pathops.Path()
        pen = path.getPen()
        left, right = HALF_CELL - FRACTION_RUN//2, HALF_CELL + FRACTION_RUN//2
        pen.moveTo((left-half, 0))
        pen.lineTo((right-half, CAP_HEIGHT))
        pen.lineTo((right+half, CAP_HEIGHT))
        pen.lineTo((left+half, 0))
        pen.closePath()
        return path

    name = cmap[0x2044]
    records[name] = BaseTransformRecord(records[name].fn, slash(96 if bold else 78))
    for sign, pair in FRACTIONS.items():
        name = cmap[ord(sign)]
        path = pathops.Path()
        for upper, number in zip((True, False), pair):
            src = fraction_digits[DIGITS[int(number)]]
            left, _, right, _ = skia_bounds_unsheared(src, k)
            height = 696
            width = {"1": 390, "4": 460, "7": 440}.get(number, 430)
            sx, sy = width / (right - left), height / CAP_HEIGHT
            # In italics tilt each digit about the edge nearest the slash.
            margin = 64 if number == "1" else 44
            dx = (margin if upper else CELL_WIDTH - margin - width - k*height) - left*sx
            dy = CAP_HEIGHT-height if upper else 0
            path.addPath(src.transform(sx, 0, k*(sy-sx), sy, dx, dy))
        path.addPath(slash(80 if bold else 64))
        records[name] = BaseTransformRecord(records[name].fn, pathops.simplify(path, fix_winding=True))

    if engine.style.is_italic:
        # Inter's feminine ordinal uses a two-storey drawing even in Italic.
        # Match the real italic a while keeping the ordinal aligned with º.
        ordinal = records["ordfeminine"]
        l, b, r, t = skia_bounds_unsheared(ordinal.path, k)
        a = grade("a", 10 if bold else 45)
        al, ab, ar, at = skia_bounds_unsheared(a, k)
        sx, sy = (r-l)/(ar-al), (t-b)/(at-ab)
        dy = b - sy*ab
        path = a.transform(sx, 0, k*(sy-sx), sy, l-al*sx+k*dy, dy)
        records["ordfeminine"] = BaseTransformRecord(ordinal.fn, path)


def build_coding_capital_I(engine: MonospaceEngine) -> BaseTransformRecord:
    """Builds balanced crossbar capital `I` matched to Inter's exact stem & bar thickness."""
    bold = engine.style.is_bold
    shear = engine.shear
    cx_u = engine.target_center_unsheared()

    raw_I = draw_glyph_recording(engine.gs_base, "I")
    b_I = rec_bounds_unsheared(raw_I, shear)
    assert b_I is not None
    orig_stem_cx = 0.5 * (b_I[0] + b_I[2])
    stem_w = b_I[2] - b_I[0]

    bar_h = 252.0 if bold else 168.0
    bar_half_w = 424.0 if bold else 402.0

    stem = _rect_unsheared(cx_u - 0.5 * stem_w, 0.0, cx_u + 0.5 * stem_w, float(CAP_HEIGHT), shear)
    bot_bar = _rect_unsheared(cx_u - bar_half_w, 0.0, cx_u + bar_half_w, bar_h, shear)
    top_bar = _rect_unsheared(
        cx_u - bar_half_w, float(CAP_HEIGHT) - bar_h, cx_u + bar_half_w, float(CAP_HEIGHT), shear
    )

    u1 = pathops.op(stem, bot_bar, pathops.PathOp.UNION)
    u2 = pathops.op(u1, top_bar, pathops.PathOp.UNION)
    clean = pathops.simplify(u2, fix_winding=True)

    dx_u = cx_u - orig_stem_cx
    return BaseTransformRecord(fn=lambda x, _d=dx_u: x + _d, path=clean)


def add_capital_j_bar(rec: BaseTransformRecord, engine: MonospaceEngine) -> BaseTransformRecord:
    """Extend the J stem to the left at cap height. Leave the bowl untouched."""
    pen = RecordingPen()
    rec.path.draw(pen)
    shear = engine.shear
    stem = [p[0] - shear * p[1] for _, pts in pen.value for p in pts
            if p is not None and p[1] == CAP_HEIGHT]
    assert len(stem) == 2
    length, thickness = (376, 252) if engine.style.is_bold else (428, 168)
    flag = _rect_unsheared(min(stem) - length, CAP_HEIGHT - thickness,
                            sum(stem) / 2, CAP_HEIGHT, shear)
    joined = pathops.op(rec.path, flag, pathops.PathOp.UNION)
    return BaseTransformRecord(rec.fn, pathops.simplify(joined, fix_winding=True))


def _tittle(engine: MonospaceEngine, contour: list, stem_center: float, *, letter: str) -> pathops.Path:
    """Balance the dot over the left-facing flag shared by i and j."""
    # The round dot projects beyond the right edge of the stem. Leave a
    # small overhang, with less compensation on the wider Bold stem. The
    # slant adds another ~50 units from the top of the flag to the dot.
    scale = 1.08 if engine.style.is_bold else 1.12
    inset = (12 if engine.style.is_bold else 20) + (6 if engine.style.is_italic else 0)
    if engine.style.is_italic and letter == "i":
        # The short stem and right-facing foot make i look more upright than j.
        # Keep the dot halfway between the original inset and the slant axis.
        inset //= 2
    return _scale_contour_unsheared(contour, engine.shear, scale, scale, stem_center - inset)


def match_dotted_forms(records: dict[str, BaseTransformRecord]) -> None:
    """Reuse the final tittle on composites originally built from a separate mark."""
    for letter, forms in (("i", ("iogonek", "uni1ECB", "uni0456")), ("j", ("uni0458",))):
        dot, = (p for p in records[letter].path.contours if p.bounds[1] > X_HEIGHT)
        for form in forms:
            rec = records[form]
            shape = pathops.Path()
            for part in rec.path.contours:
                if part.bounds[1] <= X_HEIGHT:
                    shape.addPath(part)
            shape.addPath(dot)
            records[form] = BaseTransformRecord(rec.fn, shape)


def _round_foot_stem(engine: MonospaceEngine, height: int) -> tuple[pathops.Path, float, float]:
    """Draw l and the italic i from the same stem, quarter turn and terminal."""
    bold = engine.style.is_bold
    shear = engine.shear
    cx_u = engine.target_center_unsheared()
    # Use l's unrounded stem width for both letters so the curve control
    # points still coincide after conversion to TrueType and CFF.
    left, _, right, _ = rec_bounds_unsheared(draw_glyph_recording(engine.gs_base, "l"), shear)
    stem_w = right - left
    bar_h = 234.0 if bold else 164.0

    new_stem_cx = cx_u - (64.0 if not bold else 58.0)
    sl = new_stem_cx - 0.5 * stem_w
    sr = new_stem_cx + 0.5 * stem_w

    hook_l = cx_u - (468.0 if bold else 432.0)
    foot_r = cx_u + (472.0 if bold else 434.0)

    r_in = 148.0 if not bold else 118.0
    r_out_x = r_in + stem_w
    r_out_y = r_in + bar_h
    y_turn = r_out_y  # concentric center at (sr + r_in, bar_h + r_in) == (sl + r_out_x, r_out_y)
    x_turn = sr + r_in
    k_bez = 0.55228475

    def _pt(xu: float, y: float) -> tuple[float, float]:
        return (xu + shear * y, y)

    body = pathops.Path()
    pen = body.getPen()
    pen.moveTo(_pt(hook_l, height))
    pen.lineTo(_pt(sr, height))
    pen.lineTo(_pt(sr, y_turn))
    pen.curveTo(
        _pt(sr, bar_h + r_in * (1.0 - k_bez)),
        _pt(sr + r_in * (1.0 - k_bez), bar_h),
        _pt(x_turn, bar_h),
    )
    pen.lineTo(_pt(foot_r, bar_h))
    pen.lineTo(_pt(foot_r, 0.0))
    pen.lineTo(_pt(x_turn, 0.0))
    pen.curveTo(
        _pt(sl + r_out_x * (1.0 - k_bez), 0.0),
        _pt(sl, r_out_y * (1.0 - k_bez)),
        _pt(sl, y_turn),
    )
    pen.lineTo(_pt(sl, height - bar_h))
    pen.lineTo(_pt(hook_l, height - bar_h))
    pen.closePath()

    return pathops.simplify(body, fix_winding=True), new_stem_cx, (left + right) / 2


def build_coding_i_and_dotlessi(engine: MonospaceEngine) -> dict[str, BaseTransformRecord]:
    """Give i and dotless i a full foot upright and the curved l terminal in italics."""
    bold = engine.style.is_bold
    shear = engine.shear
    cx_u = engine.target_center_unsheared()

    raw_i = draw_glyph_recording(engine.gs_base, "i")
    contours = _split_contours(raw_i)
    stem_contours = [c for c in contours if (rec_bounds_unsheared(c, shear) or (0, 0, 0, 0))[3] < 1200]
    dot_contours = [c for c in contours if (rec_bounds_unsheared(c, shear) or (0, 0, 0, 0))[1] > 1150]

    sb = rec_bounds_unsheared(stem_contours[0], shear)
    assert sb is not None
    orig_stem_cx = 0.5 * (sb[0] + sb[2])
    if engine.style.is_italic:
        dotless_clean, new_stem_cx, _ = _round_foot_stem(engine, X_HEIGHT)
        # The short flag faces the preceding letter at x-height. Centre
        # the stem in the cell, translating l's terminal with it.
        dotless_clean = dotless_clean.transform(translateX=cx_u - new_stem_cx)
        new_stem_cx = cx_u
    else:
        # Give the flag and foot room beside a right stem (gi, di).
        offset = 40 if bold else 46
        stem_w = sb[2] - sb[0]
        new_stem_cx = cx_u + offset + (24 if bold else 20)
        bar_h = 234.0 if bold else 164.0

        stem_left = new_stem_cx - 0.5 * stem_w
        stem_right = new_stem_cx + 0.5 * stem_w
        hook_left = cx_u + offset - (398 if bold else 368)
        foot_left = cx_u + offset - (466 if bold else 436)
        # Keep the foot clear of a following italic stem on a 14 px grid.
        foot_right = cx_u + 478

        stem_rect = _rect_unsheared(stem_left, 0.0, stem_right, float(X_HEIGHT), shear)
        top_hook = _rect_unsheared(hook_left, float(X_HEIGHT) - bar_h, stem_right, float(X_HEIGHT), shear)
        bot_foot = _rect_unsheared(foot_left, 0.0, foot_right, bar_h, shear)

        di = pathops.op(stem_rect, top_hook, pathops.PathOp.UNION)
        di = pathops.op(di, bot_foot, pathops.PathOp.UNION)
        dotless_clean = pathops.simplify(di, fix_winding=True)

    dot_path = _tittle(engine, dot_contours[0], new_stem_cx, letter="i")
    i_full = pathops.op(dotless_clean, dot_path, pathops.PathOp.UNION)
    i_clean = pathops.simplify(i_full, fix_winding=True)

    dx_u = new_stem_cx - orig_stem_cx
    map_fn = lambda x, _d=dx_u: x + _d
    return {
        "dotlessi": BaseTransformRecord(fn=map_fn, path=dotless_clean),
        "i": BaseTransformRecord(fn=map_fn, path=i_clean),
    }


def build_coding_r(engine: MonospaceEngine) -> BaseTransformRecord:
    """SF Mono-inspired proportions redrawn for the Inter Mono stem and slant."""
    bold, italic = engine.style.is_bold, engine.style.is_italic
    dx = engine.target_center_unsheared() - HALF_CELL

    # Centre the unfooted stem farther right in italic runs like "error".
    # Keep the tip in place and take up the difference in the shoulder.
    if italic:
        dx += 8

    def pt(x: float, y: float) -> tuple[float, float]:
        if italic:
            x -= (64 if bold else 56) * max(0, min(1, (x - 650) / 296))
        return x + dx + engine.shear * y, y

    # Shorter foot, slightly overhanging flag and a deep open shoulder.
    # Use lighter horizontal strokes than i so the join stays clear in Bold.
    if bold:
        foot_l, foot_r, bar_h = 128, 926, 218
        stem_l, stem_r = 328, 614
        flag_l, flag_r, notch_y = foot_l - 20, 610, 830
    else:
        foot_l, foot_r, bar_h = 192, 916, 154
        stem_l, stem_r = 404, 582
        flag_l, flag_r, notch_y = foot_l - 22, 578, 832

    shape = pathops.Path()
    pen = shape.getPen()
    if italic:
        pen.moveTo(pt(stem_l, 0))
    else:
        pen.moveTo(pt(foot_l, 0))
        pen.lineTo(pt(foot_l, bar_h))
        pen.lineTo(pt(stem_l, bar_h))
    pen.lineTo(pt(stem_l, X_HEIGHT - bar_h))
    pen.lineTo(pt(flag_l, X_HEIGHT - bar_h))
    pen.lineTo(pt(flag_l, X_HEIGHT))
    pen.lineTo(pt(flag_r, X_HEIGHT))
    pen.lineTo(pt(flag_r, notch_y))

    # The outside rises steeply, then rolls over into a slightly flared tip.
    # Bring the inside back into the stem below half the x-height.
    if bold:
        pen.lineTo(pt(650, notch_y))
        pen.curveTo(pt(698, 1050), pt(810, 1144), pt(992, 1144))
        pen.curveTo(pt(1046, 1144), pt(1097, 1136), pt(1132, 1122))
        pen.lineTo(pt(1132, 826))
        pen.curveTo(pt(1085, 844), pt(1021, 856), pt(968, 856))
        pen.curveTo(pt(735, 856), pt(stem_r, 736), pt(stem_r, 494))
    else:
        pen.lineTo(pt(602, notch_y))
        pen.curveTo(pt(646, 1039), pt(778, 1140), pt(968, 1140))
        pen.curveTo(pt(1026, 1140), pt(1082, 1133), pt(1116, 1118))
        pen.lineTo(pt(1116, 926))
        pen.curveTo(pt(1066, 944), pt(1004, 956), pt(946, 956))
        pen.curveTo(pt(718, 956), pt(stem_r, 788), pt(stem_r, 498))
    if italic:
        pen.lineTo(pt(stem_r, 0))
    else:
        pen.lineTo(pt(stem_r, bar_h))
        pen.lineTo(pt(foot_r, bar_h))
        pen.lineTo(pt(foot_r, 0))
    pen.closePath()

    # Keep diacritics and GPOS anchors attached to the redrawn stem.
    raw = draw_glyph_recording(engine.gs_base, "r")
    base = [x for _, pts in raw for x, y in pts if y == 0]
    shift = dx + (stem_l + stem_r - min(base) - max(base)) / 2
    return BaseTransformRecord(fn=lambda x: x + shift, path=pathops.simplify(shape, fix_winding=True))


def build_crossbar_letter(engine: MonospaceEngine, name: str) -> BaseTransformRecord:
    """Extend the arms of Inter's f/t independently of their stems and crossbars."""
    bold = engine.style.is_bold
    k = engine.shear
    cx = engine.target_center_unsheared()
    italic_f = engine.style.is_italic and name.startswith("f")

    # InterVariable draws the crossbar separately. Find the two long straight
    # stem edges in the body, including the closing edge of t.
    bar, body = _split_contours(draw_glyph_recording(engine.gs_base, name))
    _, bar_y, _, top = rec_bounds_unsheared(bar, k)
    xmin, _, xmax, _ = rec_bounds_unsheared(body, k)
    edges = []
    for (_, prev), (op, pts) in zip(body, body[1:]):
        if op not in ("lineTo", "closePath"):
            continue
        x, y = pts[0] if pts else body[0][1][0]
        if abs(y - prev[-1][1]) > X_HEIGHT / 2:
            edges.append(x - k * y)
    left, right = sorted(edges)
    if name == "t":
        # Close the open side of it/lt with the stem. Keep the crossbar
        # clear of a preceding upright and the terminal long enough for ti.
        stem = cx - (112 if bold else 120)
        start = cx - 512
        bar_end = cx + (484 if bold else 470)
        tip = cx + 496
    elif italic_f:
        # Leave room for the true italic f's overhang at both ends of the cell.
        stem = cx - 24
        start = cx - (496 if bold else 470)
        tip = cx + (444 if bold else 430)
        tail = cx - (442 if bold else 420)
        bar_end = cx + (480 if bold else 452)
    else:
        stem = cx - 58
        half_width = 496 if bold else 470
        start, tip = cx - half_width, cx + half_width
        bar_end = cx + (456 if bold else 430)
    dx = stem - (left + right) / 2

    def map_x(x: float) -> float:
        # Keep the final angled cut intact. Distribute the extra length over
        # the bend and translate the straight stem without changing its weight.
        if x > right:
            t = min(1.0, (x - right) / (xmax - right - 65))
            return x + dx + t * (tip - xmax - dx)
        if italic_f and x < left:
            return x + dx + (left - x) / (left - xmin) * (tail - xmin - dx)
        return x + dx

    shape = record_to_skia_path(body, lambda x, y: (map_x(x - k * y) + k * y, y))
    crossbar = _rect_unsheared(start, bar_y, bar_end, top, k)
    merged = pathops.op(shape, crossbar, pathops.PathOp.UNION)
    return BaseTransformRecord(fn=map_x, path=pathops.simplify(merged, fix_winding=True))


def build_coding_l(engine: MonospaceEngine) -> dict[str, BaseTransformRecord]:
    """Builds wider DejaVu-proportioned Inter-style `l` (~864u Reg, ~940u Bold):
    Generous top-left horizontal bar + vertical stem + concentric 90-deg rounded bend
    continuing into a full-thickness flat horizontal right foot, plus matching `lslash` (`ł`)."""
    shear = engine.shear

    l_clean, new_stem_cx, orig_plain_stem_cx = _round_foot_stem(engine, CAP_HEIGHT)
    dx_from_plain = new_stem_cx - orig_plain_stem_cx
    l_rec = BaseTransformRecord(fn=lambda x, _d=dx_from_plain: x + _d, path=l_clean)
    result = {"l": l_rec}

    if "uni0337.lc" in engine.static_tt.getGlyphOrder():
        slash_raw = draw_glyph_recording(engine.gs_base, "uni0337.lc")
        sb = rec_bounds_unsheared(slash_raw, shear)
        if sb is not None:
            scx = 0.5 * (sb[0] + sb[2])
            slash_dx = new_stem_cx - scx
            slash_path = record_to_skia_path(slash_raw, lambda x, y: (x + slash_dx, y))
            ls_merged = pathops.op(l_clean, slash_path, pathops.PathOp.UNION)
            result["lslash"] = BaseTransformRecord(
                fn=l_rec.fn, path=pathops.simplify(ls_merged, fix_winding=True)
            )

    return result


def build_coding_j_and_dotlessj(engine: MonospaceEngine) -> dict[str, BaseTransformRecord]:
    """Builds wider Inter-style `dotlessj` and `j` (~700u Reg, ~778u Bold):
    Architectural mirror-sibling of `l` with wide top-left horizontal bar, vertical right stem,
    and concentric 90-deg rounded descender bend into a full-thickness flat horizontal left tail."""
    bold = engine.style.is_bold
    shear = engine.shear
    cx_u = engine.target_center_unsheared()

    raw_j = draw_glyph_recording(engine.gs_base, "j")
    contours = _split_contours(raw_j)
    stem_c = [c for c in contours if (rec_bounds_unsheared(c, shear) or (0, 0, 0, 0))[3] < 1200][0]
    dot_c = [c for c in contours if (rec_bounds_unsheared(c, shear) or (0, 0, 0, 0))[1] > 1150][0]

    top_xs = sorted(
        pt[0] - shear * pt[1]
        for _, pts in stem_c
        for pt in pts
        if pt is not None and pt[1] > 1050.0
    )
    stem_l0, stem_r0 = top_xs[0], top_xs[-1]
    stem_w = stem_r0 - stem_l0  # 180 Regular, 300 Bold
    orig_stem_cx = 0.5 * (stem_l0 + stem_r0)
    bar_h = 234.0 if bold else 164.0

    # The descender fills the lower left, but above the baseline j leans
    # toward its right neighbour. Move the flag, dot and stem together.
    new_stem_cx = cx_u + 100
    sl = new_stem_cx - 0.5 * stem_w
    sr = new_stem_cx + 0.5 * stem_w

    hook_l = cx_u - (402 if bold else 368)
    tail_l = cx_u - (446.0 if not bold else 474.0)

    y_bot = -428.0 if not bold else -436.0
    # Trim only the italic tail. Moving the whole j would displace the dot.
    tail_l = max(tail_l, MIN_SIDE_BEARING - shear * y_bot)
    r_in = 144.0 if not bold else 116.0
    r_out_x = r_in + stem_w
    r_out_y = r_in + bar_h
    # Concentric center at (sl - r_in, y_bot + bar_h + r_in) == (sr - r_out_x, y_bot + r_out_y)
    x_turn = sl - r_in
    y_turn = y_bot + r_out_y
    y_in_bot = y_bot + bar_h
    k_bez = 0.55228475

    def _pt(xu: float, y: float) -> tuple[float, float]:
        return (xu + shear * y, y)

    dj = pathops.Path()
    pen = dj.getPen()
    pen.moveTo(_pt(hook_l, float(X_HEIGHT)))
    pen.lineTo(_pt(sr, float(X_HEIGHT)))
    pen.lineTo(_pt(sr, y_turn))
    pen.curveTo(
        _pt(sr, y_turn - r_out_y * k_bez),
        _pt(x_turn + r_out_x * k_bez, y_bot),
        _pt(x_turn, y_bot),
    )
    pen.lineTo(_pt(tail_l, y_bot))
    pen.lineTo(_pt(tail_l, y_in_bot))
    pen.lineTo(_pt(x_turn, y_in_bot))
    pen.curveTo(
        _pt(x_turn + r_in * k_bez, y_in_bot),
        _pt(sl, y_turn - r_in * k_bez),
        _pt(sl, y_turn),
    )
    pen.lineTo(_pt(sl, float(X_HEIGHT) - bar_h))
    pen.lineTo(_pt(hook_l, float(X_HEIGHT) - bar_h))
    pen.closePath()

    dj_clean = pathops.simplify(dj, fix_winding=True)

    dot_path = _tittle(engine, dot_c, new_stem_cx, letter="j")
    j_full = pathops.op(dj_clean, dot_path, pathops.PathOp.UNION)
    j_clean = pathops.simplify(j_full, fix_winding=True)

    dx_stem = new_stem_cx - orig_stem_cx
    map_fn = lambda x, _d=dx_stem: x + _d
    return {
        "dotlessj": BaseTransformRecord(fn=map_fn, path=dj_clean),
        "j": BaseTransformRecord(fn=map_fn, path=j_clean),
    }


def build_hooked_F(engine: MonospaceEngine) -> BaseTransformRecord:
    """Fit Inter's Ƒ by shortening the arms and hook, preserving the F stem."""
    k = engine.shear
    src = draw_glyph_recording(engine.gs_base, "uni0191")
    left, bottom, right, top = rec_bounds_unsheared(src, k)
    # Inter uses its plain F as the upper component. The two baseline
    # points give the stem edges without relying on a contour index.
    plain = draw_glyph_recording(engine.gs_base, "F")
    a, b = sorted(x for _, pts in plain for x, y in pts if y == 0)
    # On a slant the hook and top arm reach opposite corners of the cell.
    width = CELL_WIDTH - 64 - k * (top - bottom) if k else (1096 if engine.style.is_bold else 1068)
    start = HALF_CELL - width / 2 - (k * (top + bottom) / 2 if k else 16)
    scale = (width - (b - a)) / (right - left - (b - a))

    def project(x):
        stem = max(0, min(x, b) - a)
        return start + stem + scale * (x - left - stem)

    path = record_to_skia_path(src, lambda x, y: (project(x - k*y) + k*y, y))
    return BaseTransformRecord(project, pathops.simplify(path, fix_winding=True))


def build_coding_w(engine: MonospaceEngine, name: str) -> BaseTransformRecord:
    """Spread W's stems and lower the middle peak to open both counters."""
    small = name == "w"
    bold, k = engine.style.is_bold, engine.shear
    height = X_HEIGHT if small else CAP_HEIGHT
    # Leave a little daylight between the top terminals in runs like www.
    # Lower both inner turns to avoid dark joins at the feet.
    half = 516 if small else 520
    stem = 204 if bold else 156
    peak = round((0.89 if small else 0.82) * height)
    turn = (246 if small else 324) if bold else (173 if small else 216)
    under = peak - ((316 if small else 384) if bold else (222 if small else 270))
    mid = 86 if bold else 72
    outer, foot, valley = (366, 218, 225) if bold else (354, 178, 244)
    if k:
        # At a slant the left foot projects towards the preceding bowl in
        # pW and the upper stroke meets the shoulder in rw. Bring in the
        # ends while keeping both diagonal strokes at their original weight.
        half = 528 if small else 520
        outer = 344 if small else 302
    side = [(-half, height), (-half+stem, height), (-valley, turn), (-mid, peak)]
    points = side + [(-x, y) for x, y in reversed(side)]
    points += [(outer, 0), (outer-foot, 0), (0, under), (foot-outer, 0), (-outer, 0)]

    # Allow for the projecting foot and the heavier left side of italic w.
    center = HALF_CELL - k * height + max(0, outer + k * height - half) / 2
    if k:
        center += 32
    path = pathops.Path()
    pen = path.getPen()
    for i, (x, y) in enumerate(points):
        (pen.lineTo if i else pen.moveTo)((center+x+k*y, y))
    pen.closePath()
    left, _, right, _ = rec_bounds_unsheared(draw_glyph_recording(engine.gs_base, name), k)
    return BaseTransformRecord(lambda x: center + (x-(left+right)/2)*2*half/(right-left),
                               pathops.simplify(path, fix_winding=True))


def build_won(engine: MonospaceEngine) -> BaseTransformRecord:
    """Make room for the two crossbars instead of compressing a complete ₩."""
    bold, k = engine.style.is_bold, engine.shear
    # Thin the diagonals near the intersections. Leave three distinct white
    # spaces between the bars and a clear tip below each internal notch.
    stem, mid, notch = (162, 72, 184) if bold else (134, 61, 164)
    outer, inner = (320, 150) if bold else (312, 166)
    half = 486 if k else 540
    side = [(-half, CAP_HEIGHT), (-half+stem, CAP_HEIGHT),
            (-237, notch), (-mid, CAP_HEIGHT)]
    points = side + [(-x, y) for x, y in reversed(side)]
    points += [(outer, 0), (inner, 0), (0, 1280), (-inner, 0), (-outer, 0)]
    center = HALF_CELL - k * OPERATOR_CENTER_Y
    path = pathops.Path()
    pen = path.getPen()
    for i, (x, y) in enumerate(points):
        (pen.lineTo if i else pen.moveTo)((center+x+k*y, y))
    pen.closePath()
    span, thickness = (536 if k else 564), (146 if bold else 116)
    for cy in (566, 924):
        bar = _rect_unsheared(center-span, cy-thickness/2, center+span, cy+thickness/2, k)
        path = pathops.op(path, bar, pathops.PathOp.UNION)
    return BaseTransformRecord(lambda x: x, pathops.simplify(path, fix_winding=True))


def build_coding_capital_M(engine: MonospaceEngine) -> BaseTransformRecord:
    """Builds Inter-styled uppercase `M` with suspended middle V vertex (y=420..430,
    clearly above baseline y=0), preserving Inter's flat top shoulders, stem weights,
    and subtle upper inner ink-trap geometry."""
    bold = engine.style.is_bold
    shear = engine.shear
    cx_u = engine.target_center_unsheared()

    raw_M = draw_glyph_recording(engine.gs_base, "M")
    mb = rec_bounds_unsheared(raw_M, shear)
    orig_cx = 0.5 * (mb[0] + mb[2]) if mb is not None else 925.0
    orig_w = (mb[2] - mb[0]) if mb is not None else 1490.0

    half_w = 524.0 if shear else 510.0
    xl = cx_u - half_w
    xr = cx_u + half_w

    stem_w = 260.0 if bold else 174.0
    shoulder_w = 296.0 if bold else 228.0
    v_tip_half = 88.0 if bold else 65.0
    v_bot_y = 440.0 if bold else 420.0
    v_crotch_y = 810.0 if bold else 690.0

    join_y = 1040.0 if bold else 1140.0
    trap_y = 1200.0 if bold else 1285.0
    trap_dx = 12.0 if bold else 10.0

    def _pt(xu: float, y: float) -> tuple[float, float]:
        return (xu + shear * y, y)

    p = pathops.Path()
    pen = p.getPen()
    pen.moveTo(_pt(xl, 0.0))
    pen.lineTo(_pt(xl, float(CAP_HEIGHT)))
    pen.lineTo(_pt(xl + shoulder_w, float(CAP_HEIGHT)))
    pen.lineTo(_pt(cx_u - trap_dx * 0.6, v_crotch_y + 70.0))
    pen.lineTo(_pt(cx_u, v_crotch_y))
    pen.lineTo(_pt(cx_u + trap_dx * 0.6, v_crotch_y + 70.0))
    pen.lineTo(_pt(xr - shoulder_w, float(CAP_HEIGHT)))
    pen.lineTo(_pt(xr, float(CAP_HEIGHT)))
    pen.lineTo(_pt(xr, 0.0))
    pen.lineTo(_pt(xr - stem_w, 0.0))
    pen.lineTo(_pt(xr - stem_w, join_y))
    pen.lineTo(_pt(xr - stem_w + trap_dx, trap_y))
    pen.lineTo(_pt(cx_u + v_tip_half, v_bot_y))
    pen.lineTo(_pt(cx_u - v_tip_half, v_bot_y))
    pen.lineTo(_pt(xl + stem_w - trap_dx, trap_y))
    pen.lineTo(_pt(xl + stem_w, join_y))
    pen.lineTo(_pt(xl + stem_w, 0.0))
    pen.closePath()

    sx_m = (2.0 * half_w) / orig_w if orig_w > 1.0 else 1.0
    map_fn = lambda x, _c0=orig_cx, _s=sx_m, _ct=cx_u: (x - _c0) * _s + _ct
    return BaseTransformRecord(fn=map_fn, path=pathops.simplify(p, fix_winding=True))


def build_dejavu_inter_at(engine: MonospaceEngine, y_offset: float = 0.0) -> BaseTransformRecord:
    """Builds DejaVu Sans Mono's iconic 3-wall monospace `@` topology in Inter's Neo-Grotesque
    design language (superelliptical curves, straight inner stem counter wall, flat 90-deg right
    stem base cut, and crisp lower terminal). Also used for `at.case` with small vertical lift."""
    bold = engine.style.is_bold
    shear = engine.shear
    cx_u = engine.target_center_unsheared()

    # Distribute the available space between the outer loop and inner bowl.
    half_width = 560.0 if shear else 526.0
    if not shear:
        cx_u += 14
    x_out_l = cx_u - half_width
    w_out_l = 180.0 if bold else 142.0
    x_in_l = x_out_l + w_out_l

    x_stem_r = cx_u + half_width
    w_stem = 184.0 if bold else 144.0
    x_stem_l = x_stem_r - w_stem

    # Inner single-storey `a` bowl left edge.
    x_bowl_l = cx_u - (198.0 if bold else 204.0) + (0 if shear else 14)
    w_bowl = 174.0 if bold else 140.0
    x_cnt_l = x_bowl_l + w_bowl
    x_cnt_r = x_stem_l

    y_top_out = (1416.0 if not bold else 1424.0) + y_offset
    h_top = 170.0 if bold else 134.0
    y_top_in = y_top_out - h_top

    y_bot_out = (-310.0 if not bold else -320.0) + y_offset
    h_bot = 170.0 if bold else 134.0
    y_bot_in = y_bot_out + h_bot

    y_mid = 548.0 + y_offset
    y_bowl_top = (1000.0 if bold else 988.0) + y_offset
    y_bowl_bot = (96.0 if bold else 108.0) + y_offset
    h_bowl_tb = 162.0 if bold else 130.0
    y_cnt_top = y_bowl_top - h_bowl_tb
    y_cnt_bot = y_bowl_bot + h_bowl_tb

    y_stem_bot = (112.0 if not bold else 102.0) + y_offset
    y_arch_join = 906.0 + y_offset

    ks = 0.585

    def _pt(xu: float, y: float) -> tuple[float, float]:
        return (xu + shear * y, y)

    # 1. Outer C-hood flowing continuously into the shared right vertical stem
    x_top_apex = cx_u + 84.0
    x_bot_apex = cx_u + 144.0
    x_term_in = cx_u + 382.0
    y_term_in = y_bot_in + 44.0
    x_term_out = cx_u + 426.0
    y_term_out = y_bot_out + 52.0

    hood = pathops.Path()
    hp = hood.getPen()
    hp.moveTo(_pt(x_stem_r, y_stem_bot))
    hp.lineTo(_pt(x_stem_r, y_arch_join))
    hp.curveTo(
        _pt(x_stem_r, y_arch_join + (y_top_out - y_arch_join) * ks),
        _pt(x_top_apex + (x_stem_r - x_top_apex) * ks, y_top_out),
        _pt(x_top_apex, y_top_out),
    )
    hp.curveTo(
        _pt(x_top_apex - (x_top_apex - x_out_l) * ks, y_top_out),
        _pt(x_out_l, y_mid + (y_top_out - y_mid) * ks),
        _pt(x_out_l, y_mid),
    )
    hp.curveTo(
        _pt(x_out_l, y_mid - (y_mid - y_bot_out) * ks),
        _pt(x_bot_apex - (x_bot_apex - x_out_l) * ks, y_bot_out),
        _pt(x_bot_apex, y_bot_out),
    )
    hp.curveTo(
        _pt(x_bot_apex + (x_term_out - x_bot_apex) * 0.48, y_bot_out),
        _pt(x_term_out - 54.0, y_term_out - 18.0),
        _pt(x_term_out, y_term_out),
    )
    hp.lineTo(_pt(x_term_in, y_term_in))
    xb_in = x_bot_apex - 12.0
    hp.curveTo(
        _pt(x_term_in - 50.0, y_term_in - 16.0),
        _pt(xb_in + (x_term_in - xb_in) * 0.48, y_bot_in),
        _pt(xb_in, y_bot_in),
    )
    hp.curveTo(
        _pt(xb_in - (xb_in - x_in_l) * ks, y_bot_in),
        _pt(x_in_l, y_mid - (y_mid - y_bot_in) * ks),
        _pt(x_in_l, y_mid),
    )
    xt_in = x_top_apex - 8.0
    hp.curveTo(
        _pt(x_in_l, y_mid + (y_top_in - y_mid) * ks),
        _pt(xt_in - (xt_in - x_in_l) * ks, y_top_in),
        _pt(xt_in, y_top_in),
    )
    hp.curveTo(
        _pt(xt_in + (x_stem_l - xt_in) * ks, y_top_in),
        _pt(x_stem_l, y_arch_join + (y_top_in - y_arch_join) * ks),
        _pt(x_stem_l, y_arch_join),
    )
    hp.lineTo(_pt(x_stem_l, y_stem_bot))
    hp.closePath()

    # 2. Inner single-storey Inter `a` bowl with crotch relief at x_stem_l
    xc_out = 0.5 * (x_bowl_l + x_stem_l) + 28.0
    crotch_top_y = y_bowl_top - (96.0 if bold else 74.0)
    crotch_bot_y = y_bowl_bot + (96.0 if bold else 74.0)
    x_weld = x_stem_l + 0.45 * w_stem

    bowl_out = pathops.Path()
    bp = bowl_out.getPen()
    bp.moveTo(_pt(x_weld, crotch_top_y))
    bp.lineTo(_pt(x_stem_l, crotch_top_y))
    bp.curveTo(
        _pt(x_stem_l - 26.0, y_bowl_top - 18.0),
        _pt(xc_out + (x_stem_l - xc_out) * 0.48, y_bowl_top),
        _pt(xc_out, y_bowl_top),
    )
    bp.curveTo(
        _pt(xc_out - (xc_out - x_bowl_l) * ks, y_bowl_top),
        _pt(x_bowl_l, y_mid + (y_bowl_top - y_mid) * ks),
        _pt(x_bowl_l, y_mid),
    )
    bp.curveTo(
        _pt(x_bowl_l, y_mid - (y_mid - y_bowl_bot) * ks),
        _pt(xc_out - (xc_out - x_bowl_l) * ks, y_bowl_bot),
        _pt(xc_out, y_bowl_bot),
    )
    bp.curveTo(
        _pt(xc_out + (x_stem_l - xc_out) * 0.48, y_bowl_bot),
        _pt(x_stem_l - 26.0, y_bowl_bot + 18.0),
        _pt(x_stem_l, crotch_bot_y),
    )
    bp.lineTo(_pt(x_weld, crotch_bot_y))
    bp.closePath()

    # 3. Inner `a` counter with Inter `a.1`/`d`-style straight right stem wall segment
    xc_cnt = 0.5 * (x_cnt_l + x_cnt_r) + 16.0
    y_flat_half = 82.0 if not bold else 64.0
    cnt = pathops.Path()
    cp = cnt.getPen()
    cp.moveTo(_pt(x_cnt_r, y_mid - y_flat_half))
    cp.lineTo(_pt(x_cnt_r, y_mid + y_flat_half))
    cp.curveTo(
        _pt(x_cnt_r, y_mid + y_flat_half + (y_cnt_top - (y_mid + y_flat_half)) * 0.62),
        _pt(xc_cnt + (x_cnt_r - xc_cnt) * 0.58, y_cnt_top),
        _pt(xc_cnt, y_cnt_top),
    )
    cp.curveTo(
        _pt(xc_cnt - (xc_cnt - x_cnt_l) * ks, y_cnt_top),
        _pt(x_cnt_l, y_mid + (y_cnt_top - y_mid) * ks),
        _pt(x_cnt_l, y_mid),
    )
    cp.curveTo(
        _pt(x_cnt_l, y_mid - (y_mid - y_cnt_bot) * ks),
        _pt(xc_cnt - (xc_cnt - x_cnt_l) * ks, y_cnt_bot),
        _pt(xc_cnt, y_cnt_bot),
    )
    cp.curveTo(
        _pt(xc_cnt + (x_cnt_r - xc_cnt) * 0.58, y_cnt_bot),
        _pt(x_cnt_r, y_mid - y_flat_half - ((y_mid - y_flat_half) - y_cnt_bot) * 0.62),
        _pt(x_cnt_r, y_mid - y_flat_half),
    )
    cp.closePath()

    merged = pathops.op(hood, bowl_out, pathops.PathOp.UNION)
    carved = pathops.op(merged, cnt, pathops.PathOp.DIFFERENCE)
    return BaseTransformRecord(fn=lambda x: x, path=pathops.simplify(carved, fix_winding=True))


def build_solid_percent(engine: MonospaceEngine, *, per_mille: bool = False) -> BaseTransformRecord:
    """Pair Inter's solid dots with a diagonal cut horizontally at both ends."""
    bold = engine.style.is_bold
    tip_pad, dot_pad = 80, 136
    if per_mille:
        # Raise the slash to balance the gaps above and below its left end.
        mid, angle = 902, math.radians(37)
        stroke = 164 if bold else 136
        upper = (360, CAP_HEIGHT - 254, 448) if bold else (346, CAP_HEIGHT - 252, 418)
        size, y, gap = (396, 230, 120) if bold else (372, 232, 134)
        right = CELL_WIDTH - dot_pad - size // 2
        dots = [upper, (right - size - gap, y, size), (right, y, size)]
    else:
        mid, angle = CAP_HEIGHT // 2, math.radians(50)
        stroke = 170 if bold else 140
        size, inset = (528, 286) if bold else (500, 290)
        x = dot_pad + size // 2
        dots = [(x, CAP_HEIGHT - inset, size), (CELL_WIDTH - x, inset, size)]

    # Project the perpendicular stroke thickness onto each horizontal cut.
    cut = 2 * round(stroke / (2 * math.sin(angle)))
    left, right = tip_pad, CELL_WIDTH - tip_pad
    half_rise = round((right - left - cut) * math.tan(angle) / 2)
    shape = pathops.Path()
    pen = shape.getPen()
    low, high = mid - half_rise, mid + half_rise
    if per_mille:
        # At 37 degrees the outer corners taper to fine points. Join the
        # horizontal and diagonal tangents with a small circular arc.
        radius = 34 if bold else 28
        slope = math.atan2(high - low, right - left - cut)
        trim = radius / math.tan(slope / 2)
        control = trim - 4 * radius / 3 * math.tan((math.pi - slope) / 4)
        ux, uy = math.cos(slope), math.sin(slope)

        def tip(x, y, direction):
            t, c = direction * trim, direction * control
            pen.lineTo((x + t, y))
            pen.curveTo((x + c, y), (x + c * ux, y + c * uy), (x + t * ux, y + t * uy))

        pen.moveTo((left + cut, low))
        tip(left, low, 1)
        pen.lineTo((right - cut, high))
        tip(right, high, -1)
    else:
        pen.moveTo((left, low))
        pen.lineTo((right - cut, high))
        pen.lineTo((right, high))
        pen.lineTo((left + cut, low))
    pen.closePath()

    dot = draw_glyph_recording(engine.gs_base, "period")
    xmin, ymin, xmax, ymax = rec_bounds_unsheared(dot)
    for x, y, diameter in dots:
        circle = _scale_contour_unsheared(
            dot, 0.0, diameter / (xmax - xmin), diameter / (ymax - ymin), x, y,
        )
        circle.draw(pen)
    return BaseTransformRecord(fn=lambda x: x, path=pathops.simplify(shape, fix_winding=True))


def _parentheses(engine: MonospaceEngine) -> dict[str, BaseTransformRecord]:
    """Ease the turn through the middle while keeping Inter's flat cuts."""
    width, stem, tip = (622, 324, 320) if engine.style.is_bold else (502, 198, 208)
    half = DELIMITER_HALF_HEIGHT
    # Each edge is a single symmetric cubic split at its horizontal
    # extremum. With x proportional to t² and y odd in t, the two halves
    # share the same curvature progression through the operator axis.
    rise = 0.40 * half
    shoulder = 2 * rise
    outer = (width - tip) / 3
    inner = stem + (width - stem) / 3
    path = pathops.Path()
    pen = path.getPen()
    pen.moveTo((0, 0))
    pen.curveTo((0, rise), (outer, shoulder), (width - tip, half))
    pen.lineTo((width, half))
    pen.curveTo((inner, shoulder), (stem, rise), (stem, 0))
    pen.curveTo((stem, -rise), (inner, -shoulder), (width, -half))
    pen.lineTo((width - tip, -half))
    pen.curveTo((outer, -shoulder), (0, -rise), (0, 0))
    pen.closePath()

    pair = {}
    for name, side in (("parenleft", 1), ("parenright", -1)):
        center = engine.target_center_unsheared() + side * 44
        dx = center - side * width / 2 + engine.shear * OPERATOR_CENTER_Y
        shape = path.transform(side, 0, engine.shear, 1, dx, OPERATOR_CENTER_Y)
        src = draw_glyph_recording(engine.gs_base, name)
        left, _, right, _ = rec_bounds_unsheared(src, engine.shear)
        scale = width / (right - left)
        shift = center - (left + right) * scale / 2
        pair[name] = BaseTransformRecord(lambda x, s=scale, d=shift: x * s + d, shape)
    return pair


def _text_quotes(engine: MonospaceEngine) -> dict[str, BaseTransformRecord]:
    """Use curved quotation marks for prose, leaving ASCII quotes and primes distinct."""
    bold, k = engine.style.is_bold, engine.shear
    result = {}
    # Draw each pair from the same mark. Inter's curved source contours
    # become the sole Unicode drawings in the output, with no GSUB feature.
    for single, double, offset in (
        ("quoteleft", "quotedblleft", 64),
        ("quoteright", "quotedblright", -64),
        ("quotesinglbase", "quotedblbase", 64),
        ("quotereversed", "quotedblreversed", 64),
    ):
        raw = draw_glyph_recording(engine.gs_base, single + ".ss03")
        low = single == "quotesinglbase"
        top = (320 if bold else 250) if low else CAP_HEIGHT + 16
        # Pull italic low quotes into the text as well. Without the
        # correction both lobes can land on adjacent pixels at 10 ppem.
        center = engine.target_center_unsheared() + offset + k * (240 if low else -600)
        mark = _scale_contour_unsheared(raw, k, 1.04, 1, center, anchor_ymax=top)
        result[single] = BaseTransformRecord(lambda x: x, mark)
        half = 266 if bold else 224
        pair = mark.transform(translateX=-half)
        pair.addPath(mark.transform(translateX=half))
        result[double] = BaseTransformRecord(lambda x: x, pair)
    return result


def build_enlarged_punctuation_and_operators(
    engine: MonospaceEngine,
    hmtx: dict[str, tuple[int, int]],
) -> dict[str, BaseTransformRecord]:
    """Crafts enlarged, optically balanced punctuation & coding operators (`* ~ - _ : ; . ,` etc.)."""
    bold = engine.style.is_bold
    shear = engine.shear
    cx_u = engine.target_center_unsheared()
    out: dict[str, BaseTransformRecord] = {}
    out["percent"] = build_solid_percent(engine)
    out["perthousand"] = build_solid_percent(engine, per_mille=True)
    # The italic's top-right tip and bottom-left tip need equal clearance.
    hash_width = 1036 if shear else (1112 if bold else 1088)
    out["numbersign"] = engine.transform_general_glyph(
        "numbersign", hmtx["numbersign"][0], forced_target_width=hash_width,
        x_bias=HALF_CELL - cx_u - shear * CAP_HEIGHT / 2,
        extra_weight_boost=-28 if bold else 0,
    )

    # Use Inter's case asterisk for its shape, then centre it with the operators below.
    ast_src = "asterisk.case" if "asterisk.case" in hmtx else "asterisk"
    out["asterisk.case"] = engine.transform_general_glyph(
        ast_src,
        hmtx[ast_src][0],
        forced_target_width=976.0 if bold else 956.0,
        extra_weight_boost=25.0,
    )
    out["asterisk"] = out["asterisk.case"]

    # Preserve the wave without making the stroke heavier than neighbouring signs.
    tilde_raw = draw_glyph_recording(engine.gs_base, "asciitilde")
    tb = rec_bounds_unsheared(tilde_raw, shear)
    if tb is not None:
        orig_cy = 0.5 * (tb[1] + tb[3])
        out["asciitilde"] = engine.transform_general_glyph(
            "asciitilde",
            hmtx["asciitilde"][0],
            forced_target_width=1032.0 if bold else 1016.0,
            y_scale=1.12,
            y_shift=OPERATOR_CENTER_Y - orig_cy,
            extra_weight_boost=10.0,
        )

    # 3. Separate en and em dashes without running into the next letter.
    # Keep text dashes on the same axis as the mathematical signs.
    axis = OPERATOR_CENTER_Y
    half_stroke = 124 if bold else 84
    for name, half_width in (("hyphen", 460), ("minus", 470), ("plus", 492),
                             ("endash", 416), ("figuredash", 478), ("emdash", 508 if bold else 524)):
        slope = 0 if name in ("plus", "minus") else shear
        center = HALF_CELL - slope * axis
        rule = _rect_unsheared(center - half_width, axis - half_stroke,
                               center + half_width, axis + half_stroke, slope)
        if name == "plus":
            half_stem, half_height = (128, 513) if bold else (88, 483)
            stem = _rect_unsheared(HALF_CELL - half_stem, axis - half_height,
                                    HALF_CELL + half_stem, axis + half_height, 0)
            rule = pathops.op(rule, stem, pathops.PathOp.UNION)
        out[name] = BaseTransformRecord(lambda x: x, pathops.simplify(rule, fix_winding=True))

    # 4. `_` (underscore): Upright flat baseline bar widened to 1048 / 1056 units
    us_h = 256.0 if bold else 188.0
    us_half_w = 528.0 if bold else 524.0
    us_top = -24.0
    us_path = pathops.simplify(
        _rect_unsheared(HALF_CELL - us_half_w, us_top - us_h, HALF_CELL + us_half_w, us_top, 0.0),
        fix_winding=True,
    )
    out["underscore"] = BaseTransformRecord(fn=lambda x: x, path=us_path)

    # 5. `.` (period), `·` (periodcentered), `,` (comma), `:` (colon), `;` (semicolon)
    dot_zoom = 1.21 if bold else 1.28
    comma_zoom = 1.19 if bold else 1.26

    period_raw = draw_glyph_recording(engine.gs_base, "period")
    period_path = pathops.simplify(
        _scale_contour_unsheared(
            period_raw, shear, dot_zoom, dot_zoom, target_cx_u=cx_u, anchor_ymin=-18.0
        ),
        fix_winding=True,
    )
    out["period"] = BaseTransformRecord(fn=lambda x: x, path=period_path)
    out["onedotleader"] = out["period"]

    pcent_path = pathops.simplify(
        _scale_contour_unsheared(
            period_raw, shear, dot_zoom, dot_zoom, target_cx_u=cx_u, target_cy=OPERATOR_CENTER_Y
        ),
        fix_winding=True,
    )
    out["periodcentered"] = BaseTransformRecord(fn=lambda x: x, path=pcent_path)

    comma_raw = draw_glyph_recording(engine.gs_base, "comma")
    cb = rec_bounds_unsheared(comma_raw, shear)
    assert cb is not None
    comma_top = cb[3] * 1.08
    # Keep the tail clear of the link underline, including in semicolons.
    comma_sy = (comma_top + (404 if bold else 388)) / (cb[3] - cb[1])
    comma_path = pathops.simplify(
        _scale_contour_unsheared(
            comma_raw, shear, comma_zoom, comma_sy, target_cx_u=cx_u, anchor_ymax=comma_top
        ),
        fix_winding=True,
    )
    out["comma"] = BaseTransformRecord(fn=lambda x: x, path=comma_path)

    # Place the colon between the lowercase and numeral midlines. Move both
    # dots along the italic axis, keeping the semicolon's comma on the baseline.
    colon_lift = 80.0
    colon_bottom_dot = period_path.transform(1, 0, 0, 1, shear * colon_lift, colon_lift)
    colon_top_dot = _scale_contour_unsheared(
        period_raw, shear, dot_zoom, dot_zoom, target_cx_u=cx_u, anchor_ymax=1096.0 + colon_lift
    )
    colon_path = pathops.simplify(
        pathops.op(colon_bottom_dot, colon_top_dot, pathops.PathOp.UNION), fix_winding=True
    )
    out["colon"] = BaseTransformRecord(fn=lambda x: x, path=colon_path)

    semi_path = pathops.simplify(
        pathops.op(comma_path, colon_top_dot, pathops.PathOp.UNION), fix_winding=True
    )
    out["semicolon"] = BaseTransformRecord(fn=lambda x: x, path=semi_path)

    # 6. `'`, `"`, `` ` ``, `^`
    q1_raw = draw_glyph_recording(engine.gs_base, "quotesingle")
    q_zoom = 1.18 if bold else 1.24
    q1_path = pathops.simplify(
        _scale_contour_unsheared(
            q1_raw, shear, q_zoom, 1.12, target_cx_u=cx_u, anchor_ymax=float(CAP_HEIGHT) + 12.0
        ),
        fix_winding=True,
    )
    out["quotesingle"] = BaseTransformRecord(fn=lambda x: x, path=q1_path)

    q_half_sep = 232.0 if bold else 218.0
    q2_left = _scale_contour_unsheared(
        q1_raw, shear, q_zoom * 0.96, 1.12, target_cx_u=cx_u - q_half_sep, anchor_ymax=float(CAP_HEIGHT) + 12.0
    )
    q2_right = _scale_contour_unsheared(
        q1_raw, shear, q_zoom * 0.96, 1.12, target_cx_u=cx_u + q_half_sep, anchor_ymax=float(CAP_HEIGHT) + 12.0
    )
    out["quotedbl"] = BaseTransformRecord(
        fn=lambda x: x,
        path=pathops.simplify(pathops.op(q2_left, q2_right, pathops.PathOp.UNION), fix_winding=True),
    )

    out.update(_text_quotes(engine))

    if "grave" in hmtx:
        grave_raw = draw_glyph_recording(engine.gs_base, "grave")
        out["grave"] = BaseTransformRecord(
            fn=lambda x: x,
            path=pathops.simplify(
                _scale_contour_unsheared(grave_raw, shear, 1.32, 1.28, target_cx_u=cx_u),
                fix_winding=True,
            ),
        )

    if "asciicircum" in hmtx:
        out["asciicircum"] = engine.transform_general_glyph(
            "asciicircum",
            hmtx["asciicircum"][0],
            forced_target_width=920.0,
            y_scale=1.14,
            extra_weight_boost=35.0,
        )

    # 7. `!` and `?`
    for g_ex in ("exclam", "question"):
        if g_ex in hmtx:
            raw_g = draw_glyph_recording(engine.gs_base, g_ex)
            parts = _split_contours(raw_g)
            upper = [c for c in parts if (rec_bounds_unsheared(c, shear) or (0, 0, 0, 0))[3] > 500]
            lower = [c for c in parts if (rec_bounds_unsheared(c, shear) or (0, 0, 0, 0))[3] <= 500]
            if upper and lower:
                ub = rec_bounds_unsheared(upper[0], shear)
                lb = rec_bounds_unsheared(lower[0], shear)
                assert ub is not None and lb is not None
                orig_dot_cx = 0.5 * (lb[0] + lb[2])
                # The hook of ? carries more ink to the right of its dot.
                # Translate both parts together to keep the stem aligned.
                center = cx_u - (48 if g_ex == "question" else 0)
                dx_g = center - orig_dot_cx
                upper_sx = 1.12 if g_ex == "exclam" else 1.04
                # Keep the hook clear of the dot even when the inverted
                # question falls between pixel rows at 11 and 14 ppem.
                trim = 28 if g_ex == "question" else 0
                up_path = _scale_contour_unsheared(
                    upper[0],
                    shear,
                    sx=upper_sx,
                    sy=1 - trim / (ub[3] - ub[1]),
                    target_cx_u=0.5 * (ub[0] + ub[2]) + dx_g,
                    anchor_ymax=ub[3],
                )
                # The native bold dot already fills the available space at
                # small sizes. Further enlargement closes the gap at 15 px.
                scale = 1.0 if bold else dot_zoom * 0.96
                lo_path = _scale_contour_unsheared(
                    lower[0],
                    shear,
                    sx=scale,
                    sy=scale,
                    target_cx_u=center,
                    anchor_ymin=-18.0,
                )
                out[g_ex] = BaseTransformRecord(
                    fn=lambda x, _d=dx_g: x + _d,
                    path=pathops.simplify(
                        pathops.op(up_path, lo_path, pathops.PathOp.UNION), fix_winding=True
                    ),
                )
                # The inverted pair shares the same weight and dot clearance.
                # Keep the left curve of italic ¿ away from a preceding low stroke.
                inset = max(0, out[g_ex].path.bounds[2] + 112 - CELL_WIDTH) if shear else 0
                inverted = out[g_ex].path.transform(-1, 0, 0, -1, CELL_WIDTH + inset, X_HEIGHT)
                out[g_ex + "down"] = BaseTransformRecord(lambda x: x, inverted)

    # 8. Core math/comparison/pipe operators (`+ = < > | / \`) & delimiters (`( ) [ ] { }`)
    # Match side bearings in strings such as ==, =>, <= and >=.
    for op_g in ("equal", "less", "greater"):
        if op_g in hmtx:
            out[op_g] = engine.transform_general_glyph(
                op_g, hmtx[op_g][0], forced_target_width=976.0, extra_weight_boost=25.0
            )

    if "bar" in hmtx:
        bar_w = 246.0 if bold else 182.0
        # Match the square brackets. U+2502 still spans the whole row.
        def bar_at(x: float, bottom=-DELIMITER_HALF_HEIGHT, top=DELIMITER_HALF_HEIGHT) -> pathops.Path:
            return _rect_unsheared(x - bar_w / 2, axis + bottom, x + bar_w / 2, axis + top, 0)

        out["bar"] = BaseTransformRecord(fn=lambda x: x, path=bar_at(HALF_CELL))
        broken = bar_at(HALF_CELL, top=-200)
        broken.addPath(bar_at(HALF_CELL, bottom=200))
        out["brokenbar"] = BaseTransformRecord(lambda x: x, broken)
        if "verticalbardbl" in hmtx:
            # U+2016 contains two bars, not a base with a combining accent.
            offset = bar_w / 2 + 180
            pair = pathops.op(bar_at(HALF_CELL - offset), bar_at(HALF_CELL + offset), pathops.PathOp.UNION)
            out["verticalbardbl"] = BaseTransformRecord(fn=lambda x: x, path=pair)

    for sl_g in ("slash", "backslash"):
        if sl_g in hmtx:
            out[sl_g] = engine.transform_general_glyph(
                sl_g, hmtx[sl_g][0], forced_target_width=748.0, extra_weight_boost=25.0
            )

    out.update(_parentheses(engine))
    # Square brackets have their main stem on the outside. In curly
    # braces it is the inside strokes that carry most of the weight.
    for left_g, right_g, sx_d, inset in (
        ("bracketleft", "bracketright", 1.18, 64),
        ("bracketleft_quill", "bracketright_quill", 1.18, 64),
        ("braceleft", "braceright", 1.12, 6),
    ):
        for name, bias in ((left_g, inset), (right_g, -inset)):
            base = engine.transform_general_glyph(name, hmtx[name][0], forced_sx=sx_d, x_bias=bias)
            _, bottom, _, top = base.path.bounds
            pen = RecordingPen()
            base.path.draw(pen)
            half = DELIMITER_HALF_HEIGHT
            mid = (top + bottom) / 2

            def center_delimiter(x, y):
                if abs(y - mid) < 425:
                    ny = axis + y - mid
                else:
                    # Translate both terminals without thinning their strokes.
                    ny = axis + half + y - top if y > mid else axis - half + y - bottom
                return x + shear * (ny - y), ny

            out[name] = BaseTransformRecord(base.fn, record_to_skia_path(pen.value, center_delimiter))

    # Use round, separate dots even when three of them share a single cell.
    for name, offsets, diameter in (
        ("twodotleader", (-242, 242), 350 if bold else 310),
        ("ellipsis", (-394, 0, 394), 280 if bold else 246),
    ):
        pieces = pathops.Path()
        dot_pen = pieces.getPen()
        xmin, ymin, xmax, ymax = rec_bounds_unsheared(period_raw, shear)
        for offset in offsets:
            _scale_contour_unsheared(
                period_raw, shear, diameter / (xmax-xmin), diameter / (ymax-ymin),
                target_cx_u=cx_u + offset, anchor_ymin=-14,
            ).draw(dot_pen)
        out[name] = BaseTransformRecord(lambda x: x, pathops.simplify(pieces, fix_winding=True))

    for name in ("asterisk", "equal", "less", "greater", "multiply", "divide", "slash", "backslash",
                 "plusminus", "notequal", "approxequal", "lessequal", "greaterequal"):
        base = out.get(name) or engine.transform_general_glyph(name, hmtx[name][0])
        _, bottom, _, top = base.path.bounds
        dy = OPERATOR_CENTER_Y - (bottom + top) / 2
        out[name] = BaseTransformRecord(base.fn, base.path.transform(translateY=dy))

    return out
