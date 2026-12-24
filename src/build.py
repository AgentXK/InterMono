"""Full compiler and validator for the Inter Mono 4-style typeface family
(Regular, Italic, Bold, Bold Italic) across TTF, OTF (CFF), and WOFF2 formats."""

from __future__ import annotations
import argparse
import copy
from io import BytesIO
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unicodedata
from zipfile import ZIP_DEFLATED, ZipFile

import pathops
from PIL import Image, ImageDraw, ImageFont
from fontTools.cffLib import (
    CFFFontSet,
    CharStrings,
    Index,
    PrivateDict,
    TopDict,
    TopDictIndex,
)
from fontTools.otlLib.maxContextCalc import maxCtxFont
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.basePen import NullPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.reverseContourPen import ReverseContourPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable

from arrows import ARROWS
from box_drawing import (POWERLINE_CPS, SEPARATOR_EXTENTS, SEPARATOR_WIDTH, SOLID_EDGE,
                         box_overhang, generate_box_and_block_glyphs, generate_powerline_glyphs,
                         parse_box_drawing_arms)
from coding_glyphs import (
    DIGITS,
    FRACTIONS,
    FRACTION_RUN,
    SCRIPT_ROLES,
    UNIT_FRACTIONS,
    add_capital_j_bar,
    build_coding_capital_I,
    build_coding_capital_M,
    build_coding_i_and_dotlessi,
    build_coding_j_and_dotlessj,
    build_coding_l,
    build_coding_one,
    build_coding_r,
    build_coding_w,
    build_won,
    build_crossbar_letter,
    build_dejavu_inter_at,
    build_dotted_zero,
    build_enlarged_punctuation_and_operators,
    build_hooked_F,
    build_small_forms,
    match_dotted_forms,
)
from engine import (
    BaseTransformRecord,
    MonospaceEngine,
    draw_glyph_recording,
    rec_bounds_unsheared,
    record_to_skia_path,
    skia_bounds_unsheared,
)
from hinting import hint_cff, hint_truetype, validate_hints, validate_rendered_hints
from optics import (AXIS_SYMBOLS, CAP_TONES, CIRCLED_OPERATORS, ENCLOSING_MARKS, OGONEK_INSET, SYMBOL_MARGINS,
                    accepts_mark, balance_letter_spacing, build_compact_signs, center_symbols, fit_extreme_marks,
                    fit_high_accents, fit_italic, fit_side_accents, make_combining_marks,
                    make_symbols, match_accented_bases, remove_collapsed_contours, repair_mark_anchors)
from repertoire import (ADDITIONS, BRAILLE, EXTRA_ARROWS, MATH_SIGNS, REPERTOIRE, RESTORED,
                        SCRIPT_LETTERS, STATUS_SIGNS, restrict_repertoire, validate_repertoire)
from technical import additional_glyphs, pointers
from metrics import (
    ASCENDER,
    CAP_HEIGHT,
    CELL_HEIGHT,
    CELL_WIDTH,
    DELIMITER_HALF_HEIGHT,
    DESCENDER,
    HALF_CELL,
    ITALIC_PIVOT_Y,
    LINE_GAP,
    MIN_SIDE_BEARING,
    OPERATOR_CENTER_Y,
    STYLES,
    UNDERLINE_POSITION,
    UNDERLINE_THICKNESS,
    UPM,
    X_HEIGHT,
    StyleSpec,
)

VERSION = "1.231"
RELEASE_VERSION = "1.2.31"
VERSION_STR = f"Version {VERSION}; Inter Mono v{RELEASE_VERSION} (based on Inter v4.1)"
OFL_COPYRIGHT = (
    "Copyright (c) 2016-2024 The Inter Project Authors (https://github.com/rsms/inter). "
    "Inter Mono monospace adaptation licensed under the SIL Open Font License, Version 1.1."
)

# Exact set of ASCII & non-ASCII symbols kept UPRIGHT in Italic / Bold Italic,
# modeled directly on DejaVu Sans Mono Oblique:
UPRIGHT_ASCII_CPS: set[int] = {
    ord('"'),
    ord("%"),
    ord("'"),
    ord("*"),
    ord("+"),
    ord("<"),
    ord("="),
    ord(">"),
    ord("^"),
    ord("_"),
    ord("|"),
    ord("~"),
}

UPRIGHT_SINGLE_CPS: set[int] = UPRIGHT_ASCII_CPS | {
    0x00A4,  # ¤ currency
    0x00A6,  # ¦ brokenbar
    0x00A9,  # © copyright
    0x00AC,  # ¬ logicalnot
    0x00AE,  # ® registered
    0x00B0,  # ° degree
    0x00B1,  # ± plusminus
    0x00D7,  # × multiply
    0x00F7,  # ÷ divide
    0x2016,  # ‖
    0x2017,  # ‗
    0x2022,  # • bullet
    0x2023,  # ‣
    0x2030,  # ‰ perthousand
    0x203B,  # ※
    0x203E,  # ‾ overline
    0x203F,  # ‿
    0x207A,  # ⁺
    0x207B,  # ⁻
    0x207C,  # ⁼
    0x208A,  # ₊
    0x208B,  # ₋
    0x208C,  # ₌
    0x2103,  # ℃
    0x2109,  # ℉
    0x2117,  # ℗
    0x2122,  # ™ trademark
    0x212E,  # ℮ estimated
}


def is_upright_symbol_codepoint(cp: int) -> bool:
    """Returns True if `cp` should remain upright (unslanted) in Italic / Bold Italic,
    following DejaVu Sans Mono Oblique conventions."""
    if cp in UPRIGHT_SINGLE_CPS or cp in ADDITIONS:
        return True
    # Arrows, Math Operators, Misc Technical, Control Pictures, OCR,
    # Enclosed Alphanumerics, Box Drawing, Block Elements, Geometric Shapes,
    # Misc Symbols, Dingbats, Supplemental Arrows & Math:
    if 0x2190 <= cp <= 0x2BFF:
        return True
    return False


def is_upright_glyph_name(gname: str, glyph_to_cps: dict[str, set[int]]) -> bool:
    if gname in ENCLOSING_MARKS or gname in {"copyright", "registered"}:
        return True
    cps = glyph_to_cps.get(gname, set())
    if cps and all(is_upright_symbol_codepoint(cp) for cp in cps):
        return True
    if gname.endswith((".circled", ".squared")) or gname.startswith("dngb_"):
        return True
    if gname in (
        "asterisk.tf",
        "asterisk.case",
        "asterisk.case.tf",
        "circleplus",
        "circlemultiply",
    ):
        return True
    return False


def _outer_clockwise(path: pathops.Path) -> bool:
    """Reflection flips all contours, including the holes in a double arrow."""
    return bool(len(path)) and max(path.contours, key=lambda part: part.area).clockwise


def skia_to_ttglyph(path: pathops.Path):
    tt_pen = TTGlyphPen(None)
    if len(path) == 0:
        return tt_pen.glyph()
    # Set the direction after converting curves to keep mirrored control
    # points identical even at half-unit rounding boundaries.
    q_pen = Cu2QuPen(tt_pen, max_err=0.5, reverse_direction=not _outer_clockwise(path))
    path.draw(q_pen)
    return tt_pen.glyph()


def _build_notdef_path(is_bold: bool) -> pathops.Path:
    stroke = 180.0 if is_bold else 128.0
    x0, x1 = 196.0, float(CELL_WIDTH) - 196.0
    y0, y1 = 0.0, float(CAP_HEIGHT)
    outer = pathops.Path()
    p = outer.getPen()
    p.moveTo((x0, y0))
    p.lineTo((x1, y0))
    p.lineTo((x1, y1))
    p.lineTo((x0, y1))
    p.closePath()

    inner = pathops.Path()
    p2 = inner.getPen()
    p2.moveTo((x0 + stroke, y0 + stroke))
    p2.lineTo((x1 - stroke, y0 + stroke))
    p2.lineTo((x1 - stroke, y1 - stroke))
    p2.lineTo((x0 + stroke, y1 - stroke))
    p2.closePath()
    return pathops.simplify(pathops.op(outer, inner, pathops.PathOp.DIFFERENCE), fix_winding=True)


def _set_name_table(tt: TTFont, style: StyleSpec) -> None:
    name_tbl = newTable("name")
    name_tbl.names = []

    is_ribbi_regular = style.subfamily == "Regular"
    full_name = style.family_name if is_ribbi_regular else f"{style.family_name} {style.subfamily}"
    unique_id = f"{VERSION};AGY;{style.ps_name}"

    entries = {
        0: OFL_COPYRIGHT,
        1: style.family_name,
        2: style.subfamily,
        3: unique_id,
        4: full_name,
        5: VERSION_STR,
        6: style.ps_name,
        11: "https://github.com/AgentXK/InterMono",
        13: "This Font Software is licensed under the SIL Open Font License, Version 1.1.",
        14: "https://openfontlicense.org",
        16: style.family_name,
        17: style.subfamily,
    }
    for nid, text in entries.items():
        name_tbl.setName(text, nid, 3, 1, 0x0409)
        name_tbl.setName(text, nid, 1, 0, 0)

    tt["name"] = name_tbl


def _sanitize_and_update_gpos(
    tt: TTFont,
    records: dict[str, BaseTransformRecord],
    shear: float,
) -> None:
    if "GPOS" not in tt:
        return
    gpos = tt["GPOS"].table
    drop_tags = {"kern", "cpsp"}

    old_to_new: dict[int, int] = {}
    new_records = []
    kept_lookup_ids: set[int] = set()
    for old_idx, rec in enumerate(gpos.FeatureList.FeatureRecord):
        if rec.FeatureTag in drop_tags:
            continue
        old_to_new[old_idx] = len(new_records)
        new_records.append(rec)
        kept_lookup_ids.update(rec.Feature.LookupListIndex)

    gpos.FeatureList.FeatureRecord = new_records
    gpos.FeatureList.FeatureCount = len(new_records)

    def _remap_langsys(ls) -> None:
        if ls is None:
            return
        if ls.ReqFeatureIndex != 0xFFFF:
            ls.ReqFeatureIndex = old_to_new.get(ls.ReqFeatureIndex, 0xFFFF)
        ls.FeatureIndex = [old_to_new[i] for i in ls.FeatureIndex if i in old_to_new]
        ls.FeatureCount = len(ls.FeatureIndex)

    for srec in gpos.ScriptList.ScriptRecord:
        _remap_langsys(srec.Script.DefaultLangSys)
        for lrec in srec.Script.LangSysRecord:
            _remap_langsys(lrec.LangSys)

    for l_idx in sorted(kept_lookup_ids):
        lk = gpos.LookupList.Lookup[l_idx]
        if lk.LookupType == 4:
            for st in lk.SubTable:
                base_glyphs = st.BaseCoverage.glyphs
                for b_idx, bg in enumerate(base_glyphs):
                    if bg not in records:
                        continue
                    t_rec = records[bg]
                    brec = st.BaseArray.BaseRecord[b_idx]
                    for anchor in brec.BaseAnchor:
                        if anchor is not None:
                            ax, ay = anchor.XCoordinate, anchor.YCoordinate
                            ax_u = ax - shear * ay
                            nx_u = t_rec.map_x(ax_u)
                            anchor.XCoordinate = int(round(nx_u + shear * ay))


