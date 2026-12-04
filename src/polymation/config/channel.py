"""Channel brand and editorial configuration.

Brand values live in ``channels/<channel_id>/*.yaml`` and are loaded as data.
No channel-specific colour, font or duration is hardcoded in the rendering or
CLI code: the renderer is handed a :class:`ChannelBrand` and reads it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, ValidationError, field_validator, model_validator

from polymation.config.paths import Workspace
from polymation.errors import ConfigurationError
from polymation.schemas.base import SCHEMA_VERSION, PolymationModel

HEX_COLOR_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")

#: Default channel used when the operator does not name one.
DEFAULT_CHANNEL_ID = "polymation"


class ColorPalette(PolymationModel):
    """A brand's named colours.

    **A mapping, not fixed fields.** Until M0.3.2 this model declared
    ``crt_amber``, ``deep_indigo`` and friends as attributes, which hardcoded
    one channel's palette into the schema: a second brand could not be
    expressed at all, and replacing the first meant a schema change. That is
    the opposite of what `COMMERCIAL_READINESS.md` R2 requires — a future
    customer must bring their own colours without inheriting Polymation's.

    Names are arbitrary and belong to the channel. Code never refers to a
    colour by name; it asks for a *role* (see :class:`ChannelBrand.color_roles`)
    and the configuration decides which colour fills it.
    """

    colors: dict[str, str] = Field(default_factory=dict, min_length=1)

    @field_validator("colors")
    @classmethod
    def _check_colors(cls, value: dict[str, str]) -> dict[str, str]:
        checked: dict[str, str] = {}
        for name, hex_value in value.items():
            if not name or not name.replace("_", "").isalnum():
                raise ValueError(
                    f"palette colour name {name!r} must be alphanumeric with underscores"
                )
            if not HEX_COLOR_PATTERN.match(hex_value):
                raise ValueError(
                    f"{hex_value!r} for {name!r} is not a 6-digit hex colour such as '#8155F5'"
                )
            checked[name] = hex_value.upper()
        return checked

    @property
    def names(self) -> list[str]:
        """Every colour name this palette defines, sorted."""
        return sorted(self.colors)

    def get(self, name: str) -> str:
        """The ``#RRGGBB`` value of ``name``.

        Raises:
            ConfigurationError: if the palette has no such colour.
        """
        value = self.colors.get(name)
        if value is None:
            raise ConfigurationError(
                f"Unknown palette colour {name!r}. Available: {', '.join(self.names)}."
            )
        return value

    def as_ffmpeg_color(self, name: str) -> str:
        """Return a palette colour in FFmpeg's ``0xRRGGBB`` notation."""
        return "0x" + self.get(name).lstrip("#").upper()

    def as_rgb(self, name: str) -> tuple[int, int, int]:
        """Return a palette colour as an ``(r, g, b)`` tuple for Pillow."""
        digits = self.get(name).lstrip("#")
        return (int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16))


#: The colour roles every brand must fill, and what each is for.
#:
#: Roles are the vocabulary templates use. A template asks for
#: ``surface_primary`` and never for "midnight black", so a rebrand is a
#: configuration change and a customer's palette needs no code.
COLOR_ROLES: dict[str, str] = {
    "surface_primary": "the default background a card sits on",
    "surface_alt": "a second text-bearing surface, for variety and panels",
    "text_primary": "titles and body text on the primary surface",
    "text_secondary": "supporting information, metadata, eyebrows",
    "accent_primary": "the loudest accent: rules, markers, highlights",
    "accent_secondary": "a second accent, for contrast against the first",
    "accent_tertiary": "a third accent, for annotation and emphasis",
}


class ProposedFont(PolymationModel):
    """A font the brand direction proposes. Availability is checked separately.

    ``japanese_family`` names the face that draws Japanese runs for this role.
    It is configuration rather than code because the pairing is an editorial
    decision: which Japanese face sits beside which Latin one is a judgement
    about register, and a rebrand must be able to change it without a code
    change. Leaving it unset means this role cannot set Japanese, which
    validation reports rather than silently substituting.
    """

    family: str = Field(min_length=1, max_length=128)
    role: str = Field(min_length=1, max_length=32)
    japanese_family: str | None = Field(default=None, min_length=1, max_length=128)


class Typography(PolymationModel):
    """Typeface direction and the specific families proposed for it."""

    primary_direction: str
    secondary_direction: str
    proposed_fonts: list[ProposedFont] = Field(default_factory=list)


