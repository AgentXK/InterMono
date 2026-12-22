"""Inter Mono's compact core and selected technical characters.

The four pairs of static TTFs have the same cmap intersection. Pin that
intersection here so a build needs neither installed fonts nor previous ZIPs.
No outlines, aliases or substitutions are imported from the reference face.
"""
from fontTools import subset
from fontTools.ttLib import TTFont


_RANGES = """
0020-007E 00A0-00AC 00AE-0131 0134-0148 014A-017F 018F-0190 0192 019B 01A0-01A1 01AF-01B0
01CD-01CE 01D0 01D2 01D4 01D6 01D8 01DA 01DC 01E6-01E7 01EA-01EB 01F4-01F5 01FC-01FF
0218-021B 0232-0233 0237 0259 02B9-02BA 02BC 02C6-02C7 02C9 02D8-02DD 02F3 02F7 0300-0304
0306-030A 030C 030F 031B 0323 0326-0328 0337-0338 0374-0375 037E 0384-038A 038C 038E-03A1
03A3-03CF 03D5-03D7 0401-040C 040E-044F 0451-045C 045E-045F 0490-0493 049A-049B 04A2-04A3
04AE-04B1 04B6-04B7 04BA-04BB 04D8-04D9 04DC-04DF 04E4-04E9 04F4-04F5 1E80-1E85 1E9E
1EA0-1EF9 2001 200B 2010 2013-2014 2016 2018-2022 2024 2026 2030 2032-2034 2039-203A
203C-203F 2044-2046 2070 2074-207A 207C 2080-2089 20AB-20AC 20AE 20B4 20BD 20BF 2113 2116
2122 212E 2190-2199 21A9-21AA 21D0 21D2 21D4 21DE-21DF 21E5 21E7 21EA 2202 2205-2206 220F
2211-2212 221A 221E 222B 2236 2248 2260 2264-2265 2295-2298 2303-2305 2318 2325-2326 232B
238B 23CE 2423 2500-25A1 25AA 25B2-25B3 25B6-25B7 25BA-25BD 25C0-25C1 25C4-25C7 25CA-25CB
25CF 25E6 25EF 26A0 2713 2717 27F5-27F7 E0A0-E0A2 E0B0-E0B3 FEFF
"""


def _expand(ranges: str) -> frozenset[int]:
    codes = set()
    for token in ranges.split():
        first, _, last = token.partition("-")
        codes.update(range(int(first, 16), int(last or first, 16) + 1))
    return frozenset(codes)


CORE = _expand(_RANGES)
# Keep an explicit list of additions from Inter's four styles so we do
# not re-enable entire Unicode blocks or private aliases.
RESTORED = {
    "Latin case pairs": "ɛƑ",
    "Pinyin": "ǏǑǓǕǗǙǛḾḿǸǹ",
    "Stacked accents": "ǺǻḔḕḖḗṐṑṒṓ",
    "Canonical spaces": "\u2003",
    "Superscript letters": "ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ",
    "Subscript letters": "ₐₑₒₓₔₕₖₗₘₙₚₛₜᵢᵣᵤᵥⱼ",
    "Script operators": "⁻⁽⁾₊₋₌₍₎",
    "Punctuation and spacing": "‑‒‣‥‱※\u2007\u202f",
    "Units": "℃℉ΩKÅ",
    "Fractions": "⅓⅔⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞",
    "Arrows and keys": "↰↱↳↴↵↺↻⇤⟸⟹⟺⤓⌧⎇⏏",
    "Status and math": "▢★☆⬤⨸",
    "Currency": "₩₹₺₪₱฿",
}
SCRIPT_LETTERS = RESTORED["Superscript letters"] + RESTORED["Subscript letters"]
STATUS_SIGNS = "❯❮✔✘≡☐☑☒▸▹◂◃◉◎✕✖\uFFFD◌"
MATH_SIGNS = "∈∉∩∪⊂⊃⊆⊇∀∃∧∨⊤⊥∇∝∓∘⋅∗≪≫≃≅≢⌈⌉⌊⌋⟨⟩⋯⋮⋰⋱"
EXTRA_ARROWS = "⇠⇡⇢⇣⇑⇓⇕↲↤↦⇄⇆"
BRAILLE = range(0x2800, 0x2900)
ADDITIONS = frozenset(map(ord, STATUS_SIGNS + MATH_SIGNS + EXTRA_ARROWS)).union(BRAILLE)
# Inter has the spacing double acute but no separate combining character.
REPERTOIRE = CORE.union(map(ord, "".join(RESTORED.values())), ADDITIONS, {0x030B})
assert len(CORE) == 986 and len(ADDITIONS) == 321 and len(REPERTOIRE) == 1434


def restrict_repertoire(font: TTFont) -> None:
    """Prune unused glyphs and layout rules after resolving composites and Powerline."""
    options = subset.Options(
        glyph_names=True, notdef_outline=True, name_IDs=["*"], name_languages=["*"],
        name_legacy=True, layout_features=["mark", "mkmk"], layout_closure=False, ignore_missing_unicodes=False,
        bidi_closure=False,
    )
    sub = subset.Subsetter(options=options)
    sub.populate(unicodes=REPERTOIRE)
    sub.subset(font)
    font["OS/2"].recalcUnicodeRanges(font)
    font["OS/2"].recalcCodePageRanges(font)


def validate_repertoire(font: TTFont) -> None:
    cmap = font.getBestCmap()
    assert cmap.keys() == REPERTOIRE, sorted(cmap.keys() ^ REPERTOIRE)
    # All remaining characters are in the BMP, so the Unicode and Windows
    # subtables should expose the same characters with identical glyph names.
    for table in font["cmap"].tables:
        assert table.isUnicode() and table.cmap == cmap
    assert font["OS/2"].usFirstCharIndex == min(REPERTOIRE)
    assert font["OS/2"].usLastCharIndex == max(REPERTOIRE)
    # A Unicode form such as ⁰ has its own cmap entry. The only unencoded
    # glyph in the shipped fonts must be the required missing-glyph box.
    assert set(font.getGlyphOrder()) == set(cmap.values()) | {".notdef"}
    assert "GSUB" not in font
    assert {r.FeatureTag for r in font["GPOS"].table.FeatureList.FeatureRecord} == {"mark", "mkmk"}
    assert not any(n.nameID >= 256 for n in font["name"].names)