def _export_otf_from_paths(
    ttf_font: TTFont,
    style: StyleSpec,
    skia_paths: dict[str, pathops.Path],
    out_otf_path: Path,
) -> None:
    otf = TTFont(sfntVersion="OTTO")
    glyph_order = list(ttf_font.getGlyphOrder())
    otf.setGlyphOrder(glyph_order)

    for tag in ("head", "hhea", "hmtx", "OS/2", "cmap", "name", "post", "GDEF", "GPOS"):
        if tag in ttf_font:
            otf[tag] = copy.deepcopy(ttf_font[tag])

    maxp = newTable("maxp")
    maxp.tableVersion = 0x00005000
    maxp.numGlyphs = len(glyph_order)
    otf["maxp"] = maxp

    otf["post"].formatType = 3.0
    otf["post"].isFixedPitch = 1
    otf["head"].macStyle = style.mac_style

    cff_table = newTable("CFF ")
    cff = CFFFontSet()
    cff.major = 1
    cff.minor = 0
    cff.fontNames = [style.ps_name]
    cff.topDictIndex = TopDictIndex()

    top_dict = TopDict()
    top_dict.FontMatrix = [1 / UPM, 0, 0, 1 / UPM, 0, 0]
    top_dict.version = VERSION
    top_dict.Notice = OFL_COPYRIGHT
    top_dict.FullName = otf["name"].getDebugName(4)
    top_dict.FamilyName = style.family_name
    top_dict.Weight = "Bold" if style.is_bold else "Regular"
    top_dict.isFixedPitch = 1
    top_dict.ItalicAngle = style.italic_angle
    top_dict.UnderlinePosition = otf["post"].underlinePosition
    top_dict.UnderlineThickness = otf["post"].underlineThickness
    top_dict.FontBBox = [
        ttf_font["head"].xMin,
        ttf_font["head"].yMin,
        ttf_font["head"].xMax,
        ttf_font["head"].yMax,
    ]
    top_dict.charset = glyph_order

    private = PrivateDict()
    private.rawDict["defaultWidthX"] = CELL_WIDTH
    private.rawDict["nominalWidthX"] = CELL_WIDTH
    private.rawDict["BlueValues"] = [-20, 0, X_HEIGHT, X_HEIGHT + 20, CAP_HEIGHT, CAP_HEIGHT + 20]
    if style.is_bold:
        private.rawDict["StdHW"] = 246
        private.rawDict["StdVW"] = 300
    else:
        private.rawDict["StdHW"] = 168
        private.rawDict["StdVW"] = 185

    top_dict.Private = private
    global_subrs = Index()
    cff.GlobalSubrs = global_subrs

    charstrings = CharStrings(
        file=None,
        charset=glyph_order,
        globalSubrs=global_subrs,
        private=private,
        fdSelect=None,
        fdArray=None,
    )

    hmtx = ttf_font["hmtx"].metrics
    for gname in glyph_order:
        adv = hmtx[gname][0]
        # Type 2 encodes a delta from nominalWidthX, or omits the default width.
        width_delta = None if adv == CELL_WIDTH else adv - CELL_WIDTH
        t2pen = T2CharStringPen(width=width_delta, glyphSet=None)
        path = skia_paths[gname]
        path.draw(ReverseContourPen(t2pen) if _outer_clockwise(path) else t2pen)
        cs = t2pen.getCharString(private=private, globalSubrs=global_subrs)
        charstrings[gname] = cs

    top_dict.CharStrings = charstrings
    # TrueType includes off-curve controls in xMin. CFF sidebearings
    # follow the actual extrema of the serialized cubic outlines.
    for name, (advance, _) in hmtx.items():
        bounds = charstrings[name].calcBounds(charstrings)
        otf["hmtx"][name] = (advance, math.floor(bounds[0]) if bounds else 0)
    cff.topDictIndex.append(top_dict)
    cff_table.cff = cff
    otf["CFF "] = cff_table

    out_otf_path.parent.mkdir(parents=True, exist_ok=True)
    hint_cff(otf, out_otf_path)


