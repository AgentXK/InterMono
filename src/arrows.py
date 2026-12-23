"""Single-cell arrow drawings. All lengths are in Inter Mono font units."""
from __future__ import annotations

from math import sqrt
import pathops

from engine import BaseTransformRecord
from metrics import HALF_CELL, OPERATOR_CENTER_Y

# The circular arrows and keyboard symbols use proportional Inter outlines.
ARROWS = "←↑→↓↔↕↖↗↘↙↩↪↰↱↳↴↵↺↻⇐⇒⇔⇞⇟⇤⇥⇧⇪⟵⟶⟷⟸⟹⟺⤓"


def _polygon(*points) -> pathops.Path:
    path = pathops.Path()
    pen = path.getPen()
    pen.moveTo(points[0])
    for point in points[1:]:
        pen.lineTo(point)
    pen.closePath()
    return path


def _bar(l, b, r, t):
    return _polygon((l, b), (l, t), (r, t), (r, b))


def _join(first, *rest):
    for other in rest:
        first = pathops.op(first, other, pathops.PathOp.UNION)
    return first


def _head(x, h, w, run=1):
    """Cut both ends normal to the stroke, keeping the diagonal weight."""
    norm = sqrt(1 + run*run)
    s, end = w / norm, x - h*run
    return _polygon((x, 0), (end, h), (end-s, h-s*run),
                    (x-w*norm, 0), (end-s, -h+s*run), (end, -h))


def _straight(length, height, width, both=False, double=False):
    x = length / 2
    # On ⇔ and ⟺ the shoulders must clear both rails without closing
    # the gap at the ends, even when the strokes become heavier in Bold.
    run = (0.72 if double else 0.90) if both else 1
    s = width * sqrt(1 + run*run) / 2
    head = _head(x, height / 2, width, run)
    if both:
        head = _join(head, head.transform(-1, 0, 0, 1))
    if not double:
        return _join(head, _bar(-x+s if both else -x, -width/2, x-s, width/2))
    # Terminate both shafts inside the diagonal strokes. Leave the centre
    # counter open all the way to the inner vertices of the two chevrons.
    lo, hi = 72, 72 + width
    rail = _polygon((-x+s+lo*run if both else -x, lo), (-x+s+hi*run if both else -x, hi),
                    (x-s-hi*run, hi), (x-s-lo*run, lo))
    return _join(head, rail, rail.transform(1, 0, 0, -1))


def _hook(width):
    """A return arrow with a half-circle of uniform weight."""
    outer = 336 + width/2
    inner = outer - width
    half = 564
    x, y = half - outer, 336
    k = 0.55228475
    path = pathops.Path()
    pen = path.getPen()
    pen.moveTo((-400, -width/2))
    pen.lineTo((x, y-outer))
    pen.curveTo((x+k*outer, y-outer), (x+outer, y-k*outer), (x+outer, y))
    pen.curveTo((x+outer, y+k*outer), (x+k*outer, y+outer), (x, y+outer))
    pen.lineTo((x-184, y+outer))
    pen.lineTo((x-184, y+inner))
    pen.lineTo((x, y+inner))
    pen.curveTo((x+k*inner, y+inner), (x+inner, y+k*inner), (x+inner, y))
    pen.curveTo((x+inner, y-k*inner), (x+k*inner, y-inner), (x, y-inner))
    pen.lineTo((-400, width/2))
    pen.closePath()
    return _join(path, _head(half, 370, width).transform(-1, 0, 0, 1))


def _down_turn(width, half_head):
    """The long descent and short return of ↲ and ↳ distinguish them from ↵."""
    return _join(_polygon((-502, 0), (-122, half_head), (-122, -half_head)),
                 _bar(-154, -width/2, 502, width/2), _bar(502-width, 0, 502, 1070))


