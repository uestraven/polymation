"""Legibility and safe-area rules, checked rather than assumed.

M0.2 could place an overlay anywhere and draw it in any colour; nothing
objected to 20px grey text on a grey panel. This module turns the editorial
standard's legibility requirements ("legible at phone size: large enough, high
enough contrast, on screen long enough to read twice") into computed checks
that the validator and the template layer both use.

Contrast uses the WCAG 2.1 relative-luminance formula. WCAG is written for web
UI, not video, so the thresholds here are adapted: video is viewed at a
distance, compressed, and often on a poor screen, so the floor is set at the
WCAG AA large-text ratio (3:1) as an **error** and the AA body ratio (4.5:1) as
the **target** below which a warning is raised. Those numbers are an
engineering choice, documented as such, not a standards claim.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from polymation.config.channel import ChannelBrand
from polymation.rendering.colors import resolve_rgb
from polymation.validation.findings import Finding, Severity

#: Below this contrast ratio, text is treated as illegible — an error.
MIN_CONTRAST_RATIO = 3.0

#: Below this, legible but uncomfortable — a warning.
TARGET_CONTRAST_RATIO = 4.5

#: Minimum rendered cap height as a fraction of frame height. 0.022 is ~24px at
#: 1080p and ~12px at 540p; below this, burned-in text stops surviving
#: compression and small screens.
MIN_SIZE_FRACTION = 0.022

#: Minimum frames a text overlay must be on screen. The editorial standard asks
#: for "long enough to read twice"; 45 frames is 1.5s at 30fps, which is the
#: practical floor for a short label.
MIN_TEXT_FRAMES = 45

#: Reading rate used to estimate whether a cue is on screen long enough.
#: Deliberately conservative: 15 characters per second.
CHARACTERS_PER_SECOND = 15.0


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    """WCAG 2.1 relative luminance of an sRGB colour."""

    def channel(value: int) -> float:
        srgb = value / 255
        return srgb / 12.92 if srgb <= 0.04045 else ((srgb + 0.055) / 1.055) ** 2.4

    red, green, blue = (channel(component) for component in rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(foreground: tuple[int, int, int], background: tuple[int, int, int]) -> float:
    """WCAG 2.1 contrast ratio between two colours, from 1.0 to 21.0."""
    lighter = max(relative_luminance(foreground), relative_luminance(background))
    darker = min(relative_luminance(foreground), relative_luminance(background))
    return (lighter + 0.05) / (darker + 0.05)


def blend_over(
    foreground: tuple[int, int, int],
    background: tuple[int, int, int],
    opacity: float,
) -> tuple[int, int, int]:
    """Composite ``foreground`` over ``background`` at ``opacity``.

    Needed because a panel at 78% opacity does not actually present its own
    colour to the text above it — it presents a blend, and that blend is what
    the contrast check must use.
    """
    if not 0.0 <= opacity <= 1.0:
        raise ValueError(f"opacity must be in [0, 1], got {opacity}")
    return tuple(  # type: ignore[return-value]
        round(front * opacity + back * (1 - opacity))
        for front, back in zip(foreground, background, strict=True)
    )


def _hex(rgb: tuple[int, int, int]) -> str:
    """Format an RGB tuple as `#RRGGBB`."""
    return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


@dataclass(frozen=True)
class ContrastCheck:
    """Result of checking one text-on-background pair."""

    ratio: float
    foreground: tuple[int, int, int]
    background: tuple[int, int, int]

    @property
    def legible(self) -> bool:
        """Whether the pair clears the hard floor."""
        return self.ratio >= MIN_CONTRAST_RATIO

    @property
    def comfortable(self) -> bool:
        """Whether the pair clears the target."""
        return self.ratio >= TARGET_CONTRAST_RATIO

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {
            "ratio": round(self.ratio, 2),
            "foreground": _hex(self.foreground),
            "background": _hex(self.background),
            "legible": self.legible,
            "comfortable": self.comfortable,
        }


def check_contrast(
    foreground_spec: str,
    background_spec: str,
    brand: ChannelBrand,
    *,
    background_opacity: float = 1.0,
    beneath_spec: str | None = None,
) -> ContrastCheck:
    """Check text contrast, accounting for a translucent background panel.

    Args:
        foreground_spec: the text colour.
        background_spec: the panel colour directly behind the text.
        brand: resolves ``palette:`` references.
        background_opacity: the panel's opacity. Below 1.0 the effective
            background is a blend with whatever is beneath.
        beneath_spec: what the panel sits on. Defaults to the darkest brand
            colour, which is the conservative assumption for light text.
    """
    foreground = resolve_rgb(foreground_spec, brand)
    panel = resolve_rgb(background_spec, brand)

    if background_opacity < 1.0:
        beneath = (
            resolve_rgb(beneath_spec, brand)
            if beneath_spec is not None
            else darkest_palette_colour(brand)
        )
        effective = blend_over(panel, beneath, background_opacity)
    else:
        effective = panel

    return ContrastCheck(
        ratio=contrast_ratio(foreground, effective),
        foreground=foreground,
        background=effective,
    )


def darkest_palette_colour(brand: ChannelBrand) -> tuple[int, int, int]:
    """The brand's darkest palette colour, as a conservative backdrop."""
    names = brand.palette.names
    colours = [resolve_rgb(f"palette:{name}", brand) for name in names]
    return min(colours, key=relative_luminance)


def lightest_palette_colour(brand: ChannelBrand) -> tuple[int, int, int]:
    """The brand's lightest palette colour."""
    names = brand.palette.names
    colours = [resolve_rgb(f"palette:{name}", brand) for name in names]
    return max(colours, key=relative_luminance)


