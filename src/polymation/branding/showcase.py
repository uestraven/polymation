"""Building and rendering a sample of every template.

Exists so the brand can be judged by eye. A template layer that only reports
"7 overlays, 0 errors" is not reviewable: four layout defects found while
building M0.3 and M0.3.1 — a subtitle drawn through a wrapped two-line title, a
panel invisible against its own background, a leader line drawn across the thing
it points at, and callout numbers set in a pixel face too small to read — all
passed every programmatic check and were obvious the moment something was
rendered and looked at.

Sample content is deliberately realistic for this channel: real title lengths, a
real-shaped quotation, Japanese titles alongside Latin ones. The defects that
matter only appear at real lengths, and placeholder text is the reason they get
missed.

Everything rendered here is generated from code in this repository. No
third-party artwork, footage or audio is used or required.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from polymation.branding import templates as T
from polymation.branding.annotations import (
    Annotation,
    FramePlacement,
    MarkShape,
    SourceRect,
    render_annotation_layer,
)
from polymation.config.channel import ChannelBrand
from polymation.rendering.colors import resolve_rgb
from polymation.rendering.fixtures import generate_test_pattern
from polymation.rendering.overlays import render_overlay
from polymation.rendering.profiles import FINAL_PROFILE, RenderProfile
from polymation.schemas.base import utc_now
from polymation.schemas.timeline import (
    CompositionShot,
    CompositionTimeline,
    ShotFitMode,
    TimelineScene,
)
from polymation.schemas.timing import FrameSpan

#: Frames each showcase card occupies. 300 at 30fps is 10s, long enough that the
#: reading-time rule does not fire on content that is genuinely fine — the
#: quotation is the constraint, and shortening the span to flatter the check
#: would be the wrong way round.
SHOWCASE_FRAMES = 300

#: Cards with more to read get longer, which is what a real edit would do. The
#: alternative — trimming the copy until it fits a uniform span — makes the
#: reading-time check pass by weakening the sample, which is backwards.
EXTENDED_FRAMES = 450

#: Size of the generated stand-in for archival 4:3 material.
ARCHIVAL_SOURCE_WIDTH = 640
ARCHIVAL_SOURCE_HEIGHT = 480

#: Sample content, recorded so the CLI and the review package can report exactly
#: what was rendered. Japanese appears where this channel would really use it:
#: original titles, and a creator's name.
SAMPLE_CONTENT: dict[str, dict[str, Any]] = {
    "title_card": {
        "pillar": "Story & World Deep Dive",
        "title": "Why Chrono Trigger Still Feels Like an Adventure",
        "subtitle": "Structure, pacing and the shape of a journey",
        "release_info": "1995 · Super Famicom",
        "source_label": "Original synthetic fixture",
    },
    "archival_showcase": {
        "title": "Chrono Trigger",
        "japanese_title": "クロノ・トリガー",
        "year": 1995,
        "platform": "Super Famicom",
    },
    "comparison": {
        "heading": "Two approaches to continuity",
        "left_label": "Overworld",
        "right_label": "Set pieces",
        "left_note": "One contiguous map",
        "right_note": "Discrete staged scenes",
    },
    "historical_timeline": {
        "heading": "Fifteen years of the form",
        "events": [
            {"year": 1987, "label": "Final Fantasy", "note": "Famicom"},
            {"year": 1995, "label": "Chrono Trigger", "note": "Super Famicom"},
            {"year": 2001, "label": "Final Fantasy X", "note": "PlayStation 2"},
            {"year": 2006, "label": "Okami", "note": "PlayStation 2"},
        ],
        "placement": "proportional",
    },
    "annotated_evidence": {
        "heading": "Reading a tile seam",
        "explanation": "The repeat shows where the map was assembled.",
        "annotations": [
            {"label": "Sprite boundary", "number": 1, "shape": "rectangle"},
            {"label": "Tile seam", "number": 2, "shape": "ellipse"},
        ],
    },
    "quote_card": {
        "quote": "We wanted the world to feel continuous, not stitched together.",
        "attribution": "Takashi Tokita",
    },
    "chapter_marker": {
        "number": 2,
        "title": "World design as argument",
        "subtitle": "How layout carries a theme",
    },
    "end_card": {
        "headline": "Thanks for watching",
        "note": "Sources in the description",
    },
    "lower_third": {
        "primary": "Chrono Trigger (1995)",
        "secondary": "クロノ・トリガー · Square",
    },
}


@dataclass
class ShowcaseCard:
    """One template result, plus whatever media it needs to be rendered.

    The media-bearing templates cannot be reviewed as bare overlays — an
    archival showcase with nothing beneath it is a picture of its own
    pillarboxing — so the showcase carries the generated stand-in with the
    result.
    """

    result: T.TemplateResult
    #: Generated media composited beneath the overlays, if any.
    base_media: Path | None = None
    #: How ``base_media`` is fitted, mirroring the shot that would carry it.
    fit_mode: ShotFitMode = ShotFitMode.CONTAIN
    #: Asset id to path, for templates with an image overlay.
    image_paths: dict[str, Path] = field(default_factory=dict)

    @property
    def name(self) -> str:
        """The template's name, used for filenames."""
        return self.result.template.value

    @property
    def number(self) -> str:
        """The ``T0n`` requirement number this card demonstrates."""
        return T.TEMPLATE_NUMBERS[self.result.template]


