"""Rendering text to pixels with Pillow.

**This module is the reason arbitrary text is safe in this pipeline.** Text
never reaches FFmpeg. It is wrapped, measured and drawn into an RGBA image
here, and FFmpeg only ever receives that image's *path* as one element of an
argument vector. Apostrophes, colons, commas, percent signs, backslashes,
newlines, emoji and right-to-left scripts are pixels by the time FFmpeg sees
anything, so there is no filter-expression escaping to get wrong.

Compare the alternative: FFmpeg's ``drawtext`` requires escaping ``:`` ``'``
``\\`` ``%`` and more, with rules that differ between the filter-graph parser
and the filter itself. Getting that wrong on operator-supplied text is a
command-injection-shaped bug. Not doing it at all removes the class of bug.

See docs/DECISIONS.md D-016.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from polymation.config.channel import ChannelBrand
from polymation.rendering.colors import resolve_rgb, resolve_rgba
from polymation.rendering.fixtures import FontResolution, load_font, resolve_font
from polymation.rendering.glyphs import (
    Script,
    contains_japanese,
    missing_for_text,
    split_script_runs,
)
from polymation.schemas.timeline import GradientDirection, TextAlign, TextStyle

#: Hard cap on a rendered text image, as a guard against a pathological style.
MAX_TEXT_IMAGE_PIXELS = 8192 * 8192

#: Exponent shaping a scrim's alpha ramp.
#:
#: 3.0 leaves 12% opacity at the vertical centre of a full-frame scrim and 42%
#: at three-quarters height, so protection is concentrated where text sits.
#: A linear ramp (1.0) would be 50% at the centre, which hazes the subject.
GRADIENT_EASE = 3.0

#: Characters treated as explicit line breaks in overlay text.
_LINE_BREAKS = ("\r\n", "\r", "\n")


@dataclass(frozen=True)
class RenderedText:
    """A text overlay rendered to an RGBA image on disk."""

    path: Path
    width: int
    height: int
    #: The lines actually drawn, after wrapping. Useful for assertions and for
    #: reporting when a caption was longer than its permitted line count.
    lines: tuple[str, ...]
    font: FontResolution
    #: Whether `max_lines` forced lines to be dropped. Reported so a caption
    #: that did not fit is visible rather than quietly shortened.
    truncated: bool = False
    #: The face that drew Japanese runs, when the text contained any.
    japanese_font: FontResolution | None = None
    #: Distinct characters no available face could draw. Non-empty means the
    #: image contains tofu boxes, which is why `render_overlay` refuses to use
    #: it for a production render.
    missing_characters: tuple[str, ...] = ()

    @property
    def used_fallback_font(self) -> bool:
        """Whether the requested family was unavailable and substituted."""
        if self.japanese_font is not None and self.japanese_font.is_fallback:
            return True
        return self.font.is_fallback

    @property
    def has_unrenderable_text(self) -> bool:
        """Whether any character resolved to no glyph at all."""
        return bool(self.missing_characters)


def normalise_linebreaks(text: str) -> list[str]:
    """Split ``text`` on any line-break convention, preserving blank lines."""
    normalised = text
    for sequence in _LINE_BREAKS:
        normalised = normalised.replace(sequence, "\n")
    return normalised.split("\n")


def wrap_text(
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width_px: int,
) -> list[str]:
    """Wrap ``text`` to ``max_width_px``, respecting explicit line breaks.

    Words longer than the available width are broken mid-word rather than
    allowed to overflow the frame — a long URL or an unspaced CJK run must still
    stay inside the safe area.
    """
    if max_width_px <= 0:
        raise ValueError(f"max_width_px must be positive, got {max_width_px}")

    def measure(candidate: str) -> int:
        left, _, right, _ = font.getbbox(candidate)
        return right - left

    lines: list[str] = []
    for paragraph in normalise_linebreaks(text):
        if not paragraph.strip():
            lines.append("")
            continue

        current = ""
        for word in paragraph.split(" "):
            attempt = word if not current else f"{current} {word}"
            if measure(attempt) <= max_width_px:
                current = attempt
                continue

            if current:
                lines.append(current)
                current = ""

            # The word alone may still be too wide; break it by character.
            if measure(word) <= max_width_px:
                current = word
                continue

            chunk = ""
            for character in word:
                if measure(chunk + character) <= max_width_px or not chunk:
                    chunk += character
                else:
                    lines.append(chunk)
                    chunk = character
            current = chunk

        if current:
            lines.append(current)

    return lines or [""]


# --- Mixed-script layout -------------------------------------------------
#
# Only used when a string actually contains Japanese. A Latin-only string
# follows the original single-font path untouched, so every pre-M0.3.1 render
# produces the same bytes it did before and the existing tests still pin it.


@dataclass(frozen=True)
class FaceSet:
    """The faces available to draw one string: the brand's, and the Japanese one."""

    latin: ImageFont.FreeTypeFont
    latin_resolution: FontResolution
    japanese: ImageFont.FreeTypeFont | None = None
    japanese_resolution: FontResolution | None = None

    def font_for(self, script: Script) -> ImageFont.FreeTypeFont:
        """The face that draws ``script``, falling back to Latin when unset.

        Falling back here is not a silent substitution: the caller has already
        recorded the uncovered characters, so the tofu is reported even though
        it is drawn.
        """
        if script is Script.JAPANESE and self.japanese is not None:
            return self.japanese
        return self.latin

    def resolution_for(self, script: Script) -> FontResolution:
        """The resolution record matching :meth:`font_for`."""
        if script is Script.JAPANESE and self.japanese_resolution is not None:
            return self.japanese_resolution
        return self.latin_resolution

    @property
    def fonts(self) -> tuple[ImageFont.FreeTypeFont, ...]:
        """Every face in the set, for computing a shared line height."""
        return (self.latin,) if self.japanese is None else (self.latin, self.japanese)


