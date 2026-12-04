"""Script segmentation and exact glyph-coverage checking.

Two separate problems live here, both of which M0.3 got wrong by not addressing
them at all.

**Coverage.** Asking Pillow whether a font has a glyph does not work: FreeType
substitutes ``.notdef`` and renders a box with a perfectly ordinary bitmap, so a
missing glyph is indistinguishable from a present one by rendering alone. The
only honest answer comes from the font's own ``cmap`` table, so this module
parses it directly. There is no ``fontTools`` dependency; the format is stable
and the subset needed here is small (see :func:`font_coverage`).

**Segmentation.** A line like ``1995年 — Super Famicom`` cannot be rendered with
one face. The brand's Latin face has no kanji, and setting the whole line in a
Japanese face would silently replace brand typography with Noto's Latin design.
So text is split into runs by script and each run is drawn with the face
declared for it, with the runs sharing a baseline.

Neither function knows anything about the brand. That keeps this module
importable from both ``rendering`` and ``branding`` without a cycle.
"""

from __future__ import annotations

import struct
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from pathlib import Path


class Script(str, Enum):
    """The writing system a run of text belongs to, for face selection.

    Deliberately coarse. This is not a Unicode script property implementation;
    it is the smallest distinction that picks the right font file. ``NEUTRAL``
    covers characters that belong to whichever run they are adjacent to —
    spaces, digits, and punctuation shared between the scripts.
    """

    LATIN = "latin"
    JAPANESE = "japanese"
    NEUTRAL = "neutral"


#: Codepoint ranges set in the Japanese face.
#:
#: Includes the kana blocks, CJK ideographs (and the extension A block plus the
#: compatibility block, both of which occur in older game and anime titles),
#: CJK punctuation, and the halfwidth/fullwidth forms. Fullwidth Latin is here
#: deliberately: a fullwidth capital letter is a Japanese-typography character,
#: not a Latin one, and the brand's Latin face does not contain it.
_JAPANESE_RANGES: tuple[tuple[int, int], ...] = (
    (0x3000, 0x303F),  # CJK symbols and punctuation: 、。「」〜 and the ideographic space
    (0x3040, 0x309F),  # Hiragana
    (0x30A0, 0x30FF),  # Katakana, including the ー prolonged sound mark and ・
    (0x31F0, 0x31FF),  # Katakana phonetic extensions
    (0x3200, 0x32FF),  # Enclosed CJK letters and months
    (0x3400, 0x4DBF),  # CJK unified ideographs extension A
    (0x4E00, 0x9FFF),  # CJK unified ideographs
    (0xF900, 0xFAFF),  # CJK compatibility ideographs
    (0xFE30, 0xFE4F),  # CJK compatibility forms
    (0xFF00, 0xFFEF),  # Halfwidth and fullwidth forms
    (0x1B000, 0x1B16F),  # Kana supplement and extended
    (0x20000, 0x2FA1F),  # CJK extensions B-F and compatibility supplement
)

#: Characters that take the script of the run they sit in rather than carrying
#: one of their own. The em dash and the ellipsis are here because they occur in
#: both scripts and look wrong switching face mid-phrase.
_NEUTRAL_CHARACTERS = frozenset(
    {
        " ",
        "\t",
        "\u00a0",  # no-break space
        "\u2013",  # en dash
        "\u2014",  # em dash
        "\u2026",  # horizontal ellipsis
    }
)


def script_of(character: str) -> Script:
    """Classify a single character for face selection.

    **Digits are LATIN**, so ``1995年`` sets the figures in the brand's face and
    only the counter in the Japanese one. That is what the channel wants: the
    year is a brand element and Noto's figures are not the brand's. ASCII
    punctuation is ``NEUTRAL`` so a colon or a parenthesis never forces a face
    change on its own.
    """
    if len(character) != 1:
        raise ValueError(f"expected one character, got {len(character)}")

    codepoint = ord(character)
    for start, end in _JAPANESE_RANGES:
        if start <= codepoint <= end:
            return Script.JAPANESE
    if character in _NEUTRAL_CHARACTERS:
        return Script.NEUTRAL
    if character.isdigit():
        return Script.LATIN
    if codepoint < 0x80 and not character.isalpha():
        return Script.NEUTRAL
    return Script.LATIN


