"""Reusable card templates driven by channel brand configuration.

A template turns *content* ("this title, this subtitle") into overlays, making
every typographic and colour decision from the brand and the type scale rather
than from numbers written at the call site. That is the point: two title cards
built a month apart look the same because neither chose a font size.

Templates emit :class:`~polymation.schemas.timeline.Overlay` lists rather than
flattened images, so they ride the existing compositing, safe-text and caching
machinery unchanged — a template is not a second rendering path.

**Sizes are authored against the timeline's declared height**, not the render
profile's. The renderer scales pixel quantities by the profile/timeline ratio,
so a card built once is correct in both profiles. Passing a profile height here
instead would double-scale.

Text colours are *chosen*, not assumed: each template asks
:mod:`polymation.branding.legibility` for the palette colour with the best
contrast against the panel it sits on, and returns the legibility findings
alongside the overlays so a caller can surface them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from polymation.branding.legibility import (
    ContrastCheck,
    best_text_colour_for,
    check_contrast,
    check_text_legibility,
)
from polymation.branding.typography import (
    TypeRole,
    family_for_role,
    measure_role,
    spec_for,
)
from polymation.config.channel import ChannelBrand
from polymation.schemas.timeline import (
    Anchor,
    Overlay,
    OverlayKind,
    TextAlign,
    TextStyle,
)
from polymation.schemas.timing import FrameSpan
from polymation.validation.findings import Finding, Severity

#: The frame a timeline is authored against. Templates compute pixel sizes from
#: this; the renderer rescales for the actual profile.
DEFAULT_AUTHORING_HEIGHT = 1080
DEFAULT_AUTHORING_WIDTH = 1920

#: The decorative opening quote mark. A literal character rather than drawn
#: geometry, so it comes from the brand's own serif face.
OPENING_QUOTE_MARK = "\u201c"

#: Opacity used for a card's backing panel. High enough that text contrast is
#: dominated by the panel rather than by whatever is behind it.
PANEL_OPACITY = 0.88

#: Opacity for a lower third's backing bar.
BAR_OPACITY = 0.90


class TemplateName(str, Enum):
    """The card templates M0.3 provides."""

    TITLE_CARD = "title_card"
    LOWER_THIRD = "lower_third"
    QUOTE_CARD = "quote_card"
    COMPARISON = "comparison"
    END_CARD = "end_card"


@dataclass
class TemplateResult:
    """What a template produced."""

    template: TemplateName
    overlays: list[Overlay] = field(default_factory=list)
    #: Legibility findings for the text this template placed.
    findings: list[Finding] = field(default_factory=list)
    #: The background colour the shot beneath should use, so the card sits on
    #: the surface it was designed against.
    background_color: str = "palette:deep_indigo"
    #: Contrast measurements, for reporting.
    contrast: dict[str, ContrastCheck] = field(default_factory=dict)

    @property
    def legible(self) -> bool:
        """Whether every text element cleared the hard legibility floor."""
        return not any(finding.severity.value == "error" for finding in self.findings)

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {
            "template": self.template.value,
            "overlay_count": len(self.overlays),
            "overlay_ids": [overlay.overlay_id for overlay in self.overlays],
            "background_color": self.background_color,
            "legible": self.legible,
            "contrast": {name: check.to_dict() for name, check in self.contrast.items()},
            "findings": [finding.to_dict() for finding in self.findings],
        }


def _style_for(
    brand: ChannelBrand,
    role: TypeRole,
    *,
    authoring_height: int,
    color: str,
    background_color: str | None = None,
    background_opacity: float = 0.0,
    align: TextAlign = TextAlign.LEFT,
    max_width_fraction: float = 0.8,
) -> TextStyle:
    """Build a `TextStyle` for a type role from the brand and the scale."""
    spec = spec_for(role)
    family = family_for_role(brand, spec.family_role)
    return TextStyle(
        font_family=family,
        font_size_px=spec.size_px(authoring_height),
        color=color,
        background_color=background_color,
        background_opacity=background_opacity,
        padding_px=max(0, round(spec.size_px(authoring_height) * 0.40)),
        line_spacing_px=spec.line_spacing_px(authoring_height),
        max_width_fraction=max_width_fraction,
        align=align,
    )


@dataclass(frozen=True)
class _StackItem:
    """One element in a measured vertical stack."""

    role: TypeRole
    text: str
    max_width_fraction: float
    #: Extra space above this item, as a fraction of frame height.
    gap_fraction: float = 0.0


def _stack_offsets(
    brand: ChannelBrand,
    items: list[_StackItem],
    *,
    frame_width: int,
    frame_height: int,
) -> list[int]:
    """Vertical offsets that centre a stack of text blocks without overlap.

    Offsets are relative to the frame centre, which is what
    ``Anchor.MIDDLE_CENTER`` positions against. Heights come from
    :func:`measure_role`, so a title that wraps to two lines pushes the
    subtitle down instead of being drawn through it.
    """
    heights = [
        measure_role(
            brand,
            item.role,
            item.text,
            frame_width=frame_width,
            frame_height=frame_height,
            max_width_fraction=item.max_width_fraction,
        ).height
        for item in items
    ]
    gaps = [round(item.gap_fraction * frame_height) for item in items]

    total = sum(heights) + sum(gaps[1:])
    cursor = -total // 2
    offsets: list[int] = []

    for index, height in enumerate(heights):
        if index > 0:
            cursor += gaps[index]
        # Anchor centres each block, so offset to this block's own centre.
        offsets.append(cursor + height // 2)
        cursor += height

    return offsets


def _apply_case(text: str, role: TypeRole) -> str:
    """Uppercase the text if the role's spec asks for it."""
    return text.upper() if spec_for(role).uppercase else text


