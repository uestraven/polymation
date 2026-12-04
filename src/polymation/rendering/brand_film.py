"""The brand visual showcase: a ~76-second film demonstrating every template.

This is the artefact the owner reviews. Everything above it — the type scale,
the colour roles, the eight templates, the Japanese companion faces, the
legibility checks — exists to make a video, and a video is the only form in
which the visual language can actually be judged.

Distinct from the M0.2 engineering reference fixture, which exercises the
*engine* (every fit mode, every motion kind, sync markers, frame-exactness).
This exercises the *visual language*, and it does so through the real templates
rather than hand-placed overlays, so what is reviewed is what a production
would produce.

It is a technical and artistic specimen, **not** an episode: narration is a
synthetic tone, the copy is representative rather than researched, the brand's
palette and wordmark are still provisional, and nothing here is cleared for
publication.

Every asset is generated from code in this repository. No third-party artwork,
footage or music is used or required, and nothing touches the network.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

from polymation.branding import templates as T
from polymation.branding.annotations import render_annotation_layer
from polymation.branding.showcase import (
    ARCHIVAL_SOURCE_HEIGHT,
    ARCHIVAL_SOURCE_WIDTH,
    SAMPLE_CONTENT,
    showcase_annotations,
)
from polymation.branding.surfaces import Surface, scheme_for
from polymation.config.channel import ChannelBrand, ChannelConfig
from polymation.config.paths import Workspace
from polymation.errors import ProjectExistsError, RenderError
from polymation.media.importer import import_asset
from polymation.projects.store import ProjectBundle, ProjectStore
from polymation.rendering.colors import resolve_rgb
from polymation.rendering.fixtures import generate_test_pattern, generate_tone
from polymation.rendering.profiles import FINAL_PROFILE, RenderProfile
from polymation.schemas.assets import AssetCategory
from polymation.schemas.project import ContentFormat, ContentPillar, PrimarySubject
from polymation.schemas.rights import RightsBasis
from polymation.schemas.script import NarrationScene, NarrationStatus
from polymation.schemas.timeline import (
    AudioMix,
    AudioRole,
    AudioSegment,
    CaptionPlacement,
    CaptionSettings,
    CompositionShot,
    CompositionTimeline,
    Ducking,
    LoudnessTarget,
    Overlay,
    SampleSpan,
    ShotFitMode,
    TimelineScene,
    Transition,
    TransitionKind,
)
from polymation.schemas.timing import FrameSpan

#: Fixed identifier, so building and rendering agree without arguments.
SHOWCASE_PROJECT_ID = "brand-visual-showcase"
SHOWCASE_TITLE = "Polymation Brand Visual Showcase"
SHOWCASE_SLUG = "polymation-brand-visual-showcase"

FPS = 30
SAMPLE_RATE = 48_000

#: One entry per scene: identifier, template it demonstrates, frames.
#:
#: 2280 frames is exactly 76.000 seconds at 30 fps, inside the 60-90 second
#: band the milestone asks for and landing on a whole second so the duration
#: assertion needs no tolerance for the target itself.
SCENES: tuple[tuple[str, str, int], ...] = (
    ("scene-01", "title_card", 240),
    ("scene-02", "archival_showcase", 240),
    ("scene-03", "archival_clean", 150),
    ("scene-04", "comparison", 240),
    ("scene-05", "historical_timeline", 300),
    ("scene-06", "annotated_evidence", 300),
    ("scene-07", "quote_card", 240),
    ("scene-08", "chapter_marker", 150),
    ("scene-09", "captioned_lower_third", 240),
    ("scene-10", "end_card", 180),
)

#: Wide generated panel size, for scenes whose subject is a 16:9 surface.
PANEL_WIDTH = 1920
PANEL_HEIGHT = 1080

#: Height the 4:3 archival stand-in is generated at, so a 1080-line frame shows
#: it without magnification. 1440x1080 is the 4:3 frame that fills 1080 lines.
ARCHIVAL_NATIVE_HEIGHT = 1080


@dataclass(frozen=True)
class ShowcaseBuild:
    """What :func:`build_brand_film` produced."""

    bundle: ProjectBundle
    generated_assets: list[Path]
    recreated: bool

    @property
    def total_frames(self) -> int:
        """Frames in the assembled timeline."""
        return total_frames()


def total_frames() -> int:
    """Total timeline length in frames."""
    return sum(frames for _, _, frames in SCENES)


def total_seconds() -> float:
    """Total timeline length in seconds."""
    return total_frames() / FPS


def scene_offset(index: int) -> int:
    """Absolute start frame of scene ``index``."""
    return sum(frames for _, _, frames in SCENES[:index])


def _scene_frames(scene_id: str) -> int:
    for identifier, _, frames in SCENES:
        if identifier == scene_id:
            return frames
    raise KeyError(scene_id)  # pragma: no cover - identifiers are literals


def _flat_panel(path: Path, colour: tuple[int, int, int]) -> Path:
    """A plain 16:9 field in a brand colour.

    Card templates expect a flat surface beneath them. Generating it as an asset
    rather than relying on the renderer's background keeps every scene a real
    shot over real media, which is what a production timeline looks like.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (PANEL_WIDTH, PANEL_HEIGHT), colour).save(path, format="PNG")
    return path