def contains_japanese(text: str) -> bool:
    """Whether any character in ``text`` needs the Japanese face."""
    return any(script_of(character) is Script.JAPANESE for character in text)


@dataclass(frozen=True)
class ScriptRun:
    """A maximal stretch of text drawn with one face."""

    text: str
    script: Script


def split_script_runs(text: str) -> list[ScriptRun]:
    """Split ``text`` into runs of a single script.

    Neutral characters join the run in progress, so ``Final Fantasy VI`` stays
    one Latin run and ``ファイナルファンタジーVI`` becomes two — the kana in the
    Japanese face, ``VI`` in the brand's Latin face, which is what a Japanese
    typesetter would do.

    A leading neutral stretch becomes ``LATIN``, because the Latin face is the
    brand's and an all-punctuation run should not pull in Noto.
    """
    if not text:
        return []

    runs: list[ScriptRun] = []
    current = ""
    current_script = Script.NEUTRAL

    for character in text:
        script = script_of(character)
        if script is Script.NEUTRAL or script is current_script:
            current += character
            continue
        if current and current_script is not Script.NEUTRAL:
            runs.append(ScriptRun(text=current, script=current_script))
            current = character
        else:
            # The run so far is only neutral characters; absorb them.
            current += character
        current_script = script

    if current:
        resolved = Script.LATIN if current_script is Script.NEUTRAL else current_script
        runs.append(ScriptRun(text=current, script=resolved))
    return runs


# --- Glyph coverage -------------------------------------------------------
#
# Only what is needed to answer "does this file have a glyph for this
# codepoint": the table directory, then cmap subtable formats 4, 6 and 12.
# Formats 0 and 2 are legacy single-byte and CJK-codepage encodings that no
# font vendored here uses, and are skipped rather than half-supported.

_SFNT_HEADER = struct.Struct(">IHHHH")
_TABLE_RECORD = struct.Struct(">4sIII")
_CMAP_HEADER = struct.Struct(">HH")
_ENCODING_RECORD = struct.Struct(">HHI")

#: Guard against a malformed or hostile font claiming an absurd coverage set.
_MAX_COVERED_CODEPOINTS = 400_000


def _read_table(data: bytes, tag: bytes) -> bytes | None:
    """Return the bytes of the ``tag`` table, or ``None`` if it is absent."""
    if len(data) < _SFNT_HEADER.size:
        return None
    version, num_tables, _, _, _ = _SFNT_HEADER.unpack_from(data, 0)
    if version == 0x74746366:  # 'ttcf' — a collection, whose first font we take
        if len(data) < 16:
            return None
        (first_offset,) = struct.unpack_from(">I", data, 12)
        return _read_table(data[first_offset:], tag) if first_offset < len(data) else None

    offset = _SFNT_HEADER.size
    for _ in range(num_tables):
        if offset + _TABLE_RECORD.size > len(data):
            return None
        record_tag, _, table_offset, length = _TABLE_RECORD.unpack_from(data, offset)
        offset += _TABLE_RECORD.size
        if record_tag == tag:
            end = table_offset + length
            return data[table_offset:end] if end <= len(data) else data[table_offset:]
    return None


def _parse_format_4(table: bytes, offset: int) -> Iterator[int]:
    (segment_count_times_two,) = struct.unpack_from(">H", table, offset + 6)
    segment_count = segment_count_times_two // 2
    end_codes_at = offset + 14
    start_codes_at = end_codes_at + segment_count_times_two + 2
    deltas_at = start_codes_at + segment_count_times_two
    range_offsets_at = deltas_at + segment_count_times_two

    for index in range(segment_count):
        (end_code,) = struct.unpack_from(">H", table, end_codes_at + index * 2)
        (start_code,) = struct.unpack_from(">H", table, start_codes_at + index * 2)
        (delta,) = struct.unpack_from(">h", table, deltas_at + index * 2)
        (range_offset,) = struct.unpack_from(">H", table, range_offsets_at + index * 2)
        if start_code > end_code or start_code == 0xFFFF:
            continue
        for codepoint in range(start_code, end_code + 1):
            if range_offset == 0:
                glyph = (codepoint + delta) & 0xFFFF
            else:
                # The spec's pointer arithmetic: the offset is relative to the
                # position of the idRangeOffset entry itself.
                at = range_offsets_at + index * 2 + range_offset + (codepoint - start_code) * 2
                if at + 2 > len(table):
                    continue
                (glyph,) = struct.unpack_from(">H", table, at)
                if glyph != 0:
                    glyph = (glyph + delta) & 0xFFFF
            if glyph != 0:
                yield codepoint


