"""Hint the final, fixed-pitch text outlines without moving grid symbols."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unicodedata

import freetype as ft
from fontTools.pens.recordingPen import RecordingPen
from fontTools.ttLib import TTFont
from ttfautohint import ttfautohint

from metrics import CELL_HEIGHT, CELL_WIDTH, UPM, X_HEIGHT


_DOTTED = "ijіј"  # Latin and Cyrillic pairs
_MIN_PPEM, _MAX_PPEM = 8, 32


# Avoid snapping individual pieces of terminal graphics and code punctuation.
# Superscripts and fractions also have their own vertical positions within a cell.
def _text_glyphs(font: TTFont) -> set[str]:
    return {name for cp, name in font.getBestCmap().items()
            if unicodedata.category(chr(cp)) in {"Lu", "Ll", "Lt", "Nd"}}


def _dot_controls(font: TTFont) -> str:
    """Locate the actual TT point ranges after conversion and contour reversal."""
    bold = font["OS/2"].usWeightClass >= 700
    cmap = font.getBestCmap()
    controls = []
    for ch in "0" + _DOTTED:
        name = cmap[ord(ch)]
        glyph = font["glyf"][name]
        start = 0
        contours = []
        for end in glyph.endPtsOfContours:
            ys = [y for _, y in glyph.coordinates[start:end+1]]
            contours.append((max(ys) - min(ys), start, end))
            start = end + 1
        height, first, last = min(contours)
        assert 200 <= height <= 340, (name, height)
        points = f"{first}-{last}"
        if ch == "0":
            # Exclude the central dot from stem detection. Its outer bowl
            # still fits the same alignment zones as the other digits.
            controls.append(f"{name} nodir {points}")
            # Near an integer y the small dot splits across two dim rows.
            # Align its centre with the bowl's half-pixel at 11 and 14 ppem.
            controls.append(f"{name} touch {points} yshift 0.375 @ 11,14")
        elif bold:
            # Tweak the whole dot before interpolation, never its x position.
            sizes = "10,16" if ch in "ij" else "10-13"
            controls.append(f"{name} touch {points} yshift 0.25 @ {sizes}")
        else:
            # At these ppem sizes the auto-fitted dot nearly hits the flag.
            controls.append(f"{name} touch {points} yshift 0.875 @ 12-13,19-20")
    return "\n".join(controls) + "\n"


def hint_truetype(font: TTFont) -> None:
    """Install bytecode only. Keep the original glyphs, metrics and naming."""
    buf = BytesIO()
    font.save(buf)
    with TemporaryDirectory() as temp:
        controls = Path(temp) / "dots.txt"
        controls.write_text(_dot_controls(font), encoding="ascii")
        data = ttfautohint(
            in_buffer=buf.getvalue(), control_file=str(controls), no_info=True,
            hinting_range_min=_MIN_PPEM, hinting_range_max=_MAX_PPEM, hinting_limit=_MAX_PPEM,
            # Letterlike symbols such as ℓ and Å need Latin zones as well.
            # The generic fallback produces invalid references at some sizes.
            fallback_script="latn", increase_x_height=0,
        )
    hinted = TTFont(BytesIO(data))
    assert hinted.getGlyphOrder() == font.getGlyphOrder()
    for tag in ("cvt ", "prep", "fpgm", "maxp"):
        font[tag] = hinted[tag]
    for name in _text_glyphs(font):
        target, source = font["glyf"][name], hinted["glyf"][name]
        # Bytecode references individual points by number.
        assert (target.coordinates == source.coordinates and
                target.endPtsOfContours == source.endPtsOfContours), name
        target.program = source.program


def hint_cff(font: TTFont, output: Path) -> None:
    """Use the font's own alignment zones and stem widths for CFF Type 2."""
    with TemporaryDirectory() as temp:
        src, dst, names = (Path(temp) / s for s in ("input.otf", "hinted.otf", "glyphs.txt"))
        font.save(src)
        names.write_text(",".join(sorted(_text_glyphs(font))), encoding="ascii")
        subprocess.run([
            sys.executable, "-m", "afdko.otfautohint", "-p", "1", "--no-flex",
            "--ignore-fontinfo", "--glyphs-file", str(names), "-o", str(dst), "--", str(src),
        ], check=True)
        # Verify the serialized curves, including the original contour order.
        with TTFont(src) as before, TTFont(dst) as after:
            left, right = before.getGlyphSet(), after.getGlyphSet()
            assert before["hmtx"].metrics == after["hmtx"].metrics
            for name in before.getGlyphOrder():
                a, b = RecordingPen(), RecordingPen()
                left[name].draw(a)
                right[name].draw(b)
                assert a.value == b.value, (output, name, "outline changed during CFF hinting")
        output.write_bytes(dst.read_bytes())