def _check(
    result: TemplateResult,
    brand: ChannelBrand,
    *,
    identifier: str,
    text: str,
    role: TypeRole,
    span: FrameSpan,
    fps: int,
    foreground: str,
    panel: str,
    panel_opacity: float,
) -> None:
    """Measure contrast and legibility for one text element, recording both."""
    contrast = check_contrast(foreground, panel, brand, background_opacity=panel_opacity)
    result.contrast[identifier] = contrast
    result.findings.extend(
        check_text_legibility(
            identifier=identifier,
            text=text,
            size_fraction=spec_for(role).size_fraction,
            duration_frames=span.duration_frames,
            fps=fps,
            contrast=contrast,
            location=f"template:{result.template.value}",
        )
    )


def title_card(
    brand: ChannelBrand,
    *,
    title: str,
    span: FrameSpan,
    subtitle: str | None = None,
    eyebrow: str | None = None,
    prefix: str = "title",
    fps: int = 30,
    authoring_height: int = DEFAULT_AUTHORING_HEIGHT,
    authoring_width: int = DEFAULT_AUTHORING_WIDTH,
    panel: str = "palette:deep_indigo",
) -> TemplateResult:
    """A full-frame opening card: optional eyebrow label, title, subtitle.

    The three elements are stacked from *measured* heights, so a title that
    wraps to two or three lines pushes the subtitle down rather than being
    drawn through it.
    """
    result = TemplateResult(template=TemplateName.TITLE_CARD, background_color=panel)
    text_color, _ = best_text_colour_for(panel, brand)
    accent_color = _accent_against(panel, brand)

    widths = {TypeRole.LABEL: 0.70, TypeRole.TITLE: 0.78, TypeRole.SUBTITLE: 0.68}
    items: list[_StackItem] = []
    if eyebrow:
        items.append(_StackItem(TypeRole.LABEL, eyebrow, widths[TypeRole.LABEL]))
    items.append(
        _StackItem(
            TypeRole.TITLE,
            title,
            widths[TypeRole.TITLE],
            gap_fraction=0.012 if eyebrow else 0.0,
        )
    )
    if subtitle:
        items.append(_StackItem(TypeRole.SUBTITLE, subtitle, widths[TypeRole.SUBTITLE], 0.022))

    offsets = _stack_offsets(
        brand, items, frame_width=authoring_width, frame_height=authoring_height
    )

    kinds = {
        TypeRole.LABEL: OverlayKind.COMPARISON_LABEL,
        TypeRole.TITLE: OverlayKind.TITLE,
        TypeRole.SUBTITLE: OverlayKind.SUBTITLE,
    }
    colors = {
        TypeRole.LABEL: accent_color,
        TypeRole.TITLE: text_color,
        TypeRole.SUBTITLE: accent_color,
    }
    suffixes = {
        TypeRole.LABEL: "eyebrow",
        TypeRole.TITLE: "title",
        TypeRole.SUBTITLE: "subtitle",
    }

    for item, offset in zip(items, offsets, strict=True):
        identifier = f"{prefix}-{suffixes[item.role]}"
        color = colors[item.role]
        result.overlays.append(
            Overlay(
                overlay_id=identifier,
                kind=kinds[item.role],
                span=span,
                anchor=Anchor.MIDDLE_CENTER,
                offset_y_px=offset,
                text=_apply_case(item.text, item.role),
                style=_style_for(
                    brand,
                    item.role,
                    authoring_height=authoring_height,
                    color=color,
                    align=TextAlign.CENTER,
                    max_width_fraction=item.max_width_fraction,
                ),
            )
        )
        _check(
            result,
            brand,
            identifier=identifier,
            text=item.text,
            role=item.role,
            span=span,
            fps=fps,
            foreground=color,
            panel=panel,
            panel_opacity=1.0,
        )

    return result