def _showcase_timeline(profile: RenderProfile) -> CompositionTimeline:
    """A one-scene timeline authored at the final profile's geometry.

    Authored at 1920x1080 regardless of the render profile, because that is
    what templates size against; the renderer rescales from here.
    """
    now = utc_now()
    return CompositionTimeline(
        project_id="brand-showcase",
        fps=profile.fps,
        width=FINAL_PROFILE.width,
        height=FINAL_PROFILE.height,
        scenes=[
            TimelineScene(
                scene_id="showcase",
                order=0,
                shots=[
                    CompositionShot(
                        shot_id="showcase-shot",
                        asset_id="placeholder",
                        span=FrameSpan(start_frame=0, duration_frames=SHOWCASE_FRAMES),
                    )
                ],
            )
        ],
        created_at=now,
        updated_at=now,
    )


def showcase_annotations() -> list[Annotation]:
    """The sample annotations, in source-relative coordinates."""
    shapes = {"rectangle": MarkShape.RECTANGLE, "ellipse": MarkShape.ELLIPSE}
    targets = [
        SourceRect(x=0.30, y=0.25, width=0.22, height=0.30),
        SourceRect(x=0.62, y=0.55, width=0.18, height=0.18),
    ]
    directions = [(-1.0, -1.0), (1.0, 1.0)]
    declared = SAMPLE_CONTENT["annotated_evidence"]["annotations"]
    return [
        Annotation(
            target=target,
            label=str(entry["label"]),
            shape=shapes[str(entry["shape"])],
            number=int(entry["number"]),
            badge_direction=direction,
        )
        for entry, target, direction in zip(declared, targets, directions, strict=True)
    ]


def build_showcase(brand: ChannelBrand, *, fixtures_dir: Path) -> list[ShowcaseCard]:
    """Build every template with the sample content, in presentation order.

    ``fixtures_dir`` receives the generated media the media-bearing templates
    need: an original 4:3 geometric pattern standing in for archival material,
    and the annotation layer. Both are produced from code here; nothing is
    downloaded and no third-party asset is involved.
    """
    span = FrameSpan(start_frame=0, duration_frames=SHOWCASE_FRAMES)
    long_span = FrameSpan(start_frame=0, duration_frames=EXTENDED_FRAMES)
    fixtures_dir.mkdir(parents=True, exist_ok=True)

    archival_source = generate_test_pattern(fixtures_dir / "archival-4x3.png", brand)
    annotations = showcase_annotations()
    annotation_layer = fixtures_dir / "annotation-layer.png"
    placements: list[FramePlacement] = render_annotation_layer(
        annotations,
        brand,
        source_width=ARCHIVAL_SOURCE_WIDTH,
        source_height=ARCHIVAL_SOURCE_HEIGHT,
        frame_width=FINAL_PROFILE.width,
        frame_height=FINAL_PROFILE.height,
        destination=annotation_layer,
    )

    title = SAMPLE_CONTENT["title_card"]
    archival = SAMPLE_CONTENT["archival_showcase"]
    compare = SAMPLE_CONTENT["comparison"]
    timeline = SAMPLE_CONTENT["historical_timeline"]
    evidence = SAMPLE_CONTENT["annotated_evidence"]
    quote = SAMPLE_CONTENT["quote_card"]
    chapter = SAMPLE_CONTENT["chapter_marker"]
    end = SAMPLE_CONTENT["end_card"]
    lower = SAMPLE_CONTENT["lower_third"]

    return [
        ShowcaseCard(
            T.title_card(
                brand,
                title=str(title["title"]),
                subtitle=str(title["subtitle"]),
                pillar=str(title["pillar"]),
                release_info=str(title["release_info"]),
                source_label=str(title["source_label"]),
                span=span,
            )
        ),
        ShowcaseCard(
            T.archival_showcase(
                brand,
                span=span,
                source_width=ARCHIVAL_SOURCE_WIDTH,
                source_height=ARCHIVAL_SOURCE_HEIGHT,
                title=str(archival["title"]),
                japanese_title=str(archival["japanese_title"]),
                year=int(archival["year"]),
                platform=str(archival["platform"]),
            ),
            base_media=archival_source,
        ),
        ShowcaseCard(
            T.comparison(
                brand,
                heading=str(compare["heading"]),
                left_label=str(compare["left_label"]),
                right_label=str(compare["right_label"]),
                left_note=str(compare["left_note"]),
                right_note=str(compare["right_note"]),
                span=span,
            )
        ),
        ShowcaseCard(
            T.historical_timeline(
                brand,
                heading=str(timeline["heading"]),
                events=[
                    T.TimelineEvent(
                        year=int(entry["year"]),
                        label=str(entry["label"]),
                        note=str(entry["note"]),
                    )
                    for entry in timeline["events"]
                ],
                placement=T.TimelinePlacement(str(timeline["placement"])),
                span=long_span,
            )
        ),
        ShowcaseCard(
            T.annotated_evidence(
                brand,
                span=long_span,
                annotation_asset_id="annotation-layer",
                annotations=annotations,
                placements=placements,
                heading=str(evidence["heading"]),
                explanation=str(evidence["explanation"]),
            ),
            base_media=archival_source,
            image_paths={"annotation-layer": annotation_layer},
        ),
        ShowcaseCard(
            T.quote_card(
                brand,
                quote=str(quote["quote"]),
                attribution=str(quote["attribution"]),
                span=span,
            )
        ),
        ShowcaseCard(
            T.chapter_marker(
                brand,
                number=int(chapter["number"]),
                title=str(chapter["title"]),
                subtitle=str(chapter["subtitle"]),
                span=span,
            )
        ),
        ShowcaseCard(
            T.end_card(brand, headline=str(end["headline"]), note=str(end["note"]), span=span)
        ),
        ShowcaseCard(
            T.lower_third(
                brand,
                primary=str(lower["primary"]),
                secondary=str(lower["secondary"]),
                span=span,
            ),
            base_media=archival_source,
        ),
    ]