def compile_style(
    root_dir: Path,
    style: StyleSpec,
    upright_partner_paths: dict[str, pathops.Path] | None = None,
) -> tuple[dict[str, Path], dict[str, pathops.Path]]:
    t0 = time.time()
    static_tt = TTFont(str(root_dir / style.source_ttf))
    var_tt = TTFont(str(root_dir / style.variable_ttf))
    engine = MonospaceEngine(style, static_tt, var_tt)

    orig_glyf = static_tt["glyf"]
    orig_hmtx = dict(static_tt["hmtx"].metrics)
    glyph_order = list(static_tt.getGlyphOrder())

    cmap = static_tt.getBestCmap() or {}
    glyph_to_cps: dict[str, set[int]] = {}
    for cp, gn in cmap.items():
        # Discarded private aliases must not override the style of a
        # retained mathematical sign (e.g. U+EE01 also points to U+2236).
        if cp in REPERTOIRE:
            glyph_to_cps.setdefault(gn, set()).add(cp)

    gdef_marks: set[str] = set()
    if "GDEF" in static_tt and static_tt["GDEF"].table.GlyphClassDef is not None:
        gdef_marks = {
            g for g, cls in static_tt["GDEF"].table.GlyphClassDef.classDefs.items() if cls == 3
        }

    zero_width_glyphs: set[str] = set()
    for g in glyph_order:
        w0 = orig_hmtx[g][0]
        if w0 == 0 or g in gdef_marks or g in (".null", "uni0000", "uni200B", "uni200C", "uni200D", "uniFEFF"):
            zero_width_glyphs.add(g)

    records: dict[str, BaseTransformRecord] = {}
    skia_paths: dict[str, pathops.Path] = {}

    # 0. Clean `.notdef`
    notdef_p = _build_notdef_path(style.is_bold)
    records[".notdef"] = BaseTransformRecord(fn=lambda x: x, path=notdef_p)
    skia_paths[".notdef"] = notdef_p

    # 1. Custom High-Disambiguation & Redesigned Glyphs
    records["zero"] = build_dotted_zero(engine, orig_hmtx["zero"][0])
    records["one"] = build_coding_one(engine)
    records["I"] = build_coding_capital_I(engine)
    records[cmap[ord("Ƒ")]] = build_hooked_F(engine)
    # Keep both bowls of the Latin open e clear, using its own Inter
    # drawing and anchors independently of the Greek epsilon.
    open_e = cmap[ord("ɛ")]
    records[open_e] = engine.transform_general_glyph(
        open_e, orig_hmtx[open_e][0], forced_target_width=1000 if style.is_bold else 916,
    )

    # Wider `i`, `l`, `j`
    i_recs = build_coding_i_and_dotlessi(engine)
    records["i"] = i_recs["i"]
    if "dotlessi" in orig_hmtx:
        records["dotlessi"] = i_recs["dotlessi"]
    records.update(build_coding_l(engine))

    j_recs = build_coding_j_and_dotlessj(engine)
    records["j"] = j_recs["j"]
    records[cmap[0x0237]] = j_recs["dotlessj"]

    for name in ("W", "w"):
        records[name] = build_coding_w(engine, name)
    records["r"] = build_coding_r(engine)
    for name in ("f", "t"):
        if name in orig_hmtx:
            records[name] = build_crossbar_letter(engine, name)

    # Inter builds Greek Mu and Cyrillic Em from the same Latin capital.
    M_rec = build_coding_capital_M(engine)
    for ch in "MΜМ":
        records[cmap[ord(ch)]] = M_rec

    # DejaVu-inspired 3-wall Inter-style `@` (`at`)
    at_rec = build_dejavu_inter_at(engine, y_offset=0.0)
    records["at"] = at_rec

    # Enlarged punctuation & operators
    punct_recs = build_enlarged_punctuation_and_operators(engine, orig_hmtx)
    assert records.keys().isdisjoint(punct_recs), "Punctuation must not override custom letters"
    records.update(punct_recs)
    # Keep the stem and the preceding shoulder separate on the 6/7 px
    # grids. Bias the upright m slightly toward its more open right side.
    records["m"] = engine.transform_general_glyph(
        "m", orig_hmtx["m"][0], forced_target_width=1052 if style.is_bold else 1048,
        x_bias=0 if style.is_italic else 18,
        density_exponent=0.45 if style.is_bold else 0.33,
        extra_weight_boost=-60 if style.is_bold else 0,
    )
    if style.is_bold and not style.is_italic:
        # Long parallel stems need just over half a pixel on both sides at
        # 10 ppem. Preserve the same capitals in Greek and Cyrillic.
        for ch in "HΗНNΝU":
            name = cmap[ord(ch)]
            records[name] = engine.transform_general_glyph(
                name, orig_hmtx[name][0], forced_target_width=1016,
            )
    # Preserve cap and x-height. Give tightly packed letters a little more
    # room horizontally and reduce excess weight inside the counters.
    for ch in "ÆæŒœЉЊШЩЖЮЫљњмшщжюыϖωΦФ":
        name = cmap[ord(ch)]
        width = 1124 if style.is_bold else 1116
        if ch in "Жж" and not style.is_italic:
            width = 1144
        records[name] = engine.transform_general_glyph(
            name, orig_hmtx[name][0], forced_target_width=width,
            # Allow more space between adjacent stems at the x-height.
            extra_weight_boost=({"м": -125, "ш": -60, "щ": -80}.get(ch, 0)
                                if style.is_bold else 0),
            density_exponent=0.40 if style.is_bold else 0.31,
        )
    # Open up tight counters and long diagonals without globally widening
    # text. Compensate the stem weight in Inter's variable source first.
    for ch, target in (("&", 1072), ("√", 1112), ("¥", 1056), ("ϕ", 1084), ("ф", 1084)):
        name = cmap[ord(ch)]
        # Leave space for the top-right diagonal in runs such as ¥¥¥.
        width = target + (12 if style.is_bold else 0)
        if style.is_italic and ch == "¥":
            width = 1020
        records[name] = engine.transform_general_glyph(
            name, orig_hmtx[name][0], forced_target_width=width,
            x_bias=({"&": 28, "¥": -92} if style.is_italic else {"&": 10}).get(ch, 0),
            extra_weight_boost=(-56 if style.is_bold else -8) if ch == "&" else 0,
        )
    records[cmap[0x20A9]] = build_won(engine)
    for ch in "₱₽₪€₹₮₺":
        name = cmap[ord(ch)]
        # The shekel sign packs four parallel strokes into one cell.
        width, grade = (1098, -32) if style.is_bold else (1078, 0)
        if ch == "₪":
            width, grade = (1152, -205) if style.is_bold else (1124, -40)
        records[name] = engine.transform_general_glyph(
            name, orig_hmtx[name][0], forced_target_width=width, extra_weight_boost=grade,
        )
    records.update(make_symbols(engine, cmap))

    # 1h. If Italic / Bold Italic, inherit upright symbols directly from Regular / Bold
    # (matching DejaVu Sans Mono Oblique rules: " % ' * + < = > ^ _ | ~, math, arrows, technical, geometric, etc.)
    upright_inherited_count = 0
    if style.is_italic and upright_partner_paths is not None:
        for gname in glyph_order:
            if gname in zero_width_glyphs:
                continue
            if is_upright_glyph_name(gname, glyph_to_cps) and gname in upright_partner_paths:
                up_path = upright_partner_paths[gname]
                records[gname] = BaseTransformRecord(fn=lambda x: x, path=up_path)
                upright_inherited_count += 1

    # 2. Pass 2 — Simple non-composite spacing glyphs
    for gname in glyph_order:
        if gname in zero_width_glyphs or gname in records:
            continue
        gg = orig_glyf[gname]
        if gg.isComposite():
            continue
        if gg.numberOfContours == 0:
            records[gname] = BaseTransformRecord(fn=lambda x: x, path=pathops.Path())
            continue
        records[gname] = engine.transform_general_glyph(gname, orig_hmtx[gname][0])

    if style.is_italic:
        for cp in range(0x21, 0x7F):
            n = cmap[cp]
            if n in records and not is_upright_glyph_name(n, glyph_to_cps):
                # The left curves of U/d meet a preceding arch at mid-height.
                pad = 56 if n in ("U", "d") else MIN_SIDE_BEARING
                records[n] = fit_italic(records[n], style.shear, left_pad=pad)

        name = cmap[0x0237]
        records[name] = fit_italic(records[name], style.shear)

    # Accents and other scripts reuse the fitted stems and their anchors.
    balance_letter_spacing(engine, records, cmap)

    # 3. Pass 3 — Two-Tier Composite Resolution
    k = style.shear
    min_u_allow = 38.0 - k * ITALIC_PIVOT_Y
    max_u_allow = (CELL_WIDTH - 38.0) - k * ITALIC_PIVOT_Y
    detached_accents = {"hcircumflex", "Jcircumflex", "jcircumflex", "tcaron"}

    for gname in glyph_order:
        if gname in zero_width_glyphs or gname in records:
            continue
        gg = orig_glyf[gname]
        assert gg.isComposite()
        comps = gg.components
        c0 = comps[0]

        used_tier_a = False
        # Inter offsets the L in bold Ŀ by four units. Keep the fitted L
        # and measure the middle dot relative to its original base.
        if (c0.glyphName in records and (c0.x == 0 or gname == "Ldot") and c0.y == 0 and len(comps) >= 2
                and all(c.glyphName != c0.glyphName for c in comps[1:])):
            base_rec = records[c0.glyphName]
            acc_path = pathops.Path()
            bpen = acc_path.getPen()
            base_rec.path.draw(bpen)

            for cm in comps[1:]:
                m_raw = draw_glyph_recording(engine.gs_base, cm.glyphName)
                if not m_raw:
                    continue
                placed_rec = [
                    (op, tuple((p[0] + cm.x - c0.x, p[1] + cm.y) if p is not None else None for p in pts))
                    for op, pts in m_raw
                ]
                mb = rec_bounds_unsheared(placed_rec, k)
                if mb is None:
                    continue
                mx_orig_u = 0.5 * (mb[0] + mb[2])
                mx_new_u = base_rec.map_x(mx_orig_u)
                dx_mark = mx_new_u - mx_orig_u
                m_skia = record_to_skia_path(placed_rec, lambda x, y, _d=dx_mark: (x + _d, y))
                if k and gname == "iogonek" and cm.glyphName == "uni0328":
                    # Match the anchor of the decomposed form on the new foot.
                    tip = max(x for x, y in m_skia.points if y == 0)
                    m_skia = m_skia.transform(translateX=base_rec.path.bounds[2] - OGONEK_INSET - tip)
                if gname in detached_accents:
                    # Keep the stem and shoulder unchanged. Bring just the
                    # detached mark in from the edge of the final slanted cell.
                    l, _, r, _ = m_skia.bounds
                    shift = max(MIN_SIDE_BEARING - l, min(0, CELL_WIDTH - MIN_SIDE_BEARING - r))
                    m_skia = m_skia.transform(translateX=shift)
                acc_path = pathops.op(acc_path, m_skia, pathops.PathOp.UNION)

            cand_clean = pathops.simplify(acc_path, fix_winding=True)
            cb = skia_bounds_unsheared(cand_clean, k)
            if cb is not None and (gname in detached_accents
                                   or c0.glyphName in ("W", "w", "AE", "ae", "uni0416", "uni0436", "omega")
                                   or (cb[0] >= min_u_allow and cb[2] <= max_u_allow)):
                records[gname] = BaseTransformRecord(fn=base_rec.fn, path=cand_clean)
                used_tier_a = True

        if not used_tier_a:
            records[gname] = engine.transform_general_glyph(gname, orig_hmtx[gname][0])

    match_dotted_forms(records)
    match_accented_bases(records)
    fit_side_accents(engine, records, cmap)
    build_small_forms(engine, records, cmap)
    build_compact_signs(engine, records, cmap)
    center_symbols(records, cmap)
    # Apply the bar after resolving composites so even wide accents keep it.
    for name in ("J", "Jcircumflex", "uni0248", "uni037F", "uni0408"):
        if name in records:
            records[name] = add_capital_j_bar(records[name], engine)
    optical_symbols = {cmap[ord(ch)] for ch in SYMBOL_MARGINS if ord(ch) in cmap}
    for gname, rec in records.items():
        if len(rec.path):
            rec = fit_extreme_marks(rec, k, round_ring=gname == "Aringacute")
            # Include composites, alternate forms and non-Latin scripts. Do
            # this before remapping GPOS so anchors follow the final outlines.
            if style.is_italic and gname not in zero_width_glyphs and gname not in optical_symbols:
                rec = fit_italic(fit_high_accents(rec), k)
            records[gname] = rec
        skia_paths[gname] = rec.path
    for name in ("s.sups", "s.subs"):
        skia_paths[name] = remove_collapsed_contours(skia_paths[name])

    skia_paths.update(make_combining_marks(engine, zero_width_glyphs))
    zero_width_glyphs.update(ENCLOSING_MARKS)

    # Keep canonically equivalent punctuation and unit symbols consistent across NFC.
    for ch in "ʹ;·KÅΩ":
        name, canonical = cmap[ord(ch)], cmap[ord(unicodedata.normalize("NFC", ch))]
        records[name] = records[canonical]
        skia_paths[name] = skia_paths[canonical]

    # 4. Append upright terminal characters. Inter uses these seven PUA slots
    # for private drawings. Replace those mappings before subsetting.
    extra = generate_box_and_block_glyphs(style.is_bold)
    extra.update(generate_powerline_glyphs(style.is_bold))
    extra.update(pointers(style.is_bold))
    existing_set = set(glyph_order)
    cmap_updates: dict[int, str] = {}
    # Inter shares the letter Δ with the mathematical increment ∆. Give
    # the latter its own Unicode drawing so only the letter follows italics.
    assert cmap[0x2206] == cmap[0x0394] and "uni2206" not in existing_set
    glyph_order.append("uni2206")
    cmap_updates[0x2206] = "uni2206"
    skia_paths["uni2206"] = (upright_partner_paths if style.is_italic else skia_paths)[cmap[0x0394]]
    extra.update(additional_glyphs(engine, skia_paths, cmap, upright_partner_paths))
    # U+030B is the mark in the decompositions of Ő, ő, Ű and ű.
    double_acute = draw_glyph_recording(engine.gs_base, "hungarumlaut")
    extra[0x030B] = ("uni030B", record_to_skia_path(double_acute))
    zero_width_glyphs.add("uni030B")
    for cp, (bg_name, bg_path) in sorted(extra.items()):
        if bg_name not in existing_set:
            glyph_order.append(bg_name)
            existing_set.add(bg_name)
        records[bg_name] = BaseTransformRecord(fn=lambda x: x, path=bg_path)
        skia_paths[bg_name] = bg_path
        cmap_updates[cp] = bg_name

    # 5. Write out TTF, OTF, and WOFF2
    out_tt = static_tt
    out_tt.setGlyphOrder(glyph_order)

    for stale_tag in ("cvt ", "fpgm", "prep"):
        if stale_tag in out_tt:
            del out_tt[stale_tag]
    gasp = newTable("gasp")
    gasp.version = 1
    gasp.gaspRange = {0xFFFF: 0x000F}
    out_tt["gasp"] = gasp

    new_glyf = out_tt["glyf"]
    new_hmtx: dict[str, tuple[int, int]] = {}

    for gname in glyph_order:
        tt_g = skia_to_ttglyph(skia_paths[gname])
        tt_g.recalcBounds(new_glyf)
        new_glyf[gname] = tt_g
        lsb = tt_g.xMin if tt_g.numberOfContours != 0 else 0
        new_hmtx[gname] = (0 if gname in zero_width_glyphs else CELL_WIDTH, lsb)

    out_tt["hmtx"].metrics = new_hmtx

    for sub in out_tt["cmap"].tables:
        if sub.isUnicode():
            sub.cmap.update(cmap_updates)

    head = out_tt["head"]
    head.unitsPerEm = UPM
    head.macStyle = style.mac_style
    head.fontRevision = float(VERSION)

    hhea = out_tt["hhea"]
    hhea.ascent = ASCENDER
    hhea.descent = DESCENDER
    hhea.lineGap = LINE_GAP
    hhea.advanceWidthMax = CELL_WIDTH

    os2 = out_tt["OS/2"]
    os2.xAvgCharWidth = CELL_WIDTH
    os2.usWeightClass = style.us_weight_class
    os2.usWidthClass = 5
    os2.fsSelection = style.fs_selection
    os2.sTypoAscender = ASCENDER
    os2.sTypoDescender = DESCENDER
    os2.sTypoLineGap = LINE_GAP
    os2.usWinAscent = ASCENDER
    os2.usWinDescent = abs(DESCENDER)
    os2.sxHeight = X_HEIGHT
    os2.sCapHeight = CAP_HEIGHT
    os2.achVendID = "AGYM"
    os2.panose.bFamilyType = 2
    os2.panose.bSerifStyle = 11
    os2.panose.bWeight = 8 if style.is_bold else 5
    os2.panose.bProportion = 9

    post = out_tt["post"]
    post.isFixedPitch = 1
    post.italicAngle = style.italic_angle
    post.underlinePosition = UNDERLINE_POSITION
    post.underlineThickness = UNDERLINE_THICKNESS

    _set_name_table(out_tt, style)
    # Ship only the direct Unicode drawings, with positioning but no substitutions.
    if "GSUB" in out_tt:
        del out_tt["GSUB"]
    _sanitize_and_update_gpos(out_tt, records, style.shear)
    restrict_repertoire(out_tt)
    repair_mark_anchors(out_tt, style.shear)
    out_tt["OS/2"].usMaxContext = maxCtxFont(out_tt)
    hint_truetype(out_tt)

    dist_dir = root_dir / "dist"
    ttf_path = dist_dir / "ttf" / f"{style.ps_name}.ttf"
    woff2_path = dist_dir / "woff2" / f"{style.ps_name}.woff2"
    otf_path = dist_dir / "otf" / f"{style.ps_name}.otf"

    ttf_path.parent.mkdir(parents=True, exist_ok=True)
    woff2_path.parent.mkdir(parents=True, exist_ok=True)

    out_tt.save(str(ttf_path))

    final_tt = TTFont(str(ttf_path))
    _export_otf_from_paths(final_tt, style, skia_paths, otf_path)

    woff_tt = TTFont(str(ttf_path))
    woff_tt.flavor = "woff2"
    woff_tt.save(str(woff2_path))

    dt = time.time() - t0
    up_info = f", upright_symbols={upright_inherited_count + len(extra)}" if style.is_italic else ""
    print(
        f"[OK] Compiled {style.full_name:22s} in {dt:5.1f}s -> "
        f"TTF ({ttf_path.stat().st_size // 1024} KB), "
        f"OTF ({otf_path.stat().st_size // 1024} KB), "
        f"WOFF2 ({woff2_path.stat().st_size // 1024} KB){up_info}"
    )
    return {"ttf": ttf_path, "otf": otf_path, "woff2": woff2_path}, skia_paths


