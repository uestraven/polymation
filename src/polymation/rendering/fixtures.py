"""Programmatic generation of original fixture media.

Everything produced here is generated from code in this repository: solid
fills, geometric primitives, text drawn with locally installed fonts, and a
synthesised sine tone. No third-party artwork, game footage, anime footage,
commercial music or downloaded asset is used or required, and nothing here
touches the network.
"""

from __future__ import annotations

import math
import struct
import wave
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from polymation.config.channel import ChannelBrand

#: The vendored brand fonts, searched first so a render uses the brand faces
#: wherever the package is installed — not only on a machine that happens to
#: have them installed system-wide. Computed rather than imported from
#: `polymation.branding.typography`, which imports this module (cycle).
VENDORED_FONT_ROOT = Path(__file__).parent.parent / "branding" / "fonts"

#: Directories searched for installed TrueType/OpenType fonts, in priority
#: order.
FONT_SEARCH_DIRECTORIES: tuple[Path, ...] = (
    VENDORED_FONT_ROOT,
    Path("/usr/share/fonts"),
    Path("/usr/local/share/fonts"),
    Path("/usr/share/fonts/truetype"),
    Path.home() / ".fonts",
    Path.home() / ".local/share/fonts",
    Path("/Library/Fonts"),
    Path("/System/Library/Fonts"),
)

FONT_EXTENSIONS = frozenset({".ttf", ".otf", ".ttc"})

#: Substitute families tried, in order, when a requested family is absent.
#:
#: Chosen for glyph coverage rather than for looks: all of these carry Latin-1,
#: Greek and Cyrillic plus common punctuation such as the em dash, which
#: Pillow's built-in face lacks. A substitute is always reported as a fallback —
#: it is never treated as the brand font. None of these covers CJK; see
#: docs/DEVELOPMENT_STATUS.md for that limitation.
FALLBACK_FONT_FAMILIES: tuple[str, ...] = (
    "DejaVuSans",
    "NotoSans-Regular",
    "LiberationSans-Regular",
    "NimbusSans-Regular",
    "FreeSans",
)

#: Output specification for the technical demonstration.
DEMO_WIDTH = 1920
DEMO_HEIGHT = 1080
DEMO_FPS = 30
DEMO_AUDIO_SAMPLE_RATE = 48_000
DEMO_AUDIO_CHANNELS = 2
DEMO_AUDIO_SAMPLE_WIDTH_BYTES = 2

#: The 4:3 test image is deliberately *not* 16:9, to prove the renderer fits
#: archival aspect ratios into the output frame without distorting them.
TEST_IMAGE_WIDTH = 640
TEST_IMAGE_HEIGHT = 480

#: Peak amplitude of the synthetic tone as a fraction of full scale. Kept low so
#: the fixture is audible but quiet.
TONE_PEAK_AMPLITUDE = 0.08

#: Frequencies of the two-note original test signal, in hertz.
TONE_FREQUENCIES_HZ: tuple[float, ...] = (196.0, 261.63, 196.0)


@dataclass(frozen=True)
class FontResolution:
    """Which font was actually used for a piece of text, and whether it is the
    brand font or a fallback.

    The distinction is recorded explicitly so no render can claim brand fidelity
    while silently substituting a different typeface.
    """

    requested_family: str
    path: Path | None
    is_fallback: bool

    @property
    def description(self) -> str:
        """Human-readable summary for CLI output and render reports."""
        if self.path is None:
            return f"{self.requested_family} -> Pillow built-in fallback (NOT the brand font)"
        if self.is_fallback:
            return f"{self.requested_family} -> {self.path.name} (fallback, NOT the brand font)"
        return f"{self.requested_family} -> {self.path}"


def _normalise(name: str) -> str:
    return "".join(character for character in name.lower() if character.isalnum())


#: Style suffixes that mark a weight or slant we do not want to pick by
#: accident. A bare substring match on "dejavusans" otherwise happily returns
#: DejaVuSans-Bold, so body text silently comes out bold.
_UNWANTED_STYLE_TOKENS: tuple[str, ...] = (
    "bold",
    "italic",
    "oblique",
    "light",
    "thin",
    "black",
    "heavy",
    "medium",
    "semibold",
    "extrabold",
    "condensed",
    "narrow",
    "mono",
)


