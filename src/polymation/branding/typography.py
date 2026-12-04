"""Typography: resolved font faces and a profile-relative type scale.

Two problems this module closes, both carried over from M0.2.

**The font dependency is now resolved.** The three families the brand proposes
are vendored under ``fonts/``, inside the package, so they install with it and
are present in CI and on any machine that has the package at all. Before this,
every rendered glyph was a DejaVu substitute and the tooling had to say so on
every render. ``resolve_face`` now finds a real brand face first, and
``FontResolution.is_fallback`` is false for it — the honesty machinery stays,
but it finally has nothing to report for the brand families.

**Sizes are relative, not absolute.** M0.2 styles carried ``font_size_px``,
which silently meant "pixels at whatever resolution this renders at". A 48px
title is readable at 1920x1080 and cramped at 960x540. The scale here is
defined in units of frame height, so a role's size is the same *proportion* of
the frame in both profiles, and preview is a faithful stand-in for final.

All font files here are licensed SIL OFL 1.1, which permits redistribution;
each family directory carries its own ``OFL.txt``. See docs/DECISIONS.md D-020.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from polymation.config.channel import ChannelBrand

#: Directory holding the vendored brand fonts, inside the package so it travels
#: with an installed wheel rather than depending on the source tree.
VENDORED_FONT_ROOT = Path(__file__).parent / "fonts"

#: License filename every vendored family must carry. OFL 1.1 requires the
#: license accompany the font; a family without it is a packaging bug, and
#: :func:`audit_vendored_fonts` fails on it.
LICENSE_FILENAME = "OFL.txt"

#: Font files, by family name as the brand refers to it, then by weight.
#: Explicit rather than globbed so a missing file is an error with a name
#: attached instead of a silent fallback.
VENDORED_FACES: dict[str, dict[str, str]] = {
    "Space Grotesk": {
        "regular": "space-grotesk/SpaceGrotesk-Regular.otf",
        "medium": "space-grotesk/SpaceGrotesk-Medium.otf",
        "bold": "space-grotesk/SpaceGrotesk-Bold.otf",
    },
    "IBM Plex Serif": {
        "regular": "ibm-plex-serif/IBMPlexSerif-Regular.otf",
        "medium": "ibm-plex-serif/IBMPlexSerif-SemiBold.otf",
        "bold": "ibm-plex-serif/IBMPlexSerif-SemiBold.otf",
    },
    "Silkscreen": {
        "regular": "silkscreen/Silkscreen-Regular.ttf",
        "medium": "silkscreen/Silkscreen-Bold.ttf",
        "bold": "silkscreen/Silkscreen-Bold.ttf",
    },
    # Japanese companions. Weights mirror the Latin families they pair with, so
    # a Japanese title is set at the same weight as the Latin one beside it.
    "Noto Sans JP": {
        "regular": "noto-sans-jp/NotoSansJP-Regular.otf",
        "medium": "noto-sans-jp/NotoSansJP-Medium.otf",
        "bold": "noto-sans-jp/NotoSansJP-Bold.otf",
    },
    # Only the regular weight is vendored, because only the quote and
    # attribution roles use the secondary family and both are regular. A bold
    # Japanese serif is deliberately *not* mapped onto the regular file: that
    # would be a silent substitution, and it would fail the CI fallback gate
    # loudly instead, which is the behaviour we want.
    "Noto Serif JP": {
        "regular": "noto-serif-jp/NotoSerifJP-Regular.otf",
    },
}

#: Families that carry Japanese coverage, for audits and reports.
JAPANESE_FAMILIES: frozenset[str] = frozenset({"Noto Sans JP", "Noto Serif JP"})


class Weight(str, Enum):
    """The weights the brand uses. Deliberately three, not nine."""

    REGULAR = "regular"
    MEDIUM = "medium"
    BOLD = "bold"


class TypeRole(str, Enum):
    """What a piece of text is *for*, rather than how big it is.

    Templates ask for a role; the scale decides the size. That is what keeps
    typography consistent across cards instead of each one picking a number.
    """

    WORDMARK = "wordmark"
    TITLE = "title"
    SUBTITLE = "subtitle"
    LOWER_THIRD = "lower_third"
    LOWER_THIRD_SUB = "lower_third_sub"
    QUOTE = "quote"
    ATTRIBUTION = "attribution"
    BODY = "body"
    LABEL = "label"
    CAPTION = "caption"
    FOOTNOTE = "footnote"


@dataclass(frozen=True)
class TypeSpec:
    """One role's typography, in frame-relative units."""

    role: TypeRole
    #: Cap height as a fraction of frame height. Resolution-independent.
    size_fraction: float
    weight: Weight
    #: Which brand family: "primary" (sans), "secondary" (serif), "accent".
    family_role: str
    #: Line spacing as a multiple of the font size.
    line_spacing: float = 0.35
    #: Letter tracking hint, retained for future use by the renderer.
    tracking: float = 0.0
    uppercase: bool = False

    def size_px(self, frame_height: int) -> int:
        """Pixel size for this role at ``frame_height``."""
        return max(8, round(self.size_fraction * frame_height))

    def line_spacing_px(self, frame_height: int) -> int:
        """Pixel line spacing for this role at ``frame_height``."""
        return max(0, round(self.size_px(frame_height) * self.line_spacing))