def _validate_coding_glyphs(font: TTFont, style: StyleSpec, path: Path) -> None:
    """Check the exported outlines, since equal advances alone don't test ink width."""
    glyphs = font.getGlyphSet()
    zero = record_to_skia_path(draw_glyph_recording(glyphs, "zero"))
    upright = zero.transform(1, 0, -style.shear, 1)
    _, counter, dot = sorted(upright.contours, key=lambda p: p.area, reverse=True)
    left, bottom, right, top = dot.bounds
    gaps = left - counter.bounds[0], counter.bounds[2] - right
    assert min(gaps) >= (140 if style.is_bold else 180) and abs(gaps[0] - gaps[1]) <= 2, (path, gaps)
    assert top - bottom >= 246 and abs(top + bottom - CAP_HEIGHT) <= 2, (path, dot.bounds)

    if style.is_italic:
        dot_insets = {"i": 9, "j": 18} if style.is_bold else {"i": 13, "j": 26}
    else:
        dot_insets = dict.fromkeys("ij", 12 if style.is_bold else 20)
    for name, target in dot_insets.items():
        shape = record_to_skia_path(draw_glyph_recording(glyphs, name))
        body, dot = sorted(shape.contours, key=lambda p: p.bounds[1])
        left, bottom, right, _ = skia_bounds_unsheared(dot, style.shear)
        stem_r = max(x - style.shear*y for x, y in body.points if y == X_HEIGHT)
        stem_l = sorted(x - style.shear*y for x, y in body.points
                        if y == X_HEIGHT - (234 if style.is_bold else 164))[1]
        inset = (stem_l + stem_r - left - right) / 2
        assert abs(inset - target) < 2 and bottom - X_HEIGHT >= 130, (path, name, inset)
    for name in "frt":
        rec = draw_glyph_recording(glyphs, name)
        xmin, _, xmax, _ = rec_bounds_unsheared(rec)
        assert 0 <= xmin < xmax <= CELL_WIDTH, f"{path.name}: {name} leaves its cell"
        assert sum(op == "moveTo" for op, _ in rec) == 1, f"{path.name}: split {name}"
        # Only segment endpoints define corners. Bézier control points may
        # coincide with a horizontal stroke's y-coordinate in some formats.
        endpoints = [pts[-1] for _, pts in rec if pts]
        points = [(x - style.shear * y, y) for x, y in endpoints]

        if name == "r":
            baseline = sorted(x for x, y in points if y == 0)
            height = 218 if style.is_bold else 154
            joins = sorted(x for x, y in points if y == height)
            flag = sorted(x for x, y in points if y == X_HEIGHT - height)
            assert len(flag) == len(baseline) == 2, (path, "missing r flag or stem")
            if style.is_italic:
                # Straight, flat-cut stem continues from the flag to the baseline.
                assert not joins and abs(baseline[0] - flag[1]) <= 1, (path, "italic r foot")
                assert baseline[1] - baseline[0] == (286 if style.is_bold else 178)
            else:
                assert len(joins) == 4, f"{path.name}: missing r foot"
                assert baseline[0] + 140 < joins[1] < joins[2] < baseline[1] - 140
                overhang = 20 if style.is_bold else 22
                assert abs(baseline[0] - flag[0] - overhang) <= 1, f"{path.name}: r flag overhang"
                assert max(x for x, _ in points) - baseline[1] >= 195, f"{path.name}: long r foot"
            notch = [x for x, y in points if y == (830 if style.is_bold else 832)]
            assert len(notch) == 2 and max(notch) - min(notch) >= 23, f"{path.name}: r notch"
        else:
            bar = [x for x, y in points if y == X_HEIGHT]
            assert max(bar) - min(bar) >= 899, f"{path.name}: narrow {name} crossbar"

    cmap = font.getBestCmap()
    def body(c):
        shape = record_to_skia_path(draw_glyph_recording(glyphs, cmap[ord(c)]))
        return max(shape.contours, key=lambda p: p.area)

    # Compare the facing edges at x-height, where the flag of i and the
    # crossbar of t meet the vertical of g. Italic i has a narrower flag.
    def top_edges(c):
        xs = [x for x, y in body(c).points if y == X_HEIGHT]
        return min(xs), max(xs)

    il, ir = top_edges("i")
    gi = CELL_WIDTH + il - top_edges("g")[1]
    it = CELL_WIDTH + top_edges("t")[0] - ir
    assert abs(gi - it) <= (256 if style.is_italic else 144), (path, "git", gi, it)

    if style.is_italic:
        def foot(c):
            return sorted((x, y) for x, y in body(c).points if y < X_HEIGHT / 2)

        # The centred i shares l's curve and terminal, offset as a unit.
        reference = [(x + (58 if style.is_bold else 64), y) for x, y in foot("l")]
        assert any(0 < y < (234 if style.is_bold else 164) for _, y in reference), (path, "missing bend")
        for ch in "iıíìîïĩīĭǐỉịії":
            assert foot(ch) == reference, (path, ch, "italic i terminal")
        hooked = record_to_skia_path(draw_glyph_recording(glyphs, cmap[ord("į")]))
        assert len(list(hooked.contours)) == 2 and body("į").bounds[1] < 0, (path, "detached ogonek")

    for ch, base in ("ĥh", "ĴJ", "ĵȷ", "ťt", "ΪΙ", "ЇІ", "ĶK", "ķk", "ĿL", "ЌК", "ќк", "ЃГ"):
        assert sorted(body(ch).points) == sorted(body(base).points), (path, ch, base)
    # A side accent needs room, but the base must still resemble the plain letter.
    for ch in "ďΈΉΌΎΏ":
        plain = unicodedata.normalize("NFD", ch)[0]
        l, _, r, _ = body(ch).transform(1, 0, -style.shear, 1).bounds
        x0, _, x1, _ = body(plain).transform(1, 0, -style.shear, 1).bounds
        minimum = 0.78 if ch == "ď" and style.is_italic else 0.80
        assert minimum <= (r-l)/(x1-x0) <= 1.02, (path, ch, r-l, x1-x0)
    for ch in "ďľť":
        shape = record_to_skia_path(draw_glyph_recording(glyphs, cmap[ord(ch)]))
        parts = sorted(shape.contours, key=lambda p: p.bounds[1])
        assert len(parts) == (3 if ch == "ď" else 2), (path, ch)
        body_part, mark = parts[0], parts[-1]
        assert pathops.op(body_part, mark, pathops.PathOp.INTERSECTION).area == 0, (path, ch)
        if ch == "ď":
            gap = skia_bounds_unsheared(mark, style.shear)[0] - skia_bounds_unsheared(body_part, style.shear)[2]
            assert gap >= 70, (path, ch, gap)
    for n, char in enumerate("%‰", 1):
        shape = record_to_skia_path(draw_glyph_recording(glyphs, cmap[ord(char)]))
        parts = sorted(pathops.simplify(shape).contours, key=lambda p: p.bounds[2] - p.bounds[0])
        assert len(parts) == n + 2, (path, char)
        # Check the flat cuts separately from the rounded tips on per mille.
        slash = parts[-1]
        ends = [pts[-1] for _, pts in slash.segments if pts]
        low, high = slash.bounds[1::2]
        (l, _), (x1, y1), (x2, y2), (r, _) = sorted(p for p in ends if p[1] in (low, high))
        assert y1 == low < high == y2 and x1 - l == r - x2 >= 130, (path, char)
        x0, y0 = min(ends)
        if char == "‰":
            assert x0 < l and max(ends)[0] > r, (path, char)
            assert sum(op in ("curveTo", "qCurveTo") for op, _ in slash.segments) >= 2, (path, char)
        dx, dy = x2 - x0, y2 - y0
        angle = math.degrees(math.atan2(dy, dx))
        assert abs(angle - (50 if n == 1 else 37)) < 0.5, (path, char, angle)
        dots = [part.bounds for part in parts[:-1]]
        lower = sorted(p for p in dots if p[3] < CAP_HEIGHT / 2)
        assert len(lower) == n and sum(b > CAP_HEIGHT / 2 for _, b, _, _ in dots) == 1, (path, char)
        assert all(q[0] - p[2] >= 110 for p, q in zip(lower, lower[1:])), (path, char)
        for l, b, r, t in dots:
            assert abs((r-l)-(t-b)) <= 2 and r-l >= (480 if n == 1 else 360), (path, char)
            # Perpendicular clearance from the dot to the nearer edge of the diagonal.
            x, y = (x0, y0) if b > CAP_HEIGHT / 2 else (x1, y1)
            distance = abs(dx * ((b+t)/2 - y) - dy * ((l+r)/2 - x)) / math.hypot(dx, dy)
            assert distance - (r-l)/2 >= 110, (path, char, distance)
    for cp in (ord("|"), 0x2016, 0x2502, *POWERLINE_CPS):
        name = cmap[cp]
        assert font["hmtx"][name][0] == CELL_WIDTH
        if cp in POWERLINE_CPS:
            assert name == f"uni{cp:04X}", f"{path.name}: U+{cp:04X} mapped to {name}"
        rec = draw_glyph_recording(glyphs, name)
        bounds = rec_bounds_unsheared(rec)
        assert bounds is not None, f"{path.name}: empty {name}"
        x0, y0, x1, y1 = bounds
        if cp in (ord("|"), 0x2016):
            bars = [c.bounds for c in record_to_skia_path(rec).contours]
            assert len(bars) == (1 if cp == ord("|") else 2)
            assert all(b[1::2] == (y0, y1) for b in bars)
        if cp == 0xE0A1:
            lower, upper = sorted((c.bounds for c in record_to_skia_path(rec).contours),
                                  key=lambda b: b[1])
            assert (y0, y1) == (0, CAP_HEIGHT) and x0 + x1 == CELL_WIDTH, path
            assert upper[1] - lower[3] >= 150 and upper[0] < lower[0] < upper[2] < lower[2], path
            assert all(r - l < t - b for l, b, r, t in (lower, upper)), path
        if cp == 0x2502 or cp >= 0xE0B0:
            assert (y0, y1) == (DESCENDER, ASCENDER)
        if cp >= 0xE0B0:
            assert (x0, x1) == (0, SEPARATOR_EXTENTS.get(cp, CELL_WIDTH))