def validate_hints(font: TTFont, path: Path) -> None:
    """Check actual instructions after TTF, WOFF2 and OTF serialization."""
    expected = _text_glyphs(font)
    if "glyf" in font:
        assert all(tag in font and font.getTableData(tag) for tag in ("cvt ", "prep", "fpgm")), path
        glyf = font["glyf"]
        actual = {n for n in font.getGlyphOrder()
                  if glyf[n].numberOfContours and glyf[n].program.getBytecode()}
    else:
        charstrings = font["CFF "].cff.topDictIndex[0].CharStrings
        operators = {"hstem", "vstem", "hstemhm", "vstemhm", "hintmask", "cntrmask"}
        actual = set()
        for n in font.getGlyphOrder():
            cs = charstrings[n]
            cs.decompile()
            if operators.intersection(cs.program):
                actual.add(n)
    assert actual == expected, (path, "unexpected hint coverage", sorted(actual ^ expected))


def _validate_cell_edges(face, path: Path, flags: int, size: int, width: int) -> None:
    """Rasterize at integer terminal origins, including the rounded advance."""
    def raster(ch):
        face.load_char(ch, flags | ft.FT_LOAD_RENDER)
        glyph = face.glyph
        bitmap = glyph.bitmap
        return glyph.bitmap_left, glyph.bitmap_top, bitmap.pitch, bitmap.rows, bitmap.buffer

    # A bit per baseline-relative row makes every ordered pair cheap
    # to check. Half coverage distinguishes ink from a faint AA fringe.
    edges = {}
    outside = {}
    arrows = "⟵⟶⟷⟸⟹⟺↔⇔⇄⇆"
    for code in (*range(33, 127), *map(ord, "‰¡¿“”‘’„‟—–☐☑☒↤↦" + arrows)):
        left, top, pitch, rows, pixels = raster(chr(code))
        def column(x):
            pos = x - left
            if not 0 <= pos < pitch:
                return 0
            return sum(1 << (size - top + row) for row in range(rows)
                       if pixels[row*pitch + pos] >= 128)
        edges[chr(code)] = column(0), column(width-1)
        outside[chr(code)] = column(-1), column(width)

    for first, (_, end) in edges.items():
        if not (end or outside[first][1]):
            continue
        for second, (start, _) in edges.items():
            if first in arrows or second in arrows:
                # Test arrows against normal code. Two projecting symbols
                # can deliberately occupy the same space at the join.
                if not (first.isascii() or second.isascii()):
                    continue
                shared = (end & outside[second][0]) | (outside[first][1] & start)
                assert not shared, (path, size, first + second, "overlapping ink")
            contact = end & start
            # Three rows form a visible bridge between adjacent stems.
            assert not (contact & (contact >> 1) & (contact >> 2)), (
                path, size, first + second, "adjacent strokes")
    for pair in ("mm", "wm", "ww", "MM", "mW", "pW", "@@",
                 "gi", "it", "ti", "in", "tt", "gt", "mt",
                 "ak", "ke", "aj", "ja", "er", "rr", "ro", "rw", "01", "10",
                 "md", "nd", "pd", "mU", "pU", "0%", "5%", "%%", "0‰", "2‰", "‰‰",
                 "m&", "M&", "@&", "n&", "p&", "&&", "m—", "—O", "——", "“T", "y”", "_¿"):
        assert not edges[pair[0]][1] & edges[pair[1]][0], (path, size, pair)
    for group in ("☐☑☒", "↤↦"):
        for first in group:
            for second in group:
                assert not edges[first][1] & edges[second][0], (path, size, first + second)

    # An open vector gap can disappear when the dot and the hook round to
    # the same pixel. At least one row near the gap must stay below half ink.
    for ch in "!?¡¿":
        _, top, pitch, rows, pixels = raster(ch)
        gap_y = 400 if ch in "!?" else X_HEIGHT - 400
        row = top - round(gap_y * size / UPM)
        assert 0 < row < rows, (path, size, ch)
        assert min(max(pixels[j*pitch:(j+1)*pitch]) for j in (row-1, row)) < 128, (
            path, size, ch, "dot contact")

    # Each double quotation mark needs two distinct groups of ink.
    for ch in "“”„‟":
        _, _, pitch, _, pixels = raster(ch)
        columns = [max(pixels[j::pitch]) >= 128 for j in range(pitch)]
        starts = sum(ink and (j == 0 or not columns[j-1]) for j, ink in enumerate(columns))
        assert starts == 2, (path, size, ch, "indistinct double quote")

    # A non-empty column can still leave a pale seam in a progress bar.
    left, top, pitch, rows, pixels = raster("█")
    assert left == 0 and pitch >= width
    edge = min(pixels[row*pitch + width-1] for row in range(1, rows-1))
    assert edge >= 250, (path, size, "block edge", edge)
    area = CELL_WIDTH * CELL_HEIGHT * (size / UPM) ** 2
    for i, ch in enumerate("░▒▓", 1):
        density = sum(raster(ch)[-1]) / (255 * area)
        assert abs(density - i/4) < 0.01, (path, size, ch, density)