def _match_rank(stem_normalised: str, target: str) -> tuple[int, int]:
    """Sort key for a candidate font stem. Lower is better.

    Ranks an exact match first, then a plain "regular" variant, then any
    unstyled match, and only then a styled one — so the regular weight wins
    over the bold weight of the same family.
    """
    if stem_normalised == target:
        tier = 0
    elif stem_normalised == f"{target}regular":
        tier = 1
    elif not any(token in stem_normalised for token in _UNWANTED_STYLE_TOKENS):
        tier = 2
    else:
        tier = 3
    # Shorter stems are closer to the plain family name.
    return (tier, len(stem_normalised))


def find_font_file(family: str) -> Path | None:
    """Return the path of an installed font file matching ``family``, or ``None``.

    When several files match, the regular weight is preferred over styled
    variants; see :func:`_match_rank`.
    """
    target = _normalise(family)
    if not target:
        return None

    best: tuple[tuple[int, int], Path] | None = None

    for directory in FONT_SEARCH_DIRECTORIES:
        if not directory.is_dir():
            continue
        try:
            candidates = sorted(directory.rglob("*"))
        except OSError:
            continue
        for candidate in candidates:
            if candidate.suffix.lower() not in FONT_EXTENSIONS:
                continue
            stem = _normalise(candidate.stem)
            if target not in stem:
                continue
            rank = _match_rank(stem, target)
            if best is None or rank < best[0]:
                best = (rank, candidate)

    return None if best is None else best[1]


def resolve_font(family: str) -> FontResolution:
    """Resolve ``family`` to a usable font file, reporting fallback honestly.

    Resolution order:

    1. the requested family;
    2. each entry of :data:`FALLBACK_FONT_FAMILIES`, in order;
    3. nothing — the caller gets ``path=None`` and
       :func:`load_font` uses Pillow's built-in face.

    Step 2 exists for glyph coverage, not for appearance. Pillow's built-in face
    carries little beyond ASCII, so an em dash, an accented vowel or a Japanese
    title renders as a tofu box. DejaVu Sans and friends cover Latin-1, Greek
    and Cyrillic, which materially improves text that a channel about Japanese
    media will actually need.

    A substitute is **always** reported as a fallback. ``is_fallback`` stays
    true and :attr:`FontResolution.description` still says "NOT the brand font",
    so a wider substitute never implies brand fidelity.
    """
    found = find_font_file(family)
    if found is not None:
        return FontResolution(requested_family=family, path=found, is_fallback=False)

    for candidate_family in FALLBACK_FONT_FAMILIES:
        if _normalise(candidate_family) == _normalise(family):
            continue
        candidate = find_font_file(candidate_family)
        if candidate is not None:
            return FontResolution(requested_family=family, path=candidate, is_fallback=True)

    return FontResolution(requested_family=family, path=None, is_fallback=True)


def load_font(resolution: FontResolution, size: int) -> ImageFont.FreeTypeFont:
    """Load a Pillow font at ``size`` for ``resolution``.

    Falls back to Pillow's bundled font when the requested family is absent. The
    fallback is recorded in ``resolution``, never hidden.
    """
    if resolution.path is not None:
        try:
            return ImageFont.truetype(str(resolution.path), size=size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def brand_font_report(brand: ChannelBrand) -> list[FontResolution]:
    """Resolve every font the brand proposes, for diagnostics."""
    return [resolve_font(font.family) for font in brand.typography.proposed_fonts]


def _draw_centred_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    *,
    centre_x: int,
    centre_y: int,
    fill: tuple[int, int, int],
) -> None:
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    width = right - left
    height = bottom - top
    draw.text(
        (centre_x - width / 2 - left, centre_y - height / 2 - top),
        text,
        font=font,
        fill=fill,
    )


def _role_rgb(brand: ChannelBrand, role: str) -> tuple[int, int, int]:
    """A colour role as an ``(r, g, b)`` tuple.

    Fixtures ask for roles rather than colour names so they render in whatever
    brand is loaded — including a customer's. Before M0.3.2 they named
    Polymation's colours directly, which meant the test fixtures only worked
    for one channel.
    """
    return brand.palette.as_rgb(brand.color_roles[role])


