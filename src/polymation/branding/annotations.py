"""Annotation marks over source media, aligned through the renderer's own fit.

The requirement that makes this non-trivial is alignment: a circle drawn around
a character's face must stay around that face when the shot is contained,
covered or cropped. Three ways to get that wrong, all tempting:

1. Place marks in frame coordinates. They drift the moment the fit changes.
2. Re-implement the fit here. It diverges from the renderer eventually, and
   then annotations are subtly wrong in a way nobody notices until a video is
   out.
3. Draw the marks into the source image. That destroys the asset and makes the
   annotation uncacheable separately from the media.

So: annotations are declared in **source-relative** coordinates — fractions of
the source image, which is where the thing being pointed at actually lives — and
mapped to frame coordinates by :func:`map_source_rect`, which applies the same
geometry the renderer's fit modes apply. One transform, derived from the same
numbers, tested against the renderer's own output.

Marks are drawn into a single RGBA layer and composited as one image overlay.
Drawing them separately would mean one overlay per mark, each with its own
compositing pass, for no benefit — and a leader line crossing two marks could
not be drawn at all.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from polymation.branding.typography import TypeRole, resolve_role, spec_for
from polymation.config.channel import ChannelBrand
from polymation.rendering.colors import resolve_rgb
from polymation.schemas.timeline import ShotFitMode

#: Stroke width of a highlight outline, as a fraction of frame height. Scales
#: with the frame so a mark is the same visual weight in both profiles.
STROKE_FRACTION = 0.0035

#: Radius of a numbered callout badge, as a fraction of frame height.
BADGE_FRACTION = 0.028

#: Minimum separation between a badge and its mark, so the badge does not sit
#: on top of what it labels.
BADGE_GAP_FRACTION = 0.012


class MarkShape(str, Enum):
    """The two highlight shapes the brief requires. Deliberately two."""

    RECTANGLE = "rectangle"
    ELLIPSE = "ellipse"


@dataclass(frozen=True)
class SourceRect:
    """A rectangle in source-relative coordinates: fractions of the source image.

    ``(0, 0)`` is the source's top-left and ``(1, 1)`` its bottom-right,
    regardless of the source's pixel size or how it is fitted. That is what
    makes an annotation survive a change of fit mode or output profile.
    """

    x: float
    y: float
    width: float
    height: float

    def __post_init__(self) -> None:
        if not (0.0 <= self.x <= 1.0 and 0.0 <= self.y <= 1.0):
            raise ValueError(f"annotation origin ({self.x}, {self.y}) is outside the source")
        if self.width <= 0 or self.height <= 0:
            raise ValueError(f"annotation size must be positive, got {self.width}x{self.height}")
        if self.x + self.width > 1.0001 or self.y + self.height > 1.0001:
            raise ValueError(
                f"annotation at ({self.x}, {self.y}) size {self.width}x{self.height} "
                f"extends past the source's edge"
            )

    @property
    def center(self) -> tuple[float, float]:
        """The rectangle's centre, in source-relative coordinates."""
        return (self.x + self.width / 2, self.y + self.height / 2)


@dataclass(frozen=True)
class Annotation:
    """One mark: what it points at, how it is drawn, and what it says."""

    target: SourceRect
    label: str
    shape: MarkShape = MarkShape.RECTANGLE
    #: Callout number. ``None`` draws the mark with no badge.
    number: int | None = None
    #: Where the badge sits relative to the mark, as a unit direction. The
    #: default puts it up and to the left, clear of the mark.
    badge_direction: tuple[float, float] = (-1.0, -1.0)

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {
            "label": self.label,
            "shape": self.shape.value,
            "number": self.number,
            "target": {
                "x": self.target.x,
                "y": self.target.y,
                "width": self.target.width,
                "height": self.target.height,
            },
        }