#: The channel's type scale.
#:
#: **Rescaled in M0.3.2.** The owner rejected the previous direction as dull and
#: restrained, and the type was a large part of why: a title at 0.072 of frame
#: height is a conference-slide heading, not an entertainment title. Titles are
#: now 0.112 — roughly 55% larger — set bold rather than medium and tracked
#: tight, so a card reads as a statement instead of a caption.
#:
#: Supporting roles grew less, which widens the *contrast* between a title and
#: everything around it. That hierarchy is what makes a composition feel
#: confident; scaling everything equally would just produce a crowded slide.
#:
#: Ratios still keep roles distinct at 1080p and legible at 540p: a caption at
#: 0.0340 is 37px at 1080 and 18px at 540, above the 2.2% floor.
TYPE_SCALE: dict[TypeRole, TypeSpec] = {
    # Set type standing in for artwork, so deliberately large and tightly
    # tracked rather than decorated.
    TypeRole.WORDMARK: TypeSpec(
        TypeRole.WORDMARK, 0.1550, Weight.BOLD, "primary", 0.18, -0.01, uppercase=True
    ),
    # Bold, not medium: the single biggest change in this scale.
    TypeRole.TITLE: TypeSpec(TypeRole.TITLE, 0.1120, Weight.BOLD, "primary", 0.20, -0.015),
    TypeRole.SUBTITLE: TypeSpec(TypeRole.SUBTITLE, 0.0480, Weight.MEDIUM, "primary", 0.30),
    TypeRole.LOWER_THIRD: TypeSpec(TypeRole.LOWER_THIRD, 0.0560, Weight.BOLD, "primary", 0.24),
    TypeRole.LOWER_THIRD_SUB: TypeSpec(
        TypeRole.LOWER_THIRD_SUB, 0.0330, Weight.REGULAR, "primary", 0.30
    ),
    # Quotes stay serif and stay restrained: a pull quote that shouts competes
    # with the words in it.
    TypeRole.QUOTE: TypeSpec(TypeRole.QUOTE, 0.0640, Weight.REGULAR, "secondary", 0.32),
    TypeRole.ATTRIBUTION: TypeSpec(TypeRole.ATTRIBUTION, 0.0320, Weight.MEDIUM, "primary", 0.30),
    TypeRole.BODY: TypeSpec(TypeRole.BODY, 0.0380, Weight.REGULAR, "primary", 0.38),
    # Labels are the arcade element: pixel face, wide tracking, uppercase, and
    # big enough to read as a graphic rather than as small print.
    TypeRole.LABEL: TypeSpec(
        TypeRole.LABEL, 0.0320, Weight.BOLD, "accent", 0.30, 0.10, uppercase=True
    ),
    TypeRole.CAPTION: TypeSpec(TypeRole.CAPTION, 0.0340, Weight.REGULAR, "primary", 0.30),
    TypeRole.FOOTNOTE: TypeSpec(TypeRole.FOOTNOTE, 0.0250, Weight.REGULAR, "primary", 0.32),
}


@dataclass(frozen=True)
class ResolvedFace:
    """A font file resolved for a family and weight."""

    family: str
    weight: Weight
    path: Path | None
    #: True when this is not the requested family.
    is_fallback: bool
    #: True when the file came from the vendored, in-package set.
    is_vendored: bool

    @property
    def available(self) -> bool:
        """Whether a real file backs this face."""
        return self.path is not None

    @property
    def description(self) -> str:
        """Human-readable summary for CLI output and render reports."""
        if self.path is None:
            return f"{self.family} {self.weight.value} -> Pillow built-in (NOT the brand font)"
        if self.is_fallback:
            return (
                f"{self.family} {self.weight.value} -> {self.path.name} "
                f"(fallback, NOT the brand font)"
            )
        origin = "vendored" if self.is_vendored else "system"
        return f"{self.family} {self.weight.value} -> {self.path.name} ({origin})"

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {
            "family": self.family,
            "weight": self.weight.value,
            "path": str(self.path) if self.path else None,
            "available": self.available,
            "is_fallback": self.is_fallback,
            "is_vendored": self.is_vendored,
        }