def _validate_small_forms(font: TTFont, style: StyleSpec, path: Path) -> None:
    glyphs, cmap = font.getGlyphSet(), font.getBestCmap()

    def parts(name):
        shape = record_to_skia_path(draw_glyph_recording(glyphs, name))
        return sorted(shape.contours, key=lambda c: c.bounds[2] - c.bounds[0], reverse=True)

    for role in SCRIPT_ROLES:
        zero, counter, dot = parts("zero." + role)
        # Raised and lowered figures have their own slant pivots.
        assert abs(sum(zero.bounds[::2]) - CELL_WIDTH) <= 2, (path, role, zero.bounds)
        l, b, r, t = dot.bounds
        assert 144 <= t-b <= 182 and abs(b+t-sum(zero.bounds[1::2])) <= 3, (path, role)
        # Measure the side gaps and figure proportions without the italic slant.
        inner = counter.transform(1, 0, -style.shear, 1).bounds
        point = dot.transform(1, 0, -style.shear, 1).bounds
        assert min(point[0]-inner[0], inner[2]-point[2]) >= 68, (path, role)
        one, = parts("one." + role)
        baseline = one.bounds[1]
        foot = [x for x,y in one.points if y == baseline]
        assert len(foot) == 2 and max(foot)-min(foot) >= 500, (path, role)
        for digit in DIGITS:
            name = digit + "." + role
            assert font["hmtx"][name][0] == CELL_WIDTH and name in glyphs
            l, b, r, t = parts(name)[0].transform(1, 0, -style.shear, 1).bounds
            assert 0.64 <= (r-l)/(t-b) <= 0.80, (path, name, r-l, t-b)

        # The three signs share their endpoints and sit on the figure axis.
        plus, = parts("plus." + role)
        l, b, r, t = plus.bounds
        assert l+r == CELL_WIDTH and abs((r-l)-(t-b)) <= 2, (path, role)
        for symbol in ("plus", "minus", "equal"):
            bars = parts(symbol + "." + role)
            assert all(p.bounds[::2] == (l, r) for p in bars), (path, symbol, role)
            edges = min(p.bounds[1] for p in bars) + max(p.bounds[3] for p in bars)
            assert abs(edges - sum(one.bounds[1::2])) <= 2, (path, symbol, role)

    for ch in SCRIPT_LETTERS:
        name = cmap[ord(ch)]
        shape = record_to_skia_path(draw_glyph_recording(glyphs, name))
        shape = shape.transform(1, 0, -style.shear, 1)
        l, b, r, t = shape.bounds
        assert r-l <= (870 if ch in "ᵐₘʷ" else 710), (path, ch, r-l)
        if ch in "ⁱʲᵢⱼ":
            stem, dot = sorted(shape.contours, key=lambda c: c.bounds[1])
            l, b, r, t = dot.bounds
            assert abs((r-l)-(t-b)) <= 2 and b > stem.bounds[3], (path, ch)
    for role, chars in (("sups", "⁰¹²³⁴⁵⁶⁷⁸⁹"), ("subs", "₀₁₂₃₄₅₆₇₈₉")):
        for digit, ch in zip(DIGITS, chars):
            assert cmap[ord(ch)] == digit + "." + role, (path, ch)
    for ch in UNIT_FRACTIONS:
        num, = (p for p in parts(cmap[ord(ch)]) if p.bounds[1] > 600 and p.bounds[3] == CAP_HEIGHT)
        foot = [x for x,y in num.points if y == num.bounds[1]]
        assert len(foot) == 2 and max(foot)-min(foot) >= 310, (path, ch)
    for ch in FRACTIONS:
        # Three independent outlines, plus the counters in 4, 6 and 8.
        slash, *numbers = parts(cmap[ord(ch)])
        assert slash.bounds[1::2] == (0, CAP_HEIGHT), (path, ch)
        for upper in (True, False):
            digit = next(p for p in numbers if (p.bounds[1] > CAP_HEIGHT / 2) == upper)
            l, b, r, t = skia_bounds_unsheared(digit, style.shear)
            assert 375 <= r-l <= 470 and 680 <= t-b <= 725, (path, ch, digit.bounds)
            # Check actual clearance on the diagonal rather than bounding boxes.
            dx = min(abs(x - HALF_CELL - (y-CAP_HEIGHT/2)*FRACTION_RUN/CAP_HEIGHT)
                     for x, y in digit.points)
            assert dx > (100 if style.is_bold else 88), (path, ch, dx)
    for ch in "aªᵃₐа":
        outer, inner = parts(cmap[ord(ch)])
        height = (inner.bounds[3]-inner.bounds[1]) / (outer.bounds[3]-outer.bounds[1])
        assert (height > 0.44) == style.is_italic, (path, ch, height)
    for ch in "".join(RESTORED.values()):
        left, right = SYMBOL_MARGINS.get(ch, (0, 0))
        for p in parts(cmap[ord(ch)]):
            x0,y0,x1,y1 = p.bounds
            assert left <= x0 < x1 <= CELL_WIDTH-right and DESCENDER <= y0 < y1 <= ASCENDER, (path, ch)