@dataclass(frozen=True)
class FramePlacement:
    """Where a source-relative rectangle lands in the output frame, in pixels."""

    x: int
    y: int
    width: int
    height: int
    #: Whether the rectangle is wholly inside the frame. A cropped fit can put
    #: an annotation target off-screen, which must be reported rather than
    #: drawn at the edge as though it were visible.
    visible: bool

    @property
    def center(self) -> tuple[int, int]:
        """Pixel centre of the placed rectangle."""
        return (self.x + self.width // 2, self.y + self.height // 2)


def source_display_box(
    source_width: int,
    source_height: int,
    frame_width: int,
    frame_height: int,
    fit_mode: ShotFitMode,
) -> tuple[float, float, float, float]:
    """Where the source image lands in the frame: ``(x, y, width, height)``.

    Mirrors the renderer's non-distorting fit modes. ``CONTAIN`` scales to fit
    and leaves bars; ``COVER`` scales to fill and overflows the frame, so the
    returned box can start at a negative offset and be larger than the frame.
    ``CROP`` is treated as ``COVER`` here because the crop rectangle is a
    property of the shot, not of this mapping, and the caller that has one
    should pass the cropped dimensions as the source size.
    """
    if source_width <= 0 or source_height <= 0:
        raise ValueError(f"source size must be positive, got {source_width}x{source_height}")
    if frame_width <= 0 or frame_height <= 0:
        raise ValueError(f"frame size must be positive, got {frame_width}x{frame_height}")

    scale_x = frame_width / source_width
    scale_y = frame_height / source_height
    scale = min(scale_x, scale_y) if fit_mode is ShotFitMode.CONTAIN else max(scale_x, scale_y)

    width = source_width * scale
    height = source_height * scale
    return ((frame_width - width) / 2, (frame_height - height) / 2, width, height)


def map_source_rect(
    rect: SourceRect,
    *,
    source_width: int,
    source_height: int,
    frame_width: int,
    frame_height: int,
    fit_mode: ShotFitMode = ShotFitMode.CONTAIN,
) -> FramePlacement:
    """Map a source-relative rectangle into frame pixels under ``fit_mode``.

    This is the function that makes annotations survive scaling. Because it
    derives the placement from the same ratio the renderer uses, an annotation
    declared once is correct at 960x540 and 1920x1080, contained or covered,
    with no per-profile authoring.
    """
    offset_x, offset_y, display_width, display_height = source_display_box(
        source_width, source_height, frame_width, frame_height, fit_mode
    )

    x = offset_x + rect.x * display_width
    y = offset_y + rect.y * display_height
    width = rect.width * display_width
    height = rect.height * display_height

    visible = x >= 0 and y >= 0 and x + width <= frame_width and y + height <= frame_height
    return FramePlacement(
        x=round(x),
        y=round(y),
        width=max(1, round(width)),
        height=max(1, round(height)),
        visible=visible,
    )


def _boundary_point(
    placement: FramePlacement,
    *,
    towards: tuple[float, float],
    shape: MarkShape,
) -> tuple[float, float]:
    """The point on a mark's outline nearest ``towards``, in frame pixels.

    For a rectangle this is where the segment from the centre to ``towards``
    leaves the box; for an ellipse, where it leaves the ellipse. Both are solved
    analytically rather than by stepping along the line, so the result is exact
    and does not depend on a step size.
    """
    center_x, center_y = placement.center
    delta_x = towards[0] - center_x
    delta_y = towards[1] - center_y
    if delta_x == 0 and delta_y == 0:  # pragma: no cover - badge over the centre
        return (float(center_x), float(center_y))

    half_width = max(1.0, placement.width / 2)
    half_height = max(1.0, placement.height / 2)

    if shape is MarkShape.ELLIPSE:
        # Scale the direction so it lands on the unit circle in ellipse space.
        magnitude = ((delta_x / half_width) ** 2 + (delta_y / half_height) ** 2) ** 0.5
    else:
        # The box boundary: whichever axis saturates first.
        magnitude = max(abs(delta_x) / half_width, abs(delta_y) / half_height)

    if magnitude <= 0:  # pragma: no cover - guarded above
        return (float(center_x), float(center_y))
    return (center_x + delta_x / magnitude, center_y + delta_y / magnitude)


def render_annotation_layer(
    annotations: list[Annotation],
    brand: ChannelBrand,
    *,
    source_width: int,
    source_height: int,
    frame_width: int,
    frame_height: int,
    destination: Path,
    fit_mode: ShotFitMode = ShotFitMode.CONTAIN,
    mark_color: str | None = None,
    badge_text_color: str | None = None,
) -> list[FramePlacement]:
    """Draw every mark into one full-frame RGBA layer.

    Marks use the brand's loudest accent by default, which is the decorative,
    attention-directing job accents exist for.

    Returns each annotation's placement so the caller can report the ones that
    a crop pushed off-screen.
    """
    # Marks take the brand's loudest accent and badges its primary text,
    # unless the caller names something. An annotation is the one place an
    # accent sitting on arbitrary media is right rather than a contrast
    # problem: a mark is not text.
    if mark_color is None:
        mark_color = brand.role("accent_primary")
    if badge_text_color is None:
        badge_text_color = brand.role("text_primary")

    stroke = max(2, round(frame_height * STROKE_FRACTION))
    badge_radius = max(8, round(frame_height * BADGE_FRACTION))
    gap = max(4, round(frame_height * BADGE_GAP_FRACTION))

    colour = (*resolve_rgb(mark_color, brand), 255)
    badge_fill = colour
    badge_ink = (*resolve_rgb(badge_text_color, brand), 255)

    image = Image.new("RGBA", (frame_width, frame_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    placements: list[FramePlacement] = []
    for annotation in annotations:
        placement = map_source_rect(
            annotation.target,
            source_width=source_width,
            source_height=source_height,
            frame_width=frame_width,
            frame_height=frame_height,
            fit_mode=fit_mode,
        )
        placements.append(placement)

        box = (
            placement.x,
            placement.y,
            placement.x + placement.width,
            placement.y + placement.height,
        )
        if annotation.shape is MarkShape.ELLIPSE:
            draw.ellipse(box, outline=colour, width=stroke)
        else:
            draw.rectangle(box, outline=colour, width=stroke)

        if annotation.number is None:
            continue

        # Badge centre: out along the requested direction, clear of the mark,
        # then clamped so it stays inside the frame.
        direction_x, direction_y = annotation.badge_direction
        magnitude = max(1e-6, (direction_x**2 + direction_y**2) ** 0.5)
        unit_x, unit_y = direction_x / magnitude, direction_y / magnitude
        center_x, center_y = placement.center
        badge_x = center_x + unit_x * (placement.width / 2 + gap + badge_radius)
        badge_y = center_y + unit_y * (placement.height / 2 + gap + badge_radius)
        badge_x = min(max(badge_x, badge_radius), frame_width - badge_radius)
        badge_y = min(max(badge_y, badge_radius), frame_height - badge_radius)

        # Leader line from the badge to the mark's *edge*. Drawing it to the
        # centre instead puts a line straight across whatever the mark is
        # highlighting — obvious the moment a layer is rendered and looked at,
        # and invisible to every check that only counts marks.
        edge_x, edge_y = _boundary_point(
            placement, towards=(badge_x, badge_y), shape=annotation.shape
        )
        draw.line(
            [(round(badge_x), round(badge_y)), (round(edge_x), round(edge_y))],
            fill=colour,
            width=max(1, stroke // 2),
        )
        draw.ellipse(
            (
                round(badge_x - badge_radius),
                round(badge_y - badge_radius),
                round(badge_x + badge_radius),
                round(badge_y + badge_radius),
            ),
            fill=badge_fill,
        )

        _draw_badge_number(
            draw,
            brand,
            str(annotation.number),
            center=(round(badge_x), round(badge_y)),
            radius=badge_radius,
            fill=badge_ink,
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination, format="PNG")
    return placements


def _draw_badge_number(
    draw: ImageDraw.ImageDraw,
    brand: ChannelBrand,
    text: str,
    *,
    center: tuple[int, int],
    radius: int,
    fill: tuple[int, int, int, int],
) -> None:
    """Centre a callout number in its badge.

    Uses the **primary** face, not the accent one. The accent is Silkscreen, a
    pixel face, and a pixel digit inside a small circular badge reads as noise
    at preview resolution — visible on sight, and no automated check would have
    objected. The badge is a wayfinding element, so clarity beats register.
    """
    from PIL import ImageFont

    _, face = resolve_role(brand, TypeRole.LOWER_THIRD)
    size = max(8, round(radius * 1.1))
    try:
        font = (
            ImageFont.truetype(str(face.path), size=size)
            if face.path is not None
            else ImageFont.load_default(size=size)
        )
    except OSError:  # pragma: no cover - unreadable vendored font
        font = ImageFont.load_default(size=size)

    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    draw.text(
        (center[0] - (right - left) / 2 - left, center[1] - (bottom - top) / 2 - top),
        text,
        font=font,
        fill=fill,
    )


def annotation_text_size_fraction() -> float:
    """Size fraction used for annotation explanatory text, for legibility checks."""
    return spec_for(TypeRole.CAPTION).size_fraction