def extra_arrows(bold: bool) -> dict[str, pathops.Path]:
    """Prompt and math arrows in the same stroke families as the Inter arrows."""
    out = {}
    w, rail = (194, 154) if bold else (140, 116)
    # Two detached dashes and a short shaft. Preserve the gaps even in Bold.
    dash_w = 166 if bold else 128
    for ch, opposite, x, h, gap in (("⇢", "⇠", 576, 406, 120), ("⇡", "⇣", 650, 466, 136)):
        dash = round((2*x - 2*gap - dash_w*sqrt(2)) / 3)
        pitch = dash + gap
        r = dash_w / 2
        shape = _join(_head(x, h, dash_w), _bar(-x, -r, -x+dash, r),
                      _bar(pitch-x, -r, pitch-x+dash, r), _bar(2*pitch-x, -r, x-r, r))
        if ch == "⇡":
            shape = shape.transform(0, 1, -1, 0)
        out[ch] = shape
        out[opposite] = shape.transform(-1, 0, 0, -1)

    out["⇑"] = _straight(1300, 1024, rail, double=True).transform(0, 1, -1, 0)
    out["⇓"] = out["⇑"].transform(1, 0, 0, -1)
    out["⇕"] = _straight(1440, 928, rail, both=True, double=True).transform(0, 1, -1, 0)
    out["↲"] = _down_turn(w, 350 if bold else 314)
    # Keep the facing vertical bars in ↤↦ separate at small terminal sizes.
    half = 512
    out["↦"] = _join(_straight(2*half, 850, w), _bar(-half, -441, -half+w, 441))
    out["↤"] = out["↦"].transform(-1, 0, 0, 1)
    # U+21C4 has the right-pointing arrow on top.
    upper = _straight(1136, 584, rail).transform(translateY=328)
    out["⇄"] = _join(upper, upper.transform(-1, 0, 0, -1))
    out["⇆"] = out["⇄"].transform(-1, 0, 0, 1)
    return out


def make_arrows(bold: bool, cmap: dict[int, str]) -> dict[str, BaseTransformRecord]:
    """Build related forms by reflection or rotation, never by stretching."""
    drawings = {}

    def put(ch, shape):
        l, b, r, t = shape.bounds
        path = shape.transform(translateX=HALF_CELL - (l+r)/2,
                               translateY=OPERATOR_CENTER_Y - (b+t)/2)
        drawings[cmap[ord(ch)]] = BaseTransformRecord(lambda x: x, path)

    def pair(ch, mirror, shape):
        put(ch, shape)
        put(mirror, shape.transform(-1, 0, 0, 1))

    w = 194 if bold else 140
    # Extend shafts without stretching their tips. Facing arrows share the
    # same axis, so even two long arrows need a gap between adjacent cells.
    single, both, long = 1112, 1136, 1160
    pair("→", "←", _straight(single, 890, w))
    put("↔", _straight(both, 690, 166 if bold else 128, both=True))
    pair("⟶", "⟵", _straight(long, 716, w-12))
    put("⟷", _straight(long, 594, 150 if bold else 116, both=True))
    for up, down, length in (("↑", "↓", 1256), ("↕", None, 1396)):
        shaft = _straight(length, 980 if down else 916, w, both=not down)
        put(up, shaft.transform(0, 1, -1, 0))
        if down:
            put(down, shaft.transform(0, -1, 1, 0))
    a = sqrt(0.5)
    diag = _straight(1360, 882, w).transform(a, a, -a, a)
    pair("↗", "↖", diag)
    pair("↘", "↙", diag.transform(1, 0, 0, -1))
    pair("↩", "↪", _hook(w-10))

    # Keep the two parallel strokes lighter than the single arrows.
    rail = 154 if bold else 116
    pair("⇒", "⇐", _straight(single, 1000, rail, double=True))
    put("⇔", _straight(both, 866, rail, both=True, double=True))
    pair("⟹", "⟸", _straight(long, 848, rail-8, double=True))
    put("⟺", _straight(long, 748, rail-14, both=True, double=True))

    # Filled heads for the bent and tab arrows, as in the source typeface.
    h = 350 if bold else 314
    x = 560
    point = _polygon((-x, 0), (380-x, h), (380-x, -h))
    bend = _join(point, _bar(340-x, -w/2, x, w/2), _bar(x-w, -876, x, 0))
    pair("↰", "↱", bend)
    put("↵", bend.transform(1, 0, 0, -1))
    put("↳", _down_turn(w, h).transform(-1, 0, 0, 1))
    down = point.transform(0, 1, -1, 0, x-h, x)
    put("↴", _join(down, _bar(x-h-w/2, 320, x-h+w/2, 1190),
                    _bar(-x, 1190-w, x-h, 1190)))
    tip = x-w-116
    tab = _join(_bar(x-w, -426, x, 426), _bar(-x, -w/2, tip-320, w/2),
                _polygon((tip, 0), (tip-370, h), (tip-370, -h)))
    pair("⇥", "⇤", tab)
    arrow = _straight(1100, 960, w).transform(0, -1, 1, 0, 0, 550+w+100)
    put("⤓", _join(arrow, _bar(-x, 0, x, w)))
    return drawings