def lower_third(
    brand: ChannelBrand,
    *,
    primary: str,
    span: FrameSpan,
    secondary: str | None = None,
    prefix: str = "lower",
    fps: int = 30,
    authoring_height: int = DEFAULT_AUTHORING_HEIGHT,
    bar_color: str = "palette:deep_indigo",
    accent_color: str = "palette:crt_amber",
    offset_y_px: int = -200,
) -> TemplateResult:
    """A lower third: an accent rule, a bar, a primary line, optional secondary.

    ``offset_y_px`` defaults clear of burned-in captions, which sit lower.
    """
    result = TemplateResult(template=TemplateName.LOWER_THIRD)
    text_color, _ = best_text_colour_for(bar_color, brand)

    # A thin accent rule anchors the block without a heavy box.
    result.overlays.append(
        Overlay(
            overlay_id=f"{prefix}-rule",
            kind=OverlayKind.COLOR_PANEL,
            span=span,
            anchor=Anchor.BOTTOM_LEFT,
            offset_y_px=offset_y_px,
            fill_color=accent_color,
            width_fraction=0.006,
            height_fraction=0.085 if secondary else 0.055,
            opacity=1.0,
        )
    )

    role = TypeRole.LOWER_THIRD
    result.overlays.append(
        Overlay(
            overlay_id=f"{prefix}-primary",
            kind=OverlayKind.LOWER_THIRD,
            span=span,
            anchor=Anchor.BOTTOM_LEFT,
            offset_x_px=round(authoring_height * 0.022),
            offset_y_px=offset_y_px - (round(authoring_height * 0.030) if secondary else 0),
            text=primary,
            style=_style_for(
                brand,
                role,
                authoring_height=authoring_height,
                color=text_color,
                background_color=bar_color,
                background_opacity=BAR_OPACITY,
                max_width_fraction=0.56,
            ),
        )
    )
    _check(
        result,
        brand,
        identifier=f"{prefix}-primary",
        text=primary,
        role=role,
        span=span,
        fps=fps,
        foreground=text_color,
        panel=bar_color,
        panel_opacity=BAR_OPACITY,
    )

    if secondary:
        role = TypeRole.LOWER_THIRD_SUB
        result.overlays.append(
            Overlay(
                overlay_id=f"{prefix}-secondary",
                kind=OverlayKind.INFO_TEXT,
                span=span,
                anchor=Anchor.BOTTOM_LEFT,
                offset_x_px=round(authoring_height * 0.022),
                offset_y_px=offset_y_px + round(authoring_height * 0.032),
                text=secondary,
                style=_style_for(
                    brand,
                    role,
                    authoring_height=authoring_height,
                    color=accent_color,
                    background_color=bar_color,
                    background_opacity=BAR_OPACITY,
                    max_width_fraction=0.52,
                ),
            )
        )
        _check(
            result,
            brand,
            identifier=f"{prefix}-secondary",
            text=secondary,
            role=role,
            span=span,
            fps=fps,
            foreground=accent_color,
            panel=bar_color,
            panel_opacity=BAR_OPACITY,
        )

    return result