def build_face_set(style: TextStyle, size_px: int, *, text: str = "") -> FaceSet:
    """Resolve ``style`` to the faces needed to draw ``text``.

    The Japanese face is resolved only when the text needs it, so a Latin-only
    overlay never loads a 4.5 MB CJK font.
    """
    latin_resolution = resolve_font(style.font_family)
    latin = load_font(latin_resolution, size_px)

    if style.japanese_font_family is None or not contains_japanese(text):
        return FaceSet(latin=latin, latin_resolution=latin_resolution)

    japanese_resolution = resolve_font(style.japanese_font_family)
    return FaceSet(
        latin=latin,
        latin_resolution=latin_resolution,
        japanese=load_font(japanese_resolution, size_px),
        japanese_resolution=japanese_resolution,
    )


def measure_runs(text: str, faces: FaceSet) -> int:
    """Advance width of ``text`` laid out run by run.

    Uses each face's advance width rather than ink extents, because runs are
    placed end to end and the advance is what determines where the next one
    starts.
    """
    total = 0.0
    for run in split_script_runs(text):
        total += faces.font_for(run.script).getlength(run.text)
    return round(total)


def line_metrics(faces: FaceSet) -> tuple[int, int]:
    """Shared ``(ascent, descent)`` across every face in the set.

    One line height for the whole block, taken as the maximum of each face's
    metrics. Per-face line heights would make a line containing Japanese taller
    than its neighbours and the block would jitter.
    """
    ascents = []
    descents = []
    for font in faces.fonts:
        ascent, descent = font.getmetrics()
        ascents.append(ascent)
        descents.append(descent)
    return max(ascents), max(descents)


def missing_glyphs(text: str, faces: FaceSet) -> tuple[str, ...]:
    """Characters that the face chosen for them cannot actually draw.

    Thin wrapper over :func:`polymation.rendering.glyphs.missing_for_text`, so
    the renderer and the timeline validator cannot drift apart on what counts
    as unrenderable. This is the check that makes "renders correctly" a verified
    claim rather than an assumption.
    """
    japanese = faces.japanese_resolution.path if faces.japanese_resolution else None
    return tuple(
        missing_for_text(text, latin_path=faces.latin_resolution.path, japanese_path=japanese)
    )


def wrap_runs(text: str, faces: FaceSet, max_width_px: int) -> list[str]:
    """Wrap mixed-script ``text`` to ``max_width_px``.

    Japanese does not use spaces, so a kana or kanji run is broken by character
    the way :func:`wrap_text` breaks an over-long word — which is also how
    Japanese line breaking actually works, give or take the kinsoku rules this
    deliberately does not implement.
    """
    if max_width_px <= 0:
        raise ValueError(f"max_width_px must be positive, got {max_width_px}")

    def measure(candidate: str) -> int:
        return measure_runs(candidate, faces)

    lines: list[str] = []
    for paragraph in normalise_linebreaks(text):
        if not paragraph.strip():
            lines.append("")
            continue

        current = ""
        for token in _breakable_tokens(paragraph):
            attempt = current + token
            if measure(attempt.strip()) <= max_width_px or not current:
                current = attempt
                continue
            lines.append(current.strip())
            current = token.lstrip() if token.strip() else ""

        if current.strip():
            lines.append(current.strip())

    return lines or [""]