def vendored_path(family: str, weight: Weight) -> Path | None:
    """Path to a vendored face, or ``None`` if this family is not vendored."""
    faces = VENDORED_FACES.get(family)
    if faces is None:
        return None
    relative = faces.get(weight.value)
    if relative is None:
        return None
    candidate = VENDORED_FONT_ROOT / relative
    return candidate if candidate.is_file() else None


def resolve_face(family: str, weight: Weight = Weight.REGULAR) -> ResolvedFace:
    """Resolve ``family`` at ``weight`` to a font file.

    Order: the vendored brand face, then a system font of the same family, then
    the documented fallback chain, then nothing. A face that is not the
    requested family is always reported as a fallback, exactly as in M0.2 — the
    difference is that the brand families now resolve for real.
    """
    vendored = vendored_path(family, weight)
    if vendored is not None:
        return ResolvedFace(
            family=family, weight=weight, path=vendored, is_fallback=False, is_vendored=True
        )

    # Not vendored: fall back to the M0.2 system search, which also carries the
    # DejaVu-and-friends chain for glyph coverage.
    from polymation.rendering.fixtures import find_font_file, resolve_font

    system = find_font_file(family)
    if system is not None:
        return ResolvedFace(
            family=family, weight=weight, path=system, is_fallback=False, is_vendored=False
        )

    chained = resolve_font(family)
    return ResolvedFace(
        family=family,
        weight=weight,
        path=chained.path,
        is_fallback=True,
        is_vendored=False,
    )


def family_for_role(brand: ChannelBrand, family_role: str) -> str:
    """The brand family name for ``family_role`` ("primary"/"secondary"/"accent").

    Read from the channel's typography configuration rather than hardcoded, so
    rebranding is a configuration change.
    """
    for font in brand.typography.proposed_fonts:
        if font.role == family_role:
            return font.family

    # Accent is optional; fall back to primary rather than to nothing, because a
    # label in the body face is better than a label in a tofu face.
    if family_role != "primary":
        return family_for_role(brand, "primary")

    return brand.typography.proposed_fonts[0].family if brand.typography.proposed_fonts else ""


def japanese_family_for_role(brand: ChannelBrand, family_role: str) -> str | None:
    """The Japanese companion family for ``family_role``, or ``None``.

    ``None`` means this role has no declared Japanese face. Callers must treat
    that as "cannot set Japanese here" and report it, never as licence to pick
    something that happens to have the glyphs — that is the silent substitution
    this whole mechanism exists to prevent.
    """
    for font in brand.typography.proposed_fonts:
        if font.role == family_role:
            return font.japanese_family
    if family_role != "primary":
        return japanese_family_for_role(brand, "primary")
    return None


def spec_for(role: TypeRole) -> TypeSpec:
    """The type scale entry for ``role``."""
    return TYPE_SCALE[role]


def resolve_role(brand: ChannelBrand, role: TypeRole) -> tuple[TypeSpec, ResolvedFace]:
    """Resolve a role to its type spec and the font face that will draw it."""
    spec = spec_for(role)
    family = family_for_role(brand, spec.family_role)
    return spec, resolve_face(family, spec.weight)


def resolve_role_japanese(brand: ChannelBrand, role: TypeRole) -> ResolvedFace | None:
    """Resolve the Japanese face for ``role``, or ``None`` if none is declared."""
    spec = spec_for(role)
    family = japanese_family_for_role(brand, spec.family_role)
    if family is None:
        return None
    return resolve_face(family, spec.weight)


def brand_font_report(brand: ChannelBrand) -> list[ResolvedFace]:
    """Every family and weight the brand needs, resolved. For diagnostics.

    Includes the Japanese companions, so the CI gate that asserts no role falls
    back to a substitute covers Japanese too. Before M0.3.1 it only looked at
    the Latin faces, which is why a channel with no Japanese face at all could
    pass it.
    """
    report: list[ResolvedFace] = []
    seen: set[tuple[str, Weight]] = set()

    def add(family: str, weight: Weight) -> None:
        key = (family, weight)
        if key in seen:
            return
        seen.add(key)
        report.append(resolve_face(family, weight))

    for role in TypeRole:
        spec = spec_for(role)
        add(family_for_role(brand, spec.family_role), spec.weight)
        japanese = japanese_family_for_role(brand, spec.family_role)
        if japanese is not None:
            add(japanese, spec.weight)
    return report


def japanese_is_resolved(brand: ChannelBrand) -> bool:
    """Whether every role can set Japanese with a real, declared face."""
    for role in TypeRole:
        face = resolve_role_japanese(brand, role)
        if face is None or face.is_fallback or not face.available:
            return False
    return True