def quote_card(
    brand: ChannelBrand,
    *,
    quote: str,
    span: FrameSpan,
    attribution: str | None = None,
    prefix: str = "quote",
    fps: int = 30,
    authoring_height: int = DEFAULT_AUTHORING_HEIGHT,
    authoring_width: int = DEFAULT_AUTHORING_WIDTH,
    panel: str = "palette:deep_indigo",
) -> TemplateResult:
    """A pull quote, set in the brand's secondary (serif) face.

    The serif is what distinguishes quoted material from the channel's own
    narration — a typographic signal rather than a label saying "quote".
    """
    result = TemplateResult(template=TemplateName.QUOTE_CARD, background_color=panel)
    text_color, _ = best_text_colour_for(panel, brand)
    accent_color = _accent_against(panel, brand)

    items: list[_StackItem] = [
        _StackItem(TypeRole.WORDMARK, OPENING_QUOTE_MARK, 0.20),
        _StackItem(TypeRole.QUOTE, quote, 0.66, gap_fraction=0.004),
    ]
    if attribution:
        items.append(_StackItem(TypeRole.ATTRIBUTION, f"— {attribution}", 0.50, 0.030))

    offsets = _stack_offsets(
        brand, items, frame_width=authoring_width, frame_height=authoring_height
    )

    kinds = {
        TypeRole.WORDMARK: OverlayKind.INFO_TEXT,
        TypeRole.QUOTE: OverlayKind.INFO_TEXT,
        TypeRole.ATTRIBUTION: OverlayKind.COMPARISON_LABEL,
    }
    colors = {
        TypeRole.WORDMARK: accent_color,
        TypeRole.QUOTE: text_color,
        TypeRole.ATTRIBUTION: accent_color,
    }
    suffixes = {
        TypeRole.WORDMARK: "mark",
        TypeRole.QUOTE: "text",
        TypeRole.ATTRIBUTION: "attribution",
    }

    for item, offset in zip(items, offsets, strict=True):
        identifier = f"{prefix}-{suffixes[item.role]}"
        color = colors[item.role]
        result.overlays.append(
            Overlay(
                overlay_id=identifier,
                kind=kinds[item.role],
                span=span,
                anchor=Anchor.MIDDLE_CENTER,
                offset_y_px=offset,
                text=_apply_case(item.text, item.role),
                style=_style_for(
                    brand,
                    item.role,
                    authoring_height=authoring_height,
                    color=color,
                    align=TextAlign.CENTER,
                    max_width_fraction=item.max_width_fraction,
                ),
            )
        )
        # The decorative quote mark carries no information, so it is not held
        # to the reading-time rule.
        if item.role is not TypeRole.WORDMARK:
            _check(
                result,
                brand,
                identifier=identifier,
                text=item.text,
                role=item.role,
                span=span,
                fps=fps,
                foreground=color,
                panel=panel,
                panel_opacity=1.0,
            )

    return result