def _breakable_tokens(paragraph: str) -> list[str]:
    """Split a paragraph into the smallest units a line may break between.

    Latin breaks between words, Japanese between characters. Trailing spaces
    stay attached to the token before them so a break never leaves a line
    starting with a space.
    """
    tokens: list[str] = []
    for run in split_script_runs(paragraph):
        if run.script is Script.JAPANESE:
            tokens.extend(run.text)
            continue
        parts = run.text.split(" ")
        for index, part in enumerate(parts):
            if index < len(parts) - 1:
                tokens.append(f"{part} ")
            elif part:
                tokens.append(part)
    return tokens or [paragraph]


def render_text_image(
    text: str,
    style: TextStyle,
    *,
    frame_width: int,
    frame_height: int,
    destination: Path,
    brand: ChannelBrand | None = None,
    max_lines: int | None = None,
) -> RenderedText:
    """Render ``text`` to an RGBA PNG at ``destination``.

    The image is sized to its content plus padding, never to the whole frame, so
    compositing cost is proportional to the text rather than the canvas.

    Args:
        text: arbitrary text. No escaping is required or performed.
        style: typography and box styling.
        frame_width: output frame width, used to resolve ``max_width_fraction``.
        frame_height: output frame height, used only to bound the result.
        destination: where to write the PNG.
        brand: channel brand, for resolving ``palette:`` colours.
        max_lines: truncate to this many lines, appending an ellipsis. ``None``
            keeps every line.

    Raises:
        ValueError: if the resolved image would exceed the pixel guard.
    """
    faces = build_face_set(style, style.font_size_px, text=text)
    resolution = faces.latin_resolution
    font = faces.latin
    mixed = faces.japanese is not None

    available_width = max(1, int(frame_width * style.max_width_fraction) - 2 * style.padding_px)
    if mixed:
        lines = wrap_runs(text, faces, available_width)
    else:
        lines = wrap_text(text, font, available_width)

    truncated = max_lines is not None and len(lines) > max_lines
    if truncated:
        lines = lines[:max_lines]
        if lines:
            lines[-1] = lines[-1].rstrip() + "\u2026"

    if mixed:
        ascent, descent = line_metrics(faces)
    else:
        ascent, descent = font.getmetrics()
    line_height = ascent + descent
    text_width = 0
    for line in lines:
        if not line:
            continue
        if mixed:
            text_width = max(text_width, measure_runs(line, faces))
        else:
            left, _, right, _ = font.getbbox(line)
            text_width = max(text_width, right - left)

    text_height = len(lines) * line_height + max(0, len(lines) - 1) * style.line_spacing_px

    box_width = min(frame_width, text_width + 2 * style.padding_px)
    box_height = min(frame_height, text_height + 2 * style.padding_px)
    box_width = max(1, box_width)
    box_height = max(1, box_height)

    if box_width * box_height > MAX_TEXT_IMAGE_PIXELS:
        raise ValueError(
            f"text overlay would render at {box_width}x{box_height}, beyond the "
            f"{MAX_TEXT_IMAGE_PIXELS}-pixel guard. Reduce font_size_px or "
            f"max_width_fraction."
        )

    background = (
        resolve_rgba(style.background_color, style.background_opacity, brand)
        if style.background_color is not None
        else (0, 0, 0, 0)
    )
    image = Image.new("RGBA", (box_width, box_height), background)
    draw = ImageDraw.Draw(image)
    fill = (*resolve_rgb(style.color, brand), 255)

    cursor_y = style.padding_px
    for line in lines:
        if line and mixed:
            line_width = measure_runs(line, faces)
            if style.align is TextAlign.CENTER:
                cursor_x = (box_width - line_width) // 2
            elif style.align is TextAlign.RIGHT:
                cursor_x = box_width - style.padding_px - line_width
            else:
                cursor_x = style.padding_px
            # Runs share a baseline. Drawing from the ascender top instead would
            # step Japanese up or down relative to the Latin beside it, because
            # the two faces have different ascents.
            baseline = cursor_y + ascent
            for run in split_script_runs(line):
                run_font = faces.font_for(run.script)
                draw.text((cursor_x, baseline), run.text, font=run_font, fill=fill, anchor="ls")
                cursor_x += round(run_font.getlength(run.text))
        elif line:
            left, _, right, _ = font.getbbox(line)
            line_width = right - left
            if style.align is TextAlign.CENTER:
                cursor_x = (box_width - line_width) // 2 - left
            elif style.align is TextAlign.RIGHT:
                cursor_x = box_width - style.padding_px - line_width - left
            else:
                cursor_x = style.padding_px - left
            draw.text((cursor_x, cursor_y), line, font=font, fill=fill)
        cursor_y += line_height + style.line_spacing_px

    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination, format="PNG")

    return RenderedText(
        path=destination,
        width=box_width,
        height=box_height,
        lines=tuple(lines),
        font=resolution,
        truncated=truncated,
        japanese_font=faces.japanese_resolution,
        missing_characters=missing_glyphs("".join(lines), faces),
    )