def _validate_optics(font: TTFont, path: Path) -> None:
    """Check the exported ink, including decoration metrics."""
    expected = (UNDERLINE_POSITION, UNDERLINE_THICKNESS)
    post = font["post"]
    assert (post.underlinePosition, post.underlineThickness) == expected, path
    if "CFF " in font:
        top = font["CFF "].cff.topDictIndex[0]
        assert top.FontMatrix == [1 / UPM, 0, 0, 1 / UPM, 0, 0], path
        assert (top.UnderlinePosition, top.UnderlineThickness) == expected, path
    assert DESCENDER < UNDERLINE_POSITION - UNDERLINE_THICKNESS < UNDERLINE_POSITION < -442
    assert (font["head"].yMin, font["head"].yMax) == (DESCENDER, ASCENDER), path
    cmap, gs = font.getBestCmap(), font.getGlyphSet()

    def outlines(c):
        return draw_glyph_recording(gs, cmap[ord(c)])

    def bounds(c):
        return record_to_skia_path(outlines(c)).bounds

    assert (outlines("∆") != outlines("Δ")) == bool(font["head"].macStyle & 2), path
    assert outlines("M") == outlines("Μ") == outlines("М"), path
    assert outlines("P") == outlines("Ρ") == outlines("Р"), path
    assert outlines("K") == outlines("Κ") and outlines("ĸ") == outlines("κ"), path
    assert outlines("․") == outlines("."), path
    for cp in cmap:
        ch = chr(cp)
        canonical = unicodedata.normalize("NFC", ch)
        if canonical != ch and len(canonical) == 1 and ord(canonical) in cmap:
            assert outlines(ch) == outlines(canonical), (path, ch, canonical)
    for cp, name in cmap.items():
        if unicodedata.category(chr(cp)).startswith("M"):
            assert font["hmtx"][name][0] == 0, f"{path}: spacing mark {name}"
    solid_widths = {cmap[cp]: width for cp, width in SEPARATOR_EXTENTS.items()}
    solid_widths[cmap[0x2588]] = SOLID_EDGE
    # Distinguish joining terminal graphics from bounded optical overhangs.
    joining = {cmap[cp] for cp in (*range(0x2500, 0x25A0), *range(0xE0B0, 0xE0B4))}
    optical = {cmap[ord(ch)]: margins for ch, margins in SYMBOL_MARGINS.items()}
    # Preserve clearance against both upright and slanted text on either side.
    assert all(min(pair) > -MIN_SIDE_BEARING for pair in optical.values()), path
    arms = {}
    for cp in range(0x2500, 0x2580):
        left, right = box_overhang(cp)
        if left or right:
            arms[cmap[cp]] = (-left, -right)
    assert len(arms) == 104, path
    for name, (width, bearing) in font["hmtx"].metrics.items():
        if width:
            shape = record_to_skia_path(draw_glyph_recording(gs, name))
            if not len(shape):
                continue
            assert _outer_clockwise(shape) == ("glyf" in font), (path, name, "winding")
            l, b, r, t = shape.bounds
            left, right = optical.get(name, arms.get(name, (0, 0)))
            limit = solid_widths.get(name, CELL_WIDTH) - right
            assert left <= l < r <= limit and DESCENDER <= b < t <= ASCENDER, (
                path, name, shape.bounds
            )
            if name in arms:
                assert (not left or l == left) and (not right or r == limit), (path, name)
            if name in optical:
                assert (l, r) == (left, limit), (path, name, shape.bounds)
            if name not in joining:
                left, right = optical.get(name, (MIN_SIDE_BEARING, MIN_SIDE_BEARING))
                assert l >= left and width-r >= right, (path, name, l, width-r)
                if "glyf" in font:
                    glyph = font["glyf"][name]
                    assert bearing == glyph.xMin, (path, name, bearing, glyph.xMin)
                    assert bearing >= left and width-glyph.xMax >= right, (path, name)
    colon, semi = (sorted(p.bounds[1::2] for p in record_to_skia_path(outlines(ch)).contours)
                   for ch in ":;")
    assert len(colon) == len(semi) == 2 and colon[1] == semi[1], (path, colon, semi)
    assert semi[0] == bounds(",")[1::2], (path, semi)
    assert sum(bounds(":")[1::2]) == X_HEIGHT + 120, (path, colon)
    assert abs((colon[0][1] - colon[0][0]) - (colon[1][1] - colon[1][0])) <= 1, (path, colon)
    for ch in "()[]{}⁅⁆|¦‖":
        assert bounds(ch)[1::2] == (OPERATOR_CENTER_Y - DELIMITER_HALF_HEIGHT,
                                    OPERATOR_CENTER_Y + DELIMITER_HALF_HEIGHT), (path, ch)
    broken = sorted(p.bounds for p in record_to_skia_path(outlines("¦")).contours)
    assert len(broken) == 2 and all(p[::2] == bounds("|")[::2] for p in broken), path
    assert broken[1][1] - broken[0][3] == 400, path
    for ch, inverted in ("!¡", "?¿"):
        parts = sorted(p.bounds[1::2] for p in record_to_skia_path(outlines(ch)).contours)
        flipped = sorted((X_HEIGHT-p.bounds[3], X_HEIGHT-p.bounds[1])
                         for p in record_to_skia_path(outlines(inverted)).contours)
        assert len(parts) == 2 and parts[1][0] - parts[0][1] >= 130, (path, ch)
        assert all(abs(a-b) <= 1 for p, q in zip(parts, flipped, strict=True)
                   for a, b in zip(p, q)), (path, inverted)
    for single, double in ("‘“", "’”", "‚„", "‛‟"):
        assert any(op in ("curveTo", "qCurveTo") for op, _ in outlines(single)), (path, single)
        left, right = sorted(p.bounds for p in record_to_skia_path(outlines(double)).contours)
        assert left[1::2] == right[1::2] == bounds(single)[1::2], (path, double)
        assert right[0] - left[2] >= 90, (path, double)
    hyphen, en, em = (bounds(ch)[2] - bounds(ch)[0] for ch in "‐–—")
    assert hyphen + 100 <= en <= em - 160, (path, hyphen, en, em)
    # Verify the actual arms, not only the outer bounds of the plus.
    arm = sorted({p[1] for _, pts in outlines("+") for p in pts if p})[1:-1]
    assert tuple(arm) == bounds("-")[1::2] == bounds("−")[1::2], path
    # A common edge inset gives ==, =>, <= and >= the same ink gap.
    l, r = bounds("=")[::2]
    assert l == CELL_WIDTH - r and 120 <= l <= 132, (path, l, r)
    assert bounds("<")[::2] == bounds(">")[::2] == (l, r), path
    assert 0 < r - bounds("-")[2] <= 32, path
    for ch in "JĴ":
        bar = [p[0] for _, pts in outlines(ch) for p in pts if p and p[1] == CAP_HEIGHT]
        assert len(bar) == 2 and 490 <= max(bar)-min(bar) <= 680, f"{path}: {ch} bar"
    for ch in "+-=*<>~±×÷≠≈≤≥−/\\·" + AXIS_SYMBOLS:
        lo, hi = bounds(ch)[1::2]
        assert abs((lo + hi)/2 - OPERATOR_CENTER_Y) < 2, f"{path}: operator {ch}"
    left, bottom, right, top = bounds("⌃")
    assert top == CAP_HEIGHT and bottom > OPERATOR_CENTER_Y, (path, "⌃", bottom, top)
    assert left + right == CELL_WIDTH and right - left == 1160, (path, "⌃", left, right)
    # Ordinary arrows and text retain padding, even beside a full block.
    spaced = ARROWS + "Ww#@%&¥ϕф‖‾™√∫■□▢▲△▶▷►▻▼▽◀◁◄◅◆◇○●★☆⚠"
    if not font["head"].macStyle & 2:
        spaced += "ЖжӜӝ"
    for ch in spaced:
        if ch in SYMBOL_MARGINS:  # Checked against exact margins above.
            continue
        left, _, right, _ = bounds(ch)
        assert min(left, CELL_WIDTH - right) >= 36, (path, ch, left, right)
    for ch in "⌦⌫⌧":
        parts = sorted(record_to_skia_path(outlines(ch)).contours, key=lambda p: p.area)
        assert len(parts) == 3 and len(parts[0].points) == 12, (path, ch)
        assert pathops.op(parts[0], parts[1], pathops.PathOp.DIFFERENCE).area == 0, (path, ch)
        assert parts[-1].bounds[3] - parts[-1].bounds[1] == (1144 if ch == "⌧" else 1192), (path, ch)
        l, b, r, t = parts[0].bounds
        assert abs((r-l) - (t-b)) <= 6, (path, ch)
    # Test the actual corners of common shortcut sequences. The advance
    # stays fixed even where the tip of a key extends into the next cell.
    for pair in ("⌃t", "⌃C", "⌃⌥", "⌃⌘", "⌥⌘", "⌘⌥", "⇧⌘", "⌘⇧", "⌥⇧", "⇧⌥", "⌘⌫",
                 "⌘⌦", "⌘⏎", "⌥⏎", "⇧⏎", "⇧⌫", "⇧⌦", "⇧⎋", "⌥⎋", "⌘⎋", "⇧A", "⌘K", "⌘4", "⌘V"):
        first, second = (record_to_skia_path(outlines(ch)) for ch in pair)
        overlap = pathops.op(first, second.transform(translateX=CELL_WIDTH), pathops.PathOp.INTERSECTION)
        assert overlap.area == 0, (path, pair)
    for ch in ARROWS:
        l, b, r, t = bounds(ch)
        assert abs(l+r-CELL_WIDTH) <= 2, (path, ch)
        if ch in "↖↗↘↙":
            assert abs((r-l) - (t-b)) <= 1, (path, ch)
    for ch, long in zip("←→↔⇐⇒⇔", "⟵⟶⟷⟸⟹⟺"):
        l, b, r, t = bounds(ch)
        ll, lb, lr, lt = bounds(long)
        assert lr-ll > r-l > t-b == lt-lb, (path, ch, long)
    # Walk two vertices each way from the tip. This checks the actual
    # shoulder angles and end cuts independently of shaft length or weight.
    def shoulders(contour, dx, dy):
        points = [(dx*x + dy*y, dx*y - dy*x) for x, y in contour.points]
        i = max(range(len(points)), key=lambda j: points[j][0])
        tip, axis = points[i]
        cuts = [points[(i+j) % len(points)] for j in (-2, -1, 1, 2)]
        return sorted((tip-x, y-axis) for x, y in cuts)

    def contours(ch):
        return record_to_skia_path(outlines(ch)).contours

    right_arrow, = contours("→")
    reference = shoulders(right_arrow, 1, 0)
    for dx, dy, group in ((1, 0, "→↔⟶⟷⇒⇔⟹⟺⇢↦↪"), (-1, 0, "←↔⟵⟷⇐⇔⟸⟺⇠↤↩"),
                           (0, 1, "↑↕⇑⇕⇡"), (0, -1, "↓↕⇓⇕⇣⤓")):
        for ch in group:
            outer = max(contours(ch), key=lambda c: c.area)
            assert shoulders(outer, dx, dy) == reference, (path, ch)
    for ch, direction in (("⇄", 1), ("⇆", -1)):
        lower, upper = sorted(contours(ch), key=lambda c: c.bounds[1])
        assert shoulders(upper, direction, 0) == shoulders(lower, -direction, 0) == reference, (path, ch)
    for triangle, pointer in ("▶►", "▷▻", "◀◄", "◁◅"):
        a, b = bounds(triangle), bounds(pointer)
        assert a[::2] == b[::2] and a[3]-a[1] > 1.5*(b[3]-b[1]), (path, pointer)
    for ch in "⇔⟺":
        parts = list(record_to_skia_path(outlines(ch)).contours)
        assert len(parts) == 2, (path, ch)
        # A visible counter between the two rails and space between tips.
        top = max(y for p in parts for _, y in p.points)
        ends = [x for p in parts for x, y in p.points if y == top]
        assert max(ends) - min(ends) >= 300, (path, ch)
        assert min(p.bounds[3] - p.bounds[1] for p in parts) >= 176, (path, ch)
    boxes = sorted(c.bounds for c in record_to_skia_path(outlines("…")).contours)
    assert len(boxes) == 3 and all(
        b[0] - a[2] >= 64 for a, b in zip(boxes, boxes[1:])
    ), f"{path}: merged ellipsis dots"
    dot = min(contours("⚠"), key=lambda p: p.area)
    l, b, r, t = dot.bounds
    assert abs((r-l)-(t-b)) <= 2, (path, "⚠", dot.bounds)
    for ch in "○●□■◯⌘⎋∅":
        x0, y0, x1, y1 = bounds(ch)
        assert abs((x1-x0) - (y1-y0)) <= 2, f"{path}: distorted {ch}"
    for ch in CIRCLED_OPERATORS:
        shape = record_to_skia_path(outlines(ch))
        outer, inner, *sign = sorted(shape.contours, key=lambda p: p.area, reverse=True)
        assert len(sign) == (3 if ch == "⨸" else 1), (path, ch)
        l, b, r, t = outer.bounds
        assert (l, r) == bounds("◯")[::2] and abs((t-b)-(r-l)) <= 2, (path, ch)
        stroke = 132 if font["head"].macStyle & 1 else 104
        for a, b in zip(outer.bounds, inner.bounds):
            assert abs(abs(a-b) - stroke) <= 2, (path, ch)
        if ch == "⨸":
            bottom, bar, top = sorted((s.bounds for s in sign), key=lambda b: b[1])
            assert min(bar[1]-bottom[3], top[1]-bar[3]) >= 72, path
    for ch in "∞⎇⏎¤※":
        l, b, r, t = bounds(ch)
        lo, hi = (1.65, 1.75) if ch == "∞" else (0.94, 1.06)
        assert lo <= (r-l)/(t-b) <= hi, (path, ch, bounds(ch))
    for ch in "℃℉":
        parts = sorted(p.bounds for p in record_to_skia_path(outlines(ch)).contours)
        assert len(parts) == 3
        l, b, r, t = parts[0]
        assert abs((r-l)-(t-b)) <= 2 and parts[-1][2]-parts[-1][0] >= 700, (path, ch)
    for ch, count in (("№", 4), ("※", 5), ("∞", 3), ("₩", 7)):
        assert len(list(record_to_skia_path(outlines(ch)).contours)) == count, (path, ch)