def render_card(
    brand: ChannelBrand,
    card: ShowcaseCard,
    destination: Path,
    *,
    profile: RenderProfile = FINAL_PROFILE,
) -> Path:
    """Render one card to a PNG, compositing its overlays over its background.

    Uses the same overlay rendering and placement as a real render, so what is
    reviewed here is what a render produces — not a separate preview path that
    could drift from it.
    """
    timeline = _showcase_timeline(profile)
    work_dir = destination.parent / f".{destination.stem}-overlays"
    # A template with no background opinion (the lower third, which sits over
    # media) gets the brand's primary surface for review purposes.
    background = card.result.background_color or brand.role("surface_primary")
    frame = Image.new("RGB", (profile.width, profile.height), resolve_rgb(background, brand))

    if card.base_media is not None:
        _paste_fitted(frame, card.base_media, card.fit_mode)

    for overlay in card.result.overlays:
        placed = render_overlay(
            overlay,
            timeline,
            profile,
            brand,
            work_dir=work_dir,
            image_paths=card.image_paths,
        )
        with Image.open(placed.image.path) as opened:
            rgba = opened.convert("RGBA")
            if placed.opacity < 1.0:
                rgba = _with_opacity(rgba, placed.opacity)
            frame.paste(rgba, (placed.x, placed.y), rgba)

    destination.parent.mkdir(parents=True, exist_ok=True)
    frame.save(destination, format="PNG")
    return destination


def _with_opacity(image: Image.Image, opacity: float) -> Image.Image:
    """Scale an RGBA image's alpha channel by ``opacity``."""
    scaled = image.copy()
    scaled.putalpha(image.getchannel("A").point(lambda value: round(value * opacity)))
    return scaled


def _paste_fitted(frame: Image.Image, media: Path, fit_mode: ShotFitMode) -> None:
    """Composite ``media`` into ``frame`` without distorting it.

    Mirrors the renderer's fit modes for review purposes. The renderer itself
    does this in FFmpeg; duplicating the arithmetic here is acceptable because
    :func:`polymation.branding.annotations.source_display_box` is the single
    source of the geometry and both call it.
    """
    from polymation.branding.annotations import source_display_box

    with Image.open(media) as opened:
        source = opened.convert("RGB")
        offset_x, offset_y, width, height = source_display_box(
            source.width, source.height, frame.width, frame.height, fit_mode
        )
        resized = source.resize((max(1, round(width)), max(1, round(height))), Image.LANCZOS)
        frame.paste(resized, (round(offset_x), round(offset_y)))


def render_showcase(
    brand: ChannelBrand,
    cards: list[ShowcaseCard],
    output_dir: Path,
    *,
    profile: RenderProfile = FINAL_PROFILE,
    contact_sheet: bool = True,
    numbered: bool = False,
) -> list[Path]:
    """Render every card, plus a contact sheet for reviewing them together.

    ``numbered`` names files ``T01-title-card.png`` and so on, which is the form
    the review package wants; the default keeps the plain template names used by
    ``polymation brand templates``.
    """
    written: list[Path] = []
    for card in cards:
        if numbered:
            filename = f"{card.number}-{card.name.replace('_', '-')}.png"
        else:
            filename = f"{card.name}.png"
        written.append(render_card(brand, card, output_dir / filename, profile=profile))

    if contact_sheet and written:
        written.append(_contact_sheet(written, output_dir / "contact-sheet.png"))

    return written


def _contact_sheet(cards: list[Path], destination: Path) -> Path:
    """Tile rendered cards three across, at a third scale."""
    columns = 3
    cell_width, cell_height = 640, 360
    rows = (len(cards) + columns - 1) // columns

    sheet = Image.new("RGB", (columns * cell_width, rows * cell_height), (10, 10, 10))
    for index, card in enumerate(cards):
        with Image.open(card) as opened:
            sheet.paste(
                opened.convert("RGB").resize((cell_width, cell_height)),
                ((index % columns) * cell_width, (index // columns) * cell_height),
            )

    sheet.save(destination, format="PNG")
    return destination