def best_text_colour_for(background_spec: str, brand: ChannelBrand) -> tuple[str, ContrastCheck]:
    """Pick the brand palette colour with the best contrast on a background.

    Used by templates so a card does not have to hardcode a text colour that
    happens to work against one panel and fails against another.
    """
    names = brand.palette.names
    best: tuple[str, ContrastCheck] | None = None

    for name in names:
        spec = f"palette:{name}"
        check = check_contrast(spec, background_spec, brand)
        if best is None or check.ratio > best[1].ratio:
            best = (spec, check)

    if best is None:  # pragma: no cover - the palette always has entries
        raise ValueError("the brand palette defines no colours")
    return best


def reading_seconds(text: str) -> float:
    """Conservative time needed to read ``text`` once."""
    return len(text.strip()) / CHARACTERS_PER_SECOND


def check_text_legibility(
    *,
    identifier: str,
    text: str,
    size_fraction: float,
    duration_frames: int,
    fps: int,
    contrast: ContrastCheck | None,
    location: str | None = None,
) -> list[Finding]:
    """Check one piece of on-screen text against the legibility rules.

    Returns findings rather than raising, so a template can surface them and the
    validator can fold them into its report.
    """
    findings: list[Finding] = []

    if size_fraction < MIN_SIZE_FRACTION:
        findings.append(
            Finding(
                severity=Severity.ERROR,
                code="text_too_small",
                message=(
                    f"{identifier} renders at {size_fraction:.4f} of frame height, "
                    f"below the {MIN_SIZE_FRACTION:.4f} floor. It will not survive "
                    f"compression or a phone screen."
                ),
                location=location,
            )
        )

    if contrast is not None:
        if not contrast.legible:
            findings.append(
                Finding(
                    severity=Severity.ERROR,
                    code="text_contrast_too_low",
                    message=(
                        f"{identifier} has a contrast ratio of {contrast.ratio:.2f}:1, "
                        f"below the {MIN_CONTRAST_RATIO:.1f}:1 floor. Adjust the text "
                        f"or panel colour."
                    ),
                    location=location,
                )
            )
        elif not contrast.comfortable:
            findings.append(
                Finding(
                    severity=Severity.WARNING,
                    code="text_contrast_below_target",
                    message=(
                        f"{identifier} has a contrast ratio of {contrast.ratio:.2f}:1, "
                        f"below the {TARGET_CONTRAST_RATIO:.1f}:1 target. Legible but "
                        f"uncomfortable at distance."
                    ),
                    location=location,
                )
            )

    if duration_frames < MIN_TEXT_FRAMES:
        findings.append(
            Finding(
                severity=Severity.WARNING,
                code="text_on_screen_too_briefly",
                message=(
                    f"{identifier} is on screen for {duration_frames / fps:.2f}s, below "
                    f"the {MIN_TEXT_FRAMES / fps:.2f}s floor."
                ),
                location=location,
            )
        )

    # The editorial standard asks for long enough to read twice.
    needed = reading_seconds(text) * 2
    available = duration_frames / fps
    if text.strip() and available < needed:
        findings.append(
            Finding(
                severity=Severity.WARNING,
                code="text_unreadable_in_time",
                message=(
                    f"{identifier} is {len(text.strip())} characters but on screen for "
                    f"only {available:.2f}s; reading it twice needs about {needed:.2f}s."
                ),
                location=location,
            )
        )

    return findings


@dataclass(frozen=True)
class SafeArea:
    """The rectangle overlays should stay inside, in pixels."""

    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        """Safe-area width."""
        return self.right - self.left

    @property
    def height(self) -> int:
        """Safe-area height."""
        return self.bottom - self.top

    def contains(self, x: int, y: int, width: int, height: int) -> bool:
        """Whether a box lies entirely inside the safe area."""
        return (
            x >= self.left
            and y >= self.top
            and x + width <= self.right
            and y + height <= self.bottom
        )

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {
            "left": self.left,
            "top": self.top,
            "right": self.right,
            "bottom": self.bottom,
            "width": self.width,
            "height": self.height,
        }


def safe_area(frame_width: int, frame_height: int, inset: float) -> SafeArea:
    """The safe rectangle for a frame at a given inset fraction."""
    if not 0.0 <= inset < 0.5:
        raise ValueError(f"inset must be in [0, 0.5), got {inset}")
    inset_x = round(frame_width * inset)
    inset_y = round(frame_height * inset)
    return SafeArea(
        left=inset_x,
        top=inset_y,
        right=frame_width - inset_x,
        bottom=frame_height - inset_y,
    )


#: The brightest an image can be. A veil's guarantee is computed against this,
#: so it holds for any imagery whatsoever.
BRIGHTEST_POSSIBLE_IMAGE: tuple[int, int, int] = (255, 255, 255)


def guaranteed_contrast_over_veil(
    foreground_spec: str,
    veil_spec: str,
    opacity: float,
    brand: ChannelBrand | None = None,
) -> ContrastCheck:
    """The *worst-case* contrast of text over a veiled image.

    This is the answer to a limitation documented since M0.3: contrast over
    arbitrary imagery cannot be checked, because the imagery is unknown at
    authoring time. It cannot be checked — but it can be **bounded**. A veil of
    known colour and opacity over the brightest image possible gives the floor
    every darker image beats, so a veil opacity can be chosen to guarantee a
    ratio rather than hoped to achieve one.

    At 0.68 over this brand's surface, white text is guaranteed 6.6:1 against
    any image at all; an unveiled composition guarantees nothing.
    """
    foreground = resolve_rgb(foreground_spec, brand)
    veil = resolve_rgb(veil_spec, brand)
    worst = blend_over(veil, BRIGHTEST_POSSIBLE_IMAGE, opacity)
    return ContrastCheck(
        ratio=contrast_ratio(foreground, worst),
        foreground=foreground,
        background=worst,
    )