def _parse_format_6(table: bytes, offset: int) -> Iterator[int]:
    first_code, entry_count = struct.unpack_from(">HH", table, offset + 6)
    for index in range(entry_count):
        at = offset + 10 + index * 2
        if at + 2 > len(table):
            return
        (glyph,) = struct.unpack_from(">H", table, at)
        if glyph != 0:
            yield first_code + index


def _parse_format_12(table: bytes, offset: int) -> Iterator[int]:
    (group_count,) = struct.unpack_from(">I", table, offset + 12)
    for index in range(group_count):
        at = offset + 16 + index * 12
        if at + 12 > len(table):
            return
        start, end, start_glyph = struct.unpack_from(">III", table, at)
        if start > end or end - start > _MAX_COVERED_CODEPOINTS:
            continue
        for codepoint in range(start, end + 1):
            if start_glyph + (codepoint - start) != 0:
                yield codepoint


#: Encoding records worth reading, best first. A format-12 Unicode subtable
#: covers astral planes; the BMP-only ones are the common fallback.
_PREFERRED_ENCODINGS: tuple[tuple[int, int], ...] = (
    (3, 10),  # Windows, UCS-4
    (0, 6),  # Unicode, full repertoire
    (0, 4),  # Unicode, 2.0+ full
    (3, 1),  # Windows, BMP
    (0, 3),  # Unicode, 2.0+ BMP
    (0, 2),
    (0, 1),
    (0, 0),
)


@lru_cache(maxsize=32)
def font_coverage(path: Path) -> frozenset[int]:
    """Return the codepoints ``path`` actually has glyphs for.

    Parsed from the font's ``cmap`` table, because rendering cannot answer the
    question: FreeType draws ``.notdef`` for a missing glyph and the result is
    an ordinary bitmap. Every subtable the font offers is merged, so a font that
    splits its BMP and astral coverage is handled.

    Cached: these files are vendored and immutable, and a CJK cmap is tens of
    thousands of entries.

    Returns an empty set for a file with no usable ``cmap``, which callers must
    treat as "coverage unknown" rather than "covers nothing" — see
    :func:`uncovered_characters`.
    """
    try:
        data = path.read_bytes()
    except OSError:
        return frozenset()

    table = _read_table(data, b"cmap")
    if table is None or len(table) < _CMAP_HEADER.size:
        return frozenset()

    _, subtable_count = _CMAP_HEADER.unpack_from(table, 0)
    offsets: dict[tuple[int, int], int] = {}
    for index in range(subtable_count):
        at = _CMAP_HEADER.size + index * _ENCODING_RECORD.size
        if at + _ENCODING_RECORD.size > len(table):
            break
        platform, encoding, subtable_offset = _ENCODING_RECORD.unpack_from(table, at)
        offsets.setdefault((platform, encoding), subtable_offset)

    covered: set[int] = set()
    for key in _PREFERRED_ENCODINGS:
        offset = offsets.get(key)
        if offset is None or offset + 2 > len(table):
            continue
        (subtable_format,) = struct.unpack_from(">H", table, offset)
        try:
            if subtable_format == 4:
                covered.update(_parse_format_4(table, offset))
            elif subtable_format == 6:
                covered.update(_parse_format_6(table, offset))
            elif subtable_format == 12:
                covered.update(_parse_format_12(table, offset))
            else:
                continue
        except struct.error:  # pragma: no cover - truncated or malformed font
            continue
        if len(covered) > _MAX_COVERED_CODEPOINTS:
            break

    return frozenset(covered)


