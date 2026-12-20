"""Core typographic metrics, style definitions, and stem-weight model for Inter Mono."""

from __future__ import annotations
from dataclasses import dataclass
import math
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import RecordingPen

UPM = 2048
CELL_WIDTH = 1232          # 16 * 77 = 0.6015625 em (exact integer 1/2, 1/4, 1/8 subdivisions)
HALF_CELL = CELL_WIDTH // 2  # 616
MIN_SIDE_BEARING = UPM // 64  # Ordinary ink, excluding joining terminal graphics.

CAP_HEIGHT = 1490
X_HEIGHT = 1118
# Close to IBM Plex Mono's 1.30 em row, with room below the baseline
# for consistent rounding at 13 and 16 px. Keep all leading inside the
# cell so that box drawing and Powerline span the entire row.
ASCENDER = 2041  # Preserve the space above stacked capital accents.
DESCENDER = -615
CELL_HEIGHT = ASCENDER - DESCENDER
BOX_MID_Y = (ASCENDER + DESCENDER) // 2
LINE_GAP = 0
# Like Plex Mono, use a common height (~0.898 em) for bars and brackets.
# Their optical axis sits slightly below the centre of the full cell.
OPERATOR_CENTER_Y = 704
DELIMITER_HALF_HEIGHT = 920
# A single device pixel at 16 pt @2x. Keep link decoration distinct from "_".
UNDERLINE_THICKNESS = UPM // 32
UNDERLINE_POSITION = -460

# Exact italic slant ratio in Inter v4.1: dx = 247 over capHeight = 1490 (-9.412 deg)
ITALIC_ANGLE = -9.4
ITALIC_SHEAR = 247.0 / 1490.0
ITALIC_PIVOT_Y = 560.0     # Uniform shear pivot (xHeight / 2) so all italic glyphs share parallel gaps


@dataclass(frozen=True)
class StyleSpec:
    family_name: str
    subfamily: str
    ps_name: str
    full_name: str
    base_weight: float
    is_bold: bool
    is_italic: bool
    source_ttf: str
    variable_ttf: str

    @property
    def shear(self) -> float:
        return ITALIC_SHEAR if self.is_italic else 0.0

    @property
    def italic_angle(self) -> float:
        return ITALIC_ANGLE if self.is_italic else 0.0

    @property
    def us_weight_class(self) -> int:
        return 700 if self.is_bold else 400

    @property
    def mac_style(self) -> int:
        val = 0
        if self.is_bold:
            val |= 0x01
        if self.is_italic:
            val |= 0x02
        return val

    @property
    def fs_selection(self) -> int:
        # Bit 7 (0x0080) = USE_TYPO_METRICS
        val = 0x0080
        if self.is_italic:
            val |= 0x0001  # ITALIC
        if self.is_bold:
            val |= 0x0020  # BOLD
        if not self.is_bold and not self.is_italic:
            val |= 0x0040  # REGULAR
        return val


STYLES: list[StyleSpec] = [
    StyleSpec(
        family_name="Inter Mono",
        subfamily="Regular",
        ps_name="InterMono-Regular",
        full_name="Inter Mono Regular",
        base_weight=400.0,
        is_bold=False,
        is_italic=False,
        source_ttf="vendor/extras/ttf/Inter-Regular.ttf",
        variable_ttf="vendor/InterVariable.ttf",
    ),
    StyleSpec(
        family_name="Inter Mono",
        subfamily="Italic",
        ps_name="InterMono-Italic",
        full_name="Inter Mono Italic",
        base_weight=400.0,
        is_bold=False,
        is_italic=True,
        source_ttf="vendor/extras/ttf/Inter-Italic.ttf",
        variable_ttf="vendor/InterVariable-Italic.ttf",
    ),
    StyleSpec(
        family_name="Inter Mono",
        subfamily="Bold",
        ps_name="InterMono-Bold",
        full_name="Inter Mono Bold",
        base_weight=700.0,
        is_bold=True,
        is_italic=False,
        source_ttf="vendor/extras/ttf/Inter-Bold.ttf",
        variable_ttf="vendor/InterVariable.ttf",
    ),
    StyleSpec(
        family_name="Inter Mono",
        subfamily="Bold Italic",
        ps_name="InterMono-BoldItalic",
        full_name="Inter Mono Bold Italic",
        base_weight=700.0,
        is_bold=True,
        is_italic=True,
        source_ttf="vendor/extras/ttf/Inter-BoldItalic.ttf",
        variable_ttf="vendor/InterVariable-Italic.ttf",
    ),
]


class StemWeightModel:
    """Calibrates continuous stem thickness S(wght) from InterVariable so horizontal
    scaling by `sx` selects the exact compensated `wght` that preserves vertical stems."""

    def __init__(self, vf: TTFont, shear: float = 0.0) -> None:
        self.vf = vf
        self.shear = shear
        self.samples: list[tuple[float, float]] = []
        for w in range(100, 901, 25):
            gs = vf.getGlyphSet(location={"wght": float(w), "opsz": 14.0})
            rp = RecordingPen()
            gs["I"].draw(rp)
            xs = [pt[0] - shear * pt[1] for _, pts in rp.value for pt in pts]
            stem = max(xs) - min(xs)
            self.samples.append((float(w), stem))

    def stem_at(self, wght: float) -> float:
        wght = max(100.0, min(900.0, wght))
        for i in range(len(self.samples) - 1):
            w0, s0 = self.samples[i]
            w1, s1 = self.samples[i + 1]
            if w0 <= wght <= w1:
                t = (wght - w0) / (w1 - w0) if w1 > w0 else 0.0
                return s0 + t * (s1 - s0)
        return self.samples[-1][1]

    def weight_for_stem(self, target_stem: float) -> float:
        if target_stem <= self.samples[0][1]:
            return 100.0
        if target_stem >= self.samples[-1][1]:
            return 900.0
        for i in range(len(self.samples) - 1):
            w0, s0 = self.samples[i]
            w1, s1 = self.samples[i + 1]
            if s0 <= target_stem <= s1:
                t = (target_stem - s0) / (s1 - s0) if s1 > s0 else 0.0
                return w0 + t * (w1 - w0)
        return 900.0

    def compensated_weight(self, base_weight: float, sx: float, density_exponent: float = 0.18) -> float:
        """Given horizontal scale factor `sx`:
        - If sx < 1 (condensing wide glyph), returns wc > base_weight so sx * S(wc) = S(w0) * sx^density_exponent.
        - If sx > 1 (expanding narrow glyph), returns wc < base_weight so sx * S(wc) = S(w0).
        """
        if abs(sx - 1.0) < 1e-3:
            return base_weight
        s0 = self.stem_at(base_weight)
        if sx < 1.0:
            # Subtle optical relief on multi-stem condensed glyphs prevents dark ink blobs
            desired_post_stem = s0 * (sx ** density_exponent)
        else:
            desired_post_stem = s0
        needed_pre_stem = desired_post_stem / sx
        return round(self.weight_for_stem(needed_pre_stem) * 2.0) / 2.0
