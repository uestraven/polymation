"""Semantic colour roles over the provisional palette.

M0.3 chose colours by *measurement*: for any background, take whichever palette
entry contrasts best. That is correct and insufficient. It produced a vermilion
panel carrying labels at 4.46:1 — legible, below target, and wrong for the
brand, because vermilion is the channel's accent and an accent that carries body
text stops reading as an accent.

So the palette now has roles as well as measurements. The roles say what a
colour is *for*; the measurements still decide whether a specific pairing is
allowed. Both apply, and the stricter one wins: a pairing must be permitted by
role **and** clear the contrast floor.

The base values are unchanged and remain provisional (M-16). Nothing here
alters a brand colour; it constrains how the existing ones are combined.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from polymation.branding.legibility import ContrastCheck, check_contrast
from polymation.config.channel import ChannelBrand

#: Palette entries that may sit behind text.
#:
#: Ordered darkest-surface first, which is also the order of preference when a
#: template needs "some surface that is not this one".
TEXT_BEARING: tuple[str, ...] = ("deep_indigo", "parchment_cream", "crt_amber")

#: Palette entries reserved for decoration: rules, markers, callout outlines,
#: annotation highlights, dividers and accent edges.
#:
#: Vermilion is here because it cannot carry text that reaches the 4.5:1 target
#: against any other palette entry — its best option is parchment at 3.79:1. A
#: colour that cannot carry comfortable text is an accent, and treating it as a
#: surface is what produced M0.3's two contrast warnings.
DECORATIVE_ONLY: tuple[str, ...] = ("vermilion",)

#: Pairings barred by role regardless of what a measurement says. Amber text on
#: parchment measures 1.75:1, so the contrast floor already rejects it; it is
#: named here as well so the intent is explicit rather than incidental.
FORBIDDEN_PAIRS: frozenset[tuple[str, str]] = frozenset(
    {
        ("crt_amber", "parchment_cream"),
        ("parchment_cream", "crt_amber"),
    }
)


class Surface(str, Enum):
    """The three surfaces a card may be built on.

    Three, not four: there is no vermilion surface, by design.
    """

    DARK = "dark"
    LIGHT = "light"
    AMBER = "amber"


@dataclass(frozen=True)
class SurfaceScheme:
    """Every colour a layout needs, chosen by role and verified by measurement."""

    surface: Surface
    #: The background the card sits on.
    background: str
    #: Body and title text.
    primary_text: str
    #: Supporting information, eyebrows, metadata.
    secondary_text: str
    #: Rules, markers, callout outlines. Never behind text.
    accent: str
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
            "legible": self.legible,
            "comfortable": self.comfortable,
            "contrast": {name: check.to_dict() for name, check in self.contrast.items()},
        }


#: The role assignments the brand direction specifies.
#:
#: Written out rather than derived, because these are editorial decisions about
#: register. The measurements in :func:`scheme_for` then confirm each one, so a
#: palette change that breaks a pairing fails a test instead of shipping.
_ASSIGNMENTS: dict[Surface, tuple[str, str, str, str]] = {
    # background, primary text, secondary text, accent
    Surface.DARK: ("deep_indigo", "parchment_cream", "crt_amber", "vermilion"),
    Surface.LIGHT: ("parchment_cream", "deep_indigo", "deep_indigo", "vermilion"),
    Surface.AMBER: ("crt_amber", "deep_indigo", "deep_indigo", "vermilion"),
}


def scheme_for(surface: Surface, brand: ChannelBrand) -> SurfaceScheme:
    """The colour scheme for ``surface``, with its contrast measured.

    The measurements are not decoration: they are what lets a template report
    "this card is legible" as a checked claim. A palette edit that pushes a
    pairing under the floor turns ``legible`` false and the template emits an
    error.
    """
    background, primary, secondary, accent = _ASSIGNMENTS[surface]
    background_spec = f"palette:{background}"
    contrast = {
        "primary_text": check_contrast(f"palette:{primary}", background_spec, brand),
        "secondary_text": check_contrast(f"palette:{secondary}", background_spec, brand),
    }
    return SurfaceScheme(
        surface=surface,
        background=background_spec,
        primary_text=f"palette:{primary}",
        secondary_text=f"palette:{secondary}",
        accent=f"palette:{accent}",
        contrast=contrast,
    )


def is_text_bearing(spec: str) -> bool:
    """Whether ``spec`` names a palette colour permitted behind text."""
    return _palette_name(spec) in TEXT_BEARING


def is_decorative_only(spec: str) -> bool:
    """Whether ``spec`` names a colour reserved for decoration."""
    return _palette_name(spec) in DECORATIVE_ONLY


def pairing_permitted(foreground: str, background: str) -> bool:
    """Whether this pairing is allowed by role, before measuring contrast.

    Role and measurement are separate gates and both must pass. A pairing can
    be measurably legible and still wrong — amber on indigo at 7.39:1 is fine
    for secondary information and would be wrong for a body paragraph — which
    is why the scheme assigns roles rather than only maximising ratios.
    """
    if not is_text_bearing(background):
        return False
    return (_palette_name(foreground), _palette_name(background)) not in FORBIDDEN_PAIRS


def panel_surface(background: str) -> Surface:
    """A surface for a panel sitting on ``background``, guaranteed to differ.

    Only text-bearing surfaces are offered, so a panel is never vermilion.
    """
    name = _palette_name(background)
    if name == "deep_indigo":
        return Surface.LIGHT
    if name in ("parchment_cream", "crt_amber"):
        return Surface.DARK
    # A non-palette background (a photograph, say): the dark panel is the safe
    # default because parchment on indigo is the highest-contrast pair there is.
    return Surface.DARK


def surface_of(background: str) -> Surface | None:
    """The surface whose background is ``background``, if any."""
    name = _palette_name(background)
    for surface, assignment in _ASSIGNMENTS.items():
        if assignment[0] == name:
            return surface
    return None


def _palette_name(spec: str) -> str:
    """The palette entry a ``palette:name`` spec refers to, or the spec itself."""
    return spec.removeprefix("palette:") if spec.startswith("palette:") else spec