def validate_rendered_hints(font: TTFont, path: Path, data: bytes) -> None:
    """Run the embedded instructions, including size-specific branches."""
    face = ft.Face(BytesIO(data))
    # Disable FreeType's own auto-hinter and report malformed instructions
    # instead of silently falling back to the unhinted outlines.
    flags = ft.FT_LOAD_NO_AUTOHINT | ft.FT_LOAD_PEDANTIC
    cmap = font.getBestCmap()
    dotted = {cmap[ord(ch)] for ch in _DOTTED}
    metrics = font["hmtx"].metrics
    glyphs = [(font.getGlyphID(n), n) for n in sorted(set(cmap.values()))]
    for ppem in range(_MIN_PPEM, _MAX_PPEM + 1):
        face.set_pixel_sizes(0, ppem)
        face.load_char(" ", flags)
        advance = face.glyph.advance.x
        if ppem >= 10:
            _validate_cell_edges(face, path, flags, ppem, advance // 64)
        for gid, name in glyphs:
            try:
                face.load_glyph(gid, flags)
            except ft.FT_Exception as exc:
                raise ValueError(f"{path.name} {name} at {ppem} ppem: {exc}") from exc
            expected = advance if metrics[name][0] else 0
            assert face.glyph.advance.x == expected, (path, name, ppem, "hinted advance")
            if name in dotted and ppem >= 10:
                outline = face.glyph.outline
                assert len(outline.contours) == 2, (path, name, ppem)
                split = outline.contours[0] + 1
                ys = [y for _, y in outline.points]
                lower, upper = sorted((ys[:split], ys[split:]), key=min)
                # FreeType uses 26.6 pixel coordinates. Keep half a pixel clear.
                assert min(upper) - max(lower) >= 32, (path, name, ppem, "dot too close")