def render_color_panel(
    *,
    width: int,
    height: int,
    fill_color: str,
    opacity: float,
    destination: Path,
    brand: ChannelBrand | None = None,
    gradient: GradientDirection | None = None,
) -> RenderedText:
    """Render a colour panel as an RGBA PNG, flat or faded.

    Returned as a :class:`RenderedText` with no lines, so panels and text
    overlays share one compositing path.

    With ``gradient``, the panel fades from ``opacity`` at the named edge to
    fully transparent at the opposite one. That is what lets text sit over
    full-bleed imagery without a box around it — the composition the owner
    asked for and a flat panel cannot give.
    """
    if width <= 0 or height <= 0:
        raise ValueError(f"panel size must be positive, got {width}x{height}")
    if width * height > MAX_TEXT_IMAGE_PIXELS:
        raise ValueError(f"panel {width}x{height} exceeds the pixel guard")

    if gradient is not None:
        image = _render_gradient(
            width=width,
            height=height,
            fill_color=fill_color,
            opacity=opacity,
            direction=gradient,
            brand=brand,
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        image.save(destination, format="PNG")
        return RenderedText(
            path=destination,
            width=width,
            height=height,
            lines=(),
            font=FontResolution(requested_family="(none)", path=None, is_fallback=False),
        )

    image = Image.new("RGBA", (width, height), resolve_rgba(fill_color, opacity, brand))
    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination, format="PNG")

    return RenderedText(
        path=destination,
        width=width,
        height=height,
        lines=(),
        font=FontResolution(requested_family="(none)", path=None, is_fallback=False),
    )


def _render_gradient(
    *,
    width: int,
    height: int,
    fill_color: str,
    opacity: float,
    direction: GradientDirection,
    brand: ChannelBrand | None = None,
) -> Image.Image:
    """A one-axis alpha ramp in ``fill_color``.

    Built as a thin gradient and resized, rather than drawn pixel by pixel: a
    1920x1080 scrim is two million pixels and a Python loop over them is slow
    enough to show up in a render.

    The ramp is **eased**, not linear. A linear fade across a full frame leaves
    a third of its opacity at the vertical centre, which hazes the subject and
    reads as a grey wash; the exponent concentrates the protection in the last
    third where the text actually sits and leaves the top of the image clean.
    """
    red, green, blue = resolve_rgb(fill_color, brand)
    peak = round(max(0.0, min(1.0, opacity)) * 255)

    vertical = direction in (GradientDirection.FROM_BOTTOM, GradientDirection.FROM_TOP)
    steps = max(2, (height if vertical else width))
    ramp = Image.new("L", (1, steps) if vertical else (steps, 1))
    pixels = ramp.load()

    for index in range(steps):
        position = index / (steps - 1)
        if direction in (GradientDirection.FROM_TOP, GradientDirection.FROM_LEFT):
            position = 1.0 - position
        # Opaque at the named edge: position 1.0 is the bottom or the right.
        alpha = round(peak * (position**GRADIENT_EASE))
        if vertical:
            pixels[0, index] = alpha
        else:
            pixels[index, 0] = alpha

    alpha_channel = ramp.resize((width, height), Image.BILINEAR)
    image = Image.new("RGBA", (width, height), (red, green, blue, 0))
    image.putalpha(alpha_channel)
    return image