def _archival_source(path: Path, channel: ChannelConfig) -> Path:
    """A 4:3 archival stand-in at a resolution that fills the frame height.

    ``generate_test_pattern`` draws at 640x480, which a 1080-line frame has to
    magnify 2.2x — the validator warns about exactly that, and it is right to.
    Scaling it up here with nearest-neighbour keeps every edge hard, which is
    both correct for pixel-art-derived material and what the renderer's
    pixel-art kernel would do anyway.
    """
    source = generate_test_pattern(path.with_name("archival-source-640.png"), channel.brand)
    with Image.open(source) as opened:
        scale = ARCHIVAL_NATIVE_HEIGHT // opened.height
        enlarged = opened.convert("RGB").resize(
            (opened.width * scale, opened.height * scale), Image.NEAREST
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    enlarged.save(path, format="PNG")
    source.unlink()
    return path


def _textured_panel(path: Path, channel: ChannelConfig) -> Path:
    """A 16:9 field with a faint geometric texture.

    Used where a card sits *over* media, so the scrim and the lower third are
    reviewed against something that is not a flat fill — a flat fill makes any
    contrast problem invisible.
    """
    brand = channel.brand
    background = resolve_rgb(brand.role("surface_primary"), brand)
    accent = resolve_rgb(brand.role("accent_tertiary"), brand)

    image = Image.new("RGB", (PANEL_WIDTH, PANEL_HEIGHT), background)
    draw = ImageDraw.Draw(image)
    step = 120
    for x in range(0, PANEL_WIDTH + step, step):
        draw.line([(x, 0), (x - PANEL_HEIGHT, PANEL_HEIGHT)], fill=accent, width=3)

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG")
    return path


def generate_showcase_assets(workspace: Workspace, channel: ChannelConfig) -> dict[str, Path]:
    """Generate every asset the showcase needs, into the workspace fixtures area."""
    fixtures = workspace.root / "fixtures" / SHOWCASE_PROJECT_ID
    if fixtures.exists():
        shutil.rmtree(fixtures)
    fixtures.mkdir(parents=True, exist_ok=True)

    brand = channel.brand
    dark = scheme_for(Surface.PRIMARY, brand)
    light = scheme_for(Surface.ALT, brand)

    produced: dict[str, Path] = {
        "card_dark": _flat_panel(fixtures / "card-dark.png", resolve_rgb(dark.background, brand)),
        "card_light": _flat_panel(
            fixtures / "card-light.png", resolve_rgb(light.background, brand)
        ),
        "textured": _textured_panel(fixtures / "textured.png", channel),
        "archival_4x3": _archival_source(fixtures / "archival-4x3.png", channel),
        "tone": generate_tone(fixtures / "tone.wav", duration_seconds=total_seconds()),
    }

    produced["annotation_layer"] = _annotation_layer(fixtures / "annotation-layer.png", channel)
    return produced


def _annotation_layer(path: Path, channel: ChannelConfig) -> Path:
    """Render the annotation marks for the evidence scene."""
    render_annotation_layer(
        showcase_annotations(),
        channel.brand,
        source_width=ARCHIVAL_SOURCE_WIDTH,
        source_height=ARCHIVAL_SOURCE_HEIGHT,
        frame_width=FINAL_PROFILE.width,
        frame_height=FINAL_PROFILE.height,
        destination=path,
    )
    return path


#: Which generated panel backs which declared background colour.
#:
#: Exists because a card computes its text colours against the background it
#: *declares*, and a scene that puts something else underneath silently breaks
#: them. The quotation scene did exactly that in the first cut of this film:
#: the template chose parchment text for an indigo card and the scene supplied
#: a parchment panel, so the quote rendered cream-on-cream and was all but
#: invisible. Every contrast check passed, because every check was asked about
#: the background the template declared rather than the one it got.
#: Keyed by colour *role*, not colour name, so a rebrand needs no change here.
BACKING_PANELS: dict[str, str] = {
    "surface_primary": "card_dark",
    "surface_alt": "card_light",
}


def backing_asset(result: T.TemplateResult, asset_ids: dict[str, str], brand: ChannelBrand) -> str:
    """The asset id of the panel a card's declared background requires."""
    by_spec = {brand.role(role): panel for role, panel in BACKING_PANELS.items()}
    name = by_spec.get(result.background_color)
    if name is None:
        raise RenderError(
            f"template {result.template.value!r} declares background "
            f"{result.background_color!r}, which has no generated panel. Add one to "
            f"BACKING_PANELS, or the card's text colours will be computed against a "
            f"background it is not actually sitting on."
        )
    return asset_ids[name]


def _shot(scene_id: str, asset_id: str, *, fit: ShotFitMode = ShotFitMode.COVER) -> CompositionShot:
    """A single shot covering a whole scene."""
    return CompositionShot(
        shot_id=f"shot-{scene_id.removeprefix('scene-')}",
        asset_id=asset_id,
        span=FrameSpan(start_frame=0, duration_frames=_scene_frames(scene_id)),
        fit_mode=fit,
    )


def _rebase(overlays: list[Overlay], scene_id: str, *, hold: int = 0) -> list[Overlay]:
    """Re-span template overlays onto a scene's local frame grid.

    Templates are given a span when built, but the showcase decides each
    scene's length, so this clamps every overlay to the scene and optionally
    holds it off for ``hold`` frames to let a card settle before text arrives.
    """
    frames = _scene_frames(scene_id)
    duration = max(1, frames - hold)
    return [
        overlay.model_copy(
            update={
                "overlay_id": f"{scene_id}-{overlay.overlay_id}",
                "span": FrameSpan(start_frame=hold, duration_frames=duration),
            }
        )
        for overlay in overlays
    ]


def build_showcase_scenes(channel: ChannelConfig, asset_ids: dict[str, str]) -> list[TimelineScene]:
    """Build the ten showcase scenes from the real templates.

    Every overlay here comes out of ``branding/templates.py``. Hand-placing them
    would make the showcase a demonstration of itself rather than of the
    template layer.
    """
    brand = channel.brand
    scenes: list[TimelineScene] = []

    def span_for(scene_id: str) -> FrameSpan:
        return FrameSpan(start_frame=0, duration_frames=_scene_frames(scene_id))

    # --- 01 Editorial opening, over textured media --------------------------
    title = SAMPLE_CONTENT["title_card"]
    opening = T.title_card(
        brand,
        title=str(title["title"]),
        subtitle=str(title["subtitle"]),
        pillar=str(title["pillar"]),
        release_info=str(title["release_info"]),
        source_label="Original synthetic fixture",
        span=span_for("scene-01"),
        over_media=True,
    )
    scenes.append(
        TimelineScene(
            scene_id="scene-01",
            order=0,
            shots=[_shot("scene-01", asset_ids["textured"])],
            overlays=_rebase(opening.overlays, "scene-01"),
            transition_in=Transition(kind=TransitionKind.FADE_FROM_BLACK, duration_frames=24),
        )
    )

    # --- 02 Archival showcase, native 4:3 with branded bars -----------------
    archival = SAMPLE_CONTENT["archival_showcase"]
    showcase = T.archival_showcase(
        brand,
        span=span_for("scene-02"),
        source_width=ARCHIVAL_SOURCE_WIDTH,
        source_height=ARCHIVAL_SOURCE_HEIGHT,
        title=str(archival["title"]),
        japanese_title=str(archival["japanese_title"]),
        year=int(archival["year"]),
        platform=str(archival["platform"]),
    )
    scenes.append(
        TimelineScene(
            scene_id="scene-02",
            order=1,
            shots=[_shot("scene-02", asset_ids["archival_4x3"], fit=ShotFitMode.CONTAIN)],
            overlays=_rebase(showcase.overlays, "scene-02", hold=18),
        )
    )

    # --- 03 The same material, clean ----------------------------------------
    # No overlays at all. Deliberately in the film: material has to be
    # presentable unbranded, and a template that cannot get out of the way is
    # one that gets used less.
    scenes.append(
        TimelineScene(
            scene_id="scene-03",
            order=2,
            shots=[_shot("scene-03", asset_ids["archival_4x3"], fit=ShotFitMode.CONTAIN)],
            overlays=[],
        )
    )

    # --- 04 Comparison -------------------------------------------------------
    compare = SAMPLE_CONTENT["comparison"]
    comparison = T.comparison(
        brand,
        heading=str(compare["heading"]),
        left_label=str(compare["left_label"]),
        right_label=str(compare["right_label"]),
        left_note=str(compare["left_note"]),
        right_note=str(compare["right_note"]),
        span=span_for("scene-04"),
    )
    scenes.append(
        TimelineScene(
            scene_id="scene-04",
            order=3,
            shots=[_shot("scene-04", backing_asset(comparison, asset_ids, brand))],
            overlays=_rebase(comparison.overlays, "scene-04"),
        )
    )

    # --- 05 Historical timeline, proportional -------------------------------
    timeline_content = SAMPLE_CONTENT["historical_timeline"]
    timeline_card = T.historical_timeline(
        brand,
        heading=str(timeline_content["heading"]),
        events=[
            T.TimelineEvent(
                year=int(entry["year"]), label=str(entry["label"]), note=str(entry["note"])
            )
            for entry in timeline_content["events"]
        ],
        placement=T.TimelinePlacement(str(timeline_content["placement"])),
        span=span_for("scene-05"),
    )
    scenes.append(
        TimelineScene(
            scene_id="scene-05",
            order=4,
            shots=[_shot("scene-05", backing_asset(timeline_card, asset_ids, brand))],
            overlays=_rebase(timeline_card.overlays, "scene-05"),
        )
    )

    # --- 06 Annotated evidence ----------------------------------------------
    evidence_content = SAMPLE_CONTENT["annotated_evidence"]
    annotations = showcase_annotations()
    placements = render_annotation_layer(
        annotations,
        brand,
        source_width=ARCHIVAL_SOURCE_WIDTH,
        source_height=ARCHIVAL_SOURCE_HEIGHT,
        frame_width=FINAL_PROFILE.width,
        frame_height=FINAL_PROFILE.height,
        destination=Path(asset_ids["_annotation_layer_path"]),
    )
    evidence = T.annotated_evidence(
        brand,
        span=span_for("scene-06"),
        annotation_asset_id=asset_ids["annotation_layer"],
        annotations=annotations,
        placements=placements,
        heading=str(evidence_content["heading"]),
        explanation=str(evidence_content["explanation"]),
    )
    scenes.append(
        TimelineScene(
            scene_id="scene-06",
            order=5,
            shots=[_shot("scene-06", asset_ids["archival_4x3"], fit=ShotFitMode.CONTAIN)],
            overlays=_rebase(evidence.overlays, "scene-06", hold=12),
        )
    )

    # --- 07 Quotation, in Japanese and in the serif -------------------------
    # Japanese deliberately: the serif companion exists so a Japanese quotation
    # still reads as a quotation, and that claim is only testable on screen.
    quotation = T.quote_card(
        brand,
        quote="世界が途切れずに続いていると感じてほしかった。",
        attribution="時田貴司 — Takashi Tokita",
        span=span_for("scene-07"),
        # The light surface, deliberately: the film should show both, and the
        # template picks indigo text for parchment rather than the caller
        # guessing. This is the parameter whose absence produced the
        # cream-on-cream quotation described at BACKING_PANELS.
        panel=brand.role("surface_alt"),
    )
    scenes.append(
        TimelineScene(
            scene_id="scene-07",
            order=6,
            shots=[_shot("scene-07", backing_asset(quotation, asset_ids, brand))],
            overlays=_rebase(quotation.overlays, "scene-07"),
        )
    )

    # --- 08 Chapter marker ---------------------------------------------------
    chapter_content = SAMPLE_CONTENT["chapter_marker"]
    chapter = T.chapter_marker(
        brand,
        number=int(chapter_content["number"]),
        title=str(chapter_content["title"]),
        subtitle=str(chapter_content["subtitle"]),
        span=span_for("scene-08"),
    )
    scenes.append(
        TimelineScene(
            scene_id="scene-08",
            order=7,
            shots=[_shot("scene-08", backing_asset(chapter, asset_ids, brand))],
            overlays=_rebase(chapter.overlays, "scene-08"),
        )
    )

    # --- 09 Lower third and burned-in captions together ---------------------
    # The compatibility claim the brief asks for. Both are on screen for the
    # whole scene, so if they collided it would be visible rather than argued.
    lower = SAMPLE_CONTENT["lower_third"]
    lower_third = T.lower_third(
        brand,
        primary=str(lower["primary"]),
        secondary=str(lower["secondary"]),
        span=span_for("scene-09"),
    )
    scenes.append(
        TimelineScene(
            scene_id="scene-09",
            order=8,
            shots=[_shot("scene-09", asset_ids["textured"])],
            overlays=_rebase(lower_third.overlays, "scene-09", hold=12),
        )
    )

    # --- 10 Closing ----------------------------------------------------------
    end = SAMPLE_CONTENT["end_card"]
    closing = T.end_card(
        brand,
        headline=str(end["headline"]),
        note="Technical and artistic specimen — not an episode",
        span=span_for("scene-10"),
    )
    scenes.append(
        TimelineScene(
            scene_id="scene-10",
            order=9,
            shots=[_shot("scene-10", backing_asset(closing, asset_ids, brand))],
            overlays=_rebase(closing.overlays, "scene-10"),
            transition_out=Transition(kind=TransitionKind.FADE_TO_BLACK, duration_frames=36),
        )
    )

    return scenes


def _build_audio(asset_ids: dict[str, str]) -> AudioMix:
    """A quiet synthetic bed under the whole film.

    A tone, not narration. There is no text-to-speech in this project and the
    showcase must not imply one; the bed exists so the output has a real audio
    stream to verify and so loudness normalisation is exercised.
    """
    return AudioMix(
        segments=[
            AudioSegment(
                segment_id="bed-01",
                role=AudioRole.MUSIC,
                asset_id=asset_ids["tone"],
                span=SampleSpan(
                    start_sample=0,
                    duration_samples=total_frames() * (SAMPLE_RATE // FPS),
                ),
                gain_db=-6.0,
                fade_in_samples=SAMPLE_RATE,
                fade_out_samples=2 * SAMPLE_RATE,
            )
        ],
        ducking=Ducking(enabled=False),
        loudness=LoudnessTarget(integrated_lufs=-16.0, true_peak_dbtp=-1.0),
        export_stems=False,
    )


def caption_text() -> str:
    """Captions for the film, in SRT.

    Mixed Japanese and Latin on purpose: burned-in captions go through the same
    text path as overlays, so this is where the Japanese caption claim is
    actually exercised end to end.
    """
    cues: list[tuple[int, int, str]] = [
        (scene_offset(0) + 36, scene_offset(0) + 180, "Eight templates, one language."),
        (scene_offset(1) + 30, scene_offset(1) + 150, "Archival 4:3 material,"),
        (scene_offset(1) + 156, scene_offset(1) + 228, "at its own aspect ratio."),
        (scene_offset(2) + 20, scene_offset(2) + 130, "The same material, unbranded."),
        (scene_offset(3) + 30, scene_offset(3) + 200, "Two approaches, side by side."),
        (scene_offset(4) + 30, scene_offset(4) + 150, "A proportional timeline:"),
        (scene_offset(4) + 156, scene_offset(4) + 276, "the gaps carry meaning."),
        (scene_offset(5) + 30, scene_offset(5) + 150, "Annotation marks,"),
        (scene_offset(5) + 156, scene_offset(5) + 276, "aligned to the source."),
        (scene_offset(6) + 30, scene_offset(6) + 200, "クロノ・トリガー"),
        (scene_offset(6) + 206, scene_offset(6) + 228, "A quotation keeps its serif."),
        (scene_offset(7) + 20, scene_offset(7) + 130, "Chapter markers stay quiet."),
        (scene_offset(8) + 24, scene_offset(8) + 140, "1995年 — Super Famicom"),
        (scene_offset(8) + 146, scene_offset(8) + 228, "Captions and a lower third."),
        (scene_offset(9) + 24, scene_offset(9) + 150, "Not an episode. A specimen."),
    ]

    def timestamp(frame: int) -> str:
        total_ms = round(frame * 1000 / FPS)
        hours, remainder = divmod(total_ms, 3_600_000)
        minutes, remainder = divmod(remainder, 60_000)
        seconds, milliseconds = divmod(remainder, 1000)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"

    blocks = [
        f"{index + 1}\n{timestamp(start)} --> {timestamp(end)}\n{text}\n"
        for index, (start, end, text) in enumerate(cues)
    ]
    return "\n".join(blocks)


def build_brand_film(
    workspace: Workspace,
    channel: ChannelConfig,
    *,
    profile: RenderProfile = FINAL_PROFILE,
    recreate: bool = False,
) -> ShowcaseBuild:
    """Build the showcase project: generate assets, import them, write a timeline.

    Raises:
        ProjectExistsError: if the project exists and ``recreate`` is false.
    """
    del profile  # the timeline is profile-independent; the renderer chooses
    store = ProjectStore(workspace)
    project_root = workspace.project_dir(SHOWCASE_PROJECT_ID)
    recreated = False

    if project_root.exists():
        if not recreate:
            raise ProjectExistsError(SHOWCASE_PROJECT_ID)
        _remove_project(workspace)
        recreated = True

    produced = generate_showcase_assets(workspace, channel)

    try:
        bundle = _assemble(store, channel, produced)
    except BaseException:
        _remove_project(workspace)
        raise

    return ShowcaseBuild(
        bundle=bundle,
        generated_assets=list(produced.values()),
        recreated=recreated,
    )


def _assemble(
    store: ProjectStore, channel: ChannelConfig, produced: dict[str, Path]
) -> ProjectBundle:
    """Create the project, import assets, and write script, captions and timeline."""
    bundle = store.create(
        title=SHOWCASE_TITLE,
        project_id=SHOWCASE_PROJECT_ID,
        channel_id=channel.channel_id,
        content_pillar=ContentPillar.DESIGN_CRAFT_BREAKDOWN,
        primary_subject=PrimarySubject.INDUSTRY_HISTORY,
        content_format=ContentFormat.STANDARD,
        target_duration_seconds=int(total_seconds()),
        slug=SHOWCASE_SLUG,
        language=channel.brand.language,
    )

    categories = {
        "card_dark": AssetCategory.GRAPHICS,
        "card_light": AssetCategory.GRAPHICS,
        "textured": AssetCategory.GRAPHICS,
        "archival_4x3": AssetCategory.GRAPHICS,
        "annotation_layer": AssetCategory.GRAPHICS,
        "tone": AssetCategory.MUSIC,
    }

    asset_ids: dict[str, str] = {}
    for name, path in produced.items():
        result = import_asset(
            bundle,
            path,
            category=categories[name],
            original_source=f"polymation.rendering.brand_film ({path.name})",
            rights_basis=RightsBasis.ORIGINAL_WORK,
            rights_holder="Polymation Studio",
            intended_editorial_use=("Original synthetic asset for the M0.3 brand visual showcase."),
            ai_generated=False,
        )
        asset_ids[name] = result.asset.asset_id

    # The annotation layer is regenerated during scene construction so the
    # placements can be reported; point it at the imported copy.
    imported_layer = next(
        asset.path
        for asset in bundle.assets.assets
        if asset.asset_id == asset_ids["annotation_layer"]
    )
    asset_ids["_annotation_layer_path"] = str(bundle.root / imported_layer)

    bundle.script.scenes = [
        NarrationScene(
            scene_id=scene_id,
            order=index,
            narration=(
                f"Showcase scene {index + 1} demonstrates the {demonstrates.replace('_', ' ')} "
                f"layout. Audio is a synthetic tone, not speech."
            ),
            status=NarrationStatus.DRAFT,
            estimated_duration_seconds=frames / FPS,
        )
        for index, (scene_id, demonstrates, frames) in enumerate(SCENES)
    ]
    bundle.script.editorial_notes = [
        "Brand visual specimen. Copy is representative, not researched, and the "
        "palette and wordmark remain provisional and unapproved.",
        "Audio is a synthetic tone. It is not narration and must never be presented as narration.",
        "Not an episode and not cleared for publication.",
    ]
    bundle.script.touch()

    captions_path = bundle.root / "captions" / "showcase.srt"
    captions_path.parent.mkdir(parents=True, exist_ok=True)
    captions_path.write_text(caption_text(), encoding="utf-8")

    scenes = build_showcase_scenes(channel, asset_ids)
    now = bundle.manifest.updated_at
    bundle.timeline = CompositionTimeline(
        project_id=SHOWCASE_PROJECT_ID,
        fps=FPS,
        width=FINAL_PROFILE.width,
        height=FINAL_PROFILE.height,
        scenes=scenes,
        audio=_build_audio(asset_ids),
        captions=CaptionSettings(
            srt_path="captions/showcase.srt",
            burn_in=True,
            export_sidecar=True,
            # The brand's own caption style, so the film exercises it rather
            # than the schema default. This is the only place caption styling
            # is proved end to end: captions go through the same text path as
            # overlays, Japanese included.
            placement=CaptionPlacement(style=T.caption_style(channel.brand)),
        ),
        created_at=now,
        updated_at=now,
    )
    bundle.save()
    return bundle


def _remove_project(workspace: Workspace) -> None:
    """Delete the showcase project tree, if present."""
    root = workspace.project_dir(SHOWCASE_PROJECT_ID)
    if root.exists():
        shutil.rmtree(root)


__all__ = [
    "SCENES",
    "SHOWCASE_PROJECT_ID",
    "ShowcaseBuild",
    "build_brand_film",
    "build_showcase_scenes",
    "caption_text",
    "generate_showcase_assets",
    "total_frames",
    "total_seconds",
]
