"""Single-cell arrow drawings. All lengths are in Inter Mono font units."""
from __future__ import annotations

from math import sqrt
import pathops

from engine import BaseTransformRecord
from metrics import CELL_WIDTH, HALF_CELL, OPERATOR_CENTER_Y

# The circular arrows and keyboard symbols use proportional Inter outlines.
ARROWS = "←↑→↓↔↕↖↗↘↙↩↪↰↱↳↴↵↺↻⇐⇒⇔⇞⇟⇤⇥⇧⇪⟵⟶⟷⟸⟹⟺⤓"

# Shaft length is the only difference between a short arrow and its
# long form. Reserve a little more space between two facing shoulders.
_LENGTHS = {"←→⇐⇒": 1120, "↔⇔⇄⇆": 1248, "⟵⟶⟸⟹": 1272, "⟷⟺": 1288}
_ARROW_LENGTH = {ch: n for group, n in _LENGTHS.items() for ch in group}
ARROW_MARGINS = {ch: ((CELL_WIDTH - n) // 2,) * 2 for ch, n in _ARROW_LENGTH.items()}
_HALF_HEAD = 504
_RUN = 0.8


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


def _head(x, w, h=_HALF_HEAD, run=_RUN):
    """Cut both ends normal to the stroke, keeping the diagonal weight."""
    norm = sqrt(1 + run*run)
    s, end = w / norm, x - h*run
    return _polygon((x, 0), (end, h), (end-s, h-s*run),
                    (x-w*norm, 0), (end-s, -h+s*run), (end, -h))


def _straight(length, width, *, both=False, rail=None, half_head=_HALF_HEAD, run=_RUN):
    x = length / 2
    s = width * sqrt(1 + run*run) / 2
    head = _head(x, width, half_head, run)
    if both:
        head = _join(head, head.transform(-1, 0, 0, 1))
    if rail is None:
        return _join(head, _bar(-x+s if both else -x, -width/2, x-s, width/2))
    # Terminate both shafts inside the diagonal strokes. Leave the centre
    # counter open all the way to the inner vertices of the two chevrons.
    lo, hi = 88, 88 + rail
    upper = _polygon((-x+s+lo*run if both else -x, lo), (-x+s+hi*run if both else -x, hi),
                     (x-s-hi*run, hi), (x-s-lo*run, lo))
    return _join(head, upper, upper.transform(1, 0, 0, -1))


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
    return _join(path, _head(half, width).transform(-1, 0, 0, 1))


def _down_turn(width, half_head):
    """The long descent and short return of ↲ and ↳ distinguish them from ↵."""
    return _join(_polygon((-502, 0), (-122, half_head), (-122, -half_head)),
                 _bar(-154, -width/2, 502, width/2), _bar(502-width, 0, 502, 1070))


def _strokes(bold):
    # A double shaft uses thinner rails but the same tip as a single shaft.
    return (176, 154) if bold else (140, 124)


def extra_arrows(bold: bool) -> dict[str, pathops.Path]:
    """Prompt and math arrows in the same stroke families as the Inter arrows."""
    out = {}
    w, rail = _strokes(bold)
    # Two detached dashes and a short shaft. Preserve the gaps even in Bold.
    dash_w = 166 if bold else 128
    for ch, opposite, x, gap in (("⇢", "⇠", 576, 120), ("⇡", "⇣", 720, 136)):
        dash = round((2*x - 2*gap - w*sqrt(1 + _RUN**2)) / 3)
        pitch = dash + gap
        r = dash_w / 2
        shape = _join(_head(x, w), _bar(-x, -r, -x+dash, r),
                      _bar(pitch-x, -r, pitch-x+dash, r), _bar(2*pitch-x, -r, x-r, r))
        if ch == "⇡":
            shape = shape.transform(0, 1, -1, 0)
        out[ch] = shape
        out[opposite] = shape.transform(-1, 0, 0, -1)

    out["⇑"] = _straight(1584, w, rail=rail).transform(0, 1, -1, 0)
    out["⇓"] = out["⇑"].transform(1, 0, 0, -1)
    out["⇕"] = _straight(1840, w, both=True, rail=rail).transform(0, 1, -1, 0)
    out["↲"] = _down_turn(194 if bold else w, 350 if bold else 314)
    # Keep the facing vertical bars in ↤↦ separate at small terminal sizes.
    half = 512
    out["↦"] = _join(_straight(2*half, w), _bar(-half, -441, -half+w, 441))
    out["↤"] = out["↦"].transform(-1, 0, 0, 1)
    # Stagger the opposing shoulders without shrinking either head.
    # U+21C4 has the right-pointing arrow on top.
    # Pull back only the flat tails beside ascenders in neighbouring cells.
    inset = 32
    upper = _straight(_ARROW_LENGTH["⇄"] - inset, w).transform(translateX=inset/2, translateY=408)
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

    w, rail = _strokes(bold)
    for left, right, both, rails in (("←", "→", "↔", None), ("⟵", "⟶", "⟷", None),
                                      ("⇐", "⇒", "⇔", rail), ("⟸", "⟹", "⟺", rail)):
        pair(right, left, _straight(_ARROW_LENGTH[right], w, rail=rails))
        put(both, _straight(_ARROW_LENGTH[both], w, both=True, rail=rails))
    up = _straight(1440, w).transform(0, 1, -1, 0)
    put("↑", up)
    put("↓", up.transform(1, 0, 0, -1))
    put("↕", _straight(1744, w, both=True).transform(0, 1, -1, 0))
    a = sqrt(0.5)
    # Keep the diagonal shoulders square to the pixel grid after rotation.
    # Preserve both the length and normal weight of the two arms.
    half = _HALF_HEAD * sqrt((1 + _RUN**2) / 2)
    diag = _straight(1440, w, half_head=half, run=1).transform(a, a, -a, a)
    pair("↗", "↖", diag)
    pair("↘", "↙", diag.transform(1, 0, 0, -1))
    pair("↩", "↪", _hook(w))

    # Filled heads for the bent and tab arrows, as in the source typeface.
    tip_weight = w
    w = 194 if bold else 140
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
                _polygon((tip, 0), (tip-380, h), (tip-380, -h)))
    pair("⇥", "⇤", tab)
    arrow = _straight(1100, tip_weight).transform(0, -1, 1, 0, 0, 550+w+100)
    put("⤓", _join(arrow, _bar(-x, 0, x, w)))
    return drawings