def _validate_technical(font: TTFont, path: Path) -> None:
    """Check the new signs and decode each exported Braille pattern from its ink."""
    cmap, gs = font.getBestCmap(), font.getGlyphSet()
    assert len({cmap[cp] for cp in ADDITIONS}) == len(ADDITIONS)
    for cp in ADDITIONS:
        assert font["hmtx"][cmap[cp]][0] == CELL_WIDTH, (path, cp)

    def outline(ch):
        return record_to_skia_path(draw_glyph_recording(gs, cmap[ord(ch)]))

    assert sorted((CELL_WIDTH - x, y) for x, y in outline("↲").points) == sorted(outline("↳").points), path
    assert outline("↲").bounds != outline("↵").bounds, path
    for ch in STATUS_SIGNS + MATH_SIGNS + EXTRA_ARROWS:
        shape = outline(ch)
        l, b, r, t = shape.bounds
        axis = X_HEIGHT / 2 if ch == "◌" else OPERATOR_CENTER_Y
        left, right = SYMBOL_MARGINS.get(ch, (36, 36))
        assert l >= left and CELL_WIDTH-r >= right and abs((b+t)/2 - axis) <= 1, (path, ch)
        if ch in EXTRA_ARROWS:
            assert abs(l+r-CELL_WIDTH) <= 1, (path, ch)
        if ch in "⌈⌉⌊⌋⟨⟩":
            assert (b, t) == outline("[").bounds[1::2], (path, ch)
    for chars, count in (("☐∝▹◃⊆⊇≪≫⇄⇆", 2), ("☑☒◉∉≡≅⋯⋮⋰⋱⇠⇡⇢⇣\uFFFD", 3),
                         ("◎", 4), ("◌", 10)):
        for ch in chars:
            assert len(list(outline(ch).contours)) == count, (path, ch)
    for light, heavy in (("✓", "✔"), ("✗", "✘"), ("✕", "✖")):
        assert outline(light).area < outline(heavy).area, (path, light, heavy)
    assert outline("\uFFFD").points != record_to_skia_path(draw_glyph_recording(gs, ".notdef")).points

    # Read the standard dot numbers from Unicode names independently of
    # the generator's bit order. Across cell edges the pitch must not change.
    assert 82 in font["OS/2"].getUnicodeRanges(), path
    numbers = ("14", "25", "36", "78")
    for cp in BRAILLE:
        ch = chr(cp)
        actual = []
        for part in outline(ch).contours:
            l, b, r, t = part.bounds
            x, y = (l+r)/2, (b+t)/2
            col = int(x >= HALF_CELL)
            row = int((ASCENDER-y) * 4 / CELL_HEIGHT)
            assert abs(x - (col+0.5)*CELL_WIDTH/2) <= 1, (path, cp, x)
            assert abs(y - (ASCENDER-(row+0.5)*CELL_HEIGHT/4)) <= 1, (path, cp, y)
            assert 320 <= r-l <= 440 and abs((r-l)-(t-b)) <= 6, (path, cp, part.bounds)
            actual.append(numbers[row][col])
        expected = unicodedata.name(ch).partition("-")[2]
        assert "".join(sorted(actual)) == expected, (path, cp, actual, expected)


def _validate_terminal_grid(font: TTFont, path: Path) -> None:
    """Compare actual outline endpoints at the cell edges after export."""
    hhea, os2 = font["hhea"], font["OS/2"]
    expected = (ASCENDER, DESCENDER, 0)
    assert (hhea.ascent, hhea.descent, hhea.lineGap) == expected
    assert (os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap) == expected
    assert (os2.usWinAscent, os2.usWinDescent) == (ASCENDER, -DESCENDER)
    assert os2.fsSelection & 0x80
    assert {43, 44} <= os2.getUnicodeRanges(), f"{path}: missing terminal coverage"
    glyphs, cmap = font.getGlyphSet(), font.getBestCmap()

    def outline(cp: int):
        return draw_glyph_recording(glyphs, cmap[cp])

    # Solid Powerline separators must cover a full rounded terminal cell.
    # Check the exported points so a side-bearing shift cannot open a seam.
    right, left = (record_to_skia_path(outline(cp)) for cp in (0xE0B0, 0xE0B2))
    assert {(0, DESCENDER), (0, ASCENDER)} <= set(right.points), path
    # Mirror the diagonals exactly. Only the flat right edge extends farther.
    mirrored = {(SEPARATOR_WIDTH - x, y) for x, y in right.points if (x, y) != (0, DESCENDER)}
    assert set(left.points) == mirrored | {(SOLID_EDGE, DESCENDER), (SOLID_EDGE, ASCENDER)}, path
    tip_x, tip_y = max(right.points)
    for size in range(10, 33):
        scale = size / font["head"].unitsPerEm
        width = round(CELL_WIDTH * scale)
        assert left.bounds[2] * scale >= width, (path, size)
        assert abs(tip_x * scale - width) < (0.01 if size == 13 else 1), (path, size)
        assert abs((tip_y - DESCENDER - CELL_HEIGHT/2) * scale) <= 0.25, (path, size)

    # At common terminal sizes, rounding the whole row and rounding its
    # ascent/descent separately should put the bar on the same pixel centre.
    _, bottom, _, top = rec_bounds_unsheared(outline(ord("|")))
    for size in range(10, 33):
        scale = size / font["head"].unitsPerEm
        ascent, descent = hhea.ascent * scale, -hhea.descent * scale
        mid = (bottom + top) * scale / 2
        # iTerm2 rounds the total height up and positions from the bottom.
        native = math.ceil(ascent + descent) / 2 - math.ceil(descent - 0.5)
        # Keep the precise 13/16 px targets. At other sizes allow for
        # separate row and baseline rounding, never an entire pixel.
        assert abs(mid - native) <= (0.125 if size in (13, 16) else 0.9), (path, size, mid, native)
        # xterm.js measures the row in CSS pixels. Check the distance
        # from the bottom to the baseline at both device pixel ratios.
        row = math.floor(ascent + 0.5) + math.floor(descent + 0.5)
        for dpr in (1, 2):
            center = row / 2 - math.floor(descent * dpr + 0.5) / dpr
            assert abs(mid - center) <= (0.125 if size in (13, 16) else 0.55), (
                path, size, dpr, mid, center)

    def edges(cp: int):
        pts = [pts[-1] for _, pts in outline(cp) if pts and pts[-1] is not None]
        left, right = box_overhang(cp)
        return (
            {y for x, y in pts if x == -left}, {y for x, y in pts if x == CELL_WIDTH + right},
            {x for x, y in pts if y == ASCENDER}, {x for x, y in pts if y == DESCENDER},
        )

    # Each solid arm (including rounded corners) must meet the same-weight
    # straight line exactly, including both strokes of a double border.
    horizontal = [set()] + [edges(ord(ch))[0] for ch in "─━═"]
    vertical = [set()] + [edges(ord(ch))[2] for ch in "│┃║"]
    for reference in (horizontal, vertical):
        assert [len(edge) for edge in reference] == [0, 2, 2, 4]
    for cp in range(0x2500, 0x2580):
        name = unicodedata.name(chr(cp))
        if "DASH" in name or "DIAGONAL" in name:
            continue
        l, r, u, d = parse_box_drawing_arms(name)
        assert edges(cp) == (horizontal[l], horizontal[r], vertical[u], vertical[d]), (
            f"{path.name}: U+{cp:04X} {chr(cp)} edge mismatch"
        )
    for k in range(1, 8):
        assert rec_bounds_unsheared(outline(0x2580 + k)) == (
            0, DESCENDER, CELL_WIDTH, DESCENDER + CELL_HEIGHT * k // 8
        ), f"{path.name}: incorrect {k}/8 block"
    assert rec_bounds_unsheared(outline(0x2588)) == (0, DESCENDER, SOLID_EDGE, ASCENDER)
    for i, ch in enumerate("░▒▓", 1):
        coverage = record_to_skia_path(outline(ord(ch))).area / (CELL_WIDTH * CELL_HEIGHT)
        assert abs(coverage - i / 4) < 0.001, (path, ch, coverage)


def _mark_pairs() -> list[str]:
    chars = [chr(cp) for cp in sorted(REPERTOIRE)]
    marks = [c for c in chars if unicodedata.category(c) == "Mn"]
    # Accented letters have separate stacking tests. Exercise mathematical
    # bases too, including negated operators with canonical decompositions.
    bases = [c for c in chars if accepts_mark(c)
             and (unicodedata.category(c) == "Sm" or len(unicodedata.normalize("NFD", c)) == 1)]
    return [c + mark for c in bases + ["◌"] for mark in marks]


def _composition_cases() -> list[str]:
    # Test both precomposed input and canonical decomposition, including
    # U+2001/U+2003 and stacked forms such as A + ring + acute.
    cases = set()
    for cp in REPERTOIRE:
        decomposed = unicodedata.normalize("NFD", chr(cp))
        if decomposed != chr(cp):
            cases.update((chr(cp), decomposed))
    for tone, letters in CAP_TONES.items():
        for ch in letters:
            cases.update((ch + tone, unicodedata.normalize("NFD", ch + tone)))
    return sorted(cases)


def _validate_coretext(files: list[Path]) -> None:
    """Use native shaping on Macs with the Swift tools already installed."""
    if sys.platform != "darwin" or not shutil.which("swift"):
        return
    if shutil.which("swift") == "/usr/bin/swift" and subprocess.run(
        ["xcode-select", "-p"], capture_output=True
    ).returncode:
        return
    pairs = _mark_pairs() + _composition_cases()
    cases = []
    for pair in pairs:
        left, right = SYMBOL_MARGINS.get(pair[0], (0, 0))
        cases.append(f"{min(left, 0)}\t{min(right, 0)}\t{pair}")
    subprocess.run(["swift", Path(__file__).with_name("validate_coretext.swift"),
                    str(UPM), str(CELL_WIDTH), str(DESCENDER), str(CELL_HEIGHT), *files],
                   input="\n".join(cases).encode(), check=True)
    print(f"  [PASS] Core Text: {len(pairs)} shaping cases per desktop font.")


