"""Stem-preserving optical monospace contour engine for Inter Mono."""

from __future__ import annotations
from dataclasses import dataclass
import math
from typing import Callable
import unicodedata

import pathops
from fontTools.pens.recordingPen import DecomposingRecordingPen, RecordingPen
from fontTools.ttLib import TTFont

from metrics import (
    CELL_WIDTH,
    HALF_CELL,
    ITALIC_PIVOT_Y,
    MIN_SIDE_BEARING,
    StemWeightModel,
    StyleSpec,
)


@dataclass
class BaseTransformRecord:
    """Stores the exact unsheared horizontal coordinate mapping T(x') for a base glyph
    so diacritic marks and GPOS anchors stay locked to stems/attachment points."""
    fn: Callable[[float], float]
    path: pathops.Path

    def map_x(self, x_unsheared: float) -> float:
        return self.fn(x_unsheared)


def record_to_skia_path(
    rec: list[tuple[str, tuple]],
    point_map: Callable[[float, float], tuple[float, float]] | None = None,
) -> pathops.Path:
    sk = pathops.Path()
    pen = sk.getPen()
    for op, pts in rec:
        if point_map is not None and pts:
            mapped = tuple(point_map(p[0], p[1]) if p is not None else None for p in pts)
            getattr(pen, op)(*mapped)
        else:
            getattr(pen, op)(*pts)
    return sk


def draw_glyph_recording(gset, gname: str) -> list[tuple[str, tuple]]:
    rp = DecomposingRecordingPen(gset)
    gset[gname].draw(rp)
    return rp.value


def skia_bounds_unsheared(path: pathops.Path, shear: float = 0.0) -> tuple[float, float, float, float] | None:
    rp = RecordingPen()
    path.draw(rp)
    xs: list[float] = []
    ys: list[float] = []
    for _, pts in rp.value:
        for p in pts:
            if p is not None:
                xs.append(p[0] - shear * p[1])
                ys.append(p[1])
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def rec_bounds_unsheared(rec: list[tuple[str, tuple]], shear: float = 0.0) -> tuple[float, float, float, float] | None:
    xs: list[float] = []
    ys: list[float] = []
    for _, pts in rec:
        for p in pts:
            if p is not None:
                xs.append(p[0] - shear * p[1])
                ys.append(p[1])
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def compute_target_ink_width(ink_w: float, orig_adv: float, is_bold: bool) -> float:
    """Smooth monotonic optical width curve mapping original ink widths into CELL_WIDTH=1232.
    Preserves natural widths for <=1000-unit glyphs and smoothly compresses wide glyphs
    while maintaining width hierarchy (H < O < m < M < w < @ < W < enclosed)."""
    max_cap = 1108.0 if not is_bold else 1116.0
    threshold = 965.0 if not is_bold else 985.0
    if ink_w <= threshold and orig_adv <= 1285:
        return ink_w
    if ink_w <= threshold:
        # Wide sidebearings only; keep ink untouched
        return ink_w
    span = max_cap - threshold
    return threshold + span * math.tanh((ink_w - threshold) / 680.0)