def comparison(
    brand: ChannelBrand,
    *,
    left_label: str,
    right_label: str,
    span: FrameSpan,
    heading: str | None = None,
    left_note: str | None = None,
    right_note: str | None = None,
    prefix: str = "cmp",
    fps: int = 30,
    authoring_height: int = DEFAULT_AUTHORING_HEIGHT,
    background: str = "palette:deep_indigo",
    left_panel: str | None = None,
    right_panel: str = "palette:vermilion",
) -> TemplateResult:
    """A two-column comparison: optional heading, two labelled panels.

    Each side's text colour is chosen against *its own* panel, so the two
    columns can use different backgrounds without one of them going illegible —
    which is what happens when a single text colour is hardcoded for both.
    """
    result = TemplateResult(template=TemplateName.COMPARISON, background_color=background)

    # Default the left panel to a colour that reads against the card rather
    # than to one that happens to match it.
    if left_panel is None:
        left_panel = _panel_against(background, brand, avoid=right_panel)

    for side_name, panel_spec in (("left", left_panel), ("right", right_panel)):
        check_panel_visible(
            result,
            brand,
            identifier=f"{prefix}-{side_name}-panel",
            panel=panel_spec,
            background=background,
            opacity=PANEL_OPACITY,
        )

    if heading:
        role = TypeRole.SUBTITLE
        # Only give the heading a backing panel if it needs one. Text that
        # already clears the contrast target on the card background reads
        # better without a box around it, and a panel added anyway is visual
        # noise competing with the columns it introduces.
        on_background, background_contrast = best_text_colour_for(background, brand)
        if background_contrast.comfortable:
            heading_panel = background
            heading_panel_opacity = 0.0
            heading_color = on_background
        else:
            heading_panel = _panel_against(background, brand)
            heading_panel_opacity = PANEL_OPACITY
            heading_color, _ = best_text_colour_for(heading_panel, brand)
        result.overlays.append(
            Overlay(
                overlay_id=f"{prefix}-heading",
                kind=OverlayKind.SUBTITLE,
                span=span,
                anchor=Anchor.TOP_CENTER,
                text=heading,
                style=_style_for(
                    brand,
                    role,
                    authoring_height=authoring_height,
                    color=heading_color,
                    background_color=(heading_panel if heading_panel_opacity > 0 else None),
                    background_opacity=heading_panel_opacity,
                    align=TextAlign.CENTER,
                    max_width_fraction=0.7,
                ),
            )
        )
        _check(
            result,
            brand,
            identifier=f"{prefix}-heading",
            text=heading,
            role=role,
            span=span,
            fps=fps,
            foreground=heading_color,
            panel="palette:deep_indigo",
            panel_opacity=PANEL_OPACITY,
        )

    for side, anchor, panel, label, note in (
        ("left", Anchor.MIDDLE_LEFT, left_panel, left_label, left_note),
        ("right", Anchor.MIDDLE_RIGHT, right_panel, right_label, right_note),
    ):
        result.overlays.append(
            Overlay(
                overlay_id=f"{prefix}-{side}-panel",
                kind=OverlayKind.COLOR_PANEL,
                span=span,
                anchor=anchor,
                fill_color=panel,
                width_fraction=0.40,
                height_fraction=0.46,
                opacity=PANEL_OPACITY,
            )
        )

        label_color, _ = best_text_colour_for(panel, brand)
        role = TypeRole.LABEL
        horizontal = round(authoring_height * 0.055)
        result.overlays.append(
            Overlay(
                overlay_id=f"{prefix}-{side}-label",
                kind=OverlayKind.COMPARISON_LABEL,
                span=span,
                anchor=anchor,
                offset_x_px=horizontal if side == "left" else -horizontal,
                offset_y_px=-round(authoring_height * 0.14),
                text=_apply_case(label, role),
                style=_style_for(
                    brand,
                    role,
                    authoring_height=authoring_height,
                    color=label_color,
                    align=TextAlign.LEFT if side == "left" else TextAlign.RIGHT,
                    max_width_fraction=0.34,
                ),
            )
        )
        _check(
            result,
            brand,
            identifier=f"{prefix}-{side}-label",
            text=label,
            role=role,
            span=span,
            fps=fps,
            foreground=label_color,
            panel=panel,
            panel_opacity=PANEL_OPACITY,
        )

        if note:
            role = TypeRole.BODY
            result.overlays.append(
                Overlay(
                    overlay_id=f"{prefix}-{side}-note",
                    kind=OverlayKind.INFO_TEXT,
                    span=span,
                    anchor=anchor,
                    offset_x_px=horizontal if side == "left" else -horizontal,
                    offset_y_px=round(authoring_height * 0.02),
                    text=note,
                    style=_style_for(
                        brand,
                        role,
                        authoring_height=authoring_height,
                        color=label_color,
                        align=TextAlign.LEFT if side == "left" else TextAlign.RIGHT,
                        max_width_fraction=0.34,
                    ),
                )
            )
            _check(
                result,
                brand,
                identifier=f"{prefix}-{side}-note",
                text=note,
                role=role,
                span=span,
                fps=fps,
                foreground=label_color,
                panel=panel,
                panel_opacity=PANEL_OPACITY,
            )

    return result