def generate_title_card(
    path: Path,
    brand: ChannelBrand,
    *,
    primary_font: FontResolution,
    accent_font: FontResolution,
) -> Path:
    """Draw the title card: the primary surface, with text and accent type."""
    background = _role_rgb(brand, "surface_primary")
    title_colour = _role_rgb(brand, "text_primary")
    accent_colour = _role_rgb(brand, "accent_secondary")

    image = Image.new("RGB", (DEMO_WIDTH, DEMO_HEIGHT), background)
    draw = ImageDraw.Draw(image)

    title = load_font(primary_font, 150)
    tagline = load_font(accent_font, 54)

    _draw_centred_text(
        draw,
        brand.name.upper(),
        title,
        centre_x=DEMO_WIDTH // 2,
        centre_y=int(DEMO_HEIGHT * 0.42),
        fill=title_colour,
    )

    # Thin accent rule beneath the wordmark.
    rule_half_width = int(DEMO_WIDTH * 0.19)
    rule_y = int(DEMO_HEIGHT * 0.545)
    draw.rectangle(
        [
            (DEMO_WIDTH // 2 - rule_half_width, rule_y),
            (DEMO_WIDTH // 2 + rule_half_width, rule_y + 4),
        ],
        fill=accent_colour,
    )

    _draw_centred_text(
        draw,
        brand.tagline,
        tagline,
        centre_x=DEMO_WIDTH // 2,
        centre_y=int(DEMO_HEIGHT * 0.62),
        fill=accent_colour,
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG")
    return path


def generate_test_pattern(path: Path, brand: ChannelBrand) -> Path:
    """Draw an original 4:3 geometric test pattern.

    Pixel-art-inspired construction: a coarse checkerboard, palette colour bars,
    concentric frames and centre crosshairs. All geometry, no imagery.
    """
    surface = _role_rgb(brand, "surface_primary")
    accent_warm = _role_rgb(brand, "accent_tertiary")
    ink = _role_rgb(brand, "text_primary")
    accent_loud = _role_rgb(brand, "accent_primary")

    image = Image.new("RGB", (TEST_IMAGE_WIDTH, TEST_IMAGE_HEIGHT), surface)
    draw = ImageDraw.Draw(image)

    centre_x = TEST_IMAGE_WIDTH // 2
    centre_y = TEST_IMAGE_HEIGHT // 2

    # Band 1 — coarse 32px checkerboard across the top, reads as pixel blocks.
    cell = 32
    checker_bottom = cell * 4
    for row in range(0, checker_bottom, cell):
        for column in range(0, TEST_IMAGE_WIDTH, cell):
            if ((row // cell) + (column // cell)) % 2 == 0:
                draw.rectangle(
                    [(column, row), (column + cell - 1, row + cell - 1)], fill=accent_warm
                )

    # Band 3 — palette colour bars across the bottom.
    bar_height = 96
    bar_top = TEST_IMAGE_HEIGHT - bar_height
    bars = (accent_warm, ink, accent_loud, surface)
    bar_width = TEST_IMAGE_WIDTH // len(bars)
    for index, colour in enumerate(bars):
        right = (index + 1) * bar_width - 1 if index < len(bars) - 1 else TEST_IMAGE_WIDTH - 1
        draw.rectangle([(index * bar_width, bar_top), (right, TEST_IMAGE_HEIGHT - 1)], fill=colour)
    draw.line([(0, bar_top), (TEST_IMAGE_WIDTH, bar_top)], fill=ink, width=2)

    # Band 2, centre — concentric *squares*. Squares are the useful geometry
    # here: any horizontal or vertical stretch anywhere in the pipeline shows up
    # immediately as a rectangle.
    for index, half in enumerate((40, 68, 96)):
        draw.rectangle(
            [(centre_x - half, centre_y - half), (centre_x + half, centre_y + half)],
            outline=ink if index % 2 == 0 else accent_warm,
            width=3,
        )

    # Centre crosshair, confined to the middle band so it does not cut the bars.
    crosshair_half = 120
    draw.line(
        [(centre_x, centre_y - crosshair_half), (centre_x, centre_y + crosshair_half)],
        fill=accent_loud,
        width=2,
    )
    draw.line(
        [(centre_x - crosshair_half, centre_y), (centre_x + crosshair_half, centre_y)],
        fill=accent_loud,
        width=2,
    )

    # Corner markers: equal-sided brackets, so cropping or padding is obvious.
    bracket = 40
    for corner_x, corner_y, step_x, step_y in (
        (0, 0, 1, 1),
        (TEST_IMAGE_WIDTH - 1, 0, -1, 1),
        (0, TEST_IMAGE_HEIGHT - 1, 1, -1),
        (TEST_IMAGE_WIDTH - 1, TEST_IMAGE_HEIGHT - 1, -1, -1),
    ):
        draw.line(
            [(corner_x, corner_y), (corner_x + step_x * bracket, corner_y)],
            fill=accent_loud,
            width=4,
        )
        draw.line(
            [(corner_x, corner_y), (corner_x, corner_y + step_y * bracket)],
            fill=accent_loud,
            width=4,
        )

    # Single outer frame, one pixel in from each edge.
    draw.rectangle([(1, 1), (TEST_IMAGE_WIDTH - 2, TEST_IMAGE_HEIGHT - 2)], outline=ink, width=2)

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG")
    return path


def generate_closing_card(
    path: Path,
    brand: ChannelBrand,
    *,
    primary_font: FontResolution,
    headline: str = "TECHNICAL DEMONSTRATION",
    # ASCII only: Pillow's fallback font has no glyph for an em dash, and a
    # missing glyph renders as a tofu box.
    subline: str = "Original synthetic fixtures - not a channel intro",
) -> Path:
    """Draw the closing graphic: type on the primary surface with an accent edge."""
    background = _role_rgb(brand, "surface_primary")
    accent_loud = _role_rgb(brand, "accent_primary")
    ink = _role_rgb(brand, "text_primary")

    image = Image.new("RGB", (DEMO_WIDTH, DEMO_HEIGHT), background)
    draw = ImageDraw.Draw(image)

    # Vermilion accent block down the left edge.
    draw.rectangle([(0, 0), (int(DEMO_WIDTH * 0.035), DEMO_HEIGHT)], fill=accent_loud)

    headline_font = load_font(primary_font, 88)
    subline_font = load_font(primary_font, 40)

    _draw_centred_text(
        draw,
        headline,
        headline_font,
        centre_x=DEMO_WIDTH // 2,
        centre_y=int(DEMO_HEIGHT * 0.46),
        fill=ink,
    )
    _draw_centred_text(
        draw,
        subline,
        subline_font,
        centre_x=DEMO_WIDTH // 2,
        centre_y=int(DEMO_HEIGHT * 0.58),
        fill=accent_loud,
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG")
    return path


def generate_tone(
    path: Path,
    *,
    duration_seconds: float,
    sample_rate: int = DEMO_AUDIO_SAMPLE_RATE,
    peak_amplitude: float = TONE_PEAK_AMPLITUDE,
    frequencies_hz: tuple[float, ...] = TONE_FREQUENCIES_HZ,
) -> Path:
    """Synthesise an original, quiet audio test signal as a 16-bit stereo WAV.

    One sine note per entry in ``frequencies_hz``, each with a short raised-cosine
    fade so there are no clicks at the joins. Generated entirely from arithmetic:
    no sample library, no recording, no downloaded audio.
    """
    if duration_seconds <= 0:
        raise ValueError("duration_seconds must be positive")
    if not 0 < peak_amplitude <= 1:
        raise ValueError("peak_amplitude must be in (0, 1]")
    if not frequencies_hz:
        raise ValueError("at least one frequency is required")

    total_frames = round(duration_seconds * sample_rate)
    note_frames = total_frames // len(frequencies_hz)
    fade_frames = max(1, int(sample_rate * 0.05))
    full_scale = 2 ** (8 * DEMO_AUDIO_SAMPLE_WIDTH_BYTES - 1) - 1

    samples = bytearray()
    for index in range(total_frames):
        note_index = min(index // note_frames, len(frequencies_hz) - 1)
        frequency = frequencies_hz[note_index]
        position_in_note = index - note_index * note_frames

        envelope = 1.0
        if position_in_note < fade_frames:
            envelope = 0.5 * (1 - math.cos(math.pi * position_in_note / fade_frames))
        remaining = note_frames - position_in_note
        if remaining < fade_frames:
            envelope = min(envelope, 0.5 * (1 - math.cos(math.pi * remaining / fade_frames)))

        value = math.sin(2 * math.pi * frequency * index / sample_rate)
        scaled = int(value * envelope * peak_amplitude * full_scale)
        samples += struct.pack("<hh", scaled, scaled)

    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(DEMO_AUDIO_CHANNELS)
        handle.setsampwidth(DEMO_AUDIO_SAMPLE_WIDTH_BYTES)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(samples))

    return path
