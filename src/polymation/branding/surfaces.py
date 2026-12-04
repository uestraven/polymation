"""Colour roles, derived from configuration and confirmed by measurement.

Three generations of this idea, each fixing the previous one's mistake.

**M0.3** chose colours purely by measurement: for any background, take whichever
palette entry contrasts best. Correct and insufficient — it put labels on a
vermilion panel at 4.46:1, legible and wrong, because vermilion was the accent
and an accent carrying body text stops reading as an accent.

**M0.3.1** added roles, but wrote the colour *names* into this module. That
hardcoded one brand into the code: the surface list said ``deep_indigo`` and the
decorative list said ``vermilion``, so a new palette meant editing Python and a
future customer's palette was inexpressible.

**M0.3.2** takes both from the channel's configuration. `brand.color_roles` says
which colour fills which role, and everything else here is *derived by
measurement* from the palette itself — including which colours may carry text at
all. No colour name appears below this line.

Role and measurement remain separate gates, and the stricter one still wins: a
pairing must be permitted by role **and** clear the contrast floor.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from typing import Any

from polymation.branding.legibility import (
    TARGET_CONTRAST_RATIO,
    ContrastCheck,
    check_contrast,
)
from polymation.config.channel import ChannelBrand


class Surface(str, Enum):
    """The surfaces a card may be built on, named by the role that fills them.

    Two, because a brand declares two text-bearing surfaces. More would be
    arbitrary; fewer would leave no way to distinguish a card from a panel on
    it.
    """

    PRIMARY = "primary"
    ALT = "alt"


#: The colour role backing each surface.
SURFACE_ROLES: dict[Surface, str] = {
    Surface.PRIMARY: "surface_primary",
    Surface.ALT: "surface_alt",
}

#: The accent roles, loudest first. Templates that need several distinguishable
#: accents — a timeline's ticks, an annotation's marks, a comparison's labels —
#: take them in this order.
ACCENT_ROLES: tuple[str, ...] = ("accent_primary", "accent_secondary", "accent_tertiary")


@dataclass(frozen=True)
class SurfaceScheme:
    """Every colour a layout needs on one surface, with its contrast measured."""

    surface: Surface
    #: The background the card sits on.
    background: str
    #: Body and title text.
    primary_text: str
    #: Supporting information, eyebrows, metadata.
    secondary_text: str
    #: The loudest accent that is legible against this surface.
    accent: str
    #: Every accent that clears the comfort target here, loudest first. Empty
    #: if none does, which templates must handle rather than assume.
    accents: tuple[str, ...]
    #: Contrast of each text role against the background, as measured.
    contrast: dict[str, ContrastCheck]

    @property
    def legible(self) -> bool:
        """Whether both text roles clear the hard contrast floor."""
        return all(check.legible for check in self.contrast.values())

    @property
    def comfortable(self) -> bool:
        """Whether both text roles reach the 4.5:1 comfort target."""
        return all(check.comfortable for check in self.contrast.values())

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {
            "surface": self.surface.value,
            "background": self.background,
            "primary_text": self.primary_text,
            "secondary_text": self.secondary_text,
            "accent": self.accent,
            "accents": list(self.accents),
            "legible": self.legible,
            "comfortable": self.comfortable,
            "contrast": {name: check.to_dict() for name, check in self.contrast.items()},
        }


def _palette_name(spec: str) -> str:
    """The palette entry a ``palette:name`` spec refers to, or the spec itself."""
    return spec.removeprefix("palette:") if spec.startswith("palette:") else spec


@lru_cache(maxsize=8)
def _classify(palette_items: tuple[tuple[str, str], ...]) -> tuple[frozenset[str], ...]:
    """Split a palette into colours that may carry text, and those that may not.

    A colour is **text-bearing** if some other colour in the palette reaches the
    comfort target against it. One that cannot carry comfortable text is an
    accent, whatever anyone intended it to be.

    Derived rather than declared. On the pre-M0.3.2 palette this reproduces
    D-024's hand-written conclusion exactly — vermilion decorative, the other
    three text-bearing — which is the evidence that deriving it was safe.

    Cached on the palette's contents because every template asks repeatedly and
    the answer depends only on the colours.
    """
    from polymation.branding.legibility import contrast_ratio

    def rgb(value: str) -> tuple[int, int, int]:
        digits = value.lstrip("#")
        return (int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16))

    bearing: set[str] = set()
    for name, value in palette_items:
        for other_name, other_value in palette_items:
            if other_name == name:
                continue
            if contrast_ratio(rgb(other_value), rgb(value)) >= TARGET_CONTRAST_RATIO:
                bearing.add(name)
                break

    decorative = {name for name, _ in palette_items} - bearing
    return (frozenset(bearing), frozenset(decorative))


def _items(brand: ChannelBrand) -> tuple[tuple[str, str], ...]:
    return tuple(sorted(brand.palette.colors.items()))


def text_bearing(brand: ChannelBrand) -> frozenset[str]:
    """Palette names that may sit behind text, by measurement."""
    return _classify(_items(brand))[0]


def decorative_only(brand: ChannelBrand) -> frozenset[str]:
    """Palette names reserved for decoration: rules, markers, highlights.

    A colour lands here when nothing in the palette reaches the comfort target
    against it, so any text on it would be a compromise.
    """
    return _classify(_items(brand))[1]


def is_text_bearing(spec: str, brand: ChannelBrand) -> bool:
    """Whether ``spec`` names a colour permitted behind text."""
    return _palette_name(spec) in text_bearing(brand)


def is_decorative_only(spec: str, brand: ChannelBrand) -> bool:
    """Whether ``spec`` names a colour reserved for decoration."""
    return _palette_name(spec) in decorative_only(brand)


def pairing_permitted(foreground: str, background: str, brand: ChannelBrand) -> bool:
    """Whether this pairing is allowed by role, before measuring contrast.

    Role and measurement are separate gates and both must pass. A pairing can be
    measurably legible and still wrong — a loud accent on a surface at 7:1 is
    fine for an eyebrow and wrong for a paragraph — which is why roles exist
    alongside the ratios.
    """
    if not is_text_bearing(background, brand):
        return False
    return _palette_name(foreground) != _palette_name(background)


def best_text_on(background: str, brand: ChannelBrand) -> tuple[str, ContrastCheck]:
    """The highest-contrast permitted text colour for ``background``."""
    from polymation.branding.legibility import best_text_colour_for

    return best_text_colour_for(background, brand)


def scheme_for(surface: Surface, brand: ChannelBrand) -> SurfaceScheme:
    """The colour scheme for ``surface``, with its contrast measured.

    Text roles come from the brand's role mapping when they work on this
    surface, and are **measured substitutes** when they do not. That matters:
    ``text_secondary`` is declared for the primary surface, and on an alternate
    surface it may be unreadable — a brand cannot reasonably declare a secondary
    text colour per surface, so this derives one and reports the ratio either
    way.
    """
    background = brand.role(SURFACE_ROLES[surface])
    declared_primary = brand.role("text_primary")
    declared_secondary = brand.role("text_secondary")

    primary = _usable_text(declared_primary, background, brand)
    secondary = _usable_secondary(declared_secondary, primary, background, brand)

    accents = tuple(
        spec
        for spec in (brand.role(role) for role in ACCENT_ROLES)
        if check_contrast(spec, background, brand).comfortable
    )
    # Deduplicate while preserving order; a brand may fill two accent roles
    # with one colour.
    seen: dict[str, None] = {}
    for spec in accents:
        seen.setdefault(spec, None)
    accents = tuple(seen)

    accent = accents[0] if accents else primary

    contrast = {
        "primary_text": check_contrast(primary, background, brand),
        "secondary_text": check_contrast(secondary, background, brand),
    }
    return SurfaceScheme(
        surface=surface,
        background=background,
        primary_text=primary,
        secondary_text=secondary,
        accent=accent,
        accents=accents,
        contrast=contrast,
    )


def _usable_text(declared: str, background: str, brand: ChannelBrand) -> str:
    """``declared`` if it is comfortable on ``background``, else the best there is."""
    if check_contrast(declared, background, brand).comfortable:
        return declared
    return best_text_on(background, brand)[0]


def _usable_secondary(declared: str, primary: str, background: str, brand: ChannelBrand) -> str:
    """A supporting text colour that is comfortable and not the primary.

    Falls back to the primary when nothing else qualifies, which is the right
    trade: supporting text differentiated by *size* reads better than supporting
    text in a colour that nearly works. The type scale already differentiates by
    size.
    """
    if declared != primary and check_contrast(declared, background, brand).comfortable:
        return declared

    candidates = [
        (spec, check_contrast(spec, background, brand))
        for spec in (f"palette:{name}" for name in brand.palette.names)
        if spec not in (primary, background) and pairing_permitted(spec, background, brand)
    ]
    comfortable = [(spec, check) for spec, check in candidates if check.comfortable]
    if not comfortable:
        return primary
    return max(comfortable, key=lambda item: item[1].ratio)[0]


def panel_surface(background: str, brand: ChannelBrand) -> Surface:
    """A surface for a panel on ``background``, guaranteed to differ from it."""
    name = _palette_name(background)
    for surface, role in SURFACE_ROLES.items():
        if _palette_name(brand.role(role)) != name:
            return surface
    return Surface.PRIMARY  # pragma: no cover - a brand with one surface colour


def surface_of(background: str, brand: ChannelBrand) -> Surface | None:
    """The surface whose background is ``background``, if any."""
    name = _palette_name(background)
    for surface, role in SURFACE_ROLES.items():
        if _palette_name(brand.role(role)) == name:
            return surface
    return None


def accent_cycle(brand: ChannelBrand, surface: Surface = Surface.PRIMARY) -> tuple[str, ...]:
    """Accents for this surface, loudest first, for templates needing several.

    A timeline's ticks, an annotation's marks and a comparison's labels all want
    distinguishable accents. Returning the brand's own ordering keeps the
    channel recognisable instead of each template inventing a sequence.
    """
    scheme = scheme_for(surface, brand)
    return scheme.accents or (scheme.primary_text,)