class MonospaceEngine:
    """Transforms Inter glyphs into stem-weight-preserved Inter Mono contours."""

    def __init__(self, style: StyleSpec, static_tt: TTFont, var_tt: TTFont) -> None:
        self.style = style
        self.static_tt = static_tt
        self.var_tt = var_tt
        self.shear = style.shear
        self.stem_model = StemWeightModel(var_tt, shear=self.shear)
        self._gset_cache: dict[float, object] = {}
        self.gs_base = self.get_var_gset(style.base_weight)
        cmap = static_tt.getBestCmap()
        self.plain_letters = {
            name for cp, name in cmap.items()
            if unicodedata.category(chr(cp)) in {"Lu", "Ll", "Lt"}
            and len(unicodedata.normalize("NFD", chr(cp))) == 1
        }
        # Open sides need less white outside the ink. Keep related shapes
        # in different scripts on the same optical axis, even in Bold.
        self.optical_centers = {
            cmap[ord(ch)]: offset for letters, offset in (
                ("LĿ", 54 if style.is_bold else 64), ("Ł", 36),
                ("ΓГҐ", 46), ("F", 40), ("EΕЕ", 30),
                ("JЈ", -44), ("CСcс", 18), ("Ɛɛε", 22),
                ("3Зз", -24), ("¿", 10),
            ) for ch in letters
        }

    def get_var_gset(self, wght: float):
        key = round(wght * 2.0) / 2.0
        if key not in self._gset_cache:
            self._gset_cache[key] = self.var_tt.getGlyphSet(
                location={"wght": float(key), "opsz": 14.0}
            )
        return self._gset_cache[key]

    def target_center_unsheared(self) -> float:
        """Consistent unsheared center x' so sheared center at y = ITALIC_PIVOT_Y lands on 616."""
        return HALF_CELL - self.shear * ITALIC_PIVOT_Y

    def transform_general_glyph(
        self,
        gname: str,
        orig_adv: int,
        forced_target_width: float | None = None,
        forced_sx: float | None = None,
        x_bias: float = 0.0,
        y_shift: float = 0.0,
        y_scale: float = 1.0,
        y_anchor: float | None = None,
        extra_weight_boost: float = 0.0,
        density_exponent: float = 0.18,
    ) -> BaseTransformRecord:
        rec0 = draw_glyph_recording(self.gs_base, gname)
        b0 = rec_bounds_unsheared(rec0, self.shear)
        if b0 is None:
            return BaseTransformRecord(fn=lambda x: x, path=pathops.Path())

        xmin0, ymin0, xmax0, ymax0 = b0
        ink_w0 = xmax0 - xmin0
        cx0 = 0.5 * (xmin0 + xmax0)

        if forced_sx is not None:
            sx = forced_sx
        elif forced_target_width is not None and ink_w0 > 1.0:
            sx = forced_target_width / ink_w0
        elif ink_w0 > 1.0:
            tw = compute_target_ink_width(ink_w0, orig_adv, self.style.is_bold)
            sx = tw / ink_w0
        else:
            sx = 1.0

        # Restore some of Inter's sidebearing difference after condensing a
        # letter. Measure it at the same slant pivot as the finished glyph.
        cx_cell_u = self.target_center_unsheared() + x_bias
        if not x_bias and gname in self.optical_centers:
            cx_target_u = cx_cell_u + self.optical_centers[gname]
        elif not x_bias and gname in self.plain_letters and orig_adv:
            original = cx0 + self.shear * ITALIC_PIVOT_Y - orig_adv / 2
            bias = 0.75 * min(sx, 1) * original
            room = max(0, min(44, HALF_CELL - MIN_SIDE_BEARING - ink_w0 * sx / 2))
            cx_target_u = cx_cell_u + max(-room, min(room, round(bias)))
        elif abs(sx - 1.0) < 1e-3 and orig_adv > 0 and not self.style.is_italic and abs(x_bias) < 1e-3:
            # Preserve Rasmus Andersson's optical lsb/rsb balance by centering the advance box
            shift = 0.5 * (CELL_WIDTH - orig_adv)
            cand_xmin = xmin0 + shift
            cand_xmax = xmax0 + shift
            min_sb = 56.0
            if cand_xmin < min_sb:
                shift += min_sb - cand_xmin
            elif cand_xmax > CELL_WIDTH - min_sb:
                shift -= cand_xmax - (CELL_WIDTH - min_sb)
            cx_target_u = cx0 + shift
        else:
            cx_target_u = cx_cell_u

        # Solve compensated variable-font weight for stem preservation
        wc = self.stem_model.compensated_weight(
            self.style.base_weight + extra_weight_boost,
            sx / max(0.5, y_scale if y_scale > 1.0 else 1.0),
            density_exponent=density_exponent,
        )
        wc = max(100.0, min(900.0, wc))

        if abs(wc - self.style.base_weight) < 1.0 and abs(sx - 1.0) < 1e-3 and abs(y_scale - 1.0) < 1e-3 and abs(y_shift) < 1e-3:
            dx = cx_target_u - cx0
            sk = record_to_skia_path(rec0, lambda x, y: (x + dx, y))
            clean = pathops.simplify(sk, fix_winding=True)
            return BaseTransformRecord(fn=lambda x, _dx=dx: x + _dx, path=clean)

        gsc = self.get_var_gset(wc)
        recc = draw_glyph_recording(gsc, gname)

        # Verify topology match (always true in gvar, fallback safely if ever different)
        if len(recc) != len(rec0):
            recc = rec0

        bc = rec_bounds_unsheared(recc, self.shear)
        assert bc is not None
        xminc, _, xmaxc, _ = bc
        ink_wc = xmaxc - xminc
        cxc = 0.5 * (xminc + xmaxc)

        # Recompute exact sx relative to compensated contour width so post-scale width hits target
        target_post_w = ink_w0 * sx
        sxc = (target_post_w / ink_wc) if ink_wc > 1.0 else sx

        # Vertical crotch harmony factor for diagonal joins (M, W, w, V, X, %)
        if sx < 1.0:
            beta_y = min(0.52, 0.72 * (1.0 - sx))
        else:
            beta_y = 0.0

        ya = (0.5 * (ymin0 + ymax0)) if y_anchor is None else y_anchor
        k = self.shear

        sk = pathops.Path()
        pen = sk.getPen()
        for (op0, pts0), (_, ptsc) in zip(rec0, recc):
            if not pts0:
                getattr(pen, op0)()
                continue
            mapped = []
            for (x0, y0), (xc, yc) in zip(pts0, ptsc):
                xu_c = xc - k * yc
                ny_raw = y0 + beta_y * (yc - y0)
                ny = (ny_raw - ya) * y_scale + ya + y_shift
                nx_u = (xu_c - cxc) * sxc + cx_target_u
                nx = nx_u + k * ny
                mapped.append((nx, ny))
            getattr(pen, op0)(*mapped)

        clean = pathops.simplify(sk, fix_winding=True)

        def _map_fn(x_u: float, _cx0=cx0, _sx=sx, _cxt=cx_target_u) -> float:
            return (x_u - _cx0) * _sx + _cxt

        return BaseTransformRecord(fn=_map_fn, path=clean)
