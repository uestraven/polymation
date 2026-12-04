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

from polymation.branding.annotations import Annotation, FramePlacement
from polymation.branding.legibility import (
    ContrastCheck,
    best_text_colour_for,
    check_contrast,
    check_text_legibility,
)
from polymation.branding.surfaces import (
    TEXT_BEARING,
    Surface,
    is_decorative_only,
    pairing_permitted,
    scheme_for,
)
from polymation.branding.typography import (
    TypeRole,
    family_for_role,
    japanese_family_for_role,
    measure_role,
    spec_for,
)
from polymation.config.channel import ChannelBrand
from polymation.schemas.timeline import (
    Anchor,
    Overlay,
    OverlayKind,
    ShotFitMode,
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
    """The eight templates the channel's visual language is built from.

    ``LOWER_THIRD`` is the reusable component the others compose with; the rest
    are whole-frame layouts. The ``T0n`` numbering in the documentation maps to
    these names in :data:`TEMPLATE_NUMBERS`.
    """

    TITLE_CARD = "title_card"
    ARCHIVAL_SHOWCASE = "archival_showcase"
    COMPARISON = "comparison"
    HISTORICAL_TIMELINE = "historical_timeline"
    ANNOTATED_EVIDENCE = "annotated_evidence"
    QUOTE_CARD = "quote_card"
    CHAPTER_MARKER = "chapter_marker"
    END_CARD = "end_card"
    LOWER_THIRD = "lower_third"


#: The requirement numbering used in the milestone and the review package.
TEMPLATE_NUMBERS: dict[TemplateName, str] = {
    TemplateName.TITLE_CARD: "T01",
    TemplateName.ARCHIVAL_SHOWCASE: "T02",
    TemplateName.COMPARISON: "T03",
    TemplateName.HISTORICAL_TIMELINE: "T04",
    TemplateName.ANNOTATED_EVIDENCE: "T05",
    TemplateName.QUOTE_CARD: "T06",
    TemplateName.CHAPTER_MARKER: "T07",
    TemplateName.END_CARD: "T08",
    TemplateName.LOWER_THIRD: "component",
}


@dataclass
class TemplateResult:
    """What a template produced."""

    template: TemplateName
    overlays: list[Overlay] = field(default_factory=list)
    #: Legibility findings for the text this template placed.
    findings: list[Finding] = field(default_factory=list)
    #: How the shot beneath should be fitted, when the template is a
    #: media-bearing one. ``None`` for the pure cards.
    archival_fit: ArchivalFit | None = None
    #: The colour the letterbox or pillarbox bars should be, for a
    #: media-bearing template. ``None`` for the pure cards.
    pillarbox_color: str | None = None
    #: Whether the layout asserts that distances mean elapsed time. Only a
    #: proportionally placed timeline does; recorded so nothing can claim
    #: chronological spacing it did not draw.
    implies_chronology: bool = False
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
    """Build a `TextStyle` for a type role from the brand and the scale.

    Every style carries the role's Japanese companion, so any card can take a
    Japanese title without the caller doing anything. A template that omitted
    it would render tofu, or — since M0.3.1 — be refused outright.
    """
    spec = spec_for(role)
    family = family_for_role(brand, spec.family_role)
    return TextStyle(
        font_family=family,
        japanese_font_family=japanese_family_for_role(brand, spec.family_role),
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
    pillar: str | None = None,
    release_info: str | None = None,
    source_label: str | None = None,
    prefix: str = "title",
    fps: int = 30,
    authoring_height: int = DEFAULT_AUTHORING_HEIGHT,
    authoring_width: int = DEFAULT_AUTHORING_WIDTH,
    panel: str = "palette:deep_indigo",
    over_media: bool = False,
) -> TemplateResult:
    """The editorial opening: content pillar, title, subtitle, release and source.

    The stack is built from *measured* heights, so a title that wraps to two or
    three lines pushes everything below it down rather than being drawn through
    — the first defect M0.3 found by rendering a card and looking at it.

    Args:
        pillar: the channel's content pillar, set as the eyebrow. Preferred over
            ``eyebrow`` when the text is a pillar name, because that is what the
            editorial standard asks the opening to declare; ``eyebrow`` remains
            for free-form text and wins if both are given.
        release_info: release year, platform or studio — the line that dates the
            subject. Sits below the subtitle in the supporting face.
        source_label: provenance of the primary subject media, e.g. "Author's
            capture". Bottom-right in the smallest role, because it is a
            citation rather than part of the composition.
        over_media: draw a full-frame scrim behind the stack. Required when the
            card sits over the primary subject's image or video rather than a
            flat panel: without it, contrast depends on the media, which no
            check can verify in advance (see M-20).
    """
    result = TemplateResult(template=TemplateName.TITLE_CARD, background_color=panel)
    text_color, _ = best_text_colour_for(panel, brand)
    accent_color = _accent_against(panel, brand)

    if over_media:
        # A scrim, not a tint: the stack's contrast must come from something
        # this template controls, and the media beneath is not that.
        result.overlays.append(
            Overlay(
                overlay_id=f"{prefix}-scrim",
                kind=OverlayKind.COLOR_PANEL,
                span=span,
                anchor=Anchor.MIDDLE_CENTER,
                width_fraction=1.0,
                height_fraction=1.0,
                fill_color=panel,
                opacity=PANEL_OPACITY,
            )
        )

    eyebrow_text = eyebrow or pillar

    widths = {
        TypeRole.LABEL: 0.70,
        TypeRole.TITLE: 0.78,
        TypeRole.SUBTITLE: 0.68,
        TypeRole.BODY: 0.60,
    }
    items: list[_StackItem] = []
    if eyebrow_text:
        items.append(_StackItem(TypeRole.LABEL, eyebrow_text, widths[TypeRole.LABEL]))
    items.append(
        _StackItem(
            TypeRole.TITLE,
            title,
            widths[TypeRole.TITLE],
            gap_fraction=0.012 if eyebrow_text else 0.0,
        )
    )
    if subtitle:
        items.append(_StackItem(TypeRole.SUBTITLE, subtitle, widths[TypeRole.SUBTITLE], 0.022))
    if release_info:
        items.append(_StackItem(TypeRole.BODY, release_info, widths[TypeRole.BODY], 0.020))

    offsets = _stack_offsets(
        brand, items, frame_width=authoring_width, frame_height=authoring_height
    )

    kinds = {
        TypeRole.LABEL: OverlayKind.COMPARISON_LABEL,
        TypeRole.TITLE: OverlayKind.TITLE,
        TypeRole.SUBTITLE: OverlayKind.SUBTITLE,
        TypeRole.BODY: OverlayKind.INFO_TEXT,
    }
    colors = {
        TypeRole.LABEL: accent_color,
        TypeRole.TITLE: text_color,
        TypeRole.SUBTITLE: accent_color,
        TypeRole.BODY: text_color,
    }
    suffixes = {
        TypeRole.LABEL: "eyebrow",
        TypeRole.TITLE: "title",
        TypeRole.SUBTITLE: "subtitle",
        TypeRole.BODY: "release",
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

    if source_label:
        identifier = f"{prefix}-source"
        result.overlays.append(
            Overlay(
                overlay_id=identifier,
                kind=OverlayKind.INFO_TEXT,
                span=span,
                anchor=Anchor.BOTTOM_RIGHT,
                text=source_label,
                style=_style_for(
                    brand,
                    TypeRole.FOOTNOTE,
                    authoring_height=authoring_height,
                    color=accent_color,
                    align=TextAlign.RIGHT,
                    max_width_fraction=0.40,
                ),
            )
        )
        _check(
            result,
            brand,
            identifier=identifier,
            text=source_label,
            role=TypeRole.FOOTNOTE,
            span=span,
            fps=fps,
            foreground=accent_color,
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
    right_panel: str | None = None,
) -> TemplateResult:
    """A two-column comparison: optional heading, two labelled panels.

    Each side's text colour is chosen against *its own* panel, so the two
    columns can use different backgrounds without one of them going illegible —
    which is what happens when a single text colour is hardcoded for both.

    Both panels default to text-bearing surfaces. The right one used to default
    to vermilion, which measured 4.46:1 after blending and carried a warning on
    every comparison card ever built; vermilion is the accent, and the accent
    does not sit behind labels (see ``surfaces.py``).
    """
    result = TemplateResult(template=TemplateName.COMPARISON, background_color=background)

    # Default both panels to colours that read against the card rather than to
    # ones that happen to match it. The two sides are deliberately allowed to
    # differ: a comparison reads better when the columns are distinguishable.
    if right_panel is None:
        right_panel = _panel_against(background, brand)
    if left_panel is None:
        left_panel = _panel_against(background, brand, avoid=right_panel)
        if left_panel == background:
            # Only one permitted surface differs from the card; share it rather
            # than fall back onto the background, which would make the panel
            # invisible — the second defect M0.3 found by looking at a render.
            left_panel = right_panel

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
    accent and body text are visibly different while both stay comfortable.
    Also excludes the decorative-only colours, which may not carry text at all.

    Falls back to the primary choice when nothing else qualifies. On parchment
    that is what happens — amber measures 1.75:1 and vermilion is decorative —
    so a light card differentiates its supporting text by *size* instead of
    colour, which the type scale already does. Reaching for a colour that
    nearly works would be the wrong trade.
    """
    primary, _ = best_text_colour_for(panel, brand)
    candidates: list[tuple[str, ContrastCheck]] = []

    for name in sorted(type(brand.palette).model_fields):
        spec = f"palette:{name}"
        # Skip the primary (so accent and body text differ), anything barred by
        # role, and the decorative-only colours. The last exclusion is the point
        # of this function existing after M0.3.1: picking purely by measurement
        # chose vermilion for a quotation's attribution on parchment at 3.79:1 —
        # under target, and the accent doing a text colour's job again.
        if spec == primary or is_decorative_only(spec) or not pairing_permitted(spec, panel):
            continue
        check = check_contrast(spec, panel, brand)
        if check.comfortable:
            candidates.append((spec, check))

    if not candidates:
        return primary
    return max(candidates, key=lambda item: item[1].ratio)[0]


def _panel_against(background: str, brand: ChannelBrand, *, avoid: str | None = None) -> str:
    """A text-bearing palette colour clearly distinguishable from ``background``.

    Restricted to :data:`~polymation.branding.surfaces.TEXT_BEARING` since
    M0.3.1. Before that this picked purely by measurement and chose vermilion
    for a panel on an indigo card — legible at 4.46:1 after blending, under the
    comfort target, and wrong for the brand, because vermilion is the accent and
    an accent carrying labels stops reading as an accent.

    Among the permitted surfaces it still takes the lowest contrast that clears
    the separation floor, so a panel reads as a panel without shouting over the
    content on it.
    """
    candidates: list[tuple[str, float]] = []
    for name in TEXT_BEARING:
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


# --- T02 Archival media showcase ---------------------------------------------
#
# A media-bearing layout rather than a card: the source fills the frame and the
# template contributes a metadata block, optional branded pillarbox panels and
# an explicit fit recommendation. It deliberately does not touch the shot — the
# renderer's existing non-distorting fit modes already do that work, so this is
# a thin composition layer over them (D-022).


#: Aspect ratios the channel's archival material actually comes in.
ACADEMY_RATIO = 4 / 3
WIDESCREEN_RATIO = 16 / 9

#: Opacity for a pillarbox panel. Opaque: the point is to hide whatever the
#: renderer put in the bars, not to tint it.
PILLARBOX_OPACITY = 1.0


@dataclass(frozen=True)
class ArchivalFit:
    """How a source should be fitted, and what is left over.

    ``pillarbox_fraction`` is the width of *one* bar as a fraction of the frame.
    Zero means the source already fills the frame horizontally.
    """

    fit_mode: ShotFitMode
    source_ratio: float
    pillarbox_fraction: float

    @property
    def needs_pillarbox(self) -> bool:
        """Whether fitting leaves bars wide enough to be worth dressing."""
        return self.pillarbox_fraction > 0.01

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {
            "fit_mode": self.fit_mode.value,
            "source_ratio": round(self.source_ratio, 4),
            "pillarbox_fraction": round(self.pillarbox_fraction, 4),
            "needs_pillarbox": self.needs_pillarbox,
        }


def archival_fit(
    source_width: int,
    source_height: int,
    *,
    frame_ratio: float = WIDESCREEN_RATIO,
) -> ArchivalFit:
    """Decide how to fit archival material without distorting it.

    Always ``CONTAIN``: that is the fit mode that preserves the source's own
    geometry, which for archival material is the whole point — a 4:3 frame
    stretched to 16:9 is a different image, and cropping it throws away a
    quarter of what the material shows.

    Returns the leftover bar width so the caller can dress it, rather than
    deciding for them.
    """
    if source_width <= 0 or source_height <= 0:
        raise ValueError(f"source size must be positive, got {source_width}x{source_height}")

    source_ratio = source_width / source_height
    if source_ratio >= frame_ratio:
        pillarbox = 0.0
    else:
        # Scaled to the frame's height, the source occupies this fraction of
        # its width; the remainder splits into two equal bars.
        occupied = source_ratio / frame_ratio
        pillarbox = (1.0 - occupied) / 2

    return ArchivalFit(
        fit_mode=ShotFitMode.CONTAIN,
        source_ratio=source_ratio,
        pillarbox_fraction=pillarbox,
    )


def archival_showcase(
    brand: ChannelBrand,
    *,
    span: FrameSpan,
    source_width: int,
    source_height: int,
    title: str | None = None,
    japanese_title: str | None = None,
    year: int | None = None,
    platform: str | None = None,
    prefix: str = "arch",
    fps: int = 30,
    authoring_height: int = DEFAULT_AUTHORING_HEIGHT,
    authoring_width: int = DEFAULT_AUTHORING_WIDTH,
    background: str = "palette:deep_indigo",
    pillarbox: bool = True,
    clean: bool = False,
) -> TemplateResult:
    """Present archival media at its native aspect ratio, optionally captioned.

    Args:
        source_width: the source's pixel width, used only to compute the fit.
        source_height: the source's pixel height.
        title: the work's title in the channel's language.
        japanese_title: the original Japanese title, set in the Japanese face.
        year: release year, set in the brand's figures.
        platform: platform or studio, e.g. "Super Famicom" or "Studio Ghibli".
        pillarbox: dress the leftover bars in a brand colour. A 4:3 source in a
            16:9 frame leaves them either way; this decides whether they are
            black or the channel's indigo.
        clean: emit **no** overlays at all. Required by the brief and genuinely
            needed: material has to be shown unbranded when the point is the
            material, and a template that cannot get out of the way is a
            template that gets used less.

    ``clean`` still returns the fit, so the caller gets aspect preservation
    without the furniture.
    """
    result = TemplateResult(template=TemplateName.ARCHIVAL_SHOWCASE, background_color=background)
    fit = archival_fit(source_width, source_height, frame_ratio=authoring_width / authoring_height)
    result.archival_fit = fit

    if clean:
        return result

    # Branded pillarboxing is the *scene background*, not an overlay. The
    # renderer's CONTAIN fit pads with the scene background colour, so a 4:3
    # source already sits in indigo bars; `background_color` above is what
    # carries that, and `pillarbox=False` asks the caller for black instead.
    #
    # Panels were tried and removed: an overlay anchors inside the safe area,
    # so a bar-width panel at MIDDLE_LEFT lands on the image rather than in the
    # bar. Visible immediately on a render, invisible to every check.
    result.pillarbox_color = background if pillarbox else "#000000"

    # The metadata block. Each line carries its own backing panel through its
    # style, exactly as `lower_third` does, so a panel cannot drift out of
    # register with the text it backs — which is what a single shared panel
    # overlay did here before.
    lines: list[tuple[TypeRole, str, str]] = []
    if title:
        lines.append((TypeRole.LOWER_THIRD, title, "title"))
    if japanese_title:
        lines.append((TypeRole.LOWER_THIRD_SUB, japanese_title, "japanese-title"))
    metadata = " \u00b7 ".join(part for part in (str(year) if year else None, platform) if part)
    if metadata:
        lines.append((TypeRole.LABEL, metadata, "metadata"))

    if not lines:
        return result

    scheme = scheme_for(Surface.DARK, brand)
    colors = {
        TypeRole.LOWER_THIRD: scheme.primary_text,
        TypeRole.LOWER_THIRD_SUB: scheme.primary_text,
        TypeRole.LABEL: scheme.secondary_text,
    }
    kinds = {
        TypeRole.LOWER_THIRD: OverlayKind.LOWER_THIRD,
        TypeRole.LOWER_THIRD_SUB: OverlayKind.INFO_TEXT,
        TypeRole.LABEL: OverlayKind.COMPARISON_LABEL,
    }

    # Stack upward from the bottom of the safe area, each line clearing the
    # measured height of the one below it.
    cursor = round(authoring_height * 0.030)
    placements: list[tuple[TypeRole, str, str, int]] = []
    for role, text, suffix in reversed(lines):
        placements.append((role, text, suffix, cursor))
        metrics = measure_role(
            brand,
            role,
            text,
            frame_width=authoring_width,
            frame_height=authoring_height,
            max_width_fraction=0.46,
        )
        cursor += metrics.height + round(authoring_height * 0.004)

    result.overlays.append(
        Overlay(
            overlay_id=f"{prefix}-rule",
            kind=OverlayKind.COLOR_PANEL,
            span=span,
            anchor=Anchor.BOTTOM_LEFT,
            offset_y_px=-round(authoring_height * 0.030),
            fill_color=scheme.accent,
            width_fraction=0.006,
            height_fraction=min(0.5, cursor / authoring_height),
            opacity=1.0,
        )
    )

    for role, text, suffix, offset in placements:
        identifier = f"{prefix}-{suffix}"
        color = colors[role]
        result.overlays.append(
            Overlay(
                overlay_id=identifier,
                kind=kinds[role],
                span=span,
                anchor=Anchor.BOTTOM_LEFT,
                offset_x_px=round(authoring_height * 0.022),
                offset_y_px=-offset,
                text=_apply_case(text, role),
                style=_style_for(
                    brand,
                    role,
                    authoring_height=authoring_height,
                    color=color,
                    background_color=scheme.background,
                    background_opacity=BAR_OPACITY,
                    max_width_fraction=0.46,
                ),
            )
        )
        _check(
            result,
            brand,
            identifier=identifier,
            text=text,
            role=role,
            span=span,
            fps=fps,
            foreground=color,
            panel=scheme.background,
            panel_opacity=BAR_OPACITY,
        )

    return result


# --- T04 Historical timeline --------------------------------------------------


class TimelinePlacement(str, Enum):
    """How events are spaced along a timeline.

    The distinction is editorial, not cosmetic. ``PROPORTIONAL`` says "these
    gaps mean something"; ``EVEN`` says "these are in order". Drawing one and
    meaning the other misinforms the viewer, so the two render differently and
    :attr:`TemplateResult.implies_chronology` records which was used.
    """

    EVEN = "even"
    PROPORTIONAL = "proportional"


@dataclass(frozen=True)
class TimelineEvent:
    """One dated point on a historical timeline."""

    year: int
    label: str
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""
        return {"year": self.year, "label": self.label, "note": self.note}


#: Horizontal span a timeline occupies, as a fraction of the frame. Leaves room
#: for the outermost labels to extend past their ticks without leaving the safe
#: area.
TIMELINE_TRACK_FRACTION = 0.76

#: Vertical position of the timeline axis, as a fraction of frame height from
#: the middle. Slightly below centre, leaving room for the heading above.
TIMELINE_AXIS_OFFSET = 0.02

#: Thickness of the axis rule and of a tick, as fractions of frame height.
TIMELINE_RULE_FRACTION = 0.004
TIMELINE_TICK_FRACTION = 0.022

#: Tick width as a fraction of frame width. Not half the rule thickness, which
#: came out at 1.9px at the preview profile — thin enough that the renderer's
#: own "effectively invisible" guard was right to object.
TIMELINE_TICK_WIDTH_FRACTION = 0.003

#: Minimum clear space between two adjacent labels, as a fraction of frame
#: width. Below this they read as one block rather than two events.
TIMELINE_MIN_LABEL_GAP = 0.012


def timeline_positions(
    events: list[TimelineEvent],
    placement: TimelinePlacement,
) -> list[float]:
    """Event positions along the track, as fractions from 0.0 to 1.0.

    ``EVEN`` spaces them equally; ``PROPORTIONAL`` places each at its share of
    the date range. A single event sits in the middle, and events that all share
    one year fall back to even spacing rather than dividing by zero.
    """
    if not events:
        return []
    if len(events) == 1:
        return [0.5]

    if placement is TimelinePlacement.EVEN:
        return [index / (len(events) - 1) for index in range(len(events))]

    years = [event.year for event in events]
    first, last = min(years), max(years)
    if last == first:
        return [index / (len(events) - 1) for index in range(len(events))]
    return [(event.year - first) / (last - first) for event in events]


def historical_timeline(
    brand: ChannelBrand,
    *,
    events: list[TimelineEvent],
    span: FrameSpan,
    heading: str | None = None,
    placement: TimelinePlacement = TimelinePlacement.EVEN,
    prefix: str = "tl",
    fps: int = 30,
    authoring_height: int = DEFAULT_AUTHORING_HEIGHT,
    authoring_width: int = DEFAULT_AUTHORING_WIDTH,
    background: str = "palette:deep_indigo",
) -> TemplateResult:
    """An ordered historical timeline: heading, axis, dated events, optional notes.

    Events are sorted by year, so the caller cannot accidentally present history
    out of order.

    Under ``PROPORTIONAL`` a continuous rule is drawn and the gaps carry
    meaning. Under ``EVEN`` there is **no continuous rule** — each event gets its
    own short tick — because a continuous axis with equal gaps asserts a uniform
    passage of time that is not true of the data. That is the one thing the
    brief says not to do, and it is a rendering difference rather than a caption.

    Collisions and overflow are detected from measured label widths and reported
    as findings; the template does not shrink type to make a crowded timeline
    fit, because that trades a visible problem for an illegible one.
    """
    result = TemplateResult(template=TemplateName.HISTORICAL_TIMELINE, background_color=background)
    result.implies_chronology = placement is TimelinePlacement.PROPORTIONAL

    if not events:
        result.findings.append(
            Finding(
                code="timeline_has_no_events",
                message="A historical timeline needs at least one event.",
                severity=Severity.ERROR,
                location=f"template:{TemplateName.HISTORICAL_TIMELINE.value}",
            )
        )
        return result

    ordered = sorted(events, key=lambda event: (event.year, event.label))
    scheme = scheme_for(Surface.DARK, brand) if background == "palette:deep_indigo" else None
    text_color = scheme.primary_text if scheme else best_text_colour_for(background, brand)[0]
    label_color = scheme.secondary_text if scheme else text_color
    accent = scheme.accent if scheme else "palette:vermilion"
    year_color = scheme.secondary_text if scheme else text_color

    axis_y = round(authoring_height * TIMELINE_AXIS_OFFSET)
    track_px = round(authoring_width * TIMELINE_TRACK_FRACTION)
    positions = timeline_positions(ordered, placement)

    if heading:
        identifier = f"{prefix}-heading"
        result.overlays.append(
            Overlay(
                overlay_id=identifier,
                kind=OverlayKind.SUBTITLE,
                span=span,
                anchor=Anchor.TOP_CENTER,
                text=heading,
                style=_style_for(
                    brand,
                    TypeRole.SUBTITLE,
                    authoring_height=authoring_height,
                    color=text_color,
                    align=TextAlign.CENTER,
                    max_width_fraction=0.8,
                ),
            )
        )
        _check(
            result,
            brand,
            identifier=identifier,
            text=heading,
            role=TypeRole.SUBTITLE,
            span=span,
            fps=fps,
            foreground=text_color,
            panel=background,
            panel_opacity=1.0,
        )

    if placement is TimelinePlacement.PROPORTIONAL:
        # One continuous rule: the gaps are the information.
        result.overlays.append(
            Overlay(
                overlay_id=f"{prefix}-axis",
                kind=OverlayKind.COLOR_PANEL,
                span=span,
                anchor=Anchor.MIDDLE_CENTER,
                offset_y_px=axis_y,
                width_fraction=TIMELINE_TRACK_FRACTION,
                height_fraction=TIMELINE_RULE_FRACTION,
                fill_color=accent,
                opacity=1.0,
            )
        )

    for index, (event, position) in enumerate(zip(ordered, positions, strict=True)):
        offset_x = round((position - 0.5) * track_px)
        suffix = f"{index + 1:02d}"

        # A tick per event in both modes; under EVEN it is the *only* mark, so
        # nothing spans the gaps.
        result.overlays.append(
            Overlay(
                overlay_id=f"{prefix}-tick-{suffix}",
                kind=OverlayKind.COLOR_PANEL,
                span=span,
                anchor=Anchor.MIDDLE_CENTER,
                offset_x_px=offset_x,
                offset_y_px=axis_y,
                width_fraction=TIMELINE_TICK_WIDTH_FRACTION,
                height_fraction=TIMELINE_TICK_FRACTION,
                fill_color=accent,
                opacity=1.0,
            )
        )

        year_identifier = f"{prefix}-year-{suffix}"
        year_text = str(event.year)
        result.overlays.append(
            Overlay(
                overlay_id=year_identifier,
                kind=OverlayKind.COMPARISON_LABEL,
                span=span,
                anchor=Anchor.MIDDLE_CENTER,
                offset_x_px=offset_x,
                offset_y_px=axis_y - round(authoring_height * 0.055),
                text=_apply_case(year_text, TypeRole.LABEL),
                style=_style_for(
                    brand,
                    TypeRole.LABEL,
                    authoring_height=authoring_height,
                    # The accent draws the axis and the ticks; the year is
                    # *text*, so it takes a text colour. Setting years in
                    # vermilion measured 3.42:1 — legible, under target, and a
                    # decorative colour doing a text colour's job.
                    color=year_color,
                    align=TextAlign.CENTER,
                    max_width_fraction=0.16,
                ),
            )
        )
        _check(
            result,
            brand,
            identifier=year_identifier,
            text=year_text,
            role=TypeRole.LABEL,
            span=span,
            fps=fps,
            foreground=year_color,
            panel=background,
            panel_opacity=1.0,
        )

        label_identifier = f"{prefix}-label-{suffix}"
        result.overlays.append(
            Overlay(
                overlay_id=label_identifier,
                kind=OverlayKind.INFO_TEXT,
                span=span,
                anchor=Anchor.MIDDLE_CENTER,
                offset_x_px=offset_x,
                offset_y_px=axis_y + round(authoring_height * 0.062),
                text=event.label,
                style=_style_for(
                    brand,
                    TypeRole.CAPTION,
                    authoring_height=authoring_height,
                    color=label_color,
                    align=TextAlign.CENTER,
                    max_width_fraction=0.17,
                ),
            )
        )
        _check(
            result,
            brand,
            identifier=label_identifier,
            text=event.label,
            role=TypeRole.CAPTION,
            span=span,
            fps=fps,
            foreground=label_color,
            panel=background,
            panel_opacity=1.0,
        )

        if event.note:
            note_identifier = f"{prefix}-note-{suffix}"
            result.overlays.append(
                Overlay(
                    overlay_id=note_identifier,
                    kind=OverlayKind.INFO_TEXT,
                    span=span,
                    anchor=Anchor.MIDDLE_CENTER,
                    offset_x_px=offset_x,
                    offset_y_px=axis_y + round(authoring_height * 0.125),
                    text=event.note,
                    style=_style_for(
                        brand,
                        TypeRole.FOOTNOTE,
                        authoring_height=authoring_height,
                        color=label_color,
                        align=TextAlign.CENTER,
                        max_width_fraction=0.17,
                    ),
                )
            )
            _check(
                result,
                brand,
                identifier=note_identifier,
                text=event.note,
                role=TypeRole.FOOTNOTE,
                span=span,
                fps=fps,
                foreground=label_color,
                panel=background,
                panel_opacity=1.0,
            )

    _check_timeline_layout(
        result,
        brand,
        ordered,
        positions,
        frame_width=authoring_width,
        frame_height=authoring_height,
        prefix=prefix,
    )
    return result


def _check_timeline_layout(
    result: TemplateResult,
    brand: ChannelBrand,
    events: list[TimelineEvent],
    positions: list[float],
    *,
    frame_width: int,
    frame_height: int,
    prefix: str,
) -> None:
    """Report labels that collide with a neighbour or leave the frame.

    Widths come from :func:`measure_role`, so this reflects the text that will
    actually be drawn — including a Japanese label, which wraps differently and
    is a realistic source of crowding on this channel.
    """
    location = f"template:{result.template.value}"
    track = TIMELINE_TRACK_FRACTION
    intervals: list[tuple[float, float]] = []

    for event, position in zip(events, positions, strict=True):
        metrics = measure_role(
            brand,
            TypeRole.CAPTION,
            event.label,
            frame_width=frame_width,
            frame_height=frame_height,
            max_width_fraction=0.17,
        )
        half = (metrics.width / frame_width) / 2
        center = 0.5 + (position - 0.5) * track
        intervals.append((center - half, center + half))

        if center - half < 0.0 or center + half > 1.0:
            result.findings.append(
                Finding(
                    code="timeline_label_overflows_frame",
                    message=(
                        f"Timeline label {event.label!r} ({event.year}) extends past the "
                        f"frame edge. Shorten it, reduce the number of events, or widen "
                        f"the track."
                    ),
                    severity=Severity.ERROR,
                    location=location,
                )
            )

    for index in range(len(intervals) - 1):
        _, right_edge = intervals[index]
        left_edge, _ = intervals[index + 1]
        gap = left_edge - right_edge
        if gap < TIMELINE_MIN_LABEL_GAP:
            result.findings.append(
                Finding(
                    code="timeline_labels_collide",
                    message=(
                        f"Timeline labels {events[index].label!r} and "
                        f"{events[index + 1].label!r} are {gap * 100:.1f}% of the frame "
                        f"apart, below the {TIMELINE_MIN_LABEL_GAP * 100:.1f}% minimum, so "
                        f"they read as one block. Use fewer events or shorter labels."
                    ),
                    severity=Severity.ERROR,
                    location=location,
                )
            )
    del prefix  # identifiers are already in the findings via the label text


# --- T05 Annotated evidence ---------------------------------------------------


def annotated_evidence(
    brand: ChannelBrand,
    *,
    span: FrameSpan,
    annotation_asset_id: str,
    annotations: list[Annotation],
    placements: list[FramePlacement],
    heading: str | None = None,
    explanation: str | None = None,
    prefix: str = "evid",
    fps: int = 30,
    authoring_height: int = DEFAULT_AUTHORING_HEIGHT,
    background: str = "palette:deep_indigo",
) -> TemplateResult:
    """Point at something in source media and say what it is.

    The marks themselves are a pre-rendered full-frame RGBA layer (see
    ``branding/annotations.py``), supplied here as ``annotation_asset_id``. This
    template contributes the heading, the numbered legend and the explanatory
    text, and reports annotations that the chosen fit pushed off-screen.

    Splitting it this way keeps the drawing in one place and leaves this a thin
    composition layer, rather than growing a general drawing framework inside
    the template module.

    Args:
        annotation_asset_id: the imported annotation layer, composited at full
            frame size so its coordinates line up with the media beneath.
        annotations: the marks, for the legend and the numbering.
        placements: what :func:`render_annotation_layer` returned, so off-screen
            marks can be reported without recomputing the mapping.
    """
    result = TemplateResult(template=TemplateName.ANNOTATED_EVIDENCE, background_color=background)
    location = f"template:{TemplateName.ANNOTATED_EVIDENCE.value}"

    if len(annotations) != len(placements):
        raise ValueError(
            f"got {len(annotations)} annotations but {len(placements)} placements; "
            f"pass the list render_annotation_layer returned"
        )

    scheme = scheme_for(Surface.DARK, brand)

    result.overlays.append(
        Overlay(
            overlay_id=f"{prefix}-marks",
            kind=OverlayKind.IMAGE,
            span=span,
            anchor=Anchor.MIDDLE_CENTER,
            image_asset_id=annotation_asset_id,
            width_fraction=1.0,
            height_fraction=1.0,
            opacity=1.0,
        )
    )

    for annotation, placement in zip(annotations, placements, strict=True):
        if placement.visible:
            continue
        result.findings.append(
            Finding(
                code="annotation_target_off_screen",
                message=(
                    f"Annotation {annotation.label!r} lands at "
                    f"({placement.x}, {placement.y}) {placement.width}x{placement.height}, "
                    f"partly outside the frame. The fit mode crops what it points at, so "
                    f"the mark would sit over the wrong thing."
                ),
                severity=Severity.ERROR,
                location=location,
            )
        )

    if heading:
        identifier = f"{prefix}-heading"
        result.overlays.append(
            Overlay(
                overlay_id=identifier,
                kind=OverlayKind.SUBTITLE,
                span=span,
                anchor=Anchor.TOP_LEFT,
                text=heading,
                style=_style_for(
                    brand,
                    TypeRole.SUBTITLE,
                    authoring_height=authoring_height,
                    color=scheme.primary_text,
                    background_color=scheme.background,
                    background_opacity=PANEL_OPACITY,
                    max_width_fraction=0.56,
                ),
            )
        )
        _check(
            result,
            brand,
            identifier=identifier,
            text=heading,
            role=TypeRole.SUBTITLE,
            span=span,
            fps=fps,
            foreground=scheme.primary_text,
            panel=scheme.background,
            panel_opacity=PANEL_OPACITY,
        )

    legend_lines = [
        f"{annotation.number}. {annotation.label}"
        if annotation.number is not None
        else annotation.label
        for annotation in annotations
    ]
    body = "\n".join(line for line in legend_lines if line)
    if explanation:
        body = f"{body}\n\n{explanation}" if body else explanation

    if body:
        identifier = f"{prefix}-legend"
        result.overlays.append(
            Overlay(
                overlay_id=identifier,
                kind=OverlayKind.INFO_TEXT,
                span=span,
                anchor=Anchor.BOTTOM_LEFT,
                text=body,
                style=_style_for(
                    brand,
                    TypeRole.CAPTION,
                    authoring_height=authoring_height,
                    color=scheme.primary_text,
                    background_color=scheme.background,
                    background_opacity=PANEL_OPACITY,
                    max_width_fraction=0.42,
                ),
            )
        )
        _check(
            result,
            brand,
            identifier=identifier,
            text=body,
            role=TypeRole.CAPTION,
            span=span,
            fps=fps,
            foreground=scheme.primary_text,
            panel=scheme.background,
            panel_opacity=PANEL_OPACITY,
        )

    return result


# --- T07 Chapter marker -------------------------------------------------------


def chapter_marker(
    brand: ChannelBrand,
    *,
    title: str,
    span: FrameSpan,
    number: int | None = None,
    subtitle: str | None = None,
    prefix: str = "chapter",
    fps: int = 30,
    authoring_height: int = DEFAULT_AUTHORING_HEIGHT,
    authoring_width: int = DEFAULT_AUTHORING_WIDTH,
    background: str = "palette:deep_indigo",
    accents: bool = True,
) -> TemplateResult:
    """A restrained section divider: optional number, title, optional subtitle.

    Deliberately plainer than the title card — a chapter marker interrupts the
    video, so it should be brief and quiet. No animation: the overlay
    primitives' fade in and out is available to the caller and nothing here
    requires motion.

    ``accents`` draws a short accent rule under the number. Turning it off
    leaves type alone on the background, which is the right choice when the
    marker sits over footage rather than a flat card.
    """
    result = TemplateResult(template=TemplateName.CHAPTER_MARKER, background_color=background)
    scheme = scheme_for(Surface.DARK, brand) if background == "palette:deep_indigo" else None
    text_color = scheme.primary_text if scheme else best_text_colour_for(background, brand)[0]
    accent = scheme.accent if scheme else "palette:vermilion"
    label_color = scheme.secondary_text if scheme else text_color

    items: list[_StackItem] = []
    if number is not None:
        items.append(_StackItem(TypeRole.LABEL, f"Chapter {number}", 0.5))
    items.append(_StackItem(TypeRole.TITLE, title, 0.72, gap_fraction=0.018 if number else 0.0))
    if subtitle:
        items.append(_StackItem(TypeRole.SUBTITLE, subtitle, 0.6, 0.02))

    offsets = _stack_offsets(
        brand, items, frame_width=authoring_width, frame_height=authoring_height
    )

    kinds = {
        TypeRole.LABEL: OverlayKind.COMPARISON_LABEL,
        TypeRole.TITLE: OverlayKind.TITLE,
        TypeRole.SUBTITLE: OverlayKind.SUBTITLE,
    }
    colors = {
        TypeRole.LABEL: label_color,
        TypeRole.TITLE: text_color,
        TypeRole.SUBTITLE: label_color,
    }
    suffixes = {
        TypeRole.LABEL: "number",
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
            panel=background,
            panel_opacity=1.0,
        )

    if accents:
        # A short rule between the number and the title, which is why it sits
        # at the title's offset minus half the gap rather than at a fixed place.
        title_offset = next(
            offset
            for item, offset in zip(items, offsets, strict=True)
            if item.role is TypeRole.TITLE
        )
        result.overlays.append(
            Overlay(
                overlay_id=f"{prefix}-rule",
                kind=OverlayKind.COLOR_PANEL,
                span=span,
                anchor=Anchor.MIDDLE_CENTER,
                offset_y_px=title_offset - round(authoring_height * 0.045),
                width_fraction=0.08,
                height_fraction=0.005,
                fill_color=accent,
                opacity=1.0,
            )
        )

    return result