def _validate_shaping(font: TTFont, path: Path, data: bytes) -> None:
    """Exercise positioning on letters, numbers and mathematical signs."""
    # A pair-positioning rule alone can pass HarfBuzz but trigger fallback
    # mark placement and a larger advance in Core Text.
    cmap = font.getBestCmap()
    attachments = [s for lookup in font["GPOS"].table.LookupList.Lookup if lookup.LookupType == 4
                   for s in lookup.SubTable]
    pairs = _mark_pairs()
    base_names = {cmap[ord(b)] for b, _ in pairs}
    for mark in {cmap[ord(m)] for _, m in pairs}:
        bases = {n for s in attachments if mark in s.MarkCoverage.glyphs for n in s.BaseCoverage.glyphs}
        assert base_names <= bases, (path, mark, base_names - bases)
    if not shutil.which("hb-shape"):
        return
    pairs.extend(_composition_cases())
    lines = subprocess.check_output(
        ["hb-shape", "--font-file=-", "--no-glyph-names", "--output-format=json",
         "--text=" + "\n".join(pairs)], input=data,
    ).splitlines()
    gs = font.getGlyphSet()
    shapes = {}
    for pair, line in zip(pairs, lines, strict=True):
        x = 0
        parts = []
        for g in json.loads(line):
            name = font.getGlyphName(g["g"])
            assert name != ".notdef", (path, pair)
            if pair.isspace():
                assert name == cmap[ord(pair)], (path, pair, name)
                x += g["ax"]
                continue
            if name not in shapes:
                shapes[name] = record_to_skia_path(draw_glyph_recording(gs, name))
            part = shapes[name].transform(translateX=x + g["dx"], translateY=g["dy"])
            l, b, r, t = part.bounds
            # Only the base glyph may project. Combining marks must stay in the cell.
            left, right = SYMBOL_MARGINS.get(pair[0], (0, 0)) if g["ax"] else (0, 0)
            assert min(0, left) <= l < r <= CELL_WIDTH-min(0, right) and DESCENDER <= b < t <= ASCENDER, (
                path, pair, name, part.bounds
            )
            parts.append(part)
            x += g["ax"]
        assert x == CELL_WIDTH, (path, pair, x)
        if pair in ("=\u0307", "+\u0307", "≡\u0307", "=\u0323"):
            _, dot = parts
            left, _, right, _ = dot.bounds
            assert abs((left + right) / 2 - HALF_CELL) <= 2, (path, pair, dot.bounds)
        # The horn, cedilla, ogonek and overlay strokes can touch the letter.
        if not any(ord(ch) in (0x31B, 0x327, 0x328, 0x337, 0x338) for ch in pair[1:]):
            for i, a in enumerate(parts):
                for b in parts[:i]:
                    overlap = pathops.op(a, b, pathops.PathOp.INTERSECTION)
                    assert overlap.area == 0, (path, pair, overlap.area)


def _validate_rendering(font: TTFont, path: Path) -> None:
    """Check mark placement and scan for gaps at adjacent terminal cell edges."""
    if path.suffix == ".woff2":
        # Decode in memory so the check also runs on FreeType without Brotli.
        with TTFont(path) as tt:
            tt.flavor = None
            decoded = BytesIO()
            tt.save(decoded)
            data = decoded.getvalue()
    else:
        data = path.read_bytes()

    _validate_shaping(font, path, data)
    validate_rendered_hints(font, path, data)
    vertical = "╭│╰ ╮│╯ ┌│└ ┐│┘ ┏┃┗ ┓┃┛ ╔║╚ ╗║╝ ╦║╩ ┬│┴ ┳┃┻ ┼│┼ ╬║╬ ╋┃╋ ███ │││ ┃┃┃ ║║║".split()
    horizontal = "╭─╮ ╰─╯ ┌─┐ └─┘ ┏━┓ ┗━┛ ╔═╗ ╚═╝ ╠═╣ ├─┤ ┣━┫ ┼─┼ ╬═╬ ╋━╋ ███ ─── ━━━ ═══".split()
    for size in range(10, 33):
        font = ImageFont.truetype(BytesIO(data), size)
        w, h = round(font.getlength("0")), font.font.height
        # Keep the intended open centre of double-line junctions out of the sample.
        for chars in vertical:
            mask = Image.new("L", (w, 3 * h))
            draw = ImageDraw.Draw(mask)
            for i, char in enumerate(chars):
                draw.text((0, i * h), char, font=font, fill=255)
            rows = mask.crop((0, h - 3, w, 2 * h + 3)).getprojection()[1]
            assert all(rows), f"{path.name} {size}px: vertical gap in {chars}"
        for chars in horizontal:
            mask = Image.new("L", (3 * w, h))
            ImageDraw.Draw(mask).text((0, 0), chars, font=font, fill=255)
            cols = mask.crop((w - 2, 0, 2 * w + 2, h)).getprojection()[0]
            assert all(cols), f"{path.name} {size}px: horizontal gap in {chars}"


def validate_compiled_fonts(outputs: list[tuple[StyleSpec, dict[str, Path]]]) -> None:
    print("\n=== Running Automated Monospace, Upright-Symbol & OpenType QA Suite ===")
    by_sub: dict[str, dict[str, Path]] = {}
    for style, paths in outputs:
        by_sub[style.subfamily] = paths
        for fmt in ("ttf", "otf", "woff2"):
            p = paths[fmt]
            f = TTFont(str(p))
            hmtx = f["hmtx"].metrics
            widths = sorted(set(w for w, _ in hmtx.values()))
            assert set(widths) <= {0, CELL_WIDTH}, f"{p.name}: Non-monospace widths: {widths}"
            assert f["post"].isFixedPitch == 1
            assert f["OS/2"].panose.bProportion == 9
            assert f["OS/2"].xAvgCharWidth == CELL_WIDTH
            assert f["OS/2"].usMaxContext == maxCtxFont(f), p
            assert f["hhea"].advanceWidthMax == CELL_WIDTH
            validate_repertoire(f)
            validate_hints(f, p)
            _validate_coding_glyphs(f, style, p)
            _validate_small_forms(f, style, p)
            _validate_optics(f, p)
            _validate_technical(f, p)
            _validate_terminal_grid(f, p)
            _validate_rendering(f, p)

            cmap = f.getBestCmap()
            for cp in range(0x20, 0x7F):
                assert cp in cmap and hmtx[cmap[cp]][0] == CELL_WIDTH
            for cp in range(0x2500, 0x25A0):
                assert cp in cmap and hmtx[cmap[cp]][0] == CELL_WIDTH

            if fmt == "otf":
                top = f["CFF "].cff.topDictIndex[0]
                assert top.FullName == f["name"].getDebugName(4), p
                charstrings = top.CharStrings
                pen = NullPen()
                for name, (advance, bearing) in hmtx.items():
                    cs = charstrings[name]
                    cs.draw(pen)
                    assert cs.width == advance, f"{p.name}: CFF width mismatch for {name}"
                    bounds = cs.calcBounds(charstrings)
                    assert bearing == (math.floor(bounds[0]) if bounds else 0), (p, name, bearing)

            if fmt in ("ttf", "otf") and shutil.which("fc-query"):
                res = subprocess.run(
                    ["fc-query", "--format=%{family} | %{style} | spacing=%{spacing}\n", str(p)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if res.returncode == 0 and res.stdout.strip():
                    line = res.stdout.strip()
                    print(f"  [PASS] {p.name:28s} -> {line} | widths={widths} | glyphs={len(f.getGlyphOrder())}")
                    assert "spacing=100" in line

    print(f"  [PASS] All styles and formats: exactly {len(REPERTOIRE)} Unicode code points.")
    print(f"  [PASS] Optical margins for {len(SYMBOL_MARGINS)} symbols and {MIN_SIDE_BEARING}-unit minimum for ordinary text.")
    print("  [PASS] FreeType: 8–32 ppem advances, 10–32 ppem dots, text and symbol pairs, block edges and shades.")
    if shutil.which("hb-shape"):
        print(f"  [PASS] HarfBuzz: {len(_mark_pairs())} mark pairs and {len(_composition_cases())} composition cases per font.")
    _validate_coretext([paths[fmt] for _, paths in outputs for fmt in ("ttf", "otf")])
    print("  [PASS] All formats: line metrics, box edges and 10–32 px terminal joins.")

    # Verify DejaVu-equivalent upright symbols in Italic == Regular and Bold Italic == Bold
    for up_sub, it_sub in (("Regular", "Italic"), ("Bold", "Bold Italic")):
        f_up = TTFont(str(by_sub[up_sub]["ttf"]))
        f_it = TTFont(str(by_sub[it_sub]["ttf"]))
        gs_up, gs_it = f_up.getGlyphSet(), f_it.getGlyphSet()
        cm_up, cm_it = f_up.getBestCmap(), f_it.getBestCmap()
        for cp in sorted(POWERLINE_CPS | {cp for cp in REPERTOIRE if is_upright_symbol_codepoint(cp)}):
            if cp in cm_up and cp in cm_it:
                rp1 = DecomposingRecordingPen(gs_up); gs_up[cm_up[cp]].draw(rp1)
                rp2 = DecomposingRecordingPen(gs_it); gs_it[cm_it[cp]].draw(rp2)
                assert rp1.value == rp2.value, f"{it_sub}: U+{cp:04X} ({chr(cp)}) was slanted instead of upright!"
        print(f"  [PASS] {it_sub:12s} upright operators & symbols match {up_sub} 100% bit-for-bit.")


def package_fonts(root: Path, outputs: list[tuple[StyleSpec, dict[str, Path]]], archive_zip: bool) -> None:
    dist = root / "dist"
    files = [font for _, paths in outputs for font in paths.values()]
    for source, name in (
        ("vendor/LICENSE.txt", "LICENSE.txt"),
        ("src/README.release.md", "README.md"),
        ("src/web/inter-mono.css", "inter-mono.css"),
        ("src/web/specimen.html", "specimen.html"),
    ):
        shutil.copyfile(root / source, dist / name)
        files.append(dist / name)

    if not archive_zip:
        return
    release = f"InterMono-v{RELEASE_VERSION}"
    with ZipFile(root / f"{release}.zip", "w", compression=ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, release / path.relative_to(dist))
    print(f"[OK] Packaged {release}.zip")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", action="store_true", help="Also write a release ZIP")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    outputs: list[tuple[StyleSpec, dict[str, Path]]] = []
    partner_paths: dict[bool, dict[str, pathops.Path]] = {}
    for style in STYLES:
        up_partner = partner_paths.get(style.is_bold) if style.is_italic else None
        paths, sk_paths = compile_style(root, style, upright_partner_paths=up_partner)
        if not style.is_italic:
            partner_paths[style.is_bold] = sk_paths
        outputs.append((style, paths))
    validate_compiled_fonts(outputs)
    package_fonts(root, outputs, args.zip)


if __name__ == "__main__":
    main()