class ChannelBrand(PolymationModel):
    """``channels/<channel_id>/brand.yaml``."""

    schema_version: str = SCHEMA_VERSION
    channel_id: str = Field(min_length=1, max_length=64)
    provisional: bool = True
    name: str = Field(min_length=1, max_length=128)
    tagline: str = Field(min_length=1, max_length=256)
    language: str = Field(default="en", min_length=2, max_length=16)
    palette: ColorPalette
    #: Role name to palette colour name. Validated against the palette, so a
    #: role pointing at a colour that does not exist fails at load rather than
    #: at render time.
    color_roles: dict[str, str] = Field(default_factory=dict)
    typography: Typography
    #: Set when this configuration is kept only for reproducing older renders.
    #: Deprecated brands load and render; nothing new should target them.
    deprecated: bool = False
    #: Why it is deprecated, and what replaced it.
    deprecation_note: str | None = Field(default=None, max_length=512)

    @model_validator(mode="after")
    def _check_roles(self) -> ChannelBrand:
        missing = [role for role in COLOR_ROLES if role not in self.color_roles]
        if missing:
            raise ValueError(
                f"brand {self.channel_id!r} does not fill the colour role(s) "
                f"{', '.join(missing)}. Every role in COLOR_ROLES must be mapped, "
                f"because templates ask for roles rather than colour names."
            )
        unknown = [role for role in self.color_roles if role not in COLOR_ROLES]
        if unknown:
            raise ValueError(
                f"brand {self.channel_id!r} maps unknown colour role(s) "
                f"{', '.join(sorted(unknown))}. Known roles: {', '.join(sorted(COLOR_ROLES))}."
            )
        for role, colour in self.color_roles.items():
            if colour not in self.palette.colors:
                raise ValueError(
                    f"colour role {role!r} points at {colour!r}, which the palette "
                    f"does not define. Available: {', '.join(self.palette.names)}."
                )
        return self

    def role(self, role_name: str) -> str:
        """The ``palette:<name>`` spec filling ``role_name``.

        Returns a spec rather than a hex value so the result can be stored in a
        timeline and still resolve against whichever brand renders it.
        """
        colour = self.color_roles.get(role_name)
        if colour is None:
            raise ConfigurationError(
                f"Unknown colour role {role_name!r}. Known roles: {', '.join(sorted(COLOR_ROLES))}."
            )
        return f"palette:{colour}"

    def role_hex(self, role_name: str) -> str:
        """The ``#RRGGBB`` value filling ``role_name``."""
        return self.palette.get(self.color_roles[role_name])


class YearRange(PolymationModel):
    """An inclusive year range."""

    start_year: int = Field(ge=1900, le=2200)
    end_year: int = Field(ge=1900, le=2200)

    @field_validator("end_year")
    @classmethod
    def _check_order(cls, value: int, info: Any) -> int:
        start = info.data.get("start_year")
        if isinstance(start, int) and value < start:
            raise ValueError(f"end_year {value} precedes start_year {start}")
        return value


class DurationBand(PolymationModel):
    """Permitted duration range for one output format."""

    min_seconds: int = Field(gt=0, le=7200)
    max_seconds: int = Field(gt=0, le=7200)

    @field_validator("max_seconds")
    @classmethod
    def _check_order(cls, value: int, info: Any) -> int:
        minimum = info.data.get("min_seconds")
        if isinstance(minimum, int) and value < minimum:
            raise ValueError(f"max_seconds {value} is below min_seconds {minimum}")
        return value


class PillarDefinition(PolymationModel):
    """One content pillar."""

    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)


class ChannelEditorial(PolymationModel):
    """``channels/<channel_id>/editorial.yaml``."""

    schema_version: str = SCHEMA_VERSION
    channel_id: str = Field(min_length=1, max_length=64)
    historical_scope: YearRange
    primary_subjects: list[str] = Field(min_length=1)
    durations: dict[str, DurationBand]
    content_pillars: list[PillarDefinition] = Field(min_length=1)
    editorial_principles: list[str] = Field(min_length=1)


@dataclass(frozen=True)
class ChannelConfig:
    """A channel's brand and editorial configuration, loaded together."""

    brand: ChannelBrand
    editorial: ChannelEditorial

    @property
    def channel_id(self) -> str:
        """The channel's identifier."""
        return self.brand.channel_id

    @property
    def is_provisional(self) -> bool:
        """Whether the brand values are provisional rather than approved artwork."""
        return self.brand.provisional


def _load_yaml_document(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ConfigurationError(
            f"Channel configuration file {path} is missing. Expected a YAML document there."
        )
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigurationError(f"Channel configuration {path} is not valid YAML: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigurationError(
            f"Channel configuration {path} must contain a YAML mapping at the top level."
        )
    return raw


def load_channel_config(
    workspace: Workspace, channel_id: str = DEFAULT_CHANNEL_ID
) -> ChannelConfig:
    """Load and validate a channel's brand and editorial configuration.

    Raises:
        ConfigurationError: if either file is missing, unparsable or invalid.
    """
    channel_dir = workspace.channel_dir(channel_id)

    brand_payload = _load_yaml_document(channel_dir / "brand.yaml")
    editorial_payload = _load_yaml_document(channel_dir / "editorial.yaml")

    try:
        brand = ChannelBrand.model_validate(brand_payload)
    except ValidationError as exc:
        raise ConfigurationError(f"{channel_dir / 'brand.yaml'} is invalid:\n{exc}") from exc

    try:
        editorial = ChannelEditorial.model_validate(editorial_payload)
    except ValidationError as exc:
        raise ConfigurationError(f"{channel_dir / 'editorial.yaml'} is invalid:\n{exc}") from exc

    if brand.channel_id != channel_id or editorial.channel_id != channel_id:
        raise ConfigurationError(
            f"Channel configuration in {channel_dir} declares channel_id "
            f"{brand.channel_id!r}/{editorial.channel_id!r} but lives in a directory "
            f"named {channel_id!r}."
        )

    return ChannelConfig(brand=brand, editorial=editorial)