def uses_only_brand_fonts(brand: ChannelBrand) -> bool:
    """Whether every role resolves to a real brand face.

    This is what a render report needs in order to claim brand typography
    honestly. It is the inverse of M0.2's permanent "NOT the brand font"
    warning.
    """
    return all(not face.is_fallback and face.available for face in brand_font_report(brand))


@dataclass(frozen=True)
class TextMetrics:
    """Measured size of a rendered text block, in pixels."""

    width: int
    height: int
    lines: int

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {"width": self.width, "height": self.height, "lines": self.lines}


def measure_role(
    brand: ChannelBrand,
    role: TypeRole,
    text: str,
    *,
    frame_width: int,
    frame_height: int,
    max_width_fraction: float,
    padding_fraction: float = 0.16,
) -> TextMetrics:
    """Measure how large ``text`` will render for ``role``.

    Templates need this to stack elements without overlapping. Guessing from
    the type scale alone is not enough: a title that wraps to two lines is
    twice as tall as the scale implies, and a fixed gap sized for one line puts
    the subtitle through the middle of it — which is exactly the defect this
    replaced.

    ``padding_fraction`` must match what the template puts on the style, or the
    stack is positioned from a box of the wrong height. Both default to 0.16
    since M0.3.2; see ``templates.TEXT_PADDING_FRACTION`` for why it changed.

    Uses the renderer's own wrapping and metrics — including the mixed-script
    path — so the measurement matches what is drawn. A Japanese title wraps by
    character and sits on Noto's metrics, both of which change its height; a
    measurement that assumed the Latin face would re-introduce the collision
    defect for Japanese text specifically.
    """
    from polymation.rendering.text import (
        build_face_set,
        line_metrics,
        measure_runs,
        wrap_runs,
        wrap_text,
    )
    from polymation.schemas.timeline import TextStyle

    spec = spec_for(role)
    size = spec.size_px(frame_height)
    padding = max(0, round(size * padding_fraction))
    cased = _apply_role_case(text, role)

    style = TextStyle(
        font_family=family_for_role(brand, spec.family_role),
        japanese_font_family=japanese_family_for_role(brand, spec.family_role),
        font_size_px=max(8, min(400, size)),
    )
    faces = build_face_set(style, size, text=cased)
    mixed = faces.japanese is not None

    available = max(1, int(frame_width * max_width_fraction) - 2 * padding)
    if mixed:
        lines = wrap_runs(cased, faces, available)
    else:
        lines = wrap_text(cased, faces.latin, available)

    if mixed:
        ascent, descent = line_metrics(faces)
    else:
        ascent, descent = faces.latin.getmetrics()
    line_height = ascent + descent
    spacing = spec.line_spacing_px(frame_height)

    text_width = 0
    for line in lines:
        if not line:
            continue
        if mixed:
            text_width = max(text_width, measure_runs(line, faces))
        else:
            left, _, right, _ = faces.latin.getbbox(line)
            text_width = max(text_width, right - left)

    height = len(lines) * line_height + max(0, len(lines) - 1) * spacing
    return TextMetrics(
        width=min(frame_width, text_width + 2 * padding),
        height=min(frame_height, height + 2 * padding),
        lines=len(lines),
    )


def _apply_role_case(text: str, role: TypeRole) -> str:
    """Apply the role's casing, so measurement matches what is drawn."""
    return text.upper() if spec_for(role).uppercase else text


@dataclass(frozen=True)
class FontAudit:
    """Result of checking the vendored font set."""

    missing_files: tuple[str, ...]
    missing_licenses: tuple[str, ...]

    @property
    def ok(self) -> bool:
        """Whether the vendored set is complete and correctly licensed."""
        return not self.missing_files and not self.missing_licenses

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {
            "ok": self.ok,
            "missing_files": list(self.missing_files),
            "missing_licenses": list(self.missing_licenses),
        }


def audit_vendored_fonts() -> FontAudit:
    """Check every declared vendored face exists and its family ships a license.

    OFL 1.1 requires the license accompany the font when it is redistributed,
    and this repository redistributes them. A family without its ``OFL.txt`` is
    a licensing defect, not a cosmetic one, so it is checked by a test rather
    than left to review.
    """
    missing_files: list[str] = []
    missing_licenses: list[str] = []

    for family, faces in VENDORED_FACES.items():
        for weight, relative in faces.items():
            candidate = VENDORED_FONT_ROOT / relative
            if not candidate.is_file():
                missing_files.append(f"{family} {weight}: {relative}")

        directories = {(VENDORED_FONT_ROOT / relative).parent for relative in faces.values()}
        for directory in directories:
            if not (directory / LICENSE_FILENAME).is_file():
                missing_licenses.append(f"{family}: {directory.name}/{LICENSE_FILENAME}")

    return FontAudit(
        missing_files=tuple(sorted(missing_files)),
        missing_licenses=tuple(sorted(set(missing_licenses))),
    )
