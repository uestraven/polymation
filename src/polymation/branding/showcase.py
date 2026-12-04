"""Building and rendering a sample of every card template.

Exists so the brand can be judged by eye. A template layer that only reports
"7 overlays, 0 errors" is not reviewable: the two layout defects found while
building M0.3 — a subtitle drawn through a wrapped two-line title, and a panel
invisible against its own background — both passed every programmatic check and
were obvious the moment a card was rendered and looked at.

Sample content is deliberately realistic for this channel (a real title length,
a real quote, Japanese text) rather than "Lorem ipsum", because the defects that
matter show up at real lengths.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from polymation.branding import templates as T
from polymation.config.channel import ChannelBrand
from polymation.rendering.colors import resolve_rgb
from polymation.rendering.overlays import render_overlay
from polymation.rendering.profiles import FINAL_PROFILE, RenderProfile
from polymation.schemas.base import utc_now
from polymation.schemas.timeline import (
    CompositionShot,
    CompositionTimeline,
    TimelineScene,
)
from polymation.schemas.timing import FrameSpan

#: Frames each showcase card occupies. 240 at 30fps is 8s, long enough that the
#: reading-time rule does not fire on content that is genuinely fine.
SHOWCASE_FRAMES = 240

#: Sample content, recorded so the CLI can report exactly what was rendered.
SAMPLE_CONTENT: dict[str, dict[str, str]] = {
    "title_card": {
        "eyebrow": "Era Spotlight",
        "title": "Why Chrono Trigger Feels Like an Adventure",
        "subtitle": "Design and Craft Breakdowns",
    },
    "lower_third": {
        "primary": "Chrono Trigger (1995)",
        "secondary": "Square / Super Famicom",
    },
    "quote_card": {
        "quote": "We wanted the world to feel continuous, not stitched together.",
        "attribution": "Takashi Tokita",
    },
    "comparison": {
        "heading": "Two approaches to continuity",
        "left_label": "Overworld",
        "right_label": "Set pieces",
        "left_note": "One contiguous map",
        "right_note": "Discrete staged scenes",
    },
    "end_card": {
        "headline": "Thanks for watching",
        "note": "Sources in the description",
    },
}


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


def build_showcase(brand: ChannelBrand) -> list[T.TemplateResult]:
    """Build every template with the sample content, in a stable order."""
    span = FrameSpan(start_frame=0, duration_frames=SHOWCASE_FRAMES)
    title = SAMPLE_CONTENT["title_card"]
    lower = SAMPLE_CONTENT["lower_third"]
    quote = SAMPLE_CONTENT["quote_card"]
    compare = SAMPLE_CONTENT["comparison"]
    end = SAMPLE_CONTENT["end_card"]

    return [
        T.title_card(
            brand,
            title=title["title"],
            subtitle=title["subtitle"],
            eyebrow=title["eyebrow"],
            span=span,
        ),
        T.lower_third(brand, primary=lower["primary"], secondary=lower["secondary"], span=span),
        T.quote_card(brand, quote=quote["quote"], attribution=quote["attribution"], span=span),
        T.comparison(
            brand,
            heading=compare["heading"],
            left_label=compare["left_label"],
            right_label=compare["right_label"],
            left_note=compare["left_note"],
            right_note=compare["right_note"],
            span=span,
        ),
        T.end_card(brand, headline=end["headline"], note=end["note"], span=span),
    ]


def render_card(
    brand: ChannelBrand,
    result: T.TemplateResult,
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
    frame = Image.new(
        "RGB", (profile.width, profile.height), resolve_rgb(result.background_color, brand)
    )

    for overlay in result.overlays:
        placed = render_overlay(
            overlay, timeline, profile, brand, work_dir=work_dir, image_paths={}
        )
        with Image.open(placed.image.path) as opened:
            rgba = opened.convert("RGBA")
            frame.paste(rgba, (placed.x, placed.y), rgba)

    destination.parent.mkdir(parents=True, exist_ok=True)
    frame.save(destination, format="PNG")
    return destination


def render_showcase(
    brand: ChannelBrand,
    results: list[T.TemplateResult],
    output_dir: Path,
    *,
    profile: RenderProfile = FINAL_PROFILE,
    contact_sheet: bool = True,
) -> list[Path]:
    """Render every card, plus a contact sheet for reviewing them together."""
    written: list[Path] = []
    for result in results:
        written.append(
            render_card(
                brand,
                result,
                output_dir / f"{result.template.value}.png",
                profile=profile,
            )
        )

    if contact_sheet and written:
        written.append(_contact_sheet(written, output_dir / "contact-sheet.png"))

    return written


def _contact_sheet(cards: list[Path], destination: Path) -> Path:
    """Tile rendered cards two across, at half scale."""
    columns = 2
    cell_width, cell_height = 960, 540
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