def end_card(
    brand: ChannelBrand,
    *,
    headline: str,
    span: FrameSpan,
    note: str | None = None,
    wordmark: bool = True,
    prefix: str = "end",
    fps: int = 30,
    authoring_height: int = DEFAULT_AUTHORING_HEIGHT,
    authoring_width: int = DEFAULT_AUTHORING_WIDTH,
    panel: str = "palette:deep_indigo",
    accent: str = "palette:vermilion",
) -> TemplateResult:
    """A closing card: a vermilion accent edge, optional wordmark, headline, note."""
    result = TemplateResult(template=TemplateName.END_CARD, background_color=panel)
    text_color, _ = best_text_colour_for(panel, brand)
    accent_color = _accent_against(panel, brand)

    # Accent edge down the left, echoing the M0.1 closing card. Offset by the
    # safe-area inset so it sits flush to the frame edge.
    result.overlays.append(
        Overlay(
            overlay_id=f"{prefix}-edge",
            kind=OverlayKind.COLOR_PANEL,
            span=span,
            anchor=Anchor.MIDDLE_LEFT,
            offset_x_px=-round(authoring_width * 0.05),
            fill_color=accent,
            width_fraction=0.018,
            height_fraction=1.0,
            opacity=1.0,
        )
    )

    items: list[_StackItem] = []
    if wordmark:
        items.append(_StackItem(TypeRole.LABEL, brand.name, 0.50))
    items.append(
        _StackItem(TypeRole.TITLE, headline, 0.72, gap_fraction=0.016 if wordmark else 0.0)
    )
    if note:
        items.append(_StackItem(TypeRole.FOOTNOTE, note, 0.60, 0.024))

    offsets = _stack_offsets(
        brand, items, frame_width=authoring_width, frame_height=authoring_height
    )

    kinds = {
        TypeRole.LABEL: OverlayKind.COMPARISON_LABEL,
        TypeRole.TITLE: OverlayKind.TITLE,
        TypeRole.FOOTNOTE: OverlayKind.INFO_TEXT,
    }
    colors = {
        TypeRole.LABEL: accent_color,
        TypeRole.TITLE: text_color,
        TypeRole.FOOTNOTE: accent_color,
    }
    suffixes = {
        TypeRole.LABEL: "wordmark",
        TypeRole.TITLE: "headline",
        TypeRole.FOOTNOTE: "note",
    }

    for item, offset in zip(items, offsets, strict=True):
        identifier = f"{prefix}-{suffixes[item.role]}"
        color = colors[item.role]
        result.overlays.append(
            Overlay(
                overlay_id=identifier,
                kind=kinds[item.role],
                span=span,
                anchor=Anchor.MIDDLE_CENTER,
                offset_y_px=offset,
                text=_apply_case(item.text, item.role),
                style=_style_for(
                    brand,
                    item.role,
                    authoring_height=authoring_height,
                    color=color,
                    align=TextAlign.CENTER,
                    max_width_fraction=item.max_width_fraction,
                ),
            )
        )
        _check(
            result,
            brand,
            identifier=identifier,
            text=item.text,
            role=item.role,
            span=span,
            fps=fps,
            foreground=color,
            panel=panel,
            panel_opacity=1.0,
        )

    return result