def uncovered_characters(text: str, path: Path | None) -> list[str]:
    """Return the distinct characters of ``text`` that ``path`` cannot render.

    Whitespace is excluded: it has no ink, and a font without a space glyph
    still advances correctly.

    ``path`` of ``None`` — Pillow's built-in bitmap face — and a font whose
    ``cmap`` could not be read both return an empty list. Neither is evidence
    that the text renders, so callers must not read an empty list as a
    guarantee; it means *this check* found nothing. The guarantee comes from
    the face being one of the vendored ones, whose coverage is known.
    """
    if path is None:
        return []
    covered = font_coverage(path)
    if not covered:
        return []
    seen: dict[str, None] = {}
    for character in text:
        if character.isspace() or ord(character) in covered:
            continue
        seen.setdefault(character, None)
    return list(seen)


def missing_for_text(
    text: str,
    *,
    latin_path: Path | None,
    japanese_path: Path | None = None,
) -> list[str]:
    """Characters of ``text`` that the face chosen for them cannot draw.

    Each run is judged against the face that will actually draw it, which for a
    Japanese run with no Japanese face means the Latin one — so an em dash
    sitting in a Japanese run is *not* reported, because the Latin face has it
    and the renderer will use that. Getting this wrong in either direction
    matters: the validator and the renderer must agree, or a timeline passes
    validation and then fails mid-render, or worse, the reverse.
    """
    missing: dict[str, None] = {}
    for run in split_script_runs(text):
        if run.script is Script.JAPANESE and japanese_path is not None:
            path = japanese_path
        else:
            path = latin_path
        for character in uncovered_characters(run.text, path):
            missing.setdefault(character, None)
    return list(missing)


# --- Name table -----------------------------------------------------------
#
# Read so the provenance record states versions taken from the font files
# themselves rather than versions somebody typed. The three families vendored
# in M0.3 had no recorded upstream version; this recovers it from the data.

_NAME_HEADER = struct.Struct(">HHH")
_NAME_RECORD = struct.Struct(">HHHHHH")

#: Name table identifiers worth reading.
NAME_FAMILY = 1
NAME_SUBFAMILY = 2
NAME_UNIQUE_ID = 3
NAME_FULL = 4
NAME_VERSION = 5


def font_names(path: Path) -> dict[int, str]:
    """Return the font's ``name`` table entries, keyed by name identifier.

    Prefers the Windows Unicode records and falls back to Macintosh Roman,
    which between them cover every font vendored here. Returns an empty mapping
    for a file with no readable ``name`` table rather than raising, because a
    missing version is a reporting gap, not a rendering failure.
    """
    try:
        data = path.read_bytes()
    except OSError:
        return {}

    table = _read_table(data, b"name")
    if table is None or len(table) < _NAME_HEADER.size:
        return {}

    _, count, storage_offset = _NAME_HEADER.unpack_from(table, 0)
    names: dict[int, str] = {}
    best_platform: dict[int, int] = {}

    for index in range(count):
        at = _NAME_HEADER.size + index * _NAME_RECORD.size
        if at + _NAME_RECORD.size > len(table):
            break
        platform, encoding, _, name_id, length, offset = _NAME_RECORD.unpack_from(table, at)
        start = storage_offset + offset
        raw = table[start : start + length]
        if not raw:
            continue

        if platform == 3:  # Windows: UTF-16BE
            try:
                value = raw.decode("utf-16-be")
            except UnicodeDecodeError:  # pragma: no cover - malformed record
                continue
            priority = 2
        elif platform == 1 and encoding == 0:  # Macintosh Roman
            value = raw.decode("mac-roman", errors="replace")
            priority = 1
        else:
            continue

        if priority >= best_platform.get(name_id, 0):
            best_platform[name_id] = priority
            names[name_id] = value.strip()

    return names


def font_version(path: Path) -> str | None:
    """The font's own version string, or ``None`` if it declares none."""
    return font_names(path).get(NAME_VERSION)