def caption_style(
    brand: ChannelBrand,
    *,
    authoring_height: int = DEFAULT_AUTHORING_HEIGHT,
    panel: str = "#000000",
    panel_opacity: float = 0.72,
) -> TextStyle:
    """The brand's burned-in caption style.

    Captions are the one element that must stay readable over arbitrary
    footage, so they keep a near-black backing panel rather than a brand colour:
    the panel's job is contrast, not identity.
    """
    text_color, _ = best_text_colour_for(panel, brand)
    return _style_for(
        brand,
        TypeRole.CAPTION,
        authoring_height=authoring_height,
        color=text_color,
        background_color=panel,
        background_opacity=panel_opacity,
        align=TextAlign.CENTER,
        max_width_fraction=0.80,
    )


#: Below this contrast ratio a panel is indistinguishable from what it sits
#: on. 1.2:1 is well under any legibility threshold; it means "the same colour".
MIN_PANEL_SEPARATION = 1.2


def check_panel_visible(
    result: TemplateResult,
    brand: ChannelBrand,
    *,
    identifier: str,
    panel: str,
    background: str,
    opacity: float,
) -> None:
    """Warn when a panel will not be distinguishable from its background.

    A deep-indigo panel at 88% opacity over a deep-indigo card simply vanishes,
    so the labels on it appear to float and the layout the template intended is
    not the layout that renders. Cheap to check, invisible to review.
    """
    separation = check_contrast(panel, background, brand, background_opacity=opacity)
    if separation.ratio < MIN_PANEL_SEPARATION:
        result.findings.append(
            Finding(
                severity=Severity.WARNING,
                code="panel_indistinguishable_from_background",
                message=(
                    f"{identifier} uses {panel!r} on a {background!r} background "
                    f"({separation.ratio:.2f}:1). The panel will be invisible; choose a "
                    f"different panel colour or a different card background."
                ),
                location=f"template:{result.template.value}",
            )
        )


def _accent_against(panel: str, brand: ChannelBrand) -> str:
    """The best-contrasting *accent* colour for a panel.

    Excludes the single best colour, which templates use for primary text, so
    accent and body text are visibly different while both stay legible. Falls
    back to the primary choice if nothing else clears the floor.
    """
    primary, _ = best_text_colour_for(panel, brand)
    candidates: list[tuple[str, ContrastCheck]] = []

    for name in sorted(type(brand.palette).model_fields):
        spec = f"palette:{name}"
        if spec == primary:
            continue
        check = check_contrast(spec, panel, brand)
        if check.legible:
            candidates.append((spec, check))

    if not candidates:
        return primary
    return max(candidates, key=lambda item: item[1].ratio)[0]


def _panel_against(background: str, brand: ChannelBrand, *, avoid: str | None = None) -> str:
    """A palette colour that is clearly distinguishable from ``background``.

    Picks the lowest-contrast colour that still clears the separation floor, so
    a panel reads as a panel without shouting louder than the content on it.
    """
    candidates: list[tuple[str, float]] = []
    for name in sorted(type(brand.palette).model_fields):
        spec = f"palette:{name}"
        if spec == background or spec == avoid:
            continue
        ratio = check_contrast(spec, background, brand).ratio
        if ratio >= MIN_PANEL_SEPARATION:
            candidates.append((spec, ratio))

    if not candidates:  # pragma: no cover - the palette always offers one
        return background
    return min(candidates, key=lambda item: item[1])[0]


def all_templates() -> tuple[TemplateName, ...]:
    """Every template name, for diagnostics and the showcase fixture."""
    return tuple(TemplateName)
